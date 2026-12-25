# 由 scripts/sync_skills.py 从 scripts/novel_atlas/map/organic.py 生成，请勿手改。
"""代码生成不规则区块底形：节点凸包 + 径向多频噪声 + 海湾 + 离岸小岛。

为所有子树内有坐标节点的 L1 与 L2 地点补齐固定底形（含无子地点的叶子 L2，缺区域时自动补壳；
子树内完全无坐标节点的空壳不补壳），输出直接覆盖 `regions[].polygon`（主岛）并写入
`regions[].parts`（主岛 + 小岛），不保留原始多边形。本次新补壳区块若盖到外部冲突节点，
仅将该外部节点就近局部推开。固定种子来自 region id，结果可复现；生成后由审计验证重叠与节点包含。
运行时在底形上按节点位置做局部鼓包（见 `derived.py::local_bulge_geometry`）。
"""

from __future__ import annotations

import hashlib
import math
import random

from .common import point_in_poly, poly_centroid, ray_poly_radius
from .contracts import REGION_MIN_HEIGHT, REGION_MIN_WIDTH, REGION_NODE_CLEAR, canvas_size
from .derived import ensure_min_size
from .overlap import _region_place, is_descendant

OTHER_NODE_CLEAR = REGION_NODE_CLEAR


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


def _subtree_ids(place_id, by_id):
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
    return ids


def _nodes_for_ids(ids, nodes, stamp_fps=None):
    pts = []
    for n in nodes:
        if (n.get("place") not in ids or not isinstance(n.get("x"), (int, float))
                or not isinstance(n.get("y"), (int, float))):
            continue
        x, y = n["x"], n["y"]
        pts.append((x, y))
        fp = (stamp_fps or {}).get(n["place"])
        if fp:
            w, h = fp[0] / 2, fp[1]
            pts += [(x - w, y - h * 0.78), (x + w, y - h * 0.78),
                    (x + w, y + h * 0.22), (x - w, y + h * 0.22)]
    return pts


def _subtree_nodes(place_id, nodes, by_id, stamp_fps=None):
    return _nodes_for_ids(_subtree_ids(place_id, by_id), nodes, stamp_fps)


def _poly_bbox(poly):
    xs = [p[0] for p in poly]
    ys = [p[1] for p in poly]
    return min(xs), min(ys), max(xs), max(ys)


def _inside_any(x, y, items):
    for (x0, y0, x1, y1), poly in items:
        if x0 <= x <= x1 and y0 <= y <= y1 and point_in_poly(x, y, poly):
            return True
    return False


def _poly_hits_any(ring, avoid_polys):
    return any(any(point_in_poly(x, y, poly) for x, y in ring)
               or any(point_in_poly(x, y, ring) for x, y in poly) for poly in avoid_polys)


def _shrink_out_of_avoid(ring, cx, cy, avoid_polys):
    """把落入其他 L1 底形/节点安全区的顶点沿质心方向收回，保持不重叠。"""
    if not avoid_polys:
        return ring
    items = [(_poly_bbox(poly), poly) for poly in avoid_polys]
    if _inside_any(cx, cy, items):
        return ring
    out = []
    for x, y in ring:
        if not _inside_any(x, y, items):
            out.append([x, y])
            continue
        lo, hi = 0.0, 1.0
        for _ in range(24):
            mid = (lo + hi) / 2
            if _inside_any(cx + (x - cx) * mid, cy + (y - cy) * mid, items):
                hi = mid
            else:
                lo = mid
        # 取整可能把点推回边界内，向质心再收一点直到确实在外
        t = lo
        px = py = 0.0
        for _ in range(12):
            px = round(cx + (x - cx) * t, 2)
            py = round(cy + (y - cy) * t, 2)
            if not _inside_any(px, py, items):
                break
            t *= 0.995
        out.append([px, py])
    return out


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


def generate_organic_shape(points, *, seed_key, level=2, bays=0, islands=0,
                           amp_ratio=0.13, amp_min=2.2, amp_max=6.8, pad=2.4,
                           avoid_polys=None, main_avoid_polys=None, contain_poly=None,
                           n_ang=180, canvas_w=100.0, canvas_h=100.0, min_size_seed=None):
    """给定点集生成有机底形：凸包 + 外扩 + 径向多频噪声（可选海湾/岛链）；返回 `{polygon, parts}` 或 None。

    `bays` / `islands` 为已解析的数量（0 表示关闭）；`level == 1` 时半径下限 4.0 并保证最小宽高。
    """
    if not points:
        return None
    h = _hull(points)
    if len(h) < 1:
        return None
    xs = [p[0] for p in h]
    ys = [p[1] for p in h]
    span = max(max(xs) - min(xs), max(ys) - min(ys))
    amp = max(amp_min, min(amp_max, span * amp_ratio))
    bays = max(0, int(bays))
    islands_n = max(0, int(islands))
    seed_val = int(hashlib.md5(seed_key.encode("utf-8")).hexdigest()[:8], 16)
    cx = sum(p[0] for p in points) / len(points)
    cy = sum(p[1] for p in points) / len(points)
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
                         math.hypot(x - cx, y - cy)) for x, y in points)

    def need_at(th):
        best = 0.0
        for a, r in node_polar:
            if _ang_diff(a, th) < 0.055:
                best = max(best, r + 1.0)
        return best

    floor_r = 4.0 if level == 1 else 2.5  # L2 与子区域半径下限 2.5（直径约 5）
    radii = []
    for i in range(n_ang):
        th = math.tau * i / n_ang
        base = envelope(th) + pad
        nz = _periodic_noise(th, seed_val, (2, 4, 8, 15, 27, 43),
                             (0.34, 0.24, 0.17, 0.11, 0.08, 0.05))
        radii.append(max(floor_r, base + amp * nz))
    radii = [(radii[(i - 1) % n_ang] + 2 * radii[i] + radii[(i + 1) % n_ang]) / 4
             for i in range(n_ang)]

    rng = random.Random(seed_val ^ 0x5EAF00D)
    slack = sorted(((radii[i] - need_at(math.tau * i / n_ang), i) for i in range(n_ang)),
                   reverse=True)
    bay_centers = []
    min_sep = math.tau / (bays + 1.3)
    for s, idx in slack:
        if bays <= 0 or s < 3.0:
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
        radii[i] = max(floor_r, need_at(th), radii[i] - cut)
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
            t = lo
            for _ in range(12):
                px, py = round(cx + dx * t, 2), round(cy + dy * t, 2)
                if point_in_poly(px, py, contain_poly):
                    break
                t *= 0.995
            main_ring[idx] = [px, py]

    if level == 1:
        main_ring = ensure_min_size(main_ring, REGION_MIN_WIDTH, REGION_MIN_HEIGHT,
                                    min_size_seed or seed_key)
    if main_avoid_polys:
        main_ring = _shrink_out_of_avoid(main_ring, cx, cy, main_avoid_polys)

    others = list(avoid_polys or [])
    parts = [{"polygon": main_ring}]
    islands = []
    rng2 = random.Random(seed_val ^ 0x151A7D)
    tries = 0
    while len(islands) < islands_n and tries < 240:
        tries += 1
        th = rng2.uniform(0, math.tau)
        size = rng2.uniform(1.6, 3.2)
        dist = ray_poly_radius(main_ring, cx, cy, math.cos(th), math.sin(th)) + rng2.uniform(2.2, 4.5) + size
        x = cx + math.cos(th) * dist
        y = cy + math.sin(th) * dist
        if not (3.5 <= x <= canvas_w - 3.5 and 3.5 <= y <= canvas_h - 3.5):
            continue
        blob = _make_island(x, y, size, rng2)
        if any(not (0 <= p[0] <= canvas_w and 0 <= p[1] <= canvas_h) for p in blob):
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


def generate_region_organic(region, nodes, places, by_id, *,
                            amp_ratio=0.13, amp_min=2.2, amp_max=6.8,
                            pad=2.4, max_bays=3, max_islands=4, bays=None,
                            islands=None, seed=None,
                            avoid_polys=None, main_avoid_polys=None,
                            contain_poly=None, n_ang=360, canvas_w=100.0, canvas_h=100.0,
                            stamp_fps=None):
    """生成固定有机底形：主岛（可选岛链/海湾）；返回 `{polygon, parts}` 或 None。

    `islands` / `bays` 为 None 时读区域数据里的可选布尔字段 `regions[].islands` /
    `regions[].bays`，未写按 False（所有 level 都需显式开启）；传 True/False 强制开关。
    `bays` 也可传整数显式指定海湾数量。
    """
    own = _region_place(region, by_id, places)
    if not own:
        return None
    own_level = own.get("level") or 1
    if islands is None:
        flag = region.get("islands")
        with_islands = flag if isinstance(flag, bool) else False
    else:
        with_islands = bool(islands)
    pts = _subtree_nodes(own["id"], nodes, by_id, stamp_fps)
    if len(pts) < 1:
        return None
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    span = max(max(xs) - min(xs), max(ys) - min(ys))
    bays_default = max_bays if span >= 34 else min(max_bays, 2)
    if bays is None:
        flag = region.get("bays")
        with_bays = flag if isinstance(flag, bool) else False
        bays = bays_default if with_bays else 0
    elif isinstance(bays, bool):
        bays = bays_default if bays else 0
    else:
        bays = max(0, int(bays))
    islands_n = (max_islands if span >= 34 else min(max_islands, 2)) if with_islands else 0
    rid = str(region.get("id") or own["id"])
    seed_key = rid if seed in (None, "") else f"{rid}:{seed}"
    return generate_organic_shape(pts, seed_key=seed_key, level=own_level,
                                  bays=bays, islands=islands_n,
                                  amp_ratio=amp_ratio, amp_min=amp_min, amp_max=amp_max,
                                  pad=pad, avoid_polys=avoid_polys,
                                  main_avoid_polys=main_avoid_polys,
                                  contain_poly=contain_poly, n_ang=n_ang,
                                  canvas_w=canvas_w, canvas_h=canvas_h,
                                  min_size_seed=rid)


def _ensure_l1_regions(layout, places, nodes, by_id, region_ids=None):
    """给还没有区域的 L1 地点补一个区域壳，后续统一生成有机底形。"""
    regions = [r for r in layout.get("regions") or [] if isinstance(r, dict)]
    existing_own = set()
    for r in regions:
        own = _region_place(r, by_id, places)
        if own:
            existing_own.add(own.get("id"))
    l1_with_nodes = set()
    for n in nodes:
        cur = by_id.get(n.get("place"))
        seen = set()
        while cur and cur.get("id") not in seen:
            seen.add(cur.get("id"))
            if cur.get("level") == 1:
                l1_with_nodes.add(cur.get("id"))
                break
            cur = by_id.get(cur.get("parent"))
    for l1 in sorted(l1_with_nodes):
        if l1 in existing_own:
            continue
        place = by_id.get(l1)
        if not place:
            continue
        pid = l1
        rid = "r_" + (pid[2:] if pid.startswith("p_") else pid)
        base_rid = rid
        n = 1
        while any(r.get("id") == rid for r in regions):
            rid = f"{base_rid}_l1" if n == 1 else f"{base_rid}_l1{n}"
            n += 1
        if region_ids and rid not in region_ids:
            continue
        branch = place.get("branch")
        regions.append({
            "id": rid, "name": place.get("name") or pid,
            "shape": "sea" if branch == "ocean" else ("void" if branch == "realm" else "land"),
            "layer": pid,
        })
    layout["regions"] = regions
    return regions


def _ensure_l2_regions(layout, places, nodes, by_id, region_ids=None):
    """给子树内有节点的所有 L2 地点补区域壳（含无子地点的叶子 L2；已有自己区域的不动）。"""
    regions = [r for r in layout.get("regions") or [] if isinstance(r, dict)]
    existing_own = set()
    for r in regions:
        own = _region_place(r, by_id, places)
        if own:
            existing_own.add(own.get("id"))
    l2_with_nodes = set()
    for n in nodes:
        cur, seen = by_id.get(n.get("place")), set()
        while cur and cur.get("id") not in seen:
            seen.add(cur.get("id"))
            if cur.get("level") == 2:
                l2_with_nodes.add(cur.get("id"))
            cur = by_id.get(cur.get("parent"))
    for l2 in sorted(l2_with_nodes):
        if l2 in existing_own:
            continue
        place = by_id.get(l2)
        if not place:
            continue
        rid = "r_" + (l2[2:] if l2.startswith("p_") else l2)
        base_rid, n = rid, 1
        while any(r.get("id") == rid for r in regions):
            rid = f"{base_rid}_l2" if n == 1 else f"{base_rid}_l2{n}"
            n += 1
        if region_ids and rid not in region_ids:
            continue
        branch = place.get("branch")
        regions.append({
            "id": rid, "name": place.get("name") or l2,
            "shape": "sea" if branch == "ocean" else ("void" if branch == "realm" else "land"),
            "layer": l2,
        })
    layout["regions"] = regions
    return regions


def apply_organic_layout(layout, places, region_ids=None, include_missing_l1=True,
                         include_missing_l2=True, islands=None, bays=None, seed=None, **options):
    """把 layout 中指定区域替换成生成的有机底形；返回变更的 region id 列表。"""
    by_id = {p["id"]: p for p in places if isinstance(p, dict) and p.get("id")}
    nodes = layout.get("nodes") or []
    regions = [r for r in layout.get("regions") or [] if isinstance(r, dict)]
    W, H = canvas_size(layout)
    before_ids = {r.get("id") for r in regions}
    if include_missing_l1:
        regions = _ensure_l1_regions(layout, places, nodes, by_id, region_ids)
    if include_missing_l2:
        regions = _ensure_l2_regions(layout, places, nodes, by_id, region_ids)
    created_ids = {r.get("id") for r in regions
                   if isinstance(r, dict) and r.get("id") and r.get("id") not in before_ids}
    targets = [r for r in regions
               if (not region_ids or r.get("id") in region_ids)
               and ((isinstance(r.get("polygon"), list) and len(r["polygon"]) >= 3)
                    or not r.get("polygon"))]
    # 按归属树深度先父后子（嵌套 L2 也先父后子），同深度先大区域后小区域
    def own_place(r):
        return _region_place(r, by_id, places)
    def own_level(r):
        own = own_place(r)
        return own.get("level") or 1 if own else 1
    def own_depth(r):
        cur, seen, d = own_place(r), set(), 0
        while cur and cur.get("id") not in seen:
            seen.add(cur.get("id")); d += 1
            cur = by_id.get(cur.get("parent"))
        return d
    targets.sort(key=lambda r: (own_depth(r), own_level(r), r.get("id") or ""))
    # 其他 L1 节点簇外框：小岛避开别的 L1 节点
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
    target_ids = {r.get("id") for r in targets}
    for r in targets:
        own = _region_place(r, by_id, places)
        if not own:
            continue
        # 找父区域作为子区域限制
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
        cur = own
        own_l1 = None
        seen = set()
        while cur and cur.get("id") not in seen:
            seen.add(cur.get("id"))
            if cur.get("level") == 1:
                own_l1 = cur.get("id")
                break
            cur = by_id.get(cur.get("parent"))
        # 小岛避让：其他 L1 节点簇外框 + 其他区域轮廓
        avoid = [box for l1, box in l1_boxes.items() if l1 != own_l1]
        # 主岛避让：其他 L1 节点安全区 + 其他区域轮廓
        main_avoid = []
        for l1, pts in l1_nodes.items():
            if l1 == own_l1:
                continue
            for x, y in pts:
                h = OTHER_NODE_CLEAR
                main_avoid.append([[x - h, y - h], [x + h, y - h],
                                   [x + h, y + h], [x - h, y + h]])
        # 非 L1 区块避让同父其他分支节点（与审计同口径）
        parent_id = own.get("parent")
        if parent_id in by_id:
            for n in nodes:
                pid = n.get("place")
                if (not pid or not isinstance(n.get("x"), (int, float))
                        or not isinstance(n.get("y"), (int, float))):
                    continue
                if pid == own.get("id") or is_descendant(pid, own.get("id"), by_id):
                    continue
                if pid != parent_id and is_descendant(pid, parent_id, by_id):
                    x, y, h = n["x"], n["y"], OTHER_NODE_CLEAR
                    main_avoid.append([[x - h, y - h], [x + h, y - h],
                                       [x + h, y + h], [x - h, y + h]])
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
                        main_avoid.append(part["polygon"])
            elif pr.get("id") not in target_ids and isinstance(pr.get("polygon"), list):
                avoid.append(pr["polygon"])
                main_avoid.append(pr["polygon"])
        # 非 L1 区块（L2 与子区域）180 点；岛链/海湾按区域字段，所有 level 缺省关闭
        opts = dict(options)
        if own_level(r) > 1:
            opts.setdefault("n_ang", 180)
        out = generate_region_organic(r, nodes, places, by_id,
                                      islands=islands, bays=bays, seed=seed,
                                      avoid_polys=avoid, main_avoid_polys=main_avoid,
                                      contain_poly=contain_poly,
                                      canvas_w=W, canvas_h=H, **opts)
        if not out:
            continue
        old_poly, old_parts = r.get("polygon"), r.get("parts")
        r["polygon"] = out["polygon"]
        r["parts"] = out["parts"]
        generated[r.get("id")] = out
        if r["polygon"] != old_poly or r.get("parts") != old_parts:
            changed.append(r.get("id"))
    # 同 level 无祖先关系区块互相收边
    def level_of(reg):
        o = _region_place(reg, by_id, places)
        return (o.get("level") if o else None) or 1

    def related(a, b):
        oa = _region_place(a, by_id, places)
        ob = _region_place(b, by_id, places)
        if not oa or not ob:
            return False
        return (oa.get("id") == ob.get("id")
                or is_descendant(oa.get("id"), ob.get("id"), by_id)
                or is_descendant(ob.get("id"), oa.get("id"), by_id))

    for _ in range(8):
        moved = False
        for r in targets:
            if not isinstance(r.get("polygon"), list) or len(r["polygon"]) < 3:
                continue
            lv = level_of(r)
            avoids = []
            for o in regions:
                if o is r or not isinstance(o.get("polygon"), list):
                    continue
                if level_of(o) != lv or related(r, o):
                    continue
                for part in o.get("parts") or [{"polygon": o["polygon"]}]:
                    if isinstance(part.get("polygon"), list):
                        avoids.append(part["polygon"])
            if not avoids:
                continue
            cx, cy = poly_centroid(r["polygon"])
            new_ring = _shrink_out_of_avoid(r["polygon"], cx, cy, avoids)
            if new_ring != r["polygon"]:
                r["polygon"] = new_ring
                if isinstance(r.get("parts"), list) and r["parts"]:
                    r["parts"][0]["polygon"] = new_ring
                moved = True
            parts = r.get("parts") if isinstance(r.get("parts"), list) else []
            if len(parts) > 1:
                keep = [parts[0]] + [pt for pt in parts[1:]
                                     if not _poly_hits_any(pt.get("polygon") or [], avoids)]
                if len(keep) != len(parts):
                    r["parts"] = keep; moved = True
        if not moved:
            break
    if created_ids:
        from .regen import _relocate_foreign_overlaps
        _relocate_foreign_overlaps(layout, places, by_id, seed,
                                   only_region_ids=created_ids,
                                   fps=options.get("stamp_fps"))
    return changed
