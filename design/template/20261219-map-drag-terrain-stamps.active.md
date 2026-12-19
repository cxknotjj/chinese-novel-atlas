# 编排拖拽时同步平移区块所属地形与自由摆放素材

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-19 |
| 所属模块 | template |
| 需求来源 | 用户反馈：「编排模式，节点被拖动时，l2 的素材不会随着移动，像山之类的」 |

## 1. 原始诉求

> 地图编排模式拖拽 L2 节点或区块时，该区块的山、河、湖等素材留在原地，没有跟随区块移动；需要修复并补文档与测试。

## 2. 目标与边界

**目标**

- 拖拽节点或区块时，属于该区块的 `map_layout.terrain` 要素（`ridges` / `rivers` 的 `points`、`lakes` 的 `polygon`、`islets` 的 `x/y`）随子树刚性平移。
- 属于该区块的自由摆放 `map_layout.atlas.stamps`（无 `attach`、带 `x/y` 且 `layer` 指向子树内地点）随子树平移。
- `map2dBlockBounds` 把上述地形点与自由 stamp 纳入包围盒，保证自由画布判断与边界范围准确。
- 文档说明编排拖拽的影响范围。

**非目标**

- 不改 `attach` 到节点的素材：它们本来就随节点坐标绘制，不存绝对坐标。
- 不改全局装饰（`region` 为空的地形、`layer` 为空的自由 stamp），它们不属于任何区块。
- 不改地图数据格式、审计规则或渲染公式。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| 拖拽只平移部分图层 | `template/50-map-model.js:135-160` 的 `map2dTranslateLayout` 只处理 `nodes`、`regions`、`routes`、`political_regions` | `terrain` 与自由 `atlas.stamps` 未纳入 |
| 地形按区域归属 | `terrain.ridges[].region` 指向 `regions[].id`，如凡人 `r_tiannan.layer = p_tiannan`、蛊真人 `r_qingmaoshan.layer = p_nanjiang` | 需要通过 `regions[].id → layer` 映射判断是否在拖拽子树内 |
| 渲染直接读原对象 | `template/60-map-surface.js:809-813` 的 `drawAtlasTerrain` 读 `mapModel.terrain`，而 `mapModel.terrain` 是 `MAP_LAYOUT.terrain` 的引用 | 平移 `layout.terrain` 即可同步渲染 |
| 包围盒漏算 | `template/50-map-model.js:103-133` 的 `map2dBlockBounds` 同样未计入地形与自由 stamp | 拖出 0–100 判断与边界范围需要补齐 |

## 4. 方案

1. `template/50-map-model.js` 新增 `map2dRegionInBlock(layout, inBlock)`：用 `layout.regions[].id → layer` 映射判断地形要素所属区域是否落在拖拽子树内（兼容 `region` 直接写地点 id 的情况）。
2. `map2dTranslateLayout` 平移属于区块的 `terrain.ridges/rivers/lakes/islets` 与 `atlas.stamps` 自由条目（`!attach && inBlock(layer)`）；全局装饰保持不变。
3. `map2dBlockBounds` 同步纳入上述地形点与自由 stamp 坐标。
4. `skills/novel-atlas/references/map.md` 与 `docs/功能文档.md` 补充拖拽会联动地形与自由摆放素材。
5. `tests/test_map_block_drag.py` 增加回归测试：区块地形与自由 stamp 跟随移动、其他区块与全局装饰不动、`attach` 建筑不被误改、包围盒包含地形与自由 stamp。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| 地形归属判断 | `terrain.*[].region` → `regions[].id` → `layer` → 子树 | 与 schema 中 `region` 必须引用已有区域 id 的契约一致 | 只按坐标包围盒判断归属（跨区地形会误动） |
| 自由 stamp 归属 | 仅 `!attach && layer && inBlock(layer)` 平移 `x/y` | `layer` 是 schema 中自由素材的归属字段；无 `layer` 为全局装饰 | 按位置靠近哪个区块自动归属 |
| 全局装饰 | 不动 | 无归属信息，不应随任一区块漂移 | 跟着最近的区域一起动 |

## 5. 影响范围、风险与回滚

- 影响：`template/50-map-model.js`；同步产物 `skills/novel-atlas/template/viewer.js`；`skills/novel-atlas/references/map.md`、`docs/功能文档.md`；`tests/test_map_block_drag.py`；重建 `demo/index.html`。
- 保持不变：数据契约、审计、渲染公式、已有地图数据。
- 主要风险：`region` 引用派生区域（不在 `layout.regions`）时无法映射 → 保留 `inBlock(rid)` 直接匹配地点 id 的兜底；保存/导出快照包含 `terrain` 与 `atlas`，平移结果会被保留。
- 回滚：revert 对应提交即可。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 新增回归 | `python -m unittest tests.test_map_block_drag -v` | 地形/自由 stamp 跟随、全局不动、包围盒包含 | 通过：7 tests OK |
| 同步校验 | `python scripts/sync_skills.py` 后 `--check` | 零漂移 | 通过：写入 1 个，指纹 `c10d2d38166a` |
| 全量测试 | `python -m unittest discover -s tests -q` | 全绿 | 通过：858 tests OK（1 skipped） |
| 页面重建 | 重建 `demo/index.html` | 退出 0，差异仅模板同步 | 通过：600.7 KB，仅 `index.html` 变更（同时补齐上一提交的模板内联差异） |

## 7. 决策记录

- 2026-12-19：定位为 `map2dTranslateLayout` / `map2dBlockBounds` 未处理 `terrain` 与自由 `atlas.stamps`；用户确认按方案修改代码、文档和测试。新建分支 `fix/map-drag-terrain-stamps`。
- 2026-12-19：小 bug 修复，按仓库规则不升版本、不写 CHANGELOG。
- 2026-12-19：验证完成，结果回写本文件，状态转 ACTIVE。
