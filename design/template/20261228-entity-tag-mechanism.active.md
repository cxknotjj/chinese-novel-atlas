# 基础层统一标签机制：注册表 + 槽位收编系统派生标记

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-28 |
| 所属模块 | template |
| 需求来源 | 用户 2026-12-28 原话：「我打算添加一个新功能，针对那些有生平的实体添加一个标签，让他们更加的醒目」「我打算为项目添加一个这个机制」「先看看当前项目中，有哪些内容能够被改造成这个标签机制，避免多套方案维护」「B针对这个标签机制再创一个wip」 |

## 1. 原始诉求

> 针对那些有生平的实体添加一个标签，让他们更加的醒目 → 为项目添加一个标签机制 → 盘点现有可改造内容，避免多套方案维护 → 选 B（彻底收口）

盘点结论（见 `design/template/20261228-bio-entity-tag.superseded.md` 第 3.1 节）：当前模板里已有 8 处以上「if 判断 + `tplEl('tpl-*-badge')` + CSS」的散点徽标实现，其中 **2 处与「有生平」同属系统派生标记**（`textSafetyBadge`、`.geo-badge.warn`）。用户选定 **B 方案**：把标签机制放进基础层，三项派生标记统一走注册表与槽位，同步更新「无生平书逐字节不变」契约，以真正消除多套维护路径。

## 2. 目标与边界

**目标**

- 在基础层建立统一标签机制：`ENTITY_TAG_RULES` 注册表（每条声明 `id / match / text / title / cls / slot`）+ `buildEntityTagNodes(item, ctx, slot)` 渲染器 + 槽位（`name` / `desc` / `geo-badges`），全部使用 `textContent` 渲染。
- 首批注册三项系统派生标记：
  1. `has_bio`：存在非首现单章窗口的生平检查点（即 `briefProjection().lastCh` 命中），首现起常显；展示位置为百科卡片名字旁 + 实体面板 `.ent-name` 标题旁（`name` 槽）；**使用用户设计图对应的朱砂牌匾样式，且该样式专供生平独占**；牌匾背景是独立 SVG 资产 `template/entity-tag-bio.svg`（交付与分发见 `design/template/20261228-static-svg-assets.wip.md`），文案用 HTML 文本节点叠加，后期可改、不烤进图片。
  2. `text_safety`：由 `_text_safety.desc` 派生（「简介含全书信息」/「简介按进度隐藏」），`desc` 槽位，沿用 `tpl-spoiler-badge`，采用同族轻量风格（透明底细线，不抢生平权重）。
  3. `geo_status`：由地点归属争议 / 特殊数据派生（「交界 · 双方主张」等），`geo-badges` 槽位，沿用 `tpl-geo-warn-badge`，采用同族轻量风格。
- 新增派生标签只需往注册表加一条，不新增渲染分支、不新增基础 CSS 层叠规则（复用现有类名与主题变量）。
- 风格族分层：生平独占朱砂实底牌匾，其他徽标用同族轻量版；现有两项徽标仍挂在原槽位、用原模板与类名，DOM/文本等价，仅线条与字色向同族对齐。

**非目标**

- 不做用户自定义标签、标签编辑、标签持久化文件或标签筛选；等注册标签超过两个且确有筛选需求时另起方案。
- 不收编 `collections.json`（书级声明分类，含 `assign` 人工结论与 `attrs` 字段治理）、交互按钮（势力归属跳转、地点/地图 chip）、字段值展示（阵营/别名/上级/属性）、视图内状态与统计徽标（`.ch-badge` / `.fs-badge` / `.anomaly-sev` / `.md-g-badge` / `.geo-stage-chip`）。
- 不改 `atlas/` 数据契约、分析期抽取与 `build.py` 的功能注入条件；**不挪动现有 CSS 文件顺序或规则**（`template/README.md:8` 与 `tests/test_viewer_css_dedup.py` 的逐字节拼接约束）。
- 不扩展图谱节点、搜索结果或地点/概念卡片的标签位（除非展示位置决策明确包含）。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| 现有派生徽标散点实现 | `00-foundation.js:473` `textSafetyBadge`；`40-wiki-geo.js:262` `ownerBadgeNodes`；`40-wiki-geo.js:187` `.wk-ch`；`80-analysis.js:171` `tpl-power-rel-badge` | 每新增一个标记都要复制「判断 + tplEl + CSS」，维护路径多套 |
| 可收编的派生标记只有 2 处现有项 | `textSafetyBadge` 由 `_text_safety.desc` 派生；`tpl-geo-warn-badge` 由 `info.disputed` / `info.special` 派生 | 与 `has_bio` 同属「由数据事实推导的布尔/状态标记」，可统一 |
| 不可收编的相邻机制 | `skills/novel-atlas/references/schema.md`「collections（图鉴）· 声明式」；`40-wiki-geo.js:264` `tpl-geo-owner-badge`（可点击 `dataset.org`）；`template/README.md:123` 风格约定 | 声明分类、交互按钮、字段展示与视图状态徽标语义不同，保持独立 |
| 基础层拼装顺序有硬约束 | `template/README.md:3-8`：`build.py` 按文件名顺序拼接 `template/*.js` 与 `*.css`；`tests/test_viewer_css_dedup.py:192` 校验拼接逐字节还原 `viewer.css` | 机制 JS 新增基础模块须用合适数字前缀（如 `05-entity-tags.js`），**不改任何现有 CSS 文件顺序或挪动规则** |
| 注入边界冲突与契约变化 | `86-entitybriefs.feature.js` 仅在 `entity_briefs` 非空时注入；`skills/novel-atlas/references/web-contract.md` 写「无 `entity_briefs` 的书页面与未启用时逐字节一致」 | 选 B 后机制代码进基础层，所有书的内联 JS 都会变化；契约须改为「功能注入条件不变 + 渲染徽标视觉/DOM 等价」，并同步文档与测试口径 |
| `has_bio` 判定已有单一真相 | `86-entitybriefs.feature.js::briefProjection` 的 `lastCh` 只计 `window[0] !== window[1]` 的检查点；`cutoff.py::_brief_summaries` 同口径 | 基础层注册表通过 `ctx.bioLastCh` 接收可选生平模块提供的集合，或直接在基础层用同一规则计算；须保证与 4.48.0 门槛一致 |

事实与推断：基础层模块定为 `template/05-entity-tags.js`（已落地），在 `00-foundation.js` 之后、`10-graph.js` 之前拼装；`20-graph-interaction.js` / `40-wiki-geo.js` / `86-entitybriefs.feature.js` 都在其后，可直接调用 `buildEntityTagNodes`。`has_bio` 判定数据来源（`ctx.bioLastCh` 由功能模块提供，或基础层按同一规则计算）在注册前再确认一次。

## 4. 方案

1. **基础层机制模块** `template/05-entity-tags.js`（已落地）：
   - `ENTITY_TAG_RULES` 数组：每项 `{ id, slot, cls, match(item, ctx) }`，可选 `title`（字符串或函数）。`match(item, ctx)` 为纯函数，返回文本或 null；命中时渲染器生成 `<span>` 节点，套用规则的 `cls`、`title`（`textContent` 写入）。
   - `buildEntityTagNodes(item, ctx, slot)`：过滤出 `slot` 匹配的规则，逐条调用 `match`，命中则生成节点；旧 `tpl-spoiler-badge` / `tpl-geo-warn-badge` 模板已删除，DOM 形态（`<span class="spoiler-badge">` / `<span class="geo-badge warn">`）由 `cls` 等价还原。
   - `ctx` 由 `entityTagCtx()` 现取当前 `CURRENT_CH`（`has_bio` 注册时在此补生平检查点集合）；各渲染点每次按当前数据全量重算，不增量追加，进度切换重绘后即时刷新、无残留重复。
2. **三项注册项落地**：
   - `text_safety`：`slot: 'desc'`，判定 `_text_safety.desc === 'unbounded' | 'hidden'`，`cls: 'spoiler-badge'`；已替换 `00-foundation.js::textSafetyBadge` 的散点实现及其全部 6 处调用（`20-graph-interaction.js`、`40-wiki-geo.js` ×2、`70-map-ui.js`、`85-collections.feature.js`、`90-search-boot.js`）。
   - `geo_status`：`slot: 'geo-badges'`，判定 `info.disputed` / `info.special`，`cls: 'geo-badge warn'`；已替换 `40-wiki-geo.js::ownerBadgeNodes` 中的 warn 分支，保留 `tpl-geo-owner-badge` 交互按钮与「未标注势力归属」空态。
   - `has_bio`：判定 `ctx.bioLastCh.has(item.id)`（非首现生平检查点），首现起常显；**展示位置已定：百科卡片名字旁（`.n` 内 `.wk-ch` 旁）+ 实体面板 `.ent-name` 标题旁（`.ent-name-text` 之后）**，两处均属 `name` 槽；牌匾背景用独立资产 `template/entity-tag-bio.svg`（见静态资产方案），样式放 `entitybriefs.feature.css`（不动现有 CSS 顺序）。
3. **契约与文档同步**：
   - 将 `web-contract.md` / `docs/功能文档.md` 中「无 `entity_briefs` 的书页面逐字节一致」改为「功能注入条件不变；基础层标签机制对所有书生效，现有两项徽标渲染结果视觉与 DOM 等价」；`template/README.md` 补基础层标签模块职责与注册约定。
   - 同步 `CHANGELOG.md` / `VERSION` / skill 副本；完成阶段重建 demo 与真实书页面。

### 4.1 成熟经验吸收清单

| 成熟经验 | 来源 | 本项目怎么吸收（落到契约/代码） |
|---|---|---|
| 只读标签保持只读，不绑跳转、不混功能；纯状态信号用 status indicator | IBM Carbon Design System `Tag` 用法 | 注册表所有规则 `interactive: false`，节点只由 `textContent` + `title` 构成、不绑 `onclick`；`has_bio`（归类提示）与 `text_safety`（警示状态）虽同走注册表，但分属 `name` / `desc` 槽位与不同类名，不混排、不共用视觉样式；势力归属等跳转按钮继续独立 |
| 规则集中、按内容事实派生、不落盘，内容变了标签自动跟着变 | GitHub Actions `actions/labeler` | `ENTITY_TAG_RULES` 是唯一真相，`match(item, ctx)` 为纯函数（无 DOM、无副作用），便于单测；渲染每次按当前数据全量重算，不做增量追加，避免残留重复；规则随基础模块和 skill 版本走，不进 atlas 数据，老书免迁移 |
| 分类体系与派生标记并存、互不替代 | Wikipedia `Category` vs 维护标签（needs citation 等） | 在 `template/README.md` 与 `web-contract.md` 写明确切分工：`collections` 管人工归类 + 字段治理，`ENTITY_TAG_RULES` 管自动派生提示；不从 `collections` 读数据生成标签，也不往 `collection` 数组写派生标记；两者可叠加在同一条目 |
| 标签标题简短，长说明放悬停提示 | Carbon 标签文案约定 | 注册项文案控制 2–4 字（具体措辞待设计图），解释放 `title`；不换行、不截断成多行 |

**明确不吸收**：Carbon 的 dismissible / selectable / operational 交互形态（本项目标签只读，筛选需求另起方案）；GitHub 的「每仓库规则配置文件」（不引入书根标签配置）；Wikipedia 的「用户自由挂维护模板」（不做自定义标签）。

### 4.2 实施顺序

本方案与 `design/scripts/20261228-profile-desc-progression.active.md`（4.48.0）是**上下游关系**：标签机制依赖 4.48.0 已落地的 `briefProjection().lastCh`，4.48.0 已完成发布，因此顺序天然是 4.48.0 → 标签机制。

标签机制内部按三步落地（写在同一份 WIP 与同一次功能提交中，但测试与验收分阶段，先保证不破坏现有页面，再上新增价值）：

1. **先搭机制并收编现有两项**：补复现测试锁定现有 `textSafetyBadge` 与 `geo_status` 的 DOM/文本等价 → 建基础层注册表与 `buildEntityTagNodes` → 替换两处散点实现 → 跑真实渲染对比确认无回归。
2. **再注册 `has_bio`**：按已定展示位置（百科卡片名字旁 + 实体面板标题旁）与用户设计图对应的朱砂牌匾样式追加注册项（牌匾背景用独立资产 `template/entity-tag-bio.svg`，由 `design/template/20261228-static-svg-assets.wip.md` 交付，需在本步之前就位）；补判定边界测试（首现-only 不命中、非首现检查点命中、凡人约 10 人 / 蛊真人 1 人）。
3. **最后同步契约与分发**：更新逐字节契约口径、文档、版本、skill 副本，重建真实书页面与 demo，跑全量门禁。

### 4.3 样式分层（用户设计图落地）

**风格族共同基因**：青简赭墨主题变量（`--crimson` / `--crimson-deep` / `--paper-2` / `--gold-ink` / `--line` / `--serif`）、海棠委角牌匾轮廓、米金直线 + 四角回纹折钩、朱砂实底与纸金字、宋体；文字由 HTML 文本节点渲染（`textContent`），后期可改。

| 层级 | 注册项 | 形态与参数 | 槽位 |
|---|---|---|---|
| **强调级（生平独占）** | `has_bio` | 用户设计图的朱砂海棠牌匾实底：朱砂渐变印面（带颗粒与底部压暗）、米金直线 + 四角回纹折钩内纹、米金宋体印文带浮雕感（HTML 文本用 CSS `text-shadow`，见下）；**这套实底牌匾只给生平使用**；牌匾背景文件与分发见 `design/template/20261228-static-svg-assets.wip.md` | `name` |
| **辅助级（同族轻量）** | `text_safety` | 透明底 + `1px solid var(--crimson)`（或 `--line`）细线 + 朱砂/墨灰字，沿用 `.spoiler-badge` 与 `desc` 槽位，不铺实底、不抢生平权重 | `desc` |
| **辅助级（同族轻量）** | `geo_status` | 透明底 + `1px solid var(--crimson-deep)` 细线 + `--gold-ink` / `--crimson` 字，沿用 `.geo-badge.warn` 与 `geo-badges` 槽位 | `geo-badges` |

**生平印文的叠加与尺寸**（用户明确文字后期可能改；牌匾背景 SVG 文件、`__ASSET__` 分发归 `design/template/20261228-static-svg-assets.wip.md`）：

- 印文用 HTML `<span class="ent-tag-bio-text">` 叠在牌面上，`textContent` 写入、`font-family: var(--serif)`、米金字色，随字数自动居中，不依赖 SVG 坐标系；改字不碰背景资产。
- 浮雕感用 CSS `text-shadow`（亮边 + 暗影）实现，不用 SVG 滤镜：背景 SVG 独立成文件后滤镜定义对 HTML 文本不可达。
- 尺寸适配：原始 134×46（约 2.9:1）用于实体面板标题（2026-12-29 文案改为「重要人物」后，面板牌匾 92×32 / 14px、卡片 58×20 / 9px，见 `design/template/20261229-bio-tag-label.active.md`；此前的 76×26 方案见 `design/template/20261229-bio-tag-size.active.md`）；百科卡片名字旁等比缩放，背景图用 `width:100%; height:100%` 自适应，文字尺寸用 `em` 跟随，避免缩小后印文糊掉。
- 配套样式放 `entitybriefs.feature.css`（牌匾背景的 `__ASSET__` 引用由本方案写入，资产由静态资产方案提供），不改基础 CSS 文件顺序。

- **README 例外登记**：已在 `template/README.md:123` 登记「生平牌匾风格族」受控例外（强调级仅生平使用海棠委角朱砂牌匾，辅助级沿用同族米金细线与宋体但透明底细线），避免后续误改。
- 辅助级样式沿用现有类，仅做同族色/线条对齐，不动层叠顺序。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| 收口范围 | **B：彻底收口**（用户拍板） | 消除系统派生徽标的多套维护路径，后续新标记只加注册项 | A：只收 `has_bio`，保留两处散点实现 |
| 机制层次 | 基础层 JS 模块（所有书加载） | 收编无生平书也存在的 `textSafetyBadge`；不触碰 CSS 拼接顺序 | 挂在 `86-entitybriefs.feature.js`（无法收编无生平书徽标） |
| CSS 策略 | 复用现有类名与主题变量，不挪动/不新增基础 CSS 顺序 | 保持五层样式覆盖与 `test_viewer_css_dedup.py` 门禁；`has_bio` 样式放可选功能 CSS | 新写一套独立徽标样式并调整 CSS 前缀（高风险层叠回归） |
| 逐字节契约 | 改为「功能注入条件不变 + 现有徽标 DOM/文本等价」 | 机制进基础层后内联 JS 必然变化，旧契约不成立；辅助级样式向同族对齐属可控风格微调 | 为保逐字节而放弃收编现有徽标（退回 A） |
| 交互形态 | 全部只读（吸收 Carbon 约定） | 标签只做提示，不绑跳转、不混筛选/关闭；筛选等需要时另起方案 | 可移除 / 可选 / 展开型标签（增加交互与状态维护成本） |
| 展示位置 | 百科卡片名字旁 + 实体面板 `.ent-name` 标题旁（用户 2026-12-28 确认） | 卡片帮助筛选，面板强化身份；与 `.wk-ch` 并列不占简介行 | 暂不扩展到图谱节点与搜索结果 |
| 印文浮雕 | HTML 文本用 CSS `text-shadow` 做浮雕，不用 SVG 滤镜 | 背景 SVG 独立成文件后其滤镜定义对 HTML 文本不可达 | 保留 `ir-emboss` 滤镜（对叠字不生效） |
| 文案与样式 | 生平独占用户设计图的朱砂牌匾实底样式（独立 SVG 牌匾资产 + 文本节点，文字后期可改）；其他徽标用同族轻量透明底细线版（用户 2026-12-28 确认） | 生平是唯一需要「一眼可见」的强调标记，其他徽标克制、不抢戏；同基因保持整体一致 | 全标签统一实底牌匾（视觉噪声过大）；全标签统一透明底（生平不够醒目） |

## 5. 影响范围、风险与回滚

- 影响：`template/05-entity-tags.js`（或基础层等价位置）、`00-foundation.js`、`20-graph-interaction.js`、`40-wiki-geo.js`、`86-entitybriefs.feature.js`、`entitybriefs.feature.css`、`template/README.md`、`skills/novel-atlas/references/web-contract.md`、`docs/功能文档.md`、`CHANGELOG.md`、`VERSION`、skill 副本、`tests/`；完成阶段重建 demo 与真实书页面。
- 保持不变：`atlas/` 数据与分析期契约；`build.py` 的功能注入条件；`collections` 与交互 chip；现有 CSS 文件顺序与全部徽标样式规则；4.48.0 的简介三档投影规则。
- 主要风险：
  - 基础层拼装顺序导致 `tplEl` 或 `D` 未就绪 → 触发条件：模块前缀排在 `00-foundation.js` 之前；发现：`node --check` + 构建后控制台无 `ReferenceError`；缓解：前缀 `05`，并在 `cutForReader` / 渲染时机之后调用。
  - 收编后徽标 DOM 或视觉与旧版不一致 → 触发条件：换了模板/类名或丢了 `title` / `dataset.org`；发现：真实渲染截图逐项对比 + 现有测试；缓解：复用原模板与原类名，只替换判定来源。
  - 进度切换后标签残留或重复追加 → 触发条件：重绘时未清空旧节点；发现：多 cutoff 渲染；缓解：每次渲染先清旧节点，沿用 `renderEntityBriefSection` 的替换模式。
  - `has_bio` 误用含首现的检查点集合导致全员带标 → 触发条件：用 `briefProjection().ids` 而非 `.lastCh`；发现：凡人页面仅约 10 个带标；缓解：纯函数单测锁住首现-only 不命中。
  - 印文后期改长后溢出牌匾 → 触发条件：文案变长；发现：真实渲染多文案截图；缓解：牌匾宽度随文字伸缩或限制 2–4 字。
- 回滚：回退对应提交；无数据迁移或清理（标签不落盘）。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 单元 / 契约（先红后绿） | `python -m unittest discover -s tests -q`；新增注册表/槽位/三项判定测试，更新「无生平书逐字节」相关契约测试 | 三项判定边界正确；现有两项徽标 DOM/文本视觉等价；无生平书功能注入条件不变 | 通过。`tests/test_entity_tags.py` 10 项（三项判定节点名/class/文本/title、槽位隔离、规则不改输入、`bioLastChSet` 与 `briefProjection().lastCh` 同口径、旧散点代码删净、牌匾资产与 CSS 接线）；`test_build_inline.py` 新增 `template/` 前缀内联/link 用例；`test_entity_briefs_web.py` 无 `entity_briefs` 书断言改为不注入功能模块/数据切片；全量 1166 项 OK |
| 真实书回归 | 凡人 / 蛊真人 `validate.py` / `build.py`；重建 demo | 凡人约 10 个、蛊真人 1 个实体带 `has_bio`；「简介含全书信息」与地点「交界」等徽标不丢；无新增 validate 错误 | 通过。凡人 single（validate + 地图审计通过，内联 22 张含 `entity-tag-bio.svg` 2KB）/ link、蛊真人 single 均构建成功；`has_bio` 实体：凡人 10 个、蛊真人 9 个（原写「蛊真人 1 个」为早期估算，当前 atlas 实际 9 个：白凝冰/紫薇仙子/龙公/方源/方正/凤金煌/凤九歌/黑楼兰/巨阳仙尊；截断进度只显示已登场者）；「简介含全书信息」与地点「交界 · 双方主张」正常；无新增 validate 错误；demo 重建 |
| 真实渲染 | 无头 Chrome / 截图对比多 cutoff 下百科卡片、实体面板、地点志 | 标签位置与样式符合设计图；拖动进度条无残留或重复；控制台无异常 | 通过。1440×900：百科卡片牌匾 52×18、实体面板 `.ent-name` 旁 134×46（`.ent-tag-bio` + `.ent-tag-bio-text` 叠字，`title` 悬停说明）；第 200 章起连点 +10 至 230 章标签保留、每卡至多 1 个、无重复；非生平角色面板无牌匾；地点志 warn 徽标透明底 + 米金细线 + 宋体；控制台 0 报错；收编前后 wiki / geo 截图像素哈希一致 |
| 全量与发布门禁 | `release_check.py`、`sync_* --check`、新装 skill 复跑、`node --check` 构建产物 | 全绿、版本与 skill 同步 | 通过。`release_check.py` OK（4.49.0）；`sync_skills.py --check`、`sync_version.py --check`、`sync_docs.py --check` 全绿；`pack_skill.py` 解压 3.25 MiB / 163 文件（含 `template/entity-tag-bio.svg`，< 4 MiB）；skill 副本 `build.py` 构建凡人成功并内联牌匾；合并 JS `node --check` 通过 |

## 7. 决策记录

- 2026-12-28：用户提出为有生平实体加标签，进而要求建立通用标签机制； grill 确认 `has_bio` 按「非首现生平检查点」判定、首现起常显。
- 2026-12-28：用户要求盘点现有可改造内容以避免多套维护；盘点识别出 `textSafetyBadge` 与 `.geo-badge.warn` 两项可收编，并暴露基础层注入边界与「逐字节不变」契约冲突。
- 2026-12-28：用户拍板 **B（彻底收口）**，并要求针对该机制另建 WIP；本方案替代 `design/template/20261228-bio-entity-tag.superseded.md`。
- 2026-12-28：调研成熟实践（Carbon Tag、GitHub actions/labeler、Wikipedia Category vs 维护标签），吸收清单见 4.1，明确「全部只读、纯函数判定、全量重算、分类与标记并存、不引入自定义标签与筛选」。
- 2026-12-28：用户确认展示位置为「百科卡片名字旁 + 实体面板标题旁」，并要求说明两份方案的执行顺序；已写入 4.2 实施顺序（4.48.0 → 标签机制；内部先收编现有两项、再注册 `has_bio`、最后同步契约与分发）。
- 2026-12-28：用户提供生平徽标设计图与 SVG 代码（134×46 海棠委角朱砂牌匾 + 米金回纹 + 宋体印文），明确「该样式专门给生平使用，别的徽标用类似这个的风格」；文字后期可能改，故拆掉 SVG 的 `<text>`、改用 HTML 文本节点叠字。已写入 4.3 样式分层、印文叠加与尺寸方案及 README 例外登记。
- 2026-12-28：用户确认拆回两份 WIP：本方案恢复为 WIP，承担标签机制主体（注册表 + 槽位、收编现有两项、注册 `has_bio`、契约与文档同步）；静态 SVG 资产独立化（`template/entity-tag-bio.svg` + `template/paper-grain.svg` + `__ASSET__` 路径扩展）由 `design/template/20261228-static-svg-assets.wip.md` 负责，依赖本方案先落地。原「牌匾资产内联在 `86-entitybriefs.feature.js`」的交付形态决策作废。
- 编码前所有决策已收口（判定口径、进度门槛、展示位置、样式分层、实施顺序）；具体文案待用户后续替换，不阻塞实现。
- 2026-12-28 实施进度 · 第 1 步已落地（先红后绿）：新增 `template/05-entity-tags.js`（`ENTITY_TAG_RULES` 注册 `text_safety` / `geo_status`、`buildEntityTagNodes`、`entityTagCtx`），删除 `00-foundation.js::textSafetyBadge` 与 `viewer.html` 的 `tpl-spoiler-badge` / `tpl-geo-warn-badge` 模板，6 处简介徽标调用点与 `ownerBadgeNodes` warn 分支改走槽位渲染器；新增 `tests/test_entity_tags.py`（7 项，节点名/class/文本/title、槽位隔离、规则不改输入、旧散点代码删净）。真实书 `output/凡人修仙传` cutoff 200 / 2443 下 wiki 卡片、实体面板、地点志 warn 徽标的 DOM/文本/title 与收编前一致，wiki/geo 截图哈希一致、控制台无报错；`sync_skills.py` 已同步。第 2 步（注册 `has_bio`）待静态资产方案的 `__ASSET__` 路径选型与牌匾资产就位后继续。
- 2026-12-28 实施收口（用户要求把本方案直接执行完，第 2、3 步一并落地）：
  - `__ASSET__` 路径选型定为 `template/` 前缀：`asset_source` 识别 `template/<name>` → `tpl_path.parent / <name>`（仓库与 skill 包同路径），single 内联 data URI，assets / link 拷到 `<out>/assets/template/<name>`；`sync_skills.py::plan()` 补平铺 `*.svg` 分发（原 WIP 误以为会自动同步）。
  - `has_bio` 数据来源定为基础层直接算：`bioLastChSet(FULL_D.entity_briefs)` 按 `briefProjection().lastCh` 同口径（非首现单章窗口检查点，跳过无数字 `ch` 的 profile 记录），按数组引用缓存；不依赖 `86-entitybriefs.feature.js` 注入，link 形态切片合并后自动失效重算。`ctx = { cutoff: CURRENT_CH, bioLastCh }`；标签文案「生平」、`title`「有生平时间轴与完整介绍」。
  - 牌匾资产说明：用户原始 SVG 代码未随仓库/会话留存，本轮按设计规格重建 `template/entity-tag-bio.svg`（134×46、海棠委角轮廓、朱砂径向渐变印面、颗粒、底部压暗、米金内纹与四角回纹，无 `<text>` 与 `ir-emboss`）；如需与用户原图逐像素一致，直接替换该文件即可，DOM / CSS / 分发不变。
  - 辅助级样式：`.spoiler-badge` 与 `.geo-badge.warn` 统一透明底 + 米金细线（`var(--gold)`）+ 宋体，geo warn 保留 `--gold-ink` 字色；`has_bio` 牌匾与印文样式放 `entitybriefs.feature.css`（卡片 52×18 / 10px，面板 76×26 / 15px，原 134×46 / 26px 于 2026-12-29 缩小，印文 `--paper-2` + CSS `text-shadow` 浮雕）。
  - 版本 4.49.0，CHANGELOG / 文档 / skill 副本 / demo / 两本真实书页面同步；方案转为 ACTIVE。
