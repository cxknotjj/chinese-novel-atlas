# 「重要人物」牌匾改由实体 `important === true` 驱动

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-31 |
| 所属模块 | template |
| 需求来源 | 用户原话「现在让重要人物这个标签，只有在实体拥有important等于true时才显示。」 |

## 1. 原始诉求

> 现在让重要人物这个标签，只有在实体拥有important等于true时才显示。

现状：前端百科卡片与实体面板名字旁的「重要人物」牌匾（`template/05-entity-tags.js` 的 `has_bio` 规则）由 `entity_briefs` 是否存在**非首现单章**检查点派生（`ctx.bioLastCh`，与 `86-entitybriefs.feature.js` 的 `briefProjection().lastCh` 同口径）。而 4.55.0 引入的实体字段 `important`（四类 `entities` 可标，merge 任一为真即真）经 4.57.0 复核闭环成为作者侧的重要角色标记后，两者已经脱节：三本真实书上 `important: true` 的角色集合与旧牌匾集合不一致（凡人 15 vs 10、蛊真人 23 vs 9、遮天 9 vs 0）。本次改为牌匾只由 `important === true` 决定。

## 2. 目标与边界

**目标**

- 「重要人物」牌匾的触发条件改为实体自身的 `important === true`（具体是否限定 `character` 见决策点 1），不再看 `entity_briefs` / 生平检查点。
- 显示位置、牌匾外观（`ent-tag-bio` 与独立资产 `entity-tag-bio.svg`）、只读/不落盘/不绑跳转的标签机制保持不变。
- 同步更新契约文档与测试，并在真实书构建产物中做渲染验收（百科卡片与实体面板两处）。

**非目标**

- 不改 `important` 数据的生成、merge 吸收或 `--review/--approve/--from-important` 语义。
- 不改 `entitybriefs.feature.js` 的生平时间轴、简介三档递进或 `entity_briefs` 数据本身。
- 不改 `text_safety` / `geo_status` 两个派生标签；不改图谱/地图节点标签；不改任何书数据。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| 牌匾规则由 `bioLastCh` 派生 | `template/05-entity-tags.js:31-40`：`has_bio` 的 `match` 为 `ctx.bioLastCh.has(item.id)`；`bioLastChSet`（:45-54）从 `FULL_D.entity_briefs` 取非首现单章窗口实体；`entityTagCtx()`（:66-68）返回 `{cutoff, bioLastCh}` | 改 `match` 为读 `item.important === true` 即可让两处显示位置（`20-graph-interaction.js:277` 实体面板 `.ent-name`、`40-wiki-geo.js:167` 百科卡片 `.n`）同步生效 |
| `important` 字段在前端数据中可达 | `output/凡人修仙传/atlas/entities.json` 15 个 `important: true`（蛊真人 23、遮天 9，全为 character；fictional 0）；`00-foundation.js:63-93` `safeCopy` 为 JSON 深拷贝仅删 `_safe` 字段，`cutoff.py`/`export/*.py` 无 `important` 过滤；`output/凡人修仙传/index.html` 内联数据含 `"important":true`。`demo/index.html` 上次构建较早，`demo/atlas-web/entities.js` 尚含 0 次（需重建） | 前端无需改数据通路 |
| 真实书新旧集合差异（旧 has_bio → 新 important） | 凡人旧 10 → 新 15（新增 玲珑、宝花、极阴祖师、厉飞雨、曲魂，减少 0）；蛊真人旧 9 → 新 23（新增 14，含 洪亭、商心慈、幽魂魔尊 等，减少 0）；遮天旧 0 → 新 9（首现/生平检查点只有单章 briefs）；fictional 0 → 0（`entity_briefs` 为空） | 改后三本真实书的牌匾覆盖严格变全，无旧牌匾实体丢失 |
| 牌匾样式目前只在可选功能 CSS 中 | `template/entitybriefs.feature.css:35-70` 定义 `.ent-tag-bio`、`.ent-tag-bio-text`、`#wiki .card .n .ent-tag-bio` 并引用 `__ASSET__:template/entity-tag-bio.svg`；`scripts/build.py:167-168` 仅在 `data.get("entity_briefs")` 非空时注入 `entitybriefs` feature。遮天有 118 条首现 briefs 所以三本真实书都会注入；但「有 important 实体且 `entity_briefs` 为空」的书牌匾会无样式 | 样式归属见决策点 2 |
| 旧测试与文档契约 | `tests/test_entity_tags.py:130-146` 用 `bio` 断言牌匾、`:148-160` 测 `bioLastChSet`、`:206-215` 断言 `.ent-tag-bio` 样式在 feature css；`skills/novel-atlas/references/{brief.md:69,83,191,192, schema.md:371, web-contract.md:189,197}`、`template/README.md:125`、`docs/ARCHITECTURE.md:132` 均写「`important` 与『重要人物』牌匾不是同一概念 / 由生平检查点派生」 | 需同步为「同一来源：`important === true`」并迁移测试 |
| 旧实现消费方 | `bioLastChSet` / `bioLastChForReader` / `ctx.bioLastCh` 仅被 `has_bio` 规则与测试使用；`86-entitybriefs.feature.js` 的 `briefProjection` 自带实现，不引用它们 | 清理可行性见决策点 4 |

事实与推断：`item` 在百科卡片与实体面板均为 `D.entities` 经 `safeCopy` 的实体行，`item.important` 可直接读；`demo` 上次构建早于 `important` 字段落地，需按既定命令重建并肉眼验收。

## 4. 方案

改动落点：

1. **`template/05-entity-tags.js`**：
   - `has_bio` 规则 `match(item)` 改为：`if (!item || item.important !== true) return null; return '重要' + (TYPE_NAME[item.type] || '人物');`，复用既有 `TYPE_NAME` 映射（`00-foundation.js:359`：character 人物 / org 势力 / item 器物 / creature 妖兽）→ 四类分别显示 `重要人物` / `重要势力` / `重要器物` / `重要妖兽`，未知类型回退 `重要人物`。槽位 `name`、`cls: 'ent-tag-bio'`、`inner: 'ent-tag-bio-text'` 与独立牌匾资产 `entity-tag-bio.svg` 不变。
   - `title` 由「有生平时间轴与完整介绍」改为「重要角色（important 标记）」。
   - 删除死代码 `bioLastChSet`、`bioLastChCache`、`bioLastChForReader` 与 `ctx.bioLastCh`；`entityTagCtx()` 保留返回 `{ cutoff: CURRENT_CH }`，`buildEntityTagNodes(item, ctx, slot)` 签名与 9 处调用点不动。
2. **牌匾样式基础化**：把 `template/entitybriefs.feature.css` 的 `.ent-tag-bio`、`.ent-tag-bio-text`、`#wiki .card .n .ent-tag-bio` 三条规则（含 `__ASSET__:template/entity-tag-bio.svg` 引用）原样迁入基础主题样式 `template/83-theme-chrome.css` 的徽标段（`.spoiler-badge` 辅助级徽标旁，注释标明受控例外），`entitybriefs.feature.css` 删掉这三条与旧注释。
3. **测试**（`tests/test_entity_tags.py`）：删 `run_bio_sets` 与 `test_bio_last_ch_set_matches_brief_projection_rule`；`_RUNNER` 去掉 `c.bio` 注入；`test_has_bio_renders_plaque_with_html_text_node` 改为按 `important === true` 与四种 `type` 断言文字（重要人物/势力/器物/妖兽）、title、`important: false`/缺失/字符串 `"true"`/slot 不串/null 不显示；`test_bio_plaque_asset_and_feature_css_wired` 改为断言 `.ent-tag-bio*` 在基础 CSS 且 `entitybriefs.feature.css` 不再含该规则、资产文件不变。
4. **文档同步**：`template/README.md`、`docs/ARCHITECTURE.md`、`skills/novel-atlas/references/brief.md`（69/83/191/192 行）、`schema.md`（371 行）、`web-contract.md`（189/197 行）统一改口为「`important === true` 驱动，按实体类型显示重要人物/重要势力/重要器物/重要妖兽」；`sync_skills.py` 生成 `skills/novel-atlas/` 副本。
5. **版本与交付**：升 4.59.0（`VERSION`/`CHANGELOG.md`/`sync_version.py --write`）；重建 `output/凡人修仙传/index.html` 与 `demo/index.html`（既定 `--bg-image` 命令）并在浏览器验收。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| 牌匾触发条件 | `item.important === true`（类型限定待拍板） | 与用户原话及 4.57 复核闭环的权威标记对齐 | 继续按 `entity_briefs` 非首现检查点派生 |
| 显示位置与外观 | 保持 `name` 槽两处（百科卡片 + 实体面板）、沿用 `ent-tag-bio` 外观与 SVG 资产 | 既有视觉契约与受控例外样式不动 | 另造新标签样式/位置 |
| 数据通路 | 不改 | `important` 已在 atlas 与前端数据链路中，仅 `demo` 需重建 | 后端加新字段/切片 |
| 牌匾触发条件 | `item.important === true` 均显示（四类实体） | 与用户原话及 4.57 复核闭环的权威标记对齐 | 继续按 `entity_briefs` 非首现检查点派生 |
| 类型与牌匾文字（决策点 1，已拍板） | 四类实体 `important === true` 均显示，文字按 `TYPE_NAME` 拼「重要+类型名」：`重要人物` / `重要势力` / `重要器物` / `重要妖兽`（未知类型回退 `重要人物`） | 用户拍板「势力显示重要势力，器物就重要器物，其他同上」；复用既有 `TYPE_NAME` 与页面其它位置口径一致 | 仅 character 显示；全部统一写死「重要人物」 |
| 显示位置、外观与数据通路 | 保持 `name` 槽两处（百科卡片 + 实体面板）与 `ent-tag-bio` 外观/资产不变；不新增后端字段 | 既有视觉契约与数据链路已就绪 | 另造新标签样式/位置；后端加字段 |
| 牌匾样式归属（决策点 2，已拍板） | 迁到基础 CSS `83-theme-chrome.css` 徽标段，`entitybriefs.feature.css` 删除这三条 | 牌匾触发不再依赖 `entity_briefs`，有 important 实体的书即使无 briefs 也正常显示；无 briefs 的书产物多带该 CSS/资产已记录在影响范围 | 样式留 feature CSS（无 briefs 书裸文字）；扩 build 注入（连带注入生平 js） |
| 悬停 title 与内部名（决策点 3，已拍板） | 保留 `id: has_bio`、`.ent-tag-bio`/`.ent-tag-bio-text`、资产 `entity-tag-bio.svg`；`title` 改为「重要角色（important 标记）」 | 避免波及 CSS/资产/测试约定，同时让悬停说明符合新语义 | 内部名一起改名（范围大）；保留旧 title（不准确） |
| 死代码清理（决策点 4，已拍板） | 删除 `bioLastChSet`/`bioLastChForReader`/缓存与 `ctx.bioLastCh`，迁对应旧测试；`entityTagCtx()` 保留 `{cutoff}` 与函数签名 | 无其他消费方（`86-entitybriefs.feature.js` 的 `briefProjection` 独立实现），符合收口替换；不动 9 处调用点与 ctx 体系 | 保留死代码；连 ctx 体系一起简化（改动面大） |

## 5. 影响范围、风险与回滚

- 影响：`template/05-entity-tags.js`（主改动）；视决策点 2 迁移 `template/entitybriefs.feature.css` 与基础 CSS；`tests/test_entity_tags.py`；`skills/novel-atlas/references/{brief,schema,web-contract}.md`、`template/README.md`、`docs/ARCHITECTURE.md`；`demo/index.html` 与 `demo/atlas-web/*` 重建；`VERSION`/`CHANGELOG.md`/`README*`/`.claude-plugin/*` 由 `sync_version.py` 同步；`skills/novel-atlas/` 副本由 `sync_skills.py` 生成。
- 保持不变：`important` 数据生成与 merge/override 契约；`entitybriefs.feature.js` 生平时间轴与简介三档逻辑；`text_safety`、`geo_status` 标签；`--review/--approve/--from-important`；书数据。
- 主要风险：① 三本真实书与 demo 的牌匾数量变化（凡人 +5、蛊真人 +14、遮天 +9），属预期；② 若选择样式迁移且旧书无 `entity_briefs`，构建产物也会带上牌匾 CSS/SVG 资产（fictional 等无 important 实体的书也会内联/拷贝资产，逐字节不再与改动前一致，属模板可见变更需版本记录）；③ 旧测试直接以 `bio` 集合断言牌匾，必须迁移；④ `demo` 重建需带既定 `--bg-image` 参数。
- 回滚：单次提交整体回滚；纯前端派生标签变更，无数据迁移。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 单元 / 契约 | 迁移并新增 `tests/test_entity_tags.py`（`important: true` 出牌匾、`false`/缺失不出、非 character 行为按拍板、不再依赖 `bio`）；`node --check` 拼接后的 viewer 脚本 | 先红后绿；全部断言通过 | 通过：改测试后先红（9 tests 中 6 失败，旧 `bioLastCh` 依赖），改 `05-entity-tags.js` 与迁移 CSS 后 9 tests OK；四类文字 / 非 true 不显示 / 字符串 `"true"` 不显示 / slot 不串 / 未知类型回退 / 不改输入 / 旧散点实现删除 / 牌匾样式在基础 CSS 且 feature css 不再含规则均已断言 |
| 全量门禁 | `python -m unittest discover -s tests -v`、`sync_version.py --check`、`sync_skills.py --check`、`sync_docs.py --check`、`release_check.py` | 全绿、零漂移 | 通过：`Ran 1220 tests ... OK`（EXIT=0，较 4.58 少 1 例为删除 `bioLastChSet` 旧测试）；`release_check.py` 通过（4.59.0）；`sync_version` / `sync_docs` / `sync_skills` 三项 `--check` 全过 |
| 真实渲染验收 | 重建 `output/凡人修仙传/index.html` 与 `demo/index.html`（既定 `--bg-image` 命令），浏览器检查百科卡片与实体面板：important=true 实体的牌匾出现、数量与 `important` 集合一致、非 important 实体无牌匾、控制台无报错；窄屏 390 检查布局 | 渲染正确、无 JS 错误、牌匾样式完好 | 通过：重建 `output/凡人修仙传/index.html`（single）与 `demo/index.html`（link + 既定 bg 图），书数据 3271 文件 sha256 前后一致；无头 Chrome 验收：demo 角色 tab 全量 959 卡 / 20 页，15 张带牌匾且恰为 15 个 `important` 角色（韩立、墨大夫、曲魂、厉飞雨、李化元、南宫婉、青元子、元瑶、极阴祖师、紫灵仙子、银月、大衍神君、玲珑、冰凤、宝花），文字全「重要人物」、title 全「重要角色（important 标记）」、无多余牌匾；面板点韩立有 92px 外链 SVG 牌匾、非 important「方脸修士」无牌匾；390×844 卡片 `scrollWidth=clientWidth=353` 无横向溢出；single 页首页仅韩立带 58px 内联 SVG 牌匾、面板同验；两端 JS 异常 0；截图肉眼确认 |
| 真实书回归 | 对凡人 / 蛊真人 / 遮天 / fictional 复核 `important=true` 集合与旧 `has_bio` 集合差异、书数据 sha256 不变、重建后数据含 `important` | 集合差异与第 3 节一致；书数据零改动 | 通过：`important=true` 集合凡人 15 / 蛊真人 23 / 遮天 9 / fictional 0（全为 character；旧 `has_bio` 集合 10 / 9 / 0 / 0，无旧牌匾实体丢失）；构建前后书数据 sha256 一致；`demo/atlas-web/entities.js` 含 `important:true` 15 次；fictional `validate.py` 通过（警告 2）+ `build.py` 成功（无 important 实体故页面无牌匾元素，但基础 CSS 与牌匾 SVG 资产已随模板打包） |
| 重装验证 | `pack_skill.py` 打包解压到独立目录，脱离仓库对 `output/遮天` 跑 `build.py` 并核对页面含牌匾规则与新样式 | 退出码 0、页面含 `important` 判定与牌匾资产 | 通过：`pack_skill.py` 解压到独立目录，对遮天副本 fresh build（有 `entity_briefs`）：rc 0，页面含新规则、`.ent-tag-bio` 样式、9 个 `important` 与 entitybriefs feature（`.ent-brief-section`）；删除副本 `atlas/entity_briefs.json` 后再 build：rc 0，新规则与基础 `.ent-tag-bio` 样式仍在、9 个 `important` 仍在，而 entitybriefs feature 不再注入（无 `.ent-brief-section`）——决策点 2 生效 |

## 7. 决策记录

- 2026-12-31：原始需求与影响面确认——牌匾由 `important === true` 驱动；当前三本真实书 `important=true` 全为 character（凡人 15 / 蛊真人 23 / 遮天 9），旧 `has_bio` 集合分别为 10 / 9 / 0（无旧牌匾实体丢失）；`important` 字段已在前端数据链路中，`demo` 需重建。
- 2026-12-31：待用户拍板 4 项（决策点 1 是否限定 character / 决策点 2 牌匾样式是否迁出 feature css / 决策点 3 title 文案与内部命名 / 决策点 4 `bioLastCh*` 死代码与测试清理）。
- 2026-12-31 拍板（用户答复）：
  - 决策点 1：**按实体类型显示对应牌匾文字**——用户答复「势力显示重要势力，器物就重要器物，其他同上」；结合仓库 `TYPE_NAME`（character 人物 / org 势力 / item 器物 / creature 妖兽）定为 `重要` + 类型名：`重要人物`/`重要势力`/`重要器物`/`重要妖兽`，四类 `important === true` 均显示，不再限定 character。
  - 决策点 2：**选推荐项 A**，牌匾样式迁入基础 CSS `83-theme-chrome.css`，`entitybriefs.feature.css` 删除对应三条规则；否决留 feature CSS（裸文字）与扩 build 注入。
  - 决策点 3：**选推荐项 A**，保留内部 `id: has_bio` / `.ent-tag-bio` / 资产 `entity-tag-bio.svg`，`title` 改为「重要角色（important 标记）」；否决一起改名与保留旧 title。
  - 决策点 4：**选推荐项 A**，删除 `bioLastCh*` 死代码并迁移测试，`entityTagCtx()` 保留 `{ cutoff }`、`buildEntityTagNodes(item, ctx, slot)` 签名与调用点不动；否决保留死代码与简化 ctx 体系。
