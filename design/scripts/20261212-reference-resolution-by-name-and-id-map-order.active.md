# 引用可写正名由 merge 解析，id_map 不再被 `_2` 覆盖

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-12 |
| 所属模块 | scripts |
| 需求来源 | bug.md #25、#39 |

## 1. 原始诉求

> 「模板教人把 id 留空没毛病啊，id 都自动生成了，还手写啥 id」

抽取阶段允许新实体留空 `id`（`batch_template.md:10`），merge 按 `norm(正名)+type` 派生。但引用侧只认显式 id，于是「留空 id 的实体一旦被引用」就只能回头手写 id——自动生成在引用场景失效。原 #25 的修法列了「例外手写 id」，用户明确否决：不应要求手写 id。同时 #39 实测确认：两条同派生 id 的记录会让 `id_map` 的基 id 指向加了 `_2` 的那条。

## 2. 目标与边界

**目标**

- 批次里引用实体时，写**正名**即可；`lint_batch`、`merge` 都按正名解析成最终 id。
- 不新增语法、不要求任何人计算或手写 id；显式 id 与留空 id 两种写法都继续有效。
- `id_map` 里基 id 必须指向真正持有它的记录，不被 `_2` 记录覆盖（#39）。
- 「同名不同人」保留模板既有例外：手写可区分 id。这是实体识别问题，正名解析不承担。

**非目标**

- 不认别名：引用写别名不解析（避免把引用静默挂到别的实体上），报错提示改正名。
- 不改 `relations` / `chapters` 的字段结构、不改 atlas 落盘形态（仍存 id）。
- 不改「同名同类型视为同一实体」的归并语义。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| 留空 id 的实体被引用必报错 | `lint_batch.py:108-134` 的 `ids` 只收显式 id；`:185` 关系端点查 `ids \| known_ids`；`:242-252` 章内引用查 `ids` | lint 放行留空 id，却不放行对它的引用 |
| 名字引用合并后被静默删除 | `na_merge_relations.py:47-48` 只做 `id_map.get(s, s)`；`id_map` 由 `na_merge_entities.py:359-361` 只建「旧 id → 最终 id」；`na_merge_cleanup.py:13-17` 把对不上的引用剔掉 | 缺「正名 → 最终 id」这一步 |
| 基 id 被 `_2` 记录覆盖 | 实测 `李氏`（A 府/B 府）→ `e_1d65f846` / `e_1d65f846_2`，`id_map` 里基 id 指向 `_2`；成因 `for old in ids: id_map[old] = final`（`:359-361`）顺序覆盖 | 需要在分配阶段两遍写入 |
| 派生 id 由名字决定，不可能由作者算出 | `na_names.py:148-159` | 引用入口只能收名字 |

事实与推断：`places` 是独立域，关系端点只指向 `entities`，所以「同名不同类型」的歧义面比想象窄，只发生在同一批内两个实体同名且类型不同。

## 4. 方案

1. `na_names.py` 增 `resolve_ref(value, id_map, name_map)`：先按 id 查 `id_map`，再按 `norm(正名)` 查 `name_map`，都没有就原样返回。
2. `na_merge_entities.merge_entities()` 多返回一个 `name_map`（正名 → 最终 id）：按簇成员的正名建立；同一正名落到两个簇时记为歧义（值为 `None`），不猜。
3. `id_map` 改两遍写入（#39）：第一遍让 `final` 本身是该簇 id 的簇占位，第二遍用 `setdefault` 补其余，后缀记录不再覆盖真正持有者。
4. `merge_relations` / `merge_chapters` 接 `name_map`：解析 `relations.s/t`、`battles.a/b`、`chapters.new_entities`。`merge_pipeline` 串起来。
5. `lint_batch`：留空 id 的实体把派生 id（`entity_id(name, type)`）与正名一起放进可解析集合；引用校验同时接受 id 与正名；同批两个实体同名不同类型时报「名字歧义」错误（要求写全名或手写区分 id）。
6. 文档：`schema.md` 的 id 段补「引用可写正名、何时必须手写 id、为什么不认别名」；`batch_template.md` 的示例与第 10 条同步。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| 引用入口收什么 | 正名（用户决断：不手写 id） | 作者只有名字；正名就是 merge 的身份键 | 例外手写 id：用户否决 |
| 别名是否参与解析 | 不参与 | 别名不是身份键，认了会静默挂错且无提示 | 正名+别名都认：静默错误不可查 |
| 名字歧义（同批同名不同类型） | lint 报错，要求写全名或手写区分 id | 机器可判定，不静默挑一个 | 按顺序取第一个：错得无声 |
| `id_map` 冲突 | 持有基 id 的簇优先（两遍写入） | 基 id 是调用方最常用的写法，必须最可预测 | 后写覆盖：现状，会改指 |

## 5. 影响范围、风险与回滚

- 影响：`na_names.py`、`na_merge_entities.py`、`na_merge_relations.py`、`na_merge_chapters.py`、`na_merge_pipeline.py`、`lint_batch.py`、`batch_template.md`、`schema.md`、skill 副本、`CHANGELOG.md`、版本号、新增测试。
- 保持不变：atlas 落盘形态（关系/战斗仍存 id）、归并语义（同名同类型 = 同一实体）、占位 id 的拒绝规则。
- 主要风险：正名解析让「本意是新人物、但和旧人物同名」被并进旧实体 → 这本就是现有归并语义，不因本次改变；`name_map` 建错会导致引用指错 → 用「同名不同类型记歧义 + lint 报错」兜住。
- 回滚：单次提交，`git revert`。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 单元：正名引用 | `pytest tests/test_reference_by_name.py -q` | lint 通过、merge 后落成派生 id | 通过：8 passed（关系/战斗/首现三类 + 未知名字保留 + 歧义报错） |
| 单元：id_map | 同上 `IdMapOrderTest` | 基 id 指向持有者，`_2` 不覆盖 | 通过：`id_map[base]=base`、`id_map[base+"_2"]=base+"_2"` |
| 回归 | `pytest tests -q`；`unittest discover -s tests` | 全部通过 | 通过：578 passed + 583 subtests；Ran 564 tests，OK |
| 真实书 | 凡人修仙传临时副本：HEAD 代码与改动后各 merge 一次，对比 `atlas/` | 除本次修复带来的差异外一致 | 通过：`entities` / `relations` 逐字节相同；`chapters` 有 46 章多回首现登记（见下），`meta` 因内容哈希随之变 |
| 副本与重装 | `sync_skills.py --check`；打包解压后跑 merge + validate | 一致、可用 | 通过：指纹 c520692ced8a；102 项；重装包 merge/validate 通过（警告 30，与改动前一致） |

**真实书差异解释**：`chapters[].new_entities` 原来只按 id 过滤，实体在合并中改了 id（如 `e_zhangtie` → `e_tienu`）的那些登记会被当成断链删掉。本次先按 `id_map`、再按正名解析，46 章的首现登记补回；`validate` 仍是 30 条警告、通过。

## 7. 决策记录

- 2026-12-12：用户否决「例外手写 id」，要求引用侧不出现 id 书写负担；确定为「引用写正名、merge 解析」。
- 2026-12-12：别名不参与解析（用户确认方向：只认正名）。
- 2026-12-12：真重名保留模板既有的「手写可区分 id」例外；正名解析不解决实体识别。
