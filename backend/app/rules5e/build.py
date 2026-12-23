"""Character build engine: a built sheet follows from its choices (`sheet.build`).

- `normalize(sheet)` runs on every sheet save: for a built sheet it recomputes level, class
  text, abilities, saves, skills, hit points, speed, spell slots, class resources, automatic
  features and lineage spells from the SRD data, then the inventory (AC, weapon attacks).
  Hand-made sheets (no classes in the build) only get the inventory part.
- `pending(sheet)` lists the choices still to make; `validate(build)` rejects bad ones.
- `quick_build(class, level)` fills every choice with the recommended option.
- `level_up(sheet, class, hp_roll, choices)` adds a level.

All pure: the server wraps them in one captured action.
"""

from __future__ import annotations

import hashlib
import uuid
from dataclasses import dataclass, field
from typing import Any

from app import compendium
from app.i18n import L
from app.rules5e import class_rules as rules
from app.rules5e import defs, forms, inventory, monster_rules
from app.rules5e.data import ABILITIES, ABILITY_NAMES, SKILLS, modifier, proficiency_for_level
from app.rules5e.modifiers import MASTERIES
from app.rules5e.sheet import (
    Build,
    ClassLevel,
    FeatAsk,
    Feature,
    FeatureDef,
    PactSlots,
    Resource,
    Sheet,
    Slot,
    Spell,
    Use,
    ability_bonuses,
    ability_floors,
    item_hp,
    save_proficiencies,
    speed_floor,
)

PREFIX = "srd-2024_"
STANDARD_ARRAY = [15, 14, 13, 12, 10, 8]
POINT_COST = {8: 0, 9: 1, 10: 2, 11: 3, 12: 4, 13: 5, 14: 7, 15: 9}
# Above 15 only when the GM allows it (options `point_buy_max`, `point_buy_points`):
# not SRD, the cost keeps growing (+2, +2, +3).
POINT_COST_HIGH = {**POINT_COST, 16: 11, 17: 13, 18: 16}
# Class features that only announce a choice (handled by `pending`), not shown as cards.
META_FEATURES = ("Ability Score Improvement", "Epic Boon", "Subclass")
FIGHTING_STYLE_AT = {"fighter": 1, "paladin": 2, "ranger": 2}
EXPERTISE_AT = {"rogue": [1, 6], "bard": [2, 9]}


def short(key: str) -> str:
    return key.removeprefix(PREFIX)


def stable_id(prefix: str, key: str) -> str:
    """A short id that stays the same for the same key (features and resources by rule)."""
    return f"{prefix}-{hashlib.sha1(key.encode()).hexdigest()[:16]}"


def entry(kind: str, key: str) -> dict[str, Any] | None:
    """A species, background or feat: the game's own (homebrew) or the SRD's."""
    own = defs.origin(kind, key)
    if own is not None:
        return dict(own)
    return compendium.get(kind, key)  # type: ignore[arg-type]


def feat_entries() -> list[dict[str, Any]]:
    """Every feat: the SRD's, then the game's own."""
    return [*compendium.entries("feat").values(), *(dict(f) for f in defs.origins("feat"))]


def class_data(key: str) -> dict[str, Any] | None:
    """A class with the game's own subclasses after the SRD's."""
    data = compendium.get("class", key)
    own = [dict(s) for s in defs.origins("subclass") if s.get("class") == key]
    if data is None or not own:
        return data
    return data | {"subclasses": [*data["subclasses"], *own]}


def ctx(sheet: Sheet) -> rules.Ctx:
    levels = {short(c.key): c.level for c in sheet.build.classes}
    total = sum(levels.values()) or sheet.level
    return rules.Ctx(
        levels=levels,
        pb=proficiency_for_level(max(1, min(20, total))),
        mods={a: modifier(v) for a, v in sheet.abilities.model_dump().items()},
        subclasses=frozenset(short(c.subclass) for c in sheet.build.classes if c.subclass),
        species=short(sheet.build.species),
        lineage=sheet.build.lineage,
    )


def weapon_training(sheet: Sheet) -> str | None:
    """The first class's weapon training, None for hand-made sheets (trained with all)."""
    if not sheet.build.classes:
        return None
    data = class_data(sheet.build.classes[0].key)
    picked = {k for keys in sheet.build.choices.values() for k in keys}
    for key, training in rules.WEAPON_TRAINING_OPTIONS.items():
        if key in picked:
            return training
    return data["weapons"] if data else None


# --- Choices ------------------------------------------------------------------------------------


@dataclass
class Choice:
    id: str
    kind: str  # "pick" | "abilities" | "asi_or_feat"
    label: str
    level: int
    count: int
    options: list[dict[str, str]] = field(default_factory=list)
    picked: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "kind": self.kind,
            "label": self.label,
            "level": self.level,
            "count": self.count,
            "options": self.options,
            "picked": self.picked,
        }


def _opt(key: str, name: str, hint: str = "") -> dict[str, str]:
    return {"key": key, "name": name, "hint": hint}


def _skill_opts(keys: list[str]) -> list[dict[str, str]]:
    return [_opt(k, skill_label(k), SKILLS[k].upper()) for k in keys]


def skill_label(key: str) -> str:
    """"Sleight of Hand" for "sleight_of_hand"."""
    return " ".join(w if w == "of" else w.capitalize() for w in key.split("_"))


def _feats(category: str, build: Build | None = None, level: int = 99) -> list[dict[str, str]]:
    """Feats of a category; with a build, only those whose prerequisite it meets at this
    level."""
    return [
        _opt(f["key"], f["name"], f.get("prerequisite", ""))
        for f in feat_entries()
        if f["category"] == category and (build is None or meets(f, build, level))
    ]


def _scores_at(build: Build, level: int) -> dict[str, int] | None:
    """Scores before the choices of this level: base, background and earlier Ability Score
    Improvements (None = no scores yet)."""
    if build.base_scores is None:
        return None
    scores = build.base_scores.model_dump()
    for a, n in build.bg_increase.items():
        scores[a] += n
    for cid, picked in build.choices.items():
        parts = cid.split(":")
        if (
            len(parts) == 3 and parts[0] == "asi" and int(parts[2]) < level
            and len(picked) == 2 and all(p in ABILITIES for p in picked)
        ):  # fmt: skip
            for a in picked:
                scores[a] = min(20, scores[a] + 1)
    return scores


def meets(feat: dict[str, Any], build: Build, level: int = 99) -> bool:
    """A feat's prerequisite: character level, a score (one of the abilities at least
    `prereq_score`) and the Spellcasting or Pact Magic feature."""
    total = sum(c.level for c in build.classes)
    if build.classes and int(feat.get("prereq_level") or 0) > total:
        return False
    if feat.get("prereq_spellcasting") and not any(
        (class_data(c.key) or {}).get("spell_ability") for c in build.classes
    ):
        return False
    abilities, need = feat.get("prereq_abilities") or [], int(feat.get("prereq_score") or 0)
    scores = _scores_at(build, level)
    if abilities and need and scores is not None:
        return any(scores.get(a, 0) >= need for a in abilities)
    return True


# The feat an ASI level gives by default: as a pick it means "increase two scores".
ASI_FEAT = PREFIX + "ability-score-improvement"


def _asi_feats(build: Build, level: int = 99) -> list[dict[str, str]]:
    """Feats a character can take instead of the ability increase: general and origin feats,
    and fighting styles when one of its classes has the Fighting Style feature."""
    styled = any(FIGHTING_STYLE_AT.get(short(c.key), 99) <= c.level for c in build.classes)
    feats = [
        *_feats("general", build, level),
        *_feats("origin", build, level),
        *(_feats("fighting_style", build, level) if styled else []),
    ]
    return [f for f in feats if f["key"] != ASI_FEAT]


def asi_state(picked: list[str]) -> str:
    """An ASI choice: "done" (two increases or one feat), "partial" (increases still to pick,
    empty entries included) or "wrong"."""
    entries = [p for p in picked if p]
    if all(p in ABILITIES for p in entries):
        return "done" if len(entries) == 2 and len(picked) == 2 else "partial"
    return "done" if len(picked) == 1 else "wrong"


def _spell_opts(class_name: str, level: int) -> list[dict[str, str]]:
    return [
        _opt(s["key"], s["name"], s["school"])
        for s in compendium.entries("spell").values()
        if s["level"] == level and class_name in s.get("classes", [])
    ]


def _class_options(data: dict[str, Any], rule: rules.ChoiceRule, level: int) -> list[dict]:
    """Options of a class choice: fixed, or the class's option list up to its level."""
    if rule.options:
        return [{"key": o.key, "name": o.name, "hint": o.hint} for o in rule.options]
    entries = (data.get("options") or {}).get(rule.from_list) or []
    return [
        {"key": e["key"], "name": e["name"], "hint": e.get("prerequisite", "")}
        for e in entries
        if e.get("level", 1) <= level
    ]


def _weapon_opts(which: str) -> list[dict[str, str]]:
    """Kinds of weapons for Weapon Mastery (base weapons with a mastery property): "any",
    "melee" or "finesse_light"; the hint is the mastery property."""
    out = []
    for e in compendium.entries("item").values():
        w = e.get("weapon")
        if not w or not w.get("mastery") or e.get("rarity") or e.get("bases"):
            continue
        if which == "melee" and not w.get("melee"):
            continue
        props = w.get("properties") or []
        if which == "finesse_light" and not ("finesse" in props or "light" in props):
            continue
        out.append(_opt(e["key"], e["name"], w["mastery"]))
    return sorted(out, key=lambda o: o["name"])


def mastered(build: Build) -> list[str]:
    """The kinds of weapons the Weapon Mastery choices of a build picked."""
    out: list[str] = []
    for cl in build.classes:
        key = short(cl.key)
        if any(r.weapons for r in rules.CLASS_CHOICES.get(key, [])):
            out += [k for k in build.choices.get(f"{key}:mastery", []) if k not in out]
    return out[:12]


def _count(table: dict[str, list[str]], column: str, level: int) -> int:
    values = table.get(column) or []
    try:
        return int(values[level - 1]) if values and values[level - 1] else 0
    except (ValueError, IndexError):
        return 0


def choices(build: Build) -> list[Choice]:
    """Every choice the build asks for, with what is picked so far."""
    out: list[Choice] = []
    picked = build.choices
    for i, cl in enumerate(build.classes):
        data = class_data(cl.key)
        if data is None:
            continue
        key = short(cl.key)
        if i == 0:
            sk = data["skills"]
            out.append(
                Choice(f"{key}:skills", "pick", L("{name} skills", name=data["name"]), 1,
                       sk["count"],
                       _skill_opts(sk["options"]))
            )  # fmt: skip
        if cl.level >= 3 and data["subclasses"]:
            out.append(
                Choice(f"{key}:subclass", "pick", L("{name} subclass", name=data["name"]), 3, 1,
                       [_opt(s["key"], s["name"]) for s in data["subclasses"]])
            )  # fmt: skip
        style_at = FIGHTING_STYLE_AT.get(key)
        if style_at and cl.level >= style_at:
            out.append(
                Choice(f"{key}:style", "pick", L("Fighting Style"), style_at, 1,
                       _feats("fighting_style"))
            )  # fmt: skip
        for lv in EXPERTISE_AT.get(key, []):
            if cl.level >= lv:
                out.append(
                    Choice(f"{key}:expertise:{lv}", "pick", L("Expertise"), lv, 2,
                           _expertise_opts(build, f"{key}:expertise:{lv}", list(SKILLS)))
                )  # fmt: skip
        for rule in rules.CLASS_CHOICES.get(key, []):
            if cl.level < rule.level or (rule.subclass and short(cl.subclass) != rule.subclass):
                continue
            if rule.proficiency:
                out.append(
                    Choice(f"{key}:{rule.id}", "pick", L(rule.label), rule.level, rule.count,
                           _skill_opts(list(rule.skills)))
                )  # fmt: skip
                continue
            if rule.skills:
                out.append(
                    Choice(f"{key}:expertise:{rule.level}", "pick", L(rule.label), rule.level, 1,
                           _expertise_opts(build, f"{key}:expertise:{rule.level}",
                                           list(rule.skills)))
                )  # fmt: skip
                continue
            count = (
                rules.step(cl.level, rule.counts)
                if rule.counts
                else _count(data["table"], rule.count_column, cl.level) or rule.count
            )
            opts = (
                _weapon_opts(rule.weapons)
                if rule.weapons
                else [
                    _opt(o["key"], o["name"], o["hint"])
                    for o in _class_options(data, rule, cl.level)
                ]
            )
            out.append(Choice(f"{key}:{rule.id}", "pick", L(rule.label), rule.level, count, opts))
        for lv in rules.asi_levels(key):
            if cl.level >= lv:
                out.append(
                    Choice(f"asi:{key}:{lv}", "asi_or_feat", L("Ability Score Improvement or feat"),
                           lv, 2, _asi_feats(build, lv))
                )  # fmt: skip
        if cl.level >= 19:
            out.append(
                Choice(f"{key}:boon", "pick", L("Epic Boon"), 19, 1, _feats("epic_boon", build, 19))
            )
        cantrips = _count(data["table"], "Cantrips", cl.level)
        everything = {k for keys in picked.values() for k in keys}
        cantrips += len(everything & rules.EXTRA_CANTRIP_OPTIONS) if cantrips else 0
        if cantrips:
            out.append(
                Choice(f"{key}:cantrips", "pick", L("{name} cantrips", name=data["name"]), 1,
                       cantrips,
                       _spell_opts(data["name"], 0))
            )  # fmt: skip
        prepared = _count(data["table"], "Prepared Spells", cl.level)
        if prepared:
            top = max((int(lv) for lv in rules.slots({key: cl.level})), default=1)
            if data["caster"] == "pact":
                top = (rules.pact(cl.level) or (1, 1))[1]
            options = [o for lv in range(1, top + 1) for o in _spell_opts(data["name"], lv)]
            out.append(
                Choice(f"{key}:spells", "pick", L("{name} prepared spells", name=data["name"]),
                       1, prepared,
                       options)
            )  # fmt: skip
    species = entry("species", build.species) if build.species else None
    if species and species["lineages"]:
        out.append(
            Choice("species:lineage", "pick", L("{name} lineage", name=species["name"]), 1, 1,
                   [_opt(lin["key"], lin["name"], lin["notes"]) for lin in species["lineages"]])
        )  # fmt: skip
    if species and short(species["key"]) == "human":
        out.append(Choice("human:skill", "pick", L("Skillful"), 1, 1, _skill_opts(list(SKILLS))))
        out.append(
            Choice("human:feat", "pick", L("Versatile: origin feat"), 1, 1, _feats("origin"))
        )
    out += [c for _, _, c in _feat_increases(build)]
    feat_asks = [(a, c) for _, _, a, c in _feat_asks(build) if c is not None]
    out += [c for _, c in feat_asks]
    for c in out:
        c.picked = list(picked.get(c.id, []))
        if c.id == "species:lineage" and build.lineage:
            c.picked = [build.lineage]
        if c.kind == "pick" and c.id.endswith(":subclass"):
            cls = next(x for x in build.classes if short(x.key) == c.id.split(":")[0])
            c.picked = [cls.subclass] if cls.subclass else c.picked
    _drop_known(build, out, {c.id for a, c in feat_asks if a.kind == "skills"},
                {c.id for a, c in feat_asks if a.kind == "spells"})
    return out


def _drop_known(
    build: Build, out: list[Choice], feat_skills: set[str], feat_spells: set[str]
) -> None:
    """Options the character already has from elsewhere leave a choice: skills from the
    background or another choice, spells always prepared or picked in another choice (Magic
    Initiate's cantrips next to the class's). What a choice already picked stays."""
    skill_ids = {
        c.id for c in out
        if c.id.endswith(":skills") or c.id == "human:skill" or c.id in feat_skills
        or (c.kind == "pick" and c.options and all(o["key"] in SKILLS for o in c.options)
            and ":expertise:" not in c.id)
    }  # fmt: skip
    spell_ids = {c.id for c in out if _class_spells(build, c.id) or c.id in feat_spells}
    background = entry("background", build.background) if build.background else None
    level = sum(cl.level for cl in build.classes) or 1
    feats = {_feat_spell_id(origin, ref) for _, origin, _, ref, _ in _feat_spells(build)}
    always = {s.ref for s in _auto_spells(Sheet(build=build), level) if s.id not in feats}
    for ids, base in ((skill_ids, set((background or {}).get("skills") or [])),
                      (spell_ids, always)):  # fmt: skip
        for c in out:
            if c.id not in ids:
                continue
            known = base | {k for o in out if o.id in ids and o.id != c.id for k in o.picked}
            c.options = [o for o in c.options if o["key"] not in known or o["key"] in c.picked]


def pending(build: Build) -> list[dict[str, Any]]:
    """The choices not made yet (or made only in part)."""
    out = [
        c.as_dict()
        for c in choices(build)
        if (asi_state(c.picked) != "done" if c.kind == "asi_or_feat" else len(c.picked) < c.count)
    ]
    if build.background and not build.bg_increase:
        out.append(Choice("background:increase", "abilities", L("Background ability increase"),
                          1, 3).as_dict())  # fmt: skip
    if build.base_scores is None:
        out.append(Choice("abilities", "abilities", L("Ability scores"), 1, 6).as_dict())
    return out


def validate(build: Build, buy: tuple[int, int] = (15, 27)) -> list[dict[str, str]]:
    """`buy` = the point buy's highest score and budget (the game's options)."""
    """Errors in the choices: unknown keys, too many picks, wrong ability increases."""
    errors: list[dict[str, str]] = []
    for cl in build.classes:
        if class_data(cl.key) is None:
            errors.append({"choice_id": "class", "message": L("unknown class {key}", key=cl.key)})
    if len({c.key for c in build.classes}) != len(build.classes):
        errors.append({"choice_id": "class", "message": L("a class can appear only once")})
    if sum(c.level for c in build.classes) > 20:
        errors.append({"choice_id": "class", "message": L("the total level is at most 20")})
    if build.species and entry("species", build.species) is None:
        errors.append({"choice_id": "species", "message": L("unknown species")})
    background = entry("background", build.background) if build.background else None
    if build.background and background is None:
        errors.append({"choice_id": "background", "message": L("unknown background")})
    if background and build.bg_increase:
        values = sorted(build.bg_increase.values())
        if values not in ([1, 2], [1, 1, 1]) or not set(build.bg_increase) <= set(
            background["abilities"]
        ):
            errors.append(
                {"choice_id": "background:increase",
                 "message": L("+2 and +1, or +1 three times, to the background's abilities")}
            )  # fmt: skip
    if build.base_scores is not None and build.method == "buy":
        scores = list(build.base_scores.model_dump().values())
        top, budget = buy
        if (
            any(not 8 <= v <= top for v in scores)
            or sum(POINT_COST_HIGH[v] for v in scores) > budget
        ):
            text = L("point buy: {budget} points, 8 to {top}", budget=budget, top=top)
            errors.append({"choice_id": "abilities", "message": text})
    if build.base_scores is not None and build.method == "array":
        if sorted(build.base_scores.model_dump().values(), reverse=True) != STANDARD_ARRAY:
            errors.append({"choice_id": "abilities", "message": L("use each standard value once")})
    for c in choices(build):
        keys = {o["key"] for o in c.options}
        if c.kind == "asi_or_feat":
            state = asi_state(c.picked)
            if state == "wrong" or (
                state == "done" and len(c.picked) == 1 and c.picked[0] not in keys
            ):
                text = L("two ability increases or one feat")
                errors.append({"choice_id": c.id, "message": text})
            continue
        if len(c.picked) > c.count:
            errors.append({"choice_id": c.id, "message": L("pick at most {n}", n=c.count)})
        if any(p not in keys for p in c.picked):
            errors.append({"choice_id": c.id, "message": L("not an option here")})
    # A feat taken more than once (Magic Initiate): a different spell list each time.
    lists: dict[str, set[str]] = {}
    for key, origin, ask, _ in _feat_asks(build):
        value = _ask_value(build, key, origin, ask)
        if ask.kind == "spell_list" and value:
            if value in lists.setdefault(key, set()):
                errors.append({"choice_id": f"{origin}:{ask.id}",
                               "message": L("a different spell list each time")})  # fmt: skip
            lists[key].add(value)
    return errors


# --- Normalize ----------------------------------------------------------------------------------


def ability_parts(sheet: Sheet) -> dict[str, dict[str, int | None]] | None:
    """Each score of a built sheet and where it comes from, in the order the rules add them:
    base, background, Ability Score Improvements (up to 20), feats (up to their maximum),
    items (up to 20, or the score they set), then the customization (a bonus, or a score
    that replaces everything)."""
    build = sheet.build
    if build.base_scores is None:
        return None
    base = build.base_scores.model_dump()
    asi = dict.fromkeys(ABILITIES, 0)
    for cid, picked in sorted(build.choices.items()):
        if (
            cid.count(":") == 2
            and cid.startswith("asi:")
            and len(picked) == 2
            and all(p in ABILITIES for p in picked)
        ):
            for a in picked:
                asi[a] += 1
    feats: list[tuple[str, int, int]] = []
    for key, _, choice in _feat_increases(build):
        inc = feature_def(key).ability_increase
        assert inc is not None
        options = [o["key"] for o in choice.options]
        picked = [a for a in build.choices.get(choice.id, []) if a in options]
        target = picked[0] if picked else options[0] if len(options) == 1 else None
        if target:
            feats.append((target, inc.amount, inc.max))
    bonuses, floors = ability_bonuses(sheet), ability_floors(sheet)
    out: dict[str, dict[str, int | None]] = {}
    for a in ABILITIES:
        score = min(20, base[a] + build.bg_increase.get(a, 0) + asi[a])
        before_feats = score
        for target, amount, top in feats:
            if target == a:
                score = max(score, min(top, score + amount))
        feat = score - before_feats
        before_items = score
        if bonuses.get(a):
            score = max(score, min(20, score + bonuses[a]))
        items = score - before_items
        before_set = score
        score = max(score, floors.get(a, 0))
        misc = build.ability_bonus.get(a, 0)
        score = max(1, min(30, score + misc))
        override = build.ability_override.get(a)
        out[a] = {
            "base": base[a],
            "background": build.bg_increase.get(a, 0),
            "asi": asi[a],
            "feats": feat,
            "items": items,
            "set": floors.get(a) if floors.get(a, 0) > before_set else None,
            "misc": misc,
            "override": override,
            "total": override if override is not None else score,
        }
    return out


def _skills(build: Build) -> dict[str, int]:
    out: dict[str, int] = {}
    background = entry("background", build.background) if build.background else None
    picks = list(background["skills"]) if background else []
    for cid, keys in build.choices.items():
        if cid.endswith(":skills") or cid in ("human:skill", "custom:skills"):
            picks += keys
    for _, _, ask, choice in _feat_asks(build):
        if ask.kind == "skills" and choice is not None:
            picks += build.choices.get(choice.id, [])
    for k in picks:
        if k in SKILLS:
            out[k] = 1
    # Expertise only doubles a skill the character is already proficient in.
    for cid, keys in build.choices.items():
        if ":expertise:" in cid:
            for k in keys:
                if out.get(k):
                    out[k] = 2
    return out


def _expertise_opts(build: Build, cid: str, skills: list[str]) -> list[dict[str, str]]:
    """Expertise options: skills the character is proficient in, not already doubled by
    another Expertise choice."""
    proficient = _skills(build)
    others = {
        s for k, v in build.choices.items() if ":expertise:" in k and k != cid for s in v
    }
    return _skill_opts([s for s in skills if proficient.get(s) and s not in others])


def _feat_origins(build: Build) -> list[tuple[str, str, str]]:
    """(feat key, source, origin) of every feat the build gives; the origin (the choice id,
    or "background") names the feat's own choices ("<origin>:ability")."""
    out: list[tuple[str, str, str]] = []
    background = entry("background", build.background) if build.background else None
    if background and background["feat"]:
        out.append((background["feat"], "background", "background"))
    for cid, keys in build.choices.items():
        if cid.endswith(":style") or cid.endswith(":boon") or cid == "human:feat":
            out += [(k, "feat", cid) for k in keys]
        elif (
            cid.count(":") == 2
            and cid.startswith("asi:")
            and len(keys) == 1
            and keys[0] not in ABILITIES
        ):
            out.append((keys[0], "feat", cid))
    return out


def _feat_keys(build: Build) -> list[tuple[str, str]]:
    """(feat key, source) of every feat the build gives."""
    return [(key, source) for key, source, _ in _feat_origins(build)]


def _origin_level(origin: str) -> int:
    """The level of the choice that gave a feat."""
    parts = origin.split(":")
    return 19 if origin.endswith(":boon") else int(parts[2]) if origin.startswith("asi:") else 1


def _feat_name(key: str) -> str:
    return (entry("feat", key) or {}).get("name") or feature_def(key).name or key


def _caster_classes() -> list[str]:
    return [c["name"] for c in compendium.entries("class").values() if c.get("spell_ability")]


def _fixed_list(build: Build, origin: str, ask: FeatAsk) -> str:
    """The spell list a background's feat option sets (Acolyte: Magic Initiate, Cleric)."""
    if origin != "background" or ask.kind != "spell_list":
        return ""
    background = entry("background", build.background) if build.background else None
    option = (background or {}).get("feat_option") or ""
    return option if option in (ask.options or _caster_classes()) else ""


def _ask_value(build: Build, key: str, origin: str, ask: FeatAsk) -> str:
    """The single value picked for a feat's spell list or ability ("" = not yet)."""
    fixed = _fixed_list(build, origin, ask)
    if fixed:
        return fixed
    picked = build.choices.get(f"{origin}:{ask.id}", [])
    return picked[0] if picked else ""


def _feat_asks(build: Build) -> list[tuple[str, str, FeatAsk, Choice | None]]:
    """(feat key, origin, ask, its choice) of every choice the build's feats ask for; the
    choice is None when a background's feat option already makes it. Spells wait for the
    spell list they come from."""
    out: list[tuple[str, str, FeatAsk, Choice | None]] = []
    for key, _, origin in _feat_origins(build):
        fd = feature_def(key)
        if not fd.asks:
            continue
        level = _origin_level(origin)
        values = {a.id: _ask_value(build, key, origin, a) for a in fd.asks}
        for ask in fd.asks:
            if _fixed_list(build, origin, ask):
                out.append((key, origin, ask, None))
                continue
            if ask.kind == "spell_list":
                opts = [_opt(n, n) for n in ask.options or _caster_classes()]
            elif ask.kind == "skills":
                opts = _skill_opts([s for s in ask.options or SKILLS if s in SKILLS])
            elif ask.kind == "ability":
                opts = [
                    _opt(a, ABILITY_NAMES[a]) for a in ask.options or ABILITIES if a in ABILITIES
                ]
            else:
                classes = [values.get(ask.list_from, "")] if ask.list_from else ask.options
                if not any(classes):
                    continue
                found = {o["key"]: o for c in classes if c for o in _spell_opts(c, ask.level)}
                opts = list(found.values())
            label = L("{feat}: {what}", feat=_feat_name(key), what=L(ask.label or ask.id))
            out.append((key, origin, ask, Choice(f"{origin}:{ask.id}", "pick", label, level,
                                                 ask.count, opts)))  # fmt: skip
    return out


def _feat_spells(build: Build) -> list[tuple[str, str, FeatAsk, str, str]]:
    """(feat key, origin, ask, spell key, spellcasting ability) of every spell picked for a
    feat."""
    out = []
    asks = _feat_asks(build)
    for key, origin, ask, choice in asks:
        if ask.kind != "spells" or choice is None:
            continue
        ability = next(
            (_ask_value(build, k, o, a) for k, o, a, _ in asks
             if o == origin and k == key and a.kind == "ability"),
            "",
        )  # fmt: skip
        allowed = {o["key"] for o in choice.options}
        for spell in build.choices.get(choice.id, []):
            if spell in allowed:
                out.append((key, origin, ask, spell, ability))
    return out


def _feat_increases(build: Build) -> list[tuple[str, str, Choice]]:
    """(feat key, origin, its ability choice) of every feat that raises a score."""
    out = []
    for key, _, origin in _feat_origins(build):
        inc = feature_def(key).ability_increase
        if inc is None:
            continue
        name = _feat_name(key)
        level = _origin_level(origin)
        options = [_opt(a, ABILITY_NAMES[a]) for a in (inc.abilities or ABILITIES)]
        out.append(
            (key, origin, Choice(f"{origin}:ability", "pick",
                                 L("{feat}: ability score increase", feat=name),
                                 level, 1, options))
        )  # fmt: skip
    return out


def srd_feature(key: str) -> FeatureDef:
    """What the class rules say a feature does (name and text left to the compendium)."""
    use = rules.FEATURE_USES.get(short(key))
    passive = rules.FEATURE_PASSIVES.get(short(key)) or monster_rules.TRAITS.get(key)
    return FeatureDef.model_validate(
        {
            "use": use[0] if use else None,
            "resource": use[1] if use else "",
            "passive": passive,
            "extras": [
                {"name": name, "use": use_, "resource": resource}
                for name, use_, resource in rules.FEATURE_EXTRAS.get(short(key), [])
            ],
            "ability_increase": rules.FEAT_INCREASES.get(short(key)),
            "asks": rules.FEAT_ASKS.get(short(key), []),
        }
    )


def feature_def(key: str) -> FeatureDef:
    """The game's definition of a feature: the GM's version, or the class rules'."""
    data = defs.feature(key)
    return FeatureDef.model_validate(data) if data is not None else srd_feature(key)


def _feature_cards(key: str, name: str, source: str, level: int, fd: FeatureDef) -> list[Feature]:
    """A feature's cards on a sheet: the feature, then one per extra use."""

    def card(id_key: str, title: str, use: Use | None, resource: str) -> Feature:
        return Feature(
            id=stable_id("f", id_key),
            ref=key,
            name=title,
            source=source,  # type: ignore[arg-type]
            level=level,
            auto=True,
            use=use,
            resource_id=stable_id("r", resource) if use and resource else None,
            cost=use.cost if use else "passive",
        )

    first = card(key, fd.name or name, fd.use, fd.resource or (OWN_USES + key if fd.uses else ""))
    first.passive = fd.passive
    if key.startswith("hb-"):
        # A new feature has no compendium text: the card carries it.
        first.text = fd.text[:4000]
    extras = [card(f"{key}:{x.name}", x.name, x.use, x.resource) for x in fd.extras]
    return [first, *extras]


# Source of the resource of a feature's own uses (`FeatureDef.uses`): this + the feature key.
OWN_USES = "feature:"


def feature_name(key: str) -> str | None:
    """A feature's name in this game (None = no such feature)."""
    data = defs.feature(key)
    if data is not None:
        return str(data.get("name") or "") or (compendium.features().get(key) or {}).get(
            "name", "Feature"
        )
    f = compendium.features().get(key)
    return f["name"] if f else None


def _granted(sheet: Sheet) -> Sheet:
    """The features the GM gave (`Sheet.granted`) as cards, and the resources of the features
    with their own uses; the uses spent stay."""
    cards: list[Feature] = []
    for key in dict.fromkeys(sheet.granted):
        name = feature_name(key)
        if name is not None:
            cards += _feature_cards(key, name, "granted", 0, feature_def(key))
    features = [f for f in sheet.features if f.source != "granted"] + cards
    used = {r.source: r.used for r in sheet.resources if r.source.startswith(OWN_USES)}
    resources = [r for r in sheet.resources if not r.source.startswith(OWN_USES)]
    for ref in dict.fromkeys(f.ref for f in features if f.ref and f.auto):
        fd = feature_def(ref)
        if not fd.uses:
            continue
        source = OWN_USES + ref
        resources.append(
            Resource(id=stable_id("r", source), name=(fd.name or feature_name(ref) or ref)[:120],
                     max=fd.uses, used=min(fd.uses, used.get(source, 0)), reset=fd.uses_reset,
                     source=source[:80])
        )  # fmt: skip
    if features == sheet.features and resources == sheet.resources:
        return sheet
    return sheet.model_copy(update={"features": features[:150], "resources": resources[:50]})


def _auto_features(sheet: Sheet) -> list[Feature]:
    build = sheet.build
    feats: list[Feature] = []

    def add(key: str, name: str, source: str, level: int) -> None:
        feats.extend(_feature_cards(key, name, source, level, feature_def(key)))

    for cl in build.classes:
        data = class_data(cl.key)
        if data is None:
            continue
        for f in data["features"]:
            if f["level"] <= cl.level and not any(m in f["name"] for m in META_FEATURES):
                add(f["key"], f["name"], "class", f["level"])
        sub = next((s for s in data["subclasses"] if s["key"] == cl.subclass), None)
        for f in sub["features"] if sub else []:
            if f["level"] <= cl.level:
                add(f["key"], f["name"], "subclass", f["level"])
        # Options picked in the class's own choices (Divine Order, invocations).
        for rule in rules.CLASS_CHOICES.get(short(cl.key), []):
            if rule.skills or cl.level < rule.level:
                continue
            if rule.subclass and short(cl.subclass) != rule.subclass:
                continue
            names = {o["key"]: o["name"] for o in _class_options(data, rule, 20)}
            for k in build.choices.get(f"{short(cl.key)}:{rule.id}", []):
                if k in names:
                    add(k, names[k], "class", rule.level)
    species = entry("species", build.species) if build.species else None
    for t in species["traits"] if species else []:
        add(t["key"], t["name"], "species", 0)
    for key, source in _feat_keys(build):
        feat = entry("feat", key)
        if feat:
            add(key, feat["name"], source, 0)
    return feats


def _spell_from(entry: dict[str, Any], source: str, always: bool) -> Spell:
    data = dict(entry["spell"])
    data.update(
        id=stable_id("s", f"{source}:{entry['key']}") if always else str(uuid.uuid4()),
        ref=entry["key"],
        source=source,
        auto=always,
        always_prepared=always,
        prepared=True,
    )
    return Spell.model_validate(data)


def spell_entry(key: str) -> dict[str, Any] | None:
    """A compendium spell with the game's definition, if the GM edited it."""
    entry = compendium.get("spell", key)
    data = defs.spell(key)
    if entry is None or data is None:
        return entry
    return entry | {"name": data.get("name", entry["name"]), "level": data.get("level", 0),
                    "spell": dict(data)}  # fmt: skip


def on_spell_list(sheet: Sheet, ref: str) -> bool:
    """Whether a spell is on the list of one of the character's classes, or among its own
    spells (what reading a Spell Scroll takes). True when that can't be told: a hand-made
    sheet, a homebrew spell."""
    entry = spell_entry(ref)
    lists = (entry or {}).get("classes") or []
    if not sheet.build.classes or not lists:
        return True
    names = {str((class_data(c.key) or {}).get("name")) for c in sheet.build.classes}
    return bool(names & set(lists)) or any(s.ref == ref and not s.item for s in sheet.spells)


def expand_spells(spells: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The spells of a compendium monster, stored as references (`ref`, `per_day`…), with
    the game's definition of each; those not in the compendium are dropped."""
    out = []
    for s in spells:
        entry = spell_entry(s.get("ref") or "")
        if entry is not None and "spell" in entry:
            out.append({**entry["spell"], **s})
    return out


def _spell_by_name(name: str) -> dict[str, Any] | None:
    entry = next((s for s in compendium.entries("spell").values() if s["name"] == name), None)
    return spell_entry(entry["key"]) if entry else None


def _auto_spells(sheet: Sheet, level: int) -> list[Spell]:
    """Spells the character always has: from its lineage, its classes and subclasses."""
    out = []
    lineage = rules.LINEAGES.get(sheet.build.lineage)
    if lineage is not None:
        _, _, cantrips, by_level, _ = lineage
        names = list(cantrips) + [n for lv, n in by_level.items() if level >= lv]
        for name in names:
            entry = _spell_by_name(name)
            if entry:
                out.append(_spell_from(entry, sheet.build.lineage, True))
    # The game's own species (by character level) and subclasses (by class level).
    own = [(defs.origin("species", sheet.build.species), level)]
    own += [(defs.origin("subclass", cl.subclass), cl.level) for cl in sheet.build.classes]
    for data, at in own:
        for row in (data or {}).get("spells") or []:
            for key in row["spells"] if at >= row["level"] else []:
                found = spell_entry(key)
                if found and all(s.ref != key for s in out):
                    out.append(_spell_from(found, str(data["key"]), True))  # type: ignore[index]
    picked = [short(k) for keys in sheet.build.choices.values() for k in keys]
    for cl in sheet.build.classes:
        # Class, subclass and options picked (Circle of the Land: the land).
        for key in (short(cl.key), short(cl.subclass), *picked):
            cls, by_level = rules.ALWAYS_SPELLS.get(key, ("", {}))
            if cls != short(cl.key):
                continue
            for lv, names in by_level.items():
                for name in names if cl.level >= lv else []:
                    entry = _spell_by_name(name)
                    if entry and all(s.ref != entry["key"] for s in out):
                        out.append(_spell_from(entry, key, True))
    # Feats' spells (Magic Initiate), with the feat's spellcasting ability.
    for key, origin, _, ref, ability in _feat_spells(sheet.build):
        found = spell_entry(ref)
        if found is None or "spell" not in found:
            continue
        spell = _spell_from(found, key, True)
        out.append(
            spell.model_copy(update={"id": _feat_spell_id(origin, ref),
                                     "casting_ability": ability or None})
        )  # fmt: skip
    return out


def _feat_spell_id(origin: str, ref: str) -> str:
    return stable_id("s", f"feat:{origin}:{ref}")


def _feat_casts(build: Build) -> tuple[list[Resource], list[Feature]]:
    """A feat's spells cast once without a slot (Magic Initiate): a resource back after a
    Long Rest and a feature that casts the spell; `used` = the resources before."""
    resources: list[Resource] = []
    cards: list[Feature] = []
    for key, origin, ask, ref, _ in _feat_spells(build):
        found = spell_entry(ref)
        if not ask.free or found is None or "spell" not in found:
            continue
        source = f"feat:{origin}:{short(ref)}"[:80]
        name = f"{_feat_name(key)}: {found['name']}"[:120]
        timing = found["spell"].get("casting_time")
        cost = {"bonus": "bonus", "reaction": "reaction"}.get(timing, "action")
        resources.append(
            Resource(id=stable_id("r", source), name=name, max=1, used=0, reset="long",
                     source=source)
        )  # fmt: skip
        use = Use.model_validate({"kind": "spell", "spell": _feat_spell_id(origin, ref),
                                  "cost": cost})  # fmt: skip
        cards.append(
            Feature(id=stable_id("f", source), ref=key, name=name, source="feat", level=0,
                    auto=True, use=use, resource_id=stable_id("r", source), cost=cost)
        )  # fmt: skip
    return resources, cards


def _class_spells(build: Build, cid: str) -> bool:
    """A class's cantrips or prepared spells choice ("wizard:spells"; not a feat's)."""
    parts = cid.split(":")
    classes = {short(c.key) for c in build.classes}
    return len(parts) == 2 and parts[0] in classes and parts[1] in ("cantrips", "spells")


def _chosen_spells(sheet: Sheet) -> list[Spell]:
    """Spells picked in the build that are not on the sheet yet (added once; afterwards the
    player manages them in the Spells tab)."""
    have = {s.ref for s in sheet.spells if s.ref}
    out = []
    for cid, keys in sheet.build.choices.items():
        if _class_spells(sheet.build, cid):
            for k in keys:
                entry = spell_entry(k)
                if entry and k not in have:
                    out.append(_spell_from(entry, short(cid.split(":")[0]), False))
                    have.add(k)
    return out


def _built(sheet: Sheet) -> Sheet:
    build = sheet.build
    data = sheet.model_dump()
    # Scores are computed again from the choices at every save, so item bonuses (Belt of
    # Dwarvenkind: +2) never add up; a sheet without scores yet keeps its own, raised by
    # the items that set a score (Gauntlets of Ogre Power).
    parts = ability_parts(sheet)
    if parts:
        data["abilities"] = {a: p["total"] for a, p in parts.items()}
    else:
        for ability, score in ability_floors(sheet).items():
            data["abilities"][ability] = max(data["abilities"][ability], score)
    sheet = Sheet.model_validate(data)
    c = ctx(sheet)
    first = class_data(build.classes[0].key) or {}
    names = []
    for cl in build.classes:
        cd = class_data(cl.key)
        names.append(f"{cd['name'] if cd else short(cl.key).title()} {cl.level}")
    species = entry("species", build.species) if build.species else None
    background = entry("background", build.background) if build.background else None
    level = min(20, c.level)
    lineage = rules.LINEAGES.get(build.lineage)

    data["level"] = level
    data["classes"] = " / ".join(names)
    data["species"] = (
        f"{species['name']} ({lineage[1]})" if species and lineage else species["name"]
    ) if species else data["species"]  # fmt: skip
    data["background"] = background["name"] if background else data["background"]
    data["save_proficiencies"] = list(first.get("saves") or data["save_proficiencies"])
    data["skills"] = _skills(build) or data["skills"]
    data["masteries"] = mastered(build)

    # Hit points: the first class's die at level 1, then the rolls (or the averages).
    die = int(first.get("hit_die") or 8)
    con = modifier(sheet.abilities.con)
    rolls = list(build.hp_rolls[: level - 1])
    dice: list[int] = []
    for cl in build.classes:
        cd = class_data(cl.key)
        dice += [int(cd["hit_die"]) if cd else 8] * cl.level
    rolls += [d // 2 + 1 for d in dice[1 + len(rolls) : level]]
    hp_max = max(
        1,
        die
        + sum(rolls)
        + con * level
        + rules.hp_bonus(c)
        + sheet.overrides.hp_max_bonus
        + sheet.hp.bonus
        + item_hp(sheet.model_copy(update={"level": level})),
    )
    data["hp"]["max"] = hp_max
    data["hp"]["current"] = min(data["hp"]["current"], hp_max)
    data["hit_dice"]["die"] = die if die in (6, 8, 10, 12) else 8
    data["hit_dice"]["spent"] = min(data["hit_dice"]["spent"], level)

    # Speed: species (or lineage) speed, class bonuses, heavy armor without the Strength.
    armor, shield = inventory.worn_armor(sheet)
    armor_cat = armor.armor.category if armor and armor.armor else None
    speed = rules.LINEAGE_SPEED.get(build.lineage) or (species["speed"] if species else 30)
    speed += rules.speed_bonus(c, armor_cat, shield is not None)
    if armor and armor.armor and armor.armor.str_req and sheet.abilities.str < armor.armor.str_req:
        speed -= 10
    # Boots of Striding and Springing: at least 30 feet.
    speed = max(speed, speed_floor(sheet))
    data["speed"] = sheet.overrides.speed if sheet.overrides.speed is not None else max(0, speed)
    if species and species["sizes"] and data["size"] not in species["sizes"]:
        data["size"] = species["sizes"][-1]
    resist = rules.LINEAGE_RESISTANCE.get(build.lineage)
    if resist and resist not in data["resistances"]:
        data["resistances"] = [*data["resistances"], resist]

    # Spellcasting: first caster class's ability, slot maximums, Pact Magic.
    caster = next(
        (class_data(cl.key) for cl in build.classes
         if (class_data(cl.key) or {}).get("spell_ability")),
        None,
    )  # fmt: skip
    if caster:
        data["spellcasting"]["ability"] = caster["spell_ability"]
    slots = rules.slots(c.levels)
    old = data["spellcasting"]["slots"]
    data["spellcasting"]["slots"] = {
        lv: Slot(max=n, used=min(n, (old.get(lv) or {}).get("used", 0))).model_dump()
        for lv, n in slots.items()
    }
    pact = rules.pact(c.lv("warlock"))
    if pact:
        used = (data["spellcasting"].get("pact") or {}).get("used", 0)
        data["spellcasting"]["pact"] = PactSlots(
            level=pact[1], max=pact[0], used=min(used, pact[0])
        ).model_dump()
    else:
        data["spellcasting"]["pact"] = None

    # Resources: the rules' ones follow the levels; hand-made ones stay.
    have = {r["source"]: r for r in data["resources"] if r.get("source")}
    resources = [r for r in data["resources"] if not r.get("source")]
    for key, (name, mx, reset, short_regain) in rules.resources(c).items():
        used = min(mx, have.get(key, {}).get("used", 0))
        resources.append(
            Resource(id=stable_id("r", key), name=name, max=min(mx, 999), used=used,
                     reset=reset, source=key, short_regain=short_regain).model_dump()
        )  # fmt: skip
    feat_resources, feat_cards = _feat_casts(build)
    for r in feat_resources:
        r.used = min(r.max, have.get(r.source, {}).get("used", 0))
        resources.append(r.model_dump())
    data["resources"] = resources[:50]

    # Features: automatic ones rebuilt, custom ones kept.
    auto = _auto_features(sheet) + feat_cards
    data["features"] = [f.model_dump() for f in auto] + [
        f for f in data["features"] if not f.get("auto")
    ]
    data["features"] = data["features"][:150]
    more = save_proficiencies(Sheet.model_validate(data))
    data["save_proficiencies"] = list(dict.fromkeys([*data["save_proficiencies"], *more]))

    # Spells: lineage spells follow the level; chosen spells are added once.
    sheet_now = Sheet.model_validate(data)
    spells = [s for s in data["spells"] if not s.get("auto")]
    spells += [s.model_dump() for s in _auto_spells(sheet_now, level)]
    spells += [s.model_dump() for s in _chosen_spells(sheet_now)]
    data["spells"] = spells[:200]

    data["extra_attack"] = rules.extra_attack(c)
    data["half_proficiency"] = rules.half_proficiency(c)
    data["crit_range"] = rules.crit_range(c)
    return Sheet.model_validate(data)


def normalize(sheet: Sheet) -> Sheet:
    # Uses spent of the features' own uses (the rebuild of a built sheet drops them).
    own = [r for r in sheet.resources if r.source.startswith(OWN_USES)]
    if sheet.kind != "pc":
        return _granted(sheet)
    if sheet.form is not None:
        # Wild Shape: rebuilt from the character's own statistics, then the form again.
        return forms.lay(_with_own(_normalize(forms.restore(sheet)), own))
    return _with_own(_normalize(sheet), own)


def _with_own(sheet: Sheet, own: list[Resource]) -> Sheet:
    """The granted features and own uses on a normalized sheet, `own` = the resources of own
    uses before the rebuild."""
    have = {r.source for r in sheet.resources}
    lost = [r for r in own if r.source not in have]
    if lost:
        sheet = sheet.model_copy(update={"resources": [*sheet.resources, *lost][:50]})
    return _granted(sheet)


def _normalize(sheet: Sheet) -> Sheet:
    unarmored = None
    martial = ""
    if sheet.build.classes:
        sheet = _built(sheet)
        armor, shield = inventory.worn_armor(sheet)
        c = ctx(sheet)
        unarmored = rules.unarmored_ac(c, shield is not None)
        # Martial Arts: only without armor and shield.
        if c.lv("monk") and armor is None and shield is None:
            martial = rules.martial_arts_die(c)
    sheet = inventory.materialize(sheet, weapon_training(sheet), unarmored, martial)
    return item_powers(mastery_features(sheet))


MASTERY_KEY = PREFIX + rules.MASTERY_PREFIX


def mastery_features(sheet: Sheet) -> Sheet:
    """One feature per mastery property the character's attacks can use (the weapon is
    mastered and equipped), rewritten on every save."""
    features = [f for f in sheet.features if not (f.auto and f.ref.startswith(MASTERY_KEY))]
    props = []
    for a in sheet.attacks:
        props += [t for t in a.tags if t in MASTERIES and t not in props]
    for prop in props:
        key = MASTERY_KEY + prop
        features += _feature_cards(key, prop.title(), "class", 1, feature_def(key))
    return sheet.model_copy(update={"features": features[:150]})


def item_powers(sheet: Sheet) -> Sheet:
    """The active items' spells as spells of the sheet (`item` = the item's id) and their
    uses offered on combat cards (Ring of Evasion) as features (`source` "item"), both
    rewritten from the inventory on every save."""
    spells = [s for s in sheet.spells if not s.item]
    features = [f for f in sheet.features if f.source != "item"]
    for item in sheet.inventory:
        # A potion or a scroll only needs to be carried.
        carried = (item.consumed or item.scroll) and item.qty > 0
        if not (inventory.active(item) or carried):
            continue
        for n, power in enumerate(item.spells):
            entry = spell_entry(power.spell)
            if entry is None or "spell" not in entry:
                continue
            data = dict(entry["spell"])
            dc, attack = power.dc, power.attack
            if item.scroll:
                dc, attack = inventory.scroll_numbers(power.level or int(data.get("level") or 0))
            data.update(
                id=stable_id("is", f"{item.id}:{n}"), ref=power.spell, source=item.ref,
                auto=True, always_prepared=True, prepared=True, item=item.id,
                item_charges=0 if carried and item.charges is None else power.charges,
                item_upcast=power.upcast, item_dc=dc, item_attack=attack,
                item_max=power.max_charges, item_scroll=item.scroll, cast_level=power.level,
                cost=power.cost,
            )  # fmt: skip
            spells.append(Spell.model_validate(data))
        if item.use is not None and item.use.on:
            features.append(
                Feature(
                    id=item.id,
                    ref=item.ref,
                    name=item.name,
                    source="item",
                    resource_id=item.id,
                    use=item.use,
                    cost=item.use.cost,
                )  # fmt: skip
            )
    return sheet.model_copy(update={"spells": spells[:200], "features": features[:150]})


# --- Building -----------------------------------------------------------------------------------


def apply_build(sheet: Sheet, build: Build) -> Sheet:
    """The sheet rebuilt from `build`; inventory, notes, damage taken and used resources stay."""
    damage = sheet.hp.max - sheet.hp.current
    out = normalize(sheet.model_copy(update={"build": build}))
    out.hp.current = max(0, out.hp.max - damage)
    return out


def assign(priority: list[str], values: list[int]) -> dict[str, int]:
    """Highest values to the most important abilities."""
    return dict(zip(priority, sorted(values, reverse=True), strict=False))


def quick_build(
    class_key: str, level: int = 1, species: str = "srd-2024_human", background: str = ""
) -> Build:
    """Every choice filled with the recommended option."""
    key = short(class_key)
    rec = rules.RECOMMENDED[key]
    priority, bg_short, skills, cantrips, spells = rec
    background = background or PREFIX + bg_short
    bg = entry("background", background) or {}
    bg_abilities = list(bg.get("abilities") or [])
    order = [a for a in priority if a in bg_abilities]
    increase = {order[0]: 2, order[1]: 1} if len(order) >= 2 else {}
    build = Build(
        classes=[ClassLevel(key=PREFIX + key, level=level)],
        background=background,
        species=species,
        base_scores=assign(priority, STANDARD_ARRAY),  # type: ignore[arg-type]
        method="array",
        bg_increase=increase,  # type: ignore[arg-type]
    )
    picks: dict[str, list[str]] = {}
    seen: set[str] = set()
    # Twice: the subclass's own choices appear once the subclass is picked.
    for _ in range(2):
        asked = {c.id for *_, c in _feat_asks(build) if c is not None}
        for c in [c for c in choices(build) if c.id not in seen and c.id not in asked]:
            seen.add(c.id)
            keys = [o["key"] for o in c.options]
            if c.id.endswith(":skills"):
                taken = set(bg.get("skills") or []) | {
                    k for cid, v in picks.items() if cid.endswith(":skills") for k in v
                }
                want = [s for s in skills if s in keys and s not in taken]
                want += [k for k in keys if k not in want and k not in taken]
                picks[c.id] = want[: c.count]
            elif c.id.endswith(":subclass"):
                build.classes[0].subclass = keys[0]
            elif c.id.endswith(":style"):
                style = "srd-2024_archery" if priority[0] == "dex" else "srd-2024_defense"
                picks[c.id] = [style if style in keys else keys[0]]
            elif ":expertise:" in c.id:
                mine = [s for s in skills if s not in sum((v for v in picks.values()), [])]
                picks[c.id] = (mine + [s for s in skills])[: c.count]
            elif c.kind == "asi_or_feat":
                picks[c.id] = [priority[0], priority[0]]
            elif c.id.endswith(":boon"):
                picks[c.id] = keys[:1]
            elif any(c.id == f"{key}:{r.id}" for r in rules.CLASS_CHOICES.get(key, [])):
                rule = next(r for r in rules.CLASS_CHOICES[key] if c.id == f"{key}:{r.id}")
                want = [k for k in rule.recommended if k in keys]
                picks[c.id] = (want + [k for k in keys if k not in want])[: c.count]
            elif c.id.endswith(":cantrips") or c.id.endswith(":spells"):
                names = cantrips if c.id.endswith(":cantrips") else spells
                by_name = {o["name"]: o["key"] for o in c.options}
                want = [by_name[n] for n in names if n in by_name]
                want += [k for k in keys if k not in want]
                picks[c.id] = want[: c.count]
            elif c.id == "species:lineage":
                build.lineage = keys[0]
            elif c.id == "human:skill":
                used = set(sum((v for k, v in picks.items() if k.endswith(":skills")), [])) | set(
                    bg.get("skills") or []
                )
                picks[c.id] = [next(k for k in ["perception", *keys] if k not in used)]
            elif c.id == "human:feat":
                picks[c.id] = ["srd-2024_skilled" if "srd-2024_skilled" in keys else keys[0]]
    build.choices = picks
    # Options that give one more cantrip (Magician) count only once picked: top up.
    for c in choices(build):
        if _class_spells(build, c.id) and len(picks.get(c.id, [])) < c.count:
            have = picks.get(c.id, [])
            picks[c.id] = (have + [o["key"] for o in c.options if o["key"] not in have])[: c.count]
    # Feats that raise a score (Epic Boons): the class's first ability when allowed.
    for _, _, c in _feat_increases(build):
        keys = [o["key"] for o in c.options]
        picks[c.id] = [next((a for a in priority if a in keys), keys[0])]
    # Feats' own choices (Skilled, Magic Initiate): twice, spells follow the spell list.
    for _ in range(2):
        build.choices = picks
        for _, _, ask, c in _feat_asks(build):
            if c is None or c.id in picks or not c.options:
                continue
            keys = [o["key"] for o in c.options]
            if ask.kind == "skills":
                have = set(_skills(build))
                picks[c.id] = [k for k in keys if k not in have][: c.count]
            elif ask.kind == "ability":
                picks[c.id] = [next((a for a in priority if a in keys), keys[0])]
            else:
                picks[c.id] = keys[: c.count]
    build.choices = picks
    # Expertise must be in proficient skills: fix after the skills are known.
    proficient = set(_skills(build))
    for cid in [k for k in picks if ":expertise:" in k]:
        others = {s for k, v in picks.items() if ":expertise:" in k and k != cid for s in v}
        ranked = list(dict.fromkeys([*skills, *sorted(proficient)]))
        options = [s for s in ranked if s in proficient and s not in others]
        choice = next(c for c in choices(build) if c.id == cid)
        allowed = {o["key"] for o in choice.options}
        picks[cid] = [s for s in options if s in allowed][: choice.count]
    build.choices = picks
    return build


def level_up(
    sheet: Sheet, class_key: str, hp_roll: int | None, picks: dict[str, list[str]]
) -> Sheet:
    """One more level in `class_key` (a new class = multiclassing), with its HP and choices."""
    build = sheet.build.model_copy(deep=True)
    cl = next((c for c in build.classes if c.key == class_key), None)
    if cl is None:
        build.classes.append(ClassLevel(key=class_key, level=1))
        cl = build.classes[-1]
    else:
        cl.level += 1
    data = class_data(class_key)
    die = int(data["hit_die"]) if data else 8
    rolls = list(build.hp_rolls)
    # Missing earlier rolls count as averages.
    while len(rolls) < sum(c.level for c in build.classes) - 2:
        rolls.append(die // 2 + 1)
    rolls.append(max(1, min(die, hp_roll)) if hp_roll else die // 2 + 1)
    build.hp_rolls = rolls[:19]
    build.choices = {**build.choices, **picks}
    for c in build.classes:
        sub = picks.get(f"{short(c.key)}:subclass")
        if sub:
            c.subclass = sub[0]
    before = sheet.hp.max
    out = normalize(sheet.model_copy(update={"build": build}))
    out.hp.current = min(out.hp.max, sheet.hp.current + max(0, out.hp.max - before))
    return out
