#!/usr/bin/env python3
# 由 scripts/sync_skills.py 从 scripts/preview.py 生成，请勿手改。
"""preview.py — 按段号预览章节正文，核对 chN:pM 坐标。

`seek.py` 要先给关键词才能回原文；抽取时更常见的需求是「把第 1–10 章带段号
打印出来」，直接对着段落写证据坐标。本工具只做这一件事，不读 atlas。

段落口径与 `seek.py` / `validate.py` 一致：段 = 非空行，空行不计；章文件由
`chunk.py` 写入时已剥掉标题行，所以 p1 是正文的第一个非空段落。

用法：
    python "<SKILL_DIR>/scripts/preview.py" --book "output/我的书" --ch 1-10
    python "<SKILL_DIR>/scripts/preview.py" --book "output/我的书" --ch 7 --chars 0
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _bootstrap  # noqa: E402,F401  (支持扁平模块分发形态)
from novel_atlas.book import add_book, book_of, chunk_meta  # noqa: E402
from seek import load_chapters, paragraphs  # noqa: E402


def parse_range(spec, available):
    """把 `1-10` / `7` / `1,3,5-8` 解析成 [(ch, path)]，按章号去重排序。"""
    picked, seen = [], set()
    for part in (spec or "").split(","):
        part = part.strip()
        if not part:
            continue
        m = re.fullmatch(r"(\d+)\s*-\s*(\d+)", part)
        if m:
            lo, hi = int(m.group(1)), int(m.group(2))
            if lo > hi:
                lo, hi = hi, lo
            for ch, path in available:
                if lo <= ch <= hi and ch not in seen:
                    seen.add(ch)
                    picked.append((ch, path))
            continue
        if part.isdigit():
            ch = int(part)
            for num, path in available:
                if num == ch and ch not in seen:
                    seen.add(ch)
                    picked.append((ch, path))
            continue
        raise SystemExit(f"--ch 格式应为 1-10、7 或 1,3,5-8，收到：{part}")
    return sorted(picked)


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description="按段号预览章节正文")
    add_book(ap)
    ap.add_argument("--ch", default="1-10",
                    help="章号或范围：1-10、7、1,3,5-8（默认 1-10）")
    ap.add_argument("--chars", type=int, default=80,
                    help="每段最多显示多少字，0 表示全文（默认 80）")
    return ap


def main():
    args = build_parser().parse_args()
    book = book_of(args.book)
    chapters = parse_range(args.ch, load_chapters(book))
    if not chapters:
        raise SystemExit(f"在 {book / 'chapters'} 下没有找到匹配 --ch {args.ch} 的章节")

    titles = {}
    cm = chunk_meta(book)
    if cm:
        try:
            meta = json.loads(Path(cm).read_text(encoding="utf-8"))
            for c in meta.get("chapters") or []:
                if str(c.get("ch", "")).isdigit():
                    titles[int(c["ch"])] = c.get("title") or ""
        except (OSError, json.JSONDecodeError):
            pass

    for ch, path in chapters:
        paras = paragraphs(path)
        title = titles.get(ch) or path.stem
        print(f"ch{ch} {title}（{len(paras)} 段）")
        for pno, text in paras:
            if args.chars and len(text) > args.chars:
                text = text[:args.chars] + "…"
            print(f"  p{pno}  {text}")
        print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
