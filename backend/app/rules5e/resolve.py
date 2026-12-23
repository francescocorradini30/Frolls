"""Resolution of an attack against one target (SRD 5.2), without touching the game.

The server builds `Combatant` snapshots from tokens and sheets, calls `attack()` and then
writes the outcome (hit points, effects) through its own helpers. Dice come from the
`roll` function passed in, so tests can fix them.

Order: range and cover → advantage/disadvantage (choice, conditions, effects, range, a
hostile next to a ranged attacker, optional flanking) → attack roll against AC + cover +
effects → critical hit on a natural roll in the crit range, or automatically on a hit that
an `auto_crit` block makes critical (Paralyzed or Unconscious within 5 feet) → damage
parts (doubled dice on a critical, or the "max + roll" house rule).
"""

from collections.abc import Callable
from dataclasses import dataclass, field, replace
from typing import Any

from app.i18n import Feet, L, Msg, status_name
from app.rules5e import conditions as cond5e
from app.rules5e import effects as effects5e
from app.rules5e import geometry
from app.rules5e import inventory as inventory5e
from app.rules5e import modifiers as mods5e
from app.rules5e import rolls as rolls5e
from app.rules5e import sheet as sheet5e
from app.rules5e.sheet import Attack, Sheet

Roller = Callable[[str], dict[str, Any]]


@dataclass
class Combatant:
    id: str
    name: str
    sheet: Sheet | None
    effects: list[effects5e.Effect]
    conditions: frozenset[str]
    box: geometry.Box
    # Missing any of its hit points (Colossus Slayer).
    hurt: bool = False


@dataclass
class Context:
    roll: Roller
    cell: float
    mode: rolls5e.Mode = "normal"
    # AC bonus of the target's cover: 0, 2 (half) or 5 (three-quarters).
    cover: int = 0
    crit_rule: str = "double"
    # "off", "advantage" or "bonus" (+2), with the attacker's allies that could flank.
    flanking: str = "off"
    allies: list[geometry.Box] = field(default_factory=list)
    # A hostile, not incapacitated creature is next to the attacker (ranged disadvantage).
    threatened: bool = False
    # Once-per-turn damage already dealt this turn (Sneak Attack), by source name.
    spent: frozenset[str] = frozenset()
    # The spell the attack is part of (`Roll` fields: spell, spell_level, school).
    spell: dict[str, Any] = field(default_factory=dict)


@dataclass
class DamageRoll:
    formula: str
    type: str
    roll: dict[str, Any]
    # The once-per-turn feature it comes from (Sneak Attack).
    source: str = ""

    @property
    def total(self) -> int:
        return int(self.roll["total"])


@dataclass
class AttackResult:
    target_id: str
    roll: dict[str, Any]
    natural: int | None
    total: int
    ac: int | None
    # "hit", "critical hit", "miss", "critical miss", or "rolled" when the AC is unknown.
    outcome: str
    reasons: list[str]
    warnings: list[str]
    damage: list[DamageRoll]
    distance_ft: int
    # Once-per-turn damage this attack dealt (Sneak Attack), by source name.
    once: list[str] = field(default_factory=list)
    # The attack's tags (melee, finesse, unarmed…), for features used on a hit.
    tags: list[str] = field(default_factory=list)
    # On a miss: the damage parts a hit would have rolled, for a miss turned into a hit
    # (Bardic Inspiration).
    hit_parts: list[tuple[str, str]] = field(default_factory=list)
    # Critical hits: the lowest natural roll that is one, and whether the target's state made
    # it one (Paralyzed), for a roll made again (Protection).
    crit_on: int = 20
    auto_crit: bool = False
    # On a miss: the once-per-turn damage `hit_parts` include (Sneak Attack).
    hit_once: list[str] = field(default_factory=list)

    @property
    def hit(self) -> bool:
        return self.outcome in ("hit", "critical hit")

    @property
    def critical(self) -> bool:
        return self.outcome == "critical hit"


def _type(c: Combatant) -> str:
    return (c.sheet.creature_type if c.sheet else "").lower()


def target_ac(target: Combatant, cover: int, roll: mods5e.Roll | None = None) -> int | None:
    if target.sheet is None:
        return None
    bare = inventory5e.bare(target.sheet)
    return effects5e.armor_class(target.sheet.ac, target.effects, bare, roll) + cover


def melee_at(attack_: Attack, distance: int) -> bool:
    """Whether the attack is a melee one at this distance: a melee-only attack always, one
    that is melee or ranged (a thrown spear, Arcane Burst) only within its reach."""
    if attack_.range_normal is None:
        return True
    return attack_.reach is not None and distance <= attack_.reach


def out_of_reach(actor: Combatant, attack_: Attack, target: Combatant, cell: float) -> Msg | None:
    """Why the target can't be hit at all from here: beyond a melee attack's reach or a
    ranged attack's long range."""
    distance = geometry.distance_ft(actor.box, target.box, cell)
    if melee_at(attack_, distance):
        reach = attack_.reach or 5
        if distance > reach:
            return L(
                "out of reach ({distance}, reach {reach})",
                distance=Feet(distance),
                reach=Feet(reach),
            )
        return None
    long = attack_.range_long or attack_.range_normal or 0
    if distance > long:
        return L("beyond long range ({distance})", distance=Feet(distance))
    return None


def attack(
    actor: Combatant, attack_: Attack, target: Combatant, ctx: Context, roll_damage: bool = True
) -> AttackResult:
    sheet = actor.sheet
    assert sheet is not None
    distance = geometry.distance_ft(actor.box, target.box, ctx.cell)
    near = distance <= geometry.FEET_PER_CELL
    warnings: list[str] = []
    extra_adv: list[str] = []
    extra_dis: list[str] = []

    melee = melee_at(attack_, distance)
    if far := out_of_reach(actor, attack_, target, ctx.cell):
        warnings.append(far)
    if not melee:
        if not far and distance > (attack_.range_normal or 0):
            extra_dis.append(L("disadvantage: beyond normal range"))
        if ctx.threatened:
            extra_dis.append(L("disadvantage: a hostile creature is next to the attacker"))

    flank_bonus = 0
    if melee and ctx.flanking != "off" and near:
        if any(geometry.flanked(actor.box, ally, target.box, ctx.cell) for ally in ctx.allies):
            if ctx.flanking == "advantage":
                extra_adv.append(L("advantage: flanking"))
            else:
                flank_bonus = 2

    ability = attack_.ability if attack_.ability in sheet5e.ABILITIES else None
    roll_ = mods5e.attack_roll(ability, melee, attack_.ability == "spell", near, attack_.tags)
    item = next((i.ref for i in sheet.inventory if attack_.source and i.id == attack_.source), "")
    roll_ = replace(roll_, item=item, hurt=target.hurt)
    if ctx.spell:
        roll_ = replace(roll_, **ctx.spell)
    # Known before the d20: an ally of the attacker next to the target (Pack Tactics).
    roll_ = replace(
        roll_, ally_near=any(geometry.gap(a, target.box, ctx.cell) == 0 for a in ctx.allies)
    )
    # The attacker's effects, those on whoever gave them too (Multiattack Defense).
    own = mods5e.roll_mods(
        effects5e.toward(actor.effects, target.id), replace(roll_, other_type=_type(target))
    )
    # The target's effects on attacks against it; those of a mark only for its source.
    toward = effects5e.toward(target.effects, actor.id)
    against = mods5e.against_mods(toward, replace(roll_, other_type=_type(actor)))
    me = rolls5e.Side(actor.id, cond5e.sources_of(actor.effects))
    them = rolls5e.Side(target.id, cond5e.sources_of(target.effects))
    held = mods5e.cant(cond5e.sourced(actor.conditions, me.sources, target.id), "attack", roll_)
    if held:
        warnings.append(L("can't attack this target: {condition}", condition=status_name(held)))
    test = rolls5e.d20_test(
        "attack",
        ctx.mode,
        None,
        actor.conditions,
        target.conditions,
        near,
        own.adv + against.adv + extra_adv,
        own.dis + against.dis + extra_dis,
        roll=roll_,
        sides=(me, them),
        no_adv=mods5e.no_advantage(effects5e.sourced(target.effects), roll_),
    )
    bonus = (
        sheet5e.attack_bonus(sheet, attack_)
        + rolls5e.exhaustion_penalty(sheet.exhaustion)
        + own.bonus
        + against.bonus
        + flank_bonus
    )
    reasons = list(test.reasons)
    if flank_bonus:
        reasons.append(L("+2: flanking"))
    if ctx.cover:
        reasons.append(
            L("+2 AC: half cover") if ctx.cover == 2 else L("+5 AC: three-quarters cover")
        )
    d20 = ctx.roll(test.formula(bonus, own.dice + against.dice))
    natural = rolls5e.natural(d20)
    total = int(d20["total"])
    ac = target_ac(target, ctx.cover, roll_)

    crit_on = mods5e.crit_range(sheet.crit_range, effects5e.sourced(actor.effects), roll_)
    auto_crit = False
    if natural is not None and natural >= crit_on:
        outcome = "critical hit"
    elif natural == 1:
        outcome = "critical miss"
    elif ac is None:
        outcome = "rolled"
    elif total >= ac:
        auto = rolls5e.auto_crit(target.conditions, effects5e.sourced(target.effects), roll_)
        outcome = "critical hit" if auto else "hit"
        auto_crit = bool(auto)
        if auto:
            reasons.append(crit_reason(auto))
    else:
        outcome = "miss"
    if outcome == "critical hit":
        # Adamantine Armor: a normal hit.
        shield = mods5e.no_crit(effects5e.sourced(target.effects), roll_)
        if shield:
            outcome, auto_crit = "hit", False
            reasons.append(L("not a critical hit: {source}", source=shield))

    damage: list[DamageRoll] = []
    once: list[str] = []
    hit_once: list[str] = []
    hit_parts: list[tuple[str, str]] = []
    if roll_damage and outcome in ("hit", "critical hit", "rolled", "miss"):
        parts = sheet5e.damage_parts(sheet, attack_, _type(target), natural or 0, test.mode)
        # What the d20 turned out to be, for damage that needs Advantage or an ally next to
        # the target (Sneak Attack).
        rolled = replace(
            roll_,
            edge=test.mode,
            ally_near=any(geometry.gap(a, target.box, ctx.cell) == 0 for a in ctx.allies),
        )
        extra = mods5e.damage_extra(
            effects5e.sourced(actor.effects), rolled, attack_.damage_type, ctx.spent
        )
        # Extra damage against the target: Hunter's Mark when whoever marked it hits it.
        extra += mods5e.damage_extra(toward, rolled, attack_.damage_type, ctx.spent, True)
        plain = len(parts)
        if parts:
            parts = [*parts, *((formula, type_) for formula, type_, _, _ in extra)]
            if outcome != "miss":
                reasons += [why for _, _, why, _ in extra]
            once = [name for _, _, _, name in extra if name]
        if outcome in ("miss", "critical hit"):
            hit_parts = parts
        if outcome == "miss":
            hit_once, once = once, []
        else:
            damage = roll_parts(parts, outcome == "critical hit", ctx.crit_rule, ctx.roll)
            for dealt, (_, _, _, name) in zip(damage[plain:], extra, strict=False):
                dealt.source = name
            twice = mods5e.damage_twice(effects5e.sourced(actor.effects), rolled, ctx.spent)
            if damage and twice:
                again = roll_parts(parts[:1], outcome == "critical hit", ctx.crit_rule, ctx.roll)
                if again[0].total > damage[0].total:
                    damage[0] = again[0]
                reasons.append(L("damage rolled twice, the higher kept: {source}", source=twice))
                once.append(twice)
    return AttackResult(
        target.id, d20, natural, total, ac, outcome, reasons, warnings, damage, distance, once,
        sorted(roll_.attack), hit_parts, crit_on, auto_crit, hit_once,
    )  # fmt: skip


def crit_reason(source: str) -> str:
    if source in cond5e.CONDITIONS:
        return L(
            "critical: the target is {condition}, within {near}",
            condition=status_name(source),
            near=Feet(5),
        )
    return L("critical: {source}", source=source)


def roll_parts(
    parts: list[tuple[str, str]], critical: bool, rule: str, roll: Roller
) -> list[DamageRoll]:
    out = []
    for formula, damage_type in parts:
        f = rolls5e.critical(formula, rule) if critical else formula
        out.append(DamageRoll(f, damage_type, roll(f)))
    return out
