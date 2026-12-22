#!/usr/bin/env python3
"""pack_skill.py — 把 skills/novel-atlas 打成平台可上传的 zip。

skill 目录本身已经是平台要求的两级结构（根目录 / 二级目录 / 文件）：
novel_atlas 包平铺成 scripts/na_*.py，viewer 模块合并成 template/viewer.js，
素材平铺成 atlas-kit/resource_*.webp。这里只负责校验层级并压缩。

用法：
    python scripts/pack_skill.py --out novel-atlas.zip
"""

import argparse
import os
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILL = ROOT / "skills" / "novel-atlas"
FIXED_TIME = (1980, 1, 1, 0, 0, 0)
SIZE_LIMIT = 3 * 1024 * 1024
TEXT_SUFFIXES = {
    ".py", ".md", ".js", ".css", ".html", ".json", ".jsonl",
    ".txt", ".yml", ".yaml", ".toml", ".svg", ".webmanifest",
}


def _in_ci() -> bool:
    return os.environ.get("CI", "").lower() == "true" or os.environ.get("GITHUB_ACTIONS") == "true"


def entry_bytes(p: Path) -> bytes:
    """文本按 LF 归一化后打包；平台按解压后的实际字节数校验 3 MiB 上限。"""
    data = p.read_bytes()
    if p.suffix.lower() in TEXT_SUFFIXES:
        data = data.replace(b"\r\n", b"\n")
    return data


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
    entries = [(p, entry_bytes(p)) for p in sorted(files)]
    total = sum(len(data) for _, data in entries)
    # 3 MiB 体积检查只在本地/发布时拦，CI 不检查
    if total > SIZE_LIMIT and not _in_ci():
        largest = sorted(entries, key=lambda item: -len(item[1]))[:5]
        detail = "、".join(
            f"{p.relative_to(SKILL).as_posix()}({len(d) / 1024:.0f} KB)"
            for p, d in largest)
        raise SystemExit(
            f"skill 解压后总大小 {total} 字节（{total / 1024 / 1024:.2f} MiB）"
            f"超过上限 {SIZE_LIMIT} 字节，超出 {total - SIZE_LIMIT} 字节；"
            f"先压缩素材或删掉不再引用的文件。最大文件：{detail}")

    out = Path(args.out)
    if out.suffix.lower() != ".zip":
        out = out.with_name(out.name + ".zip")
    out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
        for p, data in entries:
            info = zipfile.ZipInfo(f"novel-atlas/{p.relative_to(SKILL).as_posix()}", FIXED_TIME)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            zf.writestr(info, data)

    print(f"输出 {out}（压缩后 {out.stat().st_size / 1024 / 1024:.2f} MB，"
          f"解压后 {total / 1024 / 1024:.2f} MiB，{len(files)} 个文件）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
