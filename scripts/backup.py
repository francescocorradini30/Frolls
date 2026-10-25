"""Database and uploads backup with rotation, and a restore test.

    python scripts/backup.py                 # dump now, keep 7 daily and 4 weekly
    python scripts/backup.py --restore-test  # restore the newest dump into a scratch database

The database is FROLLS_DATABASE_URL (default: the development database). Backups go to
`backups/` (gitignored), or --dir. Run it daily from the host's scheduler (Task Scheduler on
Windows, a cron job or systemd timer in production). Needs the PostgreSQL client tools on the
PATH (or in the default Windows install folder).
"""

import argparse
import os
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parent.parent
UPLOADS = ROOT / "backend" / "uploads"
DEFAULT_URL = "postgresql+asyncpg://frolls:frolls@localhost:5432/frolls_dev"
SCRATCH_DB = "frolls_restore_test"
KEEP_DAILY = 7
KEEP_WEEKLY = 4


def tool(name: str) -> str:
    found = shutil.which(name)
    if found:
        return found
    for version in ("17", "16", "15"):
        exe = Path(f"C:/Program Files/PostgreSQL/{version}/bin/{name}.exe")
        if exe.exists():
            return str(exe)
    sys.exit(f"{name} not found: install the PostgreSQL client tools or add them to the PATH")


def connection(url: str) -> tuple[list[str], dict[str, str], str]:
    """Command line flags, environment and database name for the libpq tools."""
    parts = urlsplit(url.replace("+asyncpg", ""))
    flags = ["-h", parts.hostname or "localhost", "-p", str(parts.port or 5432)]
    if parts.username:
        flags += ["-U", unquote(parts.username)]
    env = os.environ.copy()
    if parts.password:
        env["PGPASSWORD"] = unquote(parts.password)
    return flags, env, parts.path.lstrip("/")


def run(cmd: list[str], env: dict[str, str]) -> str:
    done = subprocess.run(cmd, check=False, env=env, capture_output=True, text=True)
    if done.returncode != 0:
        sys.exit(f"{Path(cmd[0]).stem} failed: {done.stderr.strip()}")
    return done.stdout


def rotate(folder: Path, keep: int) -> None:
    dumps = sorted(folder.glob("frolls-*.dump"))
    for old in dumps[:-keep]:
        old.unlink()
        old.with_suffix(".zip").unlink(missing_ok=True)


def backup(url: str, out: Path) -> Path:
    flags, env, db = connection(url)
    daily, weekly = out / "daily", out / "weekly"
    daily.mkdir(parents=True, exist_ok=True)
    weekly.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    dump = daily / f"frolls-{stamp}.dump"
    run([tool("pg_dump"), *flags, "-Fc", "-f", str(dump), db], env)
    if UPLOADS.is_dir():
        shutil.make_archive(str(dump.with_suffix("")), "zip", UPLOADS)
    # One weekly copy: when the newest weekly one is a week old (or there is none).
    weeklies = sorted(weekly.glob("frolls-*.dump"))
    newest = datetime.strptime(weeklies[-1].stem[7:], "%Y%m%d-%H%M%S") if weeklies else None
    if newest is None or (datetime.now() - newest).days >= 7:
        for f in daily.glob(f"frolls-{stamp}.*"):
            shutil.copy2(f, weekly / f.name)
    rotate(daily, KEEP_DAILY)
    rotate(weekly, KEEP_WEEKLY)
    print(f"backup: {dump} ({dump.stat().st_size / 1024:.0f} KiB)")
    return dump


COUNTS = """SELECT string_agg(format('%s=%s', table_name,
  (xpath('/row/c/text()', query_to_xml(format('SELECT count(*) AS c FROM %I', table_name),
  false, true, '')))[1]::text), ',' ORDER BY table_name)
FROM information_schema.tables WHERE table_schema = 'public' AND table_type = 'BASE TABLE'"""


def row_counts(flags: list[str], env: dict[str, str], db: str) -> dict[str, int]:
    out = run([tool("psql"), *flags, "-d", db, "-tAc", COUNTS], env).strip()
    return {k: int(v) for k, v in (pair.split("=") for pair in out.split(",") if pair)}


def restore_test(url: str, out: Path) -> None:
    """Restore the newest dump into a scratch database and compare it with the live one."""
    dumps = sorted((out / "daily").glob("frolls-*.dump"))
    if not dumps:
        sys.exit("restore test: no backup yet")
    flags, env, db = connection(url)
    run([tool("dropdb"), *flags, "--if-exists", SCRATCH_DB], env)
    run([tool("createdb"), *flags, SCRATCH_DB], env)
    try:
        run([tool("pg_restore"), *flags, "--no-owner", "-d", SCRATCH_DB, str(dumps[-1])], env)
        restored = row_counts(flags, env, SCRATCH_DB)
        live = row_counts(flags, env, db)
        if "alembic_version" not in restored or set(restored) != set(live):
            sys.exit(f"restore test FAILED: tables differ ({sorted(set(live) ^ set(restored))})")
        # The live database may have grown since the dump; it never has fewer rows to restore.
        short = [t for t, n in restored.items() if n > live[t]]
        print(f"restore test OK: {dumps[-1].name}, {len(restored)} tables, "
              f"{sum(restored.values())} rows" + (f" (live has fewer in {short})" if short else ""))  # fmt: skip
    finally:
        run([tool("dropdb"), *flags, "--if-exists", SCRATCH_DB], env)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--restore-test", action="store_true", help="test the newest backup")
    parser.add_argument("--dir", type=Path, default=ROOT / "backups", help="backup folder")
    args = parser.parse_args()
    url = os.environ.get("FROLLS_DATABASE_URL", DEFAULT_URL)
    if args.restore_test:
        restore_test(url, args.dir)
    else:
        backup(url, args.dir)


if __name__ == "__main__":
    main()
