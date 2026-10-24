"""GM roll requests: group checks, checks only the GM sees, blind checks."""

from fastapi.testclient import TestClient

from app.game.server import server
from app.game.server.checks import group_result
from tests.conftest import FixedDice
from tests.test_actions import next_card, setup
from tests.test_game import WS, join, recv, token
from tests.test_hp_game import pc
from tests.test_journal import create_character


def request(ws, ids: list[str], **extra) -> None:
    ws.send_json(
        {"type": "check.request", "token_ids": ids, "roll": "skill", "key": "stealth", **extra}
    )


def test_group_result_rules() -> None:
    rows = [
        {"outcome": "passed"},
        {"outcome": "failed"},
        {"outcome": "failed"},
        {"outcome": "passed"},
    ]
    assert group_result(rows, "half") == {"passed": 2, "total": 4, "success": True}
    assert group_result(rows, "all")["success"] is False
    assert group_result(rows, "none") is None
    assert group_result([*rows, {"outcome": "pending"}], "half") is None
    assert group_result([{"outcome": "rolled"}, {"outcome": "rolled"}], "half") is None


def test_group_check_waits_for_the_player_then_gives_the_group_result(
    client: TestClient, dice: FixedDice
) -> None:
    with client.websocket_connect(WS) as gm, client.websocket_connect(WS) as pl:
        page = join(gm, "gm", "Master", gm=True)["page_id"]
        join(pl, "p1", "Aria")
        setup(gm, page, controller="p1")
        dice.face = 15
        before = server.seq
        request(gm, ["h", "g"], dc=12)
        card = next_card(gm)["roll"]["card"]
        assert card["kind"] == "check" and card["action"] == "Stealth"
        hero, gob = card["rows"]
        assert hero["outcome"] == "pending" and gob["outcome"] == "passed"
        assert card["group"] is None and server.seq == before  # a check changes nothing
        seen = next_card(pl)
        dice.face = 3
        pl.send_json({"type": "combat.roll", "card_id": seen["id"], "token_id": "h"})
        done = recv(pl, "chat.update")["message"]["roll"]["card"]
        assert done["rows"][0]["outcome"] == "failed" and done["rows"][0]["total"] == 3
        assert done["group"] == {"passed": 1, "total": 2, "success": True}


def test_blind_check_rolls_at_once_and_reaches_only_the_gm(
    client: TestClient, dice: FixedDice
) -> None:
    with client.websocket_connect(WS) as gm, client.websocket_connect(WS) as pl:
        page = join(gm, "gm", "Master", gm=True)["page_id"]
        join(pl, "p1", "Aria")
        setup(gm, page, controller="p1")
        request(gm, ["h"], roll="skill", key="perception", dc=10, mode="blind")
        card = next_card(gm)["roll"]["card"]
        assert card["rows"][0]["outcome"] == "passed" and card["hidden"]
        gm.send_json({"type": "chat.send", "text": "after"})
        # The first chat message the player gets is the one sent after the blind check.
        assert recv(pl, "chat")["message"]["content"] == "after"


def test_gm_mode_hides_other_players_totals(client: TestClient, dice: FixedDice) -> None:
    with (
        client.websocket_connect(WS) as gm,
        client.websocket_connect(WS) as p1,
        client.websocket_connect(WS) as p2,
    ):
        page = join(gm, "gm", "Master", gm=True)["page_id"]
        join(p1, "p1", "Aria")
        join(p2, "p2", "Bram")
        gm.send_json({"type": "game.options", "patch": {"players_roll": False}})
        create_character(gm, "c1", name="Aria", sheet=pc())
        create_character(gm, "c2", name="Bram", sheet=pc())
        a = token(page, "a", represents="c1", name="Aria")
        a["props"]["controlled_by"] = ["p1"]
        b = token(page, "b", represents="c2", name="Bram")
        b["props"]["controlled_by"] = ["p2"]
        gm.send_json({"type": "obj.create", "objects": [a, {**b, "x": 105}]})
        recv(gm, "obj.upsert")
        request(gm, ["a", "b"], dc=12, mode="gm")
        rows = next_card(p1)["roll"]["card"]["rows"]
        mine, theirs = rows
        assert mine["total"] == 10 and mine["outcome"] == "failed"
        assert "total" not in theirs and theirs["outcome"] == "failed"
        gm_rows = next_card(gm)["roll"]["card"]["rows"]
        assert gm_rows[1]["total"] == 10


def test_passive_check_needs_no_roll(client: TestClient, dice: FixedDice) -> None:
    with client.websocket_connect(WS) as gm:
        page = join(gm, "gm", "Master", gm=True)["page_id"]
        setup(gm, page)
        dice.face = 1
        request(gm, ["h"], key="perception", dc=10, passive=True)
        card = next_card(gm)["roll"]["card"]
        assert card["action"] == "Passive Perception"
        assert card["rows"][0]["outcome"] == "passed" and card["rows"][0]["total"] >= 10
