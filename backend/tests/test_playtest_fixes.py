"""Bugs found in the 2026-12-18 campaign playtest (B32-B51)."""

from fastapi.testclient import TestClient

from app.dice import roll as dice_roll
from app.game.chat import roll_to_dict
from app.rules5e import build as b
from app.rules5e import geometry, resolve
from app.rules5e import sheet as sheet5e
from app.rules5e.data import SKILLS
from app.rules5e.sheet import Attack, Sheet
from tests.conftest import FixedDice
from tests.test_actions import act, fighter, gob_hp, goblin, next_card
from tests.test_game import WS, join, recv, token
from tests.test_journal import create_character


def test_expertise_only_in_proficient_skills() -> None:  # B34
    build = b.quick_build("rogue", 1)
    proficient = set(b._skills(build))
    choice = next(c for c in b.choices(build) if c.id == "rogue:expertise:1")
    offered = {o["key"] for o in choice.options}
    others = set(build.choices["rogue:expertise:1"])
    assert offered and offered <= proficient
    assert others <= proficient
    stranger = next(s for s in SKILLS if s not in proficient)
    assert stranger not in offered
    build.choices["rogue:expertise:1"] = [stranger, next(iter(others))]
    assert "rogue:expertise:1" in {e["choice_id"] for e in b.validate(build)}
    assert stranger not in b._skills(build)  # Expertise never grants the proficiency


def test_alert_adds_proficiency_to_initiative() -> None:  # B40
    sheet = b.apply_build(Sheet(), b.quick_build("rogue", 1, background="srd-2024_criminal"))
    assert sheet5e.initiative(sheet) == sheet5e.ability_mod(sheet, "dex") + 2
    plain = b.apply_build(Sheet(), b.quick_build("rogue", 1, background="srd-2024_sage"))
    assert sheet5e.initiative(plain) == sheet5e.ability_mod(plain, "dex")


def test_savage_attacker_keeps_the_higher_damage_roll() -> None:  # B40
    sheet = b.apply_build(Sheet(), b.quick_build("fighter", 1, background="srd-2024_soldier"))
    passives = sheet5e.passive_effects(sheet, "me")
    assert any(e.name == "Savage Attacker" for e in passives)
    damage = iter([1, 8])

    def roller(formula: str) -> dict:
        if "d20" in formula:
            return {"total": 30, "rolls": [{"sides": 20, "results": [19], "kept": [19]}]}
        return {"total": next(damage), "rolls": []}

    sword = Attack(id="s", name="Longsword", damage="1d8", damage_type="slashing", reach=5,
                   tags=["melee", "weapon"])
    at = geometry.Box(35, 35, 70, 70)
    me = resolve.Combatant("me", "Aria", sheet, passives, frozenset(), at)
    gob = resolve.Combatant(
        "gob", "gob", Sheet.model_validate({"kind": "npc", "ac": 10}), [], frozenset(),
        geometry.Box(105, 35, 70, 70),
    )
    r = resolve.attack(me, sword, gob, resolve.Context(roller, 70.0))
    assert r.hit and r.damage[0].total == 8
    assert "Savage Attacker" in r.once
    again = resolve.attack(
        me, sword, gob, resolve.Context(lambda f: roller(f) if "d20" in f else {"total": 3,
                                        "rolls": []}, 70.0, spent=frozenset(r.once))
    )
    assert again.damage[0].total == 3  # once per turn


def test_gm_flip_to_hit_adds_the_on_hit_riders(client: TestClient, dice: FixedDice) -> None:  # B43
    with client.websocket_connect(WS) as gm:
        page = join(gm, "gm", "Master", gm=True)["page_id"]
        hero = fighter()
        hero["features"] = [{
            "id": "sa", "name": "Sneak Attack", "passive": {
                "name": "Sneak Attack", "rounds": None,
                "modifiers": [{"kind": "damage_dice", "dice": "1d6", "once": "turn",
                               "filter": {"rolls": ["attack"]}}]},
        }]  # fmt: skip
        create_character(gm, "hero", name="Aria", sheet=hero)
        create_character(gm, "gob", name="Goblin", sheet=goblin())
        gm.send_json({"type": "obj.create", "objects": [
            {**token(page, "h", represents="hero", name="Aria"), "x": 35},
            {**token(page, "g", represents="gob", name="Goblin 1"), "x": 105},
        ]})  # fmt: skip
        recv(gm, "obj.upsert")
        dice.face = 2
        msg = act(gm, "h", "sword", "g")
        row = msg["roll"]["card"]["rows"][0]
        assert row["outcome"] == "miss" and gob_hp() == 12
        gm.send_json(
            {"type": "combat.override", "card_id": msg["id"], "target_id": "g", "flip": True}
        )
        row = next_card(gm, "chat.update")["roll"]["card"]["rows"][0]
        assert row["outcome"] == "hit"
        assert [d["formula"] for d in row["damage"]][-1] == "1d6"
        assert gob_hp() == 12 - sum(d["total"] for d in row["damage"])


def test_melee_or_ranged_attack_uses_its_range_beyond_reach() -> None:  # B47
    burst = Attack(id="ab", name="Arcane Burst", ability="none", to_hit=6, damage="3d8",
                   damage_type="force", add_modifier=False, reach=5, range_normal=120)
    me = resolve.Combatant("me", "Mage", Sheet.model_validate({"kind": "npc"}), [], frozenset(),
                           geometry.Box(35, 35, 70, 70))
    far = resolve.Combatant("pc", "Lilla", Sheet.model_validate({"kind": "npc", "ac": 10}), [],
                            frozenset(), geometry.Box(35 + 70 * 6, 35, 70, 70))
    assert resolve.out_of_reach(me, burst, far, 70.0) is None
    assert resolve.melee_at(burst, 5) and not resolve.melee_at(burst, 30)
    r = resolve.attack(me, burst, far, resolve.Context(lambda f: roll_to_dict(dice_roll(f)), 70.0))
    assert not r.warnings and "ranged" in r.tags
