# 由 scripts/sync_skills.py 从 scripts/novel_atlas/map/common.py 生成，请勿手改。
"""地图模块共用的数值判定（审计与播种都要用）。"""


def is_num(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def in_pct(v) -> bool:
    return is_num(v) and 0 <= v <= 100


def _is_int(v) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


def point_in_poly(x: float, y: float, poly: list) -> bool:
    """射线法：点是否在闭合多边形内（0–100 画布坐标）。"""
    inside = False
    n = len(poly)
    for i in range(n):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % n]
        if (y1 > y) != (y2 > y):
            xin = (x2 - x1) * (y - y1) / (y2 - y1 + 1e-12) + x1
            if x < xin:
                inside = not inside
    return inside


def poly_centroid(poly: list):
    """多边形面积质心；退化时退回顶点平均。与 JS `atlasPolyCentroid` 同口径。"""
    n = len(poly)
    area = cx = cy = 0.0
    for i in range(n):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % n]
        cr = x1 * y2 - x2 * y1
        area += cr
        cx += (x1 + x2) * cr
        cy += (y1 + y2) * cr
    if abs(area) < 1e-9:
        return sum(p[0] for p in poly) / n, sum(p[1] for p in poly) / n
    return cx / (3 * area), cy / (3 * area)


def ray_poly_radius(poly: list, cx: float, cy: float, dx: float, dy: float) -> float:
    """从 (cx,cy) 沿 (dx,dy) 的射线到多边形边界的最近交点距离；无交点返回 0。"""
    best = None
    n = len(poly)
    for i in range(n):
        ax, ay = poly[i]
        bx, by = poly[(i + 1) % n]
        ex, ey = bx - ax, by - ay
        den = dx * ey - dy * ex
        if abs(den) < 1e-12:
            continue
        qx, qy = ax - cx, ay - cy
        t = (qx * ey - qy * ex) / den
        u = (qx * dy - qy * dx) / den
        if t > 1e-9 and -1e-9 <= u <= 1 + 1e-9:
            if best is None or t < best:
                best = t
    return best if best is not None else 0.0
