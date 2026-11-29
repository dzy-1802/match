"""Compile a LaTeX project with the best available engine and classify the log.

Engine discovery order: tectonic -> latexmk -> pdflatex (+bibtex). The chosen engine,
command, pass count, log path and PDF are recorded so the build is reproducible.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

from latexparse import parse_log

_PAGES = re.compile(r"Output written on .*?\((\d+) pages?")


def _which(name: str) -> str | None:
    return shutil.which(name)


def _run(command: list[str], cwd: Path, timeout: int = 600) -> tuple[int, str, str]:
    started = time.time()
    try:
        result = subprocess.run(command, cwd=str(cwd), capture_output=True, text=True,
                                timeout=timeout, errors="replace")
        return result.returncode, result.stdout or "", result.stderr or ""
    except subprocess.TimeoutExpired:
        return 124, "", f"timeout after {timeout}s (started {time.time() - started:.0f}s ago)"


def _find_pdf(project: Path) -> Path | None:
    candidates = sorted(project.rglob("*.pdf"), key=lambda path: path.stat().st_mtime, reverse=True)
    return candidates[0] if candidates else None


def _read_log(project: Path) -> tuple[str, Path | None]:
    logs = sorted(project.rglob("*.log"), key=lambda path: path.stat().st_mtime, reverse=True)
    if not logs:
        return "", None
    return logs[0].read_text(encoding="utf-8", errors="replace"), logs[0]


def compile_project(project: Path, main: str, engine: str = "auto", passes: int = 3,
                    timeout: int = 600) -> dict:
    project = Path(project).resolve()
    order = [engine] if engine != "auto" else ["tectonic", "latexmk", "pdflatex"]
    available = [name for name in order if _which(name)]
    if not available:
        return {"ok": False, "engine": None,
                "error": "no LaTeX engine found; install tectonic, latexmk or pdflatex",
                "command": [], "passes": 0, "attempts": []}

    attempts: list[dict] = []
    for name in available:
        payload = _run_engine(name, project, main, passes, timeout)
        attempts.append({"engine": name, "ok": payload["ok"], "exit_code": payload["exit_code"],
                         "pdf_path": payload.get("pdf_path")})
        payload["attempts"] = attempts
        if payload.get("pdf_path"):
            return payload
    last = _run_engine(available[-1], project, main, passes, timeout)
    last["attempts"] = attempts
    return last


def _run_engine(name: str, project: Path, main: str, passes: int, timeout: int) -> dict:
    command: list[str] = []
    passes_used = 1
    if name == "tectonic":
        build_dir = project / "build"
        build_dir.mkdir(exist_ok=True)
        command = [_which("tectonic"), "-X", "compile", main, "--outdir", str(build_dir), "--keep-logs"]
        code, out, err = _run(command, project, timeout)
    elif name == "latexmk":
        command = [_which("latexmk"), "-pdf", "-interaction=nonstopmode", "-halt-on-error",
                   "-file-line-error", main]
        code, out, err = _run(command, project, timeout)
    else:
        passes_used = 0
        code, out, err = 0, "", ""
        for _ in range(max(1, passes)):
            command = [_which("pdflatex"), "-interaction=nonstopmode", "-halt-on-error",
                       "-file-line-error", main]
            code, out, err = _run(command, project, timeout)
            passes_used += 1
            if code != 0:
                break
            aux = project / (Path(main).stem + ".aux")
            if aux.exists() and any(project.glob("*.bib")):
                _run([_which("bibtex"), Path(main).stem], project, timeout)

    log_text, log_path = _read_log(project)
    report = parse_log(log_text)
    pdf = _find_pdf(project)
    pages = None
    match = _PAGES.search(log_text)
    if match:
        pages = int(match.group(1))
    return {
        "ok": report.ok and code == 0 and pdf is not None,
        "engine": name,
        "command": command,
        "passes": passes_used,
        "exit_code": code,
        "stdout_tail": out[-2000:],
        "stderr_tail": err[-2000:],
        "log_path": str(log_path) if log_path else None,
        "log_sha256": hashlib.sha256(log_text.encode("utf-8", "replace")).hexdigest() if log_text else None,
        "pdf_path": str(pdf) if pdf else None,
        "pdf_bytes": pdf.stat().st_size if pdf else 0,
        "pages": pages,
        "diagnostics": report.as_dict(),
    }


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Compile a LaTeX project and parse its log")
    parser.add_argument("--project", required=True)
    parser.add_argument("--main", required=True)
    parser.add_argument("--engine", default="auto", choices=["auto", "tectonic", "latexmk", "pdflatex"])
    parser.add_argument("--passes", type=int, default=3)
    parser.add_argument("--report", default=None)
    args = parser.parse_args(argv)

    payload = compile_project(Path(args.project), args.main, args.engine, args.passes)
    report_path = Path(args.report) if args.report else Path(args.project) / "compile-report.json"
    report_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({key: payload.get(key) for key in
                      ("ok", "engine", "passes", "exit_code", "pdf_path", "pdf_bytes", "pages")},
                     ensure_ascii=False, indent=2))
    if not payload.get("ok"):
        print("diagnostics:", json.dumps(payload.get("diagnostics"), ensure_ascii=False)[:800])
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
