# 错误码与规则标签

本文件是生成产物：各校验器实际发出的规则标签/错误码登记在 `novel_atlas/diagnostics.py` 的 `VALIDATOR_CODES`，由 `render_codes_markdown()` 渲染；`tests/test_diagnostics.py` 用 AST 对照调用点，漏登记或等级漂移会红。

<!-- BEGIN error-codes -->
### 错误码与规则标签（由 `novel_atlas/diagnostics.py` 生成）

改动码表或新增规则时，同步重跑 `render_codes_markdown()` 更新本块；`tests/test_contract_docs.py` 会比对。

| 校验器 | 码 / 规则标签 | 等级 | 说明 |
|---|---|---|---|
| `lint` | `batch_not_object` | error | 批次文件不是 JSON 对象 |
| `lint` | `cross_batch` | error | 跨批次一致性问题（id 冲突、parent 悬空、branch 不一致等） |
| `lint` | `item_not_object` | error | 集合里有非对象条目 |
| `lint` | `id_missing` | error | 非实体条目缺少 id |
| `lint` | `id_format` | error | id 不符合 ^[a-z0-9_]+$ |
| `lint` | `id_placeholder` | error | id 是 e_new_001 / e_1 这类占位写法 |
| `lint` | `id_duplicate` | error | 同一批次里 id 重复 |
| `lint` | `entity_type_invalid` | error | 实体 type 越界 |
| `lint` | `entity_name_ambiguous` | error | 同名不同类型，引用写正名指不清 |
| `lint` | `entity_desc_too_long` | warning | 实体简介超过 100 字 |
| `lint` | `entity_alias_generic` | warning | 别名是职务/泛称，merge 不会用它并簇 |
| `lint` | `power_history_not_object` | error | power_history 含非对象条目 |
| `lint` | `power_history_ch_invalid` | error | power_history 章号不是整数 |
| `lint` | `power_history_realm_missing` | error | power_history 缺少境界 |
| `lint` | `power_history_order` | error | power_history 章号回退 |
| `lint` | `power_history_duplicate` | error | power_history 同章重复同一条 |
| `lint` | `relation_endpoint_missing` | error | 关系缺少 s 或 t |
| `lint` | `relation_endpoint_unknown` | error | 关系端点不在本批/目录里 |
| `lint` | `relation_weight_range` | error | 关系 weight 越界 |
| `lint` | `relation_confidence_invalid` | error | 关系 confidence 越界 |
| `lint` | `relation_type_invalid` | error | 关系 type 越界 |
| `lint` | `concept_kind_invalid` | error | 概念 kind 越界 |
| `lint` | `chapter_ch_not_int` | error | chapters[].ch 不是整数 |
| `lint` | `chapter_out_of_meta` | error | 章节号不在 chunk-meta 的章段内 |
| `lint` | `chapter_file_missing` | error | 找不到章节文件 |
| `lint` | `chapter_words_mismatch` | error | 章字数与 chunk-meta 差异 >5% |
| `lint` | `chapter_words_missing` | warning | 章节缺 words，无法与 chunk-meta 核对 |
| `lint` | `chapter_summary_too_long` | error | 章摘要超过 80 字 |
| `lint` | `chapter_hook_too_long` | error | 章末钩子超过 30 字 |
| `lint` | `chapter_tension_range` | error | 章 tension 越界 |
| `lint` | `chapter_hook_type_invalid` | error | 章 hook_type 越界 |
| `lint` | `chapter_emotion_invalid` | error | 章 emotion 越界 |
| `lint` | `chapter_ref_unknown` | error | 章节 new_entities / new_foreshadows 引用不存在 |
| `lint` | `chapter_battle_unknown` | error | 章节 battles 引用不存在 |
| `lint` | `chapter_battle_not_character` | error | 章节 battles 的一方不是人物 |
| `lint` | `place_taxonomy_missing` | warning | 地点缺 level / branch |
| `lint` | `place_branch_invalid` | error | 地点 branch 越界 |
| `lint` | `place_branch_parent_mismatch` | error | 子地点 branch 与父级不一致 |
| `lint` | `place_parent_missing` | error | L2+ 地点没有 parent |
| `lint` | `place_parent_entity_id` | error | 地点 parent 写成了实体 id |
| `lint` | `place_level_conflict` | warning | 地点层级与名称类型冲突 |
| `lint` | `foreshadow_importance_range` | error | 伏笔 importance 越界 |
| `lint` | `foreshadow_content_too_long` | warning | 伏笔 content 超过 50 字 |
| `lint` | `foreshadow_confidence_invalid` | error | 伏笔 confidence 越界 |
| `lint` | `evidence_not_object` | error | evidence 不是 {coordinate, quote} 对象 |
| `lint` | `evidence_extra_keys` | error | evidence 含多余字段 |
| `lint` | `evidence_coord_format` | error | 坐标不是 chN / chN:pM |
| `lint` | `evidence_ch_out_of_range` | error | 坐标章号超出总章数 |
| `lint` | `evidence_para_out_of_range` | error | 坐标段号超出该章段数 |
| `lint` | `evidence_para_mismatch` | error | quote 不在坐标指向的段落 |
| `lint` | `evidence_quote_empty` | error | quote 为空 |
| `lint` | `evidence_quote_too_long` | error | quote 超过 120 字 |
| `lint` | `evidence_quote_newline` | error | quote 含换行 |
| `lint` | `evidence_quote_not_found` | warning | quote 在原文里找不到 |
| `lint` | `evidence_quote_spans_para` | warning | quote 跨了多个段落 |
| `lint` | `evidence_not_array` | error | evidence 不是数组 |
| `lint` | `evidence_empty` | error | evidence 为空 |
| `lint` | `evidence_ch_mismatch` | warning | 证据章与 first_ch 不一致 |
| `validate` | `结构` | error | 顶层字段缺失或类型错误 |
| `validate` | `meta` | error | meta 必填字段、类型或取值问题 |
| `validate` | `规则1` | error | 跨集合引用不存在（关系端点、章节引用、parent 等） |
| `validate` | `规则2` | error | id 全局唯一与形态非法 |
| `validate` | `规则3` | error | 关系类型越界 |
| `validate` | `规则4` | error | weight / tension / importance 等数值越界 |
| `validate` | `规则5` | error | 境界体系 family / rank / name 结构冲突 |
| `validate` | `规则6` | error | 章节战斗/战力时间线的引用类型或阶段错误 |
| `validate` | `规则7` | error | 地点或实体 parent 链成环 |
| `validate` | `规则8` | error / warning | 章节号、摘要、覆盖范围问题 |
| `validate` | `规则9` | error / warning | 地点地理层级 level / branch / parent 问题 |
| `validate` | `规则10` | error | coverage 与 meta.chapters 不一致 |
| `validate` | `字段` | error / warning | 字段缺失、类型或内容问题 |
| `validate` | `枚举` | error | 枚举值越界 |
| `validate` | `长度` | warning | 文本超过长度限制 |
| `validate` | `命名` | warning | id 未使用约定前缀 |
| `validate` | `剧透` | warning | 回收期视角的文本里出现剧透措辞 |
| `validate` | `卷` | error / warning | 卷定义或卷号问题 |
| `validate` | `跌境` | warning | 战力或境界时间线倒退提示 |
| `validate` | `status` | error | 伏笔或条目状态非法 |
| `validate` | `地图` | error / warning | map_layout 结构、字段与地图规则问题 |
| `validate` | `空间` | error / warning | spatial_relations 结构、引用与取值问题 |
| `validate` | `证据` | error / warning | 证据坐标或 quote 无法落到原文 |
| `map` | `map` | error / warning | map_layout / atlas 字段与结构问题 |
| `map` | `空间` | error / warning | spatial_relations 结构、引用与取值问题（与 validate 共用） |
| `map` | `证据` | warning | 空间关系 quote 在该章原文中找不到 |
| `realms` | `family.id` | error | families[].id 重复或缺失 |
| `realms` | `realm.id.missing` | error | 境界缺少 id |
| `realms` | `realm.id.dup` | error | 境界 id 重复 |
| `realms` | `realm.family.dangling` | error | 境界的 family 指向不存在的可比域 |
| `realms` | `realm.rank.dup` | error | 同 (family, path, rank) 位置被占用 |
| `realms` | `realm.name.dup` | error | 同族内境界名重复 |
| `realms` | `realm.rank.invalid` | error | rank 不是整数 |
| `realms` | `evidence.coordinate` | error | 证据坐标格式非法 |
| `realms` | `conflict.open` | warning | 证据冲突未解决 |
| `realms` | `evidence.not_found` | error | 原文找不到证据片段 |
| `realms` | `realm.name.absent` | warning | 境界名未在原文出现 |
| `realms` | `power_history.realm` | error | 战力时间线引用了体系外境界 |
| `realms` | `power_history.stage` | error | 小阶段不属于对应境界 |
| `realms` | `power_history.provisional` | warning | 引用了未核实的境界 |
| `realms` | `power_history.order` | error | 战力时间线章号回退 |
| `realms` | `power_history.regress` | warning | 战力/境界倒退提示 |
| `place_levels` | `断链` | error | parent 指向不存在的地点 |
| `place_levels` | `缺层级` | error | 地点缺少 level |
| `place_levels` | `L1有父级` | error | L1 地点不应有 parent |
| `place_levels` | `缺父级` | error | L2+ 地点缺少 parent |
| `place_levels` | `L1结构` | error | 宗门/洞府/殿阁不能当地理根节点 |
| `place_levels` | `层级倒挂` | warning | 子地点 level 低于父级 |
| `place_levels` | `分支不一致` | error | 子地点 branch 与父级不一致 |
| `place_levels` | `首现倒挂` | warning | 子地点首现章早于父级 |
| `place_levels` | `重名` | warning | 存在同名地点 |
| `place_levels` | `简介线索` | warning / info | 简介提到其他地点，可能是归属/邻近线索 |
<!-- END error-codes -->
