"""Class features as data (rules depth stage 4): passive features, Rage's end rules,
Reckless Attack, Action Surge and Indomitable through the game server."""

from fastapi.testclient import TestClient

from app.game.server import server
from app.rules5e import build as build5e
from app.rules5e.sheet import Sheet, passive_effects
from tests.conftest import FixedDice
from tests.test_actions import goblin, next_card
from tests.test_game import WS, join, recv, token
from tests.test_inventory import item
from tests.test_journal import create_character


def built(cls: str, level: int) -> dict:
    """A quick-built character with a greataxe in hand."""
    sheet = Sheet(inventory=[item("srd-2024_greataxe", "axe", equipped=True)])
    return build5e.apply_build(sheet, build5e.quick_build(cls, level)).model_dump()


def feature(sheet: dict, name: str):
    return next(f for f in Sheet.model_validate(sheet).features if f.name == name)


def setup(gm, cls: str, level: int, goblin_sheet: dict | None = None) -> dict:
    page = join(gm, "gm", "Master", gm=True)["page_id"]
    sheet = built(cls, level)
    create_character(gm, "pc", name="Hero", sheet=sheet)
    create_character(gm, "gob", name="Goblin", sheet=goblin_sheet or goblin())
    gm.send_json(
        {
            "type": "obj.create",
            "objects": [
                {**token(page, "b", represents="pc", name="Hero"), "x": 35},
                {**token(page, "g", represents="gob", name="Goblin 1"), "x": 105},
            ],
        }
    )
    recv(gm, "obj.upsert")
    return sheet


def use(gm, actor: str, feature_id: str) -> dict:
    gm.send_json(
        {"type": "combat.act", "actor_id": actor, "action": {"kind": "feature", "id": feature_id}}
    )
    return next_card(gm)["roll"]["card"]


def fight(gm) -> None:
    """Combat with the hero's turn first."""
    gm.send_json({"type": "combat.initiative", "token_ids": ["b", "g"]})
    recv(gm, "chat")
    if server.game.turn_order[0]["object_id"] != "b":
        next_turn(gm)


def next_turn(gm) -> None:
    gm.send_json({"type": "turn.next"})
    recv(gm, "game")


def effect_names(token_id: str) -> list[str]:
    return [e["name"] for e in server.objects[token_id].props.get("effects") or []]


def test_passive_feature_switches_off_with_a_condition(client: TestClient) -> None:
    sheet = built("barbarian", 2)
    assert [e.name for e in passive_effects(Sheet.model_validate(sheet))] == ["Danger Sense"]
    with client.websocket_connect(WS) as gm:
        setup(gm, "barbarian", 2)
        assert "Danger Sense" in [e.name for e in server._modded(server.objects["b"])]
        gm.send_json(
            {"type": "obj.update", "patches": [{"id": "b", "props": {"statuses": ["stunned"]}}]}
        )
        recv(gm, "obj.upsert")
        assert "Danger Sense" not in [e.name for e in server._modded(server.objects["b"])]


def test_rage_lasts_while_attacking_and_ends_otherwise(
    client: TestClient, dice: FixedDice
) -> None:
    with client.websocket_connect(WS) as gm:
        sheet = setup(gm, "barbarian", 3)
        fight(gm)
        use(gm, "b", feature(sheet, "Rage").id)
        assert effect_names("b") == ["Rage"]
        assert server._cant(server.objects["b"], "cast") == "Rage"
        next_turn(gm)  # the turn it began counts as done
        assert effect_names("b") == ["Rage"]
        next_turn(gm)
        attack = Sheet.model_validate(server.characters["pc"].sheet).attacks[0]
        gm.send_json(
            {"type": "combat.act", "actor_id": "b", "action": {"kind": "attack", "id": attack.id},
             "targets": [{"id": "g"}]}
        )  # fmt: skip
        next_card(gm)
        next_turn(gm)  # it attacked: Rage goes on
        assert effect_names("b") == ["Rage"]
        next_turn(gm)
        next_turn(gm)  # a turn without attacking: Rage ends
        assert effect_names("b") == []


def test_rage_ends_when_incapacitated(client: TestClient, dice: FixedDice) -> None:
    with client.websocket_connect(WS) as gm:
        sheet = setup(gm, "barbarian", 1)
        use(gm, "b", feature(sheet, "Rage").id)
        gm.send_json(
            {"type": "obj.update", "patches": [{"id": "b", "props": {"statuses": ["unconscious"]}}]}
        )
        recv(gm, "obj.upsert")
        for _ in range(10):
            if not effect_names("b"):
                break
            recv(gm, "obj.upsert")
        assert effect_names("b") == []


def test_reckless_attack_gives_advantage(client: TestClient, dice: FixedDice) -> None:
    with client.websocket_connect(WS) as gm:
        sheet = setup(gm, "barbarian", 2)
        use(gm, "b", feature(sheet, "Reckless Attack").id)
        attack = next(
            a for a in Sheet.model_validate(sheet).attacks if a.ability == "str" and a.melee
        )
        gm.send_json(
            {"type": "combat.act", "actor_id": "b", "action": {"kind": "attack", "id": attack.id},
             "targets": [{"id": "g"}]}
        )  # fmt: skip
        card = next_card(gm)["roll"]["card"]
        assert any("Reckless Attack" in r for r in card["reasons"])
        # Attacks against the reckless barbarian have advantage too.
        gm.send_json(
            {"type": "combat.act", "actor_id": "g", "action": {"kind": "attack", "id": "scim"},
             "targets": [{"id": "b"}]}
        )  # fmt: skip
        card = next_card(gm)["roll"]["card"]
        assert any("Reckless Attack" in r for r in card["reasons"])


def test_action_surge_grants_an_action(client: TestClient, dice: FixedDice) -> None:
    with client.websocket_connect(WS) as gm:
        sheet = setup(gm, "fighter", 2)
        fight(gm)
        attack = Sheet.model_validate(sheet).attacks[0]

        def hit() -> None:
            gm.send_json(
                {"type": "combat.act", "actor_id": "b",
                 "action": {"kind": "attack", "id": attack.id}, "targets": [{"id": "g"}]}
            )  # fmt: skip
            next_card(gm)

        hit()
        use(gm, "b", feature(sheet, "Action Surge").id)
        hit()
        used = server.game.turn_order[0]["used"]
        assert used["granted_action"] == 1 and used["action_extra"] == 1
        fighter = Sheet.model_validate(server.characters["pc"].sheet)
        assert next(r for r in fighter.resources if r.source == "action_surge").used == 1


def test_indomitable_rerolls_a_failed_save(client: TestClient, dice: FixedDice) -> None:
    breath = goblin()
    breath["attacks"].append(
        {"id": "roar", "name": "Roar", "kind": "save", "save": "str", "dc": 20,
         "damage": "2d6", "damage_type": "thunder", "half_on_save": True}
    )  # fmt: skip
    with client.websocket_connect(WS) as gm:
        sheet = setup(gm, "fighter", 9, breath)
        hp = Sheet.model_validate(sheet).hp.max
        gm.send_json(
            {"type": "combat.act", "actor_id": "g", "action": {"kind": "attack", "id": "roar"},
             "targets": [{"id": "b"}]}
        )  # fmt: skip
        msg = next_card(gm)
        row = msg["roll"]["card"]["rows"][0]
        assert row["outcome"] == "failed" and row["options"][0]["name"] == "Indomitable"
        assert Sheet.model_validate(server.characters["pc"].sheet).hp.current == hp - 12
        gm.send_json(
            {"type": "combat.option", "card_id": msg["id"], "target_id": "b",
             "feature_id": row["options"][0]["id"]}
        )  # fmt: skip
        updated = recv(gm, "chat.update")["message"]["roll"]["card"]["rows"][0]
        # 10 + 7 failed DC 20; again with +9 (Fighter level): 26, a success, half damage.
        assert updated["outcome"] == "saved" and "options" not in updated
        fighter = Sheet.model_validate(server.characters["pc"].sheet)
        assert fighter.hp.current == hp - 6
        assert next(r for r in fighter.resources if r.source == "indomitable").used == 1
