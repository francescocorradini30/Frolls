"""Shape-shifting (Wild Shape, simplified): which creatures a character may turn into, and the
form's statistics laid over the character's sheet.

The form lives on the sheet (`Sheet.form`); `normalize()` puts the character's own scores
back first and lays the form over again last, so every rebuild keeps it. Pure functions.
"""

from fractions import Fraction
from typing import Any

from app import compendium
from app.rules5e.sheet import Attack, Form, FormRule, Saved, Sheet

PHYSICAL = ("str", "dex", "con")


def cr_value(cr: str) -> Fraction:
    try:
        return Fraction(cr)
    except (ValueError, ZeroDivisionError):
        return Fraction(99)


def limits(rule: FormRule, levels: dict[str, int]) -> tuple[str | None, bool]:
    """(highest Challenge Rating or None below the first level, Fly Speed allowed)."""
    lv = levels.get(rule.of, 0)
    reached = [k for k in rule.max_cr if lv >= k]
    top = rule.max_cr[max(reached)] if reached else None
    return top, rule.fly_at is not None and lv >= rule.fly_at


def eligible(rule: FormRule, levels: dict[str, int]) -> list[dict[str, Any]]:
    """The compendium creatures this rule allows at these levels (summaries, by CR then
    name)."""
    top, fly = limits(rule, levels)
    if top is None:
        return []
    types = {t.lower() for t in rule.types}
    out = [
        {"key": m["key"], "name": m["name"], "cr": m["cr"], "size": m["size"],
         "speed": m["sheet"]["speed"], "speeds": m.get("speeds") or {}}
        for m in compendium.entries("monster").values()
        if m["type"] in types
        and cr_value(m["cr"]) <= cr_value(top)
        and (fly or not (m.get("speeds") or {}).get("fly"))
    ]  # fmt: skip
    return sorted(out, key=lambda m: (cr_value(m["cr"]), m["name"]))


def make(entry: dict[str, Any]) -> Form:
    """A form from a compendium creature: its physical scores, defenses and attacks."""
    s = entry["sheet"]
    attacks = [
        Attack.model_validate({**a, "source": "", "id": f"form-{a['id']}"[:36]})
        for a in s.get("attacks", [])[:10]
    ]
    ids = {a.id.removeprefix("form-"): a.id for a in attacks}
    steps = [
        {"attack_id": ids[st["attack_id"]], "count": st["count"]}
        for st in s.get("multiattack", [])
        if st["attack_id"] in ids
    ]
    return Form.model_validate({
        "ref": entry["key"],
        "name": entry["name"],
        "cr": entry["cr"],
        "size": s.get("size", "medium"),
        "ac": s.get("ac", 10),
        "speed": s.get("speed", 30),
        "speeds": entry.get("speeds") or {},
        "abilities": {a: s["abilities"][a] for a in PHYSICAL},
        "attacks": [a.model_dump() for a in attacks],
        "multiattack": steps,
        "multiattack_note": s.get("multiattack_note", ""),
    })  # fmt: skip


def restore(sheet: Sheet) -> Sheet:
    """The character's own statistics back (the form stays recorded)."""
    form = sheet.form
    if form is None or form.saved is None:
        return sheet
    saved = form.saved
    return sheet.model_copy(
        update={
            "abilities": sheet.abilities.model_copy(update=dict(saved.abilities)),
            "size": saved.size,
            "ac": saved.ac,
            "speed": saved.speed,
            "attacks": list(saved.attacks),
            "multiattack": list(saved.multiattack),
            "multiattack_note": saved.multiattack_note,
        }
    )


def lay(sheet: Sheet) -> Sheet:
    """The form's statistics over the character's (the character's own kept in `saved`)."""
    form = sheet.form
    if form is None:
        return sheet
    saved = Saved(
        abilities={a: getattr(sheet.abilities, a) for a in PHYSICAL},
        size=sheet.size,
        ac=sheet.ac,
        speed=sheet.speed,
        attacks=sheet.attacks,
        multiattack=sheet.multiattack,
        multiattack_note=sheet.multiattack_note,
    )
    form = form.model_copy(update={"saved": saved})
    return sheet.model_copy(
        update={
            "form": form,
            "abilities": sheet.abilities.model_copy(update=dict(form.abilities)),
            "ac": form.ac,
            "speed": form.speed,
            "size": form.size,
            "attacks": list(form.attacks),
            "multiattack": list(form.multiattack),
            "multiattack_note": form.multiattack_note,
        }
    )


def leave(sheet: Sheet) -> Sheet:
    """The sheet without its form (call `normalize()` afterwards to rebuild the rest)."""
    return restore(sheet).model_copy(update={"form": None})
