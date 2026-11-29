"""Copy the LaTeX project into the work area, find the main file, record the baseline.

Writes WORK/inventory.json with: main file, engine preference, required template
markers, hashes of class/style files (which the skill must not edit) and the case
contract.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import sys
from pathlib import Path

from case_io import load_case

DEFAULT_REQUIRED = ["\\documentclass", "\\begin{document}", "\\end{document}"]
_TEX = {".tex", ".bib", ".cls", ".sty", ".bst", ".bst"}
_MAGIC = re.compile(r"^\s*%\s*!TEX\s+program\s*=\s*(\w+)", re.I | re.M)


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _find_main(project: Path) -> str | None:
    candidates = []
    for path in sorted(project.rglob("*.tex")):
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        if "\\documentclass" in text:
            candidates.append(path)
    if not candidates:
        return None
    root = [path for path in candidates if path.parent == project]
    return str((root[0] if root else candidates[0]).relative_to(project))


def prepare(case_path: Path, work: Path) -> dict:
    case = load_case(case_path)
    work.mkdir(parents=True, exist_ok=True)
    project = work / "project"
    if project.exists():
        shutil.rmtree(project)
    if not case.input_paths:
        return {"ok": False, "error": "case declares no input files"}
    source = case.input_paths[0]
    if source.is_dir():
        shutil.copytree(source, project)
    else:
        project.mkdir(parents=True)
        shutil.copy2(source, project / source.name)
        for sibling in source.parent.iterdir():
            if sibling.is_file() and sibling.suffix.lower() in _TEX and sibling != source:
                shutil.copy2(sibling, project / sibling.name)
            elif sibling.is_dir() and sibling.name in {"sections", "figures", "images", "bib"}:
                shutil.copytree(sibling, project / sibling.name, dirs_exist_ok=True)

    main = case.raw.get("main") or _find_main(project)
    if not main:
        return {"ok": False, "error": "no .tex file with \\documentclass found"}
    main_text = (project / main).read_text(encoding="utf-8", errors="replace")
    magic = _MAGIC.search(main_text)
    engine = str(case.raw.get("engine") or "").strip().lower()
    if not engine and magic:
        engine = magic.group(1).strip().lower()
    if engine not in {"tectonic", "latexmk", "pdflatex"}:
        engine = "auto"

    hashes = {str(path.relative_to(project)): _sha(path)
              for path in project.rglob("*") if path.suffix.lower() in {".cls", ".sty", ".bst"}}
    baseline = {str(path.relative_to(project)): _sha(path)
                for path in project.rglob("*") if path.is_file()}
    required = case.raw.get("required") or DEFAULT_REQUIRED
    inventory = {
        "ok": True,
        "case_id": case.case_id,
        "project": str(project),
        "main": main,
        "engine": engine,
        "required": required,
        "protected_hashes": hashes,
        "baseline_hashes": baseline,
        "files": sorted(str(path.relative_to(project)) for path in project.rglob("*") if path.is_file()),
        "contract_keys": list(case.output_contract),
        "formats": case.requested_formats,
        "warnings": case.warnings,
    }
    (work / "inventory.json").write_text(json.dumps(inventory, ensure_ascii=False, indent=2), encoding="utf-8")
    return inventory


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Prepare a LaTeX project")
    parser.add_argument("--case", required=True)
    parser.add_argument("--work", required=True)
    args = parser.parse_args(argv)
    result = prepare(Path(args.case), Path(args.work))
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
