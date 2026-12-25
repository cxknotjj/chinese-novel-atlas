# 移动端示意 2D 比例失真修复与双指缩放

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-25 |
| 所属模块 | template |
| 需求来源 | 用户原话：「移动端示意2d为啥那么扁，另外让移动端可以通过双指操作放大缩小」 |

## 1. 原始诉求

> 移动端示意2d为啥那么扁，另外让移动端可以通过双指操作放大缩小

两件事：①解释并修复移动端「示意 2D」地图看起来扁/被挤压变形的问题；②给移动端地图画布加上双指捏合放大缩小（保持单指平移、轻点看详情可用）。本条属用户可感知的前端取景与交互行为变化，按 AGENTS 走五阶段流程并 grill。

## 2. 目标与边界

**目标**

- 紧凑舞台（视口宽 `≤800px` 或高 `≤560px`，CSS 与 JS 同一条件）内的「示意 2D」取消 `kx≠ky` 拉伸，统一 **`kx = ky` 严格等比**取景：主图 bounded 全图 100% 时地图贴框居中、四周留 `pad=14px` 纸纹边，舞台框高度按内容宽高比与当前宽度自适应（不再 `min-height: 460px` 撑竖框，横屏也不再撑出屏幕半截）；紧凑舞台内的单层视图与 `free` 越界画布同样 `kx=ky` 等比适配各自包围盒并居中。
- 桌面与非紧凑视口（`innerWidth > 800` 且 `innerHeight > 560`）的 `mapFit` 几何与舞台高度**逐像素不变**（保留 `20261221-map-canvas-width` 在桌面非紧凑场景的 `baseKx/baseKy` 语义）。
- 移动端地图支持双指捏合缩放：以两指当前中点为锚缩放并跟随中点平移，查看模式与编排模式均可用；直接复用 `zoomMapBy` 唯一缩放入口（`0.35–6` 相对适配比例限幅）与 `drawMap()` 内的 `syncMapZoomLabel()` 百分比同步。桌面鼠标滚轮、右键平移、左键点选/编排行为不变。
- 编排模式中第二指落下进入双指时：若第一指正在拖节点/区块，先按当前位置**正常结算落定**（同松手的 `computeMapModel` + `bakeResolvedLayout` + 检查器刷新 + 必要的越界重取景，不回弹），随后到所有手指抬起前只做画布缩放/平移，不触发打开详情/势力档案/地点抽屉。
- 双指抬起剩一指时以该指当前位置无缝继续单指平移（`mapMoved=true` 不跳变、不误判轻点）；`pointercancel` 与重渲染清理状态完整。
- 触屏（`pointerType !== 'mouse'`）单指位移轻点阈值从写死 3px 改为 **10px**（对齐图谱 `slop`），按「距按下点总位移」判定且子阈值阶段不积累位移跳变；鼠标仍 3px。底部 `.map-help` 提示按 `(pointer: coarse)` 区分触屏文案（「双指缩放 · 单指平移 · 轻点看详情」，编排时补「· 单指拖节点/区块改位置」）与桌面原文案。
- 模板不写死任何书名、地名、势力名；不改 `spatial.json` 数据契约与落盘字段，pinch 只改内存 `mapView` 不碰 `MAP_LAYOUT`。

**非目标**

- 不改桌面非紧凑舞台的取景比例与高度（`kx≠ky` 铺满舞台在桌面保留）。
- 不改 Python 排点/区块生成器、`contracts.py` / `audit.py` 数据契约，不重排任何书的数据。
- 不加双击放大/双击复位（与「轻点打开详情」手势冲突）；不支持双指旋转地图（只做缩放与中点平移）。
- 不改证据方位（M2）与拓扑子视图的 `mapFit` 等比模型（它们本身 `kx=ky=k`；紧凑舞台下仅共享舞台高度自适应与双指缩放能力）。
- 不改标签避让、绘制样式、势力面局部鼓包机制与导出 JSON 格式。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| 2D 全图 100% 把画布横纵分别拉满舞台（`kx ≠ ky`） | `template/50-map-model.js:1774-1802` `mapFit()`：`map2d` 分支 `baseKx = rect.width / CW`、`baseKy = rect.height / CH`；bounded 全图（`!map2dContentOutside`）直接 `mapView.kx = baseKx; mapView.ky = baseKy; mapView.x = 0; mapView.y = 0`。单层视图（`map2dLayer !== 'all'`）与 free 越界分支也同样各用 `baseKx`、`baseKy` 再同乘 `z`（`:1785-1816`） | 只要舞台宽高比 `rect.width/rect.height` 不等于 `CW/CH`，区块面、势力面、路线/地形和节点间距就会被横纵不等比拉伸。这是「整张画布铺满舞台四边」的直接代价 |
| 「`kx≠ky` 拉满舞台」是既有 ACTIVE 拍板 | `design/template/20261221-map-canvas-width.active.md:26,79` 关键决策「100% / 复位语义 → 100% = 整张画布适配舞台（`baseKx=rect.width/W`、`baseKy=rect.height/H`）」 | 本次若在手机窄屏改成按比例适配或改舞台框高度，属于打破/调整该既定约束的适用范围，必须向用户说明原因并经其拍板 |
| 舞台高度在手机被 `flex:1` + `min-height:460px` 撑成竖框或溢出屏幕 | `template/60-map.css:51-53` `.map-stage { position: relative; flex: 1; min-height: 460px; }`；`82-theme-stage.css:253-254` `#map` flex 列、`map-wrap height:100%`；`84-theme-responsive.css:225-235` 只改工具栏与字号，未改 `.map-stage` 高度 | 手机竖屏 390×844 实测：`main` 高 698，`.map-wrap` 高 684，舞台被撑为 **374×465.2（宽高比 0.80:1）**；手机横屏 844×390 实测：`main` 高仅 244，舞台仍强制 **819×460（min-height 生效）**，高出可视区 216px，首屏只看到地图上半截、下半截掉到首屏外/被裁，直观就是「扁扁一条」 |
| 实测各视口 `kx/ky` 与设计映射比偏差巨大 | 注入探针读 `window.__atlasMap.getView()` 实测：390×844 竖屏舞台 374×465.2，`kx=2.337, ky=4.652`，`kx/ky=0.502`；390×740 / 390×660 舞台高 460，`kx/ky=0.496`；844×390 横屏舞台 819×460，`kx/ky=1.113`；桌面 1424×749 舞台 1280×485.2，`kx=8.0, ky=4.852`，`kx/ky=1.649` | 凡人 `canvas=[160,100]`（画布比 1.6:1），竖屏舞台上横向缩放只有纵向的约一半；和桌面相比横向像素密度从 8.0 掉到 2.34（约 1/3.4），纵向密度却几乎没变（4.85→4.65） |
| 排点/避让算法本身假定固定横纵像素比（约 3.03:1 的横向长卷屏幕） | `template/50-map-model.js:1363-1365` 与 `scripts/novel_atlas/map/derived.py:693`：碰撞足迹 `{w: w+0.3, h: w*3.03*CH/CW + 0.9}`；`regen.py:295,314` `asp = max(1.0, 3.0*100/W)`；`drawAtlasStamp`（`60-map-surface.js:778-779`）`w=wWorld*kx, h=w*naturalHeight/naturalWidth`（素材实测全为 640×640 方图，即 stamp 屏幕高 = `wWorld*kx`） | 要让碰撞足迹屏幕高等于 stamp 屏幕高，需 `w*3.03*(CH/CW)*ky = w*kx` → 设计隐含 `kx/ky = 3.03*CH/CW`（160×100 时为 **1.894**，整张画布屏幕宽高比恒为 `(CW/CH)*(kx/ky) = 3.03:1`）。手机竖屏 `kx/ky=0.502` 比设计值横向压扁约 **3.8 倍**，纵向相对横向被拉长近 4 倍 → 大陆与外海挤成窄竖条、地名严重重叠（实测截图「九国盟」叠「人界地图」、「魔道六宗」被左缘裁成「道六宗」、岛屿标签成串重叠） |
| 纸底与 stamp 本身不随 `ky` 变形，只有几何轮廓和坐标变形 | `60-map-surface.js:338-385` `drawPaperNineSlice`（纸底九宫格铺满舞台、角花不变形、画在屏幕矩形上）与 `:778-779`（stamp 宽跟 `kx`、高按图片自身宽高比） | 手机竖屏会出现「房子/山峰图标自身没变形，但底下地块轮廓和地块间距被拉成瘦长条、包不住图标或互相挤压」的割裂感；改 `kx/ky` 比例时纸框仍铺满舞台，不需要改纸底绘制 |
| 地图无双指缩放；图谱已有成熟双指先例 | `template/70-map-ui.js:806-929` `mapBindCanvas` 只有单套全局状态 `mapPanning/mapDragStart/mapLast`，无 `activePointers` / `pointerId` 集合；`onwheel` 调 `zoomMapBy(f, mx, my)`。CSS `30-overlays.css:23-25` 与 `60-map.css:55` 已给 canvas 设 `touch-action: none` 且注释写「图谱/地图自己处理单指平移与双指缩放」。对照 `template/20-graph-interaction.js:45-169`：`activePointers` Map、`pinch` 状态、`endGesture()`、双指中点为锚缩放并跟随中点平移、抬剩一指继续平移（`moved=true` 防跳变/防误选）、触屏 `slop=10` / 鼠标 `slop=3` | 地图双指可直接对齐图谱既有手势模型；`canvas` 的 `touch-action:none` 已就位，不会触发浏览器页面缩放抢手势 |
| 缩放唯一入口与限幅已存在 | `template/50-map-model.js:1848-1860` `zoomMapBy(f, ax, ay)`：保持 `(ax,ay)` 处世界点不动，`z = clamp((kx0/fx)*f, 0.35, 6)`，`kx=fx*z, ky=fy*z`；`70-map-ui.js:923-929` 滚轮复用它 | 双指捏合按增量因子 `d/dPrev` 调 `zoomMapBy(f, midX, midY)` 并叠加中点平移 `mapView.x/y += dMid`，即可 100% 复用唯一缩放入口、`0.35–6` 限幅与 `fitKx/fitKy` 比例，无需另写第二套缩放公式 |
| 触屏轻点易被微小抖动误判成拖动 | `template/70-map-ui.js:861` `mapPanning` 分支阈值写死 `3px`（`if (!mapMoved && Math.hypot(dx, dy) < 3) return;`）；`mapEndDrag`/`onpointerup` 只在 `!mapMoved` 时打开详情/档案 | 手机上手指轻点常带 4–8px 抖动，超过 3px 就被判为平移导致详情打不开；图谱已区分鼠标 3px 与触屏 10px |
| 五种候选取景策略已在 390px 真实页面渲染对比 | 临时目录（不改动仓库代码，内存替换 `mapFit` 片段 + 舞台高度 CSS）渲染对比图 `.tmp/map-fit-candidates/mobile-390-candidates.png`（5 列 390px 宽手机整屏截图并排）：Baseline 现状 / A `kx/ky=1.894`（内容 3.03:1，舞台约 147px）/ B `kx=ky`（内容 1.6:1，舞台贴合约 257px）/ C `kx=ky` 固定 320px 舞台居中 / D `kx/ky=1.5`（内容 2.4:1，舞台约 179px） | 肉眼看：现状横向压扁且字重叠；A/D 横卷比例舒服但首屏矮、字小需双指放大；B/C 高度适中、画面饱满且横纵等比。各方案首屏全图都完整可见，放大后均在纸框内裁切显示 |

事实与推断：以上根因、常量来源、各视口 `kx/ky` 与手势代码均已读码或浏览器实测确认，无未验证推断。桌面 `kx/ky=1.649` 与设计值 `1.894` 偏差约 13%，桌面观感已被用户长期接受，是否保持桌面完全不变列入 grill 决策点。

## 4. 方案

改动分四层：纯函数（`50-map-model.js`）、DOM 事件状态机（`70-map-ui.js`）、样式（`60-map.css`）、模板与副本/文档/构建产物。

### 4.1 取景与舞台高度纯函数（`template/50-map-model.js`）

在 `mapFit` 附近新增不碰 DOM 的纯函数（便于 Node harness 直接单测）：

1. `mapCompactStageSize(width, height)`：`return width <= 800 || height <= 560;`（与 CSS `@media (max-width: 800px), (max-height: 560px)` 同一条件；`800px` 沿用 `60-map.css` 已有手机断点）。内部 `mapCompactStage()` 读 `window.innerWidth` / `window.innerHeight` 调它（无 `window` 时回退 false）。
2. `mapCompactStageHeight(rectW, vh, fullCanvas, CW, CH)`：
   - `fullCanvas`（`mapModel.map2d && map2dLayer === 'all' && !map2dContentOutside(mapModel)`）：`pad = 14`，`cw = Math.max(40, rectW - pad*2)`，`k = cw / CW`，按宽反推高 `byWidth = round((CH*k + pad*2)*100)/100`，再乘视口高度上限 `capByView = max(170, round(vh*0.56))` 返回 `min(byWidth, capByView)`（如 390×844 竖屏宽 374 时高 `244.25px` 不受上限影响；844×390 横屏宽 819 时上限生效返回 `218px`，避免横屏框高 522px 超出屏幕）。
   - 非 `fullCanvas`（紧凑下单层、free 越界、m2/topo）：返回 `Math.max(170, Math.min(420, Math.round((vh || 800) * 0.48)))`。
3. `mapSyncCompactStageHeight(stage)`（DOM 薄封装）：若 `!mapCompactStage()` 且 `stage.style.height` 非空则清空并返回是否变化；若紧凑则按上面公式算 `targetH`，与当前 `stage.style.height` 不同才写入，返回是否变化（幂等，避免布局抖动循环）。
4. `map2dCompactFit(stageW, stageH)`（纯 `mapView` 计算，供 `mapFit` 紧凑 `map2d` 分支调用并供测试直调）：返回 `{ kx, ky, k, x, y, fitKx, fitKy }`：
   - 目标世界盒 `(x0, y0, bw, bh)`：
     - `map2dLayer !== 'all'` 且有非 `unknown` 节点：这些节点的包围盒（`bw/bh` 下限 1，与现有单层分支一致）；无节点回退全画布。
     - 否则若 `map2dContentOutside(mapModel)`：`x0 = min(0, ext.minX)`、`y0 = min(0, ext.minY)`、`x1 = max(CW, ext.maxX)`、`y1 = max(CH, ext.maxY)`（`ext = map2dContentExtent(mapModel)`）。
     - 否则：`x0 = 0, y0 = 0, bw = CW, bh = CH`。
   - `pad`：全画布 bounded 用 `14`；其余分支用 `Math.max(14, Math.min(stageW, stageH) * 0.035)`（与现有 free 分支留白口径一致）。
   - `k = Math.max(0.05, Math.min((stageW - pad*2)/bw, (stageH - pad*2)/bh))`；`kx = ky = k`；`x = stageW/2 - (x0 + bw/2)*k`、`y = stageH/2 - (y0 + bh/2)*k`；`fitKx = fitKy = k`。
5. `mapFit()` 改法：读 `stage` `rect` 后，`if (mapModel.map2d && mapCompactStage()) { Object.assign(mapView, map2dCompactFit(rect.width, rect.height)); return; }`，其余所有代码**一字不动**（桌面与非紧凑路径 0 差异）。注意 `Object.assign` 保留 `mapView.vw/vh` 不丢。
6. `mapPinchStep(prev, ax, ay, bx, by)`（纯缩放平移步进，放在 `zoomMapBy` 旁）：
   - 输入 `prev = { mx, my, d }`（上一次两指局部坐标中点与指距）与当前两指画布内局部坐标 `(ax,ay),(bx,by)`。
   - 当前中点 `mx = (ax+bx)/2, my = (ay+by)/2`，当前指距 `d = Math.hypot(ax-bx, ay-by) || 1`。
   - `mapView.x += mx - prev.mx; mapView.y += my - prev.my;`（先跟手中点平移）→ `zoomMapBy(d / (prev.d || 1), mx, my);`（以当前中点为锚调唯一缩放，自动夹取 `0.35–6`）→ 返回 `{ mx, my, d }` 供下次调用。
   - 数学性质：中点不动纯开合时 `(mx,my)` 处世界点不动、`kx` 与 `ky` 同乘倍率；指距不变平移时精确位移 `mapView` 而倍率不变；增量式传递 `d/prev.d` 遇到限幅边界后反向捏合立即响应、无空行程。

### 4.2 `mapResize` 与松手重取景配合（`template/70-map-ui.js`）

- `mapResize(preserveView)`：在 `const rect = stage.getBoundingClientRect();` **之前**先调 `mapSyncCompactStageHeight(stage)`，确保 canvas 像素尺寸、`rect` 与新舞台高一致；`old` 分支（窗口 resize 保留视图）里若 `mapCompactStage()` 为真，用单一倍率 `z = old.fitKx ? old.kx / old.fitKx : 1` 令 `mapView.kx = mapView.ky = mapView.k = (mapView.fitKx || 1) * z` 再按旧中心世界坐标 `(wx, wy)` 重设 `mapView.x/y`（防止手机旋转后 `zx≠zy` 破坏 `kx=ky`）；非紧凑分支原逻辑不动。
- 编排松手原处 `if (map2dContentOutside(mapModel)) mapFit();` 改为：先调 `mapSyncCompactStageHeight(stage)`，若舞台高度变了则同步 `canvas.width/height` 与 `canvas.style.width/height`（用 `rect.width*DPR` 等，或复用抽取的小函数），再 `mapFit()`；这样拖出界切 `free` 时紧凑舞台高平滑切到自由画布档且 canvas 像素尺寸同步。

### 4.3 双指与单指手势状态机（`template/70-map-ui.js` `mapBindCanvas`）

- `activePointers`（`Map< pointerId, {x: clientX, y: clientY} >`）与 `pinch`（`{ mx, my, d }` 或 `null`）、`mapPressStart`（按下 client 坐标）都放在 `mapBindCanvas` 函数内局部声明：`renderMap()` 每次重建画布并重新 `mapBindCanvas()`，局部状态随旧画布销毁，天然无跨渲染泄漏；**不挂 `window` 监听**，继续用 `canvas.onpointer*` + `canvas.setPointerCapture(e.pointerId)`。
- `activePointers` **只收 `e.pointerType !== 'mouse'` 的指针**（手指/触控笔），鼠标完全不进入多指状态机（左右鼠标键同按不会误触 pinch）。
- 抽出内部小函数（仅在 `mapBindCanvas` 内闭包使用）：
  - `localPoint(cx, cy)`：减 `canvas.getBoundingClientRect()` 左上得局部坐标。
  - `resetSingleFlags()`：`mapDragNode = null; mapDragRegion = null; mapDragStart = null; mapPanning = false; mapLast = null; mapPressNode = null;`。
  - `clearHover()`：`mapHoverNode = mapHoverEdge = mapHoverPolitical = mapHoverRegion = null;`。
  - `settleEditDrag()`（仅 `mapEditMode && mapDragStart` 时执行，与 `onpointerup` 编辑分支同一逻辑）：`mapEdgePanStop()`、记录 `mapEditSelected/mapEditRegion`、`mapModel = computeMapModel()`、`if (bakeResolvedLayout()) setMapDirty(true)`、`refreshMapInspector()`、若 `map2dContentOutside(mapModel)` 做舞台高同步 + canvas 像素同步 + `mapFit()`。**绝不调用 `activateMapNode` / `openMapDetail` / `renderLite`**。
- `onpointerdown`：
  - 保留鼠标按键过滤（`mouse && e.button !== 0 && e.button !== 2` 忽略）与 `e.preventDefault()`。
  - 非鼠标：`activePointers.set(...)`、`try { canvas.setPointerCapture(e.pointerId) } catch`。
  - 若 `!mouse && activePointers.size >= 2`（第二指或更多指落下）：
    - `mapEdgePanStop()`；
    - 若 `mapDragStart`：`settleEditDrag()`（Q3 拍板先落定）；
    - `resetSingleFlags()`、`clearHover()`、`mapMoved = true`；
    - 若 `activePointers.size >= 2`：取前两个指针建 `pinch` 初始 `{ mx, my, d }`（按局部坐标），`canvas.classList.add('dragging')`，`drawMap()`（把落定后的画面立即绘出），`return`。
  - 否则（鼠标或单指触屏首次按下）：走原有单指逻辑（原封保留 `mapPanning = !mapDragNode` 等被契约测试锁定的字符串），新增 `mapPressStart = { x: e.clientX, y: e.clientY }`；非鼠标记下 capture（鼠标原有 capture 逻辑保留一处即可，避免重复调用——统一在单指分支末尾 `try { canvas.setPointerCapture(e.pointerId) } catch` 与上面分支合并：把 capture 放最前面所有已接受指针统一做一次）。
- `onpointermove`：
  - 非鼠标且 `activePointers.has(e.pointerId)` 时更新 `activePointers` 位置。
  - 若 `pinch && activePointers.size >= 2`：取前两个指针局部坐标 `p1, p2`，调 `pinch = mapPinchStep(pinch, p1.x, p1.y, p2.x, p2.y)`，`mapMoved = true`，`clearHover()`，`canvas.style.cursor = 'grabbing'`，`drawMap()`，`return`。
  - 若 `!mouse && activePointers.size >= 2`：直接 `return`（三指以上或状态切换间隙不进入单指逻辑）。
  - 单指分支保留 `mapDragStart` 与 `mapPanning` 结构与字符串（`mapView.x += dx` 等）：
    - `mapDragStart` 分支：`mapMoved` 判定改为 `Math.hypot(e.clientX - mapPressStart.x, e.clientY - mapPressStart.y) > (e.pointerType === 'mouse' ? 3 : 10)`，`mapDragPointer/mapApplyBlockDrag/drawMap` 照旧。
    - `mapPanning` 分支：`slop = e.pointerType === 'mouse' ? 3 : 10`；`!mapMoved` 且距 `mapPressStart` `< slop` 时更新 `mapLast = { x: e.clientX, y: e.clientY }` 后 `return`（子阈值阶段不积累首步跳变）；否则 `mapMoved = true`，照旧 `mapView.x += dx; mapView.y += dy;` 更新 `mapLast` 等。
    - 末尾鼠标/非拖动悬停分支保持原字符串不动（保留 `test_map_interaction.py` 锁定的 `mapHoverPolitical` 行）。
- `onpointerup` 与 `onpointercancel` 共用一个内部收尾函数 `finishPointer(e, cancelled)`：
  - 非鼠标从 `activePointers.delete(e.pointerId)`。
  - 若 `pinch`（双指会话进行中）：
    - `mapEndDrag(canvas, e.pointerId, e.clientX, e.clientY)` 释放该指针 capture（`cancelled` 或触屏结束时把悬停清掉：调 `clearHover()`）。
    - `mapEdgePanStop()`。
    - 若 `activePointers.size >= 2`：用剩余前两指重锚 `pinch = { mx, my, d }`，`mapMoved = true`，`drawMap()`，`return`。
    - 若 `activePointers.size === 1`：剩一指转单指平移：`pinch = null; resetSingleFlags(); mapPanning = true; mapMoved = true;` 令 `mapLast` 为剩余手指 `{ clientX, clientY }`，`mapPressStart = { x: p.x, y: p.y }`（此时 `mapMoved=true` 保证后续抬起绝不触发点击），`drawMap()`，`return`。
    - 若 `activePointers.size === 0`：`pinch = null; resetSingleFlags(); mapMoved = false; mapPressStart = null; clearHover(); canvas.classList.remove('dragging'); drawMap(); return`（绝不进入点击打开详情分支）。
  - 非 pinch（普通单指/鼠标）：
    - `onpointerup` 走**完全原样**的编辑落定与 `else if (mapPanning && !mapMoved)` 点击分支（含 `const pol = mapPressNode ? null : mapPoliticalAt(mx, my);` 整段源码字符串原样保留，满足契约测试顺序断言），最后 `mapPressStart = null`。
    - `onpointercancel` 走原样取消清理（额外 `mapEdgePanStop()` 已有）+ `mapPressStart = null;`。
- `canvas.oncontextmenu` 与 `canvas.onwheel` 原样保留（滚轮仍走 `zoomMapBy` + `drawMap`）。

### 4.4 底部提示文案与 CSS（`viewer.html`、`70-map-ui.js`、`60-map.css`）

- `viewer.html` `tpl-map-footer-2d` 改为 `<span class="map-help"><span class="map-help-desk"></span><span class="map-help-touch"></span></span><span class="map-level"></span>`。
- `renderMap` 的 `mapMode === 'map2d'` 分支给 `.map-help-desk` 写原文案（含编排后缀）、给 `.map-help-touch` 写 `'双指缩放 · 单指平移 · 轻点看详情' + (mapEditMode ? ' · 单指拖节点/区块改位置' : '')`（不再往外层 `.map-help` 写 `textContent` 覆盖子 span）。
- `template/60-map.css` 在文件内对应位置新增（不覆盖已有选择器同 context 声明，避开 `test_viewer_css_dedup.py` 冗余规则判定）：
  - 基础区 `.map-help` 定义附近加一条 `.map-help-touch { display: none; }`（无重复 context）。
  - 独立 `@media (pointer: coarse)` 块：`.map-help-desk { display: none; }` 与 `.map-help-touch { display: inline; }`（新 media context）。
  - 独立 `@media (max-width: 800px), (max-height: 560px)` 块：`.map-stage { flex: 0 0 auto; min-height: 0; }`（此精确 media context 内 `.map-stage` 只此一条规则；非紧凑桌面无 `height` 覆盖且 JS 会清空 inline height）。

### 4.5 文档、版本、skill 同步与页面重建

- 同步 `skills/novel-atlas/references/map.md`（§4.5 编排/缩放/触屏条目）、`skills/novel-atlas/references/schema-spatial.md` 与 `web-contract.md` 中「`100%` 适配」非生成段（避开 `contracts.py` 自动块）、`style-and-qa.md`（含「桌面右键拖拽、移动端单指拖拽都能平移」条目，补双指缩放）、`docs/功能文档.md`（地图编排/查看说明）。说明紧凑舞台条件 `宽≤800 或 高≤560` 下 `kx=ky` 等比、舞台贴合高度、双指缩放与编排先落定规则。
- 用户可感知新功能 + 行为增强：版本 `4.32.0 → 4.33.0`，改 `VERSION` 与 `CHANGELOG.md` 顶部新增 `4.33.0 — 2026-12-25` 节，跑 `python scripts/sync_version.py --write` 与 `--check`。
- 跑 `python scripts/sync_skills.py` 与 `--check`；重建 `output/凡人修仙传/index.html` 与 `demo/index.html`（link + `--bg-image demo/assets/bg-afcaf3f9c9c1.jpg`），并构建样例 `.tmp/build-check`。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| 手机取景比例与舞台高度（Q1） | **B：1:1 等比贴框**（`kx=ky` 严格等比，紧凑舞台高按画布 `CW:CH` 与宽度自适应，内边距 `pad=14px` 贴框） | 用户看 390px 实拍对比图后拍板；画面饱满、高度适中（390 宽下框约 244px、图约 216px），永不被舞台拉变形 | C（同图放 320px 固定框上下留白）、D（`kx/ky=1.5` 框约 179px）、A（设计 3.03:1 框约 147px 最矮） |
| 生效范围（Q2） | **仅紧凑舞台，桌面不变**：`宽≤800 或 高≤560`（CSS 与 JS 同条件）启用等比取景与舞台自适应高，单层/自由画布在紧凑舞台内也 `kx=ky` | 用户拍板；保留 `20261221-map-canvas-width` 在非紧凑桌面的 100% 拉满语义与像素，同时覆盖手机竖屏、横屏与平板竖屏 | 全端统一改（桌面失去全宽铺满观感） |
| 编排模式双指（Q3） | **双指可用，先落定再缩放**：第二指落下时第一指若在拖节点/区块先按当前位置结算（不打开详情），随后到全抬手只缩放平移画布 | 用户拍板；不回弹、不丢半截位移，也不会把缩放途中抬手误判为轻点 | 仅查看模式双指；第二指落下撤销当前拖动 |
| 触屏轻点阈值与提示（Q4） | **顺手修正**：触屏阈值按距按下点总位移 `<10px` 判轻点（鼠标 3px 不变），子阈值更新 `mapLast` 防跳变；footer 按 `(pointer: coarse)` 切触屏文案 | 用户拍板；修复 3px 抖动误吞轻点，消除手机上显示「滚轮/右键」的错配提示 | 不改阈值与提示（保留手机显示滚轮/右键） |
| 双指手势承载位置 | `mapBindCanvas` 局部状态 + 只收非鼠标指针 + 只用 `canvas.onpointer*` 与 capture，不挂 `window` | `renderMap()` 每次新建画布并重绑，局部状态随 DOM 回收无泄漏；鼠标完全隔离零回归 | 在 `window` 挂监听器（多次 `renderMap` 叠加监听） |
| 缩放数学单一真相 | 新增纯函数 `mapPinchStep` 内部调 `mapView` 中点平移 + `zoomMapBy(f, mx, my)`，限幅与 `syncMapZoomLabel` 全走既有函数 | 不复制第二份 `0.35–6` 限幅与锚点缩放公式；百分比标签经 `drawMap()` 自动同步 | 另写 pinch 专用 `fitK/z` 公式（与 `zoomMapBy` 双份限幅漂移） |

## 5. 影响范围、风险与回滚

- 影响代码：`template/50-map-model.js`（`mapCompactStageSize` / `mapCompactStage` / `mapCompactStageHeight` / `mapSyncCompactStageHeight` / `map2dCompactFit` / `mapPinchStep` 纯函数与 `mapFit` 紧凑分支）、`template/70-map-ui.js`（`mapResize`、松手越界重取景、`mapBindCanvas` 多指手势、footer 提示赋值）、`template/viewer.html`（`tpl-map-footer-2d`）、`template/60-map.css`（`.map-help-touch` 与两个新 media 块）。
- 测试影响：`tests/_map_viewer_harness.py` 仅在 `_EPILOGUE` 增补测试桥（如 `mapFitCompact(w,h)` 调纯函数并读 `mapView`、`pinchStep(...)`、`fitCompactStageH(...)`），不改既有 API 语义；新增 `tests/test_map_mobile_fit_pinch.py`（纯函数行为断言 + 源码/样式契约）。既有 `test_map_interaction.py`、`test_viewer_css_dedup.py`、`test_map_canvas.py` 锁定项全部保留满足。
- 生成与分发影响：`skills/novel-atlas/template/viewer.js`、`viewer.css`（`sync_skills.py` 生成），`VERSION`/`CHANGELOG.md`/`SKILL.md`/`_VENDORED.md`/README/plugin 版本标记（`sync_version.py`），`docs/功能文档.md` 与 references 文档源，重建 `output/凡人修仙传/index.html` 与 `demo/index.html`（数据域外链 JS 不变）。
- 保持不变：`spatial.json` 与 `map_layout` 字段、`zoomMapBy` 的 `0.35–6` 限幅与锚点公式、桌面非紧凑（`innerWidth>800 && innerHeight>560`）的 `mapFit` 输出与舞台高度、鼠标左/右/滚轮事件路径、非紧凑下所有标签避让与势力面局部鼓包计算、M2/拓扑 `mapFit` 公式。
- 主要风险与缓解：
  - 紧凑判定 CSS 媒体查询与 JS 不一致导致一边取消 `min-height` 另一边不设高度 → 两边都用 `800` 与 `560` 同一边界，JS 用 `window.innerWidth/innerHeight`（与 CSS viewport width/height 口径一致）；测试断言 `mapCompactStageSize` 与 CSS media 字符串包含相同数字。
  - 紧凑下 JS 内联 `stage.style.height` 在窗口从窄拉宽后残留 → `mapSyncCompactStageHeight` 在非紧凑时显式清空 `style.height`，并在 `mapResize` 测 `rect` 前调用。
  - 编排先落定与正常 `pointerup` 落定出现两份代码漂移 → 把「编辑落定 + 可能的越界重取景」抽成共用的闭包函数 `finishMapEditDrag(canvas)`（或模块级函数 `mapSettleBlockDrag()`），`onpointerup` 的 `mapDragStart` 分支与双指第二指落定都调它，单一实现！（注意原 `pointerup` 在非编辑模式下还有 `else if (!mapMoved && st.nodeId) activateMapNode(...)`——`mapDragStart` 只在 `mapEditMode` 创建（`mapBeginBlockDrag` 在 `if (mapEditMode ...)` 分支调用），所以 `mapDragStart` 分支本身即编辑分支，抽取后与原文案/行为完全等价。）
  - 触屏单指 `mapPanning` 子阈值 `return` 前更新 `mapLast` 导致慢速拖动的首段 10px 位移不移动画布 → 这是轻点防误触的标准 slop 行为（前 10px 用于区分轻点与拖动，超过后从当前位置开始平移），图谱同样如此；测试断言跨过阈值后不跳变且 `mapMoved=true`。
- 回滚：`git revert` 本次提交 + `sync_skills.py` + 重建页面即可；纯内存视图与手势改动，无落盘字段迁移，用户 localStorage 旧快照无需清理。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 单元 / 契约（先红后绿） | 新增 `tests/test_map_mobile_fit_pinch.py`（10 例），先跑确认红；实现后跑 `python -m unittest tests.test_map_mobile_fit_pinch tests.test_map_interaction tests.test_viewer_css_dedup tests.test_map_canvas tests.test_map_block_drag tests.test_map_political_follow tests.test_ui_polish tests.test_readability_consistency` 与相关迁移测试 `tests.test_map_two_scale` | 紧凑边界与 CSS 断点一致、紧凑全图/单层/free `kx=ky`、桌面非紧凑不变、舞台高度公式与 DOM 幂等同步/清内联高、`mapPinchStep` 锚点不动/中点平移/`0.35–6` 限幅无迟滞/非紧凑保持 `kx/ky` 比、提示模板与 CSS、双指复用 `zoomMapBy` 限幅；既有交互/CSS/编排契约全绿 | 通过：先红确认（纯函数未实现与缺 CSS/模板共 7 failures + 3 errors），实现后新增 10 例全过；扩展回归组合 61 例及含 `test_map_two_scale` 的 63 例全部 OK；全量 CI 模式 `python -m unittest discover -s tests -v` 实测 `Ran 986 tests ... OK (skipped=2)`（EXIT=0） |
| 真实书与发布门禁 | 重建 `output/凡人修仙传`（开完整 `validate`）与 `demo` link（`--bg-image`）；跑 `validate.py` / `atlas_map.py audit`（凡人）与 `scripts/validate.py` / `scripts/build.py`（样例 `output/fictional`）；`CI=true GITHUB_ACTIONS=true python scripts/release_check.py`；`sync_version.py --check`、`sync_skills.py --check`；正式页抽 script 跑 `node --check` | 构建校验通过、审计警告不增加、发布预检 4.33.0 通过、副本零漂移、内联脚本语法全过 | 通过：凡人正式单文件与 demo 构建成功，凡人 `audit` 0 错误 7 警告（与基线完全一致），样例 `validate.py` 0 错误 2 警告、`build.py` 成功；`release_check.py` 输出 `OK 发布前检查通过（4.33.0）`；`sync_version.py --check` 与 `sync_skills.py --check` 均 OK（指纹 a4bd051f5ba1）；正式单文件页抽出的全部 3 段内联脚本 `node --check` 全过，正式页与 demo 均含新代码 |
| 浏览器真实触摸流与像素验收 | 用 stdlib CDP 客户端驱动 Chrome headless，每个场景开全新标签页（隔离触摸仿真与媒体查询状态），`Emulation.setDeviceMetricsOverride` 真 390×844 / 844×390 `mobile=True` + `Emulation.setTouchEmulationEnabled`（`pointer: coarse` 为 true），用 `Input.dispatchTouchEvent` 发送真实触摸流；另在 `dSF=1` 下对 `output/凡人修仙传` 改动前（HEAD 构建）与改动后桌面 1440×900 逐像素求差 | 紧凑竖屏舞台不再撑 465px 竖框且 `kx=ky`；双指缩放比例/锚点/中点平移精确，剩指续移不跳、不误开详情；轻点 5px 抖动仍打开、17.5px 慢拖不误开；编排第二指落定与同位置正常松手 0 差、随后双指只缩放画布不挪节点、导出含落定坐标；桌面与基线 0 像素差异、控制台无报错 | 通过：①竖屏初始舞台 `374×244.25`（原 `465.2`），`kx=ky=fitKx=fitKy=2.1625`、`x=y=14`，触屏提示 `inline` 显示双指文案、桌面提示 `none`；②非编排捏合指距 ×3.5 实测缩放 `3.5`、读数 `350%`、锚点误差 `(0.0, -0.0094)`px、中点平移精确 `(-25.0, 15.0)` 且 `kx` 不变、抬一指跳动 `0.0`、剩指续移精确 `(18.0, -10.0)`、抽屉未开、`errs=[]`；③5px 抖动轻点打开详情（true），17.5px 慢速拖动地图平移 10px 且不开详情（false）；④编排对照：第二指落定节点与正常松手差 **0.0**，双指缩放 1.8 倍且 `kx-ky=0`，双指期间节点位移 `0.0`、抬指跳动 `0.0`、剩指平移 `(-20.0, 12.0)`、节点附加位移 `0.0`、导出坐标差 `0.0`、未开详情、`errs=[]`；⑤横屏 844×390 舞台高 218（原 460 溢出）、`kx=ky=1.9` 居中、`errs=[]`；⑥桌面 1440×900 改动前后 1,296,000 像素中差异像素 **0**（diff bbox None）、`inlineH` 为空、桌面提示正常显示、`errs=[]`；肉眼截图确认横卷贴框完整不挤扁、放大后标签大而清晰；正式 `output/凡人修仙传/index.html` 与 `demo/index.html` 在 390 手机与 1440 桌面加载均就绪且比例符合预期 |
| 新装 skill 独立验证 | `pack_skill.py` 打包 zip 解压到临时目录，在无仓库的干净工作目录对 `output/fictional` 干净副本跑新装 skill 的 `validate.py`、`atlas_map.py audit`、`map_levels.py`、`build.py` | 新装 skill 独立可运行，打包模板含双指与紧凑取景代码且体积门禁通过 | 通过：4 条命令退出码全部 0，打出的 `out/index.html` 含 `mapPinchStep` 与 `mapCompactStageSize`；打包模板 `viewer.js` 与 `viewer.css` 含新代码与新 media 块，zip 体积约 1.95 MB（远低于 4 MiB 上限） |

## 7. 决策记录

- 2026-12-25：用户提出「移动端示意2d为啥那么扁，另外让移动端可以通过双指操作放大缩小」。完成代码与多视口浏览器实测，确认根因为 `mapFit` 2D 分支 `kx=stageW/CW, ky=stageH/CH` 非等比拉满 + `.map-stage` `flex:1; min-height:460px` 在手机竖屏撑成 0.8:1 竖框（横向相对设计比例压扁约 3.8 倍）、手机横屏溢出屏幕只露上半截；确认图谱已有可对齐的双指先例与地图唯一缩放入口 `zoomMapBy`。已生成 5 种候选取景在 390px 下的真实渲染并排对比图 `.tmp/map-fit-candidates/mobile-390-candidates.png`。创建本 WIP，进入 grill 第 1 轮（4 个决策点）。既有 ACTIVE `20261221-map-canvas-width` 的「100% = `kx=rect.width/W, ky=rect.height/H` 拉满舞台」约束本次需要在移动端突破，已在 grill 问题中向用户明示原因。
- 2026-12-25 grill 第 1 轮（4 问，用户全部选推荐项拍板）：
  1. 手机取景比例与舞台高度 → **B：1:1 等比贴框**（`kx=ky` 严格等比，舞台贴合内容宽高比、内边距贴框）。放弃 C（固定 320px 框上下留白）、D（2.4:1 横卷框约 179px）、A（3.03:1 设计横卷框约 147px）。已在提问中向用户出示 5 方案 390px 真实渲染地图框对比图（内联展示 + 文件 `.tmp/map-fit-candidates/mobile-stage-compare-cn.png`）。
  2. 生效范围 → **仅紧凑舞台，桌面不变**（紧凑条件宽 `<640` 或高 `<420` 的提问建议，落地时为避免手机横屏 `844×390` 宽度超 640 漏判，采用与 `60-map.css` 手机断点一致的 `max-width:800px` 或 `max-height:560px`，即 CSS `@media (max-width: 800px), (max-height: 560px)`；手机竖屏、横屏、768 竖板均覆盖，正常桌面 1280×485 舞台（窗口 1424×749）两条件均不满足保持不变；手机单层视图同样套用）。注：Q2 选项描述里举例的「宽 <640px 或高 <420px」为示意阈值，用户确认的是「仅紧凑舞台、桌面不变（覆盖手机竖屏/横屏与窄分屏）」这一范围原则；具体阈值数值 `800 / 560` 为实现侧选定（理由：手机横屏 `844×390` 的舞台高被 min-height 撑到 460，`420` 阈值抓不到其溢出），数值本身**未经用户单独确认**，在最终回复中单独列出请用户知悉，可一行调整。
  3. 编排模式双指 → **双指可用，先落定再缩放**（先正常结算当前拖动位置、不回弹、不触发打开详情，直到全抬手只缩放平移画布）。放弃「仅查看模式双指」「撤销当前拖动」。
  4. 触屏轻点阈值与提示 → **顺手修正**（触屏阈值 10px、鼠标不变；footer 按 `(pointer: coarse)` 显示「双指缩放 · 单指平移 · 轻点看详情」）。
- 2026-12-25 实现与实测补充记录（偏离/细化均已回写上文）：
  - **横屏全画布舞台高上限（实现补充）**：首次真机视口实测发现横屏 844×390 若只按舞台宽度反推 `fullCanvas` 舞台高会得 `522.4px`（超过 390px 视口高），故 `mapCompactStageHeight` 的 `fullCanvas` 分支在按宽反推高度基础上加视口高度上限 `max(170, round(vh*0.56))`（横屏实测舞台高 218px，`mapFit` 内部仍严格 `kx=ky` 等比居中于框内）；竖屏 390×844 结果不变（244.25px）。已补单测 `fullLandCap == 218`。
  - **编辑落定单点收口与触及测试迁移**：将原 `pointerup` 的 `mapDragStart` 编辑落定逻辑抽成 `mapSettleEditDrag()`，供松手与双指第二指落下共用。原代码该分支内有一句 `else if (!mapMoved && st.nodeId) activateMapNode(...)`——因 `mapDragStart` 仅在 `mapEditMode` 下创建（全仓 grep `mapDragStart =` 确认只有 `70-map-ui.js` 编辑分支两处赋值），该非编辑分支为不可达死代码；收口删除后既有 `tests/test_map_two_scale.py::test_click_routes_through_one_shell` 锁 `ui.count("activateMapNode(") == 3` 失败。按 AGENTS「新改动触及时顺手迁移、断言行为而非文案计数」将该断言迁移为：`activateMapNode(` 计数为 2（定义 + 轻点 `activateMapNode(mapPressNode.id)`），并显式断言 `mapSettleEditDrag` 函数体内不含 `activateMapNode(`（保证编辑落定永不弹详情）。迁移后全量 986 测试通过。
  - **CDP 真实触摸测试方法记录**：`Input.dispatchTouchEvent` 中 `touchStart` 传新增触点、`touchMove` 传全部活动触点、`touchEnd` 传**被抬起触点当前坐标**（传 `[]` 在无头模式下不会抬起触点，传错位置会残留活动触摸导致后续事件被吞）；同一标签页反复 `Page.navigate` 后触摸仿真与 `pointer: coarse` 容易残留前页状态，每个场景改用 `/json/new` 开新标签页测试后全部稳定精确通过。
