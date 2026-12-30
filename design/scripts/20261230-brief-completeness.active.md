# 首现简介完整性校验：缺失首现 brief 报 error（bug #96）

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-30 |
| 所属模块 | scripts |
| 需求来源 | 用户 2026-12-30：「假设我已经为老书补成正常产物形态，那该如何决策96」→ 选定 B（缺失报 error）并按本文口径执行 |

## 1. 原始诉求

> 假设我已经为老书补成正常产物形态，那该如何决策96
>
> 那就按照这个先写方案

背景：`out/briefs-NN.json` 是分析期正常产物（本批首次登场的 entities / places / concepts 各一条首现检查点，`ch == first_ch`、`window == [ch, ch]`、`summary ≤100 字`）。从 4.47.0 起分析期批次不再写 `desc`，首现简介是三类域条目“有简介”的唯一常规来源。当前 `check_brief_batch` 只校验“已给出的 brief 是否合法”，不核对“该写的有没有写”；`briefs-NN.json` 整份缺失时更不会检查，导致漏写条目在 lint / merge 全 0 告警、页面与投影里简介静默丢失（bug #96）。老书（凡人 / 蛊真人 / 遮天）在补数据前没有 briefs 文件；用户会先把老书补齐成正常产物形态，再启用严格校验。

## 2. 目标与边界

**目标**

- 完整性校验：每个 `batch-NN` 章段内首次登场的条目（`first_ch` 落在 `[(NN-1)*10+1, NN*10]`），都必须在 `out/briefs-NN.json` 有对应首现检查点；缺失报 **error**（新错误码 `brief_missing_checkpoint`），`lint_batch --batch briefs-NN`、`lint_batch --all`、`merge.py` 合并前复查三处一致拦截。
- 目标条目按**全书去重后**的 `first_ch` 归批（`batch_of_chapter(first_ch)`），并让 `check_brief_batch` 用全书索引解析条目：老书里“后面批次才写进批次文件、但 `first_ch` 在更早章段”的条目，可以在 `first_ch` 所属批次的 `briefs-NN.json` 里补写首现简介（现规则会报 `brief_not_first_ch` 拒绝）。
- 老书兼容口径：整本书没有任何 `briefs-NN.json` 且批次里仍有残留 `desc` → 视为 legacy 书，跳过完整性校验、保留旧 `desc` 合并行为（现有 `test_legacy_book_without_briefs_keeps_desc_unchanged` 与未补数据的老书不受影响）；一旦书里出现任一 `briefs-NN.json`，或书里没有残留 `desc`（新式书），即启用严格完整性校验。
- 文档、错误码生成块、测试、`bug.md` #96 关闭、版本 4.53.0 同步。

**非目标**

- 不改 `summary` 质量判定（只要求存在且合法：非空、≤100 字、无剧透词），不改 `window`/`coords`/引用解析规则。
- 不检查 50 章生平检查点与 profile（那是 `brief.py` 的职责）。
- 不替老书生成 brief 数据（用户另行安排 agent 补齐）。
- 不把缺失 brief 的批次“自动补空 summary”蒙混过关。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| 只校验已给条目 | `lint.py::check_brief_batch`（约 774 行）遍历 `doc["briefs"]`；不比对批次条目与 brief 覆盖关系 | 漏写条目不会报错 |
| 缺整份文件不会检查 | `lint_batch.py --all` 只遍历 `brief_batch_files()` 扫到的文件；`briefs-NN.json` 不存在时循环里没有这一批 | 整批漏写也不报错 |
| merge 同样只复查已有文件 | `merge/pipeline.py` 只对 `brief_docs` 跑 `_briefs_lint`；无文件即不校验 | 合并静默通过 |
| 未来条目不能补在早批次 | `check_brief_batch` 的 `info` 来自 `entries = collect_brief_entries(pairs, upto=bnum)`；老书 383/4026（凡人）、213/3855（蛊真人）个唯一条目的 `first_ch` 所属批次早于它首次写进批次文件的批次 | 不放松解析口径，这些条目永远无法补首现简介 |
| 老书规模 | 凡人 245 批 / 4,249 条目标、蛊真人 229 批 / 4,430 条、遮天 10 批 / 145 条，均 0 个 briefs 文件；凡人 245 批仍有残留 desc | 老书必须靠 legacy 口径兼容，补完数据后自动进入严格校验 |
| 契约文档已要求“每条都写” | `brief.md` §1.5、`analyze.md` 第 3 步、`schema.md` 首现简介批次表 | 缺的是校验落地，不是契约变更 |

## 4. 方案

### 4.1 目标条目与归批（单一源）

在 `novel_atlas/brief_batches.py` 新增：

- `brief_targets(batches)`：对全部批次里的 entities / places / concepts 按 id（缺 id 用派生 id）去重，`first_ch` 取最早有效正整数，返回 `{batch_index: [entry, ...]}`（`batch_index = batch_of_chapter(first_ch)`），条目带 `id / name / first_ch / _domain`。`first_ch` 缺失或非正整数的条目不入目标（由批次字段校验负责报错）。
- `group_brief_targets(entries)`：对已收集的全书条目（`collect_brief_entries(batches)` 的结果）归批；`brief_targets(batches)` 只是它的一层包装，`brief_targets_for(entries, batch_index)` 取单批目标（`entries` 为全书收集结果，不再重复收集）。
- 复用 `batches.batch_of_chapter`（每批 10 章）。

### 4.2 `check_brief_batch` 改动（`lint.py`）

- `entries` 改传**全书** `collect_brief_entries(pairs)`（不再 `upto=bnum`）：条目按 id 建 `info_by_id`，`briefs[].entity` 解析到条目后校验 `ch == first_ch`、`window == [ch, ch]`、`ch` 落在 `batch_index` 章段内（`brief_out_of_batch` 保留）；删除“不在截至 batch-N 条目里”的分支（该限制被全书索引取代）。
- 新增 `check_brief_missing(entries, batch_index, records=None)`：按 `brief_targets_for(entries, batch_index)` 计算本批目标，目标中未覆盖的聚合为一条 error（文案由 `_missing_brief_msg` 生成）：
  - 错误码 `brief_missing_checkpoint`，文案形如 `本批首现条目缺少首现简介 3 条（写进 out/briefs-03.json）：甲修(e_jia)、甲山(p_shan)、甲功(c_gong)`，超过 5 条时列前 5 条 + `等 N 条`。
  - 整份文件不存在时同样输出 `brief_missing_checkpoint`，文案为 `out/briefs-03.json 不存在，缺 N 条首现简介：…`（`_missing_brief_msg(..., file_missing=True)`）。
- 兼容判定函数 `is_legacy_brief_book(batches, has_briefs)`：`has_briefs` 为 False（书里没有任何 briefs 文件）且 批次实体/地点/概念中存在非空 `desc` → True（跳过完整性校验，只保留对已有 brief 文件的校验；旧书行为不变）。否则 False（严格校验）。

### 4.3 入口接入

- `lint_batch.py --all`：
  - 已有 briefs 文件按 4.2 校验（`entries` 传全书收集结果）；
  - 对没有 briefs 文件但 `brief_targets_for` 非空的批号，若 `not is_legacy_brief_book`，调用缺失校验输出 `brief_missing_checkpoint`；
  - 错误计入 `all_errors`，退出码非 0。
- `lint_batch.py --batch briefs-NN`：同样传全书 entries，调用 `check_brief_batch`；缺条目时当场报 error 方便 agent 补写。`--batch batch-NN` 不检查 brief（保持先写主批次再写 briefs 的顺序）。
- `merge.py` 合并前复查：已有 brief 文件校验改为全书 entries；并对所有缺 briefs 文件且有目标的批次（非 legacy）追加 `brief_missing_checkpoint` 到 `problems`，有 error 拒绝合并（现有 `--allow-lint-errors` 行为不变）。
- `diagnostics.py` 新增 `"brief_missing_checkpoint": (LEVEL_ERROR, "本批首次登场条目缺少首现简介")`，`sync_docs.py --write` 更新 `error-codes.md`。

### 4.4 文档

- `references/brief.md` §1.5：明确完整性要求（每批 `first_ch` 落在本批章段的条目都必须有检查点；缺条目/缺整份文件 lint 报 `brief_missing_checkpoint` error，merge 拒绝合并）；老书兼容口径（无任何 briefs 文件且仍有残留 desc 才视为 legacy；一旦有任一 briefs 文件或新式无 desc 批次即严格）；补写口径：老书条目按 `first_ch` 所属批次写进对应 `briefs-NN.json`，不要求该条目首次写进批次文件的批次相同。
- `references/analyze.md` 第 3 步：lint 报错项补 `brief_missing_checkpoint`，写每批 `briefs-NN.json` 时须覆盖本批全部首现条目；`--all` 归口会查缺。
- `references/schema.md` 首现简介批次小节：补“每批首现条目全覆盖、缺失报 error”。
- `bug.md` #96 移除（已修）。

### 4.5 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| 缺失等级 | error（阻断 lint 与 merge） | 用户拍板；与 `attrs_key_undeclared` 一致，契约在批次阶段硬拦截 | warning 拖着 |
| 判定范围 | 全书去重条目按 `first_ch` 归批 | 首现简介属于 `first_ch` 所在章段；避免重复条目/后写条目干扰 | 按每个批次文件里出现的条目判 |
| 条目解析索引 | 全书索引（去掉 `upto=bnum` 限制） | 老书 383 条 `first_ch` 早于写入批次的条目可正常补在首现章段批次 | 保留原限制（这些条目永远补不了） |
| 老书兼容 | 无任何 briefs 文件且仍有残留 desc → legacy 跳过；否则严格 | 不破坏未补数据老书与现有 legacy 测试；补完后自动严格 | 无条件严格（未补老书全挂）；或全局开关（额外配置） |
| 缺整份文件 | 与缺条目同码 `brief_missing_checkpoint`，文案区分 | 一个错误码、一个修法（补 briefs-NN.json） | 新增独立错误码 |

## 5. 影响范围、风险与回滚

- 影响：`scripts/novel_atlas/lint.py`、`brief_batches.py`、`diagnostics.py`、`scripts/lint_batch.py`、`scripts/novel_atlas/merge/pipeline.py`、`skills/novel-atlas/references/{brief,analyze,schema,error-codes}.md`、`tests/test_analysis_first_brief.py`（及新增用例）、`bug.md`、`VERSION`、`CHANGELOG.md`、skill 副本。
- 保持不变：`briefs-NN.json` 字段契约、merge 汇总映射、投影三档、`brief.py` 检查点逻辑。
- 风险：新书/补完数据的老书若某批漏写 briefs-NN 会被 lint/merge 拦下 → 这是预期；legacy 判定依赖“批次有残留 desc”，若老书已清掉 desc 又没 briefs 会被当新书报错（需先补 briefs，符合用户已定的“先补成正常产物形态”）；`check_brief_batch` 去掉 `upto` 限制后，测试 `test_batch_range_and_future_entry_checks` 的预期需同步更新（`e_late` 只报 `brief_out_of_batch`，不再报 `brief_not_first_ch`）。
- 回滚：单次提交回滚；无数据迁移、无产物格式变化。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 单元 / 契约（先红后绿） | `python -m unittest tests.test_analysis_first_brief`：缺条目报 `brief_missing_checkpoint`；缺整份文件报错；本批无目标不报错；legacy 书（无 briefs + 有 desc）不报错；新书无 desc 无 briefs 报错；`first_ch` 归批与全书索引（后写条目可补在首现章批）；`--batch briefs-NN` / `--all` / merge 拒绝缺 brief 批次 | 新错误码与行为符合方案；旧用例迁移后全绿 | 通过：`test_analysis_first_brief` 22 项通过（新增 `test_late_recorded_entry_can_get_brief_in_first_ch_batch`、`test_missing_checkpoints_reported`、`test_no_targets_no_missing_error`、`test_missing_brief_file_reports_error`、`test_lint_batch_briefs_reports_missing_entry`、`test_lint_all_reports_missing_briefs_file`、`test_lint_all_legacy_book_without_briefs_passes`、`test_merge_rejects_missing_briefs_file`；迁移 `test_batch_range_and_future_entry_checks`）；`test_entity_briefs` + `test_entity_mentions` 49 项通过（测试书按 legacy 口径补 `desc` / 补 `briefs-01.json`） |
| 全量 | `python -m unittest discover -s tests -q` | 全绿 | 通过：Ran 1191 tests，OK（186.8s） |
| 样例书 | 现有 `output/凡人修仙传`（已补/未补 briefs 两种状态按 legacy 口径验证）；新式样书 `lint --all` / `merge` 0 error；删掉一条 brief 复现报错 | 未补老书仍可通过；删条目/删文件被 error 拦截 | 新校验已生效；用户补的三本样例书 `briefs-NN.json` **未通过**：凡人 241 error（`brief_missing_checkpoint` 152 / `brief_not_first_ch` 89）、蛊真人 236（46 / 190）、遮天 2（1 / 1）。原因：补写数据只覆盖了部分条目，且有些 `ch` 写成条目后写批次的章号而非 `first_ch`；需按「全书去重 `first_ch` 归批全覆盖」重补，书根 `entity_briefs.json` 已有首现检查点的条目也要原样抄进对应 `briefs-NN.json`。属本地数据问题，代码未改数据 |
| 门禁 | `release_check.py`、`sync_version.py --check`、`sync_skills.py --check`、`sync_docs.py --check`、`tests.test_design_docs`、`tests.test_bug_ledger` | 全绿、版本 4.53.0 同步、#96 行已移除 | 通过：`sync_docs --check` / `sync_version --check`（4.53.0）/ `sync_skills --check`（指纹 a7270fdea6f0）/ `release_check.py` 均 OK；`test_design_docs`、`test_bug_ledger` 含在全量测试中通过 |

## 7. 决策记录

- 2026-12-30：用户确认选 B（缺失报 error），判定口径为“`batch-NN` 章段内 `first_ch` 的条目必须在同批号 `briefs-NN.json` 有检查点”，挂在 `lint --batch briefs-NN` / `lint --all` / `merge` 三处。
- 2026-12-30：书面自审（未经额外确认）：① 目标按全书去重条目 `first_ch` 归批；② 条目解析改用全书索引，解决老书“后写条目、早 `first_ch`”补写问题（现有 `test_batch_range_and_future_entry_checks` 相应迁移）；③ 老书 legacy 判定为“无任何 briefs 文件且批次仍有残留 desc”，其余情况严格。
- 2026-12-30：实现偏离（已回写 §4）：① 归批逻辑拆成 `group_brief_targets(entries)`，供 `brief_targets(batches)` 与 `brief_targets_for(entries, batch_index)` 共用，避免 `brief_targets_for` 重复收集全书条目；② `check_brief_file_missing` 未单独成函数，改为 `check_brief_missing(entries, batch_index)` + `_missing_brief_msg(..., file_missing=)`，缺条目与缺整份文件共用同一覆盖算法与错误码；③ `is_legacy_brief_book(batches, has_briefs)` 第二个参数收 `has_briefs` 布尔而非 `brief_docs`，调用方（lint / merge）已各自持有文件列表；④ `check_brief_batch` 覆盖记录改为 `covered.add((eid, ch))`，缺失集合按 `(str(id), first_ch)` 比对。
