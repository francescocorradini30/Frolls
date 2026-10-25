from fastapi import APIRouter
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app import __version__
from app.db import engine

router = APIRouter(tags=["health"])


@router.get("/health")
async def health() -> JSONResponse:
    """For uptime monitors and the publish script: the app answers and the database too."""
    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
    except Exception:  # noqa: BLE001 - any failure means "down" to a monitor
        return JSONResponse({"status": "db down", "version": __version__}, status_code=503)
    return JSONResponse({"status": "ok", "version": __version__})
