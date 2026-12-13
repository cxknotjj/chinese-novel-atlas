# 由 scripts/sync_skills.py 从 scripts/novel_atlas/merge/cluster.py 生成，请勿手改。
"""实体的分簇：按 (正名, 类型) 先并，再按别名做 union-find 并簇。

并簇的边界都收在这里：同名同类型视为同一实体、`X氏` 泛名按 group 分开、
共享别名的实体并簇、别名恰是别人正名时只记冲突、同批同现过的簇不再并。
"""

from collections import Counter

from ..names import GENERIC_NAME_RE, entity_id, is_generic_alias, norm
from .record import absorb, looks_like_alias_bucket, new_record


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

    def union(self, a, b, force=False, allow_cooccur=False):
        ra, rb = self.find(a), self.find(b)
        if ra == rb:
            return False
        ids_a = set(self.pool[ra].get("_ids") or set()) | {self.pool[ra].get("id")}
        ids_b = set(self.pool[rb].get("_ids") or set()) | {self.pool[rb].get("id")}
        if any(x in self.split.get(y, set()) or y in self.split.get(x, set())
               for x in ids_a for y in ids_b):
            return False
        if not (force or allow_cooccur) and self.sources[ra] & self.sources[rb]:
            self.cooccur_blocks += 1
            return False
        root = min(ra, rb)
        self.parent[max(ra, rb)] = root
        self.sources[root] = self.sources[ra] | self.sources[rb]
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


def alias_stage(uf, merge_pairs):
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
    alias_conflicts = []
    for an, owners in alias_owner.items():
        target = name_to_idx.get(an)
        # 别名↔别名：共用一个（非通用）别名的实体直接并簇。
        members = sorted(owners)
        if len(members) > 1:
            for other in members[1:]:
                if uf.union(members[0], other):
                    alias_merges.append({
                        "alias": an,
                        "merged_name": pool[other].get("name"),
                        "merged_id": pool[other].get("id"),
                        "target_name": pool[members[0]].get("name"),
                        "target_id": pool[members[0]].get("id"),
                    })
                    merged_alias += 1
        if target is None or target in members:
            continue
        # 别名恰好是另一个实体的正名：可能是绰号桶（主角绰号=外人眼中的主角），
        # 也可能是另一个人（杜东、紫灵仙子）。只有"对方没有独立记载"时才按
        # 别名桶并簇；否则只记冲突，等 merge_overrides.json 的 merge 白名单确认。
        owner_id = pool[members[0]].get("id")
        target_id = pool[target].get("id")
        if not looks_like_alias_bucket(pool[target], pool[members[0]].get("name")):
            allowed = any(
                (pair[0] in (owner_id, target_id) and pair[1] in (owner_id, target_id))
                for pair in merge_pairs
            )
            if not allowed:
                alias_conflicts.append({
                    "alias": an,
                    "owner_id": owner_id,
                    "owner_name": pool[members[0]].get("name"),
                    "owner_first_ch": pool[members[0]].get("first_ch"),
                    "target_id": target_id,
                    "target_name": pool[target].get("name"),
                    "target_first_ch": pool[target].get("first_ch"),
                })
                continue
        if uf.union(members[0], target, allow_cooccur=True):
            alias_merges.append({
                "alias": an,
                "merged_name": pool[members[0]].get("name"),
                "merged_id": pool[members[0]].get("id"),
                "target_name": pool[target].get("name"),
                "target_id": pool[target].get("id"),
            })
            merged_alias += 1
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
