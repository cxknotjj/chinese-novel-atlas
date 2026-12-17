# 降低单批抽取成本与机械错：合并批次原文、精简模板、失败回灌

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-17 |
| 所属模块 | scripts |
| 需求来源 | 用户原话（复测后提出的三条单批输入优化建议）+ 复测数据核对 |

## 1. 原始诉求

> **2）砍单批输入（子 agent 6.5 分钟主要花在读 + 写）**
> - **批次章文件预合并**：`chunk` 后加一个派生步骤，把 `chapters/ch-0161…ch-0170` 拼成 `chapters-batch-17.txt`（带章头分隔行），子 agent 一次 Read 取代 10 次工具往返；
> - **子 agent 专用精简模板**：14.8 KB 的 `batch_template.md` 里大段是解释性文字，给子 agent 一份 5 KB 左右的「字段契约 + 硬规则 + 常见错」版本即可；
> - **失败回灌**：本次 `out/failures.jsonl` 只有 4 条记录，error 合计 13 个……全是模板能提前堵住的机械错，写进精简模板能省掉每个子 agent 的 1–2 分钟自检返工。

核对复测产物（`output/蛊真人-200章-复测`）：10 章原文实测均值 97.6 KB / 约 1000 行；批次 JSON 20.2–43.5 KB（约 25% 是缩进空白）；`batch_template.md` 14,848 字节；`catalog-batch-NN.md` 2.4–18.2 KB。失败台账实际为 4 条记录 / 3 个批次（batch-19 重试 1 次）→ 15 条错误记录 / 5 个不同问题：`id_missing` ×8（batch-01 concepts 缺 id）、`chapter_ref_unknown`（batch-19 `new_entities` 写了两处地点名）、`relation_endpoint_unknown`（batch-19 关系端点写了地点名「熊家寨」）、`chapter_battle_not_character`（batch-17 battles 写了妖兽）。经核对 `熊家寨` / `元泉` / `血湖墓地` 全是 `places`，不是实体；`concepts` 缺 id 源于模板硬规则 2 标题「新条目不必自己起 id」有歧义（正文只讲实体，未说 concepts 必须显式 id）。

用户确认「可以按你说的来」：按「失败回灌（含模板规则措辞修正）→ 精简模板 → 批次原文合并」顺序实施；本次不做批次 JSON 去缩进（已说明需另行拍板）。

## 2. 目标与边界

**目标**

- **失败回灌**：`batch_template.md` 顶部新增「常见错（实测反复出现）」五条，并修正硬规则 2 的 id 规则表述（entities / places 可留空派生；concepts / foreshadows 必须显式写 id）。`failures.py` 新增 `hints` 子命令，按错误码输出「前面批次犯过的错 + 一句话说明」（说明取自 `diagnostics.CODES`，不新增第二份真相），供父 agent 附进下一次派发 prompt。`analyze.md` 并行抽批段写明每次派发前跑 `failures.py hints` 并把结果附进任务。
- **精简模板**：把 `scripts/batch_template.md` 单文件压缩（实际 14,848 → 11,823 字节，约 −20%），保留全部占位符、JSON 示例必填字段、所有硬规则与补充要求，不新建第二份模板（避免双模板漂移）；再往下压需要删关系类型语义 / 安全层等质量指引，不划算。
- **批次原文合并**：`chunk.py` 写出 `chapters/` 后，顺带派生 `<book>/chapters-batch/batch-NN.txt`（每批 10 章，按全书章号 `(NN-1)*10+1..NN*10` 分组，每章前加 `===== ch-XXXX · 标题 =====` 分隔行，正文与 `chapters/ch-XXXX.txt` 逐字节一致）；重切时原子替换整个 `chapters-batch/`。`analyze.md` 与 `batch_template.md` 写明子 agent 一次 Read 合并文件；分隔行不算段落、不是正文，`pM` 仍按单章内非空正文行从 1 数起；`quote` 只摘正文。`catalog.py` 与 chunk 共用 `batches.py` 的「每批 10 章」常量与章号换算。

**非目标**

- 不新建 5 KB 的独立精简模板（不维护两份模板）。
- 不改批次 JSON 缩进/字段集，不砍 `desc_safe` 等安全层字段。
- 不改校验规则、错误码、merge/validate/页面；`chapters/` 原文仍是唯一证据真相，`EvidenceChecker` / lint 仍按单章文件查 quote 与段落。
- 不改 `failures.py` 既有 `stats` / `list` / `export` 输出。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| 每批读 10 个章文件 | `analyze.md:195`「只读 `chapters/ch-XXXX.txt` 的当前批次」；复测 10 章 ≈ 97.6 KB / 约 1000 行（ch161–170 共 1020 行） | 单次 Read 可覆盖（默认 2000 行上限内），合并成 1 个文件可省 9 次工具往返并让章界可见 |
| 章号 ↔ 批次号规则只写死在 catalog | `catalog.py:76` `(index - 1) * 10 + 1, index * 10` | 抽成 `batches.py` 的 `BATCH_CHAPTERS` / `batch_range()` / `batch_of_chapter()`，chunk 与 catalog 共用 |
| chunk 原子替换 chapters 目录 | `chunking/write.py:81-90` 写临时目录后 `replace_dir` | 派生目录同样原子替换，重切不会留旧批次文件 |
| `chapter_files` 只认 `ch-*.txt` | `book.py:158` `d.glob("ch-*.txt")`；`EvidenceChecker` 固定读 `ch-{ch:04d}.txt` | 派生目录放书根 `chapters-batch/`，不污染 `chapters/`，不影响证据校验 |
| 模板 14.8 KB 且规则分散 | `batch_template.md`：前置 993 B、硬规则 3059 B、占位段 2915 B、输出结构 7416 B、补充要求 5281 B | 补充要求与硬规则有重复解释，可压缩；JSON 示例仅 2120 B，占位段与示例不该砍 |
| 模板规则 2 标题有歧义 | `batch_template.md:10`「新条目不必自己起 id」正文只讲实体；batch-01 实测 8 个 concepts 缺 id 被 `id_missing` 拒 | 表述缺陷是真实根因，改成按集合写明 id 规则 |
| 复测机械错都能在模板提前堵 | `output/蛊真人-200章-复测/out/failures.jsonl`：id_missing ×8、chapter_battle_not_character ×1、relation_endpoint_unknown ×2、chapter_ref_unknown ×4（含重试重复） | 加「常见错」并让父 agent 把前面批次的错带进下一次派发 |
| 失败台账已能按码统计 | `failures.py stats` 输出「按错误码（记录 / 不同问题）」；`diagnostics.CODES` 有每个码的一句话说明 | 新增 `hints` 复用 `CODES` 说明，不写第二份文案 |
| 委派规则单一真相在 analyze.md | `tests/test_catalog.py` 断言 `SKILL.md` 委派节不复述规则 | `hints` / 合并原文 / 常见错的流程说明只写进 `analyze.md`，`SKILL.md` 保持只指路 |

## 4. 方案

1. **`batches.py`**：新增 `BATCH_CHAPTERS = 10`、`batch_range(index)`（批次号 → 闭区间 `(start, end)`）、`batch_of_chapter(ch)`（章号 → 批次号）。`catalog.py` 的 `_window` 改用 `batch_range(index)`，行为不变。
2. **`chunking/write.py` + `chunk.py`**：新增 `write_batch_texts(work_dir, records)`：按 `batch_of_chapter(ch)` 分组，每组写一个 `batch-{NN:02d}.txt`，内容为每章 `===== ch-{ch:04d} · {title} =====\n{body}\n`（正文取刚写入的章节 body，与 `chapters/ch-XXXX.txt` 一致；标题为空时省略 `· 标题`）；先写 `.chapters-batch.tmp.<pid>` 再 `replace_dir` 到 `chapters-batch/`；无章节时不落盘（与 chapters 同规则）。`chunk.py` 在 `write_chapters` 之后调用，并把批次数记进 `ctx["batch_texts"]`，`print_report` 多打一行「批次原文 N 个（chapters-batch/batch-01.txt …，每批 10 章合并）」；`--json` 契约不变。
3. **`failures.py`**：新增 `hints` 子命令：读 `out/failures.jsonl`，按错误码计数排序，每条输出 `code ×次数（批次数）：CODES[code][1]`；无失败记录时打印「还没有失败记录：派发新批不用附带常见错。」；`--json` 输出 `{count, hints:[{code,count,batches,note}]}`。`build_parser` 增加子命令并重渲染 `cli-contract.md`。
4. **`batch_template.md`**（单文件压缩 + 回灌）：顶部加「常见错」五条；硬规则 2 改为按集合写明 id 规则；硬规则与补充要求去重压缩，保留全部占位符、JSON 示例（所有必填字段、place 示例不写 id）、`待归并记录`/`f_pending`、`places[].id` 可留空、剧透/note 口径、`battles` 只人物等既有约束；补充 `evidence` 的 `pM` 段落口径（合并原文的 `=====` 分隔行不算段落、不是正文）。
5. **`analyze.md`**：目录树加 `chapters-batch/batch-NN.txt`；第 3 步写「优先读本批合并原文 `chapters-batch/batch-NN.txt`（一次 Read；旧书没有该文件时再逐章读 `chapters/ch-XXXX.txt`）」，并写明分隔行不算段落/正文、`pM` 与 `quote` 口径；并行抽批「每次派发前」补 `failures.py hints` 附进 prompt；prompt 自包含清单补「本批合并原文绝对路径」与「前面批次犯过的错」；子 agent 硬约束同步。
6. **`docs/ARCHITECTURE.md`**：`chunk.py` 产物补 `chapters-batch/`；单点真相表补「批次 ↔ 章号区间（每批 10 章） | `novel_atlas/batches.py`」。
7. **测试**：新增 `tests/test_batch_text.py`（chunk 产出合并原文与逐章一致、分隔行格式、跨批分组、重切清理旧批、空章不落盘、`batch_range`/`batch_of_chapter` 与 catalog 窗口一致）；`tests/test_failures.py` 补 `hints`（无台账 / 有台账 / `--json`）；新增 `tests/test_batch_input_docs.py` 锁文档口径（常见错与 concepts id 规则、analyze 的合并原文与 hints、SKILL 不复述）。

## 5. 影响范围、风险与回滚

- 影响：`scripts/novel_atlas/batches.py`、`scripts/novel_atlas/chunking/write.py`、`scripts/novel_atlas/chunking/__init__.py`、`scripts/chunk.py`、`scripts/catalog.py`、`scripts/failures.py`、`scripts/batch_template.md`、`skills/novel-atlas/references/{analyze.md,cli-contract.md}`、`docs/ARCHITECTURE.md`、`tests/`；skill 副本经 `sync_skills.py` 同步。
- 保持不变：`chapters/` 原文与 `chunk-meta.json` 字段、`chunk.py --json` 字段、`EvidenceChecker`/lint 校验口径、`failures.py` 既有子命令输出、批次 JSON 契约与缩进、校验错误码。
- 主要风险：
  - 合并文件的分隔行被误当段落 → `pM` 偏移 → 在模板「常见错 4」、硬规则与 analyze.md 三处写明分隔行不算段落/正文，`quote` 不带分隔行；证据校验仍按单章文件，写错会当场报错。
  - 模板压缩丢规则 → 用既有契约测试（JSON 示例字段、`places[].id`、`待归并记录`）加新文档测试锁定关键条目，并逐条对照原 14 条补充要求迁移。
  - `chapters-batch/` 旧书缺失 → analyze.md 写明回退逐章读 `chapters/`，流程不强制依赖新目录。
  - `hints` 输出随台账增长变长 → 按次数排序全量列出（通常 ≤ 十余个码），父 agent 可只取前几行；不影响门禁。
- 回滚：回滚提交即可；`chapters-batch/` 是派生目录，删掉无影响。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 失败复现 / 新增单测 | `python -m pytest tests/test_batch_text.py tests/test_failures.py tests/test_contract_docs.py -q` | 新用例先红后绿 | 通过：新用例全绿；`test_failures` 新增 hints 三条，一次插入位置把旧 stats 断言挤进新用例，当场修正后通过 |
| 文档契约 | `python -m pytest tests/test_batch_input_docs.py tests/test_catalog.py tests/test_place_id.py tests/test_design_docs.py -q` | 模板/analyze/CLI 契约一致 | 通过：全绿（cli-contract.md 已重渲染） |
| 模板体积 | `wc -c scripts/batch_template.md` | 显著压缩且不删规则 | 通过：14,848 → 11,823 字节（−20%）；占位符、JSON 示例必填字段、`places[].id` 可留空、待归并记录/`f_pending`、常见错五条都在；未达原定 10 KB（见决策记录） |
| 真实书回归 | 复测书跑 `failures.py --book output/蛊真人-200章-复测 hints`；用复测 `chapters/` + `chunk-meta.json` 在 `.tmp` 调 `write_batch_texts` | hints 列出 4 类错；20 个批次原文与单章一致 | 通过：hints 输出 id_missing ×8、chapter_ref_unknown ×4、relation_endpoint_unknown ×2、chapter_battle_not_character ×1（均带 CODES 说明）；写出 batch-01…batch-20（85–109 KB），batch-17 首章 ch161 正文与 `chapters/ch-0161.txt` 一致、分隔行 `===== ch-0161 · 第一百六十一节：心甘情愿被剥削 =====` |
| 全量测试 | `python -m unittest discover -s tests` | 全绿 | 通过：800 tests OK |
| 重装验证 | `pack_skill.py` 打包解压，包内 `chunk.py` 切 12 章样书 + `failures.py hints` | 干净包产出 chapters-batch 且 hints 可用 | 通过：145 文件 / 1.82 MB；包内 chunk 写出 2 个批次原文（batch-01 含 10 个分隔行）、hints 正常输出；`sync_skills.py --check` 指纹 e3155461c976、`sync_version.py --check` 4.14.0、`release_check.py`、`validate.py --book output/fictional` 均通过 |

## 7. 决策记录

- 2026-12-17：创建 WIP。用户确认按「失败回灌（含规则 2 措辞修正）→ 精简模板 → 批次原文合并」实施；不做批次 JSON 去缩进（另行拍板）。
- 2026-12-17：精简模板采用「压缩原 `batch_template.md` 单文件」而非新建 5 KB 独立模板——两份模板的漂移风险大于再省 ~4 KB（约 1.3k token/批）的收益；字段契约仍以 `contracts.py` 为单一来源。
- 2026-12-17：合并原文由 `chunk.py` 一次写出并随重切原子替换（零额外命令），放书根 `chapters-batch/`（不进 `chapters/`，不干扰 `ch-*.txt` glob 与证据校验）；分隔行以 `=====` 开头并明确不算段落。
- 2026-12-17（实施偏离）：模板实际压到 11,823 字节而非 10 KB——再压需删关系类型语义、`first_ch` 口径、安全层说明等质量指引，每批只多省约 0.6k token，不值；测试上限锁在 13,000 字节防回涨。`chapters-batch/` 不进 `chunk-meta.json`（派生目录，重切整体替换），旧书没有该目录时按 analyze.md 回退逐章读 `chapters/`。
- 2026-12-17（结案）：全部验证通过，方案转 ACTIVE。
