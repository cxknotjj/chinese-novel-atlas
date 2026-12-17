#!/usr/bin/env python3
# 由 scripts/sync_skills.py 从 scripts/slices.py 生成，请勿手改。
"""slices.py — 按域查看 atlas 切片，不把整份档案读进上下文。

用法：
    python "<SKILL_DIR>/scripts/slices.py" --book "output/我的书" list
    python "<SKILL_DIR>/scripts/slices.py" --book "output/我的书" read entities --names 某角色 --fields id,name,first_ch
    python "<SKILL_DIR>/scripts/slices.py" --book "output/我的书" read chapters --range 1-50 --fields ch,title,hook
    python "<SKILL_DIR>/scripts/slices.py" --book "output/我的书" check

默认精简字段、默认 limit 20；agent 查数据优先用这里，不要再整本读档案。
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _bootstrap  # noqa: E402,F401
from novel_atlas.book import add_book, add_json, book_of, emit_json  # noqa: E402
from novel_atlas.store import (  # noqa: E402
    SLICES, batch_files, check_atlas, load_manifest, manifest_path,
    missing_atlas_message, read_slice,
)

DEFAULT_FIELDS = {
    "meta": ("title", "author", "genre", "platform", "status", "chapters"),
    "chapters": ("ch", "title", "words", "hook"),
    "entities": ("id", "name", "type", "group", "first_ch"),
    "relations": ("s", "t", "type", "label", "first_ch"),
    "places": ("id", "name", "level", "branch", "parent", "first_ch"),
    "concepts": ("id", "kind", "name", "first_ch"),
    "foreshadows": ("id", "content", "plant_ch", "payoff_ch", "status"),
    "realms": ("id", "family", "name", "rank", "stages", "origin", "verified"),
    "families": ("id", "name", "power_kind", "first_ch", "verified"),
    "excluded": ("name", "kind", "reason", "origin"),
    "view_index": ("order", "family_seq", "path_seq"),
    "knowledge": ("id", "name", "truth_ch"),
    "volumes": ("name", "ch_start", "ch_end"),
    "spatial": (),
    "collections": ("id", "name", "entity_types", "concept_kinds"),
}


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description="按域查看 atlas 切片")
    add_book(ap, required=False, help_text="书目录（含 atlas/ 切片）")
    sub = ap.add_subparsers(dest="mode")

    p_list = sub.add_parser("list", help="列出切片及条数")
    add_json(p_list, hidden=True)
    add_book(p_list, hidden=True)
    p_list.set_defaults(needs_book=True)
    p_check = sub.add_parser("check", help="核对 manifest 与切片内容；有 data.json 时同时比对条数")
    add_json(p_check, hidden=True)
    add_book(p_check, hidden=True)
    p_check.set_defaults(needs_book=True)

    p_migrate = sub.add_parser("migrate", help="把旧 data.json 转成 atlas/ 并删除该文件")
    p_migrate.add_argument("--keep-legacy", action="store_true",
                           help="迁移后保留 data.json（默认删除）")
    p_migrate.add_argument("--force", action="store_true",
                           help="书目录已有 out/batch-*.json 时仍按 data.json 重建 atlas（不推荐）")
    add_json(p_migrate, hidden=True)
    add_book(p_migrate, hidden=True)
    p_migrate.set_defaults(needs_book=True)

    p_read = sub.add_parser("read", help="读取一个切片，支持过滤与字段裁剪")
    p_read.add_argument("slice", choices=sorted(SLICES), help="要读取的切片名")
    p_read.add_argument("--ids", default="", help="逗号分隔的 id；chapters 用章号")
    p_read.add_argument("--names", default="", help="逗号分隔的名称")
    p_read.add_argument("--range", dest="chapter_range", default="",
                        help="章范围，如 1-50；按 first_ch/plant_ch/ch 过滤")
    p_read.add_argument("--fields", default="", help="逗号分隔的字段；不传用该切片默认字段")
    p_read.add_argument("--limit", type=int, default=20, help="最多输出条数，0 表示不限")
    add_json(p_read, hidden=True)
    add_book(p_read, hidden=True)
    p_read.set_defaults(needs_book=True)
    add_json(ap)
    return ap


def _as_items(value):
    if isinstance(value, dict):
        return list(value.values()) if value else []
    return value if isinstance(value, list) else [value]


def _filter(items, args, name):
    ids = {x.strip() for x in args.ids.split(",") if x.strip()}
    names = {x.strip() for x in args.names.split(",") if x.strip()}
    lo = hi = None
    if args.chapter_range:
        try:
            a, b = args.chapter_range.split("-", 1)
            lo, hi = int(a), int(b)
        except (ValueError, TypeError):
            raise SystemExit(f"--range 写法应为 1-50，当前 {args.chapter_range!r}")

    def hit(item):
        if not isinstance(item, dict):
            return not (ids or names or lo is not None)
        if ids and not ({str(item.get("id")), str(item.get("ch"))} & ids):
            return False
        if names and str(item.get("name") or "") not in names:
            return False
        if lo is not None:
            ch = item.get("first_ch")
            if ch is None:
                ch = item.get("plant_ch", item.get("ch"))
            if not isinstance(ch, int) or ch < lo or ch > hi:
                return False
        return True

    return [x for x in items if hit(x)]


def _project(item, fields):
    if not isinstance(item, dict):
        return item
    return {k: item[k] for k in fields if k in item}


def main():
    ap = build_parser()
    args = ap.parse_args()
    if not getattr(args, "book", None):
        ap.error("--book 需要书目录，例如 --book output/某书")
    book = book_of(args.book)
    mode = args.mode or "list"
    as_json = args.json
    code = 0

    if mode == "list":
        manifest = load_manifest(book)
        slices = manifest.get("slices") or {}
        if as_json:
            emit_json("slices list", book, 0, schema_version=manifest.get("schema_version"),
                      slices=slices)
            return 0
        for name in sorted(slices):
            print(f"{name:<12} {slices[name].get('count', 0):>6}  {slices[name].get('file', '')}")
        return 0

    if mode == "migrate":
        raw = book / "data.json"
        if not raw.is_file():
            if manifest_path(book).is_file():
                raise SystemExit(
                    f"{raw} 不存在；这本书已经是 atlas 形态，不需要迁移")
            raise SystemExit(f"{raw} 不存在。\n" + missing_atlas_message(book))
        # 有批次的书不能用 data.json 重建：那是上一次合并的快照，迁完照样能出图，
        # 用户看不出自己拿到的是几天前的数据。按批次重建才是对的。
        batches = batch_files(book)
        if batches and not args.force:
            newest = max(batches, key=lambda p: p.stat().st_mtime)
            raise SystemExit(
                f"这本书有 {len(batches)} 个批次（最新 {newest.name}），不能用 data.json 重建 atlas：\n"
                f"  data.json 是上一次合并的旧快照，迁移会把它当成结果，之后照样能出图\n"
                f"  按批次重建：python \"<SKILL_DIR>/scripts/merge.py\" --book \"{book}\"\n"
                "  migrate 只用于批次出现之前的老书；确要用 data.json 覆盖，加 --force")
        data = json.loads(raw.read_text(encoding="utf-8"))
        from novel_atlas.store import write_atlas
        target = write_atlas(book, data)
        if not args.keep_legacy:
            raw.unlink()
        if as_json:
            emit_json("slices migrate", book, 0, atlas=str(target),
                      legacy_kept=bool(args.keep_legacy))
        else:
            print(f"迁移完成  {target}")
            print("data.json  " + ("保留" if args.keep_legacy else "已删除"))
        return 0

    if mode == "check":
        errors = check_atlas(book)
        data_path = book / "data.json"
        if data_path.is_file():
            data = json.loads(data_path.read_text(encoding="utf-8"))
            errors += check_atlas(book, data)
        code = 1 if errors else 0
        if as_json:
            emit_json("slices check", book, code, errors=errors)
            return code
        print("切片一致" if not errors else "\n".join("✗ " + e for e in errors))
        return code

    value = read_slice(book, args.slice)
    items = _as_items(value)
    items = _filter(items, args, args.slice)
    total = len(items)
    fields = ([x.strip() for x in args.fields.split(",") if x.strip()]
              or list(DEFAULT_FIELDS[args.slice]))
    if args.limit and total > args.limit:
        items = items[:args.limit]
    rows = [_project(x, fields) for x in items]
    if as_json:
        emit_json("slices read", book, 0, slice=args.slice, total=total,
                  shown=len(rows), items=rows)
    else:
        for row in rows:
            print(json.dumps(row, ensure_ascii=False, separators=(",", ":")))
        if args.limit and total > len(rows):
            print(f"… 共 {total} 条，已显示 {len(rows)} 条（--limit 0 显示全部）", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
