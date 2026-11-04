"""Inventory rules (pure) and item messages through the game server."""

from fastapi.testclient import TestClient

from app import compendium
from app.game.server import server
from app.rules5e import build, inventory
from app.rules5e.sheet import Feature, Sheet
from tests.conftest import FixedDice
from tests.test_actions import next_card
from tests.test_game import WS, join, recv, token
from tests.test_hp_game import pc
from tests.test_journal import create_character


def item(ref: str, item_id: str, **extra) -> dict:
    entry = compendium.get("item", ref)
    assert entry is not None, ref
    return inventory.item_from_entry(entry, item_id).model_dump() | extra


def sheet_with(*items: dict, dex: int = 14, **extra) -> Sheet:
    data = pc(20)
    data["abilities"] = {**data["abilities"], "dex": dex, "str": 16}
    data["inventory"] = list(items)
    return Sheet.model_validate(data | extra)


def test_armor_class_cases() -> None:
    # Unarmored: 10 + Dex.
    assert inventory.armor_class(sheet_with(dex=14)).value == 12
    # Light armor: full Dex.
    leather = item("srd-2024_studded-leather-armor", "a", equipped=True)
    assert inventory.armor_class(sheet_with(leather, dex=18)).value == 16
    # Medium armor: Dex capped at 2.
    half = item("srd-2024_half-plate-armor", "a", equipped=True)
    assert inventory.armor_class(sheet_with(half, dex=18)).value == 17
    # Heavy armor: no Dex, plus a shield.
    plate = item("srd-2024_plate-armor", "a", equipped=True)
    shield = item("srd-2024_shield", "s", equipped=True)
    ac = inventory.armor_class(sheet_with(plate, shield, dex=18))
    assert ac.value == 20 and ac.formula == "Plate Armor 18 + Shield +2"
    # Unequipped armor does nothing.
    assert inventory.armor_class(sheet_with(item("srd-2024_plate-armor", "a"))).value == 12
    # Ring of Protection only once attuned.
    ring = item("srd-2024_ring-of-protection", "r", equipped=True)
    assert inventory.armor_class(sheet_with(ring)).value == 12
    assert inventory.armor_class(sheet_with(ring | {"attuned": True})).value == 13
    # Unarmored Defense, Defense fighting style, and the override.
    assert inventory.armor_class(sheet_with(dex=14), [("Unarmored Defense", 15)]).value == 15
    defense = sheet_with(plate, dex=10)
    defense.features = [Feature(id="f", ref=inventory.DEFENSE, name="Defense")]
    assert inventory.armor_class(defense).value == 19
    overridden = sheet_with(plate, overrides={"ac": 25})
    assert inventory.armor_class(overridden).value == 25


def test_weapon_attacks() -> None:
    sword = item("srd-2024_longsword", "w1", equipped=True)
    rapier = item("srd-2024_rapier", "w2", equipped=True)
    bow = item("srd-2024_longbow", "w3", equipped=True)
    attacks = {a.name: a for a in inventory.weapon_attacks(sheet_with(sword, rapier, bow, dex=18))}
    assert attacks["Longsword"].ability == "str" and attacks["Longsword"].reach == 5
    assert attacks["Longsword (two-handed)"].damage == "1d10"
    # Finesse picks the better of Strength and Dexterity.
    assert attacks["Rapier"].ability == "dex"
    assert attacks["Longbow"].range_normal == 150 and attacks["Longbow"].reach is None
    # Rogue training: martial weapons only with Finesse or Light.
    s = sheet_with(sword, rapier)
    trained = {a.name: a.proficient for a in inventory.weapon_attacks(s, "martial_finesse_light")}
    assert trained == {"Longsword": False, "Longsword (two-handed)": False, "Rapier": True}


def test_magic_variant_and_stacking() -> None:
    plus = compendium.get("item", "srd-2024_1-weapon")
    base = compendium.get("item", "srd-2024_longsword")
    assert plus and base
    sword = inventory.item_from_entry(plus, "m", 1, base)
    assert sword.name == "+1 Weapon (Longsword)" and sword.weapon and sword.bonus_hit == 1
    sword.equipped = True
    attack = inventory.weapon_attacks(sheet_with(sword.model_dump()))[0]
    assert attack.bonus == 1 and attack.damage == "1d8+1"
    potion = inventory.item_from_entry(compendium.get("item", "srd-2024_potion-of-healing"), "p")
    items = inventory.stack([potion], potion.model_copy(update={"id": "q", "qty": 2}))
    assert len(items) == 1 and items[0].qty == 3


def test_normalize_keeps_custom_attacks() -> None:
    s = sheet_with(item("srd-2024_dagger", "d", equipped=True), dex=16)
    s.attacks = [*s.attacks, *Sheet.model_validate({"attacks": [{"id": "bite"}]}).attacks]
    once = build.normalize(s)
    twice = build.normalize(once)
    assert [a.id for a in once.attacks] == ["d", "bite"]
    assert [a.id for a in twice.attacks] == ["d", "bite"]
    # A hand-made sheet without armor keeps the AC typed in it.
    assert once.ac == 10
    # Unequipped: the weapon attack goes away.
    once.inventory[0].equipped = False
    assert [a.id for a in build.normalize(once).attacks] == ["bite"]


def test_carrying() -> None:
    s = sheet_with(item("srd-2024_plate-armor", "a"), currency={"gp": 100})
    assert inventory.carrying(s) == (67.0, 240)


def setup_hero(gm, page: str) -> None:
    create_character(
        gm, "hero", name="Aria", sheet=pc(20) | {"hp": {"current": 5, "max": 20, "temp": 0}}
    )
    gm.send_json(
        {"type": "obj.create", "objects": [token(page, "h", represents="hero", name="Aria")]}
    )
    recv(gm, "obj.upsert")


def hero() -> Sheet:
    return Sheet.model_validate(server.characters["hero"].sheet)


def test_add_drink_and_undo_a_potion(client: TestClient, dice: FixedDice) -> None:
    with client.websocket_connect(WS) as gm:
        page = join(gm, "gm", "Master", gm=True)["page_id"]
        setup_hero(gm, page)
        gm.send_json(
            {"type": "item.add", "token_id": "h", "ref": "srd-2024_potion-of-healing", "qty": 2}
        )
        recv(gm, "journal.upsert")
        potion = hero().inventory[0]
        assert potion.qty == 2 and potion.use and potion.use.formula == "2d4+2"
        dice.face = 3
        gm.send_json(
            {"type": "combat.act", "actor_id": "h", "action": {"kind": "item", "id": potion.id}}
        )
        card = next_card(gm)
        row = card["roll"]["card"]["rows"][0]
        assert row["outcome"] == "healed" and row["healed"] == 8
        assert hero().hp.current == 13 and hero().inventory[0].qty == 1
        gm.send_json({"type": "combat.undo", "card_id": card["id"]})
        next_card(gm, "chat.update")
        assert hero().hp.current == 5 and hero().inventory[0].qty == 2


def test_variant_needs_a_base_and_give(client: TestClient) -> None:
    with client.websocket_connect(WS) as gm:
        page = join(gm, "gm", "Master", gm=True)["page_id"]
        setup_hero(gm, page)
        create_character(gm, "bren", name="Bren", sheet=pc(20))
        gm.send_json({"type": "obj.create", "objects": [token(page, "b", represents="bren")]})
        recv(gm, "obj.upsert")
        gm.send_json({"type": "item.add", "character_id": "hero", "ref": "srd-2024_1-weapon"})
        assert "base item" in recv(gm, "error")["detail"]
        gm.send_json(
            {"type": "item.add", "character_id": "hero", "ref": "srd-2024_1-weapon",
             "base": "srd-2024_longsword"}
        )  # fmt: skip
        recv(gm, "journal.upsert")
        gm.send_json(
            {"type": "item.add", "character_id": "hero", "ref": "srd-2024_arrows-20", "qty": 3}
        )
        recv(gm, "journal.upsert")
        arrows = next(i for i in hero().inventory if i.ref == "srd-2024_arrows-20")
        gm.send_json(
            {"type": "item.give", "from_character_id": "hero", "item_id": arrows.id, "qty": 2,
             "to_token_id": "b"}
        )  # fmt: skip
        assert "gives 2 × Arrows (20) to Bren" in recv(gm, "chat")["message"]["content"]
        bren = Sheet.model_validate(server.characters["bren"].sheet)
        assert bren.inventory[0].qty == 2
        assert next(i for i in hero().inventory if i.id == arrows.id).qty == 1


def test_player_cannot_add_to_others(client: TestClient) -> None:
    with client.websocket_connect(WS) as gm, client.websocket_connect(WS) as pl:
        page = join(gm, "gm", "Master", gm=True)["page_id"]
        join(pl, "p1", "Bob")
        setup_hero(gm, page)
        pl.send_json({"type": "item.add", "character_id": "hero", "ref": "srd-2024_dagger"})
        assert "your own" in recv(pl, "error")["detail"]


def test_rage_from_a_built_barbarian(client: TestClient, dice: FixedDice) -> None:
    from app.rules5e import build as build5e

    sheet = build5e.apply_build(Sheet(), build5e.quick_build("barbarian", 9)).model_dump()
    with client.websocket_connect(WS) as gm:
        page = join(gm, "gm", "Master", gm=True)["page_id"]
        create_character(gm, "bar", name="Brak", sheet=sheet)
        gm.send_json(
            {"type": "obj.create", "objects": [token(page, "b", represents="bar", name="Brak")]}
        )
        recv(gm, "obj.upsert")
        rage = next(f for f in Sheet.model_validate(sheet).features if f.name == "Rage")
        gm.send_json(
            {"type": "combat.act", "actor_id": "b", "action": {"kind": "feature", "id": rage.id}}
        )
        card = next_card(gm)["roll"]["card"]
        assert card["rows"][0]["effect"] == "Rage"
        effects = server.objects["b"].props["effects"]
        mods = {m["kind"]: m for m in effects[0]["modifiers"]}
        assert mods["damage_bonus"]["value"] == 3 and "slashing" in mods["resist"]["types"]
        brak = Sheet.model_validate(server.characters["bar"].sheet)
        assert next(r for r in brak.resources if r.source == "rage").used == 1
        # Resistance halves slashing damage while raging.
        gm.send_json(
            {"type": "combat.apply", "token_ids": ["b"], "amount": 10, "damage_type": "slashing"}
        )
        recv(gm, "chat")
        after = Sheet.model_validate(server.characters["bar"].sheet)
        assert after.hp.current == after.hp.max - 5
