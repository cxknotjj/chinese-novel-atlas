# chunk 的读取/规则/落盘拆进 novel_atlas/chunking，入口只留 CLI

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-13 |
| 所属模块 | scripts |
| 需求来源 | bug.md #76 |

## 1. 原始诉求

> 规则函数本身较内聚，但 `main()` 189 行承担读取、规则选择、写文件与 meta 输出。建议拆 `chunking/readers.py`、`chunking/rules.py`、`chunking/write.py`，`cn2int` 等文本工具改用公共层。

## 2. 目标与边界

**目标**

- `chunking/readers.py`：编码探测、txt/md/epub 解析、行规范化（`load_lines`）。
- `chunking/rules.py`：规则表、打分探测、`identify()`（原 `main` 里的模式选择与楔子合并在内）、`fallback_split`、`parse_range`。
- `chunking/write.py`：`build_chunks` / `write_chapters` / `build_meta` / `save_meta` / `print_report` / `emit_result`。
- 入口只留 argparse 与 `main()` 编排。

**非目标**

- 不改任何切分规则、编号规则、`--min-chars` 语义、输出文案、退出码（含「一章都没写出仍退 0」——那是 bug #48，不在本次）。
- 不搬 `cn2int`：它已在 `novel_atlas/textnum.py`，`chunk.py` 早就从那里取。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| 入口承担四件事 | `chunk.py` 667 行；`main()` 475–667 含读、选模式、编号、写盘、meta、两种输出 | 主流程与 IO 混在一处 |
| 无外部符号依赖 | 全仓库只有 CLI 调用 `chunk.py`，测试跑子进程 | 拆分不需再导出兼容层 |
| 输出可逐字节对比 | 同一份 `src.txt` 出 `chunk-meta.json` 与 `chapters/ch-*.txt` | 用 HEAD 与改动后各跑一次比对 |

## 4. 方案

按上表切分；`identify()` 把「强制模式/自动探测 + 楔子合并」收成一个函数，`build_chunks()` 负责编号与首尾行，`write_chapters()` 只做落盘与丢弃统计。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| 编号逻辑归属 | `write.build_chunks` | 编号是「产物形状」，与规则识别分开 | 留在 main：入口仍 100+ 行 |
| `identify` 是否合并楔子 | 是 | 原 main 里两步总是一起做，拆开反而多传 `absorbed` | 分成两个函数：调用点重复 |
| JSON 输出与终端输出 | 都在 `write.py` | 二者共享同一份 ctx，放在一起避免参数长龙再分叉 | 各拆一个模块：过度切分 |

## 5. 影响范围、风险与回滚

- 影响：`scripts/chunk.py`（667 → 103 行）、新增 `scripts/novel_atlas/chunking/`、skill 副本。
- 保持不变：切分结果、章号、`chunk-meta.json` 字段、终端文案、退出码。
- 主要风险：搬运时改变 `--range/--limit` 与前言取值的先后 → 用合成原文做逐字节对比。
- 回滚：单次提交，`git revert`。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 单元 | 同左 | 全过 | 通过：17 passed + 5 subtests |
| 全量 | 同左 | 无失败 | 通过：620 passed + 583 subtests |
| 逐字节对比 | 同左 | `chunk-meta.json` 与章节文件一致 | 通过：JSON、meta（路径归一后）与 5 个章节文件全一致 |
| 副本与重装 | 同左 | 一致、可用 | 通过：指纹 5e98088d0d22；重装包切出 5 章 |

## 7. 决策记录

- 2026-12-13：用户按 70 → 71 → 74 → 72 → 76 → … 排序修复；本条采用 bug #76 建议的拆分。
