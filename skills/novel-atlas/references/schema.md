# 数据契约

面向**中文长篇网络小说**设计。不追求兼容古典小说——目标单一，字段才能贴紧网文的真实结构。

- 校验入口：`scripts/validate.py`；字段以当前脚本与数据实例为准
- 当前 `schema_version` 固定为 **`2.0`**（`validate.py` 硬校验，不是文档版本号）
- 本文档只描述字段语义，不记录会漂移的资产数量
- 表格「必填」列的 `✓` 为必填，`—` 为可选

**章节索引**：顶层结构 → 读者向派生字段 → meta → volumes → realms（境界体系）→ entities（含 power_history）→ relations → chapters → foreshadows → knowledge → places → concepts → collections（图鉴）→ 校验规则。空间与地图（`spatial_relations` / `map_layout`）单独成文，见 `references/schema-spatial.md`。批次（merge 的输入）见文末「批次输入」。

**题材差异**：玄幻/仙侠的 `realms` 必填；都市/悬疑可为空数组。但 `chapters` 和 `foreshadows` 对所有网文类型都必填——**没有伏笔的长篇网文不存在**，只是埋得深浅不同。

**字段演进要点**：`events` 已由 `chapters` 替代；`volumes` / `realms` / `chapters` / `foreshadows` / `knowledge` 为当前顶层字段。

***

## 顶层结构

```jsonc
{
  "meta":        { /* 元信息 */ },
  "volumes":     [ /* 分卷 */ ],
  "realms":      [ /* 境界 / 修为等级链 */ ],
  "entities":    [ /* 人物 / 势力 / 器物 / 异兽 */ ],
  "relations":   [ /* 实体之间的关系 */ ],
  "chapters":    [ /* 逐章摘要，全量覆盖 */ ],
  "foreshadows": [ /* 伏笔台账 */ ],
  "knowledge":   [ /* 三界认知：谁知道什么 */ ],
  "places":      [ /* 地点，支持地理类型（level） */ ],
  "spatial_relations": [ /* 空间关系，可选；每条带原文证据 */ ],
  "map_layout":  { /* 2D 示意坐标，可选；人工/自动近似摆放，非经纬度、非证据 */ },
  "concepts":    [ /* 世界观 / 金手指 / 功法 / 品阶 */ ]
}
```

***

## 投影派生字段（可选）

`atlas/` 是 merge 生成的最终产物、不要手改（下次 merge 会整体重建）；下面四个字段由脚本在生成产物时注入，
**不是作者手写字段，也不进入** **`validate.py`** **的原始数据校验**。

| 字段             | 生成者                                    | 说明                                                                                             |
| -------------- | -------------------------------------- | ---------------------------------------------------------------------------------------------- |
| `anomalies`    | `na_anomaly_rules.build_anomalies`        | 疑点索引；对象结构见下方「疑点对象」                                                                           |
| `_anomalyMeta` | `anomalies.py` / `build.py --with-anomalies` | 疑点统计、阈值、live 章、规则错误等；短样本另有 `disabled_reason`                                                   |
| `_mapLevels`   | `na_map_levels.compute_map_levels`        | 地图 M0–M4 分级；按层给 `direction_constraints`                                                        |
| `_reader`      | `na_cutoff.reader_meta`                   | `cutoff_ch / analyzed_ch / chapter_max / total_chapters / analysis_complete / is_spoiler_safe` |

**按章截断**：`filter_data(data, cutoff, redact_text=True)` 返回 UI 投影，只保留
`first_ch <= cutoff` 的实体/地点/关系/概念/境界、`truth_ch/reader_known_ch <= cutoff`
的认知记录（没有真相章的不保留）、`plant_ch <= cutoff` 的伏笔（未来 `payoff_ch` 置 null）、
`first_ch <= cutoff` 的地图节点/区域/路线/stamp，以及证据章不晚于 cutoff 的疑点。

不带章号、却可能写着后文的几类内容同样按进度处理：

- 关系的 `evidence` 只留已读章；证据全在未来的关系整条不保留（与空间关系同一口径）。
  页面不渲染关系证据，所以页面仍显示这条关系——这是两端唯一有意不同的地方。
- 伏笔的 `note` 按契约放的是回收期的真相：读者进度还没到回收章、且没读到最新分析章时，
  投影去掉未回收伏笔的 `note`；页面虽不渲染它，但搜索与实体面板会拿它做关键词匹配。
- `political_regions` 按势力实体的 `first_ch` 裁，控制的地点只留已读到的。
- `attrs_by_ch` / `lore_by_ch` 只保留已读章的键。

文字同样按进度裁：`entities / places / concepts / realms` 上的
`attrs_by_ch`（章号 → 该章可知文本）优先于全书视角的 `attrs`，取 ≤cutoff 最大章快照。
实体 / 地点 / 概念的 `desc` 不走按章快照：有生平检查点（`entity_briefs`）的条目，设最后一个非首现单章窗口的生平检查点章号为 `chₙ`（无生平检查点时不放行完整版），
进度 `c < chₙ` 时简介取 ≤cutoff 的最后一条 `summary`（分析期首现检查点从首次登场起即非空；老数据缺首现检查点时为空串），
`c ≥ chₙ` 且存在 profile 完整版时显示完整版 `desc`，无 profile 则保持最后一条概要，均标 `_text_safety.desc = "safe"`；
没有检查点的条目沿用全书视角 `desc`。
`attrs` 被 safe 值整块替换时，两个**布局开关** `mainStamp` / `extent` 会从原始 `attrs` 回填保留
（页面读的就是这两个键，见 [schema-spatial.md](schema-spatial.md) 与 [map.md](map.md)）：它们决定主图是否强制显示、
区域面积怎么算，不属于剧透文本；其余键仍按 safe 值截断。以后新增同类布局键，要加进投影的
`LAYOUT_ATTR_KEYS` 白名单（`safeCopy` 就是按它回填的），否则会跟着 `attrs` 一起被替换掉。
老数据只有全书简介时保留原文并写 `_text_safety.desc = "unbounded"`，UI 必须标
「简介含全书信息」；`redact_text="strict"` 则直接隐藏这类文字，并去掉所有伏笔的 `note`。
所以 `desc` 写成「后被用作阵眼」这类回收期口吻、又没有生平检查点，读者从 `first_ch` 起就会读到
后面才发生的事——`validate.py` 对此报「剧透」警告，修法是补生平检查点（`brief.py`），或把真相写进 `lore_by_ch`（按章裁掉未来部分）。实体没有 `note` 字段，写进去不会渲染。
投影还会对可见地点做祖先闭包，补进来的节点带 `_structure_only=true` 且无文字，
保证 `parent` 不悬空、路径能落到 L1。

一次性产出独立副本：`python "<SKILL_DIR>/scripts/project.py" --book "output/{书名}" --cutoff 50`
（投影 + 祖先闭包 + 文本策略 + coverage 重算 + 自动 validate）。产物是 atlas 形态的书目录，
`build.py` / `validate.py` / `export.py` 可直接对它运行；`_reader` 不落盘，页面会按 `coverage.chapters_done` 自行重算。

这是**前端投影**，不替代服务端鉴权；真正不发布未来内容时应用 `project.py` 生成静态副本。

**疑点对象**（每条必须有 `id`；除 `rule_error` 这类规则自身报错外，至少一条 `evidence`）：

```jsonc
{
  "id": "an_fs_001",
  "kind": "foreshadow_unresolved",
  "kind_cn": "伏笔未回收",
  "severity": "info",          // high / warning / info
  "confidence": "high",        // high / medium / low
  "title": "抽髓丸：第 20 章埋下，第 73 章后未再提",
  "detail": "沉默 427 章，超过当前阈值 75 章",
  "chapter_range": [20, 73],
  "entities": ["f_chousuiwan"],
  "evidence": [
    {"coordinate": "ch20:p8", "quote": "……"},
    {"coordinate": "ch73", "quote": "第 73 章后未再出现"}
  ],
  "reader_note": "可能是作者有意留白；读者自行判断",
  "verified": false,
  "silent_chapters": 427
}
```

坐标口径：源数据有段落坐标时用 `chN[:pM]`；当前 `chapters` 只有摘要、没有段落表，
规则引擎会退化为 `chN` 章节级证据。**不允许伪造** **`pM`。** 无证据的条目不会进入索引，`rule_error`（规则自身报错）除外——它本来就没有原文证据。

**写法只有两种**：`chN` 或 `chN:pM`，不写 `chN:M`（缺 `p`）。`pM` 指该章第 M 个非空段落，空行不计；`chunk.py` 写章节文件时已剥掉标题行，因此 **p1 是正文第一个非空段落，标题行不参与计数**。口径与 `seek.py` 一致；书目录下有 `chapters/` 时，`validate.py` 会核对段落号是否越界，并把 `quote` 与该章原文逐字比对（去空白后包含即可），对不上给「证据」警告。用 `seek.py show --ch 1-10` 可以直接打印带段号的正文。

原文证据统一是对象 `{"coordinate": "chN[:pM]", "quote": "原文片段"}`：`quote` 逐字摘录同一段原文，≤120 字、不含换行。**`pM` 必须是这句话所在的那一段**：越界（该章没有第 M 段）或指到别的段都是错误，会挡住 `merge` 与出图；`quote` 在整章里都找不到是警告。关系（`relations[].evidence`）必填数组；伏笔的 `plant_evidence` / `payoff_evidence` 是单个对象或 `null`；空间关系仍用 `{ "ch": 12, "quote": "…" }`（见 `references/schema-spatial.md`）。没有 `chapters/` 原文时，段落与 `quote` 的核对自动跳过。

***

## meta

| 字段               | 类型     | 必填     | 说明                                      |
| ---------------- | ------ | ------ | --------------------------------------- |
| `schema_version` | string | ✓      | 固定 `2.0`；其它值直接校验失败                        |
| `title`          | string | ✓      | 书名                                      |
| `author`         | string | ✓      | 作者                                      |
| `genre`          | string | ✓      | 题材：`玄幻` `仙侠` `都市` `悬疑` `历史` `言情` `名著` … |
| `platform`       | string | — | 首发平台：`起点` `番茄` `晋江` `七猫` `其他`           |
| `status`         | enum   | — | `连载中` / `完结` / `太监`                     |
| `source_file`    | string | — | 源文件名（不含路径）                              |
| `chars`          | int    | ✓      | **已分析部分**正文字数（= 已切章节字数）                 |
| `chars_full`     | int    | — | 源文件全文去空白字数；找不到源文件时与 `chars` 相同          |
| `chapters`       | int    | ✓      | 总章数                                     |
| `analyzed_at`    | string | ✓      | 内容哈希（16 位 hex），同输入重复 merge 不变；不再是时间 |
| `model`          | string | ✓      | 抽取方式标记；当前由执行 agent 原生抽取，固定 `"manual"`   |
| `cost_cny`       | number | — | 兼容字段；当前固定 `0`，不参与分析                     |
| `elapsed_sec`    | int    | — | 耗时（秒）                                   |
| `coverage`       | object | ✓      | `{ chapters_done, chapters_skipped }`   |
| `blurb`          | string | — | 首页书籍简介；优先取 book 目录 `meta.json` 的 `blurb`，否则从 `front-matter.txt` 的「内容简介」提取，≤160 字 |
| `note`           | string | — | 备注                                      |

**网文特有**：`genre` 和 `platform` 不是装饰。番茄读者要"3 章 1 小爽"，起点可以"前 50 万字铺伏笔"——**节奏评分标准必须按平台区分**，这两个字段是判定基准。

***

## volumes

```json
[{ "id": "v1", "name": "青云宗", "ch_start": 1, "ch_end": 120, "summary": "主角入门至筑基" }]
```

网文以"卷"为结构单位，卷纲是作者的核心资产。没有 `volumes`，节奏分析只能按全书平均，看不出"某一卷开始水了"。

***

## realms（境界体系）· 网文核心

境界不是一个数组，而是**三个问题**：这本书有几套互不可比的体系（`families`）、
每套体系里谁比谁高（`realms[].rank`）、哪些东西看着像等级但根本不是修为（`excluded`）。

```json
{
  "id": "r_3f2a91",
  "family": "fam_01",
  "path": null,
  "name": "一阶",
  "rank": 1,
  "stages": ["初期", "中期", "后期"],
  "first_ch": 4,
  "desc": "",
  "aliases": [],
  "origin": "enum",
  "confidence": 0.9,
  "verified": false,
  "conflicts": [],
  "evidence": { "coordinate": "ch7:p9", "quote": "……" }
}
```

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `id` | string | ✓ | 不透明字符串，**任何代码不许解析它的结构**；改名请用 `aliases` |
| `family` | string | ✓ | 指向 `families[].id`；跨族不可比 |
| `path` | string \| null | — | 族内并行命名空间（多途径、多分支流派）；非 null 时 `(family, path, rank)` 唯一 |
| `name` | string | ✓ | 境界名 |
| `rank` | int | ✓ | **族内层次**。不要求连续：边给不出先后时就是并列 |
| `stages` | string\[] | ✓ | 小境界；每级自己定，**没有族级默认** |
| `first_ch` | int | — | 名字首次出现的章号 |
| `origin` | enum | ✓ | `enum` / `cardinal` / `suffix` / `manual` / `migrated`，说明这条是谁说的 |
| `confidence` | float | — | 按 `origin` 映射（0.3–1.0），**只用于排序注意力，不是准入门槛** |
| `verified` | bool | ✓ | 人核过为 `true`；`false` 即「机器猜的初稿」 |
| `conflicts` | object\[] | — | `{with, quote_a, quote_b, note}`；证据互相矛盾时记录，**不决议** |
| `evidence` | object | ✓ | `{coordinate, quote}`；`check` 会验证引文真的能在原文搜到 |
| `attrs_by_ch` | — | — | 读者向投影用的按章安全文本，与 v3 并存 |

### families（可比域）

```json
{ "id": "fam_01", "name": "甲体系", "power_kind": "realm",
  "first_ch": 7, "desc": "", "verified": true,
  "evidence": { "coordinate": "ch7:p9", "quote": "……" } }
```

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `id` | string | ✓ | `fam_` 前缀，一旦生成永不变 |
| `name` | string | ✓ | 体系名，取自定义句里动词前的主语。定义句里取不到主语时叫「默认」（第二个起叫「默认2」），没有定义句的族叫「体系N」 |
| `power_kind` | enum | ✓ | `realm` / `external` / `technique_tier` |
| `first_ch` | int | — | 该体系首次出现章；**展示顺序由它派生**，不另存 order |
| `verified` / `evidence` | | — | 同上 |

`power_kind` 决定这一族在页面上算什么：

- `realm`：修为阶梯，进主战力视图，参与 `battles.gap`；
- `external`：外功、护体功法这类**有层级但不与修为同源**的东西。它有自己完整的 rank，
  所以**建 family，不排除**——排除等于丢数据；
- `technique_tier`：功法层级，甘特图换色并标注。

### excluded（看着像等级、其实不是）

```json
{ "name": "渡劫失败", "kind": "event", "reason": "动作短语，非境界名",
  "origin": "suffix", "evidence": { "coordinate": "ch88:p3", "quote": "……" } }
```

`kind`：`noise`（误召回）/ `event`（事件）/ `item`（物品、丹药）/ `place`（地名、宗门）/
`technique`（功法层级）。

**分岔判据**：有等级序列 → 建 family（必要时 `power_kind=external`）；
没有等级序列 → 进 `excluded`。这条判据是判定时的第一道分岔。

### rank 为什么不连续

`rank` 只表达「谁比谁高」，不表达「隔几级」。书里只写了 A 低于 B、没写 A 与 C 的关系时，
A 和 C 就是并列的同一个 rank —— 编一个连续序号等于替作者决定设定。`check` 因此只校验
「边方向与 rank 单调一致」，不校验连续性。**展示序号**另有其人（见下）。

### 三个文件：机器 / 人工 / 权威

| 文件 | 谁写 | 能不能覆盖 | 作用 |
| --- | --- | --- | --- |
| `realms.scan.json` | `realms.py write` | 可整份重写 | 机器这一轮看到的结果；也是 diff 基线 |
| `realms.overrides.json` | agent / 人 | **不能** | 人工结论：接受、排除、改 rank、拆族、补 stages |
| `realms.json` | `realms.py synthesize` | 由合成结果覆盖 | 权威文件，下游只认它 |
| `realms.pending.json` | merge 写 `seen`，agent 写结论 | `seen` 每次重算，其余字段保留 | 抽取时遇到的体系外境界名；`status` 取 `pending`/`realm`/`alias`/`ignore` |

合成规则：`scan` 全量 − `overrides` 里 exclude 的 + overrides 新增的
+ overrides 覆盖同名字段（`family` / `path` / `rank` / `stages` / `desc` / `aliases` / `verified`）
+ overrides 的 `power_history`。匹配键是 **name（含 aliases）**，不是 id ——
所以重扫换 id、迁移换 id，都不会打掉人工补丁。

`overrides` 只写差异，不写全量：

```json
{
  "schema": "realms-overrides/1",
  "families": [{ "name": "乙体系", "power_kind": "external", "action": "add" }],
  "realms": [
    { "name": "一阶", "action": "accept" },
    { "name": "九阶", "action": "set_rank", "family": "甲体系", "rank": 9 },
    { "name": "结合体", "action": "exclude" }
  ],
  "excluded": [{ "name": "渡劫失败", "kind": "event", "reason": "动作短语" }],
  "power_history": {}
}
```

`action`：`accept` / `exclude` / `set_rank` / `set_stages` / `set_family` / `set_path` /
`add` / `set_desc` / `add_alias`。

### ⚠ 境界体系必须全局定义，禁止逐批各自建立

**逐批抽取会系统性毁掉境界数据。** 每批只看 10 章，看不到体系全貌；各批各自编号，
合并后必然错乱。实测某本书前 100 章，10 个批次里 9 个 `realms` 为空，剩下 1 个把
「筑基」排成了最低一级，且 105 个实体的 `power_history` 全空。

正确做法两步，**第一步要在分批抽取之前**：

| 步骤 | 工具 | 产出 |
| --- | --- | --- |
| 1. 全文扫描并分族定序 | `scripts/realms.py --book "<书目录>" write` | `realms.scan.json` + `realms.json`（可直接 merge） |
| 2. 人工确认（可选但推荐） | `realms.py review` → 改 `realms.overrides.json` → `realms.py synthesize` | 权威文件按人工结论更新 |

扫描早于抽取，是为了让每批的 `power_history.realm` 从一开始就用同一套 id。

### 初稿、待确认、订正

`write` 默认就写权威文件，不设「审核通过才落盘」的闸门：分批抽取必须立刻有 id 表可用，
否则退回各批自创 id 的老坑。质量靠三件事控制，而不是靠拦住不写：

- **可核实**：每条都带坐标 + 引文，`check` 验证引文真的在原文里；编不出来。
- **可排序**：`confidence` 升序就是「先看哪条」；`review` 直接给待确认清单。
- **可增量**：订正只写 `overrides`，不用重扫 800 章；重扫也不会冲掉订正。

`verified=false` 的条目在页面上以虚线、半透明显示，并标注来源（`enum` / `suffix` …），
入口处显示「N 条待确认」——错误必须出现在用户会看的界面上，否则「等人指出」是空话。

### 校验

```bash
python "<SKILL_DIR>/scripts/realms.py" --book "output/<书名>" check realms.json
```

`check` 分三级：`error` 只留会让下游崩的（结构悬空、坐标格式错、引文查不到、章号未递增），
其余一律 `warning`，**不阻塞 build**。「某词算不算境界」不该由脚本拦，该由页面呈现、
人一句话推翻。

### 战斗力差 `battles.gap`

`gap` 只在**同一 `family` 且 `power_kind == realm`** 时填 `rank[a] - rank[b]`，
跨族或跨类别填 `null` 并注明「不可比」。旧口径是「order 差」，v3 起不再有全局 order。

***

## entities

**id 怎么来**：新实体在批次里**可以不写 id**，merge 会按 `正名 + type` 派生
（`e_` + 8 位 hex，同一实体每次合并都是同一个 id）。手写的可读 id 一律保留。
只有「同名但确实是两个人」才需要人工区分（`e_bai_furen_a` / `e_bai_furen_b`）。
**禁止 `e_new_001`、`e_001` 这类占位 id**——多个实体会共用它，merge 无从判断
指谁，`lint_batch` 直接报错（真实事故：14 个实体共用 `e_new_001`，跨批检查拒绝合并）。

id 是**不透明句柄**：手写可读 id 改名不改（用 `aliases`），也从 id 反推名字之外的含义。
合并时主记录的选取靠「非泛称正名优先 > 提及频次 > 首现章 > 批次序」（簇内正名全是泛称
或全非泛称时第一键打平，退化为后三键），与 id 字面无关。

**同名同类型不再自动合并**：正名不是身份证据。泛称正名（`is_generic_alias`：长老/弟子/
外貌/姓氏+称谓等）跨批再现时，同一实体必须沿用目录 id 或写 `same_as`，不同实体必须手写
可区分 id，否则 `lint_batch` 报 `generic_name_id_required`；目录里同名同类型多条实体时
实体行末补 `所属·首现章`（如 `甲长老｜character｜…｜e_x｜甲宗·ch10`）供区分。

**同身份与派生 id 重派**：早批用占位称呼当正名、`id` 留空派生出的 hex 派生 id，后批
知道真名后有两种写法都算同一实体——沿用该旧 id，或 `name` 写真名、`id` 留空、`same_as`
写旧实体 id（同有效 id / `same_as` 都并簇，受 `split` 与同批共现约束；同批两条记录争
同一旧实体、显式 id 与 `same_as` 指向不同对象都报 error）。**泛称正名两边都留空 id 时**，
按名字派生的同一个 hex id 只是撞车、不算身份证据：同 id 组内全是泛称且全无显式 id 时不并簇
（`merge-log.json` 的 `same_id_conflicts` 记 `reason: derived_collision`）；只要任一边显式写了
id（含沿用旧 id）仍并簇。非泛称正名的同名留空派生兜底保留。输出时 8 位 hex 派生 id 若
`!= entity_id(最终正名, type)` 一律按最终正名重派，旧 id 保留在 `id_map`（`merge-log.json`
的 `id_realign` 记录明细）；手写可读 id 永不重派。

**为什么是 hash 而不是名字**：id 要满足 `^[a-z0-9_]+$`（`lint_batch` 直接校验），
还要出现在 `merge_overrides.json` 的 merge/split 白名单和关系端点里当 join 键；
中文名不能当键，拼音又会因多音字和拼写不统一让同一实体在不同批次拿到不同 id。
hash 让「正名 + type」必然映射到同一个 id，不需要任何人记或约定。

**引用可以写正名**：`relations[].s` / `.t`、`chapters[].new_entities`、
`chapters[].battles[].a` / `.b` 既能写实体 id，也能写**正名**——留空 id 的新实体
只有名字可写，merge 会按「正名 → 最终 id」解析后落盘。两点边界：

- **别名不参与解析**。写别名会报「不在本批实体中」：别名不是身份键，认了会把引用
  静默挂到别的实体上。改用正名或 id。
- **同批同名不同类型**时正名指不清，`lint_batch` 报 `entity_name_ambiguous`；
  把正名写全，确属两个不同实体就按上面「手写可区分 id」处理。

`merge_overrides.json` 除 `merge` / `split` / `canonical` 外还支持可选键 `important`（`string[]`，最终实体 id 数组）：
重要度补标白名单。`merge` 时与批次记录已有的 `important: true` 取并集（只把命中最终 id 的输出实体标为 `true`，
不输出 `false`）；非字符串数组时报错退出且不写产物。若 `important` 内 id 不在本次 merge 最终实体中，
`merge-log.json` 的 `summary.important_override_missing` 记缺失数、顶层 `important_override_missing` 记缺失 id 列表
（未配置非空 `important` 时不写这两个键）；可用 `brief.py targets --approve` 原子写入该键（见 `references/brief.md` §2）。

```json
{
  "id": "e_linyun",
  "name": "林云",
  "type": "character",
  "group": "青云宗",
  "parent": "e_qingyunzong",
  "aliases": ["云哥", "林师弟"],
  "desc": "……",
  "first_ch": 1,
  "last_ch": null,
  "attrs": { "性格": "谨慎", "金手指": "签到系统" },
  "power_history": [
    { "ch": 1,   "realm": "r_qi",    "stage": "三层", "note": "开局" },
    { "ch": 45,  "realm": "r_zhuji", "stage": "初期", "note": "服筑基丹" }
  ],
  "ranks": ["外门弟子", "内门弟子", "真传弟子"]
}
```

| 字段                           | 类型              | 必填     | 说明                                        |
| ---------------------------- | --------------- | ------ | ----------------------------------------- |
| `id`                         | string          | ✓      | `e_` 前缀，小写+下划线                            |
| `name`                       | string          | ✓      | 正名                                        |
| `type`                       | enum            | ✓      | `character` / `org` / `item` / `creature` |
| `important`                  | bool            | — | 是否重要（四类 `entities` 均可标）：`true` = 主角 / 核心配角 / 关键势力、器物或异兽；缺省等价 `false`；分析期抽取 agent 判定，merge 任一为真即真，只在为真时保留该字段；页面重要牌匾（`has_bio`）由该字段驱动，按实体类型显示「重要人物 / 重要势力 / 重要器物 / 重要妖兽」 |
| `group`                      | string          | ✓      | 阵营，决定节点颜色，建议 ≤ 10 种                       |
| `parent`                     | string          | — | **上级势力**（宗门下的分宗、分宗下的堂口），构成势力树             |
| `aliases`                    | string\[]       | ✓      | 别名（称号、外号、尊称），可为空                          |
| `desc`                       | string          | —      | 完整版简介（≤150 字），由后置可选 `brief.py profile-apply` 生成（character，身份 + 代表事迹 + 末句评价，评价须依据角色实际行为与阵营定性）；分析期批次不写 `desc`，首现简介由 `out/briefs-NN.json` 写入生平并在投影时替代简介 |
| `first_ch`                   | int             | ✓      | 名字/别名首次出现章，不是获得当前身份的章                     |
| `last_ch`                    | int \| null     | — | 最后出现章；`null` 表示仍未退场                       |
| `attrs`                      | object          | — | 全书视角自由键值                                  |
| `attrs_by_ch`                | object          | — | 章号 → 该章可知文本（按 cutoff 取最大章） |
| `lore` / `lore_by_ch`        | object          | — | 全书视角补充设定；投影按章裁掉未来部分                       |
| `power_history`              | array           | — | **战力时间线**，见下                              |
| `ranks`                      | string\[]       | — | 仅 `org`：内部等级（宗主/长老/弟子），由低到高               |

> `aliases` 只装**专称**：本名、道号、外号、只属于这个人的尊称（如「清虚公子」）。身份、职务、外貌、类别泛称（道友、前辈、大人、少主、公子、大长老、族长、师兄、金兄、白师妹、欧阳道友、二哥、七叔、老者、老怪物、巨汉、白衣少女、冷艳女子、宫装女子、文姓青年、李氏、宫主、童子、雷珠、巨蟒、地灵等）不指向具体的人，不要写进别名——会污染 `aliases` 展示与提及频次统计。`merge.py` 跳过泛称、不拿它并簇；`lint_batch.py` 报 `entity_alias_generic` 警告（是泛称就删，确为原文专称可保留）。同一批次里同时出场的两个 id 也不会因共用别名并簇。

### power\_history（战力时间线）

```json
[{ "ch": 1, "realm": "r_qi", "stage": "三层", "note": "开局" }]
```

| 字段      | 说明                            |
| ------- | ----------------------------- |
| `ch`    | 达到该境界的章号，**不能回退**；同章允许多条（换境界或换小阶段各算一条） |
| `realm` | 对应 `realms[].id`；抽取批次里体系外的境界可写原文名字，merge 收进 `realms.pending.json` 并扣下不进 atlas |
| `stage` | 小阶段名，须在对应 `realms[].stages` 内 |
| `note`  | 突破契机（"服筑基丹"）                  |

去重键是 `(ch, realm, stage)`：同章同境界同小阶段才算重复；小阶段不同是两条事实。人工时间线与批次条目同键时人工优先。

**这个字段能回答三个问题**：

1. 平均多少章升一级（节奏指标）
2. 第 N 章时某人是什么境界（战力对比）
3. 两章之间是否出现**境界倒退**（吃设定）

**名著不用这个字段**——网文的战力体系是核心设定，没它就没有"越级战胜"这种爽点结构。

***

## relations

**8 类封闭枚举**，不随版本变动。

```json
{ "s": "e_linyun", "t": "e_suqing", "type": "mentorship",
  "label": "师徒", "weight": 0.9, "first_ch": 5, "confidence": "high",
  "evidence": [{ "coordinate": "ch05:p12", "quote": "李长老抬手，将他扶了起来" }] }
```

`confidence`（可选，`high` / `medium` / `low`，缺省按 `medium`）**不参与任何校验判定**，
只决定这条断言是否进人工复核队列：证据是间接推断（从称呼、站位猜关系）、或原文只有一句
就下结论的，标 `low`。合并时同一关系取**最差**一档，避免低置信记录被高置信那条吃掉；
不写则不出现在 `atlas/relations.json` 里，`failures.py stats` 会把它算作「未标注」。

**关系是无向边。** `s` / `t` 只表示两端是谁，不表示方向：度数两端各 +1、连线不画箭头、
势力版图按无序对归并，都不区分谁是 `s`。合并时按「无序实体对 + `type`」去重——反着写
（`A→B` 与 `B→A`）是同一条关系，不该出现两条；后续批次补的新证据并进 `evidence`，
不会另起一条。取值口径：`weight` 取最大、`confidence` 取最差、`first_ch` 取最小、
`evidence` 取并集。同一对实体可以有多条**不同类型**的关系（同门兼敌对），它们不会合并。

`evidence` 必填且不能是空数组（可多条），元素是 `{coordinate, quote}`：坐标只能写 `chN` 或 `chN:pM`，`quote` 逐字摘录该段原文（≤120 字、不含换行）。`validate.py` 会拒绝纯坐标字符串与多余字段，并在有原文时核对段落号与原文命中。

| type         | 中文 | 判定              |
| ------------ | -- | --------------- |
| `kinship`    | 血亲 | 血缘、宗族           |
| `marriage`   | 婚姻 | 夫妻、道侣、婚约        |
| `romance`    | 情感 | 爱慕、暧昧（不含已成婚/道侣） |
| `service`    | 从属 | 主仆、上下级、门客       |
| `mentorship` | 师承 | 授业、传功           |
| `alliance`   | 同盟 | 结盟、合作、恩义        |
| `conflict`   | 敌对 | 仇怨、对抗、追杀        |
| `social`     | 交游 | 同门、道友、泛交        |

**多关系叠加**：同一对实体可以同时有多种关系（同门兼敌对），每条都保留、人物面板逐条列出；
图谱把它们按各自 `type` 的样式叠画在同一对节点之间，`weight` 只影响标签优先级与节点间的
引力距离，不改线宽。同一对 + 同一 `type` 反着写的两条会在合并时并成一条（见上）。

**不要往这里塞伏笔或战斗记录**——那会污染这个封闭枚举，跨书对比直接失效。伏笔走 `foreshadows`，战斗见 `chapters[].battles`。

***

## chapters（逐章摘要）· 全量覆盖

```json
{
  "ch": 1,
  "title": "穿越成废物",
  "words": 3200,
  "volume": "v1",
  "summary": "林云穿越到青云宗杂役身上，激活签到系统……",
  "hook": "系统提示：七日內未签到，宿主将彻底死亡",
  "hook_type": "危机",
  "hook_evidence": {"coordinate": "ch1:p12", "quote": "系统提示：七日內未签到，宿主将彻底死亡"},
  "emotion": "压抑",
  "tension": 0.6,
  "new_entities": ["e_linyun", "e_xitong"],
  "new_foreshadows": ["f_yupei"],
  "battles": []
}
```

| 字段                | 类型        | 必填     | 说明                           |
| ----------------- | --------- | ------ | ---------------------------- |
| `ch`              | int       | ✓      | 章号                           |
| `title`           | string    | ✓      | 章节标题（已清洗）                    |
| `words`           | int       | ✓      | 本章字数                         |
| `volume`          | string    | — | 所属卷 id                       |
| `summary`         | string    | ✓      | 摘要，**≤ 80 字**                |
| `hook`            | string    | — | 章末钩子，**≤ 30 字**；不算钩子时与 `hook_type` 一起省略 |
| `hook_type`       | enum      | — | `悬念` `反转` `冲突` `危机` `爽点` `无`（不算钩子时省略；merge 落档归一为 `无`） |
| `hook_evidence`   | object    | — | `{coordinate, quote}`：钩子所在段的原文证据，merge 按批次 `hook_p` 从 `chapters/` 回填，`quote` ≤120 字；旧书无此字段 |
| `emotion`         | enum      | — | `爽` `压抑` `紧张` `温情` `悲` `平`   |
| `tension`         | number    | ✓      | 0–1 情节强度；锚点见 `scripts/batch_template.md`「逐章张力与钩子」 |
| `new_entities`    | string\[] | — | 本章首次登场的实体                    |
| `new_foreshadows` | string\[] | — | 本章埋下的新伏笔（只写本批显式写了 id 的；id 留空派生的不写这里） |
| `battles`         | array     | — | 战斗记录，见下                      |

### battles（战斗记录）

```json
[{ "a": "e_linyun", "b": "e_wanghu", "result": "win",
   "gap": 2, "note": "越两个小境界取胜" }]
```

`a` / `b` 必须是 `entities` 里已有的 id，不能是同一个人；旧字段 `s` / `t` 已废弃，校验器会直接拒绝。`gap` = 双方境界的 `rank` 差（正数表示 a 更强）；**只在同一 `family` 且 `power_kind=realm` 时填数值，跨族填 `null`**。**这是检测"战力崩坏"的原始数据**：主角越 5 个境界打赢，要么是爽点设计，要么是崩了，需要作者自己判断。

### 派生指标（不存储，由 viewer / compare 现算）

| 指标    | 计算方式                   | 平台基准              |
| ----- | ---------------------- | ----------------- |
| 章末钩子率 | `hook` 非空且 `hook_type` 为五类非「无」枚举（悬念/反转/冲突/危机/爽点）的章数 / 总章数；「无」/缺失/非法不计 | 番茄 ≥ 80%，起点 ≥ 60% |
| 爽点间隔  | 相邻 `emotion=爽` 章号差的中位数 | 番茄 3 章，起点 10 章    |
| 平均章字数 | `words` 均值             | 番茄 4000，起点 6000   |
| 情绪曲线  | 按章号绘制 `emotion` 序列     | —                 |

**这些是产品卖点，不是学术指标。** README 里要直接展示"你的钩子率 62%，番茄基准 80%"。

**非全量分析**：`coverage.chapters_done` 记录**已分析的章数**，`chapters` 数组可以只存关键章。两者不一致时（`len(chapters) < chapters_done`），节奏指标必须标注"不完整"，也不能拿去跨书对比。

***

## foreshadows（伏笔台账）· 网文最痛的痛点

```json
{
  "id": "f_yupei",
  "content": "集市救下的乞丐塞给他一枚刻着云纹的玉佩",
  "plant_ch": 12,
  "plant_evidence": { "coordinate": "ch12:p8", "quote": "乞丐把一枚云纹玉佩塞进他手里" },
  "payoff_ch": 87,
  "payoff_evidence": { "coordinate": "ch87:p3", "quote": "苏清失声道：这是掌门信物" },
  "status": "paid",
  "thread": "身世之谜",
  "importance": 0.85,
  "note": "玉佩是青云宗掌门信物"
}
```

| 字段                | 类型          | 必填     | 说明                                                     |
| ----------------- | ----------- | ------ | ------------------------------------------------------ |
| `id`              | string      | —      | 可留空：merge 按 content 确定性派生（`f_` + `sha1(norm(content))[:8]`）；手写可读 slug 或沿用目录 id 则保留 |
| `content`         | string      | ✓      | 埋了什么，**≤ 50 字**；只写 `plant_ch` 当时读者看得到的东西，回收期的真相放进 `note` |
| `plant_ch`        | int         | ✓      | 埋设章                                                    |
| `plant_evidence`  | object \| null | — | `{coordinate, quote}`；埋设段原文，坐标形如 `ch12:p8`   |
| `payoff_ch`       | int \| null | — | 回收章；未回收为 `null`                                        |
| `payoff_evidence` | object \| null | — | `{coordinate, quote}`；回收段原文，未回收为 `null`            |
| `last_mention_ch` | int \| null | — | 最后一次被提及的章，由 `scripts/mentions.py` 生成                   |
| `keywords`        | string\[]   | — | 指纹词，由 `scripts/mentions.py` 按正文重算并覆盖；手填只作参考 |
| `evergreen`       | bool        | — | 常驻设定：不进 overdue 统计，页面单列「常驻设定」                          |
| `status`          | enum        | ✓ | `planted` / `paid` / `overdue` / `dropped`。**派生字段**，但必须写成快照：缺失或与派生规则不符时校验直接报错，规则见下 |
| `thread`          | string      | — | 所属线索，便于分组查看                                            |
| `importance`      | number      | ✓      | 0–1，影响告警优先级                                            |
| `confidence`      | enum        | — | `high` / `medium` / `low`，缺省按 `medium`；只用于分流人工复核，不参与门禁 |
| `note`            | string      | — | 补充说明                                                   |

**入账口径**：只收显式伏笔——埋设时是具体线索 / 物件 / 预言 / 约定 / 身份疑点，有 `plant_evidence` 原文证据，且后文预期解释或回扣；单章威胁、目标、计划、「似有所图」等普通未决状态不进台账（留在 `chapters.hook` / `summary`）。这是模板口径，存量书不回填。

**人工回收注记**：确认漏回收时不要改 `atlas/` 或源批次，写书目录 `foreshadow_overrides.json`（数组，每条 `{"id", "payoff_ch", "payoff_p", "note"?}`，`payoff_p` 为回收章内第几个非空正文行），重跑 `merge.py` 由脚本按 `chapters/` 原文回填 `payoff_evidence` 并把该条派生为 `paid`；每次 `merge` 还会写复核清单 `foreshadow-review.json`（全部 `overdue` 条目，带线索信号），详见 `analyze.md` 第 4 步。

**别把回收期写进 `content` / `desc` / 首现简介**：page 只按 `plant_ch` / `first_ch` 截断整条记录，
**不会改写文本**。所以 `content` 写成「后来做了阵眼」「最终揭开是…」这类回收期口吻，
读者在埋设章就会看到结局；`desc` 与首现检查点 `summary` 同理，写成全书视角且没有首现检查点时，
读者从 `first_ch` 起就会读到后面才发生的事。回收期的真相放 `note`（只参与关键词匹配、不渲染），
首现简介在分析期写进 `out/briefs-NN.json`。`validate.py` 与 `lint_batch.py` 对「后来 / 后被 / 最终 / 结局 / 其实是 / 真相是」
这类措辞报「剧透」警告/错误（有生平检查点的条目按概要显示，不读全书 `desc`）。

### status 判定规则

**`status`** **是派生字段，不是源头数据。** 存储时写入的是快照，校验器会用下面的规则重算并比对，不一致直接报错。

| status    | 条件                                      |
| --------- | --------------------------------------- |
| `paid`    | `payoff_ch` 非空，且与 `plant_ch` 不同         |
| `dropped` | 作者明确放弃（**唯一需要人工标注的状态**）                 |
| `overdue` | `payoff_ch` 为空 **且** `当前章 - 最后提及章 > 阈值` |
| `planted` | 其余情况                                    |

**只有明确的回收章才算** **`paid`。** 仅 `last_mention_ch` 更新、没有 `payoff_ch` 的，仍按沉默时长归入 `overdue` 或 `planted`；viewer 会把这类记作「最后提及 · 仅提及」，不会显示成已回收。

**判超期看「沉默时长」，不看「埋了多久」。** 这是伏笔判定的关键修正：

```
span   = 当前章 - plant_ch        埋了多久
silent = 当前章 - last_mention_ch  多久没管它   ← 判定用这个
```

第 7 章埋、第 196 章还在提的主线伏笔（如《凡人修仙传》的神秘小瓶），跨度 190 章但不是遗忘；而第 20 章埋、第 73 章后再没提的支线（抽髓丸），沉默 127 章才是真问题。只按 span 判会把很多仍在推进的主线误判成超期；用 silent 后剩下的才是真该补的。

`last_mention_ch` 由 `scripts/mentions.py` 生成：从伏笔描述里提取实体名作关键词，按稀有度筛掉"韩立"这类满篇都有的名字，再回全文定位每次提及的章号。

**阈值 = max(50, 已分析章数 × 0.15)**。全书分析时「已分析章数」就是总章数：1000 章的书阈值 150 章；120 回的名著阈值 50 回。只拆前 200 章时按 200 算，否则用总章数的 15% 会让所有坑永远不超期。

**这个阈值必须动态**。固定值对短书太松、对长书太紧，告警就没人看了。

**Python 侧必须统一调用** `scripts/na_foreshadow_rules.py` 的阈值和状态派生；`template/viewer.js` 是浏览器运行时，必须同步同一套公式。曾经因为 view 用全书章数、脚本用已分析章数，界面显示 0 条超期而导出文件写 37 条，同一个数据两套结论。

**为什么派生**：如果 `status` 是手写死的，作者每更新一章都要回头改一遍所有伏笔状态，必然漏。派生规则保证"当前章一推进，超期告警自动更新"。

### 这一张表是产品的核心卖点

作者打开报告，第一眼要看到的是"**你有 7 个伏笔超过阈值还没回收**"，而不是一张人物关系图。

图谱是给读者看的，伏笔台账是给作者看的。后者才是付费点。

***

## knowledge（三界认知隔离）

```json
{
  "id": "k_zhuansheng",
  "fact": "林云是穿越者，前世是程序员",
  "truth_ch": 1,
  "reader_known_ch": 1,
  "known_by": [
    { "entity": "e_linyun", "ch": 1 },
    { "entity": "e_suqing", "ch": 156 }
  ]
}
```

| 字段                | 说明             |
| ----------------- | -------------- |
| `truth_ch`        | 客观真相确立的章（作者视角） |
| `reader_known_ch` | 读者何时知道         |
| `known_by`        | 哪些角色在何时知道      |

**用途：检测"配角开天眼"。** 如果某角色在 `ch 30` 说出了 `truth_ch: 1` 但 `known_by` 记录他 `ch 50` 才知道的事，就是剧透穿帮。

这是 P1 功能，但**字段要先定**——后加会要求全量重跑。

***

## places

```json
{ "id": "p_qingniuzhen", "name": "青牛镇", "parent": "p_jingzhou",
  "level": 3, "branch": "continent", "type": "town",
  "desc": "……", "first_ch": 2, "attrs": { "所属": "七玄门" } }
```

网文常见多级包含：`大陆 → 区域/州/国 → 城池/山脉/坊市 → 宗门/家族/洞府`。`parent` 链任意深，但**不能成环**。

`places` 只有 `parent` 包含关系，**没有坐标、方位、距离字段**。示意 2D 的布局坐标可以按包含关系随机/自动摆放，只用于叙事导航，不写回 `atlas/places.json`，也不写进地点数据。

### 地理类型 L1–L4

`level` 表示**地理类型**，不是 `parent` 深度；`branch` 表示一级分支。完整口径见 `references/place-taxonomy.md`。

| 字段                           | 类型              | 说明                                                        |
| ---------------------------- | --------------- | --------------------------------------------------------- |
| `level`                      | int 1–4         | L1 大陆/海洋/界面；L2 区域/州/国/内海；L3 城池/山脉/坊市/群岛；L4 宗门/家族/洞府/岛屿/秘境 |
| `branch`                     | enum            | `continent` / `ocean` / `realm`；子地点继承 L1                  |
| `type`                       | enum            | 可选。`city` / `town` / `village` / `market` / `sect` / `cave` / `pass` / `island` / `mountain` / `water`；地图自动配图按它从 manifest 同 `place_type` 素材中挑图；L1 留空（由 `branch` 表达），缺省由 `places.py` 推断 |
| `virtual`                    | bool            | 可选。无真实上位地名时使用的分支容器，不是剧情地点；`first_ch` 写 `0`                |
| `map_layer`                  | bool            | 可选。该地点仍是地图层根；地图层计算到这里停止上溯                                 |
| `geo_order`                  | int             | 可选。同层 L1 的阅读顺序，不参与 level 判定                                    |
| `attrs_by_ch`                | object          | 章号 → 该章可知文本，投影取 ≤ cutoff 的最大章                             |
| `_structure_only`            | bool            | 派生。投影时为补齐祖先后链加入的节点，只有结构没有文字                               |

**硬规则**：

- 除 L1 外必须有 `parent`；沿 `parent` 上溯必须终止在 `level=1` 的地点。**L1 不能空**。单一场景作品（短篇、都市单城、悬疑一镇）可以把唯一场景记为 L1 范围根，不必虚构上位大陆。
- `first_ch` 取地名/别名在原文**首次出现**的章，不是条目建立章或详写章；父级 `first_ch` 不得晚于子级。校验器会对此出警告，`mentions.py --book "<书目录>" places` 可反查原文首现章交叉核对。
- 子级 `level` 是地理类型，可以跨级（L3 城池直接挂 L1 大陆），不要为了补级虚构中间层；允许同 level 嵌套：国下挂州仍是 L2，岛上城池与岛同为 L3，宗门下堂口同为 L4。
- L1 用真实地名，**不追加「大陆」「海域」「秘境」等后缀**；分支由 `branch` 表达。
- 找不到地理上级时，先看所属势力有没有驻地地点（`entities[].attrs` 的 `驻地` / `山门` / `所在地`）：有就挂驻地，没有才挂最近已知 L1/L2。`parent` 只写地点 id，不写 `e_` 实体 id；同一个势力可以同时是 `entities` 里的组织和 `places` 里的驻地节点，二者靠名称与 `attrs.所属` 关联。
- L1 不能是宗门、洞府、殿阁、石室、屋舍这类 L4 结构；它们必须有地理父级，不能兜底成根节点。

***

## spatial\_relations 与 map\_layout（可选）

空间关系、地图成熟度分级、`map_layout` 示意坐标、`spatial.json` 结构与校验规则、禁忌，统一在 `references/schema-spatial.md`；只在拆书产地图或排查地图问题时读，其余流程用不到。

***

## concepts

```json
{ "id": "c_xitong", "kind": "golden_finger", "name": "签到系统",
  "desc": "……", "first_ch": 1,
  "rules": ["每日签到得随机奖励", "连续签到有额外加成"],
  "limits": ["不能签到自己没有的东西"] }
```

`kind` 枚举：

| kind                | 含义    | 例子            |
| ------------------- | ----- | ------------- |
| `worldview`         | 世界规则  | 灵气复苏、位面法则     |
| `golden_finger`     | 金手指   | 签到系统、老爷爷、重生记忆 |
| `technique`         | 功法/技能 | 九转玄功          |
| `item_grade`        | 品阶体系  | 黄玄地天、凡品灵品仙品   |
| `organization_rule` | 组织规则  | 宗门贡献点制度       |
| `prophecy`          | 预言/谶语 | 判词、天命         |

`rules` / `limits` 只对 `golden_finger` 必填——**金手指必须有代价，否则剧情没张力**。这一条能帮作者自查。

`concepts` 与 `entities` 一样支持 `collection` 标签与 `attrs` / `attrs_by_ch` 字段（图鉴成员用，见下文「collections（图鉴）」）。

***

## collections（图鉴）· 声明式（可选）

书目录的 `collections.json` 声明图鉴；只有声明了图鉴的书才会在 atlas 里多出 `collections.json` 切片（`SCHEMA_VERSION` 仍为 3，不升版本）。图鉴成员就是 `entities` / `concepts` 里的条目，只多一个 `collection` 数组标签；字段值写进条目的 `attrs` 顶层键，旧键由声明里的 `aliases` 在 merge 时归一到规范键。

- 书根声明 `collections.json`（`schema: "collections/1"`）：
  - `collections[]`：`id`（`^[a-z0-9_]+$`）、`name`、`rule`（抽取口径）、`examples[]`、`entity_types[]` / `concept_kinds[]`（允许来源，至少声明一个）、`fields[]`、`origin`（`user` / `suggested`）。
  - `fields[]`：`key`（`attrs` 规范键）、`type`（`text` / `enum` / `number`）、`values[]`（enum 必填、有序）、`aliases[]`（旧键归一，可选）、`required`（可选）。
  - `assign`：`{图鉴 id: [条目 id 或正名, ...]}`，人工结论；merge 时优先于批次 `collection` 标签。
- 用户预写类别清单 `collections.request.json`（`schema: "collections-request/1"`，可选）：`collections` 数组元素为类别名字符串或 `{name, id?, rule?, examples?, entity_types?, concept_kinds?, fields?}` 对象；其中每个类别都必须进入 `collections.json` 且标 `origin: "user"`，缺项由 `validate.py` 报错。
- `atlas/collections.json` 快照（只有声明了图鉴才写出）：`[{id, name, entity_types, concept_kinds, fields: [{key, type, values}]}]`；不含 `rule` / `examples` / `origin`。无声明书不写这个切片，manifest 也不记。
- 字段值写进 `attrs` / `attrs_by_ch`，按阅读进度截断沿用既有 `attrs_by_ch` 规则。未声明的 `attrs` 键只对图鉴成员给 warning（`collection_attrs_undeclared`），通用键（`修为` / `所属` / `所属势力` / `身份` / `状态` / `结局` / `生死` / `驻地` / `mainStamp` / `extent`）不算。
- 校验：`lint_batch.py` 与 `validate.py` 都按声明校验 `collection` id、允许来源、必填 / 枚举 / 数值字段；`validate` 另外核对快照与声明一致、`assign` 目标是否存在。无声明书时行为与产物不变。

## entity_mentions、entity_briefs 与人物介绍（可选）

两个域都由 `store.py` 登记为可选切片（`OPTIONAL_SLICES`）：空则不写文件、manifest 不记，`slices.py read` 与 `read_slice` 缺文件返回 `[]`。完整流程与命令见 `references/brief.md`。

- **`entity_mentions`**（list）：来自 `out/mentions-NN.json` 经 `merge.py` 聚合的段落级人物提及索引（**只含 character**），形如 `[{"entity": "e_xxx", "items": [{"match": "name", "confidence": "high", "coords": ["ch12:p3"]}]}]`；只存坐标与匹配类型，不存正文。覆盖批号记在 `meta.entity_mention_batches`。`entity` 已映射到 merge 最终实体 id。此域属 `store.NON_WEB_SLICES`，**不注入页面**；`project.py` 投影时坐标裁到 `ch <= cutoff`。
- **`entity_briefs`**（list，atlas 切片含首现单章与 50 章检查点，按 `(entity, ch)` 排序，末尾附带 `{entity, desc}` profile 记录；`entity` 可指向 entities / places / concepts）：
  - `entity`（最终实体/地点/概念 id）、`ch`（窗口终点章）、`window`（`[from, to]`）；
  - `summary`：该窗口内「经历了什么」的叙事概要（首现检查点只写首次登场时已知的信息；不含原文 `quote` / 结构化事件）。首现检查点由分析期 `out/briefs-NN.json` 产出（`ch == first_ch`、`window == [ch, ch]`、≤100 字、依据首现批次原文内已知信息），经 `merge.py` 汇总；50 章检查点由 `brief.py apply` 写入。检查点都**不写入条目 `desc`**；投影时简介按进度三档取 ≤cutoff 的最后一条 `summary` 或越过最后检查点后的 profile 完整版，没有检查点的条目退回全书视角 `desc`；
  - `coords`：可选，只存相关段落号 `chN:pM`（章号 ≤ `ch`），不存正文。
  - 书根 `<book>/entity_briefs.json` 为混合数组：检查点记录 + 人物档案 profile 记录 `{entity, desc}`（character，`desc` ≤150 字），由 `brief.py profile-apply` 写入；该命令还可同时接收 50 章 `briefs` 数组把检查点一起原子写回（单章首现检查点报 `brief_first_checkpoint_reserved`）。`merge.py` 读回书根，并按 `out/briefs-NN.json` 合并首现检查点（保留 profile 与已有检查点），检查点按 `id_map` / 地点规范名 / 概念 `(kind, 正名)` 重映射，profile 覆盖 `entities[].desc`，两者一起写回 `entity_briefs` 切片。`project.py`（`cutoff.py::filter_data`）与页面 `cutForReader` 把检查点按 `ch <= cutoff` 裁、只在 `c ≥ chₙ` 时放行该实体的 profile 记录，并按三档规则替换 entities / places / concepts 的 `desc`（`_text_safety.desc = "safe"`）；`c < chₙ` 的冻结副本不含完整版简介文本。
  - 书根可选 `bio_targets.json`（schema `bio-targets/1`，`entities` 数组）限定可生成生平/完整版介绍的目标角色；未建立时不限制。
  - 存量书没有 `out/briefs-NN.json` 时，merge 保留既有批次 `desc` 合并；新式批次（同批号有 `briefs-NN.json`）里残留的 `desc` 在 merge 时清理。

## attrs.rules.txt 与 attrs_by_ch（可选）

书根 `attrs.rules.txt`（首行 `# attrs-rules/1`）是一份**封闭词表**：有规则文件时实体 `attrs` 只能写词表里的键，用来防止自由 `attrs` 键与同义键越积越多。纯文本行格式，空行与 `#` 注释忽略，节可省略：

```
# attrs-rules/1
[canon]
身份
所属
修为
功法
[transient]
状态
处境
```

- `[canon]`：规范键，一行一个（稳定属性，进入 `attrs` 与按章快照）。
- `[transient]`：临时键，一行一个（允许写，merge 时从 `attrs` 与快照中移除）。
- 词表不含别名 / 废弃 / strict 语义：写了词表外的键，`lint_batch.py` 直接报 `attrs_key_undeclared`（error）并阻断 merge；merge 也会剔除未声明键。内容属性没有暗键，词表即全部可用内容键；`mainStamp` / `extent` 是地图布局开关（`LAYOUT_ATTR_KEYS`），始终允许且不受词表剔除，不写进词表。
- 常见属性种子：`references/attrs.rules.seed.txt`（`# attrs-rules/1` 格式）；第 2.6 步复制为书级 `attrs.rules.txt`，删掉本书不适用键、增补本书专有键后落盘。
- 解析报错带行号（首行不对、未知节、重复节/键、跨节重复键、`=` 别名写法等）；旧 `attrs.rules.json` 不再读取，若书里只有旧文件会报错提示迁移。
- 建立时机：analyze 第 2.6 步（抽取之前，整本只做一次），按本书设定起草小词表，一个概念只定一个名字，不从批次观察 dump 键；新键只能由父 agent / 人改规则文件登记。详见 `references/analyze.md`。
- merge 阶段：批次实体 `attrs` 进入 `absorb()` 前剔除临时键与未声明键；随后按批次顺序派生实体 `attrs_by_ch`（章号 → 该章可知的规范键快照，同键新值覆盖旧值），并把最终 `attrs` 对齐为最新快照。精度为批次章段下界近似，不是精确首现章。
- 页面按进度展示复用既有 `attrs_by_ch` 机制：`cutoff.py::_text_at` 与前端 `textAt` 取 `<= cutoff` 最大章号的快照；无规则书时 merge 不写 `attrs_by_ch`、行为与产物不变。`catalog.py` 在有规则文件时把「属性键约定」（规范键全量列表 + 临时键列表）附在「已登场实体目录」末尾。

***

## 批次输入（`out/batch-*.json`）· 抽取阶段

上面的各节是 merge 的**产物**（`atlas/`）；这一节是 merge 的**输入**，字段写给抽取 agent 看，引用字段的写法同时被 `lint_batch.py` 与 `merge` 执行。批次结构与写作要求另有 `scripts/batch_template.md`。

<!-- BEGIN batch-contract -->

batch 是 merge 的输入，不是最终产物；字段语义与写作要求见 `scripts/batch_template.md`。引用字段能写什么由 `novel_atlas/refs.py` 的 `REFERENCES` 声明，本表由 `novel_atlas/contracts.py` 生成，不要手改。

### `entities` · 人物 / 势力 / 器物 / 异兽

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `id` | str | — | 留空则按 name + type 派生；泛称正名跨批再现时必须沿用目录 id / 写 same_as / 手写可区分 id，同名不同人必须手写 |
| `name` | str | ✓ | 正名 |
| `type` | enum | ✓ | character / org / item / creature |
| `same_as` | str | — | 同一实体的旧 id：得知占位称呼（如泛称式正名）的真名时，name 写真名、id 留空、same_as 写目录里的旧实体 id；merge 视为同一实体并簇，派生 id 落到最终正名 |
| `important` | bool | — | 是否重要：true = 主角 / 核心配角 / 关键势力、器物或异兽；缺省等价 false；merge 任一为真即真 |
| `group` | str | — | 阵营；空按「其他」 |
| `parent` | str \| null | — | 势力树的上级实体 id |
| `aliases` | list[str] | — | 专称（本名 / 尊号 / 专属外号）；身份、职务、外貌、类别泛称不要写 |
| `collection` | list[str] | — | 所属图鉴 id（可多个；见 catalog 的图鉴契约块） |
| `attrs` | object | — | 属性 |
| `attrs_by_ch` | object | — | 章号 → 该章可知的属性快照（按批次粒度） |
| `lore` | object | — | 后期补充，配合 lore_by_ch 按章裁掉 |
| `lore_by_ch` | object | — | 章号 → 该章可知文本 |
| `first_ch` | int | ✓ | 文本首次出现章，不是条目建立章 |
| `last_ch` | int \| null | — | 最后一次出现章 |
| `power_history` | list[object] | — | `{ch, realm, stage, note}` |
| `ranks` | list | — | 同类排名等补充 |

### `relations` · 实体之间的关系（无向）

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `s` | ref | ✓ | 引用字段，见下方「引用字段」 |
| `t` | ref | ✓ | 引用字段，见下方「引用字段」 |
| `type` | enum | ✓ | kinship / marriage / romance / service / mentorship / alliance / conflict / social |
| `label` | str | — | 展示用短标签 |
| `weight` | number | — | 0–1；缺省 0.5 |
| `first_ch` | int | — | 这条关系首次成立/被提到的章 |
| `confidence` | enum | — | high / medium / low；缺省 medium |
| `evidence` | list[object] | ✓ | `{coordinate, quote}`，逐字摘录 |

### `chapters` · 逐章摘要（每章一条）

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `ch` | int | ✓ | 全书章号，不是批内序号 |
| `title` | str | — | 章名 |
| `words` | int | ✓ | 本章字数 |
| `volume` | str | — | `v1` 形式 |
| `summary` | str | ✓ | ≤80 字 |
| `hook` | str | — | 章末钩子，≤30 字；不算钩子时不写（连同 hook_type、hook_p） |
| `hook_type` | enum | — | 悬念 / 反转 / 冲突 / 危机 / 爽点 / 无；不算钩子时不写 |
| `hook_p` | int | — | 钩子所在段号：本章第几个非空正文行（从 1 数）；不算钩子时不写；merge 按原文回填 hook_evidence 并移除本字段 |
| `emotion` | enum | — | 爽 / 压抑 / 紧张 / 温情 / 悲 / 平 |
| `tension` | number | — | 0–1；按五档锚点取章内峰值：0.1–0.2 松弛过渡 / 0.3–0.4 铺垫小摩擦 / 0.5–0.6 正面对抗 / 0.7–0.8 重大转折高危 / 0.9–1.0 高潮绝境 |
| `new_entities` | list[ref] | — | 本批首次登场，见下方「引用字段」 |
| `new_foreshadows` | list[ref] | — | 只写本批显式写了 id 的伏笔（id 留空派生的不写） |
| `battles` | list[object] | — | `{a, b, result, gap, note}`；a/b 是人物，见下方「引用字段」 |

### `foreshadows` · 伏笔台账

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `id` | str | — | 可留空：merge 按 content 确定性派生（f_ + 哈希）；手写 slug 或沿用目录 id 则保留 |
| `content` | str | ✓ | 只写 plant_ch 当时读者看得见的东西，≤50 字 |
| `plant_ch` | int | ✓ | 埋设章 |
| `plant_evidence` | object | ✓ | `{coordinate, quote}` |
| `payoff_ch` | int \| null | — | 回收章；未回收为 null |
| `payoff_evidence` | object \| null | — | `{coordinate, quote}` |
| `status` | enum | — | planted / paid / overdue / dropped；由 merge 重算 |
| `thread` | str | — | 线索标签，内容相似度归并时用来区分 |
| `importance` | number | — | 0–1 |
| `confidence` | enum | — | high / medium / low |
| `keywords` | list[str] | — | 稀有专名；mentions.py 会重算覆盖 |
| `evergreen` | bool | — | 常驻设定，不计超期 |
| `note` | str | — | 回收期真相，不渲染 |

### `realms` · 境界体系（批次只写空数组）

批次里固定写 `[]`；体系由 `realms.py` 生成，不在这里新建境界。

### `places` · 地点（可复用）

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `id` | str | — | 可留空：merge 按规范地名确定性派生（同名同 id）；手写 id 保留 |
| `name` | str | ✓ | 地名 |
| `parent` | str \| null | — | 地理上级的地点 id 或地名，不写实体 id |
| `level` | int | ✓ | 1–4，口径见 references/place-taxonomy.md |
| `branch` | enum | ✓ | continent / ocean / realm |
| `type` | enum | — | city / town / village / market / sect / cave / pass / island / mountain / water；L1 留空用 branch；缺省由 places.py 推断 |
| `first_ch` | int | — | 地名首次出现章 |
| `attrs` | object | — | `attrs.所属势力` 放势力归属 |
| `aliases` | list[str] | — | 别名 |

### `concepts` · 世界观 / 金手指 / 功法 / 品阶

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `id` | str | ✓ | `c_<slug>` |
| `kind` | enum | ✓ | worldview / golden_finger / technique / item_grade / organization_rule / prophecy |
| `name` | str | ✓ | 概念名 |
| `first_ch` | int | — | 首次出现章 |
| `rules` | list[str] | — | 金手指必填 |
| `limits` | list[str] | — | 金手指必填：代价 |
| `aliases` | list[str] | — | 别名 |
| `collection` | list[str] | — | 所属图鉴 id（可多个；见 catalog 的图鉴契约块） |
| `attrs` | object | — | 属性；图鉴字段写这里 |
| `attrs_by_ch` | object | — | 章号 → 该章可知的属性 |

### 引用字段

| 字段 | 范围 | 允许写法 | 说明 |
| --- | --- | --- | --- |
| `relations[].s` | 本批 + 目录 | id / 派生 id / 正名 | — |
| `relations[].t` | 本批 + 目录 | id / 派生 id / 正名 | — |
| `chapters[].battles[].a` | 本批 + 目录 | id / 派生 id / 正名 | 参战方必须是人物 |
| `chapters[].battles[].b` | 本批 + 目录 | id / 派生 id / 正名 | 参战方必须是人物 |
| `chapters[].new_entities` | 本批 | id / 派生 id / 正名 | 本批首次登场；跨批的已在前面批次登记过 |
| `chapters[].new_foreshadows` | 本批 | id | 只写本批显式写了 id 的伏笔；id 留空派生的不写 |
| `mentions[].entity` | 本批 + 目录 | id / 派生 id / 正名 | out/mentions-NN.json 提及条目指向的实体 |
| `briefs[].entity` | 本批 + 目录 | id / 派生 id / 正名 | out/briefs-NN.json 首现简介指向的实体 / 地点 / 概念；同名跨域可写 entity: / place: / concept: 前缀 |

别名一律不可引用（别名用于并簇，不用于引用）；合并不动 id，旧 id → 最终 id 的重映射在 merge 阶段完成。

### 提及批次 `out/mentions-NN.json`（可选，与 batch-NN 同批号）

顶层为 `{"mentions": [...]}`。只记录 character 人物实体；泛称不得标 `match: alias`；
`name` / `alias` 段落须含截至本批已登记的正名或非泛称别名；坐标章号须在本批章段范围内。

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `entity` | ref | ✓ | 人物实体引用（仅 character），见下方「引用字段」的 `mentions[].entity` |
| `match` | enum | ✓ | name / alias / disguise / title |
| `confidence` | enum | — | high / medium / low；缺省 medium |
| `coords` | list[str] | — | 段级坐标 `chN:pM`；与 evidence 至少一项非空 |
| `evidence` | list[object] | — | `{coordinate, quote}`；quote 落在坐标段内；disguise / title 必填 |
### 首现简介批次 `out/briefs-NN.json`（与 batch-NN 同批号同一步产出）

顶层为 `{"briefs": [...]}`。只为本批首次登场的 entities / places / concepts 各写一条
首现检查点（`ch == first_ch`、`window == [ch, ch]`）；每批 `first_ch` 落在本批章段的条目必须全覆盖，缺条目或整份文件缺失 lint 报 `brief_missing_checkpoint` error、merge 拒绝合并；同名跨域可写 `entity:` / `place:` / `concept:` 前缀；分析期批次不写 `desc`。

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `entity` | `ref` | ✓ | 实体 / 地点 / 概念引用；同名跨域写 `entity:名字` / `place:名字` / `concept:名字`，其余见下方「引用字段」的 `briefs[].entity` |
| `ch` | `int` | ✓ | 等于该条目 first_ch，且落在本批章段内 |
| `window` | `list[int]` | ✓ | 固定 `[ch, ch]`（单章首现检查点） |
| `summary` | `str` | ✓ | 依据首现批次原文内已知信息，≤100 字，无回收期措辞 |
| `coords` | `list[str]` | — | 段级坐标 `chN:pM`，只写 ≤ ch 或省略 |

<!-- END batch-contract -->

***

## 校验规则

1. 所有引用（`relations.s/t`、`chapters.new_entities`、`foreshadows.id` 被引用、`places.parent`、`entities.parent`、`power_history.realm`）必须存在
2. `id` 全局唯一，跨 entities / places / concepts / realms / foreshadows 不重复
3. `relations.type` 必须在 8 类内
4. `weight` / `tension` / `importance` 在 0–1
5. `realms[].family` 存在、`(family, path, rank)` 唯一、同族 `name` 唯一；`rank` 不要求连续
6. `power_history[].ch` 不能回退（同章允许多条），`realm` 必须在体系中，且 `stage` 属于对应 `realms.stages`；体系外名字由 merge 收进清单，不该出现在 atlas 里
7. `places.parent` 与 `entities.parent` 各自不能成环
8. `chapters[].ch` 唯一且都落在 1..chapters；全量分析时须覆盖 1..已分析章数，摘要摘录时允许断档（校验器给警告）
9. `foreshadows.payoff_ch` 若存在必须 ≥ `plant_ch`
10. `coverage.chapters_done + chapters_skipped == chapters`

空间关系（`spatial_relations`）与 `map_layout` 的校验规则见 `references/schema-spatial.md` 的「validate 空间规则」（规则标签「空间」）与「validate 地图规则」（规则标签「地图」）。

***

