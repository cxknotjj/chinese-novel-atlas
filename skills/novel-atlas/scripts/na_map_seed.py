# 由 scripts/sync_skills.py 从 scripts/novel_atlas/map/seed.py 生成，请勿手改。
"""首次建图：从 places 的父子关系铺出 map_layout.nodes。"""

from __future__ import annotations

import math

from .common import is_num, point_in_poly
from .contracts import canvas_size


def _is_map_root(p: dict) -> bool:
    return bool(p.get("map_layer")) or p.get("level") == 1


def _map_root_of(pid: str, by_id: dict[str, dict]) -> str | None:
    cur, seen = by_id.get(pid), set()
    while cur and cur.get("id") not in seen:
        seen.add(cur["id"])
        if _is_map_root(cur):
            return cur["id"]
        cur = by_id.get(cur.get("parent"))
    return None


def _hash01(text: str) -> float:
    return (sum(ord(c) * (i + 1) for i, c in enumerate(text)) % 10000) / 10000


def _clamp_pct(v: float, hi: float) -> float:
    return max(1.0, min(hi - 1.0, v))


def seed_nodes(data: dict, levels=(2,), layer: str | None = None,
               min_dist: float = 4.5) -> tuple[list[dict], list[tuple[str, str]]]:
    """从 places 给已有地图层补缺失节点；只补不覆盖，返回 (新增, 跳过原因)。"""
    ml = data.get("map_layout") or {}
    W, H = canvas_size(ml)
    places = data.get("places") or []
    by_id = {p["id"]: p for p in places if p.get("id")}
    nodes = list(ml.get("nodes") or [])
    node_by_place = {n.get("place"): n for n in nodes}
    layers = {r.get("layer") for r in ml.get("regions") or [] if r.get("layer")}
    layers |= {n.get("layer") for n in nodes if n.get("layer")}
    polygons: dict[str, list] = {}
    for r in ml.get("regions") or []:
        lid, poly = r.get("layer"), r.get("polygon")
        if lid and isinstance(poly, list) and len(poly) >= 3:
            polygons.setdefault(lid, []).append(poly)

    targets = []
    skipped: list[tuple[str, str]] = []
    for p in places:
        pid, lv = p.get("id"), p.get("level")
        if not pid or pid in node_by_place or lv not in levels or p.get("virtual"):
            continue
        root = _map_root_of(pid, by_id)
        if not root or root not in layers:
            continue
        if layer and root != layer:
            continue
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
        targets.append((p, root, ax, ay))

    targets.sort(key=lambda t: (t[0].get("first_ch") or 9999, t[0].get("name") or ""))
    occupied = [(n["x"], n["y"]) for n in nodes if is_num(n.get("x")) and is_num(n.get("y"))]
    added = []
    for p, root, ax, ay in targets:
        polys = polygons.get(root) or []
        base = _hash01(p["id"]) * 2 * math.pi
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
            skipped.append((p["id"], "找不到不与现有节点冲突的位置"))
            continue
        added.append({"place": p["id"], "x": placed[0], "y": placed[1],
                      "layer": root, "rank": 2, "label": True})
        occupied.append(placed)
    return added, skipped
