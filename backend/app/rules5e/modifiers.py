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

from app.i18n import L, status_name

# Initiative is a Dexterity check: a filter on checks matches it too.
RollKind = Literal["attack", "check", "save", "initiative"]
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
    # With `against`: a hit on the bearer is a critical hit (Paralyzed, within 5 ft).
    "auto_crit",
    # Speed: set to `value` (the lowest wins), or + `value` feet.
    "speed_set",
    "speed_bonus",
    # Things the bearer can't do (`types`, words of `CANT`); with a roll filter, only for
    # matching rolls (Charmed: attack the charmer).
    "cant",
]
CANT = ("actions", "bonus_actions", "reactions", "concentrate", "attack", "cast")


@dataclass(frozen=True)
class Roll:
    """What a modifier is checked against: one roll of the bearer."""

    kind: RollKind
    ability: str | None = None
    skill: str | None = None
    # melee or ranged, weapon or spell.
    attack: frozenset[str] = frozenset()
    # The other creature of an attack is within 5 feet (None: no other creature).
    near: bool | None = None


class Filter(BaseModel):
    """Which rolls a modifier touches. An empty list means any; `attacks` must all match
    ("melee", "weapon" = melee weapon attacks only)."""

    rolls: list[RollKind] = []
    abilities: list[Ability] = []
    skills: Annotated[list[Name], Field(max_length=18)] = []
    attacks: list[AttackTag] = []
    # The other creature of the roll is within 5 feet ("near") or farther ("far").
    range: Literal["", "near", "far"] = ""
    # The other creature is (or isn't) whoever gave the bearer this modifier: the grappler,
    # the charmer. Resolved by `for_other` before matching; unresolved, it never matches.
    other: Literal["", "source", "not_source"] = ""

    def matches(self, roll: Roll) -> bool:
        kinds = self.rolls
        return (
            (not kinds or roll.kind in kinds or (roll.kind == "initiative" and "check" in kinds))
            and (not self.abilities or roll.ability in self.abilities)
            and (not self.skills or roll.skill in self.skills)
            and set(self.attacks) <= roll.attack
            and (not self.range or (roll.near is not None and roll.near == (self.range == "near")))
            and not self.other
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
    # Fires only if the bearer did none of these since its last turn (Rage: it ends unless
    # you attacked or forced a saving throw); never on the turn the effect began.
    unless_did: Annotated[list[Literal["attack", "save"]], Field(max_length=2)] = []


Sourced = list[tuple[str, Modifier]]


def for_other(items: list[tuple[str, Modifier, set[str]]], other: str | None) -> Sourced:
    """Modifiers with the sources that gave them, for a roll involving `other` (a token id):
    those whose `other` filter doesn't fit are dropped, the rest no longer filter on it.
    Without known sources a filter on them never fits."""
    out: Sourced = []
    for name, m, sources in items:
        f = m.filter.other
        if f:
            if not sources or other is None or (other in sources) != (f == "source"):
                continue
            m = m.model_copy(update={"filter": m.filter.model_copy(update={"other": ""})})
        out.append((name, m))
    return out


@dataclass
class RollMods:
    adv: list[str] = field(default_factory=list)
    dis: list[str] = field(default_factory=list)
    dice: str = ""
    bonus: int = 0
    auto_fail: str | None = None


def _signed(dice: str) -> str:
    return dice if dice.startswith(("-", "+")) else f"+{dice}"


def _reason(mode: str, name: str, style: str, roll: Roll, f: Filter | None = None) -> str:
    """Why a roll has advantage or disadvantage, as a whole sentence. `style`: "effect"
    (an effect of the roller), "condition" (a condition of the roller), "against" (a
    condition of the target), "against_effect" (an effect on the target)."""
    adv = mode == "advantage"
    if style == "condition":
        c = status_name(name)
        if roll.kind == "attack":
            if adv:
                return L("advantage: attacker is {condition}", condition=c)
            return L("disadvantage: attacker is {condition}", condition=c)
        if adv:
            return L("advantage: {condition}", condition=c)
        return L("disadvantage: {condition}", condition=c)
    if style == "against":
        c = status_name(name)
        if f is not None and f.range == "near":
            if adv:
                return L("advantage: target is {condition}, within 5 ft", condition=c)
            return L("disadvantage: target is {condition}, within 5 ft", condition=c)
        if f is not None and f.range == "far":
            if adv:
                return L("advantage: target is {condition}, beyond 5 ft", condition=c)
            return L("disadvantage: target is {condition}, beyond 5 ft", condition=c)
        if adv:
            return L("advantage: target is {condition}", condition=c)
        return L("disadvantage: target is {condition}", condition=c)
    if style == "against_effect":
        if adv:
            return L("advantage: target has {source}", source=name)
        return L("disadvantage: target has {source}", source=name)
    if adv:
        return L("advantage: {source}", source=name)
    return L("disadvantage: {source}", source=name)


def roll_mods(mods: Sourced, roll: Roll, style: str = "effect") -> RollMods:
    """Changes to a d20 test the bearer makes."""
    out = RollMods()
    for name, m in mods:
        if m.against or not m.filter.matches(roll):
            continue
        if m.kind in ("advantage", "disadvantage"):
            (out.adv if m.kind == "advantage" else out.dis).append(
                _reason(m.kind, name, style, roll)
            )
        elif m.kind == "roll_dice" and m.dice:
            out.dice += _signed(m.dice)
        elif m.kind == "roll_bonus":
            out.bonus += m.value
        elif m.kind == "auto_fail" and out.auto_fail is None:
            out.auto_fail = (
                L("automatic failure: {condition}", condition=status_name(name))
                if style == "condition"
                else L("automatic failure: {source}", source=name)
            )
    return out


def against_mods(mods: Sourced, roll: Roll, style: str = "against_effect") -> RollMods:
    """Changes to a d20 test made against the bearer (an attack roll against it)."""
    out = RollMods()
    for name, m in mods:
        if not m.against or not m.filter.matches(roll):
            continue
        if m.kind in ("advantage", "disadvantage"):
            (out.adv if m.kind == "advantage" else out.dis).append(
                _reason(m.kind, name, style, roll, m.filter)
            )
        elif m.kind == "roll_dice" and m.dice:
            out.dice += _signed(m.dice)
        elif m.kind == "roll_bonus":
            out.bonus += m.value
    return out


def auto_crit(mods: Sourced, roll: Roll) -> str | None:
    """Name of what makes a hit on the bearer a critical hit, if anything does."""
    for name, m in mods:
        if m.kind == "auto_crit" and m.against and m.filter.matches(roll):
            return name
    return None


def cant(mods: Sourced, what: str, roll: Roll | None = None) -> str | None:
    """Name of what keeps the bearer from doing `what` (a word of `CANT`), if anything
    does. A modifier with a roll filter only counts for a matching roll."""
    for name, m in mods:
        if m.kind != "cant" or what not in m.types:
            continue
        if m.filter == Filter() or (roll is not None and m.filter.matches(roll)):
            return name
    return None


def speed(base: int, mods: Sourced) -> int:
    """Walking speed after the modifiers: a set speed (the lowest) wins over bonuses."""
    sets = [m.value for _, m in mods if m.kind == "speed_set"]
    if sets:
        return max(0, min(sets))
    return max(0, base + sum(m.value for _, m in mods if m.kind == "speed_bonus"))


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


def attack_roll(ability: str | None, melee: bool, spell: bool, near: bool | None = None) -> Roll:
    """The `Roll` of an attack: its ability, tags and whether the target is within 5 ft."""
    tags = {"melee" if melee else "ranged", "spell" if spell else "weapon"}
    return Roll("attack", ability, None, frozenset(tags), near)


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
