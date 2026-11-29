"""Assemble introduction deliverables from a finished work directory."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from build import write
from case_io import load_case, validate_result


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Build introduction deliverables")
    parser.add_argument("--case", required=True)
    parser.add_argument("--work", required=True)
    parser.add_argument("--out", required=True)
    args = parser.parse_args(argv)

    case = load_case(args.case)
    work = Path(args.work)
    needed = ["intro.json", "report.json", "library.json", "inventory.json", "artifacts.json", "sources.json"]
    missing = [name for name in needed if not (work / name).exists()]
    if missing:
        print(json.dumps({"ok": False, "error": f"missing {missing}; run prep.py and verify.py"}, ensure_ascii=False))
        return 2
    intro = json.loads((work / "intro.json").read_text(encoding="utf-8-sig"))
    report = json.loads((work / "report.json").read_text(encoding="utf-8"))
    library = json.loads((work / "library.json").read_text(encoding="utf-8"))
    inventory = json.loads((work / "inventory.json").read_text(encoding="utf-8"))

    notes: list[str] = []
    if (work / "notes.json").exists():
        raw = json.loads((work / "notes.json").read_text(encoding="utf-8-sig"))
        notes = [str(item) for item in raw] if isinstance(raw, list) else [str(raw)]

    result_path = write(Path(args.out), case, intro, report, library, inventory,
                        {"title": case.raw.get("title"), "notes": notes})
    result = json.loads(result_path.read_text(encoding="utf-8"))
    violations = validate_result(result, case.output_contract)
    if violations:
        (work / "contract_violations.json").write_text(json.dumps(violations, ensure_ascii=False, indent=2),
                                                       encoding="utf-8")
    print(json.dumps({"output": str(result_path), "status": result["status"],
                      "contract_violations": violations}, ensure_ascii=False, indent=2))
    return 0 if not violations else 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
