# 由 scripts/sync_skills.py 从 scripts/novel_atlas/map/contracts.py 生成，请勿手改。
"""示意地图与空间关系的字段/枚举/范围契约。

validate 与 map audit 共用这里的常量；`schema-spatial.md` 里的「契约速查」块
由 `render_markdown()` 生成，`tests/test_contract_docs.py` 负责比对，改常量漏改
文档会红。渲染侧的规则在 `template/50-map-model.js`，边界行为由
`tests/test_map_two_scale.py` 锁住。
"""

MAP_MODE = "schematic"
CANVAS = (100, 100)
CANVAS_MIN = 20
CANVAS_MAX = 1000
CANVAS_MODES = ("bounded", "free")


def canvas_valid(c) -> bool:
    return (isinstance(c, (list, tuple)) and len(c) == 2
            and all(isinstance(v, (int, float)) and not isinstance(v, bool)
                    and CANVAS_MIN <= v <= CANVAS_MAX for v in c))


def canvas_size(ml) -> tuple[float, float]:
    c = ml.get("canvas") if isinstance(ml, dict) else None
    return (float(c[0]), float(c[1])) if canvas_valid(c) else (float(CANVAS[0]), float(CANVAS[1]))
NOTE_MAX = 120
REGION_SHAPES = ("land", "sea", "void")
ROUTE_KINDS = ("portal", "travel_path", "road", "river")
NODE_MARKERS = ("none",)
TERRAIN_KEYS = ("ridges", "rivers", "lakes")
STAMP_POLICIES = ("all", "landmarks", "containers", "none")
DETAIL_MODES = ("pixel-field", "list")
DETAIL_GRID_RANGE = (48, 240)
# 显式 stamp 未写 w 时的默认宽度（与 template/50-map-model.js 的 ATLAS_STAMP_DEFAULT_W 同值）
STAMP_W_DEFAULTS = {"terrain": 14, "water": 10, "architecture": 2.25, "vegetation": 6, "stamp": 4.5}
STAMP_W_BUILDING_STAMP_IDS = ("geo_l3_market_01", "geo_l3_town_01", "geo_l4_grand_hall_01")
STAMP_W_BUILDING_DEFAULT = 2.25
STAMP_W_RECOMMENDED = (3, 5.5)
STAMP_W_WARN = 6
# 同 level 区块重叠判定：交集面积 / 较小块面积 ≥ 0.5% 时审计 warning；64×64 网格采样。
REGION_OVERLAP_MIN_RATIO = 0.005
REGION_OVERLAP_GRID = 64
REGION_MIN_WIDTH = 8.0
REGION_MIN_HEIGHT = 8.0
# 固定底形 + 运行时局部鼓包（与 template/50-map-model.js 的 ATLAS_LOCAL_BULGE_* 同值）
REGION_BULGE_MARGIN = 0.9
REGION_BULGE_HALF_WIDTH = 0.32
REGION_BULGE_PLATEAU = 0.06
REGION_BULGE_GRID = 720
REGION_BULGE_STEP_DEG = 1.0
# 区块与地点安全区（世界单位）：L1 有机底形避让其他 L1 分支节点，L2 底形避让同父其他分支节点
REGION_NODE_CLEAR = 1.0

SPATIAL_KINDS = ("direction", "distance", "contain", "adjacent", "portal",
                 "travel_path", "road", "river", "separated_by", "in_between")
DIRECTION_VALUES = ("north_of", "south_of", "east_of", "west_of",
                    "northeast_of", "northwest_of", "southeast_of", "southwest_of")
SPATIAL_CONFIDENCE = ("high", "medium", "low")
SPATIAL_VALUE_MAX = 40
SPATIAL_QUOTE_MAX = 120

SPATIAL_FIELDS = (
    ("id", "string，`sr_` 前缀，全局唯一", "必填"),
    ("s / t", "已有 `places` id，`s != t`", "必填"),
    ("kind", " / ".join(f"`{v}`" for v in SPATIAL_KINDS), "必填"),
    ("value", f"string，非空，≤{SPATIAL_VALUE_MAX} 字；direction 限方位枚举",
     "必填"),
    ("confidence", " / ".join(f"`{v}`" for v in SPATIAL_CONFIDENCE), "必填"),
    ("first_ch", "1..`meta.chapters` 的整数", "必填"),
    ("evidence", f"`{{ch, quote}}`；`ch` 同 first_ch 范围，`quote` 非空、"
                 f"≤{SPATIAL_QUOTE_MAX} 字、不含换行", "必填"),
    ("note", "string，≤60 字", "可选"),
)

MAP_CONTRACT_ROWS = (
    ("`map_layout.mode`", f"固定 `{MAP_MODE}`", "—"),
    ("`map_layout.canvas`", f"`[W,H]` 两个数字，各在 `{CANVAS_MIN}–{CANVAS_MAX}`；"
     f"`bounded` 坐标范围 `0–W / 0–H`（默认 `{list(CANVAS)}`，旧数据不变）", f"`{list(CANVAS)}`"),
    ("`map_layout.canvasMode`", " / ".join(f"`{v}`" for v in CANVAS_MODES)
     + "；`free` 时坐标允许超出 `0–W / 0–H`（只要求有限数字），编排导出越界时自动写入", "`bounded`"),
    ("`map_layout.note`", f"≤{NOTE_MAX} 字，含「示意」或「非经纬度」", "—"),
    ("`regions[].shape`", " / ".join(f"`{v}`" for v in REGION_SHAPES), "—"),
    ("`regions[].layer`", "已有 `places` id，且仅 L1/L2", "—"),
    ("`regions[].polygon`", "可选；缺省且 `layer` 可解析到 L1/L2 时 warning、由 "
     "`atlas_map.py regen` 生成，否则 error；已写时 ≥3 个 `[x,y]`（bounded 0–W / 0–H）", "—"),
    ("`regions[].parts`", "可选；非空数组，每项 `{polygon: ≥3 个 [x,y]}`，表示主岛+离岸小岛多片边界；有 parts 时渲染、重叠与包含检测按并集计算", "—"),
    ("`regions[].islands`", "可选布尔；`atlas_map.py organic` / `regen` 生成底形时是否带岛链（`parts` 中主岛之外的小岛）；未写默认 `false`（所有 level 都需显式开启）；`--islands on/off` 可覆盖", "`false`"),
    ("`regions[].bays`", "可选布尔；`atlas_map.py organic` / `regen` 生成底形时是否挖海湾；未写默认 `false`（所有 level 都需显式开启）；`--bays on/off` 可覆盖", "`false`"),
    ("`political_regions[].polygon` / `label_at`", "可选；`places` 或其子树有节点时缺省 warning、由 "
     "`atlas_map.py regen` 生成（并入 `places` 行政子树拥有的 `regions` 区块面及子树中主图可见的成员节点核心，不含 stamp 外框；生成外部非下属 L1/L2 "
     "区块与节点排斥的单环 180 点凹轮廓，约束在承载区块内，`label_at` 取多边形内部代表点；嵌套 L3/L4 等主图隐藏成员不撑轮廓，仍参与软避让），"
     "否则 error；已写时 ≥3 个 `[x,y]`", "—"),
    ("`terrain.ridges/rivers[].points`、`lakes[].polygon`", "可选；缺省 warning、由 "
     "`atlas_map.py regen` 生成；已写时校验点数与坐标", "—"),
    ("自由 `atlas.stamps[].x/y`", "无 `attach` 时与 `layer` 二选一；只有 `layer` 缺省 warning、"
     "由 `atlas_map.py regen` 生成；都没有 error", "—"),
    ("`routes[].kind`", " / ".join(f"`{v}`" for v in ROUTE_KINDS), "—"),
    ("`terrain` 子键", " / ".join(f"`{v}`" for v in TERRAIN_KEYS), "—"),
    ("`nodes[].marker` 值", " / ".join(f"`{v}`" for v in NODE_MARKERS)
     + "（不画几何符号、不占标签保留框）；缺省按 `places[].type` 推导符号，"
       "无 `type` 时按地名兜底", "—"),
    ("`atlas.stampPolicy`", " / ".join(f"`{v}`" for v in STAMP_POLICIES),
     "`landmarks`"),
    ("`atlas.maxPerRegion`", "非负整数", "`2`"),
    ("`atlas.regionPadding`", "非负数", "`0.8`"),
    ("`atlas.stamps[].w`", f"`(0,100]` 世界 x 单位（相对 100 宽基准；attach 后世界宽 = w×1.4，占画布宽 = w×1.4/W×100%）；attach 建筑/景物建议 {STAMP_W_RECOMMENDED[0]}–"
     f"{STAMP_W_RECOMMENDED[1]}，> {STAMP_W_WARN} 审计提示偏大；建筑类 stamp（"
     + " / ".join(f"`{v}`" for v in STAMP_W_BUILDING_STAMP_IDS)
     + f"）默认 {STAMP_W_BUILDING_DEFAULT}",
     " / ".join(f"{k} {v}" for k, v in STAMP_W_DEFAULTS.items())),
    ("区块固定底形与局部鼓包", "`regions[].polygon/parts` 为固定有机底形；运行时节点落在底形"
     f"（含离岸小岛）外时，只在节点方向生成平顶余弦窗鼓包（平顶 {REGION_BULGE_PLATEAU:g} rad、"
     f"半宽 {REGION_BULGE_HALF_WIDTH:g} rad、节点外留 {REGION_BULGE_MARGIN:g} 余量，"
     f"{REGION_BULGE_STEP_DEG:g}° 步长重采样受影响弧段），未受影响的底形顶点与岛链保持不变；"
     "节点回到/拖进底形内恢复底形，不限制拖动距离；渲染、编辑、重叠、包含、避让与审计共用有效边界", "—"),
    ("`atlas_map.py organic` / `regen` 底形生成", "为子树内有坐标节点的 L1 与所有 L2 地点（含无子地点的叶子 L2）补齐固定底形"
     "（缺区域自动补壳；子树内完全无坐标节点的空壳不补壳）：子树节点凸包 + "
     "径向多频噪声 + 海湾 + 离岸小岛，主岛避让其他 L1 底形/节点安全区与同父其他分支节点、同 level 区块互收边；"
     "`organic` 只生成底形（可用 `--regions` 指定区块），本次新补壳区块若覆盖外部冲突节点（同父其他分支），就近局部推开该外部节点；"
     "种子默认由 region id 派生，`--seed` 传盐值换形状；覆盖 `regions[].polygon` 并写 "
     "`regions[].parts`，不保留 `source_polygon`；`regen` 按 places.parent 成簇重排整图"
     "（节点/区块/地形/路线/标签，为所有 L2 区块预留排点安全区，补齐缺省几何，写回两份 spatial 并重建页面）", "—"),
    ("`atlas_map.py skeleton`", "从 places 生成完整节点骨架（跳过 virtual 与有下辖 L1）；"
     "已有 map_layout 时增量对齐 nodes：已有节点条目原样保留、缺的补位、地点已消失的删掉，"
     "regions 与其余字段不动；`--fresh` 全量重建；默认预览，`--apply` 写入", "—"),
    ("`atlas_map.py spatial-sync`", "以书根 spatial.json 为唯一编辑源，校验后写回 "
     "atlas/spatial.json 与 manifest；失败不改文件；`--build` 重建页面", "—"),
    ("地点覆盖检查", "非 virtual 地点既不在 nodes 也不在 `regions[].layer`（有下辖 L1 除外）时"
     "给一条汇总 warning，不阻断", "—"),
    ("同 level 区块重叠判定", "同一 `level` 的区块（固定底形 + 节点局部鼓包后的有效边界）采样求交；"
     f"交集面积 ≥ 较小块 {REGION_OVERLAP_MIN_RATIO * 100:.1f}% 时审计 warning（占较小块比例）", "—"),
    ("节点所属区块边界判定", "节点最终渲染位置（配图避让、L4 收拢、画布夹取后）应落在所属最深区块的"
     "有效边界（固定底形 + 局部鼓包）内；不在时审计 warning、编排检查器提示", "—"),
    ("区块与地点避让", f"区块只覆盖归属地点子树内的节点；有机底形避让同父其他分支节点（{REGION_NODE_CLEAR:g} 世界单位安全区），"
     "regen 排点给所有 L2 区块（含叶子 L2）留安全区；审计对固定底形区块覆盖同父其他分支节点给 warning", "—"),
    ("L1 固定底形最小宽高", f"L1 区块底形包围盒不足 {REGION_MIN_WIDTH:g}×{REGION_MIN_HEIGHT:g} 时，"
     "生成带固定种子噪声的椭圆有机外轮廓归一化到最小宽高，再与原多边形取凸包", "—"),
    ("`atlas.detailView.mode`", " / ".join(f"`{v}`" for v in DETAIL_MODES),
     "`pixel-field`"),
    ("`atlas.detailView.grid`", f"{DETAIL_GRID_RANGE[0]}–{DETAIL_GRID_RANGE[1]} 的整数",
     "`120`"),
)

MARK_BEGIN = "<!-- BEGIN spatial-contract -->"
MARK_END = "<!-- END spatial-contract -->"


def render_markdown() -> str:
    lines = [MARK_BEGIN, "### 契约速查（由 `novel_atlas/map/contracts.py` 生成）", "",
             "**`spatial_relations[]` 字段**", "",
             "| 字段 | 类型 / 约束 | 必填 |", "|---|---|---|"]
    for name, rule, required in SPATIAL_FIELDS:
        lines.append(f"| `{name}` | {rule} | {required} |")
    lines += ["", "**`map_layout` 枚举与范围**", "", "| 契约项 | 允许值 / 约束 | 默认 |",
              "|---|---|---|"]
    for item, rule, default in MAP_CONTRACT_ROWS:
        lines.append(f"| {item} | {rule} | {default} |")
    lines += ["", f"方位枚举：{' / '.join(f'`{v}`' for v in DIRECTION_VALUES)}。", MARK_END]
    return "\n".join(lines)
