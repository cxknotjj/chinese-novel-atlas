# 实体面板的「境界轨迹 / 关系 / 相关伏笔」改为可折叠分区

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-26 |
| 所属模块 | template |
| 需求来源 | 用户 2026-12-26 截图反馈（实体面板「方正」：境界轨迹、关系 · 33、相关伏笔） |

## 1. 原始诉求

> 再写一个文档，@image#1:Clipboard_Screenshot.png 用于折叠图片中的境界轨迹，关系，相关伏笔。

截图是右侧实体档案面板（人物「方正」）：简介与「档案」之后，「境界轨迹」铺了 7 行（第 6 章到第 1939 章）、「关系 · 33」与「相关伏笔」继续往下排，整列被拉得很长。用户希望把这三块收成可折叠分区，点标题再展开。

## 2. 目标与边界

**目标**

- `template/viewer.html` 的 `tpl-panel-entity` 中「境界轨迹」「关系」「相关伏笔」三区改为原生 `<details>` / `<summary>` 折叠分区，**仅超阈值才默认折叠**（grill 拍板：境界轨迹 > 5 条、关系 > 8 条、相关伏笔 > 5 条；未超阈值保持展开），标题行显示名称与数量（如「境界轨迹 · 7 条」「关系 · 33」「相关伏笔 · 2」）。
- 视觉对齐现有折叠先例（`.power-places-fold` / `.power-extra-card`）：朱砂 `＋` / 展开后 `－`、宋体标题、细线、无底色无圆角，只用主题变量；键盘可操作，`:focus-visible` 朱砂描边。
- 保留既有类名与内容 DOM（`.ent-power-history` / `.ent-relations` / `.ent-foreshadows`、`.power-list` / `.power-row`），内容渲染、关系点击跳转（`data-goto`）与空数据分支（无境界轨迹 / 无伏笔整块移除）不变。
- 折叠样式做成通用 `.ent-fold`，便于后续「生平」区（见 `20261226-entity-briefs-by-progress.wip.md`）直接复用。
- 同步 `skills/novel-atlas/template/` 副本，重建 `demo/index.html` 并在 1440 / 390 真实渲染验收。

**非目标**

- 不改「档案」区（grill 拍板保持展开）、不改简介 / 别名 / 标签行。
- 不改地图地点面板 `tpl-panel-map-place` 与 `tpl-panel-lite` 的其它折叠结构。
- 不改数据、图谱 / 百科 / 搜索 / 图鉴的交互与 `select()` 的实体导航逻辑。
- 不与生平区实现耦合（本方案只改现有三区并提供可复用样式）。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| 实体面板各区块平铺、无折叠层 | `template/viewer.html::tpl-panel-entity` 依次是 `.ent-attrs`（档案）、`.ent-power-history`（境界轨迹）、`.ent-rel-title` + `.ent-relations`（关系 · N）、`.ent-fs-title` + `.ent-foreshadows`（相关伏笔）；`20-graph-interaction.js::select` 一次性填充 | 关系多、境界轨迹长时面板被拉成清单墙，需要折叠层 |
| 仓库已有折叠先例与约定 | `82-theme-stage.css` 的 `#power .power-places-fold` 与 `#power .power-extra-card` 用原生 `<details>`（不带 `open`）+ `summary::before` 朱砂 `＋` / `[open]` `－`；`template/README.md`「折叠明细」明确「需要铺开的明细列表先折叠，避免长表把页面拉成清单墙」 | 沿用 native `<details>` + 朱砂小记，不另造控件 |
| 空数据已有移除逻辑 | `fillPowerHistory` 在无 `power_history` 时 `host.remove()`；相关伏笔为空时 `fsTitle.remove(); fsHost.remove()`；关系标题固定写 `关系 · ${neighbors.length}` | 折叠后仍沿用：无数据不显示空折叠；关系 0 条保持现状 |
| 面板样式位置与守卫 | 右侧档案面板样式集中在 `83-theme-chrome.css`（`.sec-title` / `.ent-*`）；`30-overlays.css` 有 `.power-list` grid 与 `.power-row` subgrid；`tests/test_ui_polish.py` 锁 `.power-list` / `.power-row` 列宽规则，`tests/test_viewer_css_dedup.py` 锁同选择器单点定义 | 新折叠规则只加在 `83-theme-chrome.css` 一处，避免重复定义与破坏列宽断言 |
| 测试与验收方式 | `tests/test_ui_polish.py` 等对 `template/` 与 `skills/novel-atlas/template/` 双副本做结构断言；`.tmp/` 有 CDP 无头 Chrome 脚本可对 demo 截图 | 结构断言 + 真实渲染截图双验收 |
| 相关先例方案 | `design/template/20261218-power-places-collapsed.active.md`（版图据点清单默认折叠，明确不保存跨重渲染状态）；`design/template/20261217-entity-card-stay-in-view.active.md`（实体卡行为） | 折叠交互直接对齐先例；用户 grill 已定「每次打开人物重置」，与先例一致 |
| 各分区条目数分布（凡人 703 实体） | `power_history`：0 条 666 个、1–3 条 36 个、6+ 条 1 个；关系度：0 条 234 个、1–4 条 390 个、5–8 条 60 个、9+ 条 19 个；按实体名匹配的伏笔：0 条 451 个、1–3 条 224 个、4–5 条 20 个、6+ 条 8 个；截图实体「方正」境界轨迹 7 条、关系 33 条 | 阈值取 5 / 8 / 5 时，绝大多数短列表保持展开，只折长列表（方正两区都会被折叠），符合「仅超阈值才默认折叠」 |

事实与推断：以上为当前模板与测试的实测事实。待验证：默认折叠后面板高度明显缩短（可用截图里「方正」面板对比），以及展开后 `.power-list` 的 subgrid 列宽在 `<details>` 内仍保持对齐。

## 4. 方案

1. **模板结构（`template/viewer.html::tpl-panel-entity`）**
   - 三区各包一层 `<details class="ent-fold ...">`（模板不带 `open`，由 JS 按阈值设置），`summary` 内放标题与计数两个 span：
     ```html
     <details class="ent-fold ent-power-history" data-ent-fold="power">
       <summary class="ent-fold-sum"><span class="ent-fold-title">境界轨迹</span><span class="ent-fold-n"></span></summary>
       <div class="power-list"></div>
     </details>
     <details class="ent-fold ent-rel-section" data-ent-fold="relations">
       <summary class="ent-fold-sum"><span class="ent-fold-title ent-rel-title">关系</span><span class="ent-fold-n"></span></summary>
       <div class="ent-relations"></div>
     </details>
     <details class="ent-fold ent-fs-section" data-ent-fold="foreshadows">
       <summary class="ent-fold-sum"><span class="ent-fold-title ent-fs-title">相关伏笔</span><span class="ent-fold-n"></span></summary>
       <div class="ent-foreshadows"></div>
     </details>
     ```
   - 移除模板里的内联 `style="margin-top:18px"`，改由 CSS 的 `.ent-fold` 统一给上边距。
   - 「档案」区保持现有结构（grill 拍板只折三区）。
2. **渲染与阈值（`template/20-graph-interaction.js`）**
   - 新增模块级常量 `ENT_FOLD_LIMITS = { power: 5, relations: 8, foreshadows: 5 }`（单一来源，可调）；折叠规则：`details.open = count <= limit`，即**超过阈值才默认折叠**，未超阈值默认展开。
   - `select()`：境界轨迹计数写 `· ${h.length} 条`，关系计数写 `· ${neighbors.length}`，伏笔计数写 `· ${myForeshadows.length}`；渲染后对每个 `details[data-ent-fold]` 按 `ENT_FOLD_LIMITS` 与对应条数设置 `open`；无数据时移除整个 `details`（沿用现有空分支）。
   - 每次 `select()` 重渲染都按阈值重新计算，**不保存跨重渲染 / 跨人物的展开状态**（grill 拍板；与版图据点折叠先例一致，不引入 localStorage）。
   - `fillPowerHistory` 的填充与 `.power-list` 内 `.power-row` 结构不变；`data-goto` 事件委托不变。
3. **样式（`template/83-theme-chrome.css` 右侧档案面板段）**
   - 新增 `.ent-fold`、`.ent-fold > summary`、`.ent-fold > summary::before`（朱砂 `＋`）、`.ent-fold[open] > summary::before`（`－`）、`.ent-fold[open] > summary` 下留白、`.ent-fold > summary:focus-visible` 朱砂 1px 描边、`.ent-fold-n`（`--ink-3`、`--sans`、14px）与 `.ent-fold-title`（宋体、`--ink-2`、16px）。
   - 去原生 marker（`list-style: none` + `::-webkit-details-marker { display: none }`）；颜色只用 `var(--...)`；同一选择器只在一处定义。
4. **文档与同步**
   - `template/README.md` 折叠约定补「实体面板分区」；`docs/功能文档.md` 实体面板说明补折叠；`README.md` / `README_EN.md` 功能速览若涉及实体面板则同步。
   - 运行 `scripts/sync_skills.py` 同步副本；重建 `demo/index.html`（link 形态 + 原背景图）；版本按实现时 `VERSION` 递增并记 `CHANGELOG.md`。
5. **测试与验收**
   - 扩展 `tests/test_ui_polish.py`（或新增 `tests/test_entity_panel_folds.py`）：断言 `tpl-panel-entity` 三区为无 `open` 的 `<details>`、含 `<summary>` 与计数 span；渲染分支写计数、空数据移除整块；CSS 有 `＋` / `－` 两态且只用主题变量；双副本（`template/` 与 `skills/novel-atlas/template/`）一致。
   - 无头 Chrome 打开 demo 实体面板（1440 / 390）：默认折叠、点击标题展开 / 收起、计数正确、展开后境界轨迹三列对齐、控制台无报错。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| 折叠载体 | 原生 `<details>` / `<summary>`（模板不带 `open`，JS 按阈值设置） | 与版图据点清单 / 附注卡一致，键盘可达、无需额外 ARIA 状态 | 自定义 div + `aria-expanded`（多一套状态） |
| 默认状态 | **仅超阈值才默认折叠**：境界轨迹 > 5 条、关系 > 8 条、相关伏笔 > 5 条；未超阈值默认展开 | grill 拍板；实测凡人 703 实体中境界轨迹 0 条 666 / 1–3 条 36 / 6+ 条 1，关系 1–4 条 390 / 5–8 条 60 / 9+ 条 19，伏笔 1–3 条 224 / 4–5 条 20 / 6+ 条 8——阈值让短列表保持展开、只折长列表；截图实体「方正」境界轨迹 7 条、关系 33 条都会被折叠 | 三区一律默认折叠（短列表也多点一次）；一律默认展开（长面板仍长） |
| 展开状态记忆 | **每次打开人物重置**：按阈值重新计算默认开合，不保存跨重渲染状态 | grill 拍板；与版图据点折叠先例一致，不引入额外状态与 localStorage 漂移 | 内存跨人物保持（多一套状态）；localStorage 持久化（状态漂移） |
| 折叠范围 | 只折「境界轨迹 / 关系 / 相关伏笔」，「档案」保持展开 | grill 拍板；用户点名的就是这三块；档案通常较短 | 连「档案」一起折；只折境界轨迹与关系 |
| 标题与计数 | 标题 + 计数（`--ink-3` 14px），如「境界轨迹 · 7 条」「关系 · 33」「相关伏笔 · 2」 | 折叠后仍能看出内容规模，避免误以为内容缺失 | 只显示标题（折叠后不知道有多少条） |
| 空数据分支 | 沿用现状：无境界轨迹 / 无伏笔整块移除；关系 0 条保留「关系 · 0」 | 不改变已有信息呈现与既有测试预期 | 显示空的折叠块；关系 0 条也移除（改动既有行为） |

## 5. 影响范围、风险与回滚

- 影响：`template/viewer.html`、`template/20-graph-interaction.js`、`template/83-theme-chrome.css`、`template/README.md`、`docs/功能文档.md`、`README.md` / `README_EN.md`（若涉及）、`tests/test_ui_polish.py` 或新测试文件、同步产物 `skills/novel-atlas/template/*`、`demo/index.html`。
- 保持不变：所有数据字段与 `cutoff` 截断、`tpl-panel-map-place` / `tpl-panel-lite`、`.power-list` / `.power-row` 列宽规则、`data-goto` 跳转、其它视图。
- 主要风险：
  - 阈值边界写错（`count == limit` 被误折叠或 `limit + 1` 未折叠）→ 阈值常量单点定义并加边界单测（`≤ limit` 展开、`limit + 1` 折叠）。
  - 超阈值默认折叠让用户以为内容缺失 → 标题保留数量；空数据仍整块移除，不出现「0 条」空壳。
  - `<details>` 展开后 `.power-list` 的 subgrid 列宽异常 → 保留 `test_ui_polish.py` 列宽断言，浏览器 1440 / 390 截图核对。
  - 程序设置 `details.open` 触发异步 `toggle` 覆盖记忆状态 → 先设 `open` 再绑监听或加保护标志，切换人物手测。
  - CSS 重复定义触发 `test_viewer_css_dedup.py` → 新规则只写进 `83-theme-chrome.css` 一处，不写内联颜色。
  - 与生平区方案冲突 → 本方案只改现有三区并输出通用 `.ent-fold`，生平区落地时直接套用。
- 回滚：单次 commit `git revert`；纯模板改动，无数据迁移。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 结构契约 | `python -m unittest tests.test_entity_panel_folds tests.test_ui_polish tests.test_viewer_css_dedup tests.test_entity_briefs_web tests.test_readability_consistency -q`（先红后绿，新增 `tests/test_entity_panel_folds.py`） | 三区模板为不带 `open` 的 `<details>`、含 `<summary>` 与计数 span；`ENT_FOLD_LIMITS = {5, 8, 5}` 且阈值边界正确；CSS 有 `＋` / `－` 两态且只用主题变量；双副本一致；生平可选功能与折叠结构兼容 | 通过：23 项全绿（含改动前先红确认 2 项失败） |
| 真实渲染 | 无头 Chrome 打开重建后的 `demo/index.html`（1440 / 390），搜索并点击实体面板：超阈值「白梦馨」（境界轨迹 8 条、关系 9 条、伏笔 2 条）、短列表「余子童」（1 / 2 / 4 条），点击展开/收起、切换实体重置、控制台异常 | 超阈值区默认折叠、短列表默认展开、计数正确、点击开合与切换重置正常、两视口无溢出/重叠、无 JS 异常 | 通过：白梦馨 `power`/`relations` 默认折叠（`· 8 条` / `· 9`）、`foreshadows` 展开（`· 2`）；点击关系标题 `false→true→false`；余子童三区全展开；切回白梦馨按阈值重置；1440 / 390 截图朱砂 `＋`/`－`、宋体标题与细线统一，无溢出，控制台 0 异常 |
| 构建与全量门禁 | `python scripts/build.py --book output/凡人修仙传 --delivery link --with-anomalies --bg-image demo/assets/bg-afcaf3f9c9c1.jpg --out demo`；`python -m unittest discover -s tests -v`；`release_check.py`；`sync_skills.py --check`、`sync_version.py --check`、`sync_docs.py --check`；`output/fictional` 的 `validate.py` / `build.py` | 构建与全量测试通过、副本与版本一致、样例书通过 | 通过：demo 640.7 KB 重建成功；全量单测 1084 项通过；`release_check.py` 通过 4.38.0；三项同步检查全 OK；样例书 `validate.py` 0 error（2 既有警告）、`build.py` 成功 |

## 7. 决策记录

- 2026-12-26：用户贴出实体面板截图（人物「方正」）并说「再写一个文档，用于折叠图片中的境界轨迹，关系，相关伏笔」→ 建 WIP 方案（本轮只写方案，不改代码）。
- 2026-12-26 grill（3 问）：
  1. 默认状态 → **仅超阈值才默认折叠**（用户选择；未采用「三区一律默认折叠」）；阈值定为境界轨迹 > 5 条、关系 > 8 条、相关伏笔 > 5 条（单点常量 `ENT_FOLD_LIMITS`，可调），未超阈值保持展开；依据是凡人 703 实体的条目数分布与截图实体「方正」的 7 条 / 33 条。
  2. 展开状态记忆 → **每次打开人物重置**（用户选择）；与版图据点折叠先例一致，不引入内存或 localStorage 状态。
  3. 折叠范围 → **只折三区，档案保持展开**（用户选择）。
- 2026-12-26：grill 结束，第 4、5、6 节定稿，进入先写失败测试再编码阶段（本轮只写方案，未改代码）。
- 2026-12-26（执行）：按方案先写 `tests/test_entity_panel_folds.py` 失败测试再改三件套。实现偏离一处：WIP1 生平功能区原以 `.ent-rel-title` 为插入锚点，WIP2 将该类移入 `<summary>` 后，为避免插进摘要行把锚点改为 `.ent-rel-section`；三区无 `toggle` 监听（本就不保存展开状态），故无需「先设 open 再绑监听」的保护标志。
