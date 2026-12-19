"""Item audit (rules depth stage 11): how much of each SRD item Frolls resolves, and the data
that makes it work. Applied to the compendium by `apply_item_audit.py` (in place) and by the
importer; the report is `docs/design/item-audit.md` (`item_audit.py`).

`ITEM_AUDIT` is keyed by item key. `like` (only here, resolved when applied) copies the
weapon or armor data, kind and weight of a base item (Mace of Disruption: a Mace). Items of
the audited groups without an entry get a default (`default_audit`): plain weapons, armor and
shields are fully automatic, gear and tools narrative.
"""

from srd_magic import MAGIC_AUDIT
from srd_wondrous import WONDROUS_AUDIT

P = "srd-2024_"

# Stage 11a: weapons, armor, shields, ammunition, gear, tools, plain focuses; 11b: wondrous
# items (`srd_wondrous.py`); 11c: wands, staffs, rods, potions, oils, scrolls (`srd_magic.py`).
AUDITED_KINDS = {
    "weapon", "armor", "shield", "ammo", "gear", "tool", "wondrous", "consumable", "focus",
}  # fmt: skip

NARRATIVE = {"automation": "narrative"}
FULL = {"automation": "full"}

DAMAGE_TYPES = [
    "acid", "bludgeoning", "cold", "fire", "force", "lightning", "necrotic", "piercing",
    "poison", "psychic", "radiant", "slashing", "thunder",
]  # fmt: skip
RESISTANCE_ARMOR = [
    "acid", "cold", "fire", "force", "lightning", "necrotic", "poison", "psychic", "radiant",
    "thunder",
]  # fmt: skip
DRAGON_TYPES = ["acid", "cold", "fire", "lightning", "poison"]
CREATURE_TYPES = [
    "aberration", "beast", "celestial", "construct", "dragon", "elemental", "fey", "fiend",
    "giant", "humanoid", "monstrosity", "ooze", "plant", "undead",
]  # fmt: skip


def passive(name: str, *modifiers: dict, **fields: object) -> dict:
    return {"passive": {"name": name, "rounds": None, "modifiers": list(modifiers), **fields}}


def thrown(formula: str, damage_type: str, **fields: object) -> dict:
    """A flask thrown instead of one attack: a Dexterity save against 8 + Dexterity modifier
    + proficiency."""
    return {
        "kind": "consumable",
        "use": {"kind": "save", "formula": formula, "damage_type": damage_type, "save": "dex",
                "dc_ability": "dex", "half_on_save": False, "cost": "action",
                "target": "creature", "consume": True, **fields},
    }  # fmt: skip


ATTACK_INSTEAD = (
    "It replaces one attack of the Attack action; here it takes the whole action, the GM "
    "gives back the other attacks."
)
LIFE_STEALING = {
    "automation": "partial",
    "extra_damage": [{"formula": "15", "type": "necrotic", "on20": True}],
    "by_hand": "No extra damage to Constructs and Undead; you gain Temporary Hit Points equal "
    "to the Necrotic damage taken.",
}
SHARPNESS = {
    "automation": "partial",
    "extra_damage": [{"formula": "14", "type": "slashing", "on20": True}],
    "by_hand": "On a 20 the target also gains 1 Exhaustion level; damage dice against objects "
    "are maximized.",
}
WOUNDING = {
    "automation": "partial",
    "extra_damage": [{"formula": "2d6", "type": "necrotic"}],
    "by_hand": "The target makes a DC 15 Constitution save or can't regain Hit Points for 1 "
    "hour (save again at the end of each of its turns).",
}
VICIOUS = {"automation": "full", "extra_damage": [{"formula": "2d6"}]}
FLAMES = "Flame Tongue"
DANCING = {
    "automation": "manual",
    "by_hand": "Tossed with a Bonus Action, it flies and attacks with your attack roll, up to "
    "four times: roll those attacks from the sheet.",
}
VORPAL = {
    "automation": "partial",
    "by_hand": "It ignores Resistance to Slashing damage. On a 20 it cuts off a head (or "
    "deals an extra 30 Slashing damage), Legendary Resistance can avoid it.",
}
BERSERKER = {
    "automation": "partial",
    **passive("Berserker", hp_max="{lv}", vars={"lv": {"of": "level"}}),
    "by_hand": "Curse: Disadvantage with other weapons; when damaged, a DC 15 Wisdom save or "
    "go berserk.",
}
DEMON_ARMOR = {
    "automation": "partial",
    "by_hand": "Unarmed Strikes deal 1d8 Slashing with +1 to attack and damage; Disadvantage "
    "against demons; the curse keeps it on.",
}


def flame_tongue(key: str) -> dict:
    """Flame Tongue: a Bonus Action lights the flames, +2d6 Fire with this weapon until
    dismissed (removing the effect)."""
    return {
        "automation": "full",
        "use": {"kind": "effect", "cost": "bonus", "target": "self", "consume": False,
                "effects": [{"to": "self", "effect": {
                    "name": FLAMES, "duration": "until dismissed", "rounds": None,
                    "modifiers": [{"kind": "damage_dice", "dice": "2d6", "types": ["fire"],
                                   "filter": {"rolls": ["attack"], "items": [key]}}]}}]},
    }  # fmt: skip


def slaying(creature: str) -> dict:
    return {
        "kind": "ammo",
        "automation": "manual",
        "by_hand": f"A {creature} it damages makes a DC 17 Constitution save: an extra 6d10 "
        "Force damage, half on a success; then the ammunition is no longer magical.",
    }


# Families of items with one entry per weapon, matched by key prefix.
ITEM_FAMILIES = {
    "flame-tongue-": flame_tongue,
    "vicious-": lambda key: VICIOUS,
    "dancing-": lambda key: DANCING,
    "vorpal-": lambda key: VORPAL,
    "berserker-": lambda key: BERSERKER,
    "demon-": lambda key: DEMON_ARMOR,
}
ITEM_SUFFIXES = {
    "-of-life-stealing": LIFE_STEALING,
    "-of-sharpness": SHARPNESS,
    "-of-wounding": WOUNDING,
}

ITEM_AUDIT: dict[str, dict] = {
    # --- Plain gear with rules ---------------------------------------------------------------
    P + "acid": {**thrown("2d6", "acid"), "automation": "partial", "by_hand": ATTACK_INSTEAD},
    P + "alchemists-fire": {
        **thrown("1d4", "fire"),
        "automation": "partial",
        "by_hand": "The target also starts burning (1d4 Fire at the start of each of its turns "
        "until put out). " + ATTACK_INSTEAD,
    },
    P + "holy-water": {
        **thrown("2d8", "radiant", creature_types=["fiend", "undead"]),
        "automation": "partial",
        "by_hand": ATTACK_INSTEAD,
    },
    P + "net": {
        **thrown("", "", effects=[{"to": "targets", "max_size": "large", "effect": {
            "name": "Net", "duration": "until it escapes", "rounds": None,
            "modifiers": [{"kind": "condition", "types": ["restrained"]}],
            "escape_dc": 10}}]),  # fmt: skip
        "automation": "partial",
        "by_hand": ATTACK_INSTEAD + " Cutting the net (15 Slashing damage) also frees it.",
    },
    P + "torch": {
        "kind": "weapon",
        "weapon": {"category": "simple", "melee": True, "damage": "1", "damage_type": "fire"},
        "automation": "partial",
        "by_hand": "It deals exactly 1 Fire damage: take the ability modifier off. It sheds "
        "light.",
    },
    P + "oil": {
        "automation": "manual",
        "by_hand": "Thrown (Dexterity save): covered in oil, +5 Fire damage the next time it "
        "takes Fire damage; spilled, it burns for 2 rounds (5 Fire).",
    },
    P + "ball-bearings": {
        "automation": "manual",
        "by_hand": "A creature entering the 10-foot square makes a DC 10 Dexterity save or has "
        "the Prone condition.",
    },
    P + "caltrops": {
        "automation": "manual",
        "by_hand": "A creature entering the 5-foot square makes a DC 15 Dexterity save or "
        "takes 1 Piercing damage and its Speed is 0 until the start of its next turn.",
    },
    P + "hunting-trap": {
        "automation": "manual",
        "by_hand": "DC 13 Dexterity save or 1d4 Piercing damage and Speed 0; escaping takes a "
        "DC 13 Strength (Athletics) check.",
    },
    P + "manacles": {
        "automation": "manual",
        "by_hand": "Binding takes a DC 13 Dexterity (Sleight of Hand) check; bound: "
        "Disadvantage on attack rolls (Restrained if chained).",
    },
    P + "healers-kit": {
        "automation": "manual",
        "by_hand": "Ten uses: one stabilizes a creature at 0 Hit Points without a check.",
    },
    P + "poison-basic": {
        "automation": "manual",
        "by_hand": "Coats a weapon or three pieces of ammunition for 1 minute: +1d4 Poison "
        "damage on the next Piercing or Slashing damage.",
    },
    # --- Magic armor ---------------------------------------------------------------------------
    P + "1-armor": FULL,
    P + "2-armor": FULL,
    P + "3-armor": FULL,
    P + "1-shield": FULL,
    P + "2-shield": FULL,
    P + "3-shield": FULL,
    P + "adamantine-armor": {"automation": "full", **passive("Adamantine Armor", {
        "kind": "no_crit"})},
    P + "mithral-armor": {"automation": "full",
                          "armor_patch": {"str_req": None, "stealth_dis": False}},
    P + "armor-of-resistance": {"automation": "full", **passive(
        "Armor of Resistance", {"kind": "resist", "chosen": True},
        choose={"kind": "damage_type", "options": RESISTANCE_ARMOR})},
    P + "armor-of-vulnerability": {
        "automation": "partial",
        **passive("Armor of Vulnerability", {"kind": "resist", "chosen": True},
                  {"kind": "vulnerable", "unchosen": True},
                  choose={"kind": "damage_type",
                          "options": ["bludgeoning", "piercing", "slashing"]}),
        "by_hand": "The curse keeps the Vulnerabilities after the armor is removed, until "
        "Remove Curse.",
    },
    P + "armor-of-invulnerability": {
        "like": P + "plate-armor",
        "automation": "partial",
        **passive("Armor of Invulnerability",
                  {"kind": "resist", "types": ["bludgeoning", "piercing", "slashing"]}),
        "by_hand": "Metal Shell (once per dawn, Magic action): Immunity to Bludgeoning, "
        "Piercing and Slashing for 10 minutes.",
    },
    P + "dragon-scale-mail": {
        "like": P + "scale-mail",
        "automation": "partial",
        **passive("Dragon Scale Mail", {"kind": "resist", "chosen": True},
                  choose={"kind": "damage_type", "options": DRAGON_TYPES}),
        "by_hand": "Advantage on saves against Dragons' breath weapons; once per dawn, sense "
        "the closest dragon of its kind.",
    },
    P + "dwarven-half-plate": {
        "automation": "partial",
        "by_hand": "A Reaction reduces a forced move along the ground by up to 10 feet.",
    },
    P + "dwarven-plate": {
        "automation": "partial",
        "by_hand": "A Reaction reduces a forced move along the ground by up to 10 feet.",
    },
    P + "elven-chain-mail": FULL,
    P + "elven-chain-shirt": FULL,
    P + "glamoured-studded-leather": {
        "like": P + "studded-leather-armor",
        "automation": "full",
        "by_hand": "",
    },
    P + "half-plate-armor-of-etherealness": {
        "automation": "manual",
        "by_hand": "Once per dawn, a Magic action gives the Etherealness spell's effect.",
    },
    P + "plate-armor-of-etherealness": {
        "automation": "manual",
        "by_hand": "Once per dawn, a Magic action gives the Etherealness spell's effect.",
    },
    P + "animated-shield": {
        "like": P + "shield",
        "automation": "partial",
        "by_hand": "A Bonus Action animates it for 1 minute: it protects you with your hands "
        "free.",
    },
    P + "arrow-catching-shield": {
        "like": P + "shield",
        "bonus_ac": 0,
        "automation": "partial",
        **passive("Arrow-Catching Shield",
                  {"kind": "ac_bonus", "value": 2, "filter": {"attacks": ["ranged"]}}),
        "by_hand": "A Reaction makes you the target of a ranged attack against a creature "
        "within 5 feet of you.",
    },
    P + "shield-of-missile-attraction": {
        "like": P + "shield",
        "automation": "manual",
        "by_hand": "Resistance to damage from Ranged weapon attacks; the curse makes you the "
        "target of ranged weapon attacks within 10 feet.",
    },
    P + "spellguard-shield": {
        "like": P + "shield",
        "automation": "full",
        **passive("Spellguard Shield",
                  {"kind": "advantage", "filter": {"rolls": ["save"], "magical": True}},
                  {"kind": "disadvantage", "against": True,
                   "filter": {"rolls": ["attack"], "attacks": ["spell"]}}),
    },
    # --- Magic weapons ---------------------------------------------------------------------------
    P + "1-weapon": FULL,
    P + "2-weapon": FULL,
    P + "3-weapon": FULL,
    # Equipped, it gives each weapon with the Ammunition property one more attack that
    # spends it (stage 11c).
    P + "ammunition-plus-one": {"kind": "ammo", "automation": "full"},
    P + "ammunition-plus-two": {"kind": "ammo", "automation": "full"},
    P + "ammunition-plus-three": {"kind": "ammo", "automation": "full"},
    **{P + f"ammunition-of-{c}-slaying": slaying(c.title()) for c in CREATURE_TYPES},
    P + "dagger-of-venom": {
        "like": P + "dagger",
        "automation": "partial",
        "by_hand": "Once per dawn, a Bonus Action coats it: the next hit forces a DC 15 "
        "Constitution save, 2d10 Poison damage and Poisoned for 1 minute on a failure.",
    },
    P + "defender": {
        "automation": "partial",
        "bonus_ac": 0,
        "by_hand": "On the first attack of each turn, move some of the +3 to your AC until the "
        "start of your next turn (change the bonuses by hand).",
    },
    P + "dragon-slayer": {
        "bases": "weapons",
        "automation": "full",
        "extra_damage": [{"formula": "3d6", "vs": ["dragon"]}],
    },
    P + "dwarven-thrower": {
        "like": P + "warhammer",
        "automation": "partial",
        "by_hand": "Thrown (20/60 ft): a ranged hit deals an extra 1d8 Force damage (2d8 "
        "against Giants), then it flies back.",
    },
    P + "frost-brand": {
        "automation": "partial",
        "extra_damage": [{"formula": "1d6", "type": "cold"}],
        **passive("Frost Brand", {"kind": "resist", "types": ["fire"]}),
        "by_hand": "Light in freezing temperatures; once per hour, put out nonmagical flames "
        "within 30 feet when drawn.",
    },
    P + "giant-slayer": {
        "automation": "partial",
        "extra_damage": [{"formula": "2d6", "vs": ["giant"]}],
        "by_hand": "A Giant it hits makes a DC 15 Strength save or has the Prone condition.",
    },
    P + "hammer-of-thunderbolts": {
        "automation": "manual",
        "by_hand": "Charges: thrown (20/60 ft), a hit stuns creatures within 30 feet (DC 17 "
        "Constitution); Giant's Bane with a Belt of Giant Strength (stage 11c).",
    },
    P + "holy-avenger": {
        "automation": "full",
        "extra_damage": [{"formula": "2d10", "type": "radiant", "vs": ["fiend", "undead"]}],
        **passive("Holy Avenger",
                  {"kind": "advantage", "filter": {"rolls": ["save"], "magical": True}},
                  aura={"radius_ft": 10, "scale": "radius"},
                  vars={"radius": {"of": "paladin", "steps": {"0": 10, "17": 30}}}),
    },
    P + "javelin-of-lightning": {
        "like": P + "javelin",
        "automation": "partial",
        "by_hand": "A hit may deal Lightning instead of Piercing. Once per dawn, thrown as a "
        "120-foot Line: DC 13 Dexterity save, 4d6 Lightning, half on a success.",
    },
    P + "luck-blade": {
        "automation": "partial",
        "by_hand": "Once per dawn, reroll a failed D20 Test; Wish from its charges (1d3).",
    },
    P + "mace-of-disruption": {
        "like": P + "mace",
        "automation": "partial",
        "extra_damage": [{"formula": "2d6", "type": "radiant", "vs": ["fiend", "undead"]}],
        "by_hand": "A Fiend or Undead left with 25 Hit Points or fewer makes a DC 15 Wisdom "
        "save or is destroyed (Frightened until the end of your next turn on a success).",
    },
    P + "mace-of-smiting": {
        "like": P + "mace",
        "automation": "partial",
        "extra_damage": [
            {"formula": "2", "vs": ["construct"]},
            {"formula": "7", "type": "bludgeoning", "on20": True},
            {"formula": "7", "type": "bludgeoning", "on20": True, "vs": ["construct"]},
        ],
        "by_hand": "+2 more to hit Constructs; a Construct left with 25 Hit Points or fewer "
        "after a 20 is destroyed.",
    },
    P + "mace-of-terror": {
        "like": P + "mace",
        "automation": "manual",
        "by_hand": "Charges: a Magic action frightens creatures of your choice within 30 feet "
        "(DC 15 Wisdom, 1 minute, save at the end of each turn) (stage 11c).",
    },
    P + "nine-lives-stealer": {
        "automation": "partial",
        "by_hand": "On a 20 against a creature with fewer than 100 Hit Points: DC 15 "
        "Constitution save or it dies (charges 1d8 + 1; Constructs and Undead succeed).",
    },
    P + "oathbow": {
        "automation": "manual",
        "by_hand": "Sworn enemy: Advantage, no cover or long range penalty, +3d6 Piercing; "
        "Disadvantage with other weapons.",
    },
    P + "scimitar-of-speed": {
        "like": P + "scimitar",
        "automation": "partial",
        "by_hand": "One attack with it as a Bonus Action on each of your turns.",
    },
    P + "sun-blade": {
        "like": P + "longsword",
        "weapon_patch": {"damage_type": "radiant", "properties": ["finesse"]},
        "automation": "partial",
        "extra_damage": [{"formula": "1d8", "type": "radiant", "vs": ["undead"]}],
        "by_hand": "The blade is lit with a Bonus Action; it sheds sunlight (15-30 feet).",
    },
    P + "trident-of-fish-command": {
        "like": P + "trident",
        "automation": "manual",
        "by_hand": "Charges: cast Dominate Beast (DC 15) on a Beast with a Swim Speed (stage "
        "11c).",
    },
    P + "weapon-of-warning": {
        "automation": "partial",
        **passive("Weapon of Warning", {"kind": "advantage", "filter": {"rolls": ["initiative"]}},
                  aura={"radius_ft": 30}),
        "by_hand": "It wakes you and your allies within 30 feet from natural sleep when "
        "combat begins.",
    },
    # --- Plain focuses ---------------------------------------------------------------------------
    P + "druidic-focus-sprig-of-mistletoe": NARRATIVE,
    P + "druidic-focus-wooden-staff": NARRATIVE,
    P + "druidic-focus-yew-wand": NARRATIVE,
    **WONDROUS_AUDIT,
    **MAGIC_AUDIT,
}


def audited(entry: dict) -> bool:
    """Whether an item belongs to the audited groups (all of them since stage 11c)."""
    return entry["kind"] in AUDITED_KINDS


def fix_for(key: str) -> dict:
    """The audit data of an item key: its own entry, else its family's."""
    if key in ITEM_AUDIT:
        return ITEM_AUDIT[key]
    slug = key.removeprefix(P)
    for prefix, make in ITEM_FAMILIES.items():
        if slug.startswith(prefix):
            return make(key)
    for suffix, data in ITEM_SUFFIXES.items():
        if slug.endswith(suffix):
            return data
    return {}


def default_audit(entry: dict) -> dict:
    """Plain weapons, armor and shields are fully automatic; gear and tools narrative."""
    if entry.get("weapon") or entry.get("armor"):
        return FULL
    return NARRATIVE


def apply_audit(items: list[dict]) -> list[dict]:
    """The items with the audit applied (pure: new list and entries). Duplicate keys keep
    the entry with bases."""
    by_key = {i["key"]: i for i in items}
    seen: dict[str, dict] = {}
    for i in items:
        if i["key"] not in seen or i.get("bases"):
            seen[i["key"]] = i
    out = []
    for raw in items:
        if seen[raw["key"]] is not raw:
            continue
        entry = dict(raw)
        fix = dict(fix_for(entry["key"]))
        if not fix and not audited(entry):
            out.append(entry)
            continue
        like = fix.pop("like", None)
        if like:
            base = by_key[like]
            for k in ("weapon", "armor", "kind", "weight"):
                if base.get(k) is not None:
                    entry[k] = base[k]
            if base.get("weapon") is not None:
                # The kind of weapon it is (Weapon Mastery).
                entry["weapon"] = {**base["weapon"], "base": like}
        patch = fix.pop("weapon_patch", None)
        if fix.get("bases") == "weapons":
            fix["bases"] = by_key[P + "giant-slayer"]["bases"]
        entry |= fix
        if patch and entry.get("weapon"):
            entry["weapon"] = {**entry["weapon"], **patch}
        if not entry.get("automation"):
            entry |= default_audit(entry)
        out.append(entry)
    return out
