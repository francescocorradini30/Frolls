"""The game's own definitions: SRD spells, features, effects and conditions the GM edited, and
new ones.

The rules read definitions through this module instead of the SRD tables directly, so a
game's homebrew overrides them. The server sets the game's definitions around every message
(`using`); outside a game (tests, scripts) the SRD data is used as is.

Data here is raw (already validated by the server when saved), keyed like the SRD: a spell or
feature key (`srd-2024_fireball`), a preset key (`bless`), or `hb-…` for new entries.
"""

from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Any

Data = Mapping[str, Mapping[str, Any]]
_EMPTY: Data = MappingProxyType({})


@dataclass(frozen=True)
class Defs:
    spells: Data = field(default=_EMPTY)
    features: Data = field(default=_EMPTY)
    effects: Data = field(default=_EMPTY)
    conditions: Data = field(default=_EMPTY)


SRD = Defs()
_current: ContextVar[Defs] = ContextVar("defs", default=SRD)


def get() -> Defs:
    return _current.get()


@contextmanager
def using(defs: Defs) -> Iterator[None]:
    token = _current.set(defs)
    try:
        yield
    finally:
        _current.reset(token)


def replace(defs: Defs) -> None:
    """New definitions for the rest of the current `using` block (the GM just saved one)."""
    _current.set(defs)


def spell(key: str) -> Mapping[str, Any] | None:
    """The game's definition of a spell (SpellDef data), None = the SRD's."""
    return get().spells.get(key)


def feature(key: str) -> Mapping[str, Any] | None:
    """The game's definition of a feature (FeatureDef data), None = the SRD's."""
    return get().features.get(key)


def effect(key: str) -> Mapping[str, Any] | None:
    """The game's definition of an effect (EffectDef data), None = the preset's."""
    return get().effects.get(key)


def conditions() -> Data:
    """The conditions the GM edited (ConditionDef data by condition key)."""
    return get().conditions
