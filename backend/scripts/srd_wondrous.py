"""Item audit, stage 11b: the wondrous items (rings, cloaks, boots, amulets…). Merged into
`ITEM_AUDIT` by `srd_items.py`; wondrous items without an entry are narrative."""

P = "srd-2024_"

NARRATIVE = {"automation": "narrative"}
FULL = {"automation": "full"}
RESISTANCE_TYPES = [
    "acid", "cold", "fire", "force", "lightning", "necrotic", "poison", "psychic", "radiant",
    "thunder",
]  # fmt: skip
SUMMON = (
    "It summons a creature: place its token from the compendium; it acts right after you "
    "and obeys you."
)


def passive(name: str, *modifiers: dict, **fields: object) -> dict:
    return {"passive": {"name": name, "rounds": None, "modifiers": list(modifiers), **fields}}


def spells(*keys: str, charges: int = 1, **fields: object) -> dict:
    """Spells the item casts, each for `charges` of its charges."""
    return {"spells": [{"spell": P + k, "charges": charges, **fields} for k in keys]}


def dawn(n: int = 1, regain: str = "") -> dict:
    """Uses that come back at dawn (`regain` dice of them, all without)."""
    return {"charges": {"max": n, "used": 0, "reset": "dawn", "regain": regain}}


def score(ability: str, value: int, name: str) -> dict:
    return {"automation": "full", **passive(name, {
        "kind": "ability_set", "value": value, "filter": {"abilities": [ability]}})}


def adv(name: str, *skills: str) -> dict:
    return passive(name, {"kind": "advantage", "filter": {"skills": list(skills)}})


SPELL_SAVES = {"kind": "advantage", "filter": {"rolls": ["save"], "magical": True}}
CONDITION = "condition"


def gives(*conditions: str) -> dict:
    return {"kind": CONDITION, "types": list(conditions)}


def repeat(ability: str, dc: int) -> list[dict]:
    return [{"on": "turn_end", "save": {"ability": ability, "dc": dc}, "end_on_save": True}]


def save_use(ability: str, dc: int, formula: str = "", damage_type: str = "", **fields) -> dict:
    return {"use": {"kind": "save", "save": ability, "dc": dc, "formula": formula,
                    "damage_type": damage_type, "cost": "action", "target": "creature",
                    "consume": False, **fields}}  # fmt: skip


MINUTE = {"duration": "1 minute", "rounds": 10}
DISMISSED = {"duration": "until dismissed", "rounds": None}


def summon(creature: str) -> dict:
    return {"automation": "manual", "by_hand": f"{SUMMON} ({creature})"}


BELT = "Belt of Giant Strength"
MANUAL_SCORE = "Studying it raises the score by 2 (maximum 30): change it on the sheet."

WONDROUS_AUDIT: dict[str, dict] = {
    # --- Scores ---------------------------------------------------------------------------
    P + "amulet-of-health": score("con", 19, "Amulet of Health"),
    P + "gauntlets-of-ogre-power": score("str", 19, "Gauntlets of Ogre Power"),
    P + "headband-of-intellect": score("int", 19, "Headband of Intellect"),
    P + "belt-of-giant-strength-hill": score("str", 21, BELT),
    P + "belt-of-giant-strength-frost-or-stone": score("str", 23, BELT),
    P + "belt-of-giant-strength-fire": score("str", 25, BELT),
    P + "belt-of-giant-strength-cloud": score("str", 27, BELT),
    P + "belt-of-giant-strength-storm": score("str", 29, BELT),
    P + "belt-of-dwarvenkind": {
        "automation": "partial",
        **passive("Belt of Dwarvenkind",
                  {"kind": "ability_bonus", "value": 2, "filter": {"abilities": ["con"]}},
                  {"kind": "resist", "types": ["poison"]}),
        "by_hand": "Advantage on saves against Poisoned and on Persuasion with dwarves; "
        "Darkvision and Poison Resistance only for those who aren't dwarves.",
    },
    **{P + k: {"automation": "manual", "by_hand": MANUAL_SCORE} for k in (
        "manual-of-bodily-health", "manual-of-gainful-exercise", "manual-of-quickness-of-action",
        "tome-of-clear-thought", "tome-of-leadership-and-influence", "tome-of-understanding",
    )},  # fmt: skip
    # --- Defenses -------------------------------------------------------------------------
    P + "cloak-of-protection": FULL,
    P + "ring-of-protection": FULL,
    P + "bracers-of-defense": {
        "automation": "full", "unarmored": True,
        **passive("Bracers of Defense", {"kind": "ac_bonus", "value": 2}),
    },  # fmt: skip
    P + "robe-of-the-archmagi": {"automation": "full", **passive(
        "Robe of the Archmagi", {"kind": "ac_base", "value": 15}, SPELL_SAVES,
        {"kind": "dc_bonus", "value": 2},
        {"kind": "roll_bonus", "value": 2, "filter": {"rolls": ["attack"], "attacks": ["spell"]}},
    )},  # fmt: skip
    P + "mantle-of-spell-resistance": {"automation": "full",
                                       **passive("Mantle of Spell Resistance", SPELL_SAVES)},
    P + "ring-of-spell-turning": {
        "automation": "partial",
        **passive("Ring of Spell Turning", SPELL_SAVES),
        "by_hand": "A successful save against a spell of level 7 or lower: no effect on you; "
        "a single-target spell can be turned back on its caster with a Reaction.",
    },
    P + "scarab-of-protection": {
        "automation": "partial",
        **passive("Scarab of Protection", SPELL_SAVES),
        "use": {"kind": "succeed", "on": "save_failed", "cost": "reaction",
                "attack": {"schools": ["necromancy"]}},
        "by_hand": "Also against harmful effects of Undead; it crumbles when its last charge "
        "is spent.",
    },  # fmt: skip
    P + "brooch-of-shielding": {"automation": "full", **passive(
        "Brooch of Shielding", {"kind": "resist", "types": ["force"]},
        {"kind": "ward", "filter": {"spells": [P + "magic-missile"]}})},  # fmt: skip
    P + "periapt-of-proof-against-poison": {"automation": "full", **passive(
        "Periapt of Proof against Poison", {"kind": "immune", "types": ["poison"]},
        {"kind": "condition_immunity", "types": ["poisoned"]})},  # fmt: skip
    P + "ring-of-resistance": {"automation": "full", **passive(
        "Ring of Resistance", {"kind": "resist", "chosen": True},
        choose={"kind": "damage_type", "options": RESISTANCE_TYPES})},  # fmt: skip
    P + "boots-of-the-winterlands": {"automation": "full", **passive(
        "Boots of the Winterlands", {"kind": "resist", "types": ["cold"]})},
    P + "ring-of-warmth": {"automation": "full", **passive(
        "Ring of Warmth", {"kind": "reduce", "dice": "2d8", "types": ["cold"]})},
    P + "ring-of-free-action": {
        "automation": "partial",
        **passive("Ring of Free Action",
                  {"kind": "condition_immunity", "types": ["paralyzed", "restrained"]}),
        "by_hand": "Only magic can't paralyze or restrain you, nor reduce your Speed; "
        "Difficult Terrain costs no extra movement.",
    },
    P + "cloak-of-displacement": {
        "automation": "partial",
        **passive("Cloak of Displacement",
                  {"kind": "disadvantage", "against": True, "filter": {"rolls": ["attack"]}},
                  off_when_hurt=True),
        "by_hand": "It doesn't work while your Speed is 0.",
    },
    P + "ring-of-evasion": {
        "automation": "full",
        "use": {"kind": "succeed", "on": "save_failed", "cost": "reaction",
                "attack": {"abilities": ["dex"]}},
    },  # fmt: skip
    P + "gloves-of-missile-snaring": {
        "automation": "partial",
        "use": {"kind": "reduce", "formula": "1d10+@dex", "on": "hit_by", "cost": "reaction",
                "consume": False, "attack": {"attacks": ["weapon"],
                                             "any_attacks": ["ranged", "thrown"]}},
        "by_hand": "Only with a free hand; reduced to 0, you can catch the missile.",
    },  # fmt: skip
    P + "periapt-of-wound-closure": {
        "automation": "partial",
        **passive("Periapt of Wound Closure",
                  {"kind": "d20_min", "value": 10, "filter": {"rolls": ["save"], "death": True}}),
        "by_hand": "Hit Point Dice spent to heal restore twice as many Hit Points.",
    },
    P + "periapt-of-health": {
        "automation": "partial", **dawn(),
        "use": {"kind": "heal", "formula": "2d4+2", "target": "self", "cost": "action",
                "consume": False},
        "by_hand": "Advantage on saves to avoid or end the Poisoned condition.",
    },  # fmt: skip
    P + "stone-of-good-luck-luckstone": {"automation": "full", **passive(
        "Stone of Good Luck", {"kind": "roll_bonus", "value": 1,
                               "filter": {"rolls": ["check", "save"]}})},  # fmt: skip
    # --- Senses, stealth, speed ----------------------------------------------------------------
    P + "boots-of-elvenkind": {"automation": "full", **adv("Boots of Elvenkind", "stealth")},
    P + "cloak-of-elvenkind": {
        "automation": "partial", **adv("Cloak of Elvenkind", "stealth"),
        "by_hand": "Perception checks to perceive you have Disadvantage.",
    },
    P + "cloak-of-the-bat": {
        "automation": "partial", **adv("Cloak of the Bat", "stealth"),
        "by_hand": "In Dim Light or Darkness: Fly Speed 40 feet, and once per dawn Polymorph "
        "into a Bat.",
    },
    P + "eyes-of-the-eagle": {
        "automation": "partial", **adv("Eyes of the Eagle", "perception"),
        "by_hand": "Only Perception checks that rely on sight.",
    },
    P + "robe-of-eyes": {
        "automation": "partial", **adv("Robe of Eyes", "perception"),
        "by_hand": "Only checks that rely on sight; Darkvision and Truesight 120 feet; Light "
        "or Daylight on it blinds you.",
    },
    P + "boots-of-striding-and-springing": {
        "automation": "partial",
        **passive("Boots of Striding and Springing", {"kind": "speed_min", "value": 30}),
        "by_hand": "Heavy armor and weight don't reduce your Speed; once per turn, jump 30 "
        "feet for 10 feet of movement.",
    },
    P + "boots-of-speed": {
        "automation": "partial",
        "charges": {"max": 1, "used": 0, "reset": "long", "regain": ""},
        "use": {"kind": "effect", "target": "self", "cost": "bonus", "consume": False,
                "effects": [{"to": "self", "effect": {
                    "name": "Boots of Speed", **DISMISSED,
                    "modifiers": [{"kind": "speed_mult", "value": 200}]}}]},
        "by_hand": "Opportunity Attacks against you have Disadvantage; 10 minutes in all per "
        "Long Rest; click again (remove the effect) to stop.",
    },  # fmt: skip
    P + "bracers-of-archery": {
        "automation": "partial",
        **passive("Bracers of Archery", {"kind": "damage_bonus", "value": 2, "filter": {
            "rolls": ["damage"], "items": [P + "longbow", P + "shortbow"]}}),
        "by_hand": "Proficiency with the Longbow and Shortbow.",
    },  # fmt: skip
    P + "ring-of-elemental-command": {
        "automation": "partial",
        **passive("Elemental Bane",
                  {"kind": "advantage", "filter": {"rolls": ["attack"],
                                                   "creature_types": ["elemental"]}},
                  {"kind": "disadvantage", "against": True,
                   "filter": {"rolls": ["attack"], "creature_types": ["elemental"]}}),
        "by_hand": "The plane's benefits, its spells (DC 18, charges) and Elemental Compulsion "
        "(DC 18 Wisdom).",
    },  # fmt: skip
    P + "talisman-of-pure-good": {
        "automation": "partial",
        **passive("Talisman of Pure Good", {"kind": "roll_bonus", "value": 2, "filter": {
            "rolls": ["attack"], "attacks": ["spell"]}}),
        "by_hand": "Pure Rebuke (DC 20 Dexterity, Disadvantage for Fiends and Undead: destroyed "
        "on a failure, 4d6 Psychic on a success); it burns Fiends and Undead that touch it.",
    },  # fmt: skip
    P + "talisman-of-ultimate-evil": {
        "automation": "partial",
        **passive("Talisman of Ultimate Evil", {"kind": "roll_bonus", "value": 2, "filter": {
            "rolls": ["attack"], "attacks": ["spell"]}}),
        "by_hand": "Ultimate End (DC 20 Dexterity, Disadvantage for Celestials: destroyed on a "
        "failure, 4d6 Psychic on a success); it burns others that touch it.",
    },  # fmt: skip
    # --- Spells from items ---------------------------------------------------------------------
    P + "boots-of-levitation": {"automation": "full", **spells("levitate", charges=0)},
    P + "hat-of-disguise": {"automation": "full", **spells("disguise-self", charges=0)},
    P + "helm-of-comprehending-languages": {"automation": "full",
                                            **spells("comprehend-languages", charges=0)},
    P + "ring-of-jumping": {"automation": "full", **spells("jump", charges=0)},
    P + "ring-of-telekinesis": {"automation": "full", **spells("telekinesis", charges=0)},
    P + "ring-of-water-walking": {"automation": "full", **spells("water-walk", charges=0)},
    P + "crystal-ball": {"automation": "full", **spells("scrying", charges=0, dc=17)},
    P + "crystal-ball-of-mind-reading": {
        "automation": "partial", **spells("scrying", charges=0, dc=17),
        "by_hand": "Detect Thoughts (DC 17) through the sensor, without Concentration.",
    },
    P + "crystal-ball-of-telepathy": {
        "automation": "partial", **spells("scrying", charges=0, dc=17),
        "by_hand": "Telepathy through the sensor; Suggestion (DC 17) once per dawn.",
    },
    P + "crystal-ball-of-true-seeing": {
        "automation": "partial", **spells("scrying", charges=0, dc=17),
        "by_hand": "Truesight 120 feet around the sensor.",
    },
    P + "cape-of-the-mountebank": {"automation": "full", **dawn(), **spells("dimension-door")},
    P + "circlet-of-blasting": {"automation": "full", **dawn(),
                                **spells("scorching-ray", attack=5)},
    P + "chime-of-opening": {
        "automation": "full",
        "charges": {"max": 10, "used": 0, "reset": "none", "regain": ""},
        **spells("knock"),
    },
    P + "cloak-of-arachnida": {
        "automation": "partial", **dawn(),
        **passive("Cloak of Arachnida", {"kind": "resist", "types": ["poison"]}),
        **spells("web", dc=13),
        "by_hand": "Climb Speed and Spider Climb; webs don't hold you; its Web fills twice the "
        "area.",
    },
    P + "eyes-of-charming": {
        "automation": "full", **dawn(3), **spells("charm-person", dc=13, upcast=True),
    },
    P + "medallion-of-thoughts": {"automation": "full", **spells("detect-thoughts", dc=13)},
    P + "helm-of-teleportation": {"automation": "full", **spells("teleport")},
    P + "helm-of-telepathy": {
        "automation": "partial", **dawn(2), **spells("detect-thoughts", "suggestion", dc=13),
        "by_hand": "Each spell once per dawn; telepathy 30 feet.",
    },
    P + "ring-of-animal-influence": {
        "automation": "partial",
        **spells("animal-friendship", "fear", "speak-with-animals", dc=13),
        "by_hand": "Its Fear affects only Beasts.",
    },
    P + "ring-of-three-wishes": {
        "automation": "full",
        "charges": {"max": 3, "used": 0, "reset": "none", "regain": ""},
        **spells("wish"),
    },
    P + "cubic-gate": {"automation": "full", **spells("gate", "plane-shift")},
    P + "wind-fan": {
        "automation": "partial", **spells("gust-of-wind", charges=0, dc=13),
        "by_hand": "Each use after the first before dawn: a cumulative 20% chance it tears.",
    },
    P + "necklace-of-fireballs": {
        "automation": "partial",
        "charges": {"max": 6, "used": 0, "reset": "none", "regain": ""},
        **spells("fireball", level=3, dc=15, upcast=True),
        "by_hand": "It has 1d6 + 3 beads: set its charges. Each bead after the first adds 1d6 "
        "(cast it higher).",
    },
    P + "necklace-of-prayer-beads": {
        "automation": "partial", **dawn(6),
        "spells": [
            {"spell": P + "bless", "charges": 1, "cost": "bonus"},
            {"spell": P + "cure-wounds", "charges": 1, "level": 2, "cost": "bonus"},
            {"spell": P + "greater-restoration", "charges": 1, "cost": "bonus"},
            {"spell": P + "shining-smite", "charges": 1, "cost": "bonus"},
            {"spell": P + "guardian-of-faith", "charges": 1, "cost": "bonus"},
            {"spell": P + "wind-walk", "charges": 1, "cost": "bonus"},
        ],
        "by_hand": "Only the beads it has (remove the others when editing the item); each "
        "bead once per dawn.",
    },
    P + "robe-of-stars": {
        "automation": "partial", "bonus_save": 1, **dawn(6, "1d6"),
        **spells("magic-missile", level=5),
        "by_hand": "Its stars come back at dusk; it can carry you to the Astral Plane.",
    },
    P + "ring-of-shooting-stars": {
        "automation": "partial",
        "spells": [
            {"spell": P + "dancing-lights", "charges": 0},
            {"spell": P + "light", "charges": 0},
            {"spell": P + "faerie-fire", "charges": 1},
        ],
        "by_hand": "Lightning Spheres (2 charges) and Shooting Stars (1 to 3 charges, DC 15 "
        "Dexterity, 5d4 Radiant each).",
    },
    P + "cube-of-force": {
        "automation": "partial",
        "charges": {"max": 10, "used": 0, "reset": "dawn", "regain": "1d6"},
        "spells": [
            {"spell": P + "mage-armor", "charges": 1, "dc": 17},
            {"spell": P + "shield", "charges": 1, "dc": 17},
            {"spell": P + "tiny-hut", "charges": 3, "dc": 17},
            {"spell": P + "private-sanctum", "charges": 4, "dc": 17},
            {"spell": P + "resilient-sphere", "charges": 4, "dc": 17},
            {"spell": P + "wall-of-force", "charges": 5, "dc": 17},
        ],
        "by_hand": "Its faces' spells come from its charges; nothing else.",
    },
    P + "dragon-orb": {
        "automation": "partial",
        "spells": [
            {"spell": P + "cure-wounds", "charges": 4, "level": 9},
            {"spell": P + "daylight", "charges": 1},
            {"spell": P + "death-ward", "charges": 2},
            {"spell": P + "detect-magic", "charges": 0},
            {"spell": P + "scrying", "charges": 3, "dc": 18},
        ],
        "by_hand": "Controlling it takes a DC 15 Charisma save (Charmed on a failure); Call "
        "Dragons.",
    },
    P + "helm-of-brilliance": {
        "automation": "partial",
        **passive("Helm of Brilliance", {"kind": "resist", "types": ["fire"]}),
        **spells("daylight", "fireball", "prismatic-spray", "wall-of-fire", charges=0, dc=18),
        "by_hand": "Each spell uses up one of its gems (opal, fire opal, diamond, ruby); "
        "Resistance only while it has a ruby; Diamond Light and Fire Opal flames.",
    },
    # --- Uses ----------------------------------------------------------------------------------
    P + "ring-of-invisibility": {
        "automation": "full",
        "use": {"kind": "effect", "target": "self", "cost": "action", "consume": False,
                "effects": [{"to": "self", "effect": {
                    "name": "Ring of Invisibility", **DISMISSED,
                    "modifiers": [gives("invisible")]}}]},
    },  # fmt: skip
    P + "dust-of-disappearance": {
        "automation": "partial",
        "use": {"kind": "effect", "target": "creature", "cost": "action", "consume": True,
                "effects": [{"to": "targets", "effect": {
                    "name": "Dust of Disappearance", "duration": "2d4 minutes", "rounds": None,
                    "modifiers": [gives("invisible")],
                    "broken_by": ["attack", "cast", "damage"]}}]},
        "by_hand": "Pick yourself and every creature within 10 feet.",
    },  # fmt: skip
    P + "dust-of-sneezing-and-choking": {
        "automation": "partial",
        **save_use("con", 15, consume=True, creature_types=[
            "aberration", "beast", "celestial", "dragon", "fey", "fiend", "giant", "humanoid",
            "monstrosity"],
            effects=[{"to": "targets", "effect": {
                "name": "Sneezing", **MINUTE, "modifiers": [gives("incapacitated")],
                "triggers": repeat("con", 15)}}]),
        "by_hand": "Every creature within 30 feet, you too; they are suffocating; Lesser "
        "Restoration ends it.",
    },  # fmt: skip
    P + "bead-of-force": {
        "automation": "partial",
        **save_use("dex", 15, "5d4", "force", half_on_save=False, consume=True),
        "by_hand": "Each creature in a 10-foot Sphere; those who fail are trapped in a sphere "
        "of force for 1 minute.",
    },
    P + "bag-of-beans": {
        "automation": "partial",
        **save_use("dex", 15, "5d4", "force", consume=True),
        "by_hand": "Dumped beans explode in a 10-foot Sphere (you too); planted, roll on the "
        "table.",
    },
    P + "horn-of-blasting": {
        "automation": "partial",
        **save_use("con", 15, "5d8", "thunder", effects=[{"to": "targets", "effect": {
            "name": "Deafened", **MINUTE, "modifiers": [gives("deafened")]}}]),
        "by_hand": "A 30-foot Cone; 20% chance it explodes (10d6 Force to you).",
    },  # fmt: skip
    P + "pipes-of-haunting": {
        "automation": "partial", **dawn(3, "1d3"),
        **save_use("wis", 15, effects=[{"to": "targets", "effect": {
            "name": "Pipes of Haunting", **MINUTE, "modifiers": [gives("frightened")],
            "triggers": repeat("wis", 15)}}]),
        "by_hand": "Creatures of your choice within 30 feet; a success makes one immune for "
        "24 hours.",
    },  # fmt: skip
    P + "gem-of-brightness": {
        "automation": "partial",
        "charges": {"max": 50, "used": 0, "reset": "none", "regain": ""},
        **save_use("con", 15, effects=[{"to": "targets", "effect": {
            "name": "Blinded", **MINUTE, "modifiers": [gives("blinded")],
            "triggers": repeat("con", 15)}}]),
        "by_hand": "The 30-foot Cone costs 5 charges; light without charges.",
    },  # fmt: skip
    P + "rope-of-entanglement": {
        "automation": "partial",
        **save_use("dex", 15, effects=[{"to": "targets", "effect": {
            "name": "Rope of Entanglement", **DISMISSED, "modifiers": [gives("restrained")],
            "escape_dc": 15}}]),
        "by_hand": "One creature within 20 feet; the rope has AC 20 and 20 HP.",
    },  # fmt: skip
    P + "decanter-of-endless-water": {
        "automation": "partial",
        **save_use("str", 13, "1d4", "bludgeoning", half_on_save=False,
                   effects=[{"to": "targets", "effect": {
                       "name": "Geyser", "statuses": ["prone"]}}]),
        "by_hand": "Geyser: one creature in a 30-foot Line. Splash and Fountain only pour "
        "water.",
    },  # fmt: skip
    P + "robe-of-scintillating-colors": {
        "automation": "partial",
        "use": {"kind": "effect", "target": "self", "cost": "action", "consume": False,
                "effects": [{"to": "self", "effect": {
                    "name": "Scintillating Colors", "duration": "until the end of your next turn",
                    "rounds": 1, "when": "end",
                    "modifiers": [{"kind": "disadvantage", "against": True,
                                   "filter": {"rolls": ["attack"]}}]}}]},
        "by_hand": "Creatures in its Bright Light that see you: DC 15 Wisdom save or Stunned "
        "until it ends.",
    },  # fmt: skip
    P + "pearl-of-power": {
        "automation": "partial", **dawn(),
        "use": {"kind": "recover", "slots": "spell", "formula": "3", "max_level": 3,
                "target": "self", "cost": "action", "consume": False},
        "by_hand": "One spell slot of level 3 or lower (not several lower ones).",
    },  # fmt: skip
    # --- Summons ------------------------------------------------------------------------------
    P + "bowl-of-commanding-water-elementals": summon("Water Elemental, once per dawn"),
    P + "brazier-of-commanding-fire-elementals": summon("Fire Elemental, once per dawn"),
    P + "censer-of-controlling-air-elementals": summon("Air Elemental, once per dawn"),
    P + "stone-of-controlling-earth-elementals": summon("Earth Elemental, once per dawn"),
    P + "elemental-gem": summon("an Elemental by the gem's color; then it is no longer magical"),
    P + "bag-of-tricks": summon("roll on the bag's table; three per dawn"),
    P + "horn-of-valhalla": summon("2 to 5 Berserkers; once every 7 days"),
    P + "ring-of-djinni-summoning": summon("a Djinni, with Concentration up to 1 hour"),
    P + "efreeti-bottle": summon("an Efreeti; roll on the table the first time"),
    **{P + f"figurine-of-wondrous-power-{k}": summon(v) for k, v in {
        "bronze-griffon": "a Griffon for 6 hours", "ebony-fly": "a Giant Fly for 12 hours",
        "golden-lions": "a Lion for 1 hour each", "ivory-goats": "the goat of its kind",
        "marble-elephant": "an Elephant for 24 hours",
        "obsidian-stead": "a Nightmare for 24 hours", "onyx-dog": "a Mastiff for 6 hours",
        "serpentine-owl": "a Giant Owl for 8 hours", "silver-raven": "a Raven for 12 hours",
    }.items()},  # fmt: skip
    P + "feather-token-bird": summon("a Roc that can't attack"),
    P + "feather-token-whip": {
        "automation": "manual",
        "by_hand": "A floating whip: a Bonus Action melee spell attack (+9) within 10 feet of "
        "it, 1d6 + 5 Force; it lasts 1 hour.",
    },
    # --- Manual ----------------------------------------------------------------------------------
    P + "ioun-stone": {
        "automation": "manual",
        "by_hand": "Its benefit depends on the stone: edit the item for this game (Rules "
        "editor) to give it the stone's passive.",
    },
    P + "amulet-of-the-planes": {
        "automation": "manual",
        "by_hand": "A DC 15 Intelligence (Arcana) check: Plane Shift on a success, a random "
        "destination on a failure.",
    },
    P + "apparatus-of-the-crab": {
        "automation": "manual", "by_hand": "A vehicle: AC 20, 200 HP; its claws hit at +8.",
    },
    P + "candle-of-invocation": {
        "automation": "manual",
        "by_hand": "Lit: Advantage on D20 Tests in its light; Clerics and Druids cast level 1 "
        "spells without slots; or Gate once.",
    },
    P + "dust-of-dryness": {
        "automation": "manual",
        "by_hand": "On a water Elemental within 5 feet: DC 13 Constitution save, 10d6 "
        "Necrotic, half on a success.",
    },
    P + "iron-bands": {
        "automation": "manual",
        "by_hand": "A ranged attack (Dexterity + Proficiency Bonus): Restrained until released; "
        "a DC 20 Strength (Athletics) check breaks it. Once per dawn.",
    },
    P + "iron-flask": {
        "automation": "manual",
        "by_hand": "A creature from another plane within 60 feet: DC 17 Wisdom save or trapped "
        "in the flask.",
    },
    P + "mirror-of-life-trapping": {
        "automation": "manual",
        "by_hand": "Creatures that see their reflection within 30 feet: DC 15 Charisma save or "
        "trapped.",
    },
    P + "mysterious-deck": {
        "automation": "manual", "by_hand": "Each card drawn: apply its effect by hand.",
    },
    P + "pipes-of-the-sewers": {
        "automation": "manual",
        "by_hand": "Calls Swarms of Rats; a swarm within 30 feet: DC 15 Wisdom save or it "
        "obeys while you play.",
    },
    P + "ring-of-regeneration": {
        "automation": "manual",
        "by_hand": "1d6 Hit Points every 10 minutes while you have at least 1.",
    },
    P + "ring-of-spell-storing": {
        "automation": "manual",
        "by_hand": "Up to 5 levels of stored spells, cast with the original caster's DC and "
        "attack bonus.",
    },
    P + "ring-of-the-ram": {
        "automation": "manual",
        "by_hand": "1 to 3 charges: a ranged spell attack (+7), 2d10 Force per charge and pushed "
        "5 feet per charge.",
    },
    P + "sphere-of-annihilation": {
        "automation": "manual",
        "by_hand": "Controlled with a DC 25 Intelligence (Arcana) check; touched: DC 19 "
        "Dexterity save or 8d10 Force.",
    },
    P + "talisman-of-the-sphere": {
        "automation": "manual",
        "by_hand": "Advantage on the Arcana check to control a Sphere of Annihilation, which "
        "moves farther.",
    },
    P + "necklace-of-adaptation": {
        "automation": "manual",
        "by_hand": "Advantage on saves to avoid or end the Poisoned condition; you breathe in "
        "any environment.",
    },
}
