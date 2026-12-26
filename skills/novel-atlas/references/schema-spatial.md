# 空间与地图（spatial_relations · map_layout）

> 本文件承接 `references/schema.md` 的空间与地图部分：只在写 `spatial.json` / `spatial_relations` / `map_layout`，或排查地图校验时读。`places` 与地点地理类型仍在 `schema.md`。

## spatial\_relations（空间关系与地图分级）· 可选

### 地图成熟度分级 M0–M4

地图不是一种渲染样式，而是一种证据等级：没有方位、距离、边界证据时，只能画拓扑关系图，不能画带东南西北和比例尺的地图。分级表述参考公开的证据化拆书规范（调研结论已并入本文）：

| 等级 | 名称    | 允许表达                | 不允许做                        |
| -- | ----- | ------------------- | --------------------------- |
| M0 | 地点索引  | 地点名、出现章节、父级未知       | 不生成坐标图                      |
| M1 | 拓扑图   | 包含、相邻、可达、传送         | 坐标可随机/自动摆放，只表达包含关系；不表达方位和距离 |
| M2 | 二维方位图 | 东南西北、边界、道路、局部坐标、区域  | 不把自动布局回写成事实坐标               |
| M3 | 多层地图  | 位面、上下界、星域、楼层、父地图下钻  | z 轴没有叙事依据就不上 3D             |
| M4 | 时态地图  | 地点状态、国界、控制权、路线随章节变化 | 不用修改旧数据的方式隐藏变化              |

**「地图」tab 当前含三个子视图**，默认进示意 2D：

| 子视图                | 定位                                                                | 数据                                                       | 默认          |
| ------------------ | ----------------------------------------------------------------- | -------------------------------------------------------- | ----------- |
| **示意 2D（map2d）**   | 默认地图视图。人工/自动近似坐标的示意布局，用于叙事导航；有 `atlas.stamps` 时叠 manifest 中的景物素材  | `map_layout.nodes` + `.regions`；连线来自 `spatial_relations` | ✅ 打开「地图」即进入 |
| **证据方位**（原 M2）     | 只消费带原文证据的 `direction` / `distance` / `contain`(带位置值) / `adjacent` | `spatial_relations`                                      | 手动切换        |
| **拓扑（topo）**（原 M1） | 次要视图。保留 `places.parent` 归属/拓扑树，不做美化                               | `places.parent`                                          | 手动切换        |

M0 只有地点列表；M1 只有示意坐标/拓扑；M2 由证据方位视图承接（层内 ≥3 条方向/距离约束才开放）；M3 用**层筛选**下钻父地图；M4 在示意 2D 里出现**时间切片**下拉，由 `map_layout.time_slices` 驱动。M3/M4 只在数据里真有显式层/切片时显示，不硬造。

### 层（layer）

一层 = 一个地图层根及其整棵子树。地图层根默认是 `parent` 为 null 的 L1 地点（如 `天南`）；
如果本书的地图只覆盖主大陆的一部分，也可以把 L2 的国/州当层根（例如 `越国` 挂到 `天南`、`虚天殿` 挂到 `人界`），
在该地点标 `"map_layer": true`，层计算到它为止，不再上溯。层根可以是 virtual 容器，但必须显式标 `map_layer`。

- 拓扑：默认显示某层子树；另有「全部」视图。
- 证据方位：只对**带 ≥3 条 direction/distance 约束**的层开放；不足时显示回退卡片（`该层方位证据不足（N 条方向/距离约束），已回退到 M1 拓扑图`），不得硬画。
- 示意 2D 层筛选选项：按本书实际范围取主大陆层（如 `天南` 或 `越国`）/ `乱星海` / `虚天殿` / `全部`，**默认** **`全部`**。归属判定：`nodes[].layer` 或 `regions[].layer` 指向的根地点子树包含该节点；没有 `layer` 的节点归 `全部`。切层时只显示该层节点/区域；「全部」显示整体关系。

### 条目结构

```json
{
  "id": "sr_lanzhou_jiayuan_center",
  "s": "p_lanzhou",
  "t": "p_jiayuancheng",
  "kind": "contain",
  "value": "center",
  "confidence": "high",
  "first_ch": 100,
  "evidence": { "ch": 100, "quote": "嘉元城位于岚州中部" },
  "note": "越国宏观；区域块内位置"
}
```

| 字段               | 类型     | 必填     | 说明                          |
| ---------------- | ------ | ------ | --------------------------- |
| `id`             | string | ✓      | `sr_` 前缀，全局唯一，蛇形小写          |
| `s` / `t`        | string | ✓      | 必须是 `places` 里的 id，`s != t` |
| `kind`           | enum   | ✓      | 枚举见下                        |
| `value`          | string | ✓      | ≤40 字，含义随 kind（见下）          |
| `confidence`     | enum   | ✓      | `high` / `medium` / `low`   |
| `first_ch`       | int    | ✓      | 1..`meta.chapters` 的整数      |
| `evidence.ch`    | int    | ✓      | 1..`meta.chapters` 的整数      |
| `evidence.quote` | string | ✓      | 原文片段，≤120 字，不含换行，不得改写原文     |
| `note`           | string | — | ≤60 字                       |

### kind 枚举与 value 语义

方向语义统一为「s 位于 t 的该方位」。

| kind             | value                                                                                                 | 进证据方位？       |
| ---------------- | ----------------------------------------------------------------------------------------------------- | ------------ |
| `direction`      | `north_of` `south_of` `east_of` `west_of` `northeast_of` `northwest_of` `southeast_of` `southwest_of` | 是            |
| `distance`       | 原文距离/时长短语，如 `百余里`、`一天一夜`、`三天路程`                                                                       | 是（弱约束）       |
| `contain`        | `north_part` `south_part` `east_part` `west_part` `center` `edge` `northeast_edge` 等区域位置；s=父，t=子      | 是（区域提示，不进象限） |
| `adjacent`       | `borders` 或 `nearby`                                                                                  | 是（软约束）       |
| `portal`         | 自由短语，如 `古传送阵`、`随机降落`                                                                                  | 否，只画拓扑       |
| `travel_path`    | 自由短语，如 `神风舟一天一夜`                                                                                      | 否，只画拓扑       |
| `road` / `river` | 自由短语                                                                                                  | 否，只画拓扑       |
| `separated_by`   | 分隔物短语，如 `山脉`                                                                                          | 否            |
| `in_between`     | `p_x` 与 `p_y`（两个已有地点 id）                                                                              | 否            |

### 可选性与回退

`spatial_relations` **可选**：缺失或空 list 时证据方位自动回退拓扑，不算错误。没有源 `spatial.json` 时，合并后的数据对象里 `spatial_relations` 为 `[]`（`atlas/spatial.json` 也保留该字段，便于视图判断）。

### map\_layout（示意坐标）· 可选

`map_layout` 在合并后的数据对象里是顶层字段，是示意 2D 视图的人工/自动近似布局；落盘在 `atlas/spatial.json`，源头是书目录下的 `spatial.json`。2D 的视觉层由 `map_layout.atlas` 控制：清单中的景物素材作为 `stamps` 景物层，9 件代码/SVG 作为路线、标记、题签、印章、罗盘。

```json
"map_layout": {
  "mode": "schematic",
  "note": "人工示意坐标（0–100 归一化画布，原点左上），非经纬度；坐标为叙事导航用近似摆放",
  "canvas": [100, 100],
  "regions": [
    { "id": "r_yueguo", "name": "越国", "shape": "land", "layer": "p_yueguo",
      "label_at": [22, 46], "polygon": [[4,14],[50,10],[52,74],[8,80]] },
    { "id": "r_luanxing", "name": "乱星海", "shape": "sea", "layer": "p_luanxinghai",
      "label_at": [76, 44], "polygon": [[56,10],[97,12],[95,78],[58,74]] },
    { "id": "r_xutian", "name": "虚天殿", "shape": "void", "layer": "p_xutian_dian",
      "label_at": [74, 91], "polygon": [[62,82],[90,82],[90,98],[62,98]] }
  ],
  "nodes": [
    { "place": "p_yuejing", "x": 44, "y": 50, "layer": "p_yueguo", "rank": 1, "label": true }
  ],
  "political_regions": [
    { "id": "pr_qixuanmen", "org": "e_qixuanmen", "name": "七玄门",
      "layer": "p_yueguo", "places": ["p_caixiashan", "p_shenshougu"],
      "color": "#8A6A4A", "opacity": 0.16, "label_at": [23, 55] }
  ]
}
```

| 字段                      | 规则                                                                             |
| ----------------------- | ------------------------------------------------------------------------------ |
| `mode`                  | 必填，固定 `schematic`                                                              |
| `note`                  | 必填，≤120 字，必须含「示意」或「非经纬度」（只写「叙事导航」会告警，不阻断构建）                                                  |
| `canvas`                | 必填，`[W,H]` 两个数字（20–1000），默认 `[100,100]`；`bounded` 坐标范围 `0–W / 0–H`，原点左上 |
| `canvasMode`            | 可选，`bounded`（默认）/ `free`。`bounded` 坐标 0–W / 0–H；编排拖出画布后导出自动写 `free`，此时只要求有限数字，取景按「画布 ∪ 内容包围盒」，派生区域面随内容范围扩展 |
| `regions[].id`          | `r_` 前缀，唯一                                                                     |
| `regions[].name`        | 非空；应与 `layer` 指向地点的原名一致，不派生「大陆」「海域」等后缀；校验只查 `layer` 存在，一致性由作者保证                                        |
| `regions[].shape`       | 枚举 `land` / `sea` / `void`（void=秘境小簇/卡片）                                       |
| `regions[].layer`       | 可空；若有必须是已有 `places` id，且只接受 **L1/L2**（`layer` 是层归属，不是包含关系）；指向 L3+ 的整条区域会被丢弃、`atlas_map.py audit` 报 error |
| `regions[].polygon`     | ≥3 个 `[x,y]`（bounded 时 0–W / 0–H；`free` 任意有限数字）                                                          |
| `regions[].islands`     | 可选布尔；`atlas_map.py organic` / `regen` 生成底形时是否带岛链（`parts` 中主岛之外的离岸小岛）；未写默认 `false`（所有 level 都需显式开启），`--islands on/off` 可覆盖 |
| `regions[].bays`        | 可选布尔；`atlas_map.py organic` / `regen` 生成底形时是否挖海湾；未写默认 `false`（所有 level 都需显式开启），`--bays on/off` 可覆盖 |
| `regions[].label_at`    | 可选 `[x,y]`（bounded 时 0–W / 0–H）；一级地区（L1）提供后作为区域名的固定锚点。未提供、或 L2 区域，一律取区域面的视觉中心（包围盒中心，凹形退回质心）；固定位被占用时隐藏，不换位                         |
| `regions[].level`       | **派生字段，手写无效**：渲染时按 `places[layer].level` 强制覆盖。只有 L1/L2 会画（L1 底形，L2 子区域水洗，约 0.1–0.22 透明度，边缘羽化）；`layer` 指向 L3+ 地点时整条区域会被丢弃。L2 与 L1 同源：落盘固定有机底形（子树内有坐标节点即建面，含无子地点的叶子 L2，180 点；岛链/海湾缺省关闭）；没有落盘 `polygon` 的 L2 不画区域面 |
| `regions[].base`        | 可选；L1 底形资产 id（`geo_l1_*`），未填时按 `shape` 自动选 land/sea/void；按 contain 完整展示，不裁切    |
| `regions[].baseOpacity` | 可选 0–1；L1 底形透明度，默认 land 0.42、sea/void 0.5                                      |
| `nodes[].place`         | 必填，必须是已有 `places` id；同一 place 只能出现一次                                           |
| `nodes[].x` / `y`       | 必填，bounded 时 0–W / 0–H（`free` 任意有限数字）                                                                       |
| `nodes[].layer`         | 可空；若有必须是已有 `places` id                                                         |
| `nodes[].rank`          | 可选，1=关键（低缩放显示）、2=次级、3=细节；默认 2                                                  |
| `nodes[].label`         | 可选布尔，默认 `true`（受 LOD 控制）                                                       |
| `nodes[].stamp`         | 可选布尔，默认 `true`；`false` 表示不使用自动兜底建筑素材（显式 `atlas.stamps` 仍可指定）                   |
| `political_regions[].id` | `pr_` 前缀，唯一                                                                     |
| `political_regions[].org` | 必填，必须是 `entities` 里 `type=org` 的实体 id；势力面不是 `places` 节点                                      |
| `political_regions[].name` | 可选显示名，缺省取 org 的 name                                                          |
| `political_regions[].layer` / `layers` | 挂靠的地理层（已有 `places` id）。不新增地图层；切层时按这里过滤                          |
| `political_regions[].places` | 可选，势力控制的地点 id；`atlas_map.py regen` 生成几何时并入这些地点行政子树拥有的 `regions` 区块面及子树中主图可见的成员节点核心（不含 stamp 外框），也用于归属线索覆盖检查与势力超簇重排 |
| `political_regions[].polygon` | 可选；`places` 或其子树有节点时缺省 warning、由 `atlas_map.py regen` 生成（并入下属 `regions` 区块面与子树中主图可见的成员节点核心，生成外部非下属 L1/L2 区块与节点排斥的单环 180 点凹轮廓：硬排外部 L1/L2、软避 L3/L4，约束在承载区块内、无岛链海湾），否则 error；已写时 ≥3 个 `[x,y]`（bounded 时 0–W / 0–H） |
| `political_regions[].color` / `opacity` | 可选色值与 0–1 透明度；缺省用内置势力色板 |
| `political_regions[].label_at` | 可选 `[x,y]`，势力名锚点；缺省取多边形平均点（`--all` 生成时写多边形内部代表点） |

**势力面是叠加层**：`political_regions` 画在地理区域之上、建筑/路线/文字之下；它不参与 `places.parent` 的归属计算，也不是新的地图层。一个势力面可以跨多个地理层（`layers: [...]`）。多边形由 `atlas_map.py regen` 生成：把 `places` 行政子树拥有的 **`regions` 区块面整块并入**（优先 `parts` 各片、无 `parts` 用 `polygon`），并用 `places` 行政子树中**主图可见的成员节点中心**核心盘包住没有独立区块的成员地点（不含素材外框；嵌套 L3/L4 等主图隐藏成员不撑轮廓，仍参与软避让与排斥，与主图双尺度可见性同口径）；行政祖先 L1/L2 是势力的宿主承载区，既不整块并入也不作外部非成员排斥；外部非下属 L1/L2 区块面与节点硬排斥（边界绕开、走廊避让），非下属 L3/L4 节点软避让。轮廓在承载区块（成员同属一个 L2 区块时取该 L2 区块 `polygon`，跨 L2 时取公共祖先 L1 区块 `polygon`）内以窄走廊连通下属区块与散落成员核心，内部孔洞开窄道成湾（不切穿成员区块），保证单外环内既全包下属区块与成员又不填实外部区块；固定 180 点单环、不写 `parts`/`holes`，`label_at` 取多边形内部兼顾离边与离节点距离的代表点。前端仍以半透明填充 + 虚线描边展示，并把落盘 `polygon` 作为固定底形：整块在拖动子树内（`layer`/`layers` 或全部 `places` 在子树内）时底形与 `label_at` 刚性平移，部分下属移动时以「主图可见的下属节点中心 + 下属地理区块面顶点」做局部鼓包实时重算有效轮廓（主图隐藏的嵌套 L3/L4 不参与鼓包取点）（与地理区块同常数、全局建模生效、拖回恢复，只向外扩、不为非成员内挖）；快照/导出/`apply-layout` 存底形与最终位置，建模重算有效轮廓。

**按 level 包裹**：`regions` 写 L1 与 L2 的固定有机底形——`atlas_map.py organic` / `regen` 为子树内有坐标节点的所有 L2（含无子地点的叶子 L2）自动补 `r_<地点后缀>` 壳（180 点；岛链与海湾缺省关闭，`regions[].islands` / `bays` 可显式开启），嵌套 L2 先父后子生成并由 `contain_poly` 缩进父区块，渲染时再裁进父级轮廓。没有固定底形的 L1 不会自动补面，需先跑 `atlas_map.py organic` / `regen` 生成。L4 建筑节点会被拉向最近的 L3 及以上锚点祖先，保证它落在城/山内部而不是散在野外。

#### terrain（可选，2D 会渲染）

`terrain` 是示意 2D 的代码地形层。山脊默认摆 `terrain_ridge_01` 手绘 stamp；河流、湖泊、岛链由代码绘制。坐标 bounded 时 0–W / 0–H：

```json
"terrain": {
  "ridges": [ { "points": [[x,y],...], "width": 2.4, "region": "r_yueguo", "name": "太岳山脉" } ],
  "rivers": [ { "points": [[x,y],...], "width": 1.1, "region": "r_yueguo", "name": "…" } ],
  "lakes":  [ { "polygon": [[x,y],...], "region": "r_yueguo" } ],
}
```

| 字段         | 规则                                                                                               |
| ---------- | ------------------------------------------------------------------------------------------------ |
| `ridges[]` | 可选山脉脊线：`points` 为 ≥2 个 `[x,y]` 折线点（0–W / 0–H）；`width` 线宽；`region` 可空，若有必须是已有 `regions[].id`；`name` 可空 |
| `rivers[]` | 可选河流：`points` 折线点（0–W / 0–H）；`width` 线宽；`region` 可空；`name` 可空                                         |
| `lakes[]`  | 可选湖泊：`polygon` ≥3 个 `[x,y]`（0–W / 0–H）；`region` 可空                                                    |

`terrain` 缺失不报错；`atlas.terrainStamps=false` 时山脊回退代码墨线。编排拖拽时地形归属只看地点 level：按 `name` 匹配同名或包含完整地点名（≥2 字）的地点，再沿 `places.parent` 判断是否在拖拽子树内（如「月牙湖」→ 月牙湖地点 → 北原）；不读取 `region` 判断拖拽归属，匹配不到地点的地形视为全局装饰。`region` 仍可写，用于图层过滤与校验。

#### routes（弯曲航路，可选）

```json
"routes": [
  { "id": "rt_yueguo_luanxinghai", "s": "p_yueguo", "t": "p_luanxinghai", "kind": "portal", "curve": [[40,70],[50,60]], "label": "古传送阵" }
]
```

| 字段                 | 规则                                             |
| ------------------ | ---------------------------------------------- |
| `routes[].s` / `t` | 必填，必须是已有 `places` id                           |
| `routes[].kind`    | 枚举 `portal` / `travel_path` / `road` / `river` |
| `routes[].id`      | 可选；`time_slices[].routes` 用它引用这条路线（不写 id 时该切片只能按节点可见性过滤） |
| `routes[].curve`   | 可选 `[x,y]` 控制点列表（0–W / 0–H）；无则自动弧度                  |
| `routes[].label`   | 可选短语，如 `古传送阵`、`一天一夜`                           |

网页端把 `s/t` 点列和 `curve` 一起做 Catmull-Rom 平滑，按 `kind` 区分线型、端点、虚线和箭头。`routes` 缺失则不画航路；弯曲虚线表达的是传送/航线，**不是可测量的距离**。

#### time\_slices（时态地图，可选，M4）

`map_layout.time_slices` 是“按章节切片”的显式数据。有它才升级 M4；没有就不硬造时间轴。

```json
"time_slices": [
  {
    "ch": 120,
    "label": "越国篇",
    "note": "韩立离开越国前",
    "regions": ["r_yueguo"],
    "nodes": ["p_yuejing", "p_huangfenggu"],
    "routes": ["rt_yueguo_luanxinghai"]
  },
  {
    "ch": 500,
    "label": "乱星海篇",
    "regions": ["r_luanxinghai"],
    "nodes": ["p_luanxinghai"]
  }
]
```

| 字段                             | 规则                                            |
| ------------------------------ | --------------------------------------------- |
| `ch`                           | 必填，切片对应的读者章号；`first_ch` 可作为兼容回退               |
| `label` / `note`               | 可选，给读者看的切片名与说明                                |
| `regions` / `nodes` / `routes` | 可选，引用已有 id（`routes` 写的是 `routes[].id`）；读者版按 cutoff 只保留 `ch <= cutoff` 的切片 |
| 未写 id 的路线                     | 不受 `routes` 切片过滤，只随两端节点可见性隐藏                    |

M4 只表示“数据里有时态切片”，不表示渲染器必须做动画。页面按 `cutoff` 隐藏未来切片，并在示意 2D 工具栏提供切片下拉：`全部` 或 `第 N 章 · 切片名`；选中切片后按 `regions` / `nodes` / `routes` 过滤。没有 `time_slices` 时不显示该控件。

#### atlas（视觉风格包，可选）

`map_layout.atlas` 是示意 2D 的“风格包 + UI 配置”。不写时使用默认纸面、代码罗盘和自动题签：

```json
"atlas": {
  "title": { "text": "越国舆图", "x": 4.2, "y": 8.8, "size": 3.1, "direction": "vertical", "sealCh": "越" },
  "seal": { "ch": "越", "size": 2.55, "angle": -0.035 },
  "compass": { "x": 8.5, "y": 88, "size": 6.2, "opacity": 0.38 },
  "disclaimer": { "text": "示意舆图 · 方位与比例非精确", "x": 1.7, "y": 95.5 },
  "markers": { "p_yuejing": "city", "p_huangfenggu": "sect", "p_xutian_dian": "secret" },
  "titleByLayer": { "p_luanxinghai": { "text": "乱星海舆图", "sealCh": "乱" } },
  "stamps": [
    { "asset": "terrain_peak_02", "x": 28, "y": 32, "w": 13, "opacity": 0.6, "layer": "p_yueguo" },
    { "asset": "arch_city_wall_01", "attach": "p_yuejing", "w": 5.0, "markerOffset": 2.2 }
  ],
  "seaTexture": false,
  "terrainStamps": true
}
```

| 字段              | 规则                                                                                         |
| --------------- | ------------------------------------------------------------------------------------------ |
| `title`         | `text`、`x` / `y` 0–100、`size` 占画布宽百分比、`direction: vertical/horizontal`、`sealCh` 回退印章字      |
| `seal`          | 单字 `ch` 必填（不含空白）；`size`、`angle`；`x/y` 省略时自动落在题签正下方，题签变长也不会压住末字                             |
| `compass`       | `{x,y,size,opacity}` 或 `false` 关闭；固定 UI，不随地图缩放                                             |
| `disclaimer`    | 左下免责小印：`text` / `x` / `y`                                                                  |
| `markers`       | `place_id → "city" / "sect" / "secret" / "danger" / "place" / "none"`；`none` 不画标记，也不占标签保留框 |
| `titleByLayer`  | 层 id → 题签覆盖项（`text` / `sealCh` / 可选 `size`）；只在该层筛选时生效                                      |
| `stamps[]`      | 见下表                                                                                        |
| `stampPolicy`   | 可选，主图给谁自动配楼：`landmarks`（默认）/ `all` / `containers` / `none`，见下「主图双尺度」                     |
| `maxPerRegion`  | 可选非负整数，默认 2；同一 L2 下自动配的 L3 根 stamp 与显式条目合计的上限                                       |
| `regionPadding` | 可选非负数，默认 0.8；父级面并进子级面后向外扩的世界 x 单位                                                 |
| `detailView`    | 可选 `{enabled, mode, stamps, grid, maxDepth}`，局部图抽屉；见下「局部图」                                    |
| `seaTexture`    | 默认 `false`；`true` 时把 `water_sea_01.webp` 叠在海面，仍保留代码波纹与湿边                                   |
| `terrainStamps` | 默认 `true`；`false` 时山脊改用代码墨线                                                                |
| `palette`       | 可选颜色 token 覆盖：`ink` / `accent` / `seal` / `paper` / `water` / `route`                      |

**`stamps[]`** **字段**：

| 字段                            | 规则                                                     |
| ----------------------------- | ------------------------------------------------------ |
| `asset`                       | 必填，必须是 manifest 中 `web: true` 的资产之一                    |
| `attach`                      | 可选，必须是已有 `places` id；吸附到节点坐标，节点被层筛选隐藏时整个 stamp 一并隐藏    |
| `x` / `y`                     | 无 `attach` 时必填，bounded 时 0–W / 0–H                              |
| `w`                           | 可选，世界 x 单位（相对 100 宽基准，不随画布 W 膨胀；屏幕宽 = 世界宽 × 横向缩放）；默认按资产类型（地形 14 / 水 10 / 建筑 2.25 / 植被 6 / 景物 4.5）；建筑类景物（`geo_l4_grand_hall_01`、`geo_l3_market_01`、`geo_l3_town_01`）默认 2.25。`attach` 时世界宽 = `w` × 1.4（占画布宽 = w×1.4/W×100%）；建筑/景物建议 3–5.5，> 6 会显得过大（审计提示）。自动配图另乘 rank / L4 系数 |
| `opacity`                     | 可选 0–1，默认 0.86                                         |
| `rotation`                    | 可选，角度                                                  |
| `flip`                        | 可选布尔，水平翻转                                              |
| `anchor`                      | 可选 `center`；默认用资产 manifest 的 pivot（多为脚底 `[0.5,0.875]`） |
| `markerOffset`                | 可选，建筑 stamp 会让节点点击标记向下让位的百分比                           |
| `order` / `offsetY` / `layer` | 可选绘制顺序、Y 偏移、层归属                                        |

**显式优先**：`atlas.stamps[].attach` 的条目任何 level 都画，不受 `stampPolicy` 影响，也不参与自动名额的淘汰。`nodes[].stamp: false` 只关掉自动配图，不影响显式条目。

**审计**：`atlas_map.py audit` 校验下面这些双尺度字段的取值（非法值报 error），并给出三类 warning——显式给 L4 或嵌套 L3 配图（`all` 模式、标了 `attrs.mainStamp: true` 的除外）；同一 L2 的显式 L3 根 stamp 超过 `maxPerRegion`；显式建筑/景物 stamp 的 `w` > 6（`attach` 后世界宽 w×1.4，建议 3–5.5）。`attrs.extent` / `attrs.mainStamp` 写错类型只提示、不阻断。

#### 主图双尺度（stamp 策略 / 区域面积 / 局部图）

主图回答「这片区域有哪些主要地点、彼此什么关系」，局部图回答「这个地点内部怎么分」。两套尺度靠 `level` 的地理类型语义分开（见 `place-taxonomy.md`）：L1 是大陆/海洋/界面，L2 是区域/州/国（允许国下挂州），L3 是城池/山脉/坊市，L4 是宗门/家族/洞府。

**谁是 L3 根**：`level = 3` 且往上的祖先里没有 L3（`l3Depth = 0`）。L3 下面再挂 L3 是嵌套 L3。

**`stampPolicy`——主图给谁自动配楼**：

| 值            | 自动配图                                   |
| ------------ | -------------------------------------- |
| `landmarks`  | 默认。只给 L3 根；同一 L2 下与显式条目合计最多 `maxPerRegion` 张         |
| `all`        | 保留旧配图策略：L3、L4、非区域的 L2 都尝试配楼，嵌套 L3 照常上主图（区域仍走固定有机底形）  |
| `containers` | 只给有下辖的 L3 根，上限同 `landmarks`               |
| `none`       | 不自动配图，只画几何符号                              |

规则：

- L1 只用底形，L2 只用区域水洗，都不自动配楼；
- L4 与嵌套 L3 不上主图（不配楼、不画符号、不出标签），只存在于父级的局部图；显式 attach 或 `attrs.mainStamp: true` 例外；
- 名额内的优先级：`rank: 1` → 有下辖（`kids > 0`）→ `first_ch` 更早 → `place.id` 稳定排序；配不出图的地点（山脉、谷这类）不占名额；
- 自动配图优先读 `places[].type`：从 manifest 里同 `place_type` 的素材池按地点 id 哈希固定选一张（同一地点刷新/重建不换图）；没有 `type` 或该类型暂无素材时回退旧的地名正则规则；
- 没有楼的地点用几何符号表达类型，大小只看 `rank`，颜色只表达分支（陆/海/界面）或势力：方 = 城/镇/村，三角 = 宗门/殿/观，菱 = 秘境/洞府/遗迹，圆 = 岛/礁，点 = 普通地点；
- 有下辖的 L3 根带一个写数量的角标，提示点开还有局部图；
- 以嵌套 L3 为端点的路线，在主图上落到最近的可见祖先地标，不整条消失。

**`places[].attrs.mainStamp: true`** 把一个嵌套 L3 或 L4 强制提上主图，当作 L3 根地标对待。例外多了主图又会变密，`atlas_map.py audit` 会提示。

**尺寸与足迹不是一回事**。渲染宽度：`attach` 到节点的 stamp 世界宽 = `w` × 1.4（`ATLAS_STAMP_SCALE`），自动配图再乘 `rank` 系数（rank1 ×1.1、rank3 ×0.85）与 L4 ×0.62；显式条目只乘 1.4。屏幕宽 = 世界宽 × 当前横向缩放（`mapView.kx`），所以宽画布下 stamp 不会随 W 膨胀。碰撞避让足迹估算为 `{w + 0.3, w × 3.03 × H/W + 0.9}`（100×100 时即 w×3.03+0.9），与素材真实宽高比无关，只用于判断会不会压住别人。

**固定底形、局部鼓包与 L2 区块**：

- 固定底形来自 `map_layout.regions`：L1 的 `polygon` / `parts` 原样使用（无 `parts` 的手写面走向外圆角）；没有固定底形的 L1 不会自动补面，需先跑 `atlas_map.py organic` / `regen` 生成。岛链与海湾由区域字段 `regions[].islands` / `regions[].bays` 显式开启（所有 level 缺省关闭，不写就不生成），`--islands` / `--bays on/off` 可强制覆盖。
- 局部鼓包：节点落在底形（含离岸小岛）外时，只在节点方向生成平顶余弦窗鼓包（平顶 0.06 rad、半宽 0.32 rad、节点外留 0.9 余量），未受影响的底形顶点与岛链保持不变；节点回到/拖进底形内恢复底形；不限制拖动距离。渲染、编辑器、重叠、包含与审计共用有效边界。
- L2 区块与 L1 同源：只要 L2 子树内有坐标节点（含叶子 L2 自身节点在 `nodes` 中），`atlas_map.py organic` / `regen` 就生成固定有机底形并落盘（`id = r_<地点后缀>`、`layer = L2 地点 id`），不再要求 L2 有子地点；子树内完全无坐标节点的空壳不补壳；**180 点，岛链与海湾缺省关闭**（`regions[].islands` / `bays` 可显式开启），底形点集为子树节点 + stamp 外框四角，尺寸沿用 L1 参数（外扩 2.4、噪声 2.2–6.8）。L2 的 `layer` 指向自身 L2 地点，不是地图层，不进层下拉；该 L2 节点仍保留在 `nodes` 中作为底形/路线/势力面定位点，渲染时按区域入口由区块面与区域名承载（不画几何小点与重复节点名，显式 attach 的 stamp 仍画）。非 `--all` 生成底形时，本次新补壳区块若覆盖同父其他分支外部节点，就近局部推开该外部节点（不整图重排）。
- 嵌套 L2（国下挂州）先父后子生成，子区块由 `contain_poly` 缩进父区块；同 level 区块由 regen 分格 + 多轮互相收边避免重叠，残留重叠由审计 warning 提示。前端不再派生 L2 像素场：没有落盘 L2 区块的旧数据不画 L2 面（重跑 `atlas_map.py regen` 补齐）。
- L2 底形尺寸沿用 L1 参数（外扩 2.4、噪声 2.2–6.8、含 stamp 外框四角），半径下限 2.5（直径约 5 世界单位；L1 仍 4.0 / 最小 8×8）。`regen` 给 L2 预留的排布空间按子树节点数与 stamp 外框面积估算：`r = clamp(1.8 + 0.8√n + 0.35√Σfp, 1.8, 8)`，纵向倍率按画布折算 `max(1, 3×100/W)`；`atlas.regionRadius` 已下线（旧数据残留该字段忽略）。

#### 局部图（detailView）

```json
"detailView": { "enabled": true, "mode": "pixel-field", "stamps": false, "grid": 120, "maxDepth": 4 }
```

| 字段         | 规则                                                                     |
| ----------- | ---------------------------------------------------------------------- |
| `enabled`   | 默认 `true`；`false` 时主图节点一律打开右侧的地点详情面板，不开局部图                |
| `mode`      | `pixel-field`（默认）或 `list`（只列子地点，不画分区）                        |
| `stamps`    | 只认 `false`：局部图不加载任何 stamp 素材，写 `true` 审计会提示不生效             |
| `grid`      | 像素场网格，48–240 的整数，默认 120                                          |
| `maxDepth`  | 进入抽屉后还能继续下钻几层，1–4 的整数，默认 4；L4 本来就不提供下钻                |

- 触发：主图上有下辖的 L3 根点开是局部图抽屉；其余节点点开是地点详情，两者共用同一个抽屉壳（桌面在右侧、手机在底部，不遮住工具栏）。`detailView.enabled: false` 时都走右侧面板。
- 范围：只画这个容器的**直接子地点**，不混入兄弟/祖先。
- 定位：子地点在 `map_layout.nodes` 里有坐标就按坐标（保留它们在主图上的相对方位），没有坐标的进「未定位」列表；一个坐标都没有时按数量均匀分区（只表达隶属，不表达方位，界面会说明）；没有子地点、只有一个子地点，或 `mode: list` 时退回列表，不画伪分区。
- 地盘：像素场在父级轮廓内瓜分，同父区域严格互斥；核的权重看 `rank`，`attrs.extent`（正数）可顶替。
- 下钻：嵌套 L3 有下辖还能继续展开，L4 只打开详情；面包屑里还能展开的祖先可以直接跳到它的局部图。
- 截断：遵守 `cutoff_ch` 与 `time_slices`，未来子地点不出现；一个都不剩时显示「当前进度没有可见的子地点」，不画空图。
- 键盘：`Tab` 在子地点间移动，`Enter` 展开，`Backspace` 返回上一层，`Esc` 关闭；手机按住抽屉头部下滑关闭。

#### 位图资源与内联约定（asset）

示意 2D 的网页素材平铺在 atlas-kit 目录下（`resource_*.webp`），直接消费 webp，不再经过构建转换：

- 素材集合以 `atlas-kit/manifest.json` 的 `web` 标记为准；
- 素材文件名固定为 `resource_<asset id>.webp`（例如 id `geo_l3_market_01` → `resource_geo_l3_market_01.webp`），新增素材按此规则命名；
- 仓库里的 60-map-surface 模块（安装包中已合并进 `template/viewer.js`）按类别引用这些 webp；缺图时构建失败；
- `atlas-kit/manifest.json` 是素材路径与 id 的唯一来源：`web: true` 的条目随包分发；构建时解析成 `_assets` 注入页面，代码不写死路径或 asset id。

**内联机制**：渲染代码不写素材路径与 id；构建时读取 `atlas-kit/manifest.json` 的 `web` 条目，把对应素材解析成 `data:` URI（inline）或相对路径（link），注入页面数据 `_assets`。构建日志打印实际张数与体积。

**体积**：以 `atlas-kit/manifest.json` 的 `web` 条数和构建日志为准；文档不写固定张数或体积。

**缺失行为**：`map_layout` 缺失时不报错，2D 视图显示「未提供示意坐标，已回退拓扑视图」并给切换按钮。`atlas` 缺失时用默认纸面、自动题签、代码罗盘。

#### 示意坐标 ≠ 证据坐标（含纸面免责）

- `map_layout` 的坐标是**人工/自动近似摆放**，用于叙事导航，**不是原文方位证据**；只有 `spatial_relations` 里的 `direction` / `distance` 才是原文方位证据。
- **生成在画布内，显示与编排不受限**：生成阶段（含 `seed`）初始坐标写在 `0–W / 0–H` 内，`bounded` 下越界会被 audit/validate 拦下；编排把节点/区块拖出画布后导出自动写入 `canvasMode: "free"`，取景按「画布 ∪ 内容包围盒」适配、派生区域面随内容范围扩展，`apply-layout` 与校验不再按画布拦截。非紧凑舞台下宽画布（如 `[240,100]`）100% 仍是整张画布按舞台横纵比例适配；紧凑舞台（视口宽 ≤800px 或高 ≤560px）下示意 2D 统一 `kx=ky` 等比适配、舞台高度按画布宽高比自适应（受视口高度上限约束），不再用 `min-height: 460px` 拉竖框。移动端支持双指捏合缩放与单指平移（缩放限幅 35%–600%，与工具栏同一入口）。
- 示意 2D 不受“无证据不得摆方位”约束：可以只尊重 `places.parent` 包含关系；原文没写方位时允许随机/自动摆放，但必须做碰撞避让，不得压住建筑 stamp、题签和其他节点标签。随机坐标仍不是证据。
- 节点若在 `spatial_relations` 里存在 `kind ∈ {direction, distance}` 且以它为端点 → 徽标 `有原文方位证据`；其余节点 → 徽标 `近似摆放`。
- 示意坐标不写回 `places`，不进证据方位/拓扑的约束求解；不得渲染成证据坐标，不得显示比例尺/经纬网。
- 纸面上的山、海、建筑是**视觉底件**，不表达真实地理；`map_layout` 整体仍是人工示意坐标（非经纬度、非证据）。界面免责小印 `示意舆图 · 方位与比例非精确` 常在。

### validate 地图规则

规则标签「地图」。规则类别如下（error/warning 具体条数以 `validate.py` 实际实现为准）：

- **error 类别**：`mode` 非 `schematic`；`canvas` 非 `[W,H]`（20–1000）；`note` 超长或缺「非经纬度/示意」字样；`regions` / `nodes` 条目非对象；`regions[].id` 缺 `r_` 前缀或重复；`shape` 不在 `land/sea/void`；`layer` 指向不存在的 `places` id；`polygon` 不足 3 点或越出 0–W / 0–H；`nodes[].place` 不存在或重复；`x` / `y` 越出 0–W / 0–H；`terrain` 内 `ridges` / `rivers` 折点不足或越界、`lakes.polygon` 不足 3 点、`region` 指向不存在的 region id；`routes[].s` / `t` 不存在，`kind` 不在 `portal/travel_path/road/river`，`curve` 控制点越出画布；`atlas.title` / `atlas.seal` / `atlas.markers` / `atlas.stamps` 条目非对象、`seal.ch` 非单字、`asset` 不在 manifest 的 web 资产、`attach` 指向不存在节点、`stamps[].x/y` 无 `attach` 时缺失或越界。
- **warning 类别**：`label_at` 坐标越界或格式异常；`rank` / `label` 取值非法。`terrain` 缺失不触发回退告警。

### validate 空间规则

规则标签「空间」。必须报 error：

1. `spatial_relations` 存在时必须是 list；条目必须是对象。
2. `id` 前缀 `sr_`、唯一。
3. `s` / `t` 不是已有地点 id，或 `s == t`。
4. `kind` 不在枚举内；`direction` 的 value 不在方位词表内。
5. `confidence` 不在 `high/medium/low`。
6. `first_ch` 非 1..chapters 的整数。
7. `evidence` 不是对象，或 `evidence.ch` 越界/非整数，或 `evidence.quote` 为空/超过 120 字/含换行。
8. `value` 为空或超过 40 字。

报 warning：

1. `evidence.ch` 与 `first_ch` 不一致（`证据章 220 与 first_ch 144 不一致`）。
2. 层内 direction+distance 约束数为 1–2（`该层仅 N 条方向/距离约束，M2 会回退`）。
3. 书目录下有 `chapters/` 时，`evidence.quote` 在 `evidence.ch` 那章原文里找不到（去空白后不包含）。

同一记录的多项 error 会合并成一条（以记录为一条，列出该条的全部问题）；warning 仍逐项保留。`atlas_map.py audit` 与 `validate.py` 共用同一份空间关系校验规则（audit 不读 `chapters/`，跳过第 3 条原文比对 warning）。

### spatial.json（书目录下的可选输入文件）

每本书目录下可有 `spatial.json`，结构含 `meta` / `places` / `spatial_relations`，以及可选的 `map_layout`：

```json
{ "meta": { "note": "人工证据化整理" },
  "places": [ { "id": "p_yuanwuguo", "name": "元武国", "parent": null, "desc": "...", "first_ch": 144, "attrs": {} } ],
  "spatial_relations": [ ... ],
  "map_layout": { ... } }
```

merge 行为：

- `places` 里 atlas 没有的 id 追加进 `atlas/places.json`（已存在则报冲突并跳过）；
- `spatial_relations` 原样写入 `atlas/spatial.json`（并校验两端 id）；
- `map_layout` 原样写入 `atlas/spatial.json`（并校验其中引用的 `places` id）；编排器导出的最终坐标可用 `atlas_map.py apply-layout` 校验后原子写回源 `spatial.json` 与 `atlas/spatial.json`；
- 没有源 `spatial.json` 时，`atlas/spatial.json` 的 `spatial_relations` 为 `[]`；`map_layout` 缺失时 2D 回退拓扑，不算错误。

### 禁忌

- 不把自动布局或示意坐标写回 `places`，也不把它们当成事实坐标展示。
- 不把「旁边」「不远处」「一天路程」折算成里数或像素距离。
- 不给 `spatial_relations` 编方位；没有原文句子就不写、不进证据方位。示意 2D 可以随机摆放无证据地点，但随机坐标不是证据。
- 不把 `map_layout` 示意坐标当证据坐标；不显示比例尺/经纬网，罗盘只作装饰。空图上不存在任何地形，不得补成原文没有的山脉、河流、海岸轮廓；`terrain` 是装饰性示意，只在数据显式给出时绘制，不得按原文没有的地形补骨架或把它当原文地理。
- 生成阶段仍应把初始坐标写在 `0–W / 0–H` 画布内；只有编排结果（`canvasMode: "free"`）才允许越界，不要手写 `free` 绕过生成约束。

<!-- BEGIN spatial-contract -->
### 契约速查（由 `novel_atlas/map/contracts.py` 生成）

**`spatial_relations[]` 字段**

| 字段 | 类型 / 约束 | 必填 |
|---|---|---|
| `id` | string，`sr_` 前缀，全局唯一 | 必填 |
| `s / t` | 已有 `places` id，`s != t` | 必填 |
| `kind` | `direction` / `distance` / `contain` / `adjacent` / `portal` / `travel_path` / `road` / `river` / `separated_by` / `in_between` | 必填 |
| `value` | string，非空，≤40 字；direction 限方位枚举 | 必填 |
| `confidence` | `high` / `medium` / `low` | 必填 |
| `first_ch` | 1..`meta.chapters` 的整数 | 必填 |
| `evidence` | `{ch, quote}`；`ch` 同 first_ch 范围，`quote` 非空、≤120 字、不含换行 | 必填 |
| `note` | string，≤60 字 | 可选 |

**`map_layout` 枚举与范围**

| 契约项 | 允许值 / 约束 | 默认 |
|---|---|---|
| `map_layout.mode` | 固定 `schematic` | — |
| `map_layout.canvas` | `[W,H]` 两个数字，各在 `20–1000`；`bounded` 坐标范围 `0–W / 0–H`（默认 `[100, 100]`，旧数据不变） | `[100, 100]` |
| `map_layout.canvasMode` | `bounded` / `free`；`free` 时坐标允许超出 `0–W / 0–H`（只要求有限数字），编排导出越界时自动写入 | `bounded` |
| `map_layout.note` | ≤120 字，含「示意」或「非经纬度」 | — |
| `regions[].shape` | `land` / `sea` / `void` | — |
| `regions[].layer` | 已有 `places` id，且仅 L1/L2 | — |
| `regions[].polygon` | 可选；缺省且 `layer` 可解析到 L1/L2 时 warning、由 `atlas_map.py regen` 生成，否则 error；已写时 ≥3 个 `[x,y]`（bounded 0–W / 0–H） | — |
| `regions[].parts` | 可选；非空数组，每项 `{polygon: ≥3 个 [x,y]}`，表示主岛+离岸小岛多片边界；有 parts 时渲染、重叠与包含检测按并集计算 | — |
| `regions[].islands` | 可选布尔；`atlas_map.py organic` / `regen` 生成底形时是否带岛链（`parts` 中主岛之外的小岛）；未写默认 `false`（所有 level 都需显式开启）；`--islands on/off` 可覆盖 | `false` |
| `regions[].bays` | 可选布尔；`atlas_map.py organic` / `regen` 生成底形时是否挖海湾；未写默认 `false`（所有 level 都需显式开启）；`--bays on/off` 可覆盖 | `false` |
| `political_regions[].polygon` / `label_at` | 可选；`places` 或其子树有节点时缺省 warning、由 `atlas_map.py regen` 生成（并入 `places` 行政子树拥有的 `regions` 区块面及子树中主图可见的成员节点核心，不含 stamp 外框；生成外部非下属 L1/L2 区块与节点排斥的单环 180 点凹轮廓，约束在承载区块内，`label_at` 取多边形内部代表点；嵌套 L3/L4 等主图隐藏成员不撑轮廓，仍参与软避让），否则 error；已写时 ≥3 个 `[x,y]` | — |
| `terrain.ridges/rivers[].points`、`lakes[].polygon` | 可选；缺省 warning、由 `atlas_map.py regen` 生成；已写时校验点数与坐标 | — |
| 自由 `atlas.stamps[].x/y` | 无 `attach` 时与 `layer` 二选一；只有 `layer` 缺省 warning、由 `atlas_map.py regen` 生成；都没有 error | — |
| `routes[].kind` | `portal` / `travel_path` / `road` / `river` | — |
| `terrain` 子键 | `ridges` / `rivers` / `lakes` | — |
| `atlas.markers` 值 | `city` / `sect` / `secret` / `danger` / `place` / `none` | — |
| `atlas.stampPolicy` | `all` / `landmarks` / `containers` / `none` | `landmarks` |
| `atlas.maxPerRegion` | 非负整数 | `2` |
| `atlas.regionPadding` | 非负数 | `0.8` |
| `atlas.stamps[].w` | `(0,100]` 世界 x 单位（相对 100 宽基准；attach 后世界宽 = w×1.4，占画布宽 = w×1.4/W×100%）；attach 建筑/景物建议 3–5.5，> 6 审计提示偏大；建筑类 stamp（`geo_l3_market_01` / `geo_l3_town_01` / `geo_l4_grand_hall_01`）默认 2.25 | terrain 14 / water 10 / architecture 2.25 / vegetation 6 / stamp 4.5 |
| 区块固定底形与局部鼓包 | `regions[].polygon/parts` 为固定有机底形；运行时节点落在底形（含离岸小岛）外时，只在节点方向生成平顶余弦窗鼓包（平顶 0.06 rad、半宽 0.32 rad、节点外留 0.9 余量，1° 步长重采样受影响弧段），未受影响的底形顶点与岛链保持不变；节点回到/拖进底形内恢复底形，不限制拖动距离；渲染、编辑、重叠、包含、避让与审计共用有效边界 | — |
| `atlas_map.py organic` / `regen` 底形生成 | 为子树内有坐标节点的 L1 与所有 L2 地点（含无子地点的叶子 L2）补齐固定底形（缺区域自动补壳；子树内完全无坐标节点的空壳不补壳）：子树节点凸包 + 径向多频噪声 + 海湾 + 离岸小岛，主岛避让其他 L1 底形/节点安全区与同父其他分支节点、同 level 区块互收边；`organic` 只生成底形（可用 `--regions` 指定区块），本次新补壳区块若覆盖外部冲突节点（同父其他分支），就近局部推开该外部节点；种子默认由 region id 派生，`--seed` 传盐值换形状；覆盖 `regions[].polygon` 并写 `regions[].parts`，不保留 `source_polygon`；`regen` 按 places.parent 成簇重排整图（节点/区块/地形/路线/标签，为所有 L2 区块预留排点安全区，补齐缺省几何，写回两份 spatial 并重建页面） | — |
| `atlas_map.py skeleton` | 从 places 生成完整节点骨架（跳过 virtual 与有下辖 L1）；已有 map_layout 时增量对齐 nodes：已有节点条目原样保留、缺的补位、地点已消失的删掉，regions 与其余字段不动；`--fresh` 全量重建；默认预览，`--apply` 写入 | — |
| `atlas_map.py spatial-sync` | 以书根 spatial.json 为唯一编辑源，校验后写回 atlas/spatial.json 与 manifest；失败不改文件；`--build` 重建页面 | — |
| 地点覆盖检查 | 非 virtual 地点既不在 nodes 也不在 `regions[].layer`（有下辖 L1 除外）时给一条汇总 warning，不阻断 | — |
| 同 level 区块重叠判定 | 同一 `level` 的区块（固定底形 + 节点局部鼓包后的有效边界）采样求交；交集面积 ≥ 较小块 0.5% 时审计 warning（占较小块比例） | — |
| 节点所属区块边界判定 | 节点最终渲染位置（配图避让、L4 收拢、画布夹取后）应落在所属最深区块的有效边界（固定底形 + 局部鼓包）内；不在时审计 warning、编排检查器提示 | — |
| 区块与地点避让 | 区块只覆盖归属地点子树内的节点；有机底形避让同父其他分支节点（1 世界单位安全区），regen 排点给所有 L2 区块（含叶子 L2）留安全区；审计对固定底形区块覆盖同父其他分支节点给 warning | — |
| L1 固定底形最小宽高 | L1 区块底形包围盒不足 8×8 时，生成带固定种子噪声的椭圆有机外轮廓归一化到最小宽高，再与原多边形取凸包 | — |
| `atlas.detailView.mode` | `pixel-field` / `list` | `pixel-field` |
| `atlas.detailView.grid` | 48–240 的整数 | `120` |

方位枚举：`north_of` / `south_of` / `east_of` / `west_of` / `northeast_of` / `northwest_of` / `southeast_of` / `southwest_of`。
<!-- END spatial-contract -->
