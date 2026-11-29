#!/usr/bin/env python3
"""pack_skill.py — 把 skills/novel-atlas 打成平台可上传的两级 zip。

平台限制：压缩包内只允许「根目录 / 二级目录 / 文件」，不能再嵌套。
skill 源码为了可维护性分了更深的目录，打包时做四件事：

1. scripts/novel_atlas/（包）→ scripts/novel_atlas.zip，入口脚本用 _bootstrap 加载；
2. template/viewer/*.js（13 个模块）→ 合并进 template/viewer.js；
3. atlas-kit/resource/a/b.webp → atlas-kit/resource_a_b.webp；
4. scripts/prompts/batch_template.md → scripts/batch_template.md，并改写文档里的路径。

仓库里的目录结构保持不变；仓库构建仍读嵌套路径（build.py 对平铺素材有回退）。

用法：
    python scripts/pack_skill.py --out novel-atlas.zip
"""

import argparse
import io
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILL = ROOT / "skills" / "novel-atlas"
MODULE_TAG = "// __VIEWER_MODULES__"
FIXED_TIME = (1980, 1, 1, 0, 0, 0)


def package_zip() -> bytes:
    """把 novel_atlas 包压成单文件，供 zipimport 使用。"""
    pkg = SKILL / "scripts" / "novel_atlas"
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for f in sorted(pkg.rglob("*")):
            if not f.is_file() or "__pycache__" in f.parts or f.suffix == ".pyc":
                continue
            info = zipfile.ZipInfo(f"novel_atlas/{f.relative_to(pkg).as_posix()}", FIXED_TIME)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            zf.writestr(info, f.read_bytes())
    return buf.getvalue()


def merged_viewer() -> str:
    """把 template/viewer/*.js 合并成单文件入口。"""
    entry = (SKILL / "template" / "viewer.js").read_text(encoding="utf-8")
    if MODULE_TAG not in entry:
        return entry
    modules = sorted((SKILL / "template" / "viewer").glob("*.js"))
    body = "\n\n".join(p.read_text(encoding="utf-8") for p in modules)
    return entry.replace(MODULE_TAG, body, 1)


def collect():
    """返回 {zip 内路径: 文本或字节}，路径都相对 novel-atlas/。"""
    out = {}
    for name in ("SKILL.md", "_VENDORED.md"):
        out[name] = (SKILL / name).read_text(encoding="utf-8")
    for f in sorted((SKILL / "references").glob("*.md")):
        out[f"references/{f.name}"] = f.read_text(encoding="utf-8")
    for f in sorted((SKILL / "scripts").glob("*.py")):
        out[f"scripts/{f.name}"] = (SKILL / "scripts" / f.name).read_bytes()
    out["scripts/batch_template.md"] = (
        SKILL / "scripts" / "prompts" / "batch_template.md").read_text(encoding="utf-8")
    out["scripts/novel_atlas.zip"] = package_zip()
    for name in ("viewer.html", "viewer.css"):
        out[f"template/{name}"] = (SKILL / "template" / name).read_bytes()
    out["template/viewer.js"] = merged_viewer()
    for f in sorted((SKILL / "atlas-kit" / "resource").rglob("*.webp")):
        rel = f.relative_to(SKILL / "atlas-kit" / "resource").as_posix()
        out[f"atlas-kit/resource_{rel.replace('/', '_')}"] = f.read_bytes()
    # 文档里的提示词模板路径随平铺一起改
    for name, body in list(out.items()):
        if isinstance(body, str):
            out[name] = body.replace("scripts/prompts/batch_template.md",
                                     "scripts/batch_template.md")
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / "novel-atlas.zip"))
    args = ap.parse_args()

    files = collect()
    deep = [n for n in files if len(Path(n).parts) > 2]
    if deep:
        raise SystemExit(f"仍有超过两级的文件：{deep[:3]}")

    out = Path(args.out)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, body in sorted(files.items()):
            data = body.encode("utf-8") if isinstance(body, str) else body
            info = zipfile.ZipInfo(f"novel-atlas/{name}", FIXED_TIME)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            zf.writestr(info, data)

    print(f"输出 {out}（{out.stat().st_size / 1024 / 1024:.2f} MB，{len(files)} 个文件）")
    print(f"结构 novel-atlas/{{根文件, references/, scripts/, template/, atlas-kit/}}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
