"""Stage 12a: auras drawn on the map. The server sends each connection the auras on its page
(those that harm, from a monster's features, and those that help allies, like Aura of
Protection) only when they change, for the tokens it sees; option show_auras hides them."""

from fastapi.testclient import TestClient

from tests.test_class_features import setup, setup_with, tough
from tests.test_game import WS, join, recv
from tests.test_monsters_9d import fire_aura


def auras(ws) -> list[dict]:
    return recv(ws, "auras")["auras"]


def update(gm, oid: str, **fields) -> None:
    gm.send_json({"type": "obj.update", "patches": [{"id": oid, **fields}]})


def test_monster_aura_sent_while_it_works(client: TestClient) -> None:
    with client.websocket_connect(WS) as gm:
        setup_with(gm, tough(), fire_aura())
        [aura] = auras(gm)
        assert aura["token_id"] == "g" and aura["name"] == "Fire Aura"
        assert aura["size_ft"] == 5 and aura["kind"] == "harm"
        update(gm, "g", props={"statuses": ["dead"]})
        assert auras(gm) == []


def test_ally_aura_sent_and_only_when_it_changes(client: TestClient) -> None:
    with client.websocket_connect(WS) as gm:
        setup(gm, "paladin", 6)
        [aura] = auras(gm)
        assert aura["token_id"] == "b" and aura["name"] == "Aura of Protection"
        assert aura["size_ft"] == 10 and aura["kind"] == "help"
        # Moving the paladin does not change its auras: nothing sent again.
        update(gm, "b", x=175)
        recv(gm, "obj.upsert")
        update(gm, "b", props={"statuses": ["stunned"]})
        msg = gm.receive_json()
        while msg["type"] != "auras":
            assert msg["type"] != "error"
            msg = gm.receive_json()
        assert msg["auras"] == []  # off while Incapacitated


def test_players_see_auras_of_tokens_they_see_unless_gm_only(client: TestClient) -> None:
    with client.websocket_connect(WS) as gm:
        setup_with(gm, tough(), fire_aura())
        with client.websocket_connect(WS) as pl:
            join(pl, "p1", "Player")
            assert [a["name"] for a in auras(pl)] == ["Fire Aura"]
            update(gm, "g", layer="gm")
            assert auras(pl) == []
            update(gm, "g", layer="objects")
            assert len(auras(pl)) == 1
            gm.send_json({"type": "game.options", "patch": {"show_auras": "gm"}})
            assert auras(pl) == []
            gm.send_json({"type": "game.options", "patch": {"show_auras": "off"}})
            recv(gm, "game")
            assert auras(gm) == []
