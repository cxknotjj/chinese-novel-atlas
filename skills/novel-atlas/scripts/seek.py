#!/usr/bin/env python3
# 由 scripts/sync_skills.py 从 scripts/seek.py 生成，请勿手改。
"""seek.py — 回原文的唯一入口：关键词查找（不带子命令），或按段号打印正文（`show`）。

给 novel-atlas 的 ask 流程用的最后一步：结构化数据里查不到时，回原文找坐标，
但**不要把整章塞进上下文**。抽取时要对着段落写证据坐标，用 `show` 把第 1–10 章
带段号打印出来；它只读 `chapters/`，不读 atlas。

坐标格式与 schema 一致：ch12:p8 = 第 12 章第 8 段（段 = 非空行，空行不计）。
章文件由 chunk.py 写入时已剥掉标题行，因此 p1 是正文第一个非空段落。

用法：
    python "<SKILL_DIR>/scripts/seek.py" --book "output/我的书" --keyword "信物" --context 2
    python "<SKILL_DIR>/scripts/seek.py" --book "output/我的书" --keyword "筑基" --chapter-range 50-100 --json
    python "<SKILL_DIR>/scripts/seek.py" --book "output/我的书" show --ch 1-10
    python "<SKILL_DIR>/scripts/seek.py" --book "output/我的书" show --ch 7 --chars 0
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _bootstrap  # noqa: E402,F401  (支持扁平模块分发形态)
from novel_atlas.book import (add_book, book_of, chapter_files,  # noqa: E402
                              chapters_dir, chunk_meta)

DEFAULT_CONTEXT = 2
DEFAULT_LIMIT = 20


def load_chapters(book):
    return chapter_files(chapters_dir(book))


def paragraphs(path):
    """章内的非空段落 → [(段号, 文本)]。

    段号是「第几个非空行」，空行不计：证据坐标 chN:pM 与 validate.py 的越界检查
    都是这一口径。以前这里给的是物理行号，段间有空行的章会对不上段，
    后半章的坐标还会被判越界。
    """
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    return list(enumerate((ln.strip() for ln in lines if ln.strip()), 1))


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
    """只建 parser，不解析参数；供 MCP / JSON Schema 反射使用。"""
    ap = argparse.ArgumentParser(
        description="在分章原文里定位关键词并回坐标；show 按段号打印正文",
        epilog="不带子命令 = 关键词查找（--keyword 必填）；--json 只用于关键词查找。")
    add_book(ap, required=False)
    ap.add_argument("--keyword", help="要找的词或句子（关键词查找必填）")
    ap.add_argument("--context", type=int, default=DEFAULT_CONTEXT, help="命中段前后各取几段")
    ap.add_argument("--limit", type=int, default=DEFAULT_LIMIT, help="最多返回多少处命中")
    ap.add_argument("--chapter-range", default="", help="如 50-100")
    ap.add_argument("--ignore-case", action="store_true", help="英文忽略大小写")
    ap.add_argument("--json", action="store_true", help="以 JSON 输出命中数组，便于程序读取")
    sub = ap.add_subparsers(dest="mode")
    p_show = sub.add_parser("show", help="按段号打印章节正文，核对 chN:pM 坐标")
    p_show.add_argument("--ch", default="1-10",
                        help="章号或范围：1-10、7、1,3,5-8（默认 1-10）")
    p_show.add_argument("--chars", type=int, default=80,
                        help="每段最多显示多少字，0 表示全文（默认 80）")
    add_book(p_show, hidden=True)
    # 顶层的参数里只有 --book 对 show 也成立，其余属于不带子命令的关键词查找。
    # --book / --keyword 在 argparse 上设不了 required（show 那条路不需要它们）：
    # 由 main() 判必填，bare_required 让反射出的 schema 仍把它们当必填。
    p_show.set_defaults(needs_book=True, shared=("book",))
    ap.set_defaults(bare_required=("book", "keyword"))
    return ap


def show(args) -> int:
    """按段号打印正文（原 preview.py）。"""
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


def search(args) -> int:
    """关键词查找：返回命中位置和前后几段。"""
    book = book_of(args.book)

    lo, hi = 1, 10 ** 9
    if args.chapter_range:
        m = re.match(r"(\d+)\s*-\s*(\d+)", args.chapter_range)
        if not m:
            raise SystemExit("--chapter-range 格式应为 50-100")
        lo, hi = int(m.group(1)), int(m.group(2))

    needle = args.keyword.lower() if args.ignore_case else args.keyword
    hits = []
    for ch, path in load_chapters(book):
        if not (lo <= ch <= hi):
            continue
        paras = paragraphs(path)
        for idx, (pno, text) in enumerate(paras):
            hay = text.lower() if args.ignore_case else text
            if needle not in hay:
                continue
            before = paras[max(0, idx - args.context):idx]
            after = paras[idx + 1:idx + 1 + args.context]
            hits.append({
                "coordinate": f"ch{ch}:p{pno}",
                "ch": ch, "p": pno,
                "text": text,
                "before": [t for _, t in before],
                "after": [t for _, t in after],
            })
            if len(hits) >= args.limit:
                break
        if len(hits) >= args.limit:
            break

    if args.json:
        print(json.dumps(hits, ensure_ascii=False, indent=2))
    else:
        print(f"「{args.keyword}」命中 {len(hits)} 处"
              + ("（已截断，用 --limit 调整）" if len(hits) >= args.limit else ""))
        for h in hits:
            print(f"\n— {h['coordinate']} —")
            for line in h["before"]:
                print(f"  … {line[:100]}")
            print(f"  ▸ {h['text']}")
            for line in h["after"]:
                print(f"  … {line[:100]}")
    return 0 if hits else 1


def main():
    ap = build_parser()
    args = ap.parse_args()
    if not getattr(args, "book", None):
        ap.error("--book 需要书目录，例如 --book output/某书")
    if args.mode == "show":
        # 关键词查找的开关对 show 没有意义：按「开关只属于注册它的那条路径」在解析后拒绝，
        # 不静默忽略。是否传过按默认值判断。
        stray = [flag for flag, given in (
            ("--keyword", args.keyword),
            ("--context", args.context != DEFAULT_CONTEXT),
            ("--limit", args.limit != DEFAULT_LIMIT),
            ("--chapter-range", args.chapter_range),
            ("--ignore-case", args.ignore_case),
            ("--json", args.json)) if given]
        if stray:
            ap.error(f"{' '.join(stray)} 只用于关键词查找；show 只接受 --ch / --chars")
        return show(args)
    if not args.keyword:
        ap.error("关键词查找需要 --keyword；按段号看正文用 show --ch")
    return search(args)


if __name__ == "__main__":
    sys.exit(main())
