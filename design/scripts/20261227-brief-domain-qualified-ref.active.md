# 首现简介引用支持域限定，解决同批同名 org/place 歧义

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-27 |
| 所属模块 | scripts |
| 需求来源 | bug.md #94；用户 2026-12-27「可以，先对94开一个wip文档」 |

## 1. 原始诉求

> bug.md #94：同批 org 与 place 同名（势力加驻地）时 `briefs-NN.json` 两条都报无法解析并拒绝合并。
>
> 现象：`place-taxonomy.md` 推荐宗门同时出现在 `entities`（势力）与 `places`（驻地）；12 章样书加入同名 org「青岚宗」后，`briefs-01.json` 中地点与实体两条首现简介都报 `brief_entity_unknown`「entity='青岚宗' 无法解析到实体/地点/概念」，`lint_batch` 拒绝、`merge.py` 拒绝合并。根因：`brief_batches.py::collect_brief_entries` 与 `lint.py::check_brief_batch` 把三类域混在一个索引里，重名无法消歧；改用派生 id（`e_afade428` / `p_f973cc45`）可通过，但模板要求新实体 id 留空，且同批写 briefs 时没有 `catalog.py` 目录来源。

背景：分析期 `out/briefs-NN.json` 要求为本批首次登场的 entities / places / concepts 各写一条首现检查点，引用字段 `briefs[].entity` 目前只允许全局唯一的 id / 派生 id / 正名。实体与地点同名是网文常见结构（宗门既是势力实体又是驻地地点），当前写法会让整批 briefs 校验失败并阻断 merge。

## 2. 目标与边界

**目标**

- `out/briefs-NN.json` 的 `briefs[].entity` 支持域限定写法：`entity:<ref>`、`place:<ref>`、`concept:<ref>`，让同名 org 与 place 能分别解析到各自域。
- `lint_batch.py` 的 `briefs-NN` 校验与 `merge.py` 的首现简介汇总使用同一套域限定解析口径；合并后分别落到 `e_*` / `p_*` / `c_*` 最终 id，检查点正常写入 `entity_briefs`。
- 既有引用写法保持兼容：不写前缀时仍按 id / 派生 id / 跨域唯一正名解析；原有错误码与提示保持可用，歧义时补充可用前缀的提示。
- 同步更新 `batch_template.md`、契约表生成源与 `brief.md` 等使用说明，并补复现测试。

**非目标**

- 不改变 `out/batch-NN.json` 的 `entities` / `places` / `concepts` 引用规则，不改变 `relations`、`chapters`、`mentions-NN.json` 的引用写法。
- 不新增 `briefs` 条目的 JSON 字段（不引入 `domain` 字段），不改变现有检查点字段集合 `{entity, ch, window, summary, coords?}`。
- 不解决同域内同名但无法区分的情况（仍要求写 id），不改变 `merge_entities` / `merge_places` / `merge_concepts` 的归并规则。
- 不改页面渲染、投影逻辑与 `entity_briefs` 切片结构。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| 同名 org + place 的 briefs 两条都报无法解析 | `scripts/novel_atlas/merge/briefs.py:101`、`scripts/novel_atlas/lint.py:774`；样书 `briefs-01.json` 两条 `entity: "青岚宗"` 均报 `brief_entity_unknown` | 校验与汇总只调用统一的 `EntityIndex.ref`，重名进入歧义后直接返回 None |
| `EntityIndex.from_batches(include_domains=True)` 把实体与地点放进同一正名索引 | `scripts/novel_atlas/refs.py:88`、`:225`：实体 type 与地点标签同时进入 `name_types`，`len(kinds)>1` 记入 `ambiguous` | 需要按域过滤的解析入口，而不是放宽全局唯一性判断 |
| 模板要求新实体 id 留空 | `scripts/batch_template.md:87`（首现简介伴生文件）；`collect_brief_entries` 为 id 留空条目按 `entity_id(name, type)` / `place_id(name)` 派生 id | 同批写 briefs 时无法依赖 `catalog.py` 的目录 id，必须允许用域 + 名字消歧 |
| 纯 `id`/派生 id 已能通过 | bug.md #94 现象：改用 `e_afade428` / `p_f973cc45` 可通过 | 问题只在本批条目尚无显式 id 且名字跨域重名时的可写性 |

事实与推断：预计改动集中在引用解析单一源（`refs.EntityIndex` 或新增的 brief 专用解析 helper）、brief 批次校验与 merge 映射；`EntityIndex` 的其他调用方不应受新前缀影响。复现方式为 12 章样书同一批加入同名 org「青岚宗」与 place「青岚宗」，用 `lint_batch.py --batch briefs-01` 与 `merge.py` 对照修复前后结果。

## 4. 方案

1. **引用解析（`scripts/novel_atlas/refs.py`）**
   - 为三类域提供限域解析：识别 `entity:<ref>` / `place:<ref>` / `concept:<ref>` 前缀，去掉前缀后在对应域内按 id、派生 id、域内唯一正名解析；未带前缀时保持现有 `ref()` 行为不变。
   - 域内正名/派生 id 的索引与现有 `EntityIndex.from_batches(include_domains=True)` 单一口径一致；同域仍有多个候选时返回不可解析，不猜。
   - `REFERENCES["briefs.entity"]` 的说明补充域限定写法，契约表随 `contracts.py` 生成同步。
2. **分析期 brief 校验（`scripts/novel_atlas/lint.py` + `scripts/novel_atlas/brief_batches.py`）**
   - `check_brief_batch` 通过统一入口解析 `briefs[].entity`，支持域限定并保持 `info_by_id` 回查 `first_ch`、`ch == first_ch` 校验不变；无法解析或歧义时保留 `brief_entity_unknown`，文案补充可用前缀提示。
   - `collect_brief_entries` 继续汇总三类域条目与派生 id，不改变条目格式或 `first_ch` 取最早逻辑。
3. **merge 汇总（`scripts/novel_atlas/merge/briefs.py`）**
   - `merge_analysis_briefs` 使用同一域限定解析口径：`entity:` 走实体 `id_map`，`place:` 走地点规范名映射，`concept:` 走概念 `(kind, 正名)` 映射；汇总后的检查点仍按最终 id 写入书根与 atlas。
4. **文档与测试**
   - 更新 `scripts/batch_template.md` 首现简介规则、`scripts/novel_atlas/contracts.py` 生成的字段表、`skills/novel-atlas/references/brief.md` 与 `analyze.md` 相关引用说明。
   - 先补失败测试：同批同名 org/place 用 `entity:青岚宗` 与 `place:青岚宗` 通过校验并合并为两条最终 id 检查点；无限定写法仍报 `brief_entity_unknown`（并带前缀提示）；现有 id / 派生 id / 唯一正名写法不回归。再实现并通过全量测试、真实书回归与 skill 同步。

**实现补充（与初稿差异）**：域限定解析统一由 `refs.split_domain_ref` / `EntityIndex.ref_domain` / `domain_hint` 提供，除 `lint.py`、`merge/briefs.py` 外还接入 `briefs/core.py::find_brief_at` 与 `validate_checkpoints`，使 `brief.py apply` / `profile-apply`、`validate.py` 对已落地检查点的域限定写法口径一致；`brief_batches.py` 无需改动。`EntityIndex.from_batches` 与 `from_atlas` 增加 `domain_name_ids`（域内唯一正名索引，实体沿用 `split_generic` 过滤），未改动全局 `ref()` 行为。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| 消歧方式（用户拍板 A） | `briefs[].entity` 支持 `entity:` / `place:` / `concept:` 域限定前缀 | 不新增字段、与现有字符串引用格式最接近；同批无 catalog id 时即可写出 | 仅报错提示候选派生 id（只能缓解）；新增 `domain` 字段（改检查点字段集合与模板） |
| 兼容策略 | 无前缀引用保持原行为；前缀只在匹配已知域前缀时解析 | 不破坏旧数据与现有测试；歧义时仍拒绝不猜 | 放宽全局正名歧义（会把错误引用静默落到错误域） |
| 解析单一源 | 在 `refs` 提供域限定的解析能力，lint / merge / 文档共用 | 与仓库「引用解析只在 refs 决策」一致 | lint 与 merge 各写一套前缀切分 |
| 错误表现 | 仍用 `brief_entity_unknown`，提示补充域限定示例 | 保持错误码稳定，现有失败测试断言不失效 | 新增错误码但无新增失败类别 |

## 5. 影响范围、风险与回滚

- 影响：`scripts/novel_atlas/refs.py`、`scripts/novel_atlas/lint.py`、`scripts/novel_atlas/brief_batches.py`、`scripts/novel_atlas/merge/briefs.py`（按实现评估是否触碰 `contracts.py` 生成块）、`scripts/batch_template.md`、`skills/novel-atlas/references/{schema,brief,analyze}.md`、skill 同步副本、`tests/test_analysis_first_brief.py` 及相关契约测试。
- 保持不变：`out/batch-NN.json` / `mentions-NN.json` 引用写法、检查点字段契约、merge 归并与投影逻辑、真实书现存 `entity_briefs` 数据与页面输出。
- 主要风险：前缀与含冒号的合法正名冲突 → 只在开头匹配三种已知前缀时解析，其余原样交给现有解析；域内同名仍歧义 → 返回不可解析并提示写 id；lint 与 merge 口径漂移 → 两边共用同一 helper 并加一致性测试。
- 回滚：回退对应提交即可；本次不改持久化数据格式，不需要数据迁移。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 单元 / 契约 | 先补复现测试 `BriefBatchLintTest.test_domain_qualified_refs_disambiguate_same_name_org_and_place`、`AnalysisBriefMergeTest.test_merge_accepts_domain_qualified_same_name_refs`；再跑 `.venv/Scripts/python.exe -m unittest discover -s tests -q` 与 `scripts/sync_docs.py --check` / `scripts/sync_skills.py --check` | 两条均可解析到各自最终 id 并写入 `entity_briefs`；原 id/派生 id/唯一正名写法不回归；错误码稳定 | 已通过（1149 tests OK）。修复前两条新测试确认红：同批 `entity:青岚宗` / `place:青岚宗` 均报 `brief_entity_unknown`，合成书 `merge.py` 退出 1；实现后转绿：两条分别落到 `entity_id("青岚宗","org")` / `place_id("青岚宗")`，无限定 `青岚宗` 仍报 `brief_entity_unknown` 且文案含 `entity:`/`place:`/`concept:` 前缀提示，merge 退出 0。 |
| 真实书回归 | 对 `output/凡人修仙传` / `output/蛊真人` 重跑 `merge.py`、`validate.py`；对 `output/fictional` 跑 `validate.py`、`build.py`；跑 `scripts/release_check.py` | 真实书产物不变、校验仍通过；样书修复前报错、修复后通过并生成两条检查点 | 已通过。两本真实书 `merge.py` / `validate.py` 均退出 0（validate 通过，警告 84 / 186）；merge 前后 `atlas/*`、书根 `entity_briefs.json`、`index.html` 的 SHA-256 全部一致（0 个文件变化）；`output/fictional` validate 通过、build 成功；`release_check.py` 通过（4.47.0）。 |
| 重装验证 | 重新同步 skill 副本并打包解压，在仓库外临时目录运行 `validate.py` / `build.py` / `project.py --cutoff 5` + `build.py` / `lint_batch.py --help` | skill 副本与源码一致、参数/错误提示可用 | 已通过。`sync_skills.py --prune` 写入 5 个副本，`--check` 指纹 `94ffb076d3c9`；`release_check.py` 实际打包通过；临时目录重装 skill 后 validate / build / project 截断构建 / lint_batch `--help` 均退出 0，单文件页面成功产出；合成同名样书的域限定校验与 merge 由新增单测覆盖。 |

## 7. 决策记录

- 2026-12-27：用户确认按 bug.md #94 开始处理，先创建 WIP 方案；在上一轮讨论中确认采用 A 方向（域限定写法），具体语法本方案定为 `entity:` / `place:` / `concept:` 前缀。
- 2026-12-27：复现口径定为同一批同时含同名 org 与 place，两份 brief 分别用 `entity:名字` 与 `place:名字`；无限定写法继续保持原有 `brief_entity_unknown` 行为。
- 2026-12-27：实现时将域限定解析接入 `briefs/core.py` 的查找与检查点校验，保证 `brief.py` / `validate.py` 与 lint/merge 使用同一口径；其余按方案执行。
