# 由 scripts/sync_skills.py 从 scripts/novel_atlas/map/overlap.py 生成，请勿手改。
"""同级区块重叠检查：手写 `map_layout.regions` 多边形采样求交。

渲染侧在 `template/50-map-model.js` 用同一口径计算（64×64 采样、占较小块比例）；
这里只依赖 Python 标准库，兼容非凸多边形。派生的 L2 区块由像素场生成、同级互斥，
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


def find_region_overlaps(regions, levels: dict, min_ratio: float = REGION_OVERLAP_MIN_RATIO,
                         grid: int = REGION_OVERLAP_GRID):
    """同一 level 的手写区域两两检查，返回超过阈值的重叠对（按区域顺序稳定输出）。"""
    items = []
    for r in regions or []:
        if not isinstance(r, dict):
            continue
        layer = r.get("layer")
        lv = levels.get(layer)
        if lv not in (1, 2):
            continue
        poly = r.get("polygon")
        if not _valid_poly(poly):
            continue
        area = polygon_area(poly)
        if area <= 0:
            continue
        items.append((r, lv, poly, area, polygon_bbox(poly)))
    out = []
    for i in range(len(items)):
        a, lv_a, pa, area_a, bb_a = items[i]
        for j in range(i + 1, len(items)):
            b, lv_b, pb, area_b, bb_b = items[j]
            if lv_a != lv_b:
                continue
            if (min(bb_a[2], bb_b[2]) <= max(bb_a[0], bb_b[0])
                    or min(bb_a[3], bb_b[3]) <= max(bb_a[1], bb_b[1])):
                continue
            inter, ratio = overlap_ratio(pa, pb, grid=grid)
            if ratio >= min_ratio:
                out.append({"a": a, "b": b, "level": lv_a, "area": inter, "ratio": ratio})
    return out
