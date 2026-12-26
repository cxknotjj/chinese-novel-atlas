# 由 scripts/sync_skills.py 从 scripts/novel_atlas/map/skeleton.py 生成，请勿手改。
"""从 places 生成 map_layout 骨架（节点清单 / 画布 / 默认视觉字段），或把已有节点清单对齐 places。"""
import copy
import math

from .contracts import CANVAS_MAX, CANVAS_MIN, canvas_valid
from .seed import seed_nodes

NOTE = "示意坐标、非经纬度、叙事导航用；归一化画布，原点左上，不代表原文精确方位"
DISCLAIMER = "示意舆图 · 方位与比例非精确"
COMPASS = {"x": 17, "y": 81, "size": 7.2, "opacity": 0.72}


def _level(p, by):
    lv = p.get("level")
    if isinstance(lv, int) and not isinstance(lv, bool) and 1 <= lv <= 4:
        return lv
    depth, cur, seen = 1, p, set()
    while cur and cur.get("parent") in by and cur.get("id") not in seen:
        seen.add(cur.get("id")); cur = by[cur["parent"]]; depth += 1
    return min(4, depth)


def _layer_of(p, by, levels):
    cur, seen = p, set()
    while cur and cur.get("id") not in seen:
        seen.add(cur.get("id"))
        if levels.get(cur.get("id")) == 1:
            return cur["id"]
        cur = by.get(cur.get("parent"))
    return p["id"]


def _estimate_canvas(n):
    w = 100 * max(1.0, math.sqrt(n / 80.0))
    return [max(CANVAS_MIN, min(CANVAS_MAX, int(round(w / 10.0)) * 10)), 100]


def _default_atlas(places, title):
    title = str(title or "地图").strip() or "地图"
    atlas = {"title": {"text": title, "direction": "vertical"}, "seal": {"ch": title[0]},
             "compass": dict(COMPASS),
             "disclaimer": {"text": DISCLAIMER, "x": 1.7, "y": 95.5}}
    by = {p["id"]: p for p in places if p.get("id")}
    tbl = {}
    for p in places:
        if p.get("id") and (_level(p, by) == 1 or p.get("map_layer")):
            name = str(p.get("name") or p["id"])
            tbl[p["id"]] = {"text": f"{name}舆图", "sealCh": name[-1]}
    if tbl:
        atlas["titleByLayer"] = tbl
    return atlas


def enumerate_nodes(places, canvas):
    valid = [p for p in places if isinstance(p, dict) and p.get("id")]
    by = {p["id"]: p for p in valid}
    levels = {p["id"]: _level(p, by) for p in valid}
    kids = {p.get("parent") for p in valid if p.get("parent") in by}
    x, y = round(canvas[0] / 2, 1), round(canvas[1] / 2, 1)
    return [{"place": p["id"], "x": x, "y": y, "layer": _layer_of(p, by, levels),
             "rank": 3 if levels[p["id"]] == 4 else 2, "label": True}
            for p in valid if not p.get("virtual")
            and not (levels[p["id"]] == 1 and p["id"] in kids)]


def build_skeleton(places, meta, existing=None, canvas=None, fresh=False):
    """新建或增量对齐 map_layout。

    没有 existing 或 fresh=True 时全量新建；否则只把 nodes 对齐 places 的枚举结果：
    已有节点条目（坐标、rank、layer 等）原样保留，缺的补位，地点已消失或不该有节点的
    删掉。regions 与其余字段一律不动——要重排坐标跑 regen，它本来就不读旧坐标。
    """
    places = [p for p in places or [] if isinstance(p, dict) and p.get("id")]
    meta = meta if isinstance(meta, dict) else {}
    existing = existing if isinstance(existing, dict) else None
    if canvas is not None:
        if not canvas_valid(canvas):
            raise ValueError(f"canvas 必须是 [{CANVAS_MIN}–{CANVAS_MAX}] 的两个数字：{canvas}")
        canvas = [canvas[0], canvas[1]]
    elif existing and not fresh and canvas_valid(existing.get("canvas")):
        canvas = [existing["canvas"][0], existing["canvas"][1]]
    by = {p["id"]: p for p in places}
    levels = {p["id"]: _level(p, by) for p in places}
    kids = {p.get("parent") for p in places if p.get("parent") in by}
    if canvas is None:
        n = sum(1 for p in places if not p.get("virtual")
                and not (levels[p["id"]] == 1 and p["id"] in kids))
        canvas = _estimate_canvas(n)
    nodes = enumerate_nodes(places, canvas)
    defaults = _default_atlas(places, meta.get("title") or "地图")
    if existing is None or fresh:
        return {"mode": "schematic", "canvas": canvas, "canvasMode": "bounded",
                "note": NOTE, "regions": [], "nodes": nodes, "routes": [],
                "terrain": {}, "atlas": defaults}
    out = copy.deepcopy(existing)
    out["canvas"] = canvas
    wanted = {n["place"] for n in nodes}
    kept = [n for n in out.get("nodes") or [] if isinstance(n, dict) and n.get("place") in wanted]
    added, _skipped = seed_nodes(out, places, nodes)
    out["nodes"] = kept + added
    atlas = copy.deepcopy(out.get("atlas")) if isinstance(out.get("atlas"), dict) else {}
    for k, v in defaults.items():
        atlas.setdefault(k, v)
    out["atlas"] = atlas
    return out
