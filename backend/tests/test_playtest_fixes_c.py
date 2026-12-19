"""Low bugs of the 2026-12-18 campaign playtest (stage 15c: B37, B51)."""

from fastapi.testclient import TestClient

from app import compendium
from app.game.server import server
from app.game.server.characters import equip_new
from app.rules5e import build as b
from app.rules5e import damage
from app.rules5e.sheet import Sheet
from tests.conftest import FixedDice
from tests.test_characters_game import quick
from tests.test_class_features import built, setup_with, spell_id
from tests.test_game import WS, join, recv


def test_placed_characters_do_not_stack(client: TestClient) -> None:  # B37
    with client.websocket_connect(WS) as gm:
        page = join(gm, "gm", "Master", gm=True)["page_id"]
        for n in ("a", "b", "c"):
            gm.send_json(
                {"type": "char.build", "rid": n, "id": n, "name": n.upper(), "build": quick(),
                 "place": {"page_id": page, "x": 105, "y": 105}}
            )  # fmt: skip
            recv(gm, "char.built")
        spots = {(o.x, o.y) for o in server.objects.values() if o.props.get("represents") in "abc"}
        assert len(spots) == 3 and (105, 105) in spots
        # Next to the first one, a cell away.
        assert all(abs(x - 105) <= 70 and abs(y - 105) <= 70 for x, y in spots)


def test_spell_posts_one_card(client: TestClient, dice: FixedDice) -> None:  # B51
    with client.websocket_connect(WS) as gm:
        setup_with(gm, built("cleric", 3))
        gm.send_json(
            {"type": "combat.act", "actor_id": "b",
             "action": {"kind": "spell", "id": spell_id("Bless"), "slot": 1},
             "targets": [{"id": "b"}]}
        )  # fmt: skip
        while True:
            message = recv(gm, "chat")["message"]
            roll = message.get("roll") or {}
            assert not roll.get("template"), "a summary card before the combat card"
            if roll.get("card"):
                break
        rows = roll["card"]["rows"]
        assert [r["effect"] for r in rows] == ["Bless"]


def test_short_rest_spends_hit_dice(client: TestClient, dice: FixedDice) -> None:  # B51
    sheet = built("fighter", 3)
    sheet["hp"]["current"] = 5
    with client.websocket_connect(WS) as gm, client.websocket_connect(WS) as pl:
        setup_with(gm, sheet)
        join(pl, "p1", "Aria")
        server.characters["pc"].player_id = "p1"
        pl.send_json({"type": "sheet.rest", "character_id": "pc", "kind": "hit_die"})
        assert "short rest" in recv(pl, "error")["detail"]
        pl.send_json({"type": "sheet.rest", "character_id": "pc", "kind": "short", "hit_dice": 4})
        assert "only 3" in recv(pl, "error")["detail"]
        dice.face = 6
        pl.send_json({"type": "sheet.rest", "character_id": "pc", "kind": "short", "hit_dice": 2})
        recv(pl, "chat")
        after = Sheet.model_validate(server.characters["pc"].sheet)
        con = (after.abilities.con - 10) // 2
        assert after.hit_dice.spent == 2 and after.hp.current == min(
            after.hp.max, 5 + 2 * (6 + con)
        )


def test_starting_equipment_stacks_weapons_and_tools() -> None:  # B51
    qb = b.quick_build("srd-2024_rogue", 1).model_copy(update={"background": "srd-2024_criminal"})
    sheet = equip_new(b.apply_build(Sheet(), qb), qb, {})
    daggers = [i for i in sheet.inventory if i.name == "Dagger"]
    assert len(daggers) == 1 and daggers[0].qty == 4
    assert [a.name for a in sheet.attacks].count("Dagger") == 1


def test_names_and_texts() -> None:  # B51
    assert b.skill_label("sleight_of_hand") == "Sleight of Hand"
    names = {i["name"] for i in compendium.entries("item").values()}
    assert "Holy Symbol, Amulet" in names and "Smith's Tools" in names
    assert not [n for n in names if n.count("(") != n.count(")")]
    down = damage.Health(0, 10, conditions=frozenset({"unconscious", "prone"}))
    up = damage.apply(down, "healing", 3)
    assert "unconscious" in up.removed and "conscious again (still Prone)" in up.notes
