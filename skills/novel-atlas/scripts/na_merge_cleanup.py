# 由 scripts/sync_skills.py 从 scripts/novel_atlas/merge/cleanup.py 生成，请勿手改。
"""合并后的引用清理：断链关系、章节引用、势力树断链与成环。"""


def drop_dangling_relations(rels, alive):
    """丢掉指向不存在实体的关系。"""
    before = len(rels)
    kept = [r for r in rels if r["s"] in alive and r["t"] in alive]
    if before != len(kept):
        print(f"  清理断链关系 {before - len(kept)} 条")
    return kept


def drop_self_battles(chaps):
    """丢掉双方并簇成同一实体的 battles（如主角与自己的马甲演的对台戏）。

    批次里两个 id 是不同人物，lint 合法；别名并簇后可能落到同一个 id，
    变成 a==b，validate 规则 1 会直接判错，必须在合并阶段清掉。
    """
    dropped = 0
    for c in chaps:
        battles = c.get("battles") or []
        keep = [b for b in battles if b.get("a") != b.get("b")]
        dropped += len(battles) - len(keep)
        c["battles"] = keep
    if dropped:
        print(f"  清理并簇后双方相同的 battles {dropped} 条")
    return dropped


def drop_unknown_chapter_refs(chaps, entity_ids, foreshadow_ids):
    """引用不到实体的 id 从章节里剔除，否则校验器直接报错。

    剔除不是正常路径（lint 会先拦），所以打印条数：伏笔还没有 id 映射，
    归并后被删掉的引用只能靠这行输出被发现，不能再静默。
    """
    dropped_entities = dropped_foreshadows = 0
    for c in chaps:
        ents = [x for x in (c.get("new_entities") or []) if x in entity_ids]
        fores = [x for x in (c.get("new_foreshadows") or []) if x in foreshadow_ids]
        dropped_entities += len(c.get("new_entities") or []) - len(ents)
        dropped_foreshadows += len(c.get("new_foreshadows") or []) - len(fores)
        c["new_entities"], c["new_foreshadows"] = ents, fores
    if dropped_entities or dropped_foreshadows:
        print(f"  清理断链章节引用：实体 {dropped_entities} 条 · 伏笔 {dropped_foreshadows} 条")


def repair_entity_parents(ents, alive):
    """势力树断链：parent 指向不存在实体时清空；parent 链成环时断开。"""
    for e in ents:
        if e.get("parent") and e["parent"] not in alive:
            e["parent"] = None

    parent_of = {e["id"]: e.get("parent") for e in ents}
    for e in ents:
        seen, cur = set(), e["id"]
        while cur and cur in parent_of and cur not in seen:
            seen.add(cur)
            cur = parent_of[cur]
            if cur == e["id"]:
                e["parent"] = None
                print(f"  ⚠ {e['name']} 的 parent 链成环，已断开")
                break
