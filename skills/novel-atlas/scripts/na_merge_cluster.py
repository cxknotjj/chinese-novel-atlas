# 由 scripts/sync_skills.py 从 scripts/novel_atlas/merge/cluster.py 生成，请勿手改。
"""实体的分簇：每条实体记录独立入池，再按同身份链接与别名做 union-find 并簇。

并簇的边界都收在这里：同名同类型**不**再自动视为同一实体（泛称正名会重复
出现）；身份由同有效 id / `same_as` 声明的同一实体、共享别名、别名恰是别人
正名时按独立记载/共现/全文提及频次判定、merge_overrides 的 merge/split 决定；
泛称正名两边都留空 id 时按名字派生的同一个 hex id 不算身份证据，同批同现过的
簇也不再并。
"""

from collections import Counter

from ..names import entity_id, is_generic_alias, norm
from .frequency import freq_chapters, freq_count
from .record import has_independent_record, new_record

# 别名桶自动并簇要求：目标正名全文提及频次明显低于 owner 主名（< 1/10）。
ALIAS_BUCKET_MAX_FREQ_RATIO = 0.1


def build_pool(batches):
    """建池：每条批次实体记录独立成一条池记录，并给留空 id 的记录派生 hex id。

    同名同类型不再在这里合并（同名泛称可能指不同的人）。`_id_explicit` 记录
    id 是批次里写明的还是按名字派生的：泛称正名两边都留空时派生出同一个 id，
    identity_stage 据此判为撞车而不是身份声明。
    """
    pool = []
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
            # same_as 是给 merge 的身份声明，不随池记录进产物（链接在 identity_stage 读原始批次）。
            e.pop("same_as", None)
            # 新实体可以不写 id：按 name + type 派生。它只是引用句柄，不构成身份证据——
            # 泛称同名的两条记录各自留空会撞出同一个 id，是否并簇由 identity_stage 判。
            explicit = bool(e.get("id"))
            if not explicit:
                e["id"] = entity_id(e.get("name"), e.get("type"))
            e["_id_explicit"] = explicit
            e["_freq"] = summary_hits.get(e.get("id"), 0) + (1 if e.get("id") in hints else 0)
            pool.append(new_record(e, source))
    return pool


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
        # 同一 id 可能落在多条池记录（早批占位名派生 id 被后批真名沿用、同名泛称
        # 派生撞车、同 id 跨类型）：id_to_idx 后写覆盖只留最后一个，identity_stage
        # 需要全量。
        self.id_to_indices = {}
        for i, e in enumerate(pool):
            for ident in (e.get("id"), *(e.get("_ids") or set())):
                if ident:
                    self.id_to_idx[ident] = i
                    idxs = self.id_to_indices.setdefault(ident, [])
                    if i not in idxs:
                        idxs.append(i)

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


def identity_stage(uf, batches):
    """同身份链接并簇：同有效 id（池级）与 `same_as`（记录级）。

    两条路径都是「这两条记录是同一实体」的显式声明：早批用占位称呼当正名
    并留空 id（派生一个 hex id），后批知道真名后沿用该 id 或写 `same_as` 指向它。
    但泛称正名两边都留空 id 时，同 id 只是按名字派生的哈希撞车，不并簇
    （`derived_collision`）；只要任一边显式写了 id（含沿用旧 id）仍并。
    按普通 union 走（受 split 与同批共现约束，不 force）；目标不可解析、类型不符、
    记录自身显式 id 与 `same_as` 指向不同对象、被拦下时记入冲突列表，不静默并。

    返回 (same_id_merges, same_id_conflicts, same_as_merges, same_as_conflicts)。
    """
    pool = uf.pool
    same_id_merges, same_id_conflicts = [], []

    for ident, idxs in uf.id_to_indices.items():
        if len(idxs) < 2:
            continue
        by_type = {}
        for i in idxs:
            by_type.setdefault(pool[i].get("type") or "character", []).append(i)
        if len(by_type) > 1:
            # 同 id 跨类型（如蛊虫同时被收成 creature 与 item）：类型不同的记录不是
            # 「同一实体的两个正名」，保守不并、记冲突，沿用原 _2 后缀；同类型内部
            # 仍走下面的同 id 并簇（多条同类型记录不能因为跨类型冲突而不互相并）。
            firsts = [members[0] for members in by_type.values()]
            for other in firsts[1:]:
                same_id_conflicts.append({
                    "id": ident, "name": pool[other].get("name"),
                    "other_name": pool[firsts[0]].get("name"), "reason": "type_mismatch",
                })
        for members in by_type.values():
            if len(members) < 2:
                continue
            # 泛称正名且这些记录全都没写 id：这个 id 只是按同一个名字字符串各自派生的
            # 哈希撞车，没有任何一方声明过「我们是同一人」，不能当身份证据。
            derived_collision = (
                all(is_generic_alias(norm(pool[i].get("name") or "")) for i in members)
                and not any(pool[i].get("_id_explicit") for i in members)
            )
            base = members[0]
            for other in members[1:]:
                if uf.find(base) == uf.find(other):
                    continue
                reason = None
                if _split_blocked(uf, base, other):
                    reason = "split"
                elif uf.sources[uf.find(base)] & uf.sources[uf.find(other)]:
                    reason = "cooccur"
                elif derived_collision:
                    reason = "derived_collision"
                if reason:
                    same_id_conflicts.append({
                        "id": ident, "name": pool[other].get("name"),
                        "other_name": pool[base].get("name"), "reason": reason,
                    })
                    continue
                if uf.union(base, other):
                    same_id_merges.append({
                        "id": ident, "merged_name": pool[other].get("name"),
                        "merged_id": pool[other].get("id"),
                        "target_name": pool[base].get("name"),
                        "target_id": pool[base].get("id"),
                        "reason": "same_id",
                    })

    same_as_merges, same_as_conflicts = [], []
    for _source, b in batches or []:
        if not isinstance(b, dict):
            continue
        for r in b.get("entities") or []:
            if not isinstance(r, dict) or "same_as" not in r:
                continue
            name = r.get("name") or ""
            if not norm(name):
                continue
            sid = r.get("id") or entity_id(name, r.get("type"))
            si = uf.id_to_idx.get(sid)
            if si is None:
                continue
            target = r.get("same_as")
            conflict = {"source_id": sid, "source_name": name, "target_id": None,
                        "target_name": None}
            if not isinstance(target, str) or not target.strip():
                conflict.update(target_id=target if isinstance(target, str) else None,
                                reason="invalid")
                same_as_conflicts.append(conflict)
                continue
            target = target.strip()
            if target == sid:
                conflict.update(target_id=target, reason="self")
                same_as_conflicts.append(conflict)
                continue
            ti = uf.id_to_idx.get(target)
            if ti is None:
                conflict.update(target_id=target, reason="unknown")
                same_as_conflicts.append(conflict)
                continue
            conflict.update(target_id=target, target_name=pool[ti].get("name"))
            if (pool[si].get("type") or "character") != (pool[ti].get("type") or "character"):
                conflict["reason"] = "type_mismatch"
                same_as_conflicts.append(conflict)
                continue
            explicit = r.get("id")
            if explicit and explicit != target and uf.id_to_idx.get(explicit) != ti:
                conflict["reason"] = "id_mismatch"
                same_as_conflicts.append(conflict)
                continue
            if uf.find(si) == uf.find(ti):
                continue
            if _split_blocked(uf, si, ti):
                conflict["reason"] = "split"
                same_as_conflicts.append(conflict)
                continue
            if uf.sources[uf.find(si)] & uf.sources[uf.find(ti)]:
                conflict["reason"] = "cooccur"
                same_as_conflicts.append(conflict)
                continue
            if uf.union(si, ti):
                same_as_merges.append({
                    "source_id": sid, "source_name": name,
                    "target_id": target, "target_name": pool[ti].get("name"),
                    "reason": "same_as",
                })

    return same_id_merges, same_id_conflicts, same_as_merges, same_as_conflicts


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
        # 两侧的 type / first_ch 是给 merge 后复核看的：隔了多少章、是不是同一类东西，
        # 不用再回批次里翻（bug.md #97）。
        return {
            "alias": alias,
            "merged_id": merged_rec.get("id"),
            "merged_name": merged_rec.get("name"),
            "merged_type": merged_rec.get("type"),
            "merged_first_ch": merged_rec.get("first_ch"),
            "target_id": target_rec.get("id"),
            "target_name": target_rec.get("name"),
            "target_type": target_rec.get("type"),
            "target_first_ch": target_rec.get("first_ch"),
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
    """split 是「别把这两个并在一起」，它可能被别名/同身份路径间接绕开。
    这里按最终分簇复查一遍：还在一起就明确报出来。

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
