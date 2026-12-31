# 实体同身份链接（same_as 显式键 + 同有效 id 兼容）与派生 id 对齐最终正名

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-31 |
| 所属模块 | scripts |
| 需求来源 | 用户原话「早期派生 id 因为背景不详的原因，很容易出现撞车的情况，这个该怎么解决」→「让 ai 判断谁是正名，以正名实体为主体合并可行吗」→「新增一个键用来存储实体 id，表明他俩是同一实体」→「可以，那就按你说的来」 |

## 1. 原始诉求

4.60.0 扩充泛称别名判定后，在凡人副本重跑 `merge.py` 拆出 4 个「同源 id 被拆成 _2」的重复实体（`严氏`/`严氏_2`、`黑凤族妖女`/`筱虹`（`e_5342ce00`/`e_5342ce00_2`）、`许仙子`/`许芊羽`（`e_ff169eeb`/`e_ff169eeb_2`）、`血痣青年`/`陇东`（`e_6b564ca2`/`e_6b564ca2_2`）），蛊真人有 1 例（`商家太上大长老`/`商无界`）。根因是：早期批次不知道真名，用占位称呼（`黑凤族妖女`、`许仙子`、`血痣青年`、`涂道友`）当正名，`id` 留空由 `merge` 按 `正名 + type` 派生；后续批次知道真名（`筱虹`、`许芊羽`、`陇东`、`涂咬`）后按模板「目录里已有实体沿用其 id」，把真名挂到占位名的派生 id 上。过去靠共享别名把这俩名字连起来，4.60.0 把这类称呼判成泛称后 `alias_stage` 跳过泛称，唯一还带着「这两条是同一实体」信息的就是「同 id」——而 merge 现在并不把同 id 当作身份。

用户逐轮讨论后拍板做一套规则：

1. **新增批次实体字段 `same_as`**（存目标实体 id，显式声明「我和这条是同一实体」），后批知道真名时写 `name=真名, id=null, same_as=早期实体 id`；占位派生 id 不再被真名实体沿用。
2. **merge 同时认两种同身份链接**：`same_as` 显式指向 + 同有效 id（兼容旧批次与沿用 id 的写法），都进并簇。
3. **输出时派生 id 跟最终正名走**：簇定主后，若主记录 id 是 8 位 hex 派生值且不等于 `entity_id(最终正名, type)`，重派 id，旧 id → 新 id 进 `id_map`；手写可读 id 保留。
4. **`pick_head` 加「非泛称正名优先」**：簇里同时有非泛称正名（真名）和泛称正名（占位称呼）时优先后者之外的成员做主记录。

## 2. 目标与边界

**目标**

- `merge` 把「同有效 id」与「`same_as` 指向」都当成同一实体链接并簇，受 `merge_overrides.split` 约束，同批共现/同批异名记冲突不并。
- 新键 `same_as` 进入批次实体契约：`lint_batch.py` 校验（未知 id / 自指 / 同批 / 类型冲突），`catalog.py` 与 merge dry-run 同步生效。
- 输出阶段 8 位 hex 派生 id 与最终正名重派，`id_map` 保留旧 id → 最终 id 映射；手写可读 id（`e_yanshi`、`e_hanli` 等）不动。
- `pick_head` 非泛称正名优先；原书/副本重跑后，凡人 5 组（4 组同 id 多正名 + 严氏同名同 id 不同 group）、蛊真人 1 例合并为单一实体，不再出现 `_2` 并列，catalog 当批目录不再展示同人双实体。
- 三本真实书在临时副本重跑验证；不改 `output/` 原书与 `demo/`。

**非目标**

- 不重抽、不改写存量批次 `out/batch-*.json` 与 `out/mentions-*.json`；不修旧批次 lint error。
- 不改 `is_generic_alias` 词表/规则（4.60.0 已完成）、不改 `--review` 的共享别名剔除、不改 `merge_overrides` 既有三键语义。
- 不改 `entity_id` 哈希算法（不加盐、不换算法、不加长 id）。
- 不改前端模板与页面渲染；本轮不覆盖 `output/` 原书、不重建 `demo/`。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| 三本书「同 id 多正名」规模 | 按有效 id（显式 id 或 null 按 `entity_id(name,type)` 派生）还原批次：凡人 4 例（`e_5342ce00` 黑凤族妖女(派生)/筱虹(显式)、`e_ff169eeb` 许仙子(派生)/许芊羽(显式)、`e_6b564ca2` 血痣青年(派生)/陇东(显式)、`e_d12f4fbe` 涂道友(派生)/涂咬(显式)）；蛊真人 1 例（`e_1e9a65c5` 商家太上大长老(派生)/商无界(显式)）；遮天 0；哈希撞车 0；同批同 id 异名 0 | 不是哈希碰撞，是「占位名派生 id 被真名沿用」 |
| 形成过程 | batch-130 `黑凤族妖女` id=null（派生 `e_5342ce00`）；batch-136+ `筱虹` 显式沿用 `e_5342ce00`；batch-133/134 `许仙子` id=null（派生 `e_ff169eeb`）；batch-176+ `许芊羽` 显式 `e_ff169eeb`；batch-135 `血痣青年` id=null（派生 `e_6b564ca2`）；batch-136+ `陇东` 沿用；batch-161 `涂道友` id=null（派生 `e_d12f4fbe`）；后续 `涂咬` 沿用 | 后批 agent 经 catalog 知道旧实体 id，按模板「目录已有实体沿用其 id」复用；`id` 留空则按本批正名派生 |
| 后批怎么知道是同一人 | batch-176 `许芊羽` 记录 `aliases:["许仙子"]`、batch-136+ `筱虹` `aliases` 含 `黑凤族妖女`、`陇东` `aliases` 含 `血痣青年`——agent 认出了真名并把旧称呼写进 aliases，同时沿用旧 id | 关系是 agent 明确表达的；4.60.0 后这些旧称呼全是泛称，aliases 不参与并簇，同 id 是唯一剩余连接 |
| 旧书成品的 id 名不符实 | 原书 8 位 hex id 且 `id != entity_id(最终正名,type)`: 凡人 2（`许芊羽`、`涂咬`）；蛊真人 6（`山盟蛊`/`洞地蛊`/`东方部族`/`魂灯蛊`/`命牌蛊`/`血绳蛊`，源批次显式写旧 hex、不对应当前派生公式）；重跑副本凡人 1（`涂咬`） | 派生 id 绑在占位名/旧哈希上 |
| merge 现在不认同 id | `cluster.py:18-60` `build_pool` 只按 `(正名,type)` 归并（`GENERIC_NAME_RE` 的 `X氏` 按 `group` 分开，`严氏` 惊蛟会/其他 拆成两条）；`cluster.py:66-79` `UnionFind.id_to_idx` 只是 `ident → 下标` 字典（同 id 后写覆盖）；`alias_stage` 只按非泛称别名 union；`entities.py:90-95` 输出遇 id 冲突自动加 `_2` | 同 id 不是并簇依据；冲突被静默改写成 `_2` |
| 严氏特例 | batch-11/12 `严氏` group=惊蛟会（id `e_yanshi`）；batch-25 `严氏` group=其他（id `e_yanshi`）；旧规则靠共享别名 `四师母` 合并；4.60.0 `四师母` 判泛称（排行亲属），两记录不再并 → `严氏`/`严氏_2` 同名双实体 | `X氏` 按 group 分开的规则碰上了同 id 的手写 id |
| catalog 会自曝脏数据 | `catalog.py:129` dry-run `merge_entities`；`catalog.py:271` 行格式 `正名｜类型｜别名｜id`；用 4.60.0 代码跑 `--before batch-176` 全量目录已出现 `黑凤族妖女｜character｜-｜e_5342ce00` 与 `筱虹｜character｜黑凤族妖女｜e_5342ce00_2` 并列；`_entity_aliases`（`catalog.py:262-264`）过滤泛称后 `许仙子｜character｜-｜e_ff169eeb` 别名栏为 `-` | 后续批次 agent 会看到 `_2` 双实体；修在 `merge_entities` 后目录自动变干净 |
| 主记录选择 | `record.py:136-157` `pick_head` 按 `-freq_count(正名) > first_ch > 批次序`，`merge_overrides.canonical` 可覆盖；旧书最终正名本就是 `许芊羽`/`筱虹`/`陇东`/`涂咬`/`商无界` | 「以正名为主体」已按频次做了，但没排除泛称占位名当日后翻盘（占位名若频次更高会当主记录） |

事实与推断：

- 上述计数来自 `output/凡人修仙传`、`output/蛊真人` 原始 `out/batch-*.json` 的只读统计，以及 `.tmp/merge-verify-460b` 4.60.0 重跑副本的 `atlas/entities.json`；均未改原书。
- 推断：`same_as` 与同 id 并簇后，凡人 2086 实体应降 4（→2082）、蛊真人 2252 降 1（→2251）；`pick_head` 非泛称优先会改变多少既有实体的主正名，需在副本重跑时对比列出。

## 4. 方案

改动落在 `scripts/novel_atlas/merge/{cluster,entities,record}.py`、`scripts/novel_atlas/lint.py`（或 lint 分批检查处）、`scripts/batch_template.md`、四份生成文档与 skill 副本、测试；`catalog.py` 经 dry-run 自动受益（若需校验入口再补）。

1. **批次契约：实体可选字段 `same_as`（string）**
   - 语义：本实体与 `same_as` 指向的「此前批次 / 目录已有实体 id」是同一实体。写完本批 `name` 为最终正名，`id` 留空（按正名派生），`same_as` 填目录里的旧实体 id（显式可读 id 或派生 id 皆可）。单值 string；允许链式（A→B→C，merge 传递并簇）。
   - 不得指向本批实体、自身、未知 id；指向实体类型必须与本实体一致（character↔character）。
   - lint 规则（错误码待定，见决策点）：`same_as_unknown`、`same_as_self_or_same_batch`、`same_as_type_conflict`；同批已有共现的实体指同一人另记冲突（merge 层不并 + `merge_log` 记录，不静默并）。
   - `batch_template.md` 第 2 条 id 规则改写为两层：目录已有实体且同名沿用其 id；得知真名（目录里对应实体当前是占位称呼）→ `name` 写真名、`id` 留空、`same_as` 写旧实体 id，旧称呼写 `aliases`。`schema.md` 批次实体字段表新增 `same_as` 行；`analyze.md` 相关句补一条。
2. **merge 并簇（`cluster.py` / `entities.py`）**
   - 收集同身份链接：
     - **同有效 id**：`build_pool` 后按池记录的有效 id 分组，同 id 的池记录之间 `uf.union`（非 force：受 `split` 约束；同批来源相同时记 `cooccur` 冲突不并）；同 id 跨类型（如 `铜皮蛊` 同时被收成 item 与 creature）不是同一实体的两个正名，不并、记 `type_mismatch` 冲突、沿用原 `_2` 后缀。
     - **`same_as`**：扫描原始批次实体记录，源有效 id = 记录 `id` 或 `entity_id(name, type)`，目标 = `same_as` 值；经 `uf.id_to_idx` 找池下标后 `union`（非 force，同上；目标未知则跳过并打印警告/记入 `merge_log`）。
   - 链接边在 `apply_merge_pairs`（override 白名单 force）之后、`alias_stage` 之前应用；`merge_log` 新增同身份合并记录（`same_as_merges` 列表 + `summary.same_as_merges` / `same_id_merges` 计数，或合一个键，实现时按单一源定）与冲突列表（复用 `alias_conflicts` 结构或独立 `same_as_conflicts`）。
   - `pick_head`（`record.py:141-157`）：`rank(i)` 在频次之前先比较 `is_generic_alias(norm(rec.name))`（非泛称 0 / 泛称 1），其余 `-freq > first_ch > 批次序` 不变；`canonical` override 仍可强制指定。簇内全是泛称正名时退化为原规则。
3. **输出 id 重派（`entities.py`）**
   - 定位：`base = head.get("id") or ...` 之后、冲突 `_2` 循环之前。
   - 规则：`base` 匹配 `^e_[0-9a-f]{8}$` 且 `base != entity_id(head["name"], head.get("type") or "character")` → `base = entity_id(head["name"], type)`；之后再走原有唯一性检查（若仍冲突按现有 `_2` 后缀处理）。
   - 手写可读 id（非 8 位 hex）永不重派。
   - `id_map`：`pending_ids` 的 `ids | {base}` 需同时包含重派前的旧 `base`（当前 `ids` 来自 `_ids`，`base` 是 head 的 id，如重派后 `base` 变了要显式保留旧 head id），两遍写入逻辑不变，保证旧 id 查询能落到新 id。
   - `merge_log` 记录重派清单（如 `id_realign: [{"old":..., "new":...}]` 或计数；仅非空时写，保持无变化书产物字节稳定）。
4. **测试**
   - `tests/test_merge.py` 或新测试模块：先红后绿覆盖——① 两批同 id 不同名（`甲仙子` null 派生 + 后批 `甲真名` 沿用同 id）合为一条且主名/派生 id 正确；② `same_as` 链接合簇（后批 id=null、name 真名、same_as 旧 id）；③ `same_as` 未知 id / 自指 / 同批 → lint error；④ 同批共现阻止合并并记冲突；⑤ `split` 优先于同 id 与 `same_as`；⑥ `pick_head` 非泛称正名优先（泛称占位频次更高也不当主名）；⑦ 派生 id 重派（8hex 且不符 → `entity_id(最终正名)`，`id_map` 旧→新可查；手写可读 id 不动；同名双实体唯一性 `_2` 不变）；⑧ catalog dry-run 不再出现同人双实体/`_2`。
   - 既有 `tests/test_merge.py`、`test_catalog*`、`test_lint*` 回归；按新口径迁移被触及的断言（不批量重写）。
5. **文档与版本**
   - `skills/novel-atlas/references/schema.md`（批次实体字段表、id 派生与同身份段）、`references/analyze.md`、`scripts/batch_template.md`（体积门禁 ≤14250 字节，注意 Windows 换行用 `newline="\n"` 写回）、`error-codes.md`（新 lint 错误码）——`sync_docs.py --write` 生成生成块；`sync_skills.py novel-atlas` 生成扁平副本。
   - 版本升 4.61.0：`VERSION`、`CHANGELOG.md`、`sync_version.py --write`。
6. **真实书验证（只在 `.tmp` 副本）**
   - 复制三本真实书到新 `.tmp` 目录，重跑 `merge.py`，对比：凡人实体 2086→2082、蛊真人 2252→2251、遮天 75 不变；`严氏`/`筱虹`/`许芊羽`/`陇东`/`涂咬`/`商无界` 为单一实体且无 `_2`；`id_map` 旧 id 可查新 id；relations/briefs 引用 0 悬空；relations 数量变化；`pick_head` 主正名变化清单（对比旧新 name 集合）。
   - `catalog.py --before batch-176` 全量目录不再有 `黑凤族妖女｜e_5342ce00` 与 `筱虹｜e_5342ce00_2` 并列；抽查 `--review` 与 `validate.py`。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| 字段名与形态 | **已拍板**：`same_as` 单值 string，指向早期/目录实体 id，允许链式（A→B→C，传递并簇）；lint 三条 error：`same_as_unknown` / `same_as_self_or_same_batch` / `same_as_type_conflict` | 语义清晰、可 lint；`alias_of` 已被 realms 占用 | 多值数组 / 复用 `alias_of` / 复用 `id` |
| `same_as` 与 id 沿用并存与冲突 | **已拍板**：同有效 id 并簇与 `same_as` 都进并簇；`split` 优先；同批异名/共现记冲突不并；记录同时写显式 `id` 与 `same_as` 且指向不同池记录时 lint 报 `same_as_conflict`、merge 记冲突且不做该 `same_as` 链接 | 旧书只有沿用 id，新书写法要兼容过渡 | 冲突时以沿用 id 为准 / 只做 `same_as` 不认同 id |
| `pick_head` 是否加非泛称正名优先 | **已拍板**：加，`is_generic_alias` 作为第一排序键；**实现偏离**：仅两字及以上且 `is_generic_alias` 判泛称的占位称呼才降级（`len(norm(name)) >= 2 and is_generic_alias(name)`），单字正名不降级——`is_generic_alias` 对单字的「泛称」判定是为别名并簇设的（短名当别名易撞），单字作正名（主角单字名）不应被外号/化名压过；簇内全泛称时退化为原规则 | 防止占位称呼（如「甲仙子」「黑凤族妖女」）频次更高时当主名，保证「以正名为主体」 | 不加，只靠 override `canonical` |
| 派生 id 重派范围 | **已拍板**：8 位 hex 且 `!= entity_id(最终正名, type)` 一律重派，含旧哈希实体；手写可读 id 不动；`旧 id → 新 id` 进 `id_map`，`merge_log.id_realign` 仅非空时写 | 形成「hex 派生 id = 最终正名哈希」不变量，杜绝名不符实 | 只重派能追溯到占位名的 id（旧哈希继续错位）/ 不重派只保留旧 id |
| 跨批 `同 id 多正名` 校验 | **实现补充**：`check_cross_batch` 原「实体 id 冲突」error 改为 warning（同 id 现视为同实体链接，merge 并簇选非泛称正名）；同批同 id 仍由单批 `id_duplicate` error 拦住 | 新契约下跨批同 id 异名是合法表达（老写法沿用 id），不能再拦 merge | 维持 error（会拦住老写法沿用 id 的数据） |

## 5. 影响范围、风险与回滚

- 影响：`scripts/novel_atlas/merge/cluster.py`、`entities.py`、`record.py`；`scripts/novel_atlas/lint.py`（新 `same_as` 校验）；`scripts/catalog.py`（经 dry-run 自动变化，检查是否有契约断言）；`scripts/batch_template.md` → `skills/novel-atlas/scripts/` 副本；`skills/novel-atlas/references/{schema,analyze,error-codes}.md` 与生成块；测试；`VERSION`/`CHANGELOG.md`/版本标记。
- 保持不变：`names.py` 泛称判定、`--review`、`merge_overrides` 既有三键、前端模板与 demo、`output/` 原书数据（本轮只在 `.tmp` 副本重跑验证）。
- 主要风险：
  - `pick_head` 加非泛称优先会翻转部分既有簇的主正名 → 副本重跑对比 name 变化清单，逐个核查是否更合理。
  - 派生 id 重派会让少量实体 id 变化（凡人约 2+4 合并簇、蛊真人约 1+6），依赖 `id_map` 的 relations/mentions/briefs/spatial/overrides 需全部走通并在副本验证 0 悬空；`merge_overrides.json` 里用旧 id 写的 `merge`/`split`/`canonical` 若只认最终 id 需核对（`merge`/`split` 查池 `_ids` 应仍命中，`canonical` 查池 id 需验证）。
  - 同有效 id 并簇可能误并「同批异名」错误数据 → 以 `cooccur` 冲突不并 + lint/日志暴露。
  - `same_as` 为新契约，旧 agent 不写不会报错（可选字段），过渡期靠同 id 并兜底。
- 回滚：纯代码/契约/测试/文档改动，回退对应提交即可；不涉及原书数据迁移。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 单元 / 契约 | 新增 `tests/test_merge_identity.py`（先红后绿，27 例）+ `tests/test_merge.py`、`test_merge_identity`、`test_lint_cross`、`test_diagnostics`、`test_merge`、`test_entity_id`、`test_reference_by_name`、`test_important_review` 共 168 例 | 同 id/same_as 并簇、lint 错误码、同批冲突、split 优先、pick_head 非泛称优先、id 重派与 id_map、catalog dry-run 单实体全过；旧断言不批量重写 | 通过（先红 16 失败 + 5 错误，实现后 168 例全绿；`test_lint_cross` 的「同 id 多正名」迁移为 warning 断言；执行中发现同 id 跨类型（蛊真人 25 处，如 `铜皮蛊` item/creature、`毛民` creature/org）不并记 `type_mismatch`，补 `test_same_id_different_type_is_blocked`） |
| 全量门禁 | `python -m unittest discover -s tests`、`release_check.py`、`sync_version.py --check`、`sync_docs.py --check`、`sync_skills.py --check` | 全绿；版本 4.61.0 与生成副本零漂移 | 通过（全量 1251 例 OK；三套 sync `--check` 全 OK；`batch_template.md` 14403 字节，门禁 14250→14500） |
| 真实书验证 | 三本书复制到 `.tmp/merge-verify-461/` 重跑 `merge.py`，对比实体数/id/主正名/引用；`catalog.py --before batch-176` 与 `validate.py` | 凡人 2086→2082、蛊真人 2252→2251、遮天 75 不变；`严氏/筱虹/许芊羽/陇东/涂咬/商无界` 单一实体无 `_2`；`id_map` 旧 id 可查；relations/briefs 0 悬空；catalog 无双实体；原书 `output/` sha256 不变 | 通过：凡人 2086→2082（同 id 5 组：严氏、黑凤族妖女→筱虹、许仙子→许芊羽、血痣青年→陇东、涂道友→涂咬；重派 4 个 hex id；主正名另变 2 个：程长老→程天坤、血蛟→血毒）；蛊真人 2252→2251（商家太上大长老→商无界；重派 7 个 hex id 含 6 个旧哈希实体；25 处同 id 跨类型不并记 `type_mismatch`）；遮天 75 不变；三本 validate 通过（凡人 0 错 38 警、遮天 0 错 2 警）；relations 0 悬空、entity_briefs 0 旧 id 引用；catalog `--before batch-176` 每条真名单一实体无 `_2`；原书 6482 文件 manifest 哈希不变 |
| 重装验证 | `pack_skill.py --out .tmp/novel-atlas-461` 解压到 `.tmp/pack-461`，脱离仓库建 20 章探针书（batch-01 `甲仙子` → batch-02 `甲秀英` `same_as` 旧 id）跑 `merge.py` | 退出码 0，`same_as` 与同 id 并簇在打包副本生效 | 通过（`same_as_merges` 1 条，最终实体 `甲秀英` id=`entity_id(甲秀英)`=`e_1d5a413d`，旧 id `e_95392623` 可经 id_map 解析） |

## 7. 决策记录

- 2026-12-31：用户指出 4.60.0 重跑后出现「同源 id 被拆成 _2」的重复实体，追问「同源 id 不应该在 merge 阶段就合并了吗」；查明 merge 现不以同 id 为并簇依据，旧靠共享别名连接、泛称化后断裂；4 例凡人均为占位名派生 id 被真名沿用（严氏为同名同 id 不同 group 被 `X氏` 特例分开）。
- 2026-12-31：用户提出「早期派生 id 因为背景不详容易撞车」，讨论方案（同 id 并 / 输出重派 id / 占位名不派生正式 id / 加长哈希不必要——三本书哈希撞车 0）。
- 2026-12-31：用户提出「让 ai 判断谁是正名，以正名实体为主体合并」；确认 `pick_head` 已按频次选主名但不排泛称，且后批 agent 经 catalog 知道旧实体 id 并沿用。
- 2026-12-31：用户提出「新增一个键用来存储实体 id，表明他俩是同一实体，这样后边 merge 也有依据」；确认旧数据无此键，仍需同 id 兼容。
- 2026-12-31：用户问「同有效 id 的效用只应用于旧书吗」；确认新书过渡期、已登记实体改名、手写可读 id 沿用仍会触发，两条并行。
- 2026-12-31：用户问「退化为原规则是啥意思」；解释：全泛称正名簇里「非泛称优先」键对每条都等于 1 打平，比较落回原规则（频次 > 首现 > 批次序）。
- 2026-12-31：用户拍板「可以，按照这个方案执行吧」——四个决策点按建议全部采纳（`same_as` 单值 + 三条 lint error；同有效 id 与 `same_as` 都进并簇、`split` 优先、冲突报 `same_as_conflict`；`pick_head` 非泛称正名优先；8 位 hex 且不符最终正名派生的 id 一律重派、手写可读 id 不动）。
- 2026-12-31（执行时实现补充，未经二次确认，按「单字正名不是占位称呼」执行）：`pick_head` 的降级键只对 `len(norm(name)) >= 2 and is_generic_alias(name)` 生效，单字正名不降级——`is_generic_alias` 对单字的判定服务于别名并簇；`check_cross_batch` 的「同 id 多正名」error 改 warning；同有效 id 阶段被同批共现/`split` 拦下的链接记 `same_id_conflicts`。
- 2026-12-31（执行时发现并补充）：蛊真人副本首跑暴露 25 处「同 id 同正名不同 type」（`铜皮蛊` item/creature、`毛民` creature/org、`春秋蝉` creature/item 等，旧代码输出 `e_x` + `e_x_2` 同名字双实体）；同 id 跨类型不是「同一实体的两个正名」，改为不并、记 `same_id_conflicts`（`type_mismatch`）并沿用 `_2` 后缀，实体数回到预测的 2252→2251。
