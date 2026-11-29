# 最小调用示例（示例数据，不是正式案例答案）

Illustrative only. The output is marked as an example and is not a submission
for a fixed case.

## Example input

`example.md`:

```markdown
# Results

The yield was 4.34 kg/cord at 120 °C. The dry group did not change.

# Limitations

Only one batch was tested.
```

`example_case.json`:

```json
{
  "case_id": "example-notes-001",
  "input_files": ["example.md"],
  "fields": ["findings", "limitations"],
  "output_contract": {"notes": "string", "evidence": "array", "gaps": "array", "status": "string"}
}
```

## Example call

```bash
python3 scripts/prepare.py --case example_case.json --work work/example
python3 scripts/verify.py  --work work/example
python3 scripts/finish.py  --case example_case.json --work work/example --out out/example
```

## Expected shape (example output, abbreviated)

`work/example/notes.json`:

```json
{
  "summary": "One batch experiment on drying.",
  "sections": [
    {"id": "s1", "title": "Results", "summary": "Yield and group comparison.",
     "anchors": [{"page": 1, "section": "s1", "quote": "The yield was 4.34 kg/cord at 120 °C."}]},
    {"id": "s2", "title": "Limitations", "summary": "Single batch only.",
     "anchors": [{"page": 1, "section": "s2", "quote": "Only one batch was tested."}]}
  ],
  "fields": {
    "findings": [{"text": "Yield was 4.34 kg/cord at 120 °C.", "claim": "reported",
                  "anchors": [{"page": 1, "section": "s1", "quote": "The yield was 4.34 kg/cord at 120 °C."}]}],
    "limitations": [{"text": "Only one batch was tested.", "claim": "reported",
                     "anchors": [{"page": 1, "section": "s2", "quote": "Only one batch was tested."}]}]
  },
  "gaps": [],
  "uncertainty": []
}
```

`out/example/result.json` (example):

```json
{
  "case_id": "example-notes-001",
  "status": "ok",
  "notes": "notes.md",
  "evidence": [{"field": "findings", "text": "Yield was 4.34 kg/cord at 120 °C.",
                "claim": "reported", "page": 1, "section": "s1",
                "quote": "The yield was 4.34 kg/cord at 120 °C."}],
  "gaps": [],
  "checks": {"sections": 2, "sections_noted": 2, "fields_covered": 2, "items": 2}
}
```

The quote `4.34 kg/cord` supports the number in the note; a note saying
`5.00 kg/cord` would fail `fabricated_number`.
