# 变更记录

本文件在**仓库根**，记录 `scripts/` 与 `skills/novel-atlas/` 的行为变更；安装包内不附带。

## 4.67.0 — 2027-01-02

**伏笔入账收窄与跨批复核：模板只收显式伏笔；`merge` 写出 `foreshadow-review.json` 复核清单并支持 `foreshadow_overrides.json` 人工回收注记；`compare.md` 公式对齐实现（issue #4 其三）。**

- `scripts/batch_template.md`：伏笔入账句从「承诺、约定、赌约、交易条件、异象、威胁、给了没说用途的东西、似有所图都算」收窄为只收显式伏笔——具体线索 / 物件 / 预言 / 约定 / 身份疑点，有 `plant_evidence` 且后文预期解释或回扣；单章威胁、目标、计划、普通未决状态留在 `chapters.hook` / `summary`。仅影响以后抽取，存量书不回填。
- `scripts/novel_atlas/foreshadow_rules.py`：新增复核信号阈值常量 `REVIEW_HIGH_IMPORTANCE = 0.8`、`REVIEW_LONG_SPAN = 50`（只用于排序提示，不改状态派生与指标）。
- `scripts/novel_atlas/merge/foreshadows.py`：新增 `ForeshadowOverrideError`、`read_foreshadow_overrides`、`apply_foreshadow_overrides`（人工回收注记：先全量校验再写入，按 `chapters/` 第 `payoff_p` 个非空段回填 `payoff_evidence: {coordinate, quote≤120字}`，与 `hook_p` 同口径）、`build_foreshadow_review` / `write_foreshadow_review`（只收 `overdue`，字段 `id` / `content` / `plant_ch` / `last_mention_ch` / `thread` / `importance` / `keywords` / `signals`；信号 `same_thread_paid` / `high_importance` / `long_span`；按信号数、`importance`、`last_mention_ch` 降序与 `id` 升序稳定排序）。
- `scripts/novel_atlas/merge/pipeline.py` / `scripts/merge.py`：`apply_foreshadow_overrides` 在 `attach_mentions` 之后、`apply_status` 之前套用；`merge` 在 atlas 写成功后写 `<书目录>/foreshadow-review.json`（每次重写、LF、稳定），终端打印 `伏笔复核候选 N 条 → foreshadow-review.json`，`--json` 的 `stats` 增 `foreshadow_review` / `foreshadow_overrides`。无注记时 `atlas/`、`progress.json`、`merge-log.json` 逐字节不变。注记不合法（`id` 不存在/重复、条目 `evergreen` 或已 `paid`/`dropped`、`payoff_ch ≤ plant_ch` 或超已分析末章、`payoff_p` 越界、缺 `chapters/ch-XXXX.txt`、未知字段、非对象、非数组）→ `merge` 报错退出、不写 atlas、保留旧产物。
- **文档对齐**：`compare.md` 回收率公式改为 `status == paid` / 全部伏笔条数（原写 `payoff_ch` 非空），补 `planted`（未超期）与 `overdue`（已超期）区别；`schema.md` 补入账口径与人工回收注记段；`analyze.md` 第 4 步补 merge 后伏笔复核流程；`WORKFLOW.md` 目录树、改哪里表、4a 输入/产物与新增可选 `foreshadow_overrides.json` 重跑小节；`skills/novel-atlas/` 副本同步。
- **测试**：新增 `tests/test_foreshadow_review.py`（复核清单信号/排序/边界 3 例，注记合法与 19 种非法 3 例，merge 端到端 4 例，文档与模板对齐 3 例）。
- **升级注意**：`foreshadow-review.json` 是书根新增的派生物，不进 `atlas/` 也不入库；旧书目录重跑 `merge` 即生成。`foreshadow_overrides.json` 默认不存在，不加注记行为与 4.66.0 一致。方案见 `design/scripts/20270102-foreshadow-payoff-metric.active.md`。

## 4.66.0 — 2027-01-02

**张力锚点与钩子口径：`tension` 给五档锚点；钩子率统一为 `hook` 非空且 `hook_type` 非「无」五类枚举；新增批次 `hook_p` 段号，merge 按原文回填 `hook_evidence`（issue #4）。**

- `scripts/batch_template.md`：新增「逐章张力与钩子」——`tension` 五档语义锚点（0.1–0.2 松弛过渡 / 0.3–0.4 铺垫小摩擦 / 0.5–0.6 正面对抗 / 0.7–0.8 重大转折高危 / 0.9–1.0 高潮绝境，章内峰值、档内 0.05 微调）与交批前分布自检；章末钩子判定与写法；`hook_p` 段号写法（不算钩子时 `hook` / `hook_type` / `hook_p` 三字段都省略）。
- `scripts/novel_atlas/contracts.py`：`chapters` 新增可选 `hook_p`（int，段号），更新 `hook` / `hook_type` / `tension` 描述；`scripts/sync_docs.py` 同步 `schema.md`（批次输入）与 `error-codes.md`。
- **钩子率公式统一**：新增 `scripts/novel_atlas/hook_rules.py`（`is_hook` / `hook_rate`）作为 Python 侧唯一口径——`hook` 文本非空且 `hook_type` ∈ {悬念, 反转, 冲突, 危机, 爽点}；「无」、缺失、空值、非法值都不计。`compare.py`、`export/common.py` 改用该函数；`template/80-analysis.js` 新增 `isHook`，统一驱动钩子率、张力图钩子刻度、悬停「有钩子/无钩子」、章节明细 `.ch-hook`、钩子芯片与章节面板（旧数据 `hook_type=无` 但有文本的章一律显示为无钩子，档案文本不回写）。
- **钩子证据**：`lint_batch` 新增 `chapter_hook_p_invalid`（error：非整数 / <1 / 超本章段数）、`chapter_hook_p_not_at_end`（warning：不在最后 3 段，留一格容差）、`chapter_hook_p_orphan`（warning：`hook_p` 存在但 `hook` 缺失/为空或 `hook_type` 非五类枚举）；未写 `hook_p` 不报错，旧书零新告警。`merge/chapters.py` 按 `chapters/ch-XXXX.txt` 非空行取第 `p` 段回填 `hook_evidence: {coordinate, quote≤120字}`（逐字前缀、不加省略号）并移除 `hook_p`；书目录缺 `chapters/` 但批次含 `hook_p` 时 `merge` 报错退出。`validate` 复用 `EvidenceChecker` 校验落档 `hook_evidence`。
- **查看器**：章节详情面板「章末钩子」区在 `hook_evidence` 存在时多一行 `原文（chN:pM）：quote`；无证据/旧书不显示。
- **文档**：`schema.md` 最终档案 `chapters` 表补 `hook_evidence` 与张力说明、钩子率公式行；`compare.md` 公式行同步；`analyze.md` 证据段说明 `hook_evidence` 由 `merge` 回填并按证据校验。
- **测试**：新增 `tests/test_hook_rules.py`（公式、JS 同口径（node）、`hook_p` 校验、merge 回填、缺原文报错、`hook_evidence` 校验）；`tests/test_batch_input_docs.py` 增加模板锚点与 `hook_p` 断言；全量门禁见方案。
- **升级注意**：钩子率口径变化会让既有书与 demo 的钩子率数字下降（demo 2443 章 100%→96.1%、遮天 98/100→91/100、蛊真人 2281/2283→2104/2283），这是口径修正不是回归；旧书无 `hook_p`，`merge` 产物不变，无需重抽；新增 `hook_p` 只影响以后重抽的书。方案见 `design/scripts/20270102-metric-extraction-guideline.active.md`。

## 4.65.0 — 2027-01-02

**切批支持字数预算：`chunk.py` 新增 `--batch-chars` / `--batch-chapters`，默认仍是每批最多 10 章、不限字数；批界只落在章节边界（issue #3）。**

- `scripts/novel_atlas/batches.py`：新增 `BATCH_CHARS_WARN = 80000`、`build_plan` / `plan_of` / `BatchPlan`——按 `chunk_params.batch_chapters`（默认 10）与 `batch_chars`（默认 0 不限）算分批划分；`batch_chars > 0` 时按章序整章贪心装批、单章超预算独占一批、批号从 1 顺序编，`= 0` 时按全书章号公式（`--range ch50-` 仍从 batch-05 起）；缺 `chunk_params` 或缺键按默认值。`batch_range` / `batch_of_chapter` 增可选 `meta`。
- `scripts/chunk.py`：新增 `--batch-chars N`（每批正文非空白字符上限，默认 0，负数退出 2）与 `--batch-chapters N`（每批最多章数，默认 10，最小 1，否则退出 2）；两者登记进 `CHUNK_PARAMS`，默认 `chunk_params` 为六键。终端「批次原文」行按参数显示三种文案；默认模式有批次超过 80,000 字时给出警告并建议加 `--batch-chars`；设预算后某章正文长于批次预算独占一批时给出提示；两条都进 `--json` 的 `warnings`，`--json` 固定新增 `batch_chars`、`max_batch_chars`。
- `scripts/novel_atlas/chunking/write.py`：`write_batch_texts` 按 `build_plan` 分组；不加参数时 `chapters/`、`chapters-batch/` 与本版前逐字节一致。
- **读方接上同一划分**：`lint.py`（`check_mentions`、`check_brief_batch`、`check_brief_missing`）、`brief_batches.py`、`catalog.py::_window`（传 `book` 时读 `chunk-meta.json`，预算模式下不存在的批号无窗口）、`attrs_rules.py`（兜底章段）、`merge/pipeline.py`（待抽批次改用 `plan_of(cm)`，删除内联按位置切片；有 `--min-chars` 跳章的书 `progress.json` 与 `chapters-batch/` 同口径）。
- **文档**：`analyze.md`、`brief.md`、`batch_template.md`、`WORKFLOW.md`、`README.md`、`docs/功能文档.md`、`docs/ARCHITECTURE.md`、`contracts.py` 的「每批 10 章」规则句改为不依赖固定批宽；`analyze.md` 补 `--batch-chars` / `--batch-chapters` 用法与扩章重切口径（照抄 `chunk_params`，换参数等于全书重抽）；`sync_docs.py --write` 更新 `schema.md`、`cli-contract.md` 生成块。
- **测试**：`tests/test_batch_text.py` 新增划分纯函数、命令行分批/参数校验/续切前缀、两条警告共 14 例；新增 `tests/test_batch_plan_readers.py`（brief_batches / lint / catalog / attrs_rules / merge progress 契约 11 例 + 4 章小书按 2 章一批走完 `lint_batch --all` / `catalog` / `merge` 的端到端 1 例）；`test_chunk_legado.py` 默认与非默认 `chunk_params` 断言更新为六键。
- **升级注意**：回退到旧版后，用过 `--batch-chars` 或改过 `--batch-chapters` 的书不能继续用（旧版固定按 10 章分组会与已写批次错位）；默认参数的书可直接回退。方案见 `design/scripts/20270102-chunk-char-budget-batches.active.md`。

## 4.64.0 — 2027-01-01

**实体误并不加护栏，交给 merge 后复核：merge 收尾报别名并簇条数，`merge-log.json` 的并簇条目带两侧类型与首现章，复核步骤写进 analyze.md（bug #97）。**

- `scripts/novel_atlas/merge/cluster.py`：`alias_merges` 每条新增 `merged_type` / `merged_first_ch` / `target_type` / `target_first_ch`（取池记录的 `type` / `first_ch`）。只增不改；`same_id_merges` / `same_as_merges` 条目不变。
- `scripts/merge.py`：收尾在输出块后打印「别名并簇 N 条（按 `reason` 计数）」，再给一行复核提示——看 `alias_merges`，确属误并写 `merge_overrides.json` 的 `split`，白名单写错的删掉那一对，重跑 merge。没有别名并簇时不打印；`--json` 外壳不变。
- `skills/novel-atlas/references/analyze.md`：新增「merge 后复核别名并簇（建议长书执行）」一段。
- 决定：别名并簇不加类型 / 跨度护栏。真实误并两边同为 `character`，护栏拦不住；类型和跨度还会误伤改名、换形态的同一个角色。`shared_alias` 这一支仍只过 `split` 与同批共现两道闸。
- 文档与测试：`tests/test_merge.py` 断言新字段；`tests/test_merge_io_contract.py` 新增 `AliasMergeReviewHintTest`（两批共用专称别名的最小书跑 CLI，断言终端行与日志字段）。

## 4.63.0 — 2027-01-01

**整页背景图配置持久化：`--bg-image` 构建成功后写回 `meta.json` 的 `bg_image`，重建不再漏传。**

- `scripts/build.py`：`--bg-image` 语义三态（`default=None` 区分未传 / 传空串显式清空 / 非空覆盖）；新增 `--no-bg-image` 本次禁用；解析顺序 `--no-bg-image` > `--bg-image` > `meta.bg_image` > 无；`meta.bg_image` 认书目录相对路径或绝对路径，缺图在解析阶段报 `找不到背景图` 且不落产物；命令行传图构建成功后写回 `meta.bg_image`（可相对化到书目录时存 posix 相对路径，否则绝对路径），清空与写回在页面落盘后执行（构建失败不污染配置）；启用行打印来源（`meta.json` / `--bg-image`）。
- `scripts/novel_atlas/book.py`：新增 `clear_meta_keys`（显式删除 meta 键，配合 `--bg-image ""`；`write_meta` 跳过空值的既有语义不动）。
- 契约：未配置且未传参时页面输出逐字节不变；`--json` 输出不变；`skills/novel-atlas/references/cli-contract.md` 生成块随 default 变化重生成。
- 文档与测试：`docs/功能文档.md`、`README.md` 同步；`tests/test_bg_image.py` 新增 `MetaBgImageTest` 8 例（meta 相对 / 绝对路径驱动、命令行覆盖并写回相对 / 绝对路径、`--no-bg-image` 禁用且不改配置、`--bg-image ""` 清键、meta 缺图失败不落产物、CLI 缺图不写 meta）。
- 真实书迁移：凡人源图落 `output/凡人修仙传/bg.jpg`、`meta.bg_image="bg.jpg"`，`output/凡人修仙传/index.html`（single 内联）与 `demo/`（link 外链，产物同名 `bg-afcaf3f9c9c1.jpg` 无残留）按 meta 驱动重建；README 截图重拍。

## 4.62.0 — 2027-01-01

**泛称正名不再作为跨批身份依据：移除 `build_pool` 的同名自动合并，泛称正名的派生 id 撞车不算身份（`derived_collision`）。**

- `scripts/novel_atlas/merge/cluster.py`：
  - `build_pool` 不再按 `(正名, type)` 合并跨批记录（删除路径①与 `GENERIC_NAME_RE` 按 group 拆分特例），每条批次实体记录独立入池；留空 `id` 仍按 `name + type` 派生，池记录标 `_id_explicit` 记录 id 来源。
  - `identity_stage` 同 id 先按 type 分组（跨类型仍记 `type_mismatch` 不并，同类型组内照常并簇）；同类型组内全是泛称正名且全都没写显式 id 时不并簇，记入 `same_id_conflicts` 的 `reason: derived_collision`；任一边显式写 id（含占位名→真名沿用旧 id）仍并簇；非泛称正名保留同名留空派生兜底。冲突按 `split` / `cooccur` / `derived_collision` 顺序判定。
- `scripts/novel_atlas/merge/record.py`：`build_head` 对同名后续批次记录按批次顺序 `takeover` 覆盖 `desc` / `attrs` / `last_ch` / 当前所属（`absorb` 的 `_last_group` 只在 `takeover` 时更新），保持移除路径①前「后批覆盖前批」的字段语义；`collect_realm_vals` 只在簇内存在不同正名成员时统计，同名跨批进阶不算并存冲突。
- `scripts/novel_atlas/merge/entities.py`：`merge-log.json` 去掉 `name_merges`（summary 与顶层）；输出记录清理 `_id_explicit`；同 id 合并全部经 `same_id_merges` 记录。
- `scripts/novel_atlas/lint.py` + `diagnostics.py` + `lint_batch.py` + `merge/pipeline.py`：新错误码 `generic_name_id_required`——泛称正名、`id` 留空且无 `same_as`、而 `(正名, type)` 已在本批之前的批次（目录）出现时 error，提示沿用目录 id / 写 `same_as` / 手写可区分 id；新增 `entity_keys` / `add_entity_keys` 供 `--all`、`--batch` 与 merge 前逐批复查按批次顺序累计「目录已有同名」；跨批「同正名多个 id」提示改为「merge 不再按同名合并」并区分泛称正名。
- `scripts/catalog.py`：同一 `(正名, type)` 有多条实体时，标题追加「同名行末为 所属·首现章」、重复实体行末补 `group·chNN`（如 `甲长老｜character｜-｜e_x｜甲宗·ch10`），唯一正名的行与标题不变。
- **契约与文档**：`contracts.py` 的实体 `id` 说明补泛称规则（→ `schema.md` 生成块）；`scripts/batch_template.md` 第 2 条 id 规则补泛称三选一与「同名不再自动合并」（14490 字节，仍在 14500 门禁内）；`references/{schema,analyze}.md`、`references/error-codes.md`、`docs/功能文档.md` 同步。
- **测试**：新增 `tests/test_merge_generic_identity.py`（15 例：泛称同名都留空不并 / 占位名沿用旧 id 与 `same_as` 仍并 / 任一边显式 id 仍并 / 非泛称同名留空仍并 / 同名不同显式 id 不并 / 共享别名仍并 / 同名同 id 后批覆盖字段 / lint `generic_name_id_required` 六种正反例）；`tests/test_merge.py`、`tests/test_catalog.py`、`tests/test_reference_contract.py` 迁移依赖同名合并的旧夹具；`test_catalog` 新增同名区分行测试。
- **真实书验证**（清洗后的 `output/` 三本副本，原书 `output/` 未动）：凡人 2082→2094（9 组泛称误并拆开 + 叶家真灵世家 1 + 清洗未覆盖的同批同名对 吴风 / 霓裳仙子 2）、蛊真人 2251 不变、遮天 75 不变；三本 `validate.py` 通过（警告 38/151/2 与基线一致）、relations/briefs 0 悬空、`generic_name_id_required` 0 条、`catalog --before batch-176` 同名行带 `所属·首现章`。方案见 `design/scripts/20270101-generic-name-identity.active.md`。

## 4.61.0 — 2026-12-31

**实体同身份链接（批次新键 `same_as` + 同有效 id 兼容）与派生 id 对齐最终正名：占位名派生 id 被真名沿用造成的 `_2` 双实体并回一条。**

- `scripts/novel_atlas/merge/cluster.py`：
  - `UnionFind` 新增 `id_to_indices`（同 id 可能落在多条池记录：`X氏` 按 group 拆开、早批占位名派生 id 被后批真名沿用）；`build_pool` 剥掉 `same_as`，身份声明不进产物。
  - 新增 `identity_stage(uf, batches)`：同有效 id（池级）与 `same_as`（记录级，允许链式传递）都按普通 union 并簇（受 `split` 与同批共现约束，不 force）；目标不可解析、类型不符、记录显式 id 与 `same_as` 指向不同对象、被同批共现 / `split` 拦下时记入 `same_id_conflicts` / `same_as_conflicts`。
- `scripts/novel_atlas/merge/record.py`：`pick_head` 排序键前置「非泛称正名优先」——两字及以上且 `is_generic_alias` 判泛称的占位称呼降级（单字正名不降级）；簇内正名全是泛称或全非泛称时第一键打平，退化为原规则（频次 > 首现 > 批次序）。
- `scripts/novel_atlas/merge/entities.py`：输出时 8 位 hex 派生 id 若 `!= entity_id(最终正名, type)` 一律按最终正名重派（手写可读 id 不动），旧 id 保留在 `id_map`、重派腾出的旧 id 不被后来实体复用；重派清单写 `merge-log.json` 的 `id_realign`（仅非空时写）；`merge-log` 增 `same_id_merges` / `same_id_conflicts` / `same_as_merges` / `same_as_conflicts` 与对应 `summary` 计数。
- `scripts/novel_atlas/lint.py` + `diagnostics.py`：新错误码 `same_as_unknown`（非字符串或目录找不到实体）、`same_as_self_or_same_batch`（指向自身或本批实体）、`same_as_type_conflict`（两端类型不一致）、`same_as_conflict`（显式 id 与 `same_as` 指向不同实体 / 同批多实体争同一旧实体）；跨批 `check_cross_batch` 的「实体 id 被多个正名共用」由 error 改 warning（同 id 视为同实体链接，同批同 id 仍由 `id_duplicate` 拦住）。
- **契约与文档**：批次实体字段表增 `same_as`（`contracts.py` → `schema.md` 生成块）；`references/schema.md` 补同身份与派生 id 重派段与 `pick_head` 口径；`references/analyze.md`、`scripts/batch_template.md`（第 2 条 id 规则改写两层；字节门禁 14250 → 14500）同步；`references/error-codes.md` 重生成。
- **测试**：新增 `tests/test_merge_identity.py`（27 例：同有效 id、同 id 跨类型不并、`same_as` 链式、未知/类型/split/同批冲突、显式 id 与 `same_as` 不一致、`pick_head` 非泛称优先与单字不降级 / 全泛称退化、hex id 重派与 `id_map` / 旧 id 不复用、lint 四码）；`tests/test_lint_cross.py` 同 id 多正名改 warning 断言。方案见 `design/scripts/20261231-entity-same-as-id.active.md`。
- **真实书验证**（`.tmp/merge-verify-461` 副本，原书 `output/` 未动）：凡人 2086→2082（同 id 5 组：严氏、黑凤族妖女→筱虹、许仙子→许芊羽、血痣青年→陇东、涂道友→涂咬；4 个 hex 派生 id 重派；主正名另变 2 个：程长老→程天坤、血蛟→血毒）；蛊真人 2252→2251（商家太上大长老→商无界；7 个 hex id 重派含 6 个旧哈希实体；25 处同 id 跨类型不并记 `type_mismatch`）；遮天 75 不变；三本 `validate.py` 通过、关系/briefs 0 悬空、`catalog --before batch-176` 每条真名单一实体无 `_2`。

## 4.60.0 — 2026-12-31

**扩充泛称别名判定（`names.py` 的 `is_generic_alias`）：补上称谓/姓氏+称谓、衣着外貌+人物、排行亲属、身份词、器物兽类「修饰+类别」五类，止住共享别名触发的 `shared_alias` 误并。**

- `scripts/novel_atlas/names.py`：
  - 新增 `GENERIC_TITLE_SUFFIXES` + `GENERIC_COMPOUND_SURNAMES` + `_is_title_address`：单字前缀（姓或名首字）+ 称谓/「某」（如 白师妹、金兄、青道友、风某）与复姓表（欧阳/慕容/上官…）+ 称谓判泛称；两字以上名字/尊号 + 称谓（如 血光大人、宝花大人、天澜道友）仍按专称保留。
  - 新增 `GENERIC_RANK_RE`：排行/亲属称谓（二哥、七叔、四师母、大小姐、少爷…）判泛称。
  - 扩充 `_APPEARANCE` / `_ROLE` 词表：青袍、灰袍、紫袍、宫装、吊眉、驼背、中年、美妇、老妪、童子、女童、怪物、长老等组合（宫装女子、紫袍大汉、吊眉汉子、中年儒生…）。
  - `GENERIC_ALIAS_EXTRA` 补身份词：宫主、少门主、老魔、童子、女童、老妪、侏儒、本妃、仙子、大少、圣祖化身、美妇、少年、婆婆。
  - 新增 `GENERIC_OBJECT_RE`：保守修饰词表（颜色/材质/大小/数量/形态）+ 类别词表（珠/圆珠/剑/符箓/傀儡/灯/古灯/尺/细链/山峰/蟒/蛇/蜘蛛/猿/雕/麒麟/巨蟹/熊/尸/怪物/影…）判器物兽类泛称（雷珠、巨蟒、古灯、银色傀儡、黑色山峰、金猿、迷你麒麟…），不做任意字通配以免误伤独有宝物正名。
- **效果**：真实书副本重跑 `merge.py` 验证，凡人 `shared_alias` 合并由 140 条降至 10 条，实体数 1956 → 2086；白果儿与白梦馨、白瑶怡 9 人合体、青元子 5 人、金青 5 人、元刹 3 人等误并全部拆开；`血光`（血光/血光圣祖/血光圣祖化身）靠保留的 `血光大人` 专称仍正确合并。蛊真人、遮天无 `shared_alias` 变化。
- **lint 口径**：不豁免；存量批次复跑 `lint_batch.py` 会新增 `mention_generic_alias` error（凡人副本 116 条）与 `entity_alias_generic` warning，需按新口径修批次；`merge.py` 在存在 lint error 时仍默认拒绝，需先修批次或显式 `--allow-lint-errors`。
- **文档与测试**：`references/analyze.md`、`references/schema.md`、`scripts/batch_template.md` 更新泛称示例；`tests/test_merge.py` 的 `GenericAliasTest` 迁移并新增各形态泛称/专称与「共享 `甲师妹` 不并簇、共享 `甲光大人` 仍并簇」复现；`sync_skills.py` 生成副本；方案见 `design/scripts/20261231-expand-generic-alias-rules.active.md`。
- **未做**：不改 `merge/cluster.py` 的 `shared_alias` 自动并簇机制；不重跑 `output/` 原书与 `demo/`；`chapters/` 与 `out/` 存量批次未清洗（残留 `天澜道友`、`宝花大人`、`血光大人`、`灰色小剑符箓`、`人面蛟`、`月天`、`绿肤韩立`、`圣蟹` 等 10 条 `shared_alias` 合并）。

## 4.59.0 — 2026-12-31

**「重要人物」牌匾改由实体 `important === true` 驱动（按实体类型显示重要人物 / 重要势力 / 重要器物 / 重要妖兽），牌匾样式迁入基础 CSS。**

- `template/05-entity-tags.js`：`has_bio` 规则触发条件由「`entity_briefs` 存在非首现单章生平检查点」改为 `item.important === true`；文字按 `TYPE_NAME` 拼 `重要` + 类型名（character 重要人物 / org 重要势力 / item 重要器物 / creature 重要妖兽，未知类型回退重要人物）；`title` 由「有生平时间轴与完整介绍」改为「重要角色（important 标记）」。删除不再有消费方的 `bioLastChSet` / `bioLastChForReader` / 缓存与 `entityTagCtx().bioLastCh`；`entityTagCtx()` 保留返回 `{ cutoff }`，`buildEntityTagNodes(item, ctx, slot)` 签名与各调用点不动。
- **牌匾样式基础化**：`.ent-tag-bio` / `.ent-tag-bio-text` / `#wiki .card .n .ent-tag-bio`（含 `__ASSET__:template/entity-tag-bio.svg` 引用）从 `template/entitybriefs.feature.css` 原样迁入基础 `template/83-theme-chrome.css`；`entitybriefs.feature.css` 仅剩生平时间轴样式。牌匾不再依赖 `entity_briefs` 功能注入，无 `entity_briefs` 的书也会带牌匾 CSS 与 SVG 资产（页面输出与引入前不再逐字节一致）。
- **显示效果**：牌匾仍显示在百科卡片名字旁与实体面板标题旁（`name` 槽），不随阅读进度隐藏。真实书覆盖由旧生平检查点集合扩为 `important` 集合：凡人 10→15、蛊真人 9→23、遮天 0→9（无旧牌匾实体丢失）。
- **文档与测试**：`references/{brief,schema,web-contract}.md`、`template/README.md`、`docs/ARCHITECTURE.md`、`docs/功能文档.md` 改口为 `important === true` 同源；`tests/test_entity_tags.py` 改为按 `important` 四类文字断言、删除 `bioLastChSet` 旧测试并断言牌匾样式在基础 CSS、`entitybriefs.feature.css` 不再含 `.ent-tag-bio`；`demo/index.html` 与 `output/凡人修仙传/index.html` 重建。方案见 `design/template/20261231-important-tag-by-important.active.md`。

## 4.58.0 — 2026-12-31

**重要角色复核表（`brief.py targets --review`）降噪：首现前倒挂红旗、正名泛称沉底、共享别名剔除。**

- `novel_atlas/briefs/importance.py`：
  - `counting_names(entity, primary_norms, shared_norms=None)` 新增可选 `shared_norms`（默认 `None` 保持旧调用语义），非正名别名若同时被 ≥2 个 character 的计入名称共享则剔除并记 `excluded_aliases` 的 `撞别名` 原因；新增红旗 `别名撞他人别名被剔除`。
  - 新增红旗 `正名是泛称/单字`（正名命中 `is_generic_alias`）：正名仍计入统计，但候选用 `bad_primary` 为第一排序位沉底（在 `--top` 截断前生效，`marked` 保持 atlas 顺序）。
  - 新增红旗 `首现前命中倒挂`：`first_ch > 1` 时行内新增 `pre_chapters`（并集出现章中 `< first_ch` 的章数），`pre_chapters ≥ 10` 且 ≥ 该行 `chapters` 的 50% 即打旗；章数/提及口径不变、不硬截断（避免误杀传说尊号提前提及）。
  - 不扩 `names.py` 泛称词表，不改 `--approve` / `--from-important` / merge 吸收的既有契约，`--review` 仍全程只读不写书目录。
- 文档：`references/brief.md` 的 `--review` 口径段同步计入清洗规则、`pre_chapters` 指标、排序沉底与三条新红旗；`sync_skills.py` 生成 `na_briefs_importance.py` 等副本。
- 测试：`tests/test_important_review.py` 新增 `ReviewSignalCalibrationTest`（首现前倒挂阈值、正名泛称沉底与截断前生效、共享别名剔除与旧调用兼容、同名正名不误剔、marked 顺序保持，全用虚构代号）；三本真实书只读回归与打包重装验证。方案见 `design/scripts/20261231-important-review-signal.active.md`。

## 4.57.0 — 2026-12-31

**重要角色 `important` 补成全书复核闭环：分析期可执行判据、书级只读复核表（`targets --review`）与书级补标入口（`targets --approve` + `merge_overrides.json`）。**

### 抽取与分析

- **`important` 抽取口径细化**：`references/analyze.md` 的 `important` 条目扩为可执行短清单（判定三问：主线受损 / 关键势力器物异兽 / 跨篇章独立线；只看本批 10 章窗口边界——结尾露一面或拿不准的不标、留待 merge 后复核，因为 merge 只并集不撤回；常见误标反例；`name` 优先用读者熟悉的称呼、本名与尊号进 `aliases`）。源文件 `scripts/batch_template.md` 的 `important` 一句话同步改写（保持 ≤14250 字节门禁并留有余量，副本由 `sync_skills.py` 生成）。不扩充 `names.py` 泛称词表、不清存量别名（分析期泛称提示与目录过滤已在 4.56.0 落地）。

### `brief.py targets` 三模式

- **互斥必选三模式**：`targets` 参数改为 `add_mutually_exclusive_group(required=True)`：`--from-important`（现有写 `bio_targets.json` 行为完全不变，0 目标退出 1 不覆盖）、`--review`（只读书级复核表）、`--approve REFS`（写书级 important override）。新增 `--top N`（默认 30，仅与 `--review` 同用；非正整数或与非 `--review` 模式同用时退出码 2）。
- **书级复核统计（`novel_atlas/briefs/importance.py`）**：纯函数模块，由 `briefs/__init__.py` 导出，CLI 只做参数、读盘与输出。复用 `merge.frequency` 的 `read_chapter_texts` 与 Aho-Corasick `count_name_mentions`（与 merge 全文提及同口径，不调 LLM）。`counting_names` 过滤词表泛称、归一长度 <2、撞其他实体正名的别名并静默去重，返回计入名称与带原因（泛称/过短/撞正名）的 `excluded_aliases`；`review_important` 汇总 `mentions`（次数和）与 `chapters`（出现章集合**并集**大小）、`degree`（关系端点次数）、`checkpoints`、`has_desc`、`top_names`（贡献前 3），输出 `marked`（`important is true` 的 character，保持 atlas 顺序）与 `candidates`（其余 character 按出现章数 → 提及次数 → 关系度 → 检查点数 → id 排序取前 `top_n`；无 `chapters/` 正文时 `chapters_available=false`、频次与章数为 0，自然退化为按关系度/检查点排序）。六种提示红旗（不自动判 true）：`泛称别名被剔除`、`别名撞他人正名被剔除`、`别名主导`（单别名 ≥80% 提及）、`多别名/多合并 id`（≥6 别名或 ≥3 合并 id）、`同名跨类`、`无关系`。人读输出两张 Markdown 表，`--json` 输出结构化结果；全程只读不写书目录。
- **补标入口（`targets --approve`）**：用 `resolve_character_refs` 把逗号分隔的 id/派生 id/唯一正名解析为 character id（支持中英文逗号）；任一解析失败、非 character、名单为空、`merge_overrides.json` 损坏或其 `important` 非法时退出码 1 且不写任何文件。通过后用 `atomic_write_text` 原子写回（`indent=2`），去重并入 `important` 列表且原样保留 `merge`/`split`/`canonical` 等其它键，幂等不重写。输出新增/已有数量并提示重跑 `merge.py` 生效（不自动跑 merge/build）。

### merge 吸收 `important` override

- `merge/overrides.py` 新增 `important_ids(overrides)`（非空时校验字符串数组，否则 `SystemExit` 快速失败）；`merge/entities.py` 的 `merge_entities` 开头先校验，在最终 `out` id 确定后把命中 `important` 白名单的实体置 `important: true`（与批次 true 并集、只 true 输出），对未在最终输出出现的 override id 在 `merge_log["summary"]["important_override_missing"]` 记缺失数量、顶层 `merge_log["important_override_missing"]` 记缺失 id 列表并终端提示。**仅当配置了非空 `important` override 时写入上述键**——未写该 override 的老书 `entities` 与 `merge-log.json` 保持逐字节不变；`merge/pipeline.py` 零改动。
- **文档与测试**：同步 `references/analyze.md`、`brief.md`、`schema.md` 与 `sync_docs.py` 生成的 `cli-contract.md`；新增 `tests/test_important_review.py`（12 个纯函数与 CLI/merge 闭环测试，全用虚构代号）；方案见 `design/scripts/20261231-important-review.active.md`。


## 4.56.0 — 2026-12-31

**分析期不写泛称别名：模板 / 流程口径、warning 文案与目录过滤。**

- `scripts/batch_template.md` 常见错新增第 6 条：`aliases` 只写专称（本名、尊号、专属外号，如「清虚公子」）；身份、职务、外貌、类别泛称（道友、公子、长老、巨汉、白衣少女、李氏、地灵…）不写，拿不准不写；lint 报 `entity_alias_generic` 时是泛称就删。为过 14250 字节门禁替换式压缩同文件旧措辞（最终 14140 字节）。
- `analyze.md` 第 3 步与 `schema.md` 的 `aliases` 说明同步同一口径；`contracts.py` 的 `entities.aliases` 说明改为「专称（本名 / 尊号 / 专属外号）；身份、职务、外貌、类别泛称不要写」并经 `sync_docs.py --write` 更新生成块。
- `lint.py` 的 `entity_alias_generic` 保持 warning（词表可能误伤专称，不升 error、不阻断 merge），文案改为「像身份 / 职务 / 外貌 / 类别泛称，不指向具体的人：泛称不要写进 aliases（会污染展示与提及频次统计）；确为原文专称可保留」。
- `catalog.py` 实体目录（紧凑 / 全量 / legacy）渲染时过滤泛称别名，避免旧批次泛称别名经目录传染后续批次；省略计数与截断判断同口径。
- 不改 `names.is_generic_alias` 词表、不清理存量别名、不把 warning 记入 `failures.jsonl`（避免 hints 上下文膨胀）。方案见 `design/scripts/20261231-generic-alias-analysis.active.md`。

## 4.55.0 — 2026-12-31

**分析期实体重要度 `important`；merge 任一为真；`brief.py targets --from-important` 筛目标角色。**

- 批次契约 `entities` 新增可选布尔字段 `important`（`contracts.py` 单一源，同步 `schema.md` 批次输入/输出字段表与 `batch_template.md`）：四类 entities（character / org / item / creature）均可标，缺省等价 `false`；`lint.py` 对非布尔值报 `entity_important_invalid` error，`validate/schema.py` 同样校验输出；`analyze.md` 第 3 步给出判定口径（主角 / 核心配角 / 关键势力、器物或异兽写 `true`，龙套与一次性道具省略）。
- `merge/record.py::absorb` 取并集（任一记录为 `true` 即 `true`，`false` 不覆盖 `true`），`build_head` 只在为真时保留字段；老书与全 `false` 的书 `atlas/entities.json` 产物不变。
- `brief.py` 新增子命令 `targets --from-important`：从 `atlas/entities.json` 筛 `important: true` 的 character 写入书根 `bio_targets.json`（覆盖写，`--json` 返回 `targets` / `count`）；0 个目标退出码 1 且不覆盖已有名单。纯函数 `briefs/core.py::important_target_ids`。
- 与 4.53.0 首现简介完整性无关（`important` 不是豁免理由）；不改「重要人物」牌匾（`has_bio`）。方案见 `design/scripts/20261231-entity-importance.active.md`。

## 4.54.0 — 2026-12-30

**常见属性种子清单；拆分布局开关并取消内容暗键。**

- 新增 `skills/novel-atlas/references/attrs.rules.seed.txt`（`# attrs-rules/1` 格式，20 键：`[canon]` 18 + `[transient]` 2）；analyze 第 2.6 步动作固化为「复制种子 → 删掉本书不适用键 → 增补本书专有键 → 落盘 `<书>/attrs.rules.txt`」。
- 删除 `collections.py::GENERIC_ATTR_KEYS`，内容属性不再有暗键：书级 `attrs.rules.txt` 是唯一真相，`catalog.py` 列出的即全部可用内容键。`mainStamp` / `extent` 拆出为 `LAYOUT_ATTR_KEYS`（地图布局开关，始终允许、不受内容词表剔除、不属于内容属性词表）；`attrs_rules.py::declared_keys` / `clean_attrs` 改为按布局开关允许与保留（`clean_attrs(attrs, rules, *, layout_keys=LAYOUT_ATTR_KEYS)`）。
- 图鉴条目字段校验（`lint.py`、`validate/collections.py`）允许键起点改为空集，只允许图鉴声明字段与其 aliases，非声明字段仍报 `collection_attrs_undeclared` warning。
- 契约收紧迁移：已有 `attrs.rules.txt` 的书若写了原 `GENERIC_ATTR_KEYS` 内容键（`修为` / `所属` / `所属势力` / `身份` / `状态` / `结局` / `生死` / `驻地`）而未声明，升级后 `lint_batch.py` 报 `attrs_key_undeclared` error 并阻断 merge；把这些键显式补进书级规则或归一即可。无规则书行为不变。
- 样例书 `output/凡人修仙传`：3 处地点 `所属势力` 按 `places/derive.py::OWNER_KEYS` 核对为正式契约键，在 `attrs.rules.txt` 显式声明；`lint_batch.py --all` 0 error、重跑 `merge.py` / `validate.py` 通过、`catalog.py` 列出全部可用内容键。方案见 `design/scripts/20261230-attrs-rules-seed.active.md`。

## 4.53.0 — 2026-12-30

**首现简介完整性校验：缺失首现 brief 报 error（bug #96 关闭）。**

- 新增 `brief_targets` / `brief_targets_for` / `group_brief_targets`（`brief_batches.py`）：全书去重后的 entities / places / concepts 按 `first_ch` 归批（`batch_of_chapter`），得到每批必须覆盖的首现条目；新增 `is_legacy_brief_book`：整本书无任何 `briefs-NN.json` 且批次仍有残留 `desc` 视为 legacy，跳过完整性校验。
- `lint.py::check_brief_batch`：条目解析改用全书 `entries`（去掉 `upto` 限制，老书“后写条目、早 first_ch”可在首现章段批次补写首现简介）；新增覆盖校验，本批目标条目缺检查点报 `brief_missing_checkpoint`（error，聚合文案列前 5 条 + 总数）；新增 `check_brief_missing` 处理整份 `briefs-NN.json` 缺失；`diagnostics.py` 登记新错误码并同步 `error-codes.md`。
- 拦截入口：`lint_batch.py --batch briefs-NN`、`--all`（含无 briefs 文件的批次）、`merge.py` 合并前复查一致报 error / 拒绝合并；`--batch batch-NN` 不变。
- 文档同步 `brief.md` §1.5、`analyze.md` 第 3 步、`schema.md` 首现简介批次生成块（`contracts.py`）；`bug.md` #96 移除。
- 方案见 `design/scripts/20261230-brief-completeness.active.md`。

## 4.52.0 — 2026-12-30

**属性键规则收敛为封闭词表：只留 `[canon]` + `[transient]`，未声明键报 error，抽取前必建规则。**

- `attrs.rules.txt` 格式收口：删除别名（`key = alias`）、`[drop]`、`[strict]` 语法与语义，只保留 `[canon]`（规范键）与 `[transient]`（可写、merge 移除）两节一行一键；有规则文件即封闭词表，`clean_attrs` 剔除临时键与未声明键；删除 `build_alias_map` / `validate_rules` / `KINDS`，解析报错带行号（未知节含旧 `[drop]`/`[strict]`、重复节/键/跨节重复、`=` 别名写法等）。
- 未声明键从 warning 升为 error：`lint_batch.py` 报 `attrs_key_undeclared` error（`diagnostics.py` 等级改 `LEVEL_ERROR`），`merge.py` 合并前复查拒绝合并；`attrs_key_undeclared` 文案改为提示改用已有规范键或由父 agent 在规则文件登记新键。
- 规则建立时机改为 analyze 第 2.6 步（必做，抽取之前整本一次）：按本书设定起草小词表、一个概念只定一个名字、不从批次观察 dump 键、子 agent 不得改规则文件；`catalog.py` 属性键约定改为列出全部规范键 + 临时键，供抽取时选用。同步 `analyze.md`、`schema.md`、`batch_template.md`、`功能文档.md`、`error-codes.md`（生成块）。
- 样例书 `output/凡人修仙传` 重做规则并清理旧批次：规范键 475 → 46、临时键 11、规则文本 1,684 → 216 chars；212 个批次清理同义/长尾键（属性条目 5,602 → 5,380，丢弃 91 个长尾旧键），`lint_batch --all` 0 error、`merge` 重建 atlas、`validate` 通过；旧批次备份 `.tmp/old-attrs-batches/`。
- 方案见 `design/scripts/20261230-attrs-rules-closed-vocab.active.md`；`bug.md` #90（catalog 不列规范键）随 `catalog.py` 列出全量词表关闭。

## 4.51.0 — 2026-12-30

**属性键规则改为纯文本行格式 `attrs.rules.txt`，不再读取旧 `attrs.rules.json`。**

- `attrs_rules.py`：`RULES_FILE = "attrs.rules.txt"`，新增 `parse_rules_text(text)` 返回 `(rules, problems)`；文本首行 `# attrs-rules/1`，分节 `[canon]` / `[transient]` / `[drop]` / `[strict]`，`key = alias1, alias2`（分隔符 `,` / `，` / `、`），`[transient]` 带 `=` 的行为 `kind=transient` 规范键；解析后仍组装原规则 dict，下游归一/剔除/快照/lint/catalog 逻辑不变。解析报错带「第 N 行」，`load_rules` 汇总退出。
- 旧格式不兼容：书里只有 `attrs.rules.json` 时 `load_rules` 直接报错提示转换或删除，不静默丢规则。
- 文案与文档同步到 `attrs.rules.txt`：`catalog.py` 属性键约定头、`diagnostics.py` / `lint.py` / `merge/pipeline.py` 提示、`batch_template.md`、`schema.md`（新格式示例与字段说明）、`error-codes.md`、`功能文档.md`。
- 样例书 `output/凡人修仙传` 规则迁移为 `attrs.rules.txt`（475 规范键 + 11 临时键 + 2 别名，15,181 → 1,684 chars），解析结果与旧 JSON 逐项等价比对通过；旧文件备份到 `.tmp/old-attrs-rules/`。

## 4.50.0 — 2026-12-29

**地图标记简化：下线 `atlas.markers`，符号改由 `places[].type` 推导，`nodes[].marker` 仅保留 `none`；地点 overrides 支持人工 `type`。**

- 删除 `map_layout.atlas.markers` 及其契约常量、校验、裁剪过滤与渲染读取（`map/contracts.py`、`map/audit.py`、`validate/places.py`、`cutoff.py`、`00-foundation.js`、`60-map-surface.js`、`65-map-overlays.js`、`map/derived.py`）；旧字段不迁移、静默忽略，`bug.md` #86 随下线关闭。
- `nodes[].marker` 成为唯一符号覆盖入口，只允许 `"none"`（不画几何符号、不占标签保留框）；`validate` / `audit` 对非 `none` 值报 error；补进 `schema-spatial.md` 的 `nodes[]` 字段表与契约速查。
- 节点几何符号默认按 `places[].type` 推导（city/town/village/market→方、sect→三角、cave→菱、island→圆、其余→点），无 `type` 时按地名兜底；删除 `danger` 类型及其绘制、正则分支；局部图补传 `ref` 同口径推导；自动配图口径不变（`place_type` 池 → 渡口/岛礁/海上山 → 地名兜底，`marker: "none"` 仍只阻断地名兜底配楼）。
- `place_levels.overrides.json` 支持人工 `type`：`merge/places.py` 拆 `OVERRIDE_FIELDS = PLACE_FIELDS + ("type",)`，`apply_place_overrides` 套用 `type`，读取时按 `PLACE_TYPES` 越界早停；`places.py write` 不把自动推导的 `type` 回灌 overrides；`analyze.md` / `SKILL.md` / `map.md` 同步。
- 另含未单独发版的纸纹迁移：背景纸纹改为独立 `template/paper-grain.svg`，CSS 以 `__ASSET__:template/paper-grain.svg` 引用（single 内联，assets / link 拷到 `assets/template/`）。

## 4.49.0 — 2026-12-28

**基础层统一标签机制 + 生平牌匾：派生徽标走注册表与槽位，有生平的实体在百科卡片与实体面板亮出「生平」牌匾。**

- 基础层新增 `template/05-entity-tags.js`：`ENTITY_TAG_RULES` 注册表（`text_safety` / `geo_status` / `has_bio`）与 `buildEntityTagNodes(item, ctx, slot)` 槽位渲染器，只读、纯函数判定、每次渲染全量重算；删除 `00-foundation.js::textSafetyBadge` 与 `tpl-spoiler-badge` / `tpl-geo-warn-badge` 模板，6 处简介徽标调用点与地点志 warn 分支改走槽位渲染器，DOM / 文本 / 视觉等价。
- 生平标签 `has_bio`：基础层按 `entity_briefs` 的非首现单章生平检查点（与 `briefProjection().lastCh` 同口径）派生，首现起常显；展示在百科卡片名字旁与实体面板 `.ent-name` 标题旁，DOM 为 `.ent-tag-bio` + `.ent-tag-bio-text` 文本节点（文案「生平」，`title` 悬停说明）。
- 独立牌匾资产：新增 `template/entity-tag-bio.svg`（134×46 海棠委角朱砂牌匾，去 `<text>` 与 `ir-emboss` 滤镜，只留背景与米金内纹）；`entitybriefs.feature.css` 以 `__ASSET__:template/entity-tag-bio.svg` 引用，`export/assets.py::asset_source` 新增 `template/` 前缀解析（single 内联 data URI，assets / link 拷到 `<out>/assets/template/`），`sync_skills.py` 同步平铺 `.svg`；印文浮雕感由 CSS `text-shadow` 实现。
- 辅助级徽标同族轻量对齐：`.spoiler-badge` 与 `.geo-badge.warn` 改为透明底 + 米金细线 + 宋体字，不再铺底色。
- 契约与文档：`web-contract.md` / `brief.md` / `功能文档.md` / `ARCHITECTURE.md` / `template/README.md` 更新（功能注入条件不变，基础层标签机制对所有书生效，无 `entity_briefs` 的书不渲染 `has_bio`）；版本 4.49.0；skill 副本同步；方案见 `design/template/20261228-entity-tag-mechanism.active.md`。

## 4.48.0 — 2026-12-28

**简介按阅读进度三档递进：首现/生平概要 → 越过最后生平检查点后显示完整版人物介绍。**

- 切片：`atlas/entity_briefs.json` 与书根同构，在检查点之后附带 `{entity, desc}` profile 记录；`merge.py`、`brief.py apply` / `profile-apply` 写回时同步维护，`validate.py::check_entity_briefs` 分别按检查点与 profile 规则校验。
- 投影：`cutoff.py::filter_data` 与 `template/86-entitybriefs.feature.js` 统一按「最后一个非首现单章窗口的生平检查点章 `chₙ`」放行 profile：`c < chₙ` 显示 ≤cutoff 最后一条生平概要且冻结副本不含完整版文本；`c ≥ chₙ` 且有 profile 显示完整版 `desc`，无 profile 保持最后一条概要；只有首现检查点时不放行完整版，无检查点老书维持 `desc + unbounded`；生平时间轴只渲染带数字 `ch` 的检查点。
- 生成侧不变：生平与完整版仍由同一个 `profile-pack / profile-apply` 一次产出、一次原子写回。
- 文档、测试与 skill 副本同步；方案见 `design/scripts/20261228-profile-desc-progression.active.md`。

## 4.47.0 — 2026-12-27

**分析期只写首现简介进生平，完整版简介由后置可选步骤生成。**

- 分析期新增伴生文件 `out/briefs-NN.json`：与主批次同批号、同一步产出，只为本批首次登场的 `entities` / `places` / `concepts` 各写一条单章首现检查点（`ch == first_ch`、`window == [ch, ch]`、`summary` ≤100 字且依据首现批次 10 章内已知信息、`coords ≤ ch` 或省略）；`lint_batch.py --batch briefs-NN / --all` 校验并登记新错误码，`merge.py` 汇总进书根 `entity_briefs.json` 与 `atlas/entity_briefs.json`（三类域按实体 `id_map`、地点规范名、概念 `(kind, 正名)` 映射），按 `(entity, ch)` 合并并保留已有 profile 与检查点。
- 主批次契约移除 `entities` / `places` / `concepts` 的 `desc`：批次残留 `desc` 报 `batch_desc_residual` warning；新式批次（同批号有 `briefs-NN.json`）在 merge 时清理 `desc`，存量无 briefs 批次的书按方案偏差保留既有 `desc` 合并，产物不变。
- `brief.py` 职责收口：`pack / apply` 与 `profile-apply` 不再生成或接收单章首现检查点（报 `brief_first_checkpoint_reserved`），只生成 50 章窗口检查点与 profile 完整版 `desc`（≤150 字）；`validate_checkpoints` / `entity_briefs` 扩展支持三类域，`brief.py show` 支持三类域名称。
- 投影：`cutoff.py::filter_data` 与 `template/86-entitybriefs.feature.js::applyBriefDesc` 把 ≤cutoff 最后一条概要回写到 entities / places / concepts 的 `desc`（`_text_safety.desc = "safe"`，跳过 `_structure_only`）；无检查点的条目退回各自 `desc`；无 `entity_briefs` 的书页面逐字节不变。
- 真实书回归：凡人 / 蛊真人 19 个目标角色首现检查点复核保留，两本书 `desc` 与 profile 保留，重跑 merge/validate/build 并重建页面与 demo。文档、schema / brief / web-contract / analyze / README / 功能文档 / ARCHITECTURE 与 skill 副本同步；方案见 `design/scripts/20261227-analysis-first-brief.active.md`。

## 4.46.0 — 2026-12-27

**补首现检查点：有生平的实体从首次登场章起就有简介，不再出现首检查点前空白。**

- 检查点生成：`brief.py pack` 识别上一检查点为首现单章窗口（`window = [ch, ch]`）时，下一窗口回到常规 50 章对齐（不再按 `prev.ch + 1` 切成非对齐边界）；`brief.md` 明确首个检查点固定在 `first_ch`（`--up-to <first_ch> --window 1`，只写登场时读者已知的信息），之后按 50 章滚动。投影与前端渲染逻辑不变，现有「取 ≤cutoff 最后一条概要」自动生效。
- 真实书回归：凡人 / 蛊真人 19 个有生平角色补齐首现检查点；同步按原文首次出现修正明显错误的 `first_ch`（凡人南宫婉 1→182、银月 1→614、紫灵仙子 1→403、大衍神君 1→798；蛊真人方正 1→2、凤金煌 1→365、凤九歌 1→406、黑楼兰 1→427、巨阳仙尊 1→426、紫薇仙子 1→1052），并修正对应批次记录后重跑 `merge`；清理大衍神君 6 条早于 `first_ch` 的旧检查点。两本书逐角色验证「首现前实体不可见、首现章起简介为首现概要」，重建两本书页面与 demo。
- 测试：新增首现检查点通过校验、首现后 pack 窗口对齐、Python/JS 首现简介投影一致性测试。方案见 `design/scripts/20261227-brief-first-checkpoint.active.md`。

## 4.45.0 — 2026-12-27

**取消 `desc_by_ch`：实体简介在阅读进度下改取最近一条生平概要，不再生成按章简介快照。**

- 投影：`cutoff.py::filter_data` 与页面 `cutForReader`（`86-entitybriefs.feature.js` 包装）对有生平检查点的实体，简介取 `entity_briefs` 中 `ch ≤ cutoff` 的最后一条 `summary`（还没读到第一条时为空串，`_text_safety.desc = "safe"`）；没有生平的实体退回全书视角 `desc` 并标 `unbounded`。`_text_at` / `textAt` 去掉 `desc` 的 `*_by_ch` 特例，`attrs_by_ch` 与 `lore_by_ch` 不变。
- 停止生成与接收：`brief.py profile-apply` 只收 `{entity, desc, briefs?}`，再传 `desc_by_ch` 按 `profile_extra_fields` 报错；`profile-pack` 证据包不再带 `entity.desc_by_ch`；`merge.py` 在旧字段清理处统一丢弃 entities / places / concepts 的 `desc_by_ch`，`merge/record.py` 不再跨批合并该字段。
- 校验提示：`lint.py` 的 `entity_desc_spoiler` 不再以「有没有 `desc_by_ch`」为豁免条件（批次里没有生平）；`validate.py` 改为「desc 含回收期措辞且该实体没有生平检查点」才警告。
- 真实书回归：`凡人修仙传`、`蛊真人` 书根 `entity_briefs.json` 的 profile 记录删掉 `desc_by_ch` 并重跑 merge；凡人 atlas 的 893 实体 / 358 地点 / 641 设定不再带该字段；浏览器实测韩立 cutoff 50/300/900/2411 简介分别为对应生平概要，无生平的齐云霄显示全书视角 `desc` + 「简介含全书信息」；两本书页面与 demo 重建。

## 4.44.0 — 2026-12-27

**别名合并改按全文提及频次、独立记载与共现证据判定，废弃 `desc` 别名桶启发式。**

- 新增 `merge/frequency.py`：用 Aho-Corasick 扫描 `chapters/` 正文，统计候选称呼的全文提及次数与出现章集合；`merge.py` 将 `name_freqs` 传入 `merge_entities`，`pick_head` 改按「全文提及频次高 > 首现章早 > 出现批次早」选主记录（无频次时退回批次摘要命中）。
- 别名恰好是别人正名时不再靠 `desc` 是否点名 owner 判断别名桶，并删除 `allow_cooccur=True` 绕过：白名单强制合并记 `reason: whitelist`；同批共现或 `split` 记 `cooccur`；目标有独立记载（`attrs` / `power_history` / `lore` / `collection` / 非模板自述 `desc` / 关系端点）记 `independent`；纯占位桶但目标全文频次不低于 owner 主名 1/10 记 `frequency_ratio`；无频次证据记 `not_bucket`。仅无独立记载、无共现且频次明显偏低（`< 1/10`）的纯占位桶才自动并簇（`reason: alias_bucket_evidence`）。
- 别名↔别名共用别名同时是第三方正名时同样先过正名冲突检查；`alias_conflicts` 新增 `reason`、`owner_mentions`、`target_mentions`、`cooccur_chapters` 诊断字段；终端提示补充原因。
- 真实书回归：`凡人修仙传` 撤掉临时兜底后韩立不再吸收厉飞雨（`性格` 恢复「谨慎、能忍、手段果决」），`e_lifeiyu`/`e_lishixiong` 仍正确归拢；`蛊真人` 8 个旧 `desc` 别名桶簇改记冲突（核心人物不意外碎裂），`merge_overrides.json` 增补 canonical 固定 `e_yanhuang_leize → e_heipao_guxian` 保持角色类型；同步文档、测试与 skill 副本并重建两本书页面。

## 4.43.0 — 2026-12-27

**`desc_by_ch` 纳入人物档案流程：完整版介绍、按章简介与生平检查点一次生成写回。**

- `brief.py profile-pack` 证据包补齐 `briefs[].coords` 与当前 `entity.desc_by_ch`（无则 `{}`）供重写参考。
- `brief.py profile-apply` 输入扩展为 `{entity, desc, desc_by_ch?, briefs?}`：新增 `desc_by_ch` 校验（正章号键、不早于 `first_ch`、不超总章数、值非空、无回收期措辞、按章号排序）与 `briefs` 校验（复用检查点校验、实体必须与档案一致）；一次调用原子写回书根 `entity_briefs.json`（profile + 合并检查点）与 `atlas/`（`entities[].desc` / `desc_by_ch` 与 `entity_briefs` 切片）。
- 书根 profile 记录扩展为 `{entity, desc, desc_by_ch?}`；`merge.py` 按 `id_map` 重映射并覆盖写入 `entities[].desc_by_ch`，`apply_briefs` 保留已有 profile 及其 `desc_by_ch`。
- 分析期 `batch_template.md` 不再要求在批次手写 `desc_by_ch`（改由 `profile-*` 生成，批次已有原生值仍兼容）；同步文档、测试与 skill 副本，龙公示例的 `desc_by_ch` 迁移到 profile 记录并重建页面。

## 4.42.0 — 2026-12-26

**人物生平与完整版介绍改为可选、按目标角色生成；分析期只保留人物段落提及与简短简介。**

- 分析期：批次 `desc` 只写简短客观简介（≤100 字）；`out/mentions-NN.json` 只记录 `character` 人物的段落级坐标（`lint_batch.py` 报 `mention_entity_not_character`，merge 聚合只保留 character）。
- 新增书根可选 `bio_targets.json`（schema `bio-targets/1`，`entities` 数组，可写 id / 正名）；配置后 `brief.py pack/apply` 与 `profile-pack/profile-apply` 只接受名单内角色。
- `brief.py` 新增 `profile-pack`（`--entity` 可重复、`--entities`、`--save-targets`；未传目标时读取 `bio_targets.json`）与 `profile-apply`（校验 character、≤150 字、无回收期剧透词、目标名单）；完整版人物介绍沿用「身份定位 + 代表事迹 + 末句评价」规范。
- 书根 `entity_briefs.json` 扩展为混合数组：保留原 50 章检查点记录，新增人物介绍 profile 记录 `{entity, desc}`；`profile-apply` 原子写回并覆盖 `atlas/entities.json` 的 `desc`，`merge.py` 按 `id_map` 重映射检查点写回 `entity_briefs` 切片、profile 覆盖 `entities[].desc`；`atlas/entity_briefs.json` 仍只导出检查点。
- `brief.py pack/apply` 只写检查点并校验 character / 目标名单，不写 `desc` / `desc_by_ch`；清理 `output/凡人修仙传` 旧 mentions 中非人物条目；同步文档、测试、skill 副本并重建页面与 demo。

## 4.41.0 — 2026-12-26

**简介与生平解耦、人物完整版 `desc` 规范、移除安全层字段，以及页面「生平 / 反馈」调整。**

- 生平检查点（`entity_briefs`）与实体简介解耦：`brief.py apply` 与 `merge.py` 只维护 `entity_briefs`，不再写入 `entities[].desc_by_ch`；实体卡片简介只由抽取端 `desc` / `desc_by_ch` 决定，并清理存量书检查点写入的键。
- 人物（character）完整版 `desc` 统一按「生平介绍 + 末句角色评价」生成，含标点 ≤150 字；`batch_template.md`、`schema.md`、`analyze.md` 已接入该规范，非人物实体维持 ≤100 字客观说明。
- 移除 `desc_safe` 与 `attrs_safe` 字段：批次契约、提示词、校验、投影与前端不再生成 / 读取 / 测试；`merge` 与投影会清理存量批次里的旧字段残留，`desc_by_ch` / `attrs_by_ch` / `lore_by_ch` 保留。
- 实体面板「生平」区改为时间轴 + 角色实际活跃区间 + 分句短段落（单检查点不显示时间轴节点）；侧栏「反馈」改为弹出 QQ 群号，README 增加反馈群。

## 4.40.0 — 2026-12-26

**实体属性键声明式治理 + 按章快照：去重、移除临时键、按阅读进度展示。**

- 新增书根可选声明 `attrs.rules.json`（schema `attrs-rules/1`）：`canon`（规范键 + `aliases` + `kind`）、`transient` / `drop`、`strict`；新增 `scripts/novel_atlas/attrs_rules.py` 负责解析、校验、键归一、临时键剔除与候选统计。
- `merge.py` 在批次进入 `absorb()` 前按声明归一同义键、剔除临时/废弃键（`attrs` / `attrs_safe`），并按批次顺序派生 `entities[].attrs_by_ch`（章号 → 该章可知属性快照，同键新值覆盖旧值，批次 10 章粒度近似），最终 `attrs` 对齐最新快照；无声明书不写 `attrs_by_ch`、产物不变。
- `lint_batch.py` 对实体 `attrs` / `attrs_safe` 键做声明校验，未声明键报 `attrs_key_undeclared`（warning）；`catalog.py` 在有声明时把「属性键约定」（别名归一与临时键名单）附在「已登场实体目录」末尾，`batch_template.md` 增加对应硬规则。
- `contracts.py` 补充 `entities[].attrs_by_ch` 字段说明；真实书新增 `attrs.rules.json` 基线（475 个规范键、11 个临时键、`宗门→门派` 与 `境界→修为` 归一）并用新装 skill 重建验证。

## 4.39.0 — 2026-12-26

**生平检查点收敛为纯 50 章叙事概要：去掉关系/境界事件流水与原文 `quote`。**

- 检查点 schema 改为 `{entity, ch, window, summary, coords?}`：每 50 章一段「这五十章经历了什么」的叙事概要，`coords` 只存段落号 `chN:pM`，**不再落盘 `quote` / `events` / `state` / `citations`**，避免上下文膨胀；`apply` 拒绝任何未声明字段、未来/非法段落号与剧透措辞。
- `brief.py pack` 证据包只装窗口相关段落原文与上一阶段概要供生成侧临时读取，移除 `power_history` / `relations` / `battles` 结构化事件注入，不落盘。
- 页面「生平」区改为按 50 章分组的概要段落；不再合并关系/境界轨迹，不再渲染事件条目与可展开原文；关系与境界轨迹留在原有分区（受三区折叠管理）。
- 旧方案 `20261226-entity-briefs-by-progress.active.md` 转 SUPERSEDED，本轮方案见 `20261226-entity-briefs-narrative-only.active.md`；同步文档、测试与 skill 副本，迁移真实书检查点并重建页面。

## 4.38.0 — 2026-12-26

**实体面板「境界轨迹 / 关系 / 相关伏笔」改为按阈值折叠，长列表不再把面板拉成清单墙。**

- `template/viewer.html::tpl-panel-entity` 三区包成原生 `<details class="ent-fold">`（模板不带 `open`），保留既有内容类名与 `data-goto`、`power-list` / `power-row` 列宽契约；「档案」保持展开。
- `template/20-graph-interaction.js` 新增单点常量 `ENT_FOLD_LIMITS = { power: 5, relations: 8, foreshadows: 5 }`，`select()` 写计数并按「仅超阈值才默认折叠」重算 `details.open`，每次打开实体重置、不保存跨人物状态；无数据区整块移除，关系 0 条保留「关系 · 0」。
- `template/83-theme-chrome.css` 新增 `.ent-fold` 样式：朱砂 `＋` / `－`、宋体标题、发丝细线、无底色无圆角、只用主题变量、`:focus-visible` 朱砂描边；`template/86-entitybriefs.feature.js` 的插入锚点改到 `.ent-rel-section`，与折叠结构兼容。
- 同步 `skills/novel-atlas/template/` 与重建 `demo/index.html`；新增 `tests/test_entity_panel_folds.py` 结构/阈值/双副本门禁。

## 4.37.0 — 2026-12-26

**新增按阅读进度的实体简介与生平时间线生产线：段落提及索引 + 滚动检查点摘要 + 实体面板「生平」可选模块。**

- 新增可选提及伴生批次 `out/mentions-NN.json`（`entity` / `match` / `confidence` / `coords` / `evidence`）：主批次 `batch-*.json` 契约不变；`lint_batch.py --batch mentions-NN` 与 `--all` 支持校验，`merge.py` 合并前复查并聚合为可选切片 `atlas/entity_mentions.json`（只存坐标与匹配类型，经实体 `id_map` 与正名映射到最终实体 id，覆盖批号记入 `meta.entity_mention_batches`）。`entity_mentions` 属于 `store.NON_WEB_SLICES`，不写入 `atlas-web/`、不内嵌页面。
- 新增入口 `brief.py`（子命令 `pack` / `apply` / `show`，支持 `--book` / `--json` 前后置、`pack --out`）：`pack` 确定性产出受段落字符预算约束的滚动证据包（上一检查点摘要与状态台账 + 窗口提及段落原文 + 窗口结构化事件，超预算降级 `digest`），绝不包含全书视角字段或未来章节；`apply` 全量校验后原子写回书根 `entity_briefs.json` 与 `atlas/entity_briefs.json`，并同步 `entities[].desc_by_ch`，任一失败保留旧产物。校验拦截非对齐窗口边界、未来引用、未出现在该实体提及索引中的坐标、不在坐标段的 quote、多余/全书视角字段、`first_spoiler_mark` 措辞与越界 `kind`。
- 重跑 `merge.py` 自动从书根 `entity_briefs.json` 恢复检查点、按当次 `id_map` 重映射并回写 `desc_by_ch`；`project.py`（`filter_data`）把 `entity_briefs` 的检查点 / `events` / `state` 裁到 `ch <= cutoff`，并把 `entity_mentions` 坐标裁到已读章。
- 页面以新可选功能 `entitybriefs`（`template/86-entitybriefs.feature.js` + `entitybriefs.feature.css`）注入：仅当 `entity_briefs` 非空时启用；有可见检查点的实体在档案面板显示「生平」区（此刻状态 + 分阶段摘要 + 合并 `power_history` / 关系 / 检查点 `events` 的时间线，`quote` 可展开），原独立「境界轨迹」并入时间线，无可见检查点的实体保留原「境界轨迹 + 关系」。link 形态懒加载 `atlas-web/entity_briefs.js`；无 `entity_briefs` 的书构建产物逐字节不变，基础模板四件套未改动。
- 文档：新增 `skills/novel-atlas/references/brief.md`；`schema.md`、`web-contract.md`、`analyze.md`、`batch_template.md`、`cli-contract.md`（手写 `--json` 说明）、`SKILL.md`（按需读取说明）、`docs/ARCHITECTURE.md`、`docs/功能文档.md`、README 同步。

## 4.36.0 — 2026-12-26

**精简 skill 流程与命令：地图、地点、回原文各留一个入口，`build.py` 接管地图审计，`SKILL.md` 只讲一条拆书主线。**

### 破坏性变更

旧脚本直接删除，不留转发文件、不留别名；照旧命令敲会找不到文件，按下表换成新命令。

- 删除 `map_organic.py`、`map_levels.py`、`place_levels.py`、`place_types.py`、`preview.py`。
- `atlas_map.py`：`build` 与 `seed` 子命令删除；`--project-root` 不再必填（默认取脚本自身所在的项目根）；`skeleton` 默认改为增量对齐（已有节点的坐标保留、消失的删除、缺的补上），`--fresh` 才全量重建；`levels` 不再恒为 JSON，改走 `--json` 外壳。
- `build.py` 构建前先跑地图审计，有 error 不出页面（以前只跑 `validate`）。地图审计在大书上比较慢，`build.py` 因此会多花时间；`atlas_map.py regen` 与 `spatial-sync --build` 在自己审计通过后重建页面，不重复审计。
- `places.py`：`write` 的退出码改成与 `check` 相同——写完后仍有定不了级的地点就退出 1，能写的已经写了（以前 `place_levels.py write` 不因它退出 1）。
- `snapshot.py` 不再有默认行为，必须写 `save` 或 `diff`；旧的 `--label X`（不带子命令）与 `--diff A B` 不再接受。
- `--json`：`atlas_map.py` 全部子命令改走统一外壳 `{ok, status, command, book, …}`；`places.py` 的 `command` 写 `places <子命令>`，语义类型计数收在 `types{existing, derivable, unknown, skipped, invalid, written}`。

### 新旧命令对照

`R` = `--project-root "<SKILL_DIR>"`，`B` = `--book "output/{书名}"`。

| 旧 | 新 | 说明 |
|---|---|---|
| `atlas_map.py R info` | `atlas_map.py info` | |
| `atlas_map.py R skeleton B --apply` | `atlas_map.py B skeleton --apply` | 默认增量对齐 |
| `atlas_map.py R spatial-sync B [--build]` | `atlas_map.py B spatial-sync [--build]` | |
| `atlas_map.py R apply-layout B --in F` | `atlas_map.py B apply-layout --in F` | |
| `atlas_map.py R audit B` | `atlas_map.py B audit` | `--json` 改走外壳 |
| `atlas_map.py R levels B` / `map_levels.py B` | `atlas_map.py B levels` | |
| `map_organic.py B [--seed S]` | `atlas_map.py B organic [--seed S]` | 只生成底形 |
| `map_organic.py B --all --seed S` | `atlas_map.py B regen --seed S` | 整图重生成并重建页面 |
| `atlas_map.py R seed B` | （删除） | 由 `skeleton` 的增量对齐取代 |
| `atlas_map.py R build B` | `build.py B` | 地图审计已并入 `build.py` |
| `place_levels.py B check` / `place_types.py B check` | `places.py B check` | 同时体检 level / branch 与 type |
| `place_levels.py B write` / `place_types.py B write` | `places.py B write` | 一次回填两者，`--report` 合成一份两段报告 |
| `place_levels.py B audit` | `places.py B audit` | 统计行加语义类型计数 |
| `preview.py B --ch 1-10 --chars 0` | `seek.py B show --ch 1-10 --chars 0` | `seek.py` 不带子命令仍是关键词查找 |
| `snapshot.py B --label X` | `snapshot.py B save --label X` | |
| `snapshot.py --diff A B` | `snapshot.py diff A B` | |

### 新增与改进

- `seek.py show`：原 `preview.py`，按段号打印正文；关键词查找的开关与 `show` 同用时退出码 2，不静默忽略。
- `places.py --report` 把 level / branch 与语义类型的逐条推导合成一份两段报告。

### 文档

- `SKILL.md` 只留一条拆书主线（`chunk` → `realms write` → `catalog` → `lint_batch` → `merge` → `mentions apply` → `places write` → `validate` → `places check` → `build`）；旧书迁移、逐脚本 `--json` 字段与子命令清单下沉到 `references/analyze.md` 与 `references/cli-contract.md`；低频工具的使用时机写进各自的流程文档。
- `references/cli-contract.md` 覆盖全部分发入口（含 `migrate_realms.py`），开头按脚本列出认 / 不认 `--json` 的入口。
- `WORKFLOW.md`、`README.md`、`README_EN.md`、`docs/功能文档.md`、`docs/ARCHITECTURE.md` 同步。

### 维护与门禁

- 新增 `scripts/sync_docs.py`（`--check` / `--write`）：四个生成块由一条命令写入，`release_check.py` 接入。
- 新增文档点名门禁：`WORKFLOW.md`、`README.md`、`README_EN.md`、`docs/功能文档.md`、`SKILL.md` 与 `references/*.md` 里点名的脚本必须存在。
- 分发清理：`REPO_ONLY_MODULES` 改按包内路径匹配，剔除 `contracts.py` / `schema.py` / `cli_contract.py`；新增可达性门禁，每个分发模块都必须能从某个分发入口到达。
- 入口名单由目录生成（`novel_atlas/schema.py` 的 `entry_scripts()`），`sync_skills.py` 的分发名单与它同源；`sync_version.py` 补 `build_parser()`。

方案见 `design/skills/20261226-streamline-skill-flow.active.md`。

## 4.35.0 — 2026-12-26

**势力面取点对齐主图可见成员：主图隐藏的嵌套 L3/L4 不再撑出畸形轮廓（前端局部鼓包同口径）。**

### 地图与数据

- **可见性口径收口**：`derived.py::resolve_nodes` 的 `main_hidden` 由 `level == 3` 对齐到 `level >= 3`，与前端 `50-map-model.js` 的 `mainHidden` 判定一致（嵌套 L4 在主图同样隐藏）；该字段无下游消费，属纯对齐修正。
- **势力面只包主图可见成员**：`political_targets` 新增可选 `visible_ids`，`member_pts` 只收 `pr.places` 行政子树中主图可见的成员节点（L1/L2、L3 根、显式 `atlas.stamps.attach`、`attrs.mainStamp: true` 强制上主图者；`stampPolicy: all` 下全部可见）；外部非下属 L1/L2 硬排斥与非下属 L3/L4 软避让仍用全部节点（隐藏点不撑轮廓但继续参与避让）。`regen.py::_layout_political` 复用 `resolve_nodes` 的 `main_hidden` 传入可见集合，承载区块 `contain_poly` 的成员节点同口径；唯一成员全部隐藏且无下属区块面时不生成势力面、保留 `audit` 缺省几何 warning。
- **前端局部鼓包同口径**：`template/50-map-model.js::politicalTargetPoints` 的成员节点仅取 `!n.mainHidden`（成员 L2 区块面顶点不变），避免收窄后的落盘底形在渲染/拖动时被隐藏节点重新鼓包撑开。
- **数据与文档**：凡人修仙传保持现有节点与 L2 区块不变（4.31.0 起 `--all` 对已重生成数据不幂等，避免无谓布局漂移），仅用 `atlas_map.py apply-layout` 重算 6 个势力面（黄枫谷收成围绕太岳山脉/黄枫谷坊市的小块，上方鼓包与细腰消失，标签落回可见主体；七玄门同步收窄；九国盟/天道盟可见成员本就覆盖全轮廓保持不变；魔道六宗/正道盟按同规则生成 180 点），重建页面与 demo 并浏览器截图验收；`contracts.py` 与 `schema-spatial.md`（含契约速查块）、`map.md`、`web-contract.md`、`docs/功能文档.md`、`docs/ARCHITECTURE.md` 同步；`tests/test_map_political.py` 与 `tests/test_map_political_follow.py` 新增可见性取点、隐藏 L4 判定、无可见成员兜底与前端隐藏成员不鼓包测试。方案见 `design/scripts/20261225-political-visible-members.active.md`。

## 4.34.0 — 2026-12-25

**新增地图全屏模式：一键去掉网页导航与说明占位，支持手机隐藏浏览器地址栏全屏看图。**

### 地图与前端

- **全屏模式入口与双层全屏**：地图缩放条新增「全屏」按钮（桌面与手机通用）。点击后进入闭包状态 `mapFsOn` 并给 `body` 加 `map-fs-on`：`#map` 以 `position: fixed; inset: 0; z-index: 40` 铺满视口，同时尽力对 `document.documentElement` 调用 `requestFullscreen`/`webkitRequestFullscreen` 隐藏手机浏览器顶部地址栏；不支持原生全屏（如部分 iOS/内置浏览器）或 Promise 被拒绝时 try/catch + `.catch` 静默降级为页面内 CSS 全屏，不报错。锁 `body` 背景滚动并在退出时恢复原内联值。
- **保持当前缩放与中心、严格等比**：`mapFit` 在 `mapFsOn` 时对 2D 走 `map2dCompactFit`（`kx=ky` 严格等比居中，桌面大屏全屏同样不拉伸）；`mapSyncCompactStageHeight` 在全屏时强制清空紧凑舞台内联 `style.height`（配合 CSS `position:absolute; inset:0` 铺满舞台，不再被约 244px 的紧凑高锁住）；`mapResize` 保持视野分支扩展为 `mapCompactStage() || mapFsOn`：已手动放大（如 144%）进入全屏保留当前相对缩放倍率 `z` 与画面中心世界坐标；100% 全览进入全屏时 `map2dCompactFit` 预留 `48px` 顶部浮条安全区，使整张地图居中于浮条下方不被浮条遮挡顶部地名（非全屏紧凑视图 `topInset=0` 公式不变）。
- **精简全屏浮条与图层浮层**：全部写在 `tpl-map-page` 内由 `renderMap` clone（无新增内联 HTML 拼接），包括「退出」按钮、复用 `.map-zoom` 与 `data-zoom` 的缩放组（＋/－/复位/百分比，百分比复用 `.map-zoom-value` class，`syncMapZoomLabel` 同步所有实例且不重复 `id`）、势力范围开关、「图层」按钮（展开内含 `data-map-mode` 模式切换与复用 `fillMapLayerOptions` 的 `.map-fs-layer-sel` 下拉，切换层级走抽出的 `applyMapLayerValue` 共用函数；切换后 `renderMap` 自动收起浮层并保持全屏）。全屏下隐藏原 `.map-toolbar`、`.map-subbar`、`#mapInspector`、`#mapTray`、`.map-footer`；`syncMapFsUI()` 在 `renderMap` 模型分支（含 `fallback` 提前 return）之前调用，任何状态下退出按钮可用。
- **详情抽屉闭环与多级退出**：`#mapDrawer` 位于 `#mapStage` 内，全屏下轻点节点照常弹出局部图/详情抽屉；Esc 用 `window` 捕获阶段监听，抽屉开着先放行给抽屉关闭监听、抽屉已关才退出全屏。监听 `fullscreenchange` 处理系统手势退出原生全屏；进全屏 `history.pushState` 压同 URL 记录配合 `popstate` 让非原生全屏下的手机返回手势只退全屏不离开页面，主动退出按需 `history.back()`、切视图退出交给 `syncViewUrl` `replaceState` 覆盖不留幽灵历史；`setView` 切到非地图视图自动退出全屏。
- **测试与文档**：新增 `tests/test_map_fullscreen.py`（模板无重复 ID、全屏模型取景 `kx=ky` 与内联高度让位、全屏状态机与 Esc/返回监听、CSS 规则契约），`tests/_map_viewer_harness.py` 增补 `setFs`/`fitInStage` 测试桥；`map.md`、`style-and-qa.md`、`docs/功能文档.md` 同步；方案见 `design/template/20261225-map-fullscreen.active.md`。

## 4.33.0 — 2026-12-25

**修复移动端示意 2D 被压进竖框横向挤扁的问题（紧凑舞台 `kx=ky` 等比取景），新增地图双指捏合缩放（查看与编排通用）。**

### 地图与前端

- **移动端示意 2D 比例修复**：紧凑舞台（视口宽 `≤800px` 或高 `≤560px`，覆盖手机竖屏、横屏与窄分屏，与 CSS `@media (max-width: 800px), (max-height: 560px)` 同条件）内示意 2D 改为 `kx=ky` 严格等比取景，不再把 `W×H` 画布按 `舞台宽/W`、`舞台高/H` 横纵分别拉伸铺满竖框；`.map-stage` 在该媒体查询下去除 `flex:1` 撑满与 `min-height: 460px` 下限，高度按 `canvas` 宽高比随舞台宽度自适应（`pad=14` 贴框内边距，并设视口高度上限防止横屏框过高），单层视图与 `free` 越界画布同样在紧凑舞台内 `kx=ky` 等比居中。非紧凑桌面（宽 `>800` 且高 `>560`）保持原 `baseKx/baseKy` 铺满舞台逻辑逐像素不变。
- **双指捏合缩放**：`mapBindCanvas` 新增非鼠标指针 `activePointers` 集合与局部 `pinch` 状态（随画布 DOM 生命周期回收，不挂 `window` 监听；鼠标不进入多指状态机）。捏合通过纯函数 `mapPinchStep` 先随两指中点平移再以中点为锚调用既有 `zoomMapBy`，复用唯一 `0.35–6` 缩放限幅与 `drawMap()` 内的百分比同步；抬剩一指无缝转单指续移（零跳动、不触发轻点），`pointerup`/`pointercancel` 状态清理完整。编排模式下同样支持双指：第二指落下时若第一指正拖节点/区块，先走共用的 `mapSettleEditDrag` 按当前位置正常结算落定（与松手同一逻辑、不回弹、不打开详情），随后双指纯缩放平移画布。
- **触屏轻点阈值与提示**：触屏单指 `mapMoved` 阈值由写死 3px 改为按距按下点总位移 `<10px` 判轻点（对齐图谱 slop，鼠标仍 3px），子阈值阶段同步 `mapLast` 防跨阈值跳变；`tpl-map-footer-2d` 拆分桌面/触屏提示 span，CSS `(pointer: coarse)` 下显示「双指缩放 · 单指平移 · 轻点看详情」，桌面原文案不变。
- **测试、文档与版本**：新增 `tests/test_map_mobile_fit_pinch.py`（紧凑边界与 CSS 断点一致、紧凑全图/单层/free `kx=ky`、桌面非紧凑不变、舞台高度公式与 DOM 幂等同步/清内联高、`mapPinchStep` 锚点不动/中点平移/`0.35–6` 限幅无迟滞/非紧凑保持 `kx/ky` 比、提示与缩放单一入口契约），`tests/_map_viewer_harness.py` 增补只读测试桥；`map.md`、`style-and-qa.md`、`web-contract.md`、`schema-spatial.md`、`docs/功能文档.md` 同步；方案见 `design/template/20261225-mobile-map-fit-pinch.active.md`。

## 4.32.0 — 2026-12-25

**势力面（`political_regions`）采用「固定底形 + 局部鼓包」随下属位置联动，前端编排实时跟随、松手不回弹、保存/导出重载一致。**

### 地图与前端

- **势力面局部跟随**：`template/50-map-model.js` 复用地理区块同一 `atlasLocalBulgeGeometry` 与 `mapRefreshLocalRegions` 刷新挂点。落盘 `pr.polygon` 作为固定底形（内存模型附 `_base` 保存底形拷贝，不新增落盘字段、不改单环 `polygon` 契约）：整块在拖动子树内（`layer`/`layers` 在子树内或全部 `places` 在子树内）时底形、`label_at` 与有效轮廓按同一 `(dx, dy)` 刚性平移；部分下属移动时底形不动，以「下属节点中心 + 下属地理区块面顶点」（成员子树 `pr.places` 并集，成员区块按 `map2dRegionPlace(r).id` 或 `r.layer` 属于该子树判定，排除行政祖先区块）为取点实时重算有效轮廓，只向外扩、不为非成员内挖。
- **全局建模与持久化一致**：`buildMap2dModel` 用全量已解算节点与未按层过滤的有效地理区块（`allEffectiveRegions`）计算势力有效轮廓，普通视图与编排一致；初始成员与区块顶点全在底形内时与底形逐点一致，拖回底形内恢复底形。`MAP_LAYOUT.political_regions`、本地快照与导出 JSON 存底形与最终节点坐标，重载建模经同一纯函数重算；`label_at` 有显式值时跟随底形锚点、缺省时按有效面锚点计算。直接拖势力面搬下属不在本次范围，编排命中规则与绘制样式不变。
- **测试、文档与版本**：新增 `tests/test_map_political_follow.py`（初始不变、成员区块出界鼓包、单节点/下属区块实时拖动与拖回恢复、非相关势力不动、整块刚性平移、多步拖动与重建/快照一致、JS 与 Python `local_bulge_geometry` 逐点对拍、`label_at` 面内）；`map.md`、`web-contract.md`、`schema-spatial.md`、`docs/功能文档.md` 同步；方案见 `design/template/20261225-political-follow-move.active.md`。

## 4.31.0 — 2026-12-25

**所有子树内有坐标节点的 L1 与 L2 地点（含无子地点的叶子 L2）都产生区块；非 `--all` 补区块允许就近局部推开冲突外部节点。**

### 地图与数据

- **去掉 L2 必须有子地点的门限**：`organic.py` 的 `_ensure_l2_regions` 与 `regen.py` 的 `_region_places` 不再检查 `has_kids`；凡子树内至少有一个坐标节点（含叶子 L2 自身节点在 `nodes` 中）的 L1/L2 都补 `r_<地点后缀>` 壳并生成固定有机底形（L2 为 180 点、半径下限 2.5、`layer` 指向该 L2 自身，岛链/海湾缺省关闭，嵌套 L2 仍由 `contain_poly` 包进父区块）。子树内完全无坐标节点的空壳不补壳（不留下永久缺 `polygon` 警告）。
- **区域入口承载（前端零改动）**：叶子 L2 的 `nodes` 坐标保留（供底形、路线、势力面定位），因区块 `layer` 指向自身而命中前端既有 `regionLayerIds` 契约：主图由区块面 + 区域名承载，不画几何小点、不重复画节点标签、不自动配图；显式 attach 的 `atlas.stamps` 仍画——与原有子地点 L2 的显示方式完全一致。
- **排点预留与局部冲突推开**：`regen` 排点为所有 L2 区块（含叶子 L2）按原半径公式估算预留并生成安全区椭圆（锚点取直属 L3 地标，无地标退到 L2 自身节点），叶子 L2 分支按 `area(b) > 0` 分格。不带 `--all` 调 `map_organic.py` 时，仅对本次新补壳的区块检查冲突，把落在其中的外部节点（同父其他分支口径，与审计 `_region_forbidden_nodes` 同源）就近局部推开，不整图重排、不动新区块归属子树节点。复用并修复 `_relocate_foreign_overlaps`：候选点先按落盘精度 `_r()` 取整再做合规过滤（修复浮点通过、取整落回界内的问题），候选避让覆盖该节点的全部禁入区块而非仅当前盖住它的区块（消除在两个兄弟区块间来回振荡的问题），收敛轮数上限 4→12（`only_region_ids` 为 None 时仍处理所有冲突节点）。
- **数据、文档与版本**：凡人修仙传以 `--seed 6 --all` 重生成（区块 31→58，覆盖全部 8 个 L1 与 50 个 L2；节点 217 不变；`audit` 0 错误，7 条 warning = 基线 6 条既有归属/stamp 提示 + 1 条荒岛/奇渊岛相邻 L2 底形 0.6% 轻微重叠提示，无新增越界/覆盖其他分支警告），重建单文件页面并以 link + 背景图重建 demo；蛊真人临时副本同种子验证（区块 40→89，覆盖全部 11 个 L1 与 77 个 L2，4 条 warning 与基线一致、0 新增）。`contracts.py` 与 `schema-spatial.md`、`map.md`、`web-contract.md`、`docs/功能文档.md`、`docs/ARCHITECTURE.md` 同步；方案见 `design/scripts/20261225-l1-l2-all-regions.active.md`。

## 4.30.0 — 2026-12-25

**势力面改为并入下属区块面与成员核心的非成员排斥单环凹轮廓；有势力归属的 L2 分支与叶子按势力超簇聚拢重排。**

### 地图与数据

- **势力面范围口径**：`regen.py::_layout_political` 用 `political_region_polys` 取 `political_regions[].places` 行政子树（`places.parent`）拥有的 `regions` 区块面（`parts` 各片或 `polygon`）**整块并入**势力面，再用 `political_targets` 的成员子树**节点中心**核心盘覆盖没有自己区块的成员地点（不含 stamp 素材外框四角）；不再走 L1/L2 的质心径向插值包络；删除只为旧势力面服务的公开 `organic.subtree_nodes`（L1/L2 内部 `_subtree_nodes` 与 `generate_organic_shape` 默认行为不变）。
- **非成员排斥单环凹轮廓**：新增纯标准库模块 `novel_atlas/map/political.py`（`generate_political_shape` / `political_region_polys` / `political_targets` / `member_subtree_ids` / `faction_layout_order`）。成员的行政祖先 L1/L2 区块与节点视为宿主承载区，既不整块并入也不硬排斥；外部非下属 L1/L2 区块面与节点硬排斥（底形清掉外部区块内部、走廊带外部区块软避让带）、非下属 L3/L4 节点软避让；最小代价窄走廊连通下属区块与块外成员核心（下属全包优先），内部孔洞开窄道成湾时保护全部成员核心与区块内部格不被切穿；承载区块约束（成员同属 L2 区块时取该 L2 `polygon`，跨 L2 取公共祖先 L1 `polygon`）内生成固定 180 点简单单环，仍写 `polygon`、不写 `parts`/`holes`。`label_at` 取多边形内部兼顾离边与离节点距离的代表点。前端渲染代码不变，仍为半透明填充 + 虚线描边 + Chaikin 平滑。
- **节点按势力超簇聚拢重排**：`regenerate_map_layout` 新增关键字可选参数 `relations`（`map_organic.py --all` 自动传入 `atlas/relations.json`）；有势力成员时，属于同一势力 `pr.places` 子树的 L2 分支与无子 L2 叶子组成势力超簇，在 L1 内占连续 treemap 片区，超簇内部大子树分格、小叶子集中子格聚放，超簇间按势力 org 间 `alliance`/`service` 正权重、`conflict` 负权重贪心排序、缺边按 `political_regions` 声明顺序，无归属 L2 排剩余格；随后对落在其他分支有效区块内的个别节点做确定性就近微调（复用 `audit` 禁入判定与 `derived` 有效边界）。无 `political_regions` 或本层无势力成员时完全走原路径，结果逐点不变。
- **数据与文档**：凡人修仙传以 `--seed 6 --all` 重生成（4 个势力面子树成员节点全包、外部非下属 L1/L2 节点 0 包入，虞国/北凉国/溪国等下属区块面整块并入势力面且内部代表点全包，丰原国与天罗国间距显著拉大，`audit` 无区块重叠/节点越界 warning；九国盟不再误盖越国后，`越国` 指向「鬼灵门」的既有归属线索提示如实显现）并重建 demo；`contracts.py` 与 `schema-spatial.md`、`map.md`、`web-contract.md`、`docs/功能文档.md`、`docs/ARCHITECTURE.md` 同步。

## 4.29.0 — 2026-12-23

**势力面改用有机底形：包裹 `places` 及后代节点，保持虚线展示。**

### 地图与数据

- **有机底形复用**：`organic.py` 抽出 `generate_organic_shape(points, ...)` 与 `subtree_nodes(place_ids, ...)`；`generate_region_organic` 保留原签名与区域字段解析、输出不变（现有书同种子 `--all` 区块变更 0）。
- **势力面几何**：`regen.py::_layout_political` 取 `political_regions[].places` 及全部后代节点（含 stamp 外框），按 L2 档参数（180 点、半径下限 2.5、外扩 2.4、噪声 2.2–6.8，无岛链无海湾）生成有机底形并按画布夹取；`label_at` 写点集质心。前端不变，仍为半透明填充 + 虚线描边 + Chaikin 平滑。
- **审计与契约**：势力面缺 `polygon` 时，`places` 任一地点本身或其子树有节点即可由 `map_organic.py --all` 生成（warning），否则 error；`contracts.py` 更新 `political_regions[].polygon / label_at` 行并重生成 `schema-spatial.md` 契约速查。
- **数据与文档**：凡人修仙传 4 个势力面用 `--seed 6 --all` 重生成（区块/节点变更 0，`audit` 0 错误 5 警告——越国节点被新势力面覆盖，原归属线索提示消失），demo 以 link 模式 + 背景图重建；`map.md`、`schema-spatial.md`、`web-contract.md`、`docs/功能文档.md`、`docs/ARCHITECTURE.md` 同步；`test_map_regen.py` 新增势力面 180 点有机底形、包裹后代节点、同种子可复现与「仅后代有节点时缺 polygon 给 warning」测试。

## 4.28.0 — 2026-12-23

**区块岛链与海湾改为按区域显式开启（缺省关闭）；新增 `regions[].bays` 与 `--bays`。**

### 地图与数据

- **岛链/海湾 opt-in**：`generate_region_organic` 的 `islands` / `bays` 未传参时读取 `regions[].islands` / `regions[].bays`（布尔），未写一律按 `false`，不再按 L1/L2 给默认值；两个开关对所有 level 生效（L2/子区域写 `true` 也会生成，非 L1 仍为 180 点）。`bays=True/False` 强制开关（数量仍按跨度取 2–3），整数仍可显式指定海湾数量。
- **布局入口与 CLI**：`apply_organic_layout` / `regenerate_map_layout` 去掉非 L1 强制 `bays=0`、`islands=False` 的特判，统一透传 `bays`；`map_organic.py` 新增 `--bays auto|on|off`（默认 `auto`），`--islands` 帮助改为缺省关闭口径。
- **审计与契约**：`audit` 校验 `regions[].bays` 必须为布尔；`contracts.py` 更新 `regions[].islands` 默认值说明并新增 `regions[].bays` 行，重新生成 `schema-spatial.md` 契约速查。
- **现有书数据**：蛊真人 11 个、凡人修仙传 8 个 L1 区域补显式 `islands: true` / `bays: true` 保持当前底形（同种子重跑 `map_organic.py --all` 变更 0 区块）；去掉字段即缺省关闭（临时副本实测 `r_ximo` 变为单块、无岛链无海湾）。
- **文档与测试**：`map.md`、`schema-spatial.md`、`web-contract.md`、`docs/功能文档.md`、`docs/ARCHITECTURE.md`、`WORKFLOW.md` 同步；`test_map_organic.py` 改为验证缺省关闭、区域字段/参数开启、非 L1 opt-in、`audit` 拒绝非布尔 `bays`、CLI `--bays`。

## 4.27.0 — 2026-12-23

**地图骨架由脚本生成（`skeleton`），`spatial.json` 双份写回收口（`spatial-sync`），语义字段缺省几何与地点覆盖检查。**

### 地图与数据

- **骨架生成**：新增 `atlas_map.py skeleton`（`novel_atlas/map/skeleton.py`）：从 `places` 全量枚举节点（跳过 `virtual` 与有下辖的 L1，其余 L2/L3/L4 全进），按节点数估算画布（`--canvas` 可覆盖），写默认 `atlas`（`title` / `seal` / `compass` / `disclaimer` / `titleByLayer`）；默认预览，`--apply` 写回书根 `spatial.json`、`atlas/spatial.json` 与 manifest；已有 `map_layout` 时保留语义/美术字段、重建 `nodes`、清空 `regions`（`--fresh` 全量重建）。凡人修仙传用 `skeleton` 重建为 217 节点 / 31 区块，demo 同步重建。
- **双份写回收口**：新增 `novel_atlas/map/spatial_io.py::write_spatial`，`skeleton` / `spatial-sync` / `apply-layout` / `map_organic.py --all` 统一写书根 `spatial.json`、`atlas/spatial.json` 与 manifest 切片；新增 `atlas_map.py spatial-sync`（以书根 `spatial.json` 为唯一编辑源，校验失败不改任何文件，`--build` 顺带重建页面）。文档统一「只编辑书根 `spatial.json`，不手改 `atlas/spatial.json`」。
- **几何字段缺省化**：`regions[].polygon`、`political_regions[].polygon/label_at`、`terrain` 的 `points/polygon`、只有 `layer` 的自由 `atlas.stamps[].x/y` 可省略，`audit` / `validate` 给 warning（`map_organic.py --all` 生成后消失）；写了但点数不足或越界仍报 error。模型只写语义字段。
- **地点覆盖检查**：`audit` 对非 `virtual` 地点既不在 `nodes` 也不在 `regions[].layer`（有下辖 L1 按约定由区块承载，不计入）给一条汇总 warning（数量、按 level 分布、示例），不阻断构建。
- **文档与测试**：`map.md` §2 重写为「骨架 → 语义字段 → 同步 → 重排」，`WORKFLOW.md` 去掉 `skeleton` / `spatial-sync` 的「计划」标注，`cli-contract.md` / `schema-spatial.md` / `web-contract.md` / `SKILL.md` 同步；新增 `tests/test_map_skeleton.py`，补充 `test_atlas_map.py` / `test_validate.py` / `test_map_regen.py`；`test_docs_commands.py` 参数检查改读 argparse 实际选项串（修正 `--all` 因 dest 为 `full` 的误报）。

## 4.26.0 — 2026-12-22

**地图区块与势力面可点击展示地点详情；区块/势力面悬停高亮。**

### 地图与交互

- **区块点击**：非编辑模式点击区块（L1/L2/子区域）→ 用 `map2dRegionPlace` 取区块自身地点 → `openMapDetail` 在抽屉里展示地点详情（L3 容器区块如青茅山也是地点详情，不开局部图；抽屉不可用时回落右侧面板）；命中顺序：节点/素材框 > 势力面 > 区块面（区块取最深 level、同级最小面积）；拖拽/平移不触发，编辑模式仍为选中/拖拽。
- **势力面点击**：保留势力档案 `renderLite(org)`，档案里新增「覆盖地点」chip（来自 `political_regions[].places`，按当前进度过滤），点 chip 调 `openMapDetail` 展示对应地点详情（先关右侧面板避免叠放）；其他调用方（图谱/百科）不传 places 界面不变。
- **悬停反馈**：非编辑模式 hover 区块/势力面：cursor pointer + 轻量高亮（区块虚线描边、势力面提亮描边），并显示 tooltip（区块「点击查看地点详情」/ 势力「点击打开势力档案」）；移动端 tap 走同一 `pointerup`；编辑模式区块仍为 move 光标与拖拽。
- **测试与验收**：`tests/test_map_interaction.py` 新增点击/悬停契约测试；重建 `output/蛊真人/index.html` 与 `demo/index.html`，无头实测：南疆（L1）/大雪山福地（L2）/青茅山（子区域）点击打开对应地点详情、七玄门势力面打开档案并显示 5 个覆盖地点 chip、点 chip 打开彩霞山地点详情、拖拽不误触、0 控制台报错。`map.md` 同步。

## 4.25.0 — 2026-12-22

**L2 区块尺寸收紧：半径下限 2.5、regen 预留按内容估算；下线 `atlas.regionRadius`。**

### 地图与数据

- **L2 底形尺寸**：`organic.py` 对非 L1 区块（L2 与子区域）半径下限由 4.0 降为 **2.5**（直径约 5 世界单位；L1 仍 4.0 / 最小 8×8），其余沿用 L1 参数（pad 2.4、噪声 2.2–6.8、含 stamp 外框四角），只有 1–2 个地点的 L2 不再是大块。
- **regen 预留同口径**：`_region_places` 的 L2 预留半径改为 `r = clamp(1.8 + 0.8√n + 0.35√Σfp, 1.8, 8)`（`n` 为子树节点数、`Σfp` 为子树内 stamp 外框面积），安全椭圆与 `_subtree_region_area` 的纵向倍率由固定 3 改为按画布折算 `max(1, 3×100/W)`（`[100,100]` 仍为 3，`[240,100]` 为 1.25）。
- **下线 `atlas.regionRadius`**：删除 `contracts.py` 的 `REGION_RADIUS_DEFAULTS` / `REGION_RADIUS_WARN` 与契约行、`regen.RADIUS_DEFAULTS` / `SURFACE_ASPECT`、`audit.py` 的字段校验与「半径被截断 / 超过画布宽度四分之一」warning；旧数据残留该字段忽略不报错。蛊真人数据移除 `atlas.regionRadius`。
- **蛊真人重排**：`map_organic.py --seed 2 --all`（40 区块 / 513 节点，audit 0 错误 3 警告——只剩 3 条原有显式 attach，0 几何 warning）；L2 区块保持紧凑：大雪山福地 12.6×12.3、万兽混彩天 11.2×9.0、铁鹰福地 7.8×10.7、公共洞天 6.8×7.2、绿天碎片世界 7.2×8.3（像素场时期分别为 16.5×32.8 / 12.1×30.5 / 15.1×28.7 / 8.7×14.0 / 6.7×11.7）。
- **测试与文档**：`tests/test_map_organic.py` 新增 `L2SizeFloorTest`、`tests/test_map_canvas.py` 新增 `L2ReserveTest`（3 项）；`tests/test_map_two_scale.py` 的 `regionRadius` 用例改为「旧字段忽略」；`schema-spatial.md`（契约速查由 `contracts.py` 生成）、`web-contract.md`、`map.md` 同步删除 `regionRadius` 说明。

## 4.24.0 — 2026-12-22

**L2 区块改为与 L1 同源生成（有机底形、无岛链无海湾）；下线前端 L2 像素场派生。**

### 地图与数据

- **L2 区块落盘为固定有机底形**：`map_organic.py` 为所有「有子地点且子树内有节点」的 L2 自动补区域壳（`id = r_<地点后缀>`、`layer = L2 地点 id`、shape 按 branch），生成不带岛链、不带海湾、180 点的有机底形；嵌套 L2 按归属树深度先父后子生成并由 `contain_poly` 缩进父区块（修正边界取整误差）；同 level 互相收边轮数 4→8。L2 区块的 `layer` 不当作地图层：层下拉与 audit 层根 warning 只认 L1 或标了 `map_layer` 的层根。
- **前端下线 L2 像素场派生**：`50-map-model.js::buildAtlasRegions` 只保留落盘 `regions[]`（L1 / L2 / 子区域），删除 `r_auto_*` 派生、landmarks/Voronoi/territory/清理与 `atlasRegionRadiusOf`/`atlas2dRegionWorld`/`atlas2dMaskClearNodes` 等只服务 L2 派生的代码；落盘 L2 与 L1 一样走局部鼓包。旧数据（demo/其他书）未重跑 `map_organic.py --all` 时不再绘制 L2 区块面（节点仍在）。
- **regen 同口径**：`_region_places` 覆盖所有有子地点的 L2（无 L3 根地标时 `n` 按 1 计半径），用于 L1/L2 权重与排点安全区。
- **蛊真人迁移**：`map_organic.py --seed 3 --all` 重排生成 40 个区块（12 L1/子区域 + 28 L2，新增 11 个有子地点但无 L3 根地标的 L2），audit 0 错误 4 警告（3 条原有 attach + 1 条区域半径截断，0 几何 warning）；大雪山福地由 16.5×32.8 竖椭圆缩为 11.0×9.9 有机块。
- **测试与文档**：`tests/test_map_two_scale.py` 改写为落盘 L2 区块断言；`tests/test_map_organic.py` 新增 L2 有机区块 4 项；`tests/test_map_block_drag.py` / `tests/test_map_regen.py` / `tests/test_map_canvas.py` 适配；`schema-spatial.md`（契约速查由 `contracts.py` 生成）、`web-contract.md`、`map.md` 同步。

## 4.23.0 — 2026-12-22

**stamp 宽度改为世界单位（与画布宽高解耦）；regen 计入自动配图与外框占位。**

### 地图与数据

- **stamp 宽度世界单位化**：`atlas.stamps[].w` 从「画布宽百分比」改为世界 x 单位（相对 100 宽基准，`attach` 后世界宽 = `w × 1.4`），绘制屏幕宽 = 世界宽 × 当前横向缩放（`drawAtlasStamp`），宽画布下不再随 `W` 膨胀；`[100,100]` 旧数据行为不变。占位外框高度按画布宽高比折算：`{w + 0.3, w × 3.03 × H / W + 0.9}`（前端模型与 `derived.py` 同口径）；`audit` 的 `w` 偏大提示按 `W` 换算占比。
- **regen 计入自动配图与外框**：`regen.py` 用 `derived.resolve_nodes` 的主图配图计划（显式 + 自动）取每个节点外框，L1 treemap 权重按真实外框面积计（不再只数显式 `attach`），节点间距按外框盒判定并把框留在自己格子里，有地标的 L2 簇按外框面积放大；`organic.py` 的 L1 底形凸包并入 stamp 外框角点，压到其他区块的离岸小岛直接去掉。
- **蛊真人重排**：`map_organic.py --seed 7 --all` 重排（12 区块 / 513 节点，audit 0 错误、0 几何 warning）；东海 13 张 stamp 外框重叠 0 对（原 5 对）、区块从 43×36 扩大到约 55×58 世界单位，岛图不再溢出到邻区。
- **测试与文档**：`tests/test_map_canvas.py` 新增 4 项（世界宽 × 缩放、外框按 H/W 折算、自动配图计入 L1 权重、外框盒无重叠）；`schema-spatial.md`（契约速查由 `contracts.py` 生成）、`web-contract.md`、`map.md` 同步。

## 4.22.0 — 2026-12-22

**地图画布支持可变宽高（宽画布）；L4 与嵌套 L3 收进局部图抽屉，不再画在主图。**

### 地图与数据

- **可变画布 `[W,H]`**：`map_layout.canvas` 从固定 `[100,100]` 放开为两个数字（`20–1000`，默认 `[100,100]`）；`bounded` 坐标范围改为 `0–W / 0–H`，`audit` / `validate` / `seed` / `regen` / `organic` / `derived` 与前端取景、像素场世界范围、节点夹取、越界判定、自由画布并集全部按画布宽高计算。旧 `[100,100]` 数据行为不变；100% 仍表示整张画布适配舞台，宽画布放大后可横向拖拽查看。
- **宽画布下的蛊真人**：`canvas` 改为 `[240,100]`，522 个地点全部有归属——9 个区域入口由区域面承载，513 个地点进 `nodes`；realm 5 个顶层（黑天、太古白天、至尊仙窍、光阴长河、怜云福地）与中土自动补区域壳；逆流河、小青天等缺失地点补齐并用 `map_organic.py --seed 7 --all` 重排（12 区块 / 513 节点，audit 0 错误、0 几何 warning）。
- **主图只展示主要地点**：L4 与嵌套 L3 默认 `mainHidden`（不配楼、不画符号、不出标签），只在局部图抽屉里显示；显式 `attach` 与 `attrs.mainStamp: true` 例外。局部图仍用全部 nodes 坐标分区。
- **单节点 L1 底形**：`organic.py::generate_region_organic` 允许 1–2 个子树节点的 L1 生成有机底形（无下辖的中土、怜云福地需要区域壳）。
- **测试与文档**：新增 `tests/test_map_canvas.py`；`tests/test_map_two_scale.py` / `tests/test_validate.py` 更新；`schema-spatial.md`（契约速查由 `contracts.py` 生成）、`web-contract.md`、`map.md` 同步。

## 4.21.0 — 2026-12-20

**`map_organic.py --all` 一键重生成整张 2D 地图（可选）。**

### 地图与数据

- **一键重生成整张 2D 地图（可选）**：`map_organic.py` 新增 `--all` 开关，按种子重排全部节点、重生成区块底形/地形/路线曲线/区域与势力标签位置/自由景物位置，保留名称、level、rank/label、路线端点与标签、stamp/marker 等语义字段；节点按 `places.parent` 附属树递归成簇（L2/L3/L4 同等对待，兄弟分支不穿插），有区域面的地点按渲染侧半径公式给整个子树簇留安全区，并按运行时 L4 收拢把 L4 贴在 L3+ 锚点附近；根节点用随机撒点 + 轻量斥力松弛替代规则网格，子节点环绕半径/角度抖动；写回前先跑 `atlas_map.py audit` 与 `validate.py`（有错误不写文件），通过后原子写回书根 `spatial.json`、`atlas/spatial.json` 与 `atlas/manifest.json` 并调用 `build.py` 重建 `index.html`；不传 `--all` 时 `map_organic.py` 行为不变。蛊真人已用 `--seed 20261221 --all` 重生成整张地图（王庭福地/天庭 L2 区块保持单块无洞无覆盖）并重建页面。
- **区块底形避让补齐**：`organic.py::apply_organic_layout` 为非 L1 区块主岛加入同父其他分支节点的 1.0 世界单位安全区，与审计「区块覆盖同父其他分支地点」同口径。
- **地图/地点术语统一**：按 bug.md #85 统一活跃代码、模板、skill 文档与仓库文档：`places.level` 写地理类型（L1–L4），不写成层级；区块重叠写「同 level 区块」；同父兄弟写「同父地点/兄弟地点/兄弟分支」；`places.parent` 树写归属树；地图 M 级写地图级别。重建 demo 与蛊真人页面。
- **文档与测试**：`map.md`、`schema-spatial.md`、`功能文档.md`、`ARCHITECTURE.md` 同步；新增 `tests/test_map_regen.py` 覆盖确定性、换种子变化、语义保留、几何有效与 `--all` 写回 atlas/重建页面。

## 4.20.0 — 2026-12-19

**地图区块大小 / 位置与同级重叠检查。**

### 地图与数据

- **区块生成支持有/无岛链两种形态**：`map_organic.py` 新增 `--islands auto|on|off`（默认 `auto`）与区域可选字段 `regions[].islands`（布尔，覆盖层级默认）；默认仅 L1 区块生成岛链，其他层级区块不生成离岸小岛（`parts` 只保留主岛）。蛊真人青茅山（L3 子区域）已按默认去掉岛链，L1 岛链保持原样。
- **移除未使用的区块生成分支**：主图区块生成只保留固定底形、运行时局部鼓包与 L2 像素场；删除派生 L1 凸包兜底（前后端与审计）、旧版 `content` 口径、`authored`/`extent` 区域口径及 `regionSizing` 配置与统计；势力面 `political_regions[].polygon` 改为必填并删除 `politicalHull` 兜底；`stampPolicy: all` 保留旧配图策略但不再改变区域口径，`attrs.extent` 仅用于局部图地盘权重。
- **区块固定底形 + 运行时局部鼓包**：`map_organic.py` 为所有有节点的 L1 地点补齐固定有机底形（缺失自动补壳；主岛避让其他 L1 底形与节点安全区、同级互收边），蛊真人中洲/北原/西漠也固化 `regions[].polygon/parts`；运行时节点落在底形（含离岸小岛）外时，只在节点方向生成平顶余弦窗鼓包（平顶 0.06 rad、半宽 0.32 rad、节点外留 0.9 余量），未受影响的底形顶点与岛链不变，节点拖回底形内恢复底形，不限制拖动距离；渲染、编辑器实时描边/命中、区块指标、重叠与包含检测、避让与 Python 审计共用同一份有效边界，前后端同常数同算法。
- **区块避让同父其他分支地点**：区块只覆盖归属地点子树内的节点；L2 像素场生成时对同父其他分支（父地点下其他子地点及其后代）节点清出 1.0 世界单位安全区（简化/平滑吃掉边界缺口时按格距加大清格半径重算），形成缺口/洞/多片；`map2dBlockMetrics` 新增 `nodeOverlaps`，编排检查器列出被覆盖的其他分支地点；`atlas_map.py audit` 对固定底形区块覆盖同父其他分支地点输出 warning；新增 `REGION_NODE_CLEAR` 契约常量，`organic.py` 与 JS 共用同值。
- **`map_organic.py --seed`**：新增可选 `--seed <值>` 种子盐，改变主岛/海湾/小岛形状；不传时沿用按 region id 派生的默认种子，结果不变。`apply_organic_layout` 的 `changed` 只返回 polygon/parts 实际变化的区域；蛊真人已用 `--seed 20261220` 重新生成 6 个固定底形并重建页面。
- **编排检查器**：选中区块（或节点时取其所在最深区块）显示范围 `x/y`、宽高、中心点、面积与画布占比，以及与同级区块（同 `level`）的重叠列表和占较小块比例；重叠项用强调色标出，无重叠显示「无」。
- **前端模型**：新增 `map2dRegionBounds` / `map2dRegionArea` / `map2dRegionOverlap` / `map2dBlockMetrics` / `map2dBlockRegionOf`，支持 `parts` 与 `holes`，包围盒快速排除后 64×64 采样求交。
- **静态审计**：`atlas_map.py audit` 新增同级区块重叠检查（`novel_atlas/map/overlap.py` + `derived.py`），同一 `level` 且无祖先/后代关系的手写 `regions` 与渲染期派生 L1 区块（按子树节点坐标凸包，不含素材外框）重叠面积 ≥ 较小块 0.5% 时输出 warning，不阻断构建；派生项在 warning 里标注「派生」；`layer` 指向父层、`name` 指向层内子地点的子区域（如南疆层里的青茅山）按子地点层级算，不与父区块比较；阈值登记在 `map/contracts.py` 并生成到 `schema-spatial.md`。
- **节点越界检测**：节点最终渲染位置（配图避让、L4 收拢、画布夹取后）不在所属最深区块多边形内时，`atlas_map.py audit` 逐条输出 warning；编排检查器选中该节点时显示「不在所属区块边界内（位置 x, y）」。所属区块与检查器「所在区块」同口径，派生 L1 在审计 warning 里标注「派生」；派生 L2 像素场仍不在静态审计内。
- **避让边界约束**：素材框同级避让、画布夹取与 L4 收拢把节点限制在所属手写区块多边形内，无手写区块或原始坐标已在区块外时用所属 L1 原始节点凸包兜底；主轴被边界挡住时改推另一轴。节点不再被避让推出区块，原始已越界节点保持原样并由越界检测报告。
- **派生 L1 凸包去素材外框**：渲染期派生 L1 区块只用子树节点坐标做凸包，不再把素材外框和子 L2 面顶点撑进去，消除西漠/中洲/北原/南疆之间的派生区块重叠；素材仍可略微伸出 L1 底色边界。
- **区域面按逻辑多边形绘制**：L1/L2 区域底色不再做 Chaikin 内缩平滑，避免矩形/多边形角部被切掉导致逻辑上在区块内的节点视觉上落到区块外（蛊真人的南疆四角山、石林、商家城等）。
- **圆角边界固化**：手写 L1/L2 与派生 L1 边界在模型/审计读取时做向外微凸圆角（半径 2.2，曲线经过原顶点并包含原多边形）；渲染、编辑器描边、同级重叠检测、节点包含检测与避让约束共用同一份圆角多边形，`map_layout` 原始 `polygon` 不改写。
- **有机边界生成**：新增 `map_organic.py` 与 `novel_atlas/map/organic.py`，按区块子树节点凸包 + 固定种子多频噪声生成带海湾的主岛与离岸小岛，直接覆盖 `spatial.json` 的 `regions[].polygon` 并写入 `regions[].parts`（不保留 `source_polygon`）；渲染、编辑器平移、同级重叠、节点包含与审计均支持 `parts` 多片边界。蛊真人南疆/青茅山/东海已按该方案重建，节点越界与同级重叠均为 0。
- **派生 L1 最小宽高**：派生 L1 区块包围盒不足 8×8 时，生成带噪声的椭圆有机外轮廓归一化到最小宽高并与原多边形取凸包（西漠由 1.3×8.8 细缝变为约 8×8.8 的圆润区块，不再是矩形），前后端同口径，节点仍全部在区块内。
- **文档与测试**：`map.md`、`web-contract.md`、`功能文档.md`、`ARCHITECTURE.md` 同步；新增 `tests/test_map_block_metrics.py` 覆盖几何计算、审计 warning 与前端模型指标。

## 4.19.0 — 2026-12-19

**地点新增语义类型 `places[].type`，自动配图按 manifest `place_type` 选素材。**

### 地图与数据

- **素材清单**：`atlas-kit/manifest.json` 保留原 `type` 类别，为全部可摆放素材新增 `place_type`（`mountain` / `water` / `sect` / `city` / `pass` / `cave` / `village` / `market` / `island` / `town`）；`base` 与 `support` 不写。
- **地点字段**：`places[]` 新增可选 `type`，枚举与素材 `place_type` 共用 `PLACE_TYPES`；L1 继续由 `branch` 表达；`merge` 归并时补 `type`，`validate` / `lint_batch` 校验越界（新错误码 `place_type_invalid`）。
- **自动配图**：`atlasAutoStamp` 优先读 `places[].type`，从同 `place_type` 素材池按地点 id 确定性哈希挑一张，宽度按 `ATLAS_PLACE_TYPE_W`；显式 `atlas.stamps` 仍优先，无 `type` 回退旧名称规则。
- **推断脚本**：新增 `place_types.py`（`check` / `write`），按显式配图素材与地名规则回填 `places[].type` 并同步切片校验和；三本存量书已回填并重建。
- **抽取规范**：`batch_template.md`、`schema.md`、`place-taxonomy.md`、`analyze.md`、`web-contract.md`、`schema-spatial.md` 同步说明；新增测试覆盖清单、规则、校验、推断与前端选图。

## 4.18.0 — 2026-12-19

**示意 2D 地图：0–100 只约束生成，显示与编排不再受边界限制。**

### 地图

- **自由画布**：`map_layout.canvasMode` 新增 `bounded`（默认）/ `free`。生成阶段（含 `seed`）仍写在 0–100 生成画布内，`bounded` 下 audit / validate 按 0–100 严格校验；编排把节点或区块拖出 0–100 后导出自动写 `free`，此时坐标只要求有限数字，`apply-layout` 与构建不再拦截。
- **显示与取景**：全图取景改为「0–100 生成画布 ∪ 内容包围盒」；内容都在 0–100 内时保持原样，越界后按原横纵比例整体适配。编排拖拽去掉 0–100 夹取，拖到舞台边缘时视图自动平移，松手后内容越界则重新适配。
- **派生区域面**：像素场网格支持传入世界矩形与 `gx/gy`，L2 区域面与 L1 底形随内容范围扩展；局部图仍用固定 0–100 本地画布。导出 JSON 补齐 `mode/canvas/note`，本地快照与恢复同步 `canvasMode`。
- **文档与测试**：`schema-spatial.md`、`map.md`、`web-contract.md` 同步生成/显示口径；`test_map_two_scale.py` 新增自由画布模型、区域面、快照与审计断言。
- **移除岛链椭圆**：`terrain.islets` 字段的代码绘制、数据契约、校验、文档与样例数据一并移除；页面不再画浅米色椭圆加小尖角的小岛。

## 4.17.0 — 2026-12-19

**地图 stamp 默认尺寸压小，显式配图过大时审计提示。**

### 地图

- **默认宽度压小**：显式 stamp 未写 `w` 时，建筑与景物默认 4.5（地形 14 / 水 10 / 植被 6 不变）；地图编辑器挂建筑、渲染默认宽度与碰撞/避让默认宽度共用 `ATLAS_STAMP_DEFAULT_W`，避免新书沿用旧的 `architecture: 8`（`attach` 后占画布宽 11.2%）。
- **文档与样例**：`schema-spatial.md`、`web-contract.md`、`map.md` 写明建筑/景物 `attach` 建议 `w` 3–5.5，示例从 8.4/8.5 改为 5.0；虚构样例同步调整并更新切片校验和。
- **审计提示**：`atlas_map.py audit` 对建筑/景物类显式 stamp 的 `w > 6` 给出 warning（不阻断构建）；`map/contracts.py` 增加 `STAMP_W_DEFAULTS` / `STAMP_W_RECOMMENDED` / `STAMP_W_WARN` 与契约速查行；`map/context.py` 新增 `atlas_asset_types()`。

## 4.16.0 — 2026-12-18

**批次 JSON 改为单行输出：模板与派发要求去掉缩进，降低每批输出 token。**

### 拆书流程与批次

- **批次 JSON 单行输出**：`batch_template.md` 明确要求「只写一个单行 JSON 对象（不要缩进、不要换行、不要多余空白）」，输出结构示例由 23 行缩进压成单行并注明勿照抄换行；`analyze.md` 的「prompt 必须自包含」清单补上单行 JSON 输出要求；`tests/test_batch_input_docs.py` 新增文档契约断言（模板要求与示例单行可解析、派发清单含要求）。批次 JSON 字段契约、`lint_batch` / `merge` / `validate` 行为与错误码不变。

## 4.15.0 — 2026-12-17

**长书拆书链路加固：声明式图鉴、目录预算与逐批刷新、地点/伏笔 id 确定性派生、批次阶段前移校验；页面样式去重与百科/图鉴交互修正。**

### 拆书流程与批次

- **批次原文合并**：`chunk.py` 在 `chapters/` 之外派生 `<书目录>/chapters-batch/batch-NN.txt`（每批 10 章，每章前 `===== ch-XXXX · 标题 =====` 分隔行，正文与单章文件一致，重切原子替换整个目录）；`novel_atlas/batches.py` 抽出 `BATCH_CHAPTERS` / `batch_range()` / `batch_of_chapter()`，与 `catalog.py` 的批次窗口共用。`analyze.md` 与 `batch_template.md` 写明子 agent 一次 Read 合并原文，分隔行不算段落、不是正文，`pM` 仍按单章非空正文行计。
- **模板精简与常见错**：`batch_template.md` 由 14.8 KB 压缩到约 12.5 KB，顶部新增「常见错」五条（concepts 必须显式 id、battles 只写人物、关系端点与 `new_entities` 只能写实体、`quote` 逐字摘、地点 id 不自造 slug），修正硬规则 2 的 id 规则表述；补充概念 kind 例子与 `aliases` 写法、`{{CONCEPTS}}` 占位符。
- **失败回灌**：`failures.py` 新增 `hints` 子命令（按错误码聚合失败台账并附 `diagnostics.CODES` 说明）；`analyze.md` 要求父 agent 每次派发前把 hints 输出附进子 agent 任务；`--batch` 只报本批、`--all` 只给父 agent 归口，并补父 agent 收口清单（`lint --all` → `merge.py` → `alias_name_conflicts` / `merge_overrides.json` → `validate.py`）。
- **批次阶段前移校验**：新增 `novel_atlas/spoilers.py` 共享剧透词表，lint 单批新增 `foreshadow_spoiler`、`entity_desc_spoiler`、`power_history_realm_note` 三个 warning（`lint_batch` 读书根 `realms.json` 校验 `power_history.note` 境界名与 `realm` id 是否对应）；`diagnostics.CODES` 登记并重渲染 `error-codes.md`。
- **地点 id 可留空**：`names.place_id(name)` = `p_` + `sha1(norm(name))[:8]`，merge 对缺 id 地点按规范地名派生（同名跨批同 id），显式 id 保留；lint 允许有地名缺 id，冲突报错附派生建议；`contracts.py` 的 `places.id` 改可选。
- **伏笔 id 可留空**：`names.foreshadow_id(content)` = `f_` + `sha1(norm(content))[:8]`，merge 对缺 id 伏笔按 content 派生，显式 slug / 目录 id 保留；`chapters[].new_foreshadows` 退化为可选（只写本批显式写了 id 的伏笔）。
- **概念可见性与别名归并**：`catalog.py` 新增「已登场概念目录（id｜kind｜正名｜别名）」段（legacy / 预算 / 全量三路径）；`merge_concepts` 同 kind 内按正名/别名并簇（跳过单字别名与通用词，跨 kind 不并）；`lint --all` 新增同名跨类聚合 warning（按集合:类型/类别组合汇总、最多 5 例，排除 `entity:org` ↔ `place`）；地点节头置顶 L1 根节点。
- **并行抽批与目录预算**：`catalog.py` 目录按目标批次版本化（`catalog-batch-NN.md` + `-full.md`），每次补位派发前由父 agent 刷新；`--before batch-NN` 即目标批次窗口（`--for-batch` / `--chapters` 可覆盖）；默认字符预算 18k → 32k，截断时改用「相关性压缩视图 + 全量索引」，地点与未回收伏笔优先，省略标条数并写同哈希 `catalog-full.md`；并行在飞批次刚埋伏笔的回收用 `f_pending_*` 待归并记录，merge 按内容相似度并回；委派规则只写在 `analyze.md` 第 3 步，`SKILL.md` 只指路。

### 声明式图鉴（feature #3）

- 新增 `collections.json` 声明与 `collections.request.json` 请求：用户定类别，agent 定纳入口径与字段；`lint_batch` / `merge` / `validate` / `catalog` 全链路接入，`atlas/collections.json` 为可选切片，无声明书产物不变。
- 新增图鉴视图（`template/85-collections.feature.js` / `.css` / `.html` 按数据注入，无声明不注入），支持分类标签、筛选、排序、进度遮罩与详情跳转；skill 包合并模板保留功能注入位，修复 skill 包构建页面图鉴入口点击无反应（bug #81）。

### 页面与样式

- `viewer.css` 消除覆盖层冗余（删除 75 个整块 + 裁剪 134 个块的冗余声明，`:root` 收敛为 1 处；Chrome 逐像素与全元素计算样式零差异），并拆成 `00-reset` … `99-shell-footer` 共 17 个按职责命名的源文件；`sync_skills.py` 生成包内单个 `viewer.css`，`load_css_source` 统一拼接逻辑。
- 修复百科 / 图鉴点实体卡片跳图谱（bug #82）：留在当前视图打开详情抽屉；`select()` 的 `ensureNodeVisible` / `pulseNode` / `centerOn` 收进 `curView === 'graph'` 分支，图谱内行为不变。

### 打包与素材

- `pack_skill.py` 打包文本按 LF 归一化，并在打包前拦截解压后超过 3 MiB 上限的体积。
- 移除 5 张底件（`island_rock` / `town_02` / `plinth` / `peak_02` / `dead_tree`）并同级替换引用给 skill 包瘦身（web 素材 26 → 21 张）；同步重建 demo 与真实书页面。

## 4.14.0 — 2026-12-16

**地图编排支持拖动 L1/L2 区块（子树联动），坐标所见即所得，并新增 `atlas_map.py apply-layout` 写回。**

- 编排模式新增区块命中与拖动：点击优先命中节点/stamp，空白处按最深层级命中区块（L2 优先 L1）；拖动节点或区块按 `places.parent` 子树刚性平移（手写 `regions[].polygon` / `label_at`、子树节点、手写子区块、`routes[].curve`、`political_regions` 同步平移），按画布 0–100 夹取。
- 编排按钮旁新增「保存」：把当前编排写入浏览器 localStorage（按书名 + `analyzed_at` 区分），刷新后自动恢复并在提示条说明；「重置」清除本浏览器保存并重载；「导出」JSON 新增 `political_regions` 字段。
- 派生区块（`r_auto_*`）拖动只平移其成员节点/手写子区域，不写派生 polygon，由渲染器按既有规则重算。
- #16 所见即所得：进入编排、拖动结束与导出前把渲染后的最终坐标（碰撞避让/L4 收拢/clamp 后）写回 `MAP_LAYOUT.nodes`；节点检查器显示最终 `(x, y)`，区块检查器显示层级/手写或派生/影响节点数；区块选中与悬停高亮边界。
- `atlas_map.py` 新增 `apply-layout --book <书目录> --in <导出的 map-layout.json>`：合并进档案跑 `audit_data`，有 error 不写文件；通过后原子写回 `atlas/spatial.json` 与源 `spatial.json`（保留已有字段，缺源文件时创建最小骨架）。
- `references/map.md`、`schema-spatial.md`、`references/cli-contract.md` 同步编排器、区块拖动与 `apply-layout` 说明；新增模型与 CLI 测试并真实页面截图验收。

## 4.13.0 — 2026-12-16

**CLI 参数表与错误码表改为从单一源生成；发布前检查收口；测试断言规范固化。**

- 新增 `references/cli-contract.md`：由 `novel_atlas/cli_contract.py` 从各脚本 `build_parser()` 反射生成全部可见脚本/子命令的参数、默认值、枚举与说明；`SKILL.md` 加指引，`tests/test_contract_docs.py` 比对文档块。
- 新增 `references/error-codes.md`：`diagnostics.VALIDATOR_CODES` 统一登记 lint / validate / map / realms / place_levels 现有规则标签、等级与说明；`tests/test_diagnostics.py` 用 AST 对照调用点，漏登记或等级漂移变红。不改任何现有输出文案、码与退出码。
- 新增 `scripts/release_check.py` 发布前检查：串联版本标记、skill 副本校验，并在临时目录实际打包一次，核对 zip 内 `SKILL.md` 版本、两级目录结构与关键文件；`.github/workflows/contract.yml` 增加该步骤。
- `README.md` / `README_EN.md` 补「升级与清理旧安装」说明（只保留一份安装、Release 附件与仓库根 zip 的区别、目录名与平台资产名）。
- `AGENTS.md` 固化测试断言规范：核心规则纯函数单测、按错误码/行为断言，旧测试不批量重写，端到端 subprocess 只留关键链路。

## 4.12.0 — 2026-12-16

**分章失败不再破坏旧产物；`--range` 进入 `chunk_params`；地图与空间关系契约单一源，地图审计也查 `spatial_relations`。**

- `chunk.py` 零章节重跑退出 1 时不再清空已有的 `chapters/`、`front-matter.txt`、`chunk-meta.json` 与 `meta.json`；正常重跑用临时目录原子替换旧章节并原子写元数据。
- `novel_atlas/store.py` 抽出 `atomic_write_text` / `replace_dir`；`book.write_meta`、`atlas_map.py seed --apply` 写回 `spatial.json`、`merge/places.py` 写 `place_levels.overrides.json` 改用原子写。
- `chunk_params` 新增 `range`（原始 `--range`，空串=未用），并按参数清单 `CHUNK_PARAMS` 生成；`tests/test_chunk_legado.py` 对比 parser 参数、拦住新增切章参数忘记记录。
- 新增 `novel_atlas/map/contracts.py`：`map_layout` / `spatial_relations` 的枚举、范围、默认值只声明一次，`validate` 与 `atlas_map.py audit` 共用；`schema-spatial.md` 新增由它生成的「契约速查」块，`tests/test_contract_docs.py` 比对。
- `spatial_relations` 校验抽到 `novel_atlas/map/spatial.py`，`atlas_map.py audit` 现在也校验空间关系；同一记录的多项 error 合并为一条（列出全部问题），warning 保持逐项。
- `regionSizing: authored` 的文档改为「只停用 L2 推导，L1 仍自动补底形」，补地图模型测试锁住该行为。
- `WORKFLOW.md` 与 `references/analyze.md` 同步 `range`、零章节保留旧产物与 `chunk_params` 说明；`docs/ARCHITECTURE.md` 单点真相表补地图契约与 `CHUNK_PARAMS` 指针。

## 4.11.2 — 2026-12-15

**chunk-meta 记下分章输入参数，扩章重切可复用同一口径。**

- `chunk-meta.json` 新增 `chunk_params`：`limit` / `min_chars` / `forced_mode`（空串=自动探测）。第一轮用了非默认参数时，第二轮扩章可直接查出并照抄，只把 `limit` 改成新的累计章数，避免章号漂移让已写批次的 `chN` 证据失效。
- `detected_mode`（探测结果）与 `forced_mode`（用户输入）分工明确；既有字段与 lint/merge/validate 读取逻辑不变。
- `WORKFLOW.md` 与 `references/analyze.md` 同步说明扩章时的查参步骤。

## 4.11.1 — 2026-12-13

**零章节不再假装成功；泛名引用与 merge 同口径；规则测试改从包 API 导入。**

- `chunk.py` 在「一章都没写出」时终端和 `--json` 都退出 1，JSON 的 `ok` 为 false；只要写出至少一章，部分短章被 `--min-chars` 跳过仍退出 0。文档补了这条退出码边界。
- `EntityIndex` 对「姓氏+氏」按 group 判断：同名分属不同 group 时判为歧义、不能再用正名引用；同一 group 或唯一记录仍可解析。lint 的本批兜底同步收紧，不再放行 merge 必然解析不出的引用。
- `tests/test_audit_fixes.py` 与 `tests/test_place_levels.py` 的规则测试改从 `novel_atlas` 包导入；`寒山门` 改成行为断言，不再读 `lint.py` 源码字符串。CLI 端到端测试继续保留。
- 真实验证：`凡人修仙传` 80 批 lint 0 error；全量 unittest 661 项通过；干净包零章节退 1、部分短章退 0。

## 4.11.0 — 2026-12-13

**首页不再把合并器的技术备注当简介；字数区分「已分析」与「全书」；skill 包 manifest 不再指向包外的东西。**

- 首页简介优先读 `meta.json.blurb`，否则从 `front-matter.txt` 的「内容简介」提取（≤160 字），都没有时显示通用文案；`meta.note` 仍保留技术备注，不再出现在首页。
- 部分分析时，首页与 `设定集.md` 头部显示「已分析 X 字 / 全书 Y 字」；首页不足 1 万时保留「字」，否则按万字取整，不再把 712 字写成「0 万字」；全书分析时只显示全书字数。章节覆盖仍用「已分析 done / total 章」。
- `atlas-kit/manifest.json` 源文件删除失去语义的 `asset_count`；`sync_skills.py` 生成 skill 包 manifest 时只保留包内真实存在的 web 素材，去掉 `worlds` / `renderer`，把 `style` 改成包内实际的 webp 数量，并重算计数，避免新用户按清单核对时以为缺件。
- 新增 `parse_blurb` 与首页/导出字数测试；`schema.md` 补 `blurb` 字段。

## 4.10.0 — 2026-12-13

**同一个伏笔 id 指多件事从提示升成跨批错误；三本本地书的数据已先修干净。**

- `check_cross_batch` 对「同一个伏笔 id 在不同批次指了不同内容」由 warning 改成 **error**，与「id 跨表重名」同级。`merge` 前的复查会挡住整本书，且不能用 `--allow-lint-errors` 跳过；错误文案不变，仍说明「基 id 归先出现的那条 / 请给其中一条换一个 id」。
- 三本本地书按同一口径修完数据：《蛊真人》正式副本、`output/蛊真人` 旧副本、`output/凡人修仙传`。改法只有两种——把独立线索换成 `_b` 新 id 并同步改章节引用，或把同一条线索的措辞统一。修后三本 `lint_batch --all` 都是 0 错误、0 条伏笔冲突，`merge` / `build` 退出码 0。
- `lint_batch.py` 的跨批检查说明补上这条 error。

## 4.9.0 — 2026-12-13

**伏笔归并后的 id 映射接到章节引用上；同一 id 指两件事会在跨批检查里报出来。**

- `merge_foreshadows(with_map=True)` 返回「批次里写的 id → 最终 id」，`merge_book` 先并伏笔再并章节，`new_foreshadows` 按它改写。以前伏笔按内容归并、后一批写的 id 消失，指向它的章节引用被 `cleanup` 静默剔除；现在能落回保留的那条（`_2` 后缀同理）。
- `check_cross_batch` 对「同一个伏笔 id 在不同批次指了不同内容」给 warning：merge 按内容归并、基 id 归先出现的那条，章节引用只会指到它。判 warning 而不是 error，是因为真实书现有 24 处，判 error 会挡住整本书合并（跨批 error 不能用 `--allow-lint-errors` 跳过）；数据修完再单独升级。
- 引用契约不变：`new_foreshadows` 仍只认本批显式 id，跨批写进来的不救回，仍由 `cleanup` 剔除并打印条数。
- 真实书回归：1000 章 / 100 批的 `atlas/`、`merge-log.json`、`site/index.html` 与改动前逐字节一致；跨批提示 55 → 79 条，多出的 24 条即同 id 不同内容。
- 文档：`schema.md` 的引用字段表写明伏笔引用在 merge 时会改写；`ARCHITECTURE.md` 的单点真相表补「旧 id → 最终 id」的出处。

## 4.8.0 — 2026-12-13

**引用字段的范围与写法收成一张表；批次字段清单有了唯一声明。**

- `novel_atlas/refs.py` 新增 `REFERENCES`：`relations.s/t` 与 `chapters.battles.a/b` 认本批 + 目录的 id / 派生 id / 正名，`new_entities` 只认本批，`new_foreshadows` 只认本批显式 id。`lint_batch` 与 `merge` 读同一张表；别名在这六个字段里一律不可引用（此前只是「没进集合」，没有测试锁住）。
- merge 的 `new_entities` 改为按批次局部解析，再经 `id_map` 落到最终 id。以前用合并后的全局索引，能解析 lint 判错的跨批登记——`--allow-lint-errors` 时自检结论与产物互相矛盾。lint 通过的批次产物不变。
- `merge/cleanup.py` 剔除引用时打印实体 / 伏笔条数，不再静默删除。
- 新增 `novel_atlas/contracts.py`：7 个 section 的批次字段只声明一次，渲染进 `schema.md` 的「批次输入」一节；`batch_template.md` 的 JSON 示例与声明同键由测试看守。`ARCHITECTURE.md` 的单点真相表与「加一条 lint 规则」补了指针。
- `batch_template.md` 写明 `new_entities` / `new_foreshadows` 的范围，以及伏笔 id 首次出现后逐批复用——伏笔没有 id 映射，换 id 等于另起一条。
- 测试新增引用契约矩阵（字段 × 范围 × 写法）与文档一致性两组。

## 4.7.0 — 2026-12-13

**`--book` 写在子命令前后都能用。**

- 原来只有部分入口能在子命令前写 `--book`：`atlas_map.py` 把 `--book` 只挂在子命令上，写在前面会被当成子命令名，报 argparse 的 `invalid choice`；其余带子命令的入口（`audit` / `realms` / `place_levels` / `slices` / `failures` / `mentions`）只挂顶层，写在后面报「缺少 `--book`」。
- 现在顶层与每个子命令各挂一次（子命令用 `SUPPRESS`，不覆盖顶层值），7 个带子命令的入口两种写法都可用；缺 `--book` 由 `main` 检查并以用法错误退出（码 2），提示带示例。
- `migrate_realms.py` 改用共享的 `add_book()`，与其它入口一致。
- 顺带修复 `atlas_map.py info` 的 `NameError`：`atlas_asset_ids` 在此前拆分时漏了导入，`info` 子命令一跑就崩，此前没有测试覆盖。
- 工具 schema 保持 `book` 必填：子命令统一标 `needs_book`，反射层据此恢复 `required`。

## 4.6.0 — 2026-12-12

**区域 layer 指到 L3+ 由审计拦下；L4 / 1.4 / 3.03 三处文档按代码改正。**

- `atlas_map.py audit` 对 `regions[].layer` 指向 L3+ 的地点报 **error**（带区域 id、名称、层级与改法），`atlas_map.py build` 因此在出图前中止。原来只校验 `layer` 存在，渲染侧却直接丢弃这类区域，页面少一块而全程无提示。区域只允许挂 L1/L2，`web-contract.md` 与 `map.md` 同步写明。
- `map.md` 的 L4 表述与代码一致：L4 不配楼，但以几何符号留在主图；嵌套 L3 完全不出现（原来写「只进局部图」「不上主图」，与 `schema-spatial.md`、`web-contract.md` 相反）。
- `w` 的换算口径写进 `web-contract.md` / `schema-spatial.md`：`attach` 到节点时实际宽度 = `w` × 1.4，自动配图再乘 rank/L4 系数；碰撞足迹固定按 `{w+0.3, w×3.03+0.9}` 估，与视口比例和素材宽高比无关。

## 4.5.0 — 2026-12-12

**引用可以写正名，留空 id 的新实体不再需要手写 id；`id_map` 不再把基 id 让给 `_2`。**

- 批次里引用实体（`relations[].s/t`、`chapters[].new_entities`、`battles[].a/b`）可以写**正名**，`lint_batch` 与 `merge` 都按「本批正名 → 派生 id」解析。原来只认显式 id，模板教的「留空 id」一旦被引用就必然报错、只能回头手写 id。
- 别名不参与解析（写别名报「不在本批实体中」）；同一批里同名而 `type` 不同会报 `entity_name_ambiguous`，要求写全名或按模板手写可区分 id。
- `id_map` 改两遍写入：每个最终 id 先自映射，再补旧 id。同名两条派生 id 相同时，基 id 归真正持有它的记录，不再被加 `_2` 的那条覆盖。
- `chapters[].new_entities` 也走同一套解析：实体在合并中改了 id 的登记（如 `e_zhangtie` → `e_tienu`）不再被当断链删掉，真实书回归中 46 章的首现登记补回。
- 文档：`schema.md` 补「为什么 id 是 hash 而不是名字」与「引用可写正名」的边界；`batch_template.md` 第 3 条同步。

## 4.4.0 — 2026-12-12

**catalog 的 --out 与其它脚本对齐；地点布局开关不再被剧透截断抹掉。**

- `catalog.py --out` 的相对路径改按当前工作目录解析（原来按书目录），与 `build.py` / `export.py` 一致；同一套命令里的 `--out` 语义不再分裂。
- 页面投影的 `safeCopy` 在替换 `attrs` 时保留 `mainStamp` 与 `extent`：这两个是作者的地图布局开关，不是剧透文本。以前地点带 `attrs_safe` 时它们会被整块替换掉，强制上主图与区域 sizing 静默失效。剧透文本仍按 `attrs_safe` 截断。
- `web-contract.md` 的区域名位置说明订正为与代码一致：取 `label_at`（仅 L1）或区域面视觉中心，放不下就隐藏、不换位。
- 文档补齐：`SKILL.md` 与 `analyze.md` 写明 `--out` 相对路径按**当前工作目录**解析（原来只交代了 `--book`），`catalog --out catalog.md` 这类示例补了落点说明；`schema.md` 的文字投影章节写明 `attrs` 被 safe 值替换时 `mainStamp` / `extent` 会保留，以及新增布局键要加进 `LAYOUT_ATTR_KEYS`。

## 4.3.0 — 2026-12-12

**重复合并字节级一致；地点层级结论有专门的输入文件。**

- `analyzed_at` 改为内容哈希（16 位 hex），`merge-log.json` 的 `generated_at` 与 `progress.json` 的 `at` 同步。同一输入连续 merge，`atlas/` 全切片、`manifest.json`、三份日志逐字节一致；`anomalies` 的 `generated_at`、导出页脚文案跟着改，不再是时间语义。
- 新文件书目录 `place_levels.overrides.json`：地点 `level` / `branch` / `parent` 的结论写这里，merge 每次读回套用，重跑不丢。`place_levels write` 把推导结果同时写进 atlas 与这个文件（atlas 供本轮用、overrides 供下次 merge 重建）；文件里已有的条目一律不动，agent 结论不会被脚本覆盖。
- `atlas/` 明确定位为 merge 生成的最终产物、不要手改（下次整体重建）。`SKILL.md` 与 `WORKFLOW.md` 补「数据错了改哪里」对照表：实体归并、境界、地点层级、地图、抽取内容、书身份各有唯一输入文件。`README.md`、`schema.md` 的「唯一事实源」措辞同步改。
- `merge_book()` docstring 与输入面清单按实际代码改写；`--out` 只影响 `merge-log.json` 的父目录。

## 4.2.0 — 2026-12-12

**抽取时才发现的境界有出口：进待处理清单；战力时间线的口径四处统一。**

- 分批抽取遇到权威 `realms.json` 里没有的境界时，`power_history.realm` 照原文写名字即可，不用编 id。merge 认不出就收进书目录的 `realms.pending.json`（带实体、章号、备注、来源批次），相关条目扣下不进 `atlas/`，不再拖到 `validate` 才报错。
- 清单由 agent 复核后写结论：`realm`（补齐 `family`/`rank`/`stages` 后跑 `realms.py synthesize` 进权威文件）、`alias`（写 `alias_of`，merge 时改写到目标境界）、`ignore`（丢弃）。merge 重跑只刷新 `seen`，不覆盖结论、不删条目。每批 `catalog.py` 的境界段也能看到还没结论的名字。
- 战力时间线统一按 `(章号, 境界, 小阶段)` 去重：同章允许有多条（换境界或换小阶段各算一条），`validate` 规则 6 只拦章号回退；人工时间线同键优先。以前同章换阶段会被压掉、同章不同境界会被误报成跌境。
- 没有 `realms.json` 时不再从批次凑体系（各批只看十来章，凑出的顺序不可信）：体系为空，批次里的境界名走上面的清单。`batch_template.md` 与 `catalog.py` 的提示统一为「体系为空时 `realms` 留空」。
- 已有书：重跑 `merge.py` 生成清单、写结论后再按上述流程重跑；确认的新境界要跑 `realms.py synthesize` 才进 `realms.json`。

## 4.1.1 — 2026-12-12

**境界定义句认得更多句式；取不到主语的族改叫「默认」。**

- `realms.py scan / write`：以下写法现在都能取出完整的等级链——动词后带冒号、「共分／共有 N 层：」、
  「共分 N 层，分别是…」（量词在另一小句）、「分成」「分作」、列表以「N 个境界／层次」收尾。
  以前这些写法一句都取不到，整本书就不生成境界体系。
- 族名：先剥「修为／境界」这类后缀再删虚词，「修士修为分为…」不再得到「修士修」。定义句里取不到
  主语时族名叫「默认」（第二个起叫「默认2」），与 merge 兜底、overrides 不写族时的名字一致；
  没有定义句的族仍叫「体系N」。
- 扫描不到境界时的提示改为「可能句式没命中，也可能这本书没有修为设定」，并指向
  `realms.overrides.json`；`catalog.py` 境界段的提示同文案。
- 修复：定义句声明了总数、条目又没有数词形态（如「共分三层：铜身、铁骨、金身」），而书里另有
  数词形态的等级（如「三转」）时，扫描会直接崩溃。
- 已有书要重跑 `realms.py write` 才会用到新规则。原来叫「体系N」的族会和 overrides 里叫「默认」
  的族合成一个族，族内 rank 重复由 `check` 报出。

## 4.1.0 — 2026-12-11

**实体 id 不再靠人想：新实体留空，按「正名 + type」派生。**

- `merge` 遇到没写 id 的实体，派生 `e_` + 8 位 hex（name + type 的 sha1）。同一实体
  跨批次、重跑、换机器都得到同一个 id；手写的可读 id 一律保留，存量批次零改动。
- `lint_batch` 允许实体缺 id（非实体仍必须写），并新增一条 error：`e_new_001` / `e_001`
  这类占位 id 直接拒。真实事故是 14 个实体共用一个占位 id，跨批检查拒绝合并。
  占位判据只认「短数字」和明确的占位前缀——派生 id 有 2% 概率全是数字，不能一刀切。
- 境界 id 同步升到 8 位（32 bit：两千级时碰撞率从 11% 降到 0.05%），并加后缀兜底：
  两个不同名字算出同一 id 时后者变 `..._2`，不再等 `check` 报重复。
- `catalog.py` 的目录改成「正名｜类型｜别名｜id」：名字才是认人的依据，id 只是要抄对的键。
- `batch_template.md` 允许 `"id":null`，并写明「同名不同人才手写区分 id」。

## 4.0.0 — 2026-12-11

**境界体系改为可比域 + 族内层次（v3 数据，不兼容旧结构）。**

- 删掉代码里的境界词表：只认「等级」元词汇与等级单位量词，顺序来自枚举句 / 上下位句 / 数词族。
  表外体系（数字 + 单位、前缀序列、任意命名链）不改代码即可识别。
- 数据从「一条全局 order 链」改为 `families[]`（可比域，带 `power_kind`）+ `realms[].rank`（族内层次，
  允许并列、允许不连续）+ `path`（族内并行命名空间）。跨族不可比，`battles.gap` 跨族填 `null`。
- 产物分三层：`realms.scan.json`（机器，可重写）/ `realms.overrides.json`（人工，只写差异）/
  `realms.json`（合成权威）。重扫不再冲掉人工结论，`--force` 随之取消。
- 不再有「低置信只写 proposal」的闸门：默认落盘可用初稿，质量靠证据（坐标 + 引文，check 校验）、
  可疑度排序（`review`）、增量订正（overrides）控制。`verified=false` 的条目在页面上虚线与角标标出。
- `check` 改为分级体检：`error` 只留会让下游崩的，语义问题一律 warning，不阻塞 build。
- 展示序号改由 `view_index` 提供（构建期生成）：裁剪只重排它，`rank` 永不改写。
- 新增 `scripts/migrate_realms.py`：旧 `realms.json` 一次性迁移，id 与 `power_history` 原样保留，
  `_` 前缀人工键进 `meta` / `excluded`。
- 新增 `families` / `excluded` / `view_index` 三个 atlas 切片；`slices.py`、`catalog.py`、导出、投影、
  疑点规则、`accuracy.py` 与 gold set 同步改口径。

## 3.3.22 — 2026-12-10

**分章引擎照抄 legado：完整规则表 + 命中投票 + 失败重试 + 卷判定。**

- 规则表换成 legado txtTocRule.json 的 18 条（Python 适配变长 lookbehind），替换此前手写的 9 条模式。
- 解析流程照抄 TextFile.kt：整行作标题（title 现为原文整行，如「第一节：标题」）、按命中数投票择一、章长超 100KB 换下一条规则重试。
- 卷标题按 legado isVolume 判定（两标题间无正文即为卷），卷名挂到后续章，不再产生 0 字段假章。
- 契约：title 变为整行原文；楔子/番外由目录规则命中成为独立章（不再并入相邻章）；ch 仍为连续顺序号，source_ch 保留原文章号。
- 实测：凡人修仙传 2451 章、蛊真人 2285 章（6 个卷名正确归位），两本均无正文误匹配。
- 保留两处对 legado 原版的必要增强：圆括号标题、尾部水印清理。

## 3.3.21 — 2026-12-10

**修复分章把正文句子当标题的问题。**

- `section_zh` 规则强制要求「第」字，并去掉容易误匹配的「场/幕」单位——正文里的「一场激斗」「第二场便由…」不再被当成章节标题。
- 标题若是超过 15 字的完整句子（以句号/叹号/问号等收尾）则视为正文噪音；短标题（如「古月方源！」）照常保留。
- 实测长篇从 2432 个命中（含 60 个短章/正文句子）修正为 2282 个干净章，零短章、零可疑标题；卷内重新编号靠顺序号 `ch` 消除歧义。

## 3.3.20 — 2026-12-10

**分章改用 legado 式规则投票，卷间重编号不再丢章。**

- 规则库扩到 9 种，新增方括号/圆括号包裹标题、章卷倒装序；中文数字支持大写与廿/卅，并兼容数字与汉字混写（如「廿1章」）。
- 模式探测改为「命中数投票 + 章长校验择一」；标题行允许更长并自动剥离尾部站点水印，不再因超过旧长度上限被丢弃。
- 混合格式书用章级规则补充主规则未覆盖的标题行，三道闸（标题形态、行号去重、章长校验）挡住正文误匹配。
- **契约变更**：输出章号 `ch` 改为按行位置连续编号（legado 的 index），原文章号保存到新增字段 `source_ch`；`chunk-meta.json` 与 `--json` 新增 `renumbered_chapters` 列出编号发生变化的章。`chapters[].ch`、`--range` 现按连续顺序号解释。
- 移除「章号必须递增」的硬过滤：卷间重新编号的真章（实测 8 章）不再被静默丢弃。

## 3.3.19 — 2026-12-09

**图谱布局支持本地缓存复用。**

- 布局收敛完成后，按「书名 + 阅读进度 + 节点集合」把坐标存入本地。
- 刷新页面时若命中缓存，直接恢复坐标与取景，跳过预热步骤。
- 手动拖动节点或布局停稳后，自动把最新坐标写回缓存。
- 坐标校验失败（非有限值）时不写入、不读取，回退到正常布局。

## 3.3.18 — 2026-12-09

**版图势力分页。**

- 势力表按每页 10 行分页，页脚显示总数与页码，支持首尾页与前后翻页。
- 切换「全部 / 仅有据点」时回到第 1 页，翻页后自动对齐到表格顶部。
- 版本同步到 3.3.18。

## 3.3.17 — 2026-12-09

**图谱大图性能（二）：Barnes-Hut 斥力近似 + 交互期降级绘制。**

- 节点斥力由全对全 O(n²) 改为四叉树 Barnes-Hut 近似 O(n log n)，近场仍逐对精确计算，布局形态与原有手感保持一致。
- 颜色混合结果与标签宽度加入缓存，减少每帧的字符串分配和文字测量。
- 版本同步到 3.3.17。

## 3.3.16 — 2026-12-09

**百科分类 tab：角色 / 势力·器物·妖兽 / 境界体系 / 地点 / 设定。**

- 百科页顶部新增分类切换条，带各类条目计数，一次只显示所选分类，并保留各分类的翻页位置。
- 切换条随内容正常排布、单行显示，空间不足时横向滑动，桌面与移动端行为一致。
- 实体数据未载入时临时展示有内容的分类，载入后回到默认或用户所选的分类。
- 版本同步到 3.3.16。

## 3.3.15 — 2026-12-09

**图谱大图性能：布局预热分帧、静止不再逐帧重绘、按视口裁剪绘制。**

- 首屏不再同步跑满 900 次力导向迭代：迭代次数按实体规模收缩并分帧执行，大图不再阻塞主线程。
- 新增脏渲染调度：布局稳定且无交互动画时停止重绘；切到非图谱视图或页签在后台时完全停止。
- 绘制按视口裁剪节点、连线和关系标签，缩放平移时只处理屏幕内内容。
- 版本同步到 3.3.15。

## 3.3.14 — 2026-12-09

**素材瘦身：文件命名统一、wash 纹理改为代码生成、去掉重复的城市 stamp，压缩包体积回到 3 MiB 预算内。**

- 素材文件命名统一为 `resource_<asset id>.webp`，清单 `file` 字段、demo 引用与文档示例同步。
- 地图纸面的水渍纹理（wash）改由 canvas 程序化生成，不再依赖 `geo_l2_wash_stain_tile.webp`；清单里没有 wash 条目时自动兜底。
- 删除与大型殿宇重复的家族院落 stamp，示例世界与 demo 中该位置改用同层级的 `geo_l3_town_01`。
- 素材数量从 28 降到 26，skill 解压体积约 2.73 MiB；新增压缩前体积上限测试，超过 3 MiB 直接失败。
- 版本同步到 3.3.14。

## 3.3.13 — 2026-12-08

**跨批校验落地后按真书复测的修复：第二批起自检可用、同名换 id 不再清空 parent、`parent` 写实体 id 当场拦截。**

- 新增跨批校验（`lint_batch --all` 与 merge 门禁）：地点 id 冲突、悬空 `parent`、`parent` 写实体 id、一个地名多个 id；`--allow-lint-errors` 不能绕过。
- `lint_batch --batch` 把 `out/` 里其他批次的 id 一并当作已知实体，后续批次引用前批实体不再误报。
- merge 按名归并同名地点时，把被丢弃的新 id 的子地点 `parent` 引用重映射到保留 id，不再静默清空。
- `parent` 写 `e_` 实体 id 在单批校验即报错；势力归属写 `attrs.所属势力`。
- `realms.py` 扫描跳过「X丹 / X丸 / X散」后缀，丹药名不再被当成境界。
- 层级口径统一：`level` 是地理类型，允许跨级；`place_levels.py write` 按名称类型定级，已定型但缺 `parent` 的地点也会按所属势力驻地回挂；`audit` 不再把跨级判成结构问题。
- `catalog.py` 增加已登场地点目录（id｜名称｜层级），后续批次沿用首次 id。
- 单一场景作品可以把唯一场景记为 L1 范围根，不必虚构上位大陆。
- 版本同步到 3.3.13。

## 3.3.12 — 2026-12-08

**流程走完才给页面：缺 atlas 的提示按批次分流，`migrate` 不再拿旧快照覆盖有批次的书。**

- 缺 `atlas/` 时的提示以前一律说「这是旧格式书目录，去 migrate」，只有 `validate.py` 说的是对的。真书上这是两种错：新书照着跑会撞「data.json 不存在」；留着 `data.json` 的书会拿几天前的快照重建 atlas（实测旧快照 808 关系 / 820 证据，按当前批次应为 780 / 961），迁完照样能出图，看不出区别，`data.json` 还被删掉。现在 `na_store.missing_atlas_message()` 按状态分三档：有 `out/batch-*.json` → `merge.py`；只有 `data.json` → `migrate`；两者都没有 → 回 analyze 先分章写批次。
- `slices.py migrate` 加护栏：目录里已经有批次时默认拒绝（exit 1，指向 `merge.py`，不产出 atlas、不删 `data.json`），`--force` 才按快照覆盖；没有 `data.json` 时区分「已经是 atlas 形态」与「连 atlas 也没有」。
- `build.py` / `export.py` 新增新鲜度门禁：`atlas/` 比 `out/batch-*.json` 旧（补了批次却没重跑 merge）直接拒绝、不写任何文件，提示先 `merge.py`；确需预览半成品用新增的 `--allow-stale`。
- 文档：`SKILL.md` 的旧书迁移段、`analyze.md` 第 8 步与参数表、`export.md` 的主产物段写明这三条门禁。
- 测试：新增 `tests/test_flow_guard.py`（三档提示、migrate 护栏与 `--force`、陈旧 atlas 的 build/export 拒绝与 `--allow-stale` 放行、正常状态照常出图）；`tests/test_skill_vendor.py` 里原本断言「新书应提示 migrate」的用例改为断言提示 `merge.py`——那条断言把 bug 锁成了预期行为。
- 版本同步到 3.3.12。

### 追加：证据段落号收紧（同日，不另升版本）

**证据必须落在它说的那一段：越界和指错段落从警告升为错误。**

- `na_evidence.py`：段落号越界（该章没有第 M 段）由 warning 改为 **error**。这种坐标等于「溯源点不存在」，不是风格问题。
- 新增 `evidence_para_mismatch`：`quote` 必须在 `chN:pM` 指向的那一段里。原来只做「整章包含」判断，坐标写到别的段也照样通过——章节里能找到这句话，但点溯源会跳到无关段落，比越界更隐蔽。
- 相邻两段拼起来能命中 `quote` 的判 warning（`evidence_quote_spans_para`）：多是原文硬换行被切成两段，交给人确认段落切分。
- `quote` 整章都找不到仍保留 warning：重新分章、文本版本差异都可能造成，需要判断改坐标还是改文本。
- 依赖 `chapters/` 原文，没有原文时自动跳过（投影副本、只分发 `atlas/` 的书目录）。
- 真书实测：1393 条带段落号的证据里 1383 条段落号正确，10 条越界集中在 4 个批次（batch-10 / 36 / 53 / 54），升级后 `merge` 会拒绝这些批次，`--allow-lint-errors` 可强行合并。
- 文档：`analyze.md` 第 6 步的「证据」口径、`schema.md` 的证据说明、`batch_template.md` 的证据条目同步改写。
- 测试：`test_validate.py` 把「越界是警告」的断言改为错误，并新增「指错段落报错」「段落正确通过」「跨段提示」三例。

## 3.3.11 — 2026-12-08

**关系去重改为无向：同一件事写反了不再变成两条，后补的证据也不再被吃掉。**

- `merge_relations`：去重键从 `(s, t, type)` 改为「无序实体对 + `type`」。批次各自独立抽取（长书还会并行分派子 agent），同一关系换个语序写就会产生 `A→B` 与 `B→A` 两条；旧键带方向，两条都进 `atlas/relations.json`，于是图谱同一对节点把一条直线画两遍（线更实）、人物面板多一行同名关系、度数虚高（影响节点半径与「核心」筛选）、总览的证据覆盖率分母偏大。
- 同一处修掉反方向的失效：同向重复（后续批次补证据）过去只保留一条且**丢掉后一条的 `evidence`**，现在证据取并集并按 `coordinate + quote` 去重；`first_ch` 取最小，与「首现章取文本首次出现」一致；`weight` 仍取最大、`confidence` 仍取最差。不同 `type` 不合并（同门兼敌对仍是两条）。
- 文档：`schema.md` 写明关系是无向边、去重口径与取值优先级；`analyze.md` 第 4 步补一段「关系按无向去重，抽取时不必纠结 `s`/`t` 先后」。`schema.md` 里「多关系叠加：`weight` 最高者画线」改为实际行为——不同类型全部叠画，`weight` 只影响标签优先级与引力距离。
- 测试：`tests/test_merge.py` 新增 7 条回归（反向并一条、反向证据并集、同向证据并集、重复证据去重、`first_ch` 取最早、不同 type 不合并、`id_map` 重映射后仍去重）。
- 版本同步到 3.3.11。

## 3.3.10 — 2026-12-07

**第二轮新用户重装审查：修掉会直接卡住流程的四处，并把文档对齐真实产物。**

- `catalog.py`：写第 1 批之前调用不再退出码 1。`--before batch-01` 时 `out/` 还是空的，旧实现直接 `SystemExit`，analyze 第 3 步与 SKILL.md 最短路径的第一条命令必然失败；现在输出「（暂无已登场实体）」的空目录（`na_batches.load_batches(allow_empty=True)`，`merge.py` 仍要求非空）。
- `project.py` 投影：虚拟挂载容器（`virtual`）与祖先补链桩（`_structure_only`）的空 `desc` 不再被判错。这两者按 taxonomy 约定就不带剧情文字，旧校验让「投影 + validate 一次跑完」对用了虚拟容器、或父级晚于子级出场的书必然失败；`validate.py` 现在只对真实地点要求 `desc`。
- `--book` 误传文件：提示指向真正的那一层书目录。旧提示取 `p.parent`，传 `<书>/atlas/places.json` 时会让人去 `--book <书>/atlas`，下一步报「缺少 `<书>/atlas/atlas/manifest.json`」，越走越远。
- `slices.py`：`--json` 写在子命令前也生效。子命令各自注册的 `--json` 默认值覆盖了主 parser 的 `True`，`--book X --json read …` 会静默退回 JSONL；现在与其余脚本一致（`add_json(..., hidden=True)`）。
- `mentions.py`：未匹配伏笔的提示改为「本书稀有专名例如 …，确认对得上再写进 content」，并给排序补了名字兜底——原来同一份数据两次运行会给出不同的候选（实体名来自 set）。
- 文档：`--delivery link` 的产物从过期的 `data.js` 改为按域拆分的 `atlas-web/*.js`（`SKILL.md`、`references/export.md`、`references/map.md`、`references/web-contract.md`、`README.md`）；`SKILL.md` 的 `--json` 契约补上 `seek.py` 这个唯一例外（裸命中数组）与 `slices` 的字段。
- 界面与脚本内的提示文案：地图编辑器「不改 data.json」与导出 JSON 的 `note` 都指向 `atlas/`（`atlas/spatial.json`），`build.py` 的 docstring 同步改为 `atlas-web/*.js`。
- 测试：新增空批次取目录、虚拟容器/祖先桩投影、误传文件的提示落点、`--json` 两侧位置、`seek --json` 例外五组回归；JSON 契约的脚本清单补齐 `seek` / `slices`。
- 版本同步到 3.3.10。

## 3.3.9 — 2026-12-07

**新用户视角重装审查：安装包内的命令、帮助与地图口径对齐 `atlas/`。**

- `SKILL.md`：修 `catalog.py` 命令多余引号、契约条数、寻址例外与 `--out` 的文件例外。
- 流程文档：地图相关 `data.json` 口径改为 `atlas/spatial.json`，导出视图数改为九视图，schema 的唯一事实源改为 `atlas/`。
- CLI：`--help` 不再把新用户指回仓库根或把 `data.json` 当档案主体；缺 atlas 时的迁移提示给出 `<SKILL_DIR>`；`project.py` 的下一步命令可直接在安装目录运行。
- `tests/test_skill_vendor.py`：新增安装后 `--help` 与迁移提示回归测试。
- `WORKFLOW.md` 的新用户重装自检口径改为 `atlas/`。
- 版本同步到 3.3.9。

## 3.3.8 — 2026-12-07

**流程文档统一到 `atlas/` 与九视图口径。**

- `ask.md`：前置改为 `atlas/manifest.json`，示例出处与硬性约束改为 `atlas/`；旧 `data.json` 只作为迁移提示。
- `audit.md`：消费对象改为 `atlas/` + `anomalies.json`，回原文核对改为引用 `atlas/chapters.json` / `atlas/entities.json`。
- `export.md`：内部格式改为 `atlas/`，九个视图，导出不再产出新的 `atlas/`。
- `compare.md`：前置改为两本已拆解书各自的 `atlas/manifest.json`。
- 版本同步到 3.3.8。

## 3.3.7 — 2026-12-06

**手机端关闭详情面板后保留选中虚化。**

手机端的面板是全屏的，点 × 关闭时原先会同时清空 `selectId`，所以始终看不到桌面端“选中节点、其余节点虚化”的效果。现在手机端点 × / Esc 只收起面板，保留选中态，图谱继续虚化；切换视图或点空白仍会清空，避免选中状态串页。

### Changed

- `template/20-graph-interaction.js`：`closePanel(keepSelection)`；面板关闭按钮与 Esc 在手机端保留选中态。
- 重建 demo。
- `tests/test_mobile_graph_legend.py`：补充手机端选中保留断言。

### Tests

- Playwright 手机仿真：轻点节点 → 面板打开；点 × 后 `selectId` 保留、468/471 个无关节点保持虚化；控制台无报错。
- `pytest` 通过。

## 3.3.6 — 2026-12-06

**移动端图谱支持直接拖动节点，轻点选中更稳。**

之前触屏单指一律平移，按在节点上无法拖动；而且任何微小抖动都会把轻点判定成拖动，导致手机上很难选中节点。现在按在节点上就抓节点、空白处才平移；触屏轻点判定放宽到 12px。

### Changed

- `template/20-graph-interaction.js`：触屏与鼠标共用节点拖拽分支；新增 `pressStart` 与触屏位移阈值；轻点/拖动的判定分开。
- 重建 demo。
- `tests/test_mobile_graph_legend.py`：新增手机端拖拽与轻点回归断言。

### Tests

- Playwright 手机仿真（390×844，`has_touch`）：轻点节点打开详情；拖动节点位置随手指移动；空白处平移正常。
- `pytest` 通过。

## 3.3.5 — 2026-12-06

**刷新非总览页时，首屏骨架直接对齐当前视图。**

之前启动骨架固定显示“小说设定地图集”并高亮总览，刷新百科会先看到总览的样子，等主脚本跑完才切到百科。现在 HTML 里加了一段内联脚本，在 viewer 主脚本之前读取 `?view=` / hash，同步骨架标题、tab 高亮和骨架形态（图谱/地图/节奏用整块面板）。

### Changed

- `template/viewer.html`：新增首屏视图对齐脚本。
- 重建 demo。
- `tests/test_mobile_graph_legend.py`：补充首屏视图对齐断言。

### Tests

- 限速刷新 `?view=wiki`：首屏骨架标题为「百科」、百科 tab 高亮；加载完成后正常进入百科，控制台无报错。
- `pytest` 通过。

## 3.3.4 — 2026-12-06

**总览首屏也显示等待页。**

之前等待页只在切换到懒加载栏目时出现；首屏打开总览时，页面头部和内容区是空的，看不到“正在加载”。现在 `#viewLoading` 默认可见，作为启动骨架，页面首次渲染后自动隐藏；静态头部的标题与标签也改成「小说设定地图集 / 正在加载」。

### Changed

- `template/viewer.html`：等待页默认显示并带静态骨架；头部默认文案改为加载中。
- `template/30-views.js`：隐藏等待页时同步 `aria-busy`。
- 重建 demo。
- `tests/test_mobile_graph_legend.py`：补充启动骨架断言。

### Tests

- 桌面 1440 限速：首屏可见骨架与居中加载指示，启动完成后隐藏并正常渲染总览。
- `pytest` 通过。

## 3.3.3 — 2026-12-06

**数据没加载完时显示骨架等待页。**

切片还在下载时，不再只留一行“正在载入”，而是显示与当前栏目匹配的等待页：栏目名、地点/势力等数量、居中的加载指示（桌面端水平居中），以及左侧列表 + 右侧详情的骨架屏。手机端改为单列骨架。

### Changed

- `template/viewer.html`：新增 `#viewLoading` 等待页容器。
- `template/viewer.css`：新增 `.view-loading`、转圈与骨架屏样式；桌面端加载指示居中。
- `template/30-views.js`：根据当前栏目显示数量与骨架；切片已预取时直接合并，不闪等待页。
- 重建 demo。
- `tests/test_mobile_graph_legend.py`：新增等待页契约测试。

### Tests

- 桌面 1440 / 手机 390 限速截图：加载指示水平居中，骨架屏不溢出。
- `pytest` 通过。

## 3.3.2 — 2026-12-06

**link 形态后台预取全部数据切片，切栏目不再等网络。**

首屏视图渲染完成后，利用空闲时间按常用度逐个预取 `atlas-web/*.js`；当前视图的数据仍由 `setView` 先加载。预取只执行脚本、不重建索引，真正切过去时再合并；已预取的切片直接命中内存，不重复请求。

### Changed

- `template/00-foundation.js`：`loadSliceScript` 增加内存命中与并发去重；新增 `prefetchAllSlices`，按 `ATLAS_MANIFEST.slices` 排队，`requestIdleCallback` 调度，尊重 `saveData`。
- `template/90-search-boot.js`：首屏 `setView` 完成后启动预取。
- `tests/test_build_inline.py`：新增预取契约测试。
- 重建 demo（link 形态）。

### Tests

- Playwright：map 首屏先加载 entities/places/spatial，随后预取 relations/chapters/foreshadows/concepts；切到图谱 0 次新请求、0 页面错误。
- `pytest` 通过。

## 3.3.1 — 2026-12-06

**修窄桌面与手机端的显示挤压、越界与标签重叠。**

- **地点志阶段条**：901–1580px 改 3×2 网格，阶段名与章号不再互相压叠，末段完整落在视口内；更宽屏仍单行六列。
- **版图表格**：901–1080px 取消过宽的最小宽，压缩势力、首现与关系列宽及单元格内边距，末列「势力关系」不再被推出视口。
- **搜索框**：移动端聚焦宽度收回到 120–130px，360/320 下不再越界；占位文案缩短为「搜索人物 / 地点」，完整提示留在 `title`。
- **阅读进度**：≤340px 改两行网格，滑杆、章节号与「已分析」各归其位；阅读提示改用短文案，1024px 下不再省略。
- **二级标题**：≤380px 标题主文不拆词，副注记按需换到下一行。
- **图谱标签**：12px 标签按选中与度数排序后做屏幕空间避让，并避开关系标签；放大到 1.45 倍以上恢复全量显示。
- **疑点筛选**：≤380px 改 2×2 按钮网格，不再出现「其他线索」单独一行。

## 3.3.0 — 2026-12-06

**按可读性字号规范整体改版：PC 与移动端最小字号统一到 12px。**

- **字号层级**：大标题 32px（手机 24）、模块标题 24px（手机 20）、条目标题 18px、正文 16px、辅助 14px、脚注 12px；原先 8–13px 的小字全部退出。
- **左栏与表格**：卷目 16px；势力表、伏笔表、地点树等表格 14px；徽章与状态签 12–14px；页脚版权 12px。
- **窄列补宽**：详情抽屉 400px；境界轨迹「名字 / 轨 / 结局」改为 110/1fr/124（手机 70/1fr/96）；章节号与地点阶段标签不折行；搜索结果占位缩短为「搜索人物 / 地点 / 伏笔」。
- **画布与 SVG**：图谱节点与关系标签 12px、局部图 13px、地图控件 13–14px、张力曲线与甘特轴 12px；图谱提高节点标签显示阈值，避免 12px 下糊成一团。
- **验收**：桌面 1600 与手机 390 九视图全部复核，最小字号 ≥12px、横向溢出 0、控制台 0 报错。

## 3.2.3 — 2026-12-06

**修详情面板别名在窄屏被拆字。**

- 别名 chip 被 flex 压到比文字还窄，中文从中间折行（「韩兄弟」拆成「韩 / 兄弟」）。`.chip` 改为 `white-space: nowrap` + `flex: 0 0 auto`，只能整枚换行。
- 390px 实测 25 个别名全部单行完整显示，无组件越界；九视图无横向溢出、控制台无报错。

## 3.2.2 — 2026-12-06

**青简赭墨去装饰收尾，并修掉移动端详情抽屉与搜索计数的四处交互缺陷。**

- 视觉：内容块去底色、投影、圆角与渐变；KPI 改无边框数字带，账簿表去单元格底色，徽章改 1px 描边；卷首山水去掉纸色雾块、左缘淡出；≤900 收敛 hero 与图例。
- 修：390px 下详情抽屉被图谱工具栏和图例开关压住，标题与 × 点不到——抽屉 `z-index` 提到 9。
- 修：切视图时详情抽屉残留，手机上会整屏盖住新页面——`setView` 换视图前先 `closePanel()`。
- 修：搜索只列前 24 条却把截断值当命中总数——标题给真实总数并注明「仅列前 N 条」。
- 修：抽屉支持 Esc 关闭；疑点页把「总览」标为当前位置；阅读尺「全书」按钮改为「已分析」（实际只跳到已分析的最新章）。

## 3.2.1 — 2026-12-05

**前端首轮视觉与体验优化。**

- 修复 link 形态首屏顶栏显示「0 角色 / 0 实体」：统计改为在实体域未加载时回退到构建期 `meta.stats`；
  `_lazy_stats` 增加 `entities` 计数。
- 图谱首次进入（含 `?view=graph` 直达）在数据懒加载完成后自动 `fitView()`，避免节点挤在左上角；
  后续切换标签不再重置用户缩放。
- 标签绘制加纸色描边，节点密集时名字仍可读；图例加半透明纸底，减少连线干扰。
- 当前标签改为朱砂色 + 下划线；首页卡片增加 hover 金色细边与轻投影；百科卡片描述字号微调。
- README 徽章同步到 3.2.1 / 393 tests。

## 3.2.0 — 2026-12-05

**示意 2D 改成双尺度：主图只留 L3 根地标的楼，点开有下辖的 L3 根进入像素场局部图。**
设计稿见 `docs/map-two-scale-plan.md`，字段契约见 `references/schema-spatial.md` 的「主图双尺度」。

**主图减负。** 新增 `map_layout.atlas.stampPolicy`（默认 `landmarks`）：只给 L3 根（没有 L3
祖先的 L3）自动配楼，同一 L2 下与显式条目合计最多 `maxPerRegion` 张（默认 2，按 rank → 有下辖 →
首现章 → id 排序）；L4 院落和嵌套 L3 不再贴楼，L2 区域面也不自动配楼。没有楼的地点改用几何符号
表示类型（方=城、三角=宗门、菱=秘境、圆=岛、点=普通地点），有下辖的 L3 根带数量角标。
嵌套 L3 不再上主图，以它为端点的路线落到最近的可见祖先上。

**区域面积与素材大小分开。** 新增 `regionSizing`（默认 `stamp-count`）与 `regionRadius`：
L2 区域面是围着它可见 L3 根地标的色块，半径 `r(n) = clamp(base + step × √n, min, max)`，
不再按素材外框撑开、也不再铺满父级；没有地标的 L2 不生成区域面。国下挂州时父级面并进子级面
再外扩 `regionPadding`；手写的 L2 `polygon` 当上限与兜底。`atlas2dSurfaceMasks` 增加
`maxDistance` 与 `aspect` 选项。

**局部图抽屉。** 新增 `template/72-map-detail.js`：点有下辖的 L3 根打开抽屉，用像素场在父级
轮廓内分地盘 + 几何符号 + 名字展示它的**直接子地点**，不加载任何 stamp 素材。子地点有示意坐标
就按坐标，一个坐标都没有就均匀分区（界面说明只表达隶属），少于两个子地点退回列表。面包屑、
返回上一层、在主图中定位、局部图 PNG；嵌套 L3 可继续下钻，L4 只打开详情；`Esc` 关闭、
`Backspace` 返回，手机是底部抽屉、下滑关闭。遵守 `cutoff_ch` 与 `time_slices`。

**回退与兼容。** `stampPolicy: all` 是完整回退：主图与改动前逐像素一致（区域口径也回落到旧的
`content`）。主图节点的点击统一走一个入口，其余节点（叶子、L4）点开是地点详情，与局部图共用
同一个抽屉壳；证据方位 / 拓扑视图仍用右侧面板。

**审计。** `atlas_map.py audit` 校验 `stampPolicy` / `maxPerRegion` / `regionSizing` /
`regionRadius` / `regionPadding` / `detailView` 的取值，并提示：显式给 L4 或嵌套 L3 配图、
同一 L2 的显式 L3 根 stamp 超过 `maxPerRegion`、区域半径被截断或过大。

**测试。** 新增 `tests/test_map_two_scale.py`（`tests/_map_viewer_harness.py` 用 node 直接执行
真实的 viewer 模型代码），覆盖 stamp 决策、区域面积、局部图模型与抽屉壳契约。

**注意。** 旧档案不做任何改动也能直接用：默认策略下主图的 L4、嵌套 L3 与 L2 入口节点不再有
自动配的楼。想让它们继续留在主图，用 `atlas.stamps` 显式 `attach`，或整体设 `"stampPolicy": "all"`。

## 3.1.3 — 2026-12-05

**逐项修复一轮全量排查出的问题：拆书起点丢章、冻结副本剧透泄漏，以及 3.1.0 迁移的剩余遗漏。**

**`chunk.py` 不再被楔子 / 番外挤掉真章。** `merge_special` 原按「前一章号 +1」给无编号
标题硬补号：楔子顶掉第 1 章、章间的番外顶掉其后那一章，真章在递增过滤里被静默丢弃，
`chapters_found` 也跟着少计。现在只有落在真章空号上的无编号标题才立条，占不到空号的
正文并入相邻章节或前言，去向记在 `chunk-meta.json` 的 `absorbed_specials`、终端与 `--json` 里。

**按进度投影不再泄漏三类后文。** 冻结副本（`project.py`）曾原样带着：未回收伏笔的
`note`（契约上放的是回收期真相）、晚于进度的关系 `evidence` 原文，以及完全没裁的
`map_layout.political_regions`。viewer 端 `cutForReader` 同步：读者进度没到回收章时 `note`
不再参与搜索与面板匹配，势力面按势力 `first_ch` 裁，concept / knowledge 的首现章口径与
scripts 侧对齐。另修 `lore_by_ch` / `desc_by_ch` / `attrs_by_ch` 的裁剪：键在 JSON 里是
字符串，原判断解不出来，从未真正裁过。关系证据全在未来的情况两端有意不同（冻结副本
整条去掉以满足 evidence 非空，页面照常显示），在 `schema.md` 写明。新增
`tests/test_reader_cut_js.py`，用 node 真实执行 `cutForReader` 与 `filter_data` 对照。

**补齐 3.1.0「atlas 是唯一数据目录」的剩余遗漏。** `validate.py` 只要目录里有
`data.json` 就优先校验它，旁边留着过时的旧文件时，真正被读的 atlas 没人看；
`failures.py stats` 的低置信统计与 `realms.py check` 的 power_history 校验同样只认
`data.json`，在纯 atlas 的书上分别输出「还没有 data.json，跳过」和「无错误」。三者统一走
`AtlasStore`：validate 只读 atlas（只有 `data.json` 的旧书提示先 migrate），failures 只加载
relations / foreshadows，realms check 从 entities 切片核对战力时间线。

**`project.py` 的产物改为 atlas 形态的书目录。** 3.1.0 之后下游只认 `atlas/`，而
`project.py` 还只写 `data.json`，文档里「project 之后对副本跑 `build.py`」照做必然报缺少
manifest。现在直接写出 `atlas/` + `manifest.json`，默认不再生成 `data.json`（`--name` 改为
可选的「另存一份单文件 JSON」）。产物变成整个目录后，`--out` 指向书目录本身会用前 N 章的
投影盖掉整本档案，已加拦截。CI 的安装测试把 build 这一步也跑通。

**`seek.py` 的段落号改为「第几个非空段」。** schema 与 `validate.py` 都是这个口径，
`seek.py` 给的却是物理行号：段间有空行的章，前半章坐标指到别的段，后半章被判越界，
而 ask 流程正是拿它去写证据。

**疑点规则三处。** `rule_timeline` 把正则捕获的字符串章号交给只认数字的 `_ch`，恒为
None，自上线起从未触发过；`rule_place_conflict` 对同一对地点把 (a, b) 与 (b, a) 各报一次；
「死亡」判定是「死 / 亡 / 陨落 / 被杀 / 身亡」任一子串，「生死未卜」「逃亡海外」会被升级成
「记录已死亡」，而「被某人所杀」「斩杀」「已故」反而认不出来。死亡判定改为只认明确的
死因措辞、排除「没死 / 生死不明」的说法，拿不准留在较轻的一类。

**两处小修。** `?debug=1` 调试面板的换行写成了 `\translated`（JS 里是制表符转义）；
`audit.py web-plan` 声明了从不使用的 `--leads`，已去掉。

- 重建 demo：按修复后的模板与规则，并用当前档案重算疑点（此前 demo 的疑点数据停在
  档案更新之前）。
- 358 测试通过。

## 3.1.2 — 2026-12-04

**修 `compare.py` 在 3.1.0 后彻底跑不起来。** `AtlasStore.data` 从方法改成属性后，
`compare.py` 仍写成 `.data(book_of(book_b))`，一旦真跑就是
`TypeError: 'dict' object is not callable`；单测只覆盖了 parser，是 CI 的 skills job
先撞出来的。改为各自开一个 store 读 `data`。

- 补 `tests/test_cli_contracts.py::CompareCliTest`，直接跑 CLI 并检查
  `metrics.md` / `diff.json`，避免同类「parser 通过、main 崩」再漏掉。
- 318 测试通过。

## 3.1.1 — 2026-12-04

**修正地图管线的两个实现问题。**

- `build.py` 之前只在 `--with-anomalies` 时才计算 `_mapLevels`，普通构建会默认 M1；
  现在地图等级与疑点解耦，始终按当前数据注入。
- `atlas_map.py seed --apply` 仍在写已移除的 `data.json`，且 `data_path` 未定义；
  改为写 `atlas/`，`spatial.json` 存在时同步更新。
- 同步更新地图测试断言；317 测试通过。

## 3.1.0 — 2026-12-04

**移除 AtlasStore 的 data.json 回退，测试夹具全部迁到 atlas。**

- `AtlasStore` 遇到只有 `data.json` 的旧书不再静默读取，直接提示运行
  `slices.py migrate`；`data_file` 同样改为迁移提示。
- `output/fictional/data.json` 删除，仓库样例改为 `output/fictional/atlas/`。
- 测试夹具、pack 测试、CI 安装测试全部改用 atlas；`mentions apply`、
  `place_levels write` 写回 atlas 而不是 data.json。
- 导出层 `load()` 改为 AtlasStore；`na_book.load_data` 同步改走切片。
- 317 个测试通过，跳过 0。

## 3.0.6 — 2026-12-04

**测试与 CI 补上 atlas 形态，新增迁移命令。**

- `slices.py migrate`：把旧 `data.json` 转成 `atlas/` 并删除旧文件（`--keep-legacy`
  可保留），补 2 个测试；旧书有了明确迁移入口。
- 新增 `tests/test_lazy_domains.py`：锁定每个视图的依赖域，防止再漏
  relations/places/chapters；断言域必须是真实切片。
- CI 安装测试改为先 migrate 再断言 `data.json` 不存在，安装包在纯 atlas 形态下
  跑 validate/build/anomalies。
- 打包测试同样在删掉 data.json 后运行。
- 317 个测试通过，跳过 0。

## 3.0.5 — 2026-12-04

**测试代码审查：修永久跳过、未被发现的用例与过时断言。**

- `test_p0_p1_fixes.py` / `test_round2_fixes.py` 是模块级 `test_*` 函数，
  `unittest discover` 不会收集，等于 14 个用例长期没跑。加 `RegressionCases`
  包装后纳入 CI（失败能按 subTest 定位）。
- 两处永久 skip 改成真跑：真实素材改用 `atlas-kit/resource_l1_continent_ink.webp`；
  地点层级样例改用仓库自带的 `output/fictional` + `AtlasStore`，不再等未入库的
  `output/示例书`。
- round2 的别名/ canonical 断言按现行策略更新：共享别名默认不并簇，需要合并时
  显式写 `merge_overrides`；progress 用例补上缺失的章节文件。
- 打包测试不再只验旧 `data.json`：先转成 atlas、删掉 data.json，再跑安装包校验。
- `na_schema.load_parser` 改为按文件路径加载，避免 `merge` 这类通用名与
  `novel_atlas.merge` / 安装目录副本撞车；`slices` 纳入 schema 覆盖。
- 311 个测试通过，跳过 0。

## 3.0.4 — 2026-12-04

**逐页核对懒加载域依赖，补上漏掉的域。**

- 百科：补 `places`（地点区块原本会 0 条）。
- 地点志：补 `entities`（归属/势力名依赖实体）。
- 版图：补 `relations`（同盟/敌对边原本为空）。
- 境界：补 `relations`（主角按关系度排序会失效）。
- 伏笔：补 `chapters`（证据卡里的章节标题查不到）。
- 总览：计数改为按「已加载域」逐项回退到构建期 stats，避免某个域加载后
  其余域仍显示 0；证据卡要 entities/relations/places/foreshadows 都加载后才现算。
- `web-contract.md` 的域表同步更新；重新生成 demo，309 测试通过。

## 3.0.3 — 2026-12-04

**排查并修复其他模块的「空值捕获」陷阱。**

懒加载后，首屏只有 core.js，模块如果在脚本初始化时把 `D.*` 或派生数组存成常量，
切片加载后不会自动更新。除地图外又查出两处：

- 地点志：`geoSelected` 与 `geoExpanded` 在 places 为空时初始化，加载后默认选中为空、
  树未展开。新增 `refreshGeoState()`，在 `refreshFromFull()` 里按新树重建。
- 节奏页：`chByCh` 在 chapters 为空时建索引，加载后查不到章节。改为可刷新，
  新增 `refreshAnalysisData()`。
- 地图：`refreshMapData()` 里同时清空 `mapSubtreeCache` / `mapRootColor`，避免旧的
  空树缓存残留。

其余顶层状态（图谱节点、搜索索引、REALMS/FORESHADOWS、统计）本来就在
`rebuildIndexes()` / `resetSearchIndex()` / `refreshFromFull()` 里重建，无同类问题。
重新生成 demo；309 测试通过。

## 3.0.2 — 2026-12-04

**修复按域懒加载后示意 2D 地图不绘制。**

地图模块在脚本加载时把 `SPATIAL` / `MAP_LAYOUT` / `ATLAS` 捕获成常量，首屏
`core.js` 里这两个字段还是空的；点「地图」虽然加载了 `spatial.js`，常量仍指向旧值，
所以只剩拓扑或空白。

- 三个值改为可刷新，新增 `refreshMapData()`；`refreshFromFull()` 在切片合并后调用它，
  重建证据端点集合并清空 `mapModel`，再交给 `renderMap()`。
- 地图视图所需域补上 `entities`（势力/归属展示会用到）。
- 重新生成 demo；309 测试通过。

## 3.0.1 — 2026-12-04

**修正 link 形态构建提示，按新产物重新生成 demo。**

- `build.py` 的交付说明从「数据外链 data.js」改为「atlas-web 按域加载」，
  与阶段 5 的产品形态一致。
- 用 3.0.1 重新生成 demo：`index.html` + `atlas-web/manifest.js` + `core.js`
  + 按域切片；不再有 `data.js`。

## 3.0.0 — 2026-12-04

**Atlas 重构阶段 5：移除 data.json 构建与旧兼容产物。**

- `merge.py` 不再支持 `--emit-legacy-data`，任何情况下都不写 `data.json`；
  `output/fictional/data.json` 降级为测试夹具，不再是运行时输入。
- 前端 link 形态把核心数据从 `data.js` 改名为 `atlas-web/core.js`，构建时删除旧
  `data.js`；产物只由 `atlas-web/*.js` 组成。demo 已按新形态重建。
- `AtlasStore` 保留只读迁移桥：遇到只有 data.json 的旧书仍能读取，但不再产出该文件。
- 文档全面去掉「data.json 是必读/必产文件」的说法。
- 破坏性变更主版本升 3.0.0；309 测试通过。

## 2.9.0 — 2026-12-04

**Atlas 重构阶段 4：data.json 降级为可选兼容产物。**

- `merge.py` 默认只写 `atlas/*.json` + manifest；旧流程加 `--emit-legacy-data` 才写全量
  `data.json`，终端与 `--json` 都标明本次是否生成。
- `validate.py` 在没有 data.json 时从 atlas 加载全部域做校验；`accuracy.py` 同样兼容
  无 data.json 的书目录。
- 测试里的 merge 调用显式加 `--emit-legacy-data`；端到端验证新书目录无 data.json
  时 merge / slices check / validate 都能跑通。
- 文档改为「atlas 是权威、data.json 是可选产物」。

## 2.8.0 — 2026-12-04

**Atlas 重构阶段 3：link 形态按域加载，首屏不再下载全量数据。**

- `build.py --delivery link` 从切片生成 `atlas-web/*.js`（每域一个包装）与
  `atlas-web/manifest.js`；`data.js` 只留 meta/volumes/realms/knowledge 与
  构建期统计，置 `window.ATLAS_LAZY = true`。
- viewer 的 `setView()` 改为异步：点击标签先注入缺失域的 JS，加载完成后
  用 `rebuildIndexes()` 重建索引再渲染；搜索首次使用时加载全部域。
- 总览页计数读构建期 stats，不为显示数字加载实体/关系。
- `web-contract.md` 记录按域加载契约；demo 用 link 形态重建，
  `data.js` 从全量降到核心字段。
- 新增 link 拆分测试；309 测试通过。

## 2.7.1 — 2026-12-04

**Atlas 重构阶段 2：脚本按域声明读取。**

- `novel_atlas.store` 新增 `AtlasStore(book, needs=(...))`：按需懒加载切片，
  运行中发现缺域用 `require()` 增量加载；迁移期没有 atlas 时回退到 data.json
  并按 needs 裁剪。
- anomalies / atlas_map / audit / build / compare / map_levels / mentions /
  place_levels / project / snapshot 改为通过 `AtlasStore` 读数据，入口声明所需域；
  validate 仍以 data.json 做全量校验并检查 atlas 一致性。
- `slices.py read` 与 AtlasStore 共用读取实现；新增 2 个测试覆盖 needs 裁剪与回退。
- 端到端复核：validate 通过、build 出单文件、benchmark 与基线一致。

## 2.7.0 — 2026-12-04

**Atlas 目录化重构 · 阶段 0 与阶段 1：merge 写切片，agent 按域读取。**

按 `docs/atlas-split-plan.md` 执行：

- 阶段 0 冻结基线：保存 data.json 哈希、800 章 benchmark 与脚本域需求清单。
- 阶段 1 新增 `novel_atlas.store`（内部）与 `slices.py` CLI：
  - merge 出口原子写出 `atlas/*.json` + 带条数/校验和的 manifest；
  - `slices.py list/read/check` 按域读取，默认精简字段与 limit 20，
    agent 查人查关系不再整本读档案；
  - validate 在 atlas 存在时核对其与 data.json 的一致性。
- `data.json` 仍是权威产物，现有六个流程不变；端到端复核 benchmark 与基线一致。
- 新增 7 个测试（写入、读取、篡改检测、原子重写、CLI）。

## 2.6.25 — 2026-12-03

**清掉代码里的小说专有名词。**

AGENTS.md 要求代码不写小说专名，但脚本 docstring、CLI 示例、注释和测试夹具里还留着具体书名、人名、地名、宗门名。

- 所有 `--book output/凡人修仙传` 示例改成 `output/example-book`；书名/人名/宗门/国家/海域/秘境等示例统一换成「示例书 / 主角 / 旧宗门 / 某国 / 某海域 / 某秘境」。
- `place_levels.py` 的 L1 线索词表删掉具体地名（只留「大陆 / 之地 / 大界」这类通名）。这是唯一的行为改动：不再靠某一本书的地名判 L1。
- 测试夹具里的专名改成「甲宗 / 甲山 / 甲国 / 大陆A / 某海域」，id 一并改（`p_tiannan` → `p_dalu` 等），断言不依赖具体名字。
- 扫描确认 `scripts/`、`template/`、`tests/`、`skills/novel-atlas/` 下已无这批专名；境界词表里的「炼气 / 筑基 / 结丹」属类型通用词，保留。

## 2.6.24 — 2026-12-03

**境界扫描排除「引气入体」这类动作短语。**

新用户样例里写「他引气入体」，`realms.py write` 把「引气」排成了独立境界（练气 → 引气 → 筑基）。`引气` 在词表里是境界词，但「引气入体 / 入丹田」是动作，不该占一级。

- 扫描时对「引气」加负向断言：后面接「入体 / 入气 / 入脉 / 入丹田」不计；「引气期 / 引气三层」仍照常计数。
- `tests/test_realms_auto.py` 加 2 例：动作短语不计数、境界写法仍计数。
- `references/analyze.md` 补这条口径，并把「10 个批次 9 个为空」标成个案而不是预期。
- `docs/launch.md` 加过期横幅：标题/正文里的 500 章、384 实体、79 个坑是历史数字，发布前必须现算替换；`WORKFLOW.md` 标明是 2.6.1→2.6.2 的历史执行记录，不是现行流程。

## 2.6.23 — 2026-12-03

**以新用户视角重装后审文档：修旧命令、失效链接与易变数字。**

- 英文 README 的快速开始还在用已删除的 `chunk.py <文件> --out <目录>` 旧 CLI，改成
  `--book` / `--src`；数据契约链接从 `references/schema.md` 修到
  `skills/novel-atlas/references/schema.md`。
- 中英文 README、`docs/功能文档.md` 里的实体/关系/伏笔/地点条数、测试数、页面体积
  都是会变的数字，按仓库约定改成「以 demo/CI/build 输出为准」，只留稳定事实。
- `analyze.md` 的 stages 口径自相矛盾（一处说 write 留空、一处说按原文填），改成
  「write 输出为空，人工核对时只在原文写出分层时填」；`build.py --name` 参数列表
  补一句「只用于另存副本，发布入口固定 index.html」。
- `SKILL.md` 的 `--json` 脚本清单漏了 `seek`，从 11 个补成 12 个。
- `eval/gold/README.md` 还写着「抽样段 level_status 一律 provisional」，更新为
  94 条 text 直证 / 15 条 structure 不计分。

装包重跑：`atlas_map.py info` 正常列出 28 个 web 资产；用安装包脚本对现有档案跑
`validate`（通过）与 `build`（单文件 4.1 MB）均正常。

## 2.6.22 — 2026-12-03

**gold 的 81 条 provisional 地点层级全部复核：66 条有原文依据，15 条只有结构依据。**

201–800 章抽样段的 `level_status` 原先一律 `provisional`、不进评分。这轮逐条过了一遍：

- 66 条找到同章包含或类型直证，转 `verified`，写入 `level_evidence`（`level_basis=text`）。
- 15 条只有地名类型与上下文依据、没有同章直证，标 `level_basis=structure`。`accuracy.py`
  对它们单独计数，**不进评分分母**——结构定级与候选同源，评出来接近 100% 没有意义。
- 复核改掉 4 处事实错误：某阁的父级应是所属宗门而非山脉、某宗坊市的父级是所在国、
  某海按 taxonomy 应为 L1（海洋总览）、某州的父级是上级皇朝。
- `accuracy.py` 的地点层级输出新增「结构定级」计数（终端与 `--json`）。

复核后 `audit_gold.py` 仍为退出码 0。800 章地点层级（仅 text 依据）：level 64/79
(81.0%)、branch 76/79 (96.2%)、parent 56/70 (80.0%)、三项全对 48/70 (68.6%)。
数字比之前的 100% 低，是因为分母从 28 条同类样本扩到 79 条，且新增了抽样段地点。

**同日补记**：把 data 侧漏采补进批次——15 个实体、19 个地点，带首现章与原文依据；
实体召回 88.0%→92.6%、地点召回 82.6%→100%、地点精确 222/222。再按 gold 改正
10 条关系类型（同一对的多条边合并成一条），类型不符 10→0、关系召回 91.6%→94.4%。
`validate.py` 通过（44 警告），`audit_gold.py` 退出码 0。剩余 5 条关系两端在全书
没有同章共现，属 cross-chapter 关系，保留为 audit 提示。

**同日补记 2**：补 gold 自身的三处缺口——178 条关系全部有 `first_ch`（48 条按两端
同章共现、2 条单独核对；其中一条原判「韩立—马空天 conflict」无原文依据，改为
「墨大夫—马空天 kinship」）；64 条伏笔全部有回收状态（27 条有 `payoff_ch`，4 条按
key 落点改正；37 条标 `open` + 未回收说明）；10 条缺父级地点补 5 条，另 5 条写明
无明确包含关系。补齐后关系召回 93.8%、回收章一致 9/21。

## 2.6.21 — 2026-12-03

**gold 对照 demo 产物与原文修一轮：首现章、泛化别名、同一物重复。**

`audit_gold.py` 之前报 1 条 absent、1 条 collide、32 条 `first_ch` 硬错误。逐条回原文核对后：

- 15 条 `first_ch` 提前：多数是 201–800 章分段抽样时按「详写章」而不是首现章标注（如某角色第 375 章已自报姓名，标到了 437）。有 7 条与 demo 产物独立给出同一个更早章，另外 8 条在原文中能直接看到名字/专属别名。
- `叶桦城` 补别名「叶桦」：原文只写「一座叫做叶桦的大城」，名字本身从未出现。
- `魂石` 并入 `阴冥兽晶`：原文与 demo 都表明「魂石」是上古修士对阴冥兽晶的称呼，同一物两个名字，原先被标成两条互相 collide。
- 2 条伏笔的 `plant_ch` 按原文改正（一条从 428 改到 429，一条从 798 改到 800）。
- 清掉 14 个过泛别名（「老祖」「王兄」「金兄」「掌门师兄」「器灵」「黑袍女子」这类），它们会命中别的角色，既造成假首现，也会把无关条目并进来。
- `audit_gold.py` 新增 `name_source=descriptive`：原文只有泛称、且同名可能指别人的条目（如「某掌门」「内殿」）跳过字符串首现检查，由 `first_ch_note` 写明依据，不再制造假错误。

复核后 `audit_gold.py` 退出码 0（余 36 条首现提示、5 条关系共现提示，均为别名/泛称导致，不影响判定）。800 章基线：首现一致 78.3%（原 76.7%）、平均偏差 12.2 章（原 14.3）、伏笔召回 71.9%（原 70.3%）、过并 2（原 3）。实体少 1 条是 `魂石` 合并所致。

## 2.6.20 — 2026-12-03

**势力名改为代码居中，并自动避开地点名。**

2.6.19 里天道盟的手工 `label_at` 是为了躲开“溪国”临时钉的，视觉上偏右。现在移除手工锚点：势力名默认取多边形中心；中心压住区域名/地点名时，代码只沿同一条中轴线上下找最近空位，横向保持居中，且位置在模型构建时一次算定，不随缩放跳位。

### Changed

- `template/50-map-model.js`：新增 `politicalLabelAnchor`，势力面标签优先居中，冲突时按固定步长上下让位；手工 `label_at` 仍优先。
- 演示数据把溪国、闵州节点下移 4 格，让天道盟能留在势力块顶部居中，同时保留“溪国”“闵州”两个名字。
- `skills/novel-atlas/references/map.md`：补充势力名锚点规则。
- `tests/test_map_region_label.py`：新增势力名居中/让位护栏。

### Tests

- 浏览器验证：天道盟水平居中于势力块，溪国、闵州均可见且不压字；缩放后位置不变。
- `pytest` 通过。

## 2.6.19 — 2026-12-03

**地图审计新增“势力漏图”检查。**

天道盟此前没有 `political_regions`：溪国的 `attrs` 已明确写着归属天道盟，地图上却完全看不到这个联盟。根因是势力面靠手工编写，缺少「地点归属线索 → 势力面覆盖」的核对。

### Changed

- `scripts/atlas_map.py`：`audit` 扫描 L1/L2 地点的 `attrs`（所属/归属/阵营/势力/领地/控制/占据/占领/治下），点名了 org 却没有任何 `political_regions` 覆盖该地点时，输出漏图 warning。
- `skills/novel-atlas/references/map.md`：补充势力面回扫规则与审计说明。
- `tests/test_atlas_map.py`：新增势力漏图审计用例。

### Tests

- `pytest`：通过；演示数据审计会提示越国（鬼灵门）、天星城（星宫）、双峰岛（妙音门）三处尚未上图。

## 2.6.18 — 2026-12-03

**地名与区域名只保留一个固定锚点，不再“跑来跑去”。**

地点名此前在下方被占用时会跳到上方，区域名还会在面心/上沿/下沿/左右之间逐帧换位；缩放或周围标签变化时看起来像文字在跑。现在每类标签只算一个位置：地点名固定在建筑/标记底边中轴线下方，区域名固定在面的视觉中心（有 `label_at` 则用 `label_at`）。固定位被占时隐藏，不换位置。

### Changed

- `template/68-map-scene.js`：删除区域名的多候选位与 `atlasPlaceL1Label` 偏移试位；地点名只保留底边下方一个候选。
- 固定锚点的区域名只与同层区域名、势力名做一次冲突检查；L1 背景大字不再挤掉下层区域名。
- `skills/novel-atlas/references/map.md`：更新标签摆放规则。
- `tests/test_map_region_label.py`：护栏改为校验单一固定锚点，禁止多候选位回归。

### Tests

- 浏览器验证：100% 与 133% 缩放下“越国”等区域名位置不变，随底图同步平移缩放。
- `pytest`：301 passed, 1 skipped, 430 subtests passed；`atlas_map.py audit` 0 警告。

## 2.6.17 — 2026-12-03

**区域名与势力名回到各自范围的中心。**

“天南”之前用固定 `label_at [40,58]`，落在陆地的右下角；七玄门/黄枫谷/九国盟手动写的标签点也不都在色块中心。现在区域名锚点回到陆地视觉中心，势力名由多边形平均点自动计算。

### Changed

- `r_tiannan.label_at` 改为 `[30,42]`，让“天南”居中于主陆地。
- `political_regions` 移除手写 `label_at`，由 `politicalCenter(polygon)` 自动取中心。
- 保留上一版的地名居中与文字避让规则。

### Tests

- 浏览器验证：天南居中于陆地，七玄门/黄枫谷/九国盟位于各自色块中心，文字无重叠，页面自身无 JS 错误。
- `atlas_map.py audit` 0 警告，`pytest` 通过。

## 2.6.16 — 2026-12-03

**地名词统一水平居中，文字之间不再互相遮挡。**

地图上的地点名此前会向左右两侧偏移（带侧向引线），看起来不整齐，也容易和邻点文字挤在一起。现在统一居中到地点/建筑中轴线，只保留“下方 → 上方”两个候选；两个位置都被占时隐藏该地名，而不是向侧面挤。势力名文字框也加入避让障碍，地点/区域标签不会再压住七玄门/黄枫谷/九国盟。

### Changed

- `template/68-map-scene.js`：删除左右侧标签候选与 L4 侧向锚点；节点标签只保留居中下方/上方候选；势力名文字框加入 `obstacles`，参与统一避让。
- 重建 demo。

### Tests

- 浏览器验证：所有地名水平居中，默认缩放下无文字重叠，三个势力名完整可见，控制台无 JS 错误。
- `atlas_map.py audit` 与 `validate.py` 通过。

## 2.6.15 — 2026-12-03

**新增 `atlas_map.py seed`：首次从 `places` 给地图层补节点。**

`map_layout.nodes` 一直是纯手工数据，地点树里有、图上没有的国家/岛屿只能逐个补。seed 把这件事变成一步：只补缺失节点，不覆盖手工坐标。

### Added

- `atlas_map.py seed --book <书目录> [--levels 2] [--layer <id>] [--apply]`：按 `places` + `map_layer` / L1 祖先确定层，围绕父级节点或层区域多边形内的自由网格铺点；避开已有节点，固定种子稳定复现。
- 默认只预览；`--apply` 写入 `spatial.json` 与 `data.json`。只补 L2，`--levels 2,3` 可补更深层。
- `references/map.md` 补「2.7 从 places 补节点」。
- 当前书已 seed 出缺失的 13 个乱星海岛屿/海域与闵州、昌州，重建 demo。

### Fixed

- seed 的点在多边形判定原来遍历边的方式有误，导致所有候选都被判在区域外；改为标准的相邻边遍历。

### Tests

- `tests/test_atlas_map.py`：seed 只补缺、不覆盖已有节点、按 `--layer` 过滤。
- 浏览器验证：乱星海新增节点与天南闵州/昌州正常显示，标签与势力块无严重碰撞，控制台无 JS 错误。

## 2.6.14 — 2026-12-03

**地图补齐天南国家节点：地点树里有、`map_layout.nodes` 里没有的国家不上图。**

地点层级树是地图的归属来源，但 2D 图只画 `map_layout.nodes` 里显式列出的地点。溪国、虞国、丰原国、北凉国、东裕国、慕兰草原、黄土荒地一直在树里，却没有节点，所以地图上看不到。

### Changed

- `map_layout.nodes` 补上七个天南国家/地区节点，`layer=p_tiannan`；九国盟节点不再重复出字，由势力块标签承担。
- 九国盟势力面多边形扩到覆盖虞国/丰原国/北凉国节点。
- 批次与 `spatial.json` 同步，重建 demo。

### Tests

- 浏览器验证：七个标签全部显示在天南陆地内，与九国盟/越国标签无严重碰撞，势力块正常，控制台无 JS 错误。
- `atlas_map.py audit` 0 警告。

## 2.6.13 — 2026-12-03

**天南层不再给单点邻国生成 L2 水洗色块。**

把五个邻国收进天南层后，自动区域生成器把每个只有 1 个节点的国家也当成 L2 行政区，画成一堆互斥色块；放大后叠在陆地上就是一团团圆斑和白洞。

### Changed

- `template/50-map-model.js`：L2 容器只有 ≥2 个节点核时才生成子区域水洗；单点邻国/单点州只保留节点和标签，不再画色块。
- 重建 demo。

### Tests

- 浏览器在默认缩放和 213% 放大下检查：陆地是单一连片形状，无堆叠圆斑/白色孔洞；天南、越国、天罗国、车骑国、金鼓原标签可读；控制台无 JS 错误。
- `atlas_map.py audit` 与 `validate.py` 通过。

## 2.6.12 — 2026-12-03

**地图大陆层改回天南：邻国建筑收进陆地。**

越国层只覆盖越国本土，元武国、天罗国、车骑国、风都国的节点和建筑落在陆地区域外的纸面上。地图实际覆盖的是天南整块大陆，层根应该是 `天南`，不是 `越国`。

### Changed

- `map_layout.regions`：`r_yueguo` 改为 `r_tiannan`，名称「天南」，`layer` 指向 `p_tiannan`；陆地多边形外扩到能包住邻国节点与建筑。
- `map_layout.nodes`：越国及五个邻国节点统一 `layer=p_tiannan`；元武国、天罗国、车骑国、风都国坐标向陆地内收。
- `political_regions` 的挂靠层同步为 `p_tiannan`；`terrain.ridges/rivers` 的区域引用同步改为 `r_tiannan`。
- `p_tiannan`、`p_luanxinghai` 补 `map_layer: true`；查看器的拓扑层列表允许 virtual 层根，层选择器保持天南 / 乱星海 / 虚天殿三层。
- `references/map.md` / `schema-spatial.md`：主大陆层可以直接用 L1（天南）；只有只画一国时才给 L2 的越国标 `map_layer`。

### Tests

- `atlas_map.py audit` 0 警告，`validate.py` 通过。
- 浏览器验证：天南层 M2，邻国节点与建筑都在陆地区域内，势力面与开关正常，控制台无 JS 错误。

## 2.6.11 — 2026-12-03

**地图支持势力面：势力叠在地理层上，不改 `places` 层级。**

势力需要在地图上被看见，但不适合当 `places` 节点。`map_layout.political_regions` 增加一层政治面：势力挂在地理层上，用色块、边界和标签表达范围；`places.parent` 仍然是纯地理树。

### Added

- `map_layout.political_regions`：`org` + `layer/layers` + `places` + 可选 `polygon`；没有手写边界时用所属地点的节点坐标算凸包。
- 地图工具栏「势力范围」开关；切到某个地理层时只画挂在该层的势力面；点击色块打开势力面板。
- `org.attrs.领地`：写一段可读的领地文本，用于势力面板展示；几何范围以 `political_regions` 为准。
- `atlas_map.py audit` 校验 `political_regions` 的 `org` / `places` / `layer` / `polygon` / `label_at` / `opacity` 引用。
- 示例：七玄门、黄枫谷、九国盟三个势力面。
- `references/map.md` 补「2.6 势力面」，`schema-spatial.md` 补字段与「势力面是叠加层」说明。

### Tests

- `tests/test_atlas_map.py`：合法势力面不报警；org/place/layer/polygon 引用错误能报出来。
- 浏览器验证：三个色块显示、开关隐藏/恢复、切乱星海层隐藏、切回越国层恢复，控制台无 JS 错误。

## 2.6.10 — 2026-12-03

**地图层级审计：层根补 `map_layer`，邻国并回主大陆层。**

地图页此前有 8 个层：越国、乱星海、虚天殿之外，元武国、车骑国、天罗国、风都国、九国盟各自成层，都是单节点、无区域。`map_levels` 因此把「越国」的方向/距离证据算到上级天南，越国层一直停在 M1；区域名还写成「越国大陆」「虚天殿（秘境 · 随机降落）」。

### Changed

- `atlas_map.py audit` 新增三类提示：区域名与 `layer` 地点不一致、L2+ 层根未标 `map_layer`、只有 1 个节点且没有区域的层。
- `references/map.md` 新增「4.1 地图层级审计（agent 主导）」：层数、层根 `map_layer`、区域名、单点层与邻国上下文的判断口径。
- 数据：越国 / 乱星海 / 虚天殿标 `map_layer`；元武国、车骑国、天罗国、风都国、九国盟的 `map_layout` 节点归入越国层；区域名改回「越国」「虚天殿」；批次与 `spatial.json` 同步。

### Tests

- `tests/test_atlas_map.py`：干净的三层无警告；区域名不一致、L2 层根缺 `map_layer`、单点层都能被审计提示。
- `atlas_map.py audit`、`validate.py` 通过；浏览器验证层选择器为越国 M2 / 乱星海 M1 / 虚天殿 M1，越国层能显示邻国节点。

## 2.6.9 — 2026-12-03

**地点层级审计交给 agent：脚本只摊证据，判断回原文。**

2.6.8 的层级整理是一次性人工审计。把方法固化成流程，但不让脚本替 agent 做地理判断：`place_levels.py audit` 只导出根节点、结构问题和简介里提到的地点，由 agent 回原文确认后再改批次。

### Added

- `place_levels.py audit`：导出根节点、结构问题（断链 / 缺层级 / 跳级 / 倒挂 / 分支不一致 / L4 结构当根）和简介线索；`--report` 落 markdown，`--json` 给程序读。只读，不判定父级、不写回。
- `references/analyze.md` 新增第 7 步「地点层级审计（agent 主导）」，构建与疑点顺延；`SKILL.md` 最短路径与模式说明同步。
- `references/place-taxonomy.md` 补审计口径：简介里的「X 内 / 位于 X」可能是父级，「附近 / 交界 / 通往」是邻居或连接。

### Data

- 按简介线索复核：皇宫大内挂到皇城、六奇峰挂到落云宗、白凤峰挂到六奇峰；批次与 `spatial.json` 同步，重建 demo。

### Tests

- `tests/test_place_levels.py`：包含语气进「较可能线索」、邻接语气只进参考、`audit` 不把简介线索当失败。

## 2.6.8 — 2026-12-03

**地点层级审计：散落的根节点收进真实地域，结构不再兜底成 L1。**

地点志此前有大量条目没有地理父级，被 `place_levels.py` 统一兜底成 L1：国家、岛屿、坊市、石室都和大洲并列。这一轮按原文方位重新挂接，并按 `place-taxonomy.md` 校正层级与分支。

### Changed

- `scripts/place_levels.py`：L4 结构的名称（宗门、洞府、殿阁、石室、屋舍等）没有父级时不再兜底 L1，留空要求人工补；`check` 对已有 level 的 L1 结构同样报错。
- 数据：国家/地区挂到 `天南`，岛屿与秘境挂到 `乱星海`，阴冥之地的村落与暴风山挂到 `阴冥之地`；元武国、溪国、虚天殿等子树按父级重新分级；删除重复的「彩霞山脉」与「奇渊」节点，九国盟保留为 `天南` 下的联盟地域。
- 修正镜州、元武国、太岳山脉的首现章，消除父级晚于子级的倒挂。
- `references/place-taxonomy.md` / `schema.md` / `analyze.md`：补「结构不能当根」与 `place_levels.py check` 的报错口径。
- 批次与 `spatial.json` 同步更新，重建 demo。

### Tests

- `tests/test_place_levels.py`：L4 根节点不兜底、已有 L1 结构被 `check` 拦截。
- 浏览器验证地点志 8 个 L1 根、石屋/黑崖石室挂接正确、地图分层与切换正常；`validate.py` 通过。

## 2.6.7 — 2026-12-03

**地点缺父级时按势力驻地回挂，不再把宗门内的建筑兜底成 L1。**

`石屋` 的批次只写了 `attrs.所属 = 七玄门`、`parent` 留空，`place_levels.py` 按「无父级→L1」处理，于是一间建在神手谷里的石屋和天南、人界并列在地点志根节点。势力可以同时是组织与地点：组织在 `entities`，驻地/地盘在 `places`，子地点应挂驻地。

### Changed

- `scripts/place_levels.py`：地点缺 `parent` 时，若 `attrs` 的所属势力在 `entities` 里有 `驻地` / `山门` / `所在地`，且对应地点存在，就把该地点写成 `parent`，`level` 取父级 +1；已有 `parent` 不覆盖。
- 名称类型补 `屋` / `房` / `庐` / `舍`，宗门内建筑按 L4 识别。
- `scripts/batch_template.md` 与 `references/place-taxonomy.md` / `schema.md` / `analyze.md`：明确 `parent` 只写地点 id，势力可以同时是组织与驻地节点。
- 数据：`石屋` 挂到 `神手谷`（原文写的是墨大夫在神手谷山壁凿的石室），L4；批次与 `data.json` 同步。

### Tests

- `tests/test_place_levels.py`：驻地回挂、无驻地不硬挂、已有 `parent` 不被覆盖、`write` 落盘。
- 重建 demo，浏览器验证石屋显示为神手谷下的 L4 子节点，父级路径完整；`validate.py` 通过。

## 2.6.6 — 2026-12-03

**全站视图改为「静态模板壳 + JS 按数据填充」，不再在 JS 里拼整页 HTML 字符串。**

### Changed

- `template/viewer.html`：新增静态 `<template>` 库，覆盖首页、百科、地点志、地图、版图、节奏、境界、伏笔、疑点、搜索、图例与各类卡片/分页器骨架。
- `template/*.js`：各视图改为 `cloneTpl` / `tplEl` 克隆模板，再通过 `textContent`、属性与 `style` 填充数据；分页器、图标、徽标等重复片段统一走模板。
- 张力曲线与地图画布等动态 SVG/canvas 仍按数据绘制，其余 DOM 不再使用 `innerHTML` 拼接。
- 同步更新 `skills/novel-atlas/` 分发包。

### Tests

- 构建 fictional 样例，浏览器逐视图验证渲染、面板、搜索、筛选、分页与地图模式切换；`pytest` 除既有别名并簇用例外全部通过。

## 2.6.5 — 2026-12-03

**境界视图的角色轨迹与战斗记录改为分页展示。**

长篇全量分析后，境界视图会把所有角色的战力时间线和全部战斗记录一次性铺开，页面过长、翻找困难。

### Changed

- `template/80-analysis.js`：`renderRealms` 为「各角色境界轨迹」与「战斗记录」各加一组分页器，标题显示当前页与总页数；翻页后回到对应标题，切换阅读进度时页码自动收敛到有效范围。
- `docs/功能文档.md`：境界视图说明补充分页。

### Tests

- 构建 fictional 样例与全量书目，浏览器验证两处分页与翻页定位。

## 2.6.4 — 2026-12-03

**同批次共现的两条记录不再因别名并簇；外貌/姓氏描述类别名不进索引。**

排查「百科与境界界面各显示一套境界」时，又发现几类相同的误并：父亲与女儿共用「文道友」、堂姐妹共用「蒙面女子」、两名女修共用「冷艳女子」。这些别名都是外貌或姓氏描述，不是专称；并成一条后 `attrs` 被对方覆盖，境界随之错位。

### Changed

- `scripts/na_names.py`：`_APPEARANCE` 补入冷艳、妖艳、艳丽、娇媚、妩媚、美艳、绝美、秀美、清秀、清丽、俏丽、貌美、蒙面、干瘦、枯瘦、银发、灰发等修饰；新增 `GENERIC_DESCRIPTOR_RE`（文姓青年、云姓老者、宋姓女子、慕姓冷艳女子、陈氏女修）；补入本侯、本座、老夫、贫道、侍妾、道侣等自称与身份代词。
- `scripts/na_merge_entities.py`：别名并簇新增「同批次共现」守卫——同一批次里同时出现的两个 id 是两个人，别名不能把他们连起来；`merge_overrides.json` 的 merge 白名单仍可强制合并，并记录 `summary.cooccurrence_blocks`。
- 姓氏+称谓（文道友、柳师妹）不一律当泛称：同一个人改名前后常靠它衔接，这类歧义交给共现守卫判断。
- `references/schema.md` / `references/analyze.md` / `WORKFLOW.md` 同步别名口径与排查步骤。

### Tests

- 同一批次共现的两条记录共用别名不并簇，跨批次仍可并；冷艳女子、蒙面女子、文姓青年等判为泛称，姓氏+称谓仍是可用别名。

## 2.6.3 — 2026-12-03

**泛称称呼不再参与并簇；同一实体并存两套修为值会明确报告。**

有个角色的档案同时留着两个人：正文写的是元婴中期顶峰，境界界面却按并进来的另一个角色画成元婴后期（仅神识可用）。原因是两条记录共用了叙述者的泛称「老怪物」，别名归并把它们并成一条——和上一版「大长老」是同一类，只是词表没收进去。

### Changed

- `scripts/na_names.py`：`GENERIC_ALIAS_EXTRA` 补入泛称称呼（老怪物、老家伙、老东西、老鬼、老怪、小家伙、小丫头、小娃、小子、此子、此女、此人）。
- `scripts/na_merge_entities.py`：并簇阶段收集成员各自的 `attrs.修为`，同一簇出现两个不同值就记 `realm_conflicts`（`merge_log` 顶层与 `summary`），终端提示「可能是跨批次进阶，也可能是误并」。
- `references/schema.md` / `references/analyze.md`：泛称示例补「老怪物」，排查步骤指向 `realm_conflicts`。
- `WORKFLOW.md`：机制表与失败模式补这条校验。

### Tests

- 共用「老怪物」的两个角色保持两条；并簇后两种修为值进 `realm_conflicts`，同名进阶不误报。

## 2.6.2 — 2026-12-03

**职务/称谓别名不再参与并簇；`split` 没拆开时会明确报错。**

两个角色共用「大长老」这类职务别名时，别名归并会把他们的档案并成一条，所属、境界、关系随之张冠李戴（某宗长老显示成另一人的后期境界）。这是抽取侧写错别名 + 归并侧照单全收的叠加，只靠事后改数据不解决。

### Changed

- `scripts/na_names.py`：`GENERIC_ALIAS_EXTRA` 补入组织职务与泛称称谓（大长老、太上长老、掌门、门主、宗主、族长、护法、师兄/师姐/师叔、道友等），这类别名不进别名索引，不触发并簇。
- `scripts/lint_batch.py`：新增 `entity_alias_generic` 警告——实体别名属于职务/泛称时，批次校验当场提示改成原文专称，不必等到 merge。
- `scripts/na_merge_entities.py`：`merge_log` 新增 `summary.split_ineffective` 与 `split_failures`；`merge_overrides.json` 的 `split` 没把两条拆开时，终端说明原因（同名只能改名/限定；共享别名要先删一侧）。
- `skills/novel-atlas/references/schema.md`：`aliases` 明确只装专称；`references/analyze.md` 补「两个角色被并成一条」的排查步骤。

### Tests

- `tests/test_merge.py`：职务/泛称为真、姓氏+称谓为假；共用职务别名的两个角色保持两条；同名 `split` 被报为 `same_name`，生效的 `split` 不报。
- `tests/test_lint_evidence.py`：职务别名报 `entity_alias_generic`，专称别名不报。

## 2.6.1 — 2026-12-03

**境界轨迹补上「仅有当前境界」的角色。**

境界视图只画有 `power_history` 的角色，而百科与图谱读的是 `attrs.修为`——两者的数据源不同，于是大量角色在百科里有境界、到境界界面却消失。

### Changed

- `template/80-analysis.js`：`renderRealms` 对没有 `power_history` 的角色，用 `attrs.修为` 解析出境界与小阶，生成「首现章 → 当前章」的推定段；解析不出境界的（如「凡人」）仍跳过。
- `template/viewer.css`：推定段半透明 + 虚线边框，右侧标「· 推定」，与逐章考据的轨迹区分。

## 2.6.0 — 2026-12-03

**gold 扩到 800 章：章节标题全量、后 600 章分段抽样。**

评测此前只覆盖前 200 章，800 章数据里 200 章之后的正确性没有金标准（落云宗、元婴等都在后期）。这次把 gold 扩到全书 800 章。

### Added

- `eval/gold/凡人修仙传-1-800.json`：替换 `-1-200`。章节标题 1–800 全部取自原文（与原文零差异）；前 200 章保持逐条人工标注。
- `eval/gold/segments/*.json`：201–800 分 6 段（每 100 章）从原文抽样标注的骨干实体 / 地点 / 关系 / 伏笔，合并进主文件。抽样段 `level_status=provisional`，不进地点层级分母。
- 标注过程禁止读取候选产物，避免「拿结果当标准」自证。

### Changed

- `eval/gold/README.md`：说明分段抽样口径与「不等同于逐章穷举」。
- `eval/score.py`：用法示例改为 `<书名>-1-800.json`。

### 基线

全量评分首次跑通：800 章标题全对；前 200 章仍满分；后期实体召回、地点召回、关系召回、伏笔回收有了真实基线，和早期满分项分开呈现。

## 2.5.10 — 2026-12-03

**元婴分层恢复：评测不再把「按全书补全」判成臆造。**

2.5.5 为了让 gold 的 `stages_undetermined` 不记臆造，把 `realms.json` 里元婴的初 / 中 / 后期清空了——这是拿数据迁就评分。原文 382 章有「元婴中期」、434 章有「元婴初期」，800 章数据本就该有分层。

### Changed

- `accuracy.py`：gold 标 `stages_undetermined` 时只跳过评分，不再把候选的 stages 记成臆造；候选按全书补全有原文依据，只是超出 gold 窗口。
- `realms.json`（数据侧）恢复元婴 `stages: ["初期", "中期", "后期"]`，与结丹一致。
- `eval/gold/README.md` 同步口径。

### Data

元婴分层恢复后，韩立 639 / 708 章的元婴初期节点落在合法 stages 内；`validate.py` 通过，评分不变。

## 2.5.9 — 2026-12-03

**境界轨迹不再被 realms.json 截断：批次里的后期突破节点保留下来。**

韩立在 800 章数据里 `attrs.修为` 是元婴初期，`power_history` 却停在结丹初期（398 章）——`realms.json` 生成时只分析了 500 章，`apply_power_history` 又用它的时间线**整体替换**批次节点，529 之后的结丹中期/后期与 639/708 的元婴节点全被覆盖，境界轨迹视图画不到元婴。

### Changed

- `na_merge_realms.py`：`realms.json` 的时间线改为与批次节点**按 (ch, realm) 合并**，人工核过的节点优先，批次里更晚的节点保留。
- `validate.py`：新增「`attrs.修为` 与 `power_history` 末节点不一致」警告；境界别名（炼气 / 练气）参与匹配。
- 测试：后期节点保留、修为与轨迹末节点不一致告警。

### Data

`realms.json` 的练气补 `aliases: ["炼气"]`；重跑后韩立的轨迹补上结丹中后期与元婴初期（639 / 708），与 `attrs.修为` 一致。

## 2.5.8 — 2026-12-03

**实体 group 跟随最新章节：不再被早期高频阵营锁死。**

800 章数据里韩立的 `attrs.所属` 已是落云宗，`group` 仍是七玄门——merge 用「出现次数最多的 group」投票，早期批次的七玄门票数压过后期落云宗；页面分组按 `group`，最新归属就显示不出来。同时韩立—落云宗的关系是 `social` 而不是 `service`。

### Changed

- `na_merge_entities.py`：`group` 取主记录在构建阶段累计到的最后一个非空值（跳过「其他」），没有时才退回频次最高；别名实体的 group 不参与，避免被「韩家老祖」这类条目带偏。
- `validate.py`：新增阵营自洽检查——`group` 与 `attrs.所属` 指向不同组织时警告；「门派 / 宗门」视为历史师承，不参与比较。
- 测试：group 跟随最后批次、阵营不一致告警与「门派」豁免。

### Data

韩立—落云宗关系由 `social` 改为 `service`；重跑后 `group`、`attrs.所属`、关系三处一致。

## 2.5.7 — 2026-12-03

**首现章与伏笔回收逐条回原文核对。**

### Changed

- `accuracy.py` 的伏笔匹配改为「埋设章最近优先」：±1 章内有多条候选时先取距离 0 的那条。之前按候选顺序取第一条，邻近的无关伏笔会抢走匹配——本轮两条回收（铁奴、血禁试炼）就是被差 1 章的旧条目顶掉的。
- gold 修正两处首现：陈氏大公子按第 99 章的别名「韩铁铸」记为 99（原 199 只按正名）；吴风按第 144 章「吴师兄」记为 144（原 149）。赌约（`g_f09`）在第 200 章内没有结果，`payoff_ch` 改回 `null`。
- `eval/gold/README.md` 记录这两处口径：`first_ch` 取「名字或别名第一次出现」，不是正名首现。

### Fixed

- `place_hierarchy` 的「三项全对」只统计 gold 能判定 `parent` 的条目。之前把 parent 未判定的条目也算进去，`all_ok` 会超过分母（`all_rate` 出现过 >100%），终端又用 `compared` 当分母把问题盖住；现在分母统一为 `parent_compared`，终端在无可判定时显示「无可判定」。

### Data

- 13 个实体按原文首现修正：七派宗门记总述点名章、灵药记名单章，不记登场/采集章；吴管事按正名改为吴风并补别名。
- 补「铁奴是无魂尸人」伏笔与「血禁试炼」的回收证据。

## 2.5.6 — 2026-12-03

**地点精确率与未解端点：把评测误扣与覆盖边界分开。**

### Fixed

- `accuracy.py`：`candidate_errors` 里的标注错误只对**仍存在**的候选条目扣分。修掉或删掉错误条目后不再重复惩罚——之前删了条目反而「候选变少 + 错误照扣」，越修越低。
- `accuracy.py`：关系报告新增 `unresolved_entities`（实体名 + 边数），终端列出前几条，用来区分「gold 没覆盖」与「候选写法对不上 gold 正名/别名」。`eval/score.py` 的摘要同步带 `unresolved`。

### Data

- 聚宝堂（七玄门堂口）从地点改为 org；删除「黄枫谷山门」（与 org 重复、非原文地名），其子地点改挂太岳山脉；「碧水潭」按原文改为「深水潭」；百药园按 gold 定为 L4；地图节点同步移除已删地点。
- gold 的百药园 `parent` 从「黄枫谷」（org，不在 places 列表）改为地理上正确的「太岳山脉」，与「黄枫谷山门不是地名」的判定一致；`eval/gold/README.md` 补「未解端点是什么」，说明它是 gold 覆盖边界而不是抽取错误。

## 2.5.5 — 2026-12-03

**把评分暴露的口径缺口补进规则：地点父级、关系端点、境界与分层。**

gold 评分暴露的问题多数不是「抽取不够多」，而是规则没覆盖：gold 留空的父级被当成错、virtual 容器被当成推断、跨批关系端点被 lint 拦下、总述点名的境界被人工删掉。这次逐条修正，并按同一口径重跑 800 章数据。

### Changed

- `accuracy.py`：gold 的 `parent` 留空（原文无线索）时 parent 项不判定、不进分母；候选挂 `virtual` 容器不算推断；`stages` 改为子集判定——gold 的写法能在候选里找齐就算全对，候选按全书补全分层不算错。
- `lint_batch.py`：关系端点允许引用目录里已有实体（`known_ids`），与 `batch_template.md` 的「本批 entities 或目录里的 id」一致；新增名称层级冲突警告（山 / 谷 / 坊市判成 L4 会提示复核）。
- `na_merge_pipeline.py`：合并前的 lint 复查传入全部批次 id 全集。
- `validate.py`：父级没有 `first_ch`（无原文首现）时给警告；virtual 容器豁免。
- `batch_template.md`：补关系类型判定表（8 类 + 反例）与伏笔触发清单（承诺 / 约定 / 赌约 / 交易 / 异象 / 威胁）。
- `references/analyze.md`：境界按总述点名全部登记，`stages` 只在原文写出分层时填。
- `eval/gold/README.md`：写明 parent 未判定与 stages 子集口径。

### Data

按新口径重跑：补齐漏采伏笔与回收证据、gold 覆盖地点的层级、重复关系的类型；境界体系按第 127 章总述收齐，元婴不硬填分层；铁奴并回张铁。`validate.py` 通过，页面重建。

## 2.5.4 — 2026-12-03

**评分不再只留在终端：每次重跑数据后落一份可 diff 的记录。**

`accuracy.py` 以前只把分数打到 stdout，重跑一次数据，上一次的分数就没了；改规则前后想对比，只能翻终端历史。这次补上「记录」这一环，且全部放在仓库侧，skill 包不加任何东西。

### Added

- `eval/score.py`：把 `eval/gold/*.json` 的 `book` 字段与 `output/{书名}/data.json` 自动配对，复用 `accuracy.evaluate()` 的同一套口径，写 `eval/runs/{书名}-{章数}.json`（完整报告 + 候选 sha256）与 `eval/runs/latest.json`（全部书摘要）。支持 `--book` / `--gold` / `--data` / `--limit` / `--out` / `--json`。
- `tests/test_score.py`：配对、落盘、缺候选的退出码，以及 `--limit` 决定记录文件名。

### Changed

- `accuracy.py` 抽出 `evaluate()`，CLI 与评分记录共用一份计算，避免终端与落盘各算一套。
- `README.md` / `WORKFLOW.md` / `eval/gold/README.md` 写明「重跑数据后跑 `python eval/score.py`」与记录位置。

skill 包运行时内容未变（`accuracy.py` 仍在 `NEVER_VENDOR`，`eval/` 不参与同步），版本同步只为发布记录一致。

## 2.5.3 — 2026-12-03

**gold set 补上地点层级与境界分层：把「agent 能不能推断出来」纳入评分。**

此前 gold 只标地点的名字/首现、境界的名字/order，导致最容易出错的跨章推断完全没被评到。按「推断结果也要有金标准」补上；境界名单按用户选定的**总述点名即收**。

### Added / Changed

- `eval/gold/凡人修仙传-1-200.json`：28 个地点补 `level` / `branch` / `parent`，其中 12 条有原文同章线索并复核（`level_status=verified`），16 条只有结构推导的标 `provisional` **不参与评分**——从候选抄一遍再拿它打分，100% 是假的。境界从 4 条扩到 9 条（第 127 章总述：下境界五层 + 中境界三层 + 渡劫），补 `stages` 与 `stages_evidence`；前 200 章没有分层写法的标 `stages_undetermined`，不推断上限。
- `scripts/accuracy.py` 新增 `place_hierarchy`：level / branch / parent 三项命中率与三项全对率，候选 `parent` 按 id 还原成名字再比；gold 标不可判定但候选硬填的记**臆造**，provisional 不进分母。`realms.stages` 新增全对 / 部分命中 / 臆造。终端与 `--json` 都输出。
- `tests/test_accuracy.py` 增加 2 例：地点层级匹配与臆造、provisional 不评分；境界名单与 stages。
- `eval/gold/README.md` 更新字段、口径、已知边界与新基线。

### 新基线（`data.json --limit 200`）

地点层级 12/12（待复核 16）；境界召回 **4/9 (44.4%)**——候选只收了 4 境，而总述点名 9 境；分层全对 1/3、臆造 1。其余指标不变：标题 100%、实体召回 96.0%、地点召回 100%、关系 61.4%、伏笔 70.6%、证据 100%。

skill 包运行时内容未变，版本同步只为发布记录一致。

**同日补记**：16 条 `provisional` 已逐条回原文复核完毕，全部转 `verified` 并写入
`level_evidence`（单章直证或两级证据链）。复核纠正了 5 处候选层级：黄枫谷坊市是
坊市应按 L3（候选 L4）、父级为太岳山脉而非黄枫谷山门；巫钧山是山体 L3、岳麓殿
才是 L4 洞府；越国/血色禁地的候选父级「天南」「人界」在前 200 章没出现，gold 留空。
`accuracy.py` 同时支持 `parent_aliases`，避免「黄枫谷 / 黄枫谷山门」这类命名差异
被算成推断错。新基线：level 26/28 (92.9%)、branch 28/28、parent 22/28 (78.6%)、
三项全对 22/28、臆造 0、待复核 0。

**同日补记 2**：把漏采补进批次。新增 `绿液`（ch14）、`暖阳宝玉`（ch62）两个实体，
以及 17 条漏关系（各带 `{coordinate, quote}` 证据）；补之前先拆开 7 组错并实体：
王绝楚/王陆、沈重山/贾天龙、陈师妹/慕沛灵、多宝女/南宫婉、霓裳仙子/银月、
李师祖/李化元、燕歌/燕雨。重跑 merge → place_levels → mentions → validate
（通过）后，过并 2→0，关系召回 61.4%→91.2%、成对 70.2%→100%，实体召回
96.0%→98.4%。顺带把批次里 860 条纯坐标证据补成带引文的 `{coordinate, quote}`，
565 处 `plant_quote`/`payoff_quote` 统一成 `*_evidence`，证据总数 387→405，幻觉 0。
输出目录按仓库约定不入库，改动留在 `output/凡人修仙传/`。

## 2.5.2 — 2026-12-02

**流程说明只留一份；`SKILL.md` 只留命令骨架。**

`SKILL.md` 的「最短路径」和 `references/analyze.md` 的「执行流程」各写了一遍步骤，已经漂移两次：一次是 `SKILL.md` 漏了 `anomalies.py`，一次是脚本数从 12 改成 11 时两边没同步。根因不是写得不用心，是同一件事有两个副本。这次把说明收到 analyze，SKILL 只负责「命令长什么样」。

### Changed

- `SKILL.md` 最短路径压成 9 条命令 + 5 段阶段注释，删除 5 段与 analyze 重复的注意事项（书身份只传一次、`--status` 默认「完结」、merge 预检、`chunk.py` 的 300 字阈值、地点层级），改为一句「完整流程见 `references/analyze.md`」。命令一条没少——少一条就跑不出页面，省掉的只是解释。
- `analyze.md` 补上 `--status` 默认「完结」：原先只在 SKILL 里写过，收敛时不能丢。
- `SKILL.md` 新增一句：`scripts/na_*.py` 是内部模块，由入口脚本 import，不要直接调用（包里 20 多个 `na_*` 和用户脚本平铺在一起，容易误点）。
- 清掉 `references/` 里 4 处版本考古：`analyze.md` 的 1.2.9 / 1.8.1 / 1.5.0，`map.md` 的 `atlas.html` 旧名说明。行为描述保留，历史版本号删掉。

## 2.5.1 — 2026-12-02

**按新用户视角重装一遍，修掉文档里几处会让人走错路的地方。**

从 zip 重新解压、在空目录里照着 `SKILL.md` 走，暴露的问题都在「照做会错」上，不是笔误。

### Fixed

- **`SKILL.md` 最短路径缺 `anomalies.py`**：`references/analyze.md` 第 8 步有，`SKILL.md` 没有。只照 SKILL 跑完，`anomalies.json` 不存在，页面疑点视图是空的。补成独立一步，并写明 `build.py` 要加 `--with-anomalies` 才会注入（默认不注入）。
- **`SKILL.md` 指向包里不存在的文件**：「准确率评测」原来夹在运行注意事项中间，还给出了 `scripts/accuracy.py`、`eval/gold/README.md` 两个安装包里没有的路径。移到文末「包里没有什么」，只留仓库地址，并说清包里能自证的是哪些检查。
- **`analyze.md` 的续跑说明对不上事实**：原文说「续跑先看 `progress.json`」，但只有 `merge.py` 会写它，而抽取阶段（最需要续跑的时候）还没合并过，文件根本不存在。改成看 `out/batch-*.json` 实际有哪些批次，`lint_batch.py --all` 一次复查。
- **「找不到书目录」的提示漏掉刚分完章的书**：`na_book.py` 只把「含 `data.json` 的目录」当同级书，新手在第一步打错字时，提示里恰好没有他刚建的那本。判据放宽到「有 `chapters/` 也算」。
- 删掉 `SKILL.md` 里三处版本考古（1.2.5 / 1.3.0 / 1.4.0），行为说明保留，历史版本号对刚装的人没有意义。

## 2.5.0 — 2026-12-02

**`accuracy.py` 不再随包分发：装 skill 是为了生产，评测归仓库。**

它随包发一直说不通：`--gold` 是必填，而 gold 不进包（带原文标题与引文、只对一本书有效）。用户装完就敲，只会撞上「找不到 gold set」；而它自己的文档还写着证据幻觉率「不依赖 gold，任何书都能跑」——唯一对所有用户成立的检查，被一个必填参数挡在门外。

两条路：把 `--gold` 改成可选、只跑证据核对（那它跟「评测准确率」已经是两件事），或者移出包。选了后者：skill 的重点是生产，需要评分的用户直接下整个仓库。

### Changed

- `skills/novel-atlas/scripts/accuracy.py` 移除。`sync_skills.py` 的 `NEVER_VENDOR` 加入 `accuracy.py`，`na_schema.EXTRA_SCRIPTS` 去掉它——对外工具从 12 个变 11 个。
- `SKILL.md` 删掉最短路径第 7 步和「改 prompt / 改规则之后先跑 gold set」整段，改为说明评测在仓库侧（`scripts/accuracy.py` + `eval/gold/`），包里保证的是不需要 gold 的环节：`validate.py` 结构校验、证据坐标可回原文、`failures.jsonl` 失败台账。
- 仓库 `README.md` 标明 `accuracy.py` 是仓库侧开发工具，不随包分发。

生产链路的命令、参数、产物均无变化。

## 2.4.1 — 2026-12-02

**gold set 补外部核对，并给 gold 自己加了审计；结果发现标注本身把两个门主并成了一个人。**

2.4.0 建的 gold 只对照了原文，没查外部资料。名字是否在正文出现、章节标题是否逐字一致，这些能查；「王陆和王绝楚是不是同一人」「燕歌爱慕墨玉珠还是反过来」只能靠外部资料判，当时没做。这次补上，并新增 `eval/audit_gold.py` 做机械核验。

### Added

- 新增 `eval/audit_gold.py`：逐条算名字/别名/`surface` 在正文的最早出现章并与 `first_ch` 比对；检查别名共用、别名早于首现、关系两端有无同章共现、伏笔 `keys` 是否真在 `plant_ch`。按 `high` / `medium` / `low` 分级，有 `high` 时退出码 1，可直接进 CI。
- gold 增加可选字段 `surface`（正名不字面出现时的原文写法，如「陈氏家族的大公子」）、`first_ch_note`（物体先于命名出场等首现依据）、`note`（一句话事实简介，供 atlas 使用）。
- `tests/test_accuracy.py` 增 1 例：候选照抄 `surface` 写法时要算命中，不能判漏采。

### Fixed

- **gold 过并**：`王陆` 与 `王绝楚` 被当成同一人（王绝楚还被写成王陆的别名）。原文第 6 章王陆是正门主、数年前重伤；第 82 章贾天龙叫破「七玄门门主王绝楚」。已拆成两个实体，收厉飞雨为徒的是王绝楚。
- **gold 关系方向/类型**：`墨玉珠 —romance→ 燕歌` 改为 `燕歌 → 墨玉珠`；`韩立 —service→ 孙二狗` 改为 `孙二狗 → 韩立`；删除语义相反且与师徒重复的 `墨大夫 —service→ 张铁`；`陆师兄 —romance→ 陈师妹` 改为 `conflict`；`金光上人 —social→ 秦叶岭叶家` 改为 `conflict`；`王陆 —social→ 韩立`（两人从未见面）改为 `王绝楚 → 韩立`。
- **gold 首现章**：补 `秦叶岭叶家`（第 92 章金光上人冒名时已出现）、`越国七派`（第 134 章「七大门派」）、`王绝楚`；修正 `越国七派` 首现 177→134。
- **gold 伏笔**：`g_f03` 埋在第 8 章，keys 却写「夺舍/元神」（第 56 章才出现），改为「狂热/亲传弟子」。
- **gold 正名**：`松纹` 正名为 `青纹`（第 130 章自称松纹、第 132 章起作青纹），补 `林老者` 的 surface「林师弟」。
- `accuracy.py` 的实体索引纳入 `surface`，候选照抄原文写法时不再误判漏采。

### Changed

- gold 126 实体 / 57 关系（原 124 / 57），每个实体与地点补了一句事实简介；`eval/build_gold_atlas.py` 关系证据改为「两端同段 → 从 first_ch 往后扫到同章 → 单端」，不再因为首现章附近没有同段而丢边。
- `eval/gold/atlas/` 重新生成，百科页不再是「gold 标注条目，首现第 N 章」占位。
- 基线因 gold 变严而下降（实体召回 96.0%、关系 61.4%），这是尺子变准，不是产物变差。

## 2.4.0 — 2026-12-02

**有了 gold set 才谈得上「提高了准确率」；顺手用它查出章节标题被模型改写。**

此前判断改动好坏只能靠读几段产物，「感觉更准了」无法证伪，也挡不住回归。这次给《凡人修仙传》前 200 章做了一份人工标注（章节标题、实体、地点、关系、伏笔、境界），并配上跑分脚本；第一次跑就查出 9 章标题与原文不符、两处过并、两处漏采。

### Added

- 新增 `scripts/accuracy.py`：对 gold set 打分，输出章节标题一致率、实体/地点/关系/伏笔/境界召回、实体精确率（扣 `candidate_errors` 里的标注错误、过并、欠并）、首现章完全一致率与 ±2 章率、证据有效率（`quote` 能否落到 `chN:pM` 的真实段落）与 gold 自检（标注的首现章是否晚于原文最早出现）。`--json` 全套结构化结果，`--verbose` 打印全部条目，`--limit` 限定窗口。
- 新增 `eval/gold/凡人修仙传-1-200.json` 与 `eval/gold/README.md`：标注口径、字段、扩到别的书的步骤，以及这份 gold 已暴露的问题清单。标注的章节标题从原文「第X卷 … 第Y章 标题」行独立解析，不取自 `data.json`。
- `tests/test_accuracy.py` 4 例：标题不一致与缺章的判定、精确率只扣已裁定错误、证据「引文对不上」与「只有坐标」分开计、缺 gold 的友好报错；`tests/test_merge.py` 2 例：标题以 chunk-meta 为准、meta 无标题时不清空。

### Fixed

- `merge_chapters` 的 `title` 改用 `chunk-meta.json`：标题是原文事实，chunk-meta 从源文件逐字切出，模型转写会偶尔改写（实测第 91–99 章被改）。此前只覆盖 `words` / `volume`，标题直接采信模型，导致 200 章里 9 章标题与原文不符。
- `accuracy.py` 的证据统计区分 `no_quote`（只给坐标）与 `no_chapter`（章节缺失）。全部证据都缺 `quote` 时 `rate` 给 `null`，终端显示「无可核验证据」，不再显示成 `0.0%` 让人误判为幻觉率 100%。

### Changed

- `na_schema.EXTRA_SCRIPTS` 加入 `accuracy`；`SKILL.md` 的 `--json` 脚本清单从 11 个增到 12 个，并补一节「改 prompt / 改规则之后先跑 gold set」。

## 2.3.0 — 2026-12-02

**校验失败落盘成样本，而不是改完就丢；断言可以标置信度，低置信自动进复核队列。**

以前 lint 报错 → 人改 → 样本消失，同一类错误换个批次又发现一次，规则只能靠回忆写。这次让每次失败留一条带错误码的记录，并把「错在哪」变成可统计的数字；同时给关系与伏笔加可选 `confidence`，让「机器不拒但不太确定」的断言能被筛出来。

### Added

- 新增 `out/failures.jsonl`（`lint_batch.py` 失败时自动追加）：每次失败一行，含批次、内容 `sha`、`runs`（该批次累计失败次数）、`attempt`（**同一份内容**被拒了几次）与逐条 `{code, level, message, chapter}`。`--no-log` 关闭。`merge` 的门禁不写台账，只有显式跑 lint 才写，避免同一次失败记两遍。台账一次运行只读一遍、之后在内存累加，避免 `--all` 时逐条重读变成 O(n²)。
- 新增 `failures.py`：`stats`（按错误码给「记录数 / 不同问题数」，标出同一内容重复被拒的批次，并列出 `data.json` 里的低置信与未标注断言）、`list`（按码/批次过滤）、`export`（按码分组的 markdown 清单）。只读，不参与门禁。
- `relations` / `foreshadows` 新增可选 `confidence`（`high` / `medium` / `low`，缺省按 `medium`）。**不参与任何校验判定**，只用于分流人工复核；写错枚举才是 error。合并同一断言时取**最差**一档，避免低置信记录被高置信那条吃掉。
- `tests/test_failures.py` 16 例：台账写入条件、同内容重试与改后重试的区分、`--no-log`、`--all` 只记失败批次、warning 不记、统计/导出/JSON、confidence 枚举与最差聚合。

### Changed

- `lint_batch.py` / `na_evidence.py` 的每条规则带稳定 ascii 错误码（如 `evidence_coord_format`、`place_parent_missing`）。`validate.py` 的 `Report` 接受可选 `code` 但忽略，**终端与 `--json` 输出逐字不变**（已用基准输出 `cmp` 核对）。
- `batch_template.md`、`references/schema.md`、`SKILL.md`、`references/analyze.md` 补 `confidence` 与失败台账说明；`na_schema` / parser 反射 / JSON 契约测试的入口清单加入 `failures`。

## 2.2.0 — 2026-12-02

**写批次前先拿权威目录：实体 id 与未回收伏笔不再靠每个子 agent 自己记。**

`batch_template.md` 一直留着 `{{CATALOG}}` / `{{OPEN_FORESHADOWS}}`，但只有 `{{REALMS}}` 被自动化。长书每批 10 章、并行抽批时各批独立，同名实体各起 id、伏笔漏填回收是主要误差源（1.3.2 曾因此出现 20 处别名冲突）。这次让目录从已写批次自动生成。

### Added

- 新增 `catalog.py`：从 `out/batch-*.json` 做 dry-run merge，复用 `merge_entities` / `merge_foreshadows` 的规范结果，结合 `realms.json` 与 `merge_overrides.json`，输出可填进模板三处占位符的紧凑块；带 `catalog-hash` 供确认快照。
- `--before batch-NN` 只读指定批次之前的批次；`--out` 写文件；`--json` 给 `counts` / `catalog` / `notes`。长书并行时先串行写第 1 批，再冻结目录分派其余批次。
- `tests/test_catalog.py`、`tests/test_parser_reflection.py`、`tests/test_json_contract.py` 同步覆盖新入口。

### Changed

- `batch_template.md`、`SKILL.md` 最短路径、`references/analyze.md` 第 3 步：写每批前先取目录，后续批次必须复用其中的 id。

## 2.1.0 — 2026-12-02

**证据校验前移到批次阶段：写完一批就知道坐标和 quote 能不能落到原文，不用等合并后的 validate。**

1.8.5 / 1.9.0 把证据从「有坐标」升级到「坐标 + 原文片段」，但规则只住在 `validate.py`，错误要等全部批次合并后才暴露。这次把规则抽成共享实现，让 `lint_batch.py` 复用，并用实测确认 `validate.py` 的终端与 `--json` 输出逐字不变。

### Changed

- 新增 `novel_atlas.evidence`（`scripts/na_evidence.py`）：`EvidenceChecker` 承载坐标写法、章号范围、段落越界、quote 形状/长度/换行与原文命中校验。`validate.py` 改为调用它，规则名与文案保持原样。
- `lint_batch.py` 复用同一实现：批次里的关系/伏笔证据有 error 会当场报出，merge 的 lint 门禁自动继承（不改 merge 代码）。
- `lint_batch.py` 新增 `--all`，一次复查书目录下所有 `batch-*.json`，`--json` 给逐批汇总与全部错误。
- `SKILL.md` 最短路径与 `references/analyze.md` 第 3 步同步说明。

### Added

- `tests/test_lint_evidence.py`：坏坐标、空 quote、quote 找不到、`--all` 汇总与 JSON 契约。
- 逐字节对比护栏：改造前后 `validate.py` 的正常输出、错误输出与 `--json` 输出完全一致。

## 2.0.0 — 2026-12-02

**删除读者站，只保留单页地图集；产品名从「网文世界档案」改为「小说设定地图集」。**

`build_reader.py` 与 `build.py` 共用同一套模板，读者站只是在构建期把数据按 `cutoff` 裁一遍。实际使用时《凡人修仙传》只分析了 800 / 2443 章，`cutoff=800` 恰好等于已分析上限，裁切完全空转——两份 `data.js` 内容几乎一致，读者站甚至因为多带 `_reader` / 疑点元信息而更大。页面本身就能拖动进度条，读者站没有提供额外能力；要真正只发布前 N 章，用 `project.py --cutoff N` 出冻结副本即可。

### Removed（破坏性）

- 删除 `build_reader.py`、`na_reader_publish.py`、`na_pkg_reader.py`。
- `export.py` 去掉 `--format reader`；`project.py` 去掉 `--reader`、`--delivery`。
- 删除 `demo/reader/`；`<book>/reader/` 不再产出，`reader-manifest.json` 与 `publishable` 门禁一并移除。
- 删除读者站专用的 `tests/test_reader.py` 中 `annotate` 用例；其余投影用例迁到 `tests/test_projection.py`。

### Changed

- `novel_atlas.reader.*` 命名空间拆掉：`cutoff`、`anomaly_rules`、`map_levels`、`versions` 提升为顶层模块（`na_cutoff.py`、`na_anomaly_rules.py`、`na_map_levels.py`、`na_versions.py`）；`anomalies.py --cutoff` 的过滤改用 `anomaly_known()`。
- `project.py` 默认产物目录 `<book>/reader-N` → `<book>/project-N`。
- 页面 `<title>`、首页 kicker 与 skill 文档标题改为「小说设定地图集」；skill `display_name` 保持「网文世界档案」，产物名与 skill 名分开。
- CI：读者站构建冒烟改为 `project.py` 投影冒烟；`na_schema.py` 的工具清单去掉 `build_reader`。

### Tests

**220 tests OK（1 skip）**；`sync_skills.py --check` 无漂移。

## 1.9.0 — 2026-12-02

**关系与伏笔的证据从「只有坐标」升级为「坐标 + 原文」。**

1.8.5 只能保证坐标落得到原文，读者点开证据看到的仍是一串 `ch12:p8`：能跳转，但看不出这句话到底证明了什么。审校时还要自己回原章找，等于没给证据。这次把 `quote` 提升为契约的一部分，并让 `validate.py` 在有原文时逐字核对。

### Changed（破坏性：不兼容 1.8.x 数据）

- `relations[].evidence` 元素从坐标字符串改为对象 `{coordinate, quote}`；数组不能为空。
- 伏笔 `plant_quote` / `payoff_quote` 改名 `plant_evidence` / `payoff_evidence`，值为 `{coordinate, quote}` 或 `null`。
- `quote` 逐字摘录同一段原文：≤120 字、不含换行、不接受空串。
- 空间关系的 `evidence` 仍是 `{ch, quote}`，见 `references/schema-spatial.md`。

### Added

- `validate.py`：证据形状/未知字段/坐标写法/`quote` 空与长度 → error；段落号越界、`quote` 在原文找不到、伏笔证据章与 `plant_ch` / `payoff_ch` 不一致 → warning。
- 读者站伏笔卡片显示埋设段与回收段原文；证据覆盖率的坐标识别兼容对象形态。
- 读者站投影在回收章被裁掉时同步清空 `payoff_evidence`。

### Migration

- `output/fictional` 已迁移为 `{coordinate, quote}`，`quote` 取自对应章节摘要；补了 6 条被证据引用、但摘要缺失的章节，避免空证据。两本真实书仍是旧结构，校验会失败，属预期。

### Tests

**221 tests OK（1 skip）**，新增 6 条证据用例（纯坐标字符串、空数组、空 quote、超长/换行、原文命中、伏笔 `null` 允许），并把原有 5 条改用对象证据。

## 1.8.5 — 2026-12-02

**证据坐标从「有就行」改成「能落到原文」。**

之前 `validate.py` 对 `relations[].evidence` 与伏笔 `plant_quote` / `payoff_quote` 零校验：实测一本 800 章的书里有 54 条写成 `ch420:23`（缺 `p`），13 条段落号指向不存在的段落，照样通过；空间关系的 `evidence.quote` 也没和原文比对。校验通过只能说明结构自洽，说明不了证据可用。

### Added

- `validate.py` 新增「证据」校验：坐标只认 `chN` / `chN:pM`，章号必须在 `1..chapters`；书目录有 `chapters/` 时核对段落号是否落在该章非空段数内，并把空间关系的 `evidence.quote` 与该章原文逐字比对（去空白后包含），不一致给 warning。
- `validate.py` 新增 `--first-ch`：用 `chapters/` 反查地点实际首现章，与 `first_ch` 不一致的进「首现」警告（实测一本 800 章的书翻出 43 条候选，1 秒跑完）。

### Changed

- `schema.md` / `schema-spatial.md` / `analyze.md` 补充坐标写法、`pM` 口径（第 M 个非空段落，与 `seek.py` 一致）与校验行为；拆书第 6 步增加 `--first-ch`。

### Tests

**215 tests OK（1 skip）**，新增 5 条证据校验用例（写法、段落越界、伏笔章号、quote 命中、`--first-ch`）。

## 1.8.4 — 2026-12-02

**把空间与地图的字段契约从数据契约里拆出来，拆书只读它用得上的部分。**

`schema.md` 一份 57.8 KB，其中 `spatial_relations` / `map_layout` 占 25 KB，而这一节自己标着「可选」；拆书流程整份读进来，多数书用不到的地图字段要花掉约 7.5k tokens。同时 `analyze.md` 的地图段与校验段把 `map_layout` 的 `mode` / `canvas` / `shape` / 坐标规则讲了两遍，和 `schema.md`、`map.md` 三处维护同一件事。

### Changed

- 新增 `references/schema-spatial.md`：承接 `spatial_relations`、`map_layout`、`spatial.json`、validate 地图/空间规则与禁忌；`schema.md` 只留一节指针，章节索引与校验规则同步改指向。
- `references/analyze.md` 的地图段与校验段改为指向新文件，删掉重复的 `map_layout` 字段规则。
- `references/map.md`、`SKILL.md` 的入口指针同步；`validate.py` 的 docstring 补上新契约文件。
- 拆书流程的文档成本从约 30k tokens 降到约 23k：`schema.md` 17.3k → 9.8k，`analyze.md` 7.2k → 6.9k。

### Tests

**210 tests OK（1 skip）**，文档拆分不改脚本行为。

## 1.8.3 — 2026-12-01

**补上第二轮新用户审查发现的边界：没有境界体系的书执行 `realms check` 不再甩 traceback。**

1.8.2 冷装实跑六条流程时，`realms.py write` 对都市 / 悬疑 / 短篇会明确提示「不生成 realms.json，直接往下走」，但 `references/schema.md` 又教了 `check realms.json`；原来直接 `Path.read_text()`，文件不存在就抛原始 `FileNotFoundError`，`--json` 模式还给不出 JSON 外壳。与 1.8.2 修掉的 `mentions.py` 是同一类问题。

### Fixed

- `realms.py check` 先判体系文件是否存在：不存在时给友好提示（说明可能没有境界体系、先跑 `write`、没命中境界词则不需要 check），退出码 1；`--json` 走 `emit_json` 的 `needs_attention` 外壳，带 `errors[]`。
- 相对路径在书目录和当前目录都不存在时，也指向书目录，提示里的路径可直接拿去用。

### Tests

- `tests/test_realms_auto.py` 新增 2 例：缺体系文件时终端提示友好且无 `Traceback`、`--json` 外壳完整。

**210 tests OK（1 skip）**，较 1.8.2 增 2 例。

## 1.8.2 — 2026-12-01

**新用户视角重装审查的修复：安装后看到的技能名说清楚了，缺档案不再甩堆栈，地点结构错误在批次阶段就拦住。**

从发布包冷装到空工作目录、用 3 章样书跑通六条流程后，发现的问题都集中在「用户看不懂 / 校验太晚」，不改数据结构与命令接口。

### Fixed

- **README 安装说明与宿主显示不一致**：`SKILL.md` 的 `name: webnovel-world-atlas` 是平台资产名（首次上传即固定，改成目录名会导致上传被拒），目录名 `novel-atlas` 只是命令路径与 `/plugin install` 的插件名。原来写「列表里出现 `novel-atlas` 即成功」，现在明确两种名字的分工。
- **README 境界口径停在 1.8.1 之前**：「人工确认 → merge 注入」改成「抽取前 `realms.py write` 扫描并自动定序 → 人工核对 → merge 注入」。
- **`mentions.py` 缺 `data.json` 时抛原始 `FileNotFoundError`**：这是唯一直读 `data.json` 的入口，其余脚本都走 `novel_atlas.book.data_file` 的友好提示。现在统一走 `load_data()`，输出「先跑 merge.py」。
- **`place_levels.py check` 漏判字段齐全但结构非法的地点**：`level=2, parent=null` 时原来报「待补 0」并退出 0，紧接着 `validate.py` 规则9 却拒绝整个 `data.json`。现在 check / write 都识别这种地点、退出码 1，终端与 `--json`（`invalid_parent`）和 `--report` 都给出明细。
- **`lint_batch.py` 同样只查 level/branch 是否缺失**：现在把「L2+ 没有 parent」打成 error，写完批次当场就能发现，不用等到 merge 后的 validate。

### Added

- `tests/test_skill_vendor.py` 新增两条护栏：frontmatter 名必须是平台资产名且 README 说清两种名字；SKILL.md / plugin / marketplace / CHANGELOG 版本号必须一致。
- `tests/test_skill_vendor.py` 新增 `mentions.py` 缺档案的友好提示测试；`tests/test_place_levels.py` 新增 check 误报与 lint error 各一条。

**208 tests OK（1 skip）**，较 1.8.1 增 5 例。

## 1.8.1 — 2026-12-01

**境界体系改成抽取前一次建好，省掉"手写 realms.json + 第二次 merge"；短章被丢弃时明确指出是哪几章。**

这一版动的是流程本身，不是参数：`analyze` 的步骤数从 11 条命令降到 10 条，且唯一必须手写的数据文件（`realms.json`）不再必须手写。

### Changed

- **`realms.py write` 直接写出可用的 `realms.json`**，不再是"扫描报告，需人再转一手"。`order` 按 `REALM_WORDS` 的**表内次序**（炼气 → 筑基 → 结丹 → 元婴…）排，不按首现章——多数书的境界词第 1 章就全出现了（"传说中化神期的老怪"），按首现排会把化神排成 `order:1`，正是 schema 里记过的那个坑。
- **流程改为 `chunk → realms write → 分批抽取 → merge（一次）`**。原来要"先合并看有哪些境界词 → 手写 `realms.json` → 再合并一次"，根因是扫描排在抽取之后；`realms.py` 的扫描本来就只读 `chapters/`，chunk 之后就能跑。提前定体系还有个额外好处：每批的 `power_history.realm` 从一开始就用同一套 id，不会各批各自编号。
- `realms.json` 已存在时 **不覆盖**（人工改过的不能被扫描结果盖掉），要按本次扫描重建加 `--force`。
- 同义写法合并：`炼气`/`练气`、`结丹`/`金丹` 同时出现时只留权重高的一条，否则会凭空多出一级。
- `stages` / `desc` / `power_history` 一律留空：分层方式因书而异，自动填等于给出看似权威的错误；后两个要读原文。
- `realms.candidate.json` 保留，但定位从"待转化的候选"变成"扫描统计"（境界词次数 / 首现章 / 命中句 / `layer_max`），用来核对自动排序对不对。
- **`chunk.py` 丢短章时列出章号**。原来只有一行"跳过 N 个过短章"，N 不为 0 也容易忽略，`chapters_found` 与 `chapters_written` 对不上时没人知道丢的是哪一章。现在章号同时出现在终端（含字数）、`chunk-meta.json` 的 `skipped_chapters`、`--json` 的同名字段与 `warnings`。退出码仍是 0——短章是合法的书，不是故障。

### Added

- `realms.py write --force`：按本次扫描重建已存在的 `realms.json`。
- `realms write --json` 增加 `realms`（体系数组）与 `realms_state`（`written` / `exists` / `empty`）；`realms_file` 仅在真写入时出现（`None` 字段按 `emit_json` 的既有约定省略）。
- `chunk --json` 增加 `skipped_chapters`（`ch` / `title` / `words`），部分丢章时 `warnings` 也给一条。
- `chunk-meta.json` 增加 `skipped_chapters`，`chapters_skipped` 计数保留。

### Fixed

- **`references/map.md` 里 `validate.py <书目录>/data.json` 从 1.4.0 起就跑不通**：位置参数早已移除，照抄会得到 `error: the following arguments are required: --book`。改成 `--book "<书目录>"`。
- `na_merge_realms.py` 的两条提示写着 `scripts/realms.py --write`——`write` 是子命令，`--write` 不存在；同时把"核对后手写 realms.json"改成"跑 write 生成权威体系"。
- `batch_template.md` 补充：`stages` 为空表示这本书不分小阶段，`stage` 留空即可，不要自己编"初期/中期"。

### Tests

- 新增 `tests/test_chunk_dropped.py` 6 例：终端列出章号、`chunk-meta.json` 记录、`--json` 字段、部分丢章不是故障（`status` 仍 `ok`）、无丢弃时不打警告、`--min-chars 0` 全保留。
- 新增 `tests/test_realms_auto.py` 15 例：`order` 按常见序列而非首现章、连续递增、同义合并（取权重高、`first_ch` 取早）、id 前缀与唯一性、`stages`/`desc` 留空、无词为空；CLI 侧覆盖写入结构、`check` 自校验通过、已存在不覆盖、`--force` 重建、`--json` 状态；**端到端验证 `write` 之后一次 `merge` 就能用上体系**（`境界体系 3 级（来自 realms.json）` + `power_history` 生效）。
- 新增 `tests/test_docs_commands.py` 4 例：文档代码块里的脚本必须存在、`--flag` 必须真注册过、不得用位置参数传书路径、SKILL.md 最短路径必须串全九个脚本且只有一个 `merge`。第三条正是上面那个 `map.md` bug 的回归测试（已用破坏实验确认能抓到）。

**203 tests OK（1 skip）**，较 1.8.0 增 25 例。

## 1.8.0 — 2026-12-01

**参数定义收成一处：20 个入口抽出 `build_parser()`，新增 `na_schema.py` 把它反射成 JSON Schema。** 行为零变化——20 个 CLI 的 `--help` 逐字节一致、抽查的 `--json` 输出逐字一致。

### Added

- **`scripts/na_schema.py`**（导入名 `novel_atlas.schema`）：`parser_schema()` / `tools_for()` / `all_tools()` / `total_fields()`。18 个用户脚本反射成 **32 个 tool / 128 个字段 / 16,406 字符**；`pack_skill` / `sync_skills` 属仓库维护工具，不在其中。
- 有子命令的 5 个脚本按动作拆成独立 tool（`audit_list` / `realms_check` / `place_levels_write` …），每个 tool 只带自己那几个字段，并把主 parser 的 `--book` / `--json` 继承下去；`atlas_map` 的 `--project-root` 同理。
- **参数只有一处真源**：schema 完全由 argparse 反射生成，不手写第二份。以后加参数只改 argparse，CLI 与 schema 自动同步，不会再出现「文档写了一套、代码是另一套」。

### Changed

- **20 个入口**（18 个用户脚本 + `pack_skill` / `sync_skills`）的 `main()` 拆成 `build_parser()` + `main()`：`main` 只剩 `ap = build_parser()` / `args = ap.parse_args()`。构建 parser 变成纯函数，不解析、不读环境、不写文件，可重复调用。
- `audit` 子 parser 上的 `--json` 仍是 `SUPPRESS` 隐藏；反射时跳过它，因为主 parser 已经提供，重复出现在 schema 里会让模型以为要传两次。

### 说明

- 源码里 84 处 `add_argument` 展开成 128 个 tool 字段，差额来自 `add_json()` 与主 parser 参数在每个子命令 tool 上的复制——tool 之间不能共享参数，这是 MCP 模型的固有开销，不是重复定义。
- 描述取自 `add_parser(help=...)` 的文案：它在父 parser 的 `_choices_actions` 上，不在子 parser 的 `description` 里；不显式取出来，每个 tool 的描述就只剩 `audit list` 这种名字。
- **绝对路径的默认值不进 schema**：`build --template` 的默认值是 `<skill>/template/viewer.html`，原样发出去会让客户端以为必须传一个固定路径。这条是一次打包自检抓出来的——仓库内 16,485 字符、包内 16,502 字符，差的 17 个字符正是两边安装位置不同。
- **MCP server 仍未实现**。这一版只做到「schema 可以随时生成」，接不接 MCP 是独立决定。

### Tests

- 新增 `tests/test_parser_reflection.py` 11 例：20 个入口都有 `build_parser()` 且能在不解析的情况下建出来（`atlas_map` 的子命令是 `required=True`，会顺手 `parse` 的实现会在这里退出）；重复调用 `format_help()` 一致；**子进程 `--help` 必须等于 `build_parser().format_help()`**；schema 字段集合等于可见 Action 集合（独立遍历交叉核对，不依赖反射模块自己的判断）；类型映射（`store_true`→boolean、`int`→integer、`choices`→enum、`nargs=2`→array）；`required` 只含 argparse 认定的必填；子命令拆分数（audit 6 / realms 3 / mentions 4 / place_levels 2 / atlas_map 4）；每个 flow tool 都继承 `book` 与 `json`；tool 名唯一且只含小写与下划线；描述不为空；整体可 `json.dumps`。

## 1.7.1 — 2026-12-01

**补齐 1.7.0 的遗留项：`audit.py` 也支持 `--json`。** 至此六个流程里需要程序读的脚本全部统一了输出外壳。

### Added

- **`audit.py --json`**，六个子命令都支持，`command` 写作 `audit stats` / `audit list` 这种。主 parser 与每个子 parser 都注册（子 parser 用 `SUPPRESS`），所以 `--book X --json stats` 与 `--book X stats --json` 都成立；不带子命令时默认 `stats`，`--json` 同样生效。
- 各子命令的字段：`stats` → `total` / `by_severity` / `by_confidence` / `by_kind` / `verdicts` / `unmarked`；`list` → `items[]`（`id` / `kind` / `severity` / `confidence` / `title` / `chapter_range` / `verdict` / `evidence`）+ `filters`；`show` → `anomaly` + `verdict`；`mark` → `verdict` / `note` / `verdicts_file` / `marked_total`；`web-plan` → `questions[]` + 两个文件路径；`web-report` → `leads[]`（可参考）+ `blocked[]`（被隔离的条目连同具体原因）。
- **`blocked[]` 保留隔离原因**：外部线索被拒时，程序需要知道是「剧透风险 high」还是「字段不在允许列表」，只给一个计数等于让人再去读 markdown。

### Fixed

- **`mark` 的复核结果不能叫 `status`。** 首个实现把 `args.status`（`verified` / `rejected`）直接塞进载荷，`emit_json` 的 `payload.update()` 会覆盖外壳的 `status`，输出变成 `"status": "verified"`——`ok` / `status` / `command` / `book` 四键契约当场失效，上层按 `status` 分支就会走错。改为 `verdict`，并加测试盯住。

### Changed

- `cmd_stats` / `cmd_list` / `cmd_show` / `cmd_mark` / `cmd_web_plan` / `cmd_web_report` 的返回值从 `int` 改为 `(code, payload)`，文本打印保留在函数内（`--json` 时被重定向到 stderr），`main` 负责最后 `emit_json`。`tests/test_audit_web.py` 的两处直接调用随之解包。

### Tests

- `tests/test_json_contract.py` 从 7 例增到 13 例：新增 `audit` 的 `stats`（默认子命令）/ `list` / `show` / `mark` / `web-plan` / `web-report` 六例，`mark` 那例专门断言外壳 `status` 仍是 `ok`。契约覆盖的脚本从 8 个增至 9 个。

## 1.7.0 — 2026-12-01

**给 8 个高频脚本加 `--json`，并把两个静默坑改成明示错误。** 起因是评估「要不要把脚本包成 MCP Server」：结论是 MCP 会把这 82 个参数从「按需可见」变成「每轮常驻」（18 tool 约 3,100–4,700 token），而最值钱的收益其实是输入侧的类型校验与输出侧的结构化——后者可以不做 MCP 就拿到。

### Added

- **`--json`**：`chunk` / `lint_batch` / `merge` / `realms` / `mentions` / `place_levels` / `validate` / `build`。stdout 只有一个 JSON，人读进度改走 stderr。外壳固定 `ok` / `status` / `command` / `book` 四键，`status=needs_attention` 专门表示「数据有问题」（退出码 1），与「脚本故障」区分开。不加 `--json` 时输出与以前逐字一致。
- **`na_book.emit_json()` / `add_json()`**：统一外壳，避免 8 个脚本各写一套。有子命令的脚本主 parser 与每个子 parser 都注册（子 parser 用 `SUPPRESS` 默认值，不会把主 parser 已设的 True 覆盖掉），所以 `--book X --json check` 和 `--book X check --json` 都成立。

### Fixed

- **`--book` 找不到目录时的报错补上 cwd。** 原来只打印「找不到书目录 output/x」，完全没提相对路径是按当前目录解析；agent 的 cwd 一旦不在项目根，14 条命令会连环失败且要猜好几轮。现在打印当前目录、同级已有的书（`output 下有这些书：fictional、凡人修仙传`）、以及绝对路径写法。
- **文档里 95 处 `--book` 参数补上双引号。** 书名常带空格，`--book output/我的 书` 会被 shell 拆成两个参数，报 `unrecognized arguments: 书`——这个报错看不出原因是空格。`SKILL.md` 的「寻址」段补了这条约定。

### Tests

- 新增 `tests/test_json_contract.py` 7 例：五个脚本的实际 JSON 输出是**纯 JSON**（能 parse）、外壳四键齐全、`status` 与退出码一致、8 个脚本的 help 里都有 `--json`。

### 说明

- 实测口径：`add_argument` 共 82 个，其中 73 个有默认值。转成 JSON Schema 后 18 个 tool 约 9,370 字符（3,100–4,700 token）、只包 8 个高频脚本约 4,937 字符（1,600–2,500 token）。MCP 化本身没有实施，`--json` 是它的前置条件，也可独立使用。

## 1.6.0 — 2026-12-01

**参数结构重排：4 个脚本的「子命令」从假变真。** 参数的**数量**几乎没动（83 → 82），动的是**结构**——每个开关只出现在它真正生效的那个子命令下面。

起因是「参数这么多影响使用吗」的追问。实测 20 个 CLI、82 个参数，但最短路径 11 步里只有 14 个参数位，其中 11 个是重复的 `--book`：干活本身不受影响，受影响的是读 `--help` —— 1.5.0 把 `--mode write` 改成了 `write`，语法变短，但 help 仍是一张平面，看不出 `--note` 只配 `mark`。

### Changed

- **`audit.py` 换成真 subparsers**，9 个开关按归属拆开：`--kind` / `--severity` / `--confidence` / `--limit` 只属 `list`，`--id` 属 `show`，`--id` / `--status` / `--note` 属 `mark`，`--leads` / `--limit` 属 `web-plan` / `web-report`。主 help 从 14 行降到 7 行，每个子命令 ≤ 4 行。
- **`place_levels.py` / `mentions.py` / `realms.py` 同样处理**：`--report` / `--quiet` 只属 `check`，`--min-silent` 只属 `report`，`spec` 从「与子命令同级的位置参数」变成 `check` 的位置参数。
- **默认档仍是只读**：不带子命令时 `audit` = `stats`、`place_levels` = `check`、`realms` = `scan`、`mentions` = `scan`，误跑不改 `data.json`。
- **`--book` 一律写在子命令前面**（`audit.py --book <书目录> stats`），与其余 16 个脚本一致。

### Removed

- **`audit.py --web`**：1.4.0 声明删除、实际漏到 1.5.0 的旧开关，由 `web-plan` / `web-report` 取代。`references/audit.md` 第 88、110 行和 `README.md` 把它当正式用法的示例一并改掉。

### Fixed

- **`realms.py --book X spec.json check` 原来能解析通过**并把 `spec` 静默忽略；现在顺序颠倒直接退出码 2。
- **20 个参数补上 help 文字**（`--min-chars`、`--quiet`、`--keyword`、`--ignore-case`、`--json`、`--template`、`--label`、`--format` 等），此前 `--help` 里只剩光秃秃一个参数名。
- **`audit.py` 的模块 docstring 还留着 1.3.x 的 `--data` 写法**，连同两处运行期提示文案一起改掉。

### Tests

- 新增 `tests/test_cli_contract.py` 7 例：开关串用退出码 2（`list --id`、`stats --limit`、`scan --min-silent`、`write --quiet`）、`--web` 已消失、`realms` 顺序颠倒是错误、四个脚本的默认档是只读、**全部 `add_argument` / `add_parser` 都有 help**（防回退）。

### Docs

- `SKILL.md` 的「模式是子命令」补 `audit` 的 6 个子命令与「每个子命令只接受自己那几个参数」；`audit.md` 全部命令改为 `--book` 前置；`analyze.md` 把 `--limit` 说明从「等价于」改成「简写」。

## 1.5.0 — 2026-12-01

**破坏性变更：书身份移入 `meta.json`，模式开关改成子命令。** 照抄 1.4.0 的 `--check` / `--write` / `--apply` / `--report` / `--check-places` 会报 `unrecognized arguments`。

起因是参数审计：19 个脚本约 100 个参数里，真正「每次调用都得想一下」的不到 10 个，其余是三件别的事混进了 CLI —— 书身份（属数据）、模式（该是子命令）、调试口（不该出现在主 help 里）。这次处理前两类。

### Added

- **`<book>/meta.json`：书身份只需写一次。** 新增 `novel_atlas.book` 的 `read_meta()` / `write_meta()` / `resolve_profile()`；`chunk.py` 建初值（`source_file`），`merge.py` 补齐并写回书名 / 作者 / 题材 / 平台 / 状态。取值顺序固定为「命令行 > `meta.json` > 默认」。
- **`merge.py` 输出「身份 …」一行**，与「状态 …（来自 meta.json）」一起标明这次用的是哪里来的值、写回了哪个文件。
- **子命令**：`place_levels.py … check|write`、`realms.py … scan|write|check`、`mentions.py … scan|report|apply|places`。不带子命令时都落在**只读**那一档（`place_levels` = `check`，`realms` = `scan`，`mentions` = `scan`），误跑不会改 `data.json`。
- **`realms.py … check <体系文件>` 的相对路径先在书目录里找**，再退回当前目录 —— 体系文件本来就在书目录下。

### Changed

- **`--genre` / `--platform` / `--status` 不再被静默重置。** 1.4.0 及以前，第二次 merge（补完 `realms.json` 后重跑）省略它们，`meta.genre` 会变成「未标注」、`platform` 变空，且不报错；这是静默数据损坏，比报错危险。现在第一次传的值落进 `meta.json`，重跑省略即复用。
- **`merge.py` 的 `--genre` 默认值从 `未标注` 改为空**：空表示「没传」，交给 `meta.json`；都没有才落回 `未标注`。

### Removed

- `place_levels.py` 的 `--check` / `--write`、`realms.py` 的 `--write` / `--check`、`mentions.py` 的 `--report` / `--apply` / `--check-places`，全部由同义子命令取代。保留 `--report <md>`（`place_levels`）、`--min-silent`（`mentions`）这类真参数。

### Docs

- `SKILL.md`：目录树补 `meta.json`；新增「书身份在 `meta.json`，不在命令行」「模式是子命令，不是开关」两条；最短路径的二次 merge 不再带标注参数。
- `references/analyze.md` 的合并段与参数表、`references/schema.md` 的境界扫描行与地点校验行、`README.md` / `README_EN.md`、`WORKFLOW.md`（阶段 5 命令、验收判据、失败模式第 10 条、checklist）全部同步；WORKFLOW 里「`--genre` 不粘住」那条坑改写为「1.5.0 起已修，这条正是改动原因」。

## 1.4.0 — 2026-12-01

**破坏性变更：命令行寻址重写。** 旧参数不保留兼容层，照抄 1.3.x 的命令会直接报 `unrecognized arguments`。

### Changed

- **一本书只用一个位置参数：`--book <书目录>`。** 此前同一本书有五种写法（位置参数 `dir`、位置参数 `path`、`--data`、`--dir`、`--batch` + `--chapters` + `--meta`），11 步流程里要切换五次，拼错不报错、产物静默落错目录。现在脚本自己从书目录找 `data.json` / `chapters/` / `out/` / `chunk-meta.json` / `anomalies.json`；`--book` 传成 `data.json` 会直接拒绝并指出父目录。
- **`--out` 只表示产物目录，且都有合理默认。** `build.py` / `atlas_map.py build` 默认写书目录，`build_reader.py` 默认 `<book>/reader`，`anomalies.py` 默认 `<book>/anomalies.json`，`export.py` 默认 `<book>/export`，`project.py` 默认 `<book>/reader-N`。不再接受「传文件就当日志/当页面」的双重语义。
- **交付形态收成一个开关 `--delivery single|assets|link`。** 取代 `--single` / `--external` / `--assets` 三套写法：`single` 数据 + 素材全内嵌、`assets` 数据内嵌素材外链、`link` 数据与素材都外链。`build.py`、`build_reader.py`、`project.py --reader`、`atlas_map.py build` 共用同一套取值。
- **`build.py` 默认产出单文件。** 旧版 `--assets` 默认 `auto`，无 `map_layout` 时退化成素材外链版，与文档说的「单文件档案」不符（WORKFLOW 失败模式第 2 条记录过）；现在默认 `--delivery single`，要站点形态才显式指定。

### Removed

- `chunk.py` 的 `--out` / `--workdir` 二选一（以及「两者都给时以 workdir 为准」的隐式规则），改为 `--book <目录> --src <原文>`；书目录不存在会自动创建。
- `merge.py` 的书目录位置参数、`--out`、`--batches`：批次固定读 `<book>/out`，产出固定 `<book>/data.json`。
- `validate.py` 的位置参数（曾是「data.json 或书目录」两义），`export.py` / `seek.py` 的 `--dir`，`compare.py` 的 `--a` / `--b`（改 `--book-a` / `--book-b`）。
- `lint_batch.py` 的 `--chapters` / `--meta`：由书目录自动定位。
- `audit.py` 的 `--data` / `--anomalies` / `--project-root`：疑点固定读 `<book>/anomalies.json`，`review/` 建在书目录下。
- `project.py` 的 `--allow-partial`（cutoff 副本模式本就不需要）与 `--single`（并入 `--delivery`）。
- `build.py` 的 `--anomalies <路径>`，改为 `--with-anomalies`（读 `<book>/anomalies.json`）。

### Added

- **`scripts/na_book.py`**：单一寻址层。`add_book()` / `book_of()` / `data_file()` / `load_data()` / `chapters_dir()` / `batch_file()` / `chunk_meta()` / `anomalies_file()`，所有 CLI 共用，避免各脚本各写一套路径推断。
- **`pack_skill.py --out` 自动补 `.zip`**：传目录名（如 `--out dist`）不再静默写出无扩展名的同名文件（旧失败模式第 5 条）。
- **`chunk.py --book` 指向文件时明确报错**：`--book 要传书目录，不是文件：… 正确写法：--book <父目录>`。

### Docs

- `SKILL.md` 新增「寻址：所有脚本只认 `--book`」一节（书目录结构 + 三个通用开关 + 交付形态三档），最短路径全部改写。
- `references/analyze.md` 删掉 `--workdir _work/` 那套「中间件与成品分离 + 手工复制」的配方——一本书只有一个目录，不再需要；参数表按新 CLI 重写。
- `references/{ask,audit,compare,export,map}.md`、`README.md`、`README_EN.md`、`atlas-kit/README.md`、`WORKFLOW.md` 的命令同步；WORKFLOW 失败模式表把「旧参数坑」换成新契约的坑（`--book` 传成文件、`--out` 只有一个开关、默认即单文件）。

## 1.3.2 — 2026-12-01

### Changed

- **别名撞上他人正名时不再自动并簇。** 此前别名 union-find 无条件把「A 的别名 = B 的正名」当作同一人证据，800 章重跑时 20 个实体因此把别人吸成了自己的别名（韩立、南宫婉最典型），且被吸掉的角色再也不会单独成条，属于不可逆的数据损失。现在改为先判该别名是否落在「别名桶」上：目标条目没有独立 `desc`、或 `desc` 里点名了 owner，仍自动并簇；否则记冲突、两条保持独立，除非 `merge_overrides.json` 的 `merge` 显式允许。
- **外观修饰 + 人称的复合别名不再参与并簇。** 第一版只拦「别名 = 他人正名」时效果有限，追查发现真正的合并路径是「别名↔别名」串链：两个无关角色各自被抽取成「巨汉」，在别名层串成一条链后被一起带进主角。这类写法现在按泛称处理（`GENERIC_ALIAS_EXTRA` / `GENERIC_ALIAS_EXTRA_RE`）。

### Added

- **`na_names.is_generic_alias()` / `alias_name_conflicts()`**：把原先散在 `na_merge_entities` 里的泛称判断收敛成一个入口，并新增「别名 vs 他人正名」检测。
- **`merge-log.json` 新增 `alias_conflicts` 与 `summary.alias_name_conflicts`**：冲突明细可回查（谁想把谁并掉、哪个名字撞了谁），终端只打印前几条。
- **`tests/test_merge.py` 新增 `AliasNameConflictTest`**：锁住三个口径 —— 专名别名默认不并簇、白名单里的可并、外貌类泛称不算冲突。

### Docs

- `references/analyze.md` 补两段：别名撞正名时的拦截规则与白名单写法、外貌类泛称为何不进别名索引。

### Data（不进版本库）

- 《凡人修仙传》前 800 章按 1.3.2 的 merge 重跑：实体 831、关系 986、地点 212、伏笔 393，`validate.py` 回到「通过 · 警告 171」，`alias_conflicts` 记 20 处，韩立别名 65 → 40、南宫婉 38 → 19。分离出来的 19 个独立人物按原文补写简介、4 个同名拆分实体从同名主条继承 `desc`（数据侧一次性修补，未进 skill）。

## 1.3.1 — 2026-12-01

### Added

- **`scripts/place_levels.py`：地点 L1–L4 的体检与结构推导。** `level` / `branch` 一直不是抽取字段，`merge.py` 也不推导，1.2.9 重跑 800 章时整片丢失（205 个地点全裸、地点志退化成平铺、地图分层只剩骨架）。新入口补上「缺了怎么办」：`--check` 有地点定不了级就退出码 1；`--write` 只写结构上无争议的推导（根节点 L1、其余父级 +1、国下州等同级嵌套不跨级），已有 `level` 一律保留；拿不准的（父级断链、父级自己也缺）留空并列进 `--report` 清单，不硬凑深度。
- **`lint_batch.py` 增加地点层级 warning**：批次里每个缺 `level` / `branch` 的地点都会被点名，但只 warning 不阻断（旧批次仍可合并）。
- **`merge.py` 出口提示**：合并后若仍有地点缺层级，打印「先跑 place_levels.py --check 看清单，再 --write」。
- **`tests/test_place_levels.py`**：11 条用例锁推导口径（L1 根、父级 +1、同级嵌套、不跨级、不覆盖已有值、断链不冒充根）与 CLI 契约（`--check` 退出码、`--write` 幂等、报告、lint 只 warning）。

### Docs

- `batch_template.md` 的 places 示例补 `level` / `branch`，并写明「不是抽取字段、merge 不会生成、漏了地点志会退化」。
- `references/analyze.md` 第 2 步加「places 必须带 level/branch」，第 6 步改为先 `place_levels.py --check` 再 `build.py`；参数表补 `place_levels.py`。
- `SKILL.md` 最短路径在 validate 后加 `place_levels.py --check`，并单独说明「地点层级不能指望 merge」；`README.md` 分析流程同步。

### Data（不进版本库）

- 《凡人修仙传》前 800 章档案按 id 还原地点层级：205 个地点一一对应回填 `level` / `branch`，补回 5 个 `virtual` 结构容器（天南 / 人界 / 大晋 / 内海 / 外星海），`parent` 还原 64 处。`validate.py` 结果回到「通过 · 警告 30」，地点 205 → 210（L1 7 / L2 25 / L3 80 / L4 98），页面与读者站按 210 个地点重建。

## 1.3.0 — 2026-12-01

### Changed

- **单页产物名固定为 `index.html`**：`build.py` 与 `atlas_map.py build` 的 `--name` 默认值从 `atlas.html` 改为 `index.html`。此前一本书会被产出成 `atlas.html` 与 `index.html` 两个名字的同一份内容（后者靠手工复制），用户分不清哪份是最新的，也出现过「两份地图完整度不一样」的误判。现在只出一份单页，读者站入口仍是 `reader/index.html`，两层不会互相覆盖；要另存再显式传 `--name`。
- **同目录残留的旧 `atlas.html` 只提示不删除**：构建后若发现 1.2.x 的 `atlas.html`，打印「可自行删除，避免打开错文件」。目录里可能有用户改过的文件，脚本不代删。

### Added

- **`validate.py` 规则9 新增聚合警告**：地点整片缺 `level` / `branch` 时报一条「N 个地点缺 level/branch：地点志 L1–L4 分支与地图分层会退化成分组平铺」。此前这种数据能通过校验，但 `tests/test_place_taxonomy.py` 会直接失败，且地点志/地图静默退化——现在在数据层就能看见。

### Docs

- `README.md` / `README_EN.md` / `docs/功能文档.md` / `SKILL.md` / `references/analyze.md` / `references/map.md` / `references/export.md` 全部改为 `index.html`；`map.md` 的正式书页命令去掉 `--name atlas.html`。
- `.github/workflows/contract.yml` 的构建冒烟改为断言 `out/index.html` 存在且 `out/atlas.html` 不存在。

### Tests

- 新增 `test_default_name_is_index_and_legacy_only_warned`：不传 `--name` 只出 `index.html`；旧 `atlas.html` 内容原样保留且终端给出提示。全套 `Ran 122 tests`；唯一失败项是 `output/凡人修仙传` 的地点缺 `level`（1.2.9 重建时那批数据没抽这两个字段），属数据缺口而非本次改动。

## 1.2.9 — 2026-12-01

### Fixed

- **`SKILL.md` 的 `name` 改回 `webnovel-world-atlas`**：平台的资产名在首次上传时就固定为 `webnovel-world-atlas`，且不允许修改（`name` 是资产唯一标识）。1.2.x 期间把 `name` 改成 `novel-atlas` 后，压缩包会被平台拒绝：`包内 name "novel-atlas" 与当前资产的 name "webnovel-world-atlas" 不一致`。仓库目录名、命令路径仍是 `skills/novel-atlas`，只有 frontmatter 的 `name` 必须是平台侧的名字。
- 版本 1.2.9（`.claude-plugin/plugin.json`、`marketplace.json` 与 `SKILL.md` 同步），`skills/novel-atlas.zip` 重新打包。

## 1.2.8 — 2026-12-01

### Fixed

- **`atlas_map.py audit` 不再把"没有 map_layout"当错误**：缺失时只给 warning（`没有 map_layout：跳过地图规则…页面会回退拓扑视图`）并退出 0，与 `map.md`/`schema.md`/`export.md` 一直宣称的「地图是可选字段、回退拓扑、不算错误」对齐；`build` 在缺 `map_layout` 时仍可出页，但会额外提示"构建的是拓扑回退页"。
- **`chunk.py --workdir` 不再要求陪跑一个假的 `--out`**：`--out` 改为非必填，`--out` / `--workdir` 二选一（同给以 `--workdir` 为准）；help 文案改为如实描述"给了 `--workdir` 就不再使用 `--out`"。修掉此前「按文档同时传两个参数 → `output/` 空无一物、help 却说交付物留在 `--out`」的误导。
- **`build.py` 的交付形态不再一律报"单文件内嵌"**：按实际素材模式打印 `单文件内嵌` / `素材外链 assets/` / `外链 data.js`；link 模式追加提示"分发时连 `assets/` 一起拷贝，要单文件加 `--assets inline`"。`SKILL.md` 的验收判据同步为两种合法形态。
- **`merge.py --status` 不再静默写「完结」**：默认值保留，但输出多一行 `状态 …（默认值：连载中的书请加 --status 连载中）`；`SKILL.md` / `analyze.md` 明确连载书每次 merge 都要带 `--status 连载中`。
- **`chunk.py` 写出 0 章时给补救提示**：全部短于 `--min-chars` 时打印「切出 N 块全部过短 + 加 `--min-chars 0` 重跑 / 检查标题识别」，`--quiet` 下也往 stderr 提一句；退出码仍为 0（短篇是正常边界）。
- **`realms.py` 候选为空时给出下一步**：境界词与层级表述都没命中时，明确提示「这本书可能没有境界体系，跳过 `realms.json` 直接重跑 merge，不要硬造」；`SKILL.md` / `analyze.md` 的步骤同步。
- **`export.py --format reader` 不再静默发布不完整数据**：覆盖不足时（`chapters_done != chapters`）向 stderr 打印「manifest 会写 publishable=false，发布前补齐或用 `build_reader.py --cutoff N`」；`export.md` 说明它与 `build_reader` 的门禁差异。
- **版本面统一**：`.claude-plugin/plugin.json` 与 `.claude-plugin/marketplace.json` 从 1.1.1 升到 1.2.8，与 `SKILL.md` 一致。

### Changed

- 版本 1.2.8；`skills/novel-atlas/scripts/*` 与根 `scripts/*` 同步（`sync_skills.py --check` 归零），`skills/novel-atlas.zip` 重新打包。

### Tests

- `test_map_islets_sparse_warn` 改成两段断言：纯陆地有稀疏岛链**不该**提醒，图上有 `sea` 区域且岛链 < 4 才提醒；修掉 1.2.5 收紧规则后遗留的过期夹具（此前全量测试恒挂 1 条）。全套 `Ran 121 tests · OK (skipped=1)`。

## 1.2.7 — 2026-12-01

### Removed

- **删除 `skills/novel-atlas/examples/`**：示例小说《青云志》与参考产物（`batch-01.json` / `realms.json` / `spatial.json` / `data.json`）不再随安装包分发。安装包只保留脚本、`references/`、`template/` 与 `atlas-kit/` 素材，体积与文件层级都更干净（`examples/minimal/*` 是三级路径，会让 `pack_skill.py` 的两级校验直接报错）。

### Changed

- 文档同步：`SKILL.md` 去掉「想先空跑一遍」的示例指引，只保留 `CHANGELOG.md` 链接；`README.md` 改为说明安装包不带示例小说，直接用自己的书跑流程。
- `scripts/sync_skills.py` 去掉 `examples/` 特判（`is_own` 只认 `SKILL.md` / `_VENDORED.md` / `references/*`），`--check` 仍归零。
- 版本 1.2.7；`skills/novel-atlas.zip` 重新打包。

## 1.2.6 — 2026-12-01

### Fixed

- **cutoff 门禁统一**：`build_reader.py --cutoff` 不再要求 `--allow-partial`（cutoff 是显式副本模式），manifest 仍写 `publishable: false`，CLI 增加提示；`project.py --cutoff --reader` 同步不再要求该开关（参数保留兼容，已标废弃）。只有 data 自身 `coverage.chapters_done` 不足、又不 cutoff 时才需要 `--allow-partial`。实测：`build_reader --cutoff 5` 与 `project.py --cutoff 5 --reader` 均退出码 0、只写副本，manifest `publishable: false`。
- **`atlas_map.py audit` 空地图提示**：`places` 为空且 `map_layout.nodes` 为空时也告警（此前只有 `places` 非空才提醒，空地点档案会静默通过）；`references/map.md` 同步为「places 与 nodes 都为空会提醒」。
- **文档口径对齐**：`SKILL.md` 去掉不存在的「0 章通过」失败判据（短章写出 0 章且退出码 0 是正常边界）；`merge` lint 门禁的时间线改为 1.2.5 起；快速开始不再无条件 `--allow-partial`；`references/schema.md` 更正实体 `note` 建议（实体没有该字段，应写 `lore_by_ch` / 安全层）；`references/export.md`、`references/analyze.md` 重写 cutoff 与 `--allow-partial` 的关系。

### Changed

- 版本 1.2.6；`skills/novel-atlas/scripts/*` 与根 `scripts/*` 保持一致（`sync_skills.py --check` 归零）。

## 1.2.5 — 2026-12-01

### Fixed（1.2.0–1.2.2 记录的四项修复其实没进根脚本，本轮补回）

- **merge 的 lint 门禁**：`na_merge_pipeline.merge_book` 合并前逐批跑 `lint_batch.check`，有 error 打印批次和首 5 条错误后 `exit 1`；`scripts/merge.py` 补 `--allow-lint-errors`（逃生阀）。实测：把实体 `type` 改成 `bogus`（lint 1 error），merge 拒绝；加开关才写出 data.json。
- **`atlas_map.py audit` 的空节点提示**：`places` 非空但 `map_layout.nodes` 为空时给 warning「页面只会画底纸」（此前静默通过，`map.md` 与 1.2.1 记录对不上）。
- **`chunk.py` 的 Big5 识别**：改为按高频汉字命中率给「同一串字节的不同解码」打分，Big5 不再被 GB18030 抢先解成生僻字。实测 `big5.txt` → `编码 big5`、`chapter_zh 命中 3`、正文「林雲站在山門前」正常。
- **`chunk.py` 的 epub 标题**：读 xhtml 前整块丢弃 `<head>`，`<title>第1章…</title>` 不再抢 `<h1>` 的标题。实测 `book.epub` → `['试炼之1','试炼之2','试炼之3']`。

### Fixed（本轮新发现）

- `chunk.py` 编码探测加 UTF-8 快路径（合法 UTF-8 且无 NUL、可打印率 ≥95% 直接采用），修掉纯英文/ASCII 被 `utf-16` 解成“像汉字的字节”、再兜底切分的问题。六种输入复测：big5 / gb18030 / utf-16 / utf-8-sig / md / en 全部识别正确。
- `validate.py` 的「岛链偏少，海面会显得空」原来无条件触发，纯陆地地图也会被提醒（`project.py --cutoff` 因此带 1 条警告）；限定为存在 `sea` / `void` 区域时才判。
- `build_reader.py`、`project.py` 的 `-h` 在**安装包副本**里直接崩：help 文案是「未 100% 覆盖」，`%` 被 argparse 当格式符，报 `ValueError: unsupported format character`。仓库根脚本已是 `100%%`，本轮以根脚本重装后对齐；全部 CLI `-h` 现在 0 失败。

### Changed

- 版本 1.2.5；`skills/novel-atlas/scripts/*` 与根 `scripts/*` 保持一致（`sync_skills.py --check` 归零）。
- 说明：1.2.0 / 1.2.1 / 1.2.2 的上述四项修复此前只落在安装目录副本里，被 `sync_skills.py` 覆盖回根目录旧版；本轮直接改根脚本并同步，记录不再与代码脱节。

## 1.2.4 — 2026-12-01

### Fixed

- 没有 `map_layout` 时地图页写「未提供示意坐标，已回退拓扑视图」，但实际并不会自动切，用户看到的是空底纸；改成「这份数据没有 map_layout，节点无法定位；点下方按钮切到拓扑视图，或补齐示意坐标后重建」。
- 「示意地图过于稀疏」不再对小书误报：只有 `places` ≥ 5 且标注节点 < 5 才提示；地名本来只有三四个的样书画出全部节点不算稀疏。

### Added

- `examples/minimal/` 增加 `spatial.json`（东域 → 青云山 → 青云宗 / 落霞谷，含山脊、落霞溪、一条山路、两处建筑贴图），README 补拷贝步骤与期望值；样例的「地图」页不再是空底纸，能直接看到渲染效果。
- `validate.py` 新增「剧透」警告：`foreshadows[].content` 含「后来 / 后被 / 最终 / 结局 / 其实是 / 真相是」时报错，因为读者站只按 `plant_ch` 截断整条记录、不会改写文本；实体 `desc` 含同类措辞且没有 `desc_safe` / `desc_by_ch` 时同样告警（有安全层则不报，`map2` 那类老数据实测只报空壳那条）。

### Changed

- `README.md` 写明源码在仓库根 `scripts/` / `template/`，改完跑 `sync_skills.py`；直接改 Skill 安装目录里的副本会被下次同步覆盖（本轮就踩了：改好的 `validate.py` 被根目录旧版覆盖）。
- `references/schema.md`、`scripts/batch_template.md` 写明：`content` / `desc` 只写埋设章（`first_ch`）当时读者可见的信息，回收期真相放 `note`（不渲染）或 `desc_by_ch`。（1.2.6 更正：实体没有 `note` 字段，应放 `lore_by_ch` 或安全层。）
- `examples/minimal/` 的 6 条实体简介与那条伏笔正文按「首现章视角」重写（原文写了「后入内门」「后被用作阵眼」「后来做了阵眼」，读者在第 1 章就能看到第 5–9 章的事）；`batch-01.json` 同步，复现出的 `data.json` 与参考件一致。

## 1.2.3 — 2026-12-01

### Fixed

- **模板缺 `ATLAS_STAMP_BY_ID` 声明，所有新构建的页面整页空白**：`template/60-map-surface.js` 里直接 `ATLAS_STAMP_BY_ID[a.id] = a`，但常量从没声明过，浏览器报 `Uncaught ReferenceError: ATLAS_STAMP_BY_ID is not defined`，脚本停在第 3606 行，只剩顶栏和进度条。补 `const ATLAS_STAMP_BY_ID = Object.create(null);`，`sync_skills.py` 重新合并进 skill 的 `template/viewer.js`。
- `map.md` 常见故障补「打开页面一片空白」排查项（先看控制台报错，再用 `?view=home` / `?view=map` 验两个视图）。

### Changed

- `scripts/sync_skills.py`：把 `examples/` 认作 skill 自有文件。此前 `--check` 恒报「余 6」，`--prune` 会把样例一起删掉；现在 `--check` 归零。
- 变更记录从 `skills/novel-atlas/CHANGELOG.md` 移到仓库根 `CHANGELOG.md`；`SKILL.md`、`README.md` 的指针同步改成本文件（安装包不再附带）。

## 1.2.2 — 2026-12-01

### Fixed

- `chunk.py` 的 Big5 文件会被 GB18030 抢先解码成生僻字乱码、章节识别失败（`found=1`、标题“第 1 段”）。改为按高频汉字命中率给各编码打分后再选，Big5 现在能正确识别为 `big5` 并正常切章。
- `chunk.py` 读 epub 时把 `<head><title>` 也当正文，`<title>第1章</title>` 变成假章节标题，抢走真正的 `<h1>` 标题，导致章节 `title` 全为空。现在先整块丢弃 `<head>`。
- `chunk.py` 对纯英文（无汉字）文本不再报“无法识别编码”，退回 utf-8 继续切。

## 1.2.1 — 2026-12-01

### Added

- `atlas_map.py audit`：`places` 非空但 `nodes` 为空时给一条 warning（页面只会画底纸），不再静默通过。

### Fixed

- `map.md` / `web-contract.md`：`regions[]` 的 `id`、`name` 标为必填（原先只写 `polygon` / `layer`，照抄会撞上 `regions[0].name 不能为空`）。
- `map.md`：「最小结构」标注为骨架——`regions` / `nodes` 全空时审计通过但页面空白。
- `validate.py`：既无区域又无节点时，提示从「2D 视图只剩点」改为「地图页只有底纸」。

## 1.2.0 — 2026-12-01

### Added

- `examples/minimal/`：10 章样书 + `batch-01.json` / `realms.json` / `data.json` 参考产物 + README，装完即可空跑全流程。
- `merge.py --allow-lint-errors`：批次自检有 error 时强行合并的逃生阀。
- `SKILL.md`「跑通了长什么样」：merge / validate / build 的成功输出样例。

### Changed

- `merge.py` 合并前复查 `out/batch-*.json`，有 lint error 直接拒绝（退出码 1）。（该实现 1.2.0 时未真正进根脚本，1.2.5 补回。）
- `atlas_map.py audit` 对缺失 `map_layout` 从 error 改为 warning + 退出码 0（地图是可选字段）。
- 文档命令统一为单行，bash / PowerShell 可直接粘贴；补 Windows 的 `py` / `Copy-Item` 写法。

### Fixed

- `chunk.py` 全部章节短于 `--min-chars` 时给出明确提示并给出重跑命令（原先静默写出 0 章、退出码 0）。
- `project.py --reader` 失败时明确告知「只写了 data.json、页面未生成」，`analyze.md` 补 `--allow-partial`。
- `export.md`：`--format single` 实际是静态设定集（不含地图/八视图），`export --format reader` 只是 `build_reader.py` 的包装。
- `batch_template.md`：`chapters[].words` 必须取自 `chunk-meta.json`（±5%）。
- `schema.md`：补章节索引；`foreshadows[].status` 改为必填快照；疑点 `rule_error` 例外写明。

## 1.1.1

- skill 化发布：六个流程 + 内置 `atlas-kit` 素材与 `template`，装完即可运行，不需要 clone 仓库。
