"""Martial class features (stage 18a): Sneak Attack dice traded for Cunning Strikes, one
Open Hand effect per hit, features that need Rage, d20 floors, Hunter's options."""

import pytest
from fastapi.testclient import TestClient

from app.game.server import server
from app.rules5e import build as build5e
from app.rules5e import rolls as rolls5e
from app.rules5e.sheet import Sheet
from tests.conftest import FixedDice
from tests.test_actions import next_card
from tests.test_class_features import (
    attack_with,
    big,
    built,
    effect_names,
    feature,
    fight,
    gob_hp,
    hp_of,
    next_turn,
    option_on,
    resource_used,
    setup_with,
    use,
)
from tests.test_game import WS, recv, token
from tests.test_inventory import item


def made(cls: str, level: int, weapon: str = "greataxe", **choices: list[str]) -> dict:
    qb = build5e.quick_build(f"srd-2024_{cls}", level)
    qb.choices |= {f"{cls}:{k}": v for k, v in choices.items()}
    sheet = Sheet(inventory=[item(f"srd-2024_{weapon}", "wpn", equipped=True)])
    return build5e.apply_build(sheet, qb).model_dump()


def names(row: dict) -> list[str]:
    return [o["name"] for o in row.get("options") or []]


def statuses(token_id: str = "g") -> list[str]:
    return server.objects[token_id].props.get("statuses") or []


def dice_roll(values: list[int], sides: int, bonus: int = 0) -> dict:
    text = "+".join(str(v) for v in values)
    return {
        "expression": f"{len(values)}d{sides}", "total": sum(values) + bonus,
        "breakdown": f"({text})" + (f"+{bonus}" if bonus else ""),
        "terms": [{"notation": f"{len(values)}d{sides}", "sides": sides, "total": sum(values),
                   "dice": [{"value": v, "kept": True} for v in values]}],
    }  # fmt: skip


def test_drop_dice() -> None:
    out, formula = rolls5e.drop_dice(dice_roll([5, 3, 1], 6), 1)
    assert (out["total"], formula, out["breakdown"]) == (8, "2d6", "(5+3)")
    # A critical hit: each die given up takes its double along, or its maximum.
    out, formula = rolls5e.drop_dice(dice_roll([5, 3, 1, 6], 6), 1, True)
    assert (out["total"], formula) == (8, "2d6")
    out, formula = rolls5e.drop_dice(dice_roll([5, 3], 6, 12), 1, True, "max")
    assert (out["total"], formula, out["breakdown"]) == (11, "1d6+6", "(5)+6")
    out, formula = rolls5e.drop_dice(dice_roll([4], 6), 1)
    assert (out["total"], formula) == (0, "")
    assert rolls5e.drop_dice(dice_roll([4], 6), 2) is None


def test_raise_d20() -> None:
    roll = dice_roll([4], 20, 5)
    assert rolls5e.raise_d20(roll, 10) and (roll["total"], roll["breakdown"]) == (15, "(10)+5")
    assert not rolls5e.raise_d20(roll, 10)


def test_cunning_strike_trades_dice(client: TestClient, dice: FixedDice) -> None:
    rogue = made("rogue", 5, "rapier")
    with client.websocket_connect(WS) as gm:
        setup_with(gm, rogue, goblin_sheet=big(), ally=True)
        fight(gm)
        dice.face = 12  # hits, not critically; every d6 shows 6; saves 12 or so
        msg = attack_with(gm, "wpn")
        row = msg["roll"]["card"]["rows"][0]
        assert row["damage"][-1]["formula"] == "3d6" and row["damage"][-1]["total"] == 18
        assert "Cunning Strike: Trip (1d6)" in names(row)
        hp = gob_hp()
        dice.face = 1  # the goblin fails its save
        row = option_on(gm, msg, "g", "Cunning Strike: Trip (1d6)")
        assert row["damage"][-1]["formula"] == "2d6" and row["damage"][-1]["total"] == 12
        assert gob_hp() == hp + 6 and "prone" in statuses()
        # One Cunning Strike per hit at level 5.
        assert not any("Cunning" in n for n in names(row))


def test_cunning_strike_after_the_gm_turns_a_miss_into_a_hit(
    client: TestClient, dice: FixedDice
) -> None:
    rogue = made("rogue", 5, "rapier")
    with client.websocket_connect(WS) as gm:
        setup_with(gm, rogue, goblin_sheet=big(ac=25), ally=True)
        fight(gm)
        dice.face = 6
        msg = attack_with(gm, "wpn")
        assert msg["roll"]["card"]["rows"][0]["outcome"] == "miss"
        gm.send_json({"type": "combat.override", "card_id": msg["id"], "target_id": "g",
                      "flip": True})  # fmt: skip
        msg = recv(gm, "chat.update")["message"]
        assert "Cunning Strike: Trip (1d6)" in names(msg["roll"]["card"]["rows"][0])
        dice.face = 1
        row = option_on(gm, msg, "g", "Cunning Strike: Trip (1d6)")
        assert row["damage"][-1]["formula"] == "2d6"


def test_two_cunning_strikes_from_level_11(client: TestClient, dice: FixedDice) -> None:
    rogue = made("rogue", 11, "rapier")
    with client.websocket_connect(WS) as gm:
        setup_with(gm, rogue, goblin_sheet=big(), ally=True)
        fight(gm)
        dice.face = 12
        msg = attack_with(gm, "wpn")
        dice.face = 1
        row = option_on(gm, msg, "g", "Cunning Strike: Poison (1d6)")
        assert "poisoned" in statuses() and "Cunning Strike: Trip (1d6)" in names(row)
        msg["roll"]["card"]["rows"][0] = row
        row = option_on(gm, msg, "g", "Cunning Strike: Trip (1d6)")
        assert row["damage"][-1]["formula"] == "4d6"
        # The second one deals the damage again and keeps what the first gave.
        assert {"poisoned", "prone"} <= set(statuses())
        assert not any("Cunning" in n for n in names(row))


def test_withdraw_gives_half_the_speed(client: TestClient, dice: FixedDice) -> None:
    rogue = made("rogue", 5, "rapier")
    with client.websocket_connect(WS) as gm:
        setup_with(gm, rogue, goblin_sheet=big(), ally=True)
        fight(gm)
        speed = server._speed(server.objects["b"])
        dice.face = 12
        option_on(gm, attack_with(gm, "wpn"), "g", "Cunning Strike: Withdraw (1d6)")
        assert server._speed(server.objects["b"]) == speed + speed // 10 * 5
        assert server._slips_away(server.objects["b"])
        next_turn(gm)
        assert not server._slips_away(server.objects["b"])


def test_steady_aim(client: TestClient, dice: FixedDice) -> None:
    rogue = made("rogue", 3, "rapier")
    with client.websocket_connect(WS) as gm:
        setup_with(gm, rogue, goblin_sheet=big())
        fight(gm)
        use(gm, "b", feature(rogue, "Steady Aim").id)
        assert server._speed(server.objects["b"]) == 0
        dice.face = 12
        card = attack_with(gm, "wpn")["roll"]["card"]
        assert any("Steady Aim" in r for r in card["reasons"])
        assert "+2d6 damage: Sneak Attack" in card["reasons"]
        assert effect_names("b") == ["Steadied"]
        next_turn(gm)
        assert effect_names("b") == []
        next_turn(gm)
        # Once it has moved, no more.
        gm.send_json({"type": "obj.update", "patches": [{"id": "b", "y": 175}]})
        recv(gm, "obj.upsert")
        gm.send_json({"type": "combat.act", "actor_id": "b",
                      "action": {"kind": "feature",
                                 "id": feature(rogue, "Steady Aim").id}})  # fmt: skip
        assert "before moving" in recv(gm, "error")["detail"]


def test_reliable_talent(client: TestClient, dice: FixedDice) -> None:
    rogue = made("rogue", 7, "rapier")
    with client.websocket_connect(WS) as gm:
        setup_with(gm, rogue)
        dice.face = 2
        known = next(iter(rogue["skills"]))
        unknown = next(s for s in ("arcana", "nature", "medicine") if s not in rogue["skills"])
        bonus = {s: Sheet.model_validate(rogue).skills.get(s) for s in (known, unknown)}
        assert bonus[known] and not bonus[unknown]
        obj = server.objects["b"]
        high = server._roll_test(obj, "skill", known, None)[2]
        low = server._roll_test(obj, "skill", unknown, None)[2]
        assert high["terms"][0]["total"] == 10 and low["terms"][0]["total"] == 2


def test_save_proficiencies_from_features() -> None:
    assert made("rogue", 14)["save_proficiencies"] == ["dex", "int"]
    assert set(made("rogue", 15)["save_proficiencies"]) == {"dex", "int", "wis", "cha"}
    assert len(made("monk", 14)["save_proficiencies"]) == 6


def test_elusive(client: TestClient, dice: FixedDice) -> None:
    with client.websocket_connect(WS) as gm:
        setup_with(gm, made("rogue", 18, "rapier"), goblin_sheet=big())
        card = attack_with(gm, "scim", "advantage", "g", "b")["roll"]["card"]
        assert any("no Advantage: Elusive" in r for r in card["reasons"])
        row = card["rows"][0]
        assert row["natural"] == 10


def test_open_hand_one_effect_per_flurry_hit(client: TestClient, dice: FixedDice) -> None:
    monk = built("monk", 3)
    strike = next(a["id"] for a in monk["attacks"] if "unarmed" in a["tags"])
    with client.websocket_connect(WS) as gm:
        setup_with(gm, monk, goblin_sheet=big(ac=8))
        dice.face = 12
        plain = attack_with(gm, strike)["roll"]["card"]["rows"][0]
        assert not any("Open Hand" in n for n in names(plain))
        gm.send_json({"type": "combat.act", "actor_id": "b", "targets": [{"id": "g"}],
                      "action": {"kind": "feature",
                                 "id": feature(monk, "Flurry of Blows").id}})  # fmt: skip
        msg = next_card(gm)
        rows = msg["roll"]["card"]["rows"]
        assert len(rows) == 2 and "Open Hand: Push" in names(rows[0])
        dice.face = 1
        x = server.objects["g"].x
        row = option_on(gm, msg, "g", "Open Hand: Push")
        assert server.objects["g"].x == x + 3 * 70
        assert not any("Open Hand" in n for n in names(row))


def test_uncanny_metabolism_and_heightened_focus(client: TestClient, dice: FixedDice) -> None:
    monk = built("monk", 10)
    for r in monk["resources"]:
        if r["source"] == "focus_points":
            r["used"] = 6
    monk["hp"]["current"] = 5
    with client.websocket_connect(WS) as gm:
        setup_with(gm, monk, goblin_sheet=big())
        dice.face = 4
        use(gm, "b", feature(monk, "Uncanny Metabolism").id)
        assert resource_used("focus_points") == 0 and resource_used("uncanny_metabolism") == 1
        assert hp_of() == 5 + 4 + 10
        use(gm, "b", feature(monk, "Patient Defense").id)
        assert Sheet.model_validate(server.characters["pc"].sheet).hp.temp == 8
        card = use(gm, "b", feature(monk, "Flurry of Blows").id)
        assert len(card["rows"]) == 3


def test_self_restoration(client: TestClient) -> None:
    with client.websocket_connect(WS) as gm:
        setup_with(gm, built("monk", 10))
        fight(gm)
        gm.send_json({"type": "obj.update", "patches": [
            {"id": "b", "props": {"statuses": ["frightened", "poisoned"]}}]})  # fmt: skip
        recv(gm, "obj.upsert")
        next_turn(gm)
        assert statuses("b") == ["poisoned"]


def test_frenzy_and_mindless_rage_need_the_rage(client: TestClient, dice: FixedDice) -> None:
    barbarian = made("barbarian", 6)
    with client.websocket_connect(WS) as gm:
        setup_with(gm, barbarian, goblin_sheet=big())
        fight(gm)
        gm.send_json({"type": "obj.update", "patches": [
            {"id": "b", "props": {"statuses": ["frightened"]}}]})  # fmt: skip
        recv(gm, "obj.upsert")
        use(gm, "b", feature(barbarian, "Reckless Attack").id)
        dice.face = 12
        card = attack_with(gm, "wpn")["roll"]["card"]
        assert not any("Frenzy" in r for r in card["reasons"])
        use(gm, "b", feature(barbarian, "Rage").id)
        assert "frightened" not in statuses("b")
        card = attack_with(gm, "wpn")["roll"]["card"]
        assert "+2d6 damage: Frenzy" in card["reasons"]


def test_retaliation(client: TestClient, dice: FixedDice) -> None:
    barbarian = made("barbarian", 10)
    with client.websocket_connect(WS) as gm:
        setup_with(gm, barbarian, goblin_sheet=big())
        dice.face = 12
        msg = attack_with(gm, "scim", "normal", "g", "b")
        hp = gob_hp()
        row = msg["roll"]["card"]["rows"][0]
        option = next(o for o in row["options"] if o["name"] == "Retaliation")
        gm.send_json({"type": "combat.option", "card_id": msg["id"], "target_id": "b",
                      "feature_id": option["id"], "row": 0})  # fmt: skip
        card = next_card(gm)["roll"]["card"]
        assert card["action"] == "Retaliation" and card["rows"][0]["token_id"] == "g"
        assert gob_hp() < hp


def test_initiative_advantage(client: TestClient) -> None:
    with client.websocket_connect(WS) as gm:
        setup_with(gm, made("barbarian", 7))
        roll = server._initiative_roll(server.objects["b"])
        assert roll["terms"][0]["notation"] == "2d20kh1"
        roll = server._initiative_roll(server.objects["g"])
        assert roll["terms"][0]["notation"] == "1d20"


def test_studied_attacks_on_a_miss(client: TestClient, dice: FixedDice) -> None:
    with client.websocket_connect(WS) as gm:
        setup_with(gm, made("fighter", 13), goblin_sheet=big(ac=25))
        dice.face = 2
        attack_with(gm, "wpn")
        assert effect_names("g") == ["Studied"]
        card = attack_with(gm, "wpn")["roll"]["card"]
        assert any("Studied" in r for r in card["reasons"])


def test_sacred_weapon_and_one_aura_of_protection(client: TestClient, dice: FixedDice) -> None:
    paladin = made("paladin", 6, "longsword")
    with client.websocket_connect(WS) as gm:
        setup_with(gm, paladin, goblin_sheet=big())
        page = server.objects["b"].page_id
        dice.face = 8
        plain = attack_with(gm, "wpn")["roll"]["card"]["rows"][0]["total"]
        use(gm, "b", feature(paladin, "Sacred Weapon").id)
        cha = max(1, (Sheet.model_validate(paladin).abilities.cha - 10) // 2)
        assert attack_with(gm, "wpn")["roll"]["card"]["rows"][0]["total"] == plain + cha
        # A second paladin next to the first: its aura doesn't add up.
        gm.send_json({"type": "obj.create", "objects": [
            {**token(page, "b2", represents="pc", name="Twin", disposition="party"), "x": 35,
             "y": 105}]})  # fmt: skip
        recv(gm, "obj.upsert")
        auras = [e for e in server._modded(server.objects["b"]) if e.name == "Aura of Protection"]
        assert len(auras) == 1


@pytest.mark.parametrize("hurt", [False, True])
def test_colossus_slayer(client: TestClient, dice: FixedDice, hurt: bool) -> None:
    ranger = made("ranger", 3, "longsword", prey=["srd-2024_ranger_colossus-slayer"])
    with client.websocket_connect(WS) as gm:
        setup_with(gm, ranger, goblin_sheet=big())
        if hurt:
            gm.send_json({"type": "obj.update", "patches": [
                {"id": "g", "props": {"bar1": {"value": 150, "max": 200}}}]})  # fmt: skip
            recv(gm, "obj.upsert")
        dice.face = 12
        card = attack_with(gm, "wpn")["roll"]["card"]
        assert ("+1d8 damage: Colossus Slayer" in card["reasons"]) == hurt


@pytest.mark.parametrize("face", [2, 12])
def test_horde_breaker_after_a_hit_or_a_miss(
    client: TestClient, dice: FixedDice, face: int
) -> None:
    ranger = made("ranger", 3, "longsword", prey=["srd-2024_ranger_horde-breaker"])
    with client.websocket_connect(WS) as gm:
        setup_with(gm, ranger, goblin_sheet=big(ac=15))
        page = server.objects["b"].page_id
        gm.send_json({"type": "obj.create", "objects": [
            {**token(page, "g2", represents="gob", name="Goblin 2"), "x": 105,
             "y": 105}]})  # fmt: skip
        recv(gm, "obj.upsert")
        fight(gm)
        dice.face = face
        msg = attack_with(gm, "wpn")
        row = msg["roll"]["card"]["rows"][0]
        assert (row["outcome"] == "hit") == (face == 12)
        option = next(o for o in row["options"] if o["name"] == "Horde Breaker → Goblin 2")
        dice.face = 12
        gm.send_json({"type": "combat.option", "card_id": msg["id"], "target_id": "g",
                      "feature_id": option["id"], "row": 0})  # fmt: skip
        second = next_card(gm)["roll"]["card"]["rows"][0]
        # The whole damage, modifier included.
        assert second["token_id"] == "g2" and "+" in second["damage"][0]["formula"]
        again = attack_with(gm, "wpn")["roll"]["card"]["rows"][0]
        assert not any("Horde" in n for n in names(again))


def test_defensive_tactics(client: TestClient, dice: FixedDice) -> None:
    ranger = made("ranger", 7, "longsword", tactics=["srd-2024_ranger_multiattack-defense"])
    with client.websocket_connect(WS) as gm:
        setup_with(gm, ranger, goblin_sheet=big())
        dice.face = 15
        assert not attack_with(gm, "scim", "normal", "g", "b")["roll"]["card"]["reasons"]
        card = attack_with(gm, "scim", "normal", "g", "b")["roll"]["card"]
        assert any("Multiattack Defense" in r for r in card["reasons"])


def test_escape_the_horde(client: TestClient, dice: FixedDice) -> None:
    ranger = made("ranger", 7, "longsword", tactics=["srd-2024_ranger_escape-the-horde"])
    with client.websocket_connect(WS) as gm:
        setup_with(gm, ranger, goblin_sheet=big())
        assert not attack_with(gm, "scim", "normal", "g", "b")["roll"]["card"]["reasons"]
        gm.send_json({"type": "combat.act", "actor_id": "g", "targets": [{"id": "b"}],
                      "action": {"kind": "attack", "id": "scim"}, "reaction": True})  # fmt: skip
        card = next_card(gm)["roll"]["card"]
        assert any("Escape the Horde" in r for r in card["reasons"])


def test_relentless_and_precise_hunter(client: TestClient, dice: FixedDice) -> None:
    ranger = made("ranger", 17, "longsword")
    with client.websocket_connect(WS) as gm:
        setup_with(gm, ranger, goblin_sheet=big())
        gm.send_json({"type": "combat.act", "actor_id": "b", "targets": [{"id": "g"}],
                      "action": {"kind": "feature",
                                 "id": feature(ranger, "Favored Enemy").id}})  # fmt: skip
        next_card(gm)
        assert effect_names("g") == ["Hunter's Mark"]
        card = attack_with(gm, "wpn")["roll"]["card"]
        assert any("advantage" in r and "Hunter's Mark" in r for r in card["reasons"])
        dice.face = 1  # a failed save would end the concentration
        assert server._steady(server.objects["b"]) == "Relentless Hunter"
