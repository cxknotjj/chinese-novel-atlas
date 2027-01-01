"""merge 输入输出契约：字节级幂等 + 地点 level 人工结论（bug.md #32、#34、#36）。

- 同一输入连续 merge，atlas 与三份日志逐字节一致，时间戳由内容哈希代替；
- 地点 level 结论写进书目录 place_levels.overrides.json：write 的推导结果落进去供
  下次 merge 读回，已有的人工条目不被覆盖。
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
from novel_atlas.merge.places import add_place_overrides, apply_place_overrides  # noqa: E402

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
            {"id": "p_b", "name": "谷", "parent": "p_a"},  # 缺 level/branch，供 write 推导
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
    def test_add_overrides_keeps_existing_entries(self):
        items = [{"id": "p_a", "level": 4}]
        got = add_place_overrides(items, [
            {"id": "p_a", "level": 3}, {"id": "p_b", "level": 2}])
        self.assertEqual(got, [{"id": "p_a", "level": 4}, {"id": "p_b", "level": 2}])
        self.assertEqual(items, [{"id": "p_a", "level": 4}])  # 不改入参

    def test_apply_overrides_hits_by_id_only(self):
        places = [{"id": "p_a", "level": 2}]
        self.assertEqual(apply_place_overrides(
            places, [{"id": "p_a", "level": 5}, {"id": "p_x", "level": 9}]), 1)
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

    def test_write_writes_both_atlas_and_overrides(self):
        with tempfile.TemporaryDirectory() as tmp:
            book = write_book(tmp)
            self.assertEqual(run("merge.py", "--book", str(book)).returncode, 0)
            # 预置一条人工结论：write 不得覆盖它，但要补进推导出的 p_b。
            dump(book / OV, {"schema": "place-levels-overrides/1",
                             "items": [{"id": "p_a", "level": 4}]})
            done = run("places.py", "--book", str(book), "write")
            self.assertEqual(done.returncode, 0, done.stderr)
            items = json.loads((book / OV).read_text(encoding="utf-8"))["items"]
            by_id = {it["id"]: it for it in items}
            self.assertEqual(by_id["p_a"]["level"], 4)  # 人工结论未被动
            self.assertIn("p_b", by_id)                 # 推导结果落进 overrides
            # 推导结果也进了 atlas，本轮 validate/build 可用
            places = json.loads((book / "atlas/places.json").read_text(encoding="utf-8"))
            b = next(p for p in places if p["id"] == "p_b")
            self.assertIsInstance(b.get("level"), int)

    def test_apply_overrides_supports_type(self):
        places = [{"id": "p_a", "name": "某地"}]
        self.assertEqual(apply_place_overrides(places, [{"id": "p_a", "type": "cave"}]), 1)
        self.assertEqual(places[0]["type"], "cave")

    def test_merge_applies_manual_type_and_write_keeps_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            book = write_book(tmp)
            dump(book / OV, {"schema": "place-levels-overrides/1",
                             "items": [{"id": "p_a", "type": "cave"}]})
            done = run("merge.py", "--book", str(book))
            self.assertEqual(done.returncode, 0, done.stderr)
            places = json.loads((book / "atlas/places.json").read_text(encoding="utf-8"))
            self.assertEqual(next(p for p in places if p["id"] == "p_a").get("type"), "cave")
            done = run("places.py", "--book", str(book), "write")
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            places = json.loads((book / "atlas/places.json").read_text(encoding="utf-8"))
            self.assertEqual(next(p for p in places if p["id"] == "p_a").get("type"), "cave",
                             "人工 type 不被 write 覆盖")
            items = json.loads((book / OV).read_text(encoding="utf-8"))["items"]
            by_id = {it["id"]: it for it in items}
            self.assertEqual(by_id["p_a"], {"id": "p_a", "type": "cave"},
                             "已有 overrides 条目原样保留")
            self.assertIn("p_b", by_id)
            self.assertNotIn("type", by_id["p_b"], "write 不把推导 type 回灌 overrides")

    def test_read_overrides_rejects_invalid_type(self):
        with tempfile.TemporaryDirectory() as tmp:
            book = write_book(tmp)
            dump(book / OV, {"schema": "place-levels-overrides/1",
                             "items": [{"id": "p_a", "type": "planet"}]})
            done = run("merge.py", "--book", str(book))
            self.assertNotEqual(done.returncode, 0)
            self.assertIn("type", done.stderr + done.stdout)

    def test_derived_survives_next_merge(self):
        with tempfile.TemporaryDirectory() as tmp:
            book = write_book(tmp)
            run("merge.py", "--book", str(book))
            run("places.py", "--book", str(book), "write")
            before = {p["id"]: p.get("level") for p in json.loads(
                (book / "atlas/places.json").read_text(encoding="utf-8"))}
            run("merge.py", "--book", str(book))
            after = {p["id"]: p.get("level") for p in json.loads(
                (book / "atlas/places.json").read_text(encoding="utf-8"))}
            self.assertEqual(before, after)  # 推导结论跨 merge 不丢


SHARED_ALIAS = "夜未央"


def write_book_with_shared_alias(root):
    """两批（第 1 章 / 第 11 章）各一个人物，共用一个专称别名 → 跨批 shared_alias 并簇。"""
    book = Path(root) / "book"
    (book / "chapters").mkdir(parents=True)
    (book / "out").mkdir()
    for eid, name, ch in (("e_jia", "甲珊", 1), ("e_yi", "乙珞", 11)):
        (book / "chapters" / f"ch-{ch:04d}.txt").write_text("他在山中行走。\n", encoding="utf-8")
    for n, (eid, name, ch) in enumerate((("e_jia", "甲珊", 1), ("e_yi", "乙珞", 11)), 1):
        dump(book / "out" / f"batch-{n:02d}.json", {
            "entities": [{"id": eid, "name": name, "type": "character",
                          "aliases": [SHARED_ALIAS], "first_ch": ch, "attrs": {}}],
            "relations": [], "foreshadows": [], "realms": [], "places": [],
            "chapters": [{"ch": ch, "title": f"第{ch}章", "summary": "他行走。", "hook": ""}],
        })
        dump(book / "out" / f"briefs-{n:02d}.json", {"briefs": [
            {"entity": eid, "ch": ch, "window": [ch, ch], "summary": "山中行走的修士。"}]})
    return book


class AliasMergeReviewHintTest(unittest.TestCase):
    """bug.md #97：误并不加护栏，靠 merge 后复核——收尾报条数并指向日志，日志条目自带判断依据。"""

    def test_merge_reports_alias_merges_and_logs_both_sides(self):
        with tempfile.TemporaryDirectory() as tmp:
            book = write_book_with_shared_alias(tmp)
            done = run("merge.py", "--book", str(book))
            self.assertEqual(done.returncode, 0, done.stderr)
            self.assertIn("别名并簇 1 条", done.stdout)
            self.assertIn("alias_merges", done.stdout)
            log = json.loads((book / "merge-log.json").read_text(encoding="utf-8"))
            row = log["alias_merges"][0]
            self.assertEqual(row["reason"], "shared_alias")
            self.assertEqual(sorted((row["merged_first_ch"], row["target_first_ch"])), [1, 11])
            self.assertEqual((row["merged_type"], row["target_type"]), ("character", "character"))


if __name__ == "__main__":
    unittest.main()
