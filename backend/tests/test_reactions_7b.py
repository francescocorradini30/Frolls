"""Counterspell (rules depth stage 7b): a spell card offers it to the enemies within range;
on a failed save the first spell is undone by merge, its action stays spent, its slot comes
back. One undo step puts the first spell back."""

from fastapi.testclient import TestClient

from app import compendium
from app.game.server import server
from app.rules5e.sheet import Sheet
from tests.conftest import FixedDice
from tests.test_actions import goblin, next_card
from tests.test_class_features import (
    big,
    built,
    fight,
    gob_hp,
    next_turn,
    setup_with,
    slots_used,
)
from tests.test_class_features_5c import with_spell
from tests.test_game import WS, recv


def mage(**extra) -> dict:
    """A tough goblin that knows Counterspell, with one level 3 slot."""
    sheet = big(**extra)
    entry = compendium.get("spell", "srd-2024_counterspell")
    sheet["spells"] = [{**entry["spell"], "id": "counter", "ref": entry["key"]}]
    sheet["spellcasting"] = {"ability": "int", "slots": {"3": {"max": 1, "used": 0}}}
    return sheet


def wizard() -> dict:
    return with_spell(built("wizard", 3), "srd-2024_thunderwave", "wizard")


def thunderwave(gm) -> dict:
    sheet = Sheet.model_validate(server.characters["pc"].sheet)
    spell = next(s for s in sheet.spells if s.name == "Thunderwave")
    gm.send_json(
        {"type": "combat.act", "actor_id": "b",
         "action": {"kind": "spell", "id": spell.id, "slot": 1}, "targets": [{"id": "g"}]}
    )  # fmt: skip
    return next_card(gm)


def counter(gm, msg: dict) -> None:
    gm.send_json(
        {"type": "combat.option", "card_id": msg["id"], "target_id": "b",
         "feature_id": "counter", "slot": 3}
    )  # fmt: skip


def gob_slots() -> int:
    return server.characters["gob"].sheet["spellcasting"]["slots"]["3"]["used"]


def updated_card(gm, card_id: int) -> dict:
    for _ in range(10):
        msg = recv(gm, "chat.update")["message"]
        if msg["id"] == card_id:
            return msg["roll"]["card"]
    raise AssertionError("no update")


def test_counterspell_undoes_the_spell(client: TestClient, dice: FixedDice) -> None:
    with client.websocket_connect(WS) as gm:
        # DC 8 + 2 + 5 = 15 against the wizard's Constitution save of 10 + 1 or so.
        setup_with(gm, wizard(), mage(abilities={"str": 8, "dex": 14, "con": 10, "int": 20,
                                                  "wis": 8, "cha": 8}))  # fmt: skip
        fight(gm)
        msg = thunderwave(gm)
        card = msg["roll"]["card"]
        option = card["options"][0]
        assert option["name"] == "Counterspell" and option["by"] == "g" and option["at"] == "b"
        assert gob_hp() < 200 and slots_used(1) == 1
        counter(gm, msg)
        reply = next_card(gm)["roll"]["card"]
        assert reply["actor_id"] == "g" and reply["rows"][0]["outcome"] == "failed"
        first = updated_card(gm, msg["id"])
        assert first["countered"]["by"] == "Goblin 1" and "options" not in first
        # The thunder is gone, the slot is back; the action stays spent.
        assert gob_hp() == 200 and slots_used(1) == 0 and gob_slots() == 1
        entries = {e["object_id"]: e for e in server.game.turn_order}
        assert entries["b"]["used"]["action"] and entries["g"]["used"]["reaction"]
        # Nothing more can be done with the countered card.
        counter(gm, msg)
        assert "countered" in recv(gm, "error")["detail"]


def test_counterspell_fails_on_a_save(client: TestClient, dice: FixedDice) -> None:
    dice.face = 20
    with client.websocket_connect(WS) as gm:
        setup_with(gm, wizard(), mage())
        msg = thunderwave(gm)
        hp = gob_hp()
        counter(gm, msg)
        reply = next_card(gm)["roll"]["card"]
        assert reply["rows"][0]["outcome"] == "saved"
        first = updated_card(gm, msg["id"])
        assert not first.get("countered") and "options" not in first
        assert gob_hp() == hp and slots_used(1) == 1 and gob_slots() == 1


def test_undoing_the_counterspell_puts_the_spell_back(
    client: TestClient, dice: FixedDice
) -> None:
    with client.websocket_connect(WS) as gm:
        setup_with(gm, wizard(), mage(abilities={"str": 8, "dex": 14, "con": 10, "int": 20,
                                                  "wis": 8, "cha": 8}))  # fmt: skip
        msg = thunderwave(gm)
        hp = gob_hp()
        counter(gm, msg)
        reply = next_card(gm)
        updated_card(gm, msg["id"])
        assert gob_hp() == 200
        gm.send_json({"type": "combat.undo", "card_id": reply["id"]})
        first = updated_card(gm, msg["id"])
        assert msg["id"] and first["countered"]["seq"] in first["undone_seqs"]
        assert gob_hp() == hp and slots_used(1) == 1 and gob_slots() == 0


def test_no_counterspell_out_of_range_or_for_allies(client: TestClient, dice: FixedDice) -> None:
    with client.websocket_connect(WS) as gm:
        setup_with(gm, wizard(), mage())
        gm.send_json({"type": "obj.update", "patches": [{"id": "g", "x": 105 + 70 * 13}]})
        recv(gm, "obj.upsert")
        assert "options" not in thunderwave(gm)["roll"]["card"]
        ally = {"id": "g", "x": 105, "props": {"disposition": "party"}}
        gm.send_json({"type": "obj.update", "patches": [ally]})
        recv(gm, "obj.upsert")
        assert "options" not in thunderwave(gm)["roll"]["card"]


def ready(gm, kind: str, id_: str, slot: int | None = None) -> dict:
    gm.send_json(
        {"type": "combat.act", "actor_id": "b", "action": {"kind": "standard", "id": "ready"},
         "ready": {"kind": kind, "id": id_, "slot": slot}, "trigger": "the goblin comes close"}
    )  # fmt: skip
    return next_card(gm)["roll"]["card"]


def hero_entry() -> dict:
    return next(e for e in server.game.turn_order if e["object_id"] == "b")


def test_ready_an_attack_and_release_it(client: TestClient, dice: FixedDice) -> None:
    with client.websocket_connect(WS) as gm:
        setup_with(gm, goblin(), big())
        fight(gm)
        card = ready(gm, "attack", "scim")
        assert "the goblin comes close" in card["rows"][0]["effect"]
        assert hero_entry()["ready"]["name"] == "Scimitar" and hero_entry()["used"]["action"]
        next_turn(gm)
        gm.send_json(
            {"type": "combat.act", "actor_id": "b", "action": {"kind": "attack", "id": "scim"},
             "targets": [{"id": "g"}], "readied": True}
        )  # fmt: skip
        hit = next_card(gm)["roll"]["card"]
        assert hit["rows"][0]["token_id"] == "g"
        assert "ready" not in hero_entry() and hero_entry()["used"]["reaction"]
        # Nothing left to release.
        gm.send_json(
            {"type": "combat.act", "actor_id": "b", "action": {"kind": "attack", "id": "scim"},
             "targets": [{"id": "g"}], "readied": True}
        )  # fmt: skip
        assert "nothing readied" in recv(gm, "error")["detail"]


def test_a_readied_spell_holds_concentration_and_lapses(
    client: TestClient, dice: FixedDice
) -> None:
    with client.websocket_connect(WS) as gm:
        setup_with(gm, wizard(), big())
        fight(gm)
        sheet = Sheet.model_validate(server.characters["pc"].sheet)
        spell = next(s for s in sheet.spells if s.name == "Thunderwave")
        ready(gm, "spell", spell.id, 1)
        assert slots_used(1) == 1
        assert server.objects["b"].props["concentrating"]["name"] == "Thunderwave"
        next_turn(gm)
        next_turn(gm)
        # Back to the wizard's turn: the spell is lost, the slot stays spent.
        assert "ready" not in hero_entry() and slots_used(1) == 1
        assert not server.objects["b"].props.get("concentrating")


def test_releasing_a_readied_spell_casts_it_free(client: TestClient, dice: FixedDice) -> None:
    with client.websocket_connect(WS) as gm:
        setup_with(gm, wizard(), big())
        fight(gm)
        sheet = Sheet.model_validate(server.characters["pc"].sheet)
        spell = next(s for s in sheet.spells if s.name == "Thunderwave")
        ready(gm, "spell", spell.id, 1)
        next_turn(gm)
        gm.send_json(
            {"type": "combat.act", "actor_id": "b", "action": {"kind": "spell", "id": spell.id},
             "targets": [{"id": "g"}], "readied": True}
        )  # fmt: skip
        card = next_card(gm)["roll"]["card"]
        assert card["rows"][0]["token_id"] == "g" and gob_hp() < 200
        assert slots_used(1) == 1 and not server.objects["b"].props.get("concentrating")
        assert hero_entry()["used"]["reaction"]
