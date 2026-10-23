"""Download Open5e v2 pages for the SRD 5.2 document into a local cache.

The importer (import_srd.py) reads the cache, so parsing can be re-run offline and tests
never touch the network. The cache is not committed (scripts/.open5e-cache is ignored).

    .venv/Scripts/python scripts/open5e_cache.py            # missing endpoints only
    .venv/Scripts/python scripts/open5e_cache.py --refresh  # download everything again
"""

import json
import subprocess
import sys
from pathlib import Path

API = "https://api.open5e.com/v2"
CACHE = Path(__file__).resolve().parent / ".open5e-cache"
ENDPOINTS = (
    "creatures",
    "spells",
    "classes",
    "species",
    "backgrounds",
    "feats",
    "weapons",
    "armor",
    "items",
    "magicitems",
)


def fetch_all(path: str) -> list[dict]:
    # `document__key__in`: the plain `document__key` filter is ignored by some endpoints
    # (weapons, items, magic items), which then return 2014 rows too.
    url: str | None = f"{API}/{path}/?document__key__in=srd-2024&limit=200"
    items: list[dict] = []
    while url:
        # curl uses the system certificates; --ssl-no-revoke for Windows' revocation check.
        cmd = ["curl", "-sSf", "-m", "90", "--ssl-no-revoke", url]
        raw = subprocess.run(cmd, capture_output=True, check=True)
        page = json.loads(raw.stdout)
        items += page["results"]
        url = page.get("next")
        print(f"{path}: {len(items)}/{page['count']}", file=sys.stderr)
    return items


def load(path: str) -> list[dict]:
    file = CACHE / f"{path}.json"
    if not file.exists():
        refresh(path)
    return json.loads(file.read_text(encoding="utf8"))


def refresh(path: str) -> None:
    CACHE.mkdir(exist_ok=True)
    items = fetch_all(path)
    (CACHE / f"{path}.json").write_text(json.dumps(items, ensure_ascii=False), encoding="utf8")


if __name__ == "__main__":
    for endpoint in ENDPOINTS:
        if "--refresh" in sys.argv or not (CACHE / f"{endpoint}.json").exists():
            refresh(endpoint)
