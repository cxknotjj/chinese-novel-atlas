---
name: webnovel-world-atlas
version: 2.4.1
display_name: 网文世界档案
display_name_en: Novel Atlas
description_zh: "把一部网文编译成可查、可分享、按进度不剧透的小说设定地图集：结构化拆书、带原文坐标的书内问答、疑点复核、跨书对比、设定集导出与小说地图渲染。"
description_en: "Compile a web novel into a searchable, spoiler-safe settings atlas: extraction, in-book Q&A, anomaly audit, comparison, export, and map rendering."
description: "把一部网文编译成可查、可分享、按阅读进度不剧透的小说设定地图集。六个流程共用同一份 data.json：拆书成结构化档案（analyze）、带原文坐标的书内问答（ask）、疑点复核（audit）、跨书指标对比（compare）、导出设定集/角色表（export）、小说地图编排与渲染（map）。适用于拆书、做人物关系图与知识图谱、整理设定、按章节查角色境界与伏笔回收、核对设定矛盾、比较两本书的节奏与伏笔回收率、生成设定地图集或世界地图。触发词：拆书、拆这本书、拆《XXX》、分析这本小说、生成人物图谱、人物关系图、整理设定、做个设定地图集、这本书里XX是谁、问书、查设定、XX现在什么境界、XX在第几章出现、XX和XX什么关系、有没有提到XX、伏笔回收、疑点、考据、矛盾、死亡又出现、战力倒退、对比这两本书、跨书比较、哪本书节奏更好、伏笔回收率对比、导出设定集、导出人物表、给我 CSV、导出到第 N 章、小说地图、生成地图、地图渲染、map_layout、世界地图、势力地图、novel atlas。"
---

> **脚本已内置**：本 skill 自带全部 CLI 与渲染资源，装完即可运行，**不需要 clone 仓库**。  
> 下文命令里的 `<SKILL_DIR>` 指当前 `SKILL.md` 所在目录；不同宿主安装位置不同，
> 以你实际加载到的路径为准，不要猜固定目录。产出路径（如 `output/{书名}/`）相对**当前工作目录**。
>
> **运行前提**：Python 3.9+，只用标准库，不需要任何 API key；Windows 上若没有 `python` 命令，把下文所有 `python` 换成 `py`。装完先自检一次：
> `python "<SKILL_DIR>/scripts/atlas_map.py" --project-root "<SKILL_DIR>" info` —— 能列出 atlas-kit 的 web 资产即安装正常（数量以 manifest 为准）。
>
> **命令都是单行**，bash / PowerShell 可直接粘贴（不再用行尾 `\` 续行）。
>
> **先 cd 到工作目录再跑**：否则 `output/{书名}/` 会落在当前目录（很可能就是 skill 目录本身）。
>
> **行为变更**见仓库根 `CHANGELOG.md`（https://github.com/cxknotjj/chinese-novel-atlas/blob/master/CHANGELOG.md；1.2.5 起 merge 会拒绝有 lint error 的批次）。

# Novel Atlas · 网文世界档案

一部小说 → 一份 `data.json`（人物 / 关系 / 章节 / 伏笔 / 地点 / 概念，每条都带 `chN[:pM]` 原文坐标（有段落才写 pM））→ 六个流程共用它。

## 先认意图，再只读那一份流程

| 用户想做的事                        | 读这个文件                   | 入口                                             |
| ----------------------------- | ----------------------- | ---------------------------------------------- |
| 拆一本新书、补批次、重跑合并与校验、生成图谱页       | `references/analyze.md` | `scripts/chunk.py` → 分批抽取 → `scripts/merge.py` |
| 问书里的人和事：谁、第几章出场、什么境界、和谁什么关系   | `references/ask.md`     | `scripts/seek.py` + `data.json`                |
| 复核疑点、标已核实 / 误报、可选联网核对         | `references/audit.md`   | `scripts/audit.py`                             |
| 两本书横向比节奏、伏笔、战力            | `references/compare.md` | `scripts/compare.py`                           |
| 导出设定集 / 角色表 / CSV / 静态站      | `references/export.md`  | `scripts/export.py`、`scripts/build.py`         |
| 给书画地图、补 `map_layout`、排查渲染     | `references/map.md`     | `scripts/atlas_map.py`（需 `--project-root <SKILL_DIR>`）+ `atlas-kit` |

**按需读取。** 入口是六份流程文档；字段语义看 `references/schema.md`（空间/地图字段单独在 `references/schema-spatial.md`，拆书产地图或排查地图时再读），视觉/契约看 `references/style-and-qa.md` 与 `references/web-contract.md`，地点分类看 `references/place-taxonomy.md`。地图素材随包内置，路径与数量以 `atlas-kit/manifest.json` 为准。

## 四条共同契约

1. **先找数据。** 一切从这里开始：`output/{书名}/data.json`。找不到就是还没拆，走 analyze。
2. **证据要能回原文。** 结论必须给可追溯坐标 + 原文片段：有段落信息写 `chN:pM`，只有章级信息写 `chN`；不允许伪造段落号。关系与伏笔的证据是 `{coordinate, quote}`（伏笔可为 `null`），`quote` 逐字摘录该段原文、≤120 字、不含换行。坐标只认这两种写法，`pM` 要落在该章的非空段落范围内，`quote` 要能在该章原文里找到，`validate.py` 会核对。
3. **默认只读。** 除用户明确要求，不直接改 `data.json`；要改走 `scripts/merge.py`、`scripts/mentions.py` 这类带校验的入口。
4. **不调外部 API。** 抽取、问答、复核都由执行 agent 自己完成；脚本只做确定性处理，不需要 key。

## 寻址：所有脚本只认 `--book`

**每个脚本都用同一个参数指书**：`--book "output/{书名}"`。书目录里的文件由脚本自己找，不要再拼 `data.json`、`chapters/`、`out/` 的路径（1.4.0 起旧的 `--data` / `--dir` / `--workdir` / 位置参数已移除）。

```
output/{书名}/             ← --book 就是这一层
├── meta.json              书身份（书名/作者/题材/平台/状态），写一次就够
├── data.json              档案主体
├── chapters/ch-*.txt      分章原文
├── out/batch-*.json       抽取批次
├── chunk-meta.json        分章元信息
├── anomalies.json         疑点索引
├── realms.json            境界体系
└── index.html             单页地图集（build 产出）
```

三个通用开关，含义固定：

| 参数 | 含义 | 默认 |
| --- | --- | --- |
| `--book DIR` | 书目录，必填 | — |
| `--out DIR` | **产物目录**（不是文件） | 由各脚本按书目录推导 |
| `--delivery single\|assets\|link` | 交付形态 | `single` |

`--delivery` 的三档：`single` 数据 + 素材全内嵌（单文件，可直接发人）、`assets` 数据内嵌但素材走 `assets/` 目录、`link` 数据另存 `data.js` + 素材 `assets/`（站点部署）。

**路径一律加双引号。** 书名常带空格或标点，`--book output/我的 书` 会被 shell 拆成两个参数，报 `unrecognized arguments: 书` —— 这个报错不会告诉你原因是空格。`--src` 同理。另外 `--book` 的相对路径按**当前工作目录**解析：不在项目根下运行时所有命令都会报「找不到书目录」，报错里会打印当前目录和同级已有的书。

**书身份在 `meta.json`，不在命令行。** 书名 / 作者 / 题材 / 平台 / 状态属于「这本书是什么」，不属于「这次做什么」，所以由 `chunk.py` 建初值、`merge.py` 补齐，之后所有命令直接读。命令行传同名参数只当本次覆盖。

**模式是子命令，不是开关。** `place_levels.py … check|write`、`realms.py … scan|write|check`、`mentions.py … scan|report|apply|places`、`audit.py … stats|list|show|mark|web-plan|web-report`；不带子命令时都是只读的那一档（`check` / `scan` / `stats`）。**每个子命令只接受自己那几个参数**，`--book` 写在子命令前 —— 想知道某一步要不要额外参数，看 `脚本.py <子命令> --help`，主 help 不会把别的子命令的开关混进来。

## `--json`：给程序读的输出

12 个脚本（`chunk` / `catalog` / `lint_batch` / `merge` / `realms` / `mentions` / `place_levels` / `validate` / `build` / `audit` / `failures` / `accuracy`）都认 `--json`：**stdout 只有一个 JSON**，人读进度改走 stderr。外壳四键固定：

| 键 | 含义 |
| --- | --- |
| `ok` | 退出码是否为 0 |
| `status` | `ok` / `needs_attention` / `error` |
| `command` | 脚本名；有子命令时写成 `realms check` 这种 |
| `book` | 书目录的绝对路径 |

`needs_attention` 表示「数据有问题、要人工处理」（退出码 1），**不是脚本故障**——别当工具坏了去重试。其余字段按脚本不同：`validate` 给 `errors[]` / `warnings[]` 与按规则计数，`chunk` 给 `chapters[]`，`catalog` 给 `counts` / `catalog` / `notes`，`merge` 给 `stats`，`build` 给 `output` / `size_bytes` / `inline_assets`，`audit` 给 `items[]`（`list`）/ `by_severity`+`by_kind`（`stats`）/ `leads[]`+`blocked[]`（`web-report`），`failures` 给 `by_code` / `distinct_errors` / `low_confidence`，`accuracy` 给 `chapters` / `entities` / `relations` / `foreshadows` / `evidence` 各项指标与问题清单。`audit mark` 的复核结果放在 `verdict` 键，因为 `status` 被外壳占用。

退出码语义不变：`0` 通过 / `1` 需要处理 / `2` 参数错。不用 `--json` 时输出与以前完全一致，人读文本没有被替换。

## 最短路径

```bash
# 1) 分章（抽取由 agent 读 chapters/ 完成，模板见 scripts/batch_template.md）
#    不足 300 字的章默认被丢弃（会列出章号；样书/短篇加 --min-chars 0）
python "<SKILL_DIR>/scripts/chunk.py" --book "output/{书名}" --src "<文件路径>"

# 2) 定境界体系：必须在分批抽取之前，整本只做一次
#    写出 realms.json（order 已按常见体系排好），抽取时每批都用这些 id 填 power_history
#    没命中境界词的书写“未生成”，不必管它，直接往下走
python "<SKILL_DIR>/scripts/realms.py" --book "output/{书名}" write

# 3) 写每批之前先取权威目录，填进 batch_template.md 的三个占位符
#    --before batch-NN 表示只读前 NN-1 批；长书并行时先串行写第 1 批，再冻结目录分派其余批次
python "<SKILL_DIR>/scripts/catalog.py" --book "output/{书名}" --before batch-01 --out catalog.md
# 写完一批立刻自检（错误非零退出）；全部批次写完可用 --all 一次复查
#    证据坐标与 quote 也在这里查，不用等 merge 后的 validate
python "<SKILL_DIR>/scripts/lint_batch.py" --book "output/{书名}" --batch batch-01
python "<SKILL_DIR>/scripts/lint_batch.py" --book "output/{书名}" --all
# 失败会自动记进 out/failures.jsonl（不是日志，是样本）；修完看分布再决定补规则还是补 prompt
python "<SKILL_DIR>/scripts/failures.py" --book "output/{书名}" stats

# 4) 合并一次即可 → 提及追踪 → 校验
python "<SKILL_DIR>/scripts/merge.py" --book "output/{书名}" --genre 仙侠 --platform 起点
# ↑ 标注只需这一次：会写进 meta.json，之后重跑不用再传
python "<SKILL_DIR>/scripts/mentions.py" --book "output/{书名}" apply
python "<SKILL_DIR>/scripts/validate.py" --book "output/{书名}"
# 地点 level/branch 不由 merge 生成：缺了地点志会平铺、地图分层只剩骨架
python "<SKILL_DIR>/scripts/place_levels.py" --book "output/{书名}" check

# 5) 出页面：单页地图集（默认单文件，不用再加参数）
#    产物固定叫 index.html（不传 --name；1.3.0 起不再产出 atlas.html）
python "<SKILL_DIR>/scripts/build.py" --book "output/{书名}"

# 6) 只看前 N 章：一条命令产出独立副本（默认 output/{书名}/project-N）
python "<SKILL_DIR>/scripts/project.py" --book "output/{书名}" --cutoff 50

# 7) 可选：有 gold set 时给这次拆书打分（改动前后各跑一次，对比同一份指标）
python "<SKILL_DIR>/scripts/accuracy.py" --book "output/{书名}" --gold "eval/gold/{书名}-1-200.json"
```

**书身份只传一次。** `--title` / `--author` / `--genre` / `--platform` / `--status` 第一次 merge 时传，脚本写进 `<book>/meta.json`；之后重跑 merge 省略它们也不会被重置（1.4.0 及以前会静默重置成「未标注」/空）。要改就再传一次，值会覆盖并写回。合并输出里的「状态 …（来自 meta.json）」标明这次用的是哪来的值。

**`--status` 默认「完结」。** 连载中的书第一次 merge 带 `--status 连载中`（或直接写进 `meta.json`）；都不给时终端会提示这是默认值，页头也会显示「完结」。

**merge 会先复查每批。** `out/batch-*.json` 有 lint error 时直接拒绝合并（退出码 1），按提示修好再跑；确需强行合并加 `--allow-lint-errors`。

**`chunk.py` 默认丢弃 300 字以下的章。** 判据是 `--min-chars`（默认 300），被丢的章不会进 `chapters/`；有章被丢时终端会列出章号与字数，`chunk-meta.json` 的 `skipped_chapters` 存完整清单，`--json` 也给同一个数组。这时 `chapters_found` 与 `chapters_written` 会对不上，是**预期行为**而不是故障——章号保留原编号（可能出现 `ch-0001`、`ch-0003`）。短章、样章或拆短篇时加 `--min-chars 0`，否则可能写出 0 章而退出码仍是 0。

**改 prompt / 改规则之后先跑 gold set，别看单本的手感。** 标注一小段（前 100–200 章）作为 `eval/gold/<书名>-<区间>.json`，之后每次改动都用同一条命令对比：`accuracy.py` 会给出章节标题一致率、实体/地点/关系/伏笔召回、实体精确率（扣标注错误、过并、欠并）、首现章偏差、证据有效率（引文是否真在原文里）与 gold 自检。指标掉了一定是改动引入了回归，涨了才算改进——**没有 gold set 的「感觉好多了」不算数**。gold set 最小字段：`chapters[]`（`ch`/`title`）、`entities[]` / `places[]`（`name`/`aliases`/`first_ch`）、`relations[]`（`s`/`t`/`type`）、`foreshadows[]`（`plant_ch`/`payoff_ch`/`keys`）、`realms[]`，外加只影响精确率的 `candidate_errors[]`（`verdict` 取 `duplicate`/`wrong_type`/`ungrounded`/`junk` 计错，`naming`/`descriptive`/`suspect_duplicate` 只算警告）。仓库里的 `eval/gold/README.md` 是一份完整示例与标注口径。只给了坐标没给 `quote` 的产物会显示「无可核验证据」，那是候选的问题，不是脚本坏了。

**地点层级要显式补齐，不能指望 merge。** `places[].level` / `branch` 不是原文抽取字段，`merge.py` 只做归并、不推导；整片缺失时 `validate.py` 只给一条聚合警告，但地点志会退化成平铺、地图分层只剩骨架（1.2.9 的 800 章重跑就这么丢过一次）。`place_levels.py … check` 退出码 1 就换成 `write` 补结构上无争议的部分，再按 `--report` 的清单人工复核；不要为了过校验给地点硬凑深度。

## 跑通了长什么样

`merge.py` 正常结束会打印统计，数字随书变，但形状是：

```
实体    6 → 6（去重）
章节    10 / 10（覆盖 100.0%）
输出    data.json
```

`chapters_out / chapters_total` 不到 100% 说明只拆了部分章；`validate.py` 最后一行必须是 `结果：通过`（有 warning 时是 `结果：通过 · 警告 N`）；`build.py` 必须打印 `输出 …（… KB，…）`，末尾是 `单文件内嵌（数据 + 素材）`。要用 `--delivery assets` / `link` 出站点形态时分发要连 `assets/`（和 `data.js`）一起拷。看到「拒绝合并」「校验失败」，或 `chapters` 一个都没写出来又不是短章 / `--min-chars` 所致，才是没跑完，按提示修。

## 数据契约

字段、证据格式、`status` 判定规则统一在 `references/schema.md`，空间关系与地图字段在 `references/schema-spatial.md`；地图前端契约在 `references/web-contract.md`，视觉与验收见 `references/style-and-qa.md`，常见故障见 `references/map.md`。

一次安装覆盖全部六个流程，不需要为「问书」「导出」再装别的 skill。
