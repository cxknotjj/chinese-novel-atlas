"""textnum 的契约：中文数字、章节读取与「0 不是数量」的口径。

这些函数原先在 realms.py 与 chunk.py 各有一份，合并时最容易悄悄改掉的就是
「七八层」这类连写数字的取值——它决定境界扫描里哪些候选算连续序列。这里把
两边的既有口径都钉住，以后换实现不会把同一本书扫出另一套结果。
"""

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import _bootstrap  # noqa: E402,F401

from novel_atlas.book import chapter_files, read_chapters  # noqa: E402
from novel_atlas.textnum import cn2int  # noqa: E402


class Cn2IntTest(unittest.TestCase):
    def test_plain_numerals(self):
        self.assertEqual(cn2int("三"), 3)
        self.assertEqual(cn2int("十"), 10)
        self.assertEqual(cn2int("十二"), 12)
        self.assertEqual(cn2int("二十"), 20)
        self.assertEqual(cn2int("一百二十三"), 123)
        self.assertEqual(cn2int("一千二百三十四"), 1234)

    def test_unit_ten_thousand(self):
        # realms 侧以前不认「万」，chunk 侧认；合并后按 chunk 的口径
        self.assertEqual(cn2int("一万二千"), 12000)
        self.assertEqual(cn2int("十万"), 100000)

    def test_arabic_and_mixed(self):
        self.assertEqual(cn2int("12"), 12)
        self.assertEqual(cn2int("十2章".rstrip("章")), 12)
        self.assertEqual(cn2int("廿1"), 21)
        self.assertEqual(cn2int("廿三"), 23)

    def test_digit_run_accumulates(self):
        # 「七八层」这类范围词：数值本身没有意义，但境界扫描的取舍依赖这个值
        self.assertEqual(cn2int("七八"), 15)
        self.assertEqual(cn2int("三四"), 7)

    def test_zero_is_not_a_quantity(self):
        # 0 与解析失败同义：调用方用 `is None` 判断，不拿 0 当合法数量
        self.assertIsNone(cn2int("零"))
        self.assertIsNone(cn2int(""))
        self.assertIsNone(cn2int("第"))
        self.assertIsNone(cn2int("三转"))


class ChapterReadTest(unittest.TestCase):
    def _book(self, tmp, names):
        d = Path(tmp) / "chapters"
        d.mkdir()
        for name in names:
            (d / name).write_text(f"正文{name}", encoding="utf-8")
        return Path(tmp)

    def test_sorted_by_chapter_number_not_by_name(self):
        with tempfile.TemporaryDirectory() as tmp:
            book = self._book(tmp, ["ch-10.txt", "ch-2.txt", "ch-1.txt"])
            self.assertEqual([ch for ch, _ in chapter_files(book)], [1, 2, 10])
            self.assertEqual([ch for ch, _ in read_chapters(book, up_to=2)], [1, 2])

    def test_missing_dir_is_empty_not_an_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(chapter_files(Path(tmp)), [])


if __name__ == "__main__":
    unittest.main()
