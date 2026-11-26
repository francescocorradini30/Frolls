"""Spell audit (rules depth stage 10): every spell of an audited level is classified, every
automated one is cast in a fixed scene and does what its check says, and every SRD spell
can be cast without an error."""

import copy
import importlib
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import compendium
from app.game.server import server
from app.rules5e import damage as damage5e
from app.rules5e import effects as effects5e
from app.rules5e import inventory as inventory5e
from app.rules5e import modifiers as mods5e
from app.rules5e.describe import spell as describe_spell
from app.rules5e.sheet import Sheet, SpellDef
from tests.conftest import FixedDice
from tests.test_actions import next_card
from tests.test_class_features import (
    attack_with,
    axe,
    big,
    built,
    cast_on_hit,
    effect_names,
    fight,
    gob_hp,
    setup_with,
)
from tests.test_class_features_5c import with_spell
from tests.test_game import WS, recv, token
from tests.test_hp_game import pc
from tests.test_inventory import item
from tests.test_journal import create_character

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from srd_spells import AUDITED_LEVELS, SPELL_AUDIT  # noqa: E402

# What each automated spell does in the scene of `cast`: a level 5 caster ("b", x 35)
# next to a goblin with 200 HP ("g", x 105), dice all showing 10. "hurt": the goblin loses
# hit points; "on": effects on the goblin (name prefix); "self": effects on the caster;
# "status": statuses left on the goblin; "save": the goblin makes a save; "heal" / "temp":
# cast on the wounded caster, it regains hit points / gets temporary ones; "smite": cast
# from a greataxe hit on the goblin; "cure": statuses the goblin has before, gone after;
# "elsewhere": the test that checks it.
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
    # Level 1
    "Animal Friendship": {"on": ["Animal Friendship"]},
    "Bane": {"on": ["Bane"]},
    "Bless": {"on": ["Bless"]},
    "Burning Hands": {"hurt": True},
    "Charm Person": {"on": ["Charm Person"]},
    "Chromatic Orb": {"hurt": True},
    "Color Spray": {"on": ["Color Spray"]},
    "Command": {"save": True},
    "Cure Wounds": {"heal": True},
    "Dissonant Whispers": {"hurt": True},
    "Divine Favor": {"self": ["Divine Favor"]},
    "Divine Smite": {"smite": True},
    "Ensnaring Strike": {"smite": True, "on": ["Ensnaring Strike"]},
    "Entangle": {"on": ["Entangle"]},
    "Faerie Fire": {"on": ["Faerie Fire"]},
    "False Life": {"temp": True},
    "Fog Cloud": {"self": ["Fog Cloud"]},
    "Grease": {"status": ["prone"]},
    "Guiding Bolt": {"hurt": True, "on": ["Guiding Bolt"]},
    "Healing Word": {"heal": True},
    "Hellish Rebuke": {"elsewhere": "test_reactions.test_hellish_rebuke_answers_damage"},
    "Heroism": {"on": ["Heroism"]},
    "Hex": {"on": ["Hex"]},
    "Hideous Laughter": {"on": ["Hideous Laughter"], "status": ["prone"]},
    "Hunter's Mark": {"on": ["Hunter's Mark"]},
    "Ice Knife": {"hurt": True},
    "Inflict Wounds": {"hurt": True},
    "Longstrider": {"on": ["Longstrider"]},
    "Mage Armor": {"on": ["Mage Armor"]},
    "Magic Missile": {"hurt": True},
    "Protection from Evil and Good": {"on": ["Protection from Evil and Good"]},
    "Ray of Sickness": {"hurt": True, "on": ["Ray of Sickness"]},
    "Sanctuary": {"on": ["Sanctuary"]},
    "Searing Smite": {"smite": True, "on": ["Searing Smite"]},
    "Shield": {"elsewhere": "test_reactions.test_shield_turns_a_hit_into_a_miss"},
    "Shield of Faith": {"on": ["Shield of Faith"]},
    "Sleep": {"on": ["Sleep"]},
    "Thunderwave": {"hurt": True},
    # Level 2
    "Acid Arrow": {"hurt": True, "on": ["Acid Arrow"]},
    "Barkskin": {"on": ["Barkskin"]},
    "Blindness/Deafness": {"on": ["Blindness/Deafness ("]},
    "Blur": {"self": ["Blur"]},
    "Calm Emotions": {"save": True},
    "Darkness": {"self": ["Darkness"]},
    "Enhance Ability": {"on": ["Enhance Ability ("]},
    "Enlarge/Reduce": {"save": True},
    "Enthrall": {"on": ["Enthrall"]},
    "Flame Blade": {"hurt": True},
    "Flaming Sphere": {"self": ["Flaming Sphere"]},
    "Gust of Wind": {"save": True},
    "Heat Metal": {"hurt": True},
    "Hold Person": {"on": ["Hold Person"]},
    "Invisibility": {"on": ["Invisibility"]},
    "Lesser Restoration": {"cure": ["poisoned"]},
    "Levitate": {"save": True},
    "Magic Weapon": {"on": ["Magic Weapon (+1)"]},
    "Mind Spike": {"hurt": True},
    "Moonbeam": {"hurt": True},
    "Pass without Trace": {"self": ["Pass without Trace"]},
    "Phantasmal Force": {"save": True},
    "Prayer of Healing": {"heal": True},
    "Protection from Poison": {"on": ["Protection from Poison"], "cure": ["poisoned"]},
    "Ray of Enfeeblement": {"on": ["Ray of Enfeeblement"]},
    "Scorching Ray": {"hurt": True},
    "Shatter": {"hurt": True},
    "Shining Smite": {"smite": True, "on": ["Shining Smite"]},
    "Silence": {"self": ["Silence"]},
    "Spike Growth": {"self": ["Spike Growth"]},
    "Spiritual Weapon": {"hurt": True},
    "Suggestion": {"on": ["Suggestion"]},
    "Warding Bond": {"on": ["Warding Bond"]},
    "Web": {"self": ["Web"]},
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
    if "elsewhere" in check:
        module, test = check["elsewhere"].split(".")
        assert callable(getattr(importlib.import_module(f"tests.{module}"), test, None))
        return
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
        if caster_class(entry) == "warlock" and level:
            level = 3  # Pact Magic: every slot is level 3 at level 5
        if check.get("heal") or check.get("temp"):
            server.characters["pc"].sheet["hp"]["current"] = 5
            card = cast(gm, name, level, targets=["b"])["roll"]["card"]
            sheet = Sheet.model_validate(server.characters["pc"].sheet)
            assert sheet.hp.current > 5 if check.get("heal") else sheet.hp.temp > 0, card
            return
        if check.get("cure"):
            server.objects["g"].props["statuses"] = list(check["cure"])
        if check.get("smite"):
            msg = attack_with(gm, axe())
            card = cast_on_hit(gm, msg, name, level or 1)
        else:
            card = cast(gm, name, level)["roll"]["card"]
        for status in check.get("cure", []):
            assert status not in (server.objects["g"].props.get("statuses") or []), card
        if check.get("save"):
            assert card["rows"][0].get("outcome") in ("failed", "saved"), card
        for status in check.get("status", []):
            assert status in (server.objects["g"].props.get("statuses") or [])
        if check.get("hurt"):
            assert gob_hp() < hp, f"{name}: {card}"
        for prefix in check.get("on", []):
            assert any(n.startswith(prefix) for n in effect_names("g")), effect_names("g")
        for prefix in check.get("self", []):
            assert any(n.startswith(prefix) for n in effect_names("b")), effect_names("b")
        if SpellDef.model_validate(entry["spell"]).by_hand and not check.get("smite"):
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


# --- What the level 1 blocks do -----------------------------------------------------------


def spell_effect(name: str, **levels: int) -> effects5e.Effect:
    spell = SpellDef.model_validate(compendium.get("spell", spell_key(name))["spell"])
    defn = spell.effects[0].effect
    return effects5e.instantiate(defn, "b", True, 15, effects5e.values_of(defn, levels))


def test_mage_armor_sets_the_base_ac_without_armor() -> None:
    armor = [spell_effect("Mage Armor")]
    sheet = Sheet.model_validate({"abilities": {"dex": 16}})
    assert inventory5e.bare(sheet) == (3, 0)
    assert effects5e.armor_class(13, armor, inventory5e.bare(sheet)) == 16
    # A shield still adds; with body armor nothing changes.
    shielded = Sheet.model_validate(
        {"abilities": {"dex": 16}, "inventory": [item("srd-2024_shield", "s", equipped=True)]}
    )
    assert effects5e.armor_class(15, armor, inventory5e.bare(shielded)) == 18
    mail = Sheet.model_validate(
        {"abilities": {"dex": 16}, "inventory": [item("srd-2024_chain-mail", "m", equipped=True)]}
    )
    assert inventory5e.bare(mail) is None
    assert effects5e.armor_class(16, armor, inventory5e.bare(mail)) == 16
    # Better unarmored AC (Unarmored Defense) stays.
    assert effects5e.armor_class(17, armor, (3, 0)) == 17


def test_protection_from_evil_and_good_only_against_its_creature_types() -> None:
    ward = effects5e.sourced([spell_effect("Protection from Evil and Good")])
    undead = mods5e.Roll("attack", other_type="undead")
    assert mods5e.against_mods(ward, undead).dis
    assert not mods5e.against_mods(ward, mods5e.Roll("attack", other_type="humanoid")).dis
    assert not mods5e.against_mods(ward, mods5e.Roll("attack")).dis


def test_protection_from_evil_and_good_in_an_attack(client: TestClient, dice: FixedDice) -> None:
    undead = big(creature_type="Undead")
    with client.websocket_connect(WS) as gm:
        sheet = with_spell(built("cleric", 5), spell_key("Protection from Evil and Good"))
        setup_with(gm, sheet, undead)
        cast(gm, "Protection from Evil and Good", 1, targets=["b"])
        attack = attack_with(gm, "scim", actor="g", target="b")["roll"]["card"]
        assert "Protection from Evil and Good" in str(attack.get("reasons"))


def test_heroism_gives_the_spellcasting_modifier_each_turn() -> None:
    effect = spell_effect("Heroism", spell=4)
    assert effect.triggers[0].temp == "4"
    assert "frightened" in [t for m in effect.modifiers for t in m.types]


def test_guiding_bolt_gives_advantage_to_the_next_attack(
    client: TestClient, dice: FixedDice
) -> None:
    with client.websocket_connect(WS) as gm:
        setup_with(gm, with_spell(built("cleric", 5), spell_key("Guiding Bolt")), big())
        cast(gm, "Guiding Bolt", 1)
        assert "Guiding Bolt" in effect_names("g")
        attack = attack_with(gm, axe())["roll"]["card"]
        assert "Guiding Bolt" in str(attack.get("reasons"))
        assert "Guiding Bolt" not in effect_names("g")


# --- What the level 2 blocks do -----------------------------------------------------------


def test_invisibility_ends_after_the_bearer_attacks(client: TestClient, dice: FixedDice) -> None:
    with client.websocket_connect(WS) as gm:
        setup_with(gm, with_spell(built("wizard", 5), spell_key("Invisibility")), big())
        cast(gm, "Invisibility", 2, targets=["b"])
        assert "Invisibility" in effect_names("b")
        card = attack_with(gm, axe())["roll"]["card"]
        assert "Invisibility ends" in str(card["rows"][0]["notes"])
        assert "Invisibility" not in effect_names("b")


def test_suggestion_ends_when_the_casters_side_hurts_the_target(
    client: TestClient, dice: FixedDice
) -> None:
    with client.websocket_connect(WS) as gm:
        setup_with(gm, with_spell(built("wizard", 5), spell_key("Suggestion")), big())
        dice.face = 1  # the goblin fails its save
        cast(gm, "Suggestion", 2)
        assert "Suggestion" in effect_names("g")
        dice.face = 15
        attack_with(gm, axe())
        assert "Suggestion" not in effect_names("g")


def test_scorching_ray_strikes_one_creature_with_every_ray(
    client: TestClient, dice: FixedDice
) -> None:
    with client.websocket_connect(WS) as gm:
        setup_with(gm, with_spell(built("wizard", 5), spell_key("Scorching Ray")), big())
        rows = cast(gm, "Scorching Ray", 3)["roll"]["card"]["rows"]
        assert [r["token_id"] for r in rows] == ["g"] * 4  # three rays, one more at level 3


def test_lesser_restoration_ends_one_condition(client: TestClient, dice: FixedDice) -> None:
    with client.websocket_connect(WS) as gm:
        setup_with(gm, with_spell(built("cleric", 5), spell_key("Lesser Restoration")), big())
        server.objects["g"].props["statuses"] = ["poisoned", "blinded"]
        cast(gm, "Lesser Restoration", 2)
        assert server.objects["g"].props.get("statuses") == ["poisoned"]


def test_blindness_deafness_gives_the_chosen_condition() -> None:
    entry = compendium.get("spell", spell_key("Blindness/Deafness"))
    spell = SpellDef.model_validate(entry["spell"])
    effect = effects5e.instantiate(spell.effects[0].effect, "b", False, 15, choice="deafened")
    assert effect.name == "Blindness/Deafness (Deafened)"
    assert effects5e.conditions([effect]) == {"deafened"}
    assert effect.triggers[0].save is not None and effect.triggers[0].save.dc == 15


def test_magic_weapon_and_acid_arrow_scale_with_the_slot() -> None:
    weapon = spell_effect("Magic Weapon", slot=3)
    assert weapon.name == "Magic Weapon (+2)"
    assert {m.value for m in weapon.modifiers} == {2}
    assert spell_effect("Magic Weapon", slot=6).name == "Magic Weapon (+3)"
    assert spell_effect("Acid Arrow", slot=4).triggers[0].damage == "4d4"


def test_pass_without_trace_reaches_allies_nearby(client: TestClient, dice: FixedDice) -> None:
    with client.websocket_connect(WS) as gm:
        sheet = with_spell(built("druid", 5), spell_key("Pass without Trace"))
        setup_with(gm, sheet, big(), ally=True)
        server.objects["b"].props["disposition"] = "party"
        cast(gm, "Pass without Trace", 2, targets=[])
        assert "Pass without Trace" in [e.name for e in server._modded(server.objects["a"])]
        assert "Pass without Trace" not in [e.name for e in server._modded(server.objects["g"])]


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
