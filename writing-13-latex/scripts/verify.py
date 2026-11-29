"""Verify a compiled LaTeX deliverable: PDF, diagnostics, required markers, template guard."""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

_OVERFULL_ERROR_PT = 30.0


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify(work: Path) -> dict:
    inventory = json.loads((work / "inventory.json").read_text(encoding="utf-8"))
    report_path = work / "compile-report.json"
    build = json.loads(report_path.read_text(encoding="utf-8")) if report_path.exists() else {}
    diagnostics = build.get("diagnostics") or {}
    project = Path(inventory["project"])
    main_text = (project / inventory["main"]).read_text(encoding="utf-8", errors="replace")

    issues: list[dict] = []
    if not build:
        issues.append({"code": "no_compile_report", "severity": "error", "detail": "run compile.py first"})
    if build.get("exit_code") not in (0, None):
        issues.append({"code": "compile_failed", "severity": "error",
                       "detail": f"exit code {build.get('exit_code')}"})
    for problem in diagnostics.get("errors", []):
        issues.append({"code": "latex_error", "severity": "error",
                       "detail": f"line {problem.get('line')}: {problem.get('message')}"[:300]})
    for name in diagnostics.get("undefined_refs", []):
        issues.append({"code": "undefined_ref", "severity": "error", "detail": name})
    for name in diagnostics.get("undefined_cites", []):
        issues.append({"code": "undefined_citation", "severity": "error", "detail": name})
    for name in diagnostics.get("missing_files", []):
        issues.append({"code": "missing_file", "severity": "error", "detail": name})
    for problem in diagnostics.get("overfull", []):
        try:
            width = float(problem.get("detail", "0").split("pt")[0])
        except ValueError:
            width = 0.0
        if width > _OVERFULL_ERROR_PT:
            issues.append({"code": "overfull", "severity": "warn", "detail": problem.get("detail")})

    pdf = build.get("pdf_path")
    if not pdf or not Path(pdf).exists():
        issues.append({"code": "missing_pdf", "severity": "error", "detail": str(pdf)})
    elif Path(pdf).stat().st_size < 5000:
        issues.append({"code": "tiny_pdf", "severity": "error", "detail": f"{Path(pdf).stat().st_size} bytes"})
    if not build.get("pages"):
        issues.append({"code": "unknown_pages", "severity": "warn", "detail": "page count not found in log"})

    for marker in inventory.get("required", []):
        if marker not in main_text:
            issues.append({"code": "missing_required", "severity": "error", "detail": marker})

    for relative, digest in (inventory.get("protected_hashes") or {}).items():
        path = project / relative
        if not path.exists():
            issues.append({"code": "template_file_removed", "severity": "error", "detail": relative})
        elif _sha(path) != digest:
            issues.append({"code": "template_file_modified", "severity": "error", "detail": relative})

    errors = [issue for issue in issues if issue["severity"] == "error"]
    payload = {
        "ok": not errors,
        "issues": issues,
        "counts": {
            "errors": len(errors),
            "warnings": len(issues) - len(errors),
            "pages": build.get("pages"),
            "pdf_bytes": build.get("pdf_bytes", 0),
            "passes": build.get("passes"),
            "engine": build.get("engine"),
        },
    }
    (work / "verify-report.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return payload


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Verify a LaTeX build")
    parser.add_argument("--work", required=True)
    args = parser.parse_args(argv)
    payload = verify(Path(args.work))
    counts = payload["counts"]
    print(f"ok={payload['ok']} errors={counts['errors']} warnings={counts['warnings']} "
          f"pages={counts['pages']} engine={counts['engine']}")
    for issue in payload["issues"]:
        print(f"  [{issue['severity']}] {issue['code']}: {issue.get('detail')}")
    return 0 if payload["ok"] else 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
