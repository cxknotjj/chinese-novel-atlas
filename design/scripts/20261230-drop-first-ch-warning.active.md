# 清理境界 first_ch 同章告警 check_first_ch_groups

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-30 |
| 所属模块 | scripts |
| 需求来源 | bug.md #91；用户 2026-12-30：「按建议清理掉 check_first_ch_groups 并更新 bug.md」 |

## 1. 原始诉求

> 按建议清理掉 check_first_ch_groups 并更新 bug.md

bug.md #91 记录 12 章样书 `validate.py` 输出「境界 金丹 与 筑基 同为 first_ch=3，检查首现章是否被后期信息覆盖」，当时定性为非缺陷（保留现状）。复核真实书与生成路径后确认该告警价值低：同章共现是总述句或成对提及的常态，`realms/scan.py` 的 `first_ch` 取首次命中最小章，不会被后期总述句覆盖；阈值把 ≥3 个归为总述句弱提示，恰好 2 个反而逐条点名核对，且不提供可定位证据，三本样例书每次 validate 都会产生噪音。

## 2. 目标与边界

**目标**

- 删除 `scripts/novel_atlas/validate/realms.py::check_first_ch_groups` 及 `validate/__init__.py` 中的调用，`validate.py` 不再输出境界 first_ch 同章告警。
- 迁移引用该函数/告警的测试与 skill 同步副本；`bug.md` 移除 #91 行。

**非目标**

- 不改 `first_ch` 的字段定义与生成口径（`realms/scan.py`、`realms/synth.py`）。
- 不新增替代性 first_ch 告警。
- 不改 `places.check_first_ch` 地点首现章校验、其它境界校验与 `validate()` 其余调用顺序。
- 不改 schema / 功能文档，不升版本、不写 CHANGELOG（小型清理）。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| 告警按 `first_ch` 分组，≥3 只给聚合提示，恰好 2 个逐条警告 | `scripts/novel_atlas/validate/realms.py:6-24` | 2 个同章共现与总述句无法区分，触发概率高 |
| 三本样例书均触发 | 直接跑 `check_first_ch_groups`：凡人 1 条（7 个同为 first_ch=127）、蛊真人 3 条（含 2 组恰好 2 个）、遮天 1 条（3 个同为 first_ch=74） | 告警是常态噪音，无法指导数据修改 |
| 当前生成路径不会「被后期信息覆盖」 | `scripts/novel_atlas/realms/scan.py:40-57` 首次命中即记 `first_ch`；`realms/synth.py:113-119` 合成已有境界取扫描值 | 告警文案描述的故障模式基本不存在 |
| 编排与测试直接依赖该函数 | `scripts/novel_atlas/validate/__init__.py:33`、`tests/test_validate_split.py:27`、`tests/test_p0_p1_fixes.py:103-113`、`tests/test_audit_fixes.py:142-166` | 删除时需同步迁移编排断言与两条测试 |

## 4. 方案

- `scripts/novel_atlas/validate/realms.py`：删除 `check_first_ch_groups`，模块 docstring 去掉「first_ch 分组」。
- `scripts/novel_atlas/validate/__init__.py`：删掉 `realms.check_first_ch_groups(data, report)` 一行，其余调用顺序不变。
- 测试：`tests/test_validate_split.py` 的 `ORDER` 去掉该函数；`tests/test_p0_p1_fixes.py::test_validate_warns_first_ch` 只保留地点父级 first_ch 告警断言；`tests/test_audit_fixes.py` 的共享 first_ch 用例改为断言不再产生相关 warning。
- 跑 `scripts/sync_skills.py` 同步 skill 副本与指纹；`bug.md` 删除 #91 行，保留表头。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| 删除范围 | 整条规则删除（含 ≥3 聚合提示） | 两分支同源且都只靠同章数量猜，保留聚合提示仍是噪音 | 只删 2 个分支、保留 ≥3 聚合提示 |
| 替代校验 | 本次不加 | 用户确认直接清理；无可验证的异常入口，避免又造一条噪音规则 | 检查 first_ch 与证据章号不一致等新规则 |
| 版本与文档 | 不升版本、不写 CHANGELOG，仅更新 bug.md | 小型清理，不改契约与数据格式 | 发 4.54.1 / 写入 CHANGELOG |

## 5. 影响范围、风险与回滚

- 影响：`scripts/novel_atlas/validate/realms.py`、`scripts/novel_atlas/validate/__init__.py`、`skills/novel-atlas/scripts/na_validate_realms.py`、`skills/novel-atlas/scripts/na_pkg_validate.py`（若有引用）、`skills/novel-atlas/_VENDORED.md`、`tests/test_validate_split.py`、`tests/test_p0_p1_fixes.py`、`tests/test_audit_fixes.py`、`bug.md`。
- 保持不变：地点 first_ch 告警、境界其它校验、schema 字段与 `first_ch` 生成逻辑、`validate --json` 外壳。
- 主要风险：外部若有人按旧告警做人工核对，失去提示；缓解：该提示本来不阻断且无证据定位，可按 `first_ch` 自行核对，风险评估为极低。
- 回滚：单次提交回滚，无数据迁移。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 单元 / 契约 | `python -m unittest tests.test_validate_split tests.test_p0_p1_fixes tests.test_audit_fixes -q` | 编排断言通过；共享 first_ch 不再告警；地点 first_ch 告警仍保留 | 通过：Ran 18 tests OK；`test_shared_first_ch_no_longer_warns` 通过，`test_validate_warns_first_ch` 保留地点父级 first_ch 告警断言 |
| 全量 | `python -m unittest discover -s tests -q` | 全绿 | 通过：Ran 1194 tests in 115.252s，OK（skipped=1），exit=0 |
| 真实书回归 | 对 `output/凡人修仙传`、`output/蛊真人`、`output/遮天` 跑 `validate.py` | 不再出现「同为 first_ch」「个境界同为 first_ch」告警，其余错误/告警不变 | 通过：三本书均 0 error 且不再有相关告警；凡人警告 49 → 48（移除 1 条「7 个境界同为 first_ch=127」），蛊真人 151（移除 1 条聚合 + 2 条恰好 2 个），遮天 2（移除 1 条「3 个境界同为 first_ch=74」） |
| 重装验证 | `sync_skills.py --check`、`release_check.py`，打包解包 skill 后跑 `validate.py --book output/fictional` | 副本一致、发布检查通过、解包可运行 | 通过：`sync_skills.py --check` OK（指纹 `ef55a6a74337`）；`release_check.py` OK（4.54.0）；打包解包后 skill 内 validate 退出码 0 · 通过 · 警告 2 |

## 7. 决策记录

- 2026-12-30：用户确认按建议清理 `check_first_ch_groups` 并更新 `bug.md`；书面自审：整条删除（含 ≥3 分支）、不加替代校验、不升版本。
