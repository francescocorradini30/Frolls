"""Zones: spells that stay on the map (Spirit Guardians, Moonbeam, Web…), stage 8.

A `ZoneDef` on a spell says when the creatures in its area are affected by it again: when
it appears, when one enters it, at the start or the end of a turn there. Cast, the zone is
a `Zone` on an effect of the caster: it lasts as long as that effect (concentration,
duration, the GM removing it), and an undo takes it away with the rest of the cast. The
area is fixed where it was aimed, or follows the caster (emanations). Pure functions here;
the server (`server/zones.py`) gathers the tokens and resolves the save, damage and effects
with the spell's own rules.
"""

from __future__ import annotations

import math
from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field

from app.rules5e import geometry
from app.rules5e.geometry import Box, Shape
from app.rules5e.modifiers import Modifier

When = Literal[
    "cast", "enter", "turn_start", "turn_end", "move", "source_turn_start", "source_turn_end"
]
FEET_PER_CELL = 5


class ZoneDef(BaseModel):
    """What a spell that stays on the map does after it is cast."""

    # When a creature in the area is affected: "cast" those in it when it appears, "enter"
    # one that enters it (or that the area, moving, reaches), "turn_start" / "turn_end" one
    # that starts or ends its turn there, "move" one that moves into or within it (for
    # every `every_ft` feet), "source_turn_start" / "source_turn_end" everyone in it at the
    # start or end of the caster's own turns (Fire Aura).
    when: Annotated[list[When], Field(max_length=7)] = ["cast", "enter", "turn_end"]
    # The area moves with the caster (emanations).
    follows: bool = False
    # Who it affects: everyone in it, everyone but the caster, the caster's enemies, or
    # everyone but the creatures the caster designates (Spirit Guardians: the caster and
    # its allies when it is cast, changed from the zone).
    affects: Literal["all", "others", "enemies", "chosen"] = "others"
    # A creature is affected at most once per turn.
    once_per_turn: bool = True
    # The effects it gives end when the creature leaves the area (Web: Restrained while in
    # the webs).
    leave_ends: bool = False
    # With "move": damage for every `every_ft` feet a creature travels into or within the
    # area (Spike Growth).
    every_ft: Annotated[int, Field(ge=5, le=30)] = 5
    # What the creatures it affects have while they are in it (Spirit Guardians: Speed
    # halved; Silence: Deafened, Immunity to Thunder damage).
    inside: Annotated[list[Modifier], Field(max_length=10)] = []
    # On the caster's turns the area can be moved up to `move_ft` feet, spending `move_cost`
    # (Moonbeam: a Magic action; Flaming Sphere: a Bonus Action).
    move_ft: Annotated[int, Field(ge=0, le=120)] = 0
    move_cost: Literal["action", "bonus", "free"] = "action"
    # Moved into a creature, it stops there and affects it (Flaming Sphere).
    rams: bool = False
    # At the start of each of the caster's turns it moves this far away from the caster
    # (Cloudkill).
    drift_ft: Annotated[int, Field(ge=0, le=60)] = 0


Ability = Literal["str", "dex", "con", "int", "wis", "cha"]


class Emanation(ZoneDef):
    """A creature's aura (Fire Aura, Stench, Fear Aura): a zone around it from one of its
    effects or features, as long as that works (not while it is Incapacitated, if the effect
    says so, nor once it is dead)."""

    when: Annotated[list[When], Field(max_length=7)] = ["turn_start"]
    follows: bool = True
    size_ft: Annotated[int, Field(ge=5, le=300)] = 5
    save: Ability | None = None
    dc: Annotated[int, Field(ge=1, le=40)] | None = None
    half: bool = False
    # [formula, damage type], rolled each time.
    damage: Annotated[list[tuple[str, str]], Field(max_length=6)] = []
    # Conditions given on a failed save (or every time without a save), until the start of
    # the creature's turn after `rounds` of its turns (1: its next turn).
    conditions: Annotated[list[Annotated[str, Field(max_length=30)]], Field(max_length=4)] = []
    rounds: Annotated[int, Field(ge=1, le=100)] = 1
    # A creature that succeeds on the save is immune to this creature's aura for a while
    # (Stench: 24 hours), until the effect saying so is removed.
    immune_on_save: bool = False
    immune_for: Annotated[str, Field(max_length=30)] = "24 hours"


class Zone(ZoneDef):
    """A zone cast, on the caster's effect: the spell's area, save, damage and effects as
    they were when it was cast."""

    name: Annotated[str, Field(min_length=1, max_length=60)]
    page_id: Annotated[str, Field(max_length=36)]
    # The spell's area (sheet `Area`): shape, size and width in feet.
    shape: Literal["sphere", "cylinder", "emanation", "cone", "cube", "line"]
    size_ft: Annotated[int, Field(ge=5, le=500)]
    width_ft: Annotated[int, Field(ge=5, le=100)] | None = None
    # Where it was placed (page pixels; ignored when it follows the caster).
    x: float = 0.0
    y: float = 0.0
    dir: float = 0.0
    save: Literal["str", "dex", "con", "int", "wis", "cha"] | None = None
    dc: Annotated[int, Field(ge=1, le=40)] | None = None
    half: bool = True
    # [formula, damage type], rolled again each time.
    damage: Annotated[list[tuple[str, str]], Field(max_length=6)] = []
    # Effects on a creature it affects (on a failed save, if it has one), ready to apply.
    effects: Annotated[list[dict[str, Any]], Field(max_length=4)] = []
    # The spell (`Roll` fields: spell, spell_level, school), for what stops its damage.
    spell: dict[str, Any] = {}
    color: Annotated[str, Field(max_length=20)] = ""
    # Token id -> the turn ("round:entry") it was last affected in.
    hit: dict[str, str] = {}
    # With `affects` "chosen": the tokens the caster designated, unaffected.
    spared: Annotated[list[Annotated[str, Field(max_length=36)]], Field(max_length=100)] = []
    # A creature's aura (`Emanation`), made from its effect each time: its marks are kept on
    # the creature's token (`npc.zones`).
    aura: bool = False
    # Creatures with an effect whose `zone_immune` is this key are left alone (Stench).
    immune_key: Annotated[str, Field(max_length=80)] = ""
    # Effects given to a creature that succeeds on the save (immunity to the aura).
    saved_effects: Annotated[list[dict[str, Any]], Field(max_length=2)] = []


def shape_of(zone: Zone, caster: Box | None, cell: float) -> Shape:
    """The zone's area on the map now: where it was placed, or around the caster."""
    if zone.follows and caster is not None:
        return geometry.place(
            zone.shape, zone.size_ft, zone.width_ft, caster.x, caster.y, 0.0, caster, cell
        )
    return geometry.place(
        zone.shape, zone.size_ft, zone.width_ft, zone.x, zone.y, zone.dir, caster, cell
    )


def due(zone: Zone, token_id: str, turn: str | None) -> bool:
    """Whether a creature can be affected now (once per turn, if the zone says so)."""
    return not (zone.once_per_turn and turn is not None and zone.hit.get(token_id) == turn)


def samples(points: list[tuple[float, float]], cell: float) -> list[tuple[float, float]]:
    """Positions along a path (start, waypoints, end), every half cell, start and end
    included."""
    out = [points[0]]
    for (x0, y0), (x1, y1) in zip(points, points[1:], strict=False):
        steps = max(1, math.ceil(math.hypot(x1 - x0, y1 - y0) / (cell / 2)))
        out += [
            (x0 + (x1 - x0) * i / steps, y0 + (y1 - y0) * i / steps) for i in range(1, steps + 1)
        ]
    return out


def entered(path: list[tuple[Box, Shape]], cell: float) -> bool:
    """Whether a creature that was outside an area got into it along a move: (creature,
    area) at each step, the first one before the move."""
    box, shape = path[0]
    if geometry.covered(box, shape, cell):
        return False
    return any(geometry.covered(b, s, cell) for b, s in path[1:])


def feet_inside(path: list[tuple[Box, Shape]], cell: float) -> float:
    """Feet a creature travelled into or within an area along a move ((creature, area) at
    each step): every step that ends inside counts, diagonals as on the 5e grid."""
    feet = 0.0
    for (b0, _), (b1, s1) in zip(path, path[1:], strict=False):
        if geometry.covered(b1, s1, cell):
            feet += max(abs(b1.x - b0.x), abs(b1.y - b0.y)) / cell * FEET_PER_CELL
    return feet


def times_for(feet: float, every_ft: int) -> int:
    """How many times the damage of "move" is dealt for these feet."""
    return int((feet + 0.01) // every_ft)


def drifted(zone: Zone, caster: Box, cell: float) -> tuple[float, float] | None:
    """Where an area that drifts goes at the start of its caster's turn: `drift_ft` farther
    from the caster. None when it doesn't drift or sits on the caster."""
    dx, dy = zone.x - caster.x, zone.y - caster.y
    gap = math.hypot(dx, dy)
    if not zone.drift_ft or zone.follows or gap < 1:
        return None
    step = zone.drift_ft / FEET_PER_CELL * cell
    return zone.x + dx / gap * step, zone.y + dy / gap * step


def travel_ft(zone: Zone, x: float, y: float, cell: float) -> float:
    """Feet the area travels from where it is to (x, y) (5e grid)."""
    return max(abs(x - zone.x), abs(y - zone.y)) / cell * FEET_PER_CELL


def rounds_of(duration: str) -> int | None:
    """Rounds of a spell's duration ("1 minute" = 10), None when it isn't counted in time
    or is too long to count."""
    words = duration.lower().replace("up to ", "").split()
    if len(words) < 2 or not words[0].isdigit():
        return None
    n = int(words[0])
    per = {"round": 1, "minute": 10, "hour": 600}.get(words[1].rstrip("s"))
    if per is None or n * per > 1000:
        return None
    return n * per
