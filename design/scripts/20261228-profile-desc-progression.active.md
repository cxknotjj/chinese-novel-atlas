# 简介按阅读进度三档递进，越过最后生平检查点后切完整版

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-28 |
| 所属模块 | scripts |
| 需求来源 | bug.md #93 / 用户 2026-12-28 原话：「我理想的是根据阅读进度展示简介，当进度章少于生平的检查点时，显示首现章简介，然后随着阅读进度增加接着显示生平作为简介，最后是阅读进度超过最后一个生平检查点后，显示完整版简介」「1.c>= ch 2.对，就是这样。不过最好确保生平和完整版简介作为同一个可选项，一起被跑出来。」 |

## 1. 原始诉求

> 我有点不理解投影层是什么，通俗的讲一下 → 确认后要求：「可以，那你建wip文档吧」

4.47.0 把简介职责按生成时机收口：分析期 `out/briefs-NN.json` 只写首现检查点进 `entity_briefs`，后置可选 `profile-pack / profile-apply` 写完整版 `desc` 与 50 章生平检查点。但展示侧的投影规则仍是「只要有任意检查点，就用 ≤cutoff 的最后一条生平概要覆盖 `desc`」，导致 `profile-apply` 写进 `entities[].desc` 的完整版在页面与 `project-N/` 冻结副本里永远不可见（bug.md #93，12 章样书林越 64 字完整介绍被首现概要覆盖）。

用户明确的目标不是「完整版 vs 进度简介二选一」，而是**随阅读进度递进的三档展示**：首现章简介 → 逐段生平概要 → 越过最后生平检查点后显示完整版；且生平与完整版由同一个可选操作一次产出、一次写回。

## 2. 目标与边界

**目标**

- 投影层对简介按进度 `c` 执行统一的三档规则（设该实体检查点章号为 `ch₁ < … < chₙ`，`ch₁ = first_ch` 为首现单章检查点；`chₙ` 指**最后一个非首现单章窗口的生平检查点**）：
  1. `c < ch₁`：条目按 `first_ch` 过滤不出现；若因祖先闭包等仍出现，`desc = ""`（安全态，沿用现状）。
  2. `ch₁ ≤ c < chₙ`：`desc` 取 ≤c 的最后一条生平概要，`_text_safety.desc = "safe"`（首现章到下一检查点之间即首现章简介）。
  3. `c ≥ chₙ` 且存在 profile 完整版：`desc` 取完整版人物介绍，`_text_safety.desc = "safe"`。
  4. `c ≥ chₙ` 且无 profile：`desc` 保持最后一条生平概要（不为空）。
- `cutoff.py::filter_data`（`project-N/` 冻结副本）与 `template/86-entitybriefs.feature.js::applyBriefDesc`（页面实时投影）**同口径**，并用同一组契约测试锁定。
- 在 `c < chₙ` 时，冻结副本的数据文件里**不携带**完整版简介文本（不是仅靠 UI 覆盖），保证真正防剧透。
- 生平检查点与完整版简介继续由同一个可选操作 `profile-pack / profile-apply` 一次产出、一次校验写回；本次不改生成侧的入口与输入格式。
- 三类域（entities / places / concepts）走同一套投影规则；profile 仍只适用于 character，因此地点/概念实际落在第 2/4 档。

**非目标**

- 不改分析期 `out/briefs-NN.json`、`out/mentions-NN.json` 与 `out/batch-NN.json` 的契约。
- 不改 `profile-pack` / `profile-apply` 的 CLI 参数、输入 `{entity, desc, briefs?}` 与 ≤150 字校验规则。
- 不新增实体级 `desc_scope` / `_profile_desc` 等布尔标记字段。
- 不处理 bug.md #96（首现 brief 缺失时 lint 零告警）；但该问题在「无检查点但有 profile」时的表现会因本方案而保持现状（见第 5 节）。
- 不改动 `attrs_by_ch`、`lore_by_ch`、伏笔 `note` 的投影规则。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| 有检查点的实体一律被生平概要覆盖 `desc` | `cutoff.py::_apply_brief_desc`：`if oid not in brief_ids: return` 后无条件 `obj["desc"] = brief_last.get(oid, (0, ""))[1]`；`template/86-entitybriefs.feature.js::applyBriefDesc` 同样 `e.desc = last[e.id] ? summary : ''` | 覆盖条件只看「有没有检查点」，不区分阶段，完整版被永久盖住 |
| 完整版确实写进了 `entities[].desc`，数据未丢 | `briefs/core.py::apply_profiles` → `apply_profiles_to_entities`；`merge/pipeline.py` 的 `remapped_profiles` 分支；12 章样书 `atlas/entities.json` 与 `slices read` 仍可见 64 字林越介绍 | 只需改投影放行规则，无需重跑生成 |
| 书根 `entity_briefs.json` 混存检查点与 profile 记录 | `briefs/core.py::split_brief_store` 按 `"desc" in item` 区分；`serialize_brief_store` 输出「检查点在前、profile 在后」 | profile 与生平本来就是同一份可选操作的同一份持久输入 |
| `atlas/entity_briefs.json` 切片只含检查点，profile 记录未进切片 | `merge/pipeline.py` 写 `data["entity_briefs"] = merged_briefs`；`briefs/core.py::apply_briefs` 写 `new_data["entity_briefs"] = merged`；两者都只传 `checkpoints`，未传 `profiles` | 页面与 `filter_data` 拿不到「该实体存在完整版」的信号 |
| 切片在投影时被裁成只留 `ch ≤ cutoff` | `cutoff.py::filter_data`：`[cp for cp in out["entity_briefs"] if 0 < ch <= c]`；`86-entitybriefs.feature.js::cutBriefsForReader`：`cp.ch <= c` | 即使切片带上 profile 记录，现有裁剪也会把它滤掉；需改为按门槛放行 |
| 投影要求 Python / JS 双实现一致 | `docs/ARCHITECTURE.md` 单点真相表：「前端裁剪由 `cutoff.py` 与 `template/86-entitybriefs.feature.js` 对照」；`design/scripts/20261227-analysis-first-brief.active.md` 已有双实现一致性测试 | 任一处单独改会导致页面与 `project-N/` 副本显示不一致或提前泄密 |
| 完整版由后置可选一次产出并写回 | `skills/novel-atlas/references/brief.md` 第 4 节：`profile-pack` 给证据包（含已有检查点），`profile-apply` 一次收 `{entity, desc, briefs?}` 并原子写回 profile 记录、检查点切片与 `entities[].desc` | 第 3 点诉求在生成侧已成立，本次只打通展示侧 |

事实与推断：profile 记录进入 `atlas/entity_briefs.json` 切片会被 `validate.py` 或前端生平时间轴当成检查点吗？现有 `filter_data`、`cutBriefsForReader`、`applyBriefDesc` 均以 `ch` 是否为数字作为检查点判据，profile 记录无 `ch`；需在编码前用真实书 `validate.py` + 无头 Chrome 复核，若前端时间轴渲染假设数组每项都有 `ch`，则改为单独子字段或只在 `filter_data` 放行后于前端按 `desc` 键识别。

## 4. 方案

改动落在**切片承载 → 投影裁剪 → 简介挑选**三处，生成侧不动。

1. **切片带上 profile 记录（单一真相）**
   - `merge/pipeline.py` 与 `briefs/core.py::apply_briefs`：写 `data["entity_briefs"]` 时，把 `profiles`（`{"entity": eid, "desc": "..."}`）按既有 `serialize_brief_store` 顺序追加在检查点之后；书根 `entity_briefs.json` 的序列化不变。
   - `atlas/entity_briefs.json` 因此同时携带生平检查点与 profile 记录，与书根同源，不新增实体字段，也不复制全文到第二套结构。

2. **投影裁剪按「最后检查点」门槛放行 profile**
   - 在 `cutoff.py` 与 `86-entitybriefs.feature.js` 中先按全量 `entity_briefs` 算出每个实体的 `last_ch = max(ch)`（仅带数字 `ch` 的项参与）。
   - 裁剪 `entity_briefs` 时：检查点仍只留 `ch ≤ c`；profile 记录仅当 `c ≥ last_ch(entity)` 且该实体存在检查点时保留（无检查点的老书 profile 记录同样裁掉，保持其现有 `desc + unbounded` 行为，见第 5 节）。
   - 因此 `c < chₙ` 的 `project-N/` 冻结副本里根本不含完整版文本。

3. **简介挑选改三档（两端同口径）**
   - 提取纯函数（Python `cutoff.py` 侧，JS 侧对齐）：给定 `entity_briefs` 全量、实体 id、进度 `c`，返回 `(desc, safety)`：
     - 有检查点且 `c < last_ch`：`desc = ≤c 的最后一条 summary`（无 ≤c 检查点则 `""`），`safety = "safe"`；
     - 有检查点且 `c ≥ last_ch` 且存在 profile 记录：`desc = profile.desc`，`safety = "safe"`；
     - 有检查点且 `c ≥ last_ch` 且无 profile：`desc = 最后一条 summary`，`safety = "safe"`；
     - 无检查点：不动 `desc`，沿用原有 `_apply_text_policy` 结果（`unbounded` / `hidden`）。
   - `cutoff.py::_apply_brief_desc` 与 `template/86-entitybriefs.feature.js::applyBriefDesc` 调用同一规则；`applyBriefDesc` 在 `cutBriefsForReader` 之后仍能拿到完整版信号（因 `c ≥ chₙ` 时 profile 记录已被放行，或直接用裁剪后数组判断）。
   - 前端 `cutBriefsForReader` 与 `applyBriefDesc` 处理 profile 记录时不得把它当检查点画进「生平经历」时间轴或参与 `ch` 比较。

4. **文档与台账**
   - `skills/novel-atlas/references/brief.md`：第 4 节补「简介三档递进」与 `c ≥ chₙ` 门槛；`schema.md` / `web-contract.md` 同步 `entity_briefs` 切片允许 profile 记录；`docs/功能文档.md`、`docs/ARCHITECTURE.md`、`CHANGELOG.md`、`VERSION`（及 `sync_version.py --write` / `sync_skills.py --check`）按契约变化同步。
   - `bug.md` #93 改为已修复（或移除），不残留与代码漂移的台账。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| 完整版信号怎么传到投影层 | profile 记录随 `atlas/entity_briefs.json` 切片一起下发（本方案，书面自审待用户编码前复核） | 与书根单一真相、与用户「生平和完整版同一个可选项一起跑出来」一致；冻结副本在门槛前可彻底不含完整版文本；不新增实体字段 | 给 `entities` 加 `_profile_desc` 标记（新增契约字段，冻结副本仍携带全文只靠 UI 覆盖，防剧透弱） |
| 完整版放行门槛 | `c ≥ chₙ`（最后生平检查点章，用户拍板）；`chₙ` 只计非首现单章窗口的检查点，无生平检查点则不放行 | 与第 2 档 `≤c` 衔接自然；避免只有首现检查点的书在登场章立刻露出全书视角完整版 | `c > chₙ`（多一章空白，无收益）；把首现检查点也算进 `chₙ`（会提前剧透） |
| 无 profile 时的末档 | 保持最后一条生平概要（用户拍板） | 未跑 `profile-apply` 的角色不会变空 | 留空或回退全书 `desc`（可能剧透） |
| profile 与生平同源 | 保持 `profile-pack / profile-apply` 入口与 `{entity, desc, briefs?}` 不变 | 生成侧已满足同一次产出、一次原子写回；改动收口在展示侧 | 合并 pack/apply 入口或新增命令（扩大契约面） |
| 无检查点但有 profile 的老书 | 维持现状（`desc + unbounded`，profile 记录不放行到切片） | 存量书无门槛可卡，贸然放行会提前暴露全书视角简介；#96 已记录该分支 | 用 `profile apply` 时的章号或 `first_ch` 当门槛代替（需追溯历史数据，不可靠） |

## 5. 影响范围、风险与回滚

- 影响：`scripts/novel_atlas/cutoff.py`、`scripts/novel_atlas/briefs/core.py`、`scripts/novel_atlas/merge/pipeline.py`、`template/86-entitybriefs.feature.js`、`skills/novel-atlas/references/{brief,schema,web-contract}.md`、`docs/{功能文档,ARCHITECTURE}.md`、`CHANGELOG.md`、`VERSION`、`tests/`；数据侧 12 章样书与凡人/蛊真人重建 `atlas/entity_briefs.json` 切片及页面/demo。
- 保持不变：分析期 `out/briefs-NN.json` 契约；`profile-pack / profile-apply` 参数与校验；`entity_briefs` 检查点格式 `{entity, ch, window, summary, coords?}`；`attrs_by_ch` / `lore_by_ch` / 伏笔 `note` 的投影；无检查点老书的 `desc + unbounded` 行为。
- 主要风险：
  - profile 记录进切片被前端生平时间轴或 `validate.py` 当作无章号检查点 → 触发条件：渲染/校验遍历 `entity_briefs` 不判 `ch`；发现：`validate.py` + 真实浏览器多 cutoff 截图；缓解：所有消费点按「含数字 `ch` 才是检查点」判断，并在测试中加含 profile 记录的切片用例。
  - 有 profile 但检查点稀疏（例如只到 ch=50，profile 却含后文信息）→ 触发条件：`profile-apply` 写作时依据全书资料；发现：按最后检查点章逐档抽查简介文本；缓解：这与用户拍板的 `c ≥ chₙ` 口径一致，且 `profile-apply` 已有无回收期措辞校验，不额外收紧写作规则。
  - Python 与 JS 门槛口径漂移 → 触发条件：只改一端；发现：同输入双实现一致性测试（沿用 4.47.0 的 JS/Python 对照用例）；缓解：抽纯函数 + 同一组边界用例（`chₙ-1`、`chₙ`、`chₙ+1`、无 profile）。
  - 重跑 `merge.py` 时 profile 记录丢失或重复 → 触发条件：切片写入未带 `profiles` 或书根重映射遗漏；发现：`merge.py` 后 `entity_briefs` 切片含 profile、`entities[].desc` 完整版不变；缓解：沿用 `remap_profiles_for_merge` 与 `serialize_brief_store`，补回归测试。
- 回滚：回退代码提交；数据侧重建 `atlas/entity_briefs.json`（去掉 profile 记录）与页面/demo 即可，书根 `entity_briefs.json` 与 `entities[].desc` 不需迁移。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 单元 / 契约（先红后绿） | `python -m unittest discover -s tests -q`；新增 `tests/test_profile_desc_progression.py` 并迁移 `test_entity_briefs.py`、`test_analysis_first_brief.py` 的切片断言 | 三档边界 `chₙ-1` / `chₙ` / `chₙ+1`、仅有首现检查点不放行、无 profile、无检查点老书、三类域；`project-N` 在 `c < chₙ` 时不含 profile 文本；`merge.py` 与 `apply_briefs` 保留 profile 记录 | 通过。全量 1155 tests OK；先红 3 项失败对应三档/切片目标行为，实现后全绿；Python / JS 纯函数 7 档截断逐项一致 |
| 真实书回归 | 凡人 / 蛊真人跑 `merge.py`、`validate.py`、`build.py`；凡人 `project.py --cutoff 2399` / `2400` 抽查韩立 | 切片含 profile 记录；validate 0 错误；`c < chₙ` 显示生平概要、`c ≥ chₙ` 显示完整版 | 通过。凡人切片 133 检查点 + 10 profile、蛊真人 333 + 1，两书 validate 退出 0（既有警告 84 / 186 不变）；韩立 cutoff 2399 显示 91 字生平概要且切片无 profile，cutoff 2400 显示 112 字完整版且切片放行 profile |
| 真实渲染 | 无头 Chrome `--dump-dom` 打开重建后的凡人页面 `?cutoff=2399` / `?cutoff=2400`，剥离 script 后检查渲染文本 | 简介按三档切换，控制台无异常 | 通过。2399 渲染出生平概要、无完整版；2400 渲染出完整版、无生平概要；无 `Uncaught` 异常；生平时间轴在 JS 侧只渲染带数字 `ch` 的检查点 |
| 全量与发布门禁 | `release_check.py`、`sync_version.py --check`、`sync_docs.py --check`、`sync_skills.py --check`、打包 4.48.0 解压后复跑命令 | 全绿、版本与 skill 同步、4 MiB 限制内 | 通过。`release_check.py` 4.48.0 OK；三个 sync 检查全 OK（skill 指纹 `e72c8a4f0cbb`）；zip 1.96 MB / 解压 3.24 MiB / 162 文件；解压后 `brief.py` / `validate.py` / `build.py` / `project.py --help` 及 `validate.py --book output/fictional` 全退出 0 |

## 7. 决策记录

- 2026-12-28：用户指出 #93 的展示目标不是二选一，而是「首现章简介 → 随进度接力生平概要 → 越过最后检查点显示完整版」，举例复述后确认。
- 2026-12-28：确认边界 1 —— 完整版切换点为 `c ≥ chₙ`（最后生平检查点章），不采用 `c > chₙ`。
- 2026-12-28：确认边界 2 —— 没有 profile 完整版的角色，越过最后检查点后保持最后一条生平概要，不变空。
- 2026-12-28：用户要求「生平和完整版简介作为同一个可选项，一起被跑出来」；核对 `brief.md` 第 4 节与 `briefs/core.py::apply_profiles`，确认生成侧 `profile-pack / profile-apply` 已满足，本次只打通展示侧。
- 2026-12-28（书面自审，未经用户明确确认，编码前复核）：选择「profile 记录随 `atlas/entity_briefs.json` 切片下发、按 `c ≥ chₙ` 门槛放行」，放弃给实体新增 `_profile_desc` 标记；理由是单一真相、冻结副本在门槛前不含完整版文本、不扩实体契约。
- 2026-12-28：用户回复「可以，按照这个开始执行吧」，批准方案与「profile 记录随切片下发」的承载方式，进入编码。
- 2026-12-28（实现边界澄清）：`test_analysis_first_brief.py` 的回归测试暴露「只有首现单章检查点 `ch=first_ch` + profile」时若把首现算进 `chₙ`，登场章就会直接显示全书视角完整版，违背「首现章显示首现简介」的诉求。故明确 `chₙ` 只计非首现单章窗口的生平检查点；无生平检查点不放行 profile。与用户「最后一个生平检查点后显示完整版」的原意一致。
