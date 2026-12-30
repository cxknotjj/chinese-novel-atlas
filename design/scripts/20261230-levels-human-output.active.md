# atlas_map.py levels 默认输出人读摘要，--json 才走统一外壳

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-30 |
| 所属模块 | scripts |
| 需求来源 | bug.md #88；用户 2026-12-30：「A，执行」 |

## 1. 原始诉求

> A，执行（bug #88 选项 A：`cmd_levels` 非 `--json` 改输出人读文本，`--json` 才出统一外壳）

`atlas_map.py levels` 不带 `--json` 时直接 `print(json.dumps(levels))` 裸 JSON，与 4.36.0 变更记录「`levels` 不再恒为 JSON，改走 `--json` 外壳」和兄弟子命令的输出约定不一致。

## 2. 目标与边界

**目标**

- `cmd_levels` 默认输出人读摘要（全局等级 + 原因、时态切片数、每层名称/等级/方向距离约束数）；`--json` 仍输出统一外壳 `{ok, status, command, book, levels}`。
- `map.md` 补 `levels` 输出形态说明；测试锁住默认非 JSON、`--json` 带 `levels` 字段。

**非目标**

- 不改 `compute_map_levels` 的分级算法与返回结构。
- 不改其他子命令输出、不改 `cli-contract.md` 的生成机制（参数表不变）。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| 默认输出裸 JSON | `scripts/atlas_map.py:162-171` `else: print(json.dumps(levels, ...))` | 只有 `levels` 这样，兄弟子命令默认人读 |
| 契约测试固化了旧行为 | `tests/test_atlas_map.py:583-585` 对默认输出做 `json.loads(levels.stdout)["global"]` | 需同步改断言 |
| 分级返回字段 | `novel_atlas/map_levels.py::compute_map_levels`：`global / layers[{id,name,level,direction_constraints}] / reason`，有布局时带 `time_slices` | 人读输出按这些字段排版即可 |

## 4. 方案

1. `scripts/atlas_map.py`：新增 `print_levels(levels)`——输出两空格缩进的对齐标签（与 `print_audit` 同风格）：
   - `全局`：`global` + `reason`
   - `切片`：`time_slices`（有该键时）
   - `层`：逐层 `名称（id）  Mx · 方向/距离约束 N`，无层时输出 `无`
   `cmd_levels` 的 else 分支改为 `print_levels(levels)`。
2. `tests/test_atlas_map.py`：`MapEntryContractTest.test_project_root_is_derived_from_the_script` 改为断言默认输出人读（含 `全局` / `M1` 且不是合法 JSON），并补 `--json` 断言；新增 `LevelsOutputTest` 两项锁住输出形态。
3. `skills/novel-atlas/references/map.md` §2.5 补一句：默认输出人读摘要，`--json` 输出统一外壳（分级结果在 `levels` 字段）。
4. `bug.md` 移除 #88（按台账约定已修项移除）。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| 人读输出格式 | 对齐标签 + 逐层一行 | 与 `audit` 的 `print_audit` 风格一致，agent / 人一眼可读 | 保留裸 JSON 只改文档（选项 B） |

## 5. 影响范围、风险与回滚

- 影响：`scripts/atlas_map.py`、`skills/novel-atlas/scripts/na_atlas_map.py`（sync_skills 同步）、`tests/test_atlas_map.py`、`skills/novel-atlas/references/map.md`、`bug.md`。
- 保持不变：`compute_map_levels` 逻辑、`--json` 外壳与退出码、`--cutoff`。
- 风险：依赖默认输出 JSON 的脚本会变 → 仓库内只有该测试这样用，已同步改；外部如需机器读取改用 `--json`。
- 回滚：单文件回滚。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 单元 / 契约（先红后绿） | `python -m unittest tests.test_atlas_map`；全量 `python -m unittest discover -s tests -q` | 默认输出非 JSON、含全局等级与层信息；`--json` 单 JSON 带 `levels`；全量绿 | 通过：`test_atlas_map` 33 项 OK；全量 `Ran 1180 tests ... OK` |
| 真实书验证 | 对 `output/凡人修仙传` / `output/fictional` 跑 `atlas_map.py levels` 与 `levels --json` | 人读摘要可读、JSON 外壳正常 | 通过：凡人输出「全局 M3 存在 58 个显式层 / 切片 0 / 逐层 M1 · 方向/距离约束 N」；fictional 输出「全局 M1 / 层 东域（p_dongyu） M1 · 方向/距离约束 1」；`--json` 为统一外壳且分级在 `levels` 字段 |
| 全量与门禁 | `release_check.py`、`sync_skills.py --check`、`sync_docs.py --check` | 通过 | 通过：`release_check.py`（4.50.0）、`sync_skills --check`、`sync_docs --check` 均通过 |

## 7. 决策记录

- 2026-12-30：用户选 bug #88 方案 A（默认人读、`--json` 外壳），开始执行；不改分级算法。
