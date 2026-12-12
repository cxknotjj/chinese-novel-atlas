# 统一 merge 的输入输出契约，并让重复合并字节级幂等

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-12 |
| 所属模块 | project |
| 需求来源 | bug.md #32、#34、#36、#35；用户决断「内容哈希」「对照表写 SKILL.md，WORKFLOW.md 留一份」「place_levels.overrides.json，人工大过脚本」 |

## 1. 原始诉求

> 接下来你打算修 bug.md 中的那个问题，结合关联问题来看
>
> 对照表放哪份文档 你要对照表干啥
> 参考其他的示例，写成 place_levels.overrides.json 这个格式。人工大过脚本。
> 内容哈希

复述需求：bug.md 剩下的条目里，32（merge 非字节幂等）、34（atlas 被下轮 merge 覆盖）、35（缺少人工结论的持久化位置）、36（merge 输入面与接口描述过期）互相关联，是同一个「merge 的输入输出契约」主题，按用户要求合并成一批修。决断已经做完：#32 用内容哈希代替三个每次都变的时间戳；#34 把 atlas 定为最终产物、文档补「数据错了改哪里」对照表，地点层级审计的结论落一份新的书目录输入文件；#35 按原决断关闭；#36 修过期的 docstring 与 `--out` 描述。

## 2. 目标与边界

**目标**

- 同一套输入连续跑两次 `merge`，`atlas/` 全部切片、`manifest.json`、`merge-log.json`、`progress.json` 逐字节一致。
- 地点层级审计的结论写在书目录 `place_levels.overrides.json`，不再只写 atlas/；重跑 merge 后这些结论仍在。人工条目优先于脚本推导。
- `SKILL.md` 有「数据错了改哪里」对照表，`WORKFLOW.md` 留一份；文档不再称 `atlas/` 为「唯一事实源」。
- `merge_book()` 的 docstring、`--out` 的真实作用、完整输入面在文档和接口上一致。
- 现有测试全部通过，新增用例覆盖幂等、overrides 的读写与优先级；skill 副本同步、重装可用。

**非目标**

- 不改 atlas 的切片结构、schema、字段语义；不改 `validate.py` 规则。
- 不改 `realms.overrides.json` / `merge_overrides.json` 的格式与现有动作。
- 不实现「推导条目随批次变化自动失效」：agent 在阶段 7 给结论（`analyze.md:288`），紧接着就 merge，期间没有别人改批次；事后重做阶段 3 属于新一轮分析，任何结论都要重新审。
- 不建统一的后处理层（#35 已决关闭）。
- 不改页面、导出、问答对 atlas 的读取方式。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| 内容没变，重复 merge 仍改三个文件 | bug.md #32 实测：`analyzed_at`（`na_merge_pipeline.py:239`）、`generated_at`（`na_merge_entities.py:411`）、`progress.json` 的 `at`（`na_merge_pipeline.py:35,48`）每次取 `now()`；`manifest.json` 的 meta 切片 sha 随之变 | 非幂等只来自时间戳，不是数据本身不稳定 |
| 手改 atlas 被下轮 merge 抹掉 | #34 实测：`write_atlas()`（`na_store.py:75-100`）整目录替换、不读旧 atlas；`place_levels write` 写进 atlas 的 `level` 再 merge 就丢 | atlas 是派生物，「唯一事实源」的说法错误 |
| 文档自相矛盾 | `README.md:223,259`、`WORKFLOW.md:16,36`、`schema.md:41` 称 atlas「唯一事实源／唯一数据源」；`analyze.md:288` 又叫改批次 JSON | 需要一个统一的「改哪里」索引 |
| 人工结论的持久化位置分散 | #35：`merge_overrides.json`、`realms.overrides.json`、书目录 `spatial.json`、批次、`meta.json` 各管一处 | #35 按决断关闭，由对照表 + 地点 overrides 文件覆盖 |
| `merge_book()` 接口描述过期 | `na_merge_pipeline.py:1,70` 写「schema v2.0 / 写出 data.json」；实际只写 atlas，`out` 只影响 `merge-log.json` 的父目录（`:275-280`） | 文档与接口误导调用方 |
| 输入面不止三件 | #36：`chunk-meta.json` / `spatial.json` / `mentions.json` / `front-matter.txt` / `chapters/` / 源文件 / `meta.json` 都会改变输出 | 「同样输入」的边界必须写清 |
| 已有 overrides 是成熟范式 | `realms.overrides.json` 用 `schema` + 条目数组，`merge_overrides.json` 用分组数组，merge 每次读入 | 新文件沿用同类格式，不另造机制 |
| agent 给结论的时点在 merge 之后 | `WORKFLOW.md:165-176` 阶段 7 在阶段 4 merge 之后；`analyze.md:288` 要求改批次后按 `merge → place_levels write → audit → validate` 重跑 | 不存在「结论写好后批次又变」的过期问题 |

事实与推断：内容哈希的具体取值还没实测，按「稳定且能反映内容变化」设计；是否所有下游都接受非时间格式的时间戳字段，要看 `validate.py`、`anomalies.py`、`build.py` 与页面的实际用法，编码前逐一核对。

## 4. 方案

### 4.1 内容哈希替代时间戳（#32）

- 在 `na_merge_pipeline.py` 增加一个基于**最终 data 内容**的稳定哈希（对参与输出的字段做规范化 JSON 后取 SHA256），作为 `meta.analyzed_at` 的值；格式沿用现有字符串字段，但语义改为内容指纹，不再是「最后一次合并时间」。
- `merge-log.json` 的 `generated_at`、`progress.json` 已完成批次的 `at` 同样取这个哈希或各自输入的稳定哈希，保证同输入同值。
- `anomalies.py` 从 `meta.analyzed_at` 取 `generated_at`（`na_anomaly_rules.py:521`）的行为不变，只是值变成哈希。
- 需要人工时间的场合由 `merge-log.json` 新增独立字段承载（若确有必要），不改 `analyzed_at` 的既有字段名。

### 4.2 地点层级 overrides（#34）

- 新文件：书目录 `place_levels.overrides.json`，格式仿 `realms.overrides.json`：稳定的 `schema` 标识 + 按地点 id 的结论条目（字段：`level` / `branch` / `parent` / 可选备注）。
- `place_levels.py write`：仍只写 atlas，推导结果不进 overrides（理由见关键决策）；该文件完全由 agent 维护，只放人工结论。
- merge：读回该文件，在 `merge_places()` 之后把结论套到 places 上（人工盖过批次值），其余流程不变。条目标 `source: "derived"` 时让位给同 id 的 `manual` 条目，不写 source 的按人工处理。
- `analyze.md` 第 7 步与 `WORKFLOW.md` 阶段 7 改为「结论写 `place_levels.overrides.json`」，不再要求改批次。

### 4.3 文档对照表与接口（#34、#36）

- `SKILL.md` 正文加一张「数据错了改哪里」表：实体归并→`merge_overrides.json`；境界→`realms.overrides.json`；地点层级→`place_levels.overrides.json`；地图布局→书目录 `spatial.json`；抽取内容→`out/batch-XX.json`；书身份→`meta.json`。强调不要手改 `atlas/`。
- `WORKFLOW.md` 留同一张表；`README.md:223,259`、`WORKFLOW.md:16,36`、`schema.md:41` 的「唯一事实源／唯一数据源」改为「最终产物，由 merge 生成、不要手改」。
- `merge_book()` docstring 改为描述 atlas 输出；补上完整输入面清单；`--out` 的实际作用按代码写清。
- #35 按决断关闭，从 bug.md 移除。

### 4.4 编码前的实现偏离：内容哈希波及的字段

用户定「内容哈希」后核对下游，发现三处不能原样照做，先写回方案再编码：

- `schema.md:127` 把 `analyzed_at` 标成 ISO 8601 UTC，`na_export_html.py:156` / `na_export_markdown.py:33` 直接把它印在页脚。值改成哈希后这两个展示位要改文案（如「内容哈希 …」），schema 的字段说明同步改。
- `na_anomaly_rules.py:521` 把 `analyzed_at` 当 `generated_at` 默认值，`audit.py:213` 另有自己的 `_now()`。前者跟着变哈希、不改逻辑；后者与 merge 无关，不动。
- `meta.elapsed_sec` 由 CLI `--elapsed` 传入（默认 0），`merge_book(..., elapsed=)` 原样写入。它不随内容变化，但两次调用若传不同值会破坏字节幂等；方案约定幂等前提是同一组参数，默认调用不受影响，不加额外字段。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| 幂等的时间戳实现 | 内容哈希（用户决断） | 简单、同输入必然同值 | 输入未变就不重写：需比对输入，复杂；保留 now()：继续非幂等 |
| `analyzed_at` 的 schema 与展示 | 字段保留，说明与页脚文案改为「内容哈希」 | 幂等要求值不能再是时间，改字段名会波及 validate 的必需字段清单 | 新加一个时间字段另存：多一个不稳定来源，与幂等目标冲突 |
| 推导结果是否写 overrides | 不写；`place_levels write` 只写 atlas，`overrides` 只放人工结论 | agent 若改一条 derived 条目而漏改 source，下次 write 会当过期清掉，静默丢结论；只放人工条目规则最简单 | 推导也写入并标 source=derived：需要额外的版本/指纹判断，解决自身引入的问题 |
| 对照表放哪 | `SKILL.md` 主，`WORKFLOW.md` 留一份（用户决断） | skill 用户与仓库开发者各看各的入口 | 只放 `schema.md`：拆书用户看不到 |
| 新文件名与优先级 | `place_levels.overrides.json`，人工大过脚本（用户决断） | 与已有 overrides 同类；agent 判断优先级最高 | 复用批次文件：地点审计在 merge 之后，改批次要多一轮；脚本盖人工：会抹掉判断 |
| 推导条目过期 | 不处理（用户纠正） | agent 在阶段 7 给结论后紧接着 merge，无过期场景 | 记批次摘要自动失效：解决不存在的问题 |
| 后处理层 | 不做（#35 已决） | 分散的规范化各司其职，统一层范围大 | 新建 normalize.py |

## 5. 影响范围、风险与回滚

- 影响：`scripts/na_merge_pipeline.py`、`na_merge_entities.py`、`na_store.py`（如需）、`place_levels.py`、`na_merge_places.py`、`merge.py`；`skills/novel-atlas/SKILL.md`、`references/analyze.md`、`references/schema.md`、`README.md`、`README_EN.md`、`WORKFLOW.md`、`CHANGELOG.md`；两个插件清单版本；skill 副本同步；新增测试与 bug.md、方案文档。
- 保持不变：atlas 切片结构与 schema；境界与实体 overrides 格式；validate 规则；页面与导出对 atlas 的用法。
- 主要风险：
  - 内容哈希被下游当成时间戳解析 → 触发条件是 `build.py`/页面按 ISO 时间格式解析 `analyzed_at`；编码前逐一核对用法，必要时保留一个独立的时间字段。
  - 人工条目被脚本推导覆盖 → 触发条件是 overrides 与 write 同时写同一地点；用已有「已有值不覆盖」逻辑 + 用例保证。
  - 老书没有 overrides 文件 → 读不到时按空处理，行为与现在一致。
- 回滚：单次提交，`git revert`；新增的 overrides 文件无则不影响旧代码。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 单元：幂等 | `.venv/Scripts/python.exe -m pytest tests/test_merge_io_contract.py -q` | 两次 merge 字节一致、内容哈希为 16 位 hex | 通过：5 passed（含地点 overrides 用例） |
| 单元：地点 overrides | 同上：人工盖 derived、无 source 按人工、merge 读回生效、write 不碰人工文件 | 人工优先、重跑不丢 | 通过 |
| 单元：原有回归 | `.venv/Scripts/python.exe -m pytest tests -q` | 全部通过 | 通过：566 passed、583 subtests passed |
| 全量 / CI | 全量同上行；`.venv/Scripts/python.exe -m unittest discover -s tests` | 通过 / OK | 通过：Ran 552 tests，OK |
| 真实书回归 | 凡人修仙传临时副本连续 merge 两次，对 atlas 全切片 + merge-log + progress 取 SHA256 | 两次逐字节一致 | 通过：17 个文件哈希全部一致 |
| 副本与重装 | `sync_skills.py --check`；打包解压 102 项、入口冒烟、跑 merge + place_levels write + validate | 一致、可用 | 通过：指纹 cbd63f725146；merge/place_levels/validate/build 入口 OK；validate 通过·30 警告；该书地点层级齐全、无推导项，未生成 overrides（符合预期） |

## 7. 决策记录

- 2026-12-12：用户要求结合关联问题选下一个要修的；分析后选 32/34/36 一组（35 已决关闭），依据是关联紧密且决断完整。
- 2026-12-12：用户决断对照表放 `SKILL.md`，`WORKFLOW.md` 留一份；理由是 skill 用户与仓库开发者各看各的入口。
- 2026-12-12：用户决断新文件 `place_levels.overrides.json` 仿已有 overrides 格式，人工条目优先于脚本推导。
- 2026-12-12：用户指出「批次后来改了、推导条目过期」不成立——agent 在 workflow 阶段 7（merge 之后）给结论，紧接着 merge；该决策点从方案中删除。
- 2026-12-12：用户决断 #32 用内容哈希代替三个时间戳。
