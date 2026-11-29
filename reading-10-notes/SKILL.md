---
name: paper-notes-anchored
description: Turn a scientific paper into section-aligned structured notes where every item carries a verbatim quote, page and section, every number must appear inside that quote, and fields the paper does not report are listed as explicit gaps. Use for 文献总结, 结构化笔记, paper cards, literature notes, evidence extraction, or any reading task where a claim without a locatable quote must not be written as fact.
---

# Anchored paper notes

## What this skill guarantees

1. **对得上** — notes are organised by the paper's own sections (`sections.json`), not by a generic summary template.
2. **找得回** — every note item carries an anchor `{page, section, quote}`; the quote must occur verbatim (whitespace-normalised) on that page.
3. **留得住** — the six required fields are either populated or listed in `gaps` with a reason; nothing silently disappears.
4. **不编造** — every number in a note item must appear inside its own quote; a number that the quote does not support fails the check.

## Read the case first

Read `/input/case.json` and `task.md` when present. Record `case_id`, the required `fields`, `output_contract`, requested formats and any stated page range. The paper is the only source of fact.

Work under `/app/work`, deliver to `/app/output`. Budget: **64 model requests, 900 s, 16384 tokens per response**. Scripts are free.

## Pipeline

Run from the skill root (`/skills/weekly-skill`), substituting the environment's Python if needed:

```bash
python3 scripts/prepare.py --case /input/case.json --work /app/work/prep
python3 scripts/verify.py  --work /app/work/prep
python3 scripts/finish.py  --case /input/case.json --work /app/work/prep --out /app/output
```

### 0. Preflight

`prepare.py` prints section, block, page and field counts. If it exits non-zero (no text layer, unreadable file), say so and stop; do not invent content.

### 1. Read the prepared paper

- `WORK/paper.md` — readable copy; each block is prefixed `[p<page>]`, each section starts `## s<n> · title`.
- `WORK/sections.json` — section ids, titles, pages, block ids.
- `WORK/pages.json` — page text used to verify quotes; a quote must come from here, not from memory.
- `WORK/fields.json` — the fields this case requires.

Read the paper before writing any note. Work section by section; a section's summary belongs to that section, not to a global template.

### 2. Write `WORK/notes.json`

```json
{
  "summary": "one paragraph on what the paper does and shows",
  "sections": [
    {"id": "s2", "title": "1 INTRODUCTION", "summary": "…",
     "anchors": [{"page": 1, "section": "s2", "quote": "…verbatim…"}]}
  ],
  "fields": {
    "research_question": [
      {"text": "…", "claim": "reported",
       "anchors": [{"page": 1, "section": "s2", "quote": "…verbatim…"}]}
    ]
  },
  "gaps": [{"field": "limitations", "reason": "the paper does not discuss limitations"}],
  "uncertainty": ["…what a reader should confirm…"]
}
```

Rules:

- `quote` must be copied verbatim from the page (8+ characters); do not paraphrase, translate or repair it.
- `section` must be one of the ids in `sections.json`; cite the section the quote actually comes from.
- `claim` is `reported` (the paper states it), `inferred` (your synthesis across statements) or `uncertain`. `reported` demands a quote that says it.
- Every number in `text` must appear inside that item's own quote(s); section/figure locators such as `§3` or `Fig. 2` are not treated as data. If the paper gives no number, do not add one.
- An item may carry more than one anchor; every anchor is checked, and all of them are rendered in `notes.md` and `result.json`.
- Cover all required fields; when the paper does not report a field, put it in `gaps` with a reason instead of omitting it.
- The budget ledger lives at `WORK/budget.jsonl`; one line per model request is enough, scripts are free:

```bash
python3 scripts/budget.py record WORK/budget.jsonl notes-batch 4000
python3 scripts/budget.py guard WORK/budget.jsonl 8
```
- Give every section a summary; if a section carries no information for the notes, say that in its summary rather than dropping it.

### 3. Verify, then repair only what failed

`verify.py` exits 2 on any error. Read `WORK/report.json`, fix only the named items (≤2 rounds):

| issue | meaning | repair |
|---|---|---|
| `invalid_anchor` | page/section unknown, quote too short, or quote not on that page | re-copy the quote from `pages.json` |
| `invalid_section_anchor` | a section-level anchor has a bad page/section/quote | fix the section anchor the same way |
| `fabricated_number` | a number in the item is not in its quote | drop the number or quote the sentence that contains it |
| `missing_field` | a required field has neither items nor a gap | add items, or add a gap with a reason |
| `field_unknown` | field not in `fields.json` | remove or rename it |
| `invalid_claim` / `no_anchor` | bad claim label or no evidence | fix the label or attach an anchor |
| `section_unknown` | section id not in `sections.json` | use a real id |
| `section_not_noted` (warn) | a section has no note entry | add a summary or explain why |
| `duplicate_item` (warn) | the same note text appears twice | merge and keep one anchor set |

### 4. Build deliverables

`finish.py` writes `notes.md`, `notes.json`, `evidence.json` and `result.json`, then validates the contract. `status` is `ok` only when verify passed and every field is covered or gapped. Unmapped contract keys go to `unfilled_contract_fields`; never fill them with invented values.

### 5. Self-check before finishing

- Reopen `notes.md`: pick three items and confirm the quote is on the cited page of the original.
- Confirm every number you wrote appears in its quote.
- Confirm each gap names a field and gives a reason.
- If partial: write `WORK/notes_list.json` (a JSON list) with the unfinished parts, then rerun `finish.py`.

## Failure handling

| situation | detection | action |
|---|---|---|
| scanned PDF, no text layer | `prepare.py` exits non-zero naming the extractors | OCR the file, pass the OCR text as input, record it in notes |
| no heading detected | `sections.json` has only `s0 (front matter)` | note that section alignment is unavailable, and organise by blocks; say so in `uncertainty` |
| two-column order broken | `paper.md` mixes columns mid-sentence | quote only contiguous text you can see on one page; record the reading-order problem |
| field not reported | `missing_field` after writing | add a gap with the reason, never a placeholder claim |
| paper too long for the budget | `budget.py guard` exits 3 | note the sections actually read, list the rest in `uncertainty`, finish as `partial` |
| figure/table content | only captions are in the text | note the figure by caption and page; do not describe pixels you cannot see |

## Files

| path | why it is here |
|---|---|
| `scripts/prepare.py` | extract, section split, page index, field template |
| `scripts/extract.py` | PDF/DOCX/MD/TEX extraction with page anchors |
| `scripts/verify.py` | anchors, quotes, numbers, field coverage, section coverage |
| `scripts/build.py` | notes.md, evidence, gaps, result.json |
| `scripts/finish.py` | assembly and contract validation |
| `scripts/case_io.py` | case.json parsing, path resolution, contract validation |
| `scripts/budget.py` | 64-request ledger and guard |
| `examples/case_example.md` | minimal input, call and output example (marked as an example) |
| `docs/validation.md` | local test record; explicitly not a platform score |

## Why this is not “summarise the paper”

- **Quote-anchored items**: a claim without a locatable verbatim quote is a failed item, not a stylistic choice.
- **Number-in-quote check**: writing `4.34 kg/cord` when the quote says `4.34 kg/cord` is required; a number the quote does not contain is reported.
- **Gap ledger**: missing fields are deliverables too — the reader can see what the paper did not report.
- **Section alignment**: notes are keyed to the paper's headings, so they can be compared across papers and updated in place.

## Limits

- Quote matching normalises whitespace and case; punctuation differences inside a quote are not forgiven.
- PDF reading order and hyphenation are heuristic; a badly ordered block should be quoted only if it is contiguous on one page.
- Notes cover text and captions; figure contents, raw data files and supplementary material are out of scope unless provided as text.
- No cross-paper synthesis or external database lookups are performed.
