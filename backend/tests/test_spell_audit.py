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

# What each automated spell does in the scene of `cast`: a caster ("b", x 35; level 5, or
# high enough for the spell's level)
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
    "Aid": {"on": ["Aid"]},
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
    # Level 3
    "Beacon of Hope": {"on": ["Beacon of Hope"]},
    "Bestow Curse": {"on": ["Bestow Curse ("]},
    "Call Lightning": {"hurt": True},
    "Conjure Animals": {"self": ["Conjure Animals"]},
    "Counterspell": {"elsewhere": "test_reactions_7b.test_counterspell_undoes_the_spell"},
    "Dispel Magic": {"elsewhere": "test_spell_audit.test_dispel_magic_ends_spells"},
    "Fear": {"on": ["Fear"]},
    "Fireball": {"hurt": True},
    "Fly": {"on": ["Fly"]},
    "Gaseous Form": {"on": ["Gaseous Form"]},
    "Haste": {"on": ["Haste"]},
    "Hypnotic Pattern": {"on": ["Hypnotic Pattern"]},
    "Lightning Bolt": {"hurt": True},
    "Mass Healing Word": {"heal": True},
    "Protection from Energy": {"on": ["Protection from Energy ("]},
    "Remove Curse": {"elsewhere": "test_spell_audit.test_remove_curse_ends_curses"},
    "Revivify": {"elsewhere": "test_spell_audit.test_revivify_brings_back_the_dead"},
    "Sleet Storm": {"self": ["Sleet Storm"]},
    "Slow": {"on": ["Slow"]},
    "Spirit Guardians": {"self": ["Spirit Guardians"]},
    "Stinking Cloud": {"self": ["Stinking Cloud"]},
    "Vampiric Touch": {"hurt": True},
    "Wind Wall": {"hurt": True},
    # Level 4
    "Aura of Life": {"self": ["Aura of Life"]},
    "Banishment": {"on": ["Banishment"]},
    "Black Tentacles": {"self": ["Black Tentacles"]},
    "Blight": {"hurt": True},
    "Charm Monster": {"on": ["Charm Monster"]},
    "Compulsion": {"on": ["Compulsion"]},
    "Confusion": {"on": ["Confusion"]},
    "Conjure Minor Elementals": {"self": ["Conjure Minor Elementals ("]},
    "Conjure Woodland Beings": {"self": ["Conjure Woodland Beings"]},
    "Death Ward": {"elsewhere": "test_spell_audit.test_death_ward_keeps_the_target_up"},
    "Dominate Beast": {"on": ["Dominate Beast"]},
    "Faithful Hound": {"self": ["Faithful Hound"]},
    "Fire Shield": {"elsewhere": "test_spell_audit.test_fire_shield_burns_melee_attackers"},
    "Freedom of Movement": {"on": ["Freedom of Movement"]},
    "Greater Invisibility": {"on": ["Greater Invisibility"]},
    "Guardian of Faith": {"self": ["Guardian of Faith"]},
    "Ice Storm": {"hurt": True},
    "Phantasmal Killer": {"hurt": True, "on": ["Phantasmal Killer"]},
    "Polymorph": {"on": ["Polymorph"]},
    "Resilient Sphere": {"on": ["Resilient Sphere"]},
    "Stoneskin": {"on": ["Stoneskin"]},
    "Vitriolic Sphere": {"hurt": True, "on": ["Vitriolic Sphere"]},
    "Wall of Fire": {"hurt": True, "self": ["Wall of Fire"]},
    # Level 5
    "Arcane Hand": {"hurt": True},
    "Cloudkill": {"hurt": True, "self": ["Cloudkill"]},
    "Cone of Cold": {"hurt": True},
    "Conjure Elemental": {"self": ["Conjure Elemental"]},
    "Contagion": {"hurt": True, "on": ["Contagion ("]},
    "Dispel Evil and Good": {"self": ["Dispel Evil and Good"]},
    "Dominate Person": {"on": ["Dominate Person"]},
    "Flame Strike": {"hurt": True},
    "Geas": {"on": ["Geas"]},
    "Greater Restoration": {"cure": ["charmed"]},
    "Hold Monster": {"on": ["Hold Monster"]},
    "Insect Plague": {"hurt": True, "self": ["Insect Plague"]},
    "Mass Cure Wounds": {"heal": True},
    "Mislead": {"self": ["Mislead"]},
    "Modify Memory": {"on": ["Modify Memory"]},
    "Raise Dead": {"elsewhere": "test_spell_audit.test_raise_dead_penalty_wanes_with_long_rests"},
    "Telekinesis": {"on": ["Telekinesis"]},
    # Level 6
    "Blade Barrier": {"hurt": True, "self": ["Blade Barrier"]},
    "Chain Lightning": {"hurt": True},
    "Circle of Death": {"hurt": True},
    "Conjure Fey": {"hurt": True, "on": ["Conjure Fey"]},
    "Disintegrate": {"hurt": True},
    "Eyebite": {"on": ["Eyebite ("]},
    "Flesh to Stone": {"on": ["Flesh to Stone"]},
    "Freezing Sphere": {"hurt": True},
    "Harm": {"hurt": True},
    "Heal": {"heal": True},
    "Heroes' Feast": {"on": ["Heroes' Feast"]},
    "Irresistible Dance": {"on": ["Irresistible Dance"]},
    "Mass Suggestion": {"on": ["Mass Suggestion"]},
    "Sunbeam": {"hurt": True, "on": ["Sunbeam"]},
    "Wall of Ice": {"hurt": True},
    "Wall of Thorns": {"hurt": True, "self": ["Wall of Thorns"]},
    "Wind Walk": {"on": ["Wind Walk"]},
    # Level 7
    "Arcane Sword": {"hurt": True},
    "Conjure Celestial": {"hurt": True, "self": ["Conjure Celestial"]},
    "Delayed Blast Fireball": {"hurt": True},
    "Divine Word": {"elsewhere": "test_spell_audit.test_divine_word_by_hit_points"},
    "Finger of Death": {"hurt": True},
    "Fire Storm": {"hurt": True},
    "Regenerate": {"heal": True},
    "Resurrection": {"elsewhere": "test_spell_audit.test_resurrection_restores_every_hit_point"},
    # Level 8
    "Befuddlement": {"hurt": True, "on": ["Befuddlement"]},
    "Dominate Monster": {"on": ["Dominate Monster"]},
    "Earthquake": {"status": ["prone"], "self": ["Earthquake"]},
    "Holy Aura": {"self": ["Holy Aura"]},
    "Incendiary Cloud": {"hurt": True, "self": ["Incendiary Cloud"]},
    "Mind Blank": {"on": ["Mind Blank"]},
    "Power Word Stun": {"on": ["Power Word Stun (slowed)"]},
    "Sunburst": {"hurt": True, "on": ["Sunburst"]},
    # Level 9
    "Foresight": {"on": ["Foresight"]},
    "Mass Heal": {"cure": ["blinded"]},
    "Meteor Swarm": {"hurt": True},
    "Power Word Heal": {"heal": True},
    "Power Word Kill": {"hurt": True},
    "Storm of Vengeance": {"hurt": True, "on": ["Storm of Vengeance"]},
    "True Polymorph": {"on": ["True Polymorph"]},
    "True Resurrection": {
        "elsewhere": "test_spell_audit.test_resurrection_restores_every_hit_point"
    },
    "Weird": {"hurt": True, "on": ["Weird"]},
}
SPELLS = sorted(compendium.entries("spell").values(), key=lambda s: (s["level"], s["name"]))


def audited() -> list[dict]:
    return [s for s in SPELLS if s["level"] in AUDITED_LEVELS]


def caster_class(entry: dict) -> str:
    """The spell's first class; above level 5 not a warlock (Mystic Arcanum, no slots)."""
    classes = [c for c in entry["classes"] if entry["level"] <= 5 or c != "Warlock"]
    return (classes or ["Wizard"])[0].lower()


def caster_level(entry: dict) -> int:
    """Level 5, or the first level with slots of the spell's level."""
    return max(5, 2 * entry["level"] - 1)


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
        sheet = built(caster_class(entry), caster_level(entry))
        setup_with(gm, with_spell(sheet, entry["key"]), big())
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
            level = max(level, 3)  # Pact Magic: every slot is level 3 at level 5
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


# --- What the level 3 blocks do -----------------------------------------------------------


def test_dispel_magic_ends_spells(client: TestClient, dice: FixedDice) -> None:
    with client.websocket_connect(WS) as gm:
        sheet = with_spell(built("wizard", 5), spell_key("Dispel Magic"))
        sheet = with_spell(sheet, spell_key("Slow"))
        setup_with(gm, sheet, big())
        dice.face = 1  # the goblin fails its save against Slow
        cast(gm, "Slow", 3)
        assert "Slow" in effect_names("g") and server.objects["b"].props.get("concentrating")
        level5 = effects5e.Effect(name="Old ward", spell_level=5)
        server.objects["g"].props["effects"] = [
            *server.objects["g"].props["effects"], level5.model_dump()
        ]
        dice.face = 10  # 10 + 3 < DC 15: the level 5 spell stays
        row = cast(gm, "Dispel Magic", 3)["roll"]["card"]["rows"][0]
        assert effect_names("g") == ["Old ward"], row
        assert not server.objects["b"].props.get("concentrating")  # Slow ended at its source
        assert "Old ward" in str(row["notes"]) and "DC 15" in str(row["notes"])
        server.characters["pc"].sheet["spellcasting"]["slots"]["3"]["used"] = 0
        dice.face = 15  # 15 + 3 >= DC 15: it ends too
        cast(gm, "Dispel Magic", 3)
        assert effect_names("g") == []


def test_remove_curse_ends_curses(client: TestClient, dice: FixedDice) -> None:
    with client.websocket_connect(WS) as gm:
        sheet = with_spell(built("cleric", 5), spell_key("Remove Curse"))
        sheet = with_spell(sheet, spell_key("Bestow Curse"))
        sheet = with_spell(sheet, spell_key("Bless"))
        setup_with(gm, sheet, big())
        dice.face = 1
        cast(gm, "Bestow Curse", 3)
        assert any(n.startswith("Bestow Curse (") for n in effect_names("g"))
        cast(gm, "Remove Curse", 3)
        # Kept by concentration: the caster stops concentrating, the curse is gone.
        assert effect_names("g") == [] and not server.objects["b"].props.get("concentrating")
        cast(gm, "Bless", 1)
        curse = effects5e.Effect(name="Old curse", curse=True)
        server.objects["g"].props["effects"].append(curse.model_dump())
        server.characters["pc"].sheet["spellcasting"]["slots"]["3"]["used"] = 0
        cast(gm, "Remove Curse", 3)
        assert effect_names("g") == ["Bless"]


def test_revivify_brings_back_the_dead(client: TestClient, dice: FixedDice) -> None:
    with client.websocket_connect(WS) as gm:
        setup_with(gm, with_spell(built("cleric", 5), spell_key("Revivify")), big())
        g = server.objects["g"]
        g.props.update(statuses=["dead"], bar1={**g.props["bar1"], "value": 0})
        row = cast(gm, "Revivify", 3)["roll"]["card"]["rows"][0]
        assert gob_hp() == 1 and "dead" not in (g.props.get("statuses") or []), row
        row = cast(gm, "Revivify", 3)["roll"]["card"]["rows"][0]
        assert "not dead" in str(row["notes"]) and gob_hp() == 1


def test_vampiric_touch_heals_the_caster(client: TestClient, dice: FixedDice) -> None:
    with client.websocket_connect(WS) as gm:
        setup_with(gm, with_spell(built("wizard", 5), spell_key("Vampiric Touch")), big())
        server.characters["pc"].sheet["hp"]["current"] = 5
        hp = gob_hp()
        rows = cast(gm, "Vampiric Touch", 3)["roll"]["card"]["rows"]
        taken = hp - gob_hp()
        assert taken > 0 and rows[-1]["token_id"] == "b" and rows[-1]["healed"] == taken // 2
        assert Sheet.model_validate(server.characters["pc"].sheet).hp.current == 5 + taken // 2


def test_hypnotic_pattern_ends_on_any_damage(client: TestClient, dice: FixedDice) -> None:
    with client.websocket_connect(WS) as gm:
        setup_with(gm, with_spell(built("wizard", 5), spell_key("Hypnotic Pattern")), big())
        dice.face = 1
        cast(gm, "Hypnotic Pattern", 3)
        assert {"charmed", "incapacitated"} <= set(server.objects["g"].props["statuses"])
        dice.face = 15
        attack_with(gm, axe())
        assert "Hypnotic Pattern" not in effect_names("g")


def test_haste_leaves_lethargy_when_it_ends(client: TestClient, dice: FixedDice) -> None:
    with client.websocket_connect(WS) as gm:
        setup_with(gm, with_spell(built("wizard", 5), spell_key("Haste")), big())
        cast(gm, "Haste", 3)
        assert "Haste" in effect_names("g")
        gm.send_json({"type": "effect.end_concentration", "token_id": "b"})
        for _ in range(20):
            recv(gm, "chat")
            if "Lethargy" in effect_names("g"):
                break
        assert effect_names("g") == ["Lethargy"]
        assert "incapacitated" in server.objects["g"].props["statuses"]


def test_beacon_of_hope_maximizes_healing_and_helps_death_saves() -> None:
    beacon = effects5e.sourced([spell_effect("Beacon of Hope")])
    heal = mods5e.Roll("heal")
    assert mods5e.heal_max(beacon, heal, against=True) == "Beacon of Hope"
    assert mods5e.heal_max(beacon, heal) is None
    assert mods5e.roll_mods(beacon, mods5e.Roll("save", death=True)).adv
    assert mods5e.roll_mods(beacon, mods5e.Roll("save", "wis")).adv
    assert not mods5e.roll_mods(beacon, mods5e.Roll("save", "dex")).adv


def test_beacon_of_hope_on_a_heal(client: TestClient, dice: FixedDice) -> None:
    with client.websocket_connect(WS) as gm:
        sheet = with_spell(built("cleric", 5), spell_key("Beacon of Hope"))
        setup_with(gm, with_spell(sheet, spell_key("Cure Wounds")), big())
        cast(gm, "Beacon of Hope", 3, targets=["b"])
        server.characters["pc"].sheet["hp"]["current"] = 1
        dice.face = 1
        row = cast(gm, "Cure Wounds", 1, targets=["b"])["roll"]["card"]["rows"][0]
        mod = row["healed"] - 16  # 2d8 at their maximum + the spellcasting modifier
        assert mod >= 0 and "Beacon of Hope" in str(row["notes"])


def test_bless_counts_on_death_saves() -> None:
    from app.rules5e import damage as d5

    down = d5.Health(0, 20, pc=True)
    assert "success" in str(d5.death_save(down, 8, 11).notes)
    assert d5.death_save(down, 1, 12).health.failures == 2


# --- What the level 4 and 5 blocks do -----------------------------------------------------


def test_death_ward_keeps_the_target_up(client: TestClient, dice: FixedDice) -> None:
    with client.websocket_connect(WS) as gm:
        setup_with(gm, with_spell(built("cleric", 7), spell_key("Death Ward")), big(5))
        cast(gm, "Death Ward", 4)
        assert "Death Ward" in effect_names("g")
        row = attack_with(gm, axe())["roll"]["card"]["rows"][0]
        assert gob_hp() == 1 and "Death Ward" in str(row["notes"]), row
        assert "Death Ward" not in effect_names("g")
        assert "dead" not in (server.objects["g"].props.get("statuses") or [])
        attack_with(gm, axe())
        assert gob_hp() == 0  # once only


def test_fire_shield_burns_melee_attackers(client: TestClient, dice: FixedDice) -> None:
    with client.websocket_connect(WS) as gm:
        setup_with(gm, with_spell(built("wizard", 7), spell_key("Fire Shield")), big())
        cast(gm, "Fire Shield", 4, targets=[], choice="cold")
        effect = server._effects(server.objects["b"])[0]
        assert effect.name == "Fire Shield (cold)"
        assert [(m.kind, m.types) for m in effect.modifiers] == [
            ("resist", ["cold"]), ("thorns", ["fire"])
        ]
        hp = gob_hp()
        dice.face = 15
        row = attack_with(gm, "scim", actor="g", target="b")["roll"]["card"]["rows"][0]
        assert gob_hp() == hp - 16 and "Fire Shield" in str(row["notes"]), row
        # From farther away, no flames.
        server.objects["g"].x = 400
        hp = gob_hp()
        attack_with(gm, "scim", actor="g", target="b")
        assert gob_hp() == hp


def test_dominate_person_repeats_the_save_when_hurt(client: TestClient, dice: FixedDice) -> None:
    with client.websocket_connect(WS) as gm:
        setup_with(gm, with_spell(built("wizard", 9), spell_key("Dominate Person")), big())
        dice.face = 1
        cast(gm, "Dominate Person", 5)
        assert "Dominate Person" in effect_names("g")
        dice.face = 20
        row = attack_with(gm, axe())["roll"]["card"]["rows"][0]
        assert "Dominate Person" not in effect_names("g")
        assert "Dominate Person" in str(row["notes"]), row


def test_raise_dead_penalty_wanes_with_long_rests(client: TestClient, dice: FixedDice) -> None:
    with client.websocket_connect(WS) as gm:
        setup_with(gm, with_spell(built("cleric", 9), spell_key("Raise Dead")), big())
        g = server.objects["g"]
        g.props.update(statuses=["dead"], bar1={**g.props["bar1"], "value": 0})
        cast(gm, "Raise Dead", 5)
        assert gob_hp() == 1 and "Raise Dead" in effect_names("g")
        # On a character, each Long Rest takes 1 off the −4; at 0 it ends.
        b = server.objects["b"]
        b.props["effects"] = [spell_effect("Raise Dead").model_dump()]
        values = []
        for _ in range(4):
            gm.send_json({"type": "sheet.rest", "character_id": "pc", "kind": "long"})
            recv(gm, "chat")
            effects = server._effects(server.objects["b"])
            values.append(effects[0].modifiers[0].value if effects else 0)
        assert values == [-3, -2, -1, 0] and effect_names("b") == []


def test_flame_strike_deals_both_types_higher() -> None:
    spell = SpellDef.model_validate(compendium.get("spell", spell_key("Flame Strike"))["spell"])
    assert spell.extra_damage[0].formula_at(spell.level, 7) == "5d6+1d6+1d6"
    assert spell.extra_damage[0].formula_at(spell.level, 5) == "5d6"


def test_phantasmal_killer_scales_its_repeated_damage() -> None:
    assert spell_effect("Phantasmal Killer", slot=6).triggers[0].damage == "6d10"


# --- What the level 6 to 9 blocks do ------------------------------------------------------


def test_power_word_kill_by_hit_points(client: TestClient, dice: FixedDice) -> None:
    with client.websocket_connect(WS) as gm:
        setup_with(gm, with_spell(built("wizard", 17), spell_key("Power Word Kill")), big(100))
        row = cast(gm, "Power Word Kill", 9)["roll"]["card"]["rows"][0]
        assert "dead" in server.objects["g"].props["statuses"], row
        assert gob_hp() == 0 and "damage" not in row and "100" in str(row["notes"])


def test_power_word_stun_by_hit_points(client: TestClient, dice: FixedDice) -> None:
    with client.websocket_connect(WS) as gm:
        setup_with(gm, with_spell(built("wizard", 15), spell_key("Power Word Stun")), big(150))
        cast(gm, "Power Word Stun", 8)
        assert effect_names("g") == ["Power Word Stun"]
        assert "stunned" in server.objects["g"].props["statuses"]
        effect = server._effects(server.objects["g"])[0]
        assert effect.triggers[0].save is not None and effect.triggers[0].end_on_save


def test_divine_word_by_hit_points(client: TestClient, dice: FixedDice) -> None:
    with client.websocket_connect(WS) as gm:
        setup_with(gm, with_spell(built("cleric", 13), spell_key("Divine Word")), big(25))
        dice.face = 1  # the goblin fails its save
        row = cast(gm, "Divine Word", 7)["roll"]["card"]["rows"][0]
        assert row["outcome"] == "failed"
        assert {"blinded", "deafened", "stunned"} <= set(server.objects["g"].props["statuses"])
        server.objects["g"].props.update(effects=[], statuses=[])
        server.objects["g"].props["bar1"]["value"] = 20
        server.characters["pc"].sheet["spellcasting"]["slots"]["7"]["used"] = 0
        cast(gm, "Divine Word", 7)
        assert "dead" in server.objects["g"].props["statuses"]
        # A success: nothing.
        server.objects["g"].props.update(effects=[], statuses=[])
        server.objects["g"].props["bar1"]["value"] = 20
        server.characters["pc"].sheet["spellcasting"]["slots"]["7"]["used"] = 0
        dice.face = 20
        cast(gm, "Divine Word", 7)
        assert not server.objects["g"].props.get("statuses")


def test_disintegrate_kills_a_character_at_0(client: TestClient, dice: FixedDice) -> None:
    with client.websocket_connect(WS) as gm:
        setup_with(gm, with_spell(built("wizard", 11), spell_key("Disintegrate")), big())
        server.characters["pc"].sheet["hp"]["current"] = 30
        dice.face = 1
        row = cast(gm, "Disintegrate", 6, targets=["b"])["roll"]["card"]["rows"][0]
        statuses = server.objects["b"].props.get("statuses") or []
        assert "dead" in statuses and "unconscious" not in statuses, row
        assert "Disintegrate" in str(row["notes"])


def test_flesh_to_stone_slows_on_a_success(client: TestClient, dice: FixedDice) -> None:
    with client.websocket_connect(WS) as gm:
        setup_with(gm, with_spell(built("wizard", 11), spell_key("Flesh to Stone")), big())
        dice.face = 20
        cast(gm, "Flesh to Stone", 6)
        assert effect_names("g") == ["Flesh to Stone (slowed)"]
        assert "restrained" not in (server.objects["g"].props.get("statuses") or [])


def test_resurrection_restores_every_hit_point(client: TestClient, dice: FixedDice) -> None:
    with client.websocket_connect(WS) as gm:
        sheet = with_spell(built("cleric", 17), spell_key("Resurrection"))
        setup_with(gm, with_spell(sheet, spell_key("True Resurrection")), big())
        g = server.objects["g"]
        for name, level in (("Resurrection", 7), ("True Resurrection", 9)):
            g.props.update(statuses=["dead"], effects=[], bar1={**g.props["bar1"], "value": 0})
            cast(gm, name, level)
            assert gob_hp() == 200 and "dead" not in (g.props.get("statuses") or [])
        assert effect_names("g") == []  # True Resurrection: no penalty
        g.props.update(statuses=["dead"], bar1={**g.props["bar1"], "value": 0})
        server.characters["pc"].sheet["spellcasting"]["slots"]["7"]["used"] = 0
        cast(gm, "Resurrection", 7)
        assert effect_names("g") == ["Resurrection"]


def test_power_word_heal_restores_everything(client: TestClient, dice: FixedDice) -> None:
    with client.websocket_connect(WS) as gm:
        setup_with(gm, with_spell(built("bard", 17), spell_key("Power Word Heal")), big())
        server.objects["g"].props["bar1"]["value"] = 3
        server.objects["g"].props["statuses"] = ["stunned", "prone"]
        cast(gm, "Power Word Heal", 9)
        assert gob_hp() == 200 and server.objects["g"].props["statuses"] == ["prone"]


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
