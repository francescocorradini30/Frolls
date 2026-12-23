"""Server texts in the player's language. The English text is the key (as with gettext); the
values are named placeholders, so each language puts them where its grammar wants. A text
missing from a catalog stays in English."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any

from app.i18n.it import IT
from app.i18n.it_editor import IT_EDITOR
from app.i18n.it_game import IT_GAME
from app.i18n.it_options import IT_OPTIONS

CATALOGS: dict[str, dict[str, str]] = {"it": {**IT_EDITOR, **IT, **IT_OPTIONS, **IT_GAME}}


def tr(locale: str | None, text: str, /, **params: Any) -> str:
    """`text` (an English template) in `locale`, with its placeholders filled."""
    template = CATALOGS.get(locale or "", {}).get(text, text)
    if not params:
        return template
    try:
        return template.format(**params)
    except (KeyError, IndexError, ValueError):
        return text.format(**params)


class LocalizedError(Exception):
    """An error shown to a player: an English template plus its values."""

    def __init__(self, text: str, /, **params: Any) -> None:
        if isinstance(text, Msg):
            text, params = text.text, {**text.params, **params}
        self.text = text
        self.params = params
        super().__init__(text.format(**params) if params else text)

    def localized(self, locale: str | None) -> str:
        return tr(locale, self.text, **{k: localize(v, locale) for k, v in self.params.items()})


class Msg(str):
    """A text to show in each reader's language. In Python it is its English string, so
    joining or formatting it never breaks (it just stays English); `freeze` turns it into a
    marker when a message is saved, and `localize` writes the marker per reader."""

    text: str
    params: dict[str, Any]

    def __new__(cls, text: str, /, **params: Any) -> Msg:
        msg = super().__new__(cls, text.format(**params) if params else text)
        msg.text = text
        msg.params = params
        return msg


def L(text: str, /, **params: Any) -> Msg:  # noqa: N802 - reads like a marker
    return Msg(text, **params)


# The game's measurement while a message is handled: distances are written in its units.
_measurement: ContextVar[str] = ContextVar("measurement", default="imperial")


@contextmanager
def measuring(measurement: str) -> Iterator[None]:
    token = _measurement.set(measurement)
    try:
        yield
    finally:
        _measurement.reset(token)


def _number(value: float, locale: str | None) -> str:
    text = f"{round(value, 1):g}"
    return text.replace(".", ",") if (locale or "").startswith("it") else text


def distance(feet: float, locale: str | None) -> str:
    """`feet` in the game's units: 5 ft = 1.5 m."""
    if _measurement.get() == "metric":
        return f"{_number(feet * 0.3, locale)} m"
    return f"{_number(feet, locale)} ft"


class Feet(Msg):
    """A distance, written per reader in the game's units ("10 ft" or "3 m")."""

    feet: float

    def __new__(cls, feet: float) -> Feet:
        msg = super().__new__(cls, "{n} ft", n=f"{feet:g}")
        msg.feet = feet
        return msg


def freeze(value: Any) -> Any:
    """`value` with its `Msg` texts as JSON markers, ready to be saved."""
    if isinstance(value, Feet):
        return {"$ft": value.feet}
    if isinstance(value, Msg):
        if not value.params:
            return {"$t": value.text}
        return {"$t": value.text, "$p": {k: freeze(v) for k, v in value.params.items()}}
    if isinstance(value, dict):
        return {k: freeze(v) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [freeze(v) for v in value]
    return value


def localize(value: Any, locale: str | None) -> Any:
    """`value` with every marker (or `Msg`) inside it written in `locale`."""
    if isinstance(value, Msg):
        value = freeze(value)
    if isinstance(value, dict):
        if "$ft" in value:
            return distance(value["$ft"], locale)
        if "$t" in value:
            params = {k: localize(v, locale) for k, v in (value.get("$p") or {}).items()}
            return tr(locale, value["$t"], **params)
        return {k: localize(v, locale) for k, v in value.items()}
    if isinstance(value, list):
        return [localize(v, locale) for v in value]
    return value


def join(items: list[Any], sep: str = "; ") -> Msg:
    """Texts joined by `sep`, each still written in the reader's language."""
    template = (
        sep.replace("{", "{{").replace("}", "}}").join(f"{{p{i}}}" for i in range(len(items)))
    )
    return Msg(template, **{f"p{i}": v for i, v in enumerate(items)})


def damage_name(key: str | None) -> Any:
    """A damage type ("fire") in the reader's language."""
    return L(key) if key else ""


def skill_name(key: str) -> Msg:
    """A skill id ("sleight_of_hand") in the reader's language."""
    return L(key.replace("_", " ").title())


def status_name(key: str) -> Msg:
    """A condition or status id ("prone") in the reader's language."""
    return L(key.replace("_", " "))
