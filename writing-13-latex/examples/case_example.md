# 最小调用示例（示例数据，不是正式案例答案）

Illustrative only. The output below is marked as an example and does not claim a
platform score.

## Example input

`project/paper.tex`:

```latex
% !TEX program = pdflatex
\documentclass{article}
\begin{document}
\section{Introduction}\label{sec:intro}
We report a yield of 4.34\,kg/cord~\cite{known}.
See Section~\ref{sec:missing} for details.
\bibliographystyle{plain}
\bibliography{references}
\end{document}
```

`project/references.bib`:

```bibtex
@article{known, author = {Doe, Jane}, title = {A Known Reference}, year = {2024}}
```

`example_case.json`:

```json
{
  "case_id": "example-latex-001",
  "main": "paper.tex",
  "input_files": ["project"],
  "required": ["\\documentclass", "\\bibliography"],
  "output_contract": {"pdf": "string", "source": "string", "log": "string", "status": "string"}
}
```

## Example call

```bash
python3 scripts/prep.py    --case example_case.json --work work/example
python3 scripts/compile.py --project work/example/project --main paper.tex \
                           --engine auto --report work/example/compile-report.json
python3 scripts/verify.py  --work work/example
python3 scripts/finish.py  --case example_case.json --work work/example --out out/example
```

## Expected shape (example output, abbreviated)

`work/example/compile-report.json` after the first pass of a broken file:

```json
{
  "ok": false,
  "engine": "pdflatex",
  "passes": 3,
  "diagnostics": {
    "errors": [],
    "undefined_refs": ["sec:missing"],
    "undefined_cites": [],
    "overfull": [],
    "missing_files": []
  },
  "pdf_path": "work/example/project/paper.pdf",
  "pages": 1
}
```

The repair is obvious from `undefined_refs`: add `\label{sec:methods}` or point
`\ref` at an existing label, recompile, then `verify.py` exits 0.

`out/example/result.json` (example):

```json
{
  "case_id": "example-latex-001",
  "status": "ok",
  "pdf": "paper.pdf",
  "source": "project/paper.tex",
  "log": "compile-report.json",
  "checks": {"errors": 0, "warnings": 0, "pages": 1, "engine": "pdflatex"}
}
```

This is a shape example: the real deliverable is the compiled project, not the JSON
above.
