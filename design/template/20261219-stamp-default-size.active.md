# 压低地图 stamp 默认宽度并提示偏大的显式配图

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-19 |
| 所属模块 | template |
| 需求来源 | 用户原话：「如何避免其他小说生成的地图也像蛊真人这么大」「按这个方案修改代码、文档和测试」 |

## 1. 原始诉求

> 蛊真人的主图 stamp 明显偏大，凡人修仙传的配图正常。需要避免其他小说生成地图时也出现这么大的配图。

背景：两本书使用同一套渲染代码和同一个 `ATLAS_STAMP_SCALE = 1.4`，尺寸差异来自各自 `map_layout.atlas.stamps[].w` 与素材类型。进一步核对发现，新书容易生成大图的原因是项目自身的默认值、文档示例和审计都偏向 `w≈8`：地图编辑器挂建筑默认 `architecture: 8`（attach 后占画布宽 11.2%），文档示例是 8.4/8.5，虚构样例也是 8.4，审计只校验 `0 < w <= 100`。

## 2. 目标与边界

**目标**

- 未显式写 `w` 的显式 stamp 使用更小的默认宽度：建筑与景物（`architecture` / `stamp`）默认 4.5，地形 14、水 10、植被 6 保持不变。
- 地图编辑器挂建筑、渲染默认宽度、碰撞/避让默认宽度三处共用同一份默认值常量，避免只改一处导致视觉与避让不一致。
- 文档与示例统一推荐区间：attach 的建筑/景物 `w` 建议 3–5.5，示例从 8.4/8.5 改为 5.0。
- `atlas_map.py audit` 对建筑/景物类显式 stamp 的 `w > 6` 给出 warning（attach 后实际宽度超过画布宽 8.4%），不阻断构建。
- 自动配图与已有书数据不变：自动配图 `pick.w` 在 3.0–4.2，已有书显式 `w` 保持原值。

**非目标**

- 不改渲染公式与 `ATLAS_STAMP_SCALE = 1.4`。
- 不自动改写已生成书籍（如 `output/蛊真人`）的 `spatial.json`。
- 不改 `atlas-kit` 素材文件本身或像素内容。
- 不改地形/水体/植被默认宽度，也不限制自由摆放的山体云雾 `w`。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| 地图编辑器挂建筑默认很大 | `template/70-map-ui.js:392-395` 用 `defaults[asset.type]`，其中 `architecture: 8` | 新挂的建筑 attach 后为 `8 × 1.4 = 11.2` 画布宽百分比 |
| 渲染与碰撞回退默认同样是 8 | `template/60-map-surface.js:739-742`、`template/50-map-model.js:1073-1077` | 不写 `w` 的显式建筑同样偏大 |
| 文档与样例教的是大值 | `skills/novel-atlas/references/schema-spatial.md:234` 为 8.5，`web-contract.md:98` 为 8.4，`output/fictional/atlas/spatial.json:443` 为 8.4 | 模型或人按示例生成就会落到 8 左右 |
| 审计无过大提示 | `scripts/novel_atlas/map/audit.py:583-584` 只校验 `(0,100]` | 问题无法在 audit/CI 暴露 |
| 蛊真人 vs 凡人 | 蛊真人显式 `w` 4.4–8.0（均值 6.30），凡人 2.4–5.6（均值 4.34）；蛊真人多用 `arch_*`，凡人多用透明边更大的 `geo_l3_*` | 差异来自数据与素材类型，不是渲染器 |

事实与推断：

- 自动配图 `ATLAS_AUTO_STAMP` 的 `w` 为 3.0–4.2，乘 1.4 后最大约 5.9，在合理范围。
- 新书若按文档示例或地图编辑器生成显式 stamp，会复现蛊真人的偏大效果。

## 4. 方案

1. `template/50-map-model.js`：在 `ATLAS_STAMP_SCALE` 旁新增共享常量 `ATLAS_STAMP_DEFAULT_W = { terrain: 14, water: 10, architecture: 4.5, vegetation: 6, stamp: 4.5 }`；`stampWorldSize` 的默认宽度改用它。
2. `template/60-map-surface.js`：`drawAtlasStamp` 的 `defaults` 改用 `ATLAS_STAMP_DEFAULT_W`。
3. `template/70-map-ui.js`：挂建筑默认 `w` 改用 `ATLAS_STAMP_DEFAULT_W[asset.type] || 5`。
4. `scripts/novel_atlas/map/contracts.py`：新增 `STAMP_W_WARN = 6`、`STAMP_W_RECOMMENDED = (3, 5.5)`，并在 `MAP_CONTRACT_ROWS` 增加 `atlas.stamps[].w` 说明行，重新生成 `schema-spatial.md` 的契约速查块。
5. `scripts/novel_atlas/map/context.py`：新增 `atlas_asset_types(root)` 返回 web 资产 `id → type`，供审计判断建筑/景物类。
6. `scripts/novel_atlas/map/audit.py`：对 `type in ("architecture", "stamp")` 且 `w > STAMP_W_WARN` 的显式 stamp 发 warning（attach 时写出实际宽度 `w × 1.4`），不阻断构建。
7. 文档：`schema-spatial.md` 的 `w` 字段说明与示例、`web-contract.md` 示例与 `w` 说明、`map.md` 摆放规则补推荐区间与审计 warning；虚构样例 `output/fictional/atlas/spatial.json` 的 8.4 改 5.0 并更新 `atlas/manifest.json` 的 spatial 校验和；重建 `demo/index.html`。
8. 测试：在 `tests/test_map_two_scale.py` 增加默认宽度与审计警告测试；跑 `sync_skills.py`、全量测试与样例构建。
9. 版本与记录：按功能变更升 `VERSION` 到 4.17.0、在 `CHANGELOG.md` 增补本节并运行 `sync_version.py --write`。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| 默认宽度值 | 建筑与景物 4.5，地形/水/植被保持 14/10/6 | attach 后约画布宽 6.3%，接近凡人正常观感；背景件不应一起缩小 | 全部降到 5；保持 8 只改文档 |
| 默认值归属 | `50-map-model.js` 导出共享常量，60 与 70 引用 | 三处默认值必须一致，避免视觉与碰撞框分叉 | 三处各写一份常量 |
| 审计阈值 | `w > 6` 且资产类型为 `architecture` / `stamp` | attach 后 8.4% 是明显偏大的分界；地形/水体/植被背景件允许更大 | 对所有资产统一限制；只提示 attach 条目 |
| 已有书 | 不自动改 `output/蛊真人` 等书数据 | 已有书是作者数据，自动改会覆盖手工配置；只约束后续生成 | 批量缩放已有书 `w` |

## 5. 影响范围、风险与回滚

- 影响：`template/50-map-model.js`、`template/60-map-surface.js`、`template/70-map-ui.js`；`scripts/novel_atlas/map/{contracts,context,audit}.py`；`skills/novel-atlas/` 同步产物；`skills/novel-atlas/references/{schema-spatial,web-contract,map}.md`；`output/fictional/atlas/{spatial,manifest}.json`、`demo/index.html`；`tests/_map_viewer_harness.py`、`tests/test_map_two_scale.py`；`VERSION`、`CHANGELOG.md` 及版本标记文件。
- 保持不变：渲染公式、`ATLAS_STAMP_SCALE`、自动配图参数、已有真实书数据、地形/水体/植被默认宽度。
- 主要风险：漏改某处默认值导致绘制与碰撞框不一致 → 共享常量 + 单测/静态断言；文档示例与审计阈值不一致 → 阈值与推荐区间收在 `contracts.py` 并在文档引用；demo/fictional 产物不同步 → 重建并跑相关测试。
- 回滚：revert 对应提交即可；无数据迁移，无存储键。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 单元 / 契约 | `python -m unittest tests.test_map_two_scale tests.test_contract_docs -q` | 默认宽度、编辑器默认值、审计 warning 与阈值边界断言通过 | 通过：61 tests OK |
| 文档门禁 | 同上（`SpatialDocTest`） | 生成契约块与文档一致 | 通过 |
| 同步校验 | `python scripts/sync_skills.py` 后 `--check` | 缺 0 · 旧 0 · 余 0 | 通过：写入 4 个，指纹 `7af18ebe4017` |
| 全量测试 | `python -m unittest discover -s tests -q` | 全绿 | 通过：849 tests OK（1 skipped） |
| 真实书审计 | `atlas_map.py --project-root . audit --book "output/蛊真人"` 与凡人 | 蛊真人超大条目出现新 warning；凡人无新增 warning | 通过：蛊真人报 4 条偏大（`w` 8.0/7.6/8.0/7.4），凡人无偏大 warning |
| 样例重建 | `validate.py --book output/fictional`、`build.py --book output/fictional --out <tmp>`、重建 `demo/index.html` | 退出 0，产物含新默认常量与审计提示 | 通过：validate 通过（2 条既有警告），样例构建 2346.4 KB，demo 仅 `index.html` 变更 |
| 技能包体积 | `pack_skill.py --out <tmp>` | 解压后 ≤ 3 MiB | 通过：压缩后 1.83 MB，解压后 2.85 MiB，146 文件 |
| 版本与同步 | `sync_version.py --write` 后 `--check`、`sync_skills.py --check` | 版本标记一致、同步零漂移 | 通过：4.17.0 一致，同步零漂移 |

## 7. 决策记录

- 2026-12-19：用户确认按「降默认值 + 改文档示例 + 审计 warning」方案修改代码、文档和测试；新建分支 `fix/stamp-default-size`，WIP 方案落盘。
- 2026-12-19：实现偏离——未重建 `output/fictional/index.html` / `data.js`（仓库历史中模板变更不刷新该样例的静态快照，且重建会删除受版本管理的旧 `data.js`）；仅更新样例源数据与切片校验和，并重建实际部署产物 `demo/index.html`。
- 2026-12-19：测试与验证完成，结果回写本文件，状态转 ACTIVE。
