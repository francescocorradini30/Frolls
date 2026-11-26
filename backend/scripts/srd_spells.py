"""Spell audit (rules depth stage 10): how much of each SRD 5.2 spell Frolls resolves, and
the data that makes it so, merged by import_srd.py over what it reads from Open5e (and over
`SPELL_FIXES`).

Each entry sets `automation` ("full", "partial", "manual", "narrative": see
`SpellDef.automation`), `by_hand` (what the GM resolves, shown on the card) and any field of
`SpellDef` the source data gets wrong or lacks. Every spell of an audited level is listed;
tests/test_spell_audit.py checks it and casts each automated spell.
"""

# Levels whose spells are all classified here (the audit goes level by level).
AUDITED_LEVELS = {0, 1, 2}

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
        "automation": "manual",
        "by_hand": "Raise each target's Hit Point maximum and current Hit Points by 5 (+5 per "
        "slot level above 2) on its sheet or token for 8 hours.",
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
}  # fmt: skip
