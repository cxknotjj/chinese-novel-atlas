# 张力曲线按章拉宽并横向滚动，逐章折线让点与曲线对齐

| 项 | 内容 |
|---|---|
| 状态 | SUPERSEDED |
| 创建日期 | 2026-12-18 |
| 所属模块 | template |
| 需求来源 | 用户原话：「这些点和曲线完全对不上啊，如果你觉得空间不够展示可以把它可设为滑动的啊」 |

## 1. 原始诉求

> 这些点和曲线完全对不上啊，如果你觉得空间不够展示可以把它可设为滑动的啊

用户附节奏页截图：曲线是 20 章滑动均值，情绪散点分布在上下，悬停提示显示某章「张力 0.5」而该处均值线约 0.65；散点与平滑曲线看起来完全对不上。要求把图改为可横向滑动，拉开空间让点与曲线对得上。

## 2. 目标与边界

**目标**

- 新增逐章张力折线 `rh-raw`（连接每章点），情绪散点落在该折线顶点上，点与线精确对齐；20 章均值保留为趋势参照线。
- 曲线按章宽拉宽（桌面 7px/章、窄屏 6px/章），放入横向滚动容器 `.rh-scroll`；左侧 Y 刻度列固定不随滚动消失；X 轴按跨度生成多档章号刻度（含竖向虚线）。
- 悬停 tooltip 同时给出逐章张力与 20 章均值，说明两条线各是什么；最近章查找改为按章号二分（兼容章号不连续）。
- 滚动位置在翻页/换排序重建曲线时保留；可滚动时显示「左右滑动查看全书 · 共 N 章」提示。

**非目标**

- 不改数据与均值窗口（20 章）；不改情绪色板（`EMOTION_COLOR`）与「平」不画点、爽用菱形的规则。
- 不改章节列表分页/排序逻辑，不新增依赖。
- 只让曲线横向滚动，不让图例、指标卡或整个节奏视图横向滚动。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| 点与曲线对不上 | 原 `svgLine()` 既画每章散点 `rh-dot`，又把 `rhythmMean(20)` 画成主线；800 章压在约 1100px 宽内每章约 1.4px | 曲线是滑动均值，散点是逐章原始值，几何上不可能重合；密度太高使点无法定位到章 |
| 悬停数字与线不符 | 截图 tooltip「第 37 章 · 张力 0.5」处均值线约 0.65 | tooltip 只给逐章张力，没说明均值，用户在拿两者对比 |
| 空间足够时点能对上 | 章节按章号升序（凡人 1..800 连续、蛊真人 1..2283 连续；fictional 章号不连续） | 需要按章号拉宽并支持滚动，同时悬停定位不能再用索引线性近似 |
| 无滚动先例但样式有 | `70-analysis.css` 的 `.power-wrap`/`.gantt` 已有 `overflow-x: auto` | 沿用同一横向滚动模式 |

## 4. 方案

- `template/80-analysis.js`
  - `rhythmGeometry()`：不再用固定 W；按 `perCh`（桌面 7 / 窄屏 6）算 `W = max((maxC-minC)*perCh + PAD*2, 窄屏 330 / 桌面 1180)`；`PAD/TOP/BOT` 分离，`Y(t)` 在 `[TOP, H-BOT]` 映射；返回 `PAD/TOP/BOT/perCh`。
  - `orderedChapters()`、`rhythmMean(win)` 按章号升序；`rhythmXTicks()` 取 1/2/5/…/5000 档位使跨度不超过 10 段，端点补齐。
  - `svgLine()`：新增 `rh-raw` 逐章折线（连接所有章点）；散点（非平、爽菱形）仍按情绪聚合 path，落在 `rh-raw` 顶点上；横向网格/竖向刻度虚线；SVG 写死像素宽高放进滚动区。
  - `bindRhythmChart()`：章号→最近章用二分查找；tooltip 改为「张力 X · 均值 Y · 情绪 · 钩子」。
  - `renderRhythm()`：曲线改为 `<div class="rh-chart"><div class="rh-yaxis">…</div><div class="rh-scroll">svg</div></div>`；Y 刻度由 JS 绝对定位放入 `.rh-yaxis`；恢复 `rhythmScrollX`；可滚动时追加 `.rh-scroll-hint` 并监听 scroll 记录位置。
  - `rhythmLegend()`：增加「逐章张力」线形色例。
- `template/82-theme-stage.css`：新增 `.rh-chart` 弹性行、`.rh-yaxis` 固定刻度列、`.rh-scroll` 横向滚动、`.rh-scroll-hint`、`i.rl-raw` 色例样式。
- `tests/test_ui_visual_polish.py`：改为断言 `rh-raw`、`rh-scroll`、`rh-yaxis`、滚动提示、滚动位置保留、tooltip 均值、章号刻度、散点透明度 0.86；并检查 CSS 滚动区规则。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| 点与曲线如何对齐 | 增加逐章折线，散点落顶点；均值降为趋势参照 | 用户预期「点和曲线对得上」；tooltip 同时给两个值避免误读 | 只留均值线（点仍在上下散落） |
| 展示空间 | 横向滚动，每章 7px（窄屏 6px） | 800 章 5600px、2283 章 16000px，点间距足够；用户认可滚动 | 继续压成单屏（每章 1.4px 看不清） |
| Y 轴可读性 | 独立固定 `.rh-yaxis` 列 + SVG 内不放 Y 文字 | 滚动后刻度不丢，比 sticky 叠层简单稳定 | SVG 内文字（滚动即消失） |
| 滚动位置 | 模块级 `rhythmScrollX` 保留 | 换排序/翻页重建曲线不跳回开头 | 每次重建归零 |

## 5. 影响范围、风险与回滚

- 影响：`template/80-analysis.js`、`template/82-theme-stage.css`、`tests/test_ui_visual_polish.py`、同步后的 `skills/novel-atlas/template/`、重建的 demo 与三本真实书页面。
- 保持不变：数据结构、`EMOTION_COLOR` 色板、20 章均值算法、章节列表分页排序、其他视图。
- 主要风险：宽图渲染性能（2283 章 SVG path 仍为每条情绪/每层一条 path）；滚动时左缘章号文字被裁切（正常滚动图表现象）；窄屏触屏拖动与 pointermove 并存（未阻止默认滚动）。缓解：截图与交互实测。
- 回滚：单提交内改动，`git revert` 后 `sync_skills.py --prune` 并重建页面。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 相关契约 | `python -m unittest tests.test_ui_visual_polish tests.test_ui_polish tests.test_viewer_css_dedup tests.test_readability_consistency tests.test_rhythm_chapter_sort tests.test_pager_page_size -v` | 通过 | 通过：Ran 25 tests, OK |
| 全量单测 | `python -m unittest discover -s tests -v` | 通过 | 通过：Ran 833 tests in 138.8s, OK |
| 真实渲染 | Chrome 无头：demo 1440 起始/中段/滚动后悬停、demo 390、蛊真人 1440；核对点线对齐、tooltip、翻页保留滚动 | 正常、无报错 | 通过：demo 1440 SVG 宽 5661 / 可视 1210（可滚），起始与中段截图确认散点均落在 `rh-raw` 逐章折线顶点、均值线独立可辨；滚动 2300px 悬停得「第 411 章 · 张力 0.55 · 均值 0.63 · 爽 · 有钩子」，翻页重建后 `scrollLeft` 仍为 2300；mobile 390 SVG 宽 4838 / 可视 312，Y 刻度固定；蛊真人 1440 SVG 宽 16042 / 可视 1210；全部 `errors: []` |
| 产物重建 | 重建 demo 与三本真实书；`python scripts/sync_skills.py --check` | 通过 | 通过：demo 581.3 KB、凡人 3839.7 KB、蛊真人 6332.7 KB、遮天 2444.5 KB；skill 指纹一致（缺 0 · 旧 0 · 余 0） |

## 7. 决策记录

- 2026-12-18：确认「对不上」根因是散点为逐章张力、主线为 20 章滑动均值叠在 1.4px/章的高密度画布上；按用户建议改为横向滚动并按章宽拉宽。
- 2026-12-18：新增 `rh-raw` 逐章折线作为散点依附线，均值线保留并标注；tooltip 同时输出逐章张力与均值。
- 2026-12-18：替代 `design/template/20261218-rhythm-emotion-dots.active.md`（情绪色/色带方案继续有效，曲线几何与悬停交互由本方案接管）。
- 2026-12-18：被 `design/template/20261218-rhythm-single-curve.active.md` 替代——移除 20 章均值线与对应图例/悬停字段，唯一曲线为逐章张力折线；横向滚动、按章拉宽、固定 Y 轴、情绪色带与散点等条款继续有效。
