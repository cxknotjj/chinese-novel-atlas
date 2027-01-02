# Novel Atlas · 完整执行流程

> 本文是**仓库根**的开发执行手册，不随 skill 安装包分发；装好的 skill 以 `references/analyze.md` 为准。两者步骤应保持一致，改流程时同步改这两处。本文是从拿到一本小说到产出全部交付物的完整路径：一条主路径（拆书 analyze）+ 五条后续流程（问书 ask / 疑点复核 audit / 跨书对比 compare / 导出 export / 地图 map），并标出每步的**可选动作**。
>
> 命令里的 `<SKILL_DIR>` 是当前加载到的 skill 目录（装完即可用，**不需要 clone 仓库**），产出路径 `output/{书名}/` 相对当前工作目录。**先 cd 到工作目录再跑**，所有路径加双引号（书名常带空格）。约定见 `SKILL.md`，字段语义见 `references/schema.md`，空间/地图字段见 `references/schema-spatial.md`。本文不写易变数字（实体数、警告数、耗时），以当次脚本输出为准。
>
> **按需执行**：用户只要拆书就走主路径到出页面；问书/复核/对比/导出/地图是书拆好之后各自的后续流程，不必全跑。每一步的可选动作标了「可选」，其余是那一步的必要动作。
>
> 大阶段（`# 阶段 N` / `# 流程 X`）拆成若干子阶段（`## 2a` / `## E3` 等），每个子阶段开头用列表列出 **输入** / **产物** / **中间文件 / 日志** / **模型输出** / **脚本输出** / **脚本文件**；可选动作放在大阶段末尾，以 `## 可选 · <步骤>` 单独成节，同样用列表注明输入、产物、中间文件/日志与模型/脚本分工；「模型输出：无」表示该部分全部由脚本完成。

## 六个流程的关系

```text
小说原文
   │
   ▼  【主路径 analyze】分章 → 定境界 → 分批抽取+自检 → merge → 提及 → validate → build
   │
   └──► output/{书名}/atlas/   ← 最终产物（merge 生成，不要手改），六个流程共用
            │
            ├─【ask】   结构化查人/境界/伏笔/关系，查不到才回原文 seek
            ├─【audit】 疑点索引 → 复核标记 →（可选）联网核对
            ├─【compare】两本已拆的书并排比指标
            ├─【export】 设定集 md/csv/html、静态站、按 N 章截断副本
            └─【map】    spatial.json + map_layout → 审计 → 出图 → 浏览器验收
```

前置自检（装完先跑一次，能列出资产即安装正常）：

```bash
python "<SKILL_DIR>/scripts/atlas_map.py" info
```

书目录长这样，后续脚本都只认 `--book "output/{书名}"` 这一层：

```text
output/{书名}/
├── meta.json            书身份（书名/作者/题材/平台/状态）
├── atlas/               按域切片 + manifest（merge 生成的最终产物，不要手改）
├── chapters/ch-*.txt    分章原文
├── out/batch-*.json     抽取批次
├── chunk-meta.json / realms.json / anomalies.json
├── place_levels.overrides.json  地点 level 的人工结论（优先级高于脚本推导）
├── foreshadow-review.json  伏笔复核清单（merge 每次重写；overdue + 信号排序）
├── foreshadow_overrides.json  伏笔人工回收注记（可选输入，merge 读取）
└── index.html           单页地图集（build 产出）
```

**数据不对时改哪里**：`atlas/` 每次 merge 都整体重建，手改会被冲掉；按要改的内容找下面的输入文件，改完重跑 `merge.py`。

| 要改什么                              | 改哪个文件                                                         |
| --------------------------------- | ------------------------------------------------------------- |
| 人物/势力误并、漏并、主记录选错                  | `merge_overrides.json` 的 `merge` / `split` / `canonical`      |
| 境界顺序、补境界、体系外境界结论                  | `realms.overrides.json`；清单里的结论写 `realms.pending.json`         |
| 地点的 `level` / `branch` / `parent` | `place_levels.overrides.json`（先跑 `places.py audit` 看线索） |
| 地图布局、地点与空间关系                      | 书目录 `spatial.json`（不是 `atlas/spatial.json`）                   |
| 伏笔已回收但没连上（overdue 复核） | 先看 `foreshadow-review.json`，确认后写 `foreshadow_overrides.json`（不改批次、不改 `atlas/`） |
| 人物、地点、伏笔的抽取内容                     | 对应的 `out/batch-XX.json`                                       |
| 书名、作者、题材、平台、状态                    | `meta.json`                                                   |

---

# 主路径 · analyze：把小说编译成设定地图集

# 阶段 0 · 前置检查（必做）

- **输入**：用户给定的原文路径与分析范围；`<SKILL_DIR>/atlas-kit/manifest.json`
- **产物**：无（仅确认范围与安装自检）
- **中间文件 / 日志**：无
- **模型输出**：与用户确认分析范围、报告批次数（对话内容）
- **脚本输出**：无文件（stdout：`atlas_map.py info` 资产清单）
- **脚本文件**：`scripts/atlas_map.py`

确认三件事，任一不满足就停下问用户：Python 3.10+（只用标准库，无需 API key）、目标文件存在且是文本（.txt/.md/.epub）、分析范围明确（全书还是前 N 章；长书先确认）。先跑分章拿真实章数与字数，按每批默认最多 10 章（或用户要求的字数预算）报告批次数，**不估算金额、不伪造耗时**。

# 阶段 1 · 分章（必做）

- **输入**：小说原文（`.txt` / `.md` / `.epub`）
- **产物**：`chapters/ch-*.txt`、`chapters-batch/batch-*.txt`（供抽取读取）
- **中间文件 / 日志**：`chunk-meta.json`（分章元信息、丢弃章清单、`chunk_params`）
- **模型输出**：无
- **脚本输出**：`chapters/ch-*.txt`、`chapters-batch/batch-*.txt`、`chunk-meta.json`（章节切分、按分批划分合并、章数/字数元信息）
- **脚本文件**：`scripts/chunk.py`

```bash
python "<SKILL_DIR>/scripts/chunk.py" --book "output/{书名}" --src "<文件路径>"
```

纯字符处理，产出 `chapters/ch-0001.txt`… 与 `chunk-meta.json`。目录规则按命中数排序并逐条做章长校验，选一条最像的（章 / 节 / 卷 / 集 / 部 / 篇、Chapter N、数字标题等），全不中按字数兜底；输入自动探测编码。

**验收**：章节数、写出数、字数与原文相符。整本只切出 1 章、写出 0 章时停下问用户章节格式或 `--min-chars`，不要猜。

**三种正常边界**（如实说明，不是故障）：不足 3 章或无章节标题走字数兜底；低于 `--min-chars`（默认 300）的章被直接丢弃（章号可能跳号，`chapters_found` 与 `chapters_written` 不等，**只要还有章节写出就退出 0**，短章样书加 `--min-chars 0`）。**一章都没写出不是正常边界：退出码 1**，先查章节标题识别或 `--min-chars`。

**可选**：`--limit N`（前 N 章）/ `--range ch1-chN`（两者不能同时用）、`--min-chars`、`--mode <模式名>` 强制章节模式；分批另有 `--batch-chapters N`（每批最多章数，默认 10）与 `--batch-chars N`（每批正文最多非空白字符，默认 0 不限，长章书可设 30000）。`chunk-meta.json` 的 `chunk_params` 会记下这六个输入（`limit` / `range` / `min_chars` / `forced_mode` / `batch_chapters` / `batch_chars`，`range` 是 `--range` 原值、空表示未用，空 `forced_mode` 表示自动探测）：**扩章重切时先读它，按章段跑的照抄原 `range`，按前 N 章跑的照抄 `min_chars` 与 `forced_mode`、只把 `limit` 改成新的累计章数**（`--range` 与 `--limit` 不能同时用），原文也要一致——否则章号漂移，已写批次的 `chN` 证据对不上。**改过 `batch_chapters` / `batch_chars` 的也照抄**（换参数等于全书重抽；默认不设预算，有批次超过 80,000 字或某章长于预算时 `chunk.py` 会给提示）。`detected_mode` 是探测结果，`forced_mode` 是输入，不要混。零章节失败不会清空已有的 `chapters/` 与 `chunk-meta.json`。

## 可选 · 扩章/重切与分批参数（`--limit` / `--range` / `--min-chars` / `--mode` / `--batch-chapters` / `--batch-chars`）

按前 N 章、章段、更低字数门槛或字数预算重切原文，用于扩章续抽、短章样书或长章书减小单批上下文；批界只落在章节边界。

- **输入**：原文 + `chunk-meta.json` 的 `chunk_params`
- **产物**：按新范围重切后的 `chapters/`、`chapters-batch/`
- **中间文件 / 日志**：`chunk-meta.json` 更新
- **模型输出**：决定参数组合
- **脚本输出**：`chapters/ch-*.txt`、`chapters-batch/batch-*.txt`、`chunk-meta.json`
- **脚本文件**：`scripts/chunk.py`

# 阶段 2 · 定境界体系（必做，整本只做一次，抽取之前）

**必须在分批抽取之前**：单批只看本批章段，看不到全书体系，各批各自编号必然错乱。本阶段分三步：脚本扫描合成初稿 → 模型/人复核 overrides → 脚本重新合成并校验。

## 2a · 扫描与合成初稿（脚本）

```bash
python "<SKILL_DIR>/scripts/realms.py" --book "output/{书名}" write
```

- **输入**：`chapters/ch-*.txt`、`chapters-batch/*.txt`
- **产物**：`realms.json`（权威体系初稿，merge 只读它）
- **中间文件 / 日志**：`realms.scan.json`（机器扫描结果，可整份重写）、`realms.overrides.json`（不存在时按空处理）
- **模型输出**：无
- **脚本输出**：`realms.scan.json`、`realms.json`
- **脚本文件**：`scripts/realms.py`（`write`）

扫描给的是可用初稿，不是待转手的候选：顺序来自枚举句、上下位句、数词族等文本关系，不来自内置境界序列；体系分族（`families[]`，一套修为一个 `family`），`rank` 只是族内层次、允许并列；`stages` 只从「每一 X 又分…」与「X 期分为…」两类句式抽，抽不到就留空；每条都带 `evidence`（坐标 + 引文）。没命中境界句式的书（都市/悬疑/短篇）**不产出权威文件**，直接往下抽，`realms` 留空。

## 2b · 复核与 overrides（模型/人）

- **输入**：`realms.scan.json`、`realms.json`（初稿）、原文/简介
- **产物**：`realms.overrides.json`（人工结论：`set_rank`、补境界、族/层次修正）
- **中间文件 / 日志**：无
- **模型输出**：`realms.overrides.json` 的复核结论
- **脚本输出**：无文件（`review` 可疑项清单走 stdout）
- **脚本文件**：`scripts/realms.py`（`review`）

**验收**：跑 `review` 看可疑项，对照 `realms.scan.json` 的证据核对；总述点名的境界都留下（不要因前 N 章没人具名就删级）。要调整就改 `realms.overrides.json`，不要手改 `realms.json`（下次合成会被覆盖）。

## 2c · 重新合成与校验（脚本）

```bash
python "<SKILL_DIR>/scripts/realms.py" --book "output/{书名}" synthesize
python "<SKILL_DIR>/scripts/realms.py" --book "output/{书名}" check realms.json
```

- **输入**：`realms.scan.json`、`realms.overrides.json`
- **产物**：`realms.json`（权威体系，merge 只读它）
- **中间文件 / 日志**：无
- **模型输出**：无
- **脚本输出**：`realms.json`；`check` 走 stdout
- **脚本文件**：`scripts/realms.py`（`synthesize` / `check`）

## 可选 · `realms.py scan`

只扫描原文里的境界句式并打印报告，不写任何文件。

- **输入**：`chapters/ch-*.txt`、`chapters-batch/*.txt`（同 2a）
- **产物**：无（stdout 扫描报告，不写文件）
- **中间文件 / 日志**：无
- **模型输出**：无
- **脚本输出**：无文件（stdout 扫描报告）
- **脚本文件**：`scripts/realms.py`

## 可选 · `realms.py review`

列出扫描结果里顺序可疑、证据偏弱的待确认项，供人工或模型复核。

- **输入**：`realms.scan.json`、`realms.json`（同 2b）
- **产物**：无
- **中间文件 / 日志**：stdout 可疑项清单
- **模型输出**：据此判断是否写 overrides
- **脚本输出**：无文件（stdout 待确认清单）
- **脚本文件**：`scripts/realms.py`

## 可选 · `realms.py synthesize`

按 `realms.scan.json` + `realms.overrides.json` 重新合成权威 `realms.json`，不重扫原文。

- **输入**：`realms.scan.json` + `realms.overrides.json`
- **产物**：`realms.json`
- **中间文件 / 日志**：无
- **模型输出**：无
- **脚本输出**：`realms.json`
- **脚本文件**：`scripts/realms.py`

## 可选 · `realms.py check realms.json`

校验境界体系的结构、顺序与证据坐标是否合法。

- **输入**：`realms.json`
- **产物**：无（stdout 分级校验）
- **中间文件 / 日志**：无
- **模型输出**：无
- **脚本输出**：无文件（stdout 分级校验）
- **脚本文件**：`scripts/realms.py`

# 阶段 3 · 分批抽取 + 逐批自检（必做，最耗时）

由执行 agent 直接抽取，不调外部 API。默认每批最多 10 章（设了 `--batch-chars` 时按字数预算少装几章），循环 3a → 3b → 3c；全部批次写完后做 3d 归口。

## 3a · 取权威目录（脚本）

```bash
python "<SKILL_DIR>/scripts/catalog.py" --book "output/{书名}" --before batch-XX --out catalog.md
```

- **输入**：`out/batch-*.json`（已写批次）、`realms.json`、`collections.json`（可选）
- **产物**：无（每批目录文件，供 3b 读）
- **中间文件 / 日志**：`catalog-batch-NN.md`、`catalog-batch-NN-full.md`
- **模型输出**：无
- **脚本输出**：`catalog-batch-NN.md`、`catalog-batch-NN-full.md`
- **脚本文件**：`scripts/catalog.py`

从已写批次 dry-run merge 给出 merge 将采用的实体 id/正名/别名、地点 id/名称/level、未回收伏笔、境界体系；填进 `batch_template.md` 的 `{{REALMS}}` / `{{CATALOG}}` / `{{PLACES}}` / `{{OPEN_FORESHADOWS}}`，后续批次复用这些 id（尤其地点 id 必须沿用首次的，同名换新 id 会让父级引用漂移）。境界段还会列出体系外、尚未结论的名字——这是只读预演，不写 `atlas/`、不改批次。上面的 `--out catalog.md` 落在**当前工作目录**：`--out` 的相对路径不跟 `--book` 走。

## 3b · 写批次（模型）

- **输入**：`chapters-batch/batch-NN.txt`、`catalog-batch-NN.md` / `catalog-batch-NN-full.md`、`scripts/batch_template.md`、`realms.json`、`collections.json`（可选）
- **产物**：`out/batch-NN.json`（抽取批次，merge 输入）
- **中间文件 / 日志**：无
- **模型输出**：`out/batch-NN.json` 的全部语义与证据内容（`entities` / `relations` / `chapters` / `foreshadows` / `places` / `concepts` 的字段与 `quote`）
- **脚本输出**：无文件（`chapters-batch/batch-NN.txt` 由 `chunk.py` 在阶段 1 派生）
- **脚本文件**：`scripts/chunk.py`（合并原文）

只读当前批次的 `chapters/ch-XXXX.txt`（或 `chapters-batch/batch-NN.txt`），按 `scripts/batch_template.md` 写成 `out/batch-XX.json`。要点：

- 证据是 `{coordinate, quote}`，`quote` 逐字摘录该段原文、≤120 字、不含换行；有段落写 `chN:pM`，只有章级写 `chN`，`pM` 必须落在该章非空段范围内。
- `places` 必带 `level`(1–4) 与 `branch`(continent/ocean/realm)，判定口径见 `references/place-taxonomy.md`；merge 不会生成这两个字段。地点 id 必须跨批唯一并沿用 `{{PLACES}}` 里的首次 id；`parent` 只写地点 id，势力归属写 `attrs.所属势力`，写 `e_` 实体 id 会被单批 lint 直接拒绝。
- 关系按无向去重：同一对实体 + 同一 type 不管 s/t 顺序都并一条，抽取时不必纠结方向，补证据就再写一条同 type。
- 本批原文出现体系里没有的境界时，`power_history.realm` 照原文写名字，不要编 id；merge 会把它收进书目录的 `realms.pending.json`，等 agent 在清单里写结论。同章可以有多条时间线（换境界或换小阶段各算一条），章号不要回退。
- 写完该批就丢弃原文，**不把整本书塞进上下文**；已有且章号对得上的批次直接跳过（断点续跑）。

## 3c · 逐批自检（脚本）

```bash
python "<SKILL_DIR>/scripts/lint_batch.py" --book "output/{书名}" --batch batch-XX
```

- **输入**：`out/batch-XX.json`、`chapters/`、`chunk-meta.json`
- **产物**：无（校验结果走 stdout；有 error 退出码 1）
- **中间文件 / 日志**：`out/failures.jsonl`（失败自动追加）
- **模型输出**：无（错误由模型当场修批次）
- **脚本输出**：`out/failures.jsonl`；校验结果走 stdout
- **脚本文件**：`scripts/lint_batch.py`

错误必须当场修（退出码 1 = 不可用）；证据坐标与 quote 在这里就查（与 validate 同规则），不用等合并。单批校验会把 `out/` 里其他批次建立的 id 一起当作已知实体，所以第二批起引用前批的实体不会误报。失败自动记入 `out/failures.jsonl`。


## 3d · 跨批归口（脚本）

```bash
python "<SKILL_DIR>/scripts/lint_batch.py" --book "output/{书名}" --all
python "<SKILL_DIR>/scripts/failures.py" --book "output/{书名}" stats
```

- **输入**：全部 `out/batch-*.json`、`chapters/`、`chunk-meta.json`
- **产物**：无（stdout：跨批校验结果与错误码统计）
- **中间文件 / 日志**：`out/failures.jsonl`
- **模型输出**：无（跨批 error 回 3b 修批次）
- **脚本输出**：`out/failures.jsonl`（`--all` 追加失败时）；stdout
- **脚本文件**：`scripts/lint_batch.py`（`--all`）、`scripts/failures.py`

跨批规则（地点 id 冲突、悬空 `parent`、一个地名多个 id）在这一步检查，`parent` 写成 `e_` 实体 id 在单批就会被拒。**验收**：章号齐全、无 lint error、跨批无 id 冲突/悬空 `parent`；同一错误码反复出现在多批说明该改模板而非逐批手修。

**默认 · 拆书委派子智能体抽批**：100 章 / 20 批以上把批次分给 4–8 个子 agent，父 agent 只做分派与验收；每批只有一个写者、prompt 自包含（SKILL_DIR 绝对路径/批次号与章节范围/模板路径/输出路径/自检要求）、只读本批章节、不调外部 API；父 agent 只做分派→逐批验收→重跑失败批→**单点**执行阶段 4 merge。只有一个批次或没有子 agent 能力就串行，产物一致。

## 可选 · 并行抽批（子 agent 分派）

把批次分给多个子 agent 同时抽取，父 agent 只做分派、验收与合并。

- **输入**：`chapters-batch/batch-NN.txt`、`catalog-batch-NN.md` / `catalog-batch-NN-full.md`、`batch_template.md`、`realms.json`、`collections.json`（可选）（同 3b；子 agent 每批只读本批）
- **产物**：`out/batch-NN.json`
- **中间文件 / 日志**：`catalog-batch-NN.md`、`catalog-batch-NN-full.md`、`out/failures.jsonl`
- **模型输出**：`out/batch-NN.json` 的全部语义与证据内容（子 agent 写批次）
- **脚本输出**：`catalog-batch-NN.md`、`catalog-batch-NN-full.md`、`out/failures.jsonl`、`chapters-batch/batch-NN.txt`
- **脚本文件**：`scripts/catalog.py`、`scripts/lint_batch.py`、`scripts/failures.py`、`scripts/chunk.py`

## 可选 · `failures.py list|export`

查看或导出 `out/failures.jsonl` 里的批次失败明细与错误码分布。

- **输入**：`out/failures.jsonl`
- **产物**：无（`export` 可出 markdown 清单）
- **中间文件 / 日志**：stdout
- **模型输出**：无
- **脚本输出**：读取 `out/failures.jsonl`；`export` 输出指定 markdown 清单
- **脚本文件**：`scripts/failures.py`

## 可选 · `lint_batch.py --no-log`

只校验批次，不把失败追加到 `out/failures.jsonl`。

- **输入**：`out/batch-XX.json`、`chapters/`、`chunk-meta.json`（同 3c）
- **产物**：无（校验结果走 stdout；有 error 退出码 1）
- **中间文件 / 日志**：不写 `out/failures.jsonl`
- **模型输出**：无
- **脚本输出**：校验结果走 stdout，不写 `out/failures.jsonl`
- **脚本文件**：`scripts/lint_batch.py`

# 阶段 4 · 合并（必做，一次就够）

## 4a · 合并产出 atlas（脚本）

```bash
python "<SKILL_DIR>/scripts/merge.py" --book "output/{书名}" --genre 仙侠 --platform 起点
```

- **输入**：`out/batch-*.json`、`realms.json`、`meta.json`、`spatial.json`（可选）、`merge_overrides.json`（可选）、`collections.json`（可选）、`place_levels.overrides.json`（可选）、`foreshadow_overrides.json`（可选）
- **产物**：`atlas/*.json` + `atlas/manifest.json`、`meta.json`（首次标注时落盘的书身份）、`foreshadow-review.json`
- **中间文件 / 日志**：`merge-log.json`（归并明细/别名冲突）、`progress.json`（批次进度）、`realms.pending.json`（体系外境界待结论清单）、`foreshadow-review.json`（伏笔复核清单）
- **模型输出**：`meta.json` 标注（首次可由命令行传入）；`merge_overrides.json`（可选，误并/漏并/主记录修正）；`foreshadow_overrides.json`（可选，伏笔人工回收注记）
- **脚本输出**：`atlas/*.json`、`atlas/manifest.json`、`merge-log.json`、`progress.json`、`realms.pending.json`、`foreshadow-review.json`
- **脚本文件**：`scripts/merge.py`

做四件事：正名+别名归并、关系重映射与无向去重、伏笔去重与 id 唯一化、`status` 重算。书身份（书名/作者/题材/平台/状态）第一次 merge 用命令行 `--genre` / `--platform` / `--status` 传入并落盘 `meta.json`，之后不再重复传。合并前逐批复查 lint，有 error 直接拒绝。**只写 `atlas/`**（按域切片 + manifest），不再生成 `data.json`。每次 merge 还会套用 `foreshadow_overrides.json` 的人工回收注记，并写出复核清单 `foreshadow-review.json`（全部 `overdue` 条目 + 信号排序，终端只报候选数）。**验收**：输出打印「境界体系 N 级（来自 realms.json）」、「伏笔复核候选 N 条 → foreshadow-review.json」、章节覆盖率 100%（只拆部分章时按范围）；无「拒绝合并」。

## 4b · 处理体系外境界与 overrides（模型/人 → 重跑）

- **输入**：`realms.pending.json`、`merge-log.json`、`realms.json`、原文/简介
- **产物**：`realms.pending.json`（结论：`pending` / `realm` / `alias` / `ignore`）、`merge_overrides.json`（可选）、`realms.overrides.json`（可选）
- **中间文件 / 日志**：`merge-log.json`（重跑后更新）
- **模型输出**：`realms.pending.json` 结论、`merge_overrides.json`（`merge` / `split` / `canonical`）
- **脚本输出**：重跑后更新 `atlas/*.json`、`atlas/manifest.json`、`merge-log.json`、`progress.json`、`realms.pending.json`
- **脚本文件**：`scripts/merge.py`（重跑）、`scripts/realms.py`（`synthesize`）

抽取时遇到的体系外境界名会进 `realms.pending.json`、扣下不写进 `atlas/`；终端报出待处理数量时，到清单里写结论（`realm` 还要跑 `realms.py synthesize` 让它进 `realms.json`），再重跑 merge。清单重跑不丢结论。误并/漏并写 `merge_overrides.json` 后重跑 merge。

## 可选 · `merge_overrides.json` 重跑

写入误并/漏并/主记录修正后重跑 merge，让 overrides 生效。

- **输入**：同 4a（`out/batch-*.json`、`realms.json`、`meta.json` 等）+ `merge_overrides.json`
- **产物**：更新后的 `atlas/`
- **中间文件 / 日志**：`merge-log.json` 更新
- **模型输出**：写 overrides
- **脚本输出**：`atlas/*.json`、`atlas/manifest.json`、`merge-log.json`
- **脚本文件**：`scripts/merge.py`

## 可选 · `foreshadow_overrides.json` 重跑（伏笔人工回收）

merge 后在 `<书目录>/foreshadow-review.json` 复核 overdue 伏笔；确认某条其实已回收时，回原文核对回收段并写 `<书目录>/foreshadow_overrides.json`，重跑 merge 生效。

```bash
python "<SKILL_DIR>/scripts/merge.py" --book "output/{书名}"
```

- **输入**：书根 `foreshadow_overrides.json`（数组，每条 `{"id": "f_xxx", "payoff_ch": 30, "payoff_p": 2, "note": "可选"}`；`payoff_p` 为回收章内第几个非空正文行）、`chapters/` 原文、`foreshadow-review.json`
- **产物**：更新后的 `atlas/`、更新后的 `foreshadow-review.json`
- **中间文件 / 日志**：`foreshadow-review.json`（生效条目不再出现）
- **模型输出**：`foreshadow_overrides.json`
- **脚本输出**：`atlas/*.json`、`foreshadow-review.json`
- **脚本文件**：`scripts/merge.py`

merge 按 `chapters/ch-XXXX.txt` 第 `payoff_p` 个非空段回填 `payoff_evidence`（`coordinate` + 该段前 ≤120 字逐字前缀），再派生为 `paid`；只标「已回收」，不支持合并重复条目，不改源批次、不直接改 `atlas/`。注记不合法（`id` 不在台账/重复、条目 `evergreen` 或已 `paid` / `dropped`、`payoff_ch ≤ plant_ch` 或超过已分析末章、`payoff_p` 越界、缺原文、未知字段）时 merge 报错退出、不写 atlas。

## 可选 · `slices.py list|check|read`

查看 atlas 切片清单、校验 manifest、按域读取数据。

- **输入**：`atlas/`
- **产物**：无（stdout / `--json` 读取结果）
- **中间文件 / 日志**：无
- **模型输出**：无
- **脚本输出**：无文件（stdout / `--json` 读取结果）
- **脚本文件**：`scripts/slices.py`

# 阶段 5 · 提及追踪（必做，决定超期判得准不准）

## 5a · 扫描提及（脚本）

```bash
python "<SKILL_DIR>/scripts/mentions.py" --book "output/{书名}" scan
```

- **输入**：`atlas/*`、`chapters/ch-*.txt`
- **产物**：`mentions.json`（每条伏笔的指纹词命中与最后出现章）
- **中间文件 / 日志**：无
- **模型输出**：无
- **脚本输出**：`mentions.json`
- **脚本文件**：`scripts/mentions.py`（`scan`）

## 5b · 写回 atlas（脚本）

```bash
python "<SKILL_DIR>/scripts/mentions.py" --book "output/{书名}" apply
```

- **输入**：`atlas/*`、`chapters/ch-*.txt`、`mentions.json`
- **产物**：`atlas/foreshadows.json`（写回 `last_mention_ch` / `keywords` / `status`）
- **中间文件 / 日志**：`mentions.json`
- **模型输出**：无
- **脚本输出**：`atlas/foreshadows.json`、`mentions.json`
- **脚本文件**：`scripts/mentions.py`（`apply`）

回全文找每条伏笔指纹词最后出现的章，补 `last_mention_ch`、覆盖写回 `keywords`、重算 `status`。**只按埋设跨度判超期会大面积误报**（长期主线被误报、真断线被漏掉），加沉默时长后才准。描述里没有实体名/地名时这条追不到，`last_mention_ch` 留空、判定退回埋设章（偏保守）。`apply` 直接写回 atlas，不用再 merge。

## 可选 · `mentions.py report`

打印伏笔沉默时长统计，不改 atlas。

- **输入**：`atlas/*` + `chapters/`
- **产物**：无（stdout 沉默统计）
- **中间文件 / 日志**：`mentions.json`
- **模型输出**：无
- **脚本输出**：`mentions.json`（同时 stdout 沉默统计）
- **脚本文件**：`scripts/mentions.py`

## 可选 · `mentions.py places`

反查地点在原文的首现章，产出 `place-first-check.json`。

- **输入**：`atlas/*` + `chapters/`
- **产物**：`place-first-check.json`（地点首现章反查）
- **中间文件 / 日志**：无
- **模型输出**：无
- **脚本输出**：`place-first-check.json`
- **脚本文件**：`scripts/mentions.py`

## 可选 · `mentions.py scan`

只扫描并生成 `mentions.json`，不改 atlas。

- **输入**：同 5a（`atlas/*` + `chapters/`）
- **产物**：无（只读）
- **中间文件 / 日志**：`mentions.json`
- **模型输出**：无
- **脚本输出**：`mentions.json`
- **脚本文件**：`scripts/mentions.py`

# 阶段 6 · 校验（必做）

- **输入**：`atlas/*`、`out/batch-*.json`、`chapters/`
- **产物**：无（stdout 校验结果与退出码）
- **中间文件 / 日志**：无
- **模型输出**：无（失败时按报错回阶段 3/7 修数据）
- **脚本输出**：无文件（stdout 校验结果与退出码）
- **脚本文件**：`scripts/validate.py`

```bash
python "<SKILL_DIR>/scripts/validate.py" --book "output/{书名}"
```

**验收**：最后一行必须是「结果：通过」（有 warning 时「通过 · 警告 N」）。校验失败只报告哪条不合法，**不要自行改字段绕过**；回阶段 3 改批次或阶段 7 改地理，再按 `merge → places write → mentions apply → validate` 重跑。证据类错误（坐标格式/章号越界/段落越界/quote 不在所标段落）必须回原文修。

**可选**：`--first-ch` 用 chapters 原文反查地点首现章（与标注不符进「首现」警告，逐条核对回写，不整批替换）；`--json` 给程序读。

## 可选 · `--first-ch`

用章节原文反查地点首现章，与标注不符时给「首现」警告。

- **输入**：`atlas/places.json` + `chapters/`
- **产物**：无（stdout「首现」警告）
- **中间文件 / 日志**：无
- **模型输出**：无
- **脚本输出**：无文件（stdout「首现」警告）
- **脚本文件**：`scripts/validate.py`

## 可选 · `--json`

让校验结果以单个 JSON 输出，供程序读取。

- **输入**：同阶段 6（`atlas/*`、`out/batch-*.json`、`chapters/`）
- **产物**：无（stdout 单 JSON）
- **中间文件 / 日志**：无
- **模型输出**：无
- **脚本输出**：无文件（stdout 单 JSON）
- **脚本文件**：`scripts/validate.py`

# 阶段 7 · 地点 level / branch / type（必做，agent 主导）

## 7a · 回填与硬门槛（脚本）

```bash
python "<SKILL_DIR>/scripts/places.py" --book "output/{书名}" write
python "<SKILL_DIR>/scripts/places.py" --book "output/{书名}" check
```

- **输入**：`atlas/places.json`、`atlas/entities.json`、`place_levels.overrides.json`
- **产物**：`atlas/places.json`（`write` 回写 level / branch / `type`）、`place_levels.overrides.json`（回写推导）
- **中间文件 / 日志**：`--report` markdown 清单（可选）
- **模型输出**：无（只写结构上无争议的推导）
- **脚本输出**：`atlas/places.json`、`place_levels.overrides.json`；`check` 退出码 0/1
- **脚本文件**：`scripts/places.py`（`write` / `check`）

`write` 把结构上能确定的 level / branch 与语义类型 `type` 回填进 atlas；`check` 是出图前的硬门槛，退出码 1 表示还有地点定不了级或类型越界。validate 只能判 parent 结构，判不了地理关系对不对。**level 是地理类型不是深度，允许跨级**（L3 城池直挂 L1 大陆合法），不要为「补级」虚构容器。

## 7b · 判断并写 overrides（模型）

- **输入**：`atlas/places.json`、`--report` 清单、简介/原文（拿不准父级时先跑 7c 的 `audit`）
- **产物**：`place_levels.overrides.json`（按地点 id 写 `level` / `branch` / `parent`）
- **中间文件 / 日志**：无
- **模型输出**：`place_levels.overrides.json` 的人工结论
- **脚本输出**：无文件
- **脚本文件**：无（人工/模型写 JSON；改完按 7a 重跑）

**验收**：`check` 退出码 0（有地点定不了级或类型越界则 1，出图前必须解决）。确认后把结论写进书根 `place_levels.overrides.json`（人工条目盖过脚本推导），按 `merge → places write → validate → places check` 重跑。只改 atlas 会被下次 merge 冲掉。

## 7c · 审计与线索（脚本，可选）

**使用时机**：`check` 退出码 1，或想核对地理父子关系时；主线不要求。

```bash
python "<SKILL_DIR>/scripts/places.py" --book "output/{书名}" audit --report "output/{书名}/place-audit.md"
```

- **输入**：`atlas/places.json`、`atlas/entities.json`、简介/原文
- **产物**：`place-audit.md`（根节点/结构问题/简介线索报告）
- **中间文件 / 日志**：`place-audit.md`
- **模型输出**：无（报告供 7b 判断）
- **脚本输出**：`place-audit.md`；统计走 stdout
- **脚本文件**：`scripts/places.py`（`audit`）

`audit` 摊开根节点、结构问题、简介线索（「X 内/中/上、位于 X」可能是父级；「附近/交界/相邻」是邻居），由 agent 回原文判断；它不判定父级、不写回。

## 可选 · `places.py write --report`

把结构上无争议的 level/branch 推导与可推导的语义类型 `type` 写回 atlas 与 overrides，并导出两段的逐条推导清单。

- **输入**：`atlas/` + `place_levels.overrides.json`
- **产物**：`atlas/places.json` + overrides 回写
- **中间文件 / 日志**：`--report` markdown 清单（level / branch 与语义类型两段）
- **模型输出**：无（只写结构上无争议的推导）
- **脚本输出**：`atlas/places.json`、`place_levels.overrides.json`（及 `--report` markdown）
- **脚本文件**：`scripts/places.py`

## 可选 · `places.py check --report`

跑地点 level 硬门槛并导出逐条推导清单。

- **输入**：`atlas/`
- **产物**：无（stdout 门槛结果与退出码）
- **中间文件 / 日志**：`--report` markdown 清单
- **模型输出**：无
- **脚本输出**：`--report` markdown（门槛结果走 stdout）
- **脚本文件**：`scripts/places.py`


# 阶段 8 · 构建视图（必做，出页面）

- **输入**：`atlas/*`、`template/*`、`atlas-kit/`（素材）
- **产物**：`index.html`
- **中间文件 / 日志**：无
- **模型输出**：无（可选决定 `--delivery` / `--with-anomalies`）
- **脚本输出**：`index.html`（`--delivery assets` 另出 `assets/`，`--delivery link` 另出 `atlas-web/*.js`）
- **脚本文件**：`scripts/build.py`

```bash
python "<SKILL_DIR>/scripts/build.py" --book "output/{书名}"
```

把 atlas 内嵌进模板产出单文件 `index.html`（名字固定，不传 `--name`）。构建前自动跑 validate，有错误拒绝出图。**页面只由走完的流程产出**：atlas 不存在、或比批次旧（补了批次没重跑 merge）时直接拒绝、不写文件。

**验收**：打印「输出 …（… KB，单文件内嵌）」，双击 `index.html` 能打开、九个视图都有内容。

**可选**：`--delivery assets`（数据内嵌、素材走 assets/）或 `link`（数据切 `atlas-web/*.js`，站点部署）；`--with-anomalies` 注入疑点索引；`--strict`。

## 可选 · `--delivery assets|link`

按站点形态出页面：`assets` 数据内嵌素材外置，`link` 数据切分为 `atlas-web/*.js`。

- **输入**：同阶段 8（`atlas/*`、`template/*`、`atlas-kit/`）
- **产物**：`index.html` + `assets/`（assets）或 `index.html` + `atlas-web/*.js` + `assets/`（link）
- **中间文件 / 日志**：无
- **模型输出**：选择交付形态
- **脚本输出**：`index.html` + `assets/`（assets）或 `index.html` + `atlas-web/*.js` + `assets/`（link）
- **脚本文件**：`scripts/build.py`

## 可选 · `--with-anomalies`

构建时把疑点索引注入页面。

- **输入**：同阶段 8 + `anomalies.json`
- **产物**：注入疑点索引的 `index.html`
- **中间文件 / 日志**：无
- **模型输出**：无
- **脚本输出**：`index.html`
- **脚本文件**：`scripts/build.py`

## 可选 · `--strict`

用更严格的校验模式构建页面。

- **输入**：同阶段 8
- **产物**：`index.html`
- **中间文件 / 日志**：无
- **模型输出**：无
- **脚本输出**：`index.html`
- **脚本文件**：`scripts/build.py`

# 阶段 9 · 疑点索引与截断副本（可选，为后续流程准备）

## 9a · 疑点索引（脚本）

```bash
python "<SKILL_DIR>/scripts/anomalies.py" --book "output/{书名}"
```

- **输入**：`atlas/*`、`chapters/`
- **产物**：`anomalies.json`（疑点索引，每条必带证据）
- **中间文件 / 日志**：无
- **模型输出**：无
- **脚本输出**：`anomalies.json`
- **脚本文件**：`scripts/anomalies.py`

## 9b · 截断副本（脚本）

```bash
python "<SKILL_DIR>/scripts/project.py" --book "output/{书名}" --cutoff 50
```

- **输入**：`atlas/*`、`chapters/`
- **产物**：`project-N/`（atlas 形态冻结副本：文本安全投影 + 祖先闭包 + coverage 重算 + validate）
- **中间文件 / 日志**：无
- **模型输出**：无
- **脚本输出**：`project-N/`
- **脚本文件**：`scripts/project.py`

`anomalies.json` 只产疑点、不改稿，每条必带证据。`project.py --cutoff N` 产出只看前 N 章的冻结副本 `project-N/`，可直接喂给 build/validate/export。

**页面进度条只是浏览器内投影，完整数据仍在文件里；要真正只发布前 N 章必须发 `project-N/`。**

## 可选 · `anomalies.py --list`

生成疑点索引后打印疑点清单。

- **输入**：`atlas/*`
- **产物**：`anomalies.json`
- **中间文件 / 日志**：stdout 疑点清单
- **模型输出**：无
- **脚本输出**：`anomalies.json`（同时 stdout 清单）
- **脚本文件**：`scripts/anomalies.py`

## 可选 · `project.py --text strict`

生成截断副本时隐藏没有安全版的简介。

- **输入**：`atlas/*` + `chapters/`
- **产物**：`project-N/`（隐藏无安全版简介）
- **中间文件 / 日志**：无
- **模型输出**：无
- **脚本输出**：`project-N/`
- **脚本文件**：`scripts/project.py`

## 可选 · `project.py --name`

把截断副本另存为指定名称的单文件 JSON。

- **输入**：同 9b（`atlas/*` + `chapters/`）
- **产物**：另存单文件 JSON
- **中间文件 / 日志**：无
- **模型输出**：无
- **脚本输出**：指定路径的单文件 JSON
- **脚本文件**：`scripts/project.py`

---

# 后续流程 · 书拆好之后按需执行

# 流程 A · ask：书内问答

前置：`atlas/manifest.json` 存在。**先查结构，再回原文，不要一上来 RAG**。

## A1 · 结构化查询（脚本 + 模型）

- **输入**：`atlas/*`（manifest + 按域切片）、用户问题
- **产物**：无文件（候选实体/境界/伏笔/关系摘录）
- **中间文件 / 日志**：无
- **模型输出**：实体匹配与结构化答案草稿（查 desc/attrs/first_ch/power_history/relations）
- **脚本输出**：无文件（`slices.py read` 读取结果走 stdout / `--json`）
- **脚本文件**：`scripts/slices.py`

1. **实体匹配**：用户提的名字依次过 `entities[].name` → `aliases[]` → `places[]/concepts[]`；命中拿 desc/attrs/first_ch/power_history。
2. **境界**：取 `power_history` 里 ch ≤ 指定章的最后一条；**realm 是 id，必须查 realms.json 换名再输出**，带章号（「第 N 章 · 金丹初期」）。
3. **伏笔**：`foreshadows[].content` 关键词匹配，状态用 plant_ch/payoff_ch/阈值现算，不照抄存储值。
4. **关系**：查 relations 的 (s,t) 与 (t,s)，多条全列，标注 type 与起始章。

## A2 · 回原文检索（脚本，结构化查不到时）

```bash
python "<SKILL_DIR>/scripts/seek.py" --book "output/{书名}" --keyword "云纹玉佩" --context 2
```

- **输入**：`chapters/`、关键词
- **产物**：无文件（stdout 前后各 2 段带 `chN:pM` 坐标）
- **中间文件 / 日志**：无
- **模型输出**：无
- **脚本输出**：无文件（stdout 命中片段 + 坐标）
- **脚本文件**：`scripts/seek.py`

只返回前后各 2 段带 `chN:pM` 坐标；无命中退出码 1 是正常结果。

## A3 · 组织回答（模型）

- **输入**：A1 的结构化摘录、A2 的原文片段、`atlas/*`
- **产物**：对话回答（带出处）；无文件产物
- **中间文件 / 日志**：无
- **模型输出**：最终回答（含 `chN` / `chN:pM` 出处）
- **脚本输出**：无
- **脚本文件**：无

**约束**：答案必须能追溯到 atlas 字段或原文坐标，否则说「数据里没有」；不用模型常识补；不确定时列候选让用户选。

## 可选 · `seek.py`（结构化查不到时）

结构化数据里查不到时回原文检索关键词，返回前后各 2 段与坐标。

- **输入**：`chapters/` + `--keyword`
- **产物**：无（stdout 前后 2 段 + 坐标）
- **中间文件 / 日志**：无
- **模型输出**：无
- **脚本输出**：无文件（stdout 命中片段 + 坐标）
- **脚本文件**：`scripts/seek.py`

# 流程 B · audit：疑点复核

前置：atlas + `anomalies.json`。

## B1 · 生成/刷新疑点（脚本）

```bash
python "<SKILL_DIR>/scripts/anomalies.py" --book "output/{书名}"
```

- **输入**：`atlas/*`、`chapters/`
- **产物**：`anomalies.json`（疑点索引）
- **中间文件 / 日志**：无
- **模型输出**：无
- **脚本输出**：`anomalies.json`
- **脚本文件**：`scripts/anomalies.py`

只有数据变化后才需要重跑。`build.py --with-anomalies` 也会把新索引注入页面。

## B2 · 查看清单与回原文核对（脚本 + 模型）

```bash
python "<SKILL_DIR>/scripts/audit.py" --book "output/{书名}" stats
python "<SKILL_DIR>/scripts/audit.py" --book "output/{书名}" list --severity warning
```

- **输入**：`anomalies.json`、`atlas/chapters.json`、`atlas/entities.json`、原文
- **产物**：无文件（核对结论）
- **中间文件 / 日志**：无
- **模型输出**：逐条核对结论（是否误报、证据是否成立）
- **脚本输出**：无文件（stdout 统计与清单）
- **脚本文件**：`scripts/audit.py`（`stats` / `list` / `show`）

读 `evidence[].coordinate`，到 `atlas/chapters.json` 的 summary/hook/battles 或 entities 的 power_history 找对应记录；区分 `chN:pM`（段落级）与 `chN`（章级，别伪装段落级）。

## B3 · 标记复核（模型 → 脚本落盘）

```bash
python "<SKILL_DIR>/scripts/audit.py" --book "output/{书名}" mark --id an_xxx --status verified --note "第 73 章确有回收，误报"
```

- **输入**：核对结论、`anomalies.json`
- **产物**：`anomalies-verdicts.json`（复核结论，不改 `anomalies.json`）
- **中间文件 / 日志**：无
- **模型输出**：`--status` / `--note` 的复核判断
- **脚本输出**：`anomalies-verdicts.json`
- **脚本文件**：`scripts/audit.py`（`mark`）

## B4 · 输出考据摘要（模型）

- **输入**：`anomalies.json`、`anomalies-verdicts.json`
- **产物**：考据摘要（对话）
- **中间文件 / 日志**：无
- **模型输出**：总数+按 kind 数、高优先/待复核数、每条「标题+坐标+可能解释」
- **脚本输出**：无
- **脚本文件**：无

声明「数据候选，不是对作者的判决」，不给改稿建议。

## 可选 · `anomalies.py` 刷新

数据变化后重跑疑点规则，刷新 `anomalies.json`。

- **输入**：`atlas/*`
- **产物**：`anomalies.json`
- **中间文件 / 日志**：无
- **模型输出**：无
- **脚本输出**：`anomalies.json`
- **脚本文件**：`scripts/anomalies.py`

## 可选 · `audit.py stats|list|show`

查看疑点统计、筛选清单或单条详情，不改数据。

- **输入**：`anomalies.json`
- **产物**：无（stdout）
- **中间文件 / 日志**：无
- **模型输出**：无
- **脚本输出**：无文件（stdout）
- **脚本文件**：`scripts/audit.py`

## 可选 · 联网核对（`web-plan` → 模型写 `review/web-leads.json` → `web-report`）

生成待查问题清单，由模型联网查白名单字段写 `review/web-leads.json`，再汇总隔离无效线索。

- **输入**：`atlas/*` + `anomalies.json`
- **产物**：`review/web-leads.json`
- **中间文件 / 日志**：`review/web-questions.json` / `.md`
- **模型输出**：外部线索 leads
- **脚本输出**：`review/web-questions.json` / `.md`；`web-report` 汇总隔离 `review/web-leads.json`
- **脚本文件**：`scripts/audit.py`

# 流程 C · compare：跨书对比

- **输入**：两本书的 `atlas/*`（schema 版本一致）
- **产物**：`metrics.md`、`compare.html`、`diff.json`
- **中间文件 / 日志**：无
- **模型输出**：对比解读结论（对话，按需）
- **脚本输出**：`metrics.md`、`compare.html`、`diff.json`
- **脚本文件**：`scripts/compare.py`

前置：至少两本已拆的书，schema 版本一致（不一致用同版流程重跑 merge，不硬比）。

```bash
python "<SKILL_DIR>/scripts/compare.py" --book-a output/{书名A} --book-b output/{书名B} --out output/_compare/
```

产出 `metrics.md`（指标对照）、`compare.html`（并排视图）、`diff.json`。核心指标：伏笔回收率/超期率、章末钩子率、爽点间隔、境界层数、关系密度等。**覆盖不足全书时标注「抽样数据，只能看趋势」**；2 本书不足以归纳题材规律；指标给绝对值+相对值、标明超期阈值。

# 流程 D · export：导出设定集

- **输入**：`atlas/*`、`atlas/meta.json`
- **产物**：`export/` 下的 `single` / `md` / `csv` / `fs` / `site` 产物
- **中间文件 / 日志**：无
- **模型输出**：无
- **脚本输出**：`export/` 下的 `single` / `md` / `csv` / `fs` / `site` 产物
- **脚本文件**：`scripts/export.py`

前置：atlas 已生成且比批次新（否则拒绝，同 build）。

```bash
python "<SKILL_DIR>/scripts/export.py" --book "output/{书名}" --format all
```

五种格式：`single`（轻量静态 HTML，无地图/交互）、`md`（设定集贴笔记）、`csv`（角色表）、`fs`（伏笔清单，考据回收率）、`site`（多页静态站，每人一页可搜索）。`--out` 改输出目录（默认 `<book>/export/`）。

**主产物是 `build.py` 的 `index.html`**（九视图+地图+进度条），不是 export single。伏笔状态现算；CSV 处理逗号引号、UTF-8 BOM；每个导出物带 meta（书名/作者/题材/平台/章数/时间）。**不导出章节原文**（只留坐标和 ≤120 字证据片段）。

## 可选 · `--format single|md|csv|fs|site`

只导出指定格式。

- **输入**：同流程 D（`atlas/*`、`atlas/meta.json`）
- **产物**：指定格式的导出物
- **中间文件 / 日志**：无
- **模型输出**：无
- **脚本输出**：`export/` 下指定格式的导出物
- **脚本文件**：`scripts/export.py`

## 可选 · `--out`

把导出物写到指定输出目录。

- **输入**：同流程 D（`atlas/*`、`atlas/meta.json`）
- **产物**：指定输出目录下的导出物
- **中间文件 / 日志**：无
- **模型输出**：无
- **脚本输出**：指定目录下的导出物
- **脚本文件**：`scripts/export.py`

# 流程 E · map：地图编排与渲染

前置：`atlas/places.json`、`atlas/meta.json`、`atlas-kit/manifest.json`。地图只有 `atlas_map.py` 一个入口，流程的每一步对应它的一个子命令；它默认从脚本自身位置找项目根，任何目录下执行都不用传 `--project-root`。**不要用图片生成模型画地图**——改的是 `spatial.json` 的 `map_layout`，由渲染器画。本流程分 8 个子阶段：执行前还没有书根 `spatial.json`（也没有 `map_layout`），E1 生成骨架后才成为编辑源，E3/E4 写回并同步到 `atlas/spatial.json`。

## E0 · 读世界数据与判级别（脚本 + 模型）

```bash
python "<SKILL_DIR>/scripts/atlas_map.py" levels --book "<书目录>"
```

- **输入**：`atlas/places.json`、`atlas/meta.json`、`atlas-kit/manifest.json`
- **产物**：无文件（地图级别与层结构判断）
- **中间文件 / 日志**：无
- **模型输出**：地图级别（M0–M4）与层结构判断、`map_layer` 标记建议
- **脚本输出**：无文件（stdout：`levels` / `info`）
- **脚本文件**：`scripts/atlas_map.py`（`info` / `levels`）

places 是节点来源；`spatial_relations` 只记原文有证据的方向/距离（没有就留空，不反推经纬度）；`map_layout` 是示意 2D，只按 parent 包含关系摆放。M0 无坐标 → M1 拓扑/示意 → M2 ≥3 条方向/距离证据 → M3 多层 → M4 时态。不为「看起来高级」硬造证据。

## E1 · 生成骨架（脚本）

```bash
python "<SKILL_DIR>/scripts/atlas_map.py" skeleton --book "<书目录>" --apply
```

- **输入**：`atlas/places.json`、`atlas/meta.json`、已有的书根 `spatial.json`（有则读）
- **产物**：书根 `spatial.json`（`map_layout`：节点清单、画布、默认 `atlas`）
- **中间文件 / 日志**：无
- **模型输出**：无
- **脚本输出**：书根 `spatial.json`、`atlas/spatial.json`（`--apply` 时）
- **脚本文件**：`scripts/atlas_map.py`（`skeleton`）、`scripts/novel_atlas/map/skeleton.py`、`scripts/novel_atlas/map/seed.py`

按 `places` 全量枚举节点（跳过 `virtual` 与有下辖的 L1；其余含 L3/L4 全进），画布按节点数估算，`regions` 留空交给 E4 生成；模型无需手写节点清单。已有 `map_layout` 时默认**增量对齐**：已有节点条目（坐标、`rank` / `label` / `layer`）原样保留，缺的地点围绕父级节点补上，地点已消失或不该有节点的删掉，`regions` 与其余字段不动——编排过又补了地点的书靠这一步补节点，不丢手工坐标。`--fresh` 才全量重建；要重排坐标跑 E4。


## E2 · 补语义与美术字段（模型）

- **输入**：书根 `spatial.json`（骨架）、`atlas/places.json`、`atlas/entities.json`、简介/原文
- **产物**：书根 `spatial.json`（`spatial_relations`、`political_regions`、`terrain`、`routes`、`stamps`、`time_slices`、`map_layer`、`atlas` 自定义）
- **中间文件 / 日志**：无
- **模型输出**：上述语义/美术字段（`org/name/layer/places`、地形条目 `name/region`、路线 `s/t/kind`、显式/自由 `stamps`、`time_slices`、`map_layer` 划分、`sealCh`/`stampPolicy`/`markers` 等；区域壳的 `islands`/`bays` 形态开关，缺省都关）
- **脚本输出**：无文件（可选 `audit` 提示）
- **脚本文件**：`scripts/atlas_map.py`（`audit`）、`scripts/validate.py`

几何字段（`political_regions[].polygon/label_at`、`terrain` 的 `points/polygon`、自由 `stamps.x/y`、`regions[].polygon`、`routes[].curve`）可不写，由 E4 生成；`political_regions` 的 `org` 是实体 id、`layer` 挂已有层（不新增层）；写完回扫 L1/L2 地点 `attrs` 的归属线索是否都有覆盖。

## E3 · 校验与同步（脚本）

```bash
python "<SKILL_DIR>/scripts/atlas_map.py" spatial-sync --book "<书目录>"
```

- **输入**：书根 `spatial.json`
- **产物**：`atlas/spatial.json` + `atlas/manifest.json`（spatial 切片）
- **中间文件 / 日志**：无
- **模型输出**：无
- **脚本输出**：`atlas/spatial.json`、`atlas/manifest.json`
- **脚本文件**：`scripts/atlas_map.py`（`spatial-sync` / `apply-layout`）、`scripts/validate.py`

校验失败不改任何文件；几何缺省时给 warning，生成后消失。

## E4 · 生成几何与区块（脚本）

```bash
python "<SKILL_DIR>/scripts/atlas_map.py" regen --book "<书目录>" --seed <种子>
```

- **输入**：书根 `spatial.json`、`atlas/places.json`、`atlas/relations.json`、`atlas-kit/manifest.json`
- **产物**：书根 `spatial.json`（几何字段）、`atlas/spatial.json`、`atlas/manifest.json`、`index.html`
- **中间文件 / 日志**：无
- **模型输出**：无（几何由脚本生成）
- **脚本输出**：书根 `spatial.json`、`atlas/spatial.json`、`atlas/manifest.json`、`index.html`
- **脚本文件**：`scripts/atlas_map.py`（`regen`）、`scripts/novel_atlas/map/regen.py` / `organic.py` / `derived.py`、`scripts/build.py`（内部调用）

重排节点、生成 L1/L2 有机区块底形与 `regions` / `political_regions` / `terrain` / 自由 `stamps` 坐标、`routes[].curve`，写回两份 spatial 与 manifest 并重建页面。写回前先过地图审计与全量校验，有错误不写任何文件。

## E5 · 审计与校验（脚本）

```bash
python "<SKILL_DIR>/scripts/atlas_map.py" audit --book "<书目录>"
python "<SKILL_DIR>/scripts/validate.py" --book "<书目录>"
```

- **输入**：`atlas/spatial.json`、`atlas/places.json`、`atlas/entities.json`


- **产物**：无文件（stdout 审计结果与退出码）
- **中间文件 / 日志**：无
- **模型输出**：按 warning 决定是否回 E2 修语义（可选）
- **脚本输出**：无文件（stdout）
- **脚本文件**：`scripts/atlas_map.py`（`audit`）、`scripts/validate.py`

有 x 错误先修数据，不急着构建。

## E6 · 构建页面（脚本）

```bash
python "<SKILL_DIR>/scripts/build.py" --book "<书目录>"
```

- **输入**：`atlas/*`、`template/*`、`atlas-kit/`
- **产物**：`index.html`（`--delivery assets` 另出 `assets/`，`--delivery link` 另出 `atlas-web/*.js`）
- **中间文件 / 日志**：无
- **模型输出**：无（可选决定 `--delivery` 形态）
- **脚本输出**：`index.html`（+ `assets/` 或 `atlas-web/*.js`）
- **脚本文件**：`scripts/build.py`、`scripts/novel_atlas/map/audit.py`

构建前先跑 `validate.py` 与地图审计，任一有 error 不出页面（失败信息指向 `atlas_map.py audit` 看明细）；产物固定 `index.html`，大书用 `--delivery link`。

## E7 · 浏览器验收（模型）

- **输入**：`index.html`（或构建产物）与数据
- **产物**：无文件（验收结论）
- **中间文件 / 日志**：无（临时截图/无头脚本放 `.tmp`）
- **模型输出**：验收结论与问题清单
- **脚本输出**：无
- **脚本文件**：无（临时无头检查脚本不入库）

1440/1920/390 三种视口 + 每个 layer 单层；检查缩放复位、标签避让、题签/印章不压内容、控制台无 JS 报错、主图只留 L3 根地标楼、局部图抽屉下钻/返回/定位可用。

**发布边界**：地图 PNG/SVG 是传播物，`map_layout` 是唯一可编辑源，不要把导出图 OCR 回数据。字段细则见 `references/schema-spatial.md` / `web-contract.md` / `style-and-qa.md`。

## 可选 · 补节点（`skeleton` 增量对齐）

已有地图补了地点后重跑 E1 的 `skeleton`：默认只预览（列出保留 / 新增 / 移除 / 未落位），`--apply` 才写回，已有坐标一律不动。

- **输入**：`atlas/places.json` + 现有书根 `spatial.json`
- **产物**：书根/atlas `spatial.json` 的 `nodes`（`--apply` 才写）
- **中间文件 / 日志**：无
- **模型输出**：看过预览后决定是否 `--apply`
- **脚本输出**：stdout（预览）；书根 `spatial.json`、`atlas/spatial.json`（`--apply` 时）
- **脚本文件**：`scripts/atlas_map.py`（`skeleton`）、`scripts/novel_atlas/map/seed.py`

## 可选 · 势力面 `political_regions`

用势力覆盖的地点画政治色块，并在审计里核对归属线索是否漏覆盖。

- **输入**：`atlas/entities.json`（org）+ 地点归属线索
- **产物**：书根/atlas `spatial.json` 的 `political_regions`
- **中间文件 / 日志**：无
- **模型输出**：`org/name/layer/places/color`
- **脚本输出**：无文件（stdout 校验/覆盖提示）
- **脚本文件**：`scripts/atlas_map.py`（`audit`）

## 可选 · `levels`

输出地图成熟度 M0–M4，判断证据能力与层结构。

- **输入**：`atlas/` + `spatial.json`
- **产物**：无（stdout M0–M4）
- **中间文件 / 日志**：无
- **模型输出**：据结果判断层结构
- **脚本输出**：无文件（stdout M0–M4）
- **脚本文件**：`scripts/atlas_map.py`（`levels`）

## 可选 · `organic`（只生成区块底形，不重排节点）

为子树内有坐标节点的 L1 与所有 L2 地点补固定有机底形（`--regions` 可指定区块），只写书根 `spatial.json` 的 `regions[]`；之后跑 E3 同步。整图重排用 E4 的 `regen`。

- **输入**：书根 `spatial.json` + `atlas/places.json`
- **产物**：书根 `spatial.json`（`regions[]`）
- **中间文件 / 日志**：无
- **模型输出**：无（几何由脚本）
- **脚本输出**：书根 `spatial.json`
- **脚本文件**：`scripts/atlas_map.py`（`organic`）

## 可选 · `apply-layout`（编辑器导出后写回）

把浏览器编排导出的 `<书名>-map-layout.json` 校验后原子写回两份 spatial。

- **输入**：浏览器导出的 `<书名>-map-layout.json`
- **产物**：书根/atlas `spatial.json`
- **中间文件 / 日志**：导出 JSON
- **模型输出**：无（编排操作由用户在浏览器完成）
- **脚本输出**：书根 `spatial.json`、`atlas/spatial.json`、`atlas/manifest.json`
- **脚本文件**：`scripts/atlas_map.py`（`apply-layout`）

---

# 收尾 · 提交（仓库开发时）

改完代码按 `AGENTS.md`：先 `python scripts/sync_skills.py` 同步分发副本、跑全量测试 `.\.venv\Scripts\python.exe -m pytest tests -q`，再 `git status`/`git diff --numstat` 核对范围后单主题提交。**禁止未经明确同意 git push**。bug 修复不升版本、不写 CHANGELOG（版本变更才写），用 commit message 记录即可。

新用户视角自检：把 `skills/novel-atlas` 复制到仓库外临时目录 → 各入口 `--help` 冒烟 → 用真实书跑一次 merge → 按阶段 5→6→7→8 补跑后处理与出图 → 清理临时目录。

# 全流程验收清单

- [ ] 前置：python 3.10+、原文可读、范围明确；`atlas_map.py info` 自检通过
- [ ] analyze：分章数正确 → realms 在抽取前定好 → 每批 catalog→写批次→lint 零错 → `--all` 跨批零冲突 → merge 无拒绝 → mentions apply → validate 通过 → places check 退出 0 → build 出 index.html
- [ ] 按用户需要执行后续流程：ask 带出处 / audit 疑点有证据且状态标注 / compare 同 schema 且标注覆盖 / export 带 meta 不导原文 / map 审计通过且浏览器验收
- [ ] 只发前 N 章时用 `project.py --cutoff N` 生成冻结副本，不靠页面进度条
- [ ] 仓库开发：sync_skills → 全量测试 → 单主题提交，不 push，不混入用户自己的改动
