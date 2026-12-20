#!/usr/bin/env python3
# 由 scripts/sync_skills.py 从 scripts/map_organic.py 生成，请勿手改。
"""map_organic.py — 为地图 L1 区块生成固定有机底形（海湾 + 离岸小岛）。

直接覆盖书根 `spatial.json` 的 `map_layout.regions[].polygon`，并写入 `regions[].parts`
（主岛 + 离岸小岛）；缺失区域的 L1 地点会自动补区域壳，不保留原始多边形。
生成后请重跑 merge.py / validate.py / atlas_map.py audit；运行时节点拖出底形会做局部鼓包。

可选 `--all` 一键重生成整张 2D 地图：重排全部节点、重生成区块底形/地形/路线曲线/标签，
写回书根 `spatial.json`、`atlas/spatial.json` 与 manifest，并重建页面。

用法：
    python "<SKILL_DIR>/scripts/map_organic.py" --book "output/我的书"
    python "<SKILL_DIR>/scripts/map_organic.py" --book "output/我的书" --regions r_nanjiang,r_qingmaoshan
    python "<SKILL_DIR>/scripts/map_organic.py" --book "output/我的书" --seed 20261221 --all
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _bootstrap  # noqa: E402,F401
from novel_atlas.book import add_book, book_of  # noqa: E402
from novel_atlas.diagnostics import Report  # noqa: E402
from novel_atlas.map import audit_data, find_project_root  # noqa: E402
from novel_atlas.map.organic import apply_organic_layout  # noqa: E402
from novel_atlas.map.regen import regenerate_map_layout  # noqa: E402
from novel_atlas.store import (ALL_DOMAINS, AtlasStore, _count, _sha,  # noqa: E402
                               atomic_write_text, manifest_path)
from novel_atlas.validate import validate  # noqa: E402


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description="生成 L1 固定有机底形（覆盖 polygon，写入 parts）")
    add_book(ap)
    ap.add_argument("--regions", default="", help="逗号分隔的 region id；默认全部区域（缺失 L1 自动补壳）")
    ap.add_argument("--islands", choices=["auto", "on", "off"], default="auto",
                    help="岛链生成：auto 按区域层级/regions[].islands（默认仅 L1 有）；on 全部生成；off 全部不生成")
    ap.add_argument("--seed", default=None,
                    help="底形生成种子盐值；不传沿用按 region id 派生的固定默认种子，传入后改变主岛/海湾/小岛形状")
    ap.add_argument("--all", dest="full", action="store_true",
                    help="可选：一键重新生成整张 2D 地图（节点坐标、区块底形、地形、路线曲线、标签位置），"
                         "写回 atlas 并重建页面；不传只生成区块底形")
    ap.add_argument("--json", action="store_true", help="以 JSON 输出结果")
    return ap


def _run_full(args, book, layout, places, islands) -> int:
    root = find_project_root(str(Path(__file__).resolve().parent.parent))
    new_layout = regenerate_map_layout(layout, places, seed=args.seed, islands=islands)

    atlas_data = dict(AtlasStore(book, needs=ALL_DOMAINS).data)
    atlas_data["map_layout"] = new_layout
    report = audit_data(atlas_data, root)
    rep = Report()
    validate(atlas_data, rep, book=book)
    if report["errors"] or rep.errors:
        for msg in report["errors"]:
            print(f"  x {msg}", file=sys.stderr)
        for rule, msg in rep.errors:
            print(f"  x [{rule}] {msg}", file=sys.stderr)
        print("地图校验失败，未写回任何文件。", file=sys.stderr)
        return 1

    root_sp = book / "spatial.json"
    atlas_sp = book / "atlas" / "spatial.json"
    if root_sp.is_file():
        rdoc = json.loads(root_sp.read_text(encoding="utf-8"))
        rdoc["map_layout"] = new_layout
        atomic_write_text(root_sp, json.dumps(rdoc, ensure_ascii=False, indent=2) + "\n")
    if atlas_sp.is_file():
        value = {"spatial_relations": atlas_data.get("spatial_relations") or [],
                 "map_layout": new_layout}
        atomic_write_text(atlas_sp, json.dumps(value, ensure_ascii=False, indent=1) + "\n")
        mp = manifest_path(book)
        manifest = json.loads(mp.read_text(encoding="utf-8"))
        manifest.setdefault("slices", {})["spatial"] = {
            "file": "spatial.json", "count": _count(value), "sha256": _sha(value)}
        atomic_write_text(mp, json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")

    build_cmd = [sys.executable, str(root / "scripts" / "build.py"), "--book", str(book)]
    proc = subprocess.run(build_cmd, cwd=str(root), capture_output=args.json, text=True)
    if proc.returncode != 0:
        if args.json and proc.stderr:
            print(proc.stderr, file=sys.stderr)
        return proc.returncode

    old_regions = {r.get("id"): r for r in layout.get("regions") or [] if isinstance(r, dict)}
    changed = [r.get("id") for r in new_layout.get("regions") or []
               if isinstance(r, dict) and r != old_regions.get(r.get("id"))]
    out_path = root_sp if root_sp.is_file() else atlas_sp
    result = {
        "ok": True,
        "path": str(out_path),
        "full": True,
        "changed": changed,
        "regions": len(new_layout.get("regions") or []),
        "nodes": len(new_layout.get("nodes") or []),
        "warnings": len(report["warnings"]),
        "built": True,
    }
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(f"已重生成整张地图：{result['regions']} 个区块 · {result['nodes']} 个节点 · "
              f"变更区块 {len(changed)}")
        print(f"写入 {out_path}")
        print(f"重建页面 {book / 'index.html'}")
    return 0


def main() -> int:
    args = build_parser().parse_args()
    if args.full and args.regions:
        print("--all 会重新生成整张地图，不能与 --regions 同用", file=sys.stderr)
        return 2
    book = book_of(args.book)
    root_sp = book / "spatial.json"
    sp_path = root_sp if root_sp.is_file() else book / "atlas" / "spatial.json"
    if not sp_path.is_file():
        print(f"找不到 spatial.json：{book}", file=sys.stderr)
        return 2
    places_path = book / "atlas" / "places.json"
    if not places_path.is_file():
        print(f"找不到 atlas/places.json：{book}", file=sys.stderr)
        return 2
    doc = json.loads(sp_path.read_text(encoding="utf-8"))
    places = json.loads(places_path.read_text(encoding="utf-8"))
    layout = doc.get("map_layout")
    if not isinstance(layout, dict):
        print(f"{sp_path} 里没有 map_layout", file=sys.stderr)
        return 2
    islands = {"auto": None, "on": True, "off": False}[args.islands]
    if args.full:
        return _run_full(args, book, layout, places, islands)
    ids = {x.strip() for x in args.regions.split(",") if x.strip()} or None
    changed = apply_organic_layout(layout, places, region_ids=ids, islands=islands, seed=args.seed)
    if changed:
        atomic_write_text(sp_path, json.dumps(doc, ensure_ascii=False, indent=2) + "\n")
    result = {"ok": True, "path": str(sp_path), "changed": changed}
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(f"已生成 {len(changed)} 个区块：{', '.join(changed) or '无'}")
        print(f"写入 {sp_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
