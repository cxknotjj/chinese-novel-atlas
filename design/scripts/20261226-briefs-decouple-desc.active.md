# 生平检查点不再写入实体简介，龙公 desc 改为人物介绍

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-26 |
| 所属模块 | scripts |
| 需求来源 | 用户原话：「这里不应该显示龙公的经历，而是应该显示龙公的介绍才对啊。可以将完整版的介绍也就是desc改成根据龙公的生平写一个对于龙公的介绍，最好可以在最后一句加上对于这个角色的评价。非完整版保持原样。」 |

## 1. 原始诉求

> 这里不应该显示龙公的经历，而是应该显示龙公的介绍才对啊。可以将完整版的介绍也就是desc改成根据龙公的生平写一个对于龙公的介绍，最好可以在最后一句加上对于这个角色的评价。非完整版保持原样。

用户给《蛊真人》龙公实体面板截图：面板顶部简介区显示的是最后一个 50 章生平检查点（1951–2000）的概要「宿命蛊修复完成，龙公催命败重创三域联军……」，而不是角色介绍。用户要求：

1. 简介区应显示龙公的「介绍」，而不是「经历」概要；
2. 完整版介绍 `entities[].desc` 改写成依据龙公生平写成的人物介绍，末句附角色评价；
3. 非完整版（`desc_safe` 数据字段）保持原样；
4. 「生平」区继续按 50 章检查点展示经历。

## 2. 目标与边界

**目标**

- `brief.py apply` 与 `merge.py` 只维护 `entity_briefs` 切片，不再把检查点 summary 写进 `entities[].desc_by_ch`；实体卡片简介只由抽取端产出的 `desc_by_ch` / `desc` 决定（本轮前序提交已移除 `desc_safe` 的展示与校验）。
- 清理两本已有书的检查点写入痕迹：`output/蛊真人` 龙公的 16 个 `desc_by_ch` 键；`output/凡人修仙传` 5 个检查点实体（韩立 / 墨大夫 / 黄枫谷 / 大挪移令 / 噬金虫）与检查点章号重合的 `desc_by_ch` 键，其余 884 个实体的原生 `desc_by_ch` 原样保留。
- 龙公 `desc` 改为基于其 16 段生平的人物介绍并带末句评价（≤100 字、无剧透词）；`desc_safe` 源数据不动。
- 文档、测试、skill 副本、版本与 CHANGELOG 同步。

**非目标**

- 不改 `desc_by_ch` 的投影与展示逻辑（`cutoff._text_at` / `00-foundation.js::textAt` 仍按 ≤cutoff 最大章取文本）。
- 不改人物面板「生平」区的渲染与截断。
- 不改 `desc_safe` 字段的移除（前序提交 `01bc25b` 已完成）。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| 龙公卡片简介显示 1951–2000 经历概要 | `output/蛊真人/atlas/entities.json` 龙公 `desc_by_ch` 16 键 1250…2000，值为 `entity_briefs.json` 的 summary | `apply_briefs` / `merge` 调用 `apply_desc_by_ch` 把检查点写进实体 `desc_by_ch`，`textAt` 优先取它 |
| 用户看到的是 `desc_by_ch` 而非 `desc` | `skills/novel-atlas/references/brief.md` 第 88 行原写明「卡片简介沿用 desc_by_ch」，`scripts/novel_atlas/briefs/core.py:34-47` `apply_desc_by_ch` | 根因是数据所有权混用：简介（抽取职责）被生平检查点（叙事职责）覆盖 |
| `desc_safe` 已不再参与展示 | 提交 `01bc25b` 移除 `desc_safe` 分支/校验；当前 `textAt` 只在 `field==='attrs'` 认 `attrs_safe` | 非完整版数据保持原样即可；`desc` 为唯一可展示简介 |
| 凡人 889 个实体有原生 `desc_by_ch`，其中 5 个是检查点实体 | 本地清点：韩立 `[50,100]`、墨大夫 `[50]`、黄枫谷 `[200]`、大挪移令 `[400]`、噬金虫 `[400]` 与检查点章号完全一致；其他实体键来自抽取 | 清理时只删与检查点章号重合的键，不动原生按键简介 |

## 4. 方案

1. 删除 `apply_desc_by_ch` 及其在 `apply_briefs`、`merge/pipeline.py` 的调用与导出；`entity_briefs` 的持久化与 `merge` 重映射逻辑不变。
2. 更新 `scripts/brief.py` 帮助与输出文案；运行 `scripts/sync_skills.py --write` 同步 `skills/novel-atlas/scripts/` 副本。
3. 更新文档：`references/brief.md`、`schema.md`、`web-contract.md`、`analyze.md`、`README.md`、`docs/功能文档.md`、`docs/ARCHITECTURE.md`。
4. 测试：更新 `tests/test_entity_briefs.py` 中依赖 `desc_by_ch` 写回的断言，并新增回归——`apply` 不改 `desc`/保留原生 `desc_by_ch`，`merge` 不写检查点到 `desc_by_ch` 且保留批次原生 `desc_by_ch`。
5. 数据：
   - `output/蛊真人/out/batch-197.json` 龙公 `desc` 改为新介绍；`atlas/entities.json` 同步 `desc` 并删除 16 个 `desc_by_ch` 键；`desc_safe` 不动。
   - `output/凡人修仙传/atlas/entities.json` 删除 5 个实体的检查点键。
   - 用 `write_atlas` 写回并刷新 manifest，重建 `output/蛊真人/index.html`、`output/凡人修仙传/index.html` 与 `demo/`。
6. 版本：`VERSION` 4.40.0 → 4.41.0，`CHANGELOG.md` 增补 4.41.0 一节（并列记录前序 `desc_safe` 移除与本次解耦），运行 `sync_version.py --write/--check`、`sync_skills.py --check`、`sync_docs.py --write`。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| 简介数据所有权 | 简介只由抽取端 `desc` / `desc_by_ch` 负责；`entity_briefs` 只供「生平」区与 `brief.py show` | 两者语义不同：介绍 vs 经历；混写导致用户看到经历覆盖介绍 | 改 `textAt` 忽略检查点键（只能掩盖，数据仍被污染） |
| 非完整版 | 保留 `desc_safe` 源数据不删不改 | 用户明确「非完整版保持原样」；代码层已不展示 | 删除 `desc_safe` 数据（越界且不可逆） |
| 凡人原生 `desc_by_ch` | 只删检查点章号键，保留原生键 | 原生按章简介是抽取产物，不应被清理 | 整本清空 `desc_by_ch`（会破坏 884 个实体的按进度简介） |
| 龙公新 desc | 86 字人物介绍，末句「一生负重而行，可敬亦可悲。」 | ≤100 字避免 warning，无剧透词，末句评价 | 保留旧 desc（未体现生平，无评价） |

## 5. 影响范围、风险与回滚

- 影响：`scripts/novel_atlas/briefs/core.py`、`__init__.py`、`merge/pipeline.py`、`scripts/brief.py`、同步副本、文档、`tests/test_entity_briefs.py`、两本书的 atlas 与页面、`demo/`、`VERSION`、`CHANGELOG.md`。
- 保持不变：`desc_by_ch` 投影逻辑、`entity_briefs` 截断与生平时间轴、`attrs_by_ch`、存量 `desc_safe` 数据（代码已不再读取/生成 `desc_safe` / `attrs_safe`）。
- 主要风险：直接改 atlas 未刷新 manifest → 用 `store.write_atlas` 写入并跑 `check_atlas` / `validate.py`；`demo/` 重建范围过大 → 先确认 build link 产物只改预期文件。
- 回滚：回退本次提交即可；数据由批次 + 书根 `entity_briefs.json` 可重新 merge 生成。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 单元 / 契约 | `python -m unittest tests.test_entity_briefs tests.test_entity_briefs_web -v` | apply 不写 `desc_by_ch`、保留原生键；merge 不写检查点键；生平域截断不变 | 通过：Ran 19 tests OK（`apply` 不改 `desc` / 原生 `desc_by_ch`；`merge` 不写检查点键） |
| 全量回归 | `python -m unittest discover -s tests -v` | 全绿 | 通过：`python -m unittest discover -s tests -q` EXIT=0，全绿 |
| 真实书回归 | 读取两本书龙公/韩立等实体与 `validate.py --book output/蛊真人`；重建 `output/蛊真人/index.html` 并检查嵌入数据 | 龙公 `desc` 为新介绍、无 `desc_by_ch`；`desc_safe` 原样；`entity_briefs` 16 条不变 | 通过：龙公 `desc` 149 字、`first_spoiler_mark=None`、`desc_by_ch` 空、`entity_briefs` 16 条；凡人 5 个检查点实体键已清、884 个实体保留原生 `desc_by_ch`；`validate` 蛊真人 0 错 192 警（长度 74）、凡人 0 错 40 警；两本书页与 demo 已重建 |
| 重装验证 | `python scripts/sync_skills.py --check`、`python scripts/sync_version.py --check`、用 `skills/novel-atlas/scripts/brief.py --help` 检查文案 | 同步副本与版本一致 | 通过：`sync_skills --check`（指纹 `0e4e057988e4`）、`sync_version --check`（4.41.0）、`sync_docs --check` 均 OK；仓内与 skill 副本 `brief.py --help` 均显示「只写 entity_briefs」 |

## 7. 决策记录

- 2026-12-26：用户截图指出简介区显示经历摘要，要求简介区显示介绍、`desc` 按生平重写并末句评价、非完整版原样。按用户明确诉求直接实现，无需再澄清。
- 2026-12-26：书面自审（未经用户逐项确认）：按最小完整方案将「生平检查点」与「实体简介」数据所有权解耦；与 `01bc25b` 移除 `desc_safe` 的现状兼容，数据字段按用户要求保留。
- 2026-12-26：实现期间前序提交 `01bc25b` / `c285af9` 已移除 `desc_safe` 与 `attrs_safe` 字段；本方案执行时保持存量 `desc_safe` 数据不动，但代码不再生成/读取这些字段，`merge` 与投影会清理其残留。
