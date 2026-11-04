"""Modifiers and triggers: filters, roll changes, AC, defenses, extra damage, old effects."""

from app.rules5e import effects as effects5e
from app.rules5e.effects import Effect, from_preset
from app.rules5e.modifiers import (
    Filter,
    Modifier,
    Roll,
    Trigger,
    against_mods,
    armor_class,
    attack_roll,
    conditions,
    crit_range,
    damage_extra,
    fire,
    roll_mods,
    types_of,
)


def m(**kw: object) -> Modifier:
    return Modifier.model_validate(kw)


def test_filter_matches_kind_ability_skill_and_every_attack_tag() -> None:
    f = Filter(rolls=["check", "save"], abilities=["str"])
    assert f.matches(Roll("save", "str")) and f.matches(Roll("check", "str", "athletics"))
    assert not f.matches(Roll("save", "dex")) and not f.matches(Roll("attack", "str"))
    melee_weapon = Filter(attacks=["melee", "weapon"])
    assert melee_weapon.matches(attack_roll("str", melee=True, spell=False))
    assert not melee_weapon.matches(attack_roll("str", melee=False, spell=False))
    assert not melee_weapon.matches(attack_roll(None, melee=True, spell=True))
    assert Filter(skills=["stealth"]).matches(Roll("check", "dex", "stealth"))
    assert not Filter(skills=["stealth"]).matches(Roll("check", "dex"))
    assert Filter().matches(Roll("attack"))


def test_roll_mods_add_up_and_name_their_source() -> None:
    mods = [
        ("Bless", m(kind="roll_dice", dice="1d4", filter={"rolls": ["attack", "save"]})),
        ("Bane", m(kind="roll_dice", dice="-1d4", filter={"rolls": ["save"]})),
        ("Ring", m(kind="roll_bonus", value=1)),
        ("Haste", m(kind="advantage", filter={"rolls": ["save"], "abilities": ["dex"]})),
        ("Curse", m(kind="disadvantage", filter={"abilities": ["wis"]})),
        ("Faerie Fire", m(kind="advantage", against=True)),
    ]
    save = roll_mods(mods, Roll("save", "dex"))
    assert (save.dice, save.bonus) == ("+1d4-1d4", 1)
    assert save.adv == ["advantage: Haste"] and save.dis == []
    assert roll_mods(mods, Roll("check", "wis")).dis == ["disadvantage: Curse"]
    attack = against_mods(mods, Roll("attack"))
    assert attack.adv == ["advantage: target has Faerie Fire"]


def test_auto_fail_on_a_filtered_save() -> None:
    mods = [("Hold", m(kind="auto_fail", filter={"rolls": ["save"], "abilities": ["str"]}))]
    assert roll_mods(mods, Roll("save", "str")).auto_fail == "automatic failure: Hold"
    assert roll_mods(mods, Roll("save", "con")).auto_fail is None


def test_armor_class_bonus_and_minimum() -> None:
    mods = [("Shield", m(kind="ac_bonus", value=5)), ("Barkskin", m(kind="ac_min", value=17))]
    assert armor_class(10, mods) == 17
    assert armor_class(14, mods) == 19


def test_defenses_and_conditions_with_immunity() -> None:
    mods = [
        ("Rage", m(kind="resist", types=["Slashing", "piercing"])),
        ("Hold", m(kind="condition", types=["paralyzed"])),
        ("Fear", m(kind="condition", types=["frightened"])),
        ("Mind Blank", m(kind="condition_immunity", types=["frightened"])),
    ]
    assert types_of(mods, "resist") == {"slashing", "piercing"}
    assert conditions(mods) == {"paralyzed"}


def test_extra_damage_follows_the_attack_filter() -> None:
    rage = from_preset("rage", "me", False, None)
    effects5e.set_value(rage, "damage_bonus", 3)
    mods = [
        *effects5e.sourced([rage]),
        ("Hex", m(kind="damage_dice", dice="1d6", types=["necrotic"])),
    ]
    javelin = attack_roll("str", melee=False, spell=False)
    assert damage_extra(mods, javelin, "piercing") == [
        ("3", "piercing", "+3 damage: Rage"),
        ("1d6", "necrotic", "+1d6 damage: Hex"),
    ]
    bow = attack_roll("dex", melee=False, spell=False)
    assert damage_extra(mods, bow, "piercing") == [("1d6", "necrotic", "+1d6 damage: Hex")]


def test_crit_range_takes_the_lowest() -> None:
    mods = [("Champion", m(kind="crit_range", value=19, filter={"attacks": ["weapon"]}))]
    assert crit_range(20, mods, attack_roll("str", True, False)) == 19
    assert crit_range(20, mods, attack_roll(None, False, True)) == 20


def test_old_effects_upgrade_to_modifiers() -> None:
    old = {
        "id": "e1",
        "name": "Rage",
        "concentration_of": None,
        "ending": None,
        "duration": "10 minutes",
        "dice": {"attack": "1d4"},
        "bonus": {"save": -2},
        "ac": 2,
        "advantage": ["check"],
        "disadvantage": [],
        "dex_save_advantage": True,
        "attacked_with": "advantage",
        "condition": "paralyzed",
        "repeat_save": {"ability": "wis", "dc": 13},
        "resist": ["slashing"],
        "str_advantage": True,
        "melee_damage": 2,
    }
    e = Effect.model_validate(old)
    assert e.id == "e1"
    assert effects5e.roll_changes([e], "attack", None) == ([], [], "+1d4", 0)
    assert effects5e.roll_changes([e], "save", "dex")[0] == ["advantage: Rage"]
    assert effects5e.roll_changes([e], "save", "str") == (["advantage: Rage"], [], "", -2)
    assert effects5e.armor_class(10, [e]) == 12
    assert effects5e.attacked_with([e]) == (["advantage: target has Rage"], [])
    assert effects5e.conditions([e]) == {"paralyzed"}
    assert effects5e.resistances([e]) == {"slashing"}
    melee = attack_roll("str", True, False)
    assert damage_extra(effects5e.sourced([e]), melee, "slashing")[0][0] == "2"
    assert damage_extra(effects5e.sourced([e]), attack_roll("str", False, False), "x") == []
    (t,) = e.triggers
    assert t.on == "turn_end" and t.end_on_save and t.save and t.save.dc == 13
    # Saved again, it has only the new fields and loads the same.
    dumped = e.model_dump()
    assert "repeat_save" not in dumped and Effect.model_validate(dumped) == e


def test_trigger_outcomes() -> None:
    repeat = Trigger(on="turn_end", save={"ability": "wis", "dc": 13}, end_on_save=True)
    assert fire(repeat, True).end and not fire(repeat, False).end
    burn = Trigger(on="turn_start", save={"ability": "con", "dc": 12}, damage="2d6", half=True)
    assert fire(burn, False).damage and not fire(burn, False).half
    assert fire(burn, True).damage and fire(burn, True).half
    no_half = Trigger(on="turn_start", damage="1d4", save={"ability": "dex", "dc": 10})
    assert not fire(no_half, True).damage
    assert fire(Trigger(on="turn_start", damage="1d4"), None).damage
    regen = Trigger(on="turn_start", heal="10", end=True)
    assert fire(regen, None).heal and fire(regen, None).end
