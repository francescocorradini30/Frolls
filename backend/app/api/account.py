"""Sign-in (Discord, Google, development), the signed-in user, and GDPR export and erasure."""

import json
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field
from sqlalchemy import delete, select, update

from app import auth
from app.config import settings
from app.db import session_scope
from app.game import rooms
from app.models import (
    AuthIdentity,
    Character,
    ChatMessage,
    Game,
    Macro,
    Player,
    User,
)

router = APIRouter(prefix="/api", tags=["account"])

FORMER = "Former player"


def user_dict(user: User) -> dict[str, Any]:
    return {"id": user.id, "name": user.name, "email": user.email, "avatar_url": user.avatar_url}


def set_session_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        auth.COOKIE,
        token,
        max_age=settings.session_days * 86400,
        httponly=True,
        samesite="lax",
        secure=settings.cookie_secure,
        path="/",
    )


@router.get("/auth/providers")
async def providers() -> dict[str, bool]:
    out = {name: p.enabled for name, p in auth.PROVIDERS.items()}
    out["dev"] = settings.dev_login
    return out


@router.get("/auth/{provider}/start")
async def oauth_start(provider: str, next: str = "/") -> RedirectResponse:
    prov = auth.PROVIDERS.get(provider)
    if prov is None or not prov.enabled:
        raise HTTPException(404, "this sign-in is not available")
    state, cookie = auth.new_state(next)
    response = RedirectResponse(auth.authorize_url(prov, state), status_code=302)
    response.set_cookie(
        auth.STATE_COOKIE, cookie, max_age=600, httponly=True, samesite="lax",
        secure=settings.cookie_secure, path="/",
    )  # fmt: skip
    return response


@router.get("/auth/{provider}/callback")
async def oauth_callback(
    provider: str, request: Request, code: str = "", state: str = ""
) -> RedirectResponse:
    prov = auth.PROVIDERS.get(provider)
    if prov is None or not prov.enabled:
        raise HTTPException(404, "this sign-in is not available")
    next_path = auth.check_state(request.cookies.get(auth.STATE_COOKIE), state)
    if not code:
        raise HTTPException(400, "sign-in cancelled")
    subject, name, email, avatar = await auth.oauth_profile(prov, code)
    user = await auth.user_for_identity(provider, subject, name, email, avatar)
    token = await auth.create_session(user.id)
    response = RedirectResponse(f"{settings.public_url.rstrip('/')}{next_path}", status_code=302)
    set_session_cookie(response, token)
    response.delete_cookie(auth.STATE_COOKIE, path="/")
    return response


class DevLogin(BaseModel):
    name: Annotated[str, Field(min_length=1, max_length=60)]


@router.post("/auth/dev")
async def dev_login(body: DevLogin) -> dict[str, Any]:
    """Development only: a user per name (each tab keeps its own token)."""
    if not settings.dev_login:
        raise HTTPException(404, "not available")
    name = body.name.strip()
    user = await auth.user_for_identity("dev", name.casefold(), name, None, None)
    return {"token": await auth.create_session(user.id), "user": user_dict(user)}


@router.post("/auth/logout")
async def logout(request: Request, response: Response) -> dict[str, bool]:
    token = auth.token_of(request)
    if token:
        await auth.end_session(token)
    response.delete_cookie(auth.COOKIE, path="/")
    return {"ok": True}


@router.get("/me")
async def me(user: Annotated[User, Depends(auth.current_user)]) -> dict[str, Any]:
    return user_dict(user)


@router.get("/me/export")
async def export(user: Annotated[User, Depends(auth.current_user)]) -> Response:
    """GDPR access and portability: everything stored about the signed-in user."""
    async with session_scope() as s:
        identities = list(
            await s.scalars(select(AuthIdentity).where(AuthIdentity.user_id == user.id))
        )
        players = list(await s.scalars(select(Player).where(Player.user_id == user.id)))
        games = []
        for pl in players:
            game = await s.get(Game, pl.game_id)
            chars = await s.scalars(select(Character).where(Character.player_id == pl.id))
            macros = await s.scalars(select(Macro).where(Macro.player_id == pl.id))
            chat = await s.scalars(
                select(ChatMessage).where(ChatMessage.player_id == pl.id).order_by(ChatMessage.id)
            )
            games.append(
                {
                    "game": {"id": pl.game_id, "name": game.name if game else None},
                    "player": {"id": pl.id, "name": pl.name, "color": pl.color, "is_gm": pl.is_gm,
                               "settings": pl.settings},
                    "characters": [
                        {"id": c.id, "name": c.name, "bio": c.bio, "attributes": c.attributes,
                         "sheet": c.sheet}
                        for c in chars
                    ],
                    "macros": [{"name": m.name, "action": m.action} for m in macros],
                    "chat": [
                        {"at": m.created_at.isoformat(), "speaker": m.speaker, "content": m.content}
                        for m in chat
                    ],
                }
            )  # fmt: skip
    data = {
        "exported_at": datetime.now(UTC).isoformat(),
        "account": {**user_dict(user), "created_at": user.created_at.isoformat()},
        "sign_ins": [
            {"provider": i.provider, "since": i.created_at.isoformat()} for i in identities
        ],
        "games": games,
    }
    return Response(
        json.dumps(data, ensure_ascii=False, indent=2),
        media_type="application/json",
        headers={"Content-Disposition": 'attachment; filename="frolls-my-data.json"'},
    )


@router.delete("/me")
async def erase(
    user: Annotated[User, Depends(auth.current_user)], response: Response
) -> dict[str, bool]:
    """GDPR erasure: the account goes; its players stay in other people's games, anonymised;
    games it owns are deleted."""
    async with session_scope() as s:
        owned = list(await s.scalars(select(Game.id).where(Game.owner_id == user.id)))
        await s.execute(
            update(Player).where(Player.user_id == user.id).values(user_id=None, name=FORMER)
        )
        if owned:
            await s.execute(delete(Game).where(Game.id.in_(owned)))
    for game_id in owned:
        await rooms.close(game_id)
    for game_id in {r for r in rooms.all_ids()}:
        room = rooms.loaded(game_id)
        if room is None:
            continue
        for pl in room.players.values():
            if pl.user_id == user.id:
                pl.user_id, pl.name = None, FORMER
    await auth.delete_user(user.id)
    response.delete_cookie(auth.COOKIE, path="/")
    return {"ok": True}
