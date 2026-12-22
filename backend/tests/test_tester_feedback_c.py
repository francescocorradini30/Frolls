"""Feedback of the 2026-12-22 tests (stage 16c): species, backgrounds and subclasses written
directly in the wizard, by the GM or by the players."""

from fastapi.testclient import TestClient

from app.game import options
from app.game.server import server
from app.rules5e.sheet import Sheet
from tests.test_characters_game import quick
from tests.test_game import WS, join, recv

SPECIES = {"sizes": ["medium"], "speed": 35, "text": "Children of the storm.",
           "traits": [{"name": "Storm Born", "text": "Resistance to lightning."}]}  # fmt: skip
BACKGROUND = {"abilities": ["str", "con", "wis"], "feat": "srd-2024_alert",
              "skills": ["athletics", "survival"], "tool": "Navigator's Tools"}  # fmt: skip
SUBCLASS = {"class_name": "wizard", "text": "Masters of illusion.",
            "features": [{"level": 3, "feature": {"name": "Improved Minor Illusion"}}]}  # fmt: skip


def _save(ws, kind: str, name: str, data: dict, key: str | None = None) -> str:
    ws.send_json(
        {"type": "homebrew.save", "rid": "s", "kind": kind, "key": key, "name": name, "data": data}
    )
    return recv(ws, "homebrew.saved")["key"]


def test_a_player_writes_origins_and_builds_with_them(client: TestClient) -> None:
    with client.websocket_connect(WS) as gm, client.websocket_connect(WS) as pl:
        join(gm, "gm", "Master", gm=True)
        join(pl, "p1", "Aria")
        species = _save(pl, "species", "Stormkin", SPECIES)
        background = _save(pl, "background", "Sailor", BACKGROUND)
        subclass = _save(pl, "subclass", "Illusionist", SUBCLASS)
        # Visible to the table, written by the player.
        assert all(server.homebrew[k].visible for k in (species, background, subclass))
        assert server.homebrew[species].created_by == "p1"
        build = quick("wizard", 3) | {
            "species": species, "background": background,
            "bg_increase": {"con": 2, "wis": 1},
        }  # fmt: skip
        build["classes"][0]["subclass"] = subclass
        # The SRD species' and background's choices go; Scholar on a skill the wizard has.
        build["choices"] = {k: v for k, v in build["choices"].items() if k.startswith("wizard:")}
        build["choices"]["wizard:expertise:2"] = ["investigation"]
        pl.send_json({"type": "char.build", "rid": "b", "id": "w", "name": "W", "build": build})
        assert recv(pl, "char.built")["character_id"] == "w"
        sheet = Sheet.model_validate(server.characters["w"].sheet)
        assert sheet.speed == 35
        names = {f.name for f in sheet.features}
        assert {"Storm Born", "Improved Minor Illusion", "Alert"} <= names


def test_players_edit_only_their_own_origins(client: TestClient) -> None:
    with client.websocket_connect(WS) as gm, client.websocket_connect(WS) as pl:
        join(gm, "gm", "Master", gm=True)
        join(pl, "p1", "Aria")
        mine = _save(pl, "species", "Stormkin", SPECIES)
        assert _save(pl, "species", "Stormfolk", SPECIES, mine) == mine
        gms = _save(gm, "species", "Ashborn", SPECIES)
        pl.send_json({"type": "homebrew.save", "kind": "species", "key": gms, "name": "X", "data": SPECIES})
        assert "what you wrote" in recv(pl, "error")["detail"]
        # No items, spells or SRD entries.
        pl.send_json({"type": "homebrew.save", "kind": "spell", "name": "X", "data": {}})
        assert "only the GM" in recv(pl, "error")["detail"]
        # The GM can switch it off.
        gm.send_json({"type": "game.options", "patch": {"player_homebrew": False}})
        pl.send_json({"type": "homebrew.save", "kind": "feat", "name": "X", "data": {}})
        assert "only the GM" in recv(pl, "error")["detail"]
    assert "player_homebrew" in {o.key for o in options.CATALOG}
