# 拆书委派改为滚动补位，不设波次栅栏

> 本方案已被 `design/project/20261217-delegation-single-source.active.md` 替代：滚动补位规则本身不变，但落点由「SKILL.md 与 analyze.md 各一条」收敛为只在 `references/analyze.md` 第 3 步保留全文。

| 项 | 内容 |
|---|---|
| 状态 | SUPERSEDED |
| 创建日期 | 2026-12-17 |
| 所属模块 | project |
| 需求来源 | 用户批注：「你这个不对吧，子agent执行完了不能没事干啊，应该可以接着其他的批次执行。不然一个agent慢了，会拖累整个执行速度」 |

## 1. 原始诉求

> 你这个不对吧，子agent执行完了不能没事干啊，应该可以接着其他的批次执行。不然一个agent慢了，会拖累整个执行速度

《蛊真人》前 200 章拆书（19 个待抽批次）时，父 agent 把批次分成 5 波、每波并行 5 个，等同一波全部返回才发下一波；报告里写「每波等最慢的那个（batch-05 那波被它拖到 11 分钟）」。用户指出这是错的：子 agent 完成后应立刻接下一批，不该空等。

经查，这不是流程规定的做法：`SKILL.md` 与 `references/analyze.md` 的委派条款只写了「并行度 4–8」「一批一个写者」「逐批验收」，没写批次如何发放，父 agent 自己选了波次栅栏。产物不受影响，浪费的是墙钟时间。

## 2. 目标与边界

**目标**

- `skills/novel-atlas/SKILL.md` 的「拆书走委派」与 `skills/novel-atlas/references/analyze.md` 第 3 步的「并行抽批」各写明一条：并行槽位常满，任一子 agent 返回即验收并立刻分派下一批，不设波次栅栏，慢批次只占一个槽。
- 新增文档测试锁住这条规则。
- 保持既有委派规则不变：先串行写第 1 批再冻结目录、一批一个写者、自包含 prompt、并行度 4–8、逐批验收、父 agent 单点 merge。

**非目标**

- 不改任何脚本、CLI、批次与 atlas 契约、页面渲染。
- 不改 `bug.md` #80（并行回收识别缺口）的决策，那是另一个问题。
- 不重跑《蛊真人》200 章拆书：产物正确，只是墙钟时间。
- 不升 `VERSION`、不写 `CHANGELOG.md`（纯流程文档修订，不是发布）。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| 父 agent 按 5 波发放 19 批，每波等最慢的 | 本次拆书汇报：「19 批分 5 波跑，每波等最慢的那个（batch-05 那波被它拖到 11 分钟），墙钟时间约半小时」 | 波次栅栏把并行度从「槽位数」降成「波数 × 每波最慢批」，一个慢批拖住整波 |
| 两份文档都没写发放方式 | `skills/novel-atlas/SKILL.md:48` 只写「并行度 4–8」；`skills/novel-atlas/references/analyze.md:210` 同款「并行度 4–8」 | 是文档缺口，不是执行者违反规则 |
| 批次之间没有依赖 | 每批只读本批 `chapters/ch-XXXX.txt`，产物是独立的 `out/batch-XX.json`（`batch_template.md`） | 完成即补位不需要额外同步或等待 |
| 顺序无关 | `catalog.py --before batch-01` 冻结目录后各批共用同一份目录（`analyze.md` 第 3 步） | 发放顺序不影响产物 |

事实与推断：文档缺口是已证实事实（行号可查）；「滚动补位能缩短墙钟时间」是对调度方式的推断，本轮不重跑拆书验证，只保证规则表述唯一、可测试。

## 4. 方案

1. `skills/novel-atlas/SKILL.md`「拆书走委派」在「并行度 4–8」之后新增一条加粗条目「**滚动补位，不设波次栅栏。**」：保持并行槽位常满，哪个子 agent 先返回就立刻验收，通过后把下一个待抽批次分派出去，不要等同一波全部回来再发下一波；慢批次只占一个槽。
2. `skills/novel-atlas/references/analyze.md` 第 3 步「并行抽批」同步加同款条目，并补「批次队列按批次号顺序发放、每批只发一次」。
3. `tests/test_catalog.py` 新增 `test_delegation_dispatch_is_rolling`：在两份文档里定位含「滚动补位」的行，断言同一条目写明「不设波次栅栏」与「验收」后立即分派下一批（含「下一」）。
4. 验证后方案转 `.active.md`，提交一次（不 push）。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| 文档落点 | `SKILL.md` 与 `analyze.md` 各一条 bullet | 两份都写了并行抽批条款，只改一处会口径分叉 | 只改 analyze.md；只在 SKILL.md 一句话带过 |
| 措辞 | 加粗小标题「滚动补位，不设波次栅栏」 | 与同节既有条目的加粗小标题体例一致，测试可按短语锁定 | 重写「并行度 4–8」条目：会把原规则埋进长句 |
| 是否改脚本 | 不改 | 批次发放是执行 agent 的调度动作，脚本不参与排程 | 新增排程脚本：没有消费方，越权 |
| 版本 | 不升版本、不写 CHANGELOG | 纯流程文档修订，无运行时行为变化；与前两次同日的文档/预算修订一致 | 升 4.15.0 写 CHANGELOG |

## 5. 影响范围、风险与回滚

- 影响：`skills/novel-atlas/SKILL.md`、`skills/novel-atlas/references/analyze.md`、`tests/test_catalog.py`、本方案。
- 保持不变：所有脚本与 CLI、批次/atlas 契约、页面渲染、既有书产物；两份文档在 `sync_skills.py` 里属于 skill 自有文件（`is_own`），不参与包指纹，`--check` 仍应通过。
- 主要风险：文档措辞与测试脱节 → 由新增测试锁定同一行上的关键词；本机安装副本仍是旧文档 → 验证步骤里同步一次安装目录。
- 回滚：回滚本次提交即可，无数据迁移。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 失败复现 | 先加 `test_delegation_dispatch_is_rolling`，改文档前跑 `python -m unittest tests.test_catalog.CatalogBudgetTest.test_delegation_dispatch_is_rolling -v` | 新增用例失败（文档里还没有「滚动补位」） | 通过：改文档前 FAIL——`'不设波次栅栏' not found in '' : skills/novel-atlas/SKILL.md` |
| 单元 / 契约 | `python -m unittest tests.test_catalog tests.test_design_docs tests.test_skill_vendor -q` | 新增用例与设计文档门禁通过 | 通过：51 项 OK |
| 全量测试 | `python -m unittest discover -s tests -q` | 全绿 | 通过：749 项 OK |
| 副本与版本校验 | `python scripts/sync_skills.py --check`、`python scripts/sync_version.py --check` | 0 漂移 | 通过：novel-atlas 缺 0 · 旧 0 · 余 0（指纹 6383d404e999 不变）；版本标记与 VERSION 一致（4.14.0） |
| 重装验证 | 把 `SKILL.md` 与 `references/analyze.md` 同步到本机安装目录 `C:\Users\23220\DoubaoWork\skills\novel-atlas`，grep 新条目 | 安装副本含「滚动补位，不设波次栅栏」 | 通过：安装副本 SKILL.md:49、references/analyze.md:211 均命中新条目 |

## 7. 决策记录

- 2026-12-17：用户批注指出「一波等最慢拖慢整体」，提出滚动补位；回复「可以按你说的来」确认执行。落点选 `SKILL.md` + `analyze.md` 两处加同款 bullet，不改脚本、不升版本。澄清阶段无其他待拍板项（书面自审：发放顺序不影响产物，已由批次输入契约证实）。
- 2026-12-17（结案）：验证全部通过（749 项测试、副本与版本校验、安装副本同步），方案转 ACTIVE 并提交。