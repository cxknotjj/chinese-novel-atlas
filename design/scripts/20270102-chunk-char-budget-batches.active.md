# 切批支持字数预算：可选参数，默认仍是每批 10 章，批界只落在章节边界

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2027-01-02 |
| 所属模块 | scripts |
| 需求来源 | GitHub issue #3（james83842）；用户 2027-01-02 审核并定稿 |

## 1. 原始诉求

> 场景：一本 94 章、单章约 9,300 字的完本小说（本地 v4.36.0）。
>
> 问题：默认 10 章一批，单批约 9.3 万字，超出抽取模型的舒适上下文，单批输出也容易被截断或压缩细节。
>
> 实际做法：改成 2 章一批、共 47 批、4–6 路并行，约 15 分钟跑完，校验通过。
>
> 建议：切批支持字数预算，例如每批 2–3 万字，章数作为上限而不是固定值；长章书自动少装几章，短章书照常多装。chunk-meta 里记下实际用的预算，方便扩章重切时复用同一口径。
> —— GitHub issue #3，james83842，2027-01-02

> 这个可行，我之前测试的小说每章只有3000字左右，所以没考虑到这方面，晚上加一下。
>
> 不过切批最好是按章节来，因为章节之间天然就有剧情之间的隔离，按照字数分批剧情上可能会出现截然而止的情况。
> —— 用户在 issue 下的回复，2027-01-02

补充背景：issue 由外部用户提报，修复走 PR，正文关联 `Fixes #3`（用户 2027-01-02 认可）。提报人的建议和用户的约束不冲突——预算只决定一批装几个**整章**，批界本来就落在章节边界。已知事实：长章书的单批确实过大，而他「2 章一批」的绕法在当前版本已经被首现简介校验挡住（见第 3 节）。

## 2. 目标与边界

**最终口径**

- `chunk.py` 新增两个可选参数：
  - `--batch-chars N`：每批正文最多 N 个非空白字符，默认 `0` 即不限；负数按用法错误退出 2。
  - `--batch-chapters N`：每批最多章数，默认 `10`，最小 `1`；0、负数或非整数按用法错误退出 2。
- 批里只装**整章**，批界只落在章节边界。两个值都写进 `chunk-meta.json` 的 `chunk_params`（`batch_chapters`、`batch_chars`），划分由这两条加章表现算。扩章重切带同样的参数即得到同一划分（已切的批不变，只有末批可能吃进新章）。
- **默认不设预算（`batch_chars = 0`）、章数上限 10**：不加参数时，`chapters/` 与 `chapters-batch/` 的产物与现在逐字节一致（所有书，含 `--limit` / `--range` 截取）。`chunk-meta.json` 的 `chunk_params` 固定多出 `batch_chapters: 10`、`batch_chars: 0` 两个键；终端与 `--json` 只在触发下面两条警告时多内容。
- **默认模式超长警告**：不设预算、且有批次正文超过 `80,000` 字符时给一条警告（终端一行，并进 `--json` 的 `warnings`），建议加 `--batch-chars` 重切；只警告，不改默认批宽。
- **预算模式单章提示**：设了预算（`batch_chars > 0`）、且某一章正文长于批次预算只能独占一批时，`chunk.py` 给一条提示（终端一行，并进 `--json` 的 `warnings`）：这是任何预算都解决不了的情况，多半是章节识别有问题。批界不切章，它只能独占一批，而这一批仍然超预算（例如预算 30,000 而某一章有 45,000 字）。设了预算后不再出现默认模式的 80,000 警告。
- **单一划分**：所有「批号 ↔ 章段」的读方按同一划分走——`lint`（首现简介、提及坐标、缺失首现简介）、`brief_batches` 的首现简介归批、`catalog` 的相关性窗口、`attrs_rules` 的兜底、`merge` 的待抽批次；`merge/pipeline.py` 的内联写法删掉。
- **文档**：依赖固定批宽的规则句（「每批 10 章」「本批 10 章内」）改成与批宽无关的说法；`README.md` 与 `analyze.md` 写明长章书可以加参数；`cli-contract.md` 的生成块随参数更新。

**必须保持的不变量**

- 一章不会被切开；批号从 1 连续；`chapters-batch/batch-NN.txt` 与 `out/batch-NN.json` 同号同章段。
- 批号编法只由参数决定：
  - `batch_chars = 0` 时按全书章号算，`(章号 − 1) // batch_chapters + 1`；不加参数即与现在完全相同（含 `--range` 截取时仍是 `--range ch50-` → batch-05）。
  - `batch_chars > 0` 时按保留下来的章从 1 顺序编；`--range ch50-` 从 batch-01 起（第 5 节风险 7）。
- 旧 `chunk-meta.json` 缺 `chunk_params`、或 `chunk_params` 缺某个键时，缺的部分按默认值（`batch_chapters: 10`、`batch_chars: 0`）算。

**非目标**

- 不加 `--batch-size`：章数上限的参数名是 `--batch-chapters`，`size` 看不出是章数还是字数。
- 默认不设预算（用户 2027-01-02：「我就留个机制，使用不使用由他们决定」）；超过 80,000 字只警告，不替用户改批宽。
- 不在 `chunk-meta.json` 另存批次表：规则记在 `chunk_params`，划分只在 `batches.py` 算。
- 不做「批宽不变、批内分次抽取」之类的替代方案。
- 不改 `--limit` / `--range` / `--min-chars` / `--mode` 的语义。
- 不处理与批次无关的「10 章」：爽点间隔的起点基准、阅读进度的 ±10 章。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| 长章书的单批确实过大 | 探针 [1]：94 章 × 9,280 字的合成书跑 `chunk.py`，得 10 个批次原文，9 个是 92,800 字、末批 37,120 字 | issue 属实 |
| 「每批 10 章」的换算集中在一处 | `novel_atlas/batches.py:9-21` 的 `BATCH_CHAPTERS`、`batch_range`、`batch_of_chapter`；`docs/ARCHITECTURE.md` §4 列为单点真相 | 改划分只需动这一处的算法 |
| 但读方有 6 处各算章段 | `lint.py:749`（`check_mentions` 的 `in_batch`）、`lint.py:941`（`check_brief_batch`）与 `lint.py:901`/`1019` 的 `brief_targets_for`、`brief_batches.py:101`（`group_brief_targets`）、`catalog.py:82`（`_window`）、`attrs_rules.py:158`（`_batch_ch_range` 兜底）、`merge/pipeline.py:83-95` | 前 5 处调 `batches.py`，传参时接上划分即可 |
| `merge/pipeline.py` 有第二份实现 | 内联 `range(0, len(all_ch), 10)` 按章表**位置**切片，和 `batch_of_chapter` 按章号取整不是同一算法；章号连续时结果相同，有被 `--min-chars` 跳过的章时两者会错开（`chapters-batch/` 按章号、`progress.json` 的待抽行按位置） | 改用 `plan_of(cm)`，删掉第二份实现；无跳章的书结果不变 |
| 没有第三份「每批多少章」 | 全仓库搜 `// 10`、`* 10`、`range(…, 10)` 和 50 章窗口：除 `batches.py` 和上面那处内联写法，没有别的实现；`brief.py` 的 50 章窗口（`--window`）是人物生平检查点的独立参数，不由批次推出 | 读方清单是全的，收口到一处就够 |
| 提报人的绕法在当前版本走不通 | 探针 [2]：4 章的书按 2 章一批写批次和 briefs，`lint_batch --all` 报 2 个 error——`briefs-01.json` 的 `brief_missing_checkpoint`（首现于第 3 章的人物被按固定规则归到第 1 批）、`briefs-02.json` 的 `brief_out_of_batch`（「ch=3 不在 batch-2 章段 11–20 内」）；`merge` 随之拒绝 | 4.36.0 没有首现简介校验，所以他当时能过；现在的版本对长章书没有可用解法 |
| chunk-meta.json 只在切分结束时生成 | 全仓库只有 `chunk.py:106` 调 `save_meta`（`write.py:250`，原子写），每次成功切分后整份重写；一章都没写出就不落盘、旧文件原样保留；lint、merge、validate 等只读 | 「这本书怎么分章、怎么分批」要在这里写全，下游没有第二个写入点 |
| 预算的记录位是现成的 | `chunking/write.py:19-28` 的 `CHUNK_PARAMS` 与 `build_meta` 写出的 `chunk_params`，注释写明「扩章时用同一口径重切」；`tests/test_chunk_legado.py:173` 保证新参数必须登记；目前没有脚本读回 `chunk_params` | 两个新参数登记进 `CHUNK_PARAMS` 就自动被记录，满足「chunk-meta 记下预算」，也把「按章分批」写明 |
| 旧书可能整个 `chunk_params` 都缺 | `output/遮天/chunk-meta.json` 没有 `chunk_params` 键；凡人、蛊真人有旧的四键 | `plan_of` 对缺键与缺整块都按默认值算 |
| 读方拿得到 chunk-meta | `lint_batch.py:136-137` 的 `meta` 就是整份 chunk-meta，已传给 `check_mentions` / `check_brief_batch`；`merge/pipeline.py:121-122` 有 `cm`；`catalog`、`attrs_rules` 的调用方都有书目录或 `cm` | 接划分不用新增参数来源 |
| 「装整章、超预算封批」能复现提报人的结果 | 对照脚本 `Temp\zcode_issue3_plan_demo.py`：预算 20,000 → 47 批 × 2 章（与提报人手工结果相同）；30,000 → 32 批 × 3 章；80,000 → 12 批 × 最多 8 章 | 规则可行 |
| 预算只对长章书生效 | `Temp\zcode_issue3_default80k.py`：即使预算取 80,000，凡人修仙传（2,443 章）、蛊真人（2,283 章）、遮天（100 章）的划分也与固定 10 章逐批相同（10 章合计最大 37,690） | 预算只对章均超过「预算 ÷ 10」的书生效 |
| `--range chNN-` 不是「接着切」 | 探针 `Temp\zcode_issue3_range_probe.py`：在已切好的 94 章书上跑 `--range ch50-`，`chapters/` 从 94 章变成 45 章、`chunk-meta.json` 只剩 ch50 起；再 lint 前边的 batch-01 报 4 个 error（`chapters[].ch=1 不在 chunk-meta 的章段内`、`找不到章节文件 chapters/ch-0001.txt`）。`WORKFLOW.md:91` 写的扩章做法是读 `chunk_params`、把 `limit` 改成新的累计章数后重切整本 | 续切走的是「从头重切、旧批次跳过」，不是从中间切；批号按参数顺序编在这条路上是稳定的 |
| 文档里依赖固定批宽的规则句约 25 处 | `analyze.md`（47、57、73、216–217、222、225、238、415）、`brief.md`（18、28、51–52）、`contracts.py`（51、148、201，生成进 `schema.md`）、`batch_template.md`（4、79、80）、`WORKFLOW.md`（70、78、91–98、106、194、226、260、266）、`README.md`（45、179、185）、`book.py:17`、`catalog.py:5` | 都要改成不依赖固定批宽的说法 |
| 文档现在明说批次边界不是脚本参数 | `analyze.md:415`：「批次边界与续跑不是脚本参数……不要把不存在的 `--batch-size`」 | 改成「批宽由 `chunk.py` 的 `--batch-chapters` / `--batch-chars` 定；续跑仍不是脚本参数；也没有 `--batch-size`」 |

探针：`C:/Users/23220/AppData/Local/Temp/zcode_issue3_probe.py`（[1] 长章书切批、[2] 两章一批过 lint 与 merge）。

事实与推断：没有待证伪的假设。

## 4. 方案

1. **`novel_atlas/batches.py`——唯一会算划分的地方。**
   - 新增常量 `BATCH_CHARS_WARN = 80000`：默认模式下批次正文的警告线，与 `BATCH_CHAPTERS` 并列，终端文案和文档都从它取。
   - 新增 `build_plan(records, batch_chars=0, batch_chapters=BATCH_CHAPTERS)` 返回 `BatchPlan`，入参 `records` 为带 `ch`、`words` 的章节记录（`chunk-meta.chapters` 同形；`words` 即正文非空白字符数）：
     - `batch_chars = 0`：按公式 `(ch − 1) // batch_chapters + 1` 归批，批内取实际章的最小/最大章号为起止、`words` 求和。
     - `batch_chars > 0`：按章序贪心装整章——「已到章数上限」或「再装下一整章就超过预算」时封批；单章 `words` 超过批次预算时独占一批（该批字数仍大于预算）；批号从 1 顺序编。
     - 属性：`batches` 为按批号排列的 `[(起章, 止章, 字数)]`（无章节为空表）；`range(index)`：`batch_chars = 0` 时按公式 `(index − 1) * batch_chapters + 1, index * batch_chapters`（与现在的 `batch_range` 同形），`batch_chars > 0` 时查 `batches`，该批号不存在返回 `None`；`of_chapter(ch)`：`batch_chars = 0` 时按公式，`batch_chars > 0` 时按批的起止章号查，落在任何批之外返回 `None`。
   - 新增 `plan_of(meta)`：从 chunk-meta 文档取 `chapters`、`chunk_params.batch_chars`（缺键按 0）和 `chunk_params.batch_chapters`（缺键按 10）；`chunk_params` 整块缺失也按这两个默认值，返回 `build_plan(...)` 得到的 `BatchPlan`。
   - `batch_range(index, meta=None)`、`batch_of_chapter(ch, meta=None)` 加可选的 `meta`：不传就是现在的固定 10 章公式；传了走 `plan_of(meta)`。逐条调用的地方（首现简介归批、attrs 兜底）先取一次 `plan_of` / `BatchPlan` 再查表，不每条重建。
   - 续切走「从头重切」，划分是前缀稳定的：94 章、预算 30,000 得 32 批；追加到 100 章后带同样的参数重切，前 31 批（ch1–93）不变，batch-32 从 ch94 变成 ch94–96，新增 batch-33（ch97–99）、batch-34（ch100）。旧批号不漂移，新批接着编。

2. **`chunking/write.py` 与 `chunk.py`。**
   - `chunk.py` 加两个参数并校验：`--batch-chars`（整数，默认 0，负数 `ap.error` 退出 2）、`--batch-chapters`（整数，默认 `BATCH_CHAPTERS` = 10，最小 1，否则 `ap.error` 退出 2）。两个都登记进 `CHUNK_PARAMS`，`build_chunk_params` 照抄进 `chunk_params`，没有特例：

     ```python
     # novel_atlas/chunking/write.py
     CHUNK_PARAMS = (
         ("limit", "limit", 0),
         ("range", "chapter_range", ""),
         ("min_chars", "min_chars", 300),
         ("forced_mode", "mode", ""),
         ("batch_chapters", "batch_chapters", BATCH_CHAPTERS),   # 新增：--batch-chapters
         ("batch_chars", "batch_chars", 0),                      # 新增：--batch-chars
     )
     ```

     每次跑 `chunk.py`，`main()` 把解析到的参数放进 `ctx`，`build_meta` 组装整份 chunk-meta，`save_meta` 原子重写整个文件；同一次运行里 `write_batch_texts` 用同一组参数经 `build_plan(records, ...)` 划分。写进去的值就是命令行的值：两个都不传 → `10` 和 `0`；`--batch-chapters 20` → `20`；`--batch-chars 30000` → `30000`。重切时不带参数会被默认值覆盖，所以要带同样的值。默认写出来是：

     ```json
     "chunk_params": {
       "limit": 0, "range": "", "min_chars": 300, "forced_mode": "",
       "batch_chapters": 10,
       "batch_chars": 0
     }
     ```

   - `write_batch_texts(work_dir, records, batch_chars=0, batch_chapters=BATCH_CHAPTERS)` 按 `build_plan` 分组写出 `batch-NN.txt`；不加参数时文件内容与现在逐字节一致。
   - 终端「批次原文」行三种文案：
     - 默认（`batch_chars = 0` 且 `batch_chapters = 10`）：保持现在的「每批 10 章合并」；
     - 只改了章数（`batch_chars = 0`）：`每批 ≤N 章合并，最大 X 字`；
     - 设了预算（`batch_chars > 0`）：`每批 ≤N 章且 ≤M 字合并，最大 X 字`。
   - 默认模式的超长警告：`batch_chars = 0`、且有批次正文超过 `BATCH_CHARS_WARN` 时，终端多一行「⚠ N 个批次超过 80,000 字（最大 X 字）：抽取时容易超出模型上下文，可加 `--batch-chars 30000` 重切（批界仍在章节边界）」，并进 `--json` 的 `warnings`。提报人的书会报 9 个批次、最大 92,800 字；用户本机各书最大 37,690，不会触发。
   - 单章长于批次预算提示：`batch_chars > 0`、且某一章 `words > batch_chars` 独占一批时，终端多一行「⚠ ch N 单章 X 字，超过每批预算 Y，已独占一批（批界不切章）；原文章节识别有误可用 `--mode` 重切」，并进 `--json` 的 `warnings`。
   - `--json` 固定新增两个字段：`batch_chars`（生效的预算，默认 0）、`max_batch_chars`（划分里最大批次正文，无章节时 0）；原有字段不变。`--quiet` 时两条警告与现有告警一样打到 stderr。

3. **读方接上划分。**
   - `lint.py`：`check_mentions` 与 `check_brief_batch` 的 `rng` 改调 `batch_range(batch_index, meta)`；`check_brief_missing(entries, batch_index, records=None, meta=None)` 与 `check_brief_batch` 里的 `brief_targets_for` 传 `meta`。
   - `brief_batches.py`：`group_brief_targets(entries, meta=None)`、`brief_targets(batches, meta=None)`、`brief_targets_for(entries, batch_index, meta=None)`；`lint_batch.py` 与 `merge/pipeline.py` 传各自的 `meta` / `cm`。
   - `catalog.py`：`_window(before, for_batch="", chapters="", book=None)` 在 `book` 给定时读 `chunk-meta.json` 并调 `batch_range(index, meta)`（预算模式下批号不在计划里返回 `None`，不排序）；`_render` / `build` / `build_with_index` / `main` 传入 `book`；`book=None` 保持旧公式。
   - `attrs_rules.py`：`_batch_ch_range(name, batch, meta=None)`、`derive_attrs_by_ch(..., meta=None)`、`attach_attrs_by_ch(..., meta=None)`；`merge/pipeline.py` 传 `cm`。
   - `merge/pipeline.py`：`_write_progress` 的待抽批次改用 `plan_of(cm).batches`（每个 `(起章, 止章, 字数)` 对应批号 1..N，`ch_range` 取 `[起章, 止章]`，任一章已在 `covered` 就跳过），删掉 `range(0, len(all_ch), 10)` 的内联实现。

4. **文档。** 规则句改成「本批章段内」等不依赖批宽的说法（位置见第 3 节）。
   - `analyze.md`：第 3 步分章处补两个参数用法——默认每批最多 10 章、不限字数；长章书想减小单批上下文就加 `--batch-chars 30000`（或 `--batch-chapters 5`），见到 `chunk.py` 的超长警告就照做；`chunk_params` 说明改为六个键（`limit` / `range` / `min_chars` / `forced_mode` / `batch_chapters` / `batch_chars`），扩章重切照 `chunk_params` 带同样的参数，换参数等于全书重抽，末批可能吃进新章要重抽；415 段改为「批宽由 `chunk.py` 的 `--batch-chapters` / `--batch-chars` 定，续跑不是脚本参数；这两个参数只属于 `chunk.py`，也没有 `--batch-size`」；4 位补零/拼接目录行写「按批宽合并」，不再写死 10 章。
   - `brief.md`、`batch_template.md`（`scripts/batch_template.md`，改完由 `sync_skills.py` 复制）：每批 10 章、本批 10 章内、首现批次 10 章内 → 本批章段内 / 本批原文内。
   - `WORKFLOW.md`：70、78、91–98（六个键 + 两个新参数用法）、106、194、226、260、266 改为不依赖固定批宽；`README.md` 45、179、185 与 `book.py:17`、`catalog.py:5` 同步，`README.md`「单批规模」补一句「长章书可加 `--batch-chars` 按字数少装几章」。
   - `contracts.py` 51、148、201 的批次粒度表述同步（生成进 `schema.md`）；`sync_docs.py --write` 更新 `schema.md` 与 `cli-contract.md` 的生成块。
   - `catalog.py` 文档（`analyze.md`）补风险 6/7 的说明：批宽不齐时 `--before batch-NN` 指到还没切出的批没有章段窗口（需要时用 `--chapters`）；用预算又用 `--range` 从中间切时批号从 01 起。

5. **版本与分发。** `VERSION` 升 4.65.0、写 `CHANGELOG.md`（升级注意：回退到旧版后，用过 `--batch-chars` 或改过 `--batch-chapters` 的书不能继续用）；`sync_version.py --write`、`sync_skills.py --write` 同步副本，最后 `--check`。

6. **分支与 PR。** 分支 `feat/issue-3-batch-chars`，从当前 `master` 拉，PR 正文写 `Fixes #3`。推送与开 PR 需用户当次明确同意后执行（AGENTS.md 的 Git 约定）。

### 关键决策

| 决策点 | 最终选择 | 理由 | 放弃项 |
|---|---|---|---|
| 默认行为 | **默认每批最多 10 章、不限字数（`--batch-chars` 默认 0）；有批次超过 80,000 字时给警告**（用户 2027-01-02：「我就留个机制，使用不使用由他们决定」「默认情况下一个批次大于 80000 就给个警告」） | 不加参数时章节与批次原文逐字节一致，没有任何人的既有流程被改变；长章书用户能从警告知道有这个参数 | 默认 80,000（已撤回）；默认 30,000（约 3,000 字 / 章的书也会出现 9 章的批）；默认不限且不警告；警告线 50,000 |
| 参数 | **`--batch-chars N`**（每批正文的非空白字符数上限，默认 0 即不限，负数退出 2）和 **`--batch-chapters N`**（每批最多章数，默认 10，最小 1，否则退出 2） | 与 `--min-chars`、chunk-meta 的 `words` 同口径；两个值都走「命令行 → chunk_params」，没有特例；现有的一致性测试原样适用 | 用万字做单位；叫 `--batch-size`（看不出是章数还是字数，`analyze.md` 已警告 agent 别把它传给别的脚本）；章数不开放、固定 10 |
| 真相来源 | **分批规则的两条写进 `chunk_params`（`batch_chapters`、`batch_chars`），划分在 `batches.py` 现算**（用户 2027-01-02 审核后定：「让一个批次多少章拥有一个唯一事实」） | 一个真相，没有「存的表」和「参数」打架的问题；打开 chunk-meta 就能看到这本书怎么分批；满足 issue「chunk-meta 记下预算」 | 只记 `batch_chars`、章数留在代码常量里；另起一个顶层键（同一个数在文件里出现两处）；chunk-meta 另存一份批次表（改了预算没重跑就不一致） |
| 旧书缺键 | `chunk-meta.json` 缺 `chunk_params` 或缺键时按默认（10 章、不限字数）算（用户 2027-01-02 确认） | 缺键的取值就是默认值，旧书重切不带参数也与现在一致 | 缺键按别的预算 |
| 批号 | **`batch_chars > 0` 时按保留下来的章从 1 顺序编；`batch_chars = 0` 时按全书章号公式算** | 批宽不齐时没法按章号反推；编法只取决于参数，追加几章也不会全书重新编号；默认与现在一致 | 按数据是否均匀切换编法（追加几章就可能全书重新编号）；预算不允许和 `--range` 同用 |
| 装批规则 | 整章贪心：到章数上限或再装一章就超预算时封批；单章长于批次预算独占一批 | 批界只在章节边界（用户在 issue 里的约束）；对照脚本复现了提报人的 47 批 | 在章节中间切 |
| 提示 | 两条，都进终端和 `--json` 的 `warnings`：① 默认模式下有批次超过 80,000 字时警告（`warnings`）；② 设了预算、且单章正文长于批次预算独占一批时提示（用户 2027-01-02 确认）；`--json` 固定新增 `batch_chars`、`max_batch_chars` | ① 让长章书用户知道有这个参数；② 任何预算都解决不了的情况，多半是章节识别有问题 | 默认模式下不提示；警告线 50,000；只打终端不进 `--json` |
| 版本与分支 | 升 4.65.0、写 CHANGELOG；分支 `feat/issue-3-batch-chars`（用户 2027-01-02 确认） | 新增 CLI 参数、用户可感知；AGENTS.md 要求同步版本与文档；PR 关联 `Fixes #3` | 只用 commit 记录 |

## 5. 影响范围、风险与回滚

- 影响：`batches.py`、`chunking/write.py`、`chunk.py`、`lint.py`、`brief_batches.py`、`catalog.py`、`attrs_rules.py`、`merge/pipeline.py`；文档 `analyze.md`、`brief.md`、`batch_template.md`、`WORKFLOW.md`、`README.md`、`contracts.py`（生成进 `schema.md`）、`cli-contract.md`；`tests/`；`skills/novel-atlas/` 副本；`VERSION`、`CHANGELOG.md`。
- 保持不变（不加参数时）：`chapters/` 与 `chapters-batch/` 的产物逐字节一致；`chunk-meta.json` 的 `chunk_params` 只多 `batch_chapters`、`batch_chars` 两个键（旧书重切时补齐六键）；无跳章书的 lint 结果、`progress.json`、catalog 窗口不变；`--json` 的现有字段不变（新增 `batch_chars` / `max_batch_chars`）；旧书（缺键或缺整块）的划分不变；`--limit` / `--range` / `--min-chars` / `--mode` 的语义不变；merge 的其余逻辑不变；与批次无关的「10 章」不变。
- 唯一预期的行为修正：有被 `--min-chars` 跳过的章的书，`merge` 生成 `progress.json` 待抽行的章段以前按章表位置切片、和 `chapters-batch/` 的章号归批错开；改用 `plan_of(cm)` 后与 `chapters-batch/` 同口径（用户本机三本书均无跳章，产物不变）。
- 主要风险：
  1. 用了参数后，重切时换了参数，或既有章文的字数变了 → 划分全变，旧批次文件错位 → 靠 lint 的 `brief_out_of_batch` 和 `progress.json` 的章段对不上来发现 → `analyze.md` 写明「重切带同样的参数；换参数等于全书重抽」。
  2. 预算生效时末批更容易吃进新章（没到预算就继续装）→ 重切后已抽的末批章段变了 → 与现在「章号完全对得上才跳过」是同一条规则（`analyze.md:231`），在预算说明里点明末批要重抽。
  3. 漏接划分的读方会静默按 10 章算 → 第 6 节给每个读方各列一条预算模式的契约测试；`merge/pipeline.py` 的内联实现删掉。
  4. 设了预算后某一章长于批次预算（多半是章节识别把几章并成了一章）→ 独占一批，单批上下文仍然过大 → 单章长于批次预算提示 → 用 `--mode` 重切。
  5. `batch_template.md` 有 15,000 字节上限（现 13,701）→ 改完实测。
  6. 批宽不齐时 `catalog.py --before batch-NN` 指到还没切出的批 → 没有章段窗口，相关度排序退回原顺序 → 文档注明需要时用 `--chapters`。
  7. 主动用预算、又用 `--range` 从中间开始切一本新书时，批号从 01 起（`--range ch50-` 在默认模式下现在是 batch-05）→ 已有的批次文件对不上号 → 切完一眼能看出来（`chapters-batch/` 从 batch-01 起）→ 文档写明这种情况。续切不受影响（走从头重切，旧批号不变）。
  8. 默认不限，长章书用户可能不知道有这个参数 → 有批次超过 80,000 字时警告兜底（提报人的书 9 个批次都会触发）→ 靠 `README.md`、`analyze.md` 和这条警告 → 用户已接受（「使用不使用由他们决定」）。
- 回滚：代码按 PR 整体 revert；旧版不读 `chunk_params` 的内容，多出的键被忽略；但用过 `--batch-chars` 或改过 `--batch-chapters` 的书回退后不能继续用（旧版按 10 章算会错位），写进升级注意。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 单元 · 划分 | 纯函数测 `build_plan` / `plan_of`：预算 0（默认 10 章）；`--batch-chapters` 取 5；缺 `chunk_params` 整块与缺 `batch_chars` 键的旧 chunk-meta；预算 20,000、30,000、80,000 在 94 × 9,280 字上；单章长于批次预算；`--range` 截取；批号查表 | 预算 0 与旧 chunk-meta 和现在的 `batch_range` / `batch_of_chapter` 逐项相同；`--batch-chapters 5` 得每批 5 章、按章号公式；20,000 得 47 批 × 2 章，30,000 得 32 批，80,000 得 12 批（最多 8 章）；单章长于批次预算独占一批；`batch_chars > 0` 时截取后从 batch-01 起，`batch_chars = 0` 时 `--range ch50-` 仍是 batch-05；预算模式下不存在的批号 `range` 为 `None`、批外章号 `of_chapter` 为 `None` | 通过：`tests/test_batch_text.py::BatchPlanTest` 7 例 |
| 命令行 · chunk | `tests/test_batch_text.py` 加预算与上限用例；`tests/test_chunk_legado.py` 的默认值断言与 `CHUNK_PARAMS` 一致性测试先红后绿 | 小章书不带参数时 `chapters/`、`chapters-batch/` 与现在逐字节相同；带 `--batch-chars` 或 `--batch-chapters` 时文件数与各批章段符合划分，正文与单章文件一致；`chunk_params` 六个键，默认 `batch_chapters: 10`、`batch_chars: 0`；`--batch-chars 30000` 记录为 30000；`--batch-chapters 0` 与 `--batch-chars -1` 退出码 2；默认模式文案不变，只改章数 / 设预算时终端「批次原文」行按第 4 节三种文案 | 通过：`ChunkBudgetCliTest` 4 例；`test_chunk_legado` 默认期望先红后绿，六键断言全过 |
| 命令行 · 提示 | ① 94 × 9,280 字的书不带参数跑 `chunk.py`，再带 `--json` 跑；② 设小预算、造一章正文长于批次预算的书跑；③ 正常书（10 章合计 3 万多）对照 | ① 终端有「9 个批次超过 80,000 字」的警告，`--json` 的 `warnings` 含同一句；② 终端有「单章长于批次预算」那一行，并进 `warnings`；③ 两种提示都没有，终端输出与现在逐字节相同；① 的书设了预算后不再出现 80,000 警告；`--json` 固定带 `batch_chars`（生效预算）与 `max_batch_chars`（最大批次字数） | 通过：`ChunkBatchWarningTest` 3 例 |
| 读方契约 | 最小书用 `--batch-chapters 2` 切出（正好是探针 [2] 的 2 章一批），再用 `--batch-chars` 切一份：`lint_batch --all`、`catalog.py`、`merge.py`；另在章段外放一个 `ch`；再造一本用 `--min-chars` 跳过一章的书查 `progress.json` | 探针 [2] 的 2 个 error 消失；章段外的 `ch` 仍报 `brief_out_of_batch`；提及坐标按划分判定；`brief_missing_checkpoint` 归到正确的批；`catalog._window` 与 `progress.json` 的待抽批次按划分（含跳章书与 `chapters-batch/` 同号同章段）；`attrs_by_ch` 的兜底章段按划分 | 通过：`tests/test_batch_plan_readers.py` 12 例（brief_batches / lint / catalog / attrs_rules / progress 11 例 + 4 章小书按 2 章一批走 `lint_batch --all` / `catalog` / `merge` 端到端 1 例） |
| 真实书回归 | 本机 `output/*` 各书：按现有 chunk-meta（凡人/蛊真人的四键、遮天缺整块）与记录了默认值的 chunk-meta 各算一次 `plan_of`；默认划分下各批的字数；在临时副本上跑 `merge.py`、`catalog.py`、`lint_batch.py --all` | 两种 meta 都与固定映射逐批相同；没有一批超过 80,000 字（不会触发警告）；`progress.json`、catalog 输出、lint 结果与改前一致 | 通过：三书两种 meta 的划分与固定公式逐批一致，最大批次 31,409 / 37,690 / 33,850 字；临时副本 merge：遮天、蛊真人 atlas 与 progress 逐字节一致（merge-log 仅多 4.64.0 既有的 alias_merges 字段），凡人用 `--allow-lint-errors` 通过（116 条既有 lint error 与 atlas 差异来自 4.64.0 已记的批次数据修正，非本次）；catalog 窗口由单元断言同值保证 |
| 文档与分发 | `tests/test_batch_input_docs.py`（模板 ≤ 15,000 字节）；`sync_docs.py --check`；`sync_skills.py --check`；`sync_version.py --check` | 全绿 | 通过：模板 13,713 字节；四份文档生成块与副本一致；`release_check.py` 4.65.0 通过 |
| 全量门禁 | `.venv/Scripts/python.exe -m unittest discover -s tests`；样例 `validate.py` / `build.py`；`release_check.py` | 全绿 | 通过：1316 项 OK（1 skipped）；样例 validate / build / anomalies / levels 均退出 0；上一提交遗留的 bug #97 台账门禁已单独提交修正 |
| 重装验证 | 按 AGENTS.md：`pack_skill.py` → 解压到 Temp 空目录跑 `chunk.py`（带与不带两个参数）、`validate.py`、`merge.py` → 更新用户级安装 | 包内脚本行为与仓库脚本一致 | 通过：打包 166 个文件解压到临时目录，默认 / `--batch-chars 2500` / `--batch-chapters 5` 分批分别为 1 / 4 / 2 个文件，merge 与 validate 退出 0；用户级 `~/.workbuddy/skills/novel-atlas` 已同步到 4.65.0 |

## 7. 决策记录

最终口径均于 2027-01-02 由用户审核确认：

- **默认行为**：每批最多 10 章（`batch_chapters` 默认 10），不设字数预算（`batch_chars` 默认 0）；默认模式有批次超过 80,000 字时给警告。依据用户原话：「我就留个机制，使用不使用由他们决定」「默认情况下一个批次大于 80000 就给个警告」；「使用的时候怎么修改每批章节数」→ 加 `--batch-chapters N`（默认 10，最小 1）。
- **参数**：`--batch-chars N`（每批正文非空白字符上限，默认 0 即不限）与 `--batch-chapters N`（每批最多章数，默认 10）；命名、口径与 `--min-chars` 一致。拒绝 `--batch-size`（看不出是章数还是字数）与万字单位。
- **单一真相**：分批规则的两条（`batch_chapters`、`batch_chars`）都写进 `chunk_params`，不另存批次表；划分只在 `novel_atlas/batches.py` 算，六个读方（lint 两处 + `check_brief_missing`、`brief_batches`、`catalog`、`attrs_rules`、`merge`）全部改走它，`merge/pipeline.py` 的内联写法删掉。
- **旧书缺键**：缺键（或缺整个 `chunk_params`）一律按默认值 10 章、不限字数算。
- **批号**：`batch_chars > 0` 时按保留下来的章从 1 顺序编；`batch_chars = 0` 时按全书章号公式算。续切走从头重切，前缀稳定。
- **装批规则**：整章贪心，到章数上限或再装一章就超预算时封批；单章长于批次预算独占一批；批界不切章。
- **提示**：两条都进终端与 `--json` 的 `warnings`：① 默认模式有批次超过 80,000 字；② 设了预算且单章正文长于批次预算独占一批。`--json` 固定新增 `batch_chars`、`max_batch_chars`。
- **版本与分支**：升 4.65.0（新增 CLI 参数、用户可感知；写 CHANGELOG 与回退注意），分支 `feat/issue-3-batch-chars`，PR 正文 `Fixes #3`；推送与开 PR 需用户当次明确同意。
- **文档**：固定批宽规则句全部改为与批宽无关；`README.md`、`analyze.md`、`brief.md`、`batch_template.md`、`WORKFLOW.md`、`contracts.py` 同步，生成块由 `sync_docs.py` 写回。
