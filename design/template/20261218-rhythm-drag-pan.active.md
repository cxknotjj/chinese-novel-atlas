# 张力曲线支持按住左右拖动平移

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-18 |
| 所属模块 | template |
| 需求来源 | 用户原话：「现在让张力能够被左右拖动，因为不这样的话，无法查看其他章节的情况。」 |

## 1. 原始诉求

> 现在让张力能够被左右拖动，因为不这样的话，无法查看其他章节的情况。

隐藏滚动条后，桌面鼠标用户只能看到首屏章节，没有明显的横向平移手段，查看后面章节不便。要求曲线支持按住左右拖动来平移。

## 2. 目标与边界

**目标**

- `.rh-scroll` 支持鼠标左键按住横向拖动平移：`pointerdown` 记录起点与 `scrollLeft`，位移超过 3px 进入拖动并 `scrollLeft = startLeft - dx`；`setPointerCapture` 保证移出元素仍跟手；`pointerup/pointercancel` 结束。
- 拖动时隐藏悬停十字线/浮层，光标 `grab → grabbing`；松手后恢复悬停交互。
- 拖动不改变滚动位置保留逻辑（scroll 监听继续更新 `rhythmScrollX`）；简单点击不产生位移。
- 触摸设备沿用原生横向滑动，不被鼠标拖动逻辑拦截（按 `pointerType === 'mouse'` 过滤）。
- 底部提示文案改为「按住左右拖动查看全书 · 共 N 章」。

**非目标**

- 不改曲线几何、数据、平滑算法、图例、刻度、tooltip 内容。
- 不恢复滚动条；不引入惯性/减速动画或缩放功能。
- 不改其他视图或图表。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| 隐藏滚动条后无可拖拽把手 | 上轮 CSS `.rh-scroll` 设置 `scrollbar-width:none` 与 `::-webkit-scrollbar{display:none}` | 只有触摸滑动或横向滚轮可用，桌面鼠标难查看后段章节 |
| 已有滚动容器与 scroll 记录 | `renderRhythm` 在可滚动时挂 scroll 监听更新 `rhythmScrollX` 并追加 `.rh-scroll-hint` | 只需在 `.rh-scroll` 上补鼠标拖动平移即可复用现有状态 |
| 悬停与拖动冲突 | `bindRhythmChart` 的 `pointermove` 会持续显示十字线/浮层 | 拖动期间需收起浮层，否则 tip 跟随乱跳；拖动用 pointer capture 后 svg 不再收到 move |

## 4. 方案

- `template/80-analysis.js`
  - `bindRhythmChart()` 末尾返回 `hide` 函数。
  - `renderRhythm()` 可滚动分支：提示文案改「按住左右拖动查看全书 · 共 N 章」；为 `.rh-scroll` 注册 `pointerdown/pointermove/pointerup/pointercancel`：仅 `pointerType==='mouse'` 且左键；`pointerdown` 调 `hideTip()`、加 `is-dragging`、`setPointerCapture`、`preventDefault`；`pointermove` 位移 ≥3px 才生效并 `scrollLeft = startLeft - dx`；结束移除 `is-dragging` 并释放捕获。
- `template/82-theme-stage.css`：`.rh-scroll` 加 `cursor: grab`；`.is-dragging` 加 `cursor: grabbing`；svg 加 `user-select: none`。
- `tests/test_ui_visual_polish.py`：断言提示文案、`setPointerCapture`、`scrollLeft = startLeft - dx`、`is-dragging`、`cursor: grab`/`grabbing`。
- 同步 skill 副本并重建 demo 与三本真实书。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| 拖动实现 | Pointer Events + `setPointerCapture` + 手动改 `scrollLeft` | 不依赖原生可拖内容，鼠标/笔统一，移出可视区仍跟手 | scrollbar 恢复（用户已要求隐藏）、仅 shift+滚轮（不直观） |
| 触摸 | 仅对 `pointerType==='mouse'` 接管 | 保留手机原生横向滑动惯性，不与拖动冲突 | 所有指针一视同仁（手机滑动手势被覆盖/冲突） |
| 悬停浮层 | 拖动开始时 `hideTip()` | 避免十字线/提示跟随拖动乱闪 | 不处理（拖时 tip 残留乱跳） |
| 起拖阈值 | 3px | 避免单击查看时误判拖动 | 0px（任何微动都算拖） |

## 5. 影响范围、风险与回滚

- 影响：`template/80-analysis.js`、`template/82-theme-stage.css`、`tests/test_ui_visual_polish.py`、同步后的 `skills/novel-atlas/template/`、重建的 demo 与三本真实书。
- 保持不变：曲线平滑/单曲线、数据、坐标、滚动位置保留、触摸滑动、其他视图。
- 主要风险：pointer capture 期间依赖 svg 的悬停监听不触发（预期行为，松手后恢复）；拖动后 `scrollLeft` 改变会触发 scroll 监听记 `rhythmScrollX`（预期）。
- 回滚：单提交内改动，`git revert` 后同步并重建页面。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 相关契约 | `python -m unittest tests.test_ui_visual_polish tests.test_ui_polish tests.test_viewer_css_dedup tests.test_readability_consistency tests.test_rhythm_chapter_sort tests.test_pager_page_size -v` | 通过 | 通过：Ran 25 tests in 0.515s, OK |
| 全量单测 | `python -m unittest discover -s tests -v` | 通过 | 通过：Ran 833 tests in 135.1s, OK（首跑因测试补丁漏引号 SyntaxError 后已修） |
| 真实渲染 | Chrome 无头 demo 1440：按住左键向左拖 260px 后核对 scrollLeft、光标、tip 收起/恢复，单击不位移 | 正常、无报错 | 通过：拖动中 `scrollLeft:260`、`cursor:grabbing`、`is-dragging`、`tipHidden:true`；松手后恢复 `cursor:grab` 且悬停显示「第 85 章 · 死契血斗 张力 0.8 · 紧张 · 有钩子」；单击位移 0 |
| 产物重建 | 重建 demo 与三本真实书；`python scripts/sync_skills.py --check` | 通过 | 通过：demo 583.3 KB、凡人 3841.7 KB、蛊真人 6334.6 KB、遮天 2446.5 KB；skill 指纹一致（`f0ad8e712c49`） |

## 7. 决策记录

- 2026-12-18：用户要求曲线可左右拖动查看其他章节；采用鼠标左键拖拽平移（Pointer Events + pointer capture），触摸保留原生滑动，拖动时收起浮层，提示文案同步改为按住拖动。
- 2026-12-18：替代 `design/template/20261218-rhythm-smooth-curve.active.md`（单曲线、平滑插值、隐藏滚动条等既有条款继续有效，新增拖动平移交互）。
