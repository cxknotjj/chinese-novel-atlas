#!/usr/bin/env python3
"""把抽取批次合并为 schema v2.0 的 data.json。

实现已拆到 `novel_atlas.merge` 包；本文件只保留命令行入口。
"""

import argparse

import _bootstrap  # noqa: F401  (支持扁平模块分发形态)
from novel_atlas.merge.foreshadows import apply_status  # noqa: F401  (mentions.py 兼容)
from novel_atlas.merge.pipeline import merge_book


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("dir")
    ap.add_argument("--out", default="")
    ap.add_argument("--batches", default="", help="批次目录，默认 <dir>/out")
    ap.add_argument("--title", default="", help="覆盖书名（默认从源文件名解析）")
    ap.add_argument("--author", default="", help="覆盖作者")
    ap.add_argument("--genre", default="未标注")
    ap.add_argument("--platform", default="")
    ap.add_argument("--status", default="",
                    help="完结 / 连载中 / 太监；默认 完结，连载中的书请显式传 --status 连载中")
    ap.add_argument("--elapsed", type=int, default=0, help="处理耗时（秒），写入 meta.elapsed_sec")
    ap.add_argument("--allow-lint-errors", action="store_true",
                    help="批次自检有 error 也强行合并（不推荐）")
    args = ap.parse_args()
    status = args.status or "完结"

    data, merge_log, out, stats = merge_book(
        args.dir,
        out=args.out,
        batches=args.batches,
        title=args.title,
        author=args.author,
        genre=args.genre,
        platform=args.platform,
        status=status,
        elapsed=args.elapsed,
        allow_lint_errors=args.allow_lint_errors,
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
    print(f"状态    {status}" + ("（默认值：连载中的书请加 --status 连载中）" if not args.status else ""))
    print(f"输出    {out}")

    # level / branch 不会由批次自动生成，也不会被 merge 推导；整片缺失时地点志
    # 与地图分层会静默退化，所以在合并出口就点出来。
    no_tax = [p for p in (data.get("places") or [])
              if not (isinstance(p.get("level"), int) and p.get("branch"))]
    if no_tax:
        print(f"提示    {len(no_tax)} 个地点缺 level / branch：先跑 "
              f"place_levels.py --data {out} --check 看清单，再 --write 补能确定的")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
