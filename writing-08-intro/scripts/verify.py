"""Verify an introduction draft: citations resolve, strong claims carry a basis,
contributions point at real artifacts, numbers come from the materials.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from pathlib import Path

_NUMBER = re.compile(r"\d+(?:[.,]\d+)*")
_STRONG = re.compile(
    r"(?<![\w-])first(?![-\w])(?=\s+(?:study|work|report|demonstration|attempt|to\s+(?:show|demonstrate|report|propose)))"
    r"|\bfor the first time\b|\bnovel\b|\bunprecedented\b"
    r"|\bno (?:prior|existing|previous) (?:work|study|method)\b|\bfills? (?:a|the) gap\b"
    r"|首次(?:提出|报道|实现|揭示|证明|系统|研究|发现)"
    r"|尚无(?:研究|工作|报道|文献|方法|系统|人)"
    r"|尚未有|前所未有|填补(?:研究)?空白|研究空白|无人研究", re.I)
_ARTIFACT = re.compile(r"(?:fig(?:ure)?|tab(?:le)?|图|表)[:\s]*([A-Za-z0-9_.-]+)", re.I)
_CITE_OK = re.compile(r"^[A-Za-z0-9_:.\-/+]+$")
_MIN_BASIS_DETAIL = 10


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", unicodedata.normalize("NFKC", str(text))).strip()


def _numbers(text: str) -> set[float]:
    values = set()
    for match in _NUMBER.findall(_norm(text)):
        try:
            values.add(float(match.replace(",", "")))
        except ValueError:
            continue
    return values


def _artifact_ok(evidence: str, artifacts: set[str]) -> bool:
    token = str(evidence).strip()
    if token in artifacts:
        return True
    match = _ARTIFACT.search(token) or re.search(r"^\s*([0-9]+[A-Za-z]?)\s*$", token)
    if not match:
        return False
    number = match.group(1)
    candidates = {number, f"fig:{number}", f"tab:{number}", f"res:{number}"}
    return bool(candidates & artifacts)


def run(intro: dict, library: dict, artifacts: list[str], inventory: dict, corpus: str) -> dict:
    issues: list[dict] = []
    artifacts_set = set(artifacts)
    corpus_numbers = _numbers(corpus)
    required_sections = inventory.get("required_sections") or []
    used: set[str] = set()

    def check_citations(keys, context: str, minimum: int = 0):
        keys = [str(key) for key in (keys or [])]
        if len(keys) < minimum:
            issues.append({"code": "missing_citation", "severity": "error",
                           "detail": f"{context} needs at least {minimum} citation(s)"})
        for key in keys:
            used.add(key)
            if not _CITE_OK.match(key):
                issues.append({"code": "invalid_citation_key", "severity": "error", "detail": f"{context}: {key}"})
            elif key not in library:
                issues.append({"code": "unknown_citation", "severity": "error", "detail": f"{context}: {key}"})
            else:
                entry = library[key]
                if not (entry.get("author") or entry.get("authors")):
                    issues.append({"code": "citation_metadata", "severity": "warn",
                                   "detail": f"{key} has no author field"})
                if not entry.get("year"):
                    issues.append({"code": "citation_metadata", "severity": "warn",
                                   "detail": f"{key} has no year"})

    def check_numbers(text: str, context: str):
        for value in _numbers(text):
            if value not in corpus_numbers:
                issues.append({"code": "fabricated_number", "severity": "error",
                               "detail": f"{context}: {value:g} not found in the materials"})

    def check_basis(entry: dict, context: str, fallback=None):
        text = _norm(entry.get("text", ""))
        if _STRONG.search(text):
            basis = entry.get("basis") or (fallback or {}).get("basis")
            detail = entry.get("basis_detail") or (fallback or {}).get("basis_detail")
            if not basis:
                issues.append({"code": "strong_claim_without_basis", "severity": "error",
                               "detail": f"{context}: {text[:60]}"})
            elif len(str(detail or "").strip()) < _MIN_BASIS_DETAIL:
                issues.append({"code": "strong_claim_without_detail", "severity": "error",
                               "detail": f"{context}: basis_detail must state the checked scope"})

    sections = intro.get("sections") or []
    gap = intro.get("gap") or {}
    ids = [str(section.get("id")) for section in sections]
    if required_sections and ids != list(required_sections):
        issues.append({"code": "section_structure", "severity": "error",
                       "detail": f"expected {required_sections}, got {ids}"})

    for section in sections:
        sid = str(section.get("id"))
        minimum = 1 if sid in {"background", "gap", "related_work"} else 0
        for number, paragraph in enumerate(section.get("paragraphs") or [], start=1):
            check_citations(paragraph.get("citations"), f"{sid} p{number}", minimum)
            check_numbers(paragraph.get("text", ""), f"{sid} p{number}")
            check_basis(paragraph, f"{sid} p{number}",
                        fallback=gap if sid == "gap" else None)

    groups = (intro.get("related_work") or {}).get("groups") or []
    if not groups:
        issues.append({"code": "missing_related_work", "severity": "error", "detail": "no groups"})
    for number, group in enumerate(groups, start=1):
        dimension = str(group.get("dimension", "")).strip()
        works = group.get("works") or []
        if not dimension:
            issues.append({"code": "group_without_dimension", "severity": "error", "detail": f"group {number}"})
        if len(works) < 2:
            issues.append({"code": "group_too_small", "severity": "error",
                           "detail": f"group {number} has {len(works)} work(s)"})
        for work in works:
            check_citations([work.get("key")], f"group {number}")
            if not str(work.get("claim", "")).strip():
                issues.append({"code": "empty_claim", "severity": "error", "detail": f"group {number}"})
            if not str(work.get("limitation", "")).strip():
                issues.append({"code": "empty_limitation", "severity": "warn", "detail": f"group {number}"})
            check_numbers(work.get("claim", ""), f"group {number}")

    gap = intro.get("gap") or {}
    gap = intro.get("gap") or {}
    cited_in_text = set(used)
    if not str(gap.get("text", "")).strip():
        issues.append({"code": "missing_gap", "severity": "error", "detail": "gap.text is empty"})
    derived = [str(key) for key in (gap.get("derived_from") or [])]
    check_citations(derived, "gap", 2)
    if not str(gap.get("reasoning", "")).strip():
        issues.append({"code": "gap_without_reasoning", "severity": "error",
                       "detail": "gap.reasoning is empty"})
    for key in derived:
        if key not in cited_in_text:
            issues.append({"code": "gap_source_not_cited", "severity": "error",
                           "detail": f"{key} is not cited in the text"})
    check_basis(gap, "gap")
    check_numbers(gap.get("text", ""), "gap")
    check_numbers(gap.get("reasoning", ""), "gap reasoning")

    contributions = intro.get("contributions") or []
    if not contributions:
        issues.append({"code": "missing_contributions", "severity": "error", "detail": "none"})
    for number, item in enumerate(contributions, start=1):
        evidence = item.get("evidence") or []
        if not evidence:
            issues.append({"code": "contribution_without_evidence", "severity": "error",
                           "detail": f"contribution {number}"})
        for token in evidence:
            if not _artifact_ok(str(token), artifacts_set):
                issues.append({"code": "unknown_artifact", "severity": "error",
                               "detail": f"contribution {number}: {token}"})
        check_numbers(item.get("text", ""), f"contribution {number}")
        check_basis(item, f"contribution {number}")

    for key in inventory.get("required_citations") or []:
        if key not in used:
            issues.append({"code": "required_citation_missing", "severity": "error",
                           "detail": key})

    errors = [issue for issue in issues if issue["severity"] == "error"]
    counts = {
        "sections": len(sections),
        "paragraphs": sum(len(section.get("paragraphs") or []) for section in sections),
        "groups": len(groups),
        "citations_used": len(used),
        "library_size": len(library),
        "contributions": len(contributions),
        "errors": len(errors),
        "warnings": len(issues) - len(errors),
    }
    return {"ok": not errors, "issues": issues, "counts": counts}


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Verify an introduction draft")
    parser.add_argument("--work", required=True)
    args = parser.parse_args(argv)
    work = Path(args.work)
    intro_path = work / "intro.json"
    if not intro_path.exists():
        print(json.dumps({"ok": False, "error": f"missing {intro_path}"}, ensure_ascii=False))
        return 1
    intro = json.loads(intro_path.read_text(encoding="utf-8-sig"))
    library = json.loads((work / "library.json").read_text(encoding="utf-8"))
    artifacts = json.loads((work / "artifacts.json").read_text(encoding="utf-8"))
    inventory = json.loads((work / "inventory.json").read_text(encoding="utf-8"))
    sources = json.loads((work / "sources.json").read_text(encoding="utf-8"))
    corpus = "\n".join(sources.values())

    report = run(intro, library, artifacts, inventory, corpus)
    (work / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    counts = report["counts"]
    print(f"sections={counts['sections']} groups={counts['groups']} citations={counts['citations_used']}/{counts['library_size']} "
          f"contributions={counts['contributions']} errors={counts['errors']} warnings={counts['warnings']}")
    for issue in report["issues"]:
        print(f"  [{issue['severity']}] {issue['code']}: {issue.get('detail')}")
    return 0 if report["ok"] else 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
