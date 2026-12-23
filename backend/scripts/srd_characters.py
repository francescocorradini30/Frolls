"""Parse the Open5e SRD 5.2 classes, species, backgrounds, feats and items for Frolls.

Pure functions over the raw Open5e rows (used by import_srd.py and tested on fixtures). The
curated corrections live in app/rules5e/class_rules.py and are baked into the output here, so
the JSON files are right as they are.
"""

import re
from typing import Any

from app.rules5e import class_rules as rules
from app.rules5e.data import SKILLS

PREFIX = "srd-2024_"
ABILITY = {
    "strength": "str",
    "dexterity": "dex",
    "constitution": "con",
    "intelligence": "int",
    "wisdom": "wis",
    "charisma": "cha",
}
SKILL_BY_NAME = {k.replace("_", " "): k for k in SKILLS}
WEAPON_PROPS = {
    "finesse",
    "light",
    "heavy",
    "thrown",
    "two-handed",
    "reach",
    "ammunition",
    "loading",
}
# Healing potions (the SRD gives them as one table; Frolls needs one item each).
POTIONS = {
    "potion-of-healing": ("Potion of Healing", "common", "2d4+2", 50),
    "potion-of-healing-greater": ("Potion of Healing (Greater)", "uncommon", "4d4+4", 150),
    "potion-of-healing-superior": ("Potion of Healing (Superior)", "rare", "8d4+8", 450),
    "potion-of-healing-supreme": ("Potion of Healing (Supreme)", "very rare", "10d4+20", 1350),
}


def short(key: str) -> str:
    return key.removeprefix(PREFIX)


def clean(text: str) -> str:
    # The source splits some words with a stray space ("Ar mor", "Na ture").
    for broken, word in (("Ar mor", "Armor"), ("Na ture", "Nature"), ("Ar rows", "Arrows")):
        text = text.replace(broken, word)
    return text.replace("In sight", "Insight").replace("Ar cane", "Arcane").strip()


def core_traits(desc: str) -> dict[str, str]:
    rows = {}
    for line in clean(desc).splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) == 2 and cells[0] and not cells[0].startswith("-"):
            rows[cells[0]] = cells[1]
    return rows


def skill_choice(text: str) -> dict[str, Any]:
    m = re.match(r"Choose (any )?(\d+)", text)
    count = int(m.group(2)) if m else 2
    if m and m.group(1):
        return {"count": count, "options": list(SKILLS)}
    names = re.split(r",\s*(?:or\s+)?|\s+or\s+", text.split(":", 1)[-1])
    options = [
        SKILL_BY_NAME[n.strip().lower()] for n in names if n.strip().lower() in SKILL_BY_NAME
    ]
    return {"count": count, "options": options}


def armor_training(text: str) -> list[str]:
    t = text.lower()
    return [a for a in ("light", "medium", "heavy") if a in t] + (
        ["shield"] if "shield" in t else []
    )


def weapon_training(text: str) -> str:
    t = text.lower()
    if "finesse or light" in t:
        return "martial_finesse_light"
    if "light property" in t:
        return "martial_light"
    return "martial" if "martial" in t else "simple"


def equipment(text: str, index: dict[str, str]) -> dict[str, Any]:
    """Starting equipment text -> {A: [[key or name, qty]], A_gp, B_gp}."""
    options = dict(re.findall(r"\(([A-C])\)\s*([^;]+)", clean(text)))
    out: dict[str, Any] = {"A": [], "A_gp": 0, "B_gp": 0}
    for letter, body in options.items():
        gold = re.search(r"(\d+)\s*GP", body)
        if letter != "A":
            # Only a gold-only option is offered as B (the Fighter's B kit is skipped).
            if re.fullmatch(r"\s*\d+\s*GP\s*", body.strip().rstrip(".")):
                out["B_gp"] = int(gold.group(1)) if gold else 0
            continue
        out["A_gp"] = int(gold.group(1)) if gold else 0
        for part in re.split(r",\s*(?:and\s+)?", body):
            part = part.strip().removeprefix("and ").strip()
            if not part or re.fullmatch(r"\d+\s*GP", part):
                continue
            m = re.match(r"(\d+)\s+(.*)", part)
            qty, name = (int(m.group(1)), m.group(2)) if m else (1, part)
            # "20 Arrows" is one "Arrows (20)" bundle.
            bundle = index.get(norm(f"{name} {qty}"))
            out["A"].append([bundle, 1] if bundle else [resolve_item(name, index), qty])
    return out


def item_index(items: list[dict]) -> dict[str, str]:
    """Normalized name -> key, with singular forms and "Focus (x)" spellings."""
    index = {}
    for it in items:
        name = re.sub(r"\s*\(\d+ GP\)$", "", it["name"])
        for variant in (name, re.sub(r",\s*", " ", name), re.sub(r"^(.*), (.*)$", r"\2 \1", name)):
            index[norm(variant)] = it["key"]
    return index


def norm(name: str) -> str:
    n = name.lower().replace("(", " ").replace(")", " ").replace(",", " ").replace("'", "'")
    n = re.sub(r"\s+", " ", n).strip()
    return n


def resolve_item(name: str, index: dict[str, str]) -> str:
    """Item key for a starting-equipment name, or the name itself (custom gear)."""
    n = norm(re.sub(r" of your choice| chosen for .*$| \(same as above\)", "", name))
    for cand in (n, n.rstrip("s"), n.removesuffix("es"), re.sub(r" \d+ sheets$", "", n)):
        if cand in index:
            return index[cand]
    if n == "druidic focus quarterstaff":
        n = "druidic focus wooden staff"
    focus = re.match(r"(arcane|druidic) focus (.*)", n)
    if focus:
        for key_name, key in index.items():
            if key_name.startswith(f"{focus.group(1)} focus") and focus.group(2) in key_name:
                return key
    if n.startswith("book"):
        return index.get("book", name)
    if n.startswith("musical instrument"):
        return index.get("musical instrument lute", name)
    if n.startswith("holy symbol"):
        return next((k for kn, k in index.items() if kn.startswith("holy symbol")), name)
    if n.startswith("gaming set"):
        return index.get("gaming set dice", name)
    return name


def table_column(rows: list[dict]) -> list[str]:
    col = [""] * 20
    for r in rows:
        if 1 <= r["level"] <= 20:
            col[r["level"] - 1] = str(r["column_value"])
    return col


# Mistakes of the Open5e rows: levels to correct, features missing from the source.
FEATURE_LEVELS = {"srd-2024_monk_stunning-strike": [5]}
# Texts the source puts under the wrong feature (Circle of the Land: Nature's Ward has
# Nature's Sanctuary's text, which has Natural Recovery's).
FEATURE_TEXTS = {
    "srd-2024_druid_circle-of-the-land_natures-ward": (
        "You are immune to the Poisoned condition, and you have Resistance to a damage type "
        "associated with your current land choice in the Circle Spells feature, as shown in "
        "the table below.\n\n|Land Type|Resistance Type|\n|---|---|\n|Arid|Fire|\n"
        "|Polar|Cold|\n|Temperate|Lightning|\n|Tropical|Poison|"
    ),
    "srd-2024_druid_circle-of-the-land_natures-sanctuary": (
        "As a Magic action, you can expend a use of your Wild Shape and cause spectral trees "
        "and vines to appear in a 15-foot Cube on the ground within 120 feet of yourself. "
        "They last there for 1 minute or until you have the Incapacitated condition or die. "
        "You and your allies have Half Cover while in that area, and your allies gain the "
        "current Resistance of your Nature's Ward while there.\n\nAs a Bonus Action, you "
        "can move the Cube up to 60 feet to ground within 120 feet of yourself."
    ),
}
MISSING_FEATURES = {
    "srd-2024_monk": [
        {
            "key": "srd-2024_monk_deflect-attacks",
            "name": "Deflect Attacks",
            "level": 3,
            "levels": [3],
            "text": (
                "When an attack roll hits you and its damage includes Bludgeoning, Piercing, "
                "or Slashing damage, you can take a Reaction to reduce the attack's total "
                "damage against you. The reduction equals 1d10 plus your Dexterity modifier "
                "and Monk level.\n\nIf you reduce the damage to 0, you can expend 1 Focus "
                "Point to redirect some of the attack's force. If you do so, choose a creature "
                "you can see within 5 feet of yourself if the attack was a melee attack or a "
                "creature you can see within 60 feet of yourself that isn't behind Total Cover "
                "if the attack was a ranged attack. That creature must succeed on a Dexterity "
                "saving throw or take damage equal to two rolls of your Martial Arts die plus "
                "your Dexterity modifier. The damage is the same type dealt by the attack."
            ),
        }
    ],
}


def fix_features(class_key: str, feats: list[dict]) -> list[dict]:
    """The class features with the source's mistakes corrected."""
    out = []
    for f in feats:
        levels = FEATURE_LEVELS.get(f["key"])
        f = {**f, "level": levels[0], "levels": levels} if levels else f
        out.append({**f, "text": FEATURE_TEXTS[f["key"]]} if f["key"] in FEATURE_TEXTS else f)
    have = {f["key"] for f in out}
    out += [f for f in MISSING_FEATURES.get(class_key, []) if f["key"] not in have]
    return sorted(out, key=lambda f: (f["level"], f["name"]))


def features(raw: list[dict]) -> list[dict]:
    out = []
    for f in raw:
        if f["feature_type"] not in ("CLASS_LEVEL_FEATURE", "CLASS_FEATURE_OPTION_LIST"):
            continue
        levels = sorted({g["level"] for g in f["gained_at"]})
        if not levels:
            continue
        out.append(
            {
                "key": f["key"],
                "name": f["name"].replace("Studdied", "Studied"),  # Open5e's typo
                "level": levels[0],
                "levels": levels,
                "text": clean(f["desc"]),
            }
        )
    return sorted(out, key=lambda f: (f["level"], f["name"]))


OPTION_RE = re.compile(r"^###\s*\**(.+?)\**\s*$", re.M)
PREREQ_RE = re.compile(r"^\*Prerequisite:\s*(.+?)\*\s*$", re.M)
LOST_HEADING_RE = re.compile(r"\n\n ([A-Z][\w' ]+)\n\n(?=\*Cost:)")


def options(c: dict) -> dict[str, list[dict]]:
    """Option lists of a class (Eldritch Invocations, Metamagic): list key -> entries with
    key, name, the class level they need, prerequisite and text."""
    out: dict[str, list[dict]] = {}
    cls = short(c["key"])
    for f in c["features"]:
        if f["feature_type"] != "CLASS_FEATURE_OPTION_LIST":
            continue
        list_key = short(f["key"]).removeprefix(cls + "_")
        heads = list(OPTION_RE.finditer(f["desc"]))
        entries = []
        for i, m in enumerate(heads):
            body = f["desc"][m.end() : heads[i + 1].start() if i + 1 < len(heads) else None]
            pre = PREREQ_RE.search(body)
            prereq = pre.group(1).strip() if pre else ""
            body = PREREQ_RE.sub("", body)
            level = re.search(r"Level (\d+)\+", prereq)
            name = m.group(1).strip()
            # An option whose heading lost its "###" in the source (Subtle Spell) sits at
            # the end of the one before: split it off.
            lost = LOST_HEADING_RE.search(body)
            rest = body[lost.end() :] if lost else ""
            body = body[: lost.start()] if lost else body
            for n, text in [(name, body), *([(lost.group(1).strip(), rest)] if lost else [])]:
                entries.append(
                    {
                        "key": f"{c['key']}_{slug(n)}",
                        "name": n,
                        "level": int(level.group(1)) if level and n == name else 1,
                        "prerequisite": prereq if n == name else "",
                        "text": clean(text),
                    }
                )
        out[list_key] = entries
    return out


def parse_class(c: dict, subclasses: list[dict], index: dict[str, str]) -> dict:
    key = short(c["key"])
    core = core_traits(
        next(f["desc"] for f in c["features"] if f["feature_type"] == "CORE_TRAITS_TABLE")
    )
    table = {
        f["name"]: table_column(f["data_for_class_table"])
        for f in c["features"]
        if f["feature_type"] == "CLASS_TABLE_DATA" and f["data_for_class_table"]
    }
    return {
        "key": c["key"],
        "name": c["name"],
        "hit_die": int(c["hit_dice"].lower().lstrip("d")),
        "caster": rules.CASTER.get(key, "none"),
        "spell_ability": rules.SPELL_ABILITY.get(key),
        "saves": rules.SAVES[key],
        "primary": core.get("Primary Ability", ""),
        "skills": skill_choice(core.get("Skill Proficiencies", "")),
        "armor": armor_training(core.get("Armor Training", "")),
        "weapons": weapon_training(core.get("Weapon Proficiencies", "")),
        "tools": core.get("Tool Proficiencies", ""),
        "equipment": equipment(core.get("Starting Equipment", ""), index),
        "table": table,
        "features": fix_features(c["key"], features(c["features"])),
        "options": options(c),
        "subclasses": [
            {
                "key": s["key"],
                "name": s["name"],
                "features": fix_features(s["key"], features(s["features"])),
            }
            for s in sorted(subclasses, key=lambda s: s["name"])
        ],
    }


def parse_species(s: dict) -> dict:
    traits = {t["name"]: t for t in s["traits"]}
    size_text = traits.get("Size", {}).get("desc", "Medium")
    speed = re.search(r"(\d+)", traits.get("Speed", {}).get("desc", "30"))
    key = short(s["key"])
    lineages = [
        {
            "key": k,
            "name": v[1],
            "cantrips": v[2],
            "spells": {str(lv): sp for lv, sp in v[3].items()},
            "notes": v[4],
        }
        for k, v in rules.LINEAGES.items()
        if v[0] == key
    ]
    return {
        "key": s["key"],
        "name": s["name"],
        "sizes": [z for z in ("small", "medium") if z in size_text.lower()],
        "speed": int(speed.group(1)) if speed else 30,
        "traits": [
            {"key": f"{s['key']}_{slug(t['name'])}", "name": t["name"], "text": clean(t["desc"])}
            for t in sorted(s["traits"], key=lambda t: t["order"])
            if t["type"] not in ("SIZE", "SPEED")
        ],
        "lineages": lineages,
    }


def slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def parse_background(b: dict, feats: dict[str, str], index: dict[str, str]) -> dict:
    ben = {x["type"]: x["desc"] for x in b["benefits"]}
    feat_text = ben.get("feat", "")
    feat_name = re.sub(r"\s*\(.*\)", "", feat_text).strip()
    skills = [
        SKILL_BY_NAME[s.strip().lower()]
        for s in re.split(r",| and ", ben.get("skill_proficiency", ""))
        if s.strip().lower() in SKILL_BY_NAME
    ]
    return {
        "key": b["key"],
        "name": b["name"],
        "abilities": [
            ABILITY[a.strip().lower()]
            for a in ben.get("ability_score", "").split(",")
            if a.strip().lower() in ABILITY
        ],
        "feat": feats.get(feat_name.lower(), ""),
        "feat_option": (re.search(r"\((.*)\)", feat_text) or [None, ""])[1],
        "skills": skills,
        "tool": ben.get("tool_proficiency", ""),
        "equipment": equipment(ben.get("equipment", ""), index),
    }


FEAT_CATEGORY = {
    "General": "general",
    "Origin": "origin",
    "Fighting Style": "fighting_style",
    "Epic Boon": "epic_boon",
}


def parse_feat(f: dict) -> dict:
    text = "\n\n".join([f["desc"]] * bool(f["desc"]) + [b["desc"] for b in f["benefits"]])
    return {
        "key": f["key"],
        "name": f["name"],
        "category": FEAT_CATEGORY.get(f["type"], "general"),
        "repeatable": "more than once" in text,
        **feat_prereq(f.get("prerequisite") or ""),
        "prerequisite": f.get("prerequisite") or "",
        "text": clean(text),
    }


ABILITY_WORDS = {
    "Strength": "str", "Dexterity": "dex", "Constitution": "con",
    "Intelligence": "int", "Wisdom": "wis", "Charisma": "cha",
}  # fmt: skip


def feat_prereq(text: str) -> dict:
    """A feat's prerequisite as data: "Level 4+, Strength or Dexterity 13+", "Spellcasting
    Feature"."""
    level = re.search(r"Level (\d+)", text)
    score = re.search(r"((?:\w+ or )*\w+) (\d+)\+", text.replace("Level ", "Level_"))
    abilities = [ABILITY_WORDS.get(w, "") for w in score.group(1).split(" or ")] if score else []
    return {
        "prereq_level": int(level.group(1)) if level else 0,
        "prereq_abilities": abilities if all(abilities) else [],
        "prereq_score": int(score.group(2)) if score else 0,
        "prereq_spellcasting": "Spellcasting" in text or "Pact Magic" in text,
    }


# --- Items ------------------------------------------------------------------------------------
KIND_BY_CATEGORY = {
    "weapon": "weapon",
    "armor": "armor",
    "ammunition": "ammo",
    "potion": "consumable",
    "scroll": "consumable",
    "spellcasting-focus": "focus",
    "tools": "tool",
    "ring": "wondrous",
    "rod": "focus",
    "staff": "focus",
    "wand": "focus",
    "wondrous-item": "wondrous",
}


def weapon_data(w: dict) -> dict:
    props, versatile, mastery = [], "", ""
    rng = long_ = 0
    for p in w.get("properties") or []:
        name = p["property"]["name"].lower()
        detail = p.get("detail") or ""
        span = re.search(r"Range (\d+)/(\d+)", detail)
        if span:
            rng, long_ = int(span.group(1)), int(span.group(2))
        if p["property"].get("type") == "Mastery":
            mastery = p["property"]["name"]
        elif name in WEAPON_PROPS:
            props.append(name.replace("-", "_"))
        elif name == "versatile":
            versatile = detail
    return {
        "category": "simple" if w.get("is_simple") else "martial",
        # Thrown weapons are melee weapons; ammunition weapons are ranged.
        "melee": "ammunition" not in props,
        "damage": w.get("damage_dice") or "1",
        "damage_type": (w.get("damage_type") or {}).get("key", "bludgeoning"),
        "versatile": versatile,
        "properties": props,
        "range_normal": rng or None,
        "range_long": long_ or None,
        "mastery": mastery,
    }


def armor_data(a: dict) -> dict:
    cat = a.get("category") or "light"
    if cat == "shield" or a.get("key", "").endswith("_shield"):
        return {
            "category": "shield",
            "base": 2,
            "dex_cap": 0,
            "str_req": None,
            "stealth_dis": False,
        }
    cap = (
        None
        if a.get("ac_add_dexmod") and a.get("ac_cap_dexmod") is None
        else (a.get("ac_cap_dexmod") or 0)
    )
    if not a.get("ac_add_dexmod"):
        cap = 0
    return {
        "category": cat,
        "base": a.get("ac_base") or 10,
        "dex_cap": cap,
        "str_req": a.get("strength_score_required"),
        "stealth_dis": bool(a.get("grants_stealth_disadvantage")),
    }


def weight(it: dict) -> float:
    try:
        return round(float(it.get("weight") or 0), 2)
    except ValueError:
        return 0.0


def charges(desc: str) -> dict | None:
    m = re.search(r"has (\d+) charges", desc)
    if not m:
        return None
    regain = re.search(r"regains (\d+d\d+(?:\s*\+\s*\d+)?|all|\d+) expended charges", desc)
    value = regain.group(1).replace(" ", "") if regain else ""
    return {
        "max": int(m.group(1)),
        "used": 0,
        "reset": "dawn" if "dawn" in desc else "long",
        "regain": "" if value == "all" else value,
    }


def bonuses(name: str, desc: str, kind: str) -> dict:
    out = {}
    plus = re.search(r"\(\+(\d)\)", name)
    if plus:
        n = int(plus.group(1))
        out = {"bonus_ac": n} if kind in ("armor", "shield") else {"bonus_hit": n, "bonus_dmg": n}
    hit = re.search(r"\+(\d) bonus to attack rolls and damage rolls", desc)
    if hit and not out:
        out = {"bonus_hit": int(hit.group(1)), "bonus_dmg": int(hit.group(1))}
    ac = re.search(r"\+(\d) bonus to Armor Class", desc)
    if ac and "no armor" not in desc[: ac.end() + 60]:
        out["bonus_ac"] = int(ac.group(1))
    if re.search(r"bonus to Armor Class and saving throws", desc) and ac:
        out["bonus_save"] = int(ac.group(1))
    return out


def balanced(name: str) -> str:
    """Open5e's "Holy Symbol, Amulet)" without the stray parenthesis, "Smith's Tools (20 GP)"
    without the cost (it is `cost_gp`)."""
    name = re.sub(r"\s*\(\d+ GP\)$", "", name)
    return name.rstrip(")") if name.count(")") > name.count("(") else name


def base_item(it: dict) -> dict:
    cat = it["category"]["key"]
    kind = KIND_BY_CATEGORY.get(cat, "gear")
    entry: dict[str, Any] = {
        "key": it["key"],
        "name": balanced(it["name"]),
        "kind": kind,
        "category": cat,
        "rarity": None,
        "cost_gp": float(it.get("cost") or 0),
        "weight": weight(it),
        "requires_attunement": False,
        "text": clean(it.get("desc") or ""),
    }
    if it.get("weapon"):
        entry["kind"] = "weapon"
        entry["weapon"] = weapon_data(it["weapon"])
    if it.get("armor"):
        entry["armor"] = armor_data(it["armor"])
        entry["kind"] = "shield" if entry["armor"]["category"] == "shield" else "armor"
    return entry


def magic_item(it: dict) -> dict:
    entry = base_item(it)
    entry["rarity"] = (it.get("rarity") or {}).get("name", "").lower() or None
    entry["requires_attunement"] = bool(it.get("requires_attunement"))
    entry["cost_gp"] = 0.0
    entry |= bonuses(it["name"], it.get("desc") or "", entry["kind"])
    ch = charges(it.get("desc") or "")
    if ch:
        entry["charges"] = ch
    return entry


def collapse(items: list[dict]) -> list[dict]:
    """Variants of one magic item on different bases ("Frost Brand (Glaive)") become one entry
    with `bases` (the base item keys), chosen when the item is added to a sheet."""
    groups: dict[str, list[dict]] = {}
    out = []
    for it in items:
        m = re.match(r"^(.*) \((.*)\)$", it["name"])
        base = (
            (it.get("weapon") or {}).get("key") or (it.get("armor") or {}).get("key") if m else None
        )
        if not m or not base:
            out.append(magic_item(it))
            continue
        name, inside = m.groups()
        if inside.startswith("+"):
            # "Battleaxe (+1)" -> "+1 Weapon" (armor: "+1 Armor").
            word = (
                "Shield" if base.endswith("_shield") else "Armor" if it.get("armor") else "Weapon"
            )
            name = f"{inside} {word}"
        groups.setdefault(name, []).append(it)
    for name, variants in groups.items():
        first = magic_item(variants[0])
        first["key"] = PREFIX + slug(name)
        first["name"] = name
        bases = [(v.get("weapon") or {}).get("key") or v["armor"]["key"] for v in variants]
        if len(set(bases)) > 1:
            first["bases"] = sorted(set(bases))
            first.pop("weapon", None)
            first.pop("armor", None)
            first["weight"] = 0.0
        else:
            first["bases"] = bases[:1]
        out.append(first)
    return out


def potions(items_raw: list[dict]) -> list[dict]:
    text = next((clean(i["desc"]) for i in items_raw if i["name"] == "Potions of Healing"), "")
    out = []
    for key, (name, rarity, formula, cost) in POTIONS.items():
        out.append(
            {
                "key": PREFIX + key,
                "name": name,
                "kind": "consumable",
                "category": "potion",
                "rarity": rarity,
                "cost_gp": float(cost),
                "weight": 0.5,
                "requires_attunement": False,
                "use": {
                    "kind": "heal",
                    "formula": formula,
                    "cost": "bonus",
                    "target": "creature",
                    "consume": True,
                },
                "text": text,
            }
        )
    return out


def parse_items(items_raw: list[dict], magic_raw: list[dict]) -> list[dict]:
    skip = {"Potion of Healing", "Potions of Healing"}
    mundane = [base_item(i) for i in items_raw if i["name"] not in skip]
    out = mundane + potions(items_raw) + collapse(magic_raw)
    weapon_bases(out)
    return sorted(out, key=lambda i: (i["rarity"] is not None, i["name"]))


# Magic weapons whose name doesn't say the kind of weapon they are.
WEAPON_BASES = {
    "Dwarven Thrower": "warhammer",
    "Sun Blade": "longsword",
    "Rod of Lordly Might": "mace",
}


def weapon_bases(items: list[dict]) -> None:
    """`weapon.base` of the magic weapons: the kind of weapon (for Weapon Mastery), from the
    longest base weapon name in their name (staffs are Quarterstaffs). Base weapons are their
    own kind and don't need it."""
    bases = {
        i["name"].lower(): i["key"]
        for i in items
        if i.get("weapon") and not i.get("rarity") and not i.get("bases")
    }
    for i in items:
        w = i.get("weapon")
        if not w or i["key"] in bases.values():
            continue
        name = i["name"].lower()
        found = [n for n in bases if re.search(rf"\b{re.escape(n)}\b", name)]
        if i["name"] in WEAPON_BASES:
            w["base"] = PREFIX + WEAPON_BASES[i["name"]]
        elif found:
            w["base"] = bases[max(found, key=len)]
        elif name.startswith("staff of"):
            w["base"] = PREFIX + "quarterstaff"
