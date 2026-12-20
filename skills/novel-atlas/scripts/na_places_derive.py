# 由 scripts/sync_skills.py 从 scripts/novel_atlas/places/derive.py 生成，请勿手改。
"""地点 level 推导：父级 +1 收窄到名称类型，拿不准的不猜。

规则出处 `references/place-taxonomy.md`（level 表示地理类型，不是 parent 深度）。
"""

from __future__ import annotations

from ..places_taxonomy import type_branch, type_level


OWNER_KEYS = ("所属势力", "门派", "势力", "所属")


def owner_name(place: dict) -> str:
    attrs = place.get("attrs") or {}
    for key in OWNER_KEYS:
        value = attrs.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return ""


def resolve_owner_seat(place: dict, by_id: dict[str, dict],
                       entities: list[dict] | None) -> tuple[str, str]:
    """按所属势力的驻地找地理父级。

    势力可以同时是地点：宗门/家族/帮派占据的山门、山谷、宅院本身就在
    `places` 里。这里不把实体 id 写进 `parent`，而是找到该势力 `attrs.驻地`
    对应的地点，再把父级指过去；找不到就返回空，交给人工判定。
    """
    owner = owner_name(place)
    if not owner:
        return "", ""
    org = next((e for e in (entities or [])
                if e.get("type") == "org" and e.get("name") == owner), None)
    if not org:
        return "", ""
    attrs = org.get("attrs") or {}
    seat = ""
    for key in ("驻地", "山门", "宗门", "所在地"):
        value = attrs.get(key)
        if isinstance(value, str) and value.strip():
            seat = value.strip()
            break
    if not seat:
        return "", ""
    matched = [p for p in by_id.values() if p.get("name") == seat]
    if len(matched) != 1 or matched[0].get("id") == place.get("id"):
        return "", ""
    return matched[0]["id"], f"所属势力 {owner} 的驻地「{seat}」"


def derive(place: dict, by_id: dict[str, dict],
           entities: list[dict] | None = None) -> tuple[dict, str]:
    """返回 ({level, branch}, 依据)。拿不准的字段不放进结果。

    `level` 表示地理类型，不是 parent 深度：名称能看出类型时直接用名称类型，
    允许跨级（城池 L3 直接挂大陆 L1，不虚构中间的 L2）；名称没有类型词时才
    退回「父级 + 1」做保守推导。同 level 嵌套（国下挂州）同样由名称类型自然得出。

    没有 `parent` 时先看 `attrs` 的所属势力：势力在 `places` 里有驻地地点，
    就用驻地当父级（结果里带 `parent`）；否则仍按根节点处理并标复核。
    """
    name = place.get("name") or ""
    parent_id = place.get("parent") or ""
    parent = by_id.get(parent_id)
    out, why = {}, []

    if parent_id and parent is None:
        # 断链的父级不能当根节点处理，否则会把错结构包装成合法 L1
        return {}, "父级 %s 不存在" % parent_id

    if not parent_id:
        seat_id, seat_why = resolve_owner_seat(place, by_id, entities)
        if seat_id:
            parent_id = seat_id
            parent = by_id.get(seat_id)
            out["parent"] = seat_id
            why.append(seat_why + "，回挂为父级")

    if isinstance(place.get("level"), int):
        # 已有 level 的一律保留，只补 branch（避免覆盖人工判定）
        out["level"] = place["level"]
        why.append("保留已有 L%d" % place["level"])

    hint = type_level(name)
    if "level" in out:
        pass
    elif parent is None:
        if hint == 4 and not place.get("virtual"):
            # 宗门/洞府/殿阁这类结构不可能是地理根节点；宁可留空等人工补
            # 父级，也不要把一间石屋兜底成和大陆并列的 L1。
            why.append("名称像 L4（宗门/洞府/殿阁）但没有父级，需人工补")
        else:
            # 其他根节点只能是 L1；名称像 L2+ 说明缺一个父级容器，需要人工补
            out["level"] = 1
            why.append("无父级→L1" + ("（名称像 L%d，疑似缺父级容器，复核）" % hint
                                      if hint and hint > 1 else ""))
    else:
        pl = parent.get("level")
        if isinstance(pl, int):
            if hint is not None:
                # 名称类型优先：level 是地理类型，父子可以跨级。
                out["level"] = hint
                why.append("名称类型 L%d" % hint + (
                    "（跨级挂在 L%d 下，属合法关系）" % pl if hint != pl + 1 else ""))
            else:
                out["level"] = min(pl + 1, 4)
                why.append("父级 L%d→L%d（名称无类型词，按结构取）" % (pl, out["level"]))
        else:
            why.append("父级 %s 自己也缺 level" % parent.get("id"))

    if "branch" not in out:
        b = type_branch(name)
        if parent is not None and parent.get("branch"):
            out["branch"] = parent["branch"]
            why.append("继承父级 %s" % parent["branch"])
        elif b:
            out["branch"] = b
            why.append("名称分支 %s" % b)
        elif parent is None:
            out["branch"] = "continent"
            why.append("根节点默认 continent（低置信）")

    return out, "；".join(why) or "无法推导"


def plan(places, entities):
    """把待补地点反复扫到不再前进：能定的写回就地，定不了的交人工。

    返回值：
      todo    字段不全或 L2+ 缺 parent 的地点（原始列表，顺序稳定）
      rows    [(place, 推导结果, 依据, 是否可推导)]
      unknown [(place, 依据)] 需人工判定
      filled  rows 里可推导的那部分
    """
    by_id = {p.get("id"): p for p in places}

    def needs_parent(p):
        """字段齐全但 L2+ 没有 parent：也要补，不能只补缺 level/branch 的。"""
        lv = p.get("level")
        return (isinstance(lv, int) and not isinstance(lv, bool)
                and lv > 1 and not p.get("parent"))

    todo = [p for p in places
            if not (isinstance(p.get("level"), int) and p.get("branch"))
            or needs_parent(p)]
    rows = []
    # 父级可能自己也在待补列表里，所以按「能定几个定几个」反复扫，直到不再前进。
    while True:
        progressed = False
        for p in todo:
            if isinstance(p.get("level"), int) and p.get("branch") and not needs_parent(p):
                continue
            got, why = derive(p, by_id, entities)
            if "level" not in got or not got.get("branch"):
                continue
            if needs_parent(p) and not got.get("parent"):
                continue
            if not isinstance(p.get("level"), int):
                p["level"] = got["level"]
            p["branch"] = p.get("branch") or got["branch"]
            if got.get("parent") and not p.get("parent"):
                p["parent"] = got["parent"]
            rows.append((p, got, why, True))
            progressed = True
        if not progressed:
            break

    unknown = []
    for p in todo:
        if isinstance(p.get("level"), int) and p.get("branch") and not needs_parent(p):
            continue
        got, why = derive(p, by_id, entities)
        rows.append((p, got, why, False))
        unknown.append((p, why))
    filled = [r for r in rows if r[3]]
    return {"todo": todo, "rows": rows, "unknown": unknown, "filled": filled}
