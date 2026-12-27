# 由 scripts/sync_skills.py 从 scripts/novel_atlas/merge/cluster.py 生成，请勿手改。
"""实体的分簇：按 (正名, 类型) 先并，再按别名做 union-find 并簇。

并簇的边界都收在这里：同名同类型视为同一实体、`X氏` 泛名按 group 分开、
共享别名的实体并簇、别名恰是别人正名时按独立记载/共现/全文提及频次判定、
同批同现过的簇不再并。
"""

from collections import Counter

from ..names import GENERIC_NAME_RE, entity_id, is_generic_alias, norm
from .frequency import freq_chapters, freq_count
from .record import absorb, has_independent_record, new_record

# 别名桶自动并簇要求：目标正名全文提及频次明显低于 owner 主名（< 1/10）。
ALIAS_BUCKET_MAX_FREQ_RATIO = 0.1


def build_pool(batches):
    """第一级：按 (正名, 类型) 归并。返回 (pool, name_merges)。"""
    pool, index = [], {}
    name_merges = []
    for source, b in batches:
        hints = set()
        for r in b.get("relations", []):
            hints.add(r.get("s"))
            hints.add(r.get("t"))
        summary_hits = Counter()
        for ch in b.get("chapters", []):
            text = ch.get("summary") or ""
            for e in b.get("entities", []):
                for n in [e.get("name")] + list(e.get("aliases") or []):
                    if n and len(n) >= 2 and n in text:
                        summary_hits[e.get("id")] += 1
        for e in b.get("entities", []):
            name = norm(e.get("name", ""))
            if not name:
                continue
            e = dict(e)
            # 新实体可以不写 id：按 name + type 派生，同一实体在同一本书里
            # 永远得到同一个 id，不必依赖抽取端的记忆或运气。
            if not e.get("id"):
                e["id"] = entity_id(e.get("name"), e.get("type"))
            e["_freq"] = summary_hits.get(e.get("id"), 0) + (1 if e.get("id") in hints else 0)
            key = (name, e.get("type") or "character")
            if key in index:
                cur = pool[index[key]]
                if GENERIC_NAME_RE.match(name) and (e.get("group") or "") != (cur.get("group") or ""):
                    pool.append(new_record(e, source))       # 同名的“李氏”分属两府，各留各的
                    index[key] = len(pool) - 1
                    continue
                name_merges.append({
                    "name": e.get("name"), "type": e.get("type"),
                    "kept_id": cur.get("id"), "merged_id": e.get("id"),
                    "source": source
                })
                absorb(cur, e, source)
            else:
                index[key] = len(pool)
                pool.append(new_record(e, source))
    return pool, name_merges


class UnionFind:
    """簇的并查集：split 黑名单与「同批同现」都在 union 里拦。"""

    def __init__(self, pool, split):
        self.pool = pool
        self.split = split
        self.parent = list(range(len(pool)))
        # 同一批次里同时出场的两个 id 一定是两个人：别名并簇若把这两个簇连起来，
        # 说明这个别名在两人之间共用（父子同姓、同门同称谓……），宁可少并。
        self.sources = [set(e.get("_sources") or set()) for e in pool]
        self.ids = [{e.get("id")} - {None} | set(e.get("_ids") or set()) for e in pool]
        self.cooccur_blocks = 0
        self.id_to_idx = {}
        for i, e in enumerate(pool):
            for ident in (e.get("id"), *(e.get("_ids") or set())):
                if ident:
                    self.id_to_idx[ident] = i

    def find(self, x):
        while self.parent[x] != x:
            self.parent[x] = self.parent[self.parent[x]]
            x = self.parent[x]
        return x

    def union(self, a, b, force=False):
        ra, rb = self.find(a), self.find(b)
        if ra == rb:
            return False
        ids_a, ids_b = self.ids[ra], self.ids[rb]
        if any(x in self.split.get(y, set()) or y in self.split.get(x, set())
               for x in ids_a for y in ids_b):
            return False
        if not force and self.sources[ra] & self.sources[rb]:
            self.cooccur_blocks += 1
            return False
        root = min(ra, rb)
        self.parent[max(ra, rb)] = root
        self.sources[root] = self.sources[ra] | self.sources[rb]
        self.ids[root] = ids_a | ids_b
        return True

    def apply_merge_pairs(self, pairs):
        for pair in pairs:
            if pair[0] in self.id_to_idx and pair[1] in self.id_to_idx:
                self.union(self.id_to_idx[pair[0]], self.id_to_idx[pair[1]], force=True)

    def groups(self):
        clusters = {}
        for i in range(len(self.pool)):
            clusters.setdefault(self.find(i), []).append(i)
        return clusters


def _split_blocked(uf, a, b):
    ids_a, ids_b = uf.ids[uf.find(a)], uf.ids[uf.find(b)]
    return any(x in uf.split.get(y, set()) or y in uf.split.get(x, set())
               for x in ids_a for y in ids_b)


def _pair_whitelisted(merge_pairs, uf, a, b):
    if not merge_pairs:
        return False
    ids_a, ids_b = uf.ids[uf.find(a)], uf.ids[uf.find(b)]
    return any(
        (pair[0] in ids_a and pair[1] in ids_b)
        or (pair[0] in ids_b and pair[1] in ids_a)
        for pair in merge_pairs
    )


def _canonical_evidence(uf, owner_idx, target_idx, name_freqs, relation_refs):
    """owner 的别名恰是 target 正名时能否自动并簇；返回 (allowed, reason)。"""
    if _split_blocked(uf, owner_idx, target_idx):
        return False, "cooccur"
    if uf.sources[uf.find(owner_idx)] & uf.sources[uf.find(target_idx)]:
        return False, "cooccur"
    if has_independent_record(uf.pool[target_idx], relation_refs):
        return False, "independent"
    if name_freqs is None:
        return False, "not_bucket"
    owner_mentions = freq_count(name_freqs, uf.pool[owner_idx].get("name"))
    target_mentions = freq_count(name_freqs, uf.pool[target_idx].get("name"))
    if owner_mentions <= 0:
        return False, "not_bucket"
    if target_mentions >= owner_mentions * ALIAS_BUCKET_MAX_FREQ_RATIO:
        return False, "frequency_ratio"
    return True, None


def alias_stage(uf, merge_pairs, name_freqs=None, relation_refs=None):
    """第二级：按别名并簇。返回 (merged_alias, alias_merges, alias_conflicts)。"""
    pool = uf.pool
    name_to_idx = {}
    for i, e in enumerate(pool):
        name_to_idx.setdefault(norm(e.get("name", "")), i)

    alias_owner = {}   # 别名 → {可能指向的实体下标}
    for i, e in enumerate(pool):
        for a in e.get("aliases") or []:
            an = norm(a)
            if is_generic_alias(an):
                continue
            alias_owner.setdefault(an, set()).add(i)

    merged_alias = 0
    alias_merges = []
    pending_conflicts = []  # (owner_idx, target_idx, conflict_dict)
    whitelisted_logged = set()

    def merge_entry(alias, merged_rec, target_rec, reason):
        return {
            "alias": alias,
            "merged_name": merged_rec.get("name"),
            "merged_id": merged_rec.get("id"),
            "target_name": target_rec.get("name"),
            "target_id": target_rec.get("id"),
            "reason": reason,
        }

    def record_conflict(alias, owner_idx, target_idx, reason):
        owner, target = pool[owner_idx], pool[target_idx]
        conflict = {
            "alias": alias,
            "owner_id": owner.get("id"),
            "owner_name": owner.get("name"),
            "owner_first_ch": owner.get("first_ch"),
            "target_id": target.get("id"),
            "target_name": target.get("name"),
            "target_first_ch": target.get("first_ch"),
            "reason": reason,
        }
        if name_freqs is not None:
            conflict["owner_mentions"] = freq_count(name_freqs, owner.get("name"))
            conflict["target_mentions"] = freq_count(name_freqs, target.get("name"))
            co = (freq_chapters(name_freqs, owner.get("name"))
                  & freq_chapters(name_freqs, target.get("name")))
            if co:
                conflict["cooccur_chapters"] = sorted(co)
        pending_conflicts.append((owner_idx, target_idx, conflict))

    for an, owners in alias_owner.items():
        target = name_to_idx.get(an)
        members = sorted(owners)
        third_party = target is not None and target not in owners

        # 别名↔别名：共用非通用别名的实体并簇。若该别名同时是第三方正名，
        # 双方都要先通过正名冲突检查（独立记载 / 共现 / 频次悬殊），不能借
        # 别名↔别名分支绕开冲突。
        if len(members) > 1:
            base = members[0]
            for other in members[1:]:
                if uf.find(base) == uf.find(other):
                    continue
                if third_party:
                    ok_base = (uf.find(base) == uf.find(target)
                               or _canonical_evidence(uf, base, target,
                                                      name_freqs, relation_refs)[0])
                    ok_other = (uf.find(other) == uf.find(target)
                                or _canonical_evidence(uf, other, target,
                                                       name_freqs, relation_refs)[0])
                    if not (ok_base and ok_other):
                        continue
                if uf.union(base, other):
                    alias_merges.append(merge_entry(an, pool[other], pool[base],
                                                    "shared_alias"))
                    merged_alias += 1

        if target is None or target in owners:
            continue

        # 别名恰好是另一个实体的正名：逐成员簇与正名目标两两检查，不只查第一个
        # owner；是否并簇看白名单、共现/split、独立记载与全文提及频次。
        seen_roots = set()
        for i in members:
            if uf.find(i) == uf.find(target):
                if _pair_whitelisted(merge_pairs, uf, i, target):
                    key = (an, uf.find(i))
                    if key not in whitelisted_logged:
                        whitelisted_logged.add(key)
                        alias_merges.append(merge_entry(an, pool[i], pool[target],
                                                        "whitelist"))
                        merged_alias += 1
                continue
            root_i = uf.find(i)
            if root_i in seen_roots:
                continue
            seen_roots.add(root_i)
            if _pair_whitelisted(merge_pairs, uf, i, target):
                if uf.union(i, target, force=True):
                    alias_merges.append(merge_entry(an, pool[i], pool[target],
                                                    "whitelist"))
                    merged_alias += 1
                continue
            allowed, reason = _canonical_evidence(uf, i, target, name_freqs,
                                                  relation_refs)
            if not allowed:
                record_conflict(an, i, target, reason)
                continue
            if uf.union(i, target):
                alias_merges.append(merge_entry(an, pool[i], pool[target],
                                                "alias_bucket_evidence"))
                merged_alias += 1
            else:
                record_conflict(an, i, target, "cooccur")

    alias_conflicts = [c for i, t, c in pending_conflicts
                       if uf.find(i) != uf.find(t)]
    return merged_alias, alias_merges, alias_conflicts


def split_failures(uf, raw_split):
    """split 是「别把这两个并在一起」，但它拦不住构建阶段的同名合并，也可能被
    间接路径绕开。这里按最终分簇复查一遍：还在一起就明确报出来。

    入参是 merge_overrides.json 里原始的 `split`（单向写法），不是双向表——
    否则同一对会被从两头各查一次，报成两条。
    """
    failed = []
    pool = uf.pool
    for one, others in (raw_split or {}).items():
        i = uf.id_to_idx.get(one)
        if i is None:
            continue
        for other in others:
            j = uf.id_to_idx.get(other)
            if j is None or uf.find(i) != uf.find(j):
                continue
            same_name = norm(pool[i].get("name")) == norm(pool[j].get("name"))
            failed.append({
                "pair": [one, other],
                "name": pool[i].get("name"),
                "reason": "same_name" if same_name else "indirect_merge",
            })
    return failed
