"""GameServer handlers: 5e sheet rolls, hit points."""

from __future__ import annotations

import uuid
from dataclasses import replace
from typing import Any

from sqlalchemy import update

from app.dice import DiceError
from app.dice import roll as dice_roll
from app.game import chat, permissions
from app.game import protocol as p
from app.game.server.base import (
    SKILL_LABELS,
    Connection,
    GameError,
    ServerBase,
    _apply_buttons,
    _copy,
    _mode_label,
)
from app.game.server.capture import captured
from app.i18n import L, damage_name, join
from app.models import (
    Character,
    MapObject,
    Player,
)
from app.rules5e import build as build5e
from app.rules5e import conditions as cond5e
from app.rules5e import damage as damage5e
from app.rules5e import effects as effects5e
from app.rules5e import inventory, resolve
from app.rules5e import modifiers as mods5e
from app.rules5e import rest as rest5e
from app.rules5e import rolls as rolls5e
from app.rules5e import sheet as sheet5e
from app.rules5e.class_rules import XP_TABLE
from app.rules5e.data import ABILITIES, ABILITY_NAMES, SIZES, SKILLS
from app.rules5e.modifiers import Roll
from app.rules5e.sheet import Item, Sheet


class SheetsMixin(ServerBase):
    # --- 5e sheet rolls -------------------------------------------------------

    def _sheet_of(self, player: Player, character_id: str) -> tuple[Character, Sheet]:
        """Character and its 5e sheet, if `player` may roll for it (GM, or who plays it)."""
        character = self._get_character(character_id)
        if not player.is_gm and character.player_id != player.id:
            raise GameError("you can only roll for your own character")
        if character.sheet is None:
            raise GameError("{name} has no 5e sheet", name=character.name)
        return character, Sheet.model_validate(character.sheet)

    def _token_for_roll(self, player: Player, token_id: str | None) -> MapObject | None:
        obj = self.objects.get(token_id or "")
        if obj is None or obj.kind != "token" or not self._can_see(player, obj):
            return None
        return obj

    def _sheet_for_token(self, obj: MapObject | None) -> Sheet | None:
        character = self.characters.get(obj.props.get("represents") or "") if obj else None
        return Sheet.model_validate(character.sheet) if character and character.sheet else None

    def _within_5ft(self, a: MapObject, b: MapObject) -> bool:
        """Adjacent footprints (or overlapping): the gap between the two tokens is under a cell."""
        page = self.pages.get(a.page_id)
        cell = page.grid_size if page else 70
        gap_x = abs(a.x - b.x) - (a.width + b.width) / 2
        gap_y = abs(a.y - b.y) - (a.height + b.height) / 2
        return max(gap_x, gap_y) < cell / 2

    def _side(self, obj: MapObject | None) -> rolls5e.Side:
        """A token in a d20 test: its id and who gave it its conditions."""
        if obj is None:
            return rolls5e.Side()
        return rolls5e.Side(obj.id, cond5e.sources_of(self._effects(obj)))

    @captured("sheet.roll", "rolled from a sheet")
    async def on_sheet_roll(self, conn: Connection, msg: p.SheetRoll) -> None:
        player = conn.player
        assert player is not None
        character, sheet = self._sheet_of(player, msg.character_id)
        actor = self._token_for_roll(player, msg.token_id)
        target = self._token_for_roll(player, msg.target_id)
        actor_conditions = frozenset(actor.props.get("statuses") or []) if actor else frozenset()
        target_conditions = frozenset(target.props.get("statuses") or []) if target else frozenset()
        penalty = rolls5e.exhaustion_penalty(sheet.exhaustion)

        rolls: list[dict[str, Any]] = []

        def inline(formula: str) -> tuple[str, dict[str, Any]]:
            try:
                result = chat.roll_to_dict(dice_roll(formula))
            except DiceError as e:
                raise GameError(
                    "invalid formula {formula}: {detail}", formula=formula, detail=e
                ) from e
            rolls.append(result)
            return f"[[#{len(rolls) - 1}]]", result

        fields: list[list[str]] = []
        key = msg.key or ""
        label: str

        if msg.roll == "death_save":
            label = L("Death save")
            fields = await self._death_save(player, character, sheet)
        elif msg.roll in ("check", "save", "skill", "initiative"):
            if msg.roll == "skill":
                if key not in SKILLS:
                    raise GameError("unknown skill")
                label, bonus, ability = SKILL_LABELS[key], sheet5e.skill_bonus(sheet, key), None
                kind: rolls5e.TestKind = "check"
            elif msg.roll == "initiative":
                label, bonus, ability, kind = (
                    L("Initiative"),
                    sheet5e.initiative(sheet),
                    None,
                    "initiative",
                )
            else:
                if key not in ABILITIES:
                    raise GameError("unknown ability")
                ability = key
                if msg.roll == "save":
                    label = L("{ability} save", ability=ABILITY_NAMES[key])
                    bonus, kind = sheet5e.save_bonus(sheet, key), "save"
                else:
                    label = L("{ability} check", ability=ABILITY_NAMES[key])
                    bonus, kind = sheet5e.ability_mod(sheet, key), "check"
            effect_kind = "save" if kind == "save" else "check"
            skill = key if msg.roll == "skill" else None
            # Initiative is a Dexterity check; a skill check uses the skill's ability.
            used = ability or (SKILLS[key] if skill else "dex")
            own = self._modded(actor, sheet)
            about = Roll(effect_kind, used, skill, proficient=bool(skill and sheet.skills.get(key)))
            mods = effects5e.roll_mods(own, about)
            if msg.roll == "initiative":
                # Feral Instinct: only Initiative (flat bonuses are in the sheet's number).
                only = effects5e.roll_mods(own, Roll("initiative", "dex"))
                mods.adv, mods.dis = only.adv, only.dis
            dice, flat = mods.dice, mods.bonus
            test = rolls5e.d20_test(
                kind,
                msg.mode,
                ability,
                actor_conditions,
                extra_adv=mods.adv,
                extra_dis=mods.dis,
                extra_fail=mods.auto_fail,
            )
            if test.auto_fail:
                fields.append([L("Result"), test.auto_fail])
            else:
                marker, result = inline(test.formula(bonus + penalty + flat, dice))
                floor, why = mods5e.d20_min(effects5e.sourced(own), about)
                if rolls5e.raise_d20(result, floor):
                    test.reasons.append(L("the roll counts as {n}: {source}", n=floor, source=why))
                fields.append([_mode_label(test.mode), marker])
                nat = rolls5e.natural(result)
                if nat in (1, 20):
                    fields.append([L("Natural"), str(nat)])
                if msg.roll == "initiative" and actor:
                    await self._set_initiative(actor, int(result["total"]))
            if test.reasons:
                fields.append([L("Why"), join(test.reasons)])
            if penalty:
                fields.append([L("Exhaustion"), str(penalty)])
        else:
            attack = next((a for a in sheet.attacks if a.id == key), None)
            if attack is None:
                raise GameError("this attack is not on the sheet")
            target_sheet = self._sheet_for_token(target)
            target_name = (target.props.get("name") or L("the target")) if target else None
            damage = sheet5e.damage_formula(sheet, attack)
            if msg.roll == "attack" and attack.kind == "attack":
                label = attack.name
                near = self._within_5ft(actor, target) if actor and target else True
                ability = attack.ability if attack.ability in ABILITIES else None
                roll_ = mods5e.attack_roll(
                    ability, attack.melee, attack.ability == "spell", near, attack.tags
                )
                own = effects5e.roll_mods(
                    self._modded(actor, sheet),
                    replace(
                        roll_,
                        other_type=(target_sheet.creature_type if target_sheet else "").lower(),
                    ),
                )
                against = mods5e.against_mods(
                    effects5e.toward(self._modded(target), actor.id if actor else None),
                    replace(roll_, other_type=sheet.creature_type.lower()),
                )
                test = rolls5e.d20_test(
                    "attack",
                    msg.mode,
                    None,
                    actor_conditions,
                    target_conditions,
                    near,
                    own.adv + against.adv,
                    own.dis + against.dis,
                    roll=roll_,
                    sides=(self._side(actor), self._side(target)),
                )
                bonus = sheet5e.attack_bonus(sheet, attack) + penalty + own.bonus + against.bonus
                marker, result = inline(test.formula(bonus, own.dice + against.dice))
                fields.append([_attack_label(test.mode), marker])
                ac = (
                    effects5e.armor_class(
                        target_sheet.ac, self._modded(target), inventory.bare(target_sheet)
                    )
                    if target_sheet
                    else None
                )
                auto_crit = rolls5e.auto_crit(
                    target_conditions, effects5e.sourced(self._modded(target)), roll_
                )
                outcome = rolls5e.attack_outcome(
                    rolls5e.natural(result), int(result["total"]), ac, bool(auto_crit)
                )
                if auto_crit and outcome == "critical hit":
                    test.reasons.append(resolve.crit_reason(auto_crit))
                if target_name:
                    vs = (
                        L("{name} vs AC {ac}", name=target_name, ac=ac)
                        if ac is not None
                        else target_name
                    )
                    fields.append([L("Target"), vs])
                if outcome:
                    fields.append([L("Result"), L(outcome.capitalize())])
                if test.reasons:
                    fields.append([L("Why"), join(test.reasons)])
                if damage and outcome != "miss" and outcome != "critical miss":
                    crit = outcome == "critical hit"
                    fields.append(
                        [L("Damage"), self._damage_button(character, attack.id, crit, msg)]
                    )
            elif msg.roll == "attack":
                # An effect that forces a saving throw: the card shows the DC.
                label = attack.name
                save = ABILITY_NAMES.get(attack.save or "", "")
                dc = sheet5e.save_dc(sheet, attack)
                fields.append([L("Save"), L("DC {dc} {ability}", dc=dc, ability=save)])
                if damage:
                    button = self._damage_button(character, attack.id, False, msg)
                    if attack.half_on_save:
                        button = L("{button} (half on a success)", button=button)
                    fields.append([L("Damage"), button])
            else:
                label = (
                    L("{name} damage (critical)", name=attack.name)
                    if msg.crit
                    else L("{name} damage", name=attack.name)
                )
                if not damage:
                    raise GameError("{name} has no damage", name=attack.name)
                formula = rolls5e.critical(damage) if msg.crit else damage
                marker, result = inline(formula)
                fields.append([damage_name(attack.damage_type) or L("Damage"), marker])
                fields.append(
                    [
                        L("Apply"),
                        _apply_buttons(int(result["total"]), attack.damage_type, msg.target_id),
                    ]
                )
            if attack.notes:
                fields.append([L("Notes"), attack.notes])

        template = {
            "name": "default",
            "title": L("{name}: {label}", name=character.name, label=label),
            "fields": fields,
        }
        await self._post_chat(
            player,
            character.name,
            content="",
            roll={"main": None, "inline": rolls, "template": template},
            gm_only=msg.gm_only,
        )

    def _damage_button(
        self, character: Character, attack_id: str, crit: bool, msg: p.SheetRoll
    ) -> str:
        """Chat button that rolls this attack's damage (see `runButton` in the client)."""
        args = [
            character.id,
            attack_id,
            "1" if crit else "0",
            msg.token_id or "-",
            msg.target_id or "-",
        ]
        if crit:
            return L("[Roll critical damage](!damage {args})", args=" ".join(args))
        return L("[Roll damage](!damage {args})", args=" ".join(args))

    def _hp_from_sheet(self, obj: MapObject) -> None:
        """A new token of a sheet character: the PC's own hit points, or a monster's maximum."""
        character = self._represented(obj) if obj.kind == "token" else None
        if character is None or character.sheet is None:
            return
        hp = character.sheet["hp"]
        if character.sheet["kind"] == "pc":
            obj.props = {**obj.props, **self._bars(hp["current"], hp["max"], hp["temp"])}
        elif "bar1" not in obj.props:
            obj.props = {**obj.props, "bar1": {"value": hp["max"], "max": hp["max"]}}

    async def _after_token_change(self, changes: list[dict[str, Any]]) -> None:
        """A newly linked token takes the sheet's hit points; editing its bars changes the sheet.

        `changes`: the {id, before, after} of an object event.
        """
        to_sheet = []
        for ch in changes:
            obj = self.objects.get(ch["id"])
            before, after = ch["before"] or {}, ch["after"] or {}
            if obj and "props" in after:
                await self._check_concentration(obj)
            pc = self._linked_pc(obj) if obj and "props" in after else None
            if obj is None or pc is None:
                continue
            old_link = (before.get("props") or {}).get("represents")
            if old_link != after["props"].get("represents"):
                await self._sync_tokens(pc)
            elif any(
                (before.get("props") or {}).get(k) != after["props"].get(k)
                for k in ("bar1", "bar2")
            ):
                to_sheet.append(obj)
        await self._tokens_to_sheets(to_sheet)

    async def _set_initiative(self, token: MapObject, value: int) -> None:
        """Put the rolled initiative in the turn tracker, adding the token if needed."""
        assert self.game is not None
        order = [dict(e) for e in self.game.turn_order]
        entry = next((e for e in order if e.get("object_id") == token.id), None)
        if entry is None:
            name = token.props.get("name") or "Token"
            order.append({"id": str(uuid.uuid4()), "object_id": token.id, "name": name})
            entry = order[-1]
        entry["value"] = str(value)
        await self._save_turns("turn.update", f'rolled initiative for "{entry["name"]}"', order)

    # --- Hit points: token <-> sheet, damage, healing, death -------------------

    @property
    def npc_hp(self) -> str:
        """What players see of monsters' hit points: hidden, status or full."""
        return self.option("npc_hp")

    def _represented(self, obj: MapObject) -> Character | None:
        character = self.characters.get(obj.props.get("represents") or "")
        return character if character and character.sheet else None

    def _linked_pc(self, obj: MapObject) -> Character | None:
        """Player character whose sheet holds this token's hit points (shared by its tokens)."""
        character = self._represented(obj)
        return (
            character if character and character.sheet and character.sheet["kind"] == "pc" else None
        )

    def _tokens_of(self, character: Character) -> list[MapObject]:
        return [
            o
            for o in self.objects.values()
            if o.kind == "token" and o.props.get("represents") == character.id
        ]

    def _health(self, obj: MapObject) -> tuple[damage5e.Health, damage5e.Defenses]:
        conditions = frozenset(obj.props.get("statuses") or [])
        character = self._represented(obj)
        sheet = character.sheet if character else None
        mods = effects5e.sourced(self._modded(obj))
        mods += cond5e.sourced(conditions)
        defenses = damage5e.Defenses(
            frozenset(sheet["resistances"] if sheet else ()) | mods5e.types_of(mods, "resist"),
            frozenset(sheet["immunities"] if sheet else ()) | mods5e.types_of(mods, "immune"),
            frozenset(sheet["vulnerabilities"] if sheet else ())
            | mods5e.types_of(mods, "vulnerable"),
            mods5e.cant(mods, "heal") or "",
        )
        pc = self._linked_pc(obj)
        if pc and pc.sheet:
            hp, saves = pc.sheet["hp"], pc.sheet["death_saves"]
            health = damage5e.Health(
                hp["current"],
                hp["max"],
                hp["temp"],
                True,
                saves["successes"],
                saves["failures"],
                conditions,
            )
        else:
            bar1, bar2 = obj.props.get("bar1") or {}, obj.props.get("bar2") or {}
            current = int(bar1.get("value") or 0)
            maximum = int(bar1.get("max") or current)
            health = damage5e.Health(
                current, maximum, int(bar2.get("value") or 0), False, 0, 0, conditions
            )
        return health, defenses

    def _npc_rested(self, obj: MapObject) -> dict[str, Any]:
        """A monster token after a Long Rest: all its hit points, no temporary ones."""
        maximum = self._health(obj)[0].max
        return self._bars(maximum, maximum, 0) if maximum > 0 else {}

    @staticmethod
    def _bars(current: int, maximum: int, temp: int) -> dict[str, Any]:
        return {
            "bar1": {"value": current, "max": maximum},
            "bar2": {"value": temp or None, "max": None},
        }

    async def _set_props(self, changes: dict[str, dict[str, Any]], kind: str, summary: str) -> None:
        """Merge props into tokens (null removes a key), save and broadcast. Not undoable,
        except inside an action capture (then only recorded, see server/capture.py)."""
        planned: list[tuple[MapObject, dict[str, Any]]] = []
        for obj_id, patch in changes.items():
            obj = self.objects.get(obj_id)
            if obj is None:
                continue
            merged = {**obj.props, **patch}
            props = {k: v for k, v in merged.items() if v is not None}
            if props != obj.props:
                planned.append((obj, props))
        if not planned:
            return
        # Effects that change the hit point maximum (Aid, Harm) came or went: a monster's
        # token changes with them, a player character's sheet right after.
        sheets: list[tuple[Character, int, int]] = []
        for obj, props in planned:
            delta = _gained(props) - _gained(obj.props)
            # Only a rise that comes adds current hit points (not a fall that goes: Harm).
            rise = max(0, _gained(props, True) - _gained(obj.props, True))
            if not delta:
                continue
            pc = self._linked_pc(obj)
            if pc is not None:
                sheets.append((pc, delta, rise))
            elif isinstance(props.get("bar1"), dict) and props["bar1"].get("max") is not None:
                current, maximum = _moved_max(
                    int(props["bar1"].get("value") or 0), int(props["bar1"]["max"]), delta, rise
                )
                props["bar1"] = {**props["bar1"], "value": current, "max": maximum}
        if self.capture is not None:
            for obj, props in planned:
                self._touch_object(obj, "props")
                obj.props = props
        else:
            async with self._commit(kind, summary, None, [o.id for o, _ in planned]) as s:
                for obj, props in planned:
                    await s.execute(
                        update(MapObject).where(MapObject.id == obj.id).values(props=props)
                    )
            for obj, props in planned:
                obj.props = props
            self._publish_objects([o for o, _ in planned], [], {})
        for pc, delta, rise in sheets:
            await self._move_max(pc, delta, rise)

    async def _move_max(self, character: Character, delta: int, rise: int) -> None:
        """A player character's hit point maximum changes by `delta` (an effect came or went),
        `rise` of it adding as many current hit points; they stay within the maximum."""
        assert character.sheet is not None
        sheet = _copy(character.sheet)
        hp = sheet["hp"]
        hp["current"], hp["max"] = _moved_max(hp["current"], hp["max"], delta, rise)
        hp["bonus"] = max(-9999, min(9999, int(hp.get("bonus") or 0) + delta))
        await self._set_sheet(character, sheet, f'hit point maximum of "{character.name}"')
        await self._sync_tokens(character)

    async def _set_sheet(self, character: Character, sheet: dict[str, Any], summary: str) -> None:
        if sheet == character.sheet:
            return
        if self.capture is not None:
            self._touch_character(character)
            character.sheet = sheet
            return
        async with self._commit("char.update", summary) as s:
            await s.execute(
                update(Character).where(Character.id == character.id).values(sheet=sheet)
            )
        character.sheet = sheet
        self._broadcast_character(character, character.player_id)

    async def _sync_tokens(self, character: Character) -> None:
        """A player character's hit points shown on every token that represents it."""
        if not character.sheet or character.sheet["kind"] != "pc":
            return
        hp = character.sheet["hp"]
        bars = self._bars(hp["current"], hp["max"], hp["temp"])
        await self._set_props(
            {o.id: bars for o in self._tokens_of(character)},
            "token.sync",
            f'hit points of "{character.name}"',
        )

    async def _tokens_to_sheets(self, objs: list[MapObject]) -> None:
        """Hit points typed on a linked token go to the sheet, then to its other tokens."""
        for obj in objs:
            pc = self._linked_pc(obj)
            if pc is None or pc.sheet is None:
                continue
            bar1, bar2 = obj.props.get("bar1") or {}, obj.props.get("bar2") or {}
            sheet = _copy(pc.sheet)
            hp = sheet["hp"]
            hp["max"] = max(0, min(9999, int(bar1.get("max") or hp["max"])))
            hp["current"] = max(0, min(hp["max"], int(bar1.get("value") or 0)))
            hp["temp"] = max(0, min(9999, int(bar2.get("value") or 0)))
            await self._set_sheet(pc, sheet, f'hit points of "{pc.name}"')
            await self._sync_tokens(pc)

    async def _fit_tokens(self, character: Character) -> None:
        """Tokens of a character take the space of its size (Large = 2×2 cells…)."""
        if not character.sheet:
            return
        cells = SIZES[character.sheet["size"]]
        planned = []
        for o in self._tokens_of(character):
            page = self.pages.get(o.page_id)
            side = cells * (page.grid_size if page else 70)
            if (o.width, o.height) != (side, side):
                planned.append((o, side))
        if not planned:
            return
        if self.capture is not None:
            for o, side in planned:
                self._touch_object(o, "width", "height")
                o.width = o.height = side
            return
        async with self._commit(
            "token.sync", f'size of "{character.name}"', None, [o.id for o, _ in planned]
        ) as s:
            for o, side in planned:
                await s.execute(
                    update(MapObject).where(MapObject.id == o.id).values(width=side, height=side)
                )
        for o, side in planned:
            o.width = o.height = side
        self._publish_objects([o for o, _ in planned], [], {})

    async def _write_health(self, obj: MapObject, out: damage5e.Outcome, summary: str) -> None:
        """Store the new hit points (sheet or token) and the conditions that came with them:
        damage that drops a creature with Undead Fortitude to 0 may leave it at 1 instead;
        the damage types taken are remembered until its next turn (Regeneration)."""
        if out.dropped:
            await self._undying(obj, out)
        h = out.health
        pc = self._linked_pc(obj)
        targets = self._tokens_of(pc) if pc else [obj]
        changes: dict[str, dict[str, Any]] = {}
        for t in targets:
            statuses = (set(t.props.get("statuses") or []) | out.added) - out.removed
            patch: dict[str, Any] = {"statuses": sorted(statuses) or None}
            if out.taken:
                # Untyped damage counts too (Cloak of Displacement: hurt at all).
                types = out.types or {"untyped"}
                state = self._npc(t)
                if not types <= set(state["took"]):
                    state["took"] = sorted(set(state["took"]) | types)
                    patch["npc"] = state
            if pc is None:
                patch.update(self._bars(h.current, h.max, h.temp))
            changes[t.id] = patch
        if pc and pc.sheet:
            sheet = _copy(pc.sheet)
            sheet["hp"].update(current=h.current, max=h.max, temp=h.temp)
            sheet["death_saves"] = {"successes": h.successes, "failures": h.failures}
            await self._set_sheet(pc, sheet, summary)
            await self._sync_tokens(pc)
        await self._set_props(changes, "combat.apply", summary)
        for t in targets:
            await self._check_concentration(self.objects[t.id])

    async def _undying(self, obj: MapObject, out: damage5e.Outcome) -> None:
        """Damage drops the creature to 0 hit points: a modifier "survive" (Death Ward) leaves
        it at 1 HP and its effect ends; one "undying" (Undead Fortitude), if the damage would
        kill it, makes it save against DC value + the damage taken, unless the damage is of a
        type it names ("critical": a critical hit); a success leaves it at 1 HP."""
        # Checked once for this damage.
        out.dropped = False
        for e in self._modded(obj):
            if any(m.kind == "survive" for m in e.modifiers):
                self._stay_up(out)
                out.notes.append(L("{source}: drops to 1 hit point instead", source=e.name))
                await self._drop_effects({obj.id: [e.id]}, f"{e.name} ends")
                return
        if "dead" not in out.added:
            return
        for source, m in effects5e.sourced(self._modded(obj)):
            if m.kind != "undying":
                continue
            bypass = {x.lower() for x in m.types}
            if out.types & bypass or (out.critical and "critical" in bypass):
                out.notes.append(L("{source} doesn't work against this damage", source=source))
                return
            ability = m.filter.abilities[0] if m.filter.abilities else "con"
            dc = max(1, m.value + out.taken)
            success, text, _ = self._roll_save(obj, ability, dc)
            out.notes.append(
                L("{source}: {ability} DC {dc} save {result}", source=source,
                  ability=ABILITY_NAMES[ability], dc=dc, result=text)
            )  # fmt: skip
            if success:
                self._stay_up(out)
                out.notes.append(L("drops to 1 hit point instead"))
            return

    @staticmethod
    def _stay_up(out: damage5e.Outcome) -> None:
        """Damage that dropped a creature to 0 hit points leaves it at 1 instead."""
        out.health.current = 1
        out.added -= {"dead", "unconscious", "prone"}
        out.notes = [n for n in out.notes if n != "drops to 0 hit points"]

    def _is_monster(self, obj: MapObject) -> bool:
        """A token no player controls and that is not a player character."""
        return (
            obj.kind == "token" and not obj.props.get("controlled_by") and not self._linked_pc(obj)
        )

    def _shows_hp(self, obj: MapObject) -> bool:
        """Whether everyone may see this token's hit point numbers."""
        return not self._is_monster(obj) or self.npc_hp == "full"

    @captured("combat.apply", "changed hit points", undoable=True)
    async def on_combat_apply(self, conn: Connection, msg: p.CombatApply) -> None:
        player = conn.player
        assert player is not None
        tokens = [self._get_object(i) for i in msg.token_ids]
        for t in tokens:
            if t.kind != "token" or not permissions.controls(player, t):
                raise GameError("you can only change the hit points of tokens you control")
        rows: list[list[str]] = []
        verb = {"damage": "takes", "healing": "heals", "temp": "gains"}[msg.kind]  # for the history
        for t in tokens:
            health, defenses = self._health(t)
            out = damage5e.apply(
                health, msg.kind, msg.amount, msg.damage_type, defenses, msg.half, msg.critical
            )
            if out.dropped:
                await self._undying(t, out)
            name = t.props.get("name") or "Token"
            what = {
                "damage": f"{out.taken} {msg.damage_type or ''} damage".replace("  ", " "),
                "healing": f"{msg.amount} hit points",
                "temp": f"{msg.amount} temporary hit points",
            }[msg.kind]
            text: Any = {
                "damage": L(
                    "takes {n} {type} damage", n=out.taken, type=damage_name(msg.damage_type)
                )
                if msg.damage_type
                else L("takes {n} damage", n=out.taken),
                "healing": L("heals {n} hit points", n=msg.amount),
                "temp": L("gains {n} temporary hit points", n=msg.amount),
            }[msg.kind]
            if self._shows_hp(t):
                if out.health.temp:
                    text = L(
                        "{text} → {hp}/{max} HP (+{temp})",
                        text=text, hp=out.health.current, max=out.health.max, temp=out.health.temp,
                    )  # fmt: skip
                else:
                    text = L(
                        "{text} → {hp}/{max} HP",
                        text=text,
                        hp=out.health.current,
                        max=out.health.max,
                    )
            if out.notes:
                text = L("{text} · {notes}", text=text, notes=join(out.notes))
            rows.append([name, text])
            await self._write_health(t, out, f'{verb} {what}: "{name}"')
            if msg.kind == "damage":
                await self._concentration_save(self.objects[t.id], out.taken)
        title = {"damage": L("Damage"), "healing": L("Healing"), "temp": L("Temporary hit points")}[
            msg.kind
        ]
        template = {"name": "default", "title": title, "fields": rows}
        await self._post_chat(
            player, player.name, "", {"main": None, "inline": [], "template": template}
        )

    async def _death_save(
        self, player: Player, character: Character, sheet: Sheet
    ) -> list[list[str]]:
        """Roll a death save for a player character at 0 HP and record it."""
        if sheet.hp.current > 0:
            raise GameError("{name} is not at 0 hit points", name=character.name)
        tokens = self._tokens_of(character)
        # Effects on its token (Beacon of Hope: Advantage; Bless: +1d4).
        own = self._modded(tokens[0], sheet) if tokens else sheet5e.passive_effects(sheet)
        mods = effects5e.roll_mods(own, Roll("save", death=True))
        test = rolls5e.d20_test(
            "save", extra_adv=mods.adv, extra_dis=mods.dis, extra_fail=mods.auto_fail
        )
        result = chat.roll_to_dict(dice_roll(test.formula(mods.bonus, mods.dice)))
        nat = rolls5e.natural(result) or 0
        total = 1 if test.auto_fail else int(result["total"])
        floor, why = mods5e.d20_min(effects5e.sourced(own), Roll("save", death=True))
        if not test.auto_fail and nat < floor:
            # Periapt of Wound Closure: a 9 or lower counts as a 10.
            total += floor - nat
            nat = floor
            test.reasons.append(L("the roll counts as {n}: {source}", n=floor, source=why))
        health = damage5e.Health(
            0,
            sheet.hp.max,
            sheet.hp.temp,
            True,
            sheet.death_saves.successes,
            sheet.death_saves.failures,
        )
        out = damage5e.death_save(health, nat, total)
        await self._mark_death_save(character)
        if tokens:
            await self._write_health(tokens[0], out, f'death save of "{character.name}"')
        else:
            data = _copy(character.sheet)
            data["hp"]["current"] = out.health.current
            data["death_saves"] = {
                "successes": out.health.successes,
                "failures": out.health.failures,
            }
            await self._set_sheet(character, data, f'death save of "{character.name}"')
        h = out.health
        shown = str(nat) if total == nat else L("{n} (total {total})", n=nat, total=total)
        reasons = [[L("Why"), join(test.reasons)]] if test.reasons else []
        return [
            [L("Roll"), shown],
            *reasons,
            [L("Result"), join(out.notes)],
            [L("Death saves"), L("successes {s}, failures {f}", s=h.successes, f=h.failures)],
        ]

    async def _mark_death_save(self, character: Character) -> None:
        """In combat, the death save of this turn is done (the prompt goes away)."""
        assert self.game is not None
        if self.game.settings.get("round", 0) < 1:
            return
        mine = {o.id for o in self._tokens_of(character)}
        order = [dict(e) for e in self.game.turn_order]
        changed = False
        for e in order[: self._active_count(order)]:
            if e.get("object_id") in mine:
                e["used"] = {**(e.get("used") or {}), "death_save": True}
                changed = True
        if changed:
            await self._save_turns("turn.use", f"death save of {character.name}", order)

    @captured("sheet.rest", "rested")
    async def on_sheet_rest(self, conn: Connection, msg: p.SheetRest) -> None:
        player = conn.player
        assert player is not None
        character, sheet = self._sheet_of(player, msg.character_id)
        data = sheet.model_dump()
        fields: list[list[str]] = []
        rolls: list[dict[str, Any]] = []
        left = (sheet.level if sheet.kind == "pc" else 0) - data["hit_dice"]["spent"]
        con = sheet5e.ability_mod(sheet, "con")
        formula = f"1d{sheet.hit_dice.die}{con:+d}" if con else f"1d{sheet.hit_dice.die}"
        if msg.kind == "hit_die":
            # SRD 5.2: Hit Point Dice are spent during a Short Rest; the GM may still give one.
            if not player.is_gm:
                raise GameError("Hit Point Dice are spent during a short rest")
            if left < 1:
                raise GameError("no hit point dice left")
            result = chat.roll_to_dict(dice_roll(formula))
            rolls.append(result)
            data["hit_dice"]["spent"] += 1
            data["hp"]["current"] = min(
                data["hp"]["max"], data["hp"]["current"] + max(1, int(result["total"]))
            )
            fields = [
                [L("Hit point die"), "[[#0]]"],
                [L("Hit points"), f"{data['hp']['current']}/{data['hp']['max']}"],
            ]
            label = L("Hit point die")
        elif msg.kind == "short":
            if msg.hit_dice > left:
                raise GameError("only {n} hit point dice left", n=max(0, left))
            for i in range(msg.hit_dice):
                result = chat.roll_to_dict(dice_roll(formula))
                rolls.append(result)
                data["hp"]["current"] = min(
                    data["hp"]["max"], data["hp"]["current"] + max(1, int(result["total"]))
                )
                fields.append([L("Hit point die"), f"[[#{i}]]"])
            data["hit_dice"]["spent"] += msg.hit_dice
            if msg.hit_dice:
                fields.append(
                    [L("Hit points"), f"{data['hp']['current']}/{data['hp']['max']}"]
                )
            fields += rest5e.short_rest(data)
            label = L("Short rest")
        else:
            fields, rolls = rest5e.long_rest(data, lambda f: chat.roll_to_dict(dice_roll(f)))
            label = L("Long rest")
        await self._set_sheet(character, data, f'{label.lower()} of "{character.name}"')
        await self._sync_tokens(character)
        if msg.kind == "long":
            await self._wane_effects(self._tokens_of(character))
            await self._set_props(
                {
                    o.id: {
                        "statuses": sorted(set(o.props.get("statuses") or []) - {"unconscious"})
                        or None,
                        # A monster's X/Day actions and spells come back.
                        "npc": {**o.props["npc"], "uses": {}} if o.props.get("npc") else None,
                        # A monster's hit points are its token's: all of them back.
                        **(self._npc_rested(o) if sheet.kind != "pc" else {}),
                    }
                    for o in self._tokens_of(character)
                },
                "combat.apply",
                f'long rest of "{character.name}"',
            )
        template = {
            "name": "default",
            "title": L("{name}: {what}", name=character.name, what=label),
            "fields": fields,
        }
        await self._post_chat(
            player, character.name, "", {"main": None, "inline": rolls, "template": template}
        )

    async def _wane_effects(self, tokens: list[MapObject]) -> None:
        """A Long Rest: effects that wane (Raise Dead's −4) move their values 1 toward 0, and
        end at 0."""
        changes: dict[str, dict[str, Any]] = {}
        ended: dict[str, list[str]] = {}
        for t in tokens:
            effects = self._effects(t)
            if not any(e.wanes for e in effects):
                continue
            kept = []
            for e in effects:
                if e.wanes:
                    mods = [
                        m.model_copy(update={"value": m.value - (m.value > 0) + (m.value < 0)})
                        for m in e.modifiers
                    ]
                    if not any(m.value for m in mods):
                        ended.setdefault(t.id, []).append(e.id)
                        kept.append(e)
                        continue
                    e = e.model_copy(update={"modifiers": mods})
                kept.append(e)
            changes[t.id] = {"effects": [e.model_dump() for e in kept]}
        if changes:
            await self._set_props(changes, "effect.wane", "effects wane after a long rest")
        if ended:
            await self._drop_effects(ended, "effects worn off")

    # --- Inventory -------------------------------------------------------------

    def _owned_character(
        self, player: Player, character_id: str | None, token_id: str | None
    ) -> Character:
        """The character a player may change the inventory of (GM: any), by id or by token."""
        if token_id:
            character_id = self._get_object(token_id).props.get("represents")
            if not character_id:
                raise GameError("this token has no character sheet")
        if not character_id:
            raise GameError("pick a character")
        character = self._get_character(character_id)
        if not player.is_gm and character.player_id != player.id:
            raise GameError("you can only change your own character")
        if character.sheet is None:
            raise GameError("{name} has no 5e sheet", name=character.name)
        return character

    async def _save_inventory(self, character: Character, sheet: Sheet, summary: str) -> None:
        await self._set_sheet(character, build5e.normalize(sheet).model_dump(), summary)

    def _new_item(
        self, player: Player, ref: str | None, base_ref: str | None, custom: Item | None, qty: int
    ) -> Item:
        """An inventory item from the compendium (`base` for variants such as "+1 Weapon")
        or a custom one."""
        new_id = str(uuid.uuid4())
        if custom is not None:
            return custom.model_copy(update={"id": new_id, "qty": qty})
        if not ref:
            raise GameError("nothing to add")
        entry = self._entry("item", ref, player)
        if entry is None:
            raise GameError("not in the compendium")
        bases = entry.get("bases") or []
        base = None
        if len(bases) > 1 or base_ref:
            if base_ref not in bases:
                raise GameError("pick the base item for {name}", name=entry["name"])
            base = self._entry("item", base_ref, player)
        return inventory.item_from_entry(entry, new_id, qty, base)

    @captured("party.award", "handed out rewards", undoable=True)
    async def on_party_award(self, conn: Connection, msg: p.PartyAward) -> None:
        """XP, milestone levels, coins and items for several characters: one card, one undo."""
        player = self._require_gm(conn)
        assert self.capture is not None
        chars = []
        for cid in dict.fromkeys(msg.character_ids):
            c = self.characters.get(cid)
            if c is None or c.sheet is None:
                raise GameError("every character needs a 5e sheet")
            chars.append(c)
        sheets = {c.id: Sheet.model_validate(c.sheet) for c in chars}
        lines: dict[str, list[str]] = {c.id: [] for c in chars}
        n = len(chars)
        if msg.xp:
            shares = [msg.xp] * n if msg.xp_each else split_evenly(msg.xp, n)
            for c, share in zip(chars, shares, strict=True):
                sh = sheets[c.id]
                sh.xp += share
                lines[c.id].append(L("+{n} XP", n=share))
                if sh.kind == "pc" and sh.level < 20 and sh.xp >= XP_TABLE[sh.level]:
                    lines[c.id].append(L("can reach level {n}", n=sh.level + 1))
        if msg.levels:
            for c in chars:
                sheets[c.id].levels_granted = min(20, sheets[c.id].levels_granted + msg.levels)
                lines[c.id].append(
                    L("+{n} levels", n=msg.levels) if msg.levels > 1 else L("+1 level")
                )
        for coin, amount in msg.coins.items():
            if not amount:
                continue
            for c, share in zip(chars, split_evenly(amount, n), strict=True):
                if share:
                    cur = sheets[c.id].currency
                    setattr(cur, coin, getattr(cur, coin) + share)
                    lines[c.id].append(L("{n} {coin}", n=share, coin=L(coin)))
        for grant in msg.items:
            if grant.character_id not in sheets:
                raise GameError("give items to the characters of the award")
            item = self._new_item(player, grant.ref, grant.base, grant.item, grant.qty)
            sh = sheets[grant.character_id]
            if len(sh.inventory) >= 200:
                raise GameError("the inventory is full")
            sh.inventory = inventory.stack(sh.inventory, item)
            lines[grant.character_id].append(
                item.name + (f" ×{grant.qty}" if grant.qty > 1 else "")
            )
        given = [c for c in chars if lines[c.id]]
        if not given:
            raise GameError("nothing to award")
        title = L("Award: {reason}", reason=msg.reason) if msg.reason else L("Award")
        summary = str(title)
        self.capture.summary = summary
        for c in given:
            await self._save_inventory(c, sheets[c.id], summary)
        template = {
            "name": "default",
            "title": title,
            "fields": [[c.name, join(lines[c.id], ", ")] for c in given],
        }
        await self._post_chat(
            player, player.name, "", {"main": None, "inline": [], "template": template}
        )

    @captured("item.add", "added an item")
    async def on_item_add(self, conn: Connection, msg: p.ItemAdd) -> None:
        player = conn.player
        assert player is not None and self.capture is not None
        character = self._owned_character(player, msg.character_id, msg.token_id)
        item = self._new_item(player, msg.ref, msg.base, msg.item, msg.qty)
        sheet = Sheet.model_validate(character.sheet)
        if len(sheet.inventory) >= 200:
            raise GameError("the inventory is full")
        sheet.inventory = inventory.stack(sheet.inventory, item)
        self.capture.summary = f"{character.name} gets {item.name}"
        await self._save_inventory(character, sheet, self.capture.summary)

    @captured("item.give", "gave an item", undoable=True)
    async def on_item_give(self, conn: Connection, msg: p.ItemGive) -> None:
        player = conn.player
        assert player is not None and self.capture is not None
        giver = self._owned_character(player, msg.from_character_id, None)
        if msg.to_token_id:
            target = self._get_object(msg.to_token_id)
            receiver = self.characters.get(target.props.get("represents") or "")
        else:
            # Straight to a journal entry: the GM only (players see only their own).
            if not player.is_gm:
                raise GameError("give it to a token with a character sheet")
            receiver = self.characters.get(msg.to_character_id or "")
        if receiver is None or receiver.sheet is None:
            raise GameError("give it to a token with a character sheet")
        if receiver.id == giver.id:
            raise GameError("pick someone else")
        src = Sheet.model_validate(giver.sheet)
        item = next((i for i in src.inventory if i.id == msg.item_id), None)
        if item is None:
            raise GameError("item not found")
        qty = min(msg.qty, item.qty)
        given = item.model_copy(
            update={"id": str(uuid.uuid4()), "qty": qty, "equipped": False, "attuned": False}
        )
        if qty >= item.qty:
            src.inventory = [i for i in src.inventory if i.id != item.id]
        else:
            item.qty -= qty
        dst = Sheet.model_validate(receiver.sheet)
        dst.inventory = inventory.stack(dst.inventory, given)
        label = f"{qty} × {item.name}" if qty > 1 else item.name
        self.capture.summary = f"{giver.name} gives {label} to {receiver.name}"
        await self._save_inventory(giver, src, self.capture.summary)
        await self._save_inventory(receiver, dst, self.capture.summary)
        await self._post_chat(
            player,
            giver.name,
            L("gives {item} to {name}.", item=label, name=receiver.name),
            None,
            kind="emote",
        )


def split_evenly(total: int, n: int) -> list[int]:
    """`total` in `n` shares, the remainder to the first ones: 125 in 4 = 32, 31, 31, 31."""
    base, extra = divmod(total, n)
    return [base + (1 if i < extra else 0) for i in range(n)]


def _attack_label(mode: str) -> Any:
    if mode == "advantage":
        return L("Attack with advantage")
    return L("Attack with disadvantage") if mode == "disadvantage" else L("Attack roll")


def _gained(props: dict[str, Any], rises: bool = False) -> int:
    """How much the effects in these token props changed its hit point maximum (`rises`:
    only those that raised it)."""
    gains = [int(e.get("hp_gained") or 0) for e in props.get("effects") or []]
    return sum(g for g in gains if g > 0 or not rises)


def _moved_max(current: int, maximum: int, delta: int, rise: int) -> tuple[int, int]:
    """(current, maximum) after the maximum changes by `delta` (never below 1), `rise` of
    it adding current hit points."""
    new_max = max(1, min(9999, maximum + delta))
    return max(0, min(new_max, current + rise)), new_max
