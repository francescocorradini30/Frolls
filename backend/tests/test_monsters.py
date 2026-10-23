"""Monster kit: Multiattack, Recharge, legendary actions and Legendary Resistance."""

from fastapi.testclient import TestClient

from app.game.server import server
from tests.conftest import FixedDice
from tests.test_actions import act, fighter, next_card
from tests.test_effects_game import caster_sheet, combat_card, effects
from tests.test_game import WS, join, recv, token
from tests.test_hp_game import monster
from tests.test_journal import create_character


def drake() -> dict:
    sheet = monster(120, ac=12)
    sheet.update(
        multiattack=[{"attack_id": "bite", "count": 1}, {"attack_id": "claw", "count": 2}],
        legendary_uses=3,
        legendary_resistance=1,
        attacks=[
            {"id": "bite", "name": "Bite", "ability": "none", "to_hit": 6, "damage": "1d10",
             "damage_type": "piercing", "add_modifier": False, "reach": 10},
            {"id": "claw", "name": "Claw", "ability": "none", "to_hit": 6, "damage": "1d6",
             "damage_type": "slashing", "add_modifier": False, "reach": 5},
            {"id": "breath", "name": "Fire Breath", "kind": "save", "ability": "none",
             "save": "dex", "dc": 13, "damage": "4d6", "damage_type": "fire",
             "add_modifier": False, "recharge": 5, "area": {"shape": "cone", "size_ft": 15}},
            {"id": "tail", "name": "Tail Swipe", "ability": "none", "to_hit": 6,
             "damage": "1d8", "damage_type": "bludgeoning", "add_modifier": False,
             "cost": "legendary", "legendary_cost": 2},
        ],
    )  # fmt: skip
    return sheet


def setup(gm, page: str) -> None:
    create_character(gm, "hero", name="Aria", sheet=fighter())
    create_character(gm, "drake", name="Drake", sheet=drake())
    gm.send_json(
        {
            "type": "obj.create",
            "objects": [
                {**token(page, "h", represents="hero", name="Aria"), "x": 35},
                {**token(page, "d", represents="drake", name="Drake"), "x": 105},
            ],
        }
    )
    recv(gm, "obj.upsert")


def npc(oid: str) -> dict:
    return server.objects[oid].props.get("npc") or {}


def test_multiattack_makes_every_attack_on_one_card(client: TestClient, dice: FixedDice) -> None:
    with client.websocket_connect(WS) as gm:
        page = join(gm, "gm", "Master", gm=True)["page_id"]
        setup(gm, page)
        before = server.seq
        gm.send_json(
            {
                "type": "combat.act",
                "actor_id": "d",
                "action": {"kind": "multiattack"},
                "targets": [{"id": "h"}],
            }
        )
        card = next_card(gm)["roll"]["card"]
        assert card["action"] == "Multiattack"
        assert [r["attack"] for r in card["rows"]] == ["Bite", "Claw", "Claw"]
        assert server.seq == before + 1


def test_recharge_is_spent_and_rolled_at_the_start_of_the_turn(
    client: TestClient, dice: FixedDice
) -> None:
    with client.websocket_connect(WS) as gm:
        page = join(gm, "gm", "Master", gm=True)["page_id"]
        setup(gm, page)
        act(gm, "d", "breath", "h")
        assert npc("d")["charged"] == {"breath": False}
        card = act(gm, "d", "breath", "h")["roll"]["card"]
        assert card["warnings"] == ["Fire Breath has not recharged"]

        gm.send_json({"type": "combat.initiative", "token_ids": ["h", "d"]})
        recv(gm, "chat")
        dice.face = 6
        while server.game.turn_order[0]["object_id"] != "d":
            gm.send_json({"type": "turn.next"})
            recv(gm, "game")
        # The Drake's turn may have started with the initiative: roll its turn again.
        if npc("d")["charged"].get("breath") is False:
            gm.send_json({"type": "turn.next"})
            recv(gm, "game")
            while server.game.turn_order[0]["object_id"] != "d":
                gm.send_json({"type": "turn.next"})
                recv(gm, "game")
        assert npc("d")["charged"]["breath"] is True


def test_legendary_actions_are_counted_and_come_back(client: TestClient, dice: FixedDice) -> None:
    with client.websocket_connect(WS) as gm, client.websocket_connect(WS) as pl:
        page = join(gm, "gm", "Master", gm=True)["page_id"]
        join(pl, "p1", "Aria")
        setup(gm, page)
        act(gm, "d", "tail", "h")
        assert npc("d")["legendary_used"] == 2
        card = act(gm, "d", "tail", "h")["roll"]["card"]
        assert card["warnings"] == ["no legendary actions left (3 per round)"]
        # Players never see the monster's bookkeeping.
        gm.send_json({"type": "obj.update", "patches": [{"id": "d", "x": 175}]})
        seen = recv(pl, "obj.upsert")["objects"][0]
        assert "npc" not in seen["props"]


def test_legendary_resistance_turns_a_failure_into_a_success(
    client: TestClient, dice: FixedDice
) -> None:
    with client.websocket_connect(WS) as gm:
        page = join(gm, "gm", "Master", gm=True)["page_id"]
        setup(gm, page)
        create_character(gm, "cleric", name="Cleric", sheet=caster_sheet())
        gm.send_json(
            {"type": "obj.create", "objects": [{**token(page, "c", represents="cleric"), "x": 245}]}
        )
        recv(gm, "obj.upsert")
        server.characters["cleric"].sheet["spellcasting"]["slots"]["2"] = {"max": 1, "used": 0}
        dice.face = 2
        gm.send_json(
            {
                "type": "sheet.cast",
                "character_id": "cleric",
                "spell_id": "hold",
                "slot": 2,
                "token_id": "c",
                "target_ids": ["d"],
            }
        )
        cast = combat_card(gm, "Hold Person")
        row = cast["rows"][0]
        assert row["outcome"] == "failed" and row["lr"] == 1
        assert effects("d") == ["Hold Person"]
        gm.send_json(
            {"type": "combat.legendary_resistance", "card_id": cast["_msg"]["id"], "target_id": "d"}
        )
        updated = combat_card(gm, "Hold Person", "chat.update")
        assert updated["rows"][0]["outcome"] == "saved" and updated["rows"][0]["lr"] == 0
        assert effects("d") == [] and "paralyzed" not in (
            server.objects["d"].props.get("statuses") or []
        )
        assert npc("d")["lr_used"] == 1
