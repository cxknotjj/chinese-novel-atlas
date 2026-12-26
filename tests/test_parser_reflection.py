"""build_parser 与 JSON Schema 反射的契约。

为什么要有这条测试：

参数现在有**一处真源**——每个脚本的 ``build_parser()``。CLI 用它，JSON Schema
反射也用它。这带来两种退化方式，肉眼看代码很难发现：

1. 有人图省事，在 ``main()`` 里另建一个 parser（或另加一个 ``add_argument``），
   于是 ``--help`` 和 schema 描述的不是同一套参数。测试用「子进程 ``--help``
   必须等于 ``build_parser().format_help()``」钉死。
2. 反射时漏掉某类 Action（比如位置参数、``nargs=2``、``choices``），schema
   静默少一个字段，上游传这个参数会被 ``additionalProperties: false`` 拒掉。
   测试独立遍历 ``_actions`` 交叉核对，不依赖 ``na_schema`` 自己的判断。
"""

import argparse
import json
import re
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))
import _bootstrap  # noqa: E402,F401  (支持扁平模块分发形态)
from novel_atlas import schema as na_schema  # noqa: E402

#: scripts/ 下所有带 argparse 的入口（含仓库维护脚本），由目录生成：新增入口自动进契约
CLI_SCRIPTS = tuple(sorted(p.stem for p in SCRIPTS.glob("*.py")
                           if not p.name.startswith("_")))


def visible(actions):
    """独立于 na_schema 的可见性判断，用来交叉核对。"""
    return [a for a in actions
            if a.dest != "help" and a.help is not argparse.SUPPRESS
            and not isinstance(a, argparse._SubParsersAction)]


def parsers_of(parser):
    """(名字, parser) 列表：本身 + 每个子命令。"""
    out = [(None, parser)]
    for name, sub in na_schema.subparsers_of(parser).items():
        out.append((name, sub))
    return out


class ParserReflection(unittest.TestCase):
    def test_every_cli_has_build_parser(self):
        """每个入口都要有 build_parser()，且不解析参数就能建出来。

        atlas_map / snapshot 的子命令是 required=True：如果 build_parser 里顺手 parse 了，
        这里会直接 SystemExit。
        """
        for name in CLI_SCRIPTS:
            with self.subTest(script=name):
                module = __import__(name)
                self.assertTrue(callable(getattr(module, "build_parser", None)),
                                f"{name}.py 没有 build_parser()")
                parser = module.build_parser()
                self.assertIsInstance(parser, argparse.ArgumentParser)

    def test_build_parser_is_repeatable(self):
        """调两次得到同一份 help：没有在构建期累积状态或读环境。"""
        for name in CLI_SCRIPTS:
            with self.subTest(script=name):
                first = na_schema.load_parser(name).format_help()
                second = na_schema.load_parser(name).format_help()
                self.assertEqual(first, second)

    def test_cli_help_comes_from_build_parser(self):
        """CLI 的 --help 必须就是 build_parser() 的产物，不是另一套参数。"""
        for name in CLI_SCRIPTS:
            with self.subTest(script=name):
                parser = na_schema.load_parser(name)
                parser.prog = f"{name}.py"          # 子进程里 prog 就是文件名
                proc = subprocess.run([sys.executable, str(SCRIPTS / f"{name}.py"), "--help"],
                                      capture_output=True, text=True, encoding="utf-8")
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertEqual(proc.stdout, parser.format_help())

    def test_schema_covers_every_action(self):
        """schema 的字段集合必须等于可见 Action 的集合——少一个就是漏反射。"""
        for name in na_schema.TOOL_SCRIPTS:
            parser = na_schema.load_parser(name)
            for sub_name, sub in parsers_of(parser):
                with self.subTest(script=name, sub=sub_name):
                    schema = na_schema.parser_schema(sub)
                    expected = {a.dest for a in visible(sub._actions)}
                    self.assertEqual(set(schema["properties"]), expected)

    def test_schema_types_match_argparse(self):
        for name in na_schema.TOOL_SCRIPTS:
            parser = na_schema.load_parser(name)
            for sub_name, sub in parsers_of(parser):
                props = na_schema.parser_schema(sub)["properties"]
                for action in visible(sub._actions):
                    spec = props[action.dest]
                    with self.subTest(script=name, sub=sub_name, arg=action.dest):
                        if isinstance(action, argparse._StoreTrueAction):
                            self.assertEqual(spec["type"], "boolean")
                        elif action.choices:
                            self.assertEqual(spec["type"], "string")
                            self.assertEqual(spec["enum"], [str(c) for c in action.choices])
                        elif isinstance(action.nargs, int) and action.nargs > 1:
                            self.assertEqual(spec["type"], "array")
                            self.assertEqual(spec["minItems"], action.nargs)
                        elif action.type is int:
                            self.assertEqual(spec["type"], "integer")
                        else:
                            self.assertEqual(spec["type"], "string")

    def test_required_is_exactly_argparse_required(self):
        for name in na_schema.TOOL_SCRIPTS:
            parser = na_schema.load_parser(name)
            for sub_name, sub in parsers_of(parser):
                with self.subTest(script=name, sub=sub_name):
                    schema = na_schema.parser_schema(sub)
                    expected = {a.dest for a in visible(sub._actions) if a.required}
                    self.assertEqual(set(schema.get("required") or []), expected)

    def test_subcommands_split_into_separate_tools(self):
        """有子命令的脚本按动作拆开，而不是把参数平铺进一个 tool。"""
        expected = {"audit": 6, "realms": 5, "mentions": 4,
                    "places": 3, "atlas_map": 8, "snapshot": 2}
        for script, count in expected.items():
            with self.subTest(script=script):
                names = [t["name"] for t in na_schema.tools_for(script)]
                self.assertEqual(len(names), count, names)
                self.assertNotIn(script, names)      # 不该再有「脚本级」那个 tool

    def test_bare_command_keeps_a_tool_of_its_own(self):
        """seek 不带子命令是关键词查找：脚本级 tool 保留，必填项与 CLI 一致；
        show 只继承两边都成立的 --book，不带走关键词查找的开关。"""
        tools = {t["name"]: t["inputSchema"] for t in na_schema.tools_for("seek")}
        self.assertEqual(set(tools), {"seek", "seek_show"})
        self.assertEqual(tools["seek"]["required"], ["book", "keyword"])
        self.assertEqual(set(tools["seek_show"]["properties"]), {"ch", "chars", "book"})
        self.assertEqual(tools["seek_show"]["required"], ["book"])

    def test_flow_tools_inherit_book_and_json(self):
        """--book 与 --json 在主 parser 上，每个子命令 tool 都要带上。"""
        for script in na_schema.FLOW_SCRIPTS:
            for tool in na_schema.tools_for(script):
                with self.subTest(tool=tool["name"]):
                    props = tool["inputSchema"]["properties"]
                    self.assertIn("book", props)
                    self.assertIn("book", tool["inputSchema"].get("required", []))
                    self.assertIn("json", props)
                    self.assertEqual(props["json"]["type"], "boolean")

    def test_tool_scripts_are_exactly_the_distributed_entries(self):
        """对外入口名单只有一份：MCP 反射用的 TOOL_SCRIPTS 必须等于随 skill 分发的入口。"""
        import sync_skills
        distributed = sorted(Path(rel).stem for rel in sync_skills.entry_scripts_generated())
        self.assertEqual(sorted(na_schema.TOOL_SCRIPTS),
                         [name for name in distributed if name != "_bootstrap"])

    def test_tool_names_are_unique_and_plain(self):
        tools = na_schema.all_tools()
        names = [t["name"] for t in tools]
        self.assertEqual(len(names), len(set(names)))
        for name in names:
            self.assertRegex(name, r"^[a-z][a-z0-9_]*$")
            self.assertLessEqual(len(name), 64)

    def test_every_tool_has_description(self):
        """描述是模型唯一能看到的「这工具干什么」，不能只剩名字。"""
        for tool in na_schema.all_tools():
            with self.subTest(tool=tool["name"]):
                desc = tool["description"]
                self.assertTrue(desc and desc != tool["name"].replace("_", " "))

    def test_no_absolute_path_defaults(self):
        """schema 里不能出现本机绝对路径：它随安装位置变。

        `build --template` 的默认值是 `<skill>/template/viewer.html`，
        原样发出去，客户端会以为必须传这个路径。
        """
        for tool in na_schema.all_tools():
            for key, spec in tool["inputSchema"]["properties"].items():
                if "default" in spec:
                    with self.subTest(tool=tool["name"], arg=key):
                        self.assertFalse(Path(str(spec["default"])).is_absolute(),
                                         f"{tool['name']}.{key} 的默认值是绝对路径")

    def test_manifest_is_json_serialisable(self):
        tools = na_schema.all_tools()
        text = json.dumps(tools, ensure_ascii=False)
        self.assertEqual(len(json.loads(text)), len(tools))
        self.assertEqual(na_schema.total_fields(tools),
                         sum(len(t["inputSchema"]["properties"]) for t in tools))
        for tool in tools:
            self.assertEqual(tool["inputSchema"]["type"], "object")
            self.assertFalse(tool["inputSchema"]["additionalProperties"])


if __name__ == "__main__":
    unittest.main()
