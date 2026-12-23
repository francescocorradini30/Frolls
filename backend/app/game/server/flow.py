"""GameServer handlers: the flow of a combat.

Start (round 0, setup): the creatures go in the tracker; monsters roll initiative at once,
players roll their own from a prompt (or it is rolled for them). Begin: what is still
missing is rolled, the tracker is sorted, round 1 starts. Turns: one creature at a time,
or one side at a time with side initiative; defeated creatures are skipped; initiative can
be rolled again every round. End: a summary card, timed effects end, the tracker empties.
"""

from __future__ import annotations

import uuid
from typing import Any

from app.dice import roll as dice_roll
from app.game import chat
from app.game import protocol as p
from app.game.server.base import Connection, GameError, ServerBase
from app.game.server.capture import captured
from app.i18n import L
from app.models import MapObject, Player
from app.rules5e import effects as effects5e
from app.rules5e import rolls as rolls5e
from app.rules5e import sheet as sheet5e
from app.rules5e.data import CR_XP
from app.rules5e.modifiers import Roll

SIDE_NAMES = {"party": L("The party"), "hostile": L("The foes"), "neutral": L("Others")}


class FlowMixin(ServerBase):
    # --- Who is who ---------------------------------------------------------------

    def _defeated(self, obj: MapObject | None) -> bool:
        """Dead, or a monster at 0 hit points: its turns are skipped (option)."""
        if obj is None:
            return False
        down = "dead" in (obj.props.get("statuses") or [])
        if not down and self._is_monster(obj):
            bar = obj.props.get("bar1") or {}
            down = bar.get("max") is not None and int(bar.get("value") or 0) <= 0
        # A Troll at 0 hit points still gets its turn: it may regenerate.
        return down and not self._may_revive(obj)

    def _active_count(self, order: list[dict[str, Any]]) -> int:
        """How many entries at the head of the tracker are acting now: one, or the whole side
        with side initiative."""
        if not order:
            return 0
        if self.option_or("initiative_mode", "grouped") != "sides" or not order[0].get("side"):
            return 1
        side = order[0]["side"]
        n = 0
        for e in order:
            if e.get("side") != side:
                break
            n += 1
        return n

    def _active_entries(self) -> list[dict[str, Any]]:
        assert self.game is not None
        order = self.game.turn_order
        if self.game.settings.get("round", 0) < 1:
            return []
        return order[: self._active_count(order)]

    # --- Initiative rolls -------------------------------------------------------------

    def _initiative_roll(
        self, obj: MapObject | None, mode: str = "normal", surprised: bool = False
    ) -> dict[str, Any]:
        """d20 + initiative bonus; surprised or incapacitated creatures roll with
        disadvantage (SRD 5.2), invisible ones with advantage."""
        sheet = self._sheet_for_token(obj) if obj else None
        conditions = frozenset(obj.props.get("statuses") or []) if obj else frozenset()
        extra_dis = ["disadvantage: surprised"] if surprised else []
        # Feral Instinct: Advantage on Initiative.
        mods = effects5e.roll_mods(self._modded(obj, sheet), Roll("initiative", "dex"))
        test = rolls5e.d20_test(
            "initiative",
            mode,
            None,
            conditions,
            extra_adv=mods.adv,
            extra_dis=[*extra_dis, *mods.dis],  # type: ignore[arg-type]
        )
        bonus = sheet5e.initiative(sheet) if sheet else 0
        return chat.roll_to_dict(dice_roll(test.formula(bonus)))

    def _rolls_own_initiative(self, obj: MapObject) -> bool:
        if not self.option_or("players_roll", True) or self._is_monster(obj):
            return False
        online = self._online_ids()
        return any(pid in online for pid in obj.props.get("controlled_by") or [])

    def _sort_order(self, order: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Highest initiative first; ties by Dexterity; with side initiative, sides stay
        together."""
        return sorted(order, key=self._turn_key, reverse=True)

    # --- Start, begin, end ----------------------------------------------------------

    @captured("combat.start", "combat starts")
    async def on_combat_start(self, conn: Connection, msg: p.CombatStart) -> None:
        player = self._require_gm(conn)
        assert self.game is not None
        # Two or more selected tokens: just those. Otherwise every living creature on the
        # page (a single selected token is usually just the last one clicked), with that token.
        # A card played on the table is a token too, never a creature.
        chosen = [o for o in (self.objects.get(i) for i in msg.token_ids) if o]
        if len(chosen) > 1:
            tokens = chosen
        else:
            page = conn.viewing or self.player_page(player)
            tokens = [
                o
                for o in self.objects.values()
                if o.page_id == page
                and o.layer == "objects"
                and (self._sheet_for_token(o) or o.props.get("controlled_by"))
                and not self._defeated(o)
            ]
            tokens += [o for o in chosen if o not in tokens]
        tokens = [o for o in tokens if o.kind == "token" and not o.props.get("card")]
        if not tokens:
            raise GameError("no creatures to put in the tracker: select some tokens")
        mode = self.option_or("initiative_mode", "grouped")
        existing = {e.get("object_id"): dict(e) for e in self.game.turn_order}
        rolls: list[dict[str, Any]] = []
        rows: list[list[str]] = []
        order: list[dict[str, Any]] = []
        shared: dict[str, int] = {}
        for t in tokens:
            entry = existing.pop(t.id, None) or {
                "id": str(uuid.uuid4()),
                "object_id": t.id,
                "name": t.props.get("name") or "Token",
            }
            entry["side"] = self.disposition(t)
            entry["used"], entry["moved"], entry["attacks"] = {}, 0, 0
            if mode == "sides":
                if entry["side"] not in shared:
                    # One plain d20 per side, no modifiers.
                    result = chat.roll_to_dict(dice_roll("1d20"))
                    rolls.append(result)
                    shared[entry["side"]] = int(result["total"])
                    rows.append([SIDE_NAMES[entry["side"]], f"[[#{len(rolls) - 1}]]"])
                entry["value"], entry["awaiting"] = str(shared[entry["side"]]), False
            elif self._rolls_own_initiative(t):
                entry["value"], entry["awaiting"] = "", True
            else:
                key = (
                    t.props.get("represents") if mode == "grouped" and self._is_monster(t) else None
                )
                if key and key in shared:
                    entry["value"] = str(shared[key])
                else:
                    result = self._initiative_roll(t, surprised=bool(entry.get("surprised")))
                    await self._on_initiative(t)
                    rolls.append(result)
                    rows.append([entry["name"], f"[[#{len(rolls) - 1}]]"])
                    entry["value"] = str(int(result["total"]))
                    if key:
                        shared[key] = int(result["total"])
                entry["awaiting"] = False
            order.append(entry)
        order += existing.values()  # custom entries stay
        await self._save_turns(msg.type, "combat starts", self._sort_order(order), 0)
        waiting = [e["name"] for e in order if e.get("awaiting")]
        fields: list[list[Any]] = [[L("Initiative"), L("rolled for the monsters")]]
        if waiting:
            fields.append([L("Waiting for"), ", ".join(waiting)])
        await self._post_chat(
            player,
            "Frolls",
            "",
            {"main": None, "inline": [], "template": {"name": "default", "title": L("⚔ Combat!"),
                                                       "fields": fields}},
        )  # fmt: skip
        if rows:
            template = {"name": "default", "title": L("Initiative"), "fields": rows}
            await self._post_chat(
                player, player.name, "", {"main": None, "inline": rolls, "template": template},
                gm_only=True,
            )  # fmt: skip

    async def on_combat_initiative_roll(
        self, conn: Connection, msg: p.CombatInitiativeRoll
    ) -> None:
        player = conn.player
        assert player is not None and self.game is not None
        order = [dict(e) for e in self.game.turn_order]
        entry = next((e for e in order if e.get("object_id") == msg.token_id), None)
        obj = self.objects.get(msg.token_id)
        if entry is None or obj is None or not entry.get("awaiting"):
            raise GameError("no initiative to roll for this token")
        if not self._controls_entry(player, entry):
            raise GameError("roll for a token you control")
        result = self._initiative_roll(obj, msg.mode, bool(entry.get("surprised")))
        await self._on_initiative(obj)
        entry["value"], entry["awaiting"] = str(int(result["total"])), False
        round_ = self.game.settings.get("round", 0)
        await self._save_turns(
            msg.type,
            f"{entry['name']} rolled initiative",
            self._sort_order(order) if round_ < 1 else order,
        )
        template = {"name": "default", "title": L("{name}: initiative", name=entry["name"]),
                    "fields": [[L("Roll"), "[[#0]]"]]}  # fmt: skip
        await self._post_chat(
            player, entry["name"], "", {"main": None, "inline": [result], "template": template}
        )

    @captured("combat.begin", "round 1")
    async def on_combat_begin(self, conn: Connection, msg: p.CombatBegin) -> None:
        player = self._require_gm(conn)
        assert self.game is not None
        order = [dict(e) for e in self.game.turn_order]
        if not order:
            raise GameError("the tracker is empty: start a combat first")
        rolls: list[dict[str, Any]] = []
        rows: list[list[str]] = []
        for e in order:
            if e.get("awaiting"):
                obj = self.objects.get(e.get("object_id") or "")
                result = self._initiative_roll(obj, surprised=bool(e.get("surprised")))
                rolls.append(result)
                rows.append([e["name"], f"[[#{len(rolls) - 1}]]"])
                e["value"], e["awaiting"] = str(int(result["total"])), False
        order = self._sort_order(order)
        for e in order:
            e["used"], e["moved"], e["attacks"] = {}, 0, 0
        self._set_round_head(order[0]["id"])
        await self._save_turns(msg.type, "round 1", order, 1)
        if rows:
            template = {"name": "default", "title": L("Initiative (rolled for)"), "fields": rows}
            await self._post_chat(
                player, player.name, "", {"main": None, "inline": rolls, "template": template}
            )
        await self._turn_divider()
        for e in self._active_entries():
            await self._on_turn_start(e)

    @captured("combat.end", "combat ends")
    async def on_combat_end(self, conn: Connection, msg: p.CombatEnd) -> None:
        player = self._require_gm(conn)
        assert self.game is not None
        order = self.game.turn_order
        rounds = self.game.settings.get("round", 0)
        defeated: list[str] = []
        xp = 0
        ids = {e.get("object_id") for e in order}
        for obj_id in ids:
            obj = self.objects.get(obj_id or "")
            if obj is None or not self._defeated(obj):
                continue
            defeated.append(obj.props.get("name") or "Token")
            sheet = self._sheet_for_token(obj)
            if sheet and sheet.kind == "npc":
                xp += CR_XP.get(sheet.cr, 0)
        # Timed effects (spells, conditions with a duration) end with the fight.
        ended = {
            o.id: [e.id for e in self._effects(o) if e.ending]
            for o in self.objects.values()
            if o.props.get("effects")
        }
        await self._drop_effects({k: v for k, v in ended.items() if v}, "combat ended")
        await self._save_turns(msg.type, "combat ends", [], 0)
        party = [
            e
            for e in order
            if (o := self.objects.get(e.get("object_id") or "")) and not self._is_monster(o)
        ]
        fields: list[list[Any]] = [
            [L("Rounds"), str(rounds)],
            [L("Defeated"), ", ".join(sorted(defeated)) or L("none")],
        ]
        if xp:
            share = (
                L("{xp} ({each} each for {n})", xp=xp, each=xp // len(party), n=len(party))
                if party
                else str(xp)
            )
            fields.append([L("XP"), share])
            pcs = {
                o.props.get("represents")
                for e in party
                if (o := self.objects.get(e.get("object_id") or "")) and o.props.get("represents")
            }
            if pcs:
                ids = ",".join(sorted(pcs))
                if self.option_or("advancement", "free") == "milestone":
                    # Levels come from the GM, not from XP.
                    fields.append(["", L("[🏆 Give rewards](!award 0 {ids})", ids=ids)])
                else:
                    fields.append(["", L("[🏆 Award XP](!award {xp} {ids})", xp=xp, ids=ids)])
        template = {"name": "default", "title": L("Combat over"), "fields": fields}
        await self._post_chat(
            player, "Frolls", "", {"main": None, "inline": [], "template": template}
        )

    # --- Turns -------------------------------------------------------------------

    def _set_round_head(self, entry_id: str) -> None:
        """Remember which entry opens the round (ties in initiative make it ambiguous)."""
        assert self.game is not None
        if self.capture is not None:
            self._touch_turns()
        self.game.settings = {**self.game.settings, "round_head": entry_id}

    async def _turn_divider(self) -> None:
        """A thin line in the chat: whose turn it is, in which round."""
        assert self.game is not None
        active = self._active_entries()
        if not active:
            return
        round_ = self.game.settings.get("round", 0)
        if len(active) > 1:
            who: Any = SIDE_NAMES.get(active[0].get("side") or "", L("Side"))
        else:
            who = active[0]["name"]
        gm = next((pl for pl in self.players.values() if pl.is_gm), None)
        speaker = gm or self.actor
        if speaker is None:
            return
        line = L("Round {n} · {who}", n=round_, who=who)
        await self._post_chat(speaker, "Frolls", line, None, kind="turn")

    async def _next_turn(self, player: Player) -> None:
        """End the current turn (or side) and start the next one: defeated creatures are
        skipped; a new round may roll initiative again."""
        assert self.game is not None
        order = [dict(e) for e in self.game.turn_order]
        if not order:
            return
        count = self._active_count(order)
        ended = order[:count]
        round_ = self.game.settings.get("round", 0)
        # The round starts again when the creature that opened it comes back on top.
        head = self.game.settings.get("round_head")
        if head not in {e["id"] for e in order}:
            # Remembered from now on: with tied initiatives the highest is ambiguous, and
            # computed again on each turn it would never come back on top.
            head = _round_head(order)
            self._set_round_head(head)
        rotated = order[count:] + ended
        new_round = any(e["id"] == head for e in rotated[: self._active_count(rotated)])
        if self.option_or("skip_defeated", True):
            for _ in range(len(rotated)):
                first = self.objects.get(rotated[0].get("object_id") or "")
                if not self._defeated(first) or all(
                    self._defeated(self.objects.get(e.get("object_id") or "")) for e in rotated
                ):
                    break
                rotated = rotated[1:] + rotated[:1]
                new_round = new_round or rotated[0]["id"] == head
        old_round = round_
        if new_round and round_ >= 1:
            round_ += 1
            if self.option_or("initiative_reroll", False):
                rotated = await self._reroll(rotated)
                self._set_round_head(rotated[0]["id"])
        for e in rotated[: self._active_count(rotated)]:
            e["used"], e["moved"], e["attacks"] = {}, 0, 0
        await self._save_turns(
            "turn.next", f'ended the turn of "{ended[0]["name"]}"', rotated, round_
        )
        for e in ended:
            await self._on_turn_end(e, f"{old_round}:{ended[0]['id']}")
        await self._turn_divider()
        for e in self._active_entries():
            await self._on_turn_start(e)

    async def _previous_turn(self) -> None:
        """Back to the creature (or side) that acted before this one, with what it had used:
        only the tracker moves, what the start and end of the turns did stays."""
        assert self.game is not None and self.capture is not None
        order = [dict(e) for e in self.game.turn_order]
        round_ = self.game.settings.get("round", 0)
        if not order or round_ < 1:
            raise GameError("combat has not started")
        head = self.game.settings.get("round_head")
        if head not in {e["id"] for e in order}:
            head = _round_head(order)
            self._set_round_head(head)
        skip = self.option_or("skip_defeated", True)
        for _ in range(len(order)):
            if any(e["id"] == head for e in order[: self._active_count(order)]):
                round_ -= 1
            if round_ < 1:
                raise GameError("this is the first turn of the combat")
            back = 1
            if self.option_or("initiative_mode", "grouped") == "sides" and order[-1].get("side"):
                side = order[-1]["side"]
                while back < len(order) and order[-back - 1].get("side") == side:
                    back += 1
            order = order[-back:] + order[:-back]
            first = self.objects.get(order[0].get("object_id") or "")
            if not (skip and self._defeated(first)):
                break
        summary = f'back to the turn of "{order[0]["name"]}"'
        await self._save_turns("turn.back", summary, order, round_)
        await self._turn_divider()

    async def _reroll(self, order: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """House rule: everyone rolls initiative again at the start of a round."""
        rolls: list[dict[str, Any]] = []
        rows: list[list[str]] = []
        sides: dict[str, int] = {}
        for e in order:
            obj = self.objects.get(e.get("object_id") or "")
            if obj is None:
                continue
            if self.option_or("initiative_mode", "grouped") == "sides" and e.get("side"):
                if e["side"] not in sides:
                    result = chat.roll_to_dict(dice_roll("1d20"))
                    rolls.append(result)
                    rows.append([SIDE_NAMES[e["side"]], f"[[#{len(rolls) - 1}]]"])
                    sides[e["side"]] = int(result["total"])
                e["value"] = str(sides[e["side"]])
                continue
            result = self._initiative_roll(obj)
            rolls.append(result)
            rows.append([e["name"], f"[[#{len(rolls) - 1}]]"])
            e["value"] = str(int(result["total"]))
        gm = next((pl for pl in self.players.values() if pl.is_gm), None)
        if gm and rows:
            template = {"name": "default", "title": L("New round: initiative"), "fields": rows}
            await self._post_chat(
                gm, "Frolls", "", {"main": None, "inline": rolls, "template": template}
            )
        return self._sort_order(order)


def _round_head(order: list[dict[str, Any]]) -> str:
    """Entry that starts a round: the highest initiative."""

    def value(e: dict[str, Any]) -> float:
        try:
            return float(e.get("value") or "-inf")
        except ValueError:
            return float("-inf")

    return max(order, key=value)["id"]
