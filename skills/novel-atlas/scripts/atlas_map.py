#!/usr/bin/env python3
# 由 scripts/sync_skills.py 从 scripts/atlas_map.py 生成，请勿手改。
r"""atlas_map.py — Novel Atlas 地图渲染 skill 的统一入口。

只做三件事：审计 map_layout/atlas、输出 M0–M4 证据等级、调用项目 build.py 出单文件页。
不生成像素地图，不猜证据坐标，不替代项目自带的 validate.py。示意 2D 的节点坐标可以按包含关系随机/自动摆放，但必须避让建筑与标签。

用法：
    python "<SKILL_DIR>/scripts/atlas_map.py" --project-root "<SKILL_DIR>" info
    python "<SKILL_DIR>/scripts/atlas_map.py" --project-root "<SKILL_DIR>" audit --book "output/我的书"
    python "<SKILL_DIR>/scripts/atlas_map.py" --project-root "<SKILL_DIR>" levels --book "output/我的书"
    python "<SKILL_DIR>/scripts/atlas_map.py" --project-root "<SKILL_DIR>" build --book "output/我的书"
"""

from __future__ import annotations

import argparse
import json
import math
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _bootstrap  # noqa: E402,F401  (扁平分发：把 novel_atlas.* 映射到同目录 na_*.py)
from novel_atlas.book import add_book, book_of, read_json  # noqa: E402
from novel_atlas.diagnostics import Report  # noqa: E402
from novel_atlas.store import ALL_DOMAINS, AtlasStore  # noqa: E402

MARKER_TYPES = {"city", "sect", "secret", "danger", "place", "none"}
ROUTE_KINDS = {"portal", "travel_path", "road", "river"}
REGION_SHAPES = {"land", "sea", "void"}
# 主图双尺度（template/50-map-model.js 的 atlasStampPlan / atlasRegionRadiusOf 用同一套默认值）
STAMP_POLICIES = {"all", "landmarks", "containers", "none"}
REGION_SIZINGS = {"stamp-count", "extent", "content", "authored"}
DETAIL_MODES = {"pixel-field", "list"}
REGION_RADIUS_DEFAULTS = {"base": 3.2, "step": 1.6, "min": 3.2, "max": 14}
DETAIL_GRID_RANGE = (48, 240)
# 派生区域的半径超过画布宽度的这个比例时，相邻区域基本会被互相截断
REGION_RADIUS_WARN = 25


def find_project_root(explicit: str | None) -> Path:
    candidates = []
    if explicit:
        candidates.append(Path(explicit))
    env = os.environ.get("NOVEL_ATLAS_ROOT")
    if env:
        candidates.append(Path(env))
    candidates.append(Path.cwd())
    for cand in candidates:
        cand = cand.expanduser().resolve()
        for p in [cand, *cand.parents]:
            # 唯一结构：atlas-kit 下平铺的 resource_*.webp。
            if ((p / "atlas-kit" / "manifest.json").is_file()
                    and any((p / "atlas-kit").glob("resource_*.webp"))
                    and (p / "scripts" / "build.py").is_file()):
                return p
    raise SystemExit(
        "找不到 Novel Atlas 项目根：需要同时包含 atlas-kit/manifest.json、"
        "atlas-kit/resource_*.webp 与 scripts/build.py。\n"
        "也可设置 NOVEL_ATLAS_ROOT=<项目根>。"
    )


def atlas_asset_ids(root: Path) -> tuple[set[str], set[str]]:
    kit = read_json(root / "atlas-kit" / "manifest.json")
    web = [a for a in (kit.get("assets", []) + kit.get("support_assets", []))
           if a.get("web")]
    png_ids = {a["id"] for a in web}
    support_ids = {a["id"] for a in web if a.get("type") == "support" or a.get("role")}
    return png_ids, support_ids


def is_num(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def in_pct(v) -> bool:
    return is_num(v) and 0 <= v <= 100


def _is_int(v) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


def _place_levels(data: dict) -> dict:
    """地点的地理层级：优先数据里的 level，旧数据按 parent 深度退化（与 viewer 的 placeLevel 同口径）。"""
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


def _place_facts(data: dict) -> dict:
    """每个地点的层级事实：level / l3Depth / 所在的 L2（没有 L2 时退到 L1）/ 直接子地点数。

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
    """主图双尺度：stamp 策略 / 区域面积口径 / 局部图的取值校验与提示。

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
    sizing = atlas.get("regionSizing")
    if sizing is None:
        # all 是完整回退：没写区域口径时沿用旧的按素材内容撑开
        sizing = "content" if policy == "all" else "stamp-count"
    elif sizing not in REGION_SIZINGS:
        report.err("map", f"atlas.regionSizing 必须是 stamp-count/extent/content/authored：{sizing}")
        sizing = "stamp-count"

    radius = atlas.get("regionRadius", {})
    if not isinstance(radius, dict):
        report.err("map", "atlas.regionRadius 必须是对象")
        radius = {}
    rr, radius_ok = dict(REGION_RADIUS_DEFAULTS), True
    for key, default in REGION_RADIUS_DEFAULTS.items():
        if key not in radius:
            continue
        if not is_num(radius[key]):
            report.err("map", f"atlas.regionRadius.{key} 必须是数字")
            radius_ok = False
        else:
            rr[key] = radius[key]
    if radius_ok:
        if not rr["min"] <= rr["base"] <= rr["max"]:
            report.err("map", "atlas.regionRadius 需满足 min <= base <= max")
            radius_ok = False
        if not rr["step"] > 0:
            report.err("map", "atlas.regionRadius.step 必须 > 0")
            radius_ok = False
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
    stats["regionSizing"] = sizing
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
                            "（顶替 L3 根数量参与区域半径），当前值已被忽略")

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

    # 区域半径只跟可见 L3 根数量走：被 max 截断、或大到会互相挤压时提示
    if sizing in ("stamp-count", "extent") and radius_ok:
        counts: dict = {}
        for pid in node_places:
            f = facts.get(pid)
            if f and f["level"] == 3 and f["l3_depth"] == 0 and f["owner"]:
                counts[f["owner"]] = counts.get(f["owner"], 0) + 1
        for owner, n in counts.items():
            count, ext = n, None
            attrs = attrs_of(owner)
            if sizing == "extent" and is_num(attrs.get("extent")) and attrs["extent"] > 0:
                count = ext = attrs["extent"]
            raw = rr["base"] + rr["step"] * math.sqrt(count)
            r = min(max(raw, rr["min"]), rr["max"])
            why = f"按 extent={ext}" if ext else f"有 {n} 个 L3 根地标"
            if raw > rr["max"] * 1.1:
                report.warn("map", f"区域「{name_of(owner)}」{why}，区域半径 {raw:.1f} 被 "
                                f"regionRadius.max={rr['max']} 截断：再多地标区域也不再变大")
            elif r > REGION_RADIUS_WARN:
                report.warn("map", f"区域「{name_of(owner)}」{why}，区域半径 {r:.1f} 超过画布宽度的 "
                                f"{REGION_RADIUS_WARN}%：相邻区域会被互相截断，建议调小 regionRadius.base/step")
    return {"stampPolicy": policy, "maxPerRegion": max_per, "regionSizing": sizing,
            "regionRadius": rr, "regionPadding": padding if is_num(padding) else 0.8}


def audit_data(data: dict, root: Path) -> dict:
    report = Report()
    stats: dict = {}

    ml = data.get("map_layout")
    if ml is None:
        report.warn("map", "没有 map_layout：跳过地图规则（地图是可选字段），页面会回退拓扑视图")
        return report.as_result(stats=stats)
    if not isinstance(ml, dict):
        report.err("map", "map_layout 必须是对象")
        return report.as_result(stats=stats)

    if ml.get("mode") != "schematic":
        report.err("map", "map_layout.mode 必须是 schematic")
    if ml.get("canvas") != [100, 100]:
        report.err("map", "map_layout.canvas 必须是 [100,100]")
    note = ml.get("note") or ""
    if not isinstance(note, str) or len(note) > 120 or ("示意" not in note and "非经纬度" not in note):
        report.err("map", "map_layout.note 必须 ≤120 字并含「示意/非经纬度」")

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
        if not isinstance(poly, list) or len(poly) < 3 or not all(
            isinstance(p, list) and len(p) == 2 and in_pct(p[0]) and in_pct(p[1]) for p in poly
        ):
            report.err("map", f"{where}.polygon 至少 3 个 0–100 的 [x,y] 点")
        la = r.get("label_at")
        if la is not None and not (isinstance(la, list) and len(la) == 2 and in_pct(la[0]) and in_pct(la[1])):
            report.err("map", f"{where}.label_at 必须是 0–100 的 [x,y]")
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
                    report.warn("map",
                        f"{where}.name「{r['name']}」与 layer 地点「{pname}」不一致；"
                        "区域名应与层根同名，不额外加大陆/海域/秘境等后缀")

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
        if not in_pct(n.get("x")) or not in_pct(n.get("y")):
            report.err("map", f"{where}.x / y 必须是 0–100")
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

    # 势力面：org 必须是实体，places/layer 必须存在；没有 polygon 时要用 places 算凸包。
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
            if poly is not None and (not isinstance(poly, list) or len(poly) < 3 or not all(
                    isinstance(p, list) and len(p) == 2 and in_pct(p[0]) and in_pct(p[1])
                    for p in poly)):
                report.err("map", f"{where}.polygon 至少 3 个 0–100 的 [x,y] 点")
            la = pr.get("label_at")
            if la is not None and not (isinstance(la, list) and len(la) == 2
                                       and in_pct(la[0]) and in_pct(la[1])):
                report.err("map", f"{where}.label_at 必须是 0–100 的 [x,y]")
            op = pr.get("opacity")
            if op is not None and (not is_num(op) or not 0 <= op <= 1):
                report.err("map", f"{where}.opacity 必须在 0–1")
            if not ids and not (isinstance(poly, list) and len(poly) >= 3):
                report.warn("map", f"{where} 既没有 places 也没有 polygon：势力面没有几何，画不出来")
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
                    if _point_in_poly(x, y, poly):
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
    for lid in sorted(region_layers | node_layers):
        p = place_by_id.get(lid)
        if not p:
            continue
        level = p.get("level")
        if isinstance(level, int) and level != 1 and not p.get("map_layer"):
            report.warn("map",
                f"层根「{p.get('name')}」({lid}) 是 L{level} 且未标 map_layer："
                "层计算会上溯到上级，方向/距离证据不会记在这一层")
        if lid not in region_layers and node_layer_count.get(lid, 0) == 1:
            report.warn("map",
                f"层「{p.get('name')}」({lid}) 只有 1 个节点且没有区域："
                "确认它真的是独立地图层，还是应并入上一层")

    # terrain 校验口径与 validate.py 的地图规则一致：audit 通过不应出现
    # build 却因 terrain.ridges/lakes 结构错误而拒绝出图。
    terrain = ml.get("terrain")
    if terrain is not None and not isinstance(terrain, dict):
        report.err("map", "map_layout.terrain 必须是对象")
    if isinstance(terrain, dict):
        # 与 validate.py 的 TERRAIN_KEYS 保持一致
        unknown_terrain = set(terrain) - {"ridges", "rivers", "lakes", "islets"}
        if unknown_terrain:
            report.err("map", f"terrain 含未知子键：{sorted(unknown_terrain)}")

        def check_points(pts, where, n):
            if not isinstance(pts, list) or len(pts) < n:
                report.err("map", f"{where} 至少需要 {n} 个点")
                return
            for pt in pts:
                if (not isinstance(pt, (list, tuple)) or len(pt) != 2
                        or not in_pct(pt[0]) or not in_pct(pt[1])):
                    report.err("map", f"{where} 的坐标必须是 [0–100, 0–100]")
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

        islets = terrain.get("islets")
        if islets is not None and not isinstance(islets, list):
            report.err("map", "terrain.islets 必须是 list")
            islets = []
        else:
            islets = islets or []
        for i, islet in enumerate(islets):
            if not isinstance(islet, dict) or not in_pct(islet.get("x")) or not in_pct(islet.get("y")):
                report.err("map", f"terrain.islets[{i}] 必须是 {{x,y,r}} 对象且坐标 0–100")
            elif not is_num(islet.get("r")) or islet["r"] <= 0:
                report.err("map", f"terrain.islets[{i}].r 必须是正数")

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
                    if not in_pct(s.get("x")) or not in_pct(s.get("y")):
                        report.err("map", f"{where} 无 attach 时 x/y 必须是 0–100")
                if "w" in s and (not is_num(s["w"]) or s["w"] <= 0 or s["w"] > 100):
                    report.err("map", f"{where}.w 必须是 (0,100] 的数字")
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


# ---------- seed：首次从 places 铺地图节点 ----------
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


def _point_in_poly(x: float, y: float, poly: list) -> bool:
    inside = False
    for i in range(len(poly)):
        xi, yi = poly[i][0], poly[i][1]
        xj, yj = poly[i - 1][0], poly[i - 1][1]
        if ((yi > y) != (yj > y)) and (x < (xj - xi) * (y - yi) / (yj - yi) + xi):
            inside = not inside
    return inside


def _hash01(text: str) -> float:
    return (sum(ord(c) * (i + 1) for i, c in enumerate(text)) % 10000) / 10000


def _clamp_pct(v: float) -> float:
    return max(1.0, min(99.0, v))


def seed_nodes(data: dict, levels=(2,), layer: str | None = None,
               min_dist: float = 4.5) -> tuple[list[dict], list[tuple[str, str]]]:
    """从 places 给已有地图层补缺失节点；只补不覆盖，返回 (新增, 跳过原因)。"""
    ml = data.get("map_layout") or {}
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
                x = _clamp_pct(ax + math.cos(ang) * ring)
                y = _clamp_pct(ay + math.sin(ang) * ring)
                if polys and not any(_point_in_poly(x, y, poly) for poly in polys):
                    continue
                if any(math.hypot(x - ox, y - oy) < min_dist for ox, oy in occupied):
                    continue
                placed = (round(x, 1), round(y, 1))
                break
            if placed:
                break
        if not placed:
            grid = []
            for x in range(2, 99, 3):
                for y in range(2, 99, 3):
                    if polys and not any(_point_in_poly(x, y, poly) for poly in polys):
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


def print_audit(report: dict, as_json: bool) -> None:
    if as_json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return
    for key, value in report["stats"].items():
        print(f"  {key:<13} {value}")
    for msg in report["warnings"]:
        print(f"  ! {msg}")
    for msg in report["errors"]:
        print(f"  x {msg}")
    print(f"  {'结果':<13} {'通过' if not report['errors'] else '失败'} · 警告 {len(report['warnings'])} / 错误 {len(report['errors'])}")


def run_python(root: Path, script: str, extra: list[str]) -> None:
    path = root / script
    if not path.is_file():
        raise SystemExit(f"找不到项目脚本：{path}")
    cmd = [sys.executable, str(path), *extra]
    print("  $ " + " ".join(cmd))
    subprocess.run(cmd, check=True, cwd=str(root))


def cmd_info(args) -> None:
    root = find_project_root(args.project_root)
    png_ids, support_ids = atlas_asset_ids(root)
    print(f"project      {root}")
    print(f"atlas-kit    {len(png_ids)} web assets（含 {len(support_ids)} 个 support/role）")
    print(f"viewer       {root / 'template' / 'viewer.js'}")
    print(f"build        {root / 'scripts' / 'build.py'}")


def cmd_audit(args) -> None:
    root = find_project_root(args.project_root)
    report = audit_data(AtlasStore(book_of(args.book), needs=ALL_DOMAINS).data, root)
    print_audit(report, args.json)
    if report["errors"]:
        raise SystemExit(1)


def cmd_levels(args) -> None:
    root = find_project_root(args.project_root)
    data = AtlasStore(book_of(args.book), needs=ALL_DOMAINS).data
    sys.path.insert(0, str(root / "scripts"))
    from novel_atlas.cutoff import filter_data
    from novel_atlas.map_levels import compute_map_levels

    if args.cutoff:
        data = filter_data(data, args.cutoff)
    print(json.dumps(compute_map_levels(data), ensure_ascii=False, indent=2))


def cmd_build(args) -> None:
    root = find_project_root(args.project_root)
    book = book_of(args.book)
    out_dir = Path(args.out) if args.out else book
    if not out_dir.is_absolute():
        out_dir = (Path.cwd() / out_dir).resolve()

    data = AtlasStore(book, needs=ALL_DOMAINS).data
    report = audit_data(data, root)
    print_audit(report, False)
    if report["errors"]:
        raise SystemExit("审计失败，未构建。")
    if data.get("map_layout") is None:
        print(f"  {'提示':<13} 没有 map_layout，构建的是拓扑回退页；要地图先补 map_layout")

    out_dir.mkdir(parents=True, exist_ok=True)
    name = args.name
    extra = ["--book", str(book), "--out", str(out_dir), "--name", name,
             "--delivery", args.delivery]
    run_python(root, "scripts/build.py", extra)
    output = out_dir / name
    if not output.is_file():
        raise SystemExit(f"构建结束但找不到产物：{output}")
    print(f"  output       {output}")
    print(f"  bytes        {output.stat().st_size:,}")


def cmd_seed(args) -> None:
    root = find_project_root(args.project_root)
    book = book_of(args.book)
    data = AtlasStore(book, needs=ALL_DOMAINS).data
    ml = data.get("map_layout")
    if not isinstance(ml, dict):
        raise SystemExit("没有 map_layout：先按 references/map.md 写地图骨架，再 seed")
    try:
        levels = tuple(int(x) for x in args.levels.split(",") if x.strip())
    except ValueError:
        raise SystemExit("--levels 写法应是 2 或 2,3")
    known = {r.get("layer") for r in ml.get("regions") or [] if r.get("layer")}
    known |= {n.get("layer") for n in ml.get("nodes") or [] if n.get("layer")}
    if args.layer and args.layer not in known:
        raise SystemExit(f"--layer 不是当前地图层：{args.layer}；现有层：{', '.join(sorted(known))}")
    added, skipped = seed_nodes(data, levels, args.layer or None)

    if args.json:
        print(json.dumps({
            "levels": list(levels), "layer": args.layer or None,
            "added": added,
            "skipped": [{"place": pid, "reason": why} for pid, why in skipped],
        }, ensure_ascii=False, indent=2))
    else:
        print(f"seed：新增 {len(added)} 个节点 · 跳过 {len(skipped)} 个"
              f"（levels={args.levels}{'，layer=' + args.layer if args.layer else ''}）")
        for n in added:
            print(f"  + {n['place']:<24} ({n['x']}, {n['y']}) layer={n['layer']}")
        for pid, why in skipped:
            print(f"  - {pid:<24} {why}")

    if args.apply and added:
        ml.setdefault("nodes", []).extend(added)
        from novel_atlas.store import write_atlas
        target = write_atlas(book, data)
        spatial = book / "spatial.json"
        if spatial.is_file():
            sdoc = read_json(spatial)
            sml = sdoc.get("map_layout")
            if isinstance(sml, dict):
                sml.setdefault("nodes", []).extend(added)
                spatial.write_text(json.dumps(sdoc, ensure_ascii=False, indent=2) + "\n",
                                   encoding="utf-8")
                print(f"  写入 {spatial}")
        print(f"  写入 {target}")
    elif args.apply:
        print("  没有需要补的节点")


def build_parser() -> argparse.ArgumentParser:
    """只建 parser，不解析参数；供 MCP / JSON Schema 反射使用。"""
    ap = argparse.ArgumentParser(description="Novel Atlas 地图渲染 skill")
    ap.add_argument("--project-root", default=None, help="Novel Atlas 项目根（含 atlas-kit / scripts）")
    sub = ap.add_subparsers(dest="command", required=True)

    p_info = sub.add_parser("info", help="检查项目根与底件状态")
    p_info.set_defaults(func=cmd_info)

    p_audit = sub.add_parser("audit", help="审计 map_layout / atlas")
    add_book(p_audit)
    p_audit.add_argument("--json", action="store_true", help="输出 JSON")
    p_audit.set_defaults(func=cmd_audit)

    p_seed = sub.add_parser("seed", help="从 places 给已有地图层补缺失节点（默认只预览）")
    add_book(p_seed)
    p_seed.add_argument("--levels", default="2", help="要补的 level，逗号分隔，默认 2")
    p_seed.add_argument("--layer", default="", help="只补指定地图层 id；默认所有当前层")
    p_seed.add_argument("--apply", action="store_true", help="写入 atlas/spatial.json 与源 spatial.json（存在时）")
    p_seed.add_argument("--json", action="store_true", help="输出 JSON")
    p_seed.set_defaults(func=cmd_seed)

    p_levels = sub.add_parser("levels", help="输出 M0–M4 地图证据等级")
    add_book(p_levels)
    p_levels.add_argument("--cutoff", type=int, default=None, help="按第 N 章截断后再分级")
    p_levels.set_defaults(func=cmd_levels)

    p_build = sub.add_parser("build", help="审计后构建单页页面")
    add_book(p_build)
    p_build.add_argument("--out", default="", help="输出目录（默认书目录）")
    p_build.add_argument("--name", default="index.html",
                         help="输出文件名，默认 index.html（单页档案固定这一个名字）")
    p_build.add_argument("--delivery", choices=["single", "assets", "link"], default="single",
                         help="交付形态：single 单文件（默认）/ assets 素材外链 / link 数据外链")
    p_build.set_defaults(func=cmd_build)
    return ap


def main() -> None:
    ap = build_parser()
    args = ap.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
