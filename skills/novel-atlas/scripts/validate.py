#!/usr/bin/env python3
# 由 scripts/sync_skills.py 从 scripts/validate.py 生成，请勿手改。
"""validate.py — 按 references/schema.md 与 references/schema-spatial.md 的规则校验 atlas 档案。

schema 是契约，这个脚本是契约的执行者。校验不通过时**不要手改数据蒙混过去**，
先判断是抽取错了还是契约该改。

规则实现按域放在 `novel_atlas/validate/`（schema / refs / places / realms /
evidence），本文件只做 CLI：读档案、跑校验、渲染终端与 --json。

用法：
    python "<SKILL_DIR>/scripts/validate.py" --book "output/我的书"
    python "<SKILL_DIR>/scripts/validate.py" --book "output/我的书" --strict   # 警告也算失败

退出码：0 通过（可能有警告） / 1 有错误
"""

import argparse
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _bootstrap  # noqa: E402,F401  (支持扁平模块分发形态)
from novel_atlas.book import (add_book, add_json, book_of, emit_json,  # noqa: E402
                              read_json)
from novel_atlas.diagnostics import Report  # noqa: E402,F401  (再导出给 build/project)
from novel_atlas.store import (  # noqa: E402
    ALL_DOMAINS, AtlasStore, check_atlas, manifest_path,
)
from novel_atlas.validate import validate  # noqa: E402


def build_parser() -> argparse.ArgumentParser:
    """只建 parser，不解析参数；供 MCP / JSON Schema 反射使用。"""
    ap = argparse.ArgumentParser(description="校验 atlas 档案的契约与剧情一致性")
    add_book(ap)
    add_json(ap)
    ap.add_argument("--strict", action="store_true", help="警告也按失败处理")
    ap.add_argument("--first-ch", action="store_true",
                    help="用 chapters/ 原文反查地点首现章，报告与 first_ch 不一致的候选")
    return ap


def main():
    ap = build_parser()
    args = ap.parse_args()

    book = book_of(args.book)
    # atlas 是唯一数据目录：旧书先迁移。以前这里「有 data.json 就优先读它」，
    # 目录里留着过时的旧文件时，校验的是旧内容，atlas/ 里真正被读的数据反而没人看。
    if not manifest_path(book).is_file():
        if (book / "data.json").is_file():
            raise SystemExit(
                f"这本书只有 data.json，还没有 atlas/\n"
                f"  先运行：python \"<SKILL_DIR>/scripts/slices.py\" --book \"{book}\" migrate\n"
                "  迁移会生成 atlas/ 并删除旧 data.json；之后所有命令只认 atlas。")
        raise SystemExit(f"缺少 {manifest_path(book)}\n"
                         f"  先跑 python \"<SKILL_DIR>/scripts/merge.py\" --book \"{book}\" 生成 atlas 目录")
    data = AtlasStore(book, needs=ALL_DOMAINS).data
    if (book / "data.json").is_file():
        # slices.py migrate --keep-legacy 会留下旧文件；它可能已经过时，只提示不读
        print(f"注意      {book / 'data.json'} 未参与校验（atlas/ 是唯一数据目录）",
              file=sys.stderr)

    rep = Report()
    for msg in check_atlas(book):
        rep.err("atlas", msg)
    cm_path = book / "chunk-meta.json"
    cm = read_json(cm_path, None)
    validate(data, rep, chunk_meta=cm, book=book)

    if args.first_ch:
        ch_dir = book / "chapters"
        if not ch_dir.is_dir():
            raise SystemExit(f"{ch_dir} 不存在：--first-ch 需要分章原文")
        import mentions as _mentions
        corpus, spans = _mentions.load_chapters(ch_dir)
        for row in _mentions.check_place_first(data, corpus, spans):
            rep.warn("首现", f"地点 {row['name']}（{row['id']}）first_ch={row['first_ch']}，"
                             f"原文首现在 ch{row['text_first_ch']}，确认后回写")

    e_cnt = Counter(r for r, _ in rep.errors)
    w_cnt = Counter(r for r, _ in rep.warnings)
    code = 1 if rep.errors or (args.strict and rep.warnings) else 0

    if args.json:
        emit_json(
            "validate", book, code,
            counts={"entities": len(data.get("entities") or []),
                    "relations": len(data.get("relations") or []),
                    "chapters": len(data.get("chapters") or []),
                    "foreshadows": len(data.get("foreshadows") or []),
                    "realms": len(data.get("realms") or []),
                    "places": len(data.get("places") or [])},
            summary={"errors": len(rep.errors), "warnings": len(rep.warnings),
                     "errors_by_rule": dict(e_cnt), "warnings_by_rule": dict(w_cnt),
                     "strict": bool(args.strict)},
            errors=[{"rule": r, "message": m} for r, m in rep.errors],
            warnings=[{"rule": r, "message": m} for r, m in rep.warnings],
        )
        return code

    print(f"校验 {manifest_path(book).parent}")
    print(f"  实体 {len(data.get('entities') or [])} · 关系 {len(data.get('relations') or [])}"
          f" · 章节 {len(data.get('chapters') or [])} · 伏笔 {len(data.get('foreshadows') or [])}"
          f" · 境界 {len(data.get('realms') or [])}")

    for rule, msg in rep.errors:
        print(f"  ✗ [{rule}] {msg}")
    if rep.warnings:
        shown = rep.warnings[:20]
        for rule, msg in shown:
            print(f"  ! [{rule}] {msg}")
        if len(rep.warnings) > len(shown):
            print(f"  ! …另有 {len(rep.warnings) - len(shown)} 条警告")

    print()
    if rep.errors:
        print(f"结果：不通过 · 错误 {len(rep.errors)}（{dict(e_cnt)}）"
              f" · 警告 {len(rep.warnings)}（{dict(w_cnt)}）")
        return code
    if args.strict and rep.warnings:
        print(f"结果：严格模式不通过 · 警告 {len(rep.warnings)}（{dict(w_cnt)}）")
        return code
    print(f"结果：通过 · 警告 {len(rep.warnings)}（{dict(w_cnt)}）" if rep.warnings else "结果：通过")
    return code


if __name__ == "__main__":
    sys.exit(main())
