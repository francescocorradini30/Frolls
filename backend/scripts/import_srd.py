"""Convert the SRD 5.2 monsters and spells to Frolls sheets.

Source: the Open5e API (document "srd-2024"), which structures the System Reference
Document 5.2 by Wizards of the Coast, licensed CC-BY-4.0. The pages are downloaded once into
a local cache by scripts/open5e_cache.py; the result is saved in app/compendium/data and
committed.

    .venv/Scripts/python scripts/import_srd.py
"""

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from open5e_cache import load  # noqa: E402
from srd_characters import (  # noqa: E402
    item_index,
    parse_background,
    parse_class,
    parse_feat,
    parse_items,
    parse_species,
)
from srd_items import apply_audit  # noqa: E402
from srd_spells import SPELL_AUDIT  # noqa: E402

from app.rules5e.effects import PRESETS  # noqa: E402

OUT = Path(__file__).resolve().parent.parent / "app" / "compendium" / "data"
ABILITY = {
    "strength": "str",
    "dexterity": "dex",
    "constitution": "con",
    "intelligence": "int",
    "wisdom": "wis",
    "charisma": "cha",
}
# Spells whose effect Frolls applies by itself: (on whom, preset of app/rules5e/effects.py).
# Each spell gets its own copy of the preset's definition, editable as homebrew.
SPELL_EFFECTS = {
    "Bless": ("targets", "bless"),
    "Bane": ("targets", "bane"),
    "Guidance": ("targets", "guidance"),
    "Resistance": ("targets", "resistance"),
    "Shield of Faith": ("targets", "shield_of_faith"),
    "Haste": ("targets", "haste"),
    "Slow": ("targets", "slow"),
    "Hold Person": ("targets", "hold_person"),
    "Faerie Fire": ("targets", "faerie_fire"),
    "Invisibility": ("targets", "invisibility"),
    "Shield": ("self", "shield"),
}
# On a hit with a melee weapon or an Unarmed Strike (the 2024 smites).
MELEE_HIT = {"rolls": ["attack"], "attacks": ["melee"], "any_attacks": ["weapon", "unarmed"]}
# Number of dice by slot level (1d6 per level: Searing Smite's burn).
PER_SLOT = {"of": "slot", "steps": {n: n for n in range(1, 10)}}
# What the Open5e data gets wrong or lacks for spells Frolls automates (fields of SpellDef):
# smites are cast on a hit (`on`), marks add damage to their source's hits (`against` with
# `other: source`), Divine Favor is an effect on the caster.
SPELL_FIXES: dict[str, dict] = {
    "Divine Smite": {
        "on": "hit", "on_attack": MELEE_HIT, "range_ft": 0,
        "extra_damage": [{"formula": "1d8", "type": "radiant", "vs": ["fiend", "undead"]}],
    },
    "Searing Smite": {
        "on": "hit", "on_attack": MELEE_HIT, "save": None, "range_ft": 0,
        "effects": [{"to": "targets", "effect": {
            "name": "Searing Smite", "duration": "1 minute", "rounds": 10,
            "triggers": [
                {"on": "turn_start", "damage": "{dice}d6", "damage_type": "fire"},
                {"on": "turn_start", "save": {"ability": "con"}, "end_on_save": True},
            ],
            "vars": {"dice": PER_SLOT}}}],
    },
    "Shining Smite": {
        "on": "hit", "on_attack": MELEE_HIT, "range_ft": 0,
        "effects": [{"to": "targets", "effect": {
            "name": "Shining Smite", "duration": "1 minute", "rounds": 10, "concentration": True,
            "modifiers": [{"kind": "advantage", "filter": {"rolls": ["attack"]}, "against": True},
                          {"kind": "condition_immunity", "types": ["invisible"]}]}}],
    },
    "Ensnaring Strike": {
        "on": "hit", "on_attack": {"rolls": ["attack"], "attacks": ["weapon"]},
        "damage": "", "upcast": "", "half_on_save": False, "range_ft": 0,
        "effects": [{"to": "targets", "effect": {
            "name": "Ensnaring Strike", "duration": "1 minute", "rounds": 10,
            "concentration": True, "escape_with": "athletics",
            "modifiers": [{"kind": "condition", "types": ["restrained"]}],
            "triggers": [{"on": "turn_start", "damage": "{dice}d6", "damage_type": "piercing"}],
            "vars": {"dice": PER_SLOT}}}],
    },
    # Reactions offered on combat cards.
    "Shield": {"on": "hit_by"},
    "Hellish Rebuke": {"on": "damaged", "targets": 1},
    "Counterspell": {"on": "cast_near", "targets": 1},
    # One more dart per slot level above 1 (each dart = one target pick).
    "Magic Missile": {"upcast_targets": 1},
    "Hunter's Mark": {
        "attack": False, "damage": "", "damage_type": "",
        "effects": [{"to": "targets", "effect": {
            "name": "Hunter's Mark", "duration": "1 hour", "rounds": 600, "concentration": True,
            "modifiers": [{"kind": "damage_dice", "dice": "1d{die}", "types": ["force"],
                           "against": True, "filter": {"rolls": ["attack"], "other": "source"}},
                          # Precise Hunter (Ranger 17): Advantage against the marked creature.
                          {"kind": "advantage", "scale": "precise", "against": True,
                           "filter": {"rolls": ["attack"], "other": "source"}}],
            # Foe Slayer (Ranger 20): a d10.
            "vars": {"die": {"of": "ranger", "steps": {0: 6, 20: 10}},
                     "precise": {"of": "ranger", "steps": {0: 0, 17: 1}}}}}],
    },
    "Hex": {
        "attack": False, "damage": "", "damage_type": "",
        "effects": [{"to": "targets", "effect": {
            "name": "Hex", "duration": "1 hour", "rounds": 600, "concentration": True,
            "choose": {"kind": "ability"},
            "modifiers": [{"kind": "damage_dice", "dice": "1d6", "types": ["necrotic"],
                           "against": True, "filter": {"rolls": ["attack"], "other": "source"}},
                          {"kind": "disadvantage", "chosen": True,
                           "filter": {"rolls": ["check"]}}]}}],
    },
    "Divine Favor": {
        "damage": "", "range_ft": 0,
        "effects": [{"to": "self", "effect": {
            "name": "Divine Favor", "duration": "1 minute", "rounds": 10,
            "modifiers": [{"kind": "damage_dice", "dice": "1d4", "types": ["radiant"],
                           "filter": {"rolls": ["attack"], "attacks": ["weapon"]}}]}}],
    },
    # Zones: spells that stay on the map and affect who enters them or starts or ends a turn
    # there (once per turn).
    "Spirit Guardians": {
        "zone": {"when": ["enter", "turn_end"], "follows": True, "affects": "chosen",
                 "inside": [{"kind": "speed_mult", "value": 50}]},
    },
    "Moonbeam": {
        "area": {"shape": "cylinder", "size_ft": 5},
        "zone": {"when": ["cast", "enter", "turn_end"], "affects": "all",
                 "move_ft": 60, "move_cost": "action"},
    },
    "Flaming Sphere": {
        # The 5-foot sphere burns whoever ends a turn within 5 feet of it.
        "area": {"shape": "sphere", "size_ft": 5},
        "zone": {"when": ["turn_end"], "affects": "all",
                 "move_ft": 30, "move_cost": "bonus", "rams": True},
    },
    "Spike Growth": {
        "zone": {"when": ["move"], "affects": "all", "once_per_turn": False, "every_ft": 5},
    },
    # Zones only shown on the map (what they hide waits for vision), or that change what
    # the creatures in them can do.
    "Darkness": {"zone": {"when": [], "affects": "all"}},
    "Fog Cloud": {"zone": {"when": [], "affects": "all"}},
    "Silence": {
        "damage_type": "",
        "zone": {"when": [], "affects": "all", "inside": [
            {"kind": "condition", "types": ["deafened"]},
            {"kind": "immune", "types": ["thunder"]},
            {"kind": "cant", "types": ["cast"]}]},
    },
    "Web": {
        "damage": "", "damage_type": "", "half_on_save": False,
        "effects": [{"to": "targets", "effect": {
            "name": "Web", "duration": "1 hour", "concentration": True,
            "escape_with": "athletics",
            "modifiers": [{"kind": "condition", "types": ["restrained"]}]}}],
        "zone": {"when": ["enter", "turn_start"], "affects": "all", "leave_ends": True},
    },
    "Black Tentacles": {
        "area": {"shape": "cube", "size_ft": 20}, "half_on_save": False,
        "effects": [{"to": "targets", "effect": {
            "name": "Black Tentacles", "duration": "1 minute", "concentration": True,
            "escape_with": "athletics",
            "modifiers": [{"kind": "condition", "types": ["restrained"]}]}}],
        "zone": {"when": ["cast", "enter", "turn_end"], "affects": "all"},
    },
    "Cloudkill": {
        "zone": {"when": ["cast", "enter", "turn_end"], "affects": "all", "drift_ft": 10},
    },
    # Effects counted on the bearer's turns, conditions that stay (Prone), lost concentration.
    "Stinking Cloud": {
        "effects": [{"to": "targets", "effect": {
            "name": "Stinking Cloud", "duration": "until the end of its turn", "rounds": 1,
            "when": "end", "ends_on": "bearer",
            "modifiers": [{"kind": "condition", "types": ["poisoned"]},
                          {"kind": "cant", "types": ["actions", "bonus_actions"]}]}}],
        "zone": {"when": ["turn_start"], "affects": "all"},
    },
    "Grease": {
        "area": {"shape": "cube", "size_ft": 10},
        "effects": [{"to": "targets", "effect": {
            "name": "Grease", "rounds": None, "statuses": ["prone"]}}],
        "zone": {"when": ["cast", "enter", "turn_end"], "affects": "all"},
    },
    "Sleet Storm": {
        "effects": [{"to": "targets", "effect": {
            "name": "Sleet Storm", "rounds": None, "statuses": ["prone"],
            "drops_concentration": True}}],
        "zone": {"when": ["enter", "turn_start"], "affects": "all"},
    },
    "Insect Plague": {"zone": {"when": ["cast", "enter", "turn_end"], "affects": "all"}},
    "Incendiary Cloud": {
        "zone": {"when": ["cast", "enter", "turn_end"], "affects": "all", "drift_ft": 10},
    },
}  # fmt: skip
NUMBERS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6}
TARGET = r"(?:creatures?|targets?|humanoids?|beasts?|allies|ally|rays?|darts?|beams?)"
UP_TO_RE = re.compile(rf"\bup to (one|two|three|four|five|six|\d+) (?:willing )?{TARGET}", re.I)
ONE_RE = re.compile(
    r"\byou touch (?:a|one) (?:willing )?creature"
    r"|\b(?:one|a) (?:willing |hostile |other )?(?:creature|target|humanoid|beast)\b"
    r"(?: or (?:an? )?object)?(?: of your choice)?(?: that)?"
    r" (?:you can see|you touch|within range|in range|within reach)",
    re.I,
)
COUNT_RE = re.compile(r"\b(two|three|four|five|six) (?:\w+ )?(?:rays?|darts?|beams?)\b", re.I)
MORE_RE = re.compile(rf"\b(one|two) additional {TARGET} for each (?:spell )?slot level above", re.I)
COST = {"BONUS_ACTION": "bonus", "REACTION": "reaction", "LEGENDARY_ACTION": "legendary"}
AREA_RE = re.compile(
    r"(\d+)-foot(?:-radius|-long)?(?:,? \d+-foot-wide)? (Sphere|Cone|Line|Cube|Emanation|Cylinder)",
    re.IGNORECASE,
)
SAVE_RE = re.compile(
    r"(Strength|Dexterity|Constitution|Intelligence|Wisdom|Charisma) Saving Throw: DC (\d+)"
)
DAMAGE_RE = re.compile(r"\d+ \((\d+d\d+(?: ?[+−-] ?\d+)?)\) (\w+) damage", re.IGNORECASE)


LINE_RES = (
    re.compile(r"(?P<l>\d+)-foot-long, (?P<w>\d+)-foot-wide Line", re.IGNORECASE),
    re.compile(r"(?P<w>\d+)-foot-wide, (?P<l>\d+)-foot-long Line", re.IGNORECASE),
    re.compile(r"Line (?:of [\w ]+ )?(?P<l>\d+) feet long and (?P<w>\d+) feet wide", re.IGNORECASE),
)


def line(desc: str) -> dict | None:
    """A Line's length and width ("100-foot-long, 5-foot-wide Line")."""
    for pattern in LINE_RES:
        if m := pattern.search(desc):
            width = int(m.group("w"))
            return {
                "shape": "line",
                "size_ft": int(m.group("l")),
                **({"width_ft": width} if width != 5 else {}),
            }
    return None


def area(desc: str) -> dict | None:
    """Shape of a save action or spell from its text ("60-foot Cone")."""
    if found := line(desc):
        return found
    m = AREA_RE.search(desc)
    return {"shape": m.group(2).lower(), "size_ft": int(m.group(1))} if m else None


PARRY_RE = re.compile(r"adds (\d+) to its AC against (?:one |that )?(?:melee )?attack", re.I)


def reaction_feature(name: str, desc: str, i: int) -> dict | None:
    """A reaction that raises the monster's AC against an attack that hits it (Parry): a
    feature offered on the combat card."""
    m = PARRY_RE.search(desc)
    if not m:
        return None
    use: dict = {"kind": "ac", "formula": m.group(1), "cost": "reaction", "on": "hit_by"}
    if "melee attack" in desc.lower():
        use["attack"] = {"attacks": ["melee"]}
    return {
        "id": f"reaction-{i}",
        "name": name[:120],
        "source": "monster",
        "text": desc[:4000],
        "cost": "reaction",
        "use": use,
    }


EMANATION_RE = re.compile(r"(\d+)-foot Emanation")
TRAIT_SAVE_RE = re.compile(r"(\w+) Saving Throw: DC (\d+)")
AURA_DAMAGE_RE = re.compile(
    r"At the end of each of the [\w' -]+?'s turns, each creature (of the [\w' -]+?'s choice )?"
    r"in an? (\d+)-foot Emanation originating from the [\w' -]+? takes \d+ \((\w+)\) (\w+) damage"
)
REGEN_RE = re.compile(r"regains (\d+) Hit Points at the start of each of its turns")
UNLESS_HURT_RE = re.compile(r"takes (\w+) or (\w+) damage, this trait doesn't function")
FORTITUDE_RE = re.compile(
    r"saving throw \(DC (\d+) plus the damage taken\) unless the damage is (\w+) or from a "
    r"Critical Hit"
)


def trait_passive(name: str, desc: str) -> dict | None:
    """What a stat block trait always does, read from its text (stage 9d): an aura that hurts
    or gives conditions (Fire Aura, Stench, Fear Aura), Regeneration, Undead Fortitude,
    Bloodied Fury, Aura of Authority. None for a trait that is only text."""
    base = re.sub(r"\([^)]*\)", "", name).strip()
    effect: dict = {"name": base[:60], "duration": "", "rounds": None}
    if "Incapacitated condition" in desc and re.search(r"unless|while it doesn't|provided", desc):
        effect["unless"] = ["incapacitated"]
    if desc.startswith("While underwater") or "can see the" in desc:
        return None
    if m := AURA_DAMAGE_RE.search(desc):
        effect["emanation"] = {
            "when": ["source_turn_end"],
            "size_ft": int(m.group(2)),
            "damage": [[m.group(3), m.group(4).lower()]],
            "affects": "enemies" if m.group(1) else "others",
        }
        return effect
    save = TRAIT_SAVE_RE.search(desc)
    size = EMANATION_RE.search(desc)
    starts = re.search(r"(any|each) (enemy|creature) that starts its turn in (?:the|a|an)", desc)
    if save and size and starts:
        emanation: dict = {
            "when": ["turn_start"],
            "size_ft": int(size.group(1)),
            "save": ABILITY[save.group(1).lower()],
            "dc": int(save.group(2)),
            "affects": "enemies" if starts.group(2) == "enemy" else "others",
        }
        failure = re.search(
            r"Failure: The target has the (\w+) condition until the start of its next turn", desc
        )
        if not failure:
            return None
        emanation["conditions"] = [failure.group(1).lower()]
        if re.search(r"Success: The target is immune to this .*? for 24 hours", desc):
            emanation["immune_on_save"] = True
        effect["emanation"] = emanation
        return effect
    if m := REGEN_RE.search(desc):
        trigger: dict = {"on": "turn_start", "heal": m.group(1)}
        if hurt := UNLESS_HURT_RE.search(desc):
            trigger["unless_hurt"] = [hurt.group(1).lower(), hurt.group(2).lower()]
        if "if it has at least 1 Hit Point" in desc:
            trigger["needs_hp"] = True
        if "dies only if it starts its turn with 0 Hit Points" in desc:
            trigger["revive"] = True
        effect["triggers"] = [trigger]
        return effect
    if m := FORTITUDE_RE.search(desc):
        effect["modifiers"] = [
            {"kind": "undying", "value": int(m.group(1)), "types": [m.group(2).lower(), "critical"],
             "filter": {"abilities": ["con"]}}
        ]  # fmt: skip
        return effect
    bloodied = re.search(
        r"(?:While Bloodied, the [\w' -]+? has|has) Advantage on (melee )?attack rolls"
        r"( and saving throws)?(?: while it is Bloodied)?",
        desc,
    )
    if bloodied and "Bloodied" in desc:
        f: dict = {"rolls": ["attack", "save"] if bloodied.group(2) else ["attack"]}
        if bloodied.group(1):
            f["attacks"] = ["melee"]
        effect["bloodied"] = True
        effect["modifiers"] = [{"kind": "advantage", "filter": f}]
        return effect
    if size and "its allies have Advantage on attack rolls and saving throws" in desc:
        effect["aura"] = {"radius_ft": int(size.group(1))}
        effect["modifiers"] = [{"kind": "advantage", "filter": {"rolls": ["attack", "save"]}}]
        return effect
    return None


def trait_feature(t: dict, i: int) -> dict:
    """A stat block trait as a sheet feature, with what it always does when the text says."""
    out = {
        "id": f"trait-{i}", "name": t["name"][:120], "source": "monster", "text": t["desc"][:4000]
    }
    passive = trait_passive(t["name"], t["desc"])
    if passive:
        out["passive"] = passive
    return out


CONDITION_RE = re.compile(
    r"has the ([A-Z]\w+(?:(?:,| and|, and) (?:the )?[A-Z]\w+)*) conditions?", re.UNICODE
)
ESCAPE_RE = re.compile(r"\(escape DC (\d+)\)")
SIZE_RE = re.compile(r"If the target is (?:an? )?(\w+) or smaller", re.I)
SIZES = ("tiny", "small", "medium", "large", "huge", "gargantuan")
# Conditional riders the automation can't tell (a charge, a choice): left to the GM.
SKIP_RIDER = ("moved", "can give it", "instead of", "willing", "cursed", "reduces the target to 0")


def riders(desc: str, kind: str) -> list[dict]:
    """The conditions an attack's hit (or a failed save) gives, as effects on the target:
    "the target has the Grappled condition (escape DC 13)", "the Poisoned condition until
    the end of its next turn". Prone stays after the effect, as a status."""
    text = desc
    if re.search(r"swallow|the first time|by 5 or more|First Roar", desc, re.I):
        return []
    if kind == "save":
        failure = re.search(r"Failure:(.*?)(?:Success:|Failure or Success:|$)", desc, re.S)
        if not failure:
            return []
        text = failure.group(1)
    elif "Saving Throw" in desc:
        # A save after the hit (a ghoul's paralysis): left to the GM.
        text = desc[: desc.find("Saving Throw")]
        text = text[: text.rfind(". ") + 1]
    out: list[dict] = []
    size = SIZE_RE.search(text)
    repeat = re.search(r"repeats? the save at the end of each of its turns", desc)
    save = SAVE_RE.search(desc)
    for sentence in re.split(r"(?<=\.) ", text):
        found = CONDITION_RE.search(sentence)
        if not found or any(s in sentence for s in SKIP_RIDER):
            continue
        if re.match(r"(While (?:Grappled|Poisoned)|Until the grapple ends)", sentence):
            # "While Grappled, the target has the Restrained condition": the same effect.
            if not out:
                continue
            effect = out[-1]["effect"]
            for n in re.split(r",? and (?:the )?|, (?:the )?", found.group(1)):
                if n.strip() and n.lower() != "prone":
                    effect["modifiers"].append({"kind": "condition", "types": [n.lower()]})
            names = [m["types"][0].title() for m in effect["modifiers"]]
            escape = ESCAPE_RE.search(effect["name"])
            effect["name"] = (" and ".join(names) + (f" {escape.group(0)}" if escape else ""))[:60]
            continue
        names = [
            n.lower()
            for n in re.split(r",? and (?:the )?|, (?:the )?", found.group(1))
            if n.strip()
        ]
        tail = sentence[found.end() :]
        # "…the Grappled condition (escape DC 14), and it has the Restrained condition until
        # the grapple ends": one effect, both conditions.
        more = CONDITION_RE.search(tail)
        if more and "grapple ends" in tail:
            names += [n.lower() for n in re.split(r",? and |, ", more.group(1)) if n.strip()]
        escape = ESCAPE_RE.search(tail)
        rounds, when, ends_on, duration = None, "start", "creator", ""
        if m := re.search(r"until the (start|end) of (?:the )?([\w' -]+?)'s next turn", tail):
            rounds, when, duration = 1, m.group(1), f"until the {m.group(1)} of its next turn"
        elif "until the end of its next turn" in tail:
            rounds, when, ends_on = 1, "end", "bearer"
            duration = "until the end of its next turn"
        elif m := re.search(r"for 1 minute", tail):
            rounds, duration = 10, "1 minute"
        title = " and ".join(n.title() for n in names)
        if escape:
            title += f" (escape DC {escape.group(1)})"
        lasting = [n for n in names if n != "prone"]
        effect = {
            "name": title[:60],
            "rounds": rounds,
            "modifiers": [{"kind": "condition", "types": [n]} for n in lasting],
        }
        # Only what differs from EffectDef's defaults (the compendium stays small).
        given = (("duration", duration), ("when", when), ("ends_on", ends_on))
        effect |= {k: v for k, v in given if v not in ("", "start", "creator")}
        if "prone" in names:
            effect["statuses"] = ["prone"]
        if escape:
            effect["escape_dc"] = int(escape.group(1))
        if repeat and save and lasting:
            effect["triggers"] = [
                {"on": "turn_end", "save": {"ability": ABILITY[save.group(1).lower()]},
                 "end_on_save": True}
            ]  # fmt: skip
        if any(o["effect"]["name"] == effect["name"] for o in out):
            continue
        apply = {"to": "targets", "effect": effect}
        if size and size.group(1).lower() in SIZES and size.start() <= text.find(sentence):
            apply["max_size"] = size.group(1).lower()
        out.append(apply)
    return out[:4]


ONCE_RE = re.compile(r"can't take this action again until the start of its next turn")
CAST_RE = re.compile(
    r"\bcasts? (?P<name>[A-Z][\w']*(?: (?:of |and )?[A-Z][\w']*)*)"
    r"(?: \(level (?P<level>\d) version\))?"
)
SPELL_DC_RE = re.compile(r"spell save DC (\d+)")
SPELL_HIT_RE = re.compile(r"([+−-]\d+) to hit with spell attacks")
CASTING_RE = re.compile(
    r"using (Strength|Dexterity|Constitution|Intelligence|Wisdom|Charisma) as the spellcasting"
)
# Compendium spells by lowercase name (filled by main(), or read from the last import).
SPELLS: dict[str, dict] = {}


def spell_named(name: str) -> dict | None:
    if not SPELLS and (OUT / "spells.json").exists():
        for s in json.loads((OUT / "spells.json").read_text(encoding="utf8")):
            SPELLS[s["name"].lower()] = s
    return SPELLS.get(name.lower())


def spellcasting(actions: list[dict]) -> dict | None:
    """A monster's Spellcasting action: its ability, save DC and spell attack bonus (or of
    the first action that casts a spell with its own ability: an imp's Invisibility)."""
    found = next((a for a in actions if a["name"].startswith("Spellcasting")), None) or next(
        (
            a
            for a in actions
            if a["action_type"] != "LEGENDARY_ACTION" and CASTING_RE.search(a["desc"])
        ),
        None,
    )
    if found is None:
        return None
    ability = CASTING_RE.search(found["desc"])
    dc = SPELL_DC_RE.search(found["desc"])
    hit = SPELL_HIT_RE.search(found["desc"])
    if not ability:
        return None
    out: dict = {"ability": ABILITY[ability.group(1).lower()]}
    if dc:
        out["dc"] = int(dc.group(1))
    if hit:
        out["attack"] = int(hit.group(1).replace("−", "-"))
    return out


LIST_RE = re.compile(r"^- \*\*(At Will|(\d)/Day(?: Each)?):\*\* (.+)$", re.MULTILINE)
CASTS_RE = re.compile(
    r"\bcasts (?:the )?(.+?)(?: spell)?(?:,? (?:requiring|using|on itself|on that|in response"
    r"|twice)\b|\.|,? \((?!level))"
)
LEVEL_RE = re.compile(r"\s*\(level (\d) version\)")


def _spell_ref(name: str, per_day: int, cost: str | None) -> dict | None:
    """A spell a monster casts without a slot, as a reference to the compendium (filled in
    when the monster is placed): at will (0) or `per_day` times a day."""
    level = LEVEL_RE.search(name)
    entry = spell_named(LEVEL_RE.sub("", name).strip())
    if entry is None:
        return None
    out: dict = {"id": f"S-{entry['key'].removeprefix('srd-2024_')}"[:36], "ref": entry["key"],
                 "per_day": per_day}  # fmt: skip
    if level and int(level.group(1)) > entry["level"]:
        out["cast_level"] = int(level.group(1))
    if cost != "action" and cost != entry["spell"].get("casting_time"):
        out["cost"] = cost
    return out


def monster_spells(actions: list[dict]) -> list[dict]:
    """The spells a monster casts: the lists of its Spellcasting ("At Will:", "2/Day Each:")
    and actions that cast one of a few spells (a Bonus Action Misty Step, a priest's Divine
    Aid, the Reaction Counterspell or Shield); each spell once, the first one found."""
    out: dict[str, dict] = {}
    for action in actions:
        if action["action_type"] == "LEGENDARY_ACTION" or action["name"] == "Multiattack":
            continue
        cost = {"BONUS_ACTION": "bonus", "REACTION": "reaction"}.get(
            action["action_type"], "action"
        )
        found = LIST_RE.findall(action["desc"])
        named = []
        for label, n, names in found:
            named += [(x, 0 if label == "At Will" else int(n)) for x in names.split(", ")]
        if not found and (m := CASTS_RE.search(action["desc"])):
            uses = (limits(action).get("uses") or {}).get("max", 0)
            named = [(x, uses) for x in re.split(r", or |, | or ", m.group(1))]
        for name, per_day in named:
            ref = _spell_ref(name.strip(), per_day, cost)
            if ref is not None and ref["id"] not in out:
                out[ref["id"]] = ref
    return list(out.values())[:40]


def legendary_spell(action: dict, extra: dict) -> dict | None:
    """A legendary action that casts a spell ("uses Spellcasting to cast Fear", "casts
    Command (level 2 version)"): no slot, the stat block's DC; its area and range from the
    compendium, to aim it."""
    found = CAST_RE.search(action["desc"])
    entry = spell_named(found.group("name")) if found else None
    if found is None or entry is None:
        return None
    data: dict = {
        "id": f"L-{action['name']}"[:36],
        "name": action["name"],
        "kind": "spell",
        "spell": entry["key"],
        "damage": "",
        "damage_type": "",
        "add_modifier": False,
        "notes": action["desc"][:2000],
        **extra,
    }
    if found.group("level"):
        data["spell_level"] = int(found.group("level"))
    if ability := CASTING_RE.search(action["desc"]):
        data["ability"] = ABILITY[ability.group(1).lower()]
    if dc := SPELL_DC_RE.search(action["desc"]):
        data["dc"] = int(dc.group(1))
    spell = entry["spell"]
    if spell.get("area"):
        data["area"] = spell["area"]
    if spell.get("range_ft") and spell["range_ft"] > 5:
        data["range_normal"] = spell["range_ft"]
    return data


def limits(action: dict) -> dict:
    """Recharge (5 = Recharge 5-6), X/Day uses and the action economy cost."""
    out: dict = {}
    cost = COST.get(action["action_type"])
    if cost:
        out["cost"] = cost
        if cost == "legendary":
            out["legendary_cost"] = max(1, min(3, action.get("legendary_action_cost") or 1))
    if ONCE_RE.search(action["desc"]):
        out["once"] = True
    usage = action.get("usage_limits") or {}
    if usage.get("type") in ("RECHARGE_ON_ROLL", "RECHARGE") and usage.get("param"):
        out["recharge"] = max(2, min(6, int(usage["param"])))
    elif usage.get("type") == "PER_DAY" and usage.get("param"):
        out["uses"] = {"max": max(1, min(9, int(usage["param"]))), "reset": "day"}
    return out


ATTACK_RE = re.compile(
    r"(?:Melee|Ranged|Melee or Ranged) Attack Roll: \+(?P<hit>\d+)(?: to hit)?(?: \([^)]*\))?, "
    r"(?:reach (?P<reach>\d+) (?:ft|feet)\.?)?(?: or )?"
    r"(?:range (?P<range>\d+)(?:/(?P<long>\d+))? (?:ft|feet)\.?)?"
)


def attack_from_text(desc: str) -> list[dict]:
    """An attack Open5e keeps only as text (a rat's Bite: "1 Piercing damage", a shark's:
    "+9 (with Advantage if…)"), in the shape of its structured ones."""
    m = ATTACK_RE.match(desc)
    if not m:
        return []
    num = lambda key: int(m.group(key)) if m.group(key) else None  # noqa: E731
    return [{"to_hit_mod": num("hit"), "reach": num("reach"), "range": num("range"),
             "long_range": num("long")}]  # fmt: skip


# Open5e gives these "Medium or Small" creatures as Small; Humanoids all are.
MEDIUM_OR_SMALL = {
    "Mummy", "Mummy Lord", "Vampire", "Vampire Spawn", "Wraith",
    "Werebear", "Wereboar", "Wererat", "Weretiger", "Werewolf",
}  # fmt: skip


def multiattack(desc: str, names: list[str]) -> list[dict]:
    """Steps of a Multiattack ("makes one Bite attack and two Claw attacks"): the main
    option only; anything else stays in the text for the GM."""
    by_name = {n.lower(): n for n in names}
    clause = re.split(r", or |\. | or uses ", desc)[0]
    steps: list[dict] = []
    for m in re.finditer(r"\b(one|two|three|four|five|six) ([A-Z][\w' -]*?) attacks?\b", clause):
        # "two Javelin or Morningstar attacks": the first; the other is a click away.
        named = [m.group(2), *m.group(2).split(" or ")]
        name = next((by_name[n.lower()] for n in named if n.lower() in by_name), None)
        if name:
            steps.append({"name": name, "count": NUMBERS[m.group(1)]})
    m = re.search(
        r"\b(one|two|three|four|five|six) (?:other )?attacks?, "
        r"using ([A-Z][\w' -]*?)(?: or | and |, | in )",
        clause,
    )
    if m and m.group(2).lower() in by_name:
        steps.append({"name": by_name[m.group(2).lower()], "count": NUMBERS[m.group(1)]})
    return steps[:6]


HIT_DAMAGE_RE = re.compile(
    r"(?P<plus>plus )?(?:\d+ \((?P<dice>\d+d\d+(?: ?[+−-] ?\d+)?)\)|(?P<flat>\d+)) "
    r"(?P<type>[A-Z]\w+) damage(?P<adv> if the attack roll had Advantage)?"
)


def hit_damage(desc: str) -> tuple[str, str, list[dict]] | None:
    """The damage of an attack from its text: "5 (1d6 + 2) Slashing damage, plus 2 (1d4)
    Slashing damage if the attack roll had Advantage". Open5e's structured fields lose the
    "plus" parts of most attacks (and swap the types of some), so the text wins."""
    head = re.match(r"[^:]*Attack Roll: [^.]*? (?:ft|feet)\. (?:or range \S+ ft\. )?", desc)
    sentence = re.split(r"(?<=\.) ", desc[head.end() :] if head else desc)[0]
    found = list(HIT_DAMAGE_RE.finditer(sentence))
    if not found or found[0].group("plus"):
        return None

    def dice(m: re.Match) -> str:
        return (m.group("dice") or m.group("flat")).replace(" ", "").replace("−", "-")

    first, extra = found[0], []
    for m in found[1:]:
        if not m.group("plus"):
            continue  # "…, or 7 (1d10 + 2) Slashing damage if used with two hands"
        part = {"formula": dice(m), "type": m.group("type").lower()}
        if m.group("adv"):
            part["advantage"] = True
        extra.append(part)
    return dice(first), first.group("type").lower(), extra[:4]


def cr_text(value: float) -> str:
    return {0.125: "1/8", 0.25: "1/4", 0.5: "1/2"}.get(value, str(int(value)))


def proficiency(cr: float) -> int:
    return 2 + max(0, (int(cr) - 1) // 4) if cr >= 1 else 2


def formula(count: int | None, die: str | None, bonus: int | None) -> str:
    if not count or not die:
        return str(bonus or 0)
    text = f"{count}{die.lower()}"
    return f"{text}{bonus:+d}" if bonus else text


def monster(m: dict) -> dict:
    cr = float(m["challenge_rating"])
    prof = proficiency(cr)
    scores = {ABILITY[k]: max(1, v) for k, v in m["ability_scores"].items()}
    mods = {ABILITY[k]: v for k, v in m["modifiers"].items()}
    saves = [
        ABILITY[k] for k, v in (m.get("saving_throws") or {}).items() if v != m["modifiers"][k]
    ]
    skills = {}
    for skill, bonus in (m.get("skill_bonuses") or {}).items():
        ability = {
            "acrobatics": "dex", "animal_handling": "wis", "arcana": "int", "athletics": "str",
            "deception": "cha", "history": "int", "insight": "wis", "intimidation": "cha",
            "investigation": "int", "medicine": "wis", "nature": "int", "perception": "wis",
            "performance": "cha", "persuasion": "cha", "religion": "int", "sleight_of_hand": "dex",
            "stealth": "dex", "survival": "wis",
        }[skill]  # fmt: skip
        skills[skill] = 2 if bonus - mods[ability] >= 2 * prof else 1

    for action in m.get("actions") or []:
        if not action.get("attacks") and action["action_type"] != "LEGENDARY_ACTION":
            action["attacks"] = attack_from_text(action["desc"])
    attacks = []
    text: list[str] = []
    for action in sorted(
        m.get("actions") or [], key=lambda a: (a["action_type"], a["order_in_statblock"])
    ):
        kind = action["action_type"].replace("_", " ").title()
        text.append(f"{kind} — {action['name']}. {action['desc']}")
        extra = limits(action)
        for i, att in enumerate(action.get("attacks") or []):
            dtype = att.get("damage_type") or att.get("extra_damage_type") or {}
            reach = f"reach {att['reach']} ft" if att.get("reach") else ""
            far = f"/{att['long_range']}" if att.get("long_range") else ""
            rng = f"range {att['range']}{far} ft" if att.get("range") else ""
            data = {
                "id": f"{action['name']}-{i}"[:36],
                "name": action["name"],
                "kind": "attack",
                "ability": "none",
                "to_hit": att.get("to_hit_mod"),
                "damage": formula(
                    att.get("damage_die_count"),
                    att.get("damage_die_type"),
                    att.get("damage_bonus"),
                ),
                "damage_type": (dtype.get("key") or "")[:120],
                "add_modifier": False,
                "range": " · ".join(x for x in (reach, rng) if x),
                "reach": att.get("reach") or None,
                "range_normal": att.get("range") or None,
                "range_long": att.get("long_range") or None,
                "notes": action["desc"][:2000],
                **extra,
            }
            if (parsed := hit_damage(action["desc"])) and len(action["attacks"]) == 1:
                data["damage"], data["damage_type"], parts = parsed
                if parts:
                    data["extra_damage"] = parts
            elif data["damage"] == "0":
                data["damage"] = ""  # a roper's Tentacle: only the grapple
            elif att.get("extra_damage_die_count") and att.get("damage_type"):
                data["extra_damage"] = [
                    {
                        "formula": formula(
                            att["extra_damage_die_count"],
                            att.get("extra_damage_die_type"),
                            att.get("extra_damage_bonus"),
                        ),
                        "type": ((att.get("extra_damage_type") or {}).get("key") or "")[:120],
                    }
                ]
            if fx := riders(action["desc"], "attack"):
                data["effects"] = fx
            attacks.append(data)
        if not action.get("attacks"):
            save = SAVE_RE.search(action["desc"])
            damage = DAMAGE_RE.search(action["desc"])
            # A save with conditions only (a giant spider's Web, a solar's Blinding Gaze) is
            # a button too.
            given = save and not damage and bool(riders(action["desc"], "save"))
            if save and (damage or given):
                data = {
                    "id": f"{action['name']}-save"[:36],
                    "name": action["name"],
                    "kind": "save",
                    "ability": "none",
                    "save": ABILITY[save.group(1).lower()],
                    "dc": int(save.group(2)),
                    "damage": damage.group(1).replace(" ", "").replace("−", "-") if damage else "",
                    "damage_type": damage.group(2).lower() if damage else "",
                    "add_modifier": False,
                    "half_on_save": "Success: Half damage" in action["desc"],
                    "notes": action["desc"][:2000],
                    **extra,
                }
                if shape := area(action["desc"]):
                    data["area"] = shape
                elif within := re.search(r"within (\d+) (?:feet|ft)", action["desc"]):
                    data["range"] = f"range {within.group(1)} ft"
                    data["range_normal"] = int(within.group(1))
                if fx := riders(action["desc"], "save"):
                    data["effects"] = fx
                attacks.append(data)
    # Every legendary action is a button: one of the creature's attacks or actions ("makes
    # one Claw or Tail attack", "uses Lightning Strike"), a spell ("uses Spellcasting to
    # cast Fear"), or its text for the GM (Deathly Teleport).
    made = {a["name"] for a in attacks if a.get("cost") == "legendary"}
    for action in m.get("actions") or []:
        if (
            action["action_type"] != "LEGENDARY_ACTION"
            or action.get("attacks")
            or action["name"] in made
        ):
            continue
        extra = {**limits(action), "recharge": None, "uses": None}
        names = []
        if found := re.search(r"makes one ([A-Z][\w' -]*?) attack", action["desc"]):
            names = re.split(r" or ", found.group(1))
        elif found := re.match(r"The [\w ]+? uses ([A-Z][\w' -]*?)\.", action["desc"]):
            names = [found.group(1)]
        by_name = {}
        for a in attacks:
            by_name.setdefault(a["name"].lower(), a)
        bases = [by_name[n.lower()] for n in names if n.lower() in by_name]
        for i, base in enumerate(bases):
            attacks.append(
                {
                    **base,
                    "id": f"L-{action['name']}{f'-{i + 1}' if i else ''}"[:36],
                    "name": f"{action['name']} ({base['name']})",
                    **extra,
                    "notes": action["desc"][:2000],
                }
            )
        if bases:
            continue
        if found := legendary_spell(action, extra):
            attacks.append(found)
            continue
        attacks.append(
            {
                "id": f"L-{action['name']}"[:36],
                "name": action["name"],
                "kind": "other",
                "ability": "none",
                "damage": "",
                "damage_type": "",
                "add_modifier": False,
                "notes": action["desc"][:2000],
                **extra,
            }
        )
    names = list(dict.fromkeys(a["name"] for a in attacks))
    multi_desc = next((a["desc"] for a in m.get("actions") or [] if a["name"] == "Multiattack"), "")
    steps = []
    for step in multiattack(multi_desc, names):
        first = next(a for a in attacks if a["name"] == step["name"])
        steps.append({"attack_id": first["id"], "count": step["count"]})
    legendary = any(a["action_type"] == "LEGENDARY_ACTION" for a in m.get("actions") or [])
    resistance, in_lair = next(
        (
            (int(r.group(1)), int(r.group(2) or 0))
            for t in m.get("traits") or []
            if (r := re.match(r"Legendary Resistance \((\d+)/Day(?:, or (\d+)/Day in Lair)?",
                              t["name"]))
        ),
        (0, 0),
    )  # fmt: skip
    # Actions that became buttons keep their text in the attack notes only.
    done = {a["name"] for a in attacks} | {a["name"].split(" (")[0] for a in attacks}
    done |= {
        a["name"]
        for a in m.get("actions") or []
        if a["action_type"] == "REACTION" and reaction_feature(a["name"], a["desc"], 0)
    }
    text = [t for t in text if t.split(" — ", 1)[1].split(". ", 1)[0] not in done]
    ri = m.get("resistances_and_immunities") or {}
    keys = lambda items: [i["key"] if isinstance(i, dict) else str(i) for i in items or []][:20]  # noqa: E731
    size = m["size"]
    either = size["key"] == "small" and (
        m["type"]["name"] == "Humanoid" or m["name"] in MEDIUM_OR_SMALL
    )
    if either:
        size = {"key": "medium", "name": "Medium or Small"}
    header = f"{size['name']} {m['type']['name']}, {m.get('alignment') or ''}".strip(", ")
    dice = m.get("hit_dice") or "—"
    # Open5e's armor_detail says "natural armor" for everyone: SRD 5.2 gives no armor.
    hp_line = f"HP {m['hit_points']} ({dice}) · AC {m['armor_class']}"
    langs = (m.get("languages") or {}).get("as_string") or ""
    notes = "\n\n".join(x for x in [header, hp_line, *text] if x)
    features = [trait_feature(t, i) for i, t in enumerate((m.get("traits") or [])[:150])]
    for i, action in enumerate(m.get("actions") or []):
        if action["action_type"] == "REACTION" and not action.get("attacks"):
            if found := reaction_feature(action["name"], action["desc"], i):
                features.append(found)
    senses = ", ".join(
        f"{label} {m[key]} ft"
        for key, label in (
            ("darkvision_range", "Darkvision"),
            ("blindsight_range", "Blindsight"),
            ("tremorsense_range", "Tremorsense"),
            ("truesight_range", "Truesight"),
        )
        if m.get(key)
    )
    if m.get("passive_perception"):
        senses = f"{senses}, Passive Perception {m['passive_perception']}".strip(", ")
    sheet = {
        "kind": "npc",
        "source": m["key"],
        "cr": cr_text(cr),
        "creature_type": m["type"]["name"].lower(),
        "size": size["key"]
        if size["key"] in ("tiny", "small", "medium", "large", "huge", "gargantuan")
        else "medium",
        "abilities": scores,
        "save_proficiencies": saves,
        "skills": skills,
        "ac": m["armor_class"],
        "speed": int((m.get("speed") or {}).get("walk") or 30),
        "initiative_bonus": (m.get("initiative_bonus") or mods["dex"]) - mods["dex"],
        "hp": {"current": m["hit_points"], "max": m["hit_points"], "temp": 0},
        "attacks": attacks[:50],
        "multiattack": steps,
        "multiattack_note": multi_desc[:120],
        "legendary_uses": 3 if legendary else 0,
        "legendary_resistance": min(6, resistance),
        **({"legendary_resistance_lair": min(6, in_lair)} if in_lair else {}),
        **({"spellcasting": casting} if (casting := spellcasting(m.get("actions") or [])) else {}),
        **({"spells": spells} if (spells := monster_spells(m.get("actions") or [])) else {}),
        "resistances": keys(ri.get("damage_resistances")),
        "immunities": keys(ri.get("damage_immunities")),
        "vulnerabilities": keys(ri.get("damage_vulnerabilities")),
        "condition_immunities": keys(ri.get("condition_immunities")),
        "v": 2,
        "features": features,
        "notes": notes[:20000],
        "alignment": (m.get("alignment") or "")[:120],
        "senses": senses[:120],
        "languages": langs[:300],
    }
    return {
        "key": m["key"],
        "name": m["name"],
        "cr": cr_text(cr),
        "type": m["type"]["name"].lower(),
        "size": size["key"],
        # Only creatures that fly, swim, climb or burrow (Wild Shape reads it).
        **({"speeds": speeds(m)} if speeds(m) else {}),
        "sheet": sheet,
    }


def speeds(m: dict) -> dict[str, int]:
    """Speeds other than walking (fly, swim, climb, burrow), in feet."""
    raw = m.get("speed") or {}
    return {k: int(v) for k, v in raw.items() if k in ("fly", "swim", "climb", "burrow") and v}


def upcast(s: dict) -> str:
    """Dice added per slot level above the spell's, from the next level's damage."""
    base = re.fullmatch(r"(\d+)d(\d+)", (s.get("damage_roll") or "").strip())
    nxt = next(
        (o for o in s.get("casting_options") or [] if o["type"] == f"slot_level_{s['level'] + 1}"),
        None,
    )
    if not base or not nxt or not nxt.get("damage_roll"):
        return ""
    up = re.fullmatch(r"(\d+)d(\d+)", nxt["damage_roll"].strip())
    if not up or up.group(2) != base.group(2) or int(up.group(1)) <= int(base.group(1)):
        return ""
    return f"{int(up.group(1)) - int(base.group(1))}d{base.group(2)}"


def heal_kind(desc: str) -> str:
    if "Temporary Hit Points" in desc and "gain" in desc:
        return "temp"
    return "healing" if "regains" in desc and "Hit Points" in desc else ""


CASTING = {"action": "action", "bonus-action": "bonus", "reaction": "reaction"}


def _number(word: str) -> int:
    return int(word) if word.isdigit() else NUMBERS[word.lower()]


def targets(s: dict, has_area: bool) -> dict:
    """How many creatures the spell targets, and how that grows with the slot or (cantrips)
    the character's level, read from the text. 0 = any number or an area."""
    desc, higher = s["desc"], s.get("higher_level") or ""
    out = {"targets": 0, "upcast_targets": 0, "cantrip_scaling": "dice"}
    if m := UP_TO_RE.search(desc):
        out["targets"] = _number(m.group(1))
    elif not has_area and (m := COUNT_RE.search(desc)):
        out["targets"] = _number(m.group(1))
    elif not has_area and ONE_RE.search(desc.split("\n")[0]):
        out["targets"] = 1
    if out["targets"] and (m := MORE_RE.search(higher)):
        out["upcast_targets"] = _number(m.group(1))
    if s["level"] == 0 and re.search(r"\bbeams?\b", higher, re.I):
        out["cantrip_scaling"] = "targets"
    return out


def spell_range(s: dict) -> int | None:
    text = (s.get("range_text") or "").lower()
    if text == "self":
        return 0
    if text == "touch":
        return 5
    if not s.get("range") or s.get("range_unit") != "feet":
        return None
    # Miles away (Sending, Teleport…): no range limit for targeting.
    return int(s["range"]) if int(s["range"]) <= 5000 else None


def spell(s: dict) -> dict:
    desc = s["desc"] + (
        f"\n\nAt higher levels: {s['higher_level']}" if s.get("higher_level") else ""
    )
    save = ABILITY.get((s.get("saving_throw_ability") or "").lower())
    data = {
        "id": s["key"][:36],
        "name": s["name"],
        "level": s["level"],
        "prepared": True,
        "concentration": bool(s.get("concentration")),
        "ritual": bool(s.get("ritual")),
        "attack": bool(s.get("attack_roll")),
        "save": save,
        "half_on_save": "half as much damage" in s["desc"],
        "damage": (s.get("damage_roll") or "").replace(" ", "")[:80],
        "damage_type": ((s.get("damage_types") or [""])[0] or "")[:120],
        "upcast": upcast(s),
        "duration": (s.get("duration") or "")[:120],
        "description": desc[:4000],
        "effects": [
            {"to": to, "effect": PRESETS[key].model_dump()}
            for to, key in [SPELL_EFFECTS.get(s["name"], ("", ""))]
            if key
        ],
        "heal": heal_kind(s["desc"]),
        "add_modifier": "plus your spellcasting ability modifier" in s["desc"],
        "casting_time": CASTING.get(s.get("casting_time") or "", "long"),
        "range_ft": spell_range(s),
        "area": line(s["desc"])
        or (
            {"shape": s["shape_type"], "size_ft": int(s["shape_size"])}
            if s.get("shape_type") and s.get("shape_size")
            else area(s["desc"])
        ),
    }
    data |= targets(s, data["area"] is not None)
    data |= SPELL_FIXES.get(s["name"], {})
    data |= SPELL_AUDIT.get(s["name"], {})
    data["school"] = (s.get("school") or {}).get("name", "")
    return {
        "key": s["key"],
        "name": s["name"],
        "level": s["level"],
        "school": (s.get("school") or {}).get("name", ""),
        "classes": [c["name"] for c in s.get("classes") or []],
        "spell": data,
    }


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    spells = sorted((spell(s) for s in load("spells")), key=lambda x: (x["level"], x["name"]))
    SPELLS.update({s["name"].lower(): s for s in spells})
    monsters = sorted((monster(m) for m in load("creatures")), key=lambda x: x["name"])
    raw_items = load("items")
    index = item_index(raw_items)
    raw_classes = load("classes")

    def sub_of(c: dict) -> str | None:
        parent = c["subclass_of"]
        return parent.get("key") if isinstance(parent, dict) else parent

    classes = [
        parse_class(c, [s for s in raw_classes if sub_of(s) == c["key"]], index)
        for c in sorted(raw_classes, key=lambda c: c["name"])
        if not sub_of(c)
    ]
    feats = [parse_feat(f) for f in sorted(load("feats"), key=lambda f: f["name"])]
    feat_keys = {f["name"].lower(): f["key"] for f in feats}
    origins = {
        "species": [parse_species(s) for s in sorted(load("species"), key=lambda s: s["name"])],
        "backgrounds": [
            parse_background(b, feat_keys, index)
            for b in sorted(load("backgrounds"), key=lambda b: b["name"])
        ],
        "feats": feats,
    }
    items = apply_audit(parse_items(raw_items, load("magicitems")))
    outputs = (
        ("monsters", monsters),
        ("spells", spells),
        ("classes", classes),
        ("origins", origins),
        ("items", items),
    )
    for name, items in outputs:
        path = OUT / f"{name}.json"
        path.write_text(
            json.dumps(items, ensure_ascii=False, separators=(",", ":")), encoding="utf8"
        )
        print(f"{path}: {len(items)} entries", file=sys.stderr)


if __name__ == "__main__":
    main()
