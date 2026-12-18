# 版图每行据点清单默认折叠

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-18 |
| 所属模块 | template |
| 需求来源 | 用户 2026-12-18 晚反馈（附版图页截图）：版图表格里每个势力的据点地名签全部铺开，要求这些据点默认折叠 |

## 1. 原始诉求

> 版图界面的这些据点默认折叠。

版图页每个势力行在「据点」列铺出全部据点按钮（地名 + 首现章），一个势力十几个甚至几十个据点时，整张表被拉成清单墙。附加卡（交界与共管 / 未归属 / 势力关系摘录）此前已默认折叠，这轮把行内据点清单也收起来，只留一个可点开的摘要。截图见用户消息。

## 2. 目标与边界

**目标**

- `template/viewer.html` 的 `tpl-power-row`：第二列改为 `<td class="power-places-cell">` + 原生 `<details class="power-places-fold">`（不带 `open`），摘要 `.power-places-sum` 由渲染填入「据点 N 处」，内部保留 `.power-places` 容器。
- `template/80-analysis.js` 的 `renderPower`：有据点时写摘要文本并照旧铺 `.power-place` 按钮；无据点时移除折叠控件，直接显示原「未记录据点（数据缺口）」文案。
- `template/82-theme-stage.css`：折叠摘要样式对齐 `.power-extra-card`（朱砂 `＋` / 展开后 `－`、宋体小字、细线风格，无新底色/圆角），焦点可见描边。
- 同步 `skills/novel-atlas/template/` 副本，重建 `demo/index.html`（《凡人修仙传》，link 形态 + 原有整页背景图）。
- 更新 `README.md` / `README_EN.md` 功能速览、`docs/功能文档.md` §7、`template/README.md` 的折叠约定；`tests/test_ui_visual_polish.py` 加结构断言。

**非目标**

- 不改据点数据、归属规则、分页、筛选、排序、`openPlace` 跳转行为。
- 不改附加卡（`.power-extra-card`）的折叠实现与文案。
- 不保存跨重渲染的展开状态（切筛选 / 翻页后重新渲染回到默认折叠，与「默认折叠」要求一致）。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| 版图表格第二列铺开全部据点按钮 | `template/viewer.html` `tpl-power-row` 原为 `<td><div class="power-places"></div></td>`；`template/80-analysis.js` `renderPower` 逐个 append `placeChip(pl)` | 行内明细没有折叠层，据点多的行把整行撑很高 |
| 附注卡已有折叠先例 | `82-theme-stage.css` `.power-extra-card summary::before` 朱砂 `＋`/`－`；`tests/test_pager_page_size.py` 锁默认无 `open` | 行内折叠沿用同一套 native `<details>` + 朱砂小记，不另造控件 |
| 无据点行需要保留数据缺口提示 | 原代码无据点时 `placesHost.append(gapNode('未记录据点（数据缺口）'))` | 折叠的是「有据点」的清单；缺口行直接删除折叠控件显示原提示 |

## 4. 方案

1. `template/viewer.html`：`tpl-power-row` 第二列改为 `.power-places-cell` 包裹 `<details class="power-places-fold"><summary class="power-places-sum"></summary><div class="power-places"></div></details>`。
2. `template/80-analysis.js`：`renderPower` 内有据点时设摘要 `据点 ${r.places.length} 处` 并 append 据点签；无据点时 `fold.remove()` 后把 gap 文案 append 到 cell。
3. `template/82-theme-stage.css`：`#power .power-places-fold summary` 使用宋体 14px / `--ink-2`、`inline-flex` 基线对齐、去原生 marker，`::before` 朱砂 `＋`、`[open] summary::before` 改 `－`，展开时摘要下留 7px；`:focus-visible` 朱砂 1px 描边。
4. 测试：`tests/test_ui_visual_polish.py` 断言行模板用无 `open` 的 details、存在 `.power-places-sum`、渲染写入摘要与无据点移除分支、CSS `＋`/`－` 两态。
5. 文档：README 功能速览版图条、README_EN Faction map 条、功能文档 §7 版图条补「每行据点清单默认折叠」；template/README.md 控件风格新增「折叠明细」约定。
6. 验证：同步 skill、重建 demo，1440 / 390 截图并验证展开态；全量单测。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| 折叠载体 | 原生 `<details>` / `<summary>`（无 `open`） | 与附注卡一致，键盘可达、无需额外 JS 状态 | 自定义 div + aria-expanded（多一套状态） |
| 摘要文案 | `据点 N 处` | 手机端表头隐藏后仍自解释；桌面与上方微条并存是可接受的冗余 | 只显示「展开」二字（手机端无上下文） |
| 无据点行 | 不放 details，直接显示原数据缺口文案 | 缺口提示不是可展开清单 | 折叠一个空的 details |
| 展开状态 | 不跨重渲染保存 | 需求是「默认折叠」；避免新增状态与筛选交互耦合 | localStorage / Set 记忆展开行 |

## 5. 影响范围、风险与回滚

- 影响：`template/viewer.html`、`template/80-analysis.js`、`template/82-theme-stage.css`、`template/README.md`、`README.md`、`README_EN.md`、`docs/功能文档.md`、`tests/test_ui_visual_polish.py`、同步副本 `skills/novel-atlas/template/*`、`demo/index.html`（及 `demo/atlas-web/core.js`）、`skills/novel-atlas/_VENDORED.md`。
- 兼容：`[data-power-place]` 按钮仍在 DOM 内，点击委托绑定不受折叠影响；`openPlace` / `select` 行为不变。
- 风险：误写 `open` 默认展开，或手机端摘要太宽换行 → 有测试锁默认无 `open`，桌面 1440 与手机 390 截图核对。
- 回滚：单次提交，`git revert`。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 结构契约 | `python -m unittest tests.test_ui_visual_polish -v` | 行模板无 `open`、摘要/缺口分支与 `＋`/`－` 样式断言通过 | 通过（Ran 2 tests, OK） |
| 真实渲染 | 无头 Chrome 打开 `demo/index.html#power`（1440 / 390） | 行内只显示「＋ 据点 N 处」，无展开的据点签；首行点开后显示「－」与完整据点清单 | 通过：1440 各行折叠为「＋ 据点 N 处」（无据点行直接显示缺口）；注入 `open` 后首行「－ 据点 17 处」展开 17 个据点签；390 移动端行内为「＋ 据点 17 处」单行；控制台无报错 |
| 全量单测 | `python -m unittest discover -s tests -v` | 全部通过 | 通过：Ran 845 tests, OK |
| 副本与版本 | `python scripts/sync_skills.py --check`、`python scripts/sync_version.py --check` | 一致 | 通过（skill 指纹 `0bc120f24de4`，版本 4.16.0 一致） |

## 7. 决策记录

- 2026-12-18：用户要求版图界面据点默认折叠，需求明确无边界分歧；按仓库规范用 native `<details>` 对齐已折叠的附注卡，不保存跨重渲染展开态。
- 2026-12-18：本轮未新增或替代既有方案；与 `20261218-bg-image-right-dock.active.md` 等无关。
