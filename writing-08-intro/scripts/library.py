"""Read a bibliography (.bib or JSON) into keys plus metadata, and scan sources for artifacts.

The point is to make citations checkable: a key must exist, its metadata must be
present, and a contribution must point at a real figure/table/result anchor.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

_BIB_ENTRY = re.compile(r"@(\w+)\s*\{\s*([^,\s]+)\s*,(.*?)\}\s*(?=@|\Z)", re.S)
_BIB_FIELD = re.compile(r"(\w+)\s*=\s*[{\"]([^}\"]*)[}\"]", re.S)


def load_bibliography(path: Path) -> dict[str, dict]:
    text = path.read_text(encoding="utf-8-sig", errors="replace")
    if path.suffix.lower() == ".json":
        data = json.loads(text)
        items = data.values() if isinstance(data, dict) else data
        entries = {}
        for item in items:
            key = str(item.get("id") or item.get("key") or "")
            if key:
                entries[key] = {k: str(v) for k, v in item.items() if k not in {"id", "key"}}
        return entries
    entries = {}
    for match in _BIB_ENTRY.finditer(text):
        kind, key, body = match.group(1), match.group(2), match.group(3)
        fields = {name.lower(): value.strip() for name, value in _BIB_FIELD.findall(body)}
        fields["type"] = kind.lower()
        entries[key] = fields
    return entries


def source_text(path: Path) -> str:
    if path.suffix.lower() in {".md", ".txt", ".tex", ".bib"}:
        return path.read_text(encoding="utf-8-sig", errors="replace")
    if path.suffix.lower() == ".json":
        return path.read_text(encoding="utf-8-sig", errors="replace")
    return ""


def artifact_index(texts: dict[str, str]) -> set[str]:
    """Labels, figure/table references and result ids that a contribution may cite."""
    ids: set[str] = set()
    for name, text in texts.items():
        ids.update(re.findall(r"\\label\{([^}]+)\}", text))
        ids.update(re.findall(r"\b(?:Figure|Fig\.?|Table)\s*(\d+[A-Za-z]?)\b", text))
        ids.update(re.findall(r"\b(res:[A-Za-z0-9_.-]+)\b", text))
    return ids
