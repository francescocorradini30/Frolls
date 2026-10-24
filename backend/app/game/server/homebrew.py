"""GameServer handlers: homebrew items, spells and monsters, merged into the compendium."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import delete, update

from app import compendium
from app.game import protocol as p
from app.game.server.base import Connection, GameError, ServerBase
from app.models import Homebrew, Player
from app.rules5e.sheet import Item, Sheet, Spell

KINDS = {"item", "spell", "monster"}


def entry(h: Homebrew) -> dict[str, Any]:
    """A homebrew row in the shape of a compendium entry of its kind."""
    base = {"key": h.key, "name": h.name, "homebrew": True, "visible": h.visible}
    if h.kind == "item":
        data = dict(h.data)
        return base | {
            "kind": data.get("kind", "gear"),
            "category": data.get("kind", "gear"),
            "rarity": data.get("rarity") or None,
            "cost_gp": 0.0,
            "text": data.get("notes", ""),
            **{k: v for k, v in data.items() if k not in ("id", "ref", "name", "qty", "notes")},
        }
    if h.kind == "spell":
        return base | {
            "level": h.data.get("level", 0),
            "school": "Homebrew",
            "classes": [],
            "spell": h.data,
        }
    sheet = h.data
    return base | {
        "cr": sheet.get("cr", "1"),
        "type": sheet.get("creature_type", ""),
        "size": sheet.get("size", "medium"),
        "sheet": sheet,
    }


class HomebrewMixin(ServerBase):
    def _sees_homebrew(self, player: Player, h: Homebrew) -> bool:
        return player.is_gm or h.visible

    def _entry(self, kind: str, key: str, player: Player | None = None) -> dict[str, Any] | None:
        """A compendium entry, SRD or homebrew (hidden homebrew only for the GM)."""
        h = self.homebrew.get(key)
        if h is not None:
            if h.kind != kind or (player is not None and not self._sees_homebrew(player, h)):
                return None
            return entry(h)
        return compendium.get(kind, key)  # type: ignore[arg-type]

    def _homebrew_results(self, player: Player, kind: str, query: str) -> list[dict[str, Any]]:
        q = query.strip().lower()
        out = []
        for h in self.homebrew.values():
            if h.kind != kind or not self._sees_homebrew(player, h):
                continue
            if q and q not in h.name.lower():
                continue
            e = entry(h)
            out.append(compendium.summary(kind, e) | {"homebrew": True})  # type: ignore[arg-type]
        return sorted(out, key=lambda e: e["name"])

    def _homebrew_for(self, player: Player) -> list[dict[str, Any]]:
        return [
            {"key": h.key, "kind": h.kind, "name": h.name, "visible": h.visible}
            for h in self.homebrew.values()
            if self._sees_homebrew(player, h)
        ]

    def _broadcast_homebrew(self) -> None:
        """Everyone gets the list of homebrew they can see (the whole list: it is short)."""
        for c in self.connections:
            if c.player:
                c.send({"type": "homebrew.list", "entries": self._homebrew_for(c.player)})

    async def on_homebrew_save(self, conn: Connection, msg: p.HomebrewSave) -> None:
        player = self._require_gm(conn)
        existing = self.homebrew.get(msg.key or "")
        if msg.data is None:
            if existing is None:
                raise GameError("nothing to save")
            data = existing.data
        elif msg.kind == "item":
            data = Item.model_validate({**msg.data, "id": "x"}).model_dump(exclude={"id"})
        elif msg.kind == "spell":
            data = Spell.model_validate({**msg.data, "id": "x"}).model_dump()
        else:
            sheet = Sheet.model_validate({**msg.data, "kind": "npc"})
            data = sheet.model_dump()
        name = msg.name.strip() or "Homebrew"
        if msg.key and existing is None:
            raise GameError("homebrew not found")
        if existing is not None:
            values = {"name": name, "data": data, "visible": msg.visible}
            async with self._commit("homebrew.save", f'edited homebrew "{name}"') as s:
                await s.execute(update(Homebrew).where(Homebrew.id == existing.id).values(**values))
            for k, v in values.items():
                setattr(existing, k, v)
            self._broadcast_homebrew()
            conn.send({"type": "homebrew.saved", "rid": msg.rid, "key": existing.key})
            return
        if len(self.homebrew) >= 1000:
            raise GameError("too many homebrew entries")
        h = Homebrew(
            id=str(uuid.uuid4()),
            game_id=self.game_id,
            kind=msg.kind,
            key=f"hb-{uuid.uuid4()}",
            name=name,
            data=data,
            visible=msg.visible,
            created_by=player.id,
        )
        async with self._commit("homebrew.save", f'added homebrew "{name}"') as s:
            s.add(h)
        self.homebrew[h.key] = h
        self._broadcast_homebrew()
        conn.send({"type": "homebrew.saved", "rid": msg.rid, "key": h.key})

    async def on_homebrew_remove(self, conn: Connection, msg: p.HomebrewRemove) -> None:
        self._require_gm(conn)
        h = self.homebrew.get(msg.key)
        if h is None:
            raise GameError("homebrew not found")
        async with self._commit("homebrew.remove", f'removed homebrew "{h.name}"') as s:
            await s.execute(delete(Homebrew).where(Homebrew.id == h.id))
        del self.homebrew[h.key]
        self._broadcast_homebrew()
