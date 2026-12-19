# 编排拖拽：无 region 的地形按地点层级判断归属

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-19 |
| 所属模块 | template |
| 需求来源 | 用户反馈：「月牙湖应该有 region 字段才对吧」「不看 region，那就看层级判断归属」「本身 region 判断就不合理，都改成层级判断归属吧」 |

## 1. 原始诉求

> 蛊真人的月牙湖没有 `region` 字段（北原没有手写 region id），拖拽时湖面不跟随；不依赖 region，按地点层级判断地形归属。

## 2. 目标与边界

**目标**

- 地形要素归属**完全不看 `region`**：统一用 `name` 匹配地点（同名，或地形名包含完整地点名且地点名至少 2 字），再通过 `places.parent` 子树判断是否在拖拽范围内。
- 例：月牙湖 `name` 匹配地点 `p_yueya_hu`（parent `p_beiyuan`），拖北原区块或月牙湖节点时跟随；北原雪岭包含「北原」→ 归北原子树。
- 匹配不到地点的无名/全局地形保持不动；`map2dBlockBounds` 与 `map2dTranslateLayout` 共用同一归属判断。
- `region` 字段保留给图层过滤与审计，但不再参与拖拽归属。

**非目标**

- 不修改任何书籍数据、不新增/改动 region、不改 schema 必填性。
- 不改 `attach` 素材与自由 `atlas.stamps` 的现有归属规则（自由素材按 `layer`）。
- 不做基于坐标距离的自动吸附归属。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| 月牙湖缺 region | `output/蛊真人/atlas/spatial.json` 的 `terrain.lakes[0]` 只有 `polygon` 与 `name: "月牙湖"` | 现有 `regionInBlock(undefined)` 为 false，被当全局装饰 |
| 层级明确 | `places.json` 中 `p_yueya_hu`（月牙湖）`parent: p_beiyuan`（北原） | 可按 name → 地点 → 子树判断归属 |
| 北原无手写 region | `map_layout.regions` 只有 `r_nanjiang` / `r_qingmaoshan` / `r_donghai` | 无法通过补 region 字段解决 |
| 平移与包围盒只看 region | `template/50-map-model.js` 的 `map2dBlockBounds` / `map2dTranslateLayout` 用 `regionInBlock(f.region)` | region 映射到 layer 可能落到上级（如 `r_qingmaoshan.layer = p_nanjiang`），归属不合理，需改为层级判断 |
| 名称与地点可匹配 | 蛊真人五条地形均可匹配地点：青茅山山脉⊃青茅山、北原雪岭⊃北原、黄龙江、落天河、月牙湖均同名 | 层级判断可覆盖真实数据 |

## 4. 方案

1. `template/50-map-model.js` 新增 `map2dTerrainInBlock(inBlock)`：
   - 取 `feature.name`：先查同名地点；再查「地形名包含完整地点名（地点名 ≥2 字）」的地点；命中的地点 id 在拖拽子树内即返回 true；
   - 无名称或匹配不到返回 false；不读取 `feature.region`。
   - 删除不再使用的 `map2dRegionInBlock`。
2. `map2dBlockBounds` 与 `map2dTranslateLayout` 改用 `terrainInBlock(f)`；平移同步覆盖 `islets`（若其被判定归属）。
3. `schema-spatial.md` 的 terrain 说明与 `map.md` 的编排说明改为「按 name→地点层级归属，不看 region」。
4. `tests/test_map_block_drag.py` 增加层级归属测试；既有用例改为按名称匹配地点，并用「region 故意写反」验证 region 不再影响拖拽归属。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| 地形归属 | name → 地点 → places.parent 子树 | 与用户指出「层级关系写的是属于北原」一致，数据无需改；region 映射到 layer 会错归到上级区域 | region → layer；按坐标最近地点吸附（易跨区误动） |
| 名称匹配规则 | 同名优先；其次地形名包含完整地点名（≥2 字） | 覆盖月牙湖、北原雪岭等；限制短名避免误匹配 | 仅同名；仅前缀匹配 |
| region 字段 | 拖拽归属不再读取，仅保留图层过滤与审计 | 用户明确「region 判断本身不合理」 | 保留 region 优先级 |

## 5. 影响范围、风险与回滚

- 影响：`template/50-map-model.js`、同步产物 `skills/novel-atlas/template/viewer.js`、`skills/novel-atlas/references/{schema-spatial,map}.md`、`tests/test_map_block_drag.py`、`demo/index.html`。
- 保持不变：数据、schema、审计、已有带 region 地形的行为。
- 主要风险：重名地点分布在多个区块时，只要有一个命中子树就会移动 → 同名地点通常唯一；含短名误匹配风险已用 ≥2 字限制；未命名或名称匹配不到地点的地形按全局装饰处理。
- 回滚：revert 对应提交即可。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 新增回归 | `python -m unittest tests.test_map_block_drag -v` | 拖区块/拖节点范围正确，其他区块与全局不动，包围盒包含 | 通过：8 tests OK |
| 同步校验 | `python scripts/sync_skills.py` 后 `--check` | 零漂移 | 通过：写入 1 个，指纹 `0d48bb44521d` |
| 全量测试 | `python -m unittest discover -s tests -q` | 全绿 | 通过：857 tests OK（1 skipped） |
| 真实书验证 | 用 `output/蛊真人` 数据执行 `translateLayout('p_beiyuan', null, 3, 4)` | 月牙湖、北原雪岭跟随；青茅山/南疆地形不动 | 通过：月牙湖 `[63,28]→[66,32]`、北原雪岭 `[60,15]→[63,19]`，其余不动 |
| 页面重建 | 重建 `demo/index.html` | 退出 0，仅模板内联差异 | 通过：600.4 KB，仅 `index.html` 变更 |

## 7. 决策记录

- 2026-12-19：用户先提出不看 region、按地点层级判断归属；随后明确「本身 region 判断就不合理，都改成层级判断归属吧」，最终实现完全移除 region 参与拖拽归属，统一按 name → 地点 → places.parent 子树判断。
