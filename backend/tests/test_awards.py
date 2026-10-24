"""GM awards (XP, milestone levels, coins, items) and the advancement gate on Level up."""

from fastapi.testclient import TestClient

from app.game.server import server
from app.game.server.sheets import split_evenly
from app.rules5e.sheet import Sheet
from tests.conftest import FixedDice
from tests.test_characters_game import quick
from tests.test_game import WS, join, recv
from tests.test_hp_game import pc
from tests.test_journal import create_character

KEY = {"id": "k", "name": "Silver key"}


def sheet(cid: str) -> Sheet:
    return Sheet.model_validate(server.characters[cid].sheet)


def test_split_evenly() -> None:
    assert split_evenly(125, 4) == [32, 31, 31, 31]
    assert split_evenly(3, 1) == [3]


def test_award_is_one_card_and_one_undo(client: TestClient) -> None:
    with client.websocket_connect(WS) as gm:
        join(gm, "gm", "Master", gm=True)
        create_character(gm, "a", name="Aria", sheet=pc())
        create_character(gm, "b", name="Bram", sheet=pc())
        before = server.seq
        gm.send_json(
            {
                "type": "party.award",
                "character_ids": ["a", "b"],
                "xp": 450,
                "coins": {"gp": 125},
                "items": [{"character_id": "b", "item": KEY, "qty": 2}],
                "reason": "Goblin cave",
            }
        )
        card = recv(gm, "chat")["message"]["roll"]["template"]
        assert card["title"] == "Award: Goblin cave"
        assert card["fields"][0] == ["Aria", "+225 XP, 63 gp"]
        assert server.seq == before + 1
        assert sheet("a").xp == 225 and sheet("b").currency.gp == 62
        assert any(i.name == "Silver key" and i.qty == 2 for i in sheet("b").inventory)
        gm.send_json({"type": "undo"})
        recv(gm, "journal.upsert")
        assert sheet("a").xp == 0 and sheet("b").currency.gp == 0 and not sheet("b").inventory


def test_players_cannot_award(client: TestClient) -> None:
    with client.websocket_connect(WS) as gm, client.websocket_connect(WS) as pl:
        join(gm, "gm", "Master", gm=True)
        join(pl, "p1", "Aria")
        create_character(gm, "a", name="Aria", sheet=pc())
        pl.send_json({"type": "party.award", "character_ids": ["a"], "xp": 10})
        assert recv(pl, "error")


def level_card(ws, title: str) -> bool:
    for _ in range(10):
        roll = recv(ws, "chat")["message"]["roll"] or {}
        if roll.get("template", {}).get("title") == title:
            return True
    return False


def level_up(ws) -> None:
    ws.send_json(
        {"type": "char.level_up", "character_id": "bo", "class_key": "srd-2024_fighter",
         "hp": "average"}
    )  # fmt: skip


def built_for_player(gm) -> None:
    gm.send_json({"type": "char.build", "rid": "b", "id": "bo", "name": "Bo", "build": quick()})
    recv(gm, "char.built")
    gm.send_json({"type": "char.update", "id": "bo", "patch": {"player_id": "p1"}})
    recv(gm, "journal.upsert")


def test_xp_advancement_gates_level_up(client: TestClient, dice: FixedDice) -> None:
    with client.websocket_connect(WS) as gm, client.websocket_connect(WS) as pl:
        join(gm, "gm", "Master", gm=True)
        join(pl, "p1", "Aria")
        built_for_player(gm)
        gm.send_json({"type": "game.options", "patch": {"advancement": "xp"}})
        level_up(pl)
        assert "300 XP" in recv(pl, "error")["detail"]
        gm.send_json({"type": "party.award", "character_ids": ["bo"], "xp": 300})
        recv(gm, "chat")
        level_up(pl)
        assert level_card(pl, "Bo: level 2")


def test_milestone_grant_is_used_up(client: TestClient, dice: FixedDice) -> None:
    with client.websocket_connect(WS) as gm, client.websocket_connect(WS) as pl:
        join(gm, "gm", "Master", gm=True)
        join(pl, "p1", "Aria")
        built_for_player(gm)
        gm.send_json({"type": "game.options", "patch": {"advancement": "milestone"}})
        level_up(pl)
        assert "not granted" in recv(pl, "error")["detail"]
        gm.send_json({"type": "party.award", "character_ids": ["bo"], "levels": 1})
        recv(gm, "chat")
        level_up(pl)
        assert level_card(pl, "Bo: level 2")
        assert sheet("bo").levels_granted == 0
        level_up(pl)
        assert "not granted" in recv(pl, "error")["detail"]
        level_up(gm)  # the GM always can
        assert level_card(gm, "Bo: level 3")
