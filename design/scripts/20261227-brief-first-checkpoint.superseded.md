# 为首个检查点之前的简介补首现检查点

> 本方案已于 2026-12-27 被 `design/scripts/20261227-analysis-first-brief.active.md` 替代：首现检查点改由分析期 `out/briefs-NN.json` 产出，后置 `brief.py` 不再生成单章首现检查点；滚动窗口对齐与存量 19 个首现检查点保留。本文件保留历史记录。

| 项 | 内容 |
|---|---|
| 状态 | SUPERSEDED |
| 创建日期 | 2026-12-27 |
| 所属模块 | scripts |
| 需求来源 | 用户 2026-12-27 原话：「将首个检查点之前的简介显示用首个检查点来显示。」 |

## 1. 原始诉求

> 将首个检查点之前的简介显示用首个检查点来显示。

4.45.0 取消 `desc_by_ch` 后，有生平检查点的实体在投影时简介取「`entity_briefs` 中 `ch ≤ cutoff` 的最后一条 `summary`」；cutoff 早于该实体第一条检查点时简介为空串（安全态）。用户希望消除这段空白。直接拿未来第一条检查点的概要来填会提前泄露未来章节内容（见第 3 节实测差距），用户在 grill 中选定「补首现检查点」：在每个有生平的角色首次登场章补一条只依据 ≤ 该章证据的短概要，作为真正的首个检查点。

## 2. 目标与边界

**目标**

- 有生平检查点的实体，从首次登场章起就有非空简介：首个检查点固定在首次登场章（`window = [first_ch, first_ch]`），之后仍按既有 50 章窗口滚动；投影逻辑不改，自动取 ≤ cutoff 的最后一条概要。
- 首现检查点只写首次登场时读者已知的信息（依据该章原文与章摘要），不写后续剧情；`coords` 指向该章真实段落。
- `brief.py pack` 在上一检查点是首现检查点（单章窗口）时，下一窗口仍按 50 章对齐计算，不因 `prev.ch + 1` 破坏既有滚动流程。
- 修正存量书里明显错误的 `first_ch`（部分角色被记成 1，导致登场前就可见且首现检查点无从落位）。
- 凡人修仙传、蛊真人的现有生平角色补齐首现检查点；前端模板与投影逻辑零改动。

**非目标**

- 不改 50 章常规检查点契约、`entity_briefs` 切片结构、生平时间轴渲染与 `desc` 取最近概要的规则。
- 不为无生平的实体补生平（882 个无生平实体仍退回全书 `desc` + `unbounded`）。
- 不新增 `desc_by_ch` 或任何按进度简介存储。
- 不系统性治理所有 `first_ch` 噪声（只修本次有生平且首次登场章明显错误的角色）。
- 不改 `attrs_by_ch`、`lore_by_ch`。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| 首个检查点前简介为空 | `cutoff.py::filter_data` 与 `template/86-entitybriefs.feature.js::applyBriefDesc` 对有生平实体取 `ch ≤ cutoff` 最后一条概要，找不到时写空串 | 4.45.0 的安全态；空窗等于 `first_ch .. 首检查点-1` |
| 空窗可能很长 | 凡人：韩立 `first_ch=1` 首检查点 50；李化元 174→200；元瑶 375→400；青元子 379→1400；冰凤 1086→1100；蛊真人：紫薇仙子 1→1100 等 | 直接显示未来首检查点会剧透数百到上千章，必须补首现检查点而不是提前显示 |
| 部分 `first_ch` 明显错误 | 凡人：南宫婉记录为 1（首次出现 ch182 白衣少女、ch209 才报名）、银月 1（ch614 白狐/少妇、615 报名）、紫灵仙子 1（ch403）、大衍神君 1（ch798）；蛊真人：方正 1（ch2）、凤金煌 1（ch365）、凤九歌 1（ch406）、黑楼兰 1（ch427）、巨阳仙尊 1（ch426）、紫薇仙子 1（ch1052）；原始批次记录里也有 `first_ch=1` / `63` 等噪声（merge 取 min） | 不在登场章补首现检查点就无法安全消除空白；这些角色的 `first_ch` 需按原文首次出现修正 |
| 首现检查点现有校验可通过 | `briefs/core.py::validate_checkpoints`：`boundary_ok` 要求 `window[1] == ch`、`size = window[1]-window[0]+1`、`ch % size == 0`；`window=[first_ch, first_ch]` 时 `size=1` 恒整除 | 无需放宽校验；`[first_ch, first_ch]` 是合法检查点 |
| `build_pack` 只按 `prev.ch + 1` 算窗口 | `briefs/core.py::build_pack`：`w_from = (prev["ch"] + 1) if prev else max(1, up_to - window + 1)`；加入 ch=1 首现检查点后 `--up-to 50` 会得到 `[2,50]`（size 49，`50 % 49 != 0`，不是检查点）；ch=379 首现后 `--up-to 400` 得到 `[380,400]`（size 21，非法） | 必须让首现检查点后的下一窗口回到 50 章对齐窗口，否则后续滚动生成失效 |
| 多数生平角色无 `entity_mentions` | 凡人 10 个生平角色里只有韩立、墨大夫、南宫婉有提及行；其余 7 个 `pack` 在登场章 passages 为空，只有章摘要 | 首现概要需依据登场章原文（`chapters/`）人工/agent 撰写；`coords` 校验只查坐标语法与 ≤ ch，不要求命中 mentions |

事实与推断：`new_entities` 的首次出现章与原文首次点名基本一致（凡人 10 个角色逐章核对过登场段落），可作为修正 `first_ch` 与确定首现章的交叉证据；`first_ch` 的批次噪声属既有数据问题，本次只修有生平角色，避免扩大迁移面。

## 4. 方案

改动分三层：给 `build_pack` 补首现检查点后的窗口对齐；给两本真实书补齐 19 个生平角色的首现检查点并修正错误 `first_ch`；文档说明新规则。投影与前端不改。

1. **滚动窗口对齐（`scripts/novel_atlas/briefs/core.py`）**
   - `build_pack` 判定 `prev` 是否首现检查点：`window == [prev.ch, prev.ch]`（单章窗口）。若是，下一窗口按常规 50 章对齐计算：`w_from = max(1, up_to - window + 1)`，`previous` 仍带上首现概要；否则保持 `prev.ch + 1`。
   - `validate_checkpoints` 不变（`window=[first_ch, first_ch]` 合法）。
2. **数据：首现检查点**
   - 为凡人 10 个、蛊真人 9 个有生平的角色各补一条 `{entity, ch: 登场章, window: [登场章, 登场章], summary, coords}`，通过 `brief.py apply` 校验并原子写回书根 `entity_briefs.json` 与 `atlas/entity_briefs.json`。
   - 概要只依据登场章原文/章摘要，写「初登场是谁/在做什么」的短句，不含后续剧情；`coords` 取登场章对应段落。
   - 首现章与现有首检查点之间仍保留原检查点（不合并、不重写）。
3. **数据：修正明显错误的 `first_ch`**
   - 凡人：南宫婉 1→182、银月 1→614、紫灵仙子 1→403、大衍神君 1→798。
   - 蛊真人：方正 1→2、凤金煌 1→365、凤九歌 1→406、黑楼兰 1→427、巨阳仙尊 1→426、紫薇仙子 1→1052。
   - 依据为原文首次出现段落与 `chapters.json` 的 `new_entities` 交叉核对；同步修原始批次里对应实体的 `first_ch` 并重跑 merge，避免下次 merge 回退（若批次修复影响面过大则在方案中记偏离并保留 atlas 修正）。
4. **文档与版本**
   - `skills/novel-atlas/references/brief.md`：首个检查点固定在首次登场章（`--up-to <first_ch> --window 1`，`window=[first_ch, first_ch]`），之后按 50 章滚动；简介从此不再有首检查点前空窗。
   - `schema.md` / `docs/功能文档.md` / `docs/ARCHITECTURE.md` 按需同步；`CHANGELOG.md` 与 `VERSION` 按当前版本递增。
5. **投影与前端**
   - 不改 `cutoff.py` / `86-entitybriefs.feature.js` / `00-foundation.js`；数据补齐后现有「取 ≤cutoff 最后一条概要」自动生效。测试锁定「cutoff = first_ch 时显示首现概要、首现前实体不可见」。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| 首个检查点之前怎么显示 | 在首次登场章补一条首现检查点（`window=[first_ch, first_ch]`） | 用户 grill 选定；既不空白也不剧透，且不改投影契约 | 直接显示未来首检查点（提前泄露数百至上千章）；只显示占位（卡片无简介） |
| 首现检查点窗口 | 单章 `[first_ch, first_ch]` | 只依据登场章证据；现有 `size=1` 边界校验天然通过；时间轴显示「第 N 章」 | `[1, first_ch]`（证据相同但窗口语义含糊） |
| 后续滚动窗口 | 首现检查点后回到 50 章对齐（忽略 `prev.ch+1`） | 保持现有 50 章检查点边界与 `ch % size == 0` 校验；避免首现章非 50 倍数时后续 pack 失效 | 按 `prev.ch+1` 连续切分（窗口 21/49 章等，校验不过） |
| 错误 `first_ch` | 只修有生平且明显错误的 10 个角色（凡人 4、蛊真人 6），按原文首次出现章 | 首现检查点要落在真实登场章；全量 249 条 `first_ch` 噪声另行治理 | 全量修 `first_ch`（超出本次范围）；不改 `first_ch` 只在 `first_ch=1` 写假首现概要（不真实） |
| 无 `entity_mentions` 的角色怎么取证 | 读登场章原文/章摘要写短概要，`coords` 仍写该章段落号 | `apply` 只校验坐标语法与 ≤ ch；7/10 凡人角色无 mentions | 扩展提及索引（成本高，非本次目标） |
| 投影是否改 | 不改 | 数据补齐后现有逻辑即取到首现概要 | 为空白加前端占位或改规则 |

## 5. 影响范围、风险与回滚

- 影响：`scripts/novel_atlas/briefs/core.py`、`tests/test_entity_briefs.py`、`skills/novel-atlas/references/brief.md` 与同步副本、`schema.md` / `docs/功能文档.md` / `docs/ARCHITECTURE.md` / `CHANGELOG.md` / `VERSION`；数据侧 `output/凡人修仙传`、`output/蛊真人` 的书根 `entity_briefs.json`、`atlas/entities.json`、`atlas/entity_briefs.json`、`atlas/manifest.json` 与页面，以及 `demo/`。
- 保持不变：投影逻辑（`cutoff.py` / `filter_data` 与 `86-entitybriefs.feature.js::applyBriefDesc`）、50 章常规检查点、`attrs_by_ch`、无生平实体的 `desc` + `unbounded`、`desc_by_ch` 的移除。
- 主要风险：
  - 首现概要误写后续剧情 → 只读登场章原文/章摘要；写完逐条对照原文，运行 `validate.py` 剧透措辞检查。
  - 修正 `first_ch` 改变角色在早进度的可见性（如南宫婉 ch1–181 不再出现）→ 这是修正；检查 `audit`/`validate` 关系与图谱警告无新增错误。
  - 重跑 merge 回退 `first_ch` → 优先同步修原始批次；若不可行在方案记录偏离并至少保证当前 atlas 与页面正确。
  - 首现检查点与现有首检查点重叠（如 大衍神君 798 与 800、黑楼兰 427 与 450）→ 合法，投影按章取最近一条；测试覆盖。
- 回滚：回退代码提交；数据侧从书根 `entity_briefs.json` 删除首现检查点并重跑 merge（或恢复备份），`first_ch` 恢复原值。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 单元 / 契约（先红后绿） | `python -m unittest tests.test_entity_briefs tests.test_entity_briefs_web -v`；新增 `test_pack_after_first_appearance_checkpoint_aligns_next_window`、`test_first_appearance_checkpoint_passes`、`test_first_checkpoint_fills_desc_from_first_appearance`、`test_first_checkpoint_desc_matches_python_at_first_appearance` | 首现检查点通过校验；首现后 `pack` 下一窗口回到 50 章对齐；Python/JS 在 cutoff=首现章显示首现概要、首现前实体不可见 | 通过（先红：`[2,50] != [1,50]`；实现 `build_pack` 对齐后 62 个相关测试全绿） |
| 真实书回归 | 凡人 / 蛊真人补齐 19 个首现检查点、修正 10 个 `first_ch` 与对应原始批次记录后重跑 `merge.py`；逐角色 `filter_data` 与 `brief.py show` 核对；`validate.py` / `audit` | 每个生平角色首检查点 = `first_ch`、窗口 `[first_ch, first_ch]`；首现前实体不可见、首现起简介非空且 `safe`；无错误 | 通过。两本书 19/19 角色 `aligned=True desc_ok=True hidden_before=True`；merge 仅改目标 `first_ch` 与 3 个 `attrs_by_ch` 键（值不变）；凡人 `validate` 0 错误 94 警告（与 4.45.0 基线一致）、`audit` 0 错误 8 警告；蛊真人 `validate` 0 错误 |
| 真实渲染 | 重建两本书页面与 `demo/`，无头 Chrome 打开 `demo/index.html?cutoff=N`（1/5/182/379/403/614/798/1086），核对 9 个代表角色的可见性、`_text_safety.desc` 与简介文本 | 首现前不可见；首现起简介为对应首现概要且 state=safe；无控制台异常 | 通过。cutoff=1 仅韩立可见且显示首现概要；cutoff=5 墨大夫、182 南宫婉、379 元瑶/青元子、403 紫灵仙子、614 银月、798 大衍神君、1086 冰凤均按首现章出现并显示各自首现概要；`exceptions: []`、`consoleErrors: []` |
| 全量与发布门禁 | `python -m unittest discover -s tests -q`；`release_check.py`；`sync_version.py --check`、`sync_skills.py --check`、`sync_docs.py --check`；`output/fictional` `validate.py` / `build.py --out build-check`；`pack_skill.py` 打包解压后跑 `brief.py --help` 与 `validate.py` | 全绿、版本与 skill 同步、新装 skill 可用 | 通过。全量 1128 tests OK；`release_check.py` 通过 4.46.0；三份 `--check` 全 OK（指纹 `1f94c45505bf`）；样例书 `validate` 2 警告、`build` 成功；新装 skill 打包 1.95 MB / 解压 3.20 MiB，`brief.py --help` 与 `validate.py` 可用 |

## 7. 决策记录

- 2026-12-27：用户提出「将首个检查点之前的简介显示用首个检查点来显示」。核查发现直接显示未来首检查点会提前泄露大量剧情（青元子 379→1400、银月 1→650 等），提供三个选项。
- 2026-12-27 grill（1 问）：首个检查点之前怎么显示 → 用户选择 **补首现检查点（推荐）**：在有生平的角色 `first_ch` 补一条只依据 ≤ `first_ch` 证据的短概要作为真正的首个检查点；放弃「按字面直接用首个检查点」（剧透）与「只显示占位」（无简介文字）。
- 2026-12-27：实现前核查发现 10 个凡人/9 个蛊真人生平角色中多个 `first_ch` 被记成 1（实际登场远晚），且 7/10 凡人角色无 `entity_mentions`；记入第 3 节，作为修正 `first_ch` 与直接读登场章原文写概要的依据。
- 2026-12-27（实现偏离）：为避免下次 merge 回退 `first_ch`，同步修正了原始 `out/batch-*.json` 中这 10 个目标实体的 `first_ch` 噪声（凡人 47 文件 55 条、蛊真人 53 文件 82 条），再重跑 `merge.py`；diff 仅影响目标 `first_ch` 与 3 个 `attrs_by_ch` 键（值不变）。
- 2026-12-27（实现偏离）：大衍神君修正 `first_ch` 为 798 后，原有 6 条 250–750 的旧检查点早于首次登场且内容实为韩立修习大衍诀，已从书根 `entity_briefs.json` 删除并重跑 merge，避免投影携带提前检查点。
