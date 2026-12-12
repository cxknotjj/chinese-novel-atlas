# 建立方案目录约定与仓库内的 grill 技能

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-12 |
| 所属模块 | project |
| 需求来源 | 用户原话：AGENTS.md 要求的 grill 和方案文档在仓库里没有约定 |

## 1. 原始诉求

> 没有就装啊，grill技能装那个比较好，spec-kit可以吗？或者更轻的，文档方案目录可以创建，但是先告诉我可以怎么建
>
> 你可以参考talebook这个项目，他的vibecoding做的就很好，我的agents.md也是抄的他的
>
> 用b吧
>
> 用grill：本地轻量技能

背景：工作区的 AGENTS.md 新增了一段「开发流程与内部方案」（从 talebook 抄来），要求重要改动先复述需求、用 grill 逐项澄清、编码前建 WIP 方案、按方案编码、测试后转 ACTIVE。但仓库里既没有 grill 技能，也没有方案目录和写法约定，这段流程无法执行。第 1 批修复（bug.md #23 → #24）因此被用户打断，要求先补上配套。

## 2. 目标与边界

**目标**

- 仓库里有方案目录的约定：放在哪、怎么命名、有哪些状态、必须写哪些章节，由模板和门禁测试共同固化。
- 带 `.wip.md` 的方案进不了 master：CI 和本地默认分支上的门禁会拦。
- 仓库里有 `grill` 技能，在会话里能被发现、加载并按流程提问。
- AGENTS.md 写明方案的位置、状态流转、门禁和 grill 技能的位置；README 的目录树列出新增目录。
- 全量测试通过，CI 不需要改工作流文件。

**非目标**

- 不改 skill 本身（`skills/novel-atlas/`、`scripts/`、`template/`），不升版本，不写 CHANGELOG。
- 不引入 spec-kit 或其他外部流程框架。
- 不照搬 talebook 的 `spec/` 领域文档目录和 `check_spec.py`。
- 不改 `.github/workflows/`。
- 不修改 talebook 仓库。
- 不在本方案里做 bug.md 的任何修复；第 1 批修复另建自己的方案。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| AGENTS.md 要求 grill 和方案文档，仓库里两者都没有 | 工作区 `AGENTS.md` 第 27–37 行是未提交的新增段落（`git diff` 显示 12 行新增）；仓库没有 `design/`，技能列表里没有 grill | 流程要求没有配套 |
| talebook 的方案命名与模块规则可以直接沿用 | `talebook/scripts/check_design_docs.py:10-12`（`<yyyymmdd>-<feature>.<status>`）、`:107-132`（模块须是仓库根下的真实目录、日期须合法、已被替代的方案放宽）、`:13`（`project` 与保留目录） | 路径、状态、模块规则照搬 |
| talebook 没装 grill 技能 | `talebook/.agents/skills/` 下只有界面、写作类技能 | grill 要自己写，没有可照抄的 |
| talebook 的门禁对所有被 CI 检查的分支生效，目录里只要有 WIP 就失败 | `talebook/.github/workflows/ci.yml:4-11`（push 到 master、dev、dev-* 与 PR 触发）、`:14-22`（`check-design` 作业跑 `make check-design`）、`check_design_docs.py:159-160` | 等于 WIP 不能提交。talebook 的门禁是独立的 CI 作业，开发在 dev 分支上进行 |
| 本仓库直接在 master 上开发，门禁只能放进 unittest | 近期提交都在 master；`.github/workflows/contract.yml:4-5` 由 push 与 pull_request 触发，`:16` 跑 `python -m unittest discover -s tests -v` | 照搬「有 WIP 就失败」会让开发期间整套测试一直是红的，口径需要调整 |
| 新增测试文件会自动进 CI | `contract.yml:16` 的 discover 覆盖 `tests/` | 不用改工作流 |
| 流程文件不影响 skill 使用者 | `scripts/pack_skill.py:2,23` 只打 `skills/novel-atlas`；`git check-ignore` 确认 `.agents/`、`design/` 没有被忽略 | 可以放在仓库根下 |
| ZCode 能发现仓库内的 `.agents/skills/` | `SKILL.md` 落盘后，当前会话的技能列表里立即出现了 `grill` | 不需要装到用户目录 |
| talebook 没有用 spec-kit | 仓库根下没有 `.specify`、`specs/`；它另有 `spec/` 领域文档和 `scripts/check_spec.py`（`ci.yml:23-25`） | 用户问过的 spec-kit 不是 talebook 的做法，本次不引入 |
| 本机默认的 `python` 是 3.8 | 用它跑 pytest 在收集阶段报语法错 | 跑测试用 `.venv/Scripts/python.exe` |

事实与推断：技能能被发现、能用 Skill 工具加载，已由当前会话证实；对话里提到 grill 时会不会自动触发属于推断，第 1 批修复时观察。

## 4. 方案

新增四个文件，改两个文件：

1. `design/TEMPLATE.md`：方案模板。八项必备内容是原始诉求、目标与边界（含非目标）、现状与证据、方案（含关键决策表）、影响范围与回滚、测试计划与结果、决策记录，外加顶部四行元信息。使用规则写在模板开头的注释里。
2. `tests/test_design_docs.py`：门禁。检查三组规则——路径与命名；顶部元信息与文件名一致、必备章节齐全；ACTIVE 方案不能留 `〔〕` 占位（反引号里提到这个写法的不算），「测试计划与结果」里不能有结果一栏仍写着「待验证」的行（在别处描述之前的待验证状态不算），决策记录要带日期。另外用临时目录里的样例逐条验证这些规则，保证门禁不是空的。
3. `.agents/skills/grill/SKILL.md`：本地 grill 技能。
4. `design/project/20261212-grill-skill-and-design-docs.active.md`：本方案，记录这次流程变更本身。
5. `AGENTS.md`：在「开发流程与内部方案」之后补充方案的位置、状态流转、门禁口径和 grill 技能的位置。
6. `README.md`：目录树加 `design/` 与 `.agents/skills/grill/` 两行。

WIP 合并门禁的判定：

- 本地：当前分支是 master，且 git 索引里（已暂存的文件中）有 `.wip.md` 时失败。没暂存的 WIP 不拦，功能分支上不拦，没有 git 时不拦。
- CI：`GITHUB_ACTIONS=true` 时，PR、或推送到 master 才检查；推送到其他分支不拦。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| 方案格式 | Markdown，一个章节一个二级标题 | 用户选 B。可 diff，在编辑器和 GitHub 上直接看，门禁用文本匹配就够 | talebook 的单文件 HTML：排版好，但 diff 噪音大，门禁要解析 HTML |
| 模块目录 | 仓库根下的真实目录；流程与规范类用 `project`；`design`、`demo`、`docs`、`output`、`novals` 保留 | 与 talebook 一致。目录必须真实存在，避免同一模块出现多种写法 | 自由命名：分类会越用越乱 |
| WIP 合并门禁的口径 | 本地只在 master 上检查已暂存的文件；CI 检查 PR 与推送到 master 的提交 | 本仓库在 master 上直接开发，门禁在 unittest 里。照搬 talebook 的口径，WIP 存在期间整套测试一直是红的 | talebook 口径（有 WIP 就失败）；不做门禁（规则靠自觉，CI 拦不住） |
| ACTIVE 的硬性检查 | 无占位、无「待验证」的测试结果、决策记录有日期 | 能机械判断，而且对应「没写完就转 ACTIVE」的常见情况 | 检查内容质量：门禁做不到，也不该做 |
| 非目标是否必填 | 必填，作为「目标与边界」一节里的小标题 | 边界是方案里最容易被省掉的部分，也是 grill 的主要产出 | 只检查一级章节：省掉非目标也能通过 |
| grill 技能放哪 | `.agents/skills/grill/`，只在本仓库生效，不进 skill 安装包 | grill 服务的是本仓库的开发流程 | 用户级技能目录：会带进其他项目；spec-kit：一整套命令和目录，超过需要 |
| grill 怎么问 | 先查事实；只问只有人能定的；按影响从大到小，一轮一个主题、不超过 4 问；每个问题带建议；问答当场记进唯一那份方案 | 问题少而准才答得动。决策点写进方案，被否掉的选项和理由才不会丢 | 一次抛出完整问题清单：一半是查代码就知道的事，另一半会被前面的答复推翻 |
| grill 与 bug.md 的衔接 | 需求来自 `bug.md`、`feature(plan).md` 的，决定同步写回「决断结果」；没答到的保持待定，有歧义先问 | 这两份是用户的决策台账，决定不能只留在方案里 | 只记在方案里：台账与方案会不一致 |
| 首份方案 | 本次流程变更自己建方案，放在 `design/project/` | AGENTS.md 把「开发规范和工程流程变化」列为必须建方案的类型 | 以「只是加文档」为由豁免：规则第一天就有例外 |

## 5. 影响范围、风险与回滚

- 影响：新增 `design/TEMPLATE.md`、`design/project/` 下的一份方案、`tests/test_design_docs.py`、`.agents/skills/grill/SKILL.md`；修改 `AGENTS.md`、`README.md`。
- 保持不变：skill 源码与安装包内容；CI 工作流；skill 版本号；`bug.md`、`feature(plan).md`；工作区里用户自己的其他未提交改动。
- 主要风险：
  - 门禁误拦 → 在 `design/` 下放了方案以外的文件（例如说明文件）时出现 → 测试报出具体路径 → 删掉该文件或移到别处。
  - 门禁漏拦 → 先暂存并提交、中间没有跑测试时出现 → CI 对推送到 master 的检查会失败 → 改成 ACTIVE 后再推。
  - 技能不触发 → frontmatter 写错或描述不够具体时出现 → 对话里说「grill 一下」看是否加载 → 改描述。
  - 自审项不合用户预期 → 本方案「决策记录」里标了「未经确认」的几项 → 用户看过后推翻 → 改对应规则与测试，另记一条决策。
- 回滚：单次提交，`git revert` 即可；没有数据迁移，不需要清理。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 规则自测 | `.venv/Scripts/python.exe -m pytest tests/test_design_docs.py -q` | 临时目录里的样例逐条命中规则 | 通过：22 passed。此时方案还没建，「仓库里的方案必须合规」一项按预期失败 |
| 全量 | `.venv/Scripts/python.exe -m pytest tests -q` | 没有新增失败 | 通过：531 passed、568 subtests passed，无失败（最终状态下的复跑；基线 506，新增 25） |
| CI 同款命令 | `.venv/Scripts/python.exe -m unittest discover -s tests -v`（与 `contract.yml:16` 相同） | 全部通过 | 通过：Ran 517、OK（最终状态下的复跑）。回写前为 Ran 516、failures=1，失败项是本方案还留着的「待验证」 |
| 门禁实跑：WIP 被拦 | 在 master 上暂存这份 WIP 后跑 `tests/test_design_docs.py` | `test_wip_is_not_merged` 失败并列出文件 | 通过：暂存后该测试失败，打印 `design/project/20261212-grill-skill-and-design-docs.wip.md`；全量为 528 passed、1 failed；CI 同款命令为 Ran 515、failures=1。模拟 `GITHUB_EVENT_NAME=pull_request` 时同样失败，模拟推送到 `feature` 分支时该测试跳过 |
| 门禁实跑：ACTIVE 放行 | 转为 ACTIVE 并暂存后重跑 | 通过 | 通过：暂存后 `tests/test_design_docs.py` 全部通过（25 passed）；模拟 `GITHUB_EVENT_NAME=pull_request` 时同样通过（25 passed）。转 ACTIVE 的过程中门禁两次误报本方案，见决策记录里的两条「实现偏离」 |
| 副本一致性 | `.venv/Scripts/python.exe scripts/sync_skills.py --check` | 通过（本次不碰 `skills/`） | 通过：`OK novel-atlas 缺 0 · 旧 0 · 余 0`，指纹 5c54b7b36810 |
| 技能加载 | 在会话里通过 Skill 工具加载 `grill` | 加载的内容与 `SKILL.md` 一致 | 通过：文件落盘后当前会话的技能列表里出现了 `grill`；用 Skill 工具加载，返回内容与 `SKILL.md` 一致，基目录是 `.agents/skills/grill` |
| 技能实际使用 | 第 1 批修复（bug.md #23 → #24）按技能走一遍 | 能问出必须由用户拍板的决策点 | 未执行：留给第 1 批修复，结果记在那次的方案里 |
| 重装验证 | 不适用：本次只改流程文件，不进 skill 安装包 | — | 不适用 |

## 7. 决策记录

- 2026-12-12：用户指出 AGENTS.md 要求的 grill 和方案文档在仓库里没有约定，要求先建配套再做第 1 批修复，并说明 AGENTS.md 参照 talebook。改为只读参照本地的 talebook，不再做外部调研。
- 2026-12-12：方案目录用户选 B——用 Markdown 文件，不用 talebook 的单文件 HTML。
- 2026-12-12：grill 用户选本地轻量技能，不用 spec-kit。核实后 talebook 也没有用 spec-kit。
- 2026-12-12：实跑门禁，暂存的 WIP 在 master 上被 `tests/test_design_docs.py` 拦下，PR 环境下同样被拦，推送到功能分支时不拦。
- 2026-12-12：实现偏离。转 ACTIVE 后门禁报本方案「留有占位」，原因是它在反引号里写了占位符的写法来说明规则。按原规则，任何解释这条规则的方案都会被误报。改为占位检查不看反引号里的内容，并补一条自测。
- 2026-12-12：实现偏离，同类问题第二次。「CI 同款命令」一行的结果里如实写了「回写前还留着『待验证』」，又被当成没回写。原规则看的是整节里有没有这三个字，意图其实是「结果一栏还写着待验证」。改为只看每行的结果一栏，去掉加粗标记后以待验证开头的才算，并补自测。两处误报都来自拿真实方案跑门禁，初稿的样例没覆盖到。
- 2026-12-12：以下各项未经用户逐条确认，按建议执行，用户可以推翻：
  - WIP 门禁口径：本地只在 master 上检查已暂存的文件，CI 检查 PR 与推送到 master 的提交。
  - 模块目录规则沿用 talebook。
  - ACTIVE 的三条硬性检查：无占位、无待验证、决策有日期。
  - 非目标必填。
  - `design/` 下只放模板和方案文件，不放 README 之类的说明文件。
  - 技能放在 `.agents/skills/grill/`，不进安装包。
  - 这次流程变更自己建方案，即本文件。
- 2026-12-12：全量测试与 CI 同款命令通过，方案转为 ACTIVE。
