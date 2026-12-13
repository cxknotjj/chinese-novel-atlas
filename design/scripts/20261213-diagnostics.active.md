# 用一份 Diagnostic/Report 承载所有校验器的错误与警告

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-13 |
| 所属模块 | scripts |
| 需求来源 | bug.md #66（拆分顺序第 2 步） |

## 1. 原始诉求

> #66 缺少统一诊断/错误码层，各校验器各存一套 errors/warnings。`validate.Report`、lint 的 `err/warn` 列表、`atlas_map` 的 errors/warnings、`place_levels` 的审计 dict、`realms.check` 的返回码各成一套，错误码、章节定位与汇总方式无法复用。建议新增 `novel_atlas/diagnostics.py`：`Diagnostic(level, code, message, chapter)` + `Report` + 错误码表，各校验器只负责追加。

> 用户确认的执行顺序：68+60（已完成）→ 67（已完成）→ 66 → 69 → 70 → 71 → 74 → 72 → 76 → 73 → 75。

五个校验器现在各自维护容器，形状互不兼容：

| 校验器 | 容器 | 条目形状 | 章节定位 |
|---|---|---|---|
| `validate.py` | `Report.errors/warnings` | `(规则, 文案)` 元组 | 无 |
| `lint.py` | 两个字符串列表 + `records` 列表 | 文案字符串；`{code, level, message, chapter}` | `_chapter_of()` 从文案正则截 |
| `realms.py` | `errs/warns` | `{"rule": ..., ...附加字段..., "msg": ...}` | 无 |
| `atlas_map.py` | `errors/warnings` | 文案字符串 | 无 |
| `place_levels.py` | `issues/hints/neighbors` | `{"code": 中文类型, "place", "detail"}` | 无 |

同一件事「一条诊断带等级、码、文案、章号」被写了五遍，`lint` 甚至为了复用 `EvidenceChecker` 在 `lint.py:359-364` 临时造了一个 `_LintReport` 适配器。

## 2. 目标与边界

**目标**

- 诊断条目只有一个模型：`novel_atlas/diagnostics.py` 的 `Diagnostic`。
- 只有一个容器：`Report`，各校验器只负责 `err/warn/info` 追加。
- 章号定位只有一处实现：`chapter_of(message)`，连同「坐标格式错的章号不算定位」这条例外。
- `lint` 的 `_LintReport` 适配器缩成两行委托，不再自己算章号、拼 dict。
- 错误码表 `CODES` 与一条门禁测试：lint 发出的机器码必须登记，新增码漏登记会红。
- 所有脚本的 stdout、`--json` 结构、退出码、`failures.jsonl` 条目、审计 JSON 逐字节不变。

**非目标**

- 不改任何一条规则的判定条件、文案、顺序、等级。
- 不改各校验器的错误码命名（`validate` 的「规则1/字段/枚举」、`realms` 的 `realm.id.dup`、`place_levels` 的中文码都原样保留）。
- 不合并 `validate` 的 `--json` 与 `realms check --json` 的输出结构，也不统一汇总文案格式：那属于 #69 / #72 的拆分范围。
- 不拆分 `validate()` / `audit_data()` / `audit_places()` 的函数体（#69 / #70 / #74）。
- 不手改 `skills/novel-atlas/scripts/*`（由 `sync_skills.py` 重建）。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| `validate.Report` 已经收 `code` 但直接丢弃 | `validate.py:60-70`：`err(rule, msg, code="")` 只 append `(rule, msg)` | 契约里写了「给下游失败台账用」，实际没人用；说明需要一个真正存码的地方 |
| lint 的码、等级、章号是一套独立实现 | `lint.py:49-62`：`add()` 里 append 字符串 + 拼 `records` dict，`_chapter_of()` 在 `:30-34` | 唯一有机器码与章号的地方，也是唯一被 `failures.py` 消费的地方 |
| `evidence.py` 通过 `report.err(rule, msg, code)` 写入 | `evidence.py:75-88`、`:130-158`；`lint.py:359-364` 的 `_LintReport` 把 `code or "evidence"` 当码 | 两个调用方的差别只在「没给具体码时记什么」，这层映射应留在 lint |
| realms 的条目是带附加字段的 dict | `realms.py:1142-1231`：`{"rule", "realm"/"entity", "msg"}` | 需要 Diagnostic 能挂附加字段，且渲染时保持 `rule` 在首、`msg` 在尾 |
| atlas_map / place_levels 只有展示形状 | `atlas_map.py:289-300`、`place_levels.py:240-324` | 容器可以共用，渲染各自保持原形状 |
| validate 的消费方只认 `(rule, msg)` 元组 | `validate.py:967-1010`、`build.py:289-299`、`project.py:63-68` | `Report.errors/warnings` 必须继续给出元组列表，否则四个调用方与 10+ 个测试要改 |

事实与推断：`place_levels` 的 `issues/hints/neighbors` 不是 error/warning 二元，而是三分栏；把它们硬套成 error/warning 会改变语义。推断（待验证）：把它映射成 `error/warning/info` 三级、渲染时按级别分栏，输出可以逐字节不变。

## 4. 方案

新增 `scripts/novel_atlas/diagnostics.py`：

- `Diagnostic(level, code, message, rule="", chapter=None, data={})`：`code` 是稳定标识（台账/JSON 用），`rule` 是可选的展示标签（`validate` 打印的「规则1」、`EvidenceChecker` 的「证据」），`data` 是 `realms` 的附加字段。
- `Report`：
  - 追加：`err(code, message)` / `warn(code, message)` / `info(code, message)` / `add(level, code, message, rule="", data=None)` / `extend(other)`。字面参数顺序与 `validate.Report.err(rule, msg, code="")` 兼容（第一个位置参数就是输出的规则名/码）。
  - 渲染：`pairs()`（validate 的 `(rule, msg)`）、`messages()`（lint / atlas_map 的纯文案）、`records()`（`failures.jsonl` 的 `{code, level, message, chapter}`）、`dicts()`（realms 的 `{rule, ..., msg}`）、`audit_rows()`（place_levels 的 `{code, place, detail}`）、`as_result(**extra)`（atlas_map 的 `{errors, warnings, stats}`）。
  - 兼容属性：`errors` / `warnings` 返回 `pairs()`，`build.py`、`project.py` 与既有测试不改。
- `chapter_of(message)` 与 `NO_CHAPTER_CODES = {"evidence_coord_format"}`：章号定位的唯一实现。
- `CODES`：lint 机器码 → `(等级, 一句说明)` 的表，附门禁测试。

落地改动：

1. `validate.py`：删掉本地 `Report` 类（`60-70`），`from novel_atlas.diagnostics import Report`；`from validate import Report` 继续可用，测试与 `build.py`/`project.py` 不动。其余 200 余个 `report.err(规则, 文案)` 调用点不动。
2. `lint.py`：`add/err/warn` 改为向 `Report` 追加；`_chapter_of` 与 `records` 拼装删除，`check()` 结尾 `return report.messages(...)`，`records` 参数用 `report.records()` 填充；`check_cross_batch()` 用 `Report` 收集后仍返回两个字符串列表；`_LintReport` 缩成 `err(code or "evidence", msg)` 两行委托。
3. `realms.py`：`errs/warns` 换成 `Report`，`dicts("error"/"warning")` 渲染；`check()` 的 `--json` 与终端输出不变。
4. `atlas_map.py`：`audit_data()` 与 `_audit_two_scale()` 的 `errors/warnings` 两个参数换成一个 `Report`，返回 `report.as_result(stats=stats)`；约 150 处 `errors.append(` / `warnings.append(` 机械替换为 `report.err("地图", ...)` / `report.warn("地图", ...)`。
5. `place_levels.py`：`issues/hints/neighbors` 三列表换成 `Report` 的 error/warning/info 三级，返回时用 `audit_rows()` 还原三栏。
6. 测试：新增 `tests/test_diagnostics.py`，锁住六种渲染形状、章号例外、`CODES` 与 lint/evidence 实际发出的码一致。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| `Report` 的对外形状 | `errors/warnings` 保持元组列表（属性） | `validate` 的四个调用方与 10+ 测试按元组解包；改形状等于同时改 #69 的范围 | 让所有调用方改用 `Diagnostic`：收益低、波及面反而大 |
| 单条诊断存几个标识 | `code`（机器码）+ `rule`（展示标签）两字段 | `validate` 打印「规则1」，`failures` 台账要 `evidence_ch_out_of_range`；两者同时存在（`evidence.py`），合成一个字段必然丢信息 | 只留一个 `code`：`validate` 的 `--json` 里 `"rule"` 会变成细码 |
| lint 证据问题的兜底码 | 留在 lint 的 `_LintReport` 里，`code or "evidence"` | 这是 lint 自己的台账口径，`validate` 不这么记；放进共享层会让两边互相污染 | 在 `diagnostics.py` 里写死 `evidence` 兜底 |
| `place_levels` 的三分栏 | 映射成 `error / warning / info` 三级 | 三级只有一处定义，渲染时仍分三栏；`info` 明确「不是错也不是建议」 | 让 `Report` 支持任意分类名：等于没有统一模型 |
| 错误码表范围 | 只登记 lint（含 evidence）的机器码 | 这些码跨进程消费（`failures.jsonl` → `failures.py` 聚合），最需要稳定；`validate` 的规则名与 `realms` 的 rule id 本身就是输出字段，再抄一份就是第二份真相 | 把三套码全并进一张表：名称风格无法自洽，且要同步改输出 |

## 5. 影响范围、风险与回滚

- 影响：`scripts/novel_atlas/diagnostics.py`（新增）、`scripts/{validate,lint_batch,atlas_map,place_levels,realms}.py`、`scripts/novel_atlas/lint.py`、`tests/test_diagnostics.py`（新增）；`skills/novel-atlas/scripts/*` 经 `sync_skills.py` 重建。
- 保持不变：所有文案、错误码、等级、顺序、退出码、`--json` 结构、`failures.jsonl` 条目、`place-audit.md` 与审计 JSON。
- 主要风险：
  - `records()` 的键顺序或兜底码写错 → `failures.py` 聚合与 `failures.jsonl` 漂移：用真实书 `lint_batch --all` 的 JSON 与台账 A/B 对照；
  - `realms` 的 `dicts()` 键顺序写错 → `--json` 字节变化：用真实书 `realms check --json` A/B 对照；
  - `place_levels` 的栏位映射写反 → 审计 JSON/Markdown 变：用真实书 `audit --json` 与 `--report` A/B 对照；
  - `Report.errors` 属性每次重算 → 热路径变慢：诊断条数是百级，可忽略。
- 回滚：单个提交回退；`skills/` 副本重跑 `sync_skills.py` 即恢复，无数据迁移。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 单元 / 契约 | `.\.venv\Scripts\python.exe -m pytest tests -q` | 与改动前同数量通过（599 passed / 583 subtests），新增诊断契约用例 | 通过：612 passed / 583 subtests（新增 13 条，其余 599 条未改一行） |
| 契约（新增） | `tests/test_diagnostics.py` | 六种渲染形状、章号正则与 `evidence_coord_format` 例外、`CODES` 与 lint/evidence 实际发出的码一致 | 通过：13 passed；`CODES` 的 58 个码与 AST 扫描 lint / evidence 得到的集合完全相等，等级逐条一致 |
| 真实书回归 | `git worktree` 检出 07f1720 → 两份《凡人修仙传》副本分别跑 `lint_batch --all --json`、`validate --json`、`realms check --json`、`atlas_map audit --json`、`place_levels audit --json --report`、`merge` | 归一化时间字段与书路径后逐字节一致；产物一致 | 通过：6 条命令退出码与 JSON/文本全部一致；`atlas/` 15 个文件、`review/` 2 个文件、`merge-log.json`、`meta.json`、`place-audit.md` 共 21 个产物一致 |
| 台账口径 | 构造 20 条诊断的批次（占位 id、歧义正名、枚举越界、坐标格式错等），新旧脚本各跑一次 `lint.check(records=…)` 与 `check_cross_batch` | `records` 的 code / level / message / chapter 逐字节一致 | 通过：输出文件长度 4093 字节、内容完全相同；`evidence_coord_format` 的 chapter 仍为 null |
| 分发一致性 | `sync_skills.py --prune` → `--check` → `pack_skill.py` | 新增 `na_diagnostics.py`，`--check` 零漂移 | 通过：指纹 `71ac4a33d683`，`缺 0 · 旧 0 · 余 0`；包 103 文件 2.00 MB |
| 重装验证 | 解压 zip，在副本上跑 `lint_batch --all --json` / `validate --json` / `merge` | 与仓库输出一致，无 ImportError | 通过：三条命令退出码 0，JSON/文本与仓库运行一致，19 个产物一致 |

## 7. 决策记录

- 2026-12-13：按用户确认的顺序执行，本步只做 #66 的容器与渲染收敛，不顺手拆 `validate()`（#69）、`audit_data()`（#70）、`merge_entities`（#71）、`audit_places()`（#74）。
- 2026-12-13（书面自审，未经用户逐项确认）：`Report.errors/warnings` 保持元组列表而不是 `Diagnostic` 列表——`build.py`、`project.py` 与多数测试按元组解包，改形状属于 #69 的接口变更。
- 2026-12-13（书面自审，未经用户逐项确认）：`place_levels` 用 `info` 承接「邻接参考」，而不是把三分栏塞进 error/warning 两级。
- 2026-12-13（书面自审，未经用户逐项确认）：`CODES` 只收 lint 的机器码，`validate` 规则名与 `realms` rule id 不进表。
- 2026-12-13：实现时 `lint._LintReport` 保留为两行委托，而不是删掉——「没给具体码的证据问题记 `evidence`」是 lint 的台账口径，`validate` 那边照旧打「证据」，放进共享层会让两边互相污染。
- 2026-12-13：`check_cross_batch` 的跨批问题统一记 `cross_batch` 码。此前它只产出文案、没有码；跨批结果不写 `failures.jsonl`，所以这个码不影响任何既有输出。
- 2026-12-13：`atlas_map` 的条目统一用规则名 `map`，`place_levels` 的三栏映射为 error / warning / info；两者都只渲染文案与三栏，规则名不进入输出。
- 2026-12-13：`CODES` 的门禁用 AST 扫描而不是跑规则：lint 取 `err/warn` 的第一个字面量参数，evidence 取第三个位置参数或 `code=`，新增码漏登记、旧码没删、等级写反都会红。
- 2026-12-13：真实书 `lint_batch --all` 的退出码是 0（无失败批次），台账路径不会被真实书覆盖，所以另用构造批次加了「台账口径」一行验证。
