"""Aggregate every mechanical check into one report: coverage, sentinels, terms, language.

Exit codes: 0 clean, 2 issues found, 1 usage error. A warning never fails the run;
an error does, so the caller repairs only the affected segments.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import glossary as glossary_mod
from protect import audit

_CJK = re.compile(r"[\u4e00-\u9fff]")
_LATIN = re.compile(r"[A-Za-z]")


def _lang_ratio(text: str, target: str) -> float:
    if not text:
        return 0.0
    if target.lower().startswith("zh"):
        return len(_CJK.findall(text)) / len(text)
    return len(_LATIN.findall(text)) / len(text)


def run(segments: list[dict], translations: dict[str, str], tokens_by_sid: dict[str, list[dict]],
        glossary_table: dict[str, list[str]] | None = None, target_lang: str = "zh",
        copy_sids: list[str] | None = None) -> dict:
    issues: list[dict] = []
    glossary_table = glossary_table or {}
    copy_sids = copy_sids or []
    known = {segment["sid"] for segment in segments}
    source_text = {segment["sid"]: segment["text"] for segment in segments}

    for sid in copy_sids:
        out = str(translations.get(sid, ""))
        if out.strip() and out.strip() != source_text.get(sid, "").strip():
            issues.append({"sid": sid, "code": "copy_mismatch", "severity": "error",
                           "detail": "verbatim block was altered; formulas and fragments must be copied"})

    for segment in segments:
        sid = segment["sid"]
        if sid not in translations or not str(translations[sid]).strip():
            issues.append({"sid": sid, "code": "missing_seg", "severity": "error",
                           "detail": "no translation for this segment"})
            continue
        out = str(translations[sid])
        for item in audit(tokens_by_sid.get(sid, []), out):
            issues.append({"sid": sid, "severity": "error", **item})
        ids = [token["id"] for token in tokens_by_sid.get(sid, [])]
        # Only tokens sharing the same numeric core are order-sensitive: swapping
        # 85 °C and 85 % silently attaches a unit to the wrong value. Different
        # numbers may legitimately move when the target language reorders clauses.
        by_core: dict[str, list[dict]] = {}
        for token in tokens_by_sid.get(sid, []):
            core = re.sub(r"\D", "", token.get("raw", ""))
            if core:
                by_core.setdefault(core, []).append(token)
        for core, group in by_core.items():
            if len(group) < 2:
                continue
            original = [token["id"] for token in group]
            found = [(out.find(token_id), token_id) for token_id in original if out.find(token_id) >= 0]
            if len(found) == len(original) and [token_id for _, token_id in sorted(found)] != original:
                issues.append({"sid": sid, "code": "placeholder_order", "severity": "warn",
                               "detail": f"values sharing {core} appear in a different order than the source"})
        if segment.get("kind") in {"formula", "ref"}:
            continue
        ratio = _lang_ratio(out, target_lang)
        threshold = 0.20 if target_lang.lower().startswith("zh") else 0.45
        if ratio < threshold:
            issues.append({"sid": sid, "code": "lang_mix", "severity": "warn",
                           "detail": f"target-language ratio {ratio:.2f} < {threshold}"})

    for sid in translations:
        if sid not in known:
            issues.append({"sid": sid, "code": "extra_seg", "severity": "error",
                           "detail": "translation for a segment that does not exist"})

    if glossary_table:
        source = {segment["sid"]: segment["text"] for segment in segments if segment["sid"] in translations}
        issues.extend(glossary_mod.lint(source, translations, glossary_table))

    errors = [i for i in issues if i.get("severity") == "error"]
    counts = {
        "segments": len(segments),
        "translated": sum(1 for s in segments if str(translations.get(s["sid"], "")).strip()),
        "placeholders": sum(len(v) for v in tokens_by_sid.values()),
        "glossary_terms": len(glossary_table),
        "errors": len(errors),
        "warnings": len(issues) - len(errors),
    }
    return {"ok": not errors, "issues": issues, "counts": counts}


def _load_json(path: Path, default):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Verify bilingual translation artifacts")
    parser.add_argument("--work", required=True, help="directory holding segments.json, translations.json, tokens.json")
    parser.add_argument("--glossary", default=None, help="terminology TSV (defaults to <work>/glossary.tsv)")
    parser.add_argument("--target", default=None, help="target language code (defaults to manifest.json)")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    work = Path(args.work)
    target = args.target
    if not target:
        manifest_path = work / "manifest.json"
        target = "zh"
        if manifest_path.exists():
            target = json.loads(manifest_path.read_text(encoding="utf-8")).get("target_lang") or "zh"
    segments = _load_json(work / "segments.json", [])
    translations = _load_json(work / "translations.json", {})
    tokens = _load_json(work / "tokens.json", {})
    glossary_path = Path(args.glossary) if args.glossary else work / "glossary.tsv"
    table = glossary_mod.load(glossary_path) if glossary_path.exists() else {}
    copy_path = work / "copy.json"
    copy_sids = json.loads(copy_path.read_text(encoding="utf-8")) if copy_path.exists() else []
    if not segments:
        print(json.dumps({"ok": False, "error": f"no segments in {work}"}, ensure_ascii=False))
        return 1

    report = run(segments, translations, tokens, table, target, copy_sids)
    (work / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(f"segments={report['counts']['segments']} translated={report['counts']['translated']} "
              f"errors={report['counts']['errors']} warnings={report['counts']['warnings']}")
        for issue in report["issues"]:
            print(f"  [{issue.get('severity')}] {issue['sid']} {issue['code']}: {issue.get('detail') or issue.get('term')}")
    return 0 if report["ok"] else 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
