"""Prepare an introduction-writing case: sources, bibliography, artifact index.

Writes into WORK:
  sources/            copies of the case inputs
  sources.json        name -> extracted text (page markers for PDFs)
  library.json        citation key -> metadata
  artifacts.json      figure/table/result ids a contribution may point at
  inventory.json      required sections, required citations, contract
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

from case_io import load_case
from extract import extract
from library import artifact_index, load_bibliography

DEFAULT_SECTIONS = ["background", "related_work", "gap", "contributions"]
BIB_SUFFIXES = {".bib", ".json"}


def _text_of(path: Path) -> str:
    if path.suffix.lower() == ".pdf":
        try:
            segments, _ = extract(path)
            return "\n".join(f"[p{segment.page}] {segment.text}" for segment in segments)
        except Exception:
            return ""
    try:
        return path.read_text(encoding="utf-8-sig", errors="replace")
    except OSError:
        return ""


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Prepare an introduction-writing case")
    parser.add_argument("--case", required=True)
    parser.add_argument("--work", required=True)
    args = parser.parse_args(argv)

    case = load_case(args.case)
    work = Path(args.work)
    work.mkdir(parents=True, exist_ok=True)
    sources_dir = work / "sources"
    if sources_dir.exists():
        shutil.rmtree(sources_dir)
    sources_dir.mkdir(parents=True)
    if not case.input_paths:
        print(json.dumps({"ok": False, "error": "case declares no input files"}, ensure_ascii=False))
        return 1

    texts: dict[str, str] = {}
    bibliography: dict[str, dict] = {}
    for index, path in enumerate(case.input_paths):
        if not path.exists() or path.is_dir():
            continue
        target = sources_dir / path.name
        shutil.copy2(path, target)
        texts[path.name] = _text_of(path)
        if path.suffix.lower() in BIB_SUFFIXES and not bibliography:
            try:
                bibliography = load_bibliography(path)
            except Exception as error:
                texts[path.name] = f"[bibliography parse failed: {error}]"

    explicit = case.raw.get("bibliography")
    if explicit:
        bib_path = Path(explicit)
        if not bib_path.is_absolute():
            bib_path = Path(args.case).parent / explicit
        if bib_path.exists():
            bibliography = load_bibliography(bib_path)

    artifacts = sorted(artifact_index(texts))
    (work / "sources.json").write_text(json.dumps(texts, ensure_ascii=False, indent=2), encoding="utf-8")
    (work / "library.json").write_text(json.dumps(bibliography, ensure_ascii=False, indent=2), encoding="utf-8")
    (work / "artifacts.json").write_text(json.dumps(artifacts, ensure_ascii=False, indent=2), encoding="utf-8")

    inventory = {
        "ok": bool(texts),
        "case_id": case.case_id,
        "sources": sorted(texts),
        "library_size": len(bibliography),
        "artifacts": artifacts,
        "required_sections": case.raw.get("required_sections") or DEFAULT_SECTIONS,
        "required_citations": case.raw.get("required_citations") or [],
        "language": case.target_lang,
        "contract_keys": list(case.output_contract),
        "warnings": case.warnings,
    }
    (work / "inventory.json").write_text(json.dumps(inventory, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({key: inventory[key] for key in
                      ("ok", "sources", "library_size", "required_sections", "required_citations")},
                     ensure_ascii=False, indent=2))
    return 0 if inventory["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
