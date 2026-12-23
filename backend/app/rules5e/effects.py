"""Effects with a duration: spells, conditions, features (SRD 5.2).

An effect lives on the token it affects (`props.effects`). What it does is data: a list of
`Modifier` blocks (rolls, AC, defenses, conditions, extra damage) and `Trigger`s at the
start or end of the bearer's turns (a repeated saving throw, ongoing damage). It can end at
the start or end of a given creature's turn after some rounds, and depend on someone's
concentration. Effects saved before modifiers existed are upgraded when loaded.
"""

import uuid
from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field, model_validator

from app.rules5e import defs
from app.rules5e import modifiers as mods5e
from app.rules5e.data import SKILLS
from app.rules5e.modifiers import Modifier, Roll, Trigger
from app.rules5e.zones import Emanation, Zone

RollKind = mods5e.RollKind
Name = Annotated[str, Field(min_length=1, max_length=30)]
# What ends an effect at once: the bearer makes an attack roll, casts a spell or deals
# damage (Invisibility), or takes damage from the effect's creator or one of its allies
# (Charm Person, Suggestion), or takes any damage (Hypnotic Pattern).
Break = Literal["attack", "cast", "damage", "harmed", "hurt"]


class Ending(BaseModel):
    """Ends at the start or end of `of`'s turn, after `rounds` such turns."""

    when: Literal["start", "end"] = "start"
    of: Annotated[str, Field(max_length=36)]
    rounds: Annotated[int, Field(ge=1, le=1000)] = 10
    # Counted on the bearer's turns (Stinking Cloud: until the end of its current turn):
    # `of` becomes the bearer when the effect is applied.
    bearer: bool = False


# Fixed fields of effects saved before modifiers (2026-11-04), upgraded on load.
_OLD_FIELDS = (
    "dice", "bonus", "ac", "advantage", "disadvantage", "dex_save_advantage", "attacked_with",
    "condition", "repeat_save", "resist", "str_advantage", "melee_damage",
)  # fmt: skip


class Aura(BaseModel):
    """The effect also works on the bearer's allies within `radius_ft` (Aura of
    Protection), while it works on the bearer."""

    radius_ft: Annotated[int, Field(ge=5, le=300)] = 10
    # In a definition: the radius comes from the variable of that name.
    scale: Annotated[str, Field(max_length=30)] = ""


class Effect(BaseModel):
    id: Annotated[str, Field(min_length=1, max_length=36)] = Field(
        default_factory=lambda: str(uuid.uuid4())
    )
    name: Annotated[str, Field(min_length=1, max_length=60)]
    # The preset it was made from ("rage"), for what works only with it (`while_effects`).
    preset: Annotated[str, Field(max_length=80)] = ""
    # Token that created it (the grappler, the caster): conditions filtered on their source.
    source: Annotated[str, Field(max_length=36)] | None = None
    # Token that concentrates on it: if its concentration ends, so does the effect.
    concentration_of: Annotated[str, Field(max_length=36)] | None = None
    ending: Ending | None = None
    # Shown to players: "1 minute", "until the end of your next turn"…
    duration: Annotated[str, Field(max_length=60)] = ""
    modifiers: Annotated[list[Modifier], Field(max_length=30)] = []
    triggers: Annotated[list[Trigger], Field(max_length=10)] = []
    # Does nothing while the bearer has one of these conditions (Danger Sense: Incapacitated).
    unless: Annotated[list[Name], Field(max_length=10)] = []
    # Works only while the bearer has an effect of each of these presets (Mindless Rage:
    # "rage"; Frenzy: "rage" and "reckless_attack").
    while_effects: Annotated[list[Name], Field(max_length=4)] = []
    # Ends when the bearer gets one of these conditions (Rage: Incapacitated).
    ends_if: Annotated[list[Name], Field(max_length=10)] = []
    aura: Aura | None = None
    # The bearer's shape (Wild Shape): when it ends, the bearer is back in its own form.
    form: bool = False
    # A spell that stays on the map (Spirit Guardians): its area lasts as long as this
    # effect on the caster.
    zone: Zone | None = None
    # Given by a zone (the id of the caster's zone effect) that ends it when the bearer
    # leaves the area (Web).
    zone_of: Annotated[str, Field(max_length=36)] | None = None
    # Conditions given as statuses that stay after the effect (Grease: Prone until the
    # creature stands up).
    statuses: Annotated[list[Name], Field(max_length=6)] = []
    # The bearer loses its concentration when it gets the effect (Sleet Storm).
    drops_concentration: bool = False
    # An aura around the bearer while the effect works (Fire Aura, Stench).
    emanation: Emanation | None = None
    # Works only while the bearer is Bloodied, at half its hit points or fewer (Bloodied
    # Fury).
    bloodied: bool = False
    # Does nothing once the bearer has taken damage, until the start of its next turn (Cloak
    # of Displacement).
    off_when_hurt: bool = False
    # A grapple the bearer can escape with an action: Strength (Athletics) or Dexterity
    # (Acrobatics) check against this DC ends the effect.
    escape_dc: Annotated[int, Field(ge=1, le=40)] | None = None
    # The only skill that escapes it (Web: Athletics); "" = the better of the two.
    escape_with: Literal["", "athletics", "acrobatics"] = ""
    # Immune to an aura (key `Zone.immune_key`: the aura's creature and effect).
    zone_immune: Annotated[str, Field(max_length=80)] | None = None
    broken_by: Annotated[list[Break], Field(max_length=4)] = []
    # The level of the spell it comes from (None: not a spell), for Dispel Magic.
    spell_level: Annotated[int, Field(ge=0, le=9)] | None = None
    # A curse, ended by Remove Curse (Bestow Curse).
    curse: bool = False
    # Preset effect the bearer gets when this one ends, however it ends (Haste: Lethargy).
    then: Annotated[str, Field(max_length=80)] = ""
    # Each Long Rest moves its modifiers' values 1 toward 0; at 0 it ends (Raise Dead: the
    # −4 to D20 Tests).
    wanes: bool = False
    # Hit point maximum change still to roll when it is applied ("5", "2d10", "-12").
    hp_max: Annotated[str, Field(max_length=30)] = ""
    # What it changed the bearer's maximum by once applied (also its current hit points
    # when positive); taken back when the effect ends.
    hp_gained: Annotated[int, Field(ge=-9999, le=9999)] = 0

    @property
    def lasting(self) -> bool:
        """Whether it stays on the bearer: an effect that only leaves statuses or breaks
        concentration is done once applied."""
        return bool(
            self.modifiers or self.triggers or self.aura or self.form or self.zone
            or self.emanation or self.escape_dc or self.zone_immune
            or self.hp_max or self.hp_gained
            or not (self.statuses or self.drops_concentration)
        )  # fmt: skip

    @model_validator(mode="before")
    @classmethod
    def _upgrade(cls, data: Any) -> Any:
        if isinstance(data, dict) and any(k in data for k in _OLD_FIELDS):
            return upgrade(data)
        return data


def upgrade(old: dict[str, Any]) -> dict[str, Any]:
    """An effect saved with the old fixed fields, as modifiers and triggers."""
    data = {k: v for k, v in old.items() if k not in _OLD_FIELDS}
    out: list[dict[str, Any]] = list(data.get("modifiers") or [])
    for kind, dice in (old.get("dice") or {}).items():
        out.append({"kind": "roll_dice", "dice": dice, "filter": {"rolls": [kind]}})
    for kind, value in (old.get("bonus") or {}).items():
        if value:
            out.append({"kind": "roll_bonus", "value": value, "filter": {"rolls": [kind]}})
    if old.get("ac"):
        out.append({"kind": "ac_bonus", "value": old["ac"]})
    for mode in ("advantage", "disadvantage"):
        if old.get(mode):
            out.append({"kind": mode, "filter": {"rolls": old[mode]}})
    if old.get("dex_save_advantage"):
        out.append(_mode("advantage", ["save"], ["dex"]))
    if old.get("str_advantage"):
        out.append(_mode("advantage", ["check", "save"], ["str"]))
    if old.get("attacked_with"):
        out.append(_mode(old["attacked_with"], ["attack"], against=True))
    if old.get("condition"):
        out.append(_cond(old["condition"]))
    if old.get("resist"):
        out.append({"kind": "resist", "types": old["resist"]})
    if old.get("melee_damage"):
        out.append(
            {"kind": "damage_bonus", "value": old["melee_damage"],
             "filter": {"rolls": ["attack"], "attacks": ["melee"], "abilities": ["str"]}}
        )  # fmt: skip
    data["modifiers"] = out
    triggers = list(data.get("triggers") or [])
    if old.get("repeat_save"):
        triggers.append({"on": "turn_end", "save": old["repeat_save"], "end_on_save": True})
    data["triggers"] = triggers
    return data


# Modifier shorthands for the presets.
def _dice(dice: str, *rolls: str) -> dict[str, Any]:
    return {"kind": "roll_dice", "dice": dice, "filter": {"rolls": list(rolls)}}


def _mode(
    kind: str, rolls: list[str], abilities: list[str] | None = None, against: bool = False
) -> dict[str, Any]:
    filter_ = {"rolls": rolls, "abilities": abilities or []}
    return {"kind": kind, "against": against, "filter": filter_}


def _cond(name: str) -> dict[str, Any]:
    return {"kind": "condition", "types": [name]}


# A Wisdom saving throw at the end of each of the target's turns; a success ends the effect.
# Without a DC it takes the caster's.
REPEAT_WIS = {"on": "turn_end", "save": {"ability": "wis"}, "end_on_save": True}


# Modifier kinds whose `scale` only switches them on (non-zero) or off (zero).
GATED = frozenset({"cant", "resist", "immune", "condition_immunity", "condition", "advantage",
                   "disadvantage"})  # fmt: skip


class LevelTable(BaseModel):
    """A number read from a table by level: `of` a class ("barbarian"), the character's
    level ("level"), the slot the spell is cast with ("slot") or an ability modifier
    ("cha"). Below the first threshold: 0. Without `steps`, the number itself; at least
    `min`."""

    of: Annotated[str, Field(min_length=1, max_length=30)]
    steps: Annotated[dict[int, int], Field(max_length=20)] = {}
    min: Annotated[int, Field(ge=-10, le=100)] | None = None
    # 0 until every one of these levels is reached (Sear Undead: Wisdom d8s from Cleric 5).
    gate: Annotated[dict[str, int], Field(max_length=4)] = {}

    def value(self, levels: dict[str, int]) -> int:
        if any(levels.get(k, 0) < v for k, v in self.gate.items()):
            return 0
        lv = levels.get(self.of, 0)
        if not self.steps:
            out = lv
        else:
            reached = [k for k in self.steps if lv >= k]
            out = self.steps[max(reached)] if reached else 0
        return out if self.min is None else max(self.min, out)


class Choose(BaseModel):
    """Something the creator picks when making the effect: an ability (Hex), a damage type
    (Fiendish Resilience, Resistance) or a skill (Guidance), among `options` (empty = all).
    It fills the modifiers marked `chosen`."""

    kind: Literal["ability", "damage_type", "skill", "condition"]
    options: Annotated[list[Annotated[str, Field(max_length=20)]], Field(max_length=20)] = []


ABILITIES = ("str", "dex", "con", "int", "wis", "cha")
DAMAGE_TYPES = (
    "acid", "bludgeoning", "cold", "fire", "force", "lightning", "necrotic", "piercing",
    "poison", "psychic", "radiant", "slashing", "thunder",
)  # fmt: skip
CONDITIONS = (
    "blinded", "charmed", "deafened", "frightened", "grappled", "incapacitated", "invisible",
    "paralyzed", "petrified", "poisoned", "prone", "restrained", "stunned", "unconscious",
)  # fmt: skip


def choice_options(choose: Choose) -> list[str]:
    if choose.options:
        return list(choose.options)
    if choose.kind == "skill":
        return list(SKILLS)
    if choose.kind == "condition":
        return list(CONDITIONS)
    return list(ABILITIES if choose.kind == "ability" else DAMAGE_TYPES)


class EffectDef(BaseModel):
    """What an effect will be once applied: the template spells, features and the effect
    dialog make effects from. Its `vars` are numbers by level, usable as `{name}` in the
    name, the duration, dice and trigger formulas, and as a modifier's value (`scale`)."""

    # Preset it was made from ("bless"); only a label for the editors.
    preset: Annotated[str, Field(max_length=80)] = ""
    name: Annotated[str, Field(min_length=1, max_length=60)]
    duration: Annotated[str, Field(max_length=60)] = ""
    # Turns of the creator before it ends (1 minute = 10); None = until removed.
    rounds: Annotated[int, Field(ge=1, le=1000)] | None = 10
    when: Literal["start", "end"] = "start"
    # Whose turns `rounds` counts: the creator's, or the bearer's (Stinking Cloud: until
    # the end of the bearer's current turn).
    ends_on: Literal["creator", "bearer"] = "creator"
    # Ends with the creator's concentration (when created with concentration).
    concentration: bool = False
    modifiers: Annotated[list[Modifier], Field(max_length=30)] = []
    triggers: Annotated[list[Trigger], Field(max_length=10)] = []
    vars: Annotated[dict[str, LevelTable], Field(max_length=8)] = {}
    unless: Annotated[list[Name], Field(max_length=10)] = []
    while_effects: Annotated[list[Name], Field(max_length=4)] = []
    ends_if: Annotated[list[Name], Field(max_length=10)] = []
    aura: Aura | None = None
    choose: Choose | None = None
    form: bool = False
    statuses: Annotated[list[Name], Field(max_length=6)] = []
    off_when_hurt: bool = False
    drops_concentration: bool = False
    emanation: Emanation | None = None
    bloodied: bool = False
    # With `escape_with` and no DC written, the DC is the creator's (Web: its spell save DC).
    escape_dc: Annotated[int, Field(ge=1, le=40)] | None = None
    escape_with: Literal["", "athletics", "acrobatics"] = ""
    broken_by: Annotated[list[Break], Field(max_length=4)] = []
    curse: bool = False
    then: Annotated[str, Field(max_length=80)] = ""
    wanes: bool = False
    # The bearer's Hit Point maximum changes by this much while the effect lasts, rolled
    # when it is applied; a rise adds as many current hit points (Aid: 5 per slot level
    # above 1, Heroes' Feast: 2d10). On an item, a fixed number (Berserker Axe: 1 per level).
    hp_max: Annotated[str, Field(max_length=30)] = ""


def fill(text: str, values: dict[str, int]) -> str:
    """`{name}` placeholders replaced by the variables' values."""
    for k, v in values.items():
        text = text.replace("{" + k + "}", str(v))
    return text


def values_of(defn: EffectDef, levels: dict[str, int]) -> dict[str, int]:
    """The definition's variables for a creator with these levels (class keys, "level",
    "slot", abilities). A table with a step at 0 also counts for a creator with a sheet
    ("level" known) without that class (Hunter's Mark cast by a non-Ranger). A table whose
    level is unknown is left out: its placeholders and modifiers keep the values written in
    the definition."""
    return {
        k: t.value(levels)
        for k, t in defn.vars.items()
        if t.of in levels or ("level" in levels and 0 in t.steps)
    }


def instantiate(
    defn: EffectDef,
    source: str | None,
    concentrating: bool,
    dc: int | None,
    values: dict[str, int] | None = None,
    choice: str | None = None,
) -> Effect:
    """An effect from a definition, created by `source` (token id). Trigger saves without a
    DC take `dc`; without one those triggers are left out. `choice` fills the modifiers
    marked `chosen` (the first option when missing or not allowed), and the name says it."""
    values = values or {}
    name = defn.name
    if defn.choose is not None:
        options = choice_options(defn.choose)
        choice = choice if choice in options else options[0]
        label = {
            "ability": choice.upper(),
            "skill": choice.replace("_", " ").title(),
            "condition": choice.title(),
        }
        name = f"{name} ({label.get(defn.choose.kind, choice)})"
    bearer = defn.ends_on == "bearer"
    ending = (
        Ending(when=defn.when, of=source or "", rounds=defn.rounds, bearer=bearer)
        if (source or bearer) and defn.rounds is not None
        else None
    )
    modifiers = []
    for m in defn.modifiers:
        update: dict[str, Any] = {"dice": fill(m.dice, values)}
        if m.scale and values.get(m.scale) == 0 and m.kind in GATED:
            # A modifier without a value of its own, switched off by its variable (Wild
            # Shape's "can't cast spells" ends at Druid 18).
            continue
        if m.scale and m.scale in values:
            update["value"] = max(-300, min(300, values[m.scale]))
        if m.chosen and defn.choose is not None and choice:
            if defn.choose.kind == "ability":
                update["filter"] = m.filter.model_copy(update={"abilities": [choice]})
            elif defn.choose.kind == "skill":
                update["filter"] = m.filter.model_copy(update={"skills": [choice]})
            else:
                update["types"] = [choice]
        if m.unchosen and defn.choose is not None and choice:
            update["types"] = [o for o in choice_options(defn.choose) if o != choice]
        modifiers.append(m.model_copy(update=update))
    triggers = []
    for t in defn.triggers:
        if t.save and t.save.dc is None:
            if dc is None:
                continue
            t = t.model_copy(update={"save": t.save.model_copy(update={"dc": dc})})
        triggers.append(
            t.model_copy(
                update={
                    "damage": fill(t.damage, values),
                    "heal": fill(t.heal, values),
                    "temp": fill(t.temp, values),
                }
            )
        )
    return Effect(
        name=fill(name, values)[:60],
        preset=defn.preset,
        duration=fill(defn.duration, values)[:60],
        source=source,
        concentration_of=source if defn.concentration and concentrating else None,
        ending=ending,
        modifiers=modifiers,
        triggers=triggers,
        unless=defn.unless,
        while_effects=defn.while_effects,
        ends_if=defn.ends_if,
        form=defn.form,
        statuses=defn.statuses,
        drops_concentration=defn.drops_concentration,
        emanation=defn.emanation,
        bloodied=defn.bloodied,
        off_when_hurt=defn.off_when_hurt,
        escape_dc=defn.escape_dc or (dc if defn.escape_with else None),
        escape_with=defn.escape_with,
        broken_by=defn.broken_by,
        curse=defn.curse,
        then=defn.then,
        hp_max=fill(defn.hp_max, values),
        wanes=defn.wanes,
        aura=defn.aura.model_copy(
            update={"radius_ft": max(5, min(300, values.get(defn.aura.scale, defn.aura.radius_ft)))}
        )
        if defn.aura
        else None,
    )


def _preset(key: str, name: str, duration: str, rounds: int | None = 10, when: str = "start",
            conc: bool = False, **rest: Any) -> EffectDef:  # fmt: skip
    return EffectDef.model_validate(
        {"preset": key, "name": name, "duration": duration, "rounds": rounds, "when": when,
         "concentration": conc, **rest}
    )  # fmt: skip


# Preset effects of common SRD 5.2 spells and actions. 1 minute = 10 rounds. Only starting
# data: what they do is modifiers and triggers, and spells and features carry their own copy.
PRESETS: dict[str, EffectDef] = {d.preset: d for d in [
    _preset("bless", "Bless", "1 minute", conc=True,
            modifiers=[_dice("1d4", "attack", "save")]),
    _preset("bane", "Bane", "1 minute", conc=True, modifiers=[_dice("-1d4", "attack", "save")]),
    _preset("guidance", "Guidance", "1 minute", conc=True, choose={"kind": "skill"},
            modifiers=[{**_dice("1d4", "check"), "chosen": True}]),
    # 2024: damage of the chosen type taken is reduced by 1d4, once per turn.
    _preset("resistance", "Resistance", "1 minute", conc=True,
            choose={"kind": "damage_type", "options": [
                "acid", "bludgeoning", "cold", "fire", "lightning", "necrotic", "piercing",
                "poison", "radiant", "slashing", "thunder"]},
            modifiers=[{"kind": "reduce", "dice": "1d4", "chosen": True, "once": "turn"}]),
    _preset("shield_of_faith", "Shield of Faith", "10 minutes", 100, conc=True,
            modifiers=[{"kind": "ac_bonus", "value": 2}]),
    _preset("haste", "Haste", "1 minute", conc=True,
            modifiers=[{"kind": "ac_bonus", "value": 2}, _mode("advantage", ["save"], ["dex"]),
                       {"kind": "speed_mult", "value": 200}],
            then="lethargy"),
    # Haste ends: Incapacitated and Speed 0 until the end of the bearer's next turn.
    _preset("lethargy", "Lethargy", "until the end of its next turn", 1, "end",
            ends_on="bearer", modifiers=[_cond("incapacitated"), {"kind": "speed_set"}]),
    _preset("slow", "Slow", "1 minute", conc=True,
            modifiers=[{"kind": "ac_bonus", "value": -2},
                       {"kind": "roll_bonus", "value": -2,
                        "filter": {"rolls": ["save"], "abilities": ["dex"]}},
                       {"kind": "speed_mult", "value": 50},
                       {"kind": "cant", "types": ["reactions"]}],
            triggers=[REPEAT_WIS]),
    _preset("hold_person", "Hold Person", "1 minute", conc=True,
            modifiers=[_cond("paralyzed")], triggers=[REPEAT_WIS]),
    _preset("faerie_fire", "Faerie Fire", "1 minute", conc=True,
            modifiers=[_mode("advantage", ["attack"], against=True)]),
    _preset("invisibility", "Invisibility", "1 hour", 600, conc=True,
            modifiers=[_cond("invisible")]),
    _preset("shield", "Shield", "until the start of your next turn", 1,
            modifiers=[{"kind": "ac_bonus", "value": 5},
                       {"kind": "ward", "filter": {"rolls": ["damage"],
                                                   "spells": ["srd-2024_magic-missile"]}}]),
    # Hide: Invisible until found (the GM removes it), or until the creature attacks or
    # casts a spell.
    _preset("hidden", "Hidden", "until found", None, modifiers=[_cond("invisible")],
            broken_by=["attack", "cast"]),
    _preset("dodge", "Dodge", "until the start of your next turn", 1,
            modifiers=[_mode("disadvantage", ["attack"], against=True),
                       _mode("advantage", ["save"], ["dex"])]),
    _preset("help", "Helped", "until the start of the helper's next turn", 1,
            modifiers=[_mode("advantage", ["attack", "check"])]),
    _preset("frightened", "Frightened", "1 minute", modifiers=[_cond("frightened")],
            triggers=[REPEAT_WIS]),
    # Standard actions.
    _preset("disengage", "Disengage", "this turn: no opportunity attacks", 1,
            modifiers=[{"kind": "no_opportunity"}]),
    # Rage (2024): resistance to bludgeoning, piercing and slashing; advantage on Strength
    # checks and saves; extra damage by Barbarian level on attacks using Strength; no spells
    # and no concentration. Up to 10 minutes; it ends at the end of a turn in which the
    # barbarian didn't attack or force a saving throw, and when it is Incapacitated.
    _preset("rage", "Rage", "10 minutes", 100, "end",
            modifiers=[{"kind": "resist", "types": ["bludgeoning", "piercing", "slashing"]},
                       _mode("advantage", ["check", "save"], ["str"]),
                       {"kind": "damage_bonus", "value": 2, "scale": "rage",
                        "filter": {"rolls": ["attack"], "abilities": ["str"]}},
                       {"kind": "cant", "types": ["cast", "concentrate"]}],
            triggers=[{"on": "turn_end", "end": True, "unless_did": ["attack", "save"]}],
            vars={"rage": {"of": "barbarian", "steps": {1: 2, 9: 3, 16: 4}}},
            ends_if=["incapacitated"]),
    # Reckless Attack: advantage on Strength melee attack rolls this turn, attack rolls
    # against you have advantage until your next turn.
    _preset("reckless_attack", "Reckless Attack", "until the start of your next turn", 1,
            modifiers=[{"kind": "advantage",
                        "filter": {"rolls": ["attack"], "abilities": ["str"],
                                   "attacks": ["melee"]}},
                       _mode("advantage", ["attack"], against=True)]),
    # Bardic Inspiration: once, the die added to a failed d20 test (from the combat card).
    _preset("bardic_inspiration", "Bardic Inspiration (d{die})",
            "1 hour: add the die to one d20 test", 600,
            modifiers=[{"kind": "boost", "dice": "1d{die}",
                        "filter": {"rolls": ["attack", "check", "save"]}}],
            vars={"die": {"of": "bard", "steps": {1: 6, 5: 8, 10: 10, 15: 12}}}),
    _preset("grappled", "Grappled", "until it escapes or is released", 1000,
            modifiers=[_cond("grappled")]),
]}  # fmt: skip


def preset(key: str) -> EffectDef | None:
    """The game's definition of a preset effect: the GM's version, or the SRD one."""
    data = defs.effect(key)
    if data is not None:
        return EffectDef.model_validate({**data, "preset": key})
    return PRESETS.get(key)


def from_preset(
    key: str,
    source: str | None,
    concentrating: bool,
    dc: int | None,
    levels: dict[str, int] | None = None,
) -> Effect:
    """An effect from a preset, created by `source` (token id) whose levels fill its
    variables."""
    defn = preset(key)
    assert defn is not None
    return instantiate(defn, source, concentrating, dc, values_of(defn, levels or {}))


def load(raw: list[dict[str, Any]] | None) -> list[Effect]:
    return [Effect.model_validate(e) for e in raw or []]


def dump(effects: list[Effect]) -> list[dict[str, Any]] | None:
    return [e.model_dump() for e in effects] or None


def sourced(effects: list[Effect]) -> mods5e.Sourced:
    """Every modifier of these effects, with the effect's name."""
    return [(e.name, m) for e in effects for m in e.modifiers]


def toward(effects: list[Effect], other: str | None) -> mods5e.Sourced:
    """Every modifier of these effects for a roll involving `other` (a token id): those
    filtered on the effect's source (`other`: Hunter's Mark) only if `other` is it."""
    return mods5e.for_other(
        [(e.name, m, {e.source} if e.source else set()) for e in effects for m in e.modifiers],
        other,
    )


def roll_mods(effects: list[Effect], roll: Roll) -> mods5e.RollMods:
    return mods5e.roll_mods(sourced(effects), roll)


def roll_changes(
    effects: list[Effect], kind: RollKind, ability: str | None
) -> tuple[list[str], list[str], str, int]:
    """(advantage reasons, disadvantage reasons, extra dice, flat bonus) for one roll."""
    m = roll_mods(effects, Roll(kind, ability))
    return m.adv, m.dis, m.dice, m.bonus


def resistances(effects: list[Effect]) -> set[str]:
    return mods5e.types_of(sourced(effects), "resist")


def armor_class(
    base: int, effects: list[Effect], bare: tuple[int, int] | None = None, roll: Roll | None = None
) -> int:
    return mods5e.armor_class(base, sourced(effects), bare, roll)


def attacked_with(effects: list[Effect]) -> tuple[list[str], list[str]]:
    """Advantage / disadvantage reasons for attacks against a creature with these effects."""
    m = mods5e.against_mods(sourced(effects), Roll("attack"))
    return m.adv, m.dis


def conditions(effects: list[Effect]) -> set[str]:
    return mods5e.conditions(sourced(effects))


def gives(effect: Effect) -> set[str]:
    """Conditions an effect gives its bearer: while it lasts, and those that stay."""
    return conditions([effect]) | {s.lower() for s in effect.statuses}


def tick(effects: list[Effect], token_id: str, when: str) -> tuple[list[Effect], list[Effect]]:
    """A turn of `token_id` starts or ends: (effects that stay, effects that end now)."""
    kept: list[Effect] = []
    ended: list[Effect] = []
    for e in effects:
        if e.ending and e.ending.of == token_id and e.ending.when == when:
            e = e.model_copy(
                update={"ending": e.ending.model_copy(update={"rounds": e.ending.rounds - 1})}
            )
            if e.ending and e.ending.rounds <= 0:
                ended.append(e)
                continue
        kept.append(e)
    return kept, ended


def concentration_dc(damage: int) -> int:
    """Constitution save to keep concentrating: DC 10 or half the damage, the higher, at most 30."""
    return min(30, max(10, damage // 2))
