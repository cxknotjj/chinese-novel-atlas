# 按阅读进度生成实体简介与生平（可选）

> 本文件是 `novel-atlas` 的按需参考，配合「拆书」或已拆好的书使用；公共契约见 `SKILL.md`。
> 脚本只做确定性的证据包、引用校验与落盘；摘要与事件文本由执行 agent 依据证据包撰写，不调用外部 API。

## 什么时候用

- 读者翻页时不想让实体卡片一直挂着「简介含全书信息」：希望简介随阅读进度变化，点进人物能看到「此刻状态 + 阶段摘要 + 关键事件时间线」。
- 已有 `atlas/` 的书可补跑；新书也可在拆书第 3 步分析每批时顺带产出提及文件。

**和 `mentions.py` 的区别**：`mentions.py` 是伏笔关键词的章级扫描（写书根 `mentions.json`，决定伏笔超期）；这里产出的是**实体级段落提及坐标**（`out/mentions-NN.json` → `atlas/entity_mentions.json`）与检查点简介（`atlas/entity_briefs.json`）。两者互不改写。

## 1. 提及索引：`out/mentions-NN.json`

与主批次 `out/batch-NN.json` 同批号（每批 10 章），字段契约见 `schema.md` 的「提及批次」表。最小示例：

```json
{"mentions":[{"entity":"e_xxx","match":"name","confidence":"high","coords":["ch12:p3"]},{"entity":"甲修","match":"disguise","confidence":"medium","evidence":[{"coordinate":"ch15:p2","quote":"化名所在的原文句子"}]}]}
```

硬规则：

- `entity` 写实体 id、派生 id 或唯一正名（不能写别名当引用；merge 会按 `id_map` / 正名映射到最终实体 id）。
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

`lint_batch.py --all` 与 `merge.py` 都会复查存在的 `mentions-*.json`；缺失某些批次的提及文件**不阻塞合并**。`merge` 产出可选切片 `atlas/entity_mentions.json`（每项 `{"entity", "items": [{"match", "confidence", "coords"}]}`），并在 `meta.entity_mention_batches` 记录覆盖批号。`entity_mentions` 只留在 atlas 供 CLI 与校验使用，**不进入任何页面产物**。

## 2. 滚动生成检查点（`brief.py`）

每 50 章一个检查点（窗口大小 `--window` 可调，默认 50），固定循环：**`pack` → agent 只读证据包写检查点 JSON 数组 → `apply` 校验写回**。父 agent 可按实体分派子 agent 并行跑各自负责实体，由父 agent 单点 `apply`（或各 agent 只写自己的检查点文件，父 agent 合并后一次 `apply`）。

```bash
python "<SKILL_DIR>/scripts/brief.py" --book "output/{书名}" pack --entity "<实体id或正名>" --up-to 50 --out pack-050.json
python "<SKILL_DIR>/scripts/brief.py" --book "output/{书名}" apply --in ckpt-050.json
python "<SKILL_DIR>/scripts/brief.py" --book "output/{书名}" pack --entity "<实体id或正名>" --up-to 100 --out pack-100.json
python "<SKILL_DIR>/scripts/brief.py" --book "output/{书名}" show --entity "<实体id或正名>" --cutoff 120
```

`--book` 与 `--json` 写在子命令前后都可以（如 `brief.py pack --book ... --json`）。`pack` 加 `--json` 时证据包在输出外壳的 `pack` 字段里；加 `--out` 时写进指定文件。

### 窗口怎么算

- `pack` 找该实体在 atlas `entity_briefs` 中 `cp.ch < up_to` 的最近检查点 `prev`：窗口起点 `from = prev.ch + 1`（无 `prev` 时 `max(1, up_to - window + 1)`），终点 `to = up_to`。
- 标准滚动：先 `--up-to 50`（窗口 `1–50`），apply 后 `--up-to 100` 自动得到窗口 `51–100` 并带上 ch=50 检查点的 `previous.summary` 与 `previous.state`。
- 要精确到任意非整倍数章 N（如 80）：`pack --up-to 80` 得到尾部窗口 `[51, 80]`（`is_checkpoint: false`），供现算参考；**`apply` 只接受对齐检查点**（`window=[from,to]`、`to == ch`、`size = to - from + 1` 且 `ch % size == 0`），尾部现算结果默认不落盘。

### 证据包内容与预算降级

`pack` 输出：`entity`（只含 `id / name / type / first_ch`）、`up_to`、`window`、`window_size`、`is_checkpoint`、`mode`、`budget_chars`、`passage_chars`、`total_passage_chars`、`omitted_passages`、`previous`、`passages`（提及坐标对应的原文段落，带 `coordinate / ch / p / text`）、`chapters`（窗口内每章摘要）、`power_history`、`relations`、`battles`。

- **绝不包含**全书视角 `desc` / `attrs` / 完整 `aliases` / `last_ch`，也不含任何章号 `> up_to` 的段落、关系证据或事件。
- 预算比较口径是窗口提及段落的**正文字符总合**（默认 `--budget-chars 60000`）。超过预算时 `mode` 变为 `"digest"`：保留全窗 `chapters` 摘要，并在字符预算内优先保留窗口首段、别名/化名首现段、`power_history` 事件章段、与主要关系对象同段段落，再按时间补齐其余段落，`omitted_passages` 记录省略段数。

### 交给 agent 的检查点写法

`apply --in` 收**检查点 JSON 数组**（一次可传多个窗口或实体）。单个检查点：

```json
[{"entity":"e_xxx","ch":50,"window":[1,50],"summary":"第1–50章阶段简介，只写这50章内读者知道的事。","state":[{"ch":48,"label":"修为","text":"在某境初期","evidence":[{"coordinate":"ch48:p2","quote":"原文片段"}]}],"events":[{"ch":12,"kind":"identity","text":"身份或处境变化","evidence":[{"coordinate":"ch12:p3","quote":"原文片段"}]}],"citations":[{"coordinate":"ch12:p3","quote":"原文片段"}],"mode":"full"}]
```

字段要求：

- `summary`：读者向口吻的阶段概要（写回 `entities[].desc_by_ch`），非空；`citations`：支撑 summary 的证据数组（≥1 条）。
- `state`：此刻状态台账，每项 `{ch, label, text, evidence}`，`label` 用「身份 / 修为 / 所在 / 关系 / 持有 / 目标」等短标签，`1 <= ch <= checkpoint.ch`，每项 ≥1 条 `evidence`。下一窗口会带着它做状态比对。
- `events`：本窗口内真正推进剧情或状态变化的关键事件，建议 2–6 条（证据不足可少于 2 条或空数组），每项 `{ch, kind, text, evidence}`；`kind` 取值 `realm`（修为突破）/ `relation`（关系变化）/ `identity`（身份揭露）/ `acquire`（获得器物功法）/ `location`（位置迁移）/ `battle`（重要战事）/ `death`（死亡）/ `other`。`1 <= event.ch <= checkpoint.ch`，`evidence` 坐标章 ≤ `event.ch`。
- **所有证据**（`citations`、`state[].evidence`、`events[].evidence`）的 `coordinate` 都必须带段号、**在该实体的 `entity_mentions` 坐标集合内**，且 `quote` 落在坐标指向的那一段原文内。摘要或台账、事件文字里不得出现「后来 / 后被 / 最终 / 结局 / 其实是 / 真相是」等回收期口吻；输入里也不许带 `desc` / `attrs` / `aliases` / `last_ch` 等多余字段。

### 失败原子性与重跑 merge

- `apply` 先一次性校验整个数组：任一检查点不合法，书根 `entity_briefs.json` 与 `atlas/` 全部保持原样（`--json` 返回 `errors[]`，每条带稳定 `code`）。通过后按 `(entity, ch)` 覆盖更新同名检查点，并原子重写 `atlas/` 切片与 manifest。
- 持久输入源是书根 **`<book>/entity_briefs.json`**（与 `place_levels.overrides.json` 同类，不要手改）。之后补批次或调归并再跑 `merge.py` 时，merge 会重新读它、按最新 `id_map` 重映射实体 id 并写回 `desc_by_ch`——**重跑 merge 不会丢简介**。想清除某实体简介：停止在 merge 前备份，删除书根 `entity_briefs.json` 中对应记录、清掉 `atlas/entities.json` 对应 `desc_by_ch`（或从干净批次重新 merge 后不再写回简介）。

## 3. 页面展示契约

- 只要 atlas 有非空 `entity_briefs`，`build.py` 自动启用可选功能 `entitybriefs`（`template/86-entitybriefs.feature.js` 与 `entitybriefs.feature.css`）；无 `entity_briefs` 的书页面与未启用时**逐字节一致**。
- 实体卡片简介沿用 `desc_by_ch`：进度 ≥ 检查点章时显示对应检查点 summary（标 safe，不打「简介含全书信息」），进度早于首个检查点时回落既有 `desc_safe`。
- 点击实体打开右侧档案面板：有可见检查点时显示「生平」区——顶部「此刻」（最新检查点 summary + state 台账）与按检查点分组的阶段时间线（阶段摘要 + 合并后的关键事件，每条可展开 `chN:pM` 与 `quote` 原文片段，无证据的确定性事件直接列出）。该实体原有独立「境界轨迹」并入时间线；无可见检查点的实体仍显示原来的「境界轨迹 + 关系」。
- link 形态自动写 `atlas-web/entity_briefs.js` 并按视图懒加载（搜索直达未加载视图时按需拉取）；单文件形态内嵌 `entity_briefs`。Python `project.py`（`filter_data`）与页面 `cutForReader` 都把检查点、`events`、`state` 截断到 `ch <= cutoff`，拖动进度滑块时打开的面板即时重算，不显示未来生平。
