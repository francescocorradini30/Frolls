"""Serve the published game from this machine: one uvicorn process with the built frontend.

    python scripts/serve.py           # http://127.0.0.1:8000, settings from backend/.env.production
    python scripts/serve.py --tunnel  # also start the Cloudflare Tunnel named in FROLLS_TUNNEL

For a PC that hosts the group's games (the Linux server uses deploy/frolls.service instead).
Build first with `python scripts/publish.py --no-pull --no-restart`. Only one backend may run
(the game state lives in memory), so a leftover Frolls server on port 8000 is stopped first.
The tunnel (`cloudflared`) gives the PC an HTTPS address without opening router ports; the
same Job Object as the dev launcher stops it together with the server.
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

os.environ.setdefault("FROLLS_ENV_FILE", str(Path(__file__).resolve().parents[1]
                                             / "backend" / ".env.production"))
from app.config import ENV_FILE, settings
from dev import API_PORT, BACKEND, free_port, kill_on_exit, pump


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--tunnel", action="store_true", help="start the Cloudflare Tunnel too")
    args = parser.parse_args()

    if not ENV_FILE.is_file():
        sys.exit(f"{ENV_FILE} is missing: copy backend/.env.production.example and fill it in")
    if problems := settings.unsafe():
        sys.exit("unsafe settings:\n- " + "\n- ".join(problems))
    dist = (BACKEND / settings.static_dir).resolve() if settings.static_dir else None
    if dist is None or not (dist / "index.html").is_file():
        sys.exit("no built frontend: set FROLLS_STATIC_DIR and run "
                 "`python scripts/publish.py --no-pull --no-restart`")

    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    kill_on_exit()
    free_port(API_PORT)
    env = os.environ | {"PYTHONUNBUFFERED": "1"}
    procs = {
        "api": subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1",
             "--port", str(API_PORT), "--proxy-headers", "--timeout-graceful-shutdown", "5"],
            cwd=BACKEND, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        )
    }
    if args.tunnel:
        name = os.environ.get("FROLLS_TUNNEL", "frolls")
        cloudflared = shutil.which("cloudflared")
        if not cloudflared:
            sys.exit("cloudflared not found: winget install Cloudflare.cloudflared")
        procs["tunnel"] = subprocess.Popen(
            [cloudflared, "tunnel", "run", name],
            env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        )
    for name, proc in procs.items():
        threading.Thread(target=pump, args=(name, proc), daemon=True).start()
    print(f"[serve] Frolls on http://127.0.0.1:{API_PORT}, public address {settings.public_url}")

    try:
        while all(p.poll() is None for p in procs.values()):
            time.sleep(0.5)
        dead = next(n for n, p in procs.items() if p.poll() is not None)
        print(f"[serve] {dead} exited with code {procs[dead].returncode}, stopping")
        return 1
    except KeyboardInterrupt:
        return 0
    finally:
        for proc in procs.values():
            if proc.poll() is None:
                proc.kill()


if __name__ == "__main__":
    sys.exit(main())
