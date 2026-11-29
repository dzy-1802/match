"""Assemble note deliverables from a finished work directory."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from build import write
from case_io import load_case, validate_result


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Build paper note deliverables")
    parser.add_argument("--case", required=True)
    parser.add_argument("--work", required=True)
    parser.add_argument("--out", required=True)
    args = parser.parse_args(argv)

    case = load_case(args.case)
    work = Path(args.work)
    notes_path = work / "notes.json"
    report_path = work / "report.json"
    if not notes_path.exists() or not report_path.exists():
        print(json.dumps({"ok": False, "error": "notes.json or report.json missing; run verify.py first"},
                         ensure_ascii=False))
        return 2
    notes = json.loads(notes_path.read_text(encoding="utf-8-sig"))
    report = json.loads(report_path.read_text(encoding="utf-8-sig"))
    sections = json.loads((work / "sections.json").read_text(encoding="utf-8"))
    fields = json.loads((work / "fields.json").read_text(encoding="utf-8"))

    notes_list = []
    if (work / "notes_list.json").exists():
        raw = json.loads((work / "notes_list.json").read_text(encoding="utf-8-sig"))
        notes_list = [str(item) for item in raw] if isinstance(raw, list) else [str(raw)]

    result_path = write(Path(args.out), case, notes, report, sections, fields,
                        {"title": case.raw.get("title"), "notes": notes_list})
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
