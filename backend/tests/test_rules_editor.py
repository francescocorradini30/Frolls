"""Rules editor (rules depth stage 6a): the game's own versions of SRD spells, effects and
features, new ones, and the sheets that follow them."""

import copy

from fastapi.testclient import TestClient

from app.game.server import server
from app.rules5e import build as build5e
from app.rules5e import conditions as cond5e
from app.rules5e import defs
from app.rules5e.sheet import Sheet
from tests.test_class_features import built, feature
from tests.test_effects_game import setup
from tests.test_game import WS, join, recv
from tests.test_hp_game import pc
from tests.test_journal import create_character

FIREBALL = "srd-2024_fireball"
RAGE = "srd-2024_barbarian_rage"


def get(gm, kind: str, key: str) -> dict:
    gm.send_json({"type": "defs.get", "rid": "g", "kind": kind, "key": key})
    return recv(gm, "defs.entry")


def save(gm, kind: str, key: str | None, name: str, data: dict, **extra) -> str:
    gm.send_json(
        {"type": "homebrew.save", "rid": "s", "kind": kind, "key": key, "name": name,
         "data": data, **extra}
    )  # fmt: skip
    return recv(gm, "homebrew.saved")["key"]


def test_srd_spell_edited_for_the_game_and_reset(client: TestClient) -> None:
    with client.websocket_connect(WS) as gm:
        join(gm, "gm", "Master", gm=True)
        create_character(gm, "hero", name="Thorin", sheet=pc(20))
        gm.send_json({"type": "compendium.add_spell", "key": FIREBALL, "character_id": "hero"})
        recv(gm, "notice")
        entry = get(gm, "spell", FIREBALL)
        assert not entry["edited"] and entry["data"]["damage"] == "8d6"
        assert entry["data"] == entry["srd"]
        spell_id = server.characters["hero"].sheet["spells"][0]["id"]
        # The game's Fireball: 10d6. The sheet that has it follows; its own fields stay.
        key = save(gm, "spell", FIREBALL, "Big Fireball", entry["data"] | {"damage": "10d6"})
        assert key == FIREBALL
        [spell] = server.characters["hero"].sheet["spells"]
        assert (spell["damage"], spell["id"], spell["ref"]) == ("10d6", spell_id, FIREBALL)
        entry = get(gm, "spell", FIREBALL)
        assert entry["edited"] and entry["name"] == "Big Fireball"
        assert entry["srd"]["damage"] == "8d6"
        # Searches and the compendium show the game's version.
        gm.send_json({"type": "compendium.search", "kind": "spell", "query": "fireball"})
        found = next(i for i in recv(gm, "compendium.results")["items"] if i["key"] == FIREBALL)
        assert found["name"] == "Big Fireball" and found["edited"]
        gm.send_json({"type": "compendium.get", "kind": "spell", "key": FIREBALL})
        got = recv(gm, "compendium.entry")["entry"]
        assert got["spell"]["damage"] == "10d6" and got["classes"]
        # Reset: back to the SRD, on the sheet too.
        gm.send_json({"type": "homebrew.remove", "key": FIREBALL})
        recv(gm, "homebrew.list")
        assert server.characters["hero"].sheet["spells"][0]["damage"] == "8d6"
        assert not get(gm, "spell", FIREBALL)["edited"]


def test_edited_and_new_effects_in_the_effect_dialog(client: TestClient) -> None:
    with client.websocket_connect(WS) as gm:
        page = join(gm, "gm", "Master", gm=True)["page_id"]
        setup(gm, page)
        bless = get(gm, "effect", "bless")["data"]
        bless["modifiers"][0]["dice"] = "1d6"
        save(gm, "effect", "bless", "Bless", bless)
        gm_player = next(p for p in server.players.values() if p.is_gm)
        listed = server._homebrew_for(gm_player)
        assert listed[0]["override"] and listed[0]["concentration"]
        gm.send_json(
            {"type": "effect.apply", "token_ids": ["a"], "preset": "bless", "source_id": "c"}
        )
        recv(gm, "chat")
        [effect] = server.objects["a"].props["effects"]
        assert effect["modifiers"][0]["dice"] == "1d6"
        # A new effect, applied by its key.
        key = save(
            gm, "effect", None, "Mark of Frost",
            {"name": "Mark of Frost", "modifiers": [{"kind": "vulnerable", "types": ["cold"]}]},
        )  # fmt: skip
        assert key.startswith("hb-")
        gm.send_json({"type": "effect.apply", "token_ids": ["o"], "preset": key})
        recv(gm, "chat")
        assert [e["name"] for e in server.objects["o"].props["effects"]] == ["Mark of Frost"]


def test_feature_edited_for_the_game_rebuilds_the_sheets(client: TestClient) -> None:
    with client.websocket_connect(WS) as gm:
        join(gm, "gm", "Master", gm=True)
        create_character(gm, "pc", name="Hero", sheet=built("barbarian", 3))
        entry = get(gm, "feature", RAGE)
        assert entry["data"]["name"] == "Rage" and entry["data"]["use"]["kind"] == "effect"
        assert entry["data"]["text"]
        data = entry["data"] | {"name": "Fury"}
        data["use"]["cost"] = "action"
        save(gm, "feature", RAGE, "Fury", data)
        fury = feature(server.characters["pc"].sheet, "Fury")
        assert fury.cost == "action" and fury.ref == RAGE
        gm.send_json({"type": "compendium.texts", "refs": [RAGE]})
        assert recv(gm, "compendium.texts.result")["texts"][RAGE] == entry["data"]["text"]
        gm.send_json({"type": "homebrew.remove", "key": RAGE})
        recv(gm, "homebrew.list")
        assert feature(server.characters["pc"].sheet, "Rage").cost == "bonus"


def test_rules_read_the_game_definitions() -> None:
    sheet = Sheet.model_validate(built("barbarian", 1))
    srd = build5e.srd_feature(RAGE).model_dump()
    with defs.using(defs.Defs(features={RAGE: srd | {"name": "Fury", "extras": []}})):
        names = [f.name for f in build5e.normalize(sheet).features]
    assert "Fury" in names and "Rage" not in names
    assert "Rage" in [f.name for f in build5e.normalize(sheet).features]


def test_check_list_schemas_and_permissions(client: TestClient) -> None:
    with client.websocket_connect(WS) as gm, client.websocket_connect(WS) as pl:
        join(gm, "gm", "Master", gm=True)
        join(pl, "p1", "Aria")
        gm.send_json({"type": "defs.schemas", "rid": "x"})
        schemas = recv(gm, "defs.schemas")["schemas"]
        assert set(schemas) == {"spell", "effect", "feature", "item", "condition", "subclass",
                                "species", "background", "feat"}  # fmt: skip
        assert "key" not in schemas["condition"]["properties"]
        assert "preset" not in schemas["effect"]["properties"]
        assert "id" not in schemas["item"]["properties"]
        gm.send_json(
            {"type": "defs.check", "rid": "c", "kind": "spell", "data": {"level": 12, "name": ""}}
        )
        errors = recv(gm, "defs.checked")["errors"]
        assert [e["loc"] for e in errors] == [["level"]]
        gm.send_json({"type": "defs.check", "rid": "c", "kind": "effect", "data": {"name": "X"}})
        checked = recv(gm, "defs.checked")
        assert checked["errors"] == [] and checked["data"]["rounds"] == 10
        gm.send_json({"type": "defs.list", "rid": "l", "kind": "feature", "query": "rage"})
        found = recv(gm, "defs.list")["items"]
        assert {"key": RAGE, "name": "Rage", "sub": "Barbarian"} in found
        # Only SRD keys can be edited; players can't use the editor.
        gm.send_json(
            {"type": "homebrew.save", "kind": "spell", "key": "nope", "name": "X", "data": {}}
        )
        assert recv(gm, "error")["detail"] == "homebrew not found"
        pl.send_json({"type": "defs.get", "kind": "spell", "key": FIREBALL})
        assert recv(pl, "error")["detail"] == "only the GM can do that"


# --- Stage 6b: readable summary, field labels and help ------------------------------------


def test_every_srd_definition_has_a_summary() -> None:
    from app import compendium
    from app.game.server.homebrew import preview, srd_data
    from app.rules5e import effects as effects5e

    for kind, keys in (
        ("effect", list(effects5e.PRESETS)),
        ("feature", list(compendium.features())),
        ("spell", list(compendium.entries("spell"))),
        ("item", list(compendium.entries("item"))),
        ("condition", list(cond5e.CONDITIONS)),
    ):
        for key in keys:
            lines = preview(kind, srd_data(kind, key), "it")
            assert lines and all(isinstance(line["t"], str) for line in lines), key


def test_summary_reads_the_definition() -> None:
    from app.game.server.homebrew import preview, srd_data

    rage = [line["t"] for line in preview("effect", "rage" and srd_data("effect", "rage"), "en")]
    assert "Resistance to bludgeoning, piercing, slashing" in rage
    assert "Ends if the bearer is incapacitated" in rage
    assert "rage: by barbarian level, 1→2, 9→3, 16→4" in rage
    fireball = preview("spell", srd_data("spell", FIREBALL), "it")
    texts = [line["t"] for line in fireball]
    assert "8d6 danni (fuoco)" in texts
    assert "Tiro salvezza su Destrezza: metà danni se lo supera" in texts
    hex_ = preview("spell", srd_data("spell", "srd-2024_hex"), "en")
    assert {"t": "On the targets: Hex", "d": 0} in hex_
    assert any(line["d"] == 1 and "the chosen ability" in line["t"] for line in hex_)


def test_editor_texts_have_italian() -> None:
    from app.i18n import CATALOGS
    from app.rules5e import editor_docs
    from app.rules5e.conditions import ConditionDef
    from app.rules5e.effects import EffectDef
    from app.rules5e.sheet import FeatureDef, Item, SpellDef

    seen: set[str] = set()
    from app.rules5e.origins import MODELS

    for model in (SpellDef, EffectDef, FeatureDef, Item, ConditionDef, *MODELS.values()):
        editor_docs.annotate(model.model_json_schema(), "en", seen)
    seen |= set(editor_docs.VALUES.values())
    missing = sorted(t for t in seen if any(c.isalpha() for c in t) and t not in CATALOGS["it"])
    assert not missing, missing


def test_schemas_carry_labels_and_help_in_the_players_language(client: TestClient) -> None:
    with client.websocket_connect(WS) as gm:
        join(gm, "gm", "Master", gm=True)
        gm.send_json({"type": "player.update", "settings": {"locale": "it"}})
        gm.send_json({"type": "defs.schemas", "rid": "x"})
        spell = recv(gm, "defs.schemas")["schemas"]["spell"]
        props = spell["properties"]
        assert props["half_on_save"]["title"] == "Metà danni con un successo"
        assert props["range_ft"]["description"].startswith("Piedi; 0 = incantatore")
        modifier = spell["$defs"]["Modifier"]["properties"]["kind"]
        assert modifier["x-labels"][modifier["enum"].index("resist")] == "Resistenza"
        gm.send_json(
            {"type": "defs.check", "rid": "c", "kind": "effect",
             "data": {"name": "Ward", "modifiers": [{"kind": "ac_bonus", "value": 2}]}}
        )  # fmt: skip
        checked = recv(gm, "defs.checked")
        assert {"t": "+2 alla CA", "d": 0} in checked["preview"]
        gm.send_json({"type": "defs.get", "rid": "g", "kind": "spell", "key": FIREBALL})
        assert recv(gm, "defs.entry")["preview"][0]["t"] == "Evocation di livello 3"


# --- Stage 6c: features given to characters, conditions edited ----------------------------

WARD = {
    "name": "Ember Ward",
    "text": "Fire can't hurt you much.",
    "uses": 2,
    "uses_reset": "short",
    "use": {"kind": "heal", "cost": "bonus", "dice": "1d4"},
    "passive": {"name": "Ember Ward", "modifiers": [{"kind": "resist", "types": ["fire"]}]},
}


def test_gm_gives_a_homebrew_feature_and_players_cant(client: TestClient) -> None:
    with client.websocket_connect(WS) as gm, client.websocket_connect(WS) as pl:
        join(gm, "gm", "Master", gm=True)
        join(pl, "p1", "Aria")
        key = save(gm, "feature", None, "Ember Ward", WARD)
        create_character(gm, "pc", name="Hero", sheet=built("fighter", 2), player_id="p1")
        sheet = server.characters["pc"].sheet | {"granted": [key]}
        gm.send_json({"type": "char.update", "id": "pc", "patch": {"sheet": sheet}})
        recv(gm, "journal.upsert")
        ward = feature(server.characters["pc"].sheet, "Ember Ward")
        assert ward.source == "granted" and ward.auto and ward.cost == "bonus"
        assert ward.text == "Fire can't hurt you much." and ward.passive is not None
        [res] = [r for r in Sheet.model_validate(server.characters["pc"].sheet).resources
                 if r.id == ward.resource_id]  # fmt: skip
        assert (res.max, res.reset) == (2, "short")
        # A use spent stays through a rebuild and a new definition.
        sheet = copy.deepcopy(server.characters["pc"].sheet)
        sheet["resources"] = [
            r | {"used": 1} if r["id"] == res.id else r for r in sheet["resources"]
        ]
        sheet["granted"] = []  # the player tries to drop it (and spends a use)
        pl.send_json({"type": "char.update", "id": "pc", "patch": {"sheet": sheet}})
        recv(pl, "journal.upsert")
        now = Sheet.model_validate(server.characters["pc"].sheet)
        assert now.granted == [key] and any(f.name == "Ember Ward" for f in now.features)
        save(gm, "feature", key, "Ember Ward", WARD | {"uses": 3}, update_sheets=True)
        [res] = [r for r in Sheet.model_validate(server.characters["pc"].sheet).resources
                 if r.id == ward.resource_id]  # fmt: skip
        assert (res.max, res.used) == (3, 1)
        # Taken away by the GM: the card and its uses go.
        sheet = server.characters["pc"].sheet | {"granted": []}
        gm.send_json({"type": "char.update", "id": "pc", "patch": {"sheet": sheet}})
        recv(gm, "journal.upsert")
        now = Sheet.model_validate(server.characters["pc"].sheet)
        assert all(f.source != "granted" for f in now.features)
        assert all(r.id != res.id for r in now.resources)


def test_granted_feature_on_a_hand_made_sheet() -> None:
    sheet = pc(10)
    sheet["granted"] = ["srd-2024_barbarian_rage", "hb-nothing"]
    out = build5e.normalize(Sheet.model_validate(sheet))
    assert [f.name for f in out.features if f.source == "granted"] == ["Rage"]


def test_conditions_edited_for_the_game(client: TestClient) -> None:
    with client.websocket_connect(WS) as gm, client.websocket_connect(WS) as pl:
        join(gm, "gm", "Master", gm=True)
        join(pl, "p1", "Aria")
        entry = get(gm, "condition", "grappled")
        assert entry["name"] == "Grappled" and "key" not in entry["data"]
        assert {"t": "Speed becomes 0 m", "d": 0} in entry["preview"]
        data = entry["data"] | {"modifiers": [{"kind": "speed_bonus", "value": -10}]}
        save(gm, "condition", "grappled", "Grappled", data | {"name": "Held"})
        table = {c["key"]: c for c in recv(pl, "conditions")["conditions"]}
        assert table["grappled"]["name"] == "Grappled"
        assert [m["kind"] for m in table["grappled"]["modifiers"]] == ["speed_bonus"]
        with defs.using(server.defs):
            assert cond5e.current()["grappled"].modifiers[0].value == -10
            assert cond5e.cant({"stunned"}, "actions") == "stunned"
        # No new conditions: a status needs an SRD key.
        gm.send_json({"type": "homebrew.save", "kind": "condition", "name": "X", "data": {}})
        assert recv(gm, "error")["detail"] == "only the SRD conditions can be edited"
        gm.send_json({"type": "homebrew.remove", "key": "grappled"})
        table = {c["key"]: c for c in recv(pl, "conditions")["conditions"]}
        assert table["grappled"]["modifiers"][0]["kind"] == "speed_set"
    with defs.using(defs.SRD):
        assert cond5e.current() is cond5e.CONDITIONS
