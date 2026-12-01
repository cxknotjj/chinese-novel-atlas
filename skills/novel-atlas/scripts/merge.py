#!/usr/bin/env python3
"""把抽取批次合并为 schema v2.0 的 data.json。

实现已拆到 `novel_atlas.merge` 包；本文件只保留命令行入口。
"""

import argparse
from pathlib import Path

import _bootstrap  # noqa: F401  (支持扁平模块分发形态)
from novel_atlas.merge.foreshadows import apply_status  # noqa: F401  (mentions.py 兼容)
from novel_atlas.merge.pipeline import merge_book

try:
    from lint_batch import check as lint_check, load_json as lint_load
except ImportError:  # 作为包被导入时没有单文件 lint_batch
    lint_check = None


def lint_batches(directory: str, batches: str) -> list[str]:
    """合并前复查每批，返回 error 列表；空列表表示可以合并。"""
    if lint_check is None:
        return []
    bdir = Path(batches) if batches else Path(directory) / "out"
    meta_path = Path(directory) / "chunk-meta.json"
    meta = lint_load(meta_path) if meta_path.exists() else {}
    chapters = Path(directory) / "chapters"
    chapters_dir = chapters if chapters.is_dir() else None
    problems: list[str] = []
    for p in sorted(bdir.glob("batch-*.json")):
        errors, _ = lint_check(lint_load(p), meta, chapters_dir)
        problems += [f"{p.name}：{msg}" for msg in errors]
    return problems


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("dir")
    ap.add_argument("--out", default="")
    ap.add_argument("--batches", default="", help="批次目录，默认 <dir>/out")
    ap.add_argument("--title", default="", help="覆盖书名（默认从源文件名解析）")
    ap.add_argument("--author", default="", help="覆盖作者")
    ap.add_argument("--genre", default="未标注")
    ap.add_argument("--platform", default="")
    ap.add_argument("--status", default="完结")
    ap.add_argument("--elapsed", type=int, default=0, help="处理耗时（秒），写入 meta.elapsed_sec")
    ap.add_argument("--allow-lint-errors", action="store_true",
                    help="批次自检有 error 也继续合并（不推荐，产物可能不合法）")
    args = ap.parse_args()

    problems = lint_batches(args.dir, args.batches)
    if problems and not args.allow_lint_errors:
        print(f"批次自检未通过（{len(problems)} 条 error），拒绝合并：")
        for msg in problems[:20]:
            print(f"  ✗ {msg}")
        if len(problems) > 20:
            print(f"  …其余 {len(problems) - 20} 条请用 lint_batch.py 逐批查看")
        print("修好批次后重跑 merge；确需强行合并加 --allow-lint-errors。")
        return 1

    data, merge_log, out, stats = merge_book(
        args.dir,
        out=args.out,
        batches=args.batches,
        title=args.title,
        author=args.author,
        genre=args.genre,
        platform=args.platform,
        status=args.status,
        elapsed=args.elapsed,
    )

    print(f"\n实体    {stats['entities_in']} → {stats['entities_out']}（去重）")
    print(f"关系    {stats['relations_in']} → {stats['relations_out']}（去重）")
    print(f"章节    {stats['chapters_out']} / {stats['chapters_total']}"
          f"（覆盖 {stats['chapters_out'] / max(stats['chapters_total'], 1):.1%}）")
    print(f"伏笔    {stats['foreshadows_in']} → {stats['foreshadows_out']}（去重），"
          f"超期阈值 {stats['threshold']} 章")
    print(f"境界    {stats['realms']}")
    print(f"地点    {stats['places']}　设定 {stats['concepts']}")
    print(f"空间关系 {stats['spatial']} 条（新增地点 {stats['spatial_places']} 个）")
    if stats.get("spatial_nodes"):
        print(f"示意坐标 {stats['spatial_nodes']} 个节点 / {stats['spatial_regions']} 个区域")
    print(f"字数    {stats['chars']:,}")
    print(f"输出    {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
