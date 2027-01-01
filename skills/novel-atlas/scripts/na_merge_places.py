# 由 scripts/sync_skills.py 从 scripts/novel_atlas/merge/places.py 生成，请勿手改。
"""地点归并：同名合并，父节点支持名称/id/势力名解析。"""

import json
from pathlib import Path

from ..diagnostics import shown_value
from ..enums import PLACE_TYPES
from ..names import norm, place_id
from ..store import atomic_write_text

PLACE_OVERRIDES = "place_levels.overrides.json"
PLACE_OVERRIDES_SCHEMA = "place-levels-overrides/1"
# overrides 里可改的字段：level/branch/parent 由 places.py write 回填，type 只接受人工结论。
PLACE_FIELDS = ("level", "branch", "parent")
OVERRIDE_FIELDS = PLACE_FIELDS + ("type",)


def read_place_overrides(root):
    """读书目录的地点人工结论。没有文件返回空列表，坏文件或越界 type 直接停。"""
    p = Path(root) / PLACE_OVERRIDES
    if not p.is_file():
        return []
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        items = data.get("items")
        if not isinstance(items, list) or not all(
                isinstance(it, dict) and it.get("id") for it in items):
            raise ValueError("items 应为数组，每条带 id")
    except (OSError, ValueError, AttributeError, TypeError) as e:
        raise SystemExit(f"{p} 读不出来（{e}）。先修好或移走这个文件，再重跑 merge")
    for it in items:
        if "type" in it and it["type"] not in PLACE_TYPES:
            raise SystemExit(f"{p} 的 type 越界：{shown_value(it['type'])}（地点 {it['id']}）")
    return items


def apply_place_overrides(places, items):
    """把 overrides 的结论套到归并且的地点上：按 id 命中，只改已知字段，不新建地点。"""
    by_id = {p.get("id"): p for p in places}
    applied = 0
    for it in items:
        target = by_id.get(it.get("id"))
        if target is None:
            continue
        for k in OVERRIDE_FIELDS:
            if k in it:
                target[k] = it[k]
        applied += 1
    return applied


def add_place_overrides(items, additions):
    """把推导结果补进 overrides：只填空缺，已有条目（人工结论）一律不动。"""
    out = [dict(it) for it in items]
    have = {it.get("id") for it in out}
    for entry in additions:
        pid = entry.get("id")
        if pid in have:
            continue
        out.append(dict(entry))
        have.add(pid)
    return out


def write_place_overrides(root, items):
    """写 overrides 文件。没有条目且没有旧文件时不建文件。"""
    p = Path(root) / PLACE_OVERRIDES
    if items or p.exists():
        atomic_write_text(p, json.dumps({"schema": PLACE_OVERRIDES_SCHEMA, "items": items},
                                        ensure_ascii=False, indent=2) + "\n",
                          encoding="utf-8")


def merge_places(batches, taken_ids=None, entity_names=None):
    """地点按名字归并，parent 允许写名字或 id，统一解析成 id。

    模型常把"宗门"写成 entity（e_qixuanmen）再拿它当地点父节点。
    这种情况不硬造一个同名地点，而是把势力名记进 attrs.所属势力，parent 置空；
    之后 places.py write 会用该势力的驻地地点把父级回挂过去。父级里永远只写
    地点 id，不写实体 id。
    """
    pool, order = {}, []
    # 同名地点在不同批次换了 id 时，被丢弃的那个 id 仍可能被子地点写成 parent
    # （下一批用新 id 重抽同名地点，子地点自然指向新 id）。按名字归并后要
    # 把这些引用重映射到保留的 id，否则 merge 会把 parent 静默置空。
    id_to_key = {}
    for _, b in batches:
        for p in b.get("places") or []:
            key = norm(p.get("name", ""))
            if not key:
                continue
            if p.get("id"):
                id_to_key[str(p["id"])] = key
            if key in pool:
                cur = pool[key]
                if len(p.get("desc") or "") > len(cur.get("desc") or ""):
                    cur["desc"] = p["desc"]
                fc = p.get("first_ch")
                if isinstance(fc, int) and (cur.get("first_ch") is None or fc < cur["first_ch"]):
                    cur["first_ch"] = fc
                if p.get("parent") and not cur.get("parent"):
                    cur["parent"] = p["parent"]
                # level 不是每批都写：先出现的重复行没标 level/branch 时，后出现的
                # 能补就补，否则整片标注会随「哪批先出现」随机丢失。已有值不覆盖。
                for k in ("level", "branch", "type"):
                    if cur.get(k) in (None, "") and p.get(k) not in (None, ""):
                        cur[k] = p[k]
                if p.get("attrs"):
                    cur.setdefault("attrs", {}).update(p["attrs"])
            else:
                pool[key] = dict(p)
                order.append(key)

    taken = set(taken_ids or ())
    ids, name_to_id = {}, {}
    for i, key in enumerate(order, 1):
        p = pool[key]
        # 缺 id 的地点按规范地名确定性派生（同名跨批必得同一 id）；显式 id
        # 一律保留，存量批次的 p_<slug> / p_001 不动。
        base = p.get("id") or place_id(key) or f"p_{i:03d}"
        final, n = base, 2
        while final in taken:
            final = f"{base}_{n}"
            n += 1
        taken.add(final)
        p["id"] = final
        ids[key] = final
        name_to_id[key] = final

    place_ids = set(ids.values())
    id_alias = {rid: ids[key] for rid, key in id_to_key.items()}
    for key in order:
        p = pool[key]
        parent = p.get("parent")
        if parent and parent not in place_ids:
            resolved = id_alias.get(parent) or name_to_id.get(norm(parent))
            if resolved:
                p["parent"] = resolved
            elif entity_names and parent in entity_names:
                p.setdefault("attrs", {}).setdefault("所属势力", entity_names[parent])
                p["parent"] = None
            else:
                p["parent"] = None
    return [pool[k] for k in order]
