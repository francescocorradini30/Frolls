"""Rules depth stage 11a: the hit point maximum block (Aid, Heroes' Feast, Harm), what items
do (passives, extra damage, criticals), and the audit of weapons, armor and gear."""

import sys
from pathlib import Path

from fastapi.testclient import TestClient

from app import compendium
from app.game.server import server
from app.rules5e import build as build5e
from app.rules5e import effects as effects5e
from app.rules5e import geometry, inventory, resolve
from app.rules5e import modifiers as mods5e
from app.rules5e.describe import item as describe_item
from app.rules5e.sheet import (
    Attack,
    Item,
    Sheet,
    damage_parts,
    item_effects,
    passive_effects,
)
from tests.conftest import FixedDice
from tests.test_actions import next_card
from tests.test_class_features import (
    attack_with,
    big,
    built,
    built_with,
    effect_names,
    setup_with,
)
from tests.test_class_features_5c import with_spell
from tests.test_game import WS, recv
from tests.test_inventory import item
from tests.test_spell_audit import cast, spell_key

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from srd_items import ITEM_AUDIT, apply_audit, audited, fix_for  # noqa: E402

ITEMS = list(compendium.entries("item").values())


def hp() -> dict:
    return server.characters["pc"].sheet["hp"]


def remove(gm, token_id: str, name: str) -> None:
    effect = next(e for e in server.objects[token_id].props["effects"] if e["name"] == name)
    gm.send_json({"type": "effect.remove", "token_id": token_id, "effect_id": effect["id"]})
    recv(gm, "obj.upsert")


# --- Hit point maximum --------------------------------------------------------------------


def test_aid_raises_the_maximum_and_takes_it_back(client: TestClient, dice: FixedDice) -> None:
    with client.websocket_connect(WS) as gm:
        setup_with(gm, with_spell(built("cleric", 5), spell_key("Aid")), big())
        before = dict(hp())
        card = cast(gm, "Aid", 3, targets=["b", "g"])["roll"]["card"]
        # Slot 3: +10, current hit points too.
        assert hp()["max"] == before["max"] + 10 and hp()["current"] == before["current"] + 10
        assert hp()["bonus"] == 10, card
        assert server.objects["g"].props["bar1"] == {"value": 210, "max": 210}
        assert server.objects["b"].props["bar1"]["max"] == before["max"] + 10
        # A rebuild of the character keeps it.
        rebuilt = build5e.normalize(Sheet.model_validate(server.characters["pc"].sheet))
        assert rebuilt.hp.max == before["max"] + 10
        remove(gm, "g", "Aid")
        assert server.objects["g"].props["bar1"] == {"value": 200, "max": 200}
        remove(gm, "b", "Aid")
        assert hp()["max"] == before["max"] and hp()["bonus"] == 0


def test_aid_twice_from_the_same_caster_does_not_stack(
    client: TestClient, dice: FixedDice
) -> None:
    with client.websocket_connect(WS) as gm:
        setup_with(gm, with_spell(built("cleric", 5), spell_key("Aid")), big())
        cast(gm, "Aid", 2, targets=["g"])
        cast(gm, "Aid", 3, targets=["g"])
        assert server.objects["g"].props["bar1"]["max"] == 210
        assert effect_names("g") == ["Aid"]


def test_heroes_feast_rolls_the_rise(client: TestClient, dice: FixedDice) -> None:
    with client.websocket_connect(WS) as gm:
        setup_with(gm, with_spell(built("cleric", 11), spell_key("Heroes' Feast")), big())
        dice.face = 7
        cast(gm, "Heroes' Feast", 6, targets=["g"])
        assert server.objects["g"].props["bar1"]["max"] == 214


def test_harm_lowers_the_maximum_on_a_failed_save(client: TestClient, dice: FixedDice) -> None:
    with client.websocket_connect(WS) as gm:
        setup_with(gm, with_spell(built("cleric", 11), spell_key("Harm")), big())
        dice.face = 2
        card = cast(gm, "Harm", 6)["roll"]["card"]
        assert card["rows"][0]["outcome"] == "failed", card
        assert server.objects["g"].props["bar1"] == {"value": 172, "max": 172}
        assert effect_names("g") == ["Harm (max HP)"]
        remove(gm, "g", "Harm (max HP)")
        assert server.objects["g"].props["bar1"] == {"value": 172, "max": 200}


def test_harm_never_drops_the_maximum_below_1(client: TestClient, dice: FixedDice) -> None:
    with client.websocket_connect(WS) as gm:
        setup_with(gm, with_spell(built("cleric", 11), spell_key("Harm")), big(hp=30))
        dice.face = 6
        cast(gm, "Harm", 6)
        assert server.objects["g"].props["bar1"]["max"] == 1


# --- Item blocks ------------------------------------------------------------------------------


def test_item_passive_needs_it_worn_and_attuned() -> None:
    brand = item("srd-2024_frost-brand", "fb", equipped=True)
    assert Item.model_validate(brand).requires_attunement
    names = [e.name for e in item_effects(Sheet(inventory=[brand]))]
    assert names == []
    attuned = Sheet(inventory=[{**brand, "attuned": True}])
    effect = item_effects(attuned)[0]
    assert effect.name == "Frost Brand" and effect.modifiers[0].types == ["fire"]
    assert "Frost Brand" in [e.name for e in passive_effects(attuned)]


def test_item_choice_fills_the_resistance() -> None:
    armor = Item.model_validate(
        {**item("srd-2024_armor-of-resistance", "ar", equipped=True, attuned=True),
         "choice": "cold"}
    )  # fmt: skip
    effect = item_effects(Sheet(inventory=[armor]))[0]
    assert effect.modifiers[0].types == ["cold"] and effect.name == "Armor of Resistance (cold)"


def test_save_bonus_and_stealth_disadvantage_from_items() -> None:
    ring = Item(id="r", name="Ring", bonus_save=1, equipped=True)
    plate = item("srd-2024_plate-armor", "p", equipped=True)
    effects = effects5e.sourced(item_effects(Sheet(inventory=[ring, plate])))
    assert mods5e.roll_mods(effects, mods5e.Roll("save", "dex")).bonus == 1
    stealth = mods5e.roll_mods(effects, mods5e.Roll("check", "dex", "stealth"))
    assert stealth.dis and not mods5e.roll_mods(effects, mods5e.Roll("check", "dex")).dis


def test_mithral_has_no_strength_requirement_or_stealth_disadvantage() -> None:
    entry = compendium.get("item", "srd-2024_mithral-armor")
    plate = compendium.get("item", "srd-2024_plate-armor")
    made = inventory.item_from_entry(entry, "m", base=plate)
    assert made.armor.base == 18 and made.armor.str_req is None and not made.armor.stealth_dis


def test_item_sets_a_score_and_adds_hit_points() -> None:
    gauntlets = Item(
        id="g", name="Gauntlets", equipped=True,
        passive={"name": "Gauntlets", "rounds": None,
                 "modifiers": [{"kind": "ability_set", "value": 19,
                                "filter": {"abilities": ["str"]}}]},
    )  # fmt: skip
    axe = item("srd-2024_berserker-greataxe", "bx", equipped=True, attuned=True)
    plain = Sheet.model_validate(built("wizard", 4))
    sheet = Sheet.model_validate(built_with("wizard", 4, gauntlets.model_dump(), axe))
    assert sheet.abilities.str == 19 and plain.abilities.str < 19
    assert sheet.hp.max == plain.hp.max + 4


def test_damage_parts_against_types_and_on_a_20() -> None:
    attack = Attack(
        id="a", damage="1d8", damage_type="slashing",
        extra_damage=[{"formula": "3d6", "vs": ["dragon"]},
                      {"formula": "14", "type": "slashing", "on20": True}],
    )  # fmt: skip
    sheet = Sheet()
    assert damage_parts(sheet, attack, "humanoid", 12) == [("1d8", "slashing")]
    assert ("3d6", "slashing") in damage_parts(sheet, attack, "dragon (chromatic)", 12)
    assert ("14", "slashing") in damage_parts(sheet, attack, "humanoid", 20)
    assert len(damage_parts(sheet, attack)) == 3


def combatant(cid: str, sheet: Sheet, x: float, effects=None) -> resolve.Combatant:
    return resolve.Combatant(
        cid, cid, sheet, effects or [], frozenset(), geometry.Box(x, 0, 70, 70)
    )


def fixed(face: int):
    def roll(formula: str) -> dict:
        from app.dice import engine
        from app.dice import roll as dice_roll
        from app.game import chat

        old = engine._rng
        engine._rng = FixedDice(face)
        try:
            return chat.roll_to_dict(dice_roll(formula))
        finally:
            engine._rng = old

    return roll


def test_adamantine_turns_a_critical_into_a_hit() -> None:
    adamantine = Item.model_validate(
        item("srd-2024_adamantine-armor", "ad", equipped=True)
        | {"armor": compendium.get("item", "srd-2024_plate-armor")["armor"], "kind": "armor"}
    )
    target = Sheet(inventory=[adamantine], ac=18)
    attacker = Sheet(attacks=[Attack(id="a", damage="1d8")])
    out = resolve.attack(
        combatant("x", attacker, 0), attacker.attacks[0],
        combatant("t", target, 70, item_effects(target)), resolve.Context(fixed(20), 70),
    )  # fmt: skip
    assert out.outcome == "hit" and "Adamantine" in str(out.reasons)


def test_arrow_catching_shield_only_against_ranged_attacks() -> None:
    shield = Item.model_validate(
        item("srd-2024_arrow-catching-shield", "s", equipped=True, attuned=True)
    )
    target = Sheet(inventory=[shield], ac=15)
    effects = item_effects(target)
    near = combatant("t", target, 70, effects)
    assert resolve.target_ac(near, 0) == 15
    ranged = mods5e.Roll("attack", attack=frozenset({"ranged", "weapon"}))
    assert resolve.target_ac(near, 0, ranged) == 17


def test_slayer_weapon_hits_dragons_harder(client: TestClient, dice: FixedDice) -> None:
    entry = compendium.get("item", "srd-2024_dragon-slayer")
    base = compendium.get("item", "srd-2024_longsword")
    sword = inventory.item_from_entry(entry, "ds", base=base).model_copy(
        update={"equipped": True}
    )
    with client.websocket_connect(WS) as gm:
        setup_with(gm, built_with("fighter", 5, sword.model_dump()), big(creature_type="dragon"))
        attack = next(a for a in Sheet.model_validate(server.characters["pc"].sheet).attacks
                      if a.source == "ds" and ":2h" not in a.id)  # fmt: skip
        dice.face = 15
        row = attack_with(gm, attack.id)["roll"]["card"]["rows"][0]
        assert [d["formula"] for d in row["damage"]][-1] == "3d6", row


def test_flame_tongue_lights_its_flames(client: TestClient, dice: FixedDice) -> None:
    key = "srd-2024_flame-tongue-longsword"
    sword = item(key, "ft", equipped=True, attuned=True)
    with client.websocket_connect(WS) as gm:
        setup_with(gm, built_with("fighter", 5, sword), big())
        gm.send_json({"type": "combat.act", "actor_id": "b",
                      "action": {"kind": "item", "id": "ft"}})  # fmt: skip
        next_card(gm)
        assert effect_names("b") == ["Flame Tongue"]
        attacks = Sheet.model_validate(server.characters["pc"].sheet).attacks
        dice.face = 15
        row = attack_with(gm, next(a.id for a in attacks if a.source == "ft"))["roll"]["card"]
        assert "fire" in [d["type"] for d in row["rows"][0]["damage"]]
        axe = next(a.id for a in attacks if a.name == "Greataxe") if any(
            a.name == "Greataxe" for a in attacks) else None  # fmt: skip
        if axe:
            row = attack_with(gm, axe)["roll"]["card"]["rows"][0]
            assert "fire" not in [d["type"] for d in row["damage"]]


# --- Audit ----------------------------------------------------------------------------------------


def test_every_audited_item_is_classified() -> None:
    for entry in ITEMS:
        if not audited(entry) and not fix_for(entry["key"]):
            continue
        made = inventory.item_from_entry(entry, "x")
        assert made.automation, f"{entry['name']} is not classified"
        if made.automation in ("partial", "manual"):
            assert made.by_hand, f"{entry['name']}: say what is left to the GM"
    keys = {i["key"] for i in ITEMS}
    assert set(ITEM_AUDIT) <= keys
    # The compendium is the audit applied (scripts/apply_item_audit.py).
    assert apply_audit(ITEMS) == ITEMS, "run apply_item_audit"


def test_audited_items_read_well() -> None:
    for entry in ITEMS:
        if entry.get("automation"):
            lines = describe_item(inventory.item_from_entry(entry, "x"))
            assert lines, entry["name"]
