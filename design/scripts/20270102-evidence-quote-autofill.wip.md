# 把 agent 手写的证据引文改为坐标输入、脚本按原文回填

| 项 | 内容 |
|---|---|
| 状态 | WIP |
| 创建日期 | 2027-01-02 |
| 所属模块 | scripts |
| 需求来源 | 用户 2027-01-02 口头追加（issue #4 同一轮排查的延伸），明确「新增一个 wip 方案，留着以后执行」 |

## 1. 原始诉求

> 用户原话：「对于这些新增一个 wip 方案，留着以后执行。」

背景：在做 issue #4 钩子证据字段时发现，模型只写段落号 `hook_p`、脚本从 `chapters/` 原文回填 `quote` 比让模型手写引文省 token 且不会抄错。随后排查全仓「原文内容由 agent 输出而不是脚本输出」的地方，发现关系和伏笔等证据的 `quote` 仍是 agent 手写。用户要求把这部分改造先记成一份独立 WIP，留待以后执行。当前只记录现场与待决事项，不做代码改动。

关联方案：`design/scripts/20270102-metric-extraction-guideline.wip.md`（本方案里的 `hook_p` 做法可作模板，该份先做）。

## 2. 目标与边界

**目标**（方向，细节待 grill）

- 让关系、伏笔、提及三类证据的 `quote` 不再由 agent 手写：agent 只给段落坐标，脚本按 `chapters/ch-XXXX.txt` 原文回填。
- 落档后的档案仍保持 `{coordinate, quote}` 形态，查看器、`validate.py`、`accuracy.py` 的消费方无需改形状即可继续工作。
- 减少抽取输出 token、消除引文抄写/改写/跨段错误（现存 `evidence_quote_not_found` / `evidence_para_mismatch` 类阻断）。
- 明确 `spatial.json` 是否纳入本次范围（现状只有章级 `ch`，没有段落坐标）。

**非目标**

- 不改语义概括类字段（`chapters[].summary` / `hook`、`foreshadows[].content` / `note`、`entities/places/concepts` 的 `desc` / `lore` / `attrs` 等）——它们不是逐字原文，不能脚本回填。
- 不改 `realms.json` / `anomalies.json` 里由脚本生成的引文（`realms.py` 扫描、规则引擎产出）。
- 不改存量书档案与旧批次数据（兼容策略待 grill，是否支持旧格式并存也是待决项）。
- 不重抽既有书。

## 3. 现状、根因与证据

| 位置 | 谁写 `quote` | 规模与证据 | 备注 |
|---|---|---|---|
| `relations[].evidence[].quote` | agent，每条关系必填且至少一条 | demo 1913 条关系全部有 evidence，共 2631 条引文；`contracts.py:68`、`batch_template.md:74` 要求逐字摘录 ≤120 字 | 每条已有 `coordinate`；`merge/relations.py:16-20` 的证据去重键是 `(coordinate, quote)` |
| `foreshadows[].plant_evidence.quote`、`payoff_evidence.quote` | agent | demo 1471 条伏笔中 1456 条有 `plant_evidence`、140 条有 `payoff_evidence`；`contracts.py:90` / `:92` | 已有 `coordinate` |
| `out/mentions-NN.json` 的 `evidence[].quote` | agent，仅 `disguise` / `title` 必填 | 本机 `output/凡人修仙传` 170 条提及中 16 条带 evidence；`contracts.py:136-138`、`batch_template.md:79` | 已有 `coordinate` |
| `spatial.json` 的 `spatial_relations[].evidence` | agent / 人工直接写 `spatial.json` | demo 20 条空间关系全部带 evidence；`schema-spatial.md:50` / `:64` / `:427` | 结构是 `{ch, quote}`，**只有章号没有段落号**，无法精确回填；要纳入需先加段坐标 |
| `realms.json` 的 `evidence` / `excluded[].evidence` | 脚本 `realms.py` 扫描原文生成 | analyze.md 第 2 步说明扫描结果自带坐标+引文 | 不是 agent 手写，不在此列 |
| `anomalies.json` 的 `evidence` | 规则脚本从已有档案生成 | `anomaly_rules.py` 产出 | 不在此列 |

事实与推断：各字段位置、必填性与 demo/真实书数量已核实。推断是「改为坐标回填后能省大量输出 token 并消掉引文类校验错误」，具体节省幅度和校验影响需实施前用样本量化，不先当结论。

## 4. 方案

方向（全部待 grill 敲定，当前不预设实现）：

1. 批次输入形态：关系 / 伏笔 / 提及证据允许只写 `coordinate`（或更紧凑的段号字段，命名风格与 `hook_p` 对齐），由 `merge` 或共享的 enrichment 步骤按 `chapters/` 非空行原文回填 `quote`，落档写回 `{coordinate, quote}`。
2. 校验前移：`lint_batch` 仍校验坐标格式、段号范围、章号在批内；`quote` 缺失不再报错，改由回填后 `validate` 检查。旧批次带 `quote` 的路径如何处理需定。
3. 关系去重：`merge/relations.py` 的 `_evidence_key` 目前含 `quote`；回填必须在去重前完成，或去重键改为仅坐标（两条引文同段时语义等价）。需定顺序与测试。
4. 提及产物：`mentions.py` 聚合与 `entity_mentions` 的 `evidence` 展示是否同样保留 `{coordinate, quote}` 落档，需确认下游消费方。
5. `spatial.json`：如纳入，需把 `evidence` 从 `{ch, quote}` 升级为带段号的 `{coordinate, quote}`，或保留章级时另定回填策略（无法精确到段）。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| 是否现在执行 | 只建 WIP，留待以后执行 | 用户明确要求；当前先做 issue #4 指标口径与 hook_p 证据 | 并入当前 WIP 一起实现（体量与风险都更大） |
| 证据输入形态 | 待 grill：仅 `coordinate` / 紧凑段号字段 / 保留 quote 可选 | 影响契约与模板可读性 | — |
| 是否要求段落坐标 `pM` | 待 grill：强制 pM 才能自动回填；还是允许章级 `chN` 并由 agent 保留 quote / 章级回退 | 关系证据现有 `chN` 合法；没有 pM 回填不了精确段落 | — |
| 旧批次与存量数据兼容 | 待 grill：只对新格式生效 / 新旧两种输入并存 / 存量回填迁移 | 涉及旧批次 quote 是否保留、merge 输出是否变化 | — |
| 关系证据去重键 | 待 grill：回填后仍用 `(coordinate, quote)`，或改为按坐标去重 | 避免同一段重复证据；新旧批次混跑时行为要一致 | — |
| `spatial.json` 是否纳入 | 待 grill：本次不改 / 同步升级为段级坐标 | 现结构只有章级 `ch`，改动面和风险不同 | — |
| 回填引文长度 | 待 grill：沿用 ≤120 字截断（与 `hook_p` 一致） | 与现有证据上限一致 | — |

## 5. 影响范围、风险与回滚

- 影响（预计）：`scripts/novel_atlas/contracts.py`、`scripts/batch_template.md`、`scripts/novel_atlas/lint.py`、`scripts/novel_atlas/evidence.py`、`scripts/novel_atlas/merge/relations.py`、`merge/foreshadows.py`、`merge/mentions.py`（或新增 enrich 模块）、`skills/novel-atlas/references/schema.md` / `schema-spatial.md` / `brief.md` / `analyze.md`、相关测试、`CHANGELOG.md`、`VERSION`。
- 保持不变：最终 `atlas/` 的 `{coordinate, quote}` 结构；语义概括类字段；脚本生成的 `realms` / `anomalies` 引文；`hook_p` 方案（单独 WIP）。
- 主要风险：
  - 旧批次没有坐标或只有章级坐标 → 回填不到段落；发现方式：兼容策略与 lint 夹具。
  - 新旧格式混跑导致关系证据去重结果变化 → 回归测试比对旧书 merge 产物。
  - 下游消费者在 merge 前就读取 `quote`（如 batch lint、catalog 预览）→ 逐处确认并统一到回填之后。
  - 回填的 `quote` 截断到 120 字后与旧数据长度不一致 → 明确截断规则并测试边界。
  - 跨模块面比 issue #4 其它项大 → 独立 WIP、独立评审、独立回滚。
- 回滚：按提交回滚；无数据迁移（除非 grill 决定做存量迁移，届时另写迁移与回滚步骤）。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 单元 · 回填 | 夹具：段级坐标回填 quote 并截断 ≤120 字；章级 `chN` 行为；缺失/越界坐标报错；关系/伏笔/提及各自用例 | 与 grill 敲定的口径一致 | 待验证 |
| 单元 · 去重与兼容 | 同一关系两批各写一条同段坐标证据；旧格式带 quote 与新格式混合 | 去重结果正确、旧书 merge 产物不意外变化 | 待验证 |
| 校验链路 | `lint_batch.py` / `validate.py` 对坐标、引文的 error/warning 码 | 符合新契约且错误码稳定或按方案迁移 | 待验证 |
| 文档与生成块 | `sync_docs.py --check`；`tests/test_contract_docs.py`；`tests/test_batch_input_docs.py` | 全绿 | 待验证 |
| 真实书回归 | 现存 `output/遮天`、`output/蛊真人`、`output/凡人修仙传` 副本重跑 merge 前后比对 | 存量档案行为符合兼容决策 | 待验证 |
| 全量门禁 | `.venv/Scripts/python.exe -m unittest discover -s tests`；`release_check.py` | 全绿 | 待验证 |
| 重装验证 | 按 AGENTS.md 打包解压到临时目录跑通一次含回填的 merge/validate | 包内行为与仓库一致 | 待验证 |

## 7. 决策记录

- 2027-01-02：用户要求为「其他由 agent 输出原文引文的地方」单独立一份 WIP，留待以后执行。已排查并记录现状：关系、伏笔 `plant_evidence` / `payoff_evidence`、mentions `evidence` 的 `quote` 由 agent 手写；`spatial.json` 另有 `{ch, quote}` 需章级/段级改造；`realms` / `anomalies` 引文本来就是脚本产出，语义字段不属于原文摘录。具体决策点（输入形态、是否强制 pM、兼容策略、去重键、是否含 spatial、截断长度）均待后续 grill，当前未替用户做决定。
