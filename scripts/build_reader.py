#!/usr/bin/env python3
"""build_reader.py — 生成读者向世界档案页面 / 静态站。

交付形态由 `--delivery` 一处决定，默认单文件：

    single  单文件：数据内嵌 + 素材 base64（默认，适合发给别人）
    assets  数据内嵌 + 素材拷到 <out>/assets/（页面单文件，素材另带）
    link    data.js 外链 + 素材 assets/（站点部署、数据大时用）

用法：
    python scripts/build_reader.py --book output/凡人修仙传
    python scripts/build_reader.py --book output/fictional --out demo/reader/
    python scripts/build_reader.py --book output/凡人修仙传 --cutoff 120 --allow-partial
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _bootstrap  # noqa: E402,F401  (支持扁平模块分发形态)
from novel_atlas.book import add_book, book_of, load_data, out_path  # noqa: E402
from novel_atlas.reader.publish import build_reader  # noqa: E402


def build_parser() -> argparse.ArgumentParser:
    """只建 parser，不解析参数；供 MCP / JSON Schema 反射使用。"""
    ap = argparse.ArgumentParser(description="生成读者向世界档案页面 / 静态站")
    add_book(ap)
    ap.add_argument("--out", default="", help="输出目录（默认 <book>/reader）")
    ap.add_argument("--name", default="index.html", help="产物文件名（默认 index.html）")
    ap.add_argument("--cutoff", type=int, default=None,
                    help="冻结到第 N 章；默认输出已分析到的最大章节")
    ap.add_argument("--delivery", choices=["single", "assets", "link"], default="single",
                    help="交付形态：single 单文件（默认）/ assets 素材外链 / link 数据外链")
    ap.add_argument("--snapshot", action="store_true", help="同时写 versions/vN.json")
    ap.add_argument("--label", default="", help="快照标签，配合 --snapshot 用")
    ap.add_argument("--allow-partial", action="store_true",
                    help="允许未 100%% 覆盖的档案（样书/试读）；默认发布要求全书覆盖")
    return ap


def main():
    ap = build_parser()
    args = ap.parse_args()

    book = book_of(args.book)
    data = load_data(book)
    out = out_path(book, args.out, "reader")
    result = build_reader(data, out, name=args.name, cutoff=args.cutoff,
                          external=args.delivery == "link", snapshot=args.snapshot,
                          label=args.label, require_complete=not args.allow_partial,
                          assets="inline" if args.delivery == "single" else "link")
    m = result["manifest"]
    print(f"输出    {result['entry']}")
    print(f"读者进度 第 {m['reader']['cutoff_ch']} / {m['reader']['chapter_max']} 章"
          f"（全书 {m['reader']['total_chapters']} 章）")
    print(f"疑点    {m['anomalies']['visible']} / {m['anomalies']['total']} 条可见；地图 {m['map_levels']['global']}")
    print(f"规模    {m['counts']}")
    if result["stdout"]:
        print(result["stdout"].rstrip())
    if not m.get("publishable"):
        if args.cutoff is not None:
            print("提示    cutoff 副本 publishable=false；要发布全书请去掉 --cutoff 后重建")
        else:
            print("提示    数据未全覆盖 publishable=false；补齐批次后去掉 --allow-partial 重建")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
