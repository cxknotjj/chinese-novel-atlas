"""CLI 参数契约：从各入口的 `build_parser()` 反射出参数表。

唯一真源是各脚本的 `build_parser()`（与 `novel_atlas/schema.py` 相同）；这里只负责
把可见参数渲染成 `references/cli-contract.md` 的生成块，`tests/test_contract_docs.py`
比对文档是否最新。不维护第二份参数清单。
"""

from __future__ import annotations

import argparse
from pathlib import Path

from .schema import TOOL_SCRIPTS, is_hidden, load_parser, subcommand_helps, subparsers_of

CLI_MARK_BEGIN = "<!-- BEGIN cli-contract -->"
CLI_MARK_END = "<!-- END cli-contract -->"


def _cell(text) -> str:
    return str(text).replace("|", "\\|").replace("\n", " ").strip()


def _param_label(action: argparse.Action) -> str:
    if action.option_strings:
        return " / ".join(f"`{flag}`" for flag in action.option_strings)
    return f"`{action.dest}`（位置参数）"


def _type_text(action: argparse.Action) -> str:
    if isinstance(action, (argparse._StoreTrueAction, argparse._StoreFalseAction)):
        return "开关"
    if action.choices:
        return " / ".join(f"`{choice}`" for choice in action.choices)
    if action.nargs in ("*", "+"):
        return "列表"
    if isinstance(action.nargs, int) and action.nargs > 1:
        return f"{action.nargs} 个值"
    if action.type is int:
        return "整数"
    if action.type is float:
        return "数字"
    return "字符串"


def _default_text(action: argparse.Action) -> str:
    default = action.default
    if default is argparse.SUPPRESS or default is None:
        return "—"
    if isinstance(default, bool):
        return "`true`" if default else "`false`"
    if default == "":
        return '`""`'
    if isinstance(default, str) and Path(default).is_absolute():
        return "（安装路径）"
    return f"`{_cell(default)}`"


def _action_rows(actions, required=()) -> list[str]:
    """`required`：在 argparse 上设不了 required、但对调用方必填的参数（见 schema.tools_for）。"""
    rows = []
    required = required or ()
    for action in actions:
        if isinstance(action, argparse._SubParsersAction) or is_hidden(action):
            continue
        if action.dest in ("book", "json"):
            continue  # 通用参数在文首统一说明，不逐脚本重复
        help_text = action.help if action.help and action.help is not argparse.SUPPRESS else "—"
        rows.append(
            f"| {_param_label(action)} | {_type_text(action)} | {_default_text(action)} | "
            f"{'是' if action.required or action.dest in required else '—'} | {_cell(help_text)} |"
        )
    return rows


def _append_table(lines, rows):
    if not rows:
        lines += ["无专属参数。", ""]
        return
    lines += ["| 参数 | 类型 / 取值 | 默认 | 必填 | 说明 |", "|---|---|---|---|---|"]
    lines += rows
    lines.append("")


def has_json(parser) -> bool:
    """主 parser 或任一子命令注册了 `--json`。"""
    parsers = [parser, *subparsers_of(parser).values()]
    return any("--json" in a.option_strings for p in parsers for a in p._actions)


def render_markdown() -> str:
    parsers = {script: load_parser(script) for script in TOOL_SCRIPTS}
    with_json = [f"`{s}.py`" for s, p in parsers.items() if has_json(p)]
    without = [f"`{s}.py`" for s, p in parsers.items() if not has_json(p)]
    lines = [CLI_MARK_BEGIN, "### CLI 参数表（由各脚本 `build_parser()` 生成）", "",
             "由 `cli_contract.render_markdown()` 从 `build_parser()` 生成；改参数后重跑，"
             "`test_contract_docs.py` 比对。", "",
             "通用参数：`--book <DIR>`（`compare.py` 用 `--book-a` / `--book-b`；"
             "`atlas_map.py info` 不需要），下表不重复。",
             f"认 `--json` 的入口：{' / '.join(with_json)}。"
             f"不认的：{' / '.join(without)}。外壳与例外见文末「`--json` 逐脚本字段」。", ""]
    for script, parser in parsers.items():
        lines += [f"#### `{script}.py`", ""]
        _append_table(lines, _action_rows(parser._actions, parser._defaults.get("bare_required")))
        subs = subparsers_of(parser)
        if not subs:
            continue
        # 子命令继承的顶层参数：默认全部；声明了 shared 的子命令只算列出的那几个
        base_keys = [a.dest for a in parser._actions if not is_hidden(a)]
        inherited = set(base_keys)
        for sub in subs.values():
            inherited &= set(sub._defaults.get("shared") or base_keys)
        common = " / ".join(f"`--{key}`" for key in ("book", "json") if key in inherited)
        lines += [f"子命令同样接受顶层 {common}。", ""]
        for name, sub in subs.items():
            lines += [f"##### `{script}.py {name}`", ""]
            _append_table(lines, _action_rows(sub._actions))
    lines.append(CLI_MARK_END)
    return "\n".join(lines)
