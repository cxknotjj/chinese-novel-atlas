# attrs 规则收敛为封闭词表：去别名/废弃/strict，未声明键报 error，抽取前必建规则，样例书重做清理

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-30 |
| 所属模块 | scripts |
| 需求来源 | 用户 2026-12-30：「格式按你说的来。2.报error 3.作为必做的一步。4.重做并清理。按照这个写方案并执行」 |

## 1. 原始诉求

> 我发现attr.rule里也有很多重复的键啊。这样的话，完全没有发挥attr.rule本身的价值啊
>
> 废弃的话根本就不用收进来吧。另外别名没必要啊，本来这个就是用来规范生成属性的名称的，搞别名意义不大。重点是什么时机，如何避免近义词进入attr.rule
>
> 1.格式按你说的来。 2.报error 3.作为必做的一步。 4.重做并清理。按照这个写方案并执行

现状（`output/凡人修仙传/attrs.rules.txt`，4.51.0）：475 个 `canon` 键全部来自批次里观察到的键（当时为避开存量未声明警告做的基线 dump），其中 268 个只出现 1 个批次、323 个（68%）只出现 ≤2 个批次且被 `suggest_candidates()` 标成临时键候选；别名只有 2 组、transient 11 个、drop 0。规则文件变成了「观察结果白名单」，同义键全部被固化为规范键，没有起到收敛作用。

## 2. 目标与边界

**目标**

- 规则文件只保留 `[canon]` 与 `[transient]` 两节、一行一键；删除别名（`=`）、`[drop]`、`[strict]` 语义与代码；有规则文件即视为封闭词表。
- 未声明键在 `lint_batch.py` 直接报 error（`attrs_key_undeclared` 升为 error），阻断批次/merge。
- 规则文件改为 analyze 阶段抽取前**必做**步骤（第 2.6 步，紧随第 2.5 步图鉴声明）：按本书设定一次性起草小词表，不从批次观察 dump；catalog 全量列出规范键与临时键，供子 agent 选用。
- 样例书 `output/凡人修仙传` 按新口径重做规则文件并清理 245 个旧批次里的同义键/长尾键；重跑 lint/merge/validate 验证。
- 版本 4.52.0，同步文档、skill 副本、生成块、CHANGELOG。

**非目标**

- 不兼容旧文本格式（`key = alias`、`[drop]`、`[strict]` 按未知语法报行号错误）；旧 `attrs.rules.json` 仍只报错提示迁移。
- 不改 `attrs_by_ch` 快照派生、进度投影、前端展示。
- 不改无规则文件书的行为（没有 `attrs.rules.txt` 时仍不校验、不剔除、不派生快照）。
- 不实现新键准入 CLI（新键由父 agent/人直接改规则文件，`suggest_candidates` 作为查重辅助保留）。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| 规则是观察结果 dump | 凡人 475 canon 键 = 批次里出现过的全部键（488 不同键 − 11 transient − 2 别名）；`canon unused = 0` | 同义/长尾键全部被固化成规范键 |
| 长尾键占比高 | 268 键只出现 1 批、323 键 ≤2 批；`suggest_candidates` 把 323 个 canon 键列为临时键候选 | 规则文件未做任何收敛 |
| 别名/废弃语义冗余 | 475 键只有 2 组别名；drop 为空；封闭词表下未声明键本来就会被拒/剔除 | 删 `=`、`[drop]`、`[strict]` |
| 校验太弱 | `attrs_key_undeclared` 是 warning，`strict` 默认 false，merge 保留未声明键 | 同义词写进批次没有成本，必须升 error |
| 抽取期不知道合法键 | `catalog.py::_attrs_rules_lines` 只列别名与临时键，不列 canon | 规则无法指导生成；catalog 应全量列出小词表 |
| 时机错位 | 4.40 基线是事后按存量批次 dump；analyze 流程没有建规则步骤 | 规则应是抽取输入，抽取前一次性定稿 |

## 4. 方案

### 4.1 规则文件格式 `attrs.rules.txt`（封闭词表）

```
# attrs-rules/1
[canon]
身份
修为
功法
...
[transient]
状态
处境
...
```

- 首行（第一个非空行）必须是 `# attrs-rules/1`；空行与 `#` 注释忽略。
- `[canon]`：规范键，一行一个；`[transient]`：临时键（允许写、merge 移除），一行一个；节可省略，两节都可为空。
- 非法：首行不对、内容在节外、未知节（含旧 `[drop]` / `[strict]`）、重复节、重复键（跨 canon/transient 也查）、`=` 别名写法、空键，均报 `第 N 行：…`；`load_rules` 汇总为 `attrs.rules.txt 声明有问题：` 退出。
- 解析结果 dict：`{"schema": "attrs-rules/1", "canon": [str], "transient": [str]}`。
- 旧 `attrs.rules.json` 兜底不变：没有 txt 但存在 json 时 `SystemExit` 提示迁移。

### 4.2 语义

- 有规则文件 = 封闭词表：`allowed = canon ∪ transient ∪ GENERIC_ATTR_KEYS`；`transient` 合并时移除；未声明键 lint 报 error、merge 剔除。
- `clean_attrs(attrs, rules, *, generic_keys=GENERIC_ATTR_KEYS)`：删除 transient 与不在 allowed 的键，无别名归一、无 strict 参数。
- `declared_keys(rules)` 返回 allowed 集合；`removed_keys(rules)` 返回 transient 集合；删除 `build_alias_map`、`validate_rules`、`KINDS`。
- `lint.py`：未声明键从 `warn` 改 `err`（错误码仍为 `attrs_key_undeclared`），文案说明改用已有规范键或由父 agent 在规则文件登记新键；`diagnostics.py` 等级改 `LEVEL_ERROR`。
- `catalog.py::_attrs_rules_lines`：输出规范键全量列表 + 临时键列表，不再列别名；头文案「attrs 只能写下列规范键；未声明的键 lint 报错」。

### 4.3 analyze 流程（第 2.6 步 · 属性键规则，必做）

- 位置：`references/analyze.md` 第 2.5 步图鉴声明之后、第 3 步分批抽取之前，整本只做一次。
- 做法：按本书设定（通用键 + 境界/图鉴字段/种族势力等）起草几十个规范键，一个概念只留一个名字；只收稳定、跨实体复用的属性，临时状态键进 `[transient]`；不从批次观察里 dump 键，不写同义键；写 `<书>/attrs.rules.txt`。
- 约束：子 agent 不能改规则文件；抽取时只写 catalog 列出的键；确实缺键时由父 agent/人改规则文件（先查重）后再继续。
- 同步 `batch_template.md` 第 9 条、`schema.md`、`docs/功能文档.md`。

### 4.4 样例书 凡人 重做与清理

- 新规则文件：人工/脚本整理出约 60 个规范键 + 约 10 个临时键（按语义归并：如 修为←境界/当前修为/表面修为…，所属←宗门/门派/势力/归属/隶属…，品级←品阶/等阶/等级/位阶…，持有者←主人/原主/现主/持有者…；长尾一次性键直接丢弃）。
- 批次清理：脚本按映射表重写 `out/batch-*.json` 的 `entities[].attrs`（旧键→规范键，撞键保留先出现的非空值；transient 保留；其余丢弃）；先备份到 `.tmp/old-attrs-batches/`，全部算完写临时文件再原子替换。
- 验证：`lint_batch.py --all` 0 error 且 0 条 `attrs_key_undeclared`；`merge.py` 重建 atlas；`validate.py` 通过；`catalog.py` 属性键约定列出新词表。

### 4.5 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| 格式 | 仅 `[canon]` + `[transient]`，一行一键 | 用户拍板；规则只表达「允许写什么」 | 保留别名/drop/strict |
| 未声明键 | lint error 阻断 | 用户拍板；源头杜绝同义词进入 | warning + merge 事后归一 |
| 建规则时机 | analyze 第 2.6 步必做，抽取前整本一次 | 规则是输入约束，不是结果归档 | 事后按批次 dump/补录 |
| 词表来源 | 通用键 + 本书设定，小词表 | 避免观察噪声固化 | 全量观察键 |
| 样例书 | 重做规则 + 清理旧批次 | 用户拍板；作为新口径样板 | 保留旧规则 |

## 5. 影响范围、风险与回滚

- 影响：`scripts/novel_atlas/attrs_rules.py`、`lint.py`、`diagnostics.py`、`catalog.py`、`scripts/batch_template.md`、`skills/novel-atlas/references/{analyze,schema,error-codes}.md`、`docs/功能文档.md`、`tests/test_attrs_rules.py`、`VERSION`、`CHANGELOG.md`、skill 副本；本地样例 `output/凡人修仙传/{attrs.rules.txt,out/batch-*.json,atlas/}`。
- 受影响的旧方案：`design/scripts/20261230-attrs-rules-text.active.md`（4.51.0 文本格式；其 aliases/drop/strict 设计由本方案取代，旧方案保留原样）。
- 风险：未声明键升 error 后旧批次会被拦 → 样例书已清理；无规则书不受影响。清理映射丢属性 → 仅影响本地样例数据，旧批次备份可恢复。
- 回滚：回滚提交 + `.tmp/old-attrs-batches/` 恢复批次 + `.tmp/old-attrs-rules/` 恢复旧规则。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 单元 / 契约（先红后绿） | `python -m unittest tests.test_attrs_rules`：解析（两节/注释空行/未知节/重复键/跨节重复/`=` 报错/首行）、load（文本、坏行、旧 json 报错）、clean（transient/未声明/通用键/无别名）、lint（未声明报 error）、merge 端到端、快照 | 新格式解析正确、坏行带行号、未声明键 error、merge 剔除未声明与临时键、重跑字节一致 | 通过：`tests.test_attrs_rules` 25 项全绿；全量 1183 tests OK（首次全量 1 项 `batch_template.md` 体积门禁超 91 字节，压缩第 9 条后复跑通过） |
| 全量 | `python -m unittest discover -s tests -q` | 全绿 | 通过：1183 tests OK（exit 0） |
| 样例书 | 凡人新规则 + 清理批次；`lint_batch.py --all`、`merge.py`、`validate.py`、`catalog.py --book output/凡人修仙传` | lint 0 error、0 条未声明；merge/validate 通过；catalog 列出新词表 | 通过：规范键 475→46、临时键 11、规则文本 1,684→216 chars；212 个批次变更、属性条目 5,602→5,380、丢弃 91 个长尾旧键；`lint_batch --all` 错误 0（6557 既有警告）；`merge` 重建 atlas（韩立 attrs 11 键、atlas 不同属性键 46 个）；`validate` 通过（0 错误 86 警告）；`catalog.py` 列出 46 规范键 + 11 临时键；旧批次备份 `.tmp/old-attrs-batches/` |
| 门禁 | `release_check.py`、`sync_version.py --check`、`sync_skills.py --check`、`sync_docs.py --check`、`tests.test_design_docs` | 全绿、版本 4.52.0 同步 | 通过：release_check 4.52.0、sync_version / sync_skills（指纹 f382b7c8a04c）/ sync_docs 均 OK；`bug.md` #90 随 catalog 列出全量词表关闭（行已移除） |

## 7. 决策记录

- 2026-12-30：用户确认：①格式只留 `[canon]` + `[transient]`（删 aliases/drop/strict）；②未声明键 lint 报 error；③规则文件作为 analyze 抽取前必做步骤；④凡人样例重做规则并清理旧批次。
- 2026-12-30：新键准入不新增 CLI，由父 agent/人在规则文件显式登记；`suggest_candidates()` 保留作为查重辅助。
- 2026-12-30 实现记录：`batch_template.md` 第 9 条压缩到体积门禁（14250 字节）内；样例书清理映射为一次性本地脚本 `.tmp/migrate_attrs_closed_vocab.py`（不入库）；`bug.md` #90 随 `catalog.py` 列出全量词表关闭并移除该行。
