# 由 scripts/sync_skills.py 从 scripts/novel_atlas/merge/record.py 生成，请勿手改。
"""单条实体的合并：字段吸收、时间线排序、簇内主记录与输出记录。"""

import re
from collections import Counter

from ..names import is_generic_alias, norm
from .frequency import freq_count

# desc 里出现这些自述词时仍可能是别名占位桶；不含则视为独立记载（保守）。
ALIAS_BUCKET_DESC_RE = re.compile(r"化名|外号|绰号|别名|假名|代号|小名|乳名|自称|人称")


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
    非空 desc / attrs / last_ch / 当前所属覆盖旧值；`takeover=False`：别名并簇时
    吸收其它簇成员，只补主记录缺失的字段，不拿别名/马甲的身份覆盖主记录。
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
    if e.get("important") is True:
        # 重要度取并集：同一实体任一批标了 true 就是重要，后面的漏标 / false 不抹掉。
        cur["important"] = True
    if e.get("parent") and not cur.get("parent"):
        cur["parent"] = e["parent"]
    cur.setdefault("_groups", Counter())[e.get("group") or "其他"] += 1
    _g = (e.get("group") or "").strip()
    if takeover and _g and _g != "其他":
        # 后出现的批次更接近「当前所属」；别名的马甲身份不改主记录的当前所属。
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


def _record_refs(rec):
    refs = {rec.get("id")} | set(rec.get("_ids") or set())
    refs |= {norm(rec.get("name") or "")}
    refs |= {norm(a) for a in rec.get("aliases") or [] if isinstance(a, str)}
    return {x for x in refs if x}


def has_independent_record(rec, relation_refs=None):
    """目标记录是否有独立记载，而非纯别名占位桶（替代 desc 点名判定）。

    有 attrs / power_history / lore / collection、或 desc 非空且不含别名桶自述词
    （化名/外号/绰号等）、或是关系端点 → 独立人物；否则只是纯称呼占位桶，
    还须通过共现与全文提及频次检查才允许自动并簇。
    """
    if rec.get("attrs") or rec.get("power_history") or rec.get("lore") or rec.get("collection"):
        return True
    desc = (rec.get("desc") or "").strip()
    if desc and not ALIAS_BUCKET_DESC_RE.search(desc):
        return True
    if relation_refs and (_record_refs(rec) & relation_refs):
        return True
    return False


def _placeholder_primary(name):
    """正名是两字以上的泛称（占位称呼）时选主记录要让它靠后。

    `is_generic_alias` 对单字名也返回 True——那是别名并簇的保守口径（短名当
    别名太易撞），单字作正名（主角单字名）不是占位称呼，不降级。
    """
    n = norm(name or "")
    return len(n) >= 2 and is_generic_alias(n)


def pick_head(pool, members, canonical, name_freqs=None):
    """主记录：非泛称正名优先 > 全文提及频次高 > 首现章早 > 批次靠前。

    簇内全是泛称正名（或全是非泛称）时第一键打平，退化为原规则。
    `name_freqs` 缺省时退回批次摘要命中数 `_freq` 兜底；merge_overrides.json 可覆盖。
    """
    def rank(i):
        rec = pool[i]
        gen = 1 if _placeholder_primary(rec.get("name")) else 0
        fc = rec.get("first_ch")
        fc_key = fc if isinstance(fc, int) else 10 ** 9
        if name_freqs is not None:
            return (gen, -freq_count(name_freqs, rec.get("name")), fc_key, i)
        return (gen, -rec.get("_freq", 0), fc_key, i)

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
    """簇内**不同正名**成员各自的修为值：absorb 会就地改 head 的 attrs，之后再读拿不到原值。

    同名记录是同一实体跨批次的复写，修为不同只是正常进阶，不算并存冲突；
    只有跨正名并簇（别名/马甲）才可能是并错了人。
    """
    realm_vals = {}
    if len(members) > 1:
        if len({norm(pool[m].get("name") or "") for m in members}) < 2:
            return realm_vals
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
    head_name = norm(head.get("name") or "")
    for i in members:
        rec = pool[i]
        head["_groups"].update(rec.get("_groups") or Counter())
        head["_ids"].update(rec.get("_ids") or set())
        head["_sources"].update(rec.get("_sources") or set())
        if i != head_i:
            # 同名记录是同一实体在不同批次的复写：排在主记录之后的批次更接近
            # 当前状态，覆盖 desc/attrs/last_ch/当前所属；更早的同名记录与别名
            # 马甲成员只补缺，不覆盖主记录身份；频率在最后统一回写。
            same_name = norm(rec.get("name") or "") == head_name
            absorb(head, rec, "", takeover=same_name and i > head_i)
    # group 表示「当前所属」：取主记录及后续同名批次累计到的最后一次 group，
    # 避免被并进来的别名实体（如「韩家老祖」的 group=韩家）覆盖；
    # 都没有时退回频次最高（角色早期阵营往往出现次数最多）。
    head["group"] = head.get("_last_group") \
        or head["_groups"].most_common(1)[0][0]
    head.pop("_last_group", None)
    # 被合并掉的正名也要能搜到：全部成员正名 + 别名一起进 aliases。
    all_names = [pool[m].get("name") for m in members]
    all_names += [a for m in members for a in (pool[m].get("aliases") or [])]
    head["aliases"] = [a for a in dict.fromkeys(
        x for x in all_names if x and norm(x) != norm(head["name"]))]
    head["power_history"] = sort_history(head.get("power_history", []))
    # 输出端只在为真时保留 important（省略等价 false），老书与全 false 的书产物不变。
    if head.get("important") is not True:
        head.pop("important", None)
    return head
