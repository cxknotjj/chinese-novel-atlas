# 由 scripts/sync_skills.py 从 scripts/novel_atlas/map/audit.py 生成，请勿手改。
"""地图审计：map_layout / atlas 的字段、双尺度与几何校验。

渲染侧的规则在 template/50-map-model.js 与 60-map-surface.js；这里只判断数据能不能
按那些规则画出来，以及显式配置有没有把主图塞满。返回 diagnostics.Report 的字典形态。
"""

from __future__ import annotations

from pathlib import Path

from ..diagnostics import Report
from .common import _is_int, is_num, point_in_poly
from .context import atlas_asset_ids, atlas_asset_types
from .contracts import (CANVAS_MAX, CANVAS_MIN, CANVAS_MODES, DETAIL_GRID_RANGE, DETAIL_MODES,
                        MAP_MODE, MARKER_TYPES, NOTE_MAX, REGION_OVERLAP_MIN_RATIO,
                        REGION_SHAPES, ROUTE_KINDS, STAMP_POLICIES,
                        STAMP_W_RECOMMENDED, STAMP_W_WARN, TERRAIN_KEYS,
                        canvas_size, canvas_valid)
from .derived import (apply_local_bulges_to_regions, canonical_region,
                      find_nodes_outside_regions, resolve_nodes)
from .overlap import _region_place, find_region_overlaps, is_descendant, region_contains
from .spatial import check_spatial_relations


def _place_levels(data: dict) -> dict:
    """地点的地理类型：优先数据里的 level，旧数据按 parent 深度退化（与 viewer 的 placeLevel 同口径）。"""
    by_id = {p.get("id"): p for p in data.get("places") or [] if p.get("id")}
    out: dict = {}

    def level_of(pid: str, seen: tuple = ()) -> int:
        if pid in out:
            return out[pid]
        p = by_id.get(pid)
        if not p:
            return 0
        lv = p.get("level")
        if _is_int(lv) and 1 <= lv <= 4:
            out[pid] = lv
            return lv
        parent = p.get("parent")
        depth = level_of(parent, seen + (pid,)) if parent and parent not in seen else 0
        out[pid] = min(4, depth + 1)
        return out[pid]

    for pid in by_id:
        level_of(pid)
    return out


def _region_forbidden_nodes(own: dict | None, nodes: list, by_id: dict) -> list:
    """区块归属地点的同父其他分支节点：地点链含父地点、不在归属地点子树内（排除父地点自身）。"""
    if not own:
        return []
    oid = own.get("id")
    parent = own.get("parent")
    parent_id = parent if parent in by_id else None
    out = []
    for n in nodes:
        chain = n.get("chain") or []
        if oid in chain:
            continue
        if parent_id is None:
            out.append(n)
        elif n.get("id") != parent_id and parent_id in chain:
            out.append(n)
    return out


def _place_facts(data: dict) -> dict:
    """每个地点的 level 事实：level / l3Depth / 所在的 L2（没有 L2 时退到 L1）/ 直接子地点数。

    viewer 的主图规则靠这几个量：L3 根 = level 3 且 l3Depth 0；maxPerRegion 按所在 L2 分组。
    """
    places = [p for p in data.get("places") or [] if p.get("id")]
    by_id = {p["id"]: p for p in places}
    levels = _place_levels(data)
    kids: dict = {}
    for p in places:
        if p.get("parent") in by_id:
            kids[p["parent"]] = kids.get(p["parent"], 0) + 1
    facts: dict = {}
    for pid, p in by_id.items():
        chain, cur, seen = [], p.get("parent"), {pid}
        while cur and cur not in seen:
            seen.add(cur)
            chain.append(cur)
            cur = by_id.get(cur, {}).get("parent")
        facts[pid] = {
            "level": levels.get(pid, 0),
            "l3_depth": sum(1 for a in chain if levels.get(a) == 3),
            "owner": (next((a for a in chain if levels.get(a) == 2), None)
                      or next((a for a in chain if levels.get(a) == 1), None)),
            "kids": kids.get(pid, 0),
        }
    return facts


def _audit_two_scale(data: dict, atlas: dict, nodes: list, report, stats: dict) -> dict:
    """主图双尺度：stamp 策略 / 区域半径 / 局部图的取值校验与提示。

    只看数据、不重算渲染：自动配图的名额由 viewer 运行时决定（还取决于名字能不能配出图），
    这里能确定的是显式配置有没有把主图重新塞满。返回归一后的配置。
    """
    policy = atlas.get("stampPolicy", "landmarks")
    if policy not in STAMP_POLICIES:
        report.err("map", f"atlas.stampPolicy 必须是 all/landmarks/containers/none：{policy}")
        policy = "landmarks"
    max_per = atlas.get("maxPerRegion", 2)
    if not _is_int(max_per) or max_per < 0:
        report.err("map", "atlas.maxPerRegion 必须是非负整数")
        max_per = 2

    padding = atlas.get("regionPadding", 0.8)
    if not is_num(padding) or padding < 0:
        report.err("map", "atlas.regionPadding 必须是 >= 0 的数字")

    detail = atlas.get("detailView", {})
    if not isinstance(detail, dict):
        report.err("map", "atlas.detailView 必须是对象")
        detail = {}
    for key in ("enabled", "stamps"):
        if key in detail and not isinstance(detail[key], bool):
            report.err("map", f"atlas.detailView.{key} 必须是布尔")
    if "mode" in detail and detail["mode"] not in DETAIL_MODES:
        report.err("map", f"atlas.detailView.mode 必须是 pixel-field/list：{detail['mode']}")
    lo, hi = DETAIL_GRID_RANGE
    grid = detail.get("grid", 120)
    if not _is_int(grid) or not lo <= grid <= hi:
        report.err("map", f"atlas.detailView.grid 必须是 {lo}–{hi} 的整数")
    depth = detail.get("maxDepth", 4)
    if not _is_int(depth) or not 1 <= depth <= 4:
        report.err("map", "atlas.detailView.maxDepth 必须是 1–4 的整数")
    if detail.get("stamps") is True:
        report.warn("map", "atlas.detailView.stamps=true 不会生效：局部图不加载任何 stamp 素材，只用几何符号")

    stats["stampPolicy"] = policy
    stats["maxPerRegion"] = max_per
    stats["detailView"] = detail.get("mode", "pixel-field") if detail.get("enabled", True) else "off"

    place_by_id = {p.get("id"): p for p in data.get("places") or [] if p.get("id")}
    facts = _place_facts(data)
    node_places = {n.get("place") for n in nodes if isinstance(n, dict) and n.get("place")}
    attach = [s.get("attach") for s in (atlas.get("stamps") or []) if isinstance(s, dict)]

    def attrs_of(pid):
        p = place_by_id.get(pid) or {}
        return p.get("attrs") if isinstance(p.get("attrs"), dict) else {}

    def name_of(pid):
        return str((place_by_id.get(pid) or {}).get("name") or pid or "（无）")

    # attrs 是自由字段，写错只提示、不阻断
    for pid in place_by_id:
        attrs, f = attrs_of(pid), facts.get(pid)
        forced = attrs.get("mainStamp") is True
        if "mainStamp" in attrs and not forced:
            report.warn("map", f"地点「{name_of(pid)}」({pid}) 的 attrs.mainStamp 只认 true，当前值不生效")
        elif forced and f and (f["level"] == 4 or (f["level"] == 3 and f["l3_depth"] >= 1)):
            report.warn("map", f"地点「{name_of(pid)}」({pid}) 标了 attrs.mainStamp，被强制提上主图；"
                            "这类例外多了主图又会变密")
        if "extent" in attrs and not (is_num(attrs["extent"]) and attrs["extent"] > 0):
            report.warn("map", f"地点「{name_of(pid)}」({pid}) 的 attrs.extent 应为正数"
                            "（用于局部图地盘权重），当前值已被忽略")

    # 显式 attach 永远优先：L4 / 嵌套 L3 的楼会照画，这里只提醒作者
    if policy != "all":
        for pid in attach:
            f = facts.get(pid)
            if not f:
                continue
            if f["level"] == 4 or (f["level"] == 3 and f["l3_depth"] >= 1):
                if attrs_of(pid).get("mainStamp") is True:
                    continue
                kind = "嵌套 L3" if f["level"] == 3 else "L4 院落细节"
                report.warn("map",
                    f"atlas.stamps 显式给「{name_of(pid)}」({pid}) 配了图：它属于「{kind}」，"
                    f"按当前 stampPolicy={policy} 本该只进局部图。显式配置优先，主图仍会画它；"
                    "想去掉就删掉这条 attach，确实要留在主图就标 places[].attrs.mainStamp: true")

    # 自动配图有名额上限、显式的不受限：同一 L2 的显式 L3 根 stamp 超出上限，就是主图变密的来源
    if policy in ("landmarks", "containers"):
        explicit_roots: dict = {}
        for pid in attach:
            f = facts.get(pid)
            if f and pid in node_places and f["level"] == 3 and f["l3_depth"] == 0:
                explicit_roots.setdefault(f["owner"] or "@root", []).append(pid)
        for owner, ids in explicit_roots.items():
            if len(ids) > max_per:
                report.warn("map",
                    f"区域「{name_of(owner)}」下有 {len(ids)} 张显式 L3 根 stamp，超过 maxPerRegion={max_per}"
                    f"（{'、'.join(name_of(i) for i in ids)}）：显式配置不受上限约束，这一块的主图仍会偏密")

    return {"stampPolicy": policy, "maxPerRegion": max_per,
            "regionPadding": padding if is_num(padding) else 0.8}


def audit_data(data: dict, root: Path) -> dict:
    report = Report()
    stats: dict = {}

    # 空间关系与地图共用一个入口：地图流程不必等 build 前的 validate 才发现坏数据。
    check_spatial_relations(data, report)

    ml = data.get("map_layout")
    if ml is None:
        report.warn("map", "没有 map_layout：跳过地图规则（地图是可选字段），页面会回退拓扑视图")
        return report.as_result(stats=stats)
    if not isinstance(ml, dict):
        report.err("map", "map_layout 必须是对象")
        return report.as_result(stats=stats)

    if ml.get("mode") != MAP_MODE:
        report.err("map", f"map_layout.mode 必须是 {MAP_MODE}")
    if not canvas_valid(ml.get("canvas")):
        report.err("map", f"map_layout.canvas 必须是 [W,H]（{CANVAS_MIN}–{CANVAS_MAX} 的两个数字）")
    W, H = canvas_size(ml)
    canvas_mode = ml.get("canvasMode", "bounded")
    if canvas_mode not in CANVAS_MODES:
        report.err("map", f"map_layout.canvasMode 必须是 {'/'.join(CANVAS_MODES)}")
        canvas_mode = "bounded"
    free_canvas = canvas_mode == "free"

    def in_x(v) -> bool:
        return is_num(v) and (free_canvas or 0 <= v <= W)

    def in_y(v) -> bool:
        return is_num(v) and (free_canvas or 0 <= v <= H)

    def in_pt(p) -> bool:
        return isinstance(p, (list, tuple)) and len(p) == 2 and in_x(p[0]) and in_y(p[1])

    def in_pct(v) -> bool:
        return is_num(v) and 0 <= v <= 100

    note = ml.get("note") or ""
    if not isinstance(note, str) or len(note) > NOTE_MAX or ("示意" not in note and "非经纬度" not in note):
        report.err("map", f"map_layout.note 必须 ≤{NOTE_MAX} 字并含「示意/非经纬度」")

    place_by_id = {p.get("id"): p for p in data.get("places", []) if p.get("id")}
    places = set(place_by_id)
    levels = _place_levels(data)
    regions = ml.get("regions") if isinstance(ml.get("regions"), list) else []
    nodes = ml.get("nodes") if isinstance(ml.get("nodes"), list) else []
    routes = ml.get("routes") if isinstance(ml.get("routes"), list) else []
    atlas = ml.get("atlas") if isinstance(ml.get("atlas"), dict) else {}
    if ml.get("atlas") is not None and not isinstance(ml.get("atlas"), dict):
        report.err("map", "map_layout.atlas 必须是对象")

    region_ids: set[str] = set()
    region_layers: set[str] = set()
    png_ids, support_ids = atlas_asset_ids(root)
    asset_types = atlas_asset_types(root)
    for i, r in enumerate(regions):
        where = f"regions[{i}]"
        if not isinstance(r, dict):
            report.err("map", f"{where} 不是对象")
            continue
        rid = r.get("id")
        if not isinstance(rid, str) or not rid.startswith("r_"):
            report.err("map", f"{where}.id 必须以 r_ 开头")
        elif rid in region_ids:
            report.err("map", f"{where}.id 重复：{rid}")
        else:
            region_ids.add(rid)
        if not r.get("name"):
            report.err("map", f"{where}.name 不能为空")
        if r.get("shape") not in REGION_SHAPES:
            report.err("map", f"{where}.shape 必须是 land/sea/void")
        if r.get("base") and r["base"] not in png_ids:
            report.err("map", f"{where}.base 不在可用底件：{r['base']}")
        if "baseOpacity" in r and (not is_num(r["baseOpacity"]) or not 0 <= r["baseOpacity"] <= 1):
            report.err("map", f"{where}.baseOpacity 必须在 0–1")
        poly = r.get("polygon")
        if poly is None:
            layer_id = r.get("layer")
            if layer_id in place_by_id and levels.get(layer_id) in (1, 2):
                report.warn("map", f"{where}（{rid}）未写 polygon：几何将由 map_organic.py --all 生成")
            else:
                report.err("map", f"{where}.polygon 至少 3 个 [x,y] 点（0–W / 0–H）")
        elif not isinstance(poly, list) or len(poly) < 3 or not all(
            in_pt(p) for p in poly
        ):
            report.err("map", f"{where}.polygon 至少 3 个 [x,y] 点（0–W / 0–H）")
        if "parts" in r:
            parts = r.get("parts")
            if not isinstance(parts, list) or not parts:
                report.err("map", f"{where}.parts 必须是非空数组")
            else:
                for pi, part in enumerate(parts):
                    ppoly = part.get("polygon") if isinstance(part, dict) else None
                    if not isinstance(ppoly, list) or len(ppoly) < 3 or not all(
                        in_pt(p)
                        for p in ppoly
                    ):
                        report.err("map", f"{where}.parts[{pi}].polygon 至少 3 个 [x,y] 点（0–W / 0–H）")
        if "islands" in r and not isinstance(r["islands"], bool):
            report.err("map", f"{where}.islands 必须是布尔")
        if "bays" in r and not isinstance(r["bays"], bool):
            report.err("map", f"{where}.bays 必须是布尔")
        la = r.get("label_at")
        if la is not None and not in_pt(la):
            report.err("map", f"{where}.label_at 必须是 [x,y]（0–W / 0–H）")
        layer = r.get("layer")
        if layer:
            if layer not in places:
                report.err("map", f"{where}.layer 指向不存在的 place：{layer}")
            else:
                region_layers.add(layer)
                lv = levels.get(layer)
                if lv is not None and lv not in (1, 2):
                    # 渲染侧对非 L1/L2 的区域直接丢弃（template/50-map-model.js），
                    # 必须在这里报出来：区域一定画不出来，属于数据建模错误。
                    report.err("map",
                        f"{where}（{rid}「{r.get('name')}」）.layer 指向 {layer}（L{lv}）："
                        "区域面只支持 L1/L2，这条区域不会渲染；"
                        "要画这个区域请指向它的 L1/L2 祖先，或改用 nodes/stamp")
                pname = place_by_id[layer].get("name")
                if r.get("name") and pname and r["name"] != pname:
                    # 允许区域名指向层内子地点（如南疆层里的青茅山子区域），不算错名
                    sub_match = any(
                        p.get("name") == r["name"] and is_descendant(p.get("id"), layer, place_by_id)
                        for p in place_by_id.values())
                    if not sub_match:
                        report.warn("map",
                            f"{where}.name「{r['name']}」与 layer 地点「{pname}」不一致；"
                            "区域名应与层根同名，不额外加大陆/海域/秘境等后缀")
    canonical_regions = [canonical_region(r) for r in regions]
    resolved_nodes, resolved_by_id, _, _ = resolve_nodes(data, levels, asset_types)
    effective_regions = apply_local_bulges_to_regions(canonical_regions, resolved_nodes, resolved_by_id)
    for hit in find_region_overlaps(effective_regions, levels,
                                    places=list(place_by_id.values()),
                                    min_ratio=REGION_OVERLAP_MIN_RATIO):
        a, b = hit["a"], hit["b"]
        def _label(r):
            return f"{r.get('name') or r.get('id')}（{r.get('id')}）"
        report.warn("map",
                    f"同 level 区块重叠：{_label(a)}与 {_label(b)}重叠约 "
                    f"{hit['ratio'] * 100:.1f}%（占较小块，L{hit['level']}）；"
                    "同 level 区块应互不覆盖，请调整区域多边形")
    for hit in find_nodes_outside_regions(data, effective_regions,
                                          levels, asset_types):
        n, r = hit["node"], hit["region"]
        report.warn("map",
                    f"节点不在所属区块边界内：{n.get('name') or n.get('id')}（{n.get('id')}，"
                    f"L{n.get('level')}）渲染位置 ({n.get('x', 0):.1f}, {n.get('y', 0):.1f}) "
                    f"不在区块「{r.get('name') or r.get('id')}」（{r.get('id')}）边界内；"
                    "请调整节点/区块轮廓，或减少同父素材拥挤")
    for r in effective_regions:
        own = _region_place(r, place_by_id, list(place_by_id.values()))
        for n in _region_forbidden_nodes(own, resolved_nodes, resolved_by_id):
            if not region_contains(r, n.get("x", 0), n.get("y", 0)):
                continue
            report.warn("map",
                        f"区块覆盖了同父其他分支地点：区块「{r.get('name') or r.get('id')}」"
                        f"（{r.get('id')}）覆盖了「{n.get('name') or n.get('id')}」"
                        f"（{n.get('id')}，L{n.get('level')}）渲染位置 "
                        f"({n.get('x', 0):.1f}, {n.get('y', 0):.1f})；"
                        "区块只应覆盖归属地点子树内的地点")

    node_places: set[str] = set()
    node_layers: set[str] = set()
    node_layer_count: dict[str, int] = {}
    for i, n in enumerate(nodes):
        where = f"nodes[{i}]"
        if not isinstance(n, dict):
            report.err("map", f"{where} 不是对象")
            continue
        place = n.get("place")
        if place not in places:
            report.err("map", f"{where}.place 不存在：{place}")
        if place in node_places:
            report.err("map", f"{where}.place 重复：{place}")
        node_places.add(place)
        if not in_x(n.get("x")) or not in_y(n.get("y")):
            report.err("map", f"{where}.x / y 必须是 0–W / 0–H")
        if n.get("rank", 2) not in (1, 2, 3):
            report.err("map", f"{where}.rank 必须是 1/2/3")
        if "label" in n and not isinstance(n["label"], bool):
            report.err("map", f"{where}.label 必须是布尔")
        if n.get("layer"):
            if n["layer"] not in places:
                report.err("map", f"{where}.layer 指向不存在的 place：{n['layer']}")
            else:
                node_layers.add(n["layer"])
                node_layer_count[n["layer"]] = node_layer_count.get(n["layer"], 0) + 1

    if not nodes:
        if places:
            report.warn("map", "places 有地点但 map_layout.nodes 为空：页面只会画底纸，先给主要地点写节点")
        else:
            report.warn("map", "places 与 map_layout.nodes 都为空：页面只会画底纸，先补地点和节点")

    # 地点覆盖检查：既不在 nodes、也不是任一区域 layer 的非 virtual 地点，
    # 汇总成一条 warning（有下辖的 L1 按约定由区块承载，不计入未覆盖）。
    child_parents = {p.get("parent") for p in data.get("places") or []
                     if isinstance(p, dict) and p.get("parent")}
    uncovered = []
    for p in data.get("places") or []:
        if not isinstance(p, dict) or not p.get("id") or p.get("virtual"):
            continue
        pid = p["id"]
        lv = levels.get(pid, 0)
        if lv == 1 and pid in child_parents:
            continue
        if pid in node_places or pid in region_layers:
            continue
        uncovered.append((lv, pid))
    if uncovered:
        lv_count = {k: sum(1 for lv, _ in uncovered if lv == k) for k in (1, 2, 3, 4)}
        uncovered.sort()
        examples = "、".join(pid for _, pid in uncovered[:8])
        if len(uncovered) > 8:
            examples += "…"
        report.warn(
            "map",
            f"地图未覆盖 {len(uncovered)} 个地点（L1 {lv_count[1]} / L2 {lv_count[2]} / "
            f"L3 {lv_count[3]} / L4 {lv_count[4]}）：示例 {examples}；"
            "在 nodes 补节点，或跑 atlas_map.py skeleton / seed")

    # 势力面：org 必须是实体，places/layer 必须存在，polygon 可缺省（有节点时由脚本生成）。
    political = ml.get("political_regions")
    if political is not None and not isinstance(political, list):
        report.err("map", "map_layout.political_regions 必须是数组")
    elif isinstance(political, list):
        entities = {e.get("id"): e for e in data.get("entities") or [] if e.get("id")}
        for i, pr in enumerate(political):
            where = f"political_regions[{i}]"
            if not isinstance(pr, dict):
                report.err("map", f"{where} 不是对象")
                continue
            org = pr.get("org")
            if org not in entities:
                report.err("map", f"{where}.org 指向不存在的实体：{org}")
            elif entities[org].get("type") != "org":
                report.err("map", f"{where}.org 不是 org 类型：{org}")
            ids = pr.get("places")
            if ids is not None and not isinstance(ids, list):
                report.err("map", f"{where}.places 必须是数组")
                ids = []
            for pid in ids or []:
                if pid not in places:
                    report.err("map", f"{where}.places 指向不存在的 place：{pid}")
            layers = pr.get("layers")
            if layers is not None and not isinstance(layers, list):
                report.err("map", f"{where}.layers 必须是数组")
                layers = []
            for lid in (layers or []) + ([pr["layer"]] if pr.get("layer") else []):
                if lid not in places:
                    report.err("map", f"{where}.layer 指向不存在的 place：{lid}")
            poly = pr.get("polygon")
            if poly is None:
                has_nodes = any(
                    pid in place_by_id and (
                        pid in node_places
                        or any(is_descendant(np, pid, place_by_id) for np in node_places))
                    for pid in (ids or []) if isinstance(pid, str))
                if has_nodes:
                    report.warn("map", f"{where} 未写 polygon：几何将由 map_organic.py --all 生成")
                else:
                    report.err("map", f"{where}.polygon 至少 3 个 [x,y] 点（0–W / 0–H）")
            elif not isinstance(poly, list) or len(poly) < 3 or not all(
                    in_pt(p) for p in poly):
                report.err("map", f"{where}.polygon 至少 3 个 [x,y] 点（0–W / 0–H）")
            la = pr.get("label_at")
            if la is not None and not in_pt(la):
                report.err("map", f"{where}.label_at 必须是 [x,y]（0–W / 0–H）")
            op = pr.get("opacity")
            if op is not None and (not is_num(op) or not 0 <= op <= 1):
                report.err("map", f"{where}.opacity 必须在 0–1")
        stats["political_regions"] = len(political)

        # 势力漏图检查：L1/L2 地点在 attrs 里点名了某个 org，却没有任何势力面覆盖它。
        # 这类线索最容易在手工写 political_regions 时被漏掉（例如只写了几家宗门，
        # 忘了同为势力的联盟）。只在已经启用势力面时检查，避免可选功能产生噪音。
        org_names = {}
        for eid, ent in entities.items():
            if ent.get("type") != "org":
                continue
            names = [ent.get("name")] + list(ent.get("aliases") or [])
            org_names[eid] = [n for n in names if isinstance(n, str) and n]
        claim_keys = ("所属", "归属", "阵营", "势力", "领地", "控制",
                      "占据", "占领", "治下")
        node_xy = {n.get("place"): (n.get("x"), n.get("y")) for n in nodes
                   if n.get("place") in places and is_num(n.get("x")) and is_num(n.get("y"))}
        covered_places: set[str] = set()
        for pr in political:
            if not isinstance(pr, dict):
                continue
            for pid in pr.get("places") or []:
                if isinstance(pid, str):
                    covered_places.add(pid)
            poly = pr.get("polygon")
            if (isinstance(poly, list) and len(poly) >= 3
                    and all(isinstance(pt, list) and len(pt) == 2
                            and is_num(pt[0]) and is_num(pt[1]) for pt in poly)):
                for pid, (x, y) in node_xy.items():
                    if point_in_poly(x, y, poly):
                        covered_places.add(pid)
        for p in data.get("places") or []:
            if p.get("level") not in (1, 2) or p.get("id") not in node_xy:
                continue
            attrs = p.get("attrs") if isinstance(p.get("attrs"), dict) else {}
            hits = set()
            for key, val in attrs.items():
                if not isinstance(val, str) or not any(k in key for k in claim_keys):
                    continue
                for names in org_names.values():
                    if any(nm in val for nm in names):
                        hits.add(names[0])
            if hits and p["id"] not in covered_places:
                report.warn("map",
                    f"地点「{p.get('name')}」({p['id']}) 的归属线索指向"
                    f"「{'/'.join(sorted(hits))}」，但没有 political_regions 覆盖它："
                    "地图不会显示这块势力")

    # 层根不是 L1 时必须显式标 map_layer，否则 map_levels 会把证据算到上级；
    # 只有一个节点、又没区域的层，多半是把邻国/单点误当成了独立层。
    # L2 区块的 layer 指向自身 L2 地点，不是地图层，不计入层根。
    layer_roots = {lid for lid in region_layers
                   if place_by_id.get(lid) and (place_by_id[lid].get("level") == 1
                                                or place_by_id[lid].get("map_layer"))}
    for lid in sorted(layer_roots | node_layers):
        p = place_by_id.get(lid)
        if not p:
            continue
        level = p.get("level")
        if isinstance(level, int) and level != 1 and not p.get("map_layer"):
            report.warn("map",
                f"层根「{p.get('name')}」({lid}) 是 L{level} 且未标 map_layer："
                "层计算会上溯到上级，方向/距离证据不会记在这一层")
        if lid not in layer_roots and node_layer_count.get(lid, 0) == 1:
            report.warn("map",
                f"层「{p.get('name')}」({lid}) 只有 1 个节点且没有区域："
                "确认它真的是独立地图层，还是应并入上一层")

    # terrain 校验口径与 validate.py 的地图规则一致：audit 通过不应出现
    # build 却因 terrain.ridges/lakes 结构错误而拒绝出图。
    terrain = ml.get("terrain")
    if terrain is not None and not isinstance(terrain, dict):
        report.err("map", "map_layout.terrain 必须是对象")
    if isinstance(terrain, dict):
        # 与 validate.py 的 TERRAIN_KEYS 共用同一份声明
        unknown_terrain = set(terrain) - set(TERRAIN_KEYS)
        if unknown_terrain:
            report.err("map", f"terrain 含未知子键：{sorted(unknown_terrain)}")

        def check_points(pts, where, n):
            if not isinstance(pts, list) or len(pts) < n:
                report.err("map", f"{where} 至少需要 {n} 个点")
                return
            for pt in pts:
                if not in_pt(pt):
                    report.err("map", f"{where} 的坐标必须是 [0–W, 0–H]")
                    break

        for coll, poly_key, poly_n in (("ridges", "points", 2), ("rivers", "points", 2),
                                       ("lakes", "polygon", 3)):
            items = terrain.get(coll)
            if items is None:
                continue
            if not isinstance(items, list):
                report.err("map", f"terrain.{coll} 必须是 list")
                continue
            for i, item in enumerate(items):
                where = f"terrain.{coll}[{i}]"
                if not isinstance(item, dict):
                    report.err("map", f"{where} 条目必须是对象")
                    continue
                if item.get(poly_key) is None:
                    report.warn("map",
                                f"{where} 未写 {poly_key}：几何将由 map_organic.py --all 生成")
                else:
                    check_points(item.get(poly_key), f"{where} {poly_key}", poly_n)
                w = item.get("width")
                if w is not None and not (is_num(w) and 0 < w <= 6):
                    report.err("map", f"{where} width 越界：{w}")
                ref = item.get("region")
                if ref is not None and ref not in region_ids:
                    report.err("map", f"{where} region 不存在：{ref}")
                name = item.get("name")
                if name is not None and (not isinstance(name, str) or len(name) > 20):
                    report.err("map", f"{where} name 超过 20 字或类型错误：{name}")


    for i, rt in enumerate(routes):
        where = f"routes[{i}]"
        if not isinstance(rt, dict):
            report.err("map", f"{where} 不是对象")
            continue
        if rt.get("s") not in places or rt.get("t") not in places:
            report.err("map", f"{where}.s/t 必须是已有 places id")
        if rt.get("kind") not in ROUTE_KINDS:
            report.err("map", f"{where}.kind 必须是 portal/travel_path/road/river")

    if atlas:
        title = atlas.get("title")
        if title is not None:
            if not isinstance(title, dict):
                report.err("map", "atlas.title 必须是对象")
            else:
                if not title.get("text"):
                    report.err("map", "atlas.title.text 不能为空")
                if title.get("direction", "vertical") not in ("vertical", "horizontal"):
                    report.err("map", "atlas.title.direction 必须是 vertical/horizontal")
        seal = atlas.get("seal")
        if seal is not None:
            if not isinstance(seal, dict):
                report.err("map", "atlas.seal 必须是对象")
            else:
                ch = seal.get("ch")
                if not isinstance(ch, str) or len(ch) != 1 or ch.isspace():
                    report.err("map", "atlas.seal.ch 必须是单个非空白字符")
        compass = atlas.get("compass")
        if compass not in (None, False) and not isinstance(compass, dict):
            report.err("map", "atlas.compass 必须是对象或 false")
        if isinstance(compass, dict) and not (in_pct(compass.get("x")) and in_pct(compass.get("y"))):
            report.err("map", "atlas.compass.x/y 必须是 0–100")

        markers = atlas.get("markers", {})
        if markers is not None and not isinstance(markers, dict):
            report.err("map", "atlas.markers 必须是对象")
        elif isinstance(markers, dict):
            for place, kind in markers.items():
                if place not in places:
                    report.err("map", f"atlas.markers 指向不存在的 place：{place}")
                if kind not in MARKER_TYPES:
                    report.err("map", f"atlas.markers[{place}] 非法类型：{kind}")

        title_by_layer = atlas.get("titleByLayer", {})
        if title_by_layer is not None and not isinstance(title_by_layer, dict):
            report.err("map", "atlas.titleByLayer 必须是对象")
        elif isinstance(title_by_layer, dict):
            known_layers = region_layers | node_layers
            for layer, spec in title_by_layer.items():
                if layer not in known_layers:
                    report.warn("map", f"atlas.titleByLayer 的层不在当前节点/区域里：{layer}")
                if not isinstance(spec, dict):
                    report.err("map", f"atlas.titleByLayer[{layer}] 必须是对象")

        stamps = atlas.get("stamps", [])
        if stamps is not None and not isinstance(stamps, list):
            report.err("map", "atlas.stamps 必须是数组")
        elif isinstance(stamps, list):
            used_assets = set()
            for i, s in enumerate(stamps):
                where = f"atlas.stamps[{i}]"
                if not isinstance(s, dict):
                    report.err("map", f"{where} 不是对象")
                    continue
                asset = s.get("asset")
                if asset not in png_ids:
                    report.err("map", f"{where}.asset 不在 manifest 的 web 资产：{asset}")
                else:
                    used_assets.add(asset)
                attach = s.get("attach")
                if attach:
                    if attach not in places:
                        report.err("map", f"{where}.attach 指向不存在的 place：{attach}")
                    if attach not in node_places:
                        report.err("map", f"{where}.attach 指向的 place 没有节点，无法定位：{attach}")
                else:
                    if s.get("x") is None and s.get("y") is None and s.get("layer"):
                        report.warn("map",
                                    f"{where} 只有 layer、未写 x/y：坐标将由 map_organic.py --all 生成")
                    elif not in_x(s.get("x")) or not in_y(s.get("y")):
                        report.err("map", f"{where} 无 attach 时 x/y 必须是 0–W / 0–H")
                if "w" in s and (not is_num(s["w"]) or s["w"] <= 0 or s["w"] > 100):
                    report.err("map", f"{where}.w 必须是 (0,100] 的数字（世界 x 单位）")
                w = s.get("w")
                if (asset in asset_types and asset_types[asset] in ("architecture", "stamp")
                        and is_num(w) and 0 < w <= 100 and w > STAMP_W_WARN):
                    detail = (f"attach 后实际占画布宽 {w * 1.4 / W * 100:.1f}%" if attach
                              else f"占画布宽 {w / W * 100:.1f}%")
                    report.warn("map",
                        f"{where}.w={w} 偏大（{detail}）：建筑/景物建议 "
                        f"{STAMP_W_RECOMMENDED[0]}–{STAMP_W_RECOMMENDED[1]}，"
                        f"超过 {STAMP_W_WARN} 容易压住周边地点")
                if "opacity" in s and (not is_num(s["opacity"]) or not 0 <= s["opacity"] <= 1):
                    report.err("map", f"{where}.opacity 必须在 0–1")
                layer = s.get("layer")
                if layer and layer not in (region_layers | node_layers):
                    report.warn("map", f"{where}.layer 不在当前层集合：{layer}")
            stats["assets_used"] = len(used_assets)

        for key in ("seaTexture", "terrainStamps"):
            if key in atlas and not isinstance(atlas[key], bool):
                report.err("map", f"atlas.{key} 必须是布尔")
        palette = atlas.get("palette")
        if palette is not None and not isinstance(palette, dict):
            report.err("map", "atlas.palette 必须是对象")

    # 主图双尺度：取值校验与提示对默认配置同样生效，所以放在 `if atlas` 之外
    _audit_two_scale(data, atlas, nodes, report, stats)

    stats.update({
        "regions": len(regions),
        "land": sum(1 for r in regions if isinstance(r, dict) and r.get("shape") == "land"),
        "sea": sum(1 for r in regions if isinstance(r, dict) and r.get("shape") == "sea"),
        "void": sum(1 for r in regions if isinstance(r, dict) and r.get("shape") == "void"),
        "nodes": len(nodes),
        "routes": len(routes),
        "stamps": len(atlas.get("stamps", []) or []),
        "has_atlas": bool(atlas),
    })
    return report.as_result(stats=stats)
