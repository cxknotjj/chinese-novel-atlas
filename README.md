# Novel Atlas

**把一本 200 万字的网文，做成能边看边查的世界百科——读到第 47 章，就只显示到第 47 章的设定，不剧透后面。**

[![GitHub stars](https://img.shields.io/github/stars/cxknotjj/chinese-novel-atlas?style=social)](https://github.com/cxknotjj/chinese-novel-atlas)
[![contract](https://github.com/cxknotjj/chinese-novel-atlas/actions/workflows/contract.yml/badge.svg)](https://github.com/cxknotjj/chinese-novel-atlas/actions/workflows/contract.yml)
[![version](https://img.shields.io/badge/version-4.67.0-A6314A)](CHANGELOG.md)
[![downloads](https://img.shields.io/github/downloads/cxknotjj/chinese-novel-atlas/total?color=8A7254)](https://github.com/cxknotjj/chinese-novel-atlas/releases)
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

---

## 🖼️ 效果

下面的截图不是概念图，是在《凡人修仙传》分析档案上真实跑出来的。**在线 demo 就是这份档案**：

**[→ 打开在线档案](https://deerfect.me/chinese-novel-atlas/demo/)**（实体/地点/伏笔数量以首页实时统计为准）

总览页直接给出**证据覆盖率**：多少实体/关系/地点/伏笔带章节坐标、其中多少精确到段落（`chN:pM`），并随阅读进度实时重算。

| | |
|---|---|
| 原文 | 2451 章 · 721 万字 |
| 本次分析 | 已分析 2443 / 2451 章（占 99.7%） |
| 产出 | 一份 `atlas/` 档案：按域切片的实体、关系、地点、伏笔、境界与概念，数量以实际抽取为准 |
| 抽取方式 | 默认每批最多 10 章（可设字数预算），分批抽取 → 合并校验 |

| 人物图谱：1078 个角色按关系聚簇，点节点看档案 | 设定百科：1038 条设定速查 |
|---|---|
| ![人物图谱：按关系网络聚簇，点节点看档案](docs/screenshots/graph-fanren.png) | ![设定百科：人物、势力、地点、概念、境界速查](docs/screenshots/wiki-fanren.png) |

| 地点志：720 个地点按 L1–L4 组织归属树 | 势力版图：205 个势力的据点、同盟与敌对 |
|---|---|
| ![地点志：720 个地点按 L1–L4 组成归属树，右侧是首现章、归属与章节证据](docs/screenshots/geo-fanren.png) | ![势力版图：据点、首现、结局与关系边，未归属缺口单列](docs/screenshots/power-fanren.png) |

| 伏笔台账：超期 / 待回收 / 有回收章分开计数 | 境界轨迹：同境界浅到深，突破换色 |
|---|---|
| ![伏笔台账：1471 条伏笔里 477 条超期，每条带埋设章、最后提及与原文摘录](docs/screenshots/foreshadow-fanren.png) | ![境界轨迹：同境界内由浅到深，突破换色](docs/screenshots/realm-colors-fanren.png) |

![《凡人修仙传》多层地图：底件 webp + 代码/SVG 变量层，势力范围可叠加](docs/screenshots/map-fanren.png)

手机端同一份档案，390px 下重排：KPI 改 2 列，入口改单列序号卡，地图工具栏换行。

| 手机端总览（390px） | 手机端地图（390px） |
|---|---|
| ![手机端总览：标题与阅读进度条、KPI 2 列、入口卡片](docs/screenshots/reader-home-mobile.png) | ![手机端地图：工具栏换行，画布单指拖拽平移](docs/screenshots/map-mobile.png) |

每个视图都有独立地址：`?view=graph`、`?view=map`、`?view=foreshadow`……刷新或分享都停在同一页；再带上 `?cutoff=349` 就能连同阅读进度一起分享。

### 页面功能速览

- **总览**：卷首水墨拼贴（只用 `atlas-kit` 已有通用素材）、证据覆盖率与疑点索引卡；世界入口右侧为淡墨色水印图标，悬停变朱砂；开启整页背景图时自动隐藏卷首水墨，避免叠图。
- **图谱**：按关系聚簇；选中 / 悬停朱砂光环，默认只标 TopN 高度数节点；图例默认收起，画布叠极淡纸纹。
- **百科**：顶部标签切换（角色 / 势力·器物·妖兽 / 境界体系 / 地点 / 设定，带条数）；卡片左侧类型线稿图标与首现章题签。
- **地点志**：L1–L4 归属树；详情按 level 与地名通名选通用插画，配朱砂地理类型印。
- **地图**：多层底件 + 双尺度（主图 L3 地标 / 局部图抽屉）、网页编排器、PNG / SVG 导出。
- **版图**：势力 × 据点表、据点分布微条；每行据点清单默认折叠为「＋ 据点 N 处」，点开才列地名与首现章；交界与共管 / 未归属 / 势力关系摘录默认折叠，分页条位于附注卡上方。
- **节奏**：单条平滑逐章张力折线 + 六类情绪色散点（爽用菱形）+ 逐章情绪带 + 钩子章刻度 + 悬停十字线与章节提示；横向按章宽排布，支持按住左右拖动查看全书，左侧 Y 轴刻度固定。
- **境界**：顶部导航「角色境界轨迹 / 战斗记录」；境界阶梯、角色轨迹甘特图与战斗记录分页。
- **伏笔**：章号轴（1 → 总章数）标出埋设、最近提及、回收位置与沉默区斜纹。
- **图鉴（可选，自定义抽取对象）**：拆书时可指定自己最在意的类别（如「蛊虫」「妖兽」「帝兵」），由 agent 补全抽取口径、示例、字段与枚举写入 `collections.json`（也可预写 `collections.request.json` 列出类别）；页面按类别分 tab，支持按声明字段筛选、按首现章或字段排序、分页，并随阅读进度截断。不声明则只有默认固定类型、不产出此视图。
- **自定义背景图**：构建时用 `--bg-image <图片>` 传入自定义图片，构建成功后写回 `meta.json` 的 `bg_image`，之后重建不必再传（`--bg-image ""` 清除，`--no-bg-image` 本次禁用）。
- **按进度生平与完整版人物介绍（可选、按目标角色）**：分析期产出 `character` 段落提及索引 `out/mentions-NN.json` 与三类域首现简介 `out/briefs-NN.json`（merge 汇总进 `entity_briefs` 首现检查点），主批次不写 `desc`；需要时按书根 `bio_targets.json` 目标角色运行 `brief.py`：`pack/apply` 只生成每 50 章的生平检查点（不再生成首现检查点），`profile-pack/profile-apply` 一次生成人物档案（完整版 `desc` 与可选一起写回的 50 章 `briefs` 检查点），覆盖 `entities[].desc`；实体 / 地点 / 概念「简介」在阅读进度下取最近一条生平概要，实体面板另有生平时间轴；未生成的书与角色保持原样（流程见 `references/brief.md`）。
- **通用**：顶部跨视图搜索（人物 / 别名 / 地点 / 概念 / 伏笔，命中未来内容只提示解锁章）；结论可回到 `chN[:pM]` 原文；`?view=` / `?cutoff=` 地址可分享；阅读进度 `cutoff` 。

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

**skill 是自包含的**：`scripts/`、`template/`、`references/` 与地图素材都随它一起装进去（六个流程共用同一套脚本与模板），装完即可运行，**不需要 clone 仓库**。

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

### 升级与清理旧安装

- **用同一条安装命令升级**：重跑 `npx skills add cxknotjj/chinese-novel-atlas -y -g` 即可覆盖更新。
- **只保留一份安装**：如果之前用 marketplace / 插件装过旧版（例如 `~/.workbuddy/skills/webnovel-world-atlas/`），又手动解压了新版 `novel-atlas/`，两个目录的触发词会重叠，可能调到旧脚本。升级前先删除旧目录或反安装旧插件，只留一份。
- **正式包看 Release**：仓库根可能残留本地打包用的 `novel-atlas.zip`，它不随仓库分发；手动安装请下载最新 Release 的 `novel-atlas-<版本>.zip`（目录层级是 `novel-atlas/`）。
- 不同版本文档（如旧 Release 正文）互相矛盾时，以当前 README 与 `VERSION` 为准；skill 目录名是 `novel-atlas`，`SKILL.md` 的 `name` 是平台资产名 `webnovel-world-atlas`，两者不同是正常的。

---

## 💬 反馈与交流

遇到问题、想提建议或交流拆书经验，欢迎加入 QQ 群：**812670518**。

---

## ⚡ 快速开始（命令行）

下面是从仓库根直接跑的用法（需先 clone）。这个 skill 自带同样的脚本，装好后不 clone 也能跑，把 `scripts/` 换成 `<SKILL_DIR>/scripts/` 即可。

### 1. 分析一本完本小说

输入支持 `.txt`（utf-8 / GBK / Big5 自动探测）、`.md`、`.epub`，直接给路径即可，不用预转换。

按 [`skills/novel-atlas/SKILL.md`](skills/novel-atlas/SKILL.md) 与 `references/analyze.md` 执行。CLI 负责切分、合并、校验和构建，逐批抽取由执行 Agent 完成：

```bash
# 样书/短篇每章不足 300 字时加 --min-chars 0（默认丢弃短章）
python scripts/chunk.py --book "output/我的书" --src "path/我的书.txt"
python scripts/realms.py --book "output/我的书" write   # 定境界体系，抽取之前跑
# 标注只在第一次传，会写进 output/我的书/meta.json，之后重跑不用再带
python scripts/merge.py --book "output/我的书" --genre 仙侠 --platform 起点
python scripts/mentions.py --book "output/我的书" apply
python scripts/places.py --book "output/我的书" write   # 地点 level/branch/type 不由 merge 生成
python scripts/validate.py --book "output/我的书"
python scripts/places.py --book "output/我的书" check   # 出图前的硬门槛
python scripts/build.py --book "output/我的书"
```

默认每批最多 10 章；长章书可在 `chunk.py` 加 `--batch-chars 30000` 按字数预算少装几章（批界只落在章节边界，默认不设预算，有批次超过 80,000 字会提醒）。抽取结果写成批次 JSON，原文不进入最终档案。拆书默认委派子 Agent 抽批：100 章以上把批次分给多个子 Agent 并行抽取，父 Agent 只做分派、逐批验收和最终 merge——产物与串行一致，只是更快；只有一个批次或没有子 Agent 能力时串行即可。规则见 `skills/novel-atlas/SKILL.md`「拆书走委派」，细节见 `references/analyze.md` 第 3 步。

**耗时实测**：

| 项目 | 实测数据 |
|---|---|
| 单批规模 | 默认最多 10 章（约 3 万字原文；长章书可加 `--batch-chars` 设字数预算） |
| 模型 / 思考强度 | DeepSeek-V4.1-Flash / max |
| 单批抽取耗时 | 5–8 分钟（4 批实测 299–488 秒，均值约 6 分钟） |
| 其余脚本开销 | 秒级 |

换模型或思考强度后耗时会明显变化。

**单页默认名字是 `index.html`。** 一本书只产一份单页档案，`build.py` 默认写 `index.html`；发布入口只认 `index.html`，确需另存副本时才显式传 `--name`，不要用它当第二份入口。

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
python scripts/build.py --book "output/我的书" --delivery link  # 站点：index.html + atlas-web/ + assets/
```

- 默认单文件，数据与素材全内嵌，双击即开；顶部进度条按章截断。
- 只分析了前 N 章也能出页面；首页会标明「档案覆盖到第 N 章」。
- 疑点视图要数据时加 `--with-anomalies`（读同目录 `anomalies.json`）。
- 可选整页淡水墨背景：构建时加 `--bg-image <图片路径>`（JPG / PNG / WebP / GIF / SVG，图由使用者自备，不随 skill 内置；single 形态内联为 data URI，assets / link 形态拷到 `assets/bg-<hash>.<ext>`），构建成功后写回书目录 `meta.json` 的 `bg_image`（书目录相对路径或绝对路径），之后重建默认沿用、不再漏传；`--bg-image ""` 清除配置、`--no-bg-image` 本次禁用，两者都没有时页面与包体积完全不变。启用后为固定层正片叠底、20% 不透明度、固定层靠右 46%（窄屏全宽），纵向取景 `center 4%`，并隐藏首页卷首水墨山形。
- 要真正只发布前 N 章，用 `project.py --cutoff N` 生成冻结副本，再对副本跑 `build.py`——页面进度条只是浏览器内投影，完整数据仍在文件里。

### 5. 地图

```bash
python skills/novel-atlas/scripts/atlas_map.py levels --book "output/我的书"
python skills/novel-atlas/scripts/atlas_map.py audit  --book "output/我的书"
```

地图是 `map` 流程的输出，不是产品入口：

1. **M0–M4 自动分级**：M0 地点索引；M1 拓扑/示意；M2 方向/距离证据 ≥3 条；M3 多层；M4 `time_slices` 时态切片。
2. **网页编排器**：示意 2D 里点「编排」，拖节点、给节点选层、挂/移除清单底件、导出 `map-layout.json`；M4 数据出现时间切片下拉；PNG/SVG 导出当前视图。
3. **读者版截断**：只画 `first_ch <= cutoff_ch` 的区域、节点、路线、stamp；未来层不画。
4. **示意 2D 可以随机摆放**：`map_layout` 只保证 `places.parent` 包含关系；原文没写方位时可随机/自动摆放并避开建筑。坐标仍不是经纬度或原文方位证据，只有 `spatial_relations` 的 direction/distance 才对回原文。
5. **缩放不裁装饰**：地图内容随缩放变化，纸底、题签和工具条保持屏幕尺寸；桌面右键拖拽、移动端单指拖拽平移，缩放百分比实时更新。
6. **主图看关系，局部图看下辖**：主图只给 L3 根地标配楼（同一区域最多 `maxPerRegion` 张，默认 2），区域面围着地标成形、不铺满父级；其余地点用几何符号表示类型。点有下辖的 L3 根打开局部图抽屉，用像素场分地盘 + 符号展示它的直接子地点，嵌套地点继续下钻。要回到旧渲染写 `"stampPolicy": "all"`。

---

## 🗂️ 数据契约

`atlas/` 是 merge 生成的最终产物（`manifest.json` + 按域切片），不要手改（下次 merge 会整体重建）；要改数据请改书目录的输入文件，见 `SKILL.md` 的「数据不对时改哪里」。字段以 `scripts/validate.py` 与 `skills/novel-atlas/references/schema.md` 为准。投影时注入的派生字段：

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
index.html           单文件地图集（固定名）
anomalies.json       疑点索引
```

---

## 🧱 输出结构

```text
output/我的书/
  atlas/                  merge 生成的最终产物（manifest + 按域 JSON 切片，不要手改）
    manifest.json         版本、条数、sha256
    entities.json ...     按域切片
  atlas-web/              link 发布形态（按域 JS，点击标签才加载）
  anomalies.json          疑点索引
  anomalies-verdicts.json 人工复核（可选，不修改 anomalies.json）
  index.html              地图集入口（固定名）
  project-50/             只看前 50 章的投影副本（project.py 按需生成）
    atlas/                投影后的分域切片，可直接 build / validate
  versions/
    v1.json / latest.json 版本快照
```

## 🔁 版本与重跑

```bash
python scripts/snapshot.py --book "output/我的书" save --label 500章
python scripts/snapshot.py diff output/我的书/versions/v1.json output/我的书/versions/v2.json
```

快照记录 fingerprint、counts、实体/地点/伏笔/概念 `name → id` 映射；`diff` 输出新增、删除、ID 漂移。重跑/换版后同名对象换 ID 会被标出来。

---

## ✅ 测试与 CI

```bash
python -m unittest discover -s tests -v
```

覆盖 schema 校验、图片内联、模块与多文件样式拼装、可选功能注入（图鉴 / 整页背景图）、导出、合并、章节投影、疑点规则、版本 diff、地图 M0–M4、地图拖拽/缩放百分比、伏笔状态筛选、境界配色与顶部导航、张力曲线滚动与交互，以及按域加载的域表与 atlas 迁移。CI 在 `.github/workflows/contract.yml` 跑样例校验、测试和构建。

准确率用 gold set 量，不靠手感：`eval/gold/` 放人工标注（章节标题、实体、地点、关系、伏笔、境界），`scripts/accuracy.py` 拿它给一次拆书打分——召回、精确（扣过并/欠并/标注错误）、首现章偏差、证据有效率。改 prompt 或改规则前后各跑一次，指标掉了就是回归。`tests/test_accuracy.py` 守的是指标口径，不是分数。每次重跑数据后跑 `python eval/score.py`：它把 gold 与 `output/` 自动配对，复用同一套口径，把完整报告写进 `eval/runs/<书名>-<章数>.json`、摘要写进 `eval/runs/latest.json`（带候选文件 sha256），重跑前后 `git diff` 就是指标变化。这套是**仓库侧**的开发工具，不随 skill 包分发（gold 带原文内容、只对一本书有效；脚本单独进包只会让人撞上「找不到 gold set」）。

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
template/*.css       按职责拆分的多文件样式（按文件名顺序拼接，前缀即优先级）
template/*.feature.* 可选功能模块（图鉴 collections、整页背景 bgimage 等），未启用时不进页面
atlas-kit/resource_*.webp 地图素材（平铺，清单见 atlas-kit/manifest.json）
demo/                 线上演示站（GitHub Pages 发布面）
eval/gold/            人工标注集与标注口径（accuracy.py 的对照答案）
docs/功能文档.md       产品定义与验收标准
docs/screenshots/     README 效果截图（含《凡人修仙传》真实运行）
output/fictional/     虚构样例（随仓库分发，CI 使用）
tests/                单元测试与契约回归
design/               内部方案：TEMPLATE.md 模板，design/<module>/ 下的方案文件
.agents/skills/grill/ 开发流程用的 grill 技能，只在本仓库生效
```

`output/` 除 `fictional/` 外的分析产物与 `atlas-kit/_source/` 的原始源图只在本机保留，已写入 `.gitignore`，不进仓库。

---

分章规则与解析流程借鉴开源阅读器 [legado](https://github.com/gedoor/legado) 的实现（`txtTocRule` 规则表与 `TextFile.kt` 的解析逻辑）。

如果这套流程帮你把一本网文拆明白了，欢迎点一个 ⭐ Star。

