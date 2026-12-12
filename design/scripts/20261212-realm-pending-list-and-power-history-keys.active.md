# 抽取阶段发现的体系外境界进待处理清单，并统一战力时间线的去重键

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-12 |
| 所属模块 | scripts |
| 需求来源 | bug.md #33、#37、#38；用户原话「值得注意的是在workflow后续的分批抽取环节也会修改境界」「可以排进bug.md吧」「37（1） A 37 （2）b 38 A」「按你说的来」 |

## 1. 原始诉求

> 值得注意的是在workflow后续的分批抽取环节也会修改境界，你怎么看这点
>
> 可以排进bug.md吧
>
> 37（1） A 37 （2）b 38 A
>
> 按你说的来（对「把 37、38 并进 #33 那一批，出一个方案」的批注）

复述需求：境界体系由第 2 步的扫描加 overrides 定下，但真正逐章读原文的是第 3 步的分批抽取。agent 在第 3 步看到体系里没有的境界时，现在没有任何出口：写进批次的 `realms` 会被静默丢弃；编一个 id 写进 `power_history`，要到全书合并后跑 `validate` 才报错。本次给这类境界一条出路（bug.md #37）：`power_history.realm` 可以写境界名，merge 把体系外的名字收进书目录里的一份清单，agent 复核后把结论写进清单，没有结论的不进 `atlas/`。同时做两件相关的事：#38，`realms.json` 不存在时从批次凑体系的兜底与文档约定相反，移除；#33，战力时间线在 lint、合并、校验三处的去重与排序判定不一致，统一成 `(ch, realm, stage)`。三条改的都是 merge 里「境界」这一块，所以出一份方案。

## 2. 目标与边界

**目标**

- 抽取 agent 遇到体系里没有的境界时，`power_history.realm` 直接写原文里的境界名，不用编 id；lint、merge、validate 都不因此报错。
- merge 把体系外的境界名收进书目录的 `realms.pending.json`，带章号、实体、备注和来源批次；agent 在清单里写结论；merge 重跑后清单里的人工字段不丢。
- 没有结论的名字不写进 `atlas/` 的 `power_history`；确认过的按结论生效。
- 没有结论的清单在抽取过程中也能看到（`catalog.py` 的境界段）。
- `realms.json` 不存在时不再从批次凑体系；模板与文档的说法一致。
- 同章允许有多条时间线（不同境界或不同小阶段）；同章同境界同小阶段才算重复；`validate` 规则 6 只禁止章号回退。
- 现有测试全部通过（为 #33 改口径的用例除外），新增用例覆盖清单的读写、三种结论、兜底移除与去重键。
- 版本、CHANGELOG、文档同步；重装后的 skill 能跑。

**非目标**

- 不改境界体系的定义方式：`realms.json` 仍是 merge 唯一读取的境界定义，确认为新境界的条目仍经 `realms.py synthesize` 进入它。
- 不改 `realms.overrides.json` 的格式与现有动作。
- 不让脚本判断一个名字是不是境界；清单只收集，判断由 agent 复核完成。
- 不处理 `realms.json` 自己的 `power_history`（人工时间线）里写名字的情况，那里仍只认 id。
- 不改页面、导出、疑点规则对 `power_history` 的用法。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| 批次里体系外的境界被静默丢弃 | 临时书实测：`realms.json` 有两级，批次 `realms` 多写一条，merge 输出仍是 2 级，`atlas/` 与合并日志里都没有这条 | 丢弃点在 `load_realms()`（`na_merge_realms.py:39-49`），命中不到就 `continue` |
| 编 id 写进 `power_history` 到最后才报错 | 同一临时书：`power_history` 用了体系外的 id，merge 通过并写进 `atlas/entities.json`，`validate.py:339-340` 报规则 6 错误 | merge 不校验 `realm` 是否在体系里；`lint_batch.py` 对 `realm` 没有任何检查 |
| 抽取阶段的说明没有给出路 | `batch_template.md:18,22-23`、`analyze.md:146-160`、`WORKFLOW.md:81-96` 都没提遇到体系外境界怎么办；overrides 只在第 2 步出现 | agent 只能自己猜 |
| 兜底路径产出的境界带批次自编的 id | 临时书实测：不放 `realms.json`，批次写两条带 `order` 的境界，`atlas/realms.json` 里的 id 就是批次写的值 | 与 v3「id 由脚本生成」「禁止逐批各自建立」相反（`schema.md:262-275`） |
| 模板与 catalog 的提示互相矛盾 | `batch_template.md:22` 说体系为空时「只有本批原文明确出现等级词才填 `realms`」，而填进同一处的 catalog 输出说「抽取时 `realms` 留空」 | 两句话紧挨着 |
| 模板没有定义 `realms[]` 的基本字段 | `batch_template.md` 只在 `:90` 提到可带 `desc_safe` / `desc_by_ch`；兜底依赖的 `order` 在 v3 已不是境界字段（`test_realms_auto.py:134` 断言合成结果里没有它） | 这条兜底是旧结构留下的 |
| 时间线判定四处不一致 | `lint_batch.py:166-169` 按章严格递增；`sort_history()` 按 `(ch, realm, stage)` 去重（`na_merge_entities.py:69-85`）；`apply_power_history()` 按 `(ch, realm)` 合并（`na_merge_realms.py:108-115`）；`validate.py:344-345` 按章严格递增 | bug.md #33 记录的两组实测：同章同境界不同阶段会被人工时间线压掉，同章不同境界会触发规则 6 |
| merge 往书目录写文件、从书目录读侧车文件都有先例 | 写：`merge-log.json`、`progress.json`（`na_merge_pipeline.py:251-253`）；读：`mentions.json`（`na_merge_foreshadows.py:60-71`） | 清单落书目录不引入新的做法 |
| 抽取过程中有一个只读的合并预演 | `catalog.py` 每批之前做 dry-run merge，并明确「不写 `atlas/`，不改任何批次」（`catalog.py:10-11`） | 清单可以在预演时显示，但不该由它写文件 |
| 境界 id 由名字派生 | 4.1.0 起 `realms.py` 按「正名」派生 id（`CHANGELOG.md` 4.1.0） | 清单里确认的境界不用另起 id |

事实与推断：清单里的名字会有多少、其中多少是真正的境界，没有实测数据；按「脚本只负责召回」的前提，这里只保证收得全、看得见。

## 4. 方案

### 4.1 时间线的去重与排序（#33）

- `lint_batch.py`：批内 `power_history` 的章号只要求不回退；同章同境界同小阶段重复出现才报错。
- `apply_power_history()`：人工时间线与批次条目按 `(ch, realm, stage)` 对齐，同键时人工时间线优先；结果按章号排序，同章保持原有先后。
- `validate.py` 规则 6：只禁止章号回退；同章的相邻两条不比高低，避免误报「跌境」。

### 4.2 `power_history.realm` 可以写境界名（#37 ①）

- merge 判定一个 `realm` 值的顺序：等于体系里某个 id → 就是它；等于体系里某个境界的名字 → 换成它的 id；都不是 → 记进清单。
- 记进清单的条目不写进 `atlas/` 的 `power_history`。之后的处理看清单里这个名字的结论（见 4.3）。
- `lint_batch.py` 只检查 `realm` 是非空字符串。`validate.py` 规则 6「境界不在体系中」保留：merge 之后不该再出现。

### 4.3 待处理清单 `realms.pending.json`（#37 ②）

- 位置：书目录。写：`merge.py`，每次合并重算 `seen`，不动其余字段。读：`merge.py`、`realms.py synthesize`、`realms.py review`；`catalog.py` 只读显示。
- 每个名字一条：`name`；`status`（`pending` / `realm` / `alias` / `ignore`，agent 写）；`family`、`rank`、`stages`（`status` 为 `realm` 时写）；`alias_of`（`status` 为 `alias` 时写）；`seen`（出现位置：实体、章号、备注、来源批次，merge 写）。
- 三种结论的生效方式：`realm` 由 `synthesize` 并入 `realms.json`，之后的 merge 把这个名字当作已知；`alias` 在 merge 时把相关条目改写到目标境界；`ignore` 在 merge 时丢弃相关条目。
- 清单里的条目不删除：结论留在清单里，下次重扫或重跑都不会再当成新名字。

### 4.4 移除从批次凑体系的兜底（#38）

- 删掉 `load_realms()` 的「无权威文件」分支；没有 `realms.json` 时境界体系为空，批次 `realms` 里不在体系里的条目走 4.2 的清单。
- `batch_template.md:22` 改为「体系为空时 `realms` 留空」。

### 4.5 配套

- `catalog.py` 的境界段在体系为空或有待处理名字时列出清单（只读）。
- `realms.py review` 开头报一句待处理名字的数量并指向清单。
- 文档：`batch_template.md`、`references/analyze.md`、`WORKFLOW.md`、`references/schema.md`、`SKILL.md` 的文件清单。版本升到 4.2.0。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| 体系外的境界在 `power_history.realm` 里写什么 | 写境界名，merge 对账 | 用户决定（#37 ①A） | 编 id：到 `validate` 才报错；省略：信息丢失 |
| 清单放哪 | 书目录的 `realms.pending.json`，agent 把结论直接写进去 | 用户决定（#37 ②B）；与 #34「agent 结论写书目录输入文件」同类 | 只进终端与合并日志：重跑后无处可查 |
| 确认为新境界的条目怎么生效 | 经 `realms.py synthesize` 进入 `realms.json`，merge 仍只读 `realms.json` | 用户确认（2026-12-12）。境界定义只有一个入口，`catalog`、`check`、`review` 不用改 | merge 直接读清单生效：少一步，但境界定义有两个来源，`catalog` 要额外读清单才能给出 id |
| 结论写在清单里还是写在 overrides | 写在清单里，每个名字一个 `status` | 用户确认（2026-12-12）。agent 只看一个文件；结论留在清单里，同一名字不会被重复收集 | 清单只列待办、结论写 `realms.overrides.json`：代码更省，但 agent 要在两个文件之间来回 |
| 清单里的结论有哪几种 | 是境界、是某个已有境界的别名、不是境界 | 自审，待确认。同义写法在同一本书里常见，没有别名就只能当成两个境界 | 只有「是境界」「不是境界」两种 |
| 清单条目是否删除 | 不删除，结论留在清单里 | 自审，待确认。删掉后同一名字下次合并会重新出现在清单里 | 处理完即删 |
| 人工时间线与批次条目的对齐键 | `(ch, realm, stage)` | 用户决定（#33 A） | `(ch, realm)`：会压掉同章换阶段的条目 |
| `validate` 规则 6 对同章的态度 | 允许同章，只禁止回退 | 用户决定（#33 A） | 按章严格递增：现状，会阻断 `build` |
| 批内同键重复时 lint 的级别 | 报错（收窄现有规则） | 自审，待确认。现状同章即报错，收窄到真正的重复 | 降为警告 |
| 兜底 | 移除 | 用户决定（#38 A） | 保留并写文档 |

## 5. 影响范围、风险与回滚

- 影响：`scripts/na_merge_realms.py`（清单的收集与读写、兜底移除、人工时间线的对齐键）、`scripts/na_merge_pipeline.py`（调用点）、`scripts/lint_batch.py`、`scripts/validate.py`、`scripts/catalog.py`、`scripts/realms.py`（`synthesize` 读清单、`review` 提示）、`scripts/batch_template.md`；skill 副本里的同名文件；`references/analyze.md`、`WORKFLOW.md`、`references/schema.md`、`SKILL.md`、`README.md`、两个插件清单、`CHANGELOG.md`；新增测试与若干现有测试的口径调整。
- 保持不变：`realms.json`、`realms.scan.json`、`realms.overrides.json` 的结构；境界 id 的生成；`merge` 的 `--json` 字段只增不减。
- 主要风险：
  - merge 每次重写清单时覆盖了 agent 写的字段 → 触发条件是读写逻辑写错 → 表现为结论丢失、名字重新变成待处理 → 用例覆盖「重跑不丢结论」。
  - agent 把已有境界的名字写在 `realm` 里 → 现在会自动换成 id，不再报错 → 属于放宽，符合「脚本只管召回」。
  - 清单文件被手改坏（不是合法 JSON、`status` 不认识）→ merge 报出文件名与原因，不认识的 `status` 当作待处理。
- 回滚：单次提交，`git revert`。清单文件是新增的，回滚后留着不影响旧代码。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 单元：清单与时间线 | `.venv/Scripts/python.exe -m pytest tests/test_realm_pending.py -q` | 三种结论各自生效；重跑不丢结论；体系外条目不进 `atlas/`；兜底已移除；同章多条的处理 | 通过：15 passed |
| 单元：原有合并、校验、境界测试 | `.venv/Scripts/python.exe -m pytest tests/test_merge.py tests/test_validate.py tests/test_lint_cross.py tests/test_realms_auto.py tests/test_realms_v3.py tests/test_json_contract.py -q` | 全部通过（按新口径调整的用例除外） | 通过：162 passed |
| 全量 | `.venv/Scripts/python.exe -m pytest tests -q` | 没有失败 | 通过：561 passed、583 subtests passed |
| CI 同款命令 | `.venv/Scripts/python.exe -m unittest discover -s tests -v` | OK | 通过：Ran 547 tests，OK |
| 真实书回归 | 把 `output/凡人修仙传` 复制到临时目录，用 HEAD 与改动后代码各跑一次 `merge`，对比 `atlas/` | 除预期修复外产物一致 | 通过：702 实体中仅韩立一人的 `power_history` 多一条 ch271·筑基·中期（批次原文「筑基中期」，旧键 `(ch, realm)` 被人工时间线压掉，正是 #33 修的现象）；`meta.json` 只差时间戳，`manifest.json` 随实体更新；待处理清单未生成（该书没有体系外名字）；改动后 `validate` 通过（30 警告） |
| 副本一致性 | `.venv/Scripts/python.exe scripts/sync_skills.py --check` | 一致 | 通过：1 个 skill 一致（指纹 7a679d638c0e） |
| 重装验证 | `scripts/pack_skill.py` 打包，解压到空目录，在副本上冒烟全部入口并跑清单测试 | 清单生成，提示语是新文案 | 通过：解压 97 文件、入口 `--help` 全 OK、`atlas_map info` 正常、catalog 境界段是新文案（`realm` 写名字）；副本上清单测试 15 passed |

## 7. 决策记录

- 2026-12-12：用户指出分批抽取环节也会涉及境界，要求评估。评估结论：境界体系不让批次改是对的，但抽取时才发现的境界没有出口。用户同意记进 bug.md，新增 37、38。
- 2026-12-12：用户决定 #37 取 ①A、②B，#38 取 A（bug.md「决断结果」）。
- 2026-12-12：#33 的决断为 A：去重键统一为 `(ch, realm, stage)`，validate 规则 6 允许同章、只禁止章号回退。
- 2026-12-12：用户同意把 37、38 并进 #33 这一批，出一份方案。
- 2026-12-12：grill 一轮（一个主题、两个问题）。用户确认：结论直接写在清单里，每个名字一个 `status`；确认为境界的条目经 `realms.py synthesize` 进入 `realms.json`。两个问题的另一个选项都是「清单只列待办、结论写 overrides」和「merge 直接读清单」，未选。
