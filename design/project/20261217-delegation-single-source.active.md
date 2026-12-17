# 拆书委派规则收敛为单一真相：全文只留 analyze.md 第 3 步

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-17 |
| 所属模块 | project |
| 需求来源 | 用户质疑：「为什么你要将同一套规则写两个文档」；确认「按你说的做」 |

## 1. 原始诉求

> 为什么你要将同一套规则写两个文档

上一提交 `e2e143a` 把「滚动补位，不设波次栅栏」同时写进了 `skills/novel-atlas/SKILL.md` 的「拆书走委派」和 `skills/novel-atlas/references/analyze.md` 第 3 步「并行抽批」。用户指出这是同一套规则写两份文档。复盘发现这个重复不是这一次才有的：两份文档原本就各有一份近乎逐字的委派 bullet（「一批一个写者」「并行度 4–8」「自包含 prompt」），上一提交 `3ec7daf` 还把「两份都要写 catalog 路径」写进了测试。`SKILL.md` 自己写着「完整说明只在 `references/analyze.md` 第 3 步，这里不重复」，实际没有做到。

## 2. 目标与边界

**目标**

- 委派规则全文只在 `skills/novel-atlas/references/analyze.md` 第 3 步「并行抽批」出现一份；原先只在 `SKILL.md` 有的细节（先串行第 1 批再分发、逐批验收口径）并入该节。
- `skills/novel-atlas/SKILL.md` 的「拆书走委派」一节只保留定位说明与指向 `references/analyze.md` 第 3 步「并行抽批」的指路，不再复述任何一条规则。
- 测试改为只锁 `analyze.md` 的规则全文，并断言 `SKILL.md` 委派节只指路、不重复规则条目。

**非目标**

- 不改任何脚本、CLI、批次与 atlas 契约、页面渲染。
- 不改规则本身的含义：滚动补位、并行度 4–8、一批一个写者、自包含 prompt、单点 merge 全部保持原样。
- 不改 `README.md` 的概述性介绍（它本来就是面向读者的摘要，不是执行规则）。
- 不升 `VERSION`、不写 `CHANGELOG.md`（纯流程文档修订）。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| 两份文档各有一份委派 bullet | `SKILL.md:45-51` 七条；`analyze.md:208-213` 六条；同款条目四处：一批一个写者、自包含 prompt、并行度 4–8、滚动补位 | 规则有两份副本，措辞已经分叉（SKILL「并行槽位始终填满」vs analyze「保持并行槽位常满」；「批次队列按批次号顺序发放、每批只发一次」只在 analyze） |
| `SKILL.md` 自称不重复 | `SKILL.md:53`「完整说明只在 `references/analyze.md` 第 3 步，这里不重复」 | 声明与内容不符 |
| 测试把重复锁死 | `tests/test_catalog.py:223-230` 同时要求 `SKILL.md`「分派指令必须自包含」与 `analyze.md`「prompt 必须自包含」都含 `catalog.md`、`catalog-full.md` | 改单源必须同步改测试 |
| 只在 `SKILL.md` 有的规则在 `analyze.md` 是否已覆盖 | 「先串行第 1 批」见 `analyze.md:194` 末句；「逐批验收」见 `:212`（未写 lint 无 error 才算收）；「不搞形式主义」见 `:206`、`:215` | 并入 analyze.md 不会丢规则，只需把验收口径写全 |
| 其它引用 | `README.md:175` 是面向用户的概述；`scripts/`、其它 references 无「并行度/波次/滚动补位」引用 | 收敛范围只在 SKILL.md 与 analyze.md 两处 + 测试 |

事实与推断：行号与文本为已核实事实。推断：「agent 先读 `SKILL.md` 要能看到规则摘要」——但 `SKILL.md` 路由表本来就把 analyze 任务指向 `references/analyze.md`，拆书时该文档必读，指路足够。

## 4. 方案

1. `skills/novel-atlas/references/analyze.md` 第 3 步「并行抽批」小节补齐成为唯一全文：
   - 列表首条新增「**先串行第 1 批再分发。**」：第 1 批由父 agent 自己写并取权威目录，其余批次才分派，否则各批各起一套 id，合并期全是别名冲突（目录取法见本节上文，不重复命令）。
   - 「父 agent 只做四件事」条目里的验收口径写全：`lint_batch.py` 无 error 才算收，失败批次回派重写、不写 `batch-XX.failed.json` 之类的失败留证。
   - 其余条目（一批只有一个写者、prompt 必须自包含、并行度 4–8、滚动补位、子 agent 硬性约束、退回串行）保持不变。
2. `skills/novel-atlas/SKILL.md`「拆书走委派」一节收敛为两句：一句说明「抽取阶段默认交给子智能体，父 agent 只做分派、验收和合并」，一句指路「分派、并发、验收与退回串行的规则全文只在 `references/analyze.md` 第 3 步「并行抽批」小节，这里不重复」。删除七条重复 bullet 与末尾重复的指路句。
3. `tests/test_catalog.py`：
   - `test_delegation_prompt_documents_catalog_paths` 改为只断言 `analyze.md` 的自包含条目含 `catalog.md` 与 `catalog-full.md`，并断言 `SKILL.md` 委派节不含这些重复内容。
   - `test_delegation_dispatch_is_rolling` 改为只断言 `analyze.md` 的滚动补位条目（含「不设波次栅栏」「验收」「下一」「一批只发一次」）。
   - 新增 `test_delegation_rules_live_only_in_analyze`：断言 `analyze.md` 含六条规则关键词，`SKILL.md` 委派节指向 `references/analyze.md` 与「并行抽批」，且不含「先串行」「一批一个写者」「并行度」「自包含」「滚动补位」「逐批验收」。
4. 验证后将本方案与 `design/project/20261217-rolling-batch-dispatch.active.md` 一并处理：旧方案流程被本方案部分替代（落点从两份文档改为只留 analyze.md），旧方案转为 `.superseded.md` 并注明被本方案替代；提交一次（不 push）。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| 单一真相放哪份 | `references/analyze.md` 第 3 步 | 它本来就是第 3 步流程的全文所在地；`SKILL.md` 路由表把 analyze 任务指向它，拆书必读 | 放 `SKILL.md`、analyze.md 只留链接：analyze.md 是执行者逐条照做的地方，规则离步骤近更不易漏 |
| `SKILL.md` 留多少 | 只留定位句 + 指路句，不留 bullet | 留摘要就还会分叉（这正是本次问题） | 保留「硬红线」摘要：仍是第二份副本 |
| 只在 SKILL 有的条目 | 并入 analyze.md 对应小节，不删 | 规则一条不丢，单一真相完整 | 直接删掉：会丢「先串行第 1 批」「lint 无 error 才算收」 |
| 旧方案文档 | 旧方案转 SUPERSEDED，注明被本方案替代 | 旧方案「落点两份文档」的决策已被推翻，按 `design/TEMPLATE.md` 规则 6 处理 | 直接改旧方案内容：ACTIVE 之后不能改实质决策 |

## 5. 影响范围、风险与回滚

- 影响：`skills/novel-atlas/SKILL.md`、`skills/novel-atlas/references/analyze.md`、`tests/test_catalog.py`、本方案、`design/project/20261217-rolling-batch-dispatch.active.md`（改名 superseded）。
- 保持不变：所有脚本与 CLI、批次/atlas 契约、页面渲染、规则含义、`README.md`；两份文档在 `sync_skills.py` 中属于 `is_own` 自有文件，不参与包指纹。
- 主要风险：`SKILL.md` 变短后 agent 漏读规则 → 指路句写明「规则全文只在 `references/analyze.md` 第 3 步『并行抽批』」，且路由表仍要求读 analyze.md。本机安装副本未同步 → 验证步骤同步两个文件。
- 回滚：回滚本次提交即可，无数据迁移。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 失败复现 | 先改测试（新增 `test_delegation_rules_live_only_in_analyze`、改两个既有委派测试），不改文档跑三条委派测试 | 新增/改写的断言失败（SKILL.md 仍重复规则、缺条目） | 通过：改文档前 3 条全部 FAIL——`'分派指令必须自包含' unexpectedly found`、analyze.md 缺 `'先串行第 1 批再分发'`；改文档后 3 条 OK |
| 单元 / 契约 | `python -m unittest tests.test_catalog tests.test_design_docs tests.test_skill_vendor -q` | 委派测试与设计文档门禁通过 | 通过：52 项 OK |
| 全量测试 | `python -m unittest discover -s tests -q` | 全绿 | 通过：750 项 OK |
| 副本与版本校验 | `python scripts/sync_skills.py --check`、`python scripts/sync_version.py --check` | 0 漂移、版本一致（4.14.0） | 通过：novel-atlas 缺 0 · 旧 0 · 余 0（指纹 6383d404e999 不变）；版本标记与 VERSION 一致（4.14.0） |
| 重装验证 | 把 `SKILL.md` 与 `references/analyze.md` 同步到本机安装目录 `C:\Users\23220\DoubaoWork\skills\novel-atlas`，grep 确认规则只在 analyze.md 有一份 | 安装副本与仓库一致 | 通过：安装副本 SKILL.md 委派节只剩两句指路，`滚动补位` 等规则条目只在 references/analyze.md 命中 |

## 7. 决策记录

- 2026-12-17：用户质疑同一套规则写两个文档；回复给出「全文只留 analyze.md、SKILL.md 只指路、测试只锁 analyze.md」方案，用户回复「按你说的做」确认执行。澄清阶段无其他待拍板项（书面自审：规则含义均不变，只需搬迁与合并措辞）。
- 2026-12-17（实现偏离）：原方案写「列表首条新增『先串行第 1 批再分发』」并加粗，实施时按此落地；「父 agent 只做四件事」条目内补验收口径（`lint_batch.py` 无 error 才算收、失败回派重写、不写失败留证），未拆新条目，其余条目未动。
- 2026-12-17（结案）：验证全部通过（750 项测试、副本与版本校验、安装副本同步），本方案转 ACTIVE 并提交；旧方案 `20261217-rolling-batch-dispatch` 转为 `.superseded.md` 并注明被本方案替代。