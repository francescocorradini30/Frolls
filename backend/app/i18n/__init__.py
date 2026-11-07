"""Server texts in the player's language. The English text is the key (as with gettext); the
values are named placeholders, so each language puts them where its grammar wants. A text
missing from a catalog stays in English."""

from __future__ import annotations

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


def freeze(value: Any) -> Any:
    """`value` with its `Msg` texts as JSON markers, ready to be saved."""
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
