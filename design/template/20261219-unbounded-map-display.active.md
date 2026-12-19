# 示意 2D 地图显示与编排不再受 0–100 生成画布限制

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-19 |
| 所属模块 | template |
| 需求来源 | 用户原话：「100x100不够大啊，编排的时候拖一下就没空间了，正常应该是限制生成的时候只在100x100内生成，但是显示是没有限制的。」 |

## 1. 原始诉求

> 100x100不够大啊，编排的时候拖一下就没空间了，正常应该是限制生成的时候只在100x100内生成，但是显示是没有限制的。

背景：示意 2D 地图用 0–100 归一化坐标作为生成画布，现有校验、模型、编排拖拽、派生区域和取景都把 0–100 当成硬边界。实际在「编排」里拖节点/区块，很快碰到 0 或 100 的边，不能再往外拖；用户希望 0–100 只是**生成阶段**的约束，**显示与编排**不设边界。

## 2. 目标与边界

**目标**

- 生成阶段仍以 0–100 为推荐画布：新生成/seed 的节点、区域、路线等初始坐标落在 0–100 内；默认 `canvasMode: "bounded"` 下校验仍按 0–100 严格拦截。
- 显示与编排不再被 0–100 夹住：编排拖拽节点/区块可以超出 0–100（负值或 >100）；含越界坐标的布局用显式 `map_layout.canvasMode: "free"` 标记后，显示/取景、派生区域、校验与 `apply-layout` 都放行。
- 取景范围 = 「0–100 生成画布 ∪ 当前全部内容包围盒」：内容全在 0–100 内时与现状逐像素一致；越界后按并集适配。
- 派生 L2 像素场与 L1 底形随内容范围动态扩展，拖出去的节点仍被区域面包住。
- 编排拖拽去掉 0–100 夹取；拖到舞台边缘时视图自动平移，松手后若内容超出 0–100 则重新适配。

**非目标**

- 不改 `map_layout.canvas` 的 `[100, 100]` 定义（它仍是生成画布的归一化基准）。
- 不改 M1 拓扑 / M2 证据方位 / 局部图抽屉的坐标体系与交互（局部图仍是 0–100 本地画布）。
- 不改纸底九宫格、题签、印章、罗盘、免责小印的固定 UI 规则。
- 不自动改写已有书的 `spatial.json`；不改 `places` / `spatial_relations` 的证据语义。
- 不把 0–100 改成可配置画布尺寸（例如 200×200）。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| 编排拖拽被夹在 0–100 内 | `template/70-map-ui.js:86-97`：`dx = Math.max(-b.minX, Math.min(100 - b.maxX, dx))`，y 同理 | 拖到 0 或 100 边界即停，没有向外空间 |
| 模型构建时节点坐标被夹回画布 | `template/50-map-model.js:1147-1150`：`n.x = Math.max(2, Math.min(98, n.x))`、`n.y = Math.max(3, Math.min(97, n.y))` | 即使数据坐标超出 0–100，显示模型也会把它们拉回边界 |
| 全图取景固定映射 0–100 | `template/50-map-model.js:1421-1448`：`map2dLayer === 'all'` 时 `baseKx = rect.width / 100, baseKy = rect.height / 100`，`x = y = 0` | 视口永远只显示 0–100；超出部分不可见。单层视图已按节点包围盒取景 |
| 派生区域面固定 0–100 网格 | `template/50-map-model.js:767-770` `CANVAS = [[0,0],[100,0],[100,100],[0,100]]`；`template/55-map-region-surface.js:129` `cell = 100 / G`，循环固定扫 0–100 | 节点拖出 0–100 后，L2 像素场与 L1 派生底形不会覆盖它 |
| 校验/写回把 0–100 当硬约束 | `scripts/novel_atlas/map/audit.py:286/325/377/467/502/538/584` 与 `scripts/novel_atlas/validate/places.py:122-130/223-226/304-307/365-389/423-424` 对坐标越界报 error；`scripts/atlas_map.py:159-185` `apply-layout` 有 error 就拒绝写回 | 编排导出超界坐标后无法写回，也无法通过构建前校验 |
| 导出 JSON 缺生成字段 | `template/70-map-ui.js:456-471` 导出的 `map_layout` 只含 nodes/regions/routes/terrain/atlas/political_regions/time_slices，缺 `mode/canvas/note`；`apply-layout` 用导出对象整块替换 `map_layout` 后 audit 会报缺字段 | 编排导出写回链路本身缺字段，本次一并补齐并支持 `canvasMode` |
| 文档与契约写明 0–100 | `skills/novel-atlas/references/schema-spatial.md` map_layout 字段表、`scripts/novel_atlas/map/contracts.py:48-73` 生成契约速查 | 生成侧口径需同步更新为「生成在 0–100 内，`canvasMode: "free"` 时显示/编排不受限」 |

事实与推断：

- 纸底 `drawAtlasPaper` 与固定 UI 是屏幕空间绘制，内容按世界→屏幕变换绘制并裁剪到纸面内框，因此只要世界→屏幕变换按内容范围计算，显示层天然可以承载 0–100 之外的坐标。
- 节点标签、建筑 stamp、路线、势力面都通过 `atlasWorldScreen` / `mapView` 变换，坐标本身不依赖 0–100 上限（实现时逐项核对）。
- 像素场函数 `atlas2dSurfaceMasks` 的网格范围写死为 0–100（`cell = 100 / G`），要跟随扩展需支持传入世界矩形与 `gx/gy`；默认不传时保持 0–100、150×150 的旧算术，保证已有书逐像素一致。

## 4. 方案

1. **数据标记 `map_layout.canvasMode`**：可选枚举 `bounded`（默认）/ `free`。`bounded` 下 `audit` 与 `validate` 仍按 0–100 严格校验；`free` 下坐标只要求有限数字（结构、点数、枚举等校验不变）。`contracts.py` 增常量与契约行并重生成 `schema-spatial.md` 契约速查；`audit.py`、`validate/places.py` 各自读取 `canvasMode` 并放宽坐标范围检查。
2. **模型（50-map-model.js）**：
   - `atlasFreeCanvas()` 读 `canvasMode === 'free'`；`bounded` 下保留现有节点夹取（x 2–98、y 3–97），`free` 下不再夹取。
   - 新增 `map2dContentExtent(model)` 汇总节点（含 `_fp` 足迹）、区域/势力面多边形与 `label_at`、路线 `curve`、地形点/湖/岛链、无 attach 的 stamp 坐标。
   - `mapFit()` 全图层：内容全在 0–100 内走现有 `kx=w/100, ky=h/100, x=y=0` 原路径；否则取 `[min(0,ext.minX)…max(100,ext.maxX)]` 并集，按 `baseKx/baseKy` 同倍率缩放到舞台并居中（保持 0–100 画布原有横纵比例，不拉伸）。
   - 单层视图沿用现有节点包围盒取景。
   - 本地快照/恢复、导出 JSON 带上 `canvasMode` 与 `mode/canvas/note`；导出时若 `canvasMode === 'free'` 或坐标有越界自动写 `canvasMode: "free"`。
3. **派生区域面（55-map-region-surface.js + 50-map-model.js）**：
   - `atlas2dSurfaceMasks` / `atlas2dSurfaceFromMask` / `atlas2dMaskDilate` / `atlas2dSurfaceEdges` / `atlas2dSurfaceLoops` 支持 `bounds {x0,y0,x1,y1}` 与 `gx/gy`；不传时等价于旧的 `0–100 / G×G`。
   - `atlas2dRegionWorld(allNodes, authored)`：内容全在 0–100 内返回旧参数；有越界时仅向越界方向扩到内容 + 余量（`regionRadius.max + regionPadding + 2`），网格分辨率按约 0.667 世界单位/格扩展并夹在 `[G, 360]`。
   - `buildAtlasRegionsByLandmarks` 与旧 `content` 路径都传入该 bounds；局部图 `72-map-detail.js` 调用保持默认 0–100 不变。
4. **编排交互（70-map-ui.js）**：
   - `mapApplyBlockDrag` 去掉 0–100 夹取；拖动后区块超出 0–100 时自动把 `MAP_LAYOUT.canvasMode` 置 `free` 并标 dirty。
   - 拖动中指针进入舞台边缘 42px 内按距离加速自动平移（rAF 循环，最大约 14px/帧），同步重算拖拽偏移，实现连续向外拖。
   - 松手后重算模型；若内容超出 0–100 则 `mapFit()` 重新适配。右键拖拽平移、滚轮缩放、`100%` 复位逻辑不变。
5. **文档**：`schema-spatial.md`（map_layout 字段表 + 契约速查 + 示意坐标说明）、`map.md`（生成在 0–100；编排越界写 `canvasMode: "free"`；审计/写回口径）；同步 skill 副本。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| 显示/取景范围 | 0–100 ∪ 内容包围盒；内容全在 0–100 时保持现状，拖出后按并集适配 | 兼容已有书与截图；越界后全部内容可见 | 默认 0–100 + 另加适配按钮；纯内容包围盒实时缩放 |
| 超界坐标的校验与写回 | 显式 `canvasMode: "free"` 标记；编排导出含越界坐标时自动写入，未标记仍按 0–100 严格校验 | 生成态仍有硬拦截，编排态可写回，旧数据零变化 | 无条件放宽为 warning；保持 error 拒绝写回 |
| 派生 L2/L1 区域面 | 随内容范围动态扩展像素场网格 | 拖出去的节点仍被区域面包住，不出现面外孤点 | 固定 0–100；只随整块平移 |
| 拖拽取景体验 | 去掉夹取 + 边缘自动平移 + 松手后内容越界时重新适配 | 可连续向外拖，且不打断普通缩放编辑 | 不自动平移；保留夹取只放大生成画布 |

## 5. 影响范围、风险与回滚

- 影响：`template/50-map-model.js`、`template/55-map-region-surface.js`、`template/70-map-ui.js`；`scripts/novel_atlas/map/{audit.py,contracts.py}`、`scripts/novel_atlas/validate/places.py`；`skills/novel-atlas/references/{schema-spatial.md,map.md}` 及同步副本；`tests/test_map_two_scale.py`、`tests/test_contract_docs.py` 相关断言。
- 保持不变：`map_layout.canvas = [100,100]`、M1/M2 视图、局部图坐标口径、已有书数据、固定 UI 与纸底样式；`canvasMode` 缺省为 `bounded` 时输出与现状逐像素一致。
- 主要风险：像素场扩展后网格分辨率/性能；取景扩展后与旧截图产生像素差（用「内容全在 0–100 走旧路径」规避）；`apply-layout` 对无标记越界数据仍严格拦截（符合预期）。
- 回滚：按提交回退模板、校验与文档改动即可，无数据迁移。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 单元 / 契约 | `python -m unittest tests.test_map_two_scale tests.test_contract_docs tests.test_design_docs -q` | 93 tests OK（1 skipped）：bounded 夹取 / free 不夹、区域面 bounds 扩展、快照与审计断言通过 | 通过：93 tests OK（1 skipped） |
| 真实书回归 | 重建 `output/蛊真人`（1600×1000 Chrome 无头截图），并用 `.tmp/gzr-free-book` 把商家城移到 x=135 + free 后重建验收 | 蛊真人（bounded）截图逐像素不变；free 页节点 x=135 不被夹回、可见且 `apply-layout` 通过；编排模拟拖拽到 x=195 并自动重适配 | 通过：bounded 截图 `cmp` 一致；free 页 `stampsDrawn=18`、零控制台报错；apply-layout 警告 4 / 错误 0；拖拽后 inspector 显示 (195.3, 55.0) |
| 全量测试 | `python -m unittest discover -s tests -q`；`python scripts/sync_skills.py --check`；`python scripts/sync_version.py --check` | 全绿、同步零漂移、版本标记一致 | 通过：856 tests OK（1 skipped）；指纹 b1f429cc0320；VERSION 4.18.0 一致 |

## 7. 决策记录

- 2026-12-19：记录用户诉求——0–100 只限制生成阶段，显示与编排不受限制。已建 WIP。
- 2026-12-19：grill 第 1 轮（用户拍板）：取景范围选「0–100 ∪ 内容包围盒」；超界校验选「显式 free 标记（`canvasMode: "free"`），编排导出越界时自动写入，未标记仍严格校验」；派生区域面选「随内容范围动态扩展」；拖拽体验选「边缘自动平移 + 松手适配」。
- 2026-12-19：实现偏离与验证——`atlas2dRegionWorld` 与 `map2dContentOutside` 对「越界」只认源坐标，不把素材足迹/派生面越出 0–100 算作自由画布，保证蛊真人等已有书截图逐像素不变（曾因足迹导致像素差，已修正后复测）。边缘自动平移方向修正为视图反向平移，否则指针在右边缘时节点会往左走。
- 2026-12-19：按功能变更升 VERSION 到 4.18.0、补 CHANGELOG 并运行 `sync_version.py --write`；`sync_skills.py` 同步模板与脚本副本。
