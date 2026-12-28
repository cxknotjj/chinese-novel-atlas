# 为有生平的实体建立系统派生标签机制，首个标签为「生平」

> 已被 `design/template/20261228-entity-tag-mechanism.wip.md` 替代：用户选定 B（彻底收口），目标从单一生平标签升级为基础层通用标签机制，收编现有两项派生徽标。

| 项 | 内容 |
|---|---|
| 状态 | SUPERSEDED |
| 创建日期 | 2026-12-28 |
| 所属模块 | template |
| 需求来源 | 用户 2026-12-28 原话：「我打算添加一个新功能，针对那些有生平的实体添加一个标签，让他们更加的醒目」「我打算为项目添加一个这个机制」及 grill 答复 |

## 1. 原始诉求

> 针对那些有生平的实体添加一个标签，让他们更加的醒目 → 为项目添加一个标签机制

4.47.0 之后，分析期给三类域（entities / places / concepts）的首现条目都写了首现检查点，4.48.0 又让有非首现生平检查点的实体在越过最后检查点后显示完整版简介。但页面上有生平的实体与只有首现一句的实体**外观完全一致**，读者必须逐个点开才能知道有没有「生平」时间轴和完整介绍。

用户希望先建立一套**可复用的系统级标签机制**，第一个标签用来标记「有生平」的实体，让核心角色在列表中更醒目。展示位置与文案形态待设计图确认后再定。

## 2. 目标与边界

**目标**

- 建立「系统派生标签」机制：标签由数据事实在前端实时推导，不落盘成实体字段，不改分析期抽取契约；由一张注册表（id → 判定函数、文案、title、样式类）与统一渲染位组成，后续新增标签只需加注册项。
- 首个标签 `has_bio`：**存在非首现单章窗口的生平检查点**（即跑过 `brief.py` 50 章滚动生平 / 与 profile 同一次可选操作产出）的实体即命中；判定与 4.48.0 的 `chₙ` 门槛同口径。
- `has_bio` **首现起常显**（不设阅读进度门槛，纯导航提示，不视作剧透）。
- 无生平 / 无标签命中的书，页面输出与改动前逐字节一致（沿用 `template/README.md` 的可选功能注入约定）。

**非目标**

- 不做用户自定义标签、标签编辑或标签持久化文件。
- 暂不做标签筛选；等注册标签超过两个、确有「只看有生平」需求时再另起方案。
- 不改 `collections.json`（书级声明式图鉴分类，含 `assign` 人工结论与 `attrs` 字段值）的职责与数据契约。
- 不新增 atlas 切片、不改 `atlas/` 数据契约或 `build.py` 的注入条件；标签机制的注入边界（仅随 `entitybriefs` 可选功能，还是进基础层以收编现有徽标）见第 4 节「收口范围」待决断项。
- 不把交互按钮（势力归属跳转、地点/地图 chip）、数据字段（阵营/别名/上级/属性）、视图内统计徽标（情绪·张力、伏笔状态、疑点严重度、阶段统计条）纳入标签机制。
- 不处理图谱节点、搜索结果、地点/概念卡片的标签位置（除非后续展示位置决策明确包含）。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| 有生平实体在列表里没有视觉区分 | `template/40-wiki-geo.js` 百科卡片仅渲染类型、名字、`.wk-ch`（第 N 章）、简介前 64 字与 `textSafetyBadge` | 卡片本身无「有生平」信号，需要新增标签位 |
| 已有「非首现生平检查点」的现成判定集合 | `template/86-entitybriefs.feature.js::briefProjection` 的 `lastCh` 只计 `window[0] !== window[1]` 的检查点；`cutoff.py::_brief_summaries` 同口径 | 直接复用 `lastCh` 作为 `has_bio` 判定，与 4.48.0 完整版门槛共享单一真相 |
| 标签稀缺性适用于判定口径 | 凡人 133 条检查点中 10 个 profile 角色有非首现生平检查点（1956 实体）；蛊真人 1 个；分析期首现检查点覆盖三类域几乎全部条目 | 若按「任意检查点」判定会全员带标；按「非首现生平检查点」判定才能让标签醒目 |
| 实体面板标题有现成挂载点 | `template/20-graph-interaction.js`：`panelBody.querySelector('.ent-name-text')`，`.ent-name` 为 flex 容器（`template/30-overlays.css`），旁边已有 `.chip.grp` 等 | 若展示位置含面板，可在 `.ent-name` 内 `.ent-name-text` 之后追加标签节点 |
| 已有风险徽标与风格约定 | `template/00-foundation.js::textSafetyBadge` 用 `tpl-spoiler-badge` 挂在简介 `.d` 旁；`template/README.md:123`：`.chip` 透明底 + `1px solid var(--line-2)` 直角细线，状态徽章透明底 + `1px currentColor` 描边，状态色只留在字与线上，不用圆角胶囊与填充底色 | 新标签应挂在名字旁、与警示徽标分离，样式遵守五层主题覆盖与主题变量 |
| 已有声明式分类机制 | `skills/novel-atlas/references/schema.md`「collections（图鉴）· 声明式」：`collections.json` 声明类别与 `assign` 人工结论，成员带 `collection` 数组标签 | 新机制定位为系统派生标签，与书级声明分类互补而不重复 |

### 3.1 现有徽标 / 标签盘点与收口范围

| 现有内容 | 位置 | 语义 | 能否收进标签机制 |
|---|---|---|---|
| `textSafetyBadge`（「简介含全书信息」/「简介按进度隐藏」） | `00-foundation.js:473`、`tpl-spoiler-badge`；挂在百科卡片 `.d`、实体面板 `.ent-desc`、地点详情 `.geo-desc` | 由 `_text_safety.desc` 派生的风险提示 | **可收判定**：本质是系统派生标记；但位于简介旁且是警示语义，须保留槽位与样式。收编会触碰基础层与「无生平书逐字节不变」契约 |
| `.geo-badge.warn`（「交界 · 双方主张」、地点特殊标记） | `40-wiki-geo.js:262` `ownerBadgeNodes`、`tpl-geo-warn-badge`、`.geo-badges` | 由地点归属争议 / 特殊数据派生的状态标记 | **可收判定**：与 `has_bio` 同属派生状态；势力归属按钮（`tpl-geo-owner-badge`，可点击跳转）是交互不是标签，须保留 |
| `.wk-ch`（百科卡片「第 N 章」） | `40-wiki-geo.js:187`、`82-theme-stage.css:235` | 由 `first_ch` 派生的元信息，几乎全员出现 | **不收**：属元信息而非状态标签，全员带标会稀释醒目性；可共用细线样式令牌 |
| `collections` 的 `collection` 数组标签 | `collections.json` 声明、`assign` 人工结论、`85-collections.feature.js` 独立视图 | 书级声明式分类 + 字段治理 | **不收**：有独立声明、校验与筛选契约，收进派生机制会丢失声明治理 |
| `.chip` / `.chip.grp` / `.alias-chips` / `.lite-extra` | `20-graph-interaction.js`、`30-overlays.css` | 阵营、别名、上级等数据展示 | **不收**：是字段值展示，不是布尔派生标记 |
| `.ch-badge`（情绪·张力）、`.fs-badge`（伏笔状态）、`.anomaly-sev`（疑点严重度）、`.md-g-badge`（地图势力面）、`.geo-stage-chip`（阶段统计） | `80-analysis.js`、`30-views.js`、`60-map.css`、`50-geo.css` | 各视图内的数据状态 / 统计指标 | **不收**：语义与布局归属各自视图；仅共享 `template/README.md:123` 的细线透明底风格约定 |
| `.brand .tag`、`.rail-seal`、`.hs-mark`、`.geo-chip` / `.map-chip`、`.vl-chip` | 多处 | 装饰、导航按钮、加载骨架 | **不收**：非标签机制范畴 |

事实与推断：当前项目已有 8 处以上「一段 if 判断 + `tplEl('tpl-*-badge')` + 一份 CSS」的散点实现，新标签若继续照此写会形成第三套维护路径。统一机制宜采用「注册表 + 槽位（slot）」形态：每条规则声明 `match / text / title / cls / slot`，渲染器按 `name` / `desc` / `geo-badges` 槽位集中生成节点。**注入边界冲突**：`86-entitybriefs.feature.js` 仅在 `entity_briefs` 非空时注入；若把 `textSafetyBadge` 也收进该模块，无生平书会丢失风险提示；若收进基础层并统一 DOM，则无生平书页面不再与改动前逐字节一致。此点列为第 4 节待决断项。

## 4. 方案

改动集中在 `template/86-entitybriefs.feature.js` 与 `template/entitybriefs.feature.css`：

1. **判定单一真相**：在 `BRIEF_PURE_BEGIN/END` 纯函数块内提供 `hasBioCheckpoint(item, projection)`，其中 `projection = briefProjection(briefs, c)`，`projection.lastCh` 已只包含非首现生平检查点（与 4.48.0 的 `chₙ` 同口径）。首现起常显，不检查 `c >= lastCh`。
2. **标签注册表（含槽位）**：`ENTITY_TAG_RULES = [{ id, match, text, title, cls, slot }]`；`buildEntityTagNodes(item, projection, slot)` 按注册表与槽位生成 DOM 节点列表（全部使用 `textContent`，与 `briefEl` 一致）。槽位至少含 `name`（名字旁）、`desc`（简介旁）、`geo-badges`（地点徽标区）；后续新增标签只加注册项，不新增渲染分支。
3. **统一渲染调用**：在已确认的展示位置集中调用 `buildEntityTagNodes`，并随 `cutForReader` / `applyCutoff` / 面板重绘刷新，避免散落到各渲染函数。展示位置待用户确认（推荐百科卡片名字旁 + 实体面板 `.ent-name` 标题旁），文案与样式待设计图。
4. **样式**：在 `entitybriefs.feature.css` 追加细线透明底标签样式，只使用青简赭墨主题变量，遵守 `template/README.md:123` 的风格约定；具体形态按设计图落地。
5. **文档与测试**：完成后同步 `template/README.md`、`skills/novel-atlas/references/web-contract.md`、`docs/功能文档.md`、`CHANGELOG.md`、`VERSION` 与 skill 副本；测试覆盖判定边界（首现-only / 非首现检查点 / 三类域）、渲染位置、无生平书逐字节不变、Python/JS 口径一致性与真实渲染截图。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| 「有生平」判定口径 | 存在非首现单章窗口的生平检查点（用户 grill） | 凡人约 10 人 / 蛊真人 1 人，稀缺醒目；与 4.48.0 完整版门槛同口径 | 任意检查点（含首现）会让几乎全员带标；仅 profile 与前者近乎重合但语义更窄 |
| 进度门槛 | 首现起常显（用户 grill） | 纯导航提示，不提前暴露「后面很重要」的信息风险由用户明确接受 | 读到首个生平检查点后亮标（更保守但延后可用性） |
| 机制定位 | 系统派生标签（注册表 + 槽位 + 统一渲染，不落盘） | 由数据事实自动推导、重跑 merge 不漂移；与 `collections` 声明分类分工清晰 | 新增实体字段或书根标签文件（扩大契约、需同步分析期与校验） |
| 收口范围 | **待确认**。A（保守）：仅 `has_bio` 进注册表，`textSafetyBadge` / `.geo-badge.warn` 只共享样式令牌、不改 DOM，无生平书逐字节不变；B（彻底收口，推荐）：机制进基础层，三项派生标记统一走注册表与槽位，视觉等价但无生平书徽标 DOM 变化，需同步调整「逐字节不变」契约与测试 | 目标是避免多套方案维护；B 真正消除派生徽标散点实现，代价是触碰基础层与既有契约 | 把 `collections` / 交互 chip / 视图状态徽标一并纳入（语义与治理边界不同，会让机制膨胀成万能渲染框架） |
| 展示位置 | 待确认；推荐「百科卡片名字旁 + 实体面板 `.ent-name` 标题旁」 | 卡片帮助筛选，面板强化「有生平」身份；与 `.wk-ch` 并列不占简介行 | 暂不扩展到图谱节点（空间小、易显乱）与搜索结果 |
| 文案与样式 | 待设计图确认；遵守 `template/README.md:123` 透明底细线约定 | 用户准备提供设计图，避免提前定型后返工 | 先按「生平」朱砂小印实现再改 |

## 5. 影响范围、风险与回滚

- 影响：`template/86-entitybriefs.feature.js`、`template/entitybriefs.feature.css`、`tests/`；完成阶段同步 `template/README.md`、`skills/novel-atlas/references/web-contract.md`、`docs/功能文档.md`、`CHANGELOG.md`、`VERSION` 与 skill 副本；真实书 demo 重建。
- 保持不变：`entity_briefs` 数据与切片契约；`cutForReader` / `filter_data` 的简介三档规则；`collections` 与 `textSafetyBadge`；无 `entity_briefs` 书页面逐字节不变。
- 主要风险：
  - 判定误用 `brief_ids`（含首现）导致全员带标 → 触发条件：误把 `briefProjection().ids` 当判定集合；发现：凡人页面仅约 10 个标签；缓解：只用 `lastCh`，纯函数单测锁住首现-only 不命中。
  - 标签与 `.wk-ch` / `textSafetyBadge` 视觉打架或误读为风险提示 → 触发条件：挂到简介行或套用警示徽标样式；发现：真实渲染截图；缓解：挂名字旁、透明底细线、与设计图核对。
  - 进度切换后标签残留或重复追加 → 触发条件：面板重绘 / `applyCutoff` 时未清空旧节点；发现：多 cutoff 渲染；缓解：每次渲染前清旧节点，沿用 `renderEntityBriefSection` 的替换模式。
- 回滚：回退对应提交；无数据迁移或清理（标签不落盘）。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 单元 / 契约 | `python -m unittest discover -s tests -q`；新增标签判定与渲染契约测试 | 首现-only 不命中、非首现检查点命中；三类域与 Python `last_ch` 口径一致；无 `entity_briefs` 书页面与改动前逐字节一致 | 待验证 |
| 真实书回归 | 凡人 / 蛊真人 `validate.py` / `build.py`；重建 demo | 凡人约 10 个、蛊真人 1 个实体带标；无生平书产物不变 | 待验证 |
| 真实渲染 | 无头 Chrome / 截图对比多 cutoff 下百科卡片、实体面板 | 标签位置与样式符合设计图；拖动进度条无残留或重复；控制台无异常 | 待验证 |
| 全量与发布门禁 | `release_check.py`、`sync_* --check`、新装 skill 复跑 | 全绿、版本与 skill 同步 | 待验证 |

## 7. 决策记录

- 2026-12-28：用户提出「针对那些有生平的实体添加一个标签，让他们更加的醒目」，随后升级为「为项目添加一个标签机制」。
- 2026-12-28 grill 第一轮：
  1. 判定口径 → **非首现生平检查点**（放弃「任意检查点」，避免全员带标）。
  2. 展示位置 → 用户询问「实体面板是啥」，已解释；**待确认**。
  3. 进度门槛 → **首现起常显**（纯导航提示）。
  4. 文案与样式 → **用户将提供设计图，暂不定型**。
- 2026-12-28：用户要求先就「有生平标签」建立 WIP 方案；展示位置与文案样式留待设计图到达后写回本方案，编码前必须拍板。
- 2026-12-28：用户要求盘点现有可改造成标签机制的内容以避免多套维护。已完成全模板盘点（见 3.1），识别出 2 项现有系统派生标记（`textSafetyBadge`、`.geo-badge.warn`）可收编，`collections` / 交互 chip / 视图状态徽标应保留独立；新增「收口范围 A/B」待拍板，机制形态定为「注册表 + 槽位」。
