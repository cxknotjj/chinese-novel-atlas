# 由 scripts/sync_skills.py 从 scripts/novel_atlas/map/overlap.py 生成，请勿手改。
"""同 level 区块重叠检查：手写 `map_layout.regions` 多边形采样求交。

渲染侧在 `template/50-map-model.js` 用同一口径计算（64×64 采样、占较小块比例）；
这里只依赖 Python 标准库，兼容非凸多边形。派生的 L2 区块由像素场生成、同父区域互斥，
不在审计范围内。
"""

from __future__ import annotations

from .common import point_in_poly
from .contracts import REGION_OVERLAP_GRID, REGION_OVERLAP_MIN_RATIO


def polygon_area(poly) -> float:
    """鞋带公式，返回绝对面积。"""
    if not isinstance(poly, list) or len(poly) < 3:
        return 0.0
    total = 0.0
    n = len(poly)
    for i in range(n):
        p, q = poly[i], poly[(i + 1) % n]
        total += p[0] * q[1] - q[0] * p[1]
    return abs(total / 2)


def polygon_bbox(poly):
    xs = [p[0] for p in poly]
    ys = [p[1] for p in poly]
    return min(xs), min(ys), max(xs), max(ys)


def _valid_poly(poly) -> bool:
    return (isinstance(poly, list) and len(poly) >= 3
            and all(isinstance(p, list) and len(p) == 2
                    and all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in p)
                    for p in poly))


def region_parts(r: dict) -> list:
    """区块的片列表：优先 `parts`，否则退回单个 `polygon`（可带 holes）。"""
    if not isinstance(r, dict):
        return []
    parts = r.get("parts")
    if isinstance(parts, list) and parts:
        return [p for p in parts if isinstance(p, dict) and _valid_poly(p.get("polygon"))]
    poly = r.get("polygon")
    if _valid_poly(poly):
        holes = r.get("holes") if isinstance(r.get("holes"), list) else []
        return [{"polygon": poly, "holes": [h for h in holes if _valid_poly(h)]}]
    return []


def region_contains(r: dict, x: float, y: float) -> bool:
    for part in region_parts(r):
        if not point_in_poly(x, y, part["polygon"]):
            continue
        if any(point_in_poly(x, y, h) for h in part.get("holes") or [] if _valid_poly(h)):
            continue
        return True
    return False


def region_area(r: dict) -> float:
    total = 0.0
    for part in region_parts(r):
        a = polygon_area(part["polygon"])
        for h in part.get("holes") or []:
            if _valid_poly(h):
                a -= polygon_area(h)
        total += max(0.0, a)
    return total


def region_bbox(r: dict):
    pts = [p for part in region_parts(r) for p in part["polygon"]]
    if not pts:
        return None
    return polygon_bbox(pts)


def region_overlap_ratio(ra: dict, rb: dict, grid: int = REGION_OVERLAP_GRID):
    """多片区块的并集求交：返回 (交集面积, 交集面积 / 较小块面积)。"""
    area_a, area_b = region_area(ra), region_area(rb)
    denom = min(area_a, area_b)
    if denom <= 0:
        return 0.0, 0.0
    bb_a, bb_b = region_bbox(ra), region_bbox(rb)
    if not bb_a or not bb_b:
        return 0.0, 0.0
    x0, y0 = max(bb_a[0], bb_b[0]), max(bb_a[1], bb_b[1])
    x1, y1 = min(bb_a[2], bb_b[2]), min(bb_a[3], bb_b[3])
    if x1 <= x0 or y1 <= y0:
        return 0.0, 0.0
    dx, dy = (x1 - x0) / grid, (y1 - y0) / grid
    hit = 0
    for j in range(grid):
        y = y0 + (j + 0.5) * dy
        for i in range(grid):
            x = x0 + (i + 0.5) * dx
            if region_contains(ra, x, y) and region_contains(rb, x, y):
                hit += 1
    inter = min(hit * dx * dy, denom)
    return inter, inter / denom


def overlap_ratio(poly_a, poly_b, grid: int = REGION_OVERLAP_GRID):
    """返回 (交集面积, 交集面积 / 较小块面积)。包围盒不相交时直接返回 0。"""
    if not _valid_poly(poly_a) or not _valid_poly(poly_b):
        return 0.0, 0.0
    area_a, area_b = polygon_area(poly_a), polygon_area(poly_b)
    denom = min(area_a, area_b)
    if denom <= 0:
        return 0.0, 0.0
    ax0, ay0, ax1, ay1 = polygon_bbox(poly_a)
    bx0, by0, bx1, by1 = polygon_bbox(poly_b)
    x0, y0 = max(ax0, bx0), max(ay0, by0)
    x1, y1 = min(ax1, bx1), min(ay1, by1)
    if x1 <= x0 or y1 <= y0:
        return 0.0, 0.0
    dx, dy = (x1 - x0) / grid, (y1 - y0) / grid
    hit = 0
    for j in range(grid):
        y = y0 + (j + 0.5) * dy
        for i in range(grid):
            x = x0 + (i + 0.5) * dx
            if point_in_poly(x, y, poly_a) and point_in_poly(x, y, poly_b):
                hit += 1
    # 采样在边界会有误差，交集面积不超过较小块本身
    inter = min(hit * dx * dy, denom)
    return inter, inter / denom


def is_descendant(place_id: str, ancestor_id: str, place_by_id: dict) -> bool:
    """place_id 是否在 ancestor_id 的子树里（严格后代，不含自身）。"""
    cur = place_by_id.get(place_id)
    seen = set()
    while cur and cur.get("parent") and cur["parent"] in place_by_id and cur["parent"] not in seen:
        if cur["parent"] == ancestor_id:
            return True
        seen.add(cur["parent"])
        cur = place_by_id[cur["parent"]]
    return False


def _region_place(r: dict, place_by_id: dict, places: list):
    """区域对应的地点：区域名就是层根名时用层根；否则允许指向层内子地点
    （例如 `layer: p_nanjiang`、`name: 青茅山` 的南疆子区域）。"""
    layer = r.get("layer")
    layer_p = place_by_id.get(layer)
    if not layer_p:
        return None
    name = r.get("name")
    if not name or name == layer_p.get("name"):
        return layer_p
    cands = [p for p in places
             if isinstance(p, dict) and p.get("name") == name
             and (p.get("id") == layer or is_descendant(p.get("id"), layer, place_by_id))]
    if not cands:
        return layer_p
    cands.sort(key=lambda p: (p.get("level") or 0,
                              len(_ancestors(p.get("id"), place_by_id))))
    return cands[-1]


def _ancestors(place_id: str, place_by_id: dict) -> list:
    out, seen = [], set()
    cur = place_by_id.get(place_id)
    while cur and cur.get("parent") and cur["parent"] in place_by_id and cur["parent"] not in seen:
        seen.add(cur["parent"])
        cur = place_by_id[cur["parent"]]
        out.append(cur.get("id"))
    return out


def find_region_overlaps(regions, levels: dict = None, places: list = None,
                         min_ratio: float = REGION_OVERLAP_MIN_RATIO,
                         grid: int = REGION_OVERLAP_GRID):
    """同一 level 且无祖先/后代关系的手写区域两两检查，返回超过阈值的重叠对。

    传 `places` 时按区域名解析它自己的地点（同 layer 的子区域按子地点 level 算，
    父区块包住子区域不算重叠）；不传时退回按 layer 的 level 分组。
    """
    place_by_id = {p.get("id"): p for p in places or [] if isinstance(p, dict) and p.get("id")}
    levels = levels or {}
    items = []
    for r in regions or []:
        if not isinstance(r, dict):
            continue
        layer = r.get("layer")
        if places is not None:
            own = _region_place(r, place_by_id, places)
            lv = own.get("level") if own else None
            if own and lv is None and levels:
                lv = levels.get(own.get("id"))
        else:
            own, lv = None, levels.get(layer)
        if lv not in (1, 2, 3, 4):
            continue
        if not region_parts(r):
            continue
        area = region_area(r)
        bb = region_bbox(r)
        if area <= 0 or not bb:
            continue
        items.append((r, lv, own, r, area, bb))
    out = []
    for i in range(len(items)):
        a, lv_a, own_a, pa, area_a, bb_a = items[i]
        for j in range(i + 1, len(items)):
            b, lv_b, own_b, pb, area_b, bb_b = items[j]
            if lv_a != lv_b:
                continue
            if own_a and own_b and (own_a.get("id") == own_b.get("id")
                                    or is_descendant(own_a.get("id"), own_b.get("id"), place_by_id)
                                    or is_descendant(own_b.get("id"), own_a.get("id"), place_by_id)):
                continue
            if (min(bb_a[2], bb_b[2]) <= max(bb_a[0], bb_b[0])
                    or min(bb_a[3], bb_b[3]) <= max(bb_a[1], bb_b[1])):
                continue
            inter, ratio = region_overlap_ratio(pa, pb, grid=grid)
            if ratio >= min_ratio:
                out.append({"a": a, "b": b, "level": lv_a, "area": inter, "ratio": ratio})
    return out
