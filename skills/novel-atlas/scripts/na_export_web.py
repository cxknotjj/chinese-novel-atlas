# 由 scripts/sync_skills.py 从 scripts/novel_atlas/export/web.py 生成，请勿手改。
"""link 形态的页面构建：首屏计数与按域 JS 分片。"""

import json

from ..store import NON_WEB_SLICES, OPTIONAL_SLICES, SLICES


def _lazy_stats(data):
    """首屏用：只给计数与证据覆盖率，不加载整份档案。"""
    ents = data.get("entities") or []
    fores = data.get("foreshadows") or []
    places = data.get("places") or []
    rels = data.get("relations") or []
    import re as _re
    coord = lambda ev: (ev or {}).get("coordinate", "") if isinstance(ev, dict) else (ev or "")
    pos = lambda n: isinstance(n, int) and n > 0
    rows = [
        {"key": "实体", "total": len(ents), "coord": sum(1 for e in ents if pos(e.get("first_ch"))), "para": None},
        {"key": "关系", "total": len(rels),
         "coord": sum(1 for r in rels if pos(r.get("first_ch")) or any(_re.match(r"^ch\d+", coord(x)) for x in (r.get("evidence") or []))),
         "para": sum(1 for r in rels if any(_re.match(r"^ch\d+:p\d+$", coord(x)) for x in (r.get("evidence") or [])))},
        {"key": "地点", "total": len(places), "coord": sum(1 for p in places if pos(p.get("first_ch"))), "para": None},
        {"key": "伏笔", "total": len(fores),
         "coord": sum(1 for f in fores if pos(f.get("plant_ch")) or _re.match(r"^ch\d+", coord(f.get("plant_evidence")))),
         "para": sum(1 for f in fores if _re.match(r"^ch\d+:p\d+$", coord(f.get("plant_evidence"))))},
    ]
    total = sum(r["total"] for r in rows)
    covered = sum(r["coord"] for r in rows)
    para_total = sum(r["total"] for r in rows if r["para"] is not None)
    para = sum(r["para"] or 0 for r in rows)
    return {
        "characters": sum(1 for e in ents if e.get("type") == "character"),
        "entities": len(ents),
        "organizations": sum(1 for e in ents if e.get("type") == "org"),
        "concepts": len(data.get("concepts") or []),
        "places": sum(1 for p in places if not p.get("virtual") and not p.get("_structure_only")),
        "chapters": len(data.get("chapters") or []),
        "realms": len(data.get("realms") or []),
        "families": len(data.get("families") or []),
        "pending_realms": sum(1 for r in data.get("realms") or [] if not r.get("verified")),
        "foreshadows": len(fores),
        "paid": sum(1 for f in fores if f.get("payoff_ch")),
        "open": sum(1 for f in fores if not f.get("payoff_ch")),
        "evidence": {"rows": rows, "total": total, "coord": covered, "para": para,
                     "paraTotal": para_total,
                     # 向下取整：还有缺口时不显示 100%，与前端 evidenceCoverage 同口径
                     "pct": (covered * 100 // total) if total else 0},
    }


def _write_lazy_web(out_dir, data, payload_data):
    """link 形态：从同一份数据生成按域 JS 包装，首屏只留核心字段。"""
    web = out_dir / "atlas-web"
    web.mkdir(parents=True, exist_ok=True)
    counts = {}
    for name, keys in SLICES.items():
        if name in NON_WEB_SLICES:
            continue
        if name == "spatial":
            value = {k: data.get(k) for k in keys}
        else:
            value = data.get(keys[0])
        if name in OPTIONAL_SLICES and not value:
            # 无声明书不生成 collections.js，manifest 也不记这个域
            continue
        counts[name] = len(value) if isinstance(value, (list, dict)) else 0
        (web / f"{name}.js").write_text(
            "/* 由 scripts/build.py 生成，勿手改 */\n"
            "window.ATLAS_SLICES = window.ATLAS_SLICES || {};\n"
            f"window.ATLAS_SLICES.{name} = {json.dumps(value, ensure_ascii=False, separators=(',', ':'))};\n",
            encoding="utf-8", newline="\n")
    (web / "manifest.js").write_text(
        "/* 由 scripts/build.py 生成，勿手改 */\n"
        f"window.ATLAS_MANIFEST = {json.dumps({'slices': counts}, ensure_ascii=False)};\n",
        encoding="utf-8", newline="\n")

    core = {k: (dict(data.get(k)) if isinstance(data.get(k), dict) else data.get(k))
            for k in ("meta", "volumes", "realms", "families", "excluded",
                      "view_index", "knowledge")}
    core["meta"]["stats"] = _lazy_stats(data)
    for key in ("entities", "relations", "places", "concepts", "foreshadows"):
        core[key] = []
    core["spatial_relations"] = []
    core["map_layout"] = None
    if data.get("collections"):
        # 图鉴声明元数据进 core：首屏要据此显示卷目与首页入口，条目仍按域懒加载。
        core["collections"] = data["collections"]
    if payload_data.get("_assets"):
        core["_assets"] = payload_data["_assets"]
    for extra in ("anomalies", "_anomalyMeta", "_mapLevels"):
        if extra in payload_data:
            core[extra] = payload_data[extra]
    return core
