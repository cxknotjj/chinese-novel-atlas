# 伏笔 id 改为按 content 确定性派生（与实体 / 地点 id 同款）

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-17 |
| 所属模块 | scripts |
| 需求来源 | 用户原话「为什么不干脆把伏笔 id 也设置成其他 id 那种形式」+ 评估结论 |

## 1. 原始诉求

> 为什么不干脆把伏笔 id 也设置成其他 id 那种形式

背景：复测里 batch-05 与 batch-06 两条不同内容的伏笔都写了 `f_huajiu_chuancheng` 导致 id 冲突，`lint --all` 报 error 阻断，靠人工改名 `f_huajiu_yongdao` 解决。实体与地点已改为「id 可留空，merge 按自然键确定性派生」（`e_` + sha1(name|type)、`p_` + sha1(name)），伏笔是唯一还靠模型手写可读 slug 的域。评估结论：伏笔没有「正名」这个稳定自然键，但可用 `content` 文本做派生键 `f_` + sha1(norm(content))[:8]；同一伏笔换措辞时 hash 不同，由既有的内容相似度归并（`sim > 0.62`）与 `id_map` 并回首次条目，不影响归并语义；唯一障碍是 `chapters[].new_foreshadows` 现在只认本批显式 id（`refs.py` `RefSpec("local", {"id"})`），而该字段没有下游消费者（页面/导出不用，validate 只查引用存在，merge 只做映射清理），可退化为可选。

## 2. 目标与边界

**目标**

- `names.foreshadow_id(content)` = `"f_" + sha1(norm(content))[:8]`；`norm(content)` 为空返回空串。
- 伏笔 `id` 改为可选：缺 id 且 `content` 非空时 lint 放行；merge 缺 id 时按 `foreshadow_id(content)` 派生（保留显式 id，`_2` 去重与内容相似度归并、`id_map` 不变）。
- `chapters[].new_foreshadows` 保留显式 id 用法但不再要求：模板不再示范、不再要求写；`refs.py` 与 `contracts.py` 说明改为「只写本批显式写了 id 的伏笔；id 留空派生的伏笔不写这里」。
- 模板 / schema / analyze 口径同步：伏笔 id 可留空，同义靠 content 相似度归并；显式可读 slug 仍允许（人工写或沿用目录 id 则保留）；`f_pending_*` 待归并记录机制不变。

**非目标**

- 不做「批内局部 id + 批次前缀重映射」（已被本方案取代）。
- 不改 `merge_foreshadows` 的相似度阈值、`id_map` 语义、`f_pending` 机制、`mentions.py`。
- 不改概念 / 实体 / 地点 id 规则；不强制存量书重算 id。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| 伏笔 id 靠模型手写 slug | `contracts.py` foreshadows.id required=True「显式 id，不派生」；`lint.py` 非实体缺 id 报 `id_missing`；模板「伏笔 id 不派生、不能写正名」 | 同一弧线多条伏笔容易写出同一 slug（复测 `f_huajiu_chuancheng` 撞车） |
| merge 兜底是流水号 | `merge/foreshadows.py:58` `base = f.get("id") or f"f_{i:03d}"` | 缺 id 时依赖出现顺序、跨批不稳，应改派生 |
| 实体/地点已有派生先例 | `names.entity_id` / `names.place_id`；`lint` 允许缺 id；`merge` 兜底派生 | 伏笔照此办理，命名形态统一（`f_xxxxxxxx`） |
| 伏笔身份靠内容相似度 | `merge/foreshadows.py` 用 `sim(content) > 0.62` 并簇 + `id_map` 供章节重映射 | id 只做身份标签，不由它决定归并；按 content 派生不会破坏归并 |
| `new_foreshadows` 只认本批显式 id | `refs.py:45` `RefSpec("local", {"id"})`；`lint.py:368` 用 `ref_ok` 校验；`merge/chapters.py:78` 用 `foreshadow_map` 改写 | id 可留空后章节无法引用（模型算不出 hash），需把该字段退化为可选 |
| `new_foreshadows` 无下游消费者 | `template/`、`export/` 均无引用；`validate/refs.py` 只查引用存在；`merge/cleanup.py` 只剔除悬空 | 模板可不再要求写它，不影响页面与导出 |

## 4. 方案

1. `names.py`：新增 `foreshadow_id(content)`（`norm(content)` 为空返回 `""`）。
2. `merge/foreshadows.py`：`base = f.get("id") or foreshadow_id(f.get("content")) or f"f_{i:03d}"`。
3. `lint.py`：id 循环里 foreshadows 缺 id 且 `content` 非空时放行（缺 content 仍报 `id_missing`）；`chapters.new_foreshadows` 校验与 `refs.py` 契约不变（显式 id 仍认）；跨批「同一伏笔 id 不同内容」规则只针对显式 id。
4. `contracts.py`：`foreshadows.id` 改可选并更新说明；`chapters.new_foreshadows` 说明改为「只写本批显式写出的伏笔 id；id 留空派生的不写」；`refs.py` 同口径；重渲染 `schema.md` 的「批次输入」块；手写表 `schema.md` 的 foreshadows.id 行与 chapters.new_foreshadows 行同步。
5. `batch_template.md`：常见错 1 与硬规则 2 改为「`concepts` 必须显式 id；`entities`、`places`、`foreshadows` 可留空由 merge 派生（伏笔按 content）」；硬规则 3 与伏笔段改口径（伏笔可留空、沿用目录 id 或靠 content 相似度归并，不再要求 `new_foreshadows`）；JSON 示例 foreshadows `"id":null`、chapters 示例去掉 `new_foreshadows`。
6. `analyze.md`：伏笔口径一句话（可留空、merge 按 content 派生）；`merge.py 做四件事` 里的「伏笔去重与 id 唯一化」改为「伏笔去重、id 派生与唯一化」。
7. 测试：新增 `tests/test_foreshadow_id.py`（派生纯函数、merge 缺 id 派生 / 显式 id 保留 / 同内容跨批并簇 / 不同内容各自 id / 章节显式 id 重映射、lint 放行与报错、catalog 展示派生 id、文档口径）；更新 `tests/test_entity_id.py` 的「非实体必须有 id」用例改用 concepts、`tests/test_batch_input_docs.py` 的常见错断言。

## 5. 影响范围、风险与回滚

- 影响：`scripts/novel_atlas/names.py`、`scripts/novel_atlas/merge/foreshadows.py`、`scripts/novel_atlas/lint.py`、`scripts/novel_atlas/contracts.py`、`scripts/novel_atlas/refs.py`、`scripts/batch_template.md`、`skills/novel-atlas/references/{analyze.md,schema.md}`、`tests/`；skill 副本经 `sync_skills.py` 同步。
- 保持不变：相似度阈值与归并算法、`id_map`、`f_pending` 机制、显式 id 保留、`mentions.py`、页面与导出。
- 主要风险：
  - 同一伏笔换措辞 → 派生 id 不同 → 依赖相似度并回首次条目（与现状同）；措辞差异过大（sim≤0.62）仍会分裂，属既有残余风险。
  - 32 bit 哈希碰撞 → 概率极低，merge `_2` 兜底，lint 跨批显式 id 冲突规则仍生效。
  - 章节 `new_foreshadows` 若仍按旧习惯写一个不存在的 id → lint 报 `chapter_ref_unknown`，模板已改为不再要求。
- 回滚：回滚提交即可；存量书显式 id 全保留，无数据迁移。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 单元 / 契约 | `python -m pytest tests/test_foreshadow_id.py tests/test_entity_id.py tests/test_batch_input_docs.py tests/test_contract_docs.py tests/test_foreshadow_id_map.py tests/test_place_id.py tests/test_concepts_catalog.py -q` | 派生、merge、lint、文档口径一致 | 通过：87 passed（新增 `test_foreshadow_id.py` 13 项；`test_entity_id` 的「非实体必须有 id」改用 concepts） |
| 真实书回归 | 核对 5 本书批次伏笔是否缺 id；复测书跑 `catalog.py` / `lint_batch --all` | 存量伏笔全显式 id，产物不受影响 | 通过：复测 122、凡人 485、蛊真人-200章 113、遮天 51、蛊真人 597 条伏笔全部显式 id，缺失 0；复测 `--all` 仍 0 error（11 warning 与 WIP-A 一致） |
| 全量测试 | `python -m unittest discover -s tests` | 全绿 | 通过：827 tests OK |
| 重装验证 | `pack_skill.py` 打包解压，包内对缺 id 伏笔的合成书跑 `lint_batch --batch` 与 `merge.py` | 干净包放行并派生正确 id | 通过：145 文件 / 1.82 MB；lint 错误 0 · 警告 0；merge 后伏笔 id `f_ee8949b9` 与 `foreshadow_id(content)` 一致，章节 `new_foreshadows` 为空；`sync_skills.py --check` 指纹 28220ae4b997、`release_check.py`、`validate.py --book output/fictional` 通过 |

## 7. 决策记录

- 2026-12-17：创建 WIP。用户确认把伏笔 id 改为与实体/地点同款的确定性派生（`f_` + sha1(norm(content))[:8]），替代此前评估里的「批内局部 id + 前缀重映射」；`new_foreshadows` 退化为可选（不要求写，保留显式 id 用法）。
- 2026-12-17（实施补充）：`batch_template.md` 常见错 1 / 硬规则 2 / 硬规则 3 / 伏笔段 / JSON 示例同步（示例 foreshadows `id:null`、chapters 去掉 `new_foreshadows`）；`schema.md` 手写表与「批次输入」生成块同步；`analyze.md` 补伏笔 id 口径。模板 12,518 字节，仍在 13,000 门禁内。
- 2026-12-17（结案）：全部验证通过，方案转 ACTIVE。
