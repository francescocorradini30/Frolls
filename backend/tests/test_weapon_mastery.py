"""Weapon Mastery as data (stage 15d, B35): the class choice of weapon kinds, the mastery
tags on mastered weapons only, the eight mastery properties on combat cards, the Light
property's extra attack and Nick."""

from fastapi.testclient import TestClient

from app import compendium
from app.game.server import server
from app.rules5e import build as build5e
from app.rules5e import inventory
from app.rules5e.sheet import Sheet
from tests.conftest import FixedDice
from tests.test_actions import goblin, next_card
from tests.test_class_features import attack_with, setup_with
from tests.test_game import WS, recv, token
from tests.test_inventory import item
from tests.test_journal import create_character


def martial(cls: str, weapons: dict[str, str], mastered: list[str], level: int = 1) -> dict:
    """A quick-built character with these weapons equipped ({item id: compendium key}),
    mastering these kinds of weapons."""
    qb = build5e.quick_build(f"srd-2024_{cls}", level)
    qb.choices[f"{cls}:mastery"] = [f"srd-2024_{w}" for w in mastered]
    sheet = Sheet(inventory=[item(f"srd-2024_{k}", i, equipped=True) for i, k in weapons.items()])
    return build5e.apply_build(sheet, qb).model_dump()


def attack_id(sheet: dict, name: str) -> str:
    return next(a["id"] for a in sheet["attacks"] if a["name"] == name)


def effects_of(token_id: str) -> list[str]:
    return [e["name"] for e in server.objects[token_id].props.get("effects") or []]


def test_mastery_choice_by_class() -> None:
    def choice(cls: str, level: int = 1):
        b = build5e.quick_build(f"srd-2024_{cls}", level)
        return next((c for c in build5e.choices(b) if c.id == f"{cls}:mastery"), None)

    fighter = choice("fighter")
    assert fighter and fighter.count == 3 and len(fighter.picked) == 3
    assert choice("fighter", 4).count == 4 and choice("barbarian").count == 2
    assert choice("cleric") is None and choice("wizard") is None
    rogue = {o["key"] for o in choice("rogue").options}
    assert "srd-2024_rapier" in rogue and "srd-2024_dagger" in rogue
    assert "srd-2024_longsword" not in rogue and "srd-2024_longbow" not in rogue
    barbarian = {o["key"] for o in choice("barbarian").options}
    assert "srd-2024_greataxe" in barbarian and "srd-2024_longbow" not in barbarian
    # Weapons without a mastery property (Torch) and magic weapons are not kinds to pick.
    assert "srd-2024_torch" not in barbarian and not any("flame" in k for k in barbarian)
    hint = next(o for o in choice("fighter").options if o["key"] == "srd-2024_longsword")
    assert hint["hint"] == "Sap"


def test_mastery_tags_only_on_mastered_weapons() -> None:
    sheet = Sheet.model_validate(
        martial("rogue", {"ss": "shortsword", "dg": "dagger", "rp": "rapier"},
                ["shortsword", "dagger"])
    )  # fmt: skip
    by_name = {a.name: a for a in sheet.attacks}
    assert by_name["Shortsword"].mastery == "Vex" and "vex" in by_name["Shortsword"].tags
    assert by_name["Rapier"].mastery is None and "vex" not in by_name["Rapier"].tags
    assert sheet.masteries == ["srd-2024_shortsword", "srd-2024_dagger"]
    # One feature per property in use, with the SRD text.
    feats = [f.name for f in sheet.features if f.ref.startswith("srd-2024_mastery-")]
    assert sorted(feats) == ["Nick", "Vex"]
    assert "Advantage" in compendium.texts(["srd-2024_mastery-vex"])["srd-2024_mastery-vex"]
    # A cleric's weapon shows no mastery (B35).
    cleric = Sheet.model_validate(martial("cleric", {"mc": "mace"}, []))
    assert all(a.mastery is None for a in cleric.attacks)


def test_light_extra_attack_and_nick() -> None:
    sheet = Sheet.model_validate(
        martial("rogue", {"ss": "shortsword", "dg": "dagger"}, ["dagger"])
    )
    extra = {a.name: a for a in sheet.attacks if "light_extra" in a.tags}
    assert set(extra) == {"Shortsword (extra)", "Dagger (extra)"}
    # Without Nick a bonus action, with Nick free once per turn; no modifier to damage.
    assert extra["Shortsword (extra)"].cost == "bonus"
    assert extra["Dagger (extra)"].cost == "free" and extra["Dagger (extra)"].once
    assert not extra["Dagger (extra)"].add_modifier
    from app.rules5e.sheet import damage_formula

    assert damage_formula(sheet, extra["Shortsword (extra)"]) == "1d6"
    # One Light weapon only: no extra attack.
    alone = Sheet.model_validate(martial("rogue", {"ss": "shortsword"}, []))
    assert not [a for a in alone.attacks if "light_extra" in a.tags]


def test_weapon_kind_of_magic_weapons() -> None:
    items = compendium.entries("item")
    flame = inventory.item_from_entry(items["srd-2024_flame-tongue-light-hammer"], "x")
    assert inventory.weapon_kind(flame) == "srd-2024_light-hammer"
    assert items["srd-2024_sun-blade"]["weapon"]["base"] == "srd-2024_longsword"
    # A +1 Weapon on a Longsword copies the Longsword: its kind by its name.
    plus = inventory.item_from_entry(
        items["srd-2024_1-weapon"], "y", 1, items["srd-2024_longsword"]
    )
    assert inventory.weapon_kind(plus) == "srd-2024_longsword"


def test_sap_and_vex_on_a_hit(client: TestClient, dice: FixedDice) -> None:
    sheet = martial("fighter", {"ls": "longsword", "ss": "shortsword"}, ["longsword", "shortsword"])
    with client.websocket_connect(WS) as gm:
        setup_with(gm, sheet, goblin_sheet=big())
        dice.face = 15
        card = attack_with(gm, attack_id(sheet, "Longsword"))["roll"]["card"]
        assert card["rows"][0]["outcome"] == "hit" and card["rows"][0]["effect"] == "Sapped"
        assert "Sapped" in effects_of("g")
        card = attack_with(gm, attack_id(sheet, "Shortsword"))["roll"]["card"]
        assert "Vexed" in effects_of("g")
        # The next attack against the vexed goblin has Advantage, and uses it up.
        card = attack_with(gm, attack_id(sheet, "Longsword"))["roll"]["card"]
        assert any("Vexed" in r for r in card["reasons"])
        assert "Vexed" not in effects_of("g")


def test_graze_on_a_miss(client: TestClient, dice: FixedDice) -> None:
    sheet = martial("fighter", {"gs": "greatsword"}, ["greatsword"])
    strength = (Sheet.model_validate(sheet).abilities.str - 10) // 2
    with client.websocket_connect(WS) as gm:
        setup_with(gm, sheet, goblin_sheet=big())
        dice.face = 2
        card = attack_with(gm, attack_id(sheet, "Greatsword"))["roll"]["card"]
        row = card["rows"][0]
        assert row["outcome"] == "miss"
        assert any("Graze" in n for n in row["notes"])
        assert gob_hp() == 200 - strength


def test_topple_and_push_options(client: TestClient, dice: FixedDice) -> None:
    sheet = martial("fighter", {"mt": "maul", "wh": "warhammer"}, ["maul", "warhammer"])
    with client.websocket_connect(WS) as gm:
        setup_with(gm, sheet, goblin_sheet=big())
        dice.face = 15
        msg = attack_with(gm, attack_id(sheet, "Maul"))
        row = msg["roll"]["card"]["rows"][0]
        topple = next(o for o in row["options"] if o["name"] == "Topple")
        dice.face = 1
        gm.send_json({"type": "combat.option", "card_id": msg["id"], "target_id": "g",
                      "feature_id": topple["id"], "row": 0})  # fmt: skip
        recv(gm, "chat.update")
        assert "prone" in server.objects["g"].props.get("statuses", [])
        dice.face = 15
        x = server.objects["g"].x
        msg = attack_with(gm, attack_id(sheet, "Warhammer"))
        push = next(o for o in msg["roll"]["card"]["rows"][0]["options"] if o["name"] == "Push")
        gm.send_json({"type": "combat.option", "card_id": msg["id"], "target_id": "g",
                      "feature_id": push["id"], "row": 0})  # fmt: skip
        recv(gm, "chat.update")
        # 10 feet = two cells straight away from the hero (to the east).
        assert server.objects["g"].x == x + 140


def test_cleave_attacks_a_second_creature(client: TestClient, dice: FixedDice) -> None:
    sheet = martial("fighter", {"ga": "greataxe"}, ["greataxe"])
    with client.websocket_connect(WS) as gm:
        setup_with(gm, sheet, goblin_sheet=big())
        create_character(gm, "gob2", name="Goblin", sheet=big())
        page = server.objects["g"].page_id
        gm.send_json({"type": "obj.create", "objects": [
            {**token(page, "g2", represents="gob2", name="Goblin 2"), "x": 35, "y": 105}]})
        recv(gm, "obj.upsert")
        dice.face = 15
        msg = attack_with(gm, attack_id(sheet, "Greataxe"))
        cleave = [o for o in msg["roll"]["card"]["rows"][0]["options"] if o.get("on") == "follow_up"]
        assert [o["name"] for o in cleave] == ["Cleave → Goblin 2"]
        gm.send_json({"type": "combat.option", "card_id": msg["id"], "target_id": "g",
                      "feature_id": cleave[0]["id"], "row": 0})  # fmt: skip
        second = next_card(gm)["roll"]["card"]
        row = second["rows"][0]
        assert row["token_id"] == "g2" and row["outcome"] == "hit"
        # The weapon's damage without the Strength modifier: 1d12 showing 12.
        assert row["damage"][0]["total"] == 12


def big(hp: int = 200) -> dict:
    sheet = goblin()
    sheet["hp"] = {"current": hp, "max": hp, "temp": 0}
    sheet["ac"] = 10
    return sheet


def gob_hp() -> int:
    return server.objects["g"].props["bar1"]["value"]


