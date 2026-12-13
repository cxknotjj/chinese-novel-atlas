# atlas_map 的审计与播种拆进 novel_atlas/map，入口只做命令分发

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-13 |
| 所属模块 | scripts |
| 需求来源 | bug.md #70 |

## 1. 原始诉求

> `audit_data()` 387 行、`_audit_two_scale()` 147 行，同文件还含 `seed_nodes` 与 info/levels/build/seed 四个命令；审计规则和地图生成互相牵连。建议抽 `map/audit.py`（含几何与 spatial_relations 校验）与 `map/seed.py`，入口只做命令分发。

用户在 bug.md 的排序里指名先做这一条，采用该行给出的拆分方案。

## 2. 目标与边界

**目标**

- `scripts/atlas_map.py` 只保留 argparse、`cmd_*`、终端渲染与 `build.py` 调用。
- 审计（字段/双尺度/几何）落 `novel_atlas/map/audit.py`，播种落 `novel_atlas/map/seed.py`，项目根与资源清单落 `map/context.py`，数值判定落 `map/common.py`。
- `atlas_map.audit_data` / `atlas_map.seed_nodes` 仍可从入口导入（测试与其它脚本在用）。

**非目标**

- 不改任何审计规则、默认值、报错文案、退出码。
- 不改 CLI 参数与子命令数量（`test_parser_reflection` 锁着）。
- 不处理 #47（audit 是否查 `spatial_relations`）——那是规则范围问题，不是拆分。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| 一个文件里四件事 | `atlas_map.py` 975 行；`audit_data` 289–676、seed 677–802、CLI 803–975 | 规则与命令分发耦合 |
| 常量只被审计用 | 9 个 `MARKER_TYPES` / `STAMP_POLICIES` 等的引用行全部 ≥141 | 常量可随审计一起搬 |
| 测试从入口取实现 | `tests/test_atlas_map.py` 用 `atlas_map.audit_data` / `seed_nodes` | 入口必须再导出 |
| 仓库已有同款范式 | `scripts/validate.py` 只留 CLI，规则在 `novel_atlas/validate/` | 照此办理，风格一致 |

## 4. 方案

1. 新建 `scripts/novel_atlas/map/`：`context.py`（`find_project_root`、`atlas_asset_ids`）、`common.py`（`is_num` / `in_pct` / `_is_int`）、`audit.py`（常量 + 层级/事实 + `_audit_two_scale` + `audit_data`）、`seed.py`（`_is_map_root` 到 `seed_nodes`）。
2. 入口保留 docstring、`print_audit`、`run_python`、`cmd_info/audit/levels/build/seed`、`build_parser`、`main`，并从包导入 `audit_data` / `seed_nodes` 再导出。
3. 数值判定单列 `common.py`：审计与播种都要用，避免 seed 反向 import audit。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| 拆几个模块 | audit / seed / context / common 四个 | 依赖方向单一（seed→common，audit→common+context） | 全塞一个 `map/core.py`：等于没拆 |
| 入口是否再导出 | 是（`audit_data`、`seed_nodes`） | 测试与其它脚本已按入口导入 | 改测试导入路径：无收益的连带改动 |
| `find_project_root` 归属 | `map/context.py` | 它是「找项目根 + 读资源清单」，不是审计规则 | 留在入口：cmd_* 仍要 import 包，反而绕 |

## 5. 影响范围、风险与回滚

- 影响：`scripts/atlas_map.py`（975 → 约 200 行）、新增 `scripts/novel_atlas/map/`、skill 副本。
- 保持不变：审计判定、报错文案、CLI 参数与退出码、`--project-root` 语义。
- 主要风险：搬运时漏掉某个常量或辅助函数 → 用 `atlas_map.py audit` 与 `test_map_two_scale` 全量断言兜住。
- 回滚：单次提交，`git revert`。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 单元 | 同左 | 全过 | 通过：86 passed + 411 subtests |
| 全量 | 同左 | 无失败 | 通过：620 passed + 583 subtests |
| 真实书 | 同左 | 错误 0、警告 5，与拆分前一致 | 通过：错误 0 / 警告 5，退出码 0 |
| 副本与重装 | 同左 | 一致、可用 | 通过：指纹 19ddd7e801af；重装包 `audit` 错误 0 / 警告 5 |

## 7. 决策记录

- 2026-12-13：用户按 70 → 71 → 74 → 72 → 76 → 73 → 75 指定顺序修复；本条采用 bug.md #70 已写的拆分方案，不改规则。
