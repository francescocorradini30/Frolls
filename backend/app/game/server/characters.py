"""GameServer handlers: building characters (creation wizard, rebuild, level up)."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import update

from app import compendium
from app.dice import roll as dice_roll
from app.game import chat
from app.game import protocol as p
from app.game.serialize import object_dict
from app.game.server.base import Connection, GameError, ServerBase
from app.game.server.encounters import spiral
from app.i18n import L, freeze, localize
from app.models import Character, MapObject, Player
from app.rules5e import build as build5e
from app.rules5e import inventory
from app.rules5e.class_rules import XP_TABLE
from app.rules5e.data import SIZES, modifier
from app.rules5e.sheet import Build, Item, Sheet

# Methods each `ability_scores` setting allows.
METHODS = {
    "standard": {"array", "buy"},
    "roll": {"array", "buy", "roll"},
    "any": {"array", "buy", "roll", "manual"},
}


class CharactersMixin(ServerBase):
    # Last 4d6 rolls of each player in the wizard, to check a "roll" build against.
    rolled_scores: dict[str, list[int]]

    def _buy_rule(self) -> tuple[int, int]:
        """The point buy of this game: highest score and budget."""
        return (
            int(self.option_or("point_buy_max", 15)),
            int(self.option_or("point_buy_points", 27)),
        )

    @staticmethod
    def _said(conn: Connection, value: Any) -> Any:
        """`value` with its texts in the reader's language."""
        return localize(freeze(value), conn.locale)

    def _may_build(self, player: Player, character: Character | None) -> None:
        if player.is_gm:
            return
        if not self.option_or("player_creation", True):
            raise GameError("only the GM builds characters in this game")
        if character is not None and character.player_id != player.id:
            raise GameError("you can only rebuild your own character")

    def _build_of(self, player: Player, data: p.BuildInput) -> Build:
        build = Build.model_validate(data.model_dump(exclude={"equipment", "size"}))
        if not player.is_gm and build.base_scores is not None:
            allowed = METHODS.get(self.option_or("ability_scores", "standard"), METHODS["standard"])
            if build.method not in allowed:
                raise GameError(
                    "this game does not allow {method} ability scores", method=build.method
                )
            if build.method == "roll":
                rolled = sorted(getattr(self, "rolled_scores", {}).get(player.id, []))
                if sorted(build.base_scores.model_dump().values()) != rolled:
                    raise GameError("use the scores you rolled")
        if not player.is_gm and (build.ability_bonus or build.ability_override):
            if self.option_or("ability_scores", "standard") != "any":
                raise GameError("only the GM changes the computed scores in this game")
        keys = [build.species, build.background, *(c.subclass for c in build.classes)]
        self._no_hidden(player, keys + [k for ks in build.choices.values() for k in ks])
        return build

    def _no_hidden(self, player: Player, keys: list[str]) -> None:
        """A player can't pick the GM's hidden subclasses, species, backgrounds or feats."""
        if player.is_gm:
            return
        for key in keys:
            h = self.homebrew.get(key)
            if h is not None and not self._sees_homebrew(player, h):  # type: ignore[attr-defined]
                raise GameError("not an option here")

    def _built_sheet(self, base: Sheet, build: Build, size: str | None) -> tuple[Sheet, list]:
        errors = build5e.validate(build, self._buy_rule())
        sheet = build5e.apply_build(base, build)
        if size and size in compendium_sizes(build):
            sheet.size = size  # type: ignore[assignment]
        return sheet, errors

    async def on_char_build_preview(self, conn: Connection, msg: p.CharBuildPreview) -> None:
        """The sheet a build would make: nothing saved, the answer goes only to the sender."""
        player = conn.player
        assert player is not None
        character = self._get_character(msg.character_id) if msg.character_id else None
        self._may_build(player, character)
        if msg.quick_class:
            build = build5e.quick_build(
                msg.quick_class,
                msg.quick_level,
                species=msg.build.species or "srd-2024_human",
                background=msg.build.background,
            )
        else:
            build = Build.model_validate(msg.build.model_dump(exclude={"equipment", "size"}))
        base = Sheet.model_validate(character.sheet) if character and character.sheet else Sheet()
        build = with_hp_rolls(build, base)
        sheet, errors = self._built_sheet(base, build, msg.build.size)
        sheet = equip_new(sheet, build, msg.build.equipment) if character is None else sheet
        conn.send(
            {
                "type": "char.build_preview.result",
                "rid": msg.rid,
                "build": build.model_dump(),
                "sheet": sheet.model_dump(),
                "derived": _derive(sheet),
                "pending": self._said(conn, build5e.pending(build)),
                "choices": self._said(conn, [c.as_dict() for c in build5e.choices(build)]),
                "abilities": build5e.ability_parts(sheet),
                "errors": self._said(conn, errors),
            }
        )

    async def on_char_roll_abilities(self, conn: Connection, msg: p.CharRollAbilities) -> None:
        player = conn.player
        assert player is not None
        if not player.is_gm and self.option_or("ability_scores", "standard") == "standard":
            raise GameError("this game uses the standard array or point buy")
        rolls = [chat.roll_to_dict(dice_roll("4d6dl1")) for _ in range(6)]
        values = [int(r["total"]) for r in rolls]
        if not hasattr(self, "rolled_scores"):
            self.rolled_scores = {}
        self.rolled_scores[player.id] = values
        fields = [[L("Roll {n}", n=i + 1), f"[[#{i}]]"] for i in range(6)]
        template = {
            "name": "default",
            "title": L("{name} rolls ability scores", name=player.name),
            "fields": fields,
        }
        await self._post_chat(
            player, player.name, "", {"main": None, "inline": rolls, "template": template}
        )
        conn.send({"type": "char.roll_abilities.result", "rid": msg.rid, "values": values})

    async def on_char_build(self, conn: Connection, msg: p.CharBuild) -> None:
        """Create a character from the wizard (or rebuild one): one event, then its token."""
        player = conn.player
        assert player is not None
        character = self._get_character(msg.character_id) if msg.character_id else None
        self._may_build(player, character)
        build = self._build_of(player, msg.build)
        if errors := build5e.validate(build, self._buy_rule()):
            raise GameError(errors[0]["message"])
        if character is not None:
            base = Sheet.model_validate(character.sheet) if character.sheet else Sheet()
            build = with_hp_rolls(build, base)
            sheet, _ = self._built_sheet(base, build, msg.build.size)
            values: dict[str, Any] = {"sheet": sheet.model_dump()}
            if msg.name:
                values["name"] = msg.name.strip() or character.name
            async with self._commit("char.build", f'rebuilt "{character.name}"') as s:
                await s.execute(
                    update(Character).where(Character.id == character.id).values(**values)
                )
            for k, v in values.items():
                setattr(character, k, v)
            self._broadcast_character(character, character.player_id)
            await self._sync_tokens(character)
            conn.send({"type": "char.built", "rid": msg.rid, "character_id": character.id})
            return
        new_id = msg.id or str(uuid.uuid4())
        if new_id in self.characters:
            raise GameError("id {new_id} already in use", new_id=new_id)
        sheet, _ = self._built_sheet(Sheet(), build, msg.build.size)
        sheet = equip_new(sheet, build, msg.build.equipment)
        sheet.hp.current = sheet.hp.max
        name = (msg.name or "").strip() or "New character"
        character = Character(
            id=new_id,
            game_id=self.game_id,
            name=name,
            avatar=msg.avatar,
            bio="",
            gm_notes="",
            attributes=[],
            abilities=[],
            sheet=sheet.model_dump(),
            player_id=None if player.is_gm else player.id,
            archived=False,
        )
        async with self._commit("char.build", f'created character "{name}"') as s:
            s.add(character)
        self.characters[character.id] = character
        self._broadcast_character(character, None)
        if msg.place is not None:
            await self._place_character(player, character, msg.place)
        conn.send({"type": "char.built", "rid": msg.rid, "character_id": character.id})

    async def _place_character(
        self, player: Player, character: Character, place: p.BuildPlace
    ) -> None:
        """The new character's token, controlled by its player (made by the server)."""
        page = self._get_page(place.page_id)
        size = (character.sheet or {}).get("size", "medium")
        side = SIZES.get(size, 1) * page.grid_size
        x, y = self._free_spot(page.id, page.grid_size, place.x, place.y, SIZES.get(size, 1))
        props: dict[str, Any] = {"name": character.name, "show_name": True}
        props["represents"] = character.id
        if character.player_id:
            props["controlled_by"] = [character.player_id]
        if character.avatar:
            props["image"] = character.avatar
        obj = MapObject(
            id=str(uuid.uuid4()),
            page_id=page.id,
            kind="token",
            layer="objects",
            x=x,
            y=y,
            width=side,
            height=side,
            rotation=0,
            z=max((o.z for o in self.objects.values()), default=0) + 1,
            props=props,
            owner_id=player.id,
        )
        self._hp_from_sheet(obj)
        changes = [{"id": obj.id, "before": None, "after": object_dict(obj)}]
        summary = f'placed "{character.name}"'
        async with self._commit("obj.create", summary, {"objects": changes}, [obj.id]) as s:
            s.add(obj)
        self.objects[obj.id] = obj
        self._publish_objects([obj], [], {})

    def _free_spot(
        self, page_id: str, g: int, x: float, y: float, size: float
    ) -> tuple[float, float]:
        """The centre of the free spot nearest to (x, y) where a creature of `size`
        cells fits, so tokens placed one after another don't stack."""
        taken: set[tuple[int, int]] = set()
        for o in self.objects.values():
            if o.page_id != page_id or o.kind != "token" or o.layer == "map":
                continue
            left, top = round((o.x - o.width / 2) / g), round((o.y - o.height / 2) / g)
            wide, high = max(1, round(o.width / g)), max(1, round(o.height / g))
            taken |= {(left + i, top + j) for i in range(wide) for j in range(high)}
        cells = max(1, round(size))
        cx, cy = round(x / g - cells / 2), round(y / g - cells / 2)
        for dx, dy in spiral():
            spot = {(cx + dx + i, cy + dy + j) for i in range(cells) for j in range(cells)}
            if not spot & taken:
                return (cx + dx + cells / 2) * g, (cy + dy + cells / 2) * g
        raise AssertionError("unreachable")

    async def on_char_level_up(self, conn: Connection, msg: p.CharLevelUp) -> None:
        player = conn.player
        assert player is not None
        character = self._get_character(msg.character_id)
        self._may_build(player, character)
        if character.sheet is None:
            raise GameError("{name} has no 5e sheet", name=character.name)
        sheet = Sheet.model_validate(character.sheet)
        if not sheet.build.classes:
            raise GameError("level up works on characters made with the builder")
        if sheet.level >= 20:
            raise GameError("already level 20")
        advancement = self.option_or("advancement", "free")
        if not player.is_gm and advancement == "xp" and sheet.xp < XP_TABLE[sheet.level]:
            raise GameError(
                "{name} needs {value} XP to level up",
                name=character.name,
                value=XP_TABLE[sheet.level],
            )
        if not player.is_gm and advancement == "milestone" and sheet.levels_granted < 1:
            raise GameError("the GM has not granted a level yet")
        rule = self.option_or("hp_on_level", "average")
        if not player.is_gm and rule != "choice" and msg.hp != rule:
            raise GameError("hit points this game: {rule}", rule=rule)
        data = build5e.class_data(msg.class_key)
        if data is None:
            raise GameError("unknown class")
        hp_roll = None
        inline: list[dict[str, Any]] = []
        if msg.hp == "roll":
            result = chat.roll_to_dict(dice_roll(f"1d{data['hit_die']}"))
            inline.append(result)
            hp_roll = int(result["total"])
        self._no_hidden(player, [k for ks in msg.choices.values() for k in ks])
        out = build5e.level_up(sheet, msg.class_key, hp_roll, msg.choices)
        if errors := build5e.validate(out.build, self._buy_rule()):
            raise GameError(errors[0]["message"])
        gained = out.hp.max - sheet.hp.max
        if advancement == "milestone" and sheet.levels_granted:
            out.levels_granted = sheet.levels_granted - 1
        async with self._commit(
            "char.level_up", f'"{character.name}" reached level {out.level}'
        ) as s:
            await s.execute(
                update(Character).where(Character.id == character.id).values(sheet=out.model_dump())
            )
        character.sheet = out.model_dump()
        self._broadcast_character(character, character.player_id)
        await self._sync_tokens(character)
        fields: list[list[Any]] = [
            [L("Class"), out.classes],
            [L("Hit points"), L("+{n} (max {max})", n=gained, max=out.hp.max)],
        ]
        if inline:
            fields.insert(1, [L("Hit die"), "[[#0]]"])
        template = {
            "name": "default",
            "title": L("{name}: level {level}", name=character.name, level=out.level),
            "fields": fields,
        }
        await self._post_chat(
            player, character.name, "", {"main": None, "inline": inline, "template": template}
        )
        # The sender sees what the level gave: the hit die (rolled or average) and the HP.
        con = modifier(out.abilities.con)
        conn.send(
            {
                "type": "char.leveled",
                "rid": msg.rid,
                "character_id": character.id,
                "level": out.level,
                "die": int(data["hit_die"]),
                "roll": hp_roll,
                "hp_die": out.build.hp_rolls[-1] if out.build.hp_rolls else 0,
                "con": con,
                "gained": gained,
                "hp_max": out.hp.max,
            }
        )


def with_hp_rolls(build: Build, base: Sheet) -> Build:
    """The hit points already rolled at the levels the character has, which the wizard does
    not send; dropped when its classes change."""
    rolls = base.build.hp_rolls
    if not rolls or [c.key for c in base.build.classes] != [
        c.key for c in build.classes[: len(base.build.classes)]
    ]:
        return build
    return build.model_copy(update={"hp_rolls": list(rolls)})


def compendium_sizes(build: Build) -> list[str]:
    species = build5e.entry("species", build.species) if build.species else None
    return list(species["sizes"]) if species else []


def _derive(sheet: Sheet) -> dict[str, Any]:
    from app.rules5e.sheet import derive

    return derive(sheet.model_dump())


def equip_new(sheet: Sheet, build: Build, picks: dict[str, str]) -> Sheet:
    """Starting equipment of a new character: the A packs (items, gold) or the B gold, with the
    best armor, a shield and the weapons equipped."""
    items: list[Item] = []
    gold = 0
    sources = []
    if build.classes:
        sources.append(("class", build5e.class_data(build.classes[0].key)))
    if build.background:
        sources.append(("background", build5e.entry("background", build.background)))
    for which, data in sources:
        if not data:
            continue
        eq = data["equipment"]
        if picks.get(which, "A") == "B":
            gold += eq["B_gp"]
            continue
        gold += eq["A_gp"]
        for key, qty in eq["A"]:
            entry = compendium.get("item", key) if key.startswith("srd-2024_") else None
            if entry:
                item = inventory.item_from_entry(entry, str(uuid.uuid4()), qty)
            else:
                item = Item(id=str(uuid.uuid4()), name=key[:80], kind="gear", qty=qty)
            items = inventory.stack(items, item, any_kind=True)
    training = (
        set((build5e.class_data(build.classes[0].key) or {}).get("armor", []))
        if build.classes
        else set()
    )
    armor = [i for i in items if i.kind == "armor" and i.armor and i.armor.category in training]
    best = max(armor, key=lambda i: i.armor.base if i.armor else 0, default=None)
    two_handed = False
    for i in items:
        if i.weapon:
            i.equipped = True
            two_handed = two_handed or "two_handed" in i.weapon.properties
    if best:
        best.equipped = True
    for i in items:
        if i.kind == "shield" and "shield" in training:
            i.equipped = True
            break
    del two_handed
    out = sheet.model_copy(update={"inventory": items[:200]})
    out.currency.gp += gold
    return build5e.normalize(out)
