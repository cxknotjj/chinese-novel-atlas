# 由 scripts/sync_skills.py 从 scripts/novel_atlas/map/contracts.py 生成，请勿手改。
"""示意地图与空间关系的字段/枚举/范围契约。

validate 与 map audit 共用这里的常量；`schema-spatial.md` 里的「契约速查」块
由 `render_markdown()` 生成，`tests/test_contract_docs.py` 负责比对，改常量漏改
文档会红。渲染侧的规则在 `template/50-map-model.js`，边界行为由
`tests/test_map_two_scale.py` 锁住。
"""

MAP_MODE = "schematic"
CANVAS = (100, 100)
CANVAS_MODES = ("bounded", "free")
NOTE_MAX = 120
REGION_SHAPES = ("land", "sea", "void")
ROUTE_KINDS = ("portal", "travel_path", "road", "river")
MARKER_TYPES = ("city", "sect", "secret", "danger", "place", "none")
TERRAIN_KEYS = ("ridges", "rivers", "lakes")
STAMP_POLICIES = ("all", "landmarks", "containers", "none")
REGION_SIZINGS = ("stamp-count", "extent", "content", "authored")
DETAIL_MODES = ("pixel-field", "list")
REGION_RADIUS_DEFAULTS = {"base": 3.2, "step": 1.6, "min": 3.2, "max": 14}
DETAIL_GRID_RANGE = (48, 240)
REGION_RADIUS_WARN = 25
# 显式 stamp 未写 w 时的默认宽度（与 template/50-map-model.js 的 ATLAS_STAMP_DEFAULT_W 同值）
STAMP_W_DEFAULTS = {"terrain": 14, "water": 10, "architecture": 2.25, "vegetation": 6, "stamp": 4.5}
STAMP_W_BUILDING_STAMP_IDS = ("geo_l3_market_01", "geo_l3_town_01", "geo_l4_grand_hall_01")
STAMP_W_BUILDING_DEFAULT = 2.25
STAMP_W_RECOMMENDED = (3, 5.5)
STAMP_W_WARN = 6
# 同级区块重叠判定：交集面积 / 较小块面积 ≥ 0.5% 时审计 warning；64×64 网格采样。
REGION_OVERLAP_MIN_RATIO = 0.005
REGION_OVERLAP_GRID = 64
REGION_MIN_WIDTH = 8.0
REGION_MIN_HEIGHT = 8.0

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
    ("`map_layout.canvas`", f"固定 `{list(CANVAS)}`（生成画布基准）", "—"),
    ("`map_layout.canvasMode`", " / ".join(f"`{v}`" for v in CANVAS_MODES)
     + "；`free` 时坐标允许超出 0–100（只要求有限数字），编排导出越界时自动写入", "`bounded`"),
    ("`map_layout.note`", f"≤{NOTE_MAX} 字，含「示意」或「非经纬度」", "—"),
    ("`regions[].shape`", " / ".join(f"`{v}`" for v in REGION_SHAPES), "—"),
    ("`regions[].layer`", "已有 `places` id，且仅 L1/L2", "—"),
    ("`regions[].polygon`", "≥3 个 0–100 的 `[x,y]`", "—"),
    ("`regions[].parts`", "可选；非空数组，每项 `{polygon: ≥3 个 0–100 的 [x,y]}`，表示主岛+离岸小岛多片边界；有 parts 时渲染、重叠与包含检测按并集计算", "—"),
    ("`routes[].kind`", " / ".join(f"`{v}`" for v in ROUTE_KINDS), "—"),
    ("`terrain` 子键", " / ".join(f"`{v}`" for v in TERRAIN_KEYS), "—"),
    ("`atlas.markers` 值", " / ".join(f"`{v}`" for v in MARKER_TYPES), "—"),
    ("`atlas.stampPolicy`", " / ".join(f"`{v}`" for v in STAMP_POLICIES),
     "`landmarks`"),
    ("`atlas.maxPerRegion`", "非负整数", "`2`"),
    ("`atlas.regionSizing`", " / ".join(f"`{v}`" for v in REGION_SIZINGS),
     "`stamp-count`（`stampPolicy: all` 时 `content`）"),
    ("`atlas.regionRadius`", "`{base, step, min, max}`；须 `min <= base <= max`、`step > 0`",
     f"`{{base: {REGION_RADIUS_DEFAULTS['base']}, step: {REGION_RADIUS_DEFAULTS['step']}, "
     f"min: {REGION_RADIUS_DEFAULTS['min']}, max: {REGION_RADIUS_DEFAULTS['max']}}}`"),
    ("`atlas.regionPadding`", "非负数", "`0.8`"),
    ("`atlas.stamps[].w`", f"`(0,100]`；attach 建筑/景物建议 {STAMP_W_RECOMMENDED[0]}–"
     f"{STAMP_W_RECOMMENDED[1]}，> {STAMP_W_WARN} 审计提示偏大；建筑类 stamp（"
     + " / ".join(f"`{v}`" for v in STAMP_W_BUILDING_STAMP_IDS)
     + f"）默认 {STAMP_W_BUILDING_DEFAULT}",
     " / ".join(f"{k} {v}" for k, v in STAMP_W_DEFAULTS.items())),
    ("同级区块重叠判定", f"同一 `level` 的手写区域多边形与渲染期派生 L1 区块（子树节点坐标凸包）"
     f"经向外圆角后采样求交；交集面积 ≥ 较小块 {REGION_OVERLAP_MIN_RATIO * 100:.1f}% 时审计 warning"
     "（占较小块比例）", "—"),
    ("节点所属区块边界判定", "节点最终渲染位置（配图避让、L4 收拢、画布夹取后）应落在所属最深区块的圆角边界内；"
     "不在时审计 warning、编排检查器提示", "—"),
    ("派生 L1 最小宽高", f"派生 L1 区块包围盒不足 {REGION_MIN_WIDTH:g}×{REGION_MIN_HEIGHT:g} 时，"
     "以包围盒中心为轴放大到最小宽高", "—"),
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
