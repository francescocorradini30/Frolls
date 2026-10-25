"""The players of the game, for the join screen's "Rejoin as" (until accounts exist)."""

from typing import Any

from fastapi import APIRouter

from app.game.server import server

router = APIRouter(prefix="/api", tags=["players"])


@router.get("/players")
async def players() -> list[dict[str, Any]]:
    online = server._online_ids()
    return [
        {"id": p.id, "name": p.name, "color": p.color, "is_gm": p.is_gm, "online": p.id in online}
        for p in sorted(server.players.values(), key=lambda p: p.name.casefold())
    ]
