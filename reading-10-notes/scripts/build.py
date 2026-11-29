"""Render structured paper notes into Markdown, JSON, evidence and result.json."""
from __future__ import annotations

import json
import re
from pathlib import Path

_RULES = [
    (r"notes|notebook|卡片|笔记", "notes"),
    (r"evidence|source|anchor|证据", "evidence"),
    (r"gap|missing|缺口", "gaps"),
    (r"glossary|术语", "glossary"),
    (r"status|state", "status"),
    (r"case[_ ]?id", "case_id"),
    (r"summary|摘要|说明", "summary"),
    (r"docx|word", "docx"),
]


def _cell(value: str) -> str:
    return str(value).replace("|", "\\|").replace("\n", " ").strip()


def _anchor_suffix(anchors: list[dict]) -> str:
    if not anchors:
        return ""
    anchor = anchors[0]
    return f"(p{anchor.get('page')}, {anchor.get('section')})"


def _render(notes: dict, title: str) -> str:
    lines = [f"# {title}", ""]
    if notes.get("summary"):
        lines.extend([str(notes["summary"]), ""])
    lines.extend(["## 章节笔记", ""])
    for section in notes.get("sections", []) or []:
        lines.append(f"### {section.get('id')} · {section.get('title', '')}")
        if section.get("summary"):
            lines.append("")
            lines.append(str(section["summary"]))
        if section.get("anchors"):
            lines.append("")
        for anchor in section.get("anchors") or []:
            lines.append(f"> {_cell(anchor.get('quote', ''))} — p{anchor.get('page')} {anchor.get('section')}")
        lines.append("")
    lines.extend(["## 结构化字段", ""])
    for field, items in (notes.get("fields") or {}).items():
        lines.extend([f"### {field}", "", "| 笔记 | 类型 | 位置 | 原文引用 |", "|---|---|---|---|"])
        for item in items or []:
            anchors = item.get("anchors") or [{}]
            quotes = " ⟂ ".join(_cell(anchor.get("quote", "")) for anchor in anchors if anchor.get("quote"))
            place = ", ".join(f"p{anchor.get('page')} {anchor.get('section')}" for anchor in anchors)
            lines.append(f"| {_cell(item.get('text', ''))} | {item.get('claim')} | "
                         f"{place} | {quotes} |")
        lines.append("")
    if notes.get("gaps"):
        lines.extend(["## 未报告 / 缺口", "", "| 字段 | 原因 |", "|---|---|"])
        for gap in notes["gaps"]:
            lines.append(f"| {_cell(gap.get('field', ''))} | {_cell(gap.get('reason', ''))} |")
        lines.append("")
    if notes.get("uncertainty"):
        lines.extend(["## 不确定性", ""])
        for item in notes["uncertainty"]:
            lines.append(f"- {_cell(item)}")
    return "\n".join(lines)


def write(output_dir: Path, case, notes: dict, report: dict, sections: list[dict],
          fields: list[str], meta: dict | None = None) -> Path:
    meta = dict(meta or {})
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    title = str(case.raw.get("title") or meta.get("title") or case.case_id)
    (output_dir / "notes.md").write_text(_render(notes, title), encoding="utf-8")
    (output_dir / "notes.json").write_text(json.dumps(notes, ensure_ascii=False, indent=2), encoding="utf-8")

    evidence = {
        "case_id": case.case_id,
        "sections": [
            {"id": section["id"], "title": section.get("title"), "page": section.get("page")}
            for section in sections
        ],
        "fields": {
            field: [
                {
                    "text": item.get("text"),
                    "claim": item.get("claim"),
                    "anchors": item.get("anchors"),
                }
                for item in (notes.get("fields", {}).get(field) or [])
            ]
            for field in fields
        },
        "checks": report.get("counts", {}),
    }
    (output_dir / "evidence.json").write_text(json.dumps(evidence, ensure_ascii=False, indent=2), encoding="utf-8")

    covered = sum(1 for field in fields if notes.get("fields", {}).get(field))
    gapped = {gap.get("field") for gap in notes.get("gaps", []) or []}
    status = "ok" if report.get("ok") and covered + len(gapped & set(fields)) >= len(fields) else "partial"
    if not notes.get("fields") and not notes.get("sections"):
        status = "failed"

    gaps = [{"field": gap.get("field"), "reason": gap.get("reason")} for gap in notes.get("gaps", []) or []]
    evidence_entries = []
    for field, items in (notes.get("fields") or {}).items():
        for item in items or []:
            for anchor in item.get("anchors") or []:
                evidence_entries.append({
                    "field": field,
                    "text": item.get("text"),
                    "claim": item.get("claim"),
                    "page": anchor.get("page"),
                    "section": anchor.get("section"),
                    "quote": anchor.get("quote"),
                })
    values = {
        "case_id": case.case_id,
        "notes": "notes.md",
        "evidence": evidence_entries,
        "gaps": gaps,
        "glossary": None,
        "status": status,
        "summary": f"{covered}/{len(fields)} fields covered, {len(gaps)} gaps",
        "docx": None,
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
        "checks": report.get("counts", {}),
        "limits": sorted({issue["code"] for issue in report.get("issues", [])}),
        "notes_list": meta.get("notes", []),
        "artifacts": {key: value for key, value in {
            "notes": "notes.md",
            "notes_json": "notes.json",
            "evidence": "evidence.json",
        }.items() if value},
    })
    result_path = output_dir / "result.json"
    result_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return result_path
