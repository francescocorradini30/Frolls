"""Character builder messages: preview, create with token, rebuild, level up, permissions."""

from fastapi.testclient import TestClient

from app.game.server import server
from app.rules5e import build as build5e
from app.rules5e.sheet import Sheet
from tests.conftest import FixedDice
from tests.test_game import WS, join, recv


def quick(cls: str = "fighter", level: int = 1) -> dict:
    data = build5e.quick_build(cls, level).model_dump()
    return {k: v for k, v in data.items() if k != "hp_rolls"}


def test_preview_sends_the_sheet_and_saves_nothing(client: TestClient) -> None:
    with client.websocket_connect(WS) as gm:
        join(gm, "gm", "Master", gm=True)
        before = server.seq
        gm.send_json(
            {"type": "char.build_preview", "rid": "r1",
             "build": {"classes": [{"key": "srd-2024_rogue"}]},
             "quick_class": "srd-2024_rogue", "quick_level": 3}
        )  # fmt: skip
        res = recv(gm, "char.build_preview.result")
        assert res["rid"] == "r1" and res["pending"] == [] and res["errors"] == []
        assert res["sheet"]["classes"] == "Rogue 3" and res["derived"]["proficiency"] == 2
        # Starting equipment: leather armor worn, weapons as attacks.
        names = {a["name"] for a in res["sheet"]["attacks"]}
        assert {"Shortsword", "Shortbow", "Dagger"} <= names
        assert server.seq == before


def test_player_creates_a_character_with_a_token(client: TestClient) -> None:
    with client.websocket_connect(WS) as gm, client.websocket_connect(WS) as pl:
        page = join(gm, "gm", "Master", gm=True)["page_id"]
        join(pl, "p1", "Aria")
        build = quick("fighter") | {"equipment": {"class": "A", "background": "B"}}
        pl.send_json(
            {"type": "char.build", "rid": "b1", "id": "mira", "name": "Mira", "build": build,
             "place": {"page_id": page, "x": 105, "y": 105}}
        )  # fmt: skip
        assert recv(pl, "char.built")["character_id"] == "mira"
        mira = server.characters["mira"]
        assert mira.player_id == "p1"
        sheet = Sheet.model_validate(mira.sheet)
        assert sheet.classes == "Fighter 1" and sheet.hp.current == sheet.hp.max
        # Chain Mail 16 + Defense style 1; 4 GP from the class pack + 50 GP (background B).
        assert sheet.ac == 17 and sheet.currency.gp == 54
        token = next(o for o in server.objects.values() if o.props.get("represents") == "mira")
        assert token.props["controlled_by"] == ["p1"] and token.props["name"] == "Mira"


def test_player_creation_switch(client: TestClient) -> None:
    with client.websocket_connect(WS) as gm, client.websocket_connect(WS) as pl:
        join(gm, "gm", "Master", gm=True)
        join(pl, "p1", "Aria")
        gm.send_json({"type": "game.options", "patch": {"player_creation": False}})
        recv(gm, "game")
        pl.send_json({"type": "char.build", "id": "x", "build": quick()})
        assert "only the GM" in recv(pl, "error")["detail"]


def test_roll_method_needs_the_rolled_scores(client: TestClient, dice: FixedDice) -> None:
    with client.websocket_connect(WS) as gm, client.websocket_connect(WS) as pl:
        join(gm, "gm", "Master", gm=True)
        join(pl, "p1", "Aria")
        pl.send_json({"type": "char.roll_abilities", "rid": "r"})
        assert "standard array" in recv(pl, "error")["detail"]
        gm.send_json({"type": "game.options", "patch": {"ability_scores": "roll"}})
        recv(gm, "game")
        dice.face = 4
        pl.send_json({"type": "char.roll_abilities", "rid": "r"})
        values = recv(pl, "char.roll_abilities.result")["values"]
        assert values == [12] * 6
        cheat = quick() | {"method": "roll"}
        pl.send_json({"type": "char.build", "id": "x", "build": cheat})
        assert "you rolled" in recv(pl, "error")["detail"]
        fair = quick() | {"method": "roll", "base_scores": dict.fromkeys(
            ["str", "dex", "con", "int", "wis", "cha"], 12)}  # fmt: skip
        pl.send_json({"type": "char.build", "rid": "ok", "id": "x", "build": fair})
        assert recv(pl, "char.built")["character_id"] == "x"


def test_level_up_and_rebuild(client: TestClient, dice: FixedDice) -> None:
    with client.websocket_connect(WS) as gm:
        join(gm, "gm", "Master", gm=True)
        gm.send_json({"type": "char.build", "rid": "b", "id": "bo", "name": "Bo", "build": quick()})
        recv(gm, "char.built")
        before = Sheet.model_validate(server.characters["bo"].sheet)
        dice.face = 9
        gm.send_json(
            {"type": "char.level_up", "character_id": "bo", "class_key": "srd-2024_fighter",
             "hp": "roll"}
        )  # fmt: skip
        card = recv(gm, "chat")["message"]["roll"]["template"]
        assert card["title"] == "Bo: level 2"
        after = Sheet.model_validate(server.characters["bo"].sheet)
        con = (after.abilities.con - 10) // 2
        assert after.level == 2 and after.hp.max == before.hp.max + 9 + con
        assert any(r.source == "action_surge" for r in after.resources)
        rebuilt = quick("fighter", 3)
        gm.send_json({"type": "char.build", "rid": "rb", "character_id": "bo", "build": rebuilt})
        recv(gm, "char.built")
        again = Sheet.model_validate(server.characters["bo"].sheet)
        assert again.level == 3 and again.inventory == after.inventory
