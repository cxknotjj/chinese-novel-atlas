#!/usr/bin/env python3
# 由 scripts/sync_skills.py 从 scripts/snapshot.py 生成，请勿手改。
"""snapshot.py — 世界模型版本快照 / 重跑对比。

用法：
    python "<SKILL_DIR>/scripts/snapshot.py" --book "output/我的书" --label 500章
    python "<SKILL_DIR>/scripts/snapshot.py" --diff "output/我的书/versions/v1.json" "output/我的书/versions/v2.json"
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _bootstrap  # noqa: E402,F401  (支持扁平模块分发形态)
from novel_atlas.book import add_book, book_of  # noqa: E402
from novel_atlas.store import ALL_DOMAINS, AtlasStore  # noqa: E402
from novel_atlas.versions import create_snapshot, diff_snapshots  # noqa: E402


def build_parser() -> argparse.ArgumentParser:
    """只建 parser，不解析参数；供 MCP / JSON Schema 反射使用。"""
    ap = argparse.ArgumentParser(description="世界模型版本快照 / 快照对比")
    add_book(ap, "书目录（快照写到 <book>/versions/）", required=False)
    ap.add_argument("--label", default="",
                    help="快照标签，之后靠它认版本（如 before-merge）；不给用时间戳")
    ap.add_argument("--diff", nargs=2, metavar=("A", "B"), help="比较两份快照，不读书目录")
    return ap


def main():
    ap = build_parser()
    args = ap.parse_args()

    if args.diff:
        d = diff_snapshots(*args.diff)
        print(json.dumps(d, ensure_ascii=False, indent=2))
        return 0

    if not args.book:
        ap.error("需要 --book（做快照）或 --diff A B（比快照）")
    book = book_of(args.book)
    data = AtlasStore(book, needs=ALL_DOMAINS).data
    snap = create_snapshot(data, book, label=args.label)
    print(f"快照 v{snap['version']} → {snap['path']}")
    print(f"指纹 {snap['fingerprint'][:16]}…")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
