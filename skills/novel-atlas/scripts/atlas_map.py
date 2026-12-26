#!/usr/bin/env python3
# 由 scripts/sync_skills.py 从 scripts/atlas_map.py 生成，请勿手改。
r"""atlas_map.py — 地图的唯一入口：骨架、同步、底形、重排、审计与分级。

只做参数解析与输出分发；规则都在 novel_atlas.map 里。不生成像素地图，不猜证据坐标，
不替代 validate.py。示意 2D 的节点坐标可以自动摆放，但必须避让建筑与标签。

用法：
    python "<SKILL_DIR>/scripts/atlas_map.py" info
    python "<SKILL_DIR>/scripts/atlas_map.py" skeleton --book "output/我的书" --apply
    python "<SKILL_DIR>/scripts/atlas_map.py" --book "output/我的书" regen --seed 20261221
    python "<SKILL_DIR>/scripts/atlas_map.py" --book "output/我的书" audit
    python "<SKILL_DIR>/scripts/atlas_map.py" --book "output/我的书" apply-layout --in "<书名>-map-layout.json"
"""

import argparse
import json
import subprocess
import sys
from contextlib import contextmanager
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _bootstrap  # noqa: E402,F401  (扁平分发：把 novel_atlas.* 映射到同目录 na_*.py)
from novel_atlas.book import add_book, add_json, book_of, emit_json, read_json  # noqa: E402
from novel_atlas.cutoff import filter_data  # noqa: E402
from novel_atlas.diagnostics import Report  # noqa: E402
from novel_atlas.map import audit_data  # noqa: E402
from novel_atlas.map.audit import _place_levels  # noqa: E402
from novel_atlas.map.context import (atlas_asset_ids, atlas_asset_types,  # noqa: E402
                                     find_project_root)
from novel_atlas.map.contracts import CANVAS_MAX, CANVAS_MIN, canvas_valid  # noqa: E402
from novel_atlas.map.organic import apply_organic_layout  # noqa: E402
from novel_atlas.map.regen import regenerate_map_layout  # noqa: E402
from novel_atlas.map.skeleton import build_skeleton, enumerate_nodes  # noqa: E402
from novel_atlas.map.spatial_io import write_spatial  # noqa: E402
from novel_atlas.map_levels import compute_map_levels  # noqa: E402
from novel_atlas.store import ALL_DOMAINS, AtlasStore, atomic_write_text  # noqa: E402
from novel_atlas.validate import validate  # noqa: E402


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


def print_audit(report: dict) -> None:
    for key, value in report["stats"].items():
        print(f"  {key:<13} {value}")
    for msg in report["warnings"]:
        print(f"  ! {msg}")
    for msg in report["errors"]:
        print(f"  x {msg}")
    print(f"  {'结果':<13} {'通过' if not report['errors'] else '失败'} · 警告 {len(report['warnings'])} / 错误 {len(report['errors'])}")


def run_python(root: Path, script: str, extra: list[str], quiet: bool = False) -> None:
    """跑项目根下的另一个入口。quiet 时收起它的输出：--json 模式下 stdout 只能有一个 JSON。"""
    path = root / script
    if not path.is_file():
        raise SystemExit(f"找不到项目脚本：{path}")
    cmd = [sys.executable, str(path), *extra]
    if not quiet:
        print("  $ " + " ".join(cmd))
    proc = subprocess.run(cmd, cwd=str(root), capture_output=quiet, text=True)
    if proc.returncode != 0:
        if quiet and proc.stderr:
            print(proc.stderr, file=sys.stderr)
        raise SystemExit(proc.returncode)


def _canvas(value: str) -> list:
    """`WxH` → `[W, H]`；写法不对交给 argparse 报用法错误（退出码 2）。"""
    parts = value.strip().lower().replace("×", "x").replace(",", "x").split("x")
    try:
        nums = [float(parts[0]), float(parts[1])] if len(parts) == 2 else []
    except ValueError:
        nums = []
    if len(parts) != 2 or not canvas_valid(nums):
        raise argparse.ArgumentTypeError(
            f"写法应是 WxH（{CANVAS_MIN}–{CANVAS_MAX}，如 160x100），收到：{value}")
    return [int(v) if float(v).is_integer() else v for v in nums]


def _tri(value: str):
    """`auto` / `on` / `off` → None / True / False（None 表示按 regions[] 自己的标记）。"""
    return {"auto": None, "on": True, "off": False}[value]


def _book_spatial(book: Path):
    root_sp = book / "spatial.json"
    if not root_sp.is_file():
        return None
    doc = read_json(root_sp)
    if not isinstance(doc, dict):
        raise SystemExit(f"{root_sp} 顶层应为对象")
    return doc


def _layout_source(book: Path):
    """organic / regen 的输入：书根 spatial.json 优先，没有就用 atlas/spatial.json。"""
    root_sp = book / "spatial.json"
    sp_path = root_sp if root_sp.is_file() else book / "atlas" / "spatial.json"
    if not sp_path.is_file():
        raise SystemExit(f"找不到 spatial.json：{book}")
    places_path = book / "atlas" / "places.json"
    if not places_path.is_file():
        raise SystemExit(f"找不到 atlas/places.json：{book}")
    doc = read_json(sp_path)
    layout = doc.get("map_layout")
    if not isinstance(layout, dict):
        raise SystemExit(f"{sp_path} 里没有 map_layout")
    return sp_path, doc, layout, read_json(places_path)


def atlas_relations(book: Path) -> list:
    """atlas/relations.json 的关系列表：regen 按关系权重排势力超簇。"""
    rel_path = book / "atlas" / "relations.json"
    if not rel_path.is_file():
        return []
    data = json.loads(rel_path.read_text(encoding="utf-8"))
    return data.get("relations") or [] if isinstance(data, dict) else (data if isinstance(data, list) else [])


def cmd_info(args) -> None:
    root = find_project_root(args.project_root)
    png_ids, support_ids = atlas_asset_ids(root)
    print(f"project      {root}")
    print(f"atlas-kit    {len(png_ids)} web assets（含 {len(support_ids)} 个 support/role）")
    print(f"viewer       {root / 'template' / 'viewer.js'}")
    print(f"build        {root / 'scripts' / 'build.py'}")


def cmd_audit(args) -> None:
    root = find_project_root(args.project_root)
    book = book_of(args.book)
    report = audit_data(AtlasStore(book, needs=ALL_DOMAINS).data, root)
    code = 1 if report["errors"] else 0
    if args.json:
        emit_json("atlas_map audit", book, code, stats=report["stats"],
                  warnings=report["warnings"], errors=report["errors"])
    else:
        print_audit(report)
    if code:
        raise SystemExit(code)


def cmd_levels(args) -> None:
    book = book_of(args.book)
    data = AtlasStore(book, needs=ALL_DOMAINS).data
    if args.cutoff:
        data = filter_data(data, args.cutoff)
    levels = compute_map_levels(data)
    if args.json:
        emit_json("atlas_map levels", book, 0, levels=levels)
    else:
        print(json.dumps(levels, ensure_ascii=False, indent=2))


def cmd_build(args) -> None:
    root = find_project_root(args.project_root)
    book = book_of(args.book)
    out_dir = Path(args.out) if args.out else book
    if not out_dir.is_absolute():
        out_dir = (Path.cwd() / out_dir).resolve()

    data = AtlasStore(book, needs=ALL_DOMAINS).data
    report = audit_data(data, root)
    print_audit(report)
    if report["errors"]:
        raise SystemExit("审计失败，未构建。")
    if data.get("map_layout") is None:
        print(f"  {'提示':<13} 没有 map_layout，构建的是拓扑回退页；要地图先补 map_layout")

    out_dir.mkdir(parents=True, exist_ok=True)
    name = args.name
    run_python(root, "scripts/build.py",
               ["--book", str(book), "--out", str(out_dir), "--name", name,
                "--delivery", args.delivery])
    output = out_dir / name
    if not output.is_file():
        raise SystemExit(f"构建结束但找不到产物：{output}")
    print(f"  output       {output}")
    print(f"  bytes        {output.stat().st_size:,}")


def cmd_skeleton(args) -> None:
    book = book_of(args.book)
    data = dict(AtlasStore(book, needs=ALL_DOMAINS).data)
    places, meta = data.get("places") or [], data.get("meta") or {}
    root_doc = _book_spatial(book)
    existing = (root_doc or {}).get("map_layout")
    if not isinstance(existing, dict):
        existing = data.get("map_layout") if isinstance(data.get("map_layout"), dict) else None
    layout = build_skeleton(places, meta, existing=existing, fresh=args.fresh,
                            canvas=args.canvas)
    fresh = args.fresh or existing is None
    levels = _place_levels({"places": places})
    by_level = {f"L{k}": 0 for k in (1, 2, 3, 4)}
    for node in layout["nodes"]:
        if levels.get(node["place"]) in (1, 2, 3, 4):
            by_level[f"L{levels[node['place']]}"] += 1
    result = {"applied": bool(args.apply), "fresh": fresh,
              "canvas": layout["canvas"], "nodes": len(layout["nodes"]),
              "by_level": by_level,
              "preserved": [] if fresh else sorted(k for k in existing if k != "nodes"),
              "added": [], "removed": [], "skipped": []}
    if not fresh:
        # 增量对齐的变化：对照旧节点清单与枚举结果，逐个地点算出来
        old_ids = {n.get("place") for n in existing.get("nodes") or [] if isinstance(n, dict)}
        new_ids = {n["place"] for n in layout["nodes"]}
        wanted = {n["place"] for n in enumerate_nodes(places, layout["canvas"])}
        result.update(added=sorted(new_ids - old_ids), removed=sorted(old_ids - new_ids),
                      skipped=sorted(wanted - new_ids))
    if args.apply:
        root_path, atlas_path = write_spatial(
            book, relations=data.get("spatial_relations") or [], layout=layout, root_doc=root_doc)
        result["root"], result["atlas"] = str(root_path), str(atlas_path)

    if args.json:
        emit_json("atlas_map skeleton", book, 0, **result)
        return
    if fresh:
        print(f"skeleton：新建 {result['nodes']} 节点 {by_level}，画布 {layout['canvas']}")
    else:
        kept = result["nodes"] - len(result["added"])
        print(f"skeleton：对齐到 {result['nodes']} 节点 · 保留 {kept} · 新增 {len(result['added'])} "
              f"· 移除 {len(result['removed'])}，画布 {layout['canvas']}")
        for label, key in (("新增", "added"), ("移除", "removed"), ("保留", "preserved")):
            if result[key]:
                print(f"  {label} {'、'.join(result[key])}")
        if result["skipped"]:
            print(f"  未落位（层内没有锚点，也没有不冲突的空位）{'、'.join(result['skipped'])}")
    if args.apply:
        print(f"  写入 {result['root']}、{result['atlas']}")
        print("  下一步：atlas_map.py regen")
    else:
        print("  预览模式：加 --apply 写入（随后跑 atlas_map.py regen）")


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
    with _human_output(args.json):
        report = audit_data(data, root)
        print_audit(report)
        rep = Report()
        validate(data, rep, book=book)
        for rule, msg in rep.errors:
            print(f"  x [{rule}] {msg}")
    if report["errors"] or rep.errors:
        raise SystemExit("校验失败，未写回任何文件。")
    paths = write_spatial(book, relations=relations, layout=layout, root_doc=root_doc)
    if not args.json:
        print(f"  写入 {paths[0]}、{paths[1]}")
    if args.build:
        run_python(root, "scripts/build.py", ["--book", str(book)], quiet=args.json)
    if args.json:
        emit_json("atlas_map spatial-sync", book, 0, root=str(paths[0]), atlas=str(paths[1]))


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
    with _human_output(args.json):
        print_audit(report)
    if report["errors"]:
        raise SystemExit("布局校验失败，未写回任何文件。")
    sdoc = _book_spatial(book) or {
        "meta": {"note": "人工证据化整理"}, "places": [],
        "spatial_relations": data.get("spatial_relations") or []}
    paths = write_spatial(book, relations=data.get("spatial_relations") or [],
                          layout=layout, root_doc=sdoc)
    if args.json:
        emit_json("atlas_map apply-layout", book, 0, root=str(paths[0]), atlas=str(paths[1]))
    else:
        print(f"  写入 {paths[0]}、{paths[1]}")


def cmd_organic(args) -> None:
    book = book_of(args.book)
    sp_path, doc, layout, places = _layout_source(book)
    ids = {x.strip() for x in args.regions.split(",") if x.strip()} or None
    changed = apply_organic_layout(layout, places, region_ids=ids, islands=_tri(args.islands),
                                   bays=_tri(args.bays), seed=args.seed)
    if changed:
        atomic_write_text(sp_path, json.dumps(doc, ensure_ascii=False, indent=2) + "\n")
    if args.json:
        emit_json("atlas_map organic", book, 0, changed=changed,
                  regions=len(layout.get("regions") or []), path=str(sp_path))
    else:
        print(f"已生成 {len(changed)} 个区块：{', '.join(changed) or '无'}")
        print(f"写入 {sp_path}")


def cmd_regen(args) -> None:
    root = find_project_root(args.project_root)
    book = book_of(args.book)
    _sp_path, _doc, layout, places = _layout_source(book)
    new_layout = regenerate_map_layout(
        layout, places, seed=args.seed, islands=_tri(args.islands), bays=_tri(args.bays),
        asset_types=atlas_asset_types(root), relations=atlas_relations(book))

    atlas_data = dict(AtlasStore(book, needs=ALL_DOMAINS).data)
    atlas_data["map_layout"] = new_layout
    report = audit_data(atlas_data, root)
    rep = Report()
    validate(atlas_data, rep, book=book)
    if report["errors"] or rep.errors:
        for msg in report["errors"]:
            print(f"  x {msg}", file=sys.stderr)
        for rule, msg in rep.errors:
            print(f"  x [{rule}] {msg}", file=sys.stderr)
        raise SystemExit("地图校验失败，未写回任何文件。")

    write_spatial(book, relations=atlas_data.get("spatial_relations") or [],
                  layout=new_layout)
    run_python(root, "scripts/build.py", ["--book", str(book)], quiet=args.json)

    old_regions = {r.get("id"): r for r in layout.get("regions") or [] if isinstance(r, dict)}
    changed = [r.get("id") for r in new_layout.get("regions") or []
               if isinstance(r, dict) and r != old_regions.get(r.get("id"))]
    if args.json:
        emit_json("atlas_map regen", book, 0, changed=changed,
                  regions=len(new_layout.get("regions") or []),
                  nodes=len(new_layout.get("nodes") or []),
                  warnings=len(report["warnings"]), built=True,
                  path=str(book / "spatial.json"))
    else:
        print(f"已重生成 {len(new_layout.get('regions') or [])} 区块 / "
              f"{len(new_layout.get('nodes') or [])} 节点，变更 {len(changed)} 区块")
        print(f"写入 {book / 'spatial.json'}\n重建页面 {book / 'index.html'}")


def build_parser() -> argparse.ArgumentParser:
    """只建 parser，不解析参数；供 MCP / JSON Schema 反射使用。"""
    ap = argparse.ArgumentParser(
        description="Novel Atlas 地图入口：骨架 / 同步 / 底形 / 重排 / 审计 / 分级")
    ap.add_argument("--project-root", default=None,
                    help="Novel Atlas 项目根（含 atlas-kit / scripts）；默认取脚本所在的项目")
    # 顶层也收 --book / --json：写成 `--book X audit` 和 `audit --book X` 都能用。
    # 子 parser 用 hidden=True（SUPPRESS），不覆盖这里已解析的值；info 不需要书，
    # 所以顶层不能 required=True，改由 main 按子命令标注的 needs_book 检查。
    add_book(ap, required=False, help_text="书目录（含 atlas/）；info 子命令不需要")
    add_json(ap)
    sub = ap.add_subparsers(dest="command", required=True)

    sub.add_parser("info", help="检查项目根与底件状态").set_defaults(func=cmd_info)

    def book_command(name: str, help: str, func) -> argparse.ArgumentParser:
        """需要书的子命令：--book / --json 两边各挂一次（见 book.add_book）。"""
        p = sub.add_parser(name, help=help)
        add_book(p, hidden=True)
        add_json(p, hidden=True)
        p.set_defaults(func=func, needs_book=True)
        return p

    p_skeleton = book_command("skeleton", "从 places 生成或增量对齐节点骨架（默认预览）", cmd_skeleton)
    p_skeleton.add_argument("--canvas", type=_canvas, default=None,
                            help="画布 WxH（如 160x100）；默认保留旧画布或按节点数估算")
    p_skeleton.add_argument("--fresh", action="store_true", help="丢弃旧 map_layout 全量重建（含默认 atlas）")
    p_skeleton.add_argument("--apply", action="store_true", help="写回书根 spatial.json 与 atlas/spatial.json")

    p_sync = book_command("spatial-sync", "校验书根 spatial.json 并同步 atlas 与 manifest", cmd_spatial_sync)
    p_sync.add_argument("--build", action="store_true", help="同步后重建页面")

    p_apply = book_command(
        "apply-layout", "把导出的 map_layout JSON 校验后写回 spatial.json 与 atlas/spatial.json",
        cmd_apply_layout)
    p_apply.add_argument("--in", dest="input", required=True,
                         help="编排器导出的 <书名>-map-layout.json 路径")

    p_organic = book_command("organic", "生成 L1/L2 固定有机底形（只写 regions[]，不重排节点）", cmd_organic)
    p_organic.add_argument("--regions", default="", help="逗号分隔的 region id；默认全部区域")
    p_organic.add_argument("--islands", choices=["auto", "on", "off"], default="auto",
                           help="岛链：auto 按 regions[].islands（缺省关闭）；on 全部生成；off 全部不生成")
    p_organic.add_argument("--bays", choices=["auto", "on", "off"], default="auto",
                           help="海湾：auto 按 regions[].bays（缺省关闭）；on 全部生成；off 全部不生成")
    p_organic.add_argument("--seed", default=None,
                           help="底形种子盐值；不传沿用 region id 派生种子，传入后改变主岛/海湾/小岛形状")

    p_regen = book_command("regen", "整图重生成：重排节点、补齐缺省几何、写回并重建页面", cmd_regen)
    p_regen.add_argument("--islands", choices=["auto", "on", "off"], default="auto",
                         help="岛链：auto 按 regions[].islands（缺省关闭）；on 全部生成；off 全部不生成")
    p_regen.add_argument("--bays", choices=["auto", "on", "off"], default="auto",
                         help="海湾：auto 按 regions[].bays（缺省关闭）；on 全部生成；off 全部不生成")
    p_regen.add_argument("--seed", default=None,
                         help="底形种子盐值；不传沿用 region id 派生种子，传入后改变主岛/海湾/小岛形状")

    book_command("audit", "审计 map_layout / atlas", cmd_audit)

    p_levels = book_command("levels", "输出 M0–M4 地图证据等级", cmd_levels)
    p_levels.add_argument("--cutoff", type=int, default=None, help="按第 N 章截断后再分级")

    p_build = book_command("build", "审计后构建单页页面", cmd_build)
    p_build.add_argument("--out", default="", help="输出目录（默认书目录）")
    p_build.add_argument("--name", default="index.html",
                         help="输出文件名，默认 index.html（单页档案固定这一个名字）")
    p_build.add_argument("--delivery", choices=["single", "assets", "link"], default="single",
                         help="交付形态：single 单文件（默认）/ assets 素材外链 / link 数据外链")
    return ap


def main() -> None:
    ap = build_parser()
    args = ap.parse_args()
    if getattr(args, "needs_book", False) and not getattr(args, "book", None):
        ap.error("--book 需要书目录，例如 --book output/某书")
    args.func(args)


if __name__ == "__main__":
    main()
