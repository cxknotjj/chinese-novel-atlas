"""na_schema.py — 把各脚本的 ``build_parser()`` 反射成 JSON Schema。

参数只有一处真源：脚本里的 argparse。这里不重复声明任何参数，只做
「argparse Action → JSON Schema」的翻译，所以 CLI 与将来的 MCP tool 定义
不可能漂移——谁改了参数，schema 自动跟着变。

用法（当库用，不是 CLI）：

    from novel_atlas.schema import all_tools, tools_for
    all_tools()          # → [{"name": "chunk", "description": ..., "inputSchema": {...}}, ...]
    tools_for("audit")   # → 6 个 tool，每个动作一个

几个刻意的取舍：

- **位置参数**（``realms check`` 的 ``spec``）在 MCP 里没有对应概念，转成
  required 属性。
- **SUPPRESS 隐藏的参数**（子 parser 上的 ``--json``）不进 schema：它已由主
  parser 提供，重复出现只会让模型以为要传两次。
- **子命令拆成独立 tool**：``audit_list`` / ``realms_check`` 这种粒度，每个
  tool 只带自己那几个字段，而不是把 15 个子命令的参数平铺到一个 tool 上。
- **不带子命令也是一条命令的脚本**（``seek`` 的关键词查找）：脚本级 tool 保留，
  它的必填项写在主 parser 的 ``bare_required``（argparse 上设不了 required，因为
  子命令那条路不需要）；子 parser 用 ``shared`` 声明只继承哪些顶层参数。
- **绝对路径的默认值不进 schema**：它随安装位置变，发出去等于给客户端一个
  错的固定值（``build --template`` 的默认值就是 ``<skill>/template/viewer.html``）。
"""

from __future__ import annotations

import argparse
import importlib.util
import sys
from pathlib import Path

_HERE = Path(__file__).resolve().parent
# 仓库形态在 scripts/novel_atlas/，CLI 入口在上一级；skill 扁平形态的 na_schema.py
# 直接躺在 scripts/ 下，入口就在同目录。
_CLI_DIR = _HERE.parent if _HERE.name == "novel_atlas" else _HERE
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

#: scripts/ 顶层里不是对外入口的脚本：导入垫片、仓库维护工具与评测工具。
#: 分发名单（scripts/sync_skills.py 的 NEVER_VENDOR）与下面的 TOOL_SCRIPTS 都从它算出来。
#: accuracy 要 gold set 才有意义，gold 不进包，脚本单独进包只会让人装上就报「找不到 gold set」。
NON_ENTRY_SCRIPTS = frozenset({
    "_bootstrap.py",                                                # 导入垫片，随包分发但不是入口
    "sync_skills.py", "sync_version.py", "sync_docs.py", "pack_skill.py",   # 仓库维护工具
    "release_check.py",                                             # 发布前检查
    "accuracy.py",                                                  # 评测工具
})


def entry_scripts() -> tuple[str, ...]:
    """scripts/ 顶层的对外入口（不带 .py），按文件名排序；不手写，增删入口自动跟上。"""
    return tuple(sorted(p.stem for p in _CLI_DIR.glob("*.py")
                        if p.name not in NON_ENTRY_SCRIPTS))


#: 最短路径（SKILL.md）里实际会跑的脚本；tests/test_docs_commands.py 核对两边一致
FLOW_SCRIPTS = ("chunk", "catalog", "lint_batch", "merge", "realms", "mentions",
                "places", "validate", "build")
#: 对外暴露成 tool 的脚本 = 全部分发入口
TOOL_SCRIPTS = entry_scripts()


def load_parser(script: str) -> argparse.ArgumentParser:
    """按文件路径导入 ``<script>.py`` 并调用它的 ``build_parser()``。

    不用 importlib.import_module(script)：``merge`` 这类通用模块名会和
    ``novel_atlas.merge`` 或安装目录里的同名模块撞车，测试顺序一变就拿到旧副本。
    """
    path = _CLI_DIR / f"{script}.py"
    name = f"_atlas_cli_{script}"
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise ImportError(f"找不到 {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    build = getattr(module, "build_parser", None)
    if build is None:
        raise AttributeError(f"{script}.py 没有 build_parser()，无法反射参数")
    return build()


def is_hidden(action: argparse.Action) -> bool:
    """``help=SUPPRESS`` 的参数不对外暴露（如子 parser 上重复的 ``--json``）。"""
    return action.help is argparse.SUPPRESS or action.dest == "help"


def subparsers_of(parser: argparse.ArgumentParser) -> dict:
    for action in parser._actions:  # noqa: SLF001  argparse 没有公开的枚举接口
        if isinstance(action, argparse._SubParsersAction):  # noqa: SLF001
            return dict(action.choices)
    return {}


def subcommand_helps(parser: argparse.ArgumentParser) -> dict:
    """``add_parser(name, help=...)`` 的文案落在父 parser 的 _choices_actions 上，
    不在子 parser 的 description 里。不取出来，每个 tool 的描述就只剩名字。"""
    for action in parser._actions:  # noqa: SLF001
        if isinstance(action, argparse._SubParsersAction):  # noqa: SLF001
            return {c.dest: c.help for c in action._choices_actions
                    if getattr(c, "help", None)}
    return {}


def action_schema(action: argparse.Action) -> dict:
    """把一个 Action 翻成 JSON Schema 片段。"""
    spec: dict = {}
    nargs = action.nargs
    if isinstance(action, (argparse._StoreTrueAction, argparse._StoreFalseAction)):  # noqa: SLF001
        spec["type"] = "boolean"
    elif action.choices:
        spec["type"] = "string"
        spec["enum"] = [str(c) for c in action.choices]
    elif isinstance(nargs, int) and nargs > 1:
        # 固定长度多值（nargs=2 这种）
        item = "integer" if action.type is int else "string"
        spec["type"] = "array"
        spec["items"] = {"type": item}
        spec["minItems"] = spec["maxItems"] = nargs
    elif nargs in ("*", "+"):
        spec["type"] = "array"
        spec["items"] = {"type": "integer" if action.type is int else "string"}
    elif action.type is int:
        spec["type"] = "integer"
        spec = {**spec, **({"default": action.default}
                           if isinstance(action.default, int) else {})}
    else:
        spec["type"] = "string"

    if action.help and action.help is not argparse.SUPPRESS:
        spec["description"] = action.help
    default = action.default
    if ("default" not in spec and default not in (None, argparse.SUPPRESS)
            and not isinstance(default, bool)
            # 绝对路径的默认值不进 schema：它随安装位置变（build --template 就是
            # <skill>/template/viewer.html），写进去等于给客户端一个错的固定值
            and not (isinstance(default, str) and Path(default).is_absolute())):
        spec["default"] = default
    return spec


def parser_schema(parser: argparse.ArgumentParser) -> dict:
    """一个 parser 的参数 → ``{"type": "object", "properties": ...}``。"""
    props, required = {}, []
    for action in parser._actions:  # noqa: SLF001
        if isinstance(action, argparse._SubParsersAction) or is_hidden(action):  # noqa: SLF001
            continue
        props[action.dest] = action_schema(action)
        if action.required:
            required.append(action.dest)
    schema: dict = {"type": "object", "properties": props,
                    "additionalProperties": False}
    if required:
        schema["required"] = sorted(required)
    return schema


def tools_for(script: str) -> list[dict]:
    """一个脚本 → 一到多个 tool 定义。有子命令就按子命令拆开。"""
    parser = load_parser(script)
    base = parser_schema(parser)
    subs = subparsers_of(parser)
    if not subs:
        return [{"name": script, "description": parser.description or script,
                 "inputSchema": base}]

    tools = []
    if "bare_required" in parser._defaults:  # noqa: SLF001  argparse 没有 defaults 的公开接口
        # 不带子命令也是一条真命令（seek 的关键词查找）：脚本级 tool 照常给出。
        # 这条路径的必填项在 argparse 上设不了 required（子命令那条路不需要），
        # 由 bare_required 恢复「对调用方必填」的语义，与 needs_book 同一做法。
        required = sorted(set(base.get("required") or [])
                          | set(parser._defaults["bare_required"]))
        tools.append({"name": script, "description": parser.description or script,
                      "inputSchema": {**base, "required": required}})
    helps = subcommand_helps(parser)
    for name, sub in subs.items():
        schema = parser_schema(sub)
        # 主 parser 上的 --book / --json 对每个子命令都成立，继承下去；
        # 声明了 shared 的子命令只继承列出的那几个（seek show 只要 --book）
        shared = sub._defaults.get("shared") or list(base["properties"])  # noqa: SLF001
        for key in shared:
            schema["properties"].setdefault(key, base["properties"][key])
        if base.get("required"):
            schema["required"] = sorted(
                set(schema.get("required") or []) | (set(base["required"]) & set(shared)))
        # --book 在顶层是 required=False（子 parser 的参数无法满足主 parser 的必填），
        # 由子命令的 needs_book 标记恢复「对调用方必填」的语义。
        if sub._defaults.get("needs_book") and "book" in schema["properties"]:  # noqa: SLF001
            schema["required"] = sorted(
                set(schema.get("required") or []) | {"book"})
        # tool 名里的连字符换成下划线：`audit_web-plan` 在各家客户端上都能用，
        # 但混着两种分隔符没必要
        tools.append({
            "name": f"{script}_{name.replace('-', '_')}",
            "description": helps.get(name) or sub.description or f"{script} {name}",
            "inputSchema": schema,
        })
    return tools


def all_tools(scripts=None) -> list[dict]:
    """默认把 TOOL_SCRIPTS 全部展开成 tool 定义。"""
    tools = []
    for script in (scripts or TOOL_SCRIPTS):
        tools.extend(tools_for(script))
    return tools


def total_fields(tools) -> int:
    """所有 tool 的字段总数，用来估算常驻 context 体积。"""
    return sum(len(t["inputSchema"]["properties"]) for t in tools)
