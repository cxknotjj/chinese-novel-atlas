# skill 包单文件模板注入功能模块脚本

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-17 |
| 所属模块 | scripts |
| 需求来源 | 用户原话「目前蛊真人200章的输出页面中，图鉴页面无法打开」 |

## 1. 原始诉求

> 用户反馈 `output/蛊真人-200章/index.html` 的「图鉴」页面打不开。

现象：点击左侧卷目「图鉴」后仍停在总览，地址栏没有 `view=collections`，控制台无报错。`output/蛊真人-200章/` 的页面由 skill 包内模板（`skills/novel-atlas/scripts/build.py`）构建，而仓库根 `python scripts/build.py` 构建的同一本书图鉴页正常。

## 2. 目标与边界

**目标**

- 用 skill 包内模板构建带 `collections` 的书时，图鉴功能脚本被注入且位于启动代码之前，图鉴页可打开。
- 仓库多文件模板与 skill 包单文件模板共用同一套功能注入契约，构建时缺少注入位直接失败，不再静默产出半成品。
- 无 `collections` 的书用 skill 包模板构建时输出不引入功能脚本与占位残留。

**非目标**

- 不改变图鉴的数据结构、渲染逻辑与页面样式。
- 不改变 `collections.feature.*` 的注入条件（仍由 atlas 是否存在 `collections` 切片决定）。
- 不改为在 skill 包中平铺全部基础 JS 模块。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| 仓库模板构建正常、skill 模板构建失败 | `python scripts/build.py --book output/蛊真人-200章 --out .tmp/dbg/build-repo` 产物含 `COLLECTION_KIND_LABEL`；`python skills/novel-atlas/scripts/build.py ... --out .tmp/dbg/build-skill` 产物为 0 处 | 问题只在 skill 包单文件 `template/viewer.js` 路径 |
| 页面有图鉴卷目、模板与样式，缺功能脚本 | 构建产物含 `data-view="collections"`、`#collections` 模板与 CSS，但全文无 `collectionList` / `renderCollections` / `COLLECTION_KIND_LABEL` | HTML/CSS 注入正常，仅 JS 模块未注入 |
| 点击图鉴无反应 | `30-views.js` 的 `setView` 用 `isView` 校验 `VIEW_LABEL`；`VIEW_LABEL.collections` 只在 `85-collections.feature.js` 注册，缺失时回退 `home` | 功能 JS 未执行导致 `isView('collections')` 为 false |
| 根因在 `load_viewer_source` 的提前返回 | `skills/novel-atlas/template/viewer.js` 是 `sync_skills.py` 合并后的单文件，已无 `// __VIEWER_MODULES__` 占位；`assets.py:load_viewer_source` 在占位缺失时直接 `return js`，跳过 `features` 注入 | skill 包布局需要独立的注入位契约 |

事实与推断：已用无头 Chrome 点击复现（`visible view ['home']`，`#collections` 为空），并用两种模板分别构建对照确认。

## 4. 方案

1. `scripts/novel_atlas/export/assets.py`：
   - 新增 `render_merged_viewer(entry, tpl_path)`：把仓库多文件模块合并成 skill 包单文件 `viewer.js` 时，在 `*.feature.js` 按文件名排序应落入的位置保留注入位 `// __ATLAS_FEATURE__ <文件名>`（例如 85 位于 80 与 90 之间）。
   - `load_viewer_source(tpl_path, features)`：仓库占位布局保持原逻辑；合并单文件布局按 `features` 请求把注入位替换为功能脚本内容，未请求的注入位整行删除；请求的功能找不到注入位时 `SystemExit` 明确报错。
2. `scripts/sync_skills.py` 的 `generated()` 改用 `render_merged_viewer` 生成 skill 包 `template/viewer.js`，消除重复合并逻辑。
3. 新增回归测试：带图鉴的书分别用仓库模板与 skill 包模板构建，断言产物包含功能脚本关键标识且无注入位残留；无声明书用 skill 包模板构建不出现功能脚本与注入位。
4. 跑 `sync_skills.py` 同步副本，重建 `output/蛊真人-200章/index.html` 并用浏览器验收。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| skill 包模板形态 | 保持合并后的单文件 `viewer.js`，增加功能注入位 | 维持既有分发约定（包内模板只保留单 JS），不增加文件数与双形态读取 | 把全部基础模块平铺进 skill 包：文件数增加，且与既有打包约定冲突 |
| 注入位置 | 按文件名排序落在基础模块之间 | 功能脚本需在 90 启动代码前执行（注册 `VIEW_LABEL.collections` 并包装 `setView`），否则首屏 `?view=collections` 与首页入口失效 | 追加到 IIFE 末尾：启动代码已先执行 |
| 缺失注入位的行为 | 构建失败并提示重跑 `sync_skills.py` | 避免再次静默产出「有 tab 无脚本」的半成品 | 静默跳过 |

## 5. 影响范围、风险与回滚

- 影响：`scripts/novel_atlas/export/assets.py`、`scripts/sync_skills.py`、`skills/novel-atlas/template/viewer.js`（生成副本）、`skills/novel-atlas/scripts/na_export_assets.py`（生成副本）、`tests/test_collections.py`、`output/蛊真人-200章/index.html`（本地产物，git 忽略）、`bug.md`。
- 保持不变：仓库多文件模板的模块拼接顺序与输出、无 `collections` 书的页面内容、图鉴数据与前端渲染逻辑。
- 主要风险：生成副本与源不同步 → `sync_skills.py --check` 与 `test_skill_vendor` 拦住；注入位被误删 → 构建直接报错。
- 回滚：回滚本次提交并重跑 `sync_skills.py` 即可，无数据迁移。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 单元 / 契约 | `python -m unittest discover -s tests -v`（含新增 skill 模板注入回归） | 新回归先红后绿；全量测试通过 | 通过：新增断言在同步前先红（`COLLECTION_KIND_LABEL` 缺失），`sync_skills.py` 同步后 `tests.test_collections` 12 项通过；全量 `Ran 751 tests ... OK` |
| 真实书回归 | 用 skill 模板与仓库模板分别构建 `output/蛊真人-200章`，无头 Chrome 打开并点击「图鉴」 | 图鉴页渲染条目、控制台无报错；两种模板均含功能脚本 | 通过：仓库模板重建产物含 2 处 `COLLECTION_KIND_LABEL`；Chrome 点击后 URL `?cutoff=200&view=collections`、可见视图 `['collections']`、tab「蛊虫157 / 杀招5」、计数「蛊虫 · 157 条 · 第 1 / 32 页」、首页入口存在、`?view=collections&cutoff=200` 深链标题「蛊真人 · 图鉴 · 小说设定地图集」、控制台 `msgs []` |
| 重装验证 | 复制 `skills/novel-atlas/` 到临时目录后独立构建带图鉴的书 | 产物含图鉴脚本、无注入位残留 | 通过：`.tmp/reinstall-check` 独立构建产物 `COLLECTION_KIND_LABEL` 2 处、`__ATLAS_FEATURE__` 0 处；另跑样例 `validate.py --book output/fictional` 通过（2 条既有数据警告）与 `build.py` 成功 |

## 7. 决策记录

- 2026-12-17：收到用户反馈后定位为 skill 包合并版 `viewer.js` 丢失功能注入路径；本方案改动小且边界清晰，按仓库流程建 WIP 方案。无其他人在场，决策点做书面自审并注明未经用户确认：保持 skill 包单文件模板形态，用显式注入位替代隐式占位判断。
