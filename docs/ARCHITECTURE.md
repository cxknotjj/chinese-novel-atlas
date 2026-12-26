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
                       ├─ place_levels.py → atlas/places.json + place_levels.overrides.json
                       ├─ place_types.py  → atlas/places.json（回填 places[].type）
                       └─ validate.py     → 终端 + 退出码
                            ├─ anomalies.py → anomalies.json
                            ├─ audit.py     → review/
                            ├─ atlas_map.py → atlas/spatial.json
                            └─ build.py     → site/index.html  （单文件，数据+素材内联）
```

失败停在哪：`lint_batch` 与 `validate` 用退出码表示失败；`merge` 只在前置校验不过时中止；`build` 默认先跑 `validate`（`--skip-validate` 可跳过）。`atlas/` 是唯一数据目录，**不要手改**，改 `out/` 批次后重跑 `merge`。

## 2. 入口 → 模块 → 产物

入口只做参数解析与输出分发；规则都在 `novel_atlas/` 包内。`_bootstrap.py` 是导入垫片，不是入口。类别按用途分：产出数据与页面的是 **skill 主流程**，查数据与预览原文的是 **查询与预览**，只在发版和维护时用的是 **维护与发布**。

退出码约定：`0` 成功；`1` 校验有发现或需处理（`lint_batch` / `validate` / `audit` / `place_levels` / `place_types` 用）；`2` 用法错误（参数缺失或非法——`ap.error` 与 argparse 的缺必填参数都走这个）。

| 入口 | 类别 | 委托给 | 读 | 写 |
|---|---|---|---|---|
| `chunk.py` | skill 主流程 | `novel_atlas/chunking/` | 原文 | `chapters/`、`chapters-batch/`、`chunk-meta.json`、`front-matter.txt` |
| `catalog.py` | skill 主流程 | `novel_atlas/batches.py`、`merge/` | `out/batch-*.json` | 终端 / `--out` 文件 |
| `lint_batch.py` | skill 主流程 | `novel_atlas/lint.py`、`refs.py` | `out/batch-*.json` | `out/failures.jsonl`、退出码 |
| `merge.py` | skill 主流程 | `novel_atlas/merge/pipeline.py` 及其模块 | `out/batch-*.json`、`chapters/` | `atlas/*.json`、`merge-log.json` |
| `realms.py` | skill 主流程 | `novel_atlas/realms/` | `chapters/` | `realms.scan.json`、`realms.json` |
| `place_levels.py` | skill 主流程 | `novel_atlas/places/` | `atlas/` | `atlas/places.json`、`place_levels.overrides.json` |
| `place_types.py` | skill 主流程 | `novel_atlas/places/place_types.py`、`novel_atlas/places_taxonomy.py` | `atlas/`、`atlas-kit/manifest.json` | `atlas/places.json` |
| `validate.py` | skill 主流程 | `novel_atlas/validate/` | `atlas/` | 终端 / 退出码 |
| `anomalies.py` | skill 主流程 | `novel_atlas/anomaly_rules.py` | `atlas/` | `anomalies.json` |
| `audit.py` | skill 主流程 | `novel_atlas/review/` | `anomalies.json` | `review/`、`anomalies-verdicts.json` |
| `atlas_map.py` | skill 主流程 | `novel_atlas/map/` | `atlas/` | `atlas/spatial.json`、`site/index.html` |
| `map_organic.py` | skill 主流程 | `novel_atlas/map/organic.py`、`map/regen.py`、`map/political.py` | 书根 `spatial.json`、`atlas/places.json` | 书根 `spatial.json`（为子树内有节点的 L1 与所有 L2 含叶子 L2 补固定有机底形：`regions[].polygon` / `parts`；`--seed` 换种子，`regions[].islands` / `regions[].bays` 与 `--islands` / `--bays` 控制有无岛链与海湾（缺省关闭）；`--all` 一键重生成整张 2D 地图并写回 `atlas/spatial.json`、manifest 与重建页面；势力面并入下属 `regions` 区块面与子树中主图可见的成员节点核心、生成外部 L1/L2 区块与节点排斥的 180 点单环凹轮廓，`label_at` 取内部代表点；有势力成员时 L2 分支与叶子按势力超簇聚拢重排） |
| `build.py` | skill 主流程 | `novel_atlas/export/` | `atlas/`、`template/`、`atlas-kit/` | `site/index.html` |
| `export.py` | skill 主流程 | `novel_atlas/export/` | `atlas/` | `export/` |
| `slices.py` | 查询与预览 | `novel_atlas/store.py` | `atlas/` | 终端 |
| `seek.py` | 查询与预览 | `novel_atlas/book.py` | `chapters/` | 终端 |
| `preview.py` | 查询与预览 | `novel_atlas/book.py` | `chapters/` | 终端 |
| `mentions.py` | 查询与预览 | `novel_atlas/book.py` | `chapters/`、`atlas/` | `mentions.json` |
| `compare.py` | 查询与预览 | `novel_atlas/foreshadow_rules.py` | 两本 `atlas/` | 终端 / HTML |
| `project.py` | 查询与预览 | `novel_atlas/cutoff.py` | `atlas/` | 前 N 章投影副本 |
| `map_levels.py` | 查询与预览 | `novel_atlas/map_levels.py` | `atlas/` | 终端 |
| `failures.py` | 查询与预览 | —— | `out/failures.jsonl` | `out/failures.md` |
| `pack_skill.py` | 维护与发布 | —— | `skills/novel-atlas/` | zip |
| `release_check.py` | 维护与发布 | —— | `VERSION`、`skills/`、`scripts/` | 终端 / 退出码 |
| `sync_skills.py` | 维护与发布 | —— | `scripts/`、`template/`、`atlas-kit/` | `skills/novel-atlas/` |
| `sync_version.py` | 维护与发布 | —— | `VERSION`、README、`SKILL.md`、`.claude-plugin/` | 各版本标记 |
| `sync_docs.py` | 维护与发布 | 四个 `render_*markdown()` | `skills/novel-atlas/references/` | 同目录四份文档的生成块 |
| `migrate_realms.py` | 维护与发布 | —— | `realms.json` | `realms.json`（v3） |
| `accuracy.py` | 维护与发布 | `novel_atlas/store.py` | gold set、`atlas/` | 评估报告 |
| `snapshot.py` | 维护与发布 | `novel_atlas/versions.py` | `atlas/` | 快照 |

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

1. `template/50-map-model.js` —— 建模；`attrs` 里的布局类键要加进 `LAYOUT_ATTR_KEYS`，否则会被 `attrs_safe` 整体替换掉
2. `template/60-map-surface.js` —— 绘制
3. `skills/novel-atlas/references/web-contract.md` + `schema-spatial.md` —— 字段契约
4. `novel_atlas/map/audit.py` —— 数据校验（错误进 `errors` 会挡住 `atlas_map.py build`）；同 level 区块重叠由 `novel_atlas/map/overlap.py` 采样求交后给 warning，节点最终位置与固定底形 + 局部鼓包的有效边界由 `novel_atlas/map/derived.py` 复刻渲染侧节点避让/鼓包；节点不在所属区块有效边界内也由该模块判定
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
| 批次 ↔ 章号区间（每批 10 章）与批次文件读取 | `novel_atlas/batches.py` |
| atlas 域、切片、原子写入 | `novel_atlas/store.py` |
| 实体 / 地点 id 派生（`name` → sha1） | `novel_atlas/names.py` |
| 剧透词表（回收期视角措辞） | `novel_atlas/spoilers.py` |
| 地图与空间关系字段/枚举/范围契约 | `novel_atlas/map/contracts.py`（`schema-spatial.md` 的「契约速查」由它生成） |
| 分章输入参数清单（`chunk_params`） | `novel_atlas/chunking/write.py` 的 `CHUNK_PARAMS` |
| CLI 参数反射与文档块 | `novel_atlas/schema.py` 的 `build_parser()`；`novel_atlas/cli_contract.py` 生成 `cli-contract.md` |
| 文档生成块 ↔ 渲染函数 | `scripts/sync_docs.py` 的 `BLOCKS`（`--check` 比对，`--write` 写回） |
| 各校验器规则标签 / 错误码表 | `novel_atlas/diagnostics.py` 的 `VALIDATOR_CODES`（生成 `error-codes.md`） |
| 版本号 | 根目录 `VERSION`；其余标记由 `scripts/sync_version.py` 写入 |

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
