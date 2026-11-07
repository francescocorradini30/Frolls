"""Monster riders and traits (rules depth stage 9a): conditions a monster's hit or failed
save gives (a grab, venom, a shove), and stat block traits as data (Magic Resistance, Pack
Tactics), editable by the GM by the trait's key."""

from fastapi.testclient import TestClient

from app import compendium
from app.game.server import server
from app.rules5e import defs, monster_rules
from app.rules5e.sheet import Sheet
from tests.conftest import FixedDice
from tests.test_actions import goblin, next_card
from tests.test_class_features import attack_with, effect_names, setup_with
from tests.test_game import WS, join, recv, token
from tests.test_journal import create_character
from tests.test_rules_editor import save


def grabber(**apply) -> dict:
    """A goblin whose Scimitar grabs: Grappled (escape DC 12) on a hit."""
    sheet = goblin()
    sheet["attacks"][0]["effects"] = [
        {"to": "targets", "effect": {
            "name": "Grappled (escape DC 12)", "rounds": None,
            "modifiers": [{"kind": "condition", "types": ["grappled"]}]}, **apply}
    ]  # fmt: skip
    return sheet


def statuses(token_id: str) -> list[str]:
    return list(server.objects[token_id].props.get("statuses") or [])


def test_a_hit_grapples_the_target(client: TestClient, dice: FixedDice) -> None:
    with client.websocket_connect(WS) as gm:
        setup_with(gm, goblin(), grabber())
        row = attack_with(gm, "scim", actor="g", target="b")["roll"]["card"]["rows"][0]
        assert row["outcome"] == "hit" and row["added"] == ["grappled"]
        assert effect_names("b") == ["Grappled (escape DC 12)"]
        assert "grappled" in statuses("b")
        # The grappler is its source: the Grappled condition's "other: source" filters work.
        effect = server.objects["b"].props["effects"][0]
        assert effect["source"] == "g"


def test_a_grab_only_on_targets_small_enough(client: TestClient, dice: FixedDice) -> None:
    hero = goblin()
    hero["size"] = "huge"
    with client.websocket_connect(WS) as gm:
        setup_with(gm, hero, grabber(max_size="large"))
        row = attack_with(gm, "scim", actor="g", target="b")["roll"]["card"]["rows"][0]
        assert row["outcome"] == "hit" and not row.get("added")
        assert effect_names("b") == []


def test_a_miss_gives_nothing(client: TestClient, dice: FixedDice) -> None:
    dice.face = 2
    with client.websocket_connect(WS) as gm:
        setup_with(gm, goblin(), grabber())
        row = attack_with(gm, "scim", actor="g", target="b")["roll"]["card"]["rows"][0]
        assert row["outcome"] in ("miss", "critical miss") and effect_names("b") == []


def test_a_shove_leaves_the_target_prone(client: TestClient, dice: FixedDice) -> None:
    wolf = goblin()
    wolf["attacks"][0]["effects"] = [
        {"to": "targets", "effect": {"name": "Prone", "rounds": None, "statuses": ["prone"]}}
    ]
    with client.websocket_connect(WS) as gm:
        setup_with(gm, goblin(), wolf)
        row = attack_with(gm, "scim", actor="g", target="b")["roll"]["card"]["rows"][0]
        assert row["added"] == ["prone"] and "prone" in statuses("b")
        # Prone stays as a status, with no effect left on the token.
        assert effect_names("b") == []


def test_a_failed_save_poisons(client: TestClient, dice: FixedDice) -> None:
    spitter = goblin()
    spitter["attacks"].append(
        {"id": "spit", "name": "Spit", "kind": "save", "ability": "none", "save": "con",
         "dc": 15, "damage": "1d4", "damage_type": "poison", "add_modifier": False,
         "half_on_save": True,
         "effects": [{"to": "targets", "effect": {
             "name": "Poisoned", "rounds": 1, "when": "end", "ends_on": "bearer",
             "modifiers": [{"kind": "condition", "types": ["poisoned"]}]}}]}
    )  # fmt: skip
    with client.websocket_connect(WS) as gm:
        setup_with(gm, goblin(), spitter)
        gm.send_json(
            {"type": "combat.act", "actor_id": "g", "action": {"kind": "attack", "id": "spit"},
             "targets": [{"id": "b"}]}
        )  # fmt: skip
        row = next_card(gm)["roll"]["card"]["rows"][0]
        assert row["outcome"] == "failed" and row["added"] == ["poisoned"]
        assert "poisoned" in statuses("b")
        # A success: damage halved, no venom.
        dice.face = 20
        server.objects["b"].props.pop("effects", None)
        server.objects["b"].props["statuses"] = []
        gm.send_json(
            {"type": "combat.act", "actor_id": "g", "action": {"kind": "attack", "id": "spit"},
             "targets": [{"id": "b"}]}
        )  # fmt: skip
        row = next_card(gm)["roll"]["card"]["rows"][0]
        assert row["outcome"] == "saved" and not row.get("added")


def pack() -> dict:
    sheet = goblin()
    sheet["features"] = [
        {"id": "trait-0", "name": "Pack Tactics", "source": "monster",
         "text": "Advantage if an ally is within 5 feet of the creature."}
    ]  # fmt: skip
    return sheet


def test_pack_tactics_needs_an_ally_next_to_the_target(
    client: TestClient, dice: FixedDice
) -> None:
    with client.websocket_connect(WS) as gm:
        page = join(gm, "gm", "Master", gm=True)["page_id"]
        create_character(gm, "pc", name="Hero", sheet=goblin())
        create_character(gm, "gob", name="Wolf", sheet=pack())
        gm.send_json(
            {"type": "obj.create", "objects": [
                {**token(page, "b", represents="pc", name="Hero", disposition="party"), "x": 35},
                {**token(page, "g", represents="gob", name="Wolf 1"), "x": 105},
            ]}
        )  # fmt: skip
        recv(gm, "obj.upsert")
        card = attack_with(gm, "scim", actor="g", target="b")["roll"]["card"]
        assert not any("Pack Tactics" in str(r) for r in card["reasons"])
        gm.send_json(
            {"type": "obj.create", "objects": [
                {**token(page, "w2", represents="gob", name="Wolf 2"), "x": 35, "y": 105}]}
        )  # fmt: skip
        recv(gm, "obj.upsert")
        card = attack_with(gm, "scim", actor="g", target="b")["roll"]["card"]
        assert any("Pack Tactics" in str(r) for r in card["reasons"])


def test_magic_resistance_only_against_spells(client: TestClient) -> None:
    resistant = goblin()
    resistant["features"] = [
        {"id": "trait-0", "name": "Magic Resistance", "source": "monster", "text": ""}
    ]
    spell = {"spell": "srd-2024_fireball", "spell_level": 3, "school": "evocation"}
    with client.websocket_connect(WS) as gm:
        setup_with(gm, goblin(), resistant)
        target = server.objects["g"]
        assert "advantage" in str(server._roll_save(target, "dex", 10, spell=spell)[1])
        assert "advantage" not in str(server._roll_save(target, "dex", 10)[1])
        # The GM's version of the trait (by its key) replaces the SRD's: here, nothing.
        key = monster_rules.trait_key("Magic Resistance")
        save(gm, "feature", key, "Magic Resistance", {"passive": None})
        with defs.using(server.defs):
            assert "advantage" not in str(server._roll_save(target, "dex", 10, spell=spell)[1])


def test_trait_keys_and_catalog() -> None:
    assert monster_rules.trait_key("Legendary Resistance (3/Day)") == (
        "monster-legendary-resistance"
    )
    found = compendium.features()["monster-pack-tactics"]
    assert found["sub"] == "Monster trait"
    assert "allies" in compendium.texts(["monster-pack-tactics"])["monster-pack-tactics"]


def test_compendium_riders() -> None:
    def attack(monster: str, name: str):
        sheet = Sheet.model_validate(compendium.get("monster", monster)["sheet"])
        return next(a for a in sheet.attacks if a.name == name)

    touch = attack("srd-2024_lich", "Paralyzing Touch").effects[0].effect
    assert touch.name == "Paralyzed" and touch.rounds == 1 and touch.when == "start"
    bite = attack("srd-2024_crocodile", "Bite").effects[0]
    assert bite.max_size == "medium"
    assert [m.types[0] for m in bite.effect.modifiers] == ["grappled", "restrained"]
    assert "escape DC 12" in bite.effect.name
    wolf = attack("srd-2024_wolf", "Bite").effects[0].effect
    assert wolf.statuses == ["prone"] and wolf.modifiers == []
    # A save after the hit (a ghoul's paralysis) is left to the GM.
    assert attack("srd-2024_ghoul", "Claw").effects == []
