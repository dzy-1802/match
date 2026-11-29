"""Render an introduction draft into Markdown, references, evidence and result.json."""
from __future__ import annotations

import json
import re
from pathlib import Path

_RULES = [
    (r"intro|draft|manuscript|引言|成稿|正文", "intro"),
    (r"related|相关工作", "related"),
    (r"evidence|claim|证据", "evidence"),
    (r"ref|bibliograph|reference|文献|引用", "references"),
    (r"status|state", "status"),
    (r"case[_ ]?id", "case_id"),
    (r"summary|说明", "summary"),
    (r"docx|word", "docx"),
]


def _cell(value) -> str:
    return str(value).replace("|", "\\|").replace("\n", " ").strip()


_LABELS = {
    "zh": {"background": "研究背景", "related": "相关工作", "gap": "研究空白",
           "contrib": "本文贡献", "cites": "引用", "derived": "由以下工作推出",
           "reason": "推导依据", "basis": "判断依据", "limit": "适用条件/局限",
           "evidence": "对应", "work": "工作", "claim": "结论"},
    "en": {"background": "Background", "related": "Related work", "gap": "Research gap",
           "contrib": "Contributions", "cites": "cites", "derived": "Derived from",
           "reason": "Reasoning", "basis": "Basis", "limit": "Scope / limitation",
           "evidence": "evidence", "work": "Work", "claim": "Claim"},
}


def _labels(language: str) -> dict:
    return _LABELS["en"] if str(language).lower().startswith("en") else _LABELS["zh"]


def _cite_line(keys, label: str) -> str:
    keys = [str(key) for key in (keys or [])]
    return f"（{label}：{', '.join(keys)}）" if keys and label == "引用" else (
        f" ({label}: {', '.join(keys)})" if keys else "")


def render(intro: dict, title: str, language: str = "zh") -> str:
    l = _labels(language)
    lines = [f"# {title}", ""]
    sections = {str(section.get("id")): section for section in intro.get("sections") or []}
    background = sections.get("background") or {}
    if background.get("paragraphs"):
        lines.extend([f"## {l['background']}", ""])
        for paragraph in background["paragraphs"]:
            text = str(paragraph.get("text", "")).strip()
            if text:
                lines.append(text + _cite_line(paragraph.get("citations"), l["cites"]))
                lines.append("")

    groups = (intro.get("related_work") or {}).get("groups") or []
    related_paragraphs = (sections.get("related_work") or {}).get("paragraphs") or []
    if groups or related_paragraphs:
        lines.extend([f"## {l['related']}", ""])
        for paragraph in related_paragraphs:
            text = str(paragraph.get("text", "")).strip()
            if text:
                lines.append(text + _cite_line(paragraph.get("citations"), l["cites"]))
                lines.append("")
        for group in groups:
            lines.append(f"### {group.get('dimension', '')}")
            lines.append("")
            lines.append(f"| {l['work']} | {l['claim']} | {l['limit']} |")
            lines.append("|---|---|---|")
            for work in group.get("works") or []:
                lines.append(f"| {_cell(work.get('key'))} | {_cell(work.get('claim'))} | "
                             f"{_cell(work.get('limitation'))} |")
            lines.append("")

    gap = intro.get("gap") or {}
    if gap.get("text"):
        lines.extend([f"## {l['gap']}", "", str(gap["text"]), ""])
        if gap.get("derived_from"):
            lines.append(f"{l['derived']}: {', '.join(str(k) for k in gap['derived_from'])}")
            lines.append("")
        if gap.get("reasoning"):
            lines.extend([f"{l['reason']}: {gap['reasoning']}", ""])
        if gap.get("basis"):
            lines.extend([f"{l['basis']}: {gap.get('basis')} — {gap.get('basis_detail', '')}", ""])

    contributions = intro.get("contributions") or []
    if contributions:
        lines.extend([f"## {l['contrib']}", ""])
        for number, item in enumerate(contributions, start=1):
            evidence = ", ".join(str(token) for token in item.get("evidence") or [])
            if str(language).lower().startswith("en"):
                lines.append(f"{number}. {item.get('text', '')} (evidence: {evidence})")
            else:
                lines.append(f"{number}. {item.get('text', '')}（{l['evidence']}：{evidence}）")
        lines.append("")
    return "\n".join(lines)


def write(output_dir: Path, case, intro: dict, report: dict, library: dict,
          inventory: dict, meta: dict | None = None) -> Path:
    meta = dict(meta or {})
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    title = str(case.raw.get("title") or meta.get("title") or "")
    language = getattr(case, "target_lang", "zh") or "zh"
    l = _labels(language)
    if not title:
        title = "Introduction and Related Work" if str(language).lower().startswith("en") else "引言与相关工作"

    (output_dir / "intro.md").write_text(render(intro, title, language), encoding="utf-8")
    related = (intro.get("related_work") or {}).get("groups") or []
    (output_dir / "related_work.md").write_text(
        "\n".join(f"- **{group.get('dimension')}**: " + "; ".join(
            f"{work.get('key')} — {work.get('claim')} ({l['limit']}: {work.get('limitation')})"
            for work in group.get("works") or [])
            for group in related) + "\n", encoding="utf-8")

    used: list[str] = []
    for section in intro.get("sections") or []:
        for paragraph in section.get("paragraphs") or []:
            used.extend(str(key) for key in paragraph.get("citations") or [])
    for group in related:
        for work in group.get("works") or []:
            used.append(str(work.get("key")))
    used.extend(str(key) for key in (intro.get("gap") or {}).get("derived_from") or [])
    used_unique = list(dict.fromkeys(used))
    references = [dict(library[key], key=key) for key in used_unique if key in library]
    (output_dir / "references.json").write_text(json.dumps(references, ensure_ascii=False, indent=2), encoding="utf-8")

    evidence = {
        "case_id": case.case_id,
        "citations_used": used_unique,
        "sections": [
            {"id": section.get("id"),
             "paragraphs": [{"text": p.get("text"), "citations": p.get("citations"),
                             "basis": p.get("basis"), "basis_detail": p.get("basis_detail")}
                            for p in section.get("paragraphs") or []]}
            for section in intro.get("sections") or []
        ],
        "related_work_groups": related,
        "gap": intro.get("gap"),
        "contributions": intro.get("contributions"),
        "checks": report.get("counts", {}),
    }
    (output_dir / "evidence.json").write_text(json.dumps(evidence, ensure_ascii=False, indent=2), encoding="utf-8")

    status = "ok" if report.get("ok") else ("partial" if intro.get("sections") else "failed")
    values = {
        "case_id": case.case_id,
        "intro": "intro.md",
        "related": "related_work.md",
        "evidence": evidence,
        "references": references,
        "status": status,
        "summary": f"{report.get('counts', {}).get('paragraphs')} paragraphs, "
                   f"{report.get('counts', {}).get('groups')} groups, "
                   f"{len(used_unique)} citations",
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
        "notes": meta.get("notes", []),
        "artifacts": {"intro": "intro.md", "related_work": "related_work.md",
                      "references": "references.json", "evidence": "evidence.json"},
    })
    result_path = output_dir / "result.json"
    result_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return result_path
