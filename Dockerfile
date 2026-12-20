# Frolls in one container: the backend serves the API, the WebSocket and the built frontend.
# Used by the playtest hosting on Render (render.yaml); a VPS uses deploy/ instead.

# --- Frontend build -------------------------------------------------------------------------
FROM node:22-slim AS frontend
WORKDIR /app
# The root package.json holds the single app version (read by vite.config.ts).
COPY package.json ./
COPY frontend/package.json frontend/package-lock.json frontend/
RUN npm --prefix frontend ci
COPY frontend frontend
RUN npm --prefix frontend run build

# --- Backend ---------------------------------------------------------------------------------
FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    FROLLS_ENV_FILE=/nonexistent \
    FROLLS_STATIC_DIR=/app/frontend/dist \
    FROLLS_UPLOAD_DIR=/data/uploads
WORKDIR /app
COPY package.json ./
COPY backend/pyproject.toml backend/
COPY backend/app backend/app
# Editable: the code stays in /app/backend, next to /app/package.json (the app version) and the
# compendium data files.
RUN pip install --no-cache-dir -e ./backend
COPY backend/alembic.ini backend/
COPY backend/migrations backend/migrations
COPY --from=frontend /app/frontend/dist frontend/dist
RUN mkdir -p /data/uploads && useradd --system frolls && chown frolls /data/uploads
USER frolls
WORKDIR /app/backend
EXPOSE 8000
# Migrations first, then one server process (the game state lives in memory: never more).
CMD alembic upgrade head && exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}" \
    --proxy-headers --forwarded-allow-ips '*' --timeout-graceful-shutdown 5
