"""Write the bilingual deliverable and result.json without inventing contract values.

Every output_contract key is filled from a real artifact or an honest status value.
Keys with no mapping are emitted as null and listed in unfilled_contract_fields.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from protect import restore

_CONTRACT_RULES = [
    (r"case[_ ]?id", "case_id"),
    (r"bilingual|side[_ ]?by[_ ]?side|align|对照", "bilingual"),
    (r"translation|translated|译文|target_text", "translation"),
    (r"glossary|terminolog|术语", "glossary"),
    (r"evidence|source_map|provenance|locator|证据", "evidence"),
    (r"status|state", "status"),
    (r"limit|uncertain|unresolved|issue|risk", "issues"),
    (r"summary|note|report|说明", "summary"),
    (r"docx|word", "docx"),
    (r"md|markdown|output|path|file", "translation"),
]


def _status_label(report: dict, translated: int, total: int) -> str:
    if translated == 0:
        return "failed"
    if report.get("ok") and translated >= total:
        return "ok"
    return "partial"


def _render_bilingual(case_id: str, segments: list[dict], translations: dict[str, str], meta: dict) -> str:
    lines = [f"# {meta.get('title') or case_id}", ""]
    info = [f"- case_id: `{case_id}`"]
    if meta.get("source"):
        info.append(f"- source: {meta['source']}")
    if meta.get("target_lang"):
        info.append(f"- target language: {meta['target_lang']}")
    lines.extend(info + ["", "> Segment ids follow the source order; each id maps to one original block.", ""])
    for segment in segments:
        sid = segment["sid"]
        lines.append(f"## {sid} · page {segment.get('page', 1)} · {segment.get('kind', 'para')}")
        lines.append("")
        lines.append("**原文 / Source**")
        lines.append("")
        lines.append(segment["text"])
        lines.append("")
        lines.append("**译文 / Translation**")
        lines.append("")
        lines.append(str(translations.get(sid, "")))
        lines.append("")
    return "\n".join(lines)


def _write_docx(path: Path, title: str, segments: list[dict], translations: dict[str, str]) -> None:
    """Editable Word copy: same ids, source and translation side by side."""
    from docx import Document

    control = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")
    document = Document()
    document.add_heading(control.sub("", title), level=0)
    for segment in segments:
        sid = segment["sid"]
        document.add_heading(f"{sid} · page {segment.get('page', 1)}", level=2)
        document.add_paragraph(control.sub("", segment["text"]))
        translated = control.sub("", str(translations.get(sid, "")))
        if translated.strip():
            document.add_paragraph(translated)
    document.save(path)


def _bridge(contract: dict, values: dict) -> tuple[dict, list[str]]:
    filled: dict = {}
    unfilled: list[str] = []
    for key, spec in contract.items():
        target = None
        for pattern, name in _CONTRACT_RULES:
            if re.search(pattern, key, re.I):
                target = name
                break
        if target is None:
            filled[key] = None
            unfilled.append(key)
        else:
            filled[key] = values[target]
    return filled, unfilled


def write(output_dir: Path, case, segments: list[dict], translations: dict[str, str],
          report: dict, glossary_table: dict[str, list[str]], meta: dict | None = None,
          tokens_by_sid: dict[str, list[dict]] | None = None) -> Path:
    meta = dict(meta or {})
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    if tokens_by_sid:
        translations = {sid: restore(text, tokens_by_sid.get(sid, [])) for sid, text in translations.items()}

    bilingual_text = _render_bilingual(case.case_id, segments, translations, meta)
    (output_dir / "bilingual.md").write_text(bilingual_text, encoding="utf-8")

    translated = sum(1 for s in segments if str(translations.get(s["sid"], "")).strip())
    status = _status_label(report, translated, len(segments))
    limits = sorted({i["code"] for i in report.get("issues", [])})

    translation_only = "\n\n".join(
        f"### {s['sid']} (page {s.get('page', 1)})\n\n{translations.get(s['sid'], '')}"
        for s in segments if str(translations.get(s["sid"], "")).strip()
    )
    heading = "译文" if str(case.target_lang).lower().startswith("zh") else "Translation"
    (output_dir / "translation.md").write_text(
        f"# {meta.get('title') or case.case_id} — {heading}\n\n{translation_only}\n", encoding="utf-8"
    )

    evidence = {
        "case_id": case.case_id,
        "source": meta.get("source"),
        "extractor": meta.get("extractor"),
        "segments": [
            {
                "sid": s["sid"],
                "page": s.get("page", 1),
                "kind": s.get("kind", "para"),
                "source_chars": len(s["text"]),
                "translated": bool(str(translations.get(s["sid"], "")).strip()),
            }
            for s in segments
        ],
        "checks": report.get("counts", {}),
    }
    (output_dir / "evidence.json").write_text(json.dumps(evidence, ensure_ascii=False, indent=2), encoding="utf-8")

    if glossary_table:
        (output_dir / "glossary.tsv").write_text(
            "# source<TAB>target[|alias]\n"
            + "\n".join(f"{term}\t{'|'.join(aliases)}" for term, aliases in glossary_table.items()) + "\n",
            encoding="utf-8",
        )

    evidence_entries = [
        {"sid": s["sid"], "page": s.get("page", 1), "kind": s.get("kind", "para"), "artifact": "evidence.json"}
        for s in segments
    ]
    docx_requested = "docx" in [str(f).lower() for f in case.requested_formats] or any(
        re.search(r"docx|word", key, re.I) for key in case.output_contract
    )
    docx_name = None
    if docx_requested:
        try:
            _write_docx(output_dir / "translation.docx", meta.get("title") or case.case_id, segments, translations)
            docx_name = "translation.docx"
        except Exception as error:  # honest degradation, not a silent claim
            meta.setdefault("notes", []).append(f"docx render unavailable: {type(error).__name__}: {error}")
    if docx_requested and docx_name is None and status == "ok":
        status = "partial"
        limits = sorted(set(limits + ["docx_unavailable"]))
    values = {
        "case_id": case.case_id,
        "bilingual": "bilingual.md",
        "translation": "translation.md",
        "glossary": "glossary.tsv" if glossary_table else None,
        "evidence": evidence_entries,
        "status": status,
        "issues": limits,
        "summary": f"{translated}/{len(segments)} segments translated to {meta.get('target_lang', case.target_lang)}",
        "docx": docx_name,
    }
    filled, unfilled = _bridge(case.output_contract, values)
    result = dict(filled)
    result.update({
        "case_id": case.case_id,
        "status": status,
        "unfilled_contract_fields": unfilled,
        "checks": report.get("counts", {}),
        "limits": limits,
        "notes": meta.get("notes", []),
        "artifacts": {key: value for key, value in {
            "translation": "translation.md",
            "bilingual": "bilingual.md",
            "evidence": "evidence.json",
            "glossary": "glossary.tsv" if glossary_table else None,
            "docx": docx_name,
        }.items() if value},
    })
    result_path = output_dir / "result.json"
    result_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return result_path
