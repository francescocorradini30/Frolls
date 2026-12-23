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
    # The class's two; Slippery Mind and Disciplined Survivor add more.
    assert sheet.save_proficiencies[:2] == rules.SAVES[cls]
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
    names = {s.name for s in sheet.spells if s.auto and s.source == "drow"}
    assert names == {"Dancing Lights", "Faerie Fire", "Darkness"}
    # Sage: Magic Initiate (Wizard), two cantrips and a level 1 spell from that list.
    initiate = [s for s in sheet.spells if s.source == "srd-2024_magic-initiate"]
    assert sorted(s.level for s in initiate) == [0, 0, 1]
    assert all(s.casting_ability == "int" for s in initiate)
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


def test_asi_partial_picks_stay_pending_without_errors() -> None:
    """B14-B16: one increase picked is not an error; a feat or two increases close it."""
    build = b.quick_build("fighter", 4)
    build.choices["asi:fighter:4"] = ["str", ""]
    assert not [e for e in b.validate(build) if e["choice_id"] == "asi:fighter:4"]
    assert "asi:fighter:4" in {p["id"] for p in b.pending(build)}
    build.choices["asi:fighter:4"] = ["str", "str"]
    assert "asi:fighter:4" not in {p["id"] for p in b.pending(build)}
    sheet = b.apply_build(Sheet(), build)
    assert sheet.abilities.str == b.ability_parts(sheet)["str"]["total"]
    build.choices["asi:fighter:4"] = ["srd-2024_alert"]
    assert b.validate(build) == [] and b.pending(build) == []
    assert any(f.ref == "srd-2024_alert" for f in b.apply_build(Sheet(), build).features)
    build.choices["asi:fighter:4"] = ["srd-2024_boon-of-fate"]
    assert {e["choice_id"] for e in b.validate(build)} == {"asi:fighter:4"}


def test_feat_ability_increases_are_choices_and_count() -> None:
    """B05: Grappler raises Strength or Dexterity (up to 20), an Epic Boon any score up to
    30; the score is a choice of the feat."""
    build = b.quick_build("fighter", 4)
    build.choices["asi:fighter:4"] = ["srd-2024_grappler"]
    ids = {p["id"] for p in b.pending(build)}
    assert "asi:fighter:4:ability" in ids
    choice = {c.id: c for c in b.choices(build)}["asi:fighter:4:ability"]
    assert [o["key"] for o in choice.options] == ["str", "dex"]
    before = b.apply_build(Sheet(), build).abilities.dex
    build.choices["asi:fighter:4:ability"] = ["dex"]
    assert b.pending(build) == [] and b.validate(build) == []
    sheet = b.apply_build(Sheet(), build)
    assert sheet.abilities.dex == min(20, before + 1)
    assert b.ability_parts(sheet)["dex"]["feats"] == sheet.abilities.dex - before

    top = b.quick_build("fighter", 20)
    boon = next(cid for cid in top.choices if cid.endswith(":boon:ability"))
    sheet = b.apply_build(Sheet(), top)
    first = top.choices[boon][0]
    parts = b.ability_parts(sheet)[first]
    assert parts["feats"] == 1 and sheet.abilities.model_dump()[first] == 21


def test_ability_customization_bonus_and_override() -> None:
    """B05: a bonus added last (past 20, up to 30) and a score that replaces everything."""
    build = b.quick_build("wizard", 1)
    plain = b.apply_build(Sheet(), build)
    build.ability_bonus = {"int": 3, "str": -2}
    build.ability_override = {"cha": 7}
    sheet = b.apply_build(Sheet(), build)
    assert sheet.abilities.int == plain.abilities.int + 3
    assert sheet.abilities.str == plain.abilities.str - 2
    assert sheet.abilities.cha == 7
    parts = b.ability_parts(sheet)
    assert parts["cha"]["override"] == 7 and parts["int"]["misc"] == 3


def test_asi_feats_include_origin_feats_and_styles_for_fighters() -> None:
    """B13: origin and general feats (not the ASI feat itself); fighting styles only with
    the Fighting Style feature."""
    fighter = {c.id: c for c in b.choices(b.quick_build("fighter", 4))}["asi:fighter:4"]
    keys = {o["key"] for o in fighter.options}
    assert {"srd-2024_grappler", "srd-2024_alert", "srd-2024_skilled", "srd-2024_archery"} <= keys
    assert b.ASI_FEAT not in keys
    wizard = {c.id: c for c in b.choices(b.quick_build("wizard", 4))}["asi:wizard:4"]
    assert "srd-2024_archery" not in {o["key"] for o in wizard.options}


def test_catalog_lineages_say_what_they_give() -> None:
    """B07: notes and spells by level for each lineage."""
    species = {s["key"]: s for s in compendium.catalog()["species"]}
    lineages = {lin["key"]: lin for lin in species["srd-2024_elf"]["lineages"]}
    assert {"level": 3, "name": "Faerie Fire"} in lineages["drow"]["spells"]
    dragon = species["srd-2024_dragonborn"]["lineages"][0]
    assert "Cone" in dragon["notes"] and "Resistance" in dragon["notes"]
    giant = species["srd-2024_goliath"]["lineages"][0]
    assert giant["notes"]
    assert compendium.texts(["srd-2024_fireball"])["srd-2024_fireball"]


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
