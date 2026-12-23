"""GameServer handlers: journal, macros."""

from __future__ import annotations

import re
import uuid
from typing import Any

from sqlalchemy import delete, update

from app.game import macros
from app.game import protocol as p
from app.game.serialize import (
    character_dict,
    folder_dict,
    handout_dict,
    macro_dict,
)
from app.game.server.base import (
    PLAYER_CHARACTER_FIELDS,
    Connection,
    GameError,
    ServerBase,
    _number,
)
from app.models import (
    Character,
    Handout,
    JournalFolder,
    Macro,
    MapObject,
    Player,
)
from app.rules5e import build as build5e
from app.rules5e import lookup


class JournalMixin(ServerBase):
    # --- Journal -------------------------------------------------------------

    def _sees_character(self, player: Player, character: Character) -> bool:
        """GMs see every character; a player sees only the ones they play."""
        return player.is_gm or character.player_id == player.id

    def _journal_for(self, player: Player) -> dict[str, Any]:
        return {
            "characters": [
                character_dict(c, player.is_gm)
                for c in self.characters.values()
                if self._sees_character(player, c)
            ],
            "handouts": [
                handout_dict(h, player.is_gm)
                for h in self.handouts.values()
                if self._sees_handout(player, h)
            ],
            # Player characters a player without one may take.
            "claimable": (
                [{"id": c.id, "name": c.name, "avatar": c.avatar} for c in self._claimable()]
                if not player.is_gm and self.option_or("player_claim", True)
                else []
            ),
            # Folders organise the GM's journal; players see their entries flat.
            "folders": [folder_dict(f) for f in self.folders.values()] if player.is_gm else [],
        }

    def _sees_handout(self, player: Player, handout: Handout) -> bool:
        """GMs see every handout; a player the ones shared with them (not archived)."""
        if player.is_gm:
            return True
        shared = handout.shared_with or []
        return not handout.archived and ("all" in shared or player.id in shared)

    def _broadcast_handout(self, handout: Handout, saw_before: set[str]) -> None:
        """Send the handout to whoever sees it; remove it from players who no longer do."""
        for c in self.connections:
            if not c.player:
                continue
            if self._sees_handout(c.player, handout):
                c.send(
                    {"type": "journal.upsert", "handouts": [handout_dict(handout, c.player.is_gm)]}
                )
            elif c.player.id in saw_before:
                c.send({"type": "journal.removed", "handout_ids": [handout.id]})

    def _handout_viewers(self, handout: Handout) -> set[str]:
        return {pid for pid, pl in self.players.items() if self._sees_handout(pl, handout)}

    def _handout_values(self, patch: p.HandoutPatch) -> dict[str, Any]:
        values = patch.model_dump(exclude_unset=True)
        for key in ("name", "text", "gm_notes", "archived", "shared_with"):
            if key in values and values[key] is None:
                raise GameError("{key} cannot be empty", key=key)
        if "name" in values:
            values["name"] = values["name"].strip() or "Handout"
        if values.get("folder_id") is not None and values["folder_id"] not in self.folders:
            raise GameError("folder does not exist")
        if "shared_with" in values:
            values["shared_with"] = [
                pid for pid in dict.fromkeys(values["shared_with"])
                if pid == "all" or pid in self.players
            ]  # fmt: skip
        return values

    async def on_handout_create(self, conn: Connection, msg: p.HandoutCreate) -> None:
        self._require_gm(conn)
        if msg.id in self.handouts:
            raise GameError("id {id} already in use", id=msg.id)
        values = self._handout_values(msg.handout)
        handout = Handout(
            id=msg.id,
            game_id=self.game_id,
            **{
                "name": "New handout",
                "text": "",
                "gm_notes": "",
                "shared_with": [],
                "archived": False,
                **values,
            },
        )
        async with self._commit(msg.type, f'created handout "{handout.name}"') as s:
            s.add(handout)
        self.handouts[handout.id] = handout
        self._broadcast_handout(handout, set())

    async def on_handout_update(self, conn: Connection, msg: p.HandoutUpdate) -> None:
        self._require_gm(conn)
        handout = self.handouts.get(msg.id)
        if handout is None:
            raise GameError("handout does not exist")
        values = self._handout_values(msg.patch)
        values = {k: v for k, v in values.items() if getattr(handout, k) != v}
        if not values:
            return
        before = self._handout_viewers(handout)
        summary = (
            f'shared handout "{handout.name}"'
            if "shared_with" in values
            else (f'edited handout "{handout.name}"')
        )
        async with self._commit(msg.type, summary) as s:
            await s.execute(update(Handout).where(Handout.id == handout.id).values(**values))
        for k, v in values.items():
            setattr(handout, k, v)
        self._broadcast_handout(handout, before)

    def _shown_to(self, player: Player) -> bool:
        to = (self.showing or {}).get("to")
        return not player.is_gm and (to is None or player.id in to)

    def _send_show(self, before: dict[str, Any] | None) -> None:
        """Send what is shown to its players; close it for those who no longer get it."""
        old_to = (before or {}).get("to")
        for c in self.connections:
            if not c.player:
                continue
            if c.player.is_gm:
                c.send({"type": "show", "show": self.showing})
            elif self.showing and self._shown_to(c.player):
                c.send({"type": "show", "show": self.showing})
            elif before and (old_to is None or c.player.id in old_to):
                c.send({"type": "show", "show": None})

    async def on_show_set(self, conn: Connection, msg: p.ShowSet) -> None:
        self._require_gm(conn)
        to = [pid for pid in dict.fromkeys(msg.to) if pid in self.players] if msg.to else None
        show: dict[str, Any] = {"id": str(uuid.uuid4()), "to": to, "title": msg.title}
        if msg.handout_id:
            handout = self.handouts.get(msg.handout_id)
            if handout is None:
                raise GameError("handout does not exist")
            show.update(
                handout_id=handout.id,
                title=msg.title or handout.name,
                image=handout.image,
                text=handout.text,
            )
            if self.option_or("show_adds_to_journal", False):
                shared = list(handout.shared_with or [])
                extra = ["all"] if to is None else [pid for pid in to if pid not in shared]
                if extra and "all" not in shared:
                    await self.on_handout_update(
                        conn,
                        p.HandoutUpdate(
                            type="handout.update",
                            id=handout.id,
                            patch=p.HandoutPatch(
                                shared_with=["all"] if to is None else shared + extra
                            ),
                        ),
                    )
        elif msg.image:
            show.update(image=msg.image, text="")
        else:
            raise GameError("show a picture or a handout")
        before, self.showing = self.showing, show
        self._send_show(before)

    async def on_show_clear(self, conn: Connection, msg: p.ShowClear) -> None:
        self._require_gm(conn)
        before, self.showing = self.showing, None
        if before:
            self._send_show(before)

    async def on_handout_delete(self, conn: Connection, msg: p.HandoutDelete) -> None:
        self._require_gm(conn)
        handout = self.handouts.get(msg.id)
        if handout is None:
            raise GameError("handout does not exist")
        viewers = self._handout_viewers(handout)
        async with self._commit(msg.type, f'deleted handout "{handout.name}"') as s:
            await s.execute(delete(Handout).where(Handout.id == handout.id))
        del self.handouts[handout.id]
        for c in self.connections:
            if c.player and c.player.id in viewers:
                c.send({"type": "journal.removed", "handout_ids": [handout.id]})

    def _broadcast_character(self, character: Character, old_player: str | None) -> None:
        for c in self.connections:
            if not c.player:
                continue
            if self._sees_character(c.player, character):
                c.send(
                    {
                        "type": "journal.upsert",
                        "characters": [character_dict(character, c.player.is_gm)],
                    }
                )
            elif old_player == c.player.id:
                # Taken away from this player.
                c.send({"type": "journal.removed", "character_ids": [character.id]})

    def _broadcast_folders(self, upsert: list[JournalFolder], removed: list[str]) -> None:
        for c in self.connections:
            if c.player and c.player.is_gm:
                if upsert:
                    c.send({"type": "journal.upsert", "folders": [folder_dict(f) for f in upsert]})
                if removed:
                    c.send({"type": "journal.removed", "folder_ids": removed})

    def _get_character(self, character_id: str) -> Character:
        character = self.characters.get(character_id)
        if character is None:
            raise GameError("character does not exist")
        return character

    def _character_values(self, patch: p.CharacterPatch) -> dict[str, Any]:
        values = patch.model_dump(exclude_unset=True)
        if patch.sheet is not None:
            # The whole sheet with every default filled in, and the values it derives from
            # its inventory and build (AC, weapon attacks) written in.
            values["sheet"] = build5e.normalize(patch.sheet).model_dump()
        for key in ("name", "bio", "gm_notes", "attributes", "archived"):
            if key in values and values[key] is None:
                raise GameError("{key} cannot be empty", key=key)
        if "name" in values:
            values["name"] = values["name"].strip() or "Unnamed"
        if values.get("folder_id") is not None and values["folder_id"] not in self.folders:
            raise GameError("folder does not exist")
        if values.get("player_id") is not None and values["player_id"] not in self.players:
            raise GameError("player does not exist")
        return values

    async def on_char_create(self, conn: Connection, msg: p.CharacterCreate) -> None:
        player = conn.player
        assert player is not None
        if msg.id in self.characters:
            raise GameError("id {id} already in use", id=msg.id)
        values = self._character_values(msg.character)
        if not player.is_gm:
            # A player writes their own sheet by hand, like building one in the wizard.
            if not self.option_or("player_creation", True):
                raise GameError("only the GM builds characters in this game")
            if values.keys() - PLAYER_CHARACTER_FIELDS:
                raise GameError("only the GM can change notes, folder, player or archive")
            if (values.get("sheet") or {}).get("kind", "pc") != "pc":
                raise GameError("only the GM makes monsters")
            values["player_id"] = player.id
        character = Character(
            id=msg.id,
            game_id=self.game_id,
            **{
                "name": "New character",
                "bio": "",
                "gm_notes": "",
                "attributes": [],
                "archived": False,
                **values,
            },
        )
        async with self._commit(msg.type, f'created character "{character.name}"') as s:
            s.add(character)
        self.characters[character.id] = character
        self._broadcast_character(character, None)
        self._send_claimable()

    async def on_char_update(self, conn: Connection, msg: p.CharacterUpdate) -> None:
        player = conn.player
        assert player is not None
        character = self._get_character(msg.id)
        if msg.patch.sheet is not None and not player.is_gm:
            # The features the GM gave stay as the GM left them.
            msg.patch.sheet.granted = list((character.sheet or {}).get("granted") or [])
        values = self._character_values(msg.patch)
        if not player.is_gm:
            if character.player_id != player.id:
                raise GameError("you can only edit your own character")
            if values.keys() - PLAYER_CHARACTER_FIELDS:
                raise GameError("only the GM can change notes, folder, player or archive")
        values = {k: v for k, v in values.items() if getattr(character, k) != v}
        if not values:
            return
        old_player = character.player_id
        async with self._commit(msg.type, f'edited character "{character.name}"') as s:
            await s.execute(update(Character).where(Character.id == character.id).values(**values))
        old_sheet = character.sheet
        for k, v in values.items():
            setattr(character, k, v)
        self._broadcast_character(character, old_player)
        if values.keys() & {"player_id", "archived", "name", "avatar", "sheet"}:
            self._send_claimable()
        if "sheet" in values:
            await self._sync_tokens(character)
            if (old_sheet or {}).get("size") != (character.sheet or {}).get("size"):
                await self._fit_tokens(character)

    def _claimable(self) -> list[Character]:
        """Player characters nobody plays (offered to players without one)."""
        return [
            c
            for c in self.characters.values()
            if c.player_id is None and not c.archived and (c.sheet or {}).get("kind") == "pc"
        ]

    async def on_char_claim(self, conn: Connection, msg: p.CharacterClaim) -> None:
        player = conn.player
        assert player is not None
        if not self.option_or("player_claim", True) and not player.is_gm:
            raise GameError("the GM assigns the characters in this game")
        character = self._get_character(msg.id)
        if character not in self._claimable():
            raise GameError("{name} cannot be claimed", name=character.name)
        if not player.is_gm and self._own_character(player) is not None:
            raise GameError("you already play a character")
        async with self._commit(msg.type, f'{player.name} claimed "{character.name}"') as s:
            await s.execute(
                update(Character).where(Character.id == character.id).values(player_id=player.id)
            )
        character.player_id = player.id
        self._broadcast_character(character, None)
        self._send_claimable()

    def _send_claimable(self) -> None:
        """Tell players without a character which ones they can claim."""
        names = [{"id": c.id, "name": c.name, "avatar": c.avatar} for c in self._claimable()]
        allowed = self.option_or("player_claim", True)
        for c in self.connections:
            if c.player and not c.player.is_gm:
                c.send({"type": "journal.claimable", "characters": names if allowed else []})

    async def on_char_delete(self, conn: Connection, msg: p.CharacterDelete) -> None:
        self._require_gm(conn)
        character = self._get_character(msg.id)
        # Tokens that represented it become plain tokens.
        linked = [o for o in self.objects.values() if o.props.get("represents") == character.id]
        async with self._commit(
            msg.type, f'deleted character "{character.name}"', None, [o.id for o in linked]
        ) as s:
            await s.execute(delete(Character).where(Character.id == character.id))
            for o in linked:
                props = {k: v for k, v in o.props.items() if k != "represents"}
                await s.execute(update(MapObject).where(MapObject.id == o.id).values(props=props))
        for o in linked:
            o.props = {k: v for k, v in o.props.items() if k != "represents"}
        del self.characters[character.id]
        for c in self.connections:
            if c.player and self._sees_character(c.player, character):
                c.send({"type": "journal.removed", "character_ids": [character.id]})
        self._publish_objects(linked, [], {})
        self._send_claimable()

    async def on_folder_create(self, conn: Connection, msg: p.FolderCreate) -> None:
        self._require_gm(conn)
        if msg.id in self.folders:
            raise GameError("id {id} already in use", id=msg.id)
        if msg.parent_id is not None and msg.parent_id not in self.folders:
            raise GameError("folder does not exist")
        folder = JournalFolder(
            id=msg.id, game_id=self.game_id, name=msg.name.strip(), parent_id=msg.parent_id
        )
        async with self._commit(msg.type, f'created folder "{folder.name}"') as s:
            s.add(folder)
        self.folders[folder.id] = folder
        self._broadcast_folders([folder], [])

    async def on_folder_update(self, conn: Connection, msg: p.FolderUpdate) -> None:
        self._require_gm(conn)
        folder = self.folders.get(msg.id)
        if folder is None:
            raise GameError("folder does not exist")
        values = msg.model_dump(exclude_unset=True, include={"name", "parent_id"})
        if values.get("name") is None:
            values.pop("name", None)
        if "parent_id" in values:
            parent = values["parent_id"]
            # A folder cannot go inside itself or one of its subfolders.
            while parent is not None:
                if parent == folder.id:
                    raise GameError("a folder cannot go inside itself")
                if parent not in self.folders:
                    raise GameError("folder does not exist")
                parent = self.folders[parent].parent_id
        if not values:
            return
        async with self._commit(msg.type, f'changed folder "{folder.name}"') as s:
            await s.execute(
                update(JournalFolder).where(JournalFolder.id == folder.id).values(**values)
            )
        for k, v in values.items():
            setattr(folder, k, v)
        self._broadcast_folders([folder], [])

    async def on_folder_delete(self, conn: Connection, msg: p.FolderDelete) -> None:
        self._require_gm(conn)
        folder = self.folders.get(msg.id)
        if folder is None:
            raise GameError("folder does not exist")
        children = [f for f in self.folders.values() if f.parent_id == folder.id]
        members = [c for c in self.characters.values() if c.folder_id == folder.id]
        papers = [h for h in self.handouts.values() if h.folder_id == folder.id]
        async with self._commit(msg.type, f'deleted folder "{folder.name}"') as s:
            await s.execute(
                update(JournalFolder)
                .where(JournalFolder.parent_id == folder.id)
                .values(parent_id=folder.parent_id)
            )
            await s.execute(
                update(Character)
                .where(Character.folder_id == folder.id)
                .values(folder_id=folder.parent_id)
            )
            await s.execute(
                update(Handout)
                .where(Handout.folder_id == folder.id)
                .values(folder_id=folder.parent_id)
            )
            await s.execute(delete(JournalFolder).where(JournalFolder.id == folder.id))
        del self.folders[folder.id]
        for f in children:
            f.parent_id = folder.parent_id
        self._broadcast_folders(children, [folder.id])
        for character in members:
            character.folder_id = folder.parent_id
            self._broadcast_character(character, character.player_id)
        for handout in papers:
            handout.folder_id = folder.parent_id
            self._broadcast_handout(handout, set())

    def _speaker(self, player: Player, as_character: str | None) -> str:
        """Chat name: a player speaks as their character, the GM as whoever they pick."""
        if player.is_gm:
            if as_character is None:
                return player.name
            return self._get_character(as_character).name
        own = self._own_character(player)
        return own.name if own else player.name

    def _own_character(self, player: Player) -> Character | None:
        mine = [c for c in self.characters.values() if c.player_id == player.id and not c.archived]
        return min(mine, key=lambda c: c.name.casefold()) if mine else None

    # --- Macros --------------------------------------------------------------

    def _macros_of(self, player_id: str) -> list[Macro]:
        return [m for m in self.macros.values() if m.player_id == player_id]

    def _send_macros(self, player_id: str, upsert: list[Macro], removed: list[str]) -> None:
        """Macros are private: only the owner's connections hear about them."""
        for c in self.connections:
            if c.player and c.player.id == player_id:
                if upsert:
                    c.send({"type": "macro.upsert", "macros": [macro_dict(m) for m in upsert]})
                if removed:
                    c.send({"type": "macro.removed", "ids": removed})

    def _own_macro(self, player: Player, macro_id: str) -> Macro:
        macro = self.macros.get(macro_id)
        if macro is None or macro.player_id != player.id:
            raise GameError("macro does not exist")
        return macro

    async def on_macro_create(self, conn: Connection, msg: p.MacroCreate) -> None:
        player = conn.player
        assert player is not None
        if msg.id in self.macros:
            raise GameError("id {id} already in use", id=msg.id)
        macro = Macro(
            id=msg.id,
            game_id=self.game_id,
            player_id=player.id,
            name=_macro_name(msg.name),
            action=msg.action,
            in_bar=msg.in_bar,
        )
        async with self._commit(msg.type, f'created macro "{macro.name}"') as s:
            s.add(macro)
        self.macros[macro.id] = macro
        self._send_macros(player.id, [macro], [])

    async def on_macro_update(self, conn: Connection, msg: p.MacroUpdate) -> None:
        player = conn.player
        assert player is not None
        macro = self._own_macro(player, msg.id)
        values = msg.model_dump(exclude_none=True, include={"name", "action", "in_bar"})
        if "name" in values:
            values["name"] = _macro_name(values["name"])
        values = {k: v for k, v in values.items() if getattr(macro, k) != v}
        if not values:
            return
        async with self._commit(msg.type, f'edited macro "{macro.name}"') as s:
            await s.execute(update(Macro).where(Macro.id == macro.id).values(**values))
        for k, v in values.items():
            setattr(macro, k, v)
        self._send_macros(player.id, [macro], [])

    async def on_macro_delete(self, conn: Connection, msg: p.MacroDelete) -> None:
        player = conn.player
        assert player is not None
        macro = self._own_macro(player, msg.id)
        async with self._commit(msg.type, f'deleted macro "{macro.name}"') as s:
            await s.execute(delete(Macro).where(Macro.id == macro.id))
        del self.macros[macro.id]
        self._send_macros(player.id, [], [macro.id])


def _macro_name(name: str) -> str:
    """Macro names are called as `#Name`: no spaces."""
    cleaned = re.sub(r"[^A-Za-z0-9_\-]", "", name.replace(" ", "_"))
    if not cleaned:
        raise GameError("a macro name needs letters or digits")
    return cleaned


# Token fields readable with @{selected|…} and @{target|…}: (prop, key in the bar).
TOKEN_FIELDS = {
    "hp": ("bar1", "value"),
    "bar1": ("bar1", "value"),
    "temp_hp": ("bar2", "value"),
    "bar2": ("bar2", "value"),
}


class MacroResolver:
    """Game data for macro expansion, limited to what `player` may see."""

    def __init__(
        self,
        server: ServerBase,
        player: Player,
        selected_id: str | None,
        target_id: str | None,
    ) -> None:
        self.server = server
        self.player = player
        self.tokens = {"selected": selected_id, "target": target_id}

    def macro(self, name: str) -> str | None:
        own = self.server._macros_of(self.player.id)
        found = next((m for m in own if m.name == name), None) or next(
            (m for m in own if m.name.casefold() == name.casefold()), None
        )
        return found.action if found else None

    def _token(self, ref: str) -> MapObject:
        token_id = self.tokens[ref]
        if token_id is None:
            if ref == "target":
                raise macros.NeedTarget
            raise macros.MacroError("select a token first")
        obj = self.server.objects.get(token_id)
        if obj is None or obj.kind != "token" or not self.server._can_see(self.player, obj):
            if ref == "target":
                raise macros.MacroError("the target token does not exist")
            raise macros.MacroError("the selected token does not exist")
        return obj

    def _character(self, ref: str) -> Character:
        if ref in self.tokens:
            obj = self._token(ref)
            character = self.server.characters.get(obj.props.get("represents") or "")
            if character is None:
                if ref == "target":
                    raise macros.MacroError("the target token does not represent a character")
                raise macros.MacroError("the selected token does not represent a character")
        elif ref.startswith(macros.BOUND):
            character = self.server.characters.get(ref[1:])
        else:
            key = ref.casefold()
            character = next(
                (
                    c
                    for c in self.server.characters.values()
                    if c.name.casefold() == key and self.server._sees_character(self.player, c)
                ),
                None,
            )
        if character is None or not self.server._sees_character(self.player, character):
            if ref in self.tokens or ref.startswith(macros.BOUND):
                raise macros.MacroError("you can't read that character")
            raise macros.MacroError('no character named "{name}"', name=ref)
        return character

    def ability(self, ref: str, name: str) -> tuple[str, str]:
        character = self._character(ref)
        key = name.casefold()
        found = next((a for a in character.abilities if a["name"].casefold() == key), None)
        if found is None:
            raise macros.MacroError(
                '{character} has no ability "{name}"', character=character.name, name=name
            )
        return found["action"], character.id

    def attribute(self, ref: str, name: str, use_max: bool) -> str:
        key = name.casefold()
        if ref in self.tokens:
            obj = self._token(ref)
            if key == "token_name":
                return str(obj.props.get("name") or "")
            if key in TOKEN_FIELDS:
                if not self.player.is_gm and not self.server._shows_hp(obj):
                    raise macros.MacroError("the hit points of that creature are hidden")
                prop, _ = TOKEN_FIELDS[key]
                value = (obj.props.get(prop) or {}).get("max" if use_max else "value")
                return "0" if value is None else _number(value)
        character = self._character(ref)
        found = next((a for a in character.attributes if a["name"].casefold() == key), None)
        if found is not None:
            return found["max" if use_max else "current"] or "0"
        # No attribute of its own by that name: the 5e sheet's (wis, stealth, ac…).
        if character.sheet:
            value = lookup.sheet_value(character.sheet, name, use_max)
            if value is not None:
                return str(value)
        raise macros.MacroError(
            '{character} has no attribute "{name}"', character=character.name, name=name
        )
