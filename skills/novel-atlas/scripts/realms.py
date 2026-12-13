#!/usr/bin/env python3
# 由 scripts/sync_skills.py 从 scripts/realms.py 生成，请勿手改。
# -*- coding: utf-8 -*-
"""境界体系扫描器（v3）—— 从分章文本反推可比域与族内层次，产出可被逐条反驳的初稿。

为什么长这样：

    v2 的写法是一张通用境界词表 + 一条全局 order 链。词表注定只覆盖见过的书；
    order 链无法表达「两套体系不可比」。v3 换成三条：

    1. 词从语料来：代码只认「等级」这个概念的元词汇与等级单位量词，不认任何具体境界名。
    2. 顺序从关系来：枚举句、上下位句、数词族给边；边给不出的先后就并列，不编。
    3. 产物分层：机器只写 ``realms.scan.json``，人工结论在 ``realms.overrides.json``，
       权威 ``realms.json`` 是两者合成 —— 重扫永远不会冲掉人工结论。

数据形状见 references/schema.md 的 realms 章。用法：

    realms.py --book <书>                  # scan：只打印报告
    realms.py --book <书> write            # 扫描 → scan.json → 合成 realms.json
    realms.py --book <书> synthesize       # 只按 scan + overrides + 待处理清单重新合成
    realms.py --book <书> review           # 待确认清单（按可疑度排序）
    realms.py --book <书> check realms.json
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _bootstrap  # noqa: E402,F401  (支持扁平模块分发形态)
from novel_atlas.book import add_book, add_json, book_of, emit_json  # noqa: E402
from novel_atlas.merge.realms import read_pending  # noqa: E402
from novel_atlas.realms import (OVERRIDES_SCHEMA, SCHEMA_VERSION,  # noqa: E402,F401
                                build_families, build_scan, check, load_chapters,
                                next_default_name, read_overrides, read_scan,
                                realm_id, report, review, synthesize,
                                write_synthesized)
from novel_atlas.realms.frames import (BACKUP_FILE, OVERRIDES_FILE,  # noqa: E402,F401
                                       REALMS_FILE, SCAN_FILE)

def build_parser():
    """只建 parser，不解析参数；供 MCP / JSON Schema 反射使用。"""
    ap = argparse.ArgumentParser(
        description="扫描境界体系：产出 scan 层 / 合成权威 / 校验",
        epilog="不带子命令时等同 scan（只打印，不写文件）。")
    add_book(ap, required=False)
    sub = ap.add_subparsers(dest="mode", metavar="{scan,write,synthesize,review,check}")
    sub.add_parser("scan", help="只扫描并打印报告（默认，不写文件）")
    sub.add_parser("write", help="扫描 → realms.scan.json → 合成 realms.json")
    sub.add_parser("synthesize", help="只按 scan + overrides 重新合成 realms.json")
    sub.add_parser("review", help="按可疑度列出待确认项与低置信候选")
    p_check = sub.add_parser("check", help="分级校验 realms.json")
    p_check.add_argument("spec", nargs="?", default="",
                         help="体系文件路径（相对书目录或绝对路径）")
    add_json(ap)
    for _p in sub.choices.values():
        add_json(_p, hidden=True)
        add_book(_p, hidden=True)
        _p.set_defaults(needs_book=True)
    return ap


def main():
    ap = build_parser()
    args = ap.parse_args()
    if not getattr(args, "book", None):
        ap.error("--book 需要书目录，例如 --book output/某书")
    if not args.mode:
        args.mode = "scan"
    book = book_of(args.book)

    if args.mode == "check":
        spec = Path(args.spec or REALMS_FILE)
        if not spec.is_absolute() and not spec.is_file():
            spec = book / spec
        return check(book, spec, as_json=args.json)

    if args.mode == "review":
        review(book)
        return 0

    if args.mode == "synthesize":
        out, path = write_synthesized(book, read_scan(book), read_overrides(book),
                                      read_pending(book))
        if args.json:
            emit_json("realms synthesize", book, 0, realms=len(out["realms"]),
                      families=len(out["families"]), file=str(path) if path else None)
            return 0
        if path:
            print(f"权威文件  {path}（{len(out['families'])} 个可比域 · "
                  f"{len(out['realms'])} 级）")
        else:
            print("权威文件  未生成（没有任何境界条目）")
        return 0

    chapters = load_chapters(book)
    scan = build_scan(chapters)
    scan["meta"] = {"comment": "", "book": str(book),
                    "chapters_analyzed": len(chapters), "notes": [], "evidence": []}

    if args.mode == "write":
        scan_path = Path(book) / SCAN_FILE
        scan_path.write_text(json.dumps(scan, ensure_ascii=False, indent=2) + "\n",
                             encoding="utf-8")
        out, spec_path = write_synthesized(book, scan, read_overrides(book), read_pending(book))
        if args.json:
            emit_json("realms write", book, 0, chapters=len(chapters),
                      families=len(scan["families"]), realms=len(scan["realms"]),
                      excluded=len(scan["excluded"]), scan_file=str(scan_path),
                      realms_file=str(spec_path) if spec_path else None,
                      realms_state="written" if spec_path else "empty",
                      warnings=scan.get("warnings") or [])
            return 0
        report(scan)
        print(f"\n扫描层  {scan_path}")
        if spec_path:
            print(f"权威文件  {spec_path}（{len(out['families'])} 个可比域 · "
                  f"{len(out['realms'])} 级）")
            pend = sum(1 for r in out["realms"] if not r.get("verified"))
            if pend:
                print(f"  其中 {pend} 条未核实：realms.py --book \"{book}\" review")
        else:
            print("权威文件  未生成（本次没有识别出境界）")
        return 0

    if args.json:
        emit_json("realms scan", book, 0, chapters=len(chapters),
                  families=scan["families"], realms=scan["realms"],
                  excluded=scan["excluded"], warnings=scan["warnings"])
        return 0
    report(scan)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
