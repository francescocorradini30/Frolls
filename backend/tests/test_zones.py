"""Zones (rules depth stage 8): spells that stay on the map. Their area lasts as long as an
effect on the caster; creatures are affected again when they enter it, when the area
following its caster reaches them, at the start or end of their turns there, once per turn."""

from fastapi.testclient import TestClient

from app import compendium
from app.game.server import server
from app.rules5e import zones as zones5e
from app.rules5e.describe import spell as describe_spell
from app.rules5e.geometry import Box, Shape
from app.rules5e.sheet import Sheet, SpellDef
from tests.conftest import FixedDice
from tests.test_actions import next_card
from tests.test_class_features import (
    big,
    built,
    effect_names,
    fight,
    gob_hp,
    next_turn,
    setup_with,
    slots_used,
)
from tests.test_class_features_5c import with_spell
from tests.test_game import WS, recv

CELL = 70


def caster(key: str, cls: str = "cleric", level: int = 9) -> dict:
    return with_spell(built(cls, level), key, cls)


def cast(gm, name: str, slot: int, point: tuple[float, float] | None = None, targets=()) -> dict:
    sheet = Sheet.model_validate(server.characters["pc"].sheet)
    spell = next(s for s in sheet.spells if s.name == name)
    msg = {"type": "combat.act", "actor_id": "b",
           "action": {"kind": "spell", "id": spell.id, "slot": slot},
           "targets": [{"id": t} for t in targets]}  # fmt: skip
    if point:
        msg["point"] = {"x": point[0], "y": point[1]}
    gm.send_json(msg)
    return next_card(gm)


def move(gm, token_id: str, x: float, y: float = 35) -> None:
    gm.send_json({"type": "obj.update", "patches": [{"id": token_id, "x": x, "y": y}]})
    recv(gm, "obj.upsert")


def zone_effect(token_id: str = "b") -> dict | None:
    effects = server.objects[token_id].props.get("effects") or []
    return next((e for e in effects if e.get("zone")), None)


def far() -> float:
    return 35 + CELL * 8


def test_pure_helpers() -> None:
    assert zones5e.rounds_of("1 minute") == 10
    assert zones5e.rounds_of("Up to 10 minutes") == 100
    assert zones5e.rounds_of("8 hours") is None and zones5e.rounds_of("instantaneous") is None
    path = zones5e.samples([(0, 0), (140, 0)], CELL)
    assert path[0] == (0, 0) and path[-1] == (140, 0) and len(path) == 5
    shape = Shape("circle", 350, 35, 105)
    through = [(Box(x, 35, CELL, CELL), shape) for x, _ in zones5e.samples([(35, 0), (665, 0)], CELL)]
    assert zones5e.entered(through, CELL)  # passing through counts
    inside = [(Box(350, 35, CELL, CELL), shape), (Box(420, 35, CELL, CELL), shape)]
    assert not zones5e.entered(inside, CELL)  # moving within doesn't


def test_srd_zone_spells_and_summary() -> None:
    sg = SpellDef.model_validate(compendium.get("spell", "srd-2024_spirit-guardians")["spell"])
    assert sg.zone and sg.zone.follows and sg.zone.affects == "enemies"
    assert "cast" not in sg.zone.when
    moon = SpellDef.model_validate(compendium.get("spell", "srd-2024_moonbeam")["spell"])
    assert moon.area and moon.area.shape == "cylinder" and moon.zone
    web = SpellDef.model_validate(compendium.get("spell", "srd-2024_web")["spell"])
    assert web.zone and web.zone.leave_ends and not web.damage
    lines = [str(x["t"]) for x in describe_spell(sg)]
    assert any("Stays on the map" in line for line in lines)
    assert "The area moves with the caster" in lines


def test_spirit_guardians_hits_who_enters_once_and_follows(
    client: TestClient, dice: FixedDice
) -> None:
    with client.websocket_connect(WS) as gm:
        setup_with(gm, caster("srd-2024_spirit-guardians"), big())
        move(gm, "g", far())
        card = cast(gm, "Spirit Guardians", 3)["roll"]["card"]
        # Nobody in it yet: no save; the zone is on the caster, concentrating.
        assert not card["rows"] and slots_used(3) == 1
        effect = zone_effect()
        assert effect and effect["concentration_of"] == "b" and effect["zone"]["follows"]
        assert server.objects["b"].props["concentrating"]["name"] == "Spirit Guardians"
        hp = gob_hp()
        # The goblin walks in: Wisdom save, 3d8 Radiant (fails with 10 on the die).
        move(gm, "g", 35 + CELL * 3)
        hit = next_card(gm)["roll"]["card"]
        assert hit["action"] == "Spirit Guardians" and "enters" in hit["notes"][0]
        assert hit["rows"][0]["token_id"] == "g" and hit["rows"][0]["outcome"] == "failed"
        assert gob_hp() == hp - 24
        # Out of combat every entry counts; the caster walking up to it does too.
        move(gm, "g", far())
        move(gm, "b", far() - CELL * 3)
        reach = next_card(gm)["roll"]["card"]
        assert "reaches" in reach["notes"][0] and gob_hp() == hp - 48


def test_once_per_turn_and_end_of_turn(client: TestClient, dice: FixedDice) -> None:
    with client.websocket_connect(WS) as gm:
        setup_with(gm, caster("srd-2024_spirit-guardians"), big())
        move(gm, "g", far())
        fight(gm)
        cast(gm, "Spirit Guardians", 3)
        hp = gob_hp()
        move(gm, "g", 35 + CELL * 2)
        next_card(gm)
        move(gm, "g", far())
        move(gm, "g", 35 + CELL * 2)
        # Same turn: no second save.
        assert gob_hp() == hp - 24
        next_turn(gm)  # the goblin's turn
        assert gob_hp() == hp - 24
        next_turn(gm)  # it ends its turn inside
        card = next_card(gm)["roll"]["card"]
        assert "ends its turn" in card["notes"][0] and gob_hp() == hp - 48


def test_moonbeam_affects_those_inside_when_cast(client: TestClient, dice: FixedDice) -> None:
    with client.websocket_connect(WS) as gm:
        setup_with(gm, caster("srd-2024_moonbeam", "druid", 5), big())
        move(gm, "g", far())
        hp = gob_hp()
        card = cast(gm, "Moonbeam", 2, (far(), 35), ["g"])["roll"]["card"]
        assert card["rows"][0]["token_id"] == "g" and gob_hp() == hp - 20
        zone = zone_effect()["zone"]
        assert (zone["x"], zone["y"]) == (far(), 35) and not zone["follows"]
        # Its own caster can be caught in it (fixed area, affects everyone).
        move(gm, "b", far() - CELL)
        assert next_card(gm)["roll"]["card"]["rows"][0]["token_id"] == "b"


def test_zone_ends_with_concentration_and_with_undo(client: TestClient, dice: FixedDice) -> None:
    with client.websocket_connect(WS) as gm:
        setup_with(gm, caster("srd-2024_spirit-guardians"), big())
        move(gm, "g", far())
        msg = cast(gm, "Spirit Guardians", 3)
        gm.send_json({"type": "combat.undo", "card_id": msg["id"]})
        recv(gm, "obj.upsert")
        assert zone_effect() is None and slots_used(3) == 0
        cast(gm, "Spirit Guardians", 3)
        assert zone_effect() is not None
        gm.send_json({"type": "effect.end_concentration", "token_id": "b"})
        recv(gm, "obj.upsert")
        assert zone_effect() is None
        hp = gob_hp()
        move(gm, "g", 35 + CELL * 2)
        assert gob_hp() == hp


def test_web_restrains_while_inside(client: TestClient, dice: FixedDice) -> None:
    with client.websocket_connect(WS) as gm:
        setup_with(gm, caster("srd-2024_web", "wizard", 5), big())
        move(gm, "g", far())
        cast(gm, "Web", 2, (far() + CELL * 4, 35))
        move(gm, "g", far() + CELL * 4)
        card = next_card(gm)["roll"]["card"]
        assert card["rows"][0]["outcome"] == "failed"
        assert "Web" in effect_names("g")
        assert "restrained" in server.objects["g"].props["statuses"]
        move(gm, "g", 35 + CELL * 2)
        assert "Web" not in effect_names("g")
        assert "restrained" not in (server.objects["g"].props.get("statuses") or [])
