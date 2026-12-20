# 代码生成不规则区块边界（海湾与离岸小岛）

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-20 |
| 所属模块 | template |
| 需求来源 | 用户选择 B 档并要求「起伏再夸张一点，加入明显海湾和离岸小岛」，随后确认「可以就按这个方案」 |

## 1. 原始诉求

> 选 B 档，但起伏再夸张一点，加入明显海湾和离岸小岛。可以就按这个方案。

把手绘感的随机不规则区块边界用代码生成，并固化到数据；不保留 `source_polygon`。

## 2. 目标与边界

**目标**

- 用代码从区块子树节点生成确定性的不规则边界：明显起伏、海湾、离岸小岛。
- 生成结果原地覆盖 `regions[].polygon`，并用 `parts` 存主岛+离岸小岛；不新增 `source_polygon`。
- 渲染、编辑器描边、同级重叠检测、节点包含检测、避让约束全部使用最终 `polygon`/`parts`。
- 先把蛊真人数据落到方案 B++（`amp=6.8`、3 个海湾、4 个小岛，按区块尺寸缩放）。

**非目标**

- 不手绘，不做运行时随机（固定种子，结果固化在数据里）。
- 不改 `places` 归属；不改派生 L1 的凸包算法（本次只处理有手写区域的区块）。
- 不要求相邻区块共享边界；重叠仍由审计兜底。

## 3. 现状

- 蛊真人 `r_nanjiang`、`r_qingmaoshan`、`r_donghai` 是手写规则多边形；原始节点实际簇范围比南疆矩形小，直接给矩形加抖动仍像矩形。
- 基于节点凸包 + 多频噪声 + 节点安全约束的 B++ 原型已生成预览：南疆 97 个节点全部在主岛内，右缘未碰东海。
- 离岸小岛需要区块支持多片 `parts`；当前 JS 模型的度量/包含已支持 parts，但 L1 渲染、编辑器平移、Python 重叠审计与契约校验还不支持。

## 4. 方案

1. **生成模块** `scripts/novel_atlas/map/organic.py` + CLI `scripts/map_organic.py`：
   - 从区域对应地点的子树原始节点取点，凸包作骨架；
   - 径向包络 + 固定种子多频噪声（B++ 参数：`amp=6.8`、`pad=2.4`，小区域按尺寸缩放），节点角度硬约束保证节点在岛内；
   - 在包络与节点约束余量最大的方向挖 3 个左右海湾；
   - 主岛外侧按固定种子生成 4 个左右离岸小岛（不与主岛/其他区块重叠，限制在 0–100 画布内）；
   - 结果写入 `spatial.json` 根目录源文件的 `regions[].polygon` 与 `regions[].parts`，不写 `source_polygon`。
2. **数据契约**：`regions[].parts` 可选数组，每片 `{polygon}`；`polygon` 保留主岛供兼容。审计校验 parts 合法性；更新 `contracts.py` / `schema-spatial.md`。
3. **前端**：
   - `50-map-model.js`：已有 `map2dRegionParts` 度量/包含继续使用；编辑器平移同时平移 `parts`；手写区域有 `parts` 时不再做 Catmull 圆角。
   - `60-map-surface.js`：L1 底色/陆海/虚空/底图裁切按 `parts` 逐片绘制。
4. **Python 审计**：`overlap.py` 支持 `parts` 的并集面积、包围盒、包含与采样求交；`derived.py` 保留 parts；`audit.py` 校验 parts 并继续检查节点越界。
5. **应用与验证**：对蛊真人 `r_nanjiang`、`r_qingmaoshan`、`r_donghai` 生成边界，写回根 `spatial.json` → 重跑 `merge.py` → `validate.py` → `atlas_map.py audit` → `build.py`；补测试与文档。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| 随机形状来源 | 节点凸包 + 径向噪声 + 海湾 + 小岛，固定种子 | 形状明显不是矩形，节点全包含；结果固化可复现 | 运行时随机（不可复现）；手绘（用户明确不要） |
| 原始多边形 | 直接覆盖，不保留 `source_polygon` | 用户明确要求不保留 | 保留源多边形 |
| 多片表示 | `parts` 存主岛+小岛，`polygon` 保留主岛 | 兼容现有 schema/读取；JS 度量已支持 parts | 只存单个 polygon（画不出小岛）；把每个岛拆成独立 region（语义不对） |
| 子区域 | 青茅山同样按子树节点生成 | 可同时把之前 5 个原始越界节点包进青茅山 | 只生成南疆（青茅山仍是硬多边形且 5 个节点继续越界） |

## 5. 影响范围、风险与回滚

- 影响：`scripts/novel_atlas/map/{organic,overlap,derived,audit,contracts}.py`、新增 `scripts/map_organic.py`；`template/50-map-model.js`、`template/60-map-surface.js` 及 skill 同步产物；`skills/novel-atlas/references/{map,schema-spatial}.md`；`docs/功能文档.md`、`CHANGELOG.md`；`tests/`；`output/蛊真人/spatial.json`（数据源）与 `atlas/`、`index.html`（重建）。
- 风险：小区域/子区域生成边界可能超出父区块或与其他区块重叠 → 生成后跑审计，必要时调整参数或跳过冲突小岛；`parts` 会让重叠/包含计算变慢 → 采样网格与点数控制；编辑器平移需同步 parts。
- 回滚：revert 代码提交并从 `spatial.json` 备份/版本记录恢复原多边形（不保留 `source_polygon`）。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 单元 / 契约 | `python -m unittest tests.test_map_organic tests.test_map_block_metrics tests.test_atlas_map -q` | parts 渲染/重叠/包含、生成确定性、旧测试通过 | 通过：`Ran 29 tests ... OK`；新增 `tests/test_map_organic.py` 覆盖生成确定性、不保留 `source_polygon`、parts 重叠/包含、非法 parts 校验与 viewer 度量 |
| 真实书回归 | 生成并写回蛊真人，重跑 merge/validate/audit/build | 审计 0 重叠、节点越界 0；页面正常 | 通过：`map_organic.py` 覆盖 `r_donghai`、`r_nanjiang`、`r_qingmaoshan`（各 360 点主岛 + parts 3/5/3 片）；merge 后 validate 0 错误 118 警告；audit 0 错误 3 警告（仅显式 attach 提示），同级重叠 0、节点越界 0；页面 6297.6 KB 重建成功 |
| 全量测试 | `python -m unittest discover -s tests -q` | 全绿 | 通过：`Ran 888 tests ... OK (skipped=1)`（修复架构导航后） |
| 同步 / 重装 | `sync_skills.py --check`、skill 入口复跑 | 一致可用 | 通过：指纹 `8ddb7c05a601`；`sync_version.py --check` 4.20.0 一致 |

## 7. 决策记录

- 2026-12-20：用户选 B 档并要求加强起伏、海湾和离岸小岛，确认按 B++ 方案落地；不保留 `source_polygon`。
