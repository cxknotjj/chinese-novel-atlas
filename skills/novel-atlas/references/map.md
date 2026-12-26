# 小说地图渲染

> 本文件是 `novel-atlas` 的「小说地图渲染」流程，按需读取；公共契约见 `SKILL.md`。
> **地图编排与 skill 目录同构**：`atlas_map.py` 需要的 `atlas-kit/manifest.json`、
> 平铺素材 `atlas-kit/resource_*.webp` 与 `scripts/build.py`，skill 包里都已内置。
> 不再需要另 clone 仓库；素材路径与数量以 `atlas-kit/manifest.json` 为准。

地图是**数据 + 渲染器 + 一套共用底件**，不是一张提前画好的图。不要用像素生成模型“画”地图；要改的是书根 `spatial.json` 里的 `map_layout`（`atlas/spatial.json` 是脚本产物，不手改），再由 `template/viewer.js` 的 atlas 渲染段画出来（仓库把渲染逻辑平铺在 `template/*.js`，安装包内是合并后的单文件）。

## 先定位项目根

项目根必须同时包含：

```text
atlas-kit/manifest.json
atlas-kit/resource_*.webp（平铺素材）
scripts/build.py
template/viewer.js
```

skill 目录本身就是项目根；不需要额外的 `atlas-kit/resource/` 子目录。

脚本从当前目录向上找项目根，找不到就直接报错退出。**在书目录或任意 cwd 执行时，必须带 `--project-root "<SKILL_DIR>"`**：

```bash
python "<SKILL_DIR>/scripts/atlas_map.py" --project-root "<SKILL_DIR>" info
```

也可以先 `cd "<SKILL_DIR>"`，或设环境变量 `NOVEL_ATLAS_ROOT="<SKILL_DIR>"`，之后省略 `--project-root`。下文所有 `atlas_map.py` 命令都假设项目根已经按这三种方式之一指定。

**路径口径**：`--book` 是书目录（相对当前目录解析），`--out` 也是目录（相对当前目录）。`--project-root` 指 skill 自身（找 `atlas-kit` 资产），与书目录是两回事。拿不准就写绝对路径。

## 地图的三层结构

| 层 | 内容 | 谁负责 |
|---|---|---|
| 世界数据 | `map_layout.regions / nodes / terrain / routes / atlas` | 书根 `spatial.json`（唯一编辑源；`atlas/spatial.json` 由脚本写回） |
| 共用底件 | manifest 中 `web: true` 的素材 | atlas-kit 下的平铺素材（清单见 manifest.json） |
| 变量渲染 | 路线、标记、题签、印章、罗盘、海面、标签避让、缩放 LOD | `template/viewer.js` 的 atlas 段 |

清单中的景物素材只作为 `stamps` 摆放，不是整张底图。9 件变量组件全部由 Canvas 画：航线/道路 2 类、题签/印章/罗盘 3 类、地点标记 4 类。**不要把地名、题签、印章、路线文字烘焙进图片。**

## 工作流

### 1. 先读世界数据

读 `atlas/places.json`，已有书根 `spatial.json` 时一并读它的 `spatial_relations`，再决定地图级别：

- `places` 是节点来源；每个 `map_layout.nodes[].place` 必须存在。
- `spatial_relations` 只记录原文有证据的方向/距离；没有原文句子就留空，不能反推经纬度。
- `map_layout` 是示意 2D：允许只按 `places.parent` 的包含关系摆放；原文没写方位时可以随机/自动摆放，不必留空。
- 生成阶段把初始坐标写在画布 `0–W / 0–H` 内（`canvas` 默认 `[100,100]`，可设更宽如 `[240,100]` 容纳更多地点；默认 `canvasMode: "bounded"`，audit/validate 按 0–W / 0–H 严格校验）；编排把节点/区块拖出画布后导出会自动写 `canvasMode: "free"`，页面取景按「画布 ∪ 内容包围盒」适配、派生区域面随内容范围扩展，校验与 `apply-layout` 也不再按画布拦截。非紧凑舞台下 100% 仍是整张画布按舞台横纵比例适配；紧凑舞台（视口宽 ≤800px 或高 ≤560px，手机竖/横屏与窄分屏）下示意 2D 改为 `kx=ky` 严格等比适配（主图全画布 100% 贴框居中、四周留纸纹边，舞台高度按画布宽高比自适应并受视口高度上限约束；单层与 `free` 画布同样 `kx=ky` 等比居中），不再把横向地图硬拉进竖框。 缩放条另提供「全屏」按钮（全端可用）：进入全屏用 `body.map-fs-on` 把 `#map` 固定铺满视口并尽力调用浏览器原生 Fullscreen API 隐藏地址栏（不支持或拒绝时静默保留页面内全屏）；全屏内示意 2D 始终 `kx=ky` 等比，已手动放大时进入与退出保持当前缩放倍率和画面中心世界坐标，100% 全览进入时预留 48px 顶部浮条安全区居中显示全图避免压字；顶部精简浮条提供「退出」、＋/－/复位/百分比、「势力」开关与「图层」浮层（模式与层级切换后保持全屏并收起浮层），隐藏说明/footer/编排工具；点节点打开的局部图/详情抽屉仍在全屏内闭环（第一次 Esc 只关抽屉、再按 Esc 退全屏），手机返回手势或系统退出原生全屏同步退出全屏且不离开页面，切到非地图视图自动退出全屏。
- 随机摆放必须做碰撞避让，不得压住建筑 stamp、题签或其他节点标签；同一地点每次构建应使用稳定种子，避免刷新跳位。
- 坐标仍是叙事示意，不是地理坐标或原文方位证据；题签免责声明写“示意舆图 · 方位与比例非精确”。

### 2. 生成骨架并写 `map_layout`

新书没有 `map_layout`，先让脚本生成完整节点骨架，模型只补语义/美术字段，几何与区块由 `map_organic.py --all` 生成。顺序固定为：**骨架 → 语义字段 → 同步 → 重排**。

1. **骨架（脚本）**：

```bash
python "<SKILL_DIR>/scripts/atlas_map.py" --project-root "<SKILL_DIR>" skeleton --book "<书目录>" --apply
```

- 从 `places` 全量枚举节点（跳过 `virtual` 与有下辖的 L1——一级地区由区块承载；其余 L2/L3/L4 全进），`layer` 取最近 L1 祖先，画布按节点数估算（可用 `--canvas WxH` 覆盖），并写默认 `atlas`（题签、印章、罗盘、免责声明、`titleByLayer`）、`note`、`mode`、`canvasMode`。
- 默认只预览；`--apply` 原子写回书根 `spatial.json`（保留 `spatial_relations`）、`atlas/spatial.json` 与 manifest。
- 已有 `map_layout` 时是重建：保留 `terrain`、`routes`、`political_regions`、`atlas`、`time_slices`、`note`、`detailView` 等语义/美术字段，重建 `nodes`（坐标重置为占位）、清空 `regions`；`--fresh` 才丢弃旧 `map_layout` 全量重建。
- 不要靠删 `nodes` 隐藏地点：L4 与嵌套 L3 主图本就隐藏（收进局部图抽屉，坐标保留给局部图分区）；主图显示由 `stampPolicy`/`rank`/`attrs.mainStamp` 等语义字段控制。

2. **语义与美术字段（模型）**：只写下面这些；几何坐标可以不写，缺省给 warning，`map_organic.py --all` 生成后消失。

   - `spatial_relations`：原文有证据的方向/距离（字段见 [schema-spatial.md](schema-spatial.md)）。
   - `political_regions`：`org`（实体 id）、`name`、`layer`/`layers`（挂已有层，不新增层）、`places`、`color`、`opacity`；`polygon`/`label_at` 可省略（`places` 或其子树有可定位节点时由脚本生成：并入 `places` 行政子树拥有的 `regions` 区块面与成员节点核心，生成排斥外部 L1/L2 区块与节点的单环 180 点凹轮廓；`places` 为空或子树都没有节点时仍需手写）。
   - `terrain`：`ridges`/`rivers`/`lakes` 条目写 `name`、`region`、`width` 等；`points`/`polygon` 可省略。
   - `routes`：`s`/`t`（必须是 `places` id）、`kind`（`portal`/`travel_path`/`road`/`river`）、`id`、`label`；`curve` 可省略。
   - `atlas.stamps`：显式配图写 `attach`，自由景物写 `asset`/`layer`/`w`/`opacity`（`x/y` 可省略）；其余 `atlas` 字段（`sealCh`、`stampPolicy`、`maxPerRegion`、`markers` 等）按需覆盖默认值。
   - `time_slices`、`map_layer` 标记、`detailView`、`places[].attrs.mainStamp` / `extent` 等。
   - 区域形态：手写 `regions` 子区域时只写 `id`/`name`/`shape`/`layer` 壳，`polygon` 可省略；子树内有坐标节点的 L1/L2 区块（含叶子 L2）由 `map_organic.py` / `map_organic.py --all` 自动补壳与底形。需要离岸岛链或海湾的区块，在 `regions[]` 壳上写 `"islands": true` / `"bays": true`（**所有 level 缺省都关闭**，不写就不生成；群岛海域才开，内陆/秘境不写）。
   - 节点按叙事重要性改 `rank` / `label`；场景摆放与 `place_type` 见 §3，字段细则见 [web-contract.md](web-contract.md) 与 [schema-spatial.md](schema-spatial.md)，可用资产 id 以 `atlas-kit/manifest.json` 为准。

3. **同步（脚本）**：

```bash
python "<SKILL_DIR>/scripts/atlas_map.py" --project-root "<SKILL_DIR>" spatial-sync --book "<书目录>"
```

以书根 `spatial.json` 为唯一编辑源，校验后写回 `atlas/spatial.json` 与 manifest（`--build` 顺带重建页面）；校验失败不改任何文件。

4. **重排并生成几何（脚本）**：

```bash
python "<SKILL_DIR>/scripts/map_organic.py" --book "<书目录>" --seed <种子> --all
```

重排全部节点（有 `political_regions` 的层会把同一势力 `pr.places` 子树的 L2 分支与叶子组成势力超簇聚到连续片区，超簇间按 `relations` 关系权重排序，无势力成员的层走原逻辑）、生成 L1/L2 有机区块底形与 `regions` / `political_regions` / `terrain` / 自由 `stamps` 坐标、`routes[].curve`，写回两份 spatial 与 manifest 并重建 `index.html`。之后跑 §4 审计确认没有缺省几何 warning。

只编辑书根 `spatial.json`，不手改 `atlas/spatial.json`；所有写回统一走 `skeleton` / `spatial-sync` / `apply-layout` / `map_organic.py --all`。

### 2.4 主图双尺度：主图看关系，局部图看下辖

示意 2D 默认把信息分到两个尺度上，配置都在 `map_layout.atlas`（字段契约见 [schema-spatial.md](schema-spatial.md) 的「主图双尺度」）：

- **主图只留 L3 根地标**：没有 L3 祖先的 L3 才在主图自动配楼，同一 L2 下最多 `maxPerRegion` 张（默认 2）；L4 院落与嵌套 L3 收进局部图抽屉，主图完全不出现（不配楼、不画符号、不出标签）。没有楼的地点用几何符号表示类型（方=城、三角=宗门、菱=秘境、圆=岛、点=普通地点）。势力面成员取点与主图可见性同口径：隐藏的嵌套 L3/L4 不撑势力面轮廓（仍参与软避让），只绕主图可见的成员与下属区块面画。
- **L2 区块与 L1 同源（含叶子 L2）**：只要 L2 子树内有坐标节点（含自身节点在 `nodes`），`map_organic.py` 就生成固定有机底形并落盘，不要求 L2 下面有子地点（子树内完全无坐标节点的空壳不补壳）；180 点、`r_<地名后缀>`、`layer` 指向该 L2 自身；岛链与海湾缺省关闭，`regions[].islands` / `bays` 可显式开启；尺寸随子树节点与素材外框（半径下限 2.5），不再按地标数半径或像素场派生；regen 预留按 `r = clamp(1.8 + 0.8√n + 0.35√Σfp, 1.8, 8)` 与画布折算倍率估算，安全区锚点取直属 L3 地标（无地标时退到 L2 自身节点）。L2 有了自己的区块后即为「区域入口」：主图画区块面 + 区域名，不再单独画几何小点与重复节点名（节点坐标保留在 `nodes` 供底形/路线/势力面定位，显式 attach 的 stamp 仍画）。不带 `--all` 只生成底形时，若本次新补壳区块盖到同父其他分支的外部节点，会就近局部推开这些外部节点（不动区块归属子树节点、不整图重排）；`--all` 则整图重排并为所有 L2 区块预留分格与安全区。
- **点开有下辖的 L3 根是局部图**：抽屉里用像素场分地盘 + 几何符号 + 名字展示它的直接子地点，不加载任何 stamp；嵌套 L3 还能继续展开。叶子点开是地点详情，共用同一个抽屉。

写 `map_layout` 时的对应建议：

- 想让一个地点在主图有楼：它是 L3 根（必要时调 `level`/`parent`），并且排得进名额；重要的用 `atlas.stamps` 显式 `attach`，显式永远优先。
- 尺寸别按 `w` 直接换算：`attach` 到节点的 stamp 实际宽度是 `w` × 1.4，自动配图再乘 rank 系数（rank1 ×1.1、rank3 ×0.85）和 L4 ×0.62；碰撞避让足迹按 `{w+0.3, w×3.03×H/W+0.9}` 估（100×100 时即 w×3.03+0.9）；`w` 是世界 x 单位，屏幕宽 = 世界宽 × 横向缩放，宽画布下不随 W 膨胀。详见 [schema-spatial.md](schema-spatial.md) 的「主图双尺度」。
- 嵌套 L3、L4 也写 `nodes` 坐标：它们不配楼也不在主图显示（收进局部图抽屉），但**局部图靠这些坐标分区**；没坐标的会进「未定位」列表，一个坐标都没有时只能均匀分区。
- 觉得某块主图还是太密：先看审计 warning——多半是显式 `attach` 了 L4 或嵌套 L3。确实要留在主图就标 `places[].attrs.mainStamp: true`。
- 想让局部图里的某块地盘更大：写 `places[].attrs.extent`（正数），局部图地盘权重会参考它。
- 要回到旧配图策略（L4、嵌套 L3 照样自动配图）：`"stampPolicy": "all"`；区域仍走固定有机底形。

### 2.5 地图成熟度 M0–M4

地图等级表示**证据能力**，不是视觉好坏。先跑：

```bash
python "<SKILL_DIR>/scripts/atlas_map.py" --project-root "<SKILL_DIR>" levels --book "<书目录>"
```

只关心分级、不想指定项目根时，也可以用 `python "<SKILL_DIR>/scripts/map_levels.py" --book "<书目录>"`。

| 等级 | 条件 | 渲染行为 |
|---|---|---|
| **M0** | 没有地点，或只有地点索引、没有坐标/地图级别 | 只给地点列表；不画假地图 |
| **M1** | `places.parent` 拓扑 或 有 `map_layout` 但方向/距离证据 <3 | 拓扑/示意图；节点可按包含关系随机摆放，只表达归属；标注“节点位置为示意/叙事导航”。局部图只能按 level 列表或均匀分区，不承诺方位 |
| **M2** | 某一根层有 ≥3 条 `direction` / `distance` 证据 | 证据方位；不足 3 条自动回退 M1。局部图里子地点有示意坐标就按坐标分区，没坐标的进「未定位」列表 |
| **M3** | ≥2 个显式 `layer`（位面/父地图下钻/星域） | 多层地图；层筛选，不把不同层硬塞进一张平面 |
| **M4** | `map_layout.time_slices` 非空且切片带章号 | 时态地图；读者版按 cutoff 隐藏未来切片 |

规则：

- 没有数据就不升级：不要为了“看起来高级”硬造 z 轴、时间切片或方向证据。
- M2 的约束数按根层统计；同一对地点的重复描述去重后计数。
- 每个层要在选择器里显示 `· M2` 之类等级；全局等级写在页脚/免责条。
- `time_slices` 字段契约见 `schema-spatial.md` 的「time_slices（时态地图）」；`map_layout` 其余字段同在该文件。
- 示意坐标永远不写回 `places`，不显示比例尺/经纬网；罗盘只作装饰，不能解读为真实方位。

### 2.6 势力面（可选）

势力不进 `places.parent`，但可以在地图上叠一层政治面：

```json
"political_regions": [
  {
    "id": "pr_qixuanmen",
    "org": "e_qixuanmen",
    "name": "七玄门",
    "layer": "p_yueguo",
    "places": ["p_caixiashan", "p_shenshougu", "p_luorifeng"],
    "polygon": [[17,48],[27,46],[31,52],[30,60],[23,63],[16,57]],
    "color": "#8A6A4A",
    "opacity": 0.16,
    "label_at": [23,55]
  }
]
```

- `org` 是 `entities` 里的势力；`layer` / `layers` 挂到已有地理层，**不新增层**。
- `polygon` 可选：`places` 或其子树有可定位节点时缺省给 warning，由 `map_organic.py --all` 生成（并入 `places` 行政子树拥有的 `regions` 区块面、加上行政子树中主图可见的成员节点中心核心盘（嵌套 L3/L4 等主图隐藏成员不撑轮廓、仍参与软避让），不含 stamp 外框；硬排外部非下属 L1/L2 区块面与节点、软避非下属 L3/L4，成员的行政祖先 L1/L2 属宿主承载区不整块并入也不硬排；窄走廊连通下属区块与块外成员、内孔开窄道成湾且不切穿成员区块，约束在承载区块内，生成固定 180 点单环凹轮廓并写多边形内部代表点 `label_at`；已写时 ≥3 个 `[x,y]`，bounded 时 0–W / 0–H）；`places` 为空或子树都没有节点时仍需手写 `polygon`，否则报错。前端仍以半透明填充 + 虚线描边展示，不写 `parts`/`holes`。
- 势力面画在地理区域之上、建筑/路线/文字之下；地图工具栏的「势力范围」开关控制显隐，切到某个地理层时只画挂在该层的势力面。
- 点击色块打开势力档案，档案里列出可点的「覆盖地点」chip（点 chip 在抽屉里展示地点详情）；仍然不要把 `e_` 实体 id 写进 `places.parent`。
- 势力名优先取 `label_at`（`map_organic.py --all` 写入多边形内部离边最远的代表点）；未写 `label_at` 时默认取多边形中心，中心压住区域名/地点名时代码只沿同一条中轴线上下找最近空位（横向仍居中）；位置在模型构建时一次算定，缩放不跳位。
- `org.attrs.领地` 可以写一段可读文本（如「彩霞山、神手谷、落日峰」），用于势力面板展示；几何范围以 `political_regions` 为准。
- 写完势力面要回扫 L1/L2 地点的 `attrs`：`所属/归属/阵营/势力/领地/控制/占据/占领/治下` 里点名了某个 org，就应有 `political_regions` 覆盖它。只写几家宗门、漏掉联盟或控制国，`atlas_map.py audit` 会逐条提示「归属线索…没有 political_regions 覆盖」。

### 2.7 从 places 补节点（seed，已有书补漏）

新书由 `skeleton` 生成全量节点（见 §2），不需要 seed。已有书只想补某层缺失节点、保留手工坐标时用 seed：

```bash
python "<SKILL_DIR>/scripts/atlas_map.py" --project-root "<SKILL_DIR>" seed --book "<书目录>" --levels 2
```

- 默认只预览；确认后加 `--apply` 写回书根 `spatial.json` 与 `atlas/spatial.json`。
- 只补 `map_layout.nodes` 里还没有的地点，**不覆盖手工坐标**。
- 默认只补 L2（国家/州/大岛）；`--levels 2,3` 可补更深层。
- 层归属按 `map_layer` / L1 祖先确定；坐标优先围绕父级节点，其次用层区域多边形内的自由网格，并避开已有节点。
- `--layer <id>` 只补某一层。没有 `regions` 多边形时用同层节点当锚点；两者都没有就跳过并提示。

### 3. 摆放景物

只从 `atlas-kit/manifest.json` 中 `web: true` 的资产里选，景物素材作为 `stamps`，支撑素材由渲染器自动取用。

**`place_type` 一览**：`places[].type` 与 manifest 可摆放素材的 `place_type` 共用以下 10 种枚举（L1 不写，继续用 `branch`；`base` 与 `support` 素材不写 `place_type`）：

| `place_type` | 含义 | 对应素材（asset id） |
|---|---|---|
| `city` | 城郭 / 王都 | `arch_city_wall_01` |
| `town` | 市镇 | `geo_l3_town_01` |
| `village` | 村落 / 山寨 | `arch_village_01` |
| `market` | 坊市 / 集市 / 商铺街 | `geo_l3_market_01` |
| `sect` | 宗门 / 殿宇 | `arch_sect_gate_01`、`geo_l4_grand_hall_01` |
| `cave` | 洞府 / 秘境 / 禁地 / 福地 | `arch_cave_01` |
| `pass` | 关隘 / 要塞 | `arch_pass_01` |
| `island` | 岛 / 礁 | `geo_l3_island_reef_01` |
| `mountain` | 山 / 峰 / 岭 / 谷 / 林 / 沙漠 | `terrain_far_02`、`terrain_peak_01`、`terrain_ridge_01`、`terrain_slope_01` |
| `water` | 湖 / 河 / 海 / 泉 / 潭 / 瀑布 | `water_cloud_01`、`water_bank_02` |

自动配图优先读 `places[].type`，从同 `place_type` 素材池里按地点 id 确定性哈希挑一张；显式 `atlas.stamps` 仍优先，没有 `type` 时回退旧名称规则。具体清单以 `atlas-kit/manifest.json` 为准。

摆放规则：

- 建筑优先 `attach` 到地点节点，`markerOffset` 控制与标记的距离；节点被层筛选隐藏时，建筑自动不画。
- 建筑/景物 `w` 建议 3–5.5：`attach` 后实际宽度 = `w` × 1.4，超过 6（世界宽 8.4 单位，占画布宽随 W 变）会压住周边地点，审计会提示偏大；不写 `w` 时建筑默认 2.25，建筑类景物（大型殿宇、集市、城镇）默认 2.25，其他景物默认 4.5。
- 无方位证据的节点可以随机/自动摆放：先按 `places.parent` 放进父区域，再做碰撞检测；节点标记、标签、建筑 stamp 与题签之间至少留一个标记半径的间距。随机数用固定种子，保证同一数据每次构建位置一致。
- 一级地区不靠入口点标记表达：区域面负责轮廓；区域名固定在面的视觉中心（有 `label_at` 用 `label_at`），地点名固定在建筑/标记底边中轴线下方。两者都只保留一个固定位，被占用时隐藏，不在缩放或避让时换到上方/左右侧。
- 区域面（L1/L2）按最终有效几何直接绘制，不再做 Chaikin 内缩平滑：手写多边形进入模型/审计时做向外微凸圆角（半径 2.2，曲线经过原顶点、包含原多边形）；带 `parts` 的有机底形保持生成结果原样，不再二次圆角；`map_layout` 原始 `polygon` 不被改写。
- 固定有机底形 + 局部鼓包：`scripts/map_organic.py --book "output/{书名}"` 为所有有节点的 L1 地点补齐固定底形（缺失区域自动补壳），按子树节点凸包 + 固定种子多频噪声生成不规则主岛（可选海湾与离岸小岛），开启时把离岸小岛写入 `regions[].parts`；直接覆盖 `polygon`，不保留 `source_polygon`。种子默认由 region id 派生，结果可复现；传 `--seed <值>` 可换一组主岛/海湾/小岛形状（如 `map_organic.py --book "output/{书名}" --seed 20261220`）。岛链与海湾由 `regions[].islands` / `regions[].bays` 布尔字段显式开启（所有 level 缺省都关闭，不写就不生成）；`--islands auto|on|off`、`--bays auto|on|off` 可强制全部生成或不生成。生成后需重跑 `merge.py` / `validate.py` / `atlas_map.py audit`。可选 `--all` 一键重生成整张 2D 地图：重排全部节点、重生成区块底形/地形/路线曲线/标签位置（保留名称、level、rank/label、路线端点与标签、stamp/marker 等语义字段），写回书根 `spatial.json`、`atlas/spatial.json` 与 manifest，并重建 `index.html`（如 `map_organic.py --book "output/{书名}" --seed 20261221 --all`；不传 `--all` 只生成区块底形）。没有固定底形的 L1 不会再自动补面；L1 底形包围盒不足 8×8 时在生成阶段补齐。运行时节点落在底形（含离岸小岛）外时，只在节点方向生成平顶余弦窗鼓包（平顶 0.06 rad、半宽 0.32 rad、节点外留 0.9 余量），未受影响的底形顶点与岛链保持不变；节点回到/拖进底形内恢复底形；不限制拖动距离。渲染、编辑器描边/命中、区块指标、重叠与包含检测、避让与审计共用这份有效边界。
- 区块只覆盖归属地点子树内的节点：有机底形避让其他同父分支节点/区块，regen 排点时给 L2 留安全区；编排检查器会列出被区块覆盖的其他分支地点，审计对固定底形区块覆盖同父其他分支节点给 warning。
- 山体/云雾/植被用 `x/y` 自由摆放，`w` 是世界 x 单位（相对 100 宽基准）；山不要大到压住全部节点。
- 海面默认 `seaTexture: false`，由代码画渐变、椭圆水彩斑、横向波纹和模糊海岸；只有确实需要纹理时才开 `water_sea_01`。
- 陆地区域只保留极淡暖色水洗，不画明显多边形边界；海/虚空才是主体。
- 题签 `seal.x/y` 省略时自动落在题签正下方；不要手写一个会压住末字的坐标。

视觉与验收规则见 [style-and-qa.md](style-and-qa.md)。

### 4. 审计

```bash
python "<SKILL_DIR>/scripts/atlas_map.py" --project-root "<SKILL_DIR>" audit --book "<书目录>"
```

审计会检查：

- `mode/canvas/note`
- 区域、节点、地形、路线引用
- 同 level 区块重叠：同一 `level` 且无祖先/后代关系的区块有效边界（固定底形 + 节点局部鼓包）两两求交，重叠面积 ≥ 较小块 0.5% 时输出 warning（占较小块比例；L1、L2、子区域都参与静态审计）。`layer` 指向父层、`name` 指向层内子地点的子区域（如南疆层里的青茅山）按子地点 level 算，不与父区块比较
- 节点越界：节点最终渲染位置（配图避让、L4 收拢、画布夹取后）不在所属最深区块有效边界内时输出 warning，逐条给出节点名、level、最终位置与所属区块；所属区块按自身/祖先地点匹配的最深区块算（与编排检查器「所在区块」同口径）。固定底形区块会先按节点位置做局部鼓包，节点被拖到底形外且鼓包包住它时不告警
- 区块覆盖其他分支地点：固定底形区块有效边界内出现同父其他分支（父地点下其他子地点及其后代）节点时输出 warning；本区块子树内的节点不报。
- 避让约束：素材框同父避让、画布夹取与 L4 收拢会把节点限制在所属手写区块多边形内；无手写区块或原始坐标已在区块外时用所属 L1 原始节点凸包兜底（拖出底形的节点原始坐标已在底形外，凸包包含它的新位置，不会被拉回底形）。边界挡住主轴时改推另一轴
- `atlas.markers` 类型
- `atlas.stamps.asset` 是否属于 manifest 的 web 资产，`atlas.stamps[].w` 是否偏大（建筑/景物 > 6）
- `attach` 是否有对应节点
- 题签/印章/罗盘/免责声明的必填项
- 双尺度字段的取值：`stampPolicy`、`maxPerRegion`、`regionPadding`、`detailView`
- 地点覆盖：非 `virtual` 地点既不在 `nodes` 也不在任一 `regions[].layer`（有下辖的 L1 按约定由区块承载，不计入）时给一条汇总 warning，列出数量、按 level 分布与示例
- 缺省几何：`regions[].polygon`、`political_regions[].polygon/label_at`、`terrain` 的 `points/polygon`、只有 `layer` 的自由 `atlas.stamps[].x/y` 未写时只给 warning（将由 `map_organic.py --all` 生成）；写了但点数不足或越界仍报 error
- L1/L2 地点的归属线索（`attrs` 点名 org）是否有势力面覆盖；漏了会提示「地图不会显示这块势力」

除归属线索外，双尺度还有四类 warning，都是「不阻断构建、但主图可能不是你要的样子」：

- 显式 `attach` 了 L4 或嵌套 L3（`stampPolicy: all`、标了 `attrs.mainStamp: true` 的除外）——显式配置永远优先，楼会照画，想干净就删掉这条 attach；
- 同一 L2 的显式 L3 根 stamp 超过 `maxPerRegion`——自动配图有名额上限、显式的不受限，主图偏密多半出在这里；
- 显式建筑/景物 stamp 的 `w` > 6——`attach` 后世界宽超过 8.4 单位，容易压住周边地点，建议改到 3–5.5；

另外 `places[].attrs.mainStamp: true`（强制嵌套 L3 / L4 上主图）本身也会留一条提示：这类例外多了主图又会变密。

数据里没有 `map_layout` 时，审计只给一条 warning（`没有 map_layout：跳过地图规则…页面会回退拓扑视图`），退出码仍是 0，不算失败；要画地图先按第 2 步跑 `skeleton` 生成骨架。`places` 有地点但 `nodes` 为空时也会给一条 warning（页面只有底纸），不算失败。`build` 在没有 `map_layout` 时仍会出页，但那是拓扑回退页，终端会再提示一次。

有 `x` 错误就停下来修数据，不要先构建。审计通过后再跑项目全量校验：

```bash
python "<SKILL_DIR>/scripts/validate.py" --book "<书目录>"
```

### 4.1 地图级别审计（agent 主导）

结构审计通过不等于地图级别合理。先跑 `levels` 看层数与每层 M 级，再由 agent 判断：

- **层数不是越多越好**。一本书通常只有「主大陆 / 海外 / 秘境」几类地图层；邻国、单个城池、单座岛屿各自成层，多半是把上下文节点误当成了独立地图。
- **层根看 `places.level` 与 `map_layer`**：地图覆盖整块主大陆时，直接用 L1（如 `天南`）当层根；只画其中一国时才把 L2 的 `越国` 标 `"map_layer": true`（`虚天殿` 同理）。没标的 L2 层根会被 `map_levels` 继续上溯，方向/距离证据记到上级层，当前层永远停在 M1。
- **区域名与层根同名**：`regions[].name` 应等于 `layer` 指向地点的原名，不加大陆/海域/秘境等后缀。
- **单点层要复核**：只有一个 `nodes[]` 且没有 `regions[]` 的层，默认并回上一层；确属独立地图（例如一个只有入口的秘境）才保留。
- **邻国可以放在主大陆层里当上下文**，但不要各自建层；归属仍按 `places.parent` 与 `spatial_relations` 判断。
- 结论回 `spatial_relations` 与原文核对；`atlas_map.py audit` 的 warning 只是线索，不替 agent 决定层结构。

`atlas_map.py audit` 现在会提示三类地图级别问题：区域名与层根不一致、L2+ 层根未标 `map_layer`、单节点且无区域的层。

### 4.5 网页编排器 / 发布

`template/viewer.html` 的地图页内置轻量编排器：

1. 切到「示意 2D」，点工具栏「编排」进入编辑：点节点/区块（空白处按最深 level 命中 L2 优先 L1）选中；拖动节点或区块会按 `places.parent` 子树刚性平移（区块连同其下手写 polygon、`label_at`、子树节点、路线控制点，以及按地点 level 归属该区块的 `terrain` 山脊河流湖泊与按 `layer` 归属的自由摆放 `atlas.stamps`；`terrain` 归属只看 `name` 匹配地点（同名或包含完整地点名，如「月牙湖」归北原）并沿 `places.parent` 判断，不读取 `region`），保持相对布局；匹配不到地点的全局地形与无归属自由素材不随区块移动。坐标不再夹在画布内：拖到舞台边缘时视图自动平移，拖出 `0–W / 0–H` 后自动切自由画布（`canvasMode: "free"`），松手后若内容越界会按「画布 ∪ 内容」重新适配。有固定底形的区块（L1、L2、子区域）在拖动成员节点时实时重算局部鼓包（只改节点方向，其他边界顶点与岛链不变，拖动距离不限，拖回底形内恢复底形）；势力面（`political_regions`）落盘 `polygon` 作为固定底形：整块在拖动子树内（`layer`/`layers` 在子树内或全部 `places` 在子树内）时底形与 `label_at` 刚性平移，部分下属（成员节点或下属区块）移动时底形不动、按「底形 + 局部鼓包」实时重算有效轮廓（取主图可见的下属节点中心与下属地理区块面顶点，隐藏的嵌套 L3/L4 不参与，同常数同算法、全局建模生效、拖回恢复），保存/导出存底形与最终位置、重载按同一规则重算有效轮廓。旧数据没有落盘 L2 区块时就不画 L2 面，重跑 `map_organic.py --all` 补齐。移动端（非鼠标指针）在查看与编排模式均支持双指捏合缩放画布（以两指中点为锚并跟随中点平移，复用滚轮同一 `zoomMapBy` 35%–600% 限幅；编排中第二指落下时先把未松手的节点/区块拖动按当前位置正常落定再缩放，直到全部手指抬起只做画布缩放/平移、不打开详情；抬起剩一指可无缝继续平移）；触屏单指轻点阈值 10px（鼠标 3px），底部提示在 `(pointer: coarse)` 下显示「双指缩放 · 单指平移 · 轻点看详情」。
2. 编辑模式使用**渲染后的最终坐标**（碰撞避让、L4 收拢之后；`bounded` 下仍夹回 0–W / 0–H，`free` 不夹取）；选中节点时检查器显示最终 `(x, y)` 和所在区块指标，区块显示 level/固定底形或派生/影响节点数。区块指标包括：范围 `x min–max / y min–max`、宽高、中心点、面积与画布占比，以及与同 level 区块（同 `level` 且无祖先/后代关系）的重叠列表和占较小块比例（≥ 0.5% 才列出，无重叠显示「无」；`layer` 指向父层、`name` 指向层内子地点的子区域按子地点 level 算，不把父区块当同 level 区块）。选中节点后还可改 `layer`、从清单资产里选一件 `attach` 到该节点，或移除该节点的底件。
3. 「保存」把当前编排存进本浏览器（localStorage，按书名 + `analyzed_at` 区分），刷新后自动恢复并提示；「重置」会清除本浏览器保存并重载。「导出」在示意 2D 视图随时可点（普通查看时不必先进入编排），下载 `<书名>-map-layout.json`，包含 `mode/canvas/note`、最终节点坐标、区域、路线、地形、atlas、political_regions、time_slices；坐标有越界时自动带 `canvasMode: "free"`。用 `atlas_map.py apply-layout --book "<书目录>" --in "<书名>-map-layout.json"` 校验后原子写回源 `spatial.json` 与 `atlas/spatial.json`（校验失败不改任何文件）。这是示意坐标，不是证据坐标；手工合并前先跑 `atlas_map.py audit`。
4. 「PNG / SVG」导出当前视图；SVG 当前是位图封装，不是矢量重绘。
5. M3 用层筛选下钻；M4 数据出现 `时间切片` 下拉（全部 / 第 N 章），选中后按切片过滤。读者版地图受 `cutoff_ch` 约束，未来层/节点/路线/切片不画。
6. 点有下辖的 L3 根打开**局部图抽屉**（桌面在右侧、手机在底部，工具栏照常可用）：像素场分地盘 + 几何符号 + 名字，不加载任何 stamp。抽屉里有面包屑、返回上一层、在主图中定位（关掉抽屉并把主图居中放大到这里）、局部图 PNG；嵌套 L3 还能继续展开。`Esc` 关闭、`Backspace` 返回上一层，手机按住抽屉头部下滑关闭。叶子点开是地点详情，共用同一个抽屉壳。
7. 抽屉开着时切层、切时间切片或改阅读进度，页面会重渲染，抽屉随之关闭——局部图始终跟着当前进度与切片走。

**发布边界**：地图 PNG/SVG 是传播物；`map_layout` 仍是唯一可编辑源。不要把导出图当数据源反向 OCR。

### 5. 构建页面


```bash
python "<SKILL_DIR>/scripts/atlas_map.py" --project-root "<SKILL_DIR>" build --book "<书目录>" --out "demo"
```

`build` 会自动：审计 → 调 `scripts/build.py` 内联页面。产物名固定为 `index.html`，正式书页只把 `--out` 换成书目录即可：

```bash
python "<SKILL_DIR>/scripts/atlas_map.py" --project-root "<SKILL_DIR>" build --book "<书目录>"
```

一本书只留一份单页地图集，产物固定叫 `index.html`，不要用 `--name` 另起名字，否则同一份内容会有两个入口。

`build.py` 在出图前还会跑一遍完整 `validate.py`（不只地图规则）；悬空 `parent`、境界引用这类非地图错误也会让构建停下，先按报错修 `atlas/`。

数据很大或要反复改时用 `--delivery link`，页面只引用同目录 `atlas-web/*.js`（首屏 `manifest.js` + `core.js`），不把数据塞进 HTML。

### 6. 浏览器验收

至少看四种画面：

1. 1440×900 默认全图
2. 1920×1080 默认全图
3. 390×844 移动端
4. 切到每个 `layer` 的单层视图

再检查：

- 100% 复位能回到 fit，不是回到 `k=1`
- 桌面右键拖拽、移动端单指拖拽都能平移；移动端双指捏合可缩放（锚点不漂、抬剩一指不跳）且百分比读数同步变化；触屏轻点有 5px 级抖动仍能打开详情；紧凑舞台下手机 100% 地图 `kx=ky` 不变形
- 1.25× 时 rank2 开始出现
- 1.95× 时只剩中心附近标签，且无重叠
- 题签/印章/罗盘/免责声明不压地图内容
- 建筑不会因为层切换掉到画布中心
- 控制台无 JS 报错
- 主图只留 L3 根地标的楼，L4 与嵌套 L3 没有 stamp；同一 L2 的主图 stamp 不超过 `maxPerRegion`（显式的除外，审计会提示）
- 点有下辖的 L3 根开局部图、点叶子开地点详情，两者在同一个抽屉里；抽屉里不出现任何 stamp 素材，直接子地点全部出现（没坐标的列在「未定位」里）
- 局部图里：下钻、返回上一层、在主图中定位、`Esc` 都可用；手机上是底部抽屉，下滑能关闭
- 拖拽/平移主图不会误开抽屉（位移小于 3px 才算点击）
- 点区块（L1/L2/子区域）在抽屉里展示该区块地点详情（L3 容器区块如青茅山也是地点详情，不开局部图）；命中顺序：节点/素材框 > 势力面 > 区块面；悬停区块/势力面有 pointer 光标 + 轻量高亮（区块虚线描边 / 势力面提亮）

`window.__atlasMap.stats()` 里的 `stampsDrawn` / `glyphCount` / `stampPolicy` 可用来核对主图实际画了什么；具体数字随数据集变化，不要写死。

## 不要做

- 不要用图片生成模型产出一张“看起来像地图”的 PNG 当交付；文字、路线、标记会不可维护。
- 不要把某一本小说的专名写进渲染代码或底件；多本书共用同一套清单资产 + 9 类代码变量。
- 不要编造原文没有的地点或海岸线；`spatial_relations` 不编造方向/距离。示意 2D 可以随机摆放无方位证据的节点，但不能把随机坐标当证据，也不能压住建筑/题签。
- 不要把 `spatial_relations` 的方向/距离直接换算成像素；示意图不承担测量。
- 不要手改 `atlas/spatial.json`：它是脚本产物，编辑书根 `spatial.json` 后跑 `spatial-sync` / `map_organic.py --all` 同步。
- 不要靠删 `nodes` 隐藏地点：用 `stampPolicy` / `rank` / `attrs.mainStamp` 等语义字段控制主图显示。
- 不要在地图渲染模块里硬编码“越国/乱星海/虚天殿/黄枫谷”；这类内容只放在书根 `spatial.json` 的 `map_layout` 与 `titleByLayer`。

## 常见故障

最常见的四个：

- **打开页面一片空白，只剩顶栏**：先开浏览器控制台，看有没有 `ReferenceError` / `TypeError`——脚本在启动时抛错会让所有视图都不渲染，构建却照样退出码 0。用 `index.html?view=home` 和 `?view=map` 各开一次，两个视图都出内容才算页面正常；改过 `template/*.js` 就重新构建，别拿旧页面验收。
- **层切换后建筑全跑到画布中心**：`attach` 的节点被当前层过滤了，或 `attach` 根本不是节点。给 stamp 加正确的 `layer`，并确认 attach 的 place 有 `map_layout.nodes`。
- **1920 题签末字被印章压住**：不要给 `seal` 写固定 `x/y`，省略后让它自动落在题签下方；同时注意题签字号公式是 `min(size/100 × 画布宽, 画布高 × 0.053)`——`size` 写画布宽百分比（示例 3.1），`0.053` 只是高度方向的封顶系数，不是 `size` 的取值。
- **海面出现贴图接缝**：先关 `seaTexture`，用代码海面；只有确实需要纹理时才开，且确保 `water_sea_01` 走 cover 绘制而不是普通 draw。

## 资源

- 契约与字段：[web-contract.md](web-contract.md)
- 视觉、构图、验收：[style-and-qa.md](style-and-qa.md)
- 命令行：[../scripts/atlas_map.py](../scripts/atlas_map.py)
