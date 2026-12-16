# viewer 模块

`template/viewer.js` 只是入口：一个空 IIFE，里面放 `// __VIEWER_MODULES__` 占位。
`scripts/build.py` 会按文件名顺序把本目录的 `*.js` 拼进入口，再内联成单文件页面。

所有模块共享同一个闭包，所以可以按原来单文件的顺序自由引用函数和常量；不要在每个文件里再包一层 IIFE。

## 模块表

| 文件 | 职责 |
| --- | --- |
| `00-foundation.js` | 数据装载、`cutoff_ch` 截断、阅读进度条、调色板、实体索引 |
| `10-graph.js` | 图谱画布、力导向布局、节点/关系线/相机 |
| `20-graph-interaction.js` | 图谱命中、拖拽、缩放、选中与详情面板 |
| `30-views.js` | 视图切换、总览、疑点索引 |
| `40-wiki-geo.js` | 百科分页、地点志树、地点详情 |
| `50-map-model.js` | 地图 M1/M2/2D 模型、分层、缩放变换、`drawMap` 调度 |
| `60-map-surface.js` | 纸底、海陆水洗、地形、山脊、建筑/植被 stamp |
| `65-map-overlays.js` | 路线、图标、地名、题签、印章、免责声明 |
| `68-map-scene.js` | `drawMap2d` 场景合成、标签避让、悬停提示 |
| `70-map-ui.js` | 地图交互、图层/切片选择、编排器、拖拽与保存 |
| `72-map-detail.js` | 局部图抽屉：`buildDetailModel` / `drawDetailMap`、下钻与返回、主图定位（双尺度的第二尺度） |
| `80-analysis.js` | 势力版图、章节节奏、境界表、伏笔 |
| `90-search-boot.js` | 全书搜索、启动参数、动画循环初始化 |

## 修改约定

1. 新逻辑先判断归哪个职责；不要把地图代码塞回 `00-foundation.js`。
2. 新增模块用两位数字前缀保证拼装顺序，文件名保持小写短横线。
3. 模块内不写 `(function () { ... })();`，入口已经提供闭包。
4. 改完跑：

```powershell
node --check template/viewer.js
python scripts/build.py --book output/fictional --out build-check --skip-validate
python -m unittest discover -s tests
```

`node --check template/viewer.js` 只检查空入口；真正产物要用浏览器验收，或从构建出的页面抽出 script 再 `node --check`。

**最小验收**：构建后打开 `index.html?view=home` 与 `?view=map`，控制台必须没有 `ReferenceError` / `TypeError`。模块合并漏声明过一次 `ATLAS_STAMP_BY_ID`，页面只剩顶栏，构建却完全成功。

## 多书复用约定

模板面向任意一本小说，**不得写死某一本书的书名、人名、地名、势力名、境界名**。所有内容一律从 `D.meta`、`D.entities`、`D.places` 等数据字段读取；模板里只允许出现“总览 / 图谱 / 百科 / 地点志 / 地图 / 版图 / 节奏 / 境界 / 伏笔”这类通用界面文案。

卷目印章是数据驱动的：`00-foundation.js` 取 `D.meta.title` 的第一个有效字符填入 `#railSeal`，换书后自动变化；不要把手写汉字写进 `.rail-seal span`。

图标与装饰同样是模板自带的、书无关的：

- `viewer.html` 顶部有一张内联 SVG 雪碧图（`<symbol id="i-*">`），卷目、指标卡、首页入口都用 `<use href="#i-*">` 引用；**不要引用外部图标文件、图标字体或 CDN**。
- 首页入口的图标由 `30-views.js` 按 `data-home-view` 的视图 id 写入 `href`（`#i-` + 视图 id），新增视图时在雪碧图里补一个同名 symbol 即可。
- 卷首的水墨远山是 `tpl-home` 里的一段通用山水 SVG，纸纹颗粒是 `viewer.css` 里的 data URI 噪点；两者都不含书名、地名、势力名，也不依赖 `assets/` 下的单书素材。
- 阅读尺的朱线进度由 `00-foundation.js` 把已读比例写进 `--rp`，样式只读这个变量，不要改回 `accent-color` 默认轨道。

## 界面风格约定（改前端前必读）

本目录的视觉是「青简赭墨」纸面风格：左侧墨色卷目，正文米黄纸面，朱砂作强调色。**改任何控件前先读 `viewer.css` 并确认风格**，否则新控件很容易像外来的。

### 1. `viewer.css` 每个选择器只有一份定义，改样式只需改一处

历史上这里有技术债：多次视觉改版用「文件末尾追加同名规则覆盖」而非删旧重写，同一个选择器散落多处，只改一处会漏改（分页按钮和「每页条数」下拉曾因此风格不一）。**2026-12-16 已重构消除**（bug.md #78）：每个「选择器 × media 上下文」现在只有一条规则，改样式直接找到那一条改即可。

**防回归**：`tests/test_viewer_css_dedup.py` 锁定两条不变量——无重复定义、相对 git HEAD 逐属性层叠等价。若有人复制粘贴出第二处定义，测试会失败。新增或修改样式后跑 `python -m unittest tests.test_viewer_css_dedup -q`；若确需重置视觉基线，要显式更新 git HEAD 里的 CSS，并在提交说明里写清楚。

**写法约定**：不要再用「在文件末尾追加同名规则覆盖」的方式改样式——那会重新引入本条技术债。直接修改选择器现有的那一份定义。

### 2. 只用主题变量，不写死颜色/字体

文件开头的 `:root` 是配色与字体单点真相：

- 纸面 `--paper` / `--paper-2` / `--paper-3`，墨色 `--ink` / `--ink-2` / `--ink-3`，线条 `--line` / `--line-2`。
- 强调色 `--crimson`（朱砂）、`--indigo`、`--gold`；状态色 `--ok` / `--danger`。
- 字体 `--serif`（宋体系，标题与数值）、`--kai`（楷体）、`--sans`（黑体，正文）。

新样式用 `var(--...)`，不要写 `#fff`、`#333` 之类的字面值——否则主题换色时控件会掉队。次要文字用 `--ink-3` 而非 `--ink-2`，强调只在当前项/悬停上用 `--crimson`。

### 3. 控件风格要对齐同类先例

新增同类控件时，先找页面上最相近的控件，照抄它的处理：

- **分页条**（`.pager`）：透明底、无实框、当前项用下划线 + 朱砂，字色 `--ink-3`、字号 14px；下拉、页码按钮都要同一套。
- **标题行排序/筛选下拉**（如 `.ch-sort`）：因为单独放在标题行，可用纸面底 + 细边框，与标题的 `.h2 .n` 次级文字协调；但它和分页条里的控件是两种位置，不要互相套用。
- **胶囊/标签**（`.chip`）：1px 直角、半透明纸色底；不要用圆角 20px 的旧样式。
- **按钮选中态**（`button.on`）：墨底纸字或朱砂下划线。

同一个视觉区域里（如一条分页条）的所有控件必须同风格；如果拿不准，宁可做成「透明底 + 细下划线 + 灰字」的低调样式，也不要白底凸起。

### 4. 验收：构建后看真实页面

- `node --check template/viewer.js` 只检查空入口，发现不了样式问题；改样式的验收是**打开构建出的 `index.html` 肉眼确认**：新控件所在视图、悬停态、选中态、窄屏都要看一遍。
- 双副本检查：`template/` 是源，`skills/novel-atlas/template/` 由 `scripts/sync_skills.py` 生成，**不要手改副本**；改完源必须跑同步，`test_skill_vendor` 会拦住漂移。
- 涉及共用组件（如 `pagerEl`）时，所有调用点的视图都要过一遍：一个组件改动会同时影响百科、战力、节奏、境界、伏笔等多处。

