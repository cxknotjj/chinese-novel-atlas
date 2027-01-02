# 拆书 · 把小说编译成设定地图集

> 本文件是 `novel-atlas` 的「拆书 · 把小说编译成设定地图集」流程，按需读取；公共契约见 `SKILL.md`。

把一本已完结小说编译成一套可查询、可按章截断、可发布的设定地图集：

```text
output/{书名}/atlas/             结构化数据（按域切片 + manifest）
output/{书名}/anomalies.json    疑点索引（规则引擎生成）
output/{书名}/index.html       单文件地图集，双击打开
output/{书名}/project-N/        只看前 N 章的投影副本（project.py 按需生成）
```

核心产物是 `atlas/` + 证据链，不是 HTML；HTML 只是投影。

> **拆书默认委派子智能体抽批。** 100 章以上（20+ 批）单线程抽取很慢：把批次分组交给 4–8 个子 agent 同时跑，父 agent 只做分派、验收和最终 merge，产物与串行一致；只有一个批次时父 agent 自己写。具体做法见「第 3 步」。

***

## 什么时候用

用户给了一个小说文件（.txt / .md / .epub），并且想要：

- 看清人物关系
- 整理设定
- 查询"某人在哪一章出现过"
- 做跨书对比的前置准备

**不适用**：帮用户写小说、续写、改稿、去 AI 味。那些是别的 skill 的事。

***

## 执行流程

按下面的步骤走，**不要跳步，不要自己改流程**。

### 第 0 步 · 前置检查

确认三件事，任何一项不满足就停下来告诉用户：

| 检查项         | 不满足时怎么做              |
| ----------- | -------------------- |
| Python 3.10+ | 提示安装                 |
| 目标文件存在且是文本  | 提示支持的格式              |
| 分析范围明确      | 全书，或指定前 N 章；长书先和用户确认 |

**不需要 API key。** 先跑 `chunk.py` 拿到真实章数与字数，按每批默认最多 10 章（或用户要求的字数预算）报告批次数和分析范围；不要估算金额，也不要伪造固定耗时。

**旧书迁移。** 只有 `data.json`、**没有** `out/batch-*.json` 的旧目录先跑 `python "<SKILL_DIR>/scripts/slices.py" --book "output/{书名}" migrate`，转成 `atlas/` 并删除旧文件；之后所有命令只认 atlas。目录里已经有批次时不能迁移：`data.json` 只是上一次合并的快照，`migrate` 会拒绝并让你跑 `merge.py`（真要用快照覆盖加 `--force`）。`atlas/` 不存在时，`build.py` / `export.py` 不会出页面，而是按「有批次 → merge、只有 data.json → migrate、都没有 → 回第 1 步」告诉你下一步；`atlas/` 比批次旧时同样拒绝，先重跑 `merge.py`。

### 第 1 步 · 分章

```bash
python "<SKILL_DIR>/scripts/chunk.py" --book "output/{书名}" --src "<文件路径>"
```

纯字符处理，零 LLM 调用。产出 `<书目录>/chapters/ch-0001.txt` … 和 `chunk-meta.json`（四位补零）。`chunk-meta.json` 的 `chunk_params` 记录本次分章的输入参数（`limit` / `range` / `min_chars` / `forced_mode` / `batch_chapters` / `batch_chars`：`range` 是 `--range` 原值、空表示未用，`forced_mode` 为空表示自动探测；`batch_chapters` 是每批章数上限，默认 10；`batch_chars` 是每批正文字数上限，默认 0 即不限）：**扩章重切时先读它，按章段跑的照抄原 `range`，按前 N 章跑的照抄 `min_chars` 与 `forced_mode`、只把 `limit` 改成新的累计章数**（`--range` 与 `--limit` 不能同时用），原文文件也要一致——否则章号漂移，已写批次的 `chN` 证据会对不上。**分章时若改过 `--batch-chapters` / `--batch-chars`，重切照抄 `chunk_params` 里的这两个值**：换参数等于全书重抽；设了字数预算时末批可能吃进新章，重切后末批要重抽。**长章书减小单批上下文**：默认每批最多 10 章、不限字数；单章约 9,000 字的书可在首次 `chunk.py` 就加 `--batch-chars 30000`（约 3 章一批）或 `--batch-chapters 5`，见到 `chunk.py` 的「N 个批次超过 80,000 字」警告也照此重切。`--batch-chars` 只决定一批装几个**整章**（章数上限仍由 `--batch-chapters` 管），批界不会切在章节中间；某章单章长于预算时独占一批并给出提示。注意 `detected_mode` 是探测结果、`forced_mode` 是输入，两者不要混。

写证据坐标前先用 `seek.py show` 看带段号的正文：段落 = 非空行，空行不计；章节文件不含标题行，所以 `p1` 是正文第一段，不是标题。

```bash
python "<SKILL_DIR>/scripts/seek.py" --book "output/{书名}" show --ch 1-10
python "<SKILL_DIR>/scripts/seek.py" --book "output/{书名}" show --ch 7 --chars 0   # 打印整章
```

`show` 只读 `chapters/`、不读 atlas，也不接 `--json`。按关键词回原文是 `seek.py` 不带子命令的那一档，见 `references/ask.md`。

**一本书只有一个目录。** 章节、批次、`atlas/`、页面全在 `output/{书名}/` 里，后续每个脚本都只传 `--book "output/{书名}"`，不再拼 `data.json` / `chapters/` / `out/` 的路径：

```
output/{书名}/
├── chapters/ch-0001.txt …   分章原文
├── chapters-batch/batch-01.txt …  按分批划分合并的整章原文（chunk 派生，子 agent 一次 Read）
├── chunk-meta.json          分章元信息
├── out/batch-01.json …      抽取批次
├── atlas/                   档案（merge 产出：按域切片 + manifest）
└── index.html               单页地图集（build 产出）
```

书目录不存在会自动创建；`--book` 传成文件（如 `data.json`）会直接报错并给出正确写法。

支持多条目录规则自动投票：`第X章` / `第X节` / `第X卷` / `第X集` / `第X部` / `第X篇` / `Chapter N` / `一、` / `1.` 等；按命中数排序后逐条做章长校验，全都不中时按字数兜底。

**输入格式**：`.txt`（utf-8 / GBK / Big5 / utf-16 自动探测）、`.md`（`## 第X章` 这类标题也能认）、`.epub`（按 OPF spine 顺序读正文，带 DRM 的会明确报错）。三个都直接给路径即可，不用预转换。

如果识别出的章数、写出章数或字数明显不对（比如整本只切出 1 章，或输出「写出章节 0」），停下来问用户章节格式或确认 `--min-chars`，**不要猜**。

三个已知边界，遇到时如实说明而不是当故障：

- **不足 3 章的文件**会走固定字数兜底（3000 字一块），因为章号递增率无从判断。短篇/单篇属正常情况。
- **全本没有章节标题**（通篇混排）也走兜底，此时 `chapters` 是等长切片，伏笔的章号定位只能精确到切片。
- **低于 `--min-chars`（默认 300）的章会被直接丢弃**：不合并、不补位，章号保留原编号（可能出现 `ch-0001`、`ch-0003`），`chunk-meta.json` 的 `chapters_found` 与 `chapters_written` 会对不上，**只要写出至少一章，退出码仍是 0**；**一章都没写出时退出码 1**，终端和 `--json`（`ok: false`）都会给出提示。终端会逐条列出被丢的章号与字数，`chunk-meta.json` 的 `skipped_chapters` 存完整清单。一章都没写出时不会清空已有的 `chapters/` 与 `chunk-meta.json`（旧产物保持不变）。短章、样书或短篇加 `--min-chars 0`。

### 第 2 步 · 定境界体系（抽取之前，整本只做一次）

```bash
python "<SKILL_DIR>/scripts/realms.py" --book "output/{书名}" write
```

**必须在分批抽取之前跑。** 单批只看本批章段，看不到全书体系，各批各自编号，合并后必然错乱：实测某本书的前 100 章时，10 个批次里 9 个 `realms` 为空，剩下 1 个把某一级排成了最低境界。先有权威表，每批的 `power_history` 才有同一个 `realm` id 可用。

`write` 一次产出三层：

| 文件 | 谁写 | 说明 |
| --- | --- | --- |
| `realms.scan.json` | 机器 | 本轮扫描结果，可整份重写；也是下一轮的 diff 基线 |
| `realms.overrides.json` | agent / 人 | 人工结论，**不会被重扫覆盖**；不存在时按空处理 |
| `realms.json` | 合成 | 权威文件，merge 只读它 |
| `realms.pending.json` | merge 收位置，agent 写结论 | 抽取时遇到的体系外境界名；见下方「抽取时的体系外境界」 |

扫描给的是**可用初稿**，不是需要人再转一手的候选：

- 顺序来自**关系**（枚举句、上下位句、数词族），不来自内置境界序列。代码里没有境界词表。
- 体系分族：一套修为一个 `family`；外功、护体功法另建 `family`（`power_kind=external`），不混进主阶梯。
- `rank` 只是族内层次，**允许并列**（原文没写谁高谁低的，就不替作者决定），也允许不连续。
- `stages` 只从两种句式抽：「每一 X 又分 A、B、C」（全称句，挂给该族每一级）与「X 期分为 A、B、C」（点名句，只挂那一级）。抽不到就留空，不猜。
- 每条都带 `evidence`（坐标 + 引文），`check` 会验证引文真的能在原文里搜到。

然后是**人工确认**（推荐，不是闸门）：

```bash
python "<SKILL_DIR>/scripts/realms.py" --book "output/{书名}" review
```

`review` 按可疑度列出待确认项，每条给一句可执行建议。看到不对的就写 `realms.overrides.json`：

```json
{ "realms": [{ "name": "某名", "action": "exclude" },
             { "name": "某级", "action": "set_rank", "rank": 3 },
             { "name": "某级", "action": "set_stages", "stages": ["初","中","后"] }] }
```

改完跑 `realms.py --book "output/{书名}" synthesize` 重新合成，不需要重扫全文。确认过的条目写 `"action": "accept", "verified": true`。

**不要因为「前 N 章没有具名修士」删掉某几级。** 境界体系是世界设定，`power_history` 里暂时没人引用不代表它不存在。只有同义写法（同一境界的两种叫法）才合并。

**catalog 的境界段写「未生成」时，不产出权威文件**——可能是定义句的句式没命中（扫不到不代表没有），也可能是这本书确实没有修为设定（都市 / 悬疑 / 短篇常见）。对照原文确认过有的，先写 `realms.overrides.json` 再往下抽；确实没有的不要为凑结构硬造境界，`realms` 保持空数组即可。缺失权威文件时境界体系为空，抽取照常进行，不要从批次里凑一个体系出来。

**抽取时的体系外境界**：第 3 步才会读到"第 N 章某人到了某个境界"，这些境界未必在第 2 步的权威表里。遇到时照原文把名字写进 `power_history.realm`（不要编 id）；merge 会把认不出的名字收进 `realms.pending.json`（带实体、章号、备注、来源批次），并扣下相关条目不写进 `atlas/`。每批取目录时 `catalog.py` 的境界段也会列出还没结论的名字。对照原文复核后，在这个清单里给每个名字写 `status`：

- `realm`：确实是境界——补齐 `family` / `rank` / `stages`，再跑 `realms.py synthesize` 让它进入 `realms.json`，之后重跑 merge 才生效；
- `alias`：是已有境界的别名——写 `alias_of`（目标 id 或名字），重跑 merge 时相关条目改写到目标境界；
- `ignore`：不是境界——重跑 merge 时丢弃相关条目。

结论写在清单里不会丢：merge 重跑只刷新 `seen`，不动人工字段；条目也不删除，同一名字不会再当成新名字。脚本只负责召回，不替你判断一个名字是不是境界。

只想看扫描结果不写文件用 `scan`（不带子命令等同 `scan`）；校验用 `check realms.json`（相对路径先在书目录里找）。

**旧书先迁移（可选，仅旧书）**：v3 不读旧结构，新书由上面的 `write` 直接产出 v3，不需要这一步。`realms.json` 没有 `schema_version: 3` 时，先跑

```bash
python "<SKILL_DIR>/scripts/migrate_realms.py" --book "output/{书名}"
```

迁移只搬结构：旧 `order` → `rank`、id 原样保留（`power_history` 零断链）、旧的 `_` 前缀人工键
进 `meta` 与 `excluded`，产出上面三个文件（`overrides` 里全部是 accept，所以重扫也改不掉迁移结论）。

### 第 2.5 步 · 图鉴声明（可选）

图鉴是按书的类别收条目、规整字段的声明式入口（例如「异兽」「功法」这类这本书特别在意的类别）。**收哪些类别由用户决定**：

1. **用户已经指定类别**（对话里点名，或书目录预先放了 `collections.request.json`）→ 以用户列表为准，不再重复询问。请求文件里的每个类别都必须进入 `collections.json` 并标 `origin: "user"`，缺项会被 `validate.py` 报错。
2. **用户没有指定** → 读完目录与简介后，向用户询问一轮要收哪些类别（可给 2–4 个候选类别与字段草案、附建议，不替用户拍板）。用户只给类别名时，由 agent 直接补全规则与字段并开抽，不逐项打断；用户之后可改 `collections.json` 再重跑 merge。
3. agent 可在用户列表之外追加自己认为有价值的图鉴，`origin` 标 `"suggested"`。
4. 用户明确不要图鉴，或最终没有任何声明 → 不写 `collections.json`，后续流程与产物与无图鉴书完全一致。

声明写在书目录 `<书>/collections.json`（schema `collections/1`，字段见 `references/schema.md` 的「collections（图鉴）」）：

```json
{
  "schema": "collections/1",
  "collections": [
    {
      "id": "beast",
      "name": "异兽",
      "origin": "user",
      "rule": "只收原文明确出现、有名字或稳定描述的异兽；普通野兽不收",
      "examples": ["示例兽甲", "示例兽乙"],
      "entity_types": ["creature", "item"],
      "fields": [
        {"key": "等阶", "type": "enum", "values": ["一阶", "二阶", "三阶"], "aliases": ["等级"], "required": true},
        {"key": "栖息地", "type": "text"}
      ]
    }
  ],
  "assign": {}
}
```

- `entity_types` / `concept_kinds` 是允许来源（至少声明一个；可按书放宽，如器物类异兽同时允许 `item`）；`fields` 是页面与校验共用的有序字段，`enum` 必填有序 `values`，`aliases` 写旧键名（merge 时归一到规范键）。
- `rule` / `examples` 只是抽取口径，不进页面与 `atlas/collections.json` 快照；`origin` 只留在声明里。
- 声明写好后，后续每批 `catalog.py` 会多输出一节「本书图鉴」，填进 `batch_template.md` 的 `{{COLLECTIONS}}`；`lint_batch.py` 会按声明校验 `collection` 标签与字段。
- 已有书想补图鉴：可改相关批次重跑，或直接在 `collections.json` 的 `assign` 写 `{图鉴 id: [条目 id 或正名, ...]}`（merge 读回，优先于批次标签），再按 `merge → validate → build` 重跑。

### 第 2.6 步 · 属性键规则（必做，抽取之前，整本只做一次）

实体 `attrs` 是自由键值对象，必须先用一份**封闭词表**把允许写的属性键定死，否则各批各造同义键（宗门 / 门派 / 势力、当前修为 / 真实修为 / 修为），merge 后无法收敛。在写任何批次之前，按下面的硬性动作生成 `<书>/attrs.rules.txt`（UTF-8，首行 `# attrs-rules/1`）：

1. **复制种子**：把 `<SKILL_DIR>/references/attrs.rules.seed.txt` 复制成 `<书>/attrs.rules.txt`（`[canon]` 18 键 + `[transient]` 2 键：身份 / 所属 / 阵营 / 地位 / 职位 / 家族 / 种族 / 修为 / 功法 / 神通 / 法宝 / 体质 / 血脉 / 性格 / 实力 / 品级 / 持有者 / 师承；临时键 状态 / 处境）。
2. **删掉本书不适用的键**：如都市书删去修真专属的 `修为` / 功法 / 神通 / 法宝 / 体质 / 血脉；种子只是起点，不是全书通用白名单。
3. **增补本书专有键**：按本书设定登记 `所属势力` / `品阶` / `结局` 这类确实复用的键。
4. **落盘** `<书>/attrs.rules.txt`。

- `[canon]`：稳定属性键，一行一个；`[transient]`：只属于某段剧情的临时状态键（允许写，merge 时移除，不进全书 attrs）。
- **`mainStamp` / `extent` 不是内容属性**：它们是地图布局开关，代码始终允许（`LAYOUT_ATTR_KEYS`），不写进 `attrs.rules.txt`，也不属于内容词表。
- **一个概念只定一个名字**：从本书设定（境界体系、图鉴字段、种族 / 势力 / 器物等）出发，选最常用的词作规范键，不要同时收「门派 / 宗门 / 势力」「品级 / 品阶 / 等阶」这类同义词；只收会跨多个实体复用的稳定属性，一次性的长尾描述不要进词表。
- **不从批次观察里 dump 键**：规则是抽取的输入约束，不是事后归档；先定词表再抽。词表保持小（几十个），每个键短而明确。
- 写好后，每批 `catalog.py` 的「属性键约定」会列出全部规范键与临时键；抽取时 `attrs` 只能写这些键——写了词表外的键，`lint_batch.py` 直接报 `attrs_key_undeclared` error，`merge.py` 拒绝合并。
- **新键准入**：确实缺概念时由父 agent / 人改规则文件（先查重：同值集、近义、子串，可用 `novel_atlas.attrs_rules.suggest_candidates` 辅助）再继续，子 agent 不得自行加键。
- 已有书补规则：同样先按新口径写词表，再用一次性脚本清理旧批次里的同义 / 未声明键后重跑 `merge.py`。

### 第 3 步 · 原生分批抽取

由执行 agent 直接抽取（父 agent 自己写，或按下面的并行抽批分派给子 agent），不调用外部模型 API。

- **写每批之前先取权威目录**：`python "<SKILL_DIR>/scripts/catalog.py" --book "output/{书名}" --before batch-XX --out catalog.md`（`catalog.md` 落在**当前工作目录**，不在书目录）。它从已写批次做 dry-run merge，给出 merge 将会采用的实体 id / 正名 / 别名、地点 id / 名称 / level（节头列出 L1 根节点）、概念 id / kind / 正名 / 别名、未回收伏笔、境界体系与本书图鉴声明；把输出的六节填进 `batch_template.md` 的 `{{REALMS}}` / `{{CATALOG}}` / `{{PLACES}}` / `{{CONCEPTS}}` / `{{OPEN_FORESHADOWS}}` / `{{COLLECTIONS}}`（没有 `collections.json` 时没有图鉴一节，`{{COLLECTIONS}}` 留空；有 `attrs.rules.txt` 时实体目录末尾还会列出「属性键约定」词表，`attrs` 只能写其中的规范键或临时键），后续批次必须复用这些 id，概念的同义别称写 `aliases`。未触发截断的书不省略条目；长书一旦触发截断，紧凑目录按目标批次相关性排序并显式标出省略条数，同时写出 `catalog-full.md`（与 `catalog.md` 共享 `catalog-hash`）——紧凑目录里查不到的名字/地点/概念/伏笔，必须 grep 这份全量索引后再沿用 id，不要另起新 id。`--before batch-XX` 本身指明目标批次，默认按 `chunk-meta.json` 的分批划分推导章号窗口（设了 `--batch-chars` 预算时窗口随划分走；`--before` 指到还没切出的批时没有窗口，可用 `--chapters` 显式给）；串行续写或重写后期批次可用 `--for-batch` / `--chapters 41-50` 覆盖，`--max-chars` 调整紧凑目录预算。长书要并行时，先串行写第 1 批；之后每次补位派发前由父 agent 按目标批次重取目录，见下方「并行抽批」
- 按批读取：优先一次 Read 本批合并原文 `<书目录>/chapters-batch/batch-NN.txt`（`chunk.py` 已按分批划分拼好，没有该文件时再逐章读 `chapters/ch-XXXX.txt`，四位补零）。合并原文里的 `===== ch-XXXX · 标题 =====` 是分隔行，**不算段落、不是正文**；`pM` 仍按单章内非空正文行从 1 数起（与 `chapters/` 单章文件完全一致），`quote` 只摘正文、不带分隔行。按 `<SKILL_DIR>/scripts/batch_template.md` 的模板写成 `out/batch-XX.json`
- 写完立刻自检：`python "<SKILL_DIR>/scripts/lint_batch.py" --book "output/{书名}" --batch batch-XX`（批次名即可，章节目录与 `chunk-meta.json` 由书目录自动找到；`briefs-NN` / `mentions-NN` 同理），错误必须当场修，非零退出码表示不可用；`--batch` 只查本批、只报本批问题，给子 agent 自检用；所有批次写完后由父 agent 用 `--all` 归口（`--all` 只给父 agent 用，校验 `batch-*.json`、`mentions-*.json` 与 `briefs-*.json`）。`--all` 还会跑**跨批一致性**：一个地点 id 对应多个地名、id 跨表重名、`parent` 解析不到（都是 error），以及一个地名用了多个 id（warning）。这些错误 `merge.py` 也会强制拦下，且**不能用 `--allow-lint-errors` 跳过**——批次里不改，合并就过不去。证据坐标与 quote 也在这里查（与 `validate.py` 同一套规则），不用等合并后的校验；剧透词（伏笔 `content`、实体 `desc`、首现简介 `summary`）与 `power_history` 的 `note` 境界名同 `realm` id 对不上也在批次阶段给 warning/error，不等 merge 后 validate；批次残留 `desc` 报 `batch_desc_residual` warning。`merge.py` 合并前会再复查一遍，有 error 直接拒绝合并。失败会自动追加到 `out/failures.jsonl`（`--no-log` 关闭），用 `failures.py --book "output/{书名}" stats` 看错误码分布——同一错误码反复出现在多个批次，说明该改 `batch_template.md` 而不是逐批手修
- 批次的实体 id 先按本批命名，合并阶段由 `merge.py` 做同身份链接/别名归并与 id 重映射：**同名同类型不再自动合并**——目录里已有同名泛称（长老/弟子/外观/姓氏+称谓等）时，同一实体必须沿用目录 id 或写 `same_as`，不同实体必须手写可区分 id（`lint_batch` 报 `generic_name_id_required`）；**得知占位称呼的真名**时 `name` 写真名、`id` 留空、`same_as` 写目录里的旧实体 id（`merge` 视为同一实体并簇，派生 id 落到最终正名，旧 id 仍可经 `id_map` 查到）；**地点 id** 可留空（`merge` 按规范地名确定性派生，同名跨批同 id），也可以照抄 `{{PLACES}}` 里的首次 id，但不要自造 slug 或 `p_new_001` 这类流水号——自造 id 撞车时 `lint_batch.py --all` 会报「地点 id 冲突」error，merge 会拒绝合并（详见 `batch_template.md`）；**伏笔 id** 同样可留空（`merge` 按 `content` 确定性派生），回收时照抄 `{{OPEN_FORESHADOWS}}` 里的 id，或留空靠内容相似度并回原条目
- **`places` 必须带 `level`（1–4）与 `branch`（`continent` / `ocean` / `realm`）**，判定口径见 `references/place-taxonomy.md`。这两个字段 merge 不会生成、也不会推导：整批漏写，地点志会退化成平铺、地图分层只剩骨架，而 `validate.py` 只给一条聚合警告。`lint_batch.py` 会为每个缺字段的地点打 warning，当场补
- **`places[].type` 写地点语义类型**（`city` / `town` / `village` / `market` / `sect` / `cave` / `pass` / `island` / `mountain` / `water`）：决定地图自动配图与节点几何符号从哪类素材 / 形状里挑；L1 不写（由 `branch` 表达）；拿不准就**不写这个键**（写 `""` 空串会被 `lint_batch.py` 报 `place_type_invalid`），merge 后由 `places.py write` 按显式配图素材与地名规则回填；仍看不出、但能归入 10 类之一的地点，可由 agent 回原文判断后写进 `place_levels.overrides.json` 的 `type`（见第 7 步）
- **分析期不写 `desc`，首现简介写 `out/briefs-NN.json`**：主批次 `entities` / `places` / `concepts` 不再写 `desc`（残留报 warning 并在新式批次 merge 时清理）；本批首次登场的三类条目各写一条首现检查点到 `out/briefs-NN.json`（`ch == first_ch`、`window == [ch, ch]`、`summary` ≤100 字且依据首现批次原文内已知信息、`coords ≤ ch` 或省略；同名跨域写 `entity:`/`place:`/`concept:` 前缀），**本批 `first_ch` 落在章段内的条目必须全覆盖**——缺条目或整份 `briefs-NN.json` 缺失，`lint_batch.py` 报 `brief_missing_checkpoint` error、`merge.py` 拒绝合并；用 `lint_batch.py --batch briefs-NN` 自检，merge 自动汇总进 `entity_briefs`。**完整版人物 `desc` 是可选后置步骤**：需要时用 `brief.py profile-pack / profile-apply` 按书根 `bio_targets.json` 目标角色生成（身份定位 + 3–5 件代表事迹 + 末句角色评价，含标点 ≤150 字，避开「后来 / 后被 / 最终 / 结局 / 其实是 / 真相是」等回收期措辞；角色评价必须依据角色实际行为与阵营定性，如实写其善恶，不套拔高式空话；详见 `references/brief.md`）
- **实体重要度 `important`（可选布尔）**：对 `entities` 四类（character / org / item / creature）都判，只写布尔 `true` / `false`（缺省等价 `false`），别的值 `lint_batch.py` 报 `entity_important_invalid` error。判定与窗口边界：
  - **判定三问（满足任一即可标 `true`）**：① 主角或贯穿主线的核心同行者/对手，去掉该角色主线明显受损；② 对主线有持续影响的关键势力、关键器物、关键异兽；③ 跨多个篇章反复出场、有独立故事线或推动主线转折（③在本批只能看出苗头时按下一条窗口边界处理）。
  - **本批原文窗口边界**：只看本批原文（默认最多 10 章，设了 `--batch-chars` 预算时章数更少）。本批内明确是主角/核心班底的照常标；只在结尾露一面、像伏笔大人物但本批没有实际戏份的**不标**，留给 merge 后的书级复核；不要在早期批次凭印象把不熟角色标 `true`（merge 只并集不撤回，误标无法靠后续 `false` 洗掉）。
  - **反例（不标）**：一次性出场、只在他人台词中被提到、纯背景称号/传说、同族批量路人、`aliases` 里混了多个人名的误并复合实体。
  - **命名约定**：`name` 用读者最熟悉的称呼（常用尊号/外号优先于冷僻本名），本名、化名、尊号进 `aliases`（只写专称，泛称不写）；这样全书复核按「正名 + 清洗后别名」合计统计才不会漏掉「正名用本名、正文多称尊号」的角色。
  - **合并与用途**：同一实体多批出现时 `merge` 取「任一为真」（`false` 不覆盖 `true`，书级 `merge_overrides.json` 的 `important` 白名单也并入 true），输出只在为真时保留字段。用途是 merge 后经 `brief.py targets --review` 全书复核、按需 `--approve` 补标，再由 `brief.py targets --from-important` 筛 `character` 写书根 `bio_targets.json`（复核与补标完整流程见 `references/brief.md` §2）；**与首现简介完整性无关**——`important` 为 `false` 或省略的条目照样要写 `out/briefs-NN.json`，也改变不了 `brief_missing_checkpoint` 的判定
- **`aliases` 只写专称，不写泛称**：能专指这个角色才写（本名、尊号、专属外号，如「清虚公子」「红莲魔尊」）；身份、职务、外貌、类别泛称（道友、前辈、大人、少主、公子、长老、师兄、金兄、白师妹、欧阳道友、二哥、七叔、巨汉、白衣少女、宫装女子、文姓青年、李氏、宫主、童子、雷珠、巨蟒、地灵…）不指向具体的人，写进别名会污染 `aliases` 展示与提及频次统计；拿不准不写（宁缺毋滥）。`lint_batch.py` 报 `entity_alias_generic` warning 时逐条核对：是泛称就删，确为原文专称可保留（词表可能误伤）
- **可选提及伴生文件 `out/mentions-NN.json`**：若要做按阅读进度生平，在同一批分析上下文中顺带产出 `out/mentions-NN.json`（只记 `character` 人物实体；字段与规则见 `scripts/batch_template.md` 末尾与 `references/brief.md`），写完用 `python "<SKILL_DIR>/scripts/lint_batch.py" --book "output/{书名}" --batch mentions-NN` 自检；主批次 `batch-NN.json` 不加字段。不给也能正常 merge 与出页面
- 已存在且章号完全对得上的批次直接跳过，支持断点续跑
- 写到批次文件后丢弃原文，**不要一次把整本书塞进上下文**
- 不写 `batch-XX.failed.json` 之类的失败留证文件；如果一批反复写不对，标记该批未完成并在最后报告
- 续跑先看 `out/batch-*.json` 实际有哪些批次（文件名即批次号，`lint_batch.py --all` 能一次性报出缺章与坏批）。`progress.json` 由 `merge.py` 写，**首次合并之前没有这个文件**，别拿它当抽取阶段的进度来源

**并行抽批：长书默认，短书串行**

批界只落在章节边界（默认每批最多 10 章，设了 `--batch-chars` 预算时按字数少装几章），是**正确性边界**，不是并发边界。100 章 / 20 批以上时把批次分给多个子 agent 并行抽取，产物与串行完全一致——实体 id 与别名由 merge 归并；地点 id 不会重映射，必须跨批唯一。只有一个批次时父 agent 自己写，不为委派而委派。

- **先串行第 1 批再分发。** 第 1 批由父 agent 自己写并取权威目录（见上文「写每批之前先取权威目录」），之后其余批次才分派；否则各批各起一套 id，合并期全是别名冲突。
- **每次派发前刷新目录。** 父 agent 按目标批次重跑 `python "<SKILL_DIR>/scripts/catalog.py" --book "output/{书名}" --before batch-NN --out catalog-batch-NN.md`，产出该批专属的 `catalog-batch-NN.md` 与 `catalog-batch-NN-full.md`（`catalog.py` 从 `--out` 文件名推导 `-full` 索引名），把这一对绝对路径写进任务。目录按批次版本化、不再共享可覆盖文件，避免并发刷新时前一个子 agent 手里的 `catalog-hash` 与文件对不上；子 agent 只读自己那一份。同时跑 `python "<SKILL_DIR>/scripts/failures.py" --book "output/{书名}" hints`：有输出就把这几行（前面批次 lint 犯过的错）附进任务，没有失败记录不用附。
- **一批只有一个写者。** 每个 `batch-XX.json` 只能由一个子 agent 写，避免并发覆盖；分派前先列出批次表。
- **prompt 必须自包含。** 给子 agent 的指令带上：`<SKILL_DIR>` 绝对路径、批次号与章节范围、本批合并原文 `chapters-batch/batch-NN.txt` 的绝对路径（没有则给本批 `chapters/ch-XXXX.txt` 清单）、`scripts/batch_template.md` 路径、工作目录下 `catalog-batch-NN.md` 与 `catalog-batch-NN-full.md` 全量索引的绝对路径、`failures.py hints` 输出（有失败记录时）、输出路径、单行 JSON 输出要求（不缩进、不换行）、JSON 自检要求，以及「只读本批章节、不要读其他批次、不要调用外部 API」。紧凑目录读进上下文；全量索引不注入，查不到 id 时按模板硬规则 grep。
- **并行度 4–8。** 按机器和额度调，不要一章开一个 agent；子 agent 之间不共享上下文，命名不一致属正常，交给 merge 归并。
- **滚动补位，不设波次栅栏。** 保持并行槽位常满：任一子 agent 返回即验收，通过后立刻把下一个待抽批次分派出去，不要等同一波全部回来再发下一波；批次队列按批次号顺序发放、每批只发一次，一个慢批次只占一个槽，不得拖住其余槽位。
- **父 agent 只做四件事。** 拆批次表并分派 → 逐批验收（JSON 可解析、章号齐全、`lint_batch.py` 无 error 才算收；失败批次回派重写，不写 `batch-XX.failed.json` 之类的失败留证）→ 汇总进度并重跑失败批次 → 单点执行第 4 步 merge，不要并行 merge。每次刷新目录后父 agent 跑 `lint_batch.py --book "output/{书名}" --all` 做跨批归口；有 error 时阻断后续派发，先修批次再继续，warning 不阻断。全部批次收齐后的收口顺序固定：`lint_batch.py --all` 无 error → 单点 `merge.py` → 读 `merge-log.json` 的 `summary.alias_name_conflicts`（`alias_conflicts` 看明细；确属同一人的写进 `merge_overrides.json` 的 `merge` 后重跑 merge）→ `validate.py` 无 error 再进入构建/导出。
- **子 agent 同样受硬性约束。** 只读当前批次的合并原文（或本批 `chapters/ch-*.txt`），写完落盘就丢弃原文；整本塞进子 agent 的上下文等于没拆。

没有子 agent 能力时按原样串行即可，流程和产物不变，只是慢一些。

`merge.py` 会自动固定 `meta.model=manual`、`meta.cost_cny=0`，不需要额外参数。

### 第 4 步 · 合并

```bash
python "<SKILL_DIR>/scripts/merge.py" --book "output/{书名}" --genre 仙侠 --platform 起点
```

**一次就够。** `merge.py` 会自己读第 2 步写的 `<book>/realms.json`，把体系注入并把 `power_history` 应用到实体上。

`merge.py` 做四件事：同身份链接（同有效 id / `same_as`）与别名归并（同名同类型不再自动合并；别名↔别名共用一个也并簇；被合并掉的正名进 `aliases`；泛称正名两边都留空 id 派生出同一个 hex id 的撞车不算身份，记 `derived_collision`）、关系重映射与去重、伏笔去重与 id 派生/唯一化、按派生规则重算 `status`。合并前会逐批复查 lint，有 error 直接拒绝；目录里若有 `mentions.json` / `spatial.json`，提及轨迹、地点和示意坐标也会一并并入。每次 merge 还会套用伏笔人工回收注记 `foreshadow_overrides.json`，并写出复核清单 `foreshadow-review.json`（见下）。

**关系按无向去重。** 同一对实体 + 同一 `type`，不管谁写在 `s`、谁写在 `t`，都并成一条：`weight` 取最大、`confidence` 取最差、`first_ch` 取最小、`evidence` 取并集。批次各自独立抽取，同一件事换个语序写、或后续批次补一条新证据，都不会多出一条关系——所以抽取时不必纠结 `s` / `t` 的先后，把新证据挂上去就行。

只写 `atlas/`，不再写全量 `data.json`；`validate.py` 直接从 atlas 加载全部域做校验。

**合并出口同时写 `atlas/`**：按域拆成 `meta.json` / `chapters.json` / `entities.json` /
`relations.json` / `places.json` / `concepts.json` / `foreshadows.json` / `realms.json` /
`knowledge.json` / `volumes.json` / `spatial.json`，并写带条数与校验和的 `manifest.json`。
写入是原子切换，不会留下半成品。agent 查数据只读切片：

```bash
python "<SKILL_DIR>/scripts/slices.py" --book "output/{书名}" list
python "<SKILL_DIR>/scripts/slices.py" --book "output/{书名}" check
python "<SKILL_DIR>/scripts/slices.py" --book "output/{书名}" read entities --names "某角色" --fields id,name,first_ch
```

`read` 默认精简字段、默认 limit 20；不要为查一个人把整份档案读进上下文。`list` / `check` 是可选的：想看有哪些切片、或怀疑切片与 `manifest.json` 对不上时才跑，主线不要求。

误并/漏并可写书目录下的 `merge_overrides.json`（merge 先读）：

```json
{"merge":[["e_a","e_b"]],"split":{"e_x":["e_y"]},"canonical":{"e_cluster":"e_wanted"},"important":["e_hero"]}
```

四个键都可省：`merge` / `split` / `canonical` 管归并，`important` 是书级重要度补标白名单（最终实体 id 数组，merge 时与批次 `important: true` 取并集且只 `true` 输出，可用 `brief.py targets --approve` 自动并入而不用手改）。若 `important` 里的 id 在本次 merge 最终实体中不存在（如归并变化换了 id），merge 仍完成并在终端提示、`merge-log.json` 的 `summary.important_override_missing` 记数量、顶层 `important_override_missing` 记缺失 id 列表，按正名重新 `--approve` 即可修正；`important` 不是字符串数组时 merge 直接报错退出、不产出。

主记录默认按「正文全文提及频次高 > 首现章早 > 出现批次早」选（无 `chapters/` 正文时退回批次摘要命中数），`canonical` 可覆盖。每次 merge 还会写 `progress.json`。

**merge 后的伏笔复核（`foreshadow-review.json` → `foreshadow_overrides.json`）**：每次 merge 在书目录写 `foreshadow-review.json`，收录全部 `overdue` 伏笔（`id` / `content` / `plant_ch` / `last_mention_ch` / `thread` / `importance` / `keywords`），每条标 `signals`——`same_thread_paid`（同 `thread` 内有 `paid` 条目）、`high_importance`（`importance ≥ 0.8`）、`long_span`（`last_mention_ch - plant_ch ≥ 50` 章）——并按信号数排序；终端只打印候选数。发现某条其实已回收：回原文核对回收段，在书目录写 `foreshadow_overrides.json`（数组，每条 `{"id": "f_xxx", "payoff_ch": 30, "payoff_p": 2, "note": "可选"}`；`payoff_p` 是回收章内第几个非空正文行），重跑 `merge.py` 生效——merge 按 `chapters/` 原文回填 `payoff_evidence`（`coordinate` + 该段前 ≤120 字逐字前缀）并把该条派生为 `paid`，下次复核清单里不再出现。不改源批次、不直接改 `atlas/`。注记不合法（`id` 不在台账/重复、条目 `evergreen` 或已 `paid` / `dropped`、`payoff_ch ≤ plant_ch` 或超过已分析末章、`payoff_p` 越界、缺 `chapters/ch-XXXX.txt`、未知字段）时 merge 报错退出、不写 atlas。

**merge 后书级 `important` 复核（可选，建议长书执行）**：逐批抽取只看本批章段，漏标尊号错位角色、误标露面角色都靠这一步兜底——跑 `brief.py --book "output/{书名}" targets --review`（只读，不改动书目录）拿到「已标重要角色（带红旗）」和「未标候选 Top N」两张表，agent 结合全书视角核对别名贡献构成与红旗（必要时问用户），确认要补的角色后跑 `brief.py targets --approve "角色A,角色B"` 写入 `merge_overrides.json` 的 `important`，**重跑一次 `merge.py`** 生效；之后要生成人物生平时再跑 `brief.py targets --from-important` 写 `bio_targets.json`。

**merge 后复核别名并簇（建议长书执行）**：脚本的别名并簇只拦 `split` 和同批共现，其余靠这一步兜底——类型、首现章这类信号拦不住真误并，还会误伤改名、换形态的同一个角色。merge 收尾会报「别名并簇 N 条」；打开 `merge-log.json` 的 `alias_merges`，每条带两侧的 `type` / `first_ch`。`reason` 为 `shared_alias` / `alias_bucket_evidence` 的是脚本自动并的，逐条看：两侧首现章差得远、别名像普通名词或动作描写（一道血光、一片黑鳞这类）的，用 `seek.py` 回原文确认。`whitelist` 的是以前写进 `merge_overrides.json` 的，抽查一遍。确属误并就在 `merge_overrides.json` 的 `split` 里写下这一对，白名单写错的把那一对从 `merge` 里删掉，然后重跑 merge——atlas 每次整目录重生成，直接改它没用；不写 `split`，这条误并每次重跑都会重现。

**别名撞上他人正名时不并簇。** 某个实体的 `aliases` 里出现另一个实体的正名（A 的别名写着 B 的正名）时，merge 不再靠 `desc` 里是否点名 owner 判断别名桶，也不允许借别名↔别名分支或同批共现绕过冲突。默认保守：目标有独立记载（`attrs` / `power_history` / `lore` / `collection`、不含化名/外号/绰号等自述词的 `desc`，或自身是关系端点）、双方同批出现或已 `split`、目标全文提及频次与 owner 主名接近（不低于 owner 主名的 1/10）时，只记冲突、两条保持独立：终端打印前几条，`merge-log.json` 的 `summary.alias_name_conflicts` 给总数、`alias_conflicts` 给全部明细（含 `reason`：`cooccur` / `independent` / `frequency_ratio` / `not_bucket`，以及 `owner_mentions` / `target_mentions` / `cooccur_chapters` 诊断字段）。确实是同一个人的，在 `merge_overrides.json` 的 `merge` 里显式写一对即可并簇（记录 `reason: whitelist`）；仅无独立记载的纯称呼占位桶、无同批共现、且目标正名全文提及频次明显低于 owner 主名（`< 1/10`）时，才按别名桶证据自动并簇（`reason: alias_bucket_evidence`）。

**外貌/称谓/器物类泛称不进别名索引。** 「巨汉」「黑脸汉子」「锦衣中年修士」「宫装女子」这种「衣着外貌修饰 + 人称」，单字前缀或复姓 + 称谓（白师妹、金兄、青道友、欧阳道友、徐某），排行亲属（二哥、七叔、四师母），身份词（宫主、童子、老妪、侏儒），以及器物兽类的「修饰 + 类别」（雷珠、巨蟒、银色傀儡、古灯）都不指向具体人；两个无关角色或器物各自都有这类别名时，会在别名层串成一条链被一起合并，所以默认视为泛称、不参与别名并簇。两字以上名字/尊号 + 称谓（如「清虚大人」）仍按专称处理。

书目录下若有可选的 `spatial.json`（`meta` / `places` / `spatial_relations`，及可选 `map_layout`，字段见 `references/schema-spatial.md`），merge 会把其中 atlas 没有的地点 id 追加进 `places`（已存在则报冲突并跳过），`spatial_relations` 与 `map_layout` 原样写进 atlas 的 spatial 切片并校验引用的地点 id；没有该文件时，spatial 切片的 `spatial_relations` 为 `[]`，`map_layout` 缺失则 2D 回退拓扑。

境界体系以第 2 步的 `realms.json` 为准。合并输出里有一行 `境界体系 N 级（来自 realms.json）`，数字对不上就是体系没写进去。抽取时写进 `power_history.realm` 的体系外名字会在这一步收进 `realms.pending.json`、扣下不写进 `atlas/`，并在终端报出待处理数量；到清单里写结论后重跑 merge 即可生效（见第 2 步「抽取时的体系外境界」）。

书名 / 作者 / 题材 / 平台 / 状态写在书目录的 `meta.json`：第一次 merge 传的标注会落盘，之后重跑省略它们也不会被重置。要改就在命令行传一次，值会写回 `meta.json`；`atlas/meta.json` 每次都按「命令行 > `meta.json` > 默认」重算。合并输出里的「状态 …（来自 meta.json）」标明这次用的是哪来的值。

`--status` 默认「完结」：连载中的书第一次 merge 带 `--status 连载中`（或直接写进 `meta.json`）；都不给时终端会提示这是默认值，页头也会显示「完结」。

**重跑前后要对比时（可选）**：改了规则、换了版本或重跑 merge 之前先存一份快照，跑完再存一份，`diff` 会列出新增、删除与同名对象换 id。首次拆书不需要。

```bash
python "<SKILL_DIR>/scripts/snapshot.py" --book "output/{书名}" save --label before-merge   # 重跑前
python "<SKILL_DIR>/scripts/snapshot.py" --book "output/{书名}" save --label after-merge    # 重跑后
python "<SKILL_DIR>/scripts/snapshot.py" diff "output/{书名}/versions/v1.json" "output/{书名}/versions/v2.json"
```

### 第 5 步 · 提及追踪（决定超期判得准不准）

```bash
python "<SKILL_DIR>/scripts/mentions.py" --book "output/{书名}" apply
```

这一步补 `last_mention_ch`：回全文找每条伏笔的指纹词最后一次出现在第几章。

**为什么必要**：只按「埋了多少章」判超期会大面积误报。第 7 章埋、第 196 章还在提的主线伏笔不该报警，第 20 章埋、第 73 章后再没提的才该。实测同一本书，只用埋设跨度判出 37 条超期，加上沉默时长后是 23 条，且剩下的是真问题。

指纹词的挑法：`mentions.py` 会从伏笔描述里取**出现的实体名**，按稀有度过滤掉「韩立」这类满篇都有的名字，留 1–3 个只在少数章节出现的（如「抽髓丸」「眨眼剑谱」），并把结果**覆盖写回** `foreshadows[].keywords`。批次里手填的 `keywords` 不会被采用，只当抽取阶段的参考；描述里没有任何实体名时这条伏笔追不到，`last_mention_ch` 不写，判定退回埋设章，偏保守。

`apply` 会直接写回 `atlas/` 并重算 `status`，不用再跑一次 merge；只想看统计用 `report`，只反查地点首现章用 `places`。

**想做按进度生平 / 完整版人物介绍**：首现简介由分析期 `out/briefs-NN.json` 自动汇总进 `entity_briefs`；之后可选按 `bio_targets.json` 目标角色用 `brief.py` 生成：`pack → apply` 写 50 章窗口检查点（不再生成单章首现检查点），`profile-pack → profile-apply` 写完整版人物介绍；全流程与 `show` / 补跑方法见 `references/brief.md`。

### 地图视图（交给 `references/map.md`）

地图渲染单独放在 `references/map.md`。拆书阶段只负责生成合法的 `spatial_relations` 与 `map_layout`，不要在这里维护视觉参数、素材清单或标签字号。

- `spatial_relations` 的方向/距离/包含必须有原文证据，不得编造；没有原文句子就留空。
- `map_layout` 的字段规则（`mode` / `canvas` / `regions` / `nodes` / `terrain` / `routes` / `time_slices` / `atlas` / `stamps`）见 `references/schema-spatial.md`。
- 示意 2D 的坐标可以随机/自动摆放，但只要求尊重 `places.parent` 包含关系；不写回 `places`、不当证据展示、不显示比例尺/经纬度，「旁边」「一天路程」不得折算成里数或像素。
- 地图的 atlas 配置、清单资产 + 9 类代码/SVG 分工、层筛选、缩放 LOD、构建与浏览器验收，一律读 `references/map.md`；渲染规则以 `references/web-contract.md` 为准。

### 第 6 步 · 校验

```bash
python "<SKILL_DIR>/scripts/validate.py" --book "output/{书名}"
python "<SKILL_DIR>/scripts/validate.py" --book "output/{书名}" --first-ch   # 有 chapters/ 时
```

校验失败只报告具体哪条不合法，**不要自行"修一下"**。空间关系与地图的校验规则见 `references/schema-spatial.md` 的「validate 空间规则」「validate 地图规则」。

`--first-ch` 用 `chapters/` 原文反查每个地点的实际首现章，与 `first_ch` 不一致的进「首现」警告（实测一本 800 章的书能翻出几十条，多数是把「建立条目章」当成了首现章）。逐条核对后回写 `first_ch`，不要整批替换。

「证据」类问题说明证据不可用：坐标写法不是 `chN` / `chN:pM`、章号越界、段落号超过该章段数、`quote` 为空/超 120 字/含换行，或 `quote` 不在该坐标指向的那一段，都是**错误**，会挡住 `merge` 与出图。`quote` 在第 N 章整章里都找不到才是警告——重新分章、文本版本差异都可能是原因，要人判断改坐标还是改文本。关系与伏笔的证据都必须是 `{coordinate, quote}`（伏笔可为 `null`）；只写坐标会被直接判错。这些要回原文修，不能改校验规则绕过。章末钩子的 `hook_evidence` 由 `merge` 按批次 `hook_p` 从 `chapters/` 原文回填，落档后 `validate` 同样核对它的坐标与引文；旧书无 `hook_evidence` 时跳过。没有 `chapters/` 原文时（投影副本、只分发 `atlas/`）段落与 `quote` 相关的检查自动跳过。

### 第 7 步 · 地点 level / branch / type（agent 主导）

`places.py write` 把结构上能确定的 level / branch 与语义类型 `type` 回填进 `atlas/`（`--report` 给出两段的逐条推导清单），`places.py check` 是出图前的硬门槛：退出码 1 表示还有地点定不了级或类型越界。`validate` 只能判 `parent` 结构是否合法，判不了地理关系对不对，剩下的由 agent 读简介和原文判断；`audit` 是为此准备的只读视图，**使用时机：`check` 退出码 1，或想核对地理父子关系时**，主线不要求。

```bash
python "<SKILL_DIR>/scripts/places.py" --book "output/{书名}" write --report "output/{书名}/places.md"
python "<SKILL_DIR>/scripts/places.py" --book "output/{书名}" check
python "<SKILL_DIR>/scripts/places.py" --book "output/{书名}" audit --report "output/{书名}/place-audit.md"   # 可选
```

`audit` 给三样东西：

- **根节点**：只有大陆 / 海域 / 界面 / 独立异空间可以当 L1。国家、岛屿、坊市、宗门、洞府、石室出现在根上，基本就是缺父级。单一场景作品（短篇、都市单城、悬疑一镇）可以把唯一场景作为全书地理范围根，按 L1 处理，不必虚构上位大陆。
- **结构问题**：断链、缺 level、L1 有父级、L2+ 缺父级、L4 结构当根。跨级（L3 直接挂 L1）是合法关系，不再算结构问题；子级类型低于父级只作提示，不阻断。
- **简介线索**：脚本扫 `desc`，把提到的其他地点、语气（包含 / 邻近）和当前父级一起列出来。「包含」语气是较可能线索，「邻接 / 方向参考」通常不是父级。脚本不判定、不写回。

逐条判断要回原文，不要只信简介：

1. 简介写「X 内 / X 中 / X 上 / 位于 X / 属于 X」→ X 可能是地理父级。
2. 简介写「X 附近 / 与 X 交界 / 相邻 / 隔 X / 通往 X」→ 邻居、方向或连接关系，不是父级。
3. `level` 是地理类型，不是 parent 深度：父级 `level` 可以跨级（L1 下直接挂 L3 城池），不要为了「补级」虚构中间层；同 level 嵌套要有明确包含关系（宗门下堂口、岛上城池、秘境分区）。
4. `attrs.所属` 是政治 / 势力归属，不是地理父级；势力有驻地地点时挂驻地，不挂实体 id。
5. 简介里提到但原文没写的，以原文为准；简介可能只是在说邻国、邻接或势力范围。
6. 首现倒挂（父级 `first_ch` 晚于子级）多数是父级地名出现得晚，回原文确认，不要为了让顺序好看改错章。

确认后把结论写进书目录的 `place_levels.overrides.json`（按地点 id 写 `level` / `branch` / `parent` / `type`），再按 `merge → places write → validate → places check` 重跑。`places write` 会把 level / branch / parent 的推导结果同时写进 atlas 和这个文件，`type` 的自动推导只写 atlas（不灌进 overrides）；**已有的条目一律不动**——所以 agent 改过的结论不会被脚本覆盖。只改 `atlas/` 会被下次 merge 冲掉。拿不准的保持现状，在 `place-audit.md` 里记一句为什么不动。

`audit` 的退出码只反映结构问题；简介线索是给 agent 判断的，不会因为没改而失败。`places.py ... check` 才是出图前的硬门槛：退出码 1 表示有地点定不了级（缺父级容器、父级自己也缺，或把宗门 / 洞府 / 殿阁写成了 L1 根）或语义类型越界。要一次补掉能确定的部分就把子命令换成 `write`（只写结构上无争议的推导，拿不准的留空并列进 `--report` 的清单），别为了让校验通过给地点硬凑深度。`type` 先让 `write` 回填：名称带类型词或显式配图素材带 `place_type` 的会自动补上；仍看不出、但能归入 10 类枚举之一的地点（如 `地渊` → `water`、`玄冰岛` → `island`），由 agent 回原文判断后写进 `place_levels.overrides.json` 的 `type`（人工结论优先，`merge` 套用、`write` 不覆盖）；10 类里没有设施 / 建筑类，演武场、树屋、赌石场这类没有合适类型就保持留空（地图画普通点）。缺 `parent` 但 `attrs` 写了所属势力时，`write` 会查该势力在 `entities` 里的驻地（`驻地` / `山门` / `所在地`），驻地在 `places` 里就把父级回挂过去——势力可以同时是组织和地点，但 `parent` 只写地点 id。不带子命令时默认 `check`，只读。

### 第 8 步 · 构建视图

```bash
python "<SKILL_DIR>/scripts/build.py" --book "output/{书名}"
```

把 `atlas/` 内嵌进 `template/viewer.html`，再内联 `template/viewer.js` 与样式，产出单文件 `index.html`（名字固定，不传 `--name`）。仓库把渲染模块平铺在 `template/*.js`，构建时按文件名拼成 `template/viewer.js`；安装包里是合并后的单文件。
构建前会自动跑一次 `validate.py`，再跑地图审计（`atlas_map.py audit` 那一套），任一有错误都拒绝出图，失败信息会指明跑 `atlas_map.py audit` 看明细；确实需要临时预览才加 `--skip-validate`。地图审计在大书上比较慢，`build.py` 因此会多花一些时间；`atlas_map.py regen` 与 `spatial-sync --build` 在自己审计通过后重建页面，不会重复审计。
**页面只由走完的流程产出。** 两个前置条件不满足时 `build.py` / `export.py` 都直接拒绝、不写文件：`atlas/` 不存在（还没 merge，提示里按「有批次 → merge」「只有 data.json → migrate」「都没有 → 回第 1 步」分三档），或 `atlas/` 比 `out/batch-*.json` 旧（补了批次却没重跑 merge，提示先 merge）。确实要看半成品才加 `--allow-stale`，别拿它当默认。
默认就是单文件（数据与素材都内嵌）。要站点形态用 `--delivery assets`（素材走 `assets/`）或 `--delivery link`（数据切成 `atlas-web/*.js` 按域加载）；link 形态会在首屏后空闲时预取全部切片，当前视图优先，切栏目通常不再等网络。
同目录若残留旧的 `atlas.html`，构建只提示不删除——确认新页面没问题后自行删掉即可。
`merge.py` 会同时生成 `merge-log.json`，记录实体归并簇、别名依据、输入/输出数量，便于回查。

### 第 9 步 · 疑点索引与截断副本

**可选。** 要复核疑点，或只想发布前 N 章时才跑；只拆书出页面可以跳过。

```bash
python "<SKILL_DIR>/scripts/anomalies.py" --book "output/{书名}"
python "<SKILL_DIR>/scripts/project.py" --book "output/{书名}" --cutoff 50
```

- `anomalies.json` 只产疑点，不给改稿建议；每条必须有 `evidence`，没有证据不进入索引；`rule_error` 这类规则自身报错可例外。
- **只看前 N 章的一等入口**：`project.py --cutoff 50`（默认产出 `output/{书名}/project-50/`）。它一次完成文本安全投影、地点祖先闭包、`coverage` 重算和 `validate`；`--text strict` 会隐藏全书视角简介。产物是 atlas 形态的书目录（`atlas/` + `manifest.json`），可直接 `build.py --book "output/{书名}/project-50"` 出单页地图集，`validate` / `export` 同样直接认；不需要再 migrate。不要再手写 build-50.py。
- 页面自带的进度条只是浏览器内投影，完整数据仍在文件里；要真正只发布前 N 章，必须用 `project.py` 生成冻结副本再分发。
- 疑点报告在已分析 < 100 章时会写 `disabled_reason`（阈值 50 章 > 最长沉默），首页横幅会提示「0 条不等于没问题」。
- 疑点复核交给 `references/audit.md`，不要在 analyze 里做“已修/误报”工作流。

***

## 参数（以脚本实际支持为准）

所有脚本用同一个 `--book "<书目录>"` 指书；`--out` 多数是**目录**，`catalog.py` 与 `failures.py export` 例外，写的是文件。`--out` 的解析口径全脚本统一：**给了相对路径按当前工作目录解析**，不按书目录；完全不传时才是书目录下的默认位置（`export` 的 `export/`、`project.py` 的 `project-N/` 等）。逐脚本的参数、默认值与子命令不在这里重复：看 `references/cli-contract.md`（由各脚本的参数定义生成）或 `脚本.py --help`。

**批宽由 `chunk.py` 的参数定，续跑不是脚本参数**：默认每批最多 10 章，长章书用 `--batch-chars` / `--batch-chapters` 设定并写进 `chunk_params`（只属于 `chunk.py`，其他脚本不认识）；已完成批次跳过、读 `progress.json`（由 merge 生成）决定从哪批继续，属于执行 agent 的工作方式。预算模式下批号按保留下来的章从 1 顺序编，用 `--range` 从中间切时从 batch-01 起；默认模式按全书章号（`--range ch50-` 从 batch-05 起）。不要把不存在的 `--batch-size` / `--resume` 传给脚本，会报 `unrecognized arguments`。

***

## 硬性约束

1. **不要把整本原文塞进上下文。** 抽取由执行 agent 按批（本批章段）读取 `chapters/` 下的单章文件，写完批次 JSON 就丢弃原文。哪怕用户要求“你先读一遍整本”，也拒绝并解释：百万字读不进上下文，分批才可靠。
2. **不要内嵌原文到产物。** `index.html` 只含结构化数据，原文用坐标引用（`ch03:p12`）。
3. **不要跳过校验。** 数据不合法时 viewer 会崩，用户只会看到白屏。
4. **不要自己编造人物关系。** 抽取不到就留空，宁可图谱稀疏，也不要幻觉。
5. **证据方位不编造；示意 2D 可随机摆放。** `spatial_relations` 只吃带原文证据的 `direction` / `distance` / `contain` / `adjacent`；没有原文句子就留空，证据不足的层留在拓扑。`map_layout` 只表达 `places.parent` 包含关系，原文没写方位时可以随机/自动摆放，但必须避开建筑 stamp、题签和其他节点标签；示意坐标不写回 `places`，也不当成证据坐标展示。

***

## 失败处理

| 情况          | 处理                            |
| ----------- | ----------------------------- |
| 分章数明显错误     | 停下问用户章节格式                     |
| 有短章被丢弃      | 看终端列出的章号，确认是否为原文真有短章；是就 `--min-chars 0` 重跑 |
| 单批 JSON 不合法 | 重写该批；连续失败则标记未完成，最后报告"共 N 批失败" |
| 别名消解召回率低    | 报告给用户，人工补 aliases 后重跑 merge   |
| 两个角色被并成一条   | 查两侧是否共用职务/外貌/姓氏描述别名（大长老、老怪物、冷艳女子、文姓青年等）：这类别名已不参与并簇；同批次共现的记录也不会被别名连起来；同名同类型已不再自动合并（除非同显式 id / `same_as` / 别名证据）。若仍被并，看 `merge-log.json` 的 `same_id_merges`、`same_as_merges`、`alias_merges` 与 `clusters` 依据，确属误并写 `split` 或改别名/正名 |
| 境界顺序不对      | `realms.py review` 找可疑项，在 `realms.overrides.json` 写 `set_rank`，再 `realms.py synthesize`；不要手改 `realms.json`（下次合成就没了） |
| 中途中断        | 已完成批次保留，重跑只补缺失/未完成批次          |
| 校验失败        | 报告具体字段，不自行修改                  |

***

## 已知限制（要主动告知用户）

- 超长篇的耗时取决于执行 agent、机器和章节长度，不提供固定分钟数
- 别名消解在人物超过 500 个时准确率会下降
- 古文 / 半文言作品的实体抽取质量明显低于现代白话
- 第一版不支持 epub 里的图片和注释
- 只拆部分章节时，超期阈值按已拆章数算（不是全书），沉默时长也只统计到已拆章为止
- 约 20% 的伏笔描述匹配不到实体名，退化成按埋设章判定，会偏保守

***

