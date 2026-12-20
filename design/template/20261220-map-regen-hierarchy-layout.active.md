# map_organic --all 按 places.parent 附属树重排节点（修复 L2 区块被切碎）

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-20 |
| 所属模块 | template |
| 需求来源 | 用户反馈「你这生成的啥啊，二级区块都被分割成了好几块」及「我都说了 l3 不是层级，你只防 l3，那 l2、l4 你不管了」 |

## 1. 原始诉求

> 你这生成的啥啊，二级区块都被分割成了好几块。
>
> 我都说了l3不是层级，你只防l3，那l2，l4你不管了？？？？？？？？？？

`map_organic.py --all` 重生成整张地图后，主图 L2 像素场区块（如王庭福地）被切成 5 片并带 1 个洞。修复必须按 `places.parent` 附属树统一处理 L2/L3/L4，不能只针对「有 L3 根地标的 L2」写特例。

## 2. 目标与边界

**目标**

- `--all` 的节点布局完全按 `places.parent` 附属树递归成簇：同父的兄弟分支互不穿插，父节点在簇内、子节点围绕父节点；L2、L3、L4 节点同等对待。
- 任何会生成像素场区块面的地点，其整个子树簇外围留出与渲染侧半径公式一致的安全边距（x 半径 `r + padding + clear + 余量`，y 半径 `(r + padding) × aspect + clear + 余量`），同父其他分支节点（含 L2/L3/L4 节点）必须落在边距外，主图 L2 区块保持单块无洞、不覆盖兄弟分支。
- 不改渲染、像素场、审计规则与接口；同一 seed 结果确定，换 seed 几何变化。

**非目标**

- 不修改 `template/` 的像素场算法、`organic.py` 的固定底形算法与 `map_layout` 字段契约。
- 不改变已提交的 `04680d2` 的 CLI/写回/重建流程；只替换 `regen.py` 的节点布局部分。
- 不重写 `places`、`spatial_relations` 等非地图数据。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| 王庭福地（L2）区块被切成 5 片 + 1 洞 | 用 `_map_viewer_harness` 跑真实 viewer 模型：`r_auto_p_wangting_fudi` `parts=5, holes=1`；同类 `天庭` 为 `parts=1` | 主图派生 L2 区块面由 L2 子树内的 L3 根地标核 + 像素场半径决定，兄弟分支节点落入面内时会被 `atlas2dMaskClearNodes` 清格 |
| 上一版布局把 L1 的所有直接子地点（L2 与 L3）都当根节点铺在整块网格上 | `scripts/novel_atlas/map/regen.py::_place_nodes`：`roots` 仅按「父节点是否在组内」判断，L1 下 46 个直接子地点全部随机铺满 L1 区块 | 王庭福地的 3 个地标周围 2–6 世界单位内混入暖沼谷、百足洞天、绯红芦苇荡等 9 个兄弟分支节点；清格半径按 pass 逐轮放大后把区块切碎 |
| 渲染侧半径口径 | `template/50-map-model.js::atlasRegionRadiusOf`：`base 3.2 + step 1.6 × sqrt(地标数)`，`regionPadding` 0.8；`55-map-region-surface.js::ATLAS_SURFACE_ASPECT = 3`；安全区 `REGION_NODE_CLEAR = 1.0` | 安全边距必须用同一套半径与 aspect 计算，不能凭感觉留间隔 |
| 区块归属判定 | `template/50-map-model.js::buildAtlasRegions` 与 `map2dRegionForbiddenNodes` | 区块只允许覆盖归属地点子树内节点，同父其他分支节点需在区块面外 |

事实与推断：按附属树递归成簇并给区域面留出安全边距后，兄弟分支节点不会落进 L2 像素场面内；是否仍有区块被切碎或覆盖兄弟分支，以真实 viewer 模型（`parts/holes/nodeOverlaps`）和 `atlas_map.py audit` 验证。

## 4. 方案

1. **重写 `scripts/novel_atlas/map/regen.py` 的节点布局**（`_layout_nodes` / `_place_group` 改为按 `places.parent` 递归的 `_layout_tree`）：
   - `_layout_tree(place_id, nodes, rect, ...)`：把当前子树节点按「在 `place_id` 下的直接子地点」分组；`place_id` 自身节点放在簇中心并对其余节点留最小间距；有多个节点的子分支（簇）用 treemap 按面积权重分配子矩形并递归；单节点子分支作为叶子节点在剩余区域按最小间距摆放；兄弟分支互不穿插。
   - 面积权重：簇节点数 × 每节点所需面积，与区域面占用面积取较大值；区域面占用按渲染侧公式计算（`r = base + step × sqrt(地标数)`，`rx = r + padding + clear + 0.8`，`ry = (r + padding) × aspect + clear + 0.8`）。
   - 区域面安全区：先摆含有区域面地点的簇，按该簇实际地标坐标生成椭圆避让区（`_in_avoid`），再摆其余簇与叶子节点（所有 level 的节点一视同仁地避让）；`_around` / `_random_in_rect` / `_place_nodes` 统一支持避让区。
   - 区域面地点判定与渲染侧同口径：从 `layout.nodes` + `places` 推导（L3 根节点 → 最近 L2 祖先 → 该 L2 的区域面），不把保护对象写死成「L3 节点」；L2/L3/L4 节点都在所属子树簇内或作为兄弟分支被避让。
   - 手写子区块（如青茅山）作为独立簇递归布局；固定底形的兄弟避让仍由 `organic.py::apply_organic_layout` 保证。
2. **测试** `tests/test_map_regen.py`：
   - 新增回归用例：构造含 L2 区域面（多个地标）与 L2/L3/L4 兄弟分支节点的数据，用真实 viewer 模型断言派生 L2 区块 `parts=1`、`holes=0`、`nodeOverlaps=0`；节点按 `places.parent` 成簇（父子距离小于跨分支距离）。
   - 保留既有确定性、换 seed 变化、语义字段保留、几何有效与 `--all` 写回/重建测试。
3. **真实书验证**：`map_organic.py --book output/蛊真人 --seed 20261221 --all`，用真实 viewer 模型检查全部派生 L2 区块 `parts=1 / holes=0 / nodeOverlaps=0`，`atlas_map.py audit` 0 错误无几何 warning，`validate.py` 通过，重建页面并截图。
4. **文档与台账**：验证后本方案转 ACTIVE；`bug.md` 新增一条；`CHANGELOG.md` 4.21.0 条目补充本次修复；`sync_skills.py` 同步 skill 副本。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| 布局依据 | `places.parent` 附属树递归成簇，L2/L3/L4 同等对待 | 用户明确纠正：不能按 level 只保护 L3；兄弟分支不穿插才能从根上避免区块被切碎 | 只给有 L3 根地标的 L2 加避让椭圆（L2/L4 兄弟分支与局部图仍可能被忽略） |
| 区域面安全区 | 按渲染侧半径公式对区域面地点实际地标生成椭圆避让区，应用到所有兄弟分支节点 | 与 `atlasRegionRadiusOf` / `ATLAS_SURFACE_ASPECT` / `REGION_NODE_CLEAR` 同口径，避免写死间距 | 固定大间隔（浪费画布、不同地标数不适用） |
| 改动范围 | 只改 `regen.py` 节点布局与测试 | 渲染/像素场/审计规则本身正确，问题在生成布局 | 改像素场或审计规则（超出本次修复） |

## 5. 影响范围、风险与回滚

- 影响：`scripts/novel_atlas/map/regen.py`、skill 副本 `skills/novel-atlas/scripts/na_map_regen.py`、`tests/test_map_regen.py`、`output/蛊真人` 的 `spatial.json`/`atlas/spatial.json`/`atlas/manifest.json` 与重建页面、`bug.md`、`CHANGELOG.md`、本方案文档。
- 保持不变：`map_organic.py` CLI 与 `--all` 写回/重建流程、`map_layout` 字段契约、渲染与像素场规则、默认（不传 `--all`）行为。
- 主要风险：递归成簇后单节点分支多（如北原 40+ 个）时叶子区域过挤 → 用最小间距 + 避让区重试并检查审计与 viewer 模型；若个别 seed 仍切碎，调整权重/间距后重跑验证。
- 回滚：`regen.py` 与测试改动可直接 revert 本次提交；蛊真人数据可用 `.tmp/spatial_before_full_regen.json` 等备份恢复，或重跑 `map_organic.py --seed 20261221 --all`。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 单元 / 回归 | `python -m unittest tests.test_map_regen tests.test_map_organic tests.test_atlas_map tests.test_contract_docs -q` | 同 seed 确定、换 seed 变化、语义保留、L2 区块 `parts=1/holes=0/nodeOverlaps=0` | 通过：39 tests OK；新增回归用例锁定 L2 区块单块无洞无覆盖与 L4 贴近父锚点 |
| 真实书回归 | `map_organic.py --book output/蛊真人 --seed 20261221 --all` → viewer 模型检查 → audit → validate → build → 截图 | 全部 L2 区块单块无洞无覆盖；audit 0 错误无几何 warning；页面正常 | 通过：6 区块/216 节点重生成；viewer 模型王庭福地/天庭均 `parts=1/holes=0/nodeOverlaps=0`（另测 3 个 seed 均干净）；audit 0 错误、3 条原有 attach 警告、无几何 warning；validate 通过（118 条原有警告）；页面重建并截图确认 |
| 全量测试 | `python -m unittest discover -s tests -q` | 全绿 | 通过：899 tests OK（含 skill 3 MiB 体积门禁） |
| 同步 / 检查 | `sync_skills.py` / `--check`、`sync_version.py --check` | 一致 | 通过：`--check` 指纹 `b7bc591218a4` 一致；版本 4.21.0 一致 |

## 7. 决策记录

- 2026-12-20：用户指出只防 L3 根地标不对，要求 L2/L3/L4 一并处理；改为按 `places.parent` 附属树递归成簇 + 区域面实际地标椭圆安全区，不按 level 写死保护对象。
- 2026-12-20：用户要求先出方案再改代码；先撤回上一版未提交的 `regen.py`/`test_map_regen.py` 改动，写本 WIP 方案，确认后编码。
- 2026-12-20：实现偏离原方案：为满足 skill 包 3 MiB 体积门禁，`regen.py` 改为紧凑写法并移除按素材框逐对避让（运行时仍会自行推开，不影响区块指标），只保留 L4 贴 L3+ 锚点与区域面安全区；安全区余量由 0.8 调为 2.5，3 个 seed 的 L2 区块均保持单块无洞无覆盖。
