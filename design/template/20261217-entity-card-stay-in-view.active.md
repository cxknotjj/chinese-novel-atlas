# 百科 / 图鉴点实体卡片留在当前视图打开详情抽屉

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-17 |
| 所属模块 | template |
| 需求来源 | bug.md #82 |

## 1. 原始诉求

> 百科、图鉴页点击实体档案会跳转到图谱，应留在当前视图打开详情

bug.md #82 的定位：`template/40-wiki-geo.js` 的 `renderWiki` 卡片点击分支对 `rec._kind === 'entity'` 调用 `setView('graph'); select(id, { center: true })`；`template/85-collections.feature.js` 对 `row.kind === 'entity'` 同样切图谱；概念、地点等非实体条目则留在原视图打开详情，行为不一致。预期：百科、图鉴内点击档案留在当前视图打开实体详情抽屉（只 `select(id)`，不 `setView('graph')`；居中/高亮只在图谱视图内执行），修复后同步重建产物并做浏览器回归。

## 2. 目标与边界

**目标**

- 百科卡片点击实体：留在百科视图，打开实体详情抽屉（`select(id)`）。
- 图鉴卡片点击实体：留在图鉴视图，打开详情抽屉（`select(row.item.id)`）。
- `select()` 里图谱专属副作用（`ensureNodeVisible` 调筛选、`pulseNode`、`centerOn`）只在 `curView === 'graph'` 时执行。
- 图谱内点击节点、搜索跳图谱、地点志实体按钮跳图谱等既有入口行为不变。

**非目标**

- 不改地点（`openPlace`）、设定（`renderLite`）的点击行为。
- 不改面板内容与布局、不改 CSS。
- 不把地点志 `data-ent` 与搜索结果改成留在原视图：它们本来就是「定位到图谱」的入口。
- 不改 atlas 数据与导出。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| 百科卡片对实体先切图谱再选中 | `template/40-wiki-geo.js:188-190`（改前）：`if (rec && rec._kind === 'entity') { setView('graph'); select(id, { center: true }); }` | 打断百科浏览；地点走 `openPlace`、设定走 `renderLite` 都留在原视图 |
| 图鉴卡片对实体同样切图谱 | `template/85-collections.feature.js:211-213`（改前）：`if (row.kind === 'entity') { setView('graph'); select(row.item.id, { center: true }); }` | 与图鉴里的概念条目行为不一致 |
| `select()` 无条件做图谱副作用 | `template/20-graph-interaction.js:242-246`（改前）`ensureNodeVisible(id)`；`:325-327`（改前）`pulseNode(picked); if (opts.center && picked) centerOn(picked, true);` | 即使不切视图，从百科打开实体也会悄悄重置图谱筛选（`groupFilter` / `graphScope`）并预移镜头 |
| 地点志与搜索明确要跳图谱 | `template/40-wiki-geo.js:500-501`（`views.geo [data-ent]`）、`template/90-search-boot.js:102` | 这两处是用户显式要看关系/定位，保留原行为 |
| `curView` 在同一闭包内可读 | 各模块按文件名拼进 `template/viewer.js` 的同一个 IIFE，`30-views.js` 的 `let curView` 对 `20-graph-interaction.js` 可见 | 可以在 `select()` 内直接判断当前视图 |

## 4. 方案

1. `template/40-wiki-geo.js`：百科卡片点击的实体分支改为只 `select(id)`，不 `setView('graph')`。
2. `template/85-collections.feature.js`：卡片点击统一为 `select(row.item.id)`（实体由 `select` 渲染完整面板，非实体由 `select` 转 `renderLite`）。
3. `template/20-graph-interaction.js` 的 `select()`：加 `const inGraph = curView === 'graph'`；`ensureNodeVisible` 只在 `inGraph` 时调用，`pulseNode` / `centerOn` 包在 `if (inGraph) { ... }` 里。这样所有非图谱入口（百科、图鉴、境界列表）都留在当前视图并只开抽屉，图谱内行为完全不变。
4. 新增 `tests/test_entity_card_navigation.py`：对仓库 `template/` 与 skill 合并副本分别断言三处契约（百科只 `select(id)` 不切图谱、图鉴只 `select(row.item.id)` 不切图谱、`select()` 的图谱副作用包在 `inGraph` 里）。
5. 同步 skill 副本（`sync_skills.py`）、重建 `demo/index.html` 与本地真实书页面，用 Chrome 无头（CDP）实测百科/图鉴点击。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| 百科 / 图鉴实体点击 | 只 `select(id)`，不切视图 | bug 预期；与地点、设定条目一致 | 保留跳图谱：用户明确反馈打断浏览 |
| 图谱副作用收口位置 | `select()` 内按 `curView` 判断 | 一处收口，百科/图鉴/境界列表同时受益；不会漏改入口 | 每个调用点自己传 `opts`：入口多、易漏 |
| 地点志 `data-ent` / 搜索 | 保持跳图谱 | 它们是显式定位入口，超出本 bug 范围 | 一并改成留在原视图：改变既有交互，未经确认 |

## 5. 影响范围、风险与回滚

- 影响：`template/20-graph-interaction.js`、`template/40-wiki-geo.js`、`template/85-collections.feature.js`、`skills/novel-atlas/template/{viewer.js,85-collections.feature.js,_VENDORED.md}`、`demo/index.html`、`tests/test_entity_card_navigation.py`。
- 保持不变：面板内容与布局、图谱内点击/居中/脉冲、地点志与搜索跳转、非实体条目点击、atlas 数据与样式。
- 主要风险：从非图谱视图打开实体后，面板里关系项 `data-goto` 仍调 `select(t, { center: true })`，此时 `inGraph` 为假，只在面板内切换实体、不动图谱镜头——符合预期；图谱视图内 `inGraph` 为真，行为与改前一致。
- 回滚：回滚本次提交即可；无数据迁移。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 失败复现 | 先写 `tests/test_entity_card_navigation.py` 再同步 skill，跑 `pytest tests/test_entity_card_navigation.py` | 旧代码 / 旧 skill 副本失败 | 通过：模板源改后通过、旧 skill 副本 1 项失败（`skills/novel-atlas/template` 仍为旧逻辑），同步后全过 |
| 单元 / 契约 | `python -m pytest tests/test_entity_card_navigation.py -q` | 三处契约在 `template/` 与 skill 副本都成立 | 通过：1 passed, 2 subtests passed |
| 真实渲染回归 | Chrome 无头（CDP）打开 `output/蛊真人-200章/index.html?view=wiki`，点百科实体卡片「方源」；再切图鉴点「春秋蝉」 | URL 保持原视图、`stage` 仍隐藏、当前视图仍显示、详情抽屉打开且名称一致 | 通过：百科点击后 `?view=wiki&cutoff=200`、`stageHidden=true`、`panelOpen=true`、`panelName=方源`；图鉴点击后 `?view=collections&cutoff=200`、`collectionsHidden=false`、`panelOpen=true`、`panelName=春秋蝉` |
| 样例校验 / 构建 | `python scripts/validate.py --book output/fictional`、`python scripts/build.py --book output/fictional --out .tmp/rebuild-fictional --with-anomalies` | 通过 | 通过：校验通过（警告 2：规则8 / 空间各 1）；构建成功 2320.5 KB |
| 全量测试 | `python -m unittest discover -s tests` | 全绿 | 通过：752 tests OK |
| 重装验证 | `python scripts/pack_skill.py --out .tmp/reinstall-bug82/novel-atlas` 解压后用包内 `build.py` 构建蛊真人-200章 | 干净包产物含新逻辑 | 通过：144 文件 / 1.82 MB；产物含 `const inGraph = curView === 'graph'` 与 `select(row.item.id)`；`sync_skills.py --check` 指纹 17e2e3590d3b、`sync_version.py --check` 4.14.0、`release_check.py` 通过 |

## 7. 决策记录

- 2026-12-17：创建 WIP（小型缺陷修复，但涉及用户可感知的点击导航变化，按约定补方案）。确定只改百科与图鉴两处入口、图谱副作用在 `select()` 内按 `curView` 收口；地点志 `data-ent` 与搜索保持跳图谱。
- 2026-12-17（结案）：测试与 Chrome 实测通过，方案转 ACTIVE；`bug.md` #82 标记已解决。未重建 `output/fictional/index.html`：该文件自 2026-12-11 起就落后于当前模板（bug #78 的 CSS 拆分等改动未重建它），单独重建会把大量无关模板差异混入本次修复。
