#!/usr/bin/env python3
"""把 data.json 导出成作者/读者能直接用的格式。

    fs      伏笔清单 CSV（作者改稿对照，最重要）
    md      Markdown 设定集
    csv     角色表 CSV
    single  单文件 HTML 设定集
    site    多页静态站（可挂 GitHub Pages）
    reader  读者世界档案（按进度截断 + 疑点索引 + 地图分级）

用法：
    python scripts/export.py --book output/青云签到三十年 --format fs
    python scripts/export.py --book output/青云签到三十年 --format all
    python scripts/export.py --book output/青云签到三十年 --format md --out /tmp/导出

实现已拆到 `novel_atlas.export` 包；本文件只保留命令行入口。
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _bootstrap  # noqa: E402,F401  (支持扁平模块分发形态)
from novel_atlas.book import add_book, book_of, out_path  # noqa: E402
from novel_atlas.export.common import load  # noqa: E402
from novel_atlas.export.csv import export_csv, export_fs  # noqa: E402
from novel_atlas.export.html import export_single  # noqa: E402
from novel_atlas.export.markdown import export_md  # noqa: E402
from novel_atlas.export.site import export_site  # noqa: E402
from novel_atlas.reader.publish import build_reader  # noqa: E402


def export_reader(data: dict, out_dir: Path) -> Path:
    """读者站默认生成到 out_dir/reader/，入口 index.html。"""
    target = out_dir / "reader"
    build_reader(data, target, name="index.html", external=True)
    return target


def build_parser() -> argparse.ArgumentParser:
    """只建 parser，不解析参数；供 MCP / JSON Schema 反射使用。"""
    ap = argparse.ArgumentParser(description="把 data.json 导出成 CSV / Markdown / 静态站")
    add_book(ap)
    ap.add_argument("--format", required=True,
                    choices=["fs", "md", "csv", "single", "site", "reader", "all"],
                    help="导出格式：fs 原始分文件 / md / csv / single 单页 / site 站点 / "
                         "reader 读者站 / all 全导")
    ap.add_argument("--out", default="", help="输出目录（默认 <book>/export）")
    return ap


def main():
    ap = build_parser()
    args = ap.parse_args()

    book = book_of(args.book)
    d = load(book)
    out_dir = out_path(book, args.out, "export")
    out_dir.mkdir(parents=True, exist_ok=True)

    exporters = {
        "fs": export_fs,
        "md": export_md,
        "csv": export_csv,
        "single": export_single,
        "site": export_site,
        "reader": export_reader,
    }
    formats = list(exporters) if args.format == "all" else [args.format]

    meta = d.get("meta") or {}
    done = (meta.get("coverage") or {}).get("chapters_done")
    total = meta.get("chapters")
    if isinstance(done, int) and isinstance(total, int) and done != total and \
            ({"reader", "single"} & set(formats)):
        print(f"  ! 覆盖 {done}/{total} 章：读者站 manifest 会写 publishable=false；"
              "发布前补齐批次，或改用 build_reader.py --cutoff N 冻结副本", file=sys.stderr)

    made = [exporters[f](d, out_dir) for f in formats]

    for p in made:
        if p.is_dir():
            n = sum(1 for _ in p.rglob("*.html"))
            print(f"{p}/（{n} 个页面）")
        else:
            print(f"{p}（{p.stat().st_size / 1024:.1f} KB）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
