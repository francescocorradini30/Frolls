"""GM roll requests: group checks, GM-only checks, blind checks (docs/design/gm-tools.md §3).

A request is one card of kind "check" with a row per token. Monsters, players who are offline
(or don't roll their own) and blind requests roll at once; the others are pending rows the
player rolls from the prompt tray (`combat.roll`, resolved by `_resolve_check_row`)."""

from __future__ import annotations

from typing import Any

from app.game import protocol as p
from app.game.server.base import SKILL_LABELS, Connection, GameError, ServerBase
from app.game.server.capture import captured
from app.i18n import L
from app.models import MapObject
from app.rules5e import rolls as rolls5e
from app.rules5e import sheet as sheet5e
from app.rules5e.data import ABILITIES, ABILITY_NAMES, SKILLS


def check_label(roll: str, key: str) -> str:
    if roll == "skill":
        return SKILL_LABELS[key]
    if roll == "save":
        return L("{ability} save", ability=ABILITY_NAMES[key])
    return L("{ability} check", ability=ABILITY_NAMES[key])


def group_result(rows: list[dict[str, Any]], rule: str) -> dict[str, Any] | None:
    """The group's verdict once every row is rolled: succeeds if at least half (or all)
    succeed. None while rows wait, without a DC, or with the rule off."""
    if rule == "none" or any(r.get("outcome") == "pending" for r in rows):
        return None
    done = [r for r in rows if r.get("outcome") in ("passed", "failed")]
    if len(done) < 2:
        return None
    passed = sum(r["outcome"] == "passed" for r in done)
    need = len(done) if rule == "all" else (len(done) + 1) // 2
    return {"passed": passed, "total": len(done), "success": passed >= need}


class ChecksMixin(ServerBase):
    @captured("check.request", "asked for a check")
    async def on_check_request(self, conn: Connection, msg: p.CheckRequest) -> None:
        player = self._require_gm(conn)
        assert self.capture is not None
        if msg.roll == "skill" and msg.key not in SKILLS:
            raise GameError("unknown skill")
        if msg.roll != "skill" and msg.key not in ABILITIES:
            raise GameError("unknown ability")
        if msg.passive and msg.roll == "save":
            raise GameError("saving throws have no passive score")
        targets = [self.objects[i] for i in dict.fromkeys(msg.token_ids) if i in self.objects]
        targets = [t for t in targets if t.kind == "token"]
        if not targets:
            raise GameError("select the tokens that roll")
        label = check_label(msg.roll, msg.key)
        if msg.passive:
            label = L("Passive {check}", check=label)
        self.capture.summary = f"asked for {label}" + (f" (DC {msg.dc})" if msg.dc else "")
        blind = msg.mode == "blind"
        card: dict[str, Any] = {
            "v": 1,
            "kind": "check",
            "author_id": player.id,
            "actor_id": None,
            "actor_name": player.name,
            "actor_monster": False,
            "action": label,
            "hidden": blind,
            "seqs": [],
            "undone_seqs": [],
            "turn": None,
            "rows": [],
            "check": {"roll": msg.roll, "key": msg.key, "dc": msg.dc, "mode": msg.mode},
        }
        inline: list[dict[str, Any]] = []
        for target in targets:
            row: dict[str, Any] = {
                "token_id": target.id,
                "name": target.props.get("name") or "Token",
                "monster": self._is_monster(target),
                "players": list(target.props.get("controlled_by") or []),
                "dc": msg.dc,
            }
            if msg.passive:
                self._passive_row(row, target, msg.roll, msg.key, msg.dc)
            elif not blind and self._rolls_own_save(target):
                row["outcome"] = "pending"
            else:
                self._resolve_check_row(card, inline, row, target, "normal")
            card["rows"].append(row)
        card["group"] = group_result(card["rows"], self.option("group_check_rule"))
        await self._post_chat(
            player, player.name, "", {"main": None, "inline": inline, "card": card},
            gm_only=blind,
        )  # fmt: skip

    def _passive_row(
        self, row: dict[str, Any], target: MapObject, roll: str, key: str, dc: int | None
    ) -> None:
        sheet = self._sheet_for_token(target)
        bonus = 0
        if sheet:
            bonus = (
                sheet5e.skill_bonus(sheet, key)
                if roll == "skill"
                else sheet5e.ability_mod(sheet, key)
            )
            bonus += rolls5e.exhaustion_penalty(sheet.exhaustion)
        row["total"] = 10 + bonus
        row["outcome"] = "rolled" if dc is None else ("passed" if row["total"] >= dc else "failed")

    def _resolve_check_row(
        self,
        card: dict[str, Any],
        inline: list[dict[str, Any]],
        row: dict[str, Any],
        target: MapObject,
        mode: str,
    ) -> None:
        check = card["check"]
        success, text, result = self._roll_test(
            target, check["roll"], check["key"], check["dc"], mode
        )
        if result is not None:
            inline.append(result)
            row["d20"] = len(inline) - 1
            row["total"] = int(result["total"])
            row["natural"] = rolls5e.natural(result)
        else:
            row["notes"] = [text]
        row["outcome"] = "rolled" if success is None else ("passed" if success else "failed")
