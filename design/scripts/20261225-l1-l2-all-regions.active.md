# 让所有 L1/L2 地点（含无子地点的叶子 L2）都产生区块

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-25 |
| 所属模块 | scripts |
| 需求来源 | 用户原话：「现在让所有l2，l1都能够产生区块，而不是现在l2下没有地点的话不产生区块。」 |

## 1. 原始诉求

> 现在让所有l2，l1都能够产生区块，而不是现在l2下没有地点的话不产生区块。

当前地图区块生成规则中，L1 只要子树内有节点就会产生有机区块（含叶子 L1），而 L2 额外要求「自身有子地点（`parent` 被其他地点引用）且子树内有节点」才补区域壳、生成固定有机底形。结果是没有下辖子地点的叶子 L2（例如凡人修仙传 50 个 L2 中有 27 个、蛊真人 77 个 L2 中有 49 个）在主图上只有几何图标与节点名、没有自己的区块面。用户希望 L1、L2 都能产生区块，不再因为 L2 下面没有地点而不产生。

## 2. 目标与边界

**目标**

- 所有满足覆盖口径的 L1、L2 地点在 `map_organic.py` 生成后都拥有自己的 `regions[]` 区块面（`layer` 指向该 L2/L1 自身、`polygon`/`parts` 为固定有机底形、`r_<地点后缀>`）。
- `map_organic.py --all`（`regenerate_map_layout`）排点时为所有纳入范围的 L2 区块预留分格/安全区，避免新补区块大面积覆盖同父其他分支节点或互相重叠。
- 同步契约单源（`contracts.py`）、参考文档、ARCHITECTURE、功能文档与 `skills/novel-atlas/` 分发副本，全量测试与 CI 样例门禁通过，真实书渲染截图肉眼验收。

**非目标**

- 不改变 `places.parent` 行政归属树、地点 level 判定（`places_taxonomy.py`）与 L3/L4 的区块规则（L3 容器仍走手写 `regions` 壳规则，不自动给 L3/L4 补区块）。
- 不改变「有子地点 L1 不进 `nodes`」的骨架约定；叶子 L2 保留在 `nodes` 中（已确认，与有子 L2 一致，作为区块锚点与路线/势力面定位点，前端按 `regionLayerIds` 由区块面承载渲染）。
- 不 push 远端；不触碰工作区中与本次无关的未提交修改（`feature(plan).md`、`scripts/pack_skill.py`、`scripts/release_check.py`、`tests/test_pack_skill.py`、`tests/test_release_check.py`）。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| L2 下没有子地点就不产生区块 | `scripts/novel_atlas/map/organic.py:409-446` `_ensure_l2_regions`：要求 `cur.get("level") == 2 and cur.get("id") in has_kids`；`regen.py:250-281` `_region_places` 同样要求 `cur["id"] in has_kids` | 根因就是这两处 `has_kids` 门限，以及 `_emit_region_exclusions` 只按 `landmarks`（L3 地标）排安全区 |
| L1 并非全部情况都有区块 | `organic.py:366-406` `_ensure_l1_regions` 只遍历 `l1_with_nodes`（沿 `nodes` 祖先链找到的 L1）；`generate_region_organic` 在 `_subtree_nodes` 为空时返回 `None` | 有节点支撑的叶子 L1 当前已经会补壳并生成区块；真正缺的是「子树内完全无节点」的 L1（例如无子地点且自身 `virtual` 不在 `nodes` 的 L1） |
| 真实书里大量叶子 L2 无区块 | 实测 `output/`：凡人修仙传 L1=8（均已落区块，其中 3 个叶子 L1 已在 `nodes` 且有区块），L2=50 中叶子 L2=27、有区块仅 23；蛊真人 L2=77 中叶子 L2=49、有区块仅 28 | 本次改动的实际效果主要是给大量叶子 L2 补上区块面；L1 在常规书上已接近全覆盖 |
| 前端已有「区域入口节点由区域面承载」机制 | `template/50-map-model.js`：`regionLayerIds = new Set(regions.map(r => r.layer))`；`mainStamp === 'auto'` 且 id 在 `regionLayerIds` 时置空；`template/68-map-scene.js`：`regionLayerIds.has(n.id)` 时不画节点标签、不画几何小点标记；`template/60-map-surface.js`：显式 attach 的 stamp 仍画 | 有子地点的 L2 目前在 `nodes` 里也有节点，但因 `layer` 指向自己，主图只画区块面 + 区域名（面视觉中心锚点），不画小点/重复名。叶子 L2 补区块后若保留 `nodes` 节点，会自动走同一条渲染路径，无需改前端即可一致 |
| 只改 `organic.py` 不改 `regen.py` 会漏排点避让 | `regen.py:284-295` `_emit_region_exclusions` 对 `info["landmarks"]` 循环加椭圆 avoid；叶子 L2 的 `landmarks` 为空时 `all(...)` 为 True 但内层循环 0 次 → 不加任何 avoid | 放开 `has_kids` 时必须同步让叶子 L2 的排点预留/avoid 以自身节点位置为中心，且 `_subtree_region_area` 包含叶子 L2 使其分支按 cluster 分格 |
| 审计对 `polygon: None` 的 L1/L2 区域壳给 warning 而非 error | `map/audit.py`：`poly is None` 且 `layer` 指向 level 1/2 地点时 `report.warn("...未写 polygon：几何将由 map_organic.py --all 生成")` | 只补壳但子树无节点生成不出底形时，会永久留下一条缺 polygon warning；因此「无节点空壳是否补区块」需要明确口径 |
| 势力面会硬排斥外部 L1/L2 区块面并整块并入下属区块面 | `map/political.py` `political_region_polys`：下属区块整块并入 `member_polys`；外部非下属非祖先 L1/L2 区块进 `hard_polys` | 叶子 L2 区块变多后，势力面并入范围与外部硬排斥面都会随之变化（外部叶子 L2 不再只是节点盘硬排斥，而是整块区块面硬排斥），需在方案与验收中检查势力面效果 |
| Python 审计复刻与前端在「区域入口取消 auto stamp」上有小差异 | `template/50-map-model.js` 有 `if (n.mainStamp === 'auto' && regionLayerIds.has(n.id)) n.mainStamp = null`；`scripts/novel_atlas/map/derived.py` `resolve_nodes` 没有对应清除（默认 `landmarks` 策略下 L2 非 landmark 不受影响，`all` 策略下有差异） | 属于已有口径不一致，改动区块覆盖后建议顺手对齐（单源契约本就说区域入口由面承载、不自动配图） |

事实与推断：
- 已证实：非 `virtual` 的叶子 L2 按 `skeleton.py` 规则在 `nodes` 中有坐标（`enumerate_nodes` 只跳过 `virtual` 与有子地点的 L1），因此去掉 `has_kids` 后它们的 `_subtree_nodes` 至少包含自身节点 `(x, y)`，能生成 `floor_r = 2.5` 的有机底形。
- 待确认（由 grill 拍板）：叶子 L2 的视觉承载形态、是否覆盖无节点/`virtual` 空壳、不带 `--all` 时是否允许挪已有节点、正式书数据写回范围。

## 4. 方案

1. `organic.py` 补壳与底形范围：
   - `_ensure_l2_regions` 删除 `has_kids` 计算与 `cur.get("id") in has_kids` 条件：凡子树内（含自身）有坐标节点的 L2 都补区域壳（`id = r_<后缀>`，冲突加 `_l2` 后缀，`layer = L2 自身 id`，`name = L2 名`，`shape` 按 `branch` 取 `sea`/`void`/`land`）。子树内完全无坐标节点的 L2 不补壳。
   - `_ensure_l1_regions` 逻辑不变（本来就是按 `l1_with_nodes` 补壳，即子树内有节点的所有 L1 含叶子 L1）。
   - 底形生成沿用现有 `generate_region_organic`（L2 180 点、半径下限 2.5、`layer` 指向自身 L2、嵌套 L2 先父后子由 `contain_poly` 约束进父区块、同父其他分支节点 `OTHER_NODE_CLEAR` 安全区、同 level 无祖先关系区块收边）。叶子 L2 的点集就是自身节点（若有显式 attach stamp 外框 `stamp_fps` 则含外框四角）。
2. `apply_organic_layout` 非 `--all` 局部推开冲突外部节点：
   - 在 `apply_organic_layout` 内记录本次新补壳的 region id 集合 `created_ids`（补壳前后 `id` 差集，不改 `_ensure_*` 返回签名）。
   - 同 level 收边完成后，若 `created_ids` 非空，函数内延迟 import `regen._relocate_foreign_overlaps` 并调用，传入 `only_region_ids=set(created_ids)`（只让「新补壳区块盖到的外部节点」触发就近挪移；被挪节点仍避开它身上的其他禁入区块、留在自身所属区块 `target_own` 内、保持最小间距，不动新区块自身子树节点）。
   - `regen._relocate_foreign_overlaps` 增加可选关键字参数 `only_region_ids=None`：默认 `None` 时处理所有冲突节点；传入时仅当节点落在某个 id ∈ `only_region_ids` 的禁入区块有效边界内才纳入待挪集合。实现期修复其两处导致挪不动/来回振荡的缺陷（先写复现测试红后改绿）：候选点先用落盘精度 `_r()` 取整再做包含/间距过滤（原先浮点通过检查、四舍五入落回区块内）；候选点避让改为该节点的**全部**禁入区块集合 `forbid_map[pid]`（原先只避开当前正盖着它的 `avoid_eff`，在两个相邻区块间来回振荡），收敛轮数上限 4→12（`not bad` 或 `not moved` 时立即提前返回）。
   - 非 `--all` 的 `map_organic.py` 写回行为（只写书根/读入的那份 `spatial.json`、不写 manifest/不重建页面）保持原契约不变；正式书凡人重跑走 `--all`（见下）。
3. `regen.py`（`--all` 整图重排）排点预留：
   - `_region_places` 去掉 `has_kids` 门限：所有子树有节点的 L2 进 `owners`；每个 owner 记录 `anchors`：优先 L3 直属地标 `landmarks`（原逻辑），为空时退回 L2 自身节点列表（若 L2 自身不在 `nodes`，退回子树 `nodes`）。
   - `_emit_region_exclusions` 改用 `anchors` 作为安全区中心点列表：当 `anchors` 非空且都已放置时，围绕每个锚点放置位置输出半径椭圆 avoid（半径公式沿用 `r + pad + 2.5` / `(r + pad)*asp + 2.5`）。
   - 由于 `_subtree_region_area` 遍历 `region_places` 已自然包含叶子 L2，叶子 L2 分支在 `_layout_tree` 中 `area(b) > 0` → 自动按 cluster 分到独立 treemap 格子（先于零散 leaves 布局并写入安全区），零散 L3/L4 叶子节点后续排点自动绕开叶子 L2 区块安全区。
4. 前端与 `derived.py`：均不改。
   - 叶子 L2 已在 `nodes` 且区块 `layer` 指向自身 → 自动命中前端 `regionLayerIds`：由区块面 + 区域名（视觉中心）承载，不画几何小点、不重复节点标签、不自动配图；显式 attach 的 stamp 仍画（与有子 L2 完全一致）。
   - `derived.resolve_nodes` 的 `fp` 计算顺序与前端 `foot`/`stampWorldSize` 本就一致（`regionLayerIds` 清 `mainStamp` 在 `foot` 避让之后），无需改动。
5. 契约与文档同步（`sync_skills.py` 生成 `skills/novel-atlas/` 扁平副本）：
   - `contracts.py`：更新涉及 L2 区块生成条件、`map_organic.py` 范围/局部推开的条目文案，重新生成 `schema-spatial.md` 的契约速查块（`test_contract_docs.py` 校验）。
   - `skills/novel-atlas/references/map.md`、`schema-spatial.md`、`web-contract.md`、`docs/功能文档.md`、`docs/ARCHITECTURE.md`（`map_organic.py` 行）以及 `scripts/map_organic.py` / `organic.py` 顶部说明改为新口径；删除「没有子地点的 L2 不给区块」「有子地点且子树内有节点」旧表述。
6. 版本与发布门禁：属用户可感知生成行为变化，按 AGENTS.md 升 minor 版本 `4.30.0 → 4.31.0`，`CHANGELOG.md` 顶部新增 4.31.0 节，改 `VERSION` 后运行 `python scripts/sync_version.py --write`，再跑 `--check`、`sync_skills.py --check`、`release_check.py`。
7. 数据落地与 demo：
   - 重跑前备份 `output/凡人修仙传/spatial.json`、`output/凡人修仙传/atlas/spatial.json`、`output/凡人修仙传/atlas/manifest.json`、`output/凡人修仙传/index.html` 到 `.tmp/l1l2-regions-backup/`（备份目录在 `.gitignore` 的 `.tmp/` 下，不入库）。
   - 正式重跑凡人修仙传：`python scripts/map_organic.py --book output/凡人修仙传 --seed 6 --all`（沿用 4.30.0 种子与 `--all` 完整门禁 + `write_spatial` 三处写回 + `build.py` 重建 `index.html`）。
   - 以 link 模式 + 背景图 `demo/assets/bg-afcaf3f9c9c1.jpg` 重建 demo（沿用 4.30.0 的 demo 重建方式，使仓库内 demo 与新地图一致）。
   - 蛊真人、fictional 只在 `.tmp/` 临时副本验证，不改其 `output/` 正式数据。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| 叶子 L2 视觉形态 | **区块面承载**（与有子 L2 一致：画有机区块面 + 区域名，不画几何小点、不重复画节点名；保留 `nodes` 坐标，显式 attach stamp 仍画） | 用户 2026-12-25 拍板；复用前端既有 `regionLayerIds` 契约，风格统一，前端零改动 | 区块作底衬同时保留几何小图标（被否：需改前端并处理图标/标签重叠） |
| 覆盖口径 | **有坐标依据才生成**：去掉 L2 的 `has_kids` 限制，子树内至少有一个坐标节点（含自身在 `nodes`）的 L1/L2 全部产生区块；子树完全无坐标节点的空壳不补壳 | 用户 2026-12-25 拍板；无坐标空壳无落笔锚点，硬画会乱放并留永久缺 polygon warning；三本真实书全部 L1/L2 均满足 | 非 virtual 无条件补位 / 含 virtual 派生锚点硬画（均否） |
| 非 `--all` 时已有节点坐标 | **允许局部推开冲突节点**：不整图重排；仅对本次新补壳区块盖到的外部节点做局部就近挪移，保护其他节点；`--all` 仍整图重排 | 用户 2026-12-25 拍板；复用 `_relocate_foreign_overlaps` 保证与审计禁入判定同口径且不破坏所属区块包含 | 完全不动任何节点坐标（被否） |
| 现有书数据写回 | **只重跑凡人修仙传**（`--seed 6 --all` 完整链路写回两份 spatial、manifest、重建 `index.html`，先备份）并重建 demo；蛊真人/fictional 只在临时副本验证 | 用户 2026-12-25 拍板只写回凡人；Q4 要求写回三处数据 + 页面，`--all` 是唯一能同时满足且带 `audit`/`validate` 失败不写回门禁的入口 | 两本都写回 / 都不动 `output/` |
| `derived.py` / 前端模板 | 不改 | 核对确认 `fp` 计算顺序两边本就一致，`regionLayerIds` 已原生支持新区块承载叶子 L2 | 改 `fp` 清除逻辑（会破坏前端 `foot` 已按外框避让的顺序一致性） |

## 5. 影响范围、风险与回滚

- 影响：`scripts/novel_atlas/map/{organic,regen,contracts}.py`、`scripts/map_organic.py`（docstring）、`skills/novel-atlas/references/{map,schema-spatial,web-contract}.md`（及 `sync_skills.py` 生成的 `skills/novel-atlas/` 副本）、`docs/{功能文档,ARCHITECTURE}.md`、`tests/`（`test_map_organic.py`、`test_map_regen.py` 等）、`VERSION` / `CHANGELOG.md` / `sync_version.py` 同步文件、正式 `output/凡人修仙传`（不入 git）与 `demo/atlas-web/*`、`demo/index.html`（按实际 build 产物）。
- 保持不变：`places.parent` 层级、`level` 判定、L3/L4 不自动补区块、`skeleton` 节点枚举规则、前端模板 JS/CSS、`derived.py`、非 `--all` `map_organic.py` 的写回文件范围与 `--regions` 过滤契约、`apply_organic_layout` 返回值结构（变更 region id 列表）。
- 主要风险：
  - 叶子 L2 区块与邻近同父其他分支节点/区块重叠 → `regen` 排点安全区椭圆 + 非 `--all` 局部推开被新补区块盖到的外部节点 + 同 level 收边；验收 `audit` 的重叠与「区块覆盖其他分支」warning 增量。
  - 势力面因外部叶子 L2 区块进入 `hard_polys` 而轮廓改变 → 在凡人（4 个势力面）实测外部区块不被包入、成员区块并入正常，并截图验收。
  - `--all` 重排后部分嵌套或密集 L2 触发 `audit` error（越界）导致 `map_organic.py --all` 拒绝写回 → 先在临时副本试跑 `--seed 6 --all` 检查 `errors`/`warnings` 再写正式书；失败保留备份不丢数据。
  - 若 `p_empty` 类旧测试断言文案与新口径冲突 → 更新断言说明而非放宽契约；`--all` 默认不带的 `--seed` 与旧 `--seed 6` 差异用固定种子测试隔离。
- 回滚：代码、文档、版本回退对应 commit；凡人正式文件从 `.tmp/l1l2-regions-backup/` 恢复备份并重建页面即可，无 schema 迁移。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 单元 / 契约（先红后绿） | 新增/修改用例先跑确认红（6 个新用例失败、其余 46 个旧用例绿），实现后转绿；后续追加 `_relocate_foreign_overlaps` 取整与防振荡复现测试同样先红后绿；最终全量 `CI=true GITHUB_ACTIONS=true python -m unittest discover -s tests -q` | 叶子 L2 生成 180 点区块且含自身坐标；无坐标空壳不补壳；regen 为叶子 L2 预留安全区；非 `--all` 局部推开被新补壳盖到的外部冲突节点且不整图重排、不重复挪；取整后坐标复检与全量禁入避让不振荡 | 通过。全量 `Ran 967 tests ... OK (skipped=2)`；`tests.test_contract_docs` 8 tests OK（契约速查已重生成同步） |
| CI 样例与发布门禁 | `python scripts/validate.py --book output/fictional`、`python scripts/build.py --book output/fictional --out .tmp/l1l2/build-check-fic`、CI 模式 `python scripts/release_check.py`、`python scripts/sync_version.py --check`、`python scripts/sync_skills.py --check` | 样例校验/构建退出码 0；发布前检查与两份同步检查通过 | 通过。fictional `validate` rc=0（0 错误、2 条基线 warning）、`build` rc=0；`release_check` 输出 `OK 发布前检查通过（4.31.0）`；两份 `--check` 均 OK |
| 非 `--all` 真实书路径 | 在凡人副本还原备份的 31 区块书根 `spatial.json`，跑 `map_organic.py --seed 6`（非 `--all`）两次 | 补齐全部 27 个叶子 L2（区块达 58）；第二次运行不重复挪动节点 | 通过。run1 区块 31→58；run1→run2 节点坐标变动数为 **0**，幂等不反复推挤 |
| 真实书回归与截图 | 凡人正式跑 `python scripts/map_organic.py --book output/凡人修仙传 --seed 6 --all`（已先备份到临时目录）并 link + 背景图重建 demo；用无头 Chrome CDP 打开 `output/凡人修仙传/index.html?view=map` 截图并与 `HEAD` 基线副本（同 `--seed 6 --all`）对比 | 所有 L1/L2 有区块；`audit`/`validate` 0 错误；势力面正常；区域入口无双名/小点残留；0 JS 异常 | 通过。凡人区块 31→58（L1=8、L2=50，模型核对 `leafL2NoReg=[]`、`autoOnRegionLayer=[]`、4 个势力面各 180 点）；`audit` 0 错误、7 条 warning（基线 6 条既有归属/stamp 提示 + 1 条荒岛/奇渊岛相邻 L2 底形 0.6% 轻微重叠提示，无新增越界/覆盖其他分支 warning）；蛊真人临时副本 40→89（11 L1 + 77 L2 全覆盖，另 1 个手写子区域），warning 4 条与基线一致。截图肉眼确认乱星海叶子 L2 均呈独立区块面 + 区域名、无重复节点名、风格统一，`exceptions: []`、`consoleErrors: []` |
| 重装验证 | `python scripts/pack_skill.py --out .tmp/l1l2/novel-atlas-pkg` 打包（1.90 MB）并解压到临时目录，用解压出的新装 `scripts/map_organic.py` 对 fictional 副本跑 `--all`、对还原为 31 区块的凡人副本跑非 `--all`（覆盖 `created_ids` 分支里的函数内相对 import） | 扁平化 `_FlatFinder` 下函数内 `from .regen import ...` 正常解析；新装 skill 两种模式均成功 | 通过。`--all` rc=0（fictional 3 区块并重建页面）；非 `--all` rc=0（成功生成 27 个新补壳区块并执行局部冲突推开，无 ImportError） |

## 7. 决策记录

- 2026-12-25：复述需求并初查代码与真实书数据，建 WIP 方案，进入 grill。原始诉求一句话契约复述：让 L1 和 L2（不再要求 L2 有子地点）都能生成自己的区块面；受影响契约包括 `regions[]` 生成范围与 `layer` 语义、区块与地点避让/重叠审计的实际触发面、`map_organic.py`（含 `--all`）生成结果与 regen 排点预留，可能涉及 `regionLayerIds` 下 L2 节点的显示契约。
- 2026-12-25：grill 第一轮用户答复：
  1. 叶子 L2 视觉样式 → **区块面承载（推荐项）**：与有子 L2 一致，画区块面 + 区域名，不画几何小点；节点坐标保留在 `nodes`，显式 attach 的 stamp 仍画。否掉「区块底衬 + 保留几何小图标」。
  2. 覆盖范围 → 用户要求先解释「完全没有节点坐标的空壳和 virtual 虚拟层」是什么意思再回答，转入第二轮单问澄清。
  3. 不带 `--all` 已有节点坐标 → **允许局部推开冲突节点**（未选推荐项「完全不动已有节点」）：不整图重排，但允许为新区块把冲突的外部节点就近挪开；`--all` 仍整图重排。
  4. 正式数据写回范围 → **只重跑凡人修仙传（推荐项）**：重跑写回书根 `spatial.json`、`atlas/spatial.json`、manifest 并重建 `index.html`（重跑前备份）；蛊真人/fictional 只在临时副本验证。
- 2026-12-25：补充实测 `virtual` 分布：凡人 virtual L1 为「天南」「人界」（均有下辖、子树有节点），三本真实书 `virtual` L2 均为 0 个、「无子地点的 virtual L1/L2」均为 0 个、子树内无节点的 L1/L2 均为 0 个。因此三个覆盖选项在三本现有书上的结果完全一致（所有 L1/L2 都产生区块），差异仅在以后出现「纯 virtual 无节点空壳」或「手删 `nodes` 中坐标」的边缘数据时。已用大白话向用户解释并重新单问。
- 2026-12-25：grill 第二轮（1 问）用户答复：覆盖口径 → **有坐标依据才生成（推荐项）**：去掉 L2 必须有子地点的限制，子树内至少有一个坐标节点（含自身在 `nodes`）的 L1/L2 全部生成区块；完全无坐标节点的空壳不补壳。否掉「非 virtual 缺坐标自动补位」与「所有 L1/L2 无坐标也硬画」。
- 2026-12-25：grill 结束，全部方向性决策已拍板，补全第 4–6 节定稿，进入先写复现测试再编码阶段。实现期补充确认（不改变已拍板方向）：
  1. 非 `--all` 局部推开的触发源限定为「本次新补壳的区块」盖到的外部节点（`only_region_ids=created_ids`），已有区块底形重生成不额外挪节点，保护既有布局与幂等性；复用 `regen._relocate_foreign_overlaps` 加可选参数，不新写第二套环带搜索。
  2. 正式凡人写回按 Q4 原文要求（书根 `spatial.json`、`atlas/spatial.json`、manifest、`index.html` 四处 + 前置 `audit`/`validate` 门禁）走 `map_organic.py --seed 6 --all`（`--all` 内部 `write_spatial` 一次完成三处原子写并重建页面）；非 `--all` 分支保持原有「只写读入的 spatial 文件」契约不动。
  3. 核对前端 `50-map-model.js`：`foot`/`stampWorldSize` 计算在 `regionLayerIds` 清 `mainStamp` 之前，两边 `fp` 本就一致，且非 `all` 策略下 L2 `fp` 为 None，故 `derived.py` 与前端模板零改动。
- 2026-12-25（收尾）：全量 967 测试与所有发布/新装门禁通过，测试结果回写第 6 节，方案转 ACTIVE。实现偏离记录：按 grill 第 3 项授权修复了 `_relocate_foreign_overlaps` 的取整复检与全量禁入避让（否则「局部推开冲突节点」会在兄弟区块间振荡并在凡人中留下「区块覆盖其他分支」新 warning）；修复后该 warning 新增为 0，仅剩 1 条相邻有子 L2（荒岛/奇渊岛，非叶子 L2）0.6% 的轻微底形重叠 warning（刚过 0.5% 阈值，源于收顶点对边交叉透镜无顶点落入时收不动，属审计 warning 级既有提示范畴，未为压它引入新的多边形缩放/求交算法，截图肉眼确认无碍）。未执行 `git push`。
