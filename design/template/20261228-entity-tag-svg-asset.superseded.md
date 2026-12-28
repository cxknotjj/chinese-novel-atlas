# 生平标签 SVG 独立成资产文件，由构建按交付形态分发

> 已被 `design/template/20261228-static-svg-assets.wip.md` 替代：迁移范围扩大到全部静态装饰 SVG（生平牌匾 + 纸纹）；本方案内容由新方案继承。

| 项 | 内容 |
|---|---|
| 状态 | SUPERSEDED |
| 创建日期 | 2026-12-28 |
| 所属模块 | template |
| 需求来源 | 用户 2026-12-28 原话：「.svg文件完全可以独立出来啊。一个svg文件也占不了多少空间吧，如果确定改的话另开一个wip」 |

## 1. 原始诉求

> .svg文件完全可以独立出来啊。一个svg文件也占不了多少空间吧，如果确定改的话另开一个wip

在 `design/template/20261228-entity-tag-mechanism.wip.md` 中，生平牌匾 SVG 计划内联在 `86-entitybriefs.feature.js` 里。用户指出 SVG 应作为**独立资产文件**维护，不必烤进 JS；一个 SVG 约 2–3 KB，对 4 MiB 的 skill 包限制毫无压力。分发物形态变化，按约定另起本方案，替代前一份 WIP。

## 2. 目标与边界

**目标**

- 生平牌匾 SVG 独立存为 `template/entity-tag-bio.svg`（平铺在 `template/` 下，遵守 skill 包两级目录限制），去掉 `<text>` 只保留牌身与米金内纹，作为纯背景资产。
- 由 `build.py` / `novel_atlas/export/assets.py` 的现有素材机制按交付形态分发：single 内联 data URI、assets / link 拷到 `assets/` 并用相对路径引用；CSS 通过 `__ASSET__` 占位引用该文件。
- 印文仍由 HTML `<span>` + `textContent` 叠加，文字后期可改、不碰 SVG、不依赖 SVG 坐标系。
- 其余标签机制决策全部继承前一份 WIP，不变。

**非目标**

- 不改 `atlas-kit/manifest.json` 的书级素材清单（生平牌匾是模板级 UI 资产，不是书级地图素材）。
- 不做多套尺寸 SVG 文件；按容器等比缩放，文字随 `em` 跟随。
- 不改 4.48.0 的简介三档投影规则、不新增 atlas 数据契约、不改分析期抽取。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| 构建已有 `__ASSET__` 占位与内联/外链机制 | `scripts/novel_atlas/export/assets.py`：`ASSET_RE = __ASSET__:([A-Za-z0-9_./-]+)`、`MIME` 含 `.svg`、`inline_assets` 对 CSS / JS / HTML 三段都调用 `inline_images` | 独立 SVG 可由现有机制分发，无需另造图片加载逻辑 |
| 现有 `asset_source` 只认 `resource_` 与 `template/assets/` | `export/assets.py::asset_source`：`resource_` 前缀读 `atlas-kit/`，其余相对 `tpl_path.parent / "assets"` | 若 SVG 平铺在 `template/`，需最小扩展路径解析（如识别 `__ASSET__:template/entity-tag-bio.svg` 返回 `tpl_path.parent / rel`），或不建子目录而放在 `template/assets/` 并在同步时扁平化 |
| skill 副本自动同步平铺文件 | `scripts/sync_skills.py`：`VENDOR["novel-atlas"]["template"] = True`；`pack_skill.py` 的 `TEXT_SUFFIXES` 含 `.svg` | `template/entity-tag-bio.svg` 平铺可直接随 `sync_skills.py` 同步，不需改同步脚本；满足两级目录限制 |
| 体积可忽略 | 用户提供的 SVG 约 2–3 KB；当前 skill 包解压 3.24 MiB，限制 4 MiB | 独立文件对打包体积与 4 MiB 门禁无影响 |
| 文字后期会改 | 用户原话「文字你不要管，后期可能还会改」 | SVG 不含 `<text>`，文字走 HTML 文本节点，改字不碰资产文件 |

事实与推断：具体 `__ASSET__` 路径写法（平铺 `template/entity-tag-bio.svg` + `asset_source` 最小扩展，还是沿用 `template/assets/` 并在 skill 同步扁平化）在编码前按 `export/assets.py` 与 `sync_skills.py` 的现有约定定一种，优先选对构建脚本改动最小、且仓库与 skill 包同路径的方案。

## 4. 方案

1. **独立资产**：新增 `template/entity-tag-bio.svg`，取自用户 SVG 代码，删除 `<text>` 节点与 `ir-emboss` 文字滤镜（或保留滤镜供 HTML 印文复用），保留 `<defs>`（海棠委角 `ir-sil`、朱砂印面 `ir-face`、颗粒 `ir-grain`、压暗 `ir-shade`、米金内纹 `ir-line`）+ 牌身 + 米金回纹路径。
2. **引用与分发**：`entitybriefs.feature.css` 用 `__ASSET__:...` 指向该 SVG 作 `background-image`；按第 3 节选定的路径方案对 `export/assets.py::asset_source` 做最小扩展（或不扩展）。single 形态内联 data URI，assets / link 形态拷到 `<out>/assets/` 并引用相对路径。
3. **文字叠加**：HTML `<span class="ent-tag-bio-text">` 叠在牌面上，`textContent` 写入、`--serif` 宋体、米金字色；134×46 原比例用于实体面板标题，百科卡片名字旁等比缩到约 48–60px 宽，文字用 `em` 跟随。
4. **继承机制**：标签注册表、槽位、三项注册项（生平独占朱砂牌匾，辅助两项同族轻量透明底细线）、只读与纯函数判定、全量重算、成熟经验吸收、README 例外登记、实施顺序（先收编现有两项 → 再注册 `has_bio` → 最后同步契约与分发）全部沿用 `design/template/20261228-entity-tag-mechanism.wip.md`。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| SVG 资产形态 | 独立文件 `template/entity-tag-bio.svg`（用户拍板） | 样式与逻辑分离、便于后期单独替换；约 2–3 KB，4 MiB 限制无压力 | 内联在 `86-entitybriefs.feature.js`（本方案替代项） |
| 文字承载 | SVG 去掉 `<text>`，HTML 文本节点叠加 | 文字后期可能改，改字不碰资产、不依赖 SVG 坐标系 | 把文字烤进 SVG（改字要改资产并重新同步） |
| 分发方式 | 复用 `__ASSET__` + `inline_images` 现有机制 | single 内嵌 / assets、link 外链自动适配，无新加载逻辑 | 新增专门的 SVG 加载器 |
| 其余机制决策 | 全部继承前一份 WIP | 仅分发物形态变化，判定、展示位置与样式分层不变 | 重开全部决策 |

## 5. 影响范围、风险与回滚

- 影响：新增 `template/entity-tag-bio.svg`；最小扩展 `scripts/novel_atlas/export/assets.py`（路径解析，视选型而定）；`entitybriefs.feature.css`、`86-entitybriefs.feature.js`、`05-entity-tags.js`、`00-foundation.js`、`20-graph-interaction.js`、`40-wiki-geo.js`、`template/README.md`、`skills/novel-atlas/references/web-contract.md`、`docs/功能文档.md`、`CHANGELOG.md`、`VERSION`、skill 副本、`tests/`；完成阶段重建真实书页面与 demo。
- 保持不变：`atlas/` 数据与分析期契约；`build.py` 功能注入条件；`collections` 与交互 chip；现有 CSS 文件顺序与全部徽标样式规则；4.48.0 简介三档投影规则。
- 主要风险：
  - 独立 SVG 在 single 形态未内联成功 → 触发条件：`__ASSET__` 路径解析未覆盖平铺 `template/`；发现：`test_build_inline` 与单文件页面无头 Chrome 截图；缓解：补路径解析单测 + 三种 delivery 均验证。
  - skill 包两级目录超限 → 触发条件：SVG 放进 `template/assets/` 子目录且未扁平化；发现：`sync_skills.py --check`；缓解：平铺在 `template/`。
  - 文字后期改后字号溢出牌匾 → 触发条件：文案变长；发现：真实渲染多文案截图；缓解：牌匾宽度随文字自动伸缩或限制 2–4 字。
- 回滚：回退对应提交；无数据迁移（标签不落盘）。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 单元 / 契约（先红后绿） | `python -m unittest discover -s tests -q`；新增 SVG 资产分发与三项标签判定测试 | single 内联 data URI、assets / link 拷出文件且路径正确；首现-only 不命中、非首现检查点命中；现有两项徽标 DOM/文本等价 | 待验证 |
| 真实书回归 | 凡人 / 蛊真人 `validate.py` / `build.py`（三种 delivery）；重建 demo | 凡人约 10 个、蛊真人 1 个实体带生平牌匾；无生平书功能注入条件不变；无新增 validate 错误 | 待验证 |
| 真实渲染 | 无头 Chrome / 截图对比卡片、面板、地点志及多 cutoff | 牌匾与叠加文字对齐、无残留重复、控制台无异常 | 待验证 |
| 全量与发布门禁 | `release_check.py`、`sync_* --check`、新装 skill 复跑、`node --check` 构建产物 | 全绿、版本与 skill 同步、4 MiB 限制内 | 待验证 |

## 7. 决策记录

- 2026-12-28：用户提出生平标签 SVG 应独立成文件，并明确「如果确定改的话另开一个 wip」；本方案替代 `design/template/20261228-entity-tag-mechanism.wip.md`。
- 2026-12-28：继承前一份 WIP 已收口的全部决策（判定口径、首现常显、展示位置、生平独占朱砂牌匾与辅助级同族轻量、三步实施顺序、成熟经验吸收），本方案仅把 SVG 资产从内联 JS 改为独立文件 + 构建分发。
- 编码前待定：`__ASSET__` 路径选型（平铺 + `asset_source` 最小扩展，或 `template/assets/` + 同步扁平化），以构建脚本改动最小且仓库/skill 同路径为准。
