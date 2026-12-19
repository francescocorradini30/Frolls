"""Rules depth stage 11b: wondrous items. Spells cast from items with their charges, item
reactions on combat cards (Ring of Evasion), score bonuses, a Speed floor, Bracers of Defense,
the Periapt of Wound Closure and the Cloak of Displacement."""

from fastapi.testclient import TestClient

from app import compendium
from app.game.server import server
from app.rules5e import build as build5e
from app.rules5e import effects as effects5e
from app.rules5e import modifiers as mods5e
from app.rules5e.describe import item as describe_item
from app.rules5e.sheet import Item, Sheet, item_effects
from tests.conftest import FixedDice
from tests.test_actions import next_card
from tests.test_class_features import big, built, built_with, goblin, setup_with
from tests.test_game import WS, join, recv
from tests.test_hp_game import apply, place
from tests.test_inventory import item
from tests.test_journal import create_character
from tests.test_spell_audit import cast

P = "srd-2024_"


def pc_sheet() -> Sheet:
    return Sheet.model_validate(server.characters["pc"].sheet)


def charges_used(item_id: str) -> int:
    return next(i for i in pc_sheet().inventory if i.id == item_id).charges.used


# --- Passives ----------------------------------------------------------------------------------


def test_bracers_of_defense_only_without_armor_and_shield() -> None:
    bracers = item(P + "bracers-of-defense", "br", equipped=True, attuned=True)
    bare = Sheet(inventory=[bracers])
    assert [m.value for e in item_effects(bare) for m in e.modifiers] == [2]
    shield = item(P + "shield", "sh", equipped=True)
    assert not [m for e in item_effects(Sheet(inventory=[bracers, shield]))
                for m in e.modifiers if m.kind == "ac_bonus"]  # fmt: skip


def test_belt_of_dwarvenkind_adds_constitution_up_to_20() -> None:
    belt = item(P + "belt-of-dwarvenkind", "bd", equipped=True, attuned=True)
    plain = Sheet.model_validate(built("fighter", 4))
    sheet = Sheet.model_validate(built_with("fighter", 4, belt))
    assert sheet.abilities.con == min(20, plain.abilities.con + 2)
    # Saving again doesn't add it twice.
    again = build5e.normalize(sheet)
    assert again.abilities.con == sheet.abilities.con


def test_boots_of_striding_give_a_speed_of_30() -> None:
    boots = item(P + "boots-of-striding-and-springing", "bs", equipped=True, attuned=True)
    plate = item(P + "plate-armor", "pl", equipped=True)
    slow = Sheet.model_validate(built_with("wizard", 2, plate))
    assert slow.speed < 30
    fast = Sheet.model_validate(built_with("wizard", 2, plate, boots))
    assert fast.speed == 30


def test_cloak_of_displacement_is_off_once_hurt(client: TestClient, dice: FixedDice) -> None:
    cloak = item(P + "cloak-of-displacement", "cd", equipped=True, attuned=True)
    with client.websocket_connect(WS) as gm:
        setup_with(gm, built_with("fighter", 5, cloak))
        roll = mods5e.Roll("attack")

        def against() -> list[str]:
            mods = effects5e.sourced(server._modded(server.objects["b"]))
            return mods5e.against_mods(mods, roll).dis

        assert against()
        apply(gm, ["b"], 3)
        assert not against()


def test_wound_closure_turns_a_low_death_save_into_a_10(
    client: TestClient, dice: FixedDice
) -> None:
    periapt = item(P + "periapt-of-wound-closure", "pw", equipped=True, attuned=True)
    with client.websocket_connect(WS) as gm:
        page = join(gm, "gm", "Master", gm=True)["page_id"]
        create_character(gm, "hero", sheet=built_with("fighter", 1, periapt))
        place(gm, page, "t1", "hero")
        apply(gm, ["t1"], 40)
        dice.face = 3
        gm.send_json({"type": "sheet.roll", "character_id": "hero", "roll": "death_save"})
        fields = dict(recv(gm, "chat")["message"]["roll"]["template"]["fields"])
        assert fields["Death saves"] == "successes 1, failures 0", fields


# --- Spells from items -----------------------------------------------------------------------


def test_item_spells_follow_the_item() -> None:
    ring = item(P + "ring-of-animal-influence", "ra", equipped=True)
    sheet = Sheet.model_validate(built_with("fighter", 3, ring))
    from_ring = [s for s in sheet.spells if s.item == "ra"]
    assert {s.name for s in from_ring} == {"Animal Friendship", "Fear", "Speak with Animals"}
    assert all(s.item_dc == 13 and s.item_charges == 1 for s in from_ring)
    off = build5e.normalize(sheet.model_copy(update={
        "inventory": [i.model_copy(update={"equipped": False}) for i in sheet.inventory]}))
    assert not [s for s in off.spells if s.item]


def test_necklace_of_fireballs_spends_beads_and_uses_its_dc(
    client: TestClient, dice: FixedDice
) -> None:
    necklace = item(P + "necklace-of-fireballs", "nf", equipped=True)
    with client.websocket_connect(WS) as gm:
        setup_with(gm, built_with("fighter", 5, necklace), big())
        dice.face = 10
        card = cast(gm, "Fireball", 5)["roll"]["card"]
        # Level 3 + 2 more beads: 3 charges, 10d6, DC 15 (the fighter has no spellcasting).
        assert charges_used("nf") == 3
        assert card["save"]["dc"] == 15, card
        assert "level 5" in str(card["action"])
        gm.send_json({"type": "combat.act", "actor_id": "b",
                      "action": {"kind": "spell", "id": next(
                          s.id for s in pc_sheet().spells if s.name == "Fireball"), "slot": 7},
                      "targets": [{"id": "g"}], "point": {"x": 105, "y": 35}})  # fmt: skip
        assert "no charges left" in recv(gm, "error")["detail"]


def test_at_will_item_spell_and_wielder_dc(client: TestClient, dice: FixedDice) -> None:
    hat = item(P + "hat-of-disguise", "hd", equipped=True, attuned=True)
    circlet = item(P + "circlet-of-blasting", "cb", equipped=True)
    with client.websocket_connect(WS) as gm:
        setup_with(gm, built_with("wizard", 5, hat, circlet), big())
        cast(gm, "Disguise Self", targets=["b"])
        assert charges_used("cb") == 0
        dice.face = 10
        card = cast(gm, "Scorching Ray")["roll"]["card"]
        # +5 to hit from the circlet: 10 + 5.
        assert card["rows"][0]["total"] == 15, card["rows"][0]
        assert charges_used("cb") == 1
        gm.send_json({"type": "combat.act", "actor_id": "b",
                      "action": {"kind": "spell", "id": next(
                          s.id for s in pc_sheet().spells if s.name == "Scorching Ray")},
                      "targets": [{"id": "g"}]})  # fmt: skip
        assert "no charges left" in recv(gm, "error")["detail"]


# --- Item reactions --------------------------------------------------------------------------


def test_ring_of_evasion_turns_a_failed_dexterity_save(
    client: TestClient, dice: FixedDice
) -> None:
    ring = item(P + "ring-of-evasion", "re", equipped=True, attuned=True)
    breath = goblin()
    breath["attacks"].append(
        {"id": "fire", "name": "Fire Breath", "kind": "save", "save": "dex", "dc": 25,
         "damage": "4d6", "damage_type": "fire", "half_on_save": True}
    )  # fmt: skip
    with client.websocket_connect(WS) as gm:
        setup_with(gm, built_with("fighter", 5, ring), breath)
        hp = pc_sheet().hp.current
        dice.face = 3
        gm.send_json(
            {"type": "combat.act", "actor_id": "g", "action": {"kind": "attack", "id": "fire"},
             "targets": [{"id": "b"}]}
        )  # fmt: skip
        msg = next_card(gm)
        row = msg["roll"]["card"]["rows"][0]
        option = next(o for o in row["options"] if o["name"] == "Ring of Evasion")
        assert pc_sheet().hp.current == hp - 12
        gm.send_json({"type": "combat.option", "card_id": msg["id"], "target_id": "b",
                      "feature_id": option["id"]})  # fmt: skip
        updated = recv(gm, "chat.update")["message"]["roll"]["card"]["rows"][0]
        assert updated["outcome"] == "saved"
        assert pc_sheet().hp.current == hp - 6
        assert charges_used("re") == 1


def test_ring_of_evasion_only_on_dexterity_saves(client: TestClient, dice: FixedDice) -> None:
    ring = item(P + "ring-of-evasion", "re", equipped=True, attuned=True)
    roar = goblin()
    roar["attacks"].append(
        {"id": "roar", "name": "Roar", "kind": "save", "save": "wis", "dc": 25,
         "damage": "2d6", "damage_type": "thunder"}
    )  # fmt: skip
    with client.websocket_connect(WS) as gm:
        setup_with(gm, built_with("fighter", 5, ring), roar)
        dice.face = 3
        gm.send_json(
            {"type": "combat.act", "actor_id": "g", "action": {"kind": "attack", "id": "roar"},
             "targets": [{"id": "b"}]}
        )  # fmt: skip
        row = next_card(gm)["roll"]["card"]["rows"][0]
        assert "Ring of Evasion" not in [o["name"] for o in row.get("options") or []]


def test_item_uses_and_summaries() -> None:
    for key in ("periapt-of-health", "ring-of-invisibility", "cube-of-force", "bracers-of-defense",
                "eyes-of-charming", "cloak-of-displacement", "belt-of-dwarvenkind"):
        made = Item.model_validate(item(P + key, "x"))
        assert describe_item(made), key
    entry = compendium.get("item", P + "cube-of-force")
    assert [s["charges"] for s in entry["spells"]] == [1, 1, 3, 4, 4, 5]
