# 地图区块大小 / 位置与同级重叠检查

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-19 |
| 所属模块 | template |
| 需求来源 | 用户原话：「还有个问题，能不能算出，区块的大小，位置，这个区块有没有和其他同级区块重叠。」确认后选择「两者都加」：编排检查器实时显示 + `atlas_map.py audit` 静态检查 |

## 1. 原始诉求

> 算出地图区块的大小、位置，以及这个区块有没有和其他同级区块重叠。

## 2. 目标与边界

**目标**

- 编排模式选中区块（或选中节点时取其所在区块）时，检查器显示：
  - 范围 `x min–max / y min–max`、宽高、中心点、面积与画布占比；
  - 与同级区块的重叠列表及重叠比例（占较小块），无重叠时明确显示「无」。
- `atlas_map.py audit` 对同一 `level` 的手写 `map_layout.regions` 多边形与渲染期派生 L1 区块做重叠检查，重叠面积达到较小块的 0.5% 时输出 warning，不阻断构建；派生项在 warning 里标注「派生」。
- 前端与审计使用同一口径：同级 = `level` 相同（L1 对 L1、L2 对 L2）；重叠比例 = 交集面积 / 较小块面积；阈值 0.5%。

**非目标**

- 不改变 `map_layout` 数据契约、区域生成算法、拖拽与避让逻辑。
- 不新增 `map_layout` 字段，不把计算结果写回数据文件。
- 审计检查手写 `regions` 与渲染期派生 L1 区块；渲染期派生的 L2 区块由像素场保证互斥，不在静态审计内。编辑器侧按解析后的完整模型计算（含全部派生区块）。
- 审计不计算派生 L2 像素场，也不改变 `map_layout` 数据契约或渲染算法。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| 已有区块包围盒 | `template/50-map-model.js` 的 `map2dBlockBounds` | 只用于拖拽越界判断，未展示给用户 |
| 检查器缺区块信息 | `template/70-map-ui.js` 的 `syncMapInspector` 只显示层级/派生/影响节点数 | 需要新增只读指标区 |
| 审计未查重叠 | `scripts/novel_atlas/map/audit.py` 只校验区域 polygon 合法性 | 需要新增同级重叠 warning |
| 现有求交只支持凸多边形 | `atlas2dIntersect` 是 Sutherland–Hodgman | 非凸/带洞区块改用网格采样求交，兼容手写与像素场轮廓 |

## 4. 方案

1. **前端模型**（`template/50-map-model.js`）新增纯函数：
   - `map2dRegionParts` / `map2dRegionBounds` / `map2dRegionArea` / `map2dRegionContains`（支持 `parts` 与 `holes`）；
   - `map2dRegionOverlap(a, b)`：包围盒快速排除，相交区域 64×64 采样求交，返回 `{area, ratio}`；
   - `map2dBlockMetrics(regionId)`：返回区块 bounds、宽高、中心、面积、同级重叠列表（ratio ≥ 0.5%）；
   - `map2dBlockRegionOf(placeId)`：选中节点时找其所属最深区块（优先 L2，其次 L1）。
2. **编排检查器**（`template/70-map-ui.js`、`viewer.html`、`60-map.css`）：新增 `#miBlock`，区域选中显示该区块指标；节点选中显示「所在区块」指标；有重叠时用主题强调色标出，无重叠显示「无」。
3. **审计**（`scripts/novel_atlas/map/overlap.py` + `derived.py` + `audit.py` + `contracts.py`）：
   - 纯函数 `region_overlap(a, b)`、`find_region_overlaps(regions, levels)`；
   - `derived.py` 复刻渲染期 `buildAtlasRegionsByLandmarks` 生成 L1 凸包所需的最小链路：主图 stamp 策略与宽度、同级素材框避让、L4 收拢、子树节点坐标与 0.9 外扩（不含素材外框）；已有手写 L1 轮廓的层不派生；
   - 同 `level` 且 `layer` 合法的区域（手写 + 派生 L1）两两检查；包围盒不相交跳过；相交区域 64×64 采样；
   - 重叠比例 ≥ `REGION_OVERLAP_MIN_RATIO`（0.5%）时 `report.warn("map", "同级区块重叠：...")`，派生项标注「派生」并给出对应处理建议；
   - `map/contracts.py` 登记阈值并生成契约速查行。
4. **测试**：node harness 测区块 bounds/面积/带洞包含/重叠/阈值与节点所属区块；Python 单测测采样重叠、派生 L1 与 `audit_data` warning；跨语言契约测试比对 Python 派生 L1 凸包与 viewer 实际渲染结果；补文档与方案。
5. **文档**：`schema-spatial.md` 契约速查重生成，`map.md` 补检查器显示与审计说明，`功能文档.md` / `web-contract.md` 同步。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| 展示位置 | 编排检查器 + audit 都加 | 用户确认「两者都加」；编辑器实时反馈，审计静态兜底 | 只做一处 |
| 同级口径 | `level` 相同 | 与「同级区块」直觉一致，L1/L2 分别检查 | 仅同父级 |
| 重叠比例 | 交集面积 / 较小块面积 | 能看出较小块被压了多少；对嵌套/被包住更敏感 | 交集 / 并集（IoU） |
| 判定阈值 | 0.5% | 低于阈值多为边缘平滑误差，与像素场兜底 0.8% 同量级 | 0% 任何接触都报 |
| 求交算法 | 包围盒排除 + 64×64 网格采样 | 兼容非凸与带洞多边形，前后端口径一致，实现简单 | 通用多边形裁剪算法 |
| 派生区块审计 | 审计手写 `regions` + 渲染期派生 L1 区块 | 用户反馈蛊真人西漠/南疆/北原/中洲的派生 L1 重叠未被检出；L1 凸包只依赖节点避让与素材外框，可在 Python 复刻；派生 L2 由像素场保证互斥，仍不审计 | 只审计手写区域（漏报 L1）；在 Python 复刻 L2 像素场（成本高且非本次问题） |

## 5. 影响范围、风险与回滚

- 影响：`template/50-map-model.js`、`template/70-map-ui.js`、`template/viewer.html`、`template/60-map.css`、同步产物 `skills/novel-atlas/template/viewer.js`（及 viewer.html/css）；`scripts/novel_atlas/map/{contracts,overlap,derived,audit}.py`；`skills/novel-atlas/references/{schema-spatial,map,web-contract}.md`；`docs/功能文档.md`、`docs/ARCHITECTURE.md`；`tests/_map_viewer_harness.py`、新增 `tests/test_map_block_metrics.py`；`demo/index.html`。
- 风险：采样求交在极端细长重叠上精度有限 → 阈值过滤边缘误差，显示保留一位小数；派生区块可能因平滑产生极小重叠 → 0.5% 阈值；派生 L1 的 Python 复刻与 viewer 逻辑漂移 → 用跨语言契约测试锁定凸包一致；未写 `places[].type` 的旧书自动配图外框走名称正则回退，复刻只覆盖显式 stamp 与类型化地点 → 只可能少报、不误报；warning 不阻断构建。
- 回滚：revert 对应提交；无数据迁移。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 前端模型 | `python -m unittest tests.test_map_block_metrics -q` | bounds/面积/带洞/重叠/节点所属区块断言通过 | 通过：`Ran 11 tests ... OK`，覆盖 bounds/宽高/中心/面积、带洞区域不重叠、L1/L2 分组、节点所属最深区块、缺失区块返回 null、派生 L1 与 viewer 凸包一致 |
| 审计 | `python -m unittest tests.test_map_block_metrics tests.test_atlas_map -q` | 重叠区域出 `同级区块重叠` warning，不重叠不出 | 通过：`Ran 21 tests ... OK`；真实书审计 fictional 0 条、凡人 1 条（天南/乱星海 1.1%）、蛊真人 5 条派生 L1 重叠（南疆/中洲 7.4%、南疆/北原 0.6%、南疆/西漠 82.0%、中洲/北原 16.3%、中洲/西漠 38.1%），南疆/青茅山父子关系不再误报 |
| 派生 L1 复刻 | `test_derived_l1_matches_viewer_model` | Python 派生凸包与 viewer 渲染模型一致 | 通过：两个派生 L1 的 bbox 逐项误差 < 0.01 |
| 文档门禁 | `python -m unittest tests.test_contract_docs tests.test_design_docs -q` | 生成契约块与方案门禁通过 | 通过 |
| 全量测试 | `python -m unittest discover -s tests -q` | 全绿 | 通过：`Ran 880 tests in 59.954s, OK (skipped=1)` |
| 页面重建 | 按既有参数重建 `demo/index.html` 与真实书页面 | 退出 0，控制台无新错误 | 通过：demo 602.1 KB，凡人 3995.3 KB，蛊真人 6247.7 KB，均退出 0（本次未改前端/数据，页面无变化） |
| 同步校验 | `sync_skills.py --check`、`sync_version.py --check` | 一致 | 通过：指纹 `7caf047e401f`，版本标记 4.20.0 一致；skill 扁平分发含 `na_map_derived.py`，用 skill 入口审计蛊真人命中 5 条派生重叠 |

## 7. 决策记录

- 2026-12-19：用户确认展示位置为「两者都加」（编排检查器 + audit 静态检查）。
- 2026-12-19：口径确定：同级按 `level`；重叠比例占较小块；阈值 0.5%；采样网格 64×64；编辑器算解析后模型（含派生），审计只查手写区域（后在当日修订为审计同时覆盖派生 L1）。
- 2026-12-19：实现偏离——网格采样在边界会高估交集面积（相同多边形曾算出 101.6%），前后端都把交集面积夹到较小块面积上限；旧测试 `test_clean_layers_have_no_warnings` 的多个 L2 区域共用同一三角形，按新规则会重叠，已改为互不相交的多边形。
- 2026-12-19：修正误报——`r_qingmaoshan` 的 `layer` 指向父层 `p_nanjiang`、`name` 是层内 L3 子地点青茅山，按 layer 层级算会被当成 L1 与南疆比较并误报 100% 重叠；改为按区域名解析层内子地点、用子地点层级分组，并跳过祖先/后代关系（父区块包住子区域不算同级重叠），同时不再对指向层内子地点的区域名报「与 layer 不一致」。
- 2026-12-19：用户反馈——蛊真人地图里西漠、南疆、北原、中洲的区块面明显重叠，但审计一条没报。原因是这些 L1 没有手写 `regions`，由渲染期 `buildAtlasRegionsByLandmarks` 按节点/素材外框凸包派生，而审计只查手写 `regions`。修订：新增 `map/derived.py` 复刻主图 stamp 策略、素材框避让、L4 收拢与 L1 凸包；审计把手写区域与派生 L1 一起做同级重叠检查。蛊真人实测命中 5 对：南疆/中洲 7.4%、南疆/北原 0.6%、南疆/西漠 82.0%、中洲/北原 16.3%、中洲/西漠 38.1%，与 viewer 的 `map2dBlockMetrics` 完全一致；跨语言契约测试锁住 Python 凸包与 viewer 渲染结果。
- 2026-12-19：后续修复——避让约束落地后仍有 3 对派生 L1 重叠（南疆/西漠、中洲/北原、中洲/西漠），根因是 L1 凸包把素材外框（大素材高 13–20）和子 L2 面顶点撑进去。改为只用子树节点坐标凸包 + 0.9 外扩后，蛊真人派生重叠降为 0；Python `derived.py` 同步修改，跨语言测试继续锁定一致。
