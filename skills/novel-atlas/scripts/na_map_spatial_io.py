# 由 scripts/sync_skills.py 从 scripts/novel_atlas/map/spatial_io.py 生成，请勿手改。
"""spatial.json 双份写回：书根是唯一编辑源，atlas/spatial.json 与 manifest 由脚本生成。"""

import json
from pathlib import Path

from ..book import read_json
from ..store import _count, _sha, atomic_write_text, manifest_path


def write_spatial(book, *, relations, layout, root_doc=None):
    """原子写书根 spatial.json、atlas/spatial.json 与 manifest 的 spatial 切片。"""
    book = Path(book)
    root_sp, atlas_sp = book / "spatial.json", book / "atlas" / "spatial.json"
    if root_doc is None:
        root_doc = read_json(root_sp) if root_sp.is_file() else {
            "meta": {"note": "人工证据化整理"}, "places": [],
            "spatial_relations": list(relations or [])}
    if not isinstance(root_doc, dict):
        raise SystemExit(f"{root_sp} 顶层应为对象")
    doc = dict(root_doc)
    doc["map_layout"] = layout
    value = {"spatial_relations": relations if isinstance(relations, list) else [],
             "map_layout": layout}
    atomic_write_text(root_sp, json.dumps(doc, ensure_ascii=False, indent=2) + "\n")
    atomic_write_text(atlas_sp, json.dumps(value, ensure_ascii=False, indent=1) + "\n")
    mp = manifest_path(book)
    if mp.is_file():
        manifest = read_json(mp)
        manifest.setdefault("slices", {})["spatial"] = {
            "file": "spatial.json", "count": _count(value), "sha256": _sha(value)}
        atomic_write_text(mp, json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
    return root_sp, atlas_sp
