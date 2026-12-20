# Deploying Frolls

Frolls runs as **one backend process**: the game state lives in memory, so never start two
(no autoscaling, no serverless, no free hosts that put apps to sleep). That process serves the
API, the WebSocket and the built frontend; PostgreSQL stores everything; uploads live on disk.

| Piece | Where |
|---|---|
| Settings | `backend/.env.production` (copy of `backend/.env.production.example`) |
| Publish a version | `scripts/publish.py`: pull, install, build, migrate, restart, health check |
| Serve from a PC | `scripts/serve.py` (+ Cloudflare Tunnel) |
| Linux server | `deploy/setup-server.sh`, `deploy/frolls.service`, `deploy/Caddyfile` |
| Backups | `scripts/backup.py --production`, nightly (`deploy/frolls-backup.timer` or Task Scheduler) |
| Health | `GET /health` → `{"status": "ok", "version": …}`, 503 if the database is down |

The app refuses to start on an `https://` address with development settings (dev login on,
session cookie not marked secure, debug on): see `Settings.unsafe()` in `backend/app/config.py`.

## Option A: a Linux server (recommended for real sessions)

A small VPS (2 vCPU, 4 GB, e.g. Hetzner CX22 in Germany) with Ubuntu 24.04.

1. Point the domain's DNS `A` record at the server's IP.
2. Give the server read access to the repository (a GitHub deploy key, or a public clone URL).
3. As root: `bash setup-server.sh frolls.example.com git@github.com:you/Frolls.git`

The script installs PostgreSQL, Caddy, Python and Node 22, creates the `frolls` user and the
`frolls` database (random password written into `backend/.env.production`, readable only by
`frolls`), builds the app, starts `frolls.service` and the backup timer, and opens only ports
22, 80 and 443. Caddy gets the HTTPS certificate by itself.

**New version:** commit and push, then on the server

```
cd /opt/frolls && sudo -u frolls backend/.venv/bin/python scripts/publish.py
```

It stops at the first failing step and leaves the running version alone until the build and
the migrations succeeded. Players reconnect by themselves after the restart (a few seconds).

**Logs:** `journalctl -u frolls -f`. **Backups:** `/var/lib/frolls/backups` (7 daily,
4 weekly), each one restored into a scratch database right after it is made
(`journalctl -u frolls-backup`). Copy them off the server too (e.g. `rclone` to Cloudflare R2
or any storage box): a backup on the same disk does not survive losing the server.

## Option B: this PC (group tests)

1. `copy backend\.env.production.example backend\.env.production` and fill it in: the public
   address, a separate database (e.g. `createdb -U frolls frolls`, so tests never touch
   `frolls_dev`), `FROLLS_UPLOAD_DIR` (a folder outside the checkout).
2. Build: `npm run publish -- --no-pull --no-restart`.
3. Serve: `npm run serve` (http://127.0.0.1:8000). Stop it before `npm run dev`: one backend
   at a time.
4. HTTPS without opening router ports, with a domain on Cloudflare:
   `cloudflared tunnel login`, `cloudflared tunnel create frolls`,
   `cloudflared tunnel route dns frolls play.example.com`, and a `~/.cloudflared/config.yml`
   sending `play.example.com` to `http://localhost:8000`. Then `npm run serve -- --tunnel`.
5. Nightly backup: `backend\.venv\Scripts\python scripts\backup.py --production --schedule 04:30`.

The PC must stay on during the games.

## Option C: Render free plan (playtests)

Free, no server to manage, a fixed `https://<name>.onrender.com` address, a new version on
every push. `Dockerfile` builds the frontend and the backend into one container; `render.yaml`
creates the web service and a PostgreSQL database (Frankfurt).

1. Push the repository to GitHub.
2. https://dashboard.render.com → **New → Blueprint** → pick the repository → **Apply**.
3. Wait for the first build (a few minutes), then open the address Render shows and share it.

The address is read from `RENDER_EXTERNAL_URL`; migrations run at every start. The blueprint
turns on the **dev login on the public address** (`FROLLS_DEV_LOGIN_PUBLIC=true`): anyone with
the link signs in with just a name and may join the open test table as GM. Testing only.

Limits of the free plan: the service sleeps after 15 minutes without traffic (the first visit
then waits about a minute), uploaded pictures are lost whenever it restarts or sleeps (the rest
is in the database), the free database expires after 30 days (delete it and apply the
blueprint again for a fresh one).

## Sign-in (OAuth)

Players sign in with Discord or Google; a button appears only when its client id and secret
are set. Register one app with each provider and set its redirect URI to:

- Discord (https://discord.com/developers/applications → OAuth2): `https://<address>/api/auth/discord/callback`
- Google (https://console.cloud.google.com → APIs & Services → Credentials → OAuth client ID,
  type "Web application"): `https://<address>/api/auth/google/callback`

Put the ids and secrets in `backend/.env.production` and restart. Keep the secrets out of git.
