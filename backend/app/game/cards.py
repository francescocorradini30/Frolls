"""Combat cards: the structured chat card of a combat action, and what each viewer sees.

A card lives in `chat_messages.roll` as `{"main": None, "inline": [rolls], "card": {...}}`:

    {v, kind, author_id, actor_id, actor_name, actor_monster, action, hidden,
     seqs: [event seqs, the first made the card], undone_seqs: [...], undone_by,
     turn: {round, entry} | None,
     rows: [{token_id, name, monster, outcome, d20 (index in inline), total, natural, ac,
             dc, save, damage: [{roll, formula, type, total, seq}], taken, hp, state,
             notes, added, conc}],
     reasons, warnings, notes}

Players don't see monsters' dice (game option), AC (option) or hit points beyond what the
"monsters' hit points" option allows. Pure functions.
"""

from typing import Any


def private_check(roll: dict[str, Any] | None) -> bool:
    """A check card whose totals each player sees only for their own tokens."""
    card = (roll or {}).get("card") or {}
    return card.get("kind") == "check" and (card.get("check") or {}).get("mode") == "gm"


def redact(
    roll: dict[str, Any],
    npc_hp: str,
    show_ac: bool,
    hide_rolls: bool,
    viewer_id: str | None = None,
) -> dict[str, Any]:
    """The card as a player sees it (the GM sees everything)."""
    card = roll.get("card")
    if card is None:
        return roll
    inline = list(roll.get("inline") or [])
    if private_check(roll):
        # Other players' totals stay hidden: only the outcome (✓/✗ with a DC) is shown.
        rows = []
        for row in card.get("rows", []):
            row = dict(row)
            if viewer_id not in (row.get("players") or []):
                if isinstance(row.get("d20"), int) and row["d20"] < len(inline):
                    inline[row["d20"]] = None
                for key in ("d20", "total", "natural", "notes"):
                    row.pop(key, None)
            rows.append(row)
        return {**roll, "inline": inline, "card": {**card, "rows": rows}}
    rows = []
    hide_actor_dice = hide_rolls and card.get("actor_monster")
    for row in card.get("rows", []):
        row = dict(row)
        # GM-only bookkeeping of the row (Legendary Resistance).
        row.pop("before", None)
        row.pop("lr", None)
        if row.get("monster"):
            if not show_ac:
                row.pop("ac", None)
            if npc_hp != "full":
                row.pop("hp", None)
                if npc_hp == "hidden":
                    row.pop("state", None)
        if hide_actor_dice:
            if isinstance(row.get("d20"), int) and row["d20"] < len(inline):
                inline[row["d20"]] = None
            for key in ("d20", "total", "natural"):
                row.pop(key, None)
        rows.append(row)
    out = {**card, "rows": rows}
    out.pop("pending_gm", None)
    if hide_actor_dice:
        out["reasons"] = []
    return {**roll, "inline": inline, "card": out}
