"""CLI 契约：开关只属于注册它的那个子命令，且每个参数都得有说明。

1.6.0 之前 `audit.py` 把 6 个动作和 9 个开关平铺在一张 help 里，看不出
`--note` 只配 `mark`、`--severity` 只配 `list`；地点 / `realms` /
`mentions` 也是同一套 `nargs="?"` 假子命令。改成真 subparsers 后，
串用开关应该在参数解析阶段就退出码 2，而不是被静默忽略。
"""

import ast
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"


def run(script, *args):
    return subprocess.run([sys.executable, str(SCRIPTS / script), *args],
                          capture_output=True, text=True, encoding="utf-8")


class SubcommandIsolation(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.book = self.tmp.name

    def tearDown(self):
        self.tmp.cleanup()

    def assert_rejected(self, script, *args):
        proc = run(script, "--book", self.book, *args)
        self.assertEqual(proc.returncode, 2,
                         f"{script} {' '.join(args)} 应被拒绝，实际退出 {proc.returncode}："
                         f"{proc.stdout}{proc.stderr}")
        self.assertIn("unrecognized arguments", proc.stderr)

    def test_audit_flags_are_bound_to_their_subcommand(self):
        self.assert_rejected("audit.py", "list", "--id", "an_x")
        self.assert_rejected("audit.py", "stats", "--limit", "3")
        self.assert_rejected("audit.py", "show", "--id", "an_x", "--severity", "high")
        self.assert_rejected("audit.py", "mark", "--id", "an_x", "--kind", "timeline")

    def test_audit_old_web_flag_is_gone(self):
        """1.4.0 声明删除、实际漏到 1.5.0 的旧开关。"""
        proc = run("audit.py", "--book", self.book, "--web")
        self.assertEqual(proc.returncode, 2)
        self.assertIn("--web", proc.stderr)

    def test_mentions_min_silent_only_on_report(self):
        self.assert_rejected("mentions.py", "scan", "--min-silent", "5")
        self.assert_rejected("mentions.py", "apply", "--min-silent", "5")

    def test_places_quiet_only_on_check_and_audit(self):
        self.assert_rejected("places.py", "write", "--quiet")

    def test_seek_search_switches_do_not_reach_show(self):
        """--json 只属于关键词查找：写在 show 之后是 argparse 拒绝，写在之前由 seek.py 自己拒绝。"""
        self.assert_rejected("seek.py", "show", "--json")
        proc = run("seek.py", "--book", self.book, "--json", "show")
        self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)

    def test_snapshot_requires_a_subcommand(self):
        """不设默认子命令：旧行为是「不给 --diff 就做快照」，现在必须写明 save / diff。"""
        for args in ([], ["--book", self.book], ["--label", "x"], ["--diff", "a.json", "b.json"]):
            with self.subTest(args=args):
                proc = run("snapshot.py", *args)
                self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)

    def test_realms_spec_must_come_after_check(self):
        """顺序颠倒以前能解析通过，等于静默忽略 spec。"""
        proc = run("realms.py", "--book", self.book, "realms.json", "check")
        self.assertEqual(proc.returncode, 2)
        self.assertIn("invalid choice", proc.stderr)

    def test_default_mode_is_read_only(self):
        """不带子命令一律落在只读档，不会写 atlas/。"""
        for script, expected in (("places.py", "check"),
                                 ("realms.py", "scan"),
                                 ("mentions.py", "scan"),
                                 ("audit.py", "stats"),
                                 ("seek.py", "关键词查找")):
            proc = run(script, "--help")
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertIn(expected, proc.stdout, f"{script} 的默认档应在 help 里可见")


class NoNakedArguments(unittest.TestCase):
    def test_every_argument_has_help(self):
        """缺 help 的参数在 --help 里只剩光秃秃一个名字，等于逼人读源码。"""
        naked = []
        for f in sorted(SCRIPTS.glob("*.py")):
            tree = ast.parse(f.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                        and node.func.attr in ("add_argument", "add_parser")):
                    if not any(k.arg == "help" for k in node.keywords):
                        flags = [a.value for a in node.args
                                 if isinstance(a, ast.Constant) and isinstance(a.value, str)]
                        naked.append(f"{f.name} {' '.join(flags) or '(位置参数)'}")
        self.assertEqual(naked, [], f"这些参数没有 help：{naked}")


if __name__ == "__main__":
    unittest.main()
