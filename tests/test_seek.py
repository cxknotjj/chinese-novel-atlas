"""seek.py 的坐标口径：pM = 该章第 M 个非空段（空行不计）。

ask 流程拿 seek 给的坐标直接写证据，validate.py 再按「非空段数」判越界。
以前 seek 给的是物理行号：段间有空行的章，前半章坐标指到别的段，
后半章的坐标还会被判「越界」。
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


if __name__ == "__main__":
    unittest.main()
