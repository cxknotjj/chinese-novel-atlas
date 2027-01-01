#!/usr/bin/env python3
# 由 scripts/sync_skills.py 从 scripts/build.py 生成，请勿手改。
"""build.py — 把 atlas/ 档案注入视图模板，产出可双击打开的 index.html。

**产物名固定为 `index.html`**：一本书只有一份单页地图集，文件名不再随命令变化
（以前默认 `atlas.html`，同一份数据被复制成两个名字，用户分不清哪个才是最新的）。
要另存再显式传 `--name`。

模板源码放在 template/：viewer.html 是页面骨架，viewer.css 负责样式，
viewer.js 只是很薄的入口；实际交互按职责平铺在 template/*.js，
build 时按文件名顺序拼进入口 IIFE，再内联回单文件。demo 和每本书的
单页都由同一份源码生成，不再手工复制，避免模板分叉。

默认产出**单文件** HTML（数据内嵌、素材 base64 内联，发给别人只用传一个文件）。
构建前先过 `validate`，再过地图审计（`atlas_map.py audit` 那一套），任一有 error 就不出页面。
交付形态由 `--delivery` 一处决定：

    single  单文件：数据内嵌 + 素材 base64（默认）
    assets  数据内嵌 + 素材拷到 <out>/assets/（页面还是单文件，素材另带）
    link    atlas-web/*.js 按域外链 + 素材 assets/（数据大、要反复重建视图时用）

用法：
    python "<SKILL_DIR>/scripts/build.py" --book "output/我的书"
    python "<SKILL_DIR>/scripts/build.py" --book "output/我的书" --out demo/
    python "<SKILL_DIR>/scripts/build.py" --book "output/我的书" --delivery link
"""

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _bootstrap  # noqa: E402,F401  (支持扁平模块分发形态)
from novel_atlas.book import (add_book, add_json, anomalies_file, book_of, clear_meta_keys,  # noqa: E402
                              emit_json, read_json, read_meta, write_meta)
from novel_atlas.export.assets import (ASSET_RE, CSS_TAG, DATA_TAG, JS_TAG,  # noqa: E402
                                       ROOT, _inline_stats, asset_source,
                                       bg_image_url, inline_assets, inline_images,
                                       load_asset_manifest, load_css_source,
                                       load_viewer_source, resolve_asset_manifest)
from novel_atlas.export.web import _lazy_stats, _write_lazy_web  # noqa: E402
from novel_atlas.map import audit_data  # noqa: E402
from novel_atlas.store import ALL_DOMAINS, NON_WEB_SLICES, AtlasStore  # noqa: E402
from novel_atlas.store import SLICES, atlas_stale_reason  # noqa: E402

def build_parser() -> argparse.ArgumentParser:
    """只建 parser，不解析参数；供 MCP / JSON Schema 反射使用。"""
    ap = argparse.ArgumentParser(description="把 atlas/ 注入视图模板，产出 index.html")
    add_book(ap)
    ap.add_argument("--out", default="", help="输出目录（默认书目录本身）")
    ap.add_argument("--name", default="index.html",
                    help="输出文件名，默认 index.html（单页档案固定这一个名字）")
    ap.add_argument("--template", default=str(ROOT / "template" / "viewer.html"),
                    help="单页档案的 HTML 模板（默认 template/viewer.html）")
    ap.add_argument("--delivery", choices=["single", "assets", "link"], default="single",
                    help="交付形态：single 单文件（默认）/ assets 素材外链 / link 数据外链")
    ap.add_argument("--with-anomalies", action="store_true",
                    help="注入 <book>/anomalies.json：首页疑点卡片与疑点视图有数据"
                         "（地图等级始终计算，不依赖此开关）")
    ap.add_argument("--bg-image", default=None, metavar="PATH",
                    help="可选：整页淡水墨背景图（图片路径，图由使用者自备）。"
                         "构建成功后写回 meta.json 的 bg_image（书目录相对路径或绝对路径），"
                         "之后重建不必再传；传空串清除该配置。不传则读 meta.bg_image，"
                         "两者都没有时默认关闭，页面与包体积完全不变")
    ap.add_argument("--no-bg-image", action="store_true",
                    help="本次禁用整页背景图（即使 meta.json 配置了 bg_image 也不注入；"
                         "不改动配置，要清除配置用 --bg-image \"\"）")
    ap.add_argument("--strict", action="store_true",
                    help="把校验警告也视为失败")
    ap.add_argument("--skip-validate", action="store_true",
                    help="跳过构建前的 atlas 契约校验与地图审计（仅用于临时预览；"
                         "atlas_map.py regen / spatial-sync --build 在自己校验通过后会带上它）")
    ap.add_argument("--allow-stale", action="store_true",
                    help="atlas 比 out/batch-*.json 旧时仍构建（不推荐：页面会与批次不一致）")
    add_json(ap)
    return ap

def resolve_bg_image(args, book):
    """整页背景图三态解析：--no-bg-image 本次禁用；--bg-image 本次覆盖并写回 meta；
    都没传时读 meta.json 的 bg_image（书目录相对路径或绝对路径）。

    返回 (bg_src|None, 来源标签|None, pending|None)：pending 是页面成功写出后
    要落盘的 meta 动作（("set", 值) / ("clear", 键)）——失败路径不污染配置。
    """
    if args.no_bg_image:
        return None, None, None
    if args.bg_image is not None:
        if args.bg_image == "":
            return None, None, ("clear", "bg_image")
        p = Path(args.bg_image).expanduser()
        if not p.is_file():
            raise SystemExit(f"找不到背景图：{args.bg_image}")
        rp = p.resolve()
        try:
            value = rp.relative_to(book.resolve()).as_posix()
        except ValueError:
            value = str(rp)
        return rp, "--bg-image", ("set", value)
    meta_bg = read_meta(book).get("bg_image")
    if not meta_bg:
        return None, None, None
    p = Path(meta_bg).expanduser()
    rp = p if p.is_absolute() else book / p
    if not rp.is_file():
        raise SystemExit(f"找不到背景图：{meta_bg}（meta.json 的 bg_image，"
                         f"相对书目录 {book} 解析；要清除配置用 --bg-image \"\"）")
    return rp.resolve(), "meta.json", None


def main():
    ap = build_parser()
    args = ap.parse_args()

    book = book_of(args.book)
    bg_src, bg_from, bg_pending = resolve_bg_image(args, book)
    data = AtlasStore(book, needs=ALL_DOMAINS).data
    # 流程要走完才出页面：atlas 必须由 merge 生成（缺了就由 AtlasStore 报错），
    # 且不能比批次旧——补了批次却没重跑 merge，页面就是半成品。
    if not args.allow_stale:
        stale = atlas_stale_reason(book)
        if stale:
            raise SystemExit(f"{stale}\n  （确实要预览半成品加 --allow-stale）")

    # 交付形态只在一个开关上表达，内部再拆成「数据是否外链」与「素材是否内联」两个维度
    asset_mode = "inline" if args.delivery == "single" else "link"
    external = args.delivery == "link"
    if not args.skip_validate:
        # 构建前先过契约校验，避免把引用错误的数据直接发给读者
        sys.path.insert(0, str(ROOT / "scripts"))
        from validate import Report, validate as validate_data
        rep = Report()
        validate_data(data, rep, book=book)
        if rep.errors:
            for rule, msg in rep.errors[:12]:
                print(f"  ✗ [{rule}] {msg}", file=sys.stderr)
            if len(rep.errors) > 12:
                print(f"  ✗ …另有 {len(rep.errors) - 12} 条错误", file=sys.stderr)
            raise SystemExit(f"atlas 校验失败（{len(rep.errors)} 个错误），"
                             "修好数据或加 --skip-validate 后再构建")
        if args.strict and rep.warnings:
            for rule, msg in rep.warnings[:8]:
                print(f"  ! [{rule}] {msg}", file=sys.stderr)
            raise SystemExit(f"严格模式：atlas 有 {len(rep.warnings)} 条警告")

        # 再过地图审计：validate 只查地图字段的范围与引用，配图策略、素材、层结构这类
        # 只有审计看得出。warning 只打印，--strict 仍只看 validate 的 warning。
        map_report = audit_data(data, ROOT)
        for msg in map_report["warnings"]:
            print(f"  ! [地图] {msg}", file=sys.stderr)
        if map_report["errors"]:
            for msg in map_report["errors"][:12]:
                print(f"  ✗ [地图] {msg}", file=sys.stderr)
            if len(map_report["errors"]) > 12:
                print(f"  ✗ …另有 {len(map_report['errors']) - 12} 条地图错误", file=sys.stderr)
            raise SystemExit(f"地图审计失败（{len(map_report['errors'])} 个错误），"
                             "跑 atlas_map.py audit 看明细；修好数据或加 --skip-validate 后再构建")

    # 可选：把 <book>/anomalies.json 注入为视图数据，让页面与疑点索引同源；
    # 不开则保持原样（首页疑点卡片显示 0 条，疑点视图为空）。
    if args.with_anomalies:
        report = read_json(anomalies_file(book, must=True))
        data["anomalies"] = report.get("anomalies") or []
        data["_anomalyMeta"] = {k: v for k, v in report.items() if k != "anomalies"}
    # 地图等级与疑点无关：始终按当前数据算，页面/层筛选才能显示正确的 M 级。
    sys.path.insert(0, str(ROOT / "scripts"))
    from novel_atlas.map_levels import compute_map_levels
    data["_mapLevels"] = compute_map_levels(data)
    tpl_path = Path(args.template)
    if not tpl_path.exists():
        raise SystemExit(f"找不到模板 {tpl_path}")

    out_dir = Path(args.out) if args.out else book
    out_name = args.name
    out_dir.mkdir(parents=True, exist_ok=True)

    tpl = tpl_path.read_text(encoding="utf-8")
    asset_sources = [tpl]
    # CSS 源按文件名顺序拼接（仓库多文件 / skill 包单文件，统一走 load_css_source），
    # 占位扫描要覆盖拼接后的完整 CSS，否则分散在职责文件里的 __ASSET__ 会漏掉。
    try:
        asset_sources.append(load_css_source(tpl_path))
    except SystemExit:
        pass
    if (tpl_path.parent / "viewer.js").exists():
        try:
            asset_sources.append(load_viewer_source(tpl_path))
        except SystemExit:
            pass
    used_assets = sorted(set(ASSET_RE.findall("\n".join(asset_sources))))
    _saved_stdout = sys.stdout
    if args.json:
        sys.stdout = sys.stderr
    if asset_mode == "link" and used_assets:
        # single 形态把底图全塞进 HTML；只有显式要 assets/link 才走拷目录
        size = sum((asset_source(tpl_path, p).stat().st_size
                    for p in used_assets if asset_source(tpl_path, p).exists()), 0)
        print(f"素材    {len(used_assets)} 张随 {args.delivery} 形态外链到 assets/，"
              f"约 {size / 1024 / 1024:.2f} MB")
    # 可选功能模块：图鉴只在 atlas 有 collections 切片时注入；整页背景图只在
    # --bg-image 或 meta.bg_image 配置时注入。都不启用时页面输出与改动前逐字节一致。
    features = []
    if data.get("collections"):
        features.append("collections")
    if data.get("entity_briefs"):
        features.append("entitybriefs")
    if bg_src:
        features.append("bgimage")
    tpl = inline_assets(tpl, tpl_path, asset_mode, out_dir, features=tuple(features))
    if "collections" in features:
        # 首屏骨架脚本的视图标题表同步补上图鉴，刷新 ?view=collections 不闪总览
        tpl = tpl.replace("foreshadow: '伏笔', anomalies: '疑点' };",
                          "foreshadow: '伏笔', anomalies: '疑点', collections: '图鉴' };")
    if "bgimage" in features:
        if "__ATLAS_BG_IMAGE__" not in tpl:
            raise SystemExit("模板缺少 bgimage.feature.css（__ATLAS_BG_IMAGE__ 占位），无法启用 --bg-image")
        tpl = tpl.replace("__ATLAS_BG_IMAGE__",
                          bg_image_url(bg_src, asset_mode, out_dir))

    if DATA_TAG not in tpl:
        raise SystemExit(f"模板里找不到数据占位 {DATA_TAG}，请检查 {tpl_path}")

    payload_data = {k: v for k, v in data.items() if k not in NON_WEB_SLICES}
    manifest = load_asset_manifest(tpl_path)
    if manifest:
        payload_data["_assets"] = resolve_asset_manifest(manifest, tpl_path,
                                                         asset_mode, out_dir)
    payload = json.dumps(payload_data, ensure_ascii=False, separators=(",", ":"))
    payload = payload.replace("</", "<\\/")      # 防止正文里的 </script> 截断

    out_file = out_dir / out_name

    if external:
        # link 形态：core.js 只放核心字段，其余按域切成小 JS，点击标签才加载。
        core = _write_lazy_web(out_dir, data, payload_data)
        core_payload = json.dumps(core, ensure_ascii=False, separators=(",", ":"))
        core_payload = core_payload.replace("</", "<\\/")
        (out_dir / "atlas-web" / "core.js").write_text(
            "/* 由 scripts/build.py 生成，勿手改 */\n"
            "window.ATLAS_LAZY = true;\n"
            f"window.ATLAS_DATA = {core_payload};\n",
            encoding="utf-8", newline="\n")
        stale = out_dir / "data.js"
        if stale.exists():
            stale.unlink()
        html = tpl.replace(
            DATA_TAG,
            '<script src="./atlas-web/manifest.js"></script>\n<script src="./atlas-web/core.js"></script>')
    else:
        inline = ("<script>\n/* 由 scripts/build.py 内嵌生成，勿手改 */\n"
                  f"window.ATLAS_DATA = {payload};\n</script>")
        html = tpl.replace(DATA_TAG, inline)
        # 顺手清掉旧外链数据，避免"到底读的是哪份"的歧义
        stale = out_dir / "data.js"
        if stale.exists():
            stale.unlink()

    html = re.sub(r"<title>.*?</title>",
                  f"<title>{data['meta']['title']} · 小说设定地图集</title>",
                  html, count=1)

    # 占位没被替换干净就直接失败，免得发出去的单文件缺图
    if "__ASSET__:" in html:
        raise SystemExit("构建后有未替换的 __ASSET__: 占位，请检查模板里的图片路径")

    with open(out_file, "w", encoding="utf-8", newline="\n") as f:
        f.write(html)

    # 页面成功落盘后才写回背景配置：构建失败（缺图 / 校验失败）不会污染 meta.json
    if bg_pending:
        kind, value = bg_pending
        if kind == "clear":
            clear_meta_keys(book, [value])
        else:
            write_meta(book, {"bg_image": value})

    # 旧版本默认写 atlas.html；同一目录里留着它，用户会分不清哪份是最新的。
    # 只提示，不删——目录里可能有用户自己改过的文件。
    legacy = out_dir / "atlas.html"
    if legacy.exists() and legacy.resolve() != out_file.resolve():
        print(f"提示    同目录还有旧产物 {legacy.name}（{legacy.stat().st_size / 1024:.0f} KB，"
              "1.2.x 的默认名）；现在只出 index.html，可自行删除避免打开错文件")

    # 汇报关键指标，方便一眼判断这份视图值不值得发
    expired = sum(1 for f in data.get("foreshadows") or [] if f.get("status") == "overdue")

    if args.json:
        sys.stdout = _saved_stdout
        emit_json("build", book, 0,
                  output=str(out_file), size_bytes=out_file.stat().st_size,
                  delivery=args.delivery, template=str(tpl_path),
                  asset_mode=asset_mode, external=bool(external),
                  counts={"entities": len(data.get("entities") or []),
                          "chapters": len(data.get("chapters") or []),
                          "foreshadows": len(data.get("foreshadows") or []),
                          "overdue_foreshadows": expired},
                  inline_assets={"count": _inline_stats["count"],
                                 "raw_bytes": _inline_stats["bytes"]},
                  legacy_atlas_html=str(legacy) if legacy.exists() else None)
        return 0

    print(f"模板    {tpl_path}")
    delivery = {"single": "单文件内嵌（数据 + 素材）",
                "assets": "数据内嵌 + 素材外链 assets/",
                "link": "atlas-web 按域加载 + 素材 assets/"}[args.delivery]
    print(f"输出    {out_file}（{out_file.stat().st_size / 1024:.1f} KB，{delivery}）")
    if args.delivery == "assets":
        print("提示    素材未内联：分发时请连 assets/ 一起拷贝；要单文件用 --delivery single")
    if _inline_stats["count"]:
        files = "、".join(f"{n}({b / 1024:.0f}KB)" for n, b in _inline_stats["files"])
        print(f"图片    内联 {_inline_stats['count']} 张 / 原始 {_inline_stats['bytes'] / 1024:.1f} KB"
              f"（base64 后约 {_inline_stats['bytes'] * 1.34 / 1024:.0f} KB）：{files}")
    if bg_src:
        print(f"背景    可选整页背景图已启用：{bg_src.name}（来源 {bg_from}）")
    print(f"内容    {data['meta']['title']} · {len(data.get('entities') or [])} 实体 · "
          f"{len(data.get('chapters') or [])} 章 · {len(data.get('foreshadows') or [])} 伏笔")
    if expired:
        print(f"        其中 {expired} 条伏笔已超期")


if __name__ == "__main__":
    main()
