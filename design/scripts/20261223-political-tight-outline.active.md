# 势力面改为并入下属区块面与成员核心的非成员排斥单环凹轮廓，并按势力聚拢重排节点

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-23 |
| 所属模块 | scripts |
| 需求来源 | 用户 2026-12-23「能不能把势力的区块改成尽量贴近下属地点的边界划分」；2026-12-25 截图反馈「当前地图的势力区块应该仅包裹下属的地点才对……现在是势力区块不仅包括了下属地点，还包裹了其他的地区」，并拍板 3 项口径（见第 7 节） |

## 1. 原始诉求

> 当前地图的势力区块应该仅包裹下属的地点才对。现在是势力区块不仅包括了下属地点，还包裹了其他的地区。你觉得的应该怎么做

2026-12-25 用户进一步拍板：

1. 取点口径用 **`places` + 行政子树节点中心**（不含 stamp 外框四角）。
2. 轮廓选 **A：非成员排斥的凹形单环 `polygon`**；成员离得远时允许细窄走廊或自然断开（断开的次要小块并入最近主块或省略），**不改前端渲染结构**。
3. **顺手重排节点**，让势力归属地聚得更拢。

2026-12-25 用户在查看纯节点轮廓实现截图后追加反馈（本轮最高优先级口径修订）：

> 你这样划分势力，没将地点区块加进去啊。

本方案替代 2026-12-23 旧稿中的两项暂定结论（只取 `places` 列出节点、贴凸包外扩 1.0）；文件名与创建日期按 `design/TEMPLATE.md` 约定保持不变。

## 2. 目标与边界

**目标**

- 势力面几何输入 = **下属地点区块面 + 无区块成员节点核**：把 `pr.places` 行政子树内地点自身对应的 `regions` 区块多边形（`own.id` 或 `layer` 属于该子树的区块，如虞国区块、北凉国区块、溪国区块）**整块并入**势力面；同时取 `places` 行政子树的节点中心作局部核心盘（无自己区块的成员如丰原国/九国盟叶子、七玄门在镜州内的 L3/L4 成员点由此补足包住）。不含 stamp 素材外框四角；成员行政祖先的区块（如镜州区块、越国区块）**不整块并入**，只作承载边界 `contain_poly`。
- 势力面边界为非成员排斥的单环凹多边形：不再用「凸包顶点半径按角度插值」的空扇区径向包络去横跨成员间空隙；非成员硬目标不落入势力面内。
- 输出契约不变：仍写 `political_regions[].polygon`（单外环 `[x,y]` 数组、画布 `0–W / 0–H` 内）与 `label_at`；不写 `parts` / `holes`；前端继续走 `drawAtlasPolitical` 的半透明填充 + 虚线描边 + Chaikin 平滑。
- `label_at` 不再取全局点集质心，改为落在势力面内部且位于成员主体上的锚点，避免飘在非成员地区中央。
- 节点重排：`_layout_nodes` / `_layout_tree` 让同一势力覆盖的节点（含无子 L2 叶子与 L2 子树分支）在同一 L1 内聚到相邻片区落位，不再把同一势力的叶子节点与非成员叶子混进同一公共 `leaves` 池随机混排；无 `political_regions` 的书节点落位结果不变。
- 确定性：同输入、同 `seed` 输出可复现；失败路径不破坏旧产物（`map_organic.py` 先算完 → `audit`/`validate` 全过 → 原子写回）。
- 凡人修仙传按新规则重生成（`map_organic.py --all`），重建 demo，并用浏览器真实渲染截图验收；蛊真人等无 `political_regions` 的书回归无势力面副作用。

**非目标**

- 不改前端 `drawAtlasPolitical` / `50-map-model.js` 的势力面绘制与命中结构，不为势力面引入 `parts` / `holes`。
- 不改 `political_regions[].places` 的语义字段定义（`places` 仍是势力控制/覆盖的地点清单，`places.parent` 仍是行政归属唯一来源）；不改成员名单数据本身（是否补列其他国家不属于本次几何修复）。
- 不改 L1/L2 有机底形 `generate_organic_shape` 的默认行为（`envelope` 径向插值仅供 L1/L2 区块继续使用；势力面不再走该包络）。
- 不支持势力面 `islands` / `bays` 字段，不改势力面点击/悬停/档案 chip 交互，不改编辑器拖拽与导出格式。
- 不在代码与测试里写死任何小说专有名词（测试统一用甲洲/甲国/甲盟等虚构代号）。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| 九国盟势力面远超成员点范围 | 凡人 `output/凡人修仙传/spatial.json`：九国盟 `places=[九国盟,虞国,丰原国,北凉国]`；4 个列出节点 y 范围 36.5–53.2（跨度 16.7），子树节点 y 范围 29.8–53.2（跨度 23.4），但当前 `polygon` bbox 为 `x 7.3–84.5, y 11.2–73.9`（高 62.7） | 径向半径插值在空扇区外鼓（上下各多伸约 20 单位），叠加 `pad=2.4`、`amp≤6.8` 与后代 stamp 外框，把轮廓吹大 |
| 势力面包进大量非成员与整块 L2 地区 | 当前九国盟多边形内包含 57 个非 `places` 列出节点（44 个非子树节点）；与 11 个 L2 区块多边形相交，其中元武国 180/180 顶点在内，岚州 168/180 顶点在内，虞国 163/180、北凉国 145/180 | 用户截图看到的“包裹了其他地区”属实，主因是轮廓算法外鼓而非成员名单错误 |
| `label_at` 飘在非成员区 | 九国盟 `label_at=[43.7,39.5]`（子树点集质心），落在非成员元武国 `(48.0,36.5)`、金马城 `(44.1,38.6)` 一带 | 质心不等于成员主体位置，需改为多边形内部且贴近成员主体的锚点 |
| 丰原国与天罗国仅距 1.8 | 丰原国 `(72.0,51.7)`（L2，`kids=0`）离非成员天罗国 `(71.9,53.5)` 距离 1.80；九国盟节点 `(73.9,53.2)`（L2，`kids=0`）离天罗国 2.02 | `regen.py::_layout_tree` 把无子小 L2 归入 `leaves` 混合随机摆放，与势力归属无关；节点层面同势力叶子与非成员叶子混杂 |
| 纯贴凸包仍包入成员间非成员 | 按旧 WIP 口径（只取 4 个列出节点 + `ray_poly_radius` 沿凸包 + `pad=1.0`）实测：L2 非列出节点 0 个落入，但仍有 5 个非子树节点（星尘阁、地下秘店、清泉茶馆、无名小山、辛如音旧居竹楼）落在凸包内，且质心仍落在中间空档 | 凸包几何无法凹进去绕开成员间隙里的非成员，必须改用非成员排斥的凹轮廓 |
| 前端只支持单外环 | `template/60-map-surface.js::drawAtlasPolitical` 只对 `t.polygon` 做一条 `beginPath/closePath` 填充描边；`50-map-model.js` 势力模型只透传 `polygon`、`label_at` | 离散小块若不能连通，必须在生成端合并成单外环或取舍，不能靠 `parts` 输出 |
| 其他书影响面 | 蛊真人 `political_regions` 为 0（513 节点、40 区块）；`output/遮天` 无书根 `spatial.json` | 节点聚拢规则只在存在 `political_regions` 时激活，可保证无势力面书零变化 |
| 成员的上级 L2 本身不在 `places` 里，且节点落在成员凸包中央 | 行政链实测：`彩霞山(L3)→镜州(L2)→越国(L2)→天南(L1)`，`太岳山脉(L3)→建州(L2)→越国(L2)→天南(L1)`；七玄门 10 个成员节点凸包内含非子树 L2 节点 `镜州(26.8,62.8)`，黄枫谷 13 个成员节点凸包含 `建州(46.3,82.6)`；`_layout_tree`（`regen.py:338-344`）总把分支根 L2 节点放在分支格中心 | 若把这类行政父级 L2 也硬排斥，势力面中心会被自己的上级 L2 节点挖空；九国盟凸包内的外部 L2 是 `元武国(48.0,36.5)`（非祖先），天道盟凸包内无非子树 L2 |
| 势力 org 之间的关系边很稀疏 | `relations.json` 共 780 条，org-org 仅 31 条（conflict 15 / service 6 / alliance 6 / social 4）；与 4 个势力面 org（七玄门/黄枫谷/九国盟/天道盟）直接相关的只有 `落云宗→service→天道盟`、`慕兰族→conflict→九国盟`；4 个势力面 org 两两之间 0 条 alliance/conflict 边 | 「按势力同盟/敌对关系排 L2 大区块」缺少直接的势力间关系边，需先明确 L2→势力归属映射与无关系边时的次序 |
| 各 L2 分支不被两个势力共享 | 按成员子树归属统计：七玄门成员全在镜州分支（10 节点），黄枫谷全在建州分支（13 节点），九国盟在虞国(9)/北凉国(6)/丰原国(1)/九国盟(1) 四个分支，天道盟在溪国(28)/闵州(1) 两个分支；没有任何一个 L2 分支同时属于两个势力的子树 | L2 分支到势力的映射在现有数据上可无歧义（一 L2 分支至多归一个势力） |

事实与推断：以上均已在仓库代码与本机数据上核实；节点重排后 L1/L2 区块多边形、地形、路线曲线、自由 stamp 会随 `--all` 一并重算（`map_organic.py --all` 既有行为），需重点验证 `audit` 的节点落区/重叠门禁与 `validate`。

## 4. 方案

新增后端纯几何模块 `scripts/novel_atlas/map/political.py`（`sync_skills.py` 会自动同步为 `skills/novel-atlas/scripts/na_map_political.py`），前端模板代码不改。`organic.py` 中仅服务上一版势力面的公开 helper `subtree_nodes` 删除（全仓只有 `_layout_political` 调用，L1/L2 内部继续用自己的 `_subtree_nodes`），`generate_organic_shape` 保留原签名与默认行为供 L1/L2 区块使用。

1. **成员区块面 + 节点核与排斥目标划分（`political.py` 纯函数）**
   - `member_subtree_ids(place_ids, by_id)` 与 `anc_ids`（祖先 id 集）同前：祖先 L1/L2 属宿主承载区，不硬排斥也不整块并入。
   - 新增 `political_region_polys(pr, regions, places, by_id)` → `(member_polys, hard_polys)`：
     - `member_polys`：`own.id`（`_region_place` 解析）或 `r.layer` 落在 `member_subtree_ids` 内的区块 `polygon`（有合法 `parts` 时含各部分 `polygon`）——这些下属地点的区块面**整块并入**势力面。
     - `hard_polys`：`own.id` 与 `r.layer` 都既不在 `member_subtree_ids` 也不在 `anc_ids`、且对应地点 `place_level` 为 1 或 2 的外部非下属区块面——作为走廊避让与底形扣除对象（成员区块面本身豁免）。
   - `member_pts`（子树有坐标节点的中心点）保留：给每个成员节点一个小核心盘保底（使没有自己区块的成员也被包住），并用于计算硬排斥盘的安全半径。无 `member_pts` 且 `member_polys` 为空时 `_layout_political` 跳过（`audit` 缺省几何规则不变）。
   - `hard_pts`（外部非下属非祖先 L1/L2 节点中心）与 `soft_pts`（其余软避 L3/L4，排除已硬排斥外部 L1/L2 子树节点）规则不变。
2. **区块并集 + 非成员排斥单环凹轮廓生成器（`generate_political_shape`）**
   - 签名扩展 `member_regions=()`、`hard_regions=()`（均为多边形列表），默认空时行为与纯节点核版一致。
   - 网格包围盒取 `member_pts` 与 `member_regions` 顶点的联合外扩包围盒（夹取到画布内）；`_scanline_inside_mask` 从 0 起算按扫描线对填充内部（修复早期版本误初始化为全 1 导致掩码失效的隐患，并补承载区块裁剪回归测试）。栅格初始前景 `fg` 与 `block_base` = 所有成员节点核心盘 ∪ **全部 `member_regions` 区块扫描线内掩码外扩 1 格**（外扩 1 格作重采样余量，防止简化削掉区块边缘）。成员区块精确格与成员核心格共同构成 `must_keep` 保护集（用于「全包不丢块」连通校验与开湾保护）。
   - 硬排斥与外部区块避让：`clear_h` 同时记录到外部硬节点的间隙与到外部 `hard_regions` 区块格的多源 BFS 邻带距离（区块内部 `hard_block=1`，走廊 Dijkstra 以 `block_mask=hard_block` 优先绕开，无路径才回退），使走廊绕开外部国家/州区块面；底形成形后显式清掉 `hard_poly_mask` 中不属于 `must_keep` 的格子，保证外部区块不被包进势力面（`must_keep` 成员区块格本身不被外部排斥盘扣除）。
   - **下属全包 + 窄走廊连通**：最小代价 Dijkstra 把含成员核心或成员区块的各连通分量接成一个 4-连通整体。
   - **内孔开湾保护升级**：开窄道入湾时 `protect` 用整个 `must_keep`（成员核心 ∪ 成员区块格），**绝不切穿任何成员区块内部**；验收条件升级为「全部 `must_keep` 格同属一个 4-连通前景分量」，防止开湾把某个成员区块切成孤岛丢掉。
   - **边界提取、简化与候选环校验**：单外环追踪 + Douglas-Peucker 简化 + 按弧长均匀重采样为固定 180 个顶点（保留 2 位小数，不越界 `0–W / 0–H`；前端 `drawAtlasPolitical` 自带 Chaikin 平滑，生成端不重复平滑）。候选简化容差按 `(0.32, 0.16, 0.0)` 顺序尝试，取第一个满足「简单非自交、顶点互不重复、所有 `member_pts` 在环内、所有 `hard_pts` 在环外、每个成员区块的内缩代表点集也在环内」的环。
   - `label_at` 在最终 180 点环内部网格采样，最大化 `min(到最终环边界的欧氏距离, 到最近避让节点距离 - 1.6)`（平手靠近成员锚点），保证 `point_in_poly(label_at, polygon)` 为真；新增可选参数 `label_avoid_pts` 由 `_layout_political` 传入**全部地图节点中心**（包含宿主祖先节点如镜州/建州，避免标签压在这些同样画在面内的祖先标记上，而不把祖先节点变成走廊软排斥目标）。
3. **全图 L2 按势力超簇重排节点（`regen.py`）**
   - `regenerate_map_layout` 增加关键字可选参数 `relations=None`；`map_organic.py` 调用时把 `atlas_data.get("relations")` 传入（`regenerate_map_layout` 仍只在内存构造新 layout，不改入参）。CLI 参数不变。
   - 在 `_layout_nodes` 按 L1 分组时，用 `political_regions` 计算本 L1 内每个节点归属的势力 `org/pr.id`：节点 `place` 属于某 `pr` 的 `member_subtree_ids` 即归该势力（若重复归属，按 `political_regions` 列表先出现者为准）。
   - 在 `_layout_tree` 的 L1 层（或任何含势力成员归属的子层，统一由 `_layout_tree` 顶部按 `place_id` 所属 L1 的势力映射触发）：
     - 将属于同一势力的分支节点（含无子 L2 叶子——即使 `len(ns) < 3 and area == 0` 也从公共 `leaves` 抽出）归入一个**势力超簇项** `("f", faction_key)`；超簇在 L1 的 treemap 中占据**一整块连续矩形 `cells[("f", faction_key)]`**，在该矩形内部再对超簇内的各 L2/子树分支做二级 treemap（每个分支仍调原 `_layout_tree` 保持父子就近、`_far_enough` 避让与 `avoid` 安全区共享，L2 子树仍各自成格供 L2 区块生成包含）。
     - 不属于任何势力的普通 `clusters` 与公共 `leaves` 仍按原规则组成非势力项，排在势力超簇项之后共同参与该 L1 的 treemap，因此无归属 L2 的位置也会随超簇落位而重排。
     - **超簇之间次序**：按 `relations` 里 `alliance` / `service` 正权重、`conflict` 负权重构建势力间关系分数（关系端点属于势力 `org` 直接计分；同时把 `pr.places` 地点本身对应的同名/关联实体关系作弱信号可选——为免歧义只计实体 `s`/`t` 命中势力 `org` 或 `pr` 明确 `id` 的边，缺边记 0）。从 `political_regions` 声明的第一个势力出发做贪心最近邻链：每次选与已选集合「最小 alliance/service 分数之和最大（或 conflict 最少）」的下一势力，平手按声明顺序；无关系边时稳定退化为声明顺序。
     - 有势力超簇参与该层 treemap 时，`_treemap` 走 `preserve_order=True` 分支（不重洗乱序、不按随机数翻转左右组，只按给定顺序贪心分成重量均衡的两半递归切分），保证相邻声明/关系相近的超簇在格子上相邻；**无 `political_regions` 或本层无势力成员时，完全调用原 `_layout_tree` / `_treemap` 代码路径与参数，节点落位逐点不变**。
4. **契约、审计与文档**
   - `contracts.py` 的 `political_regions[].polygon / label_at` 行更新为：`places` 及其行政子树有节点（或子树内有区块面）时缺省 warning、由 `map_organic.py --all` 生成（并入 `places` 子树内地点自身的 `regions` 区块面，并取 `places` 及行政子树节点中心补足无区块成员，不含 stamp 外框；生成外部非下属 L1/L2 排斥的单环 180 点凹轮廓，约束在承载区块内，`label_at` 取多边形内部代表点），否则 error；已写时 ≥3 个 `[x,y]`。
   - `schema-spatial.md`（字段表说明 + 势力面叠加层段落，并用 `novel_atlas.map.contracts.render_markdown()` 重生成契约速查块）、`map.md`（§2 清单、§2.6 势力面）、`web-contract.md`、`docs/功能文档.md`、`docs/ARCHITECTURE.md`（`map_organic.py` 行说明）同步。
   - `audit.py` 保持现有字段/缺省几何校验；不在本次新增硬错误码（单环内部已保证必包成员与硬排斥点，测试直接断言行为）。
5. **数据与回归**
   - 先备份凡人 `spatial.json` 与 `atlas/spatial.json` 到 `.tmp/`。
   - 跑 `python scripts/map_organic.py --book output/凡人修仙传 --seed 6 --all`（内部先算完 → `audit_data` + `validate` 全过 → 原子写回两份 spatial 与 manifest → 调 `build.py`）。
   - 用 `python scripts/build.py --book output/凡人修仙传 --out demo --delivery link --bg-image demo/assets/bg-afcaf3f9c9c1.jpg` 重建 demo（与当前 `demo/index.html` 的 link 模式及 `bg-afcaf3f9c9c1.jpg` 对齐）。
   - 蛊真人用 `regenerate_map_layout` 内存实跑验证无 `political_regions` 时输出 `political_regions` 仍为 0、不触发势力超簇与势力面分支；`political_regions=[]` 与无键 baseline 节点/区块完全一致由单测覆盖。另按新用户视角打包并解压 skill 到临时目录，在样例书副本上跑安装后 skill 的 `audit` 与 `map_organic.py --all` 端到端验证。
   - 用 Chrome headless CDP 打开页面切到地图天南层，逐势力悬停截图（改前基线截图先存 `.tmp/`），检查九国盟不再包元武国/东裕国/越国/岚州等外部地区、势力标签在自身色块内部、控制台 0 报错。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| 几何基础范围 | **2026-12-25 用户最新反馈修订**：`places` 子树内地点自身的**区块面（`regions` 多边形）整块并入** + 无区块成员子树的节点中心核（不含 stamp 外框）；祖先区块只作承载容器不整块并入 | 用户明确指出纯节点轮廓「没将地点区块加进去」；区块面并入后势力覆盖成员地块而不只是绕点细带 | 仅用节点中心画细走廊轮廓（本轮被用户否掉）；祖先区块也整块并入（会圈进同州非成员） |
| 轮廓形态 | **已定（用户）**：非成员排斥的凹形单环 `polygon`（180 点） | 能绕开成员间隙非成员；前端渲染结构零改动 | 贴凸包；`parts` / `holes`；L1/L2 式径向插值包络 |
| 硬排斥层级范围 | **已定（用户）**：硬排非下属外部 L1/L2，软避 L3/L4 | 对应「不包其他国家和地区」，避免 L3/L4 密布戳碎轮廓 | 全部非子树节点硬排；只硬排非下属 L2 节点 |
| 祖先 L1/L2 与州区块关系 | **已定（用户）**：行政祖先 L1/L2 不硬排斥，势力被承载州区块包裹 | 势力在州内，州区块包势力是正常关系；避免镜州/建州在成员中心挖洞 | 非子树 L2 一律硬排并挪走镜州节点 |
| 单环冲突优先级 | **已定（用户）**：下属全包优先，窄走廊连通 | 所有子树成员节点必须在 `polygon` 内；路径最小代价避开硬目标，实在无通道才穿过 | 不碰硬目标优先而漏掉成员小块 |
| 孔洞处理 | 内孔开窄通道连到外部成凹湾（保证单外环不填实内孔硬点） | 单 `polygon` 无 `holes` 字段，不处理内孔会被 `fill()` 填实误包硬点 | 忽略内孔直接画外环（会把内孔硬点包进来） |
| `label_at` | 最终环内部 `min(d_edge, d_node - 1.6)` 最大点（避让集取全量节点中心，含祖先节点；平局近成员锚点） | 保证标签在自身色块深处且不压祖先/成员标记、不飘到非成员地盘 | 全局点集质心（实测落到元武国）；只用成员/硬/软取点作避让（漏掉祖先标记） |
| 节点重排范围 | **已定（用户）**：全图 L2 按势力关系重排——按 `pr.places` 子树归属组成势力超簇整体参与 L1 treemap，超簇间按 `relations` 的 alliance/service/conflict 权重贪心排序、缺边按声明顺序，无归属 L2 排剩余格 | 同势力 L2 分支与无子 L2 叶子都进同一块连续片区；无 `political_regions` 的书/L1 走原路径 0 变化 | 只手动微调凡人坐标；只用文本 `attrs` 混入超簇造成口径差 |

## 5. 影响范围、风险与回滚

- 影响：`scripts/novel_atlas/map/{organic,regen,audit,contracts}.py`、`skills/novel-atlas/references/{map,schema-spatial,web-contract}.md`、`docs/{功能文档,ARCHITECTURE}.md`、`tests/test_map_regen.py`（及按规则需同步的契约测试）、`output/凡人修仙传`（书根 `spatial.json`、`atlas/spatial.json`、manifest、`index.html`）与 `demo/`。
- 保持不变：前端模板 JS/CSS、L1/L2 `generate_organic_shape` 默认底形输出、势力面 `org/places/layer/color/opacity` 语义、`places.parent` 归属关系。
- 主要风险：
  - 节点重排改变 L2 子树落位 → `apply_organic_layout` 重新生成 L2 底形后可能触发节点不在区块内或同层重叠 → `--all` 自带 `audit_data` + `validate` 门禁，失败不写回；先跑复现测试与临时目录试跑。
  - 像素场掩码提取单环时出现自相交、重复点、锯齿或 Chaikin 平滑后甩出边界/包住非成员 → 单测断言简单多边形（非自交）、无连续重复点、`point_in_poly` 成员覆盖与硬目标排除，并在真实截图肉眼验收。
  - 无 `political_regions` 的书回归漂移 → 通用分支显式短路，用蛊真人临时副本对比变更。
- 回滚：代码与文档回退对应 commit；凡人 `spatial.json` 与 `atlas/spatial.json` 在重跑前备份到 `.tmp/`，失败或效果不达标可直接恢复备份再重建。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 单元 / 契约（先红后绿） | `python -m unittest tests.test_map_political tests.test_map_regen tests.test_map_organic tests.test_atlas_map tests.test_validate tests.test_contract_docs -q`；新增 `PoliticalRegionBlockMergeTest`（3 例）与 `test_generate_respects_contain_poly_boundary` 等 | 成员区块整块并入且内部采样点全包；外部区块与外部 L1/L2 节点在环外；承载区块 `contain_poly` 真正裁剪轮廓；单环无自交/重复点、180 点、`label_at` 在内；同种子可复现；势力超簇聚拢；无势力面输入与 baseline 逐点一致 | 通过（137 tests OK；先红确认 `ImportError: political_region_polys`，实现后修复 `_scanline_inside_mask` 全 1 初始化 bug 转绿） |
| 真实书回归 | `python scripts/map_organic.py --book output/凡人修仙传 --seed 6 --all`；`python scripts/atlas_map.py audit --book output/凡人修仙传`；`python scripts/validate.py --book output/凡人修仙传`；`build.py` 以 link 模式 + `bg-afcaf3f9c9c1.jpg` 重建 demo；蛊真人 `regenerate_map_layout` 内存实跑 | 写回前 `audit`/`validate` 门禁通过；下属区块面并入、外部 L1/L2 不包入；蛊真人不生成势力面 | 通过。凡人 `变更 0 区块`（仅势力面等重算），势力子树节点全包（七玄门 10/10、黄枫谷 13/13、九国盟 17/17、天道盟 29/29），外部非下属 L1/L2 节点包入 0，虞国/北凉国/溪国区块内部代表点全包；`audit` 0 错误 6 警告（4 条既有归属线索提示——含九国盟不再误盖越国后如实显现的「越国→鬼灵门」——加 2 条既有显式 stamp 提示），`validate` 通过（0 错误，30 条既有字段/剧透警告）；蛊真人 `political_regions=0`、513 节点、40 区块正常生成 |
| 真实渲染截图 | `node .tmp/shot_political.mjs demo/index.html .tmp/polv6-<势力> <势力>` 对九国盟/七玄门/黄枫谷/天道盟逐一悬停并截图查看（与改前基线 `.tmp/pol-before-hover.png` 对比） | 下属区块面整块并入，非成员地区不被包入；标签不压边界线与标记；无 JS 异常 | 通过。九国盟轮廓整体包住北凉国与虞国两块区块面，不再包元武国、东裕国、慕兰草原、越国、岚州；天道盟包住溪国区块面；七玄门、黄枫谷围绕成员簇紧凑内缩；4 个势力 `label_at` 均落在内部空白区不压节点/编号标记/边界线，悬停 tooltip 正常，4 次运行 `exceptions: []`、`consoleErrors: []` |
| 全量与发布门禁 | `CI=true GITHUB_ACTIONS=true python -m unittest discover -s tests -q`；CI 模式 `release_check.py`；`sync_skills.py --check`、`sync_version.py --check`；`output/fictional` `validate.py` / `build.py --out build-check`；`pack_skill.py` 打包解压到临时目录后以新装 skill 对样例书副本跑 `audit` 与 `map_organic.py --all` | 全量测试与发布检查通过；skill 同步、版本一致；新装 skill 可用 | 通过。CI 模式全量 959 tests OK（skipped=2）；CI 模式 `release_check.py` OK（4.30.0）；两份 `--check` 均 OK；`output/fictional` `validate.py`（0 错误）与 `build.py` 通过；打包 zip（1.90 MB / 解压 3.06 MiB）解压后新装 skill 对样例副本 `audit` 0 错误、`map_organic.py --all` 成功重建页面。注：本地非 CI 模式 3 个 3 MiB 体积检查在 HEAD 已超限（commit `45521f2` 已在 CI 豁免），与本次改动无关 |

## 7. 决策记录

- 2026-12-23（历史）：用户提出势力区块尽量贴近下属地点边界划分；旧 WIP 暂记「贴凸包紧轮廓、只取 `places` 列出节点」，用户当时要求「先只写文档」，未实施。
- 2026-12-25：用户带截图反馈势力区块仍包入大量其他地区，要求「仅包裹下属的地点」。本轮读码与实测确认主因是径向包络空扇区外鼓 + stamp 外框取点 + 无子 L2 叶子混排（证据见第 3 节）；确认旧 WIP 的贴凸包方案无法排除成员间隙内的 5 个非子树节点。
- 2026-12-25 用户拍板 3 项（覆盖旧 WIP 对应暂定结论）：
  1. 取点范围 → **`places` + 行政子树节点中心**（不含 stamp 外框四角）；放弃旧 WIP 的「仅 `places` 直接列出节点」与线上「含 stamp 四角」。
  2. 轮廓方案 → **方案 A：非成员排斥的凹形单环 `polygon`**（不改前端渲染结构；离散时允许细窄走廊或次要小块并入/省略）；放弃贴凸包与 `parts/holes` 扩展。
  3. 节点坐标 → **顺手重排节点**，让势力归属地聚得更拢；放弃只改轮廓不动节点。
- 2026-12-25 grill 第一轮（3 问）用户答复：
  1. 硬排斥范围 → **硬排 L1/L2，软避 L3/L4**（非下属 L1/L2 地区绝不包入；非下属 L3/L4 尽量绕开，实在避不开允许落在面内）。
  2. 单环冲突优先级 → **下属全包优先，窄走廊连通**（先以避开硬目标的窄走廊连通各含成员连通块；实在无安全通道时宁可穿少量软目标也不漏成员，保证所有子树成员节点都在 `polygon` 内）。
  3. 重排范围 → 用户未选推荐项，选了 **「全图 L2 按势力关系重排」**（按势力归属/关系重排所有 L1 下各 L2 分支大区块顺序，含无归属 L2 大范围换位）。
- 2026-12-25 针对第 3 项选「全图 L2 按势力关系重排」与第 1 项「硬排 L1/L2」交叉核查数据后，发现两个新事实冲突（行政父级 L2 `镜州`/`建州` 落在成员凸包中央；势力 org 间关系边极稀疏、L2 归属需明确定义），追加一轮 2 问澄清。
- 2026-12-25 grill 第二轮（2 问）用户答复：
  1. 成员行政祖先 L2（镜州/建州）是否硬排斥 → 用户拍板：「**既然是祖先，那就说明势力在这个州内，势力本身也该被州这个区块包裹**」。落地口径：祖先 L1/L2（不在成员子树但在成员 parent 祖先链上的 L1/L2）不属外部硬排斥目标、不挖洞；势力面在成员同属一个 L2 承载区块时以该 L2 `regions[].polygon` 为 `contain_poly` 约束（跨 L2 时用公共祖先 L1 区块 `polygon`），保证势力面被承载区块包裹。
  2. 「全图 L2 按势力关系重排」的归属口径 → **按 `pr.places` 子树归属组成势力超簇**（推荐项）；超簇间按 `relations` 的 `alliance`/`service` 正权重、`conflict` 负权重排序，缺边退化为 `political_regions` 声明顺序；无归属 L2 排剩余格；无 `political_regions` 的 L1/书完全走原分支、节点 0 变化。
- 2026-12-25：grill 结束，第 4、5、6 节补全定稿，进入先写复现测试再编码阶段。
- 2026-12-25（实现中期反馈，尚未提交）：用户查看改后截图指出「**你这样划分势力，没将地点区块加进去啊。**」——纯节点中心 + 窄走廊画出来是绕点的细带，没有把虞国区块、北凉国区块这类带颜色的 `regions` 区块面并进去。修订方案：新增 `political_region_polys` 与 `generate_political_shape(member_regions=..., hard_regions=...)`，把成员子树内地点自身的 `regions` 区块多边形**整块并入并列入 `must_keep` 保护**（开湾不切穿、校验其内部采样点在环内）；外部非下属非祖先的 L1/L2 区块面 `hard_regions` 加入走廊/开湾避让；无区块成员仍由子树节点核补足；祖先区块（镜州、越国等）不整块并入只作 `contain_poly`。WIP 继续保持 WIP，重新先写失败测试 → 实现 → 重生成与截图验收，全部通过后再转 ACTIVE。

- 2026-12-25（收尾）：区块并入版实现完成；TDD 中揪出并修复 `_scanline_inside_mask` 初始化为全 1 的潜伏 bug（此前 `contain_poly` 未真正约束栅格）；`label_at` 改用最终 180 点环欧氏边界距离并引入 `label_avoid_pts` 覆盖祖先节点标记。测试、真实书回归、真实渲染截图、全量门禁与新装 skill 验证全部通过，方案转 ACTIVE；旧方案 `20261223-political-organic-regions` 转 SUPERSEDED。
