"""GameServer handlers: shape-shifting (Wild Shape, simplified; stage 5d).

The form is data on the sheet (`Sheet.form`, laid over by `normalize()`); an effect marked
`form` on the token says the creature is shape-shifted, and whatever ends that effect (its
own Bonus Action, the Incapacitated condition, the GM removing it) puts the character back in
its own form.
"""

from __future__ import annotations

from typing import Any

from app import compendium
from app.game.server.base import GameError, ServerBase
from app.i18n import L
from app.models import MapObject
from app.rules5e import build as build5e
from app.rules5e import damage as damage5e
from app.rules5e import forms as forms5e
from app.rules5e import sheet as sheet5e
from app.rules5e.sheet import Sheet


class ShapesMixin(ServerBase):
    async def _shape(
        self, actor: MapObject, character: Any, use: sheet5e.Use, key: str | None, title: str
    ) -> dict[str, Any]:
        """Turn into the creature `key` if the feature's rule allows it at the character's
        levels: the form on the sheet, `formula` temporary hit points, tokens resized. One
        card row."""
        if use.forms is None:
            raise GameError("{name} has no forms", name=title)
        sheet = Sheet.model_validate(character.sheet)
        allowed = {m["key"] for m in forms5e.eligible(use.forms, sheet5e.class_levels(sheet))}
        entry = compendium.get("monster", key or "")
        if entry is None or key not in allowed:
            raise GameError("{name} can't take that form", name=title)
        form = forms5e.make(entry)
        # Already in a form: the new one replaces it (the character's own statistics stay).
        base = forms5e.leave(sheet)
        shaped = build5e.normalize(base.model_copy(update={"form": form}))
        name = actor.props.get("name") or character.name
        await self._set_sheet(character, shaped.model_dump(), f"{name}: {title} ({form.name})")
        await self._fit_tokens(character)
        temp = int(_use_formula(use.formula, shaped, use.vars) or 0)
        if temp > 0:
            health, defenses = self._health(actor)
            out = damage5e.apply(health, "temp", temp, None, defenses)
            await self._write_health(actor, out, f"{title}: temporary hit points")
        effect = (
            L("{form}, {temp} temporary hit points", form=form.name, temp=temp)
            if temp > 0
            else form.name
        )
        return _row(actor, effect)

    async def _unshape(self, actor: MapObject, title: str) -> dict[str, Any]:
        """Back to the character's own form: the effect that keeps the form ends."""
        marks = [e.id for e in self._effects(actor) if e.form]
        sheet = self._sheet_for_token(actor)
        if not marks and (sheet is None or sheet.form is None):
            raise GameError("{name} is not shape-shifted", name=actor.props.get("name") or "Token")
        if marks:
            await self._drop_effects({actor.id: marks}, f"{title}: {actor.props.get('name')}")
        else:
            await self._leave_form(actor)
        return _row(actor, L("back in its own form"))

    async def _leave_form(self, obj: MapObject) -> None:
        """The character of this token leaves its form (its effect ended)."""
        character = self._represented(obj)
        if character is None or not character.sheet or not character.sheet.get("form"):
            return
        sheet = Sheet.model_validate(character.sheet)
        back = build5e.normalize(forms5e.leave(sheet))
        await self._set_sheet(character, back.model_dump(), f"{character.name} leaves its form")
        await self._fit_tokens(character)


def _row(actor: MapObject, effect: str) -> dict[str, Any]:
    return {
        "token_id": actor.id,
        "name": actor.props.get("name") or "Token",
        "monster": False,
        "outcome": "affected",
        "effect": effect,
    }


def _use_formula(formula: str, sheet: Sheet, variables: dict[str, Any]) -> str:
    from app.game.server.actions import _use_formula as fill

    return fill(formula, sheet, variables)
