# 移除五张底件并替换其引用

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-17 |
| 所属模块 | atlas-kit |
| 需求来源 | 用户原话「移除 resource_geo_l3_island_rock_01、resource_geo_l3_town_02、resource_geo_l4_plinth_01、resource_terrain_peak_02、resource_veg_dead_tree_01。如果有的素材在使用，替换成同级素材」 |

## 1. 原始诉求

> 移除五张 webp 底件；若某素材仍被引用，替换为同级素材。

前一轮排查确认 skill 解压后 3.00 MiB、距平台 3 MiB 上限仅 49 字节，需要瘦身。用户点名移除上述五张（合计 349.5 KB），并要求把仍在使用的换成同级素材，避免渲染时出现空图。

## 2. 目标与边界

**目标**

- 五张 webp 从真相源 `atlas-kit/` 与 skill 副本中消失，打包体积相应下降。
- 所有仍被真相源引用的已删 id 替换为同级素材，渲染不出现缺图。
- manifest 条目数与计数、`sync_skills.py --check`、全量测试保持通过。

**非目标**

- 不改 `demo/`、`_contract/`、`.tmp/`、`.workbuddy/` 下的历史产物与临时文件（其中仍含旧 id，属历史快照，不在本次范围）。
- `output/fictional/atlas/spatial.json` 例外：它是 git 追踪的虚构验证样例，`test_pack_skill` 用它跑解包后 validate，硬校验 stamps[].asset 必须在素材库。其 7 处旧引用（1×peak02、6×dead_tree）必须随本次修复，否则打包测试失败。2026-12-17 用户确认纳入范围。
- 不改 `atlas-kit/preview/reuse-report.{md,json}`（无生成脚本的历史统计快照，用户已确认范围仅到真相源 + skill 副本）。
- 不改变渲染契约、字段结构与 CLI 参数。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| skill 解压后顶格 3 MiB | `pack_skill.py` 实测输出：解压后 3.00 MiB，144 文件 | 需减体积，删图是用户指定手段 |
| 五张图合计 349.5 KB | 逐张 stat：rock 92.2 / town02 57.0 / plinth 64.8 / peak02 31.5 / deadtree 30.6 KB（注：manifest bytes 字段口径） | 五张即足以腾出余量 |
| 三张有干净同级 | manifest：`geo_l3_island_reef_01`、`geo_l3_town_01`、`terrain_peak_01` 均为同 type 近亲 | 直接替换 id |
| plinth_01 是唯一台基垫图 | `template/60-map-surface.js:759-769`，L4+architecture+未禁 plinth 时垫放大 1.24× / 透明 0.55 的石台 | 无可替代同级；殿宇本体已自带台基 |
| dead_tree 是 vegetation 唯一入库素材 | manifest 仅一条 vegetation；`test-novel/world.json` 中 pine/bamboo/reeds 均无 manifest 条目 | 无同级；删引用即可 |
| demo/ 与 output/ 也有旧 id | 全局 grep：demo/index.html、output/fictional/data.js 等 | 属构建产物/历史快照，不在本次范围 |
| skill 副本由脚本生成 | `sync_skills.py` 的 `packaged_manifest` 从源 manifest 重算 style/count 并平铺素材 | 手改副本无效，须重跑同步 |

事实与推断：删图后 `pack_skill.py` 应重新腾出余量；测试断言依赖 manifest 计数，须随删条目同步更新。

## 4. 方案

1. `atlas-kit/manifest.json`：删除 5 个 asset 条目（peak02 / deadtree / island_rock 在 `assets`，town02 / plinth 在 `support_assets`），把 `raster_count` 与 `web_asset_count` 从 26 改为 21。源 manifest 的 `style` 描述是静态文案「21 底件 webp + 9 SVG」，与本次计数无关，不动。
2. `template/60-map-surface.js`：`ATLAS_AUTO_STAMP.hamlet` 的 `geo_l3_town_02` → `geo_l3_town_01`；`island` 的 `geo_l3_island_rock_01` → `geo_l3_island_reef_01`；删除 759–769 行整段 plinth 垫图逻辑（含 758 行注释）。
3. `atlas-kit/worlds/fanren/world.json:38`：`geo_l3_island_rock_01` → `geo_l3_island_reef_01`。
4. `atlas-kit/worlds/test-novel/world.json:29`：`terrain_peak_02` → `terrain_peak_01`；删除第 47 行 `veg_dead_tree_01`（唯一引用）。
5. 删除真相源 5 张 webp：`atlas-kit/resource_*.webp`。
6. 跑 `python scripts/sync_skills.py` 重生成 `skills/novel-atlas/`：同步 viewer.js、manifest、剔除 5 张素材，并 prune 掉副本里的旧图。
7. `output/fictional/atlas/spatial.json`：`terrain_peak_02` → `terrain_peak_01`；删除 6 条 `veg_dead_tree_01` stamp 条目；用 `store._sha` 重算 `output/fictional/atlas/manifest.json` 里 spatial 切片的 sha256（count 不变仍为 2），保持文本级单行替换以最小化 diff。
8. 补 `tests/test_kit_asset_prune.py`：断言五张图不在真相源与副本中；`60-map-surface.js`、两个 world.json、fictional 的 spatial.json 中不再出现五个旧 id；manifest 计数与实际条目一致。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| plinth_01（唯一台基垫图） | 移除整段垫图逻辑 | 殿宇本体自带台基，移除仅少一圈外台，视觉损失小；无同级可换 | 换成建筑图当垫图会双建筑叠图；保留素材与用户「移除」诉求冲突 |
| veg_dead_tree_01（vegetation 唯一素材） | 删掉 test-novel 的唯一引用 | 无同级；同世界其它植被本就是悬空引用 | 换成 veg_pine_01 仍不在素材库，同样不显示 |
| island_rock → reef 造成示例两张相似礁岛 | 仍替换为 reef_01 | 遵守「同级替换」，接受视觉重复 | 删 fanren 引用会少一个岛标记，不符「替换」 |
| 改动范围 | 真相源 + skill 副本 | 用户明确选择 | 重建 demo/output 会扩大 diff 且非瘦身所需 |
| manifest `style` 静态文案 | 不动 | 由 sync 脚本按 main/support 条数重算副本文案，源文案与计数无关 | 改源文案无实际收益 |

## 5. 影响范围、风险与回滚

- 影响：`atlas-kit/manifest.json`、5 张 `atlas-kit/resource_*.webp`、`template/60-map-surface.js`、两个 `atlas-kit/worlds/*/world.json`、`output/fictional/atlas/spatial.json`、`tests/test_kit_asset_prune.py`（新增），以及 `skills/novel-atlas/` 全部生成副本。
- 保持不变：渲染契约、字段结构、CLI、demo/output 历史产物、reuse-report 统计快照。
- 主要风险：漏改引用导致渲染缺图 → 用新增测试断言五个旧 id 在真相源中清零，并用 `sync_skills.py --check` 守副本一致。风险低：三处替换均为 manifest 现存 id，两处删除均已确认无其它真相源引用。
- 回滚：`git checkout` 恢复上述文件与五张图，重跑 `sync_skills.py`；无数据迁移。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 新增契约测试 | `python -m unittest tests.test_kit_asset_prune -v` | 五图不在真相源与副本；旧 id 引用清零；计数一致 | 通过（4/4） |
| 副本一致 | `python scripts/sync_skills.py --check` | 通过 | 通过（缺 0 · 旧 0 · 余 0） |
| 打包体积 | `python scripts/pack_skill.py --out .tmp/prune-check.zip` | 解压后体积较 3.00 MiB 下降 | 通过：解压后 2.73 MiB / 139 文件（原 3.00 MiB / 144 文件） |
| skill 包自检 | `python -m unittest tests.test_skill_vendor tests.test_pack_skill -v` | 通过（含 3 MiB 上限） | 通过（17/17） |
| 全量单测 | `python -m unittest discover -s tests -v` | 全部通过 | 723 项，1 项失败：`test_design_docs.test_wip_is_not_merged`。失败因仓库预先存在的两份已跟踪 WIP（`20261216-declarative-collections`、`20261217-viewer-css-dedup`）在 master 触发门禁，与本次改动无关；本方案为未跟踪新文件，不受该门禁影响，其余 722 项通过 |
| 样例构建 | `python scripts/validate.py --book output/fictional`、`python scripts/build.py --book output/fictional --out .tmp/build-check --skip-validate` | 通过，无缺图报错 | 通过：validate 通过（2 警告）；build 内联 21 张图、无缺图 |

## 7. 决策记录

- 2026-12-17：用户确认 plinth_01「移除台基效果」，理由为殿宇本体已自带台基、视觉损失小。
- 2026-12-17：用户确认 veg_dead_tree_01「直接删掉引用」。
- 2026-12-17：用户确认 island_rock → reef_01，接受 fanren 示例两张相似礁岛。
- 2026-12-17：用户确认改动范围为真相源 + skill 副本，不动 demo/output 样例产物。
- 2026-12-17：打包测试暴露 `output/fictional/atlas/spatial.json` 是 git 追踪的验证样例、被 validate 硬校验；用户确认纳入范围，按已定策略修复其 7 处旧引用。原「不动 output」边界据此修正。
- 2026-12-17：追加范围——重建 demo + 三本真实书（凡人修仙传/蛊真人/遮天）的 index.html，使产物用上新模板与新素材集。用户确认。
- 2026-12-17：`output/凡人修仙传/atlas/spatial.json` 的 `map_layout.atlas.stamps` 有 3 处旧素材引用（1×town_02、2×island_rock，手工地图配置、不在抽取批次中）；用户确认同级替换（town_02→town_01、island_rock→reef_01）并重算 spatial checksum，使 build 前置校验通过。
