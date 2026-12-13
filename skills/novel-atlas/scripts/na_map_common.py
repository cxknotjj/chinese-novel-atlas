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
