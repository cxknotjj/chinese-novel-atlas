# 地图画布支持可变宽高（宽画布 + 横向平移）

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-21 |
| 所属模块 | template |
| 需求来源 | 用户：「撑不住那就加宽画布啊。」并在「A 只补点 / B 真扩画布」中选 B |

## 1. 原始诉求

> 为什么有些小说中有的地点，地图上没有显示，比如逆流河，青天，白天，黑天
>
> 为什么有一半的地点没有收录
>
> 撑不住那就加宽画布啊。

《蛊真人》`places.json` 有 522 个地点，`map_layout.nodes` 只有 216 条；逆流河、黑天、太古白天、小青天等没有进 nodes，主图上看不到。解释里说主图密度撑不住、标签避让会丢字，用户要求直接加宽画布来容纳更多地点（选项 B「真扩画布」），而不是只在 100×100 里补点。

## 2. 目标与边界

**目标**

- `map_layout.canvas` 从固定 `[100, 100]` 放开为任意正数 `[W, H]`，默认仍 `[100, 100]`；`bounded` 坐标范围按 `0–W / 0–H` 校验，旧数据渲染与校验结果不变。
- 渲染取景、缩放、编排拖拽、自由画布（`canvasMode: free`）、像素场世界范围、节点夹取、越界判定全部按 canvas 宽高计算，不再写死 100。
- 宽画布下 100% 仍表示「整张 canvas 适配舞台」：`baseKx = rect.width / W`、`baseKy = rect.height / H`；`[100, 100]` 与现状完全一致，`[240, 100]` 时 100% 即全图，放大到 240% 时横向每单位回到今天 100% 的像素密度，可横向拖拽查看。默认进入与「复位」回到全图（100%）。
- 生成侧（`seed` / `regen` / `organic` / `derived` / `audit` / `validate`）按 canvas 宽高排布与校验。
- 产出：《蛊真人》`canvas` 改 `[240, 100]`，522 个地点全部有归属（9 个区域入口由区域面承载、其余 513 个进 nodes；realm 5 个顶层与中土自动补区域壳，逆流河等 L3、缺失 L2/L4 全部补齐），重排、审计、重建页面。
- **主图只展示主要地点**：被收进局部图抽屉的 L4 与嵌套 L3 不在主图显示（`mainHidden`，不配楼、不画符号、不出标签），仍保留 nodes 坐标供局部图分区；显式 `attach` / `attrs.mainStamp: true` 例外。

**非目标**

- 不改双尺度（主图 / 局部图）结构、stamp 策略、标签固定位避让规则。
- 不引入瓦片、服务端或真实地理投影；不改变旧 `[100, 100]` 数据已有输出。
- 不顺手改「地图导出」「标签规则」等无关行为（已完成的小修不在本方案内）。
- 不做横向滚动条 UI；宽画布靠已有拖拽/缩放平移查看。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| canvas 被写死为 `[100, 100]` | `scripts/novel_atlas/map/contracts.py` L10 `CANVAS = (100, 100)`；`audit.py` L251-252 报 error；`validate/places.py` L173 报 error；`tests/test_validate.py` L335 断言拒绝非 `[100,100]` | 要放开画布必须先改契约与两处校验 |
| 渲染适配写死 100 | `template/50-map-model.js` L1930 `baseKx = rect.width / 100, baseKy = rect.height / 100`；L1122/1127/1147-1154 像素场世界范围 0–100；L1585-1586 节点夹取 `2..98 / 3..97`；L1866/1873/1881 越界判定 100；L1957-1968 free 画布并集按 0–100 | 宽画布要贯穿取景、像素场、夹取、越界与 free 画布 |
| 编排与导出写死 100 | `template/70-map-ui.js` L107-111 拖出 0–100 自动切 `canvasMode: free`；导出 L562 用 `map2dLayoutOutside(layout)` | 编排拖出宽画布右边界不应误判为 free |
| 生成脚本写死 0–100 | `seed.py` 网格 `range(2,99,3)`、夹取 1–99；`regen.py` L32 `_clamp` 0–100、L354 treemap `(MARGIN..100-MARGIN)`；`organic.py` L285-289 岛链 `3.5..96.5` 与 blob `0..100`；`derived.py` L782-785 bounded 夹取 `2..98 / 3..97` | 重排与审计同样要按 canvas 计算 |
| 屏幕上的地图已是宽幅 | 1600×1000 窗口实测舞台 1435×640，`fitKx=14.352`、`fitKy=6.398` | 100×100 按舞台宽高非等比拉满；宽画布 [W,100] 适配后横纵比更接近舞台 |
| 蛊真人覆盖缺口 | 522 places / 216 nodes；realm 71 个地点 0 节点；西漠 27 个地点 3 节点；`seed --levels 2` 预览可加 21、`--levels 1,2,3` 可加 94（89 个位置冲突跳过） | 数据层缺口存在，宽画布后可按方案补 |

事实与推断：以上均已读码或实测确认；宽画布下具体宽度、收录范围与 100% 语义待 grill 拍板。

## 4. 方案

1. **契约与校验**
   - `scripts/novel_atlas/map/contracts.py`：`CANVAS` 改为默认值 `(100, 100)`，新增 `canvas_size(ml)` 返回 `(W, H)`（缺省 `[100,100]`），`render_markdown()` 的 `canvas` 行改为「`[W,H]` 两个正数（默认 `[100,100]`）；`bounded` 范围 `0–W / 0–H`」。
   - `map/audit.py`：canvas 校验为两个正数（`20 ≤ W,H ≤ 1000`，防止 0/负/离谱值）；所有坐标范围检查（节点、区域多边形、label_at、路线、地形、政治面、自由 stamp）由 `0–100` 改为 `0–W / 0–H`。
   - `validate/places.py` L173 同步为同一口径。
2. **生成脚本按 canvas 排布**
   - `map/seed.py`：`_clamp_pct` 与网格按 W/H。
   - `map/regen.py`：`_clamp`/`_r` 改为按 x∈[0,W]、y∈[0,H]；`_layout_nodes` 的 L1 treemap 用 `(MARGIN, MARGIN, W-MARGIN, H-MARGIN)`；`_clamp_region_polygons`、`_around_anchor`、`_layout_free_stamps` 同步。
   - `map/organic.py`：岛链 `3.5..W-3.5 / 3.5..H-3.5`、blob 边界 `0..W / 0..H`；L1 缺区域仍由 `_ensure_l1_regions` 自动补壳（realm → `void`）。
   - `map/derived.py`：`bounded` 夹取改为 `2..W-2 / 3..H-3`，与运行时一致。
3. **前端渲染**
   - `template/50-map-model.js`：新增 `atlasCanvasSize()`；`atlas2dRegionWorld` 的基准范围与网格密度按 W/H（100 宽时参数与现状一致）；节点夹取、`map2dExtentOutside` / `map2dContentOutside` / `map2dLayoutOutside`、free 画布并集、`mapFit` 的 `baseKx = rect.width / W`、`baseKy = rect.height / H` 全部按 canvas 计算。
   - `template/70-map-ui.js`：编排拖出边界判定改用 W/H（宽画布内拖到 100 以外不切 `free`，真越界才切）。
   - `mainHidden`：嵌套 L3 与 L4（`level >= 3 && !landmark`）默认都不上主图，显式 `attach` / `attrs.mainStamp` 例外；`stampPolicy: all` 旧行为不变。
4. **蛊真人数据**
   - `atlas/spatial.json` 与书根 `spatial.json`：`canvas` 改 `[240, 100]`；522 个地点全部有归属：9 个有下辖/区域入口的 L1（南疆/北原/中洲/东海/西漠/至尊仙窍/黑天/太古白天/光阴长河）由区域面承载、不单独写 nodes；其余 511 个非 L1 地点 + 无下辖的中土、怜云福地（需自身节点自动补区域壳）= 513 个 nodes（新增节点 `layer` 取 L1 祖先 id、L1/L2/L3 `rank: 2`、L4 `rank: 3`、`label: true`；已有节点保留原 rank/label/marker/stamp）。
   - 跑 `map_organic.py --book output/蛊真人 --seed 7 --all` 重排（L1 自动补 realm/中土区域壳；`seed 7` 下 L1 区块 0 重叠、0 几何 warning）→ audit/validate → 重建 `output/蛊真人/index.html`。
   - Chrome 无头验收：100% 显示整张 240×100 全图（fitKx=rect.width/240、fitKy=rect.height/100）、逆流河/小青天等在主图有标记、黑天/太古白天/至尊仙窍/光阴长河/中土/怜云福地为区域面、放大后可横向拖、L4/嵌套 L3 主图不显示、无控制台报错。
5. **文档、版本与分发**
   - `schema-spatial.md`（契约速查由 `contracts.py` 生成 + canvas 说明）、`web-contract.md`、`map.md` 同步。
   - 新功能升版本（`VERSION` + `CHANGELOG.md` 最新一节）→ `sync_version.py --write/--check` → `sync_skills.py` → 重建 `demo/index.html`。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| 画布契约 | `canvas` 任意 `[W,H]` 正数（默认 `[100,100]`），bounded 按 `0–W / 0–H` | 单一字段表达宽高，旧数据零改动 | 只放开宽度 `[W,100]`（以后纵向扩展再改契约）；新增 `canvasWidth`（两套字段漂移） |
| 100% / 复位语义 | 100% = 整张画布适配舞台（`baseKx=rect.width/W`、`baseKy=rect.height/H`），默认与复位回 100% | 与现状语义一致，旧数据行为不变；`[240,100]` 时 100% 即全图，放大后回到今天密度并可横向拖 | 100% = 每 100 单位一屏（默认进入先缩到 50%，语义变化大）；加基准密度按钮（多一个控件） |
| 本次范围 | 引擎 + 蛊真人数据一起做 | 用户要看到缺失地点上主图，需要数据与渲染同时到位 | 只改引擎（蛊真人仍缺地点）；只重排现有节点（逆流河等仍不显示） |
| 蛊真人规格 | `[240,100]` 全收 522 个地点，realm 顶层自动补区域壳，L4 仍只画小点 | 按现有 216/100×100 密度定宽（522/216≈2.4）；一次把 realm 与 L3/L4 缺口补齐 | `[200,100]` 只补 L2+realm（约 320 节点，L3/L4 仍缺）；`[300,100]`（横向要拖 3 屏） |
| 新增节点默认属性 | `layer` 取 L1 祖先；L1/L2/L3 `rank: 2`、L4 `rank: 3`；`label: true`；不写显式 marker（沿用推断） | 与现有节点口径一致 | 全给 `rank: 1`（图标过大、标签优先级失衡） |
| 抽屉地点是否上主图 | L4 与嵌套 L3 主图隐藏（`mainHidden`），只进局部图抽屉；显式 attach / `attrs.mainStamp` 例外 | 用户 2026-12-22 反馈「被收进抽屉中的地点不需要在大地图中展示」；避免 159 个 L4 点位挤占主图 | 保留 L4 主图小点（旧行为，与抽屉内容重复） |
| 区域入口 L1 是否写 nodes | 9 个有下辖的 L1 只做区域面、不写 nodes；仅无下辖的中土/怜云福地写节点以自动补区域壳 | 与旧数据口径一致（区域入口不重复画点）；避免南疆节点落进青茅山子区块的审计 warning | 11 个 L1 全写 nodes（南疆触发「节点不在所属区块边界内」warning） |

## 5. 影响范围、风险与回滚

- 影响：`scripts/novel_atlas/map/{contracts,audit,seed,regen,organic,derived}.py`、`scripts/novel_atlas/validate/places.py`、`template/50-map-model.js`、`template/70-map-ui.js`、`skills/novel-atlas/` 副本、`skills/novel-atlas/references/{schema-spatial,web-contract,map}.md`、测试、`output/蛊真人` 页面与数据、`demo/index.html`。
- 保持不变：旧 `[100, 100]` 数据行为与渲染输出；双尺度结构；标签避让规则。
- 主要风险：写死 100 的位置遗漏（夹取/越界/像素场/生成脚本各一处口径不一致）→ 用 `[200,100]` 合成数据回归 + 旧数据逐字节/统计对比；`free` 画布与宽画布边界语义混淆 → 单测覆盖 bounded 越界不切 free、真正越界才切 free。
- 回滚：回退代码与数据（`output/蛊真人` 改动前备份在 `.tmp/spatial_before_wide_canvas.json`、`.tmp/atlas_spatial_before_wide_canvas.json`、`.tmp/index_before_wide_canvas.html`）；宽画布数据改回 `[100, 100]` 需重新生成节点坐标。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 单元 / 契约 | `python -m unittest tests.test_map_canvas tests.test_map_two_scale tests.test_validate tests.test_atlas_map tests.test_map_regen tests.test_map_organic tests.test_map_block_drag tests.test_map_interaction tests.test_contract_docs tests.test_pack_skill tests.test_skill_vendor -q` | 宽画布校验通过、旧 `[100,100]` 行为不变、越界/夹取按 W/H、L4/嵌套 L3 主图隐藏 | 通过：195 tests OK（新增 `tests/test_map_canvas.py` 6 项） |
| 真实书回归 | `map_organic.py --book output/蛊真人 --seed 7 --all` → `audit` / `validate` / `build`；Chrome 无头检查 | 522 地点全覆盖；逆流河、小青天等上主图；黑天/太古白天/至尊仙窍/光阴长河/中土/怜云福地为区域面；L4/嵌套 L3 主图不显示；无报错 | 通过：12 区块 / 513 节点，audit 0 错误 4 警告（3 条原有 attach + 1 条区域半径截断，0 几何 warning），validate 通过；无头实测 fit=[5.98, 6.40]（100% 全图）、hiddenL4=true、mainHiddenCount=186、glyphCount=263、抽屉可正常打开、控制台 0 报错；demo 仍为 100×100（fit=[14.35, 6.40]，60 节点）0 报错 |
| 全量测试 | `python -m unittest discover -s tests -q` | 全绿 | 通过：908 tests OK |
| 同步 / 检查 | `sync_skills.py` / `--check`、`sync_version.py --check` | 一致 | 通过：skill 指纹 `869a856da971`；版本 4.22.0；skill 解压体积 3,145,003 B（上限 3,145,728） |

## 7. 决策记录

- 2026-12-21：用户选择 B「真扩画布」（放弃 A「维持 100×100 只补点」）。
- 2026-12-21 grill 第 1 轮（4 问，均按建议拍板）：
  1. 画布契约 → `canvas` 任意 `[W,H]`（放弃只放开宽度、新增独立字段）。
  2. 100% / 复位语义 → 100% = 整张画布适配舞台，默认与复位回 100%（放弃 100% = 每 100 单位一屏、加按钮切换）。
  3. 本次范围 → 引擎 + 蛊真人数据一起做（放弃只改引擎、仅重排现有节点）。
  4. 蛊真人规格 → `[240,100]` 全收 522 个地点，realm 5 个顶层补区域壳，L4 仍只画小点（放弃 `[200,100]` 只补 L2+realm、`[300,100]`）。
- 2026-12-22 用户反馈：被收进抽屉（局部图）的地点不需要在大地图展示 → 主图 `mainHidden` 扩到 L4（原仅嵌套 L3），抽屉仍用全部 nodes 坐标分区；显式 attach / `attrs.mainStamp` 例外保留。
- 2026-12-22 实现偏离（已记入方案）：
  - 9 个有下辖的 L1 入口不写 nodes（由区域面承载），实际 nodes 513 而非 522；522 个地点全部有归属。
  - `generate_region_organic` 放宽到 1–2 个节点的 L1 也能生成底形（中土、怜云福地这类无下辖 L1 需要区域壳）。
  - 蛊真人重排种子用 `7`（原计划 20261221 产生 2 条 L1 区块重叠 warning；seed 7 为 0 几何 warning）。
