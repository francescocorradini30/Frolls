"""Effects, concentration and spells through the game server."""

from fastapi.testclient import TestClient

from app.game.server import server
from tests.conftest import FixedDice
from tests.test_game import WS, join, recv, token
from tests.test_hp_game import monster, pc
from tests.test_journal import create_character


def caster_sheet() -> dict:
    sheet = pc(20)
    sheet.update(
        level=5,
        abilities={**sheet["abilities"], "wis": 16, "con": 14},
        save_proficiencies=["con"],
        spellcasting={
            "ability": "wis",
            "slots": {"1": {"max": 2, "used": 0}, "3": {"max": 1, "used": 0}},
        },
        spells=[
            {"id": "bless", "name": "Bless", "level": 1, "concentration": True, "effect": "bless"},
            {
                "id": "fb",
                "name": "Fire Bolt",
                "level": 0,
                "attack": True,
                "damage": "1d10",
                "damage_type": "fire",
            },
            {
                "id": "ball",
                "name": "Fireball",
                "level": 3,
                "save": "dex",
                "damage": "8d6",
                "damage_type": "fire",
                "upcast": "1d6",
            },
            {
                "id": "hold",
                "name": "Hold Person",
                "level": 2,
                "save": "wis",
                "concentration": True,
                "effect": "hold_person",
            },
        ],
    )
    return sheet


def setup(gm, page: str) -> None:
    create_character(gm, "cleric", name="Cleric", sheet=caster_sheet())
    create_character(gm, "ally", name="Ally", sheet=pc(20))
    create_character(gm, "ogre", name="Ogre", sheet=monster(100, ac=11))
    gm.send_json(
        {
            "type": "obj.create",
            "objects": [
                {**token(page, "c", represents="cleric", name="Cleric"), "x": 35},
                {**token(page, "a", represents="ally", name="Ally"), "x": 105},
                {**token(page, "o", represents="ogre", name="Ogre"), "x": 175},
            ],
        }
    )
    recv(gm, "obj.upsert")


def card(gm) -> dict:
    msg = recv(gm, "chat")["message"]
    while not (msg.get("roll") or {}).get("template"):
        msg = recv(gm, "chat")["message"]  # turn dividers, combat cards
    return {
        "title": msg["roll"]["template"]["title"],
        **dict(msg["roll"]["template"]["fields"]),
        "_msg": msg,
    }


def combat_card(ws, starts: str, kind: str = "chat") -> dict:
    """The next combat card whose action starts with `starts`."""
    for _ in range(30):
        msg = recv(ws, kind)["message"]
        card = (msg.get("roll") or {}).get("card")
        if card and card["action"].startswith(starts):
            return {**card, "_msg": msg}
    raise AssertionError(f"no card {starts}")


def card_titled(gm, title: str) -> dict:
    """The next chat card with this title (other cards may come first)."""
    for _ in range(20):
        found = card(gm)
        if found["title"] == title:
            return found
    raise AssertionError(f"no card {title}")


def effects(oid: str) -> list[str]:
    return [e["name"] for e in server.objects[oid].props.get("effects") or []]


def statuses(oid: str) -> list[str]:
    return server.objects[oid].props.get("statuses") or []


def test_bless_from_a_spell_concentrates_and_adds_a_d4(client: TestClient, dice: FixedDice) -> None:
    with client.websocket_connect(WS) as gm:
        page = join(gm, "gm", "Master", gm=True)["page_id"]
        setup(gm, page)
        gm.send_json(
            {
                "type": "sheet.cast",
                "character_id": "cleric",
                "spell_id": "bless",
                "token_id": "c",
                "target_ids": ["c", "a"],
            }
        )
        cast = combat_card(gm, "Bless")
        assert [r["outcome"] for r in cast["rows"]] == ["affected", "affected"]
        assert effects("a") == ["Bless"] and effects("c") == ["Bless"]
        assert "concentrating" in statuses("c")
        assert server.characters["cleric"].sheet["spellcasting"]["slots"]["1"]["used"] == 1
        # One concentration only: casting doesn't end it right away.
        assert server.objects["c"].props["concentrating"] == {"name": "Bless"}

        gm.send_json(
            {
                "type": "sheet.roll",
                "character_id": "ally",
                "roll": "save",
                "key": "wis",
                "token_id": "a",
            }
        )
        assert card(gm)["_msg"]["roll"]["inline"][0]["expression"] == "1d20+1d4"


def test_damage_breaks_concentration_and_its_effects(client: TestClient, dice: FixedDice) -> None:
    with client.websocket_connect(WS) as gm:
        page = join(gm, "gm", "Master", gm=True)["page_id"]
        setup(gm, page)
        gm.send_json(
            {"type": "effect.apply", "token_ids": ["a"], "preset": "bless", "source_id": "c"}
        )
        recv(gm, "chat")
        dice.face = 2  # Constitution save 2 + 5 = 7 against DC 10
        gm.send_json({"type": "combat.apply", "token_ids": ["c"], "amount": 6})
        card_titled(gm, "Cleric loses concentration")
        assert effects("a") == [] and "concentrating" not in statuses("c")


def test_incapacitated_ends_concentration(client: TestClient) -> None:
    with client.websocket_connect(WS) as gm:
        page = join(gm, "gm", "Master", gm=True)["page_id"]
        setup(gm, page)
        gm.send_json(
            {"type": "effect.apply", "token_ids": ["a"], "preset": "bless", "source_id": "c"}
        )
        recv(gm, "chat")
        gm.send_json(
            {
                "type": "obj.update",
                "patches": [{"id": "c", "props": {"statuses": ["concentrating", "stunned"]}}],
            }
        )
        assert card(gm)["Why"] == "stunned" and effects("a") == []


def test_shield_raises_ac_until_the_start_of_the_next_turn(
    client: TestClient, dice: FixedDice
) -> None:
    with client.websocket_connect(WS) as gm:
        page = join(gm, "gm", "Master", gm=True)["page_id"]
        setup(gm, page)
        gm.send_json({"type": "combat.initiative", "token_ids": ["a", "o"]})
        recv(gm, "chat")
        gm.send_json(
            {"type": "effect.apply", "token_ids": ["a"], "preset": "shield", "source_id": "a"}
        )
        recv(gm, "chat")
        assert effects("a") == ["Shield"]
        # Ally (initiative 10) then Ogre; Shield ends when the Ally's next turn starts.
        gm.send_json({"type": "turn.next"})
        recv(gm, "game")
        assert effects("a") == ["Shield"]
        gm.send_json({"type": "turn.next"})
        assert card(gm)["Ally"] == "Shield ends"
        assert effects("a") == []


def test_hold_person_on_a_failed_save_then_repeated_saves(
    client: TestClient, dice: FixedDice
) -> None:
    with client.websocket_connect(WS) as gm:
        page = join(gm, "gm", "Master", gm=True)["page_id"]
        setup(gm, page)
        gm.send_json({"type": "combat.initiative", "token_ids": ["o", "c"]})
        recv(gm, "chat")
        dice.face = 3
        server.characters["cleric"].sheet["spellcasting"]["slots"]["2"] = {"max": 1, "used": 0}
        gm.send_json(
            {
                "type": "sheet.cast",
                "character_id": "cleric",
                "spell_id": "hold",
                "slot": 2,
                "token_id": "c",
                "target_ids": ["o"],
            }
        )
        row = combat_card(gm, "Hold Person")["rows"][0]
        assert row["outcome"] == "failed" and row["total"] == 3 and row["dc"] == 14
        assert row["effect"] == "Hold Person"
        assert effects("o") == ["Hold Person"] and "paralyzed" in statuses("o")
        # The Ogre's turn ends: it repeats the save and shakes it off.
        dice.face = 20
        order = [e["object_id"] for e in server.game.turn_order]
        if order[0] != "o":
            gm.send_json({"type": "turn.next"})
            recv(gm, "game")
        gm.send_json({"type": "turn.next"})
        repeat = card(gm)
        while repeat["title"] != "Effects":
            repeat = card(gm)
        assert "it ends" in repeat["Ogre"]
        assert effects("o") == [] and "paralyzed" not in statuses("o")


def test_fireball_uses_a_slot_and_halves_on_a_success(client: TestClient, dice: FixedDice) -> None:
    with client.websocket_connect(WS) as gm:
        page = join(gm, "gm", "Master", gm=True)["page_id"]
        setup(gm, page)
        dice.face = 14
        gm.send_json(
            {
                "type": "sheet.cast",
                "character_id": "cleric",
                "spell_id": "ball",
                "token_id": "c",
                "target_ids": ["o", "a"],
            }
        )
        cast = combat_card(gm, "Fireball")
        assert cast["save"]["dc"] == 14 and cast["save"]["ability"] == "dex"
        rows = {r["name"]: r for r in cast["rows"]}
        # Damage rolled once (d6s show 6: 48); the Ogre saves on 14 and takes half.
        assert rows["Ogre"]["outcome"] == "saved" and rows["Ogre"]["taken"] == 24
        assert server.objects["o"].props["bar1"]["value"] == 76
        gm.send_json(
            {"type": "sheet.cast", "character_id": "cleric", "spell_id": "ball", "token_id": "c"}
        )
        assert recv(gm, "error")["detail"] == "no level 3 spell slots left"


def test_cantrips_grow_with_level(client: TestClient, dice: FixedDice) -> None:
    with client.websocket_connect(WS) as gm:
        page = join(gm, "gm", "Master", gm=True)["page_id"]
        setup(gm, page)
        dice.face = 15
        gm.send_json(
            {
                "type": "sheet.cast",
                "character_id": "cleric",
                "spell_id": "fb",
                "token_id": "c",
                "target_ids": ["o"],
            }
        )
        cast = combat_card(gm, "Fire Bolt")
        # Level 5: two d10.
        assert cast["_msg"]["roll"]["inline"][1]["expression"] == "2d10"


def test_players_roll_their_own_saves(client: TestClient, dice: FixedDice) -> None:
    with client.websocket_connect(WS) as gm, client.websocket_connect(WS) as pl:
        page = join(gm, "gm", "Master", gm=True)["page_id"]
        join(pl, "p1", "Aria")
        setup(gm, page)
        gm.send_json(
            {"type": "obj.update", "patches": [{"id": "a", "props": {"controlled_by": ["p1"]}}]}
        )
        recv(gm, "obj.upsert")
        dice.face = 5  # Ogre fails; 8d6 = 40
        gm.send_json(
            {
                "type": "sheet.cast",
                "character_id": "cleric",
                "spell_id": "ball",
                "token_id": "c",
                "target_ids": ["o", "a"],
            }
        )
        cast = combat_card(pl, "Fireball")
        rows = {r["name"]: r for r in cast["rows"]}
        assert rows["Ogre"]["outcome"] == "failed" and rows["Ally"]["outcome"] == "pending"
        assert server.characters["ally"].sheet["hp"]["current"] == 20

        dice.face = 18  # the player's save succeeds: half damage (40 // 2 = 20)
        pl.send_json({"type": "combat.roll", "card_id": cast["_msg"]["id"], "token_id": "a"})
        updated = combat_card(pl, "Fireball", "chat.update")
        ally = next(r for r in updated["rows"] if r["name"] == "Ally")
        assert ally["outcome"] == "saved" and ally["taken"] == 20
        assert server.characters["ally"].sheet["hp"]["current"] == 0
        # Undo of the card takes back both the Ogre's damage and the player's.
        gm.send_json({"type": "combat.undo", "card_id": cast["_msg"]["id"]})
        while not combat_card(gm, "Fireball", "chat.update").get("undone_by"):
            pass
        assert server.characters["ally"].sheet["hp"]["current"] == 20
        assert server.objects["o"].props["bar1"]["value"] == 100


def test_custom_effect_triggers_ongoing_damage_and_a_save_that_ends_it(
    client: TestClient, dice: FixedDice
) -> None:
    """A homebrew effect made only of data: fire damage at the start of the bearer's turn,
    halved by a Constitution save that also ends it; resistance from a modifier."""
    with client.websocket_connect(WS) as gm:
        page = join(gm, "gm", "Master", gm=True)["page_id"]
        setup(gm, page)
        gm.send_json({"type": "combat.initiative", "token_ids": ["o", "a"]})
        recv(gm, "chat")
        burning = {
            "name": "Burning",
            "modifiers": [{"kind": "resist", "types": ["cold"]}],
            "triggers": [
                {
                    "on": "turn_start",
                    "save": {"ability": "con", "dc": 12},
                    "damage": "2d6",
                    "damage_type": "fire",
                    "half": True,
                    "end_on_save": True,
                }
            ],
        }
        gm.send_json({"type": "effect.apply", "token_ids": ["o"], "effect": burning})
        recv(gm, "chat")
        assert effects("o") == ["Burning"]

        def ogre_turn_starts() -> dict:
            order = [e["object_id"] for e in server.game.turn_order]
            for _ in range(2 if order[0] == "o" else 1):
                gm.send_json({"type": "turn.next"})
            return card_titled(gm, "Effects")

        dice.face = 2  # the save fails (2), full damage (2d6 = 4)
        line = ogre_turn_starts()["Ogre"]
        assert line == "Burning: Constitution DC 12 save 2 ✗ failure → 4 damage"
        assert server.objects["o"].props["bar1"]["value"] == 96
        assert effects("o") == ["Burning"]
        dice.face = 12  # the save succeeds (12): half of 2d6 (12) = 6, and it ends
        line = ogre_turn_starts()["Ogre"]
        assert line == "Burning: Constitution DC 12 save 12 ✓ success → 6 damage → it ends"
        assert server.objects["o"].props["bar1"]["value"] == 90
        assert effects("o") == []


def cast(gm, spell: dict, targets: list[str], slot: int | None = None) -> dict:
    """Put `spell` on the cleric's sheet and cast it from token "c"."""
    sheet = caster_sheet()
    if all(s["id"] != spell["id"] for s in server.characters["cleric"].sheet["spells"]):
        sheet["spells"].append(spell)
        gm.send_json({"type": "char.update", "id": "cleric", "patch": {"sheet": sheet}})
        recv(gm, "journal.upsert")
    gm.send_json(
        {"type": "sheet.cast", "character_id": "cleric", "spell_id": spell["id"],
         "token_id": "c", "target_ids": targets, **({"slot": slot} if slot else {})}
    )  # fmt: skip
    return combat_card(gm, spell["name"])


def test_a_self_effect_lands_on_the_caster_without_targets(
    client: TestClient, dice: FixedDice
) -> None:
    from app.rules5e.effects import PRESETS

    shield = {"id": "sh", "name": "Shield", "level": 1, "casting_time": "reaction", "range_ft": 0,
              "effects": [{"to": "self", "effect": PRESETS["shield"].model_dump()}]}  # fmt: skip
    with client.websocket_connect(WS) as gm:
        page = join(gm, "gm", "Master", gm=True)["page_id"]
        setup(gm, page)
        row = cast(gm, shield, [])["rows"][0]
        assert row["outcome"] == "affected" and row["token_id"] == "c"
        assert effects("c") == ["Shield"]


def test_targets_limit_grows_with_the_slot(client: TestClient, dice: FixedDice) -> None:
    from app.rules5e.effects import PRESETS

    bless = {"id": "bl", "name": "Blessing", "level": 1, "concentration": True, "targets": 1,
             "upcast_targets": 1,
             "effects": [{"effect": PRESETS["bless"].model_dump()}]}  # fmt: skip
    with client.websocket_connect(WS) as gm:
        page = join(gm, "gm", "Master", gm=True)["page_id"]
        setup(gm, page)
        first = cast(gm, bless, ["c", "a"])
        assert first["warnings"] == ["Blessing targets up to 1 creatures"]
        # Never blocks the table: both are blessed anyway.
        assert effects("a") == ["Bless"] and effects("c") == ["Bless"]
        # A level 3 slot: two more targets.
        assert "warnings" not in cast(gm, bless, ["c", "a", "o"], slot=3)


def test_an_attack_spell_effect_needs_a_hit(client: TestClient, dice: FixedDice) -> None:
    from app.rules5e.effects import PRESETS

    ray = {"id": "ray", "name": "Fear Ray", "level": 0, "attack": True, "damage": "1d4",
           "damage_type": "psychic",
           "effects": [{"effect": PRESETS["frightened"].model_dump()}]}  # fmt: skip
    with client.websocket_connect(WS) as gm:
        page = join(gm, "gm", "Master", gm=True)["page_id"]
        setup(gm, page)
        dice.face = 1
        assert cast(gm, ray, ["o"])["rows"][0]["outcome"] == "critical miss"
        assert effects("o") == []
        dice.face = 15
        row = cast(gm, ray, ["o"])["rows"][0]
        assert row["outcome"] == "hit" and row["effect"] == "Frightened"
        assert effects("o") == ["Frightened"]
        # The repeated save takes the caster's spell DC.
        assert server.objects["o"].props["effects"][0]["triggers"][0]["save"]["dc"] == 14
