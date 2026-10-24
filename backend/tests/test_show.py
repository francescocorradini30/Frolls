"""Show to players: only the chosen players get it, reconnecting brings it back."""

from fastapi.testclient import TestClient

from app.game.server import server
from tests.test_game import WS, join, recv


def test_show_reaches_the_chosen_players_and_closes(client: TestClient) -> None:
    with (
        client.websocket_connect(WS) as gm,
        client.websocket_connect(WS) as p1,
        client.websocket_connect(WS) as p2,
    ):
        join(gm, "gm", "Master", gm=True)
        join(p1, "p1", "Aria")
        join(p2, "p2", "Bram")
        gm.send_json({"type": "show.set", "image": "/uploads/map.webp", "to": ["p1"]})
        assert recv(p1, "show")["show"]["image"] == "/uploads/map.webp"
        assert recv(gm, "show")["show"]["to"] == ["p1"]
        gm.send_json({"type": "show.set", "image": "/uploads/face.webp", "to": ["p2"]})
        assert recv(p1, "show")["show"] is None  # no longer for Aria
        assert recv(p2, "show")["show"]["image"] == "/uploads/face.webp"
        gm.send_json({"type": "show.clear"})
        assert recv(p2, "show")["show"] is None
        assert server.showing is None


def test_show_handout_shares_it_by_option_and_survives_reconnect(client: TestClient) -> None:
    with client.websocket_connect(WS) as gm, client.websocket_connect(WS) as pl:
        join(gm, "gm", "Master", gm=True)
        join(pl, "p1", "Aria")
        gm.send_json({"type": "game.options", "patch": {"show_adds_to_journal": True}})
        gm.send_json(
            {"type": "handout.create", "id": "h1", "handout": {"name": "Letter", "text": "Hi"}}
        )
        gm.send_json({"type": "show.set", "handout_id": "h1"})
        shown = recv(pl, "show")["show"]
        assert shown["title"] == "Letter" and shown["text"] == "Hi"
        assert server.handouts["h1"].shared_with == ["all"]
    with client.websocket_connect(WS) as pl:
        join(pl, "p1", "Aria")
        assert recv(pl, "show")["show"]["title"] == "Letter"


def test_players_cannot_show(client: TestClient) -> None:
    with client.websocket_connect(WS) as gm, client.websocket_connect(WS) as pl:
        join(gm, "gm", "Master", gm=True)
        join(pl, "p1", "Aria")
        pl.send_json({"type": "show.set", "image": "/x.png"})
        assert recv(pl, "error")["detail"] == "only the GM can do that"


def test_pause_stops_player_moves(client: TestClient) -> None:
    from tests.test_game import token

    with client.websocket_connect(WS) as gm, client.websocket_connect(WS) as pl:
        page = join(gm, "gm", "Master", gm=True)["page_id"]
        join(pl, "p1", "Aria")
        t = token(page, "t")
        t["props"]["controlled_by"] = ["p1"]
        gm.send_json({"type": "obj.create", "objects": [t]})
        recv(gm, "obj.upsert")
        gm.send_json({"type": "game.pause", "paused": True})
        assert recv(pl, "pause")["paused"] is True
        pl.send_json({"type": "obj.update", "patches": [{"id": "t", "x": 300}]})
        assert recv(pl, "error")["detail"] == "the game is paused"
        gm.send_json({"type": "game.pause", "paused": False})
        assert recv(pl, "pause")["paused"] is False
        pl.send_json({"type": "obj.update", "patches": [{"id": "t", "x": 300}]})
        recv(pl, "obj.upsert")
        assert server.objects["t"].x == 300
