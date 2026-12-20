# 地图/地点术语统一：level 是地理类型，不是层级；区块重叠按同 level，兄弟关系按同父分支

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-20 |
| 所属模块 | project |
| 需求来源 | bug.md #85；用户要求把约定落到代码/文档/页面，而不是只改 bug.md |

## 1. 原始诉求

bug.md #85 约定：
1. `places.level` 是地理类型（L1–L4），不写成层级/树深度；
2. 区块重叠按同一 `level` 判定，写「同 level 区块」而非「同级区块」；
3. 地点树里的兄弟关系写「同父地点」「兄弟地点」「兄弟分支」，不再叫「同级地点」。

用户指出只改 bug.md 没用，要求在仓库实际代码、文档、模板与页面里落地。

## 2. 目标与边界

**目标**

- 活跃代码、模板、skill 文档、仓库文档、测试与构建页面统一术语：
  - 地点 `level` 相关：`层级` → `level` / `地理类型`；
  - 区块重叠：`同级区块` → `同 level 区块`；
  - 同父兄弟：`同级区域/节点/素材` → `同父区域/节点/素材` 或 `兄弟分支`；
  - `places.parent` 树：`层级树/层级关系/层级路径` → `归属树/归属关系/归属路径`；
  - 地图 M 级（M0–M3）：`地图层级` → `地图级别`。
- 重新生成 `schema-spatial.md` 契约块、同步 skill 副本、重建 demo 与 `output/蛊真人` 页面（如适用）。
- 更新受影响测试断言并跑全量测试。

**非目标**

- 不改历史设计文档（`design/`）、`CHANGELOG.md` 历史条目、`eval/gold`、`demo/__audit3.html`。
- 不改与地点 `level` 无关的「层级」：修为/功法层级、视觉层级、缩放层级、目录层级、小境界内部层级、CSS 层叠等。
- 不改 `places.level` / `placeLevel` / 字段名、接口与数据。

## 3. 现状、根因与证据

- 仓库把 `places.level` 称作「地理层级/地点层级」，与「层级=父子深度」混淆；bug.md #85 之前只记录约定未落地。
- 「同级」在区块重叠（同 `level`）与地点树兄弟（同父）两处含义不同，UI 文案、审计 warning、文档和测试都沿用旧词。
- 证据：全仓 `同级` 225 处、`层级` 465 处；活跃文件见本次改动列表。

## 4. 方案

1. 按语义替换活跃文件中的术语（脚本、模板、references、docs、README、WORKFLOW、测试），保留无关含义。
2. 更新 `contracts.py` 后重新生成 `schema-spatial.md` 契约块；跑 `sync_skills.py` 同步 skill 副本。
3. 更新测试断言（如审计 warning「同 level 区块重叠」、诊断标签「缺 level」「level 倒挂」、输出「level 结构错误」等）。
4. 重建 `demo/index.html`（如构建脚本可用）与 `output/蛊真人/index.html`，截图确认 UI 文案正常。
5. 检查 skill 3 MiB 体积门禁，必要时精简等价文字。

## 5. 影响范围、风险与回滚

- 影响：`scripts/`、`template/`、`skills/novel-atlas/`、`docs/`、`README.md`、`WORKFLOW.md`、`tests/`、构建产物。
- 风险：替换误伤无关「层级」（功法/视觉/目录）或测试硬编码文案；通过精确短语替换 + 剩余扫描 + 全量测试控制。
- 回滚：revert 本次提交即可。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 契约文档 | `python -m unittest tests.test_contract_docs -q` | 契约块与 contracts.py 一致 | 通过：8 tests OK |
| 相关单测 | `python -m unittest tests.test_map_block_metrics tests.test_place_levels tests.test_bug_ledger tests.test_design_docs -q` | 断言更新后通过 | 通过（受影响 215 tests 先跑 OK；catalog 预算阈值随表头长度由 425 迁移到 430） |
| 全量测试 | `python -m unittest discover -s tests -q` | 全绿（含 skill 体积门禁） | 通过：900 tests OK |
| 同步 / 页面 | `sync_skills.py --check`、重建 demo/蛊真人页面并截图 | 一致、文案正常 | 通过：skill 指纹 `7e0c423bd390` 一致；版本 4.21.0 一致；蛊真人页面重建并截图正常；demo 已重建；skill 体积余量 416 B |

## 7. 决策记录

- 2026-12-20：用户要求将 bug.md #85 术语约定落到实际代码/文档/页面，而非只改 bug.md。
- 2026-12-20：替换范围限活跃文件，历史设计文档/CHANGELOG/eval 不改；无关「层级」含义保留。
