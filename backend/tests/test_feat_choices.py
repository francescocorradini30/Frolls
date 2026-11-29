"""Feats' own choices and prerequisites (stage 14a): Magic Initiate and Skilled ask for their
picks as data (`FeatureDef.asks`), feats are offered only when their prerequisite is met."""

from fastapi.testclient import TestClient

from app.rules5e import build as b
from app.rules5e import sheet as sheet5e
from app.rules5e.sheet import Sheet
from tests.conftest import FixedDice
from tests.test_actions import goblin, next_card
from tests.test_class_features import resource_used
from tests.test_game import WS, join, recv, token
from tests.test_journal import create_character

MI = "srd-2024_magic-initiate"


def ids(build) -> dict[str, list[str]]:
    return {c.id: [o["key"] for o in c.options] for c in b.choices(build)}


def initiate_fighter(**picks: list[str]):
    """A level 4 fighter who takes Magic Initiate at the ASI."""
    build = b.quick_build("fighter", 4)
    build.choices["asi:fighter:4"] = [MI]
    for k in [k for k in build.choices if k.startswith("asi:fighter:4:")]:
        del build.choices[k]
    build.choices.update({f"asi:fighter:4:{k}": v for k, v in picks.items()})
    return build


def test_skilled_asks_three_skills() -> None:
    build = b.quick_build("fighter", 1)
    assert build.choices["human:feat"] == ["srd-2024_skilled"]
    picked = build.choices["human:feat:skills"]
    assert len(picked) == 3
    sheet = b.apply_build(Sheet(), build)
    assert all(sheet.skills[s] >= 1 for s in picked)
    assert not b.pending(build) and not b.validate(build)


def test_magic_initiate_spells_wait_for_the_list() -> None:
    build = initiate_fighter()
    choices = ids(build)
    assert choices["asi:fighter:4:list"] == ["Cleric", "Druid", "Wizard"]
    assert choices["asi:fighter:4:casting"] == ["int", "wis", "cha"]
    assert "asi:fighter:4:cantrips" not in choices
    pending = {c["id"] for c in b.pending(build)}
    assert {"asi:fighter:4:list", "asi:fighter:4:casting"} <= pending
    build.choices["asi:fighter:4:list"] = ["Wizard"]
    choices = ids(build)
    assert "srd-2024_fire-bolt" in choices["asi:fighter:4:cantrips"]
    assert "srd-2024_magic-missile" in choices["asi:fighter:4:spell"]
    assert "srd-2024_cure-wounds" not in choices["asi:fighter:4:spell"]


def test_magic_initiate_gives_its_spells_and_a_free_casting() -> None:
    build = initiate_fighter(
        list=["Wizard"], casting=["int"], cantrips=["srd-2024_fire-bolt", "srd-2024_light"],
        spell=["srd-2024_magic-missile"],
    )  # fmt: skip
    assert not b.validate(build)
    sheet = b.apply_build(Sheet(), build)
    spells = {s.name: s for s in sheet.spells if s.source == MI}
    assert set(spells) == {"Fire Bolt", "Light", "Magic Missile"}
    assert all(s.casting_ability == "int" and s.always_prepared for s in spells.values())
    card = next(f for f in sheet.features if f.name == "Magic Initiate: Magic Missile")
    assert card.use is not None and card.use.kind == "spell"
    assert card.use.spell == spells["Magic Missile"].id
    res = next(r for r in sheet.resources if r.id == card.resource_id)
    assert (res.max, res.reset) == (1, "long")
    # Not a class pick: the spells are not added twice as hand-picked ones.
    assert len([s for s in sheet.spells if s.name == "Fire Bolt"]) == 1
    # A spell not on the list is not an option.
    build.choices["asi:fighter:4:spell"] = ["srd-2024_cure-wounds"]
    assert any(e["choice_id"] == "asi:fighter:4:spell" for e in b.validate(build))


def test_background_feat_option_sets_the_list() -> None:
    build = b.quick_build("fighter", 1, background="srd-2024_acolyte")
    choices = ids(build)
    assert "background:list" not in choices
    assert "srd-2024_guidance" in choices["background:cantrips"]
    assert "srd-2024_fire-bolt" not in choices["background:cantrips"]
    sheet = b.apply_build(Sheet(), build)
    assert len([s for s in sheet.spells if s.source == MI]) == 3


def test_magic_initiate_twice_needs_another_list() -> None:
    build = b.quick_build("fighter", 4, background="srd-2024_acolyte")
    build.choices["asi:fighter:4"] = [MI]
    build.choices["asi:fighter:4:list"] = ["Cleric"]
    errors = b.validate(build)
    assert {"choice_id": "asi:fighter:4:list",
            "message": "a different spell list each time"} in errors  # fmt: skip
    build.choices["asi:fighter:4:list"] = ["Druid"]
    assert not [e for e in b.validate(build) if e["choice_id"] == "asi:fighter:4:list"]


def test_feat_prerequisites() -> None:
    build = b.quick_build("wizard", 4)
    asi = next(c for c in b.choices(build) if c.id == "asi:wizard:4")
    names = {o["name"] for o in asi.options}
    # Wizard array: Str 8, Dex 13 + background: Grappler needs 13 in one of them.
    assert ("Grappler" in names) == (b._scores_at(build, 4)["dex"] >= 13)
    build.base_scores.str = 8
    build.base_scores.dex = 8
    asi = next(c for c in b.choices(build) if c.id == "asi:wizard:4")
    assert "Grappler" not in {o["name"] for o in asi.options}
    build.base_scores.str = 13
    asi = next(c for c in b.choices(build) if c.id == "asi:wizard:4")
    assert "Grappler" in {o["name"] for o in asi.options}
    # Boon of Spell Recall needs Spellcasting.
    boons = {c.id: [o["name"] for o in c.options] for c in b.choices(b.quick_build("fighter", 19))}
    assert "Boon of Spell Recall" not in boons["fighter:boon"]
    boons = {c.id: [o["name"] for o in c.options] for c in b.choices(b.quick_build("wizard", 19))}
    assert "Boon of Spell Recall" in boons["wizard:boon"]


def test_feat_spell_uses_the_feats_ability() -> None:
    from app.game.server.actions import _own_casting

    build = initiate_fighter(
        list=["Wizard"], casting=["cha"], cantrips=["srd-2024_fire-bolt", "srd-2024_light"],
        spell=["srd-2024_magic-missile"],
    )  # fmt: skip
    sheet = b.apply_build(Sheet(), build)
    sheet.abilities.cha = 16
    bolt = next(s for s in sheet.spells if s.name == "Fire Bolt")
    own = _own_casting(sheet, bolt)
    assert own.spellcasting.ability == "cha"
    assert sheet5e.spell_attack(own) == 3 + sheet5e.proficiency(own)


def test_free_casting_from_the_feat(client: TestClient, dice: FixedDice) -> None:
    build = initiate_fighter(
        list=["Wizard"], casting=["int"], cantrips=["srd-2024_fire-bolt", "srd-2024_light"],
        spell=["srd-2024_magic-missile"],
    )  # fmt: skip
    sheet = b.apply_build(Sheet(), build)
    card = next(f for f in sheet.features if f.name == "Magic Initiate: Magic Missile")
    with client.websocket_connect(WS) as gm:
        page = join(gm, "gm", "Master", gm=True)["page_id"]
        create_character(gm, "pc", name="Hero", sheet=sheet.model_dump())
        create_character(gm, "gob", name="Goblin", sheet=goblin())
        gm.send_json(
            {"type": "obj.create",
             "objects": [{**token(page, "b", represents="pc", name="Hero"), "x": 35},
                         {**token(page, "g", represents="gob", name="Goblin 1"), "x": 105}]}
        )  # fmt: skip
        recv(gm, "obj.upsert")
        act = {"type": "combat.act", "actor_id": "b",
               "action": {"kind": "feature", "id": card.id}, "targets": [{"id": "g"}]}  # fmt: skip
        gm.send_json(act)
        msg = next_card(gm)
        assert "Magic Missile" in str(msg["roll"]["card"])
        assert resource_used("feat:asi:fighter:4:magic-missile") == 1
        gm.send_json(act)
        assert "no uses of" in recv(gm, "error")["detail"]
