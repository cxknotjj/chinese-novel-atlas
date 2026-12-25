# 为地图增加全屏模式（手机与桌面可用，双指缩放与详情抽屉在全屏内闭环）

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-25 |
| 所属模块 | template |
| 需求来源 | 用户原话（附手机浏览器截图） |

## 1. 原始诉求

> 这么看地图太不方便了，搞一个全屏模式，能够用手机全屏查看地图

补充背景与截图观察（已知事实）：

- 用户截图是在手机浏览器打开 `index.html` 的「地图」页，当前缩放已手动调到 `144%`（说明 100% 字小不够看，用户想看放大的地图细节）。
- 截图纵向从上到下依次被占据：手机浏览器自身顶栏（`< index.html` 标题、分享、`...`）约 120px → 墨色卷目导航（地点志/地图/版图…反馈）约 55px → 书名 + 搜索框约 80px → 章节滑块（-10 … 第800/800章）约 50px → 地图模式栏（示意2D/证据方位/拓扑/全部·M3）约 50px → 图层与编排栏（势力范围/编排/保存/导出/重置）约 45px → 虚线说明条（地图 M3 · 示意布局…）约 60px → 缩放导出条（＋ － 复位 144% PNG SVG）约 45px，合计约 500px 以上非地图区域；地图纸框只剩屏幕中间约 300px 高的一条，屏幕底部还有大片空白。

## 2. 目标与边界

**目标**

- 提供明显的地图「全屏」入口：点击后隐藏网页自身的卷目导航、书名搜索、章节滑块、说明与底部提示等非地图 UI，让地图舞台铺满视口；同时（按 grill 拍板策略）尝试浏览器原生 Fullscreen API 隐藏手机浏览器顶部地址栏/标题栏，不支持原生全屏时自动降级为页面内固定全屏且不报错。
- 全屏模式下可直接退出（明显的「退出全屏」按钮、桌面 `Esc`、系统返回退出原生全屏时同步退出 CSS 全屏），退出后恢复原页面布局与滚动位置；切换到非地图视图时自动退出全屏。
- 全屏下保留可用的查看交互：双指捏合缩放与单指平移（沿用 4.33.0 的 `mapBindCanvas` 手势与 `mapPinchStep`）、`＋ / － / 复位 / 百分比` 缩放控件、势力范围开关、可展开的「图层」浮层（模式切换 + 层级下拉）；轻点节点/势力打开详情或势力档案仍在全屏内闭环（不跳出全屏）。
- 进入全屏保持当前缩放倍率（相对 100% 全图 fit 的 z 值）与画面中心世界坐标（用户截图 144% 进去仍是 144%、看的是同一中心），只把可视区域扩到全屏；点「复位」回全屏 100% 等比全图居中。退出全屏同样保留缩放与中心回到普通视图。
- 全屏下示意 2D 一律 `kx = ky` 严格等比不变形；与 4.33.0 的紧凑舞台固定高度逻辑协调好，全屏时舞台高度必须撑满全屏容器而非被 `mapSyncCompactStageHeight` 写死成约 244px。
- 不绑定具体书名/地名/势力名；不改动 `spatial.json` 数据契约与落盘字段。

**非目标**

- 不做 `screen.orientation.lock()` 强制横屏锁定（浏览器兼容性差且打断用户持机方向）；只保证用户主动旋转手机横屏时全屏地图自适应铺满。
- 不改非全屏（普通模式）下桌面与手机已有的取景比例、舞台高度与工具栏布局。
- 不做双指旋转地图、不做惯性惯性滚动物理引擎改动。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| 手机地图上方堆叠 6 层页面 UI，地图只剩中间一小条 | `template/viewer.html:65-138`（`.rail`、`header`、`#readerBar`、`main > #map`）；`tpl-map-page`（`viewer.html:650-718`）含 `.map-toolbar`、`#mapInspector`、`.map-subbar`（`#mapNote` + `#mapZoom`）、`#mapStage`、`#mapTray`、`#mapFooter` | 全屏要遮掉的主要是 `body` 直属 `.rail`/`header`/`#readerBar` 与 `.map-wrap` 内的说明/footer；地图自己的工具项可在全屏内按需保留为浮层 |
| 地图详情抽屉在地图舞台内部，闭环不依赖外部 `#panel` | `viewer.html:694-712`：`#mapDrawer` 在 `#mapStage` 内；`72-map-detail.js:221-254`：`openMapNode`/`openMapDetail` 在 `map2d` 下打开 `#mapDrawer` 并主动 `closePanel()` | 若让 `#map`（或 `#mapStage`）全屏显示，局部图/地点详情抽屉天然跟随在全屏内，关掉抽屉即回到全屏地图 |
| `renderMap()` 会整体替换 `.map-wrap` 子节点 | `70-map-ui.js:516` `wrap.replaceChildren(cloneTpl('tpl-map-page'))`；模式切换、层切换、编排切换、导出后都会调 `renderMap()`；末尾调 `mapResize(false)`（`70-map-ui.js:752`） | 全屏状态不能只靠一次性 DOM 搬动或挂在 `.map-wrap` 里的临时节点维持；应有闭包级 `mapFsOn` 状态，按钮写在静态 `tpl-map-page` 模板内，每次 `renderMap()` 末尾同步全屏 class 与按钮文案/状态 |
| 4.33.0 紧凑舞台高度同步会把舞台高写死，阻碍全屏撑满 | `50-map-model.js:1774-1787` `mapSyncCompactStageHeight` 在 `mapCompactStage()` 为真时写入 `mapCompactStageHeight(...)`（390 视口全画布约 `244.25px`）；`mapFit` 在 `mapModel.map2d && mapCompactStage()` 时走 `map2dCompactFit`（`kx=ky`） | 全屏开启时 `mapSyncCompactStageHeight` 必须清空内联 `style.height`（并配合全屏 CSS 让 `.map-stage` `flex:1` 占满剩余高度）；全屏 `mapFit` 对 `map2d` 始终走 `map2dCompactFit` 保证 `kx=ky` 不被拉成竖面条 |
| `mapResize(preserveView)` 已具备保留视野中心与缩放倍率的能力 | `70-map-ui.js` `mapResize`：`old` 分支按旧中心世界坐标 `(wx,wy)` 与倍率 `z = old.kx/old.fitKx` 重算 `x/y`，在 `mapCompactStage()` 下强制 `kx=ky=fitKx*z` | 全屏下复用同一「保持 `kx=ky` 单一倍率」逻辑（条件扩为 `mapCompactStage() || mapFsOn`），即可支持「进入全屏保持当前缩放与中心位置」 |
| 现有页面 z-index 与 Esc 约定 | `.rail` z-index 12、`#searchPanel` 20、`#viewLoading` 60；`aside`（`#panel`）`position:absolute; z-index:9`；`72-map-detail.js:555` 的 `keydown` 只在 `mapDetailOpen()` 为真时接管 `Escape` 关抽屉并 `preventDefault()` | 全屏 `#map` 设中间档 z-index（如 40，低于 `#viewLoading` 60）；Esc 监听需先检查 `mapDetailOpen()`，抽屉开着时让抽屉先关、不退出全屏，抽屉已关时再按 Esc 才退出全屏 |
| 浏览器原生 Fullscreen API 兼容性差异 | 全仓目前无 `requestFullscreen` 代码；iOS Safari/部分套壳浏览器不支持普通 div 的 Fullscreen API | 必须特性检测 `document.documentElement.requestFullscreen || webkitRequestFullscreen`，用 Promise `.catch` 或 try/catch 静默降级到 CSS `position:fixed; inset:0` 全屏，绝不让异常打断交互 |

事实与推断：用户截图浏览器具体内核未知（外观接近国产安卓手机浏览器），其原生 Fullscreen API 是否隐藏顶部 `< index.html` 标题栏需在真实环境验证；方案采用「CSS 全屏必定生效 + 原生全屏尽力而为 + `fullscreenchange` 双向同步」保证两种情形体验都自洽。

## 4. 方案

经 grill 第 1 轮用户确认的三项核心口径：

1. **初始视野**：保持当前缩放倍率（相对全图 fit 的 z）与中心世界坐标，进入全屏只扩大可视区域；不强制缩回 100%，用户点「复位」随时回全图。
2. **全屏控件**：精简悬浮浮条 + 可展开图层浮层。顶部浮条包含「退出」（退出全屏）、缩放组（＋/－/复位/百分比，复用 `.map-zoom` 类与 `data-zoom` 绑定）、势力范围开关、「图层」按钮；「图层」点开浮出小面板含模式切换（示意 2D / 证据方位 / 拓扑）与层级下拉。隐藏原 `.map-toolbar`、`.map-subbar`（含长说明 `#mapNote` 与普通缩放条）、`#mapInspector`、`#mapTray`、`#mapFooter`（含编排入口）。
3. **原生系统全屏 + CSS 兜底**：进入时立即应用 CSS 页面内全屏（必定铺满网页可视区），同时尽力对 `document.documentElement` 调用 `requestFullscreen`（或 `webkitRequestFullscreen`）以隐藏手机浏览器顶部标题栏/地址栏；不支持或 Promise 拒绝时静默保留 CSS 全屏。退出按钮、桌面 Esc、手机系统返回（原生全屏返回触发 `fullscreenchange`；非原生全屏下用 `history.pushState` + `popstate` 消费拦截，不让用户一滑返回就离开页面）都能正确退出并恢复布局。

### 4.1 状态与取景协同（`template/50-map-model.js`）

- 地图状态区（`mapEditMode` 附近）声明 `let mapFsOn = false;`（与 `mapEditMode` 同级，避免跨文件 `let` TDZ；全屏控制函数放 `70-map-ui.js` 操作它）。`mapFsOn` 为内存视图状态，不进 `MAP_LAYOUT`、快照与导出。
- `mapSyncCompactStageHeight(stage)`：条件改为 `if (mapFsOn || !mapCompactStage())` —— 全屏时与正常非紧凑时一样**清空 `stage.style.height`**，让全屏 CSS 的高度接管。
- `mapFit()`：2D 分支条件改为 `if (mapModel.map2d && (mapCompactStage() || mapFsOn))` —— 全屏下（包括桌面大屏全屏）2D 一律 `kx=ky` 等比适配全屏舞台，绝不按 `kx≠ky` 拉伸；m2 / 拓扑原分支本身已是 `kx=ky` 不变。`map2dCompactFit` 增加 `topInset`：仅当 `mapFsOn && fullCanvas`（全屏 100% 全画布）时取 `48`，可用高 `availH = max(40, stageH - topInset)` 计算 `k`，`y = topInset + availH/2 - (y0+bh/2)*k`（`x` 仍按 `stageW/2` 居中），使全图位于顶部浮条下方不被压字；非全屏 `topInset = 0` 与原公式逐字等价。
- `syncMapZoomLabel()`：由只写 `document.getElementById('mapZoomValue')` 改为同时写所有 `.map-zoom-value`（`document.querySelectorAll('.map-zoom-value')`，无则回退 `#mapZoomValue` 逻辑自然覆盖），使普通缩放条与全屏浮条内的百分比按钮同步刷新。

### 4.2 模板结构（`template/viewer.html` `tpl-map-page`）

全部新增 DOM 写在 `<template id="tpl-map-page">` 内，JS 只 clone 填数据/属性，不拼 HTML 字符串：

- 普通 `.map-zoom` 末尾加 `<button type="button" data-map-fs-enter title="全屏查看地图">全屏</button>`（无 `data-zoom` 属性，不进现有缩放绑定）。
- `#mapFooter` 之后新增全屏专用浮层容器（默认 `hidden`，非全屏不占位不显示）：
  ```html
  <div class="map-fs-ui" id="mapFsUi" hidden>
    <div class="map-fs-bar">
      <button type="button" class="map-fs-exit" data-map-fs-exit title="退出全屏（Esc）" aria-label="退出全屏">退出</button>
      <div class="map-zoom map-fs-zoom">
        <button type="button" data-zoom="in" title="放大">＋</button>
        <button type="button" data-zoom="out" title="缩小">－</button>
        <button type="button" data-zoom="reset" title="适配画布">复位</button>
        <button type="button" data-zoom="one" class="map-zoom-value" title="当前缩放 · 点击恢复到 100%">100%</button>
      </div>
      <label class="map-political map-fs-pol" id="mapFsPolWrap"><input type="checkbox" id="mapFsPolToggle"> 势力</label>
      <button type="button" class="map-fs-layer-btn" data-map-fs-panel title="图层与视图切换" aria-expanded="false">图层</button>
    </div>
    <div class="map-fs-panel" id="mapFsPanel" hidden>
      <div class="map-mode map-fs-mode">
        <button type="button" data-map-mode="map2d">示意 2D</button>
        <button type="button" data-map-mode="m2">证据方位</button>
        <button type="button" data-map-mode="topo">拓扑</button>
      </div>
      <select class="map-fs-layer-sel" aria-label="地图层级"></select>
    </div>
  </div>
  ```
- 复用点说明：
  - 全屏模式按钮直接带 `data-map-mode` 且在 `#map` 内：`renderMap` 已有的 `wrap.querySelectorAll('[data-map-mode]')` 自动负责 `.on` 高亮与切换后 `renderMap()`，零重复代码。
  - 全屏缩放按钮直接带 `data-zoom` 且 class 含 `map-zoom`：`renderMap` 已有的 `document.querySelectorAll('[data-zoom]')` 自动绑定放大/缩小/复位/100%，样式自动继承 `.map-zoom button` 与 `#map .map-zoom button`（直角 1px 细线、主题变量），零重复代码。
  - 全屏浮层里不重复 `id="mapZoomValue"`、`id="mapPoliticalToggle"`，杜绝双 ID 冲突（势力 checkbox 用 `id="mapFsPolToggle"`）。

### 4.3 全屏状态机与事件（`template/70-map-ui.js`）

模块级私有变量（文件顶部地图 UI 状态区）：`let mapFsUiListenersBound = false; let mapFsPushedHistory = false;`。

- `nativeFsElement()`：返回 `document.fullscreenElement || document.webkitFullscreenElement || null`。
- `mapFsScrollLock(on)`：进入时保存 `document.body.style.overflow` 原值到局部变量并设 `'hidden'`，退出恢复原值（幂等）。
- `syncMapFsUI()`（幂等 DOM 同步，不重建地图）：
  - `document.body.classList.toggle('map-fs-on', mapFsOn)`。
  - 若当前 `#mapFsUi` 存在：`ui.hidden = !mapFsOn`；当 `!mapFsOn` 时把 `#mapFsPanel.hidden = true` 并把图层按钮 `aria-expanded` 设 `'false'`；把 `#mapFsPolToggle.checked` 设为 `mapPoliticalOn`（其 `mapFsPolWrap.hidden` 在 `renderMap` 里按与 `polWrap` 相同的条件同步：`!has || mapMode !== 'map2d'`）。
- `enterMapFullscreen()`：
  1. `if (mapFsOn || curView !== 'map') return;`。
  2. `mapFsOn = true;` 锁背景滚动，`syncMapFsUI()`（先让 `#map` 与 `#mapStage` 进入全屏几何尺寸）。
  3. 视野适配：先算当前相对倍率 `relZ = mapView.fitKx ? mapView.kx / mapView.fitKx : 1`，调 `mapResize(Math.abs(relZ - 1) > 0.01)`。放大状态（如用户截图的 144%）`preserveView=true`：`mapResize` 先清内联高 → 测全屏 `rect` → `mapFit` 走全屏 `kx=ky` fit → `old` 分支（条件 `mapCompactStage() || mapFsOn`）用 `z = old.kx/old.fitKx` 和旧中心世界坐标恢复视野，严格保持当前倍率与中心；100% 全览进入时 `preserveView=false`：直接采用 `mapFit` 的全屏 `topInset=48` 安全区居中（否则 `mapResize(true)` 的 `old` 分支会按纯 `rect.height/2` 居中把地图顶边重新送回浮条底下）。
  4. 原生全屏尽力请求：`const el = document.documentElement; const req = el.requestFullscreen || el.webkitRequestFullscreen; if (req) { try { const p = req.call(el); if (p && p.catch) p.catch(() => {}); } catch (e) {} }`。
  5. 历史栈返回拦截：若 `!mapFsHistoryPushed` 且 `history && history.pushState` 可用，`try { history.pushState({ __atlasMapFs: 1 }, ''); mapFsHistoryPushed = true; } catch (e) {}`。
  6. `bindMapFsGlobalListeners()`（一次性绑定，防重入）：
     - `fullscreenchange` / `webkitfullscreenchange`：`if (mapFsOn && !nativeFsElement()) exitMapFullscreen({ fromNativeEvent: true });`（程序主动退出时 `mapFsOn` 已提前置 false，事件回来时此条件为假，不会重复执行）。
     - `window` `popstate`：`if (mapFsOn) exitMapFullscreen({ fromPopstate: true });`（用户按返回手势 pop 掉了我们 push 的记录，`mapFsPushedHistory` 置 false，退出全屏且不再 `history.back()`）。
     - `window` **`keydown` 捕获阶段（第 3 参 `true`）**：`if (e.key !== 'Escape' || !mapFsOn) return;` 输入框内忽略；**若 `mapDetailOpen && mapDetailOpen()` 为真则直接 `return`**（随后事件冒泡到 document 由 `72-map-detail.js` 关闭抽屉，实现「第一次 Esc 只关详情抽屉」，无需改动被测试锁定的 `72-map-detail.js` 字符串）；抽屉未开则 `exitMapFullscreen()`。
- `exitMapFullscreen(opts)`：
  1. `if (!mapFsOn) return;`（可重入安全）。
  2. 先同步清状态：`mapFsOn = false;` 解锁 body 滚动、移除 `map-fs-on` class、`syncMapFsUI()`（此时 `#mapFsUi.hidden = true`，普通 `.map-toolbar`/`.map-subbar`/footer 恢复显示）。
  3. 若 `!opts.fromNativeEvent` 且 `nativeFsElement()`：调 `document.exitFullscreen || document.webkitExitFullscreen`（try/catch + Promise `.catch` 静默）。
  4. 历史栈收尾：`const needBack = mapFsPushedHistory && !opts.fromPopstate && !opts.fromViewSwitch; mapFsPushedHistory = false; if (needBack && history.back) { try { history.back(); } catch (e) {} }`（异步 `popstate` 回来时 `mapFsOn` 已为 false，不会重入）。`fromViewSwitch: true` 时不 back，紧随其后的 `syncViewUrl` 用 `replaceState` 把当前条目覆盖成新视图 URL，不留 `view=map` 幽灵历史。
  5. `mapResize(true)`：普通视图布局恢复后按新舞台尺寸保留当前缩放与中心重绘（非紧凑桌面恢复 `kx≠ky` 原规则——注意普通非紧凑桌面 `mapResize(true)` 的 else 分支会按 `zx/zy` 保持非等比比例，回到桌面正常铺满舞台视图）。
- 视图切换联动（`template/30-views.js` `setView`）：
  - 在 `curView = v;` 赋值后加 `if (typeof exitMapFullscreen === 'function' && mapFsOn && v !== 'map') exitMapFullscreen({ fromViewSwitch: true });`（同一 IIFE 闭包内函数声明提升可见，`mapFsOn` 在 `50-map-model.js` 已先声明初始化，运行期调用无 TDZ）。切离地图立即恢复普通布局并释放系统全屏，随后 `setView` 正常渲染目标视图。
- `renderMap()` 集成（`70-map-ui.js`）：
  - 抽小函数 `applyMapLayerValue(value)`：`if (mapMode === 'map2d') map2dLayer = value; else mapLayer = value; renderMap();`，`#mapLayerSel` 的 `change` 与全屏 `.map-fs-layer-sel` 的 `change` 共用这一份。
  - 在 `wrap.replaceChildren(cloneTpl('tpl-map-page'));` 与 `fillMapLayerOptions(#mapLayerSel)` 之后立即调用 `syncMapFsUI()`（放在 `mapModel.fallback` 提前 return 分支之前！确保全屏下切到无数据层或 fallback 仍保留全屏壳与退出按钮）。
  - 绑定全屏专属控件事件（每次 `renderMap` 都是全新 clone 节点，直接绑不会重复）：
    - `[data-map-fs-enter]` click → `enterMapFullscreen()`；
    - `[data-map-fs-exit]` click → `exitMapFullscreen()`；
    - `[data-map-fs-panel]` click → 切 `mapFsPanel.hidden` 并同步 `aria-expanded`（不 `renderMap`、不闪地图）；
    - `.map-fs-layer-sel`：调 `fillMapLayerOptions(fsSel)` 填充，绑 `change` → `applyMapLayerValue(fsSel.value)`；
    - `#mapFsPolToggle`：`mapFsPolWrap.hidden = polWrap.hidden`（同样条件），`checked = mapPoliticalOn`，`onchange` 改 `mapPoliticalOn` + `drawMap()`。
  - `mapResize` 的 `old` 分支：`if (mapCompactStage() || mapFsOn)` 走单一 `z` 保持 `kx=ky`。

### 4.4 样式（`template/60-map.css`）

只用主题变量、直角 1px 细线、无投影，对齐 `.map-zoom` 与 `#map .map-zoom button` 先例；`[hidden]` 已有 `!important` 保证隐藏可靠：

- `.map-fs-ui { position: absolute; top: 0; left: 0; right: 0; z-index: 35; pointer-events: none; }`（容器本身不挡地图手势，内部条和面板 `pointer-events: auto`；`z-index: 35` 高于移动端 `.map-drawer` 的 `z-index: 30`，保证详情抽屉打开时「退出」按钮仍可见可点）。
- `.map-fs-bar`：`pointer-events: auto; display: flex; align-items: center; justify-content: flex-start; flex-wrap: wrap; gap: 6px; margin: max(8px, env(safe-area-inset-top)) 8px 0; padding: 4px 6px; background: var(--paper-2); border: 1px solid var(--line);`（肉眼验收后定为 `flex-start` 紧凑靠左，避免桌面/横屏宽条控件被 `space-between` 分散两端）（按钮 `padding: 3px 7px; font-size: 13px;` 紧凑排，`.map-fs-zoom` 里按钮同样紧凑；360px 宽手机实测不溢出，若极窄屏允许 `flex-wrap: wrap`）。所有按钮背景透明或 `var(--paper-2)`、字色 `var(--ink-2)`、`border: 1px solid var(--line)`、`border-radius: 1px`（对齐 `#map .map-zoom button` 与压平风格），hover 用 `var(--crimson)` 字色/边色。
- `.map-fs-panel`：`pointer-events: auto; margin: 6px 8px 0; padding: 8px; display: flex; flex-direction: column; gap: 8px; background: var(--paper-2); border: 1px solid var(--line);`，内部 `.map-mode` 用主题下已有的 `#map .map-mode` 细线风格，select 用 `.map-toolbar select` 同风格（`background: var(--paper-2); color: var(--ink-2); border: 1px solid var(--line);`）。
- `body.map-fs-on #map`：`position: fixed; inset: 0; z-index: 40; padding: 0; margin: 0; background: var(--paper); overflow: hidden;`（`#map` 在 `82-theme-stage.css` 有 `display: flex; flex-direction: column`，`body.map-fs-on #map` 特异性更高，覆盖其 padding 即可）。
- `body.map-fs-on #map .map-wrap`：`display: block; position: relative; width: 100%; height: 100%;`。
- `body.map-fs-on #map .map-toolbar, body.map-fs-on #map .map-subbar, body.map-fs-on #map #mapInspector, body.map-fs-on #map .map-tray, body.map-fs-on #map .map-footer`：`display: none;`（只在此全屏上下文隐藏；普通 `.map-tray` 在非全屏有自己的样式，此选择器带 `body.map-fs-on` 前缀，不与基础 `.map-tray` 构成同 context 冗余覆盖）。
- `body.map-fs-on #map .map-stage`：`position: absolute; inset: 0; width: 100%; height: 100%; min-height: 0; flex: none; border: 0; border-radius: 0;`（JS 同时保证 `stage.style.height === ''`，避免内联高盖过 CSS）。
- `body.map-fs-on aside.open`：`position: fixed; z-index: 70;`（若全屏中通过其它入口打开全局档案面板，保证面板盖在全屏地图之上可读可关；`#viewLoading` z-index 60 也在全屏之上）。
- 检查 `test_viewer_css_dedup.py` 的判定口径（同 context 同选择器重复属性声明、跨 media 同属性冗余）：把 `body.map-fs-on ...` 全部写在文件末尾新增的「地图全屏模式」独立注释段（无 `@media` 包裹，全屏规则自身响应式由 `inset: 0` + `flex-wrap` 自适应），`.map-fs-*` 基础样式各只写一处，确保 dedup 测试通过。

### 4.5 文档、版本、skill 同步与构建

- 用户可感知新功能：版本 `4.33.0 → 4.34.0`；改 `VERSION` 与 `CHANGELOG.md` 新增 `## 4.34.0 — 2026-12-25` 节，跑 `python scripts/sync_version.py --write` 与 `--check`。
- 同步文档源：`skills/novel-atlas/references/map.md`（编排/查看/验收条目补全屏模式说明）、`skills/novel-atlas/references/style-and-qa.md`（验收项补手机全屏检查）、`docs/功能文档.md`（地图缩放与移动端手势条目补全屏模式）。
- 跑 `python scripts/sync_skills.py` 与 `--check`；重建 `output/凡人修仙传/index.html` 与 `demo/index.html`（`--delivery link --bg-image demo/assets/bg-afcaf3f9c9c1.jpg`）。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| 进入全屏初始视野（Q1） | **保持当前缩放与中心**：`mapResize(true)` + `mapFit` 全屏 `kx=ky` + `z` 倍率保持 | 用户拍板；截图里用户已手动放大到 144%，保持 144% 与中心进入全屏不缩回小全图，视野直接扩到整块屏幕 | 总是先 100% 全览（缩回小横条）；固定默认 220%（跳离当前上下文） |
| 全屏控件（Q2） | **精简浮条 + 可展开图层浮层**：退出、＋/－/复位/百分比、势力开关、图层按钮（内含模式与层级下拉） | 用户拍板；浮条紧凑不占高度，切层看势力不用退出全屏，隐藏说明/footer/编排按钮 | 只剩退出与缩放（切层要退出全屏）；原工具栏全保留（顶部再占 110–140px） |
| 系统全屏策略（Q3） | **尝试原生 Fullscreen API + CSS 全屏兜底**，`fullscreenchange` 与 `popstate` 双通道同步退出 | 用户拍板；支持的安卓浏览器连顶部 `< index.html` 栏一起消掉，iOS 等不支持时降级 CSS 全屏且返回手势不离开页面 | 只做页面内全屏（浏览器顶栏始终占约 120px） |
| 全屏容器与 DOM | `body.map-fs-on` + `#map` `position:fixed; inset:0`，浮层写在 `tpl-map-page` 内，状态存闭包 `mapFsOn` | `renderMap` 整体 `replaceChildren` 不丢全屏状态与退出按钮；`#mapDrawer` 在舞台内天然跟随全屏闭环 | 搬移 DOM 节点到 body 直下（破坏 `main` 布局、渲染重建丢节点、抽屉 `fixed` 定位易乱） |
| Esc 两级优先级 | `window` **捕获阶段** `keydown` 检查 `mapDetailOpen()` | 捕获先于 `72-map-detail.js` 的 document 冒泡监听：抽屉开着→放行只关抽屉；抽屉关着→退出全屏。零改动被 `test_map_two_scale.py` 锁定的字符串 | 改 `72-map-detail.js` 加 `stopImmediatePropagation`（会破既有测试字符串契约）；只查 bubble 阶段状态（先执行关抽屉导致同一 Esc 连退全屏） |
| 返回手势不离开页面 | 进全屏 `history.pushState` 压当前同 URL 记录，返回 `popstate` 消费退出；主动退出按需 `history.back()`，切视图退出不 back 交由 `replaceState` 覆盖 | 既不离开页面又不在历史栈残留 `view=map` 幽灵条目；程序主动退出先置 `mapFsOn=false`，异步 popstate 自然幂等忽略 | 不拦截 history（非原生全屏浏览器一滑返回直接关掉页面）；切视图也盲目 `history.back()`（异步 back 晚于 `replaceState` 执行导致 URL 退回 map） |

## 5. 影响范围、风险与回滚

- 影响代码：`template/50-map-model.js`（`let mapFsOn` 状态、`mapSyncCompactStageHeight`、`mapFit` 条件、`syncMapZoomLabel` 多目标更新）、`template/70-map-ui.js`（全屏状态机/原生全屏/历史栈/Esc/事件监听、`renderMap` 按钮绑定与 `applyMapLayerValue` 共用、`mapResize` 全屏 `kx=ky` 保持）、`template/30-views.js`（`setView` 切离地图自动退出全屏）、`template/viewer.html`（`tpl-map-page` 全屏按钮与全屏浮层模板）、`template/60-map.css`（全屏布局与浮层样式段）。
- 测试影响：新增 `tests/test_map_fullscreen.py`（模板结构无重复 ID、复用 `data-map-mode`/`data-zoom` 绑定、全屏 `mapFit` `kx=ky` 与紧凑舞台内联高让位、CSS 全屏规则与变量使用契约）；既有 `test_map_two_scale.py`、`test_map_interaction.py`、`test_map_mobile_fit_pinch.py`、`test_viewer_css_dedup.py` 预期零改动全过。
- 生成与分发影响：`skills/novel-atlas/template/viewer.{js,css,html}`（`sync_skills.py` 生成），版本相关文件（`VERSION`/`CHANGELOG.md`/`SKILL.md`/`_VENDORED.md`/README/plugin），文档源与重建的 `output/凡人修仙传/index.html`、`demo/index.html`。
- 保持不变：`spatial.json` / `map_layout` 字段与导出 JSON 格式、`zoomMapBy` 35%–600% 限幅、非全屏下桌面与紧凑手机的 `mapFit` 几何与舞台高度、非全屏 DOM 布局与按钮、普通 `.map-toolbar` 的编排入口。
- 主要风险与缓解：
  - 全屏下 `renderMap()` 重建导致浮层消失或双 ID → 浮层写在 `tpl-map-page` 内，`syncMapFsUI()` 在 `mapModel.fallback` 提前 return 之前调用；测试覆盖全屏切模式/切层/开关势力后 `#mapFsUi` 仍可见且页面无重复 ID。
  - `history.back()` 异步 popstate 晚于 `mapResize` 执行 → popstate 回调首行判断 `if (mapFsOn)`，程序主动退出后 `mapFsOn` 已为 false，回调幂等无操作。
  - 原生全屏请求抛异常或返回 rejected Promise（权限策略、非用户手势、iOS 不支持）→ try/catch + `.catch(() => {})` 双兜，绝不中断 CSS 全屏与后续 `mapResize`。
  - 手机竖屏浮条按钮过多换行或溢出 → 按钮文案精简（「退出」「势力」「图层」）+ 紧凑 padding/font-size + `white-space: nowrap`，真实 360px 与 390px 视口浏览器实测浮条宽度与高度。
- 回滚：`git revert` 本次提交 + `python scripts/sync_skills.py` + 重建页面；纯内存视图状态，无数据迁移，不影响 localStorage 编排快照。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 单元 / 契约（先红后绿） | 新增 `tests/test_map_fullscreen.py`（9 例），先跑确认红；实现后跑 `python -m unittest tests.test_map_fullscreen tests.test_map_two_scale tests.test_map_mobile_fit_pinch tests.test_map_interaction tests.test_viewer_css_dedup tests.test_map_political_follow tests.test_ui_polish tests.test_readability_consistency tests.test_skill_vendor tests.test_mobile_graph_legend` | 模板按钮与浮层结构完整、`tpl-map-page` 无重复 id；全屏 `mapSyncCompactStageHeight` 清空内联高；全屏 2D（含桌面大屏）`kx=ky` 且 100% 顶边 `>=48px` 安全区、非全屏桌面保持 `kx≠ky`；全屏控制函数、`fullscreenchange`/`popstate`/`requestFullscreen` 与 `window` 捕获阶段 Esc 存在；`renderMap` 内 `syncMapFsUI()` 早于 `mapModel.fallback`；`setView` 含自动退出；CSS 全屏规则与变量契约；既有交互/CSS 去重/编排测试零回归 | 通过：先红确认（9 例中 8 例因未实现失败），实现后新增 9 例全过（首轮触及 1 处既有 `mapZoomValue` 字符串断言，通过保留回退分支解决而未改旧测试）；扩展相关回归 118 例全部 OK；最终代码 CI 模式全量 `python -m unittest discover -s tests -v` 实测 `Ran 995 tests ... OK (skipped=2)`（EXIT=0） |
| 真实书与发布门禁 | 重建 `output/凡人修仙传`（内建完整 `validate`）与 `demo` link（`--bg-image`）；`CI=true GITHUB_ACTIONS=true python scripts/release_check.py`；样例 `output/fictional` 跑 `scripts/validate.py` 与 `scripts/build.py`；凡人 `atlas_map.py audit`；`sync_version.py --check`、`sync_skills.py --check`、`tests.test_design_docs`；正式页抽内联 script 跑 `node --check` | 发布预检 4.34.0 通过、审计警告不增加、版本与副本一致、内联脚本语法通过 | 通过：`release_check.py` 输出 `OK 发布前检查通过（4.34.0）`；样例 `validate.py` 通过（0 错误 2 警告）、`build.py` 成功；凡人 `audit` 通过（0 错误 7 警告，与基线完全一致）；`sync_version.py --check` 与 `sync_skills.py --check` 均 OK（指纹 be5e51df71ad）；正式页 3 段内联脚本 `node --check` 全过 |
| 浏览器真实交互实测（CDP） | 自包含 stdlib CDP 客户端驱动 Chrome headless（每场景独立标签页，`Input.dispatchTouchEvent` 真实触摸流，`Input.dispatchKeyEvent` 发 Esc），覆盖：①390×844 双指放大到 144% 后真实触摸点「全屏」；②全屏内双指再放大 1.5 倍；③全屏「图层」浮层展开/切层/切势力开关；④全屏点节点开详情抽屉后连续两次 Esc；⑤`history.back()` 模拟手机返回手势；⑥全屏中切「百科」标签；⑦mock `requestFullscreen` Promise 拒绝验证降级；⑧`fullscreenchange` 模拟系统返回退出原生全屏与程序退出异步事件；⑨844×390 横屏与 1440×900 桌面全屏；⑩`git show HEAD:demo/index.html` 基线 demo 与新 demo 非全屏画布逐像素对比；全部监听 `error` 与 `unhandledrejection` | 全屏铺满视口、倍率与中心按 Q1 口径保持、`kx=ky`、浮层与抽屉在全屏内闭环、Esc/返回/切视图/原生退出各通道状态一致无残留、降级零未捕获拒绝、非全屏画布 0 像素差异 | 通过：①手机非全屏双指调到 `z=1.44, kx=ky=3.114`（读数 144%），触摸点「全屏」后舞台从 `374×244.25` 变为 **`390×844`（`style.height` 清空）**，`kx=ky=3.258`、`z=1.44`、中心 `(80, 50)` 不变，原 toolbar/subbar/footer 全 `none`，浮条 `374×38.9` 单行不溢出；②全屏内双指再放大实测 `ratio=1.5`、`kx-ky=0`、浮条与普通条读数同步变 `216%`；③图层浮层选项 11 个与原下拉一致，切层后保持全屏、浮层自动收起；势力开关可切换且保持全屏；④全屏点青牛镇打开抽屉且保持全屏，第 1 次 Esc 只关抽屉（`stillFs=true`）、第 2 次 Esc 退全屏并恢复工具栏；⑤`history.back()` 后全屏退出且 URL 仍为 `view=map`；⑥切百科后全屏关闭、`view=wiki`、百科显示地图隐藏；⑦mock 原生全屏拒绝后 CSS 全屏正常进入 `stageH=844`，`errs=[]`（无 `unhandledrejection`），点「退出」恢复；⑧原生全屏态下模拟系统返回触发 `fullscreenchange` 后 `map-fs-on` 同步移除、工具栏恢复 `flex`，程序退出后的异步 `fullscreenchange` 无重复副作用；⑨横屏全屏舞台 `844×390`（100% 全览顶边 `62px` 高于浮条底 `46.89px`），桌面全屏 `1440×900`（`kx=ky`）Esc 退出后精确回到 `1296×636.2`；⑩非全屏桌面地图画布 **824,256 像素中差异像素为 0**（整页差异仅在新增「全屏」按钮所在工具行矩形内）；所有场景 `errs` 均为 `[]`；肉眼查看截图确认手机全屏、横屏全屏、桌面全屏清晰无遮挡 |
| 新装 skill 独立验证 | `pack_skill.py` 打包 zip 解压到临时目录，在无仓库的干净工作目录对 `output/fictional` 干净副本跑新装 skill 的 `validate.py`、`atlas_map.py audit`、`map_levels.py`、`build.py` | 新装 skill 独立可运行，打包模板与产物含全屏代码且体积门禁通过 | 通过：4 条命令退出码全部 0，产物 `out/index.html` 含 `enterMapFullscreen` 与 `mapFsUi`；打包模板 `viewer.js`/`viewer.css`/`viewer.html` 均含全屏代码与样式；zip 体积约 1.91 MiB（低于 4 MiB 上限） |

## 7. 决策记录

- 2026-12-25：完成代码与 DOM/CSS 事实排查（见第 3 节），创建本 WIP，准备就初始缩放视野、全屏控件保留范围、原生 Fullscreen API 策略发起 grill 第 1 轮（3 问，各带建议）。
- 2026-12-25 grill 第 1 轮（3 问，用户全部选推荐项拍板）：
  1. 全屏初始视野 → **保持当前缩放与中心**（按相对全图 fit 的倍率 z 与中心世界坐标进入全屏；放弃「总是先 100% 全图居中」「默认放大到约 220%」）。
  2. 全屏控件 → **精简浮条 + 图层浮层**（退出、＋/－/复位/百分比、势力开关、图层按钮 + 可展开模式/层级浮层；放弃「极简只有退出+缩放」「原工具栏保留置顶」）。
  3. 系统全屏 → **尝试系统全屏 + 兜底**（原生 Fullscreen API 尽力隐藏浏览器地址栏 + CSS `position: fixed` 全屏兜底，降级不报错；放弃「只做页面内全屏」）。
- 2026-12-25 方案定稿补充核查（已回写第 4、5 节）：
  - 发现并解决与 4.33.0 紧凑舞台高度的冲突：`mapSyncCompactStageHeight` 全屏时强制清空内联 `style.height`，CSS `.map-stage` 用 `position:absolute; inset:0` 铺满全屏 `#map`。
  - 发现 `renderMap()` 在 `mapModel.fallback` 与空数据分支会提前 `return`（`70-map-ui.js:665,678`）：`syncMapFsUI()` 必须在模型分支之前调用，保证全屏下切到无数据层或证据不足回退页时仍能看见「退出」按钮退出全屏。
  - 复用 `data-map-mode` 与 `data-zoom` 既有绑定、复用 `fillMapLayerOptions` 填充全屏层级下拉，全屏百分比按钮只用 `.map-zoom-value` class 不重复 `id="mapZoomValue"`，`syncMapZoomLabel` 改为更新所有 `.map-zoom-value`。
  - Esc 采用 `window` 捕获阶段监听检查 `mapDetailOpen()`，避免 `72-map-detail.js:558` 被 `tests/test_map_two_scale.py:503` 锁定的源码字符串无法修改、以及同 tick 先关抽屉导致状态翻转误退全屏的问题。
- 2026-12-25 实现与真实浏览器验收补充（实现细化已同步回写第 4 节与 CHANGELOG/map.md）：
  - **顶部浮条安全区（实现偏离/增强）**：首轮 CDP 截图肉眼发现全屏 100% 全览时地图按纯舞台中心居中，顶边会落在浮条下方区域之上，桌面/横屏顶部地名（如顶部势力名）被浮条压住一部分。改为在 `map2dCompactFit` 对 `mapFsOn && fullCanvas` 引入 `topInset=48`（非全屏 `topInset=0` 保持原公式），且 `enterMapFullscreen` 只在已放大（`abs(relZ-1)>0.01`）时 `mapResize(true)` 保持当前中心、100% 全览时 `mapResize(false)` 采用安全区居中。复测三种视口 `topEdgeY=62` 均大于浮条底边 `barBottom=46.89`，顶部地名完全露出；已补单测断言。
  - **浮条对齐改为紧凑靠左**：肉眼发现 `justify-content: space-between` 在桌面/横屏全宽下把「图层」推到最右、中间空一大片，改为 `flex-start` + `gap: 6px`，宽屏窄屏都是整齐紧凑的一组。
  - **既有测试契约兼容**：`test_map_interaction.py` 断言拼接 JS 中含 `mapZoomValue`；`syncMapZoomLabel` 在 `querySelectorAll('.map-zoom-value')` 为空时保留 `document.getElementById('mapZoomValue')` 回退分支，既同步全屏与普通两处百分比，又不改旧测试字符串断言。未改动 `72-map-detail.js` 被 `test_map_two_scale.py` 锁定的 Esc 行。
  - **测试环境说明**：headless Chrome 对真实 `requestFullscreen()` 未进入原生态（被自动拒绝并由我们代码 `.catch` 静默降级为 CSS 全屏，实测 `unhandledrejection` 为 0，验证了兜底链路）；原生全屏成功进入与系统手势退出分支通过受控 mock `fullscreenElement` + 真实派发 `fullscreenchange` 事件验证通过，CSS 全屏路径全部用真实浏览器布局与真实触摸流验证。
