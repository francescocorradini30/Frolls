"""Sheet version 2: old sheets upgrade on load, and the upgrade is idempotent."""

from app.rules5e.sheet import SHEET_VERSION, Sheet, upgrade

V1 = {
    "kind": "pc",
    "name": "Mira",
    "features": "Darkvision 60 ft.\nLucky.",
    "abilities": {"str": 10, "dex": 16, "con": 12, "int": 10, "wis": 14, "cha": 8},
}


def test_v1_features_become_notes() -> None:
    sheet = Sheet.model_validate(V1)
    assert sheet.v == SHEET_VERSION
    assert sheet.features == []
    assert sheet.notes == "Darkvision 60 ft.\nLucky."


def test_upgrade_is_idempotent() -> None:
    once = upgrade(V1)
    assert upgrade(once) == once
    again = Sheet.model_validate(Sheet.model_validate(V1).model_dump())
    assert again.notes == V1["features"] and again.features == []


def test_new_sheet_defaults() -> None:
    sheet = Sheet()
    assert sheet.v == SHEET_VERSION
    assert sheet.inventory == [] and sheet.currency.gp == 0
    assert sheet.build.classes == [] and sheet.overrides.ac is None
