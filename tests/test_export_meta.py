"""导出/站点共用的 meta_line 必须区分已分析与全书字数。"""

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import _bootstrap  # noqa: E402,F401

from novel_atlas.export.common import meta_line  # noqa: E402


class ExportMetaLineTest(unittest.TestCase):
    def _data(self, chars, chars_full, done, total):
        return {
            "meta": {"author": "某人", "genre": "仙侠", "chars": chars,
                     "chars_full": chars_full, "chapters": total},
            "chapters": [{"ch": i} for i in range(1, done + 1)],
        }

    def test_partial_analysis_labels_both_char_counts(self):
        line = meta_line(self._data(100, 1000, 5, 10))
        self.assertIn("已分析 100 字 / 全书 1,000 字", line)
        self.assertIn("已分析 5 / 10 章", line)

    def test_full_analysis_uses_full_char_count_only(self):
        line = meta_line(self._data(1000, 1000, 10, 10))
        self.assertIn("1,000 字", line)
        self.assertNotIn("已分析 1,000 字", line)

    def test_no_source_file_still_labels_analyzed_chars(self):
        line = meta_line(self._data(500, 500, 5, 10))
        self.assertIn("已分析 500 字", line)
        self.assertNotIn("全书 500 字", line)


if __name__ == "__main__":
    unittest.main()
