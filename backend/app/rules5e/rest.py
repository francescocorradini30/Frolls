"""Rest recovery (SRD 5.2) in one place: what a Short Rest and a Long Rest give back on a
stored sheet (a dict, changed in place). Pure but for the dice, rolled with `roll`."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from app.i18n import L, join

Roll = Callable[[str], dict[str, Any]]


def short_rest(data: dict[str, Any]) -> list[list[Any]]:
    """Resources back on a Short Rest (all, or one use with `short_regain` "one"), Pact
    Magic slots, items whose charges come back on a Short Rest. The card's fields."""
    for r in data["resources"]:
        if r["reset"] == "short" or r.get("short_regain") == "all":
            r["used"] = 0
        elif r.get("short_regain") == "one":
            r["used"] = max(0, r["used"] - 1)
    back = [L("resources")]
    if data["spellcasting"].get("pact"):
        data["spellcasting"]["pact"]["used"] = 0
        back.append(L("Pact Magic slots"))
    charged = [
        i for i in data["inventory"] if i.get("charges") and i["charges"]["reset"] == "short"
    ]
    for item in charged:
        item["charges"]["used"] = 0
    if charged:
        back.append(L("item charges"))
    return [[L("Restored"), join(back, ", ")]]


def long_rest(data: dict[str, Any], roll: Roll) -> tuple[list[list[Any]], list[dict[str, Any]]]:
    """All Hit Points and Hit Point Dice, spell slots, resources, one Exhaustion level less;
    items regain their charges (rolled with `regain`, all without); a human's Heroic
    Inspiration. (fields, rolls) of the card; a field's `[[#n]]` points at `rolls[n]`."""
    data["hp"]["current"], data["hp"]["temp"] = data["hp"]["max"], 0
    data["hit_dice"]["spent"] = 0
    data["death_saves"] = {"successes": 0, "failures": 0}
    tired = data["exhaustion"]
    data["exhaustion"] = max(0, tired - 1)
    for slot in data["spellcasting"]["slots"].values():
        slot["used"] = 0
    for r in data["resources"]:
        if r["reset"] in ("short", "long"):
            r["used"] = 0
    if data["spellcasting"].get("pact"):
        data["spellcasting"]["pact"]["used"] = 0
    fields: list[list[Any]] = [
        [L("Restored"), L("hit points, hit point dice, spell slots and resources")]
    ]
    if tired:
        fields.append([L("Exhaustion level"), f"{tired} → {tired - 1}"])
    rolls: list[dict[str, Any]] = []
    for item in data["inventory"]:
        ch = item.get("charges")
        if not ch or ch["reset"] not in ("dawn", "long", "short") or not ch["used"]:
            continue
        if ch["regain"]:
            result = roll(ch["regain"])
            rolls.append(result)
            ch["used"] = max(0, ch["used"] - int(result["total"]))
            fields.append([item["name"], L("[[#{n}]] charges back", n=len(rolls) - 1)])
        else:
            ch["used"] = 0
    if data["build"]["species"].endswith("human"):
        # Resourceful: Heroic Inspiration after every Long Rest.
        data["heroic_inspiration"] = True
    return fields, rolls
