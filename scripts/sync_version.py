#!/usr/bin/env python3
"""sync_version.py — 把根目录 VERSION 同步到各发布标记，并提供只读校验。

版本号只维护一处：根目录 `VERSION`。README badge、skill frontmatter 与
Claude 插件元数据都由本脚本写入；`CHANGELOG.md` 的发布标题仍由人写，
脚本只校验最新一节与 VERSION 一致，不改写历史。

用法：
    python scripts/sync_version.py --check
    python scripts/sync_version.py --write
"""

from __future__ import annotations

import argparse
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

VERSION_FILE = "VERSION"
SKILL_FILE = "skills/novel-atlas/SKILL.md"
README_FILES = ("README.md", "README_EN.md")
PLUGIN_FILE = ".claude-plugin/plugin.json"
MARKET_FILE = ".claude-plugin/marketplace.json"
CHANGELOG_FILE = "CHANGELOG.md"

VERSION_RE = re.compile(r"^\d+\.\d+\.\d+$")
BADGE_RE = re.compile(r"(version-)(\d+\.\d+\.\d+)(-A6314A)")
SKILL_RE = re.compile(r"(?m)^(version:\s*)(\d+\.\d+\.\d+)(\s*)$")
JSON_RE = re.compile(r'("version"\s*:\s*")(\d+\.\d+\.\d+)(")')
CHANGELOG_RE = re.compile(r"(?m)^##\s+(\d+\.\d+\.\d+)\b")


def _read(path: Path) -> str:
    # newline="" 保留原文件行尾，避免一次版本写入产生整文件换行 diff。
    with path.open("r", encoding="utf-8", newline="") as f:
        return f.read()


def _write(path: Path, text: str) -> None:
    with path.open("w", encoding="utf-8", newline="") as f:
        f.write(text)


def read_version(root: Path = ROOT) -> str:
    """读取并校验 VERSION；缺失或格式不对直接报错。"""
    path = root / VERSION_FILE
    if not path.is_file():
        raise ValueError(f"缺少版本源：{path}")
    version = path.read_text(encoding="utf-8").strip()
    if not VERSION_RE.fullmatch(version):
        raise ValueError(f"{path} 应为 x.y.z，实际是 {version!r}")
    return version


def _targets(root: Path) -> list[tuple[str, Path, str, int]]:
    """返回 (展示名, 文件, 写法, 该文件应有的版本字段数)。"""
    return [
        (SKILL_FILE, root / SKILL_FILE, "skill", 1),
        (README_FILES[0], root / README_FILES[0], "badge", 1),
        (README_FILES[1], root / README_FILES[1], "badge", 1),
        (PLUGIN_FILE, root / PLUGIN_FILE, "json", 1),
        (MARKET_FILE, root / MARKET_FILE, "json", 2),
        (CHANGELOG_FILE, root / CHANGELOG_FILE, "changelog", 1),
    ]


def _pattern(kind: str) -> re.Pattern:
    return {
        "skill": SKILL_RE,
        "badge": BADGE_RE,
        "json": JSON_RE,
    }[kind]


def _versions(kind: str, text: str) -> list[str]:
    if kind == "changelog":
        m = CHANGELOG_RE.search(text)
        return [m.group(1)] if m else []
    return [m.group(2) for m in _pattern(kind).finditer(text)]


def _rewrite(kind: str, text: str, version: str) -> tuple[str, int]:
    pattern = _pattern(kind)

    def repl(m: re.Match) -> str:
        return m.group(1) + version + m.group(3)

    return pattern.subn(repl, text)


def check(root: Path = ROOT) -> bool:
    """只读校验；返回是否全部一致。"""
    version = read_version(root)
    errors = []
    for label, path, kind, expected in _targets(root):
        if not path.is_file():
            errors.append(f"{label}：文件不存在")
            continue
        actual = _versions(kind, _read(path))
        if len(actual) != expected:
            errors.append(f"{label}：应找到 {expected} 个版本字段，实际 {len(actual)} 个")
            continue
        if any(item != version for item in actual):
            errors.append(
                f"{label}：应为 {version}，实际 {', '.join(sorted(set(actual)))}")
    if errors:
        print("版本标记不一致：")
        for error in errors:
            print(f"  ✗ {error}")
        return False
    print(f"OK 版本标记与 VERSION 一致（{version}）")
    return True


def write(root: Path = ROOT) -> list[str]:
    """写入除 CHANGELOG 外的版本标记；返回实际改动的文件。"""
    version = read_version(root)
    changed = []
    for label, path, kind, expected in _targets(root):
        if kind == "changelog":
            continue
        if not path.is_file():
            raise ValueError(f"{label}：文件不存在")
        text = _read(path)
        updated, count = _rewrite(kind, text, version)
        if count != expected:
            raise ValueError(
                f"{label}：应找到 {expected} 个版本字段，实际 {count} 个，未写入")
        if updated != text:
            _write(path, updated)
            changed.append(label)
    print(f"已写入 {len(changed)} 个文件（{version}）："
          + ("、".join(changed) if changed else "无变化"))
    print("CHANGELOG.md 未改写；请确认最新发布标题后运行 --check")
    return changed


def build_parser() -> argparse.ArgumentParser:
    """只建 parser，不解析参数；与其余入口同一约定（tests/test_parser_reflection.py）。"""
    parser = argparse.ArgumentParser(description="同步 VERSION 到发布标记")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--check", action="store_true", help="只校验（默认）")
    group.add_argument("--write", action="store_true", help="写入版本标记")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.write:
            write()
            return 0
        return 0 if check() else 1
    except ValueError as exc:
        print(f"错误：{exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
