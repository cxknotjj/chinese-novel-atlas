"""CLI 契约：可选地图、chunk 的 --out/--workdir 二选一。

这两条以前靠文档口头约定，代码和文档各说一套：
- `map_layout` 是可选字段，没有它时 `atlas_map.py audit` 不能判失败（页面回退拓扑）；
- `chunk.py --workdir` 已经把中间件搬走，就不该再强迫用户给一个空的 `--out`。
"""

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
                 "--project-root", str(ROOT), "audit", "--data", str(p)],
                capture_output=True, text=True, encoding="utf-8",
            )
            out = r.stdout + r.stderr
            self.assertEqual(r.returncode, 0, f"没有 map_layout 不该失败：{out[-400:]}")
            self.assertIn("没有 map_layout", out)
            self.assertIn("通过", out)


class ChunkWorkdirTest(unittest.TestCase):
    def _book(self, td: Path) -> Path:
        p = td / "书.txt"
        body = "第一章 测试\n" + "青云山的雾很重。" * 40 + "\n"
        p.write_text(body, encoding="utf-8")
        return p

    def test_workdir_alone_is_enough(self):
        with tempfile.TemporaryDirectory() as td:
            src = self._book(Path(td))
            r = subprocess.run(
                [sys.executable, str(ROOT / "scripts" / "chunk.py"), str(src),
                 "--workdir", "wd/", "--quiet"],
                cwd=td, capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(r.returncode, 0, r.stderr[-400:])
            self.assertTrue((Path(td) / "wd" / "chapters" / "ch-0001.txt").is_file())
            self.assertTrue((Path(td) / "wd" / "chunk-meta.json").is_file())
            self.assertFalse((Path(td) / "output").exists())

    def test_neither_out_nor_workdir_is_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            src = self._book(Path(td))
            r = subprocess.run(
                [sys.executable, str(ROOT / "scripts" / "chunk.py"), str(src)],
                cwd=td, capture_output=True, text=True, encoding="utf-8",
            )
            self.assertNotEqual(r.returncode, 0)
            self.assertIn("--out 与 --workdir 至少给一个", r.stderr)


if __name__ == "__main__":
    unittest.main()
