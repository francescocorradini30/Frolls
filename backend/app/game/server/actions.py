"""GameServer handlers: combat actions (`combat.act`) and their chat cards.

One intent of a player = one `combat.act` = one resolution (rules5e/resolve.py) applied
through the usual helpers inside an action capture = one event = one card = one undo step.
"""

from __future__ import annotations

import dataclasses
import math
import re
from typing import Any

from sqlalchemy import select, update

from app import compendium
from app.db import session_scope
from app.dice import DiceError
from app.dice import roll as dice_roll
from app.game import chat, permissions
from app.game import protocol as p
from app.game.server.base import Connection, GameError, ServerBase
from app.game.server.capture import captured
from app.game.server.checks import group_result
from app.game.server.combat import SPELL_FIELDS
from app.i18n import Feet, L, damage_name, freeze, join, skill_name, status_name
from app.models import ChatMessage, Event, MapObject, Player
from app.rules5e import build as build5e
from app.rules5e import conditions as cond5e
from app.rules5e import damage as damage5e
from app.rules5e import effects as effects5e
from app.rules5e import geometry, resolve
from app.rules5e import inventory as inventory5e
from app.rules5e import modifiers as mods5e
from app.rules5e import rolls as rolls5e
from app.rules5e import sheet as sheet5e
from app.rules5e.data import ABILITY_NAMES
from app.rules5e.sheet import Area, Attack, Sheet, Spell

SIZE_ORDER = ["tiny", "small", "medium", "large", "huge", "gargantuan"]


def _roll(formula: str) -> dict[str, Any]:
    try:
        return chat.roll_to_dict(dice_roll(formula))
    except DiceError as e:
        raise GameError("invalid formula {formula}: {detail}", formula=formula, detail=e) from e


# A second action, bonus action or reaction in one turn: (refused, warning on the card).
_TWICE = {
    "action": ("{name} already used the action this turn", "action already used this turn"),
    "bonus_action": (
        "{name} already used the bonus action this turn",
        "bonus action already used this turn",
    ),
    "reaction": (
        "{name} already used the reaction this turn",
        "reaction already used this turn",
    ),
}


class ActionsMixin(ServerBase):
    # --- Snapshots -------------------------------------------------------------

    def _box(self, obj: MapObject) -> geometry.Box:
        return geometry.Box(obj.x, obj.y, obj.width, obj.height)

    def _cell(self, obj: MapObject) -> float:
        page = self.pages.get(obj.page_id)
        return float(page.grid_size if page else 70)

    def _combatant(self, obj: MapObject) -> resolve.Combatant:
        return resolve.Combatant(
            obj.id,
            obj.props.get("name") or "Token",
            self._sheet_for_token(obj),
            self._modded(obj),
            frozenset(obj.props.get("statuses") or []),
            self._box(obj),
            self._is_hurt(obj),
        )

    def _is_hurt(self, obj: MapObject) -> bool:
        """Missing any of its hit points (Colossus Slayer)."""
        health = self._health(obj)[0]
        return 0 < health.max and health.current < health.max

    def disposition(self, obj: MapObject) -> str:
        """party / neutral / hostile: set on the token, else player tokens are the party."""
        set_ = obj.props.get("disposition")
        if set_ in ("party", "neutral", "hostile"):
            return set_
        return "party" if obj.props.get("controlled_by") or self._linked_pc(obj) else "hostile"

    def _active(self, obj: MapObject) -> bool:
        """Can threaten or flank: a token that can take actions and reactions."""
        return obj.kind == "token" and not self._cant(obj, "reactions")

    def _allies_and_threats(self, actor: MapObject) -> tuple[list[geometry.Box], bool]:
        """Boxes of the actor's allies on its page that can flank, and whether a hostile
        creature that can act is next to it."""
        mine = self.disposition(actor)
        cell = self._cell(actor)
        allies: list[geometry.Box] = []
        threatened = False
        for o in self.objects.values():
            if o.id == actor.id or o.page_id != actor.page_id or not self._active(o):
                continue
            if o.layer == "gm" and actor.layer != "gm":
                continue
            other = self.disposition(o)
            if other == mine:
                allies.append(self._box(o))
            elif (
                "neutral" not in (mine, other)
                and geometry.gap(self._box(o), self._box(actor), cell) == 0
            ):
                threatened = True
        return allies, threatened

    def _cover(self, actor: MapObject, target: MapObject, chosen: int) -> int:
        """The target's cover: what the attacker chose, or Half Cover from a creature in
        the way (option auto_cover), whichever is better."""
        if not self.option_or("auto_cover", True) or chosen >= 5:
            return chosen
        others = [
            self._box(o)
            for o in self.objects.values()
            if o.kind == "token"
            and o.id not in (actor.id, target.id)
            and o.page_id == target.page_id
            and (o.layer == "objects" or (o.layer == "gm" and actor.layer == "gm"))
            and "dead" not in (o.props.get("statuses") or [])
        ]
        auto = geometry.creature_cover(
            self._box(actor), self._box(target), others, self._cell(actor)
        )
        return max(chosen, auto)

    # --- combat.act ------------------------------------------------------------

    def _acting_token(self, player: Player, token_id: str) -> tuple[MapObject, Sheet]:
        actor = self._get_object(token_id)
        if actor.kind != "token" or not permissions.controls(player, actor):
            raise GameError("act with a token you control")
        sheet = self._sheet_for_token(actor)
        if sheet is None:
            raise GameError("this token has no 5e sheet: link it to a character")
        return actor, sheet

    def _targets(self, player: Player, msg: p.CombatAct) -> list[tuple[MapObject, int]]:
        out = []
        for t in msg.targets:
            obj = self.objects.get(t.id)
            if obj is None or obj.kind != "token" or not self._can_see(player, obj):
                raise GameError("target not found")
            out.append((obj, t.cover))
        return out

    @captured("combat.act", "attack", undoable=True)
    async def on_combat_act(self, conn: Connection, msg: p.CombatAct) -> None:
        player = conn.player
        assert player is not None
        actor, sheet = self._acting_token(player, msg.actor_id)
        if msg.hidden and not player.is_gm:
            raise GameError("only the GM can act in secret")
        if self.capture is not None:
            self.capture.dealer = actor.id
        held = self._cant(actor, "actions")
        if held and not player.is_gm:
            raise GameError(
                "{name} can't take actions: {condition}",
                name=actor.props.get("name") or "Token",
                condition=status_name(held) if held in cond5e.CONDITIONS else held,
            )
        if msg.readied:
            await self._act_readied(player, actor, sheet, msg)
        elif msg.action.kind == "standard" and msg.action.id == "ready":
            await self._act_ready(player, actor, sheet, msg)
        elif msg.action.kind == "attack":
            attack = next((a for a in sheet.attacks if a.id == msg.action.id), None)
            if attack is None:
                raise GameError("this attack is not on the sheet")
            if attack.kind == "save":
                await self._act_save_attack(player, actor, sheet, attack, msg)
            elif attack.kind == "spell":
                await self._act_attack_spell(player, actor, sheet, attack, msg)
            elif attack.kind == "other":
                await self._act_other(player, actor, sheet, attack, msg)
            else:
                if msg.reaction:
                    # Escape the Horde sees it (a readied attack comes from `_act_readied`).
                    tags = [*attack.tags, "opportunity"]
                    attack = attack.model_copy(update={"tags": tags})
                await self._act_attack(player, actor, sheet, attack, msg)
        elif msg.action.kind == "standard":
            await self._act_standard(player, actor, sheet, msg)
        elif msg.action.kind == "multiattack":
            await self._act_multiattack(player, actor, sheet, msg)
        elif msg.action.kind == "spell":
            character = self._represented(actor)
            assert character is not None
            spell = next((x for x in sheet.spells if x.id == msg.action.id), None)
            if spell is None:
                raise GameError("this spell is not on the sheet")
            targets = [t for t, _ in self._targets(player, msg)]
            await self._cast(
                player,
                actor,
                character,
                sheet,
                spell,
                msg.action.slot,
                False,
                targets,
                msg,
                choice=msg.choice,
                metamagic=msg.metamagic,
                retype=msg.retype,
            )
        elif msg.action.kind in ("item", "feature"):
            await self._act_use(player, actor, sheet, msg)
        else:
            raise GameError("{kind} actions are not supported yet", kind=msg.action.kind)

    async def _act_use(
        self, player: Player, actor: MapObject, sheet: Sheet, msg: p.CombatAct
    ) -> None:
        """Use an inventory item (a potion) or a feature (Second Wind): spend the quantity,
        charge or resource, then heal, damage, force a save or add an effect; one card."""
        assert self.capture is not None
        character = self._represented(actor)
        if character is None:
            raise GameError("this token has no character sheet")
        data = _copy_sheet(character.sheet)
        name = actor.props.get("name") or character.name
        feature: sheet5e.Feature | None = None
        last: list[str] = []
        if msg.action.kind == "item":
            item = next((i for i in sheet.inventory if i.id == msg.action.id), None)
            if item is None or item.use is None:
                raise GameError("this item can't be used from here")
            use, title = item.use, item.name
            raw = next(i for i in data["inventory"] if i["id"] == item.id)
            if item.charges is not None:
                if raw["charges"]["used"] + use.amount > raw["charges"]["max"]:
                    raise GameError("{name} has no charges left", name=item.name)
                raw["charges"]["used"] += use.amount
                last = self._last_charge(data, raw)
            elif use.consume:
                raw["qty"] -= 1
                if raw["qty"] <= 0:
                    data["inventory"] = [i for i in data["inventory"] if i["id"] != item.id]
            cost = use.cost
            if item.ref.startswith("srd-2024_potion"):
                cost = self.option_or("potion_action", "bonus")
        else:
            feature = next((f for f in sheet.features if f.id == msg.action.id), None)
            if feature is None or feature.use is None:
                raise GameError("this feature can't be used from here")
            use, title, cost = feature.use, feature.name, feature.use.cost
            if use.unmoved and self._has_moved(actor):
                raise GameError("{name} only before moving this turn", name=feature.name)
            spend = use.amount
            if use.pool:
                # Lay on Hands: the points the player picked are the formula.
                if not msg.amount:
                    raise GameError("how many points of {name}?", name=feature.name)
                spend = msg.amount
                use = use.model_copy(update={"formula": str(spend)})
            if feature.resource_id and use.consume and use.kind != "convert":
                res = next((r for r in data["resources"] if r["id"] == feature.resource_id), None)
                if res is None or res["used"] + spend > res["max"]:
                    raise GameError("no uses of {name} left", name=feature.name)
                res["used"] += spend
            if use.limit:
                # Once per rest (Wild Resurgence's spell slot): its own resource too.
                res = next((r for r in data["resources"] if r.get("source") == use.limit), None)
                if res is None or res["used"] >= res["max"]:
                    raise GameError("{name} was already used; it comes back with a rest",
                                    name=feature.name)  # fmt: skip
                res["used"] += 1
            if use.once and feature.name in self._spent_once(actor):
                raise GameError("{name} only once per turn", name=feature.name)
            if use.once:
                self._mark_once(actor, [feature.name])
        if len(data["inventory"]) != len(sheet.inventory):
            data = _rebuilt(data)
        await self._set_sheet(character, data, f"{character.name} used {title}")
        sheet = Sheet.model_validate(character.sheet)
        self.capture.summary = f"{name} uses {title}"
        targets = [t for t, _ in self._targets(player, msg)]
        if use.target == "self" or not targets:
            targets = [actor]
        if use.on == "cast":
            raise GameError("{name} is picked when casting a spell", name=title)
        if use.on and not (use.on == "damaged" and msg.reaction):
            raise GameError("{name} is used from a combat card", name=title)
        # Turn Undead: only creatures of these types.
        excluded = [t for t in targets if not self._of_type(t, use.creature_types)]
        targets = [t for t in targets if t not in excluded]
        if use.kind == "spell":
            # Favored Enemy: the spell without a slot, with its own cost and card.
            spell = self._sheet_spell(sheet, use.spell)
            if spell is None:
                raise GameError("{name} needs its spell on the sheet", name=title)
            picked = [t for t, _ in self._targets(player, msg)]
            await self._cast(
                player,
                actor,
                character,
                sheet,
                spell,
                None,
                False,
                picked,
                msg,
                free=True,
                choice=msg.choice,
            )
            return
        await self._spend(actor, "reaction" if msg.reaction else cost, sheet)
        card = self._new_card(
            player, actor, "attack" if use.kind in ("attacks", "strike") else "use", title, [],
            msg.hidden,
        )  # fmt: skip
        if use.range_ft is not None:
            # Divine Spark: a creature within 30 feet; farther ones are the GM's call.
            for t in targets:
                gap = geometry.distance_ft(self._box(t), self._box(actor), self._cell(actor))
                if t is not actor and gap > use.range_ft:
                    card.setdefault("warnings", []).append(L(
                        "{name} is out of range ({distance}, range {range})",
                        name=t.props.get("name") or L("the target"), distance=Feet(gap),
                        range=Feet(use.range_ft),
                    ))  # fmt: skip
        inline: list[dict[str, Any]] = []
        for t in excluded:
            card["rows"].append(_simple_row(self, t, "affected", effect=L("not affected")))
        if use.kind == "recover":
            card["rows"].append(await self._recover(actor, character, use, sheet))
        if use.kind == "shape":
            card["rows"].append(await self._shape(actor, character, use, msg.choice, title))
        if use.kind == "unshape":
            card["rows"].append(await self._unshape(actor, title))
        if use.kind == "convert" and feature is not None:
            done = await self._convert(actor, character, use, feature, msg.amount)
            card["rows"].append(_simple_row(self, actor, "affected", effect=done["effect"]))
        if use.kind in ("attacks", "strike"):
            # strike (Retaliation): one melee attack, the first of the sheet.
            attack = next(
                (a for a in sheet.attacks
                 if (a.kind == "attack" and a.melee if use.kind == "strike"
                     else use.with_tag in a.tags)),
                None,
            )  # fmt: skip
            if attack is None:
                raise GameError("{name} needs an attack it can make", name=title)
            if use.adds_tag:
                attack = attack.model_copy(update={"tags": [*attack.tags, use.adds_tag]})
            count = max(1, min(10, int(sheet5e.use_formula(use.formula, sheet, use.vars) or 1)))
            picked = self._targets(player, msg)
            plan = [
                (attack, *(picked[i % len(picked)] if picked else (None, 0))) for i in range(count)
            ]
            self.capture.fold = []
            rows, reasons, warnings = await self._resolve_attacks(
                actor, sheet, plan, msg.mode, inline
            )
            for row in rows:
                row["attack"] = attack.name
            card["rows"] += rows
            card["reasons"], card["warnings"] = reasons, warnings
            card["notes"] = self.capture.fold
            self.capture.fold = None
        elif use.kind == "standard":
            for what in use.actions:
                if what == "dash":
                    self._bump_entry(actor, "dash")
                else:
                    await self._add_effect(
                        effects5e.from_preset(what, actor.id, False, None), [actor], actor
                    )
                card["rows"].append(_simple_row(self, actor, "affected", effect=STANDARD[what]))
        elif use.kind == "cure":
            for t in targets:
                card["rows"].append(await self._cure(t, use.types, title))
        if use.kind == "grant":
            self._grant(actor, use.grants)
            card["rows"].append(
                _simple_row(self, actor, "affected", effect=L("one more action this turn"))
                if use.grants.get("action") == 1
                else _simple_row(self, actor, "affected", effect=title)
            )
        formula = sheet5e.use_formula(use.formula, sheet, use.vars)
        levels = self._levels(sheet)
        if use.kind in ("heal", "temp") and formula:
            kind = "temp" if use.kind == "temp" else "healing"
            mods = effects5e.sourced(self._modded(actor, sheet))
            maxed = mods5e.heal_max(mods, mods5e.Roll("heal")) if kind == "healing" else None
            if maxed:
                formula = rolls5e.maximize(formula)
                card["notes"] = [
                    *card.get("notes", []),
                    L("{source}: the dice give their maximum", source=maxed),
                ]
            shares: dict[str, int] = {}
            if use.split:
                # Preserve Life: one total shared among the targets.
                result = _roll(formula)
                inline.append(result)
                shares = self._share_healing(targets, max(0, int(result["total"])), use.up_to_half)
            for t in targets:
                if use.split:
                    amount = shares.get(t.id, 0)
                else:
                    result = _roll(formula)
                    inline.append(result)
                    amount = max(0, int(result["total"]))
                health, defenses = self._health(t)
                out = damage5e.apply(health, kind, amount, None, defenses)
                await self._write_health(t, out, f'{title} on "{t.props.get("name")}"')
                row = {
                    "token_id": t.id,
                    "name": t.props.get("name") or "Token",
                    "monster": self._is_monster(t),
                    "outcome": "healed",
                    "healed": amount,
                    "heal_kind": kind,
                    "notes": out.notes,
                }
                self._row_health(t, row)
                card["rows"].append(row)
        elif use.kind in ("save", "damage") and use.save:
            dc = _use_dc(use, sheet)
            save = {
                "ability": use.save,
                "dc": dc,
                "half": use.half_on_save,
                "effects": self._made(use.effects, "targets", actor, False, dc, levels, msg.choice),
                "source_id": actor.id,
                "name": title,
            }
            parts = [(formula, use.damage_type)] if formula else []
            await self._save_rows(card, inline, save, parts, targets)
        elif use.kind == "damage" and formula:
            result = _roll(formula)
            inline.append(result)
            total = max(0, int(result["total"]))
            for t in targets:
                row = {
                    "token_id": t.id,
                    "name": t.props.get("name") or "Token",
                    "monster": self._is_monster(t),
                    "outcome": "hit",
                    "damage": [
                        {"roll": len(inline) - 1, "formula": formula, "type": use.damage_type,
                         "total": total}
                    ],
                }  # fmt: skip
                await self._hurt(t, row, [(total, use.damage_type)], False, False)
                card["rows"].append(row)
        if not (use.kind in ("save", "damage") and use.save):
            made = self._made(use.effects, "targets", actor, False, use.dc, levels, msg.choice)
            await self._give_effects(card, made, targets, actor)
        made = self._made(use.effects, "self", actor, False, use.dc, levels, msg.choice)
        await self._give_effects(card, made, [actor], actor)
        for text, kind in ((use.also_heal, "healing"), (use.also_temp, "temp")):
            also = sheet5e.use_formula(text, sheet, use.vars)
            if not also:
                continue
            result = _roll(also)
            inline.append(result)
            amount = max(0, int(result["total"]))
            card["rows"].append(await self._heal_row(actor, amount, title, kind))
        if cost == "bonus":
            card["notes"] = [*card.get("notes", []), L("with the bonus action")]
        if last:
            card["warnings"] = [*card.get("warnings", []), *last]
        await self._post_card(player, name, card, inline, msg.hidden)

    async def _act_attack(
        self, player: Player, actor: MapObject, sheet: Sheet, attack: Attack, msg: p.CombatAct
    ) -> None:
        assert self.capture is not None
        name = actor.props.get("name") or "Token"
        self.capture.summary = f"{name}: {attack.name}"
        inline: list[dict[str, Any]] = []
        self.capture.fold = []
        warnings = self._use_limited(actor, sheet, attack)
        plan = [(attack, t, c) for t, c in self._targets(player, msg)] or [(attack, None, 0)]
        rows, reasons, more = await self._resolve_attacks(actor, sheet, plan, msg.mode, inline)
        await self._spend(actor, "reaction" if msg.reaction else attack.cost, sheet, attack)
        card = self._new_card(player, actor, "attack", attack.name, rows, msg.hidden)
        card["reasons"], card["warnings"] = reasons, warnings + more
        card["notes"] = self.capture.fold
        self.capture.fold = None
        _attack_text(card, sheet, attack)
        await self._post_card(player, name, card, inline, msg.hidden)

    async def _act_attack_spell(
        self, player: Player, actor: MapObject, sheet: Sheet, attack: Attack, msg: p.CombatAct
    ) -> None:
        """A creature's action that casts a spell (a dragon's Frightful Presence: Fear):
        no slot, the action's DC and to-hit if it has them, else the creature's
        spellcasting; it costs what the action costs."""
        character = self._represented(actor)
        entry = build5e.spell_entry(attack.spell) if attack.spell else None
        if character is None or entry is None or "spell" not in entry:
            raise GameError("{name}: the spell is not in the compendium", name=attack.name)
        spell = Spell.model_validate({**entry["spell"], "id": attack.id, "ref": attack.spell})
        own = attack.ability if attack.ability not in ("spell", "none") else "cha"
        casting = sheet.spellcasting.model_copy(
            update={
                "ability": sheet.spellcasting.ability or own,
                "dc": attack.dc or sheet.spellcasting.dc,
                "attack": attack.to_hit if attack.to_hit is not None else sheet.spellcasting.attack,
            }
        )
        warnings = self._use_limited(actor, sheet, attack)
        cost = "reaction" if msg.reaction else attack.cost
        await self._cast(
            player, actor, character, sheet.model_copy(update={"spellcasting": casting}), spell,
            attack.spell_level, False, [t for t, _ in self._targets(player, msg)], msg,
            free=True, choice=msg.choice, spend_as=cost, warnings=warnings, title=attack.name,
        )  # fmt: skip

    async def _act_other(
        self, player: Player, actor: MapObject, sheet: Sheet, attack: Attack, msg: p.CombatAct
    ) -> None:
        """An action the automation can't resolve (Deathly Teleport): its cost is spent and
        the card shows its text, for the GM to resolve (move the token, apply the damage)."""
        assert self.capture is not None
        name = actor.props.get("name") or "Token"
        self.capture.summary = f"{name}: {attack.name}"
        warnings = self._use_limited(actor, sheet, attack)
        await self._spend(actor, "reaction" if msg.reaction else attack.cost, sheet)
        card = self._new_card(player, actor, "attack", attack.name, [], msg.hidden)
        card["warnings"] = warnings
        if attack.notes:
            card["text"] = attack.notes
        await self._post_card(player, name, card, [], msg.hidden)

    async def _act_multiattack(
        self, player: Player, actor: MapObject, sheet: Sheet, msg: p.CombatAct
    ) -> None:
        """Every attack of the Multiattack: all on one target, or spread in turn over the
        picked targets. One card, one undo."""
        assert self.capture is not None
        if not sheet.multiattack:
            raise GameError("this creature has no Multiattack")
        name = actor.props.get("name") or "Token"
        self.capture.summary = f"{name}: Multiattack"
        by_id = {a.id: a for a in sheet.attacks}
        attacks = [
            by_id[step.attack_id]
            for step in sheet.multiattack
            if step.attack_id in by_id
            for _ in range(step.count)
        ]
        targets = self._targets(player, msg) or [(None, 0)]
        plan = [(a, *targets[i % len(targets)]) for i, a in enumerate(attacks)]
        inline: list[dict[str, Any]] = []
        self.capture.fold = []
        warnings: list[str] = []
        for a in {a.id: a for a in attacks}.values():
            warnings += self._use_limited(actor, sheet, a)
        rows, reasons, more = await self._resolve_attacks(actor, sheet, plan, msg.mode, inline)
        for row, (a, _, _) in zip(rows, plan, strict=True):
            row["attack"] = a.name
        await self._spend(actor, "reaction" if msg.reaction else "action", sheet)
        card = self._new_card(player, actor, "attack", L("Multiattack"), rows, msg.hidden)
        card["reasons"], card["warnings"] = reasons, warnings + more
        card["notes"] = self.capture.fold
        self.capture.fold = None
        if sheet.multiattack_note:
            card["text"] = sheet.multiattack_note
        await self._post_card(player, name, card, inline, msg.hidden)

    async def _resolve_attacks(
        self,
        actor: MapObject,
        sheet: Sheet,
        plan: list[tuple[Attack, MapObject | None, int]],
        mode: str,
        inline: list[dict[str, Any]],
    ) -> tuple[list[dict[str, Any]], list[str], list[str]]:
        """Attack rolls of (attack, target, cover) in order, applied: (rows, reasons, warnings)."""
        if self._strict("reach_limit"):
            for attack, target, _ in plan:
                far = target and resolve.out_of_reach(
                    self._combatant(actor), attack, self._combatant(target), self._cell(actor)
                )
                if far:
                    raise GameError("{attack}: {why}", attack=attack.name, why=far)
        allies, threatened = self._allies_and_threats(actor)

        def roll(formula: str) -> dict[str, Any]:
            result = _roll(formula)
            inline.append(result)
            return result

        rows: list[dict[str, Any]] = []
        reasons: list[str] = []
        warnings: list[str] = []
        spent = set(self._spent_once(actor))
        if plan:
            self._mark_did(actor, "attack")
        await self._spend_ammo(actor, [a for a, _, _ in plan])
        for attack, target, cover in plan:
            if target is None:
                # No target: the roll and the damage, to apply by hand.
                rows.append(self._untargeted_row(sheet, attack, roll))
                continue
            ctx = resolve.Context(
                roll,
                self._cell(actor),
                mode,  # type: ignore[arg-type]
                self._cover(actor, target, cover),
                self.option_or("crit_rule", "double"),
                self.option_or("flanking", "off"),
                allies,
                threatened,
                frozenset(spent),
            )
            target = self.objects[target.id]
            result = resolve.attack(self._combatant(actor), attack, self._combatant(target), ctx)
            await self._use_up(actor, target, result.tags)
            broken = await self._break_effects(actor, "attack")
            reasons += [r for r in result.reasons if r not in reasons]
            warnings += [w for w in result.warnings if w not in warnings]
            if result.once:
                spent |= set(result.once)
                self._mark_once(actor, result.once)
            row = self._attack_row(target, result, inline)
            row["tags"] = result.tags
            # For the features used on the row (Topple's DC, Cleave's weapon).
            row["attack_id"], row["ability"] = attack.id, attack.ability
            before = self._before(target)
            if result.damage and result.outcome != "rolled":
                await self._hurt(
                    target, row, [(d.total, d.type) for d in result.damage], False, result.critical
                )
            if result.hit and attack.effects:
                await self._attack_effects(actor, sheet, attack, self.objects[target.id], row)
            if result.hit:
                await self._thorns(actor, self.objects[target.id], result.tags, row)
            if result.hit:
                options = self._hit_options(actor, self.objects[target.id], row)
                if options:
                    row["options"] = [*options, *row.get("options", [])]
                    # The hit can be dealt again from here (halved, or with a smite).
                    row["before"] = before
            elif result.outcome == "miss":
                options = self._miss_options(actor, row)
                if options:
                    row["options"] = options
                # What a hit would have dealt, for a miss turned into a hit (an option, the GM).
                row["on_hit"] = [list(x) for x in result.hit_parts]
                if result.hit_once:
                    row["on_hit_once"] = result.hit_once
            if result.outcome in ("miss", "critical miss"):
                again = self._follow_ups(actor, self.objects[target.id], row, missed=True)
                if again:
                    row["options"] = [*row.get("options", []), *again]
            if result.hit or result.outcome in ("miss", "critical miss"):
                await self._auto_uses(
                    actor, self.objects[target.id], row,
                    result.hit_parts or [("", attack.damage_type)],
                )  # fmt: skip
            _note_ended(row, broken)
            rows.append(row)
        return rows, reasons, warnings

    def _before(self, target: MapObject) -> dict[str, Any]:
        """How a target is before damage, for a card row that may still change it (a failed
        save turned around, a hit halved)."""
        health, _ = self._health(target)
        return {
            "hp": [health.current, health.max, health.temp],
            "saves": [health.successes, health.failures],
            "statuses": list(target.props.get("statuses") or []),
            "effects": [e["id"] for e in target.props.get("effects") or []],
        }

    def _has_uses(self, sheet: Sheet, feature: sheet5e.Feature) -> bool:
        need = feature.use.amount if feature.use else 1
        if feature.source == "item":
            # An item's use (Ring of Evasion): its charges, or always without any.
            item = next((i for i in sheet.inventory if i.id == feature.resource_id), None)
            return item is not None and (
                item.charges is None or item.charges.max - item.charges.used >= need
            )
        res = next((x for x in sheet.resources if x.id == feature.resource_id), None)
        return res is None or res.max - res.used >= need

    def _free_casts(self, sheet: Sheet, spell: Spell) -> list[sheet5e.Feature]:
        """Features with a use left that cast this spell without a slot (Magic Initiate:
        Shield): offered next to the slots where the spell is a reaction."""
        return [
            f
            for f in sheet.features
            if f.use is not None
            and f.use.kind == "spell"
            and not f.use.on
            and f.use.spell in (spell.id, spell.ref)
            and self._has_uses(sheet, f)
        ]

    def _spell_reactions(
        self, obj: MapObject, sheet: Sheet, spell: Spell, on: str, **more: Any
    ) -> list[dict[str, Any]]:
        """The options that cast a spell as a reaction: with the slots left, and once for
        each feature that casts it free."""
        base = {"by": obj.id, "cost": "reaction", "on": on, **more}
        slots = self._spell_slots(obj, sheet, spell)
        out = [{"id": spell.id, "name": spell.name, **base, "slots": slots}] if slots else []
        return out + [
            {"id": f.id, "name": f.name, **base} for f in self._free_casts(sheet, spell)
        ]

    def _reaction_spell(
        self, sheet: Sheet, option_id: str
    ) -> tuple[Spell | None, sheet5e.Feature | None]:
        """The spell an option of `_spell_reactions` casts, and the feature that pays for it
        (None: a slot)."""
        feature = next((f for f in sheet.features if f.id == option_id), None)
        if feature is not None:
            use = feature.use
            free = use is not None and use.kind == "spell"
            return (self._sheet_spell(sheet, use.spell) if free else None), feature
        return next((s for s in sheet.spells if s.id == option_id), None), None

    def _reaction_used(self, obj: MapObject) -> bool:
        return self._turn_used(obj, "reaction")

    def _can_react(self, obj: MapObject) -> bool:
        """Alive, able to take reactions and with its reaction this round still free."""
        return (
            "dead" not in (obj.props.get("statuses") or [])
            and not self._cant(obj, "reactions")
            and not self._reaction_used(obj)
        )

    def _damaged_options(self, dealer: MapObject, target: MapObject) -> list[dict[str, Any]]:
        """Reactions of a creature that a creature within range just damaged: its spells
        (Hellish Rebuke, with the slots left) and features with `on` "damaged", used at the
        creature that dealt the damage."""
        sheet = self._sheet_for_token(target)
        if sheet is None or dealer.id == target.id or dealer.page_id != target.page_id:
            return []
        if not self._can_react(target) or self._health(target)[0].current <= 0:
            return []
        gap = geometry.distance_ft(self._box(target), self._box(dealer), self._cell(target))
        out: list[dict[str, Any]] = []
        for f in sheet.features:
            u = f.use
            if u is None or u.on != "damaged" or not self._has_uses(sheet, f):
                continue
            if u.range_ft is not None and gap > u.range_ft:
                continue
            out.append(
                {"id": f.id, "name": f.name, "by": target.id, "cost": u.cost, "on": "damaged",
                 "at": dealer.id}
            )  # fmt: skip
        if self._cant(target, "cast"):
            return out
        for sp in sheet.spells:
            if sp.on != "damaged" or not sp.prepared:
                continue
            if sp.range_ft is not None and gap > sp.range_ft:
                continue
            out += self._spell_reactions(target, sheet, sp, "damaged", at=dealer.id)
        return out

    def _turn_used(self, obj: MapObject, key: str) -> bool:
        """Whether its reaction or bonus action ("bonus_action") is used, during combat."""
        assert self.game is not None
        if self.game.settings.get("round", 0) < 1:
            return False
        entry = next((e for e in self.game.turn_order if e.get("object_id") == obj.id), None)
        return bool(entry and (entry.get("used") or {}).get(key))

    def _hit_options(
        self, actor: MapObject, target: MapObject, row: dict[str, Any]
    ) -> list[dict[str, Any]]:
        """Features that can be used on a hit: the target's reactions to being hit (Uncanny
        Dodge, Deflect Attacks, Parry, Shield) and the attacker's features on its hits
        (Stunning Strike)."""
        out = self._follow_ups(actor, target, row)
        if "dead" in (target.props.get("statuses") or []):
            return out
        types = {str(d.get("type") or "").lower() for d in row.get("damage") or []}
        roll = mods5e.Roll("attack", attack=frozenset(row.get("tags") or []))
        tsheet = self._sheet_for_token(target)
        # A critical hit from the dice hits whatever the AC: more AC (Shield, Parry) can't
        # stop it, the option says so.
        rolled_crit = row.get("outcome") == "critical hit" and not row.get("auto_crit")
        if tsheet is not None and target.id != actor.id and self._can_react(target):
            for f in tsheet.features:
                u = f.use
                if u is None or u.on != "hit_by" or u.auto or not self._has_uses(tsheet, f):
                    continue
                if u.types and not types & {t.lower() for t in u.types}:
                    continue
                if u.attack and not u.attack.matches(roll):
                    continue
                no_stop = rolled_crit and u.kind == "ac"
                out.append({"id": f.id, "name": f.name, "by": target.id, "cost": u.cost,
                            **({"no_stop": True} if no_stop else {})})  # fmt: skip
            # Spells cast when hit (Shield), with the slots left.
            for sp in tsheet.spells:
                if sp.on != "hit_by" or not sp.prepared or self._cant(target, "cast"):
                    continue
                more = {"no_stop": True} if rolled_crit else {}
                out += self._spell_reactions(target, tsheet, sp, "hit_by", **more)
        out += self._near_hit_options(actor, target)
        asheet = self._sheet_for_token(actor)
        if asheet is None:
            return out
        spent = self._spent_once(actor)
        bonus_used = self._turn_used(actor, "bonus_action")
        for f in asheet.features:
            u = f.use
            if u is None or u.on != "hit" or not self._has_uses(asheet, f):
                continue
            if (u.once and f.name in spent) or (u.attack and not u.attack.matches(roll)):
                continue
            if u.cost == "bonus" and bonus_used:
                continue
            if u.auto or not self._fits(target, u.max_size):
                continue
            if u.kind == "follow_up":
                continue
            option = {"id": f.id, "name": f.name, "by": actor.id, "cost": u.cost}
            if u.trade:
                # Cunning Strike: the hit dealt that damage, with dice enough.
                if self._dice_of(row, u.trade.source) < u.trade.dice:
                    continue
                option["trade"] = [u.trade.source, u.trade.dice]
            if u.group:
                option["group"] = u.group
            if u.kind == "spell":
                # Paladin's Smite: the spell without a slot, at its own level.
                sp = self._sheet_spell(asheet, u.spell)
                if sp is None or (sp.on_attack and not sp.on_attack.matches(roll)):
                    continue
                option["slots"] = [max(1, sp.level)]
            out.append(option)
        # Spells cast right after hitting (smites), with the slots left.
        for sp in asheet.spells:
            if sp.on != "hit" or not sp.prepared or bonus_used:
                continue
            if sp.on_attack and not sp.on_attack.matches(roll):
                continue
            slots = self._spell_slots(actor, asheet, sp)
            if slots:
                out.append(
                    {"id": sp.id, "name": sp.name, "by": actor.id, "cost": "bonus", "slots": slots}
                )
        return out

    @staticmethod
    def _dice_of(row: dict[str, Any], source: str) -> int:
        """Dice of a hit's extra damage from this feature (Sneak Attack), not counting those
        a critical hit adds."""
        part = next((d for d in row.get("damage") or [] if d.get("source") == source), None)
        found = re.match(r"(\d+)d\d+", str(part["formula"])) if part else None
        if not found:
            return 0
        doubled = row.get("outcome") == "critical hit" and "+" not in str(part["formula"])
        return int(found.group(1)) // (2 if doubled else 1)

    def _follow_ups(
        self, actor: MapObject, target: MapObject, row: dict[str, Any], missed: bool = False
    ) -> list[dict[str, Any]]:
        """The follow-up attacks the attacker's features offer after this attack (Cleave after
        a hit, Horde Breaker after a miss too), also when it dropped its target."""
        sheet = self._sheet_for_token(actor)
        if sheet is None:
            return []
        roll = mods5e.Roll("attack", attack=frozenset(row.get("tags") or []))
        spent = self._spent_once(actor)
        out: list[dict[str, Any]] = []
        for f in sheet.features:
            u = f.use
            if u is None or u.kind != "follow_up" or u.on != "hit":
                continue
            if (missed and not u.full_damage) or (u.once and f.name in spent):
                continue
            if (u.attack and not u.attack.matches(roll)) or not self._has_uses(sheet, f):
                continue
            out += self._follow_up_options(actor, target, row, f)
        return out

    def _follow_up_options(
        self, actor: MapObject, target: MapObject, row: dict[str, Any], feature: sheet5e.Feature
    ) -> list[dict[str, Any]]:
        """One option per creature a follow-up attack can reach (Cleave): not on the
        attacker's side, within `range_ft` of the creature hit and within the reach of the
        weapon that hit."""
        sheet = self._sheet_for_token(actor)
        u = feature.use
        attacks = sheet.attacks if sheet else []
        attack = next((a for a in attacks if a.id == row.get("attack_id")), None)
        if u is None or attack is None:
            return []
        cell = self._cell(actor)
        side = self.disposition(actor)
        out: list[dict[str, Any]] = []
        for o in self.objects.values():
            if o.kind != "token" or o.id in (actor.id, target.id) or o.page_id != actor.page_id:
                continue
            if "dead" in (o.props.get("statuses") or []) or o.props.get("card"):
                continue
            if self.disposition(o) == side or self._sheet_for_token(o) is None:
                continue
            if geometry.distance_ft(self._box(target), self._box(o), cell) > (u.range_ft or 5):
                continue
            reach = attack.reach or 5
            if u.full_damage:
                reach = max(attack.reach or 0, attack.range_normal or 0) or 5
            if geometry.distance_ft(self._box(actor), self._box(o), cell) > reach:
                continue
            n = len(out)
            out.append(
                {"id": f"{feature.id[:31]}~{n}", "feature": feature.id, "on": "follow_up",
                 "name": f"{feature.name} → {o.props.get('name') or 'Token'}"[:80],
                 "by": actor.id, "cost": u.cost, "at": o.id}
            )  # fmt: skip
        return out

    def _near_hit_options(self, actor: MapObject, target: MapObject) -> list[dict[str, Any]]:
        """Reactions of other creatures to an enemy's hit: within their range of the attacker
        (Cutting Words), near the creature hit (Protection), or within reach of the attacker
        (Sentinel: an opportunity attack at it)."""
        out: list[dict[str, Any]] = []
        side: str | None = None
        for o in self.objects.values():
            if o.kind != "token" or o.id in (actor.id, target.id) or o.page_id != actor.page_id:
                continue
            character = self.characters.get(o.props.get("represents") or "")
            raw = (character.sheet or {}) if character else {}
            if not any(
                (f.get("use") or {}).get("on") in NEAR_HIT for f in raw.get("features") or []
            ):
                continue
            side = side or self.disposition(actor)
            if self.disposition(o) == side or "dead" in (o.props.get("statuses") or []):
                continue
            if self._cant(o, "reactions") or self._reaction_used(o):
                continue
            sheet = self._sheet_for_token(o)
            if sheet is None:
                continue
            cell = self._cell(actor)
            gap = geometry.distance_ft(self._box(o), self._box(actor), cell)
            near = geometry.distance_ft(self._box(o), self._box(target), cell)
            for f in sheet.features:
                u = f.use
                if u is None or u.on not in NEAR_HIT or not self._has_uses(sheet, f):
                    continue
                if u.on == "hit_near" and u.range_ft is not None and gap > u.range_ft:
                    continue
                if u.on == "attacked_near" and near > (u.range_ft or 5):
                    continue
                option = {"id": f.id, "name": f.name, "by": o.id, "cost": u.cost, "on": u.on}
                if u.on == "ally_hit":
                    melee = _melee(sheet)
                    reach = u.range_ft or max((a.reach or 5 for a in melee), default=0)
                    if not melee or gap > reach:
                        continue
                    option["at"] = actor.id
                out.append(option)
        return out

    # --- Standard actions ------------------------------------------------------------

    async def _act_standard(
        self, player: Player, actor: MapObject, sheet: Sheet, msg: p.CombatAct
    ) -> None:
        """Dash, Disengage, Dodge, Help, Stand up, Grapple, Shove, Other ("dash:bonus" =
        with the bonus action, for Cunning Action and the like)."""
        assert self.capture is not None and self.game is not None
        what, _, how = msg.action.id.partition(":")
        cost = "bonus" if how == "bonus" else "action"
        name = actor.props.get("name") or "Token"
        label = STANDARD.get(what)
        if label is None:
            raise GameError("unknown action")
        self.capture.summary = f"{name}: {label}"
        targets = [t for t, _ in self._targets(player, msg)]
        rows: list[dict[str, Any]] = []
        inline: list[dict[str, Any]] = []
        self.capture.fold = []
        if what == "dash":
            self._bump_entry(actor, "dash")
        elif what == "disengage":
            await self._add_effect(
                effects5e.from_preset("disengage", actor.id, False, None), [actor], actor
            )
        elif what == "dodge":
            await self._add_effect(
                effects5e.from_preset("dodge", actor.id, False, None), [actor], actor
            )
        elif what == "help":
            if not targets:
                raise GameError("pick the creature you help")
            await self._add_effect(
                effects5e.from_preset("help", actor.id, False, None), targets, actor
            )
            rows = [_simple_row(self, t, "affected", effect=L("Helped")) for t in targets]
        elif what == "stand_up":
            statuses = set(actor.props.get("statuses") or []) - {"prone"}
            await self._set_props({actor.id: {"statuses": sorted(statuses) or None}}, "stand", "")
            self._bump_entry(actor, "moved", sheet.speed // 2)
            cost = "none"
        elif what in ("grapple", "shove"):
            if len(targets) != 1:
                raise GameError("pick one creature")
            target = targets[0]
            dc = 8 + sheet5e.ability_mod(sheet, "str") + sheet5e.proficiency(sheet)
            tsheet = self._sheet_for_token(target)
            ability = "str"
            if tsheet and sheet5e.save_bonus(tsheet, "dex") > sheet5e.save_bonus(tsheet, "str"):
                ability = "dex"
            success, text, result = self._roll_save(target, ability, dc)
            row = _simple_row(self, target, "saved" if success else "failed")
            row.update(save=ability, dc=dc)
            if result is not None:
                inline.append(result)
                row["d20"], row["total"] = len(inline) - 1, int(result["total"])
            else:
                row["notes"] = [text]
            if not success:
                if what == "grapple":
                    effect = effects5e.from_preset("grappled", actor.id, False, None)
                    effect = effect.model_copy(update={"escape_dc": dc})
                    await self._add_effect(effect, [target], actor)
                    row["added"], row["effect"] = ["grappled"], L("Grappled")
                else:
                    statuses = sorted(set(target.props.get("statuses") or []) | {"prone"})
                    await self._set_props({target.id: {"statuses": statuses}}, "shove", "")
                    row["added"] = ["prone"]
            rows = [row]
            cost = "attack"
        elif what == "escape":
            rows = [await self._escape(actor, inline)]
        elif what == "hide":
            rows = [await self._hide(actor, inline)]
        elif what in CHECK_ACTIONS:
            # Search, Study, Influence: a check with the skill picked; the GM sets the DC.
            skills = CHECK_ACTIONS[what]
            skill = msg.choice if msg.choice in skills else skills[0]
            _, text, result = self._roll_test(actor, "skill", skill, None)
            row = _simple_row(self, actor, "rolled")
            row["notes"] = [L("{skill} check", skill=skill_name(skill))]
            if result is not None:
                inline.append(result)
                row["d20"], row["total"] = len(inline) - 1, int(result["total"])
            else:
                row["notes"].append(text)
            rows = [row]
        await self._spend(
            actor, "action" if cost == "attack" else cost, sheet
        ) if cost != "none" else None
        card = self._new_card(player, actor, "standard", label, rows, msg.hidden)
        card["notes"] = self.capture.fold
        self.capture.fold = None
        if what == "disengage" and not msg.hidden:
            # Sentinel: enemies within reach may still strike.
            options = self._disengage_options(actor)
            if options:
                card["options"] = options
        if cost == "bonus":
            card["notes"] = [*card["notes"], L("with the bonus action")]
        await self._post_card(player, name, card, inline, msg.hidden)

    def _holds(self, actor: MapObject) -> list[tuple[effects5e.Effect, int]]:
        """What grapples a creature, with the DC to escape it: the effect's own, or for a
        grapple without one, 8 + the grappler's Strength modifier and Proficiency Bonus."""
        out = []
        for e in self._effects(actor):
            dc = e.escape_dc
            if dc is None and "grappled" in effects5e.conditions([e]) and e.source:
                grappler = self.objects.get(e.source)
                sheet = self._sheet_for_token(grappler) if grappler else None
                if sheet is not None:
                    dc = 8 + sheet5e.ability_mod(sheet, "str") + sheet5e.proficiency(sheet)
            if dc is not None:
                out.append((e, dc))
        return out

    async def _hide(self, actor: MapObject, inline: list[dict[str, Any]]) -> dict[str, Any]:
        """Hide: a Dexterity (Stealth) check against DC 15; a success gives the Invisible
        condition until the creature is found, attacks or casts a spell (the "hidden"
        preset)."""
        success, text, result = self._roll_test(actor, "skill", "stealth", HIDE_DC)
        row = _simple_row(self, actor, "saved" if success else "failed")
        row["dc"] = HIDE_DC
        row["notes"] = [L("{skill} check", skill=skill_name("stealth"))]
        if result is not None:
            inline.append(result)
            row["d20"], row["total"] = len(inline) - 1, int(result["total"])
        else:
            row["notes"].append(text)
        if success:
            await self._add_effect(
                effects5e.from_preset("hidden", actor.id, False, None), [actor], actor
            )
            row["added"], row["effect"] = ["invisible"], L("Hidden")
        return row

    async def _escape(self, actor: MapObject, inline: list[dict[str, Any]]) -> dict[str, Any]:
        """Escape a grapple or a spell (Web): a Strength (Athletics) or Dexterity (Acrobatics)
        check, the better of the two unless the effect takes only one, against the escape DC;
        a success ends what holds the creature."""
        holds = self._holds(actor)
        if not holds:
            raise GameError("nothing holds this creature")
        dc = max(dc for _, dc in holds)
        sheet = self._sheet_for_token(actor)
        skill = "athletics"
        only = next((e.escape_with for e, _ in holds if e.escape_with), "")
        if only:
            skill = only
        elif sheet and sheet5e.skill_bonus(sheet, "acrobatics") > sheet5e.skill_bonus(
            sheet, "athletics"
        ):
            skill = "acrobatics"
        success, text, result = self._roll_test(actor, "skill", skill, dc)
        row = _simple_row(self, actor, "saved" if success else "failed")
        row["dc"] = dc
        row["notes"] = [
            L("Strength (Athletics) check")
            if skill == "athletics"
            else L("Dexterity (Acrobatics) check")
        ]
        if result is not None:
            inline.append(result)
            row["d20"], row["total"] = len(inline) - 1, int(result["total"])
        else:
            row["notes"].append(text)
        if success:
            await self._drop_effects({actor.id: [e.id for e, _ in holds]}, "escaped")
            row["removed"] = sorted({c for e, _ in holds for c in effects5e.gives(e)})
            row["notes"].append(L("escapes"))
        return row

    def _grant(self, actor: MapObject, grants: dict[str, int]) -> None:
        """More actions, bonus actions or reactions this turn (Action Surge)."""
        for what, n in grants.items():
            self._bump_entry(actor, f"granted_{what}", n)

    def _bump_entry(self, actor: MapObject, key: str, amount: int = 1) -> None:
        """Count something on the actor's tracker entry this turn (dashes, feet moved)."""
        assert self.game is not None
        if self.game.settings.get("round", 0) < 1:
            return
        order = [dict(e) for e in self.game.turn_order]
        entry = next((e for e in order if e.get("object_id") == actor.id), None)
        if entry is None:
            return
        if key == "moved":
            entry["moved"] = (entry.get("moved") or 0) + amount
        else:
            used = dict(entry.get("used") or {})
            used[key] = int(used.get(key) or 0) + amount
            entry["used"] = used
        self._touch_turns()
        self.game.turn_order = order

    def _has_moved(self, obj: MapObject) -> bool:
        """Whether it moved this turn, during combat."""
        assert self.game is not None
        if self.game.settings.get("round", 0) < 1:
            return False
        entry = next((e for e in self.game.turn_order if e.get("object_id") == obj.id), None)
        return bool(entry and float(entry.get("moved") or 0) > 0)

    # --- Opportunity attacks --------------------------------------------------------

    def _slips_away(self, mover: MapObject) -> bool:
        """It provokes no opportunity attacks (Disengage, Withdraw)."""
        # Effects saved before the modifier existed have only the name.
        effects = self._modded(mover)
        return any(
            e.name == "Disengage" or any(m.kind == "no_opportunity" for m in e.modifiers)
            for e in effects
        )

    def _opportunity_attacks(
        self, changes: list[dict[str, Any]], via: dict[str, list[float]] | None
    ) -> None:
        """A creature that moves out of a hostile creature's reach during combat: offer that
        creature's controller an opportunity attack (never blocks, nothing is stored)."""
        assert self.game is not None
        if self.game.settings.get("round", 0) < 1 or not self.option_or(
            "opportunity_prompts", True
        ):
            return
        entries = {e.get("object_id"): e for e in self.game.turn_order}
        for ch in changes:
            mover = self.objects.get(ch["id"])
            before, after = ch["before"] or {}, ch["after"] or {}
            if mover is None or mover.kind != "token" or not ({"x", "y"} & after.keys()):
                continue
            if "page_id" in after or self._slips_away(mover):
                continue
            stops = (via or {}).get(mover.id, [])
            points = [(before.get("x", mover.x), before.get("y", mover.y))]
            points += [(stops[i], stops[i + 1]) for i in range(0, len(stops) - 1, 2)]
            points.append((mover.x, mover.y))
            cell = self._cell(mover)
            side = self.disposition(mover)
            for threat in self.objects.values():
                if threat.id == mover.id or threat.page_id != mover.page_id:
                    continue
                if not self._active(threat) or "neutral" in (side, self.disposition(threat)):
                    continue
                if self._cant(threat, "opportunity"):
                    continue
                if self.disposition(threat) == side:
                    continue
                entry = entries.get(threat.id)
                if entry and (entry.get("used") or {}).get("reaction"):
                    continue
                sheet = self._sheet_for_token(threat)
                melee = (
                    [a for a in sheet.attacks if a.kind == "attack" and a.melee] if sheet else []
                )
                if not melee:
                    continue
                reach = max(a.reach or 5 for a in melee)
                tbox = self._box(threat)
                inside = [
                    geometry.distance_ft(geometry.Box(x, y, mover.width, mover.height), tbox, cell)
                    <= reach
                    for x, y in points
                ]
                left = any(a and not b for a, b in zip(inside, inside[1:], strict=False))
                if not left:
                    continue
                attack = max(melee, key=lambda a: a.reach or 5)
                prompt = {
                    "id": f"{threat.id}:{mover.id}:{self.seq}",
                    "kind": "oa",
                    "actor_id": threat.id,
                    "actor_name": threat.props.get("name") or "Token",
                    "target_id": mover.id,
                    "target_name": mover.props.get("name") or "Token",
                    "attack_id": attack.id,
                    "attack_name": attack.name,
                }
                controllers = set(threat.props.get("controlled_by") or [])
                for c in self.connections:
                    if c.player and (
                        c.player.id in controllers or (not controllers and c.player.is_gm)
                    ):
                        c.send({"type": "combat.prompt", "prompt": prompt})

    # --- Monster state: recharge, uses, legendary actions ---------------------------

    @staticmethod
    def _npc(obj: MapObject) -> dict[str, Any]:
        """Per-token state of a creature's limited abilities (each goblin has its own)."""
        state = obj.props.get("npc") or {}
        return {
            "charged": dict(state.get("charged") or {}),
            "uses": dict(state.get("uses") or {}),
            "legendary_used": int(state.get("legendary_used") or 0),
            "lr_used": int(state.get("lr_used") or 0),
            "lair": bool(state.get("lair")),
            # Actions taken that can't be taken again until the start of its next turn.
            "once": list(state.get("once") or []),
            # Damage types taken since the start of its last turn (Regeneration).
            "took": list(state.get("took") or []),
            # Its auras: effect id -> token id -> the turn it last affected it in.
            "zones": dict(state.get("zones") or {}),
            # It didn't regenerate at 0 hit points: dead for good.
            "no_revive": bool(state.get("no_revive")),
        }

    def _use_limited(self, actor: MapObject, sheet: Sheet, attack: Attack) -> list[str]:
        """Spend a recharge, an X/Day use or legendary actions; warn, never refuse."""
        if not (attack.recharge or attack.uses or attack.cost == "legendary" or attack.once):
            return []
        state = self._npc(actor)
        warnings: list[str] = []
        if attack.once:
            if attack.id in state["once"]:
                warnings.append(
                    L("{name} can't be taken again until the start of its turn", name=attack.name)
                )
            else:
                state["once"].append(attack.id)
        if attack.recharge:
            if state["charged"].get(attack.id) is False:
                warnings.append(L("{name} has not recharged", name=attack.name))
            state["charged"][attack.id] = False
        if attack.uses:
            used = state["uses"].get(attack.id, 0) + 1
            if used > attack.uses.max:
                warnings.append(
                    L(
                        "{name}: no uses left ({max}/{reset})",
                        name=attack.name,
                        max=attack.uses.max,
                        reset=L(attack.uses.reset),
                    )
                )
            state["uses"][attack.id] = used
        if attack.cost == "legendary":
            top = sheet.legendary_uses + (1 if state["lair"] else 0)
            state["legendary_used"] += attack.legendary_cost
            if state["legendary_used"] > top:
                warnings.append(L("no legendary actions left ({n} per round)", n=top))
        self._touch_object(actor, "props")
        actor.props = {**actor.props, "npc": state}
        return warnings

    async def _npc_turn_start(self, obj: MapObject) -> None:
        """Start of a creature's turn: legendary actions come back, recharge rolls (d6)."""
        sheet = self._sheet_for_token(obj)
        if sheet is None:
            return
        state = self._npc(obj)
        rolls: list[list[str]] = []
        for attack in sheet.attacks:
            if attack.recharge and state["charged"].get(attack.id) is False:
                result = _roll("1d6")
                face = int(result["total"])
                if face >= attack.recharge:
                    state["charged"][attack.id] = True
                rolls.append(
                    [
                        attack.name,
                        L("{face}: recharged", face=face)
                        if face >= attack.recharge
                        else L("{face}: not yet", face=face),
                    ]
                )
        if not rolls and not state["legendary_used"] and not state["once"] and not state["took"]:
            return
        state["legendary_used"], state["once"], state["took"] = 0, [], []
        await self._set_props({obj.id: {"npc": state}}, "npc.turn", "recharge")
        if rolls:
            name = obj.props.get("name") or "Token"
            await self._card(obj, L("{name}: recharge", name=name), rolls, True)

    # --- Saving throws ---------------------------------------------------------------

    def _rolls_own_save(self, target: MapObject) -> bool:
        """A player character whose player is online rolls their own save (option)."""
        if not self.option_or("players_roll", True) or self._is_monster(target):
            return False
        online = self._online_ids()
        return any(pid in online for pid in target.props.get("controlled_by") or [])

    async def _act_save_attack(
        self, player: Player, actor: MapObject, sheet: Sheet, attack: Attack, msg: p.CombatAct
    ) -> None:
        """A monster's breath, a poison spray: every target makes a saving throw."""
        assert self.capture is not None
        name = actor.props.get("name") or "Token"
        self.capture.summary = f"{name}: {attack.name}"
        targets = [t for t, _ in self._targets(player, msg)]
        inline: list[dict[str, Any]] = []
        dc = sheet5e.save_dc(sheet, attack)
        riders = [a for a in attack.effects if a.to == "targets"]
        save = {
            "ability": attack.save or "dex",
            "dc": dc,
            "half": attack.half_on_save,
            "effect": None,
            "source_id": actor.id,
            "concentrate": False,
            "name": attack.name,
            "effects": self._made(riders, "targets", actor, False, dc, self._levels(sheet)),
            "max_sizes": [a.max_size for a in riders],
        }
        warnings = self._use_limited(actor, sheet, attack)
        await self._spend(actor, "reaction" if msg.reaction else attack.cost, sheet)
        card = self._new_card(player, actor, "save", attack.name, [], msg.hidden)
        card["warnings"] = warnings
        await self._save_rows(card, inline, save, sheet5e.damage_parts(sheet, attack), targets)
        self._flash(actor, msg, attack.area)
        _attack_text(card, sheet, attack)
        await self._post_card(player, name, card, inline, msg.hidden)

    async def _save_rows(
        self,
        card: dict[str, Any],
        inline: list[dict[str, Any]],
        save: dict[str, Any],
        parts: list[tuple[str, str]],
        targets: list[MapObject],
        meta: Any = None,
    ) -> None:
        """Roll the damage once, then each target's save: monsters (and players who don't
        roll their own) at once, the others as pending rows the player resolves."""
        assert self.capture is not None
        damage = []
        for i, (formula, damage_type) in enumerate(parts):
            result = _roll(formula)
            if i == 0:
                result = self._empower(result, meta)
            inline.append(result)
            damage.append(
                {"roll": len(inline) - 1, "formula": formula, "type": damage_type,
                 "total": int(result["total"])}
            )  # fmt: skip
        save["damage"] = damage
        card["save"] = save
        if targets:
            self._mark_did(self.objects.get(save.get("source_id") or ""), "save")
        self.capture.fold = []
        for target in targets:
            row: dict[str, Any] = {
                "token_id": target.id,
                "name": target.props.get("name") or "Token",
                "monster": self._is_monster(target),
                "save": save["ability"],
                "dc": save["dc"],
            }
            if target.id in save.get("protected", []):
                row["outcome"] = "saved"
                row["notes"] = [
                    L("{source}: succeeds, no damage", source=save.get("protected_by") or "")
                ]
            elif self._rolls_own_save(target):
                row["outcome"] = "pending"
            else:
                await self._resolve_save_row(card, inline, row, target, "normal")
            card["rows"].append(row)
        card["notes"] = [*card.get("notes", []), *self.capture.fold]
        self.capture.fold = None
        if not targets and damage:
            card["rows"].append(
                {"token_id": None, "name": "", "monster": False, "outcome": "rolled",
                 "damage": damage}
            )  # fmt: skip

    async def _resolve_save_row(
        self,
        card: dict[str, Any],
        inline: list[dict[str, Any]],
        row: dict[str, Any],
        target: MapObject,
        mode: str,
    ) -> None:
        """Roll one target's save and apply the result: damage (half on a success, if the
        action says so) and the effect on a failure."""
        save = card["save"]
        if target.id in save.get("disadvantage", []):
            mode = "normal" if mode == "advantage" else "disadvantage"
            row["notes"] = [
                *row.get("notes", []),
                L("disadvantage: {source}", source=save.get("disadvantage_by") or ""),
            ]
        success, text, result = self._roll_save(
            target, save["ability"], save["dc"], mode, spell=card.get("spell")
        )
        resist = self._legendary_resistance_left(target)
        options = (
            self._save_options(target, save["ability"], card.get("spell")) if not success else []
        )
        if not success and (resist or options):
            # The failure may still turn into a success: remember how things were.
            health, _ = self._health(target)
            if resist:
                row["lr"] = resist
            if options:
                row["options"] = options
            row["before"] = {
                "hp": [health.current, health.max, health.temp],
                "saves": [health.successes, health.failures],
                "statuses": list(target.props.get("statuses") or []),
                "effects": [e["id"] for e in target.props.get("effects") or []],
            }
        if result is not None:
            inline.append(result)
            row["d20"] = len(inline) - 1
            row["total"] = int(result["total"])
        else:
            row["notes"] = [text]
        row["outcome"] = "saved" if success else "failed"
        parts = [
            (d["total"], d["type"]) for d in save.get("damage", []) if not success or save["half"]
        ]
        evasion = self._evasion(target, save) if parts else None
        if evasion:
            row["notes"] = [
                *row.get("notes", []),
                L("{source}: no damage on a success, half on a failure", source=evasion),
            ]
        if parts:
            row["damage"] = save["damage"]
            if not (evasion and success):
                await self._hurt(target, row, parts, success or bool(evasion), False)
        source = self.objects.get(save.get("source_id") or "")
        if success:
            # What a success gives (immunity to a Stench for 24 hours).
            for e in save.get("saved_effects") or []:
                effect = effects5e.Effect.model_validate(e)
                await self._add_effect(effect, [self.objects[target.id]], source)
                row["effect"] = effect.name
            return
        tier = self._tier_of(self.objects[target.id], save["tiers"]) if save.get("tiers") else None
        if tier is not None:
            # Divine Word: what its hit points call for, instead of the effects.
            await self._apply_tier(self.objects[target.id], tier, source, save["name"], row)
            return
        made = [effects5e.Effect.model_validate(e) for e in save.get("effects") or []]
        if effects5e.preset(save.get("effect") or "") is not None:
            # A card saved before effect definitions (2026-11-05): a preset key.
            made.append(
                effects5e.from_preset(
                    save["effect"], source.id if source else None, save["concentrate"], save["dc"]
                )
            )
        sizes = save.get("max_sizes") or []
        for i, effect in enumerate(made):
            if i < len(sizes) and not self._fits(target, sizes[i]):
                continue
            await self._add_effect(effect, [self.objects[target.id]], source)
            row["added"] = sorted(set(row.get("added", [])) | effects5e.gives(effect))
            row["effect"] = effect.name

    def _fits(self, target: MapObject, max_size: str | None) -> bool:
        """The target is of `max_size` or smaller (None: any size)."""
        if not max_size:
            return True
        sheet = self._sheet_for_token(target)
        size = sheet.size if sheet else "medium"
        return SIZE_ORDER.index(size) <= SIZE_ORDER.index(max_size)

    async def _attack_effects(
        self, actor: MapObject, sheet: Sheet, attack: Attack, target: MapObject, row: dict[str, Any]
    ) -> None:
        """What a hit also does to the target (a monster's grab, its venom), on the row."""
        applies = [
            a for a in attack.effects if a.to == "targets" and self._fits(target, a.max_size)
        ]
        dc = attack.dc or (sheet5e.save_dc(sheet, attack) if attack.save else None)
        for e in self._made(applies, "targets", actor, False, dc, self._levels(sheet)):
            effect = effects5e.Effect.model_validate(e)
            await self._add_effect(effect, [self.objects[target.id]], actor)
            row["added"] = sorted(set(row.get("added", [])) | effects5e.gives(effect))
            row["effect"] = effect.name

    async def _auto_uses(
        self,
        actor: MapObject,
        target: MapObject,
        row: dict[str, Any],
        parts: list[tuple[str, str]] | None = None,
    ) -> None:
        """The attacker's features done at once on its hit or miss, with nothing to click
        (`Use.auto`): effects (Sap, Vex, Slow) or damage (Graze: of the type of the
        attack's first damage part, `parts`), on the row."""
        sheet = self._sheet_for_token(actor)
        if sheet is None or "dead" in (target.props.get("statuses") or []):
            return
        on = "hit" if row.get("outcome") in ("hit", "critical hit") else "miss"
        roll = mods5e.Roll("attack", attack=frozenset(row.get("tags") or []))
        spent = self._spent_once(actor)
        for f in sheet.features:
            u = f.use
            if u is None or not u.auto or u.on != on or not self._has_uses(sheet, f):
                continue
            if (u.attack and not u.attack.matches(roll)) or (u.once and f.name in spent):
                continue
            if not self._fits(target, u.max_size):
                continue
            if u.kind == "effect":
                levels = self._levels(sheet)
                for to, obj in (("targets", target), ("self", actor)):
                    for e in self._made(u.effects, to, actor, False, None, levels):
                        effect = effects5e.Effect.model_validate(e)
                        await self._add_effect(effect, [self.objects[obj.id]], actor)
                        if to == "targets":
                            row["added"] = sorted(
                                set(row.get("added") or []) | effects5e.gives(effect)
                            )
                            row["effect"] = effect.name
            elif u.kind == "damage":
                formula = sheet5e.use_formula(u.formula, sheet, u.vars, str(row.get("ability")))
                total = max(0, int(_roll(formula)["total"])) if formula else 0
                if not total:
                    continue
                kind = u.damage_type or next((str(x[1]) for x in parts or []), "")
                await self._hurt(self.objects[target.id], row, [(total, kind)], False, False)
                row["notes"] = [
                    *row.get("notes", []),
                    L("{feature}: {n} {type} damage", feature=f.name, n=total,
                      type=damage_name(kind)),
                ]  # fmt: skip
            else:
                continue
            if u.once:
                self._mark_once(actor, [f.name])
                spent = frozenset({*spent, f.name})
        if on == "hit" and target.id != actor.id:
            await self._auto_when_hit(actor, self.objects[target.id], row, roll)

    async def _auto_when_hit(
        self, actor: MapObject, target: MapObject, row: dict[str, Any], roll: mods5e.Roll
    ) -> None:
        """Effects the creature hit gives at once to its attacker ("targets") or itself
        (Multiattack Defense)."""
        sheet = self._sheet_for_token(target)
        for f in sheet.features if sheet else []:
            u = f.use
            if u is None or not u.auto or u.on != "hit_by" or u.kind != "effect":
                continue
            if not self._has_uses(sheet, f) or (u.attack and not u.attack.matches(roll)):
                continue
            levels = self._levels(sheet)
            for to, obj in (("targets", actor), ("self", target)):
                for e in self._made(u.effects, to, target, False, None, levels):
                    effect = effects5e.Effect.model_validate(e)
                    await self._add_effect(effect, [self.objects[obj.id]], target)
            row["notes"] = [*row.get("notes", []), f.name]

    def _evasion(self, target: MapObject, save: dict[str, Any]) -> str | None:
        """Name of what gives the target Evasion against this save, if it halves damage."""
        if not save.get("half"):
            return None
        roll = mods5e.Roll("save", save.get("ability"))
        return mods5e.evasion(effects5e.sourced(self._modded(target)), roll)

    def _legendary_resistance_left(self, obj: MapObject) -> int:
        sheet = self._sheet_for_token(obj)
        if sheet is None or not sheet.legendary_resistance:
            return 0
        state = self._npc(obj)
        top = sheet.legendary_resistance
        if state["lair"] and sheet.legendary_resistance_lair:
            top = sheet.legendary_resistance_lair
        return max(0, top - state["lr_used"])

    async def _failed_save_row(
        self, card_id: int, target_id: str
    ) -> tuple[
        Any, dict[str, Any], dict[str, Any], list[dict[str, Any]], dict[str, Any], MapObject
    ]:
        """A card row of a failed saving throw that can still be turned around."""
        row = await self._load_card(card_id)
        roll = dict(row.roll or {})
        card = dict(roll["card"])
        self._check_live(card)
        rows = [dict(r) for r in card["rows"]]
        r = next((x for x in rows if x.get("token_id") == target_id), None)
        target = self.objects.get(target_id)
        if r is None or target is None or r.get("outcome") != "failed" or "before" not in r:
            raise GameError("no failed saving throw to turn around here")
        return row, roll, card, rows, r, target

    async def _turn_save(
        self, target: MapObject, card: dict[str, Any], r: dict[str, Any], summary: str
    ) -> damage5e.Outcome:
        """A failed save becomes a success: the effects it gave go, hit points and conditions
        are as before it, then the damage of a success (half, if the save halves it)."""
        save = card.get("save") or {}
        before = r["before"]
        added = [
            e["id"] for e in target.props.get("effects") or [] if e["id"] not in before["effects"]
        ]
        if added:
            await self._drop_effects({target.id: added}, summary)
        await self._set_props(
            {target.id: {"statuses": sorted(before["statuses"]) or None}}, "combat.save", summary
        )
        target = self.objects[target.id]
        now, defenses = self._health(target)
        current, maximum, temp = before["hp"]
        successes, failures = before.get("saves") or (now.successes, now.failures)
        health = damage5e.Health(
            current, maximum, temp, now.pc, successes, failures, frozenset(before["statuses"])
        )
        parts = (
            [(d["total"], d["type"]) for d in save.get("damage", [])] if save.get("half") else []
        )
        if self._evasion(target, save):
            parts = []
        out = damage5e.apply_parts(health, parts, defenses, True, False)
        await self._write_health(target, out, summary)
        r["outcome"] = "saved"
        r["taken"] = out.taken
        r["added"] = sorted(out.added)
        r.pop("effect", None)
        r.pop("before", None)
        r.pop("options", None)
        self._row_health(self.objects[target.id], r)
        return out

    async def _store_turned(
        self,
        row: Any,
        roll: dict[str, Any],
        card: dict[str, Any],
        rows: list[dict[str, Any]],
        seq: int,
    ) -> None:
        card["rows"] = rows
        if self.seq == seq:
            card["seqs"] = [*card.get("seqs", []), seq]
        roll["card"] = card
        await self._save_card(row, roll)

    async def on_combat_legendary_resistance(
        self, conn: Connection, msg: p.CombatLegendaryResistance
    ) -> None:
        """GM: a monster that failed its save uses Legendary Resistance and succeeds: the
        effect goes, damage becomes half (if the save halves it). Part of the card's undo."""
        self._require_gm(conn)
        if (await self._load_card(msg.card_id)).roll["card"].get("counters"):
            # Against Counterspell: the spell comes back.
            await self._resist_counter(msg.card_id, msg.target_id)
            return
        row, roll, card, rows, r, target = await self._failed_save_row(msg.card_id, msg.target_id)
        if not self._legendary_resistance_left(target):
            raise GameError("no Legendary Resistance left")
        name = target.props.get("name") or "Token"
        summary = f"{name} uses Legendary Resistance"
        async with self._action("combat.legendary", summary, True) as cap:
            cap.card_ids.append(row.id)
            state = self._npc(target)
            state["lr_used"] += 1
            await self._set_props({target.id: {"npc": state}}, "combat.legendary", summary)
            await self._turn_save(self.objects[target.id], card, r, summary)
            seq = self.seq + 1
        r["lr"] = self._legendary_resistance_left(self.objects[target.id])
        r["notes"] = [*r.get("notes", []), L("Legendary Resistance: succeeds instead")]
        await self._store_turned(row, roll, card, rows, seq)

    def _save_options(
        self, obj: MapObject, ability: str | None = None, spell: dict[str, Any] | None = None
    ) -> list[dict[str, Any]]:
        """Features the creature may use on a saving throw it failed (Indomitable, Ring of
        Evasion on a Dexterity save), with uses left, and its effects that add a die (Bardic
        Inspiration). `spell`: what the save is against (a Necromancy spell: Scarab)."""
        sheet = self._sheet_for_token(obj)
        if sheet is None:
            return []
        if not self._can_react(obj):
            sheet = sheet.model_copy(
                update={"features": [f for f in sheet.features
                                     if f.use is None or f.use.cost != "reaction"]}
            )  # fmt: skip
        roll = mods5e.Roll(
            "save", ability, **{k: v for k, v in (spell or {}).items() if k in SPELL_FIELDS}
        )
        return [
            {"id": f.id, "name": f.name}
            | ({"cost": "reaction"} if f.use.cost == "reaction" else {})
            for f in sheet.features
            if f.use is not None
            and f.use.on == "save_failed"
            and self._has_uses(sheet, f)
            and (f.use.attack is None or f.use.attack.matches(roll))
        ] + self._boost_effects(obj, mods5e.Roll("save", ability))

    async def _spend_feature(self, obj: MapObject, feature: sheet5e.Feature, summary: str) -> None:
        """Spend the resource uses of a feature used from a card."""
        use = feature.use
        character = self._represented(obj)
        if not feature.resource_id or use is None or not use.consume or character is None:
            return
        data = _copy_sheet(character.sheet)
        if feature.source == "item":
            item = next((i for i in data["inventory"] if i["id"] == feature.resource_id), None)
            if item is None:
                raise GameError("no uses of {name} left", name=feature.name)
            if item.get("charges"):
                if item["charges"]["used"] + use.amount > item["charges"]["max"]:
                    raise GameError("{name} has no charges left", name=feature.name)
                item["charges"]["used"] += use.amount
                await self._set_sheet(character, data, summary)
            return
        res = next((x for x in data["resources"] if x["id"] == feature.resource_id), None)
        if res is None or res["used"] + use.amount > res["max"]:
            raise GameError("no uses of {name} left", name=feature.name)
        res["used"] += use.amount
        await self._set_sheet(character, data, summary)

    async def on_combat_option(self, conn: Connection, msg: p.CombatOption) -> None:
        """A feature used on a card row: on a failed save (Indomitable: its resource is
        spent and the save rolled again with its bonus; a success turns the row around), or
        on a hit (Uncanny Dodge, Stunning Strike)."""
        player = conn.player
        assert player is not None
        whole = (await self._load_card(msg.card_id)).roll["card"]
        on_card = next((o for o in whole.get("options") or [] if o["id"] == msg.feature_id), None)
        if on_card is not None:
            # A reaction to the whole card: Counterspell, or an opportunity attack at a
            # creature that takes Disengage (Sentinel).
            if on_card.get("on") == "disengage":
                await self._reaction_attack(conn, msg)
            else:
                await self._counter_option(conn, msg)
            return
        self._check_live(whole)
        card_rows = whole["rows"]
        if msg.row is not None and msg.row < len(card_rows):
            first = card_rows[msg.row]
        else:
            first = next((x for x in card_rows if x.get("token_id") == msg.target_id), {})
        chosen = next((o for o in first.get("options") or [] if o["id"] == msg.feature_id), {})
        if chosen.get("on") == "damaged":
            await self._damaged_option(conn, msg)
            return
        if chosen.get("on") == "ally_hit":
            await self._reaction_attack(conn, msg)
            return
        if chosen.get("on") == "follow_up":
            await self._follow_up(conn, msg)
            return
        if chosen.get("ward"):
            await self._hit_option(player, msg)
            return
        if first.get("outcome") in ("hit", "critical hit"):
            await self._hit_option(player, msg)
            return
        if first.get("outcome") == "miss":
            await self._miss_option(player, msg)
            return
        row, roll, card, rows, r, target = await self._failed_save_row(msg.card_id, msg.target_id)
        if not permissions.controls(player, target):
            raise GameError("only who controls {name} can do that", name=r.get("name") or "")
        option = next((o for o in r.get("options") or [] if o["id"] == msg.feature_id), None)
        if option is None:
            raise GameError("this feature can't be used here")
        if option.get("effect"):
            await self._boost_save(row, roll, card, rows, r, target, option)
            return
        sheet = self._sheet_for_token(target)
        character = self._represented(target)
        feature = (
            next((f for f in sheet.features if f.id == msg.feature_id), None) if sheet else None
        )
        if feature is None or feature.use is None or character is None or sheet is None:
            raise GameError("this feature can't be used here")
        save = card.get("save") or {}
        name = target.props.get("name") or "Token"
        summary = f"{name} uses {feature.name}"
        async with self._action("combat.option", summary, True) as cap:
            cap.card_ids.append(row.id)
            await self._spend_feature(target, feature, summary)
            if feature.use.cost == "reaction":
                await self._spend(target, "reaction", sheet)
            formula = sheet5e.use_formula(feature.use.formula, sheet, feature.use.vars)
            if feature.use.kind == "succeed":
                # Ring of Evasion: the save succeeds, no roll.
                success, result = True, None
                text = L("succeeds instead")
            elif feature.use.kind == "boost":
                # Dark One's Own Luck: the die added to the roll already made.
                result = _roll(formula or "0")
                total = int(r.get("total") or 0) + int(result["total"])
                success = "total" in r and total >= int(save["dc"])
                text = L("{total} (+{die})", total=total, die=int(result["total"]))
                r["total"] = total
            else:
                bonus = int(formula or 0)
                success, text, result = self._roll_save(
                    target, save["ability"], save["dc"], "normal", bonus, spell=card.get("spell")
                )
            if result is not None:
                roll["inline"] = [*(roll.get("inline") or []), result]
            if feature.use.kind == "succeed":
                await self._turn_save(self.objects[target.id], card, r, summary)
                note = L("{feature}: succeeds instead", feature=feature.name)
            elif feature.use.kind == "boost" and success:
                await self._turn_save(self.objects[target.id], card, r, summary)
                note = L("{feature}: {result}: succeeds", feature=feature.name, result=text)
            elif feature.use.kind == "boost":
                r.pop("options", None)
                note = L("{feature}: {result}: still fails", feature=feature.name, result=text)
            elif success:
                await self._turn_save(self.objects[target.id], card, r, summary)
                note = L(
                    "{feature}: rolled again, {result}: succeeds", feature=feature.name, result=text
                )
            else:
                r.pop("options", None)
                note = L(
                    "{feature}: rolled again, {result}: still fails",
                    feature=feature.name,
                    result=text,
                )
            seq = self.seq + 1
        r["notes"] = [*r.get("notes", []), note]
        await self._store_turned(row, roll, card, rows, seq)

    async def _hit_option(self, player: Player, msg: p.CombatOption) -> None:
        """A feature used on a hit: the target halves or reduces the damage with its
        reaction (Uncanny Dodge, Deflect Attacks), or the attacker forces a save (Stunning
        Strike). One more step of the card."""
        row = await self._load_card(msg.card_id)
        roll = dict(row.roll or {})
        card = dict(roll["card"])
        rows = [dict(r) for r in card["rows"]]
        self._check_live(card)
        if msg.row is not None and msg.row < len(rows):
            r = rows[msg.row]
        else:
            r = next((x for x in rows if x.get("token_id") == msg.target_id), {})
        option = next((o for o in r.get("options") or [] if o["id"] == msg.feature_id), None)
        user = self.objects.get(option["by"]) if option else None
        target = self.objects.get(r.get("token_id") or "")
        sheet = self._sheet_for_token(user) if user else None
        feature = (
            next((f for f in sheet.features if f.id == msg.feature_id), None) if sheet else None
        )
        spell = next((s for s in sheet.spells if s.id == msg.feature_id), None) if sheet else None
        if option and user and target and sheet and option.get("on") == "hit_by":
            cast, paid = self._reaction_spell(sheet, msg.feature_id)
            if cast is None:
                raise GameError("this feature can't be used here")
            await self._ward_spell(
                player, msg, row, roll, card, rows, r, user, sheet, cast, option, paid
            )
            return
        if option and user and target and sheet and option.get("slots") and (spell or feature):
            await self._smite(player, msg, row, roll, card, rows, r, user, target, sheet, option)
            return
        if user is None or target is None or sheet is None or feature is None or not feature.use:
            raise GameError("this feature can't be used here")
        if not permissions.controls(player, user):
            raise GameError(
                "only who controls {name} can do that", name=user.props.get("name") or ""
            )
        use = feature.use
        name = user.props.get("name") or "Token"
        summary = f"{name} uses {feature.name}"
        async with self._action("combat.option", summary, True) as cap:
            cap.card_ids.append(row.id)
            cap.fold = []
            cap.dealer = user.id
            await self._spend_feature(user, feature, summary)
            sheet = self._sheet_for_token(user) or sheet
            if use.cost == "reaction":
                await self._spend(user, "reaction", sheet)
            if use.once:
                self._mark_once(user, [feature.name])
            if use.trade:
                await self._trade_dice(target, r, roll, use.trade, summary)
            if use.kind in ("halve", "reduce"):
                note = await self._lessen_hit(target, r, feature, sheet, roll, summary)
            elif use.kind == "ac":
                formula = sheet5e.use_formula(use.formula, sheet, use.vars) or "0"
                bonus = int(_roll(formula)["total"])
                note = await self._recheck_hit(target, r, bonus, feature.name, summary)
            elif use.kind == "disadvantage":
                note = await self._impose_disadvantage(target, r, roll, feature.name, summary)
            elif use.kind == "save" and use.save:
                note = await self._option_save(user, target, r, feature, sheet, roll)
            elif use.kind == "push":
                note = await self._push(user, target, feature, sheet)
            elif use.kind == "effect":
                # Addle, Withdraw: effects on the creature hit or on the attacker.
                levels = self._levels(sheet)
                for to, obj in (("targets", target), ("self", user)):
                    for e in self._made(use.effects, to, user, False, None, levels):
                        effect = effects5e.Effect.model_validate(e)
                        await self._add_effect(effect, [self.objects[obj.id]], user)
                        if to == "targets":
                            gives = effects5e.gives(effect)
                            r["added"] = sorted(set(r.get("added") or []) | gives)
                note = L("{name} uses {option}", name=name, option=feature.name)
            else:
                raise GameError("this feature can't be used here")
            notes, cap.fold = cap.fold, None
            seq = self.seq + 1
        if use.group and "options" in r:
            # One use of the group per hit, or as many as the feature allows.
            count = {**(r.get("groups") or {})}
            count[use.group] = int(count.get(use.group) or 0) + 1
            r["groups"] = count
            most = use.group_max.value(self._levels(sheet)) if use.group_max else 1
            if count[use.group] >= most:
                r["options"] = [
                    o for o in r["options"]
                    if o["id"] == feature.id or (o.get("group"), o["by"]) != (use.group, user.id)
                ]  # fmt: skip
        if use.trade:
            r["options"] = [
                o for o in r.get("options") or []
                if o["id"] == feature.id or not o.get("trade")
                or self._dice_of(r, o["trade"][0]) >= o["trade"][1]
            ]  # fmt: skip
        if "before" in r:
            # What this use gave stays if the damage is dealt again (a second option).
            given = set(r["before"]["statuses"])
            now = set(self.objects[target.id].props.get("statuses") or [])
            kept = given | (now & effects5e.conditions(self._effects(self.objects[target.id])))
            kept |= now & {
                s for a in use.effects if a.to == "targets" for s in a.effect.statuses
            }
            r["before"] = {**r["before"], "statuses": sorted(kept)}
        self._used_option(r, feature.id, user.id, use.cost)
        r["notes"] = [*r.get("notes", []), note]
        card["notes"] = [*card.get("notes", []), *notes]
        await self._store_turned(row, roll, card, rows, seq)

    @staticmethod
    def _used_option(r: dict[str, Any], option_id: str, by: str, cost: str) -> None:
        """Take an option off a card row once used, with the others of the same user that
        need the reaction or bonus action it just spent."""
        r["options"] = [
            o
            for o in r.get("options") or []
            if o["id"] != option_id
            and not (cost in ("reaction", "bonus") and o.get("by") == by and o.get("cost") == cost)
        ]
        if not r["options"]:
            r.pop("options")
            r.pop("before", None)

    async def _smite(
        self,
        player: Player,
        msg: p.CombatOption,
        row: ChatMessage,
        roll: dict[str, Any],
        card: dict[str, Any],
        rows: list[dict[str, Any]],
        r: dict[str, Any],
        user: MapObject,
        target: MapObject,
        sheet: Sheet,
        option: dict[str, Any],
    ) -> None:
        """A spell cast right after a hit (Divine Smite), with a slot or a feature's free
        use (Paladin's Smite): its damage joins the hit's (dice doubled on a critical hit),
        its effects go on the creature hit, after its saving throw if it has one."""
        if not permissions.controls(player, user):
            raise GameError(
                "only who controls {name} can do that", name=user.props.get("name") or ""
            )
        character = self._represented(user)
        feature = next((f for f in sheet.features if f.id == option["id"]), None)
        spell = (
            self._sheet_spell(sheet, feature.use.spell)
            if feature and feature.use
            else next((s for s in sheet.spells if s.id == option["id"]), None)
        )
        if spell is None or character is None:
            raise GameError("this feature can't be used here")
        slot = msg.slot or option["slots"][0]
        if slot not in option["slots"]:
            raise GameError("no level {slot} spell slots left", slot=slot)
        name = user.props.get("name") or "Token"
        summary = f"{name} casts {spell.name}"
        async with self._action("combat.option", summary, True) as cap:
            cap.card_ids.append(row.id)
            cap.fold = []
            cap.dealer = user.id
            held = self._cant(user, "cast")
            if held and not player.is_gm:
                raise GameError("{name} can't cast spells: {source}", name=name, source=held)
            if feature is not None:
                await self._spend_feature(user, feature, summary)
            elif spell.level > 0:
                await self._spend_slot(character, spell, slot, user)
            sheet = self._sheet_for_token(user) or sheet
            await self._spend(user, "bonus", sheet)
            if spell.concentration:
                await self._start_concentration(user, spell.name)
            crit = r.get("outcome") == "critical hit"
            tsheet = self._sheet_for_token(target)
            kind = (tsheet.creature_type if tsheet else "").lower()
            formulas = [(self._spell_damage(sheet, spell, slot), spell.damage_type)]
            formulas += [
                (x.formula_at(spell.level, slot), x.type)
                for x in spell.extra_damage
                if x.formula.strip() and (not x.vs or any(v.lower() in kind for v in x.vs))
            ]
            added = []
            for formula, damage_type in formulas:
                if not formula:
                    continue
                rule = self.option_or("crit_rule", "double")
                f = rolls5e.critical(formula, rule) if crit else formula
                result = _roll(f)
                roll["inline"] = [*(roll.get("inline") or []), result]
                added.append(
                    {"roll": len(roll["inline"]) - 1, "formula": f, "type": damage_type or "",
                     "total": max(0, int(result["total"]))}
                )  # fmt: skip
            r["damage"] = [*(r.get("damage") or []), *added]
            if added:
                await self._deal_again(target, r, summary)
            dc = sheet5e.spell_dc(sheet) or 10
            levels = self._levels(sheet, slot)
            failed = True
            note = L("{spell} (level {slot})", spell=spell.name, slot=slot)
            if spell.save:
                failed, text, result = self._roll_save(
                    self.objects[target.id], spell.save, dc, spell=self._spell_info(spell)
                )
                failed = not failed
                if result is not None:
                    roll["inline"] = [*(roll.get("inline") or []), result]
                self._mark_did(user, "save")
                note = L(
                    "{spell} (level {slot}): save DC {dc}, {result}",
                    spell=spell.name, slot=slot, dc=dc, result=text,
                )  # fmt: skip
            conc = spell.concentration
            if failed:
                for e in self._made(spell.effects, "targets", user, conc, dc, levels):
                    effect = effects5e.Effect.model_validate(e)
                    await self._add_effect(effect, [self.objects[target.id]], user)
                    r["added"] = sorted(set(r.get("added") or []) | effects5e.gives(effect))
            for e in self._made(spell.effects, "self", user, spell.concentration, dc, levels):
                await self._add_effect(effects5e.Effect.model_validate(e), [user], user)
            notes, cap.fold = cap.fold, None
            seq = self.seq + 1
        self._used_option(r, option["id"], user.id, "bonus")
        # One smite per hit.
        if "options" in r:
            r["options"] = [
                o for o in r["options"] if not (o.get("by") == user.id and o.get("slots"))
            ]
            if not r["options"]:
                r.pop("options")
                r.pop("before", None)
        r["notes"] = [*r.get("notes", []), note]
        card["notes"] = [*card.get("notes", []), *notes]
        await self._store_turned(row, roll, card, rows, seq)

    async def _trade_dice(
        self,
        target: MapObject,
        r: dict[str, Any],
        roll: dict[str, Any],
        trade: sheet5e.Trade,
        summary: str,
    ) -> None:
        """Take dice off a hit's extra damage, the last ones rolled (Cunning Strike pays with
        Sneak Attack's), and deal the hit again."""
        parts = [dict(d) for d in r.get("damage") or []]
        part = next((d for d in parts if d.get("source") == trade.source), None)
        inline = list(roll.get("inline") or [])
        cut = (
            rolls5e.drop_dice(
                inline[part["roll"]],
                trade.dice,
                r.get("outcome") == "critical hit",
                self.option_or("crit_rule", "double"),
            )
            if part
            else None
        )
        if part is None or cut is None:
            raise GameError("not enough dice of {name} left", name=trade.source)
        inline[part["roll"]], formula = cut
        roll["inline"] = inline
        part["formula"], part["total"] = formula, max(0, int(cut[0]["total"]))
        r["damage"] = [d for d in parts if d is not part or formula]
        await self._deal_again(target, r, summary)

    async def _deal_again(self, target: MapObject, r: dict[str, Any], summary: str) -> None:
        """The damage of a card row dealt again from the hit points before the hit (its
        parts changed after the hit), or the proposed damage changed if it waits."""
        parts = [(int(d["total"]), str(d["type"])) for d in r.get("damage") or []]
        crit = r.get("outcome") == "critical hit"
        if "pending_apply" in r:
            r["pending_apply"]["parts"] = [list(x) for x in parts]
            health, defenses = self._health(target)
            r["proposed"] = damage5e.apply_parts(health, parts, defenses, False, crit).taken
            return
        if "before" not in r:
            return
        before = r["before"]
        await self._set_props(
            {target.id: {"statuses": sorted(before["statuses"]) or None}}, "combat.option", summary
        )
        target = self.objects[target.id]
        now, defenses = self._health(target)
        current, maximum, temp = before["hp"]
        successes, failures = before["saves"]
        health = damage5e.Health(
            current, maximum, temp, now.pc, successes, failures, frozenset(before["statuses"])
        )
        out = damage5e.apply_parts(health, parts, defenses, False, crit)
        await self._write_health(target, out, summary)
        r["taken"] = out.taken
        r["added"] = sorted(out.added)
        self._row_health(self.objects[target.id], r)

    async def _lessen_hit(
        self,
        target: MapObject,
        r: dict[str, Any],
        feature: sheet5e.Feature,
        sheet: Sheet,
        roll: dict[str, Any],
        summary: str,
    ) -> str:
        """The damage of a hit halved or reduced by a rolled amount, as if it had been dealt
        that way (hit points from before the hit)."""
        use = feature.use
        assert use is not None
        parts = [(int(d["total"]), str(d["type"])) for d in r.get("damage") or []]
        total = sum(a for a, _ in parts)
        if use.kind == "halve":
            cut = total - total // 2
        else:
            result = _roll(sheet5e.use_formula(use.formula, sheet, use.vars) or "0")
            roll["inline"] = [*(roll.get("inline") or []), result]
            cut = max(0, int(result["total"]))
        left = cut
        lessened = []
        for d in r.get("damage") or []:
            off = min(int(d["total"]), left)
            left -= off
            lessened.append({**d, "total": int(d["total"]) - off})
        # The damage shown stays as rolled; the hit is dealt again with what is left.
        shown = r.get("damage")
        r["damage"] = lessened
        await self._deal_again(target, r, summary)
        r["damage"] = shown
        if use.kind == "halve":
            return L("{feature}: damage halved", feature=feature.name)
        return L("{feature}: damage reduced by {amount}", feature=feature.name, amount=cut)

    async def _recheck_hit(
        self, target: MapObject, r: dict[str, Any], bonus: int, source: str, summary: str
    ) -> str:
        """The target's AC against a hit raised by `bonus` (Parry, Shield): if the attack
        roll no longer reaches it, the hit becomes a miss and its damage is given back. A
        critical hit still hits."""
        ac = int(r.get("ac") or 0) + bonus
        r["ac"] = ac
        if r.get("outcome") != "hit" or int(r.get("total") or 0) >= ac:
            return L("{source}: AC {ac}, the attack still hits", source=source, ac=ac)
        r["outcome"] = "miss"
        if "pending_apply" in r:
            r.pop("pending_apply")
            r.pop("proposed", None)
            r["damage"] = []
        else:
            r["damage"] = []
            await self._deal_again(target, r, summary)
        # Nothing else can be done with a hit that missed.
        r.pop("options", None)
        r.pop("before", None)
        return L("{source}: AC {ac}, the attack misses", source=source, ac=ac)

    async def _impose_disadvantage(
        self, target: MapObject, r: dict[str, Any], roll: dict[str, Any], source: str, summary: str
    ) -> str:
        """A hit's attack roll made again with Disadvantage (Protection): the lower die
        counts. Rolled with Advantage, the two cancel out (the first die counts); already
        with Disadvantage, nothing changes. A hit that now misses gives its damage back; a
        critical hit that no longer is one deals its damage rolled again without doubling."""
        inline = roll.get("inline") or []
        index = r.get("d20")
        d20 = inline[index] if isinstance(index, int) and index < len(inline) else None
        term = next((t for t in (d20 or {}).get("terms", []) if t.get("sides") == 20), None)
        natural = int(r.get("natural") or 0)
        if term is None or not natural:
            raise GameError("this attack roll can't be made again")
        dice = [int(d["value"]) for d in term.get("dice") or []]
        if len(dice) >= 2 and natural == min(dice) < max(dice):
            return L("{source}: already rolled with Disadvantage", source=source)
        if len(dice) >= 2:
            low = dice[0]
        else:
            again = _roll("1d20")
            roll["inline"] = [*inline, again]
            low = min(natural, int(again["total"]))
        total = int(r.get("total") or 0) - natural + low
        r["natural"], r["total"] = low, total
        ac = int(r.get("ac") or 0)
        crit = r.get("outcome") == "critical hit"
        still = L("{source}: rolled again, {total}: the attack still hits", source=source,
                  total=total)  # fmt: skip
        if crit and low >= int(r.get("crit_on") or 20):
            return still
        if crit and r.get("auto_crit") and low != 1 and total >= ac:
            return still
        if low == 1 or total < ac:
            r["outcome"] = "critical miss" if low == 1 else "miss"
            if "pending_apply" in r:
                r.pop("pending_apply")
                r.pop("proposed", None)
                r["damage"] = []
            else:
                r["damage"] = []
                await self._deal_again(target, r, summary)
            r.pop("options", None)
            r.pop("before", None)
            return L("{source}: rolled again, {total}: the attack misses", source=source,
                     total=total)  # fmt: skip
        if crit:
            # No longer a critical hit: the damage without the doubled dice.
            r["outcome"] = "hit"
            plain = [(str(f), str(t)) for f, t in r.get("plain") or []]
            parts = resolve.roll_parts(plain, False, "double", _roll)  # type: ignore[arg-type]
            start = len(roll.get("inline") or [])
            roll["inline"] = [*(roll.get("inline") or []), *(d.roll for d in parts)]
            r["damage"] = [
                {"roll": start + i, "formula": d.formula, "type": d.type, "total": d.total}
                for i, d in enumerate(parts)
            ]
            await self._deal_again(target, r, summary)
            return L("{source}: rolled again, {total}: a hit, no longer critical", source=source,
                     total=total)  # fmt: skip
        return still

    async def _ward_spell(
        self,
        player: Player,
        msg: p.CombatOption,
        row: ChatMessage,
        roll: dict[str, Any],
        card: dict[str, Any],
        rows: list[dict[str, Any]],
        r: dict[str, Any],
        user: MapObject,
        sheet: Sheet,
        spell: Spell,
        option: dict[str, Any],
        feature: sheet5e.Feature | None = None,
    ) -> None:
        """A spell cast with the reaction when an attack hits the caster (Shield): the slot
        (or the use of the `feature` that casts it free) and the reaction are spent, its effects
        go on the caster and count against that attack, which may now miss."""
        if not permissions.controls(player, user):
            raise GameError(
                "only who controls {name} can do that", name=user.props.get("name") or ""
            )
        character = self._represented(user)
        if character is None:
            raise GameError("this feature can't be used here")
        slots = [spell.level] if feature else option["slots"]
        slot = msg.slot or slots[0]
        if slot not in slots:
            raise GameError("no level {slot} spell slots left", slot=slot)
        name = user.props.get("name") or "Token"
        summary = f"{name} casts {spell.name}"
        async with self._action("combat.option", summary, True) as cap:
            cap.card_ids.append(row.id)
            cap.fold = []
            held = self._cant(user, "cast")
            if held and not player.is_gm:
                raise GameError("{name} can't cast spells: {source}", name=name, source=held)
            if feature is not None:
                await self._spend_feature(user, feature, summary)
            elif spell.level > 0:
                await self._spend_slot(character, spell, slot, user)
            sheet = self._sheet_for_token(user) or sheet
            await self._spend(user, "reaction", sheet)
            ac_before = resolve.target_ac(self._combatant(user), 0) or 0
            if spell.concentration:
                await self._start_concentration(user, spell.name)
            dc = sheet5e.spell_dc(sheet) or 10
            levels = self._levels(sheet, slot)
            for e in self._made(spell.effects, "self", user, spell.concentration, dc, levels):
                await self._add_effect(effects5e.Effect.model_validate(e), [user], user)
            user = self.objects[user.id]
            if option.get("ward"):
                # Shield against Magic Missile: the damage of the spell is given back.
                shown = r.get("damage")
                r["damage"] = []
                await self._deal_again(user, r, summary)
                r["damage"] = shown
                r.pop("options", None)
                r.pop("before", None)
                note = L("{spell}: no damage", spell=spell.name)
            else:
                gained = (resolve.target_ac(self._combatant(user), 0) or 0) - ac_before
                note = await self._recheck_hit(user, r, gained, spell.name, summary)
            notes, cap.fold = cap.fold, None
            seq = self.seq + 1
        self._used_option(r, option["id"], option["by"], "reaction")
        r["notes"] = [*r.get("notes", []), note]
        card["notes"] = [*card.get("notes", []), *notes]
        await self._store_turned(row, roll, card, rows, seq)

    async def _damaged_option(self, conn: Connection, msg: p.CombatOption) -> None:
        """A reaction to being damaged (Hellish Rebuke): the spell or feature used with the
        reaction at the creature that dealt the damage, on a card of its own; the option
        leaves the first card. One undo step for both."""
        player = conn.player
        assert player is not None
        row = await self._load_card(msg.card_id)
        roll = dict(row.roll or {})
        card = dict(roll["card"])
        rows = [dict(r) for r in card["rows"]]
        self._check_live(card)
        if msg.row is not None and msg.row < len(rows):
            r = rows[msg.row]
        else:
            r = next((x for x in rows if x.get("token_id") == msg.target_id), {})
        option = next(
            (
                o
                for o in r.get("options") or []
                if o["id"] == msg.feature_id and o.get("on") == "damaged"
            ),
            None,
        )
        user = self.objects.get(option["by"]) if option else None
        dealer = self.objects.get(option.get("at") or "") if option else None
        if option is None or user is None or dealer is None:
            raise GameError("this feature can't be used here")
        name = user.props.get("name") or "Token"
        if not permissions.controls(player, user):
            raise GameError("only who controls {name} can do that", name=name)
        if not self._can_react(user):
            raise GameError("{name} can't take a reaction now", name=name)
        slots = option.get("slots") or []
        slot = msg.slot or (slots[0] if slots else None)
        if slots and slot not in slots:
            raise GameError("no level {slot} spell slots left", slot=slot)
        act = p.CombatAct(
            type="combat.act",
            actor_id=user.id,
            action=p.ActAction(kind="spell" if slots else "feature", id=option["id"], slot=slot),
            targets=[p.ActTarget(id=dealer.id)],
            reaction=True,
            hidden=bool(card.get("hidden")) and player.is_gm,
        )
        async with self._action("combat.option", f"{name} uses {option['name']}", True) as cap:
            cap.card_ids.append(row.id)
            await self.on_combat_act(conn, act)
            seq = self.seq + 1
        self._used_option(r, option["id"], user.id, "reaction")
        r["notes"] = [
            *r.get("notes", []),
            L("{name} reacts: {option}", name=name, option=option["name"]),
        ]
        await self._store_turned(row, roll, card, rows, seq)

    async def _option_save(
        self,
        user: MapObject,
        target: MapObject,
        r: dict[str, Any],
        feature: sheet5e.Feature,
        sheet: Sheet,
        roll: dict[str, Any],
    ) -> str:
        """A save forced by a feature used on a hit (Stunning Strike): effects on a failure,
        or the lesser ones on a success."""
        use = feature.use
        assert use is not None and use.save is not None
        dc = _use_dc(use, sheet, r.get("ability"))
        success, text, result = self._roll_save(target, use.save, dc)
        if result is not None:
            roll["inline"] = [*(roll.get("inline") or []), result]
        self._mark_did(user, "save")
        made = self._made(
            use.effects, "saved" if success else "targets", user, False, dc, self._levels(sheet)
        )
        formula = sheet5e.use_formula(use.formula, sheet, use.vars)
        if formula and (not success or use.half_on_save):
            dealt = _roll(formula)
            roll["inline"] = [*(roll.get("inline") or []), dealt]
            total = max(0, int(dealt["total"]))
            r["damage"] = [
                *(r.get("damage") or []),
                {"roll": len(roll["inline"]) - 1, "formula": formula, "type": use.damage_type,
                 "total": total},
            ]  # fmt: skip
            await self._hurt(self.objects[target.id], r, [(total, use.damage_type)], success, False)
        for e in made:
            effect = effects5e.Effect.model_validate(e)
            await self._add_effect(effect, [self.objects[target.id]], user)
            r["added"] = sorted(set(r.get("added") or []) | effects5e.gives(effect))
        if success:
            return L(
                "{feature}: save DC {dc}, {result}: succeeds", feature=feature.name, dc=dc,
                result=text,
            )  # fmt: skip
        note = L(
            "{feature}: save DC {dc}, {result}: fails", feature=feature.name, dc=dc, result=text
        )
        if use.push_ft:
            pushed = await self._push(user, target, feature, sheet, use.push_ft)
            return join([note, pushed], " · ")
        return note

    async def _push(
        self,
        user: MapObject,
        target: MapObject,
        feature: sheet5e.Feature,
        sheet: Sheet,
        by: int | None = None,
    ) -> str:
        """Push the creature hit `formula` feet (or `by`) straight away from the user (Push), along
        the nearest of the 8 grid directions, whole cells, inside the page."""
        use = feature.use
        assert use is not None
        formula = sheet5e.use_formula(use.formula, sheet, use.vars) or "0"
        feet = by if by is not None else max(0, int(_roll(formula)["total"]))
        cells = feet // 5
        obj = self.objects[target.id]
        dx, dy = obj.x - user.x, obj.y - user.y
        name = obj.props.get("name") or "Token"
        if not cells or (dx == 0 and dy == 0):
            return L("{feature}: {name} is not pushed", feature=feature.name, name=name)
        angle = math.atan2(dy, dx)
        sx, sy = round(math.cos(angle)), round(math.sin(angle))
        cell = self._cell(obj)
        page = self.pages.get(obj.page_id)
        x, y = obj.x + sx * cells * cell, obj.y + sy * cells * cell
        if page is not None:
            half_w, half_h = obj.width / 2, obj.height / 2
            x = min(max(x, half_w), page.width * cell - half_w)
            y = min(max(y, half_h), page.height * cell - half_h)
        self._touch_object(obj, "x", "y")
        obj.x, obj.y = x, y
        return L("{feature}: {name} pushed {feet}", feature=feature.name, name=name, feet=Feet(feet))

    async def _follow_up(self, conn: Connection, msg: p.CombatOption) -> None:
        """One more attack with the weapon that hit, at a second creature (Cleave): a card
        of its own, without a positive ability modifier to the damage, no action spent."""
        player = conn.player
        assert player is not None
        row = await self._load_card(msg.card_id)
        roll = dict(row.roll or {})
        card = dict(roll["card"])
        rows = [dict(r) for r in card["rows"]]
        self._check_live(card)
        if msg.row is not None and msg.row < len(rows):
            r = rows[msg.row]
        else:
            r = next((x for x in rows if x.get("token_id") == msg.target_id), {})
        option = next((o for o in r.get("options") or [] if o["id"] == msg.feature_id), None)
        user = self.objects.get(option["by"]) if option else None
        foe = self.objects.get(option.get("at") or "") if option else None
        sheet = self._sheet_for_token(user) if user else None
        if option is None or user is None or foe is None or sheet is None:
            raise GameError("this feature can't be used here")
        name = user.props.get("name") or "Token"
        if not permissions.controls(player, user):
            raise GameError("only who controls {name} can do that", name=name)
        feature = next((f for f in sheet.features if f.id == option.get("feature")), None)
        attack = next((a for a in sheet.attacks if a.id == r.get("attack_id")), None)
        if feature is None or feature.use is None or attack is None:
            raise GameError("this feature can't be used here")
        if feature.use.once and feature.name in self._spent_once(user):
            raise GameError("{name} was already used this turn", name=feature.name)
        second = attack
        if not feature.use.full_damage:
            second = attack.model_copy(update={"add_modifier": False, "add_negative": True})
        hidden = bool(card.get("hidden")) and player.is_gm
        summary = f"{name} uses {feature.name}"
        async with self._action("combat.option", summary, True) as cap:
            cap.card_ids.append(row.id)
            if feature.use.once:
                self._mark_once(user, [feature.name])
            inline: list[dict[str, Any]] = []
            cap.fold = []
            made, reasons, warnings = await self._resolve_attacks(
                user, sheet, [(second, foe, 0)], "normal", inline
            )
            new = self._new_card(
                player, user, "attack", f"{feature.name}: {attack.name}", made, hidden
            )
            new["reasons"], new["warnings"] = reasons, warnings
            new["notes"] = cap.fold
            cap.fold = None
            await self._post_card(player, name, new, inline, hidden)
            seq = self.seq + 1
        r["options"] = [o for o in r.get("options") or [] if o.get("feature") != feature.id]
        if not r["options"]:
            r.pop("options")
            r.pop("before", None)
        r["notes"] = [*r.get("notes", []), L("{name} uses {option}", name=name,
                                               option=option["name"])]  # fmt: skip
        await self._store_turned(row, roll, card, rows, seq)

    async def on_combat_roll(self, conn: Connection, msg: p.CombatRoll) -> None:
        """A player rolls the pending save of their token on a card."""
        player = conn.player
        assert player is not None
        target = self._get_object(msg.token_id)
        if not permissions.controls(player, target):
            raise GameError("roll for a token you control")
        await self._roll_pending(player, msg.card_id, [target.id], msg.mode)

    async def on_combat_roll_rest(self, conn: Connection, msg: p.CombatRollRest) -> None:
        """GM: roll every save still pending on a card."""
        player = self._require_gm(conn)
        row = await self._load_card(msg.card_id)
        pending = [r["token_id"] for r in row.roll["card"]["rows"] if r.get("outcome") == "pending"]
        if not pending:
            raise GameError("no saving throws are waiting")
        await self._roll_pending(player, msg.card_id, pending, "normal")

    async def _roll_pending(
        self, player: Player, card_id: int, token_ids: list[str], mode: str
    ) -> None:
        row = await self._load_card(card_id)
        roll = dict(row.roll or {})
        card = dict(roll["card"])
        self._check_live(card)
        rows = [dict(r) for r in card["rows"]]
        inline = list(roll.get("inline") or [])
        todo = [r for r in rows if r.get("token_id") in token_ids and r.get("outcome") == "pending"]
        if not todo:
            raise GameError("this saving throw was already rolled")
        names = ", ".join(r["name"] for r in todo)
        is_check = card.get("kind") == "check"
        summary = (
            f"{names}: {card['action']}" if is_check else f"{names}: save against {card['action']}"
        )
        async with self._action("combat.roll", summary, True) as cap:
            cap.card_ids.append(row.id)
            cap.fold = []
            cap.dealer = card.get("actor_id")
            cap.spell = card.get("spell")
            cap.lethal = card.get("lethal")
            cap.lowers_max = card.get("lowers_max")
            for r in todo:
                target = self.objects.get(r["token_id"])
                if target is None:
                    r["outcome"] = "gone"
                    continue
                card["rows"] = rows
                if is_check:
                    self._resolve_check_row(card, inline, r, target, mode)
                else:
                    await self._resolve_save_row(card, inline, r, target, mode)
            notes, cap.fold = cap.fold, None
            seq = self.seq + 1
        card["rows"] = rows
        card["notes"] = [*card.get("notes", []), *notes]
        if is_check:
            card["group"] = group_result(rows, self.option("group_check_rule"))
        if self.seq == seq:
            card["seqs"] = [*card.get("seqs", []), seq]
        roll["inline"], roll["card"] = inline, card
        await self._save_card(row, roll)

    # --- Spells ------------------------------------------------------------------------

    async def _cast(
        self,
        player: Player,
        caster: MapObject | None,
        character: Any,
        sheet: Sheet,
        spell: Any,
        slot_level: int | None,
        ritual: bool,
        targets: list[MapObject],
        msg: p.CombatAct | None,
        free: bool = False,
        choice: str | None = None,
        metamagic: list[str] | None = None,
        retype: str | None = None,
        spend_as: str | None = None,
        warnings: list[str] | None = None,
        title: str | None = None,
    ) -> None:
        """Cast a spell: spend the slot (not when `free`: a feature casts it), start
        concentration, then attack rolls, saving throws, healing or an effect, applied at
        once; one card. `choice`: what the caster picked for an effect that asks (Hex);
        `metamagic`: the caster's Metamagic options (feature ids), `retype` the damage type
        Transmuted Spell changes to. A monster's action that casts it (`title`) gives its
        own cost (`spend_as`: legendary) and the `warnings` of its limits."""
        assert self.capture is not None
        slot = spell.level if slot_level is None else slot_level
        if spell.per_day is not None:
            # A monster's spell (at will, X per day): at its own level, no slot.
            slot = spell.cast_level or spell.level
        item_spell = bool(getattr(spell, "item", ""))
        scroll_notes: list[str] = []
        if item_spell:
            # Cast from an item: its level, higher only with extra charges (upcast).
            base = spell.cast_level or spell.level
            slot = max(base, slot_level or 0) if spell.item_upcast else base
            sheet = sheet.model_copy(update={"spellcasting": _item_casting(sheet, spell)})
        sheet = _own_casting(sheet, spell)
        name = caster.props.get("name") if caster else character.name
        # Effects the caster had before: casting ends those it breaks (Invisibility).
        had = {e.id for e in self._effects(caster)} if caster else set()
        held = self._cant(caster, "cast") if caster else None
        if held and not player.is_gm:
            raise GameError("{name} can't cast spells: {source}", name=name, source=held)
        self.capture.summary = f"{name} casts {spell.name}"
        if spell.on == "hit":
            raise GameError("{name} is cast from a combat card, on a hit", name=spell.name)
        meta = None
        if metamagic:
            meta = await self._metamagic(character, sheet, spell, metamagic, retype)
            sheet = _own_casting(Sheet.model_validate(character.sheet), spell)
            if meta.retype:
                spell = spell.model_copy(update={"damage_type": meta.retype})
        if spell.damage_choice and not (meta and meta.retype):
            # Sorcerous Burst: the caster picks the type (the first one if none is given).
            picked = retype if retype in spell.damage_choice else spell.damage_choice[0]
            spell = spell.model_copy(update={"damage_type": picked})
        if item_spell and not free:
            if spell.item_scroll:
                read = await self._read_scroll(player, caster, character, sheet, spell)
                if read is None:
                    return
                scroll_notes, unlisted = read
                warnings = [*(warnings or []), *unlisted]
            warnings = [*(warnings or []), *await self._spend_charges(character, spell, slot)]
        elif spell.per_day is not None and not free:
            warnings = [*(warnings or []), *await self._spend_slot(character, spell, slot, caster)]
        elif spell.level > 0 and not (ritual and spell.ritual) and not free:
            await self._spend_slot(character, spell, slot, caster)
            sheet = _own_casting(Sheet.model_validate(character.sheet), spell)
        if caster is not None:
            cost = {"bonus": "bonus", "reaction": "reaction"}.get(spell.casting_time, "action")
            if spell.cost:
                cost = spell.cost
            if meta and meta.cast_as:
                cost = meta.cast_as
            if spend_as:
                cost = spend_as
            if spell.casting_time != "long" or spend_as:
                await self._spend(caster, "reaction" if msg and msg.reaction else cost, sheet)
            if spell.concentration:
                await self._start_concentration(caster, spell.name)
                if meta and meta.concentration_advantage:
                    await self._add_effect(
                        effects5e.instantiate(EXTENDED, caster.id, True, None).model_copy(
                            update={"name": meta.sources["concentration"]}
                        ),
                        [caster],
                        caster,
                    )
        named = (
            L("{name} (cantrip)", name=spell.name)
            if spell.level == 0
            else L("{name} (level {level})", name=spell.name, level=slot)
        )
        title = L("{action}: {spell}", action=title, spell=named) if title else named
        card = (
            self._new_card(player, caster, "spell", title, [], bool(msg and msg.hidden))
            if caster
            else _bare_card(player, character.name, title)
        )
        inline: list[dict[str, Any]] = []
        damage = self._spell_damage(sheet, spell, slot)
        parts = [(damage, spell.damage_type)] if damage else []
        parts += [
            (p_.formula_at(spell.level, slot), p_.type)
            for p_ in spell.extra_damage
            if p_.formula.strip() and not p_.vs
        ]
        info = self._spell_info(spell)
        card["spell"] = {k: info[k] for k in ("spell", "spell_level", "school")}
        if self.capture is not None:
            self.capture.spell = card["spell"]
        if spell.lethal:
            card["lethal"] = spell.name
            self.capture.lethal = spell.name
        if spell.lowers_max:
            card["lowers_max"] = spell.name
            self.capture.lowers_max = spell.name
        mods = effects5e.sourced(self._modded(caster, sheet)) if caster else []
        dc = sheet5e.spell_dc(sheet) or 10
        raised, why = mods5e.dc_bonus(mods, mods5e.Roll("save", **info))
        if raised and spell.save:
            dc += raised
            card["reasons"] = [L("+{n} spell save DC: {source}", n=raised, source=", ".join(why))]
        if warnings:
            card["warnings"] = list(warnings)
        card["notes"] = [*card.get("notes", []), *scroll_notes]
        if meta is not None:
            card["notes"].append(L("Metamagic: {names}", names=", ".join(meta.names)))
        levels = self._levels(sheet, slot)
        bonus = meta.level_bonus if meta else 0
        limit = spell.max_targets(slot + bonus, sheet.level if sheet.kind == "pc" else 0)
        if limit and len(targets) > limit:
            card["warnings"] = [
                *card.get("warnings", []),
                L("{name} targets up to {n} creatures", name=spell.name, n=limit),
            ]
        made = self._made(spell.effects, "targets", caster, spell.concentration, dc, levels, choice)
        if meta and meta.duration_mult > 1:
            made = _longer(made, meta.duration_mult)
        potent = None
        if not spell.attack and not spell.heal and parts:
            # The caster's damage bonuses for this spell (Agonizing Blast, Empowered Evocation).
            extra = mods5e.damage_extra(mods, mods5e.Roll("damage", **info), spell.damage_type)
            parts += [(formula, type_) for formula, type_, _, _ in extra]
            card["reasons"] = [*card.get("reasons", []), *(why for _, _, why, _ in extra)]
            potent = mods5e.potent(mods, mods5e.Roll("damage", **info))
        zone = None
        if spell.zone is not None and spell.area is not None and caster is not None:
            # It stays on the map: those in it now are affected only if it says so.
            zone = self._new_zone(caster, spell, msg, dc, parts, made, info)
            assert zone.zone is not None
            if "cast" in spell.zone.when:
                targets = [t for t in targets if self._zone_affects(caster, zone.zone, t)]
            else:
                targets = []

        first_row = len(card["rows"])
        tiers = [
            {"hp": tier.hp, "kill": tier.kill,
             "effects": self._made(tier.effects, "targets", caster, spell.concentration, dc,
                                   levels, choice)}
            for tier in sorted(spell.by_hp, key=lambda x: x.hp)
        ]  # fmt: skip
        tiered = False
        if tiers and not spell.save:
            # Power Word Kill: those with few enough hit points get their tier instead.
            rest = []
            for t in targets:
                tier = self._tier_of(t, tiers)
                if tier is None:
                    rest.append(t)
                else:
                    tiered = True
                    card["rows"].append(await self._apply_tier(t, tier, caster, spell.name))
            targets = rest
        if zone is not None and not targets:
            if spell.zone and spell.zone.when:
                card["notes"] = [*card.get("notes", []), L("no creature affected yet")]
        elif spell.attack:
            if spell.rays and limit and targets:
                # Scorching Ray: the rays left over strike the chosen creatures again.
                targets = [targets[i % len(targets)] for i in range(limit)]
            await self._spell_attacks(
                card, inline, caster, sheet, spell, damage, targets, msg, made, meta
            )
        elif spell.save:
            if potent and not spell.half_on_save:
                card["notes"] = [
                    *card.get("notes", []),
                    L("{source}: half damage on a successful save", source=potent),
                ]
            save = {
                "ability": spell.save,
                "dc": dc,
                "half": spell.half_on_save or bool(potent),
                "effects": made,
                "source_id": caster.id if caster else None,
                "name": spell.name,
            }
            saved = self._made(spell.effects, "saved", caster, spell.concentration, dc, levels,
                               choice)  # fmt: skip
            if saved:
                save["saved_effects"] = saved
            if tiers:
                save["tiers"] = tiers
            if meta and meta.heighten and targets:
                # Heightened Spell: the first target saves with Disadvantage.
                save["disadvantage"] = [targets[0].id]
                save["disadvantage_by"] = meta.sources["heighten"]
            if meta and meta.protect and caster:
                # Careful Spell: allies among the targets succeed.
                side = self.disposition(caster)
                allies = [t.id for t in targets if self.disposition(t) == side]
                save["protected"] = allies[: meta.protect]
                save["protected_by"] = meta.sources["protect"]
            await self._save_rows(
                card, inline, save, parts if not spell.heal else [], targets, meta
            )
        elif spell.heal == "stable":
            for t in targets:
                await self._stabilize(t, card, spell.name)
        elif spell.heal == "revive":
            for t in targets:
                await self._revive(t, card, spell.name, damage, spell.heal_full)
        elif spell.heal == "healing" and spell.heal_full:
            # Power Word Heal: all their hit points.
            for t in targets:
                health, _ = self._health(t)
                card["rows"].append(
                    await self._heal_row(t, max(0, health.max - health.current), spell.name)
                )
        elif spell.heal and damage:
            kind = "temp" if spell.heal == "temp" else "healing"
            heal_roll = mods5e.Roll(
                "heal", spell=info["spell"], spell_level=slot if spell.level else 0,
                school=info["school"],
            )  # fmt: skip
            maxed = mods5e.heal_max(mods, heal_roll) if kind == "healing" else None
            if maxed:
                damage = rolls5e.maximize(damage)
                card["notes"] = [
                    *card.get("notes", []),
                    L("{source}: the dice give their maximum", source=maxed),
                ]
            result = _roll(damage)
            inline.append(result)
            amount = int(result["total"])
            more, why = mods5e.heal_bonus(mods, heal_roll, slot) if kind == "healing" else (0, [])
            if more:
                amount += more
                card["notes"] = [
                    *card.get("notes", []),
                    L("+{n} hit points: {source}", n=more, source=", ".join(why)),
                ]
            for t in targets:
                given, beacon = amount, None
                if kind == "healing" and not maxed:
                    # Beacon of Hope: this creature regains the most the dice can give.
                    beacon = mods5e.heal_max(
                        effects5e.sourced(self._modded(t)), heal_roll, against=True
                    )
                    if beacon:
                        given = int(_roll(rolls5e.maximize(damage))["total"]) + more
                health, defenses = self._health(t)
                out = damage5e.apply(health, kind, given, None, defenses)
                await self._write_health(t, out, f'{spell.name} on "{t.props.get("name")}"')
                row = {
                    "token_id": t.id,
                    "name": t.props.get("name") or "Token",
                    "monster": self._is_monster(t),
                    "outcome": "healed",
                    "healed": given,
                    "heal_kind": kind,
                    "notes": out.notes,
                }
                if beacon:
                    row["notes"] = [
                        L("{source}: the dice give their maximum", source=beacon),
                        *out.notes,
                    ]
                self._row_health(t, row)
                card["rows"].append(row)
            if not targets:
                card["rows"].append(
                    {"token_id": None, "name": "", "monster": False, "outcome": "rolled",
                     "damage": [{"roll": 0, "formula": damage, "type": kind, "total": amount}]}
                )  # fmt: skip
            own = mods5e.heal_self(mods, heal_roll, slot) if kind == "healing" else None
            if own and caster and any(t.id != caster.id for t in targets):
                # Blessed Healer: healing others heals the caster too.
                health, defenses = self._health(caster)
                out = damage5e.apply(health, "healing", own[0], None, defenses)
                await self._write_health(caster, out, f"{own[1]} on {name}")
                row = {
                    "token_id": caster.id,
                    "name": name or "Token",
                    "monster": self._is_monster(caster),
                    "outcome": "healed",
                    "healed": own[0],
                    "heal_kind": "healing",
                    "effect": own[1],
                    "notes": out.notes,
                }
                self._row_health(caster, row)
                card["rows"].append(row)
        elif damage and targets:
            # No attack roll, no save: each target takes it; with fewer creatures than the
            # spell has targets (Magic Missile's darts), the rest go round them again.
            hits = dict.fromkeys((t.id for t in targets), 0)
            for i in range(max(limit, len(hits))):
                hits[list(hits)[i % len(hits)]] += 1
            for t in {t.id: t for t in targets}.values():
                row = self._rolled_row(inline, parts * hits[t.id], meta)
                row.update(token_id=t.id, name=t.props.get("name") or "Token",
                           monster=self._is_monster(t), outcome="hit")  # fmt: skip
                await self._hurt(t, row, [(d["total"], d["type"]) for d in row["damage"]],
                                 False, False)  # fmt: skip
                card["rows"].append(row)
        elif damage and not tiered:
            card["rows"].append(self._rolled_row(inline, parts, meta))
        if spell.cures:
            for t in {t.id: t for t in targets}.values():
                card["rows"].append(await self._cure(t, spell.cures, spell.name, spell.cure_limit))
        if spell.dispels:
            for t in {t.id: t for t in targets}.values():
                card["rows"].append(
                    await self._dispel(t, spell.dispels, slot, caster, sheet, spell.name)
                )
        if spell.drain and caster is not None:
            # Vampiric Touch: the caster regains a share of the damage dealt.
            taken = sum(
                r.get("taken") or 0
                for r in card["rows"][first_row:]
                if r.get("token_id") not in (None, caster.id)
            )
            if taken * spell.drain // 100 > 0:
                card["rows"].append(
                    await self._heal_row(self.objects[caster.id], taken * spell.drain // 100,
                                         spell.name)
                )  # fmt: skip
        if not spell.attack and not spell.save:
            await self._give_effects(card, made, targets, caster)
        if caster is not None:
            made = self._made(
                spell.effects, "self", caster, spell.concentration, dc, levels, choice
            )
            if meta and meta.duration_mult > 1:
                made = _longer(made, meta.duration_mult)
            await self._give_effects(card, made, [caster], caster)
        if zone is not None and caster is not None:
            await self._place_zone(caster, zone, targets)
            card["notes"] = [*card.get("notes", []), L("{name} stays on the map", name=spell.name)]
        if spell.duration and spell.duration.strip().lower() != "instantaneous":
            card["duration"] = (
                L("{duration} (concentration)", duration=L(spell.duration))
                if spell.concentration
                else L(spell.duration)
            )
            if meta and meta.duration_mult > 1:
                card["duration"] = L("{duration}, doubled", duration=card["duration"])
        if meta and meta.range_mult > 1:
            card["notes"] = [*card.get("notes", []), L("range doubled")]
        if spell.description:
            card["text"] = spell.description
        if spell.by_hand and spell.automation in ("partial", "manual"):
            card["by_hand"] = spell.by_hand
        if caster and msg:
            self._flash(caster, msg, spell.area)
        for ended in await self._break_effects(caster, "cast", among=had):
            card["notes"] = [
                *card.get("notes", []),
                L("{name}: {effect} ends", name=name or "", effect=ended),
            ]
        if caster is not None and not card["hidden"]:
            # Counterspell: enemies within range may undo it with their reaction.
            spent = "reaction" if msg and msg.reaction else cost
            card["cast"] = {"cost": spent if spell.casting_time != "long" else ""}
            options = self._cast_near_options(caster)
            if options:
                card["options"] = options
        speaker = caster.props.get("name") if caster else character.name
        await self._post_card(player, speaker or character.name, card, inline, card["hidden"])

    async def _stabilize(self, target: MapObject, card: dict[str, Any], name: str) -> None:
        """A creature at 0 hit points that isn't dead becomes Stable (Spare the Dying)."""
        health, _ = self._health(target)
        out = damage5e.Outcome(health)
        if "dead" in health.conditions:
            out.notes.append(L("the dead cannot be healed"))
        elif health.current > 0:
            out.notes.append(L("not at 0 hit points"))
        else:
            out.health = damage5e.Health(**{**health.__dict__, "successes": 3, "failures": 0})
            out.notes.append(L("stable"))
            await self._write_health(target, out, f'{name} on "{target.props.get("name")}"')
        row = {
            "token_id": target.id,
            "name": target.props.get("name") or "Token",
            "monster": self._is_monster(target),
            "outcome": "affected",
            "notes": out.notes,
        }
        self._row_health(target, row)
        card["rows"].append(row)

    async def _revive(
        self, target: MapObject, card: dict[str, Any], name: str, formula: str, full: bool = False
    ) -> None:
        """A dead creature comes back with the hit points of `formula`, 1 without one
        (Revivify), all of them if `full` (Resurrection)."""
        health, defenses = self._health(target)
        out = damage5e.Outcome(health)
        if "dead" not in health.conditions:
            out.notes.append(L("not dead"))
        else:
            amount = max(1, int(_roll(formula)["total"])) if formula else 1
            if full:
                amount = health.max
            alive = dataclasses.replace(health, conditions=health.conditions - {"dead"})
            out = damage5e.apply(alive, "healing", amount, None, defenses)
            out.removed |= {"dead"}
            out.notes = [L("back to life with {n} hit points", n=out.health.current)]
            await self._write_health(target, out, f'{name} on "{target.props.get("name")}"')
        row = {
            "token_id": target.id,
            "name": target.props.get("name") or "Token",
            "monster": self._is_monster(target),
            "outcome": "affected",
            "notes": out.notes,
        }
        self._row_health(target, row)
        card["rows"].append(row)

    def _tier_of(self, target: MapObject, tiers: list[dict[str, Any]]) -> dict[str, Any] | None:
        """The first tier (by `hp`) the target's current hit points fit, if any."""
        current = self._health(target)[0].current
        return next((t for t in tiers if current <= t["hp"]), None)

    async def _apply_tier(
        self,
        target: MapObject,
        tier: dict[str, Any],
        source: MapObject | None,
        name: str,
        row: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """What a spell does by hit points: the target dies, or gets the tier's effects
        (Power Word Kill, Power Word Stun, Divine Word). Its card row (`row`, or a new one)."""
        row = _simple_row(self, target, "affected") if row is None else row
        note = L("{source}: {n} hit points or fewer", source=name, n=tier["hp"])
        if tier["kill"]:
            health, _ = self._health(target)
            out = damage5e.Outcome(health)
            damage5e.kill(out, note)
            await self._write_health(target, out, f'{name} on "{target.props.get("name")}"')
            if health.current > 0:
                await self._on_kill(target)
            row["added"] = sorted(out.added)
            row["notes"] = [*row.get("notes", []), note, L("dies")]
        else:
            row["notes"] = [*row.get("notes", []), note]
            for e in tier["effects"]:
                effect = effects5e.Effect.model_validate(e)
                await self._add_effect(effect, [self.objects[target.id]], source)
                row["added"] = sorted(set(row.get("added", [])) | effects5e.gives(effect))
                row["effect"] = effect.name
        self._row_health(self.objects[target.id], row)
        return row

    async def _heal_row(
        self, target: MapObject, amount: int, name: str, kind: str = "healing"
    ) -> dict[str, Any]:
        """Heal a creature by a fixed amount, or give it temporary hit points (`kind`
        "temp"); its card row."""
        health, defenses = self._health(target)
        out = damage5e.apply(health, kind, amount, None, defenses)
        await self._write_health(target, out, f'{name} on "{target.props.get("name")}"')
        row = {
            "token_id": target.id,
            "name": target.props.get("name") or "Token",
            "monster": self._is_monster(target),
            "outcome": "healed",
            "healed": amount,
            "heal_kind": kind,
            "effect": name,
            "notes": out.notes,
        }
        self._row_health(target, row)
        return row

    async def _dispel(
        self,
        target: MapObject,
        what: str,
        slot: int,
        caster: MapObject | None,
        sheet: Sheet,
        title: str,
    ) -> dict[str, Any]:
        """End spells or curses on a creature. "spells" (Dispel Magic): those of level `slot`
        or lower end, each higher one needs a check with the caster's spellcasting ability
        against DC 10 + its level. "curses" (Remove Curse): every curse ends. A spell kept
        by concentration ends everywhere: its caster stops concentrating. One card row."""
        notes: list[str] = []
        drop: list[str] = []
        casters: dict[str, MapObject] = {}
        for e in self._effects(target):
            if what == "curses":
                if not e.curse:
                    continue
            elif e.spell_level is None:
                continue
            elif e.spell_level > slot:
                dc = 10 + e.spell_level
                ability = sheet.spellcasting.ability or "int"
                if caster is not None:
                    ok, text, _ = self._roll_test(caster, "check", ability, dc)
                else:
                    total = int(_roll(f"1d20{sheet5e.ability_mod(sheet, ability):+d}")["total"])
                    ok, text = total >= dc, str(total)
                notes.append(
                    L("{effect}: {ability} check DC {dc} {result}", effect=e.name,
                      ability=ABILITY_NAMES[ability], dc=dc, result=text)
                )  # fmt: skip
                if not ok:
                    continue
            owner = self.objects.get(e.concentration_of or "")
            held = (owner.props.get("concentrating") or {}) if owner is not None else {}
            if owner is not None and _base(str(held.get("name", ""))) == _base(e.name):
                casters[owner.id] = owner
            else:
                drop.append(e.id)
            notes.append(L("{effect} ends", effect=e.name))
        if drop:
            await self._drop_effects({target.id: drop}, f"{title} on {target.props.get('name')}")
        for owner in casters.values():
            await self._end_concentration(self.objects[owner.id], title)
        if not notes:
            notes.append(L("no curse to end") if what == "curses" else L("no spell to end"))
        row = _simple_row(self, self.objects[target.id], "affected")
        row["notes"] = notes
        return row

    async def _spend_slot(
        self, character: Any, spell: Any, slot: int, caster: MapObject | None = None
    ) -> list[str]:
        """Spend a spell slot of this level, or the Pact Magic slot if it is of this level
        and there is no other. A monster's spell cast at will or X per day spends no slot:
        a use of that token instead (warned when none is left, never refused)."""
        if getattr(spell, "per_day", None) is not None:
            return self._use_innate(caster, spell) if caster is not None else []
        if slot < spell.level:
            raise GameError(
                "{name} needs a level {level} slot or higher", name=spell.name, level=spell.level
            )
        data = _copy_sheet(character.sheet)
        casting = data["spellcasting"]
        slots = casting["slots"].get(str(slot))
        pact = casting.get("pact")
        if slots and slots["used"] < slots["max"]:
            slots["used"] += 1
        elif pact and pact["level"] == slot and pact["used"] < pact["max"]:
            pact["used"] += 1
        else:
            raise GameError("no level {slot} spell slots left", slot=slot)
        await self._set_sheet(character, data, f"{character.name} used a level {slot} slot")
        return []

    async def _spend_charges(self, character: Any, spell: Spell, slot: int) -> list[str]:
        """The charges a spell cast from an item costs: its own, one more per level above
        the base with `item_upcast` (up to `item_max`); a potion or a scroll is used up
        instead. Returns the card's warnings (the d20 of the last charge)."""
        cost = spell.item_charges + max(0, slot - (spell.cast_level or spell.level))
        data = _copy_sheet(character.sheet)
        item = next((i for i in data["inventory"] if i["id"] == spell.item), None)
        if item is None:
            raise GameError("{name} has no charges left", name=spell.name)
        if spell.item_max and cost > spell.item_max:
            raise GameError("{name} spends at most {n} charges at a time", name=item["name"],
                            n=spell.item_max)  # fmt: skip
        warnings: list[str] = []
        if cost:
            ch = item.get("charges")
            if not ch or ch["max"] - ch["used"] < cost:
                raise GameError("{name} has no charges left", name=item["name"])
            ch["used"] += cost
            warnings = self._last_charge(data, item)
        elif not (item.get("consumed") or item.get("scroll")):
            return []
        if item.get("consumed") or item.get("scroll"):
            _use_up(data, item)
        await self._set_sheet(character, _rebuilt(data), f"{character.name} used {item['name']}")
        return warnings

    async def _spend_ammo(self, actor: MapObject, attacks: list[Attack]) -> None:
        """One magic ammunition used up per attack that shoots it."""
        shots: dict[str, int] = {}
        for a in attacks:
            if a.ammo:
                shots[a.ammo] = shots.get(a.ammo, 0) + 1
        character = self._represented(actor) if shots else None
        if character is None or not character.sheet:
            return
        data = _copy_sheet(character.sheet)
        for item_id, n in shots.items():
            item = next((i for i in data["inventory"] if i["id"] == item_id), None)
            if item is None or item["qty"] < n:
                raise GameError("not enough {name}", name=item["name"] if item else item_id)
            for _ in range(n):
                _use_up(data, item)
        await self._set_sheet(character, _rebuilt(data), f"{character.name} shot magic ammunition")

    def _last_charge(self, data: dict[str, Any], item: dict[str, Any]) -> list[str]:
        """The last charge spent: roll the item's d20 (destroyed on a low roll, charges
        back on a 20). Changes `data` in place; the warnings for the card."""
        ch = item["charges"]
        if ch["used"] < ch["max"] or not (ch.get("destroy_on") or ch.get("lucky")):
            return []
        face = int(_roll("1d20")["total"])
        outcome = inventory5e.last_charge(ch, face)
        if outcome == "destroyed":
            data["inventory"] = [i for i in data["inventory"] if i["id"] != item["id"]]
            return [L("{name}: last charge, d20 = {face}: destroyed", name=item["name"],
                      face=face)]  # fmt: skip
        if outcome == "lucky":
            back = int(_roll(ch["lucky"])["total"])
            ch["used"] = max(0, ch["used"] - back)
            return [L("{name}: last charge, d20 = 20: {n} charges back", name=item["name"],
                      n=back)]  # fmt: skip
        return [L("{name}: last charge, d20 = {face}", name=item["name"], face=face)]

    async def _read_scroll(
        self,
        player: Player,
        caster: MapObject | None,
        character: Any,
        sheet: Sheet,
        spell: Spell,
    ) -> tuple[list[str], list[str]] | None:
        """Read a Spell Scroll: only spells on the reader's class list (the GM may, with a
        warning; a Thief reads any). A level the reader can't cast yet takes a check with the
        spellcasting ability against 10 + the spell's level; a failure uses the scroll up for
        nothing (None). Returns the notes and the warnings for the spell's card."""
        level = spell.cast_level or spell.level
        listed = build5e.on_spell_list(sheet, spell.ref)
        warnings: list[str] = []
        if not listed and mods5e.any_scroll(effects5e.sourced(sheet5e.passive_effects(sheet))):
            if level <= 1:
                return [], []
            mod = sheet5e.skill_bonus(sheet, "arcana")
        else:
            if not listed and not player.is_gm:
                raise GameError(
                    "{spell} is not on {name}'s spell list: the scroll is unintelligible",
                    spell=spell.name, name=character.name,
                )  # fmt: skip
            if not listed:
                warnings.append(L("{spell} is not on {name}'s spell list", spell=spell.name,
                                  name=character.name))  # fmt: skip
            if level <= max(0, inventory5e.highest_castable(sheet)):
                return [], warnings
            ability = sheet.spellcasting.ability
            mod = sheet5e.ability_mod(sheet, ability) if ability else 0
        face = int(_roll("1d20")["total"])
        dc = 10 + level
        line = L("d20 {face} {mod} = {total} against DC {dc}", face=face, mod=f"{mod:+d}",
                 total=face + mod, dc=dc)  # fmt: skip
        if face + mod >= dc:
            return [L("Scroll read: {check}", check=line)], warnings
        data = _copy_sheet(character.sheet)
        item = next((i for i in data["inventory"] if i["id"] == spell.item), None)
        if item is not None:
            _use_up(data, item)
            lost = f"{character.name} lost {item['name']}"
            await self._set_sheet(character, _rebuilt(data), lost)
        if self.capture is not None:
            self.capture.summary = f"{character.name} fails to read {spell.name}"
        title = L("{name} fails to read the scroll of {spell}", name=character.name,
                  spell=spell.name)  # fmt: skip
        await self._card(caster, title, [[L("Check"), line], ["", L("The scroll is lost.")]])
        return None

    def _use_innate(self, caster: MapObject, spell: Spell) -> list[str]:
        """One use of a spell a monster casts X per day (each token its own)."""
        if not spell.per_day:
            return []
        state = self._npc(caster)
        used = state["uses"].get(spell.id, 0) + 1
        state["uses"][spell.id] = used
        self._touch_object(caster, "props")
        caster.props = {**caster.props, "npc": state}
        if used > spell.per_day:
            return [L("{name}: no uses left ({max}/{reset})", name=spell.name,
                      max=spell.per_day, reset=L("day"))]  # fmt: skip
        return []

    def _spell_slots(self, caster: MapObject, sheet: Sheet, spell: Spell) -> list[int]:
        """Levels it can cast this spell at now: a monster's spell at will or with a use
        left at its own level, else the slots left (a cantrip: none needed)."""
        if spell.per_day is not None:
            level = spell.cast_level or spell.level
            left = not spell.per_day or self._npc(caster)["uses"].get(spell.id, 0) < spell.per_day
            return [level] if left else []
        if spell.item:
            # From an item (Cube of Force: Shield): its level, with the charges left.
            item = next((i for i in sheet.inventory if i.id == spell.item), None)
            free = item.charges.max - item.charges.used if item and item.charges else 0
            need = spell.item_charges
            return [spell.cast_level or spell.level] if not need or free >= need else []
        return self._free_slots(sheet, spell.level) if spell.level else [0]

    @staticmethod
    def _free_slots(sheet: Sheet, level: int) -> list[int]:
        """Slot levels it can cast a spell of this level with (Pact Magic included)."""
        out = {
            int(k)
            for k, v in sheet.spellcasting.slots.items()
            if int(k) >= level and v.used < v.max
        }
        pact = sheet.spellcasting.pact
        if pact and pact.level >= level and pact.used < pact.max:
            out.add(pact.level)
        return sorted(out)

    @staticmethod
    def _sheet_spell(sheet: Sheet, ref: str) -> Spell | None:
        """A spell of the sheet by reference, or the compendium's (Hunter's Mark)."""
        found = next((s for s in sheet.spells if ref in (s.ref, s.id)), None)
        if found is not None:
            return found
        entry = compendium.get("spell", ref)
        if entry is None:
            return None
        return Spell.model_validate({**entry["spell"], "id": entry["key"][:36], "ref": ref})

    def _of_type(self, obj: MapObject, types: list[str]) -> bool:
        """Whether a creature is of one of these types (none = any): its sheet says so."""
        if not types:
            return True
        sheet = self._sheet_for_token(obj)
        kind = (sheet.creature_type if sheet else "").lower()
        return any(t.lower() in kind for t in types)

    def _share_healing(
        self, targets: list[MapObject], total: int, up_to_half: bool
    ) -> dict[str, int]:
        """Hit points shared among creatures one at a time, each up to what it misses (up
        to half its maximum, with `up_to_half`): {token id: hit points}."""
        room: dict[str, int] = {}
        for t in targets:
            health, _ = self._health(t)
            top = health.max // 2 if up_to_half else health.max
            room[t.id] = max(0, top - health.current)
        out = dict.fromkeys(room, 0)
        while total > 0 and any(out[k] < room[k] for k in room):
            for k in room:
                if total > 0 and out[k] < room[k]:
                    out[k] += 1
                    total -= 1
        return out

    async def _recover(
        self, actor: MapObject, character: Any, use: sheet5e.Use, sheet: Sheet
    ) -> dict[str, Any]:
        """Spell slots back: Pact Magic slots (Magical Cunning), or spell slots whose levels
        add up to the formula, highest first, none above `max_level` (Arcane Recovery)."""
        amount = int(sheet5e.use_formula(use.formula, sheet, use.vars) or 0)
        data = _copy_sheet(character.sheet)
        if use.resource:
            # Sorcerous Restoration: uses of a resource back.
            res = next((r for r in data["resources"] if r.get("source") == use.resource), None)
            n = min(amount, res["used"]) if res else 0
            if res and n:
                res["used"] -= n
                await self._set_sheet(character, data, f"{character.name} recovered {res['name']}")
                effect = L("{n} {resource} back", n=n, resource=res["name"])
            else:
                effect = L("nothing to recover")
            return _simple_row(self, actor, "affected", effect=effect)
        casting = data["spellcasting"]
        back: list[int] = []
        if use.slots == "pact":
            pact = casting.get("pact")
            if pact:
                n = min(amount, pact["used"])
                pact["used"] -= n
                back = [pact["level"]] * n
        else:
            for lv in sorted((int(k) for k in casting["slots"]), reverse=True):
                slot = casting["slots"][str(lv)]
                while lv <= use.max_level and slot["used"] > 0 and lv <= amount:
                    slot["used"] -= 1
                    amount -= lv
                    back.append(lv)
        if back:
            await self._set_sheet(character, data, f"{character.name} recovered spell slots")
            levels = ", ".join(str(lv) for lv in back)
            effect = L("spell slots back: level {levels}", levels=levels)
        else:
            effect = L("no spent spell slots to recover")
        return _simple_row(self, actor, "affected", effect=effect)

    async def _cure(
        self, target: MapObject, types: list[str], title: str, limit: int = 0
    ) -> dict[str, Any]:
        """End these conditions on a creature, and the effects that give them (Lay on
        Hands: Poisoned); with a `limit`, only that many: the first ones of `types` it has
        (Lesser Restoration). One card row."""
        wanted = {t.lower() for t in types}
        if limit:
            has = set(target.props.get("statuses") or []) | effects5e.conditions(
                self._effects(target)
            )
            wanted = set([t.lower() for t in types if t.lower() in has][:limit])
        gone = [e.id for e in self._effects(target) if effects5e.conditions([e]) & wanted]
        if gone:
            await self._drop_effects({target.id: gone}, f"{title} on {target.props.get('name')}")
        target = self.objects[target.id]
        statuses = set(target.props.get("statuses") or [])
        cured = sorted(statuses & wanted)
        if cured:
            await self._set_props(
                {target.id: {"statuses": sorted(statuses - wanted) or None}},
                "combat.act",
                f"{title} on {target.props.get('name')}",
            )
        if not cured:
            return _simple_row(self, target, "affected", effect=L("nothing to cure"))
        names = ", ".join(status_name(c) for c in cured)
        effect = L("cured: {conditions}", conditions=names)
        return _simple_row(self, target, "affected", effect=effect)

    def _rolled_row(
        self, inline: list[dict[str, Any]], parts: list[tuple[str, str]], meta: Any = None
    ) -> dict:
        damage = []
        for i, (formula, damage_type) in enumerate(parts):
            result = _roll(formula)
            if i == 0:
                result = self._empower(result, meta)
            inline.append(result)
            damage.append(
                {"roll": len(inline) - 1, "formula": formula, "type": damage_type,
                 "total": int(result["total"])}
            )  # fmt: skip
        return {
            "token_id": None,
            "name": "",
            "monster": False,
            "outcome": "rolled",
            "damage": damage,
        }

    async def _spell_attacks(
        self,
        card: dict[str, Any],
        inline: list[dict[str, Any]],
        caster: MapObject | None,
        sheet: Sheet,
        spell: Any,
        damage: str,
        targets: list[MapObject],
        msg: p.CombatAct | None,
        made: list[dict[str, Any]],
        meta: Any = None,
    ) -> None:
        """One spell attack roll per target, as an attack: range, cover, conditions; the
        spell's effects on those it hits."""
        assert self.capture is not None
        feet = spell.range_ft
        attack = Attack(
            id=spell.id,
            name=spell.name,
            ability="none",
            to_hit=sheet5e.spell_attack(sheet) or 0,
            damage=damage,
            damage_type=spell.damage_type,
            add_modifier=False,
            extra_damage=[p_ for p_ in spell.extra_damage if not p_.vs],
            reach=5 if feet is not None and feet <= 5 else None,
            range_normal=feet if feet and feet > 5 else None,
            tags=["spell"],
        )
        info = self._spell_info(spell)
        mods = effects5e.sourced(self._modded(caster, sheet)) if caster else []
        potent = mods5e.potent(mods, mods5e.Roll("attack", **info))
        allies, threatened = self._allies_and_threats(caster) if caster else ([], False)
        empowered = [False]

        def roll(formula: str) -> dict[str, Any]:
            result = _roll(formula)
            if meta is not None and meta.empower and not empowered[0] and "d20" not in formula:
                # Empowered Spell: the first damage roll.
                result = self._empower(result, meta)
                empowered[0] = True
            inline.append(result)
            return result

        self.capture.fold = []
        reasons: list[str] = []
        warnings: list[str] = []
        covers = {t.id: t.cover for t in msg.targets} if msg else {}
        for target in targets:
            me = self._combatant(caster) if caster else self._combatant(target)
            ctx = resolve.Context(
                roll,
                self._cell(target),
                msg.mode if msg else "normal",
                self._cover(caster, target, covers.get(target.id, 0))
                if caster
                else covers.get(target.id, 0),
                self.option_or("crit_rule", "double"),
                "off",
                allies,
                threatened,
                spell=info,
            )
            me.sheet = sheet
            result = resolve.attack(me, attack, self._combatant(target), ctx)
            await self._use_up(caster, target, result.tags)
            broken = await self._break_effects(caster, "attack")
            reasons += [r for r in result.reasons if r not in reasons]
            warnings += [w for w in result.warnings if w not in warnings]
            row = self._attack_row(target, result, inline)
            row["tags"] = result.tags
            before = self._before(target)
            if result.damage and result.outcome != "rolled":
                await self._hurt(
                    target, row, [(d.total, d.type) for d in result.damage], False, result.critical
                )
            if result.hit and caster is not None:
                await self._thorns(caster, self.objects[target.id], result.tags, row)
                # Features used on a hit (Hurl Through Hell, Uncanny Dodge).
                options = self._hit_options(caster, self.objects[target.id], row)
                if options:
                    row["options"] = options
                    row["before"] = before
            elif result.outcome == "miss" and caster is not None and not potent:
                options = self._miss_options(caster, row)
                if options:
                    row["options"] = options
                    row["on_hit"] = [list(x) for x in result.hit_parts]
                    row["on_hit_effects"] = made
            if potent and damage and result.outcome in ("miss", "critical miss"):
                # Potent Cantrip: half the damage on a miss, nothing else.
                missed = _roll(damage)
                inline.append(missed)
                total = int(missed["total"])
                row["damage"] = [
                    {"roll": len(inline) - 1, "formula": damage, "type": spell.damage_type,
                     "total": total}
                ]  # fmt: skip
                row["notes"] = [*row.get("notes", []), L("{source}: half damage", source=potent)]
                await self._hurt(target, row, [(total, spell.damage_type)], True, False)
            if result.hit:
                for e in made:
                    effect = effects5e.Effect.model_validate(e)
                    await self._add_effect(effect, [self.objects[target.id]], caster)
                    row["added"] = sorted({*row.get("added", []), *effects5e.gives(effect)})
                    row["effect"] = effect.name
            _note_ended(row, broken)
            card["rows"].append(row)
        card["reasons"] = reasons
        card["warnings"] = [*card.get("warnings", []), *warnings]
        card["notes"] = [*card.get("notes", []), *self.capture.fold]
        self.capture.fold = None

    @staticmethod
    def _spell_info(spell: Any) -> dict[str, Any]:
        """`Roll` fields of a spell: its reference, level and school (from the compendium
        for spells saved before schools were kept)."""
        ref = spell.ref or spell.id
        school = spell.school
        if not school and ref:
            school = (compendium.get("spell", ref) or {}).get("school", "")
        types = {spell.damage_type, *(x.type for x in spell.extra_damage)} - {""}
        return {
            "spell": ref,
            "spell_level": spell.level,
            "school": school,
            "damage_types": frozenset(t.lower() for t in types),
        }

    def _levels(self, sheet: Sheet | None, slot: int | None = None) -> dict[str, int]:
        """What effect variables are read from: class levels, character level, spell slot."""
        if sheet is None:
            return {}
        out = sheet5e.class_levels(sheet)
        if slot is not None:
            out["slot"] = slot
        return out

    def _made(
        self,
        applies: list[sheet5e.Apply],
        to: str,
        source: MapObject | None,
        concentrating: bool,
        dc: int | None,
        levels: dict[str, int],
        choice: str | None = None,
    ) -> list[dict[str, Any]]:
        """The effects of a spell or a feature on `to` ("targets" or "self"), made from their
        definitions by `source`, ready to apply (as data, so a card can keep them). `choice`:
        what the user picked for effects that ask (Hex: an ability). With a spell slot in
        `levels`, the effects remember the spell's level (Dispel Magic)."""
        return [
            effects5e.instantiate(
                a.effect,
                source.id if source else None,
                concentrating,
                dc,
                effects5e.values_of(a.effect, levels),
                choice,
            )
            .model_copy(update={"spell_level": levels.get("slot")})
            .model_dump()
            for a in applies
            if a.to == to
        ]

    async def _give_effects(
        self,
        card: dict[str, Any],
        made: list[dict[str, Any]],
        targets: list[MapObject],
        source: MapObject | None,
    ) -> None:
        """Apply made effects to targets, one card row each."""
        for e in made:
            effect = effects5e.Effect.model_validate(e)
            changes = await self._add_effect(effect, targets, source, announce=False)
            if changes:
                # Aid: the new hit point maximums.
                notes = [L("{key}: {value}", key=k, value=v) for k, v in changes]
                card["notes"] = [*card.get("notes", []), *notes]
            for t in targets:
                card["rows"].append(
                    {"token_id": t.id, "name": t.props.get("name") or "Token",
                     "monster": self._is_monster(t), "outcome": "affected",
                     "effect": effect.name, "added": sorted(effects5e.gives(effect))}
                )  # fmt: skip

    def _flash(self, actor: MapObject, msg: p.CombatAct, area: Area | None) -> None:
        """Show an area to everyone on the page for a moment (not saved)."""
        if msg.point is None or area is None:
            return
        cell = self._cell(actor)
        shape = geometry.place(
            area.shape,
            area.size_ft,
            area.width_ft,
            msg.point.x,
            msg.point.y,
            msg.dir or 0.0,
            self._box(actor),
            cell,
        )
        for c in self._viewers(actor.page_id):
            c.send(
                {
                    "type": "combat.flash",
                    "page_id": actor.page_id,
                    "shape": {
                        "kind": shape.kind,
                        "x": shape.x,
                        "y": shape.y,
                        "size": shape.size,
                        "dir": shape.dir,
                        "width": shape.width,
                    },
                    "color": self.actor.color if self.actor else "#a27dff",
                }
            )

    def option_or(self, key: str, default: Any) -> Any:
        """An option that may still be in the planned list (then its default)."""
        try:
            return self.option(key)
        except KeyError:
            return default

    # --- Applying ----------------------------------------------------------------

    async def _hurt(
        self,
        target: MapObject,
        row: dict[str, Any],
        parts: list[tuple[int, str]],
        half: bool,
        critical: bool,
    ) -> None:
        """Damage parts to a target, with its defenses, concentration and death; fills the
        card row. With results applied by the GM (or by hand), only remembered on the row."""
        spell = self.capture.spell if self.capture else None
        if spell and parts:
            stops = mods5e.ward(
                effects5e.sourced(self._modded(target)), mods5e.Roll("damage", **spell)
            )
            if stops:
                parts = []
                row["notes"] = [*row.get("notes", []), L("{source}: no damage", source=stops)]
        parts = self._reduced(target, parts, row)
        if self.option_or("auto_apply", "auto") != "auto" and not row.get("applying"):
            row["pending_apply"] = {
                "parts": [list(x) for x in parts],
                "half": half,
                "crit": critical,
            }
            # What the target would take: its resistances and immunities count.
            health, defenses = self._health(target)
            preview = damage5e.apply_parts(health, parts, defenses, half, critical)
            row["proposed"] = preview.taken
            return
        health, defenses = self._health(target)
        before = self._before(target)
        out = damage5e.apply_parts(health, parts, defenses, half, critical)
        lethal = self.capture.lethal if self.capture else None
        if lethal and out.taken and out.health.current == 0 and "dead" not in out.added:
            # Disintegrate: dropped to 0, it dies (Death Ward still keeps it at 1).
            damage5e.kill(out, L("{source}: dies at 0 hit points", source=lethal))
        name = target.props.get("name") or "Token"
        await self._write_health(target, out, f'damage to "{name}"')
        if health.current > 0 and self._health(self.objects[target.id])[0].current == 0:
            await self._on_kill(target)
        row["taken"] = (row.get("taken") or 0) + out.taken
        lowers = self.capture.lowers_max if self.capture else None
        if lowers and out.taken and not half and target.id in self.objects:
            # Harm: the maximum drops by the damage taken, until the effect is removed.
            await self._add_effect(
                effects5e.Effect(name=f"{lowers} (max HP)"[:60], hp_max=str(-out.taken),
                                 duration="until removed"),
                [self.objects[target.id]],
                None,
            )  # fmt: skip
        row["notes"] = [
            *row.get("notes", []),
            *(n for n in out.notes if n not in row.get("notes", [])),
        ]
        row["added"] = sorted(set(row.get("added", [])) | out.added)
        self._row_health(target, row)
        dealer = self.objects.get(self.capture.dealer or "") if self.capture else None
        if out.taken:
            # Invisibility ends when its bearer deals damage, Charm Person when the charmer's
            # side hurts the charmed creature.
            _note_ended(row, await self._break_effects(dealer, "damage"))
            _note_ended(row, await self._break_effects(self.objects[target.id], "harmed", dealer))
            _note_ended(row, await self._break_effects(self.objects[target.id], "hurt"))
            if target.id in self.objects:
                # Dominate Person: the target repeats its save.
                for _, text in await self._fire_triggers(self.objects[target.id], "hurt"):
                    row["notes"] = [*row.get("notes", []), text]
        if out.taken and dealer is not None:
            known = {(o["id"], o.get("by")) for o in row.get("options") or []}
            new = [
                o
                for o in self._damaged_options(dealer, self.objects[target.id])
                if (o["id"], o["by"]) not in known
            ]
            if new:
                row["options"] = [*row.get("options", []), *new]
        wards = self._ward_options(self.objects[target.id]) if out.taken and spell else []
        if wards:
            # Shield against Magic Missile: the damage can still be given back.
            row["options"] = [*row.get("options", []), *wards]
            row.setdefault("before", before)
        was = bool(target.props.get("concentrating"))
        await self._concentration_save(self.objects[target.id], out.taken)
        if was:
            row["conc"] = "kept" if self.objects[target.id].props.get("concentrating") else "lost"

    def _reduced(
        self, target: MapObject, parts: list[tuple[int, str]], row: dict[str, Any]
    ) -> list[tuple[int, str]]:
        """Damage parts after the target's reductions (Resistance: 1d4 off damage of the
        chosen type, once per turn), noted on the row."""
        if not parts:
            return parts
        out = [[amount, type_] for amount, type_ in parts]
        spent = self._spent_once(target)
        used: list[str] = []
        for name, m in effects5e.sourced(self._modded(target)):
            if m.kind != "reduce" or m.against or (m.once and (name in spent or name in used)):
                continue
            types = {t.lower() for t in m.types}
            part = next(
                (x for x in out if x[0] > 0 and (not types or (x[1] or "").lower() in types)),
                None,
            )
            if part is None:
                continue
            cut = min(part[0], max(0, m.value + (int(_roll(m.dice)["total"]) if m.dice else 0)))
            part[0] -= cut
            row["notes"] = [*row.get("notes", []), L("−{n} damage: {source}", n=cut, source=name)]
            if m.once:
                used.append(name)
        self._mark_once(target, used)
        return [(amount, type_) for amount, type_ in out]

    async def _use_up(self, attacker: MapObject | None, target: MapObject, tags: list[str]) -> None:
        """End the effects whose `spent` modifier this attack roll used: the attacker's
        (Vicious Mockery's Disadvantage) and the target's against it (Guiding Bolt)."""
        roll = mods5e.Roll("attack", attack=frozenset(tags))
        ended: dict[str, list[str]] = {}
        for obj, against in ((attacker, False), (target, True)):
            other = target if obj is attacker else attacker
            for e in self._effects(obj):
                # Filters on who gave the effect (Vex: only the attacker that vexed it).
                mods = effects5e.toward([e], other.id if other else None)
                if any(m.spent and m.against == against and m.filter.matches(roll) for _, m in mods):
                    ended.setdefault(obj.id, []).append(e.id)  # type: ignore[union-attr]
        if ended:
            await self._drop_effects(ended, "effects used up")

    async def _thorns(
        self, attacker: MapObject, target: MapObject, tags: list[str], row: dict[str, Any]
    ) -> None:
        """An attack roll hit a creature with "thorns" modifiers (Fire Shield): the attacker
        takes their damage, if the attack matches their filter (melee, from within 5 feet)."""
        if attacker.id not in self.objects or target.id not in self.objects:
            return
        roll = mods5e.Roll(
            "attack", attack=frozenset(tags), near=self._within_5ft(attacker, target)
        )
        for source, m in effects5e.sourced(self._modded(target)):
            if m.kind != "thorns" or not m.filter.matches(roll):
                continue
            attacker = self.objects[attacker.id]
            total = max(0, m.value + (int(_roll(m.dice)["total"]) if m.dice else 0))
            type_ = m.types[0].lower() if m.types else None
            health, defenses = self._health(attacker)
            out = damage5e.apply(health, "damage", total, type_, defenses)
            name = attacker.props.get("name") or "Token"
            await self._write_health(attacker, out, f'{source} on "{name}"')
            await self._concentration_save(self.objects[attacker.id], out.taken)
            row["notes"] = [
                *row.get("notes", []),
                L("{source}: {name} takes {n} {type} damage", source=source, name=name,
                  n=out.taken, type=damage_name(type_ or "")),
            ]  # fmt: skip

    def _ward_options(self, target: MapObject) -> list[dict[str, Any]]:
        """Spells with `on` "hit_by" whose effects on the caster stop the damage of the spell
        being dealt (Shield against Magic Missile), with the reaction free and slots left."""
        spell = self.capture.spell if self.capture else None
        sheet = self._sheet_for_token(target)
        if not spell or sheet is None or not self._can_react(target) or self._cant(target, "cast"):
            return []
        roll = mods5e.Roll("damage", **spell)
        out = []
        for sp in sheet.spells:
            if sp.on != "hit_by" or not sp.prepared:
                continue
            mods = [m for a in sp.effects if a.to == "self" for m in a.effect.modifiers]
            if not any(m.kind == "ward" and m.filter.matches(roll) for m in mods):
                continue
            out += self._spell_reactions(target, sheet, sp, "hit_by", ward=True)
        return out

    async def _on_kill(self, target: MapObject) -> None:
        """An enemy dropped to 0 hit points: triggers "kill" of whoever dealt the damage
        (Dark One's Blessing: temporary hit points)."""
        dealer = self.objects.get(self.capture.dealer or "") if self.capture else None
        if dealer is None or dealer.id == target.id:
            return
        if self.disposition(dealer) == self.disposition(target):
            return
        for e in self._modded(dealer):
            for tr in e.triggers:
                if tr.on != "kill" or not tr.temp:
                    continue
                result = _roll(tr.temp)
                amount = max(1, int(result["total"]))
                health, defenses = self._health(dealer)
                out = damage5e.apply(health, "temp", amount, None, defenses)
                await self._write_health(dealer, out, f"{e.name} on {dealer.props.get('name')}")
                fields = [[L("Temporary hit points"), str(amount)]]
                await self._card(dealer, e.name, fields)

    # --- GM control ------------------------------------------------------------------

    async def on_combat_apply_row(self, conn: Connection, msg: p.CombatApplyRow) -> None:
        """Apply a result that waits on a card: the GM ("after the GM confirms"), or anyone
        who controls the target ("by hand")."""
        player = conn.player
        assert player is not None
        row = await self._load_card(msg.card_id)
        roll = dict(row.roll or {})
        card = dict(roll["card"])
        rows = [dict(r) for r in card["rows"]]
        targets = [
            r for r in rows if r.get("pending_apply") and (msg.target_id in (None, r["token_id"]))
        ]
        if not targets:
            raise GameError("nothing waits to be applied on this card")
        manual = self.option_or("auto_apply", "auto") == "manual"
        for r in targets:
            obj = self.objects.get(r["token_id"] or "")
            if not (player.is_gm or (manual and obj and permissions.controls(player, obj))):
                raise GameError("only the GM applies these results")
        async with self._action("combat.apply_row", f"applied {card['action']}", True) as cap:
            cap.card_ids.append(row.id)
            cap.fold = []
            cap.dealer = card.get("actor_id")
            cap.spell = card.get("spell")
            cap.lethal = card.get("lethal")
            cap.lowers_max = card.get("lowers_max")
            for r in targets:
                obj = self.objects.get(r["token_id"] or "")
                pending = r.pop("pending_apply")
                r.pop("proposed", None)
                if obj is None:
                    continue
                r["applying"] = True
                parts = [(int(a), str(t)) for a, t in pending["parts"]]
                await self._hurt(obj, r, parts, pending["half"], pending["crit"])
                r.pop("applying", None)
            notes, cap.fold = cap.fold, None
            seq = self.seq + 1
        card["rows"] = rows
        card["notes"] = [*card.get("notes", []), *notes]
        if self.seq == seq:
            card["seqs"] = [*card.get("seqs", []), seq]
        roll["card"] = card
        await self._save_card(row, roll)

    async def on_combat_override(self, conn: Connection, msg: p.CombatOverride) -> None:
        """GM: change what a card did to a target: the damage taken, or hit / miss. The change
        is one more step of the card (its Undo takes everything back)."""
        self._require_gm(conn)
        row = await self._load_card(msg.card_id)
        roll = dict(row.roll or {})
        card = dict(roll["card"])
        rows = [dict(r) for r in card["rows"]]
        r = next((x for x in rows if x.get("token_id") == msg.target_id), None)
        target = self.objects.get(msg.target_id)
        if r is None or target is None:
            raise GameError("this target is not on the card")
        name = target.props.get("name") or "Token"
        async with self._action(
            "combat.override", f"GM changed {card['action']} on {name}", True
        ) as cap:
            cap.card_ids.append(row.id)
            cap.fold = []
            if msg.flip:
                hit = r.get("outcome") in ("hit", "critical hit")
                if hit:
                    await self._take_back(target, r)
                    r["outcome"] = "miss"
                else:
                    attacker = self.objects.get(card.get("actor_id") or "")
                    sheet = self._sheet_for_token(attacker)
                    attack = next(
                        (
                            a
                            for a in (sheet.attacks if sheet else [])
                            if a.name == (r.get("attack") or card["action"])
                        ),
                        None,
                    )
                    if attack is None and not r.get("on_hit"):
                        raise GameError("the attack is no longer on the sheet")
                    tsheet = self._sheet_for_token(target)
                    # The parts the attack roll found (Sneak Attack and other riders included),
                    # or the weapon's own for older cards.
                    on_hit = [tuple(x) for x in r.pop("on_hit", []) or []]
                    if not on_hit and attack is not None:
                        on_hit = sheet5e.damage_parts(
                            sheet,
                            attack,
                            (tsheet.creature_type if tsheet else "").lower(),
                            int(r.get("natural") or 0),
                        )
                    once = list(r.pop("on_hit_once", []) or [])
                    if attacker is not None and once:
                        spent = set(self._spent_once(attacker))
                        if spent & set(once):
                            # Sneak Attack already dealt this turn: the weapon alone.
                            on_hit = on_hit[: len(on_hit) - len(once)]
                            once = []
                        else:
                            self._mark_once(attacker, once)
                    parts = resolve.roll_parts(
                        on_hit,  # type: ignore[arg-type]
                        False,
                        "double",
                        _roll,  # type: ignore[arg-type]
                    )
                    start = len(roll.get("inline") or [])
                    roll["inline"] = [*(roll.get("inline") or []), *(d.roll for d in parts)]
                    r["damage"] = [
                        {"roll": start + i, "formula": d.formula, "type": d.type, "total": d.total}
                        for i, d in enumerate(parts)
                    ]
                    # Whose dice they are: a Cunning Strike gives some up.
                    for line, source in zip(
                        r["damage"][len(r["damage"]) - len(once) :], once, strict=False
                    ):
                        line["source"] = source
                    r["outcome"] = "hit"
                    r.pop("options", None)  # those of a miss
                    before = self._before(target)
                    await self._hurt(target, r, [(d.total, d.type) for d in parts], False, False)
                    if attacker is not None and sheet is not None and attack is not None:
                        if attack.effects:
                            await self._attack_effects(
                                attacker, sheet, attack, self.objects[target.id], r
                            )
                    if attacker is not None:
                        # The same reactions and features as after a hit from the dice (Shield).
                        options = self._hit_options(attacker, self.objects[target.id], r)
                        if options:
                            r["options"] = [*options, *r.get("options", [])]
                            r["before"] = before
            elif msg.damage is not None:
                taken = int(r.get("taken") or 0)
                delta = msg.damage - taken
                health, _ = self._health(target)
                kind = "damage" if delta > 0 else "healing"
                out = damage5e.apply(health, kind, abs(delta))
                if delta:
                    await self._write_health(target, out, f"GM changed the damage to {name}")
                r["taken"] = msg.damage
                self._row_health(self.objects[target.id], r)
            r["notes"] = [*r.get("notes", []), L("changed by the GM")]
            notes, cap.fold = cap.fold, None
            seq = self.seq + 1
        card["rows"] = rows
        card["notes"] = [*card.get("notes", []), *notes]
        if self.seq == seq:
            card["seqs"] = [*card.get("seqs", []), seq]
        roll["card"] = card
        await self._save_card(row, roll)

    async def _take_back(self, target: MapObject, row: dict[str, Any]) -> None:
        """Undo a row's damage by hand: heal what it took and lift what it added."""
        taken = int(row.get("taken") or 0)
        if taken:
            health, _ = self._health(target)
            out = damage5e.apply(health, "healing", taken)
            out.removed |= set(row.get("added") or [])
            await self._write_health(target, out, "damage taken back")
        row["taken"], row["added"] = 0, []
        row["damage"] = []
        self._row_health(self.objects[target.id], row)

    def _row_health(self, target: MapObject, row: dict[str, Any]) -> None:
        health, _ = self._health(self.objects[target.id])
        row["hp"] = {"current": health.current, "max": health.max, "temp": health.temp}
        row["state"] = damage5e.bloodied_state(health.current, health.max)

    async def _spend(
        self, actor: MapObject, cost: str, sheet: Sheet, attack: Attack | None = None
    ) -> None:
        """Mark the action, bonus action or reaction of the actor as used, if it is in the
        tracker during combat. The first attack of the Attack action spends the action, the
        others (Extra Attack) are free; spending twice is recorded as `<what>_extra`, never
        refused (more than `granted_<what>`, from Action Surge, shows as too many)."""
        assert self.game is not None
        if cost in ("legendary", "other", "free") or self.game.settings.get("round", 0) < 1:
            return
        order = [dict(e) for e in self.game.turn_order]
        entry = next((e for e in order if e.get("object_id") == actor.id), None)
        if entry is None:
            return
        used = dict(entry.get("used") or {})
        before = dict(used)
        if cost == "action":
            if attack is not None:
                # Every `extra_attack` attacks are one Attack action; a monster's attacks made
                # one by one ("Scimitar and Pistol in any combination") are its Multiattack.
                attacks = int(entry.get("attacks") or 0) + 1
                entry["attacks"] = attacks
                per_action = max(sheet.extra_attack, sum(s.count for s in sheet.multiattack))
                new_action = (attacks - 1) % max(1, per_action) == 0
            else:
                new_action = True
            if new_action:
                if used.get("action"):
                    used["action_extra"] = int(used.get("action_extra") or 0) + 1
                used["action"] = True
        else:
            key = "bonus_action" if cost == "bonus" else cost
            if used.get(key):
                used[f"{key}_extra"] = int(used.get(f"{key}_extra") or 0) + 1
            used[key] = True
        key = "bonus_action" if cost == "bonus" else cost
        extra = int(used.get(f"{key}_extra") or 0)
        granted = int(used.get(f"granted_{key}") or 0)
        if extra > int(before.get(f"{key}_extra") or 0) and extra > granted:
            refused, warning = _TWICE.get(key, _TWICE["reaction"])
            if self._strict("action_limit"):
                raise GameError(refused, name=entry.get("name") or "")
            self.capture.over.append(L(warning))
        entry["used"] = used
        await self._save_turns("turn.use", "", order)

    # --- Cards -------------------------------------------------------------------

    def _attack_row(
        self, target: MapObject, result: resolve.AttackResult, inline: list[dict[str, Any]]
    ) -> dict[str, Any]:
        return {
            "token_id": target.id,
            "name": target.props.get("name") or "Token",
            "monster": self._is_monster(target),
            "outcome": result.outcome,
            "d20": _index(inline, result.roll),
            "total": result.total,
            "natural": result.natural,
            "ac": result.ac,
            "damage": [
                {
                    "roll": _index(inline, d.roll),
                    "formula": d.formula,
                    "type": d.type,
                    "total": d.total,
                    **({"source": d.source} if d.source else {}),
                }
                for d in result.damage
            ],
            "distance": result.distance_ft,
            **(
                {"plain": [list(x) for x in result.hit_parts], "crit_on": result.crit_on,
                 "auto_crit": result.auto_crit}
                if result.critical
                else {}
            ),
        }  # fmt: skip

    def _untargeted_row(self, sheet: Sheet, attack: Attack, roll: resolve.Roller) -> dict[str, Any]:
        test = rolls5e.d20_test("attack")
        bonus = sheet5e.attack_bonus(sheet, attack) + rolls5e.exhaustion_penalty(sheet.exhaustion)
        d20 = roll(test.formula(bonus))
        natural = rolls5e.natural(d20)
        crit = natural is not None and natural >= sheet.crit_range
        damage = resolve.roll_parts(
            sheet5e.damage_parts(sheet, attack, None, natural or 0, test.mode),
            crit,
            self.option_or("crit_rule", "double"),
            roll,
        )
        return {
            "token_id": None,
            "name": "",
            "monster": False,
            "outcome": "critical hit" if crit else "critical miss" if natural == 1 else "rolled",
            "d20": None,
            "total": int(d20["total"]),
            "natural": natural,
            "damage": [{"formula": d.formula, "type": d.type, "total": d.total} for d in damage],
        }

    def _new_card(
        self,
        player: Player,
        actor: MapObject,
        kind: str,
        action: str,
        rows: list[dict[str, Any]],
        hidden: bool,
    ) -> dict[str, Any]:
        assert self.game is not None
        order = self.game.turn_order
        round_ = self.game.settings.get("round", 0)
        return {
            "v": 1,
            "kind": kind,
            "author_id": player.id,
            "actor_id": actor.id,
            "actor_name": actor.props.get("name") or "Token",
            "actor_monster": self._is_monster(actor),
            "action": action,
            "hidden": hidden,
            "seqs": [],
            "undone_seqs": [],
            "turn": {"round": round_, "entry": order[0]["id"]} if round_ and order else None,
            "rows": rows,
        }

    async def _post_card(
        self,
        player: Player,
        speaker: str,
        card: dict[str, Any],
        inline: list[dict[str, Any]],
        hidden: bool,
    ) -> None:
        if self.capture.over:
            card["warnings"] = [*card.get("warnings", []), *self.capture.over]
            self.capture.over = []
        # Index of every roll in `inline`, for the rows that point at them.
        await self._post_chat(
            player, speaker, "", {"main": None, "inline": inline, "card": card}, gm_only=hidden
        )

    async def _load_card(self, card_id: int) -> ChatMessage:
        async with session_scope() as s:
            row = await s.get(ChatMessage, card_id)
        if row is None or row.game_id != self.game_id or not (row.roll or {}).get("card"):
            raise GameError("card not found")
        return row

    async def _save_card(self, row: ChatMessage, roll: dict[str, Any]) -> None:
        """Change a card and send it again to everyone who sees it (`chat.update`)."""
        roll = freeze(roll)
        async with session_scope() as s:
            await s.execute(
                update(ChatMessage)
                .where(ChatMessage.id == row.id)
                .values(roll=roll, updated_seq=self.seq)
            )
        row.roll = roll
        self._send_chat(row, "chat.update")

    def _may_change_card(self, player: Player, card: dict[str, Any]) -> bool:
        """The GM always; the author while the turn of the card is still going on."""
        if player.is_gm:
            return True
        if card.get("author_id") != player.id:
            return False
        turn = card.get("turn")
        if not turn or self.game is None:
            return True
        order = self.game.turn_order
        return (
            self.game.settings.get("round", 0) == turn["round"]
            and bool(order)
            and order[0]["id"] == turn["entry"]
        )

    async def _mark_cards(self, data: dict[str, Any], seq: int, undone_by: str | None) -> None:
        """An action event was undone (or redone): its cards show it."""
        for card_id in data.get("card_ids", []):
            try:
                row = await self._load_card(card_id)
            except GameError:
                continue
            roll = dict(row.roll or {})
            card = dict(roll["card"])
            undone = [s for s in card.get("undone_seqs", []) if s != seq]
            if undone_by is not None:
                undone.append(seq)
            card["undone_seqs"] = undone
            seqs = card.get("seqs", [])
            card["undone_by"] = undone_by if seqs and seqs[0] in undone else None
            roll["card"] = card
            await self._save_card(row, roll)

    async def on_combat_redo(self, conn: Connection, msg: p.CombatRedo) -> None:
        player = conn.player
        assert player is not None
        row = await self._load_card(msg.card_id)
        card = row.roll["card"]
        if not self._may_change_card(player, card):
            raise GameError("only the GM or the author can redo this action")
        seqs = [s for s in card.get("seqs", []) if s in card.get("undone_seqs", [])]
        if not seqs:
            raise GameError("nothing to redo")
        await self._replay(seqs, "before", f"redid: {card['action']}", None)

    async def _replay(self, seqs: list[int], frm: str, summary: str, undone_by: str | None) -> None:
        """Undo (frm="after", newest first) or redo (frm="before", oldest first) events of
        actions as one new event."""
        async with session_scope() as s:
            events = list(
                await s.scalars(
                    select(Event).where(Event.game_id == self.game_id, Event.seq.in_(seqs))
                )
            )
        events.sort(key=lambda e: e.seq, reverse=frm == "after")
        steps = [e for e in events if "action" in e.data]
        if not steps:
            raise GameError("this action cannot be undone")
        async with self._action("combat.undo" if frm == "after" else "combat.redo", summary):
            for e in steps:
                await self._merge_action(e.data["action"], frm)
        new_seq = self.seq
        for e in steps:
            await self._mark_reverted(e.seq, new_seq if frm == "after" else None)
            await self._mark_cards(e.data["action"], e.seq, undone_by)
        for stacks in (self.undo, self.redo):
            for pid, st in stacks.items():
                if any(step["seq"] in seqs for step in st):
                    st[:] = [step for step in st if step["seq"] not in seqs]
                    self._send_undo_state(pid)

    async def _undo_card(self, player: Player, card_id: int) -> None:
        row = await self._load_card(card_id)
        card = row.roll["card"]
        if not self._may_change_card(player, card):
            raise GameError("only the GM, or the author during that turn, can undo this action")
        seqs = [s for s in card.get("seqs", []) if s not in card.get("undone_seqs", [])]
        if not seqs:
            raise GameError("this action was already undone")
        await self._replay(seqs, "after", f"undid: {card['action']}", player.name)

    # --- Extra damage ------------------------------------------------------------

    async def on_combat_add_damage(self, conn: Connection, msg: p.CombatAddDamage) -> None:
        player = conn.player
        assert player is not None
        row = await self._load_card(msg.card_id)
        roll = dict(row.roll or {})
        card = dict(roll["card"])
        if not self._may_change_card(player, card):
            raise GameError("only the GM or the author can add damage to this card")
        self._check_live(card)
        rows = [dict(r) for r in card["rows"]]
        target_row = next((r for r in rows if r.get("token_id") == msg.target_id), None)
        target = self.objects.get(msg.target_id)
        if target_row is None or target is None:
            raise GameError("this target is not on the card")
        if target_row.get("outcome") not in ("hit", "critical hit"):
            raise GameError("extra damage goes on a hit")
        crit = target_row["outcome"] == "critical hit"
        rule = self.option_or("crit_rule", "double")
        formula = rolls5e.critical(msg.formula, rule) if crit else msg.formula
        result = _roll(formula)
        inline = [*(roll.get("inline") or []), result]
        damage_type = (msg.damage_type or "").lower()
        summary = f"{card['actor_name']}: +{formula} on {target_row['name']}"
        async with self._action("combat.add_damage", summary, undoable=True) as cap:
            cap.card_ids.append(row.id)
            cap.fold = []
            await self._hurt(target, target_row, [(int(result["total"]), damage_type)], False, crit)
            notes, cap.fold = cap.fold, None
            seq = self.seq + 1
        target_row["damage"] = [
            *target_row.get("damage", []),
            {
                "roll": len(inline) - 1,
                "formula": formula,
                "type": damage_type,
                "total": int(result["total"]),
                "extra": True,
                "seq": seq,
            },
        ]
        card["notes"] = [*card.get("notes", []), *notes]
        card["rows"] = rows
        if self.seq == seq:
            card["seqs"] = [*card.get("seqs", []), seq]
        roll["inline"], roll["card"] = inline, card
        await self._save_card(row, roll)


# Reactions of other creatures offered on an enemy's hit.
NEAR_HIT = ("hit_near", "attacked_near", "ally_hit")


def _melee(sheet: Sheet) -> list[Attack]:
    """The sheet's melee attacks, for opportunity attacks."""
    return [a for a in sheet.attacks if a.kind == "attack" and a.melee]


STANDARD = {
    "dash": L("Dash"),
    "disengage": L("Disengage"),
    "dodge": L("Dodge"),
    "help": L("Help"),
    "stand_up": L("Stand up"),
    "grapple": L("Grapple"),
    "shove": L("Shove"),
    "escape": L("Escape"),
    "hide": L("Hide"),
    "search": L("Search"),
    "study": L("Study"),
    "influence": L("Influence"),
    "utilize": L("Utilize"),
    "magic": L("Magic"),
    "other": L("Other action"),
}
HIDE_DC = 15
# The skills of the SRD 5.2 actions that are a check (the first one by default).
CHECK_ACTIONS = {
    "search": ("perception", "insight", "medicine", "survival"),
    "study": ("investigation", "arcana", "history", "nature", "religion"),
    "influence": ("persuasion", "deception", "intimidation", "performance", "animal_handling"),
}


# Extended Spell: Advantage on saves to keep concentrating, while concentrating.
EXTENDED = effects5e.EffectDef(
    name="Extended Spell",
    rounds=None,
    concentration=True,
    modifiers=[
        mods5e.Modifier(
            kind="advantage",
            filter=mods5e.Filter(rolls=["save"], abilities=["con"], concentration=True),
        )
    ],
)


def _longer(made: list[dict[str, Any]], times: int) -> list[dict[str, Any]]:
    """Effects that last `times` as long (Extended Spell)."""
    out = []
    for e in made:
        ending = e.get("ending")
        if ending and ending.get("rounds"):
            e = {**e, "ending": {**ending, "rounds": min(1000, ending["rounds"] * times)}}
        out.append(e)
    return out


def _note_ended(row: dict[str, Any], names: list[str]) -> None:
    """Effects that just ended (Invisibility after an attack), noted on a card row."""
    if names:
        row["notes"] = [*row.get("notes", []), *(L("{effect} ends", effect=n) for n in names)]


def _base(name: str) -> str:
    """An effect's name without what was chosen for it ("Hex (WIS)" -> "Hex")."""
    return name.split(" (")[0]


def _attack_text(card: dict[str, Any], sheet: Sheet, attack: Attack) -> None:
    """The attack's notes on its card: a stat block's text (a compendium monster) stays in
    the details; the notes someone wrote (a homebrew attack) show under the damage."""
    if attack.notes:
        card["text" if sheet.source else "note"] = attack.notes


def _simple_row(server: Any, target: MapObject, outcome: str, **extra: Any) -> dict[str, Any]:
    return {
        "token_id": target.id,
        "name": target.props.get("name") or "Token",
        "monster": server._is_monster(target),
        "outcome": outcome,
        **extra,
    }


def _rebuilt(data: dict[str, Any]) -> dict[str, Any]:
    """A stored sheet normalized again after its inventory changed (an item used up or
    destroyed takes its spells and attacks with it)."""
    return build5e.normalize(Sheet.model_validate(data)).model_dump()


def _use_up(data: dict[str, Any], item: dict[str, Any]) -> None:
    """One of a stack used up (a potion, a scroll); the last one leaves the inventory."""
    item["qty"] -= 1
    if item["qty"] <= 0:
        data["inventory"] = [i for i in data["inventory"] if i["id"] != item["id"]]


def _own_casting(sheet: Sheet, spell: Spell) -> Sheet:
    """The sheet a feat's spell is cast with (Magic Initiate): the feat's spellcasting
    ability."""
    ability = getattr(spell, "casting_ability", None)
    if not ability or getattr(spell, "item", ""):
        return sheet
    own = sheet.spellcasting.model_copy(update={"ability": ability, "dc": None, "attack": None})
    return sheet.model_copy(update={"spellcasting": own})


def _item_casting(sheet: Sheet, spell: Spell) -> sheet5e.Spellcasting:
    """The spellcasting a spell cast from an item uses: the item's DC and attack bonus, else
    the wielder's, else 8 + Proficiency Bonus and the Proficiency Bonus."""
    pb = sheet5e.proficiency(sheet)
    dc = spell.item_dc or sheet5e.spell_dc(sheet) or 8 + pb
    attack = spell.item_attack
    if attack is None:
        attack = sheet5e.spell_attack(sheet)
    return sheet.spellcasting.model_copy(
        update={"dc": dc, "attack": pb if attack is None else attack}
    )


def _use_dc(use: sheet5e.Use, sheet: Sheet, attack_ability: str | None = None) -> int:
    """The save DC of a feature: written, or 8 + proficiency + its ability's modifier (the
    ability of the attack it is used on, for "attack": Topple)."""
    if use.dc is not None:
        return use.dc
    ability = attack_ability if use.dc_ability == "attack" else use.dc_ability
    if ability in ("str", "dex", "con", "int", "wis", "cha", "spell"):
        return 8 + sheet5e.proficiency(sheet) + sheet5e.ability_mod(sheet, ability)
    return 10


def _copy_sheet(sheet: dict[str, Any] | None) -> dict[str, Any]:
    import json

    return json.loads(json.dumps(sheet))


def _bare_card(player: Player, name: str, action: str) -> dict[str, Any]:
    """Card of a spell cast from a sheet with no token on the map."""
    return {
        "v": 1,
        "kind": "spell",
        "author_id": player.id,
        "actor_id": None,
        "actor_name": name,
        "actor_monster": False,
        "action": action,
        "hidden": False,
        "seqs": [],
        "undone_seqs": [],
        "turn": None,
        "rows": [],
    }


def _index(inline: list[dict[str, Any]], roll: dict[str, Any]) -> int | None:
    for i, r in enumerate(inline):
        if r is roll:
            return i
    return None
