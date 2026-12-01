#!/usr/bin/env python3
"""project.py — 把全书档案投影成「只看前 N 章」的独立数据副本。

官方子集投影入口：filter_data + 祖先闭包 + 文本安全策略 + coverage 重算
+ 自动 validate，一步到位。产物可以再喂给 build.py / build_reader.py。

用法：
    python scripts/project.py --data output/凡人修仙传/data.json \\
        --cutoff 50 --out output/凡人修仙传/reader-50/
    python scripts/project.py --data ... --cutoff 200 --out ... --strict-text
    python scripts/project.py --data ... --cutoff 50 --out ... --reader --single
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _bootstrap  # noqa: E402,F401  (支持扁平模块分发形态)

from novel_atlas.reader.cutoff import filter_data  # noqa: E402
from validate import Report, validate  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description="按章投影独立数据副本（自动校验）")
    ap.add_argument("--data", required=True, help="全书 data.json")
    ap.add_argument("--out", required=True, help="输出目录")
    ap.add_argument("--cutoff", type=int, required=True, help="冻结到第 N 章")
    ap.add_argument("--name", default="data.json", help="输出文件名（默认 data.json）")
    ap.add_argument("--text", choices=["safe", "strict", "raw"], default="safe",
                    help="safe=优先安全简介并标记老数据；strict=隐藏无安全版的简介；raw=不处理")
    ap.add_argument("--skip-validate", action="store_true", help="校验出错也写出产物")
    ap.add_argument("--reader", action="store_true", help="顺带生成读者站")
    ap.add_argument("--single", action="store_true", help="读者站为单文件 HTML")
    ap.add_argument("--allow-partial", action="store_true", help="读者站允许只分析部分章节（未覆盖全书）")
    args = ap.parse_args()

    if args.cutoff < 1:
        raise SystemExit("--cutoff 必须是正整数")

    data = json.loads(Path(args.data).read_text(encoding="utf-8"))
    redact = {"safe": True, "strict": "strict", "raw": False}[args.text]
    projected = filter_data(data, args.cutoff, redact_text=redact)

    rep = Report()
    validate(projected, rep)
    for rule, msg in rep.warnings[:20]:
        print(f"  ! [{rule}] {msg}")
    if rep.errors:
        for rule, msg in rep.errors[:20]:
            print(f"  ✗ [{rule}] {msg}", file=sys.stderr)
        print(f"投影校验失败：{len(rep.errors)} 个错误", file=sys.stderr)
        if not args.skip_validate:
            return 1

    out_dir = Path(args.out).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    dst = out_dir / args.name
    with open(dst, "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(projected, ensure_ascii=False, indent=2))

    reader = projected.get("_reader") or {}
    print(f"投影  第 {reader.get('cutoff_ch')} / {reader.get('chapter_max')} 章 → {dst}")
    print(f"校验  错误 {len(rep.errors)} · 警告 {len(rep.warnings)}")
    print(f"文本  {args.text}（未标安全的简介由页面提示「简介含全书信息」）")

    if args.reader:
        from novel_atlas.reader.publish import build_reader

        try:
            result = build_reader(projected, str(out_dir), cutoff=args.cutoff,
                                  external=not args.single,
                                  require_complete=not args.allow_partial)
        except SystemExit:
            print(f"读者站未生成：投影数据已写到 {dst}，页面没有出。", file=sys.stderr)
            print("  cutoff 后不是全书覆盖，出页面要加 --allow-partial；或补齐批次后重跑。",
                  file=sys.stderr)
            return 1
        print(f"读者站 {result['entry']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
