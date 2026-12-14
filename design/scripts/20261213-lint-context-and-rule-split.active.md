# lint 规则收敛：KnownRefs 上下文与规则函数拆分

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-13 |
| 所属模块 | scripts |
| 需求来源 | bug.md #56，用户「先修复 56」 |

> 追溯说明（2026-12-14 补）：#56 是修复当时工作区里临时新增的编号，修复后该条目被删除，而 bug.md 一直未提交，故仓库与 `git log` 里都查不到 #56 原文。按其实际改动，#56 的内容即本方案「原始诉求」一节所述的 `check()` 五个集合参数收敛与规则函数拆分（其后半段「拆 realms.py / validate.py」另起方案）。补此说明以便需求可追溯，非新增需求。

## 1. 原始诉求

`lint_batch.check()` 现在挂了 5 个可选集合参数（`known_ids` / `known_entity_types` / `known_names` / `known_name_ids` / `known_ambiguous_names`），每加一种跨批能力就多一个参数；函数体同时负责实体、关系、概念、章节、地点、证据六类规则，AI 改动时容易误伤相邻规则。目标是把参数收敛成一个已知引用上下文，把规则拆成独立函数，并让 lint 规则从入口脚本迁进包内，CLI 只保留参数解析与输出。

## 2. 目标与边界

**目标**

- `KnownRefs` 统一承载目录里可引用的 id、类型、唯一正名、代表 id 与歧义正名；`check()` 只收这个对象，不再接五个平行参数。
- 规则按实体 / 关系 / 概念 / 章节 / 地点 / 证据拆成独立函数，`check()` 只负责编排。
- lint 规则迁到 `scripts/novel_atlas/lint.py`；`scripts/lint_batch.py` 变薄 CLI；merge 前复查直接 import 包模块。
- 错误码、文案、校验顺序与结果保持不变。

**非目标**

- 不新增或删除任何 lint 规则。
- 不拆 `realms.py` / `validate.py`（bug 56 的后半段，另起方案）。
- 不改 `collect_known()` 的产出语义，只换消费方式。
- 不改 CLI 参数与退出码。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| `check()` 接 5 个平行集合 | `scripts/lint_batch.py:79-81` | 新增能力只能继续加参 |
| 规则体集中在一个函数 | `scripts/lint_batch.py:200-415`（实体/关系/概念/章节/地点/证据） | 局部修改容易跨段误伤 |
| 两个 CLI 入口重复传参 | `scripts/lint_batch.py:643-648`、`:692-697` | 参数越多，调用点越容易漏传 |
| merge 前复查看脚本模块 | `scripts/novel_atlas/merge/pipeline.py:128-132` | 规则在入口脚本里，包反向依赖脚本 |
| 测试直接 import 入口脚本 | `tests/test_lint_cross.py:24` | 规则函数没有独立模块边界 |

## 4. 方案

1. 新增 `scripts/novel_atlas/lint.py`：
   - `KnownRefs` dataclass：`ids`、`types`、`names`、`name_ids`、`ambiguous`，提供 `from_dict()`；
   - `check(batch, meta, chapters_dir, records=None, known=None)`；`known=None` 表示只校验本批，不追加目录提示；
   - `check()` 内按实体 / 关系 / 概念 / 章节 / 地点 / 伏笔 / 证据拆成闭包内的规则函数，由 `check()` 顺序调用；这样能直接复用已有的 `err` / `warn` / 引用解析闭包，不必为十几个状态再造一个巨型上下文对象；
   - `check_cross_batch(pairs)` 一并迁入。
2. `scripts/lint_batch.py` 只保留 `FailureLog`、argparse、JSON 输出与 main；从 `novel_atlas.lint` 导入规则。
3. `merge/pipeline.py` 改为 `from ..lint import ...`，去掉对入口脚本的依赖。
4. 测试改为从 `novel_atlas.lint` 导入；`KnownRefs` 用构造器传参。
5. 同步 skill、跑全量测试与真实书回归。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| 本轮范围 | 只做 lint，realms / validate 另起方案 | 控制单次 diff 与回归面 | 一起拆：拖长验证周期，且与本次参数问题无关 |
| 规则落点 | `novel_atlas/lint.py` | 包内可被 CLI 与 merge 共用，测试有清晰边界 | 留在入口脚本：包反向依赖脚本 |
| 参数形态 | `KnownRefs` + `None` 表示无目录 | 保留「单批校验不提示目录」的现有语义 | 始终传空对象：会改变提示文案 |
| 规则函数形态 | `check()` 内闭包函数，顺序调用 | 直接复用已有闭包，避免再造一个持有十几项状态的对象；规则段落已可独立阅读和修改 | 模块级 `LintContext` 方法：本轮收益不足以抵消改写面 |

## 5. 影响范围、风险与回滚

- 影响：`scripts/novel_atlas/lint.py`（新增）、`scripts/lint_batch.py`、`scripts/novel_atlas/merge/pipeline.py`、`tests/test_lint_cross.py` 及相关导入、skill 生成副本。
- 风险：机械搬移中漏掉一段规则或改变错误顺序 → 用现有 error 码集合、全量测试与真实书回归兜底。
- 回滚：回退本次提交，无数据迁移。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| lint 契约 | `pytest tests/test_lint_cross.py tests/test_lint_evidence.py tests/test_entity_id.py tests/test_reference_by_name.py tests/test_round2_fixes.py -q` | 错误码、文案、数量不变 | 63 passed，7 subtests passed |
| 全量回归 | `.venv/Scripts/python -m pytest -q` | 全绿 | 587 passed，583 subtests passed |
| 真实书回归 | 仓库与 skill 跑《凡人修仙传》`lint_batch --all --json` | 与改动前完全一致 | 两边均为 80 批 0 error / 306 warning / 19 跨批 warning |
| 同步契约 | `sync_skills.py --check` | 零漂移 | `缺 0 · 旧 0 · 余 0`，指纹 `ff414a15058f` |
| 打包 | `pack_skill.py` 后按 SKILL.md 执行 | 可运行 | 98 文件，2.00 MB |

## 7. 决策记录

- 2026-12-13：创建 WIP。已确认规则分段、调用点与测试入口；待确认本轮是否只做 lint，以及规则落点。
- 2026-12-13：用户确认只做 lint，规则迁入 `novel_atlas/lint.py`。
- 2026-12-13：实现时选择闭包内规则函数，而不是模块级 `LintContext`；已知参数收敛为目标，规则段落已独立，改写面更小。
- 2026-12-13：验证完成，方案转 ACTIVE。纯结构调整，无用户可感知行为变化，不升版本、不写 CHANGELOG。
