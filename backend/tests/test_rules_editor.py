"""Rules editor (rules depth stage 6a): the game's own versions of SRD spells, effects and
features, new ones, and the sheets that follow them."""

from fastapi.testclient import TestClient

from app.game.server import server
from app.rules5e import build as build5e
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
        assert set(schemas) == {"spell", "effect", "feature", "item"}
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
