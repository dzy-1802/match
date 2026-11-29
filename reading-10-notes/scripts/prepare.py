"""Prepare a paper for structured note-taking: sections, page index, field template.

Writes into WORK:
  paper.md        readable copy with [p<page>] markers per block and ## section headings
  blocks.json     every extracted block with sid/page/kind/text
  sections.json   section ids mapped to their headings, pages and block ids
  pages.json      page -> concatenated text (the quote-verification source of truth)
  fields.json     the required note fields for this case
  manifest.json   counts and warnings
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from case_io import load_case
from extract import extract

DEFAULT_FIELDS = ["research_question", "data", "methods", "findings", "limitations", "contributions"]


def _sections_from_blocks(blocks) -> tuple[list[dict], dict]:
    sections: list[dict] = []
    assignment: dict[str, str] = {}
    current = None
    for block in blocks:
        if block.kind == "heading":
            current = {"id": f"s{len(sections) + 1}", "title": block.text,
                       "page": block.page, "blocks": []}
            sections.append(current)
        elif current is None:
            current = {"id": "s0", "title": "(front matter)", "page": block.page, "blocks": []}
            sections.append(current)
        current["blocks"].append(block.sid)
        assignment[block.sid] = current["id"]
    return sections, assignment


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Prepare paper notes case")
    parser.add_argument("--case", required=True)
    parser.add_argument("--work", required=True)
    args = parser.parse_args(argv)

    case = load_case(args.case)
    work = Path(args.work)
    work.mkdir(parents=True, exist_ok=True)
    if not case.input_paths:
        print(json.dumps({"ok": False, "error": "case declares no input files"}, ensure_ascii=False))
        return 1

    blocks, provenance = [], []
    pages: dict[str, list[str]] = {}
    for index, source in enumerate(case.input_paths, start=1):
        try:
            extracted, info = extract(source)
        except Exception as error:
            provenance.append({"path": str(source), "error": f"{type(error).__name__}: {error}"})
            continue
        prefix = f"f{index}-" if len(case.input_paths) > 1 else ""
        for block in extracted:
            block.sid = prefix + block.sid
            blocks.append(block)
            pages.setdefault(str(block.page), []).append(block.text)
        provenance.append(info)

    if not blocks:
        (work / "manifest.json").write_text(json.dumps(
            {"ok": False, "errors": provenance,
             "hint": "no text layer: OCR the file and pass the OCR text as input"},
            ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps({"ok": False, "errors": provenance,
                          "hint": "no text layer: OCR the file and pass the OCR text as input"}, ensure_ascii=False))
        return 1

    sections, assignment = _sections_from_blocks(blocks)
    by_sid = {block.sid: block for block in blocks}
    for section in sections:
        section["pages"] = sorted({by_sid[sid].page for sid in section["blocks"]})
    (work / "blocks.json").write_text(json.dumps([block.as_dict() | {"section": assignment[block.sid]}
                                                  for block in blocks], ensure_ascii=False, indent=2), encoding="utf-8")
    (work / "sections.json").write_text(json.dumps(sections, ensure_ascii=False, indent=2), encoding="utf-8")
    (work / "pages.json").write_text(json.dumps({page: "\n".join(texts) for page, texts in pages.items()},
                                                ensure_ascii=False, indent=2), encoding="utf-8")

    fields = case.raw.get("fields") or DEFAULT_FIELDS
    if isinstance(fields, dict):
        fields = list(fields)
    (work / "fields.json").write_text(json.dumps(fields, ensure_ascii=False, indent=2), encoding="utf-8")

    lines = []
    if case.raw.get("title"):
        lines.append(f"# {case.raw['title']}")
    for section in sections:
        lines.extend([f"## {section['id']} · {section['title']}", ""])
        for block_id in section["blocks"]:
            block = next(item for item in blocks if item.sid == block_id)
            lines.append(f"[p{block.page}] {block.text}")
            lines.append("")
    (work / "paper.md").write_text("\n".join(lines), encoding="utf-8")

    manifest = {
        "case_id": case.case_id,
        "sources": [str(p) for p in case.input_paths],
        "extractors": [item.get("extractor") for item in provenance if "extractor" in item],
        "sections": len(sections),
        "blocks": len(blocks),
        "pages": len(pages),
        "fields": fields,
        "contract_keys": list(case.output_contract),
        "formats": case.requested_formats,
        "warnings": case.warnings + [item.get("error") for item in provenance if item.get("error")],
    }
    (work / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    (work / "provenance.json").write_text(json.dumps(provenance, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"ok": True, "work": str(work), "sections": len(sections),
                      "blocks": len(blocks), "pages": len(pages), "fields": fields,
                      "warnings": manifest["warnings"]}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
