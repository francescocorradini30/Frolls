"""Standard actions and opportunity attacks."""

from fastapi.testclient import TestClient

from app.game.server import server
from tests.conftest import FixedDice
from tests.test_actions import fighter, goblin, next_card
from tests.test_effects_game import effects
from tests.test_game import WS, join, recv, token
from tests.test_journal import create_character


def setup(gm, page: str) -> None:
    create_character(gm, "hero", name="Aria", sheet=fighter())
    create_character(gm, "gob", name="Goblin", sheet=goblin())
    gm.send_json(
        {
            "type": "obj.create",
            "objects": [
                {**token(page, "h", represents="hero", name="Aria", controlled_by=["gm"]), "x": 35},
                {**token(page, "g", represents="gob", name="Goblin 1"), "x": 105},
            ],
        }
    )
    recv(gm, "obj.upsert")


def standard(ws, actor: str, what: str, *targets: str) -> dict:
    ws.send_json(
        {
            "type": "combat.act",
            "actor_id": actor,
            "action": {"kind": "standard", "id": what},
            "targets": [{"id": t} for t in targets],
        }
    )
    return next_card(ws)["roll"]["card"]


def test_dodge_disengage_and_shove(client: TestClient, dice: FixedDice) -> None:
    with client.websocket_connect(WS) as gm:
        page = join(gm, "gm", "Master", gm=True)["page_id"]
        setup(gm, page)
        standard(gm, "h", "dodge")
        assert effects("h") == ["Dodge"]
        standard(gm, "h", "disengage")
        assert "Disengage" in effects("h")
        dice.face = 2  # the goblin fails its save against the shove
        card = standard(gm, "h", "shove", "g")
        assert card["rows"][0]["outcome"] == "failed"
        assert "prone" in server.objects["g"].props["statuses"]
        dice.face = 2
        standard(gm, "h", "grapple", "g")
        assert "grappled" in server.objects["g"].props["statuses"]


def test_leaving_reach_offers_an_opportunity_attack(client: TestClient, dice: FixedDice) -> None:
    with client.websocket_connect(WS) as gm:
        page = join(gm, "gm", "Master", gm=True)["page_id"]
        setup(gm, page)
        gm.send_json({"type": "combat.start", "token_ids": ["h", "g"]})
        recv(gm, "game")
        gm.send_json({"type": "combat.begin"})
        recv(gm, "game")
        gm.send_json({"type": "obj.update", "patches": [{"id": "h", "x": 385}]})
        prompt = recv(gm, "combat.prompt")["prompt"]
        assert prompt["actor_id"] == "g" and prompt["target_id"] == "h"
        assert prompt["attack_id"] == "scim"
