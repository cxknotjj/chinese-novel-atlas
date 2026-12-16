# 地图编排：拖动 L1/L2 区块 + 坐标所见即所得（feature #1 / bug #16）

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-16 |
| 所属模块 | template |
| 需求来源 | 用户：「对于 feature 第一条，我想让用户不仅能够拖动地点，还想让他能够拖动区块，像 l1，l2 这些，但是我该怎么实现呢？表现得行为又是怎么样」 |

## 1. 原始诉求

> 用户原话：对于 feature 第一条，我想让用户不仅能够拖动地点，还想让他能够拖动区块，像 l1，l2 这些，但是我该怎么实现呢？表现得行为又是怎么样

背景：feature(plan).md #1 要求示意 2D 地图支持父子联动拖动与保存位置；bug.md #16 决定「搬动后的坐标要对作者可见、可导出（所见即所得）」，与 feature #1 一起做。现在希望在「拖动地点节点」之外，也能直接拖动 L1/L2 区块（region 面）来编排整块布局。

## 2. 目标与边界

**目标**

- 编排模式下可以选中并拖动地点节点，也可以选中并拖动 L1/L2 区块面；拖动区块时其影响范围有明确、可预览的行为。
- 拖动节点/区块时父子联动：子树内节点、手写区域面与标签按同一 Δx/Δy 刚性平移，保持相对布局。
- 坐标所见即所得：作者看到并导出的坐标就是渲染后的最终坐标（含碰撞避让、L4 收拢、clamp）。
- 明确手写区域（`regions[].polygon`）与派生区域（`r_auto_*`）的持久化语义，以及保存/导出的落点。

**非目标**

- 不做区域顶点编辑/缩放/旋转，只做平移。
- 不做框选、多选、撤销历史与协作。
- 不改变示意 2D 的视觉风格与既有渲染规则。
- 不执行 #78（viewer.css 清理）。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| 编辑模式只命中节点 | 改前 `template/70-map-ui.js:26-56` `mapPickNode` 只遍历 `mapModel.nodes`；`onpointerdown` 只在 `mapEditMode && n` 时设置 `mapDragNode` | 区块面不可选中、不可拖 |
| 编辑模式拖动只改节点 | 改前 `70-map-ui.js:645-665` 拖动只更新 `mapDragNode.x/y` 与 `MAP_LAYOUT.nodes` 中同 place 的 x/y；子节点不跟随 | 需升级为子树平移 |
| 区域有手写/派生两类 | `50-map-model.js` 手写区域来自 `MAP_LAYOUT.regions`；派生区域 `r_auto_*` 由地标/子区域算出，不持久化 | 派生区域不能直接改 polygon，只能移动其成员节点 |
| 渲染器二次搬动坐标 | 改前 `50-map-model.js:919-969` 80+80 轮碰撞松弛、clamp 与 L4 2.2 半径收拢作用在 `nodes` 副本上 | 导出 `D.map_layout` 原始坐标与画面不一致（#16） |
| 区域名称锚点 | `68-map-scene.js:85-122` 区域标签：L1 用 `label_at` 固定锚点，其余取面视觉中心 | 拖区块时需同步平移 `label_at`（若存在）与 polygon |
| 保存只有下载 | 改前 `70-map-ui.js:382-407` 导出 JSON；`scripts/atlas_map.py` 有 `info/audit/seed/levels/build`，无 import/apply | 需要新增 `apply-layout` 写回落点 |

事实与推断：读码确认；行为决策见「关键决策」。

## 4. 方案

- **编辑模式工作坐标 = 渲染最终坐标**：`50-map-model.js` 新增 `bakeResolvedLayout()`，在进入编辑模式、拖动结束、导出前把 `mapModel.nodes` 的最终 `x/y` 写回 `MAP_LAYOUT.nodes`；节点检查器显示最终 `(x, y)`，导出 JSON 使用写回后的最终坐标。渲染器的碰撞避让、L4 收拢与 clamp 规则不变。
- **区块命中**：`50-map-model.js` 新增 `map2dRegionAtWorld(wx, wy)`，按 `atlas2dPolyContains` 命中 `mapModel.regions` 的面，按层级深者优先（L2 优先 L1）、同层取面积更小者；`70-map-ui.js` 的 `mapPickRegion(px, py)` 负责屏幕坐标转世界坐标。
- **子树刚性平移**：`50-map-model.js` 新增 `map2dBlockBounds` / `map2dTranslateLayout` / `map2dTranslateModel`：
  - 以 `mapSubtree(rootId)` 取子树地点；平移 `layout.nodes` 中 `place`/`layer` 属于子树的节点、`layout.regions` 中 `layer` 属于子树或自身 id 匹配的手写区域（polygon + label_at）、两端都在子树内的 `routes[].curve`、挂靠子树的 `political_regions`（polygon + label_at）。
  - 拖动区块用 `region.layer` 作为子树根；派生区块（`r_auto_*`）不写 `map_layout.regions`，成员节点移动后由渲染器重算 polygon；`layer: null` 的手写区块只平移自身 polygon/label_at。
  - 拖动时按拖动起点算绝对 Δ，并用起点包围盒钳在 0–100 画布内；先更新原始 `MAP_LAYOUT` 再同步当前 `mapModel` 做实时预览；松手后 `computeMapModel()` 重算、`bakeResolvedLayout()` 固化最终坐标。
- **交互与高亮**：编排模式下点击优先命中节点/stamp；未命中节点时命中区块面（含区域名位置）。悬停区块光标变 `move` 并显示虚线轮廓 + tooltip（区块名 · 层级 · 派生/手写 · 拖动移动整块）；选中区块用实线高亮，检查器显示名称、层级、派生/手写、影响节点数与提示；选中节点时检查器显示最终坐标。普通视图不显示这些高亮。
- **保存**：`scripts/atlas_map.py` 新增 `apply-layout --book <书目录> --in <导出的 map-layout.json>` 子命令：读取导出 payload 的 `map_layout`，合并进 `AtlasStore` 数据后跑 `audit_data`，有 error 直接失败不写文件；通过后 `write_atlas` 原子写 `atlas/spatial.json`，再原子写源 `spatial.json`（保留已有 `meta`/`places`/`spatial_relations`，源文件不存在时新建最小骨架）。
- **文档**：`skills/novel-atlas/references/map.md` 更新编排器交互与 `apply-layout` 用法；`schema-spatial.md` 注明 `apply-layout` 写回；`cli-contract.md` 由 `build_parser()` 重新生成（新增子命令）。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| 区块拖动的影响范围 | 移动整个子树 | 用户拍板；区块连同手写 polygon/label_at、子树节点、手写子区块、势力面与路线控制点按同一 Δx/Δy 刚性平移，保持相对布局 | 只移动区块图形 / 只移动区块下节点 |
| 派生区域怎么拖 | 拖动 = 平移其下节点/子区域，不写派生 polygon | 用户拍板；导出只需写节点坐标，下次渲染结果一致 | 首次拖动冻结为手写 polygon / 派生区域不可拖 |
| 保存落点与 WYSIWYG | 导出最终坐标 + `atlas_map.py apply-layout` 写回 | 用户拍板；页面只下载 JSON，落盘由 CLI 校验并原子写回源与 atlas | 只导出最终坐标 JSON / 保持导出原始坐标 |
| 选择与拖动交互 | 节点优先 + 空白/区域名选区块 | 用户拍板；不新增模式切换按钮，选中区块高亮并显示检查器信息 | 「节点/区块」模式切换 / 只允许拖区域名标签 |

## 5. 影响范围、风险与回滚

- 影响：`template/50-map-model.js`、`template/68-map-scene.js`、`template/70-map-ui.js`、`template/viewer.html`、`scripts/atlas_map.py`、`skills/novel-atlas/references/map.md`、`skills/novel-atlas/references/schema-spatial.md`、`skills/novel-atlas/references/cli-contract.md`、skill 副本与测试。
- 保持不变：示意 2D 普通视图视觉与既有渲染规则、CLI 既有子命令、`map_layout` 既有字段形状。
- 主要风险：拖动派生区块后重算轮廓跳变；L4 收拢/手写 L1 裁剪造成拖出边界；编辑模式与普通渲染坐标差异 → 通过「工作坐标=最终坐标」、纯函数测试与真实页面截图验收控制。
- 回滚：模板与 CLI 改动可分别回退；新增 `apply-layout` 子命令不影响既有命令。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 模型纯函数 | `python -m unittest tests.test_map_block_drag -v` | L2 优先命中、区块子树平移、派生区块不写 polygon、bounds/bake 行为 | 通过：4 项全过 |
| 相关回归 | `python -m unittest tests.test_map_block_drag tests.test_map_two_scale tests.test_map_region_label tests.test_map_interaction tests.test_atlas_map tests.test_contract_docs tests.test_build_inline tests.test_parser_reflection -q` | 107 项通过 | 通过 |
| CLI 回写 | `tests.test_atlas_map.ApplyLayoutCliTest` | apply-layout 校验并写回 atlas + 源 spatial；非法布局不改文件 | 通过：2 项全过 |
| 真实页面 | `build.py --book output/fictional --out build-check --skip-validate` + headless Chrome 截图 `?view=map` | 页面正常渲染、无报错 | 通过（截图已验收） |
| 全量回归 | `python -m unittest discover -s tests -q` | 全部通过 | 通过：717 项全过 |
| 发布检查 | `release_check.py`、`sync_version.py --check`、`sync_skills.py --check` | 通过 | 通过（4.14.0，指纹 `83320dbd85f5`） |

## 7. 决策记录

- 2026-12-16：用户选「移动整个子树」：拖动 L1/L2 区块时手写 polygon/label_at、子树节点、手写子区块、势力面与路线控制点刚性平移。
- 2026-12-16：用户选「拖它=平移其下节点/子区域」：派生 `r_auto_*` 区块不写 polygon，移动成员节点后由渲染器重算。
- 2026-12-16：用户选「导出最终坐标 + apply-layout 写回」：编辑工作坐标使用渲染最终坐标，新增 `atlas_map.py apply-layout` 校验后原子写回 `spatial.json` 与 `atlas/spatial.json`。
- 2026-12-16：用户选「节点优先 + 空白/区域名选区块」：不新增模式切换按钮；区块选中/悬停高亮边界并在检查器显示层级、派生/手写与影响节点数。
