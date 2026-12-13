# 由 scripts/sync_skills.py 从 scripts/novel_atlas/merge/realms.py 生成，请勿手改。
"""境界体系：读取权威 realms.json（v3）与人工核过的战力时间线。

v3 起权威文件分三层：``realms.scan.json``（机器）/ ``realms.overrides.json``（人工）
/ ``realms.json``（合成）。这里只读合成后的权威文件，不再接受旧结构。

分批抽取时遇到的、体系里还没有的境界名记进 ``realms.pending.json``（待处理清单）：
merge 负责收集出现位置，结论由 agent 复核后写在同一条目里。这里不判断一个名字
是不是境界，只保证收得全、看得见。
"""

import json
from pathlib import Path

from ..names import norm

SCHEMA_VERSION = 3
PENDING_FILE = "realms.pending.json"
PENDING_SCHEMA = "realms-pending/1"
# 清单里的结论。没写、或写了不认识的值，都按「还没看」处理。
PENDING_STATUS = ("pending", "realm", "alias", "ignore")


def load_realms(root, batches):
    """返回 (realms, families, excluded, power_history)。

    境界体系只来自 realms.json。没有它时体系为空：批次里的境界名不在这里凑成
    体系（各批只看十来章，凑出来的顺序不可信），而是由 collect_pending 收进清单。
    """
    spec = Path(root) / "realms.json"
    if not spec.exists():
        return [], [], [], {}
    raw = json.loads(spec.read_text(encoding="utf-8"))
    if not isinstance(raw, dict) or raw.get("schema_version") != SCHEMA_VERSION:
        raise SystemExit(
            f"{spec} 是旧格式，v3 不再读旧结构：\n"
            f'  python "<SKILL_DIR>/scripts/migrate_realms.py" --book "{root}"')
    realms = raw.get("realms") or []
    families = raw.get("families") or []
    fam_ids = {f.get("id") for f in families}
    # 结构契约：族存在、族内 (path, rank) 唯一。rank 不要求连续 ——
    # 边给不出先后时就是并列，编一个连续序号等于造假。
    seen_pos = {}
    for r in realms:
        rid, fam = r.get("id"), r.get("family")
        if fam not in fam_ids:
            raise SystemExit(f"{spec}：境界 {rid} 的 family {fam} 不存在")
        key = (fam, r.get("path") or "", r.get("rank"))
        if key in seen_pos:
            raise SystemExit(f"{spec}：{key} 被 {seen_pos[key]} 与 {rid} 同时占用")
        seen_pos[key] = rid

    # 用批次里的信息补 first_ch / desc（批次看到了更细的首现位置）
    seen = {norm(r.get("name", "")): r for r in realms}
    for _, b in batches:
        for r in b.get("realms", []):
            t = seen.get(norm(r.get("name", "")))
            if t is None:
                continue
            if not t.get("first_ch") and r.get("first_ch"):
                t["first_ch"] = r["first_ch"]
            if not t.get("desc") and r.get("desc"):
                t["desc"] = r["desc"]
    print(f"  境界体系 {len(realms)} 级 · {len(families)} 个可比域（来自 realms.json）")
    return realms, families, raw.get("excluded") or [], (raw.get("power_history") or {})


# ---------------------------------------------------------------- 待处理清单


def realm_index(realms):
    """返回 (id → 境界, 名字 → 境界)；名字含别名。"""
    by_id, by_name = {}, {}
    for r in realms:
        if r.get("id"):
            by_id[r["id"]] = r
        for n in [r.get("name"), *(r.get("aliases") or [])]:
            if n:
                by_name.setdefault(norm(n), r)
    return by_id, by_name


def find_realm(value, by_id, by_name):
    """`power_history.realm` 的值：是体系里的 id 或某个境界的名字时返回该境界。"""
    if not isinstance(value, str) or not value.strip():
        return None
    return by_id.get(value) or by_name.get(norm(value))


def collect_pending(batches, realms, excluded=()):
    """批次里不在体系里的境界名 → {名字: [出现位置…]}。

    两处来源：`power_history.realm` 里认不出的值；批次 `realms` 里体系没有的名字。
    体系的 excluded 里有的名字，扫描时已经判过不是境界，不再收集。
    """
    by_id, by_name = realm_index(realms)
    skip = {norm(e.get("name", "")) for e in excluded}
    found = {}

    def note(v):
        return isinstance(v, str) and v.strip() and not find_realm(v, by_id, by_name) \
            and norm(v) not in skip

    for name, b in batches:
        for e in b.get("entities") or []:
            for p in e.get("power_history") or []:
                v = p.get("realm") if isinstance(p, dict) else None
                if note(v):
                    found.setdefault(v.strip(), []).append(
                        {"entity": e.get("name") or e.get("id") or "", "ch": p.get("ch"),
                         "note": p.get("note") or "", "batch": name})
        for r in b.get("realms") or []:
            v = r.get("name") if isinstance(r, dict) else None
            if note(v):
                found.setdefault(v.strip(), []).append(
                    {"entity": "", "ch": r.get("first_ch"), "note": r.get("desc") or "",
                     "batch": name})
    return found


def read_pending(root):
    """读清单 → 条目数组。没有清单返回空数组；读不出来就停，不能带着坏文件重写。"""
    p = Path(root) / PENDING_FILE
    if not p.is_file():
        return []
    try:
        items = json.loads(p.read_text(encoding="utf-8"))["items"]
        if not isinstance(items, list) or not all(
                isinstance(it, dict) and it.get("name") for it in items):
            raise ValueError("items 应为数组，每个条目带 name")
    except (OSError, ValueError, KeyError, TypeError) as e:
        raise SystemExit(f"{p} 读不出来（{e}）。先修好或移走这个文件，再重跑 merge")
    return items


def merge_pending(existing, found):
    """把这次收集到的出现位置并进已有清单：`seen` 重算，其余字段（结论）原样保留。"""
    have = {it["name"]: it for it in existing}
    items = [{**it, "seen": found.get(name, [])} for name, it in have.items()]
    for name in sorted(set(found) - set(have)):
        items.append({"name": name, "status": "pending", "family": None, "rank": None,
                      "stages": [], "alias_of": None, "seen": found[name]})
    return {"schema": PENDING_SCHEMA, "items": items}


def write_pending(root, pending):
    """写清单。没有条目也没有旧文件时不建文件，免得没问题的书多出一个空文件。"""
    p = Path(root) / PENDING_FILE
    if pending["items"] or p.exists():
        p.write_text(json.dumps(pending, ensure_ascii=False, indent=2) + "\n",
                     encoding="utf-8")


def pending_status(item):
    st = (item or {}).get("status") or "pending"
    return st if st in PENDING_STATUS else "pending"


def apply_pending(ents, items, realms):
    """按清单里的结论处理各实体的 power_history，返回 (拿掉的条数, 没进体系的名字)。

    - 认得出的值统一写成境界 id（agent 写了名字也不要紧）；
    - 「是别名」改写到目标境界；
    - 「不是境界」或还没结论的条目不留在 atlas/ 里；标了「是境界」但名字还没进
      realms.json（没跑 synthesize）的，同样先不写。
    `waiting` 是这次扣下、而且结论还没生效的名字（已标「不是境界」的不算）。
    """
    by_id, by_name = realm_index(realms)
    items = {it["name"]: it for it in items}
    dropped, waiting = 0, set()
    for e in ents:
        kept = []
        for p in e.get("power_history") or []:
            r = find_realm(p.get("realm"), by_id, by_name)
            if r is not None:
                p["realm"] = r["id"]
                kept.append(p)
                continue
            name = p["realm"].strip() if isinstance(p.get("realm"), str) else ""
            it = items.get(name)
            if pending_status(it) == "alias":
                target = find_realm(it.get("alias_of"), by_id, by_name)
                if target is not None:
                    p["realm"] = target["id"]
                    kept.append(p)
                    continue
            if name and pending_status(it) != "ignore":
                waiting.add(name)
            dropped += 1
        e["power_history"] = kept
    return dropped, waiting


def apply_power_history(ents, id_map, realms, realm_ph):
    """realms.json 里的战力时间线是人工核过原文的，优先于批次模型结果。"""
    if not realm_ph:
        return 0
    by_id = {e["id"]: e for e in ents}
    applied = 0
    order = {r["id"]: r.get("rank", 99) for r in realms}
    ids = set(order)
    stages = {r["id"]: set(r.get("stages") or []) for r in realms}
    for old_id, timeline in realm_ph.items():
        target = by_id.get(id_map.get(old_id, old_id)) or by_id.get(old_id)
        if not target:
            print(f"  ⚠ realms.json 里的 {old_id} 在实体表中不存在，跳过")
            continue
        clean = []
        for p in timeline:
            if p.get("realm") not in ids:
                print(f"  ⚠ {target['name']}: 境界 {p.get('realm')} 不在体系中，跳过")
                continue
            if p.get("stage") and stages[p["realm"]] and p["stage"] not in stages[p["realm"]]:
                print(f"  ⚠ {target['name']}: 小阶段 {p['stage']} 不属于 {p['realm']}，跳过")
                continue
            clean.append({k: v for k, v in p.items() if k in ("ch", "realm", "stage", "note")})
        # realms.json 只覆盖它分析过的章段（可能早于数据实际章数），批次里
        # 更晚的节点要保留：按 (ch, realm, stage) 去重合并，realms.json 的人工节点优先。
        # 键里带 stage：同章同境界换了小阶段是两条事实，不是重复。
        merged = {}
        for p in (target.get("power_history") or []):
            if isinstance(p.get("ch"), int):
                merged[(p["ch"], p.get("realm"), p.get("stage"))] = p
        for p in clean:
            merged[(p["ch"], p.get("realm"), p.get("stage"))] = p
        target["power_history"] = [merged[k] for k in
                                   sorted(merged, key=lambda x: x[0])]
        applied += 1
    print(f"  战力时间线 {applied} 人（来自 realms.json）")
    return applied


def order_power_history(ents, realms):
    """时间线按章排；同章的多条按境界层次、再按小阶段的先后排。

    条目只记到章，章内谁先谁后没有数据可查。统一按修为从低到高排，输出才稳定，
    「境界低于前一次记录」也不会把同章换阶段误报成跌境。
    """
    fam = {r["id"]: r.get("family") or "" for r in realms}
    rank = {r["id"]: r.get("rank") or 0 for r in realms}
    stage_at = {r["id"]: {s: i for i, s in enumerate(r.get("stages") or [])}
                for r in realms}

    def key(p):
        rid = p.get("realm")
        # 没写小阶段的排在该境界的具名小阶段之前
        return (p["ch"], fam.get(rid, ""), rank.get(rid, 0),
                stage_at.get(rid, {}).get(p.get("stage"), -1))

    for e in ents:
        e["power_history"] = sorted(e.get("power_history") or [], key=key)


def view_index(families, realms):
    """展示序号：族按 first_ch，族内按 rank → path → name。

    这只是「排在页面上第几格」，与语义无关，裁剪后可以随便重排；
    ``realms[].rank`` 才是原文事实，任何环节都不许改它。
    """
    fam_seq = {}
    for i, f in enumerate(sorted(
            families,
            key=lambda f: (f.get("first_ch") is None, f.get("first_ch") or 0,
                           f.get("id") or "")), 1):
        fam_seq[f.get("id")] = i
    ordered = sorted(realms, key=lambda r: (fam_seq.get(r.get("family"), 99),
                                            r.get("rank") or 0,
                                            r.get("path") or "",
                                            r.get("name") or ""))
    return {r.get("id"): {"order": i,
                          "family_seq": fam_seq.get(r.get("family"), 0),
                          "path_seq": 0}
            for i, r in enumerate(ordered, 1) if r.get("id")}
