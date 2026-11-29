# 本地验证记录（开发证据，不是正式评测成绩）

日期：2026-11-28。环境：Windows / Python 3.12.14（仅标准库 + PyMuPDF 1.26 用于 PDF 读取）。
本文只记录本机实测，未提交任何正式案例答案，也不声称平台得分。

## 1. 单元与集成测试

```bash
python -m unittest discover -s tests
```

结果：**24 tests, OK**（2026-11-28 22:35 实测）。覆盖：

- case.json 读取、契约校验（缺失键、类型错误）；
- 段落锚点、PDF 页码从 1 起、断行连字符修复、连字（ﬁ/ﬂ）归一化；
- 占位符往返、丢失/重复检测、复合单位（kg/cord）、裸数量（175B、10,000、3 times、2021）；
- 术语表加载、缺失与近形变体检测；
- 覆盖率/占位符/语言校验；
- 双语稿与 result.json 契约保留、partial 状态。

## 2. 真实论文端到端（公开材料）

输入：LoRA 论文 PDF（arXiv:2106.09685v2，26 页，公开预印本），
抽取结果：**617 个文本块**，提取器 `pymupdf`。

为控制本地成本，取第 1–2 页的 12 个块（标题、作者、摘要、引言前几段，共 4387 字符）作为固定输入：

| 指标 | 实测 |
|---|---|
| 段块数 | 12（全部翻译） |
| 受保护占位符 | 26（数字、单位、公式、引用、图表号、arXiv 编号） |
| `verify.py` | 0 errors，2 warnings（作者名单与 arXiv 页眉，属正常保留） |
| 成品 | `bilingual.md` 9700 字符、`translation.md`、`evidence.json`、`result.json`（status=ok） |
| 契约校验 | 0 违例 |

## 3. 与“不加载 Skill”的对照（同一输入、同一段块）

基础对照由同一模型在**不提供**术语表、不做占位符保护、不做校验的条件下翻译同一批 12 个块（`local/baseline/translations_plain.json`）。

| 指标 | 基础（无 Skill） | 本 Skill |
|---|---|---|
| 段落覆盖 | 12/12 | 12/12 |
| 数字/引用丢失或被改写 | **5 处**（10,000→“一万倍”；（Liu et al., 2019）、（Brown et al., 2020）未出现；Section 3 缺失；Figure 1 被写成“图 1”） | **0 处** |
| 术语违规 | **2 处**（inference 未译为“推理”，两段均为“推断”） | **0 处** |
| 术语警告 | 0 | 0 |

测量方法：把成品中的占位符还原后，逐 token 比对原文数字串是否仍存在；术语用与 `verify.py` 相同的 lint 规则。
这只是**本地对照**，不是平台三个固定案例的评分；样本仅 12 段、单一论文，不能外推为总体增益。

## 5. 独立 Agent 实测（可用性验证）

把 Skill 交给两个独立子 Agent，只给路径与“按 SKILL.md 执行”的指令，不给任何口头补充：

| 案例 | 输入 | 结果 | 请求数 | 暴露的问题 |
|---|---|---|---|---|
| caseA（en→zh，PDF 2 页） | 40 段（26 译 +14 照抄），44 占位符 | 40/40 覆盖，0 error，22 warn，契约 6 键齐全 | 5 | `finish` 读取 provenance 形状不一致崩溃；docx 被 PDF 控制字符打断；`term_variant` 跨段误报 16 条 |
| caseB（zh→en，markdown） | 11 段，30 占位符，10 术语 | 11/11 覆盖，0 error，0 warn，契约 0 违例 | 3 | `finish` 同一崩溃；术语 lint 区分大小写逼译者改措辞；中文“图 2”未保护 |

两个 Agent 都靠手工绕过才产出成品，说明当时的版本“不能照文档直接跑通”。据此修复并回归：

- `finish.py` 兼容 list/dict 两种 provenance，并支持 `work/notes.json` 注入说明；
- `extract.normalize_text` 清除 `\x00-\x1f` 控制字符，docx 写出前再清洗一次；
- `glossary.lint` 改为“源段含该术语才检查”，大小写不敏感、容忍英文词形；近形变体只在锁定译名缺失时报告；
- `build` 在请求格式无法产出时把 `status` 降为 `partial`，`limits` 记 `docx_unavailable`；
- `verify` 目标语言默认取 `manifest.json`，新增 `copy_mismatch` 与 `placeholder_order`；
- 中文图表引用（图/表/式）与“倍/次”等量词纳入占位符保护；
- 新测试覆盖上述行为：**38 tests OK**（2026-11-28 23:05 实测）。

## 7. 第二轮独立回归（修复后重跑）

同一批案例交给两个新的独立子 Agent，只给路径和“按 SKILL.md 执行”，不给口头补充：

| 案例 | 结果 | 请求数 | 结论 |
|---|---|---|---|
| caseA（en→zh，PDF 2 页，请求 docx） | 38 段、44 占位符、0 error、6 warn（公式碎片被当段落）、契约 0 违例；**docx 44 KB 真实生成且可打开**，控制字符已清除 | 5 | 无阻塞 |
| caseB（zh→en，markdown） | 11 段、31 占位符、**0 error 0 warn**、契约 0 违例；大小写与 -ed/-ing 词形不再误判 | 2 | 无阻塞 |

两个 Agent 都明确报告“无阻塞、未手改产物、未触发异常回退”。本轮又据此做了三处收尾：

- `extract._kind_for` 把符号占比高或含 ∈/∆/Φ/log/| 等数学特征的块判为 `formula`，公式碎片不再被要求翻译（caseA 的 6 条 lang_mix 来源）；
- `result.json` 增加 `artifacts` 字段，显式给出 docx 等实际产物路径；
- 术语匹配进一步支持 `-y→-ies` 复数与省略连字符（power conversion efficiency → efficiencies，spin-coating → spin coated）。

测试总数：**40 tests OK**（2026-11-28 23:20 实测）。

## 8. 尚未验证 / 明确不做

- 未在平台的 3 个固定案例上运行（案例由评测端提供），本地只构造了 3 个公开/合成案例。
- 扫描件无文字层依赖 tesseract，本机未安装，只验证了“尝试 OCR → 报错 + 提示”的路径。
- 未取得 GitHub 公开仓库，5 分附加项不提交。
