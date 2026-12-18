# 境界页顶部导航：角色境界轨迹 / 战斗记录

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-18 |
| 所属模块 | template |
| 需求来源 | 用户原话：「为境界界面也添加一个顶部导航栏吧，像百科那样，目前导航栏的内容有角色境界轨迹，战斗记录」 |

## 1. 原始诉求

> 为境界界面也添加一个顶部导航栏吧，像百科那样，目前导航栏的内容有角色境界轨迹，战斗记录

境界页目前把「境界阶梯」「各角色境界轨迹」「战斗记录」三块纵向堆在同一页，需要像百科那样在页顶放分类切换条，两个标签为「角色境界轨迹」「战斗记录」。

## 2. 目标与边界

**目标**

- 境界页卷题下新增 `.realm-tabs` 切换条，按钮 `.realm-tab`：「角色境界轨迹」（计数=有轨迹的角色数 chars.length）、「战斗记录」（计数=战斗条数 battles.length），样式、交互（朱砂选中下划线、禁用空标签、横向滚动）与百科 `.wiki-tabs` 对齐。
- 内容分成两个 `.realm-panel` 面板：`data-realm-panel="gantt"`（境界阶梯 + 各角色境界轨迹 + 轨迹分页）与 `data-realm-panel="battle"`（战斗记录 + 分页，保留 `battle-section` 类）；点标签切换显示并重置滚动到顶部；当前标签无内容时临时回退到有内容的标签（同百科），不覆盖用户选择。
- 修复懒加载依赖：`realms` 视图实际读取 `CHAPTERS` 的 `battles`，`VIEW_DOMAINS.realms` 补上 `chapters`（同步更新域契约测试）；否则按域加载的 demo 里战斗记录恒为 0。
- 原分页贴底布局延续：`.realm-panel` 为纵向 flex + `flex:1 0 auto`，面板内 `.realm-pager` / `.battle-pager` 的 `margin-top:auto` 仍把分页条压到页面底。

**非目标**

- 不改境界阶梯、甘特图、战斗记录本身的数据/渲染/分页逻辑。
- 不加新的标签（如不单独给「境界阶梯」建 tab，仍归在「角色境界轨迹」面板内）。
- 不改百科标签行为，不改变其他视图域依赖。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| 境界页三块全堆在一页 | `tpl-realms-page` 顺序为 阶梯→轨迹→战斗；`#realms` 固定 `view-title` | 需要分面板与切换条 |
| 百科已有成熟切换条 | `40-wiki-geo.js` 动态生成 `.wiki-tabs/.wiki-tab`（含 `.n` 计数、禁用空标签、`wikiTab` 状态）；`82-theme-stage.css` 样式 | 境界标签沿用同一套图形与 CSS 规则（合并选择器，不复制粘贴） |
| 分页贴底依赖直系结构 | `82-theme-stage.css` 原先 `#realms .battle-section` 承担 flex 撑开，`#realms .realm-pager` / `.battle-pager` `margin-top:auto` | 面板需接管 flex 撑开，类名从 `.battle-section` 改挂 `.realm-panel`（测试同步） |
| demo 战斗记录为空 | 实测 demo（按域加载）战斗页签计数 0，但 `output/凡人修仙传/atlas/chapters.json` 有 24 章 26 场战斗；`VIEW_DOMAINS.realms` 只声明 `entities, relations` | 境界页本来就有缺依赖（战斗列表读 CHAPTERS）；本次补 `chapters` |
| 各书战斗量 | 凡人 26、蛊真人 356、遮天 3、fictional 2 | 战斗页签在有数据时可切换；无数据书（抽样书）保持禁用 |

## 4. 方案

- `template/viewer.html`：`tpl-realms-page` 加 `<div class="realm-tabs"></div>`，包两个 `.realm-panel`（`gantt` 含阶梯与轨迹及 `realm-pager`；`battle` 带 `battle-section` 含战斗列表与 `battle-pager`）。
- `template/80-analysis.js`：新增 `let realmTab = 'gantt'`；`renderRealms()` 构建 `realmTabs` 数据与回退 `activeRealmTab`，动态生成标签按钮，按 `p.hidden = p.dataset.realmPanel !== activeRealmTab.key` 显隐面板，绑定点击切换（防重复/禁用拦截、`renderRealms(); views.realms.scrollTop = 0`）。
- `template/00-foundation.js`：`VIEW_DOMAINS.realms` 加 `'chapters'`；`tests/test_lazy_domains.py` EXPECTED 同步。
- `template/82-theme-stage.css`：把 `#wiki .wiki-tabs/.wiki-tab` 规则合并扩展为 `#wiki ..., #realms ...`；`#realms .battle-section` flex 规则改 `#realms .realm-panel`（`> * flex-shrink:0`）。
- `template/70-analysis.css` 手机 tab 规则、`template/84-theme-responsive.css` 右缘淡出遮罩选择器同步扩展 `#realms .realm-tabs/.realm-tab`。
- `tests/test_pager_page_size.py`：战斗区 flex 断言改 `.realm-panel`；`tests/test_ui_polish.py` 淡出正则允许合并选择器；新增 `tests/test_realm_tabs.py` 结构契约（模板/JS/CSS/demo）。
- 同步 skill 副本并重建 demo 与三本真实书。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| 境界阶梯归属 | 归入「角色境界轨迹」面板 | 用户指定导航只有两项；阶梯是理解轨迹的前置说明 | 单独设第三 tab（不符用户列出的两项） |
| 标签样式 | 与百科共用同一组 CSS 选择器 | 视觉/行为一致，单一来源，避免复制规则漂移 | 另写一套 `.realm-tab` 规则（重复且易不一致） |
| 懒加载依赖 | `realms` 域加 `chapters` | 战斗记录来自章节 `battles`，不补则按域加载页面为空 | 保留 0 条（功能失效） |
| 样式测试 | 更新 `test_ui_polish` 与 `test_pager_page_size` 旧选择器正则 | 规则合并后选择器变化属预期契约变更 | 为过测试保留重复 `.battle-section` 规则（双份样式） |

## 5. 影响范围、风险与回滚

- 影响：`viewer.html`、`80-analysis.js`、`00-foundation.js`、`82-theme-stage.css`、`70-analysis.css`、`84-theme-responsive.css`、`tests/test_realm_tabs.py`（新）、`tests/test_lazy_domains.py`、`tests/test_pager_page_size.py`、`tests/test_ui_polish.py`；同步后的 `skills/novel-atlas/`；重建的 demo 与三本真实书。
- 保持不变：阶梯/甘特/战斗数据与渲染、分页贴底行为、百科标签、其他视图。
- 主要风险：隐藏面板依靠全局 `[hidden]{display:none!important}`；flex 撑开主体从 `.battle-section` 迁到 `.realm-panel`，需确认两标签下分页都贴底（截图核对）。
- 回滚：单提交内改动，`git revert` 后同步并重建页面。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 新增/相关契约 | `python -m unittest tests.test_realm_tabs tests.test_lazy_domains tests.test_pager_page_size tests.test_ui_visual_polish tests.test_ui_polish tests.test_readability_consistency -v` | 通过 | 通过：Ran 24 tests in 0.333s, OK（修了测试里 skill 副本读 80-analysis.js 不存在 → 回退 viewer.js，及两处旧选择器正则） |
| 全量单测 | `python -m unittest discover -s tests -v` | 通过 | 通过：Ran 837 tests in 148.4s, OK |
| 真实渲染 | Chrome 无头 demo 1440/390：默认轨迹页签、点战斗页签、切回；核对标签计数、面板显隐、分页贴底、无报错 | 正常 | 通过：1440 标签「角色境界轨迹 178」「战斗记录 26」，点战斗后 `panels [gantt hidden:true, battle hidden:false]`、切回恢复、`scrollTop:0`、两个面板高度均 577 贴底、`errs:[]`；390 两标签 x14/w127 与 x167/w88 同排、截图正常 |
| 产物重建 | 重建 demo 与三本真实书；`python scripts/sync_skills.py --check` | 通过 | 通过：demo 585.2 KB、凡人 3843.6 KB、蛊真人 6336.6 KB、遮天 2448.4 KB；skill 指纹一致（`5dc6e84f572b`） |

## 7. 决策记录

- 2026-12-18：用户要求境界页顶部导航仿百科，含「角色境界轨迹」「战斗记录」两项；境界阶梯归入轨迹面板，战斗面板保留 `battle-section`。
- 2026-12-18：实测按域加载的 demo 战斗记录为 0，确认 `realms` 域缺 `chapters` 依赖并补上；同步更新域表测试。
- 2026-12-18：为复用百科 tab 样式而合并 CSS 选择器，同步迁移两处旧测试正则（分页贴底 flex 选择器、移动端淡出遮罩）。
