"""The character wizard's catalog: classes, species, backgrounds and feats without long texts.

Immutable per version: the client asks with ?v=<catalog_v from welcome> and caches it forever.
"""

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from app import compendium

router = APIRouter(prefix="/api", tags=["compendium"])


@router.get("/compendium/catalog")
async def catalog(v: str = "") -> JSONResponse:
    headers = (
        {"Cache-Control": "public, max-age=31536000, immutable"}
        if v == compendium.catalog_version()
        else {"Cache-Control": "no-cache"}
    )
    return JSONResponse(compendium.catalog(), headers=headers)
