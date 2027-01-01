# 网页地图契约

合并后的数据对象里，顶层的 `map_layout` 是地图唯一的数据源；落盘位置是 `atlas/spatial.json`，源头是书目录下的 `spatial.json`（唯一编辑源，不手改 `atlas/spatial.json`）。网页只读这一块，不读图片里的文字。

写回统一走脚本：`atlas_map.py skeleton` / `spatial-sync` / `apply-layout` 与 `atlas_map.py regen`。`regions[].polygon`、`political_regions[].polygon`、`terrain` 的 `points`/`polygon`、自由 `atlas.stamps[].x/y` 可省略（缺省给 warning，由 `atlas_map.py regen` 生成；写了的仍按下文校验）。其中 `political_regions[].polygon` 并入 `places` 行政子树拥有的 `regions` 区块面及子树中主图可见的成员节点核心（嵌套 L3/L4 等隐藏成员不撑轮廓，不含 stamp 外框），生成排斥外部非下属 L1/L2 区块与节点的单环凹轮廓（软避 L3/L4、承载区块约束、180 点），展示仍为半透明填充 + 虚线描边。

## 顶层

| 字段        | 类型          | 规则                         |
| --------- | ----------- | -------------------------- |
| `mode`    | string      | 固定 `"schematic"`           |
| `canvas`  | `[W,H]` | 两个数字（20–1000，默认 `[100,100]`）；`bounded` 范围 0–W / 0–H，原点左上 |
| `canvasMode` | string   | 可选，`"bounded"`（默认，坐标 0–W / 0–H）/ `"free"`（编排拖出画布后自动写入，只要求有限数字，取景与派生区域面随内容扩展） |
| `note`    | string      | ≤120 字，必须含“示意”或“非经纬度”（只写“叙事导航”会告警、不阻断构建） |
| `regions` | array       | 地图的大色块，1–3 个               |
| `nodes`   | array       | 地点节点，必须有真实 `places` id     |
| `terrain` | object      | 山脊、河流、湖泊、小岛                |
| `routes`  | array       | 路线/航路/传送门                  |
| `atlas`   | object      | 题签、印章、标记、景物、配色             |

## regions

```json
{
  "id": "r_yueguo",
  "name": "越国",
  "shape": "land",
  "layer": "p_yueguo",
  "label_at": [18, 68],
  "polygon": [[5,8],[62,10],[66,34],[62,56],[8,76]]
}
```

- `id`：必填，`r_` 开头、区内唯一。
- `name`：必填，区域名（渲染在固定锚点或区域面视觉中心，放不下就隐藏、不换位；缺失时审计报错）。
- `shape`：`land` / `sea` / `void`。`sea` 与 `void` 是明显主体；`land` 只做极淡水洗，不画粗边。
- `layer`：点击层切换后，这个区域只在对应层显示；可为 `null`（全层显示）。只接受 **L1/L2** 的地点 id——`layer` 指层归属，不是包含关系；指向 L3+ 的区域不会渲染，`atlas_map.py audit` 直接报 error（要画某个城的面，请指向它的 L1/L2 祖先，或用 `nodes` / `stamps` 表达）。
- `polygon`：可选。缺省且 `layer` 可解析到 L1/L2 时由 `atlas_map.py regen` 生成（warning）；已写时 ≥3 个 `[x,y]`（bounded 时 0–W / 0–H）。固定有机底形由 `atlas_map.py organic` / `regen` 写入主岛 `polygon` 与 `parts`（主岛 + 离岸小岛多片 `{polygon}`）；运行时节点落在底形（含小岛）外时，只在节点方向生成平顶余弦窗局部鼓包（平顶 0.06 rad、半宽 0.32 rad、节点外留 0.9 余量），未受影响的底形顶点与岛链不变，节点拖回底形内恢复底形，不限制拖动距离。同一 `level` 且无祖先/后代关系的区块有效边界（固定底形 + 局部鼓包）重叠面积 ≥ 较小块 0.5% 时 `atlas_map.py audit` 给 warning（占较小块比例；编辑器检查器也会实时显示选中区块的范围/大小/中心/面积与同 level 重叠）。`layer` 指向父层、`name` 指向层内子地点的子区域（如南疆层里的青茅山）按子地点 level 算，不与父区块比较。节点最终渲染位置不在所属最深区块有效边界内时，审计同样给 warning，编排检查器选中该节点时显示「不在所属区块边界内」提示。
- `islands` / `bays`：可选布尔，`atlas_map.py organic` / `regen` 生成固定有机底形时是否带离岸岛链 / 挖海湾；**所有 level 缺省都关闭**，由 AI 读原文后显式写 `true`（如群岛海域写 `islands: true, bays: true`，内陆/秘境不写）；`--islands` / `--bays on/off` 可强制全部目标开关。
- `label_at`：可选的固定锚点，不随视口挪位，仅 L1 生效；未给出时区域名取区域面的视觉中心。区域名只定一个位置：固定位与别的文字冲突、或缩放到放不下时直接隐藏，不换位、不做逐帧避让。
- 区域 `layer` 指向的入口节点只用于层归属，不再单独画点；区域面本身就是一级地区。

## nodes

```json
{ "place": "p_qingyunshan", "x": 31, "y": 31, "layer": "p_dongyu", "rank": 1, "label": true }
```

- `place`：必须出现在 `data.places`，且一个 place 只出现一次。
- `rank`：`1` 始终显示标签；`2` 在约 1.25× 以上出现；`3` 更深。
- `label: false`：不显示文字，但仍画标记；适合纯装饰节点。
- `layer`：该节点属于哪个层；层过滤时节点和 attach 建筑一起隐藏。

## terrain

| 字段       | 形状                                         |
| -------- | ------------------------------------------ |
| `ridges` | `{points:[[x,y]...], width, region, name}` |
| `rivers` | 同上，`width` 是线宽                             |
| `lakes`  | `{polygon:[[x,y]...], region}`             |

`ridges/rivers` 的 `points`、`lakes` 的 `polygon` 可省略：审计给 warning，由 `atlas_map.py regen` 生成；写了仍校验。

`terrain` 只表达氛围和叙事方位，不是精确地形测绘。

## routes

```json
{ "s": "p_jishiji", "t": "p_qingyunshan", "kind": "travel_path", "curve": [[21,48],[24,43],[28,38]], "label": "山路" }
```

- `s` / `t`：必须是 `places` id。
- `id`：可选；`map_layout.time_slices[].routes` 用它引用这条路线，不写 id 时该切片只能按节点可见性过滤。
- `kind`：`portal` / `travel_path` / `road` / `river`。
- `curve`：可选控制点，渲染时 Catmull-Rom 平滑；不表示可测量距离。

## atlas

| 字段              | 类型           | 说明                                                                     |
| --------------- | ------------ | ---------------------------------------------------------------------- |
| `title`         | object       | `{text,x,y,size,direction:"vertical" 或 "horizontal",sealCh}`           |
| `seal`          | object       | `{ch,x,y,size,angle}`；`ch` 必须单字；省略 `x/y` 自动落在题签下方                      |
| `compass`       | object/false | `{x,y,size,opacity}`；`false` 关闭                                        |
| `disclaimer`    | object       | `{text,x,y}`；建议“示意舆图 · 方位与比例非精确”                                       |
| `titleByLayer`  | object       | `{layer_id: {text,sealCh,...}}`；切层时替换题签                                |
| `stamps`        | array        | manifest 中 web 资产的摆放                                                   |
| `stampPolicy`   | string       | 主图自动配楼的范围：`landmarks`（默认）/ `all` / `containers` / `none`；见下「主图双尺度」     |
| `maxPerRegion`  | int          | 同一 L2 下自动 + 显式的 L3 根 stamp 合计上限，默认 2                             |
| `regionPadding` | number       | 父级面并进子级面后的外扩量                                                     |
| `detailView`    | object       | `{enabled, mode, stamps, grid, maxDepth}`，局部图抽屉                             |
| `seaTexture`    | bool         | 默认 `false`，代码画海面；`true` 叠 `water_sea_01` 纹理                            |
| `terrainStamps` | bool         | 默认山脊用 `terrain_ridge_01` webp；`false` 回退代码墨线                          |
| `palette`       | object       | 可覆盖颜色 token                                                            |

`titleByLayer` 的 key 必须是当前 `regions[].layer` 或 `nodes[].layer` 的真实层 id。切到 `p_luanxinghai` 时题签可以变成“乱星海舆图 / 乱”。

## stamps

```json
{ "asset": "arch_sect_gate_01", "attach": "p_qingyunshan", "w": 5.0, "opacity": 0.86, "markerOffset": 3.0 }
```

| 字段             | 规则                                           |
| -------------- | -------------------------------------------- |
| `asset`        | 必须是 manifest 中 `web: true` 的资产 id            |
| `attach`       | 可选；有则跟随节点；节点必须存在且有 `nodes` 项                 |
| `x` / `y`      | 无 `attach` 时与 `layer` 二选一：有 `x/y` 按原值（bounded 时 0–W / 0–H）；只有 `layer` 缺省 warning、由 `atlas_map.py regen` 生成；都没有 error |
| `w`            | 世界 x 单位（相对 100 宽基准；屏幕宽 = 世界宽 × 横向缩放），默认按类型：地形 14 / 水 10 / 建筑 2.25 / 植被 6 / 景物 4.5；建筑类景物（`geo_l4_grand_hall_01`、`geo_l3_market_01`、`geo_l3_town_01`）默认 2.25；`attach` 到节点时实际宽度 = `w` × 1.4，建筑/景物建议 3–5.5（> 6 审计提示偏大）；自动配图再乘 rank/L4 系数 |
| `opacity`      | 0–1，默认 0.86                                  |
| `rotation`     | 角度（度），正值为顺时针                                 |
| `flip`         | 布尔，水平翻转                                      |
| `anchor`       | `"center"` 用中心；否则用资产 pivot（默认 `[0.5,0.875]`） |
| `markerOffset` | 建筑类 stamp 把节点标记往下推的距离，避免建筑压住标记               |
| `order`        | 绘制顺序，小的先画                                    |
| `offsetY`      | 仅 `attach` 时有效，相对节点的纵向偏移                     |
| `layer`        | 无 `attach` 时按层过滤；有 `attach` 时以节点层为准          |

**隐藏层规则**：节点被当前层过滤时，`attach` 的 stamp 直接不画，绝不落到画布中心。

**显式优先规则**：`attach` 的条目任何 level 都画，不受 `stampPolicy` 约束；所以显式给 L4 / 嵌套 L3 配图时审计只警告、不拦截，楼会照画。

**按地点类型自动选图**：没有显式条目的地点，自动配图先读 `places[].type`（`city` / `town` / `village` / `market` / `sect` / `cave` / `pass` / `island` / `mountain` / `water`），从 manifest 同 `place_type` 的素材池里按地点 id 确定性哈希挑一张；默认宽度按类型 3.2–4.2，再乘 rank / L4 系数。没有 `type` 时回退按地名正则选图。

## 主图双尺度

主图与局部图各回答一个问题，渲染侧的分工是固定的（取值与审计见 [schema-spatial.md](schema-spatial.md)）：

- 主图：L1 底形 + L2 区域面 + **L3 根**地标的 stamp；其余地点是几何符号。
- `stampPolicy: all` 是完整回退，主图保持双尺度之前的全部行为。
- 没有 stamp 的地点：方 = 城/镇/村，三角 = 宗门/殿/观，菱 = 秘境/洞府/遗迹，圆 = 岛/礁，点 = 普通地点；大小只看 `rank`，颜色只表达分支或势力。
- L2 区块与 L1 同源：子树内有坐标节点即由 `atlas_map.py organic` / `regen` 生成固定有机底形（含无子地点的叶子 L2，不再要求有子地点；子树内完全无坐标节点不补壳；180 点、`r_<地名后缀>`、`layer` 指向自身 L2；岛链与海湾缺省关闭，`regions[].islands` / `bays` 可显式开启）并落盘在 `regions[]`；尺寸随子树节点与素材外框（半径下限 2.5），不再由前端像素场派生；`regen` 预留按 `r = clamp(1.8 + 0.8√n + 0.35√Σfp, 1.8, 8)` 与画布折算倍率估算。所有 L2 因此都命中区域入口（`regionLayerIds`）：渲染由区块面 + 区域名承载，不画几何小点、节点标签或自动配图；`nodes` 中该 L2 节点坐标保留（供底形、路线、势力面定位），显式 attach 的 stamp 仍画。
- 局部图抽屉只读 `places.parent` 与 `map_layout.nodes` 的坐标，不请求 `_assets` 里的任何素材。

## 网页资产

资产清单见 `atlas-kit/manifest.json`，代码只按 `web/type/role/place_type` 取用；`type` 是素材类别（terrain / water / architecture / stamp / base / support），`place_type` 是地点语义类型，只有可摆放素材才有。

## 颜色 token

| token    | 默认        |
| -------- | --------- |
| `ink`    | `#3B332A` |
| `accent` | `#A66A45` |
| `seal`   | `#A93828` |
| `paper`  | `#E8DCC5` |
| `water`  | `#6E8E96` |
| `route`  | `#8A7254` |

## 示意 2D 的摆放边界

- `map_layout` 只表达 `places.parent` 的包含关系；原文没写方位时，节点可以随机/自动摆放，不必留空。
- 随机摆放必须做碰撞避让，不得压住建筑 stamp、题签或其他节点标签；同一份数据用固定种子，避免刷新跳位。
- 随机坐标不是原文方位证据：不写回 `places`，不显示比例尺/经纬网，罗盘只作装饰。
- 势力面 `political_regions` 落盘 `polygon` 为固定底形：整块在拖动子树内（`layer`/`layers` 或全部 `places` 在子树内）时底形与 `label_at` 刚性平移；部分下属移动时底形不动，有效轮廓按「底形 + 局部鼓包」由主图可见的下属节点中心与下属地理区块面顶点实时重算（隐藏的嵌套 L3/L4 不参与）（与地理区块同常数，全局建模生效，只向外扩、不为非成员内挖）。导出 / 快照 / `apply-layout` 存底形与最终位置，页面加载与建模时按同一规则求有效轮廓。
- 示意 2D 取景比例：非紧凑舞台 100% 按 `舞台宽/W`、`舞台高/H` 铺满舞台；紧凑舞台（视口宽 `≤800px` 或高 `≤560px`）改为 `kx=ky` 严格等比适配并在框内居中，舞台高度随画布比例自适应。移动端双指捏合缩放与滚轮共用 `zoomMapBy`（相对 100% 限幅 35%–600%）。

## 不要写进数据的东西

- 固定题签字样、固定印章字、固定路线文字：这些必须来自 `atlas.title` / `atlas.seal` / `routes[].label`。
- 某一本小说的专名：只放世界数据，不放 `viewer.js`。
- 精确经纬度、真实比例尺、真实海岸线：示意地图不承担这些。


## link 形态的按域加载

`build.py --delivery link` 不再生成单个 `data.js`，而是按域拆开：

- `atlas-web/core.js` 只放 `meta` / `volumes` / `realms` / `knowledge` 与构建期算好的计数，
  并置 `window.ATLAS_LAZY = true`；书声明了图鉴时 `collections` 声明元数据也放 core
  （首屏要据此显示卷目与首页入口）；
- `atlas-web/*.js` 是按域生成的包装，形如
  `window.ATLAS_SLICES.entities = [...]`；无图鉴声明的书不生成 `collections.js`；
- `index.html` 首屏只引 `atlas-web/manifest.js` 与 `atlas-web/core.js`，点击标签时由
  `setView()` 注入缺失的域，加载完成后用 `rebuildIndexes()` 重建索引再渲染；
- 视图所需域是固定表：图谱 `entities + relations`，百科 `entities + places + concepts`，
  地点志 `entities + places`，地图 `entities + places + spatial`，
  版图 `entities + relations + places + spatial`，节奏 `chapters`，
  境界 `entities + relations`，伏笔 `foreshadows + entities + chapters`；
  图鉴（仅声明了 `collections.json` 的书）`entities + concepts`；
  搜索首次使用时加载全部域。

`single` / `assets` 形态仍内嵌全量数据，双击即可用，不受此契约影响。

## 实体按进度简介与「生平」可选功能（`entity_briefs`）

- 数据面：`atlas/entity_briefs.json` 含检查点（`entity` 可指向 entities / places / concepts；首现检查点由分析期 `out/briefs-NN.json` 经 merge 汇总，50 章检查点由 `brief.py` 写入）及末尾的 `{entity, desc}` profile 记录；书根 `entity_briefs.json` 的 profile 记录由 `merge.py` 同时覆盖写入 `entities[].desc` 并带进页面切片，供投影按最后检查点门槛放行完整版简介。有 `out/briefs-NN.json` 时 merge 同时把首现检查点合并写回书根（保留 profile 与已有检查点）。

- 切片：`entity_briefs` 是可选切片（结构见 `schema.md`），link 形态由 `_write_lazy_web` 按通用规则生成 `atlas-web/entity_briefs.js` 并记入 manifest；单文件 / `assets` 随 data 内嵌。`entity_mentions` 属于 `store.NON_WEB_SLICES`，link 不生成对应 `atlas-web/*.js`、manifest 不记，内嵌形态也不放进 `window.ATLAS_DATA`。
- 功能注入：仅当 `data["entity_briefs"]` 非空时，`build.py` 把 `"entitybriefs"` 放进 `features`，由 `load_css_source` 追加 `template/entitybriefs.feature.css`、由 `load_viewer_source` 注入 `template/86-entitybriefs.feature.js`（skill 合并版 `viewer.js` 走 `// __ATLAS_FEATURE__ 86-entitybriefs.feature.js` 注入位）。**功能注入条件不变**；基础层标签机制（`template/05-entity-tags.js` 的 `ENTITY_TAG_RULES` + `buildEntityTagNodes`）随基础模块对所有书生效，现有 `text_safety`（`.spoiler-badge`）与 `geo_status`（`.geo-badge.warn`）徽标的 DOM / 文本 / 视觉与收编前等价；`has_bio` 由基础层读实体 `item.important === true`（不依赖 `entity_briefs`），按 `TYPE_NAME` 拼文字（character→重要人物 / org→重要势力 / item→重要器物 / creature→重要妖兽），所有书生效，展示在百科卡片名字旁与实体面板 `.ent-name` 标题旁。牌匾背景资产 `template/entity-tag-bio.svg` 经 `__ASSET__:template/entity-tag-bio.svg` 分发（single 内联 data URI，assets / link 拷到 `<out>/assets/template/` 并引用相对路径，牌匾样式在基础 `83-theme-chrome.css`）；无 `entity_briefs` 的书不注入 `entitybriefs` 功能模块、不渲染生平时间轴，但牌匾不再依赖该功能，页面输出不再与引入前逐字节一致。
- 功能模块在同一 IIFE 闭包内包装既有函数绑定：
  - `cutForReader` 在原结果上覆写 `entity_briefs = cutBriefsForReader(full.entity_briefs, c)`：只留 `cp.ch <= c` 的检查点，以及 `c ≥ chₙ`（最后一个非首现单章生平检查点章）时该实体的 profile 记录；`applyBriefDesc` 按三档规则回写 entities / places / concepts 的 `desc`（`c < chₙ` 取 ≤cutoff 最后一条 `summary`，`c ≥ chₙ` 且有 profile 取完整版，跳过 `_structure_only` 结构节点），与 `novel_atlas/cutoff.py::filter_data` 完全一致；生平时间轴只渲染带数字 `ch` 的检查点。
  - `VIEW_DOMAINS` 运行时向所有含 `entities` 的视图追加 `entity_briefs`（懒加载由 `setView` 现有机制完成）。搜索直达导致切片未加载时由功能模块调用 `loadSliceScript('entity_briefs')` + `mergeDomain('entity_briefs')` 补拉再渲染。
  - `select` 重绘 `tpl-panel-entity` 后调用 `renderEntityBriefSection`；`applyCutoff` 后面板仍打开则重选当前实体，使拖动进度条时简介与生平按进度刷新。
- 面板 DOM 契约（全部 `textContent` 渲染）：
  - 根节点 `<details class="ent-fold ent-brief-section" data-ent-fold="briefs">` 插在 `.ent-attrs` 之后（无 `.ent-attrs` 则插在 `.ent-rel-section` 前），`<summary class="ent-fold-sum">` 内为「生平」与 `· N 条` 计数，沿用 `83-theme-chrome.css` 的 `.ent-fold` 朱砂 `＋` / `－` 与细线；`section.open = cps.length <= ENT_FOLD_LIMITS.briefs`（默认阈值 5，每次重选按阈值重算，不保存跨人物状态）。
  - `.ent-brief-tl` 内按检查点升序渲染 `.ent-brief-stage`：小号灰字 `.ent-brief-stage-range`（`window` 与角色 `first_ch` / `last_ch` 的交集）+ `.ent-brief-stage-body` 内按 `；` 拆分的 `.ent-brief-stage-sum` 短段落；单检查点加 `.ent-brief-tl-single` 不显示时间轴圆点与连线。**不合并 `relations` / `power_history`，不渲染事件条目与原文 `quote`**；关系与境界轨迹留在原有分区（与生平同受四区折叠管理），无可见检查点时**不插入生平区**；地点 / 概念不渲染生平区，只在各自卡片 / 档案描述位显示首现简介。简介卡片不读全书 `desc`：`cutForReader` 对有检查点的条目在 `c < chₙ` 时用 ≤cutoff 的最后一条 `summary` 覆盖 `desc`（分析期首现检查点从首次登场起即非空；老数据缺首现检查点时为空串），`c ≥ chₙ` 且有 profile 时显示完整版 `desc`，均标 `_text_safety.desc = "safe"`；没有检查点的条目仍由 `textAt(e, 'desc', c)` 读 `desc` 并标 `unbounded`；生平检查点本身不写 `desc`。
- 系统派生标签（基础层 `template/05-entity-tags.js`）：`ENTITY_TAG_RULES` 注册只读标签（`id / slot / cls / match(item, ctx)`，可选 `title` / `inner`），`buildEntityTagNodes(item, ctx, slot)` 按槽位全量重算，不落盘、不绑交互。现有三项：`text_safety`（`desc` 槽，`cls: spoiler-badge`）、`geo_status`（`geo-badges` 槽，`cls: geo-badge warn`）、`has_bio`（`name` 槽，`cls: ent-tag-bio` + `inner: ent-tag-bio-text`，`item.important === true` 时按实体类型显示重要牌匾：人物 / 势力 / 器物 / 妖兽，`title` 悬停说明为「重要角色（important 标记）」）。其 DOM 为 `<span class="ent-tag-bio" title="重要角色（important 标记）"><span class="ent-tag-bio-text">重要人物</span></span>`，牌匾背景与尺寸样式在基础 `83-theme-chrome.css`；辅助级徽标为透明底 + 米金细线 + 宋体。
