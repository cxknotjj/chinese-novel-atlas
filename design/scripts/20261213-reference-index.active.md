# 把实体引用解析收进 refs.EntityIndex，lint 与 merge 共用一套口径

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-13 |
| 所属模块 | scripts |
| 需求来源 | bug.md #67（拆分顺序第 1 步） |

## 1. 原始诉求

> #67 引用解析有两套实现，已两次引发口径分叉。lint 的 `KnownRefs` 与 merge 的 `name_map`/`resolve_ref` 各自处理 id、派生 id、唯一正名与歧义，bug 40/51 都是两边口径不一致。建议抽 `novel_atlas/refs.py` 的 `EntityIndex.resolve()`，lint、merge、catalog、validate 共用，并用契约测试锁住四种引用写法。

> 用户确认的执行顺序：68+60（已完成）→ 67 → 66 → 69 → 70 → 71 → 74 → 72 → 76 → 73 → 75。

批次的引用有四种合法写法：手写字面 id、留空 id 后由 `entity_id(name, type)` 派生的 id、唯一正名、以及同名不同类型时的歧义正名。前三种必须解析成同一个实体，第四种必须拒绝解析而不是猜。现在这条判断在 lint 与 merge 各写一遍，改一处忘另一处就会出现「自检放过、合并挂错人」或反过来的假错。

## 2. 目标与边界

**目标**

- 四种引用写法的判定只有一处实现：`novel_atlas/refs.py` 的 `EntityIndex`。
- `lint.check()` 的目录/本批解析、`merge_relations` / `merge_chapters` 的端点重映射都走同一个 `resolve()`。
- `batches.collect_known()` 与 `merge` 的 `resolve_ref()` 两个旧入口消失，不再有两套并行的实现。
- 除极端边角外，所有脚本的输入输出、退出码与产物保持逐字节不变。

**非目标**

- 不处理 #66 诊断层：`hint()` 仍返回一段文案，不引入错误码对象。
- 不改 `merge_entities` 的簇归并算法与 `name_map` 的构建位置（那是 #71 的范围），只把它产出的 `id_map` / `name_map` 包成索引。
- 不改 `validate.py`：它校验的是合并后的 `atlas/`，引用已是最终 id，没有第二套解析。
- 不改批次模板、文档里的引用写法；不手改 `skills/novel-atlas/scripts/*`（由 `sync_skills.py` 重建）。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| lint 有两套「能不能解析」与「解析成谁」 | `lint.py:159-186`：`known_ref` 用 `norm(name) in name_index or known_names` 判存在，`ref_id` 用 `len(hits)==1` 判唯一，两者对同批同名同类型的两条实体给出不同答案 | 存在性与取值分开判，是分叉的来源之一 |
| merge 只有一套「解析成谁」 | `names.py:161-174`：先 `id_map` 后 `name_map`，`name_map` 值 None 表示歧义，解析不出原样返回 | merge 不判存在性，由 `cleanup` 事后报断链 |
| 两边对歧义的判定范围不同 | lint 的 `known` 只收「同名不同类型」（`batches.py:70-74`）；merge 的 `name_map` 还会把「同名同类型但分属两簇」（李氏分府）记为 None（`merge/entities.py:369-376`） | 阶段不同、输入不同，不能强行统一成同一个集合，但解析算法可以统一 |
| 派生 id 在两处各算一遍 | `lint.py:128-130` 用 `entity_id(name, type)` 补 `derived_ids`；`batches.py:56-58` 对留空 id 同样派生 | 同一规则两次实现 |
| 旧入口的消费方 | `lint_batch.py:43,133,181`、`merge/pipeline.py:17,120` 调 `collect_known` + `KnownRefs.from_dict`；`merge/relations.py:49-50`、`merge/chapters.py:49-53` 调 `resolve_ref` | 收敛后这两条链都只剩一次构造 |

事实与推断：`catalog.py` 直接用 `merge_entities` 的产物，没有第三套解析；`validate.py` 只校验合并后的 `atlas/`（`validate.py:109-119` 只查 id 重复），所以 #67 提到的「catalog、validate 共用」在落地时不需要改这两个文件的解析逻辑。推断：真实书不会出现「同批同名同类型的两条实体分别作为 battles 双方」这种边角，因此下面第 4 节的行为收窄不会被真实书 A/B 观察到，仍需实测确认。

## 4. 方案

新增 `scripts/novel_atlas/refs.py`：

- `EntityIndex` 数据类：`ids`（字面 id + 派生 id，含地点/概念等非实体 id）、`types`（实体 id → type）、`name_ids`（唯一正名 → 实体 id）、`ambiguous`（同名不同类型的正名）、`renames`（合并阶段旧 id → 最终 id）。
- `from_batches(batches)`：替代 `batches.collect_known()`，逐批汇总，留空 id 的实体按 `entity_id(name, type)` 派生；同名同类型（merge 会并成一条）取排序后的代表 id，同名不同类型进 `ambiguous`。
- `from_name_map(id_map, name_map)`：把 merge 簇归并的产出包成索引，`name_map` 值为 None 的进 `ambiguous`，`id_map` 同时作为 `renames`。
- `merged(other)`：目录索引叠加到本批索引上，本批优先（同名在本批有唯一定义时以本批为准）。
- `resolve(value)`：空值/非字符串、歧义、查无此人一律返回 `None`，不猜；先 id（含重映射）后正名。
- `hint(value)`：歧义正名给一句「改写成实体 id」的提示，其余返回空串。

落地改动：

1. `lint.py`：删掉 `KnownRefs` 类，改为 `KnownRefs = EntityIndex` 别名（既有测试与设计文档沿用这个名字）；`check()` 内用 `EntityIndex.from_batches([("", batch)])` 建本批索引，有目录时 `local.merged(known)` 得总索引；`known_ref` / `local_ref` / `ref_id` / `ambiguous_hint` 改为 `resolve()` / `hint()` 的薄封装；`entity_types`、`entity_ids`、`derived_ids` 三个中间集合由 `local.types` 取代。
2. `batches.py`：删除 `collect_known()` 及其导入；只留 `load_batches()`。
3. `lint_batch.py`、`merge/pipeline.py`：`known = EntityIndex.from_batches(pairs)` 后直接传 `known=`，不再经过字典中转。
4. `merge/relations.py`、`merge/chapters.py`：签名从 `(batches, id_map, name_map)` 改为 `(batches, index)`；`resolve_ref(x, id_map, name_map)` 改为 `index.resolve(x) or x`。`pipeline.py` 在 `merge_entities` 之后构造一次 `EntityIndex.from_name_map(id_map, name_map)`。
5. `names.py`：删除 `resolve_ref`（唯一实现在 `refs.py`）。
6. 测试：`tests/test_reference_by_name.py` 改为直接对 `EntityIndex` 断言，并补四种写法的契约；`tests/test_lint_cross.py` 的 `KnownRefs(names=…)` 参数随字段收敛删掉。

数据流不变：批次 → lint/merge 时按同一索引解析引用 → `atlas/` 里仍是最终 id。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| 唯一正名 vs 同名同类型多条 | `name_ids` 收录「类型集合唯一」的正名，代表 id 取排序第一 | 与 `collect_known` 现有语义一致：merge 会按 (正名, type) 并成一条，指向明确 | 要求「必须只有一条 id」：会把同批同名同类型的合法输入误判成歧义 |
| lint 的存在性判断 | `resolve()` 成功，**或**正名在本批出现过（哪怕多类型） | 同批同名多类型已由 `entity_name_ambiguous` 单独报错，再补一条「端点不存在」只是重复噪音；保住现有文案与计数 | 一律以 `resolve()` 为准：会让这类批次多出一条 `relation_endpoint_unknown` |
| merge 阶段的索引 | 保留 `merge_entities` 返回的 `name_map`，用 `from_name_map` 包一层 | 簇归并与索引构造耦合在 #71 再拆；本步只统一解析算法 | 让 `merge_entities` 直接返回 `EntityIndex`：会同时改动 #71 的范围 |
| 解析不出时的返回 | `EntityIndex.resolve()` 返回 `None`，调用方用 `or 原值` 保留原值 | merge 需要「原样留着，交给 cleanup 报断链」；lint 需要「返回文本供错误文案使用」 | 让 `resolve()` 返回原值：lint 就无法区分「解析成功且值恰好等于原值」 |
| `KnownRefs` 名字 | 保留为 `EntityIndex` 的别名 | 现有测试与三份设计文档按这个名字描述契约，改名只会增加无收益的迁移 | 全部改名并改文档 |

## 5. 影响范围、风险与回滚

- 影响：`scripts/novel_atlas/{refs.py(新增),lint.py,batches.py,names.py,merge/relations.py,merge/chapters.py,merge/pipeline.py}`、入口 `scripts/lint_batch.py`、测试 `tests/test_reference_by_name.py`、`tests/test_lint_cross.py`；`skills/novel-atlas/scripts/*` 经 `sync_skills.py` 重建。
- 保持不变：批次与 `atlas/` 的数据结构、所有错误码与文案、退出码、`merge.py` 的命令行、`KnownRefs` 这个公开名字。
- 主要风险：
  - 解析口径收窄（同批同名同类型多条时 `ref_id` 现在能解析出代表 id）→ 只会让 `chapter_battle_not_character` 少报，不会多报；真实书 A/B 若出现差异按实际输出判断；
  - `merged()` 的优先级写反会让本批正名被目录覆盖 → 用契约测试与 `lint_batch --all` 的输出对照锁住；
  - 循环导入（`refs → names`，`lint → refs`，`merge → refs`）→ `python -c "import novel_atlas.merge.pipeline"` 与全量 pytest 立即可见。
- 回滚：单个提交回退；`skills/` 副本重跑 `sync_skills.py` 即恢复，无数据迁移。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 单元 / 契约 | `.\.venv\Scripts\python.exe -m pytest tests -q` | 与改动前同数量通过（594 passed / 583 subtests），新增契约用例 | 通过：599 passed / 583 subtests（新增 7 条 `EntityIndex` 契约用例，替换原 2 条 `resolve_ref` 用例） |
| 契约（新增） | `tests/test_reference_by_name.py`：字面 id、派生 id、唯一正名、歧义正名，以及 merge 侧旧 id 重映射 | 前三种解析成同一实体，歧义返回 None 且 `hint()` 非空 | 通过：四种写法与 `merged()` 的本批优先、`from_name_map()` 的重映射/歧义均按预期 |
| 真实书回归 | 用 `git worktree` 检出 f31185c 旧脚本，两份《凡人修仙传》副本分别跑 `lint_batch --all --json` 与 `merge` | 输出与产物逐字节一致（时间字段与书路径除外） | 通过：lint JSON 归一化后 0 差异；`atlas/` 15 个文件、`review/` 2 个文件、`merge-log.json`、`meta.json` 与 merge 的 stdout 全部一致 |
| 分发一致性 | `sync_skills.py --prune` → `--check` → `pack_skill.py` | 新增 `na_refs.py`，`--check` 零漂移 | 通过：指纹 `06d2a66155d6`，`缺 0 · 旧 0 · 余 0`；包 102 文件 2.00 MB |
| 重装验证 | 解压 zip，在副本上跑 `lint_batch --all --json` / `merge` | 与仓库输出一致，无 ImportError | 通过：两条命令退出码 0；lint 仅 `meta.book` 路径不同，`atlas/` 15 个文件与 `merge-log.json` 与仓库运行一致 |

## 7. 决策记录

- 2026-12-13：按用户确认的顺序执行，本步只做 #67，不顺手做 #66 的诊断对象与 #71 的 `merge_entities` 拆分。
- 2026-12-13（书面自审，未经用户逐项确认）：`catalog` 与 `validate` 不需要改动——前者消费 merge 产物，后者校验的已是最终 id；#67 原文的「四者共用」按实际依赖落成 lint + merge 两条链。
- 2026-12-13（书面自审，未经用户逐项确认）：`KnownRefs` 保留为 `EntityIndex` 别名而不是改名，避免同步改三份历史方案与两处测试，收益为零。
- 2026-12-13：实现时保留了 lint 的旧存在性语义——本批正名只要出现过就算「可引用」（`local_names`），歧义由 `entity_name_ambiguous` 单独报错。若一律以 `resolve()` 为准，真实书里若有同批同名不同类型的端点被引用，会多报一条 `relation_endpoint_unknown`；这不是本次要改的行为。
- 2026-12-13：`merge_relations` / `merge_chapters` 的签名从 `(batches, id_map, name_map)` 改为 `(batches, index)`，`tests/test_merge.py` 与 `tests/test_failures.py` 里的 `merge_relations(batches, {})` 随之改为传 `EntityIndex()`；这些用例原本就传空映射，语义未变。
- 2026-12-13：顺带删掉 `lint.py` 中未使用的 `from pathlib import Path`（bug #63 提到的清洁项），因为它与本步改动同文件、改动后仍未被使用。
