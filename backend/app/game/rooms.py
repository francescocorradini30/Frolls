"""One GameServer per game, loaded on first use. Game 1, the open test table, is `server`."""

from app.game.server import GameServer, server
from app.models import DEFAULT_GAME_ID

_rooms: dict[int, GameServer] = {}


def room(game_id: int) -> GameServer:
    if game_id == DEFAULT_GAME_ID:
        return server
    found = _rooms.get(game_id)
    if found is None:
        found = _rooms[game_id] = GameServer(game_id)
    return found


def loaded(game_id: int) -> GameServer | None:
    """The room if it is in memory (its online players are known), else None."""
    return server if game_id == DEFAULT_GAME_ID else _rooms.get(game_id)


async def close(game_id: int) -> None:
    """Drop a deleted game's room, disconnecting whoever is in it."""
    gone = _rooms.pop(game_id, None)
    if gone is None:
        return
    for conn in list(gone.connections):
        try:
            await conn.ws.close(code=4404)
        except Exception:
            pass


def all_ids() -> list[int]:
    """Games whose room is in memory."""
    return [DEFAULT_GAME_ID, *_rooms]


def reset() -> None:
    """Tests: forget every room but the open table."""
    _rooms.clear()
