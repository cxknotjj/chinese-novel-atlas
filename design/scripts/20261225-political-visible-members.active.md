# 势力面取点对齐主图可见成员，消除隐藏节点撑出的畸形轮廓

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-25 |
| 所属模块 | scripts |
| 需求来源 | 用户 2026-12-25 截图反馈「为什么势力区块这么奇怪」，并指出「绿波洞，论剑堂这些都没有被渲染出来啊」 |

## 1. 原始诉求

> 为什么势力区块这么奇怪 → 问题是绿波洞，论剑堂这些都没有被渲染出来啊。

用户看到黄枫谷势力面（示意 2D 主图上的淡绿半透明虚线块）是一个带「细腰 + 上方鼓包」的怪形状。追问后确认根因：把轮廓撑出上方鼓包的绿波洞、论剑堂、藏书室等地点，在主图上根本没有渲染（它们属于嵌套 L3 / L4，按「主图双尺度」收进局部图抽屉），却仍然参与了势力面几何取点。用户要求势力面不再被这些不可见节点撑出奇怪形状。

本方案与 `20261223-political-tight-outline.active.md` 的关系：后者实现了「并入下属区块面 + 成员子树节点核心 + 外部非下属排斥」的单环凹轮廓；本方案在其基础上修正**成员取点口径**，使其与主图实际渲染的可见成员一致。属于新的行为变化，另起一份方案，不改写旧方案。

## 2. 目标与边界

**目标**

- 势力面成员取点对齐主图可见成员：主图不渲染的嵌套 L3 / L4 节点不再作为成员核心撑出势力面轮廓。
- 黄枫谷势力面收成围绕主图可见成员（太岳山脉 L3 根、黄枫谷坊市显式配楼）的紧凑形状，上方鼓包与细腰消失；`label_at` 落在可见主体上。
- 其余势力面同步去掉隐藏节点撑形；九国盟等有 L2 成员区块整块并入的不受影响（区块面照常并入）。
- 保持单环 180 点、不写 `parts`/`holes`、前端渲染零改动、外部非下属 L1/L2 硬排斥、承载区块约束、确定性可复现。

**非目标**

- 不改「主图双尺度」渲染口径（不把隐藏的嵌套 L3/L4 提到主图显示）；用户已就「为什么主图只显示黄枫谷坊市」接受双尺度解释。
- 不改节点坐标重排（`faction_layout_order` 仍按全 `pr.places` 子树归属，局部图坐标分区不受影响）。
- 不引入势力面 `parts`/`holes`，不改前端 `template/` 绘制与命中；但 4.32.0 的前端局部鼓包取点须同步过滤主图隐藏成员（见第 4 节第 4 条与第 7 节偏离记录）。
- 不在代码与测试中写任何小说专有名词（测试用甲洲/甲国/甲盟等虚构代号）。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| 黄枫谷势力面出现「上方鼓包 + 细腰」 | 当前 `output/凡人修仙传/spatial.json`：黄枫谷 `polygon` bbox `(17.6, 51.2)–(28.6, 68.1)`；简化环在 y≈57–59 收出细腰，上方 y≈51–57 鼓包 | 形状由上下两簇成员点强行单环连通造成 |
| 上方鼓包里全是主图不可见节点 | 成员子树 13 点，主图可见仅 2（太岳山脉 L3 根、黄枫谷坊市显式 `stamps.attach`）；其余 11 点 `mainHidden=true`。上簇仅 3 点（y≈53.9–54.6）：绿波洞、论剑堂、藏书室，全为 L4 隐藏节点 | 撑出鼓包的正是用户指出「没被渲染」的点 |
| 势力面取点不看可见性 | `scripts/novel_atlas/map/political.py::political_targets` 遍历 `layout["nodes"]`，凡 `place in member_subtree_ids(pr.places)` 全收进 `member_pts`；`regen.py::_layout_political` 直接调用它 | 取点口径与主图渲染口径脱节，是根因 |
| 后端已有等价可见性判定 | `scripts/novel_atlas/map/derived.py::resolve_nodes`（第 635–667 行）已按 `stampPolicy`/`maxPerRegion`/显式 `stamps.attach`/`attrs.mainStamp`/`landmark` 算出 `main_hidden` 与 `main_stamp`；前端 `template/50-map-model.js` 第 1108–1150、1236–1262、1341–1346 行同口径 | 判定逻辑可复用，无需在势力面里另造第三套 |
| 前端与后端隐藏判定存在 level 边界差异 | 前端 `n.mainHidden = !legacyMain && n.level >= 3 && !n.landmark && n.mainStamp !== 'explicit'`（第 1346 行）；后端 `n["main_hidden"] = (not legacy and n["level"] == 3 and not n["landmark"] and n["main_stamp"] != "explicit")`（第 666 行）。L4 前端隐藏、后端不隐藏 | 复用判定时须以「主图实际可见」= 前端 `!mainHidden` 为准，需把后端 `== 3` 对齐到 `>= 3` |
| 可见性与自动配楼配额无关 | 前端 `atlasStampPlan` 只给 `landmark` 节点分 `auto` 配额（`if (!n.landmark) return`），而 `mainHidden` 条件是 `!landmark && mainStamp !== 'explicit'`；`landmark` 为真时必不隐藏，为假时 `mainStamp` 只能是 `explicit` 或 `null` | 可见性只依赖 `stampPolicy`、显式 `stamps.attach`、`isL3Root`、`attrs.mainStamp`，与 `maxPerRegion` 无关，判定可收口成一个纯函数 |
| 四势力隐藏节点占比 | 七玄门 8/10、黄枫谷 11/13、九国盟 8/17、天道盟 24/29 隐藏（按前端口径） | 黄枫谷、天道盟受影响最大；九国盟因有虞国/北凉国整块区块兜底，视觉影响小 |
| `label_at` 被拽到细腰 | 当前黄枫谷 `label_at=[21.08, 57.85]`，离边界仅 1.09，位于细腰；可见主体在 y≈62.5–65.3 | 成员锚点取全子树均值，导致标签不在可见主体上 |

事实与推断：以上数字均在现有代码与 `output/凡人修仙传/spatial.json` 上实测核实。`derived.resolve_nodes` 的 `main_hidden` 字段当前无下游消费方（仅赋值、未被读取）。待验证的假设：只取可见成员后，是否仍能满足「所有成员区块内部采样点在环内」「简单非自交单环」等既有断言——靠复现测试与真实书回归验证。

## 4. 方案

改动落在后端 `derived.py`、`political.py`、`regen.py` 与测试/文档，前端零改动。核心是让势力面成员取点复用后端已有的主图可见性判定，不再另造口径。

1. **可见性判定收口为单一真相（`derived.py`）**
   - 把 `resolve_nodes` 里 `main_hidden` 的 `n["level"] == 3` 改为 `n["level"] >= 3`，与前端 `50-map-model.js:1346` 严格对齐（L4 非 forced、非显式配楼的节点在主图同样隐藏）。`main_hidden` 无下游消费，属纯修正，不扩大影响面。
   - 判定依赖 `stampPolicy`、`atlas.stamps[].attach`（显式）、`isL3Root`、`attrs.mainStamp`、`landmark`，与 `maxPerRegion` 自动配额无关，因此 `resolve_nodes` 现有计算已完整、无需引入坐标约束结果（可见性与坐标无关）。
2. **`political_targets` 增加可见成员过滤（`political.py`）**
   - 新增可选关键字参数 `visible_ids=None`（地点 id 集合）。
   - `member_pts`：仅收 `pid in sub_ids and (visible_ids is None or pid in visible_ids)` 的节点中心；不传 `visible_ids` 时保持旧行为，兼容纯几何单测。
   - `hard_pts`（外部非下属非祖先 L1/L2 节点）与 `soft_pts`（非下属非祖先 L3/L4，排除已硬排斥外部 L1/L2 子树）**不变**——隐藏节点仍参与软避让与硬排斥（用户决策 2）。
3. **`_layout_political` 传入可见集合（`regen.py`）**
   - 复用本文件已有的 `resolve_nodes({"places": places, "map_layout": layout}, asset_types=asset_types)[0]`，得 `visible_ids = {n["id"] for n in plan if not n["main_hidden"]}`，传给 `political_targets`。
   - 承载区块 `contain_poly` 的 `member_node_pids` 同样改用可见成员节点，与取点口径一致。
   - `label_avoid_pts` 仍传全部地图节点中心（隐藏点仍参与标签避让，且避免标签压住将来局部图里的点）。
   - 无可见成员且无成员区块面时，`if not member_pts and not member_polys: continue` 已跳过，保留 `audit` 缺省几何 warning（用户决策 3，不改 `audit`）。
4. **前端局部鼓包取点同步过滤隐藏成员（`template/50-map-model.js`，实现偏离原方案，见第 7 节）**
   - 4.32.0 新增的 `politicalTargetPoints(memberIds, nodes, regions)` 会把全部成员节点当鼓包目标；若不过滤，后端收窄后的固定底形在前端渲染时会被隐藏节点重新鼓包撑开。
   - 改为成员节点仅在 `!n.mainHidden` 时计入鼓包取点；成员区块面顶点（L2，恒可见）不变。`mapRefreshPoliticalRegions` 的 `affected` 判定可保留（拖隐藏成员重算结果与底形一致，无副作用）。
5. **不动的部分**：`political_region_polys`（成员区块面均为 L2，恒可见，无需过滤）、`generate_political_shape`、`faction_layout_order`、节点重排、前端绘制/命中与 `politicalLabelAnchor`、契约字段定义。
6. **契约、数据与文档**：更新 `contracts.py` 与 `schema-spatial.md`（含契约速查块）、`map.md`、`web-contract.md`、`docs/功能文档.md`、`docs/ARCHITECTURE.md`、`CHANGELOG.md` 与 `VERSION`；重生成凡人与 demo，浏览器截图逐势力验收。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| 可见性口径 | 严格对齐主图可见（前端 `!mainHidden`），随 `stampPolicy` 变化；后端 `derived.main_hidden` 由 `==3` 对齐到 `>=3` 作单一真相 | 用户明确要求「看不见的点不该撑形状」；后端已有同口径判定，收口改动最小 | 固定结构性可见（不随 `stampPolicy` 变）——`stampPolicy=all` 下会漏包新显示的 L3/L4 |
| 隐藏节点在几何中的角色 | 仅不作为成员核心；仍参与软避让、硬排斥与标签避让 | 用户决策 2；轮廓更干净且不贴近其他地点，风险最低 | 完全不进入几何——走廊可能贴近日后局部图里的点 |
| 无可见成员兜底 | 不生成势力面，保留 `audit` 缺省几何 warning | 用户决策 3；与现有「无成员点跳过」一致，不凭空画块、不误包不可见点 | 退回全子树兜底（重现畸形）；挂最近可见祖先（语义模糊） |
| 判定实现位置 | 复用 `derived.resolve_nodes` 的 `main_hidden`，`political_targets` 加 `visible_ids` 参数 | 单一真相、纯函数可测、`regen`/`derived` 无循环依赖 | 在 `political.py` 另写一套可见性判定（违反单一真相） |

## 5. 影响范围、风险与回滚

- 影响：`scripts/novel_atlas/map/{derived,political,regen}.py`、`template/50-map-model.js`（局部鼓包取点过滤隐藏成员）与同步产物 `skills/novel-atlas/template/viewer.js`、`tests/test_map_political.py` 与 `tests/test_map_political_follow.py`、`contracts.py`、`skills/novel-atlas/references/{map,schema-spatial,web-contract}.md`、`docs/{功能文档,ARCHITECTURE}.md`、`CHANGELOG.md`、`VERSION`、`output/凡人修仙传`（书根 `spatial.json`、`atlas/spatial.json`、manifest、`index.html`）与 `demo/`。
- 保持不变：节点重排、L1/L2 有机底形、外部 L1/L2 硬排斥与承载区块约束、势力面单环 180 点契约、局部图分区、`audit` 缺省几何规则、前端绘制/命中与 `politicalLabelAnchor`。
- 主要风险：
  - `derived.main_hidden` 由 `==3` 改 `>=3` 影响其他消费 → 已核实无下游消费方，且前端本就 `>=3`，属对齐修正；单测覆盖 L4 隐藏判定。
  - `resolve_nodes` 的坐标约束影响 `visible_ids` → 可见性只依赖 `places`/`attrs`/`atlas`，与坐标无关；单测断言同 `atlas` 下不同坐标 `visible_ids` 一致。
  - 只取可见成员后出现自相交或成员区块代表点漏包 → 复现测试断言简单多边形、成员区块采样点在环内、外部 L1/L2 不在环内。
  - `stampPolicy: all` 旧策略回归 → 用旧策略单测验证全部成员可见时势力面仍包全子树。
- 回滚：代码与文档回退对应 commit；凡人 `spatial.json` 与 `atlas/spatial.json` 重跑前备份到 `.tmp/`，失败可直接恢复备份再重建。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 单元 / 契约（先红后绿） | `python -m unittest tests.test_map_political tests.test_map_regen tests.test_map_organic tests.test_atlas_map tests.test_validate tests.test_contract_docs tests.test_map_two_scale tests.test_map_block_metrics tests.test_map_political_follow -q` | 隐藏嵌套 L3/L4 不进 `member_pts`、软避让/硬排斥仍含全部非成员点；可见成员与成员区块面都在环内；`derived.main_hidden` 对 L4 与前端一致；`stampPolicy=all` 仍全包；单环无自交/重复点、`label_at` 在内；前端隐藏成员不触发鼓包 | 通过（先红：`political_targets` 无 `visible_ids`、`derived.main_hidden` L4 为 False、隐藏成员独撑势力面仍生成、前端 `politicalTargetPoints` 把隐藏成员鼓包；实现后 209 个相关测试 + 前端 10 个跟随测试全绿） |
| 真实书回归 | 恢复凡人 4.31.0 布局后以 `_layout_political` 仅重算势力面 → `atlas_map.py apply-layout` → `audit` / `validate` → `build.py` 重建书页与 demo；蛊真人内存实跑 | 节点与 L2 区块相对原数据零变化；6 个势力面可见成员全包、外部 L1/L2 0 包入；`audit` 回到基线 7 warning 0 error；蛊真人零势力面副作用 | 通过。`nodes equal: True`、`regions equal: True`，仅 `political_regions` 变化：七玄门 `[38.9,55.1,49.6,70.0]`、黄枫谷 `[18.9,59.8,27.1,68.0]`（原 `[17.6,51.2,28.6,68.1]` 上方鼓包与细腰消失，label `[23.0,61.31]` 落在可见主体）、九国盟/天道盟不变、魔道六宗/正道盟 120→180 点；可见成员覆盖 2/2、2/2、9/9、5/5、1/1、1/1，外部 L1/L2 包入 0；`audit` 7 warning 0 error（基线 6 条既有提示 + 荒岛/奇渊岛 0.6% 既有重叠），`validate` 0 error 30 既有 warning |
| 真实渲染截图 | `node .tmp/shot_political.mjs demo/index.html .tmp/polv7-<势力> <势力>` 逐势力悬停截图并肉眼核对 | 黄枫谷不再出现上方鼓包与细腰；其余势力轮廓正常；标签不压边界与标记；无 JS 异常 | 通过。黄枫谷收成围绕黄枫谷坊市/太岳山脉的紧凑小块；七玄门收窄；九国盟仍包住北凉国与虞国；4 次截图 `exceptions: []`、`consoleErrors: []` |
| 全量与发布门禁 | `python -m unittest discover -s tests -q`（本地非 CI）；`release_check.py`；`sync_skills.py --check`、`sync_version.py --check`；`output/fictional` `validate.py` / `build.py`；`pack_skill.py` 打包解压后以新装 skill 对样例书副本跑 `audit` 与 `map_organic.py --all` | 全绿、版本与 skill 同步、新装 skill 可用 | 通过。本地全量 1000 tests OK（0 跳过）；`release_check.py` OK（4.35.0）；两份 `--check` OK（指纹 `afc9d0711151`）；`output/fictional` 通过；打包解压 3.09 MiB 后新装 skill 对样例副本 `audit` 0 错误、`map_organic.py --all` 成功重建页面 |

## 7. 决策记录

- 2026-12-25：用户指出「绿波洞，论剑堂这些都没有被渲染出来啊」，确认根因是势力面取点（`political_targets`）未按主图可见性过滤，隐藏的嵌套 L3/L4 撑出畸形轮廓。进入 grill。
- 2026-12-25 grill 第一轮（3 问）用户均按推荐拍板：
  1. 可见性口径 → **严格对齐主图可见**（前端 `!mainHidden`，随 `stampPolicy` 变化，复用 `derived` 判定并把 L4 边界对齐到 `>=3`）；放弃「固定结构性可见」（`stampPolicy=all` 下会漏包新显示的 L3/L4）。
  2. 隐藏节点角色 → **仍参与软避让、硬排斥与标签避让**，仅不作为成员核心；放弃「完全不进入几何」（走廊可能贴近日后局部图里的点）。
  3. 无可见成员兜底 → **不生成势力面并保留 `audit` 缺省几何 warning**；放弃「退回全子树兜底」（重现畸形）与「挂最近可见祖先」（语义模糊）。
- 2026-12-25：grill 结束，第 4、5、6 节定稿，进入先写复现测试再编码阶段（本轮仅落 WIP 方案，未改代码）。
- 2026-12-26（实现偏离）：4.32.0 已新增前端「固定底形 + 局部鼓包」势力面跟随（`politicalTargetPoints` 取全部成员节点）。仅改后端时前端渲染会把收窄底形重新鼓包到隐藏成员处；故同步改 `template/50-map-model.js` 的 `politicalTargetPoints` 只取 `!n.mainHidden` 的成员节点，并补前端跟随测试。仅涉及鼓包取点，不改前端绘制/命中/标签锚点口径。
- 2026-12-26（实现偏离）：按原计划跑 `map_organic.py --seed 6 --all` 后发现 4.31.0 起 `--all` 对已重生成数据不幂等（输入 L2 区块参与 `resolve_nodes` 节点约束，复跑会移动 134 个节点并产生「溪国/九国盟」L2 区块 81.5% 重叠新 warning），与本次无关且属无谓漂移；改为从当前数据恢复布局、仅调用 `_layout_political` 重算势力面并经 `atlas_map.py apply-layout` 写回，节点与区块逐点不变、`audit` 回到基线 7 warning。魔道六宗/正道盟两条手写 120 点势力面也按同一规则重算为 180 点。
