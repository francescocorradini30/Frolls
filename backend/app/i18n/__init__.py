"""Server texts in the player's language. The English text is the key (as with gettext); the
values are named placeholders, so each language puts them where its grammar wants. A text
missing from a catalog stays in English."""

from __future__ import annotations

from typing import Any

from app.i18n.it import IT
from app.i18n.it_options import IT_OPTIONS

CATALOGS: dict[str, dict[str, str]] = {"it": {**IT, **IT_OPTIONS}}


def tr(locale: str | None, text: str, **params: Any) -> str:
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

    def __init__(self, text: str, **params: Any) -> None:
        self.text = text
        self.params = params
        super().__init__(text.format(**params) if params else text)

    def localized(self, locale: str | None) -> str:
        return tr(locale, self.text, **self.params)
