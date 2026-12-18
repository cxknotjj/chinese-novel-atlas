# 首页、侧栏与各视图的图形参照点美化

| 项 | 内容 |
|---|---|
| 状态 | SUPERSEDED |
| 创建日期 | 2026-12-18 |
| 所属模块 | template |
| 需求来源 | 用户 2026-12-18 对话：首页 hero / 世界入口 / 侧栏底部 + 第二批视图级美化（图谱、节奏、伏笔、地点志/百科、版图） |

## 1. 原始诉求

> 首页 hero 右侧改用素材：现在是三条平涂渐变 SVG 山形，观感像占位图，与地图里的工笔底件质感不搭。atlas-kit 的 terrain_far_02、terrain_ridge_01、terrain_peak_01、water_cloud_01 都是透明水墨件，叠一层远山即可；resource_ui_paper_ornate.webp（1920×1080 纸底）也能做 hero 暗纹。不增加文件体积：已有 webp 已在 FULL_D._assets 里内联进每个页面。
> 首页「世界入口」恢复图标与纹样：90-flatten.css 把 .he-ic 直接设为 display:none，八条入口只剩右侧淡色中文数字「一…八」，每条都缺少视觉参照点。建议把雪碧图图标以细线墨色放回右侧作水印（无底色、无圆角，符合压平约定），悬停时变朱砂。
> 侧栏底部 Star、反馈两个深色块视觉太重，比上面的导航项还抢眼。可以改成细金线描边的小图标按钮，或收成一行两个，重量和卷目 rail 一致。
> 第二批：视图级美化——图谱（节点按类型换形状、朱砂光环、默认只标高度数节点、左下约 300×220 图例默认折叠成按钮、画布叠很淡纸纹或远山底）；节奏页张力曲线（1000 章散点糊成噪点：20 章滑动均值折线 + 原始散点降低透明度 + 爽点/钩子标记 + 悬停十字线）；伏笔台账（每条加 1→总章数章号轴横条，标出埋设、最近提及、回收位置，红色边框并入这条轨）；地点志与百科（地点详情右栏顶部按 level 放通用小插画或朱砂层级印章；百科条目左侧加类型小图标 + 首现章题签）；势力版图（每行加微型分布条或圆点序列表示据点/成员数量，保持发丝线表格风格）。
> 约束：守 README.md 约定（无投影/圆角/填充卡片、只用主题变量、控件对齐先例、模板不写死书名；素材按 level/type 映射保持书无关）。改完运行 sync_skills.py、重建 demo 与真实书页面、全量测试，先立 WIP 方案、用真实渲染截图验收。

## 2. 目标与边界

**目标**

- 首页 hero 以 `FULL_D._assets` 已有的透明水墨件（远山 / 山脊 / 云雾 / 纸底暗纹）替换平涂渐变 SVG，不新增文件体积；素材缺失时逐层跳过。
- 世界入口恢复线稿图标（`.he-ic`）为右侧墨色淡水印，悬停朱砂；无底色、无边框、无圆角。序号退为左侧小签。
- 侧栏底部 Star / 反馈合并成一行两个细金线描边图标钮（桌面）；手机端「反馈」也改为描边样式，不再用金色实心药丸。
- 图谱：保留四类节点形状与色板；悬停/选中加朱砂光环并触发重绘；默认只标度数最高的少量节点；桌面图例默认折叠为「图例」按钮；画布叠极淡纸纹。
- 节奏：20 章滑动均值折线为主，原始散点降透明；爽点菱形标记、钩子章底部刻度带；悬停显示十字线与章节信息。
- 伏笔：每行章号轴 `1 → D.meta.chapters`，标出埋设 / 最近提及 / 回收 / 当前进度，沉默区以斜纹并入轨道。
- 地点志：详情顶部按层级（L1 地形、L2+ 通用建筑件）放小插画 + 朱砂 L 级印章；百科卡片左侧类型线稿图标 + 首现章题签；版图每行据点微型分布条。
- 所有新增样式只用主题变量、直角、无投影/填充卡片；模板不写死任何书名/地名/势力名。
- 改动后 skill 副本同步、demo 与三本真实书重建、全量测试通过。

**非目标**

- 不改地图视图、图鉴（collections）功能、数据抽取/合并/校验流程。
- 不改任何数据文件、素材清单与 webp 素材本身。
- 不为图谱新增交互模式（图例按钮复用已有 `mobile-open` 折叠机制）。
- 不改 `feature(plan).md`（工作区中该文件有用户未提交的编辑，本次不动）。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| hero 右侧是三条渐变 SVG 山形 | `template/viewer.html` `tpl-home` 的 `.hero-art` 内置 `hx-far/hx-mid/hx-near` 路径 | 与地图工笔底件质感不一致，需换成既有透明水墨件 |
| `FULL_D._assets` 已含全部 web 素材 | `scripts/build.py` 注入 `payload_data["_assets"]`；`scripts/novel_atlas/export/web.py` 把 `_assets` 放进 core；`60-map-surface.js` 已按 id 取素材 | 首页/地点志引用已有 `src` 不增加体积；`link` 形态同样从 core 取得 |
| 世界入口 `.he-ic` 被压平隐藏 | `90-flatten.css` `.he-ic { display: none }`；`81-theme-views.css` 仍留有带框底色规则 | 需要新的水印式覆盖（扁平、无框、悬停朱砂） |
| 侧栏底部 Star / 反馈各带金框与投影 | `80-theme-core.css` `.rail-gh/.rail-fb` 双列带边框；`90-flatten.css` hover 填金色；`99-shell-footer.css` 手机端金色实心药丸 | 视觉过重且规则分散在 4 个文件，应收口到 `99-shell-footer.css` 单点 |
| 图谱节点形状已按类型区分 | `10-graph.js` `nodePath()`：org 方块、item 菱形、creature 三角、character 圆；`drawNodeTypeIcon` 已画四类图标 | 「按类型换形状」已存在，本次不重做；补齐朱砂光环与悬停重绘 |
| 默认标签已按度数阈值 | `10-graph.js` `n.d >= 12 || (type==='org' && n.d>=8)`；缩放到 1.45 以上全标 | 改为按度数取 Top N（桌面 18 / 手机 10）+ 选中/悬停必标，避免不同规模书阈值失准 |
| 图例仅手机折叠 | 30-overlays `.legend-toggle{display:none}`；70-analysis `@media(max-width:900px)` 才有 `#legend.mobile-open`；桌面 `#legend` 始终显示 | 桌面也默认收起：按钮全局可见，`#legend:not(.mobile-open){display:none}` |
| 悬停未触发重绘 | `20-graph-interaction.js` pointermove 只改 `hoverId`，`needsDraw/animUntil` 未置位；loop 仅在 settling/选中/相机时 draw | 悬停光环必须同时置 `needsDraw` + 短 `animUntil`，否则不重绘 |
| 节奏散点是 800–1000 个原始折线点 | `80-analysis.js` `svgLine()` 直接连 `CHAPTERS` 的 tension 折线，fill-opacity 0.8 | 加 20 章均值折线、降散点透明、标记爽点/钩子、悬停十字线 |
| 伏笔条只有 plant→payoff/当前 的 span | `renderForeshadow` `widthPct/overPct` 按 `maxC`（当前进度）算；`over` 逻辑实际恒为 0；`90-flatten` opacity .55 | 按 `D.meta.chapters` 建章号轴，加埋设/最近提及/回收/当前进度标记与沉默斜纹 |
| 地点志/百科/版图缺图形锚点 | `tpl-geo-detail` 只有文字；`tpl-wiki-card` 无左侧图标、无首现章；`tpl-power-row` 只有 chips | 加插画 + 层级印章、类型图标 + 章签、据点分布条 |
| 样式去重契约限制 | `tests/test_viewer_css_dedup.py`：无全冗余规则、单一 `:root`、变量有效、关键控件不写死色值 | 新样式只用 `var(--*)`；清理旧规则避免全冗余块 |

待验证假设：`ui_paper_ornate.webp` 以低透明度铺在 hero / 图谱画布是否过重；通过真实截图调整透明度与裁切。

## 4. 方案

1. **共享素材取值**：`00-foundation.js` 增加 `atlasAssetSrc(id)`，从 `FULL_D._assets` 的 `assets + support_assets` 里按 id 取 `src`（缺图返回空串）。hero、geo 插画、graph 纸纹都走它，避免路径/书名硬编码。
2. **首页 hero**：`tpl-home` 的 `.hero-art` 改为空容器；`renderHome` 调 `renderHeroArt` 注入 `ui_paper_ornate`（暗纹）、`terrain_far_02`、`terrain_ridge_01`、`water_cloud_01` 四张 `<img>`；CSS 在 `81-theme-views.css` 定位/透明层叠，`90-flatten.css` 调最终宽度与遮罩。
3. **世界入口**：`90-flatten.css` 覆盖 81 的框式图标：`.he-ic` 回到右侧 36px 墨色水印（`border:0;background:none;color:var(--ink-3);opacity:.34`），hover 朱砂；序号 `:before` 移到左侧小签；同步手机端尺寸。
4. **侧栏底部**：所有 `.rail-links/.rail-gh/.rail-fb` 规则收口到 `99-shell-footer.css`（删除 80-theme-core / 84-theme-responsive / 90-flatten 中的旧定义）；桌面一行两个 28px 细金线图标钮（文字隐藏但保留在 DOM 供测试与读屏）；`rail-fb` 新增雪碧图 `#i-feedback`；手机端保留「反馈」描边按钮。
5. **图谱**：
   - `10-graph.js`：节点光环改 `withAlpha(CSS_VARS.crimson, …)`，选中/悬停共用；选中描边、点击波纹也改朱砂；每帧按度数取 Top N 集合（桌面 18 / 手机 10），标签条件改为 `topN || selT>0.2 || hoverId || view.k>1.45`。
   - `20-graph-interaction.js`：新增 `setGraphHover(id, link)`，hover 变化时置 `needsDraw` 与 `animUntil`。
   - 图例：`30-overlays.css` 将 `.legend-toggle` 改为全局可见细线按钮；`82-theme-stage.css` 增 `#legend:not(.mobile-open){display:none}` 与桌面展开定位；已有 `classList.toggle('mobile-open')` 复用。
   - 画布底：`viewer.html` `#stage` 内加 `.graph-paper`，`90-search-boot.js` 启动时设 `background-image = atlasAssetSrc('ui_paper_ornate')`，CSS 低透明度 + multiply。
6. **节奏**：`80-analysis.js` 新增 `rhythmGeometry()`（SVG 与十字线共用坐标）、`rhythmMean(20)`；`svgLine()` 输出均值折线+淡散点+爽点菱形 path+钩子刻度 path+十字线组；`rhythmLegend()` 追加线例/爽点/钩子图例；`bindRhythmChart()` 绑定 pointermove/leave 显示十字线与 DOM tooltip（`textContent`，不拼 HTML 注入书名）；样式落 `82-theme-stage.css`、`70-analysis.css`。
7. **伏笔**：`tpl-foreshadow-page` 加 `.fs-axis-note` 图例；`renderForeshadow` 用 `totalCh = max(meta.chapters || 0, maxC)` 计算百分比，写 `.span`（埋设→回收/当前）、`.over`（沉默区斜纹）、`.fs-tick.plant/.last/.payoff/.cut` 标记；`70-analysis.css` 统一定义 `.fs-bar` 及标记（删除 `82-theme-stage.css` / `90-flatten.css` 旧覆盖），去掉 opacity 压暗。
8. **地点志/百科/版图**：
   - `tpl-geo-detail` 顶部包 `.geo-detail-head`（文字列 + 右侧 `.geo-art`）；`fillGeoDetail` 调 `geoArtAsset(p)`（L1：虚拟容器 `terrain_far_02`，其余 `terrain_peak_01`；L2+按通名关键词选 `arch_sect_gate_01/arch_cave_01/arch_village_01/arch_city_wall_01/arch_pass_01`，未知用 id 哈希兜底）并附朱砂 `L{n}` 印章；CSS 在 `82-theme-stage.css`。
   - `tpl-wiki-card` 增 `.wk-ic`；`renderWiki` 按类别/类型放线稿图标（人物/势力/器物/妖兽用模板实体图标，地点/设定/境界用雪碧图 `#i-geo/#i-wiki/#i-realms`），名称旁加 `.wk-ch` 首现章签；移除名称内重复的内联图标。
   - `tpl-power-row` 首列增 `.power-meter`（N 据点文本 + 相对 max 的 3px 细条）；`renderPower` 计算 `maxPlaces` 并写入；样式落 `82-theme-stage.css` 与 `70-analysis.css` 主题节。
9. **测试**：新增 `tests/test_ui_visual_polish.py` 锁结构契约（仓库源 + skill 副本 + demo）；更新 README 说明 hero 素材与侧栏样式归属；真实浏览器截图验收（桌面 1440、手机 390、各视图 + hover 态），全量 `unittest discover`、`sync_skills.py --check`、重建 demo 与三本真实书。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| 素材获取 | 统一 `atlasAssetSrc(id)` 读 `FULL_D._assets` | 已有内联数据，零增量体积；link/inline 两形态通吃 | CSS 写死 data URI / 新增请求 |
| hero 画法 | 透明水墨件分层叠放，不用渐变 SVG | 与地图工笔底件同源；素材缺失自动降级 | 继续手绘 SVG 或生成新位图 |
| 图谱节点形状 | 不改 `nodePath`（已四形状） | 已满足；避免 canvas 重绘回归 | 重写形状映射 |
| 桌面图例折叠类名 | 复用 `mobile-open` | 已有 CSS/JS/测试契约都围绕它 | 新增 `.open` 并迁移旧测试 |
| 伏笔章号轴总长 | `D.meta.chapters`（缺省退回当前进度） | 用户明确「1→总章数」；可显示未分析区间 | 只画到当前进度 |
| 地点插画映射 | 层级 + 地名通名关键词 + id 哈希兜底 | 不绑定具体书名/地名，通用素材 | 地图 layout 坐标映射（书特定） |
| 侧栏样式归属 | 全部收进 `99-shell-footer.css` | 消除 4 文件覆盖漂移；符合「收口替换」 | 逐处打补丁式覆盖 |

## 5. 影响范围、风险与回滚

- 影响：`template/00-foundation.js`、`10-graph.js`、`20-graph-interaction.js`、`30-views.js`、`40-wiki-geo.js`、`80-analysis.js`、`90-search-boot.js`、`viewer.html`、`30-overlays.css`、`70-analysis.css`、`81-theme-views.css`、`82-theme-stage.css`、`84-theme-responsive.css`、`90-flatten.css`、`99-shell-footer.css`、`80-theme-core.css`、`README.md`、新测试；以及同步生成的 `skills/novel-atlas/template/*`、重建的 `demo/` 与 `output/凡人修仙传|蛊真人|遮天/index.html`。
- 保持不变：素材清单与 webp、地图渲染、数据文件、validate/build 数据契约、`feature(plan).md`。
- 主要风险：
  - 样式去重门禁把新规则判为全冗余 → 先清理被替换的旧规则，再跑 `test_viewer_css_dedup`。
  - `#legend` 桌面折叠与既有测试断言冲突 → 保留 `#legend` 可滚规则和 `#legend.mobile-open` 42vh 规则，只加隐藏/展开选择器。
  - 节奏图 1000 点 + 十字线性能 → 爽点/钩子合并成单 path；pointermove 只算索引与坐标。
  - hero 素材叠放过重/错位 → 无头截图逐轮调透明度与宽度。
  - 伏笔 455 行每行多 4 个节点 → 仍然很轻；参数化 total 防除零。
- 回滚：单次提交，`git revert` 即可；无数据迁移。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 新增契约 | `python -m unittest tests.test_ui_visual_polish -v` | 断言素材 helper、各视图结构钩子 | 通过（与既有契约合并跑 27 项全过） |
| 既有契约 | `python -m unittest tests.test_ui_visual_polish tests.test_viewer_css_dedup tests.test_readability_consistency tests.test_ui_polish tests.test_mobile_graph_legend tests.test_pager_page_size -v` | 通过 | 通过：Ran 27 tests, OK（CSS 去重生成本次修复一次旧 `.he-ic` 全冗余规则） |
| 全量单测 | `python -m unittest discover -s tests -v` | 通过 | 通过：Ran 831 tests in 116s, OK（首次跑时副本/预检因未同步失败 2 项，`sync_skills.py --prune` 后复跑全绿） |
| 副本一致 | `python scripts/sync_skills.py --prune`、`python scripts/sync_skills.py --check` | 通过 | 通过：OK novel-atlas 指纹 `6e01f281730e` |
| 样例校验 | `python scripts/validate.py --book output/fictional` | 通过 | 通过（结果：通过 · 既有警告 2） |
| 真实渲染 | 系统 Chrome 无头：demo 桌面 1440 / 手机 390，home/graph/rhythm/foreshadow/geo/wiki/power 截图 + hover/展开/十字线交互 | 无报错、无错位、风格一致 | 通过：各视图 `errors: []`；hero 水墨拼贴 / 入口右侧图标水印 hover 变朱砂（rgb(163,53,44)）/ 侧栏细金线图标钮；图谱 hover 前后像素不同、2x 截图见朱砂光环；图例默认隐藏、点击后 380×240 展开；节奏十字线 tooltip 读取「第 554 章 · 谋算艰难生不易 / 张力 0.4 · 平 · 有钩子」；伏笔轴/百科图标章签/地点插画+层级印/版图据点条截图正常 |
| 产物重建 | 重建 `demo/` 与三本真实书 `index.html` 后复跑截图 | 通过 | 通过：demo 571.3 KB（link）、凡人修仙传 3829.7 KB、蛊真人 4195.5 KB、遮天 2434.5 KB；蛊真人因 `batch-217.json` 比上次 merge 新而 atlas 标记陈旧，用 `--allow-stale` 仅重建页面、不改数据（未重跑 merge） |

## 7. 决策记录

- 2026-12-18：用户一次性给出首页/侧栏与第二批视图级美化清单并明确「执行这几项」；按项目流程先立此 WIP 方案。
- 2026-12-18：核查确认图谱节点形状（圆/方/菱/三角）、默认高度数标签、手机图例折叠此前已实现，本次对已实现项只做口径修正（Top N 标签、桌面折叠、朱砂光环）并在方案中如实记录，不重复造轮子。
- 2026-12-18：图例折叠复用已有 `mobile-open` 类名与 `legendToggle`，避免破坏既有测试与 skill 副本结构。
- 2026-12-18：hero / geo 插画 / graph 纸纹统一走 `FULL_D._assets` 已有内联素材，不新增文件。
- 2026-12-18：用户看实际效果后要求回滚侧栏底部 Star / 反馈为新版之前原样（PC + 手机），已由 `design/template/20261218-revert-rail-footer.active.md` 执行；本方案其余条款（hero、入口图标、图谱、节奏、伏笔、地点志/百科/版图）保持生效。
- 2026-12-18：实现偏离记录——① hero 纸底 `ui_paper_ornate` 原尺寸带装饰边框，直接铺会像矩形卡片；改为宽度 220%、右移 60% 放大裁掉边框，只留纸纹暗纹；② 图谱标签原为度数阈值（≥12 / org≥8），改为按度数取 Top 18（手机 10），保证不同规模书都只标少量高度数节点；③ 伏笔未回收行的色带改为只画到最近提及（回收行画到回收章），沉默区用独立斜纹从最近提及画到当前进度，不再叠成实线；④ 清理 81/84/90 中被 flatten 覆盖的旧 `.he-ic` 与侧栏底部规则，避免 CSS 去重契约判为全冗余。
