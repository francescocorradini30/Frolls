"""Reactions offered on combat cards (rules depth stage 7a): Shield and a monster's Parry
turn a hit into a miss, Hellish Rebuke answers damage, one reaction per round."""

from fastapi.testclient import TestClient

from app import compendium
from app.game.server import server
from app.rules5e.sheet import Sheet
from tests.conftest import FixedDice
from tests.test_actions import goblin
from tests.test_class_features import (
    attack_with,
    big,
    built,
    effect_names,
    fight,
    gob_hp,
    hp_of,
    setup_with,
    slots_used,
    tough,
)
from tests.test_class_features_5c import with_spell
from tests.test_game import WS, recv


def parry(bonus: int = 2) -> dict:
    sheet = goblin()
    sheet["hp"] = {"current": 60, "max": 60, "temp": 0}
    sheet["features"] = [
        {"id": "parry", "name": "Parry", "source": "monster", "cost": "reaction",
         "use": {"kind": "ac", "formula": str(bonus), "cost": "reaction", "on": "hit_by",
                 "attack": {"attacks": ["melee"]}}}
    ]  # fmt: skip
    return sheet


def options(row: dict) -> dict[str, dict]:
    return {o["name"]: o for o in row.get("options") or []}


def react(gm, msg: dict, option: dict, slot: int | None = None, row: int = 0) -> None:
    gm.send_json(
        {"type": "combat.option", "card_id": msg["id"], "target_id": "b",
         "feature_id": option["id"], "row": row, **({"slot": slot} if slot else {})}
    )  # fmt: skip


def wizard() -> dict:
    sheet = built("wizard", 3)
    if not any(s["name"] == "Shield" for s in sheet["spells"]):
        sheet = with_spell(sheet, "srd-2024_shield", "wizard")
    return sheet


def test_shield_turns_a_hit_into_a_miss(client: TestClient, dice: FixedDice) -> None:
    with client.websocket_connect(WS) as gm:
        setup_with(gm, wizard())
        hp = hp_of()
        msg = attack_with(gm, "scim", actor="g", target="b")
        row = msg["roll"]["card"]["rows"][0]
        assert row["outcome"] == "hit" and hp_of() == hp - 8
        shield = options(row)["Shield"]
        assert shield["on"] == "hit_by" and shield["slots"][0] == 1
        react(gm, msg, shield, 1)
        updated = recv(gm, "chat.update")["message"]["roll"]["card"]["rows"][0]
        assert updated["outcome"] == "miss" and updated["damage"] == []
        assert hp_of() == hp and slots_used(1) == 1
        assert effect_names("b") == ["Shield"]
        assert any("the attack misses" in n for n in updated["notes"])
        # The +5 stays until the start of the wizard's next turn.
        again = attack_with(gm, "scim", actor="g", target="b")["roll"]["card"]["rows"][0]
        assert again["outcome"] == "miss"


def test_shield_against_a_critical_hit_still_hits(client: TestClient, dice: FixedDice) -> None:
    dice.face = 20
    with client.websocket_connect(WS) as gm:
        setup_with(gm, wizard())
        msg = attack_with(gm, "scim", actor="g", target="b")
        row = msg["roll"]["card"]["rows"][0]
        assert row["outcome"] == "critical hit"
        react(gm, msg, options(row)["Shield"], 1)
        updated = recv(gm, "chat.update")["message"]["roll"]["card"]["rows"][0]
        assert updated["outcome"] == "critical hit"
        assert any("still hits" in n for n in updated["notes"])


def test_parry_raises_ac_against_one_melee_hit(client: TestClient, dice: FixedDice) -> None:
    with client.websocket_connect(WS) as gm:
        # The hero is a goblin too: 10 + 4 = 14 against AC 13, then 15 with Parry.
        setup_with(gm, goblin(), parry())
        msg = attack_with(gm, "scim")
        row = msg["roll"]["card"]["rows"][0]
        assert row["outcome"] == "hit" and gob_hp() == 52
        react(gm, msg, options(row)["Parry"])
        updated = recv(gm, "chat.update")["message"]["roll"]["card"]["rows"][0]
        assert updated["outcome"] == "miss" and updated["ac"] == 15
        assert gob_hp() == 60
        # Only against the attack that hit: the next one is against AC 13 again.
        again = attack_with(gm, "scim")["roll"]["card"]["rows"][0]
        assert again["outcome"] == "hit" and again["ac"] == 13


def test_parry_needs_its_reaction_in_combat(client: TestClient, dice: FixedDice) -> None:
    with client.websocket_connect(WS) as gm:
        setup_with(gm, goblin(), parry(1))
        fight(gm)
        msg = attack_with(gm, "scim")
        react(gm, msg, options(msg["roll"]["card"]["rows"][0])["Parry"])
        updated = recv(gm, "chat.update")["message"]["roll"]["card"]["rows"][0]
        # 14 against 14: still a hit.
        assert updated["outcome"] == "hit" and "options" not in updated
        entry = next(e for e in server.game.turn_order if e["object_id"] == "g")
        assert entry["used"]["reaction"]
        again = attack_with(gm, "scim")["roll"]["card"]["rows"][0]
        assert "Parry" not in options(again)


def test_compendium_parry_is_a_feature() -> None:
    knight = Sheet.model_validate(compendium.get("monster", "srd-2024_knight")["sheet"])
    parry_ = next(f for f in knight.features if f.name == "Parry")
    assert parry_.use and parry_.use.kind == "ac" and parry_.use.formula == "2"
    assert parry_.use.on == "hit_by" and parry_.use.attack is not None
    assert "Reaction — Parry" not in knight.notes


def test_hellish_rebuke_answers_damage(client: TestClient, dice: FixedDice) -> None:
    warlock = with_spell(built("warlock", 3), "srd-2024_hellish-rebuke", "warlock")
    with client.websocket_connect(WS) as gm:
        setup_with(gm, warlock, big())
        fight(gm)
        msg = attack_with(gm, "scim", actor="g", target="b")
        row = msg["roll"]["card"]["rows"][0]
        rebuke = options(row)["Hellish Rebuke"]
        assert rebuke["on"] == "damaged" and rebuke["at"] == "g"
        react(gm, msg, rebuke)
        card = recv(gm, "chat")["message"]["roll"]["card"]
        assert card["actor_id"] == "b" and "Hellish Rebuke" in str(card["action"])
        assert card["rows"][0]["token_id"] == "g" and gob_hp() < 200
        updated = recv(gm, "chat.update")["message"]["roll"]["card"]["rows"][0]
        assert "options" not in updated
        assert server.characters["pc"].sheet["spellcasting"]["pact"]["used"] == 1
        entry = next(e for e in server.game.turn_order if e["object_id"] == "b")
        assert entry["used"]["reaction"] and not entry["used"].get("action")
        # One reaction per round: the next hit offers nothing.
        again = attack_with(gm, "scim", actor="g", target="b")["roll"]["card"]["rows"][0]
        assert "Hellish Rebuke" not in options(again)


def test_no_rebuke_when_dropped_to_zero(client: TestClient, dice: FixedDice) -> None:
    warlock = with_spell(built("warlock", 3), "srd-2024_hellish-rebuke", "warlock")
    warlock["hp"] = {"current": 5, "max": 30, "temp": 0}
    with client.websocket_connect(WS) as gm:
        setup_with(gm, warlock, tough())
        row = attack_with(gm, "scim", actor="g", target="b")["roll"]["card"]["rows"][0]
        assert hp_of() == 0 and "Hellish Rebuke" not in options(row)


def test_reaction_undone_with_the_card(client: TestClient, dice: FixedDice) -> None:
    with client.websocket_connect(WS) as gm:
        setup_with(gm, wizard())
        hp = hp_of()
        msg = attack_with(gm, "scim", actor="g", target="b")
        react(gm, msg, options(msg["roll"]["card"]["rows"][0])["Shield"], 1)
        recv(gm, "chat.update")
        gm.send_json({"type": "combat.undo", "card_id": msg["id"]})
        # One update per step undone (the Shield, then the attack).
        card = recv(gm, "chat.update")["message"]["roll"]["card"]
        while not card["undone_by"]:
            card = recv(gm, "chat.update")["message"]["roll"]["card"]
        assert hp_of() == hp and slots_used(1) == 0 and effect_names("b") == []
