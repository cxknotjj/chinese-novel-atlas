# stamp 宽度改为世界单位（与画布宽高解耦）+ regen 计入自动配图与外框占位

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-22 |
| 所属模块 | template |
| 需求来源 | 用户截图（东海岛图叠成一片）：「如何避免这种情况。stamp特别多，一级区块空间特别小。」→ 选「按 A+B 做」 |

## 1. 原始诉求

> 如何避免这种情况。stamp特别多，一级区块空间特别小。
>
> 按A+B做

宽画布 `[240,100]` 上线后，《蛊真人》东海出现 13 张 stamp（12 张自动岛图 + 1 张显式登天野）互相压叠、岛图溢出东海边界压到怜云福地。原因是 stamp 宽度仍按「画布宽百分比」绘制，宽画布下在世界坐标里膨胀了 2.4 倍；同时 `regen` 只把显式 `atlas.stamps[].attach` 计入 L1 权重与间距，自动配图完全没算。用户拍板按 A（stamp 世界单位化）+ B（regen 计入自动配图与占位外框）修复，不做 C（不改 `maxPerRegion` / 不砍配图数量）。

## 2. 目标与边界

**目标**

- stamp `w` 改为**世界 x 单位**（相对 100 宽基准）：`attach` 后世界宽 = `w × 1.4`（`ATLAS_STAMP_SCALE`），屏幕宽 = 世界宽 × 当前横向缩放（`mapView.kx`，已含缩放）；`[100,100]` 旧数据渲染不变，`[240,100]` 下岛图从 13.4 世界单位回到 5.6。
- 占位外框高度按画布宽高比折算：`{w + 0.3, w × 3.03 × H / W + 0.9}`（`[100,100]` 不变；`[240,100]` 为 1.26w+0.9），前端 `50-map-model.js` 与 Python `derived.py` 同口径。
- `regen` 用 `derived.resolve_nodes` 的 `main_stamp` / `fp`（含自动配图）排布：L1 treemap 权重按真实外框面积（显式 + 自动）；节点间距用外框盒判定；L1 有机底形凸包包含 stamp 外框角点。
- 《蛊真人》重排重建：东海等 stamp 不再重叠、不溢出区块；audit 0 错误、0 几何 warning。

**非目标**

- 不改 `atlas.maxPerRegion`（保持 20）、不改自动配图选图规则与宽度档位、不减少配图数量（C 不做）。
- 不改 L2 像素场半径公式、L1/L2 归属、主图 `mainHidden` 规则。
- 不改自由 stamp（无 `attach`）的 x/y 排布规则，只统一宽度口径。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| 宽画布下岛图在世界坐标里膨胀 2.4 倍 | `60-map-surface.js::drawAtlasStamp`：`w = wWorld/100 * rect.width * mapZoomScale()`；`[240,100]` 下 5.6% 宽 = 13.4 世界 x 单位（旧 `[100,100]` 为 5.6） | stamp 宽度按屏幕/画布宽百分比，未随宽画布归一 |
| 模型占位与绘制不同口径 | `50-map-model.js::stampWorldSize` / `derived.py` L692：`fp = {w: w+0.3, h: w*3.03+0.9}`，把百分比数字当世界单位；`[240,100]` 下实际绘制宽是占位的 2.4 倍 | 避让按小框算，等于没避 |
| 东海 13 张 stamp 挤不进区块 | 实测：东海 13 张（12 自动 + 1 显式），每张 ~168 世界单位²，合计 ~2180；区块 bbox 43.0×36.2 ≈ 1556（有机底形覆盖 ~1100）；stamp 框 5 对重叠 | 物理上放不下，必然叠 + 溢出 |
| L1 权重漏算自动配图 | `regen.py::_layout_nodes`：`stamped = {s.attach for s in atlas.stamps}`（18 条显式，东海仅 1 条）；`_nodes_area = 节点数×10 + 显式 stamp×65`。权重：南疆 1965 / 中洲 1600 / 北原 1220 / 东海 575（8.7%） | 东海格子被严重低估 |
| 自动配图数量多 | `atlas.maxPerRegion = 20`（默认 2），东海 29 个 L3 根 → 12 张岛图（`ATLAS_AUTO_STAMP.island w=4.0`） | 数据配置放大问题，但本次按 A+B 不动配置 |
| Python 侧已有可复用的自动配图预测 | `derived.py::_auto_stamp_w` / `resolve_nodes` 已复刻 `atlasAutoStamp` 与 `fp`，`audit` 已在用 | regen 可直接复用，不写第二份 |

事实与推断：以上均已读码与实测确认；重排后 stamp 不再重叠、东海格子变大待重排后验证。

## 4. 方案

1. **A：stamp 宽度世界单位化**
   - `template/60-map-surface.js::drawAtlasStamp`：`const w = wWorld * (mapView.kx || mapView.k || 1);`（`h` 仍按图片宽高比）。
   - `template/50-map-model.js::stampWorldSize`：`fp = { w: w + 0.3, h: w * 3.03 * H / W + 0.9 }`（`atlasCanvasSize()`）。
   - `scripts/novel_atlas/map/derived.py` L692 同公式（`canvas_size(ml)`）。
   - `scripts/novel_atlas/map/audit.py` 的 `w` 偏大提示改为按画布宽换算占比（`w × 1.4 / W × 100%`）；`contracts.py` 的 `w` 行改为世界 x 单位语义；`schema-spatial.md` / `web-contract.md` / `map.md` 同步。
2. **B：regen 计入自动配图与外框**
   - `regen.py::_layout_nodes` 增加 `places` / `asset_types` 参数，调用 `derived.resolve_nodes({"places": places, "map_layout": layout}, asset_types=asset_types)` 取每个地点的 `main_stamp` 与 `fp`。
   - `_nodes_area(nodes, fps)`：`节点数 × NODE_AREA + Σ fp.w × fp.h`（显式 + 自动都算）；L1 treemap、簇/叶权重都用它。
   - `_far_enough` / `_around` / `_random_in_rect` / `_place_nodes` 支持 `fps`：涉及带外框节点时用外框盒判定（`|dx| < (fw1+fw2)/2 + 0.2 且 |dy| < (fh1+fh2)/2 + 0.2` 为冲突），其余仍用欧氏最小间距。
   - `organic.py::generate_region_organic` 接收 `stamp_fps`，把外框四角并入节点凸包点集，L1 底形包住 stamp。
   - `map_organic.py::_run_full` 传入 `atlas_asset_types(root)`；`regenerate_map_layout` 签名加 `asset_types=None`。
3. **数据与分发**
   - 用新 regen 重跑《蛊真人》（挑无几何 warning 的 seed）→ `audit` / `validate` → 重建 `output/蛊真人/index.html` 与 `demo/index.html`。
   - 升版本 `4.23.0` + CHANGELOG；`sync_version.py --write/--check`、`sync_skills.py`（注意 3 MiB 门禁）。
4. **测试**
   - `tests/test_map_canvas.py` 增：宽画布下 `fp.h` 按 `H/W` 折算；regen 权重含自动配图（同数据下带自动配图 L1 分到更大格子）；带 stamp 的合成布局重排后外框盒无重叠；L1 底形包含 stamp 外框。
   - 旧 `[100,100]` 行为回归：`test_map_two_scale` / `test_map_organic` / `test_map_regen` 全绿。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| stamp `w` 语义 | 世界 x 单位（相对 100 宽基准），屏幕宽 = 世界宽 × `mapView.kx` | 与节点/区块同处世界坐标；`[100,100]` 行为不变；宽画布下 stamp 不再随 W 膨胀 | 保留「画布宽百分比」只改占位（stamp 仍相对世界变大，东海放不下） |
| 外框高度折算 | `h = w × 3.03 × H / W + 0.9` | 沿用 3.03 基准（含视口宽高比与余量），按画布纵横比折算；`[100,100]` 不变 | 固定 3.03（240 宽时竖向占位虚高 2.4 倍）；按素材真实宽高比（Python 侧无图尺寸，前后端会漂移） |
| regen 自动配图来源 | 复用 `derived.resolve_nodes` 的 `main_stamp` / `fp` | 与前端 `atlasStampPlan` / `stampWorldSize` 同口径，单一真相 | 在 regen 里重写一份自动配图规则（漂移） |
| 是否做 C（降 `maxPerRegion` / 砍配图） | 不做 | 用户只选 A+B；A+B 后东海 13 张岛图占 ~640 单位²，能放进放大后的格子 | 降名额（改变数据表现，用户未选） |
| 重排种子 | 重排后挑 0 几何 warning 的 seed 并记录 | 与宽画布重排同做法 | 固定沿用 seed 7（可能出 L1 重叠 warning） |

## 5. 影响范围、风险与回滚

- 影响：`template/50-map-model.js`、`template/60-map-surface.js`、`scripts/novel_atlas/map/{regen,derived,organic,audit,contracts}.py`、`scripts/map_organic.py`、`skills/novel-atlas/` 副本与文档、测试、`output/蛊真人` 数据与页面、`demo/index.html`、`VERSION` / `CHANGELOG.md`。
- 保持不变：`[100,100]` 旧数据渲染（w 语义在 100 宽下数值等价）；`maxPerRegion`；自动配图选图与宽度档位；L2 半径公式；主图隐藏规则。
- 主要风险：`w` 语义变化影响所有 stamp（含自由摆放的地形/植被 stamp）——在 240 宽画布下相对画布变小 2.4 倍，属于 A 的预期效果，需重建页面肉眼确认；regen 盒判定可能降低装填率导致个别 L1 变挤 → 重排后看 audit 与截图；skill 包 3 MiB 门禁 → 新增代码后核对体积并压注释。
- 回滚：回退本次提交并恢复 `.tmp` 备份（重排前再备份 `spatial.json` / `atlas/spatial.json` / `index.html`）。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 单元 / 契约 | `python -m unittest tests.test_map_canvas tests.test_map_two_scale tests.test_map_organic tests.test_map_regen tests.test_atlas_map tests.test_validate tests.test_contract_docs -q` | 宽画布外框折算、自动配图计入权重、stamp 盒无重叠、旧数据行为不变 | 通过：179 tests OK（`test_map_canvas` 新增 4 项） |
| 真实书回归 | `map_organic.py --book output/蛊真人 --seed 7 --all` → `audit` / `validate` / `build`；Chrome 无头截图检查东海 | 东海 stamp 不重叠、不溢出；audit 0 几何 warning；无报错 | 通过：12 区块 / 513 节点；audit 0 错误 4 警告（3 条原有 attach + 1 条区域半径截断，0 几何 warning）；东海 13 张 stamp 外框重叠 0 对（修复前 5 对），全图 44 张仅剩 1 对（历史显式嵌套 L3「商家城」与「商量山」）；东海区块 43×36 → 55×58 世界单位，岛图不再溢出；截图确认岛图分散在东海内、0 控制台报错 |
| 全量测试 | `python -m unittest discover -s tests -q` | 全绿 | 通过：912 tests OK |
| 同步 / 检查 | `sync_skills.py --check`、`sync_version.py --check`、`pack_skill` 体积 | 一致且在 3 MiB 内 | 通过：skill 指纹 `cce497f4be8d`；版本 4.23.0；skill 解压体积 3,145,014 B（上限 3,145,728，余 714） |

## 7. 决策记录

- 2026-12-22：用户对「如何避免 stamp 多、一级区块小」选择按 A+B 做（A：stamp 宽度世界单位化；B：regen 计入自动配图与外框占位），不做 C。
- 2026-12-22 实现补充：
  - `_node_inner` 按素材外框给节点格内留边（上 0.78h、下 0.22h、左右 w/2），保证框留在自己格子；有地标的 L2 簇 side 按外框面积放大。
  - `apply_organic_layout` 互相收边时，离岸小岛压到同 level 区块直接去掉（避免岛图越界重叠）。
  - 蛊真人沿用 `--seed 7`（新排布下仍 0 几何 warning）；skill 3 MiB 门禁通过压注释与紧凑写法满足（余 714 B）。
