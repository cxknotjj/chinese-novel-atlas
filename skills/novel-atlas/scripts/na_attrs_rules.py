# 由 scripts/sync_skills.py 从 scripts/novel_atlas/attrs_rules.py 生成，请勿手改。
"""声明式属性键治理：书级 attrs.rules.json 的解析、归一、剔除与按章快照。

attrs 是自由键值对象，merge 的 absorb() 只增不删，导致同义键/临时状态键长期堆积。
把规则落在书根 `attrs.rules.json`（schema `attrs-rules/1`），merge 前按声明归一/剔除、
merge 后派生 `attrs_by_ch`，重跑可复现；无声明书行为完全不变。

- `canon`：规范键声明，每项 `{key, aliases, kind}`；`kind` 为 stable/transient。
- `transient`：临时状态键黑名单（某章区间的当下状态，不该进全书视角 attrs）。
- `drop`：彻底废弃键（不进任何输出）。
- `strict`：true 时未声明键也剔除（默认 false，保留以兼容既有自由字段）。
"""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from pathlib import Path

from .batches import batch_index, batch_range
from .collections import GENERIC_ATTR_KEYS
from .names import norm

RULES_FILE = "attrs.rules.json"
RULES_SCHEMA = "attrs-rules/1"
KINDS = ("stable", "transient")


def _read_json(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        raise SystemExit(f"{path} 读不出来（{e}）。先修好或移走这个文件，再重跑")


def validate_rules(data) -> list[str]:
    """返回声明文件的问题列表；空列表表示合法。"""
    problems = []
    if not isinstance(data, dict):
        return ["顶层应为 JSON 对象"]
    if data.get("schema") != RULES_SCHEMA:
        problems.append(f"schema 应为 {RULES_SCHEMA}，实际 {data.get('schema')!r}")
    canon = data.get("canon", [])
    if not isinstance(canon, list):
        problems.append("canon 应为数组")
    else:
        seen = set()
        for i, entry in enumerate(canon):
            if not isinstance(entry, dict):
                problems.append(f"canon[{i}] 应为对象")
                continue
            key = entry.get("key")
            if not isinstance(key, str) or not key.strip():
                problems.append(f"canon[{i}].key 应为非空字符串")
                continue
            if key in seen:
                problems.append(f"canon[{i}].key「{key}」重复")
            seen.add(key)
            kind = entry.get("kind", "stable")
            if kind not in KINDS:
                problems.append(f"canon[{i}].kind 应为 stable / transient，实际 {kind!r}")
            aliases = entry.get("aliases", [])
            if not isinstance(aliases, list) or any(
                    not isinstance(a, str) or not a.strip() for a in aliases):
                problems.append(f"canon[{i}].aliases 应为非空字符串数组")
    for field in ("transient", "drop"):
        val = data.get(field, [])
        if not isinstance(val, list) or any(not isinstance(x, str) or not x.strip() for x in val):
            problems.append(f"{field} 应为非空字符串数组")
    if "strict" in data and not isinstance(data["strict"], bool):
        problems.append("strict 应为布尔值")
    return problems


def load_rules(root):
    """读 `<书>/attrs.rules.json`；不存在返回 None，坏文件直接停。"""
    p = Path(root) / RULES_FILE
    if not p.is_file():
        return None
    data = _read_json(p)
    problems = validate_rules(data)
    if problems:
        raise SystemExit(f"{RULES_FILE} 声明有问题：\n  - " + "\n  - ".join(problems))
    return data


def build_alias_map(rules):
    """别名 → 规范键；规范键自身也映射到自身。"""
    if not rules:
        return {}
    amap = {}
    for entry in rules.get("canon", []):
        key = entry["key"]
        amap[key] = key
        for a in entry.get("aliases", []):
            amap.setdefault(a, key)
    return amap


def removed_keys(rules):
    """应从 attrs 移除的键集合（transient + drop + kind=transient 的规范键及其别名）。"""
    if not rules:
        return set()
    out = set(rules.get("transient", [])) | set(rules.get("drop", []))
    for entry in rules.get("canon", []):
        if entry.get("kind", "stable") == "transient":
            out.add(entry["key"])
            out.update(entry.get("aliases", []))
    return out


def declared_keys(rules):
    """声明过的全部键（规范键 + 别名 + transient/drop + 通用键）；lint 用来判「未声明」。"""
    if not rules:
        return set()
    keys = set(build_alias_map(rules)) | set(GENERIC_ATTR_KEYS)
    keys |= set(rules.get("transient", [])) | set(rules.get("drop", []))
    return keys


def clean_attrs(attrs, rules, *, generic_keys=GENERIC_ATTR_KEYS, strict=False):
    """按声明归一键、移除 transient/drop（strict 时移除未声明键）。

    返回新 dict，不改动入参。同键撞到多个别名时规范键优先（与图鉴别名归一
    一致）；跨批次的「最新值覆盖旧值」由 merge 的 absorb 顺序保证。无声明时返回浅拷贝。
    """
    if not isinstance(attrs, dict):
        return {}
    if not rules:
        return dict(attrs)
    amap = build_alias_map(rules)
    removed = removed_keys(rules)
    declared = declared_keys(rules)
    is_strict = strict or bool(rules.get("strict", False))
    out = {}
    aliases = []
    for k, v in attrs.items():
        if not isinstance(k, str) or k in removed:
            continue
        if is_strict and k not in declared:
            continue
        canon = amap.get(k, k)
        if canon in removed:
            continue
        if canon != k:
            aliases.append((canon, v))
            continue
        out[canon] = v
    for canon, v in aliases:
        out.setdefault(canon, v)
    return out


def clean_batches(batches, rules):
    """把声明作用到批次实体的 attrs / attrs_safe（返回新批次列表，不改入参）。"""
    if not rules:
        return batches
    out = []
    for name, batch in batches:
        nb = dict(batch)
        ents = []
        for e in (batch.get("entities") or []):
            if isinstance(e, dict) and (
                    isinstance(e.get("attrs"), dict) or isinstance(e.get("attrs_safe"), dict)):
                e = dict(e)
                if isinstance(e.get("attrs"), dict):
                    e["attrs"] = clean_attrs(e["attrs"], rules)
                if isinstance(e.get("attrs_safe"), dict):
                    e["attrs_safe"] = clean_attrs(e["attrs_safe"], rules)
            ents.append(e)
        nb["entities"] = ents
        out.append((name, nb))
    return out


def _batch_ch_range(name, batch):
    chapters = [c.get("ch") for c in (batch.get("chapters") or [])
                if isinstance(c.get("ch"), int)]
    if chapters:
        return min(chapters), max(chapters)
    idx = batch_index(name)
    if idx is not None:
        return batch_range(idx)
    return None, None


def derive_attrs_by_ch(batches, rules, id_resolver):
    """从批次序列派生 `{final_id: {str(ch): attrs_snapshot}}`。

    `batches` 为 `[(文件名, JSON 对象)]`，按传入顺序（批次序）处理。
    `id_resolver(rec)` 把批次实体记录映射到最终实体 id，解析不出返回 None。
    每个快照节点是「截至该章每个规范键的最新值」，仅在相对上一节点有变化时记一次，
    与 textAt「取 <=cutoff 最大键的整个对象」的语义一致。
    """
    if not rules:
        return {}
    known = defaultdict(dict)
    snaps = defaultdict(dict)
    for name, batch in batches:
        bstart, bend = _batch_ch_range(name, batch)
        for e in (batch.get("entities") or []):
            if not isinstance(e, dict):
                continue
            eid = id_resolver(e)
            if not eid:
                continue
            attrs = e.get("attrs")
            if not isinstance(attrs, dict) or not attrs:
                continue
            clean = clean_attrs(attrs, rules)
            if not clean:
                continue
            fc = e.get("first_ch")
            ch = fc if (isinstance(fc, int) and bstart is not None
                        and bstart <= fc <= bend) else bstart
            if ch is None:
                continue
            before = dict(known[eid])
            known[eid].update(clean)
            if known[eid] != before:
                snaps[eid][str(ch)] = dict(known[eid])
    return {eid: nodes for eid, nodes in snaps.items() if nodes}


def attach_attrs_by_ch(ents, batches, rules, id_map, name_map):
    """派生并挂到实体 `attrs_by_ch`，同时把 `attrs` 对齐为最新快照；返回实体数。"""
    if not rules:
        return 0
    from .refs import EntityIndex

    index = EntityIndex.from_name_map(id_map, name_map)

    def resolver(rec):
        rid = rec.get("id")
        if rid:
            hit = index.resolve(rid)
            if hit:
                return hit
        nm = rec.get("name")
        if nm:
            return index.resolve(nm)
        return None

    snaps = derive_attrs_by_ch(batches, rules, resolver)
    count = 0
    for e in ents:
        nodes = snaps.get(e["id"])
        if not nodes:
            continue
        ordered = {k: nodes[k] for k in sorted(nodes, key=int)}
        e["attrs_by_ch"] = ordered
        e["attrs"] = dict(ordered[sorted(ordered, key=int)[-1]])
        count += 1
    return count


def suggest_candidates(batches):
    """统计长尾候选供人工确认写入声明。

    返回 `{"transient": [...], "synonyms": [...]}`：
    - transient：出现批次 <=2 且涉及实体 <=2 的键（疑似一次性状态快照）。
    - synonyms：取值集合高度重合的键对（交集 >=2 且占较小集合 >=50%）。
    """
    key_batches = Counter()
    key_entities = defaultdict(set)
    key_values = defaultdict(set)
    for _, batch in batches:
        for e in (batch.get("entities") or []):
            if not isinstance(e, dict):
                continue
            name = e.get("name")
            for k, v in (e.get("attrs") or {}).items():
                if not isinstance(k, str) or v in (None, ""):
                    continue
                key_batches[k] += 1
                if name:
                    key_entities[k].add(name)
                if isinstance(v, str):
                    key_values[k].add(v.strip())
    transient = sorted(k for k, n in key_batches.items()
                       if n <= 2 and len(key_entities[k]) <= 2)
    keys = [k for k in key_values if len(key_values[k]) >= 2]
    pairs = []
    for i, k1 in enumerate(keys):
        for k2 in keys[i + 1:]:
            s1, s2 = key_values[k1], key_values[k2]
            inter = len(s1 & s2)
            if inter >= 2 and inter / min(len(s1), len(s2)) >= 0.5:
                pairs.append(sorted([k1, k2]))
    pairs.sort()
    return {"transient": transient, "synonyms": pairs}
