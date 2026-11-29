"""Stage 13d (B08, B09): the game's own subclasses, species, backgrounds and feats, used by the
wizard, the level up and the built sheets like the SRD ones."""

from fastapi.testclient import TestClient

from app.game.server import server
from app.rules5e import build as build5e
from app.rules5e import defs, origins
from app.rules5e.sheet import Build, ClassLevel, Sheet
from tests.test_characters_game import quick
from tests.test_game import WS, join, recv
from tests.test_rules_editor import get, save

SUBCLASS = {
    "class_name": "fighter",
    "text": "Knights sworn to the storm.",
    "features": [
        {"level": 3, "feature": {"name": "Storm Strike", "text": "Lightning on your blade.",
                                 "uses": 2, "uses_reset": "short"}},
        {"level": 7, "feature": {"name": "Thunder Step", "text": "Later."}},
    ],
    "spells": [{"level": 3, "spells": ["srd-2024_thunderwave"]}],
}  # fmt: skip
SPECIES = {
    "sizes": ["small", "medium"],
    "speed": 35,
    "traits": [{"name": "Keen Nose", "text": "You smell danger."}],
    "spells": [{"level": 1, "spells": ["srd-2024_light"]}],
}
BACKGROUND = {
    "abilities": ["str", "con", "wis"],
    "feat": "hb-feat",
    "skills": ["survival", "athletics"],
    "tool": "Herbalism Kit",
    "equipment": [{"item": "srd-2024_rope", "qty": 1}, {"item": "Lucky stone", "qty": 1}],
    "gold_with_pack": 10,
    "gold_instead": 40,
}
FEAT = {
    "category": "origin",
    "text": "You never get lost.",
    "ability_increase": {"amount": 1, "abilities": ["wis"], "max": 20},
}


def game_defs() -> defs.Defs:
    found, inline = origins.collect(
        [
            ("subclass", "hb-sub", "Storm Knight", origins.validated("subclass", SUBCLASS)),
            ("species", "hb-sp", "Foxfolk", origins.validated("species", SPECIES)),
            ("background", "hb-bg", "Wanderer", origins.validated("background", BACKGROUND)),
            ("feat", "hb-feat", "Pathfinder", origins.validated("feat", FEAT)),
        ]
    )
    return defs.Defs(features=inline, origins=found)


def wanderer(level: int = 3) -> Build:
    b = build5e.quick_build("fighter", level, species="hb-sp", background="hb-bg")
    b.classes[0].subclass = "hb-sub"
    b.bg_increase = {"str": 2, "con": 1}
    return b


def test_homebrew_origins_in_the_choices_and_the_built_sheet() -> None:
    with defs.using(game_defs()):
        build = wanderer()
        subclass = next(c for c in build5e.choices(build) if c.id == "fighter:subclass")
        assert [o["key"] for o in subclass.options][-1] == "hb-sub"
        assert build5e.validate(build) == []
        sheet = build5e.apply_build(Sheet(), build)
        assert sheet.species == "Foxfolk" and sheet.background == "Wanderer"
        assert sheet.speed == 35
        assert sheet.skills.get("survival") == 1 and sheet.skills.get("athletics") == 1
        names = {f.name: f for f in sheet.features}
        assert "Storm Strike" in names and "Thunder Step" not in names
        assert names["Storm Strike"].text == "Lightning on your blade."
        assert names["Keen Nose"].source == "species" and "Pathfinder" in names
        # The feat's ability increase is a choice of its own (only Wisdom here).
        inc = next(c for c in build5e.choices(build) if c.id == "background:ability")
        assert [o["key"] for o in inc.options] == ["wis"]
        assert {s.ref for s in sheet.spells} >= {"srd-2024_thunderwave", "srd-2024_light"}
        # The storm strike has its own uses (2, back at a short rest).
        own = next(r for r in sheet.resources if r.name == "Storm Strike")
        assert own.max == 2 and own.reset == "short"


def test_homebrew_feats_in_the_feat_choices() -> None:
    with defs.using(game_defs()):
        build = build5e.quick_build("fighter", 4, species="srd-2024_human")
        human = next(c for c in build5e.choices(build) if c.id == "human:feat")
        assert "hb-feat" in [o["key"] for o in human.options]
        asi = next(c for c in build5e.choices(build) if c.id.startswith("asi:"))
        assert "hb-feat" in [o["key"] for o in asi.options]
    # Outside the game the homebrew does not exist.
    assert build5e.entry("species", "hb-sp") is None
    assert build5e.validate(Build(classes=[ClassLevel(key="srd-2024_fighter")],
                                  species="hb-sp"))  # fmt: skip


def test_level_up_reaches_the_homebrew_subclass_features() -> None:
    with defs.using(game_defs()):
        sheet = build5e.apply_build(Sheet(), wanderer(6))
        assert all(f.name != "Thunder Step" for f in sheet.features)
        sheet = build5e.level_up(sheet, "srd-2024_fighter", None, {})
        assert any(f.name == "Thunder Step" for f in sheet.features)


def test_gm_writes_origins_and_the_wizard_gets_them(client: TestClient) -> None:
    with client.websocket_connect(WS) as gm, client.websocket_connect(WS) as pl:
        join(gm, "gm", "Master", gm=True)
        join(pl, "p1", "Aria")
        feat = save(gm, "feat", None, "Pathfinder", FEAT, visible=True)
        recv(pl, "homebrew.list")
        bg = save(gm, "background", None, "Wanderer", BACKGROUND | {"feat": feat}, visible=True)
        rows = recv(pl, "homebrew.list")["entries"]
        row = next(r for r in rows if r["key"] == bg)
        assert row["entry"]["skills"] == ["survival", "athletics"]
        assert row["entry"]["equipment"]["B_gp"] == 40
        sub = save(gm, "subclass", None, "Storm Knight", SUBCLASS)
        rows = recv(pl, "homebrew.list")["entries"]
        assert all(r["key"] != sub for r in rows)  # hidden: only the GM sees it
        entry = get(gm, "subclass", sub)
        assert entry["homebrew"] and entry["preview"]
        assert any("Storm Strike" in line["t"] for line in entry["preview"])
        # The player builds with the background (B: gold only).
        build = quick("fighter") | {"background": bg, "bg_increase": {"str": 2, "con": 1},
                                    "equipment": {"class": "A", "background": "B"}}  # fmt: skip
        pl.send_json({"type": "char.build", "rid": "b", "id": "w", "name": "W", "build": build})
        assert recv(pl, "char.built")["character_id"] == "w"
        sheet = Sheet.model_validate(server.characters["w"].sheet)
        assert sheet.background == "Wanderer"
        assert any(f.name == "Pathfinder" for f in sheet.features)
        # Inline features' texts come from the definition.
        gm.send_json({"type": "compendium.texts", "refs": [f"{sub}~0"]})
        assert recv(gm, "compendium.texts.result")["texts"][f"{sub}~0"] == (
            "Lightning on your blade."
        )
        # Editing the background rebuilds the sheets that use it.
        save(gm, "background", bg, "Drifter", BACKGROUND | {"feat": feat}, visible=True)
        assert Sheet.model_validate(server.characters["w"].sheet).background == "Drifter"


def test_invalid_origin_data_is_refused(client: TestClient) -> None:
    with client.websocket_connect(WS) as gm:
        join(gm, "gm", "Master", gm=True)
        gm.send_json(
            {"type": "defs.check", "rid": "c", "kind": "background",
             "data": BACKGROUND | {"skills": ["juggling"]}}
        )  # fmt: skip
        assert recv(gm, "defs.checked")["errors"]
