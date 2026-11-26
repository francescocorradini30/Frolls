"""Apply the item audit (scripts/srd_items.py) to app/compendium/data/items.json in place,
without downloading or converting the rest again.

    .venv/Scripts/python scripts/apply_item_audit.py
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from srd_items import ITEM_AUDIT, apply_audit  # noqa: E402

from app.rules5e import inventory  # noqa: E402

PATH = Path(__file__).resolve().parent.parent / "app" / "compendium" / "data" / "items.json"


def main() -> None:
    items = json.loads(PATH.read_text(encoding="utf8"))
    keys = {i["key"] for i in items}
    missing = set(ITEM_AUDIT) - keys
    if missing:
        sys.exit(f"not in items.json: {sorted(missing)}")
    out = apply_audit(items)
    by_key = {i["key"]: i for i in out}
    for entry in out:
        base = by_key.get((entry.get("bases") or [""])[0])
        inventory.item_from_entry(entry, "x", base=base)
    PATH.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf8")
    print(f"{PATH}: {sum(1 for i in out if i.get('automation'))} items audited, {len(out)} items")


if __name__ == "__main__":
    main()
