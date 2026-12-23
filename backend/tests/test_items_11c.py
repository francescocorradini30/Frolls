"""Rules depth stage 11c: wands, staffs, rods, potions, scrolls, magic ammunition and the rest
rules. Charge limits per casting, the d20 of the last charge, consumables that cast spells,
Spell Scrolls (their DC by level, the check above the reader's level), potions as effects on
the drinker, ammunition spent per shot, Short and Long Rest recovery."""

from typing import Any

from fastapi.testclient import TestClient

from app import compendium
from app.game.server import server
from app.rules5e import inventory, rest
from app.rules5e.sheet import Sheet
from tests.conftest import FixedDice
from tests.test_actions import next_card
from tests.test_class_features import attack_with, big, built_with, setup_with
from tests.test_game import WS, recv
from tests.test_inventory import item
from tests.test_spell_audit import cast

P = "srd-2024_"


def pc_sheet() -> Sheet:
    return Sheet.model_validate(server.characters["pc"].sheet)


def held(item_id: str):
    return next((i for i in pc_sheet().inventory if i.id == item_id), None)


def wand(key: str, item_id: str, used: int = 0, **extra) -> dict:
    data = item(P + key, item_id, equipped=True, attuned=True, **extra)
    data["charges"] = {**data["charges"], "used": used}
    return data


def use_item(gm, item_id: str, targets=("b",), **extra) -> dict:
    gm.send_json({"type": "combat.act", "actor_id": "b", "action": {"kind": "item", "id": item_id},
                  "targets": [{"id": t} for t in targets], **extra})  # fmt: skip
    return next_card(gm)


# --- Charges -------------------------------------------------------------------------------------


def test_wand_of_fireballs_spends_at_most_three_charges(
    client: TestClient, dice: FixedDice
) -> None:
    with client.websocket_connect(WS) as gm:
        setup_with(gm, built_with("fighter", 5, wand("wand-of-fireballs", "wf")), big())
        card = cast(gm, "Fireball", 5)["roll"]["card"]
        assert card["save"]["dc"] == 15
        assert held("wf").charges.used == 3
        spell = next(s for s in pc_sheet().spells if s.name == "Fireball")
        gm.send_json({"type": "combat.act", "actor_id": "b",
                      "action": {"kind": "spell", "id": spell.id, "slot": 6},
                      "targets": [{"id": "g"}], "point": {"x": 105, "y": 35}})  # fmt: skip
        assert "at most 3 charges" in recv(gm, "error")["detail"]


def test_last_charge_of_a_wand_on_a_1_destroys_it(client: TestClient, dice: FixedDice) -> None:
    with client.websocket_connect(WS) as gm:
        setup_with(gm, built_with("fighter", 5, wand("wand-of-magic-missiles", "wm", 6)), big())
        dice.face = 1
        card = cast(gm, "Magic Missile")["roll"]["card"]
        assert held("wm") is None
        assert any("destroyed" in str(w) for w in card["warnings"]), card.get("warnings")
        assert not [s for s in pc_sheet().spells if s.item == "wm"]


def test_last_charge_on_a_20_gives_charges_back(client: TestClient, dice: FixedDice) -> None:
    staff = wand("staff-of-power", "sp", 19)
    with client.websocket_connect(WS) as gm:
        setup_with(gm, built_with("wizard", 5, staff), big())
        dice.face = 20
        spell = next(s for s in pc_sheet().spells if s.item == "sp" and s.name == "Magic Missile")
        gm.send_json({"type": "combat.act", "actor_id": "b",
                      "action": {"kind": "spell", "id": spell.id}, "targets": [{"id": "g"}]})
        card = next_card(gm)["roll"]["card"]
        # 1d8 + 2 with every die at its maximum: 10 back.
        assert held("sp").charges.used == 10
        assert any("charges back" in str(w) for w in card["warnings"])


def test_staff_of_power_bonuses_while_held() -> None:
    staff = wand("staff-of-power", "sp")
    sheet = Sheet.model_validate(built_with("wizard", 5, staff))
    plain = Sheet.model_validate(built_with("wizard", 5))
    assert sheet.ac == plain.ac + 2
    assert {s.name for s in sheet.spells if s.item == "sp"} >= {"Cone of Cold", "Wall of Force"}
    assert next(a for a in sheet.attacks if a.source == "sp").bonus == 2


def test_wand_of_paralysis_ray(client: TestClient, dice: FixedDice) -> None:
    with client.websocket_connect(WS) as gm:
        setup_with(gm, built_with("fighter", 5, wand("wand-of-paralysis", "wp")))
        dice.face = 2
        use_item(gm, "wp", targets=("g",))
        effects = server.objects["g"].props.get("effects") or []
        assert [e["name"] for e in effects] == ["Paralyzed"]
        assert held("wp").charges.used == 1


# --- Potions and scrolls -------------------------------------------------------------------------


def test_potion_casts_its_spell_and_is_used_up(client: TestClient, dice: FixedDice) -> None:
    potion = item(P + "potion-of-animal-friendship", "pa", qty=2)
    with client.websocket_connect(WS) as gm:
        setup_with(gm, built_with("fighter", 3, potion))
        spell = next(s for s in pc_sheet().spells if s.item == "pa")
        assert (spell.item_dc, spell.cast_level, spell.item_charges) == (13, 3, 0)
        cast(gm, "Animal Friendship")
        assert held("pa").qty == 1
        cast(gm, "Animal Friendship")
        assert held("pa") is None


def test_potion_of_speed_needs_no_concentration(client: TestClient, dice: FixedDice) -> None:
    with client.websocket_connect(WS) as gm:
        setup_with(gm, built_with("fighter", 3, item(P + "potion-of-speed", "ps")))
        use_item(gm, "ps")
        effects = server.objects["b"].props["effects"]
        assert [e["name"] for e in effects] == ["Potion of Speed"]
        assert not effects[0].get("concentration")
        assert held("ps") is None


def test_potion_of_resistance_takes_the_chosen_type(client: TestClient, dice: FixedDice) -> None:
    with client.websocket_connect(WS) as gm:
        setup_with(gm, built_with("fighter", 3, item(P + "potion-of-resistance", "pr")))
        use_item(gm, "pr", choice="fire")
        (effect,) = server.objects["b"].props["effects"]
        assert [m["types"] for m in effect["modifiers"]] == [["fire"]]


def test_potion_of_heroism_gives_temporary_hit_points(
    client: TestClient, dice: FixedDice
) -> None:
    with client.websocket_connect(WS) as gm:
        setup_with(gm, built_with("fighter", 3, item(P + "potion-of-heroism", "ph")))
        use_item(gm, "ph")
        assert pc_sheet().hp.temp == 10
        assert [e["name"] for e in server.objects["b"].props["effects"]] == ["Heroism"]


def scroll(spell: str, qty: int = 1) -> dict:
    return item(P + "spell-scroll", "sc", qty=qty, spells=[{"spell": P + spell, "charges": 1}])


def test_spell_scroll_dc_by_level_and_used_up(client: TestClient, dice: FixedDice) -> None:
    with client.websocket_connect(WS) as gm:
        setup_with(gm, built_with("wizard", 5, scroll("fireball", 2)), big())
        spell = next(s for s in pc_sheet().spells if s.item == "sc")
        assert (spell.item_dc, spell.item_attack, spell.item_scroll) == (15, 7, True)
        card = cast(gm, "Fireball")["roll"]["card"]
        assert card["save"]["dc"] == 15
        assert held("sc").qty == 1


def test_scroll_above_the_readers_level_needs_a_check(
    client: TestClient, dice: FixedDice
) -> None:
    with client.websocket_connect(WS) as gm:
        setup_with(gm, built_with("fighter", 5, scroll("fireball")), big())
        spell = next(s for s in pc_sheet().spells if s.item == "sc")
        dice.face = 10
        gm.send_json({"type": "combat.act", "actor_id": "b",
                      "action": {"kind": "spell", "id": spell.id},
                      "targets": [{"id": "g"}], "point": {"x": 105, "y": 35}})  # fmt: skip
        template = recv(gm, "chat")["message"]["roll"]["template"]
        assert "fails to read" in template["title"]
        assert held("sc") is None
        assert server.objects["g"].props["bar1"]["value"] == 200


def test_scroll_check_passed_casts_it(client: TestClient, dice: FixedDice) -> None:
    with client.websocket_connect(WS) as gm:
        setup_with(gm, built_with("fighter", 5, scroll("fireball")), big())
        dice.face = 15
        card = cast(gm, "Fireball")["roll"]["card"]
        assert card["save"]["dc"] == 15
        assert held("sc") is None


def test_scroll_numbers_and_highest_level() -> None:
    assert inventory.scroll_numbers(0) == (13, 5)
    assert inventory.scroll_numbers(9) == (19, 11)
    assert inventory.highest_castable(Sheet.model_validate(built_with("wizard", 5))) == 3
    assert inventory.highest_castable(Sheet.model_validate(built_with("fighter", 5))) == -1


# --- Magic ammunition ----------------------------------------------------------------------------


def test_magic_ammunition_is_a_shot_of_its_own(client: TestClient, dice: FixedDice) -> None:
    bow = item(P + "longbow", "lb", equipped=True)
    arrows = item(P + "ammunition-plus-one", "a1", equipped=True, qty=2)
    sheet = Sheet.model_validate(built_with("fighter", 5, bow, arrows))
    plain = next(a for a in sheet.attacks if a.id == "lb")
    shot = next(a for a in sheet.attacks if a.ammo == "a1")
    assert shot.bonus == plain.bonus + 1
    assert shot.damage == f"{plain.damage}+1"
    with client.websocket_connect(WS) as gm:
        setup_with(gm, sheet.model_dump(), big())
        attack_with(gm, shot.id)
        assert held("a1").qty == 1
        attack_with(gm, shot.id)
        assert held("a1") is None
        assert not [a for a in pc_sheet().attacks if a.ammo]


# --- Rests ---------------------------------------------------------------------------------------


def rest_sheet() -> dict[str, Any]:
    data = built_with("warlock", 5, wand("wand-of-web", "ww", 5),
                      item(P + "potion-of-healing", "ph"))  # fmt: skip
    data["hp"]["current"] = 1
    data["spellcasting"]["pact"]["used"] = 2
    data["exhaustion"] = 2
    return data


def test_short_rest_gives_back_pact_slots_only() -> None:
    data = rest_sheet()
    rest.short_rest(data)
    assert data["spellcasting"]["pact"]["used"] == 0
    assert data["hp"]["current"] == 1
    assert next(i for i in data["inventory"] if i["id"] == "ww")["charges"]["used"] == 5


def test_long_rest_rolls_item_charges_back() -> None:
    data = rest_sheet()
    fields, rolls = rest.long_rest(data, lambda f: {"total": 3, "formula": f})
    assert data["hp"]["current"] == data["hp"]["max"]
    assert data["exhaustion"] == 1
    assert next(i for i in data["inventory"] if i["id"] == "ww")["charges"]["used"] == 2
    assert [r["formula"] for r in rolls] == ["1d6+1"]
    assert [str(f[0]) for f in fields] == ["Restored", "Exhaustion level", "Wand of Web"]


# --- Audit ---------------------------------------------------------------------------------------


def test_item_spells_exist_in_the_compendium() -> None:
    count = 0
    for entry in compendium.entries("item").values():
        for power in entry.get("spells") or []:
            assert compendium.get("spell", power["spell"]), (entry["name"], power["spell"])
            count += 1
    assert count > 100
