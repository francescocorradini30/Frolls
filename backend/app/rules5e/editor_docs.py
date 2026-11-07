# ruff: noqa: E501 - one text per line reads better than wrapped strings
"""Labels and help texts of the rules editor's fields, and labels of their values.

The editor's form is drawn from the JSON schemas of the rules models; `annotate` writes into
a schema, in the reader's language, a `title` (the label) and a `description` (the help) for
each field and an `x-labels` list for each list of allowed values. English is the key, as for
every server text (`app/i18n`); the Italian is in `i18n/it_editor.py`.
"""

from __future__ import annotations

from typing import Any

from app.i18n import tr

# Field name -> label, where the name alone doesn't read well.
LABELS: dict[str, str] = {
    "abilities": "Abilities",
    "ability": "Ability",
    "actions": "Standard actions",
    "add_modifier": "Add the spellcasting modifier",
    "against": "Against the bearer",
    "amount": "Uses spent",
    "any_attacks": "Attacks with any of",
    "attacks": "Attacks with all of",
    "attuned": "Attuned",
    "base": "Base AC",
    "bonus_ac": "AC bonus",
    "bonus_dmg": "Damage bonus",
    "bonus_hit": "Attack bonus",
    "bonus_save": "Save bonus",
    "cant": "Can't",
    "cast_as": "Cast as",
    "concentration_advantage": "Advantage to keep concentrating",
    "consume": "Consume",
    "costs": "Costs by slot level",
    "creature_types": "Creature types",
    "damage_type": "Damage type",
    "damage_types": "Damage types",
    "dc": "DC",
    "dc_ability": "DC ability",
    "dex_cap": "Dexterity cap",
    "dice": "Dice",
    "duration_mult": "Duration ×",
    "end": "Ends after firing",
    "end_on_save": "A success ends it",
    "ends_if": "Ends if the bearer is",
    "ends_on": "Counts the turns of",
    "statuses": "Leaves the conditions",
    "drops_concentration": "Breaks concentration",
    "spared": "Spared creatures",
    "extra_damage": "Extra damage",
    "extras": "Extra uses",
    "implies": "Includes",
    "uses": "Own uses",
    "uses_reset": "Own uses come back",
    "filter": "Which rolls",
    "fly_at": "Fly Speed from level",
    "form": "Shape (Wild Shape)",
    "gate": "Only from levels",
    "half": "Half on a success",
    "half_on_save": "Half damage on a success",
    "if_empty": "Only when empty",
    "into": "Into",
    "level_bonus": "Levels higher for targets",
    "limit": "Once per rest (resource)",
    "max_cr": "Highest CR by level",
    "max_level": "Highest slot level",
    "min": "At least",
    "needs": "Needs one of",
    "of": "Of",
    "on": "When",
    "on_attack": "After a hit with",
    "once": "Once per",
    "once_per_turn": "Once per turn",
    "leave_ends": "Ends on leaving",
    "every_ft": "Damage every (ft)",
    "inside": "While inside",
    "move_ft": "Can be moved (ft)",
    "move_cost": "Moving it costs",
    "rams": "Stops on a creature",
    "drift_ft": "Drifts away (ft)",
    "follows": "Follows the caster",
    "affects": "Affects",
    "zone": "Stays on the map (zone)",
    "other": "Other creature",
    "passive": "Always on",
    "per_level": "Per level",
    "per_slot": "Per slot level",
    "pool": "The user picks the amount",
    "preset": "Made from",
    "proficient": "Proficient",
    "protect": "Protects allies",
    "qty": "Quantity",
    "radius_ft": "Radius (ft)",
    "range": "Distance",
    "range_ft": "Range (ft)",
    "range_long": "Long range (ft)",
    "range_mult": "Range ×",
    "range_normal": "Normal range (ft)",
    "regain": "Regain resource",
    "requires_attunement": "Requires attunement",
    "reroll_damage": "Reroll damage dice",
    "resource": "Resource",
    "retype": "Can change damage among",
    "rolls": "Rolls",
    "rounds": "Rounds",
    "save": "Saving throw",
    "save_disadvantage": "Disadvantage on the save",
    "scale": "Value from variable",
    "size_ft": "Size (ft)",
    "slots": "Slots",
    "spell_levels": "Spell levels",
    "split": "Shared among targets",
    "stealth_dis": "Stealth Disadvantage",
    "str_req": "Strength needed",
    "temp": "Temporary HP",
    "to": "On",
    "types": "Types",
    "unless": "Does nothing while",
    "unless_did": "Unless the bearer did",
    "up_to": "Up to uses left",
    "up_to_half": "None above half their HP",
    "upcast": "Upcast dice",
    "upcast_targets": "Targets per slot level",
    "use": "Use",
    "vars": "Variables",
    "vs": "Only against",
    "weight": "Weight (lb)",
    "when": "Ends at the",
    "width_ft": "Width (ft)",
    "with_tag": "With the attack tagged",
}

# "Model.field" (or a bare field name) -> help text.
HELP: dict[str, str] = {
    # Modifiers and filters
    "Modifier.kind": "What the modifier changes: rolls, AC, damage taken or dealt, conditions, speed, healing.",
    "Modifier.value": "The number it adds (bonus, AC, damage, feet of speed, critical range, DC).",
    "Modifier.dice": "Dice it adds, such as 1d4 or -1d4; {name} takes a variable of the definition.",
    "Modifier.types": "Damage types (resistance, immunity, extra damage) or conditions, depending on the kind.",
    "Modifier.against": "The modifier works on rolls made against the bearer, not by it (attacks against it have Advantage).",
    "Modifier.scale": "Name of a variable of the definition: the value comes from it, by level. For a modifier without a value, 0 switches it off.",
    "Modifier.once": "Extra damage only once per turn (Sneak Attack).",
    "Modifier.per_slot": "Healing: this much more per level of the spell slot.",
    "Modifier.chosen": "The creator's choice (see Choose) fills its abilities or damage types.",
    "Modifier.filter": "Which rolls it touches; empty lists mean any.",
    "Filter.rolls": "Kinds of roll; empty = all. Initiative counts as a check.",
    "Filter.abilities": "Only rolls with these abilities.",
    "Filter.skills": "Only checks of these skills (for example Perception).",
    "Filter.attacks": "Only attacks that have all of these tags (melee + weapon = melee weapon attacks).",
    "Filter.any_attacks": "Only attacks that have at least one of these tags.",
    "Filter.needs": "At least one must hold once the d20 is rolled (Sneak Attack).",
    "Filter.range": "The other creature of the roll is within 5 feet, or farther.",
    "Filter.other": "The other creature is, or isn't, whoever gave the bearer this modifier (the grappler, the charmer).",
    "Filter.spells": "Only rolls of these spells (compendium keys).",
    "Filter.spell_levels": "Only spells of these levels; 0 = cantrips.",
    "Filter.schools": "Only spells of these schools.",
    "Filter.concentration": "Only Constitution saves to keep concentrating.",
    "Filter.damage_types": "Only spells or attacks that deal one of these damage types.",
    # Triggers
    "Trigger.on": "When it fires: at the start or end of the bearer's turn, when it drops an enemy to 0 HP, when it rolls Initiative.",
    "Trigger.save": "A saving throw first; without a DC it takes the creator's.",
    "Trigger.damage": "Damage dealt on a failed save, or every time without a save.",
    "Trigger.heal": "Hit points the bearer regains.",
    "Trigger.temp": "Temporary hit points for the bearer.",
    "Trigger.unless_did": "Fires only if the bearer did none of these since its last turn (Rage ends unless you attacked).",
    "Trigger.regain": "Resource (class rules key, for example bardic_inspiration) given back.",
    "Trigger.up_to": "Gives the resource back only up to this many uses left.",
    # Effects
    "EffectDef.name": "Name shown on the token and in the chat; {name} takes a variable.",
    "EffectDef.duration": "Text shown to the players (1 minute, until the end of your next turn).",
    "EffectDef.rounds": "Turns of the creator before it ends (1 minute = 10). Empty = until removed.",
    "EffectDef.when": "It ends at the start or at the end of the creator's turn.",
    "EffectDef.concentration": "Ends with the creator's concentration.",
    "EffectDef.vars": "Numbers by level, usable as {name} in texts and dice and as a modifier's value.",
    "EffectDef.unless": "Conditions that switch it off while the bearer has them (Danger Sense: incapacitated).",
    "EffectDef.ends_if": "Conditions that end it (Rage: incapacitated).",
    "EffectDef.aura": "It also works on the bearer's allies within the radius.",
    "EffectDef.choose": "Something the creator picks when making it (Hex: an ability).",
    "EffectDef.form": "The bearer's shape: when it ends, the bearer is back in its own form.",
    "EffectDef.ends_on": "Whose turns count its rounds: the creator's, or the bearer's (Stinking Cloud: until the end of the bearer's current turn, which counts).",
    "EffectDef.statuses": "Conditions it gives as statuses on the token, which stay after it (Grease: Prone until the creature stands up). With nothing else, the effect itself doesn't stay.",
    "EffectDef.drops_concentration": "The bearer loses its concentration when it gets the effect (Sleet Storm).",
    "EffectDef.preset": "Preset it was made from; only a label.",
    "LevelTable.of": "A class key (barbarian), level (the character's), slot (the spell's) or an ability (cha).",
    "LevelTable.steps": "Level -> value; below the first level the value is 0. Empty = the level itself.",
    "LevelTable.min": "The value is never lower than this.",
    "LevelTable.gate": "0 until every one of these levels is reached (class key -> level).",
    "Aura.scale": "Variable that gives the radius.",
    "Choose.options": "What can be picked; empty = all abilities or all damage types.",
    # Spells
    "SpellDef.attack": "The spell makes a spell attack roll.",
    "SpellDef.save": "The targets make this saving throw.",
    "SpellDef.damage": "Damage dice, such as 8d6.",
    "SpellDef.upcast": "Dice added per slot level above the spell's level.",
    "SpellDef.effects": "Effects on the targets (on a hit or a failed save) or on the caster.",
    "SpellDef.targets": "How many creatures it targets; 0 = any number, or an area.",
    "SpellDef.upcast_targets": "Creatures more per slot level above the spell's.",
    "SpellDef.cantrip_scaling": "How a cantrip grows at levels 5, 11 and 17: more dice or one more target.",
    "SpellDef.heal": "The dice heal or give temporary hit points instead of dealing damage.",
    "SpellDef.add_modifier": "Add the spellcasting ability modifier to the dice.",
    "SpellDef.range_ft": "Feet; 0 = self, 5 = touch.",
    "SpellDef.on": "Hit: cast right after hitting with an attack (smites). The others are "
    "reactions offered on combat cards: hit by (an attack hits the caster), damaged (a "
    "creature within range damages the caster), cast near (a creature within range casts a "
    "spell: it makes this spell's save, and on a failure its spell is undone).",
    "SpellDef.on_attack": "Which attacks it can follow.",
    "SpellDef.zone": "The spell stays on the map in its area, as long as it lasts: creatures there are affected again (its save, damage and effects).",
    "ZoneDef.when": "When a creature is affected: those in the area when it appears, one that enters it (or that the area reaches), one that starts or ends its turn there, one that moves into or within it (for every few feet).",
    "ZoneDef.follows": "The area moves with the caster (emanations).",
    "ZoneDef.affects": "Everyone in the area, everyone but the caster, only the caster's enemies, or everyone but the creatures the caster designates (at first the caster and its allies; changed from the zone).",
    "ZoneDef.once_per_turn": "A creature is affected at most once per turn.",
    "ZoneDef.leave_ends": "The effects it gives end when the creature leaves the area (Web).",
    "ZoneDef.every_ft": "With \"moves in it\": the damage is dealt for every this many feet travelled in the area (Spike Growth: 5).",
    "ZoneDef.inside": "What the creatures it affects have while they are in the area (Spirit Guardians: Speed halved; Silence: Deafened).",
    "ZoneDef.move_ft": "On the caster's turns the area can be moved this far (Moonbeam: 60). 0 = it stays where it is.",
    "ZoneDef.move_cost": "What moving the area costs the caster.",
    "ZoneDef.rams": "Moved into a creature, it stops there and affects it (Flaming Sphere).",
    "ZoneDef.drift_ft": "At the start of each of the caster's turns the area moves this far away from the caster (Cloudkill: 10).",
    "Area.size_ft": "Radius (sphere, cylinder, emanation), side (cube) or length (cone, line).",
    "Area.width_ft": "Lines only; empty = 5 feet.",
    "Apply.to": "Who gets the effect: the targets (those hit or who fail the save), those who succeed, or the user.",
    "DamagePart.vs": "Only against creatures of these types (Divine Smite: fiend, undead).",
    # Uses
    "Use.kind": "What using it does.",
    "Use.formula": "Dice or number: healing, damage, attacks, points recovered…; {name} takes a variable.",
    "Use.vars": "Numbers by level for {name} in the formula.",
    "Use.dc": "Fixed DC; empty = 8 + proficiency + the DC ability's modifier.",
    "Use.dc_ability": "The ability that sets the DC when there is no fixed DC.",
    "Use.effects": "Effects on the targets (those who fail the save) or on the user.",
    "Use.cost": "What it takes to use it.",
    "Use.target": "Who it affects.",
    "Use.consume": "Item: one less. Feature: its resource minus the uses spent.",
    "Use.on": "Offered on a combat card instead of the action bar: after a failed save, a miss, a hit…",
    "Use.range_ft": "For an enemy's hit: how close it must be.",
    "Use.grants": "More actions this turn (Action Surge).",
    "Use.with_tag": "Attacks are made with the user's attack that has this tag (Flurry of Blows: unarmed).",
    "Use.actions": "Standard actions taken at once (Patient Defense).",
    "Use.types": "On a hit: only damage of these types; cure: the conditions it ends.",
    "Use.attack": "On a hit: only attacks that match.",
    "Use.once": "Only once per turn.",
    "Use.spell": "Spell (compendium key) cast without a slot.",
    "Use.pool": "The user chooses how much of the resource to spend, and that is the formula (Lay on Hands).",
    "Use.slots": "Recover: Pact Magic slots or spell slots.",
    "Use.max_level": "Recover: highest slot level.",
    "Use.creature_types": "Only creatures of these types are affected (Turn Undead).",
    "Use.split": "Healing shared among the targets (Preserve Life).",
    "Use.up_to_half": "No target healed above half its hit point maximum.",
    "Use.into": "Convert: a spell slot into uses of the resource, or uses into a spell slot.",
    "Use.resource": "Resource key (class rules: sorcery_points) for convert and recover.",
    "Use.costs": "Convert into a slot: uses it costs by slot level.",
    "Use.forms": "Which creatures it turns into.",
    "Use.limit": "One use of this resource is spent too: a limit of once per rest.",
    "Use.if_empty": "Only when the resource it fills has no uses left.",
    "Metamagic.needs": "What the spell must have to take this option.",
    "Metamagic.combines": "Can join another option on the same spell.",
    "Metamagic.retype": "Damage of one of these types can become another of them.",
    "FormRule.of": "Class whose level sets the highest CR.",
    "FormRule.types": "Creature types it can turn into.",
    # Features
    "FeatureDef.name": "Empty = the SRD name.",
    "FeatureDef.text": "Empty = the SRD text.",
    "FeatureDef.use": "What clicking it does; empty = nothing to click.",
    "FeatureDef.resource": "Resource (class rules key: rage, focus_points) one use spends.",
    "FeatureDef.passive": "An effect always on while the feature is on the sheet.",
    "FeatureDef.extras": "More uses shown as features of their own (Monk's Focus: Flurry of Blows).",
    "FeatureDef.uses": "Uses of its own, without a class resource: how many (0 = no limit).",
    "FeatureDef.uses_reset": "When its own uses come back.",
    "ConditionDef.implies": "Conditions it includes (Unconscious includes Incapacitated and Prone).",
    "ConditionDef.modifiers": "What the condition does: the same blocks effects are made of.",
    "ConditionDef.per_level": "Blocks multiplied by the level (Exhaustion: -2 to d20 tests per level).",
    # Items
    "Item.proficient": "Empty = from the class training.",
    "Item.use": "What using it does (a potion).",
    "ArmorData.base": "Shields: 2.",
    "ArmorData.dex_cap": "Empty = no cap, 0 = no Dexterity.",
    "Charges.reset": "Dawn = back on a long rest, rolling the regain dice.",
    "Charges.regain": "Dice of charges back at dawn; empty = all.",
    "WeaponData.versatile": "Damage with two hands.",
}

# Allowed value -> label; "field:value" when a value means something else in that field.
VALUES: dict[str, str] = {
    "": "—",
    "str": "Strength",
    "dex": "Dexterity",
    "con": "Constitution",
    "int": "Intelligence",
    "wis": "Wisdom",
    "cha": "Charisma",
    # Rolls
    "rolls:attack": "Attack rolls",
    "rolls:check": "Ability checks",
    "rolls:save": "Saving throws",
    "rolls:initiative": "Initiative",
    "rolls:damage": "Spell damage",
    "rolls:heal": "Healing",
    # Modifier kinds
    "roll_bonus": "Bonus to rolls",
    "roll_dice": "Dice to rolls",
    "advantage": "Advantage",
    "disadvantage": "Disadvantage",
    "auto_fail": "Automatic failure",
    "ac_bonus": "AC bonus",
    "ac_min": "Minimum AC",
    "resist": "Resistance",
    "immune": "Immunity",
    "vulnerable": "Vulnerability",
    "condition": "Condition",
    "condition_immunity": "Condition immunity",
    "damage_bonus": "Extra damage",
    "damage_dice": "Extra damage dice",
    "crit_range": "Critical range",
    "auto_crit": "Hits are critical",
    "speed_set": "Speed becomes",
    "speed_bonus": "Speed bonus",
    "speed_mult": "Speed × %",
    "cant": "Can't",
    "evasion": "Evasion",
    "heal_bonus": "Healing bonus",
    "heal_max": "Maximum healing",
    "heal_self": "Healer regains",
    "potent": "Potent cantrip",
    "dc_bonus": "Spell save DC bonus",
    "boost": "Die on a failed roll",
    "ward": "No damage from",
    # Attack tags
    "melee": "Melee",
    "ranged": "Ranged",
    "weapon": "Weapon",
    "spell": "Spell",
    "finesse": "Finesse",
    "light": "Light",
    "thrown": "Thrown",
    "unarmed": "Unarmed",
    "monk": "Monk",
    # Filter values
    "needs:advantage": "Advantage",
    "ally_near_target": "Ally within 5 ft of the target",
    "near": "Within 5 ft",
    "far": "Beyond 5 ft",
    "source": "Whoever gave it",
    "not_source": "Anyone else",
    "turn": "Turn",
    # Triggers
    "turn_start": "Start of the bearer's turn",
    "turn_end": "End of the bearer's turn",
    "when:cast": "When it appears",
    "when:enter": "A creature enters it",
    "when:turn_start": "A creature starts its turn in it",
    "when:turn_end": "A creature ends its turn in it",
    "when:move": "A creature moves in it",
    "move_cost:free": "Nothing",
    "affects:all": "Everyone",
    "affects:others": "Everyone but the caster",
    "affects:enemies": "The caster's enemies",
    "affects:chosen": "All but those the caster designates",
    "ends_on:creator": "The creator",
    "ends_on:bearer": "The bearer",
    "kill": "Drops an enemy to 0 HP",
    "on:initiative": "Rolls Initiative",
    "unless_did:attack": "Attacked",
    "unless_did:save": "Forced a saving throw",
    "start": "Start of the turn",
    "end": "End of the turn",
    # Spells
    "action": "Action",
    "bonus": "Bonus Action",
    "reaction": "Reaction",
    "long": "Longer",
    "dice": "More dice",
    "targets": "Targets",
    "none": "None",
    "healing": "Healing",
    "temp": "Temporary HP",
    "hit": "On a hit",
    "sphere": "Sphere",
    "cylinder": "Cylinder",
    "emanation": "Emanation",
    "cone": "Cone",
    "cube": "Cube",
    "line": "Line",
    "self": "Self",
    "saved": "Those who succeed",
    "to:targets": "The targets",
    "to:self": "The user",
    "target:self": "The user",
    # Uses
    "heal": "Heal",
    "damage": "Damage",
    "save": "Saving throw",
    "effect": "Effect",
    "grant": "More actions",
    "reroll": "Reroll the save",
    "attacks": "Attacks",
    "standard": "Standard actions",
    "halve": "Halve the damage",
    "reduce": "Reduce the damage",
    "cure": "End conditions",
    "recover": "Recover",
    "convert": "Convert",
    "metamagic": "Metamagic",
    "shape": "Change shape",
    "unshape": "Back to own form",
    "kind:ac": "Raise AC against the hit",
    "kind:disadvantage": "Disadvantage on the hit",
    "strike": "Opportunity attack",
    "other": "Other",
    "creature": "A creature",
    "save_failed": "A save of the bearer failed",
    "miss": "The bearer missed",
    "hit_by": "An attack hits the bearer",
    "on:hit": "The bearer hits",
    "hit_near": "An enemy nearby hits",
    "cast": "Casting a spell",
    "damaged": "A creature nearby damages the bearer",
    "cast_near": "A creature nearby casts a spell",
    "attacked_near": "An enemy hits someone nearby",
    "ally_hit": "An enemy in reach hits someone else",
    "on:disengage": "An enemy in reach takes Disengage",
    "bonus_action": "Bonus Action",
    "dash": "Dash",
    "disengage": "Disengage",
    "dodge": "Dodge",
    "pact": "Pact Magic slots",
    "slots:spell": "Spell slots",
    "resource": "Resource",
    "slot": "Spell slot",
    "duration": "Lasts 1 minute or longer",
    "needs:save": "Forces a saving throw",
    "needs:attack": "Makes an attack roll",
    "needs:action": "Cast with an action",
    "needs:damage": "Deals damage",
    "cantrip_scaling:targets": "One more target",
    "more_targets": "More targets when cast higher",
    "ability": "Ability",
    "damage_type": "Damage type",
    # Items
    "armor": "Armor",
    "shield": "Shield",
    "consumable": "Consumable",
    "gear": "Gear",
    "tool": "Tool",
    "focus": "Focus",
    "ammo": "Ammunition",
    "wondrous": "Wondrous item",
    "simple": "Simple",
    "martial": "Martial",
    "medium": "Medium",
    "heavy": "Heavy",
    "ammunition": "Ammunition",
    "two_handed": "Two-handed",
    "reach": "Reach",
    "loading": "Loading",
    "dawn": "Dawn",
    "short": "Short rest",
    "reset:long": "Long rest",
    "uses_reset:long": "Long rest",
    "uses_reset:none": "Only by hand",
}


def humanize(name: str) -> str:
    """"half_on_save" -> "Half on save"."""
    s = name.replace("_", " ")
    return s[:1].upper() + s[1:]


def label(name: str) -> str:
    return LABELS.get(name) or humanize(name)


def value_label(field: str, value: Any) -> str:
    if isinstance(value, int | float) and not isinstance(value, bool):
        return str(value)
    if value is None:
        return "—"
    v = str(value)
    if v.isdigit():
        return v
    return VALUES.get(f"{field}:{v}") or VALUES.get(v) or humanize(v)


def help_of(model: str, name: str) -> str | None:
    return HELP.get(f"{model}.{name}") or HELP.get(name)


def annotate(schema: dict[str, Any], locale: str | None, seen: set[str] | None = None) -> None:
    """Labels, help texts and value labels written into `schema` (in place), in `locale`.
    `seen` collects the English texts used (for the tests)."""

    def say(text: str) -> str:
        if seen is not None:
            seen.add(text)
        return tr(locale, text)

    def values(node: Any, field: str) -> None:
        if isinstance(node, dict):
            if "enum" in node:
                node["x-labels"] = [say(value_label(field, v)) for v in node["enum"]]
            if "const" in node:
                node["x-labels"] = [say(value_label(field, node["const"]))]
            for k, v in node.items():
                if k != "properties":
                    values(v, field)
        elif isinstance(node, list):
            for v in node:
                values(v, field)

    def model(m: dict[str, Any], title: str) -> None:
        for name, prop in (m.get("properties") or {}).items():
            prop["title"] = say(label(name))
            text = help_of(title, name)
            if text:
                prop["description"] = say(text)
            else:
                prop.pop("description", None)
            values(prop, name)

    model(schema, schema.get("title", ""))
    for title, d in (schema.get("$defs") or {}).items():
        model(d, title)
