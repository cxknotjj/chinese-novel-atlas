# 由 scripts/sync_skills.py 从 scripts/novel_atlas/collections.py 生成，请勿手改。
"""声明式图鉴：书级声明、用户请求、条目归一与 atlas 快照。

书目录放两份文件：

- `collections.json`（schema `collections/1`）：图鉴声明。每个图鉴有 `id`、`name`、
  抽取口径 `rule` / `examples`、允许来源 `entity_types` / `concept_kinds`、有序
  `fields`（`key` / `type` / `values` / `aliases` / `required`）与来源标注 `origin`
  （`user` / `suggested`）；`assign` 是人工结论（`{图鉴 id: [条目 id 或正名, ...]}`）。
- `collections.request.json`（schema `collections-request/1`，可选）：用户预写的
  类别清单。数组元素可以是类别名字符串，也可以是带覆盖项的对象；其中每个类别都
  必须进入 `collections.json` 且标 `origin: "user"`，缺项由校验报错。

图鉴成员仍是 `entities` / `concepts` 里的条目，只多一个 `collection` 数组标签；
字段值写进条目的 `attrs` 顶层键，旧键由 `aliases` 在 merge 时归一到规范键。
`atlas/collections.json` 快照只保留页面需要的元数据（不含 `rule` / `examples` /
`origin`），无声明书不写这个切片。
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from .enums import CONCEPT_KINDS, ENTITY_TYPES
from .names import norm

DECLARATION_FILE = "collections.json"
REQUEST_FILE = "collections.request.json"
DECLARATION_SCHEMA = "collections/1"
REQUEST_SCHEMA = "collections-request/1"
FIELD_TYPES = ("text", "enum", "number")
ORIGINS = ("user", "suggested")
ID_RE = re.compile(r"^[a-z0-9_]+$")

# 通用 attrs 键：不属于任何图鉴声明，也不算「未声明键」。
# 这些键由既有流程写入或读取（修为 / 势力归属 / 身份 / 状态 / 地图布局开关等）。
GENERIC_ATTR_KEYS = frozenset({
    "修为", "所属", "所属势力", "身份", "状态", "结局", "生死", "驻地",
    "mainStamp", "extent",
})


def _read_json(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        raise SystemExit(f"{path} 读不出来（{e}）。先修好或移走这个文件，再重跑")


def read_declaration(root):
    """读 `<书>/collections.json`；不存在返回 None，坏文件直接停。"""
    p = Path(root) / DECLARATION_FILE
    if not p.is_file():
        return None
    data = _read_json(p)
    if not isinstance(data, dict):
        raise SystemExit(f"{p} 顶层应为 JSON 对象")
    return data


def read_request(root):
    """读 `<书>/collections.request.json`；不存在返回 None。"""
    p = Path(root) / REQUEST_FILE
    if not p.is_file():
        return None
    data = _read_json(p)
    if not isinstance(data, dict):
        raise SystemExit(f"{p} 顶层应为 JSON 对象")
    return data


def _is_str_list(value) -> bool:
    return isinstance(value, list) and all(isinstance(x, str) and x.strip() for x in value)


def declaration_problems(decl, request=None) -> list[str]:
    """返回声明与请求文件的语义问题（空列表表示合法）。"""
    problems: list[str] = []
    if not isinstance(decl, dict):
        return ["collections.json 顶层应为 JSON 对象"]
    if decl.get("schema") != DECLARATION_SCHEMA:
        problems.append(f"collections.json 的 schema 应为 {DECLARATION_SCHEMA}")
    raw_cols = decl.get("collections")
    if not isinstance(raw_cols, list):
        return problems + ["collections.json 的 collections 应为数组"]

    declared = {}
    for i, c in enumerate(raw_cols, 1):
        where = f"collections[{i}]"
        if not isinstance(c, dict):
            problems.append(f"{where} 应为对象")
            continue
        cid = c.get("id")
        if not isinstance(cid, str) or not cid.strip():
            problems.append(f"{where} 缺少 id")
        elif not ID_RE.fullmatch(cid):
            problems.append(f"{where} 的 id 不符合 ^[a-z0-9_]+$：{cid}")
        elif cid in declared:
            problems.append(f"图鉴 id 重复：{cid}")
        else:
            declared[cid] = c
        if not isinstance(c.get("name"), str) or not c.get("name").strip():
            problems.append(f"{where} 缺少 name")
        if c.get("origin") not in ORIGINS:
            problems.append(f"{where} 的 origin 必须是 {' / '.join(ORIGINS)}：{c.get('origin')!r}")
        if "rule" in c and not isinstance(c.get("rule"), str):
            problems.append(f"{where} 的 rule 应为字符串")
        if "examples" in c and not _is_str_list(c.get("examples")):
            problems.append(f"{where} 的 examples 应为字符串数组")
        ets = c.get("entity_types", [])
        if not _is_str_list(ets):
            problems.append(f"{where} 的 entity_types 应为字符串数组")
            ets = []
        bad_ets = sorted(set(ets) - ENTITY_TYPES)
        if bad_ets:
            problems.append(f"{where} 的 entity_types 含未知类型：{'、'.join(bad_ets)}")
        cks = c.get("concept_kinds", [])
        if not _is_str_list(cks):
            problems.append(f"{where} 的 concept_kinds 应为字符串数组")
            cks = []
        bad_cks = sorted(set(cks) - CONCEPT_KINDS)
        if bad_cks:
            problems.append(f"{where} 的 concept_kinds 含未知类别：{'、'.join(bad_cks)}")
        if not ets and not cks:
            problems.append(f"{where} 至少要声明 entity_types 或 concept_kinds 之一")

        fields = c.get("fields", [])
        if not isinstance(fields, list):
            problems.append(f"{where} 的 fields 应为数组")
            fields = []
        keys, alias_owner = set(), {}
        for j, f in enumerate(fields, 1):
            fw = f"{where}.fields[{j}]"
            if not isinstance(f, dict):
                problems.append(f"{fw} 应为对象")
                continue
            key = f.get("key")
            if not isinstance(key, str) or not key.strip():
                problems.append(f"{fw} 缺少 key")
            elif key in keys:
                problems.append(f"{where} 的字段 key 重复：{key}")
            else:
                keys.add(key)
            ftype = f.get("type")
            if ftype not in FIELD_TYPES:
                problems.append(f"{fw} 的 type 必须是 {' / '.join(FIELD_TYPES)}：{ftype!r}")
            if ftype == "enum":
                vals = f.get("values")
                if not _is_str_list(vals) or not vals:
                    problems.append(f"{fw} 是 enum，values 应为非空字符串数组")
                elif len(set(vals)) != len(vals):
                    problems.append(f"{fw} 的 values 有重复项")
            elif "values" in f and f.get("values") not in (None, []):
                problems.append(f"{fw} 不是 enum，不应声明 values")
            if "aliases" in f:
                if not _is_str_list(f.get("aliases")):
                    problems.append(f"{fw} 的 aliases 应为字符串数组")
                else:
                    for a in f["aliases"]:
                        if a == key:
                            continue
                        if a in alias_owner and alias_owner[a] != key:
                            problems.append(f"{where} 的旧键别名「{a}」同时指向 {alias_owner[a]} 与 {key}")
                        alias_owner[a] = key
            if "required" in f and not isinstance(f.get("required"), bool):
                problems.append(f"{fw} 的 required 应为布尔值")
        for a in alias_owner:
            if a in keys:
                problems.append(f"{where} 的旧键别名「{a}」与字段 key 同名")

    assign = decl.get("assign", {})
    if assign is not None:
        if not isinstance(assign, dict):
            problems.append("collections.json 的 assign 应为对象")
        else:
            for cid, targets in assign.items():
                if cid not in declared:
                    problems.append(f"assign 引用了未声明的图鉴：{cid}")
                if not _is_str_list(targets):
                    problems.append(f"assign.{cid} 应为字符串数组（条目 id 或正名）")

    if request is not None:
        if not isinstance(request, dict):
            problems.append("collections.request.json 顶层应为 JSON 对象")
        else:
            if request.get("schema") != REQUEST_SCHEMA:
                problems.append(f"collections.request.json 的 schema 应为 {REQUEST_SCHEMA}")
            raw_req = request.get("collections")
            if not isinstance(raw_req, list):
                problems.append("collections.request.json 的 collections 应为数组")
            else:
                names = {c.get("name"): c for c in raw_cols if isinstance(c, dict)}
                ids = {c.get("id"): c for c in raw_cols if isinstance(c, dict)}
                for k, item in enumerate(raw_req, 1):
                    if isinstance(item, str) and item.strip():
                        label, hit = item.strip(), names.get(item.strip())
                    elif isinstance(item, dict) and isinstance(item.get("name"), str) and item["name"].strip():
                        label = item["name"].strip()
                        hit = ids.get(item.get("id")) if item.get("id") else None
                        hit = hit or names.get(label)
                    else:
                        problems.append(f"collections.request.json 的 collections[{k}] 应为类别名或带 name 的对象")
                        continue
                    if hit is None:
                        problems.append(f"请求的类别「{label}」未出现在 collections.json")
                    elif hit.get("origin") != "user":
                        problems.append(f"请求的类别「{label}」在 collections.json 里 origin 应为 user")
    return problems


def normalize(decl) -> dict:
    """把已通过校验的声明转成内部统一形状。"""
    cols = []
    for raw in (decl.get("collections") or []):
        fields = []
        for f in (raw.get("fields") or []):
            fields.append({
                "key": f["key"],
                "type": f["type"],
                "values": list(f.get("values") or []),
                "aliases": list(f.get("aliases") or []),
                "required": bool(f.get("required")),
            })
        cols.append({
            "id": raw["id"],
            "name": raw["name"],
            "rule": raw.get("rule") or "",
            "examples": list(raw.get("examples") or []),
            "entity_types": list(raw.get("entity_types") or []),
            "concept_kinds": list(raw.get("concept_kinds") or []),
            "fields": fields,
            "origin": raw.get("origin") or "user",
        })
    assign = {}
    for cid, targets in (decl.get("assign") or {}).items():
        assign[cid] = [str(t) for t in (targets or [])]
    return {"collections": cols, "assign": assign}


def load_declaration(root):
    """读声明 + 请求并校验；无声明返回 None，声明有问题直接停（merge / lint / catalog 用）。"""
    decl = read_declaration(root)
    if decl is None:
        return None
    request = read_request(root)
    problems = declaration_problems(decl, request)
    if problems:
        raise SystemExit("collections.json 声明有问题：\n  - " + "\n  - ".join(problems))
    return normalize(decl)


def snapshot(decl_norm: dict) -> list[dict]:
    """`atlas/collections.json` 快照：只留页面需要的元数据。"""
    out = []
    for c in decl_norm["collections"]:
        out.append({
            "id": c["id"],
            "name": c["name"],
            "entity_types": list(c["entity_types"]),
            "concept_kinds": list(c["concept_kinds"]),
            "fields": [
                {"key": f["key"], "type": f["type"], "values": list(f["values"])}
                for f in c["fields"]
            ],
        })
    return out


def field_value(attrs, field):
    """取字段值：规范键优先；没有时认声明的旧键别名（批次阶段可能还在用旧键）。"""
    if not isinstance(attrs, dict):
        return None
    if field["key"] in attrs:
        return attrs[field["key"]]
    for alias in field.get("aliases") or []:
        if alias in attrs:
            return attrs[alias]
    return None


def _normalize_attrs(obj: dict, alias_map: dict) -> int:
    changed = 0
    for alias in [k for k in obj.keys() if k in alias_map]:
        canonical = alias_map[alias]
        if canonical not in obj:
            obj[canonical] = obj[alias]
        del obj[alias]
        changed += 1
    return changed


def apply_declaration(entities: list, concepts: list, decl_norm: dict) -> dict:
    """merge 阶段：套 assign、合并 collection 标签、把旧 attrs 键归一到规范键。

    原地修改 entities / concepts。无声明时不要调用（保持老书产物逐字节不变）。
    返回统计与提示，供 merge 输出。
    """
    stats = {"assigned": 0, "aliases_normalized": 0, "assign_missing": []}
    by_cid = {c["id"]: c for c in decl_norm.get("collections") or []}
    pool = list(entities) + list(concepts)
    by_id = {e.get("id"): e for e in pool if e.get("id")}
    by_name: dict[str, list] = {}
    for e in pool:
        key = norm(e.get("name") or "")
        if key:
            by_name.setdefault(key, []).append(e)

    # 1) assign：人工结论优先。命中条目补进图鉴；未命中条目沿用批次标签。
    for cid, targets in (decl_norm.get("assign") or {}).items():
        if cid not in by_cid:
            continue
        for target in targets:
            entry = by_id.get(target)
            if entry is None:
                hits = by_name.get(norm(target)) or []
                if len(hits) == 1:
                    entry = hits[0]
                elif len(hits) > 1:
                    stats["assign_missing"].append(f"{cid}:{target}（同名多条）")
                    continue
            if entry is None:
                stats["assign_missing"].append(f"{cid}:{target}")
                continue
            tags = entry.get("collection")
            if not isinstance(tags, list):
                tags = []
            if cid not in tags:
                tags = list(tags) + [cid]
                stats["assigned"] += 1
            entry["collection"] = tags

    # 2) collection 数组去重保序；空标签不写空数组
    for e in pool:
        tags = e.get("collection")
        if isinstance(tags, list) and tags:
            clean = []
            for t in tags:
                if isinstance(t, str) and t not in clean:
                    clean.append(t)
            e["collection"] = clean
        else:
            e.pop("collection", None)

    # 3) 字段旧键归一：attrs / attrs_safe / attrs_by_ch 里别名 → 规范键
    for e in pool:
        tags = e.get("collection") or []
        if not tags:
            continue
        alias_map = {}
        for cid in tags:
            c = by_cid.get(cid)
            if not c:
                continue
            for f in c["fields"]:
                for a in f["aliases"]:
                    alias_map.setdefault(a, f["key"])
        if not alias_map:
            continue
        for field in ("attrs", "attrs_safe"):
            obj = e.get(field)
            if isinstance(obj, dict):
                stats["aliases_normalized"] += _normalize_attrs(obj, alias_map)
        by_ch = e.get("attrs_by_ch")
        if isinstance(by_ch, dict):
            for value in by_ch.values():
                if isinstance(value, dict):
                    stats["aliases_normalized"] += _normalize_attrs(value, alias_map)
    return stats
