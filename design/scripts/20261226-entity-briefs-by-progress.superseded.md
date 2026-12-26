# 按阅读进度生成实体简介与生平时间线：段落提及索引 + 检查点滚动摘要

> 本方案已于 2026-12-26 被 `design/scripts/20261226-entity-briefs-narrative-only.active.md` 替代：生平检查点改为纯 50 章叙事概要，去掉关系/境界事件流水与原文 quote。`out/mentions-NN.json`、`entity_mentions`、`desc_by_ch` 简介投影、三区折叠等部分保持不变。

| 项 | 内容 |
|---|---|
| 状态 | SUPERSEDED |
| 创建日期 | 2026-12-26 |
| 所属模块 | scripts |
| 需求来源 | 用户 2026-12-26 对话原话（见第 1 节；含当日追加的「点击人物看生平经历」需求） |

## 1. 原始诉求

> 我有一个想法能够根据阅读进度生成一个人物或者其他事务的简介，只需要收集与这个人物和器物相关的段落，将其记录到数据中（避免上下文膨胀，只记录章节段落号）。当需要生成简介时，将当前阅读进度之前的所有与人物相关的段落聚合起来，生成一个人物概要。你觉得这个方案怎么样

> 这个简单，可以分批提取概要，比如每100章提取一次，然后将这一百张的概要放在后边100章的上下文中，接着生成概要。如此循环往复，就可以有效控制上下文。2.找这步在分析小说时就应该跟着一起做了，有充足的上下文，模型找错的概率很低。

> 可以，按这个生成方案文档

> 另外，如果我想点击这个人物后，想知道这个人物的生平经历该怎么做比较好。

> 补入吧

背景：读者向页面已经能按「阅读进度」截断世界档案，但实体卡片目前仍显示全书视角的 `desc` 并打「简介含全书信息」标记——全书的 703 个实体里没有任何一个带按章安全简介。用户希望补上这条数据生产线：分析小说时记录实体出现的段落坐标（只存章节段落号、不存正文），生成简介时按阅读进度把相关段落聚合起来，用滚动摘要控制上下文，产出随进度变化的人物 / 器物 / 势力简介。

追加需求（2026-12-26）：点击人物后能在实体面板查看「生平经历」。结论是不另生成整篇长传记，而是复用检查点（每 50 章阶段摘要 + 状态台账）叠加一条关键事件时间线，每条事件带章号与原文片段，全部随阅读进度截断。

本方案是新增能力，不改写既有方案；与 `20261223-political-tight-outline`、`20261225-political-visible-members` 等地图方案无关。

## 2. 目标与边界

**目标**

- 分析阶段产出**实体段落提及索引**：每条记录 `(entity, chN:pM, match, confidence)`，化名 / 称谓 / 仅靠上下文判断的附 `{coordinate, quote}` 证据；按批只记录到该批为止读者可知的称呼，形成天然的别名激活时间线。
- 新增离线 CLI（暂名 `brief.py`）：`pack` 输出受字符预算约束的证据包（上一检查点摘要 + 窗口内该实体的提及段落原文 + 窗口内结构化事件），`apply` 校验并写回检查点摘要，`show` 查看某进度下生效的简介。
- 按**固定 50 章窗口**滚动生成检查点（用户 grill 拍板）：检查点存**增量窗口摘要 + 带引用的结构化状态台账 + 关键事件 `events`**，下一窗口把上一检查点摘要带入上下文；任意进度取最近检查点，需要精确到当前章时用「检查点 + 尾部段落」现算。
- 摘要写回现有 `desc_by_ch` 契约（`entities[].desc_by_ch[str(ch)] = summary`），复用 `cutoff.py` 与前端 `textAt` 的按章投影显示简介；引用、状态台账与事件留在新的可选域 `entity_briefs`。
- **生平经历展示**：点击实体后在面板查看「当前状态 + 按 50 章分组的阶段摘要 + 关键事件时间线」；事件来自结构化数据（`power_history` / `relations` / `chapters.battles`）、相邻检查点状态差异与检查点 `events`，每条带章号与 `{coordinate, quote}` 证据（≤120 字，可展开原文片段）。
- `entity_briefs` 作为可选切片注入页面（link 形态懒加载 `atlas-web/entity_briefs.js`，单文件形态随 data 内嵌）；无该切片的老书页面逐字节不变；无检查点实体回退现有「境界轨迹 + 关系」。
- 防剧透：证据只取 ≤ 当前进度 / 检查点的段落；不把全书视角的 `desc` / `attrs` / 完整 `aliases` / `last_ch` 喂给生成；摘要与事件每条结论带 `chN:pM` 引用并做落盘校验；Python 投影与浏览器滑块两处都按 `ch ≤ cutoff` 裁剪检查点与事件。
- 老书无新域时行为与构建产物完全不变；代码与测试不写小说专有名词。

**非目标**

- 不做页面内实时 LLM 生成、不引入后端；静态页面只展示已落盘的检查点摘要与事件。
- 不另生成整篇长传记（用阶段摘要 + 事件时间线组合，需要长文时按阶段摘要拼接）；不做章节全文跳转（事件只带 ≤120 字 `quote`，完整原文仍留在 `chapters/`）。
- 不把 `entity_mentions` 注入页面（只留 atlas 供 CLI / 校验）；不改现有 `desc` / `desc_safe` 抽取口径，不改 `mentions.py`（伏笔关键词章级扫描，书根 `mentions.json`）。
- 本期不预生成全书所有实体的全部检查点（先小范围验收，其余按需或后续铺开）。
- 不把代词（他 / 此人）与无名称谓写进精确索引（留给摘要阶段按上下文消解）；不重新分章、不改段落口径。
- 不改现有批次抽取的既有字段语义；不引入新的坐标格式。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| 读者卡片按进度简介缺数据层 | `scripts/novel_atlas/cutoff.py::_text_at` 与 `template/00-foundation.js::textAt` 都优先取 `desc_by_ch`（≤ cutoff 最大章），回落 `desc_safe` 再回落全书 `desc`；执行前复核凡人 1930 个实体（成文时 703 为旧快照）：`desc_by_ch` / `attrs_by_ch` 为 0 条，`desc_safe` 有 857 个；线上 `atlas/` 与当前 245 个批次在临时目录跑全量 `merge.py` 的产物**逐字节一致** | 写回 `desc_by_ch` 后进度 ≥ 首个检查点时优先显示按进度简介并标 safe；进度 < 首个检查点时回落既有 `desc_safe`（无 `desc_safe` 才回落原 `desc`），契约自洽；在真实书重跑 `merge` 不会冲刷既有抽取结果 |
| 段落坐标契约已存在且被门禁校验 | `scripts/novel_atlas/evidence.py::EvidenceChecker` 校验 `chN[:pM]` 写法、章号范围、段号越界、`quote` ≤120 字且必须落在所指段落；`seek.py::paragraphs`、`preview.py` 同口径（非空行，标题行由 `chunk.py` 剥掉）；关系 / 伏笔 `evidence` 已在用 `{coordinate, quote}` | 提及索引直接复用 `chN:pM` 与 `EvidenceChecker`，无需新坐标体系 |
| 分析流水线是 10 章一批 | `chapters-batch/batch-NN.txt` 带 `===== ch-XXXX · 标题 =====` 分段；agent 读批次写 `out/batch-NN.json`（entities / relations / chapters / foreshadows / realms / places / concepts）；`lint_batch.py` 单批校验、`merge.py` 合并、`validate.py` 门禁 | 提及采集挂在同一分析步骤最自然；批次全文与当批实体表已在模型上下文中 |
| 批次契约与引用表是单点声明 | `scripts/novel_atlas/contracts.py::BATCH_SECTIONS` 声明字段并渲染进 `schema.md`；`refs.py::REFERENCES` 声明引用字段范围与写法（别名不能当引用）；`diagnostics.py::CODES` 注册错误码；`tests/test_contract_docs.py` 比对文档 | 新增提及字段必须走这三处并同步文档，不能旁路 |
| 可选 atlas 域有现成先例 | `store.py::SLICES` 与 `OPTIONAL_SLICES`（目前仅 `collections`）：空值不写切片、manifest 不记；`export/web.py` 按域生成 `atlas-web/<slice>.js`；`build.py` 按域注入 feature | 新域可做成可选切片，老书逐字节不变 |
| 主角的提及规模远超单次上下文 | 凡人全文 2443 章、137,064 非空段；韩立（7 个主要称呼）出现在 48,425 段（35%）、2,692,072 字；每 100 章全文 19–31 万字、韩立相关段 7.6–14.9 万字；50 章窗口相关段落实测 3.4–7.9 万字（约 2.4–5.5 万 token） | 「聚合全部段落」对主角不可行；50 章窗口只喂相关段常规窗口可放下，预算降级作兜底 |
| 别名歧义严重，纯规则扫描不够 | 凡人 703 实体（character 359 / org 84 / item 191 / creature 69）；152 个零别名；47 个正名 / 别名键被多实体共享（如「公子」「大汉」「披发修士」「儒生」）；韩立 25 个别名含后文才出现的称呼（韩前辈 / 虫魔 / 韩叔祖）与化名（曲某 / 厉某） | 需要分析期模型结合上下文标注，并带 `match` / `confidence`；泛称与代词不能直接进精确索引 |
| 每批提及体量可控 | `out/batch-01.json`（10 章、23 个当批实体、48 个正名 / 别名）精确匹配命中 404 个 `(实体, 段)` 对，聚合成 `{entity, coords}` 约 5.2 KB；现有批次 JSON 33–41 KB | 提及记录即使按批产出也远小于主批次，不会显著膨胀 |
| 分析覆盖与批次现状（2026-12-26 执行前复核） | 凡人 `chapters/` 2443 章、`chapters-batch/` 245 批；`atlas/chapters.json` 与 `atlas/meta.json` 已覆盖第 1–2443 章（`chapters_done=2443`，`out/batch-*.json` 共 245 个，`out/mentions-*.json` 为 0） | 成文时的「只合并 800 章 / 171 个批次」已是旧快照；样例区间仍按已拍板的前 800 章（16 个 50 章窗口）验收，不擅自扩到 2443 章；`chapters.json[].summary`（≤80 字）可作超预算降级与全窗章摘要输入 |
| 仓库没有实体级摘要 / 证据入口 | `scripts/` 无 brief / summary 入口；`mentions.py` 只做伏笔关键词的章级扫描，产出书根 `mentions.json`（非实体级、无段落号） | 需新增入口与可选域，不能复用伏笔提及文件 |
| 实体面板没有生平区，但结构化事件源已齐 | `template/viewer.html::tpl-panel-entity`（约 604–612 行）目前只有「档案 / 境界轨迹 / 关系 / 相关伏笔」，由 `20-graph-interaction.js::select` 填充；`power_history` 已有 `ch` + `note`、`relations` 已有 `first_ch` + `evidence`、`chapters.json` 有 `battles` / `new_entities` | 生平时间线不需要从零抽取：结构化数据 + 检查点 `events` + 状态差异即可组成 |
| 进度截断有两处实现、切片分发已有通用逻辑 | Python 侧 `cutoff.py::filter_data`（`project.py`）与浏览器侧 `00-foundation.js::cutForReader` 各自截断；`export/web.py::_write_lazy_web` 按 `SLICES` 自动写 `atlas-web/<name>.js`（可选域为空不写），`build.py` 单文件直接内嵌整个 data | 新域注入页面必须同时改两处截断逻辑并测一致性；link 形态的分发基本免改 |

事实与推断：以上数字均在现有代码与 `output/凡人修仙传` 上实测。待验证的假设：滚动摘要多轮后的漂移程度、引用校验能拦住多少模型先验泄漏、密集实体降级为「章摘要 + top-K 关键段」后的摘要质量——需用小范围样例（约 10 个实体到 800 章）实测评估。

## 4. 方案

改动分四层：分析期产出段落提及索引；离线 CLI 产出证据包并校验写回检查点（含 `events`）；投影与页面层以**可选功能模块**显示按进度简介与生平时间线（保证无新域书构建产物逐字节不变）；契约与文档。生成发生在 agent / 离线侧（静态页面没有后端）。

1. **提及采集（分析期，与现有 10 章批次同一步）**
   - 入口形态（grill 拍板）：**独立提及批次文件 `out/mentions-NN.json`**，与 `out/batch-NN.json` 同批号、在同一分析步骤产出（复用同一份 `chapters-batch` 文本与当批实体表）；主批次 `batch-*.json` 顶层键不动，可对已分析书补跑。`merge` 读入全部 `out/mentions-*.json`（按批号数值排序），缺失提及文件的批次不阻塞合并；覆盖批号记入 `meta.entity_mention_batches: list[int]`。
   - 记录格式（按实体聚合；`confidence` 可省，缺省 `medium`）：
     ```json
     {"mentions": [
       {"entity": "e_xxx", "match": "name", "confidence": "high",
        "coords": ["ch12:p3", "ch12:p9"]},
       {"entity": "e_yyy", "match": "disguise", "confidence": "medium",
        "evidence": [{"coordinate": "ch15:p2", "quote": "……"}]}
     ]}
     ```
     `entity` 登记进 `refs.REFERENCES` 的 `"mentions.entity"`（catalog 范围、`ENTITY_FORMS`、字段名 `mentions[].entity`）；`match` 枚举 `name / alias / disguise / title` 与 `confidence` 枚举 `high / medium / low` 及事件 `kind` 枚举统一放 `enums.py`（`MENTION_MATCHES` / `MENTION_CONFIDENCES` / `EVENT_KINDS`）；`coords` 只收带段号的 `chN:pM`；`evidence` 复用 `EvidenceChecker` 校验坐标，`quote` 必须严格落在坐标所指段内。
   - 记录规则：正名 / 别名命中可只写 `coords`；化名、称谓或仅靠上下文判断的写非空 `evidence` 并带 `quote`（`disguise` / `title` 强制非空 `evidence`）；泛称（`names.is_generic_alias` 命中如「公子」「大汉」）不得记成 `match: alias`——段落若只凭泛称命中也不放行 `name / alias`，只能在 `evidence` 有明确线索时记 `disguise / title`；代词不记。每批只记本批出现且到本批为止读者可知的称呼（`match: name/alias` 的别名核对只用批号 ≤ 本批的批次里已登记的正名与别名），坐标章号须落在本批 `(N-1)*10+1 .. N*10` 区间。代词与后批才出现的称呼（如「韩前辈」）只在后批记录。
   - lint：新增 `check_mentions(doc, meta, chapters_dir, records=None, known=None, entities=None, batch_index=None)` 放在 `novel_atlas/lint.py`（与 `check()` 同处，满足 `CODES` AST 单点门禁）：`EvidenceChecker` 校验坐标与段号越界，`quote` 严格落在坐标段内（不符报 `mention_quote_mismatch`）、`match: name / alias` 段落确实包含截至本批已登记的正名或非泛称别名（不符报 `mention_text_missing`；泛称冒充 `alias` 报 `mention_generic_alias`）、`entity` 引用可解析（`mention_entity_unknown`）、`match` / `confidence` 枚举、`coords`/`evidence` 至少一项非空、`mentions` 顶层结构；所有新 `mention_*` 码进 `diagnostics.CODES` 并用 `python scripts/sync_docs.py --write` 同步 `error-codes.md` 与 `schema.md` 生成块。
   - `lint_batch.py`：`--batch mentions-01` 或显式提及文件路径走 `check_mentions`（`known` 用全部 `out/batch-*.json` 的 `EntityIndex` 解析实体引用，`entities` 用批号 ≤ 当前提及批号的实体表核对别名激活时间线）；`--all` 在原有 `batch-*.json` 之外额外校验所有 `out/mentions-*.json`；失败台账 `FailureLog` 沿用 `path.stem`（如 `mentions-01`）。
   - merge：新增 `merge/mentions.py`。合并前对存在的 `out/mentions-*.json` 跑同一 `check_mentions`（错误与现有批次 lint 同口径处理：默认拒绝合并，`--allow-lint-errors` 可放行单批 lint error）；`merge_mentions(docs, index, alive_ids)` 用 `EntityIndex.ref(..., ENTITY_FORMS)`（`id_map` 重映射旧 id、唯一正名解析）把 `entity` 转成最终实体 id 并过滤到 `alive_ids`，按实体聚合为 `atlas/entity_mentions.json` 可选域——list 结构，每项 `{"entity": eid, "items": [{"match", "confidence", "coords": [...]}]}`（同 `(match, confidence)` 的坐标合并去重排序；**只存坐标与匹配类型，不存正文 / quote**；外层按 `entity`、`match`、`confidence` 确定性排序）。`mentions-*.json` 纳入 `atlas_stale_reason` 的新鲜度判断（无提及文件的书行为完全不变）。
   - 文档契约：`contracts.py` 新增独立 `MENTION_FIELDS` 表并在现有 `render_markdown()` 的 `batch-contract` 标记块末尾渲染「提及批次 `out/mentions-NN.json`」小节（不改 `BATCH_SECTIONS`，主批次契约表零变化）；`batch_template.md` 末尾只加一段简短的 `mentions-NN.json` 规则说明（不新增 ```` ```json ```` 块、不改动任何既有锁定文案），因 `batch_template.md` 当前 12,983 字节、原测试上限 13,000 字节只剩 17 字节，契约测试的体积上限常量相应调整为 13,600 字节。

2. **证据包与滚动摘要（`scripts/brief.py` + `novel_atlas/briefs/`）**
   - CLI 骨架：子命令 `pack` / `apply` / `show`；顶层 `add_book(ap, required=False)` + `add_json(ap)`，各子 parser `add_book(p, hidden=True)` + `add_json(p, hidden=True)` + `set_defaults(needs_book=True)`，`main` 缺 `--book` 时 `ap.error`（退出码 2），`--book` 与 `--json` 写在子命令前后均生效；`--json` 输出统一外壳 `command="brief <sub>"`。所有模块经入口静态 import，通过「分发模块必须可达」门禁与扁平 `na_briefs_*.py` 映射。
   - `pack --entity <ref> --up-to <N> [--window 50] [--budget-chars 60000] [--out FILE]`：确定性输出证据包 JSON，不调用 LLM；不给 `--out` 打印 stdout，给 `--out` 原子写文件。参数消歧（统一原方案 `--window 50` 与 `--window 1-50` 两种写法）：`--window` 一律为整数窗口大小（默认 50，`--window < 1` 或 `--up-to < 1` 走 `ap.error` 退出码 2）；`--up-to` 为目标章。取该实体在 atlas `entity_briefs` 中 `cp.ch < up_to` 的最近检查点 `prev`：窗口 `[from, to]` 中 `to = up_to`、`from = prev.ch + 1`（无 `prev` 时 `max(1, up_to - window + 1)`）。固定检查点（如已有 ch=50 后 `--up-to 100`）得 `[51, 100]`；非整倍数 `--up-to 80` 得尾部 `[51, 80]`（供现算，默认不落盘）。`entity` 引用经 `EntityIndex`（新增 `EntityIndex.from_entities(entities)` 类方法供 atlas 实体列表建索引）解析，找不到报退出码 1。
   - 证据包固定字段：`entity: {id, name, type, first_ch}`（**不含 `desc` / `attrs` / `aliases` / `last_ch`**）、`up_to`、`window: [from, to]`、`window_size`、`is_checkpoint`（`window == [to - window_size + 1, to]`）、`mode`（`"full"` / `"digest"`）、`budget_chars`、`passage_chars`（所选段落正文 `len(text)` 合计）、`total_passage_chars`（窗口全部提及段落正文字符合计）、`omitted_passages`、`previous`（`prev` 的 `{ch, summary, state}` 或 `null`）、`passages`（`[{coordinate: "chN:pM", ch, p, text}]`，按 `(ch, p)` 排序，取自 `entity_mentions` 中该实体在 `[from, to]` 内的坐标并用 `EvidenceChecker.chapter_lines` 读原文去重）、`chapters`（窗口内 `chapters.json` 的 `{ch, summary}`，覆盖全窗供降级参考）、`power_history`（窗口内 `ch` 命中的条目，补 `realm_name`）、`relations`（`first_ch` 在窗口内且涉及该实体的关系，补对端名，`evidence` 只留坐标章 `≤ up_to` 的条目；坐标章 > `up_to` 的 evidence 不输出）、`battles`（窗口内涉及该实体的 `chapters[].battles`）。所有输入严格只取章号 `≤ up_to`。
   - 预算兜底：预算比较口径为**窗口提及段落正文总字符数**（`total_passage_chars > budget_chars` 触发降级，默认 60000，与「50 章相关段落 3.4–7.9 万字」实测口径一致）。降级 `digest` 保留全窗 `chapters` 摘要，并从窗口提及段落按确定性优先级在 `budget_chars` 段落字符预算内贪心选取：① 窗口首段；② `match` 为 `alias` / `disguise` 的坐标首次出现段；③ 窗口内 `power_history` 事件章的段落；④ 与本实体权重 top-5 关系对象的正名同段出现的段落；⑤ 其余段落按时序补齐剩余预算。选中的段落输出时仍按 `(ch, p)` 排序，记录 `omitted_passages`。
   - `entity_briefs` 存储 schema（flat list，每项一个检查点，`_count` = 检查点数；按 `(entity, ch)` 排序）：
     `{"entity": eid, "ch": int, "window": [from, to], "summary": str, "state": [{"ch": int, "label": str, "text": str, "evidence": [{"coordinate": "chN:pM", "quote": str}]}], "events": [{"ch": int, "kind": kind, "text": str, "evidence": [{"coordinate": "chN:pM", "quote": str}]}], "citations": [{"coordinate": "chN:pM", "quote": str}], "mode": "full"|"digest"}`。
   - `apply --in <json>`：输入必须是检查点 JSON **数组**（不是数组即用法/输入错误，退出码 1）。先一次性校验全部检查点，任一失败则**一个字节都不写**（退出码 1，`--json` 给 `errors[]`；非 `--json` 打印逐条错误）：
     - 形状与字段白名单：检查点允许键 `{entity, ch, window, summary, state, events, citations, mode}`（`mode` 可省默认 `"full"`，取值 `full` / `digest`；必填除 `mode` 外全部），带 `desc` / `attrs` / `aliases` / `last_ch` 或任何未声明键直接报 `brief_extra_fields` 拒绝；`state` 项键白名单 `{ch, label, text, evidence}`、`events` 项键白名单 `{ch, kind, text, evidence}`。同一次输入不允许重复 `(entity, ch)`（`brief_duplicate_checkpoint`），同一检查点内不允许重复 `(events.ch, events.text)`（`brief_duplicate_event`）。
     - 边界与对齐：`entity` 经 atlas 实体 `EntityIndex` 解析为最终 id；`window` 为 `[from, to]` 两整数、`to == ch`、`size = to - from + 1`、`size > 0`、`from >= 1` 且 `ch % size == 0`（检查点必须对齐窗口边界，尾部现算区间如 `[51,80]` 不能落盘，否则 `brief_ch_not_boundary`）。`events[].ch` 与 `state[].ch` 为整数且 `1 <= ch <= checkpoint.ch`；`events[].kind` ∈ `EVENT_KINDS`（`brief_kind_invalid`）；`summary` / `state[].label` / `state[].text` / `events[].text` 为非空字符串（`events` 可为空数组，`state` 可为空数组，`citations` 必须 ≥1 条）。
     - 引用与原文：复用 `EvidenceChecker.check_evidence` 校验 `{coordinate, quote}` 形状、段号越界、quote ≤120 字无换行（把 `EvidenceChecker` 写入独立临时 `Report`，映射回错误码，warning 里的 `evidence_quote_not_found` 由下面的严格段内命中取代）；另外强制 `coordinate` 带段号 `pM`、规范化为 `chN:pM` 后**在该实体的 `entity_mentions` 坐标集合内**（否则 `brief_citation_not_mentioned`）、章节号 `≤` 各自上界（citations/state 上界为检查点 `ch` 与 `state.ch`，event evidence 上界为 `event.ch` 与检查点 `ch`；超限报 `brief_future_citation`），且 `re.sub(r"\s+", "", quote)` 必须包含在坐标指向的那一段原文里（否则 `brief_quote_mismatch`）。
     - 措辞：`summary`、`state[].text`、`events[].text` 命中 `spoilers.first_spoiler_mark`（后来 / 后被 / 最终 / 结局 / 其实是 / 真相是）报 `brief_spoiler_text` error 拒绝。
     - **持久化与原子写回（解决重跑 merge 丢简介的风险）**：书根 `<book>/entity_briefs.json` 是检查点的持久输入源（同 `place_levels.overrides.json` 先例，`merge` 只从输入重建 atlas）。`apply` 在内存里合并已有检查点（按 `(entity, ch)` upsert 并排序）→ 重算受影响实体的 `entities[].desc_by_ch[str(cp.ch)] = cp.summary`（保留该实体其它非检查点来源的 `desc_by_ch` 键）→ 同步更新 `data["entity_briefs"]` 并调用 `write_atlas(book, data)`（原子目录替换，manifest 哈希/条数同步更新）与 `atomic_write_text` 写书根 `entity_briefs.json`；若写书根文件抛异常则把书根文件恢复成旧内容并抛出，保证书根与 atlas 一致、失败时旧产物不变。写回后 `manifest.json` 的 mtime 晚于批次，不触发 `atlas_stale_reason`。
     - `merge` 保留回归：`merge/pipeline.py` 在实体合并与 `alive` 计算后读 `<book>/entity_briefs.json`（不存在则跳过），把检查点里的 `entity` 经 `id_map`（`id_map.get(old, old)`）映射到当次最终实体 id（只保留 `alive` 中的实体），写入 `data["entity_briefs"]`（非空才写）并把这些检查点 summary 写进对应 `ents` 的 `desc_by_ch`（放在 `content_stamp(data)` 之前，指纹同步反映简介）。因此后续重跑 `merge.py` 不会丢 `entity_briefs` 与 `desc_by_ch`。
   - `show --entity <ref> [--cutoff N]`：打印该进度下生效的检查点简介（最近 `cp.ch ≤ cutoff` 的检查点；`--cutoff` 省略时取该实体最大 `cp.ch`，并给出覆盖区间 `window` 与状态 / 事件数）；无匹配检查点时明确提示。`--json` 给 `{entity, cutoff, checkpoint, summary}`。
   - 滚动流程（写进 `references/brief.md`）：`pack --entity X --up-to 50` → agent 只依据证据包产出检查点数组 → `apply --in ckpt.json` → `pack --entity X --up-to 100`（自动带 ch=50 检查点的 `summary` + `state` + 第 51–100 章段落）→ 循环到 800（检查点 50、100…800）。任意进度取最近检查点；要精确到当前章时 `pack --up-to N`（非整倍数得尾部窗口）现算，默认不 `apply`。
   - 生成约束：只用证据包内容；状态变更与关键结论逐条带 `chN:pM` 引用；`events` 写本窗口内真正推进剧情或状态变化的 2–6 条关键事件（修为突破、身份 / 关系 / 持有变化、战事、死亡等；证据不足就省略，校验器不强卡 2 条下限），每条带 `evidence` 原文片段；`state` 用 `label`（身份 / 修为 / 所在 / 关系 / 持有 / 目标等）+ `text` + `ch` + `evidence`；不引入证据包外的剧情与后文称呼；不用「后来 / 最终 / 其实是」等回收期口吻。

3. **进度投影与前端（简介 + 生平时间线；老书产物逐字节不变）**
   - 简介展示沿用现有契约：`desc_by_ch` 由 `cutoff.py::_text_at` 与前端 `textAt` 取 `≤ cutoff` 最大章——无需改 `cutoff.py` 的简介逻辑，有检查点后卡片自动显示按进度简介且不再打 `unbounded` 标；未生成检查点的实体行为与现在完全一致。`cutoff.py::filter_data` 额外处理新域：`entity_briefs` 只留 `cp.ch <= cutoff` 的检查点并各自把 `events` 过滤到 `ev.ch <= cutoff`、`state` 过滤到 `s.ch <= cutoff`；`entity_mentions` 的每个 item `coords` 过滤到章号 `≤ cutoff`（去掉空 item 与空实体项）。
   - **为什么改用 `*.feature.*` 可选功能注入（收口原方案改基础模板的冲突）**：原方案同时要求「无新域书构建产物逐字节不变」和直接改 `viewer.html` / `00-foundation.js` / `20-graph-interaction.js` / `83-theme-chrome.css`——只要基础模板文本变了，无新域书内联后的 HTML 字节就必变。仓库已有 `*.feature.js` / `*.feature.css` 注入契约（图鉴、背景图先例）正好满足两者：基础模板四件套**一行不改**，新代码全部放在 `template/86-entitybriefs.feature.js` 与 `template/entitybriefs.feature.css`，由 `build.py` 在 `data.get("entity_briefs")` 非空时把 `"entitybriefs"` 加进 `features`。`load_css_source` 按 `entitybriefs.feature.css` 追加、`load_viewer_source` 与 `render_merged_viewer` 按 `*-entitybriefs.feature.js` 注入并保留 `// __ATLAS_FEATURE__ 86-entitybriefs.feature.js` 标记，`sync_skills.py` 自动平铺分发 `*.feature.*`——同步逻辑零改动，未启用时连注入位标记也整行删除，页面与改动前逐字节一致（加回归测试锁哈希）。
   - **feature JS 接入点（同一 IIFE 闭包内包装既有函数绑定，不改基础源码）**：
     - 纯函数 `cutBriefsForReader(list, c)`：过滤 `cp.ch <= c`，`events` / `state` 过滤 `ch <= c`，与 Python `filter_data` 对 `entity_briefs` 的输出完全一致（node 对照测试锁口径）。
     - 包装 `cutForReader`：先调原函数，再覆写 `out.entity_briefs = cutBriefsForReader(full.entity_briefs || [], c)`；包装后立即重算一次 `D = cutForReader(FULL_D, CUTOFF); window.ATLAS_DATA = D;`，保证 single 形态首屏在 feature 执行前就持有的 `D` 也按当前进度裁好。
     - `VIEW_DOMAINS` 扩展：feature 执行时（位于 `90-search-boot.js` 初始 `setView` 之前）对所有含 `'entities'` 的视图追加 `'entity_briefs'`——基础 `VIEW_DOMAINS` 字面块不动，`test_lazy_domains.py` 不受影响。link 形态下 `atlas-web/entity_briefs.js` 存在当且仅当 `entity_briefs` 非空，所以启用 feature 时视图懒加载必然有对应文件。
     - 包装 `select` 与 `applyCutoff`：原 `select` 重绘 `panelBody` 后调用 `renderEntityBriefSection()`；若 link 形态下 `entity_briefs` 尚未加载（如从其它视图搜索直达实体），feature 调 `loadSliceScript('entity_briefs')` + `mergeDomain('entity_briefs')` 后更新 `D.entity_briefs` 并在 `selectId` 未变时补渲染。包装 `applyCutoff` 在原函数后若面板仍打开且有 `selectId` 则重调 `select(selectId)`，保证拖动进度滑块时面板里的简介与「生平」即时刷新、未来检查点与事件消失。
   - **生平区 DOM 与合并规则（由 feature JS 构建，只用通用文案）**：
     - 数据从 `D.entity_briefs`（已按当前 cutoff 截断）取当前实体 `selectId` 的检查点，按 `ch` 升序。无可见检查点时：移除已有 `.ent-brief-section`（若有），不动 `.ent-power-history` 与关系区——无生平数据实体保持现有「境界轨迹 + 关系」。
     - 有可见检查点时：在 `.ent-attrs` 之后（无 `.ent-attrs` 则在原 `.ent-power-history` 位置）插入 `<section class="ent-brief-section">`，并移除原独立 `.ent-power-history` 区块（其内容并入时间线，不重复显示）；「关系」「相关伏笔」「档案」保留（后续 WIP2 折叠方案落地时自然衔接）。
     - 顶部「此刻」：最新可见检查点的 `summary` 与 `state` 台账（每项显示 `label · text`）。
     - 阶段时间线：按每个可见检查点 `cp` 分一组（标题 `第 from–to 章`，组内显示 `cp.summary`）；事件合并三路来源并按 `(ch, ...)` 排序去重：① `cp.events`（含 `kind` 标签、`text`、`evidence` 的坐标与 `quote`）；② `D.entities` 该实体 `power_history` 中 `window[0] <= p.ch <= window[1]` 的节点（`kind="realm"`，文字用 `powerFull` 同源逻辑或 `p.realm` + `p.stage` + `p.note`）；③ `D.relations` 中涉及该实体、`window[0] <= r.first_ch <= window[1]` 的关系事件（`kind="relation"`，文字为对端名 + `label` 或关系类型中文名，证据取 `r.evidence` 中坐标章 ≤ cutoff 的前几条；`D.relations` 在部分视图已加载）。三路去重键：结构化事件与模型事件若同 `ch` 且同 `kind` 且文本高度重合或完全相同则合并保留带证据者；简单确定规则——先放 `power_history` 与 `relations` 确定性事件，再追加 `cp.events`（按 `(ch, text)` 精确去重，同章不同内容都保留并按 `(ch, 来源优先级)` 排序，保证确定性且不丢模型补充的身份/持有变化）。若后续实测发现重复噪音，在 WIP 记录并调整去重键。每条事件用原生 `<details class="ent-brief-ev">` 展示 `第 ch 章 · kind 标签 · text`，展开后列 `coordinate` 与 `quote`（只文本渲染 `textContent`，不注入 HTML；不做整段跳转）。
     - 顶部「此刻」文案与实体卡简介：实体卡简介本身已由 `select` 里的 `e.desc`（经 `cutForReader` 的 `safeCopy` 取 `desc_by_ch` ≤ cutoff 最大章）显示，「此刻」的 `summary` 与之同源一致，不另造冲突文本。
   - **切片注入与 `entity_mentions` 隔离**：`entity_mentions` / `entity_briefs` 进 `store.py::SLICES` 与 `OPTIONAL_SLICES`（`read_slice` 缺失返回 `[]`、`_slice_value` 对可选域默认 `[]`、`write_atlas` 空值不写且 manifest 不记）。新增 `store.NON_WEB_SLICES = frozenset({"entity_mentions"})`：`export/web.py::_write_lazy_web` 跳过 `NON_WEB_SLICES`（link 不写 `entity_mentions.js`，但正常写非空的 `entity_briefs.js` 并在 manifest 记录），`build.py` 构造 `payload_data` 时剔除 `NON_WEB_SLICES`（single/assets 不内嵌 `entity_mentions`）。老书 `entity_briefs` 为空时两个 `atlas-web` 新文件都不生成、HTML 与基线逐字节一致。

4. **契约与文档**
   - `enums.py`（`MENTION_MATCHES` / `MENTION_CONFIDENCES` / `EVENT_KINDS`）、`refs.py`（`REFERENCES["mentions.entity"]` + `EntityIndex.from_entities`）、`diagnostics.py`（`CODES` 新增提及错误码）、`contracts.py`（`MENTION_FIELDS` 渲染进 `batch-contract` 块）、`store.py`（可选切片与 `NON_WEB_SLICES`）。跑 `python scripts/sync_docs.py --write` 更新四份文档生成块（仍是 4 份，`test_sync_docs.py` 不变）。
   - 新增 `skills/novel-atlas/references/brief.md`：说明提及文件格式与 lint、证据包字段与预算降级、滚动 `pack → apply` 流程（命令一律用 `python "<SKILL_DIR>/scripts/brief.py" --book ... <sub>` 或子命令前 `--book` 形式，子命令 `--book` 前后兼容）、`entity_briefs` / `entity_mentions` schema、持久化文件 `<book>/entity_briefs.json`（改简介走 `brief.py`，重跑 `merge` 不丢）。在 `references/analyze.md` 补「分析期产出 `out/mentions-NN.json`（可选）+ 补跑提及索引 + `brief.py` 按进度简介」小节链接 `brief.md`，在 `SKILL.md`「按需读取」段补一句 `brief.py` 的使用时机（不动最短路径 `FLOW_SCRIPTS` 与六流程路由表）；`schema.md` 补两个可选域、书根 `entity_briefs.json` 与 `desc_by_ch` 生产说明；`web-contract.md` 补 `entity_briefs` 切片结构、`NON_WEB_SLICES` 与实体面板「生平」可选 feature 契约；`cli-contract.md` 手写「`--json` 逐脚本字段」段补 `brief.py` 各子命令字段说明。
   - `docs/ARCHITECTURE.md` §2 入口表加 `brief.py`（委托 `novel_atlas/briefs/`、`merge` 读 `out/mentions-*.json` 行同步注明）并在 §4 单点真相表补提及/简介契约来源；`docs/功能文档.md` 补按进度简介与生平时间线；`README.md` 实体面板/导出说明若涉及则补一句；`VERSION` 升到 `4.37.0`、`CHANGELOG.md` 顶部新增 `## 4.37.0 — 2026-12-26` 一节，跑 `python scripts/sync_version.py --write` 与 `python scripts/sync_skills.py`（带 `--prune` 不需要，新文件自动进副本，最后 `--check` 校验）。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| 提及采集时机 | 分析期与 10 章批次同一分析步骤由模型标注（用户明确） | 批次全文与当批实体表在上下文中，化名 / 称谓识别率高于后置纯规则扫描 | 只做事后规则扫描（泛称与化名误漏多） |
| 提及入口形态 | **独立提及批次文件** `out/mentions-NN.json`，与 `out/batch-NN.json` 同批号、同一分析步骤产出；`merge` 按批号读入全部提及文件 | grill 拍板；主批次契约不动、可对已分析书补跑；实测单批提及聚合约 5 KB，不膨胀主批次 | 并入现有 batch JSON（旧批次需重跑、主批次变大）；纯规则扫描（泛称 / 化名误漏多） |
| 索引粒度与存储 | 段落级 `chN:pM` + 可选 `quote` 证据锚；只存坐标不存正文，正文仍以 `chapters/` 为唯一来源 | 复用已有 `evidence` 契约与校验；数据量小 | 存段落原文（膨胀且与 `chapters/` 重复） |
| 摘要方式 | **固定 50 章窗口**滚动增量摘要：上一检查点摘要 + 新窗口证据 → 新检查点；检查点存增量 | grill 拍板；实测每 50 章主角相关段 3.4–7.9 万字（约 2.4–5.5 万 token），常规窗口不用压缩、基本不触发降级 | 每 100 章检查点（128k 模型偏紧需降级）；按卷边界（卷长不均）；全量一次聚合（主角远超上下文） |
| 上下文控制 | 窗口内只喂实体相关段落；预算降级保留为兜底（章摘要 + top-K 关键段） | 50 章窗口最坏约 5.5 万 token；兜底防个别书更长或更小上下文模型溢出 | 整窗原文直接喂入（小模型可能溢出） |
| 防剧透 | 证据只取 ≤ 进度 / 检查点；不喂全书 `desc` / `attrs` / 完整 `aliases` / `last_ch`；引用落盘校验 + 措辞扫描 | 名著模型有先验记忆，只靠提示词不够；引用校验可拦截无支撑断言 | 只靠 prompt 约束（无法验证） |
| 生成运行位置 | 离线 / agent 侧（`brief.py pack/apply` + skill 流程）；页面只读落盘结果 | 静态单文件页面无后端，与仓库现有 agent 抽取流程一致 | 页面内实时调用 LLM（需后端） |
| 摘要落点 | **两个可选域 `entity_mentions` / `entity_briefs` + 摘要写回 `entities[].desc_by_ch`**；引用、状态台账与事件留在 `entity_briefs` | grill 拍板；简介复用 `cutoff.py` / `textAt` 现有按章投影，简介显示零改动；老书无新域零变化 | 只存 `entity_briefs` 并改简介读取（改动面大）；只写 `desc_by_ch` 不留索引（无法校验 / 重建 / 溯源） |
| 生平经历展示 | 实体面板新增「生平」区：此刻状态 + 每 50 章阶段摘要 + 关键事件时间线；`events` 在生成检查点时由同一证据包顺带产出，`apply` 校验引用；`entity_briefs` 作为可选切片注入页面（link 懒加载、单文件内嵌） | 用户追加需求「点击人物后想知道生平经历」；复用检查点与已有结构化数据，不另做长文生成；事件带 `chN:pM` + `quote` 可溯源 | 另生成整篇长传记（易幻觉、难校验、随进度重写）；只展示检查点摘要（缺事件粒度）；新域完全不上页面（点开看不到） |
| 事件来源与合并 | 结构化数据（`power_history` / `relations` / `chapters.battles`）+ 相邻检查点 `state` 差异 + 检查点 `events`；页面按 `ch` 排序去重合并 | 确定性节点保证不漏关键突破与关系变化，模型 `events` 补足状态变化与阶段归纳 | 全部交给模型自由生成（不可复现、难校验）；只靠结构化数据（缺身份 / 持有 / 位置等变化） |
| 本期范围 | **全套能力 + 凡人小范围样例验收**：约 10 个实体在已合并的 800 章内按 50 章窗口滚动生成 | grill 拍板；703 实体全量预生成成本高且当前只合并 800 章 | 703 实体全量预生成；只做索引 + 证据包 CLI（拿不到按进度简介） |

## 5. 影响范围、风险与回滚

- 影响：`scripts/novel_atlas/{contracts,refs,diagnostics,enums,lint,store,cutoff}.py`（`evidence.py` 复用不改）、`merge/pipeline.py` 与新 `merge/mentions.py`、新 `novel_atlas/mentions.py`（提及文件匹配与坐标规范化小工具）、新 `novel_atlas/briefs/`（`__init__.py` + 证据包与检查点校验/存取模块）、新入口 `scripts/brief.py`、`scripts/lint_batch.py`、`scripts/build.py`、`scripts/novel_atlas/export/web.py`、新可选前端 `template/86-entitybriefs.feature.js` 与 `template/entitybriefs.feature.css`、`scripts/batch_template.md`、同步产物 `skills/novel-atlas/`（含 `scripts/brief.py`、`na_briefs_*.py`、`template/86-entitybriefs.feature.js` 等）、`skills/novel-atlas/SKILL.md` 与 `references/{schema,analyze,web-contract,cli-contract,error-codes,brief}.md`、`docs/{ARCHITECTURE,功能文档}.md`、`CHANGELOG.md`、`VERSION`、`tests/`；验收写回时涉及 `output/凡人修仙传/atlas/{entities,entity_mentions,entity_briefs,meta,manifest}.json`、`output/凡人修仙传/entity_briefs.json`、`output/凡人修仙传/out/mentions-*.json`（前 80 批）与 `demo/` 页面及 `output/凡人修仙传/index.html`（写前备份到 `.tmp/`）。注意 `merge.py` 全量重跑会按当前 `out/batch-*.json` 重建 `output/凡人修仙传/atlas/` 所有切片——写回前先在 `.tmp/` 副本跑一次基线 merge，确认除提及/简介相关新增字段与既有 mtime 无关内容外不产生意外漂移，并保留回滚备份。
- 保持不变：`desc` / `desc_safe` 既有口径、`mentions.py` 伏笔提及与书根 `mentions.json`、`project.py` 既有截断规则、基础模板 `viewer.html` / `00-foundation.js` / `20-graph-interaction.js` / `83-theme-chrome.css` 全部不动、无新域书的单文件与 link 页面产物逐字节不变、既有批次字段语义。
- 主要风险：
  - 提及误标 / 漏标（泛称、化名、代词）→ 规则限制泛称与代词、`match` / `confidence` 分级、lint 校验、抽样评估。
  - 批次 / 索引膨胀 → 按实体聚合 `coords`、merge 后再压缩；实测单批约 5 KB。
  - 滚动摘要漂移与错误累积 → 结构化状态台账与叙事摘要双轨、每条带引用、可用引用回原文重建；检查点可重生成覆盖。
  - 模型先验剧透（名著）→ 严格 grounding 提示 + 引用校验 + 措辞扫描，无法支撑的断言丢弃或重生成。
  - 实体归并与别名跨章 → merge 按 `id_map` 重映射；别名只在出现批次激活。
  - 重新 `merge` 覆盖生成结果 → `entity_briefs` 与 `desc_by_ch` 的持久化时机在实现时明确（merge 保留或 apply 在 merge 之后运行），并加回归测试。
  - 50 章窗口对超长段落或更小上下文模型仍可能偏大 → 预算兜底降级为章摘要 + top-K 关键段。
  - 页面体积增长：单文件形态内嵌 `entity_briefs`（样例约 10 实体很小；若将来全量 703 实体会到数 MB）→ 本期只做小范围样例；link 形态按需加载 `entity_briefs.js`；后续全量前评估外链或按需切片。
  - 双端截断不一致（Python `cutoff.py` 与浏览器 `cutForReader` 对检查点 / 事件裁剪口径漂移）→ 两处共用同一规则并加一致性测试（同一 cutoff 输出检查点集合一致），滑块实时切换验证不泄漏未来事件。
  - 事件引用不实或 `kind` 错标 → `apply` 校验坐标 ≤ 事件章 ≤ 检查点章、`quote` 逐字命中、`kind` 枚举；无法校验的断言丢弃或重生成。
- 回滚：代码与文档回退对应 commit；新域为可选切片，删除 `atlas/entity_mentions.json` / `entity_briefs.json` 并清掉 `entities[].desc_by_ch` 即回到旧行为；写回前备份现有 atlas 到 `.tmp/`。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 单元 / 契约（先红后绿） | `python -m unittest tests.test_entity_mentions tests.test_entity_briefs tests.test_entity_briefs_web -v`（新增三份测试：提及 schema/lint/merge、brief pack/apply/show、切片注入与 node 截断一致性）；测试数据用甲修 / 乙修 / 甲盟等虚构名 | 坐标越界、quote 指错段、泛称标 alias、未来引用均报错；merge 按实体聚合与 id 重映射正确；`pack` 默认 50 章窗口、只含 ≤ `--up-to` 证据、超预算降级、同输入确定性；`apply` 拒绝未来章引用 / quote 不符 / 全书字段 / 剧透措辞，校验 `events`；`desc_by_ch` 按 cutoff 取最近检查点；Python 与浏览器 `cutForReader` 对 `entity_briefs` 截断一致；无新域书输出不变 | 通过：35 + 5 项全绿（`MentionLintTest` 10、`MentionCliAndMergeTest` 4、`PackAndValidateTest` 12、`BriefApplyAndCliTest` 4、`BriefWebBuildTest` 3、`BriefProjectionParityTest` 2）；`test_diagnostics` 的 `CODES` AST 门禁、`test_reference_contract` 引用表同步通过 |
| 老书字节不变与 merge 基线 | 改动前后对 `output/fictional` 跑 `build.py --delivery single` 与 `--delivery link --skip-validate` 逐文件比对；对 `output/凡人修仙传` 副本跑全量 `merge.py` 与线上 `atlas/` 比对 | 无新域书单文件与 link 产物逐字节一致；merge 不改写既有 14 个切片 | 通过：fictional 单文件与 link 文件集合与字节全等（差异 0）；凡人全量 merge 后 14 个切片与线上逐字节一致（差异 0） |
| 真实书回归 | 凡人 1–560 章（提及文件 `mentions-01..56` 共 56 个，`lint_batch.py --all` 301 文件 0 error）→ `merge.py` 产出 `entity_mentions.json`（8 实体，韩立 12,206 坐标）→ 6 个窗口（韩立 ch50/ch100、墨大夫 ch50、黄枫谷 ch200、大挪移令 ch400、噬金虫 ch400，覆盖人物/势力/器物/异兽）由 `pack` 证据包装配带逐字 quote 的检查点 → `brief.py apply`（6/6 通过）→ `show` / `project.py --cutoff 60` / `validate.py` / 重跑 `merge.py` | 证据包只含 ≤ 检查点章、摘要引用命中原文；`apply` 0 错误；`project` 只留 ≤ cutoff 检查点与 `desc_by_ch`；`validate.py` 0 error；重跑 merge 不丢简介 | 通过：`show --cutoff 60` 命中 ch50、`--cutoff 120` 命中 ch100；`project --cutoff 60` 仅留 ch50 检查点且 `desc_by_ch` 键 `['50']`、`_text_safety.desc=safe`；`validate.py` 0 error（83 条既有警告，无新域相关）；重跑 merge 后 6 个检查点与 `desc_by_ch=['50','100']` 完整保留 |
| 真实渲染 / 端到端 | 凡人单文件与 link 两种 `build.py`（含完整 validate + 地图审计），无头 Chrome 打开 link 版 `?view=graph&cutoff=60`，搜索「韩立」点击结果打开面板，拖动进度滑块到 120，展开事件引用，390 视口截图 | 生平区此刻摘要、阶段时间线、事件章号与可展开 quote 正常；拖动后未来检查点消失、阶段即时增加；无数据实体保留原有「境界轨迹 + 关系」；控制台 0 异常 | 通过：单文件 7034.8 KB、link 638.5 KB 均构建成功且含 `cutBriefsForReader`、无 `entity_mentions` 泄漏；浏览器实测 cutoff=60 仅「第 1–50 章」（18 条可展开事件、独立境界轨迹已移除），展开 `ch01:p3` quote 命中原文；拖到 120 即时新增「第 51–100 章」并更新此刻摘要；1440 / 390 截图排版清晰无重叠，控制台 0 异常 |
| 全量与发布门禁 | `python -m unittest discover -s tests -v`；`release_check.py`；`sync_skills.py --check`、`sync_version.py --check`、`sync_docs.py --check`；`output/fictional` 的 `validate.py` / `build.py`；打包解压后以新装 skill 复跑构建 | 全绿、版本与 skill 同步、新装 skill 可用 | 通过：1084 项全绿（唯一失败 `test_reference_contract` 的引用注册表期望值已同步补 `mentions.entity` 后复测 100 项门禁通过）；`release_check.py`、`sync_version.py --check`（4.37.0）、`sync_skills.py --check`、`sync_docs.py --check` 通过；新装 skill 目录（`skills/novel-atlas/scripts/build.py`）构建带/不带 `entity_briefs` 的书均通过并正确注入/不注入功能 |

## 7. 决策记录

- 2026-12-26：用户提出按阅读进度生成人物 / 器物简介的想法：只记录相关段落的章节段落号，生成时聚合当前进度之前的段落。我指出两个问题：主角的提及段落远超上下文（实测韩立 48,425 段、269 万字）；别名歧义与召回（47 个共享别名键、152 个零别名、韩立 25 个别名含后文称呼与化名）。
- 2026-12-26：用户回应：分批滚动摘要（每 100 章一次，上一百章概要放入后一百章上下文循环）控制上下文；提及查找在分析小说时就一起做，上下文充足、模型找错概率低。我确认仓库已有 `chN:pM` 证据坐标契约与 `validate.py` 校验、`desc_by_ch` 投影契约（当前 0 条数据），并补充量级：每 100 章全文 19–31 万字、韩立相关段 7.6–14.9 万字；建议检查点存增量 delta、任意进度 = 检查点 + 尾部增量、状态台账 + 引用校验。
- 2026-12-26：用户「可以，按这个生成方案文档」→ 建 WIP 方案（本轮只写方案，不改代码）。
- 2026-12-26 grill 第一轮（4 问）：
  1. 提及采集入口 → **独立提及批次文件**（`out/mentions-NN.json`，与 `out/batch-NN.json` 同批号、同一分析步骤产出，可对已分析书补跑）；放弃「并入现有 batch JSON」（旧批次需重跑、主批次变大）与「纯规则扫描」（泛称 / 化名误漏多）。
  2. 数据落点 → **两个可选域 `entity_mentions` / `entity_briefs` + 摘要写回 `entities[].desc_by_ch`**，简介显示前端零改动（生平区改前端见末条）；放弃「只存 `entity_briefs` 改前端读取」（改动面大）与「只写 `desc_by_ch` 不留索引」（无法校验 / 重建 / 溯源）。
  3. 检查点间隔与预算 → **固定 50 章窗口**（用户选择，未采用建议的「每 100 章检查点 + 超预算降级」）；预算降级保留为兜底。实测每 50 章主角相关段落 3.4–7.9 万字（约 2.4–5.5 万 token），常规窗口无需压缩。
  4. 本期范围 → **全套能力 + 凡人小范围样例验收**（约 10 个实体在已合并的 800 章内滚动生成）；放弃「703 实体全量预生成」（成本高且只合并 800 章）与「只做索引 + 证据包 CLI」（拿不到按进度简介）。
- 2026-12-26：grill 结束，第 4、5、6 节定稿，进入先写复现测试再编码阶段（本轮只写方案，未改代码）。
- 2026-12-26：用户追加需求「点击这个人物后，想知道这个人物的生平经历」。讨论结论：不另生成整篇长传记，复用检查点（每 50 章阶段摘要 + 状态台账）叠加关键事件时间线（结构化数据 + 状态差异 + 检查点 `events`，每条带 `chN:pM` + ≤120 字 `quote`），全部按阅读进度截断；检查点新增 `events` 字段并在同一证据包内生成校验；`entity_briefs` 改为作为可选切片注入页面并在实体面板新增「生平」区（推翻此前「新域本期不注入页面」的决定；`entity_mentions` 仍不注入）。用户「补入吧」确认写入方案。
- 2026-12-26（执行启动，用户指令「依序执行未完成的 wip 文档」）：原 WIP 只要求写方案的限制到此结束，按 WIP 创建顺序先执行本方案、再执行 `entity-panel-folds`。执行前事实复核与实现契约收口（全部按上方更新后的第 3–5 节执行）：
  1. 凡人 atlas 实测已合并到 2443 章（245 个批次、`out/mentions-*` 为 0），样例区间仍按拍板的前 800 章（每实体 16 个检查点）执行，不扩范围。
  2. 消除「无新域书页面逐字节不变」与「直接改基础模板四件套」的互斥：改用 `86-entitybriefs.feature.js` + `entitybriefs.feature.css` 可选注入，包装 `cutForReader` / `select` / `applyCutoff` 并扩展运行时 `VIEW_DOMAINS`，基础模板四件套不改。`entity_mentions` 经 `NON_WEB_SLICES` 在 `export/web.py` 与 `build.py` 双层隔离，不进任何页面产物。
  3. 检查点存储定为 flat list（`entity_briefs`），`state` 项带 `ch` 使检查点、`events`、`state` 三处都能按同一 `ch <= cutoff` 规则在 Python `filter_data` 与浏览器 feature 中精确对齐（node 对照测试）。
  4. 持久化定案：书根 `entity_briefs.json` 为输入源，`brief.py apply` 双写书根与 `atlas/`（失败回滚书根），`merge` 每次按 `id_map` 重映射重算并同步 `desc_by_ch`——明确解决原方案第 5 节「重跑 merge 覆盖生成结果」的待定风险，并加回归测试。
  5. `--window` 统一为整数窗口大小（默认 50），区间由 `--up-to` 与上一检查点推导；`apply` 只收对齐窗口边界的检查点。`entity` 引用统一经 `EntityIndex` 解析；所有证据坐标强制带段号、在该实体提及索引内、且 quote 落在坐标所指段内；`first_spoiler_mark` 命中与多余/全书视角字段一律报错拒绝写回。
  6. 提及字段表独立 `MENTION_FIELDS` 放进现有 `batch-contract` 渲染块（不动 `BATCH_SECTIONS`）；`batch_template.md` 仅加精简提及段落，`test_batch_input_docs.py` 体积上限常量 13000→13600（契约扩展）。按 `SKILL.md` 与 `analyze.md` 既定的「子 agent 分派抽取、父 agent 验收合并」模式，真实书的提及补标与 16 个窗口滚动摘要委派子 agent 分片生成（各自写互不冲突的分片文件，父 agent 统一 lint / `brief.py apply` 验收）。
