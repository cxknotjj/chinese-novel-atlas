#!/usr/bin/env python3
"""pack_skill.py — 把 skills/novel-atlas 打成平台可上传的 zip。

skill 目录本身已经是平台要求的两级结构（根目录 / 二级目录 / 文件）：
novel_atlas 包平铺成 scripts/na_*.py，viewer 模块合并成 template/viewer.js，
素材平铺成 atlas-kit/resource_*.webp。这里只负责校验层级并压缩。

用法：
    python scripts/pack_skill.py --out novel-atlas.zip
"""

import argparse
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILL = ROOT / "skills" / "novel-atlas"
FIXED_TIME = (1980, 1, 1, 0, 0, 0)


def build_parser() -> argparse.ArgumentParser:
    """只建 parser，不解析参数；供 MCP / JSON Schema 反射使用。"""
    ap = argparse.ArgumentParser(description="把 skills/novel-atlas 打成平台可上传的 zip")
    ap.add_argument("--out", default=str(ROOT / "novel-atlas.zip"),
                    help="zip 文件路径（不带 .zip 会自动补上）")
    return ap


def main():
    ap = build_parser()
    args = ap.parse_args()

    files = [p for p in SKILL.rglob("*") if p.is_file()
             and "__pycache__" not in p.parts and p.suffix != ".pyc"]
    deep = [p.relative_to(SKILL).as_posix() for p in files
            if len(p.relative_to(SKILL).parts) > 2]
    if deep:
        raise SystemExit(f"skill 里仍有超过两级的文件：{deep[:3]}，请先跑 sync_skills.py")

    # --out 要的是文件，不是目录：传 dist 这种目录名时补 .zip，
    # 否则会静默写出一个无扩展名的同名文件，后续再建同名目录直接冲突。
    out = Path(args.out)
    if out.suffix.lower() != ".zip":
        out = out.with_name(out.name + ".zip")
    out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
        for p in sorted(files):
            info = zipfile.ZipInfo(f"novel-atlas/{p.relative_to(SKILL).as_posix()}", FIXED_TIME)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            zf.writestr(info, p.read_bytes())

    print(f"输出 {out}（{out.stat().st_size / 1024 / 1024:.2f} MB，{len(files)} 个文件）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
