"""Spell audit (rules depth stage 10): every spell of an audited level is classified, every
automated one is cast in a fixed scene and does what its check says, and every SRD spell
can be cast without an error."""

import copy
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import compendium
from app.game.server import server
from app.rules5e import damage as damage5e
from app.rules5e import effects as effects5e
from app.rules5e.describe import spell as describe_spell
from app.rules5e.sheet import Sheet, SpellDef
from tests.conftest import FixedDice
from tests.test_actions import next_card
from tests.test_class_features import (
    attack_with,
    axe,
    big,
    built,
    effect_names,
    fight,
    gob_hp,
    setup_with,
)
from tests.test_class_features_5c import with_spell
from tests.test_game import WS, recv, token
from tests.test_hp_game import pc
from tests.test_journal import create_character

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from srd_spells import AUDITED_LEVELS, SPELL_AUDIT  # noqa: E402

# What each automated spell does in the scene of `cast`: a level 5 caster ("b", x 35)
# next to a goblin with 200 HP ("g", x 105), dice all showing 10. "hurt": the goblin loses
# hit points; "on": effects on the goblin (name prefix); "self": effects on the caster.
CHECKS: dict[str, dict] = {
    "Acid Splash": {"hurt": True},
    "Chill Touch": {"hurt": True, "on": ["Chill Touch"]},
    "Eldritch Blast": {"hurt": True},
    "Fire Bolt": {"hurt": True},
    "Guidance": {"on": ["Guidance ("]},
    "Poison Spray": {"hurt": True},
    "Produce Flame": {"hurt": True},
    "Ray of Frost": {"hurt": True, "on": ["Ray of Frost"]},
    "Resistance": {"on": ["Resistance ("]},
    "Sacred Flame": {"hurt": True},
    "Shocking Grasp": {"hurt": True, "on": ["Shocking Grasp"]},
    "Sorcerous Burst": {"hurt": True},
    "Spare the Dying": {"stable": True},
    "Starry Wisp": {"hurt": True, "on": ["Starry Wisp"]},
    "Vicious Mockery": {"hurt": True, "on": ["Vicious Mockery"]},
}
SPELLS = sorted(compendium.entries("spell").values(), key=lambda s: (s["level"], s["name"]))


def audited() -> list[dict]:
    return [s for s in SPELLS if s["level"] in AUDITED_LEVELS]


def caster_class(entry: dict) -> str:
    return (entry["classes"] or ["Wizard"])[0].lower()


def test_every_audited_spell_is_classified() -> None:
    for entry in audited():
        spell = SpellDef.model_validate(entry["spell"])
        assert spell.automation, f"{entry['name']} is not classified"
        if spell.automation in ("partial", "manual"):
            assert spell.by_hand, f"{entry['name']}: say what is left to the GM"
        if spell.automation in ("full", "partial"):
            assert entry["name"] in CHECKS, f"{entry['name']}: add a check"
    assert set(SPELL_AUDIT) <= {s["name"] for s in SPELLS}
    # The compendium is the audit applied (scripts/apply_spell_audit.py).
    by_name = {s["name"]: s["spell"] for s in SPELLS}
    for name, fix in SPELL_AUDIT.items():
        assert {k: by_name[name].get(k) for k in fix} == fix, f"{name}: run apply_spell_audit"


def test_audited_spells_read_well() -> None:
    for entry in audited():
        lines = describe_spell(SpellDef.model_validate(entry["spell"]))
        assert lines, entry["name"]


def cast(gm, name: str, slot: int | None = None, targets=("g",), **extra) -> dict:
    sheet = Sheet.model_validate(server.characters["pc"].sheet)
    spell = next(s for s in sheet.spells if s.name == name)
    msg = {"type": "combat.act", "actor_id": "b",
           "action": {"kind": "spell", "id": spell.id, "slot": slot},
           "targets": [{"id": t} for t in targets], **extra}  # fmt: skip
    if spell.area is not None:
        msg["point"] = {"x": 105, "y": 35}
    gm.send_json(msg)
    return next_card(gm)


def spell_key(name: str) -> str:
    return next(s["key"] for s in SPELLS if s["name"] == name)


@pytest.mark.parametrize("name", sorted(CHECKS))
def test_automated_spell(client: TestClient, dice: FixedDice, name: str) -> None:
    check = CHECKS[name]
    entry = next(s for s in SPELLS if s["name"] == name)
    with client.websocket_connect(WS) as gm:
        setup_with(gm, with_spell(built(caster_class(entry), 5), entry["key"]), big())
        if check.get("stable"):
            create_character(gm, "pc2", name="Bree", sheet=pc(0))
            page = server.objects["b"].page_id
            bree = {**token(page, "d", represents="pc2", name="Bree"), "x": 105, "y": 105}
            gm.send_json({"type": "obj.create", "objects": [bree]})
            recv(gm, "obj.upsert")
            card = cast(gm, name, targets=["d"])["roll"]["card"]
            assert server.characters["pc2"].sheet["death_saves"]["successes"] == 3
            assert "stable" in str(card["rows"][0]["notes"])
            return
        hp = gob_hp()
        level = entry["level"] or None
        card = cast(gm, name, level)["roll"]["card"]
        if check.get("hurt"):
            assert gob_hp() < hp, f"{name}: {card}"
        for prefix in check.get("on", []):
            assert any(n.startswith(prefix) for n in effect_names("g")), effect_names("g")
        for prefix in check.get("self", []):
            assert any(n.startswith(prefix) for n in effect_names("b")), effect_names("b")
        if SpellDef.model_validate(entry["spell"]).by_hand:
            assert card["by_hand"]


# --- What the cantrip blocks do -----------------------------------------------------------


def test_chill_touch_stops_healing(client: TestClient, dice: FixedDice) -> None:
    with client.websocket_connect(WS) as gm:
        setup_with(gm, with_spell(built("wizard", 5), spell_key("Chill Touch")), big())
        cast(gm, "Chill Touch")
        hp = gob_hp()
        health, defenses = server._health(server.objects["g"])
        out = damage5e.apply(health, "healing", 10, None, defenses)
        assert out.health.current == hp and "Chill Touch" in str(out.notes)


def test_vicious_mockery_is_spent_by_the_next_attack(client: TestClient, dice: FixedDice) -> None:
    with client.websocket_connect(WS) as gm:
        setup_with(gm, with_spell(built("bard", 5), spell_key("Vicious Mockery")), big())
        card = cast(gm, "Vicious Mockery")["roll"]["card"]
        assert "save" in card and card["rows"][0]["outcome"] == "failed"
        attack = attack_with(gm, "scim", actor="g", target="b")["roll"]["card"]
        assert "Vicious Mockery" in str(attack.get("reasons"))
        assert "Vicious Mockery" not in effect_names("g")


def test_resistance_reduces_the_chosen_type_once_per_turn(
    client: TestClient, dice: FixedDice
) -> None:
    with client.websocket_connect(WS) as gm:
        setup_with(gm, with_spell(built("cleric", 5), spell_key("Resistance")), big())
        fight(gm)
        cast(gm, "Resistance", choice="slashing")
        assert "Resistance (slashing)" in effect_names("g")
        hits = []
        for _ in range(2):
            hp = gob_hp()
            row = attack_with(gm, axe())["roll"]["card"]["rows"][0]
            hits.append((hp - gob_hp(), str(row.get("notes"))))
        assert "Resistance" in hits[0][1] and "Resistance" not in hits[1][1]
        assert hits[0][0] == hits[1][0] - 4


def test_shocking_grasp_stops_opportunity_attacks(client: TestClient, dice: FixedDice) -> None:
    with client.websocket_connect(WS) as gm:
        setup_with(gm, with_spell(built("wizard", 5), spell_key("Shocking Grasp")), big())
        cast(gm, "Shocking Grasp")
        assert server._cant(server.objects["g"], "opportunity") == "Shocking Grasp"


def test_sorcerous_burst_deals_the_chosen_type(client: TestClient, dice: FixedDice) -> None:
    with client.websocket_connect(WS) as gm:
        setup_with(gm, with_spell(built("sorcerer", 5), spell_key("Sorcerous Burst")), big())
        dice.face = 7  # hits, and no d8 explodes
        row = cast(gm, "Sorcerous Burst", retype="cold")["roll"]["card"]["rows"][0]
        assert row["damage"][0]["type"] == "cold"
        row = cast(gm, "Sorcerous Burst", retype="radiant")["roll"]["card"]["rows"][0]
        assert row["damage"][0]["type"] == "acid"  # not offered: the first one


def test_guidance_adds_to_the_chosen_skill() -> None:
    entry = compendium.get("spell", spell_key("Guidance"))
    spell = SpellDef.model_validate(entry["spell"])
    effect = effects5e.instantiate(spell.effects[0].effect, "b", True, None, choice="stealth")
    assert effect.name == "Guidance (Stealth)"
    assert effect.modifiers[0].filter.skills == ["stealth"]


# --- Every spell casts --------------------------------------------------------------------


CLEARED = ("effects", "statuses", "concentrating", "npc")


def test_every_srd_spell_casts(client: TestClient, dice: FixedDice) -> None:
    """Each spell, alone on a level 17 wizard's sheet, cast at the goblin: a card, no error."""
    failures: list[str] = []
    with client.websocket_connect(WS) as gm:
        base = built("wizard", 17)
        setup_with(gm, base, big(5000))
        character = server.characters["pc"]
        for entry in SPELLS:
            spell = SpellDef.model_validate(entry["spell"])
            if spell.on:
                continue  # cast from a combat card (smites, reactions)
            sheet = copy.deepcopy(base)
            sheet["spells"] = []
            character.sheet = with_spell(sheet, entry["key"], caster_class(entry))
            for obj in (server.objects["b"], server.objects["g"]):
                obj.props = {k: v for k, v in obj.props.items() if k not in CLEARED}
            targets = () if spell.range_ft == 0 else ("g",)
            try:
                cast(gm, spell.name, spell.level or None, targets=targets)
            except AssertionError as e:
                failures.append(f"{spell.name}: {e}")
    assert not failures, "\n".join(failures)
