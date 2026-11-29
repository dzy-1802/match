"""One deterministic step from a case directory to translatable, masked segments.

Handles one or more input files. With several inputs, segment ids are prefixed by
the input index (f1-p1-001) so ids stay unique across the case.

Writes into the work directory:
  segments.json   every extracted block with sid/page/kind/source
  masked.json     sid -> text with numbers/units/formulas/citations replaced by {{Nn}}
  tokens.json     sid -> [{id, kind, raw}] (empty for copied blocks)
  copy.json       sids whose text must be copied verbatim (formulas, one-glyph fragments)
  glossary.tsv    the locked table (copied from the case, or a template)
  manifest.json   provenance, counts and anything missing
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

from case_io import load_case
from extract import extract
from protect import protect

TRANSLATE_KINDS = {"heading", "para", "caption", "table"}
COPY_KINDS = {"formula", "ref"}


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Prepare a translation case")
    parser.add_argument("--case", required=True)
    parser.add_argument("--work", required=True)
    args = parser.parse_args(argv)

    case = load_case(args.case)
    work = Path(args.work)
    work.mkdir(parents=True, exist_ok=True)

    if not case.input_paths:
        print(json.dumps({"ok": False, "error": "case declares no input files"}, ensure_ascii=False))
        return 1

    rows, masked, tokens, copy = [], {}, {}, []
    sources, provenance_all = [], []
    multi = len(case.input_paths) > 1
    for index, source in enumerate(case.input_paths, start=1):
        try:
            segments, provenance = extract(source)
        except Exception as error:  # one unreadable file must not hide the others
            provenance_all.append({"path": str(source), "error": f"{type(error).__name__}: {error}"})
            continue
        prefix = f"f{index}-" if multi else ""
        provenance["input_index"] = index
        provenance_all.append(provenance)
        sources.append(str(source))
        for segment in segments:
            sid = prefix + segment.sid
            kind = segment.kind
            rows.append({"sid": sid, "page": segment.page, "kind": kind,
                         "text": segment.text, "source": str(source)})
            if kind in COPY_KINDS:
                copy.append(sid)
                tokens[sid] = []
                masked[sid] = segment.text
            else:
                masked_text, segment_tokens = protect(segment.text)
                masked[sid] = masked_text
                tokens[sid] = segment_tokens

    if not rows:
        (work / "manifest.json").write_text(json.dumps({
            "ok": False, "case_id": case.case_id, "errors": provenance_all,
            "hint": "no text layer: run OCR on the file, then pass the OCR text as the input",
        }, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps({"ok": False, "errors": provenance_all,
                          "hint": "no text layer: run OCR, then translate the OCR text"}, ensure_ascii=False, indent=2))
        return 1

    glossary_target = work / "glossary.tsv"
    if case.glossary_path and case.glossary_path.exists():
        shutil.copyfile(case.glossary_path, glossary_target)
        glossary_source = str(case.glossary_path)
    else:
        if not glossary_target.exists():
            glossary_target.write_text("# source<TAB>target[|alias]\n", encoding="utf-8")
        glossary_source = None

    (work / "segments.json").write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    (work / "masked.json").write_text(json.dumps(masked, ensure_ascii=False, indent=2), encoding="utf-8")
    (work / "tokens.json").write_text(json.dumps(tokens, ensure_ascii=False, indent=2), encoding="utf-8")
    (work / "copy.json").write_text(json.dumps(copy, ensure_ascii=False), encoding="utf-8")
    (work / "provenance.json").write_text(json.dumps(provenance_all, ensure_ascii=False, indent=2), encoding="utf-8")
    manifest = {
        "case_id": case.case_id,
        "sources": sources,
        "extractors": [p.get("extractor") for p in provenance_all if "extractor" in p],
        "source_lang": case.source_lang,
        "target_lang": case.target_lang,
        "segments": len(rows),
        "translatable": sum(1 for s in rows if s["kind"] in TRANSLATE_KINDS),
        "copied": len(copy),
        "placeholders": sum(len(v) for v in tokens.values()),
        "glossary_source": glossary_source,
        "contract_keys": list(case.output_contract),
        "formats": case.requested_formats,
        "warnings": case.warnings + [p.get("error") for p in provenance_all if p.get("error")],
    }
    (work / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")

    print(json.dumps({
        "ok": True, "work": str(work), "sources": len(sources), "segments": len(rows),
        "translatable": manifest["translatable"], "copied": len(copy),
        "placeholders": manifest["placeholders"], "warnings": manifest["warnings"],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
