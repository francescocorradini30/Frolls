"""Item audit, stage 11c: wands, staffs, rods, potions, oils and scrolls. Merged into
`ITEM_AUDIT` by `srd_items.py`; items of these groups without an entry are narrative."""

P = "srd-2024_"

NARRATIVE = {"automation": "narrative"}
HOUR = 600
RESISTANCE_TYPES = [
    "acid", "cold", "fire", "force", "lightning", "necrotic", "poison", "psychic", "radiant",
    "thunder",
]  # fmt: skip
SPELL_ATTACKS = {"rolls": ["attack"], "attacks": ["spell"]}
SPELL_SAVES = {"kind": "advantage", "filter": {"rolls": ["save"], "magical": True}}


def passive(name: str, *modifiers: dict, **fields: object) -> dict:
    return {"passive": {"name": name, "rounds": None, "modifiers": list(modifiers), **fields}}


def spell_attack(name: str, n: int, *more: dict) -> dict:
    """+n to spell attack rolls while held (Wand of the War Mage, Staff of the Magi)."""
    return passive(name, {"kind": "roll_bonus", "value": n, "filter": SPELL_ATTACKS}, *more)


def cast(slug: str, charges: int = 1, **fields: object) -> dict:
    return {"spell": P + slug, "charges": charges, **fields}


def charges(n: int, regain: str, destroy_on: int = 0, lucky: str = "") -> dict:
    """`n` charges back at dawn (`regain` dice of them); on the last charge, a d20 of at
    most `destroy_on` destroys the item, a 20 gives `lucky` back."""
    return {"charges": {"max": n, "used": 0, "reset": "dawn", "regain": regain,
                        "destroy_on": destroy_on, "lucky": lucky}}  # fmt: skip


def wand(n: int = 7, regain: str = "1d6+1") -> dict:
    """The usual wand: 7 charges, 1d6 + 1 back at dawn, destroyed on a 1."""
    return charges(n, regain, 1)


def drink(*effects: dict, kind: str = "effect", **fields: object) -> dict:
    """A potion: drunk with a Bonus Action (the game option may change it), its effects on
    the drinker."""
    return {"kind": "consumable", "use": {
        "kind": kind, "cost": "bonus", "target": "self", "consume": True,
        "effects": [{"to": "self", "effect": e} for e in effects], **fields}}  # fmt: skip


def effect(name: str, *modifiers: dict, rounds: int | None = HOUR, **fields: object) -> dict:
    duration = {HOUR: "1 hour", 10: "1 minute", 100: "10 minutes"}.get(rounds or 0, "")
    return {"name": name, "duration": duration, "rounds": rounds, "modifiers": list(modifiers),
            **fields}  # fmt: skip


def mode(kind: str, rolls: list[str], abilities: list[str]) -> dict:
    return {"kind": kind, "filter": {"rolls": rolls, "abilities": abilities}}


ENLARGE = [mode("advantage", ["check", "save"], ["str"]),
           {"kind": "roll_dice", "dice": "1d4", "filter": {"rolls": ["damage"]}}]  # fmt: skip
REDUCE = [mode("disadvantage", ["check", "save"], ["str"]),
          {"kind": "roll_dice", "dice": "-1d4", "filter": {"rolls": ["damage"]}}]  # fmt: skip
SIZE = "The size changes by one category: resize the token by hand; the damage dice count for "
QUARTERSTAFF = P + "quarterstaff"

MAGIC_AUDIT: dict[str, dict] = {
    # --- Wands ----------------------------------------------------------------------------
    P + "wand-of-binding": {"automation": "full", **wand(), "spells": [
        cast("hold-monster", 5, dc=17), cast("hold-person", 2, dc=17)]},  # fmt: skip
    P + "wand-of-enemy-detection": {**NARRATIVE, **wand()},
    P + "wand-of-fear": {
        "automation": "partial", **wand(),
        "spells": [cast("command", 1, dc=15), cast("fear", 3, dc=15)],
        "by_hand": "Command only with \"flee\" or \"grovel\"; Fear in a 60-foot Cone instead "
        "of 30 feet.",
    },
    P + "wand-of-fireballs": {"automation": "full", **wand(), "spells": [
        cast("fireball", 1, level=3, dc=15, upcast=True, max_charges=3)]},  # fmt: skip
    P + "wand-of-lightning-bolts": {"automation": "full", **wand(), "spells": [
        cast("lightning-bolt", 1, level=3, dc=15, upcast=True, max_charges=3)]},  # fmt: skip
    P + "wand-of-magic-detection": {**NARRATIVE, "spells": [cast("detect-magic")]},
    P + "wand-of-magic-missiles": {"automation": "full", **wand(), "spells": [
        cast("magic-missile", 1, level=1, upcast=True, max_charges=3)]},  # fmt: skip
    P + "wand-of-paralysis": {
        "automation": "full", **wand(),
        "use": {"kind": "save", "save": "con", "dc": 15, "cost": "action",
                "target": "creature", "consume": True, "effects": [{"to": "targets", "effect":
                effect("Paralyzed", {"kind": "condition", "types": ["paralyzed"]}, rounds=10,
                       triggers=[{"on": "turn_end", "save": {"ability": "con", "dc": 15},
                                  "end_on_save": True}])}]},
    },  # fmt: skip
    P + "wand-of-polymorph": {
        "automation": "partial", **wand(), "spells": [cast("polymorph", dc=15)],
        "by_hand": "The new form: place the beast's token from the compendium.",
    },
    P + "wand-of-secrets": NARRATIVE,
    P + "wand-of-web": {"automation": "full", **wand(), "spells": [cast("web", dc=15)]},
    P + "wand-of-wonder": {
        "automation": "manual", **wand(),
        "by_hand": "Roll 1d100 on its table; spells from it have save DC 15 (cast them from the "
        "compendium as the GM).",
    },
    **{P + f"wand-of-the-war-mage-plus-{n}": {
        "automation": "partial", **spell_attack("Wand of the War Mage", n),
        "by_hand": "Your spell attacks ignore Half Cover.",
    } for n in (1, 2, 3)},  # fmt: skip
    # --- Staffs ---------------------------------------------------------------------------
    P + "staff-of-charming": {
        "automation": "partial", **charges(10, "1d8+2", 1),
        "spells": [cast("charm-person"), cast("command"), cast("comprehend-languages")],
        "by_hand": "Reflect Enchantment (Reaction, 1 charge: a single-target Enchantment spell "
        "you saved against goes back to its caster) and Resist Enchantment (once per dawn, a "
        "failed save against it succeeds).",
    },
    P + "staff-of-fire": {
        "automation": "full", **charges(10, "1d6+4", 1),
        **passive("Staff of Fire", {"kind": "resist", "types": ["fire"]}),
        "spells": [cast("burning-hands"), cast("fireball", 3), cast("wall-of-fire", 4)],
    },
    P + "staff-of-frost": {
        "automation": "full", **charges(10, "1d6+4", 1),
        **passive("Staff of Frost", {"kind": "resist", "types": ["cold"]}),
        "spells": [cast("cone-of-cold", 5), cast("fog-cloud"), cast("ice-storm", 4),
                   cast("wall-of-ice", 4)],
    },  # fmt: skip
    P + "staff-of-healing": {
        "automation": "full", **charges(10, "1d6+4", 1),
        "spells": [cast("cure-wounds", 1, upcast=True, max_charges=4),
                   cast("lesser-restoration", 2), cast("mass-cure-wounds", 5)],
    },  # fmt: skip
    P + "staff-of-power": {
        "like": QUARTERSTAFF, "automation": "partial", "bonus_save": 2,
        **charges(20, "2d8+4", lucky="1d8+2"), **spell_attack("Staff of Power", 2),
        "spells": [cast("cone-of-cold", 5), cast("fireball", 5, level=5),
                   cast("globe-of-invulnerability", 6), cast("hold-monster", 5),
                   cast("levitate", 2), cast("lightning-bolt", 5, level=5),
                   cast("magic-missile"), cast("ray-of-enfeeblement"),
                   cast("wall-of-force", 5)],
        "by_hand": "On a 1 for the last charge it keeps only the +2 to attack and damage. "
        "Retributive Strike: break it for 16 × charges Force damage to you (50%: you travel "
        "to another plane), 4 × charges to the others within 30 feet (DC 17 Dexterity, half).",
    },  # fmt: skip
    P + "staff-of-striking": {
        "like": QUARTERSTAFF, "automation": "partial", **charges(10, "1d6+4"),
        "by_hand": "On a melee hit, spend up to 3 charges: +1d6 Force each (＋Damage on the "
        "card, charges on the sheet). On a 1 for the last charge it becomes a plain "
        "Quarterstaff.",
    },
    P + "staff-of-swarming-insects": {
        "automation": "partial", **charges(10, "1d6+4", 1),
        "spells": [cast("giant-insect", 4), cast("insect-plague", 5)],
        "by_hand": "Insect Cloud (1 charge): a 30-foot Emanation Heavily Obscured for 10 "
        "minutes, except for you.",
    },
    P + "staff-of-thunder-and-lightning": {
        "like": QUARTERSTAFF, "automation": "partial",
        "by_hand": "Once per dawn each: Lightning (+2d6 Lightning on a hit), Thunder (DC 17 "
        "Constitution or Stunned), Thunder and Lightning, Lightning Strike (120-foot Line, DC "
        "17 Dexterity, 9d6), Thunderclap (60-foot Emanation, DC 17 Constitution, 2d6 Thunder "
        "and Deafened).",
    },
    P + "staff-of-withering": {
        "like": QUARTERSTAFF, "automation": "partial", **charges(3, "1d3"),
        "by_hand": "On a hit, 1 charge: +2d10 Necrotic and DC 15 Constitution or Disadvantage "
        "on Strength and Constitution checks and saves for 1 hour.",
    },
    P + "staff-of-the-magi": {
        "like": QUARTERSTAFF, "automation": "partial", **charges(50, "4d6+2", lucky="1d12+1"),
        **spell_attack("Staff of the Magi", 2, SPELL_SAVES),
        "spells": [cast("arcane-lock", 0), cast("conjure-elemental", 7), cast("detect-magic", 0),
                   cast("dispel-magic", 3), cast("enlargereduce", 0),
                   cast("fireball", 7, level=7), cast("flaming-sphere", 2),
                   cast("ice-storm", 4), cast("invisibility", 2), cast("knock", 2),
                   cast("light", 0), cast("lightning-bolt", 7, level=7),
                   cast("passwall", 5), cast("plane-shift", 7), cast("telekinesis", 5),
                   cast("wall-of-fire", 4), cast("web", 2)],
        "by_hand": "Spell Absorption (Reaction: a spell targeting only you is canceled, charges "
        "+ its level; over 50 it explodes) and Retributive Strike.",
    },  # fmt: skip
    P + "staff-of-the-python": {
        "automation": "manual",
        "by_hand": "Thrown, it becomes a Giant Constrictor Snake under your control: place its "
        "token from the compendium; if it drops to 0 Hit Points the staff is destroyed.",
    },
    P + "staff-of-the-woodlands": {
        "like": QUARTERSTAFF, "automation": "partial", **charges(6, "1d6"),
        **spell_attack("Staff of the Woodlands", 2),
        "spells": [cast("animal-friendship"), cast("awaken", 5), cast("barkskin", 2),
                   cast("locate-animals-or-plants", 2), cast("pass-without-trace", 2),
                   cast("speak-with-animals"), cast("speak-with-plants", 3),
                   cast("wall-of-thorns", 6)],
        "by_hand": "Tree Form (1 charge). On a 1 for the last charge it becomes a plain "
        "Quarterstaff.",
    },  # fmt: skip
    # --- Rods -----------------------------------------------------------------------------
    P + "immovable-rod": NARRATIVE,
    P + "rod-of-absorption": {
        "automation": "manual",
        "by_hand": "Reaction: absorbs a spell targeting only you (no area); its levels can be "
        "spent as spell slots up to level 5 (keep the count in the notes).",
    },
    P + "rod-of-alertness": {
        "automation": "partial", "bonus_ac": 0, "bonus_save": 0,
        **passive("Rod of Alertness",
                  {"kind": "advantage", "filter": {"rolls": ["initiative"]}},
                  {"kind": "advantage", "filter": {"rolls": ["check"], "skills": ["perception"]}}),
        "spells": [cast(s, 0) for s in ("detect-evil-and-good", "detect-magic",
                                         "detect-poison-and-disease", "see-invisibility")],
        "by_hand": "Protective Aura (once per dawn, planted for 10 minutes): you and your "
        "allies in its Bright Light have +1 to AC and saves.",
    },  # fmt: skip
    P + "rod-of-lordly-might": {
        "like": P + "mace", "automation": "partial",
        "by_hand": "The buttons (flaming sword, battleaxe, spear, pole, ram, compass) and its "
        "three properties once per dawn each: Drain Life, Paralyze, Terrify.",
    },
    P + "rod-of-rulership": {
        "automation": "partial", **charges(1, ""),
        "use": {"kind": "save", "save": "wis", "dc": 15, "cost": "action",
                "target": "creature", "consume": True, "effects": [{"to": "targets", "effect":
                effect("Rod of Rulership", {"kind": "condition", "types": ["charmed"]},
                       rounds=None, duration="8 hours", broken_by=["harmed"])}]},
        "by_hand": "Each creature of your choice within 120 feet; it regards you as its leader.",
    },  # fmt: skip
    P + "rod-of-security": NARRATIVE,
    # --- Potions --------------------------------------------------------------------------
    P + "potion-of-healing": {"automation": "full"},
    P + "potion-of-healing-greater": {"automation": "full"},
    P + "potion-of-healing-superior": {"automation": "full"},
    P + "potion-of-healing-supreme": {"automation": "full"},
    P + "antitoxin": {
        "automation": "manual", "kind": "consumable",
        "by_hand": "Advantage on saves to avoid or end the Poisoned condition for 1 hour.",
    },
    P + "potion-of-giant-strength": {
        "automation": "manual", "kind": "consumable",
        "by_hand": "Strength 21 (hill), 23 (frost, stone), 25 (fire), 27 (cloud) or 29 "
        "(storm) for 1 hour: change it on the sheet.",
    },
    P + "potion-of-animal-friendship": {
        "automation": "full", "kind": "consumable", "consumed": True,
        "spells": [cast("animal-friendship", 0, level=3, dc=13)],
    },
    P + "potion-of-clairvoyance": {**NARRATIVE, "kind": "consumable"},
    P + "potion-of-climbing": {**NARRATIVE, "kind": "consumable"},
    P + "potion-of-diminution": {
        "automation": "partial",
        **drink(effect("Diminution", *REDUCE, rounds=None, duration="1d4 hours")),
        "by_hand": SIZE + "weapon attacks only; it lasts 1d4 hours.",
    },
    P + "potion-of-growth": {
        "automation": "partial",
        **drink(effect("Growth", *ENLARGE, rounds=100)),
        "by_hand": SIZE + "weapon attacks only.",
    },
    P + "potion-of-flying": {**NARRATIVE, "kind": "consumable"},
    P + "potion-of-gaseous-form": {
        "automation": "partial",
        **drink(effect("Gaseous Form",
                       {"kind": "resist", "types": ["bludgeoning", "piercing", "slashing"]},
                       {"kind": "condition_immunity", "types": ["prone"]},
                       mode("advantage", ["save"], ["str", "dex", "con"]),
                       {"kind": "cant", "types": ["cast"]})),
        "by_hand": "Fly Speed 10 feet, through small openings; no attacks or actions with "
        "objects.",
    },
    P + "potion-of-heroism": {
        "automation": "full",
        **drink(effect("Heroism", {"kind": "roll_dice", "dice": "1d4",
                                   "filter": {"rolls": ["attack", "save"]}}),
                kind="temp", formula="10"),
    },  # fmt: skip
    P + "potion-of-invisibility": {
        "automation": "full",
        **drink(effect("Invisibility", {"kind": "condition", "types": ["invisible"]},
                       broken_by=["attack", "cast", "damage"])),
    },  # fmt: skip
    P + "potion-of-mind-reading": {**NARRATIVE, "kind": "consumable"},
    P + "potion-of-poison": {
        "automation": "partial",
        **drink(kind="damage", formula="4d6", damage_type="poison"),
        "by_hand": "Then a DC 13 Constitution save or Poisoned for 1 hour.",
    },
    P + "potion-of-resistance": {
        "automation": "full",
        **drink(effect("Potion of Resistance", {"kind": "resist", "chosen": True},
                       choose={"kind": "damage_type", "options": RESISTANCE_TYPES})),
    },  # fmt: skip
    P + "potion-of-speed": {
        "automation": "partial",
        **drink(effect("Potion of Speed", {"kind": "ac_bonus", "value": 2},
                       mode("advantage", ["save"], ["dex"]),
                       {"kind": "speed_mult", "value": 200}, rounds=10)),
        "by_hand": "One more action on each turn (Attack with one attack, Dash, Disengage, "
        "Hide or Utilize).",
    },  # fmt: skip
    P + "potion-of-water-breathing": {**NARRATIVE, "kind": "consumable"},
    P + "philter-of-love": {
        "automation": "manual", "kind": "consumable",
        "by_hand": "Charmed by the first creature you see within 10 minutes, for 1 hour.",
    },
    # --- Oils and scrolls -----------------------------------------------------------------
    P + "oil-of-etherealness": {
        "automation": "manual", "kind": "consumable",
        "by_hand": "10 minutes to apply; the effect of Etherealness for 1 hour.",
    },
    P + "oil-of-slipperiness": {
        "automation": "partial",
        **drink(effect("Oil of Slipperiness",
                       {"kind": "condition_immunity", "types": ["paralyzed", "restrained"]},
                       rounds=None, duration="8 hours")),
        "by_hand": "10 minutes to apply. Poured on the ground instead: Grease in a 10-foot "
        "square for 8 hours (cast it from the compendium).",
    },
    P + "spell-scroll": {
        "automation": "partial", "kind": "consumable", "scroll": True,
        "by_hand": "Pick its spell in the item details. The spell must be on your class's "
        "spell list.",
    },
    P + "case-map-or-scroll": NARRATIVE,
    # --- Weapons with charges (from 11a) --------------------------------------------------
    P + "mace-of-terror": {
        "like": P + "mace", "automation": "partial", **charges(3, "1d3"),
        "use": {"kind": "save", "save": "wis", "dc": 15, "cost": "action",
                "target": "creature", "consume": True, "effects": [{"to": "targets", "effect":
                effect("Mace of Terror", {"kind": "condition", "types": ["frightened"]},
                       rounds=10, triggers=[{"on": "turn_end", "save": {"ability": "wis",
                       "dc": 15}, "end_on_save": True}])}]},
        "by_hand": "Creatures of your choice within 30 feet; a Frightened one Dashes away from "
        "you and can't take Reactions.",
    },  # fmt: skip
    P + "trident-of-fish-command": {
        "like": P + "trident", "automation": "partial", **charges(3, "1d3"),
        "spells": [cast("dominate-beast", dc=15)],
        "by_hand": "Only a Beast with a Swim Speed.",
    },
}
