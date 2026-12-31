# 按阅读进度生成人物生平与完整版介绍（可选）

> 本文件是 `novel-atlas` 的按需参考，配合「拆书」或已拆好的书使用；公共契约见 `SKILL.md`。
> 脚本只做确定性的证据包、引用校验与落盘；检查点与人物介绍文本由执行 agent 依据证据包撰写，不调用外部 API。

## 什么时候用

- 分析期默认产出结构数据、`out/mentions-NN.json`（只记录 **character 人物**的段落级坐标）与 `out/briefs-NN.json`（本批首次登场的 entities / places / concepts 各一条首现简介）；不在主批次里写 `desc`，也不要求生成 50 章生平。
- 需要人物档案时，按目标角色可选运行：
  - `brief.py pack / apply / show`：按 50 章窗口滚动生成生平检查点（`entity_briefs`），**不再生成首现检查点**；
  - `brief.py profile-pack / profile-apply`：读取检查点与结构化资料生成人物档案——完整版 `desc` 与可选 50 章生平检查点 `briefs`，一次校验原子写回（覆盖 `entities[].desc`）。
- 已有 `atlas/` 的书可补跑；新书在拆书第 3 步分析每批时顺带产出 `out/mentions-NN.json` 与 `out/briefs-NN.json`。

**和 `mentions.py` 的区别**：`mentions.py` 是伏笔关键词的章级扫描（写书根 `mentions.json`，决定伏笔超期）；这里产出的是**人物段落提及坐标**（`out/mentions-NN.json` → `atlas/entity_mentions.json`）与人物档案（书根 `entity_briefs.json` → `atlas/entity_briefs.json`）。两者互不改写。

## 1. 提及索引：`out/mentions-NN.json`

与主批次 `out/batch-NN.json` 同批号（每批 10 章），字段契约见 `schema.md` 的「提及批次」表。**只记录 `type = character` 的人物实体**，非人物（org / item / creature）不记，`lint_batch.py` 报 `mention_entity_not_character`。最小示例：

```json
{"mentions":[{"entity":"e_xxx","match":"name","confidence":"high","coords":["ch12:p3"]},{"entity":"甲修","match":"disguise","confidence":"medium","evidence":[{"coordinate":"ch15:p2","quote":"化名所在的原文句子"}]}]}
```

硬规则：

- `entity` 写人物实体 id、派生 id 或唯一正名（不能写别名当引用；merge 会按 `id_map` / 正名映射到最终实体 id）；必须是 character。
- `match` 四选一：`name`（正名）、`alias`（专称别名）、`disguise`（化名）、`title`（称谓）；`confidence` 可省（`high` / `medium` / `low`，默认 `medium`）。
- 坐标必须是带段号的 `chN:pM`（`p` 按单章非空正文行从 1 数，不含批次分隔行），章号落在本批 10 章内；只存坐标，不存正文。
- 泛称（如「公子」「大汉」这类职务/外貌泛称）不能标 `match: alias`：只能在有上下文线索时用 `evidence` 标 `disguise` / `title`。代词（他 / 此人）不进索引。
- `name` / `alias` 的每个坐标段内必须出现截至本批已登记的正名或非泛称别名；后批才出现的称呼只在后批记（天然形成别名激活时间线）。
- `disguise` / `title` 必须给非空 `evidence`，`quote` 逐字摘该段原文、≤120 字、无换行，且落在 `coordinate` 指向的那一段内。

校验与合并：

```bash
python "<SKILL_DIR>/scripts/lint_batch.py" --book "output/{书名}" --batch mentions-01
python "<SKILL_DIR>/scripts/lint_batch.py" --book "output/{书名}" --all
python "<SKILL_DIR>/scripts/merge.py" --book "output/{书名}"
```

`lint_batch.py --all` 与 `merge.py` 都会复查存在的 `mentions-*.json`；缺失某些批次的提及文件**不阻塞合并**。`merge` 产出可选切片 `atlas/entity_mentions.json`（每项 `{"entity", "items": [{"match", "confidence", "coords"}]}`，只保留 character），并在 `meta.entity_mention_batches` 记录覆盖批号。`entity_mentions` 只留在 atlas 供 CLI 与校验使用，**不进入任何页面产物**。

## 1.5 首现简介：`out/briefs-NN.json`

与主批次 `out/batch-NN.json` 同批号、同一分析步骤产出，字段契约见 `schema.md` 的「首现简介批次」表。只为**本批首次登场**的 `entities` / `places` / `concepts` 各写一条单章首现检查点：

```json
{"briefs":[{"entity":"e_xxx","ch":12,"window":[12,12],"summary":"首现批次内的客观短介","coords":["ch12:p3"]}]}
```

- `entity` 写实体 / 地点 / 概念的 id、派生 id 或唯一正名；同一名字跨域重名（如势力实体与驻地地点同名）时写域限定前缀 `entity:名字` / `place:名字` / `concept:名字`；`ch` 必须等于该条目的 `first_ch` 且落在本批 10 章区间内。
- `window` 固定 `[ch, ch]`；`summary` 依据首现批次 10 章内已知信息，非空且 ≤100 字，不得含回收期措辞；`coords` 只写 ≤ `ch` 的段落号或省略。
- 分析期批次（`batch-NN.json` 的 entities / places / concepts）**不写 `desc`**；残留 `desc` 在 lint 报 `batch_desc_residual` warning，在新式批次（同批号有 `briefs-NN.json`）merge 时清理。
- 校验：`python "<SKILL_DIR>/scripts/lint_batch.py" --book "output/{书名}" --batch briefs-01`（或 `--all`）。`merge.py` 合并前用同一套规则复查，并按实体 `id_map`、地点规范名、概念 `(kind, 正名)` 映射到最终 id 后与书根已有检查点按 `(entity, ch)` 合并，保留已有 profile 记录，写回书根 `entity_briefs.json` 与 `atlas/entity_briefs.json`。
- **完整性**：每个批次 `batch-NN` 章段 `[(NN-1)*10+1, NN*10]` 内首次登场的条目（全书去重后按 `first_ch` 归批）都必须在同批号 `briefs-NN.json` 有首现检查点；缺条目或整份文件缺失，`lint_batch.py`（`--batch briefs-NN` / `--all`）与 `merge.py` 合并前复查都报 `brief_missing_checkpoint` error，merge 拒绝合并。老书里“后面批次才写进批次文件、但 `first_ch` 在更早章段”的条目，可补写在 `first_ch` 所属批次的 `briefs-NN.json` 里。
- 存量书兼容：整本书没有任何 `briefs-NN.json` 且批次里仍有残留 `desc` → 视为 legacy，跳过完整性校验、保留既有批次 `desc` 合并；一旦书里出现任一 `briefs-NN.json`，或批次没有残留 `desc`（新式书），即启用严格完整性校验。

## 2. 目标角色名单：`bio_targets.json`

书根可选文件，持久化「为哪些角色生成生平与完整版介绍」：

```json
{"schema": "bio-targets/1", "entities": ["韩立", "墨大夫"]}
```

- `entities` 写人物 id、派生 id 或唯一正名；非 character / 解析不到的目标会被拒绝。
- 文件不存在时不限制目标（兼容已有书）；文件存在时 `brief.py pack/apply` 与 `profile-pack/profile-apply` 只接受名单内角色。
- `profile-pack` 可用 `--entity <角色>` 重复指定，或用 `--entities 甲,乙`；`--save-targets` 把本次目标写入 `bio_targets.json`。不传 `--entity`/`--entities` 时读取书根 `bio_targets.json`，不默认全量。
- **按分析期标记筛名单**：`python "<SKILL_DIR>/scripts/brief.py" --book "output/{书名}" targets --from-important` 读取 `atlas/entities.json`，把 `important: true` 的 `character` 按 atlas 顺序写入书根 `bio_targets.json`（覆盖写；`--json` 返回 `targets` 与 `count`）。筛出 0 个目标时退出码 1、不覆盖已有名单。`important` 由分析期抽取 agent 判定（四类 `entities` 都可标，`targets` 只筛 `character`），与页面「重要人物」牌匾（`has_bio`，按生平检查点派生）不是同一概念。

## 3. 生平检查点：`brief.py pack / apply / show`

首现检查点（`window = [first_ch, first_ch]`）已由分析期 `out/briefs-NN.json` 产出；本入口只负责此后每 50 章一个检查点（窗口大小 `--window` 可调，默认 50），**拒绝新增单章窗口**（`brief_first_checkpoint_reserved`）。固定循环：**`pack` → agent 只读证据包写检查点 JSON 数组 → `apply` 校验写回**。父 agent 可按目标角色分派子 agent 并行跑各自负责角色，由父 agent 单点 `apply`。

```bash
python "<SKILL_DIR>/scripts/brief.py" --book "output/{书名}" pack --entity "<人物id或正名>" --up-to 50 --out pack-050.json
python "<SKILL_DIR>/scripts/brief.py" --book "output/{书名}" apply --in ckpt-050.json
python "<SKILL_DIR>/scripts/brief.py" --book "output/{书名}" pack --entity "<人物id或正名>" --up-to 100 --out pack-100.json
python "<SKILL_DIR>/scripts/brief.py" --book "output/{书名}" show --entity "<人物id或正名>" --cutoff 120
```

### 窗口怎么算

- `pack` 找该实体在 atlas `entity_briefs` 中 `cp.ch < up_to` 的最近检查点 `prev`：窗口起点 `from = prev.ch + 1`；若 `prev` 是首现检查点（`window = [ch, ch]` 单章窗口）或无 `prev`，则 `from = max(1, up_to - window + 1)`，让下一窗口回到常规 50 章对齐，避免 `prev.ch + 1` 造成非对齐边界。
- 标准滚动：确认分析期首现检查点已随 `out/briefs-NN.json` → `merge.py` 落盘后，`--up-to 50`（窗口 `1–50`，证据包 `previous` 带上首现概要）→ `--up-to 100`（窗口 `51–100`）依次滚动。若存量书 `first_ch` 有明显噪声，先按原文首次出现修正 `first_ch` 与对应批次记录再补。
- 要精确到任意非整倍数章 N（如 80）：`pack --up-to 80` 得到尾部窗口 `[51, 80]`（`is_checkpoint: false`），供现算参考；**`apply` 只接受对齐的非单章窗口检查点**（`window=[from,to]`、`to == ch`、`size = to - from + 1` 且 `ch % size == 0`），尾部现算与单章首现结果都不落盘。`--up-to` 超过全书总章数直接报错；`apply` / `profile-apply` 与 `validate.py` 拒绝 `ch` 超过全书总章数的检查点（`brief_ch_out_of_range`）。

### 证据包内容与预算降级

`pack` 输出：`entity`（只含 `id / name / type / first_ch`）、`up_to`、`window`、`window_size`、`is_checkpoint`、`mode`、`budget_chars`、`passage_chars`、`total_passage_chars`、`omitted_passages`、`previous`（上一检查点的 `{ch, summary}`）、`passages`（提及坐标对应的原文段落，带 `coordinate / ch / p / text`）、`chapters`（窗口内每章摘要）。

- **证据包只是生成侧的临时输入，不落盘到 atlas / 页面**；**绝不包含**全书视角 `desc` / `attrs` / 完整 `aliases` / `last_ch`，也不含任何章号 `> up_to` 的段落，也不注入关系 / 境界等结构化事件流水——概要只依据相关段落与章摘要来写。
- 预算比较口径是窗口提及段落的**正文字符总合**（默认 `--budget-chars 60000`）。超过预算时 `mode` 变为 `"digest"`：保留全窗 `chapters` 摘要，并在字符预算内优先保留窗口首段、别名/化名首现段，再按时间补齐其余段落，`omitted_passages` 记录省略段数。

### 交给 agent 的检查点写法

`apply --in` 收**检查点 JSON 数组**（一次可传多个窗口或实体）。单个检查点只写「这 50 章经历了什么」的一段概要与涉及段落号：**不写原文 `quote`、不写 `events` / `state` / `citations` 等结构化流水**。

```json
[{"entity":"e_xxx","ch":50,"window":[1,50],"summary":"这五十章甲修拜入七玄门、随三叔离村，得神秘小瓶并开始修行，与墨大夫、铁奴相识。","coords":["ch1:p3","ch12:p5","ch48:p2"]}]
```

字段要求：

- `summary`：读者向口吻、只覆盖本窗口的叙事概要（「这五十章他经历了什么」），非空，写入 `entity_briefs` 的 `summary` 字段；**不写进实体 `desc`**；不得出现「后来 / 后被 / 最终 / 结局 / 其实是 / 真相是」等回收期口吻。
- `coords`：可选，只存本窗口相关段落号 `chN:pM`（章号 ≤ `ch`），**不存正文**；分析期坐标源是 `entity_mentions`。
- `apply` 拒绝任何未声明字段（含 `desc` / `attrs` / `aliases` / `last_ch` / `quote` / `events` / `state` / `citations`）；检查点 `entity` 可引用 entities / places / concepts 三类域（`pack` 证据包仍只面向人物实体），配置了 `bio_targets.json` 时 `apply` 必须是目标角色；单章窗口首现检查点、坐标越界或剧透措辞同样拒绝。

### 失败原子性与重跑 merge

- `apply` 先一次性校验整个数组：任一检查点不合法，书根 `entity_briefs.json` 与 `atlas/` 全部保持原样（`--json` 返回 `errors[]`，每条带稳定 `code`）。通过后按 `(entity, ch)` 覆盖更新同名检查点，保留已有 profile 记录，并原子重写 `atlas/` 切片与 manifest。
- 持久输入源是书根 **`<book>/entity_briefs.json`**（与 `place_levels.overrides.json` 同类，不要手改）。之后补批次或调归并再跑 `merge.py` 时，merge 会重新读它、按最新 `id_map` 重映射实体 id 并写回 `entity_briefs`——**重跑 merge 不会丢生平**。

## 4. 人物档案（完整版介绍 + 生平检查点）：`brief.py profile-pack / profile-apply`

人物档案一次生成并在同一个 `profile-apply` 输入里一起写回：完整版 `desc` 与 `briefs`（可选，把本阶段 `pack` 生成、与档案同实体的 50 章检查点一并落盘；首现检查点是分析期事实，不在 `briefs` 里重写）。实体面板的「简介」按进度三档递进：首现/生平概要 → 越过最后生平检查点（`c ≥ chₙ`）后显示完整版 `desc`，不再单独生成按章简介字段。

### 证据包（`profile-pack`）

```bash
python "<SKILL_DIR>/scripts/brief.py" --book "output/{书名}" profile-pack --entity "韩立" --out profile-hanli.json
python "<SKILL_DIR>/scripts/brief.py" --book "output/{书名}" profile-pack --entity "韩立" --entity "墨大夫" --save-targets --out profiles-pack.json
python "<SKILL_DIR>/scripts/brief.py" --book "output/{书名}" profile-pack --out targets-pack.json   # 读 bio_targets.json
```

输出 JSON 数组，每个目标角色一个证据包：

```json
{
  "entity": {"id": "e_xxx", "name": "甲修", "type": "character", "group": "甲盟", "first_ch": 1, "last_ch": 300, "aliases": [], "desc": "分析期简短简介"},
  "briefs": [{"ch": 50, "window": [1, 50], "summary": "…", "coords": ["ch1:p1"]}],
  "attrs": {}, "lore": {}, "power_history": [], "relations": [], "max_chapter": 2000
}
```

- 不调 LLM；证据包不落盘到 atlas。
- 没有检查点时 `briefs` 为空，agent 依据 `attrs` / `lore` / `power_history` / `relations` / 原文事实归纳；`briefs` 里已有的首现检查点是背景事实，不要重写或并入新生成的 `briefs`。
- `briefs[].coords` 是该检查点的段落号。

### 交给 agent 的人物档案写法

- 只针对目标 `character`；
- `desc`（完整版人物介绍）：
  - 先通读证据包内 `briefs`（按 `ch` 升序）；无检查点时用 `lore` / `relations` / `power_history` / `aliases` 与批次事实拼出主线；
  - 写法：一句话身份定位 + 3–5 件代表事迹 + **最后单独一句角色评价**；
  - 评价必须依据角色实际行为与阵营定性，如实写其善恶（反派就写其恶），不套「可敬可叹」「为众生开路」等拔高式空话；
  - 含标点 **≤150 字**；不照搬 50 章检查点概要，避开「后来 / 后被 / 最终 / 结局 / 其实是 / 真相是」等回收期措辞。
- `briefs`（可选）：元素即 `brief.py pack / apply` 的 50 章检查点格式（`{entity, ch, window, summary, coords?}`），实体必须与当前档案实体一致；单章首现检查点会被 `brief_first_checkpoint_reserved` 拒绝；校验与 `apply` 相同，按 `(entity, ch)` 合并进书根检查点记录。
- 输出 JSON 数组，每项只写 `{entity, desc, briefs?}`，不写其它字段。

```json
[{"entity":"e_xxx","desc":"甲盟弟子，早年随师门……后自立门户……。一生唯利是图、心狠手辣，是令人忌惮的枭雄。","briefs":[{"entity":"e_xxx","ch":50,"window":[1,50],"summary":"这五十章甲修拜入师门、初识乙修"}]}]
```

### 写回（`profile-apply`）与持久化

```bash
python "<SKILL_DIR>/scripts/brief.py" --book "output/{书名}" profile-apply --in profiles.json
```

- 校验：输入为数组、每项只有 `{entity, desc, briefs?}`、实体可解析且为 character（配置了 `bio_targets.json` 时必须在名单内）、`desc` 非空 ≤150 字且无回收期剧透措辞；`briefs` 按检查点规则校验且实体与当前档案一致；同批无重复实体。一次 `profile-apply` 锁定整个数组，任一错误不写任何文件。
- 持久化：在书根 `entity_briefs.json` 写入/覆盖 `{entity, desc}` profile 记录并把 `briefs` 合并进检查点记录（保留已有检查点与 profile）；同时把 `desc` 覆盖写入 `atlas/entities.json` 对应实体、刷新 `atlas/entity_briefs.json` 检查点切片与 manifest。
- `merge.py` 每次读回书根文件：检查点按 `id_map` 重映射写入 `entity_briefs` 切片；profile 按 `id_map` 重映射后覆盖 `entities[].desc`——重跑 merge 不丢完整版介绍。存在 `out/briefs-NN.json` 时，merge 还会把首现检查点合并进书根并写回。
- `atlas/entity_briefs.json` 切片仍只含检查点记录，profile 记录不进页面切片（它表现为 `entities[].desc`）。

## 5. 书根 `entity_briefs.json` 混合格式

JSON 数组，元素是以下两种之一：

- 检查点：`{entity, ch, window, summary, coords?}`（分析期首现单章窗口 `[first_ch, first_ch]` 或 50 章窗口对齐；`entity` 可指向 entities / places / concepts）
- 人物档案：`{entity, desc}`（完整版人物介绍，character，≤150 字）

`brief.py apply` 只改检查点并保留 profile；`profile-apply` 同时写 profile 与传入的 `briefs` 并保留已有检查点；`merge.py` 读取 `out/briefs-NN.json` 并与已有检查点合并、保留 profile，再原子写回书根与 `atlas/`。`atlas/entity_briefs.json` 切片与书根同构，检查点之后附带 `{entity, desc}` profile 记录，供投影按最后检查点门槛放行完整版简介。

## 6. 页面展示契约

- 只要 atlas 有非空 `entity_briefs`，`build.py` 自动启用可选功能 `entitybriefs`（`template/86-entitybriefs.feature.js` 与 `entitybriefs.feature.css`）；无 `entity_briefs` 的书不注入该功能模块、不渲染生平时间轴与 `has_bio` 标签（基础层标签机制 `template/05-entity-tags.js` 对所有书生效，现有两项徽标渲染等价）。
- 有非首现单章生平检查点的实体在百科卡片名字旁与实体面板标题旁显示「重要人物」牌匾标签（`has_bio`，独立资产 `template/entity-tag-bio.svg` + HTML 文本叠字），首现起常显、不随进度隐藏。
- 简介卡片：有生平检查点的实体 / 地点 / 概念，设 `ch₁ = first_ch` 首现检查点、`chₙ` 为最后一个非首现单章窗口的生平检查点：进度 `c < chₙ` 时简介取 ≤cutoff 的最后一条 `summary`（从首现章起即非空，首现到下一检查点之间显示首现章简介；老数据缺首现检查点时仍为空串）；`c ≥ chₙ` 且存在 profile 完整版时改显示 `profile-apply` 写入的完整版 `desc`，没有 profile 则保持最后一条概要；只有首现检查点（无生平检查点）时不放行完整版。其余无检查点条目显示各自 `desc` 并标「简介含全书信息」。首现简介来自分析期 `out/briefs-NN.json`，后置 `brief.py` 不再写首现检查点。
- 点击实体打开右侧档案面板：有可见检查点时显示「生平」区——细线时间轴 + 每段检查点的小号灰字实际章区间（`window` 与角色 `first_ch` / `last_ch` 的交集），概要按 `；` 拆成短段落；单检查点角色不显示时间轴节点，只显示章区间小标与段落。**不渲染关系 / 境界流水，不渲染原文 `quote`**；原有「境界轨迹 / 关系 / 相关伏笔」分区保持独立（由三区折叠管理）。无可见检查点的实体不插入生平区；地点 / 概念不扩展生平时间轴，只在各自卡片 / 档案描述位显示首现简介。
- link 形态自动写 `atlas-web/entity_briefs.js` 并按视图懒加载（搜索直达未加载视图时按需拉取）；单文件形态内嵌 `entity_briefs`。Python `project.py`（`filter_data`）与页面 `cutForReader` 都把检查点按 `ch <= cutoff` 截断、只在 `c ≥ chₙ` 时放行该实体的 profile 记录，并按三档规则回写 entities / places / concepts 的 `desc`（`_text_safety.desc = "safe"`），拖动进度滑块时即时重算，不显示未来生平；`c < chₙ` 的冻结副本不含完整版简介文本。
