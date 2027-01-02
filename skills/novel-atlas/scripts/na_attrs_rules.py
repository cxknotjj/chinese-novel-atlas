# 由 scripts/sync_skills.py 从 scripts/novel_atlas/attrs_rules.py 生成，请勿手改。
"""声明式属性键治理：书级 attrs.rules.txt 的解析、剔除与按章快照。

attrs 是自由键值对象，merge 的 absorb() 只增不删，导致同义键/临时状态键长期堆积。
把规则落在书根 `attrs.rules.txt`（首行 `# attrs-rules/1`），它是一份**封闭词表**：
有规则文件时 attrs 只能写词表里的键，merge 前剔除未声明键与临时键、merge 后派生
`attrs_by_ch`，重跑可复现；无规则书的书行为完全不变。

文本行格式（空行与 `#` 注释忽略，节可省略）：

- `[canon]`：规范键一行一个（稳定属性，进入 attrs 与按章快照）。
- `[transient]`：临时键一行一个（允许写，merge 时移除，不进全书 attrs）。
"""

from __future__ import annotations

from collections import Counter, defaultdict
from pathlib import Path

from .batches import batch_index, batch_range, plan_of
from .collections import LAYOUT_ATTR_KEYS

RULES_FILE = "attrs.rules.txt"
LEGACY_RULES_FILE = "attrs.rules.json"
RULES_SCHEMA = "attrs-rules/1"
HEADER_LINE = f"# {RULES_SCHEMA}"
SECTIONS = ("canon", "transient")


def parse_rules_text(text):
    """解析封闭词表文本，返回 `(rules, problems)`；problems 每条带 `第 N 行：`。"""
    lines = text.splitlines()
    first_idx = next((i for i, ln in enumerate(lines) if ln.strip()), None)
    if first_idx is None or lines[first_idx].strip() != HEADER_LINE:
        n = 1 if first_idx is None else first_idx + 1
        return None, [f"第 {n} 行：首行应为 {HEADER_LINE}"]

    problems = []
    canon = []
    transient = []
    seen_keys = set()
    seen_sections = set()
    section = None

    def add_key(key, lineno, bucket):
        if "=" in key:
            problems.append(f"第 {lineno} 行：不支持别名，一行只写一个键名")
            return
        if key in seen_keys:
            problems.append(f"第 {lineno} 行：键「{key}」重复")
            return
        seen_keys.add(key)
        bucket.append(key)

    for idx in range(first_idx + 1, len(lines)):
        lineno = idx + 1
        raw = lines[idx].strip()
        if not raw or raw.startswith("#"):
            continue
        if raw.startswith("["):
            name = raw[1:-1].strip() if raw.endswith("]") else raw[1:].strip()
            if name not in SECTIONS:
                problems.append(f"第 {lineno} 行：未知节 [{name}]")
                section = None
                continue
            if name in seen_sections:
                problems.append(f"第 {lineno} 行：节 [{name}] 重复")
                section = None
                continue
            seen_sections.add(name)
            section = name
            continue
        if section is None:
            problems.append(f"第 {lineno} 行：内容不在任何节内")
            continue
        add_key(raw, lineno, canon if section == "canon" else transient)

    if problems:
        return None, problems
    return {
        "schema": RULES_SCHEMA,
        "canon": canon,
        "transient": transient,
    }, []


def load_rules(root):
    """读 `<书>/attrs.rules.txt`；不存在返回 None，只有旧 json 或文本有坏行直接停。"""
    root = Path(root)
    p = root / RULES_FILE
    if not p.is_file():
        if (root / LEGACY_RULES_FILE).is_file():
            raise SystemExit(
                f"发现旧的 {LEGACY_RULES_FILE}：规则文件已改为 {RULES_FILE}，请转换或删除旧文件")
        return None
    try:
        # 规则文件是人工编辑的：记事本另存、PowerShell 写入的 UTF-8 带 BOM，按 utf-8-sig 读
        text = p.read_text(encoding="utf-8-sig")
    except OSError as e:
        raise SystemExit(f"{p} 读不出来（{e}）。先修好或移走这个文件，再重跑")
    rules, problems = parse_rules_text(text)
    if problems:
        raise SystemExit(f"{RULES_FILE} 声明有问题：\n  - " + "\n  - ".join(problems))
    return rules


def removed_keys(rules):
    """merge 时应从 attrs 移除的键集合（临时键）。"""
    if not rules:
        return set()
    return set(rules.get("transient", []))


def declared_keys(rules):
    """封闭词表允许写的全部键（规范键 + 临时键 + 布局开关）；lint 用来判未声明。"""
    if not rules:
        return set()
    keys = set(rules.get("canon", [])) | set(rules.get("transient", []))
    return keys | set(LAYOUT_ATTR_KEYS)


def clean_attrs(attrs, rules, *, layout_keys=LAYOUT_ATTR_KEYS):
    """按封闭词表剔除临时键与未声明键；无规则时返回浅拷贝。"""
    if not isinstance(attrs, dict):
        return {}
    if not rules:
        return dict(attrs)
    allowed = set(rules.get("canon", [])) | set(rules.get("transient", [])) | set(layout_keys)
    removed = removed_keys(rules)
    return {k: v for k, v in attrs.items()
            if isinstance(k, str) and k in allowed and k not in removed}


def clean_batches(batches, rules):
    """把声明作用到批次实体的 attrs（返回新批次列表，不改入参）。"""
    if not rules:
        return batches
    out = []
    for name, batch in batches:
        nb = dict(batch)
        ents = []
        for e in (batch.get("entities") or []):
            if isinstance(e, dict) and isinstance(e.get("attrs"), dict):
                e = dict(e)
                e["attrs"] = clean_attrs(e["attrs"], rules)
            ents.append(e)
        nb["entities"] = ents
        out.append((name, nb))
    return out


def _batch_ch_range(name, batch, plan=None):
    chapters = [c.get("ch") for c in (batch.get("chapters") or [])
                if isinstance(c.get("ch"), int)]
    if chapters:
        return min(chapters), max(chapters)
    idx = batch_index(name)
    if idx is not None:
        rng = plan.range(idx) if plan is not None else batch_range(idx)
        if rng is not None:
            return rng
    return None, None


def derive_attrs_by_ch(batches, rules, id_resolver, meta=None):
    """从批次序列派生 `{final_id: {str(ch): attrs_snapshot}}`。

    `batches` 为 `[(文件名, JSON 对象)]`，按传入顺序（批次序）处理。
    `id_resolver(rec)` 把批次实体记录映射到最终实体 id，解析不出返回 None。
    每个快照节点是「截至该章每个规范键的最新值」，仅在相对上一节点有变化时记一次，
    与 textAt「取 <=cutoff 最大键的整个对象」的语义一致。
    """
    if not rules:
        return {}
    plan = plan_of(meta) if meta is not None else None
    known = defaultdict(dict)
    snaps = defaultdict(dict)
    for name, batch in batches:
        bstart, bend = _batch_ch_range(name, batch, plan)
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


def attach_attrs_by_ch(ents, batches, rules, id_map, name_map, meta=None):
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

    snaps = derive_attrs_by_ch(batches, rules, resolver, meta)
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
