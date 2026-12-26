"""`--book` 写在子命令前后都能用（bug 44 / 57）。

判断参数有没有被识别，用「不存在的书目录」来区分两种情况：
- 参数被识别 → `book_of()` 报「找不到书目录」；
- 参数没被识别 → argparse 报 `invalid choice` 或「缺少 --book」。
不需要真实书，跑得快。
"""

import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MISSING_BOOK = "output/__definitely_not_a_book__"

# (入口, 子命令)。atlas_map 单独测：它的 info 不需要书，其余子命令都要。
SUB_ENTRIES = [
    ("audit.py", "stats"),
    ("realms.py", "check"),
    ("places.py", "check"),
    ("slices.py", "list"),
    ("failures.py", "stats"),
    ("mentions.py", "places"),
    ("seek.py", "show"),
    ("snapshot.py", "save"),
]
#: atlas_map.py 里需要书的子命令 → 跑它时必须一起给的必填参数
MAP_BOOK_SUBS = {"skeleton": (), "spatial-sync": (), "apply-layout": ("--in", "x.json"),
                 "organic": (), "regen": (), "audit": (), "levels": ()}


def run(script, *args):
    return subprocess.run(
        [sys.executable, str(ROOT / "scripts" / script), *args],
        capture_output=True, text=True, encoding="utf-8",
    )


def run_map(*args):
    return run("atlas_map.py", *args)


class BookBeforeSubcommandTest(unittest.TestCase):
    def test_all_entries_accept_book_before_subcommand(self):
        for script, cmd in SUB_ENTRIES:
            with self.subTest(script=script):
                r = run(script, "--book", MISSING_BOOK, cmd)
                out = r.stdout + r.stderr
                self.assertNotIn("invalid choice", out, out[-300:])
                self.assertIn("找不到书目录", out, out[-300:])

    def test_atlas_map_accepts_book_before_subcommand(self):
        r = run_map("--book", MISSING_BOOK, "audit")
        out = r.stdout + r.stderr
        self.assertNotIn("invalid choice", out, out[-300:])
        self.assertIn("找不到书目录", out, out[-300:])


class BookAfterSubcommandTest(unittest.TestCase):
    def test_all_entries_accept_book_after_subcommand(self):
        for script, cmd in SUB_ENTRIES:
            with self.subTest(script=script):
                r = run(script, cmd, "--book", MISSING_BOOK)
                out = r.stdout + r.stderr
                self.assertIn("找不到书目录", out, out[-300:])

    def test_atlas_map_accepts_book_after_subcommand(self):
        r = run_map("audit", "--book", MISSING_BOOK)
        self.assertIn("找不到书目录", (r.stdout + r.stderr)[-300:])


class MissingBookTest(unittest.TestCase):
    def test_all_entries_report_missing_book_as_usage_error(self):
        for script, cmd in SUB_ENTRIES:
            with self.subTest(script=script):
                r = run(script, cmd)
                out = r.stdout + r.stderr
                self.assertEqual(r.returncode, 2, f"{script}: {out[-300:]}")
                self.assertIn("--book", out)
                self.assertIn("usage", out)

    def test_each_atlas_map_book_subcommand_reports_missing_book(self):
        for cmd, extra in MAP_BOOK_SUBS.items():
            with self.subTest(cmd=cmd):
                r = run_map(cmd, *extra)
                out = r.stdout + r.stderr
                self.assertEqual(r.returncode, 2, f"{cmd}: {out[-300:]}")
                self.assertIn("--book", out)

    def test_atlas_map_info_needs_no_book(self):
        r = run_map("info")
        self.assertEqual(r.returncode, 0, (r.stdout + r.stderr)[-400:])
        self.assertIn("project", r.stdout)


class MigrateRealmsCliTest(unittest.TestCase):
    def test_uses_shared_book_argument(self):
        r = run("migrate_realms.py", "--help")
        self.assertEqual(r.returncode, 0, (r.stdout + r.stderr)[-400:])
        self.assertIn("--book", r.stdout)


if __name__ == "__main__":
    unittest.main()
