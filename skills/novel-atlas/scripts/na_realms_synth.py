# 由 scripts/sync_skills.py 从 scripts/novel_atlas/realms/synth.py 生成，请勿手改。
"""权威文件合成：scan 层 + 人工 overrides + 待处理清单 → realms.json。"""

import hashlib

from ..merge.realms import PENDING_FILE
from .frames import SCHEMA_VERSION


def realm_id(name):
    """id 不透明、与 rank 解耦；改名即新条目（改名请改用 aliases）。

    8 位 = 32 bit：单本两千级境界的碰撞概率约 0.05%。真撞了由
    ``synthesize`` 里的后缀兜底处理，不指望概率本身够小。
    """
    return "r_" + hashlib.sha1(name.encode("utf-8")).hexdigest()[:8]


def index_overrides(ov):
    """overrides 以 name 为键；aliases 也建索引。"""
    idx, fam_idx = {}, {}
    for item in (ov or {}).get("realms") or []:
        for key in [item.get("name"), *(item.get("aliases") or [])]:
            if key:
                idx.setdefault(key, item)
    for item in (ov or {}).get("families") or []:
        if item.get("name"):
            fam_idx[item["name"]] = item
    return idx, fam_idx


def pending_adds(items):
    """清单里标为「是境界」的条目，转成与 overrides 的 add 相同的形状。

    分批抽取时才发现、扫描里没有的境界：agent 复核后在清单里写下族与层次，
    这里把它们当成人已确认的条目并入。没写层次的没法定位，直接指出是哪一条。
    """
    out = []
    for it in items or []:
        if it.get("status") != "realm" or not it.get("name"):
            continue
        rank = it.get("rank")
        if not isinstance(rank, int) or isinstance(rank, bool):
            raise SystemExit(f"{PENDING_FILE}：「{it['name']}」标为 realm，但没写 rank"
                             "（族内层次的整数）。补上后重跑 synthesize")
        chs = [s.get("ch") for s in it.get("seen") or [] if isinstance(s.get("ch"), int)]
        out.append({"name": it["name"], "action": "add",
                    "family": it.get("family") or "默认", "rank": rank,
                    "stages": list(it.get("stages") or []),
                    "first_ch": min(chs) if chs else None,
                    "evidence": {"coordinate": f"ch{min(chs)}"} if chs else {},
                    "origin": "manual", "verified": False})
    return out


def synthesize(scan, ov, pending=None):
    """权威 = scan 全量 − exclude + overrides 新增 + 清单里确认的境界 + overrides 覆盖
    + overrides 的记忆线。"""
    ov = ov or {}
    idx, fam_idx = index_overrides(ov)
    # 同名条目以 overrides 为准：它是更明确的结论（例如把它排除了）
    for patch in pending_adds(pending):
        idx.setdefault(patch["name"], patch)
    out_fams, fam_by_name = [], {}
    id_owner = {}

    def alloc_id(name, preferred=None):
        """同一个名字永远得到同一个 id；两个不同名字算出同一 id 时加后缀。"""
        base = preferred or realm_id(name)
        rid, n = base, 2
        while rid in id_owner and id_owner[rid] != name:
            rid = f"{base}_{n}"
            n += 1
        id_owner[rid] = name
        return rid

    def ensure_family(name, patch=None, first_ch=None, evidence=None, kind=None):
        fam = fam_by_name.get(name)
        if fam is None:
            fam = {"id": f"fam_{len(out_fams) + 1:02d}", "name": name,
                   "power_kind": (patch or {}).get("power_kind") or kind or "realm",
                   "first_ch": first_ch,
                   "desc": (patch or {}).get("desc", ""),
                   "verified": bool((patch or {}).get("verified", False)),
                   "evidence": evidence}
            out_fams.append(fam)
            fam_by_name[name] = fam
        return fam

    for f in scan.get("families") or []:
        patch = fam_idx.get(f["name"])
        fam = ensure_family(f["name"], patch, f.get("first_ch"), f.get("evidence"),
                            f.get("power_kind"))
        if patch:
            if patch.get("power_kind"):
                fam["power_kind"] = patch["power_kind"]
            if patch.get("desc"):
                fam["desc"] = patch["desc"]
            if "verified" in patch:
                fam["verified"] = bool(patch["verified"])
    for name, patch in fam_idx.items():
        if patch.get("action") == "add" and name not in fam_by_name:
            ensure_family(name, patch)

    out_realms, seen = [], set()
    for r in scan.get("realms") or []:
        patch = idx.get(r["name"])
        if patch and patch.get("action") == "exclude":
            continue
        fam_name = (patch or {}).get("family") or r["family_name"]
        fam = ensure_family(fam_name, fam_idx.get(fam_name))
        item = {
            "id": alloc_id(r["name"], (patch or {}).get("id")),
            "family": fam["id"],
            "path": (patch or {}).get("path", r.get("path")),
            "name": r["name"],
            "rank": int((patch or {}).get("rank", r["rank"])),
            "stages": list((patch or {}).get("stages", r.get("stages") or [])),
            "first_ch": r.get("first_ch"),
            "desc": (patch or {}).get("desc", r.get("desc", "")),
            "aliases": list((patch or {}).get("aliases", r.get("aliases") or [])),
            "origin": r["origin"],
            "confidence": r["confidence"],
            "verified": bool((patch or {}).get("verified", r.get("verified", False))),
            "conflicts": r.get("conflicts") or [],
            "evidence": r.get("evidence") or {},
        }
        out_realms.append(item)
        seen.add(item["name"])

    # overrides 新增：scan 没提到、但人已确认存在的境界（迁移的 accept 也走这条路，
    # 否则重扫一次就会把迁移结论抹掉）
    for name, patch in idx.items():
        if patch.get("action") not in ("add", "accept") or name in seen:
            continue
        fam_name = patch.get("family") or "默认"
        fam = ensure_family(fam_name, fam_idx.get(fam_name))
        out_realms.append({
            "id": alloc_id(name, patch.get("id")), "family": fam["id"],
            "path": patch.get("path"), "name": patch.get("name") or name,
            "rank": int(patch.get("rank", 1)),
            "stages": list(patch.get("stages") or []),
            "first_ch": patch.get("first_ch"), "desc": patch.get("desc", ""),
            "aliases": list(patch.get("aliases") or []),
            # 迁移产物由 migrate_realms.py 显式写 origin:"migrated"；这里只给
            # 手写 overrides 兜底，不能把人工 accept 误标成迁移结论（bug #46）。
            "origin": patch.get("origin") or "manual",
            "confidence": 1.0,
            "verified": bool(patch.get("verified", True)),
            "conflicts": [], "evidence": patch.get("evidence") or {},
        })
        seen.add(name)

    excluded, seen_ex = [], set()
    for e in (scan.get("excluded") or []) + (ov.get("excluded") or []):
        patch = idx.get(e["name"])
        if patch and patch.get("action") == "accept":
            continue
        if e["name"] in seen_ex:
            continue
        seen_ex.add(e["name"])
        excluded.append({"name": e["name"], "kind": e.get("kind", "noise"),
                         "reason": e.get("reason", ""),
                         "origin": e.get("origin", "suffix"),
                         "evidence": e.get("evidence") or {}})

    # 空族不写；族 id 重排保持 fam_01 起连续
    used = {r["family"] for r in out_realms}
    out_fams = [f for f in out_fams if f["id"] in used]
    remap = {f["id"]: f"fam_{i:02d}" for i, f in enumerate(out_fams, 1)}
    for f in out_fams:
        f["id"] = remap[f["id"]]
    for r in out_realms:
        r["family"] = remap[r["family"]]
    out_realms.sort(key=lambda r: (r["family"], r["rank"], r["name"]))

    return {
        "schema_version": SCHEMA_VERSION,
        "meta": scan.get("meta") or {},
        "families": out_fams,
        "realms": out_realms,
        "excluded": excluded,
        "power_history": ov.get("power_history") or {},
    }
