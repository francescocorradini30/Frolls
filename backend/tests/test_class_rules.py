"""Curated class rules: slot tables, resources and hooks."""

from app.rules5e import class_rules as rules
from app.rules5e.class_rules import Ctx


def test_slots() -> None:
    assert rules.slots({"wizard": 1}) == {"1": 2}
    assert rules.slots({"wizard": 5}) == {"1": 4, "2": 3, "3": 2}
    # Half casters round up in 2024: a level 1 Paladin has 2 slots.
    assert rules.slots({"paladin": 1}) == {"1": 2}
    # Paladin 5 counts 3, so caster level 6.
    assert rules.slots({"paladin": 5, "cleric": 3}) == {"1": 4, "2": 3, "3": 3}
    assert rules.slots({"fighter": 10}) == {}
    assert rules.slots({"wizard": 20})["9"] == 1
    assert rules.pact(1) == (1, 1) and rules.pact(5) == (2, 3) and rules.pact(20) == (4, 5)
    assert rules.pact(0) is None


def test_resources() -> None:
    fighter = rules.resources(Ctx({"fighter": 2}))
    assert fighter["second_wind"] == ("Second Wind", 2, "long", "one")
    assert fighter["action_surge"][1:3] == (1, "short")
    assert "indomitable" not in fighter
    bard = rules.resources(Ctx({"bard": 5}, mods={"cha": 4}))
    assert bard["bardic_inspiration"][1:3] == (4, "short")
    assert rules.resources(Ctx({"bard": 1}))["bardic_inspiration"][1:3] == (1, "long")
    assert rules.resources(Ctx({"barbarian": 17}))["rage"][1] == 6
    assert rules.resources(Ctx({"paladin": 4}))["lay_on_hands"][1] == 20
    orc = rules.resources(Ctx({"rogue": 1}, pb=2, species="orc"))
    assert orc["adrenaline_rush"][1:3] == (2, "short")


def test_hooks() -> None:
    assert rules.extra_attack(Ctx({"fighter": 11})) == 3
    assert rules.extra_attack(Ctx({"ranger": 5})) == 2
    assert rules.extra_attack(Ctx({"wizard": 20})) == 1
    champion = Ctx({"fighter": 15}, subclasses=frozenset({"champion"}))
    assert rules.crit_range(champion) == 18
    assert rules.crit_range(Ctx({"fighter": 15})) == 20
    assert rules.martial_arts_die(Ctx({"monk": 11})) == "1d10"
    assert rules.sneak_attack(Ctx({"rogue": 5})) == "3d6"
    assert rules.rage_damage(Ctx({"barbarian": 9})) == 3
    monk = Ctx({"monk": 6}, mods={"dex": 3, "wis": 2})
    assert rules.unarmored_ac(monk, shield=False) == [("Unarmored Defense", 15)]
    assert rules.unarmored_ac(monk, shield=True) == []
    assert rules.speed_bonus(monk, None, False) == 15
    assert rules.hp_bonus(Ctx({"cleric": 3}, species="dwarf")) == 3
    assert rules.level_for_xp(0) == 1 and rules.level_for_xp(900) == 3
    assert rules.level_for_xp(355000) == 20
