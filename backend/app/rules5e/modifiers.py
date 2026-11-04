"""Modifiers and triggers: the building blocks every mechanic is made of (SRD 5.2).

A mechanic (Rage, Bless, a magic item, a homebrew feature) is data: a list of `Modifier`
blocks, each with a `kind`, a `filter` saying which rolls it touches and a value, plus
`Trigger`s that fire at the start or end of a turn. The code only knows the blocks; it
never asks "is this Rage?".

Every function takes `(source name, modifier)` pairs, so the reasons shown on the chat
cards can name where a change comes from ("advantage: Haste").
"""

from dataclasses import dataclass, field
from typing import Annotated, Literal

from pydantic import BaseModel, Field

RollKind = Literal["attack", "check", "save"]
Ability = Literal["str", "dex", "con", "int", "wis", "cha"]
AttackTag = Literal["melee", "ranged", "weapon", "spell"]
Name = Annotated[str, Field(max_length=30)]

ModKind = Literal[
    # d20 tests made by the bearer (or against it, with `against`).
    "roll_bonus",  # + value
    "roll_dice",  # + dice ("1d4", "-1d4")
    "advantage",
    "disadvantage",
    "auto_fail",
    # Armor Class.
    "ac_bonus",  # + value
    "ac_min",  # AC can't be lower than value (Barkskin)
    # Damage taken, by type (`types`).
    "resist",
    "immune",
    "vulnerable",
    # Conditions given to the bearer, and conditions it can't have (`types`).
    "condition",
    "condition_immunity",
    # Damage dealt by the bearer's attacks that match the filter.
    "damage_bonus",  # + value
    "damage_dice",  # + dice
    # Critical hit on a natural `value` or higher.
    "crit_range",
]


@dataclass(frozen=True)
class Roll:
    """What a modifier is checked against: one roll of the bearer."""

    kind: RollKind
    ability: str | None = None
    skill: str | None = None
    # melee or ranged, weapon or spell.
    attack: frozenset[str] = frozenset()


class Filter(BaseModel):
    """Which rolls a modifier touches. An empty list means any; `attacks` must all match
    ("melee", "weapon" = melee weapon attacks only)."""

    rolls: list[RollKind] = []
    abilities: list[Ability] = []
    skills: Annotated[list[Name], Field(max_length=18)] = []
    attacks: list[AttackTag] = []

    def matches(self, roll: Roll) -> bool:
        return (
            (not self.rolls or roll.kind in self.rolls)
            and (not self.abilities or roll.ability in self.abilities)
            and (not self.skills or roll.skill in self.skills)
            and set(self.attacks) <= roll.attack
        )


class Modifier(BaseModel):
    kind: ModKind
    filter: Filter = Filter()
    value: Annotated[int, Field(ge=-50, le=50)] = 0
    dice: Annotated[str, Field(max_length=20)] = ""
    # Damage types (resist, immune, vulnerable, damage parts) or conditions.
    types: Annotated[list[Name], Field(max_length=20)] = []
    # Applies to rolls made against the bearer (attacks against it have advantage).
    against: bool = False
    # In a definition: the value comes from the variable of that name (Rage damage by level).
    scale: Name = ""


class TriggerSave(BaseModel):
    ability: Ability
    # None = the DC of whoever creates the effect, filled in when it is applied.
    dc: Annotated[int, Field(ge=1, le=40)] | None = None


class Trigger(BaseModel):
    """Something that happens to the bearer at the start or end of its own turn: an optional
    saving throw, then damage or healing, and possibly the end of the effect."""

    on: Literal["turn_start", "turn_end"]
    save: TriggerSave | None = None
    # Dealt on a failed save, or every time without a save.
    damage: Annotated[str, Field(max_length=30)] = ""
    damage_type: Name = ""
    # Half the damage on a successful save.
    half: bool = False
    heal: Annotated[str, Field(max_length=30)] = ""
    # A successful save ends the effect.
    end_on_save: bool = False
    # The effect ends once it has fired.
    end: bool = False


Sourced = list[tuple[str, Modifier]]


@dataclass
class RollMods:
    adv: list[str] = field(default_factory=list)
    dis: list[str] = field(default_factory=list)
    dice: str = ""
    bonus: int = 0
    auto_fail: str | None = None


def _signed(dice: str) -> str:
    return dice if dice.startswith(("-", "+")) else f"+{dice}"


def roll_mods(mods: Sourced, roll: Roll) -> RollMods:
    """Changes to a d20 test the bearer makes."""
    out = RollMods()
    for name, m in mods:
        if m.against or not m.filter.matches(roll):
            continue
        if m.kind == "advantage":
            out.adv.append(f"advantage: {name}")
        elif m.kind == "disadvantage":
            out.dis.append(f"disadvantage: {name}")
        elif m.kind == "roll_dice" and m.dice:
            out.dice += _signed(m.dice)
        elif m.kind == "roll_bonus":
            out.bonus += m.value
        elif m.kind == "auto_fail" and out.auto_fail is None:
            out.auto_fail = f"automatic failure: {name}"
    return out


def against_mods(mods: Sourced, roll: Roll) -> RollMods:
    """Changes to a d20 test made against the bearer (an attack roll against it)."""
    out = RollMods()
    for name, m in mods:
        if not m.against or not m.filter.matches(roll):
            continue
        if m.kind == "advantage":
            out.adv.append(f"advantage: target has {name}")
        elif m.kind == "disadvantage":
            out.dis.append(f"disadvantage: target has {name}")
        elif m.kind == "roll_dice" and m.dice:
            out.dice += _signed(m.dice)
        elif m.kind == "roll_bonus":
            out.bonus += m.value
    return out


def armor_class(base: int, mods: Sourced) -> int:
    ac = base + sum(m.value for _, m in mods if m.kind == "ac_bonus")
    floors = [m.value for _, m in mods if m.kind == "ac_min"]
    return max([ac, *floors])


def types_of(mods: Sourced, kind: ModKind) -> set[str]:
    return {t.lower() for _, m in mods if m.kind == kind for t in m.types}


def conditions(mods: Sourced) -> set[str]:
    """Conditions the modifiers give, without those the bearer is immune to."""
    return types_of(mods, "condition") - types_of(mods, "condition_immunity")


def damage_extra(mods: Sourced, roll: Roll, damage_type: str) -> list[tuple[str, str, str]]:
    """Extra damage parts of an attack: (formula, type, reason). Without `types` the part
    has the attack's own damage type."""
    out = []
    for name, m in mods:
        if m.against or not m.filter.matches(roll):
            continue
        kind = (m.types or [damage_type])[0]
        if m.kind == "damage_bonus" and m.value:
            out.append((str(m.value), kind, f"{m.value:+d} damage: {name}"))
        elif m.kind == "damage_dice" and m.dice:
            out.append((m.dice, kind, f"+{m.dice} damage: {name}"))
    return out


def crit_range(base: int, mods: Sourced, roll: Roll) -> int:
    lows = [m.value for _, m in mods if m.kind == "crit_range" and m.filter.matches(roll)]
    return min([base, *[v for v in lows if 2 <= v <= 20]])


def attack_roll(ability: str | None, melee: bool, spell: bool) -> Roll:
    """The `Roll` of an attack: its ability and tags."""
    tags = {"melee" if melee else "ranged", "spell" if spell else "weapon"}
    return Roll("attack", ability, None, frozenset(tags))


@dataclass
class TriggerResult:
    damage: bool = False
    half: bool = False
    heal: bool = False
    end: bool = False


def fire(trigger: Trigger, saved: bool | None) -> TriggerResult:
    """What a trigger does, given the outcome of its save (None without a save)."""
    out = TriggerResult(heal=bool(trigger.heal), end=trigger.end)
    if trigger.damage:
        if not saved:
            out.damage = True
        elif trigger.half:
            out.damage = out.half = True
    if saved and trigger.end_on_save:
        out.end = True
    return out
