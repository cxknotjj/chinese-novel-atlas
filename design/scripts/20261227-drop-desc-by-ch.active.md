# 取消 desc_by_ch：简介改取最近一条生平概要，不再生成按章简介快照

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-27 |
| 所属模块 | scripts |
| 需求来源 | 用户 2026-12-27 原话：「干脆取消掉desc_by_ch，显示直接用生平的摘要替代desc_by_ch，也就是A。并且以后也不再生成desc_by_ch。」 |

## 1. 原始诉求

> 干脆取消掉desc_by_ch，显示直接用生平的摘要替代desc_by_ch，也就是A。并且以后也不再生成desc_by_ch。

4.39.0 把生平检查点改成纯 50 章叙事概要后，4.43.0 又让 `desc_by_ch` 与完整版 `desc`、生平检查点一起由 `profile-apply` 从同一批证据生成，导致同一段话在「简介」和「生平」两处各写一遍（韩立 `desc_by_ch["2400"]` 与生平最后一条仅差两字）。用户在 A/B/C 三个方案中选了 A：删掉 `desc_by_ch` 这个字段，简介直接取最近一条生平概要；今后也不再生成。

## 2. 目标与边界

**目标**

- 实体面板的「简介」在阅读进度 cutoff 下取「`entity_briefs` 中 `ch ≤ cutoff` 的最后一条 `summary`」；该实体有生平但 cutoff 早于第一条时简介为空串（安全态）。
- 没有生平检查点的实体退回全书视角 `desc`，沿用 `_text_safety=unbounded` 打标（与今天没有 `desc_by_ch` 的实体一致）。
- `desc_by_ch` 从数据、生成、投影、展示、校验、文档中全部移除：`merge` 不再产出该字段（存量批次/atlas 里的残留不进产物），`profile-apply` 不再接收，Python `filter_data` 与浏览器 `cutForReader` 同口径。
- 浏览器与 Python 投影继续逐字段一致（`test_reader_cut_js.py` 锁住）。

**非目标**

- 不改 `attrs_by_ch` / `attrs.rules.json`（属性键治理与按章快照保持 4.40.0 不变）。
- 不改生平检查点的 50 章窗口契约、`entity_briefs` 切片形态与生平时间轴渲染。
- 不改 `desc` 的 150 字上限与 `profile-apply` 的 `desc` / `briefs` 校验。
- 不新增「按进度简介」的替代存储；不为存量 883 个无生平的实体补生成生平（后续按 `bio_targets.json` 逐步生成）。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| 简介与生平文案几乎逐字相同 | 凡人 `entities.json` 韩立 `desc_by_ch["2400"]` vs `entity_briefs.json` ch=2400 `summary` | 4.43.0 同源生成导致重复，用户要求取消 `desc_by_ch` |
| 覆盖面不同 | 凡人 1956 实体中 893 个有 `desc_by_ch`（character 440 / item 204 / creature 164 / org 85），places 358、concepts 641；只有 10 个实体有生平 | 删掉后 883 个无生平实体简介退回全书视角 `desc` 并打 `unbounded` 标；这是用户已知的取舍 |
| 投影规则集中在两处 | `scripts/novel_atlas/cutoff.py::_text_at` / `template/00-foundation.js::textAt`，`test_reader_cut_js.py` 用 node 跑 JS 与 Python 对齐 | 展示改动必须双端同改，否则冻结副本与页面分叉 |
| 已有旧字段清理先例 | `merge/pipeline.py` 第 243 行清理 `desc_safe` / `attrs_safe` | `desc_by_ch` 走同一处清理，存量批次残留不进产物 |

事实与推断：删掉 `desc_by_ch` 后 `validate.py` 的「剧透」警告数量会上升（原先被 `desc_by_ch` 压住的实体 desc 会开始告警）；这是诚实反映现状，不额外压警告。

## 4. 方案

1. **投影（Python `scripts/novel_atlas/cutoff.py`）**
   - `_text_at` 去掉 `field == "desc"` 的 `*_by_ch` 特例，只保留通用的按章表逻辑（现仅 `attrs_by_ch` 使用）。
   - `filter_data` 在实体循环前从 `data["entity_briefs"]` 建 `brief_last`（每个实体 `ch ≤ cutoff` 的最大章 `summary`）与 `brief_ids`；实体投影后：在 `brief_ids` 里的实体 `desc = brief_last 的 summary 或 ""`，`_text_safety.desc = "safe"`；不在的实体保持 `_apply_text_policy` 的结果（`desc` + `unbounded`）。
2. **投影（前端 `template/00-foundation.js`）**
   - `textAt` 同样去掉 `desc` 特例。
   - `cutForReader` 在实体 map 前从 `full.entity_briefs` 建同样两份表，`safeCopy` 之后按同一规则覆写 `x.desc` 与 `x._text_safety.desc`；`_structure_only` 祖先桩的字段清理列表去掉 `desc_by_ch`。
3. **停止生成与接收**
   - `merge/pipeline.py` 旧字段清理处 `item.pop("desc_by_ch", None)`（覆盖 entities / places / concepts）。
   - `merge/record.py` 去掉 `desc_by_ch` 的跨批合并。
   - `briefs/core.py`：`PROFILE_KEYS` 去掉 `desc_by_ch`；删除 `validate_profiles` 的 `desc_by_ch` 校验分支（再传该字段按 `profile_extra_fields` 报错）；`merge_profiles` / `remap_profiles_for_merge` / `apply_profiles_to_entities` 不再读写该字段；`build_profile_pack` 的 `entity` 不再带 `desc_by_ch`。
   - `scripts/brief.py` 帮助与输出文案同步。
4. **校验与提示**
   - `lint.py`：`entity_desc_spoiler` 不再以「有没有 `desc_by_ch`」为条件，desc 含回收期措辞即警告（批次里没有生平，无法豁免）。
   - `validate/schema.py`：改为「desc 含回收期措辞且该实体没有生平检查点」才警告（有生平的实体简介会被概要替代）。
   - `diagnostics.py`：`entity_desc_spoiler` 文案改为「实体 desc 含剧透词」。
5. **数据迁移**
   - `output/凡人修仙传`、`output/蛊真人` 书根 `entity_briefs.json` 的 profile 记录删掉 `desc_by_ch`；重跑 `merge.py` 让 atlas 不再带 `desc_by_ch`（`out/batch-*.json` 作为原始输入不动）。
   - 重建两本书页面与 `demo/`（凡人 link + 背景图）。
6. **文档与版本**
   - `skills/novel-atlas/references/brief.md`、`schema.md`、`batch_template.md`、`docs/功能文档.md`、`docs/ARCHITECTURE.md`、`README.md`、`README_EN.md` 去掉 `desc_by_ch` 并写明「简介取最近一条生平概要」。
   - `CHANGELOG.md` 4.45.0 一节、`VERSION`、`sync_version.py --write`、`sync_docs.py --write`、`sync_skills.py`。
7. **测试**
   - `test_projection.py` / `test_reader_cut_js.py`：`desc_by_ch` 用例改为生平派生简介用例（有生平取 ≤cutoff 最后一条、首条前为空串、无生平退回 desc + unbounded、双端一致）。
   - `test_entity_briefs.py`：删 `desc_by_ch` 相关断言，补「profile 带 `desc_by_ch` 报 `profile_extra_fields`」「merge 清理存量 `desc_by_ch`」。
   - `test_lint_early_guards.py` / `test_p0_p1_fixes.py` / `test_entity_briefs_web.py`：同步断言。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| 简介来源 | 生平检查点 `summary`（≤cutoff 最后一条） | 用户选定方案 A；一份文本两处展示 | 保留 `desc_by_ch` 只停生成（仍是两份数据） |
| 无生平实体 | 退回 `desc` + `unbounded` 打标 | 与今天没有按章文本的实体一致，不新增兜底存储 | 为 883 个实体补生成生平（超出本次范围） |
| 存量数据 | `merge` 统一清理 `desc_by_ch`，书根 profile 记录同步删键 | 与 `desc_safe`/`attrs_safe` 清理先例一致；atlas 与书根不漂移 | 保留字段只停用（契约与文档仍要写两套） |
| 批次里再写 `desc_by_ch` | 静默不进产物，`profile-apply` 显式报错 | 批次是旧输入，容忍；profile 是现行入口，明确拒绝 | 两处都报错（会让存量批次 lint 失败） |

## 5. 影响范围、风险与回滚

- 影响：`cutoff.py`、`merge/pipeline.py`、`merge/record.py`、`briefs/core.py`、`brief.py`、`lint.py`、`validate/schema.py`、`diagnostics.py`、`template/00-foundation.js`、`batch_template.md`、references / docs / README、测试、两本书数据与页面、`demo/`。
- 保持不变：`attrs_by_ch`、`entity_briefs` 切片与生平时间轴、`desc` / `briefs` 校验、`profile-apply` 原子写回。
- 主要风险：无生平的 883 个实体简介在早进度显示全书视角 `desc`（有剧透）→ 由 `unbounded` 徽标提示；双端投影不同口径 → `test_reader_cut_js.py` 覆盖；忘记清理书根 profile → 重跑 `merge` 会写回旧 `desc_by_ch`，清理脚本与 merge 清理双保险。
- 回滚：回退本次提交即可；`desc_by_ch` 原始数据仍在 `out/batch-*.json` 与 git 历史，重跑 `merge` 可恢复。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 单元 / 契约 | `python -m unittest tests.test_projection tests.test_reader_cut_js tests.test_entity_briefs tests.test_entity_briefs_web tests.test_lint_early_guards tests.test_p0_p1_fixes` | 生平派生简介、双端一致、profile 拒收 `desc_by_ch`、merge 清理 | 通过：73 tests OK（新增 `test_brief_summary_replaces_desc_by_progress`、`test_brief_summary_switches_by_progress`、`test_filter_data_cuts_briefs_and_uses_summary_as_desc`；`profile_apply` 带 `desc_by_ch` 报 `profile_extra_fields`；JS `applyBriefDesc` 与 Python 同口径） |
| 全量回归 | `python -m unittest discover -s tests -v`；`release_check.py`；`sync_* --check` | 全绿 | 通过：Ran 1124 tests OK；`release_check.py` 通过 4.45.0；`sync_version` / `sync_docs` / `sync_skills --check` 全 OK（指纹 459affdb1a07）；样例书 `validate.py` 通过（2 警告）、`build.py` 成功 |
| 真实书回归 | 凡人 / 蛊真人书根 profile 清理后 `merge.py`、`validate.py`、`build.py`；检查 atlas 无 `desc_by_ch`、韩立简介随 cutoff 变化 | 韩立 cutoff 50/900/2411 简介分别为对应生平概要；无生平实体退回 desc + unbounded；页面重建成功 | 通过：两本书 profile 记录清理 11 条并重跑 merge；凡人 atlas 中 entities/places/concepts/realms 的 `desc_by_ch` 均 0（原 893/358/641/0）；`validate` 通过（94 警告，含 44 条「剧透」）；浏览器实测 demo 与单文件韩立 cutoff 10/50/300/900/2411 简介为空/第 50 章概要/第 300 章概要/第 900 章概要/第 2400 章概要（与生平最后一段同文），无生平的齐云霄显示全书视角 `desc` + 「简介含全书信息」，控制台 0 异常；两本书页面与 demo 重建成功（demo 639.0 KB） |
| 重装验证 | `sync_skills.py` 后以新用户视角跑 `brief.py --help`、`validate.py`、`build.py` | 命令可用、文档无 `desc_by_ch` 残留 | 通过：`pack_skill.py` 打包 1.95 MB / 160 文件，解压到 `.tmp/fresh-skill` 后 `brief.py profile-apply --help` 可用、`validate.py --book output/fictional` 通过；打包副本仅 `viewer.js` 保留一行 `delete x.desc_by_ch`（清理旧字段） |

## 7. 决策记录

- 2026-12-27：用户拍板选 A——取消 `desc_by_ch`，简介用生平摘要替代，以后不再生成。
- 2026-12-27：书面自审（未经逐项确认）：无生平实体退回 `desc` + `unbounded`（不为 883 个实体补生成生平）；存量 `desc_by_ch` 由 `merge` 统一清理、书根 profile 记录同步删键；批次里残留的 `desc_by_ch` 静默不进产物，`profile-apply` 再传则报 `profile_extra_fields`。
- 2026-12-27：实现偏离——简介派生逻辑最初写在 `00-foundation.js::cutForReader`，触发「无 `entity_briefs` 的书页面不得出现该域」契约（`test_entity_briefs_web`），改为放进 `86-entitybriefs.feature.js` 的包装层与 `BRIEF_PURE` 纯函数块，基础模板只删 `desc_by_ch` 特例、保留 `delete x.desc_by_ch` 清理旧字段；`filter_data` / `_apply_text_policy` 同步 pop 掉 `desc_by_ch`，投影产物不再携带该键。
