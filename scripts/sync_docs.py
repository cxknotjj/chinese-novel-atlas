#!/usr/bin/env python3
"""sync_docs.py — 把四份 references 文档里的生成块与代码对齐。

字段表、空间契约、CLI 参数表与错误码表都由代码渲染，文档里只留一个带标记的块。
以前改完 parser 要手工重跑四个渲染函数再逐个粘贴，漏一份只能靠
tests/test_contract_docs.py 事后发现；本脚本把「算 → 比对 → 原子写入」收成一条命令，
与 sync_version.py / sync_skills.py 同一模式。只在仓库维护 / 发版时使用，不随 skill 分发。

用法：
    python scripts/sync_docs.py --check
    python scripts/sync_docs.py --write
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from novel_atlas.cli_contract import render_markdown as render_cli  # noqa: E402
from novel_atlas.contracts import render_markdown as render_batch  # noqa: E402
from novel_atlas.diagnostics import render_codes_markdown  # noqa: E402
from novel_atlas.map.contracts import render_markdown as render_spatial  # noqa: E402
from novel_atlas.store import atomic_write_text  # noqa: E402

REFS = "skills/novel-atlas/references"
#: 文档 → 渲染函数。块的首末行就是标记对，由各渲染函数自己定义，这里不重复。
BLOCKS = (
    (f"{REFS}/schema.md", render_batch),
    (f"{REFS}/schema-spatial.md", render_spatial),
    (f"{REFS}/cli-contract.md", render_cli),
    (f"{REFS}/error-codes.md", render_codes_markdown),
)


def _spliced(rel: str, text: str, block: str) -> str:
    """把 text 里标记对之间的内容换成 block；标记缺失或不配对就报错。"""
    begin, end = block.split("\n")[0], block.rsplit("\n", 1)[1]
    first, last = text.find(begin), text.find(end)
    if (text.count(begin), text.count(end)) != (1, 1) or last < first:
        raise ValueError(f"{rel}：找不到唯一且配对的标记对 {begin} … {end}")
    return text[:first] + block + text[last + len(end):]


def _plan(root: Path) -> list[tuple[str, Path, str, str]]:
    """四份文档各自的 (相对路径, 文件, 旧全文, 新全文)。先全部算完，写入前不再有失败点。"""
    out = []
    for rel, render in BLOCKS:
        path = root / rel
        if not path.is_file():
            raise ValueError(f"{rel}：文件不存在")
        old = path.read_text(encoding="utf-8")
        out.append((rel, path, old, _spliced(rel, old, render())))
    return out


def stale(root: Path = ROOT) -> list[str]:
    """生成块与代码不一致的文档（相对路径）。"""
    return [rel for rel, _path, old, new in _plan(root) if new != old]


def write(root: Path = ROOT) -> list[str]:
    """把过期的块写回，只动标记之间的内容；返回实际改动的文档。"""
    written = []
    for rel, path, old, new in _plan(root):
        if new != old:
            atomic_write_text(path, new, newline="\n")
            written.append(rel)
    return written


def build_parser() -> argparse.ArgumentParser:
    """只建 parser，不解析参数；供 MCP / JSON Schema 反射使用。"""
    ap = argparse.ArgumentParser(description="把 references 文档里的生成块与代码对齐")
    group = ap.add_mutually_exclusive_group()
    group.add_argument("--check", action="store_true", help="只比对，过期则以退出码 1 结束（默认）")
    group.add_argument("--write", action="store_true", help="写入过期的生成块")
    return ap


def main(argv: list[str] | None = None, root: Path = ROOT) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.write:
            written = write(root)
            print(f"已写入 {len(written)} 份文档：" + ("、".join(written) if written else "无变化"))
            return 0
        outdated = stale(root)
    except ValueError as exc:
        print(f"错误：{exc}", file=sys.stderr)
        return 1
    if outdated:
        print("生成块过期：", file=sys.stderr)
        for rel in outdated:
            print(f"  ✗ {rel}", file=sys.stderr)
        print("修正：python scripts/sync_docs.py --write", file=sys.stderr)
        return 1
    print(f"OK {len(BLOCKS)} 份文档的生成块与代码一致")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
