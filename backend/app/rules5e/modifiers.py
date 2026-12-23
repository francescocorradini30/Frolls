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

from app.i18n import Feet, L, status_name

NEAR = Feet(5)

# Initiative is a Dexterity check: a filter on checks matches it too. "damage": the damage
# of a spell without an attack roll (a save, an automatic hit); "heal": hit points restored.
RollKind = Literal["attack", "check", "save", "initiative", "damage", "heal"]
Ability = Literal["str", "dex", "con", "int", "wis", "cha"]
# What the attack is: melee or ranged, weapon or spell (an Unarmed Strike is neither), and
# the weapon's properties; "monk": a Monk weapon or an Unarmed Strike of a Monk; the weapon's
# mastery property, only for a wielder who has mastered that kind of weapon ("sap"…);
# "light_extra": the extra attack of the Light property; "flurry": an attack of a feature that
# marks its attacks (Flurry of Blows); "opportunity": an attack made with the reaction.
AttackTag = Literal[
    "melee", "ranged", "weapon", "spell", "finesse", "light", "thrown", "unarmed", "monk",
    "cleave", "graze", "nick", "push", "sap", "slow", "topple", "vex", "light_extra",
    "flurry", "opportunity",
]  # fmt: skip
# Weapon mastery properties (SRD 5.2), as attack tags.
MASTERIES = ("cleave", "graze", "nick", "push", "sap", "slow", "topple", "vex")
# Conditions a roll must meet, known once its d20 is rolled (Sneak Attack).
Need = Literal["advantage", "ally_near_target"]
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
    # Without body armor, the base AC is value + the bearer's Dexterity modifier if that is
    # higher (Mage Armor: 13); a shield and AC bonuses still add to it.
    "ac_base",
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
    # Speed: set to `value` (the lowest wins), + `value` feet, or × `value` % (Spirit
    # Guardians: 50).
    "speed_set",
    "speed_bonus",
    "speed_mult",
    # Things the bearer can't do (`types`, words of `CANT`); with a roll filter, only for
    # matching rolls (Charmed: attack the charmer).
    "cant",
    # Saves (filter) against effects that deal half damage on a success: none on a success,
    # half on a failure (Evasion).
    "evasion",
    # Hit points restored (filter: roll "heal"): + value + `per_slot` × the slot level
    # (Disciple of Life); the dice at their maximum (Supreme Healing); the healer regains
    # value + `per_slot` × slot when healing someone else (Blessed Healer).
    "heal_bonus",
    "heal_max",
    "heal_self",
    # A cantrip that misses, or whose save succeeds, still deals half its damage and nothing
    # else (Potent Cantrip).
    "potent",
    # The bearer's spell save DC + value (Innate Sorcery); the filter sees the spell.
    "dc_bonus",
    # A die the bearer may add to a d20 test of the filter it failed, from the combat card
    # (Bardic Inspiration); using it ends the effect.
    "boost",
    # No damage from the rolls of the filter dealt to the bearer (Shield: Magic Missile; the
    # filter sees the damaging spell).
    "ward",
    # Damage that drops the bearer to 0 hit points: a saving throw (the filter's first
    # ability, Constitution without one) of DC `value` + the damage taken leaves it at 1 HP
    # instead, unless the damage is of one of `types` ("critical": a critical hit)
    # (Undead Fortitude).
    "undying",
    # Damage of `types` (none = any) taken by the bearer is reduced by value + dice, before
    # resistances (Resistance: 1d4 of the chosen type, once per turn with `once`).
    "reduce",
    # Damage that drops the bearer to 0 hit points leaves it at 1 instead, and the effect
    # ends (Death Ward).
    "survive",
    # A creature that hits the bearer with an attack roll of the filter takes value + dice
    # damage of the first of `types` (Fire Shield: melee attacks from within 5 feet).
    "thorns",
    # A critical hit against the bearer is a normal hit (Adamantine Armor); the filter sees
    # the attack.
    "no_crit",
    # The bearer's scores of the filter's abilities are at least `value` (Gauntlets of Ogre
    # Power: Strength 19); only on an item, for a built character.
    "ability_set",
    # + value to the scores of the filter's abilities, up to 20 (Belt of Dwarvenkind); only
    # on an item, for a built character.
    "ability_bonus",
    # The bearer's Speed is at least `value` (Boots of Striding and Springing: 30); only on
    # an item, for a built character.
    "speed_min",
    # A d20 of the filter's rolls below `value` counts as `value` (Periapt of Wound Closure:
    # death saving throws of 9 or lower are a 10).
    "d20_min",
    # A hit of the filter rolls the attack's own damage twice and keeps the higher roll
    # (Savage Attacker, with `once` "turn").
    "damage_twice",
    # The areas of the filter's spells (Web) never affect the bearer (Web Walker).
    "zone_immunity",
    # Reads Spell Scrolls of spells not on its class's list, with Intelligence; above level 1
    # an Intelligence (Arcana) check comes first (the Thief's Use Magic Device).
    "any_scroll",
    # The bearer is proficient in saves of the filter's abilities (Slippery Mind); only on a
    # feature of a built character.
    "save_proficiency",
    # Attack rolls of the filter against the bearer can't have Advantage (Elusive).
    "no_advantage",
    # Damage can't break the bearer's concentration on the filter's spells (Relentless Hunter).
    "keep_concentration",
    # The bearer provokes no opportunity attacks (Disengage, Withdraw).
    "no_opportunity",
]
# "heal": can't regain hit points (Chill Touch); "opportunity": can't make opportunity
# attacks (Shocking Grasp).
CANT = (
    "actions", "bonus_actions", "reactions", "concentrate", "attack", "cast", "heal",
    "opportunity",
)  # fmt: skip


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
    # After the d20: "advantage", "disadvantage" or "normal" (None: not rolled yet), and
    # whether an ally of the attacker that can act is within 5 feet of the target.
    edge: str | None = None
    ally_near: bool | None = None
    # The spell it is part of: reference, level (0 = cantrip; None = no spell), school.
    spell: str = ""
    spell_level: int | None = None
    school: str = ""
    # A Constitution save to keep concentrating.
    concentration: bool = False
    # Damage types the spell or attack deals.
    damage_types: frozenset[str] = frozenset()
    # The creature type of the other creature of the roll (the attacker, for a roll made
    # against the bearer), lowercase; "" = unknown.
    other_type: str = ""
    # A death saving throw (kind "save", no ability).
    death: bool = False
    # The compendium key of the item the attack is made with ("" = none).
    item: str = ""
    # The other creature is missing hit points.
    hurt: bool = False
    # An ability check the bearer adds its proficiency to.
    proficient: bool = False


class Filter(BaseModel):
    """Which rolls a modifier touches. An empty list means any; `attacks` must all match
    ("melee", "weapon" = melee weapon attacks only), `any_attacks` at least one ("finesse",
    "ranged": Sneak Attack)."""

    rolls: list[RollKind] = []
    abilities: list[Ability] = []
    skills: Annotated[list[Name], Field(max_length=18)] = []
    attacks: list[AttackTag] = []
    any_attacks: list[AttackTag] = []
    # At least one must hold: the roll has Advantage, or an ally is within 5 feet of the
    # target and the roll doesn't have Disadvantage. Unknown before the d20: no match.
    needs: list[Need] = []
    # The other creature of the roll is within 5 feet ("near") or farther ("far").
    range: Literal["", "near", "far"] = ""
    # The other creature is (or isn't) whoever gave the bearer this modifier: the grappler,
    # the charmer. Resolved by `for_other` before matching; unresolved, it never matches.
    other: Literal["", "source", "not_source"] = ""
    # Only rolls of these spells (references), spell levels (0 = cantrips) or schools.
    spells: Annotated[list[Annotated[str, Field(max_length=80)]], Field(max_length=20)] = []
    spell_levels: Annotated[list[Annotated[int, Field(ge=0, le=9)]], Field(max_length=10)] = []
    schools: Annotated[list[Name], Field(max_length=8)] = []
    # Only Constitution saves to keep concentrating (Eldritch Mind).
    concentration: bool = False
    # Only spells or attacks that deal one of these damage types (Elemental Affinity).
    damage_types: Annotated[list[Name], Field(max_length=13)] = []
    # Only rolls against a spell (a monster's Magic Resistance).
    magical: bool = False
    # Only attack rolls with an ally of the attacker within 5 feet of the target, known
    # before the d20 (Pack Tactics).
    ally_near: bool = False
    # The other creature is of one of these types (Protection from Evil and Good: attacks
    # by Fiends, Undead…). Unknown type: no match.
    creature_types: Annotated[list[Name], Field(max_length=14)] = []
    # Only death saving throws (Beacon of Hope).
    death: bool = False
    # Only attacks made with one of these items (compendium keys: Flame Tongue's flames).
    items: Annotated[list[Annotated[str, Field(max_length=80)]], Field(max_length=40)] = []
    # Only against a creature missing any of its hit points (Colossus Slayer).
    hurt: bool = False
    # Only ability checks with a skill the bearer is proficient in (Reliable Talent).
    proficient: bool = False

    def matches(self, roll: Roll) -> bool:
        kinds = self.rolls
        return (
            (not kinds or roll.kind in kinds or (roll.kind == "initiative" and "check" in kinds))
            and (not self.abilities or roll.ability in self.abilities)
            and (not self.skills or roll.skill in self.skills)
            and set(self.attacks) <= roll.attack
            and (not self.any_attacks or bool(set(self.any_attacks) & roll.attack))
            and (not self.range or (roll.near is not None and roll.near == (self.range == "near")))
            and (not self.needs or any(_holds(n, roll) for n in self.needs))
            and not self.other
            and (not self.spells or roll.spell in self.spells)
            and (not self.spell_levels or roll.spell_level in self.spell_levels)
            and (not self.schools or roll.school.lower() in {x.lower() for x in self.schools})
            and (not self.concentration or roll.concentration)
            and (
                not self.damage_types
                or bool({t.lower() for t in self.damage_types} & roll.damage_types)
            )
            and (not self.magical or bool(roll.spell) or roll.spell_level is not None)
            and (not self.ally_near or bool(roll.ally_near))
            and (
                not self.creature_types
                or any(t.lower() in roll.other_type for t in self.creature_types if t)
            )
            and (not self.death or roll.death)
            and (not self.items or roll.item in self.items)
            and (not self.hurt or roll.hurt)
            and (not self.proficient or roll.proficient)
        )


def _holds(need: str, roll: Roll) -> bool:
    if roll.edge is None:
        return False
    if need == "advantage":
        return roll.edge == "advantage"
    return bool(roll.ally_near) and roll.edge != "disadvantage"


class Modifier(BaseModel):
    kind: ModKind
    filter: Filter = Filter()
    value: Annotated[int, Field(ge=-300, le=300)] = 0
    dice: Annotated[str, Field(max_length=20)] = ""
    # Damage types (resist, immune, vulnerable, damage parts) or conditions.
    types: Annotated[list[Name], Field(max_length=20)] = []
    # Applies to rolls made against the bearer (attacks against it have advantage).
    against: bool = False
    # In a definition: the value comes from the variable of that name (Rage damage by level).
    scale: Name = ""
    # Damage parts and reductions: only once per turn (Sneak Attack, Resistance), counted by
    # the source's name.
    once: Literal["", "turn"] = ""
    # The first roll it changes ends its effect (Vicious Mockery: the next attack roll; with
    # `against`, Guiding Bolt: the next attack roll against the bearer).
    spent: bool = False
    # Healing: + this much per level of the spell slot.
    per_slot: Annotated[int, Field(ge=0, le=10)] = 0
    # In a definition with `choose`: the creator's choice fills the filter's abilities or
    # the damage types (Hex: checks of the chosen ability).
    chosen: bool = False
    # The options the creator didn't pick fill the damage types (Fire Shield: Resistance to
    # the chosen type, the flames deal the other one).
    unchosen: bool = False


class TriggerSave(BaseModel):
    ability: Ability
    # None = the DC of whoever creates the effect, filled in when it is applied.
    dc: Annotated[int, Field(ge=1, le=40)] | None = None


class Trigger(BaseModel):
    """Something that happens to the bearer at the start or end of its own turn: an optional
    saving throw, then damage or healing, and possibly the end of the effect. "kill": the
    bearer reduces an enemy to 0 hit points (Dark One's Blessing: `temp`). "initiative":
    the bearer rolls Initiative (Superior Inspiration: `regain` a resource up to `up_to`
    uses). "hurt": the bearer takes damage (Dominate Person: it repeats the save)."""

    on: Literal["turn_start", "turn_end", "kill", "initiative", "hurt"]
    save: TriggerSave | None = None
    # Dealt on a failed save, or every time without a save.
    damage: Annotated[str, Field(max_length=30)] = ""
    damage_type: Name = ""
    # Half the damage on a successful save.
    half: bool = False
    heal: Annotated[str, Field(max_length=30)] = ""
    # Temporary hit points for the bearer.
    temp: Annotated[str, Field(max_length=30)] = ""
    # A successful save ends the effect.
    end_on_save: bool = False
    # The effect ends once it has fired.
    end: bool = False
    # Fires only if the bearer did none of these since its last turn (Rage: it ends unless
    # you attacked or forced a saving throw); never on the turn the effect began.
    unless_did: Annotated[list[Literal["attack", "save"]], Field(max_length=2)] = []
    # Resource key (class rules: "bardic_inspiration") given back, up to `up_to` uses left.
    regain: Annotated[str, Field(max_length=40)] = ""
    up_to: Annotated[int, Field(ge=0, le=20)] = 0
    # Doesn't fire if the bearer took damage of one of these types since the start of its
    # last turn (Regeneration: Acid or Fire).
    unless_hurt: Annotated[list[Name], Field(max_length=13)] = []
    # Fires only if the bearer has at least 1 hit point (the Oni's Regeneration).
    needs_hp: bool = False
    # Its healing brings the bearer back from 0 hit points, dead included (the Troll: it dies
    # only if it starts its turn at 0 HP and doesn't regenerate).
    revive: bool = False
    # Ends one of these conditions on the bearer, the first it has (Self-Restoration).
    cures: Annotated[list[Name], Field(max_length=14)] = []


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
                return L("advantage: target is {condition}, within {near}", condition=c, near=NEAR)
            return L("disadvantage: target is {condition}, within {near}", condition=c, near=NEAR)
        if f is not None and f.range == "far":
            if adv:
                return L("advantage: target is {condition}, beyond {near}", condition=c, near=NEAR)
            return L("disadvantage: target is {condition}, beyond {near}", condition=c, near=NEAR)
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


def no_crit(mods: Sourced, roll: Roll) -> str | None:
    """Name of what turns a critical hit on the bearer into a normal hit, if anything does."""
    for name, m in mods:
        if m.kind == "no_crit" and m.filter.matches(roll):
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


def d20_min(mods: Sourced, roll: Roll) -> tuple[int, str]:
    """The lowest a d20 of this roll counts as (0 = no floor), and what sets it."""
    best, why = 0, ""
    for name, m in mods:
        if m.kind == "d20_min" and not m.against and m.filter.matches(roll) and m.value > best:
            best, why = m.value, name
    return best, why


def speed(base: int, mods: Sourced) -> int:
    """Walking speed after the modifiers: a set speed (the lowest) wins over bonuses; then
    the multipliers (halved: 50 %)."""
    sets = [m.value for _, m in mods if m.kind == "speed_set"]
    if sets:
        out = max(0, min(sets))
    else:
        out = max(0, base + sum(m.value for _, m in mods if m.kind == "speed_bonus"))
    for _, m in mods:
        if m.kind == "speed_mult":
            out = out * max(0, m.value) // 100
    return out


def armor_class(
    base: int, mods: Sourced, bare: tuple[int, int] | None = None, roll: Roll | None = None
) -> int:
    """AC after the modifiers. `bare`: (Dexterity modifier, shield and item bonuses) of a
    bearer without body armor, for a new base AC (Mage Armor); None = armored. `roll`: the
    attack made against it, for AC bonuses with a filter (Arrow-Catching Shield: ranged
    attacks), which count only against a matching attack."""
    if bare is not None:
        bases = [m.value + bare[0] + bare[1] for _, m in mods if m.kind == "ac_base"]
        base = max([base, *bases])
    ac = base + sum(
        m.value
        for _, m in mods
        if m.kind == "ac_bonus"
        and (m.filter == Filter() or (roll is not None and m.filter.matches(roll)))
    )
    floors = [m.value for _, m in mods if m.kind == "ac_min"]
    return max([ac, *floors])


def types_of(mods: Sourced, kind: ModKind) -> set[str]:
    return {t.lower() for _, m in mods if m.kind == kind for t in m.types}


def conditions(mods: Sourced) -> set[str]:
    """Conditions the modifiers give, without those the bearer is immune to."""
    return types_of(mods, "condition") - types_of(mods, "condition_immunity")


def damage_extra(
    mods: Sourced,
    roll: Roll,
    damage_type: str,
    spent: frozenset[str] = frozenset(),
    against: bool = False,
) -> list[tuple[str, str, str, str]]:
    """Extra damage parts of an attack: (formula, type, reason, once). Without `types` the
    part has the attack's own damage type. `once` is the source's name for a part that
    comes once per turn (skipped if its name is in `spent`), else "". With `against`, the
    target's modifiers on attacks against it (Hunter's Mark: from its source only)."""
    out = []
    used: set[str] = set()
    for name, m in mods:
        if m.against != against or not m.filter.matches(roll):
            continue
        once = name if m.once else ""
        if once and (once in spent or once in used):
            continue
        kind = (m.types or [damage_type])[0]
        if m.kind == "damage_bonus" and m.value:
            out.append((str(m.value), kind, f"{m.value:+d} damage: {name}", once))
        elif m.kind == "damage_dice" and m.dice:
            out.append((m.dice, kind, f"+{m.dice} damage: {name}", once))
        else:
            continue
        if once:
            used.add(once)
    return out


def zone_immune(mods: Sourced, roll: Roll) -> bool:
    """Whether the bearer ignores the area of this spell (Web Walker)."""
    return any(m.kind == "zone_immunity" and m.filter.matches(roll) for _, m in mods)


def no_advantage(mods: Sourced, roll: Roll) -> str | None:
    """Name of what keeps attack rolls against the bearer from having Advantage (Elusive)."""
    return next((n for n, m in mods if m.kind == "no_advantage" and m.filter.matches(roll)), None)


def keeps_concentration(mods: Sourced, roll: Roll) -> str | None:
    """Name of what keeps damage from breaking the concentration on this spell."""
    found = (n for n, m in mods if m.kind == "keep_concentration" and m.filter.matches(roll))
    return next(found, None)


def any_scroll(mods: Sourced) -> str | None:
    """What lets the bearer read any Spell Scroll (Use Magic Device)."""
    return next((name for name, m in mods if m.kind == "any_scroll"), None)


def damage_twice(mods: Sourced, roll: Roll, spent: frozenset[str] = frozenset()) -> str | None:
    """Name of what rolls a hit's own damage twice (the higher roll counts), if anything;
    one that comes once per turn is skipped when its name is in `spent`."""
    for name, m in mods:
        if m.kind != "damage_twice" or m.against or not m.filter.matches(roll):
            continue
        if not (m.once and name in spent):
            return name
    return None


def evasion(mods: Sourced, roll: Roll) -> str | None:
    """Name of what gives the bearer Evasion on this save, if anything: no damage on a
    success and half on a failure, for effects that deal half damage on a success."""
    for name, m in mods:
        if m.kind == "evasion" and not m.against and m.filter.matches(roll):
            return name
    return None


def heal_bonus(mods: Sourced, roll: Roll, slot: int) -> tuple[int, list[str]]:
    """Extra hit points restored by a heal, with the names of where they come from."""
    total, names = 0, []
    for name, m in mods:
        if m.kind == "heal_bonus" and not m.against and m.filter.matches(roll):
            total += m.value + m.per_slot * slot
            names.append(name)
    return total, names


def heal_max(mods: Sourced, roll: Roll, against: bool = False) -> str | None:
    """Name of what makes a heal's dice give their maximum, if anything: the healer's
    modifiers (Supreme Healing), or with `against` the healed creature's (Beacon of Hope)."""
    for name, m in mods:
        if m.kind == "heal_max" and m.against == against and m.filter.matches(roll):
            return name
    return None


def heal_self(mods: Sourced, roll: Roll, slot: int) -> tuple[int, str] | None:
    """Hit points the healer regains when healing someone else, and from what."""
    for name, m in mods:
        if m.kind == "heal_self" and not m.against and m.filter.matches(roll):
            return m.value + m.per_slot * slot, name
    return None


def potent(mods: Sourced, roll: Roll) -> str | None:
    """Name of what makes a missed or saved cantrip deal half damage, if anything."""
    for name, m in mods:
        if m.kind == "potent" and not m.against and m.filter.matches(roll):
            return name
    return None


def ward(mods: Sourced, roll: Roll) -> str | None:
    """Name of what stops the damage of this roll dealt to the bearer, if anything."""
    for name, m in mods:
        if m.kind == "ward" and not m.against and m.filter.matches(roll):
            return name
    return None


def dc_bonus(mods: Sourced, roll: Roll) -> tuple[int, list[str]]:
    """How much the bearer's spell save DC goes up for this spell, and from what."""
    total, names = 0, []
    for name, m in mods:
        if m.kind == "dc_bonus" and not m.against and m.filter.matches(roll):
            total += m.value
            names.append(name)
    return total, names


def boosts(mods: Sourced, roll: Roll) -> list[tuple[str, str]]:
    """(source name, dice) the bearer may add to this failed d20 test."""
    return [
        (name, m.dice)
        for name, m in mods
        if m.kind == "boost" and m.dice and not m.against and m.filter.matches(roll)
    ]


def crit_range(base: int, mods: Sourced, roll: Roll) -> int:
    lows = [m.value for _, m in mods if m.kind == "crit_range" and m.filter.matches(roll)]
    return min([base, *[v for v in lows if 2 <= v <= 20]])


def attack_roll(
    ability: str | None,
    melee: bool,
    spell: bool,
    near: bool | None = None,
    tags: list[str] | tuple[str, ...] = (),
) -> Roll:
    """The `Roll` of an attack: its ability, tags and whether the target is within 5 ft.
    An Unarmed Strike is not a weapon attack."""
    spell = spell or "spell" in tags
    kind = "spell" if spell else None if "unarmed" in tags else "weapon"
    out = {"melee" if melee else "ranged", *tags} | ({kind} if kind else set())
    return Roll("attack", ability, None, frozenset(out), near)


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
