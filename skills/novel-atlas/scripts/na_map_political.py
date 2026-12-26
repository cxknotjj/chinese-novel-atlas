# 由 scripts/sync_skills.py 从 scripts/novel_atlas/map/political.py 生成，请勿手改。
"""势力面几何：并入下属地点区块面 + 成员子树节点核心、外部非下属 L1/L2 排斥的单环凹轮廓与超簇排序。

纯 Python 标准库、固定输入可复现；输出仍是单个 `polygon`（默认 180 点）与多边形内部 `label_at`，
不改前端绘制契约（前端 `drawAtlasPolitical` 已做 Chaikin 平滑）。
"""

from __future__ import annotations

import heapq
import math

from .common import point_in_poly
from .overlap import _region_place, region_parts

_MEM_CORE_MAX = 2.6
_MEM_CORE_MIN = 0.8
_HARD_CLEAR_MAX = 2.2
_HARD_CLEAR_MIN = 0.4


def place_level(place, by_id) -> int:
    """地点 level（1–4）：显式字段优先，缺失按 parent 深度推定（regen 与势力取点共用）。"""
    lv = place.get("level") if isinstance(place, dict) else None
    if isinstance(lv, int) and not isinstance(lv, bool) and 1 <= lv <= 4:
        return lv
    depth, cur, seen = 1, place, set()
    while isinstance(cur, dict) and cur.get("parent") in by_id and cur.get("id") not in seen:
        seen.add(cur.get("id"))
        cur = by_id[cur["parent"]]
        depth += 1
    return min(4, depth)


def member_subtree_ids(place_ids, by_id) -> set:
    """`place_ids` 中在 by_id 内的地点 + 其全部行政子树（含自身）的 id 集合。"""
    roots = {pid for pid in (place_ids or ()) if pid in by_id}
    out = set()
    for pid in by_id:
        cur, seen = by_id.get(pid), set()
        while cur and cur.get("id") not in seen:
            seen.add(cur.get("id"))
            if cur.get("id") in roots:
                out.add(pid)
                break
            cur = by_id.get(cur.get("parent"))
    return out


def _ancestor_ids(sub_ids, by_id) -> set:
    out = set()
    for pid in sub_ids:
        cur, seen = by_id.get(pid), set()
        while cur and cur.get("parent") in by_id and cur["parent"] not in seen:
            par = cur["parent"]
            out.add(par)
            seen.add(par)
            cur = by_id.get(par)
    return out


def political_targets(pr, nodes, by_id, visible_ids=None):
    """返回 `(member_pts, hard_pts, soft_pts)`（节点中心坐标元组列表，去重且确定顺序）。

    - `member_pts`：`pr.places` 行政子树内、有合法坐标节点且在主图可见（`visible_ids` 为 None 时不筛）
      的中心点（不含 stamp 外框）。
    - `hard_pts`：既非成员子树也非成员行政祖先的非下属 L1/L2 节点中心。
    - `soft_pts`：其余非下属、非祖先的 L3/L4 节点中心（排除已硬排斥外部 L1/L2 的子树节点）。
    """
    listed = [pid for pid in (pr.get("places") or ()) if pid in by_id]
    sub_ids = member_subtree_ids(listed, by_id)
    anc_ids = _ancestor_ids(sub_ids, by_id)
    hard_l2_ids = {n.get("place") for n in nodes
                   if n.get("place") in by_id and n["place"] not in sub_ids
                   and n["place"] not in anc_ids and place_level(by_id[n["place"]], by_id) in (1, 2)}
    hard_subtree = member_subtree_ids(hard_l2_ids, by_id) - sub_ids if hard_l2_ids else set()

    def _xy(n):
        x, y = n.get("x"), n.get("y")
        ok = isinstance(x, (int, float)) and not isinstance(x, bool) and \
            isinstance(y, (int, float)) and not isinstance(y, bool)
        return (float(x), float(y)) if ok else None

    member_pts, hard_pts, soft_pts = [], [], []
    seen_m, seen_h, seen_s = set(), set(), set()
    for n in nodes:
        pid = n.get("place")
        if pid not in by_id:
            continue
        xy = _xy(n)
        if xy is None:
            continue
        if pid in sub_ids:
            if (visible_ids is None or pid in visible_ids) and xy not in seen_m:
                seen_m.add(xy)
                member_pts.append(xy)
        elif pid not in anc_ids:
            lv = place_level(by_id[pid], by_id)
            if lv in (1, 2):
                if xy not in seen_h:
                    seen_h.add(xy)
                    hard_pts.append(xy)
            elif pid not in hard_subtree and xy not in seen_s:
                seen_s.add(xy)
                soft_pts.append(xy)
    return member_pts, hard_pts, soft_pts


def political_region_polys(pr, regions, places, by_id):
    """返回 `(member_polys, hard_polys)`：势力要并入的下属区块面与走廊避让的外部区块面。

    - `member_polys`：所属地点（`_region_place` 解析结果或 `layer`）落在 `pr.places` 行政子树内的
      区块多边形（优先 `parts` 各片，无 `parts` 用 `polygon`），整块并入势力面。
    - `hard_polys`：既非下属也非成员行政祖先的外部 L1/L2 区块多边形（走廊尽量绕开、不填入）。
    """
    listed = [pid for pid in (pr.get("places") or ()) if pid in by_id]
    sub_ids = member_subtree_ids(listed, by_id)
    anc_ids = _ancestor_ids(sub_ids, by_id)
    member_polys, hard_polys = [], []
    for r in regions or ():
        if not isinstance(r, dict):
            continue
        parts = [p["polygon"] for p in region_parts(r)]
        if not parts:
            continue
        own = _region_place(r, by_id, places)
        oid = own["id"] if own else r.get("layer")
        layer_id = r.get("layer")
        if oid in sub_ids or layer_id in sub_ids:
            member_polys.extend(parts)
            continue
        if oid in anc_ids or layer_id in anc_ids:
            continue
        ref_p = own or by_id.get(layer_id) or {}
        if place_level(ref_p, by_id) in (1, 2):
            hard_polys.extend(parts)
    return member_polys, hard_polys


def faction_layout_order(layout, by_id, relations=None):
    """构造 `(faction_of_node, faction_rank)`：节点 place → 所属势力 key，以及势力 key → 超簇次序。

    节点归属取 `pr.places` 子树（重复归属取 `political_regions` 先声明者）；超簇次序按
    `relations` 中势力 org 之间的 alliance/service 正权重、conflict 负权重做贪心关系链排序，
    缺边或平手退回声明顺序。无势力面或无成员时返回 `({}, {})`。
    """
    pol = layout.get("political_regions") if isinstance(layout, dict) else None
    if not isinstance(pol, list) or not pol:
        return {}, {}
    faction_of = {}
    decl_keys = []
    org_to_key = {}
    for i, pr in enumerate(pol):
        if not isinstance(pr, dict):
            continue
        key = str(pr.get("id") or pr.get("org") or f"pr_{i}")
        if key not in decl_keys:
            decl_keys.append(key)
        org = pr.get("org")
        if isinstance(org, str) and org:
            org_to_key.setdefault(org, key)
        sub = member_subtree_ids(pr.get("places"), by_id)
        for pid in sorted(sub):
            faction_of.setdefault(pid, key)
    if not faction_of:
        return {}, {}

    idx_of = {k: i for i, k in enumerate(decl_keys)}
    rel_score = {k: {} for k in decl_keys}
    for r in relations or ():
        if not isinstance(r, dict):
            continue
        a, b = org_to_key.get(r.get("s")), org_to_key.get(r.get("t"))
        if not a or not b or a == b or a not in rel_score or b not in rel_score:
            continue
        w = r.get("weight")
        w = float(w) if isinstance(w, (int, float)) and not isinstance(w, bool) else 1.0
        rt = r.get("type")
        if rt in ("alliance", "service"):
            delta = w
        elif rt == "conflict":
            delta = -w
        else:
            continue
        rel_score[a][b] = rel_score[a].get(b, 0.0) + delta
        rel_score[b][a] = rel_score[b].get(a, 0.0) + delta

    remaining = set(decl_keys)
    chain = []
    cur = decl_keys[0]
    while cur is not None:
        chain.append(cur)
        remaining.discard(cur)
        if not remaining:
            break
        cur = min(remaining, key=lambda k: (-sum(rel_score[k].get(c, 0.0) for c in chain),
                                           idx_of[k]))
    faction_rank = {k: pos for pos, k in enumerate(chain)}
    return faction_of, faction_rank


# ---------------------------------------------------------------------------
# 栅格掩码与路径
# ---------------------------------------------------------------------------

def _scanline_inside_mask(poly, x0, y0, gx, gy, cw, ch):
    mask = bytearray(gx * gy)
    if not poly or len(poly) < 3:
        return mask
    for j in range(gy):
        wy = y0 + (j + 0.5) * ch
        xs = []
        for k in range(len(poly)):
            ax, ay = poly[k]
            bx, by = poly[(k + 1) % len(poly)]
            if (ay > wy) != (by > wy):
                xs.append(ax + (wy - ay) * (bx - ax) / (by - ay))
        xs.sort()
        row = j * gx
        for k in range(0, len(xs) - 1, 2):
            i0 = max(0, math.ceil((xs[k] - x0) / cw - 0.5))
            i1 = min(gx - 1, math.floor((xs[k + 1] - x0) / cw - 0.5))
            for i in range(i0, i1 + 1):
                mask[row + i] = 1
    return mask


def _components4(fg, gx, gy):
    seen = bytearray(len(fg))
    comps = []
    for start in range(len(fg)):
        if not fg[start] or seen[start]:
            continue
        seen[start] = 1
        q = [start]
        for idx in q:
            i, j = idx % gx, idx // gx
            for ni, nj in ((i - 1, j), (i + 1, j), (i, j - 1), (i, j + 1)):
                if 0 <= ni < gx and 0 <= nj < gy:
                    nb = nj * gx + ni
                    if fg[nb] and not seen[nb]:
                        seen[nb] = 1
                        q.append(nb)
        comps.append(q)
    return comps


def _member_core_connected(fg, member_cells, gx, gy):
    if not member_cells:
        return True
    start = member_cells[0]
    if not fg[start]:
        return False
    seen = bytearray(len(fg))
    seen[start] = 1
    q = [start]
    found = 0
    targets = set(member_cells)
    for idx in q:
        if idx in targets:
            found += 1
            if found == len(targets):
                return True
        i, j = idx % gx, idx // gx
        for ni, nj in ((i - 1, j), (i + 1, j), (i, j - 1), (i, j + 1)):
            if 0 <= ni < gx and 0 <= nj < gy:
                nb = nj * gx + ni
                if fg[nb] and not seen[nb]:
                    seen[nb] = 1
                    q.append(nb)
    return False


def _bridge_diagonals(fg, gx, gy, forbid=None):
    """消除仅对角相接造成的自触：补四邻接桥格（不补进 forbid 硬排斥盘格）。"""
    for _ in range(6):
        changed = False
        for j in range(gy - 1):
            row = j * gx
            for i in range(gx - 1):
                a, b = row + i, row + i + 1
                c, d = row + gx + i, row + gx + i + 1
                if fg[a] and fg[d] and not fg[b] and not fg[c]:
                    pick = b if (forbid is None or not forbid[b]) else c
                    if forbid is None or not forbid[pick]:
                        fg[pick] = 1
                        changed = True
                elif fg[b] and fg[c] and not fg[a] and not fg[d]:
                    pick = a if (forbid is None or not forbid[a]) else d
                    if forbid is None or not forbid[pick]:
                        fg[pick] = 1
                        changed = True
        if not changed:
            return


def _stamp_disk(arr, x0, y0, gx, gy, cw, ch, cx, cy, radius, value, allowed=None, protect=None):
    i0 = max(0, int(math.floor((cx - radius - x0) / cw)))
    i1 = min(gx - 1, int(math.ceil((cx + radius - x0) / cw)))
    j0 = max(0, int(math.floor((cy - radius - y0) / ch)))
    j1 = min(gy - 1, int(math.ceil((cy + radius - y0) / ch)))
    r2 = radius * radius
    for j in range(j0, j1 + 1):
        wy = y0 + (j + 0.5) * ch
        dy2 = (wy - cy) ** 2
        if dy2 > r2:
            continue
        row = j * gx
        for i in range(i0, i1 + 1):
            wx = x0 + (i + 0.5) * cw
            if (wx - cx) ** 2 + dy2 <= r2:
                idx = row + i
                if allowed is not None and not allowed[idx]:
                    continue
                if protect is not None and protect[idx]:
                    continue
                arr[idx] = value


def _stamp_polyline(arr, x0, y0, gx, gy, cw, ch, pts, radii, value, allowed=None, protect=None):
    """沿折线以 ≤ min(cw,ch)*0.5 的步长连续盖章，保证光栅化为 4-连通厚带。"""
    for k in range(len(pts) - 1):
        ax, ay = pts[k]
        bx, by = pts[k + 1]
        seg = math.hypot(bx - ax, by - ay)
        steps = max(1, math.ceil(seg / (min(cw, ch) * 0.5)))
        for s in range(steps + 1):
            t = s / steps
            r = radii[k] + (radii[k + 1] - radii[k]) * t
            _stamp_disk(arr, x0, y0, gx, gy, cw, ch, ax + (bx - ax) * t, ay + (by - ay) * t,
                        r, value, allowed=allowed, protect=protect)


def _dijkstra(gx, gy, cw, ch, clear_h, soft_pen, allowed, start_cells, is_goal, block_mask=None):
    """多源 Dijkstra，返回到首个目标格的路径索引列表（含起点与终点）。"""
    n = gx * gy
    dist = [math.inf] * n
    prev = [-1] * n
    is_start = bytearray(n)
    pq = []
    for s in start_cells:
        if 0 <= s < n:
            dist[s] = 0.0
            is_start[s] = 1
            pq.append((0.0, s))
    if not pq:
        return None
    heapq.heapify(pq)
    neighbors = ((-1, 0, 1.0), (1, 0, 1.0), (0, -1, 1.0), (0, 1, 1.0),
                 (-1, -1, math.sqrt(2)), (1, -1, math.sqrt(2)),
                 (-1, 1, math.sqrt(2)), (1, 1, math.sqrt(2)))
    unit = min(cw, ch)
    while pq:
        d, idx = heapq.heappop(pq)
        if d > dist[idx] + 1e-9:
            continue
        if is_goal(idx) and not is_start[idx]:
            path = [idx]
            cur = prev[idx]
            while cur != -1:
                path.append(cur)
                cur = prev[cur]
            path.reverse()
            return path
        i, j = idx % gx, idx // gx
        for di, dj, mul in neighbors:
            ni, nj = i + di, j + dj
            if not (0 <= ni < gx and 0 <= nj < gy):
                continue
            nb = nj * gx + ni
            if block_mask is not None and block_mask[nb]:
                continue
            extra = 0.0
            if clear_h[nb] < 0.0:
                extra += 800.0
            elif clear_h[nb] < 1.5:
                extra += 12.0 * (1.5 - clear_h[nb])
            extra += soft_pen[nb] * 5.0
            if not allowed[nb]:
                extra += 500.0
            nd = d + unit * mul * (1.0 + extra)
            if nd < dist[nb] - 1e-9:
                dist[nb] = nd
                prev[nb] = idx
                heapq.heappush(pq, (nd, nb))
    return None


# ---------------------------------------------------------------------------
# 单环边界追踪、简化与重采样
# ---------------------------------------------------------------------------

def _ring_area(ring):
    a = 0.0
    n = len(ring)
    for i in range(n):
        x1, y1 = ring[i]
        x2, y2 = ring[(i + 1) % n]
        a += x1 * y2 - x2 * y1
    return a / 2


def _trace_best_loop(mask, gx, gy, x0, y0, cw, ch):
    """从 4-连通掩码提取面积最大的外环（与前端 55-map-region-surface.js 有向边同思路）。"""
    stride = gx + 1
    best = []
    best_area = 0.0
    # 逐边索引存邻接（清晰且无重复构表）
    adj = {}
    edge_list = []
    for j in range(gy):
        for i in range(gx):
            if not mask[j * gx + i]:
                continue
            segs = []
            if j == 0 or not mask[(j - 1) * gx + i]:
                segs.append((i, j, i + 1, j, 1, 0))
            if i == gx - 1 or not mask[j * gx + i + 1]:
                segs.append((i + 1, j, i + 1, j + 1, 0, 1))
            if j == gy - 1 or not mask[(j + 1) * gx + i]:
                segs.append((i + 1, j + 1, i, j + 1, -1, 0))
            if i == 0 or not mask[j * gx + i - 1]:
                segs.append((i, j + 1, i, j, 0, -1))
            for ax, ay, bx, by, dx, dy in segs:
                eid = len(edge_list)
                k0 = ay * stride + ax
                k1 = by * stride + bx
                edge_list.append((eid, k1, dx, dy))
                adj.setdefault(k0, []).append(eid)
    used = bytearray(len(edge_list))
    for eid0 in range(len(edge_list)):
        if used[eid0]:
            continue
        loop_keys = []
        cur_e = eid0
        cur_key = None
        # 找起点 key
        for k0, lst in adj.items():
            if eid0 in lst:
                cur_key = k0
                break
        in_dx, in_dy = edge_list[cur_e][2], edge_list[cur_e][3]
        guard = 0
        while not used[cur_e] and guard < len(edge_list) * 2:
            guard += 1
            used[cur_e] = 1
            loop_keys.append(cur_key)
            _, k1, _, _ = edge_list[cur_e]
            cur_key = k1
            if cur_key == loop_keys[0]:
                break
            outs = [adj_e for adj_e in adj.get(cur_key, ()) if not used[adj_e]]
            if not outs:
                break
            best_next, best_t = None, None
            for cand in outs:
                _, _, cdx, cdy = edge_list[cand]
                t = math.atan2(cdy, cdx) - math.atan2(in_dy, in_dx)
                while t <= -math.pi:
                    t += math.tau
                while t > math.pi:
                    t -= math.tau
                if best_t is None or t < best_t:
                    best_t, best_next = t, cand
            _, _, in_dx, in_dy = edge_list[best_next]
            cur_e = best_next
        if len(loop_keys) >= 4:
            pts = [[x0 + (k % stride) * cw, y0 + (k // stride) * ch] for k in loop_keys]
            a = abs(_ring_area(pts))
            if a > best_area:
                best_area, best = a, pts
    return best


def _dp_open(pts, tol):
    if len(pts) <= 2:
        return list(pts)
    keep = [False] * len(pts)
    keep[0] = keep[-1] = True
    stack = [(0, len(pts) - 1)]
    tol2 = tol * tol
    while stack:
        s, e = stack.pop()
        if e - s < 2:
            continue
        ax, ay = pts[s]
        bx, by = pts[e]
        vx, vy = bx - ax, by - ay
        L2 = vx * vx + vy * vy
        best_d2, best_i = -1.0, -1
        for i in range(s + 1, e):
            px, py = pts[i]
            if L2 < 1e-12:
                d2 = (px - ax) ** 2 + (py - ay) ** 2
            else:
                t = max(0.0, min(1.0, ((px - ax) * vx + (py - ay) * vy) / L2))
                d2 = (px - (ax + vx * t)) ** 2 + (py - (ay + vy * t)) ** 2
            if d2 > best_d2:
                best_d2, best_i = d2, i
        if best_d2 > tol2 and best_i > 0:
            keep[best_i] = True
            stack.append((s, best_i))
            stack.append((best_i, e))
    return [pts[i] for i in range(len(pts)) if keep[i]]


def _simplify_closed(points, tol):
    if tol <= 0 or len(points) < 4:
        return [list(p) for p in points]
    x0, y0 = points[0]
    far_i = max(range(1, len(points)),
                key=lambda i: (points[i][0] - x0) ** 2 + (points[i][1] - y0) ** 2)
    seg1 = _dp_open(points[:far_i + 1], tol)
    seg2 = _dp_open(points[far_i:] + [points[0]], tol)
    out = seg1[:-1] + seg2[:-1]
    return out if len(out) >= 3 else [list(p) for p in points]


def _seg_strict_cross(a, b, c, d):
    def orient(p, q, r):
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
    return orient(a, b, c) * orient(a, b, d) < -1e-9 and \
        orient(c, d, a) * orient(c, d, b) < -1e-9


def _is_simple(poly):
    n = len(poly)
    if n < 3:
        return False
    for i in range(n):
        a, b = poly[i], poly[(i + 1) % n]
        if math.hypot(b[0] - a[0], b[1] - a[1]) < 1e-4:
            return False
        for j in range(i + 2, n):
            if i == 0 and j == n - 1:
                continue
            if _seg_strict_cross(a, b, poly[j], poly[(j + 1) % n]):
                return False
    return True


def _resample_closed(poly, n_out):
    n = len(poly)
    lens = [math.hypot(poly[(i + 1) % n][0] - poly[i][0], poly[(i + 1) % n][1] - poly[i][1])
            for i in range(n)]
    total = sum(lens)
    out = []
    seg_i, acc = 0, 0.0
    for k in range(n_out):
        target = total * k / n_out
        while seg_i < n - 1 and acc + lens[seg_i] < target - 1e-12:
            acc += lens[seg_i]
            seg_i += 1
        L = lens[seg_i]
        t = (target - acc) / L if L > 1e-12 else 0.0
        t = max(0.0, min(1.0, t))
        ax, ay = poly[seg_i]
        bx, by = poly[(seg_i + 1) % n]
        out.append([round(ax + (bx - ax) * t, 2), round(ay + (by - ay) * t, 2)])
    return out


def _seg_dist(px, py, ax, ay, bx, by):
    vx, vy = bx - ax, by - ay
    l2 = vx * vx + vy * vy
    t = max(0.0, min(1.0, ((px - ax) * vx + (py - ay) * vy) / l2)) if l2 > 1e-12 else 0.0
    return math.hypot(px - (ax + vx * t), py - (ay + vy * t))


def _label_at(poly, anchor, avoid_centers=()):
    """在多边形内部最大化 min(到边界欧氏距离, 到最近节点距离 - 1.6)，平手时靠近 anchor。"""
    x0, x1 = min(p[0] for p in poly), max(p[0] for p in poly)
    y0, y1 = min(p[1] for p in poly), max(p[1] for p in poly)
    n = len(poly)
    ny = max(1, int((y1 - y0) / 0.5))
    nx = max(1, int((x1 - x0) / 0.5))
    best = None
    for j in range(ny + 1):
        wy = y0 + (y1 - y0) * j / ny
        for i in range(nx + 1):
            wx = x0 + (x1 - x0) * i / nx
            if not point_in_poly(wx, wy, poly):
                continue
            d_edge = min(_seg_dist(wx, wy, poly[k][0], poly[k][1],
                                   poly[(k + 1) % n][0], poly[(k + 1) % n][1])
                         for k in range(n))
            if d_edge < 0.8:
                continue
            d_node = min((math.hypot(wx - ax, wy - ay) for ax, ay in avoid_centers), default=99.0)
            score = min(d_edge, d_node - 1.6)
            d2 = round((wx - anchor[0]) ** 2 + (wy - anchor[1]) ** 2, 3)
            key = (-round(score, 3), d2, round(wx, 2), round(wy, 2))
            if best is None or key < best:
                best = key
    if best is not None:
        return [best[2], best[3]]
    return [round(anchor[0], 2), round(anchor[1], 2)]


# ---------------------------------------------------------------------------
# 主生成器
# ---------------------------------------------------------------------------

def _dilate1(mask, gx, gy):
    out = bytearray(mask)
    for j in range(gy):
        row = j * gx
        for i in range(gx):
            if not mask[row + i]:
                continue
            if i > 0:
                out[row + i - 1] = 1
            if i < gx - 1:
                out[row + i + 1] = 1
            if j > 0:
                out[row - gx + i] = 1
            if j < gy - 1:
                out[row + gx + i] = 1
    return out


def _clean_polys(polys):
    out = []
    for poly in polys or ():
        if isinstance(poly, (list, tuple)) and len(poly) >= 3:
            pts = [(float(p[0]), float(p[1])) for p in poly]
            if _ring_area(pts) != 0.0:
                out.append(pts)
    return out


def generate_political_shape(member_pts, *, hard_pts=(), soft_pts=(), contain_poly=None,
                             member_regions=(), hard_regions=(), label_avoid_pts=None,
                             seed_key="", n_out=180, canvas_w=100.0, canvas_h=100.0):
    """生成合并下属区块面与成员点、硬排斥外部 L1/L2 的单环凹多边形 `{polygon, label_at}`。

    成员与成员区块全无时返回 None；窄走廊只用于连通块外散落成员点，不替代成员区块本身。
    """
    member_pts = sorted({(float(p[0]), float(p[1])) for p in member_pts})
    member_regions = _clean_polys(member_regions)
    hard_regions = _clean_polys(hard_regions)
    if not member_pts and not member_regions:
        return None
    hard_pts = sorted({(float(p[0]), float(p[1])) for p in hard_pts})
    soft_pts = sorted({(float(p[0]), float(p[1])) for p in soft_pts})

    all_mx = [p[0] for p in member_pts] + [p[0] for poly in member_regions for p in poly]
    all_my = [p[1] for p in member_pts] + [p[1] for poly in member_regions for p in poly]
    mx0, mx1 = min(all_mx), max(all_mx)
    my0, my1 = min(all_my), max(all_my)
    span = max(mx1 - mx0, my1 - my0, 12.0)
    m_pad = max(10.0, span * 0.22)
    x0, y0 = max(0.0, mx0 - m_pad), max(0.0, my0 - m_pad)
    x1, y1 = min(canvas_w, mx1 + m_pad), min(canvas_h, my1 + m_pad)
    if x1 - x0 < 8.0:
        x0, x1 = max(0.0, min(canvas_w - 8.0, (mx0 + mx1) / 2 - 4.0)), min(canvas_w, x0 + 8.0)
        x1 = min(canvas_w, max(x1, x0 + 8.0))
    if y1 - y0 < 8.0:
        y0, y1 = max(0.0, min(canvas_h - 8.0, (my0 + my1) / 2 - 4.0)), min(canvas_h, y0 + 8.0)
        y1 = min(canvas_h, max(y1, y0 + 8.0))

    gx = min(300, max(24, math.ceil((x1 - x0) / 0.35)))
    gy = min(300, max(24, math.ceil((y1 - y0) / 0.35)))
    while gx * gy > 80000 and (gx > 24 or gy > 24):
        if gx >= gy and gx > 24:
            gx -= 4
        elif gy > 24:
            gy -= 4
    cw, ch = (x1 - x0) / gx, (y1 - y0) / gy
    n_cells = gx * gy
    unit = min(cw, ch)

    allowed = _scanline_inside_mask(contain_poly, x0, y0, gx, gy, cw, ch) if contain_poly \
        else bytearray([1]) * n_cells

    # 成员核心与下属区块面（区块外扩 1 格做底形余量，防止简化/重采样削掉区块边缘）
    member_core = bytearray(n_cells)
    for mx, my in member_pts:
        d_mh = min((math.hypot(mx - hx, my - hy) for hx, hy in hard_pts), default=99.0)
        r_c = min(_MEM_CORE_MAX, max(_MEM_CORE_MIN, 0.5 * d_mh))
        _stamp_disk(member_core, x0, y0, gx, gy, cw, ch, mx, my, r_c, 1)
        ci = min(gx - 1, max(0, int((mx - x0) / cw)))
        cj = min(gy - 1, max(0, int((my - y0) / ch)))
        member_core[cj * gx + ci] = 1

    must_keep = bytearray(member_core)
    block_base = bytearray(member_core)
    block_samples = []
    for mp in member_regions:
        m_mask = _scanline_inside_mask(mp, x0, y0, gx, gy, cw, ch)
        for i in range(n_cells):
            if m_mask[i]:
                must_keep[i] = 1
        dil = _dilate1(m_mask, gx, gy)
        for i in range(n_cells):
            if dil[i]:
                block_base[i] = 1
        bx0, by0 = min(p[0] for p in mp), min(p[1] for p in mp)
        bx1, by1 = max(p[0] for p in mp), max(p[1] for p in mp)
        for ii in range(1, 8):
            for jj in range(1, 8):
                sx = bx0 + (bx1 - bx0) * ii / 8.0
                sy = by0 + (by1 - by0) * jj / 8.0
                if point_in_poly(sx, sy, mp):
                    block_samples.append((sx, sy))

    # 硬目标排斥：外部节点盘 + 外部非下属区块面
    hard_local = [h for h in hard_pts if x0 - 12 <= h[0] <= x1 + 12 and y0 - 12 <= h[1] <= y1 + 12]
    clear_h = [math.inf] * n_cells
    hard_block = bytearray(n_cells)
    for hx, hy in hard_local:
        d_hm = min((math.hypot(hx - mx, hy - my) for mx, my in member_pts), default=12.0)
        r_h = min(_HARD_CLEAR_MAX, max(_HARD_CLEAR_MIN, 0.4 * d_hm))
        i0 = max(0, int(math.floor((hx - r_h - 4.0 - x0) / cw)))
        i1 = min(gx - 1, int(math.ceil((hx + r_h + 4.0 - x0) / cw)))
        j0 = max(0, int(math.floor((hy - r_h - 4.0 - y0) / ch)))
        j1 = min(gy - 1, int(math.ceil((hy + r_h + 4.0 - y0) / ch)))
        for j in range(j0, j1 + 1):
            wy = y0 + (j + 0.5) * ch
            row = j * gx
            for i in range(i0, i1 + 1):
                wx = x0 + (i + 0.5) * cw
                gap = math.hypot(wx - hx, wy - hy) - r_h
                if gap < clear_h[row + i]:
                    clear_h[row + i] = gap
                if gap < 0:
                    hard_block[row + i] = 1

    hard_poly_mask = bytearray(n_cells)
    for hp in hard_regions:
        hm = _scanline_inside_mask(hp, x0, y0, gx, gy, cw, ch)
        for i in range(n_cells):
            if hm[i]:
                hard_poly_mask[i] = 1
                hard_block[i] = 1
    # 区块面周边软排斥带（BFS 多层扩散，避免走廊擦着外部区块边沿走）
    frontier = [i for i in range(n_cells) if hard_poly_mask[i]]
    dist_hm = [-1] * n_cells
    for i in frontier:
        dist_hm[i] = 0
    head, band = 0, 8
    while head < len(frontier):
        idx = frontier[head]
        head += 1
        d = dist_hm[idx]
        if d >= band:
            continue
        i, j = idx % gx, idx // gx
        for ni, nj in ((i - 1, j), (i + 1, j), (i, j - 1), (i, j + 1)):
            if 0 <= ni < gx and 0 <= nj < gy:
                nb = nj * gx + ni
                if dist_hm[nb] < 0:
                    dist_hm[nb] = d + 1
                    gap = (d + 0.5) * unit
                    if gap < clear_h[nb]:
                        clear_h[nb] = gap
                    frontier.append(nb)

    # 下属自身格不施加硬排斥
    for i in range(n_cells):
        if must_keep[i]:
            hard_block[i] = 0
            if clear_h[i] < 1.5:
                clear_h[i] = 1.5

    soft_pen = [0.0] * n_cells
    for sx, sy in soft_pts:
        i0 = max(0, int(math.floor((sx - 3.0 - x0) / cw)))
        i1 = min(gx - 1, int(math.ceil((sx + 3.0 - x0) / cw)))
        j0 = max(0, int(math.floor((sy - 3.0 - y0) / ch)))
        j1 = min(gy - 1, int(math.ceil((sy + 3.0 - y0) / ch)))
        for j in range(j0, j1 + 1):
            wy = y0 + (j + 0.5) * ch
            row = j * gx
            for i in range(i0, i1 + 1):
                wx = x0 + (i + 0.5) * cw
                d = math.hypot(wx - sx, wy - sy)
                if d < 3.0:
                    v = 3.0 - d
                    if v > soft_pen[row + i]:
                        soft_pen[row + i] = v

    fg = bytearray(block_base)
    must_cells = [i for i in range(n_cells) if must_keep[i]]
    must_set = set(must_cells)
    start0 = must_cells[0]
    conn = set()
    for comp in _components4(fg, gx, gy):
        if start0 in comp:
            conn.update(comp)
            break

    # 最小代价窄走廊把下属区块与散落成员核心连通（下属全包优先，尽量绕开外部区块与硬点）
    for _ in range(min(96, len(member_pts) + len(member_regions) * 4 + 8)):
        pending = must_set - conn
        if not pending:
            break
        start_list = sorted(conn)

        def _goal(idx):
            return idx in pending

        path = _dijkstra(gx, gy, cw, ch, clear_h, soft_pen, allowed, start_list, _goal,
                         block_mask=hard_block)
        if not path:
            path = _dijkstra(gx, gy, cw, ch, clear_h, soft_pen, allowed, start_list, _goal)
        if not path:
            break
        pts = [(x0 + (idx % gx + 0.5) * cw, y0 + (idx // gx + 0.5) * ch) for idx in path]
        radii = []
        for idx in path:
            gap = clear_h[idx]
            w = 1.1 if math.isinf(gap) else min(1.1, max(0.45, 0.35 * max(0.0, gap)))
            radii.append(max(w, unit * 1.1))
        _stamp_polyline(fg, x0, y0, gx, gy, cw, ch, pts, radii, 1, allowed=allowed, protect=hard_block)
        _bridge_diagonals(fg, gx, gy, forbid=hard_block)
        conn = set()
        for comp in _components4(fg, gx, gy):
            if start0 in comp:
                conn.update(comp)
                break

    # 从底形中清掉外部硬区块内部（成员格除外），保证外部区块不被包进势力面
    for i in range(n_cells):
        if hard_poly_mask[i] and not must_keep[i]:
            fg[i] = 0
    _bridge_diagonals(fg, gx, gy, forbid=hard_block)
    for i in range(n_cells):
        if hard_poly_mask[i] and not must_keep[i]:
            fg[i] = 0

    # 内孔向外部开窄通道成凹湾（绝不切穿 must_keep：成员核心 ∪ 下属区块格）
    import hashlib
    off = int(hashlib.md5(seed_key.encode("utf-8")).hexdigest()[:8], 16) % 32
    inv = bytearray(0 if v else 1 for v in fg)
    for hole in _components4(inv, gx, gy):
        touches_border = any((idx % gx) in (0, gx - 1) or (idx // gx) in (0, gy - 1) for idx in hole)
        if touches_border or len(hole) < 4:
            continue
        hole_set = set(hole)
        hx = sum(x0 + (idx % gx + 0.5) * cw for idx in hole) / len(hole)
        hy = sum(y0 + (idx // gx + 0.5) * ch for idx in hole) / len(hole)
        rays = []
        for k in range(32):
            ang = math.tau * k / 32
            ca, sa = math.cos(ang), math.sin(ang)
            ts = []
            if ca > 1e-9:
                ts.append((x1 - hx) / ca)
            elif ca < -1e-9:
                ts.append((x0 - hx) / ca)
            if sa > 1e-9:
                ts.append((y1 - hy) / sa)
            elif sa < -1e-9:
                ts.append((y0 - hy) / sa)
            t_exit = min(t for t in ts if t >= 0)
            tie = (k - off) % 32
            rays.append((round(t_exit, 4), tie, hx, hy, ca, sa, t_exit))
        rays.sort(key=lambda r: (r[0], r[1]))
        for _, _, rx0, ry0, ca, sa, t_exit in rays:
            steps = max(4, int(t_exit / (unit * 0.5)))
            pts = [(rx0 + ca * t_exit * s / steps, ry0 + sa * t_exit * s / steps)
                   for s in range(steps + 1)]
            start_k = 0
            for s, (px, py) in enumerate(pts):
                ci = min(gx - 1, max(0, int((px - x0) / cw)))
                cj = min(gy - 1, max(0, int((py - y0) / ch)))
                if cj * gx + ci in hole_set:
                    start_k = max(0, s - 2)
                    break
            pts = pts[start_k:]
            fg2 = bytearray(fg)
            radii = [0.7] * len(pts)
            _stamp_polyline(fg2, x0, y0, gx, gy, cw, ch, pts, radii, 0, protect=must_keep)
            _bridge_diagonals(fg2, gx, gy, forbid=hard_block)
            inv2 = bytearray(0 if v else 1 for v in fg2)
            comp0 = None
            for comp in _components4(inv2, gx, gy):
                if hole[0] in comp:
                    comp0 = comp
                    break
            reaches_border = comp0 is not None and any(
                (idx % gx) in (0, gx - 1) or (idx // gx) in (0, gy - 1) for idx in comp0)
            if reaches_border and _member_core_connected(fg2, must_cells, gx, gy):
                fg = fg2
                break

    base_loop = _trace_best_loop(fg, gx, gy, x0, y0, cw, ch)
    if len(base_loop) < 4:
        return None
    if member_pts:
        anchor = (sum(p[0] for p in member_pts) / len(member_pts),
                  sum(p[1] for p in member_pts) / len(member_pts))
    elif block_samples:
        anchor = (sum(p[0] for p in block_samples) / len(block_samples),
                  sum(p[1] for p in block_samples) / len(block_samples))
    else:
        anchor = ((mx0 + mx1) / 2, (my0 + my1) / 2)

    best_ring = None
    for tol in (0.32, 0.16, 0.0):
        simp = _simplify_closed(base_loop, tol)
        ring = _resample_closed(simp, n_out)
        for p in ring:
            p[0] = round(min(canvas_w, max(0.0, p[0])), 2)
            p[1] = round(min(canvas_h, max(0.0, p[1])), 2)
        ok = len({tuple(p) for p in ring}) == n_out and _is_simple(ring) and \
            all(point_in_poly(m[0], m[1], ring) for m in member_pts) and \
            all(point_in_poly(s[0], s[1], ring) for s in block_samples) and \
            all(not point_in_poly(h[0], h[1], ring) for h in hard_pts)
        if ok:
            best_ring = ring
            break
        best_ring = best_ring or ring

    poly = best_ring
    label_avoid = list(label_avoid_pts) if label_avoid_pts is not None \
        else member_pts + list(hard_pts) + list(soft_pts)
    label = _label_at(poly, anchor, avoid_centers=label_avoid)
    if not point_in_poly(label[0], label[1], poly):
        inside_m = [m for m in member_pts if point_in_poly(m[0], m[1], poly)]
        if inside_m:
            label = [round(inside_m[0][0], 2), round(inside_m[0][1], 2)]
    return {"polygon": poly, "label_at": label}

