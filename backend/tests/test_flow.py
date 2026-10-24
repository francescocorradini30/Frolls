"""Combat flow: start, player initiative, begin, side initiative, skips, rerolls, end."""

from fastapi.testclient import TestClient

from app.game.server import server
from tests.conftest import FixedDice
from tests.test_game import WS, join, recv, token
from tests.test_hp_game import monster, pc
from tests.test_journal import create_character


def setup(gm, page: str, controller: str | None = None) -> None:
    create_character(gm, "hero", name="Brom", sheet=pc(20))
    gob = monster(7, ac=13)
    gob["cr"] = "1/4"
    create_character(gm, "gob", name="Goblin", sheet=gob)
    hero = token(page, "h", represents="hero", name="Brom")
    if controller:
        hero["props"]["controlled_by"] = [controller]
    gm.send_json(
        {
            "type": "obj.create",
            "objects": [
                {**hero, "x": 35},
                {**token(page, "g1", represents="gob", name="Goblin 1"), "x": 105},
                {**token(page, "g2", represents="gob", name="Goblin 2"), "x": 175},
            ],
        }
    )
    recv(gm, "obj.upsert")


def until(ws, check) -> None:
    """Read messages until the server state passes `check` (the server works in parallel)."""
    for _ in range(60):
        if check():
            return
        ws.receive_json()
    raise AssertionError("the state never changed")


def order() -> list[dict]:
    return server.game.turn_order


def entry(oid: str) -> dict:
    return next(e for e in order() if e["object_id"] == oid)


def test_start_players_roll_then_begin(client: TestClient, dice: FixedDice) -> None:
    with client.websocket_connect(WS) as gm, client.websocket_connect(WS) as pl:
        page = join(gm, "gm", "Master", gm=True)["page_id"]
        join(pl, "p1", "Aria")
        setup(gm, page, controller="p1")
        dice.face = 12
        gm.send_json({"type": "combat.start"})
        recv(gm, "game")
        assert server.game.settings["round"] == 0
        assert entry("h")["awaiting"] is True
        # Identical monsters share one roll.
        assert entry("g1")["value"] == entry("g2")["value"] == "12"

        dice.face = 15
        pl.send_json({"type": "combat.initiative_roll", "token_id": "h"})
        until(pl, lambda: entry("h")["awaiting"] is False)
        assert entry("h")["value"] == "15"

        gm.send_json({"type": "combat.begin"})
        divider = recv(gm, "chat")["message"]
        while divider["kind"] != "turn":
            divider = recv(gm, "chat")["message"]
        assert divider["content"] == "Round 1 · Brom"
        assert server.game.settings["round"] == 1 and order()[0]["object_id"] == "h"


def test_begin_rolls_for_who_did_not(client: TestClient, dice: FixedDice) -> None:
    with client.websocket_connect(WS) as gm, client.websocket_connect(WS) as pl:
        page = join(gm, "gm", "Master", gm=True)["page_id"]
        join(pl, "p1", "Aria")
        setup(gm, page, controller="p1")
        gm.send_json({"type": "combat.start"})
        recv(gm, "game")
        gm.send_json({"type": "combat.begin"})
        recv(gm, "game")
        assert not any(e.get("awaiting") for e in order())


def test_side_initiative_moves_a_whole_side(client: TestClient, dice: FixedDice) -> None:
    with client.websocket_connect(WS) as gm:
        page = join(gm, "gm", "Master", gm=True)["page_id"]
        setup(gm, page)
        gm.send_json({"type": "game.options", "patch": {"initiative_mode": "sides"}})
        recv(gm, "game")
        gm.send_json({"type": "combat.start"})
        recv(gm, "game")
        # Brom, a player character, is in the party; the goblins are foes.
        assert {e["object_id"]: e["side"] for e in order()} == {
            "h": "party",
            "g1": "hostile",
            "g2": "hostile",
        }
        gm.send_json({"type": "combat.begin"})
        recv(gm, "game")
        first = order()[0]["side"]
        gm.send_json({"type": "turn.next"})
        recv(gm, "game")
        assert order()[0]["side"] != first
        # Every creature of the active side tracks its movement.
        mover = "g1" if order()[0]["side"] == "hostile" else "h"
        gm.send_json({"type": "obj.update", "patches": [{"id": mover, "x": 315}]})
        until(gm, lambda: (entry(mover).get("moved") or 0) > 0)


def test_defeated_monsters_are_skipped(client: TestClient, dice: FixedDice) -> None:
    with client.websocket_connect(WS) as gm:
        page = join(gm, "gm", "Master", gm=True)["page_id"]
        setup(gm, page)
        gm.send_json({"type": "game.options", "patch": {"initiative_mode": "individual"}})
        recv(gm, "game")
        gm.send_json({"type": "combat.start"})
        recv(gm, "game")
        gm.send_json({"type": "combat.begin"})
        recv(gm, "game")
        gm.send_json({"type": "combat.apply", "token_ids": ["g2"], "amount": 50})
        recv(gm, "chat")
        seen = set()
        for _ in range(4):
            seen.add(order()[0]["object_id"])
            gm.send_json({"type": "turn.next"})
            recv(gm, "game")
        assert "g2" not in seen


def test_reroll_every_round(client: TestClient, dice: FixedDice) -> None:
    with client.websocket_connect(WS) as gm:
        page = join(gm, "gm", "Master", gm=True)["page_id"]
        setup(gm, page)
        gm.send_json({"type": "game.options", "patch": {"initiative_reroll": True}})
        recv(gm, "game")
        dice.face = 5
        gm.send_json({"type": "combat.start"})
        recv(gm, "game")
        gm.send_json({"type": "combat.begin"})
        recv(gm, "game")
        dice.face = 17
        rounds = []
        for _ in range(len(order())):
            gm.send_json({"type": "turn.next"})
            recv(gm, "game")
            rounds.append(server.game.settings["round"])
        assert server.game.settings["round"] == 2, rounds
        assert all(e["value"] == "17" for e in order())


def test_end_combat_sums_up_and_clears(client: TestClient, dice: FixedDice) -> None:
    with client.websocket_connect(WS) as gm:
        page = join(gm, "gm", "Master", gm=True)["page_id"]
        setup(gm, page)
        gm.send_json({"type": "combat.start"})
        recv(gm, "game")
        gm.send_json({"type": "combat.begin"})
        recv(gm, "game")
        gm.send_json({"type": "combat.apply", "token_ids": ["g1", "g2"], "amount": 50})
        recv(gm, "chat")
        gm.send_json(
            {"type": "effect.apply", "token_ids": ["h"], "preset": "bless", "source_id": "h"}
        )
        recv(gm, "chat")
        gm.send_json({"type": "combat.end"})
        msg = recv(gm, "chat")["message"]
        while not (msg.get("roll") or {}).get("template", {}).get("title") == "Combat over":
            msg = recv(gm, "chat")["message"]
        fields = dict(msg["roll"]["template"]["fields"])
        assert fields["Defeated"] == "Goblin 1, Goblin 2"
        assert fields["XP"] == "100 (100 each for 1)"
        assert order() == [] and server.game.settings["round"] == 0
        assert not server.objects["h"].props.get("effects")
