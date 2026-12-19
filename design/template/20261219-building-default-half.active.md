# 建筑类 stamp 默认尺寸减半，蛊真人地图数据同步减半

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-19 |
| 所属模块 | template |
| 需求来源 | 用户原话：「把当前代码中建筑物的大小缩小一倍，蛊真人的2d地图也是同理」 |

## 1. 原始诉求

> 建筑类配图整体太大；代码里建筑默认尺寸减半，蛊真人 2D 地图的既有建筑 stamp 数据也同步减半。

## 2. 目标与边界

**目标**

- 代码默认值：`architecture` 默认宽度 `4.5 → 2.25`；建筑外观的 `stamp` 素材（`geo_l3_market_01`、`geo_l3_town_01`、`geo_l4_grand_hall_01`）默认宽度同为 `2.25`；其他 `stamp`（如 `geo_l3_island_reef_01`）保持 `4.5`。
- 绘制、碰撞框、地图编辑器挂建筑三处共用同一默认宽度判断。
- 蛊真人 `spatial.json` 与 `atlas/spatial.json` 中建筑类 stamp 的 `w` 全部减半；`geo_l3_island_reef_01` 礁岛不属建筑，保持不变。
- 同步更新契约常量、文档、测试与蛊真人重建产物。

**非目标**

- 不改其他已写显式 `w` 的书籍数据。
- 不改 `ATLAS_STAMP_SCALE`（attach 整体 1.4 倍）、审计推荐区间与警告阈值。
- 不改地形、水体、植被默认宽度。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| 默认宽度当前值 | `template/50-map-model.js` `ATLAS_STAMP_DEFAULT_W = { terrain: 14, water: 10, architecture: 4.5, vegetation: 6, stamp: 4.5 }` | 建筑与景物默认 4.5，需建筑类减半 |
| 建筑类 stamp 共用 `stamp` 类型 | `atlas-kit/manifest.json`：`geo_l3_market_01`、`geo_l4_grand_hall_01` 为 `stamp`；`geo_l3_island_reef_01` 也是 `stamp` | 不能只按 type 判断，需识别建筑素材 id |
| 三处默认宽度 | 50-map-model 碰撞框、60-map-surface 绘制、70-map-ui 挂建筑 | 需统一 helper |
| 蛊真人建筑 stamp | `output/蛊真人/spatial.json` 18 条 stamp，含 arch_*、geo_l4_grand_hall_01、geo_l3_market_01、geo_l3_town_01、geo_l3_island_reef_01 | 除礁岛外全部 `w` 减半 |

## 4. 方案

1. `template/50-map-model.js`：
   - `ATLAS_STAMP_DEFAULT_W` 中 `architecture` 改为 `2.25`，`stamp` 保持 `4.5`；
   - 新增 `ATLAS_BUILDING_STAMP_IDS`（三个建筑类 stamp id）与 `atlasStampDefaultW(asset)`；
   - 碰撞框调用 helper；`60-map-surface.js` 绘制、`70-map-ui.js` 挂建筑同样改用 helper。
2. `scripts/novel_atlas/map/contracts.py`：同步 `STAMP_W_DEFAULTS` 与建筑类 stamp 常量，生成文档块。
3. 文档：`schema-spatial.md`、`web-contract.md`、`map.md` 更新默认值说明；重生成 schema 契约速查块。
4. 测试：更新 `test_map_two_scale.py` 默认宽度与契约静态断言，覆盖建筑类 stamp 默认值。
5. 数据：把 `output/蛊真人/spatial.json` 与 `output/蛊真人/atlas/spatial.json` 中建筑类 stamp 的 `w` 减半（17 条；礁岛保持 2.0），更新 atlas manifest 的 spatial 规范哈希，重建蛊真人。
6. 校验对齐：`validate/places.py` 的 stamp `w` 下界原为 `1`，与契约 `(0,100]` 不一致，减半后 7 条 `w` 落在 0.8–0.99；改为 `0 < w <= 100`，与 `map/contracts.py`、`map/audit.py` 统一。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| 建筑类 stamp 判定 | `architecture` 类型 + 三个建筑外观 stamp id | 礁岛不是建筑，不应跟着减半 | 所有 `stamp` 默认都改 2.25（会误伤礁岛） |
| 生效范围 | 只改代码默认值 + 蛊真人数据减半 | 用户明确选择；其他书显式 `w` 不变 | 全局渲染乘 0.5（影响所有书显式值） |
| 蛊真人礁岛 | 保持 `w: 2.0` 不变 | 非建筑类 | 一并减半 |

## 5. 影响范围、风险与回滚

- 影响：`template/50-map-model.js`、`60-map-surface.js`、`70-map-ui.js`、`scripts/novel_atlas/map/contracts.py`、相关文档与测试、`output/蛊真人/spatial.json`、`output/蛊真人/atlas/spatial.json`、manifest 校验和、`output/蛊真人/index.html`。
- 风险：其他书若依赖“未写 w 的 `stamp` 类型建筑”会变小，这是预期行为；礁岛保持 4.5。
- 回滚：revert 提交即可；蛊真人数据可从 git 历史外备份恢复或按提交 diff 还原。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 契约文档 | `python -m unittest tests.test_contract_docs -q` | 通过 | 通过（与 map_two_scale 合计 68 tests OK） |
| 地图尺度回归 | `python -m unittest tests.test_map_two_scale -q` | 通过 | 通过：建筑/建筑类景物默认 2.25、礁岛保持 4.5，三处共用 helper |
| 全量测试 | `python -m unittest discover -s tests -q` | 全绿 | 通过：857 tests OK（1 skipped） |
| 蛊真人校验与重建 | `validate.py --book output/蛊真人` + `build.py --book output/蛊真人` | 通过且产物更新 | 通过：0 error（118 warning 为既有内容问题）；重建 6247.8 KB |
| 同步校验 | `python scripts/sync_skills.py --check` | 零漂移 | 通过：写入 1 个（viewer.js），指纹 `288848b80a8e` |

## 7. 决策记录

- 2026-12-19：用户选择「所有建筑类 stamp（architecture + 建筑外观 stamp）」「只改代码默认值 + 蛊真人数据减半」。
