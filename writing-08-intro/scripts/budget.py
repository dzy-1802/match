"""Count model requests against the 64-request execution budget.

The ledger is append-only JSONL; `remaining` recomputes from the file so a resumed
run cannot overspend. Checks and scripts never write here.
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

LIMIT = 64


def record(path: Path | str, purpose: str, est_tokens: int = 0) -> int:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    entry = {"ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
             "purpose": purpose, "est_tokens": int(est_tokens)}
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(entry, ensure_ascii=False) + "\n")
    return remaining(path)


def used(path: Path | str) -> int:
    path = Path(path)
    if not path.exists():
        return 0
    return sum(1 for line in path.read_text(encoding="utf-8").splitlines() if line.strip())


def remaining(path: Path | str, limit: int = LIMIT) -> int:
    return max(0, limit - used(path))


def _main(argv: list[str]) -> int:
    path = Path(argv[1])
    if argv[0] == "record":
        print(record(path, argv[2], int(argv[3]) if len(argv) > 3 else 0))
    elif argv[0] == "remaining":
        print(remaining(path))
    elif argv[0] == "guard":
        need = int(argv[2])
        left = remaining(path)
        print(json.dumps({"remaining": left, "needed": need, "ok": left >= need}, ensure_ascii=False))
        return 0 if left >= need else 3
    else:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(_main(sys.argv[1:]))
