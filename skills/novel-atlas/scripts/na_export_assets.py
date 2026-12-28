# 由 scripts/sync_skills.py 从 scripts/novel_atlas/export/assets.py 生成，请勿手改。
"""页面素材：解析 __ASSET__ 占位、读素材清单、把图片/CSS/JS 内联进单文件页。"""

import base64
import hashlib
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
# 合并后的 skill 包 viewer.js 用显式注入位标记功能模块应落入的位置：
# // __ATLAS_FEATURE__ 85-collections.feature.js
FEATURE_MARKER_PREFIX = "// __ATLAS_FEATURE__ "
FEATURE_MARKER_RE = re.compile(
    r"^[ \t]*// __ATLAS_FEATURE__ ([A-Za-z0-9_.-]+)[ \t]*$", re.M)
MIME = {".webp": "image/webp", ".png": "image/png", ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg", ".svg": "image/svg+xml", ".gif": "image/gif"}
_inline_stats = {"count": 0, "bytes": 0, "files": []}


def asset_source(tpl_path: Path, rel: str) -> Path:
    # 仓库与 skill 统一使用 atlas-kit 下平铺的 resource_*.webp；路径来自 manifest。
    if rel.startswith("resource_"):
        return ROOT / "atlas-kit" / rel
    # 模板级平铺资产（如 entity-tag-bio.svg）写 template/<name>，仓库与 skill 包同路径。
    if rel.startswith("template/"):
        return tpl_path.parent / rel[len("template/"):]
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

    `resource_` 前缀读 atlas-kit/，`template/` 前缀读 template/ 下平铺资产，
    其余相对 template/assets/。
    mode="link" 时改成相对路径 assets/<rel>，并把文件拷到 out_dir/assets/。
    单文件交付仍然默认 inline；站点 demo 用 link——素材不必跟着首屏一起下载。
    """
    def repl(m):
        rel = m.group(1)
        src = asset_source(tpl_path, rel)
        if not src.exists():
            raise SystemExit(f"找不到占位图片 {rel}（应在 atlas-kit/resource/、template/ 或 {tpl_path.parent / 'assets'} 下）")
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


def bg_image_url(src, mode="inline", out_dir=None) -> str:
    """可选整页背景图（--bg-image）的引用地址。

    single 形态把图内联成 data URI；assets / link 形态拷进 <out>/assets/bg-<sha>.ext
    并返回相对路径。文件与格式在写任何产物前先校验，避免构建到一半才失败。
    """
    p = Path(src)
    if not p.is_file():
        raise SystemExit(f"找不到背景图：{src}")
    mime = MIME.get(p.suffix.lower())
    if not mime:
        allow = " / ".join(sorted(MIME))
        raise SystemExit(f"不支持的背景图格式 {p.suffix}（可用：{allow}）")
    raw = p.read_bytes()
    if mode == "link":
        if out_dir is None:
            raise SystemExit("link 模式必须提供 out_dir")
        digest = hashlib.sha1(raw).hexdigest()[:12]
        rel = f"bg-{digest}{p.suffix.lower()}"
        dst = Path(out_dir) / "assets" / rel
        if not dst.exists():
            dst.parent.mkdir(parents=True, exist_ok=True)
            tmp = dst.with_name(dst.name + ".tmp")
            tmp.write_bytes(raw)
            tmp.replace(dst)
        return f"assets/{rel}"
    return f"data:{mime};base64," + base64.b64encode(raw).decode("ascii")


def load_css_source(tpl_path: Path, features=()) -> str:
    """按文件名顺序拼接 template/*.css；可选功能样式追加在末尾。

    仓库源是多个职责文件（00-reset.css … 99-shell-footer.css）；skill 包里是
    sync_skills.py 生成好的单个 viewer.css。两种情况都用同一套 glob 逻辑，
    文件名前缀即优先级，拼接顺序必须与拆分前逐字节一致。
    只有 `features` 里的功能（如 collections）存在时，才追加 <name>.feature.css。
    可选功能样式用 *.feature.css 命名，不参与基础拼接，保证无功能时输出不变。
    """
    files = sorted(p for p in tpl_path.parent.glob("*.css")
                   if p.is_file() and not p.name.endswith(".feature.css"))
    if not files:
        raise SystemExit(f"找不到样式源 {tpl_path.parent}/*.css")
    # 各源文件按行切割、自带结尾换行，直接拼接即可逐字节还原拆分前的单文件
    css = "".join(p.read_text(encoding="utf-8") for p in files)
    for name in features or ():
        p = tpl_path.parent / f"{name}.feature.css"
        if p.is_file():
            css += p.read_text(encoding="utf-8")
    return css


def _feature_module_paths(tpl_path: Path, features=()) -> list[Path]:
    out = []
    for name in features or ():
        out.extend(sorted(p for p in tpl_path.parent.glob(f"*-{name}.feature.js")
                          if p.is_file()))
    return out


def render_merged_viewer(entry: str, tpl_path: Path) -> str:
    """把仓库的多文件模块合并成 skill 包的单文件 viewer.js。

    合并时在 `*.feature.js` 按文件名排序应落入的位置保留注入位
    `// __ATLAS_FEATURE__ <文件名>`，供 build 按数据决定是否注入功能脚本。
    否则 skill 包里的 viewer.js 没有 __VIEWER_MODULES__ 占位，
    load_viewer_source 会跳过功能脚本，页面出现「有入口、无脚本」。
    """
    if VIEWER_MODULE_TAG not in entry:
        return entry
    tpl_dir = tpl_path.parent
    items = [(p.name, p.read_text(encoding="utf-8"))
             for p in sorted(tpl_dir.glob("*.js"))
             if p.is_file() and p.name != "viewer.js"
             and not p.name.endswith(".feature.js")]
    for p in sorted(tpl_dir.glob("*-*.feature.js")):
        if p.is_file():
            items.append((p.name, f"{FEATURE_MARKER_PREFIX}{p.name}"))
    items.sort(key=lambda item: item[0])
    return entry.replace(VIEWER_MODULE_TAG, "\n\n".join(text for _, text in items), 1)


def load_viewer_source(tpl_path, features=()):
    """template/viewer.js 是薄入口；模块平铺在 template/*.js，按文件名拼接。

    两种布局共用同一套功能注入契约：
    - 仓库布局：viewer.js 含 `// __VIEWER_MODULES__` 占位，基础模块与功能模块一起排序拼接。
    - skill 包布局：viewer.js 已合并基础模块，功能模块按合并时保留的
      `// __ATLAS_FEATURE__ <文件名>` 注入位替换；未请求的功能注入位整行删除。
    """
    js_path = tpl_path.parent / "viewer.js"
    if not js_path.exists():
        raise SystemExit(f"找不到交互源 {js_path}")
    js = js_path.read_text(encoding="utf-8")
    feature_paths = _feature_module_paths(tpl_path, features)
    if VIEWER_MODULE_TAG in js:
        modules = [(p.name, p.read_text(encoding="utf-8"))
                   for p in tpl_path.parent.glob("*.js")
                   if p.name != "viewer.js" and not p.name.endswith(".feature.js")]
        modules.extend((p.name, p.read_text(encoding="utf-8")) for p in feature_paths)
        if not modules:
            raise SystemExit(f"入口含模块占位，但 {tpl_path.parent} 下没有模块 .js")
        modules.sort(key=lambda item: item[0])
        body = "\n\n".join(text for _, text in modules)
        return js.replace(VIEWER_MODULE_TAG, body, 1)
    markers = FEATURE_MARKER_RE.findall(js)
    if not markers:
        return js
    requested = {p.name: p for p in feature_paths}
    missing = sorted(name for name in requested if name not in markers)
    if missing:
        raise SystemExit(
            f"模板缺少功能模块注入位：{'、'.join(missing)}"
            f"（{js_path} 需重新生成，请跑 scripts/sync_skills.py）")
    for name, p in requested.items():
        js = js.replace(f"{FEATURE_MARKER_PREFIX}{name}",
                        p.read_text(encoding="utf-8").rstrip("\n"))
    for name in markers:
        if name in requested:
            continue
        js = re.sub(
            r"^[ \t]*" + re.escape(FEATURE_MARKER_PREFIX + name) + r"[ \t]*\n(?:[ \t]*\n)?",
            "", js, flags=re.M)
    return js


def _feature_parts(tpl_path: Path, name: str) -> dict:
    """读 <name>.feature.html，按 <!--PART:xxx--> 切成若干片段。"""
    p = tpl_path.parent / f"{name}.feature.html"
    if not p.is_file():
        return {}
    parts, cur = {}, None
    for line in p.read_text(encoding="utf-8").splitlines(keepends=True):
        m = re.match(r"\s*<!--PART:([A-Za-z0-9_-]+)-->\s*$", line)
        if m:
            cur = m.group(1).lower()
            parts[cur] = []
        elif cur is not None:
            parts[cur].append(line)
    return {k: "".join(v).rstrip("\n") for k, v in parts.items()}


def apply_feature_html(tpl: str, tpl_path: Path, features=()) -> str:
    """把模板里的功能占位行替换成 <name>.feature.html 的对应片段。

    功能未启用时整行（含换行）删除——占位行是新增的，删掉后模板输出与改动前
    逐字节一致，无声明书的页面哈希不变。
    """
    tags = {"collections": ("SPRITE", "TAB", "VIEW")}
    parts = {name: _feature_parts(tpl_path, name) for name in features or ()}
    for name, kinds in tags.items():
        for kind in kinds:
            tag = f"<!--__ATLAS_FEATURE_{name.upper()}_{kind}__-->"
            line_re = r"^[ \t]*" + re.escape(tag) + r"[ \t]*\n"
            content = parts.get(name, {}).get(kind.lower())
            if content is not None:
                tpl = re.sub(r"^[ \t]*" + re.escape(tag) + r"[ \t]*$",
                             lambda _m, c=content: c, tpl, flags=re.M)
            else:
                tpl = re.sub(line_re, "", tpl, flags=re.M)
    return tpl


def inline_assets(tpl, tpl_path, mode="inline", out_dir=None, features=()):
    """把模板目录里的 viewer.css / viewer.js 组装并内联回 HTML 骨架。"""
    tpl = apply_feature_html(tpl, tpl_path, features)
    if CSS_TAG in tpl:
        css = load_css_source(tpl_path, features)
        tpl = tpl.replace(CSS_TAG, inline_images(css, tpl_path, mode, out_dir), 1)
    if JS_TAG in tpl:
        js = load_viewer_source(tpl_path, features)
        tpl = tpl.replace(JS_TAG, inline_images(js, tpl_path, mode, out_dir), 1)
    return inline_images(tpl, tpl_path, mode, out_dir)
