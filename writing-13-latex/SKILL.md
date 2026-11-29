---
name: latex-build-guard
description: Edit a LaTeX project under a fixed template, compile it with the available engine, classify the log into file/line/root cause, loop until the build stops producing errors, and deliver the editable sources, PDF, log and a reproducible build record. Use for LaTeX 写作与编译, template migration, compile-error repair, undefined references/citations, overfull boxes, or any task where the deliverable must compile rather than merely read well.
---

# LaTeX build guard

## What this skill guarantees

1. **编译得通** — the delivered sources are compiled by a real engine; the log is parsed into categories with line numbers, not left as a wall of text.
2. **改得对** — `\cite`/`\ref`/`\label`, numbers, units, equations and table values survive the edit; the verification step fails on undefined references or citations.
3. **交得可用** — the deliverable is an editable project plus the compiled PDF and the build log, not a screenshot or a fragment.
4. **复现得了** — the engine, exact command, pass count, log hash and page count are recorded in `compile-report.json`.

## Read the case first

Read `/input/case.json` and `task.md` when present. Record `case_id`, the main `.tex`, the engine if the case pins one, the required template markers, the requested output files and `output_contract`. Never guess the main file: `prep.py` detects it.

Work under `/app/work`, deliver to `/app/output`. Budget: **64 model requests, 900 s, 16384 tokens per response**. Compiling and script runs are free; only editing/repair calls count.

## Pipeline

Run from the skill root (`/skills/weekly-skill`), substituting the environment's Python if needed:

```bash
python3 scripts/prep.py    --case /input/case.json --work /app/work/prep
python3 scripts/compile.py --project /app/work/prep/project --main <main.tex> \
                           --engine auto --report /app/work/prep/compile-report.json
python3 scripts/verify.py  --work /app/work/prep
python3 scripts/finish.py  --case /input/case.json --work /app/work/prep --out /app/output
```

### 0. Preflight

`prep.py` copies the project to `WORK/project`, finds the main file, records hashes of `.cls/.sty/.bst` files and of every file at baseline, and prints the inventory. If it reports no main file or no input, stop and say so.

### 1. Edit the sources

- Keep the edit minimal and local: fix the error, complete the required section, adapt to the template; do not rewrite working text.
- **Never edit `.cls`, `.sty` or `.bst` files.** They are the template; `verify.py` compares their hashes and fails if they changed.
- Preserve labels, citation keys, numbers, units, equation contents and table values unless the task explicitly asks for a change. If a number must change, change it at its source and say why.
- New `\ref`/`\cite` needs a matching `\label`/bibliography entry in the same edit round.

### 2. Compile and read the log

`compile.py` tries `tectonic`, then `latexmk`, then `pdflatex` (+`bibtex`), writes `compile-report.json`, and exits 2 when the build is not clean. It reports:

| field | meaning |
|---|---|
| `engine`, `command`, `passes` | what actually ran, for reproduction |
| `diagnostics.errors` | `! …` messages with `l.<line>` and the offending line |
| `diagnostics.undefined_refs` / `undefined_cites` | unresolved keys; these count as errors |
| `diagnostics.missing_files` | missing `.sty`/class/input files |
| `diagnostics.overfull` | boxes wider than 30pt are warnings |
| `pdf_path`, `pdf_bytes`, `pages` | the actual artifact |

### 3. Repair by category, then recompile

| symptom | usual root cause | fix |
|---|---|---|
| `! Undefined control sequence` at `l.N` | command from a package not loaded, or a typo | load the package in the preamble or correct the macro |
| `! LaTeX Error: File 'x.sty' not found` | missing package/class | use an available alternative, or install it in the image; do not fake the file |
| `Reference 'x' undefined` after 2 passes | missing `\label`, typo in key, or `.aux` not re-read | add/fix the label, recompile twice |
| `Citation 'x' undefined` | key not in `.bib`, wrong `\bibliography` path, or bibtex not run | fix the key/path, rerun with `--pass bibtex_first` when using tectonic |
| `Overfull \hbox` > 30pt | long word/table/equation | add `\-`, `\sloppy` locally, resize a column; do not shrink the whole page |
| `Label 'x' multiply defined` | duplicate `\label` | keep one, point the other `\ref` at it |
| fatal font/encoding error | engine/font mismatch | switch `pdflatex` → `xelatex` only when the template requires it, and record the change |

Loop: edit → compile → verify, at most two repair rounds; each round must be recorded.

### 4. Verify

`verify.py` exits 2 on any error. It checks: compile exit code and diagnostics, PDF existence and size, page count, required template markers, and that the template `.cls/.sty` files are untouched. Read `WORK/verify-report.json`.

### 5. Build deliverables

`finish.py` copies the project sources (excluding aux/log/build files), the PDF, `compile-report.json` and a trimmed `build.log`, records which files changed relative to the baseline, and writes `result.json` against the contract. `status` is `ok` only when the build verified clean.

### 6. Self-check

- Open the PDF and check page count and the page that the task targets.
- Confirm `result.json` has every contract key and `case_id`.
- Confirm `changed_files` contains only files you intended to edit.
- If partial: write `WORK/notes_list.json` (a JSON list) with what remains, then rerun `finish.py`.

## Failure handling

| situation | detection | action |
|---|---|---|
| no TeX engine in the image | `compile.py` says `no LaTeX engine found` | report it; do not fabricate a PDF; deliver sources + honest status |
| compile timeout | `exit_code 124` | reduce to one pass, then report the timeout |
| missing class/package | `missing_files` | search the image for an equivalent; if none, mark `partial` and name the missing file |
| template class must change | `template_file_modified` | revert the change and achieve the fix from the preamble instead |
| two-column/absolute path issues | wrong file found by engine | pass the main file explicitly and keep paths relative |
| bibliography never converges | undefined citations after 2 passes | run the bibtex pass explicitly, then recompile twice |

## Files

| path | why it is here |
|---|---|
| `scripts/prep.py` | copy project, detect main/engine, baseline and template hashes |
| `scripts/compile.py` | run tectonic/latexmk/pdflatex, write the build report |
| `scripts/latexparse.py` | classify log errors, undefined refs/cites, overfull, missing files |
| `scripts/verify.py` | PDF, diagnostics, required markers, template guard |
| `scripts/build.py` | source tree, PDF, log, change record, result.json |
| `scripts/finish.py` | assembly and contract validation |
| `scripts/case_io.py` | case.json parsing, path resolution, contract validation |
| `scripts/budget.py` | 64-request ledger and guard |
| `examples/case_example.md` | minimal input, call and output example (marked as an example) |
| `docs/validation.md` | local test record; explicitly not a platform score |

## Why this is not “run pdflatex until it stops complaining”

- **Category-first diagnosis**: the log is parsed into errors, undefined refs/cites, missing files and overfull boxes, each with a line number, so the agent fixes the root cause instead of the first symptom.
- **Template hash guard**: the class/style files are frozen; a passing build produced by editing the template is rejected.
- **Reproduction record**: engine, command, passes, log hash and page count are part of the deliverable.
- **Change scope record**: `changed_files` is computed from hashes, not from the agent's memory.

## Limits

- The skill needs a TeX distribution; without one it reports the failure instead of faking a PDF.
- Log formats differ slightly between engines; the parser covers pdfTeX/XeTeX/LuaTeX/tectonic common lines, not engine-specific warnings.
- Very large projects may exceed the 900-second budget for multiple passes; the skill reduces passes and reports the limit.
- Fonts and classes missing from the image are not installed by this skill.
