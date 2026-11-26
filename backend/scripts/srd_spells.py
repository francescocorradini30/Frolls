"""Spell audit (rules depth stage 10): how much of each SRD 5.2 spell Frolls resolves, and
the data that makes it so, merged by import_srd.py over what it reads from Open5e (and over
`SPELL_FIXES`).

Each entry sets `automation` ("full", "partial", "manual", "narrative": see
`SpellDef.automation`), `by_hand` (what the GM resolves, shown on the card) and any field of
`SpellDef` the source data gets wrong or lacks. Every spell of an audited level is listed;
tests/test_spell_audit.py checks it and casts each automated spell.
"""

# Levels whose spells are all classified here (the audit goes level by level).
AUDITED_LEVELS = {0, 1, 2, 3, 4, 5, 6, 7, 8, 9}

# Until the end of the caster's next turn / the start of it; until the start or the end of
# the bearer's next turn.
UNTIL_CASTER_END = {"duration": "until the end of your next turn", "rounds": 1, "when": "end"}
UNTIL_CASTER_START = {"duration": "until the start of your next turn", "rounds": 1}
UNTIL_BEARER_START = {"duration": "until the start of its next turn", "rounds": 1,
                      "ends_on": "bearer"}  # fmt: skip
UNTIL_BEARER_END = {"duration": "until the end of its next turn", "rounds": 1, "when": "end",
                    "ends_on": "bearer"}  # fmt: skip
NARRATIVE = {"automation": "narrative"}
# Damage types a caster may pick (Sorcerous Burst, Chromatic Orb…).
BURST_TYPES = ["acid", "cold", "fire", "lightning", "poison", "psychic", "thunder"]
ORB_TYPES = ["acid", "cold", "fire", "lightning", "poison", "thunder"]
# Creature types Protection from Evil and Good wards against.
OTHERWORLDLY = ["aberration", "celestial", "elemental", "fey", "fiend", "undead"]
RESISTANCE_TYPES = [
    "acid", "bludgeoning", "cold", "fire", "lightning", "necrotic", "piercing", "poison",
    "radiant", "slashing", "thunder",
]  # fmt: skip


def effect(name: str, **fields: object) -> list[dict]:
    """One effect on the targets (those hit, or who fail the save)."""
    return [{"to": "targets", "effect": {"name": name, **fields}}]


def gives(*conditions: str) -> list[dict]:
    """Modifiers giving the bearer these conditions."""
    return [{"kind": "condition", "types": list(conditions)}]


MINUTE_CONC = {"duration": "1 minute", "rounds": 10, "concentration": True}
HOUR = {"duration": "1 hour", "rounds": 600}
HOUR_CONC = {**HOUR, "concentration": True}


def repeat_save(ability: str) -> list[dict]:
    """A save at the end of each of the bearer's turns, ending the effect on a success."""
    return [{"on": "turn_end", "save": {"ability": ability}, "end_on_save": True}]


DAMAGE_TYPES = [
    "acid", "bludgeoning", "cold", "fire", "force", "lightning", "necrotic", "piercing",
    "poison", "psychic", "radiant", "slashing", "thunder",
]  # fmt: skip


SPELL_AUDIT: dict[str, dict] = {
    # --- Cantrips -------------------------------------------------------------------------
    "Acid Splash": {"automation": "full"},
    "Chill Touch": {
        "automation": "full",
        "effects": effect("Chill Touch", **UNTIL_CASTER_END,
                          modifiers=[{"kind": "cant", "types": ["heal"]}]),
    },
    "Dancing Lights": NARRATIVE,
    "Druidcraft": NARRATIVE,
    "Eldritch Blast": {"automation": "full", "rays": True},
    "Elementalism": NARRATIVE,
    "Fire Bolt": {"automation": "full"},
    "Guidance": {
        "automation": "full",
        "damage": "",
        "effects": effect("Guidance", duration="1 minute", rounds=10, concentration=True,
                          choose={"kind": "skill"},
                          modifiers=[{"kind": "roll_dice", "dice": "1d4", "chosen": True,
                                      "filter": {"rolls": ["check"]}}]),
    },
    "Light": NARRATIVE,
    "Mage Hand": NARRATIVE,
    "Mending": NARRATIVE,
    "Message": NARRATIVE,
    "Minor Illusion": NARRATIVE,
    "Poison Spray": {"automation": "full"},
    "Prestidigitation": NARRATIVE,
    "Produce Flame": {
        "automation": "partial",
        "casting_time": "action",
        "range_ft": 60,
        "targets": 1,
        "by_hand": "Casting it (a Bonus Action) lights the flame; each cast here is one hurl "
        "(a Magic action).",
    },
    "Ray of Frost": {
        "automation": "full",
        "effects": effect("Ray of Frost", **UNTIL_CASTER_START,
                          modifiers=[{"kind": "speed_bonus", "value": -10}]),
    },
    "Resistance": {
        "automation": "full",
        "damage": "",
        "effects": effect("Resistance", duration="1 minute", rounds=10, concentration=True,
                          choose={"kind": "damage_type", "options": RESISTANCE_TYPES},
                          modifiers=[{"kind": "reduce", "dice": "1d4", "chosen": True,
                                      "once": "turn"}]),
    },
    "Sacred Flame": {"automation": "full"},
    "Shillelagh": {
        "automation": "manual",
        "damage_type": "",
        "by_hand": "The Club or Quarterstaff attacks with your spellcasting ability, its die "
        "becomes a d8 (d10 at level 5, d12 at 11, 2d6 at 17) and it may deal Force damage: "
        "change that attack on the sheet.",
    },
    "Shocking Grasp": {
        "automation": "full",
        "targets": 1,
        "effects": effect("Shocking Grasp", **UNTIL_BEARER_START,
                          modifiers=[{"kind": "cant", "types": ["opportunity"]}]),
    },
    "Sorcerous Burst": {
        "automation": "partial",
        "damage": "1d8!",
        "damage_choice": BURST_TYPES,
        "damage_type": "fire",
        "by_hand": "Each 8 rolls another d8; no more extra d8s than your spellcasting "
        "modifier.",
    },
    "Spare the Dying": {"automation": "full", "heal": "stable"},
    "Starry Wisp": {
        "automation": "full",
        "effects": effect("Starry Wisp", **UNTIL_CASTER_END,
                          modifiers=[{"kind": "condition_immunity", "types": ["invisible"]}]),
    },
    "Thaumaturgy": NARRATIVE,
    "True Strike": {
        "automation": "manual",
        "damage_type": "",
        "by_hand": "Attack with your weapon using your spellcasting ability; Radiant or the "
        "weapon's damage type; extra Radiant damage 1d6 at level 5, 2d6 at 11, 3d6 at 17.",
    },
    "Vicious Mockery": {
        "automation": "full",
        "attack": False,
        "effects": effect("Vicious Mockery", **UNTIL_BEARER_END,
                          modifiers=[{"kind": "disadvantage", "spent": True,
                                      "filter": {"rolls": ["attack"]}}]),
    },
    # --- Level 1 -----------------------------------------------------------------------
    "Alarm": NARRATIVE,
    "Animal Friendship": {
        "automation": "partial",
        "effects": effect("Animal Friendship", duration="24 hours", rounds=None,
                          modifiers=gives("charmed"), broken_by=["harmed"]),
        "by_hand": "Only a Beast with an Intelligence of 3 or lower.",
    },
    "Bane": {
        "automation": "full",
        "attack": False,
        "damage": "",
    },
    "Bless": {
        "automation": "full",
        "attack": False,
        "damage": "",
    },
    "Burning Hands": {"automation": "full", "range_ft": 0},
    "Charm Person": {
        "automation": "partial",
        "effects": effect("Charm Person", duration="1 hour", rounds=600,
                          modifiers=gives("charmed"), broken_by=["harmed"]),
        "by_hand": "Only a Humanoid; it saves with Advantage if you or your allies are "
        "fighting it.",
    },
    "Chromatic Orb": {
        "automation": "partial",
        "damage_type": "acid",
        "damage_choice": ORB_TYPES,
        "by_hand": "If two or more d8s show the same number, the orb leaps to another "
        "creature within 30 feet: a new attack roll (one leap per slot level, each creature "
        "once).",
    },
    "Color Spray": {
        "automation": "full",
        "range_ft": 0,
        "effects": effect("Color Spray", **UNTIL_CASTER_END, modifiers=gives("blinded")),
    },
    "Command": {
        "automation": "partial",
        "by_hand": "On a failed save the target obeys the one-word command on its next turn: "
        "Approach, Drop, Flee, Grovel (it falls Prone) or Halt.",
    },
    "Comprehend Languages": NARRATIVE,
    "Create or Destroy Water": NARRATIVE,
    "Cure Wounds": {"automation": "full"},
    "Detect Evil and Good": NARRATIVE,
    "Detect Magic": NARRATIVE,
    "Detect Poison and Disease": NARRATIVE,
    "Disguise Self": NARRATIVE,
    "Dissonant Whispers": {
        "automation": "partial",
        "by_hand": "On a failed save the target uses its Reaction, if it can, to move as far "
        "from you as its Speed allows, avoiding obviously dangerous ground.",
    },
    "Divine Favor": {"automation": "full", "range_ft": 0},
    "Divine Smite": {"automation": "full"},
    "Ensnaring Strike": {
        "automation": "partial",
        "by_hand": "Large or larger creatures save with Advantage. The target, or a creature "
        "within reach of it, can take an action for a Strength (Athletics) check against "
        "your spell save DC: on a success the target is freed.",
    },
    "Entangle": {
        "automation": "partial",
        "area": {"shape": "cube", "size_ft": 20},
        "effects": effect("Entangle", **MINUTE_CONC, modifiers=gives("restrained")),
        "by_hand": "The area is Difficult Terrain. A Restrained creature can take an action "
        "for a Strength (Athletics) check against your spell save DC to free itself.",
    },
    "Expeditious Retreat": {
        "automation": "manual",
        "range_ft": 0,
        "by_hand": "Take the Dash action now, and as a Bonus Action on each of your turns "
        "until the spell ends.",
    },
    "Faerie Fire": {
        "automation": "full",
        "attack": False,
        "effects": effect("Faerie Fire", **MINUTE_CONC, modifiers=[
            {"kind": "advantage", "against": True, "filter": {"rolls": ["attack"]}},
            {"kind": "condition_immunity", "types": ["invisible"]},
        ]),
    },
    "False Life": {"automation": "full", "range_ft": 0, "upcast": "5"},
    "Feather Fall": NARRATIVE,
    "Find Familiar": {
        "automation": "manual",
        "by_hand": "Place a token for the familiar (a Beast of Challenge Rating 0 from the "
        "Compendium, as a Celestial, Fey or Fiend) and give it to the caster's player.",
    },
    "Floating Disk": NARRATIVE,
    "Fog Cloud": {
        "automation": "partial",
        "by_hand": "The sphere is Heavily Obscured (+20 feet of radius per slot level above "
        "1); a strong wind disperses it.",
    },
    "Goodberry": {
        "automation": "manual",
        "by_hand": "Ten berries appear in your hand: a creature eats one with a Bonus Action "
        "to regain 1 Hit Point. They lose their potency after 24 hours.",
    },
    "Grease": {
        "automation": "partial",
        "by_hand": "The area is Difficult Terrain.",
    },
    "Guiding Bolt": {
        "automation": "full",
        "effects": effect("Guiding Bolt", **UNTIL_CASTER_END, modifiers=[
            {"kind": "advantage", "against": True, "spent": True,
             "filter": {"rolls": ["attack"]}},
        ]),
    },
    "Healing Word": {"automation": "full"},
    "Hellish Rebuke": {"automation": "full"},
    "Heroism": {
        "automation": "full",
        "heal": "",
        "effects": effect("Heroism", **MINUTE_CONC,
                          modifiers=[{"kind": "condition_immunity", "types": ["frightened"]}],
                          triggers=[{"on": "turn_start", "temp": "{mod}"}],
                          vars={"mod": {"of": "spell", "min": 0}}),
    },
    "Hex": {
        "automation": "partial",
        "by_hand": "If the target drops to 0 Hit Points before the spell ends, you can take "
        "a Bonus Action on a later turn to curse a new creature.",
    },
    "Hideous Laughter": {
        "automation": "partial",
        "effects": effect("Hideous Laughter", **MINUTE_CONC, statuses=["prone"],
                          modifiers=gives("incapacitated"),
                          triggers=[{"on": "turn_end", "save": {"ability": "wis"},
                                     "end_on_save": True}]),
        "by_hand": "Creatures with an Intelligence of 4 or lower are unaffected. Each time "
        "the target takes damage it repeats the save, with Advantage, and a success ends it.",
    },
    "Hunter's Mark": {
        "automation": "partial",
        "by_hand": "If the target drops to 0 Hit Points before the spell ends, you can take "
        "a Bonus Action on a later turn to mark a new creature. You also have Advantage on "
        "Wisdom (Perception or Survival) checks to find it.",
    },
    "Ice Knife": {
        "automation": "partial",
        "save": None,
        "by_hand": "Hit or miss, the shard explodes: the target and each creature within 5 "
        "feet of it make a Dexterity save, 2d6 Cold damage on a failure (+1d6 per slot level "
        "above 1).",
    },
    "Identify": NARRATIVE,
    "Illusory Script": NARRATIVE,
    "Inflict Wounds": {"automation": "full"},
    "Jump": {
        "automation": "manual",
        "by_hand": "Once on each of its turns until the spell ends, the target can jump up "
        "to 30 feet by spending 10 feet of movement.",
    },
    "Longstrider": {
        "automation": "full",
        "effects": effect("Longstrider", duration="1 hour", rounds=600,
                          modifiers=[{"kind": "speed_bonus", "value": 10}]),
    },
    "Mage Armor": {
        "automation": "full",
        "effects": effect("Mage Armor", duration="8 hours", rounds=None,
                          modifiers=[{"kind": "ac_base", "value": 13}]),
    },
    "Magic Missile": {"automation": "full"},
    "Protection from Evil and Good": {
        "automation": "partial",
        "attack": False,
        "effects": effect("Protection from Evil and Good", duration="10 minutes", rounds=100,
                          concentration=True, modifiers=[
            {"kind": "disadvantage", "against": True,
             "filter": {"rolls": ["attack"], "creature_types": OTHERWORLDLY}},
        ]),
        "by_hand": "Aberrations, Celestials, Elementals, Fey, Fiends and Undead can't Charm, "
        "Frighten or possess the target; if it already is, it saves against that with "
        "Advantage.",
    },
    "Purify Food and Drink": NARRATIVE,
    "Ray of Sickness": {
        "automation": "full",
        "effects": effect("Ray of Sickness", **UNTIL_CASTER_END, modifiers=gives("poisoned")),
    },
    "Sanctuary": {
        "automation": "partial",
        "attack": False,
        "save": None,
        "effects": effect("Sanctuary", duration="1 minute", rounds=10,
                          broken_by=["attack", "cast", "damage"]),
        "by_hand": "A creature that targets the warded creature with an attack roll or a "
        "damaging spell first makes a Wisdom save against your spell save DC: on a failure it "
        "picks a new target or loses the attack or spell.",
    },
    "Searing Smite": {"automation": "full"},
    "Shield": {"automation": "full"},
    "Shield of Faith": {"automation": "full"},
    "Silent Image": NARRATIVE,
    "Sleep": {
        "automation": "partial",
        "effects": effect("Sleep", **UNTIL_BEARER_END, concentration=True,
                          modifiers=gives("incapacitated")),
        "by_hand": "Creatures that don't sleep or are immune to Exhaustion are unaffected. At "
        "the end of its next turn the target repeats the save: on a failure it is Unconscious "
        "for the duration, until it takes damage or someone uses an action to wake it.",
    },
    "Speak with Animals": NARRATIVE,
    "Thunderwave": {
        "automation": "partial",
        "range_ft": 0,
        "by_hand": "A creature that fails the save is pushed 10 feet straight away from you; "
        "loose objects in the area are pushed too, and the boom is heard 300 feet away.",
    },
    "Unseen Servant": {
        "automation": "manual",
        "by_hand": "Place a token for the servant (AC 10, 1 Hit Point, Strength 2, Speed 30 "
        "feet); it obeys simple commands given with a Bonus Action.",
    },
    # --- Level 2 -----------------------------------------------------------------------
    "Acid Arrow": {
        "automation": "partial",
        "effects": effect("Acid Arrow", duration="until the end of its next turn", rounds=None,
                          triggers=[{"on": "turn_end", "damage": "{d}d4", "damage_type": "acid",
                                     "end": True}],
                          vars={"d": {"of": "slot"}}),
        "by_hand": "On a miss the target takes half the initial damage only.",
    },
    "Aid": {
        "automation": "full",
        "effects": effect("Aid", duration="8 hours", rounds=None, hp_max="{hp}",
                          vars={"hp": {"of": "slot", "steps": {
                              "2": 5, "3": 10, "4": 15, "5": 20, "6": 25, "7": 30, "8": 35,
                              "9": 40}}}),
        "by_hand": "",
    },
    "Alter Self": {
        "automation": "manual",
        "damage": "",
        "by_hand": "Pick one option: Aquatic Adaptation (Swim Speed), Change Appearance, or "
        "Natural Weapons (Unarmed Strikes deal 1d6 with your spellcasting ability): change "
        "the sheet.",
    },
    "Animal Messenger": NARRATIVE,
    "Arcane Lock": NARRATIVE,
    "Arcanist's Magic Aura": NARRATIVE,
    "Augury": NARRATIVE,
    "Barkskin": {
        "automation": "full",
        "effects": effect("Barkskin", **HOUR, modifiers=[{"kind": "ac_min", "value": 17}]),
    },
    "Blindness/Deafness": {
        "automation": "full",
        "effects": effect("Blindness/Deafness", duration="1 minute", rounds=10,
                          choose={"kind": "condition", "options": ["blinded", "deafened"]},
                          modifiers=[{"kind": "condition", "chosen": True}],
                          triggers=repeat_save("con")),
    },
    "Blur": {
        "automation": "partial",
        "attack": False,
        "range_ft": 0,
        "effects": [{"to": "self", "effect": {"name": "Blur", **MINUTE_CONC, "modifiers": [
            {"kind": "disadvantage", "against": True, "filter": {"rolls": ["attack"]}},
        ]}}],
        "by_hand": "An attacker that perceives you with Blindsight or Truesight is immune.",
    },
    "Calm Emotions": {
        "automation": "partial",
        "by_hand": "Only Humanoids. For each creature that fails, pick: Immunity to Charmed and "
        "Frightened (suppressed if it has them), or Indifferent to creatures of your choice "
        "until it or its allies take damage.",
    },
    "Continual Flame": NARRATIVE,
    "Darkness": {
        "automation": "partial",
        "by_hand": "The sphere is magical Darkness: Darkvision can't see through it and "
        "nonmagical light can't light it; it dispels overlapping light of level 2 or lower.",
    },
    "Darkvision": NARRATIVE,
    "Detect Thoughts": NARRATIVE,
    "Dragon's Breath": {
        "automation": "manual",
        "damage": "",
        "upcast": "",
        "save": None,
        "area": None,
        "targets": 1,
        "by_hand": "Until the spell ends the target can take a Magic action to exhale a 15-foot "
        "Cone: Dexterity save, 3d6 damage of the chosen type (Acid, Cold, Fire, Lightning or "
        "Poison; +1d6 per slot level above 2), half on a success.",
    },
    "Enhance Ability": {
        "automation": "full",
        "effects": effect("Enhance Ability", **HOUR_CONC,
                          choose={"kind": "ability", "options": ["str", "dex", "int", "wis",
                                                                  "cha"]},
                          modifiers=[{"kind": "advantage", "chosen": True,
                                      "filter": {"rolls": ["check"]}}]),
    },
    "Enlarge/Reduce": {
        "automation": "partial",
        "by_hand": "Only an unwilling creature saves. Enlarge: one size larger, Advantage on "
        "Strength checks and saves, +1d4 weapon and Unarmed Strike damage. Reduce: one size "
        "smaller, Disadvantage on them, 1d4 less damage (at least 1).",
    },
    "Enthrall": {
        "automation": "partial",
        "effects": effect("Enthrall", **MINUTE_CONC, modifiers=[
            {"kind": "roll_bonus", "value": -10,
             "filter": {"rolls": ["check"], "skills": ["perception"]}},
        ]),
        "by_hand": "Creatures you or your companions are fighting succeed automatically; the "
        "−10 also applies to Passive Perception.",
    },
    "Find Steed": {
        "automation": "manual",
        "by_hand": "Place a token for the steed (Otherworldly Steed: Celestial, Fey or Fiend) "
        "and give it to the caster's player; it shares the caster's Initiative.",
    },
    "Find Traps": NARRATIVE,
    "Flame Blade": {
        "automation": "partial",
        "casting_time": "action",
        "range_ft": 5,
        "targets": 1,
        "by_hand": "Casting it (a Bonus Action) evokes the blade; each cast here is one attack "
        "with it (a Magic action).",
    },
    "Flaming Sphere": {"automation": "full"},
    "Gentle Repose": NARRATIVE,
    "Gust of Wind": {
        "automation": "partial",
        "range_ft": 0,
        "by_hand": "A creature that fails is pushed 15 feet along the Line; one ending its turn "
        "in the Line saves again. Moving toward you costs 2 feet per foot. A Bonus Action "
        "turns the Line.",
    },
    "Heat Metal": {
        "automation": "partial",
        "attack": False,
        "save": None,
        "targets": 1,
        "by_hand": "A creature holding or wearing the object makes a Constitution save or drops "
        "it; if it can't, it has Disadvantage on attack rolls and ability checks until the "
        "start of your next turn. A Bonus Action on later turns deals the damage again.",
    },
    "Hold Person": {
        "automation": "partial",
        "by_hand": "Only a Humanoid.",
    },
    "Invisibility": {
        "automation": "full",
        "attack": False,
        "effects": effect("Invisibility", **HOUR_CONC, modifiers=gives("invisible"),
                          broken_by=["attack", "cast", "damage"]),
    },
    "Knock": NARRATIVE,
    "Lesser Restoration": {
        "automation": "full",
        "cures": ["blinded", "deafened", "paralyzed", "poisoned"],
        "cure_limit": 1,
    },
    "Levitate": {
        "automation": "partial",
        "targets": 1,
        "by_hand": "Only an unwilling creature saves. The target rises up to 20 feet and can "
        "move only by pushing or pulling against surfaces; you can move it 20 feet up or down "
        "on your turn.",
    },
    "Locate Animals or Plants": NARRATIVE,
    "Locate Object": NARRATIVE,
    "Magic Mouth": NARRATIVE,
    "Magic Weapon": {
        "automation": "partial",
        "attack": False,
        "targets": 1,
        "effects": effect("Magic Weapon (+{b})", **HOUR, modifiers=[
            {"kind": "roll_bonus", "value": 1, "scale": "b",
             "filter": {"rolls": ["attack"], "attacks": ["weapon"]}},
            {"kind": "damage_bonus", "value": 1, "scale": "b",
             "filter": {"rolls": ["attack"], "attacks": ["weapon"]}},
        ], vars={"b": {"of": "slot", "steps": {"2": 1, "3": 2, "6": 3}}}),
        "by_hand": "Only the touched weapon is magic: here every weapon attack of the target "
        "gets the bonus.",
    },
    "Mind Spike": {
        "automation": "partial",
        "by_hand": "On a failed save you know where the target is until the spell ends: it "
        "can't hide from you and gains no benefit from being Invisible against you.",
    },
    "Mirror Image": {
        "automation": "manual",
        "attack": False,
        "range_ft": 0,
        "by_hand": "Each time an attack hits you, roll a d6 for each duplicate left: on a 3 or "
        "higher one duplicate is hit instead and destroyed. Three duplicates.",
    },
    "Misty Step": {
        "automation": "manual",
        "range_ft": 0,
        "by_hand": "Move your token up to 30 feet to an unoccupied space you can see.",
    },
    "Moonbeam": {
        "automation": "partial",
        "by_hand": "A shape-shifted creature that fails reverts to its true form and can't "
        "shape-shift until it leaves the Cylinder.",
    },
    "Pass without Trace": {
        "automation": "partial",
        "area": None,
        "range_ft": 0,
        "effects": [{"to": "self", "effect": {"name": "Pass without Trace", **HOUR_CONC,
                                              "aura": {"radius_ft": 30}, "modifiers": [
            {"kind": "roll_bonus", "value": 10,
             "filter": {"rolls": ["check"], "skills": ["stealth"]}},
        ]}}],
        "by_hand": "The bonus reaches your allies within 30 feet (the spell: creatures you "
        "choose); no one in the aura leaves tracks.",
    },
    "Phantasmal Force": {
        "automation": "partial",
        "damage": "",
        "damage_type": "",
        "area": None,
        "targets": 1,
        "by_hand": "On a failed save the target perceives the phantasm (up to a 10-foot Cube); "
        "on each of your turns it can deal 2d8 Psychic damage to the target in or within 5 "
        "feet of it. A Study action with Intelligence (Investigation) against your spell save "
        "DC ends it.",
    },
    "Prayer of Healing": {
        "automation": "partial",
        "heal": "healing",
        "by_hand": "The targets also gain the benefits of a Short Rest; a creature can't be "
        "affected again until it finishes a Long Rest.",
    },
    "Protection from Poison": {
        "automation": "partial",
        "damage_type": "",
        "cures": ["poisoned"],
        "effects": effect("Protection from Poison", **HOUR,
                          modifiers=[{"kind": "resist", "types": ["poison"]}]),
        "by_hand": "The target also has Advantage on saves to avoid or end the Poisoned "
        "condition.",
    },
    "Ray of Enfeeblement": {
        "automation": "partial",
        "attack": False,
        "damage": "",
        "effects": [
            *effect("Ray of Enfeeblement", **MINUTE_CONC, modifiers=[
                {"kind": "disadvantage",
                 "filter": {"rolls": ["attack", "check", "save"], "abilities": ["str"]}},
            ], triggers=repeat_save("con")),
            {"to": "saved", "effect": {"name": "Ray of Enfeeblement", **UNTIL_CASTER_START,
                                       "modifiers": [{"kind": "disadvantage", "spent": True,
                                                      "filter": {"rolls": ["attack"]}}]}},
        ],
        "by_hand": "On a failed save the target also subtracts 1d8 from all its damage rolls.",
    },
    "Rope Trick": NARRATIVE,
    "Scorching Ray": {"automation": "full", "rays": True},
    "See Invisibility": {
        "automation": "manual",
        "range_ft": 0,
        "by_hand": "You see Invisible creatures and objects: their invisibility gives no "
        "benefit against you (remove the Invisible condition's effects by hand).",
    },
    "Shatter": {
        "automation": "partial",
        "by_hand": "Constructs make the save with Disadvantage; nonmagical objects in the area "
        "take the damage too.",
    },
    "Shining Smite": {"automation": "full"},
    "Silence": {
        "automation": "partial",
        "by_hand": "Only spells with a Verbal component are impossible in the sphere.",
    },
    "Spider Climb": NARRATIVE,
    "Spike Growth": {
        "automation": "partial",
        "by_hand": "The area is Difficult Terrain; a creature that couldn't see it when cast "
        "needs a Search action and a Wisdom (Perception or Survival) check against your spell "
        "save DC to notice it.",
    },
    "Spiritual Weapon": {
        "automation": "partial",
        "attack": True,
        "targets": 1,
        "by_hand": "The first attack comes with the cast; as a Bonus Action on later turns "
        "move the weapon up to 20 feet and attack a creature within 5 feet of it.",
    },
    "Suggestion": {
        "automation": "partial",
        "effects": effect("Suggestion", duration="8 hours", rounds=None, concentration=True,
                          modifiers=gives("charmed"), broken_by=["harmed"]),
        "by_hand": "The Charmed target pursues the suggested activity; the spell ends when it "
        "is done.",
    },
    "Warding Bond": {
        "automation": "partial",
        "targets": 1,
        "effects": effect("Warding Bond", **HOUR, modifiers=[
            {"kind": "ac_bonus", "value": 1},
            {"kind": "roll_bonus", "value": 1, "filter": {"rolls": ["save"]}},
            {"kind": "resist", "types": DAMAGE_TYPES},
        ]),
        "by_hand": "Each time the target takes damage, you take the same amount. It ends if you "
        "drop to 0 Hit Points or are more than 60 feet apart.",
    },
    "Web": {
        "automation": "partial",
        "by_hand": "The webs are Difficult Terrain and Lightly Obscured; unanchored webs "
        "collapse at the start of your next turn. A Restrained creature can take an action "
        "for a Strength (Athletics) check against your spell save DC to free itself. Fire "
        "burns a 5-foot cube in 1 round (2d4 Fire).",
    },
    "Zone of Truth": NARRATIVE,
    # --- Level 3 -----------------------------------------------------------------------
    "Animate Dead": {
        "automation": "manual",
        "by_hand": "Place a Skeleton or Zombie token per corpse or pile of bones and give it to "
        "the caster's player; a Bonus Action commands them. Control lasts 24 hours; casting "
        "again reasserts it over up to four (two more per slot level above 3).",
    },
    "Beacon of Hope": {
        "automation": "full",
        "save": None,
        "heal": "",
        "effects": effect("Beacon of Hope", **MINUTE_CONC, modifiers=[
            {"kind": "advantage", "filter": {"rolls": ["save"], "abilities": ["wis"]}},
            {"kind": "advantage", "filter": {"rolls": ["save"], "death": True}},
            {"kind": "heal_max", "against": True, "filter": {"rolls": ["heal"]}},
        ]),
    },
    "Bestow Curse": {
        "automation": "partial",
        "attack": False,
        "damage": "",
        "damage_type": "",
        "effects": effect("Bestow Curse", **MINUTE_CONC, curse=True,
                          choose={"kind": "ability"},
                          modifiers=[{"kind": "disadvantage", "chosen": True,
                                      "filter": {"rolls": ["check", "save"]}}]),
        "by_hand": "Here the curse is Disadvantage on checks and saves of the chosen ability. "
        "Other curses: Disadvantage on attacks against you, a Wisdom save each turn or Dodge, "
        "or +1d8 Necrotic when you damage it. A level 4+ slot lasts longer (see the text).",
    },
    "Blink": {
        "automation": "manual",
        "damage": "",
        "range_ft": 0,
        "by_hand": "Roll 1d6 at the end of each of your turns: on 4–6 you vanish to the "
        "Ethereal Plane until the start of your next turn (remove your token from the fight), "
        "then reappear within 10 feet.",
    },
    "Call Lightning": {
        "automation": "partial",
        "area": {"shape": "cylinder", "size_ft": 5},
        "by_hand": "On later turns a Magic action calls another bolt on any point under the "
        "cloud: cast it again and give the slot back. In a storm outdoors, +1d10 damage.",
    },
    "Clairvoyance": NARRATIVE,
    "Conjure Animals": {
        "automation": "partial",
        "save": "dex",
        "half_on_save": False,
        "targets": 0,
        "area": {"shape": "sphere", "size_ft": 15},
        "zone": {"when": ["enter", "turn_end"], "affects": "enemies", "move_ft": 30,
                 "move_cost": "free"},
        "by_hand": "You have Advantage on Strength saves within 5 feet of the pack; you choose "
        "whether a creature near it saves (here: every enemy).",
    },
    "Counterspell": {
        "automation": "full",
    },
    "Create Food and Water": NARRATIVE,
    "Daylight": NARRATIVE,
    "Dispel Magic": {
        "automation": "partial",
        "targets": 1,
        "dispels": "spells",
        "by_hand": "An object or a magical effect that isn't on a creature: end it by hand.",
    },
    "Fear": {
        "automation": "partial",
        "range_ft": 0,
        "effects": effect("Fear", **MINUTE_CONC, modifiers=gives("frightened")),
        "by_hand": "A creature that fails drops what it holds and must Dash away from you on "
        "its turns; it repeats the save only when it ends a turn out of your line of sight.",
    },
    "Fireball": {"automation": "full"},
    "Fly": {
        "automation": "partial",
        "effects": effect("Fly", duration="10 minutes", rounds=100, concentration=True),
        "by_hand": "The target has a Fly Speed of 60 feet and can hover; when the spell ends it "
        "falls if still aloft.",
    },
    "Gaseous Form": {
        "automation": "partial",
        "save": None,
        "damage_type": "",
        "effects": effect("Gaseous Form", **HOUR_CONC, ends_if=["unconscious", "dead"],
                          modifiers=[
            {"kind": "resist", "types": ["bludgeoning", "piercing", "slashing"]},
            {"kind": "condition_immunity", "types": ["prone"]},
            {"kind": "advantage", "filter": {"rolls": ["save"], "abilities": ["str", "dex",
                                                                               "con"]}},
            {"kind": "cant", "types": ["attack", "cast"]},
            {"kind": "speed_set", "value": 10},
        ]),
        "by_hand": "The Speed is a Fly Speed and it can hover; it can enter other creatures' "
        "spaces, can't talk or use objects. A Magic action ends it.",
    },
    "Glyph of Warding": {
        "automation": "manual",
        "area": None,
        "by_hand": "When the glyph is triggered: an explosive rune (20-foot Sphere, Dexterity "
        "save, 5d8 of the chosen type, +1d8 per slot level above 3, half on a success) or the "
        "stored spell, cast then on the creature that triggered it.",
    },
    "Haste": {
        "automation": "partial",
        "save": None,
        "effects": effect("Haste", **MINUTE_CONC, then="lethargy", modifiers=[
            {"kind": "ac_bonus", "value": 2},
            {"kind": "advantage", "filter": {"rolls": ["save"], "abilities": ["dex"]}},
            {"kind": "speed_mult", "value": 200},
        ]),
        "by_hand": "The target has one more action on each of its turns, only to Attack (one "
        "attack), Dash, Disengage, Hide or Utilize.",
    },
    "Hypnotic Pattern": {
        "automation": "partial",
        "effects": effect("Hypnotic Pattern", **MINUTE_CONC, broken_by=["hurt"], modifiers=[
            *gives("charmed", "incapacitated"), {"kind": "speed_set"},
        ]),
        "by_hand": "Only creatures that can see the pattern save. Someone else can use an "
        "action to shake a creature out of it (remove the effect).",
    },
    "Lightning Bolt": {"automation": "full"},
    "Magic Circle": {
        "automation": "manual",
        "attack": False,
        "save": None,
        "by_hand": "Creatures of the chosen types (Celestials, Elementals, Fey, Fiends, Undead) "
        "can't willingly enter the Cylinder, have Disadvantage on attacks against creatures "
        "in it and can't charm, frighten or possess them; or the reverse, keeping them in.",
    },
    "Major Image": NARRATIVE,
    "Mass Healing Word": {"automation": "full", "heal": "healing"},
    "Meld into Stone": {**NARRATIVE, "damage": "", "damage_type": ""},
    "Nondetection": NARRATIVE,
    "Phantom Steed": {
        "automation": "manual",
        "by_hand": "Place a Riding Horse token with a Speed of 100 feet for the rider; it "
        "vanishes if it takes any damage.",
    },
    "Plant Growth": NARRATIVE,
    "Protection from Energy": {
        "automation": "full",
        "targets": 1,
        "effects": effect("Protection from Energy", **HOUR_CONC,
                          choose={"kind": "damage_type",
                                  "options": ["acid", "cold", "fire", "lightning", "thunder"]},
                          modifiers=[{"kind": "resist", "chosen": True}]),
    },
    "Remove Curse": {
        "automation": "partial",
        "targets": 1,
        "dispels": "curses",
        "by_hand": "A cursed magic item keeps its curse, but its owner's Attunement ends.",
    },
    "Revivify": {
        "automation": "partial",
        "heal": "revive",
        "by_hand": "Only a creature that died within the last minute, not of old age; it "
        "needs a 300 GP diamond, consumed.",
    },
    "Sending": NARRATIVE,
    "Sleet Storm": {
        "automation": "partial",
        "by_hand": "The Cylinder is Heavily Obscured and Difficult Terrain; exposed flames in it "
        "go out.",
    },
    "Slow": {
        "automation": "partial",
        "effects": effect("Slow", **MINUTE_CONC, triggers=repeat_save("wis"), modifiers=[
            {"kind": "ac_bonus", "value": -2},
            {"kind": "roll_bonus", "value": -2, "filter": {"rolls": ["save"],
                                                           "abilities": ["dex"]}},
            {"kind": "speed_mult", "value": 50},
            {"kind": "cant", "types": ["reactions"]},
        ]),
        "by_hand": "On its turns the target takes an action or a Bonus Action, not both, and "
        "only one attack; a spell with a Somatic component fails on 1–25 on a d100.",
    },
    "Speak with Dead": NARRATIVE,
    "Speak with Plants": NARRATIVE,
    "Spirit Guardians": {
        "automation": "partial",
        "by_hand": "An evil caster's spirits deal Necrotic damage instead of Radiant.",
    },
    "Stinking Cloud": {
        "automation": "partial",
        "by_hand": "The cloud is Heavily Obscured; creatures that don't breathe or are immune "
        "to poison succeed. A strong wind disperses it.",
    },
    "Tiny Hut": NARRATIVE,
    "Tongues": NARRATIVE,
    "Vampiric Touch": {
        "automation": "partial",
        "range_ft": 5,
        "drain": 50,
        "by_hand": "Until the spell ends, a Magic action on each of your turns makes the attack "
        "again: cast it again and give the slot back.",
    },
    "Water Breathing": NARRATIVE,
    "Water Walk": NARRATIVE,
    "Wind Wall": {
        "automation": "partial",
        "by_hand": "Choose the creatures in the wall (up to 50 feet long, 1 foot thick). Small "
        "flying creatures can't pass; ordinary arrows and bolts through it miss.",
    },
    # --- Level 4 -----------------------------------------------------------------------
    "Arcane Eye": NARRATIVE,
    "Aura of Life": {
        "automation": "partial",
        "damage_type": "",
        "heal": "",
        "area": None,
        "range_ft": 0,
        "effects": [{"to": "self", "effect": {"name": "Aura of Life", "duration": "10 minutes",
                                              "rounds": 100, "concentration": True,
                                              "aura": {"radius_ft": 30}, "modifiers": [
            {"kind": "resist", "types": ["necrotic"]},
        ]}}],
        "by_hand": "Hit Point maximums in the aura can't be reduced; an ally that starts its turn "
        "in it with 0 Hit Points regains 1 Hit Point.",
    },
    "Banishment": {
        "automation": "partial",
        "effects": effect("Banishment", **MINUTE_CONC, modifiers=gives("incapacitated")),
        "by_hand": "The target is on a demiplane: hide its token until the spell ends. An "
        "Aberration, Celestial, Elemental, Fey or Fiend banished for the full minute doesn't "
        "come back.",
    },
    "Black Tentacles": {
        "automation": "partial",
        "by_hand": "The area is Difficult Terrain. A Restrained creature can take an action for "
        "a Strength (Athletics) check against your spell save DC to free itself.",
    },
    "Blight": {
        "automation": "partial",
        "by_hand": "A Plant creature fails the save automatically; a nonmagical plant simply "
        "withers.",
    },
    "Charm Monster": {
        "automation": "partial",
        "effects": effect("Charm Monster", **HOUR, modifiers=gives("charmed"),
                          broken_by=["harmed"]),
        "by_hand": "The target saves with Advantage if you or your allies are fighting it.",
    },
    "Compulsion": {
        "automation": "partial",
        "effects": effect("Compulsion", **MINUTE_CONC, modifiers=gives("charmed")),
        "by_hand": "A Bonus Action designates a direction: each Charmed target moves as far as it "
        "can that way on its next turn, then repeats the save (a success ends it).",
    },
    "Confusion": {
        "automation": "partial",
        "damage": "",
        "effects": effect("Confusion", **MINUTE_CONC, triggers=repeat_save("wis"),
                          modifiers=[{"kind": "cant", "types": ["bonus_actions", "reactions"]}]),
        "by_hand": "At the start of each of its turns the target rolls 1d10: 1 moves in a random "
        "direction, 2–6 does nothing, 7–8 attacks a random creature in reach, 9–10 acts "
        "freely. The radius grows 5 feet per slot level above 4.",
    },
    "Conjure Minor Elementals": {
        "automation": "partial",
        "damage": "",
        "upcast": "",
        "area": None,
        "range_ft": 0,
        "effects": [{"to": "self", "effect": {
            "name": "Conjure Minor Elementals", "duration": "10 minutes", "rounds": 100,
            "concentration": True,
            "choose": {"kind": "damage_type", "options": ["acid", "cold", "fire", "lightning"]},
            "modifiers": [{"kind": "damage_dice", "dice": "{d}d8", "chosen": True,
                           "filter": {"rolls": ["attack"]}}],
            "vars": {"d": {"of": "slot", "steps": {"4": 2, "5": 3, "6": 4, "7": 5, "8": 6,
                                                   "9": 7}}},
        }}],
        "by_hand": "Only hits on creatures within 15 feet of you get the extra damage; its type "
        "is picked once here, not at each attack. The ground near you is Difficult Terrain for "
        "your enemies.",
    },
    "Conjure Woodland Beings": {
        "automation": "partial",
        "zone": {"when": ["enter", "turn_end"], "follows": True, "affects": "enemies"},
        "by_hand": "You choose who saves (here: every enemy). You can take the Disengage action "
        "as a Bonus Action while the spell lasts.",
    },
    "Control Water": {
        "automation": "manual",
        "by_hand": "Pick Flood, Part Water, Redirect Flow or Whirlpool (a creature entering it or "
        "ending its turn there makes a Strength save: 2d8 Bludgeoning, half on a success); a "
        "Magic action repeats or changes it.",
    },
    "Death Ward": {
        "automation": "full",
        "effects": effect("Death Ward", duration="8 hours", rounds=None,
                          modifiers=[{"kind": "survive"}]),
    },
    "Dimension Door": {
        "automation": "manual",
        "damage": "",
        "damage_type": "",
        "by_hand": "Move your token (and one willing creature within 5 feet) up to 500 feet; "
        "arriving in an occupied space deals 4d6 Force damage to each and the teleport fails.",
    },
    "Divination": NARRATIVE,
    "Dominate Beast": {
        "automation": "partial",
        "effects": effect("Dominate Beast", **MINUTE_CONC, modifiers=gives("charmed"),
                          triggers=[{"on": "hurt", "save": {"ability": "wis"},
                                     "end_on_save": True}]),
        "by_hand": "Only a Beast; it saves with Advantage if you or your allies are fighting it. "
        "You command it telepathically. A higher slot lasts longer (see the text).",
    },
    "Fabricate": NARRATIVE,
    "Faithful Hound": {
        "automation": "partial",
        "half_on_save": False,
        "area": {"shape": "sphere", "size_ft": 5},
        "zone": {"when": ["source_turn_start"], "affects": "enemies", "move_ft": 30,
                 "move_cost": "action"},
        "by_hand": "The hound bites only one enemy within 5 feet at the start of your turns. It "
        "barks at intruders who don't speak the password and has Truesight 30 feet.",
    },
    "Fire Shield": {
        "automation": "full",
        "attack": False,
        "damage": "",
        "damage_type": "",
        "range_ft": 0,
        "effects": [{"to": "self", "effect": {
            "name": "Fire Shield", "duration": "10 minutes", "rounds": 100,
            "choose": {"kind": "damage_type", "options": ["cold", "fire"]},
            "modifiers": [
                {"kind": "resist", "chosen": True},
                {"kind": "thorns", "dice": "2d8", "unchosen": True,
                 "filter": {"rolls": ["attack"], "attacks": ["melee"], "range": "near"}},
            ],
        }}],
    },
    "Freedom of Movement": {
        "automation": "partial",
        "save": None,
        "damage": "",
        "damage_type": "",
        "area": None,
        "targets": 1,
        "upcast_targets": 1,
        "effects": effect("Freedom of Movement", **HOUR, modifiers=[
            {"kind": "condition_immunity", "types": ["paralyzed", "restrained"]},
        ]),
        "by_hand": "Difficult Terrain doesn't slow the target, magic can't reduce its Speed, it "
        "has a Swim Speed and spends 5 feet to escape nonmagical restraints or a grapple.",
    },
    "Giant Insect": {
        "automation": "manual",
        "by_hand": "Place a Giant Insect token (centipede, spider or wasp) and give it to the "
        "caster's player; it acts right after the caster.",
    },
    "Greater Invisibility": {
        "automation": "full",
        "targets": 1,
        "description": "A creature you touch has the Invisible condition until the spell ends.",
        "effects": effect("Greater Invisibility", **MINUTE_CONC, modifiers=gives("invisible")),
    },
    "Guardian of Faith": {
        "automation": "partial",
        "damage": "20",
        "area": {"shape": "sphere", "size_ft": 10},
        "zone": {"when": ["enter", "turn_start"], "affects": "enemies"},
        "by_hand": "The guardian occupies its space and vanishes once it has dealt 60 damage in "
        "all.",
    },
    "Hallucinatory Terrain": NARRATIVE,
    "Ice Storm": {
        "automation": "partial",
        "area": {"shape": "cylinder", "size_ft": 20},
        "extra_damage": [{"formula": "4d6", "type": "cold"}],
        "by_hand": "The ground in the Cylinder is Difficult Terrain until the end of your next "
        "turn.",
    },
    "Locate Creature": NARRATIVE,
    "Phantasmal Killer": {
        "automation": "full",
        "attack": False,
        "effects": effect("Phantasmal Killer", **MINUTE_CONC, modifiers=[
            {"kind": "disadvantage", "filter": {"rolls": ["attack", "check"]}},
        ], triggers=[{"on": "turn_end", "save": {"ability": "wis"}, "damage": "{d}d10",
                      "damage_type": "psychic", "end_on_save": True}],
            vars={"d": {"of": "slot", "steps": {"4": 4, "5": 5, "6": 6, "7": 7, "8": 8,
                                                "9": 9}}}),
    },
    "Polymorph": {
        "automation": "partial",
        "heal": "",
        "effects": effect("Polymorph", **HOUR_CONC,
                          modifiers=[{"kind": "cant", "types": ["cast"]}]),
        "by_hand": "Give the target the chosen Beast's statistics (Challenge Rating up to its own "
        "or its level) and Temporary Hit Points equal to the Beast's Hit Points; the spell "
        "ends when they are gone.",
    },
    "Private Sanctum": NARRATIVE,
    "Resilient Sphere": {
        "automation": "partial",
        "targets": 1,
        "effects": effect("Resilient Sphere", **MINUTE_CONC, modifiers=[
            {"kind": "immune", "types": DAMAGE_TYPES},
            {"kind": "speed_mult", "value": 50},
        ]),
        "by_hand": "Only an unwilling creature saves. Nothing passes the sphere: the creature "
        "inside can't damage anything outside either.",
    },
    "Secret Chest": NARRATIVE,
    "Stone Shape": NARRATIVE,
    "Stoneskin": {
        "automation": "full",
        "damage_type": "",
        "effects": effect("Stoneskin", **HOUR_CONC, modifiers=[
            {"kind": "resist", "types": ["bludgeoning", "piercing", "slashing"]},
        ]),
    },
    "Vitriolic Sphere": {
        "automation": "full",
        "effects": effect("Vitriolic Sphere", duration="until the end of its next turn",
                          rounds=None,
                          triggers=[{"on": "turn_end", "damage": "5d4", "damage_type": "acid",
                                     "end": True}]),
    },
    "Wall of Fire": {
        "automation": "partial",
        "area": {"shape": "line", "size_ft": 60, "width_ft": 10},
        "zone": {"when": ["cast", "enter", "turn_end"], "affects": "all"},
        "by_hand": "Only one side of the wall (your choice) burns, 10 feet deep; the wall can be "
        "a ring 20 feet across instead, and it is opaque.",
    },
    # --- Level 5 -----------------------------------------------------------------------
    "Animate Objects": {
        "automation": "manual",
        "by_hand": "Place an Animated Object token per object (up to your spellcasting modifier; "
        "Large counts 2, Huge 3) and give them to the caster's player; they act right after "
        "the caster.",
    },
    "Antilife Shell": {
        "automation": "manual",
        "by_hand": "Creatures other than Constructs and Undead can't pass or reach into the "
        "10-foot Emanation around you; spells and ranged or reach attacks still go through.",
    },
    "Arcane Hand": {
        "automation": "partial",
        "attack": True,
        "damage": "5d8",
        "damage_type": "force",
        "upcast": "2d8",
        "add_modifier": False,
        "targets": 1,
        "by_hand": "Each cast here is the Clenched Fist (a later Bonus Action: cast again and "
        "give the slot back). Forceful Hand (Strength save, push), Grasping Hand (Dexterity "
        "save, Grappled, crush 4d6 + modifier) and Interposing Hand by hand.",
    },
    "Awaken": NARRATIVE,
    "Cloudkill": {
        "automation": "partial",
        "by_hand": "The fog is Heavily Obscured; a strong wind disperses it.",
    },
    "Commune": NARRATIVE,
    "Commune with Nature": NARRATIVE,
    "Cone of Cold": {"automation": "full", "range_ft": 0},
    "Conjure Elemental": {
        "automation": "partial",
        "half_on_save": False,
        "damage_type": "lightning",
        "damage_choice": ["lightning", "thunder", "fire", "cold"],
        "targets": 0,
        "area": {"shape": "sphere", "size_ft": 10},
        "zone": {"when": ["enter"], "affects": "enemies"},
        "effects": effect("Conjure Elemental", **MINUTE_CONC, modifiers=gives("restrained"),
                          triggers=[{"on": "turn_start", "save": {"ability": "dex"},
                                     "damage": "{d}d8", "end_on_save": True}],
                          vars={"d": {"of": "slot", "steps": {"5": 4, "6": 5, "7": 6, "8": 7,
                                                              "9": 8}}}),
        "by_hand": "Also a creature starting its turn within 5 feet of the spirit saves, only "
        "while it restrains no one. The repeated damage is of the spirit's type.",
    },
    "Contact Other Plane": {
        "automation": "manual",
        "save": None,
        "damage": "",
        "damage_type": "",
        "by_hand": "Make a DC 15 Intelligence save: on a success ask up to five questions; on a "
        "failure take 6d6 Psychic damage and be Incapacitated until a Long Rest.",
    },
    "Contagion": {
        "automation": "partial",
        "half_on_save": False,
        "targets": 1,
        "effects": effect("Contagion", duration="7 days", rounds=None,
                          choose={"kind": "ability"}, modifiers=[
            *gives("poisoned"),
            {"kind": "disadvantage", "chosen": True, "filter": {"rolls": ["save"]}},
        ]),
        "by_hand": "The target repeats the Constitution save at the end of each of its turns: "
        "three successes end it, three failures make it last 7 days. Ending its Poisoned "
        "condition needs a Constitution save.",
    },
    "Creation": NARRATIVE,
    "Dispel Evil and Good": {
        "automation": "partial",
        "attack": False,
        "range_ft": 0,
        "effects": [{"to": "self", "effect": {"name": "Dispel Evil and Good", **MINUTE_CONC,
                                              "modifiers": [
            {"kind": "disadvantage", "against": True,
             "filter": {"rolls": ["attack"],
                        "creature_types": ["celestial", "elemental", "fey", "fiend",
                                           "undead"]}},
        ]}}],
        "by_hand": "Ending it early: Break Enchantment (a touch ends Charmed, Frightened or "
        "possession by those creatures) or Dismissal (Charisma save or sent home).",
    },
    "Dominate Person": {
        "automation": "partial",
        "effects": effect("Dominate Person", **MINUTE_CONC, modifiers=gives("charmed"),
                          triggers=[{"on": "hurt", "save": {"ability": "wis"},
                                     "end_on_save": True}]),
        "by_hand": "Only a Humanoid; it saves with Advantage if you or your allies are fighting "
        "it. You command it telepathically. A higher slot lasts longer (see the text).",
    },
    "Dream": {**NARRATIVE, "save": None, "damage": "", "damage_type": ""},
    "Flame Strike": {
        "automation": "full",
        "area": {"shape": "cylinder", "size_ft": 10},
        "extra_damage": [{"formula": "5d6", "type": "radiant", "upcast": "1d6"}],
    },
    "Geas": {
        "automation": "partial",
        "damage": "",
        "damage_type": "",
        "effects": effect("Geas", duration="30 days", rounds=None, modifiers=gives("charmed")),
        "by_hand": "Acting against the command deals 5d10 Psychic damage, once a day. Remove "
        "Curse, Greater Restoration or Wish end it; a level 7+ slot lasts longer.",
    },
    "Greater Restoration": {
        "automation": "partial",
        "cures": ["charmed", "petrified"],
        "cure_limit": 1,
        "by_hand": "Instead of a condition it can end 1 Exhaustion level, a curse, a reduction "
        "to an ability score or to the Hit Point maximum.",
    },
    "Hallow": NARRATIVE,
    "Hold Monster": {
        "automation": "full",
        "effects": effect("Hold Monster", **MINUTE_CONC, modifiers=gives("paralyzed"),
                          triggers=repeat_save("wis")),
    },
    "Insect Plague": {
        "automation": "partial",
        "by_hand": "The Sphere is Lightly Obscured and Difficult Terrain.",
    },
    "Legend Lore": NARRATIVE,
    "Mass Cure Wounds": {"automation": "full"},
    "Mislead": {
        "automation": "partial",
        "attack": False,
        "range_ft": 0,
        "effects": [{"to": "self", "effect": {"name": "Mislead", **HOUR_CONC,
                                              "modifiers": gives("invisible"),
                                              "broken_by": ["attack", "cast", "damage"]}}],
        "by_hand": "Place a token for the illusory double; a Magic action moves it up to twice "
        "your Speed.",
    },
    "Modify Memory": {
        "automation": "partial",
        "effects": effect("Modify Memory", **MINUTE_CONC, broken_by=["hurt"],
                          modifiers=gives("charmed", "incapacitated")),
        "by_hand": "The target saves with Advantage if you are fighting it; another spell "
        "targeting it ends the charm. The memories change when the spell ends.",
    },
    "Passwall": NARRATIVE,
    "Planar Binding": {**NARRATIVE, "save": None},
    "Raise Dead": {
        "automation": "partial",
        "heal": "revive",
        "targets": 1,
        "effects": effect("Raise Dead", duration="until 4 Long Rests", rounds=None, wanes=True,
                          modifiers=[{"kind": "roll_bonus", "value": -4,
                                      "filter": {"rolls": ["attack", "check", "save"]}}]),
        "by_hand": "Only a creature dead for 10 days or less, not Undead, with its vital body "
        "parts; it needs a 500 GP diamond, consumed.",
    },
    "Reincarnate": {
        "automation": "manual",
        "damage": "",
        "by_hand": "The dead Humanoid comes back in a new body: roll 1d10 for its species (1 "
        "roll again, 2 Dragonborn, 3 Dwarf, 4 Elf, 5 Gnome, 6 Goliath, 7 Halfling, 8 Human, "
        "9 Orc, 10 Tiefling) and change the sheet.",
    },
    "Scrying": {**NARRATIVE, "save": None},
    "Seeming": {**NARRATIVE, "save": None},
    "Summon Dragon": {
        "automation": "manual",
        "by_hand": "Place a Draconic Spirit token (its level = the slot's) and give it to the "
        "caster's player; it acts right after the caster.",
    },
    "Telekinesis": {
        "automation": "partial",
        "effects": effect("Telekinesis", **UNTIL_CASTER_END, modifiers=gives("restrained")),
        "by_hand": "On a failed save move the target up to 30 feet (drag its token); objects "
        "instead by hand. A Magic action on later turns does it again: cast again and give "
        "the slot back.",
    },
    "Telepathic Bond": NARRATIVE,
    "Teleportation Circle": NARRATIVE,
    "Tree Stride": NARRATIVE,
    "Wall of Force": {
        "automation": "manual",
        "by_hand": "Draw the wall (ten 10-foot panels, or a dome or globe up to 10 feet in "
        "radius): nothing passes through it, it is immune to damage and to Dispel Magic.",
    },
    "Wall of Stone": {
        "automation": "manual",
        "save": None,
        "damage_type": "",
        "by_hand": "Draw the wall (ten 10-by-10-foot panels, AC 15, 30 Hit Points per inch of "
        "thickness); a creature enclosed by it makes a Dexterity save to move out with its "
        "Reaction.",
    },
    # --- Level 6 -----------------------------------------------------------------------
    "Blade Barrier": {
        "automation": "partial",
        "area": {"shape": "line", "size_ft": 100, "width_ft": 5},
        "zone": {"when": ["cast", "enter", "turn_end"], "affects": "all"},
        "by_hand": "The wall can be a ring 60 feet across instead. It gives Three-Quarters Cover "
        "and its space is Difficult Terrain.",
    },
    "Chain Lightning": {
        "automation": "partial",
        "targets": 4,
        "by_hand": "The three other targets must be within 30 feet of the first.",
    },
    "Circle of Death": {"automation": "full"},
    "Conjure Fey": {
        "automation": "partial",
        "targets": 1,
        "effects": effect("Conjure Fey", **UNTIL_CASTER_START, modifiers=gives("frightened")),
        "by_hand": "The spirit attacks a creature within 5 feet of it (place a token for it). "
        "On later turns a Bonus Action teleports it up to 30 feet and attacks again: cast "
        "again and give the slot back.",
    },
    "Contingency": {
        "automation": "manual",
        "by_hand": "When the trigger occurs, cast the contingent spell (level 5 or lower, on "
        "you) without spending its slot again; then Contingency ends.",
    },
    "Create Undead": {
        "automation": "manual",
        "by_hand": "Place a Ghoul token per corpse (more, or Ghasts, Wights and Mummies, with a "
        "higher slot) and give them to the caster's player; a Bonus Action commands them.",
    },
    "Disintegrate": {"automation": "full", "upcast": "3d6", "lethal": True},
    "Eyebite": {
        "automation": "partial",
        "range_ft": 60,
        "targets": 1,
        "effects": effect("Eyebite", **MINUTE_CONC,
                          choose={"kind": "condition",
                                  "options": ["unconscious", "frightened", "poisoned"]},
                          modifiers=[{"kind": "condition", "chosen": True}]),
        "by_hand": "Asleep: the target wakes if it takes damage or is shaken awake. Panicked: "
        "it Dashes away from you on its turns. A Magic action on later turns targets another "
        "creature: cast again and give the slot back.",
    },
    "Find the Path": NARRATIVE,
    "Flesh to Stone": {
        "automation": "partial",
        "effects": [
            {"to": "targets", "effect": {"name": "Flesh to Stone", **MINUTE_CONC,
                                         "modifiers": gives("restrained")}},
            {"to": "saved", "effect": {"name": "Flesh to Stone (slowed)", **UNTIL_CASTER_START,
                                       "modifiers": [{"kind": "speed_set", "value": 0}]}},
        ],
        "by_hand": "The Restrained target saves again at the end of each of its turns: three "
        "successes end the spell, three failures make it Petrified. Constructs succeed.",
    },
    "Forbiddance": {
        "automation": "manual",
        "damage": "",
        "damage_type": "",
        "by_hand": "Creatures of the chosen types take 5d10 Radiant or Necrotic damage when they "
        "enter the area for the first time on a turn or end their turn there. No teleporting "
        "or planar travel into it.",
    },
    "Freezing Sphere": {
        "automation": "partial",
        "by_hand": "On water it freezes a 30-foot square (swimmers Restrained). The globe can "
        "be kept and thrown later instead.",
    },
    "Globe of Invulnerability": {
        "automation": "manual",
        "by_hand": "Spells of level 5 or lower (one level higher per slot level above 6) cast "
        "from outside the 10-foot Emanation have no effect on anything inside it.",
    },
    "Guards and Wards": NARRATIVE,
    "Harm": {
        "automation": "full",
        "lowers_max": True,
        "by_hand": "",
    },
    "Heal": {
        "automation": "full",
        "heal": "healing",
        "damage": "70",
        "upcast": "10",
        "cures": ["blinded", "deafened", "poisoned"],
    },
    "Heroes' Feast": {
        "automation": "partial",
        "damage": "",
        "damage_type": "",
        "area": None,
        "targets": 12,
        "effects": effect("Heroes' Feast", duration="24 hours", rounds=None, hp_max="2d10",
                          modifiers=[
            {"kind": "resist", "types": ["poison"]},
            {"kind": "condition_immunity", "types": ["frightened", "poisoned"]},
        ]),  # fmt: skip
        "by_hand": "The benefits start after the hour-long feast.",
    },
    "Instant Summons": NARRATIVE,
    "Irresistible Dance": {
        "automation": "partial",
        "attack": False,
        "effects": effect("Irresistible Dance", **MINUTE_CONC, modifiers=[
            *gives("charmed"),
            {"kind": "disadvantage", "filter": {"rolls": ["save"], "abilities": ["dex"]}},
            {"kind": "disadvantage", "filter": {"rolls": ["attack"]}},
            {"kind": "advantage", "against": True, "filter": {"rolls": ["attack"]}},
            {"kind": "speed_set", "value": 0},
        ]),
        "by_hand": "On each of its turns the target can take an action to repeat the save. On a "
        "successful first save it still dances in place until the end of its next turn.",
    },
    "Magic Jar": {
        "automation": "manual",
        "save": None,
        "by_hand": "Your body is catatonic. From the container you try to possess a Humanoid "
        "within 100 feet (Charisma save): use its Hit Points, Strength, Dexterity, "
        "Constitution and Speed, and keep your other statistics.",
    },
    "Mass Suggestion": {
        "automation": "partial",
        "targets": 12,
        "effects": effect("Mass Suggestion", duration="24 hours", rounds=None,
                          modifiers=gives("charmed"), broken_by=["harmed"]),
        "by_hand": "Each Charmed target pursues the suggestion. A higher slot lasts longer (10, "
        "30 or 366 days).",
    },
    "Move Earth": NARRATIVE,
    "Planar Ally": NARRATIVE,
    "Programmed Illusion": NARRATIVE,
    "Sunbeam": {
        "automation": "partial",
        "range_ft": 0,
        "effects": effect("Sunbeam", **UNTIL_CASTER_START, modifiers=gives("blinded")),
        "by_hand": "A Magic action on later turns creates a new Line: cast again and give the "
        "slot back. The mote above you sheds sunlight.",
    },
    "Transport via Plants": NARRATIVE,
    "True Seeing": {
        "automation": "manual",
        "targets": 1,
        "by_hand": "The target has Truesight 120 feet: Invisibility and illusions give no "
        "benefit against it.",
    },
    "Wall of Ice": {
        "automation": "partial",
        "damage_type": "cold",
        "upcast": "2d6",
        "area": {"shape": "line", "size_ft": 100, "width_ft": 5},
        "by_hand": "The wall (AC 12, 30 Hit Points per 10-foot section, vulnerable to Fire) "
        "pushes creatures to one side. A broken section leaves frigid air: 5d6 Cold "
        "(Constitution save, half) to pass through, 1d6 more per slot level above 6.",
    },
    "Wall of Thorns": {
        "automation": "partial",
        "area": {"shape": "line", "size_ft": 60, "width_ft": 5},
        "zone": {"when": ["cast", "enter", "turn_end"], "affects": "all"},
        "by_hand": "The damage when the wall appears is Piercing. Moving through it costs 4 "
        "feet per foot; it blocks line of sight.",
    },
    "Wind Walk": {
        "automation": "partial",
        "damage_type": "",
        "targets": 11,
        "effects": effect("Wind Walk", duration="8 hours", rounds=None, modifiers=[
            {"kind": "resist", "types": ["bludgeoning", "piercing", "slashing"]},
            {"kind": "condition_immunity", "types": ["prone"]},
        ]),
        "by_hand": "Fly Speed 300 feet; the only actions are Dash or a Magic action to revert "
        "(Stunned for the 1 minute it takes).",
    },
    "Word of Recall": NARRATIVE,
    # --- Level 7 -----------------------------------------------------------------------
    "Arcane Sword": {
        "automation": "partial",
        "targets": 1,
        "by_hand": "On later turns a Bonus Action moves the sword up to 30 feet and attacks "
        "again: cast again and give the slot back.",
    },
    "Conjure Celestial": {
        "automation": "partial",
        "save": "dex",
        "half_on_save": False,
        "damage": "6d12",
        "damage_type": "radiant",
        "upcast": "1d12",
        "targets": 0,
        "area": {"shape": "cylinder", "size_ft": 10},
        "zone": {"when": ["cast", "enter", "turn_end"], "affects": "enemies", "move_ft": 30,
                 "move_cost": "free"},
        "by_hand": "You choose the light for each creature: Searing Light here hits your "
        "enemies; Healing Light instead restores 4d12 + your spellcasting modifier (1d12 more "
        "per slot level above 7).",
    },
    "Delayed Blast Fireball": {
        "automation": "partial",
        "by_hand": "Cast it here when the bead explodes (the spell ends); add 1d6 for each of "
        "your turns that ended before (＋Damage).",
    },
    "Divine Word": {
        "automation": "partial",
        "targets": 0,
        "by_hp": [
            {"hp": 20, "kill": True},
            {"hp": 30, "effects": effect("Divine Word", duration="1 hour", rounds=600,
                                         modifiers=gives("blinded", "deafened", "stunned"))},
            {"hp": 40, "effects": effect("Divine Word", duration="10 minutes", rounds=100,
                                         modifiers=gives("blinded", "deafened"))},
            {"hp": 50, "effects": effect("Divine Word", duration="1 minute", rounds=10,
                                         modifiers=gives("deafened"))},
        ],
        "by_hand": "A Celestial, Elemental, Fey or Fiend that fails is sent back to its plane "
        "and can't return for 24 hours.",
    },
    "Etherealness": {
        "automation": "manual",
        "damage_type": "",
        "by_hand": "You are on the Border Ethereal: hide your token. Only creatures and effects "
        "there can affect you, and you them.",
    },
    "Finger of Death": {
        "automation": "partial",
        "by_hand": "A Humanoid killed by it rises at the start of your next turn as a Zombie "
        "that obeys you.",
    },
    "Fire Storm": {
        "automation": "partial",
        "by_hand": "The storm is up to ten contiguous 10-foot Cubes: here one; the creatures in "
        "the others save by hand (each only once).",
    },
    "Forcecage": {
        "automation": "manual",
        "save": None,
        "by_hand": "Draw the cage (20-foot bars) or box (10 feet, blocks spells): creatures "
        "inside can't leave by nonmagical means; teleporting out needs a Charisma save.",
    },
    "Magnificent Mansion": {**NARRATIVE, "area": None},
    "Mirage Arcane": NARRATIVE,
    "Plane Shift": NARRATIVE,
    "Prismatic Spray": {
        "automation": "manual",
        "save": None,
        "damage": "",
        "damage_type": "",
        "by_hand": "Each creature in the Cone makes a Dexterity save; roll 1d8 for its ray: 1–5 "
        "12d6 Fire, Acid, Lightning, Poison or Cold (half on a success); 6 Restrained, "
        "Petrified after three failed saves; 7 Blinded, then another plane; 8 two rays.",
    },
    "Project Image": NARRATIVE,
    "Regenerate": {
        "automation": "full",
        "targets": 1,
        "effects": effect("Regenerate", **HOUR,
                          triggers=[{"on": "turn_start", "heal": "1"}]),
    },
    "Resurrection": {
        "automation": "partial",
        "heal": "revive",
        "heal_full": True,
        "targets": 1,
        "effects": effect("Resurrection", duration="until 4 Long Rests", rounds=None,
                          wanes=True,
                          modifiers=[{"kind": "roll_bonus", "value": -4,
                                      "filter": {"rolls": ["attack", "check", "save"]}}]),
        "by_hand": "Not a creature that died of old age or was Undead; it needs a 1,000 GP "
        "diamond. Reviving one dead for a year or more: until a Long Rest you can't cast "
        "spells and have Disadvantage on D20 Tests.",
    },
    "Reverse Gravity": {
        "automation": "manual",
        "save": None,
        "by_hand": "Creatures in the Cylinder fall upward unless a Dexterity save lets them "
        "grab something fixed; they hover at the top and fall when the spell ends.",
    },
    "Sequester": NARRATIVE,
    "Simulacrum": {
        "automation": "manual",
        "by_hand": "Copy the creature as a new token with half its Hit Point maximum, a "
        "Construct obeying you; it acts on your turn.",
    },
    "Symbol": {
        "automation": "manual",
        "by_hand": "When the glyph triggers, everyone in the 60-foot Sphere (and later those "
        "entering it or ending a turn there) saves against its effect: Death 10d10 Necrotic, "
        "Discord, Fear, Pain, Sleep or Stunning.",
    },
    "Teleport": {**NARRATIVE, "damage": ""},
    # --- Level 8 -----------------------------------------------------------------------
    "Animal Shapes": {
        "automation": "manual",
        "heal": "",
        "by_hand": "Each target becomes a Beast of Challenge Rating 4 or lower: give it the "
        "Beast's statistics and Temporary Hit Points equal to the Beast's Hit Points.",
    },
    "Antimagic Field": {
        "automation": "manual",
        "by_hand": "In the 10-foot Emanation no spells, Magic actions or magic items work, and "
        "magical effects there are suppressed.",
    },
    "Antipathy/Sympathy": {
        "automation": "manual",
        "save": None,
        "by_hand": "A creature of the chosen kind coming within 120 feet of the target makes a "
        "Wisdom save or is Frightened (antipathy) or Charmed (sympathy) by it.",
    },
    "Befuddlement": {
        "automation": "partial",
        "effects": effect("Befuddlement", duration="30 days", rounds=None,
                          modifiers=[{"kind": "cant", "types": ["cast"]}]),
        "by_hand": "The target can't take the Magic action either. It repeats the save every 30 "
        "days; Greater Restoration, Heal or Wish end it.",
    },
    "Clone": NARRATIVE,
    "Control Weather": {**NARRATIVE, "damage": ""},
    "Demiplane": NARRATIVE,
    "Dominate Monster": {
        "automation": "partial",
        "effects": effect("Dominate Monster", **HOUR_CONC, modifiers=gives("charmed"),
                          triggers=[{"on": "hurt", "save": {"ability": "wis"},
                                     "end_on_save": True}]),
        "by_hand": "The target saves with Advantage if you or your allies are fighting it. You "
        "command it telepathically; a level 9 slot lasts up to 8 hours.",
    },
    "Earthquake": {
        "automation": "partial",
        "damage": "",
        "damage_type": "",
        "half_on_save": False,
        "zone": {"when": ["cast", "source_turn_end"], "affects": "all"},
        "effects": effect("Earthquake", rounds=None, statuses=["prone"],
                          drops_concentration=True),
        "by_hand": "Only creatures on the ground. The area is Difficult Terrain; fissures and "
        "collapsing structures (12d6 Bludgeoning, Dexterity save) by hand.",
    },
    "Glibness": {
        "automation": "manual",
        "by_hand": "A Charisma check can use 15 instead of the number rolled.",
    },
    "Holy Aura": {
        "automation": "partial",
        "attack": False,
        "area": None,
        "range_ft": 0,
        "effects": [{"to": "self", "effect": {"name": "Holy Aura", **MINUTE_CONC,
                                              "aura": {"radius_ft": 30}, "modifiers": [
            {"kind": "advantage", "filter": {"rolls": ["save"]}},
            {"kind": "disadvantage", "against": True, "filter": {"rolls": ["attack"]}},
        ]}}],
        "by_hand": "Only creatures of your choice. A Fiend or Undead that hits one with a melee "
        "attack makes a Constitution save or is Blinded until the end of its next turn.",
    },
    "Incendiary Cloud": {
        "automation": "partial",
        "by_hand": "The cloud is Heavily Obscured; a strong wind disperses it.",
    },
    "Maze": {
        "automation": "manual",
        "by_hand": "Hide the target's token: it is in a demiplane until it escapes with a DC 20 "
        "Intelligence (Investigation) check (a Study action) or the spell ends.",
    },
    "Mind Blank": {
        "automation": "full",
        "damage_type": "",
        "effects": effect("Mind Blank", duration="24 hours", rounds=None, modifiers=[
            {"kind": "immune", "types": ["psychic"]},
            {"kind": "condition_immunity", "types": ["charmed"]},
        ]),
    },
    "Power Word Stun": {
        "automation": "full",
        "save": None,
        "by_hp": [
            {"hp": 150, "effects": effect("Power Word Stun", duration="until it saves",
                                          rounds=None, modifiers=gives("stunned"),
                                          triggers=repeat_save("con"))},
        ],
        "effects": effect("Power Word Stun (slowed)", **UNTIL_CASTER_START,
                          modifiers=[{"kind": "speed_set", "value": 0}]),
    },
    "Sunburst": {
        "automation": "full",
        "effects": effect("Sunburst", duration="1 minute", rounds=10, modifiers=gives("blinded"),
                          triggers=repeat_save("con")),
    },
    "Tsunami": {
        "automation": "manual",
        "save": None,
        "damage": "",
        "damage_type": "",
        "by_hand": "Creatures in the wall make a Strength save (6d10 Bludgeoning, half on a "
        "success); it moves 50 feet away at the start of your turns (5d10, 1d10 less each "
        "round) until it is 0 feet high.",
    },
    # --- Level 9 -----------------------------------------------------------------------
    "Astral Projection": NARRATIVE,
    "Foresight": {
        "automation": "full",
        "attack": False,
        "effects": effect("Foresight", duration="8 hours", rounds=None, modifiers=[
            {"kind": "advantage", "filter": {"rolls": ["attack", "check", "save"]}},
            {"kind": "disadvantage", "against": True, "filter": {"rolls": ["attack"]}},
        ]),
    },
    "Gate": NARRATIVE,
    "Imprisonment": {
        "automation": "manual",
        "save": None,
        "by_hand": "On a failed Wisdom save the target is imprisoned (Burial, Chaining: "
        "Restrained, Hedged Prison, Minimus Containment or Slumber: Unconscious) until the "
        "trigger you set; on a success it is immune for 24 hours.",
    },
    "Mass Heal": {
        "automation": "partial",
        "cures": ["blinded", "deafened", "poisoned"],
        "by_hand": "Restore up to 700 Hit Points divided as you choose among the targets (heal "
        "each by hand).",
    },
    "Meteor Swarm": {
        "automation": "partial",
        "extra_damage": [{"formula": "20d6", "type": "bludgeoning"}],
        "by_hand": "Four 40-foot Spheres: here one; the creatures in the others save by hand "
        "(each only once).",
    },
    "Power Word Heal": {
        "automation": "full",
        "heal": "healing",
        "heal_full": True,
        "cures": ["charmed", "frightened", "paralyzed", "poisoned", "stunned"],
    },
    "Power Word Kill": {"automation": "full", "by_hp": [{"hp": 100, "kill": True}]},
    "Prismatic Wall": {
        "automation": "manual",
        "save": None,
        "damage": "",
        "damage_type": "",
        "by_hand": "Draw the wall or globe. A creature within 20 feet makes a Constitution save "
        "or is Blinded for 1 minute; passing through, a Dexterity save per layer (as Prismatic "
        "Spray's rays, in order).",
    },
    "Shapechange": {
        "automation": "manual",
        "heal": "",
        "by_hand": "Take the chosen form's statistics (keeping your Hit Points, mental scores "
        "and Spellcasting) and Temporary Hit Points equal to its Hit Points.",
    },
    "Storm of Vengeance": {
        "automation": "partial",
        "half_on_save": False,
        "area": {"shape": "sphere", "size_ft": 300},
        "effects": effect("Storm of Vengeance", **MINUTE_CONC, modifiers=gives("deafened")),
        "by_hand": "Your later turns: 2 acid 4d6; 3 six bolts of 10d6 Lightning (Dexterity "
        "save, half); 4 hail 2d6 Bludgeoning; 5–10 1d6 Cold, Difficult Terrain, Heavily "
        "Obscured, no ranged weapon attacks.",
    },
    "Time Stop": {
        "automation": "manual",
        "damage": "",
        "by_hand": "You take 1d4 + 1 turns in a row; it ends if you affect another creature or "
        "move more than 1,000 feet away.",
    },
    "True Polymorph": {
        "automation": "partial",
        "heal": "",
        "effects": effect("True Polymorph", **HOUR_CONC,
                          modifiers=[{"kind": "cant", "types": ["cast"]}]),
        "by_hand": "Give the target the new form's statistics and Temporary Hit Points equal to "
        "its Hit Points (objects by hand). Kept for the full hour, it lasts until dispelled.",
    },
    "True Resurrection": {
        "automation": "partial",
        "heal": "revive",
        "heal_full": True,
        "by_hand": "Dead up to 200 years, not of old age. It can give a new body or restore an "
        "Undead to its living form; it needs a 25,000 GP diamond.",
    },
    "Weird": {
        "automation": "full",
        "effects": effect("Weird", **MINUTE_CONC, modifiers=gives("frightened"),
                          triggers=[{"on": "turn_end", "save": {"ability": "wis"},
                                     "damage": "5d10", "damage_type": "psychic",
                                     "end_on_save": True}]),
    },
    "Wish": {
        "automation": "manual",
        "damage": "",
        "damage_type": "",
        "by_hand": "Duplicate a spell of level 8 or lower (cast it without a slot) or choose "
        "another effect; any other use costs 1d10 Necrotic per spell level on each cast until "
        "a Long Rest.",
    },
}  # fmt: skip
