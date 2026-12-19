#!/usr/bin/env python3
# 由 scripts/sync_skills.py 从 scripts/place_types.py 生成，请勿手改。
"""place_types.py — 检查/推导地点语义类型 `places[].type`。

`type` 决定地图自动配图从哪类素材里挑图（素材清单的 `place_type`）。它可由
抽取 agent 在批次里直接写，也可以由本脚本在合并后按「显式配图素材 → 地名
规则」回填；L1 的 continent / ocean / realm 仍由 `branch` 表达，不写 type。

1. `check`：只体检，列出已有 / 可推导 / 名称看不出类型的地点。
2. `write`：把可推导的 type 写回 `atlas/places.json`，并更新 manifest 校验和。

用法：
    python "<SKILL_DIR>/scripts/place_types.py" --book output/{书名}
    python "<SKILL_DIR>/scripts/place_types.py" --book output/{书名} write --report output/{书名}/place-types.md
"""

from __future__ import annotations

import argparse
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _bootstrap  # noqa: E402,F401  (支持扁平模块分发形态)
from novel_atlas.book import add_book, add_json, book_of, emit_json  # noqa: E402
from novel_atlas.places.place_types import (load_asset_place_types, plan,  # noqa: E402
                                            write_back)
from novel_atlas.store import ALL_DOMAINS, AtlasStore  # noqa: E402


def build_parser() -> argparse.ArgumentParser:
    """只建 parser，不解析参数；供 MCP / JSON Schema 反射使用。"""
    ap = argparse.ArgumentParser(
        description="检查/推导地点语义类型 places[].type",
        epilog="不带子命令时等同 check（只读，不改 atlas/）。")
    add_book(ap, required=False)
    sub = ap.add_subparsers(dest="mode", metavar="{check,write}")

    p_check = sub.add_parser("check", help="只体检：列出已有/可推导/未命中类型的地点")
    p_check.add_argument("--report", default="", help="把逐条结果写成 markdown")
    p_check.add_argument("--quiet", action="store_true", help="不打印逐条清单")

    p_write = sub.add_parser("write", help="把可推导的 places[].type 写回 atlas/")
    p_write.add_argument("--report", default="", help="把逐条结果写成 markdown")

    add_json(ap)
    for _p in sub.choices.values():
        add_json(_p, hidden=True)
        add_book(_p, hidden=True)
        _p.set_defaults(needs_book=True)
    return ap


def _report(rows, path: Path) -> None:
    lines = ["# 地点语义类型推导报告", "",
             "| 地点 | 名称 | L | 类型 | 动作 | 依据 |", "|---|---|---|---|---|---|"]
    for p, got, why, action in rows:
        lines.append(f"| `{p.get('id', '')}` | {p.get('name', '')} | "
                     f"{p.get('level', '-')} | {got or '—'} | {action} | {why} |")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")


def main() -> int:
    ap = build_parser()
    args = ap.parse_args()
    if not getattr(args, "book", None):
        ap.error("--book 需要书目录，例如 --book output/某书")
    if not args.mode:
        args.mode = "check"

    book = book_of(args.book)
    data = AtlasStore(book, needs=ALL_DOMAINS).data
    places = data.get("places") or []
    rows = plan(places, data.get("map_layout") or {}, load_asset_place_types())
    counts = Counter(action for _p, _got, _why, action in rows)
    invalid = [r for r in rows if r[3] == "invalid"]

    saved = sys.stdout
    if args.json:
        sys.stdout = sys.stderr

    if not getattr(args, "quiet", False):
        for p, got, why, action in rows:
            if action in ("set", "invalid", "unknown"):
                print(f"  {action:<8} {p.get('id', ''):<26} {p.get('name', ''):<12} "
                      f"{got or '-':<9} {why}")
    print(f"地点语义类型：共 {len(rows)} 个地点 · 已有 {counts['keep']} · 可推导 {counts['set']}"
          f" · 未命中 {counts['unknown']} · L1 跳过 {counts['skip']} · 越界 {counts['invalid']}")

    written = 0
    if args.mode == "write":
        written = write_back(book, data, rows)
        print(f"  已写回 {written} 个地点" if written else "  无需改动")

    if args.report:
        _report(rows, Path(args.report))
        print(f"  报告 {args.report}")

    code = 1 if invalid else 0
    if args.json:
        sys.stdout = saved
        emit_json(f"place_types {args.mode}", book, code,
                  total=len(rows), existing=counts["keep"], derivable=counts["set"],
                  unknown=counts["unknown"], skipped=counts["skip"],
                  invalid=counts["invalid"], written=written if args.mode == "write" else None,
                  report_file=args.report or None,
                  items=[{"id": p.get("id"), "name": p.get("name"),
                          "level": p.get("level"), "type": got, "action": action,
                          "why": why} for p, got, why, action in rows])
    return code


if __name__ == "__main__":
    raise SystemExit(main())
