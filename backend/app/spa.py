"""The built frontend (vite build), served by the backend itself in production.

Hashed files under assets/ are cached for good; any other path that is not a file gets
index.html, so /game/3 or /join/<code> load the app. API paths and missing assets get a 404.
"""

from starlette.exceptions import HTTPException
from starlette.responses import Response
from starlette.staticfiles import StaticFiles
from starlette.types import Scope

NOT_APP = ("api/", "ws/", "uploads/", "assets/", "health")


class SpaFiles(StaticFiles):
    async def get_response(self, path: str, scope: Scope) -> Response:
        rel = path.replace("\\", "/")  # Windows separators
        try:
            response = await super().get_response(path, scope)
        except HTTPException as e:
            if e.status_code != 404 or rel.startswith(NOT_APP):
                raise
            response = await super().get_response("index.html", scope)
        immutable = rel.startswith("assets/") and response.status_code == 200
        response.headers["Cache-Control"] = (
            "public, max-age=31536000, immutable" if immutable else "no-cache"
        )
        return response
