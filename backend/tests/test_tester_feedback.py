"""Feedback of the 2026-12-22 tests (stage 16a): attack notes on the card, point buy."""

from fastapi.testclient import TestClient

from app.game import options
from app.rules5e import build as b
from tests.conftest import FixedDice
from tests.test_actions import goblin
from tests.test_class_features import attack_with, setup_with
from tests.test_game import WS


def _with_notes(source: str = "") -> dict:
    sheet = goblin()
    sheet["attacks"][0]["notes"] = "On a hit the target is soaked in ink."
    sheet["source"] = source
    return sheet


def test_homebrew_attack_notes_show_under_the_damage(
    client: TestClient, dice: FixedDice
) -> None:
    with client.websocket_connect(WS) as gm:
        setup_with(gm, _with_notes())
        dice.face = 15
        card = attack_with(gm, "scim")["roll"]["card"]
        assert card["note"] == "On a hit the target is soaked in ink."
        assert "text" not in card


def test_stat_block_text_stays_in_the_details(client: TestClient, dice: FixedDice) -> None:
    with client.websocket_connect(WS) as gm:
        setup_with(gm, _with_notes("srd-2024_goblin-warrior"))
        dice.face = 15
        card = attack_with(gm, "scim")["roll"]["card"]
        assert card["text"] == "On a hit the target is soaked in ink." and "note" not in card


def test_point_buy_follows_the_game_options() -> None:
    buy = b.quick_build("fighter", 1)
    buy.method = "buy"
    buy.base_scores = buy.base_scores.model_copy(
        update={"str": 17, "dex": 14, "con": 14, "int": 8, "wis": 10, "cha": 8}
    )
    # 13 + 7 + 7 + 0 + 2 + 0 = 29 points: too many and too high for the rule…
    assert {e["choice_id"] for e in b.validate(buy)} == {"abilities"}
    # …fine when the GM allows 17 and 30 points.
    assert b.validate(buy, (17, 30)) == []
    assert "8 to 16" in b.validate(buy, (16, 60))[0]["message"]
    keys = {o.key for o in options.CATALOG}
    assert {"point_buy_max", "point_buy_points"} <= keys
