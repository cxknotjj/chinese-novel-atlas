# 声明式图鉴：按书的类别收集条目与规整字段

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-16 |
| 所属模块 | scripts |
| 需求来源 | feature(plan).md #3；用户「详细看看3，看看有什么需要grill我的」 |

## 1. 原始诉求

> `feature(plan).md` #3：新增声明式「图鉴」——在 `<书>/collections.json` 声明图鉴（`id`、`name`、纳入口径 `rule`、`examples`、允许的 `entity.type`、有序 `fields` 与枚举值），条目仍是 `entities` 里的一条、多一个 `collection` 标签，字段值写进 `attrs`；抽取按声明收全并规整字段；lint / merge 按声明校验、归一旧键并在 atlas 落 `collections.json` 快照；页面新增顶层「图鉴」视图，按声明渲染分栏、筛选、排序、卡片，并复用 `attrs_safe` / `attrs_by_ch` 按阅读进度截断。

背景：固定四种 `entity.type` 与六种 `concept.kind` 收不住「一本书特别在意的类别」（蛊虫、妖兽、帝兵等），同类条目的字段键名自由漂移，页面百科也只有固定分栏，不能按类别筛选、排序或展示声明字段。现在处理是因为这需要同时改批次契约、merge、atlas 切片、页面视图与文档。

## 2. 目标与边界

**目标**

- 书级声明驱动图鉴的条目归属、字段取值与页面展示；未写 `collections.json` 的书流程与产物逐字节不变（2026-12-16 确认条件写出切片）。
- 抽取哪些图鉴由用户决定：拆书时 agent 先问用户要收哪些类别（如蛊虫、妖兽）；用户已在对话里点名或预写类别清单则以用户为准，不再重复问；用户只给类别名时由 agent 补全 `rule` / `examples` / 字段与枚举并开抽，不逐项打断；agent 可在用户列表之外追加推荐图鉴，并在声明里以 `origin`（`user` / `suggested`）标注来源（2026-12-17 确认）。
- 条目复用 `entities` / `concepts` 的身份、别名归并、关系、`first_ch` 与安全投影，不产生第二套身份。
- 声明、成员归属与字段值都能被 lint / validate 校验；页面按阅读进度截断。
- 按 `docs/ARCHITECTURE.md`「加一个 atlas 域」的改动地图落地切片、校验、文档与测试。

**非目标**

- 不把图鉴做成独立于 `entities` / `concepts` 的 `codex` 域或第二份条目表。
- 不改实体 id 派生、实体归并规则与 `entity.type` 枚举。
- 不把抽取口径 `rule` / `examples` 渲染进页面或写进 `atlas/` 快照。
- 不引入字段引用类型（持有者等关系继续用 `relations`）。
- 不内置代码预设的原型；不在本次同步设定集 Markdown / CSV 等导出产物。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| 实体类型与概念类别是固定枚举 | `scripts/novel_atlas/enums.py:13-19`：`ENTITY_TYPES={"character","org","item","creature"}`、`CONCEPT_KINDS` 六种 | 没有按书声明类别或收全类别的口子 |
| `attrs` 是自由对象，键名不受契约约束 | `scripts/novel_atlas/contracts.py:45-46`、`106` 只写类型 `object`；`batch_template.md:55-57` 示例为任意键 | 字段键名只能靠模型自觉，需要声明后才能规整与校验 |
| 现有校验只认识少量固定 attrs 键 | `validate/schema.py:78-93` 查 `attrs.所属`；`validate/realms.py:27-50` 查 `attrs.修为` | 新规则要避免把现有通用键误报为「未声明键」 |
| 实体合并只做浅合并 attrs | `merge/record.py:43-44` `cur["attrs"].update(e["attrs"])`；`merge/entities.py:53-57` 选主记录后调 `build_head` | 同一实体跨批次的 `collection` 标签冲突、旧键归一都需新增合并规则 |
| 批次 lint 当前拿不到书根声明 | `lint.py:38` `check(batch, meta, chapters_dir, records=None, known=None)`；`lint_batch.py:126-139` 有 `book` 但未传入；`merge/pipeline.py:84` 有 `root` | 声明校验需要把 `collections` 声明从入口传入 lint/merge（可借鉴 `place_levels.overrides.json` 的读取与优先级，`merge/places.py`、`pipeline.py:163-167`） |
| atlas 切片表是固定字典，每次 merge 全量写切片 | `store.py:18` `SCHEMA_VERSION = 3`；`store.py:23-38` `SLICES`；`store.py:85-93` 遍历 `SLICES` 写每个切片与 manifest | 无条件加 `collections` 切片会改变所有老书的 manifest/产物，与「无声明书逐字节不变」冲突，需要条件写出或升版本决策 |
| 读取侧按域加载固定切片名 | `export/web.py:55-65` 遍历 `SLICES` 写 `atlas-web/<name>.js`；`00-foundation.js:858-864` `VIEW_DOMAINS` 写死视图→切片；`slices.py:24-31` 用 `SLICES` | 新域/新视图要同时改切片、link 形态加载与视图→域表；缺失切片时 `mergeDomain` 按 `undefined` 跳过（`00-foundation.js:881-891`） |
| 安全投影已支持 attrs 按章截断 | `cutoff.py:36-62` `_text_at` 处理 `attrs_by_ch` / `attrs_safe`；`cutoff.py:344-361` 对实体应用；`00-foundation.js:63-90` `safeCopy` 同口径 | 图鉴字段直接放 `attrs` 即可复用安全层，无需另一套投影；`collection` 标签本身不含剧透文字 |
| 页面视图、百科分栏都是写死的 | `template/viewer.html:71-79` 九个固定 tab；`template/30-views.js:5-20` `views`/`VIEW_LABEL`/`isView`；`template/30-views.js:110-152` `setView` 分发；`template/40-wiki-geo.js:72-99` 百科固定五栏 | 新增顶层视图或百科分栏都要改视图注册、URL 参数校验、导航与渲染；顶层视图按模板约定还要补雪碧图 symbol 与首页入口 |
| 批次文档由契约渲染，错误码有门禁 | `contracts.py:1-9` 声明批次字段并渲染到 `references/schema.md`；`diagnostics.py:31-94` `CODES` 由 `test_diagnostics.py` 与 lint 实际发出的码比对 | 给 `entities` 加 `collection` 字段、新增 lint 码都要同步契约表、文档与测试 |
| 抽取目录由脚本生成固定四节 | `catalog.py:59-149` `build()` 只输出境界/实体目录/地点目录/未回收伏笔 | 图鉴声明需要进入抽取提示（`catalog.py` 与 `batch_template.md` 的占位符），否则子 Agent 不知道有哪些图鉴与字段 |

事实与推断：`feature(plan).md` 给出的《蛊真人》《凡人修仙传》数量未在本轮重新跑数据核对；视为需求背景而非实现约束。`rule` 无法由脚本自动判定归属，推断只能是抽取口径 + 抽取端写标签 + 人工 `assign` 兜底，需在决策点确认。

## 4. 方案

### 4.1 数据与声明

- 书目录放 `<书>/collections.json`（schema `collections/1`）：
  - `collections[]`：`id`、`name`、`rule`、`examples`、`entity_types[]`（允许的 `entity.type`）、`concept_kinds[]`（允许的 `concept.kind`）、有序 `fields[]`、`origin`（`user` / `suggested`，标注该图鉴由用户指定还是 agent 追加推荐；只留在声明，不进快照与页面）。
  - `fields[]`：`key`（`attrs` 规范键）、`type`（v1 只 `text` / `enum` / `number`）、`values[]`（enum 必填有序）、`aliases[]`（旧键归一，可选）、`required`（可选）。
  - `assign`：人工结论，`{collection_id: [实体/概念 id 或正名, ...]}`；命中条目以 assign 为准，未命中条目沿用批次标签（`assign` 类似 `place_levels.overrides.json`，merge 每次读回）。
- 用户请求文件 `<书>/collections.request.json`（可选，用户预写，schema `collections-request/1`）：`collections` 数组元素可为类别名字符串（如 `"蛊虫"`）或对象（`name` 必填，可带 `id` / `rule` / `examples` / `entity_types` / `concept_kinds` / `fields` 覆盖 agent 草案）；请求里的类别必须全部进入 `collections.json` 并标 `origin: "user"`，只给名称时其余由 agent 补全。
- 声明生成（analyze 流程，在目录生成之后、批次抽取之前）：
  1. 用户已在对话里点名类别或存在 `collections.request.json` → 以用户列表为准，不再重复询问；
  2. 否则 agent 读目录与简介，提出候选图鉴（类别 + 字段草案），向用户询问一轮要收哪些类别；
  3. 用户只给类别名时由 agent 直接补全 `rule` / `examples` / 字段与枚举并开抽，不逐项打断用户；用户之后可改 `collections.json` 再重跑 merge；
  4. agent 可在用户列表之外追加推荐图鉴，标 `origin: "suggested"`；
  5. 用户明确不要图鉴或最终没有任何声明时，不写 `collections.json`，走无声明兼容路径。
- 批次契约：`entities` 与 `concepts` 都加 `collection`（`list[str]`，可为空），`concepts` 另补 `attrs` / `attrs_safe` / `attrs_by_ch`（与 entities 同构）；`contracts.py` 与 `references/schema.md` 的「批次输入」同步，`batch_template.md` 补示例。
- 字段值放条目 `attrs` 顶层键；`attrs_safe` / `attrs_by_ch` 复用现有安全投影（`cutoff.py` 与 `00-foundation.js` 的 `safeCopy` 已处理 attrs 安全层，无需另造投影）。
- 多图鉴：`collection` 为数组，一条目可属多个图鉴；页面各图鉴分别展示、计数按图鉴去重（每个图鉴内条目唯一）。
- 合并：`merge_entities` / `merge_concepts` 产出 `collection` 数组（并集去重）；merge 读 `collections.json`，先按 `assign` 覆盖成员归属，再按字段 `aliases` 把 `attrs` / `attrs_safe` / `attrs_by_ch` 的旧键归一到规范键，最后按声明校验并写 `atlas/collections.json` 快照（只含 `id` / `name` / 允许来源 / 有序 `fields` 与枚举，**不含** `rule` / `examples` / `origin`）。

### 4.2 校验与兼容

- lint / validate：`collection` id 必须已声明；条目类型/概念 kind 必须在声明允许范围内；enum 值越界、number 非数值、`required` 字段缺失报错（error）；`collections.request.json` 里用户点名的每个类别都必须在 `collections.json` 中存在（缺项报错，防止用户决定被漏掉），声明中每个图鉴须有 `origin`；图鉴成员的未声明 `attrs` 键给 warning，但排除通用键白名单（如 `修为` / `所属` / `所属势力` / `身份` / `mainStamp` / `extent`）与其它 `process` 布局键；新错误码登记进 `diagnostics.CODES` 并补 `tests/test_diagnostics.py` 门禁。
- 无声明书兼容：`collections.json` 不存在时，不写 `atlas/collections.json` 与 manifest 条目，atlas / 页面 / 导出逐字节不变，`SCHEMA_VERSION` 保持 3；`store.py` 条件写出切片，`export/web.py` 对无声明书不生成 `collections.js`。
- 抽取入口：`catalog.py` 在存在声明时输出本书图鉴契约块（id、名称、纳入口径、允许来源、字段与枚举、已有成员），供 `batch_template.md` 的 `{{COLLECTIONS}}` 注入；无声明书时该块为空、不改变既有目录输出。

### 4.3 页面

- 顶层视图 `collections`（「图鉴」）：`viewer.html` 新增卷目与首页入口、雪碧图 symbol（模板约定）；`30-views.js` 注册 `views` / `VIEW_LABEL` / `VIEW_DOMAINS` / `setView` 分发；无声明时隐藏该卷目。
- 图鉴页：按声明渲染分类 tab；默认按 `first_ch` 升序，标题行支持按声明字段排序（enum 按声明顺序、number 按大小）与按条目类型/枚举值筛选；卡片复用现有实体/概念详情跳转；空图鉴（当前进度下 0 条可见成员）隐藏 tab，避免提前暴露未来类别；link 形态下声明元数据进 core、条目域按需懒加载。
- 不写死任何书名/类别专词；示例只放 `analyze.md` 通用声明模板。

### 4.4 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| 图鉴覆盖哪些条目 | entities + concepts（2026-12-16 确认） | 用户拍板：器物/异兽与功法/丹药/品阶都纳入同一套声明 | 仅 entities 的 v1 方案 |
| 一条目是否可属多个图鉴 | 允许一对多（2026-12-16 确认） | 用户拍板：`collection` 标签按数组处理，页面计数去重与跨批冲突规则待方案细化 | 单选标签 |
| 页面入口 | 顶层视图（2026-12-16 确认） | 新增「图鉴」卷目 `?view=collections`，有声明才出现；不改百科固定分栏 | 并入百科 tab |
| 已有书成员回填 | 批次 + `assign` 都支持，`assign` 优先（2026-12-16 确认） | 兼顾重抽与人工结论，`assign` 类似 `place_levels.overrides.json` | 只支持其中一种 |
| 字段与自由 `attrs` 共存 / 旧键归一 | `attrs` 顶层键；字段声明可带旧键别名；未声明键 warning 只查图鉴成员且排除通用键白名单（2026-12-16 确认） | 用户拍板；既有通用键（修为/所属/身份等）不误报 | 隔离到 attrs 子对象 / 不自动归一 |
| 无声明书产物逐字节不变如何落切片 | 条件写出切片（2026-12-16 确认） | 仅存在声明时写 `atlas/collections.json` 与 manifest 条目；无声明书输出逐字节不变，`SCHEMA_VERSION` 保持 3 | 常驻空切片 + 升版本 |
| concepts 的图鉴字段落点 | 给 concepts 补 `attrs` / `attrs_safe` / `attrs_by_ch`（2026-12-16 确认） | 与 entities 同构；cutoff 与页面 `safeCopy` 已通用处理 attrs 安全层 | 另设 `collection_fields` |
| 内置图鉴原型 | 只给文档示例（2026-12-16 确认） | 不写代码预设，`analyze.md` 给可复制的通用声明示例；声明保持唯一来源 | 内置通用原型 |
| 导出范围 | 只做页面与快照（2026-12-16 确认） | 图鉴只进 viewer 页面与 `atlas/collections.json`；设定集 Markdown / CSV 导出本次不改 | 同步支持导出 |
| 页面默认排序与筛选 | `first_ch` 默认 + 字段排序筛选（2026-12-16 确认） | 默认按 `first_ch` 升序，标题行支持按声明字段排序与按类型/枚举值筛选 | 最简分页列表 |
| 快照内容 | 不含 `rule` / `examples`（2026-12-16 确认） | 快照随单文件页面发布，只留页面需要的元数据，避免泄漏未来口径 | 完整声明进快照 |
| 空图鉴展示 | 隐藏 0 条图鉴（2026-12-16 确认） | 当前进度下无可见成员则不出 tab，避免剧透未来类别 | 显示禁用 tab |

## 5. 影响范围、风险与回滚

- 影响：`scripts/novel_atlas/{collections.py(新增),contracts.py,lint.py,store.py,cutoff.py,diagnostics.py}`、`validate/{__init__.py,collections.py(新增)}`、`merge/{pipeline.py,record.py,concepts.py}`、`export/{web.py,assets.py}`、`catalog.py`、`lint_batch.py`、`build.py`、`merge.py`、`slices.py`、`batch_template.md`、`docs/ARCHITECTURE.md`、`template/README.md`、`template/viewer.html`（仅 3 行功能占位）、`template/{85-collections.feature.js,collections.feature.css,collections.feature.html}(新增)`、`tests/{test_collections.py(新增),...}`、`skills/novel-atlas/{references/{schema,analyze,error-codes,cli-contract,web-contract,export}.md,template/...}` 同步副本；新增用户请求文件 `<书>/collections.request.json` 的读取与校验。
- 保持不变：无 `collections.json` 的现有书输出逐字节不变；实体 id 与 `entity.type`；`rule`/`examples`/`origin` 不进页面和快照；既有 concepts 无 `attrs` 数据仍可正常合并。
- 主要风险：新切片改变所有书 manifest（→ 条件写出 + 回归测试）；未声明键 warning 误伤现有 `attrs`（→ 白名单/限定图鉴成员）；跨批 `collection` 标签冲突与 assign 覆盖语义（→ 并集去重 + assign 权威，lint/merge 双测）；页面按进度截断时声明仍显示未来类别（→ 0 条图鉴隐藏 + 安全投影测试）；`concepts` 新增 attrs 字段改契约表（→ 契约文档与反例测试）；用户点名的类别被 agent 漏掉（→ 请求文件校验缺项报错 + 声明 `origin` 标注）。
- 回滚：纯增量数据，删除书目录的 `collections.json`（及 `collections.request.json`）与批次中的 `collection` 字段后重跑 `merge` 即可回到无图鉴产物；无迁移或清理需求（因不升 `SCHEMA_VERSION`）。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 单元 / 契约 | `python -m unittest discover -s tests -q`（新增声明解析/校验/assign 优先/多图鉴/旧键归一/安全投影/cutoff/契约文档/诊断码/页面模型测试） | 新规则反例通过；无声明书原有测试不变 | 通过：全量 742 项测试 OK（含新增 `tests/test_collections.py` 12 项；`test_diagnostics` 码表与 `test_contract_docs` 文档块门禁通过） |
| 声明生成契约 | 解析 `collections.request.json`（字符串与对象两种写法）；用户点名的类别全部进入声明且 `origin=user`，agent 追加项标 `origin=suggested`；请求类别缺失时报错；无请求文件与无声明书时行为不变 | 用户决定不被丢失；来源可区分 | 通过：`DeclarationTest` / `LintCollectionsTest` / `EndToEndTest` 覆盖；`merge.py` 遇缺失请求类别直接拒绝，`validate.py` 规则「图鉴」也能拦住合并后补写的请求缺项 |
| 真实书回归 | 对 `output/fictional` 与一本无声明真实书跑改动前后 `merge` 与 `build`，比对产物哈希 | 无声明书 atlas 与页面逐字节不变 | 通过：虚构书单文件 `33867688…`、link 页 `8b4e5fad…` 与基线一致（atlas-web 16 个文件逐个一致）；`output/遮天` 副本 merge 后 `diff -r` 与基线无差异、link 页 `81fae623…` 一致；`demo/index.html` 重建哈希 `47f52ff9…` 与仓库一致 |
| 重装验证 | 按 AGENTS.md「验证」以新用户视角重装 skill 后复跑相关命令 | 声明校验、merge、build 可用 | 通过：复制 `skills/novel-atlas/` 到 `.tmp/reinstall2` 后独立构建带图鉴合成书成功（单文件含 `data-view="collections"`、link 生成 `atlas-web/collections.js`），无图鉴书无占位残留；与仓库构建仅差包内打包版 manifest（预期） |
| 浏览器验收 | 无头 Chrome 打开合成书图鉴页（1440 / 500 宽） | 首页入口、tab、筛选、排序、分页、点击详情、进度截断正常，控制台无报错 | 通过：首页入口「图鉴」与「9 个视图」文案；图鉴页 tab 蛊虫3/仙道杀招2、按宿主排序、按品阶筛选、切 tab、点卡片开详情；`cutoff=1` 时杀招 tab 隐藏；link 形态懒加载正常；`errs=[]`；桌面/手机截图无溢出 |

## 7. 决策记录

- 2026-12-16：第一轮 grill 决策：
  - 图鉴范围：entities + concepts 都纳入（否掉「仅 entities」）。
  - 成员归属：允许一条目属于多个图鉴（`collection` 按数组/多值处理）。
  - 已有书回填：批次写标签与 `collections.json` 的 `assign` 都支持，`assign` 优先。
  - 字段落点：字段值放 `attrs` 顶层；字段声明可带旧键别名并在 merge 归一；未声明键 warning 只查图鉴成员且排除通用键白名单（否掉「隔离到 attrs 子对象」「不自动归一」）。
- 2026-12-16：第二轮 grill 决策：
  - 页面入口：顶层视图（新增「图鉴」卷目与 `?view=collections`，有声明才出现）。
  - concepts 字段落点：给 concepts 补 `attrs` / `attrs_safe` / `attrs_by_ch`，与 entities 同构。
  - 切片兼容：条件写出 `atlas/collections.json` 与 manifest 条目，无声明书逐字节不变，`SCHEMA_VERSION` 保持 3。
  - 内置原型：不写代码预设，只在 `analyze.md` 给通用示例声明。
- 2026-12-16：第三轮 grill 决策：
  - 导出范围：只做页面与 `atlas/collections.json` 快照，设定集 Markdown / CSV 等导出本次不改。
  - 页面排序筛选：默认 `first_ch` 升序，支持按声明字段排序 + 按条目类型/枚举值筛选。
  - 快照内容：不含 `rule` / `examples`（只留页面需要的元数据）。
  - 空图鉴：当前进度下 0 条可见成员的图鉴隐藏 tab。
- 2026-12-16：grill 收尾：所有会改变实现方向的决策点均已拍板；方案、关键决策与测试计划已回写，下一步按方案编码（待用户确认开始）。
- 2026-12-17：用户补充需求「用户可以决定抽取哪些概念，像蛊虫这种概念」，追加 grill 决策：
  - 决定入口：拆书对话询问 + 预写清单优先——用户已在对话里点名类别或预写 `<书>/collections.request.json` 时以用户为准，不再重复问；否则 agent 读目录/简介后向用户询问一轮要收哪些类别。
  - 规则与字段：用户只给类别名时由 agent 直接补全 `rule` / `examples` / 字段与枚举并开抽，不逐项打断用户；用户之后可改 `collections.json` 再重跑 merge。
  - 追加范围：允许 agent 在用户列表之外追加推荐图鉴，声明里以 `origin`（`user` / `suggested`）标注来源；`origin` 不进页面与快照，请求文件中用户点名的类别缺项时报错。
- 2026-12-16：收到需求，读完 `feature(plan).md` #3 与相关代码，建立 WIP 方案；以下决策点待 grill：
  1. 范围：只 entities 还是也含 concepts（feature(plan) 待定 1）。
  2. 一条目能否进多个图鉴（待定 2）。
  3. 入口顶层视图还是并入百科 tab（待定 3）。
  4. 已有书回填：改 `out/` 批次 vs `collections.json` 的 `assign`（待定 4）。
  5. 是否内置常见图鉴原型（待定 5）。
  6. 字段值如何与现有自由 `attrs` 共存、旧键如何归一、未声明键 warning 的适用范围。
  7. 新增 `collections` 切片如何做到无声明书逐字节不变（条件写切片 vs 升 `SCHEMA_VERSION`）。
  8. 导出（设定集 Markdown / CSV / 静态站）是否同步支持图鉴。
  9. 图鉴页的默认排序 / 筛选与空图鉴展示口径。

- 2026-12-17：实现落地的关键细节与偏离（均已回写并验证）：
  - 无声明书页面逐字节不变：不改基础模板源，改为可选功能文件 `template/85-collections.feature.js` / `collections.feature.css` / `collections.feature.html` + `viewer.html` 三处占位行；`build.py` 只在 atlas 有 `collections` 切片时注入，否则整行删除占位。功能 JS 与基础模块同闭包，运行时扩展 `views` / `VIEW_LABEL` / `VIEW_DOMAINS` 并包装 `setView`；skill 包限制两级目录，功能文件平铺在 `template/` 用 `*.feature.*` 命名。
  - 可选切片：`store.SLICES` 末尾加 `collections` 并新增 `OPTIONAL_SLICES`；`write_atlas` 空则跳过（manifest 不记），`read_slice` 缺失返回 `[]`，`load_atlas` 跳过缺失可选域；`export/web.py` 无声明书不生成 `collections.js`、core 只在声明存在时带 `collections` 元数据。
  - 必填字段校验口径：批次 lint 的「必填字段缺失」改为 warning（`collection_field_required`），因为后续批次的增量更新条目只写变化字段，不能要求重复必填；合并后 `validate` 按最终 attrs 以规则「图鉴」报 error。enum / number 仍为 lint error；取值同时认规范键与旧键别名（批次阶段旧键可先通过，merge 归一）。
  - 快照字段：`fields[]` 只留 `key` / `type` / `values`（非 enum 为 `[]`），不含 `aliases` / `required` / `rule` / `examples` / `origin`；`validate` 核对 `atlas/collections.json` 与声明快照一致。
  - 声明校验：`declaration_problems` 另查 `schema`、`entity_types`/`concept_kinds` 至少一个非空、字段别名冲突、`assign` key 已声明；`merge`/`lint_batch`/`catalog` 读声明失败直接停，`validate` 以规则「图鉴」逐条报并给 `assign` 找不到条目的 warning。
  - 页面细节：默认 `first_ch` 升序；字段排序 enum 按声明顺序、number 按大小、text 按中文且缺值置后；筛选支持来源类型与每个 enum 字段；分页复用 `pagerEl`；卡片字段取当前进度下的 `attrs`（已走 safeCopy）；点击实体跳图谱、概念开详情面板；声明存在才注入卷目与首页入口。
