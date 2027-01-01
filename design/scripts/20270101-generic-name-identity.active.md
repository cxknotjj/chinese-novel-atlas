# 泛称正名不再作为跨批身份依据：移除同名自动合并与派生 id 碰撞并簇

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2027-01-01 |
| 所属模块 | scripts |
| 需求来源 | 用户对话（2026-12-31～2027-01-01）：「感觉第一种完全可以移除了啊」「泛称又不可避免，这该如何是好」「那就按照这个写wip方案吧」 |

## 1. 原始诉求

> 现在不是有 same_as 字段了吗？那同有效 id 应该无用了吧
>
> 派生 id 撞车的原因就是因为泛称作为 id，但是泛称又不可避免，这该如何是好。

`merge` 目前的第一级归并 `build_pool` 按 `(正名, type)` 把跨批次记录直接并成一条（路径①，下文「同名自动合并」），只有 `X氏`（`GENERIC_NAME_RE`）且 group 不同时拆开。这隐含了「同名同类型 = 同一个实体」的假设。实际数据中泛称正名（叶长老、黑袍青年、赵姓老者……）大量存在，而且同一个泛称字符串可能指不同的人，导致误并；同时 `id` 留空的记录按 `entity_id(name, type)` 派生全局唯一键，同名泛称在多个批次都会算出同一个 `e_<8hex>`，把这条错误假设又通过 `identity_stage` 的「同有效 id」通道复制了一遍。

本次要解决的是：**泛称作为正名可以保留，但泛称正名不再自动构成身份；同名同类型不再自动合并；派生 id 碰撞不再作为身份证据**。真实书 id 清洗另见 `.tmp/cleanup-entity-ids.task.md`，本方案只负责代码与契约改动。

## 2. 目标与边界

**目标**

- `build_pool` 不再按 `(正名, type)` 合并跨批记录（删除路径①及其 `X氏` 分组特例）；每条批次实体记录独立入池。
- 身份并簇保留四类依据：显式同 id、`same_as`、别名证据、`merge_overrides.merge`。
- 泛称正名（`is_generic_alias(name)`）的记录，仅因两边 `id` 都留空、按 `name+type` 派生出同一个 `e_<8hex>` 时，不再被 `identity_stage` 合并；至少在一边有显式 `id` 时同 id 仍可合并（保留「占位名 → 真名沿用旧 id / `same_as`」链路）。
- 非泛称正名保持现有「同名 + 留空 id → 派生同 id → 并簇」兜底，不扩大本次改动面。
- lint / catalog / `batch_template.md` 给契约补口：泛称同名再现时，同人沿用目录 id 或写 `same_as`，不同人必须显式手写可区分 id。

**非目标**

- 不处理共享别名 `石猴` 导致的 `步天空` + `玉眼石猴` 误并（属于别名泛称词表，另案）。
- 不改 `same_as` 的字段形态、lint 错误码与链式规则（4.61 已落地）。
- 不改非泛称同名兜底、不改别名并簇的 `_canonical_evidence` / 频次门槛。
- 不在代码里做数据迁移；真实书 id 清洗由独立任务完成，代码假定清洗后的数据满足契约。
- 不改前端、模板、地图与展示契约。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| 同名同类型跨批直接并 | `scripts/novel_atlas/merge/cluster.py:18-62`：`build_pool` 以 `(name, type)` 为 key，命中即 `absorb`；只有 `GENERIC_NAME_RE`（`^[\u4e00-\u9fa5]{1,2}氏$`）且 group 不同时另起记录 | 路径①把名字字符串当作身份证据 |
| 泛称误并 9 处（凡人，4.61 副本） | 4.61 重跑 `.tmp/merge-verify-461` 的 `merge-log.json`：`黑袍青年`（阴罗宗长老 ch787 / 界外真仙 ch2376）、`叶长老`（黄枫谷 ch144 / 小极宫 ch949+）、`儒生`（七玄门 ch91 / 叶家大长老 ch1001+）、`络腮胡大汉`（七玄门 ch86 / 散修 ch600）、`鲍姓汉子`（散修 ch1275 / 天渊城合体期）、`马长老`（星宫 ch1209 / 万古族 ch1595）、`谷前辈`（圣族 ch1616 / 天渊城长老会 ch1989）、`赵姓老者`（星宫 ch1156 / 飞升修士 ch1396）、`赵长老`（七玄门 ch69-71 / 星宫 ch1201-1210）；均命中 `is_generic_alias` 但不匹配 `GENERIC_NAME_RE` | 路径①对泛称正名无条件合并，造成不同人混成一张卡，属性互串（如 `叶长老` attrs 同时有「小极宫监察长老」与「护短、伪善」） |
| 派生 id 碰撞重复同一条错误路径 | 9 处中 `赵姓老者`、`马长老`、`谷前辈`、`鲍姓汉子` 两边有效 id 都是 `e_<hash>`（`e_34dec857`、`e_fba5883d`、`e_7f84aece`、`e_45b569de`），后批还有目录沿用；其余 5 处两边显式 id 不同 | 只删 `build_pool` 无法修好全部：`identity_stage` 会按同 id 再把 4 处并回去 |
| `build_pool` 丢失 id 来源 | `cluster.py:43-44` 对所有 `id` 留空记录写 `e["id"] = entity_id(name, type)`，池记录不再区分手写/派生 | `identity_stage` 的 `id_to_indices` 无法分辨「显式沿用旧 id」与「按名字自动撞车」 |
| 4.61 的「同有效 id」确实承担好链路 | 4.61 `same_id_merges`：凡人 5 组（含 `黑凤族妖女→筱虹` `e_5342ce00`、`许仙子→许芊羽`、`涂道友→涂咬`），蛊真人 1 组（`商家太上大长老→商无界`）；`same_as_merges` 三本均为 0 | 不能一刀切移除「同 id 并簇」；要按「至少一边显式 id」区分好链路与派生碰撞 |
| `same_as` 目前未被真实数据使用 | 三本 `merge-log.json` 的 `same_as_merges` 均为 0 | `same_as` 只能作为补充认亲通道，不能替代显式同 id 的日常合并 |
| 数据里大量重复记录依赖显式 id | 凡人 3812 条实体记录、1607 条按同有效 id 重复；蛊真人 3797 / 1465；遮天 95 / 18；`same_as_merges` 为 0 | 删 `build_pool` 后同 id 并簇仍是主通道，清洗后同人多批记录靠共享显式 id 合并 |
| 泛称跨批组规模 | 凡人 88 组（31 同一显式 id、5 不同显式 id、9 null/显式混合、43 全 null）；蛊真人 1 组（电狼）；遮天 1 组（韩长老） | 现有书需要先按清洗任务把泛称组拆/归成明确显式 id，代码改成「泛称不靠名字/派生撞车认身份」后才不会大面积拆开真同人 |
| 非泛称 id 漂移规模 | 凡人 16 组（慕沛灵、极阴祖师、青元子等）、蛊真人 49 组（焚天魔女、白晴仙子、大批 `e_x_gu`/`e_xgu`）；能靠别名/override 自动兜回的仅 4 + 1 组 | 删路径①前必须靠清洗统一显式 id，否则会新增约 60+ 组重复实体 |
| catalog 同名泛称条目不可区分 | `scripts/catalog.py:262-271` 实体行仅 `正名｜类型｜别名｜id`，同名两行无区分信息；`batch_template.md` 当前 14403 字节（门禁 14500） | 泛称同名多实体时分析 agent 难以选对 id；目录需给同名行补区分信息，同时注意模板字节预算 |

事实与推断：以上统计均来自 `.tmp/merge-verify-461` 三本重跑副本与真实书 `out/batch-*.json`；代码改动对 4.61 现有行为的影响将在测试阶段验证，未验证前「清洗后实体数 凡人 +9、蛊真人/遮天不变」为预期值。

## 4. 方案

### 4.1 归并阶段

1. **删除 `build_pool` 的同名合并**：每条批次实体记录独立成一条池记录（仍保留 `_freq`、`_sources`、`_ids`、`_groups` 等字段初始化与 `same_as` 剥离）；不再 `absorb` 同名记录，删除 `GENERIC_NAME_RE` 按 group 拆分特例。
2. **保留 id 派生，但记录来源**：留空 `id` 的记录仍派生 `entity_id(name, type)` 作为有效 id/引用句柄，同时在池记录上标记 `_id_explicit = bool(raw_id)`；不改变 `refs.py` / briefs / mentions 对派生 id 的解析口径。
3. **`identity_stage` 收紧派生撞车**：
   - 同 `id` 的池记录，若两边类型不同、命中 `split`、或同批共同出现，行为不变（`same_id_conflicts`）。
   - 新增：若该 `id` 组内所有记录的正名都是泛称（`is_generic_alias(norm(name))`）且这些记录的 `_id_explicit` 全为 `False`，则不并簇，记入 `same_id_conflicts`，`reason="derived_collision"`。
   - 只要至少一条记录显式写了 `id`（包括早期占位名留空、后批沿用其派生 id 的「占位 → 真名」链路），同 id 仍并簇。
   - 非泛称正名不受此限制：两边都留空仍按派生同 id 合并（保留现有兜底）。
4. **`same_as` 与别名阶段不变**：`same_as` 目标仍按有效 id 查找；别名并簇、频次/独立记载/共现证据不变。
5. **merge-log 契约**：路径①移除后不再产生 `name_merges`；从 `summary` 与顶层字段去掉 `name_merges`，同 id 合并全部记入 `same_id_merges`，新增 `derived_collision` 冲突项与 `id_map` 口径不变；`schema.md`、`error-codes.md`/文档同步。

### 4.2 lint、catalog 与批次契约

1. **lint 新错误码 `generic_name_id_required`**（`diagnostics.py` 登记、`lint.py` 校验、`error-codes.md` 渲染）：
   - 条件：本批实体记录正名为泛称、`id` 留空且无 `same_as`，并且该 `(正名, type)` 已在本批之前的批次/目录中出现过。
   - 提示：同一实体请沿用目录 id 或写 `same_as`；不同人请手写新的可区分 id。
2. **catalog**：同一 `(正名, type)` 有多条实体时，实体行补 `group·first_ch` 作为区分（仅重复行追加，控制 `batch_template.md` 字节预算）；`schema.md` 同步目录格式说明。
3. **`batch_template.md` 第 2 条 id 规则**：补充泛称规则（首次出现可留空 id；目录已有同名泛称时必须沿用 id / `same_as` 或手写可区分 id；手写区分 id 用非 8 位 hex 可读 slug），并按 `tests/test_batch_input_docs.py` 14500 字节门禁压平文案。
4. **测试与文档**：更新 `test_merge*`、`test_lint*`、`test_diagnostics`、`test_catalog*`、`test_contract_docs`；`docs/ARCHITECTURE.md`、`docs/功能文档.md`、references 同步；版本按行为变更升 4.62.0。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| 路径①（`build_pool` 同名合并） | 完全移除；身份并簇统一走 `identity_stage`/别名/override | 同名不是身份证据；保留它则泛称误并无法从根上消除 | 只对泛称关闭同名合并、保留非泛称同名合并（规则两套、逻辑绕） |
| 泛称派生 id 碰撞 | 仅当同 id 组内全部为泛称且全无显式 id 时不并簇，记 `derived_collision` | 保住「占位名→真名沿用旧 id」好链路；只挡自动撞车 | 一律去掉「同 id」路径（破坏占位→真名链路、影响 3000+ 重复记录）／沿用旧行为（误并继续） |
| 非泛称同名兜底 | 保留（两边都留空按派生 id 合并） | 非泛称同名误并低发；清洗成本不扩大 | 对所有正名一刀切禁止派生 id 并簇（会造大量重复） |
| 泛称新记录留空 id | 允许首次留空；同名已在目录时必须显式 id 或 `same_as`（lint error） | 不给分析 agent 增加首次命名负担，同时堵住后续同名混用 | 一律要求泛称手写 id（改动面大、旧书 lint 全红） |
| 数据清洗依赖 | 先完成 `.tmp/cleanup-entity-ids.task.md`，再合入本方案 | 现有书 88 个泛称跨批组和 65 组 id 漂移必须先归一，否则代码改动会把真同人拆成重复 | 代码内做数据迁移（违反数据/代码边界、难回滚） |
| 别名 `石猴` 误并 | 不在本方案处理 | 属于别名泛称词表，与本方案根因不同 | 顺手扩泛称词表（混变更、需单独复核） |

## 5. 影响范围、风险与回滚

- 影响：
  - `scripts/novel_atlas/merge/cluster.py`（`build_pool`、`identity_stage`）、`scripts/novel_atlas/merge/entities.py`（merge-log 字段、`same_id_conflicts` 记录）、`lint.py`、`diagnostics.py`、`catalog.py`；
  - 契约与文档：`contracts.py`、`batch_template.md`、`references/{schema,error-codes,analyze,web-contract}.md`、`docs/{ARCHITECTURE,功能文档}.md`；
  - 生成副本 `skills/novel-atlas/**`、`VERSION`、`CHANGELOG.md`；
  - 测试：merge/lint/diagnostics/catalog/contract/real-book 相关。
- 保持不变：`same_as` 形态与校验、别名并簇（`_canonical_evidence`、频次门槛）、`id_realign` 规则、地点/概念/伏笔归并、前端展示字段、非泛称派生兜底。
- 主要风险：
  - 同人泛称记录跨批都忘写 id/`same_as` → 拆成重复 → 靠 catalog 区分行 + `generic_name_id_required` lint + merge-log 同名未并候选报告（列入后续可选项）缓解；
  - `batch_template.md` 字节超 14500 → 文案压平或调整门禁并说明；
  - 清洗任务未完成就合代码 → 三本真实书出现大量重复 → 以清洗验收为前置，测试计划先校验三本副本；
  - catalog 展示变长导致预算超限 → 仅重复行追加、必要时调整 `catalog.py` 压缩策略；
  - `merge-log` 去 `name_merges` 影响文档/测试 → 全仓 grep 消费方一次性改齐。
- 回滚：代码按 commit 回滚；数据清洗后的 `out/` 对旧 4.61 代码向后兼容（旧代码仍按同名合并，结果回到 4.61 基线，仅多出已统一/拆分的显式 id），无需数据回退。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 单元 / 契约 | 新增 `tests/test_merge_generic_identity.py`：两条泛称同名跨批都留空 id → 不并（输出两条且 id 不撞）、泛称占位留空 + 后批真名显式沿用旧 id → 仍并、非泛称同名两边留空 → 仍并、`same_as` 链式仍并、别名证据仍并、`derived_collision` 入 merge-log；更新 `test_merge`/`test_lint_cross`/`test_catalog`/`test_diagnostics` 断言 | 先红后绿；fake 代号（甲长老/乙长老/甲仙子/甲秀英） | 通过：新增 15 例（泛称同名 8 例 + lint 7 例）；`test_merge_identity` 补 1 例（同 id 跨类型组内同类型多条仍并）共 18 例；`test_merge` / `test_catalog` / `test_reference_contract` / `test_batch_input_docs` 迁移依赖同名合并的旧夹具并补同名区分行断言；`test_diagnostics` 新码登记通过 |
| 全量门禁 | `python -m unittest discover -s tests -v`、`sync_version.py --check`、`sync_docs.py --check`、`sync_skills.py --check`、`release_check.py` | 全绿；版本 4.62.0 无漂移 | 通过：全量 1270 例 OK；三套同步 `--check` OK；`test_release_check` / `test_skill_vendor` 通过；`batch_template.md` 14490 字节（门禁 14500 未动） |
| 真实书回归 | 在清洗后的 `output/` 三本书副本重跑 `python scripts/merge.py --book <copy>`、`validate.py`、`catalog.py --before batch-176` | 预期实体数：凡人 2082→约 2091（9 处泛称误并拆开）、蛊真人 2251 不变、遮天 75 不变；relations / briefs 0 悬空；同名泛称候选可见、无自动误并 | 通过：凡人 2082→**2094**（9 组泛称拆分 + 叶家真灵世家 1 + 清洗未覆盖的同批同名对 吴风 / 霓裳仙子 2）；蛊真人 2251→2251（首跑多出 2 条 `大力真武仙僵` 暴露混合类型 id 组漏并，修正后回稳）；遮天 75 不变；三本 `validate.py` 通过（警告 38/151/2 与基线一致）、relations/briefs 0 悬空；`generic_name_id_required` 0 条；`catalog --before batch-176` 同名行带 `所属·首现章`（如 `马长老｜character｜-｜e_fba5883d｜星宫·ch1209`） |
| 重装验证 | `pack_skill.py` 打包解压独立目录，跑含泛称同名的探针书与旧书 1 批 | 退出码 0；`generic_name_id_required` lint、catalog 同名区分行、merge 行为在打包副本生效 | 通过：`.tmp/pack-462` 探针 A（两批同名泛称 甲长老 都留空 id）`lint_batch --all` 报 `generic_name_id_required`、plain merge 拒绝、`--allow-lint-errors` 后 2 条实体（`e_x` / `e_x_2`）且 `derived_collision`、无 `name_merges`；探针 B（甲仙子 → 甲秀英 + `same_as`）plain merge 退出码 0、1 条 `甲秀英` |

## 7. 决策记录

- 2027-01-01：用户提出「第一种完全可以移除了」；分析确认 `build_pool` 同名合并是泛称误并根因，但直接删会拆掉非泛称真同人（约 60+ 组 id 漂移）且 4 处派生 id 碰撞仍被 `identity_stage` 并回；确定「先数据清洗、再移除路径①且泛称派生撞车不算证据」的方案，用户同意按 A 方向写 WIP。
- 2027-01-01：用户确认接受泛称关闭自动合并的代价（同人忘写 id 会重复，可人工 override），并要求写 WIP；本方案据此确定：路径①完全移除、泛称派生 id 只作句柄不作身份、非泛称保留兜底、lint 增加 `generic_name_id_required`、catalog 补同名区分、数据清洗任务作为前置依赖。
- 2027-01-01（执行时实现补充，未经二次确认）：删除路径①后同名的多条批次记录第一次作为独立池成员进入 `build_head`，若不处理会丢掉旧 ① 预先 `absorb(takeover=True)` 的「后批覆盖前批」语义：
  - `build_head` 对与主记录同名的后续批次成员改用 `takeover=True`（更早的同名成员与别名/马甲成员仍只补缺）；`absorb` 的 `_last_group` 改回只在 `takeover` 时更新，`build_head` 的 `group` 改读 `head["_last_group"]`，保证当前所属跟最新批次且不被别名成员覆盖。
  - `collect_realm_vals` 只在簇内存在**不同正名**成员时统计修为并存冲突：同名跨批的修为变化是正常进阶，不算冲突（否则每个有修为变化的角色都会误报）。
  - `identity_stage` 同 id 先按 type 分组：跨类型组照旧记 `type_mismatch` 不并，但**同类型组内仍并簇**（首跑蛊真人 `大力真武仙僵`：1 creature + 3 character 同 id，若只逐条与首条比会让 3 条 character 互不合并、多出 2 条实体；已补回归测试）；`derived_collision` 按同类型组判定。
  - lint 新规则通过 `check(..., prior_entities=...)` 显式传入按批次顺序累计的 `entity_keys`（`lint_batch --all` / `--batch` 与 merge 前逐批复查三处都传），缺省不触发；`catalog` 仅在存在同名实体时给标题追加说明，唯一正名的书输出不变。
