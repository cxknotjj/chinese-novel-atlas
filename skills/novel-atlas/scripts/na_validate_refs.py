# 由 scripts/sync_skills.py 从 scripts/novel_atlas/validate/refs.py 生成，请勿手改。
"""规则1 跨集合引用与规则7 parent 成环。

这些规则要同时看引用方与被引用方，所以统一收索引后按引用方（关系 / 章节 /
地点 / 实体）逐类检查；成环检查直接沿 parent 走。
"""

from __future__ import annotations

from .common import num


def check_relation_refs(data, report, index):
    """规则1 引用：关系端点、章节 new_entities / new_foreshadows / battles。"""
    ent, fs = index.ent, index.fs
    for r in data.get("relations") or []:
        if r.get("s") not in ent:
            report.err("规则1", f"关系起点不存在：{r.get('s')}")
        if r.get("t") not in ent:
            report.err("规则1", f"关系终点不存在：{r.get('t')}")
        if r.get("s") in ent and r.get("t") in ent and r.get("s") == r.get("t"):
            report.err("规则1", f"自环关系：{r.get('s')}")
    for c in data.get("chapters") or []:
        for eid in c.get("new_entities") or []:
            if eid not in ent:
                report.err("规则1", f"ch{c.get('ch')} 的 new_entities 引用不存在：{eid}")
        for fid in c.get("new_foreshadows") or []:
            if fid not in fs:
                report.err("规则1", f"ch{c.get('ch')} 的 new_foreshadows 引用不存在：{fid}")
        for bi, b in enumerate(c.get("battles") or []):
            if not isinstance(b, dict):
                report.err("规则1", f"ch{c.get('ch')} battles[{bi}] 不是对象")
                continue
            # 旧批次写成了 s/t，契约要求 a/b；这里显式拒绝，避免静默漏掉
            if "s" in b or "t" in b:
                report.err("规则1", f"ch{c.get('ch')} battles[{bi}] 使用了旧字段 s/t，应为 a/b")
            for side in ("a", "b"):
                if b.get(side) not in ent:
                    report.err("规则1",
                               f"ch{c.get('ch')} battles[{bi}] 的 {side}={b.get(side)} 不是已有实体")
                elif ent[b[side]].get("type") != "character":
                    report.err("规则6",
                               f"ch{c.get('ch')} battles[{bi}] 的 {side}={b[side]} "
                               f"type={ent[b[side]].get('type')}，battles 只允许 character↔character")
            if b.get("a") and b.get("a") == b.get("b"):
                report.err("规则1", f"ch{c.get('ch')} battles[{bi}] 双方相同：{b.get('a')}")
            if b.get("gap") is not None and not num(b.get("gap")):
                report.err("规则1", f"ch{c.get('ch')} battles[{bi}] gap 不是数字")


def check_place_refs(data, report, index):
    """规则1 地点 parent 与地点 desc。"""
    place = index.place
    for p in data.get("places") or []:
        if p.get("parent") and p["parent"] not in place:
            report.err("规则1", f"地点 {p.get('id')} 的 parent 不存在：{p['parent']}")
        # virtual 是纯挂载容器、_structure_only 是投影补的祖先桩：两者都按
        # taxonomy 约定不带剧情文字，空 desc 是正常形态，不该判错。
        if not p.get("desc") and not p.get("virtual") and not p.get("_structure_only"):
            report.err("字段", f"地点 {p.get('name')} 缺少 desc")


def check_entity_parents(data, report, index):
    """规则1 实体 parent。"""
    for e in data.get("entities") or []:
        if e.get("parent") and e["parent"] not in index.ent:
            report.err("规则1", f"实体 {e.get('id')} 的 parent 不存在：{e['parent']}")


def check_cycles(data, report, index):
    """规则7 parent 成环。"""
    for coll, mapping in (("地点", index.place), ("实体", index.ent)):
        for i in mapping:
            seen = set()
            cur = i
            while cur and cur in mapping:
                if cur in seen:
                    report.err("规则7", f"{coll} parent 链成环：{i}")
                    break
                seen.add(cur)
                cur = mapping[cur].get("parent")
