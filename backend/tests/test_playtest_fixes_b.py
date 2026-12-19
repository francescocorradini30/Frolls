"""Medium bugs of the 2026-12-18 playtests (stage 15b: B32-B50, B52, B53)."""

from fastapi.testclient import TestClient

from app import compendium
from app.game.server import server
from app.rules5e import build as b
from app.rules5e import geometry, resolve
from app.rules5e import sheet as sheet5e
from app.rules5e.sheet import Sheet
from tests.conftest import FixedDice
from tests.test_actions import next_card, setup
from tests.test_game import WS, join, recv, token


def _attacks(key: str) -> dict[str, dict]:
    monster = compendium.get("monster", key)
    assert monster
    return {a["name"]: a for a in monster["sheet"]["attacks"]}


def test_monster_plus_damage_is_imported() -> None:  # B52
    bite = _attacks("srd-2024_giant-spider")["Bite"]
    assert (bite["damage"], bite["damage_type"]) == ("1d8+3", "piercing")
    assert bite["extra_damage"] == [{"formula": "2d6", "type": "poison"}]
    rend = _attacks("srd-2024_adult-blue-dragon")["Rend"]
    assert rend["damage_type"] == "slashing"  # Open5e's fields swap it with the Lightning part
    assert rend["extra_damage"] == [{"formula": "1d10", "type": "lightning"}]
    assert _attacks("srd-2024_baboon")["Bite"]["damage"] == "1d4-1"


def test_condition_only_save_actions_are_buttons() -> None:  # B53
    web = _attacks("srd-2024_giant-spider")["Web"]
    assert web["kind"] == "save" and (web["save"], web["dc"]) == ("dex", 13)
    assert web["recharge"] == 5 and web["range_normal"] == 60
    assert web["effects"][0]["effect"]["modifiers"] == [
        {"kind": "condition", "types": ["restrained"]}
    ]


def test_damage_only_with_advantage() -> None:  # B46
    scimitar = _attacks("srd-2024_goblin-warrior")["Scimitar"]
    assert scimitar["extra_damage"] == [{"formula": "1d4", "type": "slashing", "advantage": True}]
    goblin = Sheet.model_validate({"kind": "npc", "attacks": [scimitar]})
    attack = goblin.attacks[0]
    me = resolve.Combatant("g", "Goblin", goblin, [], frozenset(), geometry.Box(35, 35, 70, 70))

    def formulas(conditions: frozenset[str]) -> list[str]:
        target = resolve.Combatant(
            "t", "Lilla", Sheet.model_validate({"kind": "npc", "ac": 5}), [], conditions,
            geometry.Box(105, 35, 70, 70),
        )

        def roller(formula: str) -> dict:
            if "d20" in formula:
                return {"total": 15, "rolls": [{"sides": 20, "results": [14], "kept": [14]}]}
            return {"total": 2, "rolls": []}

        r = resolve.attack(me, attack, target, resolve.Context(roller, 70.0))
        return [d.formula for d in r.damage]

    assert formulas(frozenset()) == ["1d6+2"]
    assert formulas(frozenset({"restrained"})) == ["1d6+2", "1d4"]


def test_combat_start_skips_the_dead_and_cards(client: TestClient, dice: FixedDice) -> None:
    # B45, B60
    with client.websocket_connect(WS) as gm:
        page = join(gm, "gm", "Master", gm=True)["page_id"]
        setup(gm, page)
        dead = token(page, "d", represents="gob", name="Goblin 2")
        dead["props"]["statuses"] = ["dead"]
        card = token(page, "c", name="Bane")
        card["props"] |= {"card": {"deck_id": "x", "card_id": "y"}, "controlled_by": ["gm"]}
        gm.send_json({"type": "obj.create", "objects": [dead, card]})
        recv(gm, "obj.upsert")
        gm.send_json({"type": "combat.start"})
        recv(gm, "game")
        assert {e["object_id"] for e in server.game.turn_order} == {"h", "g"}


def test_class_skills_leave_out_the_background_ones() -> None:  # B32
    build = b.quick_build("cleric", 1, background="srd-2024_acolyte")
    background = set(compendium.get("background", "srd-2024_acolyte")["skills"])
    build.choices["cleric:skills"] = []
    choice = next(c for c in b.choices(build) if c.id == "cleric:skills")
    assert background and not background & {o["key"] for o in choice.options}


def test_magic_initiate_leaves_out_spells_already_known() -> None:  # B33
    build = b.quick_build("cleric", 1, background="srd-2024_acolyte")
    cantrips = build.choices["cleric:cantrips"]
    mi = next(c for c in b.choices(build) if c.id == "background:cantrips")
    assert not set(cantrips) & ({o["key"] for o in mi.options} - set(mi.picked))
    cls = next(c for c in b.choices(build) if c.id == "cleric:cantrips")
    assert not set(mi.picked) & ({o["key"] for o in cls.options} - set(cls.picked))
    assert not b.validate(build)


def test_feature_formulas_are_filled_in() -> None:  # B39
    sheet = b.apply_build(Sheet(), b.quick_build("cleric", 2, background="srd-2024_acolyte"))
    uses = sheet5e.derive(sheet.model_dump())["uses"]
    names = {f.id: f.name for f in sheet.features}
    by_name = {names[k]: v for k, v in uses.items()}
    wis = sheet5e.ability_mod(sheet, "wis")
    assert by_name["Divine Spark: heal"] == f"1d8{wis:+d}"
    assert not any("{" in v or "@" in v or "(" in v for v in uses.values())
    assert by_name.get("Turn Undead", "") == ""  # Sear Undead only from level 5


def test_hide_and_check_actions(client: TestClient, dice: FixedDice) -> None:  # B41
    with client.websocket_connect(WS) as gm:
        page = join(gm, "gm", "Master", gm=True)["page_id"]
        setup(gm, page)
        dice.face = 20
        card = act_standard(gm, "h", "hide")
        row = card["roll"]["card"]["rows"][0]
        assert row["outcome"] == "saved" and row["dc"] == 15
        effects = server.objects["h"].props["effects"]
        assert any(e["name"] == "Hidden" for e in effects)
        card = act_standard(gm, "h", "study", choice="arcana")
        row = card["roll"]["card"]["rows"][0]
        assert row["outcome"] == "rolled" and "total" in row


def act_standard(ws, actor: str, what: str, **extra) -> dict:
    ws.send_json({"type": "combat.act", "actor_id": actor,
                  "action": {"kind": "standard", "id": what}, "targets": [], **extra})
    return next_card(ws, "chat")
