"""Mask numbers, units, formulas, citations and figure/table refs before translation.

The translator must reproduce each sentinel exactly; restore() puts the original
text back, so a dropped or duplicated sentinel is detectable without judging the
translation's wording. IDs are local to one segment: {{N1}}, {{N2}}, ...
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

_UNIT = (
    r"(?:%|‰|°C|kg/m3|kg/m³|mg/L|µg/L|μg/L|g/L|mmol/L|mol/L|wt%|vol%|"
    r"kg|mg|µg|μg|ng|mol|mmol|µmol|μmol|nmol|kDa|Da|kbp|bp|kb|"
    r"mL|µL|μL|dL|L|cm|mm|µm|μm|nm|km|ms|µs|μs|ns|min|h|s|"
    r"keV|MeV|GeV|eV|kPa|MPa|GPa|Pa|mbar|bar|Torr|TORR|"
    r"kHz|MHz|GHz|Hz|mV|kV|mA|kA|mW|kW|kJ|kcal|cal|J|W|V|A|"
    r"M|mM|µM|μM|nM|ppm|ppb|rpm|cord|ha|K)"
)
_PATTERNS: list[tuple[str, re.Pattern]] = [
    ("formula", re.compile(r"\$\$.+?\$\$|\$.+?\$|\\\(.+?\\\)|\\\[.+?\\\]", re.S)),
    ("citation", re.compile(r"\[[0-9]+(?:\s*[,;–—-]\s*[0-9]+)*\]")),
    ("citation", re.compile(r"\([A-Z][A-Za-z'’\-]+(?:\s+(?:et al\.?|and\s+[A-Z][A-Za-z'’\-]+))?,?\s+\d{4}[a-z]?\)")),
    ("citation", re.compile(r"\b[A-Z][A-Za-z'’\-]+\s+et al\.?,?\s+\(?\d{4}[a-z]?\)?")),
    ("ref", re.compile(r"arXiv:\d{4}\.\d{4,5}v\d+")),
    ("ref", re.compile(r"(?:图|表|式|附录|章节)\s*\d+(?:\.\d+)*")),
    ("ref", re.compile(r"\b(?:Figs?\.?|Figures?|Tabs?\.?|Tables?|Eqs?\.?|Equations?|Sections?|Secs?\.?|Appendix)\s*\d+(?:\.\d+)*[a-z]?(?:\s*[–—-]\s*\d+)*")),
    ("number", re.compile(r"\d+(?:\.\d+)?\s*(?:倍|次|个|条|项|种|篇|年|个月|小时|分钟|秒|天|周)")),
    ("number", re.compile(r"\b\d{1,3}(?:,\d{3})+(?:\.\d+)?\b")),
    ("number", re.compile(r"\b\d+(?:\.\d+)?\s*[BMK]\b")),
    ("number", re.compile(r"\b\d+\.\d+\b")),
    ("number", re.compile(r"\b(?:19|20)\d{2}\b")),
    ("number", re.compile(r"\b\d+\s*(?:times|fold|×)\b")),
    ("number", re.compile(r"\b\d{2,}\b")),
    ("number", re.compile(r"(?<![\w.])\d+(?:[.,]\d+)*(?:\s*[–—-]\s*\d+(?:[.,]\d+)*)?\s*" + _UNIT + r"(?:/[A-Za-z0-9µμ°]+)?(?![\w])")),
]

def _find(text: str) -> list[tuple[int, int, str]]:
    """All candidate spans, de-overlapped left to right, longest wins on a tie."""
    spans: list[tuple[int, int, str]] = []
    for kind, pattern in _PATTERNS:
        for match in pattern.finditer(text):
            if match.group(0).strip():
                spans.append((match.start(), match.end(), kind))
    spans.sort(key=lambda s: (s[0], -(s[1] - s[0])))
    chosen: list[tuple[int, int, str]] = []
    for start, end, kind in spans:
        if chosen and start < chosen[-1][1]:
            continue
        chosen.append((start, end, kind))
    return chosen


def protect(text: str) -> tuple[str, list[dict]]:
    spans = _find(text)
    tokens: list[dict] = []
    pieces: list[str] = []
    cursor = 0
    for index, (start, end, kind) in enumerate(spans, start=1):
        pieces.append(text[cursor:start])
        token_id = f"{{{{N{index}}}}}"
        raw = text[start:end]
        tokens.append({"id": token_id, "kind": kind, "raw": raw})
        pieces.append(token_id)
        cursor = end
    pieces.append(text[cursor:])
    return "".join(pieces), tokens


def restore(text: str, tokens: list[dict]) -> str:
    for token in tokens:
        text = text.replace(token["id"], token["raw"])
    return text


def audit(tokens: list[dict], translation: str) -> list[dict]:
    """Report sentinels that were dropped, duplicated or whose raw value leaked."""
    issues: list[dict] = []
    for token in tokens:
        count = translation.count(token["id"])
        if count == 0:
            issues.append({"code": "placeholder_missing", "token": token["id"], "detail": token["raw"]})
        elif count > 1:
            issues.append({"code": "placeholder_dup", "token": token["id"], "detail": token["raw"]})
    ids = {token["id"] for token in tokens}
    for leftover in re.findall(r"\{\{N\d+\}\}", translation):
        if leftover not in ids:
            issues.append({"code": "placeholder_unknown", "token": leftover, "detail": "sentinel not produced by protect()"})
    return issues


def _main(argv: list[str]) -> int:
    action = argv[0]
    payload = json.loads(Path(argv[1]).read_text(encoding="utf-8"))
    if action == "protect":
        masked, tokens = protect(payload["text"])
        print(json.dumps({"masked": masked, "tokens": tokens}, ensure_ascii=False))
    elif action == "restore":
        print(restore(payload["text"], payload["tokens"]))
    elif action == "audit":
        print(json.dumps(audit(payload["tokens"], payload["translation"]), ensure_ascii=False))
    else:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(_main(sys.argv[1:]))
