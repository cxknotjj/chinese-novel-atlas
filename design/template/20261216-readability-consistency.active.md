# 修复模板可读性与设计一致性问题：对比度、图例、卷题与压平收口

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-16 |
| 所属模块 | template |
| 需求来源 | 用户原话：「接着修复可读性与设计一致性」（承接 2026-12-16 的 template 前端页面检查报告 P1/P2） |

## 1. 原始诉求

> 接着修复可读性与设计一致性

2026-12-16 的前端检查报告把发现分成 P0 / P1 / P2 三组；P0 已在 `design/template/20261216-ui-polish-fixes.active.md` 中完成。本轮承接报告里的**可读性**与**设计一致性**两组：文字对比度、图例溢出、CSS 生成的假标题、画布与 JS 里写死的旧版颜色、以及压平层遗漏的卡片/徽章/控件。键盘可达性、搜索深链、URL 状态与 CSS 重复选择器重构仍留在后续。

## 2. 目标与边界

**目标**

- 主题文字令牌达到 WCAG AA：`--ink-3` 在纸面、浅纸、深纸三档背景上均 ≥ 4.5:1；赭色文字单独收口为 `--gold-ink`；伏笔状态、情绪标签等写死在 JS 里的文字色同步换成可读色。
- 图例不再被裁切：桌面端 `#legend` 可滚动（`overflow-y: auto`、`pointer-events: auto`、细滚动条），手机展开态统一 `max-height: 42vh`；真实书 54 个势力分组能滚到底。
- 各卷题名改为真实 `<h2 class="view-title">`，视觉保持「朱砂竖线 + 宋体大字」不变；疑点页题名与其它卷统一，不再是独立的菱形 h2。
- 画布/浮层 UI 颜色从 CSS 变量读取（图谱标签、连线提示、节点光环、地图悬浮提示），不再写死旧版纸色 `#FAF9F5` / 纯白浮层；图谱字体栈跟随 `--sans`。
- 压平层收口：疑点卡片、疑点徽章、操作按钮、版图附加卡、地点志组织卡/标签、节奏排序下拉都去掉白底、圆角与投影，与「账簿只有横线」的版式一致。
- 地点志「章节证据」的章号列不再把「第 1 章」折成竖排；章节号/首现标签颜色改用主题令牌。
- 「世界入口」副标题的视图数量由入口数组长度生成，不再写死「八个视图」。
- 更新 `demo/设计说明-青简赭墨.md` 的色值与修订记录。

**非目标**

- 不做键盘可达性（可点 div 的 Enter/Space、搜索下拉方向键）、搜索深链（伏笔/疑点直达）、URL 子视图状态、CSS `::before` 以外的大重构与 `bug.md` #78 重复选择器合并。
- 不改地图舆图自身的插画配色（`ATLAS_THEME`、地形/政区调色板），那是地图素材的独立体系；只改地图 UI 浮层与提示。
- 不改数据契约、视图结构、筛选/排序/分页逻辑与 localStorage 键；不新增交互流程。
- 不调整图谱节点/关系的分类色板（`GROUP_COLOR` / `REL_STYLE` / `REALM_COLOR` / `EMOTION_COLOR` 圆点色），只给文字另配可读色。
- 不处理 800 章级长书张力曲线散点重叠与疑点复核撤销。
- 小缺陷/一致性修复，按仓库约定不升 `VERSION`、不写 `CHANGELOG`。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| 全站辅助文字普遍低于 4.5:1 | 主题 `--ink-3: #948A76` 在 `--paper #F3EEE2` 上 2.95:1、`--paper-2` 3.16:1、`--paper-3` 2.62:1；无头 Chrome 遍历十个视图的文本节点，`rgb(148,138,118)` 在 10 个视图全部命中 | 令牌本身不达标；改为 `#6C6351`（paper 5.12 / paper-2 5.49 / paper-3 4.56） |
| 写死在 JS/HTML 的文字色同样偏淡 | `80-analysis.js:617/624` `#A9A397`（2.17:1）、`40-wiki-geo.js:405` `#B4B2A9`（1.84:1）、`40-wiki-geo.js:291` 与 `70-map-ui.js:146` `#9A9488`（2.60:1）、`viewer.html:779` 内联 `#9A9488`（2.79:1）、`80-analysis.js:549` `#5A7A5E`（4.14:1） | 逐处改走主题令牌或去掉内联样式，让 CSS 规则生效 |
| 伏笔状态与情绪标签文字色偏淡 | `STATUS_META`：`planted #B8925A` 2.49:1、`dropped #9A9488` 2.60:1、`paid #5A7A5E` 4.14:1、`overdue #C0392B` 4.20:1；`EMOTION_COLOR` 作为 `.ch-badge`/`.chip-emotion` 文字色：`平 #B4B2A9` 1.84、`温情 #C98B9E` 2.36、`压抑 #7A7A85` 3.66、`紧张 #B8925A` 2.49 | 圆点色保留 `EMOTION_COLOR`，文字另建 `EMOTION_INK`；`STATUS_META` 色值整体加深到 ≥4.5:1 |
| 赭色说明文字略低于 4.5 | `.sample-note #8A6D3B` 4.19、`.anomaly-sev.warning #9A6A30` 4.22、`.evidence-card.warn .evidence-pct` 最终覆盖为 `var(--gold)`（2.94） | 新增 `--gold-ink: #7A5A2E`（5.45:1）供文字/徽章使用，`--gold` 仍作线条与装饰 |
| 真实书图例被裁切且无法滚动 | 构建《凡人修仙传》实测 `#legend` `scrollHeight 413 > clientHeight 351`，计算样式 `overflow-y: hidden`、`pointer-events: none`；54 个势力分组只显示到第 47 个左右 | 桌面端改为可滚动并接收指针事件；手机展开态两处 `max-height` 分别是 42vh / 46vh，统一为 42vh |
| 卷题是 CSS `::before` 生成内容 | `viewer.css:1847-1861` `#wiki::before { content: "百科" }` 等六处；疑点页却在 `tpl-anomalies` 用普通 h2「作品疑点索引」；六个内页的渲染函数 `replaceChildren` 后容器只剩动态内容 | 题名写进模板/渲染函数为真实 `h2.view-title`，样式沿用原 `::before` 的三层覆盖；疑点页改用同一类 |
| 画布/浮层仍用旧版浅色 | `10-graph.js` 写死 `rgba(250,249,245,…)`、`#2B2A26`、`#F0ECE2`、`#FFFFFF` 与 `-apple-system` 字体栈；`70-map-ui.js:16-21` 地图提示是纯白底 `rgba(255,255,255,.97)` + 旧边框 `#E3DFD5`；`20-graph-interaction.js:374` `#A6314A` | 在 `00-foundation.js` 读取一次主题变量为 `CSS_VARS`，画布/内联样式统一引用；地图舆图插画色不动 |
| 压平层遗漏若干卡片/徽章/控件 | `.anomaly-card` 仍是 `--paper-2` 底 + 1px 边框（`viewer.css:1493-1498`），`.anomaly-sev` 仍是填充胶囊，`.ac-actions button` 仍白底圆角；`#power .power-extra-card` 仍 `--paper-2` 底 + 边框；`#geo .geo-chip`/`.geo-org-card` 仍有底色；`#rhythm .ch-sort` 仍是白底 6px 圆角 13px 字 | 在设计说明「取消卡片/徽章描边/控件直角」的压平层里补齐规则，控件样式对齐分页下拉 |
| 地点志章节证据章号竖排 | `viewer.css:580` `.geo-ev-row` 首列写死 `42px` 且 `.geo-ev-ch` 无 `nowrap`；桌面截图「第 1 章」折成三行 | 首列改 `max-content` 并禁止折行 |
| 总览副标题写死数量 | `viewer.html:287`「八个视图，共用同一份世界档案」；入口数组在 `30-views.js:246` 有 8 项，但 rail 有 9 项 + 疑点共 10 个视图 | 由 `renderHome` 按入口数量写入 `.home-entries-note` |

## 4. 方案

1. **`template/viewer.css`**
   - 两处 `:root` 增加 `--gold-ink: #7A5A2E`；主题区 `--ink-3` 改 `#6C6351`。
   - 主题区 `#legend`：`overflow-y: auto; overflow-x: hidden; pointer-events: auto; overscroll-behavior: contain; scrollbar-width: thin; scrollbar-color: var(--line) transparent;`，补 WebKit 细滚动条；新增 `#legend .legend-isolated { color: var(--ink-3); }`；手机主题覆盖的 `max-height: 46vh` 改 `42vh`。
   - 把 `#wiki::before … #foreshadow::before` 三处（主题、手机、压平）改为 `.view h2.view-title`，并写 `.view h2.view-title:before { content: none; }` 抵消基础 `h2` 的菱形。
   - 低对比硬编码改令牌：`.geo-path-lv`、`.fs-evidence` 改 `var(--ink-3)`；`.sample-note`、`.anomaly-sev.warning`、`.geo-badge.warn`、`.geo-org-card.gap b`、`.map-fallback .fb-title`、`#foreshadow .sample-note`、`.evidence-card.warn .evidence-pct` 改 `var(--gold-ink)`；`.geo-lv.l4` 改 `#6C6351`；新增 `#geo .geo-chip-ch`、`#geo .geo-ev-tag` 令牌色；`#geo .geo-ev-row` 首列 `max-content` + `.geo-ev-ch` 不折行。
   - `#rhythm .ch-sort` 对齐分页下拉：透明底、底部细线、直角、14px。
   - 压平层补：`.anomaly-card` 透明底/无圆角/仅底线，`.ac-ev` 去底色改左细线，`.ac-actions button` 透明底直角下划线，`.anomaly-list` 顶线；`.anomaly-sev` 加入描边徽章规则；`#power .power-extra-card`、`#geo .geo-org-card`、`#geo .geo-chip` 去底色圆角。
2. **`template/viewer.html`**
   - `tpl-home` 副标题加 `home-entries-note` 类；`tpl-anomalies` 首行改 `<h2 class="view-title">疑点<span class="n"></span></h2>`；`tpl-geo-page` / `tpl-power-page` / `tpl-rhythm-page` / `tpl-realms-page` / `tpl-foreshadow-page` 首行各加对应 `<h2 class="view-title">…</h2>`。
   - `tpl-legend-isolated` 去掉内联 `style="color:#9A9488"`。
3. **`template/00-foundation.js`**：新增 `CSS_VARS`（读取一次主题变量）与 `withAlpha(hex, a)`；`STATUS_META` 色值加深（overdue `#A3352C` / planted `#7A5A2E` / evergreen `#4F6485` / paid `#5B7355` / dropped `#6C6351`）；新增 `EMOTION_INK`（爽 `#A83E32` / 压抑 `#5F6070` / 紧张 `#7E5F2C` / 温情 `#9C4E67` / 悲 `#4F5F78` / 平 `#6C6351`）。
4. **`template/30-views.js`**：`renderHome` 写入 `.home-entries-note` 文案（含 `entries.length`）。
5. **`template/40-wiki-geo.js`**：`renderWiki` 在分类条前追加 `<h2 class="view-title">百科</h2>`；删掉 `placeChipEl` 与 `fillGeoDetail` 里写死的 `#9A9488` / `#B4B2A9` 内联色。
6. **`template/70-map-ui.js`**：`drawMapTooltip` 改读 `CSS_VARS`（纸底、线、墨、字体栈）；删掉子地点章号的内联 `#9A9488`。
7. **`template/80-analysis.js`**：`svgLine` 的渐隐/网格/轴线/曲线/刻度改用 `var(--crimson)` / `var(--line-2)` / `var(--line)` / `var(--ink-3)`；情绪标签与章节面板情绪 chip 改用 `EMOTION_INK`；删掉境界章号、伏笔摘要/原文的内联浅灰，`battle-diff` 改 `var(--danger)` / `var(--ok)`。
8. **`template/10-graph.js`**：关系标签、连线提示、节点标签描边、节点光环与选中描边改读 `CSS_VARS` / `withAlpha`；字体栈改 `CSS_VARS.sans`；节点浅色填充由纯白改 `CSS_VARS.paper2`。
9. **`template/20-graph-interaction.js`**：规则限制文字色 `#A6314A` 改 `var(--crimson)`。
10. **`demo/设计说明-青简赭墨.md`**：更新色值表与新增「可读性与一致性修订」小节。
11. **新增 `tests/test_readability_consistency.py`**：断言令牌对比度、JS 色值对比度、结构与构建产物标记；同步 `skills/novel-atlas/template/` 并重建 `demo/`。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| `--ink-3` 取值 | `#6C6351` | 三档纸面都 ≥4.5:1（5.12 / 5.49 / 4.56），仍明显浅于 `--ink-2 #575043`（6.89） | `#766B58`（paper-3 仅 4.02）；保持原值 |
| 赭色文字 | 新增 `--gold-ink: #7A5A2E` | 文字需要 4.5:1，`--gold` 还要承担线条与装饰，不把它整体压暗 | 直接改 `--gold`（会影响所有金色装饰的观感） |
| 情绪/状态文字色 | 另建 `EMOTION_INK`；`STATUS_META` 直接加深 | 圆点/进度条可继续用柔和色，文字用可读色；状态徽章只有文字与描边 | 把 `EMOTION_COLOR` 整体改深（散点色例变重） |
| 图例溢出 | 桌面端整块可滚动 | 改动最小、保留完整图例信息；移动端已是展开态滚动 | 桌面端加折叠按钮（改交互，且测试与布局要同步）；分组收进子区域（结构改动大） |
| 卷题 | 真实 `<h2 class="view-title">`，模板/渲染各放一处 | 读屏可读、可选中，样式仍由同一组规则控制；疑点页顺带统一 | 保留 `::before` 只加 `aria-label`（仍不是标题语义） |
| 画布取色 | 启动时读一次 `CSS_VARS` | 主题无切换，读一次即可；避免每帧 `getComputedStyle` | 每帧读取；把颜色再抄一份到 JS 常量 |
| 地图舆图配色 | 不动 | `ATLAS_THEME` 与地形/政区色板是地图插画体系，不属于 UI 主题 | 一并换成主题令牌（会破坏舆图质感） |
| 疑点卡片 | 压平为发丝线行 | 与设计说明「取消卡片，只留 1px 细线」及伏笔/章节列表一致 | 保留浅纸卡片 |

## 5. 影响范围、风险与回滚

- 影响：`template/viewer.css`、`template/viewer.html`、`template/00-foundation.js`、`template/10-graph.js`、`template/20-graph-interaction.js`、`template/30-views.js`、`template/40-wiki-geo.js`、`template/70-map-ui.js`、`template/80-analysis.js`；新增 `tests/test_readability_consistency.py`；同步产物 `skills/novel-atlas/template/`；`demo/设计说明-青简赭墨.md`、`demo/index.html` 重建。
- 保持不变：atlas 数据契约、视图切换、筛选/排序/分页、localStorage 键、图谱与地图交互逻辑。
- 主要风险：
  - 双副本漂移 → `scripts/sync_skills.py` + `--check`，`test_skill_vendor` 兜底。
  - 桌面图例接收指针事件后，图例覆盖区域的画布拖拽不可用 → 图例本身可滚动，属预期取舍；移动端原本就是展开后可交互。
  - `CSS_VARS` 在脚本启动时读取：若 CSS 未加载完会取到回退值 → 脚本位于文档末尾、样式在 `<head>`，已确认时序。
  - 真实书 800 章 SVG 仍输出 800 个圆点 → 只改颜色，不改数量，性能不变。
  - `--ink-3` 加深后面部层级差变小 → 验收时逐页核对次级文字与正文的层次仍可辨。
- 回滚：纯模板与测试改动，revert 对应提交即可；无数据迁移与存储键变化。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 新增回归 | `python -m unittest tests.test_readability_consistency -v` | 令牌对比度、JS 色值对比度、结构断言通过 | 通过：4 个测试 OK（`TokenContrastTest` 2 + `ReadabilityConsistencyStructureTest` 2） |
| 全量测试 | `python -m unittest discover -s tests -q` | 全绿，含 `test_ui_polish` / `test_mobile_graph_legend` / `test_design_docs` / `test_skill_vendor` | 通过：Ran 686 tests，OK（110.8s） |
| JS 语法 | `node --check` 各改动模块；构建产物抽出 `<script>` 后 `node --check` | 无语法错误 | 通过：7 个模块均 OK；`demo/index.html` 主脚本 365311 字节 `node --check` 退出 0 |
| 对比度探针 | 无头 Chrome 遍历十个视图文本节点，统计 <4.5:1（大字号 <3:1）的可见文字 | 无低对比文本；`--ink-3` 各背景 ≥4.5 | 通过：home / graph / wiki / geo / map / power / rhythm / realms / foreshadow / anomalies 十个视图，去重后低对比文字 0 条 |
| 构建与肉眼验收 | `build.py --book output/fictional --out .tmp/ui-audit --with-anomalies --skip-validate` 与 `output/凡人修仙传 --delivery link`；桌面 1440 / 手机 390 截图与探针 | 卷题视觉不变且为真实 h2；疑点页题名统一、卡片压平；图例真实书可滚到底；地图/图谱提示为纸色；地点志章号单行；节奏排序下拉为下划线样式；控制台无报错 | 通过：十个视图的 `h2.view-title` 文本为 百科 / 地点志 / 版图 / 节奏 / 境界 / 伏笔 / 疑点（后接「8 条 · 第 1–120 章范围内」）；虚构书与真实书共 14 次视图加载 `errs` 均为空；真实书图谱图例 `overflow-y auto`、`pointer-events auto`、`scrollHeight 413 > clientHeight 395`，滚到底后末行「另有 233 个角色无关系连线（见百科）」完整可见；桌面与手机截图逐页检查无溢出/折行；图谱连线标签与节点标签为纸色/墨色 |
| 同步校验 | `python scripts/sync_skills.py` 后 `--check` | 副本一致 | 通过：写入 3 个；`缺 0 · 旧 0 · 余 0`（指纹 192b4f8ce39a） |
| demo 重建 | `python scripts/build.py --book "output/凡人修仙传" --delivery link --with-anomalies --out demo/` | 退出 0，产物含 `view-title` / `--gold-ink` / `EMOTION_INK` | 通过：554.7 KB，标记均存在，无旧版内联圆点色 |
| 重装验证 | 复制 `skills/novel-atlas/` 到临时目录独立构建 | 新用户安装包可独立构建且含本次修订 | 通过：`.tmp/reinstall/novel-atlas/scripts/build.py` 构建虚构书成功（2688.8 KB），含 `view-title` / `--gold-ink` / `EMOTION_INK` / `home-entries-note` / `dot out` / `--ink-3: #6C6351` |
| 方案门禁 | `python -m unittest tests.test_design_docs -q` | 转 ACTIVE 后合规 | 通过：转 ACTIVE 并回写结果后运行 `tests.test_design_docs`，OK |

## 7. 决策记录

- 2026-12-16：用户要求接着修复「可读性与设计一致性」；范围取检查报告 P1/P2 中的对比度、图例溢出、假标题、硬编码颜色、压平遗漏、章号折行与写死数量；键盘可达性、搜索深链、URL 状态与 CSS 重构留待后续。
- 2026-12-16：书面自审（未经逐项确认）：`--ink-3` 选 `#6C6351`（三档纸面均过 AA）；赭色文字新增 `--gold-ink`；情绪文字另建 `EMOTION_INK`；图例桌面端改为整块滚动；卷题改真实 `h2.view-title`；画布取色读一次 `CSS_VARS`；地图插画配色不动；疑点卡片压平为发丝线行。
- 2026-12-16（实现细节）：地图图例「层外关联地点」圆点的内联 `style="background:#9A9488"` 改为 `.dot.out` 类，由 `.map-legend i.dot.out { background: var(--ink-3); }` 着色；`.map-legend i.dot.hollow` 边框同步改 `var(--ink-3)`。
- 2026-12-16（实现细节）：地点志证据行保留「章号 + 首现标签」两行堆叠结构，只把首列改为 `max-content`、间距 `4px 12px` 并给 `.geo-ev-ch` 加 `nowrap`，保证「第 1 章」单行且不挤压正文列。
- 2026-12-16（实现细节）：`.geo-lv.l4` 文字取 `#6C6351`、底 `#F2EFE8`；疑点卡片压平后手机端内边距从主题层移入压平层（`13px 2px 12px`），避免被后续规则覆盖。
- 2026-12-16（实现细节）：疑点题名的副注记沿用 `.view h2 .n:before` 的朱砂圆点，显示为「疑点 · 8 条 · 第 1–120 章范围内」，与其它页副注记一致。
- 2026-12-16（实现细节）：`70-map-ui.js` 中地图关系置信度圆点的 `CONF_COLOR` 回退色与 `50/60/65/68/72-map-*.js` 的插画色板按「地图插画配色不动」保留。
- 2026-12-16（实现细节）：skill 副本是合并后的 `viewer.js`，旧色断言只查 `style.color = '#…'` 形式的内联赋值，避免误伤仍保留的 `PALETTE` / `STAGE_COLORS` / `EMOTION_COLOR` 等非文字色常量。
