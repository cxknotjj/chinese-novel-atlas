# 补张力锚点与钩子判定口径，钩子率排除 hook_type=「无」

| 项 | 内容 |
|---|---|
| 状态 | WIP |
| 创建日期 | 2027-01-02 |
| 所属模块 | scripts |
| 需求来源 | GitHub issue #4 其一、其二（用户 2027-01-02 确认拆成两份 WIP 分别推进） |

## 1. 原始诉求

> issue #4 其一：schema 只写了「0–1 情节强度」。样本分布均值 0.788、中位数 0.85，94 章里 59 章 ≥0.8，模型只能凭感觉打分，分数膨胀后曲线基本贴着顶部抖。建议：给锚点说明（如 0.2 日常过渡、0.5 有冲突但可控、0.8 重大转折或生死关头、1.0 全书级高潮），或拆成冲突强度、悬念未决、情绪强度、推进速度四个成分分别打分。
>
> issue #4 其二：钩子率 = `hook` 非空章数 / 总章数。样本 94/94 章 `hook` 非空，其中 2 章 `hook_type` 标的是「无」但 `hook` 文本非空，照样被算作有钩子；公开 Demo 里 2443 章样本钩子率同样是 100%。「什么程度算钩子、必须落在章末什么位置、普通『未完待续』算不算」都没有判定标准。建议：公式至少排除 `hook_type=无`；进一步可以给钩子加强度分级，或要求 hook 带章末坐标/引文证据，并明确「无钩子留空」的判定例子。

补充：issue 来自 94 章、单章约 9,300 字样本的复核（与 issue #3 同一本书）。本仓库把 issue #4 拆为两份 WIP，本份处理抽取期的张力锚点与钩子口径（含钩子率公式），伏笔回收口径见 `design/scripts/20270102-foreshadow-payoff-metric.wip.md`。当前只建 WIP，细节待 grill 逐轮敲定。

## 2. 目标与边界

**目标**

- 在抽取模板与契约文档中给出 tension 的锚点分档与典型场景，让同一本书的曲线可解释、跨书可比。
- 定义什么算章末钩子（判定标准与「无钩子」的处理），让 `hook` / `hook_type` 的填写规则一致。
- 三处钩子率实现（`compare.py`、`export/common.py`、`template/80-analysis.js`）统一为同一公式（至少排除 `hook_type=无`，具体公式待 grill 确认）。
- 指标表、字段说明与代码行为同源，不出现文档写一套、代码算另一套。

**非目标**

- 不把 tension 拆成冲突强度 / 悬念未决 / 情绪强度 / 推进速度四维子分（schema 扩展另立方案）。
- 不改伏笔回收率、thread 口径与跨批复核（另一份 WIP）。
- 不给 hook 新增章末坐标/引文证据字段，不做钩子强度分级。
- 不回改存量书的 tension 分数，不重抽既有书。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| tension 只有值域说明、无锚点 | `scripts/novel_atlas/contracts.py:79` 仅 `0–1`；`skills/novel-atlas/references/schema.md:498` 同文案；`scripts/batch_template.md` 逐章字段无锚点或例子 | 抽取只能凭感觉给分，刻度不可解释 |
| tension 跨书分布漂移 | issue #4 样本：均值 0.788、中位数 0.85、59/94 章 ≥0.8、36 章 0.9–1.0；本机 `demo/atlas-web/chapters.js` 2443 章：均值 0.615、中位数 0.6、359 章 ≥0.8、26 章 0.9–1.0 | 同一字段不同书不在同一把尺上，横向对比失真 |
| 钩子率只判 `hook` 非空 | `scripts/compare.py:38`（计数）与 `:68`（公式）；`scripts/novel_atlas/export/common.py:80-82`；`template/80-analysis.js:455` | `hook_type=无` 的章被计为有钩子 |
| 「hook 非空但 `hook_type=无`」不是个例 | demo 2443 章中 95 例（排除后钩子率 100%→约 96.1%）；`output/蛊真人` 2281 章中 177 例；`output/遮天` 98 章中 7 例；issue 样本 2/94 | 公式口径确有偏差，且影响存量书与 demo 的展示数字 |
| 钩子判定无标准 | `schema.md:495` 仅写「无钩子留空」；`batch_template.md:12` 仅写「章末钩子 ≤30 字」 | 模型倾向章章都填，连载文本又总能概括出一句悬念，指标饱和 |
| 非法 / 缺省 `hook_type` 被回退为「无」 | `scripts/novel_atlas/merge/chapters.py:53-54` 把不在枚举内的值改成 `无` | 抽取端写错类型时与真正「无钩子」在数据上不可区分 |

事实与推断：代码与数据现状均已核实。推断部分是「加锚点后 tension 分布会拉开、钩子率不再饱和」，需在实施后抽 1–2 批做前后分布对比验证，不能先当作已证结论。

## 4. 方案

方向（细节由 grill 敲定后补全）：

1. 文档与契约：`scripts/batch_template.md` 增加 tension 分档锚点与钩子判定说明（短表）；`scripts/novel_atlas/contracts.py` 的字段描述补锚点摘要，跑 `scripts/sync_docs.py --write` 更新 `schema.md` 生成块，不手写两份。模板体积受 `tests/test_batch_input_docs.py` 的 15,000 字节上限约束（当前 8,162）。
2. 指标公式：三处钩子率实现统一为同一口径（预计 `hook` 非空且 `hook_type != "无"`；`hook_type` 缺失 / 空值时如何算待 grill）。Python 两处共享测试夹具；模板 JS 用同一组数据做页面验证。
3. 指标说明：`schema.md` 与 `compare.md` 的公式行写明排除「无」，`CHANGELOG` 注明口径变更会让既有书与 demo 的钩子率数字下降，避免被当成回归。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| 范围拆分 | 张力锚点 + 钩子判定/钩子率一份 WIP；伏笔回收另立一份 | 本份同属抽取说明与指标公式，改同一批文档；伏笔涉及 merge 与数据契约，决策独立 | 三份 WIP（同一段落重复修改）；全塞一份（被伏笔拖住） |
| tension 锚点粒度 | 待 grill：五档还是三档、是否配典型场景例子 | 模板要短且能落地 | — |
| tension 是否拆四维子分 | 待 grill；当前倾向不做 | 会牵动 schema / lint / merge / viewer / compare 全链路，且收益未证 | — |
| 钩子率公式与缺省 type | 待 grill：排除 `hook_type=无` 已明确；缺省或空 `hook_type` 算有钩还是无钩 | 影响存量书显示与兼容 | — |
| 是否加 lint 提示 | 待 grill：不加 / warning / error | 存量 demo 与真实书有数百例，误报噪音大 | — |

## 5. 影响范围、风险与回滚

- 影响：`scripts/batch_template.md`、`scripts/novel_atlas/contracts.py`、`scripts/compare.py`、`scripts/novel_atlas/export/common.py`、`template/80-analysis.js`、`skills/novel-atlas/references/schema.md`（生成块）、`skills/novel-atlas/references/compare.md`、相关测试、`CHANGELOG.md`、`VERSION`（按发布规则）。
- 保持不变：schema 字段集合与类型、`lint_batch` 既有错误码、存量数据的 tension 值、其它节奏/伏笔指标。
- 主要风险：
  - 三处实现漂移 → 同一组章节夹具在 Python 两处与 JS 一处断言同值。
  - 口径变更后既有书 / demo 钩子率下降被当成回归 → CHANGELOG 说明并在真实书回归里记录前后数字。
  - 模板加锚点超 15,000 字节门禁 → 先算体积，锚点用紧凑表格。
  - 抽取端对锚点理解不一致 → 锚点配典型场景，实施后抽批看分布是否拉开。
- 回滚：单提交回滚；无数据迁移，存量书产物不改。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 单元 · 公式 | 新增用例：同一章节夹具覆盖 `hook` 空 / 非空 × `hook_type` ∈ {悬念, 无, 缺失}，断言 `compare.metrics()["hook_rate"]` 与 `export.common.hook_rate()` 同值 | 排除 `无`；缺省 type 口径符合 grill 决定 | 待验证 |
| 单元 · JS 同步 | 用同一夹具在构建后的模板/页面上检查钩子率显示，或静态断言公式与 Python 一致 | 三处同值 | 待验证 |
| 文档 / 生成块 | `sync_docs.py --check`；`tests/test_batch_input_docs.py`（模板 ≤15,000 字节） | 全绿 | 待验证 |
| 真实书回归 | 改动前后对 `output/遮天`、`output/蛊真人`、`output/凡人修仙传` 跑 `compare.py`（临时输出目录）；用 demo 数据计算钩子率 | 仅钩子率按新口径变化（demo 100%→约 96.1%，遮天 98/100→91/100），其它指标不变 | 待验证 |
| 全量门禁 | `.venv/Scripts/python.exe -m unittest discover -s tests`；`release_check.py` | 全绿 | 待验证 |
| 重装验证 | 按 AGENTS.md 打包解压到临时目录，检查模板与文档为新版，跑 validate / compare 一处 | 包内行为与仓库一致 | 待验证 |

## 7. 决策记录

- 2027-01-02：issue #4 拆成两份 WIP。本份覆盖其「tension 无锚点」与「钩子率口径过宽」两项；伏笔回收口径单列另一份。用户确认「先拆成两份 wip，细节慢慢敲定」。
- 2027-01-02：现状核实完成（见第 3 节）：tension 只有值域说明、跨书分布漂移；三处钩子率实现仅判 `hook` 非空，demo 与三本真实书均存在 `hook 非空但 hook_type=无`；钩子判定无标准；非法 `hook_type` 被 merge 回退为「无」。其余细节留待 grill 逐轮敲定，当前未替用户做决定。
