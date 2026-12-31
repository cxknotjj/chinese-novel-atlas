# 重要角色判定补成全书复核闭环：口径细化、书级候选复核表与补标入口

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-31 |
| 所属模块 | scripts |
| 需求来源 | 用户 2026-12-31 会话原话（对前一轮 skill 优化建议中「高（文档口径）」「高（新能力）」「中（回写机制）」三项）与「执行wip文档」授权；关联当时的 feature #2、#3（#1–#3 现已全部完成并从 feature(plan).md 移除） |

## 1. 原始诉求

> 针对这三项写一个wip方案吧

三项内容（来自用户引用的上一轮建议表格）：

1. **高（文档口径）**：`analyze.md` / `batch_template.md` 的 `important` 口径扩成可执行判据（去掉该角色主线是否明显受损；是否跨多个篇章反复出场或有独立线；是否为主线关键势力的代表、器物或异兽；只看本批 10 章拿不准的不标、留给全书复核；同名跨类实体注意；正名用常用称呼、本名放别名）。
2. **高（新能力）**：加一个“书级重要角色复核 / 建议名单”入口——merge 之后用全书数据（正名和清洗后别名合计的出现章数、提及次数、关系度、检查点数、brief 情况）输出候选表，带可疑标记（复合实体、泛称名、背景传说人物），由 agent 用全书视角复核后定名单。
3. **中（回写机制）**：复核后的 `important` 补标方式——目前存量书补标是手工改最早批次 JSON 再 merge，skill 里没有正式入口；可以加“按名单写回最早批次记录”的命令，或约定写到书级 override 由 merge 吸收。

背景：4.55.0 引入分析期 `important` 布尔与 `brief.py targets --from-important` 后，在《凡人修仙传》《蛊真人》《遮天》三本真实书上补标时暴露出判定口径与流程的缺口：逐批 10 章窗口看不到全书；正名与常用称呼错位（红莲魔尊的正名是“洪亭”，别名“红莲魔尊”“红莲仙尊”）；泛称别名会造成提及频次虚高（“小狐仙”的别名“地灵”）；误并的复合实体频次不低；`merge` 的“任一为真”只会放大早期误标而无法撤回；补标本身只能手改分散的 `out/batch-NN.json`。

“分析阶段不把泛称别名加入实体别名列表”已由 4.56.0（提交 `424807e`）完成（batch_template / analyze / lint 文案与 catalog 过滤，未改词表）；本方案不复述其已完成改动，也不做词表扩充与存量别名清理。

## 2. 目标与边界

**目标**

- `analyze.md` 的 `important` 口径改成可执行判据（判定三问、10 章窗口边界、正名与别名约定、常见误标反例）；源文件 `scripts/batch_template.md` 的对应一句话同步精简改写，且文件体积仍 ≤ 14250 字节（4.56.0 合入后当前为 14140 字节，余量 110 字节；副本由 `sync_skills.py` 生成，不手改）。
- `brief.py targets` 新增书级复核输出：merge 之后按全书数据（正名 + 清洗后别名的全书提及次数与出现章数、关系度、生平检查点数、已有 important 状态）输出「已标重要角色」「未标候选 Top N」两张表及可疑标记；不调用 LLM、不写书目录。
- `brief.py targets` 新增复核后的补标入口：把确认的重要角色名单写入 `merge_overrides.json` 的新键 `important`（推荐方案，见 §4），`merge.py` 把它并入最终实体输出（`important: true`）；重跑 merge 后 `brief.py targets --from-important` 能读到。
- 不变量：`important` 字段契约与输出语义不变（布尔、可选、缺省等价 false、只在 true 时输出到 atlas）；merge 仍是“批次标 true / 书级 override / 别名簇成员任一为真即真”；`brief.py targets --from-important` 的名单写出行为、0 目标退出 1 不覆盖、`bio_targets.json` schema 不变；未写 `important` override 的老书 merge 产物不变；`has_bio`「重要人物」牌匾判定不变。

**非目标**

- 不扩充 `names.py` 泛称词表（如把“地灵”这类类别词纳入 `is_generic_alias`），也不做存量书别名清理；分析期禁止泛称别名已在 4.56.0 完成（当时登记的 feature #3）。本方案统计时只复用现有 `names.is_generic_alias` + 剔除撞正名别名，并用“名称贡献构成 + 别名主导红旗”兜底提醒复核人。
- 不自动判定谁是重要角色、不按阈值自动标 true：复核表只给候选与证据；最终名单由 agent 复核（必要时问用户）后用 `--approve` 写回。
- 不自动生成或覆盖 `bio_targets.json`（仍由 `targets --from-important` 显式写）；不改 `pack / apply / show / profile-pack / profile-apply` 行为。
- 不改前端展示、`has_bio` 牌匾、`validate.py` 对 important 的校验口径（只校验布尔类型）。
- 不修 `merge` 的实体归并规则、不清理存量书的复合实体/泛称别名、不重跑抽取批次补标。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| `important` 抽取口径只有一句话，没有窗口边界与命名约定 | `skills/novel-atlas/references/analyze.md:223`（“true = 主角、核心配角、对主线有持续影响的关键势力/器物/异兽；龙套、纯背景称谓、一次性道具不写；拿不准不写”）；`skills/novel-atlas/scripts/batch_template.md:76`（“主角/核心配角/关键势力、器物或异兽写 true，龙套省略”） | 口径无法指导逐批 10 章窗口下的判断；也没提醒正名/别名口径（红莲魔尊的问题） |
| 只按正名统计频次会漏掉“正名是本名、常用称呼是尊号”的角色 | 蛊真人 `e_fb7d2756`：`name=洪亭`、`aliases=[红莲魔尊, 红莲仙尊]`，正文中“洪亭”152 次、“红莲魔尊”247 次、“红莲仙尊”7 次、合计 406 次；按正名 top120（截断线 167 次）未入候选，补标时漏掉，用户指出后才补 | 候选统计必须按正名 + 清洗后别名合计；正名本身应优先用读者最熟悉的称呼 |
| 泛称别名会把提及次数抬到虚高，且现有泛称词表覆盖不全 | 蛊真人 `小狐仙`（`e_xiaohuxian`）`aliases=[地灵]`，按正名+别名原始计数 3341 次排第 6，主要是“地灵”贡献；`names.is_generic_alias("地灵")` 当前返回 `False`；`lint.py:176-181` 的 `entity_alias_generic` warning 只覆盖现有词表命中的别名 | 统计侧要过滤现有泛称词表 + 别名撞他人正名；对“单一别名贡献占绝对多数”的结果要打红旗并展示名称构成，不能只靠一个计数排序 |
| 误并的复合实体频次不低，单看频次会误标 | 前次会话实测：白瑶怡 `e_6b29c7a9`、马良 `e_519e5fc9`、寒骊上人 `e_8f3d0dee`、血光 `e_fa826138`、元刹 `e_0856cf44` 的 aliases 混入多个不相干人名（当时已从候选名单排除） | 复核表要暴露 aliases 数、merge-log 合并 id 数等可疑信号；单靠频次不够 |
| `important` 当前只能由批次记录经 merge 并集产生，没有书级补标入口 | `contracts.py:40` 定义 `important` FieldSpec；`merge/record.py:77-79` 任一 true 即 true、`198-200` 只 true 输出；`merge_overrides.json` 读取仅支持 `merge` / `split` / `canonical`（`merge/overrides.py`、`merge/pipeline.py:208`、`merge/entities.py:26-42,82-94`）；实测补标要手改 `out/batch-*.json` 最早记录再 merge | 需要一个不碰抽取批次、可重复执行的书级补标落点；`merge_overrides.json` 是现成的书级人工结论文件 |
| 复核所需数据在本地都有，无需网络/LLM | 三本真实书：`atlas/entities.json`、`atlas/relations.json`（蛊真人 list 1357 条边）、`atlas/entity_briefs.json`（蛊真人 list 4222 条检查点）、`chapters/ch-XXXX.txt`（凡人 2443 / 蛊真人 2283 / 遮天 100 个文件）齐全 | 书级复核可在本地纯统计完成 |
| 已有消费入口与测试基线 | `scripts/brief.py:249-268`：`targets --from-important` 读 atlas 的 `important is True` character 写 `bio_targets.json`，0 目标退出 1 不覆盖；`brief.py:113-120` 的 `--from-important` 当前是 `required=True`；`briefs/core.py::important_target_ids`；`tests/test_entity_briefs.py:674-694` | 新增模式要与现有 `targets` 兼容，不破坏既有测试 |
| `batch_template.md` 体积门禁紧 | 4.56.0 压缩常见错第 6 条后实测源文件 `scripts/batch_template.md` 为 14140 字节（原方案记 14246），门禁上限 14250（`tests/test_batch_input_docs.py`），余量 110 字节；`skills/novel-atlas/scripts/batch_template.md` 由 `sync_skills.py` 生成 | 只改仓库源文件并跑 `sync_skills.py`；第 76 行一句话替换式改写后总体积保持 ≤14250（目标 ≤14200 留余量） |

事实与推断：

- 已证实：本地数据齐全、正名/别名错位与泛称别名、复合实体问题都由真实书样本证实；`merge_overrides.json` 当前只有三种键。
- 推断（待验证）：按“清洗后别名的出现章数为主、提及次数次之”排序能稳定把红莲魔尊这类角色排到前部，并抑制单章刷屏；但阈值不跨书通用（凡人 15/959≈1.6%、蛊真人 23/1065≈2.2%，遮天只有 100 章样本 9/36 不代表全书比例），所以复核表只给候选与证据、不自动判 true。
- 2026-12-31 执行前复核更新（已核实事实）：
  - 当前 `VERSION` 已是 `4.56.0`（4.56.0 提交 `424807e` 改分析期泛称提示与 catalog 过滤，明确「不改 `names.py` 词表、不清存量」）；本方案版本目标顺延为 **4.57.0**。
  - `feature(plan).md` 的 #1–#3 已全部完成并清空（最新提交 `acbdf47`），正文中引用其编号处仅作历史说明，方案不依赖失效编号。
  - 蛊真人 `洪亭`（`e_fb7d2756`，`aliases=['红莲魔尊','红莲仙尊']`）当前在 `atlas/entities.json` **已被标为 `important: true`**（当前 23 个已标重要角色含它）；因此执行验收时洪亭出现在复核表 **`marked`（已标）段**并展示多名称贡献，`小狐仙`（`e_xiaohuxian`，`aliases=['地灵']`，`important=None`）仍在未标候选段触发「别名主导」红旗——正好验证「已标表 + 候选表红旗」两类信号。凡人已标 15、蛊真人已标 23、遮天已标 9（当前实测）。
  - 统计引擎直接复用 merge 现成的 Aho-Corasick 实现 `novel_atlas.merge.frequency` 的 `read_chapter_texts(chapters_dir)`（`{章号:int: 正文}`，已滤空行与分隔行）与 `count_name_mentions(texts_by_ch, names)`（返回 `{norm(name): NameFreq(count, chapters)}`），不重写自动机、不逐章双层 `count`；出现章数为各计入名称 `chapters` 集合**并集**的 `len`（同一章内本名与尊号同现只算 1 章），提及次数为各计入名称 `count` 之和（与 merge 全文提及同一统计口径）。
- 原方案对耗时的预估已由复用 Aho-Corasick `count_name_mentions` 解决（线性扫描正文），实测验收时在三本真实书上记录单本 `--review` 耗时。

## 4. 方案

分三块落地，分别对应三项优化；核心思路是“抽取期只标明显主角/核心，merge 后用全书统计做复核，复核结果以书级 override 落盘由 merge 吸收”。

### 4.1 抽取期口径（文档）

`analyze.md:223` 的 `important` 条目改写成短清单（不改变字段契约）：

- 判定三问（满足任一即可标 `true`，四类 entities 都可标）：① 主角或贯穿主线的核心同行者/对手，去掉该角色主线明显受损；② 对主线有持续影响的关键势力、关键器物、关键异兽；③ 跨多个篇章反复出场、有独立故事线或推动主线转折。
- 窗口边界：只看本批 10 章。本批内明确是主角/核心班底的照常标；只在结尾露一面、像伏笔大人物但本批没有实际戏份的**不标**，留给 merge 后的书级复核；不要在早期批次凭印象把不熟角色标 true（merge 只并集不撤回）。
- 反例：一次性出场、只在他人台词中被提到、纯背景称号/传说、同族批量路人、aliases 里混了多个人名的误并复合实体，不标。
- 命名约定：`name` 用读者最熟悉的称呼（常用尊号/外号优先，如“红莲魔尊”优于本名“洪亭”），本名、化名、尊号进 `aliases`；泛称不写进 `aliases`（分析期泛称提示与目录过滤已在 4.56.0 落地，词表扩充不在本方案）。

`batch_template.md:76` 保留一句话版本（“主角/核心班底或贯穿主线的关键势力/器物/异兽写 `true`；只看本批 10 章拿不准的不标，留给 merge 后复核；龙套省略”），通过压缩同文件旧措辞把体积控制在 14250 字节内（实测余量 4 字节，必须替换式改写）。

### 4.2 书级复核表（`brief.py targets --review`）
- 入口（Q2 拍板）：复用 `brief.py` 的 `targets` 子命令。参数改为互斥必选组 `add_mutually_exclusive_group(required=True)`：`--from-important`（现有行为不变，去掉它自身的 `required=True` 放入组内）、`--review`（`action="store_true"`，只输出复核表）、`--approve REFS`（写书级 override，见 4.3，逗号分隔支持中英文逗号）。`--top N`（`type=int, default=30`）仅与 `--review` 同用：`--top < 1` 或不在 review 模式下显式给了非默认 `--top`（`args.top != 30`）时 `ap.error(...)`（退出码 2）。`brief.py` 顶部 docstring 的 `targets` 说明同步补三模式。不新增脚本或子命令。
- 统计逻辑放新模块 `scripts/novel_atlas/briefs/importance.py`（纯函数、不读写文件），由 `briefs/__init__.py` 导出；`scripts/brief.py` 负责读盘（`load_atlas(book, ALL_DOMAINS)`、`read_json` 读可选的 `atlas/relations.json`、`atlas/entity_briefs.json` 与书根 `merge-log.json`；确认 `load_atlas(ALL_DOMAINS)` 是否已含 relations 与 entity_briefs，含则直接取 `data.get(...)`）与调用 `read_chapter_texts(book / "chapters")`、`count_name_mentions`、格式化输出：
  - `counting_names(entity, primary_norms=None) -> tuple[list[str], list[dict]]`：返回 `(kept, excluded)`。`kept` 第一个元素为清洗后非空的正名 `name`（若正名为空字符串则不放入 kept 但仍允许统计别名，正常数据 name 非空），其余按原顺序去重追加合规别名；`excluded` 为 `[{"alias": 原别名, "reason": ...}]`：
    - `norm(alias)` 为空或 `len(norm(alias)) < 2`：`reason="过短"`；
    - `is_generic_alias(alias)`：`reason="泛称"`；
    - `na != norm(name)` 且 `na` 在 `primary_norms`（全部实体正名的 norm 集合）里：`reason="撞正名"`；
    - `na == norm(name)` 或 `na` 已在 kept 的 norm 集合里：静默去重（不进 `excluded`）。
    注意排除「过短」先于「泛称」顺序固定，保证确定性。
  - `review_important(entities, relations, briefs, merge_log, name_freqs, top_n) -> dict`（纯函数入参，便于单测注入构造数据）：
    - `chapters_available = name_freqs is not None`；为 `None`（无 `chapters/` 正文）时所有实体 `mentions=0`、`chapters=0`，排序自然退化为按关系度与检查点（key 含 degree、checkpoints）。
    - `primary_norms = {norm(e["name"]) for e in entities if isinstance(e, dict) and e.get("name")}`；`name_types = {}` 记录每个 `norm(name)` 对应的不同 `type` 集合（判 `同名跨类`）。
    - `merged_count_by_final`：从 `merge_log.get("clusters")` 里 `final_id -> len(merged_ids or [])`。
    - `degree`：遍历 `relations`（list），每条 `{s, t}` 端点每等于 `eid` 一次计 1（`s` 和 `t` 分开算）。
    - `checkpoints`：遍历 `briefs`（list），每项 `row.get("entity") == eid` 计 1。
    - `has_desc`：`bool(str(entity.get("desc") or "").strip())`。
    - 每个角色的 `kept, excluded = counting_names(e, primary_norms)`；对各 `kept` 名称用 `norm` 从 `name_freqs` 取 `NameFreq`（缺失按 `count=0, chapters=∅`）：`mentions = sum(count)`、`chapters = len(union_chapters)`；单名称贡献排序（同次数按名称字典序保证确定性）取前 3 得 `top_names = [{"name": 原名, "count": n}]`。
    - `flags`（`list[str]`，仅提示不参与自动判定；顺序固定）：
      1. `泛称别名被剔除`（有 `excluded` 项 `reason == "泛称"`）
      2. `别名撞他人正名被剔除`（有 `excluded` 项 `reason == "撞正名"`）
      3. `别名主导`（`mentions > 0` 且存在某个 `na != norm(name)` 的计入别名其 `count >= 0.8 * mentions`；正名自身占比高不触发）
      4. `多别名/多合并 id`（`len(aliases) >= 6` 或 `merged_count_by_final.get(id, 0) >= 3`）
      5. `同名跨类`（`len(name_types.get(norm(name), ())) > 1`）
      6. `无关系`（`degree == 0`）
    - 行结构：`{"id", "name", "aliases", "first_ch", "mentions", "chapters", "degree", "checkpoints", "has_desc", "top_names", "excluded_aliases", "flags"}`（把原稿语义含糊的字符串字段 `clean_names` 明确为结构化数组 `top_names`，Markdown 表里渲染为 `名称 次数 / 名称 次数`；`excluded_aliases` 为 `[{"alias","reason"}]`）。
    - `marked`：所有 `type == "character"` 且 `important is True` 的实体，**保持 atlas 顺序**，同样算完整行与红旗。
    - `candidates`：所有 `type == "character"` 且 `important is not True` 的实体，按 `(-chapters, -mentions, -degree, -checkpoints, id)` 排序取前 `top_n`（`top_n` 上限不截断 `marked`）。
- 人读输出（`brief.py` 里小函数渲染）：先打印一行摘要（`已标重要角色 N 人；未标 character 候选 Top M`），再依次打印两段 Markdown 表：`## 已标重要角色`（列：id / 名称 / 别名 / 首现章 / 章数 / 提及 / 关系度 / 检查点 / 主要称呼贡献 / 剔除别名 / 红旗）与 `## 未标候选 Top N`（同列）；最后一行注明统计口径（正名 + 清洗别名合计；出现章数为并集）与下一步提示（`brief.py targets --approve "角色A,角色B"` 后重跑 `merge.py`）。`chapters_available=False` 时在摘要行明确注明「未找到 chapters/ 正文，频次与章数记 0，按关系度/检查点排序」。
- `--json` 输出：`emit_json(command, book, 0, mode="review", marked=marked, candidates=candidates, top=top_n, chapters_available=chapters_available)`。
- 只读：不写书目录任何文件（不碰 `bio_targets.json`、`merge_overrides.json`、`atlas/`）。

### 4.3 复核后补标（`merge_overrides.json` 的 `important` + `targets --approve`）

落点（Q1 拍板）：书级 override 由 merge 吸收，不手改批次 JSON。

- 文件与格式：书根 `merge_overrides.json` 增加可选键 `"important": ["e_xxx", ...]`（最终实体 id 数组，白名单，只增不减；与 `merge`/`split`/`canonical` 并列互不干扰）。`analyze.md` 的 JSON 示例同步加该键并附一句说明（`brief.py targets --approve` 写回后需重跑 `merge.py`）。
- 类型校验（`merge/overrides.py` 新增 `important_ids(overrides) -> list[str]`）：
  - `overrides` 为空或不含非空 `"important"`：返回 `[]`。
  - 含 `"important"` 时必须是 `list`，且每个元素都是非空 `str`；否则 `raise SystemExit("merge_overrides.json 的 important 必须是非空字符串数组")`（不静默忽略坏值）。
  - 返回去重保序的字符串列表（非空元素前后空白 strip 后非空）。
- merge 吸收（只改 `merge/entities.py` 的 `merge_entities`，不改 `pipeline.py`）：
  - 函数开头 `overrides = overrides or {}` 后立即 `imp_list = important_ids(overrides)`（先校验再处理，坏配置零副作用快速失败）。
  - `out` 全部生成完毕后（最终 `id` 已定，含 `_2` 后缀）：若 `imp_list` 非空，`imp_set = set(imp_list)`、`out_ids = {e["id"] for e in out}`，对 `e["id"] in imp_set` 的实体设 `e["important"] = True`（与批次已有 `important=True` 自然并集；不碰 `false`、不把批次 `true` 改 false）；`missing_imp = sorted(imp_set - out_ids)`。
  - **仅当 `imp_list` 非空时**往 `merge_log` 写：`merge_log["summary"]["important_override_missing"] = len(missing_imp)`（summary 惯例存数字计数）与 `merge_log["important_override_missing"] = missing_imp`（顶层明细 id 列表），并在有 missing 时 `print` 提示「important override 未命中 N 个最终 id：…（请按正名重跑 brief.py targets --approve）」。`imp_list` 为空时**完全不写这些键**——未写 `important` override 的老书 `atlas` 与 `merge-log.json` 逐字节不变。
  - `merge_log` 在 `pipeline.py` 中原样 `json.dumps` 写进 `merge-log.json`，无需改 pipeline。override 里的 id 可以是 character 也可含其它三类实体（merge 层不设 type 限制）；`--approve` 按 `resolve_character_refs` 只收 character（与复核表和 `--from-important` 用途一致）。
- 命令 `--approve`（在 `brief.py`）：
  - refs 解析：`re.split(r"[,，]", args.approve)` 后 strip 去空；若拆分后为空 → 报错退出 1 不写文件。
  - `data = load_atlas(book, ALL_DOMAINS)`，`ids, errors = resolve_character_refs(data, refs)`（id / 派生 id / 唯一正名 → character id；若 id 已存在于 atlas character 中，`EntityIndex.ref` 也能按字面 id 解析）。`errors` 非空（解析不到、歧义或不是 character）→ 打印全部错误、`--json` 用 `emit_json(command, book, 1, errors=errors)`，**不写 `merge_overrides.json` 任何字节**，退出码 1。
  - 读取现有书根 `merge_overrides.json`（不存在按 `{}`）：必须解析为 JSON 对象（dict），否则报错退出 1 不写；若已有 `important` 键且不是字符串 list，按 `important_ids` 同一校验报错退出 1 不覆盖。
  - 合并：`existing_important = important_ids(ov)`，`added = [i for i in ids if i not in existing_important]`，写回 `ov["important"] = existing_important + added`，其它键原样保留；若 `ids` 全已存在（`added` 为空）且 `important` 键原本就在，则幂等无需重写文件（仍返回成功并报告 `added=0`）。写盘用 `atomic_write_text(path, json.dumps(ov, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")`（对齐现有 `merge_overrides.json` 的 indent=2 风格）。
  - 输出（人读）：打印 `important override：新增 X 个、已存在 Y 个（共 Z 个）→ <路径>` 与提示「需重跑 merge.py --book ... 后生效；之后可用 brief.py targets --from-important 生成 bio_targets.json」。不自动触发 merge/build。`--json` 用 `emit_json(command, book, 0, added=added, existing_count=len(ids)-len(added), total=len(existing_important)+len(added), ids=existing_important+added, output=str(path), note="需重跑 merge.py 生效")`。
- 完整流程（写进 `references/brief.md` §2 与 `analyze.md` merge 小节）：
  `merge.py` → `brief.py targets --review`（只读复核表）→ agent 复核候选与红旗（必要时问用户）→ `brief.py targets --approve "角色A,角色B"` → 重跑 `merge.py`（`important` override 并入 atlas）→ `validate.py` / `build.py` → 需要生成生平/人物档案时 `brief.py targets --from-important` 写 `bio_targets.json`。若误并需撤回，手删 `merge_overrides.json` 的 `important` 里对应 id 再重跑 merge（批次里被抽为 true 的仍会保留，这是既定并集契约）。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| 复核入口落点（Q2 已拍板） | 复用 `brief.py targets` 互斥必选开关（`--review` / `--approve` / `--from-important`） | 不新增脚本/子命令，保持入口收敛；与 `targets` 管理目标角色名单的语义相邻；用户 2026-12-31 拍板确认 | 新建独立脚本或 `brief.py review` 子命令（用户否掉：入口变多） |
| 复核后补标落点（Q1 已拍板） | `merge_overrides.json` 新键 `important`，merge 吸收（用户 2026-12-31 拍板确认） | 书级人工结论集中一处、单文件原子写、不改抽取产物、可重复执行；merge 已读 `merge_overrides.json` | 改最早 `out/batch-NN.json` 记录（需按 `(name,type)` 跨批找最早记录，遇到 id 为空/同名跨类如冰凤 creature+character 易错，且多文件非原子）；两者都支持（维护两套入口） |
| 复核表是否自动判定与排序（Q3 已拍板） | 只输出候选 + 红旗，不自动标 true、不改数据；按出现章数 > 提及次数 > 关系度排序（用户 2026-12-31 拍板） | 阈值不跨书通用；实测有别名污染与复合实体陷阱，需 agent 全书复核/人确认 | 按 mentions 阈值自动标 true（误标只并集不撤回）；自动写 `bio_targets.json`（越过复核） |
| 候选排序主指标 | 出现章数降序，提及次数次之，关系度再次之 | 出现章数比原始次数更抗单章刷屏，也更接近“跨篇章反复出场”的判据；两项都展示给复核人 | 只按提及次数（“地灵”类别名可刷到第 6）；综合打分权重（口径不透明、难解释） |
| 统计别名清洗范围（Q4 已拍板） | 复用 `is_generic_alias` + 排除撞其他实体正名的别名 + 展示剔除项与贡献构成 + `别名主导` 红旗，不扩词表（用户 2026-12-31 拍板） | 现有词表未覆盖“地灵”等类别词，但 #3 才管词表扩充；复核表用证据暴露问题，不越界改词表 | 在本方案顺手扩充泛称词表（与 feature #3 重叠，先不做）；不过滤直接用原始计数（虚高误导复核） |
| 与 `important` 现有契约关系 | 完全沿用：布尔、任一为真、只 true 输出、`targets --from-important` 不变 | 4.55.0 方案（`design/scripts/20261231-entity-importance.active.md`）已定，无理由破坏 | 改成打分/等级、让 override 覆盖批次 false（引入两种语义） |

## 5. 影响范围、风险与回滚

- 影响：`scripts/novel_atlas/briefs/importance.py`（新增纯统计模块）、`scripts/novel_atlas/briefs/__init__.py`、`scripts/brief.py`（targets 参数与 `--review`/`--approve` 分支）、`scripts/novel_atlas/merge/overrides.py`、`scripts/novel_atlas/merge/entities.py`（override 吸收；如需终端/merge-log 提示则同改 `skills/novel-atlas/references/analyze.md`、`skills/novel-atlas/references/brief.md`、`skills/novel-atlas/references/schema.md`、`scripts/batch_template.md`（源文件，≤14250 字节；副本由 `sync_skills.py` 生成，不手改）、`tests/test_important_review.py`（新增）、`sync_docs.py --write` 生成的 `skills/novel-atlas/references/cli-contract.md`、`VERSION` 升到 **4.57.0**（4.56.0 已被占用）、`CHANGELOG.md`（新增 `## 4.57.0 — 2026-12-31`）及 `sync_version.py --write` 同步的版本标记。不修改 `pipeline.py`；不动工作区里已有的无关未提交改动（`WORKFLOW.md` 删空表格、`bug.md` 追加 #98–#105、`.openidea/`），提交时只 stage 本次文件。
- 保持不变：`important` 字段契约与 lint/validate 校验口径、`brief.py` 现有 `pack / apply / show / profile-pack / profile-apply` 与 `targets --from-important` 行为、`bio_targets.json` schema 与“0 目标不覆盖”、`has_bio` 牌匾、merge 归并/主记录规则、`names.py` 泛称词表（归 feature #3）、抽样书 `output/fictional` 的现有产物（除非重跑 merge 且无 override 时应逐字节一致）。
- 主要风险：
  - 全书别名统计耗时随书长增长 → 先在蛊真人/凡人上实测，超过 10 秒再优化（如按章节文本缓存、跳过长别名等）。
  - `is_generic_alias` 漏掉类别词导致候选虚高 → 复核表展示名称贡献构成 + `别名主导` 红旗；最终由 agent/人复核，不自动标。
  - override id 因后续归并变化失效 → merge 记 `important_override_missing` 并终端提示；重新按正名 `--approve`。
  - `batch_template.md` 超 14250 字节门禁 → 替换式压缩同文件旧措辞，跑 `tests.test_batch_input_docs` 并核对源/副本同步后字节一致。
  - `merge_overrides.json` 被手改坏或非 list → merge 读取时若 `important` 不是字符串数组按现有风格直接报错退出（不静默忽略）；`--approve` 写回保留其它键。
  - 新增开关破坏现有 `targets --from-important` 测试 → `test_entity_briefs.py:674-694` 继续作为回归基线。
- 回滚：单次提交整体回滚；`merge_overrides.json` 的 `important` 键删除即退回批次判定；`--review` 只读无副作用；`bio_targets.json` 是派生文件，删除即恢复“不限制”。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 单元 / 契约（先红后绿） | 新增 `tests/test_important_review.py`（12 例），先跑确认因模块不存在报错（红）；实现后跑 `python -m unittest tests.test_important_review tests.test_entity_briefs tests.test_lint_batch_cli tests.test_batch_input_docs tests.test_contract_docs tests.test_docs_commands tests.test_design_docs tests.test_merge -q`；最终代码在 CI 环境变量下跑 `python -m unittest discover -s tests -v` | 全部断言通过（含 counting_names 过滤与去重、review_important 出现章并集/排序/红旗/top_n、override 并集/非法类型 SystemExit/无 override 不写 missing 键、`--approve` 原子性与失败不写、互斥参数退出码 2、`--review` 目录哈希 0 变化、真 merge 闭环）；`--from-important` 既有测试不变绿；文档与体积门禁通过 | 通过：先红确认（`ModuleNotFoundError: novel_atlas.briefs.importance`），实现后新增 12 例全过（4.3s）；目标回归组合全绿；全量 `Ran 1216 tests in 165.889s ... OK (skipped=2)`，`EXIT=0`；`batch_template.md` 源文件 14177 字节（≤14250 门禁，余量 73 字节） |
| CI 样例与生成块同步 | `sync_version.py --write` / `--check`（4.57.0）、`sync_docs.py --write` / `--check`、`sync_skills.py` / `--check`（扁平 `na_briefs_importance.py` 生成）；`validate.py --book output/fictional`、`build.py --book output/fictional --out .tmp/build-check-457`；`CI=true GITHUB_ACTIONS=true python scripts/release_check.py`；`output/fictional` 跑 `brief.py targets --review`（人读与 `--json`） | 生成块/版本/副本零漂移；发布预检通过；样例 validate/build 退出 0；无 `chapters/` 正文时 review 优雅提示并按关系度/检查点排序 | 通过：`sync_version --check` OK（4.57.0）、`sync_docs --check` OK（4 份一致）、`sync_skills --check` OK（缺 0·旧 0·余 0，指纹 dcc28c38420c）；样例 `validate.py` 通过（0 错误 2 警告）、`build.py` 成功；`release_check.py` 输出 `OK 发布前检查通过（4.57.0）`；`fictional` 无 `chapters/` 输出 `chapters_available=false`、明示「未找到 chapters/ 正文…按关系度/检查点排序」，未标候选首名「林云」（degree=12），「青云子」的别名「宗主」被正确标泛称剔除并带 `泛称别名被剔除` 红旗；skill 副本扁平 `brief.py targets --help` 正常列出三模式 |
| 真实书只读复核与临时副本闭环 | 三本真实书（凡人/蛊真人/遮天）只读跑 `--review --top 30 --json`（前后对书目录全部文件 sha256 做 tree digest 比对并计时）；`output/遮天` 整本复制到 `.tmp/important-e2e-zt` 跑闭环：基线 `merge.py` → `--review` 选无复合红旗候选（选中「周毅」）→ `targets --approve "周毅"` → `merge.py` → 连续再跑 `merge.py` 查幂等 → `targets --from-important` → 删除 `merge_overrides.json` 的 `important` 键后重跑 `merge.py` 验证撤回与 `merge-log` 无 missing 键 | 原书目录 0 字节改动、已标数保持当前值、洪亭与 小狐仙 信号符合事实、单本耗时 ≤10s；副本闭环生效、其它 override 键不变、merge 幂等、override 补标可撤回 | 通过：三本已标数 **15 / 23 / 9**，单本 `--review` 耗时 **1.45s / 1.45s / 0.27s**，三本书目录全部文件哈希前后 100% 一致；蛊真人 `marked` 含洪亭（`mentions=404`：`红莲魔尊 245 / 洪亭 152 / 红莲仙尊 7`，章数 144，无红旗），未标候选 Top 30 第 2 位命中 `小狐仙`（`mentions=3332`，`地灵 3064` 占 91.9%，带 `别名主导` 红旗，`top_names` 直接展示构成）；凡人候选里 `血光`、`元刹` 均带 `多别名/多合并 id` 红旗并暴露混入称呼（`血光圣祖`、`此魔` 等），已标 15 人中 10 人带提示红旗；副本基线 merge rc=0，approve 后其它键保留，重跑 merge 后目标 `e_82ed2b07` `important=true`、连续 merge 的 `atlas/entities.json` 逐字节幂等，`--from-important` 写出含该 id 的 `bio_targets.json`；删除 `important` override 重跑后 `merge-log.json` 不含 missing 键且非批次来源的补标被撤回 |
| 新装 skill 独立验证 | `pack_skill.py` 打包 zip 解压到干净目录，在无仓库 cwd 下用新装 skill 对干净样例副本跑 `brief.py targets --help`、`--review --json`，并在干净 mini 批次书目录上用新装 skill 的 `merge.py` 与 `brief.py` 跑 `merge → targets --approve 甲修 → merge → targets --from-important` | 新开关与新增扁平模块在分发包内独立可用、闭环全通 | 通过：zip 含 `scripts/na_briefs_importance.py` 与 `batch_template.md`；脱离仓库下 `help` 含三模式、`--review` 退出 0（`fictional` 副本 mode=review、候选 5）；mini 书 4 步闭环退出码全 0，`--from-important` 结果含 `e_jia`；zip 体积约 1976 KiB（<4 MiB 门禁） |

## 7. 决策记录

- 2026-12-31：用户要求对上一轮建议中的三项（文档口径 / 书级复核入口 / 回写机制）写 WIP 方案。已定约束（引用既有 ACTIVE 方案 `design/scripts/20261231-entity-importance.active.md`）：`important` 为布尔、四类 entities 可标、merge 任一为真、只 true 输出、`brief.py targets --from-important` 筛 character 写 `bio_targets.json`（0 目标退出 1 不覆盖）、lint/validate 只校验布尔；与首现简介完整性、`has_bio` 牌匾无关。
- 2026-12-31：feature(plan).md #3（分析阶段不写泛称别名）已于本会话登记为独立功能，本方案不实现词表扩充或存量别名清理。
- 2026-12-31：第 2 项关联曾登记为 `feature(plan).md` #3，当日已在 4.56.0 单独完成（分析期泛称别名提示与 catalog 过滤，未改词表），`feature(plan).md` #1–#3 随后清空；本方案非目标仍是不扩泛称词表与不清存量。
- 2026-12-31 grill 第 1 轮（4 问，用户全部选推荐项拍板，确认执行本 WIP）：
  1. **补标落点 → 写 `merge_overrides.json` 新键 `important`（merge 吸收）**。理由：书级人工结论集中一处、单文件原子写、不碰分散的 `out/batch-NN.json` 抽取产物、可重复执行；需重跑 `merge.py` 生效（命令明确提示，不自动跑 merge）。否掉：写最早批次 JSON 再 merge（多文件非原子、同名跨类易找错记录、改抽取产物）。同时确认 missing 失效保护（`summary.important_override_missing` 计数 + 顶层明细列表 + 终端提示，仅在有 `important` override 时写入以保证老书 merge-log 字节不变）与非字符串数组直接报错退出。
  2. **命令形态 → 复用 `brief.py targets` 互斥必选三选一（`--review` / `--approve` / `--from-important`）+ `--top N`（默认 30，仅配 `--review`）**。理由：不新增脚本/子命令，保持入口收敛，与目标角色名单管理语义相邻。否掉：新建独立脚本或独立子命令（入口膨胀）。
  3. **复核表定位 → 只出候选 + 红旗，不自动判 true、不自动写 `bio_targets.json`；默认排序「出现章数降序 > 提及次数 > 关系度」（无正文时章数与提及为 0，自然按关系度/检查点排序）**。理由：阈值不跨书通用，复合实体与类别词别名陷阱需 agent/人全书视角复核后 `--approve` 确认。否掉：按阈值自动补标（误标会被 merge 并集锁死无法撤回）。
  4. **统计别名口径 → 清洗现有泛称（`is_generic_alias`）+ 过短名称 + 撞其他实体正名的别名 + 静默去重，展示剔除原因、前 3 名称贡献（`top_names`）与六种红旗（含 `别名主导` ≥80%），不扩充 `names.py` 词表**。理由：既消除已知泛称与撞名双算，又能用贡献构成与红旗暴露「地灵」这类尚未进词表的类别词，而不越界改动影响 merge 并簇的词表。否掉：全量原始计数不清洗（虚高误导排序）；顺手扩 `names.py` 词表（改变老书 merge 归并产物、超出复核闭环范围）。
- 2026-12-31 事实对齐记录（方案定稿前已核实并写回正文，非新决策）：
  - 版本目标从 `4.56.0` 改为 **`4.57.0`**（4.56.0 已被 `424807e` 占用）；去掉对已清空 `feature(plan).md` #1/#3 编号的依赖。
  - 统计实现复用 `novel_atlas.merge.frequency` 的 `read_chapter_texts` + `count_name_mentions`（仓库现有 Aho-Corasick 与 `NameFreq`），`chapter_stats` 不再另写计数器；出现章数按名称章集合**并集**求 `len`。
  - `review_important` 行字段中 `clean_names`（原名像列表实为拼接串）定为结构化 `top_names` 数组 `[{"name","count"}]`，人读表格渲染成 `名称 次数 / 名称 次数`；`excluded_aliases` 为 `[{"alias","reason"}]`。merge `summary` 内只放数字计数、明细 id 放顶层（对齐现有 `summary` 全部数字、`split_failures` 等在顶层的布局）。
  - `--approve` 只解析 character（沿用 `resolve_character_refs` 与复核表范围一致）；merge 层 `important` override 本身不设 type 限制，手改 JSON 亦可写其它三类 id。
  - 工作区已有的无关未提交改动（`WORKFLOW.md` 删空表格、`bug.md` #98–#105、`.openidea/`）保持原样不 stage；因此也不改 `WORKFLOW.md`（其 `merge_overrides` 叙述行留待用户处理完该文件未提交改动后再补，核心契约源 `references/{analyze,brief,schema,cli-contract}.md` 全部同步）。
- 2026-12-31 执行验证补充（实测事实回写）：
  - 复用 `merge.frequency` Aho-Corasick 后单本 `--review` 实测 **1.45s / 1.45s / 0.27s**（远低于 10s 目标）；三本原书目录全文件 sha256 前后一致，零写入。
  - 蛊真人洪亭因前期已补标，出现在 `marked` 段（mentions 按 merge 正文清洗口径实测 404，与静态估计 406 差 2 次为 `read_chapter_texts` 滤行差异，属预期口径统一）；`小狐仙` 在未标候选第 2 位被「别名主导」红旗准确捕获；凡人 `血光`/`元刹` 的复合实体信号被 `多别名/多合并 id` 红旗与 `top_names` 暴露。
  - 边界确认（严格按用户 Q1 拍板的只增白名单语义）：`--approve` / override `important` 只并 `true` 不设 `false` 覆盖；override 补标可通过删除 `merge_overrides.json` 中对应 id 重跑 merge 撤回（已在真实书副本实测），而抽取批次本身标了 `important: true` 的早期误标仍需按批次流程修正批次（本方案非目标不含自动撤回批次 true）。
  - 无关工作区改动保护：`WORKFLOW.md`（删空表格）、`bug.md`（#98–#105）、`.openidea/` 全程未改动、未 stage；`WORKFLOW.md` 第 317 行 `merge_overrides` 键清单叙述留待用户处理完其未提交改动后顺手补上 `important`（references 四份核心契约源与生成块已全部同步）。
