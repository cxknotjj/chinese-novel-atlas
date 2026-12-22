# 地图区块与势力面可点击展示地点详情

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-22 |
| 所属模块 | template |
| 需求来源 | 用户：「再写一个文档，内容是让区块和势力也可以被点击展示地点详情。」 |

## 1. 原始诉求

> 再写一个文档，内容是让区块和势力也可以被点击展示地点详情。

目前 2D 地图非编辑模式下只有地点节点（含素材框/几何符号）可点击打开地点详情；点击区块多边形没有反应，点击势力面打开的是势力实体档案（`renderLite(org)`）。希望区块和势力面也能被点击并展示地点详情。

## 2. 目标与边界

**目标**

- 非编辑模式下点击**区块**（L1/L2/子区域）→ 展示该区块对应地点的地点详情（复用现有地点详情界面）。
- 非编辑模式下点击**势力面** → 也能展示地点详情（具体展示哪个地点待 Q2 拍板）。
- 命中优先级、悬停反馈、拖拽/平移不误触、移动端 tap、编辑模式行为保持合理。
- 不改变编辑模式（编排）里点击区块选中/拖拽的语义。

**非目标**

- 不改区块/势力的生成、几何、数据契约。
- 不改地点详情面板的内容结构（除非 Q2 选「势力档案补覆盖地点入口」需要加 chip 列表）。
- 不改局部图（抽屉里的局部图分区）逻辑。
- 不改其他视图（图谱、百科、地点志）的点击行为。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| 非编辑模式只认节点与势力面 | `70-map-ui.js` `onpointerdown`：`mapPressNode = mapPickNode(px,py)`；`onpointerup`：`mapPressNode` 为空时调 `mapPoliticalAt` → `renderLite(org)`；区块面无分支 | 区块点击无响应；势力面点击打开的是实体档案 |
| 区块面已有命中函数 | `50-map-model.js::map2dRegionAtWorld(wx,wy)`：返回包含点的最深 level、同级最小面积区块（`mapPickRegion` 包装它） | 可直接复用，无需新几何逻辑 |
| 区块→地点映射已有 | `50-map-model.js::map2dRegionPlace(r)`：`name == layer 地点名` 用 layer 地点，否则在 layer 子树按 name 找（如 `r_qingmaoshan` → L3 青茅山） | 区块点击可直接得到地点 id |
| 势力面已有命中与数据 | `70-map-ui.js::mapPoliticalAt(px,py)` 逆序遍历 `mapModel.political` 命中覆盖层；`political_regions[]` 有 `org`（实体）、`layer`/`layers`（地理层 L1/L2 地点 id）、`places`（覆盖地点 id 列表） | 势力面点击可拿到势力及其关联地点 |
| 详情打开入口现成 | `activateMapNode(id)` → `openMapNode(id)`（2D 抽屉：容器 L3 开局部图，其余 `mapDetailShowInfo` 地点详情；抽屉不可用返回 false 时回落 `openMapPlace` 右侧面板）；`renderMapPlace` 对无节点地点（如 L1 区域地点）也能渲染 | 区块/势力地点详情可复用该入口 |
| 现有测试未覆盖点击 | `tests/` 只有势力面数据/审计/投影测试，没有地图点击区块/势力的交互测试 | 需要新增契约/交互测试 |
| 当前书数据 | 蛊真人 `political_regions` 为 0 条；凡人修仙传（demo）4 条（七玄门、黄枫谷、九国盟、天道盟，`layer=p_tiannan`、各带 `places`） | 势力面点击主要在 demo/有势力面的书可验证 |

事实与推断：以上均已读码确认；区块/势力点击后展示哪个地点、展示容器与悬停反馈待 grill 拍板。

## 4. 方案

1. **命中顺序（非编辑模式、2D）**：`节点/素材框`（`mapPickNode`）→ `势力面`（`mapPoliticalAt`）→ `区块面`（`mapPickRegion` / `map2dRegionAtWorld`，取最深 level、同级最小面积）；`mapMoved` 为真（拖拽/平移）不触发；编辑模式保持现有区块选中/拖拽语义不变。
2. **区块点击**：`map2dRegionPlace(region)` 取地点 id（L1→大区地点、L2→辖区地点、子区域→层内子地点如青茅山）→ 调统一的 `openMapDetail(placeId)`：2D 地图下走抽屉 `mapDetailShowInfo(placeId, true)` 展示地点详情（**即使该地点是 L3 容器也不开局部图**）；抽屉不可用（未启用/无抽屉）时回落 `openMapPlace(placeId)` 右侧面板。L1 地点没有 node 也能渲染（`renderMapPlace` 已兼容）。
3. **势力面点击**：保留 `renderLite(org)` 打开势力档案；在 `tpl-panel-lite` 增加可选的「覆盖地点」chip 区，仅地图势力面点击时传入 `pol.places`（过滤为当前进度可见 `placeById.has`），点 chip 调 `openMapDetail(placeId)` 展示地点详情（抽屉打开前关闭右侧面板，避免叠放）。`renderLite` 其他调用方（图谱/百科）不传 places，界面不变。
4. **悬停反馈**：非编辑模式下 `pointermove` 也计算 `mapHoverRegion` 与 `mapHoverPolitical`（仅在未命中节点/连线时）；光标：节点/连线/势力面/区块均为 `pointer`（编辑模式区块仍为 `move`）；`drawMap2d` 对悬停的区块加一圈轻量描边（主题朱砂/墨线，不改变底色），对悬停的势力面略提亮（提高不透明度或描边）；移动端 tap 走同一 `pointerup` 逻辑；拖拽/平移不触发。
5. **测试与验收**：`tests/test_map_interaction.py` 补源码契约断言（非编辑模式 pointerup 命中顺序含区块/势力、`map2dRegionPlace` 接入、`openMapDetail` 强制详情、`renderLite` 覆盖地点入口）；重建 `output/蛊真人/index.html` 与 `demo/index.html`，Chrome 无头实测：蛊真人点南疆（L1）/王庭福地（L2）/青茅山（子区域）打开地点详情，demo 点七玄门势力面开档案并显示覆盖地点 chip、点 chip 开地点详情，拖拽平移不误触，编辑模式拖区块正常，0 控制台报错。
6. **文档与版本**：`skills/novel-atlas/references/map.md` 4.5 网页编排器/发布补点击说明；`VERSION` + `CHANGELOG.md`（实施时按最新版本升）；`sync_version` / `sync_skills`（3 MiB 门禁）。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| 区块点击展示哪个地点 + 命中优先级 | **已定（用户）**：区块自身地点（`map2dRegionPlace`）；命中顺序 节点/stamp > 势力面 > 区块面 | 与区块语义一致，任意区块都有确定地点；复用现有命中函数 | 区块内最深 L3 地标；有下辖先开局部图 |
| 势力面点击展示什么 | **已定（用户）**：保留势力档案 + 档案内「覆盖地点」chip 入口，点 chip 展示地点详情 | 不破坏现有势力档案入口，又能从势力进入地点详情 | 覆盖地点列表抽屉；展示 layer 地理地点；穿透到下方区块 |
| 地点详情的展示容器 | **已定（用户）**：2D 抽屉地点详情（`mapDetailShowInfo`），L3 容器区块（如青茅山）也展示地点详情而非局部图；抽屉不可用回落右侧面板 | 与现有地点详情一致；区块点击语义统一为「看详情」而非「下钻」 | 与点节点完全一致（L3 容器开局部图）；统一右侧面板 |
| 悬停反馈 | **已定（用户）**：pointer 光标 + 轻量高亮（区块描边/势力面提亮） | 可点击区域有明确反馈，和节点一致 | 只改光标；不做 hover |

## 5. 影响范围、风险与回滚

- 影响：`template/70-map-ui.js`（点击/悬停处理）、`template/68-map-scene.js` 或 `65-map-overlays.js`（如加 hover 高亮绘制）、可能 `template/72-map-detail.js`（打开详情辅助）、`template/50-map-model.js`（如加命中辅助）、测试、`skills/novel-atlas/` 副本与文档、`demo/index.html`、`output/蛊真人/index.html`（重建）。
- 保持不变：编辑模式拖拽/选中；节点点击优先级与局部图入口；区块/势力几何与数据契约；其他视图交互。
- 主要风险：势力面盖在区块上导致区块点不到（命中顺序/势力面语义需拍板）；L3 容器区块（如青茅山）用 `openMapNode` 会打开局部图而非地点详情（Q3 需明确）；hover 高亮新增绘制可能影响截图基线；skill 3 MiB 门禁。
- 回滚：回退本次提交；改动集中在点击/悬停分支，不涉及数据迁移。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 单元 / 契约 | `python -m unittest tests.test_map_interaction tests.test_map_two_scale tests.test_map_canvas -q` | 命中顺序、区块/势力点击映射、拖拽不误触、编辑模式不变 | 通过：66 tests OK（`test_map_interaction` 新增 `test_region_and_political_click_contract`） |
| 真实页验收 | 重建 `output/蛊真人/index.html` 与 `demo/index.html`；Chrome 无头点击区块（南疆/大雪山福地/青茅山）与 demo 势力面（七玄门） | 打开对应地点详情；控制台 0 报错 | 通过：南疆（L1）→ 抽屉地点详情「南疆」；大雪山福地（L2）→ 抽屉地点详情，面包屑「北原 › 大雪山福地」；青茅山（子区域）→ 抽屉地点详情「青茅山」，未开局部图；拖拽平移不误触（抽屉保持隐藏）；hover 区块 cursor=pointer、截图见虚线描边 + tooltip「区块 北原 · L1 · 点击查看地点详情」；demo 点七玄门 → 势力档案标题「七玄门」+ 5 个覆盖地点 chip（彩霞山/神手谷/落日峰/七玄殿/青牛镇）→ 点彩霞山 chip → 抽屉地点详情（天南 › 越国 › 镜州 › 彩霞山）；两页 0 控制台报错 |
| 全量测试 | `python -m unittest discover -s tests -q` | 全绿 | 通过：913 tests OK |
| 同步 / 检查 | `sync_skills.py --check`、`sync_version.py --check`、`pack_skill` 体积 | 一致且在 3 MiB 内 | 通过：skill 指纹 `2f94142fc096`；版本 4.26.0；skill 解压体积 3,139,181 B（余 6,547） |

## 7. 决策记录

- 2026-12-22：用户提出需求「让区块和势力也可以被点击展示地点详情」，先出方案文档。
- 2026-12-22 grill 第 1 轮（4 问，均按推荐项拍板）：
  1. 区块点击 → **区块自身地点**（`map2dRegionPlace`），命中顺序 节点/stamp > 势力面 > 区块面；放弃区块内最深 L3 地标、有下辖先开局部图。
  2. 势力面点击 → **势力档案 + 覆盖地点 chip 入口**，点 chip 展示地点详情；放弃覆盖地点列表抽屉、展示 layer 地理地点、穿透到下方区块。
  3. 展示容器 → **2D 抽屉地点详情**（L3 容器区块也展示地点详情而非局部图），抽屉不可用回落右侧面板；放弃与点节点完全一致、统一右侧面板。
  4. 悬停反馈 → **pointer + 轻量高亮**；放弃只改光标、不做 hover。
- 2026-12-22 实现补充：
  - 非编辑 hover 增加 tooltip（区块「点击查看地点详情」/ 势力「点击打开势力档案」）；区块沿用编辑态虚线描边（朱砂、alpha 0.55），势力面叠加同色半透明提亮 + 1.6px 描边。
  - `renderLite` 第二参数 `opts.places` 复用 `tpl-map-child-chip`（`.geo-chip` 样式），仅地图势力面点击传入；`tests/test_entity_card_navigation.py` 的 `renderLite(r)` 定位改为 `renderLite(r` 以兼容新签名。
