from fastapi import APIRouter, WebSocket

from app.db import session_scope
from app.game.rooms import room
from app.models import DEFAULT_GAME_ID, Game

router = APIRouter()


@router.websocket("/ws/game")
async def game_socket(ws: WebSocket, game: int = DEFAULT_GAME_ID) -> None:
    await ws.accept()
    if not await game_exists(game):
        await ws.close(code=4404)
        return
    await room(game).serve(ws)


async def game_exists(game_id: int) -> bool:
    if game_id == DEFAULT_GAME_ID:
        return True  # created on first load
    async with session_scope() as s:
        return await s.get(Game, game_id) is not None
