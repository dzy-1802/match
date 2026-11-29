---
name: bilingual-paper-translation
description: Translate a scientific paper, section or paragraph range into a paragraph-aligned bilingual draft while locking terminology, preserving numbers, units, formulas and citation markers, and emitting per-segment evidence plus result.json. Use for 文献翻译, paper translation, bilingual alignment, terminology consistency, or long-document translation where a dropped paragraph or a changed number invalidates the result.
---

# Bilingual paper translation

## What this skill guarantees

Four properties are checked by scripts, not by reading the translation:

1. **术语稳** — a locked glossary is enforced after translation; wrong or missing renderings are reported.
2. **段落全** — every source block has a stable id (`p<page>-<block>`); missing or extra translations are errors.
3. **关系准** — numbers, units, formulas, citation markers and figure references are masked before translation and audited after; a dropped or duplicated `{{Nn}}` fails the check.
4. **可核验** — `bilingual.md` pairs every id with its source page and block, and `evidence.json` lists what was checked.

## Read the case first

Read `/input/case.json` and `task.md` when the case ships one. Record `case_id`, `target_lang`, `source_lang`, `glossary`, `output_contract`, requested formats, and any stated page/paragraph range. Never assume the direction is EN→ZH.

Work under `/app/work`, write deliverables to `/app/output`. Budget: **64 model requests, 900 s, 16384 tokens per response**. Script runs are free; only translation/repair requests count.

## Pipeline

Run from the skill root (`/skills/weekly-skill` in evaluation), substituting the environment's
Python if it is `python` rather than `python3`:

```bash
python3 scripts/prepare.py --case /input/case.json --work /app/work/prep
python3 scripts/verify.py  --work /app/work/prep --target <target_lang>
python3 scripts/finish.py  --case /input/case.json --work /app/work/prep --out /app/output
```

### 0. Preflight

`prepare.py` prints segment counts, translatable blocks, placeholder count and warnings. Stop and report honestly when:

- it exits non-zero because no text layer was found — try the image OCR tool, then translate the OCR text; record the extractor used;
- `manifest.json` warnings name a missing or unreadable input.

### 1. Segment and mask (deterministic)

`prepare.py` extracts every declared input into `segments.json` (with several inputs the
ids are prefixed `f1-`, `f2-`), and writes `masked.json` (the only text you may translate),
`tokens.json`, `copy.json`, `glossary.tsv` and `manifest.json`.

- `kind` ∈ `heading|para|caption|table` → translate.
- `kind` ∈ `formula|ref` → copy verbatim into `translations.json` (listed in `copy.json`; the text itself is in `segments.json`).
  `verify.py` reports `copy_mismatch` if such a block is altered.
- Cross-page or cross-column blocks stay separate blocks; never merge them to make the text flow.
- If a PDF has no text layer, `prepare.py` first retries with page rasterization + tesseract;
  only when that also fails does it exit with the OCR hint.

### 2. Lock terminology

If the case supplies a glossary, it is already copied to `work/glossary.tsv`. Otherwise run

```bash
python3 scripts/glossary.py suggest work/segments.json 30
```

and turn the terms you accept into `source<TAB>target[|alias]` rows (keep acronyms untranslated
unless the case says otherwise). Once translation starts, adding a term is allowed only for a
newly seen term, and it must be appended, never renamed.

### 3. Translate in batches

Read `masked.json` only. Translate **4–6 blocks per request** (a final short batch is fine), one response per batch:

- keep every `{{Nn}}` exactly once, character for character, in the position the sentence needs;
- one block in → exactly one block out, same `sid`, no merging, no splitting, no summarising;
- keep citation markers, figure references and formula bodies as sentinels; do not "improve" them;
- apply the glossary entries that `python3 scripts/glossary.py inject --work /app/work/prep --sid <sid>` lists for that block;
- use the previous block's last sentence as context, not as text to repeat.

Write results incrementally into `work/translations.json` (a partial file is better than a lost batch). Record each request and check the budget before a batch:

```bash
python3 scripts/budget.py record /app/work/budget.jsonl translation-batch 4000
python3 scripts/budget.py guard /app/work/budget.jsonl 8   # exit 3 means: stop translating new blocks
```

### 4. Verify, then repair only what failed

`verify.py` exits 2 when any error exists. Read `work/report.json`, then re-translate **only the sids named in `issues`** (at most two repair rounds and ≤15 requests):

| issue code | meaning | repair |
|---|---|---|
| `missing_seg` / `extra_seg` | coverage broken | translate / delete that sid |
| `placeholder_missing` / `placeholder_dup` | a number, formula or citation was lost | retranslate that block, keep `{{Nn}}` verbatim |
| `term_missing` | locked term absent from the translation | insert the locked alias |
| `placeholder_order` (warn) | sentinels kept but reordered | check units/direction manually; reorder if semantics changed |
| `term_variant` (warn) | a near-miss variant of a locked term | replace with the alias, or justify in `notes` |
| `copy_mismatch` | a formula/fragment block was altered | restore the source text verbatim |
| `lang_mix` (warn) | block is not in the target language | check names/URLs; leave proper nouns |

Re-run `verify.py` until no error remains or the budget guard stops you.

### 5. Build deliverables

`finish.py` restores the protected text, writes `bilingual.md`, `translation.md`, `glossary.tsv`, `evidence.json` and `result.json`, generates `translation.docx` when the case requests Word, and validates `result.json` against `output_contract`. Any contract violation is printed and written to `contract_violations.json` — do not claim success while that file exists. A contract key that cannot be mapped is listed in `unfilled_contract_fields`; fill it by hand rather than inventing a value.

### 6. Self-check before finishing

- Reopen `/app/output/bilingual.md`; pick three ids, compare source and translation against the original file, including one page boundary.
- Confirm `result.json` keeps `case_id` and every `output_contract` key, and that `status` is `ok`, `partial` or `failed` honestly.
- If partial: write `/app/work/prep/notes.json` (a JSON list of strings) naming the untranslated ids and why, then rerun `finish.py`; it copies these notes into `result.json`.

## Failure handling

| situation | detection | action |
|---|---|---|
| scanned PDF, no text layer | `prepare.py` retries with rasterize+tesseract, then raises `ExtractionError` naming tried extractors | if OCR failed, run the image OCR tool yourself, pass the OCR text as input, mark the source in `notes` |
| formula or table rendered as image | block text is empty / only a caption remains | translate the caption, flag the missing body in `limits` |
| glossary term appears only in a later section | `term_missing` | append the term to `glossary.tsv` only if new; otherwise repair the block |
| budget nearly exhausted | `budget.py remaining` < 8 | stop translating new blocks, write a `partial` result with untranslated ids |
| target language mismatched with the case | `verify.py` reads `manifest.json`; pass `--target` only to override | keep the case's direction, do not silently switch |
| requested format cannot be produced | `result.json` `status=partial` + `limits` contains `docx_unavailable` | report the reason from `notes`; never leave a file name pointing at a missing artifact |

## Why this is different from "translate paragraph by paragraph"

- **Protection before generation, audit after**: a plain prompt cannot prove that `4.34 kg/cord` survived, that `[12]` stayed `[12]`, or that `10,000` did not become `一万`. Masking makes each of those a pass/fail check.
- **Glossary enforcement, not suggestion**: the table is checked against the output, including near-variant CJK forms such as 干态组 vs 干燥组.
- **Repair budget goes to failures**: only flagged sids are retranslated, so the 64-request budget buys coverage instead of rewrites.

## Files

| path | why it is here |
|---|---|
| `scripts/prepare.py` | extract every input, mask sentinels, copy the glossary |
| `scripts/extract.py` | PDF/DOCX/MD extraction, de-hyphenation, ligature cleanup, OCR fallback |
| `scripts/protect.py` | sentinel mask / restore / audit |
| `scripts/glossary.py` | table load, lint, suggest, per-block inject |
| `scripts/verify.py` | coverage, copy fidelity, sentinel order, terms, language |
| `scripts/build.py` | bilingual text, evidence, result.json, optional docx |
| `scripts/finish.py` | end-to-end assembly and contract validation |
| `scripts/case_io.py` | case.json parsing, path resolution, contract validation |
| `scripts/budget.py` | 64-request ledger and guard |
| `examples/case_example.md` | minimal input, call and output example (marked as an example) |
| `docs/validation.md` | local test record; explicitly not a platform score |

## Limits (state them, do not hide them)

- Two-column reading order is heuristic; blocks from figures may appear as fragments and are copied, not translated. A block that is only a page number or a stray glyph stays a copied fragment.
- A citation sentinel may include its closing parenthesis (e.g. `{{N6}}` = `Liu et al., 2021)`); do not add a second closing bracket around it. `placeholder_dup` is the signal.
- Units and magnitudes inside sentinels stay in the source form (`3 times`, `175B`); translating the unit would break the audit. Say so in `notes` when it hurts readability.
- Near-variant detection applies to CJK targets only; for other targets only exact term presence is enforced (case-insensitive, English inflection tolerated).
- No network verification of DOIs or external bibliography data.
