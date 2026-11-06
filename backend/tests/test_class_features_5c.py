"""Sorcerer and Bard features (rules depth stage 5c): Innate Sorcery, Font of Magic,
Metamagic, Sorcerous Restoration, Elemental Affinity, Bardic Inspiration on failed rolls,
Cutting Words, Superior Inspiration, Jack of All Trades."""

from fastapi.testclient import TestClient

from app import compendium
from app.game.server import server
from app.rules5e import build as build5e
from app.rules5e import effects as effects5e
from app.rules5e.sheet import Sheet, derive
from tests.conftest import FixedDice
from tests.test_actions import goblin, next_card
from tests.test_class_features import (
    attack_with,
    big,
    built,
    cast,
    effect_names,
    feature,
    fight,
    gob_hp,
    option_on,
    resource_used,
    setup_with,
    slots_used,
    spell_id,
    tough,
    use,
    with_slots,
)
from tests.test_game import WS, recv, token
from tests.test_journal import create_character


def with_spell(sheet: dict, key: str, cls: str = "sorcerer") -> dict:
    entry = compendium.get("spell", key)
    sheet["spells"].append(build5e._spell_from(entry, cls, False).model_dump())
    return sheet


def built_picking(cls: str, level: int, choice: str, keys: list[str]) -> dict:
    b = build5e.quick_build(cls, level)
    b.choices[choice] = keys
    return build5e.apply_build(Sheet(), b).model_dump()


def points(sheet: dict, used: int) -> dict:
    next(r for r in sheet["resources"] if r["source"] == "sorcery_points")["used"] = used
    return sheet


def metamagic(name: str) -> str:
    return feature(server.characters["pc"].sheet, name).id


def add_friend(gm) -> None:
    page = server.objects["b"].page_id
    create_character(gm, "friend", name="Friend", sheet=big())
    friend = token(page, "f", represents="friend", name="Friend", disposition="party")
    gm.send_json({"type": "obj.create", "objects": [{**friend, "x": 175}]})
    recv(gm, "obj.upsert")


# --- Sorcerer ------------------------------------------------------------------------------


def test_innate_sorcery_raises_the_dc_and_gives_advantage(
    client: TestClient, dice: FixedDice
) -> None:
    sorcerer = with_spell(built("sorcerer", 1), "srd-2024_thunderwave")
    dc = 8 + 2 + (Sheet.model_validate(sorcerer).abilities.cha - 10) // 2
    with client.websocket_connect(WS) as gm:
        setup_with(gm, sorcerer, big())
        use(gm, "b", feature(sorcerer, "Innate Sorcery").id)
        assert effect_names("b") == ["Innate Sorcery"]
        card = cast(gm, "Thunderwave", ["g"], 1)
        assert card["save"]["dc"] == dc + 1
        assert "+1 spell save DC: Innate Sorcery" in card["reasons"]
        card = cast(gm, "Fire Bolt", ["g"])
        assert "advantage: Innate Sorcery" in card["reasons"]
        assert resource_used("innate_sorcery") == 1


def test_font_of_magic_turns_slots_into_points_and_back(client: TestClient) -> None:
    sorcerer = with_slots(points(built("sorcerer", 3), 3), {"1": 1})
    font = feature(sorcerer, "Font of Magic").id
    create = feature(sorcerer, "Create spell slot").id
    with client.websocket_connect(WS) as gm:
        setup_with(gm, sorcerer)
        gm.send_json(
            {"type": "combat.act", "actor_id": "b", "action": {"kind": "feature", "id": font},
             "amount": 2}
        )  # fmt: skip
        next_card(gm)
        assert slots_used(2) == 1 and resource_used("sorcery_points") == 1
        gm.send_json(
            {"type": "combat.act", "actor_id": "b", "action": {"kind": "feature", "id": create},
             "amount": 1}
        )  # fmt: skip
        next_card(gm)
        assert slots_used(1) == 0 and resource_used("sorcery_points") == 3


def test_quickened_spell_uses_the_bonus_action(client: TestClient, dice: FixedDice) -> None:
    with client.websocket_connect(WS) as gm:
        setup_with(gm, built("sorcerer", 3), big())
        fight(gm)
        cast(gm, "Fire Bolt", ["g"], metamagic=[metamagic("Quickened Spell")])
        entry = next(e for e in server.game.turn_order if e["object_id"] == "b")
        assert entry["used"].get("bonus_action") and not entry["used"].get("action")
        assert resource_used("sorcery_points") == 2


def test_twinned_spell_allows_one_more_target(client: TestClient, dice: FixedDice) -> None:
    sorcerer = with_spell(built("sorcerer", 3), "srd-2024_hold-person")
    with client.websocket_connect(WS) as gm:
        setup_with(gm, sorcerer, big(), ally=True)
        card = cast(gm, "Hold Person", ["g", "a"], 2)
        assert card.get("warnings")  # one target at level 2
        card = cast(gm, "Hold Person", ["g", "a"], 2, metamagic=[metamagic("Twinned Spell")])
        assert not card.get("warnings")
        assert card["notes"][0] == "Metamagic: Twinned Spell"


def test_heightened_and_careful_spell(client: TestClient, dice: FixedDice) -> None:
    sorcerer = with_spell(points(built("sorcerer", 10), 0), "srd-2024_thunderwave")
    with client.websocket_connect(WS) as gm:
        setup_with(gm, sorcerer, big())
        add_friend(gm)
        card = cast(gm, "Thunderwave", ["g"], 1, metamagic=[metamagic("Heightened Spell")])
        assert "disadvantage: Heightened Spell" in card["rows"][0]["notes"]
        card = cast(gm, "Thunderwave", ["f", "g"], 1, metamagic=[metamagic("Careful Spell")])
        rows = {r["token_id"]: r for r in card["rows"]}
        assert rows["f"]["outcome"] == "saved" and "taken" not in rows["f"]
        assert rows["f"]["notes"] == ["Careful Spell: succeeds, no damage"]
        assert rows["g"]["outcome"] in ("saved", "failed")
        assert resource_used("sorcery_points") == 3


def test_one_metamagic_option_must_fit_the_spell(client: TestClient) -> None:
    with client.websocket_connect(WS) as gm:
        setup_with(gm, built("sorcerer", 3), big())
        gm.send_json(
            {"type": "combat.act", "actor_id": "b",
             "action": {"kind": "spell", "id": spell_id("Fire Bolt")}, "targets": [{"id": "g"}],
             "metamagic": [metamagic("Twinned Spell")]}
        )  # fmt: skip
        assert "can't change" in recv(gm, "error")["detail"]  # no more targets when higher
        assert resource_used("sorcery_points") == 0


def test_transmuted_spell_changes_the_damage_type(client: TestClient, dice: FixedDice) -> None:
    sorcerer = built_picking(
        "sorcerer", 3, "sorcerer:metamagic",
        ["srd-2024_sorcerer_transmuted-spell", "srd-2024_sorcerer_extended-spell"],
    )  # fmt: skip
    with client.websocket_connect(WS) as gm:
        setup_with(gm, sorcerer, big())
        card = cast(gm, "Fire Bolt", ["g"], metamagic=[metamagic("Transmuted Spell")],
                    retype="cold")  # fmt: skip
        assert card["rows"][0]["damage"][0]["type"] == "cold"


def test_empowered_spell_rolls_the_lowest_dice_again(dice: FixedDice) -> None:
    from app.game.server.actions import _roll
    from app.rules5e import rolls as rolls5e

    dice.face = 1
    result = _roll("3d6+2")
    dice.face = 6
    out, n = rolls5e.empower(result, 2)
    assert n == 2 and out["total"] == 6 + 6 + 1 + 2 and out["breakdown"] == "(6+6+1)+2"


def test_seeking_spell_rolls_a_missed_spell_attack_again(
    client: TestClient, dice: FixedDice
) -> None:
    sorcerer = built_picking(
        "sorcerer", 3, "sorcerer:metamagic",
        ["srd-2024_sorcerer_seeking-spell", "srd-2024_sorcerer_quickened-spell"],
    )  # fmt: skip
    with client.websocket_connect(WS) as gm:
        setup_with(gm, sorcerer, big(ac=25))
        gm.send_json(
            {"type": "combat.act", "actor_id": "b",
             "action": {"kind": "spell", "id": spell_id("Fire Bolt")}, "targets": [{"id": "g"}]}
        )  # fmt: skip
        msg = next_card(gm)
        assert msg["roll"]["card"]["rows"][0]["outcome"] == "miss"
        before = gob_hp()
        dice.face = 20
        row = option_on(gm, msg, "g", "Seeking Spell")
        assert row["outcome"] == "critical hit"
        assert gob_hp() == before - 20  # 2d10 at 10 each
        assert resource_used("sorcery_points") == 1


def test_sorcerous_restoration_and_elemental_affinity(
    client: TestClient, dice: FixedDice
) -> None:
    sorcerer = points(built("sorcerer", 6), 5)
    cha = (Sheet.model_validate(sorcerer).abilities.cha - 10) // 2
    with client.websocket_connect(WS) as gm:
        setup_with(gm, sorcerer, big())
        use(gm, "b", feature(sorcerer, "Sorcerous Restoration").id)
        assert resource_used("sorcery_points") == 2  # 3 back: half of level 6
        card = cast(gm, "Fire Bolt", ["g"])
        assert f"+{cha} damage: Elemental Affinity (Fire)" in card["reasons"]
        assert "fire" in effects5e.resistances(server._modded(server.objects["b"]))


# --- Bard ----------------------------------------------------------------------------------


def inspired(gm, bard: dict) -> None:
    gm.send_json(
        {"type": "combat.act", "actor_id": "b",
         "action": {"kind": "feature", "id": feature(bard, "Bardic Inspiration").id},
         "targets": [{"id": "b"}]}
    )  # fmt: skip
    next_card(gm)
    assert effect_names("b") == ["Bardic Inspiration (d6)"]


def test_bardic_inspiration_turns_a_failed_save(client: TestClient, dice: FixedDice) -> None:
    bard = built("bard", 1)
    save = 10 + derive(bard)["saves"]["wis"]
    roar = goblin()
    roar["attacks"].append(
        {"id": "roar", "name": "Roar", "kind": "save", "save": "wis", "dc": save + 3,
         "damage": "2d6", "damage_type": "thunder", "half_on_save": True}
    )  # fmt: skip
    with client.websocket_connect(WS) as gm:
        setup_with(gm, bard, roar)
        inspired(gm, bard)
        msg = attack_with(gm, "roar", actor="g", target="b")
        assert msg["roll"]["card"]["rows"][0]["outcome"] == "failed"
        row = option_on(gm, msg, "b", "Bardic Inspiration (d6)")
        assert row["outcome"] == "saved"  # + 6
        assert effect_names("b") == []


def test_bardic_inspiration_turns_a_miss_into_a_hit(client: TestClient, dice: FixedDice) -> None:
    bard = built("bard", 1)
    total = 10 + derive(bard)["attacks"]["axe"]["to_hit"]
    with client.websocket_connect(WS) as gm:
        setup_with(gm, bard, big(ac=total + 3))
        inspired(gm, bard)
        msg = attack_with(gm, "axe")
        assert msg["roll"]["card"]["rows"][0]["outcome"] == "miss"
        before = gob_hp()
        row = option_on(gm, msg, "g", "Bardic Inspiration (d6)")
        assert row["outcome"] == "hit" and row["total"] == total + 6
        assert gob_hp() < before
        assert effect_names("b") == []


def test_cutting_words_lessens_an_enemy_hit(client: TestClient, dice: FixedDice) -> None:
    with client.websocket_connect(WS) as gm:
        setup_with(gm, built("bard", 3), tough())
        add_friend(gm)
        msg = attack_with(gm, "scim", actor="g", target="f")
        row = msg["roll"]["card"]["rows"][0]
        assert any(o["name"] == "Cutting Words" and o["by"] == "b" for o in row["options"])
        row = option_on(gm, msg, "f", "Cutting Words")
        assert row["taken"] == 2  # 1d6+2 (8) minus the d6 (6)
        assert resource_used("bardic_inspiration") == 1


def test_superior_inspiration_on_initiative(client: TestClient) -> None:
    bard = built("bard", 18)
    res = next(r for r in bard["resources"] if r["source"] == "bardic_inspiration")
    res["used"] = res["max"]
    with client.websocket_connect(WS) as gm:
        setup_with(gm, bard)
        fight(gm)
        assert resource_used("bardic_inspiration") == res["max"] - 2


def test_jack_of_all_trades_lore_skills_and_words_of_creation() -> None:
    bard = Sheet.model_validate(built("bard", 3))
    d = derive(bard.model_dump())
    missing = next(s for s in ("survival", "athletics", "nature") if s not in bard.skills)
    wis_or_str = {"survival": "wis", "athletics": "str", "nature": "int"}[missing]
    assert d["skills"][missing] == d["modifiers"][wis_or_str] + 1  # half of +2
    assert len(bard.build.choices["bard:lore:skills"]) == 3
    assert all(bard.skills.get(s) for s in bard.build.choices["bard:lore:skills"])
    names = {s.name for s in Sheet.model_validate(built("bard", 20)).spells}
    assert {"Power Word Heal", "Power Word Kill"} <= names
