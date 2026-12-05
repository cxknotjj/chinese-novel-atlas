"""CLI 契约：可选地图、chunk 的 --book/--src 必填。"""

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import _bootstrap  # noqa: E402,F401
from novel_atlas.store import write_atlas  # noqa: E402
FICTIONAL = ROOT / "output" / "fictional"


class OptionalMapTest(unittest.TestCase):
    def test_audit_without_map_layout_passes(self):
        if not (FICTIONAL / "atlas" / "manifest.json").is_file():
            self.skipTest("缺少 output/fictional/atlas")
        with tempfile.TemporaryDirectory() as td:
            from novel_atlas.store import ALL_DOMAINS, AtlasStore
            data = AtlasStore(FICTIONAL, needs=ALL_DOMAINS).data
            data.pop("map_layout", None)
            p = Path(td) / "data.json"
            p.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            write_atlas(Path(td), data)

            r = subprocess.run(
                [sys.executable, str(ROOT / "scripts" / "atlas_map.py"),
                 "--project-root", str(ROOT), "audit", "--book", td],
                capture_output=True, text=True, encoding="utf-8",
            )
            out = r.stdout + r.stderr
            self.assertEqual(r.returncode, 0, f"没有 map_layout 不该失败：{out[-400:]}")
            self.assertIn("没有 map_layout", out)
            self.assertIn("通过", out)


class CompareCliTest(unittest.TestCase):
    """compare.py 的 main() 曾经沿用旧接口 AtlasStore.data(...)，
    单测只测了 parser，CI 的 skills job 才把它跑出来。这里直接把 CLI 跑通。"""

    def test_two_books_produce_metrics(self):
        if not (FICTIONAL / "atlas" / "manifest.json").is_file():
            self.skipTest("缺少 output/fictional/atlas")
        with tempfile.TemporaryDirectory() as td:
            r = subprocess.run(
                [sys.executable, str(ROOT / "scripts" / "compare.py"),
                 "--book-a", str(FICTIONAL), "--book-b", str(FICTIONAL),
                 "--out", td],
                capture_output=True, text=True, encoding="utf-8",
            )
            out = r.stdout + r.stderr
            self.assertEqual(r.returncode, 0, f"compare 不该失败：{out[-600:]}")
            self.assertTrue((Path(td) / "metrics.md").is_file())
            self.assertTrue((Path(td) / "diff.json").is_file())


class ProjectCliTest(unittest.TestCase):
    """文档里的流程是「project.py 出投影副本，再对副本跑 build.py」。

    3.1.0 之后下游只认 atlas/，而 project.py 还只写 data.json：照文档走，
    第二步必然报「缺少 atlas/manifest.json」。这里把两步连起来跑通。
    """

    def _need_sample(self):
        if not (FICTIONAL / "atlas" / "manifest.json").is_file():
            self.skipTest("缺少 output/fictional/atlas")

    @staticmethod
    def _run(*args):
        return subprocess.run([sys.executable, *args],
                              capture_output=True, text=True, encoding="utf-8")

    def test_projection_builds_without_manual_migration(self):
        self._need_sample()
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "project-50"
            r = self._run(str(ROOT / "scripts" / "project.py"), "--book", str(FICTIONAL),
                          "--cutoff", "50", "--out", str(out))
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertTrue((out / "atlas" / "manifest.json").is_file(), "投影副本应是 atlas 形态")
            self.assertFalse((out / "data.json").exists(), "默认不该再生成 data.json")

            r = self._run(str(ROOT / "scripts" / "build.py"), "--book", str(out),
                          "--out", str(out / "site"), "--delivery", "link")
            self.assertEqual(r.returncode, 0,
                             f"对投影副本 build 不该失败：{(r.stdout + r.stderr)[-600:]}")
            self.assertTrue((out / "site" / "index.html").is_file())
            core = (out / "site" / "atlas-web" / "core.js").read_text(encoding="utf-8")
            self.assertIn('"chapters_done":50', core)

    def test_name_writes_an_extra_single_file_copy(self):
        self._need_sample()
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "p5"
            r = self._run(str(ROOT / "scripts" / "project.py"), "--book", str(FICTIONAL),
                          "--cutoff", "5", "--out", str(out), "--name", "data.json")
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertTrue((out / "atlas" / "manifest.json").is_file())
            self.assertEqual(json.loads((out / "data.json").read_text(encoding="utf-8"))
                             ["meta"]["coverage"]["chapters_done"], 5)

    def test_out_cannot_be_the_book_itself(self):
        """副本是整个 atlas/ 目录：--out 指向书目录会用前 N 章的投影盖掉整本档案。"""
        self._need_sample()
        with tempfile.TemporaryDirectory() as td:
            book = Path(td) / "book"
            shutil.copytree(FICTIONAL / "atlas", book / "atlas")
            before = (book / "atlas" / "manifest.json").read_bytes()
            r = self._run(str(ROOT / "scripts" / "project.py"), "--book", str(book),
                          "--cutoff", "5", "--out", str(book))
            self.assertNotEqual(r.returncode, 0)
            self.assertIn("不能是书目录本身", r.stderr)
            self.assertEqual((book / "atlas" / "manifest.json").read_bytes(), before,
                             "整本档案不能被投影覆盖")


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
