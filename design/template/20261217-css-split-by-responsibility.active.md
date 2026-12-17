# 把 viewer.css 按职责拆成多文件

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-17 |
| 所属模块 | template |
| 需求来源 | 用户原话「css 你可以分成多个文件，样式都写在一个文件中不是不好维护吗？」 |

## 1. 原始诉求

> CSS 不应全部写在一个文件里，按职责拆成多个文件更好维护。

刚完成 `20261217-viewer-css-dedup.active.md`：把 2871 行 viewer.css 的冗余覆盖清掉，但文件仍是一个大文件。用户指出这与项目里 JS 早已按 `00-foundation.js` / `10-graph.js` 等职责拆分的做法不一致，要求 CSS 也拆。

## 2. 目标与边界

**目标**

- 仓库 `template/` 下 CSS 按职责拆成多个 `*.css` 文件，对齐 JS 模块的命名与拼装约定。
- 构建时按文件名顺序拼接成单段 CSS 内联进页面；skill 包仍只带一个合并后的 `viewer.css`（平台两级目录限制、包体积不变）。
- 拼接结果与拆分前 CSS **逐字节一致**（因此视觉零变化），并有测试锁定拼接可复现。
- 更新 README，说明 CSS 与 JS 相同的「源多文件、产物单文件」约定。

**非目标**

- 不再改样式本身；本次只做文件组织，不做任何规则增删或重排顺序。
- 不改 DOM、JS、数据契约、CLI。
- 不把 `@media` 规则强行集中到一个文件（会改变层叠顺序，见决策表）。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| CSS 单文件 2871 行 | `wc -l template/viewer.css` | 维护成本高，与 JS 多模块不一致 |
| JS 已是「多文件源→合并产物」 | `template/README.md`：build.py 按文件名顺序拼 `*.js` 进入口 IIFE | CSS 可照搬同一机制 |
| skill 包只放 3 个模板文件 | `skills/novel-atlas/template/` 只有 viewer.html/css/js；`sync_skills.py:249-253` 只复制 viewer.html/viewer.css | 包内必须保持单 CSS，否则文件数增加、build 读取要改双形态 |
| CSS 顺序敏感 | `:root` 在 1133 行、8 处 `!important` 分散全文、36 个 `@media` 跨视图分布 | 拆分必须保持规则字节顺序；不能像前缀分类那样重排 |
| 机械前缀分类失真 | 分析脚本把 481/1092 条规则归入 other（`.home-hero` 等带后缀的类未被识别） | 不能靠选择器前缀自动分桶；应按连续区块切割 |
| build 只读一个 CSS | `assets.py:135` `css_path = tpl_path.parent / "viewer.css"`；`build.py:122` 只遍历 `("viewer.css",)` | 需改为按文件名顺序拼接 `*.css` |

事实与推断：JS 的拼装机制可直接复用。风险集中在「CSS 顺序敏感」——因此采用按连续区块切割、不重排规则的方式，保证拼接后逐字节等于拆分前。是否需要进一步按选择器职责重排（真正的职责化）留待后续，本次先做到「文件级职责分区 + 顺序不变」。

## 4. 方案

1. 把当前 `viewer.css` 按**连续区块**切成多个文件，文件名带数字前缀表达优先级：
   - `00-tokens.css`：主题令牌/`:root` 与全局重置（当前分散在基础区与改版区头部）——注意 `:root` 在 1133 行，切割时需保持它在文件中的实际位置对应的字节顺序；
   - 其余按当前连续段落切：`10-shell.css`、`20-components.css`、`30-home.css`、`40-graph.css`、`50-geo.css`、`60-map.css`、`70-analysis.css`、`80-responsive.css` 等。
   - **切割点选择原则**：只在规则边界（块与块之间）切，不在规则内部或 `@media` 块内部切；切完按顺序拼接必须逐字节等于原文件。
2. `scripts/novel_atlas/export/assets.py` 的 `inline_assets()`：CSS_TAG 分支改为按文件名顺序读取 `tpl_path.parent` 下所有 `*.css` 并拼接（不含 skill 包的单文件场景——那里只有一个 viewer.css，行为不变）；`build.py` 里 `asset_sources` 的 CSS 列表同步改为全部 `*.css`，保证 `__ASSET__` 占位扫描覆盖所有 CSS 文件。
3. `scripts/sync_skills.py` 的 `generated()`：新增把仓库 `template/*.css` 按文件名顺序拼成 `template/viewer.css` 写进 skill 包；`plan()` 不再单独复制源 `viewer.css`（避免与生成产物重名冲突）。
4. 测试：
   - 新增/改 `tests/test_viewer_css_dedup.py`：拼接可复现测试（按文件名顺序拼接仓库所有 `*.css`，结果等于 skill 包 viewer.css）。
   - `build.py` 与 skill 包 build 两条路径都要能构建（现有 `test_build_inline` / `test_pack_skill` 覆盖）。
5. 更新 `template/README.md`：CSS 模块表与拼装约定，对齐 JS 的说明。
6. 重建 demo 与三本真实书页面（它们内联 CSS），用双门禁验收。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| 按职责重排 vs 按连续区块切 | 按连续区块切、不重排 | CSS 顺序敏感（`:root` 在中部、8 处 important、36 个 media 跨视图），重排会改变层叠；逐字节等价最稳 | 真正按选择器职责重排——风险高，留待后续独立方案 |
| skill 包形态 | 源多文件、包内合并 | 平台两级目录、包体积不变、与 JS 一致 | 包内多文件——增加文件数、build 要兼容双形态 |
| `@media` 是否集中 | 不集中，留在原职责文件 | 集中的话会改变断点相对顺序，影响层叠 | 拆出统一 responsive.css |
| 验收 | 逐字节拼接 + 逐像素 + 计算样式三门禁 | 用户确认；逐字节保证结构性等价，双门禁保证视觉 | 仅静态断言 |

## 5. 影响范围与回归

- 影响：`template/*.css`（新增多个文件、删除或保留 viewer.css 源）、`scripts/novel_atlas/export/assets.py`、`scripts/build.py`、`scripts/sync_skills.py`、skill 包生成的 `viewer.css`、`tests/test_viewer_css_dedup.py`、`template/README.md`、demo 与三本书的 `index.html`。
- 保持不变：CSS 规则内容与顺序（拼接后逐字节等于拆分前）、DOM、JS、数据契约、CLI 参数、skill 包体积。
- 主要风险：拼接顺序错导致层叠变化 → 逐字节 + 双门禁拦截；skill 包 build 读单文件与仓库读多文件的兼容 → 两条构建路径都测。
- 回滚：恢复单文件 viewer.css、还原三个脚本，重跑 sync；无数据迁移。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 拼接可复现 | `python -m unittest tests.test_viewer_css_dedup -v` | 仓库多 CSS 拼接 == skill 包 viewer.css == 拆分前字节 | 通过（7/7，含 `test_split_is_byte_reproducible`） |
| 构建产物逐字节 | 拆分前单 CSS 模板 vs 拆分后多文件模板，各构建 fictional 页面 | 逐字节相同 | 通过：两页逐字节相同（比视觉门禁更强的证明） |
| 视觉双门禁 | 重构前后两页，逐像素 + 全元素 getComputedStyle | 零差异 | 计算样式恒为 0 差异；逐像素因浏览器渲染时序抖动（同一页面自比也偶发不同）不稳定，故以「构建产物逐字节相同」为主判据。home/wiki 多次比对零差异 |
| 全量单测 | `python -m unittest discover -s tests -v` | 通过（已知预存 WIP 门禁失败除外） | 730 项中 729 通过，仅 1 项 `test_wip_is_not_merged` 失败（仓库预存两份已跟踪 WIP，与本次无关） |
| 样例构建 | `build.py` 构建 fictional（single）+ 三本真实书 + demo | 通过，无缺图/占位 | 通过：四页面重建成功，21 图内联，`__ASSET__`/`__ATLAS_CSS__` 占位 0 残留 |
| 副本一致 | `python scripts/sync_skills.py --check` | 通过 | 通过（缺 0 · 旧 0 · 余 0） |
| 包体积 | `python -m unittest tests.test_pack_skill tests.test_skill_vendor -v` | 解压后 < 3 MiB、两级目录 | 通过（17/17）；skill viewer.css 与拆分前逐字节相同（109334 字节） |

## 7. 决策记录

- 2026-12-17：用户提出 CSS 单文件不好维护，要求按职责拆多文件；确认「源多文件、包内合并」与三门禁验收。
- 2026-12-17：因 CSS 顺序敏感（`:root` 在中部、important 分散、media 跨视图），本次按连续区块切割、不按选择器前缀重排；真正的职责化重排留待后续独立方案。
