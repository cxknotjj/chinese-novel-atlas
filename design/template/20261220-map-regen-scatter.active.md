# map_organic --all 节点去网格化：随机撒点 + 轻量松弛

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-20 |
| 所属模块 | template |
| 需求来源 | 用户反馈「你这地点怎么这么排，太能省事了吧」 |

## 1. 原始诉求

> 你这地点怎么这么排，太能省事了吧

`map_organic.py --all` 重生成后，同一父地点下的大量地点排成规则等距网格列（截图里碧龙江、巨雨山、象牙山、啸月山一带呈竖列点阵），观感像省事网格。

## 2. 目标与边界

**目标**

- 去掉 `_place_nodes` 的规则格点：同层根节点改为种子驱动的随机撒点 + 最小间距校验（dart throwing / 蓝噪声），不再出现等距行列。
- 加一步轻量斥力松弛：同组非 L4 节点过近时沿连线推开一点，仍限制在所属矩形内并避开区域面安全区。
- 子节点围绕父节点时增加半径与角度抖动，避免同心圆/等距点阵。
- 保持既有约束不变：按 `places.parent` 附属树成簇、兄弟分支不穿插、区域面安全区、L4 贴 L3+ 锚点 2.2 以内；L2 区块仍 `parts=1 / holes=0 / nodeOverlaps=0`。

**非目标**

- 不改渲染、像素场、审计规则与 `map_layout` 契约。
- 不改变 `--all` 的写回/重建流程，不改默认（不传 `--all`）行为。
- 不引入外部随机库或新数据字段。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| 南疆多个 L3 地点呈竖列等距点阵 | 用户截图：碧龙江/巨雨山/象牙山/啸月山附近圆点按固定列间距排列 | 根因是 `_place_nodes` 用 `cols × rows` 规则网格格点，仅 `rng.shuffle` 打乱顺序，坐标本身不变 |
| 子节点围绕父节点时半径固定 | `_around` 半径序列固定 `(2.4, 3.4, …)`，只有角度抖动 | 多个子节点落在同一组同心圆上，观感机械 |
| 现有约束 | `regen.py` 的 `_far_enough` / `_in_avoid` / `_around_anchor`、`tests/test_map_regen.py` 的 L2 区块与 L4 锚点回归 | 去网格化只需替换撒点方式与追加松弛，约束沿用 |

事实与推断：随机撒点 + 最小间距会让点分布均匀但不规则；松弛与半径抖动进一步消除局部簇拥与同心圆。是否仍满足审计、L2 区块单块无洞与 L4 贴锚点由测试和真实 viewer 模型验证。

## 4. 方案

1. **`scripts/novel_atlas/map/regen.py`**
   - `_place_nodes`：删除 `cols × rows` 网格构造；根节点逐个用种子随机在 `rect` 内撒点，按 `_far_enough`（最小间距 + 避让区）接受；尝试失败时放宽最小间距再取候选，最后回退到随机最佳候选。
   - `_place_nodes` 末尾加 2 轮轻量斥力松弛：对同组非 L4 节点，距离小于两者最小间距 0.9 倍时沿连线各推开一半，坐标夹在 `_inner_rect` 内，并跳过落入 `avoid` 区的移动。
   - `_around`：环半径增加 `rng.uniform(0.85, 1.15)` 抖动，角度抖动保留。
   - 其他流程（附属树成簇、区域面安全区、L4 锚点、地形/路线/标签/势力面/自由景物）不变。
2. **测试 `tests/test_map_regen.py`**：新增用例断言同层地点不再落在规则网格上（例如同 x 坐标的等距长列不存在，或相邻点间距方差明显大于网格），保留现有 L2 区块单块无洞无覆盖与 L4 贴锚点断言。
3. **真实书验证**：`map_organic.py --book output/蛊真人 --seed 20261221 --all` → viewer 模型检查 L2 区块指标 → audit → validate → build → 截图对照截图里的南疆区域。
4. **体积门禁**：skill 包距 3 MiB 上限只剩约 400 字节，同步压缩 `regen.py` 等量代码/精简冗余，确保 `pack_skill` 与全量测试通过。

## 5. 影响范围、风险与回滚

- 影响：`scripts/novel_atlas/map/regen.py`、skill 副本 `skills/novel-atlas/scripts/na_map_regen.py`、`tests/test_map_regen.py`、`output/蛊真人` 地图数据与页面、`bug.md`、本方案文档。
- 保持不变：`map_layout` 契约、渲染/像素场/审计规则、`--all` 写回与重建流程、默认行为。
- 主要风险：随机撒点在密集区域多次失败导致慢或局部重叠 → 用放宽最小间距 + 随机最佳候选兜底；松弛可能把节点推入区域面安全区或推出矩形 → 夹取 + `_in_avoid` 跳过，并以 viewer 模型与 audit 验证。
- 回滚：revert 本次提交即可恢复规则网格版本；蛊真人数据可重跑 `map_organic.py --seed 20261221 --all`。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 单元 / 回归 | `python -m unittest tests.test_map_regen tests.test_map_organic tests.test_atlas_map tests.test_contract_docs -q` | 去网格断言通过；L2 区块 `parts=1/holes=0/nodeOverlaps=0`；L4 贴锚点 | 通过：40 tests OK；新增去网格断言（无长竖列/横排、相邻间距自然变化） |
| 真实书回归 | `map_organic.py --book output/蛊真人 --seed 20261221 --all` → viewer 模型 → audit → validate → build → 截图 | 地点呈自然散布；L2 区块指标干净；audit 0 错误；页面正常 | 通过：碧龙江/巨雨山/象牙山/啸月山等坐标不再成列；L2 王庭福地/天庭 `parts=1/holes=0/nodeOverlaps=0`；audit 0 错误、3 条原有警告；validate 通过；页面重建并截图确认自然散布 |
| 全量测试 | `python -m unittest discover -s tests -q` | 全绿（含 skill 体积门禁） | 通过：900 tests OK |
| 同步 / 检查 | `sync_skills.py --check`、`sync_version.py --check` | 一致 | 通过：`--check` 指纹 `f7559aaa502f` 一致；版本 4.21.0 一致 |

## 7. 决策记录

- 2026-12-20：用户确认按「随机撒点 + 轻量松弛 + 子节点半径/角度抖动」方案修改代码。
- 2026-12-20：去网格化只替换撒点与追加松弛，不改变附属树成簇、区域面安全区与 L4 锚点约束；为满足 skill 3 MiB 体积门禁，需同步精简 `regen.py` 冗余。
