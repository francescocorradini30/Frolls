"""Zones (rules depth stage 8): spells that stay on the map. Their area lasts as long as an
effect on the caster; creatures are affected again when they enter it, when the area
following its caster reaches them, at the start or end of their turns there, once per turn."""

from fastapi.testclient import TestClient

from app import compendium
from app.game.server import server
from app.rules5e import effects as effects5e
from app.rules5e import modifiers as mods5e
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
    steps = zones5e.samples([(35, 0), (665, 0)], CELL)
    through = [(Box(x, 35, CELL, CELL), shape) for x, _ in steps]
    assert zones5e.entered(through, CELL)  # passing through counts
    inside = [(Box(350, 35, CELL, CELL), shape), (Box(420, 35, CELL, CELL), shape)]
    assert not zones5e.entered(inside, CELL)  # moving within doesn't


def test_srd_zone_spells_and_summary() -> None:
    sg = SpellDef.model_validate(compendium.get("spell", "srd-2024_spirit-guardians")["spell"])
    assert sg.zone and sg.zone.follows and sg.zone.affects == "chosen"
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


# --- Stage 8b: moving zones, what zones do inside, Spike Growth ---------------------


def zone_move(gm, x: float, y: float = 35, token_id: str = "b") -> None:
    gm.send_json({"type": "zone.move", "token_id": token_id,
                  "effect_id": zone_effect(token_id)["id"], "x": x, "y": y})  # fmt: skip
    recv(gm, "obj.upsert")


def test_pure_helpers_8b() -> None:
    shape = Shape("circle", 350, 35, 105)
    path = [(Box(x, 35, CELL, CELL), shape) for x, _ in zones5e.samples([(35, 0), (665, 0)], CELL)]
    # Every step that ends inside counts, half cells: into and across the area.
    feet = zones5e.feet_inside(path, CELL)
    assert 20 <= feet <= 30 and zones5e.times_for(feet, 5) == int(feet // 5)
    zone = zones5e.Zone(name="Cloud", page_id="p", shape="sphere", size_ft=20,
                        x=385, y=35, drift_ft=10)  # fmt: skip
    assert zones5e.drifted(zone, Box(35, 35, CELL, CELL), CELL) == (525, 35)
    still = zone.model_copy(update={"drift_ft": 0})
    assert zones5e.drifted(still, Box(35, 35, CELL, CELL), CELL) is None
    assert zones5e.travel_ft(zone, 385 + CELL * 3, 35 + CELL, CELL) == 15
    half = [("", mods5e.Modifier(kind="speed_mult", value=50))]
    assert mods5e.speed(30, half) == 15
    assert mods5e.speed(30, [*half, ("", mods5e.Modifier(kind="speed_bonus", value=10))]) == 20


def test_srd_zone_spells_8b() -> None:
    def zone_of(key: str) -> zones5e.ZoneDef:
        spell = SpellDef.model_validate(compendium.get("spell", f"srd-2024_{key}")["spell"])
        assert spell.zone is not None
        return spell.zone

    assert zone_of("moonbeam").move_ft == 60 and zone_of("moonbeam").move_cost == "action"
    sphere = zone_of("flaming-sphere")
    assert sphere.rams and sphere.move_cost == "bonus"
    assert zone_of("cloudkill").drift_ft == 10 and zone_of("incendiary-cloud").drift_ft == 10
    spikes = zone_of("spike-growth")
    assert spikes.when == ["move"] and not spikes.once_per_turn
    assert zone_of("spirit-guardians").inside[0].kind == "speed_mult"
    assert not zone_of("darkness").when and not zone_of("fog-cloud").when
    assert {m.kind for m in zone_of("silence").inside} == {"condition", "immune", "cant"}
    moon = SpellDef.model_validate(compendium.get("spell", "srd-2024_moonbeam")["spell"])
    lines = [str(x["t"]) for x in describe_spell(moon)]
    assert any("can move it up to 60 ft" in line for line in lines)


def test_moonbeam_moves_onto_a_creature_for_an_action(
    client: TestClient, dice: FixedDice
) -> None:
    with client.websocket_connect(WS) as gm:
        setup_with(gm, caster("srd-2024_moonbeam", "druid", 5), big())
        move(gm, "g", far())
        fight(gm)
        cast(gm, "Moonbeam", 2, (35 + CELL * 4, 35))
        hp = gob_hp()
        zone_move(gm, far())
        card = next_card(gm)["roll"]["card"]
        assert "reaches" in card["notes"][0] and gob_hp() == hp - 20
        zone = zone_effect()["zone"]
        assert (zone["x"], zone["y"]) == (far(), 35)
        # The cast spent the action, moving it spent another.
        used = server.game.turn_order[0]["used"]
        assert used["action"] and used["action_extra"] == 1


def test_flaming_sphere_stops_on_the_creature_it_rams(client: TestClient, dice: FixedDice) -> None:
    with client.websocket_connect(WS) as gm:
        setup_with(gm, caster("srd-2024_flaming-sphere", "druid", 5), big())
        move(gm, "g", far())
        cast(gm, "Flaming Sphere", 2, (35 + CELL * 3, 35))
        hp = gob_hp()
        zone_move(gm, far() + CELL * 4)
        card = next_card(gm)["roll"]["card"]
        assert card["rows"][0]["token_id"] == "g" and gob_hp() == hp - 12
        # It stopped at the goblin, not where it was sent.
        assert zone_effect()["zone"]["x"] < far()


def test_cloudkill_drifts_away_at_the_start_of_the_casters_turn(
    client: TestClient, dice: FixedDice
) -> None:
    with client.websocket_connect(WS) as gm:
        setup_with(gm, caster("srd-2024_cloudkill", "wizard", 9), big())
        move(gm, "g", 35, 35 + CELL * 10)
        fight(gm)
        cast(gm, "Cloudkill", 5, (35 + CELL * 5, 35))
        next_turn(gm)  # the goblin
        next_turn(gm)  # the caster again: the cloud moves 10 ft away from it
        assert zone_effect()["zone"]["x"] == 35 + CELL * 7


def test_spike_growth_hurts_for_every_5_feet(client: TestClient, dice: FixedDice) -> None:
    with client.websocket_connect(WS) as gm:
        setup_with(gm, caster("srd-2024_spike-growth", "druid", 5), big())
        move(gm, "g", far() + CELL * 6)
        cast(gm, "Spike Growth", 2, (far() + CELL * 6, 35 + CELL * 2))
        hp = gob_hp()
        # Three cells within the spikes: 3 × 2d4 (8 each with the fixed dice).
        move(gm, "g", far() + CELL * 6, 35 + CELL * 3)
        card = next_card(gm)["roll"]["card"]
        assert "moves 4.5 m" in card["notes"][0] and gob_hp() == hp - 24
        # Again, the same turn: Spike Growth isn't once per turn.
        move(gm, "g", far() + CELL * 6, 35 + CELL * 4)
        next_card(gm)
        assert gob_hp() == hp - 32


def test_what_zones_give_inside(client: TestClient, dice: FixedDice) -> None:
    with client.websocket_connect(WS) as gm:
        setup_with(gm, caster("srd-2024_spirit-guardians"), big())
        move(gm, "g", far())
        cast(gm, "Spirit Guardians", 3)
        goblin = server.objects["g"]
        assert not [e for e in server._modded(goblin) if e.id.startswith("zone-")]
        move(gm, "g", 35 + CELL * 2)
        next_card(gm)
        mods = effects5e.sourced(server._modded(server.objects["g"]))
        assert mods5e.speed(30, mods) == 15
        # Not on its caster.
        assert not [e for e in server._modded(server.objects["b"]) if e.id.startswith("zone-")]


def test_silence_keeps_those_inside_from_casting(client: TestClient, dice: FixedDice) -> None:
    with client.websocket_connect(WS) as gm:
        setup_with(gm, caster("srd-2024_silence", "cleric", 5), big())
        move(gm, "g", far())
        card = cast(gm, "Silence", 2, (far(), 35))["roll"]["card"]
        assert card["notes"] == ["Silence stays on the map"]  # nobody "affected yet"
        assert server._cant(server.objects["g"], "cast") == "Silence"
        assert server._cant(server.objects["b"], "cast") is None


# --- Stage 8c: effects on the bearer's turns, statuses that stay, designated creatures ---


def statuses(token_id: str) -> list[str]:
    return server.objects[token_id].props.get("statuses") or []


def test_effect_definitions_8c() -> None:
    cloud = effects5e.EffectDef(name="Cloud", rounds=1, when="end", ends_on="bearer")
    made = effects5e.instantiate(cloud, None, False, None)
    assert made.ending and made.ending.bearer and made.lasting
    grease = effects5e.instantiate(
        effects5e.EffectDef(name="Grease", rounds=None, statuses=["prone"]), "b", False, None
    )
    assert not grease.lasting and effects5e.gives(grease) == {"prone"}
    sg = SpellDef.model_validate(compendium.get("spell", "srd-2024_stinking-cloud")["spell"])
    assert sg.zone and sg.zone.when == ["turn_start"]
    lines = [str(x["t"]) for x in describe_spell(sg)]
    assert any("end of the bearer's turn" in line for line in lines)
    sleet = SpellDef.model_validate(compendium.get("spell", "srd-2024_sleet-storm")["spell"])
    assert sleet.effects[0].effect.drops_concentration
    lines = [str(x["t"]) for x in describe_spell(sleet)]
    assert "The bearer loses its concentration" in lines


def test_stinking_cloud_lasts_until_the_end_of_the_bearers_turn(
    client: TestClient, dice: FixedDice
) -> None:
    with client.websocket_connect(WS) as gm:
        setup_with(gm, caster("srd-2024_stinking-cloud", "wizard", 5), big())
        move(gm, "g", far())
        fight(gm)
        card = cast(gm, "Stinking Cloud", 3, (far(), 35))["roll"]["card"]
        # Nobody is affected when it appears.
        assert not card["rows"] and "Stinking Cloud" not in effect_names("g")
        next_turn(gm)  # the goblin starts its turn in the cloud
        hit = next_card(gm)["roll"]["card"]
        assert "starts its turn" in hit["notes"][0] and hit["rows"][0]["outcome"] == "failed"
        assert "Stinking Cloud" in effect_names("g") and "poisoned" in statuses("g")
        assert server._cant(server.objects["g"], "actions") == "Stinking Cloud"
        next_turn(gm)  # its turn ends: so does the effect
        assert "Stinking Cloud" not in effect_names("g")
        assert "poisoned" not in statuses("g")


def test_grease_leaves_the_creature_prone(client: TestClient, dice: FixedDice) -> None:
    with client.websocket_connect(WS) as gm:
        setup_with(gm, caster("srd-2024_grease", "wizard", 5), big())
        move(gm, "g", far())
        card = cast(gm, "Grease", 1, (far(), 35), ["g"])["roll"]["card"]
        assert card["rows"][0]["token_id"] == "g" and card["rows"][0]["outcome"] == "failed"
        assert card["rows"][0]["added"] == ["prone"]
        # Prone stays, the effect itself doesn't.
        assert "prone" in statuses("g") and "Grease" not in effect_names("g")
        # It stands up, walks out and back in: Prone again.
        gm.send_json({"type": "obj.update", "patches": [{"id": "g", "props": {"statuses": None}}]})
        recv(gm, "obj.upsert")
        move(gm, "g", far() + CELL * 3)
        move(gm, "g", far())
        next_card(gm)
        assert "prone" in statuses("g")


def test_sleet_storm_breaks_concentration(client: TestClient, dice: FixedDice) -> None:
    with client.websocket_connect(WS) as gm:
        setup_with(gm, caster("srd-2024_sleet-storm", "wizard", 5), big())
        move(gm, "g", far())
        gm.send_json({"type": "obj.update", "patches": [{"id": "g", "props": {
            "concentrating": {"name": "Bless"}, "statuses": ["concentrating"]}}]})  # fmt: skip
        recv(gm, "obj.upsert")
        cast(gm, "Sleet Storm", 3, (far() + CELL * 6, 35))
        move(gm, "g", far() + CELL * 6)
        card = next_card(gm)["roll"]["card"]
        assert card["rows"][0]["outcome"] == "failed"
        goblin = server.objects["g"]
        assert "prone" in statuses("g") and not goblin.props.get("concentrating")
        assert "concentrating" not in statuses("g")


def test_spirit_guardians_spares_the_designated(client: TestClient, dice: FixedDice) -> None:
    with client.websocket_connect(WS) as gm:
        setup_with(gm, caster("srd-2024_spirit-guardians"), big(), ally=True)
        move(gm, "g", far())
        cast(gm, "Spirit Guardians", 3)
        effect = zone_effect()
        # The caster and its allies at first.
        assert set(effect["zone"]["spared"]) == {"b", "a"}
        zone = zones5e.Zone.model_validate(effect["zone"])
        holder, ally = server.objects["b"], server.objects["a"]
        assert not server._zone_affects(holder, zone, ally)
        gm.send_json({"type": "zone.spare", "token_id": "b", "effect_id": effect["id"],
                      "spared": ["b", "nobody"]})  # fmt: skip
        recv(gm, "obj.upsert")
        zone = zones5e.Zone.model_validate(zone_effect()["zone"])
        assert zone.spared == ["b"] and server._zone_affects(holder, zone, ally)
        assert server._zone_affects(holder, zone, server.objects["g"])
