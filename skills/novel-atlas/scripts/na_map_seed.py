# 由 scripts/sync_skills.py 从 scripts/novel_atlas/map/seed.py 生成，请勿手改。
"""给 map_layout 里还没有的地点落位：skeleton 增量对齐时补缺失节点用。"""

from __future__ import annotations

import math

from .common import is_num, point_in_poly
from .contracts import canvas_size


def _hash01(text: str) -> float:
    return (sum(ord(c) * (i + 1) for i, c in enumerate(text)) % 10000) / 10000


def _clamp_pct(v: float, hi: float) -> float:
    return max(1.0, min(hi - 1.0, v))


def seed_nodes(layout: dict, places: list, wanted: list[dict],
               min_dist: float = 4.5) -> tuple[list[dict], list[tuple[str, str]]]:
    """给 wanted（枚举出的占位节点）里 layout 还没有的地点落位，返回 (新增节点, 跳过原因)。

    只补不覆盖：现有节点的坐标一律不动。锚点依次取父级节点、子节点重心、层区域多边形
    中心、同层节点重心；围绕锚点按环找空位，环都不行时在层区域多边形内按离锚点最近的
    自由网格点兜底，全程避开已有节点与本次已落的节点。层内既没有多边形也没有同层节点
    时没有锚点，跳过并给出原因。新增节点沿用 wanted 里的 layer / rank / label。
    """
    W, H = canvas_size(layout)
    by_id = {p["id"]: p for p in places if p.get("id")}
    nodes = list(layout.get("nodes") or [])
    node_by_place = {n.get("place"): n for n in nodes}
    polygons: dict[str, list] = {}
    for r in layout.get("regions") or []:
        lid, poly = r.get("layer"), r.get("polygon")
        if lid and isinstance(poly, list) and len(poly) >= 3:
            polygons.setdefault(lid, []).append(poly)

    targets = []
    skipped: list[tuple[str, str]] = []
    for node in wanted:
        pid, root = node["place"], node["layer"]
        if pid in node_by_place:
            continue
        p = by_id[pid]
        parent_node = node_by_place.get(p.get("parent") or "")
        child_nodes = [node_by_place[c["id"]] for c in places
                       if c.get("parent") == pid and c["id"] in node_by_place]
        if parent_node:
            ax, ay = parent_node["x"], parent_node["y"]
        elif child_nodes:
            ax = sum(n["x"] for n in child_nodes) / len(child_nodes)
            ay = sum(n["y"] for n in child_nodes) / len(child_nodes)
        else:
            polys = polygons.get(root) or []
            if polys:
                xs = [pt[0] for poly in polys for pt in poly]
                ys = [pt[1] for poly in polys for pt in poly]
                ax, ay = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
            else:
                siblings = [n for n in nodes if n.get("layer") == root]
                if not siblings:
                    skipped.append((pid, "没有区域多边形，也没有同层节点作锚点"))
                    continue
                ax = sum(n["x"] for n in siblings) / len(siblings)
                ay = sum(n["y"] for n in siblings) / len(siblings)
        targets.append((node, p, root, ax, ay))

    targets.sort(key=lambda t: (t[1].get("first_ch") or 9999, t[1].get("name") or ""))
    occupied = [(n["x"], n["y"]) for n in nodes if is_num(n.get("x")) and is_num(n.get("y"))]
    added = []
    for node, p, root, ax, ay in targets:
        polys = polygons.get(root) or []
        base = _hash01(node["place"]) * 2 * math.pi
        placed = None
        # 先在锚点周围按环找；环不够时再在整层多边形里按离锚点近的网格点兜底。
        for ring in (5, 8, 12, 16, 20, 26, 32, 38, 44):
            for k in range(24):
                ang = base + k * 2 * math.pi / 24
                x = _clamp_pct(ax + math.cos(ang) * ring, W)
                y = _clamp_pct(ay + math.sin(ang) * ring, H)
                if polys and not any(point_in_poly(x, y, poly) for poly in polys):
                    continue
                if any(math.hypot(x - ox, y - oy) < min_dist for ox, oy in occupied):
                    continue
                placed = (round(x, 1), round(y, 1))
                break
            if placed:
                break
        if not placed:
            grid = []
            for x in range(2, int(W) - 1, 3):
                for y in range(2, int(H) - 1, 3):
                    if polys and not any(point_in_poly(x, y, poly) for poly in polys):
                        continue
                    if any(math.hypot(x - ox, y - oy) < min_dist for ox, oy in occupied):
                        continue
                    grid.append((math.hypot(x - ax, y - ay), x, y))
            if grid:
                grid.sort()
                _, x, y = grid[0]
                placed = (float(x), float(y))
        if not placed:
            skipped.append((node["place"], "找不到不与现有节点冲突的位置"))
            continue
        added.append({**node, "x": placed[0], "y": placed[1]})
        occupied.append(placed)
    return added, skipped
