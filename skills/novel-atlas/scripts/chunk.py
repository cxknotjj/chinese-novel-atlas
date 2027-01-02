#!/usr/bin/env python3
# 由 scripts/sync_skills.py 从 scripts/chunk.py 生成，请勿手改。
"""chunk.py — 把整本小说切成章节文件。支持 .txt / .md / .epub。

设计原则：**不假设任何一本书的格式**。

网文 txt 的章节标题千奇百怪，硬编码一种正则必然失效。这里用「模式库 + 自动探测 + 兜底」：

1. 内置 7 种常见模式，逐一对全文扫描
2. 按「命中数 / 章号递增率 / 章长合理性」给每种模式打分
3. 选分最高的模式切分
4. 全都不合格时，按固定字数切（并明确告知）

编码自动探测（utf-8 / gb18030 / gbk / big5 / utf-16），epub 按 OPF spine 顺序读正文。

退出码：0 至少写出一章（允许有短章被 --min-chars 跳过）；1 一章都没写出。

用法：
    python "<SKILL_DIR>/scripts/chunk.py" --book "output/我的书" --src "<文件路径>"
    python "<SKILL_DIR>/scripts/chunk.py" --book "output/我的书" --src "<文件路径>" --limit 100
    python "<SKILL_DIR>/scripts/chunk.py" --book "output/我的书" --src "<文件路径>" --range ch1-ch50
    python "<SKILL_DIR>/scripts/chunk.py" --book "output/我的书" --src "我的书.epub"
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _bootstrap  # noqa: E402,F401  (支持扁平模块分发形态)
from novel_atlas.batches import BATCH_CHAPTERS  # noqa: E402
from novel_atlas.book import add_book, add_json  # noqa: E402
from novel_atlas.chunking import (build_chunks, build_meta, emit_result,  # noqa: E402
                                  identify, load_lines, print_report, save_meta,
                                  write_batch_texts, write_chapters)
from novel_atlas.chunking.rules import parse_range  # noqa: E402

def build_parser() -> argparse.ArgumentParser:
    """只建 parser，不解析参数；供 MCP / JSON Schema 反射使用。"""
    ap = argparse.ArgumentParser(description="把整本小说切成章节文件（写入书目录）")
    add_book(ap, "书目录（不存在会自动创建）")
    ap.add_argument("--src", required=True, help="原文文件（.txt / .md / .epub）")
    ap.add_argument("--limit", type=int, default=0,
                    help="只保留前 N 章（--range ch1-chN 的简写，两者不能同时用）")
    ap.add_argument("--range", dest="chapter_range", default="",
                    help="只保留指定章段，如 ch1-ch50 / ch50- / -ch50")
    ap.add_argument("--min-chars", type=int, default=300,
                    help="少于这么多字的章直接丢弃（默认 300；短篇/样章用 0）")
    ap.add_argument("--mode", default="", help="强制指定模式名，跳过自动探测")
    ap.add_argument("--batch-chars", type=int, default=0,
                    help="每批正文最多多少非空白字符（默认 0 不限；长章书可设 20000–30000，批界不切章）")
    ap.add_argument("--batch-chapters", type=int, default=BATCH_CHAPTERS,
                    help=f"每批最多章数（默认 {BATCH_CHAPTERS}，最小 1）")
    ap.add_argument("--quiet", action="store_true", help="不打印逐章明细，只留最终统计")
    add_json(ap)
    return ap


def main():
    ap = build_parser()
    args = ap.parse_args()
    if args.batch_chars < 0:
        ap.error("--batch-chars 不能为负数（0 表示不限字数）")
    if args.batch_chapters < 1:
        ap.error("--batch-chapters 必须 ≥ 1")

    lines, enc = load_lines(args.src)
    name, desc, hits, diag, used_fallback, absorbed = identify(lines, args.mode)

    chunks, renumbered = build_chunks(hits, lines)
    # 前言：第一个章节标题之前的内容（简介、序、盗版声明）
    front = ""
    if hits and hits[0]["line"] > 0:
        front = "\n".join(lines[:hits[0]["line"]]).strip()
    total_found = len(chunks)   # 全书识别到的章数（limit 之前）

    if args.chapter_range and args.limit:
        raise SystemExit("--range 与 --limit 不能同时使用")
    if args.chapter_range:
        start, end = parse_range(args.chapter_range)
        chunks = [c for c in chunks if start <= c["num"] <= end]
    elif args.limit:
        chunks = [c for c in chunks if c["num"] <= args.limit]

    # 书目录不存在就建（chunk 是整条链路的起点）：--book output/某书
    work_dir = Path(args.book).expanduser()
    if work_dir.exists() and not work_dir.is_dir():
        raise SystemExit(f"--book 要传书目录，不是文件：{work_dir}\n"
                         f"  正确写法：--book {work_dir.parent}")
    work_dir.mkdir(parents=True, exist_ok=True)
    work_dir = work_dir.resolve()

    records, total, skipped, dropped, ch_dir = write_chapters(
        work_dir, chunks, front, args.min_chars)
    # 派生：按分批划分把每批原文合并成一个文件，子 agent 一次 Read（不进 chunk-meta）
    batch_texts = write_batch_texts(work_dir, records,
                                    args.batch_chars, args.batch_chapters)
    ctx = {
        "src": args.src, "enc": enc, "name": name, "desc": desc,
        "used_fallback": used_fallback, "diag": diag, "total_found": total_found,
        "records": records, "skipped": skipped, "dropped": dropped,
        "absorbed": absorbed, "renumbered": renumbered, "total": total,
        "front": front, "chunks": chunks, "quiet": args.quiet,
        "forced": bool(args.mode), "min_chars": args.min_chars,
        "limit": args.limit, "chapter_range": args.chapter_range, "mode": args.mode,
        "batch_chars": args.batch_chars, "batch_chapters": args.batch_chapters,
        "batch_texts": batch_texts,
    }
    meta = build_meta(ctx)
    meta["_chunks"], meta["_min"] = len(chunks), args.min_chars

    if not records:
        if args.json:
            return emit_result(work_dir, meta)
        print_report(ctx, meta, ch_dir)
        return 1

    save_meta(work_dir, {k: v for k, v in meta.items() if not k.startswith("_")})

    if args.json:
        return emit_result(work_dir, meta)

    print_report(ctx, meta, ch_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
