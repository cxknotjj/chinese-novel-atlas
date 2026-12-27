# 由 scripts/sync_skills.py 从 scripts/novel_atlas/merge/briefs.py 生成，请勿手改。
"""合并分析期首现简介批次 `out/briefs-*.json` 为检查点。

分析期（`out/batch-NN.json` 同一步）把首次登场条目的首现简介写进
`out/briefs-NN.json`；merge 把引用解析到最终 id（实体走 `id_map`，地点 / 概念
按规范名映射到归并后的 id），与书根 `entity_briefs.json` 的检查点合并（按
`(entity, ch)` 覆盖、保留 profile 记录），并写回书根与 atlas 切片。
"""

from __future__ import annotations

import copy

from ..briefs.core import merge_checkpoints
from ..mentions import parse_para_coord
from ..names import norm, place_id
from ..refs import ENTITY_FORMS, EntityIndex


def strip_residual_desc(batches, brief_nums):
    """新式批次（同批号有 briefs-NN.json）里残留的 desc 不进产物；返回清理条数。"""
    from ..batches import batch_index

    removed = 0
    for name, batch in batches or []:
        if not isinstance(batch, dict):
            continue
        if batch_index(name) not in brief_nums:
            continue
        for key in ("entities", "places", "concepts"):
            for item in batch.get(key) or []:
                if isinstance(item, dict) and "desc" in item:
                    item.pop("desc", None)
                    removed += 1
    return removed


def _place_map(batches, places):
    by_name = {}
    for p in places or []:
        if isinstance(p, dict) and p.get("id"):
            by_name.setdefault(norm(p.get("name") or ""), str(p["id"]))
    out = {}
    for _name, batch in batches or []:
        if not isinstance(batch, dict):
            continue
        for p in batch.get("places") or []:
            if not isinstance(p, dict):
                continue
            raw_name = str(p.get("name") or "").strip()
            fid = by_name.get(norm(raw_name))
            if not fid:
                continue
            if p.get("id"):
                out[str(p["id"])] = fid
            if raw_name:
                out.setdefault(place_id(raw_name), fid)
    return out


def _concept_map(batches, concepts):
    by_key = {}
    for c in concepts or []:
        if not isinstance(c, dict) or not c.get("id"):
            continue
        kind = c.get("kind") or "technique"
        fid = str(c["id"])
        for n in [c.get("name")] + list(c.get("aliases") or []):
            nk = norm(str(n or ""))
            if nk:
                by_key.setdefault((kind, nk), fid)
    out = {}
    for _name, batch in batches or []:
        if not isinstance(batch, dict):
            continue
        for c in batch.get("concepts") or []:
            if not isinstance(c, dict) or not c.get("id"):
                continue
            kind = c.get("kind") or "technique"
            fid = by_key.get((kind, norm(c.get("name") or "")))
            if fid:
                out[str(c["id"])] = fid
    return out


def _normalize_checkpoint(item, entity_id):
    coords = []
    for raw in item.get("coords") or []:
        parsed = parse_para_coord(raw)
        if parsed and parsed[2] not in coords:
            coords.append(parsed[2])
    coords.sort(key=lambda s: parse_para_coord(s)[:2])
    return {
        "entity": entity_id,
        "ch": item.get("ch"),
        "window": list(item.get("window") or []),
        "summary": str(item.get("summary") or "").strip(),
        "coords": coords,
    }


def merge_analysis_briefs(brief_docs, batches, ents, places, concepts, id_map):
    """把全部 brief_docs 的首现检查点解析到最终 id；返回检查点列表。"""
    index_all = EntityIndex.from_batches(batches, include_domains=True)
    final_ent = {str(e["id"]) for e in ents or [] if isinstance(e, dict) and e.get("id")}
    final_place = {str(p["id"]) for p in places or [] if isinstance(p, dict) and p.get("id")}
    final_concept = {str(c["id"]) for c in concepts or [] if isinstance(c, dict) and c.get("id")}
    final_all = final_ent | final_place | final_concept
    place_map = _place_map(batches, places)
    concept_map = _concept_map(batches, concepts)

    def resolve(ref):
        bid = index_all.ref_domain(ref, ENTITY_FORMS)
        if not bid:
            return None
        domain = index_all.domains.get(bid)
        if domain == "entities":
            fid = id_map.get(bid, bid)
            return fid if fid in final_ent else None
        if domain == "places":
            fid = place_map.get(bid)
            if fid in final_place:
                return fid
            return bid if bid in final_place else None
        if domain == "concepts":
            fid = concept_map.get(bid)
            if fid in final_concept:
                return fid
            return bid if bid in final_concept else None
        if bid in final_all:
            return bid
        fid = id_map.get(bid)
        return fid if fid in final_ent else None

    incoming = []
    for _num, _name, doc in brief_docs or []:
        for item in (doc or {}).get("briefs") or []:
            if not isinstance(item, dict):
                continue
            fid = resolve(item.get("entity"))
            if not fid:
                continue
            incoming.append(_normalize_checkpoint(item, fid))
    return incoming


def combine_brief_records(existing_checkpoints, incoming, id_map, alive_ids):
    """重映射已有检查点并合并新首现检查点（按 (entity, ch) 覆盖）。"""
    from ..briefs import remap_briefs_for_merge

    remapped = remap_briefs_for_merge(existing_checkpoints or [], id_map, alive_ids)
    return merge_checkpoints(remapped, incoming or [])
