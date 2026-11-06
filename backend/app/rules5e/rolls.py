"""d20 tests and damage rolls (SRD 5.2).

Advantage and disadvantage come from the roller's choice, from the conditions of the actor
and of the target (data: `rules5e/conditions.py`) and from effects; if there is at least
one of each, they cancel out and the roll is normal. Exhaustion takes 2 per level off every
d20 test.
"""

import copy
import re
from dataclasses import dataclass, field
from typing import Literal

from app.dice import engine
from app.i18n import L
from app.rules5e import conditions as cond5e
from app.rules5e import modifiers as mods5e
from app.rules5e.modifiers import Roll

Mode = Literal["normal", "advantage", "disadvantage"]
TestKind = Literal["attack", "check", "save", "initiative"]

D20 = {"normal": "1d20", "advantage": "2d20kh1", "disadvantage": "2d20kl1"}


@dataclass
class D20Test:
    mode: Mode
    # Why, for the chat card: "advantage: target is prone".
    reasons: list[str] = field(default_factory=list)
    auto_fail: str | None = None

    def formula(self, bonus: int, extra: str = "") -> str:
        return D20[self.mode] + (f"{bonus:+d}" if bonus else "") + extra


@dataclass
class Side:
    """A creature of a d20 test as the conditions see it: its token id and who gave it
    each condition (for Grappled and Charmed)."""

    id: str | None = None
    sources: dict[str, set[str]] = field(default_factory=dict)


def d20_test(
    kind: TestKind,
    requested: Mode = "normal",
    ability: str | None = None,
    actor: frozenset[str] = frozenset(),
    target: frozenset[str] = frozenset(),
    within_5ft: bool = True,
    extra_adv: list[str] | None = None,
    extra_dis: list[str] | None = None,
    extra_fail: str | None = None,
    roll: Roll | None = None,
    sides: tuple[Side, Side] | None = None,
) -> D20Test:
    """Mode of a d20 test from the request, the conditions of actor and target, and other
    reasons (effects) passed in `extra_adv` / `extra_dis`. `roll` details the roll for the
    condition blocks (attack tags, skill); `sides` names the two creatures."""
    adv: list[str] = [L("advantage: chosen")] if requested == "advantage" else []
    dis: list[str] = [L("disadvantage: chosen")] if requested == "disadvantage" else []
    adv += extra_adv or []
    dis += extra_dis or []
    auto_fail = extra_fail

    if roll is None:
        roll = Roll(kind, "dex" if kind == "initiative" else ability)
    if kind == "attack" and roll.near is None:
        roll = Roll(roll.kind, roll.ability, roll.skill, roll.attack, within_5ft)
    me, them = sides or (Side(), Side())
    own = mods5e.roll_mods(cond5e.sourced(actor, me.sources, them.id), roll, "condition")
    adv += own.adv
    dis += own.dis
    if auto_fail is None:
        auto_fail = own.auto_fail
    if kind == "attack":
        against = mods5e.against_mods(cond5e.sourced(target, them.sources, me.id), roll, "against")
        adv += against.adv
        dis += against.dis

    if adv and dis:
        mode: Mode = "normal"
        reasons = [*adv, *dis, L("advantage and disadvantage cancel out")]
    elif adv:
        mode, reasons = "advantage", adv
    elif dis:
        mode, reasons = "disadvantage", dis
    else:
        mode, reasons = "normal", []
    return D20Test(mode, reasons, auto_fail)


def exhaustion_penalty(level: int) -> int:
    return cond5e.exhaustion_penalty(level)


def auto_crit(target: frozenset[str], target_mods: mods5e.Sourced, roll: Roll) -> str | None:
    """What makes a hit on the target a critical hit (Paralyzed or Unconscious within 5 ft,
    or an effect), if anything does."""
    return mods5e.auto_crit(cond5e.sourced(target) + target_mods, roll)


DICE_RE = re.compile(r"(\d*)d(\d+)")


def critical(formula: str, rule: str = "double") -> str:
    """Critical hit damage. Rules: twice the dice, the same modifiers (`1d8+3` -> `2d8+3`).
    House rule "max": one set of dice at their maximum plus one rolled set (`1d8+3` ->
    `1d8+3+8`)."""
    if rule == "max":
        top = sum(int(m.group(1) or 1) * int(m.group(2)) for m in DICE_RE.finditer(formula))
        return f"{formula}+{top}" if top else formula
    return DICE_RE.sub(lambda m: f"{2 * int(m.group(1) or 1)}d{m.group(2)}", formula)


def maximize(formula: str) -> str:
    """The dice at their highest number (`2d8+3` -> `16+3`): Supreme Healing."""
    return DICE_RE.sub(lambda m: str(int(m.group(1) or 1) * int(m.group(2))), formula)


def natural(roll: dict) -> int | None:
    """Natural value of the kept d20 of a roll dict (first term), if it is a d20 roll."""
    for term in roll.get("terms", []):
        if term.get("sides") == 20:
            kept = [d["value"] for d in term["dice"] if d["kept"]]
            return kept[0] if kept else None
    return None


def attack_outcome(nat: int | None, total: int, ac: int | None, crit: bool) -> str:
    """Hit or miss: a natural 20 always hits (critical), a natural 1 always misses."""
    if nat == 20:
        return "critical hit"
    if nat == 1:
        return "critical miss"
    if ac is None:
        return ""
    if total >= ac:
        return "critical hit" if crit else "hit"
    return "miss"


def empower(result: dict, count: int) -> tuple[dict, int]:
    """Empowered Spell: up to `count` of the lowest kept dice below their average rolled
    again (the new rolls stand). Returns the roll dict updated and how many were rolled."""
    out = copy.deepcopy(result)
    dice = [
        (term, d)
        for term in out.get("terms", [])
        if term.get("sides")
        for d in term["dice"]
        if d.get("kept") and d["value"] * 2 < term["sides"] + 1
    ]
    dice.sort(key=lambda x: x[1]["value"])
    rolled = 0
    for term, d in dice[:count]:
        new = engine._rng.randint(1, term["sides"])
        term["total"] += new - d["value"]
        out["total"] += new - d["value"]
        d["value"], d["rerolled"] = new, True
        rolled += 1
    if rolled:
        groups = iter(
            "(" + "+".join(str(d["value"]) for d in t["dice"] if d.get("kept")) + ")"
            for t in out.get("terms", [])
            if t.get("sides")
        )
        out["breakdown"] = re.sub(r"\([^()]*\)", lambda _m: next(groups, _m.group(0)),
                                  out.get("breakdown") or "")  # fmt: skip
    return out, rolled
