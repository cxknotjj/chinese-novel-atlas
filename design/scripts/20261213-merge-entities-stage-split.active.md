# merge_entities 按阶段拆进 record / cluster / overrides，entities 只做编排

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-13 |
| 所属模块 | scripts |
| 需求来源 | bug.md #71 |

## 1. 原始诉求

> `merge_entities` 单函数 355 行，归并/别名/override/group 全在一起。建议按「归并 → 别名吸收 → override → 输出」拆到 `merge/record.py`、`merge/cluster.py`、`merge/overrides.py`；`merge_entities` 只保留阶段编排。

## 2. 目标与边界

**目标**

- `merge/record.py`：单条实体的字段吸收、时间线排序、簇内主记录选取与输出记录合成。
- `merge/cluster.py`：第一级按（正名, 类型）归并、`UnionFind`（split 与同批同现拦截）、别名并簇、split 未生效复查。
- `merge/overrides.py`：`merge` / `split` / `canonical` 的读取。
- `merge/entities.py`：只做四阶段编排 + id 分配 + `id_map`/`name_map` + merge-log。
- `merge_entities` / `normalize_groups` 的导入路径与返回值不变。

**非目标**

- 不改任何归并判定：同名同类型并簇、`X氏` 按 group 分开、别名桶判定、同批同现拦截、split 语义、id 后缀规则、`name_map` 歧义。
- 不改打印文案与 merge-log 字段。
- 不处理 #67（引用解析是否再收一层）——`refs.EntityIndex` 已在别处完成。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| 单函数承担四个阶段 | `entities.py` 491 行；`merge_entities` 104–458 | 阶段边界清晰但共用一个函数体 |
| 记录级帮手只在本文件用 | `_new_record` / `_absorb` / `sort_history` / `_looks_like_alias_bucket` 全仓库无外部引用 | 可整体搬走 |
| split 复查用的是原始单向写法 | 原 `for one, others in overrides.get("split").items()` | 拆时若改用双向表会报重复，必须保留单向入参 |
| 输出逐字节可验证 | 合并产物是内容哈希时间戳 | 用 HEAD 与改动后各 merge 一次做字节对比 |

## 4. 方案

1. `record.py`：`new_record` / `absorb` / `sort_history` / `looks_like_alias_bucket` / `pick_head` / `collect_realm_vals` / `build_head`。
2. `cluster.py`：`build_pool`（第一级归并 + 派生 id）、`UnionFind`（`find` / `union` / `apply_merge_pairs` / `groups`）、`alias_stage`、`split_failures`。
3. `overrides.py`：`split_map`（双向表，只给 union 用）、`merge_pairs`、`canonical_map`。
4. `entities.py`：`merge_entities` 只按阶段调用；`normalize_groups` 留在原处（它是实体集合的后处理，不属于归并阶段）。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| 拆几个文件 | record / cluster / overrides | 与 bug 建议一致，依赖单向：entities → cluster → record | 只拆「工具函数」：主函数仍是 355 行 |
| `split_failures` 入参 | 原始单向 `split` | 双向表会把同一对从两头各查一次、报成两条 | 复用双向表：行为变化 |
| `normalize_groups` 归属 | 留 `entities.py` | 它作用于全量实体集合，不是单簇 | 搬到 record：职责不符 |
| `cooccur_blocks` 计数放哪 | `UnionFind` 实例属性 | 计数发生在 union 内部 | 传可变 dict：绕 |

## 5. 影响范围、风险与回滚

- 影响：`scripts/novel_atlas/merge/entities.py`（491 → 194 行）、新增 `record.py` / `cluster.py` / `overrides.py`、skill 副本。
- 保持不变：归并结果、merge-log 结构、终端输出、`with_names` 返回值。
- 主要风险：`union` 的 split/cooccur 判断被改写 → 用真实书 merge 产物做字节对比 + 全量测试兜住。
- 回滚：单次提交，`git revert`。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 单元 | 同左 | 全过 | 通过：66 passed + 7 subtests |
| 全量 | 同左 | 无失败 | 通过：620 passed + 583 subtests |
| 真实书字节对比 | 同左 | 逐字节一致 | 通过：`diff -rq atlas/` 无输出，两次 merge 退出码均为 0 |
| 副本与重装 | 同左 | 一致、可用 | 通过：指纹 5d78a5acff97；重装包 `merge` 出 atlas 正常 |

## 7. 决策记录

- 2026-12-13：用户按 70 → 71 → … 排序指名修复；本条采用 bug #71 建议的阶段拆分，不改判定逻辑。
- 2026-12-13：拆到 `split_failures` 时发现原始实现用单向 split、union 用双向表，二者不能合并成一个入参，已在方案里分开写。
