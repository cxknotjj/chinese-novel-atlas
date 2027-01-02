"""分批划分（chunk-meta.chunk_params）在所有读方生效的契约测试。

预算模式下「2 章一批」的 8 章书：batch-01=1–2、batch-02=3–4、batch-03=5–6、batch-04=7–8。
各读方传同一个 chunk-meta，章段必须与之一致；不传 meta 时退回默认每批 10 章。
"""

from __future__ import annotations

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

import catalog  # noqa: E402
from novel_atlas.attrs_rules import attach_attrs_by_ch, derive_attrs_by_ch  # noqa: E402
from novel_atlas.brief_batches import (brief_targets_for,  # noqa: E402
                                       collect_brief_entries, group_brief_targets)
from novel_atlas.lint import (check_brief_batch, check_brief_missing,  # noqa: E402
                              check_mentions)
from novel_atlas.refs import EntityIndex  # noqa: E402


def budget_meta(count=8, words=1000, batch_chars=2000):
    return {
        "source": "book.txt", "chapters_found": count,
        "chapters": [{"ch": i, "words": words} for i in range(1, count + 1)],
        "chunk_params": {"batch_chars": batch_chars, "batch_chapters": 10},
    }


class BriefGroupingTest(unittest.TestCase):
    def test_group_brief_targets_uses_plan(self):
        entries = [{"id": f"e_{i}", "first_ch": i} for i in (1, 3, 5, 7)]
        got = group_brief_targets(entries, budget_meta())
        self.assertEqual({k: [e["id"] for e in v] for k, v in got.items()},
                         {1: ["e_1"], 2: ["e_3"], 3: ["e_5"], 4: ["e_7"]})
        self.assertEqual([e["id"] for e in brief_targets_for(entries, 2, budget_meta())],
                         ["e_3"])
        self.assertEqual([e["id"] for e in brief_targets_for(entries, 1)],
                         ["e_1", "e_3", "e_5", "e_7"])

    def test_brief_targets_passes_meta_through(self):
        from novel_atlas.brief_batches import brief_targets
        batches = [("batch-01.json", {"entities": [
            {"id": "e_a", "name": "甲修", "type": "character", "first_ch": 3}]})]
        got = brief_targets(batches, budget_meta())
        self.assertEqual(list(got), [2])


class BriefLintPlanTest(unittest.TestCase):
    def _fixture(self):
        batches = [("batch-01.json", {
            "entities": [{"id": "e_late", "name": "乙修", "type": "character",
                          "first_ch": 3}],
            "places": [], "concepts": []})]
        known = EntityIndex.from_batches(batches, include_domains=True)
        return known, collect_brief_entries(batches)

    def _doc(self):
        return {"briefs": [{"entity": "e_late", "ch": 3, "window": [3, 3],
                            "summary": "初登场时的客观短介", "coords": ["ch3:p1"]}]}

    def test_brief_batch_uses_budget_range(self):
        known, entries = self._fixture()
        records = []
        errs, _ = check_brief_batch(self._doc(), budget_meta(), None, records,
                                    known=known, entries=entries, batch_index=2)
        self.assertEqual(errs, [], errs)
        records = []
        errs, _ = check_brief_batch(self._doc(), {}, None, records,
                                    known=known, entries=entries, batch_index=2)
        self.assertIn("brief_out_of_batch", {r["code"] for r in records})
        errs = check_brief_missing(entries, 2, meta=budget_meta())
        self.assertTrue(any("briefs-02.json" in e for e in errs), errs)
        self.assertEqual(check_brief_missing(entries, 1, meta=budget_meta()), [])

    def test_brief_missing_checkpoint_assigned_to_budget_batch(self):
        known, entries = self._fixture()
        records = []
        errs, _ = check_brief_batch({"briefs": []}, budget_meta(), None, records,
                                    known=known, entries=entries, batch_index=2)
        self.assertIn("brief_missing_checkpoint", {r["code"] for r in records})
        errs, _ = check_brief_batch({"briefs": []}, budget_meta(), None, records,
                                    known=known, entries=entries, batch_index=1)
        self.assertEqual(errs, [], errs)


class MentionLintPlanTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.chapters = Path(self.tmp.name) / "chapters"
        self.chapters.mkdir()
        for i in range(1, 9):
            (self.chapters / f"ch-{i:04d}.txt").write_text("甲修走来。\n", encoding="utf-8")
        self.ents = [{"id": "e_jia", "name": "甲修", "type": "character",
                      "aliases": [], "first_ch": 1}]
        self.known = EntityIndex.from_batches([("batch-01.json", {"entities": self.ents})])

    def tearDown(self):
        self.tmp.cleanup()

    def check(self, batch_index, meta):
        records = []
        doc = {"mentions": [{"entity": "e_jia", "match": "name", "coords": ["ch3:p1"]}]}
        errs, _ = check_mentions(doc, meta, self.chapters, records, known=self.known,
                                 entities=self.ents, batch_index=batch_index)
        return errs, {r["code"] for r in records}

    def test_mention_coords_follow_budget_range(self):
        errs, codes = self.check(2, budget_meta())
        self.assertEqual(errs, [], codes)
        errs, codes = self.check(1, budget_meta())
        self.assertIn("mention_out_of_batch", codes)
        _, codes = self.check(2, {})
        self.assertIn("mention_out_of_batch", codes)


class CatalogWindowPlanTest(unittest.TestCase):
    def test_window_reads_chunk_meta_from_book(self):
        with tempfile.TemporaryDirectory() as tmp:
            book = Path(tmp)
            (book / "chunk-meta.json").write_text(
                json.dumps(budget_meta(), ensure_ascii=False), encoding="utf-8")
            self.assertEqual(catalog._window("batch-02", book=book), (3, 4))
            self.assertIsNone(catalog._window("batch-09", book=book))
            self.assertEqual(catalog._window("batch-05", chapters="1-3", book=book),
                             (1, 3))
            self.assertEqual(catalog._window("batch-02"), (11, 20))

    def test_default_meta_keeps_fixed_window(self):
        with tempfile.TemporaryDirectory() as tmp:
            book = Path(tmp)
            meta = budget_meta()
            del meta["chunk_params"]
            (book / "chunk-meta.json").write_text(
                json.dumps(meta, ensure_ascii=False), encoding="utf-8")
            self.assertEqual(catalog._window("batch-02", book=book), (11, 20))


class AttrsRulesPlanTest(unittest.TestCase):
    def setUp(self):
        self.rules = {"canon": ["身份"], "transient": []}
        self.batches = [("batch-02.json", {
            "entities": [{"id": "e_a", "name": "甲", "first_ch": 3,
                          "attrs": {"身份": "弟子"}}]})]

    def test_derive_falls_back_to_budget_batch_range(self):
        snaps = derive_attrs_by_ch(self.batches, self.rules,
                                   lambda r: r.get("id"), budget_meta())
        self.assertEqual(snaps, {"e_a": {"3": {"身份": "弟子"}}})
        legacy = derive_attrs_by_ch(self.batches, self.rules, lambda r: r.get("id"))
        self.assertEqual(list(legacy["e_a"]), ["11"])

    def test_attach_passes_meta_to_derive(self):
        ents = [{"id": "e_a", "name": "甲", "attrs": {}}]
        n = attach_attrs_by_ch(ents, self.batches, self.rules,
                               {"e_a": "e_a"}, {"甲": "e_a"}, meta=budget_meta())
        self.assertEqual(n, 1)
        self.assertEqual(list(ents[0]["attrs_by_ch"]), ["3"])


class ProgressPlanTest(unittest.TestCase):
    def _merge(self, root):
        proc = subprocess.run([sys.executable, str(SCRIPTS / "merge.py"),
                               "--book", str(root)],
                              capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        return json.loads((root / "progress.json").read_text(encoding="utf-8"))

    def test_pending_batches_follow_budget_plan(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "out").mkdir()
            (root / "chapters").mkdir()
            (root / "chunk-meta.json").write_text(json.dumps({
                "source": "book.txt", "chapters_found": 8, "total_chars": 8000,
                "chapters": [{"ch": i, "words": 1000} for i in range(1, 9)],
                "chunk_params": {"batch_chars": 2000, "batch_chapters": 10},
            }, ensure_ascii=False), encoding="utf-8")
            for i in (1, 2):
                (root / "chapters" / f"ch-{i:04d}.txt").write_text(
                    "甲走。\n", encoding="utf-8")
            (root / "out" / "batch-01.json").write_text(json.dumps({
                "entities": [], "chapters": [
                    {"ch": i, "summary": "甲走。", "words": 1000} for i in (1, 2)],
            }, ensure_ascii=False), encoding="utf-8")
            rows = self._merge(root)
            pending = {r["batch"]: r["ch_range"] for r in rows if r["status"] == "pending"}
            self.assertEqual(pending, {"batch-02": [3, 4], "batch-03": [5, 6],
                                       "batch-04": [7, 8]})

    def test_pending_batches_align_with_skipped_chapter(self):
        # ch10 被 --min-chars 跳过：待抽行按章号公式与 chapters-batch 同号同段
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "out").mkdir()
            (root / "chapters").mkdir()
            chs = [c for c in range(1, 13) if c != 10]
            (root / "chunk-meta.json").write_text(json.dumps({
                "source": "book.txt", "chapters_found": 12, "total_chars": 11000,
                "chapters": [{"ch": c, "words": 1000} for c in chs],
            }, ensure_ascii=False), encoding="utf-8")
            done = [c for c in chs if c <= 9]
            for c in done:
                (root / "chapters" / f"ch-{c:04d}.txt").write_text("甲走。\n", encoding="utf-8")
            (root / "out" / "batch-01.json").write_text(json.dumps({
                "entities": [], "chapters": [
                    {"ch": c, "summary": "甲走。", "words": 1000} for c in done],
            }, ensure_ascii=False), encoding="utf-8")
            rows = self._merge(root)
            pending = {r["batch"]: r["ch_range"] for r in rows if r["status"] == "pending"}
            self.assertEqual(pending, {"batch-02": [11, 12]})


class EndToEndBudgetCliTest(unittest.TestCase):
    """4 章小书按 2 章一批（--batch-chars 2000）走完 lint_batch --all / catalog / merge。"""

    def test_budget_book_passes_full_cli_chain(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            src = tmp / "novel.txt"
            lines = []
            for i in range(1, 5):
                lines.extend([f"第{i}章 测试章{i}", "甲" * 1000])
            src.write_text("\n".join(lines), encoding="utf-8")
            book = tmp / "book"
            def run(script, *args):
                return subprocess.run(
                    [sys.executable, str(SCRIPTS / script), *map(str, args)],
                    capture_output=True, text=True, encoding="utf-8")
            proc = run("chunk.py", "--book", book, "--src", src, "--min-chars", "0",
                       "--batch-chars", "2000")
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            out = book / "out"
            out.mkdir()
            (out / "batch-01.json").write_text(json.dumps({
                "entities": [], "relations": [], "foreshadows": [], "realms": [],
                "places": [], "concepts": [],
                "chapters": [{"ch": i, "summary": "甲走。", "words": 1000}
                             for i in (1, 2)]}, ensure_ascii=False), encoding="utf-8")
            (out / "batch-02.json").write_text(json.dumps({
                "entities": [{"id": "e_late", "name": "乙修", "type": "character",
                              "first_ch": 3}],
                "relations": [], "foreshadows": [], "realms": [], "places": [],
                "concepts": [],
                "chapters": [{"ch": i, "summary": "甲走。", "words": 1000}
                             for i in (3, 4)]}, ensure_ascii=False), encoding="utf-8")
            (out / "briefs-02.json").write_text(json.dumps({
                "briefs": [{"entity": "e_late", "ch": 3, "window": [3, 3],
                            "summary": "乙修首次登场。"}]}, ensure_ascii=False),
                encoding="utf-8")
            proc = run("lint_batch.py", "--book", book, "--all", "--no-log", "--json")
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            data = json.loads(proc.stdout)
            self.assertEqual(data["summary"]["errors"], 0, data["errors"])
            proc = run("catalog.py", "--book", book, "--before", "batch-02", "--json")
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            proc = run("merge.py", "--book", book)
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            rows = json.loads((book / "progress.json").read_text(encoding="utf-8"))
            got = {r["batch"]: r["ch_range"] for r in rows}
            self.assertEqual(got, {"batch-01": [1, 2], "batch-02": [3, 4]})
            self.assertTrue((book / "atlas" / "entities.json").is_file())


if __name__ == "__main__":
    unittest.main()
