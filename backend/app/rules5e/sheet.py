"""5e character sheet: stored base values (validated here) and derived values.

Only base values are stored. Modifiers, proficiency, save and skill bonuses, spell DC and
attack bonuses are always computed by `derive`, so they can never go out of sync.
"""

import re
from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field, model_validator

from app.rules5e.data import (
    ABILITIES,
    CR_XP,
    SKILLS,
    modifier,
    proficiency_for_cr,
    proficiency_for_level,
)
from app.rules5e.effects import (
    Effect,
    EffectDef,
    LevelTable,
    fill,
    instantiate,
    preset,
    values_of,
)
from app.rules5e.modifiers import AttackTag, Filter
from app.rules5e.zones import ZoneDef

Ability = Literal["str", "dex", "con", "int", "wis", "cha"]
Score = Annotated[int, Field(ge=1, le=30)]
Text = Annotated[str, Field(max_length=120)]
Formula = Annotated[str, Field(max_length=80)]
Small = Annotated[int, Field(ge=-99, le=99)]


class Abilities(BaseModel):
    str: Score = 10
    dex: Score = 10
    con: Score = 10
    int: Score = 10
    wis: Score = 10
    cha: Score = 10


class HitPoints(BaseModel):
    current: Annotated[int, Field(ge=0, le=9999)] = 10
    max: Annotated[int, Field(ge=0, le=9999)] = 10
    temp: Annotated[int, Field(ge=0, le=9999)] = 0
    # How much effects raise (or lower) the maximum (Aid, Harm), already counted in `max`;
    # a built character's rebuild adds it again.
    bonus: Annotated[int, Field(ge=-9999, le=9999)] = 0


class HitDice(BaseModel):
    die: Literal[6, 8, 10, 12] = 8
    spent: Annotated[int, Field(ge=0, le=20)] = 0


class DeathSaves(BaseModel):
    successes: Annotated[int, Field(ge=0, le=3)] = 0
    failures: Annotated[int, Field(ge=0, le=3)] = 0


Feet = Annotated[int, Field(ge=0, le=5000)]
SHEET_VERSION = 2
# Compendium or homebrew key ("srd-2024_longsword"); "" = none.
Key = Annotated[str, Field(max_length=80)]
Cost = Literal["action", "bonus", "reaction", "other"]


class DamagePart(BaseModel):
    """An extra damage part of an attack ("plus 4 (1d8) Acid damage")."""

    formula: Formula
    type: Text = ""
    # Only against creatures of these types (Divine Smite: Fiends and Undead).
    vs: Annotated[list[Text], Field(max_length=6)] = []
    # A spell's part: dice added per slot level above the spell's (Flame Strike's Radiant).
    upcast: Formula = ""
    # Only when the d20 of the attack roll shows a 20 (a Sword of Sharpness's 14 Slashing).
    on20: bool = False
    # Only when the attack roll had Advantage (a goblin warrior's "plus 2 (1d4) Slashing
    # damage if the attack roll had Advantage").
    advantage: bool = False

    def formula_at(self, spell_level: int, slot: int) -> str:
        """The formula of a spell's part cast with this slot."""
        extra = slot - spell_level if spell_level > 0 else 0
        more = self.upcast.strip()
        return self.formula.strip() + (f"+{more}" * extra if more and extra > 0 else "")


class Area(BaseModel):
    shape: Literal["sphere", "cylinder", "emanation", "cone", "cube", "line"]
    # Radius (sphere, cylinder, emanation), side (cube) or length (cone, line).
    size_ft: Annotated[int, Field(ge=5, le=500)]
    # Lines only; None = 5 feet.
    width_ft: Annotated[int, Field(ge=5, le=100)] | None = None


class Uses(BaseModel):
    max: Annotated[int, Field(ge=1, le=9)] = 1
    reset: Literal["day", "short", "long"] = "day"


class MultiattackStep(BaseModel):
    attack_id: Annotated[str, Field(min_length=1, max_length=36)]
    count: Annotated[int, Field(ge=1, le=6)] = 1


RANGE_RE = re.compile(r"range\s+(\d+)(?:\s*/\s*(\d+))?")
REACH_RE = re.compile(r"reach\s+(\d+)")


Size = Literal["tiny", "small", "medium", "large", "huge", "gargantuan"]


class Apply(BaseModel):
    """An effect a spell, a feature or a monster's attack puts on its targets (those it
    hits, or who fail the save) or on whoever uses it."""

    # saved: the targets that succeed on the save (Stunning Strike's lesser effect).
    to: Literal["targets", "self", "saved"] = "targets"
    effect: EffectDef
    # Only targets of this size or smaller (a monster's grab: "Large or smaller").
    max_size: Size | None = None


class HpTier(BaseModel):
    """What a spell does to a creature with at most `hp` hit points (Power Word Kill,
    Divine Word): it dies, or gets these effects."""

    hp: Annotated[int, Field(ge=1, le=1000)]
    kill: bool = False
    effects: Annotated[list[Apply], Field(max_length=4)] = []


class Attack(BaseModel):
    """A weapon attack, an NPC action, or an effect that forces a saving throw."""

    id: Annotated[str, Field(min_length=1, max_length=36)]
    name: Text = "Attack"
    # Attack roll, a saving throw the target makes (`save`), a spell the creature casts
    # without a slot (`spell`: a dragon's Frightful Presence) or an action the GM resolves
    # from its text (`other`: a lich's Deathly Teleport); the last two spend its cost only.
    kind: Literal["attack", "save", "spell", "other"] = "attack"
    # kind "spell": the compendium spell and the level it is cast at (None = its own).
    spell: Key = ""
    spell_level: Annotated[int, Field(ge=1, le=9)] | None = None
    ability: Ability | Literal["spell", "none"] = "str"
    proficient: bool = True
    # Extra bonus to hit (magic weapons…).
    bonus: Small = 0
    # Fixed bonus to hit, as written in a monster stat block; overrides the computed one.
    to_hit: Small | None = None
    damage: Formula = "1d6"
    damage_type: Text = "slashing"
    # Add the ability modifier to the damage.
    add_modifier: bool = True
    # Without `add_modifier`, a negative modifier still counts (the Light property's extra
    # attack, Cleave).
    add_negative: bool = False
    save: Ability | None = None
    # Fixed save DC from a stat block; otherwise 8 + proficiency + modifier.
    dc: Annotated[int, Field(ge=1, le=40)] | None = None
    half_on_save: bool = True
    # Free text, as written in a stat block ("reach 10 ft · range 80/320 ft").
    range: Text = ""
    notes: Annotated[str, Field(max_length=2000)] = ""
    # Numbers the automation uses (feet). Melee: reach; ranged: normal / long range.
    reach: Feet | None = None
    range_normal: Feet | None = None
    range_long: Feet | None = None
    extra_damage: Annotated[list[DamagePart], Field(max_length=4)] = []
    # What it costs on the turn; legendary actions cost 1-3 uses; "free": nothing (Nick:
    # the Light extra attack as part of the Attack action).
    cost: Literal["action", "bonus", "reaction", "legendary", "free"] = "action"
    legendary_cost: Annotated[int, Field(ge=1, le=3)] = 1
    # "Can't take this action again until the start of its next turn".
    once: bool = False
    # Recharge 5-6 = 5: rolled on a d6 at the start of the creature's turn.
    recharge: Annotated[int, Field(ge=2, le=6)] | None = None
    uses: Uses | None = None
    area: Area | None = None
    # The weapon's mastery property, only when the wielder has mastered that kind of weapon
    # (its tag is in `tags` too, which the mastery features filter on).
    mastery: Annotated[str, Field(max_length=20)] | None = None
    # What modifiers and features read: weapon properties (finesse, light, thrown),
    # "unarmed" (an Unarmed Strike, not a weapon attack), "monk" (Martial Arts applies).
    tags: Annotated[list[AttackTag], Field(max_length=8)] = []
    # Inventory item this attack comes from (made by normalize(), not edited by hand).
    source: Key = ""
    # What a hit (or a failed save) also does to the target: a monster's grab, its venom.
    effects: Annotated[list[Apply], Field(max_length=4)] = []
    # The magic ammunition shot (its inventory item id): one of it is spent per attack.
    ammo: Annotated[str, Field(max_length=36)] = ""

    @model_validator(mode="before")
    @classmethod
    def _numbers_from_range_text(cls, data: Any) -> Any:
        """Older sheets only have the range text: read reach and range from it."""
        if (
            isinstance(data, dict)
            and data.get("range")
            and not any(data.get(k) is not None for k in ("reach", "range_normal", "range_long"))
        ):
            text = str(data["range"]).lower()
            data = dict(data)
            if m := REACH_RE.search(text):
                data["reach"] = int(m.group(1))
            if m := RANGE_RE.search(text):
                data["range_normal"] = int(m.group(1))
                data["range_long"] = int(m.group(2)) if m.group(2) else None
        return data

    @property
    def melee(self) -> bool:
        return self.range_normal is None or self.reach is not None


class Slot(BaseModel):
    max: Annotated[int, Field(ge=0, le=9)] = 0
    used: Annotated[int, Field(ge=0, le=9)] = 0


def _upgrade_effect(data: Any, to: str) -> Any:
    """Data saved with `effect` = a preset key (before 2026-11-05): the preset's definition."""
    if not isinstance(data, dict) or "effect" not in data:
        return data
    data = dict(data)
    key = data.pop("effect")
    defn = preset(key) if isinstance(key, str) else None
    if defn is not None and not data.get("effects"):
        data["effects"] = [{"to": to, "effect": defn.model_dump()}]
    return data


class SpellDef(BaseModel):
    """What a spell does when cast: its definition, as the compendium and homebrew give it."""

    name: Text = "Spell"
    level: Annotated[int, Field(ge=0, le=9)] = 0
    school: Annotated[str, Field(max_length=20)] = ""
    concentration: bool = False
    ritual: bool = False
    # How it hits: a spell attack roll, a saving throw, or neither.
    attack: bool = False
    save: Ability | None = None
    half_on_save: bool = True
    damage: Formula = ""
    damage_type: Text = ""
    # Damage dice added per slot level above the spell's level, e.g. "1d6".
    upcast: Formula = ""
    duration: Text = ""
    description: Annotated[str, Field(max_length=4000)] = ""
    # Effects on the targets (on a hit or a failed save, if it has an attack or a save) or
    # on the caster.
    effects: Annotated[list[Apply], Field(max_length=4)] = []
    # How many creatures it targets (0 = any number, or an area), and how many more per slot
    # level above the spell's (Bless, Hold Person).
    targets: Annotated[int, Field(ge=0, le=20)] = 0
    upcast_targets: Annotated[int, Field(ge=0, le=5)] = 0
    # How a cantrip grows at character levels 5, 11 and 17: more dice, or one more target
    # (beams).
    cantrip_scaling: Literal["dice", "targets", "none"] = "dice"
    # The dice heal (Cure Wounds) or give temporary hit points (False Life) instead of damage;
    # "stable": a creature at 0 hit points becomes Stable (Spare the Dying); "revive": a dead
    # creature comes back with the dice's hit points, 1 without dice (Revivify).
    heal: Literal["", "healing", "temp", "stable", "revive"] = ""
    # Add the spellcasting modifier to the dice ("2d8 plus your spellcasting ability modifier").
    add_modifier: bool = False
    casting_time: Literal["action", "bonus", "reaction", "long"] = "action"
    # Feet; 0 = self, 5 = touch.
    range_ft: Feet | None = None
    area: Area | None = None
    extra_damage: Annotated[list[DamagePart], Field(max_length=4)] = []
    # "hit": cast right after hitting with an attack that matches `on_attack` (smites): its
    # damage joins the hit's, its effects go on the creature hit (after its save, if any).
    # Reactions offered on a combat card: "hit_by" when an attack hits the caster (Shield:
    # its effects on the caster count against that attack, which may miss); "damaged" when
    # a creature within range damages the caster (Hellish Rebuke: cast at that creature);
    # "cast_near" when a creature within range casts a spell (Counterspell: it makes this
    # spell's save against the caster's DC; on a failure its spell is undone, the action
    # used to cast it stays spent and its slot comes back).
    on: Literal["", "hit", "hit_by", "damaged", "cast_near"] = ""
    on_attack: Filter | None = None
    # The spell stays on the map in its area (Spirit Guardians, Moonbeam, Web): creatures
    # there are affected again when they enter it, start or end a turn in it.
    zone: ZoneDef | None = None
    # Conditions it ends on its targets (Lesser Restoration), at most `cure_limit` of them
    # (0 = all), the first ones of the list the target has.
    cures: Annotated[list[Annotated[str, Field(max_length=20)]], Field(max_length=15)] = []
    cure_limit: Annotated[int, Field(ge=0, le=15)] = 0
    # Each target is one ray (Scorching Ray, Eldritch Blast): with fewer creatures than rays
    # the rest strike them again, one attack roll each.
    rays: bool = False
    # Ends spells on its targets (Dispel Magic: those of the slot's level or lower, a check
    # for each higher one) or curses (Remove Curse).
    dispels: Literal["", "spells", "curses"] = ""
    # The caster regains this percentage of the damage the spell deals (Vampiric Touch: 50).
    drain: Annotated[int, Field(ge=0, le=100)] = 0
    # The damage a target takes on a failed save also lowers its Hit Point maximum, not below
    # 1 (Harm), until the effect it leaves is removed.
    lowers_max: bool = False
    # The caster picks the damage type among these when casting (Sorcerous Burst).
    damage_choice: Annotated[list[Annotated[str, Field(max_length=20)]], Field(max_length=13)] = []
    # A creature its damage drops to 0 hit points dies, a player character too (Disintegrate).
    lethal: bool = False
    # The targets regain all their hit points (Power Word Heal); with "revive" the dead come
    # back with all of them (Resurrection).
    heal_full: bool = False
    # By the target's current hit points (after a failed save, if it has one): the first
    # tier it fits replaces the spell's damage and effects on it (Power Word Kill: it dies
    # at 100 or fewer, else 12d12 Psychic).
    by_hp: Annotated[list[HpTier], Field(max_length=4)] = []
    # How much of it Frolls resolves (spell audit, stage 10): "full" all of it, "partial" the
    # numbers (`by_hand` says what is left), "manual" only the card, "narrative" nothing to
    # resolve (the text is the effect); "" = not audited.
    automation: Literal["", "full", "partial", "manual", "narrative"] = ""
    # What the GM resolves by hand, shown on the spell card.
    by_hand: Annotated[str, Field(max_length=400)] = ""

    @model_validator(mode="before")
    @classmethod
    def _old_effect(cls, data: Any) -> Any:
        to = "self" if isinstance(data, dict) and data.get("range_ft") == 0 else "targets"
        return _upgrade_effect(data, to)

    def max_targets(self, slot: int, character_level: int) -> int:
        """How many creatures it can target cast with this slot (0 = no limit)."""
        if not self.targets:
            return 0
        if self.level == 0:
            if self.cantrip_scaling != "targets":
                return self.targets
            return self.targets + sum(character_level >= lv for lv in (5, 11, 17))
        return self.targets + self.upcast_targets * max(0, slot - self.level)


class Spell(SpellDef):
    """A spell on a sheet: its definition plus where it comes from and if it is prepared."""

    id: Annotated[str, Field(min_length=1, max_length=36)]
    prepared: bool = True
    ref: Key = ""
    always_prepared: bool = False
    # Where it comes from (class, lineage, feat key); "" = added by hand.
    source: Key = ""
    auto: bool = False
    # A monster's Spellcasting: cast without a slot, at will (0) or this many times a day
    # (each token its own uses); None = with spell slots.
    per_day: Annotated[int, Field(ge=0, le=9)] | None = None
    # The level it is cast at ("level 4 version"); None = its own.
    cast_level: Annotated[int, Field(ge=1, le=9)] | None = None
    # What casting it costs this creature, if not its casting time (a priest's Divine Aid:
    # Bless with a Bonus Action).
    cost: Literal["action", "bonus", "reaction"] | None = None
    # Its own spellcasting ability (a feat's spells: Magic Initiate); None = the sheet's.
    casting_ability: Ability | None = None
    # Cast from an item (its id, filled by normalize from `Item.spells`): no slot, the item's
    # `item_charges` per casting (each extra one a level higher with `item_upcast`), the
    # item's save DC and attack bonus when it has them.
    item: Annotated[str, Field(max_length=36)] = ""
    item_charges: Annotated[int, Field(ge=0, le=50)] = 0
    item_upcast: bool = False
    item_dc: Annotated[int, Field(ge=1, le=40)] | None = None
    item_attack: Annotated[int, Field(ge=-10, le=30)] | None = None
    # Most charges one casting may spend (Wand of Fireballs: 3); 0 = no limit.
    item_max: Annotated[int, Field(ge=0, le=50)] = 0
    # Read from a Spell Scroll: a check against 10 + the spell's level if the reader can't
    # cast spells of that level yet.
    item_scroll: bool = False


class Resource(BaseModel):
    id: Annotated[str, Field(min_length=1, max_length=36)]
    name: Text = "Resource"
    max: Annotated[int, Field(ge=0, le=999)] = 1
    used: Annotated[int, Field(ge=0, le=999)] = 0
    reset: Literal["short", "long", "none"] = "long"
    # Class rule that manages it (rules5e/class_rules.py); "" = made by hand.
    source: Key = ""
    # On a short rest: all back, or one back (Channel Divinity…); None = from `reset`.
    short_regain: Literal["all", "one"] | None = None


class PactSlots(BaseModel):
    """Warlock slots: all of one level, back on a short rest."""

    level: Annotated[int, Field(ge=1, le=5)] = 1
    max: Annotated[int, Field(ge=0, le=4)] = 0
    used: Annotated[int, Field(ge=0, le=4)] = 0


class Spellcasting(BaseModel):
    ability: Ability | None = None
    # As written in a monster stat block ("spell save DC 17, +9 to hit with spell
    # attacks"); None = from the ability and proficiency.
    dc: Annotated[int, Field(ge=1, le=40)] | None = None
    attack: Small | None = None
    # Slot level ("1".."9") -> slots.
    slots: dict[Literal["1", "2", "3", "4", "5", "6", "7", "8", "9"], Slot] = {}
    pact: PactSlots | None = None


class Metamagic(BaseModel):
    """What a Metamagic option does to a spell cast with it; its Sorcery Points are the
    feature's `amount`."""

    # The spell must: force a saving throw, make an attack roll, have a casting time of an
    # action, deal damage, last 1 minute or longer, gain targets when cast higher.
    needs: Annotated[
        list[Literal["save", "attack", "action", "damage", "duration", "more_targets"]],
        Field(max_length=4),
    ] = []
    # Quickened Spell: cast with a Bonus Action.
    cast_as: Literal["", "bonus"] = ""
    # Twinned Spell: the spell counts as this many levels higher for its targets.
    level_bonus: Annotated[int, Field(ge=0, le=3)] = 0
    # Heightened Spell: the first target has Disadvantage on its save.
    save_disadvantage: bool = False
    # Careful Spell: allies among the targets (up to the Charisma modifier, minimum 1)
    # succeed on the save and take no damage from it if a success halves the damage.
    protect: bool = False
    # Empowered Spell: up to the Charisma modifier (minimum 1) damage dice rolled again,
    # the lowest ones.
    reroll_damage: bool = False
    # Extended Spell: the duration × this; Advantage on saves to keep concentrating on it.
    duration_mult: Annotated[int, Field(ge=1, le=4)] = 1
    concentration_advantage: bool = False
    # Distant Spell: the range × this (Touch becomes 30 feet).
    range_mult: Annotated[int, Field(ge=1, le=4)] = 1
    # Transmuted Spell: damage of one of these types can become another of them.
    retype: Annotated[list[Text], Field(max_length=13)] = []
    # Can join another option on the same spell (Empowered, Seeking).
    combines: bool = False


class FormRule(BaseModel):
    """Which creatures a shape-shifting feature turns into (Wild Shape): of these types, up
    to a Challenge Rating by the level of class `of`, with a Fly Speed only from `fly_at`."""

    of: Annotated[str, Field(min_length=1, max_length=30)] = "druid"
    types: Annotated[list[Text], Field(max_length=14)] = ["beast"]
    # Class level -> highest Challenge Rating ("1/4").
    max_cr: dict[int, Annotated[str, Field(max_length=4)]] = {}
    fly_at: Annotated[int, Field(ge=1, le=20)] | None = None


class Saved(BaseModel):
    """A character's own statistics while in a form, put back when it ends."""

    abilities: dict[Literal["str", "dex", "con"], Score] = {}
    size: Size = "medium"
    ac: Annotated[int, Field(ge=0, le=40)] = 10
    speed: Annotated[int, Field(ge=0, le=500)] = 30
    attacks: Annotated[list[Attack], Field(max_length=50)] = []
    multiattack: Annotated[list[MultiattackStep], Field(max_length=6)] = []
    multiattack_note: Text = ""


class Form(BaseModel):
    """The creature a character has turned into (Wild Shape): its game statistics replace
    the character's (Strength, Dexterity, Constitution, Armor Class, Speed, size, attacks)
    until the form ends."""

    ref: Key = ""
    name: Text = "Form"
    cr: Annotated[str, Field(max_length=4)] = "0"
    size: Size = "medium"
    ac: Annotated[int, Field(ge=0, le=40)] = 10
    speed: Annotated[int, Field(ge=0, le=500)] = 30
    # Other speeds ("fly", "swim", "climb", "burrow") in feet.
    speeds: dict[Annotated[str, Field(max_length=10)], Feet] = {}
    abilities: dict[Literal["str", "dex", "con"], Score] = {}
    attacks: Annotated[list[Attack], Field(max_length=10)] = []
    multiattack: Annotated[list[MultiattackStep], Field(max_length=6)] = []
    multiattack_note: Text = ""
    saved: Saved | None = None


class Trade(BaseModel):
    """Dice of extra damage given up for something else (Cunning Strike: 1d6 of Sneak
    Attack)."""

    # Name of the feature whose damage pays ("Sneak Attack").
    source: Annotated[str, Field(min_length=1, max_length=60)]
    dice: Annotated[int, Field(ge=1, le=20)] = 1


class Use(BaseModel):
    """What a consumable or a feature does when used (a potion, Second Wind, Rage): the
    feature's definition. With `on`, it is offered on a combat card instead of the action
    bar: on a saving throw the bearer failed (Indomitable), on an attack that hits the
    bearer (Uncanny Dodge) or on the bearer's own hit (Stunning Strike)."""

    # grant: more actions this turn (`grants`, Action Surge); reroll: the failed save again,
    # + `formula` (Indomitable); attacks: `formula` attacks with the bearer's attack tagged
    # `with_tag` (Flurry of Blows); standard: the standard `actions` at once (Patient
    # Defense); halve / reduce: the damage of the hit, halved or minus `formula`; spell:
    # cast the sheet's `spell` without a slot (Favored Enemy; on a hit: Paladin's Smite);
    # cure: end the `types` conditions of the target (Lay on Hands); recover: spell slots
    # back (`slots`: Pact Magic slots, `formula` of them; or spell slots of up to
    # `max_level` whose levels add up to `formula`: Arcane Recovery); boost: + `formula` to
    # a failed save or attack roll (Dark One's Own Luck, Peerless Skill); recover with
    # `resource`: that resource back, `formula` uses (Sorcerous Restoration). convert: a
    # spell slot of the level the user picks into `formula` uses of `resource` (`{slot}`:
    # its level; Font of Magic, Font of Inspiration), or (`into` "slot") uses of the
    # feature's resource into a spell slot, `costs` by slot level (Creating Spell Slots).
    # metamagic: picked when casting a spell (`on` "cast"), see `Metamagic`. shape: turn
    # into a creature the user picks among those `forms` allows (Wild Shape), with `formula`
    # temporary hit points and the `effects` on the user (the one marked `form` ends it);
    # unshape: back to the user's own form. ac: + `formula` to the user's AC against the
    # attack that hit it, which may then miss (a monster's Parry). disadvantage: the attack
    # roll that hit is rolled again with Disadvantage, the lower die counts (Protection).
    # strike: an opportunity attack with the user's melee attack against the creature, its
    # `effects` on that creature if it hits (Sentinel: Halt). succeed: the failed save
    # succeeds instead (Ring of Evasion; `attack` filters the save). push: on a hit, the
    # creature is pushed `formula` feet straight away (Push mastery; `max_size`).
    # follow_up: on a melee hit, one more attack roll with the same weapon at a second
    # creature within `range_ft` (5 ft if unset) of the first and within reach, without a
    # positive ability modifier to its damage (Cleave).
    kind: Literal[
        "heal", "temp", "damage", "save", "effect", "grant", "reroll", "attacks", "standard",
        "halve", "reduce", "spell", "cure", "recover", "boost", "convert", "metamagic",
        "shape", "unshape", "ac", "disadvantage", "strike", "succeed", "push", "follow_up",
    ]  # fmt: skip
    formula: Formula = ""
    # Numbers by level for `{name}` in the formula (Divine Spark: {dice}d8).
    vars: Annotated[dict[str, LevelTable], Field(max_length=6)] = {}
    damage_type: Text = ""
    save: Ability | None = None
    dc: Annotated[int, Field(ge=1, le=40)] | None = None
    # Without `dc`: 8 + proficiency + this ability's modifier (Stunning Strike: Wisdom;
    # "attack": the ability of the attack that hit, Topple).
    dc_ability: Ability | Literal["attack"] | None = None
    # Effects on the targets (those who fail the save, if there is one) or on the user.
    effects: Annotated[list[Apply], Field(max_length=4)] = []
    cost: Cost = "action"
    target: Literal["self", "creature"] = "creature"
    # Item: quantity −1, or `amount` charges. Feature: its resource − `amount`.
    consume: bool = True
    amount: Annotated[int, Field(ge=1, le=20)] = 1
    # save_failed: a save the bearer failed; miss: an attack roll of the bearer that missed;
    # hit_by: an attack that hits the bearer; hit: the bearer's own hit; hit_near: an
    # enemy within `range_ft` of the bearer hits (Cutting Words); cast: casting a spell;
    # damaged: a creature within `range_ft` damages the bearer (used at that creature);
    # attacked_near: an enemy hits a creature other than the bearer within `range_ft` (5 ft
    # if unset) of the bearer (Protection); ally_hit: an enemy within `range_ft` (the
    # bearer's reach if unset) hits a creature other than the bearer; disengage: an enemy
    # within that distance takes the Disengage action (Sentinel: used at that creature).
    on: Literal[
        "", "save_failed", "miss", "hit_by", "hit", "hit_near", "cast", "damaged",
        "attacked_near", "ally_hit", "disengage",
    ] = ""  # fmt: skip
    range_ft: Feet | None = None
    grants: dict[
        Literal["action", "bonus_action", "reaction"], Annotated[int, Field(ge=1, le=3)]
    ] = {}
    with_tag: AttackTag | Literal[""] = ""
    actions: Annotated[list[Literal["dash", "disengage", "dodge"]], Field(max_length=3)] = []
    # On a hit: only for damage of these types (Deflect Attacks), only for attacks that
    # match `attack` (Stunning Strike: Monk weapon or Unarmed Strike).
    types: Annotated[list[Text], Field(max_length=13)] = []
    attack: Filter | None = None
    once: Literal["", "turn"] = ""
    # Spell reference ("srd-2024_hunters-mark") for kind "spell".
    spell: Key = ""
    # The user chooses how much of the resource to spend, and that is the `formula` (Lay on
    # Hands: hit points from the pool).
    pool: bool = False
    slots: Literal["", "pact", "spell"] = ""
    max_level: Annotated[int, Field(ge=1, le=9)] = 5
    # Only creatures of these types are affected (Turn Undead); the others are left out.
    creature_types: Annotated[list[Text], Field(max_length=14)] = []
    half_on_save: bool = True
    # Healing: the total is shared among the targets, none above half its hit point maximum
    # (Preserve Life).
    split: bool = False
    up_to_half: bool = False
    into: Literal["resource", "slot"] = "resource"
    # Resource key (as in the class rules: "sorcery_points") for convert and recover.
    resource: Annotated[str, Field(max_length=40)] = ""
    # Slot level -> uses of the resource it costs (convert into "slot").
    costs: dict[
        Literal["1", "2", "3", "4", "5", "6", "7", "8", "9"], Annotated[int, Field(ge=1, le=20)]
    ] = {}
    metamagic: Metamagic | None = None
    forms: FormRule | None = None
    # One use of this resource (key) is spent too: a limit of once per rest (Wild
    # Resurgence's spell slot).
    limit: Annotated[str, Field(max_length=40)] = ""
    # Only when the resource it fills has no uses left (Wild Resurgence).
    if_empty: bool = False
    # With `on` "hit" or "miss": done at once, nothing to click (Sap, Vex, Slow, Graze);
    # kinds "effect" and "damage" ("@attack" in the formula: the attack's ability modifier,
    # no damage type = the attack's).
    auto: bool = False
    # Only creatures of this size or smaller (push).
    max_size: Size | None = None
    # On a hit: dice of the hit's extra damage given up for this use (Cunning Strike).
    trade: Trade | None = None
    # On a hit: one use of the features of the same group per hit (Open Hand Technique), or
    # as many as `group_max` says (Improved Cunning Strike: 2).
    group: Annotated[str, Field(max_length=40)] = ""
    group_max: LevelTable | None = None
    # kind "attacks": this tag on the attacks made (Flurry of Blows: "flurry").
    adds_tag: AttackTag | Literal[""] = ""
    # The user also regains hit points, or gains temporary ones (Uncanny Metabolism,
    # Patient Defense from Monk 10).
    also_heal: Formula = ""
    also_temp: Formula = ""
    # kind "save" on a hit: who fails is also pushed this many feet (Open Hand Technique).
    push_ft: Feet = 0
    # Only if the user hasn't moved this turn (Steady Aim).
    unmoved: bool = False
    # follow_up: the attack deals its whole damage, also after a miss, at the weapon's own
    # range (Horde Breaker).
    full_damage: bool = False

    @model_validator(mode="before")
    @classmethod
    def _old_effect(cls, data: Any) -> Any:
        return _upgrade_effect(data, "targets")


WeaponProperty = Literal[
    "finesse", "light", "heavy", "thrown", "two_handed", "reach", "ammunition", "loading"
]


class WeaponData(BaseModel):
    category: Literal["simple", "martial"] = "simple"
    melee: bool = True
    damage: Formula = "1d6"
    damage_type: Text = "slashing"
    versatile: Formula = ""
    properties: Annotated[list[WeaponProperty], Field(max_length=8)] = []
    range_normal: Feet | None = None
    range_long: Feet | None = None
    mastery: Annotated[str, Field(max_length=20)] = ""
    # The kind of weapon it is (base compendium key: a Flame Tongue Longsword is a
    # Longsword), for Weapon Mastery; "" = the item's own key, or its name.
    base: Key = ""


class ArmorData(BaseModel):
    category: Literal["light", "medium", "heavy", "shield"]
    # Shields: 2.
    base: Annotated[int, Field(ge=0, le=30)] = 10
    # None = no cap on Dexterity, 0 = no Dexterity.
    dex_cap: Annotated[int, Field(ge=0, le=10)] | None = None
    str_req: Annotated[int, Field(ge=0, le=30)] | None = None
    stealth_dis: bool = False


class Charges(BaseModel):
    max: Annotated[int, Field(ge=1, le=50)]
    used: Annotated[int, Field(ge=0, le=50)] = 0
    # dawn = back on a long rest, rolled with `regain` ("" = all).
    reset: Literal["dawn", "long", "short", "none"] = "dawn"
    regain: Formula = ""
    # Spending the last charge rolls a d20 (Wand of Fireballs): at most `destroy_on`, the item
    # is destroyed (0 = never); a 20 gives `lucky` charges back (Staff of Power: 1d8 + 2).
    destroy_on: Annotated[int, Field(ge=0, le=20)] = 0
    lucky: Formula = ""


class ItemSpell(BaseModel):
    """A spell an item casts (Ring of Animal Influence, Necklace of Fireballs): no spell slot,
    the item's charges instead."""

    # Spell reference ("srd-2024_fireball").
    spell: Key
    # The level it is cast at ("level 3 version"); None = its own.
    level: Annotated[int, Field(ge=1, le=9)] | None = None
    # Charges of the item each casting spends (0 = at will while the item is active).
    charges: Annotated[int, Field(ge=0, le=50)] = 1
    # Each extra charge spent raises the spell's level by one (Eyes of Charming).
    upcast: bool = False
    # The item's own save DC and attack bonus; None = the wielder's (8 + Proficiency Bonus
    # and the Proficiency Bonus for a wielder without Spellcasting).
    dc: Annotated[int, Field(ge=1, le=40)] | None = None
    attack: Annotated[int, Field(ge=-10, le=30)] | None = None
    # What casting it costs, if not its casting time (Necklace of Prayer Beads: Bonus Action).
    cost: Literal["action", "bonus", "reaction"] | None = None
    # Most charges one casting may spend with `upcast` (Wand of Fireballs: 3); 0 = no limit.
    max_charges: Annotated[int, Field(ge=0, le=50)] = 0


class Item(BaseModel):
    id: Annotated[str, Field(min_length=1, max_length=36)]
    ref: Key = ""
    name: Text = "Item"
    kind: Literal[
        "weapon", "armor", "shield", "consumable", "gear", "tool", "focus", "ammo", "wondrous"
    ] = "gear"
    qty: Annotated[int, Field(ge=0, le=9999)] = 1
    # Pounds per unit.
    weight: Annotated[float, Field(ge=0, le=2000)] = 0
    equipped: bool = False
    attuned: bool = False
    requires_attunement: bool = False
    rarity: Annotated[str, Field(max_length=20)] = ""
    # None = from the class training.
    proficient: bool | None = None
    weapon: WeaponData | None = None
    armor: ArmorData | None = None
    bonus_hit: Small = 0
    bonus_dmg: Small = 0
    bonus_ac: Small = 0
    bonus_save: Small = 0
    charges: Charges | None = None
    use: Use | None = None
    # What it always does while active (worn or wielded, attuned if it must be): Frost
    # Brand's Resistance to Fire, Gauntlets of Ogre Power's Strength 19.
    passive: EffectDef | None = None
    # The option of its passive's `choose` (Armor of Resistance: the damage type).
    choice: Annotated[str, Field(max_length=40)] = ""
    # A weapon's extra damage on a hit (Flame Tongue, Dragon Slayer against Dragons).
    extra_damage: Annotated[list[DamagePart], Field(max_length=4)] = []
    # What a hit with the weapon also does to the target.
    effects: Annotated[list[Apply], Field(max_length=4)] = []
    # Spells it casts with its charges (stage 11b).
    spells: Annotated[list[ItemSpell], Field(max_length=20)] = []
    # Its passive works only while the wearer has no armor and no shield (Bracers of Defense).
    unarmored: bool = False
    # Used up by casting its spells (one of the stack each time): a potion that casts a spell,
    # a Spell Scroll. Its spells are offered while it is carried, worn or not.
    consumed: bool = False
    # A Spell Scroll: its spell (in `spells`) is cast with the scroll's DC and attack bonus for
    # its level, and a reader who can't cast spells of that level makes a check first.
    scroll: bool = False
    # How much of it Frolls resolves (item audit, stage 11), as for spells.
    automation: Literal["", "full", "partial", "manual", "narrative"] = ""
    by_hand: Annotated[str, Field(max_length=400)] = ""
    notes: Annotated[str, Field(max_length=2000)] = ""


Coins = Annotated[int, Field(ge=0, le=10_000_000)]


class Currency(BaseModel):
    cp: Coins = 0
    sp: Coins = 0
    ep: Coins = 0
    gp: Coins = 0
    pp: Coins = 0


class Feature(BaseModel):
    id: Annotated[str, Field(min_length=1, max_length=36)]
    ref: Key = ""
    name: Text = "Feature"
    source: Literal[
        "class", "subclass", "species", "background", "feat", "custom", "monster", "granted",
        "item",
    ] = "custom"
    level: Annotated[int, Field(ge=0, le=20)] = 0
    # Custom and monster text; SRD text comes from `ref`.
    text: Annotated[str, Field(max_length=4000)] = ""
    cost: Cost | Literal["passive"] = "passive"
    resource_id: Annotated[str, Field(max_length=36)] | None = None
    use: Use | None = None
    # Always on while the feature is on the sheet (Danger Sense), filled by the character's
    # levels.
    passive: EffectDef | None = None
    # Managed by normalize() (class, species, background): not deleted by hand.
    auto: bool = False


class FeatureExtra(BaseModel):
    """One more use of a feature, shown as a feature of its own (Monk's Focus: Flurry of
    Blows, Patient Defense…)."""

    name: Annotated[str, Field(min_length=1, max_length=120)]
    use: Use
    resource: Annotated[str, Field(max_length=40)] = ""


class AbilityIncrease(BaseModel):
    """A feat's ability score increase (Grappler: Strength or Dexterity +1, up to 20)."""

    amount: Annotated[int, Field(ge=1, le=2)] = 1
    # The scores it may raise; [] = any.
    abilities: Annotated[list[Ability], Field(max_length=6)] = []
    # The highest score it can reach (Epic Boons: 30).
    max: Annotated[int, Field(ge=1, le=30)] = 20


class FeatAsk(BaseModel):
    """A choice a feat asks for when it is taken (Magic Initiate: a spell list, a
    spellcasting ability, two cantrips and a level 1 spell; Skilled: three skills)."""

    # Short name, unique in the feat: the choice is "<where the feat comes from>:<id>".
    id: Annotated[str, Field(pattern=r"^[a-z0-9_]{1,16}$")]
    # skills: proficiency in them; spell_list: a class whose spell list the feat's spells
    # come from (a background's feat option picks it); ability: the spellcasting ability of
    # the feat's spells; spells: spells of `level` from the list, always prepared.
    kind: Literal["skills", "spell_list", "ability", "spells"]
    label: Annotated[str, Field(max_length=60)] = ""
    count: Annotated[int, Field(ge=1, le=6)] = 1
    # What can be picked: skill keys, class names ("Cleric") or abilities; [] = any.
    options: Annotated[list[Annotated[str, Field(max_length=40)]], Field(max_length=20)] = []
    # spells: their level (0 = cantrips) and the `spell_list` ask they come from ("" = any
    # class in `options`).
    level: Annotated[int, Field(ge=0, le=9)] = 0
    list_from: Annotated[str, Field(max_length=16)] = ""
    # spells: each one cast once without a spell slot, back after a Long Rest.
    free: bool = False


class FeatureDef(BaseModel):
    """What a class feature, species trait or feat does: the definition the GM can edit.
    The class rules give the SRD ones; a game's homebrew overrides them by key."""

    # "" = the SRD name and text.
    name: Annotated[str, Field(max_length=120)] = ""
    text: Annotated[str, Field(max_length=8000)] = ""
    # What using it does; None = nothing to click (a passive or a text).
    use: Use | None = None
    # Resource (class rules key: "rage", "focus_points") one use spends.
    resource: Annotated[str, Field(max_length=40)] = ""
    # Its own uses (without a class resource): how many, and when they come back.
    uses: Annotated[int, Field(ge=0, le=99)] = 0
    uses_reset: Literal["short", "long", "none"] = "long"
    # Always on while the feature is on the sheet.
    passive: EffectDef | None = None
    extras: Annotated[list[FeatureExtra], Field(max_length=8)] = []
    # A feat's ability score increase; the player picks the score when there are several.
    ability_increase: AbilityIncrease | None = None
    # A feat's own choices, made when it is taken.
    asks: Annotated[list[FeatAsk], Field(max_length=6)] = []


class ClassLevel(BaseModel):
    key: Key
    subclass: Key = ""
    level: Annotated[int, Field(ge=1, le=20)] = 1


class Build(BaseModel):
    """What the player chose when building the character; [] classes = a hand-made sheet."""

    classes: Annotated[list[ClassLevel], Field(max_length=4)] = []
    background: Key = ""
    species: Key = ""
    lineage: Key = ""
    base_scores: Abilities | None = None
    method: Literal["array", "buy", "roll", "manual"] = "manual"
    bg_increase: dict[Ability, Literal[1, 2]] = {}
    # Customization (the GM's, or a game that allows typed scores): a bonus added last,
    # and a score that replaces the computed one.
    ability_bonus: dict[Ability, Annotated[int, Field(ge=-10, le=10)]] = {}
    ability_override: dict[Ability, Score] = {}
    hp_rolls: Annotated[list[Annotated[int, Field(ge=1, le=12)]], Field(max_length=19)] = []
    # choice id -> picked keys ("fighter:1:skills" -> ["athletics", "perception"]).
    choices: dict[
        Annotated[str, Field(max_length=80)], Annotated[list[Key], Field(max_length=40)]
    ] = {}


class AttackTweak(BaseModel):
    """What the player changed on an attack the sheet makes by itself (a weapon's, the
    Unarmed Strike): kept when the sheet is rebuilt; None = the computed value."""

    name: Text | None = None
    bonus: Small | None = None
    damage: Formula | None = None
    damage_type: Text | None = None
    extra_damage: Annotated[list[DamagePart], Field(max_length=4)] | None = None
    notes: Annotated[str, Field(max_length=2000)] | None = None


class Overrides(BaseModel):
    ac: Annotated[int, Field(ge=0, le=40)] | None = None
    speed: Annotated[int, Field(ge=0, le=500)] | None = None
    hp_max_bonus: Annotated[int, Field(ge=-999, le=999)] = 0
    # Attack id -> what changed on it (the attacks from the inventory).
    attacks: Annotated[
        dict[Annotated[str, Field(max_length=36)], AttackTweak], Field(max_length=60)
    ] = {}


class Sheet(BaseModel):
    v: int = SHEET_VERSION
    kind: Literal["pc", "npc"] = "pc"
    # Compendium entry it was made from (e.g. "srd-2024_goblin-warrior"), if any.
    source: Text = ""
    # Character
    level: Annotated[int, Field(ge=1, le=20)] = 1
    classes: Text = ""
    species: Text = ""
    background: Text = ""
    # Monster
    cr: Literal[tuple(CR_XP)] = "1"  # type: ignore[valid-type]
    creature_type: Text = ""
    size: Literal["tiny", "small", "medium", "large", "huge", "gargantuan"] = "medium"

    abilities: Abilities = Abilities()
    save_proficiencies: Annotated[list[Ability], Field(max_length=6)] = []
    # Skill -> 1 proficient, 2 expertise.
    skills: dict[Literal[tuple(SKILLS)], Literal[1, 2]] = {}  # type: ignore[valid-type]
    # Half the proficiency bonus (round down) on skill checks without proficiency (Jack of
    # All Trades).
    half_proficiency: bool = False
    ac: Annotated[int, Field(ge=0, le=40)] = 10
    # Feet, as in the rules; the interface converts to metres.
    speed: Annotated[int, Field(ge=0, le=500)] = 30
    initiative_bonus: Small = 0
    hp: HitPoints = HitPoints()
    hit_dice: HitDice = HitDice()
    death_saves: DeathSaves = DeathSaves()
    exhaustion: Annotated[int, Field(ge=0, le=6)] = 0
    attacks: Annotated[list[Attack], Field(max_length=50)] = []
    # Attacks per Attack action (Extra Attack), lowest d20 that is a critical hit.
    extra_attack: Annotated[int, Field(ge=1, le=4)] = 1
    crit_range: Annotated[int, Field(ge=18, le=20)] = 20
    # Kinds of weapons whose mastery property the character can use (base weapon keys);
    # a built sheet takes them from its Weapon Mastery choices.
    masteries: Annotated[list[Key], Field(max_length=12)] = []
    multiattack: Annotated[list[MultiattackStep], Field(max_length=6)] = []
    multiattack_note: Text = ""
    legendary_uses: Annotated[int, Field(ge=0, le=5)] = 0
    legendary_resistance: Annotated[int, Field(ge=0, le=6)] = 0
    # In its lair ("3/Day, or 4/Day in Lair"); 0 = the same as outside.
    legendary_resistance_lair: Annotated[int, Field(ge=0, le=6)] = 0
    spellcasting: Spellcasting = Spellcasting()
    spells: Annotated[list[Spell], Field(max_length=200)] = []
    resources: Annotated[list[Resource], Field(max_length=50)] = []
    resistances: Annotated[list[Text], Field(max_length=20)] = []
    immunities: Annotated[list[Text], Field(max_length=20)] = []
    vulnerabilities: Annotated[list[Text], Field(max_length=20)] = []
    condition_immunities: Annotated[list[Text], Field(max_length=20)] = []
    features: Annotated[list[Feature], Field(max_length=150)] = []
    # Features the GM gave the character (keys: homebrew `hb-…` or SRD), kept by normalize().
    granted: Annotated[list[Key], Field(max_length=30)] = []
    # Free text (was `features` before version 2).
    notes: Annotated[str, Field(max_length=20_000)] = ""
    build: Build = Build()
    overrides: Overrides = Overrides()
    inventory: Annotated[list[Item], Field(max_length=200)] = []
    currency: Currency = Currency()
    heroic_inspiration: bool = False
    xp: Annotated[int, Field(ge=0, le=10_000_000)] = 0
    # Levels the GM granted (milestone advancement), used up by Level up.
    levels_granted: Annotated[int, Field(ge=0, le=20)] = 0
    alignment: Text = ""
    senses: Text = ""
    languages: Annotated[str, Field(max_length=300)] = ""
    # Armor, weapons, tools (hand-made sheets).
    proficiencies: Annotated[str, Field(max_length=1000)] = ""
    # Wild Shape: the creature it has turned into.
    form: Form | None = None

    @model_validator(mode="before")
    @classmethod
    def _upgrade(cls, data: Any) -> Any:
        return upgrade(data) if isinstance(data, dict) else data


def class_levels(sheet: Sheet) -> dict[str, int]:
    """What effect variables are read from: class levels ("fighter"), "level", the
    proficiency bonus ("pb"), the sheet's Speed ("speed"), the ability modifiers ("cha") and
    the spellcasting ability modifier ("spell")."""
    out = {c.key.removeprefix("srd-2024_"): c.level for c in sheet.build.classes}
    out["level"] = sheet.level
    out["pb"] = proficiency(sheet)
    out["speed"] = sheet.speed
    out |= {a: ability_mod(sheet, a) for a in ABILITIES}
    if sheet.spellcasting.ability:
        out["spell"] = out[sheet.spellcasting.ability]
    return out


def passive_effects(sheet: Sheet, bearer: str | None = None) -> list[Effect]:
    """What the sheet's features always do (Danger Sense, a monster's Magic Resistance), as
    effects of the bearer."""
    from app.rules5e import monster_rules

    levels = class_levels(sheet)
    out = []
    for f in sheet.features:
        defn = f.passive
        if f.source == "monster":
            # The game's version of the trait first, then the stat block's own, then the SRD's.
            defn = monster_rules.passive(f.name, defn)
        if defn is not None:
            made = instantiate(defn, None, False, None, values_of(defn, levels))
            out.append(made.model_copy(update={"id": f"passive-{f.id}", "source": bearer}))
    return out + item_effects(sheet, bearer)


def item_active(item: Item) -> bool:
    """Worn or wielded, and attuned when the item needs it."""
    return item.equipped and (item.attuned or not item.requires_attunement)


def item_effects(sheet: Sheet, bearer: str | None = None) -> list[Effect]:
    """What the active items always do: their passive effect, a bonus to saving throws
    (Ring of Protection) and the Disadvantage on Stealth of heavy armor."""
    from app.rules5e.modifiers import Modifier

    levels = class_levels(sheet)
    out = []
    # Bracers of Defense: only without armor and shield.
    armored = any(i.equipped and i.armor for i in sheet.inventory)
    for item in sheet.inventory:
        mods: list[Modifier] = []
        if item.equipped and item.armor and item.armor.stealth_dis and item.kind == "armor":
            mods.append(Modifier(kind="disadvantage", filter=Filter(skills=["stealth"])))
        if not item_active(item):
            if mods:
                out.append(Effect(id=f"i-{item.id}"[:36], name=item.name[:60], modifiers=mods,
                                  source=bearer))  # fmt: skip
            continue
        if item.bonus_save:
            mods.append(
                Modifier(kind="roll_bonus", value=item.bonus_save, filter=Filter(rolls=["save"]))
            )
        if item.passive is not None and not (item.unarmored and armored):
            made = instantiate(
                item.passive, None, False, None, values_of(item.passive, levels),
                item.choice or None,
            )  # fmt: skip
            made = made.model_copy(
                update={"id": f"i-{item.id}"[:36], "source": bearer,
                        "modifiers": [*made.modifiers, *mods][:30]}
            )  # fmt: skip
            out.append(made)
        elif mods:
            out.append(
                Effect(id=f"i-{item.id}"[:36], name=item.name[:60], modifiers=mods, source=bearer)
            )
    return out


def item_hp(sheet: Sheet) -> int:
    """Hit points the active items add to the maximum (Berserker Axe: 1 per level)."""
    from app.rules5e.effects import fill

    levels = class_levels(sheet)
    total = 0
    for item in sheet.inventory:
        if item.passive is not None and item.passive.hp_max and item_active(item):
            text = fill(item.passive.hp_max, values_of(item.passive, levels))
            # A fixed number: dice would change the maximum at every rebuild.
            total += sum(int(x) for x in re.findall(r"[+-]?\d+", text) if "d" not in text)
    return total


def save_proficiencies(sheet: Sheet) -> list[str]:
    """Abilities whose saves its features make it proficient in (Slippery Mind)."""
    return [
        a
        for f in sheet.features
        if f.passive is not None
        for m in f.passive.modifiers
        if m.kind == "save_proficiency"
        for a in (m.filter.abilities or ABILITIES)
    ]


def ability_floors(sheet: Sheet) -> dict[str, int]:
    """Scores the active items set (Gauntlets of Ogre Power: Strength 19), by ability."""
    out: dict[str, int] = {}
    for effect in item_effects(sheet):
        for m in effect.modifiers:
            if m.kind == "ability_set":
                for a in m.filter.abilities:
                    out[a] = max(out.get(a, 0), m.value)
    return out


def ability_bonuses(sheet: Sheet) -> dict[str, int]:
    """Points the active items add to scores, up to 20 (Belt of Dwarvenkind: Constitution +2),
    by ability."""
    out: dict[str, int] = {}
    for effect in item_effects(sheet):
        for m in effect.modifiers:
            if m.kind == "ability_bonus":
                for a in m.filter.abilities:
                    out[a] = out.get(a, 0) + m.value
    return out


def speed_floor(sheet: Sheet) -> int:
    """The Speed the active items give at least (Boots of Striding and Springing: 30)."""
    return max(
        [m.value for e in item_effects(sheet) for m in e.modifiers if m.kind == "speed_min"],
        default=0,
    )


def upgrade(raw: dict[str, Any]) -> dict[str, Any]:
    """Bring an older stored sheet to the current version (pure, idempotent)."""
    if int(raw.get("v", 1)) >= SHEET_VERSION:
        return raw
    data = dict(raw)
    if isinstance(data.get("features"), str):
        text = data.pop("features")
        data["notes"] = (data.get("notes") or "") + text
        data["features"] = []
    data["v"] = SHEET_VERSION
    return data


def new_sheet(kind: Literal["pc", "npc"]) -> dict[str, Any]:
    return Sheet(kind=kind).model_dump()


def proficiency(sheet: Sheet) -> int:
    return (
        proficiency_for_level(sheet.level) if sheet.kind == "pc" else proficiency_for_cr(sheet.cr)
    )


def ability_mod(sheet: Sheet, ability: str) -> int:
    if ability == "spell":
        ability = sheet.spellcasting.ability or ""
    return modifier(getattr(sheet.abilities, ability)) if ability in ABILITIES else 0


def save_bonus(sheet: Sheet, ability: str) -> int:
    prof = proficiency(sheet) if ability in sheet.save_proficiencies else 0
    return ability_mod(sheet, ability) + prof


def skill_bonus(sheet: Sheet, skill: str) -> int:
    rank = sheet.skills.get(skill, 0)
    prof = (
        proficiency(sheet) * rank
        if rank
        else (proficiency(sheet) // 2 if sheet.half_proficiency else 0)
    )
    return ability_mod(sheet, SKILLS[skill]) + prof


def attack_bonus(sheet: Sheet, attack: Attack) -> int:
    if attack.to_hit is not None:
        return attack.to_hit
    prof = proficiency(sheet) if attack.proficient else 0
    return ability_mod(sheet, attack.ability) + prof + attack.bonus


def save_dc(sheet: Sheet, attack: Attack) -> int:
    if attack.dc is not None:
        return attack.dc
    return 8 + proficiency(sheet) + ability_mod(sheet, attack.ability)


def damage_parts(
    sheet: Sheet,
    attack: Attack,
    vs: str | None = None,
    natural: int | None = None,
    edge: str | None = None,
) -> list[tuple[str, str]]:
    """(formula, type) of every damage part; the modifier goes on the first one, a part
    without a type has the attack's. `vs`: the target's creature type (None = unknown: every
    part), for parts only against some types; `natural`: the d20 (None = not rolled), for
    parts only on a 20; `edge`: the attack roll's mode (None = unknown: every part), for
    parts only with Advantage."""
    first = damage_formula(sheet, attack)
    parts = [(first, attack.damage_type)] if first else []
    return parts + [
        (p.formula, p.type or attack.damage_type)
        for p in attack.extra_damage
        if p.formula.strip()
        and (vs is None or not p.vs or any(v.lower() in vs.lower() for v in p.vs if v))
        and (natural is None or not p.on20 or natural == 20)
        and (edge is None or not p.advantage or edge == "advantage")
    ]


def damage_formula(sheet: Sheet, attack: Attack) -> str:
    mod = ability_mod(sheet, attack.ability) if attack.add_modifier or attack.add_negative else 0
    if not attack.add_modifier:
        mod = min(0, mod)
    if not attack.damage.strip():
        return ""
    return f"{attack.damage}{mod:+d}" if mod else attack.damage


def spell_dc(sheet: Sheet) -> int | None:
    if sheet.spellcasting.dc is not None:
        return sheet.spellcasting.dc
    if sheet.spellcasting.ability is None:
        return None
    return 8 + proficiency(sheet) + ability_mod(sheet, "spell")


def spell_attack(sheet: Sheet) -> int | None:
    if sheet.spellcasting.attack is not None:
        return sheet.spellcasting.attack
    if sheet.spellcasting.ability is None:
        return None
    return proficiency(sheet) + ability_mod(sheet, "spell")


def _shown_bonus(sheet: Sheet) -> tuple[dict[str, int], dict[str, int]]:
    """Saves and skills as the sheet shows them: with the flat bonuses its features and items
    always give (Cloak of Protection), that rolls add on their own."""
    from app.rules5e.effects import sourced
    from app.rules5e.modifiers import Roll, roll_mods

    always = sourced([e for e in passive_effects(sheet) if not e.while_effects])
    saves = {a: save_bonus(sheet, a) + roll_mods(always, Roll("save", a)).bonus for a in ABILITIES}
    skills = {
        s: skill_bonus(sheet, s) + roll_mods(always, Roll("check", a, s)).bonus
        for s, a in SKILLS.items()
    }
    return saves, skills


def initiative(sheet: Sheet) -> int:
    """Dexterity modifier, the sheet's own bonus and features that raise initiative only
    (Alert); bonuses to every Dexterity check come with the roll's other modifiers."""
    from app.rules5e.effects import roll_mods
    from app.rules5e.modifiers import Roll

    only = [
        e
        for e in passive_effects(sheet)
        if not e.while_effects and any("initiative" in m.filter.rolls for m in e.modifiers)
    ]
    extra = roll_mods(only, Roll("initiative", "dex")).bonus if only else 0
    return ability_mod(sheet, "dex") + sheet.initiative_bonus + extra


def derive(raw: dict[str, Any]) -> dict[str, Any]:
    """Every computed value the sheet shows, from the stored base values."""
    from app.rules5e import build, forms, inventory
    from app.rules5e.class_rules import XP_TABLE

    sheet = Sheet.model_validate(raw)
    # Forms a shape-shifting feature allows now (feature id -> creatures).
    shapes = {
        f.id: forms.eligible(f.use.forms, class_levels(sheet))
        for f in sheet.features
        if f.use is not None and f.use.kind == "shape" and f.use.forms is not None
    }
    weight, capacity = inventory.carrying(sheet)
    saves, skills = _shown_bonus(sheet)
    return {
        "ac_formula": inventory.armor_class(sheet).formula
        if inventory.uses_inventory(sheet) or sheet.overrides.ac is not None
        else None,
        "carrying": [weight, capacity],
        "attuned": inventory.attuned_count(sheet),
        # Choices still to make in a built sheet (the header badge).
        "pending": len(build.pending(sheet.build)) if sheet.build.classes else 0,
        "proficiency": proficiency(sheet),
        "modifiers": {a: ability_mod(sheet, a) for a in ABILITIES},
        "saves": saves,
        "skills": skills,
        "passive_perception": 10 + skills["perception"],
        "passive_insight": 10 + skills["insight"],
        "passive_investigation": 10 + skills["investigation"],
        # XP needed for the next level (None at level 20 and for NPCs).
        "xp_next": XP_TABLE[sheet.level] if sheet.kind == "pc" and sheet.level < 20 else None,
        "initiative": initiative(sheet),
        "spell_dc": spell_dc(sheet),
        "spell_attack": spell_attack(sheet),
        "xp": CR_XP[sheet.cr] if sheet.kind == "npc" else None,
        "attacks": {
            a.id: {
                "to_hit": attack_bonus(sheet, a) if a.kind == "attack" else None,
                "dc": save_dc(sheet, a) if a.kind == "save" else None,
                "damage": damage_formula(sheet, a),
                "parts": [list(p) for p in damage_parts(sheet, a)],
            }
            for a in sheet.attacks
        },
        "hit_dice_total": sheet.level if sheet.kind == "pc" else 0,
        "forms": shapes,
        # Feature formulas as they are now ("{dice}d8+@wis" -> "1d8+(3)"); "" = nothing yet.
        "uses": {
            f.id: tidy(use_formula(f.use.formula, sheet, f.use.vars))
            for f in sheet.features
            if f.use is not None and f.use.formula
        },
    }


def use_formula(
    formula: str,
    sheet: Sheet,
    tables: dict[str, LevelTable] | None = None,
    attack_ability: str | None = None,
) -> str:
    """Fill "@level", "@fighter" (class levels) and "@dex" (ability modifiers) in a Use
    formula ("1d10+@fighter", "1d10+@dex+@monk"), "@attack" (the modifier of the ability
    `attack_ability` an attack used: Graze), and `{name}` from its variables (Divine Spark:
    "{dice}d8+@wis"). Dice counted 0 times drop out; nothing left = ""."""
    levels = {c.key.removeprefix("srd-2024_"): c.level for c in sheet.build.classes}
    if tables:
        values = {k: t.value(class_levels(sheet)) for k, t in tables.items()}
        formula = fill(formula, values)
        formula = re.sub(r"(?<![\d)])0d\d+", "0", formula)

    def value(m: re.Match[str]) -> str:
        word = m.group(1)
        if word in ABILITIES:
            return f"({ability_mod(sheet, word)})"
        if word == "attack":
            return f"({ability_mod(sheet, attack_ability)})" if attack_ability else "0"
        return str(sheet.level if word == "level" else levels.get(word, 0))

    out = re.sub(r"@([a-z]+)", value, formula)
    return "" if re.fullmatch(r"[0+\s]*", out) else out


def tidy(formula: str) -> str:
    """A filled formula to read: "1d8+(3)" -> "1d8+3", "1d8+(-1)" -> "1d8-1"."""
    out = re.sub(r"\+\((-?\d+)\)", lambda m: f"{int(m.group(1)):+d}", formula)
    return re.sub(r"\((-?\d+)\)", r"\1", out)
