"""SRD importer v2: classes, origins and items (fixtures, no network) and the generated data."""

import json
import re
import sys
from pathlib import Path

from app import compendium
from app.rules5e import class_rules as rules
from app.rules5e.sheet import ArmorData, Item, Use, WeaponData

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import srd_characters as srd  # noqa: E402

FIXTURES = Path(__file__).parent / "fixtures" / "open5e"
DATA = Path(__file__).resolve().parent.parent / "app" / "compendium" / "data"
# Names outside the SRD that must never appear in generated data.
BLOCKLIST = re.compile(
    r"\b(Beholder|Mind Flayer|Illithid|Sharpshooter|Great Weapon Master|Polearm Master|"
    r"Lucky|War Caster|Forgotten Realms|Faer[uû]n|Eberron|Drizzt)\b"
)


def rows(name: str) -> list[dict]:
    return json.loads((FIXTURES / f"{name}.json").read_text(encoding="utf8"))


def index() -> dict[str, str]:
    return srd.item_index(rows("items"))


def test_fighter_class() -> None:
    raw = rows("classes")
    fighter = next(c for c in raw if c["key"] == "srd-2024_fighter")
    champion = [c for c in raw if c["key"] == "srd-2024_champion"]
    c = srd.parse_class(fighter, champion, index())
    assert c["hit_die"] == 10 and c["caster"] == "none"
    # Open5e lists Dexterity and Strength; the SRD says Strength and Constitution.
    assert c["saves"] == ["str", "con"]
    assert c["skills"]["count"] == 2 and "athletics" in c["skills"]["options"]
    assert c["armor"] == ["light", "medium", "heavy", "shield"] and c["weapons"] == "martial"
    assert c["equipment"]["A"][:2] == [["srd-2024_chain-mail", 1], ["srd-2024_greatsword", 1]]
    assert ["srd-2024_javelin", 8] in c["equipment"]["A"]
    assert c["equipment"]["A_gp"] == 4 and c["equipment"]["B_gp"] == 155
    names = {f["name"]: f for f in c["features"]}
    assert names["Ability Score Improvement"]["levels"] == [4, 6, 8, 12, 14, 16]
    assert names["Second Wind"]["level"] == 1
    assert c["subclasses"][0]["name"] == "Champion"
    crit = {f["name"]: f["level"] for f in c["subclasses"][0]["features"]}
    assert crit["Improved Critical"] == 3 and crit["Superior Critical"] == 15


def test_species_and_background() -> None:
    elf = srd.parse_species(next(s for s in rows("species") if s["name"] == "Elf"))
    assert elf["speed"] == 30 and elf["sizes"] == ["medium"]
    assert {lin["key"] for lin in elf["lineages"]} == {"drow", "high-elf", "wood-elf"}
    assert "Size" not in {t["name"] for t in elf["traits"]}
    human = srd.parse_species(next(s for s in rows("species") if s["name"] == "Human"))
    assert human["sizes"] == ["small", "medium"]
    feats = {"savage attacker": "srd-2024_savage-attacker"}
    soldier = srd.parse_background(rows("backgrounds")[0], feats, index())
    assert soldier["abilities"] == ["str", "dex", "con"]
    assert soldier["skills"] == ["athletics", "intimidation"]
    assert soldier["feat"] == "srd-2024_savage-attacker"
    # "20 Arrows" is one bundle of the "Arrows (20)" item.
    assert ["srd-2024_arrows-20", 1] in soldier["equipment"]["A"]


def test_feats() -> None:
    feats = {f["name"]: srd.parse_feat(f) for f in rows("feats")}
    asi = feats["Ability Score Improvement"]
    assert asi["category"] == "general" and asi["repeatable"] and asi["prereq_level"] == 4
    assert feats["Savage Attacker"]["category"] == "origin"


def test_items() -> None:
    items = {i["name"]: i for i in srd.parse_items(rows("items"), rows("magicitems"))}
    bow = items["Longbow"]["weapon"]
    assert not bow["melee"] and (bow["range_normal"], bow["range_long"]) == (150, 600)
    dagger = items["Dagger"]["weapon"]
    assert dagger["melee"] and "thrown" in dagger["properties"] and dagger["mastery"] == "Nick"
    assert items["Longsword"]["weapon"]["versatile"] == "1d10"
    assert items["Shield"]["kind"] == "shield" and items["Shield"]["armor"]["base"] == 2
    plate = items["+2 Armor"]
    assert plate["bonus_ac"] == 2 and plate["bases"] == ["srd-2024_plate-armor"]
    weapon = items["+1 Weapon"]
    assert weapon["bonus_hit"] == 1 and len(weapon["bases"]) == 2 and "weapon" not in weapon
    assert len(items["Frost Brand"]["bases"]) == 2
    assert items["Wand of Magic Missiles"]["charges"] == {
        "max": 7,
        "used": 0,
        "reset": "dawn",
        "regain": "1d6+1",
    }
    ring = items["Ring of Protection"]
    assert ring["bonus_ac"] == 1 and ring["bonus_save"] == 1 and ring["requires_attunement"]
    greater = items["Potion of Healing (Greater)"]
    assert greater["use"]["formula"] == "4d4+4" and greater["rarity"] == "uncommon"


def test_generated_files() -> None:
    budgets = {"classes": 260_000, "origins": 60_000, "items": 520_000}
    for name, budget in budgets.items():
        assert (DATA / f"{name}.json").stat().st_size < budget, name
    for name in ("classes", "origins", "items", "monsters", "spells"):
        found = BLOCKLIST.search((DATA / f"{name}.json").read_text(encoding="utf8"))
        assert found is None, (name, found and found.group(0))
    classes = compendium.entries("class")
    assert len(classes) == 12
    items = compendium.entries("item")
    for c in classes.values():
        assert c["saves"] == rules.SAVES[c["key"].removeprefix("srd-2024_")]
        for key, _qty in c["equipment"]["A"]:
            assert not key.startswith("srd-2024_") or key in items, key
    for item in items.values():
        if item.get("weapon"):
            WeaponData.model_validate(item["weapon"])
        if item.get("armor"):
            ArmorData.model_validate(item["armor"])
        if item.get("use"):
            Use.model_validate(item["use"])
        Item.model_validate(
            {"id": "x", "name": item["name"], "kind": item["kind"]}
            | {k: item[k] for k in ("bonus_hit", "bonus_dmg", "bonus_ac", "charges") if k in item}
        )


def test_texts_and_catalog() -> None:
    texts = compendium.texts(["srd-2024_fighter_second-wind", "srd-2024_alert", "nope"])
    assert set(texts) == {"srd-2024_fighter_second-wind", "srd-2024_alert"}
    cat = compendium.catalog()
    assert len(cat["classes"]) == 12 and "text" not in cat["classes"][0]["features"][0]
    assert len(json.dumps(cat)) < 80_000
    assert compendium.search("item", "potion of healing")[0]["name"] == "Potion of Healing"
    assert compendium.search("item", rarity="legendary")
    assert len(compendium.catalog_version()) == 12
