"""Feedback of the 2026-12-22 tests (stage 16b): editable actions, sheets and monsters made
directly, feats from the sheet."""

from fastapi.testclient import TestClient

from app.game.server import server
from app.rules5e import build as b
from app import compendium
from app.rules5e import inventory
from app.rules5e.sheet import Feature, Sheet
from tests.test_game import WS, join, recv
from tests.test_journal import create_character
from tests.test_rules_editor import save


def _fighter_with_sword() -> Sheet:
    sheet = b.apply_build(Sheet(), b.quick_build("fighter", 1))
    sheet.inventory = [inventory.item_from_entry(_entry(), "w1")]
    sheet.inventory[0].equipped = True
    return b.normalize(sheet)


def _entry() -> dict:
    entry = compendium.get("item", "srd-2024_longsword")
    assert entry is not None
    return entry


def test_weapon_attack_changes_survive_the_rebuild() -> None:
    sheet = _fighter_with_sword()
    sword = next(a for a in sheet.attacks if a.id == "w1")
    assert sword.damage == "1d8" and not sword.notes
    data = sheet.model_dump()
    data["overrides"]["attacks"] = {
        "w1": {"name": "Dawnbringer", "damage": "1d10", "notes": "Glows in the dark."},
        "unarmed": {"damage_type": "fire"},
    }
    sheet = b.normalize(Sheet.model_validate(data))
    sword = next(a for a in sheet.attacks if a.id == "w1")
    assert (sword.name, sword.damage, sword.notes) == ("Dawnbringer", "1d10", "Glows in the dark.")
    assert sword.damage_type == "slashing"  # not changed: still the weapon's
    assert next(a for a in sheet.attacks if a.id == "unarmed").damage_type == "fire"
    # The versatile grip is another attack: untouched.
    assert next(a for a in sheet.attacks if a.id == "w1:2h").damage == "1d10"
    # The sword is gone: its changes too, the Unarmed Strike's stay.
    sheet.inventory = []
    sheet = b.normalize(sheet)
    assert set(sheet.overrides.attacks) == {"unarmed"}


def test_player_writes_a_blank_sheet_but_no_monster(client: TestClient) -> None:
    with client.websocket_connect(WS) as gm, client.websocket_connect(WS) as pl:
        join(gm, "gm", "Master", gm=True)
        join(pl, "p1", "Aria")
        got = create_character(pl, "mine", sheet={"kind": "pc"})
        assert got["player_id"] == "p1" and got["sheet"]["kind"] == "pc"
        assert server.characters["mine"].player_id == "p1"
        pl.send_json({"type": "char.create", "id": "m", "character": {"name": "Ogre", "sheet": {"kind": "npc"}}})
        assert "monsters" in recv(pl, "error")["detail"]
        pl.send_json({"type": "char.create", "id": "n", "character": {"name": "X", "gm_notes": "secret"}})
        assert "only the GM" in recv(pl, "error")["detail"]
        # The GM makes the monster directly.
        create_character(gm, "ogre", name="Ogre", sheet={"kind": "npc"})
        while not any(c["id"] == "ogre" for c in recv(gm, "journal.upsert").get("characters", [])):
            pass
        monster = server.characters["ogre"]
        assert monster.sheet["kind"] == "npc" and monster.player_id is None


def test_homebrew_feats_are_found_to_give(client: TestClient) -> None:
    with client.websocket_connect(WS) as gm:
        join(gm, "gm", "Master", gm=True)
        key = save(gm, "feat", None, "Lucky Charm", {"text": "Once a day, reroll.", "category": "general"})
        gm.send_json({"type": "defs.list", "rid": "l", "kind": "feature", "query": "lucky charm"})
        rows = recv(gm, "defs.list")["items"]
        assert [r["key"] for r in rows] == [key] and rows[0]["homebrew"]
        # Given to a sheet, it is a card with its text.
        create_character(gm, "hero", sheet={"kind": "pc", "granted": [key]})
        sheet = Sheet.model_validate(server.characters["hero"].sheet)
        assert any(f.name == "Lucky Charm" and f.source == "granted" for f in sheet.features)


def test_custom_features_stay_on_a_built_sheet() -> None:
    sheet = _fighter_with_sword()
    sheet.features.append(
        Feature(id="cf1", name="Blessing of the Moon", text="Darkvision 60 ft.", source="custom")
    )
    sheet = b.normalize(sheet)
    assert any(f.id == "cf1" and f.text == "Darkvision 60 ft." for f in sheet.features)
