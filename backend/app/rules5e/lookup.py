"""Values of a 5e sheet by name, for macros: `@{Mira|wis}`, `@{selected|ac}`, `@{Mira|hp|max}`.

An ability's short name is its modifier (as `@wis` in feature formulas), its full name the
score, as on Roll20. Italian names work too. Spaces, `_` and `-` are the same."""

from __future__ import annotations

import re
from typing import Any

from app.i18n import CATALOGS
from app.rules5e.data import ABILITIES, ABILITY_NAMES, SKILLS
from app.rules5e.sheet import Sheet, derive

ITALIAN_SHORT = {"for": "str", "des": "dex", "cos": "con", "sag": "wis", "car": "cha"}
ALIASES = {
    "ca": "ac", "pf": "hp", "hit_points": "hp", "punti_ferita": "hp",
    "pf_temp": "temp_hp", "pf_temporanei": "temp_hp",
    "proficiency": "pb", "proficiency_bonus": "pb", "bc": "pb",
    "iniziativa": "initiative", "init": "initiative", "livello": "level",
    "velocita": "speed", "velocità": "speed", "cd": "spell_dc", "dc": "spell_dc",
    "cd_incantesimi": "spell_dc", "attacco_incantesimi": "spell_attack",
    "indebolimento": "exhaustion", "gs": "cr", "pe": "xp",
    "percezione_passiva": "passive_perception",
}  # fmt: skip


def _key(name: str) -> str:
    return re.sub(r"[\s_\-]+", "_", name.strip().casefold())


def _ability(word: str) -> str | None:
    word = ITALIAN_SHORT.get(word, word)
    return word if word in ABILITIES else None


def _names() -> dict[str, tuple[str, str]]:
    """Full names in every language -> ("ability" or "skill", id)."""
    out: dict[str, tuple[str, str]] = {}
    for locale in (None, *CATALOGS):
        texts = CATALOGS.get(locale or "", {})
        for a in ABILITIES:
            out[_key(texts.get(ABILITY_NAMES[a], ABILITY_NAMES[a]))] = ("ability", a)
        for s in SKILLS:
            title = s.replace("_", " ").title()
            out[_key(texts.get(title, title))] = ("skill", s)
    return out


NAMES = _names()


def sheet_value(raw: dict[str, Any], name: str, use_max: bool = False) -> int | str | None:
    """The value called `name` (None = the sheet has no such value). `use_max`: the maximum
    of hit points, hit point dice and resources; the same value for the others."""
    key = _key(name)
    key = ALIASES.get(key, key)
    sheet = Sheet.model_validate(raw)
    d = derive(raw)

    if a := _ability(key):
        return d["modifiers"][a]
    word, _, what = key.rpartition("_")
    kind, full = NAMES.get(word, ("", ""))
    if ability := _ability(word) or (full if kind == "ability" else None):
        if what == "mod":
            return d["modifiers"][ability]
        if what == "score":
            return getattr(sheet.abilities, ability)
        if what in ("save", "ts"):
            return d["saves"][ability]
    kind, full = NAMES.get(key, ("", ""))
    if kind == "ability":
        return getattr(sheet.abilities, full)
    if kind == "skill":
        return d["skills"][full]

    simple: dict[str, Any] = {
        "ac": sheet.ac,
        "hp": sheet.hp.max if use_max else sheet.hp.current,
        "temp_hp": sheet.hp.temp,
        "speed": sheet.speed,
        "pb": d["proficiency"],
        "level": sheet.level if sheet.kind == "pc" else None,
        "cr": sheet.cr if sheet.kind == "npc" else None,
        "initiative": d["initiative"],
        "spell_dc": d["spell_dc"],
        "spell_attack": d["spell_attack"],
        "passive_perception": d["passive_perception"],
        "passive_insight": d["passive_insight"],
        "passive_investigation": d["passive_investigation"],
        "exhaustion": sheet.exhaustion,
        "xp": sheet.xp if sheet.kind == "pc" else d["xp"],
        "hit_dice": d["hit_dice_total"] - (0 if use_max else sheet.hit_dice.spent),
        **sheet.currency.model_dump(),
    }
    if key in simple:
        return simple[key]
    for c in sheet.build.classes:
        if _key(c.key.removeprefix("srd-2024_")) == key:
            return c.level
    for r in sheet.resources:
        if _key(r.name) == key:
            return r.max if use_max else r.max - r.used
    return None
