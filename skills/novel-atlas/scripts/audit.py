#!/usr/bin/env python3
# 由 scripts/sync_skills.py 从 scripts/audit.py 生成，请勿手改。
"""audit.py — novel-atlas 审计流程：疑点查看、复核、误报标记与联网线索核对。

不重新分析小说；只读 anomalies.json，复核结果写到 anomalies-verdicts.json。

用法：
    python "<SKILL_DIR>/scripts/audit.py" --book "output/我的书" stats
    python "<SKILL_DIR>/scripts/audit.py" --book "output/我的书" list --severity warning
    python "<SKILL_DIR>/scripts/audit.py" --book "output/我的书" show --id an_fs_xxx
    python "<SKILL_DIR>/scripts/audit.py" --book "output/我的书" mark --id an_fs_xxx --status verified --note "第73章已回收"

联网核对模式（可选，默认关闭）：
    python "<SKILL_DIR>/scripts/audit.py" --book "output/我的书" web-plan
        生成 review/web-questions.json/.md（已有线索文件时也可先看清单）
    python "<SKILL_DIR>/scripts/audit.py" --book "output/我的书" web-report
        校验 review/web-leads.json 并汇总成 review/web-leads.md
    python "<SKILL_DIR>/scripts/audit.py" --book "output/我的书" web-report --leads review/web-leads.json

--book 写在子命令前面；每个子命令只接受自己那几个参数（看 <子命令> --help）。
--json 时 stdout 只有一个 JSON（外壳 ok/status/command/book），人读输出改走 stderr。

外部线索只是参考，不是原文证据，脚本绝不修改 atlas/。

疑点文件默认取 <book>/anomalies.json，由 <SKILL_DIR>/scripts/anomalies.py 生成。
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _bootstrap  # noqa: E402,F401  (支持扁平模块分发形态)
from novel_atlas.book import (add_book, add_json, anomalies_file, book_of,  # noqa: E402
                              emit_json, read_json)
from novel_atlas.review import (VERDICT_FILE, build_web_questions,  # noqa: E402,F401
                                cmd_list, cmd_mark, cmd_show, cmd_stats,
                                cmd_web_plan, cmd_web_report, load_report,
                                load_verdicts, validate_web_leads)
from novel_atlas.store import ALL_DOMAINS, AtlasStore  # noqa: E402

def build_parser() -> argparse.ArgumentParser:
    """只建 parser，不解析参数；供 MCP / JSON Schema 反射使用。"""
    ap = argparse.ArgumentParser(
        description="疑点复核：标记已核实 / 误报，可选联网核对",
        epilog="不带子命令时等同 stats（只读）。每个子命令只接受自己那几个参数，"
               "看 audit.py <子命令> --help。")
    add_book(ap, required=False)
    sub = ap.add_subparsers(dest="command", metavar="{stats,list,show,mark,web-plan,web-report}")

    sub.add_parser("stats", help="按严重度 / 置信度 / 规则汇总（默认，只读）")

    p_list = sub.add_parser("list", help="逐条列出疑点，可筛选")
    p_list.add_argument("--kind", default="", help="只看某条规则，如 timeline / name_conflict")
    p_list.add_argument("--severity", choices=["high", "warning", "info"], default="",
                        help="只看该严重度")
    p_list.add_argument("--confidence", choices=["high", "medium", "low"], default="",
                        help="只看该置信度")
    p_list.add_argument("--limit", type=int, default=0, help="最多列 N 条（默认全部）")

    p_show = sub.add_parser("show", help="打印单条疑点的完整 JSON 与复核记录")
    p_show.add_argument("--id", required=True, help="疑点 id，如 an_0007")

    p_mark = sub.add_parser("mark", help="标记疑点（写入 <book>/review/，不改 atlas/）")
    p_mark.add_argument("--id", required=True, help="疑点 id")
    p_mark.add_argument("--status", choices=["verified", "rejected", "pending"], default="verified",
                        help="核实结果（默认 verified）")
    p_mark.add_argument("--note", default="", help="复核备注")

    p_plan = sub.add_parser("web-plan", help="生成待联网核对的问题清单")
    p_plan.add_argument("--limit", type=int, default=24, help="清单一共提多少个问题（默认 24）")

    p_report = sub.add_parser("web-report", help="把外部线索汇总成 review/web-leads.md")
    p_report.add_argument("--leads", default="",
                          help="外部线索 JSON（默认 <book>/review/web-leads.json）")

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
    if not args.command:
        args.command = "stats"

    # --json 时人读输出改走 stderr，stdout 只留最后那一个 JSON。
    _saved_stdout = sys.stdout
    if args.json:
        sys.stdout = sys.stderr

    book = book_of(args.book)
    anomalies_path = anomalies_file(book)
    review_dir = anomalies_path.parent / "review"

    # ---- 联网核对模式：只读写 review/，不碰 atlas/ ----
    if args.command in ("web-plan", "web-report"):
        data = AtlasStore(book, needs=ALL_DOMAINS).data
        anomalies = []
        if anomalies_path.exists():
            anomalies = read_json(anomalies_path).get("anomalies") or []
        if args.command == "web-report":
            leads_path = Path(args.leads) if args.leads else review_dir / "web-leads.json"
            code, payload = cmd_web_report(data, leads_path, review_dir)
        else:
            code, payload = cmd_web_plan(data, anomalies, review_dir, args.limit)
    else:
        report, apath = load_report(book, anomalies_path)
        verdict_path = apath.parent / VERDICT_FILE
        verdicts = load_verdicts(verdict_path)
        if args.command == "list":
            code, payload = cmd_list(report, verdicts, args)
        elif args.command == "show":
            code, payload = cmd_show(report, verdicts, args)
        elif args.command == "mark":
            code, payload = cmd_mark(report, verdicts, args, verdict_path)
        else:
            code, payload = cmd_stats(report, verdicts)

    if args.json:
        sys.stdout = _saved_stdout
        emit_json(f"audit {args.command}", book, code, **payload)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
