# 移除未使用的区块生成分支

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-20 |
| 所属模块 | template |
| 需求来源 | 用户原话：「移除那些没被用到的代码分支，只保留固定底形、局部鼓包和 L2 像素场」 |

## 1. 原始诉求

> 移除那些没被用到的代码分支，只保留固定底形、局部鼓包和 L2 像素场。

当前地图区块生成保留着多套历史/兜底路径，但四本真实书的配置都只走「固定底形 + 局部鼓包 + L2 像素场」；其余分支只在测试或旧配置下可达。用户要求把未使用的分支删掉，减少维护面。

## 2. 目标与边界

**目标**

- 主图区块生成只保留三条：
  1. 固定底形：`map_layout.regions` 的 `polygon` / `parts`（有 `parts` 原样，无 `parts` 走向外圆角）；
  2. 局部鼓包：节点落在底形外时按节点方向局部外扩；
  3. L2 像素场：按可见 L3 根地标 + `regionRadius` 加权 Voronoi 生成 L2 面，父级裁剪/合并， authored L2 `polygon` 仍作上限。
- 删除未使用分支：
  - 派生 L1 凸包兜底（JS `buildAtlasRegionsByLandmarks` L1 loop、Python `derive_l1_regions` / `_derive_l1_from_nodes` 及审计引用、`atlasEnsureMinSize` / JS 最小宽高常量）；
  - 旧版 `content` 口径（JS `buildAtlasRegions` 整段、`atlas2dConvex` / `atlas2dIntersect` / `atlas2dRegionMargin`）；
  - `authored`、`extent` 区域口径与 `regionSizing` 配置/校验/统计；
  - 势力面 `politicalHull` 兜底：`political_regions[].polygon` 改为必填，审计缺多边形报错。
- 保持固定底形、局部鼓包、L2 像素场、节点避让、局部图抽屉、`stampPolicy` 与 `detailView` 行为不变；四本真实书审计与页面结果不变（政治面数据已有 polygon）。

**非目标**

- 不改 `map_organic.py` 的有机底形生成算法与蛊真人数据。
- 不改节点避让、L4 收拢、局部图抽屉地盘生成。
- 不删除 `stampPolicy`（`all` / `landmarks` / `containers` / `none`）；`all` 只保留配图策略，不再改变区域口径。
- 不删除 `attrs.extent`（局部图地盘权重仍使用）。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| 四本真实书都有固定 L1 底形 | 蛊真人 6 个、凡人 3 个、fictional 2 个、遮天无节点；`derive_l1_regions` 四本均为空 | 派生 L1 兜底未被真实数据使用 |
| 真实书未配置 `content`/`authored`/`extent` | 蛊真人 `regionSizing: stamp-count`，其余书未写；`stampPolicy` 均为默认 `landmarks` | 旧口径分支只在测试可达 |
| 凡人 4 个 `political_regions` 都手写 `polygon` | `output/凡人修仙传/spatial.json` | `politicalHull` 兜底未被真实数据触发 |
| 固定底形与局部鼓包是当前主路径 | `buildMap2dModel` 先 `atlasRegionBaseGeometry` 再 `atlasRegionWithLocalBulges`；蛊真人 6 个区域各 360 点 | 保留并作为唯一 L1/L2 固定底形入口 |

事实与推断：删除派生 L1 后，没有固定 L1 底形的新书不会再自动生成 L1 面（需先跑 `map_organic.py`）；这是用户确认的方向。`stampPolicy: all` 下默认 `regionSizing` 曾回落 `content`，删除后固定走 L2 像素场，需要迁移相关测试与文档。

## 4. 方案

1. **前端 `template/50-map-model.js`**：
   - 删除 `ATLAS_REGION_SIZINGS`、`atlasRegionSizing`、`atlasEnsureMinSize`、`ATLAS_REGION_MIN_W/H`、`atlas2dRegionMargin`、`atlas2dConvex`、`atlas2dIntersect`、`politicalHull`；
   - 删除 `buildAtlasRegions` 旧 `content` 路径，将 `buildAtlasRegionsByLandmarks` 收为唯一 `buildAtlasRegions`，去掉 `sizing` 参数与 `authored` 分支，始终走 L2 像素场；移除 `l1Points` / L1 派生凸包 loop；
   - `atlasRegionRadiusOf` 只按地标数算半径；`political` 只读 `pr.polygon`，不足 3 点跳过；
   - 保留 `atlas2dHull` / `atlas2dBufferedHull`（节点避让原始 L1 凸包兜底仍用）、`atlasRoundPolygon`、局部鼓包全部逻辑。
2. **前端 `template/68-map-scene.js`**：`stats` 去掉 `regionSizing`。
3. **Python**：
   - `derived.py` 删除 `derive_l1_regions` / `_derive_l1_from_nodes`、`L1_MARGIN`；`find_nodes_outside_regions` 默认只用 authored 有效边界；保留 `ensure_min_size`（`organic.py` L1 最小宽高仍用）、`_buffered_hull`（避让原始凸包仍用）、局部鼓包；
   - `audit.py` 去掉 `derive_l1_regions` 引用与派生标注/提示；`_audit_two_scale` 去掉 `regionSizing` 校验/统计与 `extent` 半径分支；`political_regions[].polygon` 改为必填校验；保留 `attrs.extent` 仅作局部图权重的正数提示；
   - `contracts.py` 删除 `REGION_SIZINGS` 与 `atlas.regionSizing` 行，更新同级重叠、节点边界、L1 最小宽高行；重新生成 `schema-spatial.md` 契约块。
4. **测试迁移**：
   - 删除派生 L1、`content`/`authored`/`extent` 口径、`regionSizing` 审计、`politicalHull` 依赖测试；
   - 新增/保留有机 L1 最小宽高、固定底形+局部鼓包、L2 像素场、政治面 polygon 必填断言；
   - 政治面测试补 `polygon`。
5. **文档与同步**：更新 `map.md`、`web-contract.md`、`schema-spatial.md`、`docs/功能文档.md`、`docs/ARCHITECTURE.md`、`CHANGELOG.md`；同步 skill 并重建蛊真人/凡人/demo 页面。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| 派生 L1 兜底 | 删除 | 四本真实书都已有固定底形；用户要求只留固定底形 | 保留作为新书兜底 |
| `regionSizing` 四口径 | 全部删除（含 `extent`/`authored`） | 只保留 L2 像素场；真实书未配置 | 保留 `extent` 作为像素场参数 |
| `stampPolicy: all` | 保留配图策略，不再回落 `content` | 与区块生成解耦；避免扩大删除面 | 删除 `all` 策略 |
| `politicalHull` 兜底 | 删除，`political_regions[].polygon` 必填 | 真实书均有 polygon；用户要求只留固定几何 | 保留 places 凸包兜底 |
| `attrs.extent` | 保留给局部图地盘权重 | 局部图仍用该字段，不属于主图区块口径 | 一并删除 |

## 5. 影响范围、风险与回滚

- 影响：`template/50-map-model.js`、`template/68-map-scene.js`；`scripts/novel_atlas/map/{derived,audit,contracts}.py`；同步产物 `skills/novel-atlas/`；文档与测试；页面重建。
- 保持不变：`map_organic.py` 生成算法与蛊真人 `spatial.json`；局部鼓包；节点避让；L2 像素场默认行为；局部图抽屉。
- 主要风险：无固定 L1 底形的新书不再自动补 L1 面 → 文档明确要求先跑 `map_organic.py`；旧测试断言需迁移。
- 回滚：revert 本次提交即可，无数据契约迁移（旧 `regionSizing` 字段会被忽略）。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 单元 / 契约 | `python -m unittest tests.test_map_organic tests.test_map_block_metrics tests.test_map_block_drag tests.test_map_two_scale tests.test_atlas_map tests.test_contract_docs -q` | 删除分支相关测试迁移后全绿；固定底形/鼓包/L2 像素场/政治面校验通过 | 通过：`Ran 105 tests ... OK`；删除派生 L1、`content`/`authored`/`extent`、`regionSizing`、`politicalHull` 相关断言，新增有机 L1 最小宽高断言，政治面测试补 `polygon`，自由画布测试改查 L2 像素场 `parts` |
| 真实书回归 | 蛊真人/凡人/fictional `atlas_map.py audit` 与页面重建 | 审计 0 错误、警告不新增；页面正常 | 通过：蛊真人 0 错误 3 警告、凡人 0 错误 6 警告、fictional 0 错误 1 警告（均与改动前一致）；蛊真人/凡人/demo link 页面重建成功；浏览器打开蛊真人页面无控制台错误，区块仍为 6 个固定底形 + 2 个 L2 像素场面 |
| 全量测试 | `python -m unittest discover -s tests -q` | 全绿 | 通过：`Ran 888 tests in 61.342s, OK (skipped=1)` |
| 同步 / 重装 | `sync_skills.py --check`、`sync_version.py --check`、skill 入口复跑 | 一致可用 | 通过：`sync_skills.py --check` 指纹 `07d2bb88015a`；`sync_version.py --check` 4.20.0 一致 |

## 7. 决策记录

- 2026-12-20：用户要求移除未使用的区块生成分支，只保留固定底形、局部鼓包和 L2 像素场；按上轮检查结论删除派生 L1、`content`/`authored`/`extent` 口径、`regionSizing` 与 `politicalHull` 兜底。
- 2026-12-20：实现时把 `extent` 区域口径一并删除（只保留 `stamp-count` 地标半径），`attrs.extent` 仅保留给局部图地盘权重；`stampPolicy: all` 保留配图策略但固定走 L2 像素场；`regionSizing` 字段不再校验/统计，旧数据里的该字段会被忽略。
- 2026-12-20：`political_regions[].polygon` 改为必填，审计缺多边形报 error；`places` 仅用于归属线索覆盖检查。自由画布下无固定 L1 底形时，L2 像素场仍按内容范围扩展（蛊真人/凡人/fictional 审计与页面结果不变）。
