# 由 scripts/sync_skills.py 从 scripts/novel_atlas/map/derived.py 生成，请勿手改。
"""派生 L1 区块：在 Python 侧复刻渲染期的节点避让与 L1 凸包。

`template/50-map-model.js` 的 `buildAtlasRegionsByLandmarks` 在渲染时会给没有手写
`regions` 的 L1 地点生成一个凸包面：先把节点按主图 stamp 策略配素材框、做同级
避让，再把子树所有节点坐标做凸包并外扩 0.9。这里刻意不把素材外框算进凸包，否则
大素材会把相邻 L1 区块顶在一起。这些派生面之间、派生面与手写面之间仍可能重叠；
审计需要看到它们，否则只看 `map_layout.regions` 会漏报。

这里只复刻计算 L1 凸包所需的最小链路：stamp 策略与宽度、同级避让、L4 收拢、
子树节点坐标。派生 L2 的像素场仍不在审计范围内。
"""

from __future__ import annotations

import math

from .common import point_in_poly, poly_centroid, ray_poly_radius
from .contracts import (REGION_BULGE_GRID, REGION_BULGE_HALF_WIDTH, REGION_BULGE_MARGIN,
                        REGION_BULGE_PLATEAU, REGION_BULGE_STEP_DEG, REGION_MIN_HEIGHT,
                        REGION_MIN_WIDTH, STAMP_POLICIES)
from .overlap import _region_place

STAMP_SCALE = 1.4
STAMP_DEFAULT_W = {"terrain": 14, "water": 10, "architecture": 2.25,
                   "vegetation": 6, "stamp": 4.5}
BUILDING_STAMP_IDS = {"geo_l3_market_01", "geo_l3_town_01", "geo_l4_grand_hall_01"}
PLACE_TYPE_W = {"city": 3.6, "town": 3.4, "village": 3.2, "market": 3.4,
                "sect": 3.6, "cave": 3.2, "pass": 3.4, "island": 4.0,
                "mountain": 4.2, "water": 4.0}
AUTO_STAMP_W = {"dock": 3.2, "reef": 3.2, "island": 4.0, "seaPeak": 4.2,
                "village": 3.2, "hamlet": 3.0, "city": 3.6, "town": 3.4,
                "sect": 3.6, "secret": 3.2}
L1_MARGIN = 0.9
# 没有手写区块的节点，避让时限制在其 L1 原始节点凸包外扩这么多，防止跨区块推挤。
DERIVED_BOUND_MARGIN = 0.0
REGION_ROUND_RADIUS = 2.2
# 固定底形 + 运行时局部鼓包（常数来自 contracts.py，与 template/50-map-model.js 同值）
LOCAL_BULGE_MARGIN = REGION_BULGE_MARGIN
LOCAL_BULGE_HALF_WIDTH = REGION_BULGE_HALF_WIDTH
LOCAL_BULGE_PLATEAU = REGION_BULGE_PLATEAU
LOCAL_BULGE_GRID = REGION_BULGE_GRID
LOCAL_BULGE_STEP = math.tau / (360.0 / REGION_BULGE_STEP_DEG)


def round_region_polygon(poly, radius: float = REGION_ROUND_RADIUS):
    """与 `atlasRoundPolygon` 同口径的区域边界圆角。

    只圆凸顶点，曲线经过原顶点并向外微凸（包含原多边形、不切掉内部节点）；
    圆角后的多边形是渲染、描边、重叠与包含检测共用的唯一几何。
    """
    if not isinstance(poly, list) or len(poly) < 3:
        return [[p[0], p[1]] for p in poly] if isinstance(poly, list) else []
    n = len(poly)
    area = 0.0
    for i in range(n):
        a, b = poly[i], poly[(i + 1) % n]
        area += a[0] * b[1] - b[0] * a[1]
    if abs(area) < 1e-9:
        return [[p[0], p[1]] for p in poly]
    sign = 1 if area > 0 else -1
    out = []
    for i in range(n):
        A, B, C = poly[(i - 1 + n) % n], poly[i], poly[(i + 1) % n]
        bax, bay = A[0] - B[0], A[1] - B[1]
        bcx, bcy = C[0] - B[0], C[1] - B[1]
        la, lc = math.hypot(bax, bay), math.hypot(bcx, bcy)
        cross = bax * bcy - bay * bcx
        if la < 1e-9 or lc < 1e-9 or cross * sign >= -1e-9:
            out.append([B[0], B[1]])
            continue
        d = min(radius, la * 0.25, lc * 0.25)
        if d < 0.05:
            out.append([B[0], B[1]])
            continue
        uax, uay, ucx, ucy = bax / la, bay / la, bcx / lc, bcy / lc
        px, py = B[0] + uax * d, B[1] + uay * d
        qx, qy = B[0] + ucx * d, B[1] + ucy * d
        rx, ry = B[0] - 0.5 * d * (uax + ucx), B[1] - 0.5 * d * (uay + ucy)
        for k in range(7):
            t = k / 6
            mt = 1 - t
            out.append([
                mt * mt * px + 2 * mt * t * rx + t * t * qx,
                mt * mt * py + 2 * mt * t * ry + t * t * qy,
            ])
    return out


def _is_num(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _hull(points):
    """Andrew monotone chain，与 `atlas2dHull` 同序。"""
    pts = sorted([[p[0], p[1]] for p in points], key=lambda p: (p[0], p[1]))
    if len(pts) < 3:
        return pts

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    lower = []
    for p in pts:
        while len(lower) >= 2 and cross(lower[-2], lower[-1], p) <= 0:
            lower.pop()
        lower.append(p)
    upper = []
    for p in reversed(pts):
        while len(upper) >= 2 and cross(upper[-2], upper[-1], p) <= 0:
            upper.pop()
        upper.append(p)
    return lower[:-1] + upper[:-1]


def _clamp_move(poly, old_x, old_y, new_x, new_y):
    """与 `map2dClampPointToPoly` 同口径：从旧位置到新位置二分找多边形内的最远点。"""
    if not isinstance(poly, list) or len(poly) < 3:
        return new_x, new_y
    if point_in_poly(new_x, new_y, poly):
        return new_x, new_y
    lo, hi = 0.0, 1.0
    for _ in range(24):
        mid = (lo + hi) / 2
        x = old_x + (new_x - old_x) * mid
        y = old_y + (new_y - old_y) * mid
        if point_in_poly(x, y, poly):
            lo = mid
        else:
            hi = mid
    return old_x + (new_x - old_x) * lo, old_y + (new_y - old_y) * lo


def ensure_min_size(poly, min_w: float = REGION_MIN_WIDTH, min_h: float = REGION_MIN_HEIGHT, key: str = ""):
    """包围盒不足最小宽高时，生成一个带噪声的椭圆有机外轮廓补到最小尺寸。

    外轮廓归一化到目标宽高并与原多边形取凸包：包含原多边形全部顶点（节点不被切出），
    轮廓是不规则圆润形状而不是矩形。
    """
    if not isinstance(poly, list) or len(poly) < 3:
        return poly
    xs = [p[0] for p in poly]
    ys = [p[1] for p in poly]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    w, h = x1 - x0, y1 - y0
    if w >= min_w and h >= min_h:
        return poly
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    tw, th = max(w, min_w), max(h, min_h)
    rx, ry = tw / 2, th / 2
    hv = 2166136261
    for ch in str(key or ""):
        hv ^= ord(ch)
        hv = (hv * 16777619) & 0xFFFFFFFF
    ph1 = (hv % 6283) / 1000
    ph2 = ((hv >> 8) % 6283) / 1000
    ph3 = ((hv >> 16) % 6283) / 1000
    raw = []
    for i in range(48):
        a = math.tau * i / 48
        f = (1 + 0.10 * math.sin(3 * a + ph1) + 0.06 * math.sin(5 * a + ph2)
             + 0.03 * math.sin(7 * a + ph3))
        raw.append([cx + math.cos(a) * rx * f, cy + math.sin(a) * ry * f])
    nx0 = min(p[0] for p in raw); nx1 = max(p[0] for p in raw)
    ny0 = min(p[1] for p in raw); ny1 = max(p[1] for p in raw)
    rw, rh = (nx1 - nx0) or 1.0, (ny1 - ny0) or 1.0
    rcx, rcy = (nx0 + nx1) / 2, (ny0 + ny1) / 2
    pts = [[cx + (p[0] - rcx) * tw / rw, cy + (p[1] - rcy) * th / rh] for p in raw]
    return _hull(pts + [[p[0], p[1]] for p in poly])


def canonical_region(r: dict) -> dict:
    """返回带圆角 polygon 的区域副本（手写区域进入模型/审计的统一几何）。

    已带 `parts` 的有机边界不再做圆角平滑，保持生成结果原样。
    """
    if not isinstance(r, dict):
        return r
    if isinstance(r.get("parts"), list) and r["parts"]:
        return dict(r)
    poly = r.get("polygon")
    if not isinstance(poly, list) or len(poly) < 3:
        return r
    return dict(r, polygon=round_region_polygon(poly))


def _round2(v: float) -> float:
    """与 JS `Math.floor(v * 100 + 0.5) / 100` 同取整。"""
    return math.floor(v * 100 + 0.5) / 100


def _region_base_contains(base_poly, base_parts, x: float, y: float) -> bool:
    if isinstance(base_parts, list) and base_parts:
        for part in base_parts:
            if not isinstance(part, dict):
                continue
            poly = part.get("polygon")
            if not isinstance(poly, list) or len(poly) < 3 or not point_in_poly(x, y, poly):
                continue
            holes = part.get("holes") if isinstance(part.get("holes"), list) else []
            if any(point_in_poly(x, y, h) for h in holes
                   if isinstance(h, list) and len(h) >= 3):
                continue
            return True
        return False
    return point_in_poly(x, y, base_poly)


def local_bulge_geometry(region: dict, node_points):
    """固定底形 + 节点局部鼓包；无鼓包返回 None，否则返回 `{polygon, parts}`。

    以主岛面积质心为极点：底形半径 base_r(θ)；每个节点在 (r, θ) 上若
    `r + 0.9 > base_r(θ)` 就产生一个平顶余弦窗 lobe（平顶 0.06、半宽 0.32 rad）。
    只重采样 `lobe_r > base_r` 的角度区间，未受影响的底形顶点原样保留；
    `parts` 里主岛之外的小岛保持不变。
    """
    if not isinstance(region, dict):
        return None
    base_poly = region.get("polygon")
    if not isinstance(base_poly, list) or len(base_poly) < 3:
        parts = region.get("parts")
        if isinstance(parts, list) and parts and isinstance(parts[0], dict):
            base_poly = parts[0].get("polygon")
    if not isinstance(base_poly, list) or len(base_poly) < 3:
        return None
    cx, cy = poly_centroid(base_poly)
    area = 0.0
    for i in range(len(base_poly)):
        a, b = base_poly[i], base_poly[(i + 1) % len(base_poly)]
        area += a[0] * b[1] - b[0] * a[1]
    reversed_flag = area < 0
    ring = [list(p) for p in (reversed(base_poly) if reversed_flag else base_poly)]
    n = len(ring)

    def ray_r(th):
        return ray_poly_radius(ring, cx, cy, math.cos(th), math.sin(th))

    base_parts = region.get("parts") if isinstance(region.get("parts"), list) and region.get("parts") else None
    lobes = []
    for pt in node_points or []:
        dx, dy = pt[0] - cx, pt[1] - cy
        r = math.hypot(dx, dy)
        if r < 1e-9:
            continue
        th = math.atan2(dy, dx) % math.tau
        # 只在节点确实落在底形（含离岸小岛）之外时鼓包：拖动中仍在底形内则边界保持不变
        if not _region_base_contains(base_poly, base_parts, pt[0], pt[1]):
            lobes.append((th, r + LOCAL_BULGE_MARGIN))
    if not lobes:
        return None

    def ang_diff(a, b):
        d = abs(a - b) % math.tau
        return min(d, math.tau - d)

    def win(d):
        if d <= LOCAL_BULGE_PLATEAU:
            return 1.0
        if d >= LOCAL_BULGE_HALF_WIDTH:
            return 0.0
        return 0.5 * (1 + math.cos(math.pi * (d - LOCAL_BULGE_PLATEAU)
                                   / (LOCAL_BULGE_HALF_WIDTH - LOCAL_BULGE_PLATEAU)))

    def lobe_r(th):
        best = 0.0
        for thc, need in lobes:
            v = need * win(ang_diff(th, thc))
            if v > best:
                best = v
        return best

    def f_at(th):
        return lobe_r(th) - ray_r(th)

    M = LOCAL_BULGE_GRID
    step = math.tau / M
    fs = [f_at(k * step) for k in range(M)]
    if not any(v > 0 for v in fs):
        return None
    k0 = next((k for k in range(M) if fs[k] <= 0), None)
    intervals = []
    if k0 is None:
        intervals.append((0.0, math.tau))
    else:
        t = 0
        while t < M:
            if fs[(k0 + t) % M] <= 0:
                t += 1
                continue
            start = t
            while t < M and fs[(k0 + t) % M] > 0:
                t += 1
            a0, a1 = (k0 + start - 1) * step, (k0 + start) * step
            lo, hi = 0.0, 1.0
            for _ in range(30):
                mid = (lo + hi) / 2
                if f_at(a0 + (a1 - a0) * mid) > 0:
                    hi = mid
                else:
                    lo = mid
            left = a0 + (a1 - a0) * hi
            b0, b1 = (k0 + t - 1) * step, (k0 + t) * step
            lo, hi = 0.0, 1.0
            for _ in range(30):
                mid = (lo + hi) / 2
                if f_at(b0 + (b1 - b0) * mid) > 0:
                    lo = mid
                else:
                    hi = mid
            right = b0 + (b1 - b0) * lo
            intervals.append((left, right))

    samples = []
    for a, b in intervals:
        span = b - a
        cnt = max(2, math.ceil(span / LOCAL_BULGE_STEP))
        for i in range(cnt + 1):
            th = a + span * i / cnt
            R = max(ray_r(th), lobe_r(th))
            samples.append({
                "th": th % math.tau,
                "pt": [_round2(cx + math.cos(th) * R), _round2(cy + math.sin(th) * R)],
            })

    verts = []
    for x, y in ring:
        dx, dy = x - cx, y - cy
        r = math.hypot(dx, dy)
        th = math.atan2(dy, dx) % math.tau
        lr = lobe_r(th) if r > 1e-9 else 0.0
        if lr > r + 1e-9:
            vx = _round2(cx + math.cos(th) * lr)
            vy = _round2(cy + math.sin(th) * lr)
        else:
            vx, vy = x, y
        verts.append((th, [vx, vy]))

    buckets = [[] for _ in range(n)]
    for s in samples:
        best_edge = -1
        best_delta = float("inf")
        best_t = 0.0
        for i in range(n):
            th0 = verts[i][0]
            th1 = verts[(i + 1) % n][0]
            delta = (th1 - th0 + math.tau) % math.tau
            if delta < 1e-9:
                delta = math.tau
            if delta > math.pi:
                continue
            tt = (s["th"] - th0 + math.tau) % math.tau
            if tt <= delta + 1e-9 and delta < best_delta:
                best_delta = delta
                best_edge = i
                best_t = tt
        if best_edge < 0:
            bd = float("inf")
            for i in range(n):
                d = abs((s["th"] - verts[i][0] + math.pi) % math.tau - math.pi)
                if d < bd:
                    bd = d
                    best_edge = i
                    best_t = 0.0
        buckets[best_edge].append((best_t, s["pt"]))

    out = []
    for i in range(n):
        out.append(verts[i][1])
        buckets[i].sort(key=lambda item: item[0])
        out.extend(pt for _, pt in buckets[i])
    if reversed_flag:
        out.reverse()

    parts_out = None
    parts = region.get("parts")
    if isinstance(parts, list) and parts:
        parts_out = []
        for idx, part in enumerate(parts):
            if not isinstance(part, dict):
                continue
            np = dict(part)
            if idx == 0:
                np["polygon"] = [list(p) for p in out]
            elif isinstance(part.get("polygon"), list):
                np["polygon"] = [list(p) for p in part["polygon"]]
            if isinstance(part.get("holes"), list):
                np["holes"] = [[list(p) for p in h] for h in part["holes"]]
            parts_out.append(np)
    return {"polygon": out, "parts": parts_out}


def apply_local_bulges(region: dict, node_points) -> dict:
    """返回带有效边界的区域副本；没有鼓包时原样返回副本。"""
    if not isinstance(region, dict):
        return region
    out = local_bulge_geometry(region, node_points)
    if out is None:
        return dict(region)
    res = dict(region)
    res["polygon"] = out["polygon"]
    if out.get("parts") is not None:
        res["parts"] = out["parts"]
    return res


def apply_local_bulges_to_regions(regions, nodes, by_id: dict):
    """为每个区域按子树最终节点计算有效边界（审计与默认越界检查共用）。"""
    places_list = list(by_id.values())
    out = []
    for r in regions or []:
        if not isinstance(r, dict):
            continue
        own = _region_place(r, by_id, places_list)
        pts = []
        if own:
            oid = own.get("id")
            pts = [(n["x"], n["y"]) for n in nodes if oid in (n.get("chain") or [])]
        out.append(apply_local_bulges(r, pts))
    return out


def _buffered_hull(points, margin):
    hull = _hull(points)
    if not hull:
        return []
    if len(hull) == 1:
        cx, cy = hull[0]
        r = max(1.2, margin)
        return [[cx + math.cos(2 * math.pi * i / 14) * r,
                 cy + math.sin(2 * math.pi * i / 14) * r] for i in range(14)]
    if len(hull) == 2:
        a, b = hull
        ang = math.atan2(b[1] - a[1], b[0] - a[0])
        r = max(0.9, margin)
        out = []
        for i in range(7):
            t = ang - math.pi / 2 + math.pi * i / 6
            out.append([b[0] + math.cos(t) * r, b[1] + math.sin(t) * r])
        for i in range(7):
            t = ang + math.pi / 2 + math.pi * i / 6
            out.append([a[0] + math.cos(t) * r, a[1] + math.sin(t) * r])
        return out
    cx = sum(p[0] for p in hull) / len(hull)
    cy = sum(p[1] for p in hull) / len(hull)
    out = []
    for x, y in hull:
        dx, dy = x - cx, y - cy
        d = math.hypot(dx, dy) or 1
        t = (d + margin) / d
        out.append([cx + dx * t, cy + dy * t])
    return out


def _default_asset_w(asset_id, asset_types):
    kind = asset_types.get(asset_id)
    if kind is None:
        return None
    if kind == "architecture":
        return STAMP_DEFAULT_W["architecture"]
    if kind == "stamp" and asset_id in BUILDING_STAMP_IDS:
        return STAMP_DEFAULT_W["architecture"]
    return STAMP_DEFAULT_W.get(kind, 5)


def _auto_stamp_w(n, atlas):
    """对应 `atlasAutoStamp` 的宽度；配不出图返回 None。"""
    ref = n["ref"]
    place_type = ref.get("type")
    if place_type in PLACE_TYPE_W:
        return PLACE_TYPE_W[place_type]
    name = n["name"] or ""
    if any(k in name for k in ("渡", "港", "埠", "码头", "船")):
        return AUTO_STAMP_W["dock"]
    if any(k in name for k in ("岛", "屿", "礁")):
        return AUTO_STAMP_W["reef"] if n["rank"] == 3 else AUTO_STAMP_W["island"]
    if ref.get("branch") == "ocean" and any(k in name for k in ("山", "峰", "崖", "岭")):
        return AUTO_STAMP_W["seaPeak"]
    marker = n["marker"]
    if marker == "none":
        return None
    explicit = (atlas.get("markers") or {}).get(n["id"])
    if explicit:
        marker = explicit
    elif not marker:
        if any(k in name for k in ("禁地", "秘境", "遗迹", "洞府", "古墓", "深渊", "墟")):
            marker = "secret"
        elif any(k in name for k in ("险", "魔", "绝", "死", "断魂", "血", "凶", "禁")):
            marker = "danger"
        elif any(k in name for k in ("宗", "门", "派", "阁", "殿", "寺", "观", "山门", "道观")):
            marker = "sect"
        elif any(k in name for k in ("城", "京", "都", "镇", "堡", "关", "州", "国",
                                     "村", "寨", "集", "市", "街")):
            marker = "city"
        else:
            marker = "place"
    if marker == "city":
        if any(k in name for k in ("村", "寨", "集", "乡")):
            return AUTO_STAMP_W["village"]
        if any(k in name for k in ("堡", "镇", "街")) or n["rank"] == 3:
            return AUTO_STAMP_W["hamlet"]
        return AUTO_STAMP_W["city"] if n["rank"] == 1 else AUTO_STAMP_W["town"]
    if marker == "sect":
        return AUTO_STAMP_W["sect"]
    if marker == "secret":
        return AUTO_STAMP_W["secret"]
    return None


def _place_levels(data: dict, place_by_id: dict) -> dict:
    levels: dict = {}

    def level_of(pid: str, seen: tuple = ()) -> int:
        if pid in levels:
            return levels[pid]
        p = place_by_id.get(pid)
        if not p:
            return 0
        lv = p.get("level")
        if isinstance(lv, int) and not isinstance(lv, bool) and 1 <= lv <= 4:
            levels[pid] = lv
            return lv
        parent = p.get("parent")
        depth = level_of(parent, seen + (pid,)) if parent and parent in place_by_id and parent not in seen else 0
        levels[pid] = min(4, depth + 1)
        return levels[pid]

    for pid in place_by_id:
        level_of(pid)
    return levels


def _chain_ids(pid: str, place_by_id: dict) -> list:
    out, seen = [], set()
    cur = place_by_id.get(pid)
    while cur and cur.get("id") not in seen:
        seen.add(cur.get("id"))
        out.append(cur["id"])
        cur = place_by_id.get(cur.get("parent"))
    return out


def resolve_nodes(data: dict, levels: dict = None, asset_types: dict = None):
    """复刻 `buildMap2dModel` 的最终节点位置（配图、避让、画布夹取、L4 收拢）。

    返回 `(nodes, by_id, levels, map_layout)`；节点字典含 `id/name/ref/x/y/level/chain/fp`。
    """
    ml = data.get("map_layout")
    if not isinstance(ml, dict):
        return [], {}, {}, None
    places = [p for p in data.get("places") or [] if isinstance(p, dict) and p.get("id")]
    by_id = {p["id"]: p for p in places}
    levels = levels or _place_levels(data, by_id)
    asset_types = asset_types or {}
    children: dict = {}
    for p in places:
        parent = p.get("parent")
        if parent in by_id:
            children[parent] = children.get(parent, 0) + 1
    chains = {pid: _chain_ids(pid, by_id) for pid in by_id}
    atlas = ml.get("atlas") if isinstance(ml.get("atlas"), dict) else {}
    policy = atlas.get("stampPolicy") if atlas.get("stampPolicy") in STAMP_POLICIES else "landmarks"
    max_per = atlas.get("maxPerRegion")
    max_per = math.floor(max_per) if _is_num(max_per) and max_per >= 0 else 2
    explicit_map: dict = {}
    for spec in atlas.get("stamps") or []:
        if isinstance(spec, dict) and spec.get("attach"):
            explicit_map.setdefault(spec["attach"], spec)
    explicit = set(explicit_map)

    nodes = []
    for n in ml.get("nodes") or []:
        if not isinstance(n, dict):
            continue
        pid = n.get("place")
        if pid not in by_id or not _is_num(n.get("x")) or not _is_num(n.get("y")):
            continue
        p = by_id[pid]
        chain = chains.get(pid) or [pid]
        level = levels.get(pid)
        if not level:
            continue
        l3_depth = sum(1 for a in chain[1:] if levels.get(a) == 3)
        is_l3_root = level == 3 and l3_depth == 0
        attrs = p.get("attrs") if isinstance(p.get("attrs"), dict) else {}
        forced = attrs.get("mainStamp") is True
        owner = next((a for a in chain if levels.get(a) == 2), None)
        if owner is None:
            owner = next((a for a in chain if levels.get(a) == 1), None)
        rank = n.get("rank") or 2
        kids = children.get(pid, 0)
        nodes.append({
            "id": pid, "ref": p, "name": p.get("name") or "", "x": float(n["x"]), "y": float(n["y"]),
            "rank": rank, "stamp": n.get("stamp"), "marker": n.get("marker"),
            "level": level, "is_l3_root": is_l3_root, "forced": forced,
            "landmark": is_l3_root or (forced and level >= 3),
            "is_container": (is_l3_root or (forced and level == 3)) and kids > 0,
            "kids": kids, "parent_l2": owner or "@root", "main_stamp": None,
            "main_hidden": False, "fp": None, "chain": chain,
        })
    if not nodes:
        return [], by_id, levels, ml

    # 避让约束：节点只允许留在自己所属的手写区块多边形内（原始坐标已在区块外的不约束）
    authored_regions = [canonical_region(r) for r in ml.get("regions") or []
                        if isinstance(r, dict) and isinstance(r.get("polygon"), list)
                        and len(r["polygon"]) >= 3]
    places_list = list(by_id.values())
    raw_l1_points: dict = {}
    for n in nodes:
        l1 = next((a for a in n["chain"] if levels.get(a) == 1), None)
        if l1:
            raw_l1_points.setdefault(l1, []).append([n["x"], n["y"]])
    raw_l1_bounds = {l1: round_region_polygon(_buffered_hull(pts, DERIVED_BOUND_MARGIN))
                     for l1, pts in raw_l1_points.items()}
    for n in nodes:
        chain_set = set(n["chain"])
        best, best_lv = None, -1
        for r in authored_regions:
            own = _region_place(r, by_id, places_list)
            if not own:
                continue
            if not (r.get("layer") == n["id"] or own.get("id") in chain_set):
                continue
            lv = levels.get(own.get("id")) or own.get("level")
            if lv and lv > best_lv:
                best, best_lv = r, lv
        if best and point_in_poly(n["x"], n["y"], best["polygon"]):
            n["bound"] = best["polygon"]
        else:
            l1 = next((a for a in n["chain"] if levels.get(a) == 1), None)
            n["bound"] = raw_l1_bounds.get(l1) if l1 else None

    def move_clamped(n, nx, ny):
        poly = n.get("bound")
        if poly:
            nx, ny = _clamp_move(poly, n["x"], n["y"], nx, ny)
        n["x"], n["y"] = nx, ny

    # 主图 stamp 决策（atlasStampPlan）
    groups: dict = {}
    for n in nodes:
        if n["id"] in explicit:
            n["main_stamp"] = "explicit"
            continue
        if n["stamp"] is False:
            continue
        if policy == "none":
            continue
        if policy == "all":
            if _auto_stamp_w(n, atlas) is not None:
                n["main_stamp"] = "auto"
            continue
        if not n["landmark"] or (policy == "containers" and not n["is_container"]):
            continue
        if _auto_stamp_w(n, atlas) is None:
            continue
        groups.setdefault(n["parent_l2"], []).append(n)
    for key, items in groups.items():
        used = sum(1 for x in nodes if x["parent_l2"] == key and x["landmark"]
                   and x["main_stamp"] == "explicit")

        def priority(x):
            ch = x["ref"].get("first_ch")
            ch = 0 if ch == 0 else (ch if _is_num(ch) else 9999)
            return (0 if x["rank"] == 1 else 1, -(1 if x["kids"] > 0 else 0), ch, x["id"])

        items.sort(key=priority)
        for n in items[:max(0, max_per - used)]:
            n["main_stamp"] = "auto"

    legacy = policy == "all"
    for n in nodes:
        n["main_hidden"] = (not legacy and n["level"] == 3 and not n["landmark"]
                            and n["main_stamp"] != "explicit")

    # 素材外框（stampWorldSize）
    for n in nodes:
        if legacy and n["level"] < 3:
            continue
        if not legacy and (not n["main_stamp"] or n["level"] < 2):
            continue
        spec = explicit_map.get(n["id"])
        w = None
        if spec and _is_num(spec.get("w")):
            w = spec["w"] * STAMP_SCALE
        if w is None and spec and not legacy:
            asset_id = spec.get("asset")
            if asset_id:
                dw = _default_asset_w(asset_id, asset_types)
                if dw is not None:
                    w = dw * STAMP_SCALE
        if w is None:
            aw = _auto_stamp_w(n, atlas)
            if aw is None:
                continue
            rank_scale = 1.1 if n["rank"] == 1 else (0.85 if n["rank"] == 3 else 1)
            level_scale = 0.62 if n["level"] == 4 else 1
            w = aw * rank_scale * level_scale * STAMP_SCALE
        n["fp"] = {"w": w + 0.3, "h": w * 3.03 + 0.9}

    # 同级素材框避让（与 buildMap2dModel 的两步松弛一致）
    stamped = [n for n in nodes if n["fp"]]
    chain_sets = {n["id"]: set(n["chain"]) for n in nodes}
    pairs = []
    for i in range(len(stamped)):
        a = stamped[i]
        for j in range(i + 1, len(stamped)):
            b = stamped[j]
            if a["level"] != b["level"]:
                continue
            if b["id"] in chain_sets[a["id"]] or a["id"] in chain_sets[b["id"]]:
                continue
            pairs.append((a, b))

    def conflicts():
        out = []
        for a, b in pairs:
            fa, fb = a["fp"], b["fp"]
            cax, cay = a["x"], a["y"] - fa["h"] * 0.28
            cbx, cby = b["x"], b["y"] - fb["h"] * 0.28
            dx, dy = cbx - cax, cby - cay
            ox = (fa["w"] + fb["w"]) / 2 + 0.2 - abs(dx)
            oy = (fa["h"] + fb["h"]) / 2 + 0.2 - abs(dy)
            if ox > 0 and oy > 0:
                out.append((a, fa, b, fb, dx, dy, ox, oy))
        return out

    def apply_pair(a, b, cand_x, cand_y):
        """尝试一对节点的两种推动方向；优先重叠更小的轴，被边界挡住就换另一轴。"""
        ax0, ay0, bx0, by0 = a["x"], a["y"], b["x"], b["y"]

        def run(cand):
            a["x"], a["y"], b["x"], b["y"] = ax0, ay0, bx0, by0
            ax, ay, bx, by = cand
            move_clamped(a, ax0 + ax, ay0 + ay)
            move_clamped(b, bx0 + bx, by0 + by)
            return (abs(a["x"] - ax0) + abs(a["y"] - ay0)
                    + abs(b["x"] - bx0) + abs(b["y"] - by0)), (a["x"], a["y"], b["x"], b["y"])

        want_x = abs(cand_x[0]) + abs(cand_x[2])
        want_y = abs(cand_y[0]) + abs(cand_y[2])
        first, second = ((cand_x, want_x), (cand_y, want_y)) if ox <= oy else ((cand_y, want_y), (cand_x, want_x))
        moved1, pos1 = run(first[0])
        if moved1 >= first[1] * 0.98:
            return
        moved2, pos2 = run(second[0])
        chosen = pos2 if moved2 > moved1 else pos1
        a["x"], a["y"], b["x"], b["y"] = chosen

    for _ in range(80):
        lst = conflicts()
        if not lst:
            break
        for a, fa, b, fb, dx, dy, ox, oy in lst:
            sx = (1 if dx >= 0 else -1) * (ox / 2 + 0.02)
            sy = (1 if dy >= 0 else -1) * (oy / 2 + 0.02)
            apply_pair(a, b, (-sx, 0, sx, 0), (0, -sy, 0, sy))

    def apply_single(small, big, cand_x, cand_y):
        """小框让大框：优先重叠更小的轴，被边界挡住就换另一轴。"""
        x0, y0 = small["x"], small["y"]

        def run(cand):
            small["x"], small["y"] = x0, y0
            move_clamped(small, x0 + cand[0], y0 + cand[1])
            return abs(small["x"] - x0) + abs(small["y"] - y0), (small["x"], small["y"])

        want_x = abs(cand_x[0]) + abs(cand_x[1])
        want_y = abs(cand_y[0]) + abs(cand_y[1])
        first, second = ((cand_x, want_x), (cand_y, want_y)) if ox <= oy else ((cand_y, want_y), (cand_x, want_x))
        moved1, pos1 = run(first[0])
        if moved1 >= first[1] * 0.98:
            return
        moved2, pos2 = run(second[0])
        chosen = pos2 if moved2 > moved1 else pos1
        small["x"], small["y"] = chosen

    for _ in range(80):
        lst = conflicts()
        if not lst:
            break
        for a, fa, b, fb, dx, dy, ox, oy in lst:
            a_big = fa["w"] * fa["h"] >= fb["w"] * fb["h"]
            big, small = (a, b) if a_big else (b, a)
            cand_x = ((1 if small["x"] >= big["x"] else -1) * (ox + 0.02), 0)
            cand_y = (0, (1 if small["y"] >= big["y"] else -1) * (oy + 0.02))
            apply_single(small, big, cand_x, cand_y)

    if ml.get("canvasMode", "bounded") != "free":
        for n in nodes:
            n["x"] = max(2.0, min(98.0, n["x"]))
            n["y"] = max(3.0, min(97.0, n["y"]))

    # L4 收进最近的 L3+ 祖先
    node_by_id = {n["id"]: n for n in nodes}
    for n in sorted((x for x in nodes if x["level"] == 4), key=lambda x: len(x["chain"])):
        anchor = next((node_by_id[a] for a in n["chain"][1:]
                       if a in node_by_id and node_by_id[a]["level"] >= 3), None)
        if not anchor:
            continue
        dx, dy = n["x"] - anchor["x"], n["y"] - anchor["y"]
        d = math.hypot(dx, dy)
        if d <= 2.2:
            continue
        ang = math.atan2(dy, dx) if d > 0.01 else 0.6
        move_clamped(n, anchor["x"] + math.cos(ang) * 2.2, anchor["y"] + math.sin(ang) * 2.2)
    return nodes, by_id, levels, ml


def _derive_l1_from_nodes(nodes, by_id, levels, ml) -> list:
    # L1 节点坐标（不含素材外框）；有手写 L1 轮廓的层不派生
    authored_l1 = set()
    for r in ml.get("regions") or []:
        if not isinstance(r, dict):
            continue
        layer = r.get("layer")
        poly = r.get("polygon")
        if layer in by_id and levels.get(layer) == 1 and isinstance(poly, list) and len(poly) >= 3:
            authored_l1.add(layer)
    l1_points: dict = {}
    for n in nodes:
        l1 = next((a for a in n["chain"] if levels.get(a) == 1), None)
        if not l1:
            continue
        l1_points.setdefault(l1, []).append([n["x"], n["y"]])

    out = []
    for l1_id, pts in l1_points.items():
        if l1_id in authored_l1:
            continue
        poly = ensure_min_size(round_region_polygon(_buffered_hull(pts, L1_MARGIN)),
                               REGION_MIN_WIDTH, REGION_MIN_HEIGHT, l1_id)
        if len(poly) < 3:
            continue
        place = by_id[l1_id]
        branch = place.get("branch")
        out.append({
            "id": "r_auto_" + l1_id, "name": place.get("name") or l1_id,
            "shape": "sea" if branch == "ocean" else ("void" if branch == "realm" else "land"),
            "layer": l1_id, "level": 1, "derived": True, "surface": True,
            "polygon": poly,
        })
    return out


def derive_l1_regions(data: dict, levels: dict = None, asset_types: dict = None) -> list:
    """返回渲染期会生成的派生 L1 区块（不含已有手写 L1 轮廓的层）。"""
    nodes, by_id, levels, ml = resolve_nodes(data, levels, asset_types)
    if not nodes:
        return []
    return _derive_l1_from_nodes(nodes, by_id, levels, ml)


def _region_contains(r: dict, x: float, y: float) -> bool:
    """区块是否包含点；与 viewer 的 `map2dRegionContains` 一样支持 parts 与 holes。"""
    parts = r.get("parts") if isinstance(r.get("parts"), list) and r.get("parts") else None
    if not parts:
        poly = r.get("polygon")
        if not isinstance(poly, list) or len(poly) < 3:
            return False
        holes = r.get("holes") if isinstance(r.get("holes"), list) else []
        parts = [{"polygon": poly, "holes": holes}]
    for part in parts:
        poly = part.get("polygon") if isinstance(part, dict) else None
        if not isinstance(poly, list) or len(poly) < 3:
            continue
        if not point_in_poly(x, y, poly):
            continue
        holes = part.get("holes") if isinstance(part, dict) and isinstance(part.get("holes"), list) else []
        if any(point_in_poly(x, y, h) for h in holes if isinstance(h, list) and len(h) >= 3):
            continue
        return True
    return False


def find_nodes_outside_regions(data: dict, regions: list = None, levels: dict = None,
                               asset_types: dict = None) -> list:
    """找出最终渲染位置不在所属区块边界内的节点。

    所属区块沿用 viewer 的 `map2dBlockRegionOf`：自身或祖先地点匹配到的最深区块
    （按解析后的区域地点层级）。`regions` 省略时使用手写 `regions` + 派生 L1。
    """
    nodes, by_id, levels, ml = resolve_nodes(data, levels, asset_types)
    if not nodes or ml is None:
        return []
    places_list = list(by_id.values())
    if regions is None:
        authored = [canonical_region(r) for r in ml.get("regions") or [] if isinstance(r, dict)]
        authored = apply_local_bulges_to_regions(authored, nodes, by_id)
        regions = authored + _derive_l1_from_nodes(nodes, by_id, levels, ml)
    candidates = []
    for r in regions or []:
        if not isinstance(r, dict):
            continue
        own = _region_place(r, by_id, places_list)
        lv = own.get("level") if own else None
        if own and lv is None:
            lv = levels.get(own.get("id"))
        if not own:
            lv = r.get("level") or levels.get(r.get("layer"))
        if lv not in (1, 2, 3, 4):
            continue
        has_poly = isinstance(r.get("polygon"), list) and len(r["polygon"]) >= 3
        has_parts = any(isinstance(part, dict) and isinstance(part.get("polygon"), list)
                        and len(part["polygon"]) >= 3 for part in (r.get("parts") or []))
        if not (has_poly or has_parts):
            continue
        candidates.append((r, own, lv))
    out = []
    for n in nodes:
        chain = set(n["chain"])
        best, best_lv = None, -1
        for r, own, lv in candidates:
            hit = r.get("layer") == n["id"] or (own and own.get("id") in chain)
            if not hit:
                continue
            if lv > best_lv:
                best, best_lv = (r, own, lv), lv
        if not best:
            continue
        r, own, lv = best
        if _region_contains(r, n["x"], n["y"]):
            continue
        out.append({"node": n, "region": r, "region_place": own, "level": lv})
    return out
