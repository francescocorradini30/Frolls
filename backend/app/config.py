import os
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND = Path(__file__).resolve().parents[1]
# Production settings: scripts/serve.py, publish.py and backup.py --production point
# FROLLS_ENV_FILE here, so development (backend/.env) and production can share a machine.
PRODUCTION_ENV = BACKEND / ".env.production"
# Found wherever the process starts (the server, the scripts, scheduled tasks).
ENV_FILE = Path(os.environ.get("FROLLS_ENV_FILE") or BACKEND / ".env")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ENV_FILE, env_prefix="FROLLS_")

    app_name: str = "Frolls"
    debug: bool = False
    cors_origins: list[str] = ["http://localhost:5173"]
    database_url: str = "postgresql+asyncpg://frolls:frolls@localhost:5432/frolls_dev"
    chat_history_limit: int = 200
    # Tests open a new event loop per client, so pooled connections cannot be reused.
    db_null_pool: bool = False

    # Production: the built frontend (frontend/dist) served by the backend; empty = not served
    # (development uses Vite).
    static_dir: str = ""
    # Uploaded pictures; empty = backend/uploads. Tests point it elsewhere.
    upload_dir: str = ""

    # --- Accounts -----------------------------------------------------------
    # Address of the app as the browser sees it: OAuth redirects come back here.
    public_url: str = "http://localhost:5173"
    # Development only: sign in with just a name (each browser tab its own user), and the
    # old hello with a self-declared player. Never enable in production.
    dev_login: bool = False
    session_days: int = 30
    # Send the session cookie only over HTTPS (production).
    cookie_secure: bool = False
    # OAuth apps (empty = that sign-in button is hidden).
    discord_client_id: str = ""
    discord_client_secret: str = ""
    google_client_id: str = ""
    google_client_secret: str = ""

    def unsafe(self) -> list[str]:
        """Settings that must never reach a public (HTTPS) address; the app refuses to start."""
        if not self.public_url.startswith("https://"):
            return []
        problems = []
        if self.dev_login:
            problems.append("FROLLS_DEV_LOGIN is on: anyone could sign in with just a name")
        if not self.cookie_secure:
            problems.append("FROLLS_COOKIE_SECURE is off: the session cookie could leak over HTTP")
        if self.debug:
            problems.append("FROLLS_DEBUG is on: errors would show tracebacks to players")
        return problems


settings = Settings()
