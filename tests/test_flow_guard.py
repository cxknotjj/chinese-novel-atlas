"""流程门禁回归：atlas 没生成、或 atlas 比批次旧时，不给页面。

这组测试守的是「流程走完才看页面」这条约定，以及缺 atlas 时的提示分流：

- 有 out/batch-*.json → 指向 merge.py（批次是 atlas 的真相源）
- 只有 data.json     → 指向 slices.py migrate（真正的旧格式书）
- 两者都没有         → 指向 analyze（先分章、写批次）

以前三种状态一律说「这是旧格式书目录，去 migrate」：新书照着跑会撞上
「data.json 不存在」，而留着 data.json 的书会拿几天前的快照重建 atlas，
跑完照样能出图，用户看不出区别。
"""

import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import _bootstrap  # noqa: E402,F401
from novel_atlas.store import write_atlas  # noqa: E402

SCRIPTS = ROOT / "scripts"
TPL = '<!doctype html><html><body><script src="./data.js"></script></body></html>'

MINIMAL = {
    "meta": {"title": "测试书", "chapters": 10},
    "entities": [], "places": [], "relations": [],
    "foreshadows": [], "chapters": [],
    "map_layout": {"mode": "schematic", "nodes": [], "regions": []},
}


def run(script, *args):
    return subprocess.run([sys.executable, str(SCRIPTS / script), *args],
                          capture_output=True, text=True, encoding="utf-8")


def make_book(tmp: Path, *, atlas=False, batches=False, legacy=False) -> Path:
    book = tmp / "book"
    book.mkdir()
    if atlas:
        write_atlas(book, json.loads(json.dumps(MINIMAL)))
        (book / "viewer.html").write_text(TPL, encoding="utf-8")
    if batches:
        (book / "out").mkdir(exist_ok=True)
        (book / "out" / "batch-01.json").write_text(
            json.dumps({"entities": [], "relations": [], "chapters": []},
                       ensure_ascii=False), encoding="utf-8")
    if legacy:
        (book / "data.json").write_text(json.dumps(MINIMAL, ensure_ascii=False),
                                        encoding="utf-8")
    return book


def age_manifest(book: Path, seconds: int = 120) -> None:
    """把 atlas/manifest.json 的时间往前拨，模拟「批次比 atlas 新」。"""
    p = book / "atlas" / "manifest.json"
    t = time.time() - seconds
    os.utime(p, (t, t))


class MissingAtlasAdviceTest(unittest.TestCase):
    def test_batches_point_to_merge(self):
        """有批次却缺 atlas：下一步是 merge，不是迁移。"""
        for script, args in (("build.py", ()), ("export.py", ("--format", "md")),
                             ("anomalies.py", ())):
            with self.subTest(script=script), tempfile.TemporaryDirectory() as tmp:
                book = make_book(Path(tmp), batches=True)
                proc = run(script, "--book", str(book), *args)
                self.assertNotEqual(proc.returncode, 0)
                self.assertIn("merge.py", proc.stderr)
                self.assertNotIn("migrate", proc.stderr)
                self.assertNotIn("旧格式", proc.stderr)

    def test_legacy_data_json_still_points_to_migrate(self):
        """只有 data.json 的老书，迁移提示不能丢。"""
        with tempfile.TemporaryDirectory() as tmp:
            book = make_book(Path(tmp), legacy=True)
            proc = run("build.py", "--book", str(book))
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn("migrate", proc.stderr)
            self.assertIn("data.json", proc.stderr)

    def test_empty_book_points_to_analyze(self):
        """既没批次也没 data.json：先说清流程还没开始。"""
        with tempfile.TemporaryDirectory() as tmp:
            book = make_book(Path(tmp))
            proc = run("build.py", "--book", str(book))
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn("merge.py", proc.stderr)
            self.assertIn("analyze.md", proc.stderr)
            self.assertNotIn("migrate", proc.stderr)


class MigrateGuardTest(unittest.TestCase):
    def test_refuses_when_batches_exist(self):
        """有批次时不允许用 data.json 快照重建，否则等于把数据回退几天。"""
        with tempfile.TemporaryDirectory() as tmp:
            book = make_book(Path(tmp), batches=True, legacy=True)
            proc = run("slices.py", "--book", str(book), "migrate")
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn("merge.py", proc.stderr)
            self.assertFalse((book / "atlas" / "manifest.json").exists(),
                             "被拒绝时不能产出 atlas")
            self.assertTrue((book / "data.json").exists(), "被拒绝时不能删 data.json")

    def test_force_allows_migration(self):
        with tempfile.TemporaryDirectory() as tmp:
            book = make_book(Path(tmp), batches=True, legacy=True)
            proc = run("slices.py", "--book", str(book), "migrate", "--force")
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertTrue((book / "atlas" / "manifest.json").exists())

    def test_atlas_book_without_legacy_says_nothing_to_migrate(self):
        with tempfile.TemporaryDirectory() as tmp:
            book = make_book(Path(tmp), atlas=True)
            proc = run("slices.py", "--book", str(book), "migrate")
            self.assertIn("不需要迁移", proc.stderr)
            self.assertNotIn("merge.py", proc.stderr)


class FreshAtlusTest(unittest.TestCase):
    """atlas 比批次旧时不出页面、不导出。"""

    def test_build_refuses_stale_atlas(self):
        with tempfile.TemporaryDirectory() as tmp:
            book = make_book(Path(tmp), atlas=True, batches=True)
            age_manifest(book)
            proc = run("build.py", "--book", str(book),
                       "--template", str(book / "viewer.html"),
                       "--out", str(Path(tmp) / "site"), "--skip-validate")
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn("merge.py", proc.stderr)
            self.assertIn("atlas 比批次旧", proc.stderr)
            self.assertFalse((Path(tmp) / "site" / "index.html").exists())

    def test_build_allow_stale_escapes(self):
        with tempfile.TemporaryDirectory() as tmp:
            book = make_book(Path(tmp), atlas=True, batches=True)
            age_manifest(book)
            proc = run("build.py", "--book", str(book),
                       "--template", str(book / "viewer.html"),
                       "--out", str(Path(tmp) / "site"), "--skip-validate",
                       "--allow-stale")
            self.assertEqual(proc.returncode, 0, proc.stderr)

    def test_export_refuses_stale_atlas(self):
        with tempfile.TemporaryDirectory() as tmp:
            book = make_book(Path(tmp), atlas=True, batches=True)
            age_manifest(book)
            proc = run("export.py", "--book", str(book), "--format", "md")
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn("atlas 比批次旧", proc.stderr)

    def test_fresh_atlas_builds(self):
        """批次比 atlas 旧（正常合并后状态）时照常出图。"""
        with tempfile.TemporaryDirectory() as tmp:
            book = make_book(Path(tmp), atlas=True, batches=True)
            age_batches(book)
            proc = run("build.py", "--book", str(book),
                       "--template", str(book / "viewer.html"),
                       "--out", str(Path(tmp) / "site"), "--skip-validate")
            self.assertEqual(proc.returncode, 0, proc.stderr)


def age_batches(book: Path, seconds: int = 120) -> None:
    """把批次时间往前拨，模拟「merge 之后没再动批次」。"""
    t = time.time() - seconds
    for p in (book / "out").glob("batch-*.json"):
        os.utime(p, (t, t))


if __name__ == "__main__":
    unittest.main()
