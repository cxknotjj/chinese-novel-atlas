# 张力曲线折线平滑与线条细化

| 项 | 内容 |
|---|---|
| 状态 | SUPERSEDED |
| 创建日期 | 2026-12-18 |
| 所属模块 | template |
| 需求来源 | 用户原话：「把折线搞的好看些」 |

## 1. 原始诉求

> 把折线搞的好看些

用户附节奏页曲线截图（单条逐章张力折线）：逐章直线段锯齿感强、线条偏细偏灰、折线下渐变面积偏淡，整体不够工笔细腻，要求美化折线视觉。

## 2. 目标与边界

**目标**

- 折线由直线段改为平滑三次插值曲线（PCHIP 保单调）：仍严格穿过每个章点（散点位置不变、仍在线），不产生超出相邻两点范围的过冲。
- 线条 1.2px/0.72 → 1.4px/0.85；下方面积渐变更柔和有层次（0.13 → 0.04@55% → 0）。
- 情绪散点半径桌面 2.3→2.4、窄屏 2.1→2.0，`fill-opacity` 0.86→0.9；爽菱形大小不变。
- 保持单条曲线、横向滚动、固定 Y 轴、情绪色带、钩子刻度、悬停 tooltip 字段不变。

**非目标**

- 不改数据、坐标几何、章宽、刻度、图例项与文案。
- 不重新引入均值线或其他第二条曲线；不改其他视图样式。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| 折线锯齿明显 | 原 `rawPath` 用 `M/L` 直连每章点；7px/章间距下折角密集 | 直线段连接造成生硬折角，平滑插值可改善而保留点在线上的约束 |
| 线条偏弱 | `rh-raw` `stroke-width="1.2"` `opacity="0.72"`；渐变仅 0.08→0 | 在浅色纸底上不够清晰、无层次 |
| 散点不突出 | `dotR` 2.3/2.1、opacity 0.86 | 提高半径与不透明度可读性更好 |

## 4. 方案

- `template/80-analysis.js`
  - 新增 `rhythmSmoothPath(xs, ys)`：PCHIP 切线计算 + 端点限幅（`edge()`），逐段输出三次贝塞尔 `C`；n=1 退化 `M`；不改变经过的原始点。
  - `svgLine()`：`rawPath = rhythmSmoothPath(rawXs, rawYs)`，`rawArea` 由同一平滑路径闭合到 `Y(0)`；渐变改为 0.13 → 0.04(55%) → 0；`rh-raw` stroke-width 1.4、opacity 0.85；`dotR` 2.4/2.0；dot `fill-opacity` 0.9。
- `tests/test_ui_visual_polish.py`：散点透明度断言 0.86→0.9；新增 `rhythmSmoothPath(xs, ys)` 与调用断言。
- 同步 skill 副本并重建 demo 与三本真实书。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| 平滑算法 | 保单调三次 Hermite（PCHIP） | 曲线无过冲、不超出相邻点张力范围；仍严格过点，点线对齐不破坏 | Catmull-Rom（可能过冲破 0–1 区间）、直线段（原锯齿） |
| 线条权重 | 1.4px/0.85 ink-2 | 在浅纸底清晰，仍保持发丝线克制感 | 加粗到 2px（变粗重）、保留 1.2/0.72（偏弱） |
| 面积渐变 | 0.13 → 0.04@55% → 0 | 上浓下淡有水墨晕染层次 | 保持 0.08 单段（偏平） |

## 5. 影响范围、风险与回滚

- 影响：`template/80-analysis.js`、`tests/test_ui_visual_polish.py`、同步后的 `skills/novel-atlas/template/`、重建的 demo 与三本真实书。
- 保持不变：几何、数据、图例项、交互、其他视图。
- 主要风险：平滑后在密集数据处视觉变化（但过点不变）；2283 章路径字符串体积略增（约 +137KB，页面 4.6MB→ 仍 6.3MB 级别，可接受）。
- 回滚：单提交内改动，`git revert` 后同步并重建页面。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 相关契约 | `python -m unittest tests.test_ui_visual_polish tests.test_ui_polish tests.test_viewer_css_dedup tests.test_readability_consistency tests.test_rhythm_chapter_sort tests.test_pager_page_size -v` | 通过 | 通过：Ran 25 tests in 0.548s, OK |
| 全量单测 | `python -m unittest discover -s tests -v` | 通过 | 通过：Ran 833 tests in 136.4s, OK |
| 真实渲染 | Chrome 无头 demo 1440 滚动中段 + 悬停截图；查看蛊真人 2283 章 | 曲线平滑、过点、层次柔和、无报错 | 通过：demo 截图为平滑过点曲线、渐变上浓下淡；`rawLines:1`/`meanLines:0`，悬停「第 165 章 · 夜遇 张力 0.8 · 紧张 · 有钩子」；蛊真人曲线同样平滑（`dLen:86248`）且 `errs:[]` |
| 产物重建 | 重建 demo 与三本真实书；`python scripts/sync_skills.py --check` | 通过 | 通过：demo 581.9 KB、凡人 3840.3 KB、蛊真人 6333.2 KB、遮天 2445.1 KB；skill 指纹一致（`c0ff7381e7bf`） |

## 7. 决策记录

- 2026-12-18：折线改 PCHIP 平滑且保持穿过每章点，散点仍在线上；同步微调线宽/透明度/渐变/散点尺寸。
- 2026-12-18：替代 `design/template/20261218-rhythm-single-curve.active.md`（单曲线、无均值线与滚动布局不变，仅呈现方式平滑化）。
- 2026-12-18：被 `design/template/20261218-rhythm-drag-pan.active.md` 替代——平滑插值/单曲线/隐藏滚动条条款继续有效，新增鼠标按住左右拖动平移与拖动提示。
