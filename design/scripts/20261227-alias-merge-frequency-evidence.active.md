# 别名合并改按全文提及频次与共现证据判定，废弃 desc 别名桶启发式

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-27 |
| 所属模块 | scripts |
| 需求来源 | 用户原话：「主人物名字不应该按照小说中被提及的次数进行推算吗？」「别直接改代码，先说方案」「可以按照这个写wip吧」 |

## 1. 原始诉求

> 主人物名字不应该按照小说中被提及的次数进行推算吗？
> 别直接改代码，先说方案。
> 可以按照这个写wip吧。

《凡人修仙传》页面中韩立卡片的「性格」显示为「爽直、爱开玩笑」、「职位」显示为「外刃堂副堂主转堂主」（实为七玄门厉飞雨的属性）。排查发现：合并器在判断「别名恰好是别人正名时能否自动并簇」时，用「目标实体 `desc` 是否包含主人物正名」判定对方只是主人物的别名桶；`batch-10.json` 中厉飞雨（`e_lifeiyu`）的简介写了「韩立知交」，于是被当成韩立的别名桶并入 `e_hanli`，属性被浅合并污染。用户明确要求：废弃这条靠 `desc` 文本判身份的做法，改按小说中被提及的次数等证据推算，并先写 WIP 方案、不直接改代码。

## 2. 目标与边界

**目标**

- 主人物/主称呼的识别以正文中实际提及频次为主要量化依据，不再用 `desc` 是否提到某人物名字来判定「别名桶」。
- 别名恰好是另一实体正名时，默认保守：有独立记载或存在正文共现的目标不自动并入别的主实体，只记录冲突，是否合并交由 `merge_overrides.json` 显式裁决。
- 消除「`allow_cooccur=True` 绕过同批共现保护」和「简介提到主人物即可绕过冲突」两条误并通道。
- 《凡人修仙传》即使撤掉本次临时加的 `merge_overrides.json` 兜底，重跑 `merge.py` 也不会再把厉飞雨本人并进韩立；已有其他正确并簇不回退。
- `merge-log.json` 记录冲突/并簇的证据字段（提及频次、首现章、独立记载、被拦原因），方便排查。

**非目标**

- 不重写抽取阶段 prompt，不改 `batch-*.json` 的抽取字段契约。
- 不做 NLP 指代消解或语义级消歧（「韩立化名厉飞雨」与「七玄门厉飞雨」在原文共指上的精细区分仍靠数据 + `merge_overrides.json`）。
- 不批量重写 `out/batch-*.json`，不改动 `merge_overrides.json` 的 `merge` / `split` / `canonical` 文件格式。
- 不处理本次范围外的 109 处既有别名冲突逐个人工裁决（如聂盈/白瑶怡、马师伯/马良等修为冲突另案处理）。
- 本次只写 WIP 方案与后续经确认的编码计划，本阶段不改任何代码。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| 韩立 `attrs` 出现「性格：爽直、爱开玩笑」「职位：外刃堂副堂主转堂主」 | `output/凡人修仙传/out/batch-10.json` 中 `e_lifeiyu`（正名「厉飞雨」）携带该 `attrs`；韩立自身 `性格` 在 `batch-10` 为「谨慎、能忍、手段果决」 | 韩立的属性污染来自厉飞雨独立实体被误并 |
| 误并发生在合并阶段而非用户改数据 | `output/凡人修仙传/merge-log.json` 中 `e_hanli` 簇 `merged_ids = ["e_1f2b4269", "e_b15238c6", "e_hanli", "e_lifeiyu"]` | `e_lifeiyu` 被合并进了 `e_hanli` 簇 |
| 「别名桶」判定纯靠 `desc` 字符串匹配 | `scripts/novel_atlas/merge/record.py:106-119` `looks_like_alias_bucket(rec, owner_name)`：`desc` 为空返回 `True`，非空且含 `owner_name` 也返回 `True` | 只要简介里提一句「韩立知交」「韩立道友」，独立人物就被当成别名桶 |
| 别名桶并簇绕过同批共现拦截 | `scripts/novel_atlas/merge/cluster.py:166` 对别名↔正名并簇调用 `uf.union(..., allow_cooccur=True)`；而 `UnionFind.union`（`cluster.py:90`）本有 `_sources` 交集拦截 | 即使韩立与 `e_lifeiyu` 在同一批出现，这条分支也强行并簇 |
| 第一级同名合并发生在建并查集之前，不受 `split` 约束 | `scripts/novel_atlas/merge/cluster.py:40-51` 按 `(norm(name), type)` 直接 `absorb`；`cluster.py:41` 记录 `split_ineffective` 的提示文案（`entities.py:119`）也印证 | 同一正名被不同人使用时，同名阶段先合并，后续规则难拆开 |
| `_freq` 不是全文提及频次 | `cluster.py:19-38` 中 `_freq = summary_hits + (id in hints)`，`summary_hits` 只统计批内 `chapters[].summary` 子串命中次数；`pick_head`（`record.py:124-127`）按 `_freq` 选主记录 | 现有 `_freq` 只是批次摘要/关系命中粗指标，不能代表人物在正文中的被提及频次 |
| 全文正文中三个称呼量级差异极大 | 对 `output/凡人修仙传/chapters/ch-*.txt` 统计子串出现次数：`韩立` 51266 次、`厉飞雨` 263 次、`厉师兄` 74 次 | 全文提及频次能清楚区分主称呼与化名/他人正名 |
| 现有测试只覆盖了目标简介不提主人物的情况 | `tests/test_merge.py:80-122` `AliasNameConflictTest`：目标 `desc` 为「某谷同门」，不含「甲」，因此未触发 `looks_like_alias_bucket` 的 `owner_name in desc` 分支；别名↔别名共享合并分支（`cluster.py:132-142`）也未测简介提及主人物的反例 | 现有测试存在覆盖盲区，需要补先红后绿的复现测试 |

事实与推断：

- 已证实：`e_lifeiyu` 是因 `desc` 含「韩立」被 `looks_like_alias_bucket` 判为别名桶并簇的（`merge-log.json` 与代码路径吻合）。
- 待验证推断：厉飞雨（`e_lifeiyu`）与韩立、厉师兄（`e_lishixiong`）在后续批次或正文提及分布上的共现比例，决定「撤掉临时 `merge_overrides.json` 后是否完全不再误并」；编码前需在真实书上跑一次诊断脚本统计 `e_lifeiyu` 与 `e_hanli` 的共现章/共现批次数。
- 已知边界与接口决定：`merge_entities(batches, overrides=None, ...)` 目前签名只收 `batches`（`entities.py:19`），不读 `chapters/`；已确认由 `pipeline.py` 读 `chapters/` 统计频次后以可选参数 `name_freqs=None` 传入（见第 7 节 2026-12-27 grill 记录）。

## 4. 方案

### 4.1 全文提及频次统计与数据流

1. 在合并管线（`novel_atlas/merge/pipeline.py` 或独立纯函数模块 `novel_atlas/merge/frequency.py`）新增确定性纯函数：扫描 `chapters/` 各章正文（非空行文本，去掉批次分隔行），统计每个实体候选称呼（`name` 与各批 `aliases`）在全书的子串提及次数、首次出现章号、出现章集合（或按章/按批提及矩阵）。
   - 性能预算：全书约 700 万字（《凡人修仙传》实测约 712 万字），只统计 pool 中出现过的称呼集合（去重后通常数千个），用单次扫描或 Aho-Corasick/分批查找，避免 O(实体数 × 全文字数) 暴力循环；实现时实测耗时，目标《凡人》增量统计在秒级完成。
   - 纯函数接口（与文件读取解耦）：`count_name_mentions(texts_by_ch, names) -> dict[str, NameFreq]`，`NameFreq` 含 `count`（全书出现次数）、`chapters`（出现过的章号集合或压缩区间/计数），便于单元测试。
2. 频次进入合并器的通道（已拍板选方案 A）：
   - `pipeline.py` 读取 `chapters/` 调用纯函数算好全文提及频次，传给 `merge_entities` 新增的可选关键字参数 `name_freqs=None`。
   - `merge_entities` 本身不碰文件 IO；`name_freqs=None`（如纯单元测试直接传 `batches`）时退化为仅用批次信息与结构字段做判断，频次相关门槛跳过。
3. 簇内主记录选择（`pick_head`）：优先级改为「全文提及频次（按各成员正名在正文的出现次数）> 首现章早 > 出现批次早」；频次数据不可用时保留现有 `_freq` 兜底。`_freq` 内部字段语义保持（或更名为 `_batch_hits` 避免歧义，列入实现细节），不对外暴露到 `atlas/entities.json`（输出前已 `pop`）。

### 4.2 废弃 `desc` 别名桶判定，按证据矩阵决定别名↔正名并簇

删除 `looks_like_alias_bucket` 中的 `owner_name in desc` 分支（整个函数收口替换，不留旧逻辑尾巴）。当某实体的别名 `an` 恰好是另一实体的正名时，按以下证据矩阵处理（同时检查双向：成员簇 `owner` 与正名目标 `target` 两两组合，不只查 `members[0]`）：

| 条件组合 | 是否自动并簇 | 行为 |
|---|---|---|
| `merge_overrides.json` 的 `merge` 白名单显式指定该对 id | 是（最高优先级） | `force=True` 合并，记录 `merge-log` 来源为白名单 |
| `split` 黑名单命中，或双方 `_sources` 有交集（同一批文件中出现，非白名单强制） | 否 | 不并簇，记入 `alias_conflicts`（`reason: "cooccur"`），移除 `allow_cooccur=True` 的绕过 |
| `target` 有独立记载（非空 `attrs`、`power_history`、`lore`、非空 `desc` 且非仅一句指称，或独立 `relations` 端点），或 `target` 正名在全文提及频次 ≥ 其作为别人别名归属频次的阈值 | 否（默认保守） | 不并簇，记入 `alias_conflicts`（`reason: "independent"`） |
| `target` 无独立记载（如纯绰号桶 `desc` 为空或仅「某人的化名/外号」模板句）、无共现，且 `name_freqs` 可用时满足 `target` 正名提及频次明显低于 `owner` 主名频次（阈值常量 `ALIAS_BUCKET_MAX_FREQ_RATIO = 0.1` 收口在 `cluster.py` 或常量模块，初值 `1/10`，实测后可调） | 是（仅限满足全部条件） | 允许并簇，但同样受 `UnionFind` 共现与 `split` 拦截（不再传 `allow_cooccur=True`），记录 `reason: "alias_bucket_evidence"`；`name_freqs` 未提供时保守不自动并簇，只记冲突 |

关于「独立记载」与「desc 为空」的具体判据，收口为单一纯函数 `has_independent_record(rec)`（放在 `record.py`，替代 `looks_like_alias_bucket`）：
- 有非空 `attrs` / `power_history` / `collection` 任一 → 视为独立人物，永不自动当别名桶；
- 有 `desc` 但不含「化名/外号/绰号」等别名桶自述词 → 默认视为独立记载（保守，不误并）；
- 无 `desc` 且无上述字段 → 仅作纯称呼占位桶，仍须通过共现与频次检查才允许自动并簇。

### 4.3 别名↔别名分支与同批/跨批共现检查

- `cluster.py:132-142` 别名↔别名共用非通用别名时直接 `uf.union` 的分支：补上「共享别名是否同时是第三方正名」与频次悬殊检查；若该别名同时是另一正名且频次相差悬殊（如主名 5 万次、别名正名 263 次），别名↔别名分支也不能借此绕开正名冲突检查。
- 共现口径（已定）：**硬否决用 `_sources` 同批文件交集**（恢复对所有自动并簇生效，删除 `allow_cooccur=True` 绕过）；同章原文共现**不作硬否决**——因为主角与化名同章同句提及极常见，把原文同章当硬拦截会误伤真化名；同章共现仅作为诊断信息写入 `alias_conflicts` 的 `cooccur_chapters`（若有）辅助人工裁决。

### 4.4 `merge-log.json` 与诊断信息

- `alias_conflicts` 元素在保留原有 `alias / owner_id / owner_name / owner_first_ch / target_id / target_name / target_first_ch` 字段基础上，新增 `reason`（`cooccur` / `independent` / `frequency_ratio` / `not_bucket`）、`owner_mentions`（可选，全文频次可用时给出）、`target_mentions`（可选）。
- `entities.py` 终端打印的 `split 未生效` 与 `别名跨实体冲突` 提示补充一句原因（如「目标有独立记载或提及频次接近，未按别名桶自动并入」）。

## 5. 影响范围、风险与回滚

- 影响：
  - 代码：`scripts/novel_atlas/merge/record.py`、`scripts/novel_atlas/merge/cluster.py`、`scripts/novel_atlas/merge/entities.py`、（若选方案 A）`scripts/novel_atlas/merge/pipeline.py` 或新增 `merge/frequency.py`；`merge.py` 入口若需传参同步最小改动。
  - 测试：`tests/test_merge.py`（新增复现测试类，顺手将触及的旧别名桶断言迁移到新语义，不批量重写无关测试）。
  - 数据/文档：合并策略属于用户可感知的合并行为变化 → 需同步 `skills/novel-atlas/references/analyze.md` 或 `schema.md` 中关于别名合并/`merge_overrides.json` 的说明（若有提及），运行 `sync_skills.py` 同步 skill 副本，并按仓库规则决定是否升版本（修 bug 性质的小修复可不写 CHANGELOG，若行为契约变化再评估版本）；完成后更新 `bug.md`（若台账有相关条目）。
  - `merge-log.json` 的 `alias_conflicts` 新增字段属于向后兼容增量；需检查 `tests/test_merge_io_contract.py` 或契约测试是否锁定 `merge-log` 键集合，若锁定则按「先改契约再生成」同步更新测试。
- 保持不变：
  - `atlas/entities.json` 实体字段结构不变（不新增顶层频次字段，`pick_head` 用的内部字段输出前剔除）。
  - `merge_overrides.json` 的 `merge` / `split` / `canonical` 格式不变，白名单仍可强制合并任意指定对。
  - 批次 `desc` / `attrs` / `desc_by_ch` 契约不变；已完成的人物档案 `entity_briefs.json` 在重跑 merge 时仍由 `id_map` 重映射保留。
- 主要风险：
  - 风险 1：部分原本正确的「主角绰号桶自动合并」不再自动合并，导致人物卡片碎裂成两张 → 触发条件：绰号桶实体在批次里被抽到了非空 `attrs` 或一句描述 → 发现方式：全量测试 + 对《凡人修仙传》《蛊真人》真实书重跑 merge，比较前后实体数、主要角色列表与 `merge-log` 差异 → 缓解：用 `merge_overrides.json` 白名单显式合并确认的一对，或调整 `has_independent_record` 阈值并记录依据。
  - 风险 2：全文频次统计拖慢 `merge.py` → 触发条件：超大书（千万字级）且别名数极多 → 发现方式：记录耗时对比 → 缓解：用预过滤或单次扫描索引，只对非通用别名与正名计数。
  - 风险 3：化名与真名重名时，频次统计把「韩立化名厉飞雨」的次数算到厉飞雨头上 → 这是频次口径固有噪声 → 缓解：频次只作辅助权重与悬殊比值判断，不作唯一硬否决；硬否决优先靠共现与独立记载。
- 回滚：
  - 代码回滚为单个 commit  revert 即可；
  - 数据侧《凡人修仙传》目前书根 `merge_overrides.json` 已有 `e_lifeiyu + e_lishixiong` 合并、`e_hanli` 与两者 `split` 的正确兜底（原文件已备份在 `.tmp/fanren/merge_overrides.backup.json`），回滚代码不会导致韩立属性再次污染；验证新代码通过后，再决定该书是否保留该兜底（保留无害，优先级最高）。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 复现测试（先红） | 在 `tests/test_merge.py` 新增用例：① `e_han`（正名甲，别名阿丙）、`e_bing`（正名阿丙，`desc="甲的知交"`，`attrs={"性格":"爽直"}`），断言不合并且 `alias_name_conflicts == 1`；② 跨批（不同 `batch-xx.json`）分别出现 `e_han` 与 `e_bing`（`desc` 提甲）也不得自动合并；③ 纯绰号占位桶（无 `attrs`、无独立 `desc`、频次极低且无共现）才允许自动并 | 未改代码前运行新用例失败（复现 bug），确认测试不是空断言 | 通过：新增 `FrequencyTest` / `AliasEvidenceTest` / `HeadFrequencyTest`（覆盖 desc 点名 owner、同批共现、跨批独立记载、占位桶频次证据/无频次/频次接近、关系端点、多 owner 逐一检查、同章诊断字段、主记录频次排序）；旧用例 `test_name_and_alias_cluster_into_one_record` 改为占位桶+频次证据，`test_alias_cluster_does_not_override_head_current_fields` 改用白名单（新语义） |
| 单元 / 契约（后绿） | `python -m unittest tests.test_merge tests.test_merge_io_contract -v` | 全部新用例通过；`AliasNameConflictTest` 原有 3 条用例行为保持或按新契约显式更新；`merge_entities` 输出无 `_freq` 泄漏；`merge-log` 含 `reason` | 通过：`tests.test_merge` / `tests.test_merge_io_contract` 全绿；`alias_merges` 与 `alias_conflicts` 均带 `reason` |
| 全量测试与门禁 | `python -m unittest discover -s tests -v`；`python scripts/sync_docs.py --check`（若改契约常量/文档生成块）；`python scripts/sync_skills.py --check`；`python -m unittest discover -s tests -p test_design_docs.py -v` | 全绿，无文档/ skill 副本漂移，方案门禁通过 | 通过：全量 1124 tests OK；`release_check.py`、CI 契约门禁、样例 `validate` / `build` 通过；`sync_docs --check`、`sync_skills --check`（指纹 `0c7a42ddd39d`）、`sync_version --check`（4.44.0）通过 |
| 真实书回归 | 对 `output/凡人修仙传` 在临时副本目录（不直接破坏现网数据）分别跑「撤掉本次临时兜底前的原始 `merge_overrides`」与「当前 `merge_overrides`」两次 `merge.py`，对比 `e_hanli` 的 `attrs.性格` 与 `merged_ids`；再对 `output/蛊真人` 重跑 merge 对比主角色合并差异 | 不带临时兜底时厉飞雨也不再并入韩立（韩立性格恢复「谨慎、能忍、手段果决」）；`e_lifeiyu` 与 `e_lishixiong` 正确归拢；蛊真人核心人物簇不出现意外碎裂（若有差异逐条列出原因）；merge 记录耗时在可接受范围 | 通过：凡人两种 override 结果一致（1956 实体，韩立性格「谨慎、能忍、手段果决」、职位 None，`e_lifeiyu`+`e_lishixiong` 归拢），merge 约 15.6s（含全文频次统计约 1.1s）；蛊真人 2240→2252 实体、冲突 12→24，8 个旧 `desc` 桶簇改记冲突（方源-常山阴/黑城、凤九歌-幽兰剑师、琅琊地灵-长毛老祖、巨阳仙尊-巨阳仙僵、药皇-南荒仙人、孙名录-玄极子、姚耕-七幻魔仙、四旬子-旬果子/上旬子/中旬子/下旬子，均因目标有独立记载）；核心角色（方源、白凝冰、龙公、红莲魔尊、紫薇仙子、凤金煌等）仍在；炎煌雷泽/黑袍蛊仙簇因频次选主翻成 creature 暴露 ch989 battle 校验错，已在书根 `merge_overrides.json` 追加 canonical `e_yanhuang_leize → e_heipao_guxian` 固定主记录 |
| 构建与校验 | `python scripts/build.py --book "output/凡人修仙传"`、`python scripts/validate.py --book "output/凡人修仙传"` | 构建成功，validate 0 errors（原书既有 warnings 不新增） | 通过：凡人 validate 通过（警告 50，无 error）、build 成功（1956 实体）；蛊真人 validate 通过（警告 195，无 error）、build 成功（2252 实体） |
| 重装验证 | 运行 `python scripts/sync_skills.py` 后，把 `skills/novel-atlas` 复制到临时目录作为新装 skill，跑 `python "<临时skill>/scripts/atlas_map.py" info` 与一次小样例 `merge.py` | 自带脚本可独立运行，合并行为与仓库一致 | 通过：干净安装副本小样例 `merge.py` 正确按共现记冲突（reason `cooccur`，2 实体不误并），`atlas_map.py --book . info` 退出码 0 |

## 7. 决策记录

- 2026-12-27：用户指出韩立性格错误后，已先用 `merge_overrides.json`（`merge: [["e_lifeiyu","e_lishixiong"]]`、`split: e_hanli 对 e_lifeiyu/e_lishixiong`）修好《凡人修仙传》数据并重建页面（韩立性格恢复为「谨慎、能忍、手段果决」）；此属数据兜底，尚未改任何代码。
- 2026-12-27：用户批注质疑「只要 `desc` 提到主人物名字就判为别名桶」，明确提出「主人物名字应该按照小说中被提及的次数进行推算」→ 已确认方向：主称呼识别引入全文提及频次，废弃 `desc` 是否含主人物名的判据。
- 2026-12-27：用户两次强调「别直接改代码，先说方案」，随后确认「可以按照这个写wip吧」→ 已确认边界：本轮只产出 WIP 方案，不进入编码；此前给出的方案主干（全文提及频次 + 共现/独立记载 + 复现测试先行）获用户认可。
- 2026-12-27（grill 第 1 轮，用户逐项拍板）：
  1. **全文频次传入方式**：选方案 A——`pipeline.py` 读 `chapters/` 统计，`merge_entities` 新增可选参数 `name_freqs=None`，纯函数不碰文件 IO。放弃方案 B（合并函数自读 `chapters_dir`），理由：耦合 IO、单测需建临时目录。
  2. **「别名桶」自动并簇尺度**：选保守口径——目标有非空 `attrs` / `power_history` / 非模板自述 `desc` 即视为独立人物，只报冲突不自动并；仅无独立记载、无共现且频次悬殊的占位桶自动并。放弃「最严：别名↔正名一律不自动并」，理由：保留无记载绰号占位桶的自动清理，减少人工补白名单成本。
  3. **频次权重**：选「作门槛之一」——用于 `pick_head` 主称呼排序与允许自动并簇的悬殊比值门槛（初值 1/10，且 `name_freqs` 缺失时保守不自动并）；放弃「作硬性比例线单独一票否决」，理由：避免主角常用化名提及次数高时被一刀切误伤。
  4. 共现硬拦截口径同步明确为：恢复 `_sources` 同批交集对所有自动并簇生效（删 `allow_cooccur=True`），原文同章共现仅作诊断记录、不作硬否决。
- 2026-12-27：实现完成，按仓库发布惯例同步版本 `4.43.0 → 4.44.0` 与 `CHANGELOG.md`；`merge-log` 的 `alias_merges` 也补充 `reason`（`shared_alias` / `alias_bucket_evidence` / `whitelist`）。真实书回归发现 `炎煌雷泽`/`黑袍蛊仙` 混类型簇在新主记录选择下翻成 creature 导致 ch989 battle 校验错，已用 `蛊真人/merge_overrides.json` 的 canonical 固定主记录（不改批次与契约）。
