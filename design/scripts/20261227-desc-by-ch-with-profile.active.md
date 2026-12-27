# desc_by_ch 纳入人物档案脚本生成，与完整介绍、生平一起写回

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-27 |
| 所属模块 | scripts |
| 需求来源 | 用户 2026-12-27 批注：「把desc_by_ch也让他用脚本生成吧，生成的时候跟完整介绍，生平一起被生成。」 |

## 1. 原始诉求

> 把desc_by_ch也让他用脚本生成吧，生成的时候跟完整介绍，生平一起被生成。

当前 `desc_by_ch` 由抽取 agent 在 `out/batch-NN.json` 里手写，`brief.py` 只生成 `entity_briefs` 检查点，`profile-apply` 只写完整版 `desc`。用户希望 `desc_by_ch` 改由人物档案脚本流程生成，并与完整版人物介绍、生平检查点在同一次生成/写回中完成。

## 2. 目标与边界

**目标**

- `brief.py profile-pack` 证据包补齐 `desc_by_ch` 生成所需资料：实体信息（含 `first_ch`）、全部生平检查点（含 `window` / `summary` / `coords`）、当前已有 `desc_by_ch` 参考、`attrs` / `lore` / `power_history` / `relations`。
- `brief.py profile-apply` 输入扩展为每人一条记录：
  `{entity, desc, desc_by_ch?, briefs?}`
  - `desc`：完整版人物介绍（沿用 ≤150 字、character、目标名单、无回收期措辞校验）；
  - `desc_by_ch`：按章人物简介快照对象；校验 key 为正章号、不得早于实体 `first_ch`、不得超总章数、值非空且不含回收期措辞，按章号排序；
  - `briefs`：可选生平检查点数组，复用 `validate_checkpoints` 校验，实体必须与当前记录一致，按 `(entity, ch)` 合并进 `entity_briefs`；
  - 一次 `profile-apply` 原子写回书根 `entity_briefs.json`（检查点 + profile 记录 `{entity, desc, desc_by_ch?}`）与 `atlas/`（实体 `desc`、`desc_by_ch` 与 `entity_briefs` 检查点切片），任一失败不写任何文件。
- `merge.py` 读书根 profile 记录时同时保留并重映射 `desc_by_ch`，覆盖写入 `entities[].desc_by_ch`；`apply_briefs` 保留已有 profile 及其 `desc_by_ch`。
- 分析期批次模板不再要求手写 `desc_by_ch`，说明改由后置人物档案步骤生成；批次里已有的原生 `desc_by_ch` 仍兼容展示。
- 文档、测试、skill 副本同步；龙公示例的 `desc_by_ch` 从 `batch-197.json` 迁入书根 profile 记录并重建页面验证。

**非目标**

- 不把 50 章生平证据包合并成一次大 pack（大书窗口多、上下文过大）；生平证据仍由 `brief.py pack` 滚动生成，`profile-apply` 接受并一次写回生成的 `briefs`。
- 不改展示规则（已实现 `desc_by_ch` 快照到最后键后切完整 `desc`）。
- 不批量重写存量书的 `desc_by_ch`。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| `desc_by_ch` 目前靠批次手写 | `scripts/batch_template.md` 第 7 条；`brief.py` 无写入入口 | 需要扩展 profile 流程生成与校验 |
| profile 只存 `{entity, desc}` | `briefs/core.py` `PROFILE_KEYS`、`merge_profiles`、`apply_profiles_to_entities` | 需扩展 profile 记录携带 `desc_by_ch`，并在 apply/merge 写回实体 |
| 展示规则已按 `desc_by_ch → desc` 实现 | `cutoff._text_at`、`template/00-foundation.js::textAt`、`20261227` 前序提交 `08e72aa` | 本方案只补生成侧，不改展示 |
| 龙公示例的 `desc_by_ch` 目前写在批次里 | `output/蛊真人/out/batch-197.json`、`atlas/entities.json` | 迁移到 profile 记录作为脚本生成示例 |

## 4. 方案

1. **`scripts/novel_atlas/briefs/core.py`**
   - `PROFILE_KEYS` 扩展为输入允许 `{entity, desc, desc_by_ch, briefs}`，必填仍为 `{entity, desc}`；profile 存储记录为 `{entity, desc}` + 可选 `desc_by_ch`（不存 `briefs`）。
   - 新增 `desc_by_ch` 校验：对象、非空、key 为正整数、`>= entity.first_ch`、`<= chapters_total`、value 非空且 `first_spoiler_mark` 为空；按章号数值排序输出。
   - `validate_profiles` 增加 `briefs` 校验：调用 `validate_checkpoints`，并校验每条 `briefs[].entity` 等于当前 profile 实体；归一化返回 `{entity, desc, desc_by_ch?, briefs?}`。
   - `merge_profiles` / `remap_profiles_for_merge` 保留并重映射 `desc_by_ch`（新记录覆盖旧记录；未提供时保留已有）。
   - `apply_profiles_to_entities` 同时写入 `desc` 与 `desc_by_ch`。
   - `apply_profiles` 合并 `briefs` 到检查点，原子写书根 `entity_briefs.json` 与 `atlas/`（含 `entity_briefs` 切片）；`apply_briefs` 保持 profile 的 `desc` / `desc_by_ch` 生效。
   - `build_profile_pack` 的 `briefs` 补 `coords`，并加入现有 `desc_by_ch`（无则 `{}`）供重写参考。
2. **`scripts/brief.py`**：更新 `profile-pack` / `profile-apply` 帮助与输出文案，说明三件套一次写回。
3. **文档**
   - `skills/novel-atlas/references/brief.md`：profile 流程改为生成 `desc + desc_by_ch + briefs` 一次 `profile-apply`；写 `desc_by_ch` 规则（key 不早于 first_ch、按章快照、最后键后切完整 desc）；profile 记录格式更新。
   - `scripts/batch_template.md`：分析期只写简短 `desc`，`desc_by_ch` 由人物档案步骤生成，不在批次手写；同步 skill 副本。
   - `skills/novel-atlas/references/schema.md`、`docs/功能文档.md`、`docs/ARCHITECTURE.md`、`README.md`、`skills/novel-atlas/references/web-contract.md` 同步字段来源与记录结构。
4. **测试**
   - `tests/test_entity_briefs.py`：新增 combined apply 测试（`desc` + `desc_by_ch` + `briefs` 一次写入、原子失败不写）；校验 `desc_by_ch` key 早于 first_ch / 越界 / 空值 / 剧透词；`merge` 保留 profile `desc_by_ch` 并按 `id_map` 重映射；`apply_briefs` 保留 profile `desc_by_ch`。
   - `tests/test_entity_briefs_web.py` 等回归。
5. **数据与页面**
   - 用新 `profile-apply` 把龙公现有 `desc_by_ch` 与完整 `desc` 写入 `output/蛊真人/entity_briefs.json` profile 记录；从 `batch-197.json` 移除手写 `desc_by_ch`；重跑 `merge.py` 验证 profile 持久化，`validate.py` 通过并重建 `output/蛊真人/index.html`。
   - 同步 `skills/novel-atlas/` 副本；运行 `sync_docs.py` / `sync_skills.py --check`。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| 三件套写回方式 | 一个 `profile-apply` 输入同时收 `desc` / `desc_by_ch` / `briefs`，原子写回 | 用户要求一起生成；一次校验失败不写任何文件 | 分三个命令分别写（部分成功状态难恢复） |
| 生平证据包 | 保留 `brief.py pack` 滚动窗口；`profile-apply` 接受生成的 `briefs` 一起落盘 | 长书全量证据一次 pack 会超上下文预算 | 把全书生平证据塞进 profile-pack |
| desc_by_ch 持久化 | profile 记录内保存 `desc_by_ch`，merge 写回实体 | 沿用书根 `entity_briefs.json` 持久源，重跑 merge 不丢 | 只写 atlas（重跑 merge 丢失）或继续手写批次 |
| 展示规则 | 保持已实现的 `desc_by_ch` 快照 → 最后键后切完整 `desc` | 用户已确认规则并验证龙公示例 | 再改展示逻辑 |

## 5. 影响范围、风险与回滚

- 影响：`briefs/core.py`、`briefs/__init__.py`、`scripts/brief.py`、`merge/pipeline.py`（如需）、`batch_template.md`、references/docs、测试、skill 副本、`output/蛊真人` 数据与页面。
- 保持不变：`desc_by_ch` 展示规则与 Python/JS 投影一致性、`entity_briefs` 检查点 50 章契约、`profile-pack` 目标名单与 character 约束、既有原生 `desc_by_ch` 兼容。
- 主要风险：profile 覆盖 `desc_by_ch` 时丢失原生快照 → `profile-apply` 以新生成快照覆盖，明确文档说明；combined apply 部分写入 → 统一先校验再原子替换书根与 atlas；merge 重映射漏 `desc_by_ch` → 单测 + 龙公重跑 merge 验证。
- 回滚：回退提交；书根 `entity_briefs.json` 中 profile 记录可保留（旧代码忽略未知字段前需同步回滚），atlas 由 merge 重建。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 单元 / 契约 | `python -m unittest tests.test_entity_briefs tests.test_entity_briefs_web tests.test_projection tests.test_p0_p1_fixes -v` | combined apply、desc_by_ch 校验、merge 持久化通过 | 通过：55 tests OK |
| 全量回归 | `python -m unittest discover -s tests -v` | 全绿 | 通过：全量测试 OK；`release_check.py`、CI 契约门禁与样例 `validate` / `build` / `anomalies` / `atlas_map levels` 通过 |
| 真实书回归 | 龙公 profile 迁移后 `merge.py` / `validate.py` / `build.py`；检查龙公 `desc_by_ch` 键与页面不同 cutoff | 龙公资料从 1227 开始展示，≥2000 切完整 desc | 通过：龙公 17 个快照（1227–2000）写入书根 profile 并随 merge 落 atlas；投影 cutoff 1226 隐藏、1227→首快照、1300→1300 快照、1999→1950 快照、2000/2283→完整 149 字 desc；validate 通过、index.html 重建 |
| 重装验证 | `sync_skills.py --check`、`sync_docs.py --check`、skill 副本 `brief.py --help` | 副本一致，新输入说明可见 | 通过：`sync_skills --check`（指纹 `4d2896903cb7`）、`sync_docs --check`、`sync_version --check`（4.43.0）；干净安装副本运行 validate/build/anomalies/project/audit/export 与 `brief.py profile-pack/profile-apply --help` 通过 |

## 7. 决策记录

- 2026-12-27：用户批注要求 `desc_by_ch` 也由脚本生成，并与完整介绍、生平一起生成；据此扩展 profile 流程，不采用继续手写批次方案。
- 2026-12-27：书面自审（未经逐项确认）：保留滚动 brief 证据包，不把全书生平证据塞进单次 profile-pack；`profile-apply` 接受 `briefs` 与 `desc` / `desc_by_ch` 一次原子写回；龙公示例迁移到 profile 记录。
- 2026-12-27：实现完成，按仓库发布惯例同步版本 `4.42.0 → 4.43.0` 与 `CHANGELOG.md`；新增错误码 `profile_desc_by_ch_*` 与 `profile_briefs_entity_mismatch`。
