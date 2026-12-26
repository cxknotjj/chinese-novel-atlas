# 声明式属性键治理与按章快照：去重、移除临时键、防剧透展示

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-26 |
| 所属模块 | scripts |
| 需求来源 | 用户 2026-12-26 对话原话（见第 1 节） |

## 1. 原始诉求

> 看看能不能对这些信息都添加一个ch的字段，用来记录这个属性首次出现是在什么时候，也方便根据阅读进度展示。在查看之后再查找下有没有其他类似的属性也可以用这个方法。
> 补完快照效果如何
> 修为状态 / 处境 · 火灵力月余溃散 / 计划 · 苦修入大圆满后凝结元婴 / 伪装 · 炼气期十层散修制符师 / 表面修为 / 状态 / 修炼 / 当前身份 / 飞灵族阶位 · 高阶灵将 / 本命法宝 · 金雷竹 / 变身 · 五色孔雀 这种字段就没必要存在，宗门 · 和门派属于一个字段，重合了，按照进度保留最新的即可，至于别的就按照同键新值覆盖旧值。为什么会有这么多字段，告诉我他们的产生逻辑是什么
> 既然是自定义字段的话，那怎么确保这些过期字段被移除，重复字段被归并。
> 临时键有什么用
> 按照1，然后结合上边的，生成方案文档

背景：用户想让百科详情的 `attrs` 按阅读进度展示。评估发现 `attrs` 是自由键值对象、merge 只增不删，导致全书 488 个不同键（328 个只出现 1–2 批），韩立一人攒了 29 项，且 ch1 就暴露「身份：青元宫之主 / 修为：大乘」等全书视角内容。用户先要求补 `attrs_by_ch` 快照（方案 1：写清清理规则与精度边界），并明确三条清理口径：① 删上列临时键；② 宗门与门派合并、按进度保留最新；③ 其余同键新值覆盖旧值。随后追问「既然是自定义字段怎么确保过期被移除、重复被归并」，要求把治理做成**声明驱动、可复现**的机制，而非一次性脚本。

## 2. 目标与边界

**目标**

- 用一份书级声明 `attrs.rules.json` 定义规范键表（规范键 + `aliases` + `kind`）与废弃键，merge 阶段据此**归并重复键、移除临时/废弃键**，重跑 `merge.py` 字节一致、可复现。
- 在 `entities[]` 上生成 `attrs_by_ch`（章号 → 该章可知的属性快照），每个节点存「截至该章每个规范键的最新值」，让 `cutoff.py::_text_at` 与前端 `00-foundation.js::textAt` 直接按阅读进度展示，无需改渲染。
- 抽取端（batch 模板 + `lint_batch`）对**所有实体**的 `attrs` 键做声明校验，从源头抑制新同义键/一次性键增生。
- 提供长尾候选的自动统计（疑似同义键 / 疑似临时键）供人工确认入声明，不靠人肉翻 488 个键。

**非目标**

- 不改 `entity_mentions` / `entity_briefs` / `desc_by_ch`（生平纯概要契约保持 4.39.0 不变）。
- 不引入后端或实时生成；不预生成全书实体。
- 不把临时键另立为带 `ch` 的「状态轨迹」时间线（用户已判定临时键不必存在于 `attrs`；其分析价值仍留在章节摘要与生平证据包中）。
- 不改实体 `group` / `parent` 的按章展示（势力树与图谱裁剪契约不变）。
- 不追求精确章号；精度边界为批次区间（10 章粒度），见第 4 节。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| 属性键高度长尾 | 扫 245 个 `out/batch-*.json`：488 个不同键，仅 5 个出现 ≥100 批（身份 1336、修为 1246、所属 150、用途 102、阵营 101），328 个仅 1–2 批 | 抽取端自由命名 + merge 只累加，无键表约束 |
| merge 只增不删 | `merge/record.py::absorb()` 用 `cur.setdefault("attrs", {}).update(e["attrs"])`；新键追加、旧键永不删、近义键不合并 | 所有批次出现过的键都沉淀到最终实体 |
| 用户点名的临时键多为一次性 | 修为状态 2 批/1 实体、计划 2 批/1、伪装 4 批/1、修炼 1 批/1、变身 1 批/1、当前身份 2 批/1、处境 18 批/11、状态 79 批/59 | 都是「某章区间当下状态」，记在全书视角的 `attrs` 里会与当前值矛盾 |
| 宗门/门派重复 | 宗门 65 批/39 实体、门派 12 批/12 实体；另有「所属」150 批/138 实体（含地理/驻地归属） | 同义组织键未归一；「所属」语义更宽，不并入 |
| 陈旧值矛盾 | 韩立落盘 `修为=大乘` 与 `修为状态=被封印，表象筑基中期` 并存；ch2411 快照里 `门派=黄枫谷`、`修为状态` 等旧值残留 | 裸键值丢时间维度，累积快照会把废弃键永久留下 |
| 按进度展示机制已存在 | `contracts.py` 声明 `attrs_by_ch`/`attrs_safe`/`desc_safe`/`desc_by_ch`/`lore_by_ch`；`cutoff.py::_text_at` 与 `00-foundation.js::textAt` 已按 `*_by_ch` 取 ≤cutoff 最新快照 | 无需新增字段或改前端，填数据即可生效 |
| 图鉴字段归一是现成先例 | `collections.py::apply_declaration()` 用 `fields[].aliases` 把旧键归一到规范键；`lint.py` 对图鉴条目报 `collection_attrs_undeclared` | 别名归一与键校验可复用，只需扩展到普通实体 |
| 真实书快照成本小 | 1909 实体合成快照全量 ~0.15 MB / 差分 ~0.09 MB；对比 `entities.json` 1.14 MB、单文件 `index.html` 7.2 MB | 增量约 2%，可接受 |
| 韩立无安全层 | `e_hanli` 无 `attrs_safe`/`attrs_by_ch`/`desc_safe`，仅 `desc_by_ch` 有 `50`/`100` | 任何进度下详情都显示全书视角 29 项并打「简介含全书信息」徽标 |

事实与推断：临时键在**分析/生成阶段**有价值（处境、计划、伪装是「这 50 章经历了什么」的素材，`brief.py pack` 会临时聚合），但这是推断其用途，不影响从 `attrs` 移除的决定；移除不删批次原文，证据包仍可读。

## 4. 方案

分三层把「确保」做成确定性流程，规则全部落在书级声明文件，重跑 `merge.py` 可复现。

### 4.1 声明文件 `attrs.rules.json`（书根，schema `attrs-rules/1`）

```json
{
  "schema": "attrs-rules/1",
  "canon": [
    {"key": "门派", "aliases": ["宗门"], "kind": "stable"},
    {"key": "修为", "aliases": ["境界"], "kind": "stable"},
    {"key": "身份", "kind": "stable"}
  ],
  "transient": ["处境", "计划", "伪装", "修为状态", "表面修为", "状态", "修炼",
                "当前身份", "飞灵族阶位", "本命法宝", "变身"],
  "drop": []
}
```

- `canon[].key` 为规范键；`aliases` 为归一到该键的旧键/同义键；`kind` 取 `stable`（稳定属性，进 `attrs_by_ch`）或 `transient`（临时快照，仅保留在批次证据、merge 时从 `attrs` 移除）。
- `transient` 为一次性临时键黑名单，直接剔除；`drop` 为彻底废弃键（不进任何输出）。
- 未在声明里的键（`canon` / `aliases` / `transient` / `drop` / `GENERIC_ATTR_KEYS` 之外）：merge 阶段默认保留（向后兼容现有自由字段），`lint_batch.py` 报 `attrs_key_undeclared`（warning）提示补声明；声明 `strict: true` 时 merge 直接剔除未声明键（lint 仍为 warning，避免同一错误码跨等级）。
- 与 `collections.json` 的关系：图鉴条目的 `fields[].aliases` 仍由 `apply_declaration()` 归一；`attrs.rules.json` 是**全域**键归一，作用在 `merge/record.py::absorb()` 之前的键规范化步骤，两者互不冲突。

### 4.2 数据流与改动点

1. **键规范化（新增 `scripts/novel_atlas/attrs_rules.py`）**：`load_rules(root) -> rules or None`、`clean_attrs(attrs, rules, strict=False)`、`clean_batches(batches, rules)`、`derive_attrs_by_ch(batches, rules, id_resolver)`、`attach_attrs_by_ch(...)`、`suggest_candidates(batches)`。纯函数、无副作用、可单测。
2. **merge 阶段（`merge/pipeline.py`）**：
   - 读入书根 `attrs.rules.json`；在批次进入 `absorb()` 前用 `clean_batches()` 把每个实体的 `attrs` / `attrs_safe` 按 `alias_map` 归一到规范键并剔除 `transient` / `drop` 键（同键多别名时规范键优先）。
   - 归并后 `attrs` 只含规范键与通用键，同键新值覆盖旧值（沿用 `absorb()` 的 `update()` 语义），临时键与废弃键被剔除。
   - `attrs_by_ch` 由合并前批次副本（`copy.deepcopy`，避免 `absorb()` 就地改写早期快照）派生：按批次顺序扫，每批取该实体在该批的 `first_ch`（落在该批章节区间内）或批次起始章作键，累积「规范键 → 当前最新值」快照，仅当快照相对上一节点有变化才记一个节点；每个节点存**全量当前值**（不是历史并集），并把最终 `attrs` 对齐为最新快照，与 `textAt` 的「取 ≤cutoff 最大键的整个对象」语义精确对齐。
3. **抽取端（`scripts/batch_template.md`、`scripts/novel_atlas/lint.py`、`scripts/catalog.py`）**：
   - 模板硬规则 9 声明 `attrs` 只写规范键或别名；`catalog.py` 在有声明时把「属性键约定」（别名归一 + 临时键名单）附在「已登场实体目录」末尾，随 `{{CATALOG}}` 注入模板上下文。
   - `lint.py` 对**所有实体**（不再只限图鉴条目）校验 `attrs` / `attrs_safe` 键，未声明报 `attrs_key_undeclared`（warning）。
4. **长尾候选自动统计（`attrs_rules.py::suggest_candidates`）**：统计键出现批次数、涉及实体数与取值重合度，输出疑似临时键（≤2 批且 ≤2 实体）与疑似同义键（取值交集 ≥2 且占较小集合 ≥50%）供人工确认后写入声明。
5. **前端与投影**：零改动。`cutoff.py::_text_at`、`00-foundation.js::textAt` 已按 `attrs_by_ch` 取最新快照；`20-graph-interaction.js` 渲染 `e.attrs`（投影结果）不变。

### 4.3 精度边界

- 批次文件 `out/batch-*.json` 每批覆盖 10 章、实体在批内带 `first_ch`，属性值多为概括词而非逐字原文，无法靠字符串匹配在 2443 个 `chapters/ch-NNNN.txt` 里精确定位到具体章。
- 因此 `attrs_by_ch` 的章号是**批次区间下界（10 章粒度）的近似值**，不是属性首次出现的精确章。文档与 `attributes` 契约注明此精度；不为了精确章重跑全书标注。
- 「按进度保留最新的」：同一规范键在后续批次有新值即覆盖；旧值不回退，但被新值替代后不再出现在快照里。用户举例的「宗门/门派」归一到「门派」并取最新值。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| 治本方式 | 声明驱动的规范键表 + merge 归一/剔除 + 抽取端校验 | 用户问「怎么确保」；死键表无法跨书复现，声明文件可复现、可审阅 | 一次性脚本改数据；穷举 488 键黑名单 |
| 快照形态 | `attrs_by_ch`：章号 → 全量当前值快照（同键覆盖） | 与 `textAt` 语义精确对齐，天然无陈旧键残留 | 每键单 `ch`（二义：键首现 vs 值首现）；历史累积并集（留陈旧值） |
| 临时键处置 | 从 `attrs` 移除；分析价值留在批次证据包 | 用户明确「这种字段就没必要存在」；裸键值丢时间维度后与当前值矛盾 | 带 `ch` 另立「状态轨迹」时间线（非本期，用户未要求） |
| 宗门/门派 | 归一到「门派」，取最新；「所属」不并入 | 用户明确二者重合；「所属」含地理/驻地归属，并入会污染门派字段 | 把「所属」一并归一 |
| 精度 | 批次区间 10 章粒度近似 | 属性是概括词、无逐字原文可定位；成本小（~2%） | 重跑模型标注精确章（成本高）；假装精确 |
| 与图鉴声明关系 | 图鉴字段先归一，全域 `attrs.rules.json` 后归一 | 复用现成 `apply_declaration()` 别名机制，两者作用不同集合 | 合并进 `collections.json`（职责混杂，无声明书时失效） |
| 兼容 | 无声明书的书行为完全不变；有声明才启用归一/剔除 | 保证既有书与 skill 无回归 | 强制所有书都必须提供声明 |

## 5. 影响范围、风险与回滚

- 影响：新增 `scripts/novel_atlas/attrs_rules.py`；改 `scripts/novel_atlas/merge/pipeline.py`、`merge/record.py`、`lint.py`、`scripts/batch_template.md`、`scripts/novel_atlas/contracts.py`（`attrs_by_ch` 声明与精度说明）；书根新增 `attrs.rules.json`；测试 `tests/test_attrs_rules.py` 及现有 lint/merge 相关测试；同步副本 `skills/novel-atlas/` 与文档（`references/schema.md` 生成块、`references/cli-contract.md` 等按需）。
- 保持不变：`entity_mentions`/`entity_briefs`/`desc_by_ch`、三区折叠、生平纯概要契约、`cutoff.py` 与前端 `textAt` 的实现（仅消费数据）、`group`/`parent` 势力树与图谱裁剪、无 `attrs.rules.json` 的书。
- 主要风险：
  - 别名归一误伤（如把「境界」并入「修为」但某书「境界」另有所指）→ 声明按书审校、归一前列出命中清单、`strict` 默认 warning 不阻塞。
  - 临时键黑名单误伤真稀有属性 → 声明 `transient` 逐条人工确认，频次统计只作候选。
  - `attrs_by_ch` 章号为近似值 → 契约注明精度，不用于需要精确章的场景。
  - 图鉴字段与全域规则双重归一冲突 → 先图鉴后全域、按确定顺序，`attrs.rules.json` 不覆盖图鉴 `required`/`enum` 字段的规范键。
- 回滚：回退对应 commit；`attrs.rules.json` 是书根输入，删除或移走即回到无声明行为；`attrs_by_ch` 由 merge 派生，重跑 `merge.py` 可重建或清除。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 单元 / 契约 | `python -m unittest tests.test_attrs_rules tests.test_diagnostics tests.test_contract_docs tests.test_collections tests.test_merge tests.test_lint_batch_cli tests.test_entity_briefs tests.test_reader_cut_js -q` | 别名归一、临时键剔除、快照同键覆盖、无声明书行为不变、lint 校验、候选统计、双端投影一致 | 通过：`tests.test_attrs_rules` Ran 22 tests OK（含 Node 对 `textAt`/`cutForReader` 的 `attrs_by_ch` 选快照一致性）；相关 8 组共 119 项通过 |
| 全量与发布门禁 | `python -m unittest discover -s tests -q`；`release_check.py`；`sync_version.py --check`；`sync_skills.py --check`；`sync_docs.py --check`；`tests/test_design_docs.py` | 全绿、版本与 skill 同步 | 通过：Ran 1103 tests OK；`sync_version --check` 4.40.0、`sync_docs --check` OK、`sync_skills --check` 指纹 `e723f45910b7`、`release_check` OK、`test_design_docs` OK |
| 真实书回归 | 书根写 `attrs.rules.json`（475 规范键 / 11 临时键 / `宗门→门派`、`境界→修为`）→ 新装 4.40.0 skill 跑 `lint_batch.py --all`、`merge.py`、`validate.py`、`build.py` single + link | 0 error；韩立 29 项降到规范键集合、无临时键、宗门/门派归一为「门派」；`attrs_by_ch` 生成且无陈旧键；无声明书对比字节不变 | 通过：`lint --all` 0 error（375 既有 warning，`attrs_key_undeclared` 0）；`merge` 1711 个实体挂 `attrs_by_ch`（共 2802 节点，快照 JSON 0.15 MB）；韩立 attrs 29→16、无临时键、`门派=落云宗`、`attrs_by_ch` 89 节点且末节点与 `attrs` 一致；`validate` 通过（67 警告）；`build` single 7295.0 KB / link 634.2 KB；无声明书行为由 `tests.test_attrs_rules` 覆盖不变 |
| 真实渲染 | 无头 Chrome 打开重建页，搜索韩立拖动阅读进度（ch10 / ch300 / ch900 / ch2411） | 属性随进度逐项解锁、无「修为=大乘」与「修为状态=筑基中期」并存、「简介含全书信息」徽标消失；控制台 0 异常 | 通过：ch10 仅 `身份/所修` 2 项、ch300 8 项（门派=黄枫谷）、ch900 13 项（身份=落云宗长老/修为=元婴中期/门派=落云宗）、ch2411 16 项（身份=青元宫之主/修为=大乘/所在=魔界幻夜城）；无「含全书信息」徽标；控制台 0 异常；截图 `.tmp/wip1-sample/attrs-progress-2411.png` 肉眼确认 |

## 7. 决策记录

- 2026-12-26：用户要求补 `attrs_by_ch` 快照并按「方案 1」写清清理规则与精度边界，同时明确三条清理口径（删临时键、宗门/门派合并取最新、其余同键新值覆盖旧值）。
- 2026-12-26：查证产生逻辑——`attrs` 自由键值无键表、merge `absorb()` 只增不删，致 488 键长尾（328 键仅 1–2 批）与陈旧值矛盾；用户点名临时键均为一次性状态快照。
- 2026-12-26：确认按进度展示机制（`attrs_by_ch`/`textAt`）已存在，无需改前端；快照成本 ~0.15 MB（约 2%）；精度取批次区间 10 章下界，不追精确章。
- 2026-12-26：用户追问「自定义字段怎么确保过期移除、重复归并」，确定为声明驱动的三层机制（声明表 + 抽取端校验 + merge 归一/剔除），长尾候选自动统计供人工确认；「所属」不并入「门派」；临时键仅从 `attrs` 移除、不另立时间线。
- 2026-12-26 实现记录：`attrs.rules.json` 示例里 `表面修为` / `当前身份` 按用户口径归入 `transient`（不是别名）；别名归一采用「规范键优先」（与图鉴一致）；`境界` 作为 `修为` 的别名一并归一。
- 2026-12-26 实现偏离：`strict` 不把 lint 的 `attrs_key_undeclared` 升级为 error（同一错误码在 `diagnostics.CODES` 只能登记一个等级），改为 `strict: true` 时 merge 直接剔除未声明键、lint 保持 warning；`attrs_by_ch` 从合并前批次深拷贝派生（`merge_entities` 的 `absorb()` 会就地改写批次 attrs，否则早期快照被后批新值覆盖）；规则摘要挂在 `catalog.py` 的「已登场实体目录」末尾随 `{{CATALOG}}` 注入，不新增模板占位符；真实书 `attrs.rules.json` 用当前 475 个非临时键作为基线 canon（避免存量数据大量未声明警告），后续新增键才会触发提示。
