# 由 scripts/sync_skills.py 从 scripts/novel_atlas/map/spatial.py 生成，请勿手改。
"""`spatial_relations` 校验：validate 与 atlas_map audit 共用同一份规则。

一条记录的所有字段问题合并成一条 error（按记录定位），避免字段名写错时刷屏；
warning（证据原文、章号不一致、层内约束不足）仍逐条保留。
"""

from __future__ import annotations

import re
from collections import Counter

from .contracts import (DIRECTION_VALUES, SPATIAL_CONFIDENCE, SPATIAL_KINDS,
                        SPATIAL_QUOTE_MAX, SPATIAL_VALUE_MAX)


def _default_ids(data):
    from ..validate.schema import ID_PREFIX

    ids = {}
    for coll in ID_PREFIX:
        for item in data.get(coll) or []:
            if isinstance(item, dict) and item.get("id") and item["id"] not in ids:
                ids[item["id"]] = coll
    return ids


def check_spatial_relations(data, report, place=None, ids=None, chapter_text=None):
    """空间关系（spatial_relations，可选）。"""
    if place is None:
        place = {p.get("id"): p for p in data.get("places") or [] if p.get("id")}
    if ids is None:
        ids = _default_ids(data)

    spatial = data.get("spatial_relations")
    if spatial is not None and not isinstance(spatial, list):
        report.err("空间", "spatial_relations 必须是 list")
        spatial = None
    if not spatial:
        return

    chapters_total = (data.get("meta") or {}).get("chapters")

    def in_ch_range(x):
        return (isinstance(x, int) and not isinstance(x, bool)
                and isinstance(chapters_total, int)
                and 1 <= x <= chapters_total)

    def root_of(pid):
        # 沿 parent 上溯到根地点；parent 指向不存在地点时停在悬空处，不崩。
        seen = set()
        cur = pid
        while cur and cur in place:
            if cur in seen:
                return cur
            seen.add(cur)
            cur = place[cur].get("parent")
        return cur

    sr_seen = set()
    layer_constraints = Counter()
    for i, rel in enumerate(spatial):
        tag = f"spatial_relations[{i}]"
        if not isinstance(rel, dict):
            report.err("空间", f"{tag} 条目必须是对象")
            continue

        problems = []
        rid = rel.get("id")
        if not rid:
            problems.append("缺少 id")
        else:
            if not str(rid).startswith("sr_"):
                problems.append(f"id {rid} 未使用 sr_ 前缀")
            if rid in sr_seen:
                problems.append(f"id 重复：{rid}")
            elif rid in ids:
                problems.append(f"id {rid} 与既有条目 {ids[rid]} 重复")
            sr_seen.add(rid)

        s, t = rel.get("s"), rel.get("t")
        if s not in place:
            problems.append(f"起点不存在：{s}")
        if t not in place:
            problems.append(f"终点不存在：{t}")
        if s in place and t in place and s == t:
            problems.append(f"自环：{s}")

        kind = rel.get("kind")
        if kind not in SPATIAL_KINDS:
            problems.append(f"kind 越界：{kind}")
        if kind == "direction" and rel.get("value") not in DIRECTION_VALUES:
            problems.append(f"direction value 越界：{rel.get('value')}")
        if rel.get("confidence") not in SPATIAL_CONFIDENCE:
            problems.append(f"confidence 越界：{rel.get('confidence')}")

        fc = rel.get("first_ch")
        if not in_ch_range(fc):
            problems.append(f"first_ch 越界：{fc}")

        ev = rel.get("evidence")
        if not isinstance(ev, dict):
            problems.append("evidence 必须是对象")
            ev = {}
        ech = ev.get("ch")
        if not in_ch_range(ech):
            problems.append(f"evidence.ch 越界：{ech}")
        quote = ev.get("quote")
        if not isinstance(quote, str) or not quote.strip():
            problems.append("evidence.quote 为空")
        else:
            if len(quote) > SPATIAL_QUOTE_MAX:
                problems.append(f"evidence.quote 超过 {SPATIAL_QUOTE_MAX} 字")
            if "\n" in quote or "\r" in quote:
                problems.append("evidence.quote 含换行")

        value = rel.get("value")
        if not isinstance(value, str) or not value.strip():
            problems.append("value 为空")
        elif len(value) > SPATIAL_VALUE_MAX:
            problems.append(f"value 超过 {SPATIAL_VALUE_MAX} 字")

        if problems:
            report.err("空间", f"空间关系 {rid or tag}：" + "；".join(problems))

        if isinstance(quote, str) and quote.strip() and chapter_text and in_ch_range(ech):
            text = chapter_text(ech)
            if text is not None and re.sub(r"\s+", "", quote) not in re.sub(r"\s+", "", text):
                report.warn("证据", f"空间关系 {rid or tag} 的 evidence.quote "
                                    "在该章原文中找不到")
        if in_ch_range(ech) and isinstance(fc, int) and ech != fc:
            report.warn("空间", f"证据章 {ech} 与 first_ch {fc} 不一致")

        # 层统计只数 direction / distance 约束；两端都悬空时无法归层，跳过。
        if kind in ("direction", "distance"):
            anchor = s if s in place else (t if t in place else None)
            if anchor is not None:
                layer_constraints[root_of(anchor)] += 1

    for layer, n in layer_constraints.items():
        if 1 <= n <= 2:
            report.warn("空间", f"该层仅 {n} 条方向/距离约束，M2 会回退")
