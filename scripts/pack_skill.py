#!/usr/bin/env python3
"""pack_skill.py — 把 skills/novel-atlas 打成平台可上传的 zip。

skill 目录本身已经是平台要求的两级结构（根目录 / 二级目录 / 文件）：
novel_atlas 包在 scripts/novel_atlas.zip 里，viewer 模块合并成 template/viewer.js，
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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / "novel-atlas.zip"))
    args = ap.parse_args()

    files = [p for p in SKILL.rglob("*") if p.is_file()
             and "__pycache__" not in p.parts and p.suffix != ".pyc"]
    deep = [p.relative_to(SKILL).as_posix() for p in files
            if len(p.relative_to(SKILL).parts) > 2]
    if deep:
        raise SystemExit(f"skill 里仍有超过两级的文件：{deep[:3]}，请先跑 sync_skills.py")

    out = Path(args.out)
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
