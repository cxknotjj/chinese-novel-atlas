# 人物生平与完整版介绍改为可选、按目标角色生成

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-26 |
| 所属模块 | scripts |
| 需求来源 | 用户 2026-12-26 原话：「把生平信息，完整版介绍的内容生成改成可选的，然后可以指定为那些角色生成这些信息。在小说分析阶段只需要保留人物相关的段落信息即可。」及后续四项拍板 |

## 1. 原始诉求

> 不如这样吧，把生平信息，完整版介绍的内容生成改成可选的，然后可以指定为那些角色生成这些信息。在小说分析阶段只需要保留人物相关的段落信息即可。你怎么看

用户确认的边界：

1. 分析期仍写简短 `desc`；
2. `mentions-NN.json` 只保留 character 实体的段落信息；
3. 目标角色支持 CLI `--entity` 可重复 + 书根 `bio_targets.json` 持久化名单；
4. 完整版介绍扩展现有 `entity_briefs.json` 存储。

## 2. 目标与边界

**目标**

- 分析期：批次 `desc` 只写简短客观简介（≤100 字）；`out/mentions-NN.json` 只记录 `character` 实体的段落坐标；不再要求在批次里写完整版人物介绍。
- 可选人物档案期：
  - 目标角色名单：书根 `bio_targets.json`（schema `bio-targets/1`，`entities` 数组，可写 id / 正派名）；`profile-pack --entity` 可重复传目标角色，`--save-targets` 可持久化名单；未指定命令行目标时读取该文件，不默认全量。
  - 生平信息：`brief.py pack/apply` 按目标角色生成 `entity_briefs` 50 章检查点（范围约束沿用既有 50 章窗口校验；应用时可校验目标名单）。
  - 完整版介绍：新增 `brief.py profile-pack` / `profile-apply`，按目标角色读取检查点与结构化资料生成人物介绍（沿用 `20261226-entity-desc-bio-intro` 的「身份定位 + 代表事迹 + 末句评价、≤150 字」规范），写回 `entity_briefs.json` 的 profile 记录，并在 `merge` 时覆盖 `entities[].desc`。
- `entity_briefs.json` 保持 JSON 数组，兼容两种记录：
  - 检查点：`{entity, ch, window, summary, coords?}`（原有）
  - 人物介绍：`{entity, desc}`（新增；不带 `ch/window/summary`）
  - `atlas/entity_briefs.json` 仍只导出检查点；profile 记录随 `merge` 写入 `entities[].desc`，不进页面 `entity_briefs` 切片。
- 整理既有数据：过滤旧 `mentions-*.json` / `atlas/entity_mentions.json` 里的非 character 实体；在 `bio_targets.json` 未建立时保持既有命令兼容。

**非目标**

- 不自动批量重写已有书所有角色简介；
- 不改 `desc_by_ch` 按进度投影、页面生平时间轴渲染；
- 不强制全量生成；未选中的角色保留分析期简短 `desc`，无检查点则不显示生平区。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| 分析期要求每个实体写全书视角 desc，人物还要求 ≤150 字完整版 | `scripts/batch_template.md` 第 7 条、`analyze.md` 第 205 行 | 批次阶段缺完整全书信息，且对全部实体成本高；应改为简短 desc + 可选后置完整版 |
| mentions 可记录任意实体 | `lint.py::check_mentions` 只校验引用可解析，不限 type；`batch_template.md` 提及文件规则未限 character | 需限制 `mentions-NN.json` 只记 character |
| `entity_briefs.json` 目前是检查点扁平数组 | `briefs/core.py::CP_KEYS`、`tests/test_entity_briefs.py` | 可扩展数组内第二种 `{entity, desc}` 记录，不改文件外层结构和 atlas 切片 |
| `brief.py` 只有 pack/apply/show；无完整版介绍入口 | `scripts/brief.py` | 新增 profile-pack/profile-apply 与 `bio_targets.json` |
| 凡人旧 mentions 含 item/org/creature | 清点 `output/凡人修仙传/atlas/entity_mentions.json` 8 行：character 5、item 1、org 1、creature 1 | 需要清理存量；lint 新规则会拒绝新非人物提及 |

## 4. 方案

1. **`scripts/novel_atlas/briefs/core.py`**
   - 新增常量 `TARGETS_FILENAME = "bio_targets.json"`、`TARGETS_SCHEMA = "bio-targets/1"`。
   - 新增记录拆分/合并：`split_brief_store`（检查点 / profile 分流）、`merge_profiles`、`serialize_brief_store`（检查点按 `(entity, ch)` 排序 + profile 按 entity 排序）。
   - `apply_briefs`：只合并检查点，保留已有 profile；写回 `atlas/entity_briefs.json` 只含检查点；如配置了目标名单，拒绝非目标实体（`brief_entity_not_target`）；校验检查点实体必须是 character。
   - 新增 `validate_profiles` / `apply_profiles`：校验 `{entity, desc}`、目标角色、character 类型、非空、≤150 字、无剧透词、无重复实体；原子写书根 `entity_briefs.json`（保留检查点）并把 `desc` 应用到 `atlas/entities.json` + manifest。
   - 新增 `read_bio_targets` / `write_bio_targets` / `resolve_target_ids` / `remap_profiles_for_merge` / `apply_profiles_to_entities` / `build_profile_pack`；`merge/pipeline.py` 读书根文件时拆出检查点与 profile，检查点走原 remap 写入 `entity_briefs` 切片，profile 按 `id_map` 重映射后覆盖 `entities[].desc`。
   - `validate_checkpoints` 增加 character 类型校验（仅作用于新 apply 输入，不破坏既有 root 数据）。
2. **`scripts/brief.py`**
   - 新增 `profile-pack`：`--entity` 可重复，支持 `--save-targets`；未给 `--entity` 时读取书根 `bio_targets.json`；输出目标角色的完整版介绍证据包（实体基础信息、全部检查点、关系、境界轨迹、attrs、lore、当前 desc），不调 LLM。
   - 新增 `profile-apply`：`--in` 读 profile 数组，校验并写回，输出与 `apply` 同形（`--json` 支持）。
   - `pack`/`show`/`apply` 帮助文案更新并检查目标名单；`apply` 仍只写检查点。
3. **分析期 mentions 只记 character**
   - `lint.py::check_mentions` 解析实体后校验类型；非 character 报 `mention_entity_not_character`。
   - `diagnostics.py::CODES` 登记新错误码；`merge/mentions.py` 聚合按 character id 过滤（防御旧数据）。
   - 更新 `contracts.py::MENTION_SECTION` 说明、`scripts/batch_template.md` 提及规则与第 7 条简短 desc 规范、`analyze.md` 流程指引。
4. **文档与测试**
   - 更新 `brief.md`（新可选流程、`bio_targets.json`、profile-pack/apply、混合记录格式）、`schema.md`（desc 简短 / 可选完整版、entity_briefs 混合记录）、`web-contract.md`、`analyze.md`、`README.md`、`docs/功能文档.md`、`docs/ARCHITECTURE.md`、`SKILL.md`。
   - 新增/扩展 `tests/test_entity_briefs.py`、`tests/test_entity_mentions.py`、`tests/test_contract_docs.py` 等：profile 校验/写回、profile 保留检查点、merge 覆盖 desc、目标名单限制、非人物 mentions 拒绝、文档生成块一致。
   - 版本 `4.41.0 → 4.42.0`，`CHANGELOG.md` 增补；`sync_docs.py --write`、`sync_version.py --write/--check`、`sync_skills.py --prune/--check`。
5. **存量数据**
   - `output/凡人修仙传/out/mentions-*.json` 与 `atlas/entity_mentions.json` 过滤非 character 条目；`output/蛊真人` 无 mentions 文件无需处理。
   - 保持既有 `entity_briefs.json` 检查点数据兼容（新字段只在生成新档案时出现）；不自动给既有书创建 `bio_targets.json`。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| 分析期简介 | 写简短客观 `desc`（≤100 字） | 用户拍板「1.写简短的」；保证卡片都有基础简介 | 不写 desc / 全量写完整版 |
| mentions 范围 | 只记 character | 用户拍板「2.按你说的」；索引更小、分析提示更简单 | 全实体提及 |
| 目标指定 | CLI `--entity` 可重复 + 书根 `bio_targets.json` 持久化 | 用户拍板「3. 按你说的」；支持增量 | 全量默认生成 |
| 完整版存储 | 扩展现有 `entity_briefs.json` 的数组记录 `{entity, desc}` | 用户拍板「4. 扩展现有 entity_briefs.json」；不新增文件 | 新增 entity_bios.json |
| 完整版字数 | ≤150 字，沿用「身份 + 代表事迹 + 末句评价」规范 | 延续已生效的 desc 规范 | 改回 100 字 / 取消评价 |
| 目标名单缺失 | 不限制（兼容旧数据） | 已有书没有该文件也能跑 | 强制要求先建名单 |

## 5. 影响范围、风险与回滚

- 影响：`briefs/core.py`、`briefs/__init__.py`、`merge/pipeline.py`、`merge/mentions.py`、`lint.py`、`diagnostics.py`、`contracts.py`、`scripts/brief.py`、`scripts/batch_template.md`、相关 references/docs、技能副本、测试、既有 6 本书数据的 mentions 清理与页面重建。
- 保持不变：`entity_briefs` 检查点 50 章契约与页面时间轴、`desc_by_ch` 投影、`attrs_by_ch` / `lore_by_ch`、`bio_targets.json` 未建立时的旧命令行为。
- 主要风险：旧 `entity_briefs.json` 与新的混合数组读取 bug → 单测覆盖混合记录 + merge 重跑；旧 mentions 非人物导致 merge 失败 → 清理存量并让 merge 按 character 过滤；`profile-apply` 原子性 → 失败不写书根与 atlas。
- 回滚：回退本次提交，旧数据文件保留检查点记录不受影响。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 单元 / 契约 | `python -m unittest tests.test_entity_briefs tests.test_entity_mentions tests.test_contract_docs -v` | profile 校验/写回、混合记录、目标名单、非人物 mentions 拒绝 | 通过：`tests.test_entity_briefs` + `tests.test_entity_mentions` 37 tests OK；contract/docs/diagnostics/cli 相关 107 tests OK |
| 全量回归 | `python -m unittest discover -s tests -v` | 全绿 | 通过：`python -m unittest discover -s tests -q` EXIT=0 |
| 真实书回归 | 清理 `output/凡人修仙传` mentions 后跑 `validate.py` / `build.py`，检查 demo 与页面 | 无错误，页面与 demo 可重建 | 通过：清理 38 个 mentions 文件 69 条非人物条目、`entity_mentions` 8→5 行；`validate.py` 0 错 40 警；`build.py` 成功；demo 临时重建与现有 `demo/` 无差异 |
| 重装验证 | `sync_skills.py --check`、`sync_version.py --check`、skill 副本 `brief.py --help` | 同步一致，新子命令可见 | 通过：`sync_skills --check`（指纹 `61bb4c9bd6ff`）、`sync_version --check`（4.42.0）、`sync_docs --check` 均 OK；skill 副本 `brief.py --help` 含 `profile-pack` / `profile-apply` |

## 7. 决策记录

- 2026-12-26：用户提出把生平与完整版介绍改为可选、按角色指定，并只在分析期保留人物段落信息；口头确认四项：1 简短 desc、2 mentions 只 character、3 CLI --entity 可重复 + bio_targets.json、4 扩展现有 entity_briefs.json。
- 2026-12-26：书面自审（未经逐项确认）：完整版介绍沿用 `20261226-entity-desc-bio-intro` 规范并在 profile-apply 严格校验 ≤150 字/无剧透词；既有未建 bio_targets.json 的书不强制名单；旧涉及非人物 mentions 做数据清理。
- 2026-12-26：实现细节拍板：profile 记录为 `{entity, desc}`（无额外字段，存书根 `entity_briefs.json` 数组，atlas 切片仍只导出检查点）；`bio_targets.json` 写解析后的角色 id；未配置名单时保持旧命令兼容；分析期 desc 简短规范与完整版规范分别落在批次模板与 `brief.md` profile 段。
