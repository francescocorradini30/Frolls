"""Prepared encounters (docs/design/gm-tools.md §5): saved in `games.settings.encounters`
(never sent to players), placed as one group of tokens, revealed with one click."""

from __future__ import annotations

import itertools
import uuid
from collections.abc import Iterator
from typing import Any

from sqlalchemy import update

from app.game import protocol as p
from app.game.server.base import Connection, GameError, ServerBase
from app.models import Game
from app.rules5e.data import SIZES

MAX_ENCOUNTERS = 100
MAX_TOKENS = 100


def spiral() -> Iterator[tuple[int, int]]:
    """Cell offsets around (0, 0), ring by ring."""
    yield 0, 0
    for r in itertools.count(1):
        for dx in range(-r, r + 1):
            yield dx, -r
        for dy in range(-r + 1, r + 1):
            yield r, dy
        for dx in range(r - 1, -r - 1, -1):
            yield dx, r
        for dy in range(r - 1, -r, -1):
            yield -r, dy


class EncountersMixin(ServerBase):
    def _encounters(self) -> list[dict[str, Any]]:
        assert self.game is not None
        return list(self.game.settings.get("encounters") or [])

    def _encounter(self, encounter_id: str) -> dict[str, Any]:
        found = next((e for e in self._encounters() if e["id"] == encounter_id), None)
        if found is None:
            raise GameError("encounter not found")
        return found

    async def _save_encounters(self, encounters: list[dict[str, Any]], summary: str) -> None:
        assert self.game is not None
        settings = {**self.game.settings, "encounters": encounters}
        async with self._commit("encounter.save", summary) as s:
            await s.execute(update(Game).where(Game.id == self.game.id).values(settings=settings))
        self.game.settings = settings
        self._broadcast_game()

    async def on_encounter_save(self, conn: Connection, msg: p.EncounterSave) -> None:
        self._require_gm(conn)
        monsters = []
        for key, count in msg.monsters:
            item = self._entry("monster", key)
            if item is None:
                raise GameError("not in the compendium")
            # Name and CR kept for the builder's list (the compendium has the rest).
            monsters.append(
                {"key": key, "count": count, "name": item["name"], "cr": item.get("cr")}
            )
        encounters = self._encounters()
        entry = {"id": msg.id, "name": msg.name, "monsters": monsters}
        index = next((i for i, e in enumerate(encounters) if e["id"] == msg.id), None)
        if index is None:
            if len(encounters) >= MAX_ENCOUNTERS:
                raise GameError("too many saved encounters")
            encounters.append(entry)
        else:
            encounters[index] = entry
        await self._save_encounters(encounters, f'saved encounter "{msg.name}"')

    async def on_encounter_delete(self, conn: Connection, msg: p.EncounterDelete) -> None:
        self._require_gm(conn)
        gone = self._encounter(msg.id)
        await self._save_encounters(
            [e for e in self._encounters() if e["id"] != msg.id],
            f'deleted encounter "{gone["name"]}"',
        )

    async def on_encounter_place(self, conn: Connection, msg: p.EncounterPlace) -> None:
        """Every monster of the encounter as a numbered token, laid out around the point:
        one obj.create, so one Ctrl+Z removes the whole group."""
        self._require_gm(conn)
        encounter = self._encounter(msg.id)
        page = self._get_page(msg.page_id)
        if sum(m["count"] for m in encounter["monsters"]) > MAX_TOKENS:
            raise GameError("at most {MAX_TOKENS} tokens at once", MAX_TOKENS=MAX_TOKENS)
        g = page.grid_size
        cx, cy = (msg.x // g) * g, (msg.y // g) * g  # top-left corner of the clicked cell
        cells = spiral()
        taken: set[tuple[int, int]] = set()
        counts: dict[str, int] = {}
        objects: list[p.ObjectData] = []
        for monster in encounter["monsters"]:
            count = monster["count"]
            character = await self._monster_character(monster["key"])
            assert character.sheet is not None
            cells_wide = max(1, round(SIZES[character.sheet["size"]]))
            side = SIZES[character.sheet["size"]] * g
            if character.id not in counts:
                counts[character.id] = sum(
                    1
                    for o in self.objects.values()
                    if o.props.get("represents") == character.id and o.page_id == page.id
                )
            for _ in range(count):
                # The next free spot where the whole creature fits.
                while True:
                    dx, dy = next(cells)
                    spot = {(dx + i, dy + j) for i in range(cells_wide) for j in range(cells_wide)}
                    if not spot & taken:
                        taken |= spot
                        break
                counts[character.id] += 1
                objects.append(
                    p.ObjectData(
                        id=str(uuid.uuid4()),
                        page_id=page.id,
                        kind="token",
                        layer=msg.layer,
                        x=cx + dx * g + cells_wide * g / 2,
                        y=cy + dy * g + cells_wide * g / 2,
                        width=side,
                        height=side,
                        props={
                            "name": f"{character.name} {counts[character.id]}",
                            "show_name": True,
                            "represents": character.id,
                            "encounter": encounter["id"],
                        },
                    )
                )
        if not objects:
            raise GameError("the encounter has no monsters")
        await self.on_obj_create(conn, p.ObjectCreate(type="obj.create", objects=objects))

    async def on_encounter_reveal(self, conn: Connection, msg: p.EncounterReveal) -> None:
        self._require_gm(conn)
        encounter = self._encounter(msg.id)
        hidden = [
            o
            for o in self.objects.values()
            if o.props.get("encounter") == encounter["id"] and o.layer == "gm"
        ]
        if not hidden:
            raise GameError("place the encounter on the GM layer first")
        await self.on_obj_update(
            conn,
            p.ObjectUpdate(
                type="obj.update",
                patches=[p.ObjectPatch(id=o.id, layer="objects") for o in hidden],
            ),
        )
        if not self.option_or("encounter_reveal_starts_combat", True):
            return
        page = hidden[0].page_id
        pcs = [
            o.id
            for o in self.objects.values()
            if o.page_id == page
            and o.kind == "token"
            and o.layer == "objects"
            and not self._is_monster(o)
            and self._sheet_for_token(o) is not None
        ]
        await self.on_combat_start(
            conn,
            p.CombatStart(type="combat.start", token_ids=[o.id for o in hidden] + pcs),
        )
