"""Stage 9d: auras and turn traits. A monster's aura (Fire Aura, Stench) is a zone around it
from one of its features; Regeneration heals it at the start of its turns unless it took Acid
or Fire damage (a Troll even gets up from 0 hit points); Undead Fortitude may leave it at 1
HP; Bloodied traits work only at half hit points or fewer; a grappled creature escapes with
an action."""

from fastapi.testclient import TestClient

from app import compendium
from app.game.server import server
from app.rules5e import describe
from app.rules5e import effects as effects5e
from app.rules5e.effects import EffectDef
from tests.conftest import FixedDice
from tests.test_actions import goblin, next_card
from tests.test_class_features import (
    attack_with,
    effect_names,
    fight,
    next_turn,
    setup_with,
    tough,
)
from tests.test_game import WS, recv
from tests.test_monsters_9a import grabber, statuses


def with_trait(sheet: dict, name: str, passive: dict) -> dict:
    sheet["features"] = [
        *sheet.get("features", []),
        {"id": f"trait-{len(sheet.get('features', []))}", "name": name, "source": "monster",
         "text": "", "passive": {"name": name, "duration": "", "rounds": None, **passive}},
    ]  # fmt: skip
    return sheet


def fire_aura(**extra) -> dict:
    aura = {"when": ["source_turn_end"], "size_ft": 5, "damage": [["1d10", "fire"]], **extra}
    return with_trait(tough(), "Fire Aura", {"emanation": aura})


def stench() -> dict:
    return with_trait(
        tough(),
        "Stench",
        {"emanation": {"when": ["turn_start"], "size_ft": 5, "save": "con", "dc": 10,
                       "conditions": ["poisoned"], "immune_on_save": True}},
    )  # fmt: skip


def gob_hp(token_id: str = "g") -> int:
    return int(server.objects[token_id].props["bar1"]["value"])


def apply(ws, ids: list[str], amount: int, **extra) -> list[list[str]]:
    """Hit points changed by hand: the fields of its chat card."""
    ws.send_json({"type": "combat.apply", "token_ids": ids, "amount": amount, **extra})
    for _ in range(20):
        roll = recv(ws, "chat")["message"].get("roll") or {}
        if (roll.get("template") or {}).get("title") in ("Damage", "Healing"):
            return roll["template"]["fields"]
    raise AssertionError("no card")


def set_gob_hp(gm, value: int) -> None:
    bar = {**server.objects["g"].props["bar1"], "value": value}
    gm.send_json({"type": "obj.update", "patches": [{"id": "g", "props": {"bar1": bar}}]})
    recv(gm, "obj.upsert")


def to_goblin_turn(gm) -> None:
    fight(gm)
    next_turn(gm)
    assert server.game.turn_order[0]["object_id"] == "g"


def monster(name: str) -> dict:
    return next(m for m in compendium.entries("monster").values() if m["name"] == name)


def trait(name: str, trait_name: str) -> dict:
    return next(f for f in monster(name)["sheet"]["features"] if f["name"] == trait_name)


def test_compendium_traits_as_data() -> None:
    stink = trait("Ghast", "Stench")["passive"]["emanation"]
    assert stink["dc"] == 10 and stink["conditions"] == ["poisoned"] and stink["immune_on_save"]
    assert trait("Hezrou", "Stench")["passive"]["emanation"]["size_ft"] == 10
    assert trait("Salamander", "Fire Aura")["passive"]["emanation"]["affects"] == "enemies"
    assert trait("Pit Fiend", "Fear Aura")["passive"]["unless"] == ["incapacitated"]
    regen = trait("Troll", "Regeneration")["passive"]["triggers"][0]
    assert regen == {"on": "turn_start", "heal": "15", "unless_hurt": ["acid", "fire"],
                     "revive": True}  # fmt: skip
    assert trait("Oni", "Regeneration")["passive"]["triggers"][0]["needs_hp"]
    undying = trait("Zombie", "Undead Fortitude")["passive"]["modifiers"][0]
    assert undying["kind"] == "undying" and undying["types"] == ["radiant", "critical"]
    assert trait("Boar", "Bloodied Fury")["passive"]["bloodied"]
    tentacle = next(a for a in monster("Aboleth")["sheet"]["attacks"] if a["name"] == "Tentacle")
    assert tentacle["effects"][0]["effect"]["escape_dc"] == 14
    # The summaries read the new blocks.
    lines = describe.effect(EffectDef.model_validate(trait("Ghast", "Stench")["passive"]))
    assert any("Aura of 5 ft" in str(x["t"]) for x in lines)
    lines = describe.effect(EffectDef.model_validate(trait("Troll", "Regeneration")["passive"]))
    assert "bringing the bearer back" in str(lines[1]["t"])


def test_fire_aura_burns_those_next_to_it_at_the_end_of_its_turn(
    client: TestClient, dice: FixedDice
) -> None:
    with client.websocket_connect(WS) as gm:
        setup_with(gm, tough(), fire_aura())
        to_goblin_turn(gm)
        before = gob_hp("b")
        dice.face = 4
        gm.send_json({"type": "turn.next"})
        card = next_card(gm)["roll"]["card"]
        assert card["action"] == "Fire Aura"
        row = card["rows"][0]
        assert row["token_id"] == "b" and row["taken"] == 4
        assert gob_hp("b") == before - 4
        # The goblin itself is not burnt; the aura is not on its token as an effect.
        assert gob_hp() == 60 and effect_names("g") == []


def test_aura_off_once_dead(client: TestClient) -> None:
    with client.websocket_connect(WS) as gm:
        setup_with(gm, tough(), fire_aura())
        gob = server.objects["g"]
        assert [e.name for _, e in server._aura_zones(gob)] == ["Fire Aura"]
        dead = {"id": "g", "props": {"statuses": ["dead"]}}
        gm.send_json({"type": "obj.update", "patches": [dead]})
        recv(gm, "obj.upsert")
        assert server._aura_zones(server.objects["g"]) == []


def test_aura_off_while_incapacitated(client: TestClient) -> None:
    sheet = fire_aura()
    sheet["features"][0]["passive"]["unless"] = ["incapacitated"]
    with client.websocket_connect(WS) as gm:
        setup_with(gm, tough(), sheet)
        gm.send_json(
            {"type": "obj.update", "patches": [{"id": "g", "props": {"statuses": ["stunned"]}}]}
        )
        recv(gm, "obj.upsert")
        assert server._aura_zones(server.objects["g"]) == []


def test_stench_poisons_who_starts_its_turn_there_until_a_save_makes_it_immune(
    client: TestClient, dice: FixedDice
) -> None:
    with client.websocket_connect(WS) as gm:
        setup_with(gm, tough(), stench())
        dice.face = 1
        fight(gm)
        assert effect_names("b") == ["Stench"]
        assert "poisoned" in effects5e.conditions(server._modded(server.objects["b"]))
        # Poisoned until the start of the hero's next turn: then it saves again, and succeeds.
        dice.face = 20
        next_turn(gm)
        next_turn(gm)
        assert server.game.turn_order[0]["object_id"] == "b"
        assert effect_names("b") == ["Immune: Stench"]
        # Immune: no more saves.
        next_turn(gm)
        dice.face = 1
        next_turn(gm)
        assert effect_names("b") == ["Immune: Stench"]


def test_regeneration_stops_after_fire_damage(client: TestClient, dice: FixedDice) -> None:
    sheet = with_trait(
        tough(), "Regeneration",
        {"triggers": [{"on": "turn_start", "heal": "10", "unless_hurt": ["acid", "fire"]}]},
    )  # fmt: skip
    with client.websocket_connect(WS) as gm:
        setup_with(gm, tough(), sheet)
        fight(gm)
        set_gob_hp(gm, 30)
        next_turn(gm)
        assert gob_hp() == 40
        next_turn(gm)
        apply(gm, ["g"], 5, kind="damage", damage_type="fire")
        assert server._npc(server.objects["g"])["took"] == ["fire"]
        next_turn(gm)
        assert gob_hp() == 35
        # The types taken are forgotten at the start of its turn: next time it heals.
        assert server._npc(server.objects["g"])["took"] == []
        next_turn(gm)
        next_turn(gm)
        assert gob_hp() == 45


def test_a_troll_gets_up_from_0_unless_burnt(client: TestClient, dice: FixedDice) -> None:
    regen = {"triggers": [{"on": "turn_start", "heal": "15", "unless_hurt": ["fire"],
                           "revive": True}]}  # fmt: skip
    with client.websocket_connect(WS) as gm:
        setup_with(gm, tough(), with_trait(tough(), "Regeneration", regen))
        fight(gm)
        apply(gm, ["g"], 60, kind="damage", damage_type="slashing")
        assert "dead" in statuses("g")
        assert not server._defeated(server.objects["g"])
        next_turn(gm)
        assert server.game.turn_order[0]["object_id"] == "g"
        assert gob_hp() == 15 and "dead" not in statuses("g")
        next_turn(gm)
        apply(gm, ["g"], 15, kind="damage", damage_type="fire")
        next_turn(gm)
        # Burnt: it starts its turn at 0 and doesn't regenerate, so it dies for good.
        assert gob_hp() == 0 and "dead" in statuses("g")
        assert server._defeated(server.objects["g"])


def test_oni_regeneration_needs_a_hit_point(client: TestClient, dice: FixedDice) -> None:
    regen = {"triggers": [{"on": "turn_start", "heal": "10", "needs_hp": True}]}
    with client.websocket_connect(WS) as gm:
        setup_with(gm, tough(), with_trait(tough(), "Regeneration", regen))
        fight(gm)
        apply(gm, ["g"], 60, kind="damage")
        assert server._defeated(server.objects["g"])


def undead() -> dict:
    return with_trait(
        tough(), "Undead Fortitude",
        {"modifiers": [{"kind": "undying", "value": 5, "types": ["radiant", "critical"],
                        "filter": {"abilities": ["con"]}}]},
    )  # fmt: skip


def test_undead_fortitude_leaves_the_zombie_at_1(client: TestClient, dice: FixedDice) -> None:
    with client.websocket_connect(WS) as gm:
        setup_with(gm, tough(), undead())
        set_gob_hp(gm, 5)
        dice.face = 20
        # Constitution save DC 5 + 10.
        fields = apply(gm, ["g"], 10, kind="damage", damage_type="slashing")
        assert gob_hp() == 1 and "dead" not in statuses("g")
        assert "drops to 1 hit point instead" in str(fields)
        # Radiant damage: no save.
        apply(gm, ["g"], 5, kind="damage", damage_type="radiant")
        assert gob_hp() == 0 and "dead" in statuses("g")


def test_undead_fortitude_fails_on_a_low_save(client: TestClient, dice: FixedDice) -> None:
    with client.websocket_connect(WS) as gm:
        setup_with(gm, tough(), undead())
        set_gob_hp(gm, 5)
        dice.face = 2
        apply(gm, ["g"], 10, kind="damage", damage_type="slashing")
        assert gob_hp() == 0 and "dead" in statuses("g")


def test_undead_fortitude_not_against_a_critical_hit(client: TestClient, dice: FixedDice) -> None:
    with client.websocket_connect(WS) as gm:
        setup_with(gm, tough(), undead())
        set_gob_hp(gm, 5)
        dice.face = 20
        apply(gm, ["g"], 10, kind="damage", damage_type="slashing", critical=True)
        assert "dead" in statuses("g")


def test_bloodied_fury_only_at_half_hit_points(client: TestClient) -> None:
    sheet = with_trait(
        tough(), "Bloodied Fury",
        {"bloodied": True, "modifiers": [{"kind": "advantage", "filter": {"rolls": ["attack"]}}]},
    )  # fmt: skip
    with client.websocket_connect(WS) as gm:
        setup_with(gm, tough(), sheet)
        names = lambda: [e.name for e in server._modded(server.objects["g"])]  # noqa: E731
        assert "Bloodied Fury" not in names()
        set_gob_hp(gm, 30)
        assert "Bloodied Fury" in names()


def escape(gm, actor: str = "b") -> dict:
    gm.send_json(
        {"type": "combat.act", "actor_id": actor, "action": {"kind": "standard", "id": "escape"},
         "targets": []}
    )  # fmt: skip
    return next_card(gm)["roll"]["card"]


def test_escape_a_grapple_with_an_action(client: TestClient, dice: FixedDice) -> None:
    sheet = grabber()
    sheet["attacks"][0]["effects"][0]["effect"]["escape_dc"] = 12
    with client.websocket_connect(WS) as gm:
        setup_with(gm, goblin(), sheet)
        attack_with(gm, "scim", actor="g", target="b")
        assert "grappled" in statuses("b")
        dice.face = 2
        row = escape(gm)["rows"][0]
        assert row["outcome"] == "failed" and row["dc"] == 12
        assert "grappled" in statuses("b")
        dice.face = 20
        row = escape(gm)["rows"][0]
        assert row["outcome"] == "saved" and row["removed"] == ["grappled"]
        assert "grappled" not in statuses("b") and effect_names("b") == []


def test_the_grapple_action_sets_the_escape_dc(client: TestClient, dice: FixedDice) -> None:
    with client.websocket_connect(WS) as gm:
        setup_with(gm, goblin(), goblin())
        dice.face = 1
        gm.send_json(
            {"type": "combat.act", "actor_id": "g", "action": {"kind": "standard", "id": "grapple"},
             "targets": [{"id": "b"}]}
        )  # fmt: skip
        next_card(gm)
        effect = server.objects["b"].props["effects"][0]
        # 8 + Strength modifier + Proficiency Bonus of the grappler.
        assert effect["escape_dc"] == server._holds(server.objects["b"])[0][1]


def test_nothing_to_escape(client: TestClient) -> None:
    with client.websocket_connect(WS) as gm:
        setup_with(gm, goblin(), goblin())
        gm.send_json(
            {"type": "combat.act", "actor_id": "b", "action": {"kind": "standard", "id": "escape"},
             "targets": []}
        )  # fmt: skip
        assert "nothing holds" in recv(gm, "error")["detail"]
