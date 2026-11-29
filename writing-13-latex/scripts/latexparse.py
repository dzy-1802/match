"""Parse a TeX log into classified, line-located problems."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

_ERROR = re.compile(r"^! (.+)$", re.M)
_LINE = re.compile(r"^l\.(\d+)\s*(.*)$", re.M)
_UNDEF_REF = re.compile(r"LaTeX Warning: Reference `([^']+)' on page \d+ undefined")
_UNDEF_CITE = re.compile(r"(?:LaTeX|Package natbib) Warning: Citation `([^']+)'[^\n]*undefined")
_MULTI_LABEL = re.compile(r"LaTeX Warning: Label `([^']+)' multiply defined")
_OVERFULL = re.compile(r"Overfull \\hbox \(([\d.]+)pt too wide\)[^\n]*")
_MISSING_FILE = re.compile(r"! LaTeX Error: File `([^']+)' not found")
_RERUN = re.compile(r"(Rerun to get|Label\(s\) may have changed|There were undefined references)")


@dataclass
class Problem:
    kind: str
    message: str
    line: int | None = None
    name: str | None = None
    detail: str = ""

    def as_dict(self) -> dict:
        return {"kind": self.kind, "message": self.message, "line": self.line,
                "name": self.name, "detail": self.detail}


@dataclass
class BuildReport:
    errors: list[Problem] = field(default_factory=list)
    warnings: list[Problem] = field(default_factory=list)
    undefined_refs: list[str] = field(default_factory=list)
    undefined_cites: list[str] = field(default_factory=list)
    overfull: list[Problem] = field(default_factory=list)
    missing_files: list[str] = field(default_factory=list)
    rerun_requested: bool = False

    @property
    def ok(self) -> bool:
        return not self.errors and not self.undefined_refs and not self.undefined_cites and not self.missing_files

    def as_dict(self) -> dict:
        return {
            "ok": self.ok,
            "errors": [item.as_dict() for item in self.errors],
            "warnings": [item.as_dict() for item in self.warnings],
            "undefined_refs": sorted(set(self.undefined_refs)),
            "undefined_cites": sorted(set(self.undefined_cites)),
            "overfull": [item.as_dict() for item in self.overfull],
            "missing_files": sorted(set(self.missing_files)),
            "rerun_requested": self.rerun_requested,
        }


def parse_log(text: str) -> BuildReport:
    report = BuildReport()
    for match in _MISSING_FILE.finditer(text):
        report.missing_files.append(match.group(1))
    for match in _ERROR.finditer(text):
        message = match.group(1).strip()
        tail = text[match.end():match.end() + 600]
        line_match = _LINE.search(tail)
        report.errors.append(Problem("error", message,
                                     line=int(line_match.group(1)) if line_match else None,
                                     detail=line_match.group(2).strip()[:160] if line_match else ""))
    for match in _UNDEF_REF.finditer(text):
        report.undefined_refs.append(match.group(1))
    for match in _UNDEF_CITE.finditer(text):
        report.undefined_cites.append(match.group(1))
    for match in _MULTI_LABEL.finditer(text):
        report.warnings.append(Problem("warning", f"multiply defined label {match.group(1)}", name=match.group(1)))
    for match in _OVERFULL.finditer(text):
        tail = text[match.end():match.end() + 200]
        line_match = _LINE.search(tail)
        report.overfull.append(Problem("overfull", "overfull hbox",
                                       line=int(line_match.group(1)) if line_match else None,
                                       detail=f"{match.group(1)}pt too wide"))
    report.rerun_requested = bool(_RERUN.search(text))
    return report
