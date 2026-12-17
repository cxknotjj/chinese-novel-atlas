# 并行抽批改为逐批刷新目录并允许待归并回收记录

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-17 |
| 所属模块 | scripts |
| 需求来源 | bug.md #80 / 用户原话「每波派发前主 agent 重新跑一次 catalog」「写待归并记录」 |

## 1. 原始诉求

> bug.md #80：并行抽批在第 1 批后冻结目录，后续兄弟批次里埋下、更晚批次回收的伏笔不在目录里，子 agent 无从知道 id，只能靠 `content` 相似度归并兜底。用户确认用「每次派发前重跑 catalog + 版本化目录 + lint --all 护栏 + 目录查不到时写待归并回收记录」修复，并保持滚动补位、不恢复波次栅栏。

上一轮只把 `catalog.md` / `catalog-full.md` 路径写进分派清单，没有规定刷新，冻结快照问题仍然存在。用户明确指出这是漏项。

## 2. 目标与边界

**目标**

- 父 agent 每次补位派发前按目标批次重跑 `catalog.py`，产出不可变版本化目录 `catalog-batch-NN.md` / `catalog-batch-NN-full.md`，并把绝对路径写进任务。
- 每次刷新后跑 `lint_batch.py --all`；有 error 时阻断后续派发，先修批次。
- `batch_template.md` 写明：目录里查不到的回收伏笔，按原文埋设措辞写一条待归并记录（临时 id、临时 `plant_ch`、`payoff_ch`、`payoff_evidence`），由 merge 按内容相似度并回原条目。
- 保持「滚动补位，不设波次栅栏」；子 agent 仍只读本批章节，全量索引仍按需 grep，不做全量注入。

**非目标**

- 不改 merge 的内容相似度算法、id 映射或 atlas 数据结构。
- 不改 `catalog.py` 的 CLI 参数名与截断/预算策略；版本化靠 `--out` 文件名实现，不新增参数。
- 不改 lint 规则集；`lint --all` 只作为父 agent 的调度门禁。
- 不引入波次栅栏，也不恢复共享可覆盖的 `catalog.md` 作为唯一真相。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| 目录在第 1 批后冻结 | `skills/novel-atlas/references/analyze.md` 的并行段落仍写「先串行写第 1 批，再冻结目录分派其余批次」 | 后续批次的伏笔不会进入目录，是 bug #80 的直接原因 |
| 滚动补位已落地 | 仓库已有提交 `e2e143a`（滚动补位）与 `da390b7`（委派规则收敛为 analyze.md 单一真相）；`analyze.md` 并行段落写「滚动补位，不设波次栅栏」 | 派发 `batch-N` 时，编号更小但仍在飞批次的伏笔也还没落盘；仅刷新目录不能覆盖这部分；本方案不再改调度 |
| 委派规则单一真相 | `SKILL.md` 的委派节只写「规则全文只在 references/analyze.md 第 3 步」 | 本次只改 `analyze.md`，不在 `SKILL.md` 复述，否则会打破现有单一真相契约 |
| 分派清单没有刷新要求 | `analyze.md` 的「prompt 必须自包含」只列目录路径，没有「每次派发前重跑」 | 需要在流程文档里补刷新节奏与版本化路径 |
| 模板只覆盖「回收其中某条」 | `scripts/batch_template.md:41`「如果本批回收了其中某条，输出同一条（同 id）」 | 对目录里查不到的伏笔没有规则，需要补待归并记录写法 |
| merge 已具备归并能力 | `scripts/novel_atlas/merge/foreshadows.py`：按 `sim(content)` 归并，合并时把后来的 `payoff_ch` / `payoff_evidence` 补到主记录；`landed` 把临时 id 映射回最终 id；`plant_ch` 保留先出现那条 | 不需要改代码，只需把写法写进模板与流程说明 |
| lint --all 查的是跨批一致性 | `scripts/novel_atlas/lint.py` 的 `cross_batch`：地点 id 冲突、同一伏笔 id 多内容；不检查漏回收 | 它是护栏，不是 bug #80 的修复本身 |
| 版本化文件名无需改 CLI | `catalog.py` 的 `main()` 用 `out.stem + "-full"` 生成全量索引名 | `--out catalog-batch-07.md` 自然产生 `catalog-batch-07-full.md` |

事实与推断：待归并记录靠 `content` 相似度归并，若子 agent 不按原文埋设措辞写 `content` 仍可能并不上；这是已知残余风险，通过模板硬规则与 merge 后 `validate` / 人工复核兜底。

## 4. 方案

1. `analyze.md` 第 3 步的并行段落：把「第 1 批后冻结目录」改为「第 1 批父 agent 自写；之后每次补位派发前，父 agent 以目标批次重跑 `catalog.py --book ... --before batch-NN --out catalog-batch-NN.md`，把该对绝对路径写进任务」。目录按批次版本化、只读自己那份，不再共享可覆盖文件；`SKILL.md` 保持只指路、不复述规则。
2. 每次刷新后父 agent 跑 `lint_batch.py --book ... --all`；有 error 先修批次、阻断后续派发。保持滚动补位，不恢复波次栅栏。
3. `analyze.md` 第 3 步同步上述流程，并说明 `catalog-full.md` 不注入、只按需 grep。
4. `batch_template.md` 的未回收伏笔段落补规则：目录里没有、但本批原文明确回收的伏笔，写一条待归并记录——`id` 用本批唯一的临时 id（如 `f_pending_07_01`），`content` 按埋设时读者可见的原文措辞（≤50 字），`plant_ch` / `plant_evidence` 用本批可定位的坐标作临时值，`payoff_ch` / `payoff_evidence` 写真实回收章与原文；不要写进 `chapters[].new_foreshadows`。merge 会按内容并回原条目并转移 `payoff_ch`，临时 id 由 `id_map` 改写。
5. 新增文档测试锁定「逐批刷新、版本化路径、lint 阻断、待归并规则」四个要点；skill 副本同步。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| 目录交付 | 版本化文件，每次派发前刷新 | 用户 2026-12-17 确认；避免并发覆盖导致 `catalog-hash` 与文件不一致，且 prompt 不膨胀 | 共享 `catalog.md`：并发竞态；prompt 内嵌紧凑目录：每任务多约 8k token |
| lint 门禁 | `lint --all` 有 error 阻断后续派发 | 用户 2026-12-17 确认；跨批 id 冲突在早期拦住 | 只记录不阻断：问题推迟到 merge 前 |
| 在飞批次残留缺口 | 模板允许待归并回收记录 | 用户 2026-12-17 确认；保持滚动补位与吞吐 | 软波次：等前序全验收，牺牲吞吐；merge 后回填：台账短期不准 |
| 调度形态 | 保持滚动补位 | 已在仓库方案中确立；版本化目录解决了竞态 | 恢复波次栅栏：吞吐下降 |

## 5. 影响范围、风险与回滚

- 影响：`skills/novel-atlas/references/analyze.md`、`scripts/batch_template.md`（及 skill 副本）、`tests/test_catalog.py`、`bug.md` #80；`SKILL.md` 不改，保持委派规则单一真相。
- 保持不变：`catalog.py` 的 CLI 与预算策略、merge 算法、lint 规则、atlas/批次契约、滚动补位调度。
- 主要风险：
  - 待归并记录 `content` 措辞与原文埋设段不一致 → 并不上，回收挂在临时条目上 → 模板写明「按埋设时读者可见措辞」，merge 后由 validate/人工复核兜底。
  - 临时 `plant_ch` 用本批章号导致短期状态误判 → merge 归并后保留原 `plant_ch`，不写进 `new_foreshadows`，最终 `payoff_ch >= plant_ch` 由 validate 保证。
  - `lint --all` 阻断过严导致分派停滞 → 只阻断 error，warning 不阻断。
- 回滚：回滚本次提交即可；不改数据、不需要迁移。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 失败复现 | 新增文档规则测试后先跑 `tests.test_catalog.ParallelDispatchDocTest` | 旧文档失败 | 通过：1 failure（`analyze.md` 缺「每次派发前」等规则） |
| 单元 / 契约 | `python -m unittest tests.test_catalog.py -q` | 版本化刷新、lint 阻断、待归并规则只写在 `analyze.md` / `batch_template.md`；`SKILL.md` 仍只指路 | 通过：13 项 OK（含既有单一真相测试） |
| 真实书回归 | 按新流程跑 `catalog.py --book output/凡人修仙传 --before batch-70 --out .tmp/catalog-verify3/catalog-batch-70.md` | 版本化文件正确写出，紧凑目录与全量索引共享哈希 | 通过：写出 `catalog-batch-70.md` / `catalog-batch-70-full.md`，两者头部同为 `6b5605cb9803`，读入批次 69 |
| 待归并回收验证 | 合成两批：第 1 批埋伏笔 `f_real`，第 2 批用 `f_pending_07_01` 写同 content + `payoff_ch`，跑 `merge_foreshadows(..., with_map=True)` | 两条并为一条，保留原 `plant_ch`，转移 `payoff_ch`，临时 id 映射回 `f_real` | 通过：输出 1 条 `f_real`（plant_ch 2、payoff_ch 63），`id_map['f_pending_07_01']=='f_real'` |
| 全量测试 | `python -m unittest discover -s tests -q` | 全绿 | 通过：751 tests OK |
| 重装验证 | 打包解压 skill，检查文档与发布门禁 | 新规则在干净包内可见 | 通过：包 144 文件 / 1.81 MB；`analyze.md` 与 `batch_template.md` 均含新规则；`sync_skills.py --check` 指纹 377919b02745、`sync_version.py --check` 4.14.0、`release_check.py` 通过 |

## 7. 决策记录

- 2026-12-17：创建 WIP。用户确认每次派发前按目标批次重跑 `catalog.py`、使用版本化目录、`lint --all` 报 error 阻断派发；对仍在飞批次的残留缺口选择模板允许待归并回收记录；保持滚动补位，不恢复波次栅栏。
- 2026-12-17（事实更新，实施前）：期间仓库新增 `e2e143a`（滚动补位）与 `da390b7`（委派规则单一真相）两个提交，滚动补位已落地，`SKILL.md` 已改为只指路。本方案据此收窄为只改 `analyze.md` 与 `batch_template.md`，不在 `SKILL.md` 复述委派规则；测试也按单一真相断言。
- 2026-12-17（结案）：所有验证通过；待归并记录无需改 merge，现有内容相似度归并即可转移 `payoff_ch` 并改写临时 id。bug.md #80 改为已解决。
