# 分析期不写泛称别名：模板口径、warning 文案与目录过滤

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-31 |
| 所属模块 | scripts |
| 需求来源 | feature(plan).md #3 |

## 1. 原始诉求

> 分析阶段不把泛称别名加入实体的别名列表：分析阶段写 `batch-NN.json` 的 `entities[].aliases` 时不把泛称别名（身份、职务、外貌、类别泛称，如「道友」「前辈」「大人」「少主」「地灵」等）加入别名列表，只保留能专指该角色的称呼（本名、尊号、专属外号）。原因：泛称别名会让提及频次统计虚高（如「小狐仙」的别名「地灵」把所有地灵出现都算到其头上），误导重要角色筛选。待定：泛称词表是否以 `names.py` 的 `GENERIC_ALIASES` / `GENERIC_ALIAS_RE` / `GENERIC_ALIAS_EXTRA` 为单一源；`lint_batch.py` 对泛称别名是报错还是警告；存量书已写入的泛称别名是否清理。

背景：4.55.0 引入 `important` 与 `brief.py targets` 后，书级复核依赖「正名 + 别名」的提及统计；抽取阶段把泛称写进 `aliases` 会污染统计与展示。讨论后定调：**词表只作提醒（warning），重点是在分析期让 agent 不写**——词表有误伤（如原文专指某人的「老怪物」「大长老」「白衣人」会被判泛称），不能升 error 阻断。实测现有词表对「清虚公子」返回 `False`（不拦），误伤风险来自 `GENERIC_ALIAS_EXTRA` / `GENERIC_ALIAS_EXTRA_RE` 覆盖的「老怪物 / 大长老 / 白衣人 / 冷艳女子」等；凡人 `atlas/entities.json` 2298 个别名中 191 个命中，蛊真人、遮天 0 命中。

## 2. 目标与边界

**目标**

- 子 agent 必读的 `scripts/batch_template.md` 写进 `aliases` 语义判据（专称 vs 泛称、正反例、拿不准不写、lint 提示时如何处理），并保持 ≤ 14250 字节。
- `references/analyze.md` 第 3 步与 `references/schema.md` 的 `aliases` 说明同步同一口径；`contracts.py` 的 `aliases` 字段说明改准确并经 `sync_docs.py --write` 更新生成块。
- `lint.py` 的 `entity_alias_generic` **保持 warning**（不升 error、不阻断 merge），文案改成可操作且不自相矛盾（说明会污染展示与提及频次统计；确为原文专称可保留）。
- `catalog.py` 实体目录（紧凑、全量、legacy 三条路径）渲染时过滤泛称别名，阻断「旧批次泛称别名 → 目录 → 新批次照抄」的传染；截断判断与省略计数按过滤后的别名计算。

**非目标**

- 不把 `entity_alias_generic` 升为 error，不把泛称别名加入 `merge.py` 的不可绕过门禁，也不在 `absorb` 输出过滤。
- 不扩充 `names.is_generic_alias` 词表（「地灵」这类类别词留给后续与 `bug.md` #97 一起处理）。
- 不批量清理存量批次 / `atlas/entities.json` 里已写入的泛称别名（warning 不阻断，盲删有误伤专称风险）。
- 不把 warning 写进 `out/failures.jsonl`（`failures.py hints` 的上下文会膨胀；已与用户确认不做）。
- 不改 `important`、`briefs`、`has_bio` 牌匾、`merge` 并簇行为与概念目录。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| 子 agent 必读的模板没有任何别名口径 | `scripts/batch_template.md` 常见错（1–5）、硬规则（1–9）、补充要求里都没有 `aliases` 规则，只在 JSON 示例里出现 `"aliases":["别名"]` | 抽取 agent 不知道泛称不能写；`schema.md` 的长段落子 agent 通常不读 |
| 抽取流程文档第 3 步没有别名规则 | `references/analyze.md:212-239`（第 3 步 bullet）无 aliases 条目；「外貌类泛称不进别名索引」只在 `analyze.md:284` 第 4 步 merge 小节 | 父 agent / 子 agent 抽取阶段看不到 |
| lint 只给 warning，且文案自相矛盾 | `lint.py:172-177` `warn("entity_alias_generic", "…merge 不会用它并簇，不同角色共用时会被并成一个人…")`；`diagnostics.py:47` `LEVEL_WARNING`；`merge/cluster.py:163` 实际是 `if is_generic_alias(an): continue`（跳过不并簇） | 文案前半句与后半句矛盾，也没告诉 agent 怎么改；warning 不阻断 merge |
| warning 不进失败台账 | `lint_batch.py:157-160` 只在 `if errs:` 时 `log.append(...)`；`failures.py::hints` 只读 `failures.jsonl` | `hints` 不会回灌这条提醒（用户明确不记录 warning，避免上下文膨胀） |
| 目录会把泛称别名展示给后续批次 | `catalog.py:261-265` `_entity_line` 原样列出 `e.get("aliases")`；`_budget_body` 的 `missing_alias`（`:365`）与 `_legacy_truncated`（`:456`）按原始 `len(aliases)` 计算 | 旧批次写进去的泛称别名会通过目录被后续子 agent 照抄；过滤需同时改三处口径 |
| 词表有误伤风险，不能升 error | 实测 `is_generic_alias("清虚公子") == False`、`is_generic_alias("白衣公子") == False`；`is_generic_alias("老怪物") == True`、`大长老 True`、`白衣人 True`、`冷艳女子 True` | 原文专指某人的称呼也可能命中词表；升 error 会阻断合法数据，用户明确保持 warning |
| 存量命中集中在凡人 | `output/凡人修仙传/atlas/entities.json`：2298 个别名中 191 个命中（韩立 含「公子」「披发修士」，络腮胡大汉 含「师叔」「大汉」，南宫婉 含「白衣少女」「蒙面女子」等）；蛊真人 328 个 0 命中、遮天 25 个 0 命中 | 不批量清理；warning 不阻断，留着无害 |
| 模板已无体积余量 | `os.path.getsize("scripts/batch_template.md") == 14246`，门禁 14250（`tests/test_batch_input_docs.py:40`） | 加规则必须替换式压缩同文件旧措辞 |

事实与推断：`catalog.py` 过滤后，旧数据里的泛称别名不会再出现在目录文本里，但 `atlas/entities.json` 仍保留原值（不改存量数据）；后续批次不再照抄即可逐步收敛。

## 4. 方案

1. **模板**（`scripts/batch_template.md`）：常见错新增第 6 条——
   `aliases` 只写专称（本名、尊号、专属外号，如「清虚公子」）；身份、职务、外貌、类别泛称（道友、公子、长老、巨汉、白衣少女、李氏、地灵…）不写，拿不准不写；lint 报 `entity_alias_generic` 时是泛称就删。
   为过 14250 字节门禁，替换式压缩同文件 9 处旧措辞（示例提示、首现简介括号说明、硬规则 7、常见错 3、硬规则 2、待归并记录、提及伴生文件、回收伏笔、地点类型说明），语义不变。
2. **流程与契约文档**：
   - `analyze.md` 第 3 步在 `important` 条目后新增 `aliases` 条目：语义判据 + 正反例 + `entity_alias_generic` warning 的处理（泛称删、专称留）；
   - `schema.md` 手写 `aliases` 段落补「按能否专指判断；warning 误报可保留」；
   - `contracts.py` 的 `entities.aliases` FieldSpec 说明改为「专称（本名 / 尊号 / 专属外号）；身份、职务、外貌、类别泛称不要写」，`sync_docs.py --write` 更新 `schema.md` 批次输入生成块。
3. **lint 文案**（`lint.py`）：保持 `LEVEL_WARNING`，改为：
   `实体 X 的别名「Y」像身份 / 职务 / 外貌 / 类别泛称，不指向具体的人：泛称不要写进 aliases（会污染展示与提及频次统计）；确为原文专称可保留`。
4. **目录过滤**（`catalog.py`）：新增 `_entity_aliases(e)`（过滤 `is_generic_alias`），`_entity_line`、`missing_alias`、`_legacy_truncated` 统一用它；概念目录与 `catalog-full.md` 共用同一渲染函数，自动生效。
5. **不做**：不改 `names.py` 词表、不清理存量、不记录 warning 到 `failures.jsonl`、不触碰 merge 与前端。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| lint 级别 | 保持 `entity_alias_generic` warning | 词表有误伤（老怪物 / 大长老 / 白衣人 等可能是原文专称），升 error 会阻断合法数据 | 升 error 阻断 merge（用户明确否掉） |
| 不写泛称靠什么 | 模板 + 流程文档的语义判据（能否专指），词表只作提醒 | 子 agent 必读模板；判据是语义而非背词表，减少误伤 | 靠 error 强拦；把全词表抄进模板 |
| 目录过滤 | `catalog.py` 渲染时过滤泛称别名，截断/计数同口径 | 阻断旧数据通过目录传染给后续批次 | 不过滤只靠模板（旧别名仍会展示）；同时清存量数据（有误伤风险） |
| warning 台账 | 不写入 `failures.jsonl` | 用户指出 warning 记录会让 `hints` 上下文膨胀 | 记录 warning 供 hints 回灌 |
| 词表 | 不动 `names.is_generic_alias` | 用户确认现有词表只作拦截项；「地灵」等类别词留给 #97 / 后续 | 本次扩充词表（与 #97 重叠） |
| 存量 | 不批量清理 | warning 不阻断；盲删可能删掉专称 | 按词表脚本清理批次 aliases |

## 5. 影响范围、风险与回滚

- 影响：`scripts/batch_template.md`、`scripts/novel_atlas/contracts.py`、`scripts/novel_atlas/lint.py`、`scripts/catalog.py`、`skills/novel-atlas/references/analyze.md`、`schema.md`（手写段 + 生成块）、`skills/novel-atlas/scripts/*`（`sync_skills.py`）、`VERSION` 4.56.0 与 `CHANGELOG.md`、`feature(plan).md` #3 决断结果、`tests/`。
- 保持不变：`entity_alias_generic` 的 warning 级别与 `diagnostics.py` 级别、`merge` 并簇与输出、`atlas/entities.json` 存量别名、`failures.jsonl` 记录范围、`important` / `briefs` / `has_bio` 契约。
- 主要风险：
  - 模板压缩误删被测试断言的措辞 → 跑 `tests.test_batch_input_docs`、`tests.test_contract_docs`、`tests.test_concepts_catalog`。
  - 目录过滤把合法专称误藏（词表误伤）→ 只影响目录展示，不删 atlas 数据；确为专称时后续批次不再抄写该别名，但旧数据仍保留；可接受。
  - `missing_alias` / `_legacy_truncated` 口径不同步 → 统一走 `_entity_aliases`，并用目录测试覆盖。
- 回滚：单次提交整体回滚；`catalog.py` 过滤只影响下一次 `catalog.py` 输出，无持久化产物。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 单元 / 契约 | `python -m unittest tests.test_catalog tests.test_lint_batch_cli tests.test_batch_input_docs tests.test_contract_docs tests.test_concepts_catalog tests.test_merge tests.test_design_docs -q`；新增 `CatalogGenericAliasFilterTest`（泛称隐藏 / 专称保留 / 截断判断用过滤后计数）、`test_generic_alias_is_warning_only`（warning 退出 0、文案含「确为原文专称可保留」、专称不告警）、`test_alias_rule_in_template`；迁移 `test_lint_evidence.LintGenericAliasTest` 到新文案 | 过滤只藏泛称、专称保留；warning 不阻断；模板含规则且 ≤ 14250 字节 | 通过：Ran 128 tests, OK；`tests.test_lint_evidence` 9 tests OK |
| 全量 | `python -m unittest discover -s tests -q` | 全绿 | 通过：Ran 1204 tests in 226.194s, OK |
| CI 样例链路 | `validate.py --book output/fictional`、`build.py --book output/fictional --out build-check`、`anomalies.py`、`atlas_map.py levels --book output/fictional` | 全部退出 0 | 通过（validate 警告 2、build 出页面、anomalies 出报告、levels 出摘要） |
| 真实书回归 | `output/凡人修仙传` / `蛊真人` / `遮天`：`lint_batch.py --all --no-log`；`catalog.py --book output/凡人修仙传 --before batch-02 --out /tmp/cat-fr.md` 检查实体行；不重跑 merge | 三本 0 error；凡人目录实体行不再出现泛称别名、专称保留 | 通过：lint 0 error（警告 337 / 247 / 1，与改动前一致）；凡人目录 `韩立｜character｜二愣子、韩师弟、韩师兄｜e_hanli`，实体行泛称别名匹配 0 |
| 门禁 / 重装验证 | `sync_docs.py --check`、`sync_version.py --check`、`sync_skills.py --check`、`release_check.py`；把 `skills/novel-atlas` 拷到干净目录验证模板与脚本 | 全绿、版本 4.56.0、skill 副本一致；安装副本含新规则与过滤 | 通过：4 份文档一致；版本 4.56.0；skill 指纹 `185c87f5a613`；发布前检查通过（4.56.0）；安装副本 `catalog.py` / `lint_batch.py --help` 正常、模板含「只写专称」、`catalog.py` 含 `is_generic_alias` |

## 7. 决策记录

- 2026-12-31：创建方案；需求来自 `feature(plan).md` #3（决断结果「待定」）。用户明确：现有 `names.is_generic_alias` 词表只作拦截项，重点是让分析期 agent 不把泛称别名写进实体；词表可能误伤专称（如「清虚公子」这类），**不能升 error，保持 warning**。
- 2026-12-31：用户确认两项取舍——① `catalog.py` 渲染时过滤泛称别名（按建议做）；② 不把 warning 记录进 `failures.jsonl`（否则 `hints` 上下文会膨胀）。
- 2026-12-31：词表不动、存量 191 条不批量清理、不改 merge 行为（与用户讨论一致）。
- 2026-12-31：按方案实现完成（版本 4.56.0），无行为偏离。实现细节：① `batch_template.md` 最终 14140 字节（工作区换行经 git checkout 归一为 LF；压缩了目录说明、chunk 说明、常见错 3、硬规则 2/7、待归并记录、回收伏笔、地点类型说明、提及伴生文件等旧措辞）；② `catalog.py` 新增 `_entity_aliases(e)`，`_entity_line`、`missing_alias`、`_legacy_truncated` 统一走它；③ `lint.py` 文案更新后 `tests/test_lint_evidence.py::LintGenericAliasTest` 同步迁移到新措辞（不批量重写其他测试）；④ 存量书与 merge 产物未改动。
