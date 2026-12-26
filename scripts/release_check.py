#!/usr/bin/env python3
"""release_check.py — 发布前检查：版本标记、skill 副本与打包产物。

仓库内已经分别有 `sync_version.py --check` 与 `sync_skills.py --check`；这里把
发布前的检查收成一个入口，并在临时目录实际打包一次，核对 zip 内的版本号、
两级目录结构和关键文件。只在仓库维护 / 发版时使用，不随 skill 分发。
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

from pack_skill import SIZE_LIMIT

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"

REQUIRED_ENTRIES = (
    "novel-atlas/SKILL.md",
    "novel-atlas/scripts/chunk.py",
    "novel-atlas/scripts/na_pkg_root.py",
    "novel-atlas/references/cli-contract.md",
    "novel-atlas/references/error-codes.md",
)


def build_parser() -> argparse.ArgumentParser:
    """只建 parser，不解析参数；供 MCP / JSON Schema 反射使用。"""
    return argparse.ArgumentParser(description="发布前检查：版本、skill 副本与打包产物")


def _run(root: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, *args], cwd=str(root), capture_output=True,
        text=True, encoding="utf-8",
    )


def _in_ci() -> bool:
    return os.environ.get("CI", "").lower() == "true" or os.environ.get("GITHUB_ACTIONS") == "true"


def inspect_zip(zip_path: Path, version: str, check_size: bool = True) -> list[str]:
    """检查打包产物：版本、层级、关键文件与禁止内容。"""
    errors: list[str] = []
    with zipfile.ZipFile(zip_path) as zf:
        names = zf.namelist()
        if any(n.endswith(".zip") or "__pycache__" in n or n.endswith(".pyc")
               for n in names):
            errors.append("压缩包含 .zip / __pycache__ / .pyc")
        if any(len(Path(n).parts) > 3 for n in names):
            errors.append("压缩包存在超过两级目录的文件")
        unpacked = sum(info.file_size for info in zf.infolist())
        if check_size and unpacked > SIZE_LIMIT:
            errors.append(
                f"压缩包解压后 {unpacked} 字节，超过 {SIZE_LIMIT} 字节上限"
                f"（超出 {unpacked - SIZE_LIMIT} 字节）")
        missing = [n for n in REQUIRED_ENTRIES if n not in names]
        if missing:
            errors.append(f"压缩包缺少关键文件：{missing}")
        if "novel-atlas/SKILL.md" in names:
            skill_md = zf.read("novel-atlas/SKILL.md").decode("utf-8")
            if f"version: {version}" not in skill_md:
                errors.append(f"压缩包 SKILL.md 的 version 与 VERSION {version} 不一致")
    return errors


def check(root: Path = ROOT, check_size: bool | None = None) -> tuple[str, list[str]]:
    """执行发布前检查，返回 (版本号, 问题列表)；4 MiB 体积检查只在本地跑（CI 跳过）。"""
    if check_size is None:
        check_size = not _in_ci()
    errors: list[str] = []
    version = (root / "VERSION").read_text(encoding="utf-8").strip()

    for script in ("sync_version.py", "sync_skills.py", "sync_docs.py"):
        proc = _run(root, str(root / "scripts" / script), "--check")
        if proc.returncode != 0:
            errors.append(f"{script} --check 未通过：{(proc.stdout + proc.stderr).strip()}")

    with tempfile.TemporaryDirectory() as td:
        out = Path(td) / f"novel-atlas-{version}.zip"
        proc = _run(root, str(root / "scripts" / "pack_skill.py"), "--out", str(out))
        if proc.returncode != 0:
            errors.append(f"pack_skill.py 失败：{(proc.stdout + proc.stderr).strip()}")
        elif not out.is_file():
            errors.append("pack_skill.py 未产出 zip")
        else:
            errors.extend(inspect_zip(out, version, check_size=check_size))
    return version, errors


def main(argv: list[str] | None = None) -> int:
    ap = build_parser()
    ap.parse_args(argv)
    version, errors = check()
    if errors:
        print("发布前检查未通过：")
        for error in errors:
            print(f"  ✗ {error}")
        return 1
    print(f"OK 发布前检查通过（{version}）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
