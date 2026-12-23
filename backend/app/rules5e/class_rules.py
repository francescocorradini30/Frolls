"""Hand-curated SRD 5.2 class and species rules that the Open5e data lacks or gets wrong.

Pure data and small functions over a `Ctx` (class levels, Proficiency Bonus, modifiers), so the
formulas never go into the sheet and there is no expression language. Used by the importer
(patches baked into classes.json) and by the build engine (resources, hooks, slot tables).
"""

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Literal

from app.rules5e.data import SKILLS

Reset = Literal["short", "long", "none"]


@dataclass(frozen=True)
class Ctx:
    # Class key without prefix ("fighter") -> level.
    levels: dict[str, int]
    pb: int = 2
    mods: dict[str, int] = field(default_factory=dict)
    subclasses: frozenset[str] = frozenset()
    species: str = ""
    lineage: str = ""

    @property
    def level(self) -> int:
        return sum(self.levels.values())

    def lv(self, cls: str) -> int:
        return self.levels.get(cls, 0)

    def mod(self, ability: str) -> int:
        return self.mods.get(ability, 0)


def step(level: int, table: dict[int, int]) -> int:
    """The value of the highest threshold reached (0 below the first)."""
    reached = [lv for lv in table if level >= lv]
    return table[max(reached)] if reached else 0


# --- Class patches (Open5e's saves are wrong for several classes) ---------------------------
SAVES = {
    "barbarian": ["str", "con"],
    "bard": ["dex", "cha"],
    "cleric": ["wis", "cha"],
    "druid": ["int", "wis"],
    "fighter": ["str", "con"],
    "monk": ["str", "dex"],
    "paladin": ["wis", "cha"],
    "ranger": ["str", "dex"],
    "rogue": ["dex", "int"],
    "sorcerer": ["con", "cha"],
    "warlock": ["wis", "cha"],
    "wizard": ["int", "wis"],
}
CASTER: dict[str, Literal["full", "half", "pact", "none"]] = {
    "bard": "full",
    "cleric": "full",
    "druid": "full",
    "sorcerer": "full",
    "wizard": "full",
    "paladin": "half",
    "ranger": "half",
    "warlock": "pact",
}
SPELL_ABILITY = {
    "bard": "cha",
    "cleric": "wis",
    "druid": "wis",
    "sorcerer": "cha",
    "wizard": "int",
    "paladin": "cha",
    "ranger": "wis",
    "warlock": "cha",
}

# --- Spell slots ------------------------------------------------------------------------------
# Multiclass caster level -> slots for levels 1..9 (SRD 5.2 Multiclass Spellcaster table).
FULL_SLOTS = [
    [2],
    [3],
    [4, 2],
    [4, 3],
    [4, 3, 2],
    [4, 3, 3],
    [4, 3, 3, 1],
    [4, 3, 3, 2],
    [4, 3, 3, 3, 1],
    [4, 3, 3, 3, 2],
    [4, 3, 3, 3, 2, 1],
    [4, 3, 3, 3, 2, 1],
    [4, 3, 3, 3, 2, 1, 1],
    [4, 3, 3, 3, 2, 1, 1],
    [4, 3, 3, 3, 2, 1, 1, 1],
    [4, 3, 3, 3, 2, 1, 1, 1],
    [4, 3, 3, 3, 2, 1, 1, 1, 1],
    [4, 3, 3, 3, 3, 1, 1, 1, 1],
    [4, 3, 3, 3, 3, 2, 1, 1, 1],
    [4, 3, 3, 3, 3, 2, 2, 1, 1],
]
# Warlock level -> (slot count, slot level).
PACT_SLOTS = {1: (1, 1), 2: (2, 1), 3: (2, 2), 5: (2, 3), 7: (2, 4), 9: (2, 5), 11: (3, 5)}
PACT_SLOTS |= {17: (4, 5)}


def caster_level(levels: dict[str, int]) -> int:
    """Full casters count fully, half casters half rounded up (2024 rule)."""
    total = 0
    for cls, lv in levels.items():
        kind = CASTER.get(cls, "none")
        total += lv if kind == "full" else (lv + 1) // 2 if kind == "half" else 0
    return min(total, 20)


def slots(levels: dict[str, int]) -> dict[str, int]:
    """Spell level ("1".."9") -> maximum slots (Pact Magic excluded)."""
    n = caster_level(levels)
    return {str(i + 1): c for i, c in enumerate(FULL_SLOTS[n - 1])} if n else {}


def pact(warlock_level: int) -> tuple[int, int] | None:
    """(count, slot level) of Pact Magic slots."""
    if warlock_level < 1:
        return None
    lv = max(k for k in PACT_SLOTS if warlock_level >= k)
    return PACT_SLOTS[lv]


# --- Resources --------------------------------------------------------------------------------
@dataclass(frozen=True)
class ResourceRule:
    name: str
    applies: Callable[[Ctx], bool]
    max: Callable[[Ctx], int]
    reset: Reset = "long"
    short_regain: Literal["all", "one"] | None = None
    # Feature key (without prefix) whose card shows the uses pips.
    feature: str = ""
    # Reset changes with level (Bardic Inspiration: short from level 5).
    reset_at: Callable[[Ctx], Reset] | None = None


RESOURCES: dict[str, ResourceRule] = {
    "rage": ResourceRule(
        "Rage",
        lambda c: c.lv("barbarian") >= 1,
        lambda c: step(c.lv("barbarian"), {1: 2, 3: 3, 6: 4, 12: 5, 17: 6}),
        short_regain="one",
        feature="barbarian_rage",
    ),
    "bardic_inspiration": ResourceRule(
        "Bardic Inspiration",
        lambda c: c.lv("bard") >= 1,
        lambda c: max(1, c.mod("cha")),
        feature="bard_bardic-inspiration",
        reset_at=lambda c: "short" if c.lv("bard") >= 5 else "long",
    ),
    "channel_divinity": ResourceRule(
        "Channel Divinity",
        lambda c: c.lv("cleric") >= 2 or c.lv("paladin") >= 3,
        lambda c: max(
            step(c.lv("cleric"), {2: 2, 6: 3, 18: 4}), step(c.lv("paladin"), {3: 2, 11: 3})
        ),
        short_regain="one",
        feature="cleric_channel-divinity",
    ),
    "focus_points": ResourceRule(
        "Focus Points",
        lambda c: c.lv("monk") >= 2,
        lambda c: c.lv("monk"),
        reset="short",
        feature="monk_monks-focus",
    ),
    "sorcery_points": ResourceRule(
        "Sorcery Points",
        lambda c: c.lv("sorcerer") >= 2,
        lambda c: c.lv("sorcerer"),
        feature="sorcerer_font-of-magic",
    ),
    "innate_sorcery": ResourceRule(
        "Innate Sorcery",
        lambda c: c.lv("sorcerer") >= 1,
        lambda c: 2,
        feature="sorcerer_innate-sorcery",
    ),
    "sorcerous_restoration": ResourceRule(
        "Sorcerous Restoration",
        lambda c: c.lv("sorcerer") >= 5,
        lambda c: 1,
        feature="sorcerer_sorcerous-restoration",
    ),
    "second_wind": ResourceRule(
        "Second Wind",
        lambda c: c.lv("fighter") >= 1,
        lambda c: step(c.lv("fighter"), {1: 2, 4: 3, 10: 4}),
        short_regain="one",
        feature="fighter_second-wind",
    ),
    "uncanny_metabolism": ResourceRule(
        "Uncanny Metabolism",
        lambda c: c.lv("monk") >= 2,
        lambda c: 1,
        feature="monk_uncanny-metabolism",
    ),
    "wholeness_of_body": ResourceRule(
        "Wholeness of Body",
        lambda c: "warrior-of-the-open-hand" in c.subclasses and c.lv("monk") >= 6,
        lambda c: max(1, c.mod("wis")),
        feature="monk_warrior-of-the-open-hand_wholeness-of-body",
    ),
    "persistent_rage": ResourceRule(
        "Persistent Rage",
        lambda c: c.lv("barbarian") >= 15,
        lambda c: 1,
        feature="barbarian_persistent-rage",
    ),
    "intimidating_presence": ResourceRule(
        "Intimidating Presence",
        lambda c: "path-of-the-berserker" in c.subclasses and c.lv("barbarian") >= 14,
        lambda c: 1,
        feature="path-of-the-berserker_intimidating-presence",
    ),
    "natures_veil": ResourceRule(
        "Nature's Veil",
        lambda c: c.lv("ranger") >= 14,
        lambda c: max(1, c.mod("wis")),
        feature="ranger_natures-veil",
    ),
    "action_surge": ResourceRule(
        "Action Surge",
        lambda c: c.lv("fighter") >= 2,
        lambda c: step(c.lv("fighter"), {2: 1, 17: 2}),
        reset="short",
        feature="fighter_action-surge",
    ),
    "indomitable": ResourceRule(
        "Indomitable",
        lambda c: c.lv("fighter") >= 9,
        lambda c: step(c.lv("fighter"), {9: 1, 13: 2, 17: 3}),
        feature="fighter_indomitable",
    ),
    "lay_on_hands": ResourceRule(
        "Lay on Hands",
        lambda c: c.lv("paladin") >= 1,
        lambda c: 5 * c.lv("paladin"),
        feature="paladin_lay-on-hands",
    ),
    "paladins_smite": ResourceRule(
        "Paladin's Smite (free Divine Smite)",
        lambda c: c.lv("paladin") >= 2,
        lambda c: 1,
        feature="paladin_paladins-smite",
    ),
    "tireless": ResourceRule(
        "Tireless",
        lambda c: c.lv("ranger") >= 10,
        lambda c: max(1, c.mod("wis")),
        feature="ranger_tireless",
    ),
    "wild_shape": ResourceRule(
        "Wild Shape",
        lambda c: c.lv("druid") >= 2,
        lambda c: step(c.lv("druid"), {2: 2, 6: 3, 17: 4}),
        short_regain="one",
        feature="druid_wild-shape",
    ),
    "favored_enemy": ResourceRule(
        "Favored Enemy (Hunter's Mark)",
        lambda c: c.lv("ranger") >= 1,
        lambda c: step(c.lv("ranger"), {1: 2, 5: 3, 9: 4, 13: 5, 17: 6}),
        feature="ranger_favored-enemy",
    ),
    "magical_cunning": ResourceRule(
        "Magical Cunning",
        lambda c: c.lv("warlock") >= 2,
        lambda c: 1,
        feature="warlock_magical-cunning",
    ),
    "arcane_recovery": ResourceRule(
        "Arcane Recovery",
        lambda c: c.lv("wizard") >= 1,
        lambda c: 1,
        feature="wizard_arcane-recovery",
    ),
    "dark_ones_own_luck": ResourceRule(
        "Dark One's Own Luck",
        lambda c: "fiend-patron" in c.subclasses and c.lv("warlock") >= 6,
        lambda c: max(1, c.mod("cha")),
        feature="warlock_fiend-patron_dark-ones-own-luck",
    ),
    "hurl_through_hell": ResourceRule(
        "Hurl Through Hell",
        lambda c: "fiend-patron" in c.subclasses and c.lv("warlock") >= 14,
        lambda c: 1,
        feature="warlock_fiend-patron_hurl-through-hell",
    ),
    "breath_weapon": ResourceRule(
        "Breath Weapon", lambda c: c.species == "dragonborn", lambda c: c.pb
    ),
    "draconic_flight": ResourceRule(
        "Draconic Flight", lambda c: c.species == "dragonborn" and c.level >= 5, lambda c: 1
    ),
    "giant_ancestry": ResourceRule(
        "Giant Ancestry", lambda c: c.species == "goliath", lambda c: c.pb
    ),
    "large_form": ResourceRule(
        "Large Form", lambda c: c.species == "goliath" and c.level >= 5, lambda c: 1
    ),
    "adrenaline_rush": ResourceRule(
        "Adrenaline Rush", lambda c: c.species == "orc", lambda c: c.pb, reset="short"
    ),
    "relentless_endurance": ResourceRule(
        "Relentless Endurance", lambda c: c.species == "orc", lambda c: 1
    ),
    "stonecunning": ResourceRule("Stonecunning", lambda c: c.species == "dwarf", lambda c: c.pb),
    "speak_with_animals": ResourceRule(
        "Speak with Animals (free)",
        lambda c: c.lineage == "forest-gnome",
        lambda c: c.pb,
    ),
}


def resources(ctx: Ctx) -> dict[str, tuple[str, int, Reset, Literal["all", "one"] | None]]:
    """Resource key -> (name, max, reset, short_regain) for the resources that apply."""
    out = {}
    for key, rule in RESOURCES.items():
        if rule.applies(ctx):
            reset = rule.reset_at(ctx) if rule.reset_at else rule.reset
            out[key] = (rule.name, rule.max(ctx), reset, rule.short_regain)
    return out


# --- Hooks: numbers the sheet already computes ---------------------------------------------
def extra_attack(ctx: Ctx) -> int:
    """Attacks per Attack action."""
    n = step(ctx.lv("fighter"), {5: 2, 11: 3, 20: 4})
    if any(ctx.lv(c) >= 5 for c in ("barbarian", "monk", "paladin", "ranger")):
        n = max(n, 2)
    return max(n, 1)


def crit_range(ctx: Ctx) -> int:
    if "champion" in ctx.subclasses:
        return step(ctx.lv("fighter"), {3: 19, 15: 18}) or 20
    return 20


def martial_arts_die(ctx: Ctx) -> str:
    return "1d" + str(step(ctx.lv("monk"), {1: 6, 5: 8, 11: 10, 17: 12}))


def sneak_attack(ctx: Ctx) -> str:
    return f"{(ctx.lv('rogue') + 1) // 2}d6" if ctx.lv("rogue") else ""


def rage_damage(ctx: Ctx) -> int:
    return step(ctx.lv("barbarian"), {1: 2, 9: 3, 16: 4})


def unarmored_ac(ctx: Ctx, shield: bool) -> list[tuple[str, int]]:
    """Unarmored Defense formulas that apply (label, AC without shield)."""
    dex = ctx.mod("dex")
    out = []
    if ctx.lv("barbarian"):
        out.append(("Unarmored Defense", 10 + dex + ctx.mod("con")))
    if ctx.lv("monk") and not shield:
        out.append(("Unarmored Defense", 10 + dex + ctx.mod("wis")))
    if "draconic-sorcery" in ctx.subclasses and ctx.lv("sorcerer") >= 3:
        out.append(("Draconic Resilience", 10 + dex + ctx.mod("cha")))
    return out


def speed_bonus(ctx: Ctx, armor: str | None, shield: bool) -> int:
    """Unarmored Movement (no armor, no shield) and Fast Movement (no Heavy armor)."""
    bonus = 0
    if ctx.lv("monk") >= 2 and armor is None and not shield:
        bonus += step(ctx.lv("monk"), {2: 10, 6: 15, 10: 20, 14: 25, 18: 30})
    if ctx.lv("barbarian") >= 5 and armor != "heavy":
        bonus += 10
    return bonus


def half_proficiency(ctx: Ctx) -> bool:
    """Jack of All Trades: half the Proficiency Bonus on checks with unproficient skills."""
    return ctx.lv("bard") >= 2


def hp_bonus(ctx: Ctx) -> int:
    """Dwarven Toughness and Draconic Resilience."""
    bonus = ctx.level if ctx.species == "dwarf" else 0
    if "draconic-sorcery" in ctx.subclasses:
        bonus += ctx.lv("sorcerer")
    return bonus


# The Monk's Martial Arts die, for formulas.
_MARTIAL_DIE = {"of": "monk", "steps": {1: 6, 5: 8, 11: 10, 17: 12}}


# --- Feature uses (what clicking the feature does) --------------------------------------------
# Feature key without prefix -> Use dict (rules5e.sheet.Use) and the resource it spends.
FEATURE_USES: dict[str, tuple[dict, str]] = {
    "fighter_second-wind": (
        {"kind": "heal", "formula": "1d10+@fighter", "cost": "bonus", "target": "self"},
        "second_wind",
    ),
    "barbarian_rage": (
        {"kind": "effect", "effect": "rage", "cost": "bonus", "target": "self"},
        "rage",
    ),
    "bard_bardic-inspiration": (
        {"kind": "effect", "effect": "bardic_inspiration", "cost": "bonus"},
        "bardic_inspiration",
    ),
    "barbarian_reckless-attack": (
        {"kind": "effect", "effect": "reckless_attack", "cost": "other", "target": "self"},
        "",
    ),
    "fighter_action-surge": (
        {"kind": "grant", "grants": {"action": 1}, "cost": "other", "target": "self"},
        "action_surge",
    ),
    "fighter_indomitable": (
        {"kind": "reroll", "formula": "@fighter", "cost": "other", "on": "save_failed"},
        "indomitable",
    ),
    # Uncanny Dodge: reaction when an attack hits you, halve its damage.
    "rogue_uncanny-dodge": ({"kind": "halve", "cost": "reaction", "on": "hit_by"}, ""),
    # Martial Arts: an Unarmed Strike as a Bonus Action.
    "monk_martial-arts": (
        {"kind": "attacks", "formula": "1", "with_tag": "unarmed", "cost": "bonus"},
        "",
    ),
    # Deflect Attacks: reaction when hit by bludgeoning, piercing or slashing damage, reduce
    # the total by 1d10 + Dexterity + Monk level.
    "monk_deflect-attacks": (
        {"kind": "reduce", "formula": "1d10+@dex+@monk", "cost": "reaction", "on": "hit_by",
         "types": ["bludgeoning", "piercing", "slashing"]},
        "",
    ),
    # Stunning Strike: once per turn on a hit with a Monk weapon or an Unarmed Strike, 1 Focus
    # Point: Constitution save or Stunned until the start of your next turn; on a success,
    # half Speed and Advantage on the next attack against it.
    "monk_stunning-strike": (
        {"kind": "save", "save": "con", "dc_ability": "wis", "cost": "other", "on": "hit",
         "once": "turn", "attack": {"any_attacks": ["monk", "unarmed"]},
         "effects": [
             {"to": "targets", "effect": {
                 "name": "Stunned", "duration": "until the start of your next turn",
                 "rounds": 1, "when": "start",
                 "modifiers": [{"kind": "condition", "types": ["stunned"]}]}},
             {"to": "saved", "effect": {
                 "name": "Stunning Strike", "duration": "until the start of your next turn",
                 "rounds": 1, "when": "start",
                 "modifiers": [{"kind": "advantage", "filter": {"rolls": ["attack"]},
                                "against": True}]}},
             {"to": "saved", "effect": {
                 "name": "Half Speed", "duration": "until the start of your next turn",
                 "rounds": 1, "when": "start",
                 "modifiers": [{"kind": "speed_mult", "value": 50}]}},
         ]},
        "focus_points",
    ),
}

# Paladin: Lay on Hands heals from its pool (the player picks how much); its 5-point cure of
# Poisoned is one more use (FEATURE_EXTRAS).
FEATURE_USES |= {
    "paladin_lay-on-hands": (
        {"kind": "heal", "pool": True, "cost": "bonus"},
        "lay_on_hands",
    ),
    # Paladin's Smite: Divine Smite without a slot, once per Long Rest, offered on hits.
    "paladin_paladins-smite": (
        {"kind": "spell", "spell": "srd-2024_divine-smite", "cost": "bonus", "on": "hit"},
        "paladins_smite",
    ),
    # Abjure Foes: Channel Divinity, creatures of your choice (up to your Charisma modifier)
    # make a Wisdom save or are Frightened for 1 minute.
    "paladin_abjure-foes": (
        {"kind": "save", "save": "wis", "dc_ability": "cha", "cost": "action",
         "effects": [{"to": "targets", "effect": {
             "name": "Abjure Foes", "duration": "1 minute or until it takes damage",
             "rounds": 10, "modifiers": [{"kind": "condition", "types": ["frightened"]}]}}]},
        "channel_divinity",
    ),
    # Ranger: Favored Enemy casts Hunter's Mark without a slot.
    "ranger_favored-enemy": (
        {"kind": "spell", "spell": "srd-2024_hunters-mark", "cost": "bonus"},
        "favored_enemy",
    ),
    # Tireless: Magic action, 1d8 + Wisdom temporary hit points.
    "ranger_tireless": (
        {"kind": "temp", "formula": "1d8+@wis", "cost": "action", "target": "self"},
        "tireless",
    ),
}

# Warlock, Cleric, Wizard (stage 5b).
_CANTRIP_DICE = {"of": "cleric", "steps": {2: 1, 7: 2, 13: 3, 18: 4}}
FEATURE_USES |= {
    # Magical Cunning: half the Pact Magic slots back (round up); all of them at 20
    # (Eldritch Master).
    "warlock_magical-cunning": (
        {"kind": "recover", "slots": "pact", "formula": "{n}", "cost": "other",
         "target": "self", "vars": {"n": {"of": "warlock", "steps": {2: 1, 11: 2, 20: 4}}}},
        "magical_cunning",
    ),
    # Arcane Recovery: spell slots back whose levels add up to half the Wizard level (round
    # up), none of level 6 or higher.
    "wizard_arcane-recovery": (
        {"kind": "recover", "slots": "spell", "formula": "{n}", "max_level": 5, "cost": "other",
         "target": "self",
         "vars": {"n": {"of": "wizard", "steps": {1: 1, 3: 2, 5: 3, 7: 4, 9: 5, 11: 6, 13: 7,
                                                   15: 8, 17: 9, 19: 10}}}},
        "arcane_recovery",
    ),
    # Preserve Life: five times the Cleric level shared among Bloodied creatures, none above
    # half its hit point maximum.
    "cleric_life-domain_preserve-life": (
        {"kind": "heal", "formula": "5*@cleric", "split": True, "up_to_half": True,
         "cost": "action"},
        "channel_divinity",
    ),
    # Dark One's Own Luck: + 1d10 to a failed saving throw.
    "warlock_fiend-patron_dark-ones-own-luck": (
        {"kind": "boost", "formula": "1d10", "on": "save_failed", "cost": "other"},
        "dark_ones_own_luck",
    ),
    # Fiendish Resilience: Resistance to a damage type of your choice (not Force) until you
    # choose another.
    "warlock_fiend-patron_fiendish-resilience": (
        {"kind": "effect", "cost": "other", "target": "self",
         "effects": [{"to": "self", "effect": {
             "name": "Fiendish Resilience", "duration": "until you choose another type",
             "rounds": None,
             "choose": {"kind": "damage_type", "options": [
                 "acid", "bludgeoning", "cold", "fire", "lightning", "necrotic", "piercing",
                 "poison", "psychic", "radiant", "slashing", "thunder"]},
             "modifiers": [{"kind": "resist", "chosen": True}]}}]},
        "",
    ),
    # Hurl Through Hell: once per turn on a hit, Charisma save or 8d10 Psychic and
    # Incapacitated until the end of your next turn.
    "warlock_fiend-patron_hurl-through-hell": (
        {"kind": "save", "save": "cha", "dc_ability": "cha", "cost": "other", "on": "hit",
         "once": "turn", "formula": "8d10", "damage_type": "psychic",
         "effects": [{"to": "targets", "effect": {
             "name": "Hurled Through Hell", "duration": "until the end of your next turn",
             "rounds": 1, "when": "end",
             "modifiers": [{"kind": "condition", "types": ["incapacitated"]}]}}]},
        "hurl_through_hell",
    ),
    # Invocations that cast a spell without a slot.
    "warlock_armor-of-shadows": (
        {"kind": "spell", "spell": "srd-2024_mage-armor", "cost": "action", "target": "self"}, ""
    ),
    "warlock_fiendish-vigor": (
        {"kind": "spell", "spell": "srd-2024_false-life", "cost": "action", "target": "self"}, ""
    ),
    "warlock_ascendant-step": (
        {"kind": "spell", "spell": "srd-2024_levitate", "cost": "action", "target": "self"}, ""
    ),
    "warlock_mask-of-many-faces": (
        {"kind": "spell", "spell": "srd-2024_disguise-self", "cost": "action", "target": "self"},
        "",
    ),
    "warlock_master-of-myriad-forms": (
        {"kind": "spell", "spell": "srd-2024_alter-self", "cost": "action", "target": "self"}, ""
    ),
    "warlock_misty-visions": (
        {"kind": "spell", "spell": "srd-2024_silent-image", "cost": "action"}, ""
    ),
    "warlock_otherworldly-leap": (
        {"kind": "spell", "spell": "srd-2024_jump", "cost": "bonus", "target": "self"}, ""
    ),
    "warlock_one-with-shadows": (
        {"kind": "spell", "spell": "srd-2024_invisibility", "cost": "action", "target": "self"},
        "",
    ),
}

# Feat key without prefix -> its ability score increase (AbilityIncrease dict); the
# Ability Score Improvement feat itself is the ASI choice.
_BOON = {"amount": 1, "abilities": [], "max": 30}
FEAT_INCREASES: dict[str, dict] = {
    "grappler": {"amount": 1, "abilities": ["str", "dex"], "max": 20},
    **{
        f"boon-of-{name}": _BOON
        for name in (
            "combat-prowess", "dimensional-travel", "fate", "irresistible-offense",
            "spell-recall", "truesight", "the-night-spirit",
        )
    },
}  # fmt: skip

# Feat key without prefix -> the choices it asks for (FeatAsk dicts).
FEAT_ASKS: dict[str, list[dict]] = {
    "magic-initiate": [
        {"id": "list", "kind": "spell_list", "label": "spell list",
         "options": ["Cleric", "Druid", "Wizard"]},
        {"id": "casting", "kind": "ability", "label": "spellcasting ability",
         "options": ["int", "wis", "cha"]},
        {"id": "cantrips", "kind": "spells", "label": "cantrips", "count": 2, "level": 0,
         "list_from": "list"},
        {"id": "spell", "kind": "spells", "label": "level 1 spell", "level": 1,
         "list_from": "list", "free": True},
    ],
    "skilled": [{"id": "skills", "kind": "skills", "label": "skills", "count": 3}],
}  # fmt: skip


def _strikes(group: dict, effect: dict) -> dict:
    """A use offered on the bearer's hit, one of a group."""
    return {"cost": "other", "on": "hit", **group, **effect}


# Cunning Strike: dice of Sneak Attack traded for an effect, one per hit (two from level 11).
_CUNNING = {"group": "cunning_strike", "dc_ability": "dex", "half_on_save": False,
            "group_max": {"of": "rogue", "steps": {5: 1, 11: 2}}}  # fmt: skip
# Open Hand Technique: one effect per hit of Flurry of Blows.
_OPEN_HAND = {"group": "open_hand", "dc_ability": "wis", "half_on_save": False,
              "attack": {"attacks": ["flurry"]}}  # fmt: skip


def _sneak(dice: int) -> dict:
    return {"source": "Sneak Attack", "dice": dice}


def _repeat(ability: str) -> list[dict]:
    """The save repeated at the end of each of the bearer's turns."""
    return [{"on": "turn_end", "save": {"ability": ability}, "end_on_save": True}]


# Martial classes (stage 18a).
FEATURE_USES |= {
    # Steady Aim: before moving, Advantage on the next attack this turn; Speed 0.
    "rogue_steady-aim": (
        {"kind": "effect", "cost": "bonus", "target": "self", "unmoved": True, "effects": [
            {"to": "self", "effect": {
                "name": "Steady Aim", "duration": "this turn: your next attack roll",
                "rounds": 1, "when": "end", "ends_on": "bearer",
                "modifiers": [{"kind": "advantage", "spent": True,
                               "filter": {"rolls": ["attack"]}}]}},
            {"to": "self", "effect": {
                "name": "Steadied", "duration": "until the end of this turn",
                "rounds": 1, "when": "end", "ends_on": "bearer",
                "modifiers": [{"kind": "speed_set", "value": 0}]}},
        ]},
        "",
    ),
    # Uncanny Metabolism: when rolling Initiative, every Focus Point back and some healing.
    "monk_uncanny-metabolism": (
        {"kind": "recover", "resource": "focus_points", "formula": "@monk", "cost": "other",
         "target": "self", "also_heal": "1d{die}+@monk", "vars": {"die": _MARTIAL_DIE}},
        "uncanny_metabolism",
    ),
    "monk_warrior-of-the-open-hand_wholeness-of-body": (
        {"kind": "heal", "formula": "1d{die}+@wis", "cost": "bonus", "target": "self",
         "vars": {"die": _MARTIAL_DIE}},
        "wholeness_of_body",
    ),
    # Deflect Energy: Deflect Attacks against the other damage types.
    "monk_deflect-energy": (
        {"kind": "reduce", "formula": "1d10+@dex+@monk", "cost": "reaction", "on": "hit_by",
         "types": ["acid", "cold", "fire", "force", "lightning", "necrotic", "poison", "psychic",
                   "radiant", "thunder"]},
        "",
    ),
    # Disciplined Survivor: a failed save rolled again for 1 Focus Point.
    "monk_disciplined-survivor": (
        {"kind": "reroll", "cost": "other", "on": "save_failed"},
        "focus_points",
    ),
    "monk_superior-defense": (
        {"kind": "effect", "cost": "other", "target": "self", "amount": 3, "effects": [
            {"to": "self", "effect": {
                "name": "Superior Defense", "duration": "1 minute", "rounds": 10,
                "ends_if": ["incapacitated"],
                "modifiers": [{"kind": "resist", "types": [
                    "acid", "bludgeoning", "cold", "fire", "lightning", "necrotic", "piercing",
                    "poison", "psychic", "radiant", "slashing", "thunder"]}]}}]},
        "focus_points",
    ),
    # Retaliation: a melee attack against a creature within 5 feet that damaged you.
    "path-of-the-berserker_retaliation": (
        {"kind": "strike", "cost": "reaction", "on": "damaged", "range_ft": 5},
        "",
    ),
    "path-of-the-berserker_intimidating-presence": (
        {"kind": "save", "save": "wis", "dc_ability": "str", "cost": "bonus", "range_ft": 30,
         "half_on_save": False,
         "effects": [{"to": "targets", "effect": {
             "name": "Intimidating Presence", "duration": "1 minute", "rounds": 10,
             "modifiers": [{"kind": "condition", "types": ["frightened"]}],
             "triggers": _repeat("wis")}}]},
        "intimidating_presence",
    ),
    # Persistent Rage: when rolling Initiative, every use of Rage back.
    "barbarian_persistent-rage": (
        {"kind": "recover", "resource": "rage", "formula": "20", "cost": "other",
         "target": "self"},
        "persistent_rage",
    ),
    # Studied Attacks: a miss gives Advantage on the next attack against that creature.
    "fighter_studied-attacks": (
        {"kind": "effect", "cost": "other", "on": "miss", "auto": True, "effects": [
            {"to": "targets", "effect": {
                "name": "Studied", "duration": "until the end of the attacker's next turn",
                "rounds": 1, "when": "end",
                "modifiers": [{"kind": "advantage", "against": True, "spent": True,
                               "filter": {"rolls": ["attack"], "other": "source"}}]}}]},
        "",
    ),
    # Sacred Weapon: + Charisma to attack rolls with a melee weapon for 10 minutes.
    "paladin_oath-of-devotion_sacred-weapon": (
        {"kind": "effect", "cost": "other", "target": "self", "effects": [
            {"to": "self", "effect": {
                "name": "Sacred Weapon", "duration": "10 minutes", "rounds": 100,
                "modifiers": [{"kind": "roll_bonus", "value": 1, "scale": "cha",
                               "filter": {"rolls": ["attack"], "attacks": ["melee", "weapon"]}}],
                "vars": {"cha": {"of": "cha", "min": 1}}}}]},
        "channel_divinity",
    ),
    "ranger_natures-veil": (
        {"kind": "effect", "cost": "bonus", "target": "self", "effects": [
            {"to": "self", "effect": {
                "name": "Nature's Veil", "duration": "until the end of your next turn",
                "rounds": 1, "when": "end",
                "modifiers": [{"kind": "condition", "types": ["invisible"]}]}}]},
        "natures_veil",
    ),
    # Hunter's options (CLASS_CHOICES).
    "ranger_horde-breaker": (
        {"kind": "follow_up", "on": "hit", "once": "turn", "cost": "other", "range_ft": 5,
         "full_damage": True, "attack": {"attacks": ["weapon"]}},
        "",
    ),
    "ranger_multiattack-defense": (
        {"kind": "effect", "on": "hit_by", "auto": True, "cost": "other", "effects": [
            {"to": "targets", "effect": {
                "name": "Multiattack Defense", "duration": "until the end of this turn",
                "rounds": 1, "when": "end", "ends_on": "bearer",
                "modifiers": [{"kind": "disadvantage",
                               "filter": {"rolls": ["attack"], "other": "source"}}]}}]},
        "",
    ),
    # Superior Hunter's Defense: Resistance to the damage of the hit.
    "ranger_hunter_superior-hunters-defense": (
        {"kind": "halve", "cost": "reaction", "on": "hit_by"},
        "",
    ),
}

# Feature key without prefix -> more uses it gives, each one more feature on the sheet:
# (name, Use dict, resource).
FEATURE_EXTRAS: dict[str, list[tuple[str, dict, str]]] = {
    "rogue_cunning-strike": [
        ("Cunning Strike: Poison (1d6)", _strikes(_CUNNING, {
            "kind": "save", "save": "con", "trade": _sneak(1),
            "effects": [{"to": "targets", "effect": {
                "name": "Poisoned", "duration": "1 minute", "rounds": 10,
                "modifiers": [{"kind": "condition", "types": ["poisoned"]}],
                "triggers": _repeat("con")}}]}), ""),
        ("Cunning Strike: Trip (1d6)", _strikes(_CUNNING, {
            "kind": "save", "save": "dex", "trade": _sneak(1), "max_size": "large",
            "effects": [{"to": "targets", "effect": {
                "name": "Tripped", "rounds": None, "statuses": ["prone"]}}]}), ""),
        ("Cunning Strike: Withdraw (1d6)", _strikes(_CUNNING, {
            "kind": "effect", "trade": _sneak(1),
            "effects": [{"to": "self", "effect": {
                "name": "Withdraw", "duration": "this turn: half your Speed more",
                "rounds": 1, "when": "end", "ends_on": "bearer",
                "modifiers": [{"kind": "no_opportunity"},
                              {"kind": "speed_bonus", "scale": "half"}],
                "vars": {"half": {"of": "speed", "steps": {
                    n * 10: n * 5 for n in range(1, 13)}}}}}]}), ""),
    ],
    "rogue_devious-strikes": [
        ("Devious Strike: Daze (2d6)", _strikes(_CUNNING, {
            "kind": "save", "save": "con", "trade": _sneak(2),
            "effects": [{"to": "targets", "effect": {
                "name": "Dazed (one of: move, action, Bonus Action)",
                "duration": "its next turn", "rounds": 1, "when": "end",
                "ends_on": "bearer"}}]}), ""),
        ("Devious Strike: Knock Out (6d6)", _strikes(_CUNNING, {
            "kind": "save", "save": "con", "trade": _sneak(6),
            "effects": [{"to": "targets", "effect": {
                "name": "Knocked out", "duration": "1 minute or until it takes damage",
                "rounds": 10, "broken_by": ["hurt"],
                "modifiers": [{"kind": "condition", "types": ["unconscious"]}],
                "triggers": _repeat("con")}}]}), ""),
        ("Devious Strike: Obscure (3d6)", _strikes(_CUNNING, {
            "kind": "save", "save": "dex", "trade": _sneak(3),
            "effects": [{"to": "targets", "effect": {
                "name": "Obscured", "duration": "until the end of its next turn",
                "rounds": 1, "when": "end", "ends_on": "bearer",
                "modifiers": [{"kind": "condition", "types": ["blinded"]}]}}]}), ""),
    ],
    "monk_warrior-of-the-open-hand_open-hand-technique": [
        ("Open Hand: Addle", _strikes(_OPEN_HAND, {
            "kind": "effect",
            "effects": [{"to": "targets", "effect": {
                "name": "Addled", "duration": "until the start of its next turn",
                "rounds": 1, "when": "start", "ends_on": "bearer",
                "modifiers": [{"kind": "cant", "types": ["opportunity"]}]}}]}), ""),
        ("Open Hand: Push", _strikes(_OPEN_HAND, {
            "kind": "save", "save": "str", "push_ft": 15}), ""),
        ("Open Hand: Topple", _strikes(_OPEN_HAND, {
            "kind": "save", "save": "dex",
            "effects": [{"to": "targets", "effect": {
                "name": "Toppled", "rounds": None, "statuses": ["prone"]}}]}), ""),
    ],
    "paladin_lay-on-hands": [
        ("Lay on Hands: cure poison",
         {"kind": "cure", "types": ["poisoned"], "amount": 5, "cost": "bonus"},
         "lay_on_hands"),
    ],
    "monk_monks-focus": [
        ("Flurry of Blows",
         {"kind": "attacks", "formula": "{n}", "vars": {"n": {"of": "monk",
                                                              "steps": {1: 2, 10: 3}}},
          "with_tag": "unarmed", "adds_tag": "flurry", "cost": "bonus"},
         "focus_points"),
        ("Patient Defense",
         {"kind": "standard", "actions": ["disengage", "dodge"], "cost": "bonus",
          "target": "self", "also_temp": "{n}d{die}",
          "vars": {"n": {"of": "monk", "steps": {10: 2}}, "die": _MARTIAL_DIE}},
         "focus_points"),
        ("Step of the Wind",
         {"kind": "standard", "actions": ["disengage", "dash"], "cost": "bonus",
          "target": "self"},
         "focus_points"),
    ],
    # Cleric's Channel Divinity: Divine Spark (heal, or a Constitution save against the
    # damage) and Turn Undead (Undead only; from level 5 Sear Undead adds Wisdom-many d8
    # Radiant to those that fail).
    "cleric_channel-divinity": [
        ("Divine Spark: heal",
         {"kind": "heal", "formula": "{dice}d8+@wis", "vars": {"dice": _CANTRIP_DICE},
          "cost": "action", "range_ft": 30},
         "channel_divinity"),
        ("Divine Spark: harm",
         {"kind": "save", "save": "con", "dc_ability": "wis", "formula": "{dice}d8+@wis",
          "damage_type": "radiant", "vars": {"dice": _CANTRIP_DICE}, "cost": "action",
          "range_ft": 30},
         "channel_divinity"),
        ("Turn Undead",
         {"kind": "save", "save": "wis", "dc_ability": "wis", "creature_types": ["undead"],
          "formula": "{sear}d8", "damage_type": "radiant", "half_on_save": False,
          "vars": {"sear": {"of": "wis", "min": 1, "gate": {"cleric": 5}}}, "cost": "action",
          "range_ft": 30,
          "effects": [{"to": "targets", "effect": {
              "name": "Turned", "duration": "1 minute or until it takes damage", "rounds": 10,
              "modifiers": [{"kind": "condition", "types": ["frightened", "incapacitated"]}]}}]},
         "channel_divinity"),
    ],
}

# Feature key without prefix -> what it always does (rules5e.effects.EffectDef).
FEATURE_PASSIVES: dict[str, dict] = {
    # Alert (origin feat): Proficiency Bonus added to Initiative.
    # Savage Attacker (origin feat): once per turn, a weapon hit rolls its damage dice twice
    # and uses the higher roll.
    "savage-attacker": {
        "name": "Savage Attacker",
        "rounds": None,
        "modifiers": [{"kind": "damage_twice", "once": "turn",
                       "filter": {"rolls": ["attack"], "attacks": ["weapon"]}}],
    },
    "alert": {
        "name": "Alert",
        "rounds": None,
        "modifiers": [{"kind": "roll_bonus", "value": 1, "scale": "pb",
                       "filter": {"rolls": ["initiative"]}}],
        "vars": {"pb": {"of": "pb"}},
    },
    "barbarian_danger-sense": {
        "name": "Danger Sense",
        "rounds": None,
        "modifiers": [{"kind": "advantage", "filter": {"rolls": ["save"], "abilities": ["dex"]}}],
        "unless": ["incapacitated"],
    },
    # Sneak Attack: once per turn, extra damage on a hit with a Finesse or Ranged weapon if
    # the attack has Advantage, or an ally is next to the target and it has no Disadvantage.
    "rogue_sneak-attack": {
        "name": "Sneak Attack",
        "rounds": None,
        "modifiers": [{"kind": "damage_dice", "dice": "{dice}d6", "once": "turn",
                       "filter": {"rolls": ["attack"], "attacks": ["weapon"],
                                  "any_attacks": ["finesse", "ranged"],
                                  "needs": ["advantage", "ally_near_target"]}}],
        "vars": {"dice": {"of": "rogue", "steps": {1: 1, 3: 2, 5: 3, 7: 4, 9: 5, 11: 6,
                                                    13: 7, 15: 8, 17: 9, 19: 10}}},
    },
    # Martial classes (stage 18a).
    "rogue_reliable-talent": {
        "name": "Reliable Talent",
        "rounds": None,
        "modifiers": [{"kind": "d20_min", "value": 10,
                       "filter": {"rolls": ["check"], "proficient": True}}],
    },
    "rogue_slippery-mind": {
        "name": "Slippery Mind",
        "rounds": None,
        "modifiers": [{"kind": "save_proficiency", "filter": {"abilities": ["wis", "cha"]}}],
    },
    "rogue_elusive": {
        "name": "Elusive",
        "rounds": None,
        "modifiers": [{"kind": "no_advantage", "filter": {"rolls": ["attack"]}}],
        "unless": ["incapacitated"],
    },
    "monk_disciplined-survivor": {
        "name": "Disciplined Survivor",
        "rounds": None,
        "modifiers": [{"kind": "save_proficiency"}],
    },
    # Self-Restoration: at the end of each turn, one of these conditions ends.
    "monk_self-restoration": {
        "name": "Self-Restoration",
        "rounds": None,
        "triggers": [{"on": "turn_end", "cures": ["frightened", "charmed", "poisoned"]}],
    },
    "monk_perfect-focus": {
        "name": "Perfect Focus",
        "rounds": None,
        "triggers": [{"on": "initiative", "regain": "focus_points", "up_to": 4}],
    },
    "barbarian_feral-instinct": {
        "name": "Feral Instinct",
        "rounds": None,
        "modifiers": [{"kind": "advantage", "filter": {"rolls": ["initiative"]}}],
    },
    # Frenzy: Reckless Attack while raging, d6s equal to the Rage damage once per turn.
    "path-of-the-berserker_frenzy": {
        "name": "Frenzy",
        "rounds": None,
        "modifiers": [{"kind": "damage_dice", "dice": "{dice}d6", "once": "turn",
                       "filter": {"rolls": ["attack"], "abilities": ["str"]}}],
        "vars": {"dice": {"of": "barbarian", "steps": {1: 2, 9: 3, 16: 4}}},
        "while_effects": ["rage", "reckless_attack"],
    },
    "path-of-the-berserker_mindless-rage": {
        "name": "Mindless Rage",
        "rounds": None,
        "modifiers": [{"kind": "condition_immunity", "types": ["charmed", "frightened"]}],
        "while_effects": ["rage"],
    },
    "fighter_champion_remarkable-athlete": {
        "name": "Remarkable Athlete",
        "rounds": None,
        "modifiers": [{"kind": "advantage", "filter": {"rolls": ["initiative"]}},
                      {"kind": "advantage",
                       "filter": {"rolls": ["check"], "skills": ["athletics"]}}],
    },
    # Survivor: Advantage on death saves, 5 + Constitution hit points back while Bloodied.
    "fighter_champion_survivor": {
        "name": "Survivor",
        "rounds": None,
        "bloodied": True,
        "modifiers": [{"kind": "advantage", "filter": {"rolls": ["save"], "death": True}}],
        "triggers": [{"on": "turn_start", "heal": "5+{con}", "needs_hp": True}],
        "vars": {"con": {"of": "con", "min": 0}},
    },
    "ranger_relentless-hunter": {
        "name": "Relentless Hunter",
        "rounds": None,
        "modifiers": [{"kind": "keep_concentration",
                       "filter": {"spells": ["srd-2024_hunters-mark"]}}],
    },
    # Hunter's options (CLASS_CHOICES).
    "ranger_colossus-slayer": {
        "name": "Colossus Slayer",
        "rounds": None,
        "modifiers": [{"kind": "damage_dice", "dice": "1d8", "once": "turn",
                       "filter": {"rolls": ["attack"], "attacks": ["weapon"], "hurt": True}}],
    },
    "ranger_escape-the-horde": {
        "name": "Escape the Horde",
        "rounds": None,
        "modifiers": [{"kind": "disadvantage", "against": True,
                       "filter": {"rolls": ["attack"], "attacks": ["opportunity"]}}],
    },
    # Use Magic Device: any Spell Scroll.
    "rogue_thief_use-magic-device": {
        "name": "Use Magic Device",
        "rounds": None,
        "modifiers": [{"kind": "any_scroll"}],
    },
    # Evasion: Dexterity saves for half damage: none on a success, half on a failure.
    "rogue_evasion": {
        "name": "Evasion",
        "rounds": None,
        "modifiers": [{"kind": "evasion", "filter": {"rolls": ["save"], "abilities": ["dex"]}}],
        "unless": ["incapacitated"],
    },
    # Paladin auras: 10-foot Emanation (30 feet from level 18), off while Incapacitated.
    "paladin_aura-of-protection": {
        "name": "Aura of Protection",
        "rounds": None,
        "modifiers": [{"kind": "roll_bonus", "value": 1, "scale": "cha",
                       "filter": {"rolls": ["save"]}}],
        "vars": {"cha": {"of": "cha", "min": 1},
                 "radius": {"of": "paladin", "steps": {6: 10, 18: 30}}},
        "aura": {"radius_ft": 10, "scale": "radius"},
        "unless": ["incapacitated"],
    },
    "paladin_aura-of-courage": {
        "name": "Aura of Courage",
        "rounds": None,
        "modifiers": [{"kind": "condition_immunity", "types": ["frightened"]}],
        "vars": {"radius": {"of": "paladin", "steps": {10: 10, 18: 30}}},
        "aura": {"radius_ft": 10, "scale": "radius"},
        "unless": ["incapacitated"],
    },
    # Radiant Strikes: +1d8 Radiant on hits with a melee weapon or an Unarmed Strike.
    "paladin_radiant-strikes": {
        "name": "Radiant Strikes",
        "rounds": None,
        "modifiers": [{"kind": "damage_dice", "dice": "1d8", "types": ["radiant"],
                       "filter": {"rolls": ["attack"], "attacks": ["melee"],
                                  "any_attacks": ["weapon", "unarmed"]}}],
    },
    "paladin_oath-of-devotion_aura-of-devotion": {
        "name": "Aura of Devotion",
        "rounds": None,
        "modifiers": [{"kind": "condition_immunity", "types": ["charmed"]}],
        "vars": {"radius": {"of": "paladin", "steps": {7: 10, 18: 30}}},
        "aura": {"radius_ft": 10, "scale": "radius"},
        "unless": ["incapacitated"],
    },
    "monk_evasion": {
        "name": "Evasion",
        "rounds": None,
        "modifiers": [{"kind": "evasion", "filter": {"rolls": ["save"], "abilities": ["dex"]}}],
        "unless": ["incapacitated"],
    },
    # Life Domain: spells cast with a slot heal 2 + the slot level more, and heal the cleric
    # as much when they heal someone else; at 17 healing dice give their maximum.
    "cleric_life-domain_disciple-of-life": {
        "name": "Disciple of Life",
        "rounds": None,
        "modifiers": [{"kind": "heal_bonus", "value": 2, "per_slot": 1,
                       "filter": {"rolls": ["heal"], "spell_levels": [1, 2, 3, 4, 5, 6, 7, 8, 9]}}],
    },
    "cleric_life-domain_blessed-healer": {
        "name": "Blessed Healer",
        "rounds": None,
        "modifiers": [{"kind": "heal_self", "value": 2, "per_slot": 1,
                       "filter": {"rolls": ["heal"], "spell_levels": [1, 2, 3, 4, 5, 6, 7, 8, 9]}}],
    },
    "cleric_life-domain_supreme-healing": {
        "name": "Supreme Healing",
        "rounds": None,
        "modifiers": [{"kind": "heal_max", "filter": {"rolls": ["heal"]}}],
    },
    # Dark One's Blessing: reducing an enemy to 0 hit points gives Charisma modifier + Warlock
    # level temporary hit points.
    "warlock_fiend-patron_dark-ones-blessing": {
        "name": "Dark One's Blessing",
        "rounds": None,
        "triggers": [{"on": "kill", "temp": "{cha}+{warlock}"}],
        "vars": {"cha": {"of": "cha"}, "warlock": {"of": "warlock"}},
    },
    # Evoker: cantrips that miss or are saved against deal half damage; Evocation spells add
    # the Intelligence modifier to their damage.
    "wizard_evoker_potent-cantrip": {
        "name": "Potent Cantrip",
        "rounds": None,
        "modifiers": [{"kind": "potent", "filter": {"spell_levels": [0]}}],
    },
    "wizard_evoker_empowered-evocation": {
        "name": "Empowered Evocation",
        "rounds": None,
        "modifiers": [{"kind": "damage_bonus", "value": 1, "scale": "int",
                       "filter": {"schools": ["evocation"]}}],
        "vars": {"int": {"of": "int"}},
    },
    # Invocations.
    "warlock_agonizing-blast": {
        "name": "Agonizing Blast",
        "rounds": None,
        "modifiers": [{"kind": "damage_bonus", "value": 1, "scale": "cha",
                       "filter": {"spells": ["srd-2024_eldritch-blast"]}}],
        "vars": {"cha": {"of": "cha"}},
    },
    "warlock_eldritch-mind": {
        "name": "Eldritch Mind",
        "rounds": None,
        "modifiers": [{"kind": "advantage", "filter": {"rolls": ["save"], "abilities": ["con"],
                                                        "concentration": True}}],
    },
    # Cleric options (CLASS_CHOICES).
    "cleric_thaumaturge": {
        "name": "Thaumaturge",
        "rounds": None,
        "modifiers": [{"kind": "roll_bonus", "value": 1, "scale": "wis",
                       "filter": {"rolls": ["check"], "skills": ["arcana", "religion"]}}],
        "vars": {"wis": {"of": "wis", "min": 1}},
    },
    "cleric_divine-strike": {
        "name": "Divine Strike",
        "rounds": None,
        "modifiers": [{"kind": "damage_dice", "dice": "{dice}d8", "types": ["radiant"],
                       "once": "turn", "filter": {"rolls": ["attack"], "attacks": ["weapon"]}}],
        "vars": {"dice": {"of": "cleric", "steps": {7: 1, 14: 2}}},
    },
    "cleric_potent-spellcasting": {
        "name": "Potent Spellcasting",
        "rounds": None,
        "modifiers": [{"kind": "damage_bonus", "value": 1, "scale": "wis",
                       "filter": {"spell_levels": [0]}}],
        "vars": {"wis": {"of": "wis"}},
    },
}


# Sorcerer, Bard (stage 5c).
_BARDIC_DIE = {"of": "bard", "steps": {1: 6, 5: 8, 10: 10, 15: 12}}
# Innate Sorcery: 1 minute of +1 to the spell save DC and Advantage on spell attack rolls.
_INNATE_SORCERY = {
    "name": "Innate Sorcery", "duration": "1 minute", "rounds": 10,
    "modifiers": [{"kind": "dc_bonus", "value": 1},
                  {"kind": "advantage", "filter": {"rolls": ["attack"], "attacks": ["spell"]}}],
}  # fmt: skip
FEATURE_USES |= {
    "sorcerer_innate-sorcery": (
        {"kind": "effect", "cost": "bonus", "target": "self",
         "effects": [{"to": "self", "effect": _INNATE_SORCERY}]},
        "innate_sorcery",
    ),
    # Sorcery Incarnate: Innate Sorcery again for 2 Sorcery Points.
    "sorcerer_sorcery-incarnate": (
        {"kind": "effect", "cost": "bonus", "target": "self", "amount": 2,
         "effects": [{"to": "self", "effect": _INNATE_SORCERY}]},
        "sorcery_points",
    ),
    # Font of Magic: a spell slot into Sorcery Points equal to its level (no action).
    "sorcerer_font-of-magic": (
        {"kind": "convert", "into": "resource", "resource": "sorcery_points",
         "formula": "{slot}", "cost": "other", "target": "self"},
        "",
    ),
    # Sorcerous Restoration: up to half the Sorcerer level of Sorcery Points back.
    "sorcerer_sorcerous-restoration": (
        {"kind": "recover", "resource": "sorcery_points", "formula": "{n}", "cost": "other",
         "target": "self",
         "vars": {"n": {"of": "sorcerer", "steps": {5: 2, 6: 3, 8: 4, 10: 5, 12: 6, 14: 7,
                                                     16: 8, 18: 9, 20: 10}}}},
        "sorcerous_restoration",
    ),
    # Bard: Font of Inspiration turns a spell slot into a use of Bardic Inspiration.
    "bard_font-of-inspiration": (
        {"kind": "convert", "into": "resource", "resource": "bardic_inspiration",
         "formula": "1", "cost": "other", "target": "self"},
        "",
    ),
    # Cutting Words: a reaction when an enemy within 60 feet hits: the Bardic Inspiration
    # die off the damage.
    "college-of-lore_cutting-words": (
        {"kind": "reduce", "formula": "1d{die}", "vars": {"die": _BARDIC_DIE},
         "cost": "reaction", "on": "hit_near", "range_ft": 60},
        "bardic_inspiration",
    ),
    # Peerless Skill: the Bardic Inspiration die added to a missed attack roll.
    "college-of-lore_peerless-skill": (
        {"kind": "boost", "formula": "1d{die}", "vars": {"die": _BARDIC_DIE}, "on": "miss",
         "cost": "other"},
        "bardic_inspiration",
    ),
}  # fmt: skip

# Metamagic options (option key without prefix -> Sorcery Points, what it does).
METAMAGIC: dict[str, tuple[int, dict]] = {
    "sorcerer_careful-spell": (1, {"needs": ["save"], "protect": True}),
    "sorcerer_distant-spell": (1, {"range_mult": 2}),
    "sorcerer_empowered-spell": (1, {"needs": ["damage"], "reroll_damage": True,
                                     "combines": True}),
    "sorcerer_extended-spell": (1, {"needs": ["duration"], "duration_mult": 2,
                                    "concentration_advantage": True}),
    "sorcerer_heightened-spell": (2, {"needs": ["save"], "save_disadvantage": True}),
    "sorcerer_quickened-spell": (2, {"needs": ["action"], "cast_as": "bonus"}),
    "sorcerer_subtle-spell": (1, {}),
    "sorcerer_transmuted-spell": (1, {"needs": ["damage"], "retype": [
        "acid", "cold", "fire", "lightning", "poison", "thunder"]}),
    "sorcerer_twinned-spell": (1, {"needs": ["more_targets"], "level_bonus": 1}),
}  # fmt: skip
FEATURE_USES |= {
    key: ({"kind": "metamagic", "on": "cast", "cost": "other", "amount": points,
           "metamagic": meta}, "sorcery_points")
    for key, (points, meta) in METAMAGIC.items()
} | {
    # Seeking Spell: a missed spell attack roll rolled again, from the card.
    "sorcerer_seeking-spell": (
        {"kind": "reroll", "on": "miss", "cost": "other", "attack": {"attacks": ["spell"]}},
        "sorcery_points",
    ),
}  # fmt: skip

FEATURE_EXTRAS |= {
    # Font of Magic: Sorcery Points into a spell slot (level 5 at most), a Bonus Action.
    "sorcerer_font-of-magic": [
        ("Create spell slot",
         {"kind": "convert", "into": "slot", "costs": {"1": 2, "2": 3, "3": 5, "4": 6, "5": 7},
          "cost": "bonus", "target": "self"},
         "sorcery_points"),
    ],
}  # fmt: skip

# Draconic Sorcery: Elemental Affinity, one option per damage type.
ELEMENTAL_AFFINITY = ("acid", "cold", "fire", "lightning", "poison")
FEATURE_PASSIVES |= {
    f"sorcerer_elemental-affinity-{t}": {
        "name": f"Elemental Affinity ({t.title()})",
        "rounds": None,
        "modifiers": [{"kind": "resist", "types": [t]},
                      {"kind": "damage_bonus", "value": 1, "scale": "cha",
                       "filter": {"damage_types": [t],
                                  "spell_levels": [0, 1, 2, 3, 4, 5, 6, 7, 8, 9]}}],
        "vars": {"cha": {"of": "cha"}},
    }
    for t in ELEMENTAL_AFFINITY
}  # fmt: skip
FEATURE_PASSIVES |= {
    # Superior Inspiration: rolling Initiative brings Bardic Inspiration back up to two uses.
    "bard_superior-inspiration": {
        "name": "Superior Inspiration",
        "rounds": None,
        "triggers": [{"on": "initiative", "regain": "bardic_inspiration", "up_to": 2}],
    },
}

# Druid (stage 5d).
RESOURCES |= {
    "wild_resurgence": ResourceRule(
        "Wild Resurgence (spell slot)",
        lambda c: c.lv("druid") >= 5,
        lambda c: 1,
        feature="druid_wild-resurgence",
    ),
    "nature_magician": ResourceRule(
        "Nature Magician",
        lambda c: c.lv("druid") >= 20,
        lambda c: 1,
        feature="druid_archdruid",
    ),
    "natural_recovery": ResourceRule(
        "Natural Recovery",
        lambda c: "circle-of-the-land" in c.subclasses and c.lv("druid") >= 6,
        lambda c: 1,
        feature="druid_circle-of-the-land_natural-recovery",
    ),
}
_HALF_DRUID = {"of": "druid", "steps": {lv: (lv + 1) // 2 for lv in range(1, 21)}}
# Wild Shape: a Beast form (Challenge Rating by Druid level, Fly Speed from 8), temporary
# hit points equal to the Druid level, no spellcasting before Beast Spells (18); ends with
# the Incapacitated condition.
WILD_SHAPE = {
    "name": "Wild Shape", "duration": "{hours} hours", "rounds": None, "form": True,
    "ends_if": ["incapacitated"],
    "modifiers": [{"kind": "cant", "types": ["cast"], "scale": "nocast"}],
    "vars": {"hours": {"of": "druid", "steps": {lv: lv // 2 for lv in range(2, 21)}},
             "nocast": {"of": "druid", "steps": {2: 1, 18: 0}}},
}  # fmt: skip
FEATURE_USES |= {
    "druid_wild-shape": (
        {"kind": "shape", "formula": "@druid", "cost": "bonus", "target": "self",
         "forms": {"of": "druid", "types": ["beast"], "max_cr": {2: "1/4", 4: "1/2", 8: "1"},
                   "fly_at": 8},
         "effects": [{"to": "self", "effect": WILD_SHAPE}]},
        "wild_shape",
    ),
    # Wild Companion: Find Familiar for a use of Wild Shape (or a spell slot, from the spell).
    "druid_wild-companion": (
        {"kind": "spell", "spell": "srd-2024_find-familiar", "cost": "action", "target": "self"},
        "wild_shape",
    ),
    # Wild Resurgence: a spell slot into a use of Wild Shape, once per turn, only with none
    # left.
    "druid_wild-resurgence": (
        {"kind": "convert", "into": "resource", "resource": "wild_shape", "formula": "1",
         "once": "turn", "if_empty": True, "cost": "other", "target": "self"},
        "",
    ),
    # Land's Aid: a use of Wild Shape, Constitution save against 2d6 Necrotic (half on a
    # success) in a 10-foot-radius Sphere.
    "druid_circle-of-the-land_lands-aid": (
        {"kind": "save", "save": "con", "dc_ability": "wis", "formula": "{dice}d6",
         "damage_type": "necrotic", "cost": "action",
         "vars": {"dice": {"of": "druid", "steps": {3: 2, 10: 3, 14: 4}}}},
        "wild_shape",
    ),
    # Natural Recovery: spell slots back whose levels add up to half the Druid level (round
    # up), none of level 6 or higher; once per Long Rest.
    "druid_circle-of-the-land_natural-recovery": (
        {"kind": "recover", "slots": "spell", "formula": "{n}", "max_level": 5, "cost": "other",
         "target": "self", "vars": {"n": _HALF_DRUID}},
        "natural_recovery",
    ),
}  # fmt: skip
FEATURE_EXTRAS |= {
    "druid_wild-shape": [
        ("Leave Wild Shape",
         {"kind": "unshape", "cost": "bonus", "target": "self", "consume": False},
         ""),
    ],
    # Wild Resurgence: a use of Wild Shape into a level 1 spell slot, once per Long Rest.
    "druid_wild-resurgence": [
        ("Wild Resurgence: spell slot",
         {"kind": "convert", "into": "slot", "costs": {"1": 1}, "limit": "wild_resurgence",
          "cost": "other", "target": "self"},
         "wild_shape"),
    ],
    # Nature Magician: uses of Wild Shape into one spell slot, 2 levels each, once per Long
    # Rest.
    "druid_archdruid": [
        ("Nature Magician",
         {"kind": "convert", "into": "slot", "costs": {"2": 1, "4": 2, "6": 3, "8": 4},
          "limit": "nature_magician", "cost": "other", "target": "self"},
         "wild_shape"),
    ],
}  # fmt: skip
FEATURE_PASSIVES |= {
    # Evergreen Wild Shape: rolling Initiative with no uses left brings one back.
    "druid_archdruid": {
        "name": "Evergreen Wild Shape",
        "rounds": None,
        "triggers": [{"on": "initiative", "regain": "wild_shape", "up_to": 1}],
    },
    # Primal Order: Magician adds Wisdom to Arcana and Nature checks.
    "druid_magician": {
        "name": "Magician",
        "rounds": None,
        "modifiers": [{"kind": "roll_bonus", "value": 1, "scale": "wis",
                       "filter": {"rolls": ["check"], "skills": ["arcana", "nature"]}}],
        "vars": {"wis": {"of": "wis", "min": 1}},
    },
    "druid_potent-spellcasting": {
        "name": "Potent Spellcasting",
        "rounds": None,
        "modifiers": [{"kind": "damage_bonus", "value": 1, "scale": "wis",
                       "filter": {"spell_levels": [0]}}],
        "vars": {"wis": {"of": "wis"}},
    },
}  # fmt: skip
# Elemental Fury: Primal Strike, one option per damage type (weapon and Beast form hits).
PRIMAL_STRIKE = ("cold", "fire", "lightning", "thunder")
FEATURE_PASSIVES |= {
    f"druid_primal-strike-{t}": {
        "name": f"Primal Strike ({t.title()})",
        "rounds": None,
        "modifiers": [{"kind": "damage_dice", "dice": "{dice}d8", "types": [t], "once": "turn",
                       "filter": {"rolls": ["attack"], "attacks": ["weapon"]}}],
        "vars": {"dice": {"of": "druid", "steps": {7: 1, 15: 2}}},
    }
    for t in PRIMAL_STRIKE
}  # fmt: skip
# Circle of the Land: the land picked; from Druid 10 (Nature's Ward) immunity to Poisoned
# and Resistance to the land's damage type.
LANDS = {
    "arid": ("fire", {3: ["Blur", "Burning Hands", "Fire Bolt"], 5: ["Fireball"],
                      7: ["Blight"], 9: ["Wall of Stone"]}),
    "polar": ("cold", {3: ["Fog Cloud", "Hold Person", "Ray of Frost"], 5: ["Sleet Storm"],
                       7: ["Ice Storm"], 9: ["Cone of Cold"]}),
    "temperate": ("lightning", {3: ["Misty Step", "Shocking Grasp", "Sleep"],
                                5: ["Lightning Bolt"], 7: ["Freedom of Movement"],
                                9: ["Tree Stride"]}),
    "tropical": ("poison", {3: ["Acid Splash", "Ray of Sickness", "Web"],
                            5: ["Stinking Cloud"], 7: ["Polymorph"], 9: ["Insect Plague"]}),
}  # fmt: skip
FEATURE_PASSIVES |= {
    f"druid_land-{land}": {
        "name": f"Nature's Ward ({land.title()})",
        "rounds": None,
        "modifiers": [{"kind": "condition_immunity", "types": ["poisoned"], "scale": "ward"},
                      {"kind": "resist", "types": [t], "scale": "ward"}],
        "vars": {"ward": {"of": "druid", "steps": {10: 1}}},
    }
    for land, (t, _) in LANDS.items()
}  # fmt: skip


# --- Class choices beyond the SRD table (options that give features) ---------------------------
@dataclass(frozen=True)
class OptionRule:
    """One option of a class choice: the feature it gives (key with prefix)."""

    key: str
    name: str
    hint: str = ""
    text: str = ""


@dataclass(frozen=True)
class ChoiceRule:
    """A choice a class asks for at `level` (choice id "<class>:<id>"): fixed `options`, or
    the entries of one of the class's option lists (`from_list`, those its level allows),
    `count` of them or as many as a column of the class table says; or Expertise in one of
    `skills` (id "<class>:expertise:<level>")."""

    id: str
    label: str
    level: int
    options: tuple[OptionRule, ...] = ()
    from_list: str = ""
    count: int = 1
    count_column: str = ""
    # Count by class level (Metamagic: 2, 4 at 10, 6 at 17).
    counts: dict[int, int] = field(default_factory=dict)
    skills: tuple[str, ...] = ()
    # `skills` give proficiency (id "<class>:<id>", which ends with ":skills"), not
    # Expertise.
    proficiency: bool = False
    # Only with this subclass (key without prefix).
    subclass: str = ""
    # Picked first by the quick build.
    recommended: tuple[str, ...] = ()
    # Kinds of weapons instead of options (Weapon Mastery): "any" Simple or Martial,
    # "melee" Simple or Martial Melee, "finesse_light" with the Finesse or Light property.
    weapons: str = ""


CLASS_CHOICES: dict[str, list[ChoiceRule]] = {
    "ranger": [
        ChoiceRule("prey", "Hunter's Prey", 3, (
            OptionRule("srd-2024_ranger_colossus-slayer", "Colossus Slayer",
                       "Once per turn, +1d8 against a creature missing hit points",
                       "Your tenacity can wear down even the most resilient foes. When you hit "
                       "a creature with a weapon, the weapon deals an extra 1d8 damage to the "
                       "target if it's missing any of its Hit Points. You can deal this extra "
                       "damage only once per turn."),
            OptionRule("srd-2024_ranger_horde-breaker", "Horde Breaker",
                       "Once per turn, one more attack against a creature next to the target",
                       "Once on each of your turns when you make an attack with a weapon, you "
                       "can make another attack with the same weapon against a different "
                       "creature that is within 5 feet of the original target, that is within "
                       "the weapon's range, and that you haven't attacked this turn."),
        ), subclass="hunter", recommended=("srd-2024_ranger_colossus-slayer",)),
        ChoiceRule("tactics", "Defensive Tactics", 7, (
            OptionRule("srd-2024_ranger_escape-the-horde", "Escape the Horde",
                       "Opportunity Attacks have Disadvantage against you",
                       "Opportunity Attacks have Disadvantage against you."),
            OptionRule("srd-2024_ranger_multiattack-defense", "Multiattack Defense",
                       "Who hits you has Disadvantage on its other attacks against you this turn",
                       "When a creature hits you with an attack roll, that creature has "
                       "Disadvantage on all other attack rolls against you this turn."),
        ), subclass="hunter", recommended=("srd-2024_ranger_multiattack-defense",)),
    ],
    "cleric": [
        ChoiceRule("order", "Divine Order", 1, (
            OptionRule("srd-2024_cleric_protector", "Protector",
                       "Martial weapons, Heavy armor training",
                       "Trained for battle, you gain proficiency with Martial weapons and "
                       "training with Heavy armor."),
            OptionRule("srd-2024_cleric_thaumaturge", "Thaumaturge",
                       "One more cantrip, + Wisdom to Arcana and Religion checks",
                       "You know one extra cantrip from the Cleric spell list. In addition, "
                       "your mystical connection to the divine gives you a bonus to your "
                       "Intelligence (Arcana or Religion) checks. The bonus equals your "
                       "Wisdom modifier (minimum of +1)."),
        ), recommended=("srd-2024_cleric_protector",)),
        ChoiceRule("strikes", "Blessed Strikes", 7, (
            OptionRule("srd-2024_cleric_divine-strike", "Divine Strike",
                       "Once per turn, +1d8 on a weapon hit",
                       "Once on each of your turns when you hit a creature with an attack roll "
                       "using a weapon, you can cause the target to take an extra 1d8 Necrotic "
                       "or Radiant damage (your choice). At Cleric level 14 the extra damage "
                       "increases to 2d8."),
            OptionRule("srd-2024_cleric_potent-spellcasting", "Potent Spellcasting",
                       "+ Wisdom to cantrip damage",
                       "Add your Wisdom modifier to the damage you deal with any Cleric "
                       "cantrip."),
        ), recommended=("srd-2024_cleric_potent-spellcasting",)),
    ],
    "warlock": [
        ChoiceRule("invocations", "Eldritch Invocations", 1,
                   from_list="eldritch-invocation-options", count_column="Eldritch Invocations",
                   recommended=("srd-2024_warlock_agonizing-blast",
                                "srd-2024_warlock_eldritch-mind",
                                "srd-2024_warlock_armor-of-shadows",
                                "srd-2024_warlock_fiendish-vigor",
                                "srd-2024_warlock_repelling-blast")),
    ],
    "sorcerer": [
        ChoiceRule("metamagic", "Metamagic", 2, from_list="metamagic-options",
                   counts={2: 2, 10: 4, 17: 6},
                   recommended=("srd-2024_sorcerer_quickened-spell",
                                "srd-2024_sorcerer_twinned-spell",
                                "srd-2024_sorcerer_heightened-spell",
                                "srd-2024_sorcerer_careful-spell",
                                "srd-2024_sorcerer_empowered-spell",
                                "srd-2024_sorcerer_extended-spell")),
        ChoiceRule("affinity", "Elemental Affinity", 6, tuple(
            OptionRule(f"srd-2024_sorcerer_elemental-affinity-{t}",
                       f"Elemental Affinity ({t.title()})",
                       f"Resistance to {t.title()}, + Charisma to {t.title()} spell damage",
                       f"You have Resistance to {t.title()} damage, and when you cast a spell "
                       f"that deals {t.title()} damage, you can add your Charisma modifier to "
                       "one damage roll of that spell.")
            for t in ELEMENTAL_AFFINITY
        ), subclass="draconic-sorcery", recommended=("srd-2024_sorcerer_elemental-affinity-fire",)),
    ],
    "bard": [
        ChoiceRule("lore:skills", "Bonus Proficiencies (College of Lore)", 3,
                   skills=tuple(SKILLS), count=3, proficiency=True, subclass="college-of-lore"),
    ],
    "druid": [
        ChoiceRule("order", "Primal Order", 1, (
            OptionRule("srd-2024_druid_magician", "Magician",
                       "One more cantrip, + Wisdom to Arcana and Nature checks",
                       "You know one extra cantrip from the Druid spell list. In addition, "
                       "your mystical connection to nature gives you a bonus to your "
                       "Intelligence (Arcana or Nature) checks. The bonus equals your Wisdom "
                       "modifier (minimum bonus of +1)."),
            OptionRule("srd-2024_druid_warden", "Warden",
                       "Martial weapons, Medium armor training",
                       "Trained for battle, you gain proficiency with Martial weapons and "
                       "training with Medium armor."),
        ), recommended=("srd-2024_druid_magician",)),
        ChoiceRule("fury", "Elemental Fury", 7, (
            OptionRule("srd-2024_druid_potent-spellcasting", "Potent Spellcasting",
                       "+ Wisdom to cantrip damage",
                       "Add your Wisdom modifier to the damage you deal with any Druid "
                       "cantrip."),
            *(OptionRule(f"srd-2024_druid_primal-strike-{t}", f"Primal Strike ({t.title()})",
                         f"Once per turn, +1d8 {t.title()} on a weapon or Beast form hit",
                         "Once on each of your turns when you hit a creature with an attack "
                         "roll using a weapon or a Beast form's attack in Wild Shape, you can "
                         f"cause the target to take an extra 1d8 {t.title()} damage. At Druid "
                         "level 15 the extra damage increases to 2d8.")
              for t in PRIMAL_STRIKE),
        ), recommended=("srd-2024_druid_potent-spellcasting",)),
        ChoiceRule("land", "Circle of the Land: land", 3, tuple(
            OptionRule(f"srd-2024_druid_land-{land}", f"{land.title()} Land",
                       ", ".join(n for names in spells.values() for n in names),
                       f"Your Circle Spells come from the {land.title()} Land table. From Druid "
                       "level 10 (Nature's Ward) you are immune to the Poisoned condition and "
                       f"have Resistance to {t.title()} damage. You can choose another land "
                       "whenever you finish a Long Rest.")
            for land, (t, spells) in LANDS.items()
        ), subclass="circle-of-the-land", recommended=("srd-2024_druid_land-temperate",)),
    ],
    "wizard": [
        ChoiceRule("scholar", "Scholar (Expertise)", 2,
                   skills=("arcana", "history", "investigation", "medicine", "nature",
                           "religion")),
    ],
}  # fmt: skip

# --- Weapon Mastery -----------------------------------------------------------------------------
# The kinds of weapons a class masters (choice "<class>:mastery", picks = base weapon keys):
# how many (a column of the class table, else `count`), which kinds, the quick build's picks.
for _cls, _count_column, _count, _weapons, _rec in (
    ("barbarian", "Weapon Mastery", 2, "melee", ("greataxe", "handaxe", "javelin", "maul")),
    ("fighter", "Weapon Mastery", 3, "any",
     ("greatsword", "longbow", "flail", "longsword", "javelin", "handaxe")),
    ("paladin", "", 2, "any", ("longsword", "javelin")),
    ("ranger", "", 2, "any", ("longbow", "shortsword")),
    ("rogue", "", 2, "finesse_light", ("shortsword", "dagger")),
):  # fmt: skip
    CLASS_CHOICES.setdefault(_cls, []).append(
        ChoiceRule("mastery", "Weapon Mastery", 1, count=_count, count_column=_count_column,
                   weapons=_weapons, recommended=tuple(f"srd-2024_{w}" for w in _rec))
    )  # fmt: skip

# The mastery properties (SRD 5.2) as features (key "srd-2024_mastery-<property>"): a
# character with a mastered weapon of that property gets the feature, which works only on
# attacks tagged with it. The GM edits them like any feature.
MASTERY_TEXTS = {
    "cleave": "If you hit a creature with a melee attack roll using this weapon, you can make "
    "a melee attack roll with the weapon against a second creature within 5 feet of the first "
    "that is also within your reach. On a hit, the second creature takes the weapon's damage, "
    "but don't add your ability modifier to that damage unless that modifier is negative. You "
    "can make this extra attack only once per turn.",
    "graze": "If your attack roll with this weapon misses a creature, you can deal damage to "
    "that creature equal to the ability modifier you used to make the attack roll. This damage "
    "is the same type dealt by the weapon, and the damage can be increased only by increasing "
    "the ability modifier.",
    "nick": "When you make the extra attack of the Light property, you can make it as part of "
    "the Attack action instead of as a Bonus Action. You can make this extra attack only once "
    "per turn.",
    "push": "If you hit a creature with this weapon, you can push the creature up to 10 feet "
    "straight away from yourself if it is Large or smaller.",
    "sap": "If you hit a creature with this weapon, that creature has Disadvantage on its next "
    "attack roll before the start of your next turn.",
    "slow": "If you hit a creature with this weapon and deal damage to it, you can reduce its "
    "Speed by 10 feet until the start of your next turn. If the creature is hit more than once "
    "by weapons that have this property, the Speed reduction doesn't exceed 10 feet.",
    "topple": "If you hit a creature with this weapon, you can force the creature to make a "
    "Constitution saving throw (DC 8 plus the ability modifier used to make the attack roll "
    "and your Proficiency Bonus). On a failed save, the creature has the Prone condition.",
    "vex": "If you hit a creature with this weapon and deal damage to the creature, you have "
    "Advantage on your next attack roll against that creature before the end of your next "
    "turn.",
}
MASTERY_PREFIX = "mastery-"


def _mastery(prop: str, use: dict) -> tuple[dict, str]:
    return ({"cost": "other", "attack": {"attacks": [prop]}, **use}, "")


FEATURE_USES |= {
    MASTERY_PREFIX + "sap": _mastery("sap", {
        "kind": "effect", "on": "hit", "auto": True,
        "effects": [{"to": "targets", "effect": {
            "name": "Sapped", "duration": "until the start of your next turn",
            "rounds": 1, "when": "start",
            "modifiers": [{"kind": "disadvantage", "spent": True,
                           "filter": {"rolls": ["attack"]}}]}}]}),
    MASTERY_PREFIX + "vex": _mastery("vex", {
        "kind": "effect", "on": "hit", "auto": True,
        "effects": [{"to": "targets", "effect": {
            "name": "Vexed", "duration": "until the end of your next turn",
            "rounds": 1, "when": "end",
            "modifiers": [{"kind": "advantage", "against": True, "spent": True,
                           "filter": {"rolls": ["attack"], "other": "source"}}]}}]}),
    MASTERY_PREFIX + "slow": _mastery("slow", {
        "kind": "effect", "on": "hit", "auto": True,
        "effects": [{"to": "targets", "effect": {
            "name": "Slowed (mastery)", "duration": "until the start of your next turn",
            "rounds": 1, "when": "start",
            "modifiers": [{"kind": "speed_bonus", "value": -10}]}}]}),
    MASTERY_PREFIX + "graze": _mastery("graze", {
        "kind": "damage", "on": "miss", "auto": True, "formula": "@attack"}),
    MASTERY_PREFIX + "topple": _mastery("topple", {
        "kind": "save", "on": "hit", "save": "con", "dc_ability": "attack", "half_on_save": False,
        "effects": [{"to": "targets", "effect": {
            "name": "Toppled", "rounds": None, "statuses": ["prone"]}}]}),
    MASTERY_PREFIX + "push": _mastery("push", {
        "kind": "push", "on": "hit", "formula": "10", "max_size": "large"}),
    MASTERY_PREFIX + "cleave": _mastery("cleave", {
        "kind": "follow_up", "on": "hit", "once": "turn", "range_ft": 5,
        "attack": {"attacks": ["cleave", "melee"]}}),
    # Nick has no use: it changes the cost of the Light extra attack (inventory.py).
}  # fmt: skip

# Option feature that changes the class's weapon training.
WEAPON_TRAINING_OPTIONS = {
    "srd-2024_cleric_protector": "martial",
    "srd-2024_druid_warden": "martial",
}
# Option feature that gives one more cantrip of the class.
EXTRA_CANTRIP_OPTIONS = {"srd-2024_cleric_thaumaturge", "srd-2024_druid_magician"}

# Spells always prepared, by class, subclass or picked option key (without prefix):
# {class level: names}.
ALWAYS_SPELLS: dict[str, tuple[str, dict[int, list[str]]]] = {
    "paladin": ("paladin", {2: ["Divine Smite"]}),
    "ranger": ("ranger", {1: ["Hunter's Mark"]}),
    "bard": ("bard", {20: ["Power Word Heal", "Power Word Kill"]}),
    "oath-of-devotion": ("paladin", {
        3: ["Protection from Evil and Good", "Shield of Faith"],
        5: ["Aid", "Zone of Truth"],
        9: ["Beacon of Hope", "Dispel Magic"],
        13: ["Freedom of Movement", "Guardian of Faith"],
        17: ["Commune", "Flame Strike"],
    }),
    "life-domain": ("cleric", {
        3: ["Aid", "Bless", "Cure Wounds", "Lesser Restoration"],
        5: ["Mass Healing Word", "Revivify"],
        7: ["Aura of Life", "Death Ward"],
        9: ["Greater Restoration", "Mass Cure Wounds"],
    }),
    # Wild Companion: Find Familiar, cast with a slot or a use of Wild Shape.
    "druid": ("druid", {2: ["Find Familiar"]}),
    **{f"druid_land-{land}": ("druid", spells) for land, (_, spells) in LANDS.items()},
    "fiend-patron": ("warlock", {
        3: ["Burning Hands", "Command", "Scorching Ray", "Suggestion"],
        5: ["Fireball", "Stinking Cloud"],
        7: ["Fire Shield", "Wall of Fire"],
        9: ["Geas", "Insect Plague"],
    }),
}  # fmt: skip

# --- Species lineages (the Open5e data has them only inside trait text) -----------------------
# Lineage key -> (species, name, cantrips at 1, {level: spell}, notes).
LINEAGES: dict[str, tuple[str, str, list[str], dict[int, str], str]] = {
    "drow": (
        "elf",
        "Drow",
        ["Dancing Lights"],
        {3: "Faerie Fire", 5: "Darkness"},
        "Darkvision 120 ft.",
    ),
    "high-elf": ("elf", "High Elf", ["Prestidigitation"], {3: "Detect Magic", 5: "Misty Step"}, ""),
    "wood-elf": (
        "elf",
        "Wood Elf",
        ["Druidcraft"],
        {3: "Longstrider", 5: "Pass without Trace"},
        "Speed 35 ft.",
    ),
    "forest-gnome": ("gnome", "Forest Gnome", ["Minor Illusion"], {1: "Speak with Animals"}, ""),
    "rock-gnome": ("gnome", "Rock Gnome", ["Mending", "Prestidigitation"], {}, ""),
    "abyssal": (
        "tiefling",
        "Abyssal",
        ["Poison Spray"],
        {3: "Ray of Sickness", 5: "Hold Person"},
        "Resistance to Poison.",
    ),
    "chthonic": (
        "tiefling",
        "Chthonic",
        ["Chill Touch"],
        {3: "False Life", 5: "Ray of Enfeeblement"},
        "Resistance to Necrotic.",
    ),
    "infernal": (
        "tiefling",
        "Infernal",
        ["Fire Bolt"],
        {3: "Hellish Rebuke", 5: "Darkness"},
        "Resistance to Fire.",
    ),
    "cloud-giant": (
        "goliath",
        "Cloud Giant (Cloud's Jaunt)",
        [],
        {},
        "Bonus Action: teleport up to 30 ft. to an unoccupied space you can see. "
        "Proficiency Bonus times per Long Rest.",
    ),
    "fire-giant": (
        "goliath",
        "Fire Giant (Fire's Burn)",
        [],
        {},
        "When you hit with an attack roll and deal damage, also deal 1d10 Fire damage. "
        "Proficiency Bonus times per Long Rest.",
    ),
    "frost-giant": (
        "goliath",
        "Frost Giant (Frost's Chill)",
        [],
        {},
        "When you hit with an attack roll and deal damage, also deal 1d6 Cold damage and "
        "reduce the target's Speed by 10 ft. until the start of your next turn. "
        "Proficiency Bonus times per Long Rest.",
    ),
    "hill-giant": (
        "goliath",
        "Hill Giant (Hill's Tumble)",
        [],
        {},
        "When you hit a Large or smaller creature with an attack roll and deal damage, "
        "you can give it the Prone condition. Proficiency Bonus times per Long Rest.",
    ),
    "stone-giant": (
        "goliath",
        "Stone Giant (Stone's Endurance)",
        [],
        {},
        "Reaction when you take damage: roll 1d12, add your Constitution modifier and "
        "reduce the damage by that total. Proficiency Bonus times per Long Rest.",
    ),
    "storm-giant": (
        "goliath",
        "Storm Giant (Storm's Thunder)",
        [],
        {},
        "Reaction when a creature within 60 ft. damages you: deal 1d8 Thunder damage to "
        "it. Proficiency Bonus times per Long Rest.",
    ),
}
DRACONIC_ANCESTRY = {
    "black": "acid",
    "blue": "lightning",
    "brass": "fire",
    "bronze": "lightning",
    "copper": "acid",
    "gold": "fire",
    "green": "poison",
    "red": "fire",
    "silver": "cold",
    "white": "cold",
}
for _dragon, _type in DRACONIC_ANCESTRY.items():
    LINEAGES[f"{_dragon}-dragon"] = (
        "dragonborn",
        f"{_dragon.title()} Dragon",
        [],
        {},
        f"Breath Weapon ({_type.title()}, 15 ft. Cone or 30 ft. Line, Dexterity save) and "
        f"Resistance to {_type.title()}.",
    )
LINEAGE_RESISTANCE = {"abyssal": "poison", "chthonic": "necrotic", "infernal": "fire"}
LINEAGE_RESISTANCE |= {f"{d}-dragon": t for d, t in DRACONIC_ANCESTRY.items()}
LINEAGE_SPEED = {"wood-elf": 35}

# --- Suggestions for Quick build and "Recommended" ------------------------------------------
# Class -> (ability priority, background, skills, starter cantrips, starter level-1 spells).
RECOMMENDED: dict[str, tuple[list[str], str, list[str], list[str], list[str]]] = {
    "barbarian": (
        ["str", "con", "dex", "wis", "cha", "int"],
        "soldier",
        ["athletics", "perception"],
        [],
        [],
    ),
    "bard": (
        ["cha", "dex", "con", "wis", "int", "str"],
        "acolyte",
        ["performance", "persuasion", "deception"],
        ["Vicious Mockery", "Minor Illusion"],
        ["Healing Word", "Charm Person", "Dissonant Whispers", "Faerie Fire"],
    ),
    "cleric": (
        ["wis", "con", "str", "dex", "cha", "int"],
        "acolyte",
        ["medicine", "persuasion"],
        ["Sacred Flame", "Guidance", "Thaumaturgy"],
        ["Bless", "Cure Wounds", "Guiding Bolt", "Healing Word"],
    ),
    "druid": (
        ["wis", "con", "dex", "int", "cha", "str"],
        "sage",
        ["nature", "perception"],
        ["Produce Flame", "Guidance"],
        ["Cure Wounds", "Entangle", "Faerie Fire", "Healing Word"],
    ),
    "fighter": (
        ["str", "con", "dex", "wis", "cha", "int"],
        "soldier",
        ["athletics", "perception"],
        [],
        [],
    ),
    "monk": (
        ["dex", "wis", "con", "str", "int", "cha"],
        "criminal",
        ["acrobatics", "insight"],
        [],
        [],
    ),
    "paladin": (
        ["str", "cha", "con", "wis", "dex", "int"],
        "soldier",
        ["athletics", "persuasion"],
        [],
        ["Bless", "Cure Wounds"],
    ),
    "ranger": (
        ["dex", "wis", "con", "str", "int", "cha"],
        "soldier",
        ["perception", "stealth", "survival"],
        [],
        ["Cure Wounds", "Ensnaring Strike"],
    ),
    "rogue": (
        ["dex", "con", "int", "wis", "cha", "str"],
        "criminal",
        ["acrobatics", "deception", "investigation", "perception"],
        [],
        [],
    ),
    "sorcerer": (
        ["cha", "con", "dex", "wis", "int", "str"],
        "sage",
        ["arcana", "persuasion"],
        ["Fire Bolt", "Mage Hand", "Light", "Prestidigitation"],
        ["Magic Missile", "Shield"],
    ),
    "warlock": (
        ["cha", "con", "dex", "wis", "int", "str"],
        "sage",
        ["arcana", "deception"],
        ["Eldritch Blast", "Minor Illusion"],
        ["Hex", "Armor of Agathys"],
    ),
    "wizard": (
        ["int", "con", "dex", "wis", "cha", "str"],
        "sage",
        ["arcana", "investigation"],
        ["Fire Bolt", "Mage Hand", "Light"],
        ["Magic Missile", "Shield", "Sleep", "Detect Magic", "Mage Armor", "Burning Hands"],
    ),
}
FIGHTING_STYLE_DEFAULT = "archery"

# --- Advancement ------------------------------------------------------------------------------
XP_TABLE = [
    0, 300, 900, 2700, 6500, 14000, 23000, 34000, 48000, 64000,
    85000, 100000, 120000, 140000, 165000, 195000, 225000, 265000, 305000, 355000,
]  # fmt: skip
ASI_LEVELS = {"fighter": [4, 6, 8, 12, 14, 16], "rogue": [4, 8, 10, 12, 16]}
DEFAULT_ASI = [4, 8, 12, 16]


def asi_levels(cls: str) -> list[int]:
    return ASI_LEVELS.get(cls, DEFAULT_ASI)


def level_for_xp(xp: int) -> int:
    return max(i + 1 for i, t in enumerate(XP_TABLE) if xp >= t)
