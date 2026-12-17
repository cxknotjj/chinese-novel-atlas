# 概念可见性与同名提示：catalog 概念目录、概念别名归并、同名异类聚合告警与 L1 根置顶

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-17 |
| 所属模块 | scripts |
| 需求来源 | 用户原话（跨批/跨表命名碰撞 A②③ + 设定类概念系统性漏抽 B②）+ 评估结论 |

## 1. 原始诉求

> **A. 跨批 / 跨表命名碰撞**
> - ② `lint --all` 增一条「同一名称出现在不同 kind/collection → warning」（现在只查 id 跨表重名，不查同名异类）；
> - ③ `catalog.py` 的地点节把**合法根节点白名单**（南疆 / 中土）显式置顶，减少 root 名写错。
> **B. 设定类概念系统性漏抽**
> - ② 给 concept 加 `aliases` + merge 归一（目前概念合并是纯按名精确匹配，没有别名）——旧独有 21 条同义概念就是因为没有别名归并只能一条条人工判断。

核对结论（2026-12-17 评估）：`catalog.py` 目前**没有概念目录段**，子 agent 看不到前面批次已抽的 concepts，同义异名在结构上必然发生；`contracts.py`/`schema.md` 已有 `concepts[].aliases` 字段但 `merge_concepts` 只按 `(kind, 正名)` 精确匹配、模板示例也没写 aliases；`lint.check_cross_batch` 只查 id 跨表重名与实体 id/正名对应，不查同名异类；catalog 地点节按首现章排序，L1 根节点（南疆、中土）埋在 60 条地点中后段。四本书实测同名异类：复测 2 条、凡人 10 条、遮天 0 条、蛊真人 57 条（32 条为 `creature` vs `item`），且「势力实体 + 同名驻地地点」是模板明确允许的，必须排除。用户确认按此方案实施；关键词扫描提示（B①）另行离线实验，不在本次范围。

## 2. 目标与边界

**目标**

- `catalog.py` 新增「已登场概念目录（id｜kind｜正名｜别名）」段（dry-run 调 `merge_concepts` 拿归并后概念），支持 legacy / 预算压缩 / 全量索引三条路径；模板新增 `{{CONCEPTS}}` 占位符，`analyze.md` 改为六节。
- `merge_concepts` 同 kind 内按正名/别名并簇：被并掉的正名与别名并入保留条目的 `aliases`；`desc` / `rules` / `limits` / `collection` / `attrs` / `first_ch` 沿用现有合并规则；跨 kind 不并；单字别名与通用词（设定/功法/招式/等级/品级/制度/规矩等）不参与并簇。
- `lint --all` 新增同名跨类聚合 warning：按「集合:类型/类别」组合汇总计数并最多列 5 个例子；排除 `entity:org` + `place`（模板允许势力实体与驻地地点同名）。
- `catalog.py` 地点节头加一行 `L1 根节点：…（parent 只能指向这些或本目录已列出的地点）`（legacy / 预算 / 全量三路径一致）。
- 模板补充：概念 kind 例子（`technique` 九转玄功、`item_grade` 黄玄地天/凡品灵品仙品、`organization_rule` 宗门贡献点制度、`worldview` 灵气复苏）、同义别称写 `aliases`、沿用目录已有概念 id/正名；JSON 示例 concepts 加 `aliases`。

**非目标**

- 不做 B① 关键词扫描提示（另行离线实验）。
- 不改伏笔 id（另开 WIP `20261217-foreshadow-derived-id`）。
- 不改 `prune_concept_duplicates`、图鉴 assign、页面/导出渲染。
- 不引入概念 id 派生（concepts 仍显式 `c_<slug>`）。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| catalog 没有概念目录 | `catalog.py` 输出段只有境界 / 实体 / 地点 / 未回收伏笔 / 图鉴；`batch_template.md` 占位符无 `{{CONCEPTS}}` | 子 agent 看不到前面批次已抽概念，同义异名与重复在结构上必然发生 |
| concepts.aliases 已声明但无人用 | `contracts.py:120`、`schema.md` concepts 表有 `aliases`；`merge/concepts.py` 只按 `(kind, norm(name))` 合并；模板示例无 `aliases`；复测/旧书 concepts 均 0 条 aliases | 字段是空壳，别名归并缺实现与使用口径 |
| 同名异类无人查 | `lint.py` `check_cross_batch` 只查 id 跨表重名（line 639）与实体 id/正名（line 688+） | 天元宝莲（creature vs item）、迷津雾（concept vs creature）只能到 merge 后人工发现 |
| 同名异类逐条告警会刷屏 | 实测 atlas：复测 2、凡人 10、遮天 0、蛊真人 57（entity 异类 32 条多为蛊虫 creature/item）；`entity:org` + `place` 同名是模板允许的合法结构 | 必须按组合聚合 + 排除 org/place |
| 地点节根节点不显眼 | `catalog-batch-20.md` 地点 60 条按首现章排，南疆/中土在第 252/259 行 | 模型写 `parent=中洲` 这类错 root 名不奇怪；节头显式列出 L1 根 |
| catalog 有预算与短书契约 | `_legacy_body` / `_budget_body` / `_full_body` 三路径；`test_catalog` 有 32k 默认预算与 425 字符小预算用例；analyze.md 写「短书的目录与旧版逐字节一致」 | 加段与加行要同步三路径、预算收缩顺序与测试；短书逐字节承诺需改为「legacy 不省略条目」 |

## 4. 方案

1. **`merge/concepts.py`**：拆出 `_concept_names`（正名 + 长度≥2 的别名，排除通用词）与 `_absorb_concept`（现有字段合并 + 并入被并条目的正名/别名到 `aliases`）；`merge_concepts` 先按 `(kind, norm(name))` 精确合并，再在同 kind 内用并查集按「正名/别名交集」并簇（保留最先出现的条目为基），`taken_ids` 与 `c_` id 去重逻辑不变。
2. **`catalog.py`**：`_collect` 调 `merge_concepts(pairs, taken_ids=…)` 并写入 `counts["concepts"]`；新增 `_concept_line` 与 `_concepts_section`；legacy / 预算 / 全量三路径都输出概念节（预算路径按窗口相关性排序、可收缩条数 `concept_n`，收缩顺序 alias → ent → concept → fore → place）；`_header` 加「概念 N」；`MAX_CONCEPTS = 200`；`_legacy_truncated` 计入概念超限；地点节头在三条路径统一加 `_place_root_line()`。
3. **`lint.py` `check_cross_batch`**：收集 entities（`entity:<type>`）、concepts（`concept:<kind>`）、places（`place`）的归一化名称；同一名称出现 ≥2 个不同标签且组合不是 `{entity:org, place}` 时，按组合聚合成一条 warning（含处数、前 5 个例子、处理建议）。
4. **`batch_template.md`**：占位符列表加 `{{CONCEPTS}}`；新增「## 已登场概念目录（id｜kind｜正名｜别名）」节；补充要求 concepts 条目补 kind 例子、沿用目录 id/正名、同义别称写 `aliases`；JSON 示例 concepts 加 `"aliases":["别名"]`。
5. **`skills/novel-atlas/references/analyze.md`**：第 3 步改「六节」并列出 `{{CONCEPTS}}`；把「短书的目录与旧版逐字节一致」改为「未触发截断的书不省略条目」并说明新增概念目录与 L1 根节点行；`catalog.py` 文档串同步。
6. **测试**：新增 `tests/test_concepts_catalog.py`（别名并簇各分支、跨 kind 不并、通用/单字别名跳过、catalog 概念节与 L1 根、预算路径与 counts、lint 同名聚合与 org+place 排除）；更新 `test_catalog.py` 小预算阈值/断言、`test_batch_input_docs.py` 占位符清单。

## 5. 影响范围、风险与回滚

- 影响：`scripts/novel_atlas/merge/concepts.py`、`scripts/catalog.py`、`scripts/novel_atlas/lint.py`、`scripts/batch_template.md`、`skills/novel-atlas/references/{analyze.md,schema.md}`、`tests/`；skill 副本经 `sync_skills.py` 同步。
- 保持不变：concepts id 显式要求、图鉴 assign / prune、页面/导出、伏笔/实体/地点规则、既有错误码。
- 主要风险：
  - 别名误并（如「功法」「杀招」这类泛称被写成别名）→ 通用词表 + 单字别名跳过；跨 kind 不并；真实书重跑 merge 核对概念条数与别名。
  - 同名异类 warning 刷屏 → 聚合 + 排除 org/place；真实书核对告警行数。
  - catalog 变长挤占预算 → 概念节进入可收缩队列，排在实体之后、伏笔与地点之前；真实书核对 32k 内地点/伏笔仍全可见。
- 回滚：回滚提交即可；catalog 为只读派生，无数据迁移。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 单元 / 契约 | `python -m pytest tests/test_concepts_catalog.py tests/test_catalog.py tests/test_batch_input_docs.py -q` | 别名并簇、catalog 三路径、同名聚合、模板占位符 | 通过：40 passed（含新增 `test_concepts_catalog.py` 14 项） |
| 真实书回归 | 对复测书重跑 `catalog.py --before batch-20`、`lint_batch.py --all`；凡人/蛊真人跑默认 catalog 看预算 | 概念目录出现且不超预算；同名告警聚合为少数行 | 通过：复测目录出现「已登场概念目录」与「L1 根节点：南疆、中土」；`--all` 警告 11 条，其中同名跨类 3 条（生机叶、元泉、天元宝莲），每组合 1 行；凡人 31,974 字符 / 蛊真人 31,990 字符（<32k），地点 217/222、伏笔 237/348 全部可见，概念 306/334 进入预算排序 |
| 全量测试 | `python -m unittest discover -s tests` | 全绿 | 通过：814 tests OK |
| 重装验证 | `pack_skill.py` 打包解压，包内跑 catalog/lint | 干净包可用、指纹一致 | 通过：145 文件 / 1.82 MB；包内 catalog 输出含概念目录段、lint 输出同名跨类告警；`sync_skills.py --check` 指纹 99a82e50f433、`release_check.py` 与 `validate.py --book output/fictional` 通过 |

## 7. 决策记录

- 2026-12-17：创建 WIP。用户确认按评估结论实施：catalog 概念目录 + 概念别名并簇 + 同名异类聚合 warning + L1 根置顶；关键词扫描另行实验。
- 2026-12-17：同名异类用「按组合聚合 + 排除 entity:org↔place」而非逐条告警（实测蛊真人 57 条同名异类，逐条不可用）；别名并簇限定同 kind、跳过单字与通用词。
- 2026-12-17（实施补充）：`catalog.py` 的 legacy 路径不再声称「与旧版逐字节一致」——概念目录段与 L1 根节点行对所有书生效，`analyze.md` 与模块文档串同步改为「未触发截断的书不省略条目」；`_header` 增加「概念 N」；预算收缩顺序 alias → 实体 → 概念 → 伏笔 → 地点。`batch_template.md` 增至 12,322 字节（仍在 13,000 门禁内）。
- 2026-12-17（结案）：全部验证通过，方案转 ACTIVE。
