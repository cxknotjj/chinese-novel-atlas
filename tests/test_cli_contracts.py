"""CLI 契约：可选地图、chunk 的 --book/--src 必填。"""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FICTIONAL = ROOT / "output" / "fictional" / "data.json"


class OptionalMapTest(unittest.TestCase):
    def test_audit_without_map_layout_passes(self):
        if not FICTIONAL.is_file():
            self.skipTest("缺少 output/fictional/data.json")
        with tempfile.TemporaryDirectory() as td:
            data = json.loads(FICTIONAL.read_text(encoding="utf-8"))
            data.pop("map_layout", None)
            p = Path(td) / "data.json"
            p.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

            r = subprocess.run(
                [sys.executable, str(ROOT / "scripts" / "atlas_map.py"),
                 "--project-root", str(ROOT), "audit", "--book", td],
                capture_output=True, text=True, encoding="utf-8",
            )
            out = r.stdout + r.stderr
            self.assertEqual(r.returncode, 0, f"没有 map_layout 不该失败：{out[-400:]}")
            self.assertIn("没有 map_layout", out)
            self.assertIn("通过", out)


class ChunkBookTest(unittest.TestCase):
    def _book(self, td: Path) -> Path:
        p = td / "书.txt"
        body = "第一章 测试\n" + "青云山的雾很重。" * 40 + "\n"
        p.write_text(body, encoding="utf-8")
        return p

    def test_book_and_src_are_enough(self):
        with tempfile.TemporaryDirectory() as td:
            src = self._book(Path(td))
            r = subprocess.run(
                [sys.executable, str(ROOT / "scripts" / "chunk.py"),
                 "--book", "wd", "--src", str(src), "--quiet"],
                cwd=td, capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(r.returncode, 0, r.stderr[-400:])
            self.assertTrue((Path(td) / "wd" / "chapters" / "ch-0001.txt").is_file())
            self.assertTrue((Path(td) / "wd" / "chunk-meta.json").is_file())
            self.assertFalse((Path(td) / "output").exists())

    def test_missing_src_is_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            r = subprocess.run(
                [sys.executable, str(ROOT / "scripts" / "chunk.py"), "--book", "wd"],
                cwd=td, capture_output=True, text=True, encoding="utf-8",
            )
            self.assertNotEqual(r.returncode, 0)
            self.assertIn("--src", r.stderr)

    def test_book_pointing_at_a_file_is_rejected(self):
        """--book 传成 data.json 是最常见的误用，要直接说清正确写法。"""
        with tempfile.TemporaryDirectory() as td:
            src = self._book(Path(td))
            r = subprocess.run(
                [sys.executable, str(ROOT / "scripts" / "chunk.py"),
                 "--book", str(src), "--src", str(src)],
                cwd=td, capture_output=True, text=True, encoding="utf-8",
            )
            self.assertNotEqual(r.returncode, 0)
            self.assertIn("要传书目录", r.stderr)


if __name__ == "__main__":
    unittest.main()
