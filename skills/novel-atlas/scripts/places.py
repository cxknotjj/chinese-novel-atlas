#!/usr/bin/env python3
# 由 scripts/sync_skills.py 从 scripts/places.py 生成，请勿手改。
"""places.py — 地点的唯一入口：体检 / 回填 `places[].level` / `branch` / `type`，审计地点树。

`level` / `branch` 不是原文抽取字段；`type` 决定地图自动配图从哪类素材里挑图。只要重跑
`merge.py`（用批次重建 places），这些标注就可能整体丢失：地点志退化成分组平铺、地图
分层只剩骨架。本脚本把「缺了怎么办」变成一条可执行的路径：

1. `check`（默认，只读）：先做 level / branch 体检，再做语义类型体检。有地点定不了级、
   父级断链、L1 结构问题或类型越界，任一成立就以退出码 1 结束，用来卡住「先发布再说」。
2. `write`：把**能确定**的推导结果写回 `atlas/`——先写 level / branch（同时写进
   `place_levels.overrides.json`，已有条目不动），再写语义类型。退出码口径与 `check`
   相同：写完后仍有定不了级的地点，同样退出码 1，能写的已经写了。
3. `audit`（只读）：把根节点、结构问题和简介里的地点线索摊开，是否改父级由 agent 回原文
   判断——脚本不代替 agent 做地理判断。

level 推导只依赖结构，不猜剧情：`level` 取「父级 +1」（同一父级下允许同 level 嵌套），
再用名称类型收窄；`branch` 一律继承父级，只有根节点才用名称关键词判定。没有 `parent`
的地点，如果 `attrs` 里写着所属势力、而该势力自己有驻地地点，就把驻地当作地理父级
回挂——势力可以同时是地点，但 `parent` 里只能写地点 id。拿不准的（无父级却像城池、
名字无类型词）**不写**，列进报告等人工判定。推导规则的出处是
`references/place-taxonomy.md`（level 表示地理类型，不是 parent 深度）。

用法：
    python "<SKILL_DIR>/scripts/places.py" --book output/{书名}            # 等同 check
    python "<SKILL_DIR>/scripts/places.py" --book output/{书名} write --report output/{书名}/places.md
    python "<SKILL_DIR>/scripts/places.py" --book output/{书名} audit --report output/{书名}/place-audit.md

不带子命令时等同 `check`（只读，不改 atlas/）。
"""

from __future__ import annotations

import argparse
import sys
from collections import Counter
from contextlib import contextmanager
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _bootstrap  # noqa: E402,F401  (支持扁平模块分发形态)
from novel_atlas.book import add_book, add_json, book_of, emit_json  # noqa: E402
from novel_atlas.places import audit_places, plan, structure_issues, write_back  # noqa: E402
from novel_atlas.places.place_types import (load_asset_place_types, plan as plan_types,  # noqa: E402
                                            write_back as write_types)
from novel_atlas.places.report import (audit_report, print_audit, print_rows,  # noqa: E402
                                       print_summary, print_types, print_written,
                                       write_places_report)
from novel_atlas.store import ALL_DOMAINS, AtlasStore  # noqa: E402


@contextmanager
def _human_output(as_json: bool):
    """--json 时把人读输出赶到 stderr，stdout 只留最后那一个 JSON。"""
    saved = sys.stdout
    if as_json:
        sys.stdout = sys.stderr
    try:
        yield
    finally:
        sys.stdout = saved


def build_parser() -> argparse.ArgumentParser:
    """只建 parser，不解析参数；供 MCP / JSON Schema 反射使用。"""
    ap = argparse.ArgumentParser(
        description="地点的唯一入口：体检/回填 level / branch / type，审计地点树",
        epilog="不带子命令时等同 check（只读，不改 atlas/）。")
    add_book(ap, required=False)
    sub = ap.add_subparsers(dest="mode", metavar="{check,write,audit}")

    p_check = sub.add_parser("check", help="只体检，有地点定不了级、父级断链或类型越界时退出码 1（默认）")
    p_check.add_argument("--report", default="", help="把逐条推导过程写成 markdown（level 与类型两段）")
    p_check.add_argument("--quiet", action="store_true", help="不打印逐条清单，只看退出码")

    p_write = sub.add_parser("write", help="把可推导的 level/branch 与 type 写回 atlas/")
    p_write.add_argument("--report", default="", help="把逐条推导过程写成 markdown（level 与类型两段）")

    p_audit = sub.add_parser(
        "audit", help="辅助审计：导出树、结构问题与简介里的地点线索（只读，不判定父级）")
    p_audit.add_argument("--report", default="", help="把树、问题和简介线索写成 markdown")
    p_audit.add_argument("--quiet", action="store_true", help="只打印统计，不逐条列出")
    add_json(ap)
    for _p in sub.choices.values():
        add_json(_p, hidden=True)
        add_book(_p, hidden=True)
        _p.set_defaults(needs_book=True)
    return ap


def _counts(type_rows) -> Counter:
    return Counter(action for _p, _got, _why, action in type_rows)


def _type_fields(type_rows) -> dict:
    counts = _counts(type_rows)
    return {"existing": counts["keep"], "derivable": counts["set"],
            "unknown": counts["unknown"], "skipped": counts["skip"],
            "invalid": counts["invalid"], "written": 0}


def _audit(args, data, places) -> tuple[int, dict]:
    """地点树审计：只读，只有结构问题算失败；简介线索交给 agent 判断。"""
    result = audit_places(data)
    type_rows = plan_types(places, data.get("map_layout") or {}, load_asset_place_types())
    print_audit(result, args.quiet, types=_counts(type_rows))
    if args.report:
        audit_report(result, Path(args.report), types=_counts(type_rows))
        print(f"  报告 {args.report}")
    return 1 if result["issues"] else 0, {
        "total": result["total"], "roots": len(result["roots"]),
        "issues": len(result["issues"]), "hints": len(result["hints"]),
        "neighbors": len(result["neighbors"]),
        "root_items": result["roots"], "issue_items": result["issues"],
        "hint_items": result["hints"], "neighbor_items": result["neighbors"],
        "types": _type_fields(type_rows)}


def _levels(args, book, path, data, places) -> tuple[int, dict]:
    """level / branch 体检（write 时先回填），再做语义类型体检（write 时回填）。"""
    planned = plan(places, data.get("entities") or [])
    todo, rows, unknown = planned["todo"], planned["rows"], planned["unknown"]
    filled = planned["filled"]
    broken, root_suspects = structure_issues(places)
    writing = args.mode == "write"

    print_rows(rows, args.quiet)
    print_summary(todo, filled, unknown, broken, root_suspects, len(places))

    level_written = None
    if writing:
        if filled:
            target, count = write_back(book, data, filled)
            print_written(target, count)
            level_written = str(path)
        elif not todo:
            print("  无需改动")

    # 类型体检放在 level 之后：L1 由 branch 表达、不写 type，要先知道推导后的 level
    type_rows = plan_types(places, data.get("map_layout") or {}, load_asset_place_types())
    print_types(type_rows, args.quiet)
    types = _type_fields(type_rows)
    if writing:
        types["written"] = write_types(book, data, type_rows)
        print(f"  已写回 {types['written']} 个地点" if types["written"] else "  无需改动")

    if args.report:
        write_places_report(Path(args.report), path, todo, filled, unknown,
                            broken, root_suspects, rows, type_rows)

    return 1 if broken or root_suspects or unknown or types["invalid"] else 0, {
        "total": len(places), "pending": len(todo), "derivable": len(filled),
        "manual": len(unknown), "invalid_parent": len(broken),
        "l1_structures": len(root_suspects), "written": level_written,
        "report_file": args.report or None, "types": types,
        "items": [{"id": p.get("id"), "name": p.get("name"),
                   "parent": p.get("parent"), "level": got.get("level"),
                   "branch": got.get("branch"), "why": why, "ok": ok}
                  for p, got, why, ok in rows]}


def main() -> int:
    ap = build_parser()
    args = ap.parse_args()
    if not getattr(args, "book", None):
        ap.error("--book 需要书目录，例如 --book output/某书")
    if not args.mode:
        args.mode = "check"
    args.report = getattr(args, "report", "")
    args.quiet = getattr(args, "quiet", False)

    book = book_of(args.book)
    path = book / "atlas" / "manifest.json"
    data = AtlasStore(book, needs=ALL_DOMAINS).data
    places = data.get("places") or []

    with _human_output(args.json):
        if args.mode == "audit":
            code, fields = _audit(args, data, places)
        else:
            code, fields = _levels(args, book, path, data, places)
    if args.json:
        emit_json(f"places {args.mode}", book, code, **fields)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
