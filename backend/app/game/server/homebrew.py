"""GameServer handlers: homebrew and the rules editor.

A homebrew row is a game's own item, spell, monster, effect, feature or condition. With an
`hb-…` key it is a new entry, searched together with the SRD compendium; with an SRD key (a
spell, an item, a feature, a preset effect, a condition) it is the game's version of that
entry, used by the rules in its place (`rules5e/defs.py`). Removing it brings the SRD entry
back. Conditions have only the game's versions: a new condition would have no status.
"""

from __future__ import annotations

import uuid
from typing import Any

from pydantic import BaseModel, ValidationError
from sqlalchemy import delete, update

from app import compendium
from app.game import protocol as p
from app.game.server.base import Connection, GameError, ServerBase
from app.i18n import localize
from app.models import Homebrew, Player
from app.rules5e import build as build5e
from app.rules5e import conditions as cond5e
from app.rules5e import describe as describe5e
from app.rules5e import editor_docs, inventory
from app.rules5e import effects as effects5e
from app.rules5e import origins as origins5e
from app.rules5e.effects import EffectDef
from app.rules5e.sheet import FeatureDef, Item, Sheet, Spell, SpellDef

KINDS = {"item", "spell", "monster", "effect", "feature", "condition", *origins5e.KINDS}
# Spell fields that say where a spell on a sheet comes from, kept when its definition changes.
SPELL_OWN = (
    "id",
    "prepared",
    "ref",
    "always_prepared",
    "source",
    "auto",
    "per_day",
    "cast_level",
    "cost",
)
# Fields of an item that belong to the copy on a sheet, not to its definition.
ITEM_OWN = {"id", "ref", "qty", "equipped", "attuned"}
# What an item on a sheet takes from its definition when the GM edits it (a variant keeps
# its base's weapon or armor, the copy its charges spent and its choice).
ITEM_RULES = (
    "requires_attunement", "rarity", "bonus_hit", "bonus_dmg", "bonus_ac", "bonus_save",
    "use", "passive", "extra_damage", "effects", "automation", "by_hand",
)  # fmt: skip


def is_new(key: str) -> bool:
    return key.startswith("hb-")


def srd_name(kind: str, key: str) -> str | None:
    """The SRD entry's name, None if the key is not in the SRD for that kind."""
    if kind == "effect":
        d = effects5e.PRESETS.get(key)
        return d.name if d else None
    if kind == "condition":
        c = cond5e.CONDITIONS.get(key)
        return c.name if c else None
    if kind == "feature":
        f = compendium.features().get(key)
        return f["name"] if f else None
    if kind in ("spell", "item"):
        e = compendium.get(kind, key)  # type: ignore[arg-type]
        return e["name"] if e else None
    return None


def srd_data(kind: str, key: str) -> dict[str, Any] | None:
    """The SRD definition of an entry, in the shape the editor edits."""
    if kind == "effect":
        d = effects5e.PRESETS.get(key)
        return d.model_dump() if d else None
    if kind == "condition":
        c = cond5e.CONDITIONS.get(key)
        return c.model_dump(exclude={"key"}) if c else None
    if kind == "feature":
        f = compendium.features().get(key)
        if f is None:
            return None
        text = compendium.texts([key]).get(key, "")
        return (
            build5e.srd_feature(key)
            .model_copy(update={"name": f["name"], "text": text})
            .model_dump()
        )
    if kind == "spell":
        e = compendium.get("spell", key)
        return SpellDef.model_validate(e["spell"]).model_dump() if e else None
    if kind == "item":
        e = compendium.get("item", key)
        if e is None:
            return None
        return inventory.item_from_entry(e, "x").model_dump(exclude=ITEM_OWN)
    return None


def validated(kind: str, data: dict[str, Any], key: str = "") -> dict[str, Any]:
    """The data checked and completed for its kind (raises ValidationError). A condition
    keeps its SRD key and name (the statuses on the tokens name it)."""
    if kind == "condition":
        srd = cond5e.CONDITIONS.get(key)
        fixed = {"key": key, "name": srd.name} if srd else {"key": "x", "name": "x"}
        return cond5e.ConditionDef.model_validate({**data, **fixed}).model_dump(exclude={"key"})
    if kind == "item":
        return Item.model_validate({**data, "id": "x"}).model_dump(exclude=ITEM_OWN)
    if kind == "spell":
        return SpellDef.model_validate(data).model_dump()
    if kind == "effect":
        return EffectDef.model_validate(data).model_dump()
    if kind == "feature":
        return FeatureDef.model_validate(data).model_dump()
    if kind in origins5e.KINDS:
        return origins5e.validated(kind, data)
    return Sheet.model_validate({**data, "kind": "npc"}).model_dump()


def uses_origin(sheet: Sheet, key: str) -> bool:
    """Whether a built sheet uses a subclass, species, background or feat."""
    b = sheet.build
    return (
        key in (b.species, b.background)
        or any(c.subclass == key for c in b.classes)
        or any(key in keys for keys in b.choices.values())
    )


def sub_of(h: Homebrew) -> str:
    """What the rules editor's list shows under a new entry's name."""
    if h.kind == "subclass":
        return str(h.data.get("class_name", "")).title()
    if h.kind == "feat":
        return str(h.data.get("category", "")).replace("_", " ")
    return ""


def errors_of(e: ValidationError) -> list[dict[str, Any]]:
    return [{"loc": list(err["loc"]), "msg": err["msg"]} for err in e.errors()[:40]]


def _schema(
    model: type[BaseModel], hide: frozenset[str] | set[str] = frozenset(), locale: str | None = None
) -> dict[str, Any]:
    """The model's JSON schema with labels and help texts in `locale` (`editor_docs`)."""
    schema = model.model_json_schema()
    for f in hide:
        schema["properties"].pop(f, None)
    schema["required"] = [r for r in schema.get("required", []) if r not in hide]
    editor_docs.annotate(schema, locale)
    return schema


def schemas(locale: str | None = None) -> dict[str, dict[str, Any]]:
    return {
        "spell": _schema(SpellDef, locale=locale),
        "effect": _schema(EffectDef, {"preset"}, locale),
        "feature": _schema(FeatureDef, locale=locale),
        "condition": _schema(cond5e.ConditionDef, {"key", "name"}, locale),
        "item": _schema(Item, ITEM_OWN, locale),
        **{k: _schema(m, locale=locale) for k, m in origins5e.MODELS.items()},
    }


def preview(kind: str, data: dict[str, Any] | None, locale: str | None) -> list[dict[str, Any]]:
    """The readable summary of valid data, in `locale` (empty if the data is not valid)."""
    if data is None:
        return []
    try:
        return localize(describe5e.describe(kind, data), locale)
    except ValidationError:
        return []


def entry(h: Homebrew) -> dict[str, Any]:
    """A homebrew row in the shape of a compendium entry of its kind."""
    base = {"key": h.key, "name": h.name, "homebrew": is_new(h.key), "visible": h.visible}
    if not is_new(h.key):
        base["edited"] = True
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
        srd = compendium.get("spell", h.key) or {}
        return base | {
            "level": h.data.get("level", 0),
            "school": h.data.get("school") or srd.get("school") or "Homebrew",
            "classes": srd.get("classes", []),
            "spell": h.data,
        }
    if h.kind in ("effect", "feature", "condition"):
        return base | {"data": h.data}
    if h.kind in origins5e.KINDS:
        return base | origins5e.as_entry(h.kind, h.key, h.name, h.data) | {"data": h.data}
    sheet = h.data
    return base | {
        "cr": sheet.get("cr", "1"),
        "type": sheet.get("creature_type", ""),
        "size": sheet.get("size", "medium"),
        "sheet": sheet,
    }


class HomebrewMixin(ServerBase):
    def _sees_homebrew(self, player: Player, h: Homebrew) -> bool:
        return player.is_gm or h.visible or not is_new(h.key)

    def _entry(self, kind: str, key: str, player: Player | None = None) -> dict[str, Any] | None:
        """A compendium entry, SRD or homebrew (hidden homebrew only for the GM)."""
        h = self.homebrew.get(key)
        if h is not None:
            if h.kind != kind or (player is not None and not self._sees_homebrew(player, h)):
                return None
            if kind == "spell" and not is_new(key):
                return (compendium.get("spell", key) or {}) | entry(h)
            return entry(h)
        return compendium.get(kind, key)  # type: ignore[arg-type]

    def _homebrew_results(self, player: Player, kind: str, query: str) -> list[dict[str, Any]]:
        """New homebrew entries matching a search (the game's versions of SRD entries come
        with the SRD results, see `_edited_results`)."""
        q = query.strip().lower()
        out = []
        for h in self.homebrew.values():
            if h.kind != kind or not is_new(h.key) or not self._sees_homebrew(player, h):
                continue
            if q and q not in h.name.lower():
                continue
            e = entry(h)
            out.append(compendium.summary(kind, e) | {"homebrew": True})  # type: ignore[arg-type]
        return sorted(out, key=lambda e: e["name"])

    def _edited_results(self, results: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """SRD search results with the game's names for the entries the GM edited."""
        out = []
        for r in results:
            h = self.homebrew.get(r["key"])
            if h is not None and h.kind in ("spell", "item"):
                r = r | {"name": h.name, "edited": True}
                if h.kind == "spell":
                    r["level"] = h.data.get("level", r.get("level", 0))
            out.append(r)
        return out

    def _homebrew_for(self, player: Player) -> list[dict[str, Any]]:
        out = []
        for h in self.homebrew.values():
            if not self._sees_homebrew(player, h):
                continue
            row: dict[str, Any] = {"key": h.key, "kind": h.kind, "name": h.name,
                                   "visible": h.visible, "override": not is_new(h.key)}  # fmt: skip
            if h.kind == "effect":
                # What the effect dialog needs.
                row["concentration"] = bool(h.data.get("concentration"))
                row["save"] = any(t.get("save") for t in h.data.get("triggers") or [])
            elif h.kind in origins5e.KINDS:
                # What the character wizard shows (`CompendiumCatalog`).
                row["entry"] = origins5e.catalog_entry(
                    origins5e.as_entry(h.kind, h.key, h.name, h.data)
                )
            out.append(row)
        return out

    def _broadcast_homebrew(self) -> None:
        """Everyone gets the list of homebrew they can see (the whole list: it is short)."""
        for c in self.connections:
            if c.player:
                c.send({"type": "homebrew.list", "entries": self._homebrew_for(c.player)})

    def _broadcast_conditions(self) -> None:
        """Everyone gets the game's condition table (speed and what a creature can do)."""
        for c in self.connections:
            if c.player:
                c.send({"type": "conditions", "conditions": cond5e.dump()})

    async def on_homebrew_save(self, conn: Connection, msg: p.HomebrewSave) -> None:
        player = conn.player
        assert player is not None
        if not player.is_gm:
            self._may_write_origin(player, msg)
            # What a player writes is for the table: everyone may build with it.
            msg.visible = True
        if msg.kind == "condition" and not msg.key:
            raise GameError("only the SRD conditions can be edited")
        existing = self.homebrew.get(msg.key or "")
        if existing is not None and existing.kind != msg.kind:
            raise GameError("homebrew not found")
        if (
            msg.key
            and existing is None
            and (is_new(msg.key) or srd_name(msg.kind, msg.key) is None)
        ):
            raise GameError("homebrew not found")
        if msg.data is None:
            if existing is None:
                raise GameError("nothing to save")
            data = existing.data
        else:
            try:
                data = validated(msg.kind, msg.data, msg.key or "")
            except ValidationError as e:
                raise GameError("invalid data: {detail}", detail=e.errors()[0]["msg"]) from e
        name = msg.name.strip() or "Homebrew"
        if existing is not None:
            values = {"name": name, "data": data, "visible": msg.visible}
            async with self._commit("homebrew.save", f'edited homebrew "{name}"') as s:
                await s.execute(update(Homebrew).where(Homebrew.id == existing.id).values(**values))
            for k, v in values.items():
                setattr(existing, k, v)
            h = existing
        else:
            if len(self.homebrew) >= 1000:
                raise GameError("too many homebrew entries")
            h = Homebrew(
                id=str(uuid.uuid4()),
                game_id=self.game_id,
                kind=msg.kind,
                key=msg.key or f"hb-{uuid.uuid4()}",
                name=name,
                data=data,
                visible=msg.visible,
                created_by=player.id,
            )
            async with self._commit("homebrew.save", f'added homebrew "{name}"') as s:
                s.add(h)
            self.homebrew[h.key] = h
        self._refresh_defs()
        self._broadcast_homebrew()
        if h.kind == "condition":
            self._broadcast_conditions()
        if msg.update_sheets:
            await self._refresh_sheets(h.kind, h.key)
        conn.send({"type": "homebrew.saved", "rid": msg.rid, "key": h.key})

    def _may_write_origin(self, player: Player, msg: p.HomebrewSave) -> None:
        """A player writes new species, backgrounds, subclasses and feats (option
        `player_homebrew`), and edits only their own."""
        if not self.option_or("player_homebrew", True) or msg.kind not in origins5e.KINDS:
            raise GameError("only the GM can do that")
        if msg.key:
            own = self.homebrew.get(msg.key)
            if own is None or own.created_by != player.id or not is_new(msg.key):
                raise GameError("you can only edit what you wrote")

    async def on_homebrew_remove(self, conn: Connection, msg: p.HomebrewRemove) -> None:
        self._require_gm(conn)
        h = self.homebrew.get(msg.key)
        if h is None:
            raise GameError("homebrew not found")
        async with self._commit("homebrew.remove", f'removed homebrew "{h.name}"') as s:
            await s.execute(delete(Homebrew).where(Homebrew.id == h.id))
        del self.homebrew[h.key]
        self._refresh_defs()
        if not is_new(h.key):
            # Back to the SRD: the sheets take its definition again.
            await self._refresh_sheets(h.kind, h.key)
        self._broadcast_homebrew()
        if h.kind == "condition":
            self._broadcast_conditions()
        conn.send({"type": "homebrew.removed", "rid": msg.rid, "key": h.key})

    async def _refresh_sheets(self, kind: str, key: str) -> None:
        """The sheets that have this spell, feature or item (from their class, given by the
        GM, in the inventory) take its current definition."""
        if kind not in ("spell", "feature", "item", *origins5e.KINDS):
            return
        h = self.homebrew.get(key)
        for character in list(self.characters.values()):
            raw = character.sheet
            if not raw:
                continue
            sheet = Sheet.model_validate(raw)
            if kind in origins5e.KINDS:
                if not uses_origin(sheet, key):
                    continue
            elif kind == "item":
                rules = (h.data if h else None) or srd_data("item", key)
                if rules is None or not any(i.ref == key for i in sheet.inventory):
                    continue
                sheet.inventory = [
                    Item.model_validate(
                        {**i.model_dump(), **{f: rules[f] for f in ITEM_RULES if f in rules}}
                    )
                    if i.ref == key
                    else i
                    for i in sheet.inventory
                ]
            elif kind == "spell":
                spell = (h.data if h else None) or srd_data("spell", key)
                if spell is None or not any(s.ref == key for s in sheet.spells):
                    continue
                sheet.spells = [
                    Spell.model_validate({**spell, **{f: getattr(s, f) for f in SPELL_OWN}})
                    if s.ref == key
                    else s
                    for s in sheet.spells
                ]
            elif key not in sheet.granted and (
                not sheet.build.classes or not any(f.ref == key for f in sheet.features)
            ):
                continue
            await self._set_sheet(
                character, build5e.normalize(sheet).model_dump(), f'rules of "{character.name}"'
            )

    # --- Rules editor ----------------------------------------------------------------

    async def on_defs_schemas(self, conn: Connection, msg: p.DefsSchemas) -> None:
        self._require_gm(conn)
        conn.send(
            {
                "type": "defs.schemas",
                "rid": msg.rid,
                "schemas": schemas(conn.locale),
            }
        )

    async def on_defs_list(self, conn: Connection, msg: p.DefsList) -> None:
        self._require_gm(conn)
        q = msg.query.strip().lower()
        rows: list[dict[str, Any]] = []
        if msg.kind == "effect":
            rows = [{"key": k, "name": d.name, "sub": ""} for k, d in effects5e.PRESETS.items()]
        elif msg.kind == "feature":
            rows = list(compendium.features().values())
        elif msg.kind == "condition":
            rows = [{"key": k, "name": d.name, "sub": ""} for k, d in cond5e.CONDITIONS.items()]
        elif msg.kind in origins5e.KINDS:
            rows = []
        elif msg.kind == "spell":
            rows = [{"key": e["key"], "name": e["name"], "sub": str(e["level"])}
                    for e in compendium.entries("spell").values()]  # fmt: skip
        else:
            rows = [{"key": e["key"], "name": e["name"], "sub": e["kind"]}
                    for e in compendium.entries("item").values()]  # fmt: skip
        out = []
        for r in rows:
            h = self.homebrew.get(r["key"])
            out.append(r | {"name": h.name, "edited": True} if h else r)
        news = [
            {"key": h.key, "name": h.name, "sub": sub_of(h), "homebrew": True}
            for h in self.homebrew.values()
            # A homebrew feat is a feature too (the GM gives it from a sheet).
            if (h.kind == msg.kind or (msg.kind == "feature" and h.kind == "feat"))
            and is_new(h.key)
        ]
        found = [r for r in news + out if not q or q in r["name"].lower() or q in r["sub"].lower()]
        conn.send(
            {
                "type": "defs.list",
                "rid": msg.rid,
                "kind": msg.kind,
                "items": found[: msg.limit],
                "total": len(found),
            }
        )

    async def on_defs_get(self, conn: Connection, msg: p.DefsGet) -> None:
        self._require_gm(conn)
        h = self.homebrew.get(msg.key)
        if h is not None and h.kind != msg.kind:
            h = None
        srd = None if is_new(msg.key) else srd_data(msg.kind, msg.key)
        if h is None and srd is None:
            raise GameError("homebrew not found")
        data = h.data if h else srd
        conn.send(
            {
                "type": "defs.entry",
                "rid": msg.rid,
                "kind": msg.kind,
                "key": msg.key,
                "name": h.name if h else srd_name(msg.kind, msg.key),
                "data": data,
                "srd": srd,
                "preview": preview(msg.kind, data, conn.locale),
                "edited": h is not None and not is_new(msg.key),
                "homebrew": is_new(msg.key),
                "visible": h.visible if h else True,
            }
        )

    async def on_defs_check(self, conn: Connection, msg: p.DefsCheck) -> None:
        self._require_gm(conn)
        try:
            data = validated(msg.kind, msg.data, msg.key)
        except ValidationError as e:
            conn.send(
                {"type": "defs.checked", "rid": msg.rid, "errors": errors_of(e), "preview": []}
            )
            return
        conn.send(
            {
                "type": "defs.checked",
                "rid": msg.rid,
                "errors": [],
                "data": data,
                "preview": preview(msg.kind, data, conn.locale),
            }
        )
