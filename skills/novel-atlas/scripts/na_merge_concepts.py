# 由 scripts/sync_skills.py 从 scripts/novel_atlas/merge/concepts.py 生成，请勿手改。
"""设定归并：同 kind 内按 (kind, name) 合并、再按正名/别名并簇，并清理与设定重复的器物实体。"""

from collections import Counter

from ..names import norm

# 概念别名里的通用词：写成别名会把整类概念吸到一起，不参与并簇。
GENERIC_CONCEPT_ALIASES = {
    "设定", "概念", "物品", "器物", "功法", "技能", "招式", "杀招", "等级",
    "品级", "品阶", "制度", "规矩", "规则", "体系", "境界", "职业", "身份",
    "组织", "势力", "人物", "妖兽",
}


def _concept_names(c):
    """参与别名并簇的名称集合（归一后）：正名 + 长度≥2 且非通用词的别名。"""
    out = set()
    name = norm(c.get("name", ""))
    if name:
        out.add(name)
    for a in c.get("aliases") or []:
        na = norm(str(a))
        if len(na) >= 2 and na not in GENERIC_CONCEPT_ALIASES:
            out.add(na)
    return out


def _absorb_concept(cur, c):
    """把 c 合并进 cur：保留更长简介、并 rules/limits、图鉴字段与安全层、取更早 first_ch。

    被并掉的条目，其正名与别名都记进 cur.aliases——后续批次按任一叫法都能对上，
    合并后的条目也保留同义名可供检索。
    """
    if len(c.get("desc") or "") > len(cur.get("desc") or ""):
        cur["desc"] = c["desc"]
    for field in ("rules", "limits"):
        cur[field] = list(dict.fromkeys((cur.get(field) or []) + (c.get(field) or [])))
    # 图鉴成员：collection 并集去重；图鉴字段所在的 attrs 安全层一起合并。
    # 只对带 collection 标签的记录生效，老书产物逐字节不变。
    if c.get("collection") or cur.get("collection"):
        cur_cols = cur.get("collection")
        if not isinstance(cur_cols, list):
            cur_cols = []
        merged = list(cur_cols)
        for cid in c.get("collection") or []:
            if cid not in merged:
                merged.append(cid)
        cur["collection"] = merged
        for field in ("attrs", "attrs_safe"):
            if isinstance(c.get(field), dict) and c[field]:
                cur.setdefault(field, {}).update(c[field])
        if isinstance(c.get("attrs_by_ch"), dict) and c["attrs_by_ch"]:
            by = cur.get("attrs_by_ch")
            if not isinstance(by, dict):
                by = {}
            by.update(c["attrs_by_ch"])
            cur["attrs_by_ch"] = by
    fc = c.get("first_ch")
    if isinstance(fc, int) and (cur.get("first_ch") is None or fc < cur["first_ch"]):
        cur["first_ch"] = fc
    # 别名并入：被并条目的正名/别名记进 aliases（去重按归一化文本）
    aliases = list(cur.get("aliases") or [])
    have = {norm(a) for a in aliases} | {norm(cur.get("name") or "")}
    for cand in [c.get("name")] + list(c.get("aliases") or []):
        text = str(cand or "").strip()
        n = norm(text)
        if n and n not in have:
            aliases.append(text)
            have.add(n)
    if aliases:
        cur["aliases"] = aliases


def merge_concepts(batches, taken_ids=None):
    """功法 / 金手指 / 品阶这类设定归并。

    第一级按 (kind, 正名) 合并；第二级在同一 kind 内按正名/别名交集并簇
    （例如「资质四等」的 aliases 写了「资质」，就与名为「资质」的同 kind 概念合并）。
    跨 kind 不并（同名可能是两回事）；单字别名与通用词不参与并簇。
    """
    pool, order = {}, []
    for _, b in batches:
        for c in b.get("concepts") or []:
            key = (c.get("kind") or "technique", norm(c.get("name", "")))
            if not key[1]:
                continue
            if key in pool:
                _absorb_concept(pool[key], c)
            else:
                pool[key] = dict(c)
                order.append(key)

    # 第二级：同 kind 内正名/别名有交集就并簇；保留最先出现的条目为基。
    parent = {k: k for k in order}
    pos = {k: i for i, k in enumerate(order)}

    def find(k):
        while parent[k] != k:
            parent[k] = parent[parent[k]]
            k = parent[k]
        return k

    owner = {}
    for key in order:
        for n in _concept_names(pool[key]):
            slot = (key[0], n)
            if slot in owner:
                ra, rb = find(owner[slot]), find(key)
                if ra != rb:
                    if pos[ra] <= pos[rb]:
                        parent[rb] = ra
                    else:
                        parent[ra] = rb
            else:
                owner[slot] = key

    out_keys = []
    for key in order:
        root = find(key)
        if root == key:
            out_keys.append(root)
        else:
            _absorb_concept(pool[root], pool[key])

    taken = set(taken_ids or ())
    out = []
    for i, key in enumerate(out_keys, 1):
        c = pool[key]
        base = c.get("id") or f"c_{i:03d}"
        final, n = base, 2
        while final in taken:
            final = f"{base}_{n}"
            n += 1
        taken.add(final)
        c["id"] = final
        out.append(c)
    return out


def prune_concept_duplicates(ents, rels, concepts):
    """同一件东西既被抽成 item 又被抽成 concept 时，删掉没有关系的那个 item。

    典型：无名口诀、火弹术被模型当器物建了实体，同时又在 concepts 里出现。
    只在 item 没有任何关系边时删除——有关系的说明它参与了剧情，保留。
    """
    degree = Counter()
    for r in rels:
        degree[r["s"]] += 1
        degree[r["t"]] += 1
    names = {norm(c.get("name", "")) for c in concepts}
    drop = {e["id"] for e in ents
            if e.get("type") == "item" and degree[e["id"]] == 0
            and norm(e.get("name", "")) in names}
    if not drop:
        return ents, 0
    return [e for e in ents if e["id"] not in drop], len(drop)
