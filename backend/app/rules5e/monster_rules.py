"""Monster traits as data: what a stat block trait always does, found by its name.

A monster sheet's features are the traits of its stat block ("Magic Resistance",
"Legendary Resistance (3/Day)"). Each trait name has a key (`monster-magic-resistance`):
the game's homebrew of that key (a feature the GM edited in the rules editor) or the
definition here gives the trait's passive effect. A trait without either is only text.
"""

from __future__ import annotations

import re
from typing import Any

from app.rules5e import defs
from app.rules5e.effects import EffectDef

PREFIX = "monster-"


def trait_key(name: str) -> str:
    """The key of a trait name, without what is in parentheses ("Legendary Resistance
    (3/Day)" -> "monster-legendary-resistance")."""
    base = re.sub(r"\([^)]*\)", "", name).strip().lower()
    return PREFIX + re.sub(r"[^a-z0-9]+", "-", base).strip("-")


def _always(name: str, *modifiers: dict[str, Any]) -> dict[str, Any]:
    return {"name": name, "duration": "", "rounds": None, "modifiers": list(modifiers)}


# The SRD 5.2 traits the automation reads, by key: their passive effect.
TRAITS: dict[str, dict[str, Any]] = {
    # Advantage on saving throws against spells and other magical effects.
    "monster-magic-resistance": _always(
        "Magic Resistance",
        {"kind": "advantage", "filter": {"rolls": ["save"], "magical": True}},
    ),
    # Advantage on an attack roll against a creature if an ally is within 5 feet of it.
    "monster-pack-tactics": _always(
        "Pack Tactics",
        {"kind": "advantage", "filter": {"rolls": ["attack"], "ally_near": True}},
    ),
    # Ignores the webs of the Web spell.
    "monster-web-walker": _always(
        "Web Walker", {"kind": "zone_immunity", "filter": {"spells": ["srd-2024_web"]}}
    ),
    "monster-evasion": _always(
        "Evasion", {"kind": "evasion", "filter": {"rolls": ["save"], "abilities": ["dex"]}}
    ),
}


def passive(name: str, own: EffectDef | None = None) -> EffectDef | None:
    """What a trait of this name always does: the game's version, the stat block's own
    (`own`: values of this monster, Stench DC 10 or 16), or the SRD's."""
    key = trait_key(name)
    data = defs.feature(key)
    if data is not None:
        raw = data.get("passive")
        return EffectDef.model_validate(raw) if raw else None
    if own is not None:
        return own
    raw = TRAITS.get(key)
    return EffectDef.model_validate(raw) if raw else None


def emanates(name: str) -> bool:
    """Whether the game's version of a trait (or the SRD's) gives an aura around the
    monster."""
    key = trait_key(name)
    data = defs.feature(key)
    raw = (data or {}).get("passive") if data is not None else TRAITS.get(key)
    return bool((raw or {}).get("emanation"))
