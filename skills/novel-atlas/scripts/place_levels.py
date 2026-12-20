#!/usr/bin/env python3
# 由 scripts/sync_skills.py 从 scripts/place_levels.py 生成，请勿手改。
"""place_levels.py — 检查并按结构推导 `places[].level` / `branch`。

为什么要有这个脚本：`level` / `branch` 不是原文抽取字段，1.2.9 之前一直靠
事后手工补写进 `atlas/`；只要重跑 `merge.py`（用批次重建 places），这层
标注就整体丢失，地点志退化成分组平铺、地图分层只剩骨架，而 `validate.py`
以前对缺字段是静默放行的。本脚本把「缺了怎么办」变成一条可执行的路径：

1. `--check`：只体检。有地点拿不到 level（例如有父级但名字看不出类型、或没有
   父级的城池）就以退出码 1 结束，用来卡住「先发布再说」。
2. `--write`：把**能确定**的推导结果写回 `atlas/`。推导只依赖结构，不猜
   剧情：`level` 取「父级 +1」（同一父级下允许同 level 嵌套），再用名称类型收窄；
   `branch` 一律继承父级，只有根节点才用名称关键词判定。
   没有 `parent` 的地点，如果 `attrs` 里写着所属势力、而该势力自己有驻地地点，
   就把驻地当作地理父级回挂——势力可以同时是地点，但 `parent` 里只能写地点 id。
3. 拿不准的（无父级却像城池、名字无类型词）**不写**，列进报告等人工判定——
   给地点硬凑一个 L1 根比留空更糟。

推导规则的出处是 `references/place-taxonomy.md`（level 表示地理类型，不是
parent 深度）。

用法：
    python "<SKILL_DIR>/scripts/place_levels.py" --book output/{书名}            # 等同 check
    python "<SKILL_DIR>/scripts/place_levels.py" --book output/{书名} write --report output/{书名}/place-levels.md
    python "<SKILL_DIR>/scripts/place_levels.py" --book output/{书名} audit --report output/{书名}/place-audit.md

`check` 只读，有地点定不了级就退出码 1；`write` 把能确定的写回 atlas/；
`audit` 也只读，只把根节点、结构问题和简介里的地点线索摊开，是否改父级由
agent 回原文判断——脚本不代替 agent 做地理判断。
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _bootstrap  # noqa: E402,F401  (支持扁平模块分发形态)
from novel_atlas.book import add_book, add_json, book_of, emit_json  # noqa: E402
from novel_atlas.places import (audit_places, derive, plan,  # noqa: E402,F401
                                structure_issues, write_back)
from novel_atlas.places.report import (audit_report, print_audit,  # noqa: E402
                                       print_rows, print_summary, print_written,
                                       write_derive_report)
from novel_atlas.places_taxonomy import type_level  # noqa: E402,F401  (旧测试从入口取规则)
from novel_atlas.store import ALL_DOMAINS, AtlasStore  # noqa: E402

def build_parser() -> argparse.ArgumentParser:
    """只建 parser，不解析参数；供 MCP / JSON Schema 反射使用。"""
    ap = argparse.ArgumentParser(
        description="检查/推导/审计地点 L1–L4 与 branch",
        epilog="不带子命令时等同 check（只读，不改 atlas/）。")
    add_book(ap, required=False)
    sub = ap.add_subparsers(dest="mode", metavar="{check,write,audit}")

    p_check = sub.add_parser("check", help="只体检，有地点定不了级退出码 1（默认）")
    p_check.add_argument("--report", default="", help="把逐条推导过程写成 markdown")
    p_check.add_argument("--quiet", action="store_true", help="不打印逐条清单，只看退出码")

    p_write = sub.add_parser("write", help="把可推导的 level/branch 写回 atlas/")
    p_write.add_argument("--report", default="", help="把逐条推导过程写成 markdown")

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


def main() -> int:
    ap = build_parser()
    args = ap.parse_args()
    if not getattr(args, "book", None):
        ap.error("--book 需要书目录，例如 --book output/某书")
    if not args.mode:
        args.mode = "check"
    args.report = getattr(args, "report", "")
    args.quiet = getattr(args, "quiet", False)
    args.write = args.mode == "write"
    args.check = args.mode == "check"

    book = book_of(args.book)
    path = book / "atlas" / "manifest.json"
    data = AtlasStore(book, needs=ALL_DOMAINS).data
    places = data.get("places") or []
    entities = data.get("entities") or []

    if args.mode == "audit":
        result = audit_places(data)
        saved = sys.stdout
        if args.json:
            sys.stdout = sys.stderr
        print_audit(result, args.quiet)
        if args.report:
            audit_report(result, Path(args.report))
            print(f"  报告 {args.report}")
        # 脚本只对事实性的结构错误负责；简介线索交给 agent 判断，不算失败。
        code = 1 if result["issues"] else 0
        if args.json:
            sys.stdout = saved
            emit_json("place_levels audit", book, code,
                      total=result["total"], roots=len(result["roots"]),
                      issues=len(result["issues"]), hints=len(result["hints"]),
                      neighbors=len(result["neighbors"]),
                      root_items=result["roots"], issue_items=result["issues"],
                      hint_items=result["hints"],
                      neighbor_items=result["neighbors"])
        return code

    planned = plan(places, entities)
    todo, rows, unknown = planned["todo"], planned["rows"], planned["unknown"]
    filled = planned["filled"]
    broken, root_suspects = structure_issues(places)

    _saved_stdout = sys.stdout
    if args.json:
        sys.stdout = sys.stderr

    print_rows(rows, args.quiet)
    print_summary(todo, filled, unknown, broken, root_suspects, len(places))

    if args.write:
        if filled:
            target, count = write_back(book, data, filled)
            print_written(target, count)
        elif not todo:
            print("  无需改动")

    if args.report:
        write_derive_report(Path(args.report), path, todo, filled, unknown,
                            broken, root_suspects, rows)

    code = 1 if broken or root_suspects or (args.check and unknown) else 0

    if args.json:
        sys.stdout = _saved_stdout
        emit_json(f"place_levels {args.mode}", book, code,
                  total=len(places), pending=len(todo),
                  derivable=len(filled), manual=len(unknown),
                  invalid_parent=len(broken), l1_structures=len(root_suspects),
                  written=str(path) if (args.write and filled) else None,
                  report_file=args.report or None,
                  items=[{"id": p.get("id"), "name": p.get("name"),
                          "parent": p.get("parent"), "level": got.get("level"),
                          "branch": got.get("branch"), "why": why, "ok": ok}
                         for p, got, why, ok in rows])
        return code

    if broken or root_suspects or (args.check and unknown):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
