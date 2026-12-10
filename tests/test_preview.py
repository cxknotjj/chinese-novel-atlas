"""preview.py：带段号预览，且段号从正文第一段开始（标题行已由 chunk.py 剥离）。"""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class PreviewTest(unittest.TestCase):
    def test_paragraph_numbers_start_at_body(self):
        with tempfile.TemporaryDirectory() as td:
            book = Path(td) / "book"
            (book / "chapters").mkdir(parents=True)
            (book / "chapters" / "ch-0001.txt").write_text(
                "第一段正文\n\n第二段正文\n", encoding="utf-8")
            (book / "chunk-meta.json").write_text(
                json.dumps({"chapters": [{"ch": 1, "title": "第一章 标题"}]},
                           ensure_ascii=False),
                encoding="utf-8")
            env = dict(os.environ, PYTHONIOENCODING="utf-8")
            proc = subprocess.run(
                [sys.executable, str(ROOT / "scripts" / "preview.py"),
                 "--book", str(book), "--ch", "1", "--chars", "0"],
                capture_output=True, text=True, encoding="utf-8", env=env)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertIn("p1  第一段正文", proc.stdout)
            self.assertIn("p2  第二段正文", proc.stdout)
            self.assertNotIn("p1  第一章 标题", proc.stdout)


if __name__ == "__main__":
    unittest.main()
