# 势力区块在编排与运行时随下属地点位置联动（固定底形 + 局部鼓包）

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-25 |
| 所属模块 | template |
| 需求来源 | 用户原话：「让势力区块也跟地点区块一样，能够随着下属地点的位置变换而改变。重点在前端的编排功能」 |

## 1. 原始诉求

> 让势力区块也跟地点区块一样，能够随着下属地点的位置变换而改变。重点在前端的编排功能

当前编排模式下拖动单个地点节点或单个 L2/L3 地理区块时，地理区块面会按「固定底形 + 局部鼓包」实时变形包住新位置，而势力面（`political_regions`）大多数情况下轮廓停在原地不动，成员地点被拖出势力色块之外；松手重算模型与保存/导出后也仍然停在旧轮廓。用户要求势力区块复用地点区块的跟随机制，重点落在前端编排交互链路（拖动实时预览 → 松手建模 → 本地保存/恢复 → 导出写回）保持一致。

## 2. 目标与边界

**目标**

- 采用「固定底形 + 局部鼓包」：落盘 `pr.polygon` 作为固定底形，模型有效 `polygon` 由底形 + 当前下属位置实时计算；在 `buildMap2dModel` 全局建模中生效（普通视图、编排拖动中、松手后一致）。
- 鼓包取点 = **下属节点中心 + 下属地理区块面顶点**（`pr.places` 行政子树节点，及 `own.id`/`r.layer` 属于该子树的成员 `regions` 区块多边形顶点；成员行政祖先区块不算下属）。拖动下属地理区块时，其区块面移动必须带动势力面跟随。
- 行为不变量沿用地理区块既定契约：点在底形内不鼓包、出界方向局部外鼓包住目标、拖回底形内恢复底形、不限制拖动距离、不涉及的势力面不动。
- 整块拖动（满足既有刚性条件 `layerIn || (ps.length && ps.every(inBlock))`）时势力底形与 `label_at` 按同一 `(dx, dy)` 刚性平移，保持相对形状；部分成员移动时底形不动、仅有效轮廓局部鼓包。
- 松手 `computeMapModel()` + `bakeResolvedLayout()` 后结果不回弹（与建模重算一致）；本地保存/刷新恢复与导出 JSON 经 `atlas_map.py apply-layout` 写回后，重算出的有效势力轮廓与保存/导出时模型显示一致。
- 不改变 `political_regions` 数据契约：仍为单外环 `polygon` 与可选 `label_at`，不输出 `parts`/`holes`，不新增落盘字段；`label_at` 有显式值时保持在底形锚点（底形是有效面子集，必在面内），缺省时按有效多边形计算锚点。

**非目标**

- 不把 Python `generate_political_shape` 的栅格 Dijkstra / 非成员排斥算法移植进前端；局部鼓包只向外扩、不为绕开外部非成员向内挖洞。
- 不支持在编排模式「直接拖动势力色块」去搬走下属地点（不新增势力面拖拽命中，不改现有「节点 > 地理区块」的编排命中规则）。
- 不改 `pr.places` 归属语义与 `places.parent` 行政树，不在拖动时增删势力成员。
- 不改 Python 静态势力面生成器 `generate_political_shape`、`map_organic.py`、`apply-layout` 与 `audit.py` 契约。
- 不改 `drawAtlasPolitical` 绘制结构、不新增 CSS 选择器或颜色；模板不写死任何书名/地名/势力名。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| 拖单个成员时势力面不动 | `template/50-map-model.js` `map2dTranslateLayout` 与 `map2dTranslateModel` 中 `political` 分支：仅当 `layerIn`（`pr.layer` 在拖动子树内）或 `ps.every(inBlock)`（全部 `pr.places` 在拖动子树内）时刚性平移 `polygon`/`label_at`；否则完全不更新 | 拖动单个节点或非全包 L2 时，势力面轮廓原地不动，成员直接跑出势力色块 |
| 松手后仍不回算势力轮廓 | `buildMap2dModel` 的 `political` 构建直接透传 `pr.polygon`、`pr.label_at`；`70-map-ui.js` `onpointerup` 只重跑 `computeMapModel()` + `bakeResolvedLayout()`（后者只写回节点 `x/y`） | 松手不会把跑出势力的成员包回去 |
| 地理区块有「底形 + 实时局部鼓包」既定机制 | `template/50-map-model.js:314-461` `atlasLocalBulgeGeometry(basePoly, baseParts, nodePts)`（`baseParts` 传 `null` 时返回 `{polygon, parts: null}`，只改受影响角度区间，其余底形顶点保留）、`:484-498` `atlasRegionWithLocalBulges`、`:500-527` `mapRefreshLocalRegions`、`:1392-1393` 建模全局应用；`map2dApplyBlockMove`（`:528-532`）依次执行 `translateLayout` → `translateModel` → `mapRefreshLocalRegions` | 地理区块拖动中实时更新 `mapModel.regions` 有效轮廓、松手建模重算；势力面复用同一函数与同一刷新挂点即可，无需改 `70-map-ui.js` 事件流 |
| 既有 ACTIVE 约束 | `design/template/20261220-region-base-local-bulge.active.md`（底形内不鼓包、拖回恢复、不限距离、JS/Python 同常数）；`design/scripts/20261223-political-tight-outline.active.md`（当时非目标为「不改编辑器拖拽与导出格式」，本次用户新诉求明确扩展该项，静态生成器与非成员排斥静态口径不变） | 新方案不推翻既有底形/静态生成契约，只把同一局部鼓包机制推广到势力面 |
| 静态落盘成员节点全在底形内，部分成员区块顶点在底形外 | 静态 JSON 实测：6 个势力面落盘节点坐标在 `pr.polygon` 外均为 0；成员区块顶点在外：`pr_jiuguomeng` 47/720、`pr_tiandaomeng` 45/360（其余 4 个为 0） | 静态坐标看只有九国盟/天道盟初始外鼓（运行期实际外鼓家数见下一行补充） |
| 运行期完整建模后初始实际有 4 家轻微外鼓（非 2 家） | Node 跑真实 `buildMap2dModel`：除九国盟/天道盟因成员区块顶点在底形外鼓出外，七玄门（成员节点「青牛镇」被建模碰撞避让推到 (38.39, 67.3) 出界）与黄枫谷（成员节点「藏书室」被建模避让/L4 收拢推到 (24.21, 61.1) 出界）也各有一处小鼓包；魔道六宗、正道盟 `sameAsBase: true`，6 家 `labelInside: true` | 鼓包按**实际绘制节点位置 + 下属区块顶点**包住成员，符合「随下属位置变化」口径；像素比对总差异仅 1585 px（约 0.1%），只涉及势力虚线边界 |
| 6 个势力面面积质心均在各自底形内 | 修正质心分母（`Σcr` 的 `cx/(3*Σcr)`）后实测全部 `inside base? True` | `atlasLocalBulgeGeometry` 的质心径向射线模型在现有数据上成立 |
| 前端鼓包性能实测（Node 跑真实模板代码） | 对凡人 6 个势力面调 `atlasLocalBulgeGeometry(poly, null, pts)`：初始含区块顶点（737/389/181 点输入）单次 0.07–2.83ms；模拟整块远移使成员点全出界（最多 737 点）单次 1.4–10.3ms | 单次最多约 10ms，实际拖动只刷新受影响势力面且只把出界目标传给 lobe，可逐帧跟手；无需顶点抽稀（保留精确 JS/Python 对拍） |
| `mapModel.regions` 已是有效区块面，`map2dRegionParts` 与 Python `region_parts` 同口径 | `buildAtlasRegions(effectiveAuthored)` 产出的 `mapModel.regions` 带 `polygon`（鼓包后有效面）、`parts`、`layer`、`id`；`map2dRegionPlace(r)` 与 Python `_region_place` 同规则；`map2dContentExtent` 已包含 `model.political` 用于松手 `mapFit()` | 拖动刷新放在 `mapRefreshLocalRegions` 尾部（地理区块先更新完）即可拿到最新下属区块面；`70-map-ui.js` 无需改动 |
| 现有测试不依赖 `translateModel` 直调，也未锁 `political` 平移 | 全仓 grep `translateModel` 仅出现在 `tests/_map_viewer_harness.py` 导出表；`test_map_block*.py` 无 `political` 断言；`test_map_interaction.py` 锁的是非编辑模式点击优先级（保持不变） | 可在不破坏既有测试的前提下收口 `map2dTranslateModel` 与 `mapRefreshLocalRegions` |
| 文档源与 skill 同步关系 | `sync_skills.py` 的 `is_own`：`skills/novel-atlas/references/*.md` 与 `SKILL.md` 为 skill 自有源文档（直接编辑）；`template/`、`scripts/` 由 `python scripts/sync_skills.py` 同步进 `skills/novel-atlas/` | 文档改 `skills/novel-atlas/references/` 源，代码同步跑 `sync_skills.py` |

事实与推断：以上均已读码或实测验证。`atlasLocalBulgeGeometry` 对强非星形多边形使用质心径向射线近似，与地理区块局部鼓包保持同一已知近似口径（不另写第二份算法）。

## 4. 方案

改动集中在 `template/50-map-model.js`，复用既有拖动调用链，不改 `70-map-ui.js` 与数据契约。

1. **势力鼓包纯函数（放在 `atlasRegionWithLocalBulges` 附近，复用相邻工具）**
   - `politicalMemberIds(pr)`：返回 `Set`，为 `(pr.places || [])` 各 `mapSubtree(pid)` 的并集（`places` 行政子树含自身）。
   - `politicalTargetPoints(memberIds, nodes, regions)`：收集 `nodes` 中 `memberIds.has(n.id)` 的 `[n.x, n.y]`，以及 `regions` 中满足 `(own && memberIds.has(own.id)) || (r.layer && memberIds.has(r.layer))`（`own = map2dRegionPlace(r)`）的成员区块经 `map2dRegionParts(r)` 取出的各 `part.polygon` 顶点；按 `x + ',' + y` 精确去重（不做坐标取整），跳过非有限坐标。
   - `politicalEffectivePolygon(basePoly, memberIds, nodes, regions)`：若 `basePoly` 非法返回其拷贝；否则调 `atlasLocalBulgeGeometry(basePoly, null, politicalTargetPoints(...))`，`out` 非空取 `out.polygon`、为空返回 `atlasClonePoly(basePoly)`；只返回单外环坐标数组，不碰 `parts`。
   - 标签锚点不另设包装函数：在调用处直接写三元 `Array.isArray(baseLabelAt) ? baseLabelAt.slice() : politicalLabelAnchor(polygon, name, regions, nodes)`（保持 `buildMap2dModel` 中 `politicalLabelAnchor(polygon, name, regions, visibleNodes)` 表达式原样可见，兼容 `test_map_region_label.py` 既有源码契约）。
2. **建模入口 `buildMap2dModel`（全局生效）**
   - 计算 `const allEffectiveRegions = buildAtlasRegions(effectiveAuthored); let regions = allEffectiveRegions;`（后续 `regions = regions.filter(...)` 只重绑变量、不改 `allEffectiveRegions`）。
   - `political` 映射中：计算 `memberIds = politicalMemberIds(pr)` 与 `polygon = politicalEffectivePolygon(pr.polygon, memberIds, nodes, allEffectiveRegions)`（`nodes` 用过滤 `visibleNodes` 前的全量已解算节点）；`label_at` 用上述三元（`pr.label_at` 或 `politicalLabelAnchor(polygon, name, regions, visibleNodes)`）。
   - 每个 `mapModel.political` 项附带内部底形 `_base: { polygon: atlasClonePoly(pr.polygon || []), label_at: Array.isArray(pr.label_at) ? pr.label_at.slice() : null }`（下划线内部字段，不进 `MAP_LAYOUT`、不进快照/导出 JSON；`pr.places` 继续存模型 `places`）。
3. **拖动平移与实时刷新收口**
   - `map2dTranslateLayout`（`MAP_LAYOUT` 持久底形）：保持现有刚性条件 `layerIn || (ps.length && ps.every(inBlock))` 平移 `pr.polygon` 与 `pr.label_at`；非刚性分支不动 `pr.polygon`/`pr.label_at`。
   - `map2dTranslateModel`（`mapModel`）：刚性分支同步平移 `pr._base.polygon`、`pr._base.label_at` 与 `pr.polygon`、`pr.label_at`；非刚性分支不改 `pr.polygon`/`pr.label_at`（留给紧随其后的统一重算）。
   - `mapRefreshLocalRegions(rootId, regionId)`：末尾在地理区块刷新完成后调用内部函数 `mapRefreshPoliticalRegions(moved, regionId)`：
     - 遍历 `mapModel.political`（要求 `_base.polygon` 合法）：`memberIds` 按 `pr.places` 求并集；`affected` = `memberIds` 与 `moved` 有任一交集，或 `regionId` 对应的 `mapModel.regions` 项是该势力成员区块；不满足 `affected` 直接跳过（不相关势力面保持原对象/原坐标）。
     - 对受影响项：`pr.polygon = politicalEffectivePolygon(pr._base.polygon, memberIds, mapModel.nodes, mapModel.regions)`；`pr.label_at` 用同一三元（`pr._base.label_at` 或 `politicalLabelAnchor(pr.polygon, pr.name, mapModel.regions, mapModel.nodes)`）。
   - `map2dApplyBlockMove` 现有三步顺序（`translateLayout` → `translateModel` → `mapRefreshLocalRegions`）保证：先移动底形（若整块）与成员节点/成员地理区块，再统一按最新位置重算受影响势力有效轮廓。拖动中每次 `mapApplyBlockDrag` 已调用 `map2dApplyBlockMove` 并 `drawMap()`，故天然逐帧生效。
4. **持久化一致性（零格式变更）**
   - `MAP_LAYOUT.political_regions[].polygon` 存底形，仅在整块刚性移动时平移；`bakeResolvedLayout()` 在松手/保存/导出前把模型最终节点 `x/y` 写回 `MAP_LAYOUT.nodes`；被拖动的地理区块底形 `MAP_LAYOUT.regions` 也由 `map2dTranslateLayout` 平移保存。
   - `mapLayoutSnapshot` / `mapApplySavedLayout` 与 `mapEditSave` / `atlas_map.py apply-layout` 现有逻辑已原样搬运 `political_regions` 与 `nodes`（`apply-layout` 走 `audit_data` + `validate` 校验 `polygon` 顶点在 `0–W/0–H` 内——注：底形本身在画布内，只要拖出 0–100 时已切 `canvasMode='free'`，`audit` 按 `free` 放宽坐标范围），重载建模经同一 `politicalEffectivePolygon` 纯函数重算出相同有效轮廓。
   - 无需改 Python `audit.py` / `contracts.py` / `apply-layout`（契约未变）。
5. **文档、skill 同步与版本**
   - 同步文档源 `skills/novel-atlas/references/{map,web-contract,schema-spatial}.md` 中关于编排平移与 `political_regions` 的段落（改为「整块刚性平移 + 部分成员出界局部鼓包，底形落盘、有效轮廓建模重算」）。
   - 同步 `docs/功能文档.md`（地图编排章节）与 `docs/ARCHITECTURE.md` 如涉及地图职责的描述；按 `docs/ARCHITECTURE.md` 改动地图核实无需新增地图字段（未加字段，`_base` 仅内存模型）。
   - 用户可感知行为增强属新功能：版本 `4.31.0 → 4.32.0`，改 `VERSION` 与 `CHANGELOG.md` 顶部新增 `4.32.0` 一节，跑 `python scripts/sync_version.py --write` 与 `--check`。
   - 跑 `python scripts/sync_skills.py` 同步 `template/` 进 `skills/novel-atlas/template/`（及合并的 `viewer.js`/`viewer.css`），再跑 `python scripts/sync_skills.py --check` 验证零漂移。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| 几何算法 | **固定底形 + 局部鼓包**（复用 `atlasLocalBulgeGeometry`） | 用户拍板（Q1 推荐项）；与地理区块完全同构、实时逐帧、拖回恢复、Python 有同常数实现 | JS 移植 Python 栅格 Dijkstra 非成员排斥生成器（重、无法逐帧、边界抖动） |
| 鼓包取点 | **下属节点中心 + 下属地理区块面顶点**，拖动下属区块也生效 | 用户自定义拍板（Q2 原话「下属节点加下属区块区块，拖动下属区块也要生效」） | 只取节点中心（拖区块时包不住区块面） |
| 生效范围 | **全局建模生效**（`buildMap2dModel` 也算） | 用户拍板（Q3 推荐项）；无特例，普通视图/编排/写回重载一致。已明确告知并接受：凡人初始有 4 家轻微外鼓（九国盟、天道盟因成员区块顶点在底形外；七玄门、黄枫谷因建模后各 1 个成员节点出界），魔道六宗、正道盟初始不变 | 仅编排会话临时生效（预览与最终页面不一致） |
| 直接拖势力面 | **本次不加**，只做下属跟随 | 用户拍板（Q4 推荐项）；保持「节点 > 地理区块」编排命中与势力面点击档案不变 | 支持直接拖势力色块带动下属（抢命中、改动大） |
| 标签锚点 | 显式 `label_at` 跟随底形锚点；缺省时按有效面 `politicalLabelAnchor` 算 | 底形是有效面子集，底形内锚点必在面内；与 L1 地理区块 `label_at` 不随局部鼓包漂移的既定做法一致 | 每次鼓包重算质心导致标签来回跳动 |
| 底形持久化 | 落盘/快照/导出存底形，有效轮廓按当前位置重算（引用 `20261220-region-base-local-bulge`） | 防止多次导出把鼓包逐次叠进底形导致「只涨不缩」；整块平移仍更新底形 | 导出时把含鼓包有效轮廓烘焙回 `polygon` |

## 5. 影响范围、风险与回滚

- 影响：`template/50-map-model.js`；新增 `tests/test_map_political_follow.py`（复用 `tests/_map_viewer_harness.py` 既有导出，harness 零改动）；文档源 `skills/novel-atlas/references/{map,web-contract,schema-spatial}.md`、`docs/功能文档.md`（必要时 `docs/ARCHITECTURE.md`）；`VERSION`、`CHANGELOG.md` 及 `sync_version.py` 标记文件；`sync_skills.py` 生成的 `skills/novel-atlas/` 同步副本；重建的 `output/凡人修仙传/index.html` 与 `demo/`。
- 保持不变：`political_regions` 落盘字段与单环 `polygon` 契约（无 `parts`/`holes`）、`drawAtlasPolitical` 绘制与点击命中、编排模式「节点 > 地理区块」拖拽命中优先级、`map_organic.py` 静态生成器、`apply-layout` CLI、Python `audit.py` 校验规则、`places.parent`。
- 主要风险与缓解：
  - **初始画面差异**：用户已拍板全局 + 区块顶点，凡人初始 4 家轻微外鼓（九国盟/天道盟因成员区块顶点，七玄门/黄枫谷因建模后各 1 个成员节点出界）；魔道六宗、正道盟及无势力面书（蛊真人/样例书）初始势力轮廓不变 → 用单测断言「成员全在底形内时初始 `polygon` 与底形逐点相等」，并对凡人改动前后普通视图截图比对确认只有势力虚线局部外鼓、其余元素不动、无报错。
  - **拖动双重位移**：若 `translateModel` 非刚性分支也搬了 `pr.polygon` 再叠加鼓包会错位 → 收口为非刚性分支不搬 `pr.polygon`，统一由 `mapRefreshPoliticalRegions` 从 `_base.polygon` 重算；测试断言多次连续 `blockMove` 后等于一次性移动到同终点再 `computeMapModel()`。
  - **底形与模型 `_base` 失步**：整块刚性移动时 `MAP_LAYOUT.pr.polygon` 与 `mapModel.pr._base.polygon` 必须同步平移；切阅读进度 `cutoff` 时模型整体重建（`_base` 从 `MAP_LAYOUT` 重新克隆）不残留旧位置。
  - **成员区块匹配口径**：`map2dRegionParts` 在 `r.parts` 非空时含离岸小岛顶点；与 Python `region_parts` 一致，若小岛不属于成员子树（`r.layer` 为父层时 `own.id` 区分）由 `(own.id in memberIds) || (r.layer in memberIds)` 严格限定，防止把祖先区块 `r_yueguo` 当成员并入。
- 回滚：`git revert` 本次代码提交并 `sync_skills.py` 重新同步、重建页面即可；不新增落盘字段，无需清理用户数据或 localStorage 快照（旧快照仍含合法 `polygon` 底形）。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 单元 / 契约（先红后绿） | 新增 `tests/test_map_political_follow.py`，先跑确认 4 个新行为测试失败（未实现），实现后跑 `python -m unittest tests.test_map_political_follow tests.test_map_block_drag tests.test_map_block_metrics tests.test_map_organic tests.test_map_political tests.test_map_interaction -q` | ①底形内成员初始 0 鼓包且 `polygon` 逐点等于底形、无 `parts`；②拖单个下属节点出底形实时鼓包且包含节点、未受影响势力不变、拖回逐点恢复；③下属成员区块被局部外鼓顶点撑开时初始/移动均包含区块代表点；④拖动下属地理区块时区块移动且势力面实时跟随包住其区块顶点；⑤整块移动满足刚性条件时底形与有效轮廓同步刚性平移；⑥连续拖动后与一次性移动 + `computeMapModel()` 重建一致（不回弹）；⑦快照保存/恢复后与重建一致；⑧JS 输出与 Python `local_bulge_geometry` 逐点一致；⑨`label_at` 始终在有效多边形内 | 通过：先红确认（4 例因未实现失败），实现后新增 9 例全部通过；相关回归组合 69 例（扩充前）及目标回归 29 例（含 `test_map_region_label`/`test_map_political`/`test_map_interaction`）全部 OK |
| 真实书回归 | 凡人 `validate.py`（经 `build.py` 内建完整校验与独立 `skills/novel-atlas/scripts/validate.py`）、`atlas_map.py audit`；重建凡人单文件与 demo link（带 `--bg-image`）；样例 `output/fictional` 跑 `scripts/validate.py` 与 `scripts/build.py --out .tmp/build-check`；新旧凡人普通视图截图逐像素对比 | 凡人 `validate`/`audit` 0 错误且警告数不增加；无势力面的蛊真人/样例书行为不变；凡人初始轻微外鼓仅限拍板范围内的势力虚线，建筑/编号/地名/地理区块不动 | 通过：凡人 `validate.py` 通过（0 错误 / 30 警告，与基线完全一致），`atlas_map.py audit` 通过（0 错误 / 7 警告，与基线完全一致）；样例 `validate.py` 通过（0 错误 / 2 警告）、`build.py` 成功；凡人重建页新旧普通视图 160 万像素中仅 1585 px（约 0.1%）差异 >20，位于 `(155,250,575,735)` 势力外圈，肉眼并排无差别，建筑图标、编号、地名、地理区块零位移；蛊真人确认 `political_regions` 为 0 |
| 浏览器编排实测 | Chrome headless 对真实凡人构建页注入 DOM PointerEvent 驱动编排，覆盖：单节点外拖（奇灵山）、部分拖下属 L2 区块（北凉国）、整块含全部 `places` 子树平移（建州）、安全边距内向内拖（排除边缘自动推镜干扰，并以对照势力面屏幕 bbox 差 `[0,0,0]` 证明镜头未动）、保存 localStorage 后换全新 Chrome 进程恢复再导出、`atlas_map.py apply-layout` 写回 `.tmp` 临时书副本、最终页桌面 1440 / 手机 390×844（同源 iframe 精确视口）/ demo link 冒烟与截图 | 拖动中（未松手）势力面实时变形、松手零回弹、导出与 Python 重算一致、写回后重载有效轮廓一致、`label_at` 可见、控制台无 `ReferenceError`/`TypeError`、手机 390 无横向溢出 | 通过：①单节点拖动 `w/h` 从 `98.4/77.8`→`109.5/83.8`，松手与导出后完全一致、对照势力面 diff `[0,0,0]`；②部分拖北凉国 L2 区块使九国盟面高 `154`→`174.8`、中心 y `91.9`→`102.3`（局部外鼓非刚性平移），松手完全一致、对照 diff `[0,0,0]`，截图确认虚线包住被拖区块；③整块刚性平移精确位移 `(-90,+70)` 松手差值全 0；④刷新恢复后导出与刷新前导出 `nodes` 0 差异、势力底形 `polygon`/`label_at` 0 差异、Python `local_bulge_geometry` 重算世界坐标有效轮廓完全一致；⑤`apply-layout` 退出码 0、`错误 0`；⑥最终构建页桌面/手机/demo `errs: []`，手机 `innerW=390`、`scrollW=390` 无横向溢出，6 个势力面全部绘制，桌面编排冒烟 `targetChanged: true, othersMoved: false, rebound: 0`；`node --check` 校验正式页抽出的全部内联脚本与 demo 外链 JS 全部通过 |
| 全量与发布门禁 | `python -m unittest discover -s tests -v`（CI 环境变量 `CI=true GITHUB_ACTIONS=true`）、`python scripts/release_check.py`、`python scripts/sync_version.py --check`、`python scripts/sync_skills.py --check`、`tests.test_design_docs`；`pack_skill.py` 打包 zip 解压到独立临时目录，在无仓库的 cwd 下用新装 skill 对 `output/fictional` 干净副本跑 `validate.py`、`atlas_map.py audit`、`map_levels.py`、`build.py` | 全部通过、版本 4.32.0 与副本一致、新装 skill 独立可用且产物含势力跟随代码 | 通过：全量 `Ran 976 tests ... OK (skipped=2)`（EXIT=0）；`release_check.py` 输出 `OK 发布前检查通过（4.32.0）`；`sync_version.py --check` 与 `sync_skills.py --check` 均 OK（指纹 eee8569b3e37）；新装 skill 4 条命令退出码全 0，打出的 `index.html` 含 `politicalMemberIds` 且不含已删除的中间包装层；`tests.test_design_docs` 通过 |

## 7. 决策记录

- 2026-12-25：用户提出「让势力区块也跟地点区块一样，能够随着下属地点的位置变换而改变。重点在前端的编排功能」。读码与实测确认当前缺口在 `political_regions` 仅整块刚性平移、无局部跟随，而地理区块已有 `20261220-region-base-local-bulge.active.md` 确立的「固定底形 + 局部鼓包」机制可复用。创建本 WIP 进入 grill。
- 2026-12-25 grill 第一轮（4 问）用户拍板结果：
  1. 几何算法 → **固定底形 + 局部鼓包**（推荐项）。放弃「前端移植非成员排斥生成器」。
  2. 鼓包取点 → 用户自定义填写：**「下属节点加下属区块区块，拖动下属区块也要生效。」** 即同时纳入下属节点中心与下属地理区块面，且拖动下属区块必须触发势力面跟随；未只选「下属节点中心」推荐项，也未选字面 B，而是明确要求「节点 + 区块」两类都纳入。
  3. 生效范围 → **全局建模生效**（推荐项）。因第 2、3 项组合，已在提问与选项说明中明确告知并经用户确认接受：凡人初始加载时九国盟（47/720 顶点）与天道盟（45/360 顶点）会因少量成员区块顶点在底形外而轻微外鼓包住它们，其余 4 家初始不变。
  4. 直接拖势力面 → **本次不加，只做下属跟随**（推荐项）。
  补充实测：Node 下对真实模板跑 `atlasLocalBulgeGeometry` 含区块顶点，初始单次 0.07–2.83ms、极端全出界单次最高约 10.3ms，无需抽稀；6 个势力面面积质心均在底形内。grill 决策点全部拍板完毕，补齐第 4–6 节定稿，进入先写复现测试再编码阶段。
- 2026-12-25 实现与浏览器验收补充记录（实现偏离已回写第 4 节）：
  - 真实运行期初始外鼓家数实测为 **4 家**（非静态估算的 2 家）：除九国盟/天道盟成员区块顶点在底形外，七玄门与黄枫谷各有 1 个成员节点在完整建模（碰撞避让 + L4 收拢）后落在底形外；鼓包按实际绘制节点位置包住它们，符合拍板口径。新旧普通视图逐像素对比仅约 0.1% 像素差异且全部落在势力虚线边界。
  - 标签锚点实现去掉了初稿的 `politicalLabelAt` 包装函数，改为两处调用点直接写三元表达式。原因：全量测试发现既有契约测试 `tests/test_map_region_label.py::test_political_label_centered_with_vertical_fallback` 断言 `buildMap2dModel` 内联出现 `politicalLabelAnchor(polygon, name, regions, visibleNodes)`；内联后不改旧测试且该契约测试通过。
  - 不修改 `tests/_map_viewer_harness.py`（`api.build()` 返回值已含 `political`）。
