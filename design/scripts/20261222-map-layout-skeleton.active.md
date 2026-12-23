# 地图骨架由脚本生成：全量地点不漏，模型只补语义字段

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-22 |
| 所属模块 | scripts |
| 需求来源 | 用户：「spital和maplayout这两个json文件能不能完全由脚本生成，大模型生成他们两个的意义在哪里」「按照这个方案出一个文档」（方案：脚本生成完整骨架 → 模型只补语义/美术字段 → `map_organic.py --all` 重排 → audit 校验） |

## 1. 原始诉求

> 脚本生成完整骨架（保证 222 个地点一个不漏）→ 模型只补语义/美术字段（或在骨架基础上改写）→ map_organic.py --all 重排 → audit 校验。

当前 `map_layout` 的骨架（节点清单、坐标、区块）由执行 map 流程的模型按 `map.md` 第 2 节手写进 `atlas/spatial.json`；脚本只负责后续重排（`regen`）和区块底形（`organic`），不会从 `places` 生成节点。结果是模型写骨架时容易漏地点（凡人修仙传 222 个地点只写了 60 个节点、缺 162 个），而 `audit` 只在 `nodes` 完全为空时提示，部分遗漏静默通过。用户希望把机械部分交给脚本生成、模型只保留语义与美术决策，并加上覆盖检查。

## 2. 目标与边界

**目标**

- 新增脚本入口，从 `places.json` 生成**完整 `map_layout` 骨架**：节点清单覆盖全部应上图地点（不遗漏 L2/L3/L4，L1 入口按约定处理），画布按节点数自动估算，给出最小 `atlas` 默认值。
- 骨架生成支持两种模式：**新建**（忽略旧 `map_layout`，只写最小默认骨架）与**重建**（保留旧骨架里的语义/美术字段，只重建 `nodes` 并清空派生 `regions`，交给 `map_organic.py --all` 重生成）。
- `audit` 新增地点覆盖检查：把「既不在 `nodes`、也不是任一区域 `layer`」的非 `virtual` 地点汇总成一条 warning（数量 + 按 level 分布 + 示例），让任何来源的遗漏都能被看见。
- 更新 `map.md` 的流程分工：脚本生成骨架 → 模型只补语义/美术字段 → `map_organic.py --all` → `audit`。
- 用《凡人修仙传》（demo）做真实书回归：重建后 217 个节点、无覆盖 warning、L1/L2 区块自动补齐。

**非目标**

- 不自动生成语义/美术字段：`spatial_relations`、`terrain`、`routes`、`political_regions`、`time_slices`、显式 `atlas.stamps`、`title`/`seal` 文案、`map_layer` 标记仍由模型（或人）读原文产出。
- 不改 `map_organic.py` 的排布/区块算法、不改 `seed` 的行为、不改前端渲染与交互。
- 不改 `places.json` 结构与数据，不自动修改地点本身。
- 不把覆盖检查做成 `validate` 的阻断 error（旧书会立刻失败）。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| `map_layout` 骨架只能手写 | `map.md` 第 2 节「写 `map_layout`」；`atlas_map.py seed` 明确「没有 map_layout：先按 references/map.md 写地图骨架，再 seed」 | 没有从 `places` 生成整张骨架的脚本入口 |
| 重排不会补节点 | 空 layout 跑 `regenerate_map_layout` 实测输出 0 节点 / 0 区块；空 layout 跑 `seed_nodes` 实测新增 0 | `regen` 只重排已有 `nodes`，`seed` 只补已有地图层 |
| 地点遗漏静默通过 | 凡人 `places` 222 / `nodes` 60，缺 162（L1 7、L2 10、L3 67、L4 78）；`audit.py` 只在 `nodes` 为空时 warning；当前 `audit` 0 错误 6 警告、无覆盖提示 | 缺少「地点是否上图」的检查规则 |
| `seed` 兜底不全 | 凡人 `seed --levels 2,3,4` 实测能补 90 个，但只限已有层（天南/乱星海/虚天殿）；6 个无节点/无区域的 L1 层不补 | `seed` 不能替代全量骨架生成 |
| 区块可由脚本自动补齐 | `organic.py::_ensure_l1_regions` / `_ensure_l2_regions` 基于 `nodes` 的祖先链补区域壳并生成有机底形；`map_organic.py --all` 重排节点并写回两份 spatial + 重建页面 | 骨架只需要枚举 `nodes`，`regions` 可留空交给 `map_organic` |
| 画布可配置 | `map_layout.canvas` 支持 `[W,H]`（20–1000）；`regen`/前端均按 W/H 计算 | 骨架可按节点数估算画布宽度，也可用 `--canvas` 覆盖 |
| 语义字段必须由模型写 | 凡人 `spatial_relations` 20 条带 `evidence.ch/quote`；`terrain`/`routes`/`political_regions`/显式 `stamps` 是编辑决策；`regen` 只重排已有地形/路线/势力/自由 stamp，不新建 | 这些字段不纳入脚本生成范围 |
| 现有书数据可作对照 | 蛊真人：522 地点、0 virtual、L1 有下辖 9 个、无下辖 2 个，现有 513 节点与「跳过有下辖 L1、其余全进」规则完全一致；凡人按同规则应为 217 节点（含 3 个无下辖 L1、全部非 virtual 的 L2/L3/L4） | 节点枚举规则沿用蛊真人的口径，可直接验证 |

事实与推断：以上均已读码与统计确认；关键决策已全部拍板（见第 4 节与第 7 节）。

## 4. 方案

1. **新模块 `scripts/novel_atlas/map/skeleton.py`**
   - `build_skeleton(places, meta, existing=None, canvas=None, fresh=False) -> dict` 纯函数，返回新的 `map_layout`。
   - **节点枚举**（与蛊真人现有口径一致）：遍历 `places`；跳过 `virtual` 地点；跳过「有下辖（有子地点）的 L1」（由区域 `layer` 承载，不单独画点）；其余全部进 `nodes`（无下辖的 L1、全部 L2/L3/L4，含嵌套 L3 与 L4——主图隐藏但仍供局部图分区）。字段：`place`、`x`/`y`（占位坐标，画布中心；随后由 `map_organic --all` 重排）、`layer`（最近 L1 祖先 id，无则自身）、`rank`（L4=3，其余 2）、`label: true`。不写显式 `marker`/`stamp`。
   - **画布**：`--canvas` 传入优先；否则 `existing.canvas` 保留；都没有时按节点数估算 `W = clamp(100, 1000, round10(100 × max(1, √(n/80))))`、`H = 100`（n≤80 → `[100,100]`；凡人 217 → `[160,100]`；蛊真人 513 → `[250,100]`）。
   - **新建（`fresh=True` 或旧 layout 不存在）**：只写 `mode: "schematic"`、`canvas`、`canvasMode: "bounded"`、默认 `note`（含「示意」「非经纬度」）、`regions: []`、`nodes`、`routes: []`、`terrain: {}`、`atlas: {title: {text: meta.title 或书名, direction: "vertical"}}`。
   - **重建（旧 layout 存在且非 fresh）**：保留旧 layout 的语义/美术字段——`terrain`、`routes`、`political_regions`、`atlas`（含 `stamps`/`title`/`seal`/`marker`/`stampPolicy` 等）、`time_slices`、`note`、`detailView`、`canvas`/`canvasMode`（未传 `--canvas` 时）；**重建 `nodes`**（按上面的枚举规则，坐标占位）、**清空 `regions`**（由 `map_organic --all` 重新生成），其余未列字段原样保留。`spatial_relations` 不在 `map_layout` 里，写回时不动。
2. **CLI：`scripts/atlas_map.py` 新增子命令 `skeleton`**
   - 参数：`--book`（必填）、`--canvas WxH`（可选）、`--fresh`（丢弃旧 layout 全部字段）、`--apply`（默认只预览：打印将生成的节点数/按 level 分布/画布/保留的语义字段；加 `--apply` 才写盘）、`--json`。
   - 写盘复用 `map_organic.py::_run_full` 的写回逻辑（抽公共 helper）：`atlas/spatial.json`（保留 `spatial_relations`）、源 `spatial.json`（存在时）、manifest spatial 切片 `count`/`sha256`；不改 `index.html`，由后续 `map_organic.py --all` 重建。
   - 幂等：同一 `places` 连跑两次结果一致；对已有完整节点（如蛊真人 513）重建后节点集合不变（仅坐标重置为占位，随后 `map_organic` 重排）。
3. **`audit.py` 新增地点覆盖检查**
   - 规则（`map` 类）：对每个非 `virtual` 地点，若既不在 `nodes` 的 `place` 集合里、也不是任一 `regions[].layer`，则记为未覆盖；忽略「有下辖的 L1」（按约定由区域承载；若它连区域都没有也会被 `_ensure_l1_regions` 在 `map_organic --all` 时补上，不计入未覆盖）。
   - 输出**一条汇总 warning**：`地图未覆盖 N 个地点（L1 x / L2 y / L3 z / L4 w）：示例 id1、id2…；在 nodes 补节点，或跑 atlas_map.py skeleton / seed`；全部覆盖时不输出。不做成 error，不阻断旧书构建。
   - `contracts.py` / `schema-spatial.md` 的 audit warning 清单同步补这一条。
4. **流程与文档（`map.md` 第 2 节改写）**
   - 主路径改为：`atlas_map.py skeleton --apply` 生成完整骨架 → 模型只写语义/美术字段（`spatial_relations`、`terrain`、`routes`、`political_regions`、显式 `atlas.stamps`、`time_slices`、`title`/`seal`、`map_layer` 标记、`detailView` 等）→ `map_organic.py --all` 重排并生成 L1/L2 区块 → `audit` / `validate` / `build`。
   - 明确模型不得靠删 `nodes` 来隐藏地点（用 `stampPolicy`/`rank`/`attrs.mainStamp` 等语义字段控制主图显示；L4/嵌套 L3 主图本就隐藏，但坐标保留给局部图）。
   - `seed` 保留为「已有书补漏」工具，不再是建图主路径。
5. **真实书回归（凡人修仙传 / demo）**
   - 备份现有 `spatial.json`、`atlas/spatial.json`、`demo/` 后：`skeleton --apply`（重建模式，保留 `spatial_relations`/`terrain`/`routes`/`political_regions`/`atlas.stamps`/`title`/`seal`）→ `map_organic.py --book output/凡人修仙传 --seed <无几何 warning 的 seed> --all` → `audit` / `validate` → 重建 demo → 无头浏览器核对：217 个节点、L1/L2 区块、点击详情、0 控制台报错。
   - 蛊真人不动数据，只跑一次 `audit` 确认覆盖检查为 0、现有布局不受影响。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| 生成器入口 | **已定（用户）**：`atlas_map.py skeleton` 子命令 + `map/skeleton.py` 纯函数 | 与 `seed`/`apply-layout` 同一 CLI 入口；纯函数便于测试 | 独立脚本；扩展 `seed` |
| 已有 layout 处理 | **已定（用户）**：重建模式保留语义字段、重建 `nodes`、清空 `regions`；`--fresh` 才全量覆盖 | 迁移旧书不丢已写好的地形/势力/配图；`regions` 交给 `map_organic` 重生成 | 每次全量覆盖；只补缺失 |
| 画布尺寸 | 按节点数估算 `W = clamp(100, 1000, round10(100×√(n/80)))`、`H=100`，`--canvas` 可覆盖；未传且旧 layout 有 `canvas` 时保留旧值 | 217 节点 → 160 宽、513 → 250 宽，避免挤在 100 宽；默认 100 宽不变；未单独 grill，取建议值 | 固定 100；强制必填 |
| 覆盖检查级别 | **已定（用户）**：一条汇总 warning，不阻断 | 旧书（凡人 demo）立即可见但不打断构建；不制造 158 条噪声 | error；每个地点一条 warning；L1/L2 error + L3/L4 warning |
| 迁移范围 | **已定（用户）**：迁凡人修仙传 + 重建 demo；蛊真人只跑 `audit` 验收、数据不动 | 用凡人验证「一个不漏」并补齐 demo 的 L1/L2 区块 | 两本都重排；只改代码不迁书 |

## 5. 影响范围、风险与回滚

- 影响：新增 `scripts/novel_atlas/map/skeleton.py`；改 `scripts/atlas_map.py`（子命令 + 写回 helper）、`scripts/novel_atlas/map/audit.py`（覆盖 warning）、`scripts/novel_atlas/map/contracts.py`（warning 清单）、`skills/novel-atlas/references/map.md` / `schema-spatial.md`、测试；迁移 `output/凡人修仙传` 与 `demo/`。
- 保持不变：`map_organic.py` 排布与区块算法、`seed` 行为、前端渲染/交互、`places.json` 结构、`spatial_relations` 数据。
- 主要风险：
  - 重建模式清空 `regions` 后若忘记跑 `map_organic --all`，页面会没有区块面 → 文档写明顺序，`skeleton --apply` 输出提示「下一步跑 map_organic.py --all」；回归测试覆盖。
  - 覆盖 warning 会让旧书多一条 warning → 是 warning 不是 error，不阻断构建；迁移后消失。
  - 占位坐标重置旧书手工编排的节点位置 → 重建模式本来就要重排（`map_organic --all`）；若想保留手排位置，不走 skeleton、用 `seed` 补漏。
  - 画布估算对超大书可能偏窄 → `--canvas` 可覆盖。
- 回滚：代码回退到上一提交即可；数据迁移前备份 `output/凡人修仙传/spatial.json`、`atlas/spatial.json`、`atlas/manifest.json`、`demo/` 到 `.tmp`，可整体恢复。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 单元 / 契约 | `python -m unittest tests.test_map_skeleton tests.test_atlas_map tests.test_validate tests.test_map_organic tests.test_map_regen tests.test_map_canvas -q` | 节点枚举覆盖全部非 virtual 地点（跳过有下辖 L1）；virtual 不进；L1 无下辖进；L3/L4 全进；canvas 公式；重建保留语义字段/清空 regions；audit 覆盖 warning 数量与示例；全量覆盖不报 | 通过：Ran 145 tests OK（连同 `test_design_docs` 共 170 OK） |
| 真实书回归 | 凡人：`skeleton --apply` → `map_organic.py --book output/凡人修仙传 --seed <seed> --all` → `audit` / `validate` / 重建 demo；蛊真人只跑 `audit` | 凡人 217 节点、audit 无覆盖 warning、L1/L2 区块完整、页面 0 报错；蛊真人 0 覆盖 warning、布局不变 | 通过：凡人 `skeleton` 预览 217 节点（L1 3 / L2 50 / L3 81 / L4 83）、画布 `[160,100]`，现存 217 节点 / 31 区块，`audit` 0 错误 6 警告（均为原有显式 attach 与归属线索，无覆盖/几何 warning）；蛊真人 513 节点 / 40 区块、`audit` 0 错误 3 警告、无覆盖 warning，数据未动；demo 于 `a89aaa6` 重建 |
| 全量测试 | `python -m unittest discover -s tests -q` | 全绿 | 通过（CI 模式）：`CI=true GITHUB_ACTIONS=true` 下 Ran 944 tests OK（2 skipped）；本地不带 CI 时 3 项 3 MiB 体积检查失败（skill 3.01 MiB，超 11275 字节；`test_pack_skill` ×2、`test_release_check`），按 `45521f2` 该检查仅本地执行、CI 跳过 |
| 同步 / 检查 | `sync_skills.py --check`、`sync_version.py --check`、`pack_skill` 体积 | 一致且在 3 MiB 内 | `sync_skills.py --check` OK（缺 0 / 旧 0 / 余 0）；`sync_version.py --check` OK（4.27.0）；`pack_skill` 本地 3.01 MiB 超 3 MiB 上限 11275 字节（CI 跳过，未再压缩素材） |

## 7. 决策记录

- 2026-12-22：用户提出「spatial 和 map_layout 能不能完全由脚本生成，大模型生成它们意义在哪里」，确认分工：机械部分（节点清单/坐标/区块/画布/默认题签）脚本生成，语义与美术字段（证据、地形、路线、势力面、时态、显式配图与题签）由模型读原文产出。
- 2026-12-22：用户选定方案「脚本生成完整骨架（保证 222 个地点一个不漏）→ 模型只补语义/美术字段 → map_organic.py --all 重排 → audit 校验」，要求先出方案文档。
- 2026-12-22 grill 第 1 轮（4 问，均按推荐项拍板）：
  1. 生成器入口 → **`atlas_map.py skeleton` 子命令 + `map/skeleton.py` 纯函数**；放弃独立脚本、扩展 `seed`。
  2. 已有 layout 处理 → **重建并保留语义字段**（`--fresh` 才全量覆盖）；放弃每次全量覆盖、只补缺失。
  3. 覆盖检查级别 → **一条汇总 warning**；放弃 error、分级报错、逐地点 warning。
  4. 迁移范围 → **迁凡人 + 验收蛊真人**；放弃两本都重排、只改代码不迁书。
  - 画布尺寸未单独提问，按建议值记录：`W = clamp(100, 1000, round10(100×√(n/80)))`、`H=100`，`--canvas` 可覆盖。
- 2026-12-23：收尾补齐 `map.md` §1/§2/§2.6/§2.7/§4 与「不要做」（骨架 → 语义字段 → 同步 → 重排）、`WORKFLOW.md` 去掉 `skeleton` / `spatial-sync` 的「计划」标注；`test_docs_commands.py` 参数检查改读 argparse 实际选项串（修正 `--all` 因 dest 为 `full` 的误报）；版本升至 4.27.0 并在 `CHANGELOG.md` 补记。
