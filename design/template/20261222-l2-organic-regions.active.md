# L2 区块改为与 L1 同源生成（有机底形、不带岛链与海湾）

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-22 |
| 所属模块 | template |
| 需求来源 | 用户：「你觉得l2能不能改成跟l1一样的区块生成方式，只不过不带岛屿和海湾。」「先出文档。3.只要l2有子地点就给区块。」 |

## 1. 原始诉求

> 你觉得l2能不能改成跟l1一样的区块生成方式，只不过不带岛屿和海湾。
>
> 先出文档。3.只要l2有子地点就给区块。

当前 L1 与 L2 区块是两套生成机制：L1（及手写子区域）由 `organic.py` 静态生成固定有机底形并落盘；L2 由前端 `buildAtlasRegions` 每次渲染用像素场按 L3 根地标半径 `r(n)` 派生（不落盘）。用户希望 L2 也改用同一套有机底形生成，只去掉岛链与海湾；并明确触发条件为「只要 L2 有子地点就给区块」（不再要求必须有 L3 根地标）。

## 2. 目标与边界

**目标**

- L2 区块改由 `organic.py` 生成固定有机底形并写盘到 `regions[]`：凸包 + 外扩 + 噪声，**不带岛链、不带海湾**；有子地点的 L2 一律给区块。
- **彻底下线前端 L2 像素场派生**：主图 L2 区块只认落盘 `regions[]`；落盘 L2 与 L1 同样走固定底形 + 局部鼓包 + 静态 `audit`。
- 《蛊真人》重生成 L2 区块并重建页面（本次只迁移蛊真人）。

**非目标**

- 不改局部图（抽屉）自己的像素场分区（`55-map-region-surface.js` 的 `atlas2dSurfaceMasks` 继续给 `72-map-detail.js` 用）。
- 不改 L1 底形的岛链/海湾规则与触发条件。
- 不改 `stamp` 世界单位口径与 regen 的 stamp 外框占位。
- 不迁移 `demo` / 其他书的数据（未迁移书没有落盘 L2 区块，将不再绘制 L2 区块面，只剩节点；需要时重跑 `map_organic.py --all` 补齐）。
- 不重做 regen 的 L1 排布算法。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| L1 与 L2 是两套生成器 | L1：`organic.py::generate_region_organic` 写 `regions[].polygon/parts`；L2：`50-map-model.js::buildAtlasRegions` 像素场派生 `r_auto_*`，不落盘 | 把 L2 迁到 organic，并删除前端像素场派生 |
| organic 已支持非 L1 子区域 | `own_level != 1` 时 `islands` 默认关；`contain_poly` 用父区块裁剪；现有 `r_qingmaoshan`（layer=p_nanjiang、name=青茅山 L3）即有机子区域 | 只差关海湾与补壳/排序 |
| 海湾对所有层级都开 | `generate_region_organic`：`bays = max_bays if span >= 34 else min(max_bays, 2)`；`max_bays=3` 默认 | 需新增 `bays` 参数（L2 传 0） |
| 前端会覆盖手写 L2 | `buildAtlasRegions` 的 L2 合并循环对 `byPlace` 里所有 level=2 区域执行 `reg.polygon = s.polygon; reg.derived = true` | 下线像素场派生后自然消失；只保留落盘 L2 |
| 触发条件现状 | 蛊真人 77 个 L2：有子地点 28 个（全部有子树节点）；其中当前被像素场派生面的是 17 个 | 改为「有子地点」后共 28 个 L2 区块（新增 11 个） |
| 新增 11 个 L2 的形态 | 仅 L4 子地点（北部大冰原、长生天、菇人乐土、海市、地脉、碧潭福地、繁星洞天）、L3 嵌套（青玉福地）、L3+L4（狐仙福地、星象福地）、子 L2（绿天碎片世界 → 羽圣城） | 触发条件要覆盖所有有子地点形态 |
| 存在嵌套 L2 | 绿天碎片世界（L2）→ 羽圣城（L2） | organic 生成顺序需按归属树深度（父先于子），不能只按 level/id 排序 |
| 子 L2 补壳 | `_ensure_l1_regions` 只给 L1 补壳 | 需新增「有子地点的 L2 自动补壳」 |
| 点数与体积 | organic 默认 `n_ang=360`；28 个 L2 落盘 360 点约 +150KB JSON（内联进单文件页） | L2 用 180 点 |
| `regionRadius` 仍被排布使用 | `regen._region_places` 用 L3 根地标数算半径做簇权重/安全区；前端像素场也用 | 按配套方案 `20261222-l2-region-size` 一并下线：regen 改用新 L2 尺寸估算，字段/校验/warning 移除 |
| 旧数据会丢 L2 面 | 用户选择彻底下线像素场 + 只迁蛊真人：`demo`（凡人修仙传）等未迁移数据没有落盘 L2 区块 | 已知后果：demo/旧书不再画 L2 区块面（节点仍在）；重跑 `map_organic.py --all` 即可补齐 |

事实与推断：以上均已读码与统计确认；决策已全部拍板（见第 7 节）。

## 4. 方案

1. **`organic.py`**
   - `generate_region_organic` 新增 `bays=None`（`None` 沿用现行按跨度取值；`0` 不挖海湾）；L2 生成时 `bays=0`、`islands=False`、`n_ang=180`。
   - 新增 `_ensure_l2_regions(layout, places, nodes, by_id)`：遍历所有 `level == 2` 且**有子地点**、子树内至少有 1 个节点的地点；没有自己区域（`_region_place` 不指向它）时补壳：`id = "r_" + (pid 去 p_ 前缀)`（重名时按 L1 规则加 `_l2` 后缀）、`name = 地点名`、`layer = pid`、`shape` 按 `branch`（ocean→sea，realm→void，其余 land）。
   - `apply_organic_layout`：补壳时同时调 `_ensure_l1_regions` 与 `_ensure_l2_regions`；`targets` 排序键改为「区域地点的归属树深度 → level → id」，保证嵌套 L2 先父后子、`contain_poly` 能拿到父区块已生成 polygon。
   - L2 调 `generate_region_organic(..., bays=0, islands=False, n_ang=180)`；L1 保持默认（`bays=None`、`islands=None`、`n_ang=360`）。L2 `parts` 只有主岛。
   - 同 level 互相收边轮数从 4 提到 8（不重叠时首轮即退出，不影响旧结果）；残留重叠交给审计 warning。
2. **`regen.py`**
   - `_region_places` 改为覆盖所有「有子地点的 L2」（与区块触发同口径）：半径 `r(n)` 仍按子树内可见 L3 根地标数算，`n == 0` 时按 1 计（`r = base + step`）；继续用于 L1/L2 权重与排点安全区。新 L2 尺寸估算公式与 `regionRadius` 下线留给配套方案 B。
3. **前端 `50-map-model.js`**
   - 删除 L2 像素场派生：`buildAtlasRegions` 里的 `landmarks` 收集、`ensure()` 补 `r_auto_*` 壳、同父 Voronoi 分组/territory/清理、L2 合并循环与父子并集全部移除；只保留落盘 `regions[]`（L1 / L2 / 子区域）。
   - 仅服务 L2 派生的 `atlas2dRegionWorld`、`atlas2dMaskClearNodes`、`ATLAS_REGION_NODE_CLEAR` 等一并清理；`55-map-region-surface.js` 的 `atlas2dSurfaceMasks` 保留给局部图（`72-map-detail.js`）。
   - 落盘 L2 与 L1 一样进入 `authoredRegions` → `_base` → `atlasRegionWithLocalBulges`（局部鼓包）；`map2dRegionForbiddenNodes` 保留给编排检查器 `nodeOverlaps`。
4. **审计与脚本**
   - 落盘 L2 自动进入 `audit` 的静态检查（同 level 重叠、节点越界、覆盖同父其他分支）；`derived.py` 无需新增口径。
   - L2 区块的 `layer` 不作为地图层：`map2dLayerOptions` / `availLayers` 只收 L1 或标了 `map_layer` 的层根；`audit` 的「层根不是 L1 且未标 map_layer」warning 同样只对真正的层根检查（否则 28 个 L2 区块层会触发 28 条 warning、层下拉被 L2 淹没）。
   - `regionRadius` 字段与「半径被截断」warning 本方案暂不动（regen 仍在用）；由配套方案 B 随 L2 尺寸重算一并下线。
5. **数据迁移（只迁蛊真人）**
   - 备份现有 `spatial.json` / `atlas/spatial.json` / `index.html` 到 `.tmp`；跑 `map_organic.py --book output/蛊真人 --seed <挑 0 几何 warning 的 seed> --all`，生成 12 个 L1/子区域 + 28 个 L2 区域（共 40 个 `regions[]`），`audit` / `validate` 通过后重建页面。
   - `demo/index.html` 用新模板重建（数据不迁移，不再有 L2 区块面；仅 L1 区块 + 节点）。
6. **文档、版本与分发**
   - `schema-spatial.md`「主图双尺度」改写 L2 区块为固定有机底形（有子地点即建面、无岛链无海湾、180 点、`r_<地名>`）；`web-contract.md`、`map.md` 同步；`VERSION` 升 `4.24.0` + `CHANGELOG.md`；`sync_version.py --write/--check`、`sync_skills.py`（3 MiB 门禁）。
7. **测试**
   - 更新 `tests/test_map_two_scale.py`：删除/改写像素场 L2 派生相关断言（`RegionByLandmarksTest`、`r_auto_`、`regionRadius` 截断 warning 等），改为断言落盘 L2 被原样保留且不被派生覆盖。
   - 新增：L2 organic 无岛链无海湾、有子地点即建面（含仅 L4 子地点、子 L2 嵌套）、父包住子、同父 L2 不重叠（或 0 几何 warning）、`map_organic --all` 幂等、前端不再出现 `r_auto_*`。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| L2 区块触发条件 | **已定（用户）**：只要 L2 有子地点就给区块 | 用户明确指定；蛊真人 28 个 L2 有子地点（新增 11 个） | 只给有 L3 根地标的 L2（旧像素场触发） |
| 旧书兼容 | **已定（用户）**：彻底下线像素场派生 | 前端只认落盘 L2；未迁移旧书不再画 L2 面（节点仍在），重跑 `map_organic.py --all` 补齐 | 保留像素场兜底；下线并批量迁移全部书 |
| 同级 L2 互斥 | **已定（用户）**：regen 分格 + organic 收边 + audit 审计 | 改动最小；残留重叠由审计 warning 暴露 | 先划 Voronoi 地盘再有机化；重叠强制收缩 |
| L2 点数与 id | **已定（用户）**：180 点，`r_<地名后缀>`（与 L1 同规则） | 控制页面体积；命名与 L1 一致 | 360 点（体积大）；120 点 + `r_auto_`（命名不一致） |
| 本次迁移范围 | **已定（用户）**：只迁蛊真人 | 其他书需要时再跑 `map_organic.py --all` | 蛊真人 + demo；只改代码不迁书 |
| `regionRadius` 去留 | 本方案不动，由配套方案 `20261222-l2-region-size` 下线 | A 先做结构（落盘 L2 区块），B 再收尺寸与清字段，两个提交可独立回滚 | 在 A 里顺手删字段（会与像素场下线混在一个提交） |
| L2 排布预留半径 | A 暂沿用 `r(n)`（`n=0` 按 1 计）；B 改为 `r = clamp(1.8 + 0.8√n + 0.35√Σfp, 1.8, 8)` | 保持 A 独立可验证 | 在 A 里直接换新公式 |

## 5. 影响范围、风险与回滚

- 影响：`scripts/novel_atlas/map/{organic,regen,audit,contracts}.py`、`template/50-map-model.js`、`skills/novel-atlas/` 副本与文档、测试、`output/蛊真人` 数据与页面、`demo/index.html`、`VERSION` / `CHANGELOG.md`。
- 保持不变：L1 底形规则；局部图像素场；stamp 世界单位与外框占位；主图 `mainHidden` 规则；`55-map-region-surface.js` 的像素场工具。
- 主要风险：同父 L2 有机底形压到一起 → regen 分格 + 8 轮收边，残留由 audit warning 暴露，蛊真人重排后确认 0 几何 warning；嵌套 L2 父未先生成 → 按深度排序；落盘 L2 后页面体积增大 → 180 点控制；旧书/demo 丢 L2 面 → 已在决策中接受，重跑 `--all` 可恢复。
- 回滚：回退本次提交并恢复 `.tmp` 备份；删除新增 L2 区域条目即可回到旧数据形态（但前端像素场已下线，回滚需同时回退前端代码）。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 单元 / 契约 | `python -m unittest tests.test_map_organic tests.test_map_regen tests.test_map_two_scale tests.test_map_canvas tests.test_atlas_map tests.test_validate tests.test_contract_docs tests.test_map_block_drag -q` | L2 有机无岛链无海湾、有子地点即建面、父包住子、前端无 `r_auto_*` | 通过：175 tests OK（`test_map_organic` 新增 `L2OrganicRegionTest` 4 项；`test_map_two_scale` 改写为 `AuthoredL2RegionTest`；`test_map_block_drag` / `test_map_regen` / `test_map_canvas` 适配） |
| 真实书回归 | `map_organic.py --book output/蛊真人 --seed 3 --all` → `audit` / `validate` / `build`；Chrome 无头检查 | 40 个 `regions[]`（12 L1/子区域 + 28 L2）；audit 0 错误、0 几何 warning；无报错 | 通过：40 区块 / 513 节点，audit 0 错误 4 警告（3 条原有 attach + 1 条半径截断，0 几何 warning），validate 通过；无头实测 40 个区域（12 L1 + 28 L2，`r_auto_*` 0 个），大雪山福地 16.5×32.8 → 11.0×9.9、万兽混彩天 12.1×30.5 → 6.5×10.0、云盖大陆 13.5×33.4 → 11.7×13.2、龙鲸洞天 28.4×40.6 → 26.9×22.8，0 控制台报错；demo 重建后 3 个区域（天南/乱星海/虚天殿，无派生 L2）、0 报错 |
| 全量测试 | `python -m unittest discover -s tests -q` | 全绿 | 通过：908 tests OK |
| 同步 / 检查 | `sync_skills.py --check`、`sync_version.py --check`、`pack_skill` 体积 | 一致且在 3 MiB 内 | 通过：skill 指纹 `17650fda094f`；版本 4.24.0；skill 解压体积 3,137,960 B（余 7,768） |

## 7. 决策记录

- 2026-12-22：用户要求「先出文档」，并明确决策 3：**只要 L2 有子地点就给区块**（不再限定必须有 L3 根地标）。
- 2026-12-22 grill 第 1 轮（4 问）：
  1. 旧书兼容 → **彻底下线像素场**（用户选择；未迁移旧书/demo 不再画 L2 区块面，重跑 `map_organic.py --all` 补齐）。放弃：保留像素场兜底、下线并批量迁移。
  2. 同父 L2 互斥 → **分格 + 收边 + 审计**（推荐项）。放弃：先划 Voronoi 地盘再有机化、重叠强制收缩。
  3. L2 点数与 id → **180 点 + `r_<地名后缀>`**（推荐项）。放弃：360 点、120 点 + `r_auto_`。
  4. 迁移范围 → **只迁蛊真人**（推荐项）。放弃：蛊真人 + demo、只改代码不迁书。
- 2026-12-22 实现偏离（已记入方案）：
  - 非 L1 子区域（含 L3 青茅山）一并按无海湾/无岛链/180 点处理（不只 L2）。
  - L2 区块 `layer` 不作为地图层：层下拉与 `audit` 层根 warning 只认 L1 或标了 `map_layer` 的层根。
  - `contain_poly` 缩进取整改为逐步回退（`t *= 0.995`），修复嵌套 L2 顶点因四舍五入落到父区块外（36 个点）。
  - 重排种子用 3（seed 7 有 3 条「覆盖同父其他分支」warning、seed 2/11 各 1 条；seed 3 为 0 几何 warning）。
  - `regionRadius` 与审计截断 warning 在 A 中未动，留给配套方案 B 下线。
