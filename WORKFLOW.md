# Novel Atlas · 完整执行流程

> 本文是**仓库根**的开发执行手册，不随 skill 安装包分发；装好的 skill 以 `references/analyze.md` 为准。两者步骤应保持一致，改流程时同步改这两处。本文是从拿到一本小说到产出全部交付物的完整路径：一条主路径（拆书 analyze）+ 五条后续流程（问书 ask / 疑点复核 audit / 跨书对比 compare / 导出 export / 地图 map），并标出每步的**可选动作**。
>
> 命令里的 `<SKILL_DIR>` 是当前加载到的 skill 目录（装完即可用，**不需要 clone 仓库**），产出路径 `output/{书名}/` 相对当前工作目录。**先 cd 到工作目录再跑**，所有路径加双引号（书名常带空格）。约定见 `SKILL.md`，字段语义见 `references/schema.md`，空间/地图字段见 `references/schema-spatial.md`。本文不写易变数字（实体数、警告数、耗时），以当次脚本输出为准。
>
> **按需执行**：用户只要拆书就走主路径到出页面；问书/复核/对比/导出/地图是书拆好之后各自的后续流程，不必全跑。每一步的可选动作标了「可选」，其余是那一步的必要动作。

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
python "<SKILL_DIR>/scripts/atlas_map.py" --project-root "<SKILL_DIR>" info
```

书目录长这样，后续脚本都只认 `--book "output/{书名}"` 这一层：

```text
output/{书名}/
├── meta.json            书身份（书名/作者/题材/平台/状态）
├── atlas/               按域切片 + manifest（merge 生成的最终产物，不要手改）
├── chapters/ch-*.txt    分章原文
├── out/batch-*.json     抽取批次
├── chunk-meta.json / realms.json / anomalies.json
├── place_levels.overrides.json  地点层级的人工结论（优先级高于脚本推导）
└── index.html           单页地图集（build 产出）
```

**数据不对时改哪里**：`atlas/` 每次 merge 都整体重建，手改会被冲掉；按要改的内容找下面的输入文件，改完重跑 `merge.py`。

| 要改什么 | 改哪个文件 |
| --- | --- |
| 人物/势力误并、漏并、主记录选错 | `merge_overrides.json` 的 `merge` / `split` / `canonical` |
| 境界顺序、补境界、体系外境界结论 | `realms.overrides.json`；清单里的结论写 `realms.pending.json` |
| 地点的 `level` / `branch` / `parent` | `place_levels.overrides.json`（先跑 `place_levels.py audit` 看线索） |
| 地图布局、地点与空间关系 | 书目录 `spatial.json`（不是 `atlas/spatial.json`） |
| 人物、地点、伏笔的抽取内容 | 对应的 `out/batch-XX.json` |
| 书名、作者、题材、平台、状态 | `meta.json` |

> **旧书迁移**（前置，仅老书）：只有 `data.json`、没有 `out/batch-*.json` 的目录先跑 `slices.py --book "…" migrate` 转 atlas；已有批次时 migrate 会拒绝（data.json 只是旧快照），必须重跑 `merge.py`。

---

# 主路径 · analyze：把小说编译成设定地图集

## 阶段 0 · 前置检查（必做）

确认三件事，任一不满足就停下问用户：Python 3.10+（只用标准库，无需 API key）、目标文件存在且是文本（.txt/.md/.epub）、分析范围明确（全书还是前 N 章；长书先确认）。先跑分章拿真实章数与字数，按每批约 10 章报告批次数，**不估算金额、不伪造耗时**。

## 阶段 1 · 分章（必做）

```bash
python "<SKILL_DIR>/scripts/chunk.py" --book "output/{书名}" --src "<文件路径>"
```

纯字符处理，产出 `chapters/ch-0001.txt`… 与 `chunk-meta.json`。目录规则按命中数排序并逐条做章长校验，选一条最像的（章 / 节 / 卷 / 集 / 部 / 篇、Chapter N、数字标题等），全不中按字数兜底；输入自动探测编码。

**验收**：章节数、写出数、字数与原文相符。整本只切出 1 章、写出 0 章时停下问用户章节格式或 `--min-chars`，不要猜。

**三种正常边界**（如实说明，不是故障）：不足 3 章或无章节标题走字数兜底；低于 `--min-chars`（默认 300）的章被直接丢弃（章号可能跳号，`chapters_found` 与 `chapters_written` 不等，**只要还有章节写出就退出 0**，短章样书加 `--min-chars 0`）。**一章都没写出不是正常边界：退出码 1**，先查章节标题识别或 `--min-chars`。

**可选**：`--limit N`（前 N 章）/ `--range ch1-chN`（两者不能同时用）、`--min-chars`、`--mode <模式名>` 强制章节模式。`chunk-meta.json` 的 `chunk_params` 会记下这四个输入（`limit` / `range` / `min_chars` / `forced_mode`，`range` 是 `--range` 原值、空表示未用，空 `forced_mode` 表示自动探测）：**扩章重切时先读它，按章段跑的照抄原 `range`，按前 N 章跑的照抄 `min_chars` 与 `forced_mode`、只把 `limit` 改成新的累计章数**（`--range` 与 `--limit` 不能同时用），原文也要一致——否则章号漂移，已写批次的 `chN` 证据对不上。`detected_mode` 是探测结果，`forced_mode` 是输入，不要混。零章节失败不会清空已有的 `chapters/` 与 `chunk-meta.json`。

## 阶段 2 · 定境界体系（必做，整本只做一次，抽取之前）

```bash
python "<SKILL_DIR>/scripts/realms.py" --book "output/{书名}" write
```

**必须在分批抽取之前**：10 章一批看不到全书体系，各批各自编号必然错乱。`write` 一次产出三层：`realms.scan.json`（机器扫描结果，可整份重写）、`realms.overrides.json`（人工结论，重扫不覆盖，不存在时按空处理）、`realms.json`（两者合成的权威文件，merge 只读它）。

扫描给的是可用初稿，不是待转手的候选：顺序来自枚举句、上下位句、数词族等文本关系，不来自内置境界序列；体系分族（`families[]`，一套修为一个 `family`），`rank` 只是族内层次、允许并列；`stages` 只从「每一 X 又分…」与「X 期分为…」两类句式抽，抽不到就留空；每条都带 `evidence`（坐标 + 引文）。

**验收**：跑 `review` 看可疑项，对照 `realms.scan.json` 的证据核对；总述点名的境界都留下（不要因前 N 章没人具名就删级）。要调整就改 `realms.overrides.json` 再跑 `synthesize`，不要手改 `realms.json`（下次合成会被覆盖）。没命中境界句式的书（都市/悬疑/短篇）**不产出权威文件**，直接往下抽，`realms` 留空。

**可选**：不带子命令 = `scan` 只看报告不写文件；`review` 列待确认清单；`synthesize` 按 scan + overrides 重新合成；`check realms.json` 校验结构与证据。

## 阶段 3 · 分批抽取 + 逐批自检（必做，最耗时）

由执行 agent 直接抽取，不调外部 API。每批约 10 章，循环：

1. **取权威目录**（每批写之前）：

   ```bash
   python "<SKILL_DIR>/scripts/catalog.py" --book "output/{书名}" --before batch-XX --out catalog.md
   ```

   从已写批次 dry-run merge 给出 merge 将采用的实体 id/正名/别名、地点 id/名称/层级、未回收伏笔、境界体系；填进 `batch_template.md` 的 `{{REALMS}}` / `{{CATALOG}}` / `{{PLACES}}` / `{{OPEN_FORESHADOWS}}`，后续批次复用这些 id（尤其地点 id 必须沿用首次的，同名换新 id 会让父级引用漂移）。境界段还会列出体系外、尚未结论的名字——这是只读预演，不写 `atlas/`、不改批次。上面的 `--out catalog.md` 落在**当前工作目录**：`--out` 的相对路径不跟 `--book` 走。

2. **写批次**：只读当前批次的 `chapters/ch-XXXX.txt`，按 `scripts/batch_template.md` 写成 `out/batch-XX.json`。要点：

   - 证据是 `{coordinate, quote}`，`quote` 逐字摘录该段原文、≤120 字、不含换行；有段落写 `chN:pM`，只有章级写 `chN`，`pM` 必须落在该章非空段范围内。
   - `places` 必带 `level`(1–4) 与 `branch`(continent/ocean/realm)，判定口径见 `references/place-taxonomy.md`；merge 不会生成这两个字段。地点 id 必须跨批唯一并沿用 `{{PLACES}}` 里的首次 id；`parent` 只写地点 id，势力归属写 `attrs.所属势力`，写 `e_` 实体 id 会被单批 lint 直接拒绝。
   - 关系按无向去重：同一对实体 + 同一 type 不管 s/t 顺序都并一条，抽取时不必纠结方向，补证据就再写一条同 type。
   - 本批原文出现体系里没有的境界时，`power_history.realm` 照原文写名字，不要编 id；merge 会把它收进书目录的 `realms.pending.json`，等 agent 在清单里写结论。同章可以有多条时间线（换境界或换小阶段各算一条），章号不要回退。
   - 写完该批就丢弃原文，**不把整本书塞进上下文**；已有且章号对得上的批次直接跳过（断点续跑）。

3. **逐批自检**：

   ```bash
   python "<SKILL_DIR>/scripts/lint_batch.py" --book "output/{书名}" --batch batch-XX
   ```

   错误必须当场修（退出码 1 = 不可用）；证据坐标与 quote 在这里就查（与 validate 同规则），不用等合并。单批校验会把 `out/` 里其他批次建立的 id 一起当作已知实体，所以第二批起引用前批的实体不会误报。失败自动记入 `out/failures.jsonl`。所有批次写完后用 `--all` 一次复查全部：跨批规则（地点 id 冲突、悬空 `parent`、一个地名多个 id）在这一步检查，`parent` 写成 `e_` 实体 id 在单批就会被拒。

**全部批次写完**：

```bash
python "<SKILL_DIR>/scripts/lint_batch.py" --book "output/{书名}" --all
python "<SKILL_DIR>/scripts/failures.py" --book "output/{书名}" stats
```

**验收**：章号齐全、无 lint error、跨批无 id 冲突/悬空 `parent`；同一错误码反复出现在多批说明该改模板而非逐批手修。

**默认 · 拆书委派子智能体抽批**：100 章 / 20 批以上把批次分给 4–8 个子 agent，父 agent 只做分派与验收；每批只有一个写者、prompt 自包含（SKILL_DIR 绝对路径/批次号与章节范围/模板路径/输出路径/自检要求）、只读本批章节、不调外部 API；父 agent 只做分派→逐批验收→重跑失败批→**单点**执行阶段 4 merge。只有一个批次或没有子 agent 能力就串行，产物一致。

**可选**：`failures.py list|export` 看错误明细/导出 markdown 清单；`lint_batch.py --no-log` 关闭失败台账。

## 阶段 4 · 合并（必做，一次就够）

```bash
python "<SKILL_DIR>/scripts/merge.py" --book "output/{书名}" --genre 仙侠 --platform 起点
```

做四件事：正名+别名归并、关系重映射与无向去重、伏笔去重与 id 唯一化、`status` 重算。合并前逐批复查 lint，有 error 直接拒绝。**只写 `atlas/`**（按域切片 + manifest），不再生成 `data.json`。合并后抽数据只读切片：

```bash
python "<SKILL_DIR>/scripts/slices.py" --book "output/{书名}" list
python "<SKILL_DIR>/scripts/slices.py" --book "output/{书名}" check
python "<SKILL_DIR>/scripts/slices.py" --book "output/{书名}" read entities --names "某角色" --fields id,name,first_ch
```

**验收**：输出打印「境界体系 N 级（来自 realms.json）」、章节覆盖率 100%（只拆部分章时按范围）；无「拒绝合并」。抽取时遇到的体系外境界名会进书目录的 `realms.pending.json`、扣下不写进 `atlas/`；终端报出待处理数量时，到清单里写结论（`realm` 还要跑 `realms.py synthesize` 让它进 `realms.json`），再重跑 merge。清单重跑不丢结论。

**可选**：

- 误并/漏并写 `merge_overrides.json`（`merge` / `split` / `canonical` 三组）后重跑。
- 书身份第一次 merge 传 `--genre/--platform/--status`（默认完结，连载中传 `--status 连载中`），之后读 `meta.json` 不再重置。
- 有 `spatial.json`（地点/空间关系/map_layout）时 merge 会一并并入 atlas；没有则 spatial 切片为空、地图回退拓扑。
- `--allow-lint-errors` 只跳过单批历史 error；跨批冲突（一个 id 多个地名、悬空 `parent`、`parent` 写实体 id）不可绕过。

## 阶段 5 · 提及追踪（必做，决定超期判得准不准）

```bash
python "<SKILL_DIR>/scripts/mentions.py" --book "output/{书名}" apply
```

回全文找每条伏笔指纹词最后出现的章，补 `last_mention_ch`、覆盖写回 `keywords`、重算 `status`。**只按埋设跨度判超期会大面积误报**（长期主线被误报、真断线被漏掉），加沉默时长后才准。描述里没有实体名/地名时这条追不到，`last_mention_ch` 留空、判定退回埋设章（偏保守）。`apply` 直接写回 atlas，不用再 merge。

**可选**：`report` 只看统计（`--min-silent` 默认 50）、`places` 反查地点首现章、`scan` 只读。

## 阶段 6 · 校验（必做）

```bash
python "<SKILL_DIR>/scripts/validate.py" --book "output/{书名}"
```

**验收**：最后一行必须是「结果：通过」（有 warning 时「通过 · 警告 N」）。校验失败只报告哪条不合法，**不要自行改字段绕过**；回阶段 3 改批次或阶段 7 改地理，再按 `merge → place_levels write → mentions apply → validate` 重跑。证据类错误（坐标格式/章号越界/段落越界/quote 不在所标段落）必须回原文修。

**可选**：`--first-ch` 用 chapters 原文反查地点首现章（与标注不符进「首现」警告，逐条核对回写，不整批替换）；`--json` 给程序读。

## 阶段 7 · 地点层级审计（必做，agent 主导）

```bash
python "<SKILL_DIR>/scripts/place_levels.py" --book "output/{书名}" audit --report "output/{书名}/place-audit.md"
python "<SKILL_DIR>/scripts/place_levels.py" --book "output/{书名}" check
```

validate 只能判 parent 结构，判不了地理关系对不对。`audit` 摊开根节点、结构问题、简介线索（「X 内/中/上、位于 X」可能是父级；「附近/交界/相邻」是邻居），由 agent 回原文判断。**level 是地理类型不是深度，允许跨级**（L3 城池直挂 L1 大陆合法），不要为「补级」虚构容器。

**验收**：`check` 退出码 0（有地点定不了级则 1，出图前必须解决）。确认后把结论写进书目录的 **`place_levels.overrides.json`**（按地点 id 写 `level` / `branch` / `parent`；人工条目盖过脚本推导），按 `merge → place_levels write → audit → validate` 重跑。只改 atlas 会被下次 merge 冲掉。

**可选**：`write` 把结构上无争议的层级推导写回 atlas（拿不准的留空列清单，别为过校验硬凑深度）；`check --report` 导出逐条清单。

## 阶段 8 · 构建视图（必做，出页面）

```bash
python "<SKILL_DIR>/scripts/build.py" --book "output/{书名}"
```

把 atlas 内嵌进模板产出单文件 `index.html`（名字固定，不传 `--name`）。构建前自动跑 validate，有错误拒绝出图。**页面只由走完的流程产出**：atlas 不存在、或比批次旧（补了批次没重跑 merge）时直接拒绝、不写文件；确要看半成品才加 `--allow-stale`。

**验收**：打印「输出 …（… KB，单文件内嵌）」，双击 `index.html` 能打开、九个视图都有内容。

**可选**：`--delivery assets`（数据内嵌、素材走 assets/）或 `link`（数据切 `atlas-web/*.js`，站点部署）；`--with-anomalies` 注入疑点索引；`--strict`。

## 阶段 9 · 疑点索引与截断副本（可选，为后续流程准备）

```bash
python "<SKILL_DIR>/scripts/anomalies.py" --book "output/{书名}"
python "<SKILL_DIR>/scripts/project.py" --book "output/{书名}" --cutoff 50
```

`anomalies.json` 只产疑点、不改稿，每条必带证据。`project.py --cutoff N` 产出只看前 N 章的冻结副本 `project-N/`（文本安全投影 + 祖先闭包 + coverage 重算 + validate），可直接喂给 build/validate/export。

**页面进度条只是浏览器内投影，完整数据仍在文件里；要真正只发布前 N 章必须发 `project-N/`。**

**可选**：`anomalies.py --list`；`project.py --text strict`（隐藏无安全版的简介）/ `--name`（另存单文件 JSON）。

---

# 后续流程 · 书拆好之后按需执行

## 流程 A · ask：书内问答

前置：`atlas/manifest.json` 存在。**先查结构，再回原文，不要一上来 RAG**。

1. **实体匹配**：用户提的名字依次过 `entities[].name` → `aliases[]` → `places[]/concepts[]`；命中拿 desc/attrs/first_ch/power_history。
2. **境界**：取 `power_history` 里 ch ≤ 指定章的最后一条；**realm 是 id，必须查 realms.json 换名再输出**，带章号（「第 N 章 · 金丹初期」）。
3. **伏笔**：`foreshadows[].content` 关键词匹配，状态用 plant_ch/payoff_ch/阈值现算，不照抄存储值。
4. **关系**：查 relations 的 (s,t) 与 (t,s)，多条全列，标注 type 与起始章。
5. **回原文**（结构化查不到才做）：

   ```bash
   python "<SKILL_DIR>/scripts/seek.py" --book "output/{书名}" --keyword "云纹玉佩" --context 2
   ```

   只返回前后各 2 段带 `chN:pM` 坐标；无命中退出码 1 是正常结果。

**约束**：答案必须能追溯到 atlas 字段或原文坐标，否则说「数据里没有」；不用模型常识补；不确定时列候选让用户选。

## 流程 B · audit：疑点复核

前置：atlas + `anomalies.json`。

1. **生成/刷新**（数据变化后才需要）：

   ```bash
   python "<SKILL_DIR>/scripts/anomalies.py" --book "output/{书名}"
   ```

2. **看统计与清单**：

   ```bash
   python "<SKILL_DIR>/scripts/audit.py" --book "output/{书名}" stats
   python "<SKILL_DIR>/scripts/audit.py" --book "output/{书名}" list --severity warning
   ```

3. **回原文核对**：读 `evidence[].coordinate`，到 `atlas/chapters.json` 的 summary/hook/battles 或 entities 的 power_history 找对应记录；区分 `chN:pM`（段落级）与 `chN`（章级，别伪装段落级）。
4. **标记复核**（写 `anomalies-verdicts.json`，不改 anomalies.json）：

   ```bash
   python "<SKILL_DIR>/scripts/audit.py" --book "output/{书名}" mark --id an_xxx --status verified --note "第 73 章确有回收，误报"
   ```

5. **输出考据摘要**：总数+按 kind 数、高优先/待复核数、每条「标题+坐标+可能解释」，声明「数据候选，不是对作者的判决」，不给改稿建议。

**可选 · 联网核对**（默认关闭，只产外部线索、不写 atlas）：`web-plan --limit 24` 生成问题清单 → agent 用 WebSearch/WebFetch 只查白名单字段（aliases/type/parent/terminology/spelling，**不查剧情**）写 `review/web-leads.json` → `web-report` 汇总并隔离无效线索。适合称号多、疑似同一人、术语归类；地图/结局/伏笔回收**不要**用外部资料补。

## 流程 C · compare：跨书对比

前置：至少两本已拆的书，schema 版本一致（不一致用同版流程重跑 merge，不硬比）。

```bash
python "<SKILL_DIR>/scripts/compare.py" --book-a output/{书名A} --book-b output/{书名B} --out output/_compare/
```

产出 `metrics.md`（指标对照）、`compare.html`（并排视图）、`diff.json`。核心指标：伏笔回收率/超期率、章末钩子率、爽点间隔、境界层数、关系密度等。**覆盖不足全书时标注「抽样数据，只能看趋势」**；2 本书不足以归纳题材规律；指标给绝对值+相对值、标明超期阈值。

## 流程 D · export：导出设定集

前置：atlas 已生成且比批次新（否则拒绝，同 build）。

```bash
python "<SKILL_DIR>/scripts/export.py" --book "output/{书名}" --format all
```

五种格式：`single`（轻量静态 HTML，无地图/交互）、`md`（设定集贴笔记）、`csv`（角色表）、`fs`（伏笔清单，考据回收率）、`site`（多页静态站，每人一页可搜索）。`--out` 改输出目录（默认 `<book>/export/`）。

**主产物是 `build.py` 的 `index.html`**（九视图+地图+进度条），不是 export single。伏笔状态现算；CSV 处理逗号引号、UTF-8 BOM；每个导出物带 meta（书名/作者/题材/平台/章数/时间）。**不导出章节原文**（只留坐标和 ≤120 字证据片段）。

## 流程 E · map：地图编排与渲染

前置：`atlas/places.json` 与 `atlas/spatial.json`。所有 `atlas_map.py` 命令带 `--project-root "<SKILL_DIR>"`（或先 cd 到 skill 目录 / 设 `NOVEL_ATLAS_ROOT`）。**不要用图片生成模型画地图**——改的是 `atlas/spatial.json` 的 `map_layout`，由渲染器画。

1. **读世界数据**：places 是节点来源；`spatial_relations` 只记原文有证据的方向/距离（没有就留空，不反推经纬度）；map_layout 是示意 2D，只按 parent 包含关系摆放。
2. **写 map_layout**（骨架见 `references/map.md`）：`mode/canvas/note/regions/nodes/terrain/routes/atlas`。至少 1 个区域、主要地点各一条 node。`terrain.islets` 必须是 `{x,y,r}` 对象不能是数组。
3. **可选 · 补节点**：

   ```bash
   python "<SKILL_DIR>/scripts/atlas_map.py" --project-root "<SKILL_DIR>" seed --book "<书目录>" --levels 2
   ```

   默认预览，确认加 `--apply`；只补不覆盖手工坐标。
4. **可选 · 势力面**：`political_regions` 叠政治面，`org` 是实体 id、`layer` 挂已有层（不新增层）；写完回扫 L1/L2 地点 attrs 的归属线索是否都有覆盖。
5. **看成熟度**：

   ```bash
   python "<SKILL_DIR>/scripts/atlas_map.py" --project-root "<SKILL_DIR>" levels --book "<书目录>"
   ```

   M0 无坐标 → M1 拓扑/示意 → M2 ≥3 条方向/距离证据 → M3 多层 → M4 时态。**不为「看起来高级」硬造证据**。
6. **审计**（有 x 错误先修数据，不急着构建）：

   ```bash
   python "<SKILL_DIR>/scripts/atlas_map.py" --project-root "<SKILL_DIR>" audit --book "<书目录>"
   python "<SKILL_DIR>/scripts/validate.py" --book "<书目录>"
   ```

7. **构建页面**：

   ```bash
   python "<SKILL_DIR>/scripts/atlas_map.py" --project-root "<SKILL_DIR>" build --book "<书目录>"
   ```

   自动审计+调 build.py 内联页面；产物固定 `index.html`，大书用 `--delivery link`。
8. **浏览器验收**：1440/1920/390 三种视口 + 每个 layer 单层；检查缩放复位、标签避让、题签/印章不压内容、控制台无 JS 报错、主图只留 L3 根地标楼、局部图抽屉下钻/返回/定位可用。

**发布边界**：地图 PNG/SVG 是传播物，`map_layout` 是唯一可编辑源，不要把导出图 OCR 回数据。字段细则见 `references/schema-spatial.md` / `web-contract.md` / `style-and-qa.md`。

---

# 收尾 · 提交（仓库开发时）

改完代码按 `AGENTS.md`：先 `python scripts/sync_skills.py` 同步分发副本、跑全量测试 `.\.venv\Scripts\python.exe -m pytest tests -q`，再 `git status`/`git diff --numstat` 核对范围后单主题提交。**禁止未经明确同意 git push**。bug 修复不升版本、不写 CHANGELOG（版本变更才写），用 commit message 记录即可。

新用户视角自检：把 `skills/novel-atlas` 复制到仓库外临时目录 → 各入口 `--help` 冒烟 → 用真实书跑一次 merge → 按阶段 5→6→7→8 补跑后处理与出图 → 清理临时目录。

# 全流程验收清单

- [ ] 前置：python 3.10+、原文可读、范围明确；`atlas_map.py info` 自检通过
- [ ] analyze：分章数正确 → realms 在抽取前定好 → 每批 catalog→写批次→lint 零错 → `--all` 跨批零冲突 → merge 无拒绝 → mentions apply → validate 通过 → place_levels check 退出 0 → build 出 index.html
- [ ] 按用户需要执行后续流程：ask 带出处 / audit 疑点有证据且状态标注 / compare 同 schema 且标注覆盖 / export 带 meta 不导原文 / map 审计通过且浏览器验收
- [ ] 只发前 N 章时用 `project.py --cutoff N` 生成冻结副本，不靠页面进度条
- [ ] 仓库开发：sync_skills → 全量测试 → 单主题提交，不 push，不混入用户自己的改动
