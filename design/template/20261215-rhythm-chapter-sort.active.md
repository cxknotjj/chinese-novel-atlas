# 节奏页章节明细支持排序切换，默认章号正序

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-15 |
| 所属模块 | template |
| 需求来源 | 用户原话：「修改一下节奏页面的章节明细排序，添加排序方式，默认按照章节排序，先建方案再实施」 |

## 1. 原始诉求

> 修改节奏页面「章节明细」的排序：当前固定按张力从高到低，用户希望默认按章节顺序排列，并提供可切换的排序方式。先建方案、grill 澄清后再写代码。

背景：节奏页是单文件档案 `index.html` 的一个视图，「章节明细」以每页 30 条的卡片列表展示已分析章节，点击行打开章节详情面板。改动前排序写死为张力降序，按页浏览时章号跳跃，不符合「从前往后看」的直觉。

## 2. 目标与边界

**目标**

- 章节明细默认按章号升序（`ch` 从小到大）排列。
- 标题行提供排序下拉，保留原有「张力高→低」视角。
- 切换排序后分页重置到第 1 页；排序只影响列表顺序，不影响统计指标、张力曲线与章节详情。
- 排序状态在翻页、打开详情面板等交互后不丢失；刷新页面回到默认章号序。

**非目标**

- 不改张力曲线图本身的点位、配色与横轴。
- 不改章节数据结构、`chapters.json` 字段与后端 `slices.py` 投影；排序纯前端完成。
- 不做章节筛选、搜索、分页大小调整。
- 不改其他页面（境界、伏笔、地点等）的排序。
- 字数 / 钩子优先 / 章号倒序等额外排序键本次未获确认，不实现；排序器已留扩展点，后续追加只需加选项与一个分支。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| 明细固定张力降序 | 改动前 `template/80-analysis.js:229` 为 `CHAPTERS.slice().sort((a, b) => b.tension - a.tension)` | 排序键写死，无状态、无控件。 |
| 分页基于排序后的数组 | `80-analysis.js` 中 `chPages` 与 `pageCh` 都由排序结果切片；`CH_PAGE_SIZE = 30` | 替换排序函数即可，分页器自动跟随；切换时必须把 `chPage` 归零。 |
| 标题副文案写死「按张力排序」 | 改动前 `80-analysis.js:259-260` 写入 `按张力排序 · 第 X / Y 页` | 排序方式改由下拉自身表达，副文案只留页码。 |
| 模板没有排序控件位 | `template/viewer.html` 的 `tpl-rhythm-page` 中「章节明细」`h2` 后直接是 `.ch-list` 与 `.rhythm-pager` | 在 `h2` 内加 `select.ch-sort`；沿用项目原生 `<select>` 先例（`#groupFilter`、`#mapLayerSel`、`#mapSliceSel`）与 CSS 变量。 |
| 行内可排序字段齐全 | `references/schema.md:467-473`：`words` int、`hook` string、`hook_type` / `emotion` 枚举、`tension` 0–1；`output/遮天/atlas/chapters.json` 实测含全部字段 | 章号、张力可直接排序；`emotion` 是无序枚举，不适合做排序主键。 |
| 前端测试为 Python 静态断言 + 可选 node 执行 | `tests/test_mobile_graph_legend.py:14-32` 同时读 `template/` 源模块与 `skills/novel-atlas/template/viewer.js` 合并产物；`tests/_map_viewer_harness.py` 已有用 node 跑截取 JS 纯逻辑的先例，本机 node v22.23.2 | 新测试照此双副本模式，并真实执行排序器。 |
| 本地状态持久化先例只用于用户数据 | `template/30-views.js:321-324`、`00-foundation.js:25,810`、`10-graph.js:246-276` 均带 try/catch 与按书 key | 用户明确选择「仅本次浏览」，不引入 localStorage。 |
| 模板改动需同步与重建 | `scripts/sync_skills.py` 把模板合并/同步进 `skills/novel-atlas/template/`；`build.py` 把模板与数据内联成单文件 HTML | 改后跑 sync、全量测试、真实 build 与干净包重装。 |

事实与推断：

- 「按照章节排序」按章号从小到大实现；用户未要求倒序。
- 排序在已加载的 `CHAPTERS` 上进行；章节域懒加载完成后才渲染节奏页，抽样 / 部分分析场景下排序范围就是当前已加载章节，不引入额外请求。

## 4. 方案

改动三个源文件，全部在渲染层：

1. `template/80-analysis.js`
   - 模块级新增 `let chSort = 'ch'`（会话内状态，不持久化）与纯函数 `sortChapters(list, mode)`：`ch` 按 `ch` 升序；`tension` 按 `tension` 降序，同值退回 `ch` 升序；内部先 `slice()`，不改原数组。
   - `renderRhythm()` 用 `sortChapters(CHAPTERS, chSort)` 替换写死排序；标题副文案改为仅 `第 X / Y 页`。
   - 每次渲染后同步下拉选中值并绑定 `change`：更新 `chSort`、`chPage = 0`、重渲染。翻页与详情面板不修改 `chSort`，因此排序保持。
2. `template/viewer.html`：「章节明细」`h2` 内新增 `select.ch-sort`，选项 `ch`（章号 1→N，默认）与 `tension`（张力高→低），带 `aria-label`。
3. `template/viewer.css`：新增 `#rhythm .ch-sort` 样式，`margin-left:auto` 贴右，复用 `--line` / `--ink-2` 等变量；窄屏沿用 `h2` 既有 `flex-wrap`，不另加断点。

新增 `tests/test_rhythm_chapter_sort.py`：

- 双副本（`template/` 与 `skills/novel-atlas/template/`）断言控件、默认值、排序调用、切换重置页码、旧文案移除。
- 用 node 执行从源码截取的 `sortChapters`，覆盖正序、张力降序、同值章号兜底、原数组不被修改。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| 排序选项集合 | 本次只做「章号 1→N（默认）」「张力高→低」两项 | 用户明确要章号序；张力是改动前既有视角，删除属于功能倒退。其余键用户在澄清中未勾选，不替他扩范围 | 字数 / 钩子优先 / 章号倒序：未获确认；排序器留扩展点，需要时追加 |
| 记忆粒度 | 仅本次浏览：模块变量，刷新回默认 | 用户 2026-12-15 明确选择；零存储、无按书 key 与迁移负担，符合「默认按章节」 | localStorage 按书持久化（项目虽有先例，但都用于用户产生的数据，非视图偏好） |
| 排序方向交互 | 方向直接做进选项文案（1→N、高→低），不另加升降按钮 | 两个候选键方向固定，一个 select 即可，移动端友好 | 字段下拉 + 独立升降切换（多一次点击与一份状态） |
| 切换后分页 | 重置到第 1 页 | 新排序下旧页码内容无意义 | 保持页码（可能错位或空白） |
| 次级排序 | 同值按 `ch` 升序兜底 | 稳定可预期，不依赖数据加载顺序与引擎排序稳定性 | 保持原数组顺序 |
| 版本与 CHANGELOG | 本次不升 `VERSION`、不写 CHANGELOG | 仓库历史为功能提交与 `chore(version): 发布` 分离（如 `3a84566` 与 `e70a859`）；发布时再按 `VERSION` 单一源流程处理 | 在功能提交里直接改版本号 |

## 5. 影响范围、风险与回滚

- 影响：`template/80-analysis.js`、`template/viewer.html`、`template/viewer.css`；sync 产物 `skills/novel-atlas/template/`（合并的 `viewer.js` 及 html/css）；新增 `tests/test_rhythm_chapter_sort.py`；真实书重建产物 `output/遮天/index.html`（output 为本地构建产物）。
- 保持不变：章节数据契约、后端脚本、张力曲线与统计口径、章节详情面板、分页大小 30、demo 与其他页面。
- 主要风险：
  - 懒加载时序：章节未就绪时渲染 → 沿用现有空数组行为，不新增请求；`renderRhythm` 现有调用入口不变。
  - 同步漂移：只改源模板会导致 `test_skill_vendor` 失败 → 已跑 `sync_skills.py`，`--check` 为 0 漂移。
  - 标题布局：`h2` 为 flex，新增 select 可能在窄屏挤压 → 复用既有 `flex-wrap` 与 `max-width:44vw`；已在 390 宽无头 Chrome 实测下拉可见且 h2 无横向溢出。
- 回滚：纯前端改动，revert 对应 commit 即可；无数据迁移、无存储键，无残留状态。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 新增回归 | `python -m pytest tests/test_rhythm_chapter_sort.py -v` | 结构断言双副本通过；node 执行排序器 4 项断言通过 | 2 passed, 4 subtests passed（node v22.23.2） |
| 全量测试 | `python -m pytest tests -q` | 全绿 | 688 passed, 615 subtests passed（102.81s） |
| JS 语法 | `node --check template/80-analysis.js` | 无语法错误 | 通过 |
| 同步校验 | `python scripts/sync_skills.py` 后 `--check` | 缺 0 · 旧 0 · 余 0，指纹 `5fde82c14f24` | 通过（写入 3 个模板文件） |
| 真实书构建 | `python scripts/build.py --book "output/遮天"` | 退出 0，产物内含 `ch-sort` / `sortChapters` | 通过：2772.8 KB 模板输出，75 实体 / 100 章 / 48 伏笔；产物中命中新代码 |
| 干净包装机 | `pack_skill.py` 解压到临时目录，用副本 `scripts/build.py --book <遮天> --out <tmp>` | 包内 `viewer.js` 含 `let chSort = 'ch'`，副本构建退出 0 并产出 index.html | 通过：140 文件 / 2.04 MB；临时目录已清理 |
| 浏览器交互 | 打开重建后的 `output/遮天/index.html` 节奏页，切换下拉、翻页、点章节行；1440 与 390 宽度 | 默认章号序；切张力后回第 1 页；翻页保持排序；详情正常；窄屏下拉不溢出 | 通过：无头 Chrome（CDP）实测默认 `ch` 第 1 页 1–5 章、第 2 页 6–10 章；切 `tension` 回第 1 页且按张力序（8/20/21/16/17…）、第 2 页保持排序；点章节行打开详情且章号一致；390 宽下拉可见且 h2 无横向溢出 |

## 7. 决策记录

- 2026-12-15：创建 WIP，完成现状排查（写死张力排序、分页/文案耦合、select 先例、章节字段、测试与同步模式）。
- 2026-12-15：grill 两轮。
  - 记忆粒度：用户明确选择「仅本次浏览（推荐）」——会话内模块变量，不写 localStorage。
  - 排序选项集合（多选：张力 / 字数 / 钩子优先 / 章号倒序）：用户未作答。按「用户明确要的章号序 + 不删除既有张力视角」的最小集合先实施，字数、钩子、倒序记为未确认候选；如需要追加，排序器与下拉均为开放扩展点。
  - 方向做进选项、切换重置页码、同值章号兜底为建议默认，未获反对，按此实现。
- 2026-12-15：编码与验证完成，结果回写本文件，状态转 ACTIVE。未升版本、未写 CHANGELOG，留待发布提交。
