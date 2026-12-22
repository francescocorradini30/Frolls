"""Second playtest, rules and imports (stage 17a: B54-B59, B64)."""

from fastapi.testclient import TestClient

from app import compendium
from app.game.server import server
from app.rules5e import build as b
from app.rules5e import sheet as sheet5e
from app.rules5e.sheet import Sheet
from tests.conftest import FixedDice
from tests.test_actions import goblin, next_card
from tests.test_class_features import (
    attack_with,
    big,
    built,
    effect_names,
    fight,
    hp_of,
    setup_with,
)
from tests.test_feat_choices import initiate_fighter
from tests.test_game import WS, join, recv, token
from tests.test_items_11c import P, built_with, scroll
from tests.test_journal import create_character
from tests.test_monsters_9d import escape, statuses
from tests.test_reactions import options, react, wizard
from tests.test_zones import CELL, cast, caster, far, move


def monster(key: str) -> dict:
    found = compendium.get("monster", f"srd-2024_{key}")
    assert found
    return found["sheet"]


def names(sheet: dict) -> dict[str, dict]:
    return {a["name"]: a for a in sheet["attacks"]}


# --- Web: Web Walker and breaking free --------------------------------------------------------


def test_web_walker_ignores_web(client: TestClient, dice: FixedDice) -> None:  # B54
    dice.face = 1
    with client.websocket_connect(WS) as gm:
        setup_with(gm, caster("srd-2024_web", "wizard", 5), monster("giant-spider"))
        move(gm, "g", far())
        cast(gm, "Web", 2, (far() + CELL * 4, 35))
        move(gm, "g", far() + CELL * 4)
        assert "restrained" not in statuses("g")
        holder, effect = next(iter(server._zones(server.objects["b"].page_id)))
        assert not server._zone_affects(holder, effect.zone, server.objects["g"])
        # Only webs: another spell's area still affects it.
        moon = effect.zone.model_copy(update={"spell": {"spell": "srd-2024_moonbeam"}})
        assert server._zone_affects(holder, moon, server.objects["g"])


def test_break_free_from_web_with_athletics(client: TestClient, dice: FixedDice) -> None:  # B55
    sheet = big()
    sheet["abilities"] = {**sheet["abilities"], "str": 10, "dex": 30}
    with client.websocket_connect(WS) as gm:
        setup_with(gm, caster("srd-2024_web", "wizard", 5), sheet)
        move(gm, "g", far())
        cast(gm, "Web", 2, (far() + CELL * 4, 35))
        dice.face = 1
        move(gm, "g", far() + CELL * 4)
        next_card(gm)
        assert "restrained" in statuses("g")
        pc = Sheet.model_validate(server.characters["pc"].sheet)
        dice.face = 2
        row = escape(gm, "g")["rows"][0]
        # Strength (Athletics) only, even with a better Acrobatics, against the spell save DC.
        assert row["dc"] == sheet5e.spell_dc(pc) and row["outcome"] == "failed"
        assert row["total"] == 2 and "Athletics" in str(row["notes"][0])
        dice.face = 20
        row = escape(gm, "g")["rows"][0]
        assert row["outcome"] == "saved" and "restrained" not in statuses("g")


# --- Monsters ---------------------------------------------------------------------------------


def test_multiattacks_in_any_combination() -> None:  # B56
    def steps(key: str) -> list[tuple[str, int]]:
        sheet = monster(key)
        by_id = {a["id"]: a["name"] for a in sheet["attacks"]}
        return [(by_id[s["attack_id"]], s["count"]) for s in sheet["multiattack"]]

    assert steps("bandit-captain") == [("Scimitar", 2)]
    assert steps("scout") == [("Shortsword", 2)]
    assert steps("warrior-veteran") == [("Greatsword", 2)]
    assert steps("djinni") == [("Storm Blade", 3)]


def test_attacks_only_in_the_text_are_buttons() -> None:
    bite = names(monster("giant-rat"))["Bite"]
    assert (bite["to_hit"], bite["damage"], bite["reach"]) == (5, "1d4+3", 5)
    assert names(monster("rat"))["Bite"]["damage"] == "1"
    bolt = names(monster("djinni"))["Storm Bolt"]
    assert bolt["range_normal"] == 120 and bolt["reach"] is None
    assert names(monster("mimic"))["Bite"]["extra_damage"] == [{"formula": "1d8", "type": "acid"}]
    assert names(monster("roper"))["Tentacle"]["damage"] == ""
    # Every attack roll in a stat block has its button.
    for m in compendium.entries("monster").values():
        for part in m["sheet"]["notes"].split("\n\n"):
            if part.startswith("Action — ") and "Attack Roll:" in part:
                name = part.removeprefix("Action — ").split(". ")[0]
                assert name in names(m["sheet"]), f"{m['name']}: {name}"


def test_medium_or_small_creatures_are_medium() -> None:
    captain = monster("bandit-captain")
    assert captain["size"] == "medium" and "natural armor" not in captain["notes"]
    assert monster("kobold-warrior")["size"] == "small"


def test_single_attacks_of_a_multiattack_are_one_action(
    client: TestClient, dice: FixedDice
) -> None:  # B56
    with client.websocket_connect(WS) as gm:
        setup_with(gm, built("fighter", 1), monster("bandit-captain"))
        fight(gm)
        server.game.turn_order.sort(key=lambda e: e["object_id"] != "g")
        used = lambda: next(  # noqa: E731
            e for e in server.game.turn_order if e["object_id"] == "g"
        ).get("used", {})
        attack_with(gm, "Scimitar-0", actor="g", target="b")
        attack_with(gm, "Pistol-0", actor="g", target="b")
        assert used()["action"] is True and "action_extra" not in used()
        attack_with(gm, "Scimitar-0", actor="g", target="b")
        assert used()["action_extra"] == 1


# --- Reactions --------------------------------------------------------------------------------


def test_gm_hit_offers_the_reactions_of_the_target(
    client: TestClient, dice: FixedDice
) -> None:  # B57
    with client.websocket_connect(WS) as gm:
        setup_with(gm, wizard())
        hp = hp_of()
        dice.face = 2
        msg = attack_with(gm, "scim", actor="g", target="b")
        assert msg["roll"]["card"]["rows"][0]["outcome"] == "miss"
        gm.send_json(
            {"type": "combat.override", "card_id": msg["id"], "target_id": "b", "flip": True}
        )
        row = next_card(gm, "chat.update")["roll"]["card"]["rows"][0]
        assert row["outcome"] == "hit" and hp_of() < hp
        react(gm, msg, options(row)["Shield"], 1)
        row = next_card(gm, "chat.update")["roll"]["card"]["rows"][0]
        assert row["outcome"] == "miss" and hp_of() == hp


def test_free_shield_of_magic_initiate(client: TestClient, dice: FixedDice) -> None:  # B58
    build = initiate_fighter(
        list=["Wizard"], casting=["int"], cantrips=["srd-2024_fire-bolt", "srd-2024_light"],
        spell=["srd-2024_shield"],
    )  # fmt: skip
    sheet = b.apply_build(Sheet(), build).model_dump()
    foe = goblin()
    foe["attacks"][0]["to_hit"] = 9
    with client.websocket_connect(WS) as gm:
        setup_with(gm, sheet, foe)
        hp = hp_of()
        msg = attack_with(gm, "scim", actor="g", target="b")
        found = options(msg["roll"]["card"]["rows"][0])
        # A Fighter has no slots: only the free casting.
        assert "Shield" not in found
        free = found["Magic Initiate: Shield"]
        assert free["on"] == "hit_by" and "slots" not in free
        react(gm, msg, free)
        recv(gm, "chat.update")
        assert effect_names("b") == ["Shield"]
        pc = Sheet.model_validate(server.characters["pc"].sheet)
        assert next(r for r in pc.resources if r.name == "Magic Initiate: Shield").used == 1
        # Once per Long Rest.
        msg = attack_with(gm, "scim", actor="g", target="b")
        assert "Magic Initiate: Shield" not in options(msg["roll"]["card"]["rows"][0])
        assert hp_of() <= hp


# --- Spell Scrolls ----------------------------------------------------------------------------


def test_scroll_lists() -> None:  # B59
    druid = Sheet.model_validate(built("druid", 3))
    assert not b.on_spell_list(druid, P + "lightning-bolt")
    assert b.on_spell_list(druid, P + "moonbeam")
    # A hand-made sheet: nothing to check it against.
    assert b.on_spell_list(Sheet(), P + "lightning-bolt")


def read(ws) -> None:
    sheet = Sheet.model_validate(server.characters["pc"].sheet)
    spell = next(s for s in sheet.spells if s.item == "sc")
    ws.send_json({"type": "combat.act", "actor_id": "b",
                  "action": {"kind": "spell", "id": spell.id},
                  "targets": [{"id": "g"}], "point": {"x": 105, "y": 35}})  # fmt: skip


def test_player_cant_read_a_scroll_off_the_list(client: TestClient, dice: FixedDice) -> None:
    with client.websocket_connect(WS) as gm, client.websocket_connect(WS) as pl:
        page = join(gm, "gm", "Master", gm=True)["page_id"]
        join(pl, "p1", "Marco")
        create_character(gm, "pc", name="Hero", sheet=built_with("druid", 3, scroll("fireball")))
        create_character(gm, "gob", name="Goblin", sheet=big())
        hero = token(page, "b", represents="pc", name="Hero")
        hero["props"]["controlled_by"] = ["p1"]
        gm.send_json({"type": "obj.create", "objects": [
            {**hero, "x": 35}, {**token(page, "g", represents="gob", name="Goblin"), "x": 105},
        ]})  # fmt: skip
        recv(pl, "obj.upsert")
        read(pl)
        assert "is not on Hero's spell list" in recv(pl, "error")["detail"]
        inventory = Sheet.model_validate(server.characters["pc"].sheet).inventory
        assert any(i.id == "sc" for i in inventory)
        # The GM may, with a warning; the check for the level shows on the card.
        dice.face = 19
        read(gm)
        card = next_card(gm)["roll"]["card"]
        assert any("spell list" in w for w in card["warnings"])
        assert any(n.startswith("Scroll read") and "DC 13" in n for n in card["notes"])


def test_thief_reads_any_scroll(client: TestClient, dice: FixedDice) -> None:
    sheet = built_with("rogue", 13, scroll("fireball"))
    ref = "srd-2024_rogue_thief_use-magic-device"
    assert any(f.get("ref") == ref for f in sheet["features"])
    with client.websocket_connect(WS) as gm:
        setup_with(gm, sheet, big())
        dice.face = 19
        read(gm)
        card = next_card(gm)["roll"]["card"]
        assert not card.get("warnings")
        assert any(n.startswith("Scroll read") for n in card["notes"])


# --- The sheet's save column ------------------------------------------------------------------


def test_saves_shown_with_item_bonuses(client: TestClient, dice: FixedDice) -> None:  # B64
    from tests.test_items_11b import item

    plain = sheet5e.derive(built_with("druid", 3))
    cloak = item(P + "cloak-of-protection", "cl", equipped=True, attuned=True)
    worn = sheet5e.derive(built_with("druid", 3, cloak))
    assert worn["saves"] == {a: n + 1 for a, n in plain["saves"].items()}
    assert worn["skills"] == plain["skills"]
    stone = item(P + "stone-of-good-luck-luckstone", "st", equipped=True, attuned=True)
    lucky = sheet5e.derive(built_with("druid", 3, stone))
    assert lucky["skills"]["perception"] == plain["skills"]["perception"] + 1
    assert lucky["passive_perception"] == plain["passive_perception"] + 1
    # What the sheet shows is what the roll adds.
    with client.websocket_connect(WS) as gm:
        setup_with(gm, built_with("druid", 3, cloak))
        _, _, result = server._roll_save(server.objects["b"], "wis", 10)
        assert result["total"] == 10 + worn["saves"]["wis"]
