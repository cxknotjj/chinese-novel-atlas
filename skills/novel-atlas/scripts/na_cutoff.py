# 由 scripts/sync_skills.py 从 scripts/novel_atlas/cutoff.py 生成，请勿手改。
"""按读者阅读进度截断世界档案。

这是读者向产品的核心：同一份 data.json 可以投影成任意章节的“当时世界”。
规则刻意保守：没有 `first_ch` 的内容不进入读者档案；未来章节的 payoff /
power / knowledge / map 层全部裁掉，避免 UI 层漏剧透。
"""

from __future__ import annotations

import copy
import re
from typing import Any

from .merge.realms import view_index
from .mentions import coord_chapter


def _int(v: Any, default: int | None = None) -> int | None:
    if isinstance(v, bool):
        return default
    if isinstance(v, int):
        return v
    if isinstance(v, float) and v.is_integer():
        return int(v)
    return default


def _first(obj: dict) -> int:
    return _int(obj.get("first_ch"), 0) or 0


def _visible_ch(obj: dict, cutoff: int) -> bool:
    ch = _first(obj)
    return ch <= cutoff and ch > 0


def _text_at(obj: dict, field: str, cutoff: int):
    """按章取安全文本；返回 (值, 状态)，状态为 safe / unbounded。

    按章表 `attrs_by_ch`（章号 → 该章可知文本）取 ≤cutoff 的最后一个快照。
    老数据只有全书视角的 `desc` / `attrs`，标 unbounded 让 UI 能提示读者。
    简介不走这里：有生平检查点的实体/地点/概念，简介按进度取生平概要或完整版
    （见 `filter_data`）。
    """
    by_ch = obj.get(f"{field}_by_ch")
    if isinstance(by_ch, dict):
        entries = []
        for key, value in by_ch.items():
            ch = _int(key)
            if ch is None:
                try:
                    ch = int(str(key).strip())
                except (TypeError, ValueError):
                    continue
            if ch > 0:
                entries.append((ch, value))
        candidates = [(ch, value) for ch, value in entries if ch <= cutoff]
        if candidates:
            return max(candidates, key=lambda x: x[0])[1], "safe"
    if field in obj:
        return obj[field], "unbounded"
    return None, "safe"


def _ch_key(k: Any) -> int:
    """按章表的键对应的章号。

    JSON 里键一定是字符串（`"18"`），不能只用 `_int`；解不出来的键按 0 处理
    （无法判断，保留），与 `_text_at` 挑选时的口径一致。
    """
    n = _int(k)
    if n is None:
        try:
            n = int(str(k).strip())
        except (TypeError, ValueError):
            n = 0
    return n


def _brief_summaries(briefs: Any, cutoff: int) -> tuple[set, dict, dict, dict]:
    """生平检查点与 profile 记录 → (有生平的 id, ≤cutoff 的最后概要, 最后检查点章, profile 文本)。

    profile 记录是 `{"entity": eid, "desc": "..."}`（无章号），与检查点同在 entity_briefs。
    `last_ch` 只计非首现单章窗口的生平检查点，避免只有首现检查点时就放行完整版。
    """
    ids, last, last_ch, profiles = set(), {}, {}, {}
    for cp in briefs or []:
        if not isinstance(cp, dict):
            continue
        eid, ch = cp.get("entity"), _int(cp.get("ch"))
        if not isinstance(eid, str):
            continue
        if ch is None:
            if isinstance(cp.get("desc"), str):
                profiles[eid] = cp["desc"]
            continue
        ids.add(eid)
        win = cp.get("window")
        first_only = isinstance(win, list) and len(win) == 2 and win[0] == win[1]
        if not first_only and (eid not in last_ch or ch > last_ch[eid]):
            last_ch[eid] = ch
        if ch <= cutoff and (eid not in last or ch > last[eid][0]):
            last[eid] = (ch, str(cp.get("summary") or ""))
    return ids, last, last_ch, profiles


def _apply_brief_desc(obj: dict, brief_ids: set, brief_last: dict,
                      last_ch: dict, profiles: dict, cutoff: int) -> None:
    """有生平检查点的条目：≤最后检查点取生平概要，越过最后检查点且有 profile 取完整版。"""
    oid = obj.get("id")
    if oid not in brief_ids or obj.get("_structure_only"):
        return
    unlocked = oid in last_ch and last_ch[oid] <= cutoff and oid in profiles
    obj["desc"] = profiles[oid] if unlocked else brief_last.get(oid, (0, ""))[1]
    flags = dict(obj.get("_text_safety") or {})
    flags["desc"] = "safe"
    obj["_text_safety"] = flags


def _apply_text_policy(obj: dict, cutoff: int, redact_text: bool | str) -> dict:
    """处理简介/属性/后期设定；返回新对象，不改动入参。"""
    if not redact_text:
        return obj
    out = copy.deepcopy(obj)
    out.pop("desc_safe", None)
    out.pop("attrs_safe", None)
    out.pop("desc_by_ch", None)
    if obj.get("_structure_only"):
        # 祖先闭包节点只用来撑住地理树，不能带未来章节的文字。
        out["desc"] = ""
        out["attrs"] = {}
        for field in ("desc", "attrs", "lore"):
            out.pop(f"{field}_safe", None)
            out.pop(f"{field}_by_ch", None)
        out.pop("lore", None)
        out["_text_safety"] = {"desc": "hidden", "attrs": "hidden"}
        return out
    flags = {}
    for field in ("desc", "attrs"):
        value, state = _text_at(obj, field, cutoff)
        if state == "unbounded" and redact_text == "strict":
            out[field] = "" if field == "desc" else {}
            state = "hidden"
        elif value is not None:
            out[field] = value
        flags[field] = state
    # 按章表只留已读章：页面会按进度自己挑，但冻结副本的文件里不该带着未来章的文本
    attrs_by_ch = obj.get("attrs_by_ch")
    if isinstance(attrs_by_ch, dict):
        out["attrs_by_ch"] = {k: v for k, v in attrs_by_ch.items() if _ch_key(k) <= cutoff}
    if flags:
        out["_text_safety"] = flags
    # lore 是全书视角的补充设定；按章表只放读者已读到的部分。
    lore_by_ch = obj.get("lore_by_ch")
    if isinstance(lore_by_ch, dict):
        out["lore_by_ch"] = {k: v for k, v in lore_by_ch.items() if _ch_key(k) <= cutoff}
    lore = obj.get("lore")
    if isinstance(lore, list):
        out["lore"] = [x for x in lore if not isinstance(x, dict)
                       or _first(x) <= cutoff or x.get("ch") is None
                       or (_int(x.get("ch")) or 0) <= cutoff]
    return out


def _close_place_ancestors(source: list[dict], visible: list[dict]) -> list[dict]:
    """补全可见地点的祖先链，避免投影后 parent 悬空 / 路径到不了 L1。

    祖先本身还没在读者进度里出现，因此只保留结构性字段，附上
    `_structure_only` 标记：UI 能画出树，但不会提前泄露未来地点设定。
    """
    by_id = {p.get("id"): p for p in source}
    out = list(visible)
    ids = {p.get("id") for p in out}
    for place in list(visible):
        cur = place
        seen = {place.get("id")}
        while cur.get("parent") and cur["parent"] not in ids:
            parent_id = cur["parent"]
            if parent_id in seen:
                break
            seen.add(parent_id)
            anc = by_id.get(parent_id)
            if anc is None:
                break
            stub = _apply_text_policy({**anc, "_structure_only": True}, 0, True)
            out.append(stub)
            ids.add(parent_id)
            cur = stub
    out.sort(key=lambda p: (p.get("level") or 0, str(p.get("id") or "")))
    return out


def _close_entity_ancestors(source: list[dict], visible: list[dict], cutoff: int,
                            redact_text: Any) -> list[dict]:
    """补全可见实体的 parent 链（势力归属），避免投影后 parent 悬空。

    与地点闭包同构：祖先本身还在读者进度之外，只保留结构性字段并打
    `_structure_only` 标记，走同样的文本安全策略，不提前泄露未来设定。
    """
    by_id = {e.get("id"): e for e in source}
    out = list(visible)
    ids = {e.get("id") for e in out}
    for ent in list(visible):
        cur = ent
        seen = {ent.get("id")}
        while cur.get("parent") and cur["parent"] not in ids:
            parent_id = cur["parent"]
            if parent_id in seen:
                break
            seen.add(parent_id)
            anc = by_id.get(parent_id)
            if anc is None:
                break
            stub = _apply_text_policy({**anc, "_structure_only": True}, cutoff, redact_text)
            stub["power_history"] = [p for p in (stub.get("power_history") or [])
                                     if (_int(p.get("ch"), 0) or 0) <= cutoff]
            stub["last_ch"] = None
            out.append(stub)
            ids.add(parent_id)
            cur = stub
    return out


def _evidence_ch(ev: Any) -> int | None:
    if not isinstance(ev, dict):
        return None
    return _int(ev.get("ch"))


_COORD_PREFIX = re.compile(r"ch(\d+)")


def _ev_ch(ev: Any) -> int | None:
    """关系证据条目的章号：`{coordinate, quote}` 对象，兼容纯坐标字符串。"""
    raw = ev.get("coordinate") if isinstance(ev, dict) else ev
    m = _COORD_PREFIX.match(str(raw or ""))
    return int(m.group(1)) if m else None


def _cut_relation(r: dict, cutoff: int) -> dict | None:
    """关系的证据只留已读章；证据全在未来时整条不进投影。

    与空间关系同一口径：证据是未来章，说明这条关系在当前进度里还没有原文
    支撑。没写 evidence 的老数据原样保留（没有可裁的东西）。
    """
    ev = r.get("evidence")
    if not isinstance(ev, list) or not ev:
        return r
    kept = [x for x in ev if (_ev_ch(x) is None or _ev_ch(x) <= cutoff)]
    if not kept:
        return None
    return {**r, "evidence": kept}


def _foreshadow_status(f: dict, live: int, threshold: int) -> str:
    if f.get("status") == "dropped":
        return "dropped"
    payoff = f.get("payoff_ch")
    if payoff and payoff != f.get("plant_ch"):
        return "paid"
    last = _int(f.get("last_mention_ch")) or _int(f.get("plant_ch")) or 0
    return "overdue" if live - last > threshold else "planted"


def reader_meta(data: dict, cutoff: int | None = None) -> dict:
    total = _int((data.get("meta") or {}).get("chapters"), 0) or 0
    analyzed = _int(((data.get("meta") or {}).get("coverage") or {}).get("chapters_done"), 0) or 0
    chapter_max = max([_int(c.get("ch"), 0) or 0 for c in data.get("chapters") or []] + [analyzed, 1])
    cutoff = max(1, min(cutoff or chapter_max, chapter_max))
    return {
        "cutoff_ch": cutoff,
        "analyzed_ch": analyzed or chapter_max,
        "chapter_max": chapter_max,
        "total_chapters": total,
        "analysis_complete": bool(total and analyzed >= total),
        "is_spoiler_safe": cutoff < chapter_max,
    }


def _cut_map_layout(layout: dict, visible_places: set[str], cutoff: int,
                    visible_entities: set | None = None) -> dict:
    """只保留读者已经读到的地图节点、区域、路线、势力面和 stamp。"""
    out = copy.deepcopy(layout)
    raw_nodes = out.get("nodes") or []
    out["nodes"] = [n for n in raw_nodes if n.get("place") in visible_places]
    visible_region_ids = set()
    regions = []
    for r in out.get("regions") or []:
        layer = r.get("layer")
        if layer and layer not in visible_places:
            continue
        regions.append(r)
        if r.get("id"):
            visible_region_ids.add(r["id"])
    out["regions"] = regions

    out["routes"] = [
        r for r in (out.get("routes") or [])
        if r.get("s") in visible_places and r.get("t") in visible_places
    ]

    terrain = out.get("terrain")
    if isinstance(terrain, dict):
        def keeps_region(item):
            reg = item.get("region")
            return not reg or reg in visible_region_ids
        terrain = {
            "ridges": [x for x in (terrain.get("ridges") or []) if keeps_region(x)],
            "rivers": [x for x in (terrain.get("rivers") or []) if keeps_region(x)],
            "lakes": [x for x in (terrain.get("lakes") or []) if keeps_region(x)],
        }
        out["terrain"] = terrain

    atlas = out.get("atlas")
    if isinstance(atlas, dict):
        atlas = copy.deepcopy(atlas)
        stamps = []
        for s in atlas.get("stamps") or []:
            attach = s.get("attach")
            if attach and attach not in visible_places:
                continue
            layer = s.get("layer")
            if layer and layer not in visible_places:
                continue
            stamps.append(s)
        atlas["stamps"] = stamps
        markers = atlas.get("markers")
        if isinstance(markers, dict):
            atlas["markers"] = {k: v for k, v in markers.items() if k in visible_places}
        out["atlas"] = atlas

    # 势力面是叠加层：势力还没登场就不画，控制的地点也只留已读到的。
    # org 是必填字段，所以直接按「势力实体在当前进度可见」判。
    if isinstance(out.get("political_regions"), list):
        orgs = visible_entities or set()
        kept = []
        for pr in out["political_regions"]:
            if not isinstance(pr, dict) or pr.get("org") not in orgs:
                continue
            if isinstance(pr.get("places"), list):
                pr["places"] = [x for x in pr["places"] if x in visible_places]
            has_polygon = isinstance(pr.get("polygon"), list) and len(pr["polygon"]) >= 3
            if not has_polygon and not pr.get("places"):
                continue                # 没有手写边界，可见地点又一个不剩：画不出来
            kept.append(pr)
        out["political_regions"] = kept

    if isinstance(out.get("time_slices"), list):
        def slice_ch(x):
            return (_int(x.get("ch")) or _int(x.get("first_ch")) or
                    _int(x.get("start_ch")) or 0)
        out["time_slices"] = [x for x in out["time_slices"] if 0 < slice_ch(x) <= cutoff]
    if isinstance(out.get("map_layout"), dict):
        ml = out["map_layout"]
        if isinstance(ml.get("time_slices"), list):
            def ml_slice_ch(x):
                return (_int(x.get("ch")) or _int(x.get("first_ch")) or
                        _int(x.get("start_ch")) or 0)
            ml["time_slices"] = [x for x in ml["time_slices"] if 0 < ml_slice_ch(x) <= cutoff]
    return out


def filter_data(data: dict, cutoff: int | None = None, *,
                redact_text: bool | str = True) -> dict:
    """返回只包含第 1..cutoff 章读者可知内容的数据副本。

    `redact_text`：
      - True（默认）：优先用 `attrs_by_ch` 等按章安全文本，实体简介用最近一条生平概要；
        老数据只有全书视角简介时保留原文并打 `_text_safety=unbounded`，UI 标注。
      - "strict"：没有安全文本的简介/属性直接隐藏（适合真正不剧透的冻结副本），
        未回收伏笔的 `note` 也一并去掉。
      - False：不处理文字（仅兼容旧调用，不推荐）。

    除了按 `first_ch` 过滤条目，几类不带章号、却可能写着后文的内容也一并处理：
    关系的 `evidence` 只留已读章（证据全在未来的关系整条不保留）；读者进度还没到
    回收章的伏笔去掉 `note`（契约上它放的是回收期的真相）；`attrs_by_ch` /
    `lore_by_ch` 只留已读章；有生平检查点的实体/地点/概念，简介按进度取 ≤cutoff 的最后
    一条生平概要，越过最后检查点且有 profile 完整版时改显示完整版；地图的势力面按势力实体的
    `first_ch` 裁。

    注意：这是 UI 投影，不替代服务端鉴权。静态单文件 HTML 仍携带完整
    data.json；若要真正不发布未来内容，应由发布端按 cutoff 生成对应副本。
    """
    meta = reader_meta(data, cutoff)
    c = meta["cutoff_ch"]
    out = copy.deepcopy(data)

    brief_ids, brief_last, brief_last_ch, brief_profiles = _brief_summaries(
        data.get("entity_briefs"), c)
    entities = []
    entity_ids = set()
    for e in out.get("entities") or []:
        if not _visible_ch(e, c):
            continue
        e = _apply_text_policy(e, c, redact_text)
        if redact_text:
            # 简介按进度三档：首现/生平概要 → 越过最后检查点且有 profile 时完整版
            _apply_brief_desc(e, brief_ids, brief_last, brief_last_ch, brief_profiles, c)
        e["power_history"] = [p for p in (e.get("power_history") or [])
                              if (_int(p.get("ch"), 0) or 0) <= c]
        last = _int(e.get("last_ch"))
        if last is not None and last > c:
            # 读者还没读到退场；不提前泄露“最后出现章”
            e["last_ch"] = None
        entities.append(e)
        entity_ids.add(e.get("id"))
    # 实体 parent（势力归属）也要做祖先闭包：否则被保留实体的 parent
    # 指向已截断的实体时，validate 规则1 报「parent 不存在」，投影失败。
    out["entities"] = _close_entity_ancestors(
        out.get("entities") or [], entities, c, redact_text)
    # 闭包补进来的祖先不是可见实体，不能进 entity_ids（relations 仍按可见集合过滤）

    relations = (_cut_relation(r, c) for r in out.get("relations") or [])
    out["relations"] = [
        r for r in relations
        if r is not None and (_int(r.get("first_ch"), 0) or 0) <= c
        and r.get("s") in entity_ids and r.get("t") in entity_ids
    ]

    out["chapters"] = [ch for ch in out.get("chapters") or []
                       if (_int(ch.get("ch"), 0) or 0) <= c]
    for ch in out["chapters"]:
        ch["battles"] = [b for b in (ch.get("battles") or [])
                         if b.get("a") in entity_ids and b.get("b") in entity_ids]

    foreshadows = []
    for f in out.get("foreshadows") or []:
        if (_int(f.get("plant_ch"), 0) or 0) > c:
            continue
        f = copy.deepcopy(f)
        payoff = _int(f.get("payoff_ch"))
        if payoff is not None and payoff > c:
            f["payoff_ch"] = None
            f["payoff_evidence"] = None
        last = _int(f.get("last_mention_ch"))
        if last is not None and last > c:
            f["last_mention_ch"] = None
            if "last_mention_quote" in f:
                f["last_mention_quote"] = None
        # note 按契约放的是回收期的真相（schema：只参与关键词匹配、不渲染）。
        # 页面不渲染它，但冻结副本的文件里带着，读者进度没到回收章就是剧透：
        # 未回收的伏笔不带 note；读者已读到最新分析章时不算未来，照常保留。
        if redact_text and (redact_text == "strict" or (
                f.get("payoff_ch") is None and c < meta["chapter_max"])):
            f.pop("note", None)
        # 状态按读者进度派生，不能用全书分析时的快照
        from .foreshadow_rules import threshold
        thr = threshold(c, meta["total_chapters"])
        f["status"] = _foreshadow_status(f, c, thr)
        foreshadows.append(f)
    out["foreshadows"] = foreshadows

    knowledge = []
    for k in out.get("knowledge") or []:
        truth = _int(k.get("truth_ch"), 0) or 0
        known = _int(k.get("reader_known_ch"), truth) or truth
        # 没有真相章的认知记录无从判断读者何时可知，不进投影（与 viewer 同口径）
        if truth <= 0 or truth > c or known > c:
            continue
        k = copy.deepcopy(k)
        k["known_by"] = [x for x in (k.get("known_by") or [])
                         if (_int(x.get("ch"), 0) or 0) <= c and x.get("entity") in entity_ids]
        knowledge.append(k)
    out["knowledge"] = knowledge

    places = []
    place_ids = set()
    source_places = out.get("places") or []
    visible_places = []
    for p in source_places:
        # 地理分支容器没有剧情首现章；它们必须留下，否则所有子树会掉回
        # 某国/某海域这些旧根，L1 又空了。
        if not p.get("virtual") and not _visible_ch(p, c):
            continue
        visible_places.append(p)
    for p in _close_place_ancestors(source_places, visible_places):
        p = _apply_text_policy(p, c, redact_text)
        if redact_text and not p.get("_structure_only"):
            _apply_brief_desc(p, brief_ids, brief_last, brief_last_ch, brief_profiles, c)
        places.append(p)
        place_ids.add(p.get("id"))
    out["places"] = places
    out["spatial_relations"] = [
        r for r in out.get("spatial_relations") or []
        if (_int(r.get("first_ch"), 0) or 0) <= c
        and r.get("s") in place_ids and r.get("t") in place_ids
        and (_evidence_ch(r.get("evidence")) or c) <= c
    ]

    concepts = []
    for x in out.get("concepts") or []:
        if not _visible_ch(x, c):
            continue
        x = _apply_text_policy(x, c, redact_text)
        if redact_text:
            _apply_brief_desc(x, brief_ids, brief_last, brief_last_ch, brief_profiles, c)
        concepts.append(x)
    out["concepts"] = concepts
    # 境界同样是全书视角：某级之后还有几个大境界，不能贴在早期章首页。
    # 但已读章节的 power_history 可能引用标注 first_ch 偏晚的境界，
    # 这类境界只作为结构性定义保留（无说明文字），避免校验器报悬空引用。
    used_realms = {p.get("realm") for e in entities for p in (e.get("power_history") or [])
                   if p.get("realm")}
    realms = []
    for r in out.get("realms") or []:
        if _first(r) > c and r.get("id") not in used_realms:
            continue
        if _first(r) > c:
            r = {**r, "_structure_only": True}
        realms.append(_apply_text_policy(r, c, redact_text))
    # rank 是原文事实，裁剪不许改它；能重排的只有展示序号。
    # 旧版在这里把 order 重编号 1..N 来满足「连续」校验，等于让展示顺序反向
    # 决定语义顺序 —— 这正是 v3 拆成 rank + view_index 的原因。
    out["realms"] = realms
    out["view_index"] = view_index(out.get("families") or [], realms)
    out["volumes"] = [v for v in out.get("volumes") or []
                      if (_int(v.get("first_ch"), 0) or 1) <= c]

    if isinstance(out.get("map_layout"), dict):
        out["map_layout"] = _cut_map_layout(out["map_layout"], place_ids, c,
                                            visible_entities=entity_ids)

    anomalies = []
    for a in out.get("anomalies") or []:
        rng = a.get("chapter_range") or []
        if rng:
            end = _int(rng[-1], 0) or 0
            if end and end > c:
                continue
        bad = False
        for ev in a.get("evidence") or []:
            if not isinstance(ev, dict):
                continue
            ch = _int(ev.get("ch"))
            if ch is None:
                m = re.match(r"ch(\d+)", str(ev.get("coordinate") or ""))
                ch = int(m.group(1)) if m else None
            if ch is not None and ch > c:
                bad = True
                break
        if bad:
            continue
        anomalies.append(a)
    if "anomalies" in out:
        out["anomalies"] = anomalies

    # 冻结副本的 coverage 就是 cutoff：投影后的档案不应声称自己覆盖了更多章
    if isinstance(out.get("meta"), dict):
        source_chapter_max = meta["chapter_max"]
        cov = out["meta"].setdefault("coverage", {})
        total = meta["total_chapters"]
        cov["chapters_done"] = c
        if total:
            cov["chapters_skipped"] = max(0, total - c)
        meta["analyzed_ch"] = c
        meta["chapter_max"] = max(
            c,
            max([_int(ch.get("ch"), 0) or 0 for ch in out.get("chapters") or []] + [0]),
        )
        meta["analysis_complete"] = bool(total and c >= total)
        meta["is_spoiler_safe"] = c < source_chapter_max

    # 可选域 entity_briefs：只留 ch <= cutoff 的检查点；profile 记录仅在
    # cutoff >= 该实体最后检查点章时放行，与浏览器 cutBriefsForReader 同口径。
    if "entity_briefs" in out and isinstance(out.get("entity_briefs"), list):
        kept_briefs = []
        for cp in out["entity_briefs"]:
            if not isinstance(cp, dict) or cp.get("entity") not in brief_ids:
                continue
            ch = _int(cp.get("ch"))
            if ch is not None:
                if 0 < ch <= c:
                    kept_briefs.append(cp)
            elif ("desc" in cp and cp["entity"] in brief_last_ch
                  and c >= brief_last_ch[cp["entity"]]):
                kept_briefs.append(cp)
        out["entity_briefs"] = kept_briefs

    # entity_mentions 不进页面，但 project.py 冻结副本不该带未来章的提及坐标。
    if "entity_mentions" in out and isinstance(out.get("entity_mentions"), list):
        kept_rows = []
        for row in out["entity_mentions"]:
            kept_items = []
            for it in row.get("items") or []:
                coords = []
                for raw_c in it.get("coords") or []:
                    ch_n = coord_chapter(raw_c)
                    if ch_n is not None and ch_n <= c:
                        coords.append(raw_c)
                if coords:
                    kept_items.append({**it, "coords": coords})
            if kept_items:
                kept_rows.append({**row, "items": kept_items})
        out["entity_mentions"] = kept_rows

    out["_reader"] = meta
    return out
