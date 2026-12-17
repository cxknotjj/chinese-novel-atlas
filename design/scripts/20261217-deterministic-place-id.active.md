# 地点 id 由规范地名确定性派生

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-17 |
| 所属模块 | scripts |
| 需求来源 | feature(plan).md #4 / 用户原话「由规范地名确定性派生」 |

## 1. 原始诉求

> feature(plan).md #4：地点 id 由规范地名确定性派生（对齐实体 `entity_id`，替代模型自造 slug）。

> 用户原话：「由规范地名确定性派生」——把这个加入 feature plan。

背景：并行抽批后，各批独立抽取、互不可见，地点 id 由模型自造 `p_<地名 slug>`（`batch_template.md` 规则 115），同名地点跨批常写出不同 slug、不同地名也可能撞同一 slug，只能靠 `lint_batch.py --all` 报「地点 id 冲突」后人工改批次。用户原提议的「从原文自动抽候选地名写入目录、子 agent 只认表」不可行（中文地名无稳定形态、误抽漏抽多、「只认表」会挡住表外新地名）；改为与实体同款的确定性派生：id 由规范地名算出，同名跨批必得同一 id。

## 2. 目标与边界

**目标**

- 新增 `names.place_id(name)`：`"p_" + sha1(norm(name))[:8]`，与 `entity_id` 同款（`names.py:148-158`），不掺 type。
- `places[].id` 改为可选：缺 id 时 merge 用 `place_id(name)` 补齐；lint 对「有地名、缺 id」的地点放行，不再报 `id_missing`；`check_cross_batch` 与 `check()` 的重复 id 判定都按「有效 id（显式 id 或派生 id）」计算。
- 同一规范地名跨批得到同一 id（不再因 slug 拼写不同产生「一个地名用了多个 id」warning）；不同规范地名派生出同一 id 时由 lint 冲突规则检出，merge 已有 `_2` 兜底。
- `check_cross_batch` 的地点 id 冲突报错附派生 id 建议（`place_id(该地名)`），并给出改法。
- `catalog.py` 地点段复用 merge 的派生结果，自然展示「地名 → 有效 id」；`batch_template.md` 规则 115 改为「地点可留空 id 由 merge 派生，或照抄目录里的 id；不要自造 slug」；`analyze.md` 同步。

**非目标**

- 不做原文自动抽候选地名预分配表。
- 不改地点字段、层级与 `place_levels` 规则；`places[].parent` 仍可写地名走归一解析。
- 不重算存量书 id：已有 `p_<slug>` / `p_001` 一律保留（页面锚点、章节引用、`place_levels` / `merge_overrides` 按 id 写的覆盖都不失效）；`--rekey` 迁移不在本次。
- 伏笔 id 不在本次范围（按内容判冲突，归并语义不同）。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| 实体已有确定性派生，地点没有 | `scripts/novel_atlas/names.py:148-158` `entity_id(name, type_)` = `e_` + sha1 前 8 位，只用于缺 id 的新实体，手写可读 id 保留 | 地点照此加 `place_id(name)` 即可，模式已验证 |
| 地点 id 靠模型自造 slug | `scripts/batch_template.md:115` 要求 `p_<地名 slug>` 且跨批沿用首次 id；`skills/novel-atlas/references/analyze.md:197` 同样口径 | 批次互相不可见，slug 拼写必然漂移 |
| 缺 id 时 merge 兜底是顺序流水号 | `scripts/novel_atlas/merge/places.py:112` `base = p.get("id") or f"p_{i:03d}"`，`i` 是批内归并后的出现顺序 | 兜底值跨批不稳；应改为 `place_id(name)` |
| merge 按归一地名归并、只重映射 parent | `scripts/novel_atlas/merge/places.py:80-135`：`id_to_key` + `id_alias` 重映射 `parent`，保留先出现那条的 id | 归并逻辑不用改，只改 id 生成；`id_alias` 继续兼容旧批次 |
| lint 要求非实体条目必须有 id | `scripts/novel_atlas/lint.py:76-82`：`if key != "entities": err("id_missing", ...)` | 地点要允许缺 id，须放行 places 且要求 name 非空 |
| 跨批冲突判定按显式 id | `scripts/novel_atlas/lint.py:494-518`：`place_names` / `name_ids` 只收 `p.get("id")` 非空的条目；冲突文案「改批次里重复的 id 再合并」 | 改按有效 id 计算，文案附派生建议 |
| 单批内引用解析按显式 id | `scripts/novel_atlas/lint.py:358-370` `by_place_id = {str(p["id"]): p ...}` | 缺 id 的条目也要进索引（用派生 id），否则父级 branch 检查漏判 |
| 实体 id 派生已有碰撞兜底 | `names.py` 注释：8 位 32 bit，两千条碰撞约 0.05%，真撞由 merge 加 `_2` 兜底；`merge/places.py:113-116` 同样有 `_2` 去重 | 地点几百条，碰撞概率更低，不需要更长哈希 |

事实与推断：`catalog.py` 的 dry-run merge 调用与 `merge.py` 同一套 `merge_places`，因此派生 id 会自动进入目录与全量索引，不需要另写一份映射表；实施时先确认 `catalog.py` 的调用路径再定是否要改展示文案。

## 4. 方案

1. `names.py`：新增 `place_id(name)`，`key = norm(name)`，返回 `"p_" + hashlib.sha1(key.encode("utf-8")).hexdigest()[:8]`；`norm(name)` 为空时返回 `""`（调用方必须已校验 name 非空）。
2. `merge/places.py`：`base = p.get("id") or place_id(key) or f"p_{i:03d}"`（`key` 已是 `norm(name)`），保留 `taken` + `_2` 去重与 `id_alias` 重映射；存量显式 id 一律不动。
3. `lint.py`：
   - 新增 `_place_ident(p)`：显式 id 优先，缺省按规范地名派生；单批与跨批都按有效 id 计算。
   - 单批 `check()`：places 缺 id 且 name 非空 → 放行；缺 id 且缺 name → `id_missing`。`_places()` 的 `by_place_id` 用有效 id（父级 branch 检查不漏判）。
   - `check_cross_batch()`：`place_names` / `name_ids` / `place_by_id` / `id_collections` 按有效 id 收集；冲突文案附「按规范地名派生或留空即可（「甲山」应派生 `p_xxxxxxxx`…）」。
4. `contracts.py`：`places.id` 改可选并更新说明，重渲染 `schema.md` 的「批次输入」生成块；`batch_template.md` 规则 115 与 JSON 示例（地点不再示范手写 id）、`analyze.md:197` 同步。`catalog.py` 的 dry-run 走同一 `merge_places`，派生 id 自动进入目录，无需改代码（已加测试锁定）。
5. 测试：新增 `tests/test_place_id.py`（派生纯函数、merge 缺 id / 保留显式 id / 跨批同名同 id / 派生优先 slug 且 parent 重映射 / `_2` 兜底、lint 放行与报错、冲突建议、catalog 展示、文档口径）。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| id 生成 | `p_` + sha1(norm(name))[:8] | 与 `entity_id` 同款、已验证；纯哈希不把拼写/同音冲突带回来 | 可读 slug 作 id：同名不同拼写仍漂移；可读前缀 + 哈希：id 过长且无检索价值 |
| 缺 id 时补全位置 | merge 兜底（同实体） | 实体已有先例；批次可完全不写 id | lint 要求必填：子 agent 仍要算哈希，无意义 |
| 存量 id | 保留，不重算 | 锚点、章节引用、按 id 写的覆盖不失效 | 全量 `--rekey`：破坏旧书产物，收益为零 |
| 冲突提示 | 报错附派生 id 建议 | 不改数据就能知道正确值 | 静默自动改：跨批 error 必须人工确认 |
| 示例与契约 | `contracts.py` places.id 改可选、模板示例不写 id | 契约表是文档唯一来源，示例不再示范会被淘汰的写法 | 只改模板文字不动契约：文档与校验漂移 |

## 5. 影响范围、风险与回滚

- 影响：`scripts/novel_atlas/names.py`、`scripts/novel_atlas/merge/places.py`、`scripts/novel_atlas/lint.py`、`scripts/novel_atlas/contracts.py`、`scripts/batch_template.md`、`skills/novel-atlas/references/{analyze.md,schema.md}`、`docs/ARCHITECTURE.md`、`tests/test_place_id.py`；skill 副本经 `sync_skills.py` 同步。`catalog.py` 不改（复用 `merge_places`）。
- 保持不变：地点字段、层级、`place_levels` 规则、`places[].parent` 写法、存量书 id、merge 的按名归并与 `id_alias` 重映射、`collections` 等其它域。
- 主要风险：
  - 两批同名但 `norm` 结果不同（如「青云宗」vs「青云宗（总舵）」）→ 派生不同 id → 归并后一条被丢弃、`parent` 重映射到保留 id，与现有按名归并行为一致，不新增问题。
  - 派生 id 与显式 slug 撞车（不同名同哈希）→ 概率极低，lint 冲突报错、merge `_2` 兜底。
  - 旧批次显式 id 与新批次留空派生 id 指向同一地名 → 按名归并保留先出现 id，`id_alias` 重映射 parent，与现状相同；`check_cross_batch` 仍给「一个地名用了多个 id」warning 提示统一。
- 回滚：回滚提交即可；无数据迁移，旧批次无需改动。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 失败复现 | 先写 `tests/test_place_id.py` 再实现 | 旧代码下测试失败 | 通过：实现后新增用例全过（含 `_2` 兜底、parent 重映射、catalog 展示） |
| 单元 / 契约 | `python -m pytest tests/test_place_id.py tests/test_lint_cross.py tests/test_contract_docs.py tests/test_entity_id.py tests/test_catalog.py -q` | 派生、放行、冲突提示、契约文档一致 | 通过：73 passed |
| 真实书回归 | 核对四本真实书与 fictional 的 `out/batch-*.json` 地点是否缺 id；跑 `catalog.py --book output/凡人修仙传 --before batch-70` 与 `lint_batch --all` | 存量地点全部显式 id（产物逐字节不变），catalog/lint 正常 | 通过：凡人修仙传 296、蛊真人 281、蛊真人-200章 44、遮天 31、fictional 0 个地点缺 id；catalog 写出 `catalog-batch-70.md`/`-full.md`；凡人 `--all` 仍错误 0 · 警告 345（无新增） |
| 全量测试 | `python -m unittest discover -s tests` | 全绿 | 通过：785 tests OK |
| 重装验证 | `pack_skill.py` 打包解压，用包内 `merge.py` 合并含缺 id 地点的临时书 | 干净包派生 id 并解析 parent | 通过：145 文件 / 1.82 MB；合并后 `甲山 → p_c50fda4a`、`甲洞 parent → p_c50fda4a`；`sync_skills.py --check` 指纹 f5a304dd35d0 |

## 7. 决策记录

- 2026-12-17：创建 WIP。用户确认第 2 条改走「确定性地点 id」另开方案（feature(plan).md #4）；确定只对缺 id 的地点启用派生，存量 id 不动；`--rekey` 不在本次。
- 2026-12-17（实施补充）：`contracts.py` 的 `places.id` 由必填改可选并重渲染 `schema.md` 批次输入块，`batch_template.md` 示例地点去掉手写 id（契约表是单一来源）；`catalog.py` 核对后确认 dry-run 已走 `merge_places`，无需改动。
- 2026-12-17（结案）：全部验证通过，方案转 ACTIVE。
