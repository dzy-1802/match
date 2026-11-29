---
name: grounded-intro-writing
description: Draft an introduction and related-work section where every claim is bound to a real bibliography key, strong claims (first / no prior work / 首次 / 尚无) must declare their basis, the gap must be derived from at least two cited works, and contributions must point at real figure/table/result anchors. Use for 引言写作, 相关工作整理, 研究空白推导, 贡献表述, or citation-grounded literature writing.
---

# Grounded introduction and related work

## What this skill guarantees

1. **立得住 / 说得实** — every citation resolves to the supplied library; a strong claim cannot appear without a declared basis and its scope.
2. **分得清** — related work is grouped by comparison dimension, at least two works per group, each with the work's claim and its limitation.
3. **推导得出** — the gap lists the cited works it is derived from (≥2), all of which are cited in the text, plus the reasoning.
4. **对得上** — every contribution points at a real artifact id (figure/table/result found in the materials), and every number in the draft exists in the materials.

## Read the case first

Read `/input/case.json` and `task.md` when present. `prep.py` tells you the manuscript/results files, the bibliography size, the artifact ids and the required sections/citations. If the library is empty, say so and stop: a citation-grounded draft without a library would be invented.

Work under `/app/work`, deliver to `/app/output`. Budget: **64 model requests, 900 s, 16384 tokens per response**. Keep one line per model request in `WORK/budget.jsonl`:

```bash
python3 scripts/budget.py record WORK/budget.jsonl intro-batch 4000
python3 scripts/budget.py guard WORK/budget.jsonl 8
```

## Pipeline

```bash
python3 scripts/prep.py   --case /input/case.json --work /app/work/prep
python3 scripts/verify.py --work /app/work/prep
python3 scripts/finish.py --case /input/case.json --work /app/work/prep --out /app/output
```

### 0. Preflight

`prep.py` writes `WORK/library.json` (citation key → metadata), `WORK/artifacts.json` (labels, figure/table ids, `res:` ids), `WORK/sources.json` (the material text) and `WORK/inventory.json` (required sections and citations). Read them before writing.

### 1. Plan before writing

- Choose the comparison dimensions for related work (problem setting, method family, data/evaluation). Two works per dimension is the minimum.
- For each group, read the cited work's actual claim and limitation in the materials; do not paraphrase a title into a finding.
- Derive the gap only from limitations that the cited works actually have; list the keys.

### 2. Write `WORK/intro.json`

```json
{
  "sections": [
    {"id": "background", "paragraphs": [
      {"text": "…", "citations": ["key1"], "basis": null}]},
    {"id": "related_work", "paragraphs": []},
    {"id": "gap", "paragraphs": [
      {"text": "…", "citations": ["key1", "key2"]}]},
    {"id": "contributions", "paragraphs": []}
  ],
  "related_work": {"groups": [
    {"dimension": "method family", "works": [
      {"key": "key1", "claim": "…", "limitation": "…"},
      {"key": "key2", "claim": "…", "limitation": "…"}]}]},
  "gap": {"text": "…", "derived_from": ["key1", "key2"],
          "reasoning": "…", "basis": null, "basis_detail": ""},
  "contributions": [
    {"text": "…", "evidence": ["fig:1"]}]
}
```

Rules:

- citations must be keys from `library.json`; never invent a key or a reference. BibTeX keys may contain `/` and `+`.
- background, related-work paragraphs and gap paragraphs need at least one citation each; related-work groups additionally need two works per dimension.
- `sections.related_work.paragraphs` is rendered and checked like background paragraphs; the grouped comparison still goes in `related_work.groups`.
- any strong claim (`first study/work`, `for the first time`, `novel`, `no prior work`, `首次提出/报道/实现`, `尚无研究/报道`, `填补空白`…) needs `basis` and a `basis_detail` of at least 10 characters describing the scope you actually checked. Ordinary phrases are not claims: `first column`, `first-order`, `first run`, `空白对照` and `尚无显著差异` pass untouched. A paragraph under `gap` may inherit `basis` from the `gap` object.
- numbers in any text must exist in `sources.json`; do not round, convert or add statistics.
- contribution evidence must be an id from `artifacts.json`: `fig:1`, `tab:2`, `res:yield`, or `1` / `Figure 1` / `图 1` when the index contains `fig:1`.
- cover `inventory.required_citations`; every listed key must appear somewhere in the draft.

### 3. Verify, then repair only the named items

`verify.py` exits 2 on errors; read `WORK/report.json`:

| issue | fix |
|---|---|
| `unknown_citation` / `invalid_citation_key` | use a key that exists in the library |
| `missing_citation` | add the supporting citation to that paragraph |
| `strong_claim_without_basis` / `_detail` | add the basis and what you checked |
| `group_too_small` / `group_without_dimension` | add the second work or name the dimension |
| `empty_claim` / `empty_limitation` | state what the work does and where it stops |
| `gap_source_not_cited` | cite the work in the text, or drop it from `derived_from` |
| `contribution_without_evidence` / `unknown_artifact` | point at a real id from `artifacts.json` |
| `fabricated_number` | remove the number or take it from the materials |
| `section_structure` | keep the required section ids and order |
| `required_citation_missing` | cite the required key |

Repair only the flagged items; do not rewrite accepted paragraphs.

### 4. Build deliverables

`finish.py` renders `intro.md`, `related_work.md`, `references.json` (only cited entries, with metadata), `evidence.json` (claims, citations, basis, groups, gap, contributions) and `result.json`. Section headings follow the case language (English target → English headings). `status` is `ok` only when verification passed.

### 5. Self-check

- Open `intro.md`: the four sections connect (background → related work → gap → contributions), no citation appears without its work in `references.json`.
- Check one strong claim: can a reader see the basis and its scope?
- Check one contribution against the figure/table it cites.
- If partial: write `WORK/notes.json` (a JSON list) with what is missing, then rerun `finish.py`.

## Failure handling

| situation | detection | action |
|---|---|---|
| empty library | `prep.py` reports size 0 | stop and report; do not invent references |
| no manuscript/results | inventory sources empty | draft only what the materials support, mark the rest `partial` |
| citation key missing from library | `unknown_citation` | use a supplied key; never fabricate metadata |
| material lacks the claimed limitation | `empty_limitation` or manual check | write what is supported, or mark the gap as author judgement |
| language/format mismatch | case language differs | write in the case language; keep citation keys unchanged |
| required section missing | `section_structure` | restore the required order and ids |

## Files

| path | why it is here |
|---|---|
| `scripts/prep.py` | sources, library, artifact index, inventory |
| `scripts/library.py` | .bib/.json parsing, metadata, artifact scan |
| `scripts/extract.py` | PDF/markdown/docx text extraction |
| `scripts/verify.py` | citation, strong-claim, gap, contribution, number checks |
| `scripts/build.py` | intro.md, related_work.md, references, evidence, result.json |
| `scripts/finish.py` | assembly and contract validation |
| `scripts/case_io.py` | case.json parsing, path resolution, contract validation |
| `scripts/budget.py` | 64-request ledger and guard |
| `examples/case_example.md` | minimal input, call and output example (marked as an example) |
| `docs/validation.md` | local test record; explicitly not a platform score |

## Why this is not “ask a model to write an introduction”

- **Citation binding**: a claim cannot cite a key that is not in the supplied library, and the key's metadata is carried into `references.json`.
- **Strong-claim gate**: “first / no prior work” is treated as a claim requiring a stated basis and scope, not as stylistic emphasis.
- **Gap derivation**: the gap lists the works it comes from, and those works must be cited in the text.
- **Contribution mapping**: each contribution points at a real figure/table/result id found by scanning the materials.

## Limits

- The library supplies metadata; this skill does not verify a work's conclusions against its full text unless the case provides it.
- Strong-claim detection uses a fixed lexicon; a paraphrase outside it is not gated.
- Number checking is value-based against the provided materials; it cannot tell whether a number is used in the right context.
- No external search, DOI resolution or journal-format rendering is performed.
