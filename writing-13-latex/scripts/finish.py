"""Assemble the final LaTeX deliverable from a finished work directory."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from build import write
from case_io import load_case, validate_result


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Build LaTeX deliverables")
    parser.add_argument("--case", required=True)
    parser.add_argument("--work", required=True)
    parser.add_argument("--out", required=True)
    args = parser.parse_args(argv)

    case = load_case(args.case)
    work = Path(args.work)
    required = [work / "inventory.json", work / "compile-report.json", work / "verify-report.json"]
    missing = [str(path) for path in required if not path.exists()]
    if missing:
        print(json.dumps({"ok": False, "error": f"missing {missing}; run prep.py, compile.py, verify.py"},
                         ensure_ascii=False))
        return 2
    inventory = json.loads((work / "inventory.json").read_text(encoding="utf-8"))
    build = json.loads((work / "compile-report.json").read_text(encoding="utf-8"))
    verify = json.loads((work / "verify-report.json").read_text(encoding="utf-8"))

    result_path = write(Path(args.out), case, work, inventory, build, verify)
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
