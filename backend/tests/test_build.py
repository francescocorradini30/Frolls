"""Build engine: quick builds of every class at several levels, choices, validation, level up."""

import time

import pytest

from app import compendium
from app.rules5e import build as b
from app.rules5e import class_rules as rules
from app.rules5e.data import modifier
from app.rules5e.sheet import Build, ClassLevel, Sheet

CLASSES = [k.removeprefix("srd-2024_") for k in compendium.entries("class")]
LEVELS = [1, 2, 3, 5, 11, 17, 20]


def built(class_key: str, level: int, **extra) -> Sheet:
    build = b.quick_build(class_key, level, **extra)
    return b.apply_build(Sheet(), build)


@pytest.mark.parametrize("cls", CLASSES)
@pytest.mark.parametrize("level", LEVELS)
def test_quick_build_every_class(cls: str, level: int) -> None:
    build = b.quick_build(cls, level)
    assert b.validate(build) == [], b.validate(build)
    assert b.pending(build) == [], [p["id"] for p in b.pending(build)]
    sheet = b.apply_build(Sheet(), build)
    data = compendium.get("class", f"srd-2024_{cls}")
    assert data is not None
    assert sheet.level == level and sheet.classes == f"{data['name']} {level}"
    assert sheet.save_proficiencies == rules.SAVES[cls]
    # Hit points: max die, then the average, plus Constitution each level.
    die = data["hit_die"]
    con = modifier(sheet.abilities.con)
    bonus = rules.hp_bonus(b.ctx(sheet))
    assert sheet.hp.max == die + (die // 2 + 1) * (level - 1) + con * level + bonus
    assert sheet.hp.current == sheet.hp.max
    expected = rules.slots({cls: level})
    assert {k: v.max for k, v in sheet.spellcasting.slots.items()} == expected
    if cls == "warlock":
        assert sheet.spellcasting.pact is not None
        assert (sheet.spellcasting.pact.max, sheet.spellcasting.pact.level) == rules.pact(level)
    resources = {r.source: r.max for r in sheet.resources}
    for key, (_, mx, _, _) in rules.resources(b.ctx(sheet)).items():
        assert resources[key] == mx
    assert sheet.extra_attack == rules.extra_attack(b.ctx(sheet))
    # Every class feature up to the level is on the sheet (as a ref, without text).
    refs = {f.ref for f in sheet.features}
    for f in data["features"]:
        if f["level"] <= level and not any(m in f["name"] for m in b.META_FEATURES):
            assert f["key"] in refs, f["name"]
    if data["caster"] != "none":
        assert sheet.spellcasting.ability == data["spell_ability"]
        assert sheet.spells, "chosen spells are on the sheet"


def test_background_species_and_lineage() -> None:
    build = b.quick_build("wizard", 5, species="srd-2024_elf", background="srd-2024_sage")
    assert build.lineage == "drow"
    sheet = b.apply_build(Sheet(), build)
    assert sheet.species == "Elf (Drow)" and sheet.background == "Sage"
    names = {s.name for s in sheet.spells if s.auto}
    assert names == {"Dancing Lights", "Faerie Fire", "Darkness"}
    assert all(s.always_prepared for s in sheet.spells if s.auto)
    # Sage: Arcana and History, plus Magic Initiate as a feat.
    assert sheet.skills["arcana"] >= 1 and sheet.skills["history"] >= 1
    assert any(f.ref == "srd-2024_magic-initiate" for f in sheet.features)
    # Standard array 15 + 2 (Sage) + 2 (level 4 increase); Constitution 14 + 1.
    assert sheet.abilities.int == 19 and sheet.abilities.con == 15


def test_dwarf_toughness_and_human_feat() -> None:
    dwarf = built("fighter", 3, species="srd-2024_dwarf")
    plain = built("fighter", 3)
    assert dwarf.hp.max == plain.hp.max + 3
    assert any(f.ref == "srd-2024_skilled" for f in plain.features)


def test_validation_errors() -> None:
    build = b.quick_build("rogue", 1)
    build.choices["rogue:skills"] = ["arcana", "stealth", "perception", "insight", "history"]
    ids = {e["choice_id"] for e in b.validate(build)}
    assert "rogue:skills" in ids
    bad = Build(
        classes=[ClassLevel(key="srd-2024_artificer", level=1)],
        background="srd-2024_sage",
        bg_increase={"str": 2, "dex": 1},
    )
    ids = {e["choice_id"] for e in b.validate(bad)}
    assert {"class", "background:increase"} <= ids
    buy = b.quick_build("fighter", 1)
    buy.method = "buy"
    assert b.validate(buy) == []  # the standard array costs exactly 27 points
    buy.base_scores = buy.base_scores.model_copy(
        update={"str": 15, "dex": 15, "con": 15, "int": 15}
    )
    ids = {e["choice_id"] for e in b.validate(buy)}
    assert "abilities" in ids


def test_pending_choices() -> None:
    build = Build(classes=[ClassLevel(key="srd-2024_fighter", level=4)])
    ids = {p["id"] for p in b.pending(build)}
    assert {"fighter:skills", "fighter:subclass", "fighter:style", "asi:fighter:4"} <= ids
    assert "abilities" in ids


def test_rebuild_keeps_damage_inventory_and_custom_features() -> None:
    sheet = built("fighter", 3)
    sheet.hp.current -= 7
    sheet.notes = "Owes the miller 5 gp"
    sheet = b.normalize(sheet)
    again = b.apply_build(sheet, b.quick_build("fighter", 5))
    assert again.hp.current == again.hp.max - 7
    assert again.notes == "Owes the miller 5 gp"
    assert again.extra_attack == 2


def test_level_up_average_and_roll() -> None:
    sheet = built("fighter", 1)
    up = b.level_up(sheet, "srd-2024_fighter", None, {})
    assert up.level == 2 and up.hp.max == sheet.hp.max + 6 + modifier(sheet.abilities.con)
    assert up.hp.current == up.hp.max
    rolled = b.level_up(sheet, "srd-2024_fighter", 9, {})
    assert rolled.hp.max == sheet.hp.max + 9 + modifier(sheet.abilities.con)
    multi = b.level_up(sheet, "srd-2024_wizard", None, {})
    assert multi.classes == "Fighter 1 / Wizard 1" and multi.spellcasting.slots["1"].max == 2


def test_normalize_is_fast() -> None:
    sheet = built("wizard", 20)
    start = time.perf_counter()
    for _ in range(20):
        b.normalize(sheet)
    assert (time.perf_counter() - start) / 20 < 0.02
