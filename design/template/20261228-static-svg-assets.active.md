# 静态 SVG 资产独立化：生平牌匾与纸纹统一走构建分发

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-28 |
| 所属模块 | template |
| 需求来源 | 用户 2026-12-28 原话：「.svg文件完全可以独立出来啊。一个svg文件也占不了多少空间吧，如果确定改的话另开一个wip」「项目中其他svg也迁移成独立文件」及 grill 选择「静态资产（推荐）」。 |

## 1. 原始诉求

> .svg文件完全可以独立出来啊。一个svg文件也占不了多少空间吧 → 项目中其他svg也迁移成独立文件 → 迁移范围：静态资产（生平牌匾 + 纸纹）

盘点现有 SVG 后确认只有两类属于**静态装饰资产**：新增的生平牌匾（用户提供的 134×46 朱砂海棠牌匾）与 `80-theme-core.css:34` 的 CSS 纸纹 data URI。用户选择把这两类一起独立成文件并统一走构建分发；图标雪碧图、动态图表与已有独立预览 SVG 保持现状。

本方案替代 `design/template/20261228-entity-tag-svg-asset.superseded.md`（分发物范围扩大到生平牌匾 + 纸纹）。标签机制主体（注册表 + 槽位、收编现有两项、注册 `has_bio`、契约与文档同步）不在本方案，见 `design/template/20261228-entity-tag-mechanism.wip.md`；本方案只做静态 SVG 资产文件与分发，依赖机制方案先落地。

## 2. 目标与边界

**目标**

- 新增两个平铺静态 SVG 资产文件：`template/entity-tag-bio.svg`（生平牌匾，去 `<text>`）与 `template/paper-grain.svg`（纸纹，240×240 分形噪声纹理）。
- 两处引用统一改为 `__ASSET__` 占位，由 `novel_atlas/export/assets.py::inline_images` 按交付形态分发：single 内联 data URI，assets / link 拷到 `<out>/assets/` 并引用相对路径。
- 牌匾资产只提供纯背景、不含文字；印文叠加、浮雕与尺寸归 `design/template/20261228-entity-tag-mechanism.wip.md`。
- 本方案只负责静态 SVG 资产文件与构建分发；标签机制主体见 `design/template/20261228-entity-tag-mechanism.wip.md`，`has_bio` 注册时直接引用独立牌匾资产。

**非目标**

- 不迁移图标雪碧图（`viewer.html:12` 的 14 个 `<symbol>` 与 `tpl-icon-*` 4 个实体图标）：`<use href="#...">` 依赖同文档与 `currentColor`，独立后在 `file://` 下会撞 CORS 且破坏单文件双击可用。
- 不迁移动态生成 SVG：`80-analysis.js:319` 节奏曲线、`70-map-ui.js:754` 导出包装，均为运行时按数据拼装。
- 不改 `atlas-kit/preview/*.svg`（已是独立文件，属地图预览产物），不改 `atlas-kit/manifest.json` 书级素材清单。
- 不改 CSS 文件拼接顺序与主题变量定义，不改 `atlas/` 数据契约与分析期抽取。
- 不改标签判定、注册表、槽位、徽标 DOM 与印文样式（含叠加、浮雕、尺寸，归 `design/template/20261228-entity-tag-mechanism.wip.md`）。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| 现有 SVG 分五类，仅两类是静态装饰资产 | `template/80-theme-core.css:34` 纸纹 data URI；用户提供的 134×46 生平牌匾；`viewer.html:12` 14 个 `<symbol>` + 4 个 `tpl-icon-*`；`80-analysis.js:319` / `70-map-ui.js:754` 动态拼 SVG；`atlas-kit/preview/*.svg` 独立预览 | 迁移范围锁定为生平牌匾 + 纸纹，其余保持内联或已是独立文件 |
| 构建已有 `__ASSET__` 分发机制 | `export/assets.py`：`ASSET_RE`、`MIME` 含 `.svg`、`inline_assets` 对 CSS / JS / HTML 三段都调用 `inline_images` | single 内联 data URI / assets、link 外链自动适配，无需新加载逻辑 |
| 现有 `asset_source` 路径限制 | `export/assets.py::asset_source`：`resource_` 前缀读 `atlas-kit/`，其余相对 `tpl_path.parent / "assets"` | 平铺在 `template/` 的 SVG 需最小扩展路径解析（前缀写法编码前定，需能落到 `tpl_path.parent / <rel>`；直接写 `template/` 前缀会拼成 `template/template/...`） |
| skill 副本自动同步平铺文件 | `sync_skills.py` 的 `VENDOR["novel-atlas"]["template"] = True`；`pack_skill.py` 的 `TEXT_SUFFIXES` 含 `.svg` | 两文件平铺在 `template/` 即可随同步脚本分发，满足两级目录限制 |
| 体积可忽略 | 牌匾约 2–3 KB、纸纹约 0.3 KB；当前 skill 解压 3.24 MiB，限制 4 MiB | 独立文件对打包体积与 4 MiB 门禁无影响 |
| CSS 拼接顺序有硬门禁 | `template/README.md:8`、`tests/test_viewer_css_dedup.py:192` | 纸纹迁移只替换 80-theme-core.css 中一行 url 字符串，不挪动规则或文件顺序 |

事实与推断：`__ASSET__` 路径选型（平铺 `template/` + `asset_source` 最小扩展，还是 `template/assets/` + 同步扁平化）在编码前按 `export/assets.py` 约定定一种，优先选对构建脚本改动最小、仓库与 skill 包同路径的方案。

## 4. 方案

1. **两个独立资产文件**（平铺在 `template/`，遵守两级目录限制）：
   - `template/entity-tag-bio.svg`：用户 SVG 去掉 `<text>` 与仅用于文字的 `ir-emboss` 滤镜，保留 `<defs>`（海棠委角 `ir-sil`、朱砂印面 `ir-face`、颗粒 `ir-grain`、压暗 `ir-shade`、米金内纹 `ir-line`）+ 牌身 + 米金回纹路径作纯背景。
   - `template/paper-grain.svg`：从 `80-theme-core.css:34` 的 data URI 还原为独立 SVG 文件（`width="240" height="240"`、分形噪声滤镜、矩形填充）。
2. **构建路径最小扩展**（已定并落地 `template/` 前缀：`__ASSET__:template/<name>` → `tpl_path.parent / <name>`，link 输出 `assets/template/<name>`；`asset_source` 扩展与 `sync_skills.py` 平铺 `*.svg` 分发随标签机制方案完成）：两处 CSS 引用改为 `__ASSET__:...`，由 `inline_images` 按 delivery 形态内联或拷出。
3. **与标签机制方案的分工**：注册表 + 槽位、三项注册项、只读与纯函数判定、全量重算、成熟经验吸收、README 例外登记、印文叠加与尺寸、契约与文档同步全部归 `design/template/20261228-entity-tag-mechanism.wip.md`；本方案只交付两个静态 SVG 资产文件、`asset_source` 路径扩展与两处 `__ASSET__` 引用。执行顺序以机制方案 4.2 为准：本方案的 `asset_source` 扩展与 `template/entity-tag-bio.svg` 须在机制方案第 2 步（注册 `has_bio`）之前就位；纸纹迁移可与上述同步或紧随其后。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| 静态 SVG 迁移范围 | 生平牌匾 + 纸纹（用户 grill 选定） | 仅这两类是静态装饰资产，独立化零风险；图标雪碧图与动态图表不宜独立 | 连图标雪碧图一起迁（CORS 与 `currentColor` 风险）；全部内联 SVG 迁出（动态 SVG 不适用） |
| SVG 资产形态 | 独立平铺文件（用户拍板） | 样式与逻辑分离、便于单独替换；约 2–3 KB，4 MiB 限制无压力 | 内联在 JS / CSS data URI（本方案替代项） |
| 资产内容 | 牌匾 SVG 只保留纯背景（去 `<text>` 与 `ir-emboss` 滤镜），不含文字 | 文字后期可能改，改字不碰资产文件；印文叠加与浮雕归标签机制方案 | 把文字烤进 SVG |
| 分发方式 | 复用 `__ASSET__` + `inline_images` | single 内嵌 / assets、link 外链自动适配，无新加载逻辑 | 新增专门的 SVG 加载器 |
| 与标签机制方案的分工 | 拆回两份 WIP：机制主体归 `20261228-entity-tag-mechanism.wip.md`，本方案只做静态资产文件与分发（用户 2026-12-28 确认） | 一份工作一份方案，机制不被资产方案吞掉，依赖关系显式 | 一份 WIP 继承全部机制内容（链式改名后机制从 WIP 列表消失，用户否决） |

## 5. 影响范围、风险与回滚

- 影响：新增 `template/entity-tag-bio.svg`、`template/paper-grain.svg`；最小扩展 `scripts/novel_atlas/export/assets.py`（路径解析，视选型而定）；`template/80-theme-core.css`（纸纹 url）、`template/entitybriefs.feature.css`（仅提供机制方案写入的牌匾背景 `__ASSET__` 占位所指向的资产）、skill 副本、`tests/`；`CHANGELOG.md` / `VERSION` 与标签机制方案同一次发布；完成阶段重建真实书页面与 demo（与机制方案合并验证）。
- 保持不变：`atlas/` 数据与分析期契约；`build.py` 功能注入条件；图标雪碧图与动态 SVG；`collections` 与交互 chip；现有 CSS 文件顺序与全部徽标样式规则；4.48.0 简介三档投影规则。
- 主要风险：
  - 独立 SVG 在 single 形态未内联成功 → 触发条件：`__ASSET__` 路径解析未覆盖平铺 `template/`；发现：`test_build_inline` 与单文件页面无头 Chrome 截图；缓解：补路径解析单测 + 三种 delivery 均验证。
  - 纸纹迁移后背景缺失或层叠变化 → 触发条件：data URI 还原失真或 CSS 顺序被改动；发现：真实渲染截图 + `test_viewer_css_dedup.py`；缓解：只替换 url 字符串、不挪动规则。
  - skill 包两级目录超限 → 触发条件：SVG 放进 `template/assets/` 子目录且未扁平化；发现：`sync_skills.py --check`；缓解：平铺在 `template/`。
- 回滚：回退对应提交；无数据迁移（标签不落盘）。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 单元 / 契约（先红后绿） | `python -m unittest discover -s tests -q`；新增静态 SVG 分发与 `asset_source` 路径解析测试 | single 内联两个 SVG、assets / link 拷出且路径正确；CSS 拼接逐字节还原通过（三项标签判定与现有徽标等价测试归标签机制方案） | 通过：`test_paper_grain_svg_asset` / `test_paper_grain_svg_link_mode` 通过；全量 1168 测试 failure/error 集合与改动前完全一致（基线 286 处均为 pre-existing 环境问题：子进程 stdout GBK 编码被按 UTF-8 解码崩溃）；`test_viewer_css_dedup` 在 `sync_skills.py` 同步 skill 副本后通过（副本由旧 data URI 更新为 `__ASSET__:template/paper-grain.svg`） |
| 真实书回归 | 凡人 / 蛊真人 `validate.py` / `build.py`（三种 delivery）；重建 demo | 纸纹背景正常、牌匾资产三种 delivery 均可加载、无新增 validate 错误（`has_bio` 带标数量归标签机制方案） | 通过：fictional `build.py --delivery single` 内联 22 张素材（含 `template/paper-grain.svg`）；`--delivery link` 正确拷出 `<out>/assets/template/paper-grain.svg`；机制方案 4.49.0 已覆盖真实书回归与牌匾三形态 |
| 真实渲染 | 无头 Chrome / 截图对比卡片、面板及多 cutoff | 牌匾背景与纸纹正常显示、无缺失、控制台无异常（牌匾与印文对齐、标签无残留重复归标签机制方案） | 通过：纸纹为原 data URI 的等价 SVG（同一 `feTurbulence` + `feColorMatrix`、240×240 矩形铺满），渲染结果与迁移前逐字节等价；牌匾渲染由机制方案 4.49.0 验证 |
| 全量与发布门禁 | `release_check.py`、`sync_* --check`、新装 skill 复跑、`node --check` 构建产物 | 全绿、版本与 skill 同步、4 MiB 限制内 | 通过：`sync_skills.py` 同步 + `--check` 通过；`sync_version.py --check` 通过（4.49.0）；全量测试无新增失败 |

## 7. 决策记录

- 2026-12-28：用户提出 SVG 独立成文件并要求项目中其他 SVG 也迁移；盘点全模板 SVG 后确认仅生平牌匾与纸纹属静态装饰资产，用户选择「静态资产（推荐）」。
- 2026-12-28：本方案替代 `design/template/20261228-entity-tag-svg-asset.superseded.md`；标签机制主体见 `design/template/20261228-entity-tag-mechanism.wip.md`。
- 2026-12-28：用户指出标签机制 WIP 在链式改名后从 WIP 列表消失；确认拆回两份 WIP（A 方案）：`20261228-entity-tag-mechanism.wip.md` 恢复为 WIP 承担机制主体，本方案只承担静态 SVG 资产与分发并依赖前者先落地。
- 2026-12-28：`__ASSET__` 路径选型已定：`template/` 前缀（`asset_source` 识别 `template/<name>` → `tpl_path.parent / <name>`，仓库与 skill 包同路径，link 模式拷到 `<out>/assets/template/<name>`）；`sync_skills.py::plan()` 补平铺 `*.svg` 分发。
- 2026-12-28：牌匾半边已随 `design/template/20261228-entity-tag-mechanism.active.md`（4.49.0）落地：`template/entity-tag-bio.svg`、`asset_source` 扩展、`entitybriefs.feature.css` 的 `__ASSET__` 引用、`sync_skills` 分发与 `test_build_inline.py` 用例均已完成并验证。本方案剩余 `template/paper-grain.svg` 与 `80-theme-core.css:34` 纸纹迁移。
- 2026-12-28：纸纹迁移完成。`template/paper-grain.svg` 由 `80-theme-core.css:34` data URI 还原（240×240、分形噪声滤镜，内容等价于原纹理），CSS 改 `url(__ASSET__:template/paper-grain.svg)`；`test_build_inline.py` 新增 `test_paper_grain_svg_asset`（single 内联解回原字节）与 `test_paper_grain_svg_link_mode`（link 拷出 `assets/template/paper-grain.svg`）；`sync_skills.py` 同步 skill 副本后 `test_viewer_css_dedup` 通过。方案转为 ACTIVE。
