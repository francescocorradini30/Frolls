"""SRD 5.2 compendium: monsters, spells, items, classes and origins ready for Frolls sheets.

Data in `data/*.json`, made by scripts/import_srd.py. It includes material from the System
Reference Document 5.2 by Wizards of the Coast LLC, licensed CC-BY-4.0 (see ATTRIBUTION).
"""

import hashlib
import json
from fractions import Fraction
from functools import cache
from pathlib import Path
from typing import Any, Literal

DATA = Path(__file__).parent / "data"
Kind = Literal["monster", "spell", "item", "class", "species", "background", "feat"]
FILES = {"monster": "monsters", "spell": "spells", "item": "items", "class": "classes"}
ORIGINS = {"species": "species", "background": "backgrounds", "feat": "feats"}
RARITY = ["common", "uncommon", "rare", "very rare", "legendary", "artifact"]

ATTRIBUTION = (
    "This work includes material from the System Reference Document 5.2 (“SRD 5.2”) by "
    "Wizards of the Coast LLC, available at https://www.dndbeyond.com/srd. The SRD 5.2 is "
    "licensed under the Creative Commons Attribution 4.0 International License, available at "
    "https://creativecommons.org/licenses/by/4.0/legalcode. Structured data from Open5e."
)


@cache
def _load(name: str) -> Any:
    return json.loads((DATA / f"{name}.json").read_text(encoding="utf8"))


@cache
def entries(kind: Kind) -> dict[str, dict[str, Any]]:
    items = _load("origins")[ORIGINS[kind]] if kind in ORIGINS else _load(FILES[kind])
    return {item["key"]: item for item in items}


@cache
def _texts() -> dict[str, str]:
    """Every rules text by key: class and subclass features, species traits, feats, items."""
    out: dict[str, str] = {}
    for c in entries("class").values():
        for f in c["features"] + [f for s in c["subclasses"] for f in s["features"]]:
            out[f["key"]] = f["text"]
        for f in [f for fs in (c.get("options") or {}).values() for f in fs]:
            out[f["key"]] = f["text"]
    from app.rules5e import class_rules as rules

    for rule in [r for rs in rules.CLASS_CHOICES.values() for r in rs]:
        for o in rule.options:
            out[o.key] = o.text
    for prop, text in rules.MASTERY_TEXTS.items():
        out[f"srd-2024_{rules.MASTERY_PREFIX}{prop}"] = text
    for sp in entries("species").values():
        for t in sp["traits"]:
            out[t["key"]] = t["text"]
    for kind in ("feat", "item"):
        for key, e in entries(kind).items():
            out[key] = e.get("text", "")
    for key, e in entries("spell").items():
        out[key] = e["spell"].get("description", "")
    for key, (_, text) in _traits().items():
        out[key] = text
    return out


@cache
def features() -> dict[str, dict[str, str]]:
    """Every feature a sheet can get, by key: {key, name, sub} (sub = where it comes from)."""
    out: dict[str, dict[str, str]] = {}

    def add(key: str, name: str, sub: str) -> None:
        out.setdefault(key, {"key": key, "name": name, "sub": sub})

    for c in entries("class").values():
        for f in c["features"]:
            add(f["key"], f["name"], c["name"])
        for s in c["subclasses"]:
            for f in s["features"]:
                add(f["key"], f["name"], s["name"])
        for f in [f for fs in (c.get("options") or {}).values() for f in fs]:
            add(f["key"], f["name"], c["name"])
    from app.rules5e import class_rules as rules

    for cls, rs in rules.CLASS_CHOICES.items():
        for o in [o for r in rs for o in r.options]:
            add(o.key, o.name, cls.title())
    for prop in rules.MASTERY_TEXTS:
        add(f"srd-2024_{rules.MASTERY_PREFIX}{prop}", prop.title(), "Weapon Mastery")
    for sp in entries("species").values():
        for t in sp["traits"]:
            add(t["key"], t["name"], sp["name"])
    for key, e in entries("feat").items():
        add(key, e["name"], "Feat")
    for key, (name, _) in _traits().items():
        add(key, name, "Monster trait")
    return out


@cache
def _traits() -> dict[str, tuple[str, str]]:
    """Monster traits by key: (name, text of the first stat block that has it)."""
    from app.rules5e.monster_rules import trait_key

    out: dict[str, tuple[str, str]] = {}
    for m in entries("monster").values():
        for f in m["sheet"].get("features") or []:
            name = f["name"].split(" (")[0]
            out.setdefault(trait_key(name), (name, f.get("text", "")))
    return out


def texts(refs: list[str]) -> dict[str, str]:
    """The texts of the given refs (unknown refs are left out)."""
    table = _texts()
    return {r: table[r] for r in refs if r in table}


def _strip(entry: dict[str, Any], *drop: str) -> dict[str, Any]:
    return {k: v for k, v in entry.items() if k not in drop}


def _features(fs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [_strip(f, "text") for f in fs]


@cache
def catalog() -> dict[str, Any]:
    """What the character wizard needs, without the long texts (fetched once, cached)."""
    from app.rules5e import class_rules as rules

    classes = [
        _strip(c, "features", "subclasses", "options")
        | {
            "features": _features(c["features"]),
            "options": {k: _features(v) for k, v in (c.get("options") or {}).items()},
            "subclasses": [
                {"key": s["key"], "name": s["name"], "features": _features(s["features"])}
                for s in c["subclasses"]
            ],
        }
        for c in entries("class").values()
    ]
    species = [
        _strip(s, "traits", "lineages")
        | {
            "traits": [_strip(t, "text") for t in s["traits"]],
            "lineages": [_lineage(lin) for lin in s["lineages"]],
        }
        for s in entries("species").values()
    ]
    feats = [_strip(f, "text") for f in entries("feat").values()]
    return {
        "classes": classes,
        "species": species,
        "backgrounds": list(entries("background").values()),
        "feats": feats,
        "recommended": {
            k: {
                "abilities": v[0],
                "background": "srd-2024_" + v[1],
                "skills": v[2],
                "cantrips": v[3],
                "spells": v[4],
            }
            for k, v in rules.RECOMMENDED.items()
        },
        "xp": rules.XP_TABLE,
        # Names of the items in the starting equipment packs.
        "item_names": {
            key: entries("item")[key]["name"]
            for data in [*entries("class").values(), *entries("background").values()]
            for key, _ in data["equipment"]["A"]
            if key in entries("item")
        },
    }


def _lineage(lin: dict[str, Any]) -> dict[str, Any]:
    """A lineage for the wizard: its notes and the spells it gives, by character level."""
    from app.rules5e import class_rules as rules

    data = rules.LINEAGES.get(lin["key"])
    if data is None:
        return lin
    _, _, cantrips, by_level, notes = data
    spells = [{"level": 1, "name": n} for n in cantrips] + [
        {"level": lv, "name": n} for lv, n in sorted(by_level.items())
    ]
    return lin | {"notes": notes or lin["notes"], "spells": spells}


@cache
def catalog_version() -> str:
    raw = json.dumps(catalog(), sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(raw).hexdigest()[:12]


def summary(kind: Kind, item: dict[str, Any]) -> dict[str, Any]:
    """What a result list shows."""
    if kind == "monster":
        return {
            "key": item["key"],
            "name": item["name"],
            "cr": item["cr"],
            "type": item["type"],
            "size": item["size"],
        }
    if kind == "item":
        return {
            "key": item["key"],
            "name": item["name"],
            "kind": item["kind"],
            "rarity": item["rarity"],
            "attunement": item["requires_attunement"],
            "bases": item["bases"] if len(item.get("bases") or []) > 1 else None,
            "automation": item.get("automation", ""),
        }
    if kind != "spell":
        return {"key": item["key"], "name": item["name"]}
    return {
        "key": item["key"],
        "name": item["name"],
        "level": item["level"],
        "school": item["school"],
        "automation": (item.get("spell") or {}).get("automation", ""),
    }


def search(
    kind: Kind,
    query: str = "",
    limit: int = 60,
    cr: str | None = None,
    level: int | None = None,
    category: str | None = None,
    rarity: str | None = None,
) -> list[dict[str, Any]]:
    q = query.strip().lower()
    found = []
    for item in entries(kind).values():
        if q and q not in item["name"].lower() and q not in str(item.get("type", "")).lower():
            continue
        if kind == "monster" and cr and item["cr"] != cr:
            continue
        if kind == "spell" and level is not None and item["level"] != level:
            continue
        if kind == "item" and category and item["kind"] != category:
            continue
        if kind == "item" and rarity and (item["rarity"] or "mundane") != rarity:
            continue
        found.append(item)
    if kind == "monster":
        found.sort(key=lambda i: (Fraction(i["cr"]), i["name"]))
    elif kind == "item":
        found.sort(key=lambda i: (RARITY.index(i["rarity"]) + 1 if i["rarity"] else 0, i["name"]))
    elif kind == "spell":
        found.sort(key=lambda i: (i["level"], i["name"]))
    else:
        found.sort(key=lambda i: i["name"])
    return [summary(kind, i) for i in found[:limit]]


def get(kind: Kind, key: str) -> dict[str, Any] | None:
    return entries(kind).get(key)
