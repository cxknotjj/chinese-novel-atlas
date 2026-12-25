# 势力面改用有机底形：包裹 `places` 子树节点，保持虚线展示

| 项 | 内容 |
|---|---|
| 状态 | SUPERSEDED |
| 创建日期 | 2026-12-23 |
| 所属模块 | scripts |
| 需求来源 | 用户：「势力区块应该参考l1，l2吧，让势力能够包裹住下属地点，不过展示成现在这种虚线。」；grill 4 问均按推荐项拍板（见第 4、7 节） |

> 本方案已被 [20261223-political-tight-outline.active.md](20261223-political-tight-outline.active.md) 替代：旧有机包络外鼓误包外部地区，且势力面几何已改为并入下属区块面与成员核心的非成员排斥单环凹轮廓。

## 1. 原始诉求

> 势力区块应该参考l1，l2吧，让势力能够包裹住下属地点，不过展示成现在这种虚线。

当前 `political_regions[].polygon` 由 `regen.py::_layout_political` 用「`places` 节点凸包向外推 3 单位」生成，前端 `drawAtlasPolitical` 再做 Chaikin 平滑 + 虚线描边。它只是紧贴节点的凸包，不是 L1/L2 那种带外扩与多频噪声的有机底形，也没有把 `places` 下属节点算进去；用户希望势力面参考 L1/L2 的底形生成方式，能包住其下属地点，展示仍用现在的虚线样式。

## 2. 目标与边界

**目标**

- 势力面底形改用与 L1/L2 相同的有机底形算法（子树节点凸包 + 外扩 + 径向多频噪声），保证包裹 `places` 及其全部后代节点（含 stamp 外框）。
- 参数取 **L2 档**：180 点、半径下限 2.5、`pad=2.4`、噪声 `2.2–6.8`、`amp_ratio=0.13`；不生成岛链与海湾（固定单块）。
- `label_at` 取底形点集质心（与生成中心一致，必在底形内），写回 1 位小数。
- 前端保持现有虚线样式（`drawAtlasPolitical` 不动：半透明填充 + `setLineDash([5, 4])` 虚线描边 + Chaikin 平滑）。
- `audit` 的「势力面缺 polygon」判定改为：`places` 中任一地点或其子树有节点即可由 `map_organic.py --all` 生成（warning），否则仍 error。
- 现有书：凡人修仙传 4 个势力面用 `map_organic.py --seed 6 --all` 重生成新底形并重建 demo；蛊真人无 `political_regions` 不受影响。

**非目标**

- 不为势力面增加 `islands` / `bays` 字段（固定无岛链无海湾）。
- 不改变势力面语义：`org/name/layer/layers/places/color/opacity`、覆盖地点 chip、点击/悬停命中与 `label_at` 碰撞避让逻辑不变。
- 不改 L1/L2 底形生成结果（重构需保持 `generate_region_organic` 输出逐字节一致，现有书重跑 `--all` 区块变更数应为 0）。
- 不改前端渲染与编辑器拖拽逻辑；手写 polygon 仍原样使用（`--all` 才会覆盖重算）。
- 不处理势力面之间或与 L1/L2 区块的重叠裁剪（叠加层可重叠，既有行为）。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| 势力面是凸包外扩 | `regen.py:533-550 _layout_political`：`_hull(pts)` 后沿质心方向外推 3，`places` 只取有节点的项，`<3` 点时用 8 点圆 | 没有参考 L1/L2 有机底形，也不含后代节点 |
| 前端虚线不变 | `template/60-map-surface.js:692-722 drawAtlasPolitical`：`atlasChaikin(t.polygon, 2)` + 填充 + `setLineDash([5,4])` 描边 | 只需改 polygon 数据，前端不用动 |
| L1/L2 有机底形可复用 | `organic.py:144-330 generate_region_organic`：解析 own 地点 → `_subtree_nodes` 取子树节点（含 stamp 外框）→ 凸包/外扩/噪声/海湾/岛链；`floor_r` L1=4.0、非 L1=2.5 | 把几何主体抽成 `generate_organic_shape(points, ...)`，势力面直接调用 L2 档参数 |
| 现文档自相矛盾 | `schema-spatial.md:142` 写 `places`「不再用于计算几何」、`polygon`「必填」；实际 `_layout_political` 用 `places` 算几何且缺省可由 `--all` 生成 | 同步改 `places` 与 `polygon` 说明 |
| 现有数据 | 凡人 4 个势力面（七玄门 / 黄枫谷 / 九国盟 / 天道盟），polygon 仅 3–5 点凸包；蛊真人 0 个 | 重生成凡人并重建 demo 即可验证 |

事实与推断：以上均已读码与统计数据确认；4 项边界已由用户拍板。

## 4. 方案

1. **抽取有机底形核心（`scripts/novel_atlas/map/organic.py`）**
   - 新增 `generate_organic_shape(points, *, seed_key, level=2, bays=0, islands=0, amp_ratio=0.13, amp_min=2.2, amp_max=6.8, pad=2.4, avoid_polys=None, main_avoid_polys=None, contain_poly=None, n_ang=180, canvas_w=100.0, canvas_h=100.0, min_size_seed=None)`：承接原 `generate_region_organic` 从凸包到返回 `{polygon, parts}` 的全部几何逻辑，`bays`/`islands` 为已解析的数量；`level == 1` 时半径下限 4.0 并 `ensure_min_size`。
   - 新增 `subtree_nodes(place_ids, nodes, by_id, stamp_fps=None)`（合并多个地点的子树节点并去重）；`_subtree_nodes(place_id, ...)` 改为其单项包装。
   - `generate_region_organic` 保留原签名与区域字段 `islands`/`bays` 解析，解析出数量后调用 `generate_organic_shape`；输出与改动前一致。
2. **势力面生成（`scripts/novel_atlas/map/regen.py`）**
   - `_layout_political(layout, places, by_id, seed, stamp_fps=None)`：对每个 `pr`，收集 `places`（须在 `by_id` 中）的 `subtree_nodes`（含自身、后代与 stamp 外框）；为空则跳过。
   - 调 `generate_organic_shape(pts, seed_key=pr.id（有 seed 时加 `:seed`）, level=2, bays=0, islands=0, n_ang=180, canvas_w=W, canvas_h=H)`；`polygon` 取结果主环并按画布 `0–W / 0–H` 夹取（`round(..., 2)`）；`label_at = [_r(cx, W), _r(cy, H)]`，`(cx, cy)` 为点集质心。
   - `regenerate_map_layout` 把已有 `fps` 传给 `_layout_political`。
3. **审计（`scripts/novel_atlas/map/audit.py`）**
   - 势力面缺 `polygon` 时，`places` 中任一地点本身或其子树在 `node_places` 里 → warning；否则 error。
4. **契约与文档**
   - `contracts.py` 的 `political_regions[].polygon / label_at` 行改为「可选；`places` 或其子树有节点时缺省 warning、由 `map_organic.py --all` 生成（L2 档有机底形、180 点、无岛链无海湾），否则 error；已写时 ≥3 个 `[x,y]`」，重生成 `schema-spatial.md` 契约块。
   - `schema-spatial.md` 势力面字段表：`places` 改为「势力控制的地点 id；生成几何时取这些地点及其全部后代节点，并用于归属线索覆盖检查」；`polygon` 改为可选/脚本生成；`label_at` 说明缺省取底形点集质心。
   - `map.md` §2.6：`polygon` 可省略（`places` 或其后代有节点时由 `map_organic.py --all` 生成有机底形，L2 档、180 点、无岛链无海湾），虚线展示不变；§2 语义字段清单同步一句。
   - `web-contract.md`、`docs/功能文档.md`、`docs/ARCHITECTURE.md` 同步。
5. **数据与回归**
   - 备份后跑 `python scripts/map_organic.py --book output/凡人修仙传 --seed 6 --all`：确认区块与节点变更数为 0、仅 4 个势力面 polygon/label_at 变化；`audit`/`validate` 通过；`scripts/build.py --book output/凡人修仙传 --out demo` 重建 demo 并提交 `demo/atlas-web/spatial.js` 等变更。
   - 蛊真人跑 `audit` 确认无新增 warning。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| 取点范围 | **已定（用户）**：`places` 及全部后代节点（含 stamp 外框） | 与 L1/L2 区块按子树节点生成同口径，势力覆盖的 L2 会连同其下 L3/L4 一起包住 | 仅 `places` 节点；另并入覆盖区块面 |
| 形态参数 | **已定（用户）**：L2 档（180 点、半径下限 2.5、外扩 2.4、噪声 2.2–6.8） | 势力面是叠加层，比 L1 更轻；与 L2 区块观感一致 | L1 档（360 点、下限 4.0、最小 8×8） |
| 形态开关 | **已定（用户）**：不支持 `islands` / `bays`，固定单块无岛链无海湾 | 叠加层不需要海岸线细节，保持虚线观感 | 支持可选字段 |
| 现有数据 | **已定（用户）**：凡人 4 个势力面重生成并重建 demo | 立即可见效果并回归验证 | 只改代码不动数据 |

## 5. 影响范围、风险与回滚

- 影响：`scripts/novel_atlas/map/organic.py`、`map/regen.py`、`map/audit.py`、`map/contracts.py`、`skills/novel-atlas/references/{map,schema-spatial,web-contract}.md`、`docs/{功能文档,ARCHITECTURE}.md`、测试、`output/凡人修仙传` 数据与 `demo/`。
- 保持不变：L1/L2 底形算法与输出、前端渲染（仍虚线 + Chaikin）、势力面语义字段与交互、手写 polygon 的行为。
- 主要风险：
  - 重构 `generate_region_organic` 引入数值差异 → 用现有书同种子 `--all` 验证区块变更 0；单测覆盖确定性。
  - 势力面点集变大（含后代/外框）后 polygon 超出画布 → 生成后按 `0–W / 0–H` 夹取，`audit` 校验点范围。
  - 势力面覆盖范围变大，可能压住更多节点/标签 → 是叠加层且透明度低、虚线边界，既有设计允许；`label_at` 取质心并在底形内。
  - 现有测试若断言旧凸包形状会失败 → 更新为新形状断言。
- 回滚：回退代码与 demo 提交；凡人 `spatial.json` / `atlas/spatial.json` / manifest 从 `.tmp` 备份恢复即可。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 单元 / 契约 | `python -m unittest tests.test_map_organic tests.test_map_regen tests.test_atlas_map tests.test_validate tests.test_contract_docs -q` | 势力面 polygon 为 180 点有机底形、包含 `places` 及后代节点、无岛链（单环）、确定可复现；`label_at` 在底形内；`audit` 对「仅后代有节点」的势力面缺 polygon 给 warning；契约块一致；L1/L2 输出不变 | 通过：连同 `test_docs_commands` 共 131 tests OK；新增 `test_political_region_wraps_subtree_of_listed_places`、`test_missing_polygon_allowed_when_descendant_has_node`，原 regen 测试补 180 点/单环/包裹后代断言 |
| 真实书回归 | 凡人 `map_organic.py --seed 6 --all` → `audit` / `validate` → `build.py --out demo`；蛊真人 `audit` | 区块/节点变更 0、4 个势力面更新、`audit` 0 错误无新增 warning；demo 正常；蛊真人无变化 | 通过：凡人「31 区块 / 217 节点，变更 0 区块」，4 个势力面均为 180 点、包裹列出节点且 `label_at` 在底形内；`audit` 0 错误 5 警告（原 6 条，越国节点被新势力面覆盖后归属线索提示消失），`validate` 通过；demo 以 `--delivery link --bg-image` 重建仅 `demo/atlas-web/{core,spatial}.js` 变化；蛊真人临时副本 `--seed 2 --all` 变更 0 区块、`audit` 无新增 warning |
| 全量测试 | `python -m unittest discover -s tests -q`（CI 模式） | 全绿 | 通过（CI 模式）：`CI=true GITHUB_ACTIONS=true` 下 Ran 949 tests OK（2 skipped） |
| 同步 / 检查 | `sync_skills.py --check`、`sync_version.py --check` | 一致 | `sync_skills.py --check` OK（缺 0 / 旧 0 / 余 0）；`sync_version.py --check` OK（4.29.0） |

## 7. 决策记录

- 2026-12-23：用户提出势力区块应参考 L1/L2，让势力包裹住下属地点，展示保持现在的虚线。读码确认：`_layout_political` 目前用 `places` 节点凸包外推 3，前端已用虚线描边 + Chaikin；`places` 未含后代节点。
- 2026-12-23 grill（4 问，均按推荐项拍板）：
  1. 取点范围 → **`places` 及全部后代节点**（含 stamp 外框）；放弃仅 `places` 节点、并入覆盖区块面。
  2. 形态参数 → **L2 档**（180 点、半径下限 2.5、外扩 2.4、噪声 2.2–6.8）；放弃 L1 档。
  3. 形态开关 → **不支持 `islands` / `bays`**，固定单块；放弃可选字段。
  4. 现有数据 → **凡人重生成势力面并重建 demo**；放弃只改代码不动数据。
