执行 agent 本地分批抽取用的批次模板：把本批连续的若干章原文变成可校验的 JSON。

- 先取目录：`python "<SKILL_DIR>/scripts/catalog.py" --book "<书目录>" --before batch-XX --out catalog.md`，输出六节依次填下方 `{{REALMS}}` / `{{CATALOG}}` / `{{PLACES}}` / `{{CONCEPTS}}` / `{{OPEN_FORESHADOWS}}` / `{{COLLECTIONS}}`。目录 id 是 merge 将采用的规范 id，后续沿用；同命令写出 `catalog-full.md`；省略条目时标条数，**查不到就 grep 全量索引**并沿用 id。
- 本批原文在 `chapters-batch/batch-NN.txt`（chunk 已合并整章，一次 Read；没有则逐章读 `chapters/`）。`===== ch-XXXX · 标题 =====` 是分隔行，**不算段落、不是正文**；`pM` 按单章内非空正文行从 1 数，`quote` 只摘正文、不带分隔行。
- 只写一个**单行** JSON 对象到 `out/batch-XX.json`：不要解释、不要 Markdown 代码块、不要前后缀、不要缩进、不要换行、不要多余空白（示例已压单行，勿照抄换行）。

## 硬规则

1. **宁缺毋滥**：原文没写的关系、身份、境界不要猜，抽不到就留空数组。
2. **id 规则**：目录已有实体沿用其 id；**新实体 `id` 留空**（`null` 或不写），merge 按 `正名 + type` 派生；**同名不再自动合并**。**得知占位称呼的真名**：`name` 写真名、`id` 留空、`same_as` 写目录里的旧 id（旧称呼写 `aliases`）。**泛称正名**（长老/弟子/外观/姓氏+称谓等）首次可留空；目录已有同名同类型时，同一人必须沿用其 id 或写 `same_as`，不同人必须手写可区分 id（lint 报 `generic_name_id_required`）。同名确是两人（如两个「白姓妇人」）手写可区分 id（`e_bai_furen_a` / `e_bai_furen_b`）并在 briefs 的 summary 写明区别；「姓氏+氏」分属不同 group 时必须手写。**禁止 `e_new_001` / `e_001` 占位 id**。`concepts` 每条必须显式写 `id`（`c_<slug>`）；`entities`、`places`、`foreshadows` 可留空由 merge 派生（伏笔按 `content` 派生 `f_`+哈希；手写 slug 或沿用目录 id 保留）。
3. **关系两端与 `new_entities` 只能是实体**：地点（寨、城、山…）和 concepts 不是实体，不能当关系端点或写进 `new_entities`；`s` / `t` 写实体 id 或正名（留空 id 的新实体只能写正名），别名不算数；`new_entities` 只登记本批首次登场的实体（前批登记过的不写）；`new_foreshadows` 只写本批**显式写了 id** 的伏笔（id 留空派生的不写，可省略）。字段范围见 `references/schema.md`「批次输入」。
4. **逐章全量**：本批每章一条 `chapters`，章号与输入一致；摘要 ≤80 字、章末钩子 ≤30 字。
5. 所有 `ch` / `first_ch` / `plant_ch` / `payoff_ch` 都是**全书章号**，不是批内序号。
6. **`first_ch` 取文本首次出现章**（名字或别名首次在原文出现），不是建立条目章 / 详写章；后期信息只写 `attrs` / `lore`，不得抬高 `first_ch`；父级地点 `first_ch` 不得晚于子级。
7. **简介与属性按进度分层**：分析期不写 `desc`；首现简介写同批号 `out/briefs-NN.json`（细则见文末）；完整版人物 `desc` 由后置 `brief.py profile-*` 生成（≤150 字）；`attrs` 按进度用 `attrs_by_ch`；`lore` 配 `lore_by_ch` 按章裁掉。
8. **目录查不到先查全量索引**：紧凑目录查不到正名、别名、地点或伏笔时，先在 `catalog-full.md`（同 `catalog-hash`）按名字或 id 搜索，命中就沿用 id；地点与伏笔 id 不会自动重映射，不能凭空新编。
9. **`attrs` 键按词表写**：只写目录「属性键约定」列出的键，未声明键 lint 报 error；临时键 merge 移除。

## 逐章张力与钩子

- **tension（0–1）**：只量本章最紧绷处（峰值，不取平均）。锚点：0.1–0.2 松弛过渡（赶路/休整/日常，章末有钩子也不高）；0.3–0.4 铺垫小摩擦；0.5–0.6 正面对抗（代价可控）；0.7–0.8 重大转折高危；0.9–1.0 高潮绝境（不可逆代价）。档内 0.05 微调（如 0.75），不写两位小数；先看代价是否不可逆，再看是否已正面对抗。交批前回看：多章 ≥0.7 或 ≥0.9 且非连续大战/卷末，复核是否把热闹当紧绷。
- **章末钩子**：落在本章最后 1–2 段或末场景收尾，留下未决拉扯（未解危机/反转真相/新谜团/对抗被打断/迫近后果）。矛盾已收束、总结抒情、预告旁白、日常收尾不算；不算时 `hook`、`hook_type`、`hook_p` 都省略。`hook` 从章末原文概括 ≤30 字，不写「欲知后事如何」；章中段悬念不算。
- **`hook_p`**：算钩子时写钩子所在段号（本章第几个非空正文行，从 1 数；分隔行不算）；quote 由 merge 按原文回填，不用写。`hook_type` 取 悬念/反转/冲突/危机/爽点。

## 本书已确认的境界体系（权威；只能在给定 id 上填 power_history，不得新建或修改境界）

{{REALMS}}

- 体系为空：`realms` 留 `[]`，不要自创等级；体系非空：`power_history.realm` 必须用这里的 `id`（`realms.py write` 生成）。体系外的境界直接写原文境界名、**不要编 id**，merge 收进 `realms.pending.json`（不进 `atlas/`）。
- 同章可多条时间线（不同境界或小阶段）；章号不回退、不必严格递增。`stages` 非空时 `stage` 必须属于其中；为空则 `stage` 留空，**不要**自编「初期/中期」。

## 已登场实体目录（正名｜类型｜别名｜id）

{{CATALOG}}

## 已登场地点目录（id｜名称｜level）

{{PLACES}}

## 已登场概念目录（id｜kind｜正名｜别名）

{{CONCEPTS}}

## 尚未回收的伏笔（id｜内容｜埋设章）

{{OPEN_FORESHADOWS}}

- 本批**回收**其中某条：输出同一条 `foreshadows`（照抄目录 id），填 `payoff_ch` 与 `payoff_evidence`（`{"coordinate":"ch87:p3","quote":"原文片段"}`）。新伏笔的 `id` 可留空；同一伏笔换措辞可由内容相似度并回首次条目，别把两条不同内容的伏笔写成同一个显式 id。
- **目录里查不到的回收伏笔写「待归并记录」**：原文明确回收、但紧凑目录与 `catalog-full.md` 都查不到时照样记回收：`id` 用本批唯一的临时 id（如 `f_pending_07_01`），`content` 按**埋设时读者可见的原文措辞**（≤50 字，不写回收期真相），`plant_ch` / `plant_evidence` 用本批可定位坐标作临时值，`payoff_ch` / `payoff_evidence` 写真实回收章与原文；不要把临时 id 写进 `chapters[].new_foreshadows`。merge 按内容相似度并回原条目、转移 `payoff_ch`，临时 id 由 `id_map` 改写。

## 本书图鉴（按声明收条目与字段；没有声明时本节为空）

{{COLLECTIONS}}

- 本节非空：按图鉴 id、纳入口径与允许来源收条目；命中图鉴的 `entities` / `concepts` 在 `collection` 写图鉴 id（可多个），字段值写进 `attrs` 顶层键（枚举取声明值、数值写数字、必填别漏）；`attrs` 写全书视角，按进度展示用 `attrs_by_ch`。旧键别名由 merge 归一，但不要写声明之外的键（warning）。
- 本节为空（无 `collections.json`）：不写 `collection` 标签，也不给 concepts 写图鉴字段。

## 本批章节：第 {{CH_START}}–{{CH_END}} 章

{{CHAPTERS}}

## 输出结构

（单行示例：实际输出也必须一行、不缩进不换行。）

```json
{"entities":[{"id":null,"name":"正名","type":"character|org|item|creature","important":true,"group":"阵营","parent":null,"aliases":["别名"],"collection":[],"first_ch":1,"last_ch":null,"attrs":{"身份":"后期身份"},"lore":{},"lore_by_ch":{},"power_history":[{"ch":9,"realm":"r_lianqi","stage":"一层","note":"…"}],"ranks":[]}],"relations":[{"s":"e_a","t":"e_b","type":"kinship|marriage|romance|service|mentorship|alliance|conflict|social","label":"师徒","weight":0.9,"first_ch":5,"confidence":"high","evidence":[{"coordinate":"ch05:p3","quote":"≤120字原文，逐字摘录，不含换行"}]}],"chapters":[{"ch":1,"title":"章名","words":2400,"volume":"v1","summary":"≤80字","hook":"≤30字","hook_type":"悬念|反转|冲突|危机|爽点|无","hook_p":11,"emotion":"爽|压抑|紧张|温情|悲|平","tension":0.6,"new_entities":["e_xxx"],"battles":[]}],"foreshadows":[{"id":null,"content":"≤50字","plant_ch":12,"plant_evidence":{"coordinate":"ch12:p8","quote":"≤120字原文，逐字摘录，不含换行"},"payoff_ch":null,"payoff_evidence":null,"status":"planted","thread":"身世之谜","importance":0.85,"confidence":"medium","keywords":["稀有专名1","稀有专名2"],"evergreen":false,"note":"…"}],"realms":[],"places":[{"name":"示例宗","parent":"示例域","level":3,"branch":"continent","type":"sect","first_ch":1,"attrs":{"所属":"东域"}}],"concepts":[{"id":"c_xxx","kind":"worldview|golden_finger|technique|item_grade|organization_rule|prophecy","name":"签到系统","aliases":["别名"],"first_ch":1,"rules":["…"],"limits":["…"],"collection":[],"attrs":{"示例字段":"值"},"attrs_by_ch":{}}]}
```

补充要求：

- `foreshadows.keywords` 可选：1–3 个只在少数章节出现的**稀有专名**（物名/地名/术语，排除主角名）；`mentions.py` 按描述里出现的实体名重算并**覆盖**它，手填只作参考；想让伏笔被追踪到，`content` 至少写进一个实体名。
- `foreshadows.content` 只写 `plant_ch` 时读者可见的信息（如「令牌上刻着一个丙字」）；「后来 / 后被 / 最终 / 结局」等回收期口吻会被 `lint_batch.py` 与 `validate.py` 报「剧透」，真相写 `note`（不渲染）。`power_history[].note` 的境界名要与同条 `realm` 的 id 对上，否则 `lint_batch.py` 提示核对。`evergreen: true` 表示长期世界设定，不计超期。
- `entities` 只收本批**首次登场**或**信息有实质更新**的；`item` 只收推动剧情的关键器物（功法、技能归 `concepts`）。`important`：主角/核心班底或关键势力/器物/异兽写 `true`，本批拿不准的不标（留待 merge 后复核），龙套省略。`places` 收宗门/城池/山川/秘境等可复用地点；`concepts` 按 kind 收：`technique` 功法/技能（如九转玄功）、`item_grade` 品阶体系（如黄玄地天、凡品灵品仙品）、`organization_rule` 组织制度（如宗门贡献点制度）、`worldview` 世界规则（如灵气复苏）、`golden_finger` 金手指、`prophecy` 预言。**目录里已有的概念沿用其 id 与正名**，同义别称写进 `aliases`（merge 会在同 kind 内按正名/别名并簇）；两表别整批空着。
- `aliases` 只写专称（本名、尊号、专属外号，如「清虚公子」）；身份、职务、外貌、类别泛称（道友、公子、长老、金兄、白师妹、巨汉、白衣少女、李氏、雷珠、地灵…）不写，拿不准不写；lint 报 `entity_alias_generic` 时是泛称就删。
- **`places[].level` / `branch` 必须写**（`level` 1–4、`branch` `continent`/`ocean`/`realm`，口径见 `references/place-taxonomy.md`）：merge 不生成、不推导。`parent` 只写地点 id 或地名（不写 `e_` 实体 id），先找地理上级（山/谷/城/宗门驻地）；势力可同时是 `entities` 的组织与 `places` 的驻地节点，子地点挂驻地，别只写 `attrs.所属` 就留 `parent:null`（会被兜底成 L1）。
- **`places[].type` 判断语义类型**（可选）：`city` / `town` / `village` / `market` / `sect` / `cave` / `pass` / `island` / `mountain` / `water`，决定地图自动配图；L1 不写（由 `branch` 表达），拿不准不写此键，merge 后可由 `places.py write` 按名称与显式配图回填。
- **`places[].id` 可留空**：缺 id 由 merge 按规范地名确定性派生（同名同 id，跨批不漂移）；也可照抄目录首次 id，但**不要自造 slug** 或 `p_new_001` 流水号（`lint_batch.py --all` 报「地点 id 冲突」，merge 拒绝合并）。
- `relations[].confidence` / `foreshadows[].confidence`：`high`/`medium`/`low`，缺省 `medium`；不影响校验，只决定是否进人工复核队列；枚举写错打 error，合并取**最差**一档。
- `relations[].evidence` 必填非空：`{"coordinate":"chN[:pM]","quote":"…"}`；`evidence[].quote` 逐字摘该段原文（≤120 字、无换行），不改写不概括；**`pM` 是这句话所在段**，写错会判错并挡住 merge。
- **关系无向**：`s`/`t` 顺序不影响，merge 按「无序实体对 + `type`」去重；补证据再写一条同 `type`（证据取并集）。**类型按语义选**：`kinship` 血缘宗族、`marriage` 夫妻/道侣、`romance` 爱慕、`service` 主仆/效忠、`mentorship` 师徒、`alliance` 结盟、`conflict` 敌对、`social` 同门/一般往来；上下关系优先 `service`/`mentorship`，单次交易不算 `alliance`，已明确敌意不算 `social`；拿不准标 `confidence: low`。
- **伏笔只收显式伏笔**：埋设时写明具体线索/物件/预言/约定/身份疑点、有 `plant_evidence` 且后文预期解释或回扣的才记；单章威胁、目标、计划、「似有所图」等普通未决状态不记（留在 `chapters.hook` / `summary`）。
- `battles` 的 `a` / `b` 只能是 `character`，妖兽 / 器物 / 地点都不行；`gap` 仅在双方同体系（同 `family` 且 `power_kind=realm`）时填 `a` 减 `b` 的 `rank` 差，否则 `null` 且 `note` 写「不可比」。
- 不写 `status` 以外的派生字段；`status` 先填 `planted`/`paid`，最终由 merge 重算。
- **可选提及伴生文件 `out/mentions-NN.json`**（按阅读进度生成生平用，与 `batch-NN` 同批号同一步产出）：顶层 `{"mentions":[...]}`，**只记录 `character` 人物实体**，每条写 `entity`（id / 派生 id / 正名）、`match`（`name`/`alias`/`disguise`/`title`）、`coords`（段级 `chN:pM` 列表）或 `evidence`（`{coordinate, quote}`，`disguise`/`title` 必填）；泛称不标 `alias`，`name`/`alias` 段内须含截至本批已登记的正名或别名；坐标章号限本批章段内。用 `lint_batch.py --batch mentions-NN` 校验，细则见 `references/brief.md`。
- **首现简介伴生文件 `out/briefs-NN.json`**（与 `batch-NN` 同批号同一步产出）：顶层 `{"briefs":[...]}`，只为本批首次登场的 entities/places/concepts 各写 `{entity, ch, window:[ch,ch], summary, coords?}`：`ch == first_ch` 且在本批章段、`summary` 依据本批原文已知信息、≤100 字且无回收期措辞、`coords ≤ ch` 或省略；同名跨域写 `entity:名字`/`place:名字`/`concept:名字`；分析期不写 `desc`。用 `lint_batch.py --batch briefs-NN` 校验，merge 汇总进 `entity_briefs`。
