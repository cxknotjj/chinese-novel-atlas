# 实体归并：误并不加护栏，交给 merge 后复核

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2027-01-01 |
| 所属模块 | scripts |
| 需求来源 | bug.md #97 |

## 1. 原始诉求

> 不如这样，既然范围要小得多，那就干脆漏过去，让agent复核mergelog，检查有无误并。有的话就在mergeoverride里补上。你觉得怎么样。
> —— 用户原话，2027-01-01

> 可以，按这个写wip方案
> —— 用户原话，2027-01-01

> **#97 泛称/普通名词被当作人名或别名参与合并，导致人物跨 2000 章错并（高，需要人工决断：是）**
> 现象（`output/凡人修仙传`，用户 2026-12-30 截图）：1）`田飞儿`（`e_61689042`，第 257 章登场）把第 257 章「合欢宗宗主第二子」与第 2337 章「真龙族女修」并成一人……2）`血光`（`e_fa826138`）把第 269 章「巨蜘蛛所化血光」与第 1885 章起的「魔界圣祖」`血光圣祖`（`e_72ca1ec1`）、`血光圣祖化身`（`e_175b5169`）并成一人……merge-log 显示共享别名 `血光大人` 触发 `shared_alias` 合并……第 269 章原文「化为一道血光」只是动作描写，不是人名。3）`黑鳞`（`e_3f8add0c`，第 205 章登场）把 briefs-21 的「妖兽身上所生黑鳞甲片。」与第 2269 章起的大乘期角色 `黑麟`（`e_0d1c278f`，batch-227/229，first_ch=2269）并在一起……`merge_overrides.json` 白名单又按 id 合并 `e_0d1c278f` 与 `e_3f8add0c`；第 205 章原文只是「布满黑鳞甲的身躯」，最终页面显示修为大乘期、所属地蛟岛、血脉黑甲天龙蛛，跨度 2064 章。根因：`names.py::is_generic_alias` 的泛称词表/正则不全……`merge/cluster.py::alias_stage` 当作专称参与 union-find 并簇；`merge/record.py::absorb` 又把泛称别名原样吸收进最终 aliases；并簇时没有 first_ch 跨度、attrs/group/type 冲突保护……**待决断：** A. 扩充 `is_generic_alias`……B. 在 `alias_stage` 共享别名并簇前加跨度/冲突护栏……C. 仅修样例数据……建议 A+B 治本，并用 C 修复 `output/凡人修仙传` 并补回归测试。
> —— bug.md #97（节录，全文见台账）

## 2. 目标与边界

**目标**

- 别名并簇**不加护栏**：误并交给 merge 后的复核，结论写进 `merge_overrides.json`（`split`，或删掉写错的白名单对）。
- 把这步复核变成流程里明确的一步，而且成本足够低：
  - `merge-log.json` 的别名并簇条目带上两侧的 `type` 和 `first_ch`，复核时不用翻批次；
  - merge 跑完在终端报别名并簇条数并指向 merge-log；
  - `analyze.md` 写明这步复核看什么、怎么判、怎么改。
- 修正凡人现有的两处数据：批次把角色写错了名字、首现章和首现简介（见第 3 节）。

**非目标**

- 不改 `alias_stage` 的判定，不扩泛称词表。词表还差的「妖异男子」留给复核。
- 不处理别名冲突（凡人 87 条潜在漏并）：那是召回问题，另一件事。
- 不动 `same_id_merges` / `same_as_merges` 的日志条目：同显式 id 是目录 id 的沿用，不是复核对象。
- 凡人书里既有的 80 条 `mentions-NN.json` lint error（「只命中泛称，不能标成 match=alias」）不在本次范围；它们会挡住重跑 merge。
- 不在书目录上重跑凡人的 merge：重跑由用户自己挑时间。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| 台账的三层根因里，两层已经做掉 | `is_generic_alias` 对台账点名的 9 个泛称现在返回 True 的有 7 个（只漏「妖异男子」「血光大人」）；`same_as` 在 `identity_stage` 有完整处理（`cluster.py:220-279`）；用户 2027-01-01 的 merge-log 里已没有田飞儿 / 田不缺的别名合并 | 剩下的是个别缺口和个别数据，不是结构问题 |
| 「共用别名」这一支有两道闸，不是零道 | `UnionFind.union`（`cluster.py:89-104`）：`split` 黑名单、同批共现。「别名恰是对方正名」那一支另有证据检查（`_canonical_evidence`） | 我最初说「没有任何检查」不对；没有的只是类型、跨度这两类 |
| 没被识别成泛称的别名照样并 | 最小数据直接调 `build_pool` → `identity_stage` → `alias_stage`：共用「血光大人」、两批相隔 1600 章 → 并（`shared_alias`）；同批 → 不并；别名是对方正名且对方有独立记载 → 不并 | 用户自己的 merge-log 里就是这条：`{'alias': '血光大人', 'merged_name': '血光', 'target_name': '血光圣祖', 'reason': 'shared_alias'}` |
| 「血光大人」过不了泛称判定是设计 | `analyze.md`：「两字以上名字 / 尊号 + 称谓（如清虚大人）仍按专称处理」 | 保真尊号的代价；不是漏写 |
| 自动并簇每本书只有个位数 | 别名并簇条数：凡人 42（`shared_alias` 9 / `whitelist` 33）、蛊真人 17（4 / 13）、遮天 2（0 / 2） | 复核成本很低 |
| 类型和跨度是弱信号 | 蛊真人的正确白名单合并里：方正（第 2 章）↔ 古月方正（第 1939 章）、梅花婆婆（961）↔ 李梅花（338）、挽澜 creature ↔ 挽澜仙蛊 item | 改名、换形态的同一个角色；按这两样加护栏会误伤 |
| 真实案例连类型护栏都拦不住 | atlas 里 `e_fa826138`「血光」和 `e_3f8add0c`「黑鳞」的 `type` 都是 `character`（抽取时被当成了人物） | 两起误并两边类型相同，类型护栏对它们无效 |
| 复核的载体不够用 | 改前 merge-log 一条别名并簇只有 `alias / merged_id / merged_name / target_id / target_name / reason`；merge 收尾的终端输出没有别名并簇这一行 | 判断「隔了一千多章」得去翻批次；不报条数就容易跳过 |
| 文档里只有排查、没有步骤 | `analyze.md` 的排查表里有一行「两个角色被并成一条」，没有 merge 后主动复核的步骤 | 靠自觉 |
| **两例并得都对，错在批次记录** | batch-197：名「血光」、`first_ch` 269、`attrs`「身份：圣族圣祖」、别名「血光大人 / 血袍少年」；batch-228/230/231：名「黑鳞」、`first_ch` 205、修为大乘期、别名含「黑麟」，而 batch-227/229 写的是「黑麟」、2269。`briefs-21` / `briefs-27` 还留着 205 / 269 章的孤儿检查点（「妖兽身上所生黑鳞甲片」「巨蜘蛛所化血光」），对应的 batch-21 / batch-27 记录已不在 | 两条记录是同一个角色：并簇没错，错的是批次里的名字、首现章和首现简介（台账 C 的后半句）。我最初写的「split + 删白名单」会把一个人拆成两条，是错的 |
| 批次里还按正名引用 | 这几个批次在关系端点（`t`）、`chapters[].new_entities`、`battles` 的 `b` 里写的是旧正名「血光」「黑鳞」；旧 id 只出现在两个孤儿检查点里 | 只改实体记录会让 lint 报「端点 / new_entities / battles 引用了本批不存在的实体」，引用要一并改 |
| 重跑被既有的 lint error 挡住 | `merge.py --book output/凡人修仙传` 在合并前复查被拒：26 个 `mentions-NN.json` 共 80 条「只命中泛称，不能标成 match=alias」。用当天动手之前的代码（`5665e96`）跑同一个 lint 结果相同 | 书里既有的，不是本次改动引入；重跑要么先修 mentions，要么带 `--allow-lint-errors` |

探针：`C:/Users/23220/AppData/Local/Temp/zcode_bug97_alias_probe.py`（四组最小数据）、`zcode_bug97_review_load.py`（三本书的复核量与可疑条）、`zcode_bug97_fix_batches.py`（批次记录修正）。

## 4. 方案

1. `merge/cluster.py::merge_entry`：加 `merged_type` / `merged_first_ch` / `target_type` / `target_first_ch`，取池记录的 `type` 与 `first_ch`。
2. `merge.py` 收尾：有别名并簇时打印「别名并簇 N 条（按 `reason` 计数）」和一行复核提示。`--json` 外壳不变。
3. `references/analyze.md`：在「merge 后书级 `important` 复核」之后加一段「merge 后复核别名并簇（建议长书执行）」：看 `merge-log.json` 的 `alias_merges`（终端报条数），自动并的（`shared_alias` / `alias_bucket_evidence`）逐条看，白名单的（`whitelist`）抽查；两侧 `type` / `first_ch` 差得远的、别名像普通名词或动作描写的，用 `seek.py` 回原文确认；确属误并写 `split`，白名单写错的删掉那一对，改完重跑 merge。
4. 凡人数据（只改输入文件，不动 `merge_overrides.json`）：
   - `batch-197.json`：「血光」那条改名「血光圣祖」、`first_ch` 1885，「血光」进 `aliases`；同批里按正名引用它的关系端点、`new_entities`、`battles` 一并改名；`briefs-27.json` 删掉 `e_fa826138` 的孤儿检查点。
   - `batch-228/230/231.json`：「黑鳞」改名「黑麟」、`first_ch` 2269，别名里去掉与新正名相同的「黑麟」；同批里的关系端点、`new_entities` 一并改名；`briefs-21.json` 删掉 `e_3f8add0c` 的孤儿检查点。
   - 改动是文本级替换，保留文件原有的 CRLF 与排版；原件备份在 `C:/Users/23220/AppData/Local/Temp/zcode_bug97_backup/out/`。
   - 验证在书的临时副本上跑 merge，书目录的 `atlas/` 不动。
5. 测试：别名并簇条目带四个新字段；终端输出有那一行。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| 误并怎么防 | **不加护栏，merge 后复核 + overrides**（用户 2027-01-01 决定） | 护栏只拦得住写得出来的几种，真实案例两边同为 `character`；类型和跨度会误伤改名、换形态的角色；两条路剩下的都得靠复核兜底，而复核量只有个位数 | 在 `shared_alias` 这一支加类型 / 跨度护栏（A+B 治本） |
| 复核的载体 | 现有的 `merge-log.json`，只补字段和终端提示 | agent 本来就被要求读 merge-log 回查；不新增命令 | 新增一个 `merge.py --review` 之类的命令 |
| 日志新字段的范围 | 只加在 `alias_merges` | 同显式 id 的条目是目录 id 沿用，不是复核对象，加了只撑大日志 | 所有并簇条目都加 |
| 凡人的数据怎么修 | **我改批次记录，在书的临时副本上验证**（用户 2027-01-01 第 2 轮拍板） | 并簇没错，错在批次里的名字 / 首现章 / 首现简介；副本验证不动用户的 atlas 与 overrides，重跑由用户自己挑时间 | 第 1 轮的决定（`split` + 删白名单对）已撤回——会把同一个角色拆成两条；「数据你自己处理」「数据先不动」 |
| 重跑凡人的 merge | 用户自己跑（随上一行） | 书里 80 条既有的 mentions lint error 会挡住重跑，要不要带 `--allow-lint-errors` 由用户定 | 我在书目录上带 `--allow-lint-errors` 重跑并重写 atlas |
| 版本与 CHANGELOG | 升到 4.64.0、写 CHANGELOG（用户 2027-01-01 拍板） | 新增日志字段、终端一行和文档里的一个流程步骤，属于用户可感知的变化；AGENTS.md 要求同步版本与文档 | 当小修处理，只用 commit 记录 |

## 5. 影响范围、风险与回滚

- 影响：`merge-log.json` 的 `alias_merges` 条目多四个字段（只增不改，读它的地方按键取值）；merge 终端多一到两行；`analyze.md` 多一段；凡人的 6 个输入文件（4 个批次 + 2 个 briefs）；`skills/novel-atlas/` 里的副本随之同步。
- 保持不变：并簇判定、泛称词表、`same_as`、`--json` 外壳、`merge_overrides.json` 的格式与内容、`same_id_merges` / `same_as_merges` 条目、凡人书目录的 `atlas/` 与 `merge-log.json`。
- 主要风险：
  1. 凡人的修正要等用户重跑 merge 才反映到 atlas；重跑目前被 80 条既有的 mentions lint error 挡住。
  2. `merge_overrides.json` 白名单里 `["e_0d1c278f","e_3f8add0c"]` 那一对不再起作用（`e_3f8add0c` 已不存在），留给用户删除。
  3. 这条路是「每本书复核一次」：没被发现的误并每次重跑都会重现，直到写 `split`。护栏同样有这个残余，不是本方案多出来的。
- 回滚：代码 revert 提交；数据用备份目录里的 6 个原件覆盖回去。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 单元 / 契约 | 跑一次含 `alias_bucket_evidence` 并簇的最小 merge，看 `log["alias_merges"][0]` | 条目带两侧 `type` 与 `first_ch`，值与批次记录一致 | 通过（`tests/test_merge.py::test_name_and_alias_cluster_into_one_record`，先红：`KeyError: 'merged_type'`） |
| 命令行 | 两批（第 1 章 / 第 11 章）共用专称别名的最小书跑 `merge.py` | 终端有「别名并簇 1 条」与指向 `alias_merges` 的提示；日志条目带四个字段 | 通过（`tests/test_merge_io_contract.py::AliasMergeReviewHintTest`，先红） |
| 回归 | `tests/test_merge*.py`、`test_important_review.py`、`test_json_contract.py`、`test_round2_fixes.py` | 全绿 | 通过 |
| 数据 · lint | 改过的 4 个批次 + 2 个 briefs 各跑 `lint_batch.py --batch`；全书 `--all` | 六个文件 0 error；全书 error 数不增 | 通过：六个文件退出码 0、0 error；全书 546 个批次、error 数与改前相同（都是既有的 mentions 那批）。第一次落盘只改了实体记录，lint 报出按正名引用的 9 处（关系端点 / `new_entities` / `battles`），补改后归零 |
| 数据 · 合并 | 凡人的临时副本跑 `merge.py --allow-lint-errors`，与改前的 merge-log、atlas 对比 | 两条各自合成一条，正名与首现章正确，没有新增并簇 | 通过：血光圣祖 `e_72ca1ec1`、1885 章、修为大乘，别名含「血光」；黑麟 `e_0d1c278f`、2269 章、修为大乘期；不再有叫「血光」「黑鳞」的独立实体；聚合简介里两句假出身为 0 条；别名并簇少 3 条（`血光大人` 的 `shared_alias` 与黑鳞那一对的两条 `whitelist`），同 id 合并多 2 条，其余统计不变 |
| 门禁 | `.venv/Scripts/python.exe -m unittest discover -s tests -v`；`python scripts/sync_skills.py --check`；`python scripts/sync_version.py --check`；`python scripts/release_check.py`；样例 `validate.py` / `build.py` | 全绿 | 通过：1290 个测试 OK；skill 副本与文档生成块一致；版本标记一致（4.64.0）；发布前检查通过；validate 通过（警告 2 条为既有）；build 通过 |

## 7. 决策记录

- 2027-01-01：用户决定**不加护栏**，误并交给 merge 后复核，结论写 `merge_overrides.json`——「既然范围要小得多，那就干脆漏过去」。否掉的 A+B：护栏拦不住真实案例（两边同为 `character`），类型 / 跨度还会误伤；两条路剩下的都要靠复核。
- 2027-01-01：我之前把护栏说成「写一次、自动生效」、把「漏看会一直在」算成复核方案独有的代价，用户指出这是歪的——护栏漏掉的那部分同样要复核、同样一直在。已更正（第 3 节）。
- 2027-01-01：用户同意按此建 WIP（「可以，按这个写wip方案」）。
- 2027-01-01 第 1 轮（主题：数据与收尾），三项都选了建议：
  - 假实体：**只拆开，不删**。否掉的「连假实体一起删」：要改 4 个批次文件和 2 个 briefs 文件并核对引用，另开一条。
  - 重跑凡人的 merge：**我来跑**。否掉的「只改 overrides」：验证做不到 atlas 和 merge-log。
  - 版本：**升到 4.64.0、写 CHANGELOG**。否掉的「不升」：这不是单纯的 bug 修复。
- 2027-01-01 编码中的偏离（数据部分）：
  - 我按第 1 轮的决定改了 `merge_overrides.json`（加 `split`、删白名单对），重跑被书里既有的 80 条 mentions lint error 拒绝，atlas 与 merge-log 未被改写。
  - 在临时副本上带 `--allow-lint-errors` 预览：血光那一半符合预期；**黑鳞那一半把同一个角色拆成了两条**（「黑鳞」205 章带大乘期、「黑麟」2269 章带大乘）。
  - 回查批次记录（第 3 节）：两例都是同一个角色被写错了名字 / 首现章 / 首现简介，并簇本身没错。我在方案里写的「白名单写错了」「假实体」都是从 `reason: whitelist` 推的，没核对批次，推错了。
  - 已把 `merge_overrides.json` 逐字节还原。
- 2027-01-01 第 2 轮（主题：数据怎么修）：用户选**我改批次记录，在书的临时副本上验证**。否掉的「在书目录上重跑」要带 `--allow-lint-errors` 绕过 80 条既有的 mentions error 并重写 atlas；否掉的「数据你自己处理 / 先不动」。重跑由用户自己挑时间。
- 2027-01-01：测试结果回写（第 6 节），方案转 ACTIVE。
