# 本地验证记录（开发证据，不是正式评测成绩）

日期：2026-11-29。环境：Windows / Python 3.12.14。**本机没有任何 TeX 发行版**，这是本文必须说明的限制。

## 1. 单元与集成测试

```bash
python -m unittest discover -s tests
```

结果：**9 tests OK**（2026-11-29 实测）。覆盖：

- 日志解析：`! Undefined control sequence` 带行号、`File ... not found`、未定义引用/文献、`Overfull \hbox` 宽度、`multiply defined`、rerun 提示、干净日志；
- 编译编排（**受控桩引擎**）：引擎发现与回退顺序（tectonic → latexmk → pdflatex）、`pdflatex` 路径的多遍执行、PDF 发现、页数提取、无引擎时的可操作报错；
- 端到端（fixture 产物）：`prep → verify → finish`，契约键齐全、PDF/源码/日志落盘；
- 校验器：未定义引用与未定义文献都会阻塞 `ok`。

## 2. 真实编译的尝试与结论（如实记录）

- 本机未安装 TeX Live / MiKTeX / TinyTeX；`pdflatex`、`latexmk`、`xelatex`、`lualatex` 均不存在。
- 尝试下载 tectonic 0.15.0：二进制可执行 `--version`，但任何编译（含 `-C` 纯缓存模式）都返回
  `error: 拒绝访问 (os error 5)`，在项目目录、工作区目录、重定向缓存目录下均复现，判定为当前执行环境的限制，不是 TeX 工程问题。
- 因此**本机没有产生任何真实编译的 PDF**，本文不声称编译已通过。编译路径以受控桩引擎验证编排逻辑，日志解析以真实格式的 fixture 验证。
- 评测镜像声明提供 `latex-compiler` 资源；技能在运行时会自行发现 `tectonic/latexmk/pdflatex`，找不到时如实报错而不伪造 PDF。

## 3. 本地样例工程

`local/cases/caseA/` 提供一个故意有问题的工程：未定义引用 `sec:missing`、不存在的文献 key、超宽行、合法公式与 `\label`。
`prep.py` 能在该工程上正确识别主文件、引擎（magic comment）、模板必需项与基线哈希。该工程未在本机完成编译。

## 4. 尚未验证 / 明确不做

- 未在真实 TeX 发行版上跑通编译闭环（见第 2 节），这是本作品最大的未验证项。
- 未在平台 3 个固定案例上运行（案例由评测端提供）。
- 日志解析覆盖 pdfTeX/XeTeX/LuaTeX/tectonic 的常见行，不覆盖引擎特有警告。
- 缺宏包/字体时只报告并降级为 partial，不在运行时安装。
- 未取得 GitHub 公开仓库，附加 5 分项不提交。
