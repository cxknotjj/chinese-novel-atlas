#!/usr/bin/env python3
# 由 scripts/sync_skills.py 从 scripts/map_organic.py 生成，请勿手改。
"""map_organic.py — 为地图 L1 区块生成固定有机底形（海湾 + 离岸小岛）。

直接覆盖书根 `spatial.json` 的 `map_layout.regions[].polygon`，并写入 `regions[].parts`
（主岛 + 离岸小岛）；缺失区域的 L1 地点会自动补区域壳，不保留原始多边形。
生成后请重跑 merge.py / validate.py / atlas_map.py audit；运行时节点拖出底形会做局部鼓包。

用法：
    python "<SKILL_DIR>/scripts/map_organic.py" --book "output/我的书"
    python "<SKILL_DIR>/scripts/map_organic.py" --book "output/我的书" --regions r_nanjiang,r_qingmaoshan
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _bootstrap  # noqa: E402,F401
from novel_atlas.book import add_book, book_of  # noqa: E402
from novel_atlas.map.organic import apply_organic_layout  # noqa: E402
from novel_atlas.store import atomic_write_text  # noqa: E402


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description="生成 L1 固定有机底形（覆盖 polygon，写入 parts）")
    add_book(ap)
    ap.add_argument("--regions", default="", help="逗号分隔的 region id；默认全部区域（缺失 L1 自动补壳）")
    ap.add_argument("--islands", choices=["auto", "on", "off"], default="auto",
                    help="岛链生成：auto 按区域层级/regions[].islands（默认仅 L1 有）；on 全部生成；off 全部不生成")
    ap.add_argument("--seed", default=None,
                    help="底形生成种子盐值；不传沿用按 region id 派生的固定默认种子，传入后改变主岛/海湾/小岛形状")
    ap.add_argument("--json", action="store_true", help="以 JSON 输出结果")
    return ap


def main() -> int:
    args = build_parser().parse_args()
    book = book_of(args.book)
    sp_path = book / "spatial.json"
    if not sp_path.is_file():
        sp_path = book / "atlas" / "spatial.json"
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
    ids = {x.strip() for x in args.regions.split(",") if x.strip()} or None
    islands = {"auto": None, "on": True, "off": False}[args.islands]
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
