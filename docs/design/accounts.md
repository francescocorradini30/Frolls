# Frolls accounts, games and privacy (spec)

This area is technical, so it was decided without a council (the owner gave a free hand). The schema (`users`, `auth_identities`, `auth_sessions`, `games.owner_id/invite_code`, `players.user_id`) and `app/auth.py` (sessions, OAuth helpers) already exist; this spec wires them in.

## Sign-in

- **Providers:** Discord and Google OAuth (authorization code). A provider's button shows only when its client id and secret are configured. The owner registers the OAuth apps last.
- **Sessions:**
  - A session is an opaque token; only its sha256 is stored, and it expires after `session_days`.
  - OAuth keeps the token in an httpOnly cookie (`frolls_session`, SameSite=Lax, Secure in production).
- **Development sign-in** (`FROLLS_DEV_LOGIN=true`, never in production):
  - `POST /api/auth/dev {name}` returns a token.
  - The token is kept in the tab's `sessionStorage` and sent as a `Bearer` header and in the WebSocket hello, so each tab can be a different user.
- **Endpoints:**
  - `GET /api/auth/providers`
  - `GET /api/auth/{provider}/start?next=`
  - `GET /api/auth/{provider}/callback`
  - `POST /api/auth/dev`
  - `POST /api/auth/logout`
  - `GET /api/me`

## Games

- **One room per game:** `app/game/rooms.py` keeps one `GameServer` in memory per game, loaded on first use. Game 1 is the open test table, served by the existing `server`.
- **The WebSocket** is `/ws/game?game=<id>`.
- **The hello:**
  - Owned game: the hello must carry a valid session (cookie or `token`). The player is the one linked to that user in that game, and name, colour and GM role come from the database, not from the client. A user with no player in the game is refused ("use the invite link").
  - Open test game (game 1): the self-declared hello still works, but only with `dev_login`, so tests and local development keep their per-tab players.
- **Endpoints:**
  - `GET /api/games`: my games.
  - `POST /api/games {name}`: the creator is the owner and its GM player.
  - `POST /api/games/{id}/invite`: a new invite code, which revokes the old one.
  - `DELETE /api/games/{id}`: owner only.
  - `GET /api/invite/{code}`: the game's name and GM.
  - `POST /api/invite/{code}/join {name?, color?}`: creates my player. Joining again returns the same player.

## Privacy (GDPR)

- `GET /api/me/export` is a JSON download of the account, its sign-ins, and per game its player, the characters it plays, its macros and its chat messages.
- `DELETE /api/me` deletes the account, its sign-ins and sessions.
  - Its players stay in their games, so games don't break, but they are anonymised ("Former player", unlinked from the user).
  - Games the user owns are deleted.
- A privacy notice page (`Privacy.svelte`) lists what is stored, why, for how long, the processors (hosting, Discord, Google) and the rights.

## Client

- **Routes:**
  - `/`: the lobby (sign in, my games, new game, join by code).
  - `/game/<id>`: the table.
  - `/join/<code>`: the invite.
  - The open test table is `/game/1`, with the old join dialog.
- `lib/net/api.ts` sends `fetch` with credentials and the dev Bearer token.

## Backups

- `scripts/backup.py` runs `pg_dump -Fc` of the database into `backups/` (gitignored) with rotation (7 daily, 4 weekly), plus a copy of `backend/uploads`.
- `--restore-test` restores the newest dump into a scratch database (`frolls_restore_test`), checks the tables and row counts, and drops it.
- Run daily by the host's scheduler (Task Scheduler on Windows, cron/systemd timer in production).
