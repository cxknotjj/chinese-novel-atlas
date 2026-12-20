# 由 scripts/sync_skills.py 从 scripts/novel_atlas/places/audit.py 生成，请勿手改。
"""地点树审计：根节点、结构问题与简介里的地点线索。

脚本只对事实性的结构错误负责；「简介里提到别的地点、要不要改父级」属于地理判断，
摊开给 agent 回原文确认。
"""

from __future__ import annotations

from ..diagnostics import LEVEL_ERROR, LEVEL_INFO, LEVEL_WARNING, Report
from ..places_taxonomy import type_level


# ---------- 地点树审计 ----------
# 简介里出现另一个地点名时，用相邻词判断它是在说「包含」还是「相邻/方向」。
# 脚本只把同 level 或更高 level 的「包含」语气列成较可能线索，邻近/方向另列参考；
# 是否真的改 parent，由 agent 回原文判断。
CONTAIN_AFTER = (
    "内", "中", "里", "上", "下", "边缘", "境内", "地界", "深处", "腹内",
    "山顶", "山腹", "谷内", "城中", "城内", "城外", "村中", "岛上",
    "岛西", "岛东", "山脚", "峰顶", "峰腰", "外围", "旁", "侧",
)
NEIGHBOR_AFTER = (
    "交界", "相邻", "紧邻", "靠近", "边界", "入口", "外", "附近", "相隔",
    "对面", "西", "东", "南", "北",
)
NEIGHBOR_BEFORE = ("通往", "通向", "连接")
CONTAIN_BEFORE = ("位于", "地处", "在", "属于", "归属", "进入",
                  "深入", "抵达", "来到")

# 这些名字在简介里经常是普通名词（「石屋内分设单间」），不是特指某个地点。
GENERIC_PLACE_NAMES = {
    "石屋", "石室", "药园", "大殿", "洞府", "密室", "阁楼", "茶馆",
    "客栈", "坊市", "山谷", "山脉", "小岛", "荒岛", "村落", "森林", "沼泽",
}


def _mention_kind(desc: str, start: int, name: str) -> str:
    after = desc[start + len(name):start + len(name) + 6]
    before = desc[max(0, start - 6):start]
    if any(after.startswith(w) for w in NEIGHBOR_AFTER):
        return "邻近"
    if any(before.endswith(w) for w in NEIGHBOR_BEFORE):
        return "邻近"
    if any(after.startswith(w) for w in CONTAIN_AFTER):
        return "包含"
    if any(before.endswith(w) for w in CONTAIN_BEFORE):
        return "包含"
    return "其他"


def _ancestors(place: dict, by_id: dict[str, dict]) -> set[str]:
    out, cur, seen = set(), place.get("parent"), set()
    while cur and cur in by_id and cur not in seen:
        seen.add(cur)
        out.add(cur)
        cur = by_id[cur].get("parent")
    return out


def _desc_mentions(place: dict, names: list[dict]) -> list[dict]:
    """按最长地名优先扫简介，避免「某山」被「某山脉」抢先匹配。"""
    desc = place.get("desc") or ""
    hits, used = [], []
    for other in names:
        if other.get("id") == place.get("id") or other.get("name") in GENERIC_PLACE_NAMES:
            continue
        start = 0
        while True:
            i = desc.find(other["name"], start)
            if i < 0:
                break
            end = i + len(other["name"])
            if any(a <= i < b or a < end <= b for a, b in used):
                start = i + 1
                continue
            used.append((i, end))
            hits.append({
                "id": other.get("id"),
                "name": other.get("name"),
                "level": other.get("level"),
                "kind": _mention_kind(desc, i, other["name"]),
                "snippet": desc[max(0, i - 16):end + 20],
            })
            start = end
    return hits


def audit_places(data: dict) -> dict:
    """只读审计：树结构 + 简介里的父级线索。"""
    places = data.get("places") or []
    by_id = {p.get("id"): p for p in places}
    names = sorted((p for p in places if len(p.get("name") or "") >= 2),
                   key=lambda p: len(p["name"]), reverse=True)
    roots = [p for p in places if not p.get("parent")]
    # 结构问题 / 较可能线索 / 邻接参考 分别对应 error / warning / info：
    # 三级只有一处定义，返回时再按级别还原成原来那三栏。
    report = Report()

    for p in places:
        lv, branch = p.get("level"), p.get("branch")
        parent = by_id.get(p.get("parent")) if p.get("parent") else None
        if p.get("parent") and parent is None:
            report.err("断链", f"parent={p['parent']} 不存在",
                       data={"place": p.get("name")})
            continue
        if not isinstance(lv, int) or isinstance(lv, bool) or lv not in (1, 2, 3, 4):
            report.err("缺 level", f"level={lv!r}", data={"place": p.get("name")})
            continue
        if lv == 1 and p.get("parent"):
            report.err("L1有父级", p["parent"], data={"place": p.get("name")})
        if lv > 1 and not p.get("parent"):
            report.err("缺父级", f"L{lv} 没有 parent", data={"place": p.get("name")})
        if lv == 1 and not p.get("parent") and branch == "continent" \
                and not p.get("virtual") and type_level(p.get("name") or "") == 4:
            report.err("L1结构", "宗门/洞府/殿阁不能当地理根节点",
                       data={"place": p.get("name")})
        if parent:
            plv = parent.get("level")
            if isinstance(plv, int) and lv < plv:
                # 子级类型低于父级：多半是类型标反，但不阻断（taxonomy 允许跨级）。
                report.warn("level 倒挂",
                            f"L{lv} 低于父级 {parent.get('name')} L{plv}，"
                            "检查是否标反（不阻断）",
                            data={"place": p.get("name")})
            if branch and parent.get("branch") and branch != parent["branch"]:
                report.err("分支不一致", f"{branch} / 父级 {parent.get('branch')}",
                           data={"place": p.get("name")})
            pf, cf = parent.get("first_ch"), p.get("first_ch")
            if isinstance(pf, int) and isinstance(cf, int) and pf > cf:
                report.warn("首现倒挂", f"ch{cf} 早于父级 {parent.get('name')} ch{pf}",
                            data={"place": p.get("name")})

        # 简介线索只是证据：把简介里出现的其他地点、语气（包含/邻近）和当前父级
        # 一起列出来，由 agent 回原文判断要不要改 parent。脚本不自动定父级。
        anc = _ancestors(p, by_id)
        current = parent.get("name") if parent else ""
        for hit in _desc_mentions(p, names):
            if hit["kind"] == "其他" or hit["id"] in anc or hit["name"] == current:
                continue
            qlv = hit["level"]
            # 只列同 level 或更高 level 的地点；更下位的多半是简介在描述子地点。
            if isinstance(qlv, int) and isinstance(lv, int) and qlv > lv:
                continue
            detail = (f"当前父级 {current or '—'}；简介提到 {hit['name']}"
                      f"(L{qlv if qlv is not None else '?'}，{hit['kind']})："
                      f"「{hit['snippet']}」")
            if hit["kind"] == "包含":
                report.warn("简介线索", detail, data={"place": p.get("name")})
            else:
                report.info("简介线索", detail, data={"place": p.get("name")})

    # 重名只提示，不直接判错：同名地点在不同地域是允许的。
    seen = {}
    for p in places:
        seen.setdefault(p.get("name"), []).append(p.get("id"))
    for name, ids in seen.items():
        if name and len(ids) > 1:
            report.warn("重名", "、".join(ids), data={"place": name})

    return {
        "total": len(places),
        "roots": [{"id": p.get("id"), "name": p.get("name"),
                   "level": p.get("level")} for p in roots],
        "issues": report.audit_rows(LEVEL_ERROR),
        "hints": report.audit_rows(LEVEL_WARNING),
        "neighbors": report.audit_rows(LEVEL_INFO),
    }


def structure_issues(places):
    """字段齐全但结构非法的地点，以及语义荒唐的 L1 根。

    返回 (broken, root_suspects)：
      broken        L2+ 没有 parent（validate 规则9 会拒绝整份数据）
      root_suspects 名字类型是 L4 却挂在 L1 根（结构合法但语义错）
    """
    broken = [p for p in places
              if isinstance(p.get("level"), int) and not isinstance(p.get("level"), bool)
              and p["level"] > 1 and not p.get("parent")]
    # 已有 level 的旧数据也要查：一间石屋/洞府被写成 L1 根节点，结构合法但语义
    # 荒唐，validate 拦不住。这里按名称类型把它拎出来，要求重挂父级。
    root_suspects = [p for p in places
                     if p.get("level") == 1 and not p.get("parent")
                     and not p.get("virtual")
                     and type_level(p.get("name") or "") == 4]
    return broken, root_suspects
