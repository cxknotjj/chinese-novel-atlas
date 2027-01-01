# viewer 模块

`template/viewer.js` 只是入口：一个空 IIFE，里面放 `// __VIEWER_MODULES__` 占位。
`scripts/build.py` 会按文件名顺序把本目录的 `*.js` 拼进入口，再内联成单文件页面。

所有模块共享同一个闭包，所以可以按原来单文件的顺序自由引用函数和常量；不要在每个文件里再包一层 IIFE。

CSS 与 JS 同样按职责拆成多个 `*.css`（见下表），`scripts/build.py` 按文件名顺序拼接后内联进页面。文件名数字前缀即优先级，**拼接顺序必须与拆分前逐字节一致**——CSS 顺序敏感（`:root`、跨选择器层叠、`@media` 断点），不要随意调整前缀或把规则挪到别的文件。`sync_skills.py` 会把它们合并成 skill 包里的单个 `viewer.css`（平台两级目录限制），仓库与副本只维护一份拼接逻辑（`load_css_source`）。

## CSS 文件表

| 文件 | 职责 |
| --- | --- |
| `00-reset.css` | 全局重置、`[hidden]`、box-sizing |
| `10-shell-topbar.css` | 侧栏图标、阅读尺顶栏 |
| `20-home.css` | 首页 hero、卡片、入口 |
| `30-overlays.css` | 搜索面板、图例、标签栏 |
| `40-views-loading.css` | 视图骨架、加载态 |
| `50-geo.css` | 网格、地点志/百科基础 |
| `60-map.css` | 地图容器、子栏、抽屉、局部图 |
| `70-analysis.css` | 版图、节奏、境界、伏笔 |
| `80-theme-core.css` | 青简赭墨主题令牌（`:root`）、rail、header、主区 |
| `81-theme-views.css` | 改版层：首页、证据卡、疑点、图谱工具 |
| `82-theme-stage.css` | 改版层：舞台、百科分页、各视图细节 |
| `83-theme-chrome.css` | 改版层：aside、搜索面板、题签、剧透徽章 |
| `84-theme-responsive.css` | 1500px 以下的响应式覆盖（内部完整保留） |
| `90-flatten.css` | 去 AI 味压平：去阴影/圆角/底色、细线化 |
| `95-typography.css` | 12/14/16 字号等级 |
| `96-display-fix.css` | 窄桌面阶段条、宽表、阅读尺、移动标题 |
| `99-shell-footer.css` | 侧栏底部 Star + 反馈按钮 |

## JS 模块表

| 文件 | 职责 |
| --- | --- |
| `00-foundation.js` | 数据装载、`cutoff_ch` 截断、阅读进度条、调色板、实体索引、主题取色 `CSS_VARS` / `withAlpha`、伏笔状态与情绪文字色（`STATUS_META` / `EMOTION_INK`） |
| `05-entity-tags.js` | 系统派生标签机制：`ENTITY_TAG_RULES` 注册表（`text_safety` / `geo_status` 等）与 `buildEntityTagNodes` 按槽位渲染，只读、不落盘 |
| `10-graph.js` | 图谱画布、力导向布局、节点/关系线/相机 |
| `20-graph-interaction.js` | 图谱命中、拖拽、缩放、选中与详情面板 |
| `30-views.js` | 视图切换、总览、疑点索引 |
| `40-wiki-geo.js` | 百科分页与卷题、地点志树、地点详情 |
| `50-map-model.js` | 地图 M1/M2/2D 模型、分层、缩放变换、`drawMap` 调度 |
| `55-map-region-surface.js` | 区块面生成器：把一组子地点的素材外壳生成互斥的区域轮廓（像素场） |
| `60-map-surface.js` | 纸底、海陆水洗、地形、山脊、建筑/植被 stamp |
| `65-map-overlays.js` | 路线、图标、地名、题签、印章、免责声明 |
| `68-map-scene.js` | `drawMap2d` 场景合成、标签避让、悬停提示 |
| `70-map-ui.js` | 地图交互、图层/切片选择、编排器、拖拽与保存 |
| `72-map-detail.js` | 局部图抽屉：`buildDetailModel` / `drawDetailMap`、下钻与返回、主图定位（双尺度的第二尺度） |
| `80-analysis.js` | 势力版图、章节节奏、境界表、伏笔 |
| `90-search-boot.js` | 全书搜索、启动参数、动画循环初始化 |
| `85-collections.feature.js` | 可选功能：顶层「图鉴」视图（仅书声明 `collections.json` 时由 build 注入） |
| `bgimage.feature.css` | 可选功能：整页淡水墨背景（仅 `build.py --bg-image <图片>` 时注入，图由使用者提供，默认关闭） |

## 修改约定

1. 新逻辑先判断归哪个职责；不要把地图代码塞回 `00-foundation.js`。
2. 新增模块用两位数字前缀保证拼装顺序，文件名保持小写短横线。
3. 模块内不写 `(function () { ... })();`，入口已经提供闭包。
4. 可选功能用 `*.feature.js` / `*.feature.css` / `*.feature.html` 平铺在 `template/`：基础加载器会跳过它们，`build.py` 只在数据里有对应切片（如 `collections`）或显式启用构建参数（如 `--bg-image` 注入 `bgimage.feature.css`）时注入；未启用时页面输出与改动前逐字节一致。skill 包限制两级目录，不能把功能文件放进子目录。
5. 系统派生标签只往 `05-entity-tags.js` 的 `ENTITY_TAG_RULES` 加一条规则（`id / slot / cls / match(item, ctx)`，可选 `title` / `inner`），由 `buildEntityTagNodes` 按槽位全量重算，不新增渲染分支；标签只读、不落盘、不绑跳转。模板级平铺静态资产（如 `entity-tag-bio.svg`）用 `__ASSET__:template/<文件名>` 引用，构建时 single 内联、assets / link 拷到 `<out>/assets/template/`。
6. 改完跑：

```powershell
node --check template/viewer.js
python scripts/build.py --book output/fictional --out build-check --skip-validate
python -m unittest discover -s tests
```

`node --check template/viewer.js` 只检查空入口；真正产物要用浏览器验收，或从构建出的页面抽出 script 再 `node --check`。

**最小验收**：构建后打开 `index.html?view=home` 与 `?view=map`，控制台必须没有 `ReferenceError` / `TypeError`。模块合并漏声明过一次 `ATLAS_STAMP_BY_ID`，页面只剩顶栏，构建却完全成功。

## 多书复用约定

模板面向任意一本小说，**不得写死某一本书的书名、人名、地名、势力名、境界名**。所有内容一律从 `D.meta`、`D.entities`、`D.places` 等数据字段读取；模板里只允许出现“总览 / 图谱 / 百科 / 地点志 / 地图 / 版图 / 节奏 / 境界 / 伏笔 / 疑点”这类通用界面文案（含「图鉴」）。

卷目印章是数据驱动的：`00-foundation.js` 取 `D.meta.title` 的第一个有效字符填入 `#railSeal`，换书后自动变化；不要把手写汉字写进 `.rail-seal span`。

首页入口数量与副标题由 `30-views.js` 的 `renderHome` 按 `entries` 数组生成（`N 个视图，共用同一份世界档案`），增删入口时不要改模板里的写死文案。

各内页卷题是真实 `<h2 class="view-title">`：静态页写在 `viewer.html` 对应模板首行，百科在 `renderWiki` 里追加；固定界面文案（百科 / 地点志 / 版图 / 节奏 / 境界 / 伏笔 / 疑点）可以写死，书名、地名等内容一律来自数据。

图标与装饰同样是模板自带的、书无关的：

- `viewer.html` 顶部有一张内联 SVG 雪碧图（`<symbol id="i-*">`），卷目、指标卡、首页入口都用 `<use href="#i-*">` 引用；**不要引用外部图标文件、图标字体或 CDN**。
- 首页入口的图标由 `30-views.js` 按 `data-home-view` 的视图 id 写入 `href`（`#i-` + 视图 id），新增视图时在雪碧图里补一个同名 symbol 即可。
- 首页 hero 的水墨拼贴、地点详情小插画与图谱画布纸纹，都由 `00-foundation.js` 的 `atlasAssetSrc(id)` 从构建注入的 `FULL_D._assets` 取通用素材（`terrain_far_02` / `terrain_ridge_01` / `water_cloud_01` / `ui_paper_ornate` / `arch_*` 等）；素材按 level/类型/地名通名映射，不绑定具体书名，缺图时逐层降级（hero 留纸面、地点详情只留地理类型印）。
- 阅读尺的朱线进度由 `00-foundation.js` 把已读比例写进 `--rp`，样式只读这个变量，不要改回 `accent-color` 默认轨道。

## 界面风格约定（改前端前必读）

本目录的视觉是「青简赭墨」纸面风格：左侧墨色卷目，正文米黄纸面，朱砂作强调色，装饰压平为细线与留白。**改任何控件前先读 `viewer.css` 并确认当前生效样式**，否则新控件很容易像外来的。

### 1. `viewer.css` 样式唯一定义，改这里即生效

文件按注释标题分成若干语义区（主题令牌 → 基础 → 通用组件 → 各视图 → 浮层 → 响应式），**同一选择器的样式收敛到一处**，不再靠「末尾追加同名规则覆盖」。`:root` 只有一处（主题令牌单点真相）；被后续完全覆盖的冗余声明与整块已清除。

历史上这里叠了五层覆盖，同一控件散落多处：分页按钮和「每页条数」下拉曾因此风格不一（按钮是透明底 + 下划线文字，下拉却留着基础区的白底实框），排序下拉 `.ch-sort` 后来才统一。这类坑已随去重消除，由 `tests/test_viewer_css_dedup.py` 守住。

**做法**：找到控件选择器后直接改它那一处定义即可，不必 grep 全部出现位置。两种例外仍需留意：
- `!important` 的压平规则（如 `.rail, header, #searchPanel { box-shadow: none !important }`）会压过普通声明，改普通声明前先看有没有对应的 `!important`；
- 少数「属性交错」的选择器在多个 media 上下文各定义不同属性（如基础态与 `@media` 覆盖），改哪档就在哪档改。

常驻契约只锁结构不变量（无冗余覆盖、单一 `:root`、变量引用有效、关键控件不写死色值）；视觉等价由浏览器逐像素 + 计算样式双门禁验收（见 `design/template/20261217-viewer-css-dedup.active.md`），改样式后仍应从构建出的页面肉眼确认。

### 2. 只用主题变量，不写死颜色/字体

改版区开头的 `:root` 是配色与字体单点真相（基础区 `:root` 的旧值全部被它覆盖）：

- 纸面 `--paper` / `--paper-2` / `--paper-3`，墨色 `--ink` / `--ink-2` / `--ink-3`，线条 `--line` / `--line-2`。
- 强调色 `--crimson`（朱砂）、`--crimson-deep`、`--indigo`、`--gold`（线条与装饰）；赭色文字单独用 `--gold-ink`（警示、批注文字）；状态色 `--ok` / `--danger`。
- 字体 `--serif`（宋体系，标题与数值）、`--kai`（楷体）、`--sans`（黑体，正文与画布）。

新样式用 `var(--...)`，不要写 `#fff`、`#333` 之类的字面值——否则主题换色时控件会掉队。次要文字用 `--ink-3`（`#6C6351`，在三档纸面上均 ≥ 4.5:1）而非 `--ink-2`，强调只在当前项/悬停上用 `--crimson`。`--gold` 只做线条与装饰，任何文字都用 `--gold-ink`（`#7A5A2E`），不要直接把 `--gold` 当文字色。

- **画布与内联取色**：图谱、地图提示、张力曲线等 JS 里需要具体色值的场景，统一从 `00-foundation.js` 的 `CSS_VARS`（启动时读一次 `getComputedStyle`）与 `withAlpha()` 取纸色/墨色/朱砂/字体栈；SVG 属性可直接写 `var(--ink-3)`。不要再把 `rgba(250,249,245,…)`、`#FAF9F5`、`#2B2A26` 等旧版纸色写回画布或内联样式。
- **状态与情绪文字色**：伏笔状态文字用 `STATUS_META` 的 `color` / `bg`（成对保证 ≥ 4.5:1）；情绪文字用 `EMOTION_INK`；`EMOTION_COLOR` 只给散点、圆点、色例用，不要拿它当文字色。

### 3. 控件风格要对齐同类先例

新增同类控件时，先找页面上最相近的控件，照抄它的最终样式：

- **分页条**（`.pager`）：透明底、无实框、直角；普通按钮字色 `--ink-3`、14px，悬停变朱砂下划线，当前项是朱砂文字 + 2px 内下划线；每页条数下拉 `select.pager-size` 是同款下划线文字（底部细线、14px、`--ink-3`）。
- **标题行排序/筛选下拉**（`.ch-sort`）：已与分页下拉统一为透明底 + 底部细线 + 直角 + 14px + `--ink-3`，不要再改回纸面底 + 细边框。
- **标签/徽章**：`.chip` 是透明底 + `1px solid var(--line-2)` 直角细线；情绪/状态徽章（`.ch-badge` / `.fs-badge` / `.anomaly-sev`）是透明底 + `1px currentColor` 描边，状态色只留在字与线上。不要用基础区的圆角胶囊或任何填充底色。**受控例外 · 重要牌匾风格族**（独立资产 `template/entity-tag-bio.svg`，`.ent-tag-bio`，样式在 `83-theme-chrome.css`）：**强调级**仅用于 `important === true` 的实体牌匾（`has_bio`，按实体类型显示「重要人物 / 重要势力 / 重要器物 / 重要妖兽」），采用海棠委角牌匾轮廓、朱砂渐变印面（带印面颗粒与底部压暗）、米金内纹（直线 + 四角回纹折钩）、米金宋体浮雕印文，纯 SVG/CSS 无位图；**辅助级**其余派生徽标沿用同族的米金细线与宋体语言，但降级为透明底细线，不铺实底、不做回纹。该实底牌匾样式仅此一处，与「画布工具条选中态是朱砂底纸字」同属受控例外。
- **按钮选中态**：筛选/分类（`.power-filter.on`、`.wiki-tab.on` 等）是朱砂文字 + 2px 下划线；画布工具条（`#graphTools button.on`、`#map .map-mode button.on`）是朱砂底纸字。不要用基础区的纯黑底。
- **卡片与列表**：正文里不要再造带底色、圆角或投影的卡片；疑点卡片、版图附加卡、地点志组织卡（`.anomaly-card` / `.power-extra-card` / `.geo-org-card`）都是透明底 + 1px 发丝线行，表格只留横线，指标条只留上下两条线。
- **折叠明细**：版图每行据点清单（`.power-places-fold`）与附注卡（`.power-extra-card`）都用原生 `<details>` 默认收起，摘要前用朱砂 `＋` / 展开后 `－` 小记，不写 `open` 默认展开；需要铺开的明细列表先折叠，避免长表把页面拉成清单墙。实体面板的「境界轨迹 / 关系 / 相关伏笔 / 生平」四区（`.ent-fold`，样式集中在 `83-theme-chrome.css`）沿用同一套朱砂 `＋` / `－` 与细线，但**仅超阈值才默认折叠**（`20-graph-interaction.js` 的 `ENT_FOLD_LIMITS`：境界轨迹 > 5 条、关系 > 8 条、相关伏笔 > 5 条、生平 > 5 条），每次重新选中实体按阈值重算开合，不保存跨人物状态；空数据区整块移除。生平由可选模块 `86-entitybriefs.feature.js` 动态生成，按同一张阈值表设置开合与「· N 条」计数。
- **卷名题签**：每个内页题名是真实 `<h2 class="view-title">…</h2>`（静态页写在 `viewer.html` 模板里，动态页由渲染函数追加），样式由 `.view h2.view-title` 统一（朱砂竖线 + 宋体大字）；不要再用 `#xxx::before { content: "…" }` 画假标题。分区 `h2` 前仍有朱砂菱形小记，卷题通过 `.view h2.view-title:before { content: none }` 取消。
- **浮层**：`#searchPanel` / `#graphTools` / `#legend` 为 `--paper-2` 底 + 1px 细线、无投影；`#legend` 默认收起为左下角「图例」细线按钮，展开后限高 44vh 并可纵向滚动（手机展开 42vh），真实书 50+ 势力分组要能滚到底，不要改回裁切；展开态复用 `mobile-open` 类名。
- **图例圆点**：地图图例的「层外关联地点」用 `.dot.out` + `var(--ink-3)`，图谱无连线角色说明用 `.legend-isolated`；不要在模板里写 `style="background:#…"`。

同一个视觉区域里（如一条分页条）的所有控件必须同风格；如果拿不准，宁可做成「透明底 + 细下划线 + 灰字」的低调样式，也不要白底凸起。

### 4. 验收：构建后看真实页面

- `node --check template/viewer.js` 只检查空入口，发现不了样式问题；改样式的验收是**打开构建出的 `index.html` 肉眼确认**：新控件所在视图、悬停态、选中态、窄屏（桌面 1440 与手机 390）都要看一遍，控制台不能有报错。
- 改颜色/令牌/结构时跑 `python -m unittest discover -s tests`；相关守卫：`tests.test_readability_consistency`（令牌对比度与题名/图例/压平结构）、`tests.test_ui_polish`、`tests.test_mobile_graph_legend`、`tests.test_pager_page_size`。
- 双副本检查：`template/` 是源，`skills/novel-atlas/template/` 由 `scripts/sync_skills.py` 生成，**不要手改副本**；改完源必须跑同步，`test_skill_vendor` 会拦住漂移。
- 涉及共用组件（如 `pagerEl`）时，所有调用点的视图都要过一遍：一个组件改动会同时影响百科、战力、节奏、境界、伏笔等多处。
