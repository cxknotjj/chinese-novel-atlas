"""境界体系：读取权威 realms.json（v3）与人工核过的战力时间线。

v3 起权威文件分三层：``realms.scan.json``（机器）/ ``realms.overrides.json``（人工）
/ ``realms.json``（合成）。这里只读合成后的权威文件，不再接受旧结构。
"""

import json
from pathlib import Path

from ..names import norm

SCHEMA_VERSION = 3


def load_realms(root, batches):
    """返回 (realms, families, excluded, power_history)。"""
    spec = Path(root) / "realms.json"
    if spec.exists():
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

    # 没有权威文件：批次各自编号，冲突必然发生
    seen, collected = set(), []
    for _, b in batches:
        for r in b.get("realms", []):
            key = norm(r.get("name", ""))
            if key and key not in seen:
                seen.add(key)
                collected.append(dict(r))
    if len(collected) < 2:
        if collected:
            print("  ⚠ 只抽到 1 个境界，无法构成有序体系，realms 留空。"
                  "请在分批抽取前跑 scripts/realms.py --book <书目录> write "
                  "生成 realms.json，再重跑 merge")
        return [], [], [], {}
    orders = sorted({r.get("order") for r in collected})
    if len(orders) != len(collected):
        print("  ⚠ 批次间 order 冲突，realms 留空。请跑 scripts/realms.py --book <书目录> write "
              "生成权威 realms.json，再重跑 merge")
        return [], [], [], {}
    collected.sort(key=lambda x: x.get("order", 99))
    # 批次并集没有可比域信息：全部并进一个族，rank 沿用批次 order。
    fam = {"id": "fam_01", "name": "默认", "power_kind": "realm", "first_ch": None,
           "desc": "", "verified": False, "evidence": None}
    for n, r in enumerate(collected, 1):
        r["family"] = fam["id"]
        r["rank"] = int(r.get("order") or n)
        r["verified"] = False
    return collected, [fam], [], {}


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
        # 更晚的节点要保留：按 (ch, realm) 去重合并，realms.json 的人工节点优先。
        merged = {}
        for p in (target.get("power_history") or []):
            if isinstance(p.get("ch"), int):
                merged[(p["ch"], p.get("realm"))] = p
        for p in clean:
            merged[(p["ch"], p.get("realm"))] = p
        target["power_history"] = [merged[k] for k in
                                   sorted(merged, key=lambda x: x[0])]
        applied += 1
    print(f"  战力时间线 {applied} 人（来自 realms.json）")
    return applied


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
