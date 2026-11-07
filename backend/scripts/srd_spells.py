"""Spell audit (rules depth stage 10): how much of each SRD 5.2 spell Frolls resolves, and
the data that makes it so, merged by import_srd.py over what it reads from Open5e (and over
`SPELL_FIXES`).

Each entry sets `automation` ("full", "partial", "manual", "narrative": see
`SpellDef.automation`), `by_hand` (what the GM resolves, shown on the card) and any field of
`SpellDef` the source data gets wrong or lacks. Every spell of an audited level is listed;
tests/test_spell_audit.py checks it and casts each automated spell.
"""

# Levels whose spells are all classified here (the audit goes level by level).
AUDITED_LEVELS = {0}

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
RESISTANCE_TYPES = [
    "acid", "bludgeoning", "cold", "fire", "lightning", "necrotic", "piercing", "poison",
    "radiant", "slashing", "thunder",
]  # fmt: skip


def effect(name: str, **fields: object) -> list[dict]:
    """One effect on the targets (those hit, or who fail the save)."""
    return [{"to": "targets", "effect": {"name": name, **fields}}]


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
    "Eldritch Blast": {"automation": "full"},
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
}  # fmt: skip
