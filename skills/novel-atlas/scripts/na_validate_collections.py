# 由 scripts/sync_skills.py 从 scripts/novel_atlas/validate/collections.py 生成，请勿手改。
"""图鉴：声明与快照一致、成员标签与字段值校验。

声明文件在书根（`collections.json` / `collections.request.json`），页面用的快照在
`atlas/collections.json`；这里把两边对上，并按声明校验 `entities` / `concepts` 的
`collection` 标签与图鉴字段。无声明书不会产生任何诊断。
"""

from __future__ import annotations

from novel_atlas.collections import (GENERIC_ATTR_KEYS, declaration_problems,
                                     field_value, normalize, read_declaration,
                                     read_request, snapshot)
from novel_atlas.names import norm


def _is_number(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def check_collections(data, report, book=None):
    snap = data.get("collections")
    if book is not None:
        decl = read_declaration(book)
        request = read_request(book)
        if decl is not None:
            problems = declaration_problems(decl, request)
            for msg in problems:
                report.err("图鉴", msg)
            if not problems:
                decl_norm = normalize(decl)
                expected = snapshot(decl_norm)
                if expected and snap != expected:
                    report.err("图鉴",
                               "atlas/collections.json 与书目录 collections.json 不一致；"
                               "先重跑 merge")
                if not expected and snap:
                    report.err("图鉴",
                               "collections.json 没有图鉴声明，atlas 却有 collections 切片；"
                               "删除声明后重跑 merge")
                _check_assign(decl_norm, data, report)
        elif request is not None:
            report.err("图鉴", "存在 collections.request.json，但缺少 collections.json 声明")
        elif snap:
            report.err("图鉴", "atlas 有 collections 切片，但书目录缺少 collections.json 声明")

    by_id = {}
    if snap is not None:
        if not isinstance(snap, list):
            report.err("图鉴", "collections 切片应为数组")
            snap = []
        for c in snap:
            if not isinstance(c, dict) or not c.get("id") or not c.get("name"):
                report.err("图鉴", f"collections 切片条目缺 id / name：{str(c)[:60]}")
                continue
            if c["id"] in by_id:
                report.err("图鉴", f"collections 切片 id 重复：{c['id']}")
                continue
            by_id[c["id"]] = c

    for coll_key, items in (("entities", data.get("entities") or []),
                            ("concepts", data.get("concepts") or [])):
        for e in items:
            if not isinstance(e, dict) or "collection" not in e:
                continue
            ident = e.get("id") or e.get("name") or "?"
            tags = e.get("collection")
            if not isinstance(tags, list) or any(
                    not isinstance(t, str) or not t.strip() for t in tags):
                report.err("图鉴", f"{coll_key} 条目 {ident} 的 collection 应为字符串数组")
                continue
            if not tags:
                continue
            attrs = e.get("attrs") if isinstance(e.get("attrs"), dict) else {}
            allowed_keys = set(GENERIC_ATTR_KEYS)
            names = []
            for cid in dict.fromkeys(tags):
                c = by_id.get(cid)
                if c is None:
                    report.err("图鉴", f"{coll_key} 条目 {ident} 引用了未声明的图鉴：{cid}")
                    continue
                names.append(c.get("name") or cid)
                if coll_key == "entities":
                    if e.get("type") not in (c.get("entity_types") or []):
                        report.err("图鉴",
                                   f"实体 {ident}（type={e.get('type')}）不在图鉴"
                                   f"「{c.get('name')}」允许的来源内")
                elif e.get("kind") not in (c.get("concept_kinds") or []):
                    report.err("图鉴",
                               f"概念 {ident}（kind={e.get('kind')}）不在图鉴"
                               f"「{c.get('name')}」允许的来源内")
                for f in c.get("fields") or []:
                    key = f.get("key")
                    allowed_keys.add(key)
                    allowed_keys.update(f.get("aliases") or [])
                    val = field_value(attrs, f)
                    if f.get("required") and (val is None or (
                            isinstance(val, str) and not val.strip())):
                        report.err("图鉴",
                                   f"{coll_key} 条目 {ident} 缺少图鉴「{c.get('name')}」"
                                   f"的必填字段「{key}」")
                        continue
                    if val is None:
                        continue
                    if f.get("type") == "enum" and val not in (f.get("values") or []):
                        report.err("图鉴",
                                   f"{coll_key} 条目 {ident} 的「{key}」={val!r} 不在图鉴"
                                   f"「{c.get('name')}」的枚举里")
                    elif f.get("type") == "number" and not _is_number(val):
                        report.err("图鉴",
                                   f"{coll_key} 条目 {ident} 的「{key}」应为数值，当前 {val!r}")
            if names:
                for k in attrs:
                    if k not in allowed_keys:
                        report.warn("图鉴",
                                    f"{coll_key} 条目 {ident} 的 attrs 键「{k}」未在图鉴"
                                    f"「{'、'.join(names)}」声明中")


def _check_assign(decl_norm, data, report):
    """assign 里的目标找不到对应条目时给提示，避免人工结论静默失效。"""
    pool = list(data.get("entities") or []) + list(data.get("concepts") or [])
    ids = {e.get("id") for e in pool if isinstance(e, dict) and e.get("id")}
    names = {}
    for e in pool:
        if isinstance(e, dict) and e.get("name"):
            names.setdefault(norm(e["name"]), []).append(e.get("id"))
    for cid, targets in (decl_norm.get("assign") or {}).items():
        for target in targets:
            if target in ids:
                continue
            hits = names.get(norm(target)) or []
            if len(hits) != 1:
                why = "同名多条" if len(hits) > 1 else "找不到"
                report.warn("图鉴", f"assign.{cid} 的「{target}」在 atlas 里{why}对应条目")
