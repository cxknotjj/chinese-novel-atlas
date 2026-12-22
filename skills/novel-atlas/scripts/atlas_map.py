#!/usr/bin/env python3
# 由 scripts/sync_skills.py 从 scripts/atlas_map.py 生成，请勿手改。
r"""atlas_map.py — Novel Atlas 地图渲染 skill 的统一入口。

只做三件事：审计 map_layout/atlas、输出 M0–M4 证据等级、调用项目 build.py 出单文件页。
不生成像素地图，不猜证据坐标，不替代项目自带的 validate.py。示意 2D 的节点坐标可以按包含关系随机/自动摆放，但必须避让建筑与标签。

用法：
    python "<SKILL_DIR>/scripts/atlas_map.py" --project-root "<SKILL_DIR>" info
    python "<SKILL_DIR>/scripts/atlas_map.py" --project-root "<SKILL_DIR>" audit --book "output/我的书"
    python "<SKILL_DIR>/scripts/atlas_map.py" --project-root "<SKILL_DIR>" levels --book "output/我的书"
    python "<SKILL_DIR>/scripts/atlas_map.py" --project-root "<SKILL_DIR>" build --book "output/我的书"
    python "<SKILL_DIR>/scripts/atlas_map.py" --project-root "<SKILL_DIR>" apply-layout --book "output/我的书" --in "<书名>-map-layout.json"
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _bootstrap  # noqa: E402,F401  (扁平分发：把 novel_atlas.* 映射到同目录 na_*.py)
from novel_atlas.book import add_book, book_of, read_json  # noqa: E402
from novel_atlas.diagnostics import Report  # noqa: E402
from novel_atlas.map import audit_data, seed_nodes  # noqa: E402,F401  (再导出给测试与其它脚本)
from novel_atlas.map.audit import _place_levels  # noqa: E402
from novel_atlas.map.context import atlas_asset_ids, find_project_root  # noqa: E402
from novel_atlas.map.contracts import CANVAS_MAX, CANVAS_MIN, canvas_valid  # noqa: E402
from novel_atlas.map.skeleton import build_skeleton  # noqa: E402
from novel_atlas.map.spatial_io import write_spatial  # noqa: E402
from novel_atlas.store import ALL_DOMAINS, AtlasStore  # noqa: E402
from novel_atlas.validate import validate  # noqa: E402

def print_audit(report: dict, as_json: bool) -> None:
    if as_json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return
    for key, value in report["stats"].items():
        print(f"  {key:<13} {value}")
    for msg in report["warnings"]:
        print(f"  ! {msg}")
    for msg in report["errors"]:
        print(f"  x {msg}")
    print(f"  {'结果':<13} {'通过' if not report['errors'] else '失败'} · 警告 {len(report['warnings'])} / 错误 {len(report['errors'])}")


def run_python(root: Path, script: str, extra: list[str]) -> None:
    path = root / script
    if not path.is_file():
        raise SystemExit(f"找不到项目脚本：{path}")
    cmd = [sys.executable, str(path), *extra]
    print("  $ " + " ".join(cmd))
    subprocess.run(cmd, check=True, cwd=str(root))


def cmd_info(args) -> None:
    root = find_project_root(args.project_root)
    png_ids, support_ids = atlas_asset_ids(root)
    print(f"project      {root}")
    print(f"atlas-kit    {len(png_ids)} web assets（含 {len(support_ids)} 个 support/role）")
    print(f"viewer       {root / 'template' / 'viewer.js'}")
    print(f"build        {root / 'scripts' / 'build.py'}")


def cmd_audit(args) -> None:
    root = find_project_root(args.project_root)
    report = audit_data(AtlasStore(book_of(args.book), needs=ALL_DOMAINS).data, root)
    print_audit(report, args.json)
    if report["errors"]:
        raise SystemExit(1)


def cmd_levels(args) -> None:
    root = find_project_root(args.project_root)
    data = AtlasStore(book_of(args.book), needs=ALL_DOMAINS).data
    sys.path.insert(0, str(root / "scripts"))
    from novel_atlas.cutoff import filter_data
    from novel_atlas.map_levels import compute_map_levels

    if args.cutoff:
        data = filter_data(data, args.cutoff)
    print(json.dumps(compute_map_levels(data), ensure_ascii=False, indent=2))


def cmd_build(args) -> None:
    root = find_project_root(args.project_root)
    book = book_of(args.book)
    out_dir = Path(args.out) if args.out else book
    if not out_dir.is_absolute():
        out_dir = (Path.cwd() / out_dir).resolve()

    data = AtlasStore(book, needs=ALL_DOMAINS).data
    report = audit_data(data, root)
    print_audit(report, False)
    if report["errors"]:
        raise SystemExit("审计失败，未构建。")
    if data.get("map_layout") is None:
        print(f"  {'提示':<13} 没有 map_layout，构建的是拓扑回退页；要地图先补 map_layout")

    out_dir.mkdir(parents=True, exist_ok=True)
    name = args.name
    extra = ["--book", str(book), "--out", str(out_dir), "--name", name,
             "--delivery", args.delivery]
    run_python(root, "scripts/build.py", extra)
    output = out_dir / name
    if not output.is_file():
        raise SystemExit(f"构建结束但找不到产物：{output}")
    print(f"  output       {output}")
    print(f"  bytes        {output.stat().st_size:,}")


def cmd_seed(args) -> None:
    root = find_project_root(args.project_root)
    book = book_of(args.book)
    data = AtlasStore(book, needs=ALL_DOMAINS).data
    ml = data.get("map_layout")
    if not isinstance(ml, dict):
        raise SystemExit("没有 map_layout：先按 references/map.md 写地图骨架，再 seed")
    try:
        levels = tuple(int(x) for x in args.levels.split(",") if x.strip())
    except ValueError:
        raise SystemExit("--levels 写法应是 2 或 2,3")
    known = {r.get("layer") for r in ml.get("regions") or [] if r.get("layer")}
    known |= {n.get("layer") for n in ml.get("nodes") or [] if n.get("layer")}
    if args.layer and args.layer not in known:
        raise SystemExit(f"--layer 不是当前地图层：{args.layer}；现有层：{', '.join(sorted(known))}")
    added, skipped = seed_nodes(data, levels, args.layer or None)

    if args.json:
        print(json.dumps({
            "levels": list(levels), "layer": args.layer or None,
            "added": added,
            "skipped": [{"place": pid, "reason": why} for pid, why in skipped],
        }, ensure_ascii=False, indent=2))
    else:
        print(f"seed：新增 {len(added)} 个节点 · 跳过 {len(skipped)} 个"
              f"（levels={args.levels}{'，layer=' + args.layer if args.layer else ''}）")
        for n in added:
            print(f"  + {n['place']:<24} ({n['x']}, {n['y']}) layer={n['layer']}")
        for pid, why in skipped:
            print(f"  - {pid:<24} {why}")

    if args.apply and added:
        ml.setdefault("nodes", []).extend(added)
        from novel_atlas.store import write_atlas
        target = write_atlas(book, data)
        spatial = book / "spatial.json"
        if spatial.is_file():
            sdoc = read_json(spatial)
            sml = sdoc.get("map_layout")
            if isinstance(sml, dict):
                sml.setdefault("nodes", []).extend(added)
                from novel_atlas.store import atomic_write_text
                atomic_write_text(spatial,
                                  json.dumps(sdoc, ensure_ascii=False, indent=2) + "\n",
                                  encoding="utf-8")
                print(f"  写入 {spatial}")
        print(f"  写入 {target}")
    elif args.apply:
        print("  没有需要补的节点")


def _parse_canvas(value: str) -> list:
    parts = value.strip().lower().replace("×", "x").replace(",", "x").split("x")
    try:
        nums = [float(parts[0]), float(parts[1])] if len(parts) == 2 else []
    except ValueError:
        nums = []
    if len(parts) != 2 or not canvas_valid(nums):
        raise SystemExit(f"--canvas 写法应是 WxH（{CANVAS_MIN}–{CANVAS_MAX}，如 160x100）：{value}")
    return [int(v) if float(v).is_integer() else v for v in nums]


def _book_spatial(book: Path):
    root_sp = book / "spatial.json"
    if not root_sp.is_file():
        return None
    doc = read_json(root_sp)
    if not isinstance(doc, dict):
        raise SystemExit(f"{root_sp} 顶层应为对象")
    return doc


def cmd_skeleton(args) -> None:
    book = book_of(args.book)
    data = dict(AtlasStore(book, needs=ALL_DOMAINS).data)
    places, meta = data.get("places") or [], data.get("meta") or {}
    root_doc = _book_spatial(book)
    existing = (root_doc or {}).get("map_layout")
    if not isinstance(existing, dict):
        existing = data.get("map_layout") if isinstance(data.get("map_layout"), dict) else None
    layout = build_skeleton(places, meta, existing=existing, fresh=args.fresh,
                            canvas=_parse_canvas(args.canvas) if args.canvas else None)
    fresh = args.fresh or existing is None
    levels = _place_levels({"places": places})
    by_level = {f"L{k}": 0 for k in (1, 2, 3, 4)}
    for node in layout["nodes"]:
        if levels.get(node["place"]) in (1, 2, 3, 4):
            by_level[f"L{levels[node['place']]}"] += 1
    preserved = [] if fresh else sorted(k for k in (existing or {}) if k not in ("nodes", "regions"))
    result = {"ok": True, "applied": bool(args.apply), "fresh": fresh,
              "canvas": layout["canvas"], "nodes": len(layout["nodes"]),
              "by_level": by_level, "preserved": preserved}
    if args.apply:
        # 重建先清空 regions，旧语义字段的 region 引用等 map_organic --all 才闭合，不跑整图审计
        root_path, atlas_path = write_spatial(
            book, relations=data.get("spatial_relations") or [], layout=layout, root_doc=root_doc)
        result["root"], result["atlas"] = str(root_path), str(atlas_path)
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(f"skeleton：{'新建' if fresh else '重建'} {result['nodes']} 节点 "
              f"{by_level}，画布 {layout['canvas']}")
        if preserved:
            print(f"  保留：{'、'.join(preserved)}")
        print(f"  写入 {root_path}、{atlas_path}\n  下一步：map_organic.py --all"
              if args.apply else "  预览模式：加 --apply 写入（随后跑 map_organic.py --all）")


def cmd_spatial_sync(args) -> None:
    root = find_project_root(args.project_root)
    book = book_of(args.book)
    root_sp = book / "spatial.json"
    if not root_sp.is_file():
        raise SystemExit(f"找不到书根 spatial.json：{root_sp}（spatial-sync 以它为唯一编辑源）")
    root_doc = read_json(root_sp)
    if not isinstance(root_doc, dict):
        raise SystemExit(f"{root_sp} 顶层应为对象")
    relations = root_doc.get("spatial_relations")
    if relations is None:
        relations = []
    if not isinstance(relations, list):
        raise SystemExit(f"{root_sp} 的 spatial_relations 必须是数组")
    data = dict(AtlasStore(book, needs=ALL_DOMAINS).data)
    data["spatial_relations"] = relations
    layout = root_doc.get("map_layout")
    if layout is not None:
        data["map_layout"] = layout
    else:
        data.pop("map_layout", None)
    report = audit_data(data, root)
    print_audit(report, False)
    rep = Report()
    validate(data, rep, book=book)
    for rule, msg in rep.errors:
        print(f"  x [{rule}] {msg}")
    if report["errors"] or rep.errors:
        raise SystemExit("校验失败，未写回任何文件。")
    paths = write_spatial(book, relations=relations, layout=layout, root_doc=root_doc)
    print(f"  写入 {paths[0]}、{paths[1]}")
    if args.build:
        run_python(root, "scripts/build.py", ["--book", str(book)])


def cmd_apply_layout(args) -> None:
    """把编排器导出的 map_layout JSON 校验后写回源 spatial.json 与 atlas/spatial.json。"""
    root = find_project_root(args.project_root)
    book = book_of(args.book)
    payload = read_json(Path(args.input).expanduser())
    if not isinstance(payload, dict):
        raise SystemExit(f"{args.input} 顶层应为对象")
    layout = payload.get("map_layout") if isinstance(payload.get("map_layout"), dict) else payload
    if not isinstance(layout, dict):
        raise SystemExit(f"{args.input} 里找不到 map_layout 对象")
    data = dict(AtlasStore(book, needs=ALL_DOMAINS).data)
    data["map_layout"] = layout
    report = audit_data(data, root)
    print_audit(report, False)
    if report["errors"]:
        raise SystemExit("布局校验失败，未写回任何文件。")
    sdoc = _book_spatial(book) or {
        "meta": {"note": "人工证据化整理"}, "places": [],
        "spatial_relations": data.get("spatial_relations") or []}
    paths = write_spatial(book, relations=data.get("spatial_relations") or [],
                          layout=layout, root_doc=sdoc)
    print(f"  写入 {paths[0]}、{paths[1]}")


def build_parser() -> argparse.ArgumentParser:
    """只建 parser，不解析参数；供 MCP / JSON Schema 反射使用。"""
    ap = argparse.ArgumentParser(description="Novel Atlas 地图渲染 skill")
    ap.add_argument("--project-root", default=None, help="Novel Atlas 项目根（含 atlas-kit / scripts）")
    # 顶层也收 --book：写成 `--book X audit` 和 `audit --book X` 都能用。
    # 子 parser 用 hidden=True（SUPPRESS），不覆盖这里已解析的值；info 不需要书，
    # 所以顶层不能 required=True，改由 main 按子命令标注的 needs_book 检查。
    add_book(ap, required=False, help_text="书目录（含 atlas/）；info 子命令不需要")
    sub = ap.add_subparsers(dest="command", required=True)

    p_info = sub.add_parser("info", help="检查项目根与底件状态")
    p_info.set_defaults(func=cmd_info)

    p_audit = sub.add_parser("audit", help="审计 map_layout / atlas")
    add_book(p_audit, hidden=True)
    p_audit.add_argument("--json", action="store_true", help="输出 JSON")
    p_audit.set_defaults(func=cmd_audit, needs_book=True)

    p_seed = sub.add_parser("seed", help="从 places 给已有地图层补缺失节点（默认只预览）")
    add_book(p_seed, hidden=True)
    p_seed.add_argument("--levels", default="2", help="要补的 level，逗号分隔，默认 2")
    p_seed.add_argument("--layer", default="", help="只补指定地图层 id；默认所有当前层")
    p_seed.add_argument("--apply", action="store_true", help="写入 atlas/spatial.json 与源 spatial.json（存在时）")
    p_seed.add_argument("--json", action="store_true", help="输出 JSON")
    p_seed.set_defaults(func=cmd_seed, needs_book=True)

    p_levels = sub.add_parser("levels", help="输出 M0–M4 地图证据等级")
    add_book(p_levels, hidden=True)
    p_levels.add_argument("--cutoff", type=int, default=None, help="按第 N 章截断后再分级")
    p_levels.set_defaults(func=cmd_levels, needs_book=True)

    p_build = sub.add_parser("build", help="审计后构建单页页面")
    add_book(p_build, hidden=True)
    p_build.add_argument("--out", default="", help="输出目录（默认书目录）")
    p_build.add_argument("--name", default="index.html",
                         help="输出文件名，默认 index.html（单页档案固定这一个名字）")
    p_build.add_argument("--delivery", choices=["single", "assets", "link"], default="single",
                         help="交付形态：single 单文件（默认）/ assets 素材外链 / link 数据外链")
    p_build.set_defaults(func=cmd_build, needs_book=True)

    p_apply = sub.add_parser("apply-layout", help="把导出的 map_layout JSON 校验后写回 spatial.json 与 atlas/spatial.json")
    add_book(p_apply, hidden=True)
    p_apply.add_argument("--in", dest="input", required=True,
                         help="编排器导出的 <书名>-map-layout.json 路径")
    p_apply.set_defaults(func=cmd_apply_layout, needs_book=True)

    p_skeleton = sub.add_parser("skeleton", help="从 places 生成完整节点骨架（默认预览）")
    add_book(p_skeleton, hidden=True)
    p_skeleton.add_argument("--canvas", default="",
                            help="画布 WxH（如 160x100）；默认保留旧画布或按节点数估算")
    p_skeleton.add_argument("--fresh", action="store_true", help="丢弃旧 map_layout 全量重建（含默认 atlas）")
    p_skeleton.add_argument("--apply", action="store_true", help="写回书根 spatial.json 与 atlas/spatial.json")
    p_skeleton.add_argument("--json", action="store_true", help="输出 JSON")
    p_skeleton.set_defaults(func=cmd_skeleton, needs_book=True)

    p_sync = sub.add_parser("spatial-sync", help="校验书根 spatial.json 并同步 atlas 与 manifest")
    add_book(p_sync, hidden=True)
    p_sync.add_argument("--build", action="store_true", help="同步后重建页面")
    p_sync.set_defaults(func=cmd_spatial_sync, needs_book=True)
    return ap


def main() -> None:
    ap = build_parser()
    args = ap.parse_args()
    if getattr(args, "needs_book", False) and not getattr(args, "book", None):
        ap.error("--book 需要书目录，例如 --book output/某书（info 子命令不需要）")
    args.func(args)


if __name__ == "__main__":
    main()
