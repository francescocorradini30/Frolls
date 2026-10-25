"""Games of the signed-in user: list, create, invite links, join, delete."""

import secrets
import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select, text

from app import auth
from app.db import session_scope
from app.game import rooms
from app.game.protocol import Color
from app.models import DEFAULT_GAME_ID, Game, Player, User

router = APIRouter(prefix="/api", tags=["games"])
Me = Annotated[User, Depends(auth.current_user)]


def _code() -> str:
    return secrets.token_urlsafe(12)


async def _owned(game_id: int, user: User) -> Game:
    async with session_scope() as s:
        game = await s.get(Game, game_id)
    if game is None:
        raise HTTPException(404, "game not found")
    if game.owner_id != user.id:
        raise HTTPException(403, "only the game's owner can do that")
    return game


@router.get("/games")
async def my_games(user: Me) -> list[dict[str, Any]]:
    """Games I have a player in (the open test table is listed for everyone)."""
    async with session_scope() as s:
        mine = list(
            await s.execute(
                select(Player, Game)
                .join(Game, Game.id == Player.game_id)
                .where(Player.user_id == user.id)
            )
        )
        counts: dict[int, int] = {
            game_id: n
            for game_id, n in await s.execute(
                select(Player.game_id, func.count()).group_by(Player.game_id)
            )
        }
    out = [
        {
            "id": game.id,
            "name": game.name,
            "owner": game.owner_id == user.id,
            "is_gm": player.is_gm,
            "player": player.name,
            "players": counts.get(game.id, 0),
            "invite_code": game.invite_code if game.owner_id == user.id else None,
            "archived": game.archived,
        }
        for player, game in mine
        if game.owner_id is not None
    ]
    out.sort(key=lambda g: g["name"].casefold())
    out.append(
        {
            "id": DEFAULT_GAME_ID,
            "name": "Open test table",
            "owner": False,
            "is_gm": False,
            "player": None,
            "players": counts.get(DEFAULT_GAME_ID, 0),
            "invite_code": None,
            "open": True,
        }
    )
    return out


class NewGame(BaseModel):
    name: Annotated[str, Field(min_length=1, max_length=120)]
    color: Color


@router.post("/games")
async def create_game(body: NewGame, user: Me) -> dict[str, Any]:
    """A new game: I own it and I am its GM."""
    async with session_scope() as s:
        # The open table is inserted with id 1 by hand: keep the id sequence past it.
        await s.execute(
            text(
                "SELECT setval(pg_get_serial_sequence('games', 'id'), (SELECT MAX(id) FROM games))"
            )
        )
        game = Game(
            name=body.name.strip(), owner_id=user.id, invite_code=_code(),
            player_page_overrides={}, turn_order=[], settings={"round": 0},
        )  # fmt: skip
        s.add(game)
        await s.flush()
        s.add(Player(id=str(uuid.uuid4()), game_id=game.id, user_id=user.id, name=user.name,
                     color=body.color, is_gm=True, settings={}))  # fmt: skip
        game_id, code = game.id, game.invite_code
    return {"id": game_id, "invite_code": code}


class GamePatch(BaseModel):
    name: Annotated[str, Field(min_length=1, max_length=120)] | None = None
    archived: bool | None = None


@router.patch("/games/{game_id}")
async def update_game(game_id: int, body: GamePatch, user: Me) -> dict[str, Any]:
    """Rename or (un)archive a game. An archived game keeps everything but takes no new players."""
    await _owned(game_id, user)
    name = body.name.strip() if body.name is not None else None
    if name == "":
        raise HTTPException(422, "the name cannot be empty")
    async with session_scope() as s:
        row = await s.get(Game, game_id)
        assert row is not None
        if name is not None:
            row.name = name
        if body.archived is not None:
            row.archived = body.archived
        out = {"id": row.id, "name": row.name, "archived": row.archived}
    loaded = rooms.loaded(game_id)
    if loaded and loaded.game:
        loaded.game.name, loaded.game.archived = out["name"], out["archived"]
    return out


@router.post("/games/{game_id}/invite")
async def new_invite(game_id: int, user: Me) -> dict[str, str]:
    """A new invite link; the old one stops working."""
    game = await _owned(game_id, user)
    code = _code()
    async with session_scope() as s:
        row = await s.get(Game, game.id)
        assert row is not None
        row.invite_code = code
    loaded = rooms.loaded(game_id)
    if loaded and loaded.game:
        loaded.game.invite_code = code
    return {"invite_code": code}


@router.delete("/games/{game_id}")
async def delete_game(game_id: int, user: Me) -> dict[str, bool]:
    await _owned(game_id, user)
    async with session_scope() as s:
        await s.execute(delete(Game).where(Game.id == game_id))
    await rooms.close(game_id)
    return {"ok": True}


async def _invited(code: str) -> Game:
    async with session_scope() as s:
        game = await s.scalar(select(Game).where(Game.invite_code == code))
    if game is None:
        raise HTTPException(404, "this invite link is not valid any more")
    if game.archived:
        raise HTTPException(410, "this game is archived")
    return game


@router.get("/invite/{code}")
async def invite_info(code: str) -> dict[str, Any]:
    game = await _invited(code)
    async with session_scope() as s:
        gm = await s.scalar(select(Player.name).where(Player.game_id == game.id, Player.is_gm))
    return {"game_id": game.id, "name": game.name, "gm": gm}


class JoinBody(BaseModel):
    name: Annotated[str, Field(min_length=1, max_length=60)] | None = None
    color: Color


@router.post("/invite/{code}/join")
async def join(code: str, body: JoinBody, user: Me) -> dict[str, Any]:
    """Become a player of the game (joining again returns the same player)."""
    game = await _invited(code)
    async with session_scope() as s:
        existing = await s.scalar(
            select(Player).where(Player.game_id == game.id, Player.user_id == user.id)
        )
        if existing is None:
            name = (body.name or user.name).strip()[:60]
            s.add(
                Player(
                    id=str(uuid.uuid4()), game_id=game.id, user_id=user.id, name=name,
                    color=body.color, is_gm=False, settings={},
                )
            )  # fmt: skip
    # A room already in memory learns about the new player on their hello.
    loaded = rooms.loaded(game.id)
    if loaded is not None and existing is None:
        await loaded.reload_players()
    return {"game_id": game.id}
