# 由 scripts/sync_skills.py 从 scripts/novel_atlas/merge/entities.py 生成，请勿手改。
"""实体归并：阶段编排。分簇在 cluster、单条记录在 record、覆盖在 overrides。

四个阶段：
1. 建池：每条批次实体记录独立入池（含缺 id 的确定性 hex 派生，同名不自动合并）；
2. 同身份链接（同有效 id / `same_as`）与按别名的 union-find 并簇
   （受 merge_overrides 的 merge / split 约束；泛称正名的派生 id 撞车不算身份）；
3. 每簇选主记录、合成输出记录、分配全局唯一 id（hex 派生 id 跟最终正名重派）；
4. 建 id_map / name_map，写 merge-log。
"""

import re
from collections import Counter
from datetime import datetime, timezone

from ..names import entity_id, norm
from .cluster import (UnionFind, alias_stage, build_pool, identity_stage,
                      split_failures)
from .overrides import canonical_map, important_ids, merge_pairs, split_map
from .record import build_head, collect_realm_vals, pick_head

# entity_id 的形态（e_ + 8 位小写 hex）；手写可读 id（e_hanli）不匹配，永不重派。
HEX_DERIVED_RE = re.compile(r"^e_[0-9a-f]{8}$")

CONFLICT_REASON_TEXT = {
    "cooccur": "同批出现或已 split",
    "independent": "目标有独立记载",
    "frequency_ratio": "目标提及频次与主名接近",
    "not_bucket": "无全文提及频次证据",
}


def merge_entities(batches, overrides=None, generated_at="", with_names=False,
                   name_freqs=None):
    """实体归并与分簇：同身份链接（同有效 id / `same_as`）、别名证据与 override。
    返回 (entities, id_map, merge_log)。

    `with_names=True` 时多返回 `name_map`（正名 → 最终 id，供引用解析用）。
    值为 None 表示该正名同时对应多个实体，不猜。

    `generated_at` 由调用方传入稳定值（内容哈希），保证同输入重复合并字节一致。

    `name_freqs` 是 `merge.frequency.count_name_mentions` 的全文提及频次；
    不传时（如纯单测或 catalog 预览）跳过频次门槛，别名桶保守不自动并。

    `overrides` 来自 merge_overrides.json：
      merge     [[id, id], ...]      强制并簇
      split     {id: [id, ...]}      阻止这两组 id 并簇
      canonical {cluster_id: id}     指定簇的主记录
      important [id, ...]           书级复核补标白名单（与批次 true 并集，只 true 输出）
    """
    overrides = overrides or {}
    imp_list = important_ids(overrides)
    pool = build_pool(batches)

    relation_refs = set()
    for _source, batch in batches or []:
        if not isinstance(batch, dict):
            continue
        for rel in batch.get("relations") or []:
            if not isinstance(rel, dict):
                continue
            for key in ("s", "t"):
                val = rel.get(key)
                if isinstance(val, str) and val.strip():
                    raw = val.strip()
                    relation_refs.add(raw)
                    relation_refs.add(norm(raw))

    pairs = merge_pairs(overrides)
    uf = UnionFind(pool, split_map(overrides))
    uf.apply_merge_pairs(pairs)
    (same_id_merges, same_id_conflicts,
     same_as_merges, same_as_conflicts) = identity_stage(uf, batches)
    merged_alias, alias_merges, alias_conflicts = alias_stage(
        uf, pairs, name_freqs=name_freqs, relation_refs=relation_refs)

    clusters = uf.groups()
    split_failed = split_failures(uf, overrides.get("split"))
    canonical_overrides = canonical_map(overrides)

    # 一个实体只该有一套当前修为。别名并簇后同一个簇里出现两个不同修为值，
    # 要么是跨批次的正常进阶（以时间线为准），要么是把两个人并成了一条。
    realm_conflicts = []

    out, id_map, clusters_log = [], {}, []
    name_map: dict[str, str | None] = {}
    id_realign = []
    used_ids: set[str] = set()
    # id_map 两遍写入：先让「final 就是本簇 id」的簇占位，其余 id 再补。
    # 否则同名两条派生 id 相同时，后写的那条（加了 _2）会把基 id 覆盖成自己。
    pending_ids: list[tuple[str, set[str]]] = []
    for root, members in sorted(clusters.items(), key=lambda kv: min(kv[1])):
        members = sorted(members)
        realm_vals = collect_realm_vals(pool, members)
        head_i = pick_head(pool, members, canonical_overrides, name_freqs=name_freqs)
        head = build_head(pool, members, head_i)
        ids = set(head.pop("_ids", set()))
        head.pop("_groups", None)
        head.pop("_freq", None)
        head.pop("_id_explicit", None)
        sources = sorted(head.pop("_sources", set()))
        # 全局 id 唯一：主记录沿用最早那批的 id，冲突时加后缀。hex 派生 id 若
        # 与最终正名算出的 id 不符（占位名的派生 id 被真名沿用、旧哈希），按最终
        # 正名重派；旧 id 仍在 ids 里，经 id_map 落到新 id。
        base = head.get("id") or f"e_{len(out) + 1:03d}"
        old_base = base
        if HEX_DERIVED_RE.match(base):
            derived = entity_id(head.get("name"), head.get("type") or "character")
            if derived != base:
                base = derived
        final, n = base, 2
        while final in used_ids:
            final = f"{base}_{n}"
            n += 1
        used_ids.add(final)
        if old_base != final:
            # 重派腾出的旧 id 不能再被后来者拿走：旧 id 查询必须落到新 id。
            used_ids.add(old_base)
        if base != old_base:
            id_realign.append({"old": old_base, "new": final,
                               "name": head.get("name")})
        head["id"] = final
        pending_ids.append((final, ids | {old_base, base}))
        # 正名 → 最终 id：引用可以写正名（作者算不出 sha1）；同一正名落到两个
        # 不同的簇时记为歧义（None），宁可解析不出来也不静默挑一个。
        for m in members:
            key = norm(pool[m].get("name") or "")
            if not key:
                continue
            if key in name_map and name_map[key] != final:
                name_map[key] = None
            else:
                name_map[key] = final
        if len(members) > 1:
            if len(realm_vals) > 1:
                realm_conflicts.append({
                    "final_id": final,
                    "name": head.get("name"),
                    "values": [
                        {"realm": v, "names": sorted(ns)}
                        for v, ns in realm_vals.items()
                    ],
                })
            clusters_log.append({
                "final_id": final,
                "name": head.get("name"),
                "type": head.get("type"),
                "group": head.get("group"),
                "merged_ids": sorted(ids),
                "sources": sources,
                "members": [
                    {
                        "id": pool[m].get("id"),
                        "name": pool[m].get("name"),
                        "aliases": pool[m].get("aliases") or [],
                    } for m in members
                ],
            })
        out.append(head)

    if same_id_merges or same_as_merges:
        print(f"  同身份链接归并 {len(same_id_merges) + len(same_as_merges)} 组"
              f"（同 id {len(same_id_merges)} / same_as {len(same_as_merges)}）")
    if same_id_conflicts or same_as_conflicts:
        print(f"  同身份链接未生效 {len(same_id_conflicts) + len(same_as_conflicts)} 处"
              f"（同 id {len(same_id_conflicts)} / same_as {len(same_as_conflicts)}；"
              f"同批共现、split、派生 id 撞车或目标不可解析，明细见 merge-log.json）")
    if id_realign:
        print(f"  派生 id 按最终正名重派 {len(id_realign)} 个（旧 id 可经 id_map 查到新 id）")
    if merged_alias:
        print(f"  别名归并 {merged_alias} 组（同一实体在不同批次用了不同名字）")
    if alias_conflicts:
        print(f"  别名跨实体冲突 {len(alias_conflicts)} 处（别名是别人的正名，未并簇；"
              f"目标有独立记载或提及频次不足才未按别名桶自动并入，"
              f"确属同一人请写进 merge_overrides.json 的 merge 白名单）")
        for c in alias_conflicts[:5]:
            why = CONFLICT_REASON_TEXT.get(c.get("reason"), c.get("reason") or "")
            print(f"    {c['owner_name']}({c['owner_id']}) 的别名「{c['alias']}」"
                  f"= {c['target_name']}({c['target_id']}) 的正名（{why}）")
    if split_failed:
        print(f"  split 未生效 {len(split_failed)} 组（仍在同一个实体里）：")
        for f in split_failed[:5]:
            why = ("正名相同，构建阶段已合并，只能改名或用限定名区分"
                   if f["reason"] == "same_name"
                   else "经其他别名间接并簇，先删掉一侧共享的别名再重跑")
            print(f"    {f['pair'][0]} ↔ {f['pair'][1]}（{f['name']}）：{why}")
    if realm_conflicts:
        print(f"  同一实体并存多个修为值 {len(realm_conflicts)} 处"
              f"（可能是跨批次进阶，也可能是误并；误并请改批次别名或写 split）：")
        for c in realm_conflicts[:5]:
            vals = " / ".join(f"{x['realm']}（{'、'.join(x['names'])}）"
                              for x in c["values"])
            print(f"    {c['name']}：{vals}")
    # 两遍写 id_map：每个最终 id 先自映射（保证 _2 这类后缀也能查到），
    # 再补旧 id。setdefault 让真正持有基 id 的簇占位，后缀记录不覆盖持有者。
    for final, _ids in pending_ids:
        id_map.setdefault(final, final)
    for final, ids in pending_ids:
        for old in ids:
            id_map.setdefault(old, final)

    merge_log = {
        "schema_version": "1.0",
        "generated_at": generated_at or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "batch_count": len(batches),
        "summary": {
            "input_entities": sum(len(b.get("entities", [])) for _, b in batches),
            "output_entities": len(out),
            "merged_clusters": len(clusters_log),
            "same_id_merges": len(same_id_merges),
            "same_id_conflicts": len(same_id_conflicts),
            "same_as_merges": len(same_as_merges),
            "same_as_conflicts": len(same_as_conflicts),
            "alias_merges": len(alias_merges),
            "alias_name_conflicts": len(alias_conflicts),
            "split_ineffective": len(split_failed),
            "realm_conflicts": len(realm_conflicts),
            "cooccurrence_blocks": uf.cooccur_blocks,
        },
        "clusters": clusters_log,
        "same_id_merges": same_id_merges,
        "same_id_conflicts": same_id_conflicts,
        "same_as_merges": same_as_merges,
        "same_as_conflicts": same_as_conflicts,
        "alias_merges": alias_merges,
        "alias_conflicts": alias_conflicts,
        "split_failures": split_failed,
        "realm_conflicts": realm_conflicts,
    }
    if id_realign:
        # 仅在发生时写：没有重派的书 merge-log 不多出空键，产物字节稳定。
        merge_log["id_realign"] = id_realign
        merge_log["summary"]["id_realign"] = len(id_realign)
    if imp_list:
        imp_set = set(imp_list)
        out_ids = {e["id"] for e in out}
        for e in out:
            if e["id"] in imp_set:
                e["important"] = True
        missing_imp = sorted(imp_set - out_ids)
        merge_log["summary"]["important_override_missing"] = len(missing_imp)
        merge_log["important_override_missing"] = missing_imp
        if missing_imp:
            print(f"  important override 未命中 {len(missing_imp)} 个最终实体 id："
                  f"{', '.join(missing_imp[:10])}（归并结果中不存在；请按正名重跑 "
                  f"brief.py targets --approve 更新名单）")

    if with_names:
        return out, id_map, name_map, merge_log
    return out, id_map, merge_log


def normalize_groups(ents):
    """修正 group：分批抽取时模型容易把"所属人物"当成"阵营"填。

    规则：
    1. group 等于某个角色名 → 说明误填了人名，改为该角色自己的 group 或"其他"
    2. "无"/"不明"/空 → "其他"
    3. 阵营数超过 8 个时，只保留成员数最多的 8 个，其余并入"其他"；
       但本身有 org 实体（门派/家族/帮会）的阵营一律保留——长篇里 40+ 门派
       若被这条上限吞成"其他"，势力视图会失效
    """
    by_name = {norm(e["name"]): e for e in ents}
    person_names = {norm(e["name"]) for e in ents if e.get("type") == "character"}

    for e in ents:
        g = (e.get("group") or "").strip()
        if not g or g in ("无", "不明", "未知", "—", "-"):
            e["group"] = "其他"
            continue
        if norm(g) in person_names and norm(g) != norm(e["name"]):
            owner = by_name.get(norm(g))
            og = (owner.get("group") or "").strip() if owner else ""
            e["group"] = og if og and norm(og) not in person_names and og not in ("无", "不明") else "其他"

    counts = Counter(e["group"] for e in ents)
    org_names = {norm(e["name"]) for e in ents if e.get("type") == "org"}
    mains = {g for g, _ in counts.most_common(8)}
    mains |= {g for g in counts if norm(g) in org_names}
    for e in ents:
        if e["group"] not in mains:
            e["group"] = "其他"
    return ents
