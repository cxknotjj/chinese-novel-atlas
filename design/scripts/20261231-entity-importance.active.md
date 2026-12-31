# 分析期实体重要度标记：布尔 important、合并任一为真与 bio_targets 筛选入口

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-31 |
| 所属模块 | scripts |
| 需求来源 | feature(plan).md #2 |

## 1. 原始诉求

> 分析阶段为实体标注「是否重要」属性：分析期 `batch-NN.json` 的 `entities` 每条新增一个标记重要性的属性（字段名、布尔还是分级待方案阶段定，暂记 `important`），由分析 agent 在抽取实体时判断写入，merge 后保留进 `atlas/entities.json`；后续据此决定哪些实体需要生成生平与完整版简介（可作为 `bio_targets.json` 目标名单的筛选依据，替代/辅助现在手工列名单）。判定口径（戏份、关系数、提及频次等）、适用实体类型（仅 character 还是 org/item/creature 也标）、老书缺字段时的默认口径待定。

背景：目前「为哪些角色生成 50 章生平检查点与完整版人物介绍」只能靠人在书根手写 `bio_targets.json`（或 `profile-pack --entity` 临时指定），名单没有数据依据、换人/换会话就要重列。本方案给分析期批次加一个重要度标记，让它成为可复用、可筛选的数据。

## 2. 目标与边界

**目标**

- 分析期 `batch-NN.json` 的 `entities` 每条可带布尔字段 `important`（`true` / `false`，缺省等价 `false`），`entities` 四类（`character` / `org` / `item` / `creature`）都标，由抽取 agent 按 `analyze.md` 的统一口径写入；`lint_batch.py` 校验它是布尔值。
- `merge.py` 汇总进 `atlas/entities.json`：同一实体在多批出现时**任一记录为 `true` 即 `true`**；只有为 `true` 时输出字段，全 `false` 或缺省的书产物与现在逐字节一致。
- 新增 `brief.py targets --from-important`：从 `atlas/entities.json` 筛出 `type == "character"` 且 `important` 为 `true` 的角色，写入书根 `bio_targets.json`，替代手工列名单。
- 不变量：4.53.0 的首现简介完整性规则不变——重要度与 `out/briefs-NN.json` 的全书 `first_ch` 归批全覆盖**无关**，不得因为"不重要"就不写首现简介，也不得改变 `brief_missing_checkpoint` 的判定。

**非目标**

- 不自动生成生平检查点或完整版人物介绍，`brief.py pack / apply / profile-pack / profile-apply` 的生成流程不变。
- 本次不把重要度接入前端渲染或排序；「重要人物」牌匾（`has_bio`，由 `entity_briefs` 非首现单章生平检查点派生）保持现有口径。
- `targets` 不把 `org` / `item` / `creature` 写进 `bio_targets.json`（该文件契约只接受 character，见 `briefs/core.py::resolve_character_refs`）。
- 不为 `places` / `concepts` 标重要度。
- 不改 `attrs.rules.txt` 封闭词表，也不把重要度塞进 `attrs`。
- 不做存量书（凡人修仙传 / 蛊真人 / 遮天）的批量补标；老书缺字段不报错、不进筛选名单。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| 批次 `entities` 字段表没有重要度字段 | `scripts/novel_atlas/contracts.py:36-52`（`BATCH_SECTIONS["entities"]`：id / name / type / group / parent / aliases / collection / attrs / attrs_by_ch / lore / lore_by_ch / first_ch / last_ch / power_history / ranks） | 需在单一源加字段，再由 `sync_docs.py --write` 更新 `schema.md` 的批次输入生成块 |
| 实体输出字段表（`atlas/entities.json`）是手写的，不在生成块里 | `skills/novel-atlas/references/schema.md:360-380` | 新增字段要手改输出字段表，并同步 `batch_template.md` 的 entities 示例 |
| merge 输出保留未知字段，但簇内只有主记录的字段会跟着走 | `merge/record.py:11-26` `new_record` 为 `dict(e)`；`record.py:168-192` `build_head` 以 `dict(pool[head_i])` 为底；`absorb`（`record.py:29-89`）只吸收 desc / aliases / first_ch / last_ch / attrs / collection / power_history / parent / group；`merge/entities.py:84-87` 只清 `_` 前缀内部键 | 若字段只写在非主记录上会被静默丢掉，必须在 `absorb` 里加合并规则；字段名不以 `_` 开头即可进 `atlas/entities.json` |
| `validate` 不拒绝实体上的未知字段 | `scripts/novel_atlas/validate/schema.py:175-191`（只查 type / group / aliases / desc 长度） | 输出端能保留字段，但取值校验要新加 |
| `bio_targets.json` 是可选名单，不存在时不限制，存在时只接受名单内角色；写入只有手工 `--entity` / `--entities` / `--save-targets` | `scripts/novel_atlas/briefs/core.py:25-26,83-107`；`scripts/brief.py:180-201`；`references/brief.md` §2 | 要成为"筛选依据"，需新增从 `atlas/entities.json` 自动筛名单的入口 |
| `brief.py` 子命令与参数由反射生成 `cli-contract.md` | `scripts/sync_docs.py:22,33`（`novel_atlas.cli_contract.render_markdown`）；`scripts/brief.py:52-116` `build_parser()` | 新增子命令后跑 `sync_docs.py --write` 即可同步 CLI 文档 |
| 已有「重要人物」牌匾，语义是"已有生平时间轴"而非"是否重要" | `references/brief.md:177`；`references/web-contract.md:197`（`has_bio` 按 `entity_briefs` 非首现单章生平检查点派生） | 本次不改牌匾；`important` 与牌匾并存，文档写明二者不同源 |
| 既有数值命名先例 | `contracts.py:89`（`foreshadows[].importance`，0–1）；`lint.py:493-495` 校验越界 | 本次布尔字段用 `important`，不复用 `importance` 名字，避免同名字段两种类型 |
| 首现简介覆盖与重要度无关 | `scripts/novel_atlas/lint.py::check_brief_batch`、`scripts/novel_atlas/brief_batches.py`；`references/brief.md` §1.5 | 边界：重要度字段不参与 brief 完整性判定 |
| 批次模板有体积门禁 | `tests/test_batch_input_docs.py`（`batch_template.md` ≤ 14250 字节，4.52.0 曾因超限压缩） | 模板加字段说明时要留意余量 |
| 抽取 agent 按批看 10 章，同一实体可能在多批重复出现并各写一次 | 批次契约（`analyze.md` 第 3 步：只收首次登场或信息有实质更新的条目）；`merge/record.py::absorb` 的 takeover 语义 | 判定口径要简单到跨批稳定，合并规则要能吸收不一致 |

事实与推断：判定口径（戏份、关系数、提及频次）尚无实测基线；抽取模型对"重要"的跨批判定是否一致未验证——这是口径文档与「任一为真」合并规则要覆盖的风险，不是可以直接假设的事实。

## 4. 方案

改动分四层，全部以 `contracts.py` 为单一源：

1. **契约**：`BATCH_SECTIONS["entities"]` 新增 `"important": FieldSpec("bool", False, "是否重要（四类 entities 均可标）：true=主角/核心配角/关键势力、器物或异兽；缺省等价 false；merge 任一为真即真")`。`sync_docs.py --write` 更新 `schema.md` 批次输入生成块；手改 `schema.md` 实体输出字段表（`important` 行，注明只 true 时出现、与 `has_bio` 牌匾无关）与 `batch_template.md` entities 示例（控制体积 ≤ 14250 字节）；`analyze.md` 第 3 步加抽取口径与反例。
2. **校验**：`lint.py` 实体循环新增：`important` 出现且不是布尔（`isinstance(v, bool)` 才算，`0/1` 与字符串不算）→ 新错误码 `entity_important_invalid`（`diagnostics.py` 登记，`LEVEL_ERROR`）。`validate/schema.py::check_enums_and_lengths` 对 atlas 里的实体做同样校验（错误码归「枚举」/「字段」类）；缺字段不报错（老书兼容）。不校验语义（哪些该标 true），避免误伤。
3. **合并**：`merge/record.py::absorb` 新增 `if e.get("important") is True: cur["important"] = True`（`takeover` 与否都取并集，`false` 不覆盖 `true`）。输出端只有 `important is True` 才保留字段；`build_head` 以主记录为底、`merge/entities.py` 只清 `_` 前缀键，无需额外清洗；老书与全 false 的书产物不变。
4. **消费**：`scripts/brief.py` 新增子命令 `targets`：
   - `python "<SKILL_DIR>/scripts/brief.py" --book "output/{书名}" targets --from-important [--json]`
   - 读 `atlas/entities.json`（`load_atlas(book, ALL_DOMAINS)`），取 `type == "character"` 且 `important is True` 的实体 id（按 atlas 顺序），复用 `briefs/core.py::write_bio_targets` 原子写入书根 `bio_targets.json`（`{"schema": "bio-targets/1", "entities": [...]}`）；已有名单被覆盖（派生数据，文档写明）。
   - 0 个目标：退出码 1、打印原因、**不覆盖已有文件**（避免写出空名单让后续 `pack/apply/profile-*` 拒绝一切角色）。
   - 人读输出目标数与名单（id + 正名）；`--json` 走 `emit_json`，`command` 字段按 `cli_contract` 反射规则命名。
   - 新逻辑放 `novel_atlas/briefs/core.py`（如 `important_target_ids(data) -> list[str]`）便于纯函数单测；`references/brief.md` §2 写明用法与「`important` 只筛 character、与 `has_bio` 牌匾不同源」。

老书口径：字段缺失不报 error/warning，validate / lint / merge 行为与现在一致；`targets --from-important` 只认明确 `true` 的条目（缺字段不入选），老书跑出 0 个目标时按上面退出 1。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| 字段形态与命名 | 布尔 `important`，可选、缺省 `false` | 抽取 agent 最易统一判定，跨批最稳；筛选直接取 `true` | 0–1 数值 `importance`（口径难统一、需阈值，且与 `foreshadows[].importance` 同名不同语义易混）；三档枚举（多一套取值与校验，跨批仍会分档不一致） |
| 适用实体类型 | `entities` 四类都标（character / org / item / creature） | 一个布尔成本低，势力/器物/异兽以后也能用；`targets` 只筛 character 进 `bio_targets.json` | 仅 character（以后扩类要重跑抽取）；含 places / concepts（改动面大，`bio_targets` 不消费） |
| 消费者与筛选落点 | 新增 `brief.py targets --from-important` 写书根 `bio_targets.json` | 确定性、可测、可重跑；父 agent 一条命令出名单 | 只落数据不加命令（筛选靠手工易漂移）；替换 `has_bio`「重要人物」牌匾判定（改动前端与旧书显示，超出本需求） |
| 判定口径与跨批合并 | 抽取 agent 判 + merge 任一为真 | 符合 feature plan「抽取时判断写入」前提；`true` 不因后续批次漏标被抹掉 | merge 后自动推导（偏离需求前提，阈值要另定）；主记录优先（主记录可能来自龙套批次，易漏标重要角色） |
| 与首现简介的关系 | 无关，不参与 brief 完整性 | 4.53.0 规定全书 `first_ch` 归批全覆盖，重要度不是豁免理由 | 用重要度缩减 briefs 覆盖（违反既有契约） |
| 老书缺字段 | 不报错、不入选筛选 | 保持存量书 lint/validate 全绿，且不把"未标注"误当"重要" | 缺字段报 warning / 缺字段视为重要 |

## 5. 影响范围、风险与回滚

- 影响：`scripts/novel_atlas/contracts.py`、`scripts/novel_atlas/lint.py`、`scripts/novel_atlas/diagnostics.py`、`scripts/novel_atlas/merge/record.py`、`scripts/novel_atlas/validate/schema.py`、`scripts/novel_atlas/briefs/core.py`、`scripts/brief.py`、`scripts/batch_template.md`、`skills/novel-atlas/references/analyze.md`、`schema.md`、`brief.md`、生成块（`sync_docs.py --write`：`schema.md` 批次输入、`cli-contract.md`、`error-codes.md`）、skill 副本（`sync_skills.py`）、`VERSION` 4.55.0 与 `CHANGELOG.md`、`tests/`、`feature(plan).md` #2 决断结果。
- 保持不变：首现简介完整性（`brief_missing_checkpoint`）、`has_bio`「重要人物」牌匾、`attrs.rules.txt` 词表、`brief.py` 现有四个子命令行为、`places` / `concepts` 字段、`bio_targets.json` 的 schema 与"未建立时不限制"语义。
- 主要风险：
  - 抽取 agent 跨批判定不一致（同一角色一批标 true、另一批没标）→ merge 取并集兜底 → 单元测试覆盖多批冲突；口径写成短 checklist 并给反例。
  - 模型把大量龙套标为 true → `bio_targets.json` 名单膨胀 → 口径给反例（一次性出场、纯背景称谓不算）；`targets` 打印目标数供人复核，可删名单重筛。
  - `targets` 覆盖已有手工名单 → 文档写明「覆盖写」，输出列出写入数量；不想覆盖可先备份（或不用该命令）。
  - `batch_template.md` 超体积门禁 → 加字段时压缩同段文字，跑 `tests.test_batch_input_docs`。
  - 旧书/旧数据：缺字段不报错；`atlas/entities.json` 新增字段对前端未知字段渲染无影响。
- 回滚：单次提交整体回滚即可；`atlas/entities.json` 中多出的字段是普通未知字段，旧代码忽略；`bio_targets.json` 是可选文件，删除即恢复"不限制"行为。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 单元 / 契约 | `python -m unittest tests.test_merge tests.test_lint_batch_cli tests.test_entity_briefs tests.test_validate tests.test_contract_docs tests.test_batch_input_docs tests.test_cli_contract tests.test_parser_reflection -q`；新增 6 用例：`ImportantMergeTest`（任一为真 / 别名簇并集）、`ImportantTargetsTest`（纯函数 + CLI 写文件与 0 目标不覆盖）、`test_important_must_be_bool`（lint）、`test_entity_important_must_be_bool`（validate） | lint 对非布尔 `important` 报 `entity_important_invalid`、缺省与布尔放行；merge 多批任一 `true` 即 `true`、全 `false`/缺省不输出字段；`targets --from-important` 只筛 character 的 `true`、0 目标退出 1 且不写文件；`briefs` 完整性与现有 `brief.py` 用例不受影响 | 通过：Ran 199 tests, OK；6 个新增用例单独跑均 ok |
| 全量 | `python -m unittest discover -s tests -q` | 全绿 | 通过：Ran 1200 tests in 197.255s, OK |
| CI 样例链路 | `validate.py --book output/fictional`、`build.py --book output/fictional --out build-check`、`anomalies.py`、`atlas_map.py levels --book output/fictional` | 全部退出 0 | 通过（validate 警告 2、build 出页面、anomalies 出报告、levels 出摘要） |
| 真实书回归 | 对 `output/凡人修仙传` / `蛊真人` / `遮天` 跑 `lint_batch.py --all`、`merge.py`、`validate.py`，并对比 merge 前后 `atlas/entities.json` / `entity_briefs.json` / `atlas/manifest.json` 的 SHA-256；`brief.py --book output/遮天 targets --from-important` | 三本老书 0 error（缺字段不报错），merge 后产物与改动前一致；0 目标退出 1 且不建文件 | 通过：lint 0 error（警告 337 / 247 / 1），merge exit 0 且三本 SHA-256 全部不变，validate 通过（警告 48 / 151 / 2）；遮天 targets 退出 1 且未生成 `bio_targets.json` |
| 端到端演练 | 临时书（5 章、batch-01 + briefs-01，甲修 `important: true`、乙修 `false`）依次 `lint_batch.py --all` → `merge.py` → `brief.py targets --from-important --json` | lint 0 error；merge 输出甲修 `important: true`、乙修无该字段；targets 写出 `["e_jia"]` | 通过（merge 输出甲修 `True` / 乙修无字段，`bio_targets.json` 为 `{"schema":"bio-targets/1","entities":["e_jia"]}`） |
| 门禁 | `sync_docs.py --check`、`sync_version.py --check`、`sync_skills.py --check`、`release_check.py` | 全绿、版本 4.55.0 同步、skill 副本一致 | 通过：4 份文档一致；版本 4.55.0；skill 指纹 `f1cf4fd70c71`；发布前检查通过（4.55.0） |
| 重装验证 | 模拟 CI skills 任务：把 `skills/novel-atlas` 拷到干净目录，配 `output/fictional` 的 atlas 在无仓库目录跑 `validate.py`、`build.py`、`brief.py targets` | 安装副本自包含，新子命令可用 | 通过：validate 通过、build 出 `out/index.html`、`brief.py targets --from-important` 按 0 目标退出 1 并给出原因、`--help` 列出新子命令 |

## 7. 决策记录

- 2026-12-31：创建方案；需求来自 `feature(plan).md` #2（决断结果「待方案」）。已定约束（引用条目原文）：分析期由抽取 agent 判断写入、merge 后保留进 `atlas/entities.json`、用途是 `bio_targets.json` 目标名单的筛选依据（替代/辅助手工列名单）。
- 2026-12-31 第 1 轮 grill（4 问，均按建议/明确选项定稿）：
  - 字段形态：布尔 `important`，可选、缺省 `false`。否掉数值 `importance` 0–1（打分口径难统一、需阈值，且与 `foreshadows[].importance` 同名不同语义）；否掉三档枚举（多一套取值与校验，跨批仍会分档不一致）。
  - 适用类型：`entities` 四类都标；`targets` 只筛 character 进 `bio_targets.json`。否掉仅 character（以后扩类要重跑抽取）；否掉含 places / concepts（改动面大，`bio_targets` 不消费）。
  - 筛选落点：新增 `brief.py targets --from-important` 写书根 `bio_targets.json`（0 目标退出 1 不覆盖）。否掉只落数据不加命令（筛选靠手工易漂移）；否掉替换 `has_bio`「重要人物」牌匾判定（改动前端与旧书显示）。
  - 判定与合并：抽取 agent 判 + merge 任一为真。否掉 merge 后自动推导（偏离需求前提、阈值另定）；否掉主记录优先（主记录可能来自龙套批次，易漏标）。
- 2026-12-31（书面自审，未经额外确认）：① `targets` 覆盖写书根 `bio_targets.json`，0 目标退出 1 不写；② 输出端只在 `important is True` 时保留字段（省略等价 false），保证老书与全 false 的书产物不变；③ lint/validate 只校验布尔类型，不校验语义。如与预期不符，请在编码前告知。
- 2026-12-31：按方案实现完成（版本 4.55.0），无行为偏离。实现细节：① `brief.py targets --from-important` 的 `--from-important` 在 argparse 上设 `required=True`（只支持这一种来源，缺参数退出 2）；`--json` 返回 `targets` / `count`，人读输出目标数与「正名（id）」清单；② `validate` 对非布尔 `important` 记在「字段」类（`report.err("字段", …)`）；③ `batch_template.md` 加字段与口径后触及 14250 字节门禁，压缩同文件四处旧措辞后为 14246 字节；④ `schema.md` 实体输出字段表与 `brief.md` §2 手写补充，其余生成块由 `sync_docs.py --write` 写入。
