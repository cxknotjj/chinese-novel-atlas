# 架构导航

给**改这个仓库的 AI 与人**看的地图。回答三件事：数据怎么流、某件事该改哪几个文件、哪个事实的唯一定义在哪。

命令怎么用看 [WORKFLOW.md](../WORKFLOW.md) 与 `skills/novel-atlas/references/`；改代码的约束看 [AGENTS.md](../AGENTS.md)。

## 1. 数据流水线

```
原文 txt/md/epub
   └─ chunk.py            → chapters/ + chunk-meta.json      （分章，流程起点）
        └─ 抽取（agent 产出批次）  → out/batch-*.json              （每批一个文件，含 entities/places/relations/chapters）
             └─ lint_batch.py → out/failures.jsonl           （写完一批立刻校验）
                  └─ merge.py → atlas/*.json + merge-log.json（合并成唯一数据目录）
                       ├─ realms.py      → realms.scan.json / realms.json
                       ├─ places.py      → atlas/places.json（回填 level / branch / type）+ place_levels.overrides.json
                       └─ validate.py     → 终端 + 退出码
                            ├─ anomalies.py → anomalies.json
                            ├─ audit.py     → review/
                            ├─ atlas_map.py → atlas/spatial.json
                            └─ build.py     → site/index.html  （单文件，数据+素材内联）
```

失败停在哪：`lint_batch` 与 `validate` 用退出码表示失败；`merge` 只在前置校验不过时中止；`build` 默认先跑 `validate`、再跑地图审计（`--skip-validate` 同时跳过两者）。`atlas/` 是唯一数据目录，**不要手改**，改 `out/` 批次后重跑 `merge`。

## 2. 入口 → 模块 → 产物

入口只做参数解析与输出分发；规则都在 `novel_atlas/` 包内。`_bootstrap.py` 是导入垫片，不是入口。类别按用途分：产出数据与页面的是 **skill 主流程**，查数据与预览原文的是 **查询与预览**，只在发版和维护时用的是 **维护与发布**。

退出码约定：`0` 成功；`1` 校验有发现或需处理（`lint_batch` / `validate` / `audit` / `places` 用）；`2` 用法错误（参数缺失或非法——`ap.error` 与 argparse 的缺必填参数都走这个）。

| 入口 | 类别 | 委托给 | 读 | 写 |
|---|---|---|---|---|
| `chunk.py` | skill 主流程 | `novel_atlas/chunking/` | 原文 | `chapters/`、`chapters-batch/`、`chunk-meta.json`、`front-matter.txt` |
| `catalog.py` | skill 主流程 | `novel_atlas/batches.py`、`merge/` | `out/batch-*.json` | 终端 / `--out` 文件 |
| `lint_batch.py` | skill 主流程 | `novel_atlas/lint.py`（`check` / `check_brief_batch` / `check_mentions`）、`refs.py`、`brief_batches.py`、`mentions.py` | `out/batch-*.json`、可选 `out/briefs-*.json`、`out/mentions-*.json` | `out/failures.jsonl`、退出码 |
| `merge.py` | skill 主流程 | `novel_atlas/merge/pipeline.py` 及其模块（含 `merge/briefs.py` 首现简介汇总、`merge/mentions.py` 提及聚合） | `out/batch-*.json`、`out/briefs-*.json`（可选）、`out/mentions-*.json`（可选）、书根 `entity_briefs.json`（可选）、`chapters/` | `atlas/*.json`、`merge-log.json`、书根 `entity_briefs.json`（有新式 briefs 批次时写回） |
| `brief.py` | skill 主流程 | `novel_atlas/briefs/`（`pack` 证据包 / `apply` 校验写回 50 章检查点 / `show` 按进度查看 / `profile-pack` 人物档案证据包 / `profile-apply` 写回人物档案；配 `entity_mentions`） | `atlas/`（含可选 `entity_mentions` / `entity_briefs`）、`chapters/`、书根 `entity_briefs.json`、`bio_targets.json` | `pack` 写 `--out` 或 stdout；`apply` 写书根 `entity_briefs.json` 检查点与 `atlas/entity_briefs.json`（拒绝单章首现检查点）；`profile-apply` 写书根 `entity_briefs.json` profile + 检查点与 `atlas/`（`entities.json` 的 `desc`、`entity_briefs.json`） |
| `realms.py` | skill 主流程 | `novel_atlas/realms/` | `chapters/` | `realms.scan.json`、`realms.json` |
| `places.py` | skill 主流程 | `novel_atlas/places/`、`novel_atlas/places_taxonomy.py`（`check` / `write` / `audit`） | `atlas/`、`atlas-kit/manifest.json` | `atlas/places.json`、`place_levels.overrides.json` |
| `validate.py` | skill 主流程 | `novel_atlas/validate/` | `atlas/` | 终端 / 退出码 |
| `anomalies.py` | skill 主流程 | `novel_atlas/anomaly_rules.py` | `atlas/` | `anomalies.json` |
| `audit.py` | skill 主流程 | `novel_atlas/review/` | `anomalies.json` | `review/`、`anomalies-verdicts.json` |
| `atlas_map.py` | skill 主流程 | `novel_atlas/map/`（地图唯一入口：`info` / `skeleton` 增量对齐节点骨架 / `spatial-sync` / `apply-layout` / `organic` 只生成底形 / `regen` 整图重生成并重建页面 / `audit` / `levels`） | `atlas/`、书根 `spatial.json`、`atlas-kit/` | 书根 `spatial.json`、`atlas/spatial.json`、manifest、`index.html` |
| `build.py` | skill 主流程 | `novel_atlas/validate/`、`novel_atlas/map/audit.py`、`novel_atlas/export/` | `atlas/`、`template/`、`atlas-kit/` | `index.html` |
| `export.py` | skill 主流程 | `novel_atlas/export/` | `atlas/` | `export/` |
| `slices.py` | 查询与预览 | `novel_atlas/store.py` | `atlas/` | 终端 |
| `seek.py` | 查询与预览 | `novel_atlas/book.py`（关键词查找 / `show` 按段号打印正文） | `chapters/` | 终端 |
| `mentions.py` | 查询与预览 | `novel_atlas/book.py` | `chapters/`、`atlas/` | `mentions.json` |
| `compare.py` | 查询与预览 | `novel_atlas/foreshadow_rules.py` | 两本 `atlas/` | 终端 / HTML |
| `project.py` | 查询与预览 | `novel_atlas/cutoff.py` | `atlas/` | 前 N 章投影副本 |
| `failures.py` | 查询与预览 | —— | `out/failures.jsonl` | `out/failures.md` |
| `pack_skill.py` | 维护与发布 | —— | `skills/novel-atlas/` | zip |
| `release_check.py` | 维护与发布 | —— | `VERSION`、`skills/`、`scripts/` | 终端 / 退出码 |
| `sync_skills.py` | 维护与发布 | —— | `scripts/`、`template/`、`atlas-kit/` | `skills/novel-atlas/` |
| `sync_version.py` | 维护与发布 | —— | `VERSION`、README、`SKILL.md`、`.claude-plugin/` | 各版本标记 |
| `sync_docs.py` | 维护与发布 | 四个 `render_*markdown()` | `skills/novel-atlas/references/` | 同目录四份文档的生成块 |
| `migrate_realms.py` | 维护与发布 | —— | `realms.json` | `realms.json`（v3） |
| `accuracy.py` | 维护与发布 | `novel_atlas/store.py` | gold set、`atlas/` | 评估报告 |
| `snapshot.py` | 维护与发布 | `novel_atlas/versions.py`（`save` / `diff`） | `atlas/` | 快照 |

## 3. 改动地图

### 加一条 lint 规则

1. `novel_atlas/enums.py` —— 若引入新的枚举值（关系类型、概念类别、阵营、地理分支）
2. `novel_atlas/refs.py` 的 `REFERENCES` —— 若规则检查的是引用字段，先登记它的范围（本批 / 本批 + 目录）与允许写法（id / 派生 id / 正名）
3. `novel_atlas/diagnostics.py` 的 `CODES` —— 注册错误码（一条错误码 = 一个稳定契约，测试按码断言）
4. `novel_atlas/lint.py` —— 写规则函数，挂到 `check()`（单批）或 `check_cross_batch()`（跨批）
5. `tests/` —— 至少一条能触发它的反例
6. `skills/novel-atlas/references/analyze.md` —— 只在该错误码要对使用者可见时补

注意 `merge` 前的复查也走同一套规则（`merge/pipeline.py`），改一处即两处生效。

### 加一个 CLI 参数

1. 入口脚本的 `build_parser()` —— 加参数
2. `novel_atlas/book.py` 的 `add_book` / `add_json` —— 若属通用参数，加在这里才能被多个入口复用
3. `skills/novel-atlas/references/<对应命令>.md` —— 命令示例同步

`--book` 由 `book.py` 的 `add_book` 统一挂载：顶层与每个子命令各挂一次（子命令用 `hidden=True`，底层是 `SUPPRESS`，不覆盖顶层已解析的值），所以写在子命令前后都可以。
缺 `--book` 时由 `main` 检查并调用 `ap.error`，退出码 2。

### 加一个地图字段

1. `template/50-map-model.js` —— 建模；`attrs` 里的布局类键要加进 `LAYOUT_ATTR_KEYS`，否则会被 `attrs_by_ch` 整体替换掉
2. `template/60-map-surface.js` —— 绘制
3. `skills/novel-atlas/references/web-contract.md` + `schema-spatial.md` —— 字段契约
4. `novel_atlas/map/audit.py` —— 数据校验（错误进 `errors` 会挡住 `build.py`）；同 level 区块重叠由 `novel_atlas/map/overlap.py` 采样求交后给 warning，节点最终位置与固定底形 + 局部鼓包的有效边界由 `novel_atlas/map/derived.py` 复刻渲染侧节点避让/鼓包；节点不在所属区块有效边界内也由该模块判定
5. `tests/` —— 建模与审计各一条

### 加一个 atlas 域

1. `novel_atlas/store.py` 的 `ALL_DOMAINS` / `SLICES` —— 注册域与切片；只有部分书才有的域（如 `collections`）登记进 `OPTIONAL_SLICES`，无该域的书不写切片、不记 manifest、不生成 `atlas-web/<name>.js`
2. `novel_atlas/merge/` 下加模块，由 `merge/pipeline.py` 调用
3. `skills/novel-atlas/references/schema.md` —— 域结构
4. `novel_atlas/export/` —— 若要进页面，补内联数据
5. 可选功能：`template/<序号>-<name>.feature.js` / `<name>.feature.css` / `<name>.feature.html` + `viewer.html` 占位行，由 `build.py` 按数据注入（如 `collections`）或按构建参数注入（如 `--bg-image` → `bgimage.feature.css`），未启用时页面逐字节不变

## 4. 单点真相

同一条事实只该有一处定义，改它之前先确认没有第二份实现。

| 事实 | 唯一来源 |
|---|---|
| 实体类型、关系类型、概念类别、阵营、地理分支、地点语义类型 | `novel_atlas/enums.py` |
| 素材类别与地点语义类型对应（`type` / `place_type`） | `atlas-kit/manifest.json` |
| 图鉴声明 / 请求解析、校验、快照 | `novel_atlas/collections.py` |
| 错误码与 `Diagnostic` / `Report` | `novel_atlas/diagnostics.py` |
| 地点 level（L1–L4）与名称类型判定 | `novel_atlas/places_taxonomy.py` |
| 引用解析：id、派生 id、正名、歧义 | `novel_atlas/refs.py` 的 `EntityIndex` |
| 每个引用字段的范围与允许写法 | `novel_atlas/refs.py` 的 `REFERENCES`（lint 与 merge 读同一张表） |
| 合并期「旧 id → 最终 id」 | 实体在 `merge_entities` 的 `id_map`，伏笔在 `merge_foreshadows(with_map=True)` 的 `id_map`（章节按它重映射引用） |
| 批次字段清单与它的文档表 | `novel_atlas/contracts.py`（`schema.md` 的「批次输入」由它渲染） |
| 中文数字、元词汇、句式正则 | `novel_atlas/textnum.py` |
| 书目读写、书根定位、`--book` 参数 | `novel_atlas/book.py` |
| 分批划分（每批章数上限 / 字数预算）与批次文件读取 | `novel_atlas/batches.py` |
| atlas 域、切片、原子写入 | `novel_atlas/store.py` |
| 实体 / 地点 id 派生（`name` → sha1） | `novel_atlas/names.py` |
| 剧透词表（回收期视角措辞） | `novel_atlas/spoilers.py` |
| 地图与空间关系字段/枚举/范围契约 | `novel_atlas/map/contracts.py`（`schema-spatial.md` 的「契约速查」由它生成） |
| 分章输入参数清单（`chunk_params`） | `novel_atlas/chunking/write.py` 的 `CHUNK_PARAMS` |
| 章末钩子判定与钩子率（`hook` 非空且 `hook_type` 非「无」五类枚举） | `novel_atlas/hook_rules.py`（模板 `template/80-analysis.js` 的 `isHook` 同口径） |
| CLI 入口名单与参数反射 | 入口名单是 `novel_atlas/schema.py` 的 `entry_scripts()`（按目录生成，`sync_skills.py` 的分发名单同源）；参数真源是各入口的 `build_parser()`，`novel_atlas/cli_contract.py` 由它生成 `cli-contract.md` |
| 文档生成块 ↔ 渲染函数 | `scripts/sync_docs.py` 的 `BLOCKS`（`--check` 比对，`--write` 写回） |
| 各校验器规则标签 / 错误码表 | `novel_atlas/diagnostics.py` 的 `VALIDATOR_CODES`（生成 `error-codes.md`） |
| 提及文件匹配、段级坐标规范化与提及聚合 | `novel_atlas/mentions.py` |
| 提及字段表 / 首现简介批次字段表 / 检查点校验与证据包 | `novel_atlas/contracts.py` 的 `MENTION_SECTION` / `BRIEF_SECTION` / `novel_atlas/briefs/core.py` |
| 首现简介引用解析（三类域）与合并 | `novel_atlas/refs.py` 的 `EntityIndex` / `novel_atlas/merge/briefs.py` |
| 只留 atlas 不注入页面的切片 | `novel_atlas/store.py` 的 `NON_WEB_SLICES`；前端裁剪由 `cutoff.py` 与 `template/86-entitybriefs.feature.js` 对照 |
| 简介按进度三档递进（生平概要 / 完整版 profile 门槛） | `novel_atlas/cutoff.py` 的 `_brief_summaries` / `_apply_brief_desc`；前端对照 `template/86-entitybriefs.feature.js` 的 `briefProjection` / `cutBriefsForReader` / `applyBriefDesc` |
| 版本号 | 根目录 `VERSION`；其余标记由 `scripts/sync_version.py` 写入 |
| 系统派生标签（`text_safety` / `geo_status` / `has_bio`） | `template/05-entity-tags.js` 的 `ENTITY_TAG_RULES` 与 `buildEntityTagNodes`（槽位渲染；`has_bio` 读实体 `important === true`，按 `TYPE_NAME` 显示「重要人物 / 势力 / 器物 / 妖兽」牌匾） |
| 模板级静态资产（`template/entity-tag-bio.svg`）的路径解析 | `novel_atlas/export/assets.py::asset_source`（`__ASSET__:template/<name>` → `template/<name>`） |

## 5. 目录职责

| 目录 | 职责 |
|---|---|
| `scripts/` | 各入口，只做参数解析、命令分发、终端/JSON 输出 |
| `scripts/novel_atlas/` | 领域规则：`merge/`、`validate/`、`realms/`、`places/`、`map/`、`chunking/`、`review/`、`export/` |
| `template/` | 浏览器端渲染：模型（50）、表面（60）、交互（70） |
| `atlas-kit/` | 图片素材与 `manifest.json` |
| `skills/novel-atlas/` | 分发副本，由 `sync_skills.py` 生成，**勿手改** |
| `tests/` | 单元、契约、门禁（`test_design_docs.py` 管方案文档） |
| `eval/`、`output/` | gold set 与真实书产物；`output/*/atlas` 不要手改 |
