"""Stage 9c: spellcasting monsters. The spells of a stat block (at will, X per day, the
Bonus Action and Reaction spells) are on the sheet without slots, each token with its own
uses, back on a Long Rest; reactions such as Shield work with them."""

from fastapi.testclient import TestClient

from app import compendium
from app.game.server import server
from app.rules5e.build import expand_spells
from tests.conftest import FixedDice
from tests.test_actions import next_card
from tests.test_class_features import attack_with, fight, setup_with, tough
from tests.test_game import WS, join, recv, token
from tests.test_monsters import npc
from tests.test_reactions import options


def monster_sheet(name: str) -> dict:
    entry = next(m for m in compendium.entries("monster").values() if m["name"] == name)
    sheet = dict(entry["sheet"])
    sheet["spells"] = expand_spells(sheet.get("spells") or [])
    return sheet


def cast(gm, actor: str, spell_id: str, *targets: str) -> dict:
    gm.send_json(
        {"type": "combat.act", "actor_id": actor, "action": {"kind": "spell", "id": spell_id},
         "targets": [{"id": t} for t in targets]}
    )  # fmt: skip
    return next_card(gm)["roll"]["card"]


def spells_of(name: str) -> dict[str, dict]:
    entry = next(m for m in compendium.entries("monster").values() if m["name"] == name)
    return {s["id"]: s for s in entry["sheet"].get("spells") or []}


def test_compendium_spell_lists() -> None:
    mage = spells_of("Mage")
    assert mage["S-fireball"] == {"id": "S-fireball", "ref": "srd-2024_fireball", "per_day": 2}
    assert mage["S-mage-hand"]["per_day"] == 0
    # Protective Magic and the Bonus Action Misty Step, 3/Day each.
    assert mage["S-shield"]["per_day"] == 3 and mage["S-counterspell"]["per_day"] == 3
    assert mage["S-misty-step"]["per_day"] == 3
    # Divine Aid: Bless with a Bonus Action.
    assert spells_of("Priest")["S-bless"]["cost"] == "bonus"
    assert spells_of("Pit Fiend")["S-fireball"]["cast_level"] == 5
    imp = next(m for m in compendium.entries("monster").values() if m["name"] == "Imp")
    assert imp["sheet"]["spellcasting"]["ability"] == "cha"
    assert spells_of("Imp")["S-invisibility"]["per_day"] == 0


def test_placed_monsters_get_the_whole_spell(client: TestClient) -> None:
    with client.websocket_connect(WS) as gm:
        join(gm, "gm", "Master", gm=True)
        key = next(k for k, m in compendium.entries("monster").items() if m["name"] == "Mage")
        gm.send_json({"type": "compendium.add_monster", "key": key, "rid": "r"})
        added = recv(gm, "compendium.added")
        sheet = server.characters[added["character_id"]].sheet
        fireball = next(s for s in sheet["spells"] if s["id"] == "S-fireball")
        assert fireball["name"] == "Fireball" and fireball["damage"] == "8d6"
        assert fireball["per_day"] == 2 and fireball["level"] == 3


def test_x_per_day_spells_need_no_slot_and_each_token_counts_its_own(
    client: TestClient, dice: FixedDice
) -> None:
    with client.websocket_connect(WS) as gm:
        setup_with(gm, tough(), monster_sheet("Mage"))
        dice.face = 1
        first = cast(gm, "g", "S-fireball", "b")
        assert first["rows"][0]["dc"] == 14 and not first.get("warnings")
        assert npc("g")["uses"] == {"S-fireball": 1}
        cast(gm, "g", "S-fireball", "b")
        third = cast(gm, "g", "S-fireball", "b")
        assert third["warnings"] == ["Fireball: no uses left (2/day)"]
        # Another mage has its own uses.
        page = server.objects["g"].page_id
        gm.send_json(
            {"type": "obj.create",
             "objects": [{**token(page, "g2", represents="gob", name="Mage 2"), "x": 245}]}
        )  # fmt: skip
        recv(gm, "obj.upsert")
        cast(gm, "g2", "S-fireball", "b")
        assert npc("g2")["uses"] == {"S-fireball": 1}
        # A Long Rest gives them back.
        gm.send_json({"type": "sheet.rest", "character_id": "gob", "kind": "long"})
        recv(gm, "chat")
        assert npc("g")["uses"] == {} and npc("g2")["uses"] == {}


def test_at_will_spells_are_not_counted(client: TestClient, dice: FixedDice) -> None:
    sheet = monster_sheet("Mage")
    for s in sheet["spells"]:
        if s["id"] == "S-fireball":
            s["per_day"] = 0
    with client.websocket_connect(WS) as gm:
        setup_with(gm, tough(), sheet)
        dice.face = 1
        for _ in range(3):
            assert not cast(gm, "g", "S-fireball", "b").get("warnings")
        assert not npc("g").get("uses")


def test_a_bonus_action_spell_spends_the_bonus_action(client: TestClient, dice: FixedDice) -> None:
    with client.websocket_connect(WS) as gm:
        setup_with(gm, tough(), monster_sheet("Priest"))
        fight(gm)
        cast(gm, "g", "S-bless", "g")
        entry = next(e for e in server.game.turn_order if e["object_id"] == "g")
        assert entry["used"].get("bonus_action") and not entry["used"].get("action")


def test_shield_from_protective_magic_uses_a_use_not_a_slot(
    client: TestClient, dice: FixedDice
) -> None:
    with client.websocket_connect(WS) as gm:
        setup_with(gm, tough(), monster_sheet("Mage"))
        dice.face = 5  # 5 + 10 = 15 against AC 15: a hit, then AC 20 with Shield.
        msg = attack_with(gm, "scim")
        row = msg["roll"]["card"]["rows"][0]
        assert row["outcome"] == "hit"
        shield = options(row)["Shield"]
        assert shield["by"] == "g" and shield["slots"] == [1]
        gm.send_json(
            {"type": "combat.option", "card_id": msg["id"], "target_id": "g",
             "feature_id": shield["id"], "row": 0, "slot": 1}
        )  # fmt: skip
        updated = recv(gm, "chat.update")["message"]["roll"]["card"]["rows"][0]
        assert updated["outcome"] == "miss"
        assert npc("g")["uses"] == {"S-shield": 1}
