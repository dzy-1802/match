"""Load a terminology table and lint translations against it.

Table format (tab separated):  source_term <TAB> target_alias[|alias2|alias3] <TAB> note
Lines starting with '#' and a header row are ignored. The point is that the table is
enforced after translation, not merely pasted into a prompt.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

_CJK = re.compile(r"[\u4e00-\u9fff]")


def load(path: Path | str) -> dict[str, list[str]]:
    table: dict[str, list[str]] = {}
    for raw_line in Path(path).read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        parts = [p.strip() for p in line.split("\t")]
        if len(parts) < 2:
            continue
        source, targets = parts[0], parts[1]
        if source.lower() in {"source", "term", "原文", "原术语"}:
            continue
        aliases = [a.strip() for a in targets.split("|") if a.strip()]
        if source and aliases:
            table[source] = aliases
    return table


def _contains(text: str, term: str) -> bool:
    if not term:
        return False
    if re.fullmatch(r"[A-Za-z0-9\- ]+", term):
        return re.search(r"(?<![A-Za-z0-9])" + re.escape(term) + r"(?![A-Za-z0-9])", text, re.I) is not None
    return term in text


def _alias_present(alias: str, out: str) -> bool:
    """Case-insensitive and punctuation-insensitive, tolerant of English inflection.

    Handles 'anneal/annealing/annealed', 'efficiency/efficiencies' and
    'spin-coating/spin coated' without loosening the match for other terms.
    """
    if _CJK.search(alias):
        return alias in out
    folded = re.sub(r"[^a-z0-9]+", "", out.casefold())
    target = re.sub(r"[^a-z0-9]+", "", alias.casefold())
    if not target:
        return False
    candidates = {target}
    if target.endswith("y"):
        candidates.add(target[:-1] + "ies")
    stem = re.sub(r"(?:ing|ed|es|s|ion)$", "", target)
    if len(stem) >= 4:
        candidates.add(stem)
    return any(candidate in folded for candidate in candidates)


def _cjk_windows(text: str, width: int) -> list[str]:
    return [text[i:i + width] for i in range(0, max(0, len(text) - width + 1)) if _CJK.search(text[i:i + width])]


def _close_variants(text: str, canonical: str, alias_set: set[str]) -> list[str]:
    """Same-length CJK windows sharing all but one character with the locked term."""
    width = len(canonical)
    if width < 3 or not _CJK.search(canonical):
        return []
    canonical_chars = set(canonical)
    found: list[str] = []
    for window in _cjk_windows(text, width):
        if window == canonical or window in alias_set or not _CJK.search(window):
            continue
        overlap = len(canonical_chars & set(window))
        if overlap >= width - 1 and window not in found:
            found.append(window)
    return found


def lint(source: dict[str, str], translations: dict[str, str], glossary: dict[str, list[str]]) -> list[dict]:
    issues: list[dict] = []
    alias_sets = {term: set(aliases) for term, aliases in glossary.items()}

    for sid, src in source.items():
        out = translations.get(sid, "")
        for term, aliases in glossary.items():
            if not _contains(src, term):
                continue
            if any(_alias_present(alias, out) for alias in aliases):
                continue  # locked rendering present: nothing to report for this term
            # No allowed alias: a near-miss is a wrong rendering; otherwise the term is missing.
            variants: list[str] = []
            for alias in aliases:
                variants.extend(_close_variants(out, alias, alias_sets[term]))
            if variants:
                issues.append({
                    "sid": sid, "code": "term_variant", "severity": "warn",
                    "term": term, "expected": "|".join(aliases), "found": variants[0],
                })
            else:
                issues.append({
                    "sid": sid, "code": "term_missing", "severity": "error",
                    "term": term, "expected": "|".join(aliases), "found": None,
                })
    return issues


def inject(segment_text: str, glossary: dict[str, list[str]], limit: int = 24) -> list[str]:
    """The subset of the locked table that actually occurs in this segment."""
    picked = [term for term in glossary if _contains(segment_text, term)]
    return picked[:limit]


def suggest(segments: list[dict], limit: int = 30) -> list[dict]:
    """Candidate terms from capitalized words and hyphenated compounds seen twice or more."""
    counts: dict[str, int] = {}
    for segment in segments:
        text = segment.get("text", "")
        for match in re.finditer(r"\b[A-Z][A-Za-z0-9]*(?:-[A-Za-z0-9]+)*\b", text):
            term = match.group(0)
            if len(term) >= 3:
                counts[term] = counts.get(term, 0) + 1
    ranked = sorted(counts.items(), key=lambda item: (-item[1], item[0]))
    return [{"term": term, "count": count} for term, count in ranked if count >= 2][:limit]


def _main(argv: list[str]) -> int:
    if argv[0] == "lint":
        payload = json.loads(Path(argv[1]).read_text(encoding="utf-8"))
        issues = lint(payload["source"], payload["translations"], load(payload["glossary"]))
        print(json.dumps(issues, ensure_ascii=False))
        return 0 if not issues else 2
    if argv[0] == "inject":
        if "--work" in argv:
            work = Path(argv[argv.index("--work") + 1])
            sid = argv[argv.index("--sid") + 1]
            segments = json.loads((work / "segments.json").read_text(encoding="utf-8"))
            table = load(work / "glossary.tsv") if (work / "glossary.tsv").exists() else {}
            text = next((s["text"] for s in segments if s["sid"] == sid), "")
            print(json.dumps({"sid": sid, "terms": inject(text, table)}, ensure_ascii=False))
            return 0
        payload = json.loads(Path(argv[1]).read_text(encoding="utf-8"))
        print(json.dumps(inject(payload["text"], load(payload["glossary"])), ensure_ascii=False))
        return 0
    if argv[0] == "suggest":
        segments = json.loads(Path(argv[1]).read_text(encoding="utf-8"))
        print(json.dumps(suggest(segments, int(argv[2]) if len(argv) > 2 else 30), ensure_ascii=False, indent=2))
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(_main(sys.argv[1:]))
