# 由 scripts/sync_skills.py 从 scripts/novel_atlas/validate/realms.py 生成，请勿手改。
"""境界体系：first_ch 分组、attrs.修为 自洽、规则5 可比域、规则6 战力时间线。"""

from __future__ import annotations


def check_first_ch_groups(data, report):
    """同一章里出现 ≥3 个境界共享 first_ch，通常是「本界共分炼气/筑基/…」
    这类体系总述句，不是覆盖错误；逐个告警只会刷屏。汇总成一条即可。
    """
    realm_groups = {}
    for r in data.get("realms") or []:
        fc = r.get("first_ch")
        if not isinstance(fc, int):
            continue
        realm_groups.setdefault(fc, []).append(str(r.get("name") or r.get("id") or ""))
    for fc, names in sorted(realm_groups.items()):
        if len(names) < 2:
            continue
        if len(names) >= 3:
            report.warn("字段", f"{len(names)} 个境界同为 first_ch={fc}（{('、'.join(names[:4]))}…），"
                                "多半是境界体系总述句；若为误填请逐个核对")
        else:
            report.warn("字段", f"境界 {names[1]} 与 {names[0]} "
                                f"同为 first_ch={fc}，检查首现章是否被后期信息覆盖")


def check_attrs_realm(data, report):
    """境界轨迹与 attrs.修为 自洽。

    attrs.修为 是全书视角的当前境界，power_history 末节点应与它同境；
    不一致多半是时间线被截断（realms.json 只分析到早期章段就覆盖了批次节点）。
    """
    realm_names = {r.get("id"): r.get("name") for r in data.get("realms") or []
                   if r.get("id")}
    realm_aliases = {r.get("id"): (r.get("aliases") or [])
                     for r in data.get("realms") or [] if r.get("id")}
    for e in data.get("entities") or []:
        ph = [p for p in (e.get("power_history") or [])
              if isinstance(p.get("ch"), int) and p.get("realm")]
        v = ((e.get("attrs") or {}).get("修为") or "").strip()
        if not ph or not v:
            continue
        last = max(ph, key=lambda p: p["ch"])
        names = [realm_names.get(last["realm"])] + realm_aliases.get(last["realm"], [])
        names = [n for n in names if n]
        if names and not any(n in v for n in names):
            report.warn("字段", f"实体 {e.get('id')} 的 attrs.修为={v} 与 "
                                f"power_history 末节点 {names[0]} 不一致，"
                                "检查境界轨迹是否被截断")


def check_families(data, report):
    """规则5 境界结构与可比域。"""
    families = data.get("families") or []
    fam_ids = [f.get("id") for f in families]
    if len(fam_ids) != len(set(fam_ids)) or not all(fam_ids):
        report.err("规则5", "families[].id 有重复或缺失")
    fam_set = set(fam_ids)
    seen_pos = {}
    for r in data.get("realms") or []:
        fam = r.get("family")
        if fam and fam not in fam_set:
            report.err("规则5", f"境界 {r.get('name')} 的 family {fam} 不存在")
        if not isinstance(r.get("rank"), int):
            report.err("规则5", f"境界 {r.get('name')} 的 rank 必须是整数：{r.get('rank')!r}")
            continue
        # (family, path, rank) 唯一；rank 不要求连续 —— 边定不出的先后就是并列。
        key = (fam, r.get("path") or "", r["rank"])
        if key in seen_pos:
            report.err("规则5", f"{key} 被 {seen_pos[key]} 与 {r.get('id')} 同时占用")
        seen_pos.setdefault(key, r.get("id"))
        if r.get("kind", "realm") not in ("realm", "technique_tier"):
            report.err("规则5", f"境界 {r.get('name')} 的 kind 越界：{r.get('kind')}")
    for f in families:
        if f.get("power_kind") and f["power_kind"] not in ("realm", "external", "technique_tier"):
            report.err("规则5", f"可比域 {f.get('name')} 的 power_kind 越界：{f['power_kind']}")


def check_power_timeline(data, report, index):
    """规则6 战力时间线。

    时间线按 (章号, 境界, 小阶段) 去重（merge 里完成）：同章允许有多条，换了境界或
    小阶段就是两条事实。这里只拦章号回退；同章的相邻两条没有先后，不比高低。
    """
    realm = index.realm
    stages = {rid: set(r.get("stages") or []) for rid, r in realm.items()}
    for e in data.get("entities") or []:
        ph = e.get("power_history") or []
        for i, p in enumerate(ph):
            if not isinstance(p.get("ch"), int):
                report.err("规则6", f"{e.get('name')} power_history 缺少章号：{p}")
                continue
            if p.get("realm") not in realm:
                report.err("规则6", f"{e.get('name')} 的境界 {p.get('realm')} 不在体系中"
                                    "（抽取时发现的体系外境界由 merge 收进 realms.pending.json，"
                                    "重跑 merge 即可）")
            elif p.get("stage") and stages[p["realm"]] and p["stage"] not in stages[p["realm"]]:
                report.err("规则6",
                           f"{e.get('name')} 的小阶段 {p['stage']} 不属于 {p['realm']}")
            prev = ph[i - 1] if i else None
            if prev and isinstance(prev.get("ch"), int) and p["ch"] < prev["ch"]:
                report.err("规则6", f"{e.get('name')} power_history 章号回退"
                                    f"（ch{p['ch']} 排在 ch{prev['ch']} 之后）")
            if prev and p.get("realm") in realm and prev.get("realm") in realm \
                    and p["ch"] != prev.get("ch"):
                a, b = realm[prev["realm"]], realm[p["realm"]]
                # 只有同一可比域内才谈得上「跌境」；跨族不可比，比了就是错。
                if a.get("family") == b.get("family") and b.get("rank", 0) < a.get("rank", 0):
                    report.warn("跌境", f"{e.get('name')} 在 ch{p['ch']} 由 "
                                        f"{a.get('name')} 降到 {b.get('name')}")
