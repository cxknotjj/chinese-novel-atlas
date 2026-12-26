#!/usr/bin/env python3
# 由 scripts/sync_skills.py 从 scripts/brief.py 生成，请勿手改。
"""brief.py — 按阅读进度生成实体生平检查点（离线证据包 + 校验写回）。

三个子命令（`--book` / `--json` 在子命令前后都可写）：
- `pack`：确定性产出滚动证据包（上一检查点摘要/状态 + 窗口内提及段落原文 + 结构化事件），
  不调 LLM；超 `--budget-chars` 自动降级为全窗章摘要 + 关键段落。
- `apply`：校验检查点 JSON 数组（坐标在提及索引内、quote 落在所指段、不超进度、无剧透措辞），
  通过后原子写回书根 `entity_briefs.json` 与 `atlas/`（只维护 `entity_briefs` 切片）。
- `show`：查看某阅读进度下生效的生平检查点。

用法：
    python "<SKILL_DIR>/scripts/brief.py" --book "output/某书" pack --entity "<实体>" --up-to 50
    python "<SKILL_DIR>/scripts/brief.py" --book "output/某书" apply --in ckpt.json
    python "<SKILL_DIR>/scripts/brief.py" --book "output/某书" show --entity "<实体>" --cutoff 120
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _bootstrap  # noqa: E402,F401  (支持扁平模块分发形态)
from novel_atlas.book import add_book, add_json, book_of, emit_json, read_json  # noqa: E402
from novel_atlas.briefs import apply_briefs, build_pack, find_brief_at  # noqa: E402
from novel_atlas.store import ALL_DOMAINS, atomic_write_text, load_atlas  # noqa: E402


def build_parser() -> argparse.ArgumentParser:
    """只建 parser，不解析参数；供 MCP / JSON Schema 反射使用。"""
    ap = argparse.ArgumentParser(description="按阅读进度生成实体生平检查点")
    add_book(ap, required=False)
    add_json(ap)
    sub = ap.add_subparsers(dest="mode", metavar="{pack,apply,show}", required=True)

    p_pack = sub.add_parser("pack", help="输出受字符预算约束的滚动证据包（不调 LLM）")
    p_pack.add_argument("--entity", required=True, help="实体 id、派生 id 或唯一正名")
    p_pack.add_argument("--up-to", type=int, required=True, dest="up_to",
                        help="目标章号：取最近已落盘检查点之后的窗口到该章")
    p_pack.add_argument("--window", type=int, default=50, help="窗口大小（默认 50 章）")
    p_pack.add_argument("--budget-chars", type=int, default=60000, dest="budget_chars",
                        help="窗口提及段落正文字符预算（默认 60000，超出走 digest 降级）")
    p_pack.add_argument("--out", default="", help="证据包 JSON 写出路径（默认打印 stdout）")
    add_book(p_pack, hidden=True)
    add_json(p_pack, hidden=True)
    p_pack.set_defaults(needs_book=True)

    p_apply = sub.add_parser("apply", help="校验并写回检查点 JSON 数组（只写 entity_briefs）")
    p_apply.add_argument("--in", required=True, dest="in_path",
                         help="检查点 JSON 数组文件路径")
    add_book(p_apply, hidden=True)
    add_json(p_apply, hidden=True)
    p_apply.set_defaults(needs_book=True)

    p_show = sub.add_parser("show", help="查看某阅读进度下生效的生平检查点")
    p_show.add_argument("--entity", required=True, help="实体 id、派生 id 或唯一正名")
    p_show.add_argument("--cutoff", type=int, default=None,
                        help="阅读进度章号（默认取该实体最新检查点）")
    add_book(p_show, hidden=True)
    add_json(p_show, hidden=True)
    p_show.set_defaults(needs_book=True)
    return ap


def main() -> int:
    ap = build_parser()
    args = ap.parse_args()
    if not getattr(args, "book", None):
        ap.error("--book 需要书目录，例如 --book output/某书")
    if args.mode == "pack" and (args.up_to < 1 or args.window < 1 or args.budget_chars < 1):
        ap.error("--up-to、--window、--budget-chars 都必须是正整数")
    if args.mode == "show" and args.cutoff is not None and args.cutoff < 1:
        ap.error("--cutoff 必须是正整数")

    book = book_of(args.book)
    command = f"brief {args.mode}"

    if args.mode == "pack":
        data = load_atlas(book, ALL_DOMAINS)
        try:
            pack = build_pack(data, book / "chapters", args.entity, args.up_to,
                              window=args.window, budget_chars=args.budget_chars)
        except ValueError as e:
            if args.json:
                emit_json(command, book, 1, errors=[str(e)])
                return 1
            raise SystemExit(f"brief pack 失败：{e}")
        payload = json.dumps(pack, ensure_ascii=False, indent=1) + "\n"
        if args.out:
            out_path = Path(args.out)
            atomic_write_text(out_path, payload, encoding="utf-8", newline="\n")
            if args.json:
                emit_json(command, book, 0, output=str(out_path), window=pack["window"],
                          mode=pack["mode"], omitted_passages=pack["omitted_passages"],
                          passage_chars=pack["passage_chars"])
            else:
                print(f"证据包  {pack['entity']['name']} 第 {pack['window'][0]}–{pack['window'][1]} 章 "
                      f"{pack['mode']} · 段落 {len(pack['passages'])} 段 / "
                      f"{pack['passage_chars']:,} 字 → {out_path}")
            return 0
        if args.json:
            emit_json(command, book, 0, pack=pack)
        else:
            print(payload, end="")
        return 0

    if args.mode == "apply":
        items = read_json(args.in_path)
        n, problems = apply_briefs(book, items)
        code = 1 if problems else 0
        if args.json:
            emit_json(command, book, code,
                      summary={"applied": n, "errors": len(problems)},
                      applied=n, errors=problems)
        else:
            for p in problems:
                print(f"  ✗ [{p['code']}] {p['message']}")
            if problems:
                print(f"生平检查点写回失败：{len(problems)} 个错误，未写任何文件")
            else:
                print(f"生平检查点写回 {n} 个 → {book / 'entity_briefs.json'} 与 atlas/entity_briefs.json")
        return code

    data = load_atlas(book, ALL_DOMAINS)
    try:
        eid, cp = find_brief_at(data, args.entity, args.cutoff)
    except ValueError as e:
        if args.json:
            emit_json(command, book, 1, errors=[str(e)])
            return 1
        raise SystemExit(f"brief show 失败：{e}")
    cutoff_eff = args.cutoff if args.cutoff is not None else (cp["ch"] if cp else None)
    summary = cp.get("summary") if cp else None
    if args.json:
        emit_json(command, book, 0, entity=eid, cutoff=cutoff_eff, checkpoint=cp,
                  summary=summary)
        return 0
    name = next((e.get("name") for e in data.get("entities") or [] if e.get("id") == eid), eid)
    if not cp:
        where = f"≤ 第 {cutoff_eff} 章" if cutoff_eff else ""
        print(f"{name}（{eid}）在 {where} 没有已落盘的生平检查点")
        return 0
    print(f"{name}（{eid}）· 生效检查点第 {cp['ch']} 章 · 覆盖第 {cp['window'][0]}–{cp['window'][1]} 章")
    print(summary)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
