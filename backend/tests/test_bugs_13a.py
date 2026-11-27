"""Stage 13a bug fixes: units on cards, acting twice, reach, movement, Start combat, rests."""

from fastapi.testclient import TestClient

from app.game.server import server
from app.i18n import Feet, L, localize, measuring
from tests.conftest import FixedDice
from tests.test_actions import act, next_card, setup
from tests.test_game import WS, join, recv


def test_distances_follow_the_game_units() -> None:
    text = L("out of reach ({distance}, reach {reach})", distance=Feet(10), reach=Feet(5))
    assert str(text) == "out of reach (10 ft, reach 5 ft)"
    with measuring("metric"):
        assert localize(text, "en") == "out of reach (3 m, reach 1.5 m)"
        assert localize(text, "it") == "fuori portata (3 m, portata 1,5 m)"
    with measuring("imperial"):
        assert localize(text, "it") == "fuori portata (10 ft, portata 5 ft)"


def fight(gm) -> None:
    """Combat with the hero's turn first."""
    gm.send_json({"type": "combat.initiative", "token_ids": ["h", "g"]})
    recv(gm, "chat")
    if server.game.turn_order[0]["object_id"] != "h":
        gm.send_json({"type": "turn.next"})
        recv(gm, "game")


def error(ws) -> str:
    return recv(ws, "error")["detail"]


def test_a_player_cant_act_twice_the_gm_is_warned(client: TestClient, dice: FixedDice) -> None:
    with client.websocket_connect(WS) as gm, client.websocket_connect(WS) as pl:
        page = join(gm, "gm", "Master", gm=True)["page_id"]
        join(pl, "p1", "Aria")
        setup(gm, page, controller="p1")
        fight(gm)
        dice.face = 2
        act(pl, "h", "sword", "g")
        next_card(gm)  # the GM sees it too
        pl.send_json(
            {"type": "combat.act", "actor_id": "h", "action": {"kind": "attack", "id": "sword"},
             "targets": [{"id": "g"}]}
        )  # fmt: skip
        assert error(pl) == "Aria already used the action this turn"

        act(gm, "g", "scim", "h")
        card = act(gm, "g", "scim", "h")["roll"]["card"]
        assert "action already used this turn" in card["warnings"]

        gm.send_json({"type": "game.options", "patch": {"action_limit": "everyone"}})
        recv(gm, "game")
        gm.send_json(
            {"type": "combat.act", "actor_id": "g", "action": {"kind": "attack", "id": "scim"},
             "targets": [{"id": "h"}]}
        )  # fmt: skip
        assert error(gm) == "Goblin 1 already used the action this turn"


def test_out_of_reach_is_refused_to_players(client: TestClient, dice: FixedDice) -> None:
    with client.websocket_connect(WS) as gm, client.websocket_connect(WS) as pl:
        page = join(gm, "gm", "Master", gm=True)["page_id"]
        join(pl, "p1", "Aria")
        setup(gm, page, controller="p1")
        gm.send_json({"type": "obj.update", "patches": [{"id": "g", "x": 245}]})
        recv(gm, "obj.upsert")
        before = server.objects["g"].props["bar1"]["value"]
        pl.send_json(
            {"type": "combat.act", "actor_id": "h", "action": {"kind": "attack", "id": "sword"},
             "targets": [{"id": "g"}]}
        )  # fmt: skip
        # The game is metric by default: distances in meters.
        assert error(pl) == "Longsword: out of reach (4.5 m, reach 1.5 m)"
        assert server.objects["g"].props["bar1"]["value"] == before

        dice.face = 10
        card = act(gm, "g", "scim", "h")["roll"]["card"]
        assert "out of reach (4.5 m, reach 1.5 m)" in card["warnings"]


def test_moving_beyond_speed_is_refused(client: TestClient, dice: FixedDice) -> None:
    with client.websocket_connect(WS) as gm, client.websocket_connect(WS) as pl:
        page = join(gm, "gm", "Master", gm=True)["page_id"]
        join(pl, "p1", "Aria")
        setup(gm, page, controller="p1")
        fight(gm)
        speed = server._speed(server.objects["h"])
        assert speed == 30
        # 7 squares = 35 ft: too far; the token goes back.
        pl.send_json({"type": "obj.update", "patches": [{"id": "h", "x": 35 + 70 * 7}]})
        assert recv(pl, "obj.upsert")["objects"][0]["x"] == 35
        assert error(pl) == "Aria can't move that far: 9 m of movement left"
        assert server.objects["h"].x == 35
        # 4 squares, then 2 more: 30 ft in all.
        pl.send_json({"type": "obj.update", "patches": [{"id": "h", "x": 35 + 70 * 4}]})
        recv(pl, "obj.upsert")
        pl.send_json({"type": "obj.update", "patches": [{"id": "h", "x": 35 + 70 * 6}]})
        recv(pl, "obj.upsert")
        assert server.objects["h"].x == 35 + 70 * 6
        pl.send_json({"type": "obj.update", "patches": [{"id": "h", "x": 35 + 70 * 7}]})
        assert "0 m of movement left" in error(pl)
        # The GM may.
        gm.send_json({"type": "obj.update", "patches": [{"id": "h", "x": 35 + 70 * 8}]})
        while recv(gm, "obj.upsert")["objects"][0]["x"] != 35 + 70 * 8:
            pass
        assert server.objects["h"].x == 35 + 70 * 8


def test_start_combat_with_one_token_selected_takes_the_page(
    client: TestClient, dice: FixedDice
) -> None:
    with client.websocket_connect(WS) as gm:
        page = join(gm, "gm", "Master", gm=True)["page_id"]
        setup(gm, page)
        gm.send_json({"type": "combat.start", "token_ids": ["g"]})
        recv(gm, "game")
        assert {e["object_id"] for e in server.game.turn_order} == {"h", "g"}


def test_long_rest_heals_monster_tokens(client: TestClient, dice: FixedDice) -> None:
    with client.websocket_connect(WS) as gm:
        page = join(gm, "gm", "Master", gm=True)["page_id"]
        setup(gm, page)
        dice.face = 10
        act(gm, "h", "sword", "g")
        assert server.objects["g"].props["bar1"]["value"] < 12
        gm.send_json({"type": "sheet.rest", "character_id": "gob", "kind": "long"})
        recv(gm, "chat")
        assert server.objects["g"].props["bar1"] == {"value": 12, "max": 12}


def test_reverting_a_combat_action_says_reverted(client: TestClient, dice: FixedDice) -> None:
    with client.websocket_connect(WS) as gm:
        page = join(gm, "gm", "Master", gm=True)["page_id"]
        setup(gm, page)
        dice.face = 10
        seq = act(gm, "h", "sword", "g")["roll"]["card"]["seqs"][0]
        gm.send_json({"type": "event.revert", "seq": seq})
        recv(gm, "notice")
        gm.send_json({"type": "history.get"})
        events = recv(gm, "history")["events"]
        assert any(e["summary"].startswith("reverted: ") for e in events)
        assert not any(e["summary"].startswith("redid: ") for e in events)
