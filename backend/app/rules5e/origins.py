"""A game's own subclasses, species, backgrounds and feats (homebrew), next to the SRD ones.

The GM writes them in the rules editor; the build engine reads them through `entry()` and
`class_data()` in `build.py`, in the same shape as the compendium entries, so the wizard, the
level up and `normalize()` treat them like the SRD ones.

The features of a subclass and the traits of a species are written inside the entry (a list
of `FeatureDef`); each gets the key `<entry key>~<index>` and is registered with the game's
features (`defs.features`), so a sheet shows and uses it like any other feature.
"""

from __future__ import annotations

from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field, field_validator

from app.rules5e.data import SKILLS
from app.rules5e.sheet import Ability, FeatureDef, Key

KINDS = ("subclass", "species", "background", "feat")
Skill = Literal[tuple(SKILLS)]  # type: ignore[valid-type]
FeatCategory = Literal["origin", "general", "fighting_style", "epic_boon"]
CLASSES = (
    "barbarian", "bard", "cleric", "druid", "fighter", "monk",
    "paladin", "ranger", "rogue", "sorcerer", "warlock", "wizard",
)  # fmt: skip
ClassName = Literal[CLASSES]  # type: ignore[valid-type]


class LevelFeature(BaseModel):
    """A feature a subclass gives at a class level."""

    level: Annotated[int, Field(ge=1, le=20)] = 3
    feature: FeatureDef = FeatureDef(name="Feature")


class LevelSpells(BaseModel):
    """Spells always prepared from a level (class level for a subclass, character level for
    a species), by compendium key."""

    level: Annotated[int, Field(ge=1, le=20)] = 3
    spells: Annotated[list[Key], Field(max_length=10)] = []


class SubclassDef(BaseModel):
    """A subclass: the class it belongs to, its features by level, its spells."""

    class_name: ClassName = "fighter"
    text: Annotated[str, Field(max_length=4000)] = ""
    features: Annotated[list[LevelFeature], Field(max_length=30)] = []
    spells: Annotated[list[LevelSpells], Field(max_length=20)] = []


class SpeciesDef(BaseModel):
    """A species: sizes, speed, traits (features every member has), spells."""

    sizes: Annotated[list[Literal["small", "medium"]], Field(min_length=1, max_length=2)] = [
        "medium"
    ]
    speed: Annotated[int, Field(ge=0, le=120)] = 30
    text: Annotated[str, Field(max_length=4000)] = ""
    traits: Annotated[list[FeatureDef], Field(max_length=20)] = []
    spells: Annotated[list[LevelSpells], Field(max_length=20)] = []


class EquipmentItem(BaseModel):
    item: Key = ""
    qty: Annotated[int, Field(ge=1, le=999)] = 1


class BackgroundDef(BaseModel):
    """A background (SRD 5.2 rules): three abilities to raise, an origin feat, two skills, a
    tool and the starting equipment (pack A with its gold, or B = only gold)."""

    abilities: Annotated[list[Ability], Field(min_length=1, max_length=3)] = ["str", "dex", "con"]
    feat: Key = ""
    feat_option: Annotated[str, Field(max_length=40)] = ""
    skills: Annotated[list[Skill], Field(max_length=4)] = []
    tool: Annotated[str, Field(max_length=80)] = ""
    text: Annotated[str, Field(max_length=4000)] = ""
    equipment: Annotated[list[EquipmentItem], Field(max_length=20)] = []
    gold_with_pack: Annotated[int, Field(ge=0, le=10000)] = 0
    gold_instead: Annotated[int, Field(ge=0, le=10000)] = 50

    @field_validator("abilities", "skills")
    @classmethod
    def _unique(cls, v: list[str]) -> list[str]:
        return list(dict.fromkeys(v))


class FeatDef(FeatureDef):
    """A feat: a feature with its category and prerequisite."""

    category: FeatCategory = "general"
    prerequisite: Annotated[str, Field(max_length=120)] = ""
    prereq_level: Annotated[int, Field(ge=0, le=20)] = 0
    # One of these scores at least `prereq_score` (Grappler: Strength or Dexterity 13).
    prereq_abilities: Annotated[list[Ability], Field(max_length=6)] = []
    prereq_score: Annotated[int, Field(ge=0, le=30)] = 0
    # Needs the Spellcasting or Pact Magic feature (Boon of Spell Recall).
    prereq_spellcasting: bool = False
    repeatable: bool = False


MODELS: dict[str, type[BaseModel]] = {
    "subclass": SubclassDef,
    "species": SpeciesDef,
    "background": BackgroundDef,
    "feat": FeatDef,
}

PREFIX = "srd-2024_"


def validated(kind: str, data: dict[str, Any]) -> dict[str, Any]:
    """The data checked and completed (raises ValidationError)."""
    return MODELS[kind].model_validate(data).model_dump()


def inline_key(key: str, index: int) -> str:
    return f"{key}~{index}"


def features(
    kind: str, key: str, data: dict[str, Any], name: str = ""
) -> dict[str, dict[str, Any]]:
    """The features written inside an entry, by their keys (FeatureDef data): a subclass's
    features, a species's traits, a feat itself (named after the entry)."""
    if kind == "subclass":
        return {inline_key(key, i): f["feature"] for i, f in enumerate(data.get("features") or [])}
    if kind == "species":
        return {inline_key(key, i): t for i, t in enumerate(data.get("traits") or [])}
    if kind == "feat":
        fields = set(FeatureDef.model_fields)
        return {key: {k: v for k, v in data.items() if k in fields} | {"name": name or "Feat"}}
    return {}


def _name(f: dict[str, Any]) -> str:
    return str(f.get("name") or "Feature")


def as_entry(kind: str, key: str, name: str, data: dict[str, Any]) -> dict[str, Any]:
    """The entry in the shape of the compendium's (classes' subclasses, origins)."""
    base = {"key": key, "name": name, "homebrew": True, "text": data.get("text", "")}
    if kind == "subclass":
        return base | {
            "class": PREFIX + data.get("class_name", "fighter"),
            "features": [
                {"key": inline_key(key, i), "name": _name(f["feature"]), "level": f["level"]}
                for i, f in enumerate(data.get("features") or [])
            ],
            "spells": data.get("spells") or [],
        }
    if kind == "species":
        return base | {
            "sizes": data.get("sizes") or ["medium"],
            "speed": data.get("speed", 30),
            "traits": [
                {"key": inline_key(key, i), "name": _name(t)}
                for i, t in enumerate(data.get("traits") or [])
            ],
            "lineages": [],
            "spells": data.get("spells") or [],
        }
    if kind == "background":
        return base | {
            "abilities": data.get("abilities") or [],
            "feat": data.get("feat", ""),
            "feat_option": data.get("feat_option", ""),
            "skills": data.get("skills") or [],
            "tool": data.get("tool", ""),
            "equipment": {
                "A": [[e["item"], e["qty"]] for e in data.get("equipment") or [] if e["item"]],
                "A_gp": data.get("gold_with_pack", 0),
                "B_gp": data.get("gold_instead", 50),
            },
        }
    return base | {
        "category": data.get("category", "general"),
        "prerequisite": data.get("prerequisite", ""),
        "prereq_level": data.get("prereq_level", 0),
        "prereq_abilities": data.get("prereq_abilities") or [],
        "prereq_score": data.get("prereq_score", 0),
        "prereq_spellcasting": bool(data.get("prereq_spellcasting")),
        "repeatable": bool(data.get("repeatable")),
    }


def collect(
    rows: list[tuple[str, str, str, dict[str, Any]]],
) -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, Any]]]:
    """(entries with their kind, features written inside them) of (kind, key, name, data)
    homebrew rows, for `defs.Defs`."""
    found: dict[str, dict[str, Any]] = {}
    feats: dict[str, dict[str, Any]] = {}
    for kind, key, name, data in rows:
        if kind in KINDS:
            found[key] = {"kind": kind} | as_entry(kind, key, name, data)
            feats.update(features(kind, key, data, name))
    return found, feats


def catalog_entry(entry: dict[str, Any]) -> dict[str, Any]:
    """What the wizard needs of an entry (no long texts)."""
    return {k: v for k, v in entry.items() if k != "text"}
