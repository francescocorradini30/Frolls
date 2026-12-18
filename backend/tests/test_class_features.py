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
    # Danger Sense, and Savage Attacker from the Soldier background.
    names = [e.name for e in passive_effects(Sheet.model_validate(sheet))]
    assert names == ["Danger Sense", "Savage Attacker"]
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


# --- Rogue and Monk (stage 4b) ---------------------------------------------------------------


def built_with(cls: str, level: int, *items: dict) -> dict:
    sheet = Sheet(inventory=list(items))
    return build5e.apply_build(sheet, build5e.quick_build(cls, level)).model_dump()


def setup_with(gm, sheet: dict, goblin_sheet: dict | None = None, ally: bool = False) -> None:
    page = join(gm, "gm", "Master", gm=True)["page_id"]
    create_character(gm, "pc", name="Hero", sheet=sheet)
    create_character(gm, "gob", name="Goblin", sheet=goblin_sheet or goblin())
    objects = [
        {**token(page, "b", represents="pc", name="Hero"), "x": 35},
        {**token(page, "g", represents="gob", name="Goblin 1"), "x": 105},
    ]
    if ally:
        objects.append({**token(page, "a", name="Ally", disposition="party"), "x": 175})
    gm.send_json({"type": "obj.create", "objects": objects})
    recv(gm, "obj.upsert")


def tough() -> dict:
    """A goblin that survives a few hits and hits often."""
    sheet = goblin()
    sheet["hp"] = {**sheet["hp"], "current": 60, "max": 60}
    sheet["attacks"][0]["to_hit"] = 10
    return sheet


def attack_with(gm, attack_id: str, mode: str = "normal", actor: str = "b", target: str = "g"):
    gm.send_json(
        {"type": "combat.act", "actor_id": actor, "action": {"kind": "attack", "id": attack_id},
         "targets": [{"id": target}], "mode": mode}
    )  # fmt: skip
    return next_card(gm)


def hp_of(character_id: str = "pc") -> int:
    return Sheet.model_validate(server.characters[character_id].sheet).hp.current


def resource_used(source: str) -> int:
    sheet = Sheet.model_validate(server.characters["pc"].sheet)
    return next(r for r in sheet.resources if r.source == source).used


def option_on(gm, msg: dict, target: str, name: str) -> dict:
    """Use the option `name` of the card's first row; the updated row."""
    row = msg["roll"]["card"]["rows"][0]
    option = next(o for o in row["options"] if o["name"] == name)
    gm.send_json(
        {"type": "combat.option", "card_id": msg["id"], "target_id": target,
         "feature_id": option["id"], "row": 0}
    )  # fmt: skip
    return recv(gm, "chat.update")["message"]["roll"]["card"]["rows"][0]


def test_sneak_attack_once_per_turn_with_an_ally_near(client: TestClient, dice: FixedDice) -> None:
    rogue = built_with("rogue", 5, item("srd-2024_rapier", "rap", equipped=True))
    with client.websocket_connect(WS) as gm:
        setup_with(gm, rogue, ally=True)
        fight(gm)
        card = attack_with(gm, "rap")["roll"]["card"]
        # An ally next to the goblin: 3d6 more (6 each with the dice fixed).
        assert "+3d6 damage: Sneak Attack" in card["reasons"]
        assert card["rows"][0]["damage"][-1]["total"] == 18
        card = attack_with(gm, "rap")["roll"]["card"]
        assert not any("Sneak Attack" in r for r in card["reasons"])  # once per turn


def test_sneak_attack_needs_advantage_without_an_ally(
    client: TestClient, dice: FixedDice
) -> None:
    rogue = built_with("rogue", 1, item("srd-2024_rapier", "rap", equipped=True))
    with client.websocket_connect(WS) as gm:
        setup_with(gm, rogue)
        card = attack_with(gm, "rap")["roll"]["card"]
        assert not any("Sneak Attack" in r for r in card["reasons"])
        card = attack_with(gm, "rap", "advantage")["roll"]["card"]
        assert "+1d6 damage: Sneak Attack" in card["reasons"]
        # An Unarmed Strike is not a Finesse weapon.
        card = attack_with(gm, "unarmed", "advantage")["roll"]["card"]
        assert not any("Sneak Attack" in r for r in card["reasons"])


def test_uncanny_dodge_halves_a_hit(client: TestClient, dice: FixedDice) -> None:
    with client.websocket_connect(WS) as gm:
        setup_with(gm, built_with("rogue", 5))
        hp = hp_of()
        msg = attack_with(gm, "scim", actor="g", target="b")
        assert msg["roll"]["card"]["rows"][0]["outcome"] == "hit" and hp_of() == hp - 8
        updated = option_on(gm, msg, "b", "Uncanny Dodge")
        assert hp_of() == hp - 4 and updated["taken"] == 4
        assert "options" not in updated


def test_evasion_on_dexterity_saves(client: TestClient, dice: FixedDice) -> None:
    breath = goblin()
    breath["attacks"] += [
        {"id": "hard", "name": "Hard", "kind": "save", "save": "dex", "dc": 25,
         "damage": "2d6", "damage_type": "fire", "half_on_save": True},
        {"id": "easy", "name": "Easy", "kind": "save", "save": "dex", "dc": 5,
         "damage": "2d6", "damage_type": "fire", "half_on_save": True},
    ]  # fmt: skip
    with client.websocket_connect(WS) as gm:
        setup_with(gm, built_with("rogue", 7), breath)
        hp = hp_of()
        attack_with(gm, "hard", actor="g", target="b")
        assert hp_of() == hp - 6  # failed: half of 12
        attack_with(gm, "easy", actor="g", target="b")
        assert hp_of() == hp - 6  # succeeded: nothing


def test_flurry_of_blows_two_unarmed_strikes(client: TestClient, dice: FixedDice) -> None:
    monk = built_with("monk", 2)
    unarmed = next(a for a in Sheet.model_validate(monk).attacks if "unarmed" in a.tags)
    assert unarmed.damage == "1d6" and "monk" in unarmed.tags
    with client.websocket_connect(WS) as gm:
        setup_with(gm, monk)
        fight(gm)
        gm.send_json(
            {"type": "combat.act", "actor_id": "b",
             "action": {"kind": "feature", "id": feature(monk, "Flurry of Blows").id},
             "targets": [{"id": "g"}]}
        )  # fmt: skip
        card = next_card(gm)["roll"]["card"]
        assert len(card["rows"]) == 2 and card["rows"][0]["attack"] == "Unarmed Strike"
        assert resource_used("focus_points") == 1
        assert server.game.turn_order[0]["used"]["bonus_action"] is True


def test_patient_defense_disengage_and_dodge(client: TestClient, dice: FixedDice) -> None:
    monk = built_with("monk", 2)
    with client.websocket_connect(WS) as gm:
        setup_with(gm, monk)
        use(gm, "b", feature(monk, "Patient Defense").id)
        assert sorted(effect_names("b")) == ["Disengage", "Dodge"]
        assert resource_used("focus_points") == 1


def test_stunning_strike_on_a_hit(client: TestClient, dice: FixedDice) -> None:
    monk = built_with("monk", 5)
    with client.websocket_connect(WS) as gm:
        setup_with(gm, monk, tough())
        fight(gm)
        msg = attack_with(gm, "unarmed")
        option = next(
            o for o in msg["roll"]["card"]["rows"][0]["options"] if o["name"] == "Stunning Strike"
        )
        assert option["by"] == "b"
        updated = option_on(gm, msg, "g", "Stunning Strike")
        assert "stunned" in updated["added"] and effect_names("g") == ["Stunned"]
        assert resource_used("focus_points") == 1
        # Once per turn: the next hit doesn't offer it.
        row = attack_with(gm, "unarmed")["roll"]["card"]["rows"][0]
        assert not any(o["name"] == "Stunning Strike" for o in row.get("options") or [])


def test_deflect_attacks_reduces_slashing(client: TestClient, dice: FixedDice) -> None:
    with client.websocket_connect(WS) as gm:
        setup_with(gm, built_with("monk", 3), tough())
        hp = hp_of()
        msg = attack_with(gm, "scim", actor="g", target="b")
        option_on(gm, msg, "b", "Deflect Attacks")
        assert hp_of() == hp  # 1d10 (10) + Dex + 3 > 8


# --- Paladin and Ranger (stage 5a) -----------------------------------------------------------


def undead() -> dict:
    sheet = tough()
    sheet["creature_type"] = "Undead"
    return sheet


def axe() -> str:
    return next(a for a in Sheet.model_validate(server.characters["pc"].sheet).attacks
                if a.name == "Greataxe").id  # fmt: skip


def cast_on_hit(gm, msg: dict, name: str, slot: int) -> dict:
    row = msg["roll"]["card"]["rows"][0]
    option = next(o for o in row["options"] if o["name"] == name)
    gm.send_json(
        {"type": "combat.option", "card_id": msg["id"], "target_id": "g",
         "feature_id": option["id"], "row": 0, "slot": slot}
    )  # fmt: skip
    return recv(gm, "chat.update")["message"]["roll"]["card"]["rows"][0]


def slots_used(level: int = 1) -> int:
    sheet = Sheet.model_validate(server.characters["pc"].sheet)
    return sheet.spellcasting.slots[str(level)].used


def test_divine_smite_joins_the_hit(client: TestClient, dice: FixedDice) -> None:
    paladin = built("paladin", 2)
    assert any(s.name == "Divine Smite" and s.always_prepared for s in
               Sheet.model_validate(paladin).spells)  # fmt: skip
    with client.websocket_connect(WS) as gm:
        setup(gm, "paladin", 2, undead())
        fight(gm)
        msg = attack_with(gm, axe())
        row = msg["roll"]["card"]["rows"][0]
        names = {o["name"]: o for o in row["options"]}
        assert names["Divine Smite"]["slots"] == [1]
        assert names["Paladin's Smite"]["slots"] == [1]
        updated = cast_on_hit(gm, msg, "Divine Smite", 1)
        # 2d8 Radiant, and 1d8 more against an Undead.
        assert [d["total"] for d in updated["damage"][-2:]] == [16, 8]
        assert updated["taken"] == sum(d["total"] for d in updated["damage"])
        assert "options" not in updated  # one smite per hit, and the bonus action is spent
        assert slots_used() == 1
        assert server.game.turn_order[0]["used"]["bonus_action"] is True


def test_paladins_smite_is_free_once(client: TestClient, dice: FixedDice) -> None:
    with client.websocket_connect(WS) as gm:
        setup(gm, "paladin", 2, tough())
        msg = attack_with(gm, axe())
        updated = cast_on_hit(gm, msg, "Paladin's Smite", 1)
        assert updated["damage"][-1]["total"] == 16  # not an Undead: 2d8 only
        assert slots_used() == 0 and resource_used("paladins_smite") == 1
        row = attack_with(gm, axe())["roll"]["card"]["rows"][0]
        assert [o["name"] for o in row["options"]] == ["Divine Smite"]


def test_hunters_mark_from_favored_enemy(client: TestClient, dice: FixedDice) -> None:
    from app.rules5e import effects as effects5e
    from app.rules5e import modifiers as mods5e

    ranger = built("ranger", 1)
    with client.websocket_connect(WS) as gm:
        setup(gm, "ranger", 1, tough())
        gm.send_json(
            {"type": "combat.act", "actor_id": "b",
             "action": {"kind": "feature", "id": feature(ranger, "Favored Enemy").id},
             "targets": [{"id": "g"}]}
        )  # fmt: skip
        next_card(gm)
        assert effect_names("g") == ["Hunter's Mark"]
        assert resource_used("favored_enemy") == 1 and slots_used() == 0
        assert server.objects["b"].props["concentrating"]["name"] == "Hunter's Mark"
        card = attack_with(gm, axe())["roll"]["card"]
        assert "+1d6 damage: Hunter's Mark" in card["reasons"]
        # Only the ranger's hits.
        roll = mods5e.attack_roll("str", True, False)
        mark = effects5e.toward(server._effects(server.objects["g"]), "someone else")
        assert mods5e.damage_extra(mark, roll, "slashing", against=True) == []


def test_aura_of_protection_reaches_allies(client: TestClient) -> None:
    with client.websocket_connect(WS) as gm:
        setup(gm, "paladin", 6)
        cha = max(1, (Sheet.model_validate(server.characters["pc"].sheet).abilities.cha - 10) // 2)
        create_character(gm, "pc2", name="Friend", sheet=built("fighter", 1))
        page = server.objects["b"].page_id
        gm.send_json(
            {"type": "obj.create", "objects": [
                {**token(page, "near", represents="pc2", name="Near"), "x": 35, "y": 175},
                {**token(page, "far", represents="pc2", name="Far"), "x": 35, "y": 455},
            ]}
        )  # fmt: skip
        recv(gm, "obj.upsert")

        def bonus(token_id: str) -> int:
            mods = server._modded(server.objects[token_id])
            return sum(
                m.value for e in mods if e.name == "Aura of Protection" for m in e.modifiers
            )

        assert bonus("b") == cha and bonus("near") == cha
        assert bonus("far") == 0 and bonus("g") == 0  # too far, not an ally
        gm.send_json(
            {"type": "obj.update", "patches": [{"id": "b", "props": {"statuses": ["stunned"]}}]}
        )
        recv(gm, "obj.upsert")
        assert bonus("near") == 0  # off while the paladin is Incapacitated


def test_lay_on_hands_pool_and_cure(client: TestClient, dice: FixedDice) -> None:
    paladin = built("paladin", 2)
    with client.websocket_connect(WS) as gm:
        setup(gm, "paladin", 2, tough())
        hp = hp_of()
        attack_with(gm, "scim", actor="g", target="b")
        hurt = hp_of()
        assert hurt < hp
        lay = feature(paladin, "Lay On Hands").id
        gm.send_json(
            {"type": "combat.act", "actor_id": "b", "action": {"kind": "feature", "id": lay}}
        )
        assert "how many points" in recv(gm, "error")["detail"]
        gm.send_json(
            {"type": "combat.act", "actor_id": "b", "action": {"kind": "feature", "id": lay},
             "targets": [{"id": "b"}], "amount": 3}
        )  # fmt: skip
        next_card(gm)
        assert hp_of() == hurt + 3 and resource_used("lay_on_hands") == 3
        gm.send_json(
            {"type": "obj.update", "patches": [{"id": "b", "props": {"statuses": ["poisoned"]}}]}
        )
        recv(gm, "obj.upsert")
        use(gm, "b", feature(paladin, "Lay on Hands: cure poison").id)
        assert "poisoned" not in (server.objects["b"].props.get("statuses") or [])
        assert resource_used("lay_on_hands") == 8


# --- Warlock, Cleric and Wizard (stage 5b) ---------------------------------------------------


def with_slots(sheet: dict, used: dict[str, int] | None = None, pact: int = 0) -> dict:
    for lv, n in (used or {}).items():
        sheet["spellcasting"]["slots"][lv]["used"] = n
    if pact:
        sheet["spellcasting"]["pact"]["used"] = pact
    return sheet


def spell_id(name: str) -> str:
    sheet = Sheet.model_validate(server.characters["pc"].sheet)
    return next(s.id for s in sheet.spells if s.name == name)


def cast(gm, name: str, targets: list[str], slot: int | None = None, **extra) -> dict:
    gm.send_json(
        {"type": "combat.act", "actor_id": "b",
         "action": {"kind": "spell", "id": spell_id(name), "slot": slot},
         "targets": [{"id": t} for t in targets], **extra}
    )  # fmt: skip
    return next_card(gm)["roll"]["card"]


def big(hp: int = 200, **extra) -> dict:
    sheet = tough()
    sheet["hp"] = {"current": hp, "max": hp, "temp": 0}
    sheet.update(extra)
    return sheet


def gob_hp() -> int:
    return server.objects["g"].props["bar1"]["value"]


def test_magical_cunning_recovers_half_the_pact_slots(client: TestClient) -> None:
    sheet = with_slots(built("warlock", 5), pact=2)
    with client.websocket_connect(WS) as gm:
        setup_with(gm, sheet)
        card = use(gm, "b", feature(sheet, "Magic Cunning").id)
        assert "level 3" in str(card["rows"][0]["effect"])
        pact = Sheet.model_validate(server.characters["pc"].sheet).spellcasting.pact
        assert pact.used == 1 and resource_used("magical_cunning") == 1


def test_arcane_recovery_takes_the_highest_slots_first(client: TestClient) -> None:
    sheet = with_slots(built("wizard", 4), {"1": 2, "2": 1})
    with client.websocket_connect(WS) as gm:
        setup_with(gm, sheet)
        use(gm, "b", feature(sheet, "Arcane Recovery").id)
        assert slots_used(2) == 0 and slots_used(1) == 2  # two levels: the level 2 slot


def test_divine_spark_and_turn_undead(client: TestClient, dice: FixedDice) -> None:
    cleric = built("cleric", 5)
    wis = (Sheet.model_validate(cleric).abilities.wis - 10) // 2
    with client.websocket_connect(WS) as gm:
        setup_with(gm, cleric, big(creature_type="Undead"))
        page = server.objects["b"].page_id
        create_character(gm, "gob2", name="Goblin", sheet=big())
        gm.send_json(
            {"type": "obj.create",
             "objects": [{**token(page, "g2", represents="gob2", name="Goblin 2"), "x": 175}]}
        )  # fmt: skip
        recv(gm, "obj.upsert")
        gm.send_json(
            {"type": "combat.act", "actor_id": "b",
             "action": {"kind": "feature", "id": feature(cleric, "Divine Spark: harm").id},
             "targets": [{"id": "g2"}]}
        )  # fmt: skip
        row = next_card(gm)["roll"]["card"]["rows"][0]
        assert row["outcome"] == "failed" and row["taken"] == 8 + wis
        gm.send_json(
            {"type": "combat.act", "actor_id": "b",
             "action": {"kind": "feature", "id": feature(cleric, "Turn Undead").id},
             "targets": [{"id": "g"}, {"id": "g2"}]}
        )  # fmt: skip
        rows = {r["token_id"]: r for r in next_card(gm)["roll"]["card"]["rows"]}
        assert rows["g2"]["outcome"] == "affected"  # not an Undead
        assert rows["g"]["outcome"] == "failed"
        assert {"frightened", "incapacitated"} <= set(rows["g"]["added"])
        assert rows["g"]["taken"] == 8 * wis  # Sear Undead: Wisdom-many d8
        assert resource_used("channel_divinity") == 2


def test_life_domain_heals_more_and_heals_the_healer(client: TestClient, dice: FixedDice) -> None:
    cleric = built("cleric", 6)
    cleric["hp"]["current"] = 10
    wis = (Sheet.model_validate(cleric).abilities.wis - 10) // 2
    with client.websocket_connect(WS) as gm:
        setup_with(gm, cleric, big(hp=200) | {"hp": {"current": 100, "max": 200, "temp": 0}})
        card = cast(gm, "Cure Wounds", ["g"], 2)
        rows = {r["token_id"]: r for r in card["rows"]}
        # 4d8 (level 2) + Wisdom, + 2 + 2 Disciple of Life.
        assert rows["g"]["healed"] == 32 + wis + 4
        assert rows["b"]["healed"] == 4 and hp_of() == 14  # Blessed Healer
        gm.send_json(
            {"type": "combat.act", "actor_id": "b",
             "action": {"kind": "feature", "id": feature(cleric, "Preserve Life").id},
             "targets": [{"id": "b"}]}
        )  # fmt: skip
        next_card(gm)
        maximum = Sheet.model_validate(server.characters["pc"].sheet).hp.max
        assert hp_of() == maximum // 2  # 30 points, but no more than half the maximum


def test_hex_curses_the_chosen_ability(client: TestClient, dice: FixedDice) -> None:
    from app.rules5e import effects as effects5e
    from app.rules5e import modifiers as mods5e

    with client.websocket_connect(WS) as gm:
        setup_with(gm, built("warlock", 1), big())
        cast(gm, "Hex", ["g"], 1, choice="wis")
        assert effect_names("g") == ["Hex (WIS)"]
        mods = effects5e.sourced(server._effects(server.objects["g"]))
        assert mods5e.roll_mods(mods, mods5e.Roll("check", "wis")).dis
        assert not mods5e.roll_mods(mods, mods5e.Roll("check", "str")).dis


def test_agonizing_blast_and_eldritch_mind(client: TestClient, dice: FixedDice) -> None:
    from app.rules5e import effects as effects5e
    from app.rules5e import modifiers as mods5e

    warlock = built("warlock", 2)
    cha = (Sheet.model_validate(warlock).abilities.cha - 10) // 2
    with client.websocket_connect(WS) as gm:
        setup_with(gm, warlock, big())
        card = cast(gm, "Eldritch Blast", ["g"])
        assert f"+{cha} damage: Agonizing Blast" in card["reasons"]
        assert card["rows"][0]["taken"] == 10 + cha
        mods = effects5e.sourced(server._modded(server.objects["b"]))
        assert mods5e.roll_mods(mods, mods5e.Roll("save", "con", concentration=True)).adv
        assert not mods5e.roll_mods(mods, mods5e.Roll("save", "con")).adv


def test_dark_ones_blessing_on_a_kill(client: TestClient, dice: FixedDice) -> None:
    warlock = built("warlock", 3)
    cha = (Sheet.model_validate(warlock).abilities.cha - 10) // 2
    with client.websocket_connect(WS) as gm:
        setup_with(gm, warlock)
        cast(gm, "Eldritch Blast", ["g"])
        assert gob_hp() == 0
        for _ in range(5):
            if Sheet.model_validate(server.characters["pc"].sheet).hp.temp:
                break
            recv(gm, "journal.upsert")
        assert Sheet.model_validate(server.characters["pc"].sheet).hp.temp == cha + 3


def test_dark_ones_own_luck_adds_a_d10(client: TestClient, dice: FixedDice) -> None:
    roar = goblin()
    roar["attacks"].append(
        {"id": "roar", "name": "Roar", "kind": "save", "save": "wis", "dc": 18,
         "damage": "2d6", "damage_type": "thunder", "half_on_save": True}
    )  # fmt: skip
    with client.websocket_connect(WS) as gm:
        setup_with(gm, built("warlock", 6), roar)
        msg = attack_with(gm, "roar", actor="g", target="b")
        row = msg["roll"]["card"]["rows"][0]
        assert row["outcome"] == "failed"
        updated = option_on(gm, msg, "b", "Dark One's Own Luck")
        assert updated["outcome"] == "saved"  # 10 + Wisdom + 10 >= 18
        assert resource_used("dark_ones_own_luck") == 1


def test_fiendish_resilience_picks_a_damage_type(client: TestClient) -> None:
    from app.rules5e import effects as effects5e

    warlock = built("warlock", 10)
    resilience = feature(warlock, "Fiendish Resilience").id
    with client.websocket_connect(WS) as gm:
        setup_with(gm, warlock)
        for kind in ("fire", "cold"):
            gm.send_json(
                {"type": "combat.act", "actor_id": "b",
                 "action": {"kind": "feature", "id": resilience}, "choice": kind}
            )  # fmt: skip
            next_card(gm)
        assert effect_names("b") == ["Fiendish Resilience (cold)"]  # the new one replaces it
        assert effects5e.resistances(server._effects(server.objects["b"])) == {"cold"}


def test_hurl_through_hell_on_a_hit(client: TestClient, dice: FixedDice) -> None:
    with client.websocket_connect(WS) as gm:
        setup_with(gm, built("warlock", 14), big())
        gm.send_json(
            {"type": "combat.act", "actor_id": "b",
             "action": {"kind": "spell", "id": spell_id("Eldritch Blast")},
             "targets": [{"id": "g"}]}
        )  # fmt: skip
        msg = next_card(gm)
        before = gob_hp()
        row = option_on(gm, msg, "g", "Hurl Through Hell")
        assert "incapacitated" in row["added"]
        assert gob_hp() == before - 80  # 8d10 Psychic
        assert resource_used("hurl_through_hell") == 1


def test_potent_cantrip_half_damage_on_a_save(client: TestClient, dice: FixedDice) -> None:
    from app import compendium

    wizard = built("wizard", 3)
    entry = compendium.get("spell", "srd-2024_acid-splash")
    wizard["spells"].append(build5e._spell_from(entry, "wizard", False).model_dump())
    with client.websocket_connect(WS) as gm:
        setup_with(gm, wizard, big())
        dice.face = 20
        card = cast(gm, "Acid Splash", ["g"])
        row = card["rows"][0]
        assert row["outcome"] == "saved" and row["taken"] == 3  # half of 1d6
