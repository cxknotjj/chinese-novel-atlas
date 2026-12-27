# 分析期只写首现简介进生平，完整版简介由后置可选生成

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-27 |
| 所属模块 | scripts |
| 需求来源 | 用户 2026-12-27 原话：「能不能让分析期只写首现的简介。其他简介由后续的可选操作弥补。同样的后续可选就别写首现简介了。先讨论方案」 |

## 1. 原始诉求

> 能不能让分析期只写首现的简介。其他简介由后续的可选操作弥补。同样的后续可选就别写首现简介了。先讨论方案

现状：分析期每 10 章批次在 `out/batch-NN.json` 写 `entities` / `places` / `concepts` 的 `desc`（全书视角、≤100 字，同一实体可被多批重写，凡人 2161 个实体共 3812 条），merge 后留最后一条；4.46.0 又让后置可选 `brief.py` 给 19 个生平角色补了首现检查点，形成「分析期全书简介 + 后置首现检查点」两份口径分叉。

用户希望把职责按生成时机收口：**分析期只写首现简介并放进生平 `entity_briefs`；完整版简介由后续可选 `profile-apply` 写入 `desc`；后续可选步骤不再写首现简介**。

## 2. 目标与边界

**目标**

- 分析期（`out/batch-NN.json` 同一步）只为**首次登场的条目**产出一条首现简介，依据**首现批次 10 章**内已知信息，写入 `out/briefs-NN.json`（与 `out/mentions-NN.json` 并列的独立批次文件），经 `lint_batch.py` / `merge.py` 汇总进 `entity_briefs` 首现检查点；`ch = first_ch`、`window = [first_ch, first_ch]`。
- 分析期**完全停写** `entities` / `places` / `concepts` 的 `desc`；`desc` 回归「完整版、全书视角、≤150 字」的单一语义，只由后续可选 `brief.py profile-apply` 生成并覆盖 `entities[].desc`。
- `entity_briefs` 扩展支持 `entities` / `places` / `concepts` 三类域；投影时把 `ch ≤ cutoff` 的最后一条概要回写到对应域的 `desc`（含 `_text_safety.desc = "safe"`），三类现有卡片零改动即可显示首现简介。
- 后续可选 `brief.py pack/apply` 与 `profile-apply` **不再接收/生成首现检查点**（单章窗口 `[ch, ch]`）；只生成 50 章窗口生平概要与 profile 完整版 `desc`。
- 存量书按「先只迁 19 个目标角色」处理：凡人/蛊真人其余实体暂留现状，不强制全量重抽。

**非目标**

- 不改 `chapters` / `relations` / `foreshadows` 的抽取与校验。
- 不新增 `desc_scope` 等安全标记字段；首现简介与全书简介的区分由「是否存在首现检查点」承担。
- 不把 `entity_briefs` 注入页面为独立切片之外的形态；link 形态仍是 `atlas-web/entity_briefs.js`，单文件形态内嵌。
- 不扩展实体面板的「生平」时间轴到地点/概念（它们只有首现简介，直接显示在各自卡片/档案描述位）。
- 不对无生平的存量实体补生成首现简介。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| 分析期 `desc` 是全书视角且多批重写 | `contracts.py:44`「简短客观简介，全书视角，≤100 字」；`batch_template.md:23`「后期信息只写 desc / attrs / lore」；`merge/record.py::absorb` 后批非空 desc 覆盖前批；凡人 2161 个实体名 3812 条，韩立 168 条（114 种文本），南宫婉 18 条 | 分析期简介不是首现章内容，且重复抽取成本高 |
| 4.46.0 首现检查点只覆盖 19 个角色 | `design/scripts/20261227-brief-first-checkpoint.active.md`；`brief.py apply` 由 agent 后置补写；凡人 10、蛊真人 9 | 首现简介与全书简介两套口径并存；把首现检查点前移到分析期可统一 |
| 现有投影已能按生平概要覆盖简介 | `cutoff.py::filter_data`、`template/86-entitybriefs.feature.js::applyBriefDesc` | 首现简介进生平后，展示逻辑与 4.46.0 相同，无需新增标记或改投影口径 |
| `entity_briefs` 现只接受 character | `briefs/core.py::validate_checkpoints` 报 `brief_entity_not_character`；`EntityIndex` 只索引 `entities` | 三类域进生平需扩展实体解析、校验与 merge 映射 |
| 地点/概念卡片直接读 `desc` | `template/40-wiki-geo.js:174`（`it.desc`）、`:397`（`p.desc`）、`:220`（`renderLite`） | 投影需把三类生平概要回写到各自 `desc`，否则停写分析期 `desc` 后地点/概念页面空白 |
| `build_pack` 已支持首现检查点后的窗口对齐 | `briefs/core.py::build_pack` 识别单章窗口 `prev` 并回到 50 章对齐 | 4.46.0 的这段逻辑保留，仅首现检查点来源改为分析期 |
| 独立提及批次已有先例 | `out/mentions-NN.json` 与 `out/batch-NN.json` 同批号、可补跑、不阻塞 merge；`lint_batch.py` 与 `merge.py` 共用复查 | 首现简介走独立 `out/briefs-NN.json` 与现有仓库约定一致 |

事实与推断：首现简介依据首现批次 10 章而 `ch = first_ch`，因此 `coords` 只写 ≤ `first_ch` 的段落（或省略），放弃对批内后续事实的逐段引用；该取舍由用户 grill 拍板。

## 4. 方案

改动分五层：批次产出、lint、merge、生平校验与投影、文档与存量迁移。

1. **分析期产出 `out/briefs-NN.json`**
   - 与 `out/batch-NN.json` 同批号、同一分析步骤产出，只对**本批首次登场**的 `entities` / `places` / `concepts` 条目各写一条首现检查点：
     ```json
     {"briefs":[{"entity":"e_xxx","ch":12,"window":[12,12],"summary":"首现批次内的客观短介","coords":["ch12:p3"]}]}
     ```
   - 规则：`ch` 等于该条目的 `first_ch` 且落在本批章节区间内；`window = [ch, ch]`；`summary` 依据首现批次 10 章内已知信息、≤100 字、无回收期措辞；`coords` 只写 ≤ `ch` 的段落号或省略；**不写 `desc`**。
   - `out/batch-NN.json` 的 `entities` / `places` / `concepts` 契约移除 `desc` 字段；`batch_template.md` 同步。
2. **lint（`lint_batch.py`）**
   - 校验 `out/briefs-NN.json`：复用 `validate_checkpoints` 的核心规则（扩展至三类域），并额外校验 `ch == first_ch`、落在本批区间、`window == [ch, ch]`、同实体不重复、引用可解析；错误码进 `diagnostics.CODES`。
   - 批次里残留的 `desc` 报 warning（不阻塞），`merge` 统一清理，与 `desc_by_ch` 清理先例一致。
3. **merge（`merge/pipeline.py` + `merge/briefs.py` 新模块）**
   - 不再跨批合并 `desc`；`absorb()` 的 `desc` 分支与 `merge/record.py` 的跨批 `desc` 合并移除，旧字段清理处 pop 掉残留 `desc`（仅分析期产物；profile 写入的 `desc` 由书根 profile 记录单独维护，不受影响）。
   - 按批号读入全部 `out/briefs-NN.json`，按 `id_map` 重映射实体 id、按地点/概念既有 id 映射，合并进书根 `entity_briefs.json`（按 `(entity, ch)` 覆盖，保留 profile 记录），写出 `atlas/entity_briefs.json`（manifest 登记）。
   - `entity_briefs` 切片不再限 character。
4. **生平校验与投影**
   - `briefs/core.py`：`EntityIndex` 与 `ENTITY_FORMS` 扩展支持三类域；`validate_checkpoints` 去掉 `brief_entity_not_character`，改为「三类域引用可解析」；新增 `allow_first_checkpoint` 参数，`brief.py apply` / `profile-apply` 入口为 `False`（拒绝新增单章窗口首现检查点，错误码 `brief_first_checkpoint_reserved`），分析期入口为 `True`。
   - `build_pack` 保留 4.46.0 的首现检查点后 50 章对齐逻辑；文档说明首现检查点由分析期产出。
   - `cutoff.py::filter_data` 与 `template/86-entitybriefs.feature.js::applyBriefDesc` 的「按生平概要覆盖 `desc`」扩展到 `entities` / `places` / `concepts` 三类（各自域的 id 匹配检查点；`_text_safety.desc = "safe"`）；无检查点的条目按现有逻辑退回全书 `desc` + `unbounded`。
   - `profile-apply` 仍写 `entities[].desc` 完整版并保留检查点；`profile-pack` 的证据包不再把首现检查点当「需重写的对象」单独列出（它已是分析期事实）。
5. **存量迁移与文档**
   - 凡人/蛊真人只迁 19 个已有生平目标角色：按新批次口径复核/重写其首现检查点（仍 `ch = first_ch`、`window = [first_ch, first_ch]`、`coords ≤ first_ch`，summary 可参考首现批次 10 章），其余实体不动；两本书的 `desc`（含 10 个 profile 完整版）保留。
   - `contracts.py`、`schema.md`、`brief.md`、`batch_template.md`、`web-contract.md`、`docs/功能文档.md`、`docs/ARCHITECTURE.md`、`README.md`、`README_EN.md`、`CHANGELOG.md`、`VERSION` 同步；`design/scripts/20261227-brief-first-checkpoint.active.md` 转 SUPERSEDED 并注明被本方案替代。
   - 测试：先红后绿补 `briefs-NN.json` 校验/merge、三类域生平检查点、`apply` 拒绝首现检查点、三类域投影回写 `desc`、无新域老书逐字节不变等用例。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| 首现简介内容范围 | 依据首现批次 10 章（用户 grill） | 分析模型手边就是当批全文，10 章粒度与现有批次对齐 | 严格 ≤ `first_ch` 单章（更严但增加分析约束） |
| 首现检查点边界 | `ch = first_ch`、`window = [first_ch, first_ch]`，`coords ≤ first_ch` 或省略（用户 grill） | 沿用 4.46.0 投影与生平功能、零简介空白；放弃批内后续事实的逐段引用 | `ch = 批次末章`（最多 9 章空白）；放宽 `brief_future_coord`（改动校验） |
| 首现简介落点 | 三类域都进生平 `entity_briefs`（用户 grill） | 统一口径、复用现有投影；投影把概要回写三类 `desc` 供现有卡片读取 | 地点/概念仍用 `desc`（口径分叉） |
| 分析期 `desc` | 完全停写（用户 grill） | `desc` 回归完整版单一语义，消除 3812 条重复/全书简介抽取 | 保留简短 `desc` 兜底（两份简介并存） |
| 存量书 | 先只迁 19 个目标角色（用户 grill） | 验证新口径成本可控，不强制全量重抽 2161+ 实体 | 全量重抽两本书；完全不迁 |
| 批次文件形态 | 独立 `out/briefs-NN.json`，与 `mentions-NN.json` 同批号 | 沿用既有独立提及批次先例；主批次契约不动、可对已分析书补跑 | 并入 `batch-NN.json`（主批次变大、旧批次需重跑） |
| 后续可选职责 | 只写 50 章窗口生平概要与 profile 完整版 `desc`，拒绝新增首现检查点 | 避免首现简介双写与漂移 | 允许后置覆盖首现检查点 |

### 实现偏离与取舍

- **存量批次 `desc` 兼容**：方案原文要求 `absorb()` 移除 `desc` 合并并统一 pop 残留 `desc`。实现改为：只清理「同批号已存在 `out/briefs-NN.json`」的新式批次中残留的 `desc`；没有 `briefs-NN.json` 的存量批次保留既有 `desc` 合并与 `merge/record.py` 的别名独立记载判定。否则两本真实书 1956 / 2252 个实体及地点、概念的既有简介会被一次清空，违背「存量书其余实体暂留现状、`desc` 保留」与老书产物不变。
- **存量 19 个目标角色**：凡人 10 个、蛊真人 9 个首现检查点已存在于书根 `entity_briefs.json`，按新口径逐条复核（`ch = first_ch`、`window = [ch, ch]`、summary 17–47 字、无回收期措辞、`coords ≤ ch`）全部合规；未为旧批次补建 `out/briefs-NN.json`，避免触发上述残留 `desc` 清理影响同批其他条目。两本书 `desc` 与 profile 保留。
- **前端投影补充修正**：真实浏览器验收发现单文件形态的基础索引在功能模块回写概要之前建立，导致实体/地点/概念详情面板仍读旧 `desc`；已在 `86-entitybriefs.feature.js` 回写后调用 `rebuildIndexes()`（懒加载补拉路径同时 `resetSearchIndex()`）。另将 `00-foundation.js::textSafetyBadge` 改为只按 `_text_safety.desc` 提示，避免 `attrs` 全书视角把已安全的首现简介误标为「简介含全书信息」。

## 5. 影响范围、风险与回滚

- 影响：`scripts/novel_atlas/contracts.py`、`refs.py`、`diagnostics.py`、`lint.py`、`lint_batch.py`、`store.py`、`merge/pipeline.py`、`merge/record.py`、新 `merge/briefs.py`、`briefs/core.py`、`cutoff.py`、`template/00-foundation.js`、`template/86-entitybriefs.feature.js`、`scripts/batch_template.md`、`skills/novel-atlas/references/{brief,schema,web-contract,batch_template}.md`、`docs/{功能文档,ARCHITECTURE}.md`、`README.md`、`README_EN.md`、`CHANGELOG.md`、`VERSION`、`tests/`；数据侧凡人/蛊真人 19 个目标角色的首现检查点复核与两本书页面/demo 重建。
- 保持不变：50 章窗口滚动、`build_pack` 首现后窗口对齐、profile 完整版 ≤150 字与 `profile-apply` 原子写回、`chapters` / `relations` / `foreshadows` 契约、link 懒加载与单文件内嵌的分发方式。
- 主要风险：
  - 首现简介依据批次 10 章但 `ch = first_ch`，正文含 `ch` 之后信息且 `coords` 无法覆盖 → 用户已知取舍；`summary` 禁止回收期措辞，且 `validate` 剧透措辞检查保留。
  - 地点/概念停写 `desc` 后，老书无新域时页面不得空白 → 投影扩展到三类域，且无新域书逐字节不变由测试锁住。
  - `entity_briefs` 从 character 扩到三类域导致 `EntityIndex` 重名/别名冲突 → 三类域按各自 id 空间解析，引用只允许 id 或域内唯一正名，跨域同名报歧义。
  - 存量书 19 个目标角色检查点重写与 profile `desc` 共存 → 重写只动首现检查点，不碰 profile 与其他检查点。
- 回滚：回退对应提交；数据侧删除新写入的 `out/briefs-NN.json` 与书根首现检查点、恢复 `desc` 生成即可（旧批次与 profile 记录仍在）。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 单元 / 契约（先红后绿） | `.venv/Scripts/python.exe -m unittest discover -s tests -q`；新增 `tests/test_analysis_first_brief.py` 及迁移 `test_entity_briefs*` | 首现检查点落在 `first_ch` 且三类域可解析；后续可选拒绝新增首现检查点；三类卡片按进度显示首现概要且 `safe`；无新域书产物逐字节不变 | 通过。全量 1139 tests OK；覆盖 `briefs-NN` 合法/错误码、三类域解析/歧义、merge 汇总书根与 profile 保留、拒绝首现检查点、三类域投影与 JS/Python 一致性、存量无 briefs 书保留 `desc`、`brief.py show` 三类域名称 |
| 真实书回归 | 凡人 / 蛊真人 19 个目标角色复核首现检查点后 `merge.py`、`validate.py`、`build.py`；`brief.py show` / `project.py --cutoff` 抽查三类域 | 19 个角色首现概要与批次口径一致；地点/概念页面显示首现简介；无新增错误 | 通过。19 条（10+9）全部满足新口径且 `bad=[]`；两本书 `merge` 退出 0、`validate` 退出 0（错误 0；既有 warning 84/186）、`build` 成功并重建页面；合成三域书 `project.py --cutoff 18` 的 entity/place/concept 简介均为首现概要且 `desc` 状态为 `safe` |
| 真实渲染 | 无头 Chrome 重建后的 `demo/index.html` 与单文件页面，多 cutoff 检查实体/地点/概念卡片与生平区 | 首现起简介非空、无 `unbounded` 误标；控制台无异常 | 通过。`demo` cutoff 1 韩立、5 墨大夫、182 南宫婉的卡片/搜索/面板/生平均显示首现概要，cutoff 4 墨大夫锁定「第 5 章后解锁」，`exceptions: []`；单文件合成三域页 cutoff 14 隐藏、15/18 实体与 18 地点/概念卡片、搜索、详情/面板均显示首现概要且无「简介含全书信息」误标，`exceptions: []` |
| 全量与发布门禁 | `release_check.py`、`sync_* --check`、`output/fictional` `validate.py` / `build.py`、新装 skill 验证 | 全绿、版本与 skill 同步 | 通过。`release_check.py` OK（4.47.0）；`sync_version` / `sync_docs` / `sync_skills` 检查全 OK（skill 指纹 `b2fad46cd564`）；`output/fictional` `validate` 退出 0、`build` 成功；打包 4.47.0 zip 1.96 MB / 162 文件，解压后 `brief.py --help`、`lint_batch.py --help`、`validate.py --book output/fictional` 均通过 |

## 7. 决策记录

- 2026-12-27：用户提出「分析期只写首现简介，其他简介由后续可选弥补，后续可选别写首现简介」，先讨论方案。
- 2026-12-27 grill 第一轮（4 问）：
  1. 首现简介内容 → **依据首现批次 10 章**（未采用「严格 ≤ first_ch 单章」）。
  2. 安全识别 → 用户否决新增 `desc_scope` 标记，改为**首现简介写进生平 `entity_briefs`**，沿用现有功能。
  3. 完整版简介落点 → **`desc` 继续承载完整版简介**（由后续可选 `profile-apply` 写）。
  4. 覆盖范围 → **entities / places / concepts 三类都只写首现简介**。
- 2026-12-27 grill 第二轮（4 问）：
  1. 首现检查点边界 → **`ch = first_ch`，`window = [first_ch, first_ch]`，内容用批次 10 章、`coords ≤ first_ch` 或省略**；放弃批末章与放宽 `brief_future_coord`。
  2. 地点/概念落点 → **三类都进生平**，投影回写各自 `desc` 供现有卡片读取。
  3. 分析期 `desc` → **完全停写**，完整版只由 `profile-apply` 生成。
  4. 存量书 → **先只迁 19 个目标角色**，其余暂留现状。
