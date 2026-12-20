# map_organic 增加 --all 一键重生成整张 2D 地图

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-20 |
| 所属模块 | template |
| 需求来源 | 用户原话「我不满意啊，能不能改成一键重新生成2d地图。地图的所有内容都重新生成。」「这个功能是可选的」 |

## 1. 原始诉求

> 我不满意啊，能不能改成一键重新生成2d地图。地图的所有内容都重新生成。
>
> 这个功能是可选的

上一轮 `map_organic.py --seed` 只换了 6 个 L1 区块底形，节点坐标、地形、路线曲线、标签位置都没变，整张地图看起来仍然一样。用户要一个**可选的一键入口**，按新种子把 2D 地图的全部几何内容重新生成，并写回数据、重建页面；不传该开关时保持现有 `map_organic.py` 行为不变。

## 2. 目标与边界

**目标**

- `map_organic.py` 新增可选 `--all` 开关：一键重生成整张 2D 地图的几何内容并重建页面。
- 重生成内容：全部节点 `x/y`（按 `places.parent` 层级聚类、区块内避让）、区块 `polygon/parts`、区域 `label_at`、`terrain.ridges/rivers/lakes` 的位置与形状、`routes[].curve`、`political_regions[].polygon/label_at`、无 `attach` 的自由 `atlas.stamps[].x/y`。
- 保留叙事语义字段：地点/区域/地形名称、`regions[].id/name/shape/layer/base/baseOpacity/islands`、节点 `place/layer/rank/label`、路线 `s/t/kind/label`、stamp 的 `asset/attach/w/markerOffset`、`atlas.markers/title/seal/compass/disclaimer/titleByLayer` 等配置。
- 同一 `--seed` 结果确定；换 `--seed` 整张地图几何全部变化。
- `--all` 写回书根 `spatial.json`、`atlas/spatial.json` 与 `atlas/manifest.json` 的 spatial 条目，并调用 `build.py` 重建 `index.html`；写回前先跑 audit 与 validate，有错误不写任何文件。
- 不传 `--all` 时 `map_organic.py` 行为与现有契约完全一致。

**非目标**

- 不改默认（不传 `--all`）的底形生成结果与 `--seed` 语义。
- 不重写 `places`、`spatial_relations`、`relations` 等非地图数据；不改变地图层级结构、stamp 语义配置与标题/印章/罗盘固定位置。
- 不新增独立的 map 重生成脚本或页面按钮；入口收在现有 `map_organic.py` 的可选开关里。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| 上一轮换 `--seed` 后只有 6 个区块轮廓变化 | `scripts/novel_atlas/map/organic.py` 只重写 `regions[].polygon/parts`；`map_layout.nodes/terrain/routes/label_at` 原样保留 | 缺少覆盖整张地图几何的生成器 |
| 现有 `map_organic.py` 只写书根 `spatial.json` | `scripts/map_organic.py` 只调用 `apply_organic_layout` 并写 `sp_path`；不更新 `atlas/spatial.json`、manifest，也不重建页面 | 需要「一键」把写回 atlas 与重建页面串起来 |
| 区块底形生成已能避让其他 L1 节点与区块 | `organic.py::apply_organic_layout` 的 `main_avoid` / `avoid`；审计有「区块覆盖同父其他分支地点」规则 | 重排节点后仍由生成器与审计兜底；子区块需额外避让同父其他分支节点 |
| 运行时有节点/标签/建筑避让与区块包含检查 | `template/50-map-model.js::buildMap2dModel`、`novel_atlas/map/audit.py` | 生成坐标只需合理分布并落在区块内，细节避让仍由渲染侧处理 |

事实与推断：新布局采用「按 L1 权重切分画布 → 区块内按父子层级聚类摆放节点 → 围绕新节点生成有机底形」，是否会产生区块重叠/越界/覆盖兄弟分支由 `atlas_map.py audit` 验证；若审计出现几何 warning/error 则调整算法或种子，不写回坏数据。

## 4. 方案

1. **新增生成模块** `scripts/novel_atlas/map/regen.py`：
   - `regenerate_map_layout(layout, places, *, seed=None, islands=None)` 返回新 layout（不修改入参）。
   - 节点重排：按节点所属 L1 祖先分组，按节点数开方权重用带种子的 treemap 切分画布（外边距 4、区块间留缝 8）；L1 内先给子区块（如 L1 内的 L3 子区域）分独立子矩形并留更大间隔（10），再在各自矩形内按父子层级放置节点：根节点网格抖动散布、子节点围绕父节点环形搜索并做最小间距避让（有 stamp 3.0、带标签 2.4、无标签 1.7），坐标取 1 位小数并限制在 0–100。
   - 区块底形：调用 `apply_organic_layout(..., seed=seed, islands=islands)` 重生成全部区块 `polygon/parts`。
   - 区域标签：按新多边形重算 `label_at`（包围盒中心落在面内用它，否则用面积质心，都不在则移除）。
   - 地形：保留 `name/width`，按 `region` 字段或名称匹配地点归属选目标区块，在该区块多边形内用种子重新生成山脊/河流折线（4–5 个内部点）与湖泊 blob（9 点）。
   - 路线：保留 `s/t/kind/label`，按新节点位置重算 2 个控制点的 `curve`（端点距离 <8 则移除 curve 保持直线）。
   - 势力面：按成员地点的新节点坐标凸包外扩 3 生成 `polygon`，`label_at` 取质心。
   - 自由 stamp：无 `attach` 且带 `x/y` 的景物按种子重新落点（优先落在同 `layer` 区块内）。
2. **区块底形避让补齐** `organic.py::apply_organic_layout`：非 L1 区块（`own.parent` 存在）的主岛 `main_avoid` 加入同父其他分支节点的 `REGION_NODE_CLEAR` 安全框，与审计「区块覆盖同父其他分支地点」同口径；L1 原有逻辑不变。
3. **CLI** `scripts/map_organic.py`：
   - 新增 `--all`（可选开关，`--regions` 同用时直接报用法错误）。
   - `--all` 流程：生成新 layout → 用 atlas 数据组装候选跑 `audit_data` 与 `validate.validate`，有 error 直接退出不写文件 → 原子写回书根 `spatial.json`（存在时）、`atlas/spatial.json` 与 `atlas/manifest.json` 的 spatial 条目 → 子进程调用 `build.py --book` 重建页面；`--json` 时构建输出不混入 stdout。
   - 不传 `--all` 走原路径不变。
4. **契约与文档**：`map/contracts.py` 的 `map_organic.py` 契约行补充 `--all`；重生成 `schema-spatial.md` 契约块；`map.md`、`docs/功能文档.md`、`docs/ARCHITECTURE.md`、`CHANGELOG.md` 同步；升版本到 4.21.0。
5. **测试**：新增 `tests/test_map_regen.py` 覆盖确定性/换种子变化/语义字段保留/坐标范围/节点落在区块内/地形与路线与势力面有效/审计无错误；另测 `map_organic.py --all` 在临时书副本上写回 atlas 与 manifest 并产出页面。

## 5. 影响范围、风险与回滚

- 影响：`scripts/novel_atlas/map/{regen.py,organic.py}`、`scripts/map_organic.py`、skill 同步副本、`map.md`/`schema-spatial.md`/`docs/功能文档.md`/`docs/ARCHITECTURE.md`/`CHANGELOG.md`/`VERSION`、`tests/test_map_regen.py`、`output/蛊真人` 数据与页面。
- 保持不变：不传 `--all` 的 `map_organic.py` 行为；`map_layout` 字段契约与地图层级；`places`/`spatial_relations` 等非地图数据。
- 主要风险：新布局出现区块重叠、节点越界或区块覆盖同父其他分支节点 → 写回前 audit/validate 拦截；算法上用区块间隔 + 子区块独立子矩形 + 底形避让降低概率，验证时以审计 0 几何 warning/error 为准。
- 回滚：`--all` 为可选开关，不传即回到旧行为；数据回滚用 git 恢复代码后以原种子重跑 `map_organic.py`，或直接恢复备份的 `spatial.json`。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 单元 / 契约 | `python -m unittest tests.test_map_regen tests.test_map_organic tests.test_atlas_map tests.test_map_block_metrics tests.test_contract_docs -q` | 同种子确定、换种子全变、语义保留、审计无错误、契约一致 | 通过：`test_map_regen` 3 tests OK；相关地图用例与契约测试通过 |
| 真实书回归 | `map_organic.py --book output/蛊真人 --seed 20261221 --all --json` → audit → validate → build → 截图 | 节点/区块/地形/路线/标签全部变化；审计 0 错误、无几何 warning；页面正常 | 通过：6 个区块全部变化、216 个节点重排；audit 0 errors / 3 条原有显式 attach 警告、无区块重叠/节点越界/覆盖兄弟分支 warning；validate 通过（118 条原有数据警告）；页面重建 6.3MB；Chrome 截图确认新布局正常渲染 |
| 全量测试 | `python -m unittest discover -s tests -q` | 全绿 | 通过：898 tests，仅本方案 ACTIVE 文档两行「待验证」门禁失败，回写后 `tests.test_design_docs` 通过（其余用例全绿） |
| 重装验证 | `pack_skill.py` 打包解压到 `.tmp/reinstall-full`，对样例书副本跑 `map_organic.py --help` 与 `--all --seed demo --json` | 新装 skill 命令可用、`--all` 写回 atlas 并重建页面 | 通过：help 含 `--all`；样例书返回 `ok/full/built` 与 2 个变更区块 |
| 同步 / 检查 | `sync_skills.py` / `--check`、`sync_version.py --write` / `--check` | 一致 | 通过：sync_version 写入 5 个文件、`--check` 4.21.0 一致；sync_skills 写入 4 个、`--check` 指纹 `752cfd80bbaf` 一致 |

## 7. 决策记录

- 2026-12-20：用户明确「这个功能是可选的」；实现为 `map_organic.py` 的可选 `--all` 开关，不改变默认行为，也不新增独立脚本或页面按钮。
- 2026-12-20：保留叙事语义（名称/层级/rank/label/路线端点/stamp 与 marker 配置/标题印章），只重生成几何与布局；避免随机破坏原文证据与配置。
