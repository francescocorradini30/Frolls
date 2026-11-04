"""Effects: presets, roll changes, durations tied to turns, concentration DC."""

from app.rules5e.effects import (
    Effect,
    Ending,
    armor_class,
    attacked_with,
    concentration_dc,
    conditions,
    from_preset,
    roll_changes,
    tick,
)


def test_bless_adds_a_d4_to_attacks_and_saves() -> None:
    bless = from_preset("bless", "caster", True, None)
    assert bless.concentration_of == "caster" and bless.ending == Ending(of="caster", rounds=10)
    assert roll_changes([bless], "attack", None) == ([], [], "+1d4", 0)
    assert roll_changes([from_preset("bane", "c", True, None)], "save", "wis")[2] == "-1d4"


def test_haste_and_dodge() -> None:
    haste = from_preset("haste", "c", True, None)
    assert armor_class(15, [haste]) == 17
    assert roll_changes([haste], "save", "dex")[0] == ["advantage: Haste"]
    assert roll_changes([haste], "save", "wis")[0] == []
    assert attacked_with([from_preset("dodge", "me", False, None)])[1] == [
        "disadvantage: target has Dodge"
    ]


def test_hold_person_paralyzes_with_a_repeated_save() -> None:
    hold = from_preset("hold_person", "c", True, 14)
    assert conditions([hold]) == {"paralyzed"}
    (repeat,) = hold.triggers
    assert repeat.on == "turn_end" and repeat.end_on_save
    assert repeat.save is not None and repeat.save.dc == 14 and repeat.save.ability == "wis"
    # Without a DC there is no repeated save.
    assert from_preset("hold_person", "c", True, None).triggers == []


def test_effects_end_on_the_right_turn() -> None:
    shield = from_preset("shield", "me", False, None)
    other = Effect(name="Other", ending=Ending(when="end", of="someone", rounds=1))
    kept, ended = tick([shield, other], "me", "end")
    assert [e.name for e in kept] == ["Shield", "Other"] and ended == []
    kept, ended = tick(kept, "me", "start")
    assert [e.name for e in ended] == ["Shield"] and [e.name for e in kept] == ["Other"]


def test_one_minute_lasts_ten_turns() -> None:
    effects = [from_preset("bless", "c", True, None)]
    for _ in range(9):
        effects, ended = tick(effects, "c", "start")
        assert not ended
    assert tick(effects, "c", "start")[1][0].name == "Bless"


def test_concentration_dc() -> None:
    assert [concentration_dc(d) for d in (4, 22, 25, 90)] == [10, 11, 12, 30]


def test_definitions_fill_their_variables_by_level() -> None:
    from app.rules5e.effects import PRESETS, EffectDef, instantiate, values_of

    bardic = PRESETS["bardic_inspiration"]
    assert values_of(bardic, {"bard": 10}) == {"die": 10}
    assert from_preset("bardic_inspiration", "b", False, None, {"bard": 5}).name == (
        "Bardic Inspiration (d8)"
    )
    # Unknown level: the values written in the definition stay.
    assert from_preset("rage", "me", False, None).modifiers[2].value == 2
    burn = EffectDef.model_validate(
        {"name": "Burning", "rounds": None,
         "triggers": [{"on": "turn_start", "damage": "{d}d6", "damage_type": "fire"}],
         "vars": {"d": {"of": "slot", "steps": {1: 1, 3: 2}}}}
    )  # fmt: skip
    effect = instantiate(burn, "c", False, None, values_of(burn, {"slot": 4}))
    assert effect.triggers[0].damage == "2d6" and effect.ending is None


def test_old_preset_keys_become_definitions() -> None:
    from app.rules5e.sheet import Spell, Use

    hold = Spell.model_validate({"id": "h", "name": "Hold Person", "level": 2,
                                 "effect": "hold_person"})  # fmt: skip
    assert hold.effects[0].to == "targets"
    assert hold.effects[0].effect.modifiers[0].types == ["paralyzed"]
    shield = Spell.model_validate({"id": "s", "level": 1, "range_ft": 0, "effect": "shield"})
    assert shield.effects[0].to == "self"
    assert Use.model_validate({"kind": "effect", "effect": None}).effects == []


def test_max_targets_by_slot_and_cantrip_level() -> None:
    from app.rules5e.sheet import Spell

    bless = Spell(id="b", level=1, targets=3, upcast_targets=1)
    assert bless.max_targets(1, 1) == 3 and bless.max_targets(3, 1) == 5
    blast = Spell(id="e", level=0, targets=1, cantrip_scaling="targets")
    assert blast.max_targets(0, 4) == 1 and blast.max_targets(0, 11) == 3
    assert Spell(id="f", level=3).max_targets(5, 9) == 0
