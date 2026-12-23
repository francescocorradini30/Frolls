"""GameServer handlers: combat, effects, conditions, concentration, spells, turn order."""

from __future__ import annotations

import dataclasses
import uuid
from typing import Any

from sqlalchemy import update

from app.dice import roll as dice_roll
from app.game import chat, permissions
from app.game import protocol as p
from app.game.server.base import (
    Connection,
    GameError,
    ServerBase,
    _turn_value,
)
from app.game.server.capture import captured
from app.i18n import Feet, L, damage_name, join, status_name
from app.models import (
    Game,
    MapObject,
    Player,
)
from app.rules5e import conditions as cond5e
from app.rules5e import damage as damage5e
from app.rules5e import effects as effects5e
from app.rules5e import geometry
from app.rules5e import modifiers as mods5e
from app.rules5e import rolls as rolls5e
from app.rules5e import sheet as sheet5e
from app.rules5e.data import ABILITY_NAMES, SKILLS
from app.rules5e.modifiers import Roll
from app.rules5e.sheet import Sheet

# What a spell's `Roll` fields are, out of a card's `spell` (saves against a spell).
SPELL_FIELDS = ("spell", "spell_level", "school")


class CombatMixin(ServerBase):
    # --- Combat: initiative, turns, action economy, movement -------------------

    def _turn_key(self, entry: dict[str, Any]) -> tuple[float, str, int]:
        """Sort key: initiative, then (side initiative) the side, then Dexterity score for
        ties (the GM can reorder by hand)."""
        obj = self.objects.get(entry.get("object_id") or "")
        sheet = self._sheet_for_token(obj)
        sides = self.option_or("initiative_mode", "grouped") == "sides"
        side = (entry.get("side") or "") if sides else ""
        return _turn_value(entry["value"]), side, sheet.abilities.dex if sheet else 0

    @captured("combat.initiative", "rolled initiative")
    async def on_combat_initiative(self, conn: Connection, msg: p.CombatInitiative) -> None:
        """GM: roll initiative for the given tokens, add them to the tracker and sort it."""
        player = self._require_gm(conn)
        assert self.game is not None
        tokens = [
            o for o in (self.objects.get(i) for i in msg.token_ids) if o and o.kind == "token"
        ]
        if not tokens:
            raise GameError("select some tokens first")
        # Monsters of the same kind can share one roll.
        groups: dict[str, list[MapObject]] = {}
        for t in tokens:
            same = t.props.get("represents") if msg.group and self._is_monster(t) else None
            groups.setdefault(same or t.id, []).append(t)
        rolls: list[dict[str, Any]] = []
        rows: list[list[str]] = []
        order = [dict(e) for e in self.game.turn_order]
        for members in groups.values():
            first = members[0]
            sheet = self._sheet_for_token(first)
            conditions = frozenset(first.props.get("statuses") or [])
            test = rolls5e.d20_test("initiative", "normal", None, conditions)
            bonus = sheet5e.initiative(sheet) if sheet else 0
            result = chat.roll_to_dict(dice_roll(test.formula(bonus)))
            rolls.append(result)
            names = ", ".join(t.props.get("name") or "Token" for t in members)
            rows.append([names, f"[[#{len(rolls) - 1}]]"])
            for t in members:
                await self._on_initiative(t)
                entry = next((e for e in order if e.get("object_id") == t.id), None)
                if entry is None:
                    entry = {
                        "id": str(uuid.uuid4()),
                        "object_id": t.id,
                        "name": t.props.get("name") or "Token",
                    }
                    order.append(entry)
                entry["value"] = str(int(result["total"]))
        order.sort(key=self._turn_key, reverse=True)
        first_round = self.game.settings.get("round", 0) == 0
        if first_round and order:
            order[0] = {**order[0], "used": {}, "moved": 0}
        await self._save_turns(
            msg.type, "rolled initiative", order, max(1, self.game.settings.get("round", 0))
        )
        template = {"name": "default", "title": L("Initiative"), "fields": rows}
        await self._post_chat(
            player,
            player.name,
            "",
            {"main": None, "inline": rolls, "template": template},
            gm_only=True,
        )
        if first_round and order:
            await self._on_turn_start(order[0])

    async def _on_turn_start(self, entry: dict[str, Any]) -> None:
        """Start of a combatant's turn: effects timed on it end; a dying character rolls a
        death save."""
        await self._tick_effects(entry, "start")
        obj = self.objects.get(entry.get("object_id") or "")
        if obj is not None:
            await self._npc_turn_start(obj)
            await self._lapse_ready(obj)
            await self._zone_drift(obj)
            await self._zone_turn(obj, "turn_start")
            await self._zone_source_turn(obj, "source_turn_start")
        pc = self._linked_pc(obj) if obj else None
        if pc is None or pc.sheet is None:
            return
        hp, saves = pc.sheet["hp"], pc.sheet["death_saves"]
        dead = "dead" in (obj.props.get("statuses") or []) if obj else False
        if hp["current"] == 0 and not dead and saves["successes"] < 3:
            fields = [[L("Death save"), L("[Roll death save](!deathsave {id})", id=pc.id)]]
            template = {
                "name": "default",
                "title": L("{name} is dying", name=pc.name),
                "fields": fields,
            }
            owner = self.players.get(pc.player_id or "") or next(iter(self.players.values()))
            await self._post_chat(
                owner, pc.name, "", {"main": None, "inline": [], "template": template}
            )

    async def _on_turn_end(self, entry: dict[str, Any], turn: str | None = None) -> None:
        """End of a combatant's turn: effects timed on it end, repeated saves, zones it ends
        its turn in; what it did since its last turn starts again from nothing. `turn`: the
        turn that ends ("round:entry")."""
        await self._tick_effects(entry, "end")
        assert self.game is not None
        obj = self.objects.get(entry.get("object_id") or "")
        if obj is not None:
            await self._zone_turn(obj, "turn_end", turn)
            await self._zone_source_turn(self.objects.get(obj.id) or obj, "source_turn_end", turn)
        order = [dict(e) for e in self.game.turn_order]
        mine = next((e for e in order if e.get("id") == entry.get("id")), None)
        if mine and mine.get("did"):
            mine["did"] = []
            self._touch_turns()
            self.game.turn_order = order

    async def on_turn_use(self, conn: Connection, msg: p.TurnUse) -> None:
        """Mark the action, bonus action or reaction of a combatant as used or available."""
        player = conn.player
        assert player is not None and self.game is not None
        i = self._find_entry(msg.id)
        entry = dict(self.game.turn_order[i])
        if not self._controls_entry(player, entry):
            raise GameError("you do not control this entry")
        entry["used"] = {**(entry.get("used") or {}), msg.what: msg.used}
        order = list(self.game.turn_order)
        order[i] = entry
        word = "used" if msg.used else "got back"
        await self._save_turns(
            msg.type, f"{entry['name']} {word} the {msg.what.replace('_', ' ')}", order
        )

    async def _track_movement(
        self, changes: list[dict[str, Any]], via: dict[str, list[float]] | None = None
    ) -> None:
        """Feet moved by the combatant whose turn it is, from the token's moves on the map,
        along the waypoints of the move if it had any."""
        assert self.game is not None
        order = self.game.turn_order
        if not order or self.game.settings.get("round", 0) < 1:
            return
        if not self.option_or("track_movement", True):
            return
        active = {e.get("object_id"): i for i, e in enumerate(order[: self._active_count(order)])}
        for ch in changes:
            if ch["id"] not in active:
                continue
            current = order[active[ch["id"]]]
            before, after = ch["before"] or {}, ch["after"] or {}
            if "page_id" in after or not ({"x", "y"} & after.keys()):
                continue
            obj = self.objects.get(ch["id"])
            page = self.pages.get(obj.page_id) if obj else None
            if obj is None or page is None:
                continue
            start = (before.get("x", obj.x), before.get("y", obj.y))
            end = (after.get("x", obj.x), after.get("y", obj.y))
            feet = self._feet_along(start, end, (via or {}).get(ch["id"], []), page.grid_size)
            if feet <= 0:
                continue
            entry = {**current, "moved": (current.get("moved") or 0) + feet}
            new_order = list(order)
            new_order[active[ch["id"]]] = entry
            await self._save_turns("turn.move", f"{entry['name']} moved {feet:g} ft", new_order)
            return

    @staticmethod
    def _feet_along(
        start: tuple[float, float], end: tuple[float, float], stops: list[float], grid: float
    ) -> float:
        """Feet from `start` to `end` through the waypoints `stops` (x, y, x, y…)."""
        points = [*start, *stops[: len(stops) // 2 * 2], *end]
        # 5e grid: every square, diagonal or not, is 5 feet.
        cells = (
            sum(
                max(abs(points[i + 2] - points[i]), abs(points[i + 3] - points[i + 1]))
                for i in range(0, len(points) - 2, 2)
            )
            / grid
        )
        return round(cells * 2) / 2 * 5

    def _speed(self, obj: MapObject) -> int | None:
        """A token's walking Speed after its conditions and effects (None: no sheet).
        Mirror of GameStore.speedOf."""
        sheet = self._sheet_for_token(obj)
        if sheet is None:
            return None
        statuses = obj.props.get("statuses") or []
        mods = cond5e.sourced(statuses, exhaustion=sheet.exhaustion)
        mods += effects5e.sourced(self._modded(obj, sheet))
        return mods5e.speed(sheet.speed, mods)

    def _check_movement(
        self, planned: list[tuple[MapObject, dict[str, Any]]], via: dict[str, list[float]] | None
    ) -> None:
        """Refuse moving the creature whose turn it is beyond its Speed (option
        `movement_limit`), counting what it already moved and its Dashes."""
        assert self.game is not None
        order = self.game.turn_order
        if not order or self.game.settings.get("round", 0) < 1:
            return
        if not self.option_or("track_movement", True) or not self._strict("movement_limit"):
            return
        active = {e.get("object_id"): e for e in order[: self._active_count(order)]}
        for obj, values in planned:
            entry = active.get(obj.id)
            page = self.pages.get(obj.page_id)
            if entry is None or page is None or "page_id" in values:
                continue
            if not ({"x", "y"} & values.keys()):
                continue
            speed = self._speed(obj)
            if speed is None:
                continue
            end = (values.get("x", obj.x), values.get("y", obj.y))
            stops = (via or {}).get(obj.id, [])
            feet = self._feet_along((obj.x, obj.y), end, stops, page.grid_size)
            used = entry.get("used") or {}
            limit = speed * (1 + int(used.get("dash") or 0))
            moved = float(entry.get("moved") or 0)
            if feet > 0 and moved + feet > limit:
                raise GameError(
                    "{name} can't move that far: {left} of movement left",
                    name=entry.get("name") or "",
                    left=Feet(max(0, limit - moved)),
                )

    # --- Effects, conditions, concentration -----------------------------------

    @staticmethod
    def _effects(obj: MapObject | None) -> list[effects5e.Effect]:
        return effects5e.load(obj.props.get("effects")) if obj else []

    def _modded(self, obj: MapObject | None, sheet: Sheet | None = None) -> list[effects5e.Effect]:
        """Everything that changes a creature's rolls and defenses: the effects on its token
        and what its features always do, without those its conditions switch off."""
        sheet = sheet or (self._sheet_for_token(obj) if obj else None)
        effects = [*self._effects(obj), *(sheet5e.passive_effects(sheet) if sheet else [])]
        if obj:
            effects += [*_best_auras(self._auras(obj), effects), *self._zone_inside(obj)]
        presets = {e.preset for e in self._effects(obj) if e.preset}
        conditions = set(cond5e.expand(obj.props.get("statuses") or [])) if obj else set()
        bloodied = bool(obj) and any(e.bloodied for e in effects) and self._bloodied(obj)
        # Cloak of Displacement: off once hurt, until the bearer's next turn.
        hurt = bool(obj) and bool((obj.props.get("npc") or {}).get("took"))
        return [
            e
            for e in effects
            if not conditions & set(e.unless)
            and (bloodied or not e.bloodied)
            and not (hurt and e.off_when_hurt)
            and set(e.while_effects) <= presets
        ]

    def _bloodied(self, obj: MapObject | None) -> bool:
        """At half its hit points or fewer (Bloodied Fury works then)."""
        if obj is None:
            return False
        pc = self._linked_pc(obj)
        if pc and pc.sheet:
            current, maximum = pc.sheet["hp"]["current"], pc.sheet["hp"]["max"]
        else:
            bar = obj.props.get("bar1") or {}
            current, maximum = int(bar.get("value") or 0), int(bar.get("max") or 0)
        return maximum > 0 and current * 2 <= maximum

    def _own_effects(self, obj: MapObject) -> tuple[list[effects5e.Effect], set[str]]:
        """The effects on a token and what its features always do (not those its conditions
        switch off), with the ids of the latter: whose triggers fire on its turns."""
        sheet = self._sheet_for_token(obj)
        passive = sheet5e.passive_effects(sheet, obj.id) if sheet else []
        conditions = set(cond5e.expand(obj.props.get("statuses") or []))
        bloodied = any(e.bloodied for e in passive) and self._bloodied(obj)
        presets = {e.preset for e in self._effects(obj) if e.preset}
        passive = [
            e
            for e in passive
            if not conditions & set(e.unless)
            and (bloodied or not e.bloodied)
            and set(e.while_effects) <= presets
        ]
        return [*self._effects(obj), *passive], {e.id for e in passive}

    def _may_revive(self, obj: MapObject) -> bool:
        """A creature at 0 hit points that a trigger of its own can still bring back (the
        Troll's Regeneration), unless that already failed once."""
        if (obj.props.get("npc") or {}).get("no_revive"):
            return False
        effects, _ = self._own_effects(obj)
        return any(t.revive and t.heal for e in effects for t in e.triggers)

    def _auras(self, obj: MapObject) -> list[effects5e.Effect]:
        """The auras of allied creatures that reach this one (Aura of Protection), while
        they work on their bearers."""
        out: list[effects5e.Effect] = []
        side: str | None = None
        for o in self.objects.values():
            if o.id == obj.id or o.kind != "token" or o.page_id != obj.page_id:
                continue
            mine = self._auras_of(o)
            if not mine:
                continue
            side = side or self.disposition(obj)
            if self.disposition(o) != side:
                continue
            gap = geometry.distance_ft(self._box(o), self._box(obj), self._cell(obj))
            for e in mine:
                assert e.aura is not None
                if gap <= e.aura.radius_ft:
                    out.append(e.model_copy(update={"id": f"aura-{o.id}-{e.id}"}))
        return out

    def _auras_of(self, o: MapObject) -> list[effects5e.Effect]:
        """The auras a creature gives its allies (Aura of Protection, Pass without Trace),
        those that work now: not while a condition switches them off."""
        character = self.characters.get(o.props.get("represents") or "")
        raw = (character.sheet or {}) if character else {}
        passive = any((f.get("passive") or {}).get("aura") for f in raw.get("features") or [])
        # Effects with an aura too (Pass without Trace).
        worn = any(e.get("aura") for e in o.props.get("effects") or [])
        if not passive and not worn:
            return []
        sheet = self._sheet_for_token(o) if passive else None
        conditions = set(cond5e.expand(o.props.get("statuses") or []))
        mine = sheet5e.passive_effects(sheet, o.id) if sheet else []
        mine += [e for e in self._effects(o) if e.aura] if worn else []
        return [e for e in mine if e.aura and not conditions & set(e.unless)]

    def _roll_save(
        self,
        obj: MapObject,
        ability: str,
        dc: int,
        mode: str = "normal",
        extra: int = 0,
        concentration: bool = False,
        spell: dict[str, Any] | None = None,
    ) -> tuple[bool, str, dict[str, Any] | None]:
        """A saving throw of a token: its sheet, conditions and effects, + `extra`
        (Indomitable). `spell`: the spell it is against (`Roll` fields: spell, spell_level,
        school). (success, text, roll)."""
        success, text, result = self._roll_test(
            obj, "save", ability, dc, mode, extra, concentration, spell
        )
        return bool(success), text, result

    def _roll_test(
        self,
        obj: MapObject,
        roll: str,
        key: str,
        dc: int | None,
        mode: str = "normal",
        extra: int = 0,
        concentration: bool = False,
        spell: dict[str, Any] | None = None,
    ) -> tuple[bool | None, str, dict[str, Any] | None]:
        """A d20 test of a token ("save", "check" of an ability, or "skill"): its sheet,
        conditions, effects and exhaustion. (success or None without a DC, text, roll)."""
        sheet = self._sheet_for_token(obj)
        proficient = roll == "skill" and bool(sheet and sheet.skills.get(key))
        if roll == "skill":
            ability = None
            bonus = sheet5e.skill_bonus(sheet, key) if sheet else 0
        else:
            ability = key
            if not sheet:
                bonus = 0
            elif roll == "save":
                bonus = sheet5e.save_bonus(sheet, key)
            else:
                bonus = sheet5e.ability_mod(sheet, key)
        kind = "save" if roll == "save" else "check"
        penalty = rolls5e.exhaustion_penalty(sheet.exhaustion) if sheet else 0
        skill = key if roll == "skill" else None
        effects = self._modded(obj, sheet)
        about = Roll(
            kind,
            SKILLS.get(key) if skill else ability,
            skill,
            concentration=concentration,
            proficient=proficient,
            **{k: v for k, v in (spell or {}).items() if k in SPELL_FIELDS},
        )
        mods = effects5e.roll_mods(effects, about)
        dice, flat = mods.dice, mods.bonus
        conditions = frozenset(obj.props.get("statuses") or [])
        test = rolls5e.d20_test(
            kind,  # type: ignore[arg-type]
            mode,  # type: ignore[arg-type]
            ability,
            conditions,
            extra_adv=mods.adv,
            extra_dis=mods.dis,
            extra_fail=mods.auto_fail,
        )
        if test.auto_fail:
            return (False if dc is not None else None), test.auto_fail, None
        result = chat.roll_to_dict(dice_roll(test.formula(bonus + flat + penalty + extra, dice)))
        rolls5e.raise_d20(result, mods5e.d20_min(effects5e.sourced(effects), about)[0])
        total = int(result["total"])
        mode = L("advantage") if test.mode == "advantage" else L("disadvantage")
        if dc is None:
            return (
                None,
                (
                    str(total)
                    if test.mode == "normal"
                    else L("{total} ({mode})", total=total, mode=mode)
                ),
                result,
            )
        success = total >= dc
        outcome = L("✓ success") if success else L("✗ failure")
        if test.mode == "normal":
            return success, L("{total} {outcome}", total=total, outcome=outcome), result
        return (
            success,
            L("{total} ({mode}) {outcome}", total=total, mode=mode, outcome=outcome),
            result,
        )

    def _with_effects(
        self, obj: MapObject, effects: list[effects5e.Effect], dropped: list[effects5e.Effect]
    ) -> dict[str, Any]:
        """Props patch: the new effects, and the statuses their conditions add or remove."""
        statuses = set(obj.props.get("statuses") or [])
        statuses -= effects5e.conditions(dropped) - effects5e.conditions(effects)
        # Not the conditions it is immune to (its sheet, its features, an aura on it).
        sheet = self._sheet_for_token(obj)
        immune = {c.lower() for c in sheet.condition_immunities} if sheet else set()
        immune |= mods5e.types_of(effects5e.sourced(self._modded(obj, sheet)), "condition_immunity")
        statuses |= effects5e.conditions(effects) - immune
        return {"effects": effects5e.dump(effects), "statuses": sorted(statuses) or None}

    async def _drop_effects(self, ended: dict[str, list[str]], summary: str) -> None:
        """Remove effects by id from tokens ({token id: [effect ids]})."""
        changes: dict[str, dict[str, Any]] = {}
        shapes: list[MapObject] = []
        dropped: dict[str, list[effects5e.Effect]] = {}
        for obj_id, ids in ended.items():
            obj = self.objects.get(obj_id)
            if obj is None:
                continue
            effects = self._effects(obj)
            keep = [e for e in effects if e.id not in ids]
            gone = [e for e in effects if e.id in ids]
            if gone:
                changes[obj_id] = self._with_effects(obj, keep, gone)
                dropped[obj_id] = gone
            if any(e.form for e in gone):
                shapes.append(obj)
        await self._set_props(changes, "effect.end", summary)
        # Wild Shape ended: the character is back in its own form.
        for obj in shapes:
            await self._leave_form(obj)
        for obj_id, gone in dropped.items():
            await self._then_effects(obj_id, gone)

    async def _then_effects(self, obj_id: str, gone: list[effects5e.Effect]) -> None:
        """Effects that just ended on a token give it what follows them (Haste: Lethargy)."""
        obj = self.objects.get(obj_id)
        for e in gone:
            if not e.then or obj is None:
                continue
            after = effects5e.preset(e.then)
            if after is None:
                continue
            source = self.objects.get(e.source or "")
            effect = effects5e.instantiate(after, e.source, False, None)
            await self._add_effect(effect, [self.objects[obj_id]], source)

    async def _break_effects(
        self,
        obj: MapObject | None,
        what: str,
        by: MapObject | None = None,
        among: set[str] | None = None,
    ) -> list[str]:
        """End the effects on `obj` that `what` breaks: it made an attack roll, cast a spell or
        dealt damage (Invisibility); "harmed": it took damage from `by`, the effect's creator
        or one of its allies (Charm Person); "hurt": it took any damage (Hypnotic Pattern).
        Only effects of ids `among`, if given (those it
        had before casting). The names of the effects ended."""
        if obj is None:
            return []
        gone = []
        for e in self._effects(obj):
            if what not in e.broken_by or (among is not None and e.id not in among):
                continue
            if what == "harmed":
                source = self.objects.get(e.source or "")
                if by is None or (
                    by.id != e.source
                    and (source is None or self.disposition(by) != self.disposition(source))
                ):
                    continue
            gone.append(e)
        if gone:
            names = ", ".join(e.name for e in gone)
            await self._drop_effects(
                {obj.id: [e.id for e in gone]}, f"{names} ends on {obj.props.get('name')}"
            )
        return [e.name for e in gone]

    async def _start_concentration(self, caster: MapObject, name: str) -> None:
        current = caster.props.get("concentrating")
        if current and current.get("name") == name:
            return  # the same spell, landing on another target
        if current:
            await self._end_concentration(caster, L("started concentrating on {name}", name=name))
        statuses = sorted(set(caster.props.get("statuses") or []) | {"concentrating"})
        await self._set_props(
            {caster.id: {"concentrating": {"name": name}, "statuses": statuses}},
            "effect.concentration",
            f'"{caster.props.get("name") or "Token"}" concentrates on {name}',
        )

    async def _end_concentration(self, caster: MapObject, why: str) -> None:
        """Concentration ends: every effect that depends on it ends too, on every token."""
        state = caster.props.get("concentrating")
        if not state:
            return
        name = caster.props.get("name") or "Token"
        ended = {
            o.id: [e.id for e in self._effects(o) if e.concentration_of == caster.id]
            for o in self.objects.values()
            if o.props.get("effects")
        }
        await self._drop_effects(
            {k: v for k, v in ended.items() if v}, f'"{name}" lost concentration'
        )
        statuses = sorted(set(caster.props.get("statuses") or []) - {"concentrating"}) or None
        await self._set_props(
            {caster.id: {"concentrating": None, "statuses": statuses}},
            "effect.concentration",
            f'"{name}" lost concentration',
        )
        await self._card(
            caster,
            L("{name} loses concentration", name=name),
            [[L("Spell"), state["name"]], [L("Why"), why]],
        )

    def _cant(self, obj: MapObject, what: str) -> str | None:
        """What keeps a token from doing `what` (actions, reactions, concentrate…): one of
        its conditions or effects, by name."""
        statuses = obj.props.get("statuses") or []
        mods = cond5e.sourced(statuses) + effects5e.sourced(self._modded(obj))
        return mods5e.cant(mods, what)

    async def _check_concentration(self, obj: MapObject) -> None:
        """After a change of conditions or effects: incapacitated, unconscious or dead (or
        raging) ends concentration, and effects that end with a condition the token now
        has end (Rage: Incapacitated)."""
        conditions = set(cond5e.expand(obj.props.get("statuses") or []))
        ending = [e for e in self._effects(obj) if conditions & set(e.ends_if)]
        if ending:
            await self._drop_effects(
                {obj.id: [e.id for e in ending]}, ", ".join(f"{e.name} ends" for e in ending)
            )
            for e in ending:
                why = status_name(sorted(conditions & set(e.ends_if))[0])
                await self._card(obj, L("{effect} ends", effect=e.name), [[L("Why"), why]])
            obj = self.objects[obj.id]
        if obj.props.get("concentrating"):
            breaking = self._cant(obj, "concentrate")
            if breaking:
                name = status_name(breaking) if breaking in cond5e.CONDITIONS else breaking
                await self._end_concentration(obj, name)

    def _steady(self, obj: MapObject) -> str | None:
        """What keeps damage from breaking its concentration on this spell (Relentless
        Hunter: Hunter's Mark)."""
        mods = effects5e.sourced(self._modded(obj))
        if not any(m.kind == "keep_concentration" for _, m in mods):
            return None
        name = (obj.props.get("concentrating") or {}).get("name")
        sheet = self._sheet_for_token(obj)
        spell = next((s for s in sheet.spells if s.name == name), None) if sheet else None
        if spell is None:
            return None
        about = Roll("save", "con", concentration=True, **self._spell_info(spell))
        return mods5e.keeps_concentration(mods, about)

    async def _concentration_save(self, obj: MapObject, damage: int) -> None:
        """Damage to a concentrating creature: Constitution save or the concentration ends."""
        if not obj.props.get("concentrating") or damage <= 0:
            return
        kept = self._steady(obj)
        if kept:
            return
        dc = effects5e.concentration_dc(damage)
        success, text, result = self._roll_save(obj, "con", dc, concentration=True)
        name = obj.props.get("name") or "Token"
        if success:
            fields = [[L("Constitution save"), L("DC {dc}: {result}", dc=dc, result=text)]]
            await self._card(obj, L("{name} keeps concentrating", name=name), fields)
        else:
            why = L("failed the DC {dc} Constitution save ({result})", dc=dc, result=text)
            await self._end_concentration(obj, why)

    async def _card(
        self, obj: MapObject | None, title: str, fields: list[list[Any]], gm_only: bool = False
    ) -> None:
        """A chat card from the game itself, spoken by the token's controller (or the GM)."""
        player = None
        if obj is not None:
            controllers = obj.props.get("controlled_by") or []
            player = next((self.players[i] for i in controllers if i in self.players), None)
        if player is None:
            player = next((p for p in self.players.values() if p.is_gm), None) or next(
                iter(self.players.values())
            )
        if self.capture is not None and self.capture.fold is not None:
            # Part of the combat card being built.
            parts = [L("{key}: {value}", key=k, value=v) if k else v for k, v in fields]
            self.capture.fold.append(
                L("{title} ({details})", title=title, details=join(parts)) if parts else title
            )
            return
        template = {"name": "default", "title": title, "fields": fields}
        await self._post_chat(
            player,
            "Frolls",
            "",
            {"main": None, "inline": [], "template": template},
            gm_only=gm_only,
        )

    def _may_affect(self, player: Player, source: MapObject | None) -> bool:
        """GMs, or players acting with a token they control (their character's spell)."""
        return player.is_gm or (source is not None and permissions.controls(player, source))

    @captured("effect.apply", "applied an effect")
    async def on_effect_apply(self, conn: Connection, msg: p.EffectApply) -> None:
        player = conn.player
        assert player is not None and self.game is not None
        source = self.objects.get(msg.source_id or "")
        if not self._may_affect(player, source):
            raise GameError("apply effects with a token you control, or as the GM")
        targets = [self._get_object(i) for i in msg.token_ids]
        if msg.preset:
            if effects5e.preset(msg.preset) is None:
                raise GameError("unknown effect")
            levels = self._levels(self._sheet_for_token(source)) if source else {}
            base = effects5e.from_preset(
                msg.preset, source.id if source else None, msg.concentrate, msg.dc, levels
            )
        elif msg.effect:
            base = msg.effect
        else:
            raise GameError("choose an effect")
        await self._add_effect(base, targets, source)

    async def _add_effect(
        self,
        base: effects5e.Effect,
        targets: list[MapObject],
        source: MapObject | None,
        announce: bool = True,
    ) -> list[list[Any]]:
        """Give the effect to the targets. `announce`: post its own card; a combat card
        that lists the effect in its rows doesn't. Returns the hit point maximum changes."""
        assert self.game is not None
        ending = base.ending
        # "Until the end of your next turn", cast during your turn: this turn's end doesn't count.
        order = self.game.turn_order
        current = (
            order[0].get("object_id") if order and self.game.settings.get("round", 0) else None
        )
        if ending and ending.when == "end" and ending.of == current and not ending.bearer:
            ending = ending.model_copy(update={"rounds": ending.rounds + 1})
        if base.concentration_of and source and base.lasting:
            await self._start_concentration(source, base.name)
        changes: dict[str, dict[str, Any]] = {}
        hp_rows: list[list[Any]] = []
        for t in targets:
            obj = self.objects[t.id]
            mine = ending.model_copy(update={"of": t.id}) if ending and ending.bearer else ending
            effect = base.model_copy(update={"id": str(uuid.uuid4()), "ending": mine})
            if base.hp_max:
                # Aid, Heroes' Feast, Harm: the maximum changes once (see `_set_props`).
                gained = _hp_roll(base.hp_max)
                gained = max(gained, 1 - self._health(obj)[0].max)
                effect = effect.model_copy(update={"hp_max": "", "hp_gained": gained})
                hp_rows.append([obj.props.get("name") or "Token", f"{gained:+d}"])
            if current == t.id and any(tr.unless_did for tr in base.triggers):
                # Began on the bearer's own turn: this turn counts as done.
                self._mark_did(t, "began")
            # The same effect from the same creature doesn't stack: the new one replaces it
            # (Fiendish Resilience with another damage type, a second Bless).
            had = self._effects(obj)
            same = [e for e in had if base.source and e.source == base.source
                    and _base_name(e.name) == _base_name(base.name)]  # fmt: skip
            if not base.lasting:
                same, effects = [], had
            else:
                effects = [*(e for e in had if e not in same), effect]
            patch = self._with_effects(obj, effects, same)
            if base.statuses:
                # Conditions that stay after the effect (Grease: Prone), not those it is
                # immune to.
                sheet = self._sheet_for_token(obj)
                immune = {c.lower() for c in sheet.condition_immunities} if sheet else set()
                immune |= mods5e.types_of(
                    effects5e.sourced(self._modded(obj, sheet)), "condition_immunity"
                )
                given = {s.lower() for s in base.statuses} - immune
                patch["statuses"] = sorted(set(patch["statuses"] or []) | given) or None
            changes[t.id] = patch
        names = ", ".join(t.props.get("name") or "Token" for t in targets)
        await self._set_props(changes, "effect.apply", f"{base.name} on {names}")
        if base.preset:
            # Mindless Rage: entering a Rage ends the conditions it makes the bearer immune to.
            for t in targets:
                mine = [
                    e
                    for e in self._modded(self.objects[t.id])
                    if base.preset in e.while_effects
                ]
                gone = mods5e.types_of(effects5e.sourced(mine), "condition_immunity")
                if gone:
                    await self._cure(self.objects[t.id], sorted(gone), base.name)
        for t in targets:
            if base.drops_concentration and self.objects[t.id].props.get("concentrating"):
                await self._end_concentration(self.objects[t.id], base.name)
            await self._check_concentration(self.objects[t.id])
        hp_changes = [
            [L("Hit point maximum of {name}", name=name), change] for name, change in hp_rows
        ]
        if not announce:
            return hp_changes
        rows: list[list[Any]] = [[L("Targets"), names]]
        if base.duration and base.duration.strip().lower() != "instantaneous":
            rows.append([L("Duration"), base.duration])
        if base.concentration_of:
            rows.append([L("Concentration"), source.props.get("name") or "Token" if source else ""])
        await self._card(source, f"{base.name}", [*rows, *hp_changes])
        return hp_changes

    @captured("effect.remove", "removed an effect")
    async def on_effect_remove(self, conn: Connection, msg: p.EffectRemove) -> None:
        player = conn.player
        assert player is not None
        obj = self._get_object(msg.token_id)
        effect = next((e for e in self._effects(obj) if e.id == msg.effect_id), None)
        if effect is None:
            raise GameError("effect not found")
        source = self.objects.get(effect.concentration_of or "")
        if not (
            player.is_gm
            or permissions.controls(player, obj)
            or (source and permissions.controls(player, source))
        ):
            raise GameError("you cannot remove this effect")
        await self._drop_effects(
            {obj.id: [effect.id]},
            f'{effect.name} removed from "{obj.props.get("name") or "Token"}"',
        )

    @captured("effect.concentration", "ended concentration")
    async def on_effect_end_concentration(self, conn: Connection, msg: p.EndConcentration) -> None:
        player = conn.player
        assert player is not None
        obj = self._get_object(msg.token_id)
        if not permissions.controls(player, obj):
            raise GameError("you do not control this token")
        await self._end_concentration(obj, L("chose to stop"))

    async def _tick_effects(self, entry: dict[str, Any], when: str) -> None:
        """Start or end of a combatant's turn: effects timed on it end, then the triggers of
        the creature's own effects fire (repeated saving throws, ongoing damage, healing)."""
        turn_of = entry.get("object_id")
        if not turn_of:
            return
        changes: dict[str, dict[str, Any]] = {}
        notes: list[list[str]] = []
        ended: dict[str, list[effects5e.Effect]] = {}
        for o in list(self.objects.values()):
            effects = self._effects(o)
            if not any(
                e.ending and e.ending.of == turn_of and e.ending.when == when for e in effects
            ):
                continue
            kept, gone = effects5e.tick(effects, turn_of, when)
            changes[o.id] = self._with_effects(o, kept, gone)
            ended[o.id] = gone
            notes += [
                [o.props.get("name") or "Token", L("{effect} ends", effect=e.name)] for e in gone
            ]
        await self._set_props(changes, "effect.tick", "effects count down")
        for obj_id, gone in ended.items():
            await self._then_effects(obj_id, gone)
        obj = self.objects.get(turn_of)
        if obj is not None:
            notes += await self._fire_triggers(obj, f"turn_{when}")
        if notes:
            await self._card(self.objects.get(turn_of), L("Effects"), notes)

    def _did(self, obj: MapObject) -> set[str]:
        """What a combatant did since its last turn ("attack", "save": forced a save,
        "began": an effect watching this began on its turn)."""
        assert self.game is not None
        entry = next((e for e in self.game.turn_order if e.get("object_id") == obj.id), None)
        return set(entry.get("did") or []) if entry else set()

    def _mark_did(self, obj: MapObject | None, what: str) -> None:
        """Remember that a combatant attacked or forced a saving throw (Rage goes on)."""
        assert self.game is not None
        if obj is None or self.game.settings.get("round", 0) < 1:
            return
        order = [dict(e) for e in self.game.turn_order]
        entry = next((e for e in order if e.get("object_id") == obj.id), None)
        if entry is None or what in (entry.get("did") or []):
            return
        entry["did"] = sorted({*(entry.get("did") or []), what})
        self._touch_turns()
        self.game.turn_order = order

    def _current_turn(self) -> str | None:
        """The turn going on ("round:entry"), or None out of combat."""
        assert self.game is not None
        order = self.game.turn_order
        if self.game.settings.get("round", 0) < 1 or not order:
            return None
        return f"{self.game.settings['round']}:{order[0]['id']}"

    def _spent_once(self, obj: MapObject) -> frozenset[str]:
        """Once-per-turn things the combatant already used this turn (Sneak Attack, Stunning
        Strike), whoever's turn it is."""
        assert self.game is not None
        key = self._current_turn()
        entry = next((e for e in self.game.turn_order if e.get("object_id") == obj.id), None)
        if key is None or entry is None:
            return frozenset()
        return frozenset(n for n, k in (entry.get("once") or {}).items() if k == key)

    def _mark_once(self, obj: MapObject, names: list[str]) -> None:
        assert self.game is not None
        key = self._current_turn()
        if key is None or not names:
            return
        order = [dict(e) for e in self.game.turn_order]
        entry = next((e for e in order if e.get("object_id") == obj.id), None)
        if entry is None:
            return
        # Only this turn's marks are worth keeping.
        once = {n: k for n, k in (entry.get("once") or {}).items() if k == key}
        entry["once"] = {**once, **dict.fromkeys(names, key)}
        self._touch_turns()
        self.game.turn_order = order

    async def _fire_triggers(self, obj: MapObject, on: str) -> list[list[str]]:
        """Fire the triggers `on` of the effects on a token; chat lines of what happened."""
        notes: list[list[str]] = []
        name = obj.props.get("name") or "Token"
        did = self._did(obj)
        effects, passive = self._own_effects(obj)
        took = {str(x).lower() for x in (obj.props.get("npc") or {}).get("took") or []}
        for e in effects:
            for t in e.triggers:
                if t.on != on or obj.id not in self.objects:
                    continue
                if t.unless_did and did & {*t.unless_did, "began"}:
                    continue
                obj = self.objects[obj.id]
                down = self._health(obj)[0].current < 1
                if t.needs_hp and down:
                    continue
                stopped = took & {x.lower() for x in t.unless_hurt}
                if stopped:
                    notes.append(
                        [name, L("{effect} doesn't work this turn ({types})", effect=e.name,
                                 types=join([damage_name(x) for x in sorted(stopped)], ", "))]
                    )  # fmt: skip
                    if t.revive and down:
                        # It started its turn at 0 hit points and didn't regenerate: it dies.
                        state = {**(obj.props.get("npc") or {}), "no_revive": True}
                        await self._set_props({obj.id: {"npc": state}}, "npc.dies", e.name)
                    continue
                saved: bool | None = None
                parts: list[str] = []
                if t.save and t.save.dc:
                    saved, text, _ = self._roll_save(obj, t.save.ability, t.save.dc)
                    parts.append(
                        L(
                            "{ability} DC {dc} save {result}",
                            ability=ABILITY_NAMES[t.save.ability],
                            dc=t.save.dc,
                            result=text,
                        )  # fmt: skip
                    )
                fired = mods5e.fire(t, saved)
                if fired.damage:
                    total = int(chat.roll_to_dict(dice_roll(t.damage))["total"])
                    health, defenses = self._health(obj)
                    out = damage5e.apply(
                        health, "damage", total, t.damage_type or None, defenses, fired.half
                    )
                    await self._write_health(obj, out, f'{e.name} on "{name}"')
                    await self._concentration_save(obj, out.taken)
                    parts.append(L("{n} damage", n=out.taken))
                if fired.heal:
                    total = int(chat.roll_to_dict(dice_roll(t.heal))["total"])
                    health, defenses = self._health(obj)
                    revived = t.revive and "dead" in health.conditions
                    if revived:
                        health = dataclasses.replace(
                            health, conditions=health.conditions - {"dead"}
                        )
                    out = damage5e.apply(health, "healing", total, None, defenses)
                    if revived:
                        out.removed |= {"dead"}
                    await self._write_health(obj, out, f'{e.name} on "{name}"')
                    healed = L("{n} healed", n=total)
                    parts.append(join(out.notes) if defenses.no_heal else healed)
                if t.cures:
                    has = effects5e.conditions(self._effects(self.objects[obj.id]))
                    has |= set(self.objects[obj.id].props.get("statuses") or [])
                    if has & {c.lower() for c in t.cures}:
                        row = await self._cure(self.objects[obj.id], t.cures, e.name, 1)
                        parts.append(row["effect"])
                if fired.end and e.id in passive:
                    fired.end = False
                if fired.end:
                    parts.append(L("it ends"))
                    await self._drop_effects({obj.id: [e.id]}, f"{e.name} ends")
                if parts:
                    notes.append(
                        [name, L("{effect}: {what}", effect=e.name, what=join(parts, " → "))]
                    )
                if fired.end:
                    break
        return notes

    # --- Spells ----------------------------------------------------------------

    def _spell_damage(self, sheet: Sheet, spell: Any, slot: int) -> str:
        """Damage of a spell cast with a slot: extra dice per level above the spell's, and
        cantrips growing with the character (×2 at level 5, ×3 at 11, ×4 at 17)."""
        damage = spell.damage.strip()
        if not damage:
            return ""
        if spell.level == 0 and sheet.kind == "pc":
            times = 1 + (sheet.level >= 5) + (sheet.level >= 11) + (sheet.level >= 17)
            damage = rolls5e.DICE_RE.sub(
                lambda m: f"{int(m.group(1) or 1) * times}d{m.group(2)}", damage
            )
        extra = slot - spell.level
        if spell.upcast.strip() and spell.level > 0 and extra > 0:
            damage += "".join(f"+{spell.upcast.strip()}" for _ in range(extra))
        mod = sheet5e.ability_mod(sheet, "spell") if spell.add_modifier else 0
        return f"{damage}{mod:+d}" if mod else damage

    @captured("sheet.cast", "cast a spell", undoable=True)
    async def on_sheet_cast(self, conn: Connection, msg: p.SheetCast) -> None:
        """Cast from the sheet: the same pipeline as a combat action (actions.py `_cast`)."""
        player = conn.player
        assert player is not None
        character, sheet = self._sheet_of(player, msg.character_id)
        spell = next((s for s in sheet.spells if s.id == msg.spell_id), None)
        if spell is None:
            raise GameError("this spell is not on the sheet")
        caster = self._token_for_roll(player, msg.token_id)
        targets = [t for t in (self._token_for_roll(player, i) for i in msg.target_ids) if t]
        if caster is not None and self.capture is not None:
            self.capture.dealer = caster.id
        await self._cast(
            player, caster, character, sheet, spell, msg.slot, msg.ritual, targets, None,
            choice=msg.choice, metamagic=msg.metamagic, retype=msg.retype,
        )

    @captured("spell.saves", "spell saving throws", undoable=True)
    async def on_spell_saves(self, conn: Connection, msg: p.SpellSaves) -> None:
        """Every target rolls its saving throw; damage (half on a success) and the spell's
        effect (on a failure) are applied."""
        player = conn.player
        assert player is not None
        character, sheet = self._sheet_of(player, msg.character_id)
        spell = next((s for s in sheet.spells if s.id == msg.spell_id), None)
        if spell is None or spell.save is None:
            raise GameError("this spell has no saving throw")
        caster = self.objects.get(msg.token_id or "")
        dc = sheet5e.spell_dc(sheet) or 10
        damage = self._spell_damage(sheet, spell, msg.slot)
        rolls: list[dict[str, Any]] = []
        total = 0
        if damage:
            dmg = chat.roll_to_dict(dice_roll(damage))
            rolls.append(dmg)
            total = int(dmg["total"])
        fields: list[list[Any]] = (
            [[L("Damage"), L("[[#0]] {type}", type=damage_name(spell.damage_type))]]
            if damage else []
        )  # fmt: skip
        failed: list[MapObject] = []
        for t in (self.objects.get(i) for i in msg.target_ids):
            if t is None or t.kind != "token":
                continue
            success, text, _ = self._roll_save(t, spell.save, dc, spell=self._spell_info(spell))
            name = t.props.get("name") or "Token"
            line: Any = L(
                "{ability} DC {dc}: {result}", ability=ABILITY_NAMES[spell.save], dc=dc, result=text
            )
            if not success:
                failed.append(t)
            if damage and (not success or spell.half_on_save):
                health, defenses = self._health(t)
                out = damage5e.apply(health, "damage", total, spell.damage_type, defenses, success)
                await self._write_health(t, out, f'{spell.name} on "{name}"')
                await self._concentration_save(t, out.taken)
                if self._shows_hp(t):
                    line = L(
                        "{line} → {n} damage ({hp}/{max} HP)",
                        line=line, n=out.taken, hp=out.health.current, max=out.health.max,
                    )  # fmt: skip
                else:
                    line = L("{line} → {n} damage", line=line, n=out.taken)
            fields.append([name, line])
        if failed:
            levels = self._levels(sheet, msg.slot)
            for e in self._made(spell.effects, "targets", caster, spell.concentration, dc, levels):
                await self._add_effect(effects5e.Effect.model_validate(e), failed, caster)
        template = {
            "name": "default",
            "title": L("{name}: saving throws", name=spell.name),
            "fields": fields,
        }
        await self._post_chat(
            player, character.name, "", {"main": None, "inline": rolls, "template": template}
        )

    # --- Turn order ----------------------------------------------------------

    async def _save_turns(
        self, kind: str, summary: str, order: list[dict[str, Any]], round_: int | None = None
    ) -> None:
        assert self.game is not None
        game_settings = self.game.settings
        if round_ is not None:
            game_settings = {**game_settings, "round": round_}
        if self.capture is not None:
            self._touch_turns()
            self.game.turn_order, self.game.settings = order, game_settings
            return
        async with self._commit(kind, summary) as s:
            await s.execute(
                update(Game)
                .where(Game.id == self.game.id)
                .values(turn_order=order, settings=game_settings)
            )
        self.game.turn_order, self.game.settings = order, game_settings
        self._broadcast_game()

    def _controls_entry(self, player: Player, entry: dict[str, Any]) -> bool:
        if player.is_gm:
            return True
        obj = self.objects.get(entry.get("object_id") or "")
        return obj is not None and permissions.controls(player, obj)

    def _find_entry(self, entry_id: str) -> int:
        assert self.game is not None
        for i, e in enumerate(self.game.turn_order):
            if e["id"] == entry_id:
                return i
        raise GameError("entry not found in the turn tracker")

    async def on_turn_set(self, conn: Connection, msg: p.TurnSet) -> None:
        self._require_gm(conn)
        await self._save_turns(
            msg.type, "rearranged the turn tracker", [e.model_dump() for e in msg.order], msg.round
        )

    async def on_turn_add(self, conn: Connection, msg: p.TurnAdd) -> None:
        player = conn.player
        assert player is not None and self.game is not None
        entry = msg.entry.model_dump()
        if not player.is_gm:
            if not entry["object_id"] or not self._controls_entry(player, entry):
                raise GameError("you can only add tokens you control")
        if entry["object_id"] and not entry["name"]:
            obj = self.objects.get(entry["object_id"])
            entry["name"] = (obj.props.get("name") if obj else None) or "Token"
        order = [e for e in self.game.turn_order if e["id"] != entry["id"]]
        if entry["object_id"]:
            order = [e for e in order if e.get("object_id") != entry["object_id"]]
        await self._save_turns(
            msg.type, f'added "{entry["name"]}" to the turn tracker', [*order, entry]
        )

    async def on_turn_update(self, conn: Connection, msg: p.TurnUpdate) -> None:
        player = conn.player
        assert player is not None and self.game is not None
        i = self._find_entry(msg.id)
        entry = dict(self.game.turn_order[i])
        if not self._controls_entry(player, entry):
            raise GameError("you do not control this entry")
        if msg.value is not None:
            entry["value"] = msg.value
        if msg.name is not None:
            entry["name"] = msg.name
        order = list(self.game.turn_order)
        order[i] = entry
        await self._save_turns(msg.type, f'changed turn of "{entry["name"]}"', order)

    async def on_turn_remove(self, conn: Connection, msg: p.TurnRemove) -> None:
        player = conn.player
        assert player is not None and self.game is not None
        i = self._find_entry(msg.id)
        if not self._controls_entry(player, self.game.turn_order[i]):
            raise GameError("you do not control this entry")
        name = self.game.turn_order[i]["name"]
        await self._save_turns(
            msg.type,
            f'removed "{name}" from the turn tracker',
            [e for e in self.game.turn_order if e["id"] != msg.id],
        )

    @captured("turn.next", "next turn")
    async def on_turn_next(self, conn: Connection, msg: p.TurnNext) -> None:
        player = conn.player
        assert player is not None and self.game is not None
        order = self.game.turn_order
        if not order:
            return
        active = order[: self._active_count(order)]
        if not any(self._controls_entry(player, e) for e in active):
            raise GameError("it is not your turn")
        await self._next_turn(player)

    @captured("turn.back", "previous turn")
    async def on_turn_back(self, conn: Connection, msg: p.TurnBack) -> None:
        self._require_gm(conn)
        await self._previous_turn()

    async def on_turn_sort(self, conn: Connection, msg: p.TurnSort) -> None:
        self._require_gm(conn)
        assert self.game is not None
        order = sorted(self.game.turn_order, key=self._turn_key, reverse=msg.descending)
        await self._save_turns(msg.type, "sorted the turn tracker", order, 1 if order else 0)

    async def _prune_turn_order(self, object_ids: set[str]) -> None:
        assert self.game is not None
        order = [e for e in self.game.turn_order if e.get("object_id") not in object_ids]
        if len(order) != len(self.game.turn_order):
            await self._save_turns(
                "turn.prune", "removed deleted tokens from the turn tracker", order
            )


def _best_auras(
    auras: list[effects5e.Effect], own: list[effects5e.Effect]
) -> list[effects5e.Effect]:
    """Auras of the same name don't add up (two Paladins' Aura of Protection): only the
    strongest counts, the creature's own included."""

    def strength(e: effects5e.Effect) -> int:
        return sum(m.value for m in e.modifiers)

    best: dict[str, effects5e.Effect] = {}
    for e in auras:
        rival = best.get(e.name)
        if rival is None or strength(e) > strength(rival):
            best[e.name] = e
    mine: dict[str, int] = {}
    for e in own:
        if e.aura:
            mine[e.name] = max(mine.get(e.name, -1000), strength(e))
    return [e for e in best.values() if e.name not in mine or strength(e) > mine[e.name]]


def _base_name(name: str) -> str:
    """An effect's name without what was chosen for it ("Hex (WIS)" -> "Hex")."""
    return name.split(" (")[0]


def _hp_roll(formula: str) -> int:
    """A hit point maximum change ("5", "2d10", "-12"); 0 if the formula is not valid."""
    try:
        return int(chat.roll_to_dict(dice_roll(formula))["total"])
    except Exception:
        return 0
