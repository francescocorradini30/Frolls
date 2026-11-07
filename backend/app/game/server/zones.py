"""GameServer handlers: zones, spells that stay on the map (stage 8).

A zone is a `Zone` on an effect of its caster (`rules5e/zones.py`): it lasts as long as that
effect, and it is drawn by the clients from the caster's token. Creatures in its area are
affected again, with the spell's save, damage and effects as they were cast, when they enter
it (or a zone that follows its caster reaches them), and at the start or end of their turns
there: one card each time, its own undo step.
"""

from __future__ import annotations

import uuid
from typing import Any

from app.game import protocol as p
from app.game.server.base import ServerBase
from app.i18n import L
from app.models import MapObject, Player
from app.rules5e import effects as effects5e
from app.rules5e import geometry
from app.rules5e import zones as zones5e
from app.rules5e.geometry import Box, Shape


class ZonesMixin(ServerBase):
    def _zones(self, page_id: str) -> list[tuple[MapObject, effects5e.Effect]]:
        """Every zone on a page, with the token whose effect it is."""
        out = []
        for o in self.objects.values():
            if o.page_id != page_id or o.kind != "token" or not o.props.get("effects"):
                continue
            out += [(o, e) for e in self._effects(o) if e.zone and e.zone.page_id == page_id]
        return out

    def _zone_shape(self, holder: MapObject, zone: zones5e.Zone, box: Box | None = None) -> Shape:
        return zones5e.shape_of(zone, box or self._box(holder), self._cell(holder))

    def _zone_affects(self, holder: MapObject, zone: zones5e.Zone, obj: MapObject) -> bool:
        """Whether the zone affects this token at all (not the dead, maybe not its caster
        or its allies)."""
        if obj.kind != "token" or "dead" in (obj.props.get("statuses") or []):
            return False
        if zone.affects == "all":
            return True
        if obj.id == holder.id:
            return False
        return zone.affects == "others" or self.disposition(obj) != self.disposition(holder)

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
    ) -> None:
        """A zone affects these creatures (inside a capture): one card, with the spell's
        saving throw, damage and effects, each creature marked for this turn."""
        assert self.capture is not None
        holder = self.objects.get(holder_id)
        effect = next((e for e in self._effects(holder) if e.id == effect_id), None)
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
            kept = [
                e.model_copy(update={"zone": zone.model_copy(update={"hit": hit})})
                if e.id == effect.id
                else e
                for e in self._effects(holder)
            ]
            await self._set_props(
                {holder.id: self._with_effects(holder, kept, [])}, "effect.zone", why
            )
        player = self._zone_player(holder)
        card = self._new_card(player, holder, "spell", zone.name, [], False)
        card["spell"] = zone.spell
        card["notes"] = [why]
        self.capture.summary = why
        self.capture.spell = zone.spell or None
        self.capture.dealer = holder.id
        inline: list[dict[str, Any]] = []
        parts = [(f, t) for f, t in zone.damage]
        if zone.save:
            save = {
                "ability": zone.save,
                "dc": zone.dc or 10,
                "half": zone.half,
                "effects": zone.effects,
                "source_id": holder.id,
                "name": zone.name,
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

    async def _zone_moves(
        self, changes: list[dict[str, Any]], via: dict[str, list[float]] | None = None
    ) -> None:
        """Tokens moved on the map: those that got into a zone along the way (or that a zone
        following its caster reached) are affected; effects that end on leaving a zone end
        for those now out of it. Its own event, after the move."""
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
        hits: dict[tuple[str, str], list[MapObject]] = {}
        leaving: dict[str, list[str]] = {}
        for holder, effect in zones:
            zone = effect.zone
            assert zone is not None
            cell = self._cell(holder)
            entering: list[MapObject] = []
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
            if "enter" in zone.when and entering:
                hits[(holder.id, effect.id)] = entering
            if zone.leave_ends:
                shape = self._zone_shape(holder, zone)
                for o in self.objects.values():
                    if o.page_id != zone.page_id or not o.props.get("effects"):
                        continue
                    gone = [e.id for e in self._effects(o) if e.zone_of == effect.id]
                    if gone and not geometry.covered(self._box(o), shape, cell):
                        leaving.setdefault(o.id, []).extend(gone)
        if not hits and not leaving:
            return
        async with self._action("zone.enter", "a zone", undoable=False):
            if leaving:
                await self._drop_effects(leaving, "left the area")
            for (holder_id, effect_id), targets in hits.items():
                holder = self.objects.get(holder_id)
                effect = next((e for e in self._effects(holder) if e.id == effect_id), None)
                if holder is None or effect is None or effect.zone is None:
                    continue
                zone = effect.zone
                for t in targets:
                    name = t.props.get("name") or "Token"
                    why = (
                        L("{zone} reaches {name}", zone=zone.name, name=name)
                        if t.id not in moves
                        else L("{name} enters {zone}", name=name, zone=zone.name)
                    )
                    await self._zone_hit(holder_id, effect_id, [self.objects[t.id]], why)


def _at(obj: MapObject, x: float, y: float) -> Box:
    return Box(x, y, obj.width, obj.height)
