# 跨批自检认派生 id 与正名，修复第 2 批起的关系假错

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-13 |
| 所属模块 | scripts |
| 需求来源 | bug.md #40，用户「从 40 开始修」 |

## 1. 原始诉求

> 4.5.0 起 `batch_template.md` 规则 2 要求新实体留空 `id`（由 merge 派生），`catalog.py` 打印的正是将要采用的派生 id。但 lint 收集「跨批可引用」集合时只收各批字面写出的 id（`lint_batch.py:635`（`--all`）、`:689`（`--batch`）；`na_merge_pipeline.py:123-137` 是同一套），正名索引只建本批（`lint_batch.py:113-144`）。本轮实测：第 1 批 7 个实体全留空 id → 第 2 批 5 条关系写正名报 8 条 `relation_endpoint_unknown`，改写 catalog 打印的 `e_25f49989` 等派生 id 仍是同样 8 条 error；只有回第 1 批手写 `e_*` 才 0 error。而 merge 的 `resolve_ref` 用 `name_map` 本可解析正名——自检比它保护的合并更严。

要解决的是：**同一份数据，lint 判错而 merge 能正常解析**。不解决跨批同名歧义、别名引用、手写 id 与派生 id 冲突这些相邻问题。

判断做成的标准：
- 第 1 批实体留空 id，第 2 批关系端点写该实体正名或 catalog 打印的派生 id，`lint_batch --batch` 与 `--all` 均 0 error。
- merge 前的批次复查（`na_merge_pipeline.py`）同一口径，不再把可合并的数据拒掉。
- 同名不同类型、别名引用仍然被拒，不因本次放宽而静默挂错实体。

## 2. 目标与边界

**目标**

- 自检的「可引用集合」与 merge 的 `resolve_ref` 对齐：本批 id、本批留空实体的派生 id、目录内实体 id、目录内唯一正名都可解析。
- 三处入口（`--batch`、`--all`、merge 前复查）共用一套收集逻辑，避免再次漂移。
- battles 的类型校验能用跨批正名解析到实体 id，不因放宽端点而误报「不是人物」。

**非目标**

- 不改 merge 的归并/解析语义，不改 `entity_id` 派生算法。
- 不允许用别名（alias）做引用；别名仍只用于归并。
- 不处理跨批同名不同类型的归并策略，仍按「歧义 → 不可解析」拒绝。
- 不改变 `places` / `foreshadows` / `concepts` / `volumes` 必须写 id 的规则。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| 模板允许留空 id，并要求跨批引用写目录 id 或正名 | `skills/novel-atlas/scripts/batch_template.md:3`、`:11` | 文档契约已经要求支持跨批正名/派生 id |
| `check()` 只在本批建正名索引与派生 id | `scripts/lint_batch.py:110-144`、`:168-181` | 本批可解析，跨批不可解析 |
| `--all` / `--batch` 的 known 只收字面 `item["id"]` | `scripts/lint_batch.py:618-630`、`:678-687` | 留空实体既不贡献派生 id，也不贡献正名 |
| merge 前复查同一套口径 | `scripts/na_merge_pipeline.py:120-132` | 自检与 merge 不一致 |
| merge 本来能按正名解析 | `scripts/na_names.py:161-174`；`entity_id` 在 `:148-158` | 自检比合并更严，属实现缺陷而非契约选择 |
| battles 依赖 `known_entity_types` 判人物 | `scripts/lint_batch.py:283-298` | 只补 known id 不够，正名还要能映射到类型，否则会误报「非实体」 |

事实与推断：跨批同名同类型会被 merge 并成一个实体，因此按「唯一类型」判可解析是安全的；同名不同类型在 merge 侧 `name_map` 为 `None`，不可猜。以上均能从代码推出，不单列为决策点。

## 4. 方案

在 `scripts/na_batches.py` 增加 `collect_known(batches)`，统一产出：
- `ids`：所有表里字面写出的 id，加上留空实体的派生 id；
- `types`：实体 id → type，含留空实体的派生 id；
- `names`：可解析的正名集合（归一化后，仅保留跨批唯一 type 的名字）；
- `name_ids`：可解析正名 → 一个代表实体 id（用于类型校验）；
- `ambiguous`：同名不同型的正名集合，只用于给出专门提示。

`lint_batch.check()` 增加 `known_names` / `known_name_ids` / `known_ambiguous_names` 参数：
- `known_ref()` 额外接受 `known_names`；
- `ref_id()` 额外用 `known_name_ids` 换算 id；
- 错误文案改成「本批和目录里都没有这个 id / 正名」，歧义正名追加可操作提示；
- `new_entities` 仍用只认本批的 `local_ref()`，不随关系端点一起放宽。

> 后续演进说明（2026-12-14 补）：上述五个平行集合参数在 `20261213-lint-context-and-rule-split` 方案里已收敛为单一 `known=KnownRefs`（现为 `refs.EntityIndex`），`check()` 不再接 `known_names` 等参数。本节保留当时的设计原貌，读者请以现行接口为准，勿按旧签名调用。

`lint_batch.py` 的 `--all`、`--batch` 与 `na_merge_pipeline.py` 的合并前复查都改为调用 `collect_known()`，删除各自手写的收集循环。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| 修法 A/B | A（2026-12-13 用户拍板） | 让自检对齐已有模板契约与 merge 的 `resolve_ref`；B 要改模板并让用户手写 id | B：要求跨批引用必须手写 id，与「新实体留空 id」冲突 |
| 正名歧义 | 只有跨批唯一 type 的正名才可解析 | 与 merge `name_map=None` 的「不猜」一致 | 放宽同名不同类型，可能静默挂错 |
| 收集逻辑落点 | `na_batches.py` 共享函数 | 三处入口共用，避免再次漂移 | 各入口各写一份 |

## 5. 影响范围、风险与回滚

- 影响：`scripts/lint_batch.py`、`scripts/na_merge_pipeline.py`、`scripts/na_batches.py`，以及对应 skill 副本与测试。
- 保持不变：merge 的归并、派生 id 算法、别名不可引用、地点/伏笔必须写 id。
- 主要风险：known 集合放宽后，拼错的正名可能恰好命中目录实体 → 由「唯一正名」约束兜底；新增用例覆盖同名歧义。
- 回滚：回退本次提交即可，无数据迁移。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 单元 / 契约 | `.venv/Scripts/python -m pytest tests/test_lint_cross.py -q` | 跨批正名/派生 id 0 error；歧义正名仍报错；battles/new_entities/--all/merge 门禁各有覆盖 | 26 passed |
| 全量回归 | `.venv/Scripts/python -m pytest -q` | 全绿 | 586 passed，583 subtests passed |
| 真实书回归 | `lint_batch.py --book output/凡人修仙传 --all --json` 与 `--batch batch-80` | 改动前已有的错误集合不变；本缺陷造成的假错消失 | 80 批：0 error / 306 warning / 19 跨批 warning；单批 batch-80：0 error / 3 warning |
| 重装验证 | `sync_skills.py --check` + `pack_skill.py`，再用 skill 副本跑同一命令 | skill 内行为与仓库一致 | 指纹 `60d055dcbcad` 零漂移；skill 副本 `batch-80` 0 error |

## 7. 决策记录

- 2026-12-13：创建 WIP。已确认模板契约（留空 id + 跨批写正名/目录 id）与 merge 的 `resolve_ref` 能力。
- 2026-12-13：用户选择 A（自检认派生 id 和正名）。实现时并入一处边界：`battles` 的 `known_ref` 原先也不认 `known_ids`，跨批显式 id 同样会误报，本次一起按「本批/目录 id、派生 id、唯一正名」统一。
- 2026-12-13：验证完成，方案转 ACTIVE。
- 2026-12-13：代码 review 后修正 49/50/52/53/54：
  - 49：`new_entities` 改用只认本批的 `local_ref()`，堵住跨批放宽误伤「本批新登场」语义；
  - 50：`collect_known` 输出 `ambiguous`，关系/battles 对歧义正名给出「改写成实体 id」的专门提示；
  - 52：删除被 `known_ref` 覆盖的 `known` 冗余集合与重复条件；
  - 53：本方案 `ids` 描述改为「字面 id + 派生 id」；
  - 54：补 `--all`、`new_entities` 回归、merge 前门禁用例。
  - 51 未处理：泛名（姓氏+氏）同 type 不同 group 的歧义待单独决断。
