"""Extract text blocks with stable page/block anchors, using the best available tool.

Order: PyMuPDF -> pdfplumber -> pdftotext -> clear error. The chosen tool and any
degradation are reported in provenance, so a downstream step can say what it lost.
"""
from __future__ import annotations

import importlib.util
import re
import shutil
import subprocess
import sys
import zipfile
from dataclasses import dataclass
from pathlib import Path
from xml.etree import ElementTree as ET

_HEADING_STYLE = re.compile(r"^(heading|标题)", re.I)
_CAPTION = re.compile(r"^(Figure|Fig\.|Table|图|表)\s*\d+", re.I)
_LIGATURES = str.maketrans({"ﬁ": "fi", "ﬂ": "fl", "ﬀ": "ff", "ﬃ": "ffi", "ﬄ": "ffl", "\u00a0": " ", "\u00ad": ""})
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")


def normalize_text(text: str) -> str:
    return _CONTROL.sub("", text.translate(_LIGATURES))


class ExtractionError(RuntimeError):
    pass


@dataclass
class Segment:
    sid: str
    page: int
    kind: str
    text: str
    bbox: tuple | None = None

    def as_dict(self) -> dict:
        return {"sid": self.sid, "page": self.page, "kind": self.kind,
                "text": self.text, "bbox": list(self.bbox) if self.bbox else None}


def _classify(text: str) -> str:
    return "caption" if _CAPTION.match(text.strip()) else "para"


def join_lines(lines: list[str]) -> str:
    """Undo the PDF line wrapping: a trailing hyphen is a break, anything else a space."""
    result = ""
    for raw in lines:
        text = " ".join(raw.split())
        if not text:
            continue
        if not result:
            result = text
        elif result.endswith("-") and text[:1].isalpha():
            result = result[:-1] + text
        else:
            result = result + " " + text
    return result


_MATH_HINT = re.compile(r"[∈∆ΦΘ∑√≤≥≈≠∂∫∞πλμ×·]|\b(?:log|exp|min|max|argmax|argmin)\b|\|")


def _kind_for(text: str) -> str:
    """One- or two-glyph blocks and symbol-heavy fragments are formulas, not prose."""
    stripped = text.strip()
    if len(stripped) <= 3 and not stripped.endswith((".", "。", "!", "?", ":", "：")):
        return "formula"
    words = len(re.findall(r"[A-Za-z]{3,}", stripped))
    symbols = len(re.findall(r"[^A-Za-z0-9\s]", stripped))
    if words <= 2 and len(stripped) <= 120 and (symbols >= 3 or _MATH_HINT.search(stripped)):
        return "formula"
    return _classify(stripped)


def merge_broken_blocks(blocks: list[tuple[str, str]]) -> list[tuple[str, str]]:
    """A block ending in '-' and a following block starting with a letter are one word."""
    merged: list[tuple[str, str]] = []
    for kind, text in blocks:
        if merged and merged[-1][1].endswith("-") and text[:1].isalpha():
            prev_kind, prev_text = merged[-1]
            merged[-1] = (prev_kind, prev_text[:-1] + text)
        else:
            merged.append((kind, text))
    return merged


def _segments_from_texts(pages: list[list[tuple[str, str]]]) -> list[Segment]:
    segments: list[Segment] = []
    for page_number, blocks in enumerate(pages, start=1):
        for index, (kind, text) in enumerate(blocks, start=1):
            clean = " ".join(normalize_text(text).split())
            if clean:
                segments.append(Segment(f"p{page_number}-{index:03d}", page_number, kind, clean))
    return segments


def extract_markdown(path: Path) -> list[Segment]:
    pages: list[list[tuple[str, str]]] = [[]]
    buffer: list[str] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            if buffer:
                pages[-1].append((_classify(" ".join(buffer)), " ".join(buffer)))
                buffer = []
            continue
        if line.lstrip().startswith("#"):
            if buffer:
                pages[-1].append((_classify(" ".join(buffer)), " ".join(buffer)))
                buffer = []
            pages[-1].append(("heading", line.lstrip("# ").strip()))
            continue
        if line.lstrip().startswith("|"):
            if buffer:
                pages[-1].append((_classify(" ".join(buffer)), " ".join(buffer)))
                buffer = []
            pages[-1].append(("table", line.strip()))
            continue
        buffer.append(line.strip())
    if buffer:
        pages[-1].append((_classify(" ".join(buffer)), " ".join(buffer)))
    return _segments_from_texts(pages)


def extract_docx(path: Path) -> list[Segment]:
    with zipfile.ZipFile(path) as archive:
        xml = archive.read("word/document.xml")
    root = ET.fromstring(xml)
    ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
    body = root.find("w:body", ns)
    blocks: list[tuple[str, str]] = []
    if body is None:
        raise ExtractionError("docx has no w:body")
    for child in body:
        tag = child.tag.rsplit("}", 1)[-1]
        if tag == "p":
            text = "".join(node.text or "" for node in child.iter("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}t"))
            style = child.find(".//w:pStyle", ns)
            style_name = style.get("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}val", "") if style is not None else ""
            if text.strip():
                blocks.append(("heading" if _HEADING_STYLE.match(style_name) else _classify(text), text.strip()))
        elif tag == "tbl":
            rows = []
            for row in child.findall("w:tr", ns):
                cells = []
                for cell in row.findall("w:tc", ns):
                    cells.append("".join(node.text or "" for node in cell.iter("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}t")).strip())
                rows.append(" | ".join(cells))
            if rows:
                blocks.append(("table", "\n".join(rows)))
    return _segments_from_texts([blocks])


def extract_pdf_pymupdf(path: Path) -> list[Segment]:
    import pymupdf  # noqa: F401  (imported for the side effect of failing cleanly)

    document = pymupdf.open(path)
    pages: list[list[tuple[str, str]]] = []
    for page in document:
        raw_blocks = page.get_text("dict").get("blocks", [])
        sizes: list[float] = []
        for block in raw_blocks:
            for line in block.get("lines", []):
                for span in line.get("spans", []):
                    if span.get("text", "").strip():
                        sizes.append(round(span.get("size", 0), 1))
        body_size = max(set(sizes), key=sizes.count) if sizes else 10.0
        blocks: list[tuple[str, str]] = []
        for block in raw_blocks:
            if block.get("type") != 0:
                continue
            lines = ["".join(span.get("text", "") for span in line.get("spans", []))
                     for line in block.get("lines", [])]
            text = join_lines(lines)
            if not text.strip():
                continue
            biggest = max((span.get("size", 0) for line in block.get("lines", []) for span in line.get("spans", [])), default=0)
            kind = "heading" if biggest >= body_size * 1.18 else _kind_for(text)
            blocks.append((kind, text))
        pages.append(merge_broken_blocks(blocks))
    return _segments_from_texts(pages)


def extract_pdf_pdftotext(path: Path) -> list[Segment]:
    binary = shutil.which("pdftotext")
    if not binary:
        raise ExtractionError("pdftotext is not installed")
    result = subprocess.run([binary, "-layout", str(path), "-"], capture_output=True, text=True, timeout=120)
    if result.returncode != 0:
        raise ExtractionError(f"pdftotext failed: {result.stderr.strip()[:200]}")
    pages = []
    for page in result.stdout.split("\f"):
        blocks = [(("heading" if len(line.split()) <= 12 else "para"), line.strip())
                  for line in page.splitlines() if len(line.strip()) > 1]
        pages.append(blocks)
    return _segments_from_texts(pages)


def extract_pdf_ocr(path: Path) -> list[Segment]:
    """Last resort for scanned PDFs: rasterize each page and OCR it with tesseract."""
    binary = shutil.which("tesseract")
    if not binary:
        raise ExtractionError("scanned PDF detected but tesseract is not installed")
    import tempfile

    import pymupdf

    document = pymupdf.open(path)
    pages: list[list[tuple[str, str]]] = []
    with tempfile.TemporaryDirectory() as tmp:
        for page in document:
            png = Path(tmp) / f"page-{page.number}.png"
            page.get_pixmap(dpi=200).save(png)
            result = subprocess.run([binary, str(png), "stdout"], capture_output=True, text=True, timeout=180)
            if result.returncode != 0:
                raise ExtractionError(f"tesseract failed: {result.stderr.strip()[:200]}")
            blocks = [("para", line) for line in result.stdout.splitlines() if len(line.strip()) > 20]
            pages.append(blocks)
    return _segments_from_texts(pages)


def extract(path: Path | str) -> tuple[list[Segment], dict]:
    path = Path(path)
    suffix = path.suffix.lower()
    provenance = {"path": str(path), "extractor": None, "warnings": []}
    try:
        if suffix in {".md", ".markdown"}:
            segments = extract_markdown(path)
            provenance["extractor"] = "markdown"
        elif suffix in {".txt", ".tex", ".latex"}:
            text = path.read_text(encoding="utf-8")
            if suffix in {".tex", ".latex"}:
                text = re.sub(r"(?m)^%.*$", "", text)  # drop LaTeX comments only
            pages = [[("para", block) for block in text.split("\n\n") if block.strip()]]
            segments = _segments_from_texts(pages)
            provenance["extractor"] = "latex" if suffix in {".tex", ".latex"} else "text"
        elif suffix == ".docx":
            segments = extract_docx(path)
            provenance["extractor"] = "docx-stdlib"
        elif suffix == ".pdf":
            for candidate, label in ((extract_pdf_pymupdf, "pymupdf"), (extract_pdf_pdftotext, "pdftotext")):
                try:
                    segments = candidate(path)
                    provenance["extractor"] = label
                    break
                except ExtractionError as error:
                    provenance["warnings"].append(str(error))
                except ImportError:
                    provenance["warnings"].append("pymupdf not importable")
            else:
                raise ExtractionError(
                    "no PDF extractor available; tried pymupdf and pdftotext. "
                    "Install pymupdf (python -m pip install pymupdf) or provide pdftotext, "
                    "or translate an OCR text export instead."
                )
        else:
            raise ExtractionError(f"unsupported input type: {suffix or 'unknown'}")
    except ExtractionError:
        raise
    except Exception as error:  # corrupt files must surface as a clear failure
        raise ExtractionError(f"{type(error).__name__}: {error}") from error

    if not segments and suffix == ".pdf":
        try:
            segments = extract_pdf_ocr(path)
            provenance["extractor"] = "pymupdf+tesseract"
        except ExtractionError as error:
            provenance["warnings"].append(str(error))

    if not segments:
        raise ExtractionError(
            "no text layer found; the file may be a scanned image. "
            "Run OCR (ocr-tool / tesseract) and translate the OCR text instead."
        )
    provenance["pages"] = max(s.page for s in segments)
    provenance["segments"] = len(segments)
    return segments, provenance


_ABBREV = ("et al.", "e.g.", "i.e.", "Fig.", "Figs.", "Eq.", "Eqs.", "vs.", "approx.",
           "No.", "Ref.", "Refs.", "cf.", "Sec.", "Tab.", "et al.,")


def split_sentences(text: str) -> list[str]:
    """Split into sentences without breaking decimals, 'et al.' or 'Fig. 3'."""
    marker = "\u241e"
    protected = text
    for abbreviation in _ABBREV:
        protected = protected.replace(abbreviation, abbreviation.replace(".", marker))
    protected = re.sub(r"([。！？])", r"\1\n", protected)
    parts = re.split(r"(?<=[.!?])\s+|\n+", protected)
    sentences = [part.strip().replace(marker, ".") for part in parts if part.strip()]
    return sentences


def _main(argv: list[str]) -> int:
    import json
    segments, provenance = extract(argv[0])
    out = Path(argv[1]) if len(argv) > 1 else Path("segments.json")
    out.write_text(json.dumps([s.as_dict() for s in segments], ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(provenance, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(_main(sys.argv[1:]))
