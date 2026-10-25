"""Publish the current version on this machine: the same steps every time, stopping at the first
failure.

    python scripts/publish.py            # pull, install, build, migrate, restart, check
    python scripts/publish.py --no-pull  # publish the checked-out code as it is

Runs on the host itself (the Linux server, or the PC that serves the game), from the repository
checkout, with the backend venv. Settings come from backend/.env.production (a copy of
backend/.env.production.example); the app refuses settings that are unsafe on a public address
(see Settings.unsafe). On Linux the server is the `frolls` systemd service
(deploy/frolls.service); elsewhere restart `npm run serve`.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

os.environ.setdefault("FROLLS_ENV_FILE", str(Path(__file__).resolve().parents[1]
                                             / "backend" / ".env.production"))
from app.config import ENV_FILE, settings

ROOT = Path(__file__).resolve().parent.parent
BACKEND = ROOT / "backend"
FRONTEND = ROOT / "frontend"
BIN = BACKEND / ".venv" / ("Scripts" if sys.platform == "win32" else "bin")
HEALTH = "http://127.0.0.1:8000/health"


def step(title: str, cmd: list[str], cwd: Path = ROOT) -> None:
    print(f"\n== {title}", flush=True)
    if subprocess.run(cmd, cwd=cwd, check=False).returncode != 0:
        sys.exit(f"publish stopped: {title} failed")


def npm() -> str:
    found = shutil.which("npm")
    if not found:
        sys.exit("npm not found: install Node.js")
    return found


def output(cmd: list[str]) -> str:
    return subprocess.run(cmd, cwd=ROOT, check=True, capture_output=True, text=True).stdout


def swap(fresh: Path, dist: Path) -> None:
    old = dist.with_name(dist.name + "-old")
    shutil.rmtree(old, ignore_errors=True)
    if dist.exists():
        dist.rename(old)
    fresh.rename(dist)
    shutil.rmtree(old, ignore_errors=True)


def restart() -> None:
    if sys.platform.startswith("linux") and shutil.which("systemctl"):
        step("restart", ["sudo", "systemctl", "restart", "frolls"])
    else:
        print("\n== restart: stop and start `npm run serve` now (it runs the new build)")


def wait_healthy(expected: str, seconds: int = 60) -> None:
    print("\n== health", flush=True)
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(HEALTH, timeout=3) as r:
                body = json.loads(r.read())
            if body.get("status") == "ok" and body.get("version") == expected:
                print(f"Frolls {expected} is up")
                return
        except OSError:
            pass
        time.sleep(2)
    sys.exit(f"publish: {HEALTH} did not answer ok with version {expected} in {seconds} s")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--no-pull", action="store_true", help="skip git pull")
    parser.add_argument("--no-restart", action="store_true", help="build and migrate only")
    args = parser.parse_args()

    if not ENV_FILE.is_file():
        sys.exit(f"{ENV_FILE} is missing: copy backend/.env.production.example and fill it in")
    if problems := settings.unsafe():
        sys.exit("unsafe settings:\n- " + "\n- ".join(problems))
    if not settings.static_dir:
        print("warning: FROLLS_STATIC_DIR is empty, the backend will not serve the app")
    if output(["git", "status", "--porcelain", "--untracked-files=no"]).strip():
        sys.exit("local changes in the checkout: commit or discard them first")

    if not args.no_pull:
        step("pull", ["git", "pull", "--ff-only"])
    step("backend packages", [str(BIN / "python"), "-m", "pip", "install", "-q", "-e", "."],
         BACKEND)
    step("frontend packages", [npm(), "ci", "--no-audit", "--no-fund"], FRONTEND)
    # Built next to the live one and swapped in at the end: the running server keeps serving
    # a whole build meanwhile.
    dist = (BACKEND / (settings.static_dir or "../frontend/dist")).resolve()
    fresh = dist.with_name(dist.name + "-next")
    step("frontend build", [npm(), "run", "build", "--", "--outDir", str(fresh),
                            "--emptyOutDir"], FRONTEND)
    step("database migrations", [str(BIN / "alembic"), "upgrade", "head"], BACKEND)
    swap(fresh, dist)
    if args.no_restart:
        return
    restart()
    version = json.loads((ROOT / "package.json").read_text(encoding="utf-8"))["version"]
    wait_healthy(version)


if __name__ == "__main__":
    main()
