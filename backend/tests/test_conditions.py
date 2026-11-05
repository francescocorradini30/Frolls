"""Conditions as data (SRD 5.2): what each one does to rolls, speed and actions, and cover
from creatures in the way."""

from app.rules5e import conditions as cond5e
from app.rules5e import geometry, resolve, rolls
from app.rules5e import modifiers as mods5e
from app.rules5e.effects import Effect
from app.rules5e.modifiers import Modifier, Roll
from tests.conftest import FixedDice
from tests.test_resolve import BOW, CELL, SWORD, actor, box, ctx, who


def test_included_conditions_and_immunities() -> None:
    assert cond5e.expand({"unconscious"}) == ["unconscious", "incapacitated", "prone"]
    # Petrified includes Incapacitated and makes the creature immune to Poisoned.
    assert cond5e.expand({"petrified", "poisoned"}) == ["petrified", "incapacitated"]


def test_reasons_name_the_status_on_the_token() -> None:
    assert cond5e.cant({"stunned"}, "actions") == "stunned"
    assert cond5e.cant({"incapacitated"}, "reactions") == "incapacitated"
    assert cond5e.cant({"prone"}, "actions") is None
    assert cond5e.cant({"dead"}, "concentrate") == "dead"


def test_speed() -> None:
    assert mods5e.speed(30, cond5e.sourced({"grappled"})) == 0
    assert mods5e.speed(30, cond5e.sourced({"poisoned"})) == 30
    assert mods5e.speed(30, cond5e.sourced(set(), exhaustion=2)) == 20
    # A set speed wins over bonuses.
    assert mods5e.speed(30, cond5e.sourced({"restrained"}, exhaustion=1)) == 0


def test_exhaustion_penalty() -> None:
    assert cond5e.exhaustion_penalty(0) == 0
    assert cond5e.exhaustion_penalty(3) == -6


def test_rolls_from_conditions() -> None:
    t = rolls.d20_test("save", ability="dex", actor=frozenset({"restrained"}))
    assert t.mode == "disadvantage" and t.auto_fail is None
    t = rolls.d20_test("save", ability="str", actor=frozenset({"stunned"}))
    assert t.auto_fail
    t = rolls.d20_test("check", ability="wis", actor=frozenset({"poisoned"}))
    assert t.mode == "disadvantage"
    # Incapacitated: disadvantage on initiative; Invisible: advantage; together, normal.
    assert rolls.d20_test("initiative", actor=frozenset({"incapacitated"})).mode == "disadvantage"
    assert rolls.d20_test("initiative", actor=frozenset({"invisible"})).mode == "advantage"


def test_prone_target_near_and_far() -> None:
    prone = frozenset({"prone"})
    assert rolls.d20_test("attack", target=prone, within_5ft=True).mode == "advantage"
    assert rolls.d20_test("attack", target=prone, within_5ft=False).mode == "disadvantage"


def test_grappled_attacks_others_with_disadvantage() -> None:
    me = rolls.Side("me", {"grappled": {"ogre"}})
    grappler = rolls.Side("ogre")
    bystander = rolls.Side("gob")
    held = frozenset({"grappled"})
    assert rolls.d20_test("attack", actor=held, sides=(me, grappler)).mode == "normal"
    assert rolls.d20_test("attack", actor=held, sides=(me, bystander)).mode == "disadvantage"


def test_condition_sources_come_from_effects() -> None:
    grab = Effect(
        id="e",
        name="Grappled",
        source="ogre",
        modifiers=[Modifier(kind="condition", types=["grappled"])],
    )
    assert cond5e.sources_of([grab]) == {"grappled": {"ogre"}}


def test_charmed_warns_when_attacking_the_charmer(dice: FixedDice) -> None:
    dice.face = 15
    me = actor(box(0, 0))
    me.conditions = frozenset({"charmed"})
    me.effects = [
        Effect(
            id="c",
            name="Charm Person",
            source="gob",
            modifiers=[Modifier(kind="condition", types=["charmed"])],
        )
    ]
    r = resolve.attack(me, SWORD, who("gob", box(1, 0)), ctx())
    # A warning for the GM, never a block.
    assert any("charmed" in w.lower() for w in r.warnings)
    r = resolve.attack(me, SWORD, who("orc", box(1, 0)), ctx())
    assert not r.warnings


def test_unconscious_target_auto_crit_only_within_5ft(dice: FixedDice) -> None:
    dice.face = 10
    sleeper = ("unconscious",)
    r = resolve.attack(actor(box(0, 0)), SWORD, who("gob", box(1, 0), statuses=sleeper), ctx())
    assert r.outcome == "critical hit"
    r = resolve.attack(actor(box(0, 0)), BOW, who("gob", box(4, 0), statuses=sleeper), ctx())
    assert r.outcome == "hit"
    assert rolls.auto_crit(frozenset(sleeper), [], Roll("attack", near=False)) is None


def test_creature_cover() -> None:
    a, t = box(0, 0), box(4, 0)
    assert geometry.creature_cover(a, t, [box(2, 0)], CELL) == 2
    assert geometry.creature_cover(a, t, [box(2, 1)], CELL) == 0
    # Grazing a corner is not cover.
    assert geometry.creature_cover(box(0, 0), box(2, 2), [box(1, 0)], CELL) == 0
    assert geometry.creature_cover(a, t, [], CELL) == 0
