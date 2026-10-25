import ast
import string
from pathlib import Path

from fastapi.testclient import TestClient

from app.i18n import CATALOGS, L, freeze, localize, tr
from app.i18n.it import IT
from tests.test_game import WS, join

APP = Path(__file__).resolve().parents[1] / "app"
ERRORS = {"GameError", "ChatError", "MacroError"}


def _fields(text: str) -> set[str]:
    return {name for _, name, _, _ in string.Formatter().parse(text) if name}


def test_every_player_error_has_an_italian_text() -> None:
    missing = []
    for path in APP.rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id in ERRORS
                and node.args
                and isinstance(node.args[0], ast.Constant)
                and isinstance(node.args[0].value, str)
                and node.args[0].value not in IT
            ):
                missing.append(f"{path.name}:{node.lineno} {node.args[0].value}")
    assert not missing, missing


def _literals(node: ast.expr) -> list[str]:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return [node.value]
    if isinstance(node, ast.IfExp):
        return _literals(node.body) + _literals(node.orelse)
    return []


def test_every_chat_text_has_an_italian_text() -> None:
    italian = CATALOGS["it"]
    missing = []
    for path in APP.rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id == "L"
            ):
                missing += [
                    f"{path.name}:{node.lineno} {t}"
                    for t in _literals(node.args[0])
                    if t not in italian
                ]
    assert not missing, missing


def test_italian_texts_use_the_same_placeholders() -> None:
    wrong = [en for en, it in CATALOGS["it"].items() if _fields(en) != _fields(it)]
    assert not wrong, wrong


def test_tr_falls_back_to_english() -> None:
    assert tr("it", "no uses of {name} left", name="Rage") == "nessun uso rimasto di Rage"
    assert tr("en", "no uses of {name} left", name="Rage") == "no uses of Rage left"
    assert tr("it", "a text nobody translated") == "a text nobody translated"


def test_errors_reach_the_player_in_their_language(client: TestClient) -> None:
    with client.websocket_connect(WS) as ws:
        join(ws, "it1", "Ada")
        ws.send_json({"type": "player.update", "settings": {"locale": "it"}})
        ws.send_json({"type": "chat.send", "text": "/em"})
        while (msg := ws.receive_json())["type"] != "error":
            pass
        assert msg["detail"] == "Uso: /em azione"


def test_every_game_option_has_an_italian_text() -> None:
    from app.game.options import CATALOG, SECTIONS
    from app.i18n.it_options import IT_OPTIONS

    texts = set(SECTIONS)
    for o in CATALOG:
        texts |= {o.label, o.help, *(c for _, c in o.choices)}
    assert texts - IT_OPTIONS.keys() == set()


def test_changing_language_sends_the_options_again(client: TestClient) -> None:
    with client.websocket_connect(WS) as ws:
        join(ws, "it2", "Bea")
        ws.send_json({"type": "player.update", "settings": {"locale": "it"}})
        while (msg := ws.receive_json())["type"] != "options":
            pass
        flanking = next(o for o in msg["options"] if o["key"] == "flanking")
        assert flanking["label"] == "Fiancheggiamento"
        assert flanking["section"] == "Regole della casa"


def test_markers_are_written_per_reader() -> None:
    line = freeze({"title": L("{name} is dying", name="Ada"), "fields": [[L("Damage"), "3"]]})
    assert localize(line, "it") == {"title": "Ada sta morendo", "fields": [["Danni", "3"]]}
    assert localize(line, None) == {"title": "Ada is dying", "fields": [["Damage", "3"]]}
    assert L("takes {n} {type} damage", n=4, type=L("fire")) == "takes 4 fire damage"


def test_api_errors_follow_accept_language(client: TestClient) -> None:
    res = client.get("/api/invite/nope", headers={"Accept-Language": "it-IT,it;q=0.9"})
    assert res.status_code == 404
    assert res.json()["detail"] == "questo link d'invito non è più valido"
    assert (
        client.get("/api/invite/nope").json()["detail"] == "this invite link is not valid any more"
    )
