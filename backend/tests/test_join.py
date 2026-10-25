"""Rejoining as an existing player and claiming an unassigned character."""

from fastapi.testclient import TestClient

from app.game.server import server
from tests.test_game import WS, join, recv
from tests.test_hp_game import pc
from tests.test_journal import create_character


def test_players_endpoint_lists_who_can_rejoin(client: TestClient) -> None:
    with client.websocket_connect(WS) as gm:
        join(gm, "gm", "Master", gm=True)
        with client.websocket_connect(WS) as pl:
            join(pl, "p1", "Aria")
        listed = {p["id"]: p for p in client.get("/api/players").json()}
        assert listed["gm"]["online"] is True and listed["gm"]["is_gm"] is True
        assert listed["p1"]["online"] is False and listed["p1"]["name"] == "Aria"


def test_player_claims_an_unassigned_character_once(client: TestClient) -> None:
    with client.websocket_connect(WS) as gm, client.websocket_connect(WS) as pl:
        join(gm, "gm", "Master", gm=True)
        join(pl, "p1", "Aria")
        create_character(gm, "c1", name="Bree", sheet=pc())
        create_character(gm, "c2", name="Cal", sheet=pc())
        offered = recv(pl, "journal.claimable")["characters"]
        assert {c["name"] for c in offered} >= {"Bree"}
        pl.send_json({"type": "char.claim", "id": "c1"})
        assert recv(pl, "journal.upsert")["characters"][0]["name"] == "Bree"
        assert server.characters["c1"].player_id == "p1"
        pl.send_json({"type": "char.claim", "id": "c2"})
        assert recv(pl, "error")["detail"] == "you already play a character"


def test_claiming_can_be_turned_off(client: TestClient) -> None:
    with client.websocket_connect(WS) as gm, client.websocket_connect(WS) as pl:
        join(gm, "gm", "Master", gm=True)
        join(pl, "p1", "Aria")
        gm.send_json({"type": "game.options", "patch": {"player_claim": False}})
        create_character(gm, "c1", name="Bree", sheet=pc())
        pl.send_json({"type": "char.claim", "id": "c1"})
        assert recv(pl, "error")["detail"] == "the GM assigns the characters in this game"
