"""Homebrew: the GM's own items, spells and monsters, in the compendium of one game."""

from fastapi.testclient import TestClient

from app.game.server import server
from app.rules5e.sheet import Sheet
from tests.test_game import WS, join, recv
from tests.test_hp_game import pc
from tests.test_journal import create_character

BLADE = {
    "name": "Moonblade",
    "kind": "weapon",
    "weapon": {"category": "martial", "damage": "1d8", "damage_type": "radiant"},
    "bonus_hit": 1,
    "bonus_dmg": 1,
    "notes": "Glows near undead.",
}


def test_homebrew_item_search_add_and_visibility(client: TestClient) -> None:
    with client.websocket_connect(WS) as gm, client.websocket_connect(WS) as pl:
        join(gm, "gm", "Master", gm=True)
        join(pl, "p1", "Aria")
        create_character(gm, "hero", name="Aria", sheet=pc(20))
        gm.send_json(
            {
                "type": "homebrew.save",
                "rid": "h",
                "kind": "item",
                "name": "Moonblade",
                "data": BLADE,
            }
        )
        key = recv(gm, "homebrew.saved")["key"]
        assert key.startswith("hb-")
        # Hidden from players until made visible.
        assert recv(pl, "homebrew.list")["entries"] == []
        pl.send_json({"type": "compendium.search", "kind": "item", "query": "moon"})
        assert recv(pl, "compendium.results")["items"] == []
        gm.send_json({"type": "compendium.search", "kind": "item", "query": "moon"})
        found = recv(gm, "compendium.results")["items"]
        assert found[0]["key"] == key and found[0]["homebrew"]
        gm.send_json({"type": "item.add", "character_id": "hero", "ref": key})
        recv(gm, "journal.upsert")
        item = Sheet.model_validate(server.characters["hero"].sheet).inventory[0]
        assert item.name == "Moonblade" and item.bonus_hit == 1 and item.weapon
        gm.send_json(
            {"type": "homebrew.save", "kind": "item", "key": key, "name": "Moonblade",
             "data": BLADE, "visible": True}
        )  # fmt: skip
        assert recv(pl, "homebrew.list")["entries"][0]["key"] == key
        pl.send_json({"type": "compendium.texts", "refs": [key]})
        assert recv(pl, "compendium.texts.result")["texts"][key] == "Glows near undead."
        gm.send_json({"type": "homebrew.remove", "key": key})
        assert recv(pl, "homebrew.list")["entries"] == []


def test_homebrew_monster_placed_twice_reuses_the_entry(client: TestClient) -> None:
    with client.websocket_connect(WS) as gm:
        page = join(gm, "gm", "Master", gm=True)["page_id"]
        monster = {"kind": "npc", "name": "Bog Hag", "cr": "3", "creature_type": "fey"}
        gm.send_json(
            {
                "type": "homebrew.save",
                "rid": "m",
                "kind": "monster",
                "name": "Bog Hag",
                "data": monster,
            }
        )
        key = recv(gm, "homebrew.saved")["key"]
        for x in (35, 105):
            gm.send_json({"type": "compendium.place", "key": key, "page_id": page, "x": x, "y": 35})
            recv(gm, "obj.upsert")
        hags = [c for c in server.characters.values() if c.name == "Bog Hag"]
        assert len(hags) == 1
        names = sorted(
            o.props["name"]
            for o in server.objects.values()
            if o.props.get("represents") == hags[0].id
        )
        assert names == ["Bog Hag 1", "Bog Hag 2"]


def test_players_cannot_save_homebrew(client: TestClient) -> None:
    with client.websocket_connect(WS) as gm, client.websocket_connect(WS) as pl:
        join(gm, "gm", "Master", gm=True)
        join(pl, "p1", "Aria")
        pl.send_json({"type": "homebrew.save", "kind": "item", "name": "X", "data": BLADE})
        assert recv(pl, "error")["detail"] == "only the GM can do that"
