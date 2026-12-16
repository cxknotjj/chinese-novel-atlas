# 修复模板界面可直接修复的缺陷：疑点、节奏、境界与面板

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-16 |
| 所属模块 | template |
| 需求来源 | 用户原话：「先修复可直接修复的界面/样式缺陷」（承接 2026-12-16 的 template 前端页面检查报告） |

## 1. 原始诉求

> 先修复可直接修复的界面/样式缺陷

2026-12-16 对 `template/` 的十个视图做了桌面（1440/1280/1024）与手机（390）实测，检查报告把发现分成三组：P0 可直接修复的界面/样式缺陷、P1 交互与可读性改进、P2 结构性重构。用户选择先做 P0：这些项不涉及信息架构、数据契约与新交互，只改样式、模板文案、一处取整口径和死代码。

## 2. 目标与边界

**目标**

- 疑点视图的统计卡与筛选按钮对齐全站「去 AI 味」压平风格：发丝线指标带、统计卡不可点（无悬停上浮、无金色竖条）、筛选按钮为透明底下划线选中态。
- 实体详情面板「境界轨迹」三列（章号 / 境界 / 备注）正常排布，备注不再被挤进 56px 列折行。
- 境界视图「战斗记录」的章节号不折行。
- 证据覆盖率仍有缺口时不显示 100%：前端 `evidenceCoverage()` 与 link 形态首屏 `_lazy_stats` 用同一口径（向下取整）。
- 修复样式里引用的未定义变量 `--ink-4`。
- 手机顶栏搜索框占位恢复为「人物 / 地点」（设计说明口径），不再被截断。
- 节奏视图张力曲线：手机端也渲染情绪色点，并在图下给出情绪色例，让「颜色为情绪」可读。
- 手机百科分类条右缘淡出，提示可继续横滑（与顶部卷目条同一处理）。
- 删除已无引用的 CSS 规则与 JS 函数。

**非目标**

- 不做 P1/P2：对比度令牌调整、图例溢出折叠、搜索键盘导航与深链、键盘可达性、URL 状态、把 CSS `::before` 标题改成真实 `<h2>`、术语统一、canvas 主题令牌、CSS 重复选择器重构（见 `bug.md` #78）。
- 不改数据契约、视图结构、筛选/排序/分页逻辑，不新增 localStorage 或 URL 参数。
- 不改动「总览」入口文案里写死的「八个视图」（属 P2 内容修正，本次不动）。
- 不处理 800 章级长书张力曲线散点重叠（属图表设计决策，留待 P2）。
- 疑点卡片列表本身仍是白底卡片（`.anomaly-card`）：本次只按 P0 清单压平统计卡与筛选按钮，卡片列表是否改为发丝线行属版式取舍，留待后续。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| 疑点统计卡仍是白底圆角卡片，悬停会上浮并出现金色竖条 | `template/viewer.html:318-322` 三个 `.home-card` 无 `static` 类；压平层只写了 `#home > .home-grid ...`（`template/viewer.css:2240-2247`），`#anomalies` 从未被覆盖；实测计算样式 `rgb(255,255,255)`、圆角 10px | 统计卡套用了总览入口的可点卡片语义；需在压平层补 `#anomalies` 规则并给卡片加 `static` |
| 疑点筛选按钮是填充方框 | `.power-filter` 基础样式（`viewer.css:331` 附近）为 `#FAF8F3` 底 + 4px 圆角；压平层的下划线选中态只写在 `#power .power-filter` 下（`viewer.css:2294-2298`） | 疑点工具栏复用 `.power-toolbar/.power-filter` 但不在 `#power` 内，需把同一套规则扩到 `#anomalies` |
| 实体面板「境界轨迹」备注被压成 56×48px 窄列 | `viewer.html:607` 一行 3 个子元素（`.power-ch/.power-realm/.power-note`），`viewer.css:335-338` 只有 2 列 `56px 1fr` | 第三列落进隐式行，与第一列同宽；改为三列并给章号不折行 |
| 战斗记录「第 16 章」折成两行 | `viewer.css:922-925` `.battle-row` 首列写死 52px，手机 `viewer.css:2140` 只有 40px；`.ch-no` 基础规则（`viewer.css:888`）没有 `white-space: nowrap`（只有节奏的 `#rhythm .ch-no` 有，`viewer.css:2444`） | 列宽不足 + 允许折行；首列改为 `max-content` 并给 `.ch-no` 加不折行 |
| 证据覆盖率 199/200 显示 100% | `template/30-views.js:200` `Math.round(coord / total * 100)`；`scripts/novel_atlas/export/web.py:46` `round(covered / total * 100)` | 四舍五入把缺口抹掉；两处都改为向下取整（`coord * 100 // total`），仅完整覆盖时得 100 |
| 手机版「首现」标签颜色失效 | `viewer.css:2108` 使用 `color: var(--ink-4)`，两个 `:root` 都未定义 `--ink-4` | 变量名写错，改为已定义的 `--ink-3` |
| 手机搜索框占位比桌面还长 | `template/90-search-boot.js:8` `shortPlaceholder = '搜索人物 / 地点 / 伏笔'`；输入框宽 120px（`viewer.css:2438-2440`）；设计说明写「占位文案只保留『人物 / 地点』」（`demo/设计说明-青简赭墨.md`） | 某次改动把占位改长，手机端被截断；改回「人物 / 地点」 |
| 手机张力曲线没有情绪点，也没有色例 | `template/80-analysis.js:203` `compact ? '' : CHAPTERS.map(...)` 在 ≤900px 直接不画点；`renderRhythm` 只塞入 SVG（`80-analysis.js:273`） | 手机端副标题「每点一章，颜色为情绪」无对应内容；改为始终画点，并在图下追加由 `EMOTION_COLOR` 生成的色例 |
| 手机百科分类条被截断且无提示 | `viewer.css:1544-1552` 横向滚动但隐藏滚动条，无遮罩；顶部卷目条手机端有右缘淡出（`viewer.css:1925-1926`） | 与卷目条对齐，在 ≤900px 给 `#wiki .wiki-tabs` 加同款 `mask-image` |
| 残留死样式/死函数 | `.gh-star-strip`（`viewer.css:46-55/987-989/1001`，header 已无此元素）、`.anomaly-card .ac-detail`（`:195`）、`.anomaly-title`（`:2157`）、`#map .map-tools button`（`:2379`，模板无 `.map-tools`）；`00-foundation.js:340-342` `prependText`、`:433-435` `escHtml` 全仓库无调用 | 逐项 grep 确认无引用后删除；`.gh-star-icon`、`.gh-star-text b` 仍被 rail 入口使用，保留 |

事实与推断：以上均来自读码与实测，无未验证假设。`tests/test_github_star.py` 只在 header 含 `gh-star-strip` 时才要求 CSS 里有该选择器，当前入口在 `.rail-gh`，删除 `.gh-star-strip` 不影响该测试。

## 4. 方案

只改 `template/` 与一处 Python 统计口径：

1. **`template/viewer.html`**
   - `tpl-anomalies`：三张统计卡加 `static` 类；`home-grid` 加 `anomaly-summary` 类并去掉内联 `style`，列宽与下边距由 CSS 定义。
2. **`template/viewer.css`**
   - 压平层补 `#anomalies`：指标带上下发丝线、无卡片底/圆角、末张无右线、悬停无阴影；`#anomalies .power-filter` 与 `#power .power-filter` 共用「透明底 + 2px 朱砂下划线」规则；把 `#anomalies .home-grid .home-card` 加入 `box-shadow: none !important` 列表。
   - `.power-row` 改 `grid-template-columns: 56px auto minmax(0, 1fr)`，`.power-ch` 加 `white-space: nowrap`。
   - `.ch-no` 基础规则加 `white-space: nowrap`；`.battle-row` 首列改 `max-content`（基础区与手机覆盖两处）。
   - `viewer.css:2108` `var(--ink-4)` → `var(--ink-3)`。
   - 主题区节奏块新增 `#rhythm .rhythm-legend`（圆点 + 情绪名，14px、`--ink-3`、顶部虚线分隔）。
   - 主题区 ≤900px 百科块给 `#wiki .wiki-tabs` 加右缘淡出遮罩（`mask-image`，与 `.rail .tabs` 同写法）。
   - 删除 `.gh-star-strip` 三处、`.anomaly-card .ac-detail`、`.anomaly-title`、`#map .map-tools button`。
3. **`template/30-views.js`**：`pct: total ? Math.floor(coord * 100 / total) : 0`。
4. **`template/80-analysis.js`**：
   - `svgLine()` 去掉 `compact ? '' :` 条件，手机端同样输出情绪色圆点。
   - `renderRhythm()` 在写入 SVG 后追加 `rhythmLegend()`：遍历 `EMOTION_COLOR` 生成 `<div class="rhythm-legend"><span><i style="background:…"></i>情绪</span>…</div>`；无章节（SVG 为空）时不追加。
5. **`template/90-search-boot.js`**：`shortPlaceholder = '人物 / 地点'`，注释同步。
6. **`template/00-foundation.js`**：删除 `prependText` 与 `escHtml`。
7. **`scripts/novel_atlas/export/web.py`**：`_lazy_stats` 的 `pct` 改为 `(covered * 100 // total) if total else 0`。
8. **新增 `tests/test_ui_polish.py`**：对源模板与 vendored 副本做结构断言，并直接调用 `_lazy_stats` 验证取整口径；`test_skill_vendor` 继续守双副本一致。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| 疑点统计卡 | 加 `static` + 压平层覆写 | 统计数字不可点，不应有可点卡片的悬停反馈；与总览指标带同一视觉 | 保留白底卡片只改圆角；把统计卡换成新组件 |
| 疑点筛选按钮 | 复用 `#power .power-filter` 的下划线样式，选择器扩到 `#anomalies` | 同一组件 `.power-filter` 在全站只应有一种选中态；改一处规则即可 | 给疑点单独写一套按钮样式 |
| 境界轨迹三列 | `56px auto minmax(0,1fr)` | 章号定宽对齐、境界按内容、备注吃剩余宽度并允许折行；无备注时留空第三列即可 | 备注换行到第二行（短备注浪费一行） |
| 战斗记录首列 | `max-content` + `.ch-no` 不折行 | 不写死宽度，章号位数变化（第 9 章 / 第 1234 章）都不会折行或裁切 | 把 40/52px 调大到固定值（长章号仍会折） |
| 覆盖率取整 | 两处统一向下取整（整数除法） | 只有全部带坐标才显示 100%，与文案「缺 N 条已在覆盖率里扣除」一致；整数运算无浮点误差 | 四舍五入（现状，会虚报 100%）；显示一位小数（改口径超出缺陷修复） |
| 手机张力曲线情绪点 | 直接渲染，不做抽样 | 与桌面端同一 SVG 生成逻辑；桌面端本就全量画点，手机只是补上被条件跳过的那段 | 按章数抽样（需新规则，属图表设计） |
| 节奏色例 | 由 `EMOTION_COLOR` 在 JS 里生成 | 情绪与颜色单点真相在 `00-foundation.js`，模板不写死情绪词 | 写进 `viewer.html` 模板（两处维护会漂移） |
| 手机搜索占位 | 「人物 / 地点」 | 与 `demo/设计说明-青简赭墨.md` 一致，120px 输入框能完整显示；完整范围已在 `title` | 桌面同款「搜索人物 / 地点」（120px 下贴边）；加长占位（现状，被截断） |
| 死代码 | 确认无引用即删 | 减少与 `bug.md` #78 重复选择器统计的干扰；`test_github_star` 走 `.rail-gh` 分支不受影响 | 保留待 CSS 重构时统一清理 |

## 5. 影响范围、风险与回滚

- 影响：`template/viewer.css`、`template/viewer.html`、`template/30-views.js`、`template/80-analysis.js`、`template/90-search-boot.js`、`template/00-foundation.js`；`scripts/novel_atlas/export/web.py`（同步副本 `skills/novel-atlas/scripts/na_export_web.py`）；新增 `tests/test_ui_polish.py`；同步产物 `skills/novel-atlas/template/`；`demo/index.html` 与 `demo/atlas-web/core.js` 已重建。
- 保持不变：atlas 数据契约、视图切换与 URL 同步、筛选/排序/分页行为、localStorage 键、地图与图谱逻辑。
- 主要风险：
  - 双副本漂移 → 改完跑 `scripts/sync_skills.py` 并用 `--check` 校验，`test_skill_vendor` 兜底。
  - 覆盖率显示变化：原先四舍五入到 100% 的书会变成 99% → 这是预期修正；真实书重建 demo 时留意首页覆盖率文案与百分比是否一致（缺口 > 0 时不应是 100%）。
  - 删除 `.gh-star-strip` 后 `test_github_star` 依赖 header 分支误判 → 已确认 header 无该元素，测试仍通过。
  - `#anomalies` 压平规则优先级低于基础 `.home-card:hover` 的阴影 → 用压平层的 `box-shadow: none !important` 列表兜底。
- 回滚：纯模板与一处统计取整改动，revert 对应提交即可；无数据迁移与存储键。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 新增回归 | `python -m unittest tests.test_ui_polish -v` | 结构断言、取整口径断言通过 | 通过：5 项全过（双副本结构 2 + 取整 3） |
| 全量测试 | `python -m unittest discover -s tests -q` | 全绿，含 `test_skill_vendor` / `test_github_star` / `test_mobile_graph_legend` | 通过：Ran 682 tests，OK |
| JS 语法 | 从构建产物抽出 `<script>` 后 `node --check` | 无语法错误 | 通过：抽出 217 万字符脚本，`node --check` 无错；4 个改动模块单独 `--check` 也通过 |
| 同步校验 | `python scripts/sync_skills.py` 后 `--check` | 副本一致 | 通过：写入 4 个，`缺 0 · 旧 0 · 余 0`，指纹 `9cf4a21e3a9e` |
| 构建与肉眼验收 | `python scripts/build.py --book output/fictional --out .tmp/ui-audit --with-anomalies --skip-validate` 与 `output/凡人修仙传 --delivery link`；无头 Chrome 探针 + 截图（桌面 1440、手机 390 经 iframe 包装） | 疑点无白底卡片/凸起按钮；境界轨迹三列正常；战斗章号单行；节奏有情绪色例且手机有点；百科右缘淡出；手机占位「人物 / 地点」；控制台无报错 | 通过：10 个视图 `errs: []`；疑点卡 `background rgba(0,0,0,0)`/`radius 0px`/`cursor default`，选中筛选 `2px rgb(163,53,44)` 下边框；境界轨迹 6 行均 `56px 68.7px 202.3px`、备注单行 202×24；战斗章号 54×21 单行；手机节奏 `dots 26`、色例 6 项；手机百科 `scrollWidth 482 > clientWidth 362` 且 `mask-image` 生效；手机占位「人物 / 地点」（120×27） |
| 真实书回归 | `output/凡人修仙传` 重建：`evidence` 由 2044/2046 算得 `pct 99`（原 `round` 为 100），首页显示 `99%` 且备注「2 条缺章节坐标，已在覆盖率里扣除」；节奏页 800 章渲染 800 个情绪点 + 6 项色例，无报错 | 有缺口不再显示 100%，文案与数字一致 | 通过：`evidencePct 99%`、`rhythm.dots 800`、`errs: []` |
| 重装验证 | 复制 `skills/novel-atlas/` 到 `.tmp/reinstall/novel-atlas` 后运行副本的 `scripts/build.py --book output/fictional --out .tmp/reinstall/out --with-anomalies --skip-validate` | 新用户安装包可独立构建，产物含本次修复 | 通过：退出 0，产物含 `rhythm-legend` 4 处、无 `--ink-4`、无 `gh-star-strip` |
| demo 重建 | `python scripts/build.py --book "output/凡人修仙传" --delivery link --with-anomalies --out demo/` | 退出 0，产物含新样式与 `rhythm-legend` | 通过：551.2 KB；`demo/atlas-web/core.js` 的 `pct` 由 100 变 99 |
| 方案门禁 | `python -m unittest tests.test_design_docs -q` | 转 ACTIVE 后合规 | 通过：转 ACTIVE 后复跑，全量测试已含本项且 OK |

## 7. 决策记录

- 2026-12-16：用户从检查报告的三组发现中选择「先修复可直接修复的界面/样式缺陷」，即 P0 九项；P1/P2 明确不做，记入非目标。
- 2026-12-16：书面自审（未经逐项确认）：疑点统计卡加 `static` 并压平；筛选按钮扩用 `#power` 下划线规则；`.power-row` 用 `56px auto minmax(0,1fr)`；`.battle-row` 首列改 `max-content`；覆盖率两处统一向下取整；手机占位按设计说明定为「人物 / 地点」；节奏色例由 `EMOTION_COLOR` 生成；死代码逐项 grep 确认后删除。
- 2026-12-16：实现细节补充：疑点指标带加 `anomaly-summary` 类作为选择器（比 `#anomalies .home-grid` 更明确）；≤600px 下三张统计卡改为三列等宽，避免第三张单独落到第二行留下空位（原内联 `minmax(150px,1fr)` 在 390px 下是 2 列）。
- 2026-12-16：实现细节补充：`.power-row` 的备注列用 `minmax(0,1fr)` 允许折行；`.ch-no` 的 `white-space: nowrap` 写在基础规则上，节奏列表原有的 `#rhythm .ch-no` 规则保留不动。
