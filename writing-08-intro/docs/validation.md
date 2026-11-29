# 本地验证记录（开发证据，不是正式评测成绩）

日期：2026-11-29。环境：Windows / Python 3.12.14。
本文只记录本机实测，不提交任何正式案例答案，也不声称平台得分。

## 1. 单元与集成测试

```bash
python -m unittest discover -s tests
```

结果：**8 tests OK**（2026-11-29 实测）。覆盖：

- 合法引言通过；
- 引用 key 不在文献库 → `unknown_citation`；
- 强断言无 basis → 报错，补 basis + basis_detail 后通过；
- 贡献 evidence 不存在的 artifact → `unknown_artifact`；
- 分组少于 2 篇 → `group_too_small`；
- gap 的 derived_from 未在正文引用 → `gap_source_not_cited`；
- 数字不在材料里 → `fabricated_number`；
- prep → verify → finish 端到端，契约键齐全。

## 2. 本地案例

| 案例 | 输入 | 特征 |
|---|---|---|
| caseA | 英文稿件 + 6 条 `.bib` | 数据密集、`Figure 1`/`Table 2`、必需引用 2 条 |
| caseB | 中文稿件 + 4 条 `.bib` | `\label{fig:1}`/`\label{tab:2}`、中文强断言、必需引用 2 条 |

## 3. 第一轮独立 Agent 实测

两个只读 SKILL.md 的独立子 Agent 各跑一条链路：

| 案例 | 结果 | 请求 | 结论 |
|---|---|---|---|
| caseA（英文，6 条文献） | 3 段、3 组、6/6 引用、0 error、status ok | 18 | 可跑通；但序数 `first column` 被误判、gap 段落不继承 basis、含 `/` 的 BibTeX key 被拒 |
| caseB（中文，4 条文献） | 3 段、2 组、4/4 引用、0 error、status ok | 26 | 可跑通；但“空白对照/首次运行/尚无显著差异/first-order”被误判为强断言，“图 1”对不上 `fig:1` |

据此修复：

- 强断言收窄为带上下文的形式（`first study/work/…`、`for the first time`、`首次提出/报道/实现…`、`尚无研究/报道…`、`填补空白`），普通序数与“空白对照/尚无显著差异”放行；
- 强断言 basis 可由 gap 对象下传给 gap 段落；`basis_detail` 至少 10 字，避免“x/y”占位；
- BibTeX key 允许 `/` 与 `+`；
- artifact 证据接受 `fig:1`、`tab:2`、裸编号、`图 1`/`表 2`；
- `sections.related_work.paragraphs` 现在既被校验也被渲染，不再“写了不进成稿”；
- gap.text 与 gap.reasoning 中的数字也做材料核对；
- 英文目标案例输出英文小标题，中文案例标题不再退回英文默认值。

测试总数：**15 tests OK**（2026-11-29 实测）。

## 4. 第二轮独立回归（caseB，修复后）

| 指标 | 结果 |
|---|---|
| verify | **0 error / 0 warning**，首次即通过 |
| status / 契约 | `ok`，契约违例 `[]` |
| 误判 | 0；“空白对照/首次运行/尚无显著差异/first-order”均放行 |
| 别名 | `图 1`、`1`、`Figure 1`、`fig:1`、`表 2`、`tab:2` 都能对上 artifacts；`fig:99` 仍报错 |
| gap basis | 段落级无 basis 时继承 gap 对象，去掉 gap.basis 会稳定报错 |
| 语言 | 中文案例标题为“引言与相关工作”，小标题为中文 |

残余限制（与 SKILL.md 的 Limits 一致）：固定强断言词表覆盖不到“首个/首例/未见报道”等变体；`related_work.groups` 的 claim/limitation 与 `gap.reasoning` 的强断言未做门禁；`basis_detail` 只验长度不验内容。

## 5. 尚未验证 / 明确不做

- 未在平台 3 个固定案例上运行（案例由评测端提供）。
- 文献库只提供元数据，不核对被引论文全文的结论；强断言依据由作者声明，脚本只要求声明存在。
- 强断言词表有限；词表外的同义表达不会被拦截。
- 数字校验只做“数值是否出现在材料中”，不判断上下文用法。
- 未做外部检索、DOI 解析或期刊格式排版。
- 未取得 GitHub 公开仓库，附加 5 分项不提交。
