"""SRD importer: parsing Open5e stat blocks and spells (fixtures, no network)."""

import json
import sys
from pathlib import Path

from app.compendium import entries
from app.rules5e.sheet import Sheet

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import import_srd  # noqa: E402

FIXTURES = Path(__file__).parent / "fixtures" / "open5e"


def fixture(name: str) -> dict[str, dict]:
    items = json.loads((FIXTURES / f"{name}.json").read_text(encoding="utf8"))
    return {i["name"]: i for i in items}


def test_dragon_stat_block() -> None:
    sheet = import_srd.monster(fixture("creatures")["Adult Black Dragon"])["sheet"]
    Sheet.model_validate(sheet)
    attacks = {a["name"]: a for a in sheet["attacks"]}
    rend = attacks["Rend"]
    assert rend["reach"] == 10 and rend["to_hit"] == 11 and rend["damage"] == "2d6+6"
    assert rend["extra_damage"] == [{"formula": "1d8", "type": "acid"}]
    breath = attacks["Acid Breath"]
    assert breath["recharge"] == 5 and breath["area"] == {"shape": "line", "size_ft": 60}
    assert attacks["Cloud of Insects"]["cost"] == "legendary"
    assert attacks["Pounce (Rend)"]["cost"] == "legendary"
    assert sheet["multiattack"] == [{"attack_id": rend["id"], "count": 3}]
    assert sheet["legendary_uses"] == 3 and sheet["legendary_resistance"] == 3


def test_multiattack_with_mixed_attacks() -> None:
    sheet = import_srd.monster(fixture("creatures")["Tarrasque"])["sheet"]
    names = {a["id"]: a["name"] for a in sheet["attacks"]}
    assert [(names[s["attack_id"]], s["count"]) for s in sheet["multiattack"]] == [
        ("Bite", 1),
        ("Claw", 3),
    ]


def test_spell_fields() -> None:
    spells = fixture("spells")
    fireball = import_srd.spell(spells["Fireball"])["spell"]
    assert fireball["range_ft"] == 150 and fireball["area"] == {"shape": "sphere", "size_ft": 20}
    assert import_srd.spell(spells["Cure Wounds"])["spell"]["range_ft"] == 5
    shield = import_srd.spell(spells["Shield"])["spell"]
    assert shield["casting_time"] == "reaction" and shield["range_ft"] == 0


def test_compendium_files_are_valid_and_small() -> None:
    data = Path(__file__).resolve().parent.parent / "app" / "compendium" / "data"
    # 760 KB since stage 15b: every "plus" damage part and condition-only save action.
    assert (data / "monsters.json").stat().st_size < 760_000
    assert (data / "spells.json").stat().st_size < 500_000
    for entry in entries("monster").values():
        Sheet.model_validate(entry["sheet"])
