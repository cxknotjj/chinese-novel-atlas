# 由 scripts/sync_skills.py 从 scripts/novel_atlas/merge/record.py 生成，请勿手改。
"""单条实体的合并：字段吸收、时间线排序、簇内主记录与输出记录。"""

from collections import Counter

from ..names import norm


def new_record(e, source=""):
    rec = dict(e)
    rec.setdefault("parent", None)
    rec.setdefault("attrs", {})
    rec.setdefault("power_history", [])
    rec.setdefault("aliases", [])
    rec.setdefault("_freq", 0)
    rec["_groups"] = Counter([e.get("group") or "其他"])
    rec["_last_group"] = (e.get("group") or "").strip() or None
    if rec["_last_group"] == "其他":
        rec["_last_group"] = None
    rec["_ids"] = {e.get("id")} - {None}
    rec["_sources"] = {source} - {""}
    return rec


def absorb(cur, e, source="", takeover=True):
    """把 e 的信息补进 cur。

    `takeover=True`：同一个实体在不同批次的记录，后出现的批次更接近当前状态，
    非空 desc / attrs / last_ch 覆盖旧值；`takeover=False`：别名并簇时吸收
    其它簇成员，只补主记录缺失的字段，不拿别名/马甲的身份覆盖主记录。
    """
    e_desc = e.get("desc") or ""
    if takeover:
        if e_desc:
            cur["desc"] = e_desc
    elif e_desc and not cur.get("desc"):
        cur["desc"] = e_desc
    cur["aliases"] = list(dict.fromkeys(
        (cur.get("aliases") or []) + (e.get("aliases") or [])))
    fc = e.get("first_ch")
    if isinstance(fc, int) and (cur.get("first_ch") is None or fc < cur["first_ch"]):
        cur["first_ch"] = fc
    if takeover:
        # last_ch：只要后续批次仍认为“未退场”（null），就清掉早批次的误判退场章
        if e.get("last_ch") is None:
            cur["last_ch"] = None
        elif cur.get("last_ch") is not None:
            cur["last_ch"] = max(cur["last_ch"], e["last_ch"])
        else:
            cur["last_ch"] = e["last_ch"]
        lc = e.get("last_ch")
        if isinstance(lc, int) and (cur.get("last_ch") is None or lc > cur["last_ch"]):
            cur["last_ch"] = lc
    if e.get("attrs"):
        if takeover:
            cur.setdefault("attrs", {}).update(e["attrs"])
        else:
            attrs = cur.setdefault("attrs", {})
            for k, v in e["attrs"].items():
                attrs.setdefault(k, v)
    if isinstance(e.get("desc_by_ch"), dict) and e["desc_by_ch"]:
        cur.setdefault("desc_by_ch", {}).update(e["desc_by_ch"])
    if e.get("collection"):
        cur_cols = cur.get("collection")
        if not isinstance(cur_cols, list):
            cur_cols = []
        merged_cols = list(cur_cols)
        for cid in e["collection"]:
            if cid not in merged_cols:
                merged_cols.append(cid)
        cur["collection"] = merged_cols
    for p in (e.get("power_history") or []):
        if isinstance(p.get("ch"), int) and p not in cur.setdefault("power_history", []):
            cur["power_history"].append(p)
    if e.get("parent") and not cur.get("parent"):
        cur["parent"] = e["parent"]
    cur.setdefault("_groups", Counter())[e.get("group") or "其他"] += 1
    _g = (e.get("group") or "").strip()
    if _g and _g != "其他":
        # 后出现的批次更接近「当前所属」；absorb 按批次顺序调用。
        cur["_last_group"] = _g
    cur["_freq"] = cur.get("_freq", 0) + e.get("_freq", 0)
    cur.setdefault("_ids", set()).update({e.get("id")} - {None})
    cur.setdefault("_sources", set()).update(e.get("_sources") or set())
    cur.setdefault("_sources", set()).update({source} - {""})


def sort_history(hist):
    """时间线去重 + 按章排序。

    同一章在相邻批次里常被各记一次（同一实体、同一境界，只有备注详略不同）。
    合并后 ``validate`` 的「章号严格递增」会把这些当错报出来，而它们不是数据
    错误，是窗口重叠的产物。按 (ch, realm, stage) 合并，保留备注最长的那条 ——
    备注长的信息多，且不改变境界事实。
    """
    out = {}
    for p in hist:
        if not isinstance(p, dict) or not isinstance(p.get("ch"), int):
            continue
        key = (p["ch"], p.get("realm"), p.get("stage"))
        old = out.get(key)
        if old is None or len(p.get("note") or "") > len(old.get("note") or ""):
            out[key] = p
    return sorted(out.values(), key=lambda x: x["ch"])


def looks_like_alias_bucket(rec, owner_name):
    """目标记录只是"别名桶"、还是另有独立记载的人物？

    别名恰好等于别人正名时，两种可能：同一人（主角绰号 = 外人眼中的主角），
    或两个人（杜东、紫灵仙子）。宁可少并，不可错并，因此：
    - 目标没有独立简介 → 视为别名桶，沿用旧的自动并簇；
    - 目标简介里点名了 owner → "别人眼中的 X"这类，仍按别名桶处理；
    - 其余一律当独立人物，交给 merge_overrides.json 的 merge 白名单裁决。
    """
    desc = norm(rec.get("desc") or "")
    if not desc:
        return True
    own = norm(owner_name or "")
    return bool(own) and own in desc


def pick_head(pool, members, canonical):
    """主记录：出现频次 > 首现章早 > 批次靠前；merge_overrides.json 可覆盖。"""
    def rank(i):
        rec = pool[i]
        fc = rec.get("first_ch")
        return (-rec.get("_freq", 0), fc if isinstance(fc, int) else 10 ** 9, i)

    head_i = min(members, key=rank)
    for cluster_id, wanted in (canonical or {}).items():
        cluster_ids = {pool[m].get("id") for m in members}
        cluster_ids |= {x for m in members for x in (pool[m].get("_ids") or set())}
        if cluster_id in cluster_ids or wanted in cluster_ids:
            hit = next((m for m in members if pool[m].get("id") == wanted), None)
            if hit is not None:
                head_i = hit
    return head_i


def collect_realm_vals(pool, members):
    """簇内各成员自己的修为值：absorb 会就地改 head 的 attrs，之后再读拿不到原值。"""
    realm_vals = {}
    if len(members) > 1:
        for m in members:
            rv = ((pool[m].get("attrs") or {}).get("修为") or "").strip()
            if rv:
                realm_vals.setdefault(norm(rv), set()).add(pool[m].get("name"))
    return realm_vals


def build_head(pool, members, head_i):
    """把簇内成员合成一条输出记录（不含最终 id 与内部临时字段的清理）。"""
    head = dict(pool[head_i])
    head["_freq"] = sum(pool[m].get("_freq", 0) for m in members)
    head["_groups"] = Counter()
    head["_ids"] = set()
    head["_sources"] = set()
    for i in members:
        rec = pool[i]
        head["_groups"].update(rec.get("_groups") or Counter())
        head["_ids"].update(rec.get("_ids") or set())
        head["_sources"].update(rec.get("_sources") or set())
        if i != head_i:
            # absorb 只补字段，不覆盖主记录身份；频率在最后统一回写。
            absorb(head, rec, "", takeover=False)
    # group 表示「当前所属」：取主记录在构建阶段累计到的最后一次 group，
    # 避免被并进来的别名实体（如「韩家老祖」的 group=韩家）覆盖；
    # 都没有时退回频次最高（角色早期阵营往往出现次数最多）。
    head["group"] = pool[head_i].get("_last_group") \
        or head["_groups"].most_common(1)[0][0]
    head.pop("_last_group", None)
    # 被合并掉的正名也要能搜到：全部成员正名 + 别名一起进 aliases。
    all_names = [pool[m].get("name") for m in members]
    all_names += [a for m in members for a in (pool[m].get("aliases") or [])]
    head["aliases"] = [a for a in dict.fromkeys(
        x for x in all_names if x and norm(x) != norm(head["name"]))]
    head["power_history"] = sort_history(head.get("power_history", []))
    return head
