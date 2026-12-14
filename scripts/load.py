"""Phase 1 — Loading. Downloads the 19 sources into storage/raw/.

Usage:
    python scripts/load.py                 # all sources
    python scripts/load.py G2 O5           # only these ids
    python scripts/load.py --save-html     # also keep the downloaded pages in
                                           # storage/raw/originals/ (for debugging parsers)
    python scripts/load.py --from-snapshots  # build from storage/snapshots/ (no network)
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from mfbot.loading import load_all  # noqa: E402

GROWW_FIELDS_EXPECTED = 6  # expense ratio, exit load, min SIP, riskometer, benchmark, managers


def main(argv: list[str]) -> int:
    save = "--save-html" in argv
    snapshots = "--from-snapshots" in argv
    only = [a for a in argv if not a.startswith("--")] or None
    report = load_all(only=only, save_originals=save, from_snapshots=snapshots)

    print(f"\n{'id':<5} {'kind':<13} {'status':<6} {'fields':>6} {'sections':>8} {'chars':>7}  note")
    print("-" * 72)
    for r in report:
        note = r["note"]
        if r["kind"] == "groww_scheme" and r["status"] != "error" and r["fields"] < GROWW_FIELDS_EXPECTED:
            note = (note + "; " if note else "") + "few Groww fields found - check FIELD_KEYS in mfbot/loading/groww.py"
        print(f"{r['id']:<5} {r['kind']:<13} {r['status']:<6} {r['fields']:>6} {r['sections']:>8} {r['chars']:>7}  {note}")

    ok = sum(r["status"] == "ok" for r in report)
    warn = sum(r["status"] == "warn" for r in report)
    err = sum(r["status"] == "error" for r in report)
    print(f"\n{ok} ok, {warn} warnings, {err} errors -> storage/raw/")
    return 1 if err else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
