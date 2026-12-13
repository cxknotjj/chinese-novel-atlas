# 伏笔归并后的 id 映射接到章节引用上

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-13 |
| 所属模块 | scripts |
| 需求来源 | bug.md #77（上一轮结下的边界），用户「接下来修那个」 |

## 1. 原始诉求

> #77：伏笔按内容相似度归并（`sim > 0.62`），保留先出现那条的 id；后一批写的 id 就消失，章节里指向它的 `new_foreshadows` 被 `merge/cleanup.py` 剔除。同一 id 在不同批次指两件事时，merge 拆出 `_2` 后缀，章节引用仍指向基 id，落到了另一个伏笔上。

上一轮把「伏笔 id 映射」记为 55 方案的边界，理由是它会改 merge 产物、影响面单独评估。本轮补三件事：产出映射、章节重映射、跨批报「同表同 id 内容不一致」。

## 2. 目标与边界

**目标**

- `merge_foreshadows` 能给出「批次里写的 id → 最终 id」的映射（和 `merge_entities` 的 `with_names` 同一用法：默认不返回，`with_map=True` 时返回）。
- `merge_chapters` 用它重映射 `new_foreshadows`：本批能查到的 id 改写成最终 id，查不到的保持原样交给 cleanup。
- `check_cross_batch` 对「同一伏笔 id 在不同批次指不同内容」给 warning（不是 error）。
- 引用契约不变：`new_foreshadows` 仍只认本批显式 id。

**非目标**

- 不把「同 id 不同内容」升级成 error：该书现有 24 处，判 error 会让真实书无法合并（跨批错误不能用 `--allow-lint-errors` 跳过）。数据修完再单独升级。
- 不改伏笔归并算法与 `sim` 阈值；不改 `content`、`thread` 的写法。
- 不动 `mentions.json`（它按最终 id 挂轨迹，merge 之后才生成）。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| 归并只保留先出现的 id | `merge/foreshadows.py:29-43`：命中相似条目就只补字段，丢掉 `f["id"]` | 后来批次的 id 在产物里不存在 |
| 章节引用没有映射 | `merge/chapters.py:54-56` 只处理 `new_entities`；`new_foreshadows` 原样带出 | 断链只能靠 cleanup 事后剔除 |
| 剔除不报 | `merge/cleanup.py:13` | 上一轮已补打印；但被剔除的本身仍不可见 |
| 同 id 不同内容没有检查 | `check_cross_batch` 只查跨表重名、地点/实体 id 冲突 | 24 处（《蛊真人》实测）只能靠人工发现 |

事实与推断：《蛊真人》421 条 `new_foreshadows` 都指向最终存在的 id，且不同 id 之间没有相似度 >0.62 的对（上一轮实测），所以映射在本轮是恒等，产物应逐字节不变。待实测确认。

## 4. 方案

1. `merge_foreshadows(batches, taken_ids=None, with_map=False)`：给每个 pool 条目记录落到它身上的原始 id；分配最终 id 时用 `setdefault` 建 `id_map`（先出现的占位，与实体 `id_map` 同一顺序口径）。`with_map=True` 返回 `(out, id_map)`。
2. `pipeline.merge_book`：调换顺序——先 `merge_foreshadows(with_map=True)`，再 `merge_chapters(..., foreshadow_map=...)`（章节不依赖伏笔，反过来才依赖）。
3. `merge_chapters`：按批次记下本批的伏笔 id 集合；`new_foreshadows` 命中本批就查映射，否则原样保留。与 lint 的「本批」范围一致。
4. `check_cross_batch`：收集 `id → {content}`，多内容时 warning，文案带 id、条数与改法（给其中一条换 id）。不打印完整 content（长度与措辞会漂）。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| 返回值形态 | `with_map=True` 才返回二元组 | 与 `merge_entities(with_names=…)` 一致，`catalog.py` 与既有测试不用改 | 一律返回二元组：4 处调用全要改 |
| 同一 id 落到两个 pool 条目 | 映射取先出现的那条（`setdefault`） | 与 merge 分配基 id 的既有行为一致；后一条已被 `_2` 区分，引用本来就指不清 | 报错拒绝：会让脏数据无法合并 |
| 跨批检查级别 | warning | error 会挡住《蛊真人》（24 处），跨批 error 又不能跳过 | error：数据修完前不可用 |
| 章节侧范围 | 仍限本批 | 与 `REFERENCES` 一致，不让 merge 比 lint 宽 | 全局可解析：分叉复现 |

## 5. 影响范围、风险与回滚

- 影响：`merge/foreshadows.py`、`merge/chapters.py`、`merge/pipeline.py`、`lint.py`（跨批检查）、`tests/`；文档补 `schema.md` 的引用说明。
- 保持不变：引用契约、错误码、命令行、`atlas/` 结构；干净书的产物。
- 主要风险：
  - 映射顺序写反（后出现的覆盖）→ 与实体 `id_map` 的 bug 39 同类，用「同 id 两条内容」用例锁住；
  - 调换 merge 顺序后 `taken_ids` 变化 → 伏笔仍只避让实体 id，地点/概念在之后，顺序无影响；
  - 跨批 warning 在真实书从 55 涨到 79 条 → 属预期，写进 CHANGELOG。
- 回滚：单个提交；无数据迁移。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 单元 / 契约 | `.\.venv\Scripts\python.exe -m pytest tests -q` | 全量通过；新增映射、章节重映射、跨批 warning 用例 | 通过：657 passed / 602 subtests；新增 8 条（`tests/test_foreshadow_id_map.py`） |
| 真实书回归 | 《蛊真人》副本重跑 `merge` / `build` | `atlas/`、`site/index.html` 与改动前逐字节一致；warning 多 24 条 | 通过：`atlas/` 全文件、`merge-log.json`、`progress.json` 一致，`site/index.html` 4,542,027 字节一致；`lint_batch --all` 0 错误 · 192 警告（原 168）· 跨批 79（原 55），多出的正是 24 条同 id 不同内容 |
| 重装验证 | `sync_skills.py --check` → 解压 zip 复跑 `lint_batch --all` | 指纹零漂移，入口可用 | 通过：指纹 `6a0d0ea98e8f`（缺 0 · 旧 0 · 余 0）；解压后 `lint_batch --all` 与仓库运行同 summary（0 错误 · 192 警告 · 跨批 79） |

## 7. 决策记录

- 2026-12-13：用户「接下来修那个」指 #77；按方案三件事落地，跨批冲突先给 warning。
- 2026-12-13（书面自审）：`catalog.py` 不传 `with_map`，保持原返回；映射只在 merge 管线里用。
- 2026-12-13：`merge_book` 里把 `merge_foreshadows` 提到 `merge_chapters` 之前——章节要用它的映射，反过来不依赖。
- 2026-12-13：真实书的映射实际是恒等（0 条章节引用被改写，`atlas/` 逐字节一致）；本轮可见变化只有新增的 24 条跨批提示。
- 2026-12-13：同 id 不同内容判 warning 而非 error，理由写在第 4 节「关键决策」；升级成 error 只需改 `report.warn` 一行，但要等这 24 处数据先改 id。
