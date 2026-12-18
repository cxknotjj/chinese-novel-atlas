# 张力曲线收敛为单条逐章折线，移除 20 章均值线

| 项 | 内容 |
|---|---|
| 状态 | SUPERSEDED |
| 创建日期 | 2026-12-18 |
| 所属模块 | template |
| 需求来源 | 用户原话：「你为啥搞了两套曲线」 |

## 1. 原始诉求

> 你为啥搞了两套曲线

用户附节奏页截图：画面上同时有一条带情绪散点的锯齿折线和一条平滑的深色曲线，质疑为何出现两条线。上一轮为让散点与曲线对齐，新增了 `rh-raw` 逐章折线，同时保留了最初需求中的 20 章滑动均值 `rh-mean` 作为趋势参照，导致两套曲线并存、观感冗余。

## 2. 目标与边界

**目标**

- 只保留一条曲线：逐章张力折线 `rh-raw`（散点落在其顶点上），移除 20 章均值折线 `rh-mean` 及其渐变面积改挂到逐章折线下（更浅的 0.08 渐变）。
- 移除 `rhythmMean()`、图例「20 章均值」项、tooltip 的「均值」字段。
- 保持横向滚动、按章拉宽、固定 Y 轴、情绪色散点/色带、钩子刻度、十字线等既有规律不变。

**非目标**

- 不改 `rhythmGeometry` 的滚动布局与章宽（7/6px）、不删 `rhythmXTicks`。
- 不改 `EMOTION_COLOR`、`平` 不画点、爽菱形、情绪带规则。
- 不改数据与章节列表。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| 两套曲线并存 | `template/80-analysis.js` 同时输出 `rh-raw` 与 `rh-mean`；`rhythmLegend()` 列「逐章张力」与「20 章均值」 | 上一轮对齐散点的解法（新增逐章折线）未删除旧的均值折线；两者职责重叠 |
| 均值是旧需求残留 | 最初需求要求「20 章滑动均值折线 + 原始散点」，但散点对齐问题被改为逐章折线后均值成为第二条线 | 均值只作趋势参照，属可删冗余 |
| 悬停提示同时含两个值 | tooltip 文案 `张力 X · 均值 Y · …` | 同样造成两套数值的困惑 |

## 4. 方案

- `template/80-analysis.js`：删除 `rhythmMean()`；`svgLine()` 删 `meanPath/meanArea` 与 `rh-mean` path，`rawArea` 由 `rawPath` 闭合到 `Y(0)`（渐变 0.10 → 0.08），`rh-raw` 线条改用 `--ink-2` / 1.2px / 0.72 作唯一曲线；`bindRhythmChart()` 去均值、tooltip 改为「张力 · 情绪 · 钩子」；`rhythmLegend()` 删「20 章均值」项。
- `template/82-theme-stage.css`：删除 `i.rl-mean` 色例样式。
- `tests/test_ui_visual_polish.py`：删除均值断言，改为断言 `rhythmMean`/`rh-mean`/`rl-mean` 均不存在、`rh-raw` 唯一、`rawArea` 存在；demo 标记 `rhythmMean` 换 `rh-raw`。
- 同步 skill 副本并重建 demo 与三本真实书页面。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| 两套曲线留哪条 | 留逐章折线 `rh-raw` | 情绪散点落在其顶点，点与线天然对齐；均值线只是趋势参照，造成「两套曲线」困惑 | 留均值删逐章线（散点又会与线对不上） |
| 面积填充 | 改挂在逐章折线下，浅 0.08 渐变 | 保留版面下沿的水墨晕染，不显得空旷；避免用面积暗示均值 | 去掉填充（画面显空） |
| tooltip | 只报逐章张力 + 情绪 + 钩子 | 与单条曲线语义一致 | 保留均值字段（信息冗余） |

## 5. 影响范围、风险与回滚

- 影响：`template/80-analysis.js`、`template/82-theme-stage.css`、`tests/test_ui_visual_polish.py`、同步后的 `skills/novel-atlas/template/`、重建的 demo 与三本真实书。
- 保持不变：横向滚动容器、章宽、刻度、情绪色带/散点、钩子刻度、悬停十字线定位。
- 主要风险：低；折线略密但随滚动可逐章查看。旧「均值」语义不再存在，需在方案和回复中说明。
- 回滚：单提交内改动，`git revert` 后同步并重建页面。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 相关契约 | `python -m unittest tests.test_ui_visual_polish tests.test_ui_polish tests.test_viewer_css_dedup tests.test_readability_consistency tests.test_rhythm_chapter_sort tests.test_pager_page_size -v` | 通过 | 通过：Ran 25 tests in 0.547s, OK |
| 全量单测 | `python -m unittest discover -s tests -v` | 通过 | 通过：Ran 833 tests in 135.0s, OK |
| 真实渲染 | Chrome 无头 demo 1440 滚动到中段 + 悬停 | 仅一条带点折线、无均值线、tooltip 无均值 | 通过：`rawLines:1`、`meanLines:0`；图例 9 项（爽…平、逐章张力、逐章情绪带、钩子章）；滚动 640px 后悬停得「第 165 章 · 夜遇 张力 0.8 · 紧张 · 有钩子」；截图确认单条折线过散点顶点、面积填充在折线下；`errs:[]` |
| 产物重建 | 重建 demo 与三本真实书；`python scripts/sync_skills.py --check` | 通过 | 通过：demo 580.4 KB、凡人 3838.8 KB、蛊真人 6331.7 KB、遮天 2443.6 KB；skill 指纹一致（`c5037acad380`） |

## 7. 决策记录

- 2026-12-18：用户质疑「两套曲线」，确认保留逐章折线为唯一曲线，移除 20 章均值线及其图例与悬停字段；面积填充改挂逐章折线。
- 2026-12-18：替代 `design/template/20261218-rhythm-chart-scroll.active.md`（横向滚动、按章拉宽、固定 Y 轴、点线对齐条款继续有效；均值线条款作废）。
- 2026-12-18：被 `design/template/20261218-rhythm-smooth-curve.active.md` 替代——单曲线/无均值线/滚动布局条款继续有效，曲线改为 PCHIP 平滑并微调线宽、渐变与散点尺寸。
