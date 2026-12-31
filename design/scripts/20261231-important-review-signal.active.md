# 降噪重要角色复核表的统计口径（正名泛称、共享别名与首现前命中）

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-31 |
| 所属模块 | scripts |
| 需求来源 | 用户原话「用真实书测试效果如何」→ 实测报告后「按五阶段流程先出 WIP 方案，我拍板」 |

## 1. 原始诉求

> 用真实书测试效果如何

> 按五阶段流程先出 WIP 方案，我拍板

4.57.0（`design/scripts/20261231-important-review.active.md`）落地了 `brief.py targets --review/--approve/--from-important` 与 `merge_overrides.json` 的 `important` 白名单。在凡人修仙传（2443 章 / 959 character）、蛊真人（2283 章 / 1065 character）、遮天（100 章样本 / 36 character）三本真实书上实测后确认：

- **闭环部分效果扎实**：只读 `--review` 耗时 1.47s / 1.52s / 0.32s；三本零改动重跑 `merge.py` 非 chapters 文件 0 字节差异；`--approve` + merge 只改目标实体 `important` 字段（凡人 1956 个实体仅 2 个变化），删除 override `important` 重跑后 `entities.json` 与原书逐字节一致。本方案**不动** merge / approve / from-important 的既有契约。
- **复核表排序信噪比不足**：`--review` 候选榜前列混入明显噪声（凡人第 1 `无影`、第 2 `华西仙子`、第 3 `万小山`；蛊真人第 1 单字 `绿`、第 5 `常山阴` 重复吃方源化名提及），真人核对成本高。本方案只改复核统计的纯函数口径与红旗提示。

## 2. 目标与边界

**目标**

- 降低 `--review` 候选表由非真人信号造成的虚高，使「正名/别名配置异常、泛称、共享别名、首现前普通词命中」这些情况以红旗或口径修正暴露出来，而不依赖人工先猜。
- 保持 4.57.0 既定边界：`--review` 仍只读、不自动判 true、不改书目录任何文件；`--from-important` 消费的 `important` 语义不变；`--approve` 与 merge 吸收契约不变。
- 本方案只改 `scripts/novel_atlas/briefs/importance.py`（及必要的 `scripts/brief.py` 文案/入参、`references/` 文档块与 `skills/novel-atlas/` 生成副本、`tests/test_important_review.py`）。

**非目标**

- 不自动撤回抽取批次里已标 `important: true` 的误标（只增白名单的既定边界）。
- 不改 `merge_overrides.json` / `bio_targets.json` / atlas 数据，不清理存量实体别名。
- 不改 `merge/` 归并逻辑、`lint` 规则、地图前端与展示层。
- 不扩 `scripts/novel_atlas/names.py` 的 `is_generic_alias` 词表（4.57.0 已拍板不扩；若本次拍板要破例，会在决策记录里单独写明并评估 merge 归并影响面）。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| 正名从不经过泛称/长度过滤 | `scripts/novel_atlas/briefs/importance.py:35-37` `counting_names` 对 `name` 无条件 `kept.append(name)`；`flags`（:124-138）只根据 `excluded_aliases` 与 `alias_dom` 判断 | 正名命中 `is_generic_alias`（含单字）不会产生任何提示 |
| 正名命中泛称词表的真实规模 | 实测凡人 93 个 character 正名命中 `is_generic_alias`（含 `大长老`、`儒生`、`白衣女子` 等；已标 0 个）；蛊真人 2 个（单字 `绿`、`七少爷`，已标 0 个）；遮天 0 个。蛊真人未标第 1 即为 `绿`：507 章 / 1149 次（其中 263 章在 `first_ch=1016` 之前），仅挂「无关系」旗 | 现成词表已能识别相当一部分异常正名，只差对正名执行同一检查 |
| 词表外泛称别名大量存在，部分已被现有红旗兜住 | `is_generic_alias` 实测对 `仙子/夫人/少年/小妹/小山/飞刀/圣祖/魔头/此魔/器灵/无邪/灵兽/老魔` 全为 False。凡人 `华西仙子` 正名 41/1405 次（2.9%，主贡献 `仙子` 1362 次）、`方夫人` 43/812（5.3%）、`萧翠儿` 31/741（4.2%）、`万小山` 22/720（3.1%），四者全部触发「别名主导」；`圣祖` 正名 915/960（95%）、`无影` 正名 664/664 无别名，不触发别名主导且无词表覆盖 | `别名主导` 已能标出「泛称别名主导」的大多数情况；真正裸奔的是「正名本身是泛称/普通词」 |
| 首现前命中污染章数，与表内「首现」列矛盾 | 凡人 `无影` `first_ch=2281` 但章数 555（518 章在首现前，首现后仅 37 章）；`华西仙子` `first_ch=1796` 章数 388（首现前 212 章）；`方夫人` `first_ch=1273` 章数 190（首现前 126 章）。对照：已标 `洪亭` `first_ch=1676`，别名 `红莲魔尊` 最早第 383 章即出现、首现前 66 章（共 132 章），`红莲仙尊` 5 章中 3 章在首现前 | 首现前命中既可能是普通词污染，也可能是传说人物提前提及的合法信号；硬截断会误伤洪亭这类角色 |
| 共享别名被重复计入多个角色 | `primary_norms`（:73）只含他人正名；实测共享 kept 名称：凡人 15 个、蛊真人 6 个、遮天 0 个。凡人 `果儿` 433 次同时算给 `白果儿`（排 16）与 `朱果儿`（排 19，总提及 684 中 433 来自共享），`陇兄` 149 / `陇道友` 43 同算给 `陇家老祖` 与 `陇东`；蛊真人 `狼王` 826 次同算给已标 `方源` 与未标第 5 `常山阴`（`常山阴` 共享别名贡献 828 次，且其正名是方源化名） | 撞名清洗只处理「撞他人正名」，未处理「撞他人别名」；共享名导致重复计数与化名实体虚高 |
| `NameFreq` 没有每章次数分布 | `scripts/novel_atlas/merge/frequency.py:19-28` `NameFreq(count, chapters:frozenset[int])`；`count_name_mentions` 只记总次数与出现章集合 | 若按 `first_ch` 同时截断「提及次数」，需改 `frequency.py` 数据契约（影响 merge / mentions 等共享消费方）；若只截断「章数」，现有数据结构即可做 |
| 真实书闭环与复核性能基线 | 上文 1. 节的实测数字；4.57.0 方案 `design/scripts/20261231-important-review.active.md` 第 6/7 节 | 闭环无需改动，本次只改 `--review` 展示与排序口径 |

推断（已由单测与真实书回归验证）：

- 给正名加泛称检查、给首现倒挂/共享别名加红旗或口径修正后，未标候选 Top 30 的噪声条目标识率会明显提升，且不影响已标角色（实测两本大书已标角色正名命中 `is_generic_alias` 为 0）。
- 若采用 `first_ch` 硬截断章数，`洪亭` 这类传说尊号提前提及会在已标表中出现章数下降（属预期口径变化，但会改变信息展示量）；若只加红旗不截断，则无此副作用。

## 4. 方案

改动落在 `scripts/novel_atlas/briefs/importance.py`（纯函数层）与 `scripts/brief.py` 的 `--review` 入参/渲染调用、`tests/test_important_review.py`、契约文档 `skills/novel-atlas/references/` 与 `skills/novel-atlas/` 生成副本。

### 已拍板定稿（4 项全部确认）

| 项 | 定稿规则 |
|---|---|
| 1 首现前命中 | 口径不变；新增红旗 `首现前命中倒挂`。`first_ch` 为 int 且 `>1` 时，计算 `pre_chapters = |并集出现章 ∩ [1, first_ch-1]|`；`pre_chapters >= 10` 且 `pre_chapters >= 0.5 * chapters` 时打旗。行 JSON 新增向后兼容字段 `pre_chapters`。 |
| 2 正名泛称/过短 | 正名仍计入统计；`is_generic_alias(name)` 为 True 时打红旗 `正名是泛称/单字`（`bad_primary=True`）；候选排序键 `(bad_primary, -chapters, -mentions, -degree, -checkpoints, id)`，在 `top` 截断前生效；`marked` 保持 atlas 顺序。 |
| 3 共享别名 | 先按全部实体正名构建 `primary_norms` 算每个 character 的初步 kept，收集被 ≥2 个 character 的 kept 共享的名称 `shared_norms`（正名天然不剔除）；`counting_names(entity, primary_norms=None, shared_norms=None)` 在别名分支新增 `撞别名` 原因（`na != self_norm and na in shared_norms`，排在撞正名之后）；`excluded_aliases` 记录 `reason="撞别名"` 并打红旗 `别名撞他人别名被剔除`。`shared_norms` 默认 None 保持旧调用兼容。 |
| 4 词表外泛称别名 | 不扩 `names.py` 词表，`is_generic_alias` 不动。泛称别名主导仍由 `别名主导` 红旗（≥0.8）提示；词表外泛称正名（如 `圣祖`）留待人工看 `top_names`。 |

实现说明（原先的 4 个候选决策点，已按上表定稿）：

- `FLAG_PRIMARY_GENERIC = "正名是泛称/单字"`、`FLAG_SHARED_ALIAS = "别名撞他人别名被剔除"`、`FLAG_PRE_FIRST = "首现前命中倒挂"`；阈值 `PRE_FIRST_RATIO = 0.5`、`PRE_FIRST_MIN = 10`。
- `format_review_markdown` 口径说明同步写明三条新旗与候选排序规则；表格列保持 10 列不变。
- 不改 `--approve` / `--from-important` / merge 吸收的既有契约与文案（`--approve` 的「已存在」文案歧义留作观察项，不在本方案范围）。

### 决策点 1：首现前命中怎么处理

- 选项 A（建议，只报不砍）：章数/提及口径不变；对 `first_ch` 存在且 `first_ch>1` 的行，计算「首现前命中的章数」（`kept` 名称出现章集合与 `< first_ch` 的交集），若首现前章数占该行出现章数 ≥ 50% 且绝对章数 ≥ 10（或等价阈值），打红旗「首现前命中倒挂」，并可在 `top_names`/表格口径说明中提示存在首现前命中。`洪亭`：首现前 66 章 / 共 144 章（45.8%）也会触发或近阈触发，但因子实体已标且只作提示不截断，不丢信息。
- 选项 B（硬截断章数）：出现章数只统计 `>= first_ch` 的章（提及次数因 `NameFreq` 无每章计数仍保留全文总次数，并在口径说明里注明；或同步改 `frequency.py` 加每章计数——工作量与影响面大）。凡人 `无影` 章数 555→37、`华西仙子` 388→176、`方夫人` 190→64；`洪亭` 章数 144→约 78（`红莲魔尊` 首现前 66 章被砍）。
- 选项 C（双字口径并排）：新增「有效章数（>=首现）」列与现有「章数」并列，排序按拍板选择（并集或有效章数）。

### 决策点 2：正名命中泛称/过短怎么处理

- 选项 A（建议）：`counting_names` 仍保留正名计入（避免实体失去身份统计），但 `review_important` 对 `is_generic_alias(name)` 为 True 的行打红旗「正名是泛称/单字」，并在候选排序中**沉底**（排在所有正名正常的候选之后）；文案提示核实该实体是否应改名/并拆。
- 选项 B：正名直接按别名同一规则剔除（只统计别名，若正名是唯一名称则章数/提及为 0），并打红旗。
- 选项 C：只加红旗不加排序惩罚。

### 决策点 3：别名撞他人别名（共享非正名别名）怎么处理

- 选项 A（建议）：与「撞正名」对称，先收集全部 character 的 `kept` 名称归属，若某个非正名别名同时归属 ≥2 个 character 的 `kept`，则从这些角色的统计里剔除，记入 `excluded_aliases`（reason=「撞别名」），并打红旗「别名撞他人别名被剔除」。影响：凡人 15 个、蛊真人 6 个共享名不再重复计入（常山阴 1494→666、朱果儿 684→251）；`白胜`（太白云生真正别名 3 次）等量小的合法重名也会被剔除。
- 选项 B：只报不剔（仍重复计入，红旗提示「别名与他人共享」）。
- 选项 C：按正名归属/首现最早确定唯一归属（规则复杂，不推荐）。

### 决策点 4：词表外泛称别名是否处理

- 选项 A（建议）：不扩 `names.py` 词表（守 4.57.0 拍板与 merge 归并边界）；泛称别名主导继续靠现有「别名主导」红旗（实测已覆盖 `华西仙子/方夫人/萧翠儿/万小山`），正名泛称靠决策点 2 的 `is_generic_alias` 检查 + 人工看 `top_names`。
- 选项 B：仅在 `importance.py` 内新增一组「复核专用泛词」常量（如 `仙子/夫人/少年/小妹/小山/飞刀/圣祖/魔头/此魔/器灵/老魔`），只影响 `--review` 统计与红旗，不进入 merge 归并；需人工维护小词表。
- 选项 C：扩 `names.py` 的 `GENERIC_ALIAS_EXTRA`（影响 merge 归并与既有书重跑结果，需全量重估，不推荐）。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| 本次改动边界 | 只改 `importance.py` + `--review` 输出口径 | 闭环 merge/approve/from-important 实测已稳，不改已工作路径 | 动 merge/overrides/atlas 数据 |
| 首现前命中（决策点 1，已拍板） | **只报不砍**：章数/提及口径不变，新增红旗「首现前命中倒挂」（首现 >1 且首现前命中章数 ≥10 且 ≥该行出现章数 50%；`first_ch` 缺失时不判） | 洪亭 `first_ch=1676` 的 `红莲魔尊` 第 383 章即提前出现（首现前 66/132 章）是合法重要信号，截断会误杀；无影 518/555 章首现前命中用红旗+`top_names` 一眼可辨 | 硬截断 `>=first_ch`（砍洪亭 66 章且要动 `frequency.py` 才能连提及一起截）；并排双列（表宽变 11 列） |
| 正名泛称/过短（决策点 2，已拍板） | **打红旗并沉底**：`counting_names` 仍保留正名计入；`review_important` 对 `is_generic_alias(name)` 为 True 的行加红旗「正名是泛称/单字」，候选排序 `bad_primary` 为第一排序位（正常正名优先，异常沉底，`top` 截断前生效）；`marked` 保持 atlas 顺序 | 实测已标角色正名命中 `is_generic_alias` 为 0，无误伤；直接抓出蛊真人第 1 `绿`、凡人 `大长老/儒生/白衣女子`；剔除正名会丢实体身份线索 | 直接剔除正名（正名是唯一名称时统计归零）；只加旗不沉底（榜首仍被 `绿/无影` 占据） |
| 共享别名（决策点 3，已拍板） | **剔除并标红**：非正名别名同时出现在 ≥2 个 character 的 kept 名称里 → 从所有共享者统计剔除，记入 `excluded_aliases`（reason=撞别名），并打红旗「别名撞他人别名被剔除」；`counting_names` 加可选参数保持旧调用兼容 | 与「撞正名」对称，消除重复计数（常山阴 1494→666、朱果儿 684→251）；仍以 `excluded_aliases` 留痕不静默丢弃 | 只报不剔（数字仍虚高）；按首现归属唯一化（规则复杂） |
| 词表外泛称（决策点 4，已拍板） | **不扩 `names.py` 词表**（用户确认 A）：泛称别名主导继续靠 `别名主导` 红旗人工识别；正名泛称靠决策点 2；`圣祖` 类少数残余靠人工看 `top_names` | `is_generic_alias` 被 merge/lint 共用，扩词表会改归并与 `mention_generic_alias` 判定且误伤跨书专名；实测该类高排名样本已被 `别名主导` 全覆盖 | B 复核专用小词表（需人工维护、收益边际）；C 扩全局词表（改 merge/lint 契约） |

## 5. 影响范围、风险与回滚

- 影响：`scripts/novel_atlas/briefs/importance.py`（`counting_names` / `review_important` / `format_review_markdown`）、`scripts/brief.py`（`--review` 调用和渲染）、`tests/test_important_review.py`（新增/迁移断言）、`references/brief.md` 与生成文档块、`skills/novel-atlas/` 下 `na_briefs_importance.py` 等由 `sync_skills.py` 生成的副本。
- 保持不变：`--review` 只读不改书目录；`merge_overrides.json` 的 `important` 语义；`--approve` / `--from-important` 行为；`merge/` 归并逻辑；`--review --json` 顶层 `marked` / `candidates` / `top` / `chapters_available` / `total_unmarked` 字段与每行基础字段语义（若加新字段则保持向后兼容追加）。
- 主要风险：
  - 选决策点 1-B 硬截断 `first_ch` 会改变洪亭这类提前提及角色的章数展示 → 用真实书回归记录变化样本，确认已标角色不被误删出 marked。
  - 选决策点 3-A 剔除共享别名后，个别合法重名小别名不再计入 → 在 `excluded_aliases` 保留原因与红旗，不静默丢弃。
  - 选决策点 4-B/C 词表维护成本与归并影响面 → 4-B 只影响复核，4-C 需全量重估 book 的 merge 结果。
- 回滚：单次提交整体回滚；`--review` 是只读派生输出，无数据迁移或清理。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 单元 / 契约 | `python -m unittest tests.test_important_review -v`（新增正名泛称红旗与沉底、首现前倒挂阈值、共享别名剔除与原因、排序回归） | 新增断言全部先红后绿；既有 12 例保持通过 | 通过：新增 `ReviewSignalCalibrationTest` 5 例改前 4 失败 1 通过（先红），改后 17 tests OK；旧 12 例零迁移全部通过 |
| 全量门禁 | `python -m unittest discover -s tests -v`、`sync_version.py --check`、`sync_docs.py --check`、`sync_skills.py --check`、`release_check.py` | 全绿；版本/文档生成块/skill 副本零漂移 | 通过：`Ran 1221 tests ... OK`（EXIT=0）；版本 4.58.0 一致；4 份文档生成块一致；skill 缺 0 旧 0 余 0；`OK 发布前检查通过（4.58.0）` |
| 真实书回归 | 对 `output/凡人修仙传`、`output/蛊真人`、`output/遮天` 运行 `python scripts/brief.py --book <书> targets --review --json`，对比改动前后候选/红旗/排序并核对原书全目录 sha256 不变 | `--review` 只读零写入；正名泛称/首现倒挂/共享别名三类噪声得到正确提示或剔除；洪亭、莫简离、小狐仙等典型样本符合拍板口径 | 通过：三本 sha256 前后一致、耗时 1.51s / 1.48s / 0.30s。凡人候选 Top30：首现前倒挂 6 人（`无影` 518/555、`华西仙子` 212/388、`方夫人` 126/190 等）、撞别名 5 人（`血光`/`元刹` 剔 `血袍少年`、`白瑶怡` 剔 `白道友/白仙子`、`陇家老祖` 剔 `陇兄/陇道友`、`朱果儿` 剔 `果儿`）；`大长老/儒生/白衣女子/白果儿` 沉底或共享剔除后掉出 Top30；`莫简离`（79 章 569 提及 关系 10 零旗）、`林银屏`、`陇家老祖` 仍在前列；marked 中 `韩立` 剔 `韩贤弟/韩兄弟`。蛊真人：单字 `绿` 沉底掉出 Top30，`小狐仙` 升至第 1（仍带别名主导）；`常山阴` 剔 `狼王 826/天狼将 2`，提及 1494→666、章 153→128、排第 10；`洪亭` 仍在 marked，章 144/提及 404/首现前 68（47.2%<50% 未触发倒挂、未被截断）；marked 中 `方源/凤九歌/太白云生` 剔共享别名。遮天 9 marked / 27 candidates 与改前一致 |
| 重装验证 | `python scripts/pack_skill.py --out <zip>` 打包解压到独立目录，脱离仓库对 `output/遮天` 跑 `--review --json`，并在遮天副本上跑 `--approve 周毅` → `merge.py` → `--from-important` | 退出码 0，新口径在打包副本中生效 | 通过：fresh `--review` rc=0（27 候选、首行含 `pre_chapters`）；fresh `--approve` / `merge.py` / `--from-important` 均 rc=0，`周毅` 变 `important: true`、`bio_targets` 目标数 9→10 含周毅 |

## 7. 决策记录

- 2026-12-31：需求背景确认——4.57.0 已在真实书验证闭环机制扎实（补标精准、只读安全、可逆），本轮只针对 `--review` 候选排序的统计噪声（正名泛称、词表外泛称别名、首现前命中、共享别名重复计数）。
- 2026-12-31：既定约束引用（4.57.0 ACTIVE 方案）：`--review` 只读、不自动判 true、不改书目录；`important` override 只增白名单；不扩 `names.py` 词表（如需破例须单独拍板）；每本真实书 15 人 / 23 人 / 9 人已标与洪亭已补标、小狐仙别名主导属于既定样本。
- 2026-12-31：已核实事实——`counting_names` 对正名无条件保留（`importance.py:35-37`）；凡人 93 个、蛊真人 2 个 character 正名命中 `is_generic_alias`（已标 0 个）；共享 kept 名称凡人 15 个、蛊真人 6 个；`NameFreq` 无每章计数（`frequency.py:19-28`）；洪亭 `first_ch=1676` 但 `红莲魔尊` 第 383 章起出现（首现前 66 章）。
- 2026-12-31：待用户拍板 4 项（决策点 1 首现前命中 / 决策点 2 正名泛称 / 决策点 3 共享别名 / 决策点 4 词表外泛称），拍板后逐条补写选择与理由。
- 2026-12-31 拍板（用户选择推荐项）：
  - 决策点 1 首现前命中：**选 A 只报不砍**。否决 B 硬截断（会砍洪亭类传说尊号提前提及、`frequency.py` 无每章计数）、C 并排双列（表变宽）。
  - 决策点 2 正名泛称/过短：**选 A 打红旗并沉底**。否决 B 直接剔除正名、C 只报不腾位。
  - 决策点 3 共享别名：**选 A 剔除并标红**。否决 B 只报不剔、C 按首现/正名归属。
  - 实现细节（按建议执行）：红旗文本新增三条常量——`首现前命中倒挂`、`正名是泛称/单字`、`别名撞他人别名被剔除`；倒挂阈值 `PRE_FIRST_RATIO = 0.5`、`PRE_FIRST_MIN = 10`；`counting_names(entity, primary_norms=None, shared_norms=None)` 默认 `None` 保持旧调用与旧单测兼容。
- 2026-12-31 决策点 4：用户追问「为什么你推荐不扩张此表」。已给证据答复：①`is_generic_alias` 被 merge 归并与 lint `entity_alias_generic` / `mention_generic_alias` 共用，扩表会改已有书归并结果与批次 lint；②实测 `华西仙子`（97%）、`万小山`（97%）、`萧翠儿`（92%）、`方夫人`（95%）、`沈三`（95%）、`天外魔头`（83%）已被现有「别名主导」红旗覆盖；③真正裸奔的是正名泛称（`圣祖` 词表外、`无影` 首现前倒挂），已由决策点 1/2 处理或人工可辨；④通称词是开放集合，写入全局词表会误伤跨书专名（如 `白影`、`黑城`、`飞刀`）。**用户最终选择 A 不扩词表**，否决 B 复核专用词表（需人工维护、收益边际）与 C 扩全局词表（改 merge/lint 契约）。
