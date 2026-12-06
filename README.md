# Novel Atlas

**把一本 200 万字的网文，做成能边看边查的世界百科——读到第 47 章，就只显示到第 47 章的设定，不剧透后面。**

[![GitHub stars](https://img.shields.io/github/stars/cxknotjj/chinese-novel-atlas?style=social)](https://github.com/cxknotjj/chinese-novel-atlas)
[![contract](https://github.com/cxknotjj/chinese-novel-atlas/actions/workflows/contract.yml/badge.svg)](https://github.com/cxknotjj/chinese-novel-atlas/actions/workflows/contract.yml)
[![version](https://img.shields.io/badge/version-3.3.7-A6314A)](CHANGELOG.md)
[![Python](https://img.shields.io/badge/Python-3.10%2B-3D6B7D)](https://www.python.org/)
[![tests](https://img.shields.io/badge/tests-CI-5A7A5E)](https://github.com/cxknotjj/chinese-novel-atlas/actions)
[![data](https://img.shields.io/badge/data-atlas%2F%20slices-8A7254)](skills/novel-atlas/references/schema.md)
[![MIT](https://img.shields.io/badge/license-MIT-5A7A5E)](LICENSE)
![Skills](https://img.shields.io/badge/Skills-1%20skill%2C%206%20flows-5A7A5E)

**[小说设定地图集（在线 Demo，免安装）](https://deerfect.me/chinese-novel-atlas/demo/)** ·
[数据契约](skills/novel-atlas/references/schema.md) ·
[功能文档](docs/功能文档.md) ·
[English](README_EN.md)

## ⚡ 3 分钟看懂

- **先看效果（不用安装）**：打开[在线 Demo](https://deerfect.me/chinese-novel-atlas/demo/)，拖动顶部阅读进度条——人物、地点、关系、伏笔和地图会一起截断到第 N 章。
- **拆自己的书**：按下方「安装」一节装好 skill，在 Agent 里说“拆《我的书》”；完整流程见 [analyze](skills/novel-atlas/references/analyze.md)。
- **想二次开发**：先看[功能文档](docs/功能文档.md)和[数据契约](skills/novel-atlas/references/schema.md)。

> 演示数据来自《凡人修仙传》的分析样本，仅用于技术演示；页面中的原文均为短引文。

![小说设定地图集：九个视图共用一份 atlas 档案](docs/screenshots/reader-home-fanren.png)

同一份 `atlas/` 切片档案投影出九个视图：总览、人物图谱、设定百科、地点志、世界地图、势力版图、节奏曲线、境界轨迹、伏笔台账。地点志按 L1–L4 分成大陆 / 海洋 / 界面三条分支，L1 始终是可阅读的真实地名，不以隐藏根节点占位。拖动顶部进度条，整站内容跟着截断到你读到的那一章。

视觉是 3.2 起的「青简赭墨」：左侧墨色书脊常驻导航，朱砂印章取书名首字，卷首一条水墨远山；正文纸色打底、朱砂点缀，不贴位图。3.3 把 PC 与移动端最小字号统一到 12px。

---

## 🧭 为什么是 Skill 而不是网页

- **核心是 1 个 Agent Skill，内含 6 条流程。** 分析、问答、对比、导出、地图、疑点复核都能被 Agent 直接调用；`index.html` 只是同一份数据的发布面。
- **每条结论都能回到原文。** 人物、地点、关系、伏笔、地图节点都带 `chN:pM` 坐标；没有证据的推断不写入档案。
- **一份 `atlas/` 档案投影成多种产物。** 单页地图集、地图、设定集、角色表、跨书指标，共享同一套实体与证据。
- **按域加载，首屏不背全量数据。** link 形态首屏只加载 `manifest.js` + `core.js`；点图谱才取 entities/relations，点地图才取 places/spatial。旧书用 `slices.py migrate` 转成 atlas。
- **读者向，不剧透。** 用 `cutoff_ch` 按阅读进度截断人物、关系、伏笔和地图层；未来内容默认锁定。`foreshadows.content` / 实体 `desc` 若写成回收期口吻（「后来 / 后被 / 最终…」），`validate.py` 会报「剧透」——页面按埋设章截断整条记录、不会改写文本。
- **视觉不是贴图。** 地图由 manifest 中的底件 webp + 代码/SVG 变量层组成，并按 L1–L4 叠加区域底形与聚落 stamp；境界轨迹用多色相时间线，同境界由浅到深，突破后换色重新变浅。

## ⭐ 用 STAR 看懂

| | |
|---|---|
| **S — Situation** | 一本完本网文动辄几十万到几百万字，人物、地点、伏笔、境界和地图散落在几千章正文里。 |
| **T — Task** | 把整本书拆成可查询、可复核、可按阅读进度发布的小说设定地图集，而不是再做一个读完就忘的摘要页。 |
| **A — Action** | 用 1 个 Skill 的 6 条流程跑完「分批抽取 → 合并校验 → 疑点/地图/截断投影」，所有结论落到 `atlas/` 和原文坐标。 |
| **R — Result** | 读者能按进度逛人物、地点、关系、伏笔、境界和地图；研究者能拿同一份数据做问答、对比与二次导出。 |

---

## 🖼️ 效果

下面的截图不是概念图，是在《凡人修仙传》前 800 章上真实跑出来的。**在线 demo 就是这份档案**：

**[→ 打开在线档案](https://deerfect.me/chinese-novel-atlas/demo/)**（实体/地点/伏笔数量以首页实时统计为准）

总览页直接给出**证据覆盖率**：多少实体/关系/地点/伏笔带章节坐标、其中多少精确到段落（`chN:pM`），并随阅读进度实时重算。

| | |
|---|---|
| 原文 | 2443 章 · 720.9 万字 |
| 本次分析 | 前 800 章（占 33%） |
| 产出 | 一份 `atlas/` 档案：按域切片的实体、关系、地点、伏笔、境界与概念，数量以实际抽取为准 |
| 抽取方式 | 80 批 × 10 章，8 并发 → 合并校验 |

跑完得到三个结论：

**一、伏笔台账会区分「已回收」与「到第 800 章仍未回收」。** 具体条数以 demo 首页为准；判据不是「埋了多久」，而是**多久没被再提过**——第 7 章埋、第 196 章还在提的主线不该报警；第 20 章埋、第 73 章后再没出现的才该报。这一条否掉了两种常见做法，理由见[判定规则](skills/novel-atlas/references/schema.md#status-判定规则)。

**二、沉默最久的一条从第 7 章起就没再出现，跨 793 章。** 它是韩立修行的起点（一丝与正阳劲截然不同的凉气），此后再未被文本提及。工具标「超期」是对的——对读者来说，这个来历确实悬了 793 章。

**三、境界名成体系出现得晚，必须全局定义。** 这本书早期主要用功法层数标修为，标准境界名到第 127 章的体系总述才成序列出现；逐批抽取时各批各自编号，10 个批次里有 9 个的 `realms` 是空的，剩下那个把「筑基」排成了 `order: 1`。所以境界必须在抽取前全局扫描（`realms.py write` → 人工核对 → `merge.py` 注入），不能由批次各自建立。这正是 [境界全局定义](skills/novel-atlas/references/schema.md) 那条硬约束的来历。

| 人物图谱：362 个角色按关系聚簇，点节点看档案 | 设定百科：306 条设定速查 |
|---|---|
| ![人物图谱：按关系网络聚簇，点节点看档案](docs/screenshots/graph-fanren.png) | ![设定百科：人物、势力、地点、概念、境界速查](docs/screenshots/wiki-fanren.png) |

| 地点志：220 个地点按 L1–L4 组织层级树 | 势力版图：83 个势力的据点、同盟与敌对 |
|---|---|
| ![地点志：220 个地点按 L1–L4 组成层级树，右侧是首现章、归属与章节证据](docs/screenshots/geo-fanren.png) | ![势力版图：据点、首现、结局与关系边，未归属缺口单列](docs/screenshots/power-fanren.png) |

| 伏笔台账：超期 / 待回收 / 有回收章分开计数 | 境界轨迹：同境界浅到深，突破换色 |
|---|---|
| ![伏笔台账：342 条伏笔里 92 条超期，每条带埋设章、最后提及与原文摘录](docs/screenshots/foreshadow-fanren.png) | ![境界轨迹：同境界内由浅到深，突破换色](docs/screenshots/realm-colors-fanren.png) |

![《凡人修仙传》多层地图：底件 webp + 代码/SVG 变量层，势力范围可叠加](docs/screenshots/map-fanren.png)

手机端同一份档案，390px 下重排：KPI 改 2 列，入口改单列序号卡，地图工具栏换行。

| 手机端总览（390px） | 手机端地图（390px） |
|---|---|
| ![手机端总览：KPI 2 列，入口单列，阅读进度条两行](docs/screenshots/reader-home-mobile.png) | ![手机端地图：工具栏换行，画布单指拖拽平移](docs/screenshots/map-mobile.png) |

> **「未回收」不等于「作者忘了」。** 只分析了前 800 章，全书 2443 章，大量线索在第 800 章后才收。准确表述是「到第 800 章为止仍未回收」——这是读者视角的事实记录，不是对作品的判断。原文与分析档案不随仓库分发（`novals/`、`output/` 均已忽略）。

地图集与地图从 390px 起可用；桌面端最小字号 12px，地图桌面端右键拖拽平移、移动端单指拖拽平移，缩放百分比实时显示。

每个视图都有独立地址：`?view=graph`、`?view=map`、`?view=foreshadow`……刷新或分享都停在同一页；再带上 `?cutoff=349` 就能连同阅读进度一起分享。

---

## ⚙️ 一个 Skill · 六个流程

六个流程装一次就有：入口 `SKILL.md` 只做意图路由，按需读 `references/*.md`，不把六份流程一次塞进上下文。

| 流程 | 自然语言入口 | 职责 | 主要产物 |
|---|---|---|---|
| `analyze` | “分析《我的书》完本” | 分章、批次抽取、合并、校验、快照 | `atlas/`、`index.html` |
| `ask` | “韩立第几章筑基？” | 先查结构，再回原文；答案带坐标 | 带 `chN:pM` 的回答 |
| `compare` | “对比两本书的伏笔回收率” | 节奏、伏笔、战力、势力、疑点密度 | `metrics.md`、`diff.json`、`compare.html` |
| `export` | “导出《我的书》设定集” | 单文件 / 设定集 / 角色表 / 静态站 | `index.html`、MD/CSV |
| `map` | “给《我的书》做地图” | M0–M4 分级、JSON 编排、地图审计、渲染 | `map_layout`、PNG/SVG、地图页 |
| `audit` | “复核《我的书》的疑点” | 疑点列表、证据回看、标记已核实/误报；可选 `web-plan` / `web-report` 联网核对（只碰别名/归属/术语等非剧情字段） | `anomalies-verdicts.json`、`review/web-leads.md` |

把 `skills/novel-atlas/` 挂到 Agent 的 skill root（或让 Agent 直接读它的 `SKILL.md`）即可；不需要启动服务，也不调用外部模型 API。

---

## 🚀 安装

```bash
npx skills add cxknotjj/chinese-novel-atlas -y -g
```

`-g` 全局安装，所有目录可用；去掉 `-g` 只装到当前目录。更新时重跑同一条命令即可。

**skill 是自包含的**：`scripts/`、`template/`、`references/` 与地图素材都随它一起装进去（六个流程共用同一套脚本与模板），装完即可运行，**不需要 clone 仓库**。资源由 `scripts/sync_skills.py` 同步；素材路径与数量以 `atlas-kit/manifest.json` 为准。**改代码改仓库根的 `scripts/` 与 `template/`**，再跑 `python scripts/sync_skills.py`；直接改 Skill 安装目录里的脚本副本，下次同步会被根目录版本覆盖。

**参数只有一处真源**：每个脚本都有 `build_parser()`，`main()` 只是 `build_parser().parse_args()`。`scripts/na_schema.py`（导入名 `novel_atlas.schema`）把它反射成 JSON Schema——`all_tools()` 给出按动作拆开的 tool 定义（有子命令的 `audit` / `realms` / `mentions` / `place_levels` / `atlas_map` 会拆成多个）。所以加参数只改 argparse，CLI 与 schema 自动同步；`tests/test_parser_reflection.py` 用「子进程 `--help` 必须等于 `build_parser().format_help()`」守住这条。schema 本身可以直接拿去做 MCP tool 定义，但 MCP server 没有实现——`--json` 加上这套反射，前置条件已经齐了。

装完后在你正在用的 Agent（Claude Code / Codex / 任何能读 `SKILL.md` 的工具）里直接说：

> 拆《我的书》

六条流程会按需加载，不需要单独配模型或起服务。

### 装不上怎么办

`npx` 内部是 `git clone github.com`。如果卡在 `Cloning repository…`（国内网络常见），换这两条路：

**A. 作为 Claude Code 插件**

```bash
/plugin marketplace add cxknotjj/chinese-novel-atlas
/plugin install novel-atlas@novel-atlas-marketplace
```

插件市场名是 `novel-atlas-marketplace`；只写 `/plugin install novel-atlas` 在部分 Claude Code 版本里会找不到对应市场。

**B. 下载 ZIP 手动放**

1. 下载最新 Release 的 `novel-atlas-<版本>.zip`：<https://github.com/cxknotjj/chinese-novel-atlas/releases/latest>
2. 解压到 skill root，得到 `novel-atlas/` 目录：Claude Code 是 `~/.claude/skills/`，WorkBuddy 是 `~/.workbuddy/skills/`。如果用的是仓库的 `master.zip`，则把里面的 `skills/novel-atlas/` 拷进 skill root。
3. 重开会话，skill 列表里出现 `webnovel-world-atlas` 即成功。目录名是 `novel-atlas`（也是 `/plugin install` 的插件名），但 `SKILL.md` 的 `name` 用的是平台资产名 `webnovel-world-atlas`：资产名首次上传后固定、不可修改，改成目录名会导致上传被平台拒绝。

地图流程也随 skill 可用：平铺素材与 `atlas-kit/manifest.json` 都在包内，`atlas_map.py` 直接以 skill 目录为项目根。

---

## ⚡ 快速开始（命令行）

下面是从仓库根直接跑的用法（需先 clone）。这个 skill 自带同样的脚本，装好后不 clone 也能跑，把 `scripts/` 换成 `<SKILL_DIR>/scripts/` 即可。

### 1. 分析一本完本小说

输入支持 `.txt`（utf-8 / GBK / Big5 自动探测）、`.md`、`.epub`，直接给路径即可，不用预转换。

按 [`skills/novel-atlas/SKILL.md`](skills/novel-atlas/SKILL.md) 与 `references/analyze.md` 执行。CLI 负责切分、合并、校验和构建，逐批抽取由执行 Agent 完成：

```bash
# 样书/短篇每章不足 300 字时加 --min-chars 0（默认丢弃短章）
python scripts/chunk.py --book "output/我的书" --src "path/我的书.txt"
# 标注只在第一次传，会写进 output/我的书/meta.json，之后重跑不用再带
python scripts/merge.py --book "output/我的书" --genre 仙侠 --platform 起点
python scripts/mentions.py --book "output/我的书" apply
python scripts/validate.py --book "output/我的书"
python scripts/place_levels.py --book "output/我的书" check   # 地点 level/branch 不由 merge 生成
python scripts/build.py --book "output/我的书"
```

每批 10 章，抽取结果写成批次 JSON，原文不进入最终档案。长书（100 章以上）建议把批次分给多个子 Agent 并行抽取，父 Agent 只做分派、逐批验收和最终 merge——产物与串行一致，只是更快；约束见 SKILL.md 第 2 步。

**单页默认名字是 `index.html`。** 一本书只产一份单页档案，`build.py` / `atlas_map.py build` 默认都写 `index.html`；发布入口只认 `index.html`，确需另存副本时才显式传 `--name`，不要用它当第二份入口。

**没有样书**：安装包只带脚本与素材，不带示例小说；直接用自己的书跑上面的流程即可。行为变更见仓库根 [`CHANGELOG.md`](CHANGELOG.md)。

### 2. 问答与对比

```bash
python scripts/seek.py --book "output/我的书" --keyword "韩立第几章筑基" --context 2
python scripts/compare.py --book-a output/A --book-b output/B --out output/_compare
```

### 3. 疑点索引与复核

```bash
python scripts/anomalies.py --book "output/我的书"
python skills/novel-atlas/scripts/audit.py --book "output/我的书" stats
python skills/novel-atlas/scripts/audit.py --book "output/我的书" list --severity warning
```

`--cutoff N` 可只保留证据不晚于第 N 章的疑点；复核结果写入 `anomalies-verdicts.json`，不修改原索引。

### 4. 生成地图集

```bash
python scripts/build.py --book "output/我的书"                 # 单文件 index.html
python scripts/build.py --book "output/我的书" --delivery link  # 站点：index.html + data.js + assets/
```

- 默认单文件，数据与素材全内嵌，双击即开；顶部进度条按章截断。
- 只分析了前 N 章也能出页面；首页会标明「档案覆盖到第 N 章」。
- 疑点视图要数据时加 `--with-anomalies`（读同目录 `anomalies.json`）。
- 要真正只发布前 N 章，用 `project.py --cutoff N` 生成冻结副本，再对副本跑 `build.py`——页面进度条只是浏览器内投影，完整数据仍在文件里。

### 5. 地图

```bash
python skills/novel-atlas/scripts/atlas_map.py --project-root . levels --book "output/我的书"
python skills/novel-atlas/scripts/atlas_map.py --project-root . audit  --book "output/我的书"
```

地图是 `map` 流程的输出，不是产品入口：

1. **M0–M4 自动分级**：M0 地点索引；M1 拓扑/示意；M2 方向/距离证据 ≥3 条；M3 多层；M4 `time_slices` 时态切片。
2. **网页编排器**：示意 2D 里点「编排」，拖节点、给节点选层、挂/移除清单底件、导出 `map-layout.json`；M4 数据出现时间切片下拉；PNG/SVG 导出当前视图。
3. **读者版截断**：只画 `first_ch <= cutoff_ch` 的区域、节点、路线、stamp；未来层不画。
4. **示意 2D 可以随机摆放**：`map_layout` 只保证 `places.parent` 包含关系；原文没写方位时可随机/自动摆放并避开建筑。坐标仍不是经纬度或原文方位证据，只有 `spatial_relations` 的 direction/distance 才对回原文。
5. **缩放不裁装饰**：地图内容随缩放变化，纸底、题签和工具条保持屏幕尺寸；桌面右键拖拽、移动端单指拖拽平移，缩放百分比实时更新。
6. **主图看关系，局部图看层级**：主图只给 L3 根地标配楼（同一区域最多 `maxPerRegion` 张，默认 2），区域面围着地标成形、不铺满父级；其余地点用几何符号表示类型。点有下辖的 L3 根打开局部图抽屉，用像素场分地盘 + 符号展示它的直接子地点，嵌套层级继续下钻。要回到旧渲染写 `"stampPolicy": "all"`。

---

## 🗂️ 数据契约

`atlas/` 是唯一事实源（`manifest.json` + 按域切片），字段以 `scripts/validate.py` 与 `skills/novel-atlas/references/schema.md` 为准。投影时注入的派生字段：

| 字段 | 说明 |
|---|---|
| `anomalies` | 疑点数组；每条必须有 `id`、`evidence` |
| `_anomalyMeta` | 阈值、live 章、统计、规则错误 |
| `_mapLevels` | 地图 M0–M4 分级与每层方向约束数 |
| `_reader` | `cutoff_ch / analyzed_ch / chapter_max / total_chapters / analysis_complete / is_spoiler_safe` |

完整字段、`cutoff_ch` 投影规则、疑点对象、`map_layout` 与 `time_slices` 契约见 [`references/schema.md`](skills/novel-atlas/references/schema.md)。

**硬规则**：所有实体、地点、关系、伏笔、地图节点都要能回到 `chN:pM`；没有证据不进入结论。疑点只给证据和可能解释，不给“应该怎么改”。

---

## 🗺️ 地图集只是发布面

`build` 流程把同一份 `atlas/` 投影成小说设定地图集。它做三件事：

- **按章截断**：实体、地点、势力、关系、伏笔、地图层、疑点都受 `cutoff` 约束；
- **不剧透**：未来节点不显示，未来命中只提示“第 N 章后解锁”；
- **证据可回看**：疑点、伏笔、地点都带 `chN:pM`，点击可跳到章节。

页面入口：

```text
index.html           单文件地图集（固定名，不再产出 atlas.html）
anomalies.json       疑点索引
```

---

## 🧱 输出结构

```text
output/我的书/
  atlas/                  唯一事实源（manifest + 按域 JSON 切片）
    manifest.json         版本、条数、sha256
    entities.json ...     按域切片
  atlas-web/              link 发布形态（按域 JS，点击标签才加载）
  anomalies.json          疑点索引
  anomalies-verdicts.json 人工复核（可选，不修改 anomalies.json）
  index.html              地图集入口（固定名）
  project-50/             只看前 50 章的投影副本（project.py 按需生成）
    data.json             投影快照，供 build 使用
  versions/
    v1.json / latest.json 版本快照
```

## 🔁 版本与重跑

```bash
python scripts/snapshot.py --book "output/我的书" --label 500章
python scripts/snapshot.py --diff output/我的书/versions/v1.json output/我的书/versions/v2.json
```

快照记录 fingerprint、counts、实体/地点/伏笔/概念 `name → id` 映射；`diff` 输出新增、删除、ID 漂移。重跑/换版后同名对象换 ID 会被标出来。

---

## ✅ 测试与 CI

```bash
python -m unittest discover -s tests -v
```

覆盖 schema 校验、图片内联、模块拼装、导出、合并、章节投影、疑点规则、版本 diff、地图 M0–M4、地图拖拽/缩放百分比、伏笔状态筛选、境界配色，以及按域加载的域表与 atlas 迁移。CI 在 `.github/workflows/contract.yml` 跑样例校验、测试和构建。

准确率用 gold set 量，不靠手感：`eval/gold/` 放人工标注（章节标题、实体、地点、关系、伏笔、境界），`scripts/accuracy.py` 拿它给一次拆书打分——召回、精确（扣过并/欠并/标注错误）、首现章偏差、证据有效率。改 prompt 或改规则前后各跑一次，指标掉了就是回归。`tests/test_accuracy.py` 守的是指标口径，不是分数。每次重跑数据后跑 `python eval/score.py`：它把 gold 与 `output/` 自动配对，复用同一套口径，把完整报告写进 `eval/runs/<书名>-<章数>.json`、摘要写进 `eval/runs/latest.json`（带候选文件 sha256），重跑前后 `git diff` 就是指标变化。这套是**仓库侧**的开发工具，不随 skill 包分发（gold 带原文内容、只对一本书有效；脚本单独进包只会让人撞上「找不到 gold set」）。

---

## 不做什么

- 不写小说、不续写、不改文风。
- 不做作者工作台、连载提醒、改稿清单、编辑审稿流。
- 不做通用 RAG 聊天；先查结构，再回原文，答案必须带坐标。
- 不做精确 GIS；示意地图不承担经纬度、比例尺、真实海岸线。
- 不做 SaaS 书库；默认本地，稿件不上传、不训练。
- 不继续加 tabs；九个视图够多，下一步是收口成小说设定地图集。

---

## 目录

```text
skills/               novel-atlas 单 Skill（六条流程，自带 scripts/template/references）
scripts/              分析、合并、校验、导出、地图集、地图 CLI（源码）
scripts/sync_skills.py 把 CLI 同步进 novel-atlas；--check 供 CI 校验副本一致性
references/          仅存开发期调研；流程文档统一在 skills/novel-atlas/references/
atlas-kit/            通用底件与 L1–L4 素材库（平铺 resource_*.webp）
template/             地图集渲染模板
template/viewer.js    薄入口，只负责 IIFE 和模块占位
template/*.js        按职责平铺的渲染模块（地图/图谱/百科/搜索等）
atlas-kit/resource_*.webp 地图素材（平铺，清单见 atlas-kit/manifest.json）
demo/                 线上演示站（GitHub Pages 发布面）
eval/gold/            人工标注集与标注口径（accuracy.py 的对照答案）
docs/功能文档.md       产品定义与验收标准
docs/screenshots/     README 效果截图（含《凡人修仙传》真实运行）
output/fictional/     虚构样例（随仓库分发，CI 使用）
tests/                单元测试与契约回归
```

`output/` 除 `fictional/` 外的分析产物与 `atlas-kit/_source/` 的原始源图只在本机保留，已写入 `.gitignore`，不进仓库。

---

如果这套流程帮你把一本网文拆明白了，欢迎回到 [GitHub 仓库](https://github.com/cxknotjj/chinese-novel-atlas) 点一个 ⭐ Star。

