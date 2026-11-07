"""Druid features (rules depth stage 5d): Wild Shape, Primal Order, Elemental Fury, Wild
Resurgence, Archdruid and Circle of the Land."""

from fastapi.testclient import TestClient

from app import compendium
from app.game.server import server
from app.rules5e import build as build5e
from app.rules5e import class_rules as rules
from app.rules5e import forms as forms5e
from app.rules5e.effects import EffectDef, instantiate, values_of
from app.rules5e.sheet import FormRule, Sheet, derive, passive_effects
from tests.conftest import FixedDice
from tests.test_actions import next_card
from tests.test_class_features import (
    attack_with,
    big,
    built,
    effect_names,
    feature,
    fight,
    resource_used,
    setup_with,
    slots_used,
    with_slots,
)
from tests.test_game import WS, recv
from tests.test_inventory import item

WOLF = "srd-2024_wolf"


def built_picking(cls: str, level: int, picks: dict[str, list[str]]) -> dict:
    b = build5e.quick_build(cls, level)
    b.choices.update(picks)
    sheet = Sheet(inventory=[item("srd-2024_greataxe", "axe", equipped=True)])
    return build5e.apply_build(sheet, b).model_dump()


def pc() -> Sheet:
    return Sheet.model_validate(server.characters["pc"].sheet)


def shape(gm, sheet: dict, key: str = WOLF) -> dict:
    gm.send_json(
        {"type": "combat.act", "actor_id": "b",
         "action": {"kind": "feature", "id": feature(sheet, "Wild Shape").id}, "choice": key}
    )  # fmt: skip
    return next_card(gm)["roll"]["card"]


# --- Wild Shape --------------------------------------------------------------------------


def test_beast_forms_follow_the_druid_level() -> None:
    rule = FormRule(max_cr={2: "1/4", 4: "1/2", 8: "1"}, fly_at=8)
    at2 = {m["name"] for m in forms5e.eligible(rule, {"druid": 2})}
    at8 = {m["name"] for m in forms5e.eligible(rule, {"druid": 8})}
    assert {"Wolf", "Rat", "Spider", "Riding Horse"} <= at2
    assert "Bat" not in at2 and "Bat" in at8  # a Fly Speed only from level 8
    assert "Brown Bear" not in at2 and "Brown Bear" in at8
    assert forms5e.eligible(rule, {"druid": 1}) == []
    druid = built("druid", 2)
    shapes = derive(druid)["forms"]
    assert {m["name"] for m in shapes[feature(druid, "Wild Shape").id]} == at2


def test_a_form_survives_normalize_and_leaving_restores_the_druid() -> None:
    druid = Sheet.model_validate(built("druid", 2))
    form = forms5e.make(compendium.get("monster", WOLF))
    shaped = build5e.normalize(druid.model_copy(update={"form": form}))
    assert shaped.abilities.str == 14 and shaped.ac == 12 and shaped.speed == 40
    assert [a.name for a in shaped.attacks] == ["Bite"]
    assert shaped.abilities.wis == druid.abilities.wis
    again = build5e.normalize(Sheet.model_validate(shaped.model_dump()))
    assert again.abilities.str == 14 and again.form is not None
    back = build5e.normalize(forms5e.leave(again))
    assert back.form is None
    assert (back.abilities.str, back.ac, back.speed) == (
        druid.abilities.str, druid.ac, druid.speed)  # fmt: skip
    assert [a.name for a in back.attacks] == [a.name for a in druid.attacks]


def test_wild_shape_turns_into_a_wolf_until_it_ends(client: TestClient, dice: FixedDice) -> None:
    druid = built("druid", 2)
    with client.websocket_connect(WS) as gm:
        setup_with(gm, druid, big())
        card = shape(gm, druid)
        assert "Wolf" in str(card["rows"][0]["effect"])
        assert pc().form is not None and pc().form.name == "Wolf"
        assert pc().hp.temp == 2
        assert effect_names("b") == ["Wild Shape"]
        assert resource_used("wild_shape") == 1
        bite = next(a for a in pc().attacks if a.name == "Bite")
        msg = attack_with(gm, bite.id)
        assert msg["roll"]["card"]["rows"][0]["outcome"] in ("hit", "miss", "crit")
        # No spells in Beast form (the GM may still cast for it).
        assert server._cant(server.objects["b"], "cast") == "Wild Shape"
        gm.send_json(
            {"type": "combat.act", "actor_id": "b",
             "action": {"kind": "feature", "id": feature(druid, "Leave Wild Shape").id}}
        )  # fmt: skip
        next_card(gm)
        assert pc().form is None and effect_names("b") == []
        assert pc().abilities.str == Sheet.model_validate(druid).abilities.str


def test_wild_shape_ends_when_incapacitated(client: TestClient) -> None:
    druid = built("druid", 2)
    with client.websocket_connect(WS) as gm:
        setup_with(gm, druid)
        shape(gm, druid)
        gm.send_json(
            {"type": "obj.update", "patches": [{"id": "b", "props": {"statuses": ["stunned"]}}]}
        )
        for _ in range(10):
            if pc().form is None:
                break
            gm.receive_json()
        assert pc().form is None and effect_names("b") == []


def test_wild_shape_refuses_a_creature_out_of_reach(client: TestClient) -> None:
    druid = built("druid", 2)
    with client.websocket_connect(WS) as gm:
        setup_with(gm, druid)
        gm.send_json(
            {"type": "combat.act", "actor_id": "b",
             "action": {"kind": "feature", "id": feature(druid, "Wild Shape").id},
             "choice": "srd-2024_brown-bear"}
        )  # fmt: skip
        assert "can't take that form" in recv(gm, "error")["detail"]
        assert pc().form is None and resource_used("wild_shape") == 0


def test_beast_spells_lift_the_no_spellcasting_rule() -> None:
    defn = EffectDef.model_validate(rules.WILD_SHAPE)
    low = instantiate(defn, "b", False, None, values_of(defn, {"druid": 2, "level": 2}))
    high = instantiate(defn, "b", False, None, values_of(defn, {"druid": 18, "level": 18}))
    assert [m.kind for m in low.modifiers] == ["cant"] and high.modifiers == []
    assert low.duration == "1 hours" and high.duration == "9 hours"


# --- Druid options -----------------------------------------------------------------------


def test_primal_order_options() -> None:
    magician = built_picking("druid", 1, {"druid:order": ["srd-2024_druid_magician"]})
    names = [e.name for e in passive_effects(Sheet.model_validate(magician))]
    assert "Magician" in names
    cantrips = next(c for c in build5e.choices(Sheet.model_validate(magician).build)
                    if c.id == "druid:cantrips")  # fmt: skip
    assert cantrips.count == 3
    warden = Sheet.model_validate(
        built_picking("druid", 1, {"druid:order": ["srd-2024_druid_warden"]})
    )
    assert build5e.weapon_training(warden) == "martial"


def test_primal_strike_adds_damage_once_per_turn(client: TestClient, dice: FixedDice) -> None:
    druid = built_picking("druid", 7, {"druid:fury": ["srd-2024_druid_primal-strike-fire"]})
    with client.websocket_connect(WS) as gm:
        setup_with(gm, druid, big())
        fight(gm)
        dice.face = 18
        axe = next(a for a in pc().attacks if a.source)
        row = attack_with(gm, axe.id)["roll"]["card"]["rows"][0]
        assert any(d["type"] == "fire" for d in row["damage"])
        server.game.turn_order[0]["used"] = {}
        row = attack_with(gm, axe.id)["roll"]["card"]["rows"][0]
        assert not any(d["type"] == "fire" for d in row["damage"])


def test_wild_resurgence_trades_slots_and_uses(client: TestClient) -> None:
    druid = built("druid", 5)
    next(r for r in druid["resources"] if r["source"] == "wild_shape")["used"] = 1
    with client.websocket_connect(WS) as gm:
        setup_with(gm, druid)
        gm.send_json(
            {"type": "combat.act", "actor_id": "b",
             "action": {"kind": "feature", "id": feature(druid, "Wild Resurgence").id},
             "amount": 1}
        )  # fmt: skip
        assert "no uses left" in recv(gm, "error")["detail"]
        data = pc().model_dump()
        next(r for r in data["resources"] if r["source"] == "wild_shape")["used"] = 2
        server.characters["pc"].sheet = data
        gm.send_json(
            {"type": "combat.act", "actor_id": "b",
             "action": {"kind": "feature", "id": feature(druid, "Wild Resurgence").id},
             "amount": 1}
        )  # fmt: skip
        next_card(gm)
        assert resource_used("wild_shape") == 1 and slots_used(1) == 1
        slot = feature(druid, "Wild Resurgence: spell slot").id
        gm.send_json(
            {"type": "combat.act", "actor_id": "b", "action": {"kind": "feature", "id": slot},
             "amount": 1}
        )  # fmt: skip
        next_card(gm)
        assert slots_used(1) == 0 and resource_used("wild_shape") == 2
        assert resource_used("wild_resurgence") == 1
        gm.send_json(
            {"type": "combat.act", "actor_id": "b", "action": {"kind": "feature", "id": slot},
             "amount": 1}
        )  # fmt: skip
        assert "already used" in recv(gm, "error")["detail"]


def test_archdruid_regains_wild_shape_on_initiative(client: TestClient) -> None:
    druid = built("druid", 20)
    next(r for r in druid["resources"] if r["source"] == "wild_shape")["used"] = 4
    with client.websocket_connect(WS) as gm:
        setup_with(gm, druid)
        fight(gm)
        assert resource_used("wild_shape") == 3


# --- Circle of the Land ------------------------------------------------------------------


def _land(level: int, kind: str) -> dict:
    b = build5e.quick_build("druid", level)
    b.classes[0].subclass = "srd-2024_circle-of-the-land"
    b.choices["druid:land"] = [f"srd-2024_druid_land-{kind}"]
    return build5e.apply_build(Sheet(), b).model_dump()


def test_circle_spells_follow_the_land() -> None:
    sheet = Sheet.model_validate(_land(5, "polar"))
    always = {s.name for s in sheet.spells if s.always_prepared}
    assert {"Fog Cloud", "Hold Person", "Ray of Frost", "Sleet Storm"} <= always
    assert "Ice Storm" not in always


def test_natures_ward_from_level_10() -> None:
    low = passive_effects(Sheet.model_validate(_land(9, "arid")))
    high = passive_effects(Sheet.model_validate(_land(10, "arid")))
    ward = lambda effects: next(e for e in effects if e.name.startswith("Nature's Ward"))  # noqa: E731
    assert ward(low).modifiers == []
    assert {m.kind for m in ward(high).modifiers} == {"condition_immunity", "resist"}


def test_lands_aid_spends_wild_shape(client: TestClient, dice: FixedDice) -> None:
    druid = _land(3, "temperate")
    with client.websocket_connect(WS) as gm:
        setup_with(gm, druid, big())
        gm.send_json(
            {"type": "combat.act", "actor_id": "b",
             "action": {"kind": "feature", "id": feature(druid, "Land's Aid").id},
             "targets": [{"id": "g"}]}
        )  # fmt: skip
        card = next_card(gm)["roll"]["card"]
        assert card["save"]["ability"] == "con"
        assert resource_used("wild_shape") == 1


def test_natural_recovery_once_per_long_rest(client: TestClient) -> None:
    druid = with_slots(_land(6, "temperate"), {"3": 1})
    with client.websocket_connect(WS) as gm:
        setup_with(gm, druid)
        gm.send_json(
            {"type": "combat.act", "actor_id": "b",
             "action": {"kind": "feature", "id": feature(druid, "Natural Recovery").id}}
        )  # fmt: skip
        next_card(gm)
        assert slots_used(3) == 0 and resource_used("natural_recovery") == 1


def test_lands_texts_fixed() -> None:
    data = compendium.get("class", "srd-2024_druid")
    sub = data["subclasses"][0]["features"]
    ward = next(f for f in sub if f["name"] == "Nature's Ward")
    assert "immune to the Poisoned condition" in ward["text"]
