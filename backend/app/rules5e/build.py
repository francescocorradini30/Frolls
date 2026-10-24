"""Character build engine: keeps a built sheet consistent with its choices and inventory.

`normalize(sheet)` runs on every sheet save (char.update, item.add, …). For now it
materializes the inventory (AC, weapon attacks); class and origin data join it with the
creation wizard.
"""

from __future__ import annotations

from app import compendium
from app.rules5e import class_rules as rules
from app.rules5e import inventory
from app.rules5e.data import modifier
from app.rules5e.sheet import Sheet

PREFIX = "srd-2024_"


def class_key(key: str) -> str:
    return key.removeprefix(PREFIX)


def ctx(sheet: Sheet) -> rules.Ctx:
    levels = {class_key(c.key): c.level for c in sheet.build.classes}
    return rules.Ctx(
        levels=levels,
        pb=2 + (max(1, sum(levels.values()) or sheet.level) - 1) // 4,
        mods={a: modifier(v) for a, v in sheet.abilities.model_dump().items()},
        subclasses=frozenset(class_key(c.subclass) for c in sheet.build.classes if c.subclass),
        species=class_key(sheet.build.species),
        lineage=sheet.build.lineage,
    )


def weapon_training(sheet: Sheet) -> str | None:
    """The first class's weapon training, None for hand-made sheets (trained with all)."""
    if not sheet.build.classes:
        return None
    data = compendium.get("class", sheet.build.classes[0].key)
    return data["weapons"] if data else None


def normalize(sheet: Sheet) -> Sheet:
    if sheet.kind != "pc":
        return sheet
    unarmored = None
    if sheet.build.classes:
        _, shield = inventory.worn_armor(sheet)
        unarmored = rules.unarmored_ac(ctx(sheet), shield is not None)
    return inventory.materialize(sheet, weapon_training(sheet), unarmored)
