# 由 scripts/sync_skills.py 从 scripts/novel_atlas/export/assets.py 生成，请勿手改。
"""页面素材：解析 __ASSET__ 占位、读素材清单、把图片/CSS/JS 内联进单文件页。"""

import base64
import json
import re
import shutil
from pathlib import Path

from ..book import read_json


def _find_root() -> Path:
    """项目根：同时有 atlas-kit/manifest.json 与 scripts/。仓库与 skill 包都适用。"""
    here = Path(__file__).resolve()
    for cand in [here.parent, *here.parents]:
        if (cand / "atlas-kit" / "manifest.json").is_file() and (cand / "scripts").is_dir():
            return cand
    return Path.cwd()


ROOT = _find_root()


DATA_TAG = '<script src="./data.js"></script>'
CSS_TAG = "/*__ATLAS_CSS__*/"
JS_TAG = "/*__ATLAS_JS__*/"
# 图片占位：模板里写 __ASSET__:resource/terrain/terrain_far_01.webp。
# resource/ 前缀读 atlas-kit/resource/；其余路径相对 template/assets/。
ASSET_RE = re.compile(r"__ASSET__:([A-Za-z0-9_./-]+)")
VIEWER_MODULE_TAG = "// __VIEWER_MODULES__"
MIME = {".webp": "image/webp", ".png": "image/png", ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg", ".svg": "image/svg+xml", ".gif": "image/gif"}
_inline_stats = {"count": 0, "bytes": 0, "files": []}


def asset_source(tpl_path: Path, rel: str) -> Path:
    # 仓库与 skill 统一使用 atlas-kit 下平铺的 resource_*.webp；路径来自 manifest。
    if rel.startswith("resource_"):
        return ROOT / "atlas-kit" / rel
    return tpl_path.parent / "assets" / rel


def load_asset_manifest(tpl_path: Path) -> dict:
    """素材清单是唯一来源；skill 包与仓库目录都支持。"""
    for p in (tpl_path.parent / "atlas-kit" / "manifest.json",
              ROOT / "atlas-kit" / "manifest.json"):
        if p.exists():
            return read_json(p)
    return {}


def resolve_asset_manifest(manifest: dict, tpl_path: Path, mode: str, out_dir: Path) -> dict:
    """把清单里 web=true 的素材解析成 src；代码里不再出现路径或 id。"""
    out = json.loads(json.dumps(manifest))
    all_assets = (out.get("assets") or []) + (out.get("support_assets") or [])
    for a in all_assets:
        if not a.get("web"):
            a.pop("src", None)
            continue
        rel = a.get("file") or ""
        src = asset_source(tpl_path, rel)
        if not src.exists():
            raise SystemExit(f"清单素材不存在：{rel}（{src}）")
        if mode == "link":
            dst = out_dir / "assets" / rel
            if not dst.exists():
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, dst)
            a["src"] = "assets/" + rel
        else:
            mime = MIME.get(src.suffix.lower())
            if not mime:
                raise SystemExit(f"不认识的图片格式 {src.suffix}（{src}）")
            raw = src.read_bytes()
            _inline_stats["count"] += 1
            _inline_stats["bytes"] += len(raw)
            _inline_stats["files"].append((rel, len(raw)))
            a["src"] = f"data:{mime};base64," + base64.b64encode(raw).decode("ascii")
    return out


def inline_images(text, tpl_path, mode="inline", out_dir=None):
    """把 __ASSET__:<路径> 换成 base64 data URI。

    `resource/` 前缀读 atlas-kit/resource/，其余相对 template/assets/。
    mode="link" 时改成相对路径 assets/<rel>，并把文件拷到 out_dir/assets/。
    单文件交付仍然默认 inline；站点 demo 用 link——素材不必跟着首屏一起下载。
    """
    def repl(m):
        rel = m.group(1)
        src = asset_source(tpl_path, rel)
        if not src.exists():
            raise SystemExit(f"找不到占位图片 {rel}（应在 atlas-kit/resource/ 或 {tpl_path.parent / 'assets'} 下）")
        if mode == "link":
            if out_dir is None:
                raise SystemExit("link 模式必须提供 out_dir")
            dst = out_dir / "assets" / rel
            if not dst.exists():
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, dst)
            return f"assets/{rel}"
        mime = MIME.get(src.suffix.lower())
        if not mime:
            raise SystemExit(f"不认识的图片格式 {src.suffix}（{src}）")
        raw = src.read_bytes()
        _inline_stats["count"] += 1
        _inline_stats["bytes"] += len(raw)
        _inline_stats["files"].append((rel, len(raw)))
        return f"data:{mime};base64," + base64.b64encode(raw).decode("ascii")

    return ASSET_RE.sub(repl, text)


def load_css_source(tpl_path: Path) -> str:
    """按文件名顺序拼接 template/*.css。

    仓库源是多个职责文件（00-reset.css … 99-shell-footer.css）；skill 包里是
    sync_skills.py 生成好的单个 viewer.css。两种情况都用同一套 glob 逻辑，
    文件名前缀即优先级，拼接顺序必须与拆分前逐字节一致。
    """
    files = sorted(p for p in tpl_path.parent.glob("*.css") if p.is_file())
    if not files:
        raise SystemExit(f"找不到样式源 {tpl_path.parent}/*.css")
    # 各源文件按行切割、自带结尾换行，直接拼接即可逐字节还原拆分前的单文件
    return "".join(p.read_text(encoding="utf-8") for p in files)


def load_viewer_source(tpl_path):
    """template/viewer.js 是薄入口；模块平铺在 template/*.js，按文件名拼接。

    skill 包只放合并后的 template/viewer.js，不再有模块目录。
    """
    js_path = tpl_path.parent / "viewer.js"
    if not js_path.exists():
        raise SystemExit(f"找不到交互源 {js_path}")
    js = js_path.read_text(encoding="utf-8")
    if VIEWER_MODULE_TAG not in js:
        return js
    modules = sorted(p for p in tpl_path.parent.glob("*.js") if p.name != "viewer.js")
    if not modules:
        raise SystemExit(f"入口含模块占位，但 {tpl_path.parent} 下没有模块 .js")
    body = "\n\n".join(p.read_text(encoding="utf-8") for p in modules)
    return js.replace(VIEWER_MODULE_TAG, body, 1)


def inline_assets(tpl, tpl_path, mode="inline", out_dir=None):
    """把模板目录里的 viewer.css / viewer.js 组装并内联回 HTML 骨架。"""
    if CSS_TAG in tpl:
        css = load_css_source(tpl_path)
        tpl = tpl.replace(CSS_TAG, inline_images(css, tpl_path, mode, out_dir), 1)
    if JS_TAG in tpl:
        js = load_viewer_source(tpl_path)
        tpl = tpl.replace(JS_TAG, inline_images(js, tpl_path, mode, out_dir), 1)
    return inline_images(tpl, tpl_path, mode, out_dir)
