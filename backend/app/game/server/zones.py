"""GameServer handlers: zones, spells that stay on the map (stage 8).

A zone is a `Zone` on an effect of its caster (`rules5e/zones.py`): it lasts as long as that
effect, and it is drawn by the clients from the caster's token. Creatures in its area are
affected again, with the spell's save, damage and effects as they were cast, when they enter
it (or a zone that follows its caster reaches them), and at the start or end of their turns
there: one card each time, its own undo step. A creature's aura (Fire Aura, Stench: an
`Emanation` on one of its effects or features) is a zone too, made again each time from the
effect while it works; what it remembers (who it affected this turn) is on the creature's
token (`npc.zones`).
"""

from __future__ import annotations

import json
import uuid
from typing import Any

from app.game import permissions
from app.game import protocol as p
from app.game.server.base import Connection, GameError, ServerBase
from app.game.server.capture import captured
from app.i18n import Feet, L
from app.models import MapObject, Player
from app.rules5e import conditions as cond5e
from app.rules5e import effects as effects5e
from app.rules5e import geometry, monster_rules
from app.rules5e import modifiers as mods5e
from app.rules5e import sheet as sheet5e
from app.rules5e import zones as zones5e
from app.rules5e.geometry import Box, Shape


class ZonesMixin(ServerBase):
    def _zones(self, page_id: str) -> list[tuple[MapObject, effects5e.Effect]]:
        """Every zone on a page, with the token whose effect it is."""
        out = []
        for o in self.objects.values():
            if o.page_id == page_id and o.kind == "token":
                out += self._held_zones(o)
        return out

    def _held_zones(self, obj: MapObject) -> list[tuple[MapObject, effects5e.Effect]]:
        """The zones of one token: those of its spells and its auras."""
        out = [
            (obj, e)
            for e in (self._effects(obj) if obj.props.get("effects") else [])
            if e.zone and e.zone.page_id == obj.page_id
        ]
        return out + self._aura_zones(obj)

    def _may_emanate(self, obj: MapObject) -> bool:
        """Whether a token's sheet has a feature with an aura (a cheap look before making
        its passive effects)."""
        character = self.characters.get(obj.props.get("represents") or "")
        for f in ((character.sheet or {}) if character else {}).get("features") or []:
            if (f.get("passive") or {}).get("emanation"):
                return True
            if f.get("source") == "monster" and monster_rules.emanates(f.get("name") or ""):
                return True
        return False

    def _aura_zones(self, obj: MapObject) -> list[tuple[MapObject, effects5e.Effect]]:
        """A creature's auras (Fire Aura, Stench) as zones around it, while they work: not
        once it is dead, nor while a condition switches them off (Incapacitated)."""
        statuses = obj.props.get("statuses") or []
        if obj.kind != "token" or "dead" in statuses:
            return []
        effects = [e for e in self._effects(obj) if e.emanation] if obj.props.get("effects") else []
        sheet = self._sheet_for_token(obj) if self._may_emanate(obj) else None
        if sheet is not None:
            effects += [e for e in sheet5e.passive_effects(sheet, obj.id) if e.emanation]
        if not effects:
            return []
        conditions = set(cond5e.expand(statuses))
        state = (obj.props.get("npc") or {}).get("zones") or {}
        out = []
        for e in effects:
            if conditions & set(e.unless) or (e.bloodied and not self._bloodied(obj)):
                continue
            zone = self._aura_zone(obj, e, state.get(e.id) or {})
            out.append((obj, e.model_copy(update={"zone": zone})))
        return out

    def _aura_zone(
        self, obj: MapObject, effect: effects5e.Effect, hit: dict[str, str]
    ) -> zones5e.Zone:
        """The zone of an aura: its area around the creature, its save, damage and the
        conditions it gives (until the start of the creature's next turn)."""
        em = effect.emanation
        assert em is not None
        key = f"{obj.id}:{effect.id}"
        made: list[dict[str, Any]] = []
        if em.conditions:
            given = effects5e.Effect(
                name=effect.name,
                source=obj.id,
                ending=effects5e.Ending(when="start", of=obj.id, rounds=em.rounds, bearer=True),
                duration="until the start of its next turn",
                modifiers=[{"kind": "condition", "types": list(em.conditions)}],
            )
            made.append(given.model_dump())
        saved: list[dict[str, Any]] = []
        if em.immune_on_save:
            immune = effects5e.Effect(
                name=f"Immune: {effect.name}"[:60],
                source=obj.id,
                duration=em.immune_for,
                zone_immune=key,
            )
            saved.append(immune.model_dump())
        fields = em.model_dump(include=set(zones5e.ZoneDef.model_fields))
        return zones5e.Zone(
            **{**fields, "follows": True},
            name=effect.name,
            page_id=obj.page_id,
            shape="emanation",
            size_ft=em.size_ft,
            save=em.save,
            dc=em.dc if em.save else None,
            half=em.half,
            damage=em.damage,
            effects=made,
            saved_effects=saved,
            color=obj.props.get("color") or "",
            hit={k: v for k, v in hit.items() if isinstance(v, str)},
            aura=True,
            immune_key=key,
        )

    def _token_auras(self, obj: MapObject) -> list[dict[str, Any]]:
        """What the map draws around a creature: its auras that harm (Fire Aura) and those
        that help its allies (Aura of Protection), while they work."""
        out: list[dict[str, Any]] = []
        for _, e in self._aura_zones(obj):
            assert e.zone is not None
            out.append(_aura(obj, e, e.zone.size_ft, "harm"))
        if "dead" not in (obj.props.get("statuses") or []):
            for e in self._auras_of(obj):
                assert e.aura is not None
                out.append(_aura(obj, e, e.aura.radius_ft, "help"))
        return out

    def _page_auras(self, page_id: str) -> list[tuple[MapObject, dict[str, Any]]]:
        return [
            (o, a)
            for o in self._objects_on(page_id)
            if o.kind == "token"
            for a in self._token_auras(o)
        ]

    def _sync_auras(self) -> None:
        """Send each connection the auras on its page, when they changed: drawn for the
        tokens it sees, by everyone or by the GM only (option show_auras)."""
        shown = self.option("show_auras")
        pages: dict[str, list[tuple[MapObject, dict[str, Any]]]] = {}
        for c in self.connections:
            if c.player is None or c.viewing is None:
                continue
            page_id = c.viewing
            if shown == "off" or (shown == "gm" and not c.player.is_gm):
                auras: list[dict[str, Any]] = []
            else:
                if page_id not in pages:
                    pages[page_id] = self._page_auras(page_id)
                auras = [a for o, a in pages[page_id] if self._can_see(c.player, o)]
            key = page_id + json.dumps(auras, sort_keys=True)
            if key != c.auras:
                c.auras = key
                c.send({"type": "auras", "page_id": page_id, "auras": auras})

    def _zone_effect(self, holder: MapObject | None, effect_id: str) -> effects5e.Effect | None:
        """The effect of a token that holds a zone: one of its spells or one of its auras."""
        if holder is None:
            return None
        return next((e for _, e in self._held_zones(holder) if e.id == effect_id), None)

    async def _put_zone(
        self, holder: MapObject, effect_id: str, zone: zones5e.Zone, kind: str, why: str
    ) -> None:
        """Store a zone changed (who it affected, where it is): on the spell's effect, or
        for an aura on the creature's token."""
        if zone.aura:
            state = self._npc(holder)
            state["zones"] = {**state["zones"], effect_id: zone.hit}
            await self._set_props({holder.id: {"npc": state}}, kind, why)
            return
        kept = [
            e.model_copy(update={"zone": zone}) if e.id == effect_id else e
            for e in self._effects(holder)
        ]
        await self._set_props({holder.id: self._with_effects(holder, kept, [])}, kind, why)

    def _zone_shape(self, holder: MapObject, zone: zones5e.Zone, box: Box | None = None) -> Shape:
        return zones5e.shape_of(zone, box or self._box(holder), self._cell(holder))

    def _zone_inside(self, obj: MapObject) -> list[effects5e.Effect]:
        """What the zones a creature is in give it while it is there (Spirit Guardians:
        Speed halved; Silence: Deafened)."""
        out: list[effects5e.Effect] = []
        if obj.kind != "token":
            return out
        for holder, effect in self._zones(obj.page_id):
            zone = effect.zone
            assert zone is not None
            if not zone.inside or not self._zone_affects(holder, zone, obj):
                continue
            if not geometry.covered(
                self._box(obj), self._zone_shape(holder, zone), self._cell(obj)
            ):
                continue
            inside = effects5e.Effect(name=zone.name, source=holder.id, modifiers=zone.inside)
            out.append(inside.model_copy(update={"id": f"zone-{effect.id}"}))
        return out

    def _zone_affects(self, holder: MapObject, zone: zones5e.Zone, obj: MapObject) -> bool:
        """Whether the zone affects this token at all (not the dead, maybe not its caster
        or its allies)."""
        if obj.kind != "token" or "dead" in (obj.props.get("statuses") or []):
            return False
        if zone.immune_key and any(e.zone_immune == zone.immune_key for e in self._effects(obj)):
            return False
        if zone.spell and mods5e.zone_immune(
            effects5e.sourced(self._own_effects(obj)[0]), mods5e.Roll("save", **zone.spell)
        ):
            return False
        if zone.affects == "all":
            return True
        if zone.affects == "chosen":
            return obj.id not in zone.spared
        if obj.id == holder.id:
            return False
        return zone.affects == "others" or self.disposition(obj) != self.disposition(holder)

    def _default_spared(self, caster: MapObject) -> list[str]:
        """Who a zone with designated creatures leaves alone when it is cast: the caster and
        the tokens on its side on the page."""
        side = self.disposition(caster)
        return [
            o.id
            for o in self.objects.values()
            if o.page_id == caster.page_id and o.kind == "token"
            and (o.id == caster.id or self.disposition(o) == side)
        ][:100]  # fmt: skip

    def _new_zone(
        self,
        caster: MapObject,
        spell: Any,
        msg: p.CombatAct | None,
        dc: int,
        parts: list[tuple[str, str]],
        made: list[dict[str, Any]],
        info: dict[str, Any],
    ) -> effects5e.Effect:
        """The caster's effect that keeps a spell's area on the map. Effects it gives that
        end on leaving the area know it (`zone_of`)."""
        defn = spell.zone
        effect_id = str(uuid.uuid4())
        if defn.leave_ends:
            for e in made:
                e["zone_of"] = effect_id
        point = msg.point if msg and msg.point else None
        zone = zones5e.Zone(
            **defn.model_dump(),
            name=spell.name[:60],
            page_id=caster.page_id,
            shape=spell.area.shape,
            size_ft=spell.area.size_ft,
            width_ft=spell.area.width_ft,
            x=point.x if point else caster.x,
            y=point.y if point else caster.y,
            dir=(msg.dir or 0.0) if msg else 0.0,
            save=spell.save,
            dc=dc if spell.save else None,
            half=spell.half_on_save,
            damage=[] if spell.heal else parts[:6],
            effects=made,
            spell={k: info[k] for k in ("spell", "spell_level", "school")},
            color=self.actor.color if self.actor else "",
            spared=self._default_spared(caster) if defn.affects == "chosen" else [],
        )
        rounds = zones5e.rounds_of(spell.duration)
        ending = effects5e.Ending(when="start", of=caster.id, rounds=rounds) if rounds else None
        return effects5e.Effect(
            id=effect_id,
            name=spell.name[:60],
            source=caster.id,
            concentration_of=caster.id if spell.concentration else None,
            ending=ending,
            duration=spell.duration[:60],
            zone=zone,
        )

    async def _place_zone(
        self, caster: MapObject, effect: effects5e.Effect, affected: list[MapObject]
    ) -> None:
        """Put the zone's effect on its caster, the creatures it affected when it appeared
        marked for this turn."""
        assert effect.zone is not None
        turn = self._current_turn()
        if turn and affected:
            hit = {**effect.zone.hit, **dict.fromkeys((t.id for t in affected), turn)}
            effect = effect.model_copy(update={"zone": effect.zone.model_copy(update={"hit": hit})})
        caster = self.objects[caster.id]
        effects = [*self._effects(caster), effect]
        await self._set_props(
            {caster.id: self._with_effects(caster, effects, [])},
            "effect.apply",
            f"{effect.name} on the map",
        )

    def _zone_player(self, holder: MapObject) -> Player:
        """Who a zone's cards are from: the caster's player, or the GM."""
        controllers = holder.props.get("controlled_by") or []
        player = next((self.players[i] for i in controllers if i in self.players), None)
        return (
            player
            or next((pl for pl in self.players.values() if pl.is_gm), None)
            or next(iter(self.players.values()))
        )

    async def _zone_hit(
        self,
        holder_id: str,
        effect_id: str,
        targets: list[MapObject],
        why: str,
        turn: str | None = None,
        times: int = 1,
    ) -> None:
        """A zone affects these creatures (inside a capture): one card, with the spell's
        saving throw, damage (`times` over: Spike Growth's feet) and effects, each creature
        marked for this turn."""
        assert self.capture is not None
        holder = self.objects.get(holder_id)
        effect = self._zone_effect(holder, effect_id)
        zone = effect.zone if effect else None
        if holder is None or effect is None or zone is None:
            return
        turn = turn or self._current_turn()
        targets = [t for t in targets if t.id in self.objects and zones5e.due(zone, t.id, turn)]
        if not targets:
            return
        if turn:
            hit = {**zone.hit, **dict.fromkeys((t.id for t in targets), turn)}
            # Only marks of creatures still around are worth keeping.
            hit = {k: v for k, v in hit.items() if k in self.objects}
            await self._put_zone(
                holder, effect.id, zone.model_copy(update={"hit": hit}), "effect.zone", why
            )
        player = self._zone_player(holder)
        card = self._new_card(player, holder, "spell", zone.name, [], False)
        card["spell"] = zone.spell
        card["notes"] = [why]
        self.capture.summary = why
        self.capture.spell = zone.spell or None
        self.capture.dealer = holder.id
        inline: list[dict[str, Any]] = []
        parts = [(f, t) for f, t in zone.damage] * max(1, times)
        if zone.save:
            save = {
                "ability": zone.save,
                "dc": zone.dc or 10,
                "half": zone.half,
                "effects": zone.effects,
                "source_id": holder.id,
                "name": zone.name,
                "saved_effects": zone.saved_effects,
            }
            await self._save_rows(card, inline, save, parts, targets)
        else:
            if parts:
                for t in targets:
                    row = self._rolled_row(inline, parts)
                    row.update(token_id=t.id, name=t.props.get("name") or "Token",
                               monster=self._is_monster(t), outcome="hit")  # fmt: skip
                    await self._hurt(
                        t, row, [(d["total"], d["type"]) for d in row["damage"]], False, False
                    )
                    card["rows"].append(row)
            await self._give_effects(card, zone.effects, targets, holder)
        if not card["rows"]:
            return
        await self._post_card(player, holder.props.get("name") or "Token", card, inline, False)

    async def _zone_turn(self, obj: MapObject, when: str, turn: str | None = None) -> None:
        """A creature starts or ends its turn ("turn_start", "turn_end") in zones that
        affect it then. `turn`: the turn that ends (the order has already moved on)."""
        if obj.kind != "token":
            return
        name = obj.props.get("name") or "Token"
        for holder, effect in self._zones(obj.page_id):
            zone = effect.zone
            assert zone is not None
            if when not in zone.when or not self._zone_affects(holder, zone, obj):
                continue
            if not geometry.covered(
                self._box(obj), self._zone_shape(holder, zone), self._cell(obj)
            ):
                continue
            why = (
                L("{name} starts its turn in {zone}", name=name, zone=zone.name)
                if when == "turn_start"
                else L("{name} ends its turn in {zone}", name=name, zone=zone.name)
            )
            await self._zone_hit(holder.id, effect.id, [self.objects[obj.id]], why, turn)

    async def _zone_source_turn(self, obj: MapObject, when: str, turn: str | None = None) -> None:
        """A creature starts or ends its turn ("source_turn_start", "source_turn_end"): its
        zones that affect everyone in them then (Fire Aura) do, on one card."""
        if obj.kind != "token":
            return
        name = obj.props.get("name") or "Token"
        for holder, effect in self._held_zones(obj):
            zone = effect.zone
            assert zone is not None
            if when not in zone.when:
                continue
            shape, cell = self._zone_shape(holder, zone), self._cell(holder)
            targets = [
                o
                for o in self.objects.values()
                if o.page_id == zone.page_id
                and self._zone_affects(holder, zone, o)
                and geometry.covered(self._box(o), shape, cell)
            ]
            if not targets:
                continue
            why = (
                L("{zone} at the start of {name}'s turn", zone=zone.name, name=name)
                if when == "source_turn_start"
                else L("{zone} at the end of {name}'s turn", zone=zone.name, name=name)
            )
            await self._zone_hit(holder.id, effect.id, targets, why, turn)

    async def _zone_moves(
        self, changes: list[dict[str, Any]], via: dict[str, list[float]] | None = None
    ) -> None:
        """Tokens moved on the map: those that got into a zone along the way (or that a zone
        following its caster reached) are affected, those that moved into or within a zone
        with "move" for every few feet (Spike Growth); effects that end on leaving a zone
        end for those now out of it. Its own event, after the move."""
        moves: dict[str, list[tuple[float, float]]] = {}
        for ch in changes:
            obj = self.objects.get(ch["id"])
            before, after = ch["before"] or {}, ch["after"] or {}
            if obj is None or obj.kind != "token" or "page_id" in after:
                continue
            if not ({"x", "y"} & after.keys()):
                continue
            stops = (via or {}).get(obj.id, [])
            points = [(before.get("x", obj.x), before.get("y", obj.y))]
            points += [(stops[i], stops[i + 1]) for i in range(0, len(stops) // 2 * 2, 2)]
            points.append((obj.x, obj.y))
            moves[obj.id] = points
        if not moves:
            return
        pages = {self.objects[i].page_id for i in moves}
        zones = [z for page in pages for z in self._zones(page)]
        if not zones:
            return
        hits: dict[tuple[str, str], list[tuple[MapObject, int]]] = {}
        leaving: dict[str, list[str]] = {}
        for holder, effect in zones:
            zone = effect.zone
            assert zone is not None
            cell = self._cell(holder)
            entering: list[MapObject] = []
            moving: list[tuple[MapObject, int]] = []
            for obj_id, points in moves.items():
                obj = self.objects[obj_id]
                if obj.page_id != zone.page_id:
                    continue
                path = zones5e.samples(points, cell)
                if obj.id == holder.id and zone.follows:
                    # The area moves with its caster: who it reaches on the way.
                    for o in self.objects.values():
                        if o.id in moves or not self._zone_affects(holder, zone, o):
                            continue
                        box = self._box(o)
                        steps = [
                            (box, self._zone_shape(holder, zone, _at(holder, x, y)))
                            for x, y in path
                        ]
                        if zones5e.entered(steps, cell):
                            entering.append(o)
                elif self._zone_affects(holder, zone, obj):
                    shape = self._zone_shape(holder, zone)
                    steps = [(_at(obj, x, y), shape) for x, y in path]
                    if zones5e.entered(steps, cell):
                        entering.append(obj)
                    if "move" in zone.when:
                        feet = zones5e.feet_inside(steps, cell)
                        times = zones5e.times_for(feet, zone.every_ft)
                        if times:
                            moving.append((obj, times))
            if "enter" in zone.when and entering:
                hits[(holder.id, effect.id)] = [(o, 1) for o in entering]
            if moving:
                hits.setdefault((holder.id, effect.id), []).extend(moving)
            for obj_id, gone in self._zone_leavers(holder, effect).items():
                leaving.setdefault(obj_id, []).extend(gone)
        if not hits and not leaving:
            return
        async with self._action("zone.enter", "a zone", undoable=False):
            if leaving:
                await self._drop_effects(leaving, "left the area")
            for (holder_id, effect_id), targets in hits.items():
                holder = self.objects.get(holder_id)
                effect = self._zone_effect(holder, effect_id)
                if holder is None or effect is None or effect.zone is None:
                    continue
                zone = effect.zone
                for t, times in targets:
                    name = t.props.get("name") or "Token"
                    if times > 1 or ("move" in zone.when and "enter" not in zone.when):
                        why = L(
                            "{name} moves {n} in {zone}",
                            name=name, n=Feet(times * zone.every_ft), zone=zone.name,
                        )  # fmt: skip
                    elif t.id not in moves:
                        why = L("{zone} reaches {name}", zone=zone.name, name=name)
                    else:
                        why = L("{name} enters {zone}", name=name, zone=zone.name)
                    await self._zone_hit(holder_id, effect_id, [self.objects[t.id]], why,
                                         times=times)  # fmt: skip

    def _zone_leavers(self, holder: MapObject, effect: effects5e.Effect) -> dict[str, list[str]]:
        """Effects given by a zone that end on leaving it, of the creatures now out of it:
        token id -> effect ids."""
        zone = effect.zone
        out: dict[str, list[str]] = {}
        if zone is None or not zone.leave_ends:
            return out
        shape = self._zone_shape(holder, zone)
        cell = self._cell(holder)
        for o in self.objects.values():
            if o.page_id != zone.page_id or not o.props.get("effects"):
                continue
            gone = [e.id for e in self._effects(o) if e.zone_of == effect.id]
            if gone and not geometry.covered(self._box(o), shape, cell):
                out[o.id] = gone
        return out

    # --- Moving zones -------------------------------------------------------------

    @captured("zone.move", "moved a zone", undoable=True)
    async def on_zone_move(self, conn: Connection, msg: p.ZoneMove) -> None:
        """The caster moves a zone that can be moved (Moonbeam, Flaming Sphere), spending
        what moving it costs; the GM moves any zone, as far as they like."""
        player = conn.player
        assert player is not None and self.capture is not None
        holder = self._get_object(msg.token_id)
        if holder.kind != "token" or not permissions.controls(player, holder):
            raise GameError("move a zone of a token you control")
        effect = self._zone_effect(holder, msg.effect_id)
        zone = effect.zone if effect else None
        if effect is None or zone is None:
            raise GameError("this zone is not on the map")
        if zone.aura:
            raise GameError("{zone} can't be moved", zone=zone.name)
        movable = bool(zone.move_ft) and not zone.follows
        if not player.is_gm:
            if not movable:
                raise GameError("{zone} can't be moved", zone=zone.name)
            feet = zones5e.travel_ft(zone, msg.x, msg.y, self._cell(holder))
            # Half a cell of slack for where the cursor dropped it.
            if feet > zone.move_ft + 2.5:
                raise GameError(
                    "{zone} moves up to {n}", zone=zone.name, n=Feet(zone.move_ft)
                )
        sheet = self._sheet_for_token(holder)
        if movable and zone.move_cost != "free" and sheet is not None:
            await self._spend(holder, zone.move_cost, sheet)
        why = L(
            "{name} moves {zone}", name=holder.props.get("name") or "Token", zone=zone.name
        )
        self.capture.summary = why
        await self._shift_zone(holder.id, effect.id, msg.x, msg.y, why)

    @captured("zone.spare", "changed who a zone spares", undoable=True)
    async def on_zone_spare(self, conn: Connection, msg: p.ZoneSpare) -> None:
        """The caster (or the GM) changes the creatures a zone leaves alone (Spirit
        Guardians)."""
        player = conn.player
        assert player is not None and self.capture is not None
        holder = self._get_object(msg.token_id)
        if holder.kind != "token" or not permissions.controls(player, holder):
            raise GameError("change a zone of a token you control")
        effect = self._zone_effect(holder, msg.effect_id)
        zone = effect.zone if effect else None
        if effect is None or zone is None:
            raise GameError("this zone is not on the map")
        if zone.affects != "chosen":
            raise GameError("{zone} doesn't let you choose who it spares", zone=zone.name)
        spared = list(dict.fromkeys(i for i in msg.spared if i in self.objects))
        moved = zone.model_copy(update={"spared": spared})
        why = L(
            "{name} changes who {zone} spares",
            name=holder.props.get("name") or "Token", zone=zone.name,
        )  # fmt: skip
        self.capture.summary = why
        await self._put_zone(holder, effect.id, moved, "zone.spare", why)

    async def _zone_drift(self, caster: MapObject) -> None:
        """Start of a caster's turn: its zones that drift move away from it (Cloudkill)."""
        for effect in self._effects(caster):
            zone = effect.zone
            if zone is None or not zone.drift_ft or zone.page_id != caster.page_id:
                continue
            to = zones5e.drifted(zone, self._box(caster), self._cell(caster))
            if to is not None:
                why = L("{zone} drifts {n}", zone=zone.name, n=Feet(zone.drift_ft))
                await self._shift_zone(caster.id, effect.id, to[0], to[1], why)

    async def _shift_zone(
        self, holder_id: str, effect_id: str, x: float, y: float, why: str
    ) -> None:
        """Move a zone's area to (x, y), inside a capture: the creatures it reaches on the
        way are affected ("enter"); one that rams stops on the first creature it reaches and
        affects it; effects that end on leaving it end for those now out of it."""
        holder = self.objects.get(holder_id)
        effect = self._zone_effect(holder, effect_id)
        zone = effect.zone if effect else None
        if holder is None or effect is None or zone is None or zone.aura:
            return
        cell = self._cell(holder)
        start = self._zone_shape(holder, zone)
        stop = (x, y)
        reached: list[MapObject] = []
        if "enter" in zone.when or zone.rams:
            others = [
                o
                for o in self.objects.values()
                if o.page_id == zone.page_id
                and self._zone_affects(holder, zone, o)
                and not geometry.covered(self._box(o), start, cell)
            ]
            for px, py in zones5e.samples([(zone.x, zone.y), (x, y)], cell)[1:]:
                shape = self._zone_shape(holder, zone.model_copy(update={"x": px, "y": py}))
                new = [
                    o
                    for o in others
                    if o not in reached and geometry.covered(self._box(o), shape, cell)
                ]
                if new and zone.rams:
                    reached, stop = new[:1], (px, py)
                    break
                reached += new
        moved = zone.model_copy(update={"x": stop[0], "y": stop[1]})
        kept = [
            e.model_copy(update={"zone": moved}) if e.id == effect.id else e
            for e in self._effects(holder)
        ]
        await self._set_props({holder.id: self._with_effects(holder, kept, [])}, "zone.move", why)
        holder = self.objects[holder.id]
        effect = next(e for e in self._effects(holder) if e.id == effect_id)
        leaving = self._zone_leavers(holder, effect)
        if leaving:
            await self._drop_effects(leaving, "left the area")
        for o in reached:
            name = o.props.get("name") or "Token"
            hit_why = L("{zone} reaches {name}", zone=zone.name, name=name)
            await self._zone_hit(holder.id, effect.id, [self.objects[o.id]], hit_why)


def _at(obj: MapObject, x: float, y: float) -> Box:
    return Box(x, y, obj.width, obj.height)


def _aura(obj: MapObject, e: effects5e.Effect, size_ft: int, kind: str) -> dict[str, Any]:
    return {"id": e.id, "token_id": obj.id, "name": e.name, "size_ft": size_ft, "kind": kind}
