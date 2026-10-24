"""Handouts: shared with chosen players by id, never with their GM notes."""

from fastapi.testclient import TestClient

from app.game.server import server
from tests.test_game import WS, join, recv


def create(gm, hid: str, **fields) -> None:
    gm.send_json({"type": "handout.create", "id": hid, "handout": fields})
    recv(gm, "journal.upsert")


def test_players_get_only_what_is_shared_with_them(client: TestClient) -> None:
    with (
        client.websocket_connect(WS) as gm,
        client.websocket_connect(WS) as p1,
        client.websocket_connect(WS) as p2,
    ):
        join(gm, "gm", "Master", gm=True)
        join(p1, "p1", "Aria")
        join(p2, "p2", "Bram")
        create(gm, "h1", name="Letter", text="Meet at dawn.", gm_notes="It's a trap")
        gm.send_json({"type": "handout.update", "id": "h1", "patch": {"shared_with": ["p1"]}})
        got = recv(p1, "journal.upsert")["handouts"][0]
        assert got["text"] == "Meet at dawn." and "gm_notes" not in got and "shared_with" not in got
        gm.send_json({"type": "handout.update", "id": "h1", "patch": {"shared_with": ["all"]}})
        assert recv(p2, "journal.upsert")["handouts"][0]["name"] == "Letter"
        gm.send_json({"type": "handout.update", "id": "h1", "patch": {"shared_with": ["p2"]}})
        assert recv(p1, "journal.removed")["handout_ids"] == ["h1"]
        # A reconnecting player gets it in the welcome journal.
        assert server.handouts["h1"].shared_with == ["p2"]


def test_only_the_gm_writes_handouts(client: TestClient) -> None:
    with client.websocket_connect(WS) as gm, client.websocket_connect(WS) as pl:
        join(gm, "gm", "Master", gm=True)
        join(pl, "p1", "Aria")
        pl.send_json({"type": "handout.create", "id": "x", "handout": {"name": "Mine"}})
        assert recv(pl, "error")["detail"] == "only the GM can do that"


def test_welcome_journal_and_delete(client: TestClient) -> None:
    with client.websocket_connect(WS) as gm:
        join(gm, "gm", "Master", gm=True)
        create(gm, "h2", name="Map", shared_with=["all"])
    with client.websocket_connect(WS) as pl:
        welcome = join(pl, "p1", "Aria")
        assert [h["name"] for h in welcome["welcome"]["journal"]["handouts"]] == ["Map"]
    with client.websocket_connect(WS) as gm, client.websocket_connect(WS) as pl:
        join(gm, "gm", "Master", gm=True)
        join(pl, "p1", "Aria")
        gm.send_json({"type": "handout.delete", "id": "h2"})
        assert recv(pl, "journal.removed")["handout_ids"] == ["h2"]
        assert "h2" not in server.handouts
