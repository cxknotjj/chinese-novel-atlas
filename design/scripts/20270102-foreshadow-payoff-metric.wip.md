# 重定伏笔回收率口径并补跨批复核

| 项 | 内容 |
|---|---|
| 状态 | WIP |
| 创建日期 | 2027-01-02 |
| 所属模块 | scripts |
| 需求来源 | GitHub issue #4 其三（用户 2027-01-02 确认拆成两份 WIP 分别推进） |

## 1. 原始诉求

> issue #4 其三：样本共抽出 558 条伏笔、377 条 thread，其中 paid 77 条，回收率 13.8%。人工复核后这个数字明显低估真实回收情况：
>
> - 分母口径偏宽：威胁、目标、人物去向、未解问题等普通悬念都被记成伏笔；同一条主线还会被拆成多条记录，回收一条，其余仍挂未回收。
> - 跨批漏连：人工确认至少一条跨数十章回收的主线谶语，在数据里仍标为 overdue，埋设和回收没匹配上。
> - 后段新埋与开放收束被一并扣分：57 条伏笔在第 80 章以后才埋设；186 条 planted 的最后提及就在终章，说明它们一直活跃到结尾，只是没被判定为回收。
>
> 建议：伏笔入账时区分「显式伏笔」和「普通悬念/目标」；回收率可以按 thread 而不是按条目计算，或同时给出两种口径；跨批回收匹配可以加一轮按关键词/thread 的复核，把 overdue 里实际已回收的捞回来。

补充：与 issue #3 同一本 94 章样本的复核报告，原文附有《琼明神女录》拆书档案 HTML（本地未下载，报告数字暂以 issue 正文为准）。本份是 `design/scripts/20270102-metric-extraction-guideline.wip.md` 的姊妹 WIP：那份管张力锚点与钩子口径，本份管伏笔回收的指标口径与跨批复核。当前只建 WIP，细节待 grill 逐轮敲定。

## 2. 目标与边界

**目标**

- 收窄伏笔入口：只收有正文证据、作者明显作为后续解释/回扣线索的显式伏笔；普通威胁、目标、计划与单章悬念不进伏笔台账（不新增分类字段）。
- 回收率口径：沿用现有全量条目 `paid_rate`（`status == paid` / 全部伏笔条目）作为唯一回收率，不新增成熟口径或 thread 口径；`compare.md` 的公式行与实现对齐。
- 为「跨批已回收但未连上」的 overdue 提供只读复核清单与人工注记回写通道。
- `compare.py` 的 `metrics.md` / `diff.json` / `compare.html` 与 `compare.md`、`schema.md`、`batch_template.md` 写清口径定义，避免跨书误比。

**非目标**

- 不引入 LLM 自动判断剧情回收，不自动改写存量书的伏笔条目。
- 不重抽既有书、不回填存量伏笔；不新增 `kind` / 「主线」等分类字段（入口只靠模板收窄）。
- 本次不新增 thread 回收率；不做 Oh Story 式报告层「主线伏笔地图」（后续可选）。
- 不新增成熟口径 / 时间折扣回收率（不剔除末段新埋、终章仍活跃条目；也不引入末章基准、20% 阈值等参数）。
- 不改 `foreshadow_rules.expected_status` / `threshold` 的既有超期派生公式。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| 回收率 = `paid` 条目数 / 全部伏笔数 | `scripts/compare.py:80`；`skills/novel-atlas/references/compare.md:24` | 全量口径，不区分显式伏笔与普通悬念（入口靠模板收窄） |
| 分布量级与 issue 样本一致 | demo 1471 条：`planted` 855、`overdue` 477、`paid` 139（9.4%）；issue 样本：558 条 / 377 thread / paid 77（13.8%） | 回收率偏低、未回收占大头不是单书现象 |
| 入口口径偏宽 | `scripts/batch_template.md:76` 明确写「承诺、约定、赌约、交易条件、异象、威胁、给了没说用途的东西、『似有所图』都算」 | 普通悬念、目标、威胁都进台账，分母扩大 |
| 跨批归并只看内容相似度 | `scripts/novel_atlas/merge/foreshadows.py:23-35`：`sim > 0.62` 才考虑归并；`< 0.92` 且 `thread` 不同则跳过 | 跨批换措辞、thread 标签不一致的同一伏笔可能合不上 |
| 跨批回收依赖后批次主动写记录 | `batch_template.md:43` 的「待归并记录」机制要求后批次模型先认出这是回收并照原文措辞写 `content`；没认出就不会有记录 | 漏认一笔，旧条目就一直挂着未回收 |
| 未回收分「还热着」与「凉掉了」两态 | `foreshadow_rules.expected_status`：未回收且沉默超过 `max(50, 已分析章数×0.15)` 才算 `overdue`，否则 `planted`；真实书中成熟口径原本要剔除的未回收条目绝大多数落在 `planted`（蛊真人 366 中 358、凡人 402 中 389、遮天 23 全为 `planted`） | 时间维度已由三态与 `overdue_rate` 表达，无需另设成熟口径（2027-01-02 撤回成熟口径） |
| 按 thread 口径不一定更高 | demo：1103 个 thread 中仅 102 个含 paid 条目（按 thread 任一 paid 约 9.2%，低于条目口径 9.4%）；195 个多条目 thread 中 41 个同时含 paid 与未 paid 条目 | 「按 thread 算」不能单独解决低估，需要明确定义与是否双口径 |
| 提及轨迹已有基础 | `scripts/mentions.py` 产出 `last_mention_ch` / `keywords`；`expected_status` 按沉默时长判 `overdue` | 复核清单可复用 `last_mention_ch` / `thread` / `keywords`，无需新抽取 |
| 文档与实现不一致 | `compare.md:24` 写 `payoff_ch` 非空 / 总数，`compare.py:80` 实际按 `foreshadow_status == paid`；demo 中有 1 条 `payoff_ch` 非空但状态非 paid | 改口径时一并把文档对齐实现 |

事实与推断：分布、公式、合并阈值、模板口径均已从本地代码与 demo 数据核实。issue 报告中「至少一条主线谶语跨数十章回收仍标 overdue」的具体归因（是相似度不够、thread 不一致，还是后批次根本没写记录）本地尚未复现，需要在需要时下载附件或向 issue 作者取数据核对；当前记为待验证假设。

## 4. 方案

1. 入口侧（已定）：不新增字段。`batch_template.md` 的伏笔入账说明改为只记「显式伏笔」：埋设时必须是有正文证据的具体线索/物件/预言/约定/疑点（`plant_evidence` 必填），且后文预期会解释或回扣；单章威胁、目标、计划、「似有所图」等普通未决状态不入 `foreshadows`，留在 `chapters.hook` / `summary`。`schema.md`、`analyze.md` 同步口径；存量书不回填。
2. 指标侧（已定）：`compare.py` 保留 `paid_rate`（`status == paid` / 全部伏笔条目）为唯一回收率，不新增成熟口径或 thread 口径字段；`paid` / `planted` / `overdue` 三态与 `overdue_rate` 已表达「还热着」与「已凉掉」的差别（见第 3 节）。顺手把 `compare.md` 的公式行改成与实现一致（按 `status == paid`，不再写 `payoff_ch` 非空）。
3. 复核侧（候选范围与方向已定，形态待补）：`merge` 后生成只读复核清单：收录全部 `overdue` 条目，每条标 `signals`——同 `thread` 内有 `paid` 条目 / `importance ≥ 0.8` / `last_mention_ch - plant_ch ≥ 50` 章——并按信号排序（demo 477 条 overdue 中三信号分别命中 38 / 74 / 280 条），由 `merge` 默认写入 `<书目录>/foreshadow-review.json`（每次重跑覆盖，不进 `atlas/`），终端只打印候选数；不自动改状态、不放宽 `foreshadows.py` 的合并阈值；人工确认后在书目录新建 `<书目录>/foreshadow_overrides.json`，按伏笔 id 记录「标为已回收」（含 `payoff_ch` 与证据），重跑 `merge` 时应用并重算状态，不改源批次；本轮只支持「标为已回收」，不支持合并重复条目（证据写法与非法注记的处理见关键决策待定项）。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| 范围拆分 | 单独立一份 WIP，与张力/钩子口径分开 | 可能触及 merge 与数据契约、决策链独立，不该被前两项进度绑住 | 与指标口径合一份（决策耦合、体量过大） |
| 是否新增显式伏笔 / 普通悬念分类字段 | 不新增字段（方案 A）：只收窄 `batch_template.md` 入账说明，仅记有正文证据、后文预期解释/回扣的显式伏笔；普通威胁/目标/计划/单章悬念留在 `chapters.hook`/`summary`；存量书不回填 | 成本低、不动 schema/merge；批次模型可执行 | 方案 B（新增 `kind` 字段，需 schema 变更与重抽）；方案 C（不动入口，分母继续混入普通悬念） |
| 回收率口径组合 | 只保留全量条目 `paid_rate`（`status == paid` / 全部条目）；不新增成熟口径，不加 thread 口径 | 完结书结尾仍开放的线就是未回收（烂尾或开放式收束），豁免等于替作者开脱；连载书写着开着是事实；未回收的「还热/已凉」三态与 `overdue_rate` 已表达，无需再揉一层新比率 | 成熟口径（末 20% 新埋 + 终章活跃剔除，2027-01-02 撤回）；thread 口径；直接改旧口径 |
| 跨批复核形态与回写通道 | 方案 A：merge 后只读复核清单 + 书目录级人工注记回写，不自动放宽合并阈值 | 不自动误并并行伏笔；人工确认可追证 | B（只出清单）；C（自动放宽合并）；D（不做复核） |
| 人工注记文件与动作 | 方案 A：新建 `<书目录>/foreshadow_overrides.json`，按伏笔 id 记录「标为已回收」（`payoff_ch` + 证据），`merge` 应用后重算状态；本轮仅此一种动作，不改源批次 | 与书根既有 overrides（`merge_overrides.json` / `place_levels.overrides.json` / `realms.overrides.json`）一致；批次是抽取产出、覆盖是人工层；重抽或重跑不丢人工结论 | B（同文件再加「合并重复条目到目标 id」，需引用重映射）；C（扩 `merge_overrides.json` 加段）；D（直接改源批次重跑） |
| 注记证据写法与非法处理 | 待定（下一轮）：证据用 `payoff_p` 段号由 merge 回填 `{coordinate, quote}`，或直接写 `{coordinate, quote}`；注记非法（id 不存在、`payoff_ch ≤ plant_ch` 或超出已分析末章、段号越界、缺证据）时的处理 | 注记是人工受控数据，写错应尽早暴露 | — |
| 复核候选范围 | 方案 A：全部 `overdue` 条目进清单，每条标 `signals`（同 thread 有 paid / `importance ≥ 0.8` / `last_mention_ch - plant_ch ≥ 50` 章）并按信号排序；merge 摘要只打候选数 | demo 477 条 overdue 中三信号分别命中 38 / 74 / 280；不漏单条目线索，又让高疑点排前 | B（仅高疑点子集约 80 条）；C（仅同 thread 有 paid，38 条）；D（全量纯列表无信号） |
| 清单形态与位置 | 方案 A：`merge` 默认写 `<书目录>/foreshadow-review.json`（书根，每次重跑覆盖；JSON 机器可读；终端只打候选数） | 清单是 `merge` 派生物，跟着刷新不会过期；agent 可直接读；不进 `atlas/`（发布档案域）也不进 `out/`（批次输入） | B（独立脚本按需生成）；C（只进 merge-log / stdout）；D（只写人读 `.md`） |
| 输出兼容性 | 不新增字段；`paid_rate` / `overdue_rate` 含义与数值口径不变 | 下游读旧字段不受影响 | 新增成熟口径字段 |
| 报告层主线伏笔图 | 本次不做（参考 Oh Story 拆文只做定性表，可后续另议） | 聚焦入口口径与复核；避免新增主线判定 | — |

## 5. 影响范围、风险与回滚

- 影响（预计）：`scripts/compare.py`、`skills/novel-atlas/references/compare.md`、`skills/novel-atlas/references/schema.md`、`scripts/batch_template.md`、可能涉及 `scripts/novel_atlas/merge/foreshadows.py` 或新增只读复核脚本（路径待定）、`scripts/merge.py` 摘要输出、相关测试、文档与 CHANGELOG。
- 保持不变：`expected_status` / `threshold` 既有派生（除非 grill 要求改）、既有伏笔字段与页面渲染（除非新增口径字段）、存量书数据本身。
- 主要风险：
  - 口径变化让两本书的对比结论翻转 → 新旧口径分字段展示并在文档写公式，回归时对照旧数字。
  - 复核候选过多或误列导致复核成本高 → 信号分级排序、摘要只打候选数；不自动改状态。
  - 自动匹配放宽阈值造成同主线多条伏笔被误并 → 复核优先只读候选，确认后才回写，不自动改。
  - 与另一份 WIP 同时改 `compare.py` 与 `compare.md` → 按顺序实施（先张力/钩子，再本项）或分提交避免冲突。
- 回滚：按提交回滚；无数据迁移，新增字段撤掉即可恢复旧展示。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 单元 · 指标文档对齐 | 断言 `compare.md` 公式与 `compare.metrics()` 一致（按 `status == paid` / 全部条目）；`diff.json` 的回收率字段仍为 `paid_rate`、无新增成熟字段 | 旧字段含义与数值不变，文档不再写 `payoff_ch` 非空 | 待验证 |
| 单元 · 复核 | 构造跨批未连上的 overdue 夹具（埋设批 + 回收批关键词/thread 命中、未写待归并记录），跑复核候选生成 | 候选被列出且不乱改 merge 结果；回写后重跑能转 paid（按确认的注记文件） | 待验证 |
| 真实书 / 样本 | 对 `output/遮天`、`output/蛊真人`、`output/凡人修仙传` 与 demo 数据跑改动前后对比；如取得 issue 附件则复算 558/377/77 样本 | `paid_rate` / `overdue_rate` 不变（仅文档对齐，不改计算）；公开数字与手算一致 | 待验证 |
| 文档 / 生成块 | `sync_docs.py --check`；`tests/test_batch_input_docs.py`；文档规则测试 | 全绿 | 待验证 |
| 全量门禁 | `.venv/Scripts/python.exe -m unittest discover -s tests`；`release_check.py` | 全绿 | 待验证 |
| 重装验证 | 按 AGENTS.md 打包解压到临时目录跑 compare 与相关脚本 | 包内行为与仓库一致 | 待验证 |

## 7. 决策记录

- 2027-01-02：issue #4 拆成两份 WIP；本份单独承接第 3 项伏笔回收口径与跨批复核，与张力/钩子口径分开推进。用户确认「先拆成两份 wip，细节慢慢敲定」。
- 2027-01-02：现状核实完成（见第 3 节）：回收率按全量条目计算无成熟度区分；demo 分布 1471 条中 paid 139（9.4%）、planted 855、overdue 477，量级与 issue 样本一致；模板明确把威胁/目标等普通悬念纳入台账；merge 仅按内容相似度（>0.62，thread 约束）归并，待归并记录依赖后批次主动识别；末段新埋与终章仍活跃条目确实计入分母。issue 的具体漏连案例尚未在本地复现，归因留待复核。
- 2027-01-02：参考 Oh Story（`zenstory-ai/oh-story-claudecode`）后确认方向：其写作侧用「一份主数据 + 派生视图 + 受控事务」管理伏笔（状态 已埋/已回收/已过期/放弃，有计划回收章），拆书侧只在 `剧情/节奏.md` 做定性「伏笔跨章表」（跨 2 章以上主线，open/closed），不计算回收率。可借鉴的是入口分层、受控回写与只读复核；不能照搬计划回收章、粗粒度截断和纯定性表。用户决定按「入口收窄（A）+ 复核清单」推进（当时一并纳入成熟口径，后撤回，见末条）。
- 2027-01-02：分类字段选方案 A（不新增 `kind`，只收窄模板入账口径：有正文证据、后文预期解释/回扣的显式伏笔；普通威胁/目标/计划/单章悬念留在 `chapters.hook` / `summary`；存量书不回填）。方案 B（加字段，需 schema 变更与重抽）与 C（不动入口）被否。
- 2027-01-02：回收率口径初选方案 A：保留全量 `paid_rate`，新增成熟条目回收率；不加 thread 口径（成熟口径后于同日撤回，见末条）。
- 2027-01-02：复核回写选方案 A：merge 后只读复核清单 + 书目录级人工注记回写，不自动放宽合并阈值；注记文件、字段与动作待下一轮确认。B/C/D 被否。另记：报告层「主线伏笔地图」（Oh Story 风格）本次不做，已按用户要求登记到 `feature(plan).md` #6 留待后续方案。
- 2027-01-02：用户复盘后否决成熟口径（上面「新增成熟回收率」与其阈值选择两项决定一并作废）：分析对象通常是已完结的书，结尾仍开着的线就是未回收（烂尾或开放式收束），豁免等于替作者开脱；未完结的书挂着就是事实。且 `paid` / `planted` / `overdue` 三态与 `overdue_rate` 已表达「还热着」与「已凉掉」，无需新比率。最终：`paid_rate` 为唯一回收率，不新增字段、不设末章基准/20% 阈值；第一轮遗留问题 1（末章基准）随之取消，剩 2（复核候选范围）/ 3（清单形态）/ 4（注记文件与动作）待定。
- 2027-01-02：复核候选范围选方案 A：全部 `overdue` 条目进清单，每条标 `signals`（同 thread 有 paid / `importance ≥ 0.8` / `last_mention_ch - plant_ch ≥ 50` 章）并按信号排序，merge 摘要只打候选数。B（仅高疑点子集）、C（仅同 thread 有 paid）、D（纯列表）被否。清单形态与注记文件/动作待定。
- 2027-01-02：复核清单形态选方案 A：`merge` 默认写 `<书目录>/foreshadow-review.json`（书根、每次重跑覆盖、JSON 机器可读、终端只打候选数）；不进 `atlas/` 也不进 `out/`。B（独立脚本）、C（只进 merge-log / stdout）、D（只写 `.md`）被否。仅剩人工注记文件与动作待定。
- 2027-01-02：人工注记文件与动作选方案 A：新建 `<书目录>/foreshadow_overrides.json`，按伏笔 id 记录「标为已回收」（`payoff_ch` + 证据），`merge` 应用后重算状态；本轮不支持「合并重复条目」，不改源批次，不扩 `merge_overrides.json`。B/C/D 被否。剩证据写法与非法注记处理待定（见关键决策表）。
