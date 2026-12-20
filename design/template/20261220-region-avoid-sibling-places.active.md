# 区块避让同父其他分支地点

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-20 |
| 所属模块 | template |
| 需求来源 | 用户原话：「同级区块是不重叠了，但是同级区块和同级地点之间还是会重叠啊」；随后澄清「同级不是 l1、l2 这种，我指的是附属关系，比如王庭福地和关西、冰绝战场都属于北原」；确认避让范围按 A（只避让同父其他分支地点）、安全区 1.0 世界单位 |

## 1. 原始诉求

> 现在有个问题，同级区块是不重叠了，但是同级区块和同级地点之间还是会重叠啊。
>
> 我说的同级不是 l1，l2 这种，我指的是附属关系，比如王庭福地和关西，冰绝战场都属于北原。

区块生成后，L1 固定底形之间不重叠了，但 L2 像素场生成的区块仍会覆盖同属一个父地点的其他分支地点。例如蛊真人中，王庭福地区块（归属 `p_wangting_fudi`，父地点北原）盖住了同属北原的百胜福地、关西、冰绝战场等 25 个地点节点；天庭区块盖住了同属中洲的繁星洞天、羽圣城、春梦果树所在小村庄；凡人中越国/魁星岛/剑州/岚州等 L2 区块也盖住了同父的其他分支地点。

## 2. 目标与边界

**目标**

- 区块只覆盖其归属地点子树内的节点；**同父其他分支**（父地点的其他子地点及其后代）的节点不得落在该区块有效多边形内。
- L2 像素场生成时对同父其他分支节点留出 1.0 世界单位安全区（按网格清格），产生缺口/洞/多片，节点周围留空白。
- L1 有机底形生成沿用现有其他 L1 分支节点安全区（`OTHER_NODE_CLEAR=1.0`），统一常量。
- 检测：
  - JS 区块指标增加被覆盖的其他分支地点列表（`nodeOverlaps`），编排检查器显示；
  - Python 审计对固定底形区块覆盖同父其他分支节点给 warning。
- 蛊真人王庭福地/天庭、凡人越国/魁星岛/剑州/岚州不再覆盖任何同父其他分支节点；审计 0 错误、不新增误报。

**非目标**

- 不按 `level` 相同定义避让对象（术语见 `bug.md` 第 85 条：同父兄弟关系写「同父地点/兄弟地点/兄弟分支」）。
- 不避让祖先/父地点本身或父地点子树之外的节点（用户确认只按 A：同父其他分支）。
- 不把 L2 像素场搬进 Python 静态审计复刻（维持现有边界，L2 由 JS 生成逻辑与模型测试保证）。
- 不改 L1 有机底形主岛/海湾/岛链生成算法与现有数据。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| L1 固定底形互不重叠 | 蛊真人 6 个 L1 区块两两 0 重叠；有机生成主岛有 `main_avoid` 避让其他 L1 节点安全区 | L1 侧无需大改，统一常量即可 |
| L2 区块覆盖同父其他分支节点 | 蛊真人 `r_auto_p_wangting_fudi` 覆盖 25 个非本区块子树节点（百胜福地/关西/冰绝战场等，均属北原）；`r_auto_p_tianting` 覆盖 3 个中洲其他分支节点；凡人越国/魁星岛/剑州/岚州各覆盖 1–6 个兄弟 L2 节点 | L2 像素场只按本区块 L3 根地标取格，未排除其他分支节点 |
| 审计未覆盖该问题 | `audit.py` 只查区块-区块重叠与节点是否在自己区块内 | 需要新增区块覆盖其他分支节点 warning（固定底形）与 JS 指标 |

事实与推断：`map2dRegionForbiddenNodes` 按地点父链即可判定同父其他分支；在 L2 最终 mask 上清格可复用现有 `atlas2dSurfaceFromMask` 的洞/多片能力，无需改渲染。

## 4. 方案

1. **契约常量**：`contracts.py` 新增 `REGION_NODE_CLEAR = 1.0`（区块与地点安全区），登记契约行；`organic.py` 的 `OTHER_NODE_CLEAR` 改引用该常量；JS 同值常量 `ATLAS_REGION_NODE_CLEAR = 1.0`。
2. **JS 模型**（`template/50-map-model.js`）：
   - 新增 `map2dRegionForbiddenNodes(region, nodes)`：对区块归属地点 X，取父地点 P（无父则视为根级）；返回地点链包含 P、但不在 X 子树内、且不是 P 自身的节点；
   - 新增网格清格 `atlas2dMaskClearNodes(mask, nodes, radius, RB)`：按 `GRID` 的 `cellX/cellY` 将节点周围半径 1.0 世界单位的格置 0，兼容自由画布扩展网格；
   - `buildAtlasRegions` 的 L2 合并循环：在 `atlas2dMaskDilate` / `_territory` 裁回之后、`atlas2dSurfaceFromMask` 之前，清除本区块禁止节点的安全区；
   - `map2dBlockMetrics` 增加 `nodeOverlaps`（被区块有效多边形覆盖的其他分支节点列表）；编排检查器（`70-map-ui.js`）显示「覆盖了其他分支地点：…」。
3. **Python 审计**（`audit.py`）：
   - 新增 `_region_forbidden_nodes(own, nodes, by_id)`（同父其他分支，排除归属地点子树与父地点自身）；
   - 对 `map_layout.regions` 的有效边界检查，覆盖到其他分支节点时输出 warning（区块名、节点名、id、位置）；固定 L1/L2 区块均检查；L2 派生像素场仍不静态复刻。
4. **测试**：
   - JS harness：构造父地点下的 L2 区块 + 同父其他分支节点（含兄弟子地点及其后代），断言 `nodeOverlaps` 为空、区块不包含这些节点、仍包含本区块子树节点；父级 L2 不排除自己的子级；
   - Python 审计：固定底形区块覆盖同父其他分支节点给 warning，不覆盖不报；
   - 真实书模型检查：蛊真人/凡人所有 L2 区块 `nodeOverlaps` 为空；审计不新增 warning。
5. **文档与页面**：更新 `map.md`、`schema-spatial.md`（契约块重生成）、`docs/功能文档.md`、`CHANGELOG.md`、`bug.md` 台账；同步 skill；重建蛊真人/凡人/demo 页面。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| 避让对象 | A：只避让同父其他分支节点（父地点其他子地点及其后代） | 用户确认按 A；与 `bug.md` 第 85 条术语一致 | B：所有不属于区块子树的节点（会连父地点/其他 L1 分支也纳入） |
| 安全区 | 1.0 世界单位（与 L1 有机底形一致） | 用户确认「2. 可以」；统一常量 | 按建筑/marker 足迹放大 |
| 实现位置 | L2 最终 mask 清格，再转轮廓 | 复用现有 holes/parts/渲染，无需新分支；父级合并后清除避免被并回 | 生成后逐点收缩多边形（易切到本区块地标） |
| L2 静态审计 | 不复刻；JS 生成保证 + 模型测试锁定 | 维持既有边界，避免 Python/JS 双份像素场漂移 | 在 Python 复刻 L2 像素场 |

## 5. 影响范围、风险与回滚

- 影响：`scripts/novel_atlas/map/{contracts,audit,organic}.py`；`template/50-map-model.js`、`70-map-ui.js` 及 skill 同步产物；`skills/novel-atlas/references/{map,schema-spatial}.md`、`docs/功能文档.md`、`CHANGELOG.md`、`bug.md`；`tests/`；页面重建。
- 风险：清格后 L2 区块可能出现缺口/洞/多片，属预期；若节点紧贴本区块地标可能切掉一小块区域，需真实书检查区块仍存在、不空；安全区按世界坐标计算，自由画布下需按扩展网格换算（测试覆盖）。
- 回滚：revert 本次提交即可；无数据迁移（L2 区块为运行时生成）。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 单元 / 契约 | `python -m unittest tests.test_contract_docs tests.test_map_organic tests.test_map_two_scale tests.test_map_block_metrics tests.test_atlas_map -q` | 同父其他分支节点被避让、本区块子树节点保留、审计 warning、契约一致 | 通过：102 tests OK（新增 JS 避让测试与 Python 审计测试；`test_clean_layers_have_no_warnings` 的兄弟节点移出区块外） |
| 真实书回归 | 蛊真人/凡人/ fictional 模型检查 `nodeOverlaps` + `atlas_map.py audit` + 重建页面 + Chrome 无头地图截图 | 蛊真人王庭福地/天庭、凡人 L2 区块无其他分支节点覆盖；审计 0 错误、不新增 warning；页面正常 | 通过：三本书所有区域 `nodeOverlaps` 为空；蛊真人 0 错误 3 警告（仅原有显式 attach）、凡人 0 错误 6 警告（原有）、fictional 0 错误 1 警告（原有）；蛊真人/凡人/fictional 页面重建，Chrome 无头 `?view=map` 截图确认区块带缺口/洞且其他地点标记露出 |
| 全量测试 | `python -m unittest discover -s tests -v` | 全绿 | 通过：`Ran 893 tests ... OK (skipped=1)` |
| 同步 / 重装 | `sync_skills.py` / `--check`、`sync_version.py --check` | 一致可用 | 通过：skill 指纹 `9fd0eb5cad57`，版本 `4.20.0` 一致 |

## 7. 决策记录

- 2026-12-20：用户澄清「同级」指地点附属关系上的同父兄弟分支，不是 `level` 相同；确认避让范围按 A（只避让同父其他分支地点）、安全区 1.0 世界单位。按 `bug.md` 第 85 条术语，代码/文档统一写「同父其他分支 / 兄弟地点」，不写「同级地点」。
- 实现中发现边界节点清格缺口会被 `atlas2dSurfaceSimplify` / `atlasChaikin` 平滑吃掉（王庭福地仍有琅琊福地、严家营地 2 个边界节点被覆盖），因此对未清干净的节点按 `2 × 格距` 逐轮加大清格半径重算，直到最终轮廓不再包含任何同父其他分支节点；安全区下限仍为 1.0 世界单位。
