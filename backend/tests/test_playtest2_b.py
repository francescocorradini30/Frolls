"""Second playtest, part 2: macros on the 5e sheet, translated choices, milestone,
previous turn, rests, rolled hit points."""

from fastapi.testclient import TestClient

from app.game.server import server
from app.rules5e import build as b
from app.rules5e import lookup
from app.rules5e.rest import long_rest, short_rest
from app.rules5e.sheet import Sheet, tidy
from tests.test_game import WS, join, recv, token
from tests.test_journal import create_character
from tests.test_macros_game import say


def built(cls: str = "druid", level: int = 3) -> dict:
    return b.apply_build(Sheet(), b.quick_build(f"srd-2024_{cls}", level)).model_dump()


def italian(ws) -> None:
    ws.send_json({"type": "player.update", "settings": {"locale": "it"}})
    recv(ws, "options")


def error(ws, text: str, **extra) -> str:
    ws.send_json({"type": "chat.send", "text": text, **extra})
    return recv(ws, "error")["detail"]


def test_sheet_values_by_name() -> None:
    raw = built()
    sheet = Sheet.model_validate(raw)
    d = lookup.derive(raw)
    get = lambda name, m=False: lookup.sheet_value(raw, name, m)  # noqa: E731
    assert get("wis") == get("wis_mod") == get("SAG") == get("wisdom mod") == d["modifiers"]["wis"]
    assert get("wisdom") == get("wis_score") == get("Saggezza") == sheet.abilities.wis
    assert get("wis_save") == get("sag_ts") == d["saves"]["wis"]
    assert get("animal handling") == get("addestrare animali") == d["skills"]["animal_handling"]
    assert get("sleight_of_hand") == d["skills"]["sleight_of_hand"]
    assert (get("ac"), get("CA"), get("pb")) == (sheet.ac, sheet.ac, 2)
    assert (get("hp"), get("hp", True)) == (sheet.hp.current, sheet.hp.max)
    assert get("spell_dc") == d["spell_dc"]
    assert (get("level"), get("druid")) == (3, 3)
    shape = next(r for r in sheet.resources if r.name == "Wild Shape")
    shape.used = 1
    raw = sheet.model_dump()
    assert (get("wild shape"), get("wild shape", True)) == (shape.max - 1, shape.max)
    assert get("nonsense") is None and get("cr") is None


def test_macros_read_the_sheet_and_errors_are_translated(client: TestClient) -> None:
    with client.websocket_connect(WS) as gm, client.websocket_connect(WS) as pl:
        page = join(gm, "gm", "Master", gm=True)["page_id"]
        join(pl, "p1", "Marco")
        raw = built()
        create_character(
            gm, "hero", name="Fiorella", player_id="p1", sheet=raw,
            attributes=[{"name": "stealth", "current": "99", "max": ""}],
        )  # fmt: skip
        create_character(gm, "boss", name="Boss", sheet=built("wizard", 1))
        gm.send_json({"type": "obj.create", "objects": [
            token(page, represents="hero"), {**token(page, represents="boss"), "id": "t2"}]})
        recv(gm, "obj.upsert")
        wis = lookup.sheet_value(raw, "wis")
        main = say(pl, "/r 1d20+@{Fiorella|wis}")["roll"]["main"]
        assert main["expression"].endswith(str(wis))
        ac = say(pl, "[[@{selected|ac}]]", selected_id="t1")["roll"]["inline"][0]
        assert ac["total"] == raw["ac"]
        # Its own attribute of that name comes first.
        own = say(pl, "[[@{Fiorella|stealth}]]")["roll"]["inline"][0]
        assert own["total"] == 99
        italian(pl)
        assert error(pl, "@{Fiorella|luck}") == 'Fiorella non ha l\'attributo "luck"'
        assert error(pl, "@{Boss|wis}") == 'nessun personaggio si chiama "Boss"'
        assert error(pl, "%{Fiorella|Smash}") == 'Fiorella non ha la capacità "Smash"'
        # A monster's or another player's numbers stay secret.
        ask = {"selected_id": "t1", "target_id": "t2"}
        assert error(pl, "@{target|ac}", **ask) == "non puoi leggere quel personaggio"


def test_builder_texts_in_the_players_language(client: TestClient) -> None:
    with client.websocket_connect(WS) as gm:
        join(gm, "gm", "Master", gm=True)
        italian(gm)
        build = b.quick_build("srd-2024_druid", 3).model_dump()
        build["choices"]["druid:skills"] = ["arcana", "medicine", "nature"]
        gm.send_json({"type": "char.build_preview", "rid": "r", "build": build})
        got = recv(gm, "char.build_preview.result")
        labels = {c["id"]: c["label"] for c in got["choices"]}
        assert labels["druid:cantrips"] == "Druid: trucchetti"
        assert labels["druid:land"] == "Circolo della terra: terra"
        assert {e["message"] for e in got["errors"]} == {"scegline al massimo 2"}
        gm.send_json({"type": "char.build", "rid": "r", "build": build, "name": "X"})
        assert recv(gm, "error")["detail"] == "scegline al massimo 2"


def test_rolled_hit_points_stay_in_previews_and_rebuilds(client: TestClient) -> None:
    with client.websocket_connect(WS) as gm:
        join(gm, "gm", "Master", gm=True)
        build = b.quick_build("srd-2024_druid", 3)
        build.hp_rolls = [8, 8]
        raw = b.apply_build(Sheet(), build).model_dump()
        average = built()["hp"]["max"]
        assert raw["hp"]["max"] == average + 6
        create_character(gm, "hero", name="Fiorella", sheet=raw)
        data = build.model_dump(exclude={"hp_rolls"})
        ask = {"type": "char.build_preview", "rid": "r", "character_id": "hero", "build": data}
        gm.send_json(ask)
        assert recv(gm, "char.build_preview.result")["sheet"]["hp"]["max"] == average + 6
        gm.send_json({"type": "char.build", "rid": "r", "character_id": "hero", "build": data})
        recv(gm, "char.built")
        assert server.characters["hero"].sheet["hp"]["max"] == average + 6


def test_rests_name_only_what_the_character_has() -> None:
    druid = built()
    assert short_rest(druid)[0][1] == "resources"
    assert short_rest(built("warlock"))[0][1] == "resources, Pact Magic slots"
    roll = lambda f: {"total": 1}  # noqa: E731
    fields, _ = long_rest(druid, roll)
    assert not any("xhaustion" in str(f) for f in fields)
    druid["exhaustion"] = 2
    fields, _ = long_rest(druid, roll)
    assert fields[1] == ["Exhaustion level", "2 → 1"]


def test_tidy_keeps_a_lone_number() -> None:
    assert tidy("(3)") == "3"
    assert tidy("1d8+(3)+(-1)") == "1d8+3-1"


def order() -> list[str]:
    assert server.game is not None
    return [e["id"] for e in server.game.turn_order]


def test_gm_goes_back_a_turn(client: TestClient) -> None:
    with client.websocket_connect(WS) as gm, client.websocket_connect(WS) as pl:
        join(gm, "gm", "Master", gm=True)
        join(pl, "p1", "Marco")
        entries = [{"id": x, "name": x, "value": v} for x, v in (("a", "9"), ("b", "5"), ("c", "1"))]
        gm.send_json({"type": "turn.set", "order": entries, "round": 1})
        recv(gm, "game")
        gm.send_json({"type": "turn.back"})
        assert "first turn" in recv(gm, "error")["detail"]
        pl.send_json({"type": "turn.back"})
        recv(pl, "error")
        for _ in range(3):
            gm.send_json({"type": "turn.next"})
            recv(gm, "game")
        assert order() == ["a", "b", "c"] and server.game.settings["round"] == 2
        gm.send_json({"type": "turn.back"})
        recv(gm, "game")
        assert order() == ["c", "a", "b"] and server.game.settings["round"] == 1
        gm.send_json({"type": "turn.next"})
        recv(gm, "game")
        assert order() == ["a", "b", "c"] and server.game.settings["round"] == 2
