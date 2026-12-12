"""merge 输入输出契约：字节级幂等 + 地点层级人工结论（bug.md #32、#34、#36）。

- 同一输入连续 merge，atlas 与三份日志逐字节一致，时间戳由内容哈希代替；
- 地点层级的人工结论写进书目录 place_levels.overrides.json，重跑 merge 不丢；
  source=manual 盖过 source=derived，脚本 write 只重算 derived 条目。
"""

import hashlib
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
from novel_atlas.merge.places import apply_place_overrides  # noqa: E402

OV = "place_levels.overrides.json"


def run(script, *args):
    return subprocess.run([sys.executable, str(SCRIPTS / script), *args],
                          capture_output=True, text=True, encoding="utf-8")


def dump(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def write_book(root):
    book = Path(root) / "book"
    (book / "chapters").mkdir(parents=True)
    (book / "out").mkdir()
    for i in (1, 2, 3):
        (book / "chapters" / f"ch-{i:04d}.txt").write_text("他在山中行走。\n", encoding="utf-8")
    dump(book / "out" / "batch-01.json", {
        "entities": [], "relations": [], "foreshadows": [], "realms": [],
        "places": [
            {"id": "p_root", "name": "大陆", "level": 1, "branch": "continent"},
            {"id": "p_a", "name": "山", "level": 2, "branch": "continent",
             "parent": "p_root"},
        ],
        "chapters": [{"ch": i, "title": f"第{i}章", "summary": "他行走。", "hook": ""}
                     for i in (1, 2, 3)],
    })
    return book


def snapshot(book):
    files = [p for p in (book / "atlas").rglob("*") if p.is_file()]
    for name in ("merge-log.json", "progress.json"):
        if (book / name).exists():
            files.append(book / name)
    return {str(p.relative_to(book)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in files}


class ByteIdempotenceTest(unittest.TestCase):
    def test_two_merges_produce_identical_bytes(self):
        with tempfile.TemporaryDirectory() as tmp:
            book = write_book(tmp)
            self.assertEqual(run("merge.py", "--book", str(book)).returncode, 0)
            first = snapshot(book)
            self.assertEqual(run("merge.py", "--book", str(book)).returncode, 0)
            self.assertEqual(first, snapshot(book))
            meta = json.loads((book / "atlas/meta.json").read_text(encoding="utf-8"))
            self.assertEqual(len(meta["analyzed_at"]), 16)
            self.assertNotIn("-", meta["analyzed_at"])


class PlaceOverridesTest(unittest.TestCase):
    def test_manual_entry_wins_over_derived(self):
        places = [{"id": "p_a", "level": 2, "branch": "continent"}]
        items = [
            {"id": "p_a", "source": "derived", "level": 3},
            {"id": "p_a", "source": "manual", "level": 4, "parent": "p_root"},
        ]
        self.assertEqual(apply_place_overrides(places, items), 1)
        self.assertEqual(places[0]["level"], 4)
        self.assertEqual(places[0]["parent"], "p_root")

    def test_unknown_source_counts_as_manual(self):
        places = [{"id": "p_a", "level": 2}]
        self.assertEqual(apply_place_overrides(places, [{"id": "p_a", "level": 5}]), 1)
        self.assertEqual(places[0]["level"], 5)

    def test_merge_reads_overrides_and_keeps_them(self):
        with tempfile.TemporaryDirectory() as tmp:
            book = write_book(tmp)
            dump(book / OV, {"schema": "place-levels-overrides/1",
                             "items": [{"id": "p_a", "source": "manual",
                                        "level": 3, "branch": "realm", "parent": "p_root"}]})
            done = run("merge.py", "--book", str(book))
            self.assertEqual(done.returncode, 0, done.stderr)
            places = json.loads((book / "atlas/places.json").read_text(encoding="utf-8"))
            a = next(p for p in places if p["id"] == "p_a")
            self.assertEqual((a["level"], a["branch"], a["parent"]), (3, "realm", "p_root"))
            first = snapshot(book)
            self.assertEqual(run("merge.py", "--book", str(book)).returncode, 0)
            self.assertEqual(first, snapshot(book))

    def test_place_levels_write_does_not_touch_manual_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            book = write_book(tmp)
            self.assertEqual(run("merge.py", "--book", str(book)).returncode, 0)
            original = {"schema": "place-levels-overrides/1", "items": [
                {"id": "p_a", "source": "manual", "level": 4},
                {"id": "p_old", "source": "derived", "level": 1},
            ]}
            dump(book / OV, original)
            done = run("place_levels.py", "--book", str(book), "write")
            self.assertEqual(done.returncode, 0, done.stderr)
            self.assertEqual(json.loads((book / OV).read_text(encoding="utf-8")), original)


if __name__ == "__main__":
    unittest.main()
