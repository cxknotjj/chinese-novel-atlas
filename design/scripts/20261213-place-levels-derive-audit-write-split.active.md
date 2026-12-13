# place_levels 的推导/审计/报告/写回拆进 novel_atlas/places，入口只留 CLI

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-13 |
| 所属模块 | scripts |
| 需求来源 | bug.md #74 |

## 1. 原始诉求

> `main()` 176 行里包含 `--write` 回写，推导与地点树审计也在入口脚本；层级规则还被 lint 反向 import。建议抽 `places/taxonomy.py`（公共）、`places/derive.py`、`places/audit.py`、`places/write.py`，入口只留 CLI。

## 2. 目标与边界

**目标**

- `places/derive.py`：`derive` 与「反复扫到不再前进」的 `plan()`（把主循环从 `main()` 里挪出来）。
- `places/audit.py`：`audit_places` 与 `structure_issues`（broken / root_suspects）。
- `places/report.py`：终端渲染与报告文件（措辞原样保留）。
- `places/write.py`：写回 atlas 与 `place_levels.overrides.json`。
- 入口只留 docstring、argparse、`main()` 的分派与 JSON 输出。

**非目标**

- 不改推导规则、审计判定、退出码、输出措辞。
- 不搬 `novel_atlas/places_taxonomy.py`——它已经是 bug 里说的「公共 taxonomy」，`lint.py` 与 `validate` 都在用，挪位置只会制造无收益的连带改动。
- 不处理 #60（lint 反向依赖入口）与 #64（测试从入口取规则）。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| 入口承担四件事 | `place_levels.py` 573 行；`main()` 394–573 含推导循环、打印、写回、报告 | 主循环混在 CLI 里 |
| 测试依赖入口符号 | `tests/test_place_levels.py` 用 `place_levels.derive` / `audit_places`；`tests/test_audit_fixes.py` 从入口取 `type_level` | 入口必须再导出 |
| 输出措辞被断言 | 测试断言 `待补 0`、`需人工判定 1` 等字符串 | 渲染函数搬家时文案不能改 |
| taxonomy 已在包内 | `scripts/novel_atlas/places_taxonomy.py` 由 lint/validate 使用 | 本次不搬，避免动既有导入 |

## 4. 方案

1. 新建 `scripts/novel_atlas/places/`：`derive.py`（含 `plan`）、`audit.py`（含 `structure_issues`）、`report.py`（`print_rows` / `print_summary` / `write_derive_report` / `print_written`）、`write.py`（`write_back`）。
2. 入口改为：读数据 → `plan()` → `structure_issues()` → 渲染 → `write_back()` → JSON。仍再导出 `derive`、`audit_places`、`type_level`（旧测试在用）。
3. `print_written` 里 `place_levels.overrides.json` 的文件名按常量拼，避免硬编码漂移。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| taxonomy 是否搬进 `places/` | 不搬，留 `novel_atlas/places_taxonomy.py` | lint/validate 已按此导入，搬了只会改一批 import | 建 `places/taxonomy.py` 再转发：多一层壳 |
| 主循环归属 | `derive.plan()` | 它就是「推导编排」，与 CLI 无关 | 留 `main()`：入口仍 150 行 |
| 渲染归属 | `places/report.py` | 措辞是用户可见契约，集中便于对照 | 留入口：入口继续膨胀 |
| 旧符号 | 入口再导出 `derive` / `audit_places` / `type_level` | 测试与外部脚本已按入口导入 | 改测试导入：属 #64，不在本次范围 |

## 5. 影响范围、风险与回滚

- 影响：`scripts/place_levels.py`（573 → 157 行）、新增 `scripts/novel_atlas/places/`、skill 副本。
- 保持不变：推导与审计判定、退出码、终端文案、JSON 字段、overrides 写入语义。
- 主要风险：写回路径漏搬导致「推导成功但没落盘」→ 用临时书注入缺 level 地点实跑 `write` 验证 atlas 与 overrides 双写。
- 回滚：单次提交，`git revert`。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 单元 | 同左 | 全过 | 通过：33 passed |
| 全量 | 同左 | 无失败 | 通过：620 passed + 583 subtests |
| 真实书写回 | 同左 | atlas 写入 + overrides 出现该条 | 通过：overrides 出现 `p_probe`（L1 / continent），atlas 同步写入 |
| 真实书体检 | 同左 | 待补 0，退出码 0 | 通过：待补 0（总 222），退出码 0 |
| 副本与重装 | 同左 | 一致、可用 | 通过：指纹 fc25db560926；重装包 `check` 正常 |

## 7. 决策记录

- 2026-12-13：用户按 70 → 71 → 74 → … 排序修复；本条采用 bug #74 建议的拆分，taxonomy 保持原位（已在包内）。
- 2026-12-13：入口保留 `type_level` 再导出，因为 `tests/test_audit_fixes.py` 从入口取它（该测试的迁移属 #64）。
