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

from app.rules5e import modifiers as mods5e
from app.rules5e.modifiers import Modifier, Roll, Trigger

RollKind = mods5e.RollKind


class Ending(BaseModel):
    """Ends at the start or end of `of`'s turn, after `rounds` such turns."""

    when: Literal["start", "end"] = "start"
    of: Annotated[str, Field(max_length=36)]
    rounds: Annotated[int, Field(ge=1, le=1000)] = 10


# Fixed fields of effects saved before modifiers (2026-11-04), upgraded on load.
_OLD_FIELDS = (
    "dice", "bonus", "ac", "advantage", "disadvantage", "dex_save_advantage", "attacked_with",
    "condition", "repeat_save", "resist", "str_advantage", "melee_damage",
)  # fmt: skip


class Effect(BaseModel):
    id: Annotated[str, Field(min_length=1, max_length=36)] = Field(
        default_factory=lambda: str(uuid.uuid4())
    )
    name: Annotated[str, Field(min_length=1, max_length=60)]
    # Token that concentrates on it: if its concentration ends, so does the effect.
    concentration_of: Annotated[str, Field(max_length=36)] | None = None
    ending: Ending | None = None
    # Shown to players: "1 minute", "until the end of your next turn"…
    duration: Annotated[str, Field(max_length=60)] = ""
    modifiers: Annotated[list[Modifier], Field(max_length=30)] = []
    triggers: Annotated[list[Trigger], Field(max_length=10)] = []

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

# Preset effects of common SRD 5.2 spells and actions. `rounds` = 1 minute = 10 rounds.
# Only starting data: everything they do is modifiers and triggers.
PRESETS: dict[str, dict[str, Any]] = {
    "bless": {"name": "Bless", "duration": "1 minute", "conc": True, "rounds": 10,
              "modifiers": [_dice("1d4", "attack", "save")]},
    "bane": {"name": "Bane", "duration": "1 minute", "conc": True, "rounds": 10,
             "modifiers": [_dice("-1d4", "attack", "save")]},
    "guidance": {"name": "Guidance", "duration": "1 minute", "conc": True, "rounds": 10,
                 "modifiers": [_dice("1d4", "check")]},
    "resistance": {"name": "Resistance", "duration": "1 minute", "conc": True, "rounds": 10,
                   "modifiers": [_dice("1d4", "save")]},
    "shield_of_faith": {"name": "Shield of Faith", "duration": "10 minutes", "conc": True,
                        "rounds": 100, "modifiers": [{"kind": "ac_bonus", "value": 2}]},
    "haste": {"name": "Haste", "duration": "1 minute", "conc": True, "rounds": 10,
              "modifiers": [{"kind": "ac_bonus", "value": 2},
                            _mode("advantage", ["save"], ["dex"])]},
    "slow": {"name": "Slow", "duration": "1 minute", "conc": True, "rounds": 10,
             "modifiers": [{"kind": "ac_bonus", "value": -2},
                           {"kind": "roll_bonus", "value": -2, "filter": {"rolls": ["save"]}}],
             "triggers": [REPEAT_WIS]},
    "hold_person": {"name": "Hold Person", "duration": "1 minute", "conc": True, "rounds": 10,
                    "modifiers": [_cond("paralyzed")], "triggers": [REPEAT_WIS]},
    "faerie_fire": {"name": "Faerie Fire", "duration": "1 minute", "conc": True, "rounds": 10,
                    "modifiers": [_mode("advantage", ["attack"], against=True)]},
    "invisibility": {"name": "Invisibility", "duration": "1 hour", "conc": True, "rounds": 600,
                     "modifiers": [_cond("invisible")]},
    "shield": {"name": "Shield", "duration": "until the start of your next turn", "rounds": 1,
               "when": "start", "modifiers": [{"kind": "ac_bonus", "value": 5}]},
    "dodge": {"name": "Dodge", "duration": "until the start of your next turn", "rounds": 1,
              "when": "start",
              "modifiers": [_mode("disadvantage", ["attack"], against=True),
                            _mode("advantage", ["save"], ["dex"])]},
    "help": {"name": "Helped", "duration": "until the start of the helper's next turn",
             "rounds": 1, "when": "start",
             "modifiers": [_mode("advantage", ["attack", "check"])]},
    "frightened": {"name": "Frightened", "duration": "1 minute", "rounds": 10,
                   "modifiers": [_cond("frightened")], "triggers": [REPEAT_WIS]},
    # Standard actions.
    "disengage": {"name": "Disengage", "duration": "this turn: no opportunity attacks",
                  "rounds": 1, "when": "start"},
    # Rage (2024): resistance to bludgeoning, piercing and slashing; advantage on Strength
    # checks and saves; extra damage on attacks using Strength (weapon or Unarmed Strike).
    "rage": {"name": "Rage", "duration": "10 minutes", "rounds": 100, "when": "end",
             "modifiers": [{"kind": "resist", "types": ["bludgeoning", "piercing", "slashing"]},
                           _mode("advantage", ["check", "save"], ["str"]),
                           {"kind": "damage_bonus", "value": 2,
                            "filter": {"rolls": ["attack"], "abilities": ["str"]}}]},
    "bardic_inspiration": {"name": "Bardic Inspiration", "rounds": 600,
                           "duration": "1 hour: add the die to one d20 test"},
    "grappled": {"name": "Grappled", "duration": "until it escapes or is released",
                 "rounds": 1000, "when": "start", "modifiers": [_cond("grappled")]},
}  # fmt: skip


def from_preset(key: str, source: str | None, concentrating: bool, dc: int | None) -> Effect:
    """An effect from a preset, cast by `source` (token id). Trigger saves without a DC take
    `dc`; without one those triggers are left out."""
    p = PRESETS[key]
    ending = Ending(when=p.get("when", "start"), of=source, rounds=p["rounds"]) if source else None
    triggers = []
    for t in p.get("triggers", []):
        save = t.get("save")
        if save and save.get("dc") is None:
            if dc is None:
                continue
            t = {**t, "save": {**save, "dc": dc}}
        triggers.append(t)
    return Effect.model_validate(
        {
            "name": p["name"],
            "duration": p["duration"],
            "concentration_of": source if p.get("conc") and concentrating else None,
            "ending": ending,
            "modifiers": p.get("modifiers", []),
            "triggers": triggers,
        }
    )


def set_value(effect: Effect, kind: str, value: int) -> None:
    """Change the value of the effect's modifiers of one kind (Rage damage by level)."""
    for m in effect.modifiers:
        if m.kind == kind:
            m.value = value


def load(raw: list[dict[str, Any]] | None) -> list[Effect]:
    return [Effect.model_validate(e) for e in raw or []]


def dump(effects: list[Effect]) -> list[dict[str, Any]] | None:
    return [e.model_dump() for e in effects] or None


def sourced(effects: list[Effect]) -> mods5e.Sourced:
    """Every modifier of these effects, with the effect's name."""
    return [(e.name, m) for e in effects for m in e.modifiers]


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


def armor_class(base: int, effects: list[Effect]) -> int:
    return mods5e.armor_class(base, sourced(effects))


def attacked_with(effects: list[Effect]) -> tuple[list[str], list[str]]:
    """Advantage / disadvantage reasons for attacks against a creature with these effects."""
    m = mods5e.against_mods(sourced(effects), Roll("attack"))
    return m.adv, m.dis


def conditions(effects: list[Effect]) -> set[str]:
    return mods5e.conditions(sourced(effects))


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


# Conditions that end concentration (Incapacitated, and those that include it).
BREAKS_CONCENTRATION = {"incapacitated", "paralyzed", "petrified", "stunned", "unconscious", "dead"}
