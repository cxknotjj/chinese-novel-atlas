# 补张力锚点与钩子判定口径，钩子率排除「无」并给钩子加段落证据

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2027-01-02 |
| 所属模块 | scripts |
| 需求来源 | GitHub issue #4 其一、其二（用户 2027-01-02 确认拆成两份 WIP 分别推进） |

## 1. 原始诉求

> issue #4 其一：schema 只写了「0–1 情节强度」。样本分布均值 0.788、中位数 0.85，94 章里 59 章 ≥0.8，模型只能凭感觉打分，分数膨胀后曲线基本贴着顶部抖。建议：给锚点说明（如 0.2 日常过渡、0.5 有冲突但可控、0.8 重大转折或生死关头、1.0 全书级高潮），或拆成冲突强度、悬念未决、情绪强度、推进速度四个成分分别打分。
>
> issue #4 其二：钩子率 = `hook` 非空章数 / 总章数。样本 94/94 章 `hook` 非空，其中 2 章 `hook_type` 标的是「无」但 `hook` 文本非空，照样被算作有钩子；公开 Demo 里 2443 章样本钩子率同样是 100%。「什么程度算钩子、必须落在章末什么位置、普通『未完待续』算不算」都没有判定标准。建议：公式至少排除 `hook_type=无`；进一步可以给钩子加强度分级，或要求 hook 带章末坐标/引文证据，并明确「无钩子留空」的判定例子。

补充：issue 来自 94 章、单章约 9,300 字样本的复核（与 issue #3 同一本书）。本仓库把 issue #4 拆为两份 WIP，本份处理抽取期的张力锚点与钩子口径（含钩子率公式），伏笔回收口径见 `design/scripts/20270102-foreshadow-payoff-metric.wip.md`。张力锚点、钩子判定/公式、钩子证据与三项边界口径均已 grill 敲定，`tension` 不拆四维、不做钩子强度分级两项非目标已确认，可进入实现。

术语澄清：本方案第 4 节的「五档表」是 `tension`（章节张力）的锚点尺子——`tension` 本来就是 0–1 连续值，锚点只说明各数值区间对应什么情节，不新增字段、不改变字段类型；「钩子强度分级」指 issue 原文建议的给钩子另设强度档位（强/中/弱之类的新字段或等级），本方案不做。钩子相关字段只有 `hook`（≤30 字文本）、`hook_type`（类型枚举：悬念/反转/冲突/危机/爽点/无，是类别不是强度等级）、批次新增的 `hook_p`（段号坐标），以及落档时由 merge 按原文回填的 `hook_evidence`（`{coordinate, quote}`，不含 `hook_p`）。

## 2. 目标与边界

**目标**

- 在抽取模板与契约文档中给出 tension 的锚点分档与典型场景，让同一本书的曲线可解释、跨书可比。
- 定义什么算章末钩子（判定标准与「无钩子」的处理），让 `hook` / `hook_type` / `hook_p` 的填写规则一致。
- 三处钩子率实现（`compare.py`、`export/common.py`、`template/80-analysis.js`）统一为同一公式：`hook` 非空且 `hook_type` 为非「无」五类枚举。
- 查看器与导出里所有「钩子章」标记、钩子文案、章节面板共用同一判定，不再出现图里按 `hook` 文本、指标按 `hook_type` 的割裂。
- 为钩子加可溯源证据：模型只写章内段落号 `hook_p`（整数），落档时按 `chapters/` 原文回填 `hook_evidence: {coordinate, quote}`，`quote` 截断至 ≤120 字；`lint_batch` 校验段号合法（error）、章末位置（warning）与孤儿 `hook_p`（warning）。
- 指标表、字段说明与代码行为同源，不出现文档写一套、代码算另一套。

**非目标**

- 不把 tension 拆成冲突强度 / 悬念未决 / 情绪强度 / 推进速度四维子分（schema 扩展另立方案）。
- 不改伏笔回收率、thread 口径与跨批复核（另一份 WIP）。
- 不做钩子强度分级（不给钩子新增强/中/弱的强度字段或等级；`hook_type` 是类型枚举，不是强度分级；tension 五档锚点只作用于既有的 0–1 `tension` 值，不是钩子分级）。
- 除 `hook_p` 相关校验外，不新增其他 lint 校验：不含 `hook_p` 时，`hook` 有文本但 `hook_type` 为「无」/缺失/非法仍只靠模板规范；`hook` 有文本但没写 `hook_p` 也不强制报错。`hook_p` 自身的范围（error）、章末位置（warning）、孤儿 `hook_p`（warning）见第 4 节。
- 不回改存量书的 tension 分数，不重抽既有书。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| tension 只有值域说明、无锚点 | `scripts/novel_atlas/contracts.py:79` 仅 `0–1`；`skills/novel-atlas/references/schema.md:498` 同文案；`scripts/batch_template.md` 逐章字段无锚点或例子 | 抽取只能凭感觉给分，刻度不可解释 |
| tension 跨书分布漂移 | issue #4 样本：均值 0.788、中位数 0.85、59/94 章 ≥0.8、36 章 0.9–1.0；本机 `demo/atlas-web/chapters.js` 2443 章：均值 0.615、中位数 0.6、359 章 ≥0.8、26 章 0.9–1.0 | 同一字段不同书不在同一把尺上，横向对比失真 |
| 钩子率只判 `hook` 非空 | `scripts/compare.py:38`（计数）与 `:68`（公式）；`scripts/novel_atlas/export/common.py:80-82`；`template/80-analysis.js:455` | `hook_type=无` 的章被计为有钩子 |
| 「hook 非空但 `hook_type=无`」不是个例 | demo 2443 章中 95 例（排除后钩子率 100%→96.1%）；`output/蛊真人` 2283 章中 177 例（2281 章 `hook` 非空）；`output/遮天` 100 章中 7 例（98 章 `hook` 非空）；issue 样本 2/94 | 公式口径确有偏差，且影响存量书与 demo 的展示数字 |
| 钩子判定无标准 | `schema.md:495` 仅写「无钩子留空」；`batch_template.md:12` 仅写「章末钩子 ≤30 字」 | 模型倾向章章都填，连载文本又总能概括出一句悬念，指标饱和 |
| 非法 / 缺省 `hook_type` 被回退为「无」 | `scripts/novel_atlas/merge/chapters.py:53-54` 把不在枚举内的值改成 `无` | 抽取端写错类型时与真正「无钩子」在数据上不可区分 |

事实与推断：代码与数据现状均已核实。推断部分是「加锚点后 tension 分布会拉开、钩子率不再饱和」，需在实施后抽 1–2 批做前后分布对比验证，不能先当作已证结论。

## 4. 方案

方向（均已由 grill 敲定）：

1. 文档与契约：`scripts/batch_template.md` 增加 tension 分档锚点与钩子判定说明（短表）；`scripts/novel_atlas/contracts.py` 的字段描述补锚点摘要，跑 `scripts/sync_docs.py --write` 更新 `schema.md` 生成块，不手写两份。模板体积受 `tests/test_batch_input_docs.py` 的 15,000 字节上限约束（当前余量仅约 1.3 KB，新增说明必须紧凑）。
2. 指标公式：三处钩子率实现统一为：`hook` 文本非空**且** `hook_type` 是非「无」的五类枚举之一（悬念 / 反转 / 冲突 / 危机 / 爽点）；显式「无」、缺失、空值、非法值均不计（方案 B，已拍板）。Python 侧单点真相为新增 `scripts/novel_atlas/hook_rules.py` 的 `is_hook` / `hook_rate`，`compare.py` 与 `export/common.py` 共用；模板 JS 用同一组数据做页面验证。
3. 指标说明：`schema.md` 与 `compare.md` 的公式行写明「`hook` 非空且 `hook_type` 非『无』五类枚举」——排除「无」、缺失、空值、非法值；`CHANGELOG` 注明口径变更会让既有书与 demo 的钩子率数字下降，避免被当成回归。
4. 钩子证据：`contracts.py` 的批次 `chapters` 新增可选 `hook_p`（int，章内第几个非空正文行）；`batch_template.md` 示例与规则写清；`lint.py` 的章节检查校验 `hook_p` 范围（error）、章末位置（warning）与孤儿 `hook_p`（warning）；`merge/chapters.py`（pipeline 已有 `chapters_dir`）按 `chapters/ch-XXXX.txt` 的非空行取第 `p` 段生成 `hook_evidence: {coordinate: "chN:pM", quote: 该行文本前 ≤120 字}`，落档后不再保留 `hook_p`；批次含 `hook_p` 但缺 `chapters/` 时报错退出。`schema.md` 最终档案章节字段表补 `hook_evidence`；`validate.py` / `EvidenceChecker` 对最终档案里的 `hook_evidence` 复用现有证据校验核对坐标与引文（旧书无该字段则跳过）。

### tension 锚点（已拍板，待写进模板与契约描述）

五档语义锚点，只量本章最紧绷处（峰值，不取全章平均），只量「紧绷/悬心」不量爽感或情绪；按章内可观察事实判定，不依赖全书排名（抽取 agent 只看得到当前批原文）：

| 档位 | 含义 | 典型情节 | 边界 |
|---|---|---|---|
| 0.1–0.2 | 松弛、过渡 | 赶路、休整、疗伤、清点收获、日常对话、设定说明 | 章末有钩子不等于本章张力高；小争吵归 0.3 |
| 0.3–0.4 | 铺垫、小摩擦 | 目标或隐忧出现、试探、打探消息、受小挫 | 只在对话提未来危机归 0.3；已动手/撕破脸归 ≥0.5 |
| 0.5–0.6 | 正面对抗、推进 | 明确对手或难题：谈判、斗法、比试、解谜、逃走，代价可控或可挽回 | 不可逆损失、重大反转归 ≥0.7；切磋练手 0.4–0.5 |
| 0.7–0.8 | 重大转折、高危 | 重要目标、关系或安危受严重威胁；重大真相、背叛、追杀、失去、翻盘 | 顺风打赢小怪、无后果装逼不算，须有实质风险或后果 |
| 0.9–1.0 | 高潮、生死关头 | 不可逆代价的决战、绝境、颠覆全局的揭示或牺牲 | 普通强冲突封顶 0.8；1.0 极少给 |

取值规则：档位是语义档，档内可用 0.05 粒度微调（如 0.7 / 0.75 / 0.8），不写两位以上小数；边界口诀是先看「代价是否不可逆」，再看「这章是否已升级到正面对抗」。

分布自检（已拍板，采用方案 A，只写进模板、不加 lint 警告）：抽取 agent 写完本批 `chapters` 后回看 tension 分布——一批 10 章里若绝大多章 ≥0.7，或出现多章 ≥0.9，且不是连续大战/卷末高潮，就复核是不是把热闹、爽感、信息量当成了紧绷，修正后再提交；确认确为连续高潮则保留原分，不做机械分摊。

### 钩子判定、钩子率与钩子证据（判定标准、公式、证据、校验均已拍板）

判定标准（用户选 A；不算钩子的写法经用户确认改为省略字段，现已含 `hook_p`）：钩子必须落在本章最后 1–2 段或最后一个场景的收尾，留下让读者想点下一章的未决拉扯。算钩子：未解决的危机或威胁；突发反转、真相或身份揭露；新谜团或关键信息悬置；正面对抗被打断、胜负未出；刚做的决定带来迫近后果。不算钩子：本章矛盾已收束且收尾平静；纯总结、抒情、后记式收尾；只写「下一章将……」的预告旁白；日常寒暄或普通赶路结尾——此类 `hook`、`hook_type`、`hook_p` 三个字段都省略不写（三者均可选，`merge/chapters.py:53-54` 落档时会把缺失的 `hook_type` 归一为「无」、lint 不要求必填）。写法：从章末原文概括、≤30 字、不写「欲知后事如何」类套话，章中段悬念不算章末钩子。

钩子率公式（用户选 B）：`hook` 文本非空且 `hook_type` ∈ {悬念, 反转, 冲突, 危机, 爽点} 才计入分子；`hook_type` 为「无」、缺失、空值、非法值都按无钩处理。与现状的差异：demo 有 95 章 `hook` 非空但 `hook_type=无`，按此口径不再计入。

统一判定的消费点（已拍板）：模板里除 `hookRate`（`template/80-analysis.js:455`）外，还有 `hookPath`（`:312`，绘制「钩子章」标记）、悬停文案「有钩子/无钩子」（`:394`）、章节列表 `.ch-hook` 文案（`:559`）、`hook_type` 芯片与章节面板 `.chapter-hook`（`:602-610`）；它们不能继续各自用 `c.hook` 判断，否则图表/列表会把已经不算钩子的章仍画成钩子章。统一由同一个 `isHook(c)` 判定（`hook` 文本非空且 `hook_type` ∈ {悬念, 反转, 冲突, 危机, 爽点}）驱动。旧数据 `hook_type=无` 但 `hook` 有文本的章：所有消费点按 `isHook` 一律视为无钩子——图上不画钩子章、悬停与章节列表显示「无钩子」、章节面板不展示这段 hook 文本；档案里的 `hook` 文本保留不动，不回写旧数据。

钩子证据（已拍板，用户追加）：`chapters` 新增可选 `hook_p`（int，本章第几个非空正文行，从 1 数；不算钩子时同样省略）；模型不写引文。`lint_batch`：`hook_p` 不是整数 / <1 / 超过本章段数 → error；`hook_p` 不在最后 3 段（`p < 总段数 - 2`）→ warning「确认是否章末钩子」（判定标准要求最后 1–2 段，校验留一格容差；最后场景跨多段时只提示不阻断）；`hook` 有文本但缺 `hook_p` 不报错；`hook_p` 存在但 `hook` 缺失/为空或 `hook_type` 不是 {悬念, 反转, 冲突, 危机, 爽点} 之一 → warning（孤儿 `hook_p`，仅在 `hook_p` 存在时触发，旧书零噪音；提示补全三个字段或删掉 `hook_p`）。落档：`merge` 读 `chapters/ch-XXXX.txt` 的非空行（与 `EvidenceChecker.chapter_lines` 同口径，逐行 strip），取第 `p` 段生成 `hook_evidence: {"coordinate": "chN:pM", "quote": 该行前 ≤120 字}`，并移除 `hook_p`；`quote` 是该段原文的逐字前缀（不加省略号、不改写；段不超过 120 字取整段），不经过模型，无幻觉或抄写误差。旧书没有 `hook_p`，产物不变。书目录缺 `chapters/` 但批次里含 `hook_p` 时，`merge` 明确报错退出（提示缺原文无法回填 `hook_evidence`），不产出半份档案；没有任何 `hook_p` 时保持现状跳过。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| 范围拆分 | 张力锚点 + 钩子判定/钩子率一份 WIP；伏笔回收另立一份 | 本份同属抽取说明与指标公式，改同一批文档；伏笔涉及 merge 与数据契约，决策独立 | 三份 WIP（同一段落重复修改）；全塞一份（被伏笔拖住） |
| tension 锚点粒度与取值 | 五档语义锚点（0.1–0.2 / 0.3–0.4 / 0.5–0.6 / 0.7–0.8 / 0.9–1.0），只取章内峰值；档内 0.05 粒度微调，不写两位以上小数 | 五档能拉开铺垫/对抗/转折/高潮，又不至于让模型分不清；章内可观察事实可在单批视角判断 | 三档（省字数但丢 0.5–0.6 与 0.7 的区分）；书中排名/分位数（跨书不可比） |
| tension 分布自检形态 | 方案 A：模板内自检（抽取 agent 交批前自查高分扎堆），不加 lint 警告 | 成本低、不新增误报；先用抽批重抽观察效果，不够再评估 lint | 方案 B（lint warning：需定阈值、真实连续高潮批会误报）；方案 C（不做自检，锚点易被打折） |
| tension 是否拆四维子分 | 不做（用户确认）；仍为单个 0–1 字段 | 会牵动 schema / lint / merge / viewer / compare 全链路，且收益未证 | 四维子分（schema 扩展另立方案） |
| 钩子强度分级 | 不做（用户确认）；钩子只有 `hook` 文本、`hook_type` 类型枚举与 `hook_p` 位置（落档另回填 `hook_evidence`） | 需要新字段与聚合/展示；钩子率只回答「有没有钩子」，强度交给 `tension` 与 `hook_type` 表达 | 新增钩子强度档位/字段（强/中/弱或 1–3 级） |
| 钩子判定标准 | 方案 A：限定章末最后 1–2 段/最后一个场景的收尾；列出五类算钩子的情形与四类不算的情形 | 章末位置与未决性有可观察标准，避免章章都填；与 issue 建议一致 | 方案 B（只认未解危机/新悬念）；方案 C（章末有疑问句就算，仍会饱和） |
| 钩子率公式与缺省 type | 方案 B：必须同时满足 `hook` 非空且 `hook_type` ∈ {悬念, 反转, 冲突, 危机, 爽点}；「无」、缺失、空值、非法均不计 | 用户选 B：数据不一致时不再让「有文本无类型」蒙混计入；与 merge 把非法/缺失归一为「无」一致 | 方案 A（只排除显式「无」、缺省按有钩）；保留只判 `hook` 非空的旧公式 |
| hook 文本与 `hook_type` 不一致是否加 lint | 方案 A：不为不含 `hook_p` 的 `hook` / `hook_type` 不一致加 lint 提示（只靠模板规范约束）；lint 新增校验只围绕 `hook_p`：段号合法性（error）、章末位置（warning）、孤儿 `hook_p`（warning） | 与 tension 自检一致的轻量路线；存量 demo 与真实书有数百例不一致，加 warning 噪音大且不能自动改数据；孤儿 `hook_p` 只在新字段出现时触发，旧书零噪音 | 方案 B（对 hook/type 不一致普遍加 warning，不阻断）；方案 C（error，拦截存量和归口） |
| 钩子证据形态 | 模型只写 `hook_p`（int，章内段落号）；merge 按原文回填 `hook_evidence: {coordinate, quote}` 并去掉 `hook_p` | 不花输出 token，引文 100% 原文截取，无抄写/幻觉；最终档案沿用既有 `{coordinate, quote}` 证据形态 | 模型直接写 `{coordinate, quote}`（浪费输出、可能抄错）；拆成 `hook_coordinate` + `hook_quote` 两个顶层字段（异形，冗余） |
| 回填引文长度 | 截断至 ≤120 字（取该段前 120 字） | 与现有证据 `quote` 上限一致，避免长段撑大 `chapters.json` | 整段全文（文件变大）；让模型概括（回到幻觉问题） |
| 章末位置校验 | `hook_p` 越界/非整数为 error；不在最后 3 段为 warning；缺 `hook_p` 不强制 | 段号和总段数都在手，可客观检查「章末」；判定标准要求最后 1–2 段，校验在最后 3 段内不告警，留一格容差，不误伤横跨多段的收尾场景 | 不做位置校验（退回靠模型自觉）；位置不对直接 error（收尾场景跨多段会误杀） |
| 查看器是否展示钩子证据 | 方案 A：展示。章节详情面板的「章末钩子」区显示 `原文（chN:pM）：quote`（按现有面板样式），无证据/旧书不显示 | 可溯源要能直接看到，产品价值才落地；改动仅限模板章节面板 | 方案 B（只写进档案不显示，界面无感知） |
| 旧数据 `hook_type=无` 但 `hook` 有文本的展示 | 方案 A（已选）：所有钩子消费点统一按 `isHook(c)`；图中不画钩子章、悬停/列表显示「无钩子」、章节面板不展示这段文本；档案文本保留不回写 | 统一判定避免图表/列表/面板各说各话；旧数据无法改 | 方案 B（保留旧文本显示、只改指标，界面仍把无钩子章当钩子） |
| `hook_p` 存在但 `hook` 缺失/为空或 `hook_type` 非五类枚举 | 方案 A（已选）：`lint_batch` warning（仅 `hook_p` 存在时触发，旧书零噪音），提示补全三字段或删掉 `hook_p` | 防止孤儿证据生成/展示；warning 不阻断 | 不校验（merge 仍可能生成无主 `hook_evidence`）；error（过严阻断） |
| `chapters/` 目录不存在但批次含 `hook_p`（如投影/手工目录 merge） | 方案 A（已选）：`merge` 明确报错退出，提示缺原文无法回填 `hook_evidence`；仅在没有 `hook_p` 时保持现状跳过 | 避免静默丢证据或留下无法回填的 `hook_p` | 静默保留 `hook_p` 不生成证据；忽略 `hook_p` |

## 5. 影响范围、风险与回滚

- 影响：`scripts/batch_template.md`、`scripts/novel_atlas/contracts.py`、`scripts/novel_atlas/lint.py`、`scripts/novel_atlas/diagnostics.py`（新增 `hook_p` 合法性与章末位置、孤儿 `hook_p` 的码）、`scripts/novel_atlas/merge/chapters.py` 与 `merge/pipeline.py`（传入 `chapters_dir` 回填证据；含 `hook_p` 但缺 `chapters/` 时报错退出）、`scripts/novel_atlas/evidence.py` / `validate.py`（落档后的 `hook_evidence` 复用 `EvidenceChecker` 核对坐标与引文，旧书无该字段则跳过）、`scripts/compare.py`、`scripts/novel_atlas/export/common.py`、`template/80-analysis.js`（统一 `isHook` 驱动钩子率、`hookPath`、悬停文案、章节列表 `.ch-hook`、钩子芯片与章节面板证据展示）、`template/viewer.html`（如需新节点/样式，按 `template/README.md` 约定）、`skills/novel-atlas/references/schema.md`（生成块 + 最终档案章节字段表）、`skills/novel-atlas/references/compare.md`、相关测试、`CHANGELOG.md`、`VERSION`（按发布规则）。
- 保持不变：既有字段名与类型不变（只新增可选 `hook_p` / `hook_evidence`）、`lint_batch` 既有错误码不变（只新增 `hook_p` 专用码）、存量数据的 tension 值、其它节奏/伏笔指标；旧书无 `hook_p` 时 `merge` 产物逐字节不变。
- 主要风险：
  - 三处实现漂移 → 同一组章节夹具在 Python 两处与 JS 一处断言同值。
  - 口径变更后既有书 / demo 钩子率下降被当成回归 → CHANGELOG 说明并在真实书回归里记录前后数字。
  - 模板加锚点与证据说明超 15,000 字节门禁 → 先算体积，锚点用紧凑表格。
  - 抽取端对锚点理解不一致 → 锚点配典型场景，实施后抽批看分布是否拉开。
  - 段落计数口径漂移（`chapters/` 非空行 vs 批次合并文件含分隔行）→ merge 与 lint 共用非空行口径，测试覆盖分隔行不计段落。
  - `hook_p` 越界或整段引文过长 → lint 报错、quote 截断到 ≤120 字，测试夹具涵盖边界。
- 回滚：单提交回滚；无数据迁移，存量书产物不改。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 单元 · 公式 | 新增用例：同一章节夹具覆盖 `hook` 空 / 非空 × `hook_type` ∈ {悬念, 无, 缺失, 空值}，断言 `compare.metrics()["hook_rate"]` 与 `export.common.hook_rate()` 同值 | 仅 `hook` 非空且 `hook_type` 为非「无」五类枚举时计入；「无」/缺失/空值/非法均不计（方案 B） | 通过（`tests/test_hook_rules.py::HookFormulaTest`） |
| 单元 · JS 同步 | 用同一夹具在构建后的模板/页面上检查钩子率显示，或静态断言公式与 Python 一致；并检查钩子标记（`hookPath`）、悬停文案、章节列表 `.ch-hook`、章节面板芯片都走同一 `isHook` 判定 | 三处指标同值，且 `hook_type=无` 但 `hook` 有文本的章不显示为钩子章/有钩子 | 通过（`ViewerIsHookTest`：结构断言 + node 执行 `isHook` 9 组夹具，覆盖 `hook_type=无`/缺失/空值/非法与空白钩子） |
| 单元 · 钩子证据 | 夹具：`hook_p` 为 0 / 非整数 / 超段数 → error；不在最后 3 段 → warning；`hook` 有文本缺 `hook_p` 不报错；`hook_p` 存在但缺 `hook` 或 `hook_type` 非五类枚举 → 孤儿 warning；merge 回填 `hook_evidence`，quote 为该段逐字前缀、≤120 字、不加省略号并移除 `hook_p`；旧批次无 `hook_p` 产物不变；批次含 `hook_p` 但缺 `chapters/` → merge 报错退出、不产出半份档案 | 与第 4 节口径一致；分隔行不计段数；旧书不触发新告警 | 通过（`HookPLintTest` 6 例、`HookEvidenceTest` 4 例；`hook_p` 非整数/0/越界/布尔均报错，缺 `chapters/` 时 merge 非零退出且不写 atlas） |
| 单元 · 旧数据展示 | 用 `hook` 有文本且 `hook_type=无` 的夹具（如 demo 第 2 章）检查查看器 `isHook` 消费点：钩子率、`hookPath`、悬停文案、章节列表 `.ch-hook`、芯片与章节面板 | 一律显示为无钩子；章节面板不展示该段 hook 文本；档案数据本身未被改写 | 通过（`isHook` 对该夹具返回 false，全部消费点统一走 `isHook`；不改档案） |
| 查看器渲染 | 构建页面打开章节详情：有 `hook_evidence` 的章节在「章末钩子」区多一行 `原文（chN:pM）：quote`；无该字段的旧书/无钩子章布局不变；按 `template/README.md` 做构建后肉眼截图验收 | 样式与现有面板一致，旧数据不破版 | 通过（样例书注入 `hook_evidence` 后构建，无头 Chrome 截图确认面板显示 `原文（ch1:p1）：…`，样式与 `.attrs` 一致；无证据章节不显示）；构建产物 `node --check` 通过 |
| 文档 / 生成块 | `sync_docs.py --check`；`tests/test_batch_input_docs.py`（模板 ≤15,000 字节）；`tests/test_contract_docs.py`（`hook_p` 进批次契约表且模板示例含该键） | 全绿 | 通过（模板 14,852 字节；`sync_docs` / `sync_skills` / `sync_version` 均一致；`test_batch_input_docs` 新增锚点与 `hook_p` 断言通过） |
| 真实书回归 | 改动前后对 `output/遮天`、`output/蛊真人`、`output/凡人修仙传` 跑 `compare.py`（临时输出目录）；用 demo 数据计算钩子率 | 仅钩子率按新口径变化（demo 100%→约 96.1%，遮天 98/100→91/100），其它指标不变；旧书无 `hook_p`，merge 产物不变 | 通过（新钩子率：demo/凡人 96.1%（2348/2443）、遮天 91%（91/100）、蛊真人 92.2%（2104/2283）；遮天/蛊真人临时副本重跑 merge，atlas 与 progress 逐字节一致、`hook_evidence` 计数 0，仅 merge-log 有既存 4.64 字段差异；凡人差异来自既存批次数据，不涉及本变更） |
| 全量门禁 | `.venv/Scripts/python.exe -m unittest discover -s tests`；`release_check.py` | 全绿 | 通过（1330 项 OK，1 skipped；release_check 通过 4.66.0） |
| 重装验证 | 按 AGENTS.md 打包解压到临时目录，检查模板与文档为新版，跑 validate / compare 一处 | 包内行为与仓库一致 | 通过（`pack_skill.py` 167 文件；临时解压含 `na_hook_rules.py`、模板含 `hook_p`/锚点、schema 含 `hook_evidence`；validate / compare 均退出 0；用户级 `~/.workbuddy/skills/novel-atlas` 已更新到 4.66.0） |

## 7. 决策记录

- 2027-01-02：issue #4 拆成两份 WIP。本份覆盖其「tension 无锚点」与「钩子率口径过宽」两项；伏笔回收口径单列另一份。用户确认「先拆成两份 wip，细节慢慢敲定」。
- 2027-01-02：现状核实完成（见第 3 节）：tension 只有值域说明、跨书分布漂移；三处钩子率实现仅判 `hook` 非空，demo 与三本真实书均存在 `hook 非空但 hook_type=无`；钩子判定无标准；非法 `hook_type` 被 merge 回退为「无」。其余细节在后续 grill 逐轮敲定。
- 2027-01-02：用户拍板 tension 锚点采用五档（0.1–0.2 / 0.3–0.4 / 0.5–0.6 / 0.7–0.8 / 0.9–1.0），并同意「区间为语义档、档内微调」（0.05 粒度，如 0.7 / 0.75 / 0.8，不写两位以上小数）。锚点表与判定原则见第 4 节。
- 2027-01-02：用户选 A 作为 tension 分布自检形态：规则写进模板让抽取 agent 交批前自查（高分扎堆且非连续高潮时复核），不加 lint 警告；方案 B（lint warning）与方案 C（不做）被否，B 留作后续效果不足时的备选。
- 2027-01-02：用户选 A 作为钩子判定标准：限定章末最后 1–2 段 / 最后一个场景收尾，列五类算钩子、四类不算的情形与写法要求，写入模板与契约文档。方案 B（更严）/ C（更宽）被否。
- 2027-01-02：用户选 B 作为缺省 `hook_type` 口径：钩子率分子要求 `hook` 非空且 `hook_type` 为非「无」五类枚举；缺失、空值、非法、「无」均不计。方案 A（缺省按有钩）被否。用户同时确认 tension 判定标准 1A。`hook` 非空但 type=无 是否加 lint 后定为不加。
- 2027-01-02：用户指出不算钩子时两字段可以不写；核实 `hook` / `hook_type` 在 contracts 均可选、`lint.py:488-493` 不要求必填、`merge/chapters.py:53-54` 落档时会把缺失的 `hook_type` 归一为「无」。采纳：模板规则写「不算钩子时两字段都省略」；落档后档案里仍是 `hook_type: "无"`（既有归一行为，不改 merge）。
- 2027-01-02：用户选 A 作为 lint 提示方案：不为（不含 `hook_p` 的）`hook` 与 `hook_type` 不一致加 lint 校验/警告，只靠模板规范约束；方案 B（普遍 warning）与 C（error）被否。后续新增的孤儿 `hook_p` warning 只针对存在 `hook_p` 的章，与此不冲突。
- 2027-01-02：用户追加需求：给 hook 增加章末段落证据。经讨论否决「模型直接写 {coordinate, quote}」（浪费输出 token、可能抄错）；确定由模型只写段落号、脚本按原文回填。用户定三点：① 字段用 `hook_p`（int，章内非空行段号），merge 落档生成 `hook_evidence` 并移除 `hook_p`；② 回填 quote 截断至 ≤120 字；③ 加校验：段号非法 error、不在最后 3 段 warning，缺失 `hook_p` 不强制。查看器展示后续在下一轮敲定。
- 2027-01-02：用户确认回填引文按 ≤120 字截断；查看器方案选 A：在章节面板钩子区展示原文证据（chN:pM + 引文）。
- 2027-01-02：复查方案时补充三项边界事项（下一轮均已敲定）：① 查看器 `hookPath` / 悬停文案 / 章节列表 `.ch-hook` / 芯片 / 面板都消费 `hook`，需与钩子率共用 `isHook` 判定，含旧数据 `hook_type=无` 但有文本的展示口径；② `hook_p` 存在但缺 `hook` 或 `hook_type` 非五类时的 lint/merge 行为；③ `chapters/` 不存在但批次含 `hook_p` 时 merge 行为。`quote` 明确为逐字前缀、不加省略号。
- 2027-01-02：用户对三项边界口径全部选 A：① 旧数据 `hook_type=无` 但 `hook` 有文本的章在所有钩子消费点（指标、钩子标记、悬停、列表、芯片、章节面板）一律按 `isHook` 显示为无钩子，面板不展示该段文本，档案文本保留不回写；② `hook_p` 存在但缺 `hook` 或 `hook_type` 非五类枚举时，`lint_batch` 给 warning（仅 `hook_p` 存在时触发），提示补全或删掉 `hook_p`；③ 书目录缺 `chapters/` 但批次含 `hook_p` 时 `merge` 明确报错退出（无 `hook_p` 时保持现状跳过）。
- 2027-01-02：用户确认两项非目标：不做 tension 四维子分、不做钩子强度分级。用户并指出「五档像钩子分级」——核实后澄清：五档表是既有 0–1 `tension` 字段的锚点尺子（不新增字段、不新增强度档），而「钩子强度分级」指给钩子新增强度字段/等级，本次不做。该澄清写入第 1 节与关键决策表。本份 WIP 的 grill 全部结束，进入实现。`validate` 对落档 `hook_evidence` 复用现有证据校验已写入第 4 节与影响范围。
