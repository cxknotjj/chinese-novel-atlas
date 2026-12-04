# Atlas 目录化重构计划

> 状态：阶段 0–5 全部完成（3.0.0）。本文只描述目标形态、迁移步骤与验收判据，不含易变数字；
> 具体条数与体积以运行时的 `atlas/manifest.json` 为准。

## 1. 目标与非目标

### 目标

1. **agent 按需读取**：查人、查关系、查章节时只加载相关域，不把整份档案塞进上下文。
2. **前端按域加载**：浏览器首屏只拿元信息与目录，点击标签再加载对应域的 JS 包装。
3. **单一权威源**：`atlas/*.json` 是唯一数据真源；`.js` 与旧 `data.json` 都是投影。
4. **跨工具共享读取层**：所有脚本通过同一个 `AtlasStore` 声明所需域，不各自拼路径。

### 非目标

- 不改数据语义：实体、关系、地点、伏笔、证据坐标的判定规则不动。
- 不按页面名拆文件：页面共享数据，按页面拆会重复存储并产生同步问题。
- 第一阶段不追求删除 `data.json`；它是兼容产物，最后才降级。

## 2. 目标目录形态

```
output/示例书/
├── atlas/
│   ├── manifest.json        # schema 版本、域清单、条数、hash
│   ├── meta.json
│   ├── chapters.json
│   ├── entities.json
│   ├── relations.json
│   ├── places.json
│   ├── concepts.json
│   ├── foreshadows.json
│   ├── realms.json
│   ├── knowledge.json
│   └── spatial.json         # spatial_relations + map_layout
├── atlas-web/               # 构建产物，可由 manifest 确定性重建
│   ├── manifest.js
│   ├── meta.js
│   ├── chapters.js
│   ├── entities.js
│   ├── relations.js
│   ├── places.js
│   ├── concepts.js
│   ├── foreshadows.js
│   ├── realms.js
│   └── spatial.js
├── out/batch-*.json         # 抽取批次，不变
├── merge-log.json
└── index.html               # 构建产物
```

`data.json` 在阶段 1–3 保留；阶段 4 降为可选产物（`build --emit-legacy-data` 才生成），阶段 5 彻底移除构建与读取能力。

## 3. 域与页面的对应关系

| 域 | 主要页面 | 其他使用方 |
| --- | --- | --- |
| `meta` | 总览、页头 | 所有脚本 |
| `chapters` | 总览、节奏 | seek、project、build |
| `entities` | 图谱、百科、境界、伏笔 | ask、export、compare |
| `relations` | 图谱、版图 | ask、export、compare |
| `places` | 地点志、地图、版图 | place_levels、atlas_map |
| `concepts` | 百科 | export |
| `foreshadows` | 伏笔台账、总览 | audit、mentions、export |
| `realms` | 境界 | merge 注入、validate |
| `knowledge` | 百科（读者认知） | build |
| `spatial` | 地图、版图 | atlas_map、validate |

页面只声明所需域；例如「地图」声明 `places + spatial + entities(org)`，不会整包加载。

## 4. 核心组件

### 4.1 `atlas/manifest.json`

```json
{
  "schema_version": 3,
  "slices": {
    "entities": {"file": "entities.json", "count": 0, "sha256": ""},
    "relations": {"file": "relations.json", "count": 0, "sha256": ""}
  },
  "written_at": ""
}
```

- merge 先写临时目录，校验全部切片可解析且 hash 匹配后再整体切换。
- `check` 子命令只靠 manifest 判断目录是否完整、是否过期。

### 4.2 `AtlasStore`

统一读取层，位于 `scripts/na_store.py`，对外接口：

```python
store = AtlasStore(book, needs=("entities", "relations"))
data = store.data          # 只有声明的域，其余键为空或缺失
store.require("places")    # 运行中发现还需要别的域
```

约束：

- 脚本不得直接拼 `atlas/entities.json` 路径。
- `needs` 写在每个脚本的入口处，便于审计“这个命令到底读了哪些域”。
- 跨域引用（关系端点、地点父级、证据坐标）由 `validate` 在全量加载时校验。

### 4.3 `scripts/slices.py`

agent 与人工查询入口，只读：

```bash
slices.py --book output/示例书 list
slices.py --book output/示例书 read entities --names "某角色" --fields id,name,first_ch
slices.py --book output/示例书 read chapters --range 1-50 --fields ch,title,hook
slices.py --book output/示例书 check
```

- 默认精简字段、默认 `--limit 20`，防止一次输出塞满上下文。
- 支持按 id / 名称 / 章范围过滤。
- 与 `AtlasStore` 共用同一套切片读取实现。

### 4.4 前端 JS 包装

`build.py --delivery link` 从 `atlas/*.json` 生成 `atlas-web/*.js`：

```js
window.ATLAS_SLICES = window.ATLAS_SLICES || {};
window.ATLAS_SLICES.entities = [...];
```

- 包装是确定性生成，不人工维护。
- 外部 `.js` 文件由浏览器原生解析，无需 `fetch()` + `JSON.parse()`，且在 `file://` 下可用。
- 只有内嵌单文件形态才需要转义 `</script>`。

## 5. 迁移步骤

### 阶段 0 · 基线冻结

- 记录当前 `data.json` 的 manifest 快照与一次全量 benchmark 结果，作为回归对照。
- 给现有脚本列一张「所需域」清单，作为后续声明式读取的输入。
- 验收：基线可复现；域清单覆盖所有读数据的脚本。

### 阶段 1 · merge 写入 atlas 目录（data.json 仍为权威）

- 新增 `scripts/na_store.py` 的写入侧：`write_atlas(book, data)`。
- `merge.py` 在写出 `data.json` 后同步写 `atlas/*.json` + manifest。
- 新增 `slices.py list/read/check`，先只从 `atlas/` 读。
- `validate.py` 加一条检查：`atlas/` 与 `data.json` 内容一致。
- 验收：重跑 merge 后 `slices.py check` 通过；现有六个流程与测试全绿。

### 阶段 2 · 读取层切换

- 把 `AtlasStore` 接到 seek、ask、compare、export、audit、mentions、place_levels、atlas_map。
- 每个脚本入口显式声明 `needs`；逐个替换直接读 `data.json` 的代码。
- `slices.py` 改用 `AtlasStore` 实现，不再自己拼路径。
- 验收：每个脚本的 `--json` 输出与阶段 0 一致；测试逐个迁移通过。

### 阶段 3 · 前端按域加载

- `build.py --delivery link` 改为从 `atlas/*.json` 生成 `atlas-web/*.js`。
- `index.html` 首屏只引 `manifest.js` + `meta.js` + `chapters.js`。
- `setView(v)` 改为异步：缺域时注入对应 `<script>`，加载完成后复用 `rebuildIndexes()` 重建索引，再渲染视图。
- 总览页的计数读 `manifest.js`，不为了显示数字加载全量数据。
- 搜索首次使用时再加载所需域并建索引。
- 验收：九个标签逐个点击均已加载正确域；首屏传输量下降；`file://` 双击可用。

### 阶段 4 · `data.json` 降级

- `atlas/` 成为唯一权威；`data.json` 改为可选构建产物，加 `--emit-legacy-data` 才写。
- `accuracy.py` 等评测脚本改为读 `atlas/`。
- 删除兼容分支与迁移期校验。
- 验收：不生成 `data.json` 时所有流程仍可跑通；文档与 CLI 帮助不再提及必读 `data.json`。

### 阶段 5 · 移除 `data.json` 构建能力与旧兼容数据

这一阶段是**不可逆清理**，必须在阶段 4 稳定运行一段时间、所有已有书目都完成迁移后执行。

- **删构建能力**：移除 `build.py --emit-legacy-data` 及 `merge.py` 里所有写 `data.json` 的分支；
  `merge.py` 只写 `atlas/*.json` + manifest。
- **删读取兼容**：删除所有 `if data.json exists` 之类的回退分支、`AtlasStore` 里的 legacy 模式；
  任何脚本遇到旧目录都明确报「请先运行 `slices.py migrate`」，不再静默降级。
- **迁移动作**：提供一次性 `slices.py migrate --book`，把旧 `data.json` 转成 `atlas/` 后删除该文件；
  迁移前自动备份到 `atlas-legacy-backup/`，并校验 manifest 与源文件一致。
- **删旧产物**：从仓库与发布包中移除 `demo/data.js` 等由全量 `data.json` 生成的产物；
  发布站只保留 `index.html` + `atlas-web/*.js`。
- **清测试与文档**：删除测试夹具里的 `data.json` 读写；`schema.md` 只保留 `schema_version: 3` 的目录契约；
  `SKILL.md` / `analyze.md` / `web-contract.md` 不再出现 `data.json` 作为必读或必产文件的说法。
- **版本**：这是破坏性变更，主版本升到 `3.0.0`，CHANGELOG 单列迁移指南与回滚说明。

验收：

- 全仓库搜索 `data.json` 只剩历史文档与迁移工具中的说明，没有任何读写代码路径。
- 全新书目从 `chunk.py` 到 `build.py` 全程不产生 `data.json`。
- 已有书目执行 `slices.py migrate` 后，全部命令与页面行为不变。
- 发布包体积下降，且不再包含全量数据副本。

## 6. 测试计划

| 测试面 | 内容 |
| --- | --- |
| 写入 | merge 生成完整 atlas、manifest hash 正确、原子切换不留半成品 |
| 读取 | AtlasStore 只加载声明的域；越域访问报错 |
| CLI | slices list/read/check 的过滤、字段裁剪、limit 生效 |
| 一致性 | 阶段 1–3 每轮 validate 对比 atlas 与 data.json |
| 前端 | 视图点击加载顺序、重复点击不重复注入、cutoff 改变后重建索引 |
| 回归 | 每阶段跑一次全量 benchmark，与阶段 0 对照 |
| 清理 | 阶段 5 后全仓库无 `data.json` 读写路径；新书全程不产生该文件 |

## 7. 风险与回滚

- **切片过期**：manifest hash + `slices.py check` 挡住；阶段 1–3 保留一致性校验。
- **跨域引用断裂**：`validate` 全量加载做跨字段检查，读取层不做隐式补全。
- **异步渲染竞态**：视图点击加加载序号，只有最后一次请求负责渲染。
- **本地 file:// 限制**：用 `<script src>` 而非 `fetch()` 规避。
- **回滚点**：阶段 1–3 的 `data.json` 都是完整兼容产物，任一阶段出问题可恢复旧脚本直接读它；
  阶段 5 不可逆，执行前依赖 `atlas-legacy-backup/` 与版本发布记录回滚。

## 8. 文档同步

- `SKILL.md`：新增 atlas 目录与 `slices.py` 说明；把「先找 data.json」改成「先找 atlas/manifest.json」。
- `references/analyze.md`：merge 后新增切片校验步骤；明确 agent 查数据只读切片。
- `references/schema.md`：新增 `schema_version: 3` 的目录契约；旧 `data.json` 标为兼容形态。
- `references/web-contract.md`：新增按域 JS 包装与点击加载契约。
- `CHANGELOG.md`：每个阶段单独记版本与验收结果。


## 9. 执行结果备注

阶段 5 保留了 `AtlasStore` 的只读迁移桥：遇到只有旧 `data.json` 的书仍能读取，
但不写回、不产出该文件。这样已分发的书目不必强制重装即可迁移到 atlas 目录。
`output/fictional/data.json` 仅作为测试夹具保留，不属于运行时数据。
