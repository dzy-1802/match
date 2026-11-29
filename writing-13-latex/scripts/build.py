"""Assemble LaTeX deliverables: sources, PDF, compile log, change record and result.json."""
from __future__ import annotations

import hashlib
import json
import re
import shutil
from pathlib import Path

_SKIP_DIRS = {"build", "out", "auxdir"}
_SKIP_SUFFIXES = {".aux", ".log", ".out", ".toc", ".lof", ".lot", ".bbl", ".blg",
                  ".synctex.gz", ".fls", ".fdb_latexmk", ".nav", ".snm", ".vrb", ".xdv"}
_RULES = [
    (r"pdf|preview|渲染", "pdf"),
    (r"source|tex|project|源码|工程", "source"),
    (r"log|report|编译报告|日志", "log"),
    (r"change|diff|修改", "changes"),
    (r"status|state", "status"),
    (r"case[_ ]?id", "case_id"),
    (r"summary|note|说明", "summary"),
]


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(output_dir: Path, case, work: Path, inventory: dict, build: dict, verify: dict) -> Path:
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    project = Path(inventory["project"])

    baseline = inventory.get("baseline_hashes") or {}
    changed, added, removed = [], [], []
    current = {str(path.relative_to(project)): _sha(path) for path in project.rglob("*") if path.is_file()}
    for name, digest in current.items():
        if name not in baseline:
            added.append(name)
        elif baseline[name] != digest:
            changed.append(name)
    for name in baseline:
        if name not in current:
            removed.append(name)

    for path in sorted(project.rglob("*")):
        if not path.is_file():
            continue
        relative = path.relative_to(project)
        if any(part in _SKIP_DIRS for part in relative.parts):
            continue
        if path.suffix.lower() in _SKIP_SUFFIXES:
            continue
        target = output_dir / "project" / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, target)

    (output_dir / "compile-report.json").write_text(
        json.dumps(build, ensure_ascii=False, indent=2), encoding="utf-8")
    log_path = build.get("log_path")
    if log_path and Path(log_path).exists():
        text = Path(log_path).read_text(encoding="utf-8", errors="replace")
        (output_dir / "build.log").write_text(text[-200_000:], encoding="utf-8")

    pdf_name = None
    if build.get("pdf_path") and Path(build["pdf_path"]).exists():
        pdf_name = Path(inventory["main"]).with_suffix(".pdf").name
        shutil.copy2(build["pdf_path"], output_dir / pdf_name)

    status = "ok" if verify.get("ok") and pdf_name else ("partial" if pdf_name else "failed")
    values = {
        "case_id": case.case_id,
        "pdf": pdf_name,
        "source": str(Path("project") / inventory["main"]),
        "log": "compile-report.json",
        "changes": {"changed": sorted(changed), "added": sorted(added), "removed": sorted(removed)},
        "status": status,
        "summary": f"{verify.get('counts', {}).get('pages')} pages, {build.get('passes')} pass(es), "
                   f"engine {build.get('engine')}",
    }
    filled, unfilled = {}, []
    for key in case.output_contract:
        target = None
        for pattern, name in _RULES:
            if re.search(pattern, key, re.I):
                target = name
                break
        if target is None:
            filled[key] = None
            unfilled.append(key)
        else:
            filled[key] = values[target]

    result = dict(filled)
    result.update({
        "case_id": case.case_id,
        "status": status,
        "unfilled_contract_fields": unfilled,
        "checks": verify.get("counts", {}),
        "limits": sorted({issue["code"] for issue in verify.get("issues", [])}),
        "changed_files": values["changes"],
        "notes": [],
        "artifacts": {key: value for key, value in {
            "pdf": pdf_name,
            "source": values["source"],
            "log": "build.log",
            "report": "compile-report.json",
        }.items() if value},
    })
    result_path = output_dir / "result.json"
    result_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return result_path
