# 生平检查点改为纯 50 章叙事概要：去掉关系/境界流水与原文 quote

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-26 |
| 所属模块 | scripts |
| 需求来源 | 用户 2026-12-26 对截图的原话反馈（见第 1 节） |

## 1. 原始诉求

> 你这些的什么玩意？？？我让你写生平的意思是隔五十章写一下这五十章，他都经历了什么，写个概要。你把关系写进去干锤子。而且你还把对应的原文段落塞进数据干锤子。浪费上下文吗？

背景：4.37.0 落地的 `entity_briefs` 把检查点做成了「`summary` + `state` 台账 + `events` 关键事件时间线（每条带 `{coordinate, quote}`）+ `citations`」，前端 `mergeBriefTimeline` 又把 `power_history`、`relations` 合并进时间线并渲染可展开的原文 `quote`。用户截图（韩立「第 1–50 章」下铺满「第 1 章 关系 韩父·父子」「第 6 章 修为 炼气一层…」等条目）明确指出两处偏离：

1. 生平应是**每 50 章一段「这五十章经历了什么」的叙事概要**，不是关系/境界的结构化事件流水；
2. 落盘数据与页面**不得塞原文段落 / `quote`**，避免上下文膨胀——这与用户最初诉求「只记录章节段落号，生成时临时聚合段落写概要，概要本身不带原文」一致。

本方案替代 `design/scripts/20261226-entity-briefs-by-progress.active.md`（改为 SUPERSEDED）；`20261226-entity-panel-folds.active.md` 的三区折叠保持不变。

## 2. 目标与边界

**目标**

- 检查点 `entity_briefs` 每项收敛为 `{entity, ch, window, summary, coords}`：`summary` 是该 50 章窗口内「经历了什么」的叙事概要；`coords` 可选，只存相关段落号 `chN:pM`（不含正文）。**不含 `quote` / `events` / `state` / `citations` / `mode`**。
- 生平区按 50 章分组展示阶段概要文字；不再合并 `relations` / `power_history`，不再渲染事件条目与可展开原文。关系与境界轨迹留在原有分区（受 WIP2 折叠管理）。
- `brief.py pack` 仍临时把窗口相关段落原文装进证据包给生成模型读（生成概要必需），但**不落盘到 atlas / 页面**；`apply` 落盘纯概要。
- 保留按阅读进度截断（Python `cutoff.py` 与浏览器 `cutBriefsForReader` 对 `ch <= cutoff` 一致）与防剧透词表校验。

**非目标**

- 不改 `out/mentions-NN.json` 与 `entity_mentions`（本就只存坐标与匹配类型，无正文）。
- 不改三区折叠、改不改 `desc_by_ch` 简介投影契约（`desc_by_ch[str(ch)] = summary` 仍生效，见下）。
- 不引入后端或实时生成；不预生成全书实体。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| 生平区铺满关系/修为流水 | 用户截图「第 1–50 章」下 20+ 条「第 N 章 关系 … / 修为 …」 | `86-entitybriefs.feature.js::mergeBriefTimeline` 把 `relations`/`power_history` 合并进事件列表 |
| 数据与页面塞入原文 quote | `entity_briefs[].events[].evidence[].quote`、`citations[].quote`、`state[].evidence[].quote`；页面 `<details class="ent-brief-ev">` 展开 quote | 落盘 `entity_briefs.json` 与 `atlas-web/entity_briefs.js` 随检查点膨胀，违背「只存段落号」 |
| 分析期索引本就无正文 | `out/mentions-NN.json` 与 `atlas/entity_mentions.json` 只有 `coords` + `match`/`confidence` | 提及层无需改，问题只在检查点与页面 |
| 本轮真实书样例带 quote | `output/凡人修仙传/entity_briefs.json` 6 个检查点每个含 `state`/`events`/`citations` 与 quote | 需按新 schema 重写这 6 个检查点并清理对应原文 |

## 4. 方案

1. **检查点 schema（单一真相）**：`{"entity": eid, "ch": int, "window": [from, to], "summary": str, "coords": ["chN:pM", ...]}`。`summary` 必填非空、无 `first_spoiler_mark` 命中、不含全书视角字段；`coords` 可选，元素为合法 `chN:pM` 且章号 `<= ch`；`ch` 为对齐窗口边界（`window=[from,to]`、`to==ch`、`size=to-from+1`、`ch%size==0`）。`apply` 拒绝任何未声明键（含 `desc`/`attrs`/`aliases`/`last_ch`/`quote`/`events`/`state`/`citations`），失败整体原子不写。
2. **`brief.py pack`**：证据包保留 `entity`（只含 `id/name/type/first_ch`）、`up_to`、`window`、`window_size`、`is_checkpoint`、`mode`、`budget_chars`、`passage_chars`、`total_passage_chars`、`omitted_passages`、`previous`（上一检查点 `summary`，供衔接）、`passages`（窗口内相关段落原文，仅临时供生成模型读）、`chapters`（窗口章节摘要）。**移除 `power_history`/`relations`/`battles` 结构化事件注入**，让概要纯粹由相关段落与章摘要生成；预算降级 `digest` 逻辑不变。
3. **`brief.py apply`**：校验通过后原子写书根 `entity_briefs.json` 与 `atlas/entity_briefs.json`（仅纯概要 + 段落号），并同步 `entities[].desc_by_ch[str(ch)] = summary`；`merge` 仍从书根读回按 `id_map` 重映射，重跑不丢简介。
4. **`cutoff.py`**：`entity_briefs` 只按 `cp.ch <= cutoff` 过滤检查点（不再有 events/state 子项）；`entity_mentions` 坐标裁剪不变。
5. **前端 `86-entitybriefs.feature.js`**：删 `mergeBriefTimeline`；生平区改为 `<section class="ent-brief-section">` 下按检查点升序的 `<div class="ent-brief-stage">`（`第 from–to 章` 标题 + `summary` 段落），纯 `textContent`；**不再移除 `.ent-power-history`**，关系/境界轨迹/伏笔保持原分区与折叠；`cutForReader` 包装、`select`/`applyCutoff` 包装、`VIEW_DOMAINS` 追加、懒加载逻辑不变。`entitybriefs.feature.css` 只留阶段概要排版。
6. **文档与样例**：`references/{brief,schema,web-contract}.md`、`docs/功能文档.md`、`CHANGELOG.md`、`VERSION` 同步；把 `output/凡人修仙传` 现有 6 个检查点按新 schema 重写为纯概要，重跑 merge 与新装 skill 重建页面。
7. **测试**：更新 `tests/test_entity_briefs.py`、`tests/test_entity_briefs_web.py`（去掉 events/state/citations/quote/timeline 相关断言，改验纯概要校验、无 quote 落盘、页面无事件与原文、Python/浏览器截断一致）。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| 生平内容形态 | 每 50 章一段叙事概要（阶段列表） | 用户明确「隔五十章写一下这五十章他都经历了什么，写个概要」 | 结构化事件时间线、关系/境界流水 |
| 原文 quote | 不落盘、不渲染；仅 `pack` 临时供生成 | 用户明确「别把原文段落塞进数据、浪费上下文」；契合最初「只存段落号」 | 每条结论带 `evidence` 与展开原文 |
| 关系/境界分区 | 保留原有分区（受 WIP2 折叠） | 用户只反对把它们塞进生平，不是不要这些分区 | 从生平移除独立 `.ent-power-history` 的旧逻辑 |
| 简介投影 | `desc_by_ch[str(ch)] = summary` 不变 | 复用现有 `textAt` 按进度显示，零额外改动 | 另造简介读取逻辑 |

## 5. 影响范围、风险与回滚

- 影响：`scripts/novel_atlas/briefs/core.py`、`scripts/brief.py`、`scripts/novel_atlas/cutoff.py`、`template/86-entitybriefs.feature.js`、`template/entitybriefs.feature.css`、同步副本、相关文档、`tests/test_entity_briefs*.py`、`output/凡人修仙传/entity_briefs.json` 与 `atlas/`、`demo/`、`output/凡人修仙传/index.html`。
- 保持不变：`out/mentions-NN.json` 与 `entity_mentions`、三区折叠、`desc_by_ch` 契约、`lint_batch.py`、`merge` 提及聚合。
- 主要风险：旧检查点含多余字段会被新 `apply` 拒绝 → 先迁移样例书检查点再重建；`coords` 若写错章号 → `apply` 校验拦截。
- 回滚：回退对应 commit；新 schema 数据与旧 schema 不兼容，回滚需一并恢复旧 `entity_briefs.json`。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 单元 / 契约 | `python -m unittest tests.test_entity_mentions tests.test_entity_briefs tests.test_entity_briefs_web tests.test_diagnostics -q` | 纯概要检查点通过；含 quote/events/state/citations 被拒；无 quote 落盘与页面；截断双端一致 | 通过：Ran 51 tests OK |
| 真实书回归 | 迁移凡人 6 个检查点为纯概要 → 新装 4.39.0 skill `merge` / `brief show` / `validate` / `build` single + link | 0 error，检查点体积明显缩小，生平区只显示阶段概要 | 通过：merge 1930 实体、validate 83 既有 warning、build single 7025.8 KB、link 634.2 KB；`entity_briefs.js` 10163 → 4165 字节；root/atlas/web 中 `quote`/`evidence`/`events`/`state`/`citations` 全为 False |
| 真实渲染 | 无头 Chrome 打开重建页，搜索韩立看生平区与 1440/390 | 只显示「第 1–50 章 / 第 51–100 章」概要段落，无「关系」「修为」条目、无 quote 展开；境界轨迹/关系保留原分区；控制台 0 异常 | 通过：cutoff=60 `stages: ["第 1–50 章"]`、cutoff=120 `stages: ["第 1–50 章", "第 51–100 章"]`、`detailCount: 0`、`quote: null`、`nowText: null`、`hasPowerHistory: true`、console exceptions 0；截图 `.tmp/wip1-sample/fresh-single-scrolled.png` 肉眼确认为纯叙事概要 |
| 全量与发布门禁 | `python -m unittest discover -s tests -q`；`release_check.py`；`sync_* --check` | 全绿、版本与 skill 同步 | 通过：Ran 1081 tests OK；`sync_version --check` 4.39.0、`sync_skills --check` 指纹 6f5b25c3a110、`sync_docs --check` OK、`release_check` OK |

## 7. 决策记录

- 2026-12-26：用户看截图后指出两处跑偏——生平不应塞关系/修为流水，应每 50 章写一段经历概要；不应把原文 quote 塞进数据与页面（浪费上下文）。据此另起本方案推翻 4.37.0 的检查点 schema 与生平区渲染，旧方案转 SUPERSEDED。
