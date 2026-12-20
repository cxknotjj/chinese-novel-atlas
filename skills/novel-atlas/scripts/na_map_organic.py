# 由 scripts/sync_skills.py 从 scripts/novel_atlas/map/organic.py 生成，请勿手改。
"""代码生成不规则区块边界：节点凸包 + 径向多频噪声 + 海湾 + 离岸小岛。

输出直接覆盖 `regions[].polygon`（主岛）并写入 `regions[].parts`（主岛 + 小岛），
不保留原始多边形。固定种子来自 region id，结果可复现；生成后由审计验证重叠与节点包含。
"""

from __future__ import annotations

import hashlib
import math
import random

from .common import point_in_poly
from .overlap import _region_place, is_descendant


def _hull(points):
    pts = sorted(set((round(p[0], 4), round(p[1], 4)) for p in points))
    if len(pts) <= 2:
        return [[p[0], p[1]] for p in pts]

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
    return [[p[0], p[1]] for p in lower[:-1] + upper[:-1]]


def _ang_diff(a, b):
    d = abs(a - b) % math.tau
    return min(d, math.tau - d)


def _periodic_noise(theta, seed, cycles, amps):
    rng = random.Random(seed)
    phases = [rng.uniform(0, math.tau) for _ in cycles]
    return sum(a * math.sin(k * theta + ph) for k, a, ph in zip(cycles, amps, phases)) / sum(amps)


def _subtree_nodes(place_id, nodes, by_id):
    ids = set()
    for pid, p in by_id.items():
        cur = p
        seen = set()
        while cur and cur.get("id") not in seen:
            seen.add(cur.get("id"))
            if cur.get("id") == place_id:
                ids.add(pid)
                break
            cur = by_id.get(cur.get("parent"))
    return [(n["x"], n["y"]) for n in nodes
            if n.get("place") in ids and isinstance(n.get("x"), (int, float))
            and isinstance(n.get("y"), (int, float))]


def _region_inside_other(x, y, others):
    for poly in others:
        if point_in_poly(x, y, poly):
            return True
    return False


def _make_island(cx, cy, size, rng):
    k = rng.randint(5, 8)
    phases = [rng.uniform(0, math.tau) for _ in range(k)]
    amps = [rng.uniform(0.12, 0.35) for _ in range(k)]
    blob = []
    for j in range(36):
        a = math.tau * j / 36
        rr = size * (1 + sum(amp * math.sin((n + 2) * a + ph)
                             for n, (amp, ph) in enumerate(zip(amps, phases))) * 0.5)
        blob.append([round(cx + math.cos(a) * rr, 2), round(cy + math.sin(a) * rr, 2)])
    return blob


def generate_region_organic(region, nodes, places, by_id, *,
                            amp_ratio=0.13, amp_min=2.2, amp_max=6.8,
                            pad=2.4, max_bays=3, max_islands=4,
                            avoid_polys=None, contain_poly=None, n_ang=360):
    """为一个手写区域生成不规则主岛 + 离岸小岛；返回 `{polygon, parts}` 或 None。"""
    own = _region_place(region, by_id, places)
    if not own:
        return None
    pts = _subtree_nodes(own["id"], nodes, by_id)
    if len(pts) < 3:
        return None
    h = _hull(pts)
    if len(h) < 3:
        return None
    xs = [p[0] for p in h]
    ys = [p[1] for p in h]
    span = max(max(xs) - min(xs), max(ys) - min(ys))
    amp = max(amp_min, min(amp_max, span * amp_ratio))
    bays = max_bays if span >= 34 else min(max_bays, 2)
    islands_n = max_islands if span >= 34 else min(max_islands, 2)
    seed = int(hashlib.md5(str(region.get("id") or own["id"]).encode("utf-8")).hexdigest()[:8], 16)
    cx = sum(p[0] for p in pts) / len(pts)
    cy = sum(p[1] for p in pts) / len(pts)
    anchors = sorted((math.atan2(y - cy, x - cx) % math.tau, math.hypot(x - cx, y - cy))
                     for x, y in h)
    m = len(anchors)

    def envelope(th):
        th %= math.tau
        lo, hi = 0, m
        while lo < hi:
            mid = (lo + hi) // 2
            if anchors[mid][0] < th:
                lo = mid + 1
            else:
                hi = mid
        i1 = lo % m
        i0 = (lo - 1) % m
        t0, r0 = anchors[i0]
        t1, r1 = anchors[i1]
        d0 = (th - t0) % math.tau
        d1 = (t1 - th) % math.tau
        span_a = d0 + d1 or 1.0
        f = 0.5 - 0.5 * math.cos(math.pi * (d0 / span_a))
        return r0 + (r1 - r0) * f

    node_polar = sorted((math.atan2(y - cy, x - cx) % math.tau,
                         math.hypot(x - cx, y - cy)) for x, y in pts)

    def need_at(th):
        best = 0.0
        for a, r in node_polar:
            if _ang_diff(a, th) < 0.055:
                best = max(best, r + 1.0)
        return best

    radii = []
    for i in range(n_ang):
        th = math.tau * i / n_ang
        base = envelope(th) + pad
        nz = _periodic_noise(th, seed, (2, 4, 8, 15, 27, 43),
                             (0.34, 0.24, 0.17, 0.11, 0.08, 0.05))
        radii.append(max(4.0, base + amp * nz))
    radii = [(radii[(i - 1) % n_ang] + 2 * radii[i] + radii[(i + 1) % n_ang]) / 4
             for i in range(n_ang)]

    rng = random.Random(seed ^ 0x5EAF00D)
    slack = sorted(((radii[i] - need_at(math.tau * i / n_ang), i) for i in range(n_ang)),
                   reverse=True)
    bay_centers = []
    min_sep = math.tau / (bays + 1.3)
    for s, idx in slack:
        if s < 3.0:
            break
        th = math.tau * idx / n_ang
        if all(_ang_diff(th, b) > min_sep for b in bay_centers):
            bay_centers.append(th)
        if len(bay_centers) >= bays:
            break
    bay_info = []
    for th0 in bay_centers:
        width = rng.uniform(0.16, 0.28)
        idx = int(round(th0 / math.tau * n_ang)) % n_ang
        depth_lim = min(radii[idx] - need_at(th0) - 0.8, envelope(th0) * 0.45)
        depth = max(0.0, min(rng.uniform(4.5, 7.5), depth_lim))
        bay_info.append((th0, width, depth))
    for i in range(n_ang):
        th = math.tau * i / n_ang
        cut = sum(dep * math.exp(-((_ang_diff(th, th0) / w) ** 2)) for th0, w, dep in bay_info)
        radii[i] = max(4.0, need_at(th), radii[i] - cut)
    for _ in range(2):
        radii = [(radii[(i - 1) % n_ang] + 2 * radii[i] + radii[(i + 1) % n_ang]) / 4
                 for i in range(n_ang)]
    for a, rr in node_polar:
        need = rr + 0.9
        idx = int(round(a / math.tau * n_ang)) % n_ang
        for k in range(-1, 2):
            j = (idx + k) % n_ang
            if radii[j] < need:
                radii[j] = need
    radii = [(radii[(i - 1) % n_ang] + 2 * radii[i] + radii[(i + 1) % n_ang]) / 4
             for i in range(n_ang)]
    main_ring = [[round(cx + math.cos(math.tau * i / n_ang) * r, 2),
                  round(cy + math.sin(math.tau * i / n_ang) * r, 2)]
                 for i, r in enumerate(radii)]

    # 主岛若超出父区块，按质心方向缩回到父区块内（子区域用）
    if contain_poly:
        for idx, (x, y) in enumerate(main_ring):
            if point_in_poly(x, y, contain_poly):
                continue
            dx, dy = x - cx, y - cy
            lo, hi = 0.0, 1.0
            for _ in range(24):
                mid = (lo + hi) / 2
                if point_in_poly(cx + dx * mid, cy + dy * mid, contain_poly):
                    lo = mid
                else:
                    hi = mid
            main_ring[idx] = [round(cx + dx * lo, 2), round(cy + dy * lo, 2)]

    others = list(avoid_polys or [])
    parts = [{"polygon": main_ring}]
    islands = []
    rng2 = random.Random(seed ^ 0x151A7D)
    tries = 0
    while len(islands) < islands_n and tries < 240:
        tries += 1
        th = rng2.uniform(0, math.tau)
        idx = int(round(th / math.tau * n_ang)) % n_ang
        size = rng2.uniform(1.6, 3.2)
        dist = radii[idx] + rng2.uniform(2.2, 4.5) + size
        x = cx + math.cos(th) * dist
        y = cy + math.sin(th) * dist
        if not (3.5 <= x <= 96.5 and 3.5 <= y <= 96.5):
            continue
        blob = _make_island(x, y, size, rng2)
        if any(not (0 <= p[0] <= 100 and 0 <= p[1] <= 100) for p in blob):
            continue
        if any(point_in_poly(p[0], p[1], poly) for p in blob for poly in others):
            continue
        if contain_poly and any(not point_in_poly(p[0], p[1], contain_poly) for p in blob):
            continue
        if any(point_in_poly(p[0], p[1], main_ring) for p in blob):
            continue
        if any(math.hypot(x - ix, y - iy) < size + ir + 2.0 for ix, iy, ir, _ in islands):
            continue
        islands.append((x, y, size, blob))
    for _, _, _, blob in islands:
        parts.append({"polygon": blob})
    return {"polygon": main_ring, "parts": parts}


def apply_organic_layout(layout, places, region_ids=None, **options):
    """把 layout 中指定手写区域替换成生成的有机边界；返回变更的 region id 列表。"""
    by_id = {p["id"]: p for p in places if isinstance(p, dict) and p.get("id")}
    regions = [r for r in layout.get("regions") or [] if isinstance(r, dict)]
    nodes = layout.get("nodes") or []
    targets = [r for r in regions
               if (not region_ids or r.get("id") in region_ids)
               and isinstance(r.get("polygon"), list) and len(r["polygon"]) >= 3]
    # 先大区域后小区域，方便子区域拿到父区块范围
    def own_level(r):
        own = _region_place(r, by_id, places)
        return own.get("level") or 1 if own else 1
    targets.sort(key=lambda r: (own_level(r), r.get("id") or ""))
    # 其他 L1 子树的节点簇外框：离岸小岛不要落在别的 L1 节点附近
    l1_nodes = {}
    for n in nodes:
        cur = by_id.get(n.get("place"))
        seen = set()
        l1 = None
        while cur and cur.get("id") not in seen:
            seen.add(cur.get("id"))
            if cur.get("level") == 1:
                l1 = cur.get("id")
                break
            cur = by_id.get(cur.get("parent"))
        if l1 and isinstance(n.get("x"), (int, float)) and isinstance(n.get("y"), (int, float)):
            l1_nodes.setdefault(l1, []).append((n["x"], n["y"]))
    l1_boxes = {}
    for l1, pts in l1_nodes.items():
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        pad = 5.0
        l1_boxes[l1] = [[min(xs) - pad, min(ys) - pad], [max(xs) + pad, min(ys) - pad],
                        [max(xs) + pad, max(ys) + pad], [min(xs) - pad, max(ys) + pad]]
    changed = []
    generated = {}
    for r in targets:
        own = _region_place(r, by_id, places)
        if not own:
            continue
        # 找父区域（同 layer 的父级区域或父地点对应区域）作为子区域限制
        contain_poly = None
        parent_id = own.get("parent")
        if parent_id:
            for pr in regions:
                if pr is r:
                    continue
                pown = _region_place(pr, by_id, places)
                if pown and (pown.get("id") == parent_id
                             or pown.get("id") == own.get("id")):
                    contain_poly = (generated.get(pr.get("id")) or {}).get("polygon") or pr.get("polygon")
                    break
        # 避让其他区域已有轮廓（含已生成的）
        avoid = []
        cur = own
        own_l1 = None
        seen = set()
        while cur and cur.get("id") not in seen:
            seen.add(cur.get("id"))
            if cur.get("level") == 1:
                own_l1 = cur.get("id")
                break
            cur = by_id.get(cur.get("parent"))
        for l1, box in l1_boxes.items():
            if l1 != own_l1:
                avoid.append(box)
        for pr in regions:
            if pr is r:
                continue
            pown = _region_place(pr, by_id, places)
            if pown and (pown.get("id") == own.get("id")
                         or is_descendant(own.get("id"), pown.get("id"), by_id)
                         or is_descendant(pown.get("id"), own.get("id"), by_id)):
                continue
            g = generated.get(pr.get("id"))
            if g:
                for part in g.get("parts") or []:
                    if isinstance(part.get("polygon"), list):
                        avoid.append(part["polygon"])
            elif isinstance(pr.get("polygon"), list):
                avoid.append(pr["polygon"])
        out = generate_region_organic(r, nodes, places, by_id,
                                      avoid_polys=avoid, contain_poly=contain_poly,
                                      **options)
        if not out:
            continue
        r["polygon"] = out["polygon"]
        r["parts"] = out["parts"]
        generated[r.get("id")] = out
        changed.append(r.get("id"))
    return changed
