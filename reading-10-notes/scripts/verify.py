"""Verify structured notes against the paper: anchors, quotes, numbers, field coverage.

Every note item must carry at least one anchor {page, section, quote}. The quote has
to occur verbatim (whitespace-normalized) on that page, and every number in the item
must occur inside one of its quotes. Missing fields are only acceptable when they are
listed in `gaps` with a reason.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from pathlib import Path

CLAIMS = {"reported", "inferred", "uncertain"}
_NUMBER = re.compile(r"\d+(?:[.,]\d+)*")
_LOCATOR = re.compile(r"(?:§\s*\d+(?:\.\d+)*|\b(?:Section|Sec|Fig|Table|Eq)\.?\s*\d+(?:\.\d+)*)", re.I)


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", unicodedata.normalize("NFKC", str(text))).strip().lower()


def _numbers(text: str) -> set[float]:
    text = _LOCATOR.sub(" ", str(text))  # section/figure locators are not data
    values = set()
    for match in _NUMBER.findall(text):
        try:
            values.add(float(match.replace(",", "")))
        except ValueError:
            continue
    return values


def _digits(text: str) -> str:
    return re.sub(r"\D", "", text)


def _check_anchor(anchor: dict, pages: dict[str, str], sections: dict[str, dict]) -> list[str]:
    problems = []
    page = str(anchor.get("page", "")).strip()
    quote = str(anchor.get("quote", "")).strip()
    section = str(anchor.get("section", "")).strip()
    if not page or page not in pages:
        problems.append(f"page {page!r} not in the paper")
    if not section or section not in sections:
        problems.append(f"section {section!r} not found")
    elif page.isdigit():
        section_pages = sections[section].get("pages") or []
        if section_pages and int(page) not in section_pages:
            problems.append(f"page {page} is not part of section {section}")
    if len(quote) < 8:
        problems.append("quote shorter than 8 characters")
    if page in pages and quote and _norm(quote) not in _norm(pages[page]):
        problems.append("quote does not occur on that page")
    return problems


def run(notes: dict, pages: dict[str, str], sections: list[dict], required_fields: list[str]) -> dict:
    issues: list[dict] = []
    sections_by_id = {section["id"]: section for section in sections}
    required = list(dict.fromkeys(required_fields))
    covered: set[str] = set()
    gapped: set[str] = set()
    seen: dict[str, str] = {}

    for section in notes.get("gaps", []) or []:
        field = str(section.get("field", ""))
        if field not in required:
            issues.append({"code": "field_unknown", "severity": "error",
                           "detail": f"gap names unknown field {field!r}"})
        if not str(section.get("reason", "")).strip():
            issues.append({"code": "gap_without_reason", "severity": "error",
                           "detail": f"gap for {field!r} has no reason"})
        gapped.add(field)

    fields = notes.get("fields") or {}
    for field, items in fields.items():
        if field not in required:
            issues.append({"code": "field_unknown", "severity": "warn",
                           "detail": f"field {field!r} is not in fields.json"})
        if not isinstance(items, list):
            issues.append({"code": "invalid_field", "severity": "error", "detail": f"{field} is not a list"})
            continue
        for item in items:
            text = str(item.get("text", "")).strip()
            claim = str(item.get("claim", "")).strip().lower()
            anchors = item.get("anchors") or []
            if not text:
                issues.append({"code": "empty_text", "severity": "error", "detail": field})
                continue
            if claim not in CLAIMS:
                issues.append({"code": "invalid_claim", "severity": "error",
                               "detail": f"{field}: {claim!r} not one of {sorted(CLAIMS)}"})
            if not anchors:
                issues.append({"code": "no_anchor", "severity": "error", "detail": f"{field}: {text[:60]}"})
            quotes = []
            for anchor in anchors:
                problems = _check_anchor(anchor, pages, sections_by_id)
                for problem in problems:
                    issues.append({"code": "invalid_anchor", "severity": "error",
                                   "detail": f"{field}: {problem}"})
                quotes.append(str(anchor.get("quote", "")))
            quote_values = set()
            for quote in quotes:
                quote_values |= _numbers(quote)
            for number in _NUMBER.findall(_LOCATOR.sub(" ", text)):
                try:
                    value = float(number.replace(",", ""))
                except ValueError:
                    continue
                if quote_values and not any(abs(value - quoted) < 1e-9 for quoted in quote_values):
                    issues.append({"code": "fabricated_number", "severity": "error",
                                   "detail": f"{field}: {number} not in its quote"})
            normalized = _norm(text)
            if normalized in seen:
                issues.append({"code": "duplicate_item", "severity": "warn",
                               "detail": f"{field} duplicates {seen[normalized]}"})
            seen[normalized] = field
        if items:
            covered.add(field)

    for field in required:
        if field not in covered and field not in gapped:
            issues.append({"code": "missing_field", "severity": "error",
                           "detail": f"{field} has no items and no gap"})

    noted = set()
    for section in notes.get("sections", []) or []:
        sid = str(section.get("id", ""))
        if sid not in sections_by_id:
            issues.append({"code": "section_unknown", "severity": "error", "detail": sid})
            continue
        noted.add(sid)
        if not str(section.get("summary", "")).strip():
            issues.append({"code": "empty_summary", "severity": "warn", "detail": sid})
        anchors = section.get("anchors") or []
        if not anchors:
            issues.append({"code": "section_without_anchor", "severity": "warn", "detail": sid})
        for anchor in anchors:
            for problem in _check_anchor(anchor, pages, sections_by_id):
                issues.append({"code": "invalid_section_anchor", "severity": "error",
                               "detail": f"{sid}: {problem}"})
    for section in sections:
        if section["id"] not in noted:
            issues.append({"code": "section_not_noted", "severity": "warn",
                           "detail": f"{section['id']} {section.get('title', '')[:40]}"})

    if not str(notes.get("summary", "")).strip():
        issues.append({"code": "missing_summary", "severity": "warn", "detail": "top-level summary is empty"})

    errors = [issue for issue in issues if issue["severity"] == "error"]
    counts = {
        "sections": len(sections),
        "sections_noted": len(noted),
        "fields_required": len(required),
        "fields_covered": len(covered),
        "gaps": len(gapped),
        "items": sum(len(items) for items in fields.values() if isinstance(items, list)),
        "errors": len(errors),
        "warnings": len(issues) - len(errors),
    }
    return {"ok": not errors, "issues": issues, "counts": counts}


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Verify structured paper notes")
    parser.add_argument("--work", required=True)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    work = Path(args.work)
    notes_path = work / "notes.json"
    if not notes_path.exists():
        print(json.dumps({"ok": False, "error": f"missing {notes_path}"}, ensure_ascii=False))
        return 1
    notes = json.loads(notes_path.read_text(encoding="utf-8-sig"))
    pages = json.loads((work / "pages.json").read_text(encoding="utf-8"))
    sections = json.loads((work / "sections.json").read_text(encoding="utf-8"))
    fields = json.loads((work / "fields.json").read_text(encoding="utf-8"))

    report = run(notes, pages, sections, fields)
    (work / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        counts = report["counts"]
        print(f"sections={counts['sections']} noted={counts['sections_noted']} fields={counts['fields_covered']}/{counts['fields_required']} "
              f"items={counts['items']} errors={counts['errors']} warnings={counts['warnings']}")
        for issue in report["issues"]:
            print(f"  [{issue['severity']}] {issue['code']}: {issue.get('detail')}")
    return 0 if report["ok"] else 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
