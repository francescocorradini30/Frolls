"""GameServer handlers: reactions to a whole action (stages 7b, 7c).

Counterspell: a spell card offers the spell with `on` "cast_near" to the enemies within its
range that can still react. The caster of the first spell makes that spell's save against
the counterspeller's DC; on a failure every event of the first card is taken out by merge
(damage, effects, concentration and the slot come back) inside the counterspell's own
action, then the action used to cast it is spent again. One event, one undo step: undoing
the counterspell puts the first spell back. Legendary Resistance against it: the
counterspell's event is merged out (the spell comes back), then its slot and reaction are
spent again.

Opportunity attacks as reactions (Sentinel-like features, `Use.kind` "strike"): offered on
the row of an enemy's hit on someone else (`on` "ally_hit") or on the card of an enemy that
takes Disengage (`on` "disengage"); used, the bearer attacks that creature with its melee
attack and its reaction, on a card of its own, and the feature's effects go on the creature
if it hits (Halt).

Ready: the action is spent on the creature's turn, the attack or spell is held in its
tracker entry (`ready`, with the trigger the player wrote) and released later with the
reaction (`combat.act.readied`). A readied spell spends its slot at once and holds
concentration; whatever is not released is lost at the start of the creature's next turn.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import select

from app.db import session_scope
from app.game import permissions
from app.game import protocol as p
from app.game.server.base import Connection, GameError, ServerBase
from app.i18n import L
from app.models import Event, MapObject, Player
from app.rules5e import effects as effects5e
from app.rules5e import geometry
from app.rules5e import modifiers as mods5e
from app.rules5e import sheet as sheet5e
from app.rules5e.sheet import Sheet


class ReactionsMixin(ServerBase):
    def _check_live(self, card: dict[str, Any]) -> None:
        """A card whose action was undone or countered can't be played on any more."""
        if card.get("undone_by"):
            raise GameError("this action was undone")
        if _countered(card):
            raise GameError("this spell was countered")

    def _cast_near_options(self, caster: MapObject) -> list[dict[str, Any]]:
        """Spells with `on` "cast_near" (Counterspell) of the creatures hostile to the caster
        within their range, with their reaction free and the slots left."""
        out: list[dict[str, Any]] = []
        side = self.disposition(caster)
        for o in self.objects.values():
            if o.kind != "token" or o.id == caster.id or o.page_id != caster.page_id:
                continue
            if o.layer != "objects" and not (o.layer == "gm" and caster.layer == "gm"):
                continue
            if self.disposition(o) == side or not self._can_react(o) or self._cant(o, "cast"):
                continue
            sheet = self._sheet_for_token(o)
            if sheet is None or self._health(o)[0].current <= 0:
                continue
            gap = geometry.distance_ft(self._box(o), self._box(caster), self._cell(o))
            for sp in sheet.spells:
                if sp.on != "cast_near" or not sp.prepared:
                    continue
                if sp.range_ft is not None and gap > sp.range_ft:
                    continue
                slots = self._spell_slots(o, sheet, sp)
                if slots:
                    out.append(
                        {"id": sp.id, "name": sp.name, "by": o.id, "cost": "reaction",
                         "slots": slots, "on": "cast_near", "at": caster.id}
                    )  # fmt: skip
        return out

    async def _counter_option(self, conn: Connection, msg: p.CombatOption) -> None:
        """Counterspell used on a spell card (see the module doc)."""
        player = conn.player
        assert player is not None
        row = await self._load_card(msg.card_id)
        roll = dict(row.roll or {})
        card = dict(roll["card"])
        self._check_live(card)
        option = next((o for o in card.get("options") or [] if o["id"] == msg.feature_id), None)
        user = self.objects.get(option["by"]) if option else None
        caster = self.objects.get(option.get("at") or "") if option else None
        if option is None or user is None or caster is None:
            raise GameError("this feature can't be used here")
        name = user.props.get("name") or "Token"
        if not permissions.controls(player, user):
            raise GameError("only who controls {name} can do that", name=name)
        if not self._can_react(user):
            raise GameError("{name} can't take a reaction now", name=name)
        held = self._cant(user, "cast")
        if held and not player.is_gm:
            raise GameError("{name} can't cast spells: {source}", name=name, source=held)
        sheet = self._sheet_for_token(user)
        character = self._represented(user)
        spell = next((s for s in sheet.spells if s.id == option["id"]), None) if sheet else None
        if sheet is None or character is None or spell is None:
            raise GameError("this feature can't be used here")
        slots = option.get("slots") or []
        slot = msg.slot or (slots[0] if slots else 0)
        if spell.level and slot not in slots:
            raise GameError("no level {slot} spell slots left", slot=slot)
        seqs = [s for s in card.get("seqs", []) if s not in card.get("undone_seqs", [])]
        async with session_scope() as s:
            events = list(
                await s.scalars(
                    select(Event).where(Event.game_id == self.game_id, Event.seq.in_(seqs))
                )
            )
        events.sort(key=lambda e: e.seq, reverse=True)
        caster_name = caster.props.get("name") or "Token"
        hidden = bool(card.get("hidden")) and player.is_gm
        summary = f"{name} casts {spell.name} on {caster_name}"
        async with self._action("combat.option", summary, True) as cap:
            cap.card_ids.append(row.id)
            cap.fold = []
            dc = sheet5e.spell_dc(sheet) or 10
            mods = effects5e.sourced(self._modded(user, sheet))
            info = self._spell_info(spell)
            raised, _ = mods5e.dc_bonus(mods, mods5e.Roll("save", **info))
            dc += raised
            ability = spell.save or "con"
            success, text, result = self._roll_save(caster, ability, dc, spell=info)
            if not success:
                # The first spell dissipates: everything it did comes back out.
                for e in events:
                    if "action" in e.data:
                        await self._merge_action(e.data["action"], "after")
                cost = (card.get("cast") or {}).get("cost") or ""
                caster_sheet = self._sheet_for_token(caster)
                if cost and caster_sheet is not None:
                    await self._spend(self.objects[caster.id], cost, caster_sheet)
            if spell.level > 0:
                await self._spend_slot(character, spell, slot, user)
            mine = self._sheet_for_token(user) or sheet
            await self._spend(self.objects[user.id], "reaction", mine)
            title = (
                L("{name} (cantrip)", name=spell.name)
                if spell.level == 0
                else L("{name} (level {level})", name=spell.name, level=slot)
            )
            counter = self._new_card(player, user, "spell", title, [], hidden)
            counter["save"] = {"ability": ability, "dc": dc, "half": False, "effects": [],
                               "name": spell.name}  # fmt: skip
            r: dict[str, Any] = {
                "token_id": caster.id,
                "name": caster_name,
                "monster": self._is_monster(caster),
                "outcome": "saved" if success else "failed",
                "effect": (
                    L("{action} goes on", action=card.get("action") or "")
                    if success
                    else L("{action} is countered", action=card.get("action") or "")
                ),
            }
            if result is not None:
                r["d20"], r["total"] = 0, int(result["total"])
            else:
                r["notes"] = [text]
            resist = self._legendary_resistance_left(caster)
            if not success and resist:
                # The caster may still keep its spell (see the module doc).
                r["lr"], r["before"] = resist, {}
                counter["counters"] = {"card_id": row.id, "by": user.id, "spell": spell.id,
                                       "slot": slot}  # fmt: skip
            counter["rows"].append(r)
            if spell.description:
                counter["text"] = spell.description
            await self._post_card(player, name, counter, [result] if result else [], hidden)
            notes, cap.fold = cap.fold, None
            seq = self.seq + 1
        # The first card: its counter options are gone, and it shows the outcome.
        card["options"] = (
            [o for o in card.get("options") or [] if o.get("by") != user.id] if success else []
        )
        if not card["options"]:
            card.pop("options")
        if not success:
            card["countered"] = {"by": name, "seq": seq}
        card["notes"] = [
            *card.get("notes", []),
            *notes,
            L("{name} casts {spell}: {caster} succeeds on the save", name=name, spell=spell.name,
              caster=caster_name)
            if success
            else L("{name} casts {spell}: the spell is countered", name=name, spell=spell.name),
        ]  # fmt: skip
        await self._store_turned(row, roll, card, card["rows"], seq)

    async def _resist_counter(self, card_id: int, target_id: str) -> None:
        """GM: the caster of a countered spell uses Legendary Resistance (see the module
        doc). One more step of both cards."""
        row = await self._load_card(card_id)
        roll = dict(row.roll or {})
        card = dict(roll["card"])
        self._check_live(card)
        info = card["counters"]
        rows = [dict(r) for r in card["rows"]]
        r = next((x for x in rows if x.get("token_id") == target_id), None)
        target = self.objects.get(target_id)
        first_row = await self._load_card(info["card_id"])
        first_roll = dict(first_row.roll or {})
        first = dict(first_roll["card"])
        countered = first.get("countered") or {}
        user = self.objects.get(info["by"])
        if r is None or target is None or user is None or r.get("outcome") != "failed":
            raise GameError("no failed saving throw to turn around here")
        if not _countered(first) or not self._legendary_resistance_left(target):
            raise GameError("no Legendary Resistance left")
        sheet = self._sheet_for_token(user)
        character = self._represented(user)
        spell = next((x for x in sheet.spells if x.id == info["spell"]), None) if sheet else None
        if sheet is None or character is None or spell is None:
            raise GameError("this feature can't be used here")
        async with session_scope() as s:
            event = await s.scalar(
                select(Event).where(Event.game_id == self.game_id, Event.seq == countered["seq"])
            )
        if event is None or "action" not in event.data:
            raise GameError("this action cannot be undone")
        name = target.props.get("name") or "Token"
        summary = f"{name} uses Legendary Resistance"
        async with self._action("combat.legendary", summary, True) as cap:
            cap.card_ids += [row.id, first_row.id]
            # The counterspell comes out whole, then what it cost is spent again.
            await self._merge_action(event.data["action"], "after")
            if spell.level > 0:
                await self._spend_slot(character, spell, int(info["slot"]), user)
            mine = self._sheet_for_token(self.objects[user.id]) or sheet
            await self._spend(self.objects[user.id], "reaction", mine)
            state = self._npc(self.objects[target.id])
            state["lr_used"] += 1
            await self._set_props({target.id: {"npc": state}}, "combat.legendary", summary)
            seq = self.seq + 1
        r["outcome"] = "saved"
        r["effect"] = L("{action} goes on", action=first.get("action") or "")
        r.pop("before", None)
        r["lr"] = self._legendary_resistance_left(self.objects[target.id])
        r["notes"] = [*r.get("notes", []), L("Legendary Resistance: succeeds instead")]
        await self._store_turned(row, roll, card, rows, seq)
        first["countered"] = {**countered, "resisted": seq}
        first["notes"] = [
            *first.get("notes", []),
            L("{name} uses Legendary Resistance: the spell goes on", name=name),
        ]
        await self._store_turned(first_row, first_roll, first, first["rows"], seq)

    # --- Opportunity attacks as reactions ---------------------------------------

    def _disengage_options(self, mover: MapObject) -> list[dict[str, Any]]:
        """Features with `on` "disengage" of the creatures hostile to a creature that takes
        Disengage, within their reach (or `range_ft`), with their reaction free."""
        out: list[dict[str, Any]] = []
        side = self.disposition(mover)
        for o in self.objects.values():
            if o.kind != "token" or o.id == mover.id or o.page_id != mover.page_id:
                continue
            if self.disposition(o) == side or not self._can_react(o):
                continue
            sheet = self._sheet_for_token(o)
            if sheet is None or self._health(o)[0].current <= 0:
                continue
            melee = [a for a in sheet.attacks if a.kind == "attack" and a.melee]
            gap = geometry.distance_ft(self._box(o), self._box(mover), self._cell(o))
            for f in sheet.features:
                u = f.use
                if u is None or u.on != "disengage" or not melee or not self._has_uses(sheet, f):
                    continue
                if gap > (u.range_ft or max(a.reach or 5 for a in melee)):
                    continue
                out.append(
                    {"id": f.id, "name": f.name, "by": o.id, "cost": "reaction",
                     "on": "disengage", "at": mover.id}
                )  # fmt: skip
        return out

    async def _reaction_attack(self, conn: Connection, msg: p.CombatOption) -> None:
        """An opportunity attack used from a card (see the module doc): on a row of an
        enemy's hit, or on the card of an enemy that took Disengage."""
        player = conn.player
        assert player is not None
        row = await self._load_card(msg.card_id)
        roll = dict(row.roll or {})
        card = dict(roll["card"])
        rows = [dict(r) for r in card["rows"]]
        self._check_live(card)
        r: dict[str, Any] | None = None
        option = next((o for o in card.get("options") or [] if o["id"] == msg.feature_id), None)
        if option is None:
            if msg.row is not None and msg.row < len(rows):
                r = rows[msg.row]
            else:
                r = next((x for x in rows if x.get("token_id") == msg.target_id), {})
            option = next((o for o in r.get("options") or [] if o["id"] == msg.feature_id), None)
        user = self.objects.get(option["by"]) if option else None
        foe = self.objects.get(option.get("at") or "") if option else None
        if option is None or user is None or foe is None:
            raise GameError("this feature can't be used here")
        name = user.props.get("name") or "Token"
        if not permissions.controls(player, user):
            raise GameError("only who controls {name} can do that", name=name)
        if not self._can_react(user):
            raise GameError("{name} can't take a reaction now", name=name)
        sheet = self._sheet_for_token(user)
        feature = next((f for f in sheet.features if f.id == option["id"]), None) if sheet else None
        melee = [a for a in sheet.attacks if a.kind == "attack" and a.melee] if sheet else []
        if sheet is None or feature is None or feature.use is None or not melee:
            raise GameError("this feature can't be used here")
        use = feature.use
        attack = max(melee, key=lambda a: a.reach or 5)
        act = p.CombatAct(
            type="combat.act",
            actor_id=user.id,
            action=p.ActAction(kind="attack", id=attack.id),
            targets=[p.ActTarget(id=foe.id)],
            reaction=True,
            hidden=bool(card.get("hidden")) and player.is_gm,
        )
        summary = f"{name} uses {feature.name}"
        async with self._action("combat.option", summary, True) as cap:
            cap.card_ids.append(row.id)
            await self._spend_feature(user, feature, summary)
            await self.on_combat_act(conn, act)
            made = cap.chat[-1].roll if cap.chat else None
            struck = ((made or {}).get("card") or {}).get("rows") or []
            if struck and struck[0].get("outcome") in ("hit", "critical hit"):
                # The row shows the effect: no message of its own.
                cap.fold = []
                levels = self._levels(self._sheet_for_token(user))
                for e in self._made(use.effects, "targets", user, False, None, levels):
                    effect = effects5e.Effect.model_validate(e)
                    await self._add_effect(effect, [self.objects[foe.id]], user)
                    struck[0]["added"] = sorted(
                        set(struck[0].get("added") or []) | effects5e.gives(effect)
                    )
                    struck[0]["effect"] = effect.name
                cap.fold = None
            seq = self.seq + 1
        note = L("{name} reacts: {option}", name=name, option=option["name"])
        if r is not None:
            self._used_option(r, option["id"], user.id, "reaction")
            r["notes"] = [*r.get("notes", []), note]
        else:
            card["options"] = [o for o in card.get("options") or [] if o.get("by") != user.id]
            if not card["options"]:
                card.pop("options")
            card["notes"] = [*card.get("notes", []), note]
        await self._store_turned(row, roll, card, rows, seq)

    # --- Ready -------------------------------------------------------------------

    def _entry_of(self, obj: MapObject) -> tuple[list[dict[str, Any]], dict[str, Any] | None]:
        """A copy of the turn order and the token's entry in it."""
        assert self.game is not None
        order = [dict(e) for e in self.game.turn_order]
        return order, next((e for e in order if e.get("object_id") == obj.id), None)

    async def _act_ready(
        self, player: Player, actor: MapObject, sheet: Sheet, msg: p.CombatAct
    ) -> None:
        """The Ready action: the action is spent now, the attack or spell is held until the
        trigger (released out of turn with the reaction) or the start of the next turn. A
        readied spell spends its slot now and holds concentration."""
        assert self.capture is not None and self.game is not None
        if self.game.settings.get("round", 0) < 1:
            raise GameError("Ready works in combat, in the turn order")
        plan = msg.ready
        trigger = (msg.trigger or "").strip()
        if plan is None or plan.kind not in ("attack", "spell"):
            raise GameError("pick the attack or spell to ready")
        if not trigger:
            raise GameError("say what triggers the readied action")
        name = actor.props.get("name") or "Token"
        slot: int | None = None
        notes: list[str] = []
        if plan.kind == "attack":
            attack = next((a for a in sheet.attacks if a.id == plan.id), None)
            if attack is None:
                raise GameError("this attack is not on the sheet")
            label = attack.name
        else:
            spell = next((s for s in sheet.spells if s.id == plan.id), None)
            character = self._represented(actor)
            if spell is None or character is None:
                raise GameError("this spell is not on the sheet")
            if spell.casting_time != "action":
                raise GameError("only a spell cast with an action can be readied")
            held = self._cant(actor, "cast")
            if held and not player.is_gm:
                raise GameError("{name} can't cast spells: {source}", name=name, source=held)
            slot = plan.slot or spell.level
            if spell.level > 0:
                await self._spend_slot(character, spell, slot, actor)
            await self._start_concentration(actor, spell.name)
            label = spell.name
            notes.append(L("held with concentration until the start of the next turn"))
        await self._spend(actor, "action", sheet)
        order, entry = self._entry_of(actor)
        if entry is None:
            raise GameError("{name} is not in the turn order", name=name)
        entry["ready"] = {"kind": plan.kind, "id": plan.id, "slot": slot, "name": label,
                          "trigger": trigger}  # fmt: skip
        await self._save_turns("turn.use", "", order)
        self.capture.summary = f"{name} readies {label}"
        card = self._new_card(player, actor, "use", L("Ready"), [], msg.hidden)
        card["rows"].append(
            {"token_id": actor.id, "name": name, "monster": self._is_monster(actor),
             "outcome": "affected",
             "effect": L("{name}, when: {trigger}", name=label, trigger=trigger)}
        )  # fmt: skip
        card["notes"] = notes
        await self._post_card(player, name, card, [], msg.hidden)

    async def _act_readied(
        self, player: Player, actor: MapObject, sheet: Sheet, msg: p.CombatAct
    ) -> None:
        """Release the readied attack or spell with the reaction, at the targets picked now."""
        assert self.capture is not None
        name = actor.props.get("name") or "Token"
        order, entry = self._entry_of(actor)
        ready = (entry or {}).get("ready")
        if entry is None or not ready:
            raise GameError("{name} has nothing readied", name=name)
        if not self._can_react(actor):
            raise GameError("{name} can't take a reaction now", name=name)
        if (
            ready["kind"] == "spell"
            and (actor.props.get("concentrating") or {}).get("name") != ready["name"]
        ):
            raise GameError("the readied spell was lost: concentration ended")
        entry.pop("ready")
        await self._save_turns("turn.use", "", order)
        act = msg.model_copy(
            update={"reaction": True, "readied": False,
                    "action": p.ActAction(kind=ready["kind"], id=ready["id"], slot=ready["slot"])}
        )  # fmt: skip
        if ready["kind"] == "attack":
            attack = next((a for a in sheet.attacks if a.id == ready["id"]), None)
            if attack is None:
                raise GameError("this attack is not on the sheet")
            await self._act_attack(player, actor, sheet, attack, act)
            return
        character = self._represented(actor)
        spell = next((s for s in sheet.spells if s.id == ready["id"]), None)
        if spell is None or character is None:
            raise GameError("this spell is not on the sheet")
        if not spell.concentration:
            # The energy was held with concentration: released, it ends.
            statuses = sorted(set(actor.props.get("statuses") or []) - {"concentrating"})
            await self._set_props(
                {actor.id: {"concentrating": None, "statuses": statuses or None}},
                "effect.concentration",
                f'"{name}" released {spell.name}',
            )
        targets = [t for t, _ in self._targets(player, act)]
        await self._cast(
            player, self.objects[actor.id], character, sheet, spell, ready["slot"], False,
            targets, act, free=True, choice=msg.choice, metamagic=msg.metamagic,
            retype=msg.retype,
        )  # fmt: skip

    async def _lapse_ready(self, obj: MapObject) -> None:
        """Start of the creature's turn: what it readied and didn't release is lost (a
        readied spell's concentration ends)."""
        order, entry = self._entry_of(obj)
        ready = (entry or {}).pop("ready", None) if entry else None
        if not ready:
            return
        await self._save_turns("turn.use", "", order)
        held = (obj.props.get("concentrating") or {}).get("name")
        if ready["kind"] == "spell" and held == ready["name"]:
            await self._end_concentration(obj, L("the readied spell is lost"))


def _countered(card: dict[str, Any]) -> bool:
    """Countered, the counterspell not undone since and not resisted (Legendary Resistance,
    unless that is undone)."""
    c = card.get("countered")
    undone = card.get("undone_seqs", [])
    if not c or c.get("seq") in undone:
        return False
    return not c.get("resisted") or c["resisted"] in undone
