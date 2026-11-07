"""Apply the spell audit (scripts/srd_spells.py) to app/compendium/data/spells.json in
place, without downloading or converting the rest again (a full import also rewrites
fields the audit doesn't touch).

    .venv/Scripts/python scripts/apply_spell_audit.py
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from srd_spells import SPELL_AUDIT  # noqa: E402

from app.rules5e.sheet import SpellDef  # noqa: E402

PATH = Path(__file__).resolve().parent.parent / "app" / "compendium" / "data" / "spells.json"


def main() -> None:
    spells = json.loads(PATH.read_text(encoding="utf8"))
    names = {s["name"] for s in spells}
    missing = set(SPELL_AUDIT) - names
    if missing:
        sys.exit(f"not in spells.json: {sorted(missing)}")
    for entry in spells:
        fix = SPELL_AUDIT.get(entry["name"])
        if fix:
            entry["spell"] |= fix
            SpellDef.model_validate(entry["spell"])
    PATH.write_text(json.dumps(spells, ensure_ascii=False, separators=(",", ":")), encoding="utf8")
    print(f"{PATH}: {sum(s['name'] in SPELL_AUDIT for s in spells)} spells audited")


if __name__ == "__main__":
    main()
