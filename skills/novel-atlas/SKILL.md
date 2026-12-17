---
name: webnovel-world-atlas
version: 4.14.0
display_name: 网文小说世界档案
display_name_en: Novel Atlas
description_zh: "把一部网文编译成可查、可分享、按进度不剧透的小说设定地图集：结构化拆书、带原文坐标的书内问答、疑点复核、跨书对比、设定集导出与小说地图渲染。"
description_en: "Compile a web novel into a searchable, spoiler-safe settings atlas: extraction, in-book Q&A, anomaly audit, comparison, export, and map rendering."
description: "把一部网文编译成可查、可分享、按阅读进度不剧透的小说设定地图集。六个流程共用同一份 atlas/ 档案：拆书成结构化档案（analyze）、带原文坐标的书内问答（ask）、疑点复核（audit）、跨书指标对比（compare）、导出设定集/角色表（export）、小说地图编排与渲染（map）。适用于拆书、做人物关系图与知识图谱、整理设定、按章节查角色境界与伏笔回收、核对设定矛盾、比较两本书的节奏与伏笔回收率、生成设定地图集或世界地图。触发词：拆书、拆这本书、拆《XXX》、分析这本小说、生成人物图谱、人物关系图、整理设定、做个设定地图集、这本书里XX是谁、问书、查设定、XX现在什么境界、XX在第几章出现、XX和XX什么关系、有没有提到XX、伏笔回收、疑点、考据、矛盾、死亡又出现、战力倒退、对比这两本书、跨书比较、哪本书节奏更好、伏笔回收率对比、导出设定集、导出人物表、给我 CSV、导出到第 N 章、小说地图、生成地图、地图渲染、map_layout、世界地图、势力地图、novel atlas。"
---

> **脚本已内置**：本 skill 自带全部 CLI 与渲染资源，装完即可运行，**不需要 clone 仓库**。  
> 下文命令里的 `<SKILL_DIR>` 指当前 `SKILL.md` 所在目录；不同宿主安装位置不同，
> 以你实际加载到的路径为准，不要猜固定目录。产出路径（如 `output/{书名}/`）相对**当前工作目录**。
>
> **运行前提**：Python 3.10+，只用标准库，不需要任何 API key；Windows 上若没有 `python` 命令，把下文所有 `python` 换成 `py`。装完先自检一次：
> `python "<SKILL_DIR>/scripts/atlas_map.py" --project-root "<SKILL_DIR>" info` —— 能列出 atlas-kit 的 web 资产即安装正常（数量以 manifest 为准）。
>
> **命令都是单行**，bash / PowerShell 可直接粘贴（不再用行尾 `\` 续行）。
>
> **先 cd 到工作目录再跑**：否则 `output/{书名}/` 会落在当前目录（很可能就是 skill 目录本身）。
>
> **行为变更**见仓库根 `CHANGELOG.md`（https://github.com/cxknotjj/chinese-novel-atlas/blob/master/CHANGELOG.md）。

# Novel Atlas · 网文世界档案

一部小说 → 一个 `atlas/` 目录（按域切片：人物 / 关系 / 章节 / 伏笔 / 地点 / 概念，每条都带 `chN[:pM]` 原文坐标（有段落才写 pM））→ 六个流程共用它。

## 先认意图，再只读那一份流程

| 用户想做的事                        | 读这个文件                   | 入口                                             |
| ----------------------------- | ----------------------- | ---------------------------------------------- |
| 拆一本新书、补批次、重跑合并与校验、生成图谱页       | `references/analyze.md` | `scripts/chunk.py` → 分批抽取 → `scripts/merge.py` |
| 问书里的人和事：谁、第几章出场、什么境界、和谁什么关系   | `references/ask.md`     | `scripts/seek.py` + `atlas/`                |
| 复核疑点、标已核实 / 误报、可选联网核对         | `references/audit.md`   | `scripts/audit.py`                             |
| 两本书横向比节奏、伏笔、战力            | `references/compare.md` | `scripts/compare.py`                           |
| 导出设定集 / 角色表 / CSV / 静态站      | `references/export.md`  | `scripts/export.py`、`scripts/build.py`         |
| 给书画地图、补 `map_layout`、排查渲染     | `references/map.md`     | `scripts/atlas_map.py`（需 `--project-root <SKILL_DIR>`）+ `atlas-kit` |

**按需读取。** 入口是六份流程文档；字段语义看 `references/schema.md`（空间/地图字段单独在 `references/schema-spatial.md`，拆书产地图或排查地图时再读），视觉/契约看 `references/style-and-qa.md` 与 `references/web-contract.md`，地点分类看 `references/place-taxonomy.md`，各脚本参数与默认值看 `references/cli-contract.md`，各校验器错误码/规则标签看 `references/error-codes.md`。地图素材随包内置，路径与数量以 `atlas-kit/manifest.json` 为准。

## 拆书走委派：父 agent 分派，子 agent 抽批

`analyze` 的抽取阶段默认交给子智能体写，父 agent 只做分派、验收和合并，不一个人顺序抽完。

- **先串行一趟再分发。** 第 1 批由父 agent 自己写，跑 `catalog.py` 冻结实体 id 与地名 id 目录，之后其余批次才分派；否则各批各起一套 id，合并期全是别名冲突。
- **分派指令必须自包含。** 子 agent 看不到上下文，指令里要带：`<SKILL_DIR>` 绝对路径、批次号与章号范围、`scripts/batch_template.md` 路径、工作目录下的 `catalog.md` 与 `catalog-full.md` 全量索引的绝对路径、输出路径、`lint_batch.py` 自检命令，以及「只读本批 `chapters/`、不读其他批次、不调外部 API」。紧凑目录读进上下文；全量索引不注入，查不到 id 时按模板硬规则 grep。
- **一批一个写者。** 每个 `batch-XX.json` 只交给一个子 agent，分派前先列出批次表，避免并发覆盖同一个文件。
- **并行度 4–8。** 子 agent 之间不共享上下文，命名不一致属正常，交给 `merge.py` 归并；`merge.py` 只由父 agent 单点跑一次，不并行 merge。
- **滚动补位，不设波次栅栏。** 并行槽位始终填满：哪个子 agent 先返回，验收通过就立刻把下一个待抽批次分派出去，不要等同一波全部回来再发下一波；一个慢批次只占一个槽，不得拖住其余槽位。
- **逐批验收。** JSON 可解析、章号齐全、`lint_batch.py` 无 error 才算收；失败批次回派重写，不写 `batch-XX.failed.json` 之类的失败留证。
- **不搞形式主义。** 10 章以内只有一个批次，父 agent 直接串行写；宿主没有子 agent 能力时同样退回串行，产物与并行一致，只是慢。

批次表、prompt 要素与验收口径的完整说明只在 `references/analyze.md` 第 3 步，这里不重复。

## 五条共同契约

1. **先找数据。** 查数据先找 `output/{书名}/atlas/manifest.json`，用 `slices.py read` 只读需要的域；`data.json` 只出现在旧书里，先跑 `slices.py migrate`。找不到 atlas 就是还没拆，走 analyze。
2. **证据要能回原文。** 结论必须给可追溯坐标 + 原文片段：有段落信息写 `chN:pM`，只有章级信息写 `chN`；不允许伪造段落号。关系与伏笔的证据是 `{coordinate, quote}`（伏笔可为 `null`），`quote` 逐字摘录该段原文、≤120 字、不含换行。坐标只认这两种写法，`pM` 要落在该章的非空段落范围内，`quote` 要能在该章原文里找到，`validate.py` 会核对。
3. **默认只读。** 除用户明确要求，不直接改 `atlas/`；要改走 `scripts/merge.py`、`scripts/mentions.py` 这类带校验的入口。
4. **按域读取。** 脚本通过 `AtlasStore(book, needs=(...))` 声明需要的切片；agent 查数据用 `slices.py read`，不整本加载档案。
5. **不调外部 API。** 抽取、问答、复核都由执行 agent 自己完成；脚本只做确定性处理，不需要 key。

## 寻址：脚本统一用 `--book`

**绝大多数脚本用同一个参数指书**：`--book "output/{书名}"`。`compare.py` 例外，用 `--book-a` / `--book-b`；`atlas_map.py` 还要额外传 `--project-root "<SKILL_DIR>"`。书目录里的文件由脚本自己找，不要再拼 `data.json`、`chapters/`、`out/` 的路径（旧的 `--data` / `--dir` / `--workdir` / 位置参数已移除）。

```
output/{书名}/             ← --book 就是这一层
├── meta.json              书身份（书名/作者/题材/平台/状态），写一次就够
├── atlas/                 按域切片 + manifest（merge 生成的最终产物，不要手改）
├── chapters/ch-*.txt      分章原文
├── out/batch-*.json       抽取批次
├── chunk-meta.json        分章元信息
├── anomalies.json         疑点索引
├── realms.json            境界体系（权威，v3）
├── realms.scan.json       境界扫描层（机器，可重写）
├── realms.overrides.json  境界人工层（不会被重扫覆盖）
├── realms.pending.json    抽取时的体系外境界名（merge 收集，agent 写结论）
├── place_levels.overrides.json  地点层级的人工结论（优先级高于脚本推导）
└── index.html             单页地图集（build 产出）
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

三个通用开关，含义固定：

| 参数 | 含义 | 默认 |
| --- | --- | --- |
| `--book DIR` | 书目录，必填 | — |
| `--out DIR/PATH` | 输出位置；多数脚本是**目录**，`catalog.py` / `failures.py export` 是文件 | 不给时用书目录下的默认位置；给了相对路径按**当前工作目录**解析 |
| `--delivery single\|assets\|link` | 交付形态 | `single` |

`--delivery` 的三档：`single` 数据 + 素材全内嵌（单文件，可直接发人）、`assets` 数据内嵌但素材走 `assets/` 目录、`link` 数据按域拆成 `atlas-web/*.js`（首屏只取 `manifest.js` + `core.js`）+ 素材 `assets/`（站点部署）。

**路径一律加双引号。** 书名常带空格或标点，`--book output/我的 书` 会被 shell 拆成两个参数，报 `unrecognized arguments: 书` —— 这个报错不会告诉你原因是空格。`--src` 同理。另外 `--book` 的相对路径按**当前工作目录**解析：不在项目根下运行时所有命令都会报「找不到书目录」，报错里会打印当前目录和同级已有的书。

`--out` 的口径相同：给了相对路径就按**当前工作目录**解析，**不按书目录**；完全不传才是书目录下的默认位置。所以 `--out catalog.md` 在项目根运行会落成 `./catalog.md`，而不是 `output/{书名}/catalog.md`。要固定位置就写绝对路径，别假设它跟着 `--book` 走。

**旧书迁移。** 只有 `data.json`、**没有** `out/batch-*.json` 的旧目录先跑 `python "<SKILL_DIR>/scripts/slices.py" --book "output/{书名}" migrate`，转成 `atlas/` 并删除旧文件；之后所有命令只认 atlas。目录里已经有批次时不能迁移：`data.json` 只是上一次合并的快照，`migrate` 会拒绝并让你跑 `merge.py`（真要用快照覆盖加 `--force`）。`atlas/` 不存在时，`build.py` / `export.py` 不会出页面，而是按「有批次 → merge、只有 data.json → migrate、都没有 → 回第 1 步」告诉你下一步；`atlas/` 比批次旧时同样拒绝，先重跑 `merge.py`。

**书身份在 `meta.json`，不在命令行。** 书名 / 作者 / 题材 / 平台 / 状态属于「这本书是什么」，不属于「这次做什么」，所以由 `chunk.py` 建初值、`merge.py` 补齐，之后所有命令直接读。命令行传同名参数只当本次覆盖。

**模式是子命令，不是开关。** `place_levels.py … check|write|audit`、`realms.py … scan|write|synthesize|review|check`、`mentions.py … scan|report|apply|places`、`audit.py … stats|list|show|mark|web-plan|web-report`；不带子命令时都是只读的那一档（`check` / `scan` / `stats`）。**每个子命令只接受自己那几个参数**，`--book` 写在子命令前后都可以 —— 想知道某一步要不要额外参数，看 `脚本.py <子命令> --help`，主 help 不会把别的子命令的开关混进来。

## `--json`：给程序读的输出

13 个脚本（`chunk` / `catalog` / `lint_batch` / `merge` / `realms` / `mentions` / `place_levels` / `validate` / `build` / `audit` / `failures` / `seek` / `slices`）都认 `--json`：**stdout 只有一个 JSON**，人读进度改走 stderr。外壳四键固定：

| 键 | 含义 |
| --- | --- |
| `ok` | 退出码是否为 0 |
| `status` | `ok` / `needs_attention` / `error` |
| `command` | 脚本名；有子命令时写成 `realms check` 这种 |
| `book` | 书目录的绝对路径 |

**唯一的例外是 `seek.py`**：它的 `--json` 直接输出命中数组（每条带 `coordinate` / `ch` / `p` / `text` / `before` / `after`），没有外壳——命中 0 处时是 `[]`、退出码 1。要外壳就不要用 `seek --json`，改用 `slices read`。

`needs_attention` 表示「数据有问题、要人工处理」（退出码 1），**不是脚本故障**——别当工具坏了去重试。其余字段按脚本不同：`validate` 给 `errors[]` / `warnings[]` 与按规则计数，`chunk` 给 `chapters[]`，`catalog` 给 `counts` / `catalog` / `notes`，`merge` 给 `stats`，`build` 给 `output` / `size_bytes` / `inline_assets`，`audit` 给 `items[]`（`list`）/ `by_severity`+`by_kind`（`stats`）/ `leads[]`+`blocked[]`（`web-report`），`failures` 给 `by_code` / `distinct_errors` / `low_confidence`，`slices` 给 `slices`（`list`）/ `slice`+`total`+`shown`+`items[]`（`read`）。`audit mark` 的复核结果放在 `verdict` 键，因为 `status` 被外壳占用。

退出码语义不变：`0` 通过 / `1` 需要处理 / `2` 参数错。不用 `--json` 时输出与以前完全一致，人读文本没有被替换。

## 最短路径

```bash
# 1 分章 · 2 定境界 · 3 抽取并逐批自检 · 4 合并与校验 · 5 出页面
python "<SKILL_DIR>/scripts/chunk.py" --book "output/{书名}" --src "<文件路径>"
python "<SKILL_DIR>/scripts/migrate_realms.py" --book "output/{书名}"   # 仅旧书：旧 format → v3
python "<SKILL_DIR>/scripts/realms.py" --book "output/{书名}" write
python "<SKILL_DIR>/scripts/catalog.py" --book "output/{书名}" --before batch-01 --out catalog.md
python "<SKILL_DIR>/scripts/lint_batch.py" --book "output/{书名}" --all
python "<SKILL_DIR>/scripts/merge.py" --book "output/{书名}" --genre 仙侠 --platform 起点
python "<SKILL_DIR>/scripts/slices.py" --book "output/{书名}" list
python "<SKILL_DIR>/scripts/slices.py" --book "output/{书名}" check
python "<SKILL_DIR>/scripts/mentions.py" --book "output/{书名}" apply
python "<SKILL_DIR>/scripts/validate.py" --book "output/{书名}"
python "<SKILL_DIR>/scripts/place_levels.py" --book "output/{书名}" audit --report "output/{书名}/place-audit.md"
python "<SKILL_DIR>/scripts/place_levels.py" --book "output/{书名}" check
python "<SKILL_DIR>/scripts/build.py" --book "output/{书名}"
```

**这只是命令骨架，不是流程说明。** 为什么这一步必须先做、什么时候必须停下来问用户、批次 JSON 怎么写、可选的疑点索引与截断副本，全在 `references/analyze.md`——那份是唯一完整的流程，这里不重复。照这份骨架敲完却没有 `out/batch-*.json`，说明中间「写批次」没做，回 analyze 第 3 步。

**`scripts/na_*.py` 不要直接调。** 它们是内部模块，由上面这些入口 import（`na_book` / `na_merge_*` / `na_schema` 等），单独跑会缺参数或没有输出。对外只有不带 `na_` 前缀的那批脚本。

## 跑通了长什么样

`merge.py` 正常结束会打印统计，数字随书变，但形状是：

```
实体    6 → 6（去重）
章节    10 / 10（覆盖 100.0%）
输出    atlas/
```

`chapters_out / chapters_total` 不到 100% 说明只拆了部分章；`validate.py` 最后一行必须是 `结果：通过`（有 warning 时是 `结果：通过 · 警告 N`）；`build.py` 必须打印 `输出 …（… KB，…）`，末尾是 `单文件内嵌（数据 + 素材）`。要用 `--delivery assets` / `link` 出站点形态时分发要连 `assets/` 一起拷（`link` 还要带上 `atlas-web/`）。看到「拒绝合并」「校验失败」，或 `chapters` 一个都没写出来又不是短章 / `--min-chars` 所致，才是没跑完，按提示修。

## 数据契约

字段、证据格式、`status` 判定规则统一在 `references/schema.md`，空间关系与地图字段在 `references/schema-spatial.md`；地图前端契约在 `references/web-contract.md`，视觉与验收见 `references/style-and-qa.md`，常见故障见 `references/map.md`。

一次安装覆盖全部六个流程，不需要为「问书」「导出」再装别的 skill。
