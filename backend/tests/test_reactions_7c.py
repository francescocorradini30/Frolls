"""Reactions triggered by other creatures' actions (rules depth stage 7c): Protection-like
Disadvantage on a hit near the bearer, Sentinel-like opportunity attacks when an enemy hits
someone else or takes Disengage, Shield against Magic Missile, Legendary Resistance against
Counterspell. Protection and Sentinel are not SRD: tested as homebrew blocks."""

from fastapi.testclient import TestClient

from app import compendium
from app.game.server import server
from app.rules5e.sheet import Sheet
from tests.conftest import FixedDice
from tests.test_actions import next_card
from tests.test_class_features import (
    attack_with,
    big,
    built,
    effect_names,
    hp_of,
    slots_used,
)
from tests.test_class_features_5c import with_spell
from tests.test_game import WS, join, recv, token
from tests.test_journal import create_character
from tests.test_reactions import options, react
from tests.test_reactions_7b import updated_card

HALT = {"name": "Halted", "duration": "1 round", "rounds": 1,
        "modifiers": [{"kind": "speed_set", "value": 0}]}  # fmt: skip


def guard(*features: dict) -> dict:
    """A tough creature on the party's side with the given reaction features."""
    sheet = big()
    sheet["features"] = list(features)
    return sheet


def protection() -> dict:
    return {"id": "prot", "name": "Protection", "source": "monster", "cost": "reaction",
            "use": {"kind": "disadvantage", "cost": "reaction", "on": "attacked_near"}}  # fmt: skip


def sentinel(on: str = "ally_hit") -> dict:
    return {"id": f"sent-{on}", "name": f"Sentinel {on}", "source": "monster",
            "cost": "reaction",
            "use": {"kind": "strike", "cost": "reaction", "on": on,
                    "effects": [{"to": "targets", "effect": HALT}]}}  # fmt: skip


def wizard() -> dict:
    sheet = built("wizard", 5)
    for key in ("srd-2024_shield", "srd-2024_counterspell"):
        if not any(s["ref"] == key for s in sheet["spells"]):
            sheet = with_spell(sheet, key, "wizard")
    return sheet


def scene(gm, hero: dict, goblin: dict, guard_sheet: dict | None = None) -> None:
    """Hero at (35, 35), the goblin next to it at (105, 35), the guard below the hero and
    next to both at (35, 105)."""
    page = join(gm, "gm", "Master", gm=True)["page_id"]
    create_character(gm, "pc", name="Hero", sheet=hero)
    create_character(gm, "gob", name="Goblin", sheet=goblin)
    objects = [
        {**token(page, "b", represents="pc", name="Hero"), "x": 35},
        {**token(page, "g", represents="gob", name="Goblin 1"), "x": 105},
    ]
    if guard_sheet is not None:
        create_character(gm, "grd", name="Guard", sheet=guard_sheet)
        objects.append(
            {**token(page, "p", represents="grd", name="Guard", disposition="party"),
             "x": 35, "y": 105}
        )  # fmt: skip
    gm.send_json({"type": "obj.create", "objects": objects})
    recv(gm, "obj.upsert")


def test_protection_turns_a_hit_into_a_miss(client: TestClient, dice: FixedDice) -> None:
    with client.websocket_connect(WS) as gm:
        scene(gm, wizard(), big(), guard(protection()))
        hp = hp_of()
        msg = attack_with(gm, "scim", actor="g", target="b")
        row = msg["roll"]["card"]["rows"][0]
        assert row["outcome"] == "hit" and hp_of() < hp
        prot = options(row)["Protection"]
        assert prot["by"] == "p" and prot["on"] == "attacked_near"
        dice.face = 1
        react(gm, msg, prot)
        updated = recv(gm, "chat.update")["message"]["roll"]["card"]["rows"][0]
        assert updated["outcome"] == "critical miss" and updated["natural"] == 1
        assert hp_of() == hp and "options" not in updated
        assert any("the attack misses" in n for n in updated["notes"])


def test_protection_with_the_same_die_still_hits(client: TestClient, dice: FixedDice) -> None:
    with client.websocket_connect(WS) as gm:
        scene(gm, wizard(), big(), guard(protection()))
        msg = attack_with(gm, "scim", actor="g", target="b")
        hp = hp_of()
        react(gm, msg, options(msg["roll"]["card"]["rows"][0])["Protection"])
        updated = recv(gm, "chat.update")["message"]["roll"]["card"]["rows"][0]
        assert updated["outcome"] == "hit" and hp_of() == hp
        assert any("still hits" in n for n in updated["notes"])


def test_protection_needs_the_bearer_near_the_target(client: TestClient, dice: FixedDice) -> None:
    with client.websocket_connect(WS) as gm:
        scene(gm, wizard(), big(), guard(protection()))
        gm.send_json({"type": "obj.update", "patches": [{"id": "p", "x": 455, "y": 455}]})
        recv(gm, "obj.upsert")
        msg = attack_with(gm, "scim", actor="g", target="b")
        assert "Protection" not in options(msg["roll"]["card"]["rows"][0])


def test_protection_takes_a_critical_hit_down(client: TestClient, dice: FixedDice) -> None:
    dice.face = 20
    with client.websocket_connect(WS) as gm:
        scene(gm, wizard(), big(), guard(protection()))
        hp = hp_of()
        msg = attack_with(gm, "scim", actor="g", target="b")
        row = msg["roll"]["card"]["rows"][0]
        assert row["outcome"] == "critical hit" and row["plain"]
        dice.face = 5
        react(gm, msg, options(row)["Protection"])
        updated = recv(gm, "chat.update")["message"]["roll"]["card"]["rows"][0]
        # 5 + 10 = 15 still reaches the wizard's AC: a hit, the damage rolled again plain.
        assert updated["outcome"] == "hit"
        assert hp_of() == hp - sum(d["total"] for d in updated["damage"])
        assert any("no longer critical" in n for n in updated["notes"])


def test_sentinel_strikes_an_enemy_that_hits_someone_else(
    client: TestClient, dice: FixedDice
) -> None:
    with client.websocket_connect(WS) as gm:
        scene(gm, wizard(), big(), guard(sentinel()))
        gm.send_json({"type": "combat.initiative", "token_ids": ["b", "g", "p"]})
        recv(gm, "chat")
        msg = attack_with(gm, "scim", actor="g", target="b")
        option = options(msg["roll"]["card"]["rows"][0])["Sentinel ally_hit"]
        assert option["by"] == "p" and option["at"] == "g"
        react(gm, msg, option)
        strike = next_card(gm)["roll"]["card"]
        assert strike["actor_id"] == "p" and strike["rows"][0]["token_id"] == "g"
        assert strike["rows"][0]["outcome"] == "hit" and strike["rows"][0]["effect"] == "Halted"
        assert "Halted" in effect_names("g")
        first = updated_card(gm, msg["id"])
        assert "Sentinel ally_hit" not in options(first["rows"][0])
        # One reaction: nothing more to offer this round on the next hit.
        again = attack_with(gm, "scim", actor="g", target="b")
        assert "Sentinel ally_hit" not in options(again["roll"]["card"]["rows"][0])


def test_sentinel_strikes_an_enemy_that_disengages(client: TestClient, dice: FixedDice) -> None:
    with client.websocket_connect(WS) as gm:
        scene(gm, wizard(), big(), guard(sentinel("disengage")))
        gm.send_json(
            {"type": "combat.act", "actor_id": "g",
             "action": {"kind": "standard", "id": "disengage"}, "targets": []}
        )  # fmt: skip
        msg = next_card(gm)
        option = msg["roll"]["card"]["options"][0]
        assert option["on"] == "disengage" and option["by"] == "p" and option["at"] == "g"
        gm.send_json(
            {"type": "combat.option", "card_id": msg["id"], "target_id": "g",
             "feature_id": option["id"]}
        )  # fmt: skip
        strike = next_card(gm)["roll"]["card"]
        assert strike["actor_id"] == "p" and strike["rows"][0]["outcome"] == "hit"
        assert "options" not in updated_card(gm, msg["id"])


def mage() -> dict:
    """A tough goblin that casts Magic Missile and Thunderwave, with Legendary Resistance."""
    sheet = big(legendary_resistance=1)
    sheet["spells"] = [
        {**compendium.get("spell", key)["spell"], "id": key.split("_")[1], "ref": key}
        for key in ("srd-2024_magic-missile", "srd-2024_thunderwave")
    ]
    sheet["spellcasting"] = {"ability": "int", "slots": {"1": {"max": 4, "used": 0}}}
    return sheet


def cast(gm, spell: str) -> dict:
    gm.send_json(
        {"type": "combat.act", "actor_id": "g",
         "action": {"kind": "spell", "id": spell, "slot": 1}, "targets": [{"id": "b"}]}
    )  # fmt: skip
    return next_card(gm)


def test_magic_missile_hits_and_shield_gives_it_back(client: TestClient, dice: FixedDice) -> None:
    with client.websocket_connect(WS) as gm:
        scene(gm, wizard(), mage())
        hp = hp_of()
        msg = cast(gm, "magic-missile")
        row = msg["roll"]["card"]["rows"][0]
        # Three darts at one creature.
        assert row["token_id"] == "b" and len(row["damage"]) == 3
        assert hp_of() == hp - sum(d["total"] for d in row["damage"])
        shield = options(row)["Shield"]
        assert shield.get("ward") and shield["slots"][0] == 1
        react(gm, msg, shield, 1)
        updated = recv(gm, "chat.update")["message"]["roll"]["card"]["rows"][0]
        assert hp_of() == hp and slots_used(1) == 1 and effect_names("b") == ["Shield"]
        assert any("no damage" in n for n in updated["notes"])
        # While Shield lasts, Magic Missile deals nothing.
        again = cast(gm, "magic-missile")["roll"]["card"]["rows"][0]
        assert hp_of() == hp and any("no damage" in n for n in again["notes"])


def test_legendary_resistance_against_counterspell(client: TestClient, dice: FixedDice) -> None:
    with client.websocket_connect(WS) as gm:
        scene(gm, wizard(), mage())
        hp = hp_of()
        msg = cast(gm, "thunderwave")
        assert hp_of() < hp
        option = msg["roll"]["card"]["options"][0]
        assert option["name"] == "Counterspell" and option["by"] == "b"
        gm.send_json(
            {"type": "combat.option", "card_id": msg["id"], "target_id": "g",
             "feature_id": option["id"], "slot": 3}
        )  # fmt: skip
        reply = next_card(gm)
        row = reply["roll"]["card"]["rows"][0]
        assert row["outcome"] == "failed" and row["lr"] == 1
        updated_card(gm, msg["id"])
        assert hp_of() == hp and slots_used(3) == 1
        gm.send_json(
            {"type": "combat.legendary_resistance", "card_id": reply["id"], "target_id": "g"}
        )
        first = updated_card(gm, msg["id"])
        # The thunder is back; the counterspell's slot stays spent.
        assert hp_of() < hp and slots_used(3) == 1
        assert first["countered"]["resisted"]
        assert server.objects["g"].props["npc"]["lr_used"] == 1
        # Undoing the counterspell's card takes both steps back: no counter, no resistance.
        gm.send_json({"type": "combat.undo", "card_id": reply["id"]})
        updated_card(gm, reply["id"])
        assert hp_of() < hp and slots_used(3) == 0
        assert (server.objects["g"].props.get("npc") or {}).get("lr_used", 0) == 0


def test_counterspell_reply_without_legendary_resistance_offers_none(
    client: TestClient, dice: FixedDice
) -> None:
    sheet = mage()
    sheet["legendary_resistance"] = 0
    with client.websocket_connect(WS) as gm:
        scene(gm, wizard(), sheet)
        msg = cast(gm, "thunderwave")
        counter_id = msg["roll"]["card"]["options"][0]["id"]
        gm.send_json(
            {"type": "combat.option", "card_id": msg["id"], "target_id": "g",
             "feature_id": counter_id, "slot": 3}
        )  # fmt: skip
        reply = next_card(gm)["roll"]["card"]
        assert "lr" not in reply["rows"][0] and "counters" not in reply
        assert Sheet.model_validate(server.characters["pc"].sheet).hp.current is not None
