"""Read a Playground case.json and validate result.json against its output_contract.

Only the shapes this competition actually uses are interpreted; anything unknown is
kept verbatim in Case.raw so the caller can act on it instead of guessing.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

DEFAULT_TARGET = "zh"
_TYPE_ALIASES = {
    "string": (str,), "str": (str,), "text": (str,), "path": (str,),
    "array": (list,), "list": (list,),
    "object": (dict,), "dict": (dict,), "mapping": (dict,),
    "number": (int, float), "integer": (int,), "int": (int,), "float": (int, float),
    "boolean": (bool,), "bool": (bool,),
}


def _first(mapping, *names):
    for name in names:
        if name in mapping and mapping[name] not in (None, "", [], {}):
            return mapping[name]
    return None


def resolve_path(base: Path, rel: str) -> Path:
    """Resolve a declared resource path: absolute, next to case.json, then /input."""
    rel = str(rel).strip()
    candidate = Path(rel)
    if candidate.is_absolute():
        return candidate
    for root in (base, Path("/input"), Path(".")):
        path = (root / rel)
        if path.exists():
            return path
    return base / rel


@dataclass
class Case:
    case_id: str
    input_paths: list[Path]
    source_lang: str
    target_lang: str
    glossary_path: Path | None
    output_contract: dict
    requested_formats: list[str]
    warnings: list[str] = field(default_factory=list)
    raw: dict = field(default_factory=dict)


def load_case(case_path: Path | str) -> Case:
    path = Path(case_path)
    data = json.loads(path.read_text(encoding="utf-8"))
    warnings: list[str] = []
    base = path.parent

    case_id = _first(data, "case_id", "caseId", "id")
    if case_id is None:
        case_id = base.name
        warnings.append("case.json has no case_id; fell back to the directory name")
    case_id = str(case_id)

    declared = _first(data, "input_files", "inputs", "files", "materials") or []
    input_paths: list[Path] = []
    for item in declared:
        if isinstance(item, str):
            input_paths.append(resolve_path(base, item))
        elif isinstance(item, dict):
            rel = _first(item, "path", "file", "name", "rel_path")
            if rel:
                input_paths.append(resolve_path(base, str(rel)))
    if not input_paths:
        warnings.append("case.json declares no input files")
    for p in input_paths:
        if not p.exists():
            warnings.append(f"declared input does not exist: {p}")

    source_lang = str(_first(data, "source_lang", "source_language", "src_lang") or "auto")
    target_lang = str(_first(data, "target_lang", "target_language", "target", "language") or DEFAULT_TARGET)

    glossary = _first(data, "glossary", "glossary_path", "terms", "terminology")
    glossary_path = resolve_path(base, glossary) if isinstance(glossary, str) else None
    if isinstance(glossary, dict):  # inline table
        inline = base / "inline_glossary.tsv"
        inline.write_text(
            "\n".join(f"{k}\t{v}\t" for k, v in glossary.items()) + "\n", encoding="utf-8"
        )
        glossary_path = inline
    if glossary_path and not glossary_path.exists():
        warnings.append(f"declared glossary does not exist: {glossary_path}")

    contract = _first(data, "output_contract", "contract", "outputs")
    if not isinstance(contract, dict):
        contract = {}
        warnings.append("output_contract is missing or not an object")

    formats = _first(data, "formats", "requested_formats", "output_formats") or []
    if isinstance(formats, str):
        formats = [formats]

    return Case(
        case_id=case_id,
        input_paths=input_paths,
        source_lang=source_lang,
        target_lang=target_lang,
        glossary_path=glossary_path,
        output_contract=contract,
        requested_formats=[str(f) for f in formats],
        warnings=warnings,
        raw=data,
    )


def validate_result(result: dict, contract: dict) -> list[str]:
    """Return contract violations: missing keys and obvious type mismatches."""
    errors: list[str] = []

    def walk(prefix: str, spec, value) -> None:
        if isinstance(spec, dict):
            if not isinstance(value, dict):
                errors.append(f"{prefix}: expected object")
                return
            for key, sub in spec.items():
                if key not in value:
                    errors.append(f"{prefix}.{key}: missing")
                else:
                    walk(f"{prefix}.{key}", sub, value[key])
            return
        if isinstance(spec, list):
            if not isinstance(value, list):
                errors.append(f"{prefix}: expected array")
            return
        if isinstance(spec, str):
            expected = _TYPE_ALIASES.get(spec.strip().lower())
            if expected and not isinstance(value, expected):
                errors.append(f"{prefix}: expected {spec}")

    if not contract:
        return errors
    walk("result", contract, result)
    return errors


if __name__ == "__main__":
    import sys

    case = load_case(sys.argv[1])
    print(json.dumps({
        "case_id": case.case_id,
        "inputs": [str(p) for p in case.input_paths],
        "source_lang": case.source_lang,
        "target_lang": case.target_lang,
        "glossary": str(case.glossary_path) if case.glossary_path else None,
        "contract_keys": list(case.output_contract),
        "formats": case.requested_formats,
        "warnings": case.warnings,
    }, ensure_ascii=False, indent=2))
