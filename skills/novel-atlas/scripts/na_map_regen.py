# 由 scripts/sync_skills.py 从 scripts/novel_atlas/map/regen.py 生成，请勿手改。
"""一键重生成整张 2D 地图几何（可选，由 `map_organic.py --all` 调用）；节点按 places.parent 附属树成簇。"""

import copy
import hashlib
import math
import random
from collections import defaultdict

from .common import point_in_poly, poly_centroid
from .contracts import canvas_size
from .organic import apply_organic_layout
from .overlap import _region_place, is_descendant
from .political import (faction_layout_order, generate_political_shape, member_subtree_ids,
                        place_level, political_region_polys, political_targets)

MARGIN = 6.0
L1_GUTTER = 8.0
NODE_INSET = 6.0
CLUSTER_GUTTER = 3.0
NODE_AREA = 10.0
STAMP_AREA = 65.0
MIN_DIST_STAMP = 3.0
MIN_DIST_LABEL = 2.4
MIN_DIST_PLAIN = 1.7


def _seed_int(seed, key):
    text = key if seed in (None, "") else f"{key}:{seed}"
    return int(hashlib.md5(text.encode("utf-8")).hexdigest()[:8], 16)


def _clamp(v, hi=100.0):
    return max(0.0, min(hi, v))


def _r(v, hi=100.0):
    return round(_clamp(v, hi), 1)


def _l1_of(pid, by_id):
    cur, seen = by_id.get(pid), set()
    while cur and cur["id"] not in seen:
        seen.add(cur["id"])
        if cur.get("level") == 1:
            return cur["id"]
        cur = by_id.get(cur.get("parent"))
    return None


def _treemap(rect, items, rng, gutter, preserve_order=False):
    if len(items) == 1:
        return {items[0][0]: rect}
    total = sum(w for _, w in items)
    order = list(items)
    if not preserve_order:
        rng.shuffle(order)
        order.sort(key=lambda it: -it[1])
    g, w = [[], []], [0.0, 0.0]
    for it in order:
        k = 0 if not g[0] or (g[1] and w[0] <= w[1]) else 1
        g[k].append(it); w[k] += it[1]
    if not g[1]:
        g[1].append(g[0].pop())
        w = [sum(x for _, x in g[0]), sum(x for _, x in g[1])]
    if not preserve_order and rng.random() < 0.5:
        g.reverse(); w.reverse()
    x0, y0, x1, y1 = rect
    frac = w[0] / total if total > 0 else 0.5
    rw, rh = x1 - x0, y1 - y0
    half = min(gutter / 2, min(rw, rh) * 0.2)

    def split(v):
        if v:
            m = min(max(x0 + rw * frac, x0 + 1 + half), x1 - 1 - half)
            return (x0, y0, m - half, y1), (m + half, y0, x1, y1)
        m = min(max(y0 + rh * frac, y0 + 1 + half), y1 - 1 - half)
        return (x0, y0, x1, m - half), (x0, m + half, x1, y1)

    def asp(r):
        a, b = r[2] - r[0], r[3] - r[1]
        return max(a, b) / max(min(a, b), 1e-9)

    vs, hs = split(True), split(False)
    rs = vs if max(map(asp, vs)) <= max(map(asp, hs)) else hs
    out = _treemap(rs[0], g[0], rng, gutter, preserve_order=preserve_order)
    out.update(_treemap(rs[1], g[1], rng, gutter, preserve_order=preserve_order))
    return out


def _inner_rect(rect, inset):
    x0, y0, x1, y1 = rect
    inset = min(inset, max(1.0, min(x1 - x0, y1 - y0) * 0.15))
    ix0, iy0, ix1, iy1 = x0 + inset, y0 + inset, x1 - inset, y1 - inset
    if ix1 - ix0 < 2.0:
        ix0, ix1 = x0, x1
    if iy1 - iy0 < 2.0:
        iy0, iy1 = y0, y1
    return ix0, iy0, ix1, iy1


def _min_dist(node, stamped):
    if node.get("place") in stamped:
        return MIN_DIST_STAMP
    return MIN_DIST_PLAIN if node.get("label") is False else MIN_DIST_LABEL


def _in_avoid(x, y, avoid):
    return any(((x - kx) / rx) ** 2 + ((y - ky) / ry) ** 2 < 1.0
               for kx, ky, rx, ry in avoid or ())


def _far_enough(x, y, placed, md, avoid=None, pid=None, fps=None):
    if _in_avoid(x, y, avoid):
        return False
    fps = fps or {}
    fp = fps.get(pid)
    for qid, (px, py) in placed.items():
        fq = fps.get(qid)
        if fp or fq:
            # 带素材框的节点按外框盒判定
            if (abs(x - px) < ((fp[0] if fp else md) + (fq[0] if fq else md)) / 2 + 0.2
                    and abs(y - py) < ((fp[1] if fp else md) + (fq[1] if fq else md)) / 2 + 0.2):
                return False
        elif (x - px) ** 2 + (y - py) ** 2 < md * md:
            return False
    return True


def _node_inner(rect, fp):
    """带素材框的节点按框留出四边余量，保证框落在自己格子里。"""
    ix0, iy0, ix1, iy1 = _inner_rect(rect, NODE_INSET)
    if fp:
        hw, hh = (rect[2] - rect[0]) / 2, (rect[3] - rect[1]) / 2
        ix0, ix1 = max(ix0, rect[0] + min(fp[0] / 2 + 0.4, hw)), min(ix1, rect[2] - min(fp[0] / 2 + 0.4, hw))
        iy0, iy1 = max(iy0, rect[1] + min(fp[1] * 0.78 + 0.4, hh)), min(iy1, rect[3] - min(fp[1] * 0.22 + 0.4, hh))
    return ix0, iy0, ix1, iy1


def _around(ax, ay, rect, placed, md, rng, avoid=None, pid=None, fps=None, inner=None):
    ix0, iy0, ix1, iy1 = inner or _inner_rect(rect, NODE_INSET)
    base = rng.uniform(0, math.tau)
    for r in (2.4, 3.4, 4.6, 6.0, 7.6, 9.5, 11.8, 14.5, 17.5, 21.0, 25.0, 30.0, 36.0):
        n = min(28, max(8, int(math.tau * r / max(md, 1.2))))
        for k in range(n):
            ang = base + k * math.tau / n + rng.uniform(-0.18, 0.18)
            rr = r * rng.uniform(0.85, 1.15)
            x, y = ax + math.cos(ang) * rr, ay + math.sin(ang) * rr
            if ix0 <= x <= ix1 and iy0 <= y <= iy1 and _far_enough(x, y, placed, md, avoid, pid, fps):
                return x, y
    return None


def _around_anchor(node, ax, ay, placed, rng, avoid, W=100.0, H=100.0, fps=None):
    base = rng.uniform(0, math.tau)
    for r in (1.5, 1.9, 2.15):
        for k in range(24):
            ang = base + k * math.tau / 24
            x, y = _clamp(ax + math.cos(ang) * r, W), _clamp(ay + math.sin(ang) * r, H)
            if _far_enough(x, y, placed, 0.5, avoid, node["place"], fps):
                placed[node["place"]] = (round(x, 1), round(y, 1))
                return True
    return False


def _random_in_rect(rect, placed, md, rng, avoid=None, tries=240, pid=None, fps=None, inner=None):
    ix0, iy0, ix1, iy1 = inner or _inner_rect(rect, NODE_INSET)
    for _ in range(tries):
        x, y = rng.uniform(ix0, ix1), rng.uniform(iy0, iy1)
        if _far_enough(x, y, placed, md, avoid, pid, fps):
            return x, y
    best = None
    for _ in range(120):
        x, y = rng.uniform(ix0, ix1), rng.uniform(iy0, iy1)
        d = min((math.hypot(x - px, y - py) for px, py in placed.values()), default=999.0)
        if _in_avoid(x, y, avoid):
            d -= 1000.0
        if best is None or d > best[0]:
            best = (d, x, y)
    return best[1:] if best else ((ix0 + ix1) / 2, (iy0 + iy1) / 2)


def _place_nodes(nodes, rect, by_id, placed, rng, stamped, avoid=None, anchor=None, W=100.0, H=100.0, fps=None):
    ids = {n["place"] for n in nodes}
    par = lambda n: by_id.get(n["place"], {}).get("parent")
    roots = sorted((n for n in nodes if par(n) not in ids),
                   key=lambda n: (n.get("rank", 2), n["place"]))
    kids = defaultdict(list)
    for n in nodes:
        if par(n) in ids:
            kids[par(n)].append(n)
    ix0, iy0, ix1, iy1 = _inner_rect(rect, NODE_INSET)

    def put(n):
        md = _min_dist(n, stamped)
        if anchor and _place_level(by_id.get(n["place"], {}), by_id) == 4 and \
                _around_anchor(n, anchor[0], anchor[1], placed, rng, avoid, W, H, fps):
            return
        inner = _node_inner(rect, (fps or {}).get(n["place"]))
        x0, y0, x1, y1 = inner
        for i in range(240):
            x, y = rng.uniform(x0, x1), rng.uniform(y0, y1)
            if _far_enough(x, y, placed, md * (1.0 if i < 120 else 0.7), avoid, n["place"], fps):
                placed[n["place"]] = (_r(x, W), _r(y, H)); return
        px, py = _random_in_rect(rect, placed, md * 0.5, rng, avoid, pid=n["place"], fps=fps, inner=inner)
        placed[n["place"]] = (_r(px, W), _r(py, H))

    for n in roots:
        put(n)
    q = list(roots)
    while q:
        p = q.pop(0); ax, ay = placed[p["place"]]
        for c in kids.get(p["place"], []):
            if _place_level(by_id.get(c["place"], {}), by_id) == 4 and \
                    _around_anchor(c, ax, ay, placed, rng, avoid, W, H, fps):
                q.append(c); continue
            md = _min_dist(c, stamped)
            inner = _node_inner(rect, (fps or {}).get(c["place"]))
            x, y = _around(ax, ay, rect, placed, md, rng, avoid, c["place"], fps, inner) or \
                _random_in_rect(rect, placed, md * 0.7, rng, avoid, pid=c["place"], fps=fps, inner=inner)
            placed[c["place"]] = (_r(x, W), _r(y, H)); q.append(c)
    for n in nodes:
        if n["place"] not in placed:
            put(n)
    # 轻量斥力松弛：同组非 L4 节点过近时推开，限制在矩形内并避开安全区；带素材框的节点已按盒排好，不参与
    relax = [n for n in nodes if _place_level(by_id.get(n["place"], {}), by_id) != 4
             and n["place"] not in (fps or {})]
    for _ in range(2):
        for i, a in enumerate(relax):
            ax, ay = placed[a["place"]]
            for b in relax[i + 1:]:
                bx, by = placed[b["place"]]
                dx, dy = bx - ax, by - ay
                d = math.hypot(dx, dy)
                lim = max(_min_dist(a, stamped), _min_dist(b, stamped)) * 0.9
                if lim <= d or d < 1e-6:
                    continue
                ux, uy = dx / d * (lim - d) / 2, dy / d * (lim - d) / 2
                na = (min(max(ax - ux, ix0), ix1), min(max(ay - uy, iy0), iy1))
                nb = (min(max(bx + ux, ix0), ix1), min(max(by + uy, iy0), iy1))
                if not _in_avoid(na[0], na[1], avoid):
                    placed[a["place"]] = ax, ay = _r(na[0], W), _r(na[1], H)
                if not _in_avoid(nb[0], nb[1], avoid):
                    placed[b["place"]] = _r(nb[0], W), _r(nb[1], H)


def _place_level(place, by_id):
    return place_level(place, by_id)


def _region_places(nodes, by_id, fps):
    """子树内有节点的 L2（含无子地点的叶子 L2）：半径由子树节点数与 stamp 外框面积估算。"""
    fps = fps or {}
    owners = {}
    for n in nodes:
        cur, seen = by_id.get(n["place"]), set()
        while cur and cur["id"] not in seen:
            seen.add(cur["id"])
            if _place_level(cur, by_id) == 2:
                info = owners.setdefault(cur["id"], {"nodes": [], "landmarks": [], "self": []})
                info["nodes"].append(n)
                if n["place"] == cur["id"]:
                    info["self"].append(n)
            cur = by_id.get(cur.get("parent"))
    for n in nodes:
        p = by_id.get(n["place"])
        if not p or _place_level(p, by_id) != 3:
            continue
        cur, seen, has_l3, l2 = by_id.get(p.get("parent")), set(), False, None
        while cur and cur["id"] not in seen:
            seen.add(cur["id"])
            lv = _place_level(cur, by_id)
            has_l3 |= lv == 3
            l2 = l2 or (cur["id"] if lv == 2 else None)
            cur = by_id.get(cur.get("parent"))
        if not has_l3 and l2 and l2 in owners:
            owners[l2]["landmarks"].append(n)
    out = {}
    for l2, info in owners.items():
        ns = info["nodes"]
        fp_area = sum(fps.get(n["place"], (0.0, 0.0))[0] * fps.get(n["place"], (0.0, 0.0))[1] for n in ns)
        r = 1.8 + 0.8 * math.sqrt(len(ns)) + 0.35 * math.sqrt(fp_area)
        anchors = info["landmarks"] or info["self"] or ns
        out[l2] = {"landmarks": info["landmarks"], "anchors": anchors,
                   "radius": max(1.8, min(8.0, r))}
    return out


def _emit_region_exclusions(ctx, avoid):
    for l2, info in ctx["region_places"].items():
        anchors = info["anchors"]
        if l2 in ctx["excluded"] or not all(n["place"] in ctx["placed"] for n in anchors):
            continue
        ctx["excluded"].add(l2)
        r, pad = info["radius"], ctx["padding"]
        asp = max(1.0, 3.0 * 100.0 / ctx.get("W", 100.0))
        rx, ry = r + pad + 2.5, (r + pad) * asp + 2.5
        for n in anchors:
            x, y = ctx["placed"][n["place"]]
            avoid.append((x, y, rx, ry))


def _branch_of(pid, parent_place, by_id):
    cur, seen = by_id.get(pid), set()
    while cur and cur["id"] not in seen:
        seen.add(cur["id"])
        if cur.get("parent") == parent_place:
            return cur["id"]
        cur = by_id.get(cur.get("parent"))
    return None


def _subtree_region_area(place_id, ctx, by_id):
    total = 0.0
    asp = max(1.0, 3.0 * 100.0 / ctx.get("W", 100.0))
    for l2, info in ctx["region_places"].items():
        if l2 == place_id or is_descendant(l2, place_id, by_id):
            r = info["radius"]
            total += math.pi * (r + 2.6) * ((r + 0.8) * asp + 1.8)
    return total


def _nodes_area(nodes, fps):
    # 素材框按真实外框面积计（显式 + 自动配图），不再只数显式 attach
    return len(nodes) * NODE_AREA + sum(
        fps[n["place"]][0] * fps[n["place"]][1] for n in nodes if n["place"] in (fps or {}))


def _layout_tree(place_id, nodes, rect, ctx, rng, avoid, anchor=None):
    by_id, stamped, placed, fps = ctx["by_id"], ctx["stamped"], ctx["placed"], ctx.get("fps") or {}
    W, H = ctx.get("W", 100.0), ctx.get("H", 100.0)
    own = [n for n in nodes if n["place"] == place_id]
    desc = [n for n in nodes if n["place"] != place_id]
    if place_id in ctx["region_places"] and desc:
        x0, y0, x1, y1 = rect
        fp_area = sum(fps[n["place"]][0] * fps[n["place"]][1] for n in desc if n["place"] in fps)
        side = min(min(x1 - x0, y1 - y0), max(9.0, 3.4 * math.sqrt(len(desc) + 1),
                                               math.sqrt(fp_area) * 1.4 if fp_area else 0.0))
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        rect = (cx - side / 2, cy - side / 2, cx + side / 2, cy + side / 2)
    if own:
        n = own[0]; md, pid = _min_dist(n, stamped), n["place"]
        ix0, iy0, ix1, iy1 = _inner_rect(rect, NODE_INSET)
        cx, cy = (ix0 + ix1) / 2, (iy0 + iy1) / 2
        if not _far_enough(cx, cy, placed, md, avoid):
            cx, cy = _around(cx, cy, rect, placed, md, rng, avoid) or _random_in_rect(rect, placed, md, rng, avoid)
        placed[pid] = (_r(cx, W), _r(cy, H))
    if not desc:
        return
    own_pos = placed.get(place_id)
    if own_pos and _place_level(by_id.get(place_id, {}), by_id) >= 3:
        anchor = own_pos
        desc = [n for n in desc if not (
            _place_level(by_id.get(n["place"], {}), by_id) == 4
            and by_id[n["place"]].get("parent") == place_id
            and _around_anchor(n, own_pos[0], own_pos[1], placed, rng, avoid, W, H, fps))]
        if not desc:
            return
    groups = defaultdict(list)
    for n in desc:
        groups[_branch_of(n["place"], place_id, by_id) or n["place"]].append(n)
    area = lambda b: _subtree_region_area(b, ctx, by_id)
    faction_of = ctx.get("faction_of") or {}
    faction_rank = ctx.get("faction_rank") or {}
    if faction_of:
        # 分支根属于某势力子树（pr.places 或其后代）才组成势力超簇；祖先/混合分支不强行归属，
        # 无势力分支与公共叶子照旧排在超簇之后，避免外部 L2 与势力叶子混撒。
        f_groups = {}
        other_clusters, other_leaves = [], []
        for b, ns in groups.items():
            fkey = faction_of.get(b)
            if fkey is not None:
                f_groups.setdefault(fkey, []).append((b, ns))
            elif len(ns) >= 3 or area(b) > 0:
                other_clusters.append((b, ns))
            else:
                other_leaves += ns
        if f_groups:
            ordered_fkeys = sorted(f_groups, key=lambda k: (faction_rank.get(k, 10 ** 9), k))
            other_clusters.sort(key=lambda it: (0 if area(it[0]) > 0 else 1, it[0]))
            items = []
            for fkey in ordered_fkeys:
                w = max(sum(_nodes_area(ns, fps) + area(b) for b, ns in f_groups[fkey]), 80.0)
                items.append((("f", fkey), w))
            for b, ns in other_clusters:
                items.append((("c", b), max(_nodes_area(ns, fps), 120.0) + area(b)))
            if other_leaves:
                items.append((("l", place_id), max(_nodes_area(other_leaves, fps), 1.0)))
            cells = {items[0][0]: rect} if len(items) == 1 else \
                _treemap(rect, items, rng, CLUSTER_GUTTER, preserve_order=True)
            for fkey in ordered_fkeys:
                f_rect = cells[("f", fkey)]
                branches = sorted(f_groups[fkey], key=lambda it: it[0])
                cl_br = [(b, ns) for b, ns in branches if len(ns) >= 3 or area(b) > 0]
                lf_nodes = [n for b, ns in branches if not (len(ns) >= 3 or area(b) > 0) for n in ns]
                sub_items = [(("b", b), max(_nodes_area(ns, fps), 24.0) + area(b)) for b, ns in cl_br]
                if lf_nodes:
                    sub_items.append((("fl", fkey), max(_nodes_area(lf_nodes, fps), 60.0)))
                sub_cells = {sub_items[0][0]: f_rect} if len(sub_items) == 1 else \
                    _treemap(f_rect, sub_items, rng, CLUSTER_GUTTER, preserve_order=True)
                for b, ns in cl_br:
                    _layout_tree(b, ns, sub_cells[("b", b)], ctx, rng, avoid, anchor)
                    _emit_region_exclusions(ctx, avoid)
                if lf_nodes:
                    lrect = sub_cells[("fl", fkey)]
                    _place_nodes(lf_nodes, lrect, by_id, placed, rng, stamped,
                                 avoid, anchor, W, H, fps)
            for b, ns in other_clusters:
                _layout_tree(b, ns, cells[("c", b)], ctx, rng, avoid, anchor)
                _emit_region_exclusions(ctx, avoid)
            if other_leaves:
                _place_nodes(other_leaves, cells[("l", place_id)], by_id, placed, rng, stamped,
                             avoid, anchor, W, H, fps)
            return
    clusters, leaves = [], []
    for b, ns in groups.items():
        if len(ns) >= 3 or area(b) > 0:
            clusters.append((b, ns))
        else:
            leaves += ns
    if not clusters:
        _place_nodes(leaves, rect, by_id, placed, rng, stamped, avoid, anchor, W, H, fps)
        return
    clusters.sort(key=lambda it: (0 if area(it[0]) > 0 else 1, it[0]))
    items = [(("c", b), max(_nodes_area(ns, fps), 120.0) + area(b)) for b, ns in clusters]
    if leaves:
        items.append((("l", place_id), _nodes_area(leaves, fps)))
    cells = {items[0][0]: rect} if len(items) == 1 else _treemap(rect, items, rng, CLUSTER_GUTTER)
    for b, ns in clusters:
        _layout_tree(b, ns, cells[("c", b)], ctx, rng, avoid, anchor)
        _emit_region_exclusions(ctx, avoid)
    if leaves:
        _place_nodes(leaves, cells[("l", place_id)], by_id, placed, rng, stamped, avoid, anchor, W, H, fps)


def _layout_nodes(layout, by_id, seed, fps=None, relations=None):
    nodes = [n for n in layout.get("nodes") or [] if isinstance(n, dict) and n.get("place")]
    if not nodes:
        return
    atlas = layout.get("atlas") if isinstance(layout.get("atlas"), dict) else {}
    fps = fps or {}
    pad = atlas.get("regionPadding", 0.8)
    W, H = canvas_size(layout)
    faction_of, faction_rank = faction_layout_order(layout, by_id, relations)
    ctx = {"by_id": by_id, "stamped": set(fps), "placed": {}, "W": W, "H": H, "fps": fps,
           "region_places": _region_places(nodes, by_id, fps), "excluded": set(),
           "faction_of": faction_of, "faction_rank": faction_rank,
           "padding": float(pad) if isinstance(pad, (int, float)) and not isinstance(pad, bool) and pad >= 0 else 0.8}
    groups = defaultdict(list)
    for n in nodes:
        groups[_l1_of(n.get("place"), by_id) or n.get("layer") or "@all"].append(n)
    rng = random.Random(_seed_int(seed, "regen:l1"))
    items = [(k, max(_nodes_area(ns, fps), 120.0)) for k, ns in sorted(groups.items())]
    cells = _treemap((MARGIN, MARGIN, W - MARGIN, H - MARGIN), items, rng, L1_GUTTER)
    for key, ns in sorted(groups.items()):
        _layout_tree(key, ns, cells[key], ctx,
                     random.Random(_seed_int(seed, f"regen:group:{key}")), [])
    for n in nodes:
        if n["place"] in ctx["placed"]:
            n["x"], n["y"] = ctx["placed"][n["place"]]


def _label_point(poly, W=100.0, H=100.0):
    if not isinstance(poly, list) or len(poly) < 3:
        return None
    xs, ys = [p[0] for p in poly], [p[1] for p in poly]
    bb = [(min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2]
    if point_in_poly(bb[0], bb[1], poly):
        return [_r(bb[0], W), _r(bb[1], H)]
    cen = poly_centroid(poly)
    return [_r(cen[0], W), _r(cen[1], H)] if point_in_poly(cen[0], cen[1], poly) else None


def _clamp_region_polygons(layout):
    W, H = canvas_size(layout)
    cp = lambda poly: [[round(_clamp(p[0], W), 2), round(_clamp(p[1], H), 2)] for p in poly]
    for r in layout.get("regions") or []:
        if not isinstance(r, dict):
            continue
        parts = r.get("parts")
        if isinstance(parts, list) and parts:
            for part in parts:
                if isinstance(part, dict) and isinstance(part.get("polygon"), list):
                    part["polygon"] = cp(part["polygon"])
            r["polygon"] = parts[0]["polygon"]
        elif isinstance(r.get("polygon"), list):
            r["polygon"] = cp(r["polygon"])



def _update_region_labels(layout):
    W, H = canvas_size(layout)
    for r in layout.get("regions") or []:
        if isinstance(r, dict):
            pt = _label_point(r.get("polygon"), W, H)
            if pt:
                r["label_at"] = pt
            else:
                r.pop("label_at", None)


def _sample_interior(poly, rng, tries=120):
    xs, ys = [p[0] for p in poly], [p[1] for p in poly]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    for _ in range(tries):
        x, y = rng.uniform(x0, x1), rng.uniform(y0, y1)
        if point_in_poly(x, y, poly):
            return x, y
    return poly_centroid(poly)


def _terrain_region(item, regions, places, by_id, rng):
    if item.get("region") in {r.get("id") for r in regions}:
        return item["region"]
    name = item.get("name") or ""
    best = max((p for p in places if p.get("name") and p["name"] in name),
               key=lambda p: len(p["name"]), default=None)
    if best:
        pid = best["id"]
        cands = [(own.get("level") or 1, r.get("id")) for r in regions
                 for own in [_region_place(r, by_id, places)]
                 if own and (pid == own.get("id") or is_descendant(pid, own.get("id"), by_id))]
        if cands:
            return max(cands)[1]
    valid = [r.get("id") for r in regions if isinstance(r.get("polygon"), list) and len(r["polygon"]) >= 3]
    return rng.choice(valid) if valid else None


def _layout_terrain(layout, places, by_id, seed):
    terrain = layout.get("terrain")
    if not isinstance(terrain, dict):
        return
    regions = [r for r in layout.get("regions") or [] if isinstance(r, dict)]
    by_rid = {r.get("id"): r for r in regions}
    W, H = canvas_size(layout)
    for coll in ("ridges", "rivers", "lakes"):
        items = terrain.get(coll)
        if not isinstance(items, list):
            continue
        for idx, item in enumerate(items):
            if not isinstance(item, dict):
                continue
            rng = random.Random(_seed_int(seed, f"regen:terrain:{coll}:{idx}:{item.get('name') or ''}"))
            rid = _terrain_region(item, regions, places, by_id, rng)
            poly = (by_rid.get(rid) or {}).get("polygon")
            if not isinstance(poly, list) or len(poly) < 3:
                continue
            if coll == "lakes":
                cx, cy = _sample_interior(poly, rng)
                xs, ys = [p[0] for p in poly], [p[1] for p in poly]
                rad = max(1.2, min(3.2, min(max(xs) - min(xs), max(ys) - min(ys)) * 0.12))
                item["polygon"] = []
                for j in range(8):
                    a = math.tau * j / 8
                    rr = rad * rng.uniform(0.85, 1.15)
                    item["polygon"].append([_r(cx + math.cos(a) * rr, W), _r(cy + math.sin(a) * rr, H)])
            else:
                th = rng.uniform(0, math.tau)
                pts = sorted((_sample_interior(poly, rng) for _ in range(4)),
                             key=lambda p: p[0] * math.cos(th) + p[1] * math.sin(th))
                item["points"] = [[_r(x, W), _r(y, H)] for x, y in pts]
            if rid:
                item["region"] = rid


def _layout_routes(layout, seed):
    nodes = {n.get("place"): n for n in layout.get("nodes") or []
             if isinstance(n, dict) and n.get("place")}
    W, H = canvas_size(layout)
    rng = random.Random(_seed_int(seed, "regen:routes"))
    for rt in layout.get("routes") or []:
        if not isinstance(rt, dict):
            continue
        a, b = nodes.get(rt.get("s")), nodes.get(rt.get("t"))
        if not a or not b:
            continue
        dx, dy = b["x"] - a["x"], b["y"] - a["y"]
        dist = math.hypot(dx, dy)
        if dist < 8.0:
            rt.pop("curve", None)
            continue
        px, py = -dy / dist, dx / dist
        bend = rng.uniform(0.12, 0.24) * dist * rng.choice((-1, 1))
        rt["curve"] = []
        for frac, k in ((1 / 3, 1.0), (2 / 3, 0.85)):
            off = bend * k + rng.uniform(-0.04, 0.04) * dist
            rt["curve"].append([_r(a["x"] + dx * frac + px * off, W), _r(a["y"] + dy * frac + py * off, H)])


def _relocate_foreign_overlaps(layout, places, by_id, seed, asset_types=None, fps=None,
                              only_region_ids=None):
    """把落在同父其他分支有效区块内的节点就近移到合规位置（不动区块轮廓）。

    `only_region_ids` 为 None 时处理所有冲突节点（原行为）；传入集合时只挪移至少落在
    其中一个指定区块内的冲突节点，但仍避开它身上的全部禁入区块。
    """
    from .audit import _region_forbidden_nodes
    from .derived import apply_local_bulges_to_regions, canonical_region, resolve_nodes
    from .overlap import region_contains

    W, H = canvas_size(layout)
    regions = [r for r in layout.get("regions") or [] if isinstance(r, dict)]
    raw_nodes = [n for n in layout.get("nodes") or [] if isinstance(n, dict) and n.get("place")]
    by_place = {n["place"]: n for n in raw_nodes}
    levels = {pid: place_level(p, by_id) for pid, p in by_id.items()}
    stamped = set(fps or ())

    def _depth(pid):
        d, cur, seen = 0, by_id.get(pid), set()
        while cur and cur.get("parent") in by_id and cur.get("id") not in seen:
            seen.add(cur.get("id"))
            d += 1
            cur = by_id.get(cur.get("parent"))
        return d

    for rnd in range(12):
        data = {"places": places, "map_layout": layout}
        resolved, res_by_id, _, _ = resolve_nodes(data, levels, asset_types)
        eff = apply_local_bulges_to_regions([canonical_region(r) for r in regions],
                                            resolved, res_by_id)
        forbid_map, bad_all = {}, {}
        for er in eff:
            own = _region_place(er, by_id, places)
            for rn in _region_forbidden_nodes(own, resolved, res_by_id):
                forbid_map.setdefault(rn["id"], []).append(er)
                if region_contains(er, rn["x"], rn["y"]):
                    bad_all.setdefault(rn["id"], []).append(er)
        if only_region_ids is None:
            bad = bad_all
        else:
            bad = {pid: ers for pid, ers in bad_all.items()
                   if any(er.get("id") in only_region_ids for er in ers)}
        if not bad:
            return
        placed = {n["place"]: (n["x"], n["y"]) for n in raw_nodes}
        moved = False
        for pid in sorted(bad):
            n = by_place.get(pid)
            if n is None:
                continue
            ax, ay = n["x"], n["y"]
            others = {k: v for k, v in placed.items() if k != pid}
            own_polys = []
            for r in regions:
                o = _region_place(r, by_id, places)
                poly = r.get("polygon")
                if o and isinstance(poly, list) and len(poly) >= 3 and \
                        (pid == o["id"] or is_descendant(pid, o["id"], by_id)):
                    own_polys.append((_depth(o["id"]), poly))
            own_polys.sort(key=lambda it: -it[0])
            target_own = own_polys[0][1] if own_polys else None
            rng = random.Random(_seed_int(seed, f"regen:political-reloc:{pid}:{rnd}"))
            avoid_eff = forbid_map.get(pid, [])
            found = None
            for r_rad in (2.5, 4.0, 6.0, 8.5, 11.5, 15.0, 19.0):
                base_ang = rng.uniform(0.0, math.tau)
                for k in range(24):
                    ang = base_ang + k * math.tau / 24
                    cx = ax + math.cos(ang) * r_rad
                    cy = ay + math.sin(ang) * r_rad
                    qx, qy = _r(cx, W), _r(cy, H)
                    if not (0 <= qx <= W and 0 <= qy <= H):
                        continue
                    if any(region_contains(er, qx, qy) for er in avoid_eff):
                        continue
                    if target_own is not None and not point_in_poly(qx, qy, target_own):
                        continue
                    if not _far_enough(qx, qy, others, _min_dist(n, stamped), pid=pid, fps=fps):
                        continue
                    found = (qx, qy)
                    break
                if found:
                    break
            if found:
                n["x"], n["y"] = found
                placed[pid] = found
                moved = True
        if not moved:
            return


def _layout_political(layout, places, by_id, seed, asset_types=None):
    pol = layout.get("political_regions")
    if not isinstance(pol, list):
        return
    nodes = layout.get("nodes") or []
    regions = [r for r in layout.get("regions") or [] if isinstance(r, dict)]
    W, H = canvas_size(layout)
    from .derived import resolve_nodes
    plan = resolve_nodes({"places": places, "map_layout": layout}, asset_types=asset_types)[0]
    visible_ids = {n["id"] for n in plan if not n["main_hidden"]}

    def _depth(pid):
        d, cur, seen = 0, by_id.get(pid), set()
        while cur and cur.get("parent") in by_id and cur.get("id") not in seen:
            seen.add(cur.get("id"))
            d += 1
            cur = by_id.get(cur.get("parent"))
        return d

    for i, pr in enumerate(pol):
        if not isinstance(pr, dict):
            continue
        ids = [pid for pid in pr.get("places") or [] if pid in by_id]
        member_pts, hard_pts, soft_pts = political_targets(pr, nodes, by_id, visible_ids=visible_ids)
        member_polys, hard_polys = political_region_polys(pr, regions, places, by_id)
        if not member_pts and not member_polys:
            continue
        sub_ids = member_subtree_ids(ids, by_id)
        member_node_pids = {n.get("place") for n in nodes
                            if n.get("place") in sub_ids and n.get("place") in visible_ids
                            and isinstance(n.get("x"), (int, float))
                            and isinstance(n.get("y"), (int, float))}
        # 承载区块约束：全部有节点成员同属一个 L2 区块时用该 L2 polygon，跨 L2 时退到公共祖先 L1
        best_c = None
        for r in regions:
            poly = r.get("polygon")
            own = _region_place(r, by_id, places)
            if not isinstance(poly, list) or len(poly) < 3 or not own or not member_node_pids:
                continue
            lv = place_level(own, by_id)
            if lv not in (1, 2):
                continue
            oid = own["id"]
            if not all(mp == oid or is_descendant(mp, oid, by_id) for mp in member_node_pids):
                continue
            rk = (1 if lv == 2 else 0, _depth(oid))
            if best_c is None or rk > best_c[0]:
                best_c = (rk, poly)
        key = str(pr.get("id") or f"political:{i}")
        seed_key = key if seed in (None, "") else f"{key}:{seed}"
        all_node_pts = [(n["x"], n["y"]) for n in nodes
                        if isinstance(n.get("x"), (int, float)) and isinstance(n.get("y"), (int, float))]
        out = generate_political_shape(member_pts, hard_pts=hard_pts, soft_pts=soft_pts,
                                       contain_poly=best_c[1] if best_c else None,
                                       member_regions=member_polys, hard_regions=hard_polys,
                                       label_avoid_pts=all_node_pts,
                                       seed_key=seed_key, n_out=180, canvas_w=W, canvas_h=H)
        if not out:
            continue
        pr["polygon"] = out["polygon"]
        pr["label_at"] = out["label_at"]


def _layout_free_stamps(layout, places, by_id, seed):
    atlas = layout.get("atlas") if isinstance(layout.get("atlas"), dict) else {}
    stamps = atlas.get("stamps")
    if not isinstance(stamps, list):
        return
    regions = [r for r in layout.get("regions") or [] if isinstance(r, dict)]
    W, H = canvas_size(layout)
    rng = random.Random(_seed_int(seed, "regen:stamps"))
    for s in stamps:
        if not isinstance(s, dict) or s.get("attach"):
            continue
        layer = s.get("layer")
        target = next((r for r in regions if layer and (r.get("layer") == layer or
                      (_region_place(r, by_id, places) or {}).get("id") == layer)), None)
        poly = target.get("polygon") if target else None
        x, y = (_sample_interior(poly, rng) if isinstance(poly, list) and len(poly) >= 3
                else (rng.uniform(8, W - 8), rng.uniform(8, H - 8)))
        s["x"], s["y"] = _r(x, W), _r(y, H)



def _stamp_fps(layout, places, asset_types=None):
    """主图配图计划（显式 + 自动）的素材外框 (w, h)，与前端 stampWorldSize 同口径。"""
    if not places:
        return {}
    from .derived import resolve_nodes
    plan = resolve_nodes({"places": places, "map_layout": layout}, asset_types=asset_types)[0]
    return {n["id"]: (n["fp"]["w"], n["fp"]["h"]) for n in plan if n.get("fp")}


def regenerate_map_layout(layout, places, *, seed=None, islands=None, bays=None, asset_types=None,
                          relations=None):
    """返回整张地图重生成后的新 layout（不修改入参）。"""
    if not isinstance(layout, dict):
        return layout
    out = copy.deepcopy(layout)
    by_id = {p["id"]: p for p in places if isinstance(p, dict) and p.get("id")}
    fps = _stamp_fps(out, places, asset_types)
    _layout_nodes(out, by_id, seed, fps, relations=relations)
    apply_organic_layout(out, places, islands=islands, bays=bays, seed=seed, stamp_fps=fps)
    _clamp_region_polygons(out)
    if faction_layout_order(out, by_id)[0]:
        _relocate_foreign_overlaps(out, places, by_id, seed, asset_types, fps)
    _update_region_labels(out)
    _layout_terrain(out, places, by_id, seed)
    _layout_routes(out, seed)
    _layout_political(out, places, by_id, seed, asset_types=asset_types)
    _layout_free_stamps(out, places, by_id, seed)
    return out
