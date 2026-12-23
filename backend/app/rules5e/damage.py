"""Damage, healing, temporary hit points and death (SRD 5.2)."""

from dataclasses import dataclass, field
from typing import Literal

from app.i18n import L, damage_name

ApplyKind = Literal["damage", "healing", "temp"]


@dataclass
class Health:
    current: int
    max: int
    temp: int = 0
    # Player characters make death saving throws at 0 HP; monsters simply die.
    pc: bool = True
    successes: int = 0
    failures: int = 0
    conditions: frozenset[str] = frozenset()


@dataclass
class Defenses:
    resistances: frozenset[str] = frozenset()
    immunities: frozenset[str] = frozenset()
    vulnerabilities: frozenset[str] = frozenset()
    # What keeps the creature from regaining hit points (Chill Touch), if anything.
    no_heal: str = ""


@dataclass
class Outcome:
    health: Health
    # Damage actually taken after halving, resistances and temporary HP, for the chat card.
    taken: int = 0
    notes: list[str] = field(default_factory=list)
    added: set[str] = field(default_factory=set)
    removed: set[str] = field(default_factory=set)
    # Damage types taken (Regeneration stops after Acid or Fire), a critical hit, and whether
    # this damage dropped the creature from above 0 to 0 hit points (Undead Fortitude).
    types: set[str] = field(default_factory=set)
    critical: bool = False
    dropped: bool = False


def adjust(
    amount: int, damage_type: str | None, defenses: Defenses, half: bool
) -> tuple[int, list[str]]:
    """Damage after a successful save (half) and the target's defenses.

    Halving rounds down. Immunity cancels the damage; resistance halves it and
    vulnerability doubles it (both, if the creature has both).
    """
    notes: list[str] = []
    if half:
        amount //= 2
        notes.append(L("half on a successful save"))
    t = (damage_type or "").lower()
    if t and (t in defenses.immunities or "all" in defenses.immunities):
        return 0, [*notes, L("immune to {type}", type=damage_name(t))]
    if t and (t in defenses.resistances or "all" in defenses.resistances):
        amount //= 2
        notes.append(L("resistant to {type}", type=damage_name(t)))
    if t and t in defenses.vulnerabilities:
        amount *= 2
        notes.append(L("vulnerable to {type}", type=damage_name(t)))
    return amount, notes


def apply(
    health: Health,
    kind: ApplyKind,
    amount: int,
    damage_type: str | None = None,
    defenses: Defenses | None = None,
    half: bool = False,
    critical: bool = False,
) -> Outcome:
    """New health after damage, healing or temporary hit points."""
    h = Health(**health.__dict__)
    out = Outcome(h)
    if kind == "temp":
        # Temporary hit points don't add up: keep the higher.
        if amount > h.temp:
            h.temp = amount
        else:
            out.notes.append(L("kept the higher temporary hit points"))
        return out
    if kind == "healing":
        if "dead" in h.conditions:
            out.notes.append(L("the dead cannot be healed"))
            return out
        if defenses is not None and defenses.no_heal:
            out.notes.append(L("can't regain hit points: {source}", source=defenses.no_heal))
            return out
        was_down = h.current == 0
        h.current = min(h.max, h.current + max(0, amount))
        if was_down and h.current > 0:
            h.successes = h.failures = 0
            out.removed |= {"unconscious"}
            out.notes.append(L("conscious again (still Prone)"))
        return out

    amount, notes = adjust(max(0, amount), damage_type, defenses or Defenses(), half)
    out.notes += notes
    out.taken = amount
    out.critical = critical
    if amount and damage_type:
        out.types = {damage_type.lower()}
    absorbed = min(h.temp, amount)
    h.temp -= absorbed
    rest = amount - absorbed
    if absorbed:
        out.notes.append(L("{n} absorbed by temporary hit points", n=absorbed))
    if rest == 0:
        return out

    if h.current == 0:
        # Already at 0 HP: damage is a failed death save, two on a critical hit;
        # damage at least equal to the hit point maximum kills outright.
        if rest >= h.max:
            _die(out, L("massive damage"))
        elif h.pc:
            h.failures = min(3, h.failures + (2 if critical else 1))
            out.notes.append(L("death save failures") if critical else L("death save failure"))
            if h.failures >= 3:
                _die(out, L("three failed death saves"))
        return out

    h.current -= rest
    if h.current > 0:
        return out
    excess = -h.current
    h.current = 0
    out.dropped = True
    if excess >= h.max:
        _die(out, L("instant death: the remaining damage equals the hit point maximum"))
    elif h.pc:
        h.successes = h.failures = 0
        out.added |= {"unconscious", "prone"}
        out.notes.append(L("falls unconscious and starts making death saves"))
    else:
        _die(out, L("drops to 0 hit points"))
    return out


def apply_parts(
    health: Health,
    parts: list[tuple[int, str]],
    defenses: Defenses | None = None,
    half: bool = False,
    critical: bool = False,
) -> Outcome:
    """Damage of one hit made of several parts ("7 slashing plus 4 acid"): each part meets
    the defenses against its own type, then the total is one instance of damage (one death
    save failure at 0 HP, temporary hit points first)."""
    total = 0
    notes: list[str] = []
    types: set[str] = set()
    for amount, damage_type in parts:
        taken, part_notes = adjust(max(0, amount), damage_type, defenses or Defenses(), half)
        total += taken
        if taken and damage_type:
            types.add(damage_type.lower())
        notes += [n for n in part_notes if n not in notes]
    out = apply(health, "damage", total, None, None, False, critical)
    out.notes = notes + out.notes
    out.types = types if out.taken else set()
    return out


def kill(out: Outcome, why: str) -> None:
    """The creature dies now, whatever its hit points (Power Word Kill, Disintegrate)."""
    out.health.successes = out.health.failures = 0
    _die(out, why)


def _die(out: Outcome, why: str) -> None:
    out.health.current = 0
    out.added |= {"dead"}
    out.removed |= {"unconscious"}
    out.notes.append(why)


def death_save(health: Health, natural: int, total: int | None = None) -> Outcome:
    """A death saving throw: 10 or more succeeds (the `total`, with bonuses such as Bless;
    the natural roll without one); a natural 20 brings back 1 HP; a natural 1 counts twice."""
    h = Health(**health.__dict__)
    out = Outcome(h)
    total = natural if total is None else total
    if natural == 20:
        h.current, h.successes, h.failures = 1, 0, 0
        out.removed |= {"unconscious"}
        out.notes.append(L("natural 20: regains 1 hit point"))
    elif natural != 1 and total >= 10:
        h.successes = min(3, h.successes + 1)
        out.notes.append(L("success"))
        if h.successes >= 3:
            out.notes.append(L("stable"))
    else:
        h.failures = min(3, h.failures + (2 if natural == 1 else 1))
        out.notes.append(L("natural 1: two failures") if natural == 1 else L("failure"))
        if h.failures >= 3:
            _die(out, L("three failed death saves"))
    return out


def bloodied_state(current: int, maximum: int) -> str:
    """What players see of a monster's health when the GM shows only its state."""
    if maximum <= 0 or current >= maximum:
        return L("Unhurt")
    if current <= 0:
        return L("Down")
    ratio = current / maximum
    if ratio > 0.5:
        return L("Wounded")
    return L("Bloodied") if ratio > 0.25 else L("Near death")
