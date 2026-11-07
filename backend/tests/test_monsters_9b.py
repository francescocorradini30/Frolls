"""Stage 9b: legendary actions of every kind (attacks, saves, spells, text for the GM), the
"can't take this action again until the start of its next turn" limit, Legendary
Resistance in the lair and the monster's spellcasting from its stat block."""

from fastapi.testclient import TestClient

from app import compendium
from app.game.server import server
from app.rules5e import sheet as sheet5e
from tests.conftest import FixedDice
from tests.test_actions import act, fighter
from tests.test_game import WS, join, recv, token
from tests.test_hp_game import monster
from tests.test_journal import create_character
from tests.test_monsters import npc


def wyrm() -> dict:
    sheet = monster(150, ac=18)
    sheet.update(
        legendary_uses=3,
        legendary_resistance=1,
        legendary_resistance_lair=2,
        spellcasting={"ability": "cha", "dc": 15, "attack": 7},
        attacks=[
            {"id": "rend", "name": "Rend", "ability": "none", "to_hit": 8, "damage": "1d8",
             "damage_type": "slashing", "add_modifier": False, "reach": 10},
            {"id": "boom", "name": "Sonic Boom", "kind": "spell", "spell": "srd-2024_shatter",
             "spell_level": 3, "damage": "", "add_modifier": False, "cost": "legendary",
             "once": True, "area": {"shape": "sphere", "size_ft": 10}, "range_normal": 60},
            {"id": "gaze", "name": "Blinding Gaze", "kind": "save", "ability": "none",
             "save": "con", "dc": 14, "damage": "", "add_modifier": False,
             "cost": "legendary", "once": True,
             "effects": [{"to": "targets", "effect": {
                 "name": "Blinded", "rounds": 10,
                 "modifiers": [{"kind": "condition", "types": ["blinded"]}]}}]},
            {"id": "tele", "name": "Deathly Teleport", "kind": "other", "damage": "",
             "cost": "legendary", "notes": "The wyrm teleports up to 60 feet."},
        ],
    )  # fmt: skip
    return sheet


def setup(gm, page: str) -> None:
    create_character(gm, "hero", name="Aria", sheet=fighter())
    create_character(gm, "wyrm", name="Wyrm", sheet=wyrm())
    gm.send_json(
        {
            "type": "obj.create",
            "objects": [
                {**token(page, "h", represents="hero", name="Aria"), "x": 35},
                {**token(page, "w", represents="wyrm", name="Wyrm"), "x": 105},
            ],
        }
    )
    recv(gm, "obj.upsert")


def test_a_legendary_action_for_the_gm_spends_a_use_and_shows_its_text(
    client: TestClient, dice: FixedDice
) -> None:
    with client.websocket_connect(WS) as gm:
        page = join(gm, "gm", "Master", gm=True)["page_id"]
        setup(gm, page)
        before = server.seq
        card = act(gm, "w", "tele")["roll"]["card"]
        assert card["action"] == "Deathly Teleport" and card["rows"] == []
        assert card["text"] == "The wyrm teleports up to 60 feet."
        assert npc("w")["legendary_used"] == 1
        assert server.seq == before + 1


def test_a_legendary_spell_is_cast_without_a_slot_with_the_stat_block_dc(
    client: TestClient, dice: FixedDice
) -> None:
    with client.websocket_connect(WS) as gm:
        page = join(gm, "gm", "Master", gm=True)["page_id"]
        setup(gm, page)
        dice.face = 2
        card = act(gm, "w", "boom", "h")["roll"]["card"]
        assert card["action"] == "Sonic Boom: Shatter (level 3)"
        row = card["rows"][0]
        assert row["token_id"] == "h" and row["dc"] == 15
        # Level 3 Shatter: 4d8 thunder.
        assert sum(d["total"] for d in row["damage"]) == 8
        assert npc("w")["legendary_used"] == 1 and npc("w")["once"] == ["boom"]


def test_once_until_its_next_turn_warns_then_comes_back(
    client: TestClient, dice: FixedDice
) -> None:
    with client.websocket_connect(WS) as gm:
        page = join(gm, "gm", "Master", gm=True)["page_id"]
        setup(gm, page)
        dice.face = 2
        first = act(gm, "w", "gaze", "h")["roll"]["card"]
        assert first["rows"][0]["outcome"] == "failed" and not first.get("warnings")
        again = act(gm, "w", "gaze", "h")["roll"]["card"]
        assert again["warnings"] == [
            "Blinding Gaze can't be taken again until the start of its turn"
        ]
        gm.send_json({"type": "combat.initiative", "token_ids": ["h", "w"]})
        recv(gm, "chat")
        for _ in range(4):
            if server.game.turn_order[0]["object_id"] == "w" and not npc("w")["once"]:
                break
            gm.send_json({"type": "turn.next"})
            recv(gm, "game")
        assert npc("w")["once"] == [] and npc("w")["legendary_used"] == 0


def test_legendary_resistance_in_the_lair(client: TestClient, dice: FixedDice) -> None:
    with client.websocket_connect(WS) as gm:
        page = join(gm, "gm", "Master", gm=True)["page_id"]
        setup(gm, page)
        w = server.objects["w"]
        assert server._legendary_resistance_left(w) == 1
        lair = {"id": "w", "props": {"npc": {"lair": True}}}
        gm.send_json({"type": "obj.update", "patches": [lair]})
        recv(gm, "obj.upsert")
        assert server._legendary_resistance_left(server.objects["w"]) == 2


def test_spell_dc_and_attack_from_the_stat_block() -> None:
    sheet = sheet5e.Sheet.model_validate(
        {"kind": "npc", "spellcasting": {"ability": "cha", "dc": 17, "attack": 9}}
    )
    assert sheet5e.spell_dc(sheet) == 17 and sheet5e.spell_attack(sheet) == 9


def test_compendium_legendary_actions() -> None:
    def attacks(name: str) -> dict[str, dict]:
        entry = next(m for m in compendium.entries("monster").values() if m["name"] == name)
        return {a["name"]: a for a in entry["sheet"]["attacks"]}, entry["sheet"]

    red, sheet = attacks("Adult Red Dragon")
    assert red["Fiery Rays"]["kind"] == "spell" and red["Fiery Rays"]["once"]
    assert red["Fiery Rays"]["spell"] == "srd-2024_scorching-ray"
    assert red["Commanding Presence"]["spell_level"] == 2
    assert sheet["spellcasting"] == {"ability": "cha", "dc": 20, "attack": 12}
    assert sheet["legendary_resistance"] == 3 and sheet["legendary_resistance_lair"] == 4
    lich, _ = attacks("Lich")
    assert lich["Deathly Teleport"]["kind"] == "other"
    assert lich["Disrupt Life"]["cost"] == "legendary" and lich["Disrupt Life"]["once"]
    tarrasque, sheet = attacks("Tarrasque")
    assert {"Onslaught (Claw)", "Onslaught (Tail)"} <= set(tarrasque)
    assert sheet["legendary_resistance"] == 6
    solar, _ = attacks("Solar")
    gaze = solar["Blinding Gaze"]
    assert gaze["kind"] == "save" and gaze["damage"] == "" and gaze["effects"]
    white, _ = attacks("Adult White Dragon")
    fear = white["Frightful Presence"]
    assert fear["dc"] == 14 and fear["ability"] == "cha"
    kraken, _ = attacks("Kraken")
    assert kraken["Storm Bolt (Lightning Strike)"]["cost"] == "legendary"
