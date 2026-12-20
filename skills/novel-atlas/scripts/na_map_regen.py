# 由 scripts/sync_skills.py 从 scripts/novel_atlas/map/regen.py 生成，请勿手改。
"""一键重生成整张 2D 地图的几何内容（可选，由 `map_organic.py --all` 调用）。

按种子重排全部节点、重生成区块底形、地形、路线曲线、区域/势力标签与自由景物位置；
地点/区域名称、层级、rank/label、路线端点与标签、stamp/marker 配置等叙事语义保持不变。
结果可复现：同一 seed 逐字节一致，换 seed 整张地图几何变化。
"""

from __future__ import annotations

import copy
import hashlib
import math
import random
from collections import defaultdict

from .common import point_in_poly, poly_centroid
from .organic import _hull, apply_organic_layout
from .overlap import _region_place, is_descendant

MARGIN = 6.0
L1_GUTTER = 8.0
SUB_GUTTER = 10.0
NODE_INSET = 6.0
MIN_DIST_STAMP = 3.0
MIN_DIST_LABEL = 2.4
MIN_DIST_PLAIN = 1.7


def _seed_int(seed, key: str) -> int:
    text = key if seed in (None, "") else f"{key}:{seed}"
    return int(hashlib.md5(text.encode("utf-8")).hexdigest()[:8], 16)


def _l1_of(pid, by_id):
    cur, seen = by_id.get(pid), set()
    while cur and cur.get("id") not in seen:
        seen.add(cur["id"])
        if cur.get("level") == 1:
            return cur["id"]
        cur = by_id.get(cur.get("parent"))
    return None


def _treemap(rect, items, rng, gutter):
    """按权重把矩形切成互不重叠的小矩形；items 为 `[(key, weight)]`。"""
    if len(items) == 1:
        return {items[0][0]: rect}
    total = sum(w for _, w in items)
    order = list(items)
    rng.shuffle(order)
    order.sort(key=lambda it: -it[1])
    g1, g2, w1, w2 = [], [], 0.0, 0.0
    for it in order:
        if not g1 or (g2 and w1 <= w2):
            g1.append(it)
            w1 += it[1]
        else:
            g2.append(it)
            w2 += it[1]
    if not g2:
        g2.append(g1.pop())
    if rng.random() < 0.5:
        g1, g2 = g2, g1
        w1, w2 = w2, w1
    x0, y0, x1, y1 = rect
    frac = w1 / total if total > 0 else 0.5
    half = gutter / 2
    w, h = x1 - x0, y1 - y0
    if abs(w - h) / max(w, h, 1e-9) < 0.35:
        vertical = rng.random() < 0.5
    else:
        vertical = w >= h
    if vertical:
        mid = x0 + w * frac
        r1, r2 = (x0, y0, mid - half, y1), (mid + half, y0, x1, y1)
    else:
        mid = y0 + h * frac
        r1, r2 = (x0, y0, x1, mid - half), (x0, mid + half, x1, y1)
    out = _treemap(r1, g1, rng, gutter)
    out.update(_treemap(r2, g2, rng, gutter))
    return out


def _inner_rect(rect, inset):
    x0, y0, x1, y1 = rect
    ix0, iy0, ix1, iy1 = x0 + inset, y0 + inset, x1 - inset, y1 - inset
    if ix1 - ix0 < 2.0:
        ix0, ix1 = x0, x1
    if iy1 - iy0 < 2.0:
        iy0, iy1 = y0, y1
    return ix0, iy0, ix1, iy1


def _clamp(v):
    return max(0.0, min(100.0, v))


def _min_dist(node, stamped):
    if node.get("place") in stamped:
        return MIN_DIST_STAMP
    if node.get("label") is False:
        return MIN_DIST_PLAIN
    return MIN_DIST_LABEL


def _far_enough(x, y, placed, md):
    md2 = md * md
    for px, py in placed.values():
        dx, dy = x - px, y - py
        if dx * dx + dy * dy < md2:
            return False
    return True


def _around(ax, ay, rect, placed, md, rng):
    ix0, iy0, ix1, iy1 = _inner_rect(rect, NODE_INSET)
    base = rng.uniform(0, math.tau)
    for r in (2.4, 3.4, 4.6, 6.0, 7.6, 9.5, 11.8, 14.5, 17.5, 21.0, 25.0, 30.0, 36.0):
        n = min(28, max(8, int(math.tau * r / max(md, 1.2))))
        for k in range(n):
            ang = base + k * math.tau / n + rng.uniform(-0.12, 0.12)
            x = ax + math.cos(ang) * r
            y = ay + math.sin(ang) * r
            if not (ix0 <= x <= ix1 and iy0 <= y <= iy1):
                continue
            if _far_enough(x, y, placed, md):
                return x, y
    return None


def _random_in_rect(rect, placed, md, rng, tries=240):
    ix0, iy0, ix1, iy1 = _inner_rect(rect, NODE_INSET)
    for _ in range(tries):
        x, y = rng.uniform(ix0, ix1), rng.uniform(iy0, iy1)
        if _far_enough(x, y, placed, md):
            return x, y
    best = None
    for _ in range(80):
        x, y = rng.uniform(ix0, ix1), rng.uniform(iy0, iy1)
        d = min((math.hypot(x - px, y - py) for px, py in placed.values()), default=999.0)
        if best is None or d > best[0]:
            best = (d, x, y)
    return (best[1], best[2]) if best else ((ix0 + ix1) / 2, (iy0 + iy1) / 2)


def _place_nodes(nodes, rect, by_id, placed, rng, stamped):
    ids = {n["place"] for n in nodes}
    children = defaultdict(list)
    roots = []
    for n in nodes:
        parent = by_id.get(n.get("place"), {}).get("parent")
        if parent in ids:
            children[parent].append(n)
        else:
            roots.append(n)
    order = lambda n: (n.get("rank", 2), n["place"])
    roots.sort(key=order)
    for kids in children.values():
        kids.sort(key=order)

    ix0, iy0, ix1, iy1 = _inner_rect(rect, NODE_INSET)
    area = max(1.0, (ix1 - ix0) * (iy1 - iy0))
    step = max(3.0, math.sqrt(area / max(len(roots), 1)) * 0.85)
    cols = max(1, int(math.ceil((ix1 - ix0) / step)))
    rows = max(1, int(math.ceil((iy1 - iy0) / step)))
    grid = []
    for r in range(rows):
        for c in range(cols):
            grid.append((ix0 + (c + 0.5) * (ix1 - ix0) / cols,
                         iy0 + (r + 0.5) * (iy1 - iy0) / rows))
    rng.shuffle(grid)

    def place_root(node):
        md = _min_dist(node, stamped)
        for x, y in grid:
            if _far_enough(x, y, placed, md):
                placed[node["place"]] = (round(_clamp(x), 1), round(_clamp(y), 1))
                return
        x, y = _random_in_rect(rect, placed, md, rng)
        placed[node["place"]] = (round(_clamp(x), 1), round(_clamp(y), 1))

    for node in roots:
        place_root(node)
    queue = list(roots)
    while queue:
        parent = queue.pop(0)
        ax, ay = placed[parent["place"]]
        for child in children.get(parent["place"], []):
            md = _min_dist(child, stamped)
            pos = _around(ax, ay, rect, placed, md, rng)
            if pos is None:
                pos = _random_in_rect(rect, placed, md * 0.7, rng)
            placed[child["place"]] = (round(_clamp(pos[0]), 1), round(_clamp(pos[1]), 1))
            queue.append(child)
    for node in nodes:
        if node["place"] not in placed:
            place_root(node)


def _place_group(nodes, rect, root_place, layout, by_id, places, placed, seed, stamped, rng):
    """在 rect 内摆一组节点；若组内有子区块（如 L1 下的 L3 子区域）先切出独立子矩形。"""
    subs = []
    for r in layout.get("regions") or []:
        if not isinstance(r, dict):
            continue
        own = _region_place(r, by_id, places)
        if not own:
            continue
        oid = own.get("id")
        if oid == root_place or not is_descendant(oid, root_place, by_id):
            continue
        sub_nodes = [n for n in nodes
                     if n["place"] == oid or is_descendant(n["place"], oid, by_id)]
        if sub_nodes:
            subs.append((r, sub_nodes))
    if not subs:
        _place_nodes(nodes, rect, by_id, placed, rng, stamped)
        return
    taken = set()
    for _, sub_nodes in subs:
        taken.update(n["place"] for n in sub_nodes)
    rest = [n for n in nodes if n["place"] not in taken]
    items = [(("sub", r.get("id")), max(len(sub_nodes), 4) ** 0.6)
             for r, sub_nodes in subs]
    if rest:
        items.append((("rest", root_place), max(len(rest), 4) ** 0.6))
    if len(items) == 1:
        cells = {items[0][0]: rect}
    else:
        cells = _treemap(rect, items, rng, SUB_GUTTER)
    for r, sub_nodes in subs:
        _place_nodes(sub_nodes, cells[("sub", r.get("id"))], by_id, placed, rng, stamped)
    if rest:
        _place_nodes(rest, cells[("rest", root_place)], by_id, placed, rng, stamped)


def _layout_nodes(layout, places, by_id, seed):
    nodes = [n for n in layout.get("nodes") or [] if isinstance(n, dict) and n.get("place")]
    if not nodes:
        return
    atlas = layout.get("atlas") if isinstance(layout.get("atlas"), dict) else {}
    stamped = {s.get("attach") for s in atlas.get("stamps") or []
               if isinstance(s, dict) and s.get("attach")}
    groups = defaultdict(list)
    for n in nodes:
        key = _l1_of(n.get("place"), by_id) or n.get("layer") or "@all"
        groups[key].append(n)
    canvas = (MARGIN, MARGIN, 100.0 - MARGIN, 100.0 - MARGIN)
    rng = random.Random(_seed_int(seed, "regen:l1"))
    items = [(key, max(len(ns), 4) ** 0.6) for key, ns in sorted(groups.items())]
    cells = _treemap(canvas, items, rng, L1_GUTTER)
    placed = {}
    for key, ns in sorted(groups.items()):
        grng = random.Random(_seed_int(seed, f"regen:group:{key}"))
        _place_group(ns, cells[key], key, layout, by_id, places, placed, seed, stamped, grng)
    for n in nodes:
        pos = placed.get(n.get("place"))
        if pos:
            n["x"], n["y"] = pos


def _label_point(poly):
    if not isinstance(poly, list) or len(poly) < 3:
        return None
    xs = [p[0] for p in poly]
    ys = [p[1] for p in poly]
    bb = [(min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2]
    if point_in_poly(bb[0], bb[1], poly):
        return [round(bb[0], 1), round(bb[1], 1)]
    cen = poly_centroid(poly)
    if point_in_poly(cen[0], cen[1], poly):
        return [round(cen[0], 1), round(cen[1], 1)]
    return None


def _clamp_region_polygons(layout):
    for r in layout.get("regions") or []:
        if not isinstance(r, dict):
            continue
        parts = r.get("parts")
        if isinstance(parts, list) and parts:
            for part in parts:
                if isinstance(part, dict) and isinstance(part.get("polygon"), list):
                    part["polygon"] = [[round(_clamp(p[0]), 2), round(_clamp(p[1]), 2)]
                                       for p in part["polygon"]]
            r["polygon"] = parts[0]["polygon"]
        elif isinstance(r.get("polygon"), list):
            r["polygon"] = [[round(_clamp(p[0]), 2), round(_clamp(p[1]), 2)]
                            for p in r["polygon"]]


def _update_region_labels(layout):
    for r in layout.get("regions") or []:
        if not isinstance(r, dict):
            continue
        pt = _label_point(r.get("polygon"))
        if pt:
            r["label_at"] = pt
        else:
            r.pop("label_at", None)


def _sample_interior(poly, rng, tries=120):
    xs = [p[0] for p in poly]
    ys = [p[1] for p in poly]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    for _ in range(tries):
        x, y = rng.uniform(x0, x1), rng.uniform(y0, y1)
        if point_in_poly(x, y, poly):
            return x, y
    return poly_centroid(poly)


def _terrain_region(item, regions, places, by_id, rng):
    ids = {r.get("id") for r in regions}
    rid = item.get("region")
    if rid in ids:
        return rid
    name = item.get("name") or ""
    best = None
    for p in places:
        pn = p.get("name") or ""
        if pn and pn in name and (best is None or len(pn) > len(best[0])):
            best = (pn, p)
    if best:
        pid = best[1].get("id")
        cands = []
        for r in regions:
            own = _region_place(r, by_id, places)
            if not own:
                continue
            oid = own.get("id")
            if pid == oid or is_descendant(pid, oid, by_id):
                cands.append((own.get("level") or 1, r.get("id")))
        if cands:
            cands.sort()
            return cands[-1][1]
    valid = [r.get("id") for r in regions
             if isinstance(r.get("polygon"), list) and len(r["polygon"]) >= 3]
    return rng.choice(valid) if valid else None


def _layout_terrain(layout, places, by_id, seed):
    terrain = layout.get("terrain")
    if not isinstance(terrain, dict):
        return
    regions = [r for r in layout.get("regions") or [] if isinstance(r, dict)]
    by_rid = {r.get("id"): r for r in regions}
    for coll in ("ridges", "rivers", "lakes"):
        items = terrain.get(coll)
        if not isinstance(items, list):
            continue
        for idx, item in enumerate(items):
            if not isinstance(item, dict):
                continue
            rng = random.Random(_seed_int(seed, f"regen:terrain:{coll}:{idx}:{item.get('name') or ''}"))
            rid = _terrain_region(item, regions, places, by_id, rng)
            reg = by_rid.get(rid)
            poly = reg.get("polygon") if isinstance(reg, dict) else None
            if not isinstance(poly, list) or len(poly) < 3:
                continue
            if coll == "lakes":
                cx, cy = _sample_interior(poly, rng)
                xs = [p[0] for p in poly]
                ys = [p[1] for p in poly]
                span = min(max(xs) - min(xs), max(ys) - min(ys))
                radius = max(1.2, min(3.2, span * 0.12))
                k = 9
                phases = [rng.uniform(0, math.tau) for _ in range(3)]
                amps = [rng.uniform(0.08, 0.22) for _ in range(3)]
                blob = []
                for j in range(k):
                    a = math.tau * j / k
                    rr = radius * (1 + sum(amp * math.sin((n + 2) * a + ph)
                                           for n, (amp, ph) in enumerate(zip(amps, phases))))
                    blob.append([round(_clamp(cx + math.cos(a) * rr), 1),
                                 round(_clamp(cy + math.sin(a) * rr), 1)])
                item["polygon"] = blob
            else:
                theta = rng.uniform(0, math.tau)
                pts = [_sample_interior(poly, rng) for _ in range(5)]
                pts.sort(key=lambda p: p[0] * math.cos(theta) + p[1] * math.sin(theta))
                line = [[round(_clamp(x), 1), round(_clamp(y), 1)] for x, y in pts]
                if len(line) < 2:
                    cx, cy = poly_centroid(poly)
                    line = [[round(cx, 1), round(cy, 1)], [round(_clamp(cx + 2), 1), round(cy, 1)]]
                item["points"] = line
                if not isinstance(item.get("width"), (int, float)):
                    item["width"] = 1.5
            if rid:
                item["region"] = rid


def _layout_routes(layout, seed):
    nodes = {n.get("place"): n for n in layout.get("nodes") or []
             if isinstance(n, dict) and n.get("place")}
    rng = random.Random(_seed_int(seed, "regen:routes"))
    for rt in layout.get("routes") or []:
        if not isinstance(rt, dict):
            continue
        a, b = nodes.get(rt.get("s")), nodes.get(rt.get("t"))
        if not a or not b:
            continue
        ax, ay, bx, by = a["x"], a["y"], b["x"], b["y"]
        dx, dy = bx - ax, by - ay
        dist = math.hypot(dx, dy)
        if dist < 8.0:
            rt.pop("curve", None)
            continue
        px, py = -dy / dist, dx / dist
        bend = rng.uniform(0.12, 0.24) * dist * rng.choice((-1, 1))
        curve = []
        for frac, k in ((1 / 3, 1.0), (2 / 3, 0.85)):
            off = bend * k + rng.uniform(-0.04, 0.04) * dist
            curve.append([round(_clamp(ax + dx * frac + px * off), 1),
                          round(_clamp(ay + dy * frac + py * off), 1)])
        rt["curve"] = curve


def _layout_political(layout, places, by_id, seed):
    pol = layout.get("political_regions")
    if not isinstance(pol, list):
        return
    node_xy = {n["place"]: (n["x"], n["y"]) for n in layout.get("nodes") or []
               if isinstance(n, dict) and n.get("place") in by_id}
    for idx, pr in enumerate(pol):
        if not isinstance(pr, dict):
            continue
        pts = [node_xy[pid] for pid in pr.get("places") or [] if pid in node_xy]
        if not pts:
            continue
        cx = sum(p[0] for p in pts) / len(pts)
        cy = sum(p[1] for p in pts) / len(pts)
        hull = _hull(pts) if len(pts) >= 3 else []
        if len(hull) < 3:
            hull = [[cx + math.cos(math.tau * j / 8) * 4.0,
                     cy + math.sin(math.tau * j / 8) * 4.0] for j in range(8)]
        poly = []
        for x, y in hull:
            dx, dy = x - cx, y - cy
            d = math.hypot(dx, dy) or 1.0
            poly.append([round(_clamp(x + dx / d * 3.0), 1),
                         round(_clamp(y + dy / d * 3.0), 1)])
        pr["polygon"] = poly
        pr["label_at"] = [round(_clamp(cx), 1), round(_clamp(cy), 1)]


def _layout_free_stamps(layout, places, by_id, seed):
    atlas = layout.get("atlas") if isinstance(layout.get("atlas"), dict) else {}
    stamps = atlas.get("stamps")
    if not isinstance(stamps, list):
        return
    regions = [r for r in layout.get("regions") or [] if isinstance(r, dict)]
    rng = random.Random(_seed_int(seed, "regen:stamps"))
    for s in stamps:
        if not isinstance(s, dict) or s.get("attach"):
            continue
        if "x" not in s or "y" not in s:
            continue
        layer = s.get("layer")
        target = None
        if layer:
            for r in regions:
                own = _region_place(r, by_id, places)
                if r.get("layer") == layer or (own and own.get("id") == layer):
                    target = r
                    break
        poly = target.get("polygon") if target else None
        if isinstance(poly, list) and len(poly) >= 3:
            x, y = _sample_interior(poly, rng)
        else:
            x, y = rng.uniform(8, 92), rng.uniform(8, 92)
        s["x"], s["y"] = round(_clamp(x), 1), round(_clamp(y), 1)


def regenerate_map_layout(layout, places, *, seed=None, islands=None):
    """返回整张地图重生成后的新 layout（不修改入参）。"""
    if not isinstance(layout, dict):
        return layout
    out = copy.deepcopy(layout)
    by_id = {p["id"]: p for p in places if isinstance(p, dict) and p.get("id")}
    _layout_nodes(out, places, by_id, seed)
    apply_organic_layout(out, places, islands=islands, seed=seed)
    _clamp_region_polygons(out)
    _update_region_labels(out)
    _layout_terrain(out, places, by_id, seed)
    _layout_routes(out, seed)
    _layout_political(out, places, by_id, seed)
    _layout_free_stamps(out, places, by_id, seed)
    return out
