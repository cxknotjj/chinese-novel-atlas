---
name: webnovel-world-atlas
version: 1.3.2
display_name: 网文世界档案
display_name_en: Novel Atlas
description_zh: "把一部网文编译成可查、可分享、按进度不剧透的世界档案：结构化拆书、带原文坐标的书内问答、疑点复核、跨书对比、读者站导出与小说地图渲染。"
description_en: "Compile a web novel into a searchable, spoiler-safe world archive: extraction, in-book Q&A, anomaly audit, comparison, reader-site export, and map rendering."
description: "把一部网文编译成可查、可分享、按阅读进度不剧透的世界档案。六个流程共用同一份 data.json：拆书成结构化档案（analyze）、带原文坐标的书内问答（ask）、疑点复核（audit）、跨书指标对比（compare）、导出读者站/设定集/角色表（export）、小说地图编排与渲染（map）。适用于拆书、做人物关系图与知识图谱、整理设定、按章节查角色境界与伏笔回收、核对设定矛盾、比较两本书的节奏与伏笔回收率、生成读者站或世界地图。触发词：拆书、拆这本书、拆《XXX》、分析这本小说、生成人物图谱、人物关系图、整理设定、做个读者站、这本书里XX是谁、问书、查设定、XX现在什么境界、XX在第几章出现、XX和XX什么关系、有没有提到XX、伏笔回收、疑点、考据、矛盾、死亡又出现、战力倒退、对比这两本书、跨书比较、哪本书节奏更好、伏笔回收率对比、导出读者站、导出设定集、导出人物表、给我 CSV、导出到第 N 章、小说地图、生成地图、地图渲染、map_layout、世界地图、势力地图、novel atlas。"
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
| 导出读者站 / 单文件 / 设定集 / 角色表 / CSV | `references/export.md`  | `scripts/export.py`、`scripts/build_reader.py`  |
| 给书画地图、补 `map_layout`、排查渲染     | `references/map.md`     | `scripts/atlas_map.py`（需 `--project-root <SKILL_DIR>`）+ `atlas-kit` |

**按需读取。** 入口是六份流程文档；字段语义看 `references/schema.md`，视觉/契约看 `references/style-and-qa.md` 与 `references/web-contract.md`，地点分类看 `references/place-taxonomy.md`。地图素材随包内置，路径与数量以 `atlas-kit/manifest.json` 为准。

## 四条共同契约

1. **先找数据。** 一切从这里开始：`output/{书名}/data.json`。找不到就是还没拆，走 analyze。
2. **证据要能回原文。** 结论必须给可追溯坐标：有段落信息写 `chN:pM`，只有章级信息写 `chN`；不允许伪造段落号。
3. **默认只读。** 除用户明确要求，不直接改 `data.json`；要改走 `scripts/merge.py`、`scripts/mentions.py` 这类带校验的入口。
4. **不调外部 API。** 抽取、问答、复核都由执行 agent 自己完成；脚本只做确定性处理，不需要 key。

## 最短路径

```bash
# 1) 分章（抽取由 agent 读 chapters/ 完成，模板见 scripts/batch_template.md）
#    不足 300 字的章默认被丢弃（可能写出 0 章且退出码 0）；样书/短篇加 --min-chars 0
python "<SKILL_DIR>/scripts/chunk.py" "<文件路径>" --out output/{书名}/

# 2) 每批写完立刻自检（错误非零退出）→ 合并批次 → 全局境界 → 重跑合并 → 提及追踪 → 校验
python "<SKILL_DIR>/scripts/lint_batch.py" --batch output/{书名}/out/batch-01.json --chapters output/{书名}/chapters/ --meta output/{书名}/chunk-meta.json
python "<SKILL_DIR>/scripts/merge.py" output/{书名}/ --genre 仙侠 --platform 起点
python "<SKILL_DIR>/scripts/realms.py" output/{书名}/ --write    # 产出 realms.candidate.json
# 核对候选后按 references/schema.md 的 realms/power_history 结构手写 realms.json，不要直接改名 candidate
# 候选里 realm_words / layer_max 全空（书里没有境界词）就跳过这步，直接跑下面的第二次 merge
python "<SKILL_DIR>/scripts/merge.py" output/{书名}/ --genre 仙侠 --platform 起点
python "<SKILL_DIR>/scripts/mentions.py" output/{书名}/ --apply
python "<SKILL_DIR>/scripts/validate.py" output/{书名}/data.json
# 地点 level/branch 不由 merge 生成：缺了地点志会平铺、地图分层只剩骨架
python "<SKILL_DIR>/scripts/place_levels.py" --data output/{书名}/data.json --check

# 3) 出页面：单文件档案 / 按进度截断的读者站
#    单页产物固定叫 index.html（不传 --name；1.3.0 起不再产出 atlas.html）
python "<SKILL_DIR>/scripts/build.py" --data output/{书名}/data.json --out output/{书名}/
python "<SKILL_DIR>/scripts/build_reader.py" --data output/{书名}/data.json --out output/{书名}/reader --single

# 4) 只看前 N 章：一条命令产出独立副本（文本安全 + 祖先闭包 + 自动校验）
python "<SKILL_DIR>/scripts/project.py" --data output/{书名}/data.json --cutoff 50 --out output/{书名}/reader-50/
```

**merge 的 `--genre` / `--platform` 不粘住。** 第二次 merge（补 `realms.json` 后重跑）如果省略它们，`meta.genre` 会被重置成「未标注」、`platform` 变空；每次重跑都带同一组参数。

**`--status` 默认「完结」。** 连载中的书在每次 merge 都显式带 `--status 连载中`；不传时终端会提示当前写的是默认值，读者站页头也会显示「完结」。

**merge 会先复查每批。** `out/batch-*.json` 有 lint error 时直接拒绝合并（退出码 1），按提示修好再跑；确需强行合并加 `--allow-lint-errors`。

**`chunk.py` 默认丢弃 300 字以下的章。** 判据是 `--min-chars`（默认 300），被丢的章不会进 `chapters/`，`chunk-meta.json` 里 `chapters_found` 与 `chapters_written` 会对不上。短章、样章或拆短篇时加 `--min-chars 0`，否则可能写出 0 章而退出码仍是 0。

**地点层级要显式补齐，不能指望 merge。** `places[].level` / `branch` 不是原文抽取字段，`merge.py` 只做归并、不推导；整片缺失时 `validate.py` 只给一条聚合警告，但地点志会退化成平铺、地图分层只剩骨架（1.2.9 的 800 章重跑就这么丢过一次）。`place_levels.py --check` 退出码 1 就先 `--write` 补结构上无争议的部分，再按 `--report` 的清单人工复核；不要为了过校验给地点硬凑深度。

## 跑通了长什么样

`merge.py` 正常结束会打印统计，数字随书变，但形状是：

```
实体    6 → 6（去重）
章节    10 / 10（覆盖 100.0%）
输出    data.json
```

`chapters_out / chapters_total` 不到 100% 说明只拆了部分章；`validate.py` 最后一行必须是 `结果：通过`（有 warning 时是 `结果：通过 · 警告 N`）；`build.py` 必须打印 `输出 …（… KB，…）`，末尾是 `单文件内嵌`（素材已内联，可单文件分发）或 `素材外链 assets/`（无 `map_layout` 时的省体积模式，分发要连 `assets/` 一起拷，要单文件加 `--assets inline`）。看到「拒绝合并」「校验失败」，或 `chapters` 一个都没写出来又不是短章 / `--min-chars` 所致，才是没跑完，按提示修。

## 数据契约

字段、证据格式、`status` 判定规则统一在 `references/schema.md`；地图前端契约在 `references/web-contract.md`，视觉与验收见 `references/style-and-qa.md`，常见故障见 `references/map.md`。

一次安装覆盖全部六个流程，不需要为「问书」「导出」再装别的 skill。
