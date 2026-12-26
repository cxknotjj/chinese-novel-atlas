# 按阅读进度生成实体简介与生平（可选）

> 本文件是 `novel-atlas` 的按需参考，配合「拆书」或已拆好的书使用；公共契约见 `SKILL.md`。
> 脚本只做确定性的证据包、引用校验与落盘；摘要与事件文本由执行 agent 依据证据包撰写，不调用外部 API。

## 什么时候用

- 读者点进人物时能看到**每 50 章一段「这五十章他经历了什么」的叙事概要**，串起来就是生平；实体卡片的简介仍由抽取端的 `desc` / `desc_by_ch` 决定，不被生平检查点覆盖。
- 已有 `atlas/` 的书可补跑；新书也可在拆书第 3 步分析每批时顺带产出提及文件。

**和 `mentions.py` 的区别**：`mentions.py` 是伏笔关键词的章级扫描（写书根 `mentions.json`，决定伏笔超期）；这里产出的是**实体级段落提及坐标**（`out/mentions-NN.json` → `atlas/entity_mentions.json`）与生平检查点（`atlas/entity_briefs.json`）。两者互不改写。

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
- 标准滚动：先 `--up-to 50`（窗口 `1–50`），apply 后 `--up-to 100` 自动得到窗口 `51–100` 并带上 ch=50 检查点的 `previous.summary`。
- 要精确到任意非整倍数章 N（如 80）：`pack --up-to 80` 得到尾部窗口 `[51, 80]`（`is_checkpoint: false`），供现算参考；**`apply` 只接受对齐检查点**（`window=[from,to]`、`to == ch`、`size = to - from + 1` 且 `ch % size == 0`），尾部现算结果默认不落盘。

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

- `summary`：读者向口吻、只覆盖本窗口的叙事概要（「这五十章他经历了什么」），非空，写入 `entity_briefs` 的 `summary` 字段；**不写进实体 `desc` / `desc_by_ch`**；不得出现「后来 / 后被 / 最终 / 结局 / 其实是 / 真相是」等回收期口吻。
- `coords`：可选，只存本窗口相关段落号 `chN:pM`（章号 ≤ `ch`），**不存正文**；分析期坐标源是 `entity_mentions`。
- `apply` 拒绝任何未声明字段（含 `desc` / `attrs` / `aliases` / `last_ch` / `quote` / `events` / `state` / `citations`），坐标越界或剧透措辞同样拒绝。

### 失败原子性与重跑 merge

- `apply` 先一次性校验整个数组：任一检查点不合法，书根 `entity_briefs.json` 与 `atlas/` 全部保持原样（`--json` 返回 `errors[]`，每条带稳定 `code`）。通过后按 `(entity, ch)` 覆盖更新同名检查点，并原子重写 `atlas/` 切片与 manifest。
- 持久输入源是书根 **`<book>/entity_briefs.json`**（与 `place_levels.overrides.json` 同类，不要手改）。之后补批次或调归并再跑 `merge.py` 时，merge 会重新读它、按最新 `id_map` 重映射实体 id 并写回 `entity_briefs`——**重跑 merge 不会丢生平**。想清除某实体生平：删除书根 `entity_briefs.json` 中对应记录（下次 merge 后从 `atlas/entity_briefs.json` 消失）；实体简介 `desc` / `desc_by_ch` 不受影响。

## 3. 页面展示契约

- 只要 atlas 有非空 `entity_briefs`，`build.py` 自动启用可选功能 `entitybriefs`（`template/86-entitybriefs.feature.js` 与 `entitybriefs.feature.css`）；无 `entity_briefs` 的书页面与未启用时**逐字节一致**。
- 实体卡片简介只由抽取端产出的 `desc` / `desc_by_ch` 决定，进度 ≥ 检查点章也不会被检查点 summary 覆盖；进度 ≥ 检查点章时「生平」区显示对应检查点概要。
- 点击实体打开右侧档案面板：有可见检查点时显示「生平」区——细线时间轴 + 每段检查点的小号灰字实际章区间（`window` 与角色 `first_ch` / `last_ch` 的交集），概要按 `；` 拆成短段落；单检查点角色不显示时间轴节点，只显示章区间小标与段落。**不渲染关系 / 境界流水，不渲染原文 `quote`**；原有「境界轨迹 / 关系 / 相关伏笔」分区保持独立（由三区折叠管理）。无可见检查点的实体不插入生平区。
- link 形态自动写 `atlas-web/entity_briefs.js` 并按视图懒加载（搜索直达未加载视图时按需拉取）；单文件形态内嵌 `entity_briefs`。Python `project.py`（`filter_data`）与页面 `cutForReader` 都把检查点按 `ch <= cutoff` 截断，拖动进度滑块时打开的面板即时重算，不显示未来生平。
