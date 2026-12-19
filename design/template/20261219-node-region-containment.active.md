# 检测节点渲染位置不在所属区块边界内

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-19 |
| 所属模块 | template |
| 需求来源 | 用户原话：「现在再加一个检测所属地点不在边界下的。顺带查一下为啥会这样。」附蛊真人地图截图：墓碑山被避让推到南疆边界外 |

## 1. 原始诉求

> 现在再加一个检测所属地点不在边界下的。顺带查一下为啥会这样。

用户在蛊真人地图里看到墓碑山等地点落在所属区块边界外，要求补一个检测，并查明原因。截图中的节点已渲染到最终位置（碰撞避让、L4 收拢、画布夹取之后），因此检测必须看最终渲染位置，而不是 `map_layout.nodes` 原始坐标。

## 2. 目标与边界

**目标**

- 编排检查器选中节点时，若节点最终位置不在其「所在区块」（与 `map2dBlockRegionOf` 同口径：按地点祖先/自身匹配的最深区块）多边形内，显示明确提示。
- `atlas_map.py audit` 对最终渲染位置不在所属区块边界内的节点逐条输出 warning，不阻断构建。
- 明确并记录根因：为什么原始坐标在区块内的节点渲染后会跑到边界外。

**非目标**

- 不修改碰撞避让、L4 收拢、画布夹取或区块生成算法；本次只做检测与原因定位。
- 不把检测结果写回 `map_layout`，不新增数据字段。
- 派生 L2 像素场仍不在 Python 静态审计内；审计按已有手写区域 + 派生 L1 判定所属区块。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| 墓碑山渲染后在南疆边界外 | 蛊真人 `p_mubeishan` 原始节点 `(29.1, 42.8)` 在南疆矩形 `[13,10]–[54,87]` 内；viewer 最终节点为 `(2.0, 42.8)`，`r_nanjiang` 的 `x min = 13` | 越界发生在渲染期，不是原始数据 |
| 多个地点被推到画布左缘 | 同书最终位置：黄龙江 `(2.0,44.0)`、白骨山 `(2.0,55.0)`、飓风山 `(2.0,52.0)`、黄金山 `(3.1,52.1)`、象牙山 `(11.4,48.3)`、万程山 `(9.5,49.0)`；商家城 `(56.3,38.6)`、商量山 `(56.3,30.5)` 超出南疆右缘 54 | 避让把节点推到区块外，bounded 画布只夹到 `x≥2`，不按区块裁剪 |
| 原因在素材框避让 | `template/50-map-model.js` 的 `stampWorldSize` 给 L3 根自动配图（按 `places[].type` 决定宽度），随后两轮 80 次同级避让：对称松弛 + 「小框让大框」；`pairConflicts` 只看同 level、非祖先，不判断是否跨区块或会否出区块 | 密集簇里小素材被大步推开，最终越过所属区块边界 |
| 原始数据无越界 | 上述节点原始坐标均在南疆矩形内；`r_nanjiang` 是手写矩形 | 排除 `map_layout` 坐标写错 |

事实与推断：已证实越界由 `buildMap2dModel` 的渲染期避让造成；是否需要限制避让在区块内属于后续修复问题，本次不改。

## 4. 方案

1. **前端模型**（`template/50-map-model.js`）：新增纯函数 `map2dNodeRegionStatus(placeId)`，返回 `{regionId, regionName, level, derived, inside, x, y}`；所属区块沿用 `map2dBlockRegionOf`，包含判定沿用 `map2dRegionContains`。
2. **编排检查器**（`template/70-map-ui.js`）：选中节点时若 `inside === false`，在 `#miBlock` 追加一行强调色提示「不在所属区块「X」边界内（位置 x, y）」。
3. **Python 审计**（`scripts/novel_atlas/map/derived.py` + `overlap.py` + `audit.py`）：
   - 把 `derived.py` 的最终节点布局计算抽成可复用入口，供派生 L1 凸包与越界检测共用；
   - 新增 `find_nodes_outside_regions`，按与 viewer 相同的所属区块口径检查最终节点位置是否落在区块多边形内（支持带洞）；
   - `audit.py` 对每个越界节点输出 warning，包含节点名、id、层级、最终位置、所属区块与「派生」标记。
4. **测试**：Python 单测测手写区块越界 warning 与区块内不报；node harness 测 `map2dNodeRegionStatus` 的内外与缺失区块；补真实书回归。
5. **文档**：`map.md`、`web-contract.md`、`schema-spatial.md` 契约速查、`功能文档.md`、`ARCHITECTURE.md`、`CHANGELOG.md` 同步。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| 「所属区块」口径 | 沿用 `map2dBlockRegionOf`：自身或祖先地点匹配到的最深区块 | 与现有检查器「所在区块」一致；青茅山这类子区域也按解析后地点层级算 | 只按 L1 区块；只看 `region.layer == place.id` |
| 检查坐标 | 最终渲染位置（避让、L4 收拢、画布夹取后） | 用户看到的是最终位置；原始坐标全在区块内，查原始坐标会漏报 | 检查 `map_layout.nodes` 原始坐标 |
| 越界判定 | 点严格落在区块多边形外即报，无额外容差 | 与 `map2dRegionContains` / `point_in_poly` 同口径 | 加像素容差（会掩盖真实越界） |
| 审计范围 | 手写区域 + 派生 L1；派生 L2 仍不审计 | Python 侧已复刻派生 L1；复刻派生 L2 像素场成本高且非本次问题 | 在 Python 复刻派生 L2 像素场 |

## 5. 影响范围、风险与回滚

- 影响：`template/50-map-model.js`、`template/70-map-ui.js`、同步产物 `skills/novel-atlas/template/viewer.js`；`scripts/novel_atlas/map/{derived,overlap,audit,contracts}.py`；`skills/novel-atlas/scripts/na_map_*.py`；`skills/novel-atlas/references/{map,web-contract,schema-spatial}.md`；`docs/{功能文档,ARCHITECTURE}.md`；`CHANGELOG.md`；`tests/test_map_block_metrics.py`；`tests/_map_viewer_harness.py`；方案文档。
- 保持不变：`map_layout` 数据契约、碰撞避让算法、区块生成算法。
- 主要风险：蛊真人越界节点较多（当前实测 43 个），审计 warning 会变长 → 逐条给出节点名与所属区块，便于定位；Python 派生 L2 缺失导致与编辑器在派生 L2 上口径略有差异 → 文档明确边界，真实书回归核对。
- 回滚：revert 本次提交即可；无数据迁移。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 单元 / 契约 | `python -m unittest tests.test_map_block_metrics tests.test_atlas_map -q` | 手写区块越界 warning、区块内不报、前端状态函数内外判断通过 | 通过：`Ran 23 tests ... OK`；覆盖区块内不报/区块外报、`map2dNodeRegionStatus` 内外与无区块返回 null |
| 真实书回归 | `python scripts/atlas_map.py audit --book output/蛊真人` 等 | 蛊真人报出墓碑山等越界节点；其他书无新增误报 | 通过：蛊真人 36 条节点越界 warning（墓碑山、黄龙江、白骨山、飓风山、商家城、石林等），总数 44；凡人仍 6 条（无新增），fictional 仍 1 条（无新增）；与 viewer 实测 43 个的差异是 7 个派生 L2（王庭福地/天庭）节点，符合「派生 L2 不在静态审计内」边界 |
| 全量测试 | `python -m unittest discover -s tests -q` | 全绿 | 通过：`Ran 882 tests in 59.451s, OK (skipped=1)` |
| 页面重建 | 重建 `demo/index.html`、凡人、蛊真人页面 | 退出 0 | 通过：demo 610.2 KB（link + anomalies + bg），凡人 3725.8 KB，蛊真人 6264.2 KB |
| 重装验证 | 同步 skill 后从 `skills/novel-atlas/scripts/atlas_map.py` 复跑审计 | 扁平分发可用且结果一致 | 通过：`sync_skills.py --check` 指纹 `3a599993ce75`；skill 入口审计蛊真人命中 36 条节点越界；`sync_version.py --check` 4.20.0 一致 |

## 7. 决策记录

- 2026-12-19：用户要求新增「所属地点不在边界下」检测并查明原因；采用最终渲染位置 + 现有「所在区块」最深匹配口径；不修改避让算法。
- 2026-12-19：根因确认——原始节点坐标都在区块内，越界来自 `buildMap2dModel` 的素材框同级避让：墓碑山原始 `(29.1,42.8)`，避让后 `(2.0,42.8)` 并被 bounded 画布夹到 `x=2`，落在南疆 `x≥13` 之外；商家城 `(46,42)` 被推到 `(56.3,38.6)` 越过南疆右缘 54。本次只做检测，不修改避让算法。
- 2026-12-19：旧测试 `test_clean_layers_have_no_warnings` 的节点统一放在 `(5,5)`，落在海域/秘境区块外；按新规则属真实越界，顺手把这两个节点移回各自区块内（`N` 辅助函数支持坐标参数）。
