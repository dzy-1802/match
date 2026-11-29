# 最小调用示例（示例数据，不是正式案例答案）

This file is an example of the input shape and the expected output shape. The
scientific text below is illustrative, not a real case, and the output is marked
as an example.

## Example input

`example.md`:

```markdown
# Drying study

The catalyst was dried at 120 °C for 2 h. Yield reached 85 % after 3 cycles [4].

The dry group did not change, whereas the wet group gained 12.5 mg/L in 48 h.
```

`example_glossary.tsv`:

```text
catalyst	催化剂
yield	产率
dry group	干态组
wet group	湿态组
```

`example_case.json`:

```json
{
  "case_id": "example-001",
  "input_files": ["example.md"],
  "source_lang": "en",
  "target_lang": "zh",
  "glossary": "example_glossary.tsv",
  "output_contract": {"translation_md": "string", "bilingual_md": "string", "evidence": "array", "status": "string"}
}
```

## Example call

```bash
python3 scripts/prepare.py --case example_case.json --work work/example
python3 scripts/verify.py  --work work/example --target zh
python3 scripts/finish.py  --case example_case.json --work work/example --out out/example
```

## Expected shape (example output, abbreviated)

`work/example/masked.json` contains the numbers as sentinels:

```json
{
  "p1-002": "The catalyst was dried at {{N1}} for {{N2}}. Yield reached {{N3}} after {{N4}} [4].",
  "p1-003": "The dry group did not change, whereas the wet group gained {{N5}} in {{N6}}."
}
```

`out/example/bilingual.md` pairs each id, page and source block:

```markdown
## p1-002 · page 1 · para

**原文 / Source**

The catalyst was dried at 120 °C for 2 h. Yield reached 85 % after 3 cycles [4].

**译文 / Translation**

催化剂在 120 °C 下干燥 2 h。经过 3 个循环后，产率达到 85 % [4]。
```

`bilingual.md` carries the restored text; the `{{Nn}}` sentinels exist only in
`work/masked.json` and in the intermediate checks. The example does not claim any
score, and it is not a submission for a fixed case.

`out/example/result.json` (example):

```json
{
  "case_id": "example-001",
  "status": "ok",
  "translation_md": "translation.md",
  "bilingual_md": "bilingual.md",
  "evidence": [{"sid": "p1-002", "page": 1, "kind": "para", "artifact": "evidence.json"}],
  "checks": {"segments": 3, "translated": 3, "placeholders": 6, "errors": 0}
}
```

The real numbers are restored in `bilingual.md`, so `120 °C`, `85 %` and
`12.5 mg/L` remain exactly as in the source.
