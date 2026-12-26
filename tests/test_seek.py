"""seek.py：不带子命令是关键词查找，`show` 按段号打印正文（原 preview.py）。

坐标口径：pM = 该章第 M 个非空段（空行不计）。ask 流程拿 seek 给的坐标直接写证据，
validate.py 再按「非空段数」判越界。以前 seek 给的是物理行号：段间有空行的章，
前半章坐标指到别的段，后半章的坐标还会被判「越界」。
"""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))
import _bootstrap  # noqa: E402,F401

PARAS = ["第一段。", "第二段，提到一封旧信。", "第三段。", "第四段。", "第五段。", "第六段，又提到那封旧信。"]


def run(*args):
    return subprocess.run([sys.executable, str(SCRIPTS / "seek.py"), *args],
                          capture_output=True, text=True, encoding="utf-8")


class SeekCoordinateTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.book = Path(self.tmp.name) / "book"
        (self.book / "chapters").mkdir(parents=True)
        # 段间空一行：非空段只占一半的行
        (self.book / "chapters" / "ch-0007.txt").write_text(
            "\n\n".join(PARAS) + "\n", encoding="utf-8")
        (self.book / "chapters" / "ch-0008.txt").write_text("第八章里也有一封旧信。\n", encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def hits(self, *args):
        proc = run("--book", str(self.book), "--keyword", "旧信", "--json", *args)
        return proc, json.loads(proc.stdout)

    def test_paragraph_number_counts_nonempty_lines(self):
        proc, hits = self.hits()
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual([(h["ch"], h["p"]) for h in hits], [(7, 2), (7, 6), (8, 1)])
        self.assertEqual(hits[1]["coordinate"], "ch7:p6")

    def test_coordinates_pass_the_evidence_range_check(self):
        """seek 给的坐标写进证据后，不能被 validate 判成越界。"""
        from novel_atlas.evidence import EvidenceChecker
        from validate import Report

        report = Report()
        checker = EvidenceChecker(report, chapters_dir=self.book / "chapters")
        for h in self.hits()[1]:
            checker.check_coord(f"关系 {h['coordinate']}", h["coordinate"])
        self.assertEqual(report.warnings, [], report.warnings)

    def test_context_and_range(self):
        _, hits = self.hits("--context", "1", "--chapter-range", "7-7")
        self.assertEqual([h["coordinate"] for h in hits], ["ch7:p2", "ch7:p6"])
        self.assertEqual(hits[0]["before"], ["第一段。"])
        self.assertEqual(hits[0]["after"], ["第三段。"])
        self.assertEqual(hits[1]["after"], [])

    def test_no_hit_exits_with_one(self):
        proc = run("--book", str(self.book), "--keyword", "根本不存在的词", "--json")
        self.assertEqual(proc.returncode, 1)
        self.assertEqual(json.loads(proc.stdout), [])


class ShowTest(unittest.TestCase):
    """`show` 子命令（原 preview.py）：按段号打印正文，核对 chN:pM 坐标。"""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.book = Path(self.tmp.name) / "book"
        (self.book / "chapters").mkdir(parents=True)
        (self.book / "chapters" / "ch-0001.txt").write_text(
            "第一段正文\n\n第二段正文\n", encoding="utf-8")
        (self.book / "chapters" / "ch-0002.txt").write_text("第二章。\n", encoding="utf-8")
        (self.book / "chunk-meta.json").write_text(
            json.dumps({"chapters": [{"ch": 1, "title": "第一章 标题"}]},
                       ensure_ascii=False), encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def test_paragraph_numbers_start_at_body(self):
        proc = run("--book", str(self.book), "show", "--ch", "1", "--chars", "0")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("ch1 第一章 标题（2 段）", proc.stdout)
        self.assertIn("p1  第一段正文", proc.stdout)
        self.assertIn("p2  第二段正文", proc.stdout)
        self.assertNotIn("p1  第一章 标题", proc.stdout)
        self.assertNotIn("ch2", proc.stdout)

    def test_chars_truncates_each_paragraph(self):
        (self.book / "chapters" / "ch-0001.txt").write_text("甲" * 100 + "\n", encoding="utf-8")
        proc = run("--book", str(self.book), "show", "--ch", "1", "--chars", "10")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout.strip(), "ch1 第一章 标题（1 段）\n  p1  " + "甲" * 10 + "…")

    def test_search_switches_are_rejected_on_show(self):
        """关键词查找的开关对 show 没有意义：解析阶段退出 2，不静默忽略。"""
        for args in (("--json", "show"), ("--keyword", "x", "show"),
                     ("--context", "1", "show"), ("--limit", "5", "show"),
                     ("--chapter-range", "1-3", "show"), ("--ignore-case", "show"),
                     ("show", "--json")):
            with self.subTest(args=args):
                proc = run("--book", str(self.book), *args)
                self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)

    def test_keyword_search_needs_keyword(self):
        proc = run("--book", str(self.book))
        self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)


if __name__ == "__main__":
    unittest.main()
