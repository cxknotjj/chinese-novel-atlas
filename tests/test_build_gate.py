"""build.py 的构建门槛：validate → 地图审计，任一有 error 就不写文件。

地图审计原来只在 `atlas_map.py build` 里跑，直接跑 `build.py` 时坏地图照样出页面。
现在构建入口只有 `build.py` 一个，门槛也只能有这一处。
"""

import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import _bootstrap  # noqa: E402,F401
from novel_atlas.diagnostics import Report  # noqa: E402
from novel_atlas.map import audit_data  # noqa: E402
from novel_atlas.store import ALL_DOMAINS, AtlasStore, write_atlas  # noqa: E402
from novel_atlas.validate import validate  # noqa: E402

FICTIONAL = ROOT / "output" / "fictional"


def run_build(book: Path, *args):
    return subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "build.py"), "--book", str(book), *args],
        capture_output=True, text=True, encoding="utf-8")


class BuildGateTest(unittest.TestCase):
    def _book(self, td: Path) -> Path:
        book = Path(td) / "fictional"
        shutil.copytree(FICTIONAL, book)
        return book

    def _break_map(self, book: Path) -> None:
        """造一个只有地图审计报、validate 不报的错误（stampPolicy 的取值）。"""
        data = AtlasStore(book, needs=ALL_DOMAINS).data
        data["map_layout"]["atlas"]["stampPolicy"] = "bogus"
        write_atlas(book, data)

    def test_map_audit_error_keeps_the_old_page(self):
        with tempfile.TemporaryDirectory() as td:
            book = self._book(Path(td))
            before = (book / "index.html").read_bytes()
            self._break_map(book)
            proc = run_build(book)
            self.assertNotEqual(proc.returncode, 0)
            out = proc.stdout + proc.stderr
            self.assertIn("atlas.stampPolicy", out)
            self.assertIn("atlas_map.py audit", out)
            self.assertEqual((book / "index.html").read_bytes(), before)

    def test_map_audit_warning_is_printed_but_does_not_block(self):
        with tempfile.TemporaryDirectory() as td:
            book = self._book(Path(td))
            proc = run_build(book, "--out", str(Path(td) / "site"))
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            self.assertTrue((Path(td) / "site" / "index.html").is_file())
            self.assertIn("方向/距离约束", proc.stderr)

    def test_skip_validate_skips_the_map_audit_too(self):
        with tempfile.TemporaryDirectory() as td:
            book = self._book(Path(td))
            self._break_map(book)
            proc = run_build(book, "--skip-validate")
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            self.assertNotIn("atlas.stampPolicy", proc.stdout + proc.stderr)

    def test_strict_counts_only_validate_warnings(self):
        """地图审计的 warning 不进 --strict：报出的条数仍是 validate 自己的。"""
        with tempfile.TemporaryDirectory() as td:
            book = self._book(Path(td))
            data = AtlasStore(book, needs=ALL_DOMAINS).data
            rep = Report()
            validate(data, rep, book=book)
            self.assertTrue(audit_data(data, ROOT)["warnings"], "这本书要同时有地图审计 warning")
            self.assertTrue(rep.warnings)
            proc = run_build(book, "--strict")
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn(f"严格模式：atlas 有 {len(rep.warnings)} 条警告", proc.stdout + proc.stderr)

    def test_book_without_map_layout_still_builds(self):
        """没有 map_layout 时审计只有一条 warning：出的是拓扑回退页，不拦截。"""
        with tempfile.TemporaryDirectory() as td:
            book = self._book(Path(td))
            data = AtlasStore(book, needs=ALL_DOMAINS).data
            data.pop("map_layout", None)
            write_atlas(book, data)
            proc = run_build(book, "--out", str(Path(td) / "site"))
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            self.assertIn("没有 map_layout", proc.stderr)
            self.assertTrue((Path(td) / "site" / "index.html").is_file())


if __name__ == "__main__":
    unittest.main()
