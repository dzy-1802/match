"""Assemble the deliverables: bilingual markdown, evidence, result.json.

Run after verify.py. It never rewrites translations; it restores the protected
numbers and refuses to claim success when the report says otherwise.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from build import write
from case_io import load_case, validate_result
from glossary import load as load_glossary


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Build final deliverables")
    parser.add_argument("--case", required=True)
    parser.add_argument("--work", required=True)
    parser.add_argument("--out", required=True)
    args = parser.parse_args(argv)

    case = load_case(args.case)
    work = Path(args.work)
    segments = json.loads((work / "segments.json").read_text(encoding="utf-8"))
    translations = json.loads((work / "translations.json").read_text(encoding="utf-8"))
    tokens = json.loads((work / "tokens.json").read_text(encoding="utf-8"))
    report_path = work / "report.json"
    if not report_path.exists():
        print(json.dumps({"ok": False, "error": "report.json is missing; run verify.py first"},
                         ensure_ascii=False, indent=2))
        return 2
    report = json.loads(report_path.read_text(encoding="utf-8"))
    glossary_path = work / "glossary.tsv"
    table = load_glossary(glossary_path) if glossary_path.exists() else {}

    title = str(case.raw.get("title") or case.raw.get("title_zh") or "")
    if not title:
        title = next((s["text"] for s in segments if s["kind"] == "heading"), case.case_id)
    notes: list[str] = []
    notes_path = work / "notes.json"
    if notes_path.exists():
        raw_notes = json.loads(notes_path.read_text(encoding="utf-8"))
        if isinstance(raw_notes, list):
            notes = [str(item) for item in raw_notes]
        elif isinstance(raw_notes, str):
            notes = [raw_notes]

    meta = {"title": title, "source": str(case.input_paths[0]) if case.input_paths else None,
            "target_lang": case.target_lang, "extractor": None, "notes": notes}
    provenance_path = work / "provenance.json"
    if provenance_path.exists():
        provenance = json.loads(provenance_path.read_text(encoding="utf-8"))
        if isinstance(provenance, list):
            meta["extractor"] = next((p.get("extractor") for p in provenance if p.get("extractor")), None)
        elif isinstance(provenance, dict):
            meta["extractor"] = provenance.get("extractor")

    result_path = write(Path(args.out), case, segments, translations, report, table, meta, tokens_by_sid=tokens)
    result = json.loads(result_path.read_text(encoding="utf-8"))
    violations = validate_result(result, case.output_contract)
    if violations:
        (work / "contract_violations.json").write_text(json.dumps(violations, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"output": str(result_path), "status": result["status"],
                      "contract_violations": violations}, ensure_ascii=False, indent=2))
    return 0 if not violations else 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
