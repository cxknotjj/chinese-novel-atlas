# 分页条支持选择每页展示条数，各列表默认 5 条

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-15 |
| 所属模块 | template |
| 需求来源 | 用户原话：「为模板的分页功能添加一个选择一页展示数量的功能吧」 |

## 1. 原始诉求

> 为模板的分页功能添加一个选择一页展示数量的功能吧。

模板里 6 处列表共用同一个分页组件 `pagerEl`（`template/40-wiki-geo.js:9`），每处每页条数是写死的常量：百科 24、战力 10、节奏 30、境界人物 15、境界战斗 15、伏笔 15。用户希望分页条上能选择一页展示多少条。

## 2. 目标与边界

**目标**

- 全部分页（百科 4 个分类、战力、节奏章节明细、境界人物、境界战斗、伏笔）的分页条内都能选择每页条数。
- 选项 5 / 10 / 20 / 30 / 50，默认 5。
- 每个列表各自记住自己的每页条数；仅本次浏览有效（刷新回默认，不写 localStorage）。
- 切换每页条数后该列表回到第 1 页。

**非目标**

- 不改各列表的默认排序、筛选、数据切片与后端 `slices.py`。
- 不做 localStorage 持久化、不加「全部」选项。
- 不改章节详情、图谱、地图等其他视图。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| 6 处分页共用 pagerEl | `template/40-wiki-geo.js:9` 定义，调用点在 `40-wiki-geo.js:126`、`80-analysis.js:131/285/503/530/690` | 在 pagerEl 里统一加选择器，一处改动全生效 |
| 每页条数写死常量 | `WIKI_PAGE_SIZE=24`（`40-wiki-geo.js:4`）、`POWER_PAGE_SIZE=10`、`CH_PAGE_SIZE=30`、`REALM_PAGE_SIZE=15`、`BATTLE_PAGE_SIZE=15`、`FS_PAGE_SIZE=15`（`80-analysis.js:5/210/344/345/554`） | 需要改成按列表 attr 读取的可变状态，默认 5 |
| 单页时 pagerEl 返回 null | `40-wiki-geo.js:11` `if (pages <= 1) return null;` | 若直接沿用，选了大档位（如 50）使页数变 1 后分页条消失、无法再调回；需保留 total>最小档位时的分页条（见方案） |
| 分页点击由各渲染函数自行绑定 | 各 `renderX()` 里对 `[data-<attr>]` 绑 click，重渲染前把页码归零或保持 | 选择器 change 用同一模式：更新该列表条数 → 页码归零 → 重渲染 |
| 没有分页相关测试 | `tests/` 下仅 `test_rhythm_chapter_sort.py` 触及分页文案 | 新增 `tests/test_pager_page_size.py`，双副本结构断言 + node 执行纯函数 |
| 节奏排序用会话内变量 | `80-analysis.js:213` `let chSort='ch'`，决策记录「仅本次浏览」 | 每页条数同样用模块变量，不持久化 |

事实与推断：全部读码确认。无未验证假设。

## 4. 方案

在 `template/40-wiki-geo.js` 的 pagerEl 附近新增共享状态与纯函数：

```js
const PAGER_SIZES = [5, 10, 20, 30, 50];
const DEFAULT_PAGE_SIZE = 5;
const pagerSizes = {};            // attr -> 每页条数（仅本次浏览）
function pageSizeOf(attr) {
  return pagerSizes[attr] || DEFAULT_PAGE_SIZE;
}
```

`pagerEl(total, page, size, attr, onSizeChange)`：
- 在分页条里生成 `select.pager-size`（选项来自 `PAGER_SIZES`，当前选中 `size`），change 时写 `pagerSizes[attr] = +value` 并调用 `onSizeChange()`（由调用方把对应页码归零并重渲染）。
- 单页隐藏条件改为：`if (total <= PAGER_SIZES[0]) return null;`（total ≤ 5 时无论选哪档都只有 1 页，隐藏；否则即使当前 1 页也保留分页条，避免选了大档位后分页条消失无法调回）。

各列表调用点把写死的常量换成 `pageSizeOf(attr)`，并传回调重置页码：

| 列表 | attr | 回调 |
|---|---|---|
| 百科（4 个 tab 共用各自 attr） | `wchar`/`wother`/`wplace`/`wconcept` | `wikiPages[active.attr] = 0; renderWiki(); views.wiki.scrollTop = 0` |
| 战力 | `powerpage` | `powerPage = 0; renderPower()` |
| 节奏章节明细 | `chpage` | `chPage = 0; renderRhythm()` |
| 境界人物 | `realmpage` | `realmCharPage = 0; renderRealms()` |
| 境界战斗 | `battlepage` | `realmBattlePage = 0; renderRealms()` |
| 伏笔 | `fspage` | `fsPage = 0; renderForeshadow()` |

`template/viewer.css` 增加 `.pager select.pager-size` 样式（沿用 `.ch-sort` / 分页按钮的配色与变量）。
新增 `tests/test_pager_page_size.py`：双副本（`template/` 与 `skills/novel-atlas/template/`）断言共享状态、选项集合、各 attr 使用 `pageSizeOf`；用 node 执行 `PAGER_SIZES`/`DEFAULT_PAGE_SIZE`/`pageSizeOf` 纯函数断言默认 5、按 attr 独立、未设置回默认。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| 生效范围 | 全部分页（6 处共用 pagerEl） | 用户选「全部分页」；共用组件一处改动全生效 | 只改节奏页 |
| 选项与默认 | 5 / 10 / 20 / 30 / 50，默认 5 | 用户明确给出 | 保留各列表原默认（24/10/30/15） |
| 状态粒度 | 每个列表各自记（按 attr），仅本次浏览，不写 localStorage | 用户选「每个列表各自记」；与节奏排序的「仅本次浏览」一致 | 全局共用一档；localStorage 持久化 |
| 控件位置 | 分页条内 | 用户选「分页条内」 | 列表标题行 |
| 单页隐藏规则 | total ≤ 5 才隐藏；total > 5 即使 1 页也保留分页条 | 避免选 50 后分页条消失、无法调回 | 沿用 pages<=1 直接隐藏 |
| 版本与 CHANGELOG | 本次不升 VERSION、不写 CHANGELOG | 与节奏排序一致，发布时单独升 | 在功能提交里直接改版本号 |

## 5. 影响范围、风险与回滚

- 影响：`template/40-wiki-geo.js`、`template/80-analysis.js`、`template/viewer.css`；同步产物 `skills/novel-atlas/template/`；`demo/` 需重建；新增 `tests/test_pager_page_size.py`。
- 保持不变：章节/实体等数据契约、后端脚本、排序与筛选逻辑、各视图的其他交互。
- 主要风险：
  - 默认 5 条后，原先默认一页的列表（如 15 条的伏笔/境界）会出现分页条，页面变长 → 预期行为，属用户选定默认值。
  - 同步漂移：只改源模板会让 `test_skill_vendor` 失败 → 改完跑 `sync_skills.py` 并 `--check`。
  - 百科 4 个 tab 共用 `active.attr`：切换 tab 各自独立记，需保证回调用的是当前 `active.attr`。
- 回滚：纯前端改动，revert 对应提交即可；无存储键与数据迁移。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 新增回归 | `python -m unittest tests.test_pager_page_size -v` | 双副本结构断言 + node 纯函数断言通过 | 通过：2 项全过 |
| 全量测试 | `python -m unittest discover -s tests -q` | 全绿 | 通过：676 项全过（基线 674 + 新增 2） |
| JS 语法 | `node --check template/80-analysis.js && node --check template/40-wiki-geo.js` | 无语法错误 | 通过 |
| 同步校验 | `python scripts/sync_skills.py` 后 `--check` | 缺 0 · 旧 0 · 余 0 | 通过：副本一致（指纹 b9b857a50f1d） |
| demo 重建 | `python scripts/build.py --book "output/凡人修仙传" --delivery link --with-anomalies --out demo/` | 退出 0，产物含 `pager-size` / `PAGER_SIZES` | 通过：549.2 KB；产物含 `PAGER_SIZES = [5, 10, 20, 30, 50]`、`className='pager-size'`、`每页 ${n} 条` 生成逻辑 |
| 方案门禁 | `python -m unittest tests.test_design_docs -q` | 转 ACTIVE 后合规 | 通过：转 ACTIVE 后复跑确认 |

## 7. 决策记录

- 2026-12-15：grill 四问，用户答复：生效范围「全部分页」；每页选项「5/10/20/30/50，默认值为 5」；记忆方式「每个列表各自记」；控件位置「分页条内（推荐）」。
- 2026-12-15：实现细节补充：单页隐藏条件从 `pages <= 1` 调整为 `total <= PAGER_SIZES[0]`，避免选大档位后分页条消失无法调回；切换条数后重置到第 1 页。
- 2026-12-15：实现偏离修正——初版只在基础样式区加了 `.pager select.pager-size`（白底实框圆角），但主题覆盖区把分页按钮改成了「透明底 + 下划线文字」风格，下拉未同步覆盖，视觉上像外来控件。已在主题区补覆盖（透明底、下划线、`--ink-3`、14px），并把「两处样式都存在且主题区为下划线风格」加进 `test_pager_page_size.py` 断言，防止回归。
