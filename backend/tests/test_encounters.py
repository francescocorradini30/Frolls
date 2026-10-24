"""Prepared encounters: saved for the GM only, placed as one group, revealed into combat."""

from fastapi.testclient import TestClient

from app.game.server import server
from app.game.server.encounters import spiral
from app.rules5e.data import ENCOUNTER_BUDGET
from tests.test_game import WS, join, recv


def test_budget_table_and_spiral() -> None:
    assert ENCOUNTER_BUDGET[1] == (50, 75, 100)
    assert ENCOUNTER_BUDGET[5] == (500, 750, 1100)
    assert ENCOUNTER_BUDGET[20] == (6400, 13200, 22000)
    cells = spiral()
    first = [next(cells) for _ in range(9)]
    assert first[0] == (0, 0) and len(set(first)) == 9
    assert all(max(abs(x), abs(y)) == 1 for x, y in first[1:])


def save(gm) -> None:
    gm.send_json(
        {
            "type": "encounter.save",
            "id": "e1",
            "name": "Cave mouth",
            "monsters": [["srd-2024_goblin-warrior", 3], ["srd-2024_ogre", 1]],
        }
    )
    recv(gm, "game")


def test_encounters_never_reach_players(client: TestClient) -> None:
    with client.websocket_connect(WS) as gm, client.websocket_connect(WS) as pl:
        join(gm, "gm", "Master", gm=True)
        join(pl, "p1", "Aria")
        save(gm)
        assert recv(pl, "game")["game"]["settings"].get("encounters") is None
        assert server.game.settings["encounters"][0]["name"] == "Cave mouth"


def test_place_is_one_event_and_reveal_starts_combat(client: TestClient) -> None:
    with client.websocket_connect(WS) as gm:
        page = join(gm, "gm", "Master", gm=True)["page_id"]
        save(gm)
        before = server.seq
        gm.send_json({"type": "encounter.place", "id": "e1", "page_id": page, "x": 400, "y": 400})
        recv(gm, "obj.upsert")
        placed = [o for o in server.objects.values() if o.props.get("encounter") == "e1"]
        assert len(placed) == 4 and all(o.layer == "gm" for o in placed)
        names = sorted(o.props["name"] for o in placed)
        assert names == ["Goblin Warrior 1", "Goblin Warrior 2", "Goblin Warrior 3", "Ogre 1"]
        # No two creatures overlap.
        boxes = [(o.x - o.width / 2, o.y - o.height / 2, o.width) for o in placed]
        for i, a in enumerate(boxes):
            for b in boxes[i + 1 :]:
                assert (
                    a[0] + a[2] <= b[0] or b[0] + b[2] <= a[0]
                    or a[1] + a[2] <= b[1] or b[1] + b[2] <= a[1]
                )  # fmt: skip
        # The tokens are one event (after the journal NPCs and their folder): one undo.
        assert server.seq > before
        gm.send_json({"type": "undo"})
        recv(gm, "obj.removed")
        assert not [o for o in server.objects.values() if o.props.get("encounter") == "e1"]

        gm.send_json({"type": "encounter.place", "id": "e1", "page_id": page, "x": 400, "y": 400})
        recv(gm, "obj.upsert")
        gm.send_json({"type": "encounter.reveal", "id": "e1"})
        recv(gm, "obj.upsert")
        placed = [o for o in server.objects.values() if o.props.get("encounter") == "e1"]
        assert all(o.layer == "objects" for o in placed)
        for _ in range(10):
            if len(server.game.turn_order) == 4:
                break
            recv(gm, "game")
        assert {e["object_id"] for e in server.game.turn_order} == {o.id for o in placed}
