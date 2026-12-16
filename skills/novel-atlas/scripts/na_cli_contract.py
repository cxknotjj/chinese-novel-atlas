# 由 scripts/sync_skills.py 从 scripts/novel_atlas/cli_contract.py 生成，请勿手改。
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


def _action_rows(actions) -> list[str]:
    rows = []
    for action in actions:
        if isinstance(action, argparse._SubParsersAction) or is_hidden(action):
            continue
        help_text = action.help if action.help and action.help is not argparse.SUPPRESS else "—"
        rows.append(
            f"| {_param_label(action)} | {_type_text(action)} | {_default_text(action)} | "
            f"{'是' if action.required else '—'} | {_cell(help_text)} |"
        )
    return rows


def _append_table(lines, rows):
    if not rows:
        lines += ["无专属参数。", ""]
        return
    lines += ["| 参数 | 类型 / 取值 | 默认 | 必填 | 说明 |", "|---|---|---|---|---|"]
    lines += rows
    lines.append("")


def render_markdown() -> str:
    lines = [CLI_MARK_BEGIN, "### CLI 参数表（由各脚本 `build_parser()` 生成）", "",
             "下表由 `novel_atlas/cli_contract.py` 反射各入口的 `build_parser()` 生成；"
             "改参数后重跑渲染更新本块，`tests/test_contract_docs.py` 会比对。", ""]
    for script in TOOL_SCRIPTS:
        parser = load_parser(script)
        lines += [f"#### `{script}.py`", ""]
        if parser.description:
            lines += [_cell(parser.description), ""]
        _append_table(lines, _action_rows(parser._actions))
        subs = subparsers_of(parser)
        if not subs:
            continue
        lines += ["子命令同样接受顶层参数（如 `--book` / `--json`，写在子命令前后均可）。", ""]
        helps = subcommand_helps(parser)
        for name, sub in subs.items():
            lines += [f"##### `{script}.py {name}`", ""]
            desc = helps.get(name) or sub.description
            if desc:
                lines += [_cell(desc), ""]
            _append_table(lines, _action_rows(sub._actions))
    lines.append(CLI_MARK_END)
    return "\n".join(lines)
