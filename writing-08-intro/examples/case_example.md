# 最小调用示例（示例数据，不是正式案例答案）

Illustrative only; the output is marked as an example and is not a submission
for a fixed case.

## Example input

`manuscript.md`:

```markdown
Samples were dried at 120 C. Figure 1 reports a yield of 4.34 kg/cord. Scale-up was not tested.
```

`refs.bib`:

```bibtex
@article{li2019, author = {Li, Ming}, title = {Dry routes}, year = {2019}}
@article{wang2021, author = {Wang, Hua}, title = {Bench scale}, year = {2021}}
@article{chen2020, author = {Chen, Yu}, title = {Pilot scale}, year = {2020}}
```

`example_case.json`:

```json
{
  "case_id": "example-intro-001",
  "input_files": ["manuscript.md", "refs.bib"],
  "required_sections": ["background", "related_work", "gap", "contributions"],
  "required_citations": ["wang2021"],
  "output_contract": {"intro": "string", "references": "array", "evidence": "object", "status": "string"}
}
```

## Example call

```bash
python3 scripts/prep.py   --case example_case.json --work work/example
python3 scripts/verify.py --work work/example
python3 scripts/finish.py --case example_case.json --work work/example --out out/example
```

## Expected shape (example output, abbreviated)

`work/example/intro.json`:

```json
{
  "sections": [
    {"id": "background", "paragraphs": [
      {"text": "Catalyst drying determines the achievable yield.", "citations": ["li2019"]}]},
    {"id": "related_work", "paragraphs": []},
    {"id": "gap", "paragraphs": [
      {"text": "Reported routes stop at bench scale.", "citations": ["wang2021"]}]},
    {"id": "contributions", "paragraphs": []}
  ],
  "related_work": {"groups": [
    {"dimension": "scale", "works": [
      {"key": "li2019", "claim": "dry route at bench scale", "limitation": "no pilot data"},
      {"key": "chen2020", "claim": "pilot reactor", "limitation": "wet route only"}]}]},
  "gap": {"text": "No cited work reports a dry pilot route.", "derived_from": ["li2019", "chen2020"],
          "reasoning": "one is bench-scale, the other is wet-only"},
  "contributions": [{"text": "We report a dry route at 4.34 kg/cord.", "evidence": ["1"]}]
}
```

`out/example/result.json` (example):

```json
{
  "case_id": "example-intro-001",
  "status": "ok",
  "intro": "intro.md",
  "references": [{"key": "li2019", "author": "Li, Ming", "title": "Dry routes", "year": "2019"}],
  "checks": {"paragraphs": 2, "groups": 1, "citations_used": 3, "contributions": 1}
}
```

Every citation resolves to the library, the gap names the works it comes from,
and the contribution points at Figure 1 through artifact id `1`.
