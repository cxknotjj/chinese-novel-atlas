"""实体段落提及索引（out/mentions-NN.json → entity_mentions 可选域）契约测试。

测试数据全部使用虚构的甲修 / 乙修 / 甲盟等名字，不写小说专有名词。
断言以错误码与数据结构为准，不锁中文文案。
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

from novel_atlas.lint import check_mentions  # noqa: E402
from novel_atlas.names import entity_id  # noqa: E402
from novel_atlas.refs import EntityIndex  # noqa: E402
from novel_atlas.store import (OPTIONAL_SLICES, SLICES, check_atlas,  # noqa: E402
                               load_atlas, read_slice, write_atlas)


def run_cli(script, *args):
    return subprocess.run([sys.executable, str(SCRIPTS / script), *args],
                          capture_output=True, text=True, encoding="utf-8")


def make_entities():
    return [
        {"id": "e_jia", "name": "甲修", "type": "character", "aliases": ["阿甲", "大汉"],
         "first_ch": 1, "desc": "甲盟弟子"},
        {"id": "e_yi", "name": "乙修", "type": "character", "aliases": [], "first_ch": 2,
         "desc": "甲盟客卿"},
        {"id": "e_org", "name": "甲盟", "type": "org", "aliases": [], "first_ch": 1,
         "desc": "甲盟"},
    ]


def make_mention_doc():
    return {"mentions": [
        {"entity": "e_jia", "match": "name", "confidence": "high", "coords": ["ch1:p1"]},
        {"entity": "甲修", "match": "alias", "coords": ["ch1:p2"]},
        {"entity": "e_jia", "match": "title", "confidence": "medium",
         "evidence": [{"coordinate": "ch1:p4", "quote": "他看向远处"}]},
    ]}


def write_chapters(book: Path, n: int = 30):
    (book / "chapters").mkdir(parents=True, exist_ok=True)
    for ch in range(1, n + 1):
        lines = [
            "甲修走进甲盟山门。",
            "阿甲点头不语。",
            "大汉走了过来。",
            "他看向远处。",
        ]
        if ch == 2:
            lines[0] = "乙先生也来了。"
        if ch == 21:
            lines[0] = "乙先生重新现身。"
        if ch == 11:
            lines = ["甲修与乙修在山道交手。", "乙修退了半步。", "众人围观。", "无人出声。"]
        (book / "chapters" / f"ch-{ch:04d}.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (book / "chunk-meta.json").write_text(json.dumps({
        "source": "虚构.txt", "chapters_found": n,
        "chapters": [{"ch": i} for i in range(1, n + 1)],
    }, ensure_ascii=False), encoding="utf-8")


def write_main_batches(book: Path):
    out = book / "out"
    out.mkdir(parents=True, exist_ok=True)
    ents = make_entities()
    b1 = {
        "entities": ents, "relations": [], "foreshadows": [], "realms": [],
        "places": [], "concepts": [],
        "chapters": [{"ch": i, "summary": "甲盟日常"} for i in range(1, 11)],
    }
    b2 = {
        "entities": [
            {"id": "e_late", "name": "丙修", "type": "character", "aliases": ["乙先生"],
             "first_ch": 21},
        ],
        "relations": [], "foreshadows": [], "realms": [], "places": [], "concepts": [],
        "chapters": [{"ch": i, "summary": "后续章节"} for i in range(21, 31)],
    }
    (out / "batch-01.json").write_text(json.dumps(b1, ensure_ascii=False), encoding="utf-8")
    (out / "batch-03.json").write_text(json.dumps(b2, ensure_ascii=False), encoding="utf-8")
    return [( "batch-01.json", b1), ("batch-03.json", b2)]


class MentionLintTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.book = Path(self.tmp.name)
        write_chapters(self.book)
        self.batches = write_main_batches(self.book)
        self.known = EntityIndex.from_batches(self.batches)
        self.meta = {"chapters_found": 30}
        self.chars = self.book / "chapters"

    def tearDown(self):
        self.tmp.cleanup()

    def check(self, doc, *, batch_index=1, entities=None):
        records = []
        ents = entities if entities is not None else make_entities()
        errs, warns = check_mentions(doc, self.meta, self.chars, records,
                                     known=self.known, entities=ents,
                                     batch_index=batch_index)
        codes = {r["code"] for r in records if r["level"] == "error"}
        return errs, warns, codes, records

    def test_valid_mentions_pass(self):
        errs, warns, codes, _ = self.check(make_mention_doc())
        self.assertEqual(errs, [], f"unexpected errors: {errs}; codes={codes}")

    def test_bare_chapter_coord_rejected(self):
        doc = {"mentions": [{"entity": "e_jia", "match": "name", "coords": ["ch1"]}]}
        _, _, codes, _ = self.check(doc)
        self.assertIn("mention_coord_invalid", codes)

    def test_para_out_of_range_rejected(self):
        doc = {"mentions": [{"entity": "e_jia", "match": "name", "coords": ["ch1:p99"]}]}
        _, _, codes, _ = self.check(doc)
        self.assertIn("evidence_para_out_of_range", codes)

    def test_coord_outside_batch_range_rejected(self):
        doc = {"mentions": [{"entity": "e_jia", "match": "name", "coords": ["ch11:p1"]}]}
        _, _, codes, _ = self.check(doc, batch_index=1)
        self.assertIn("mention_out_of_batch", codes)

    def test_quote_must_match_pointed_paragraph(self):
        doc = {"mentions": [{"entity": "e_jia", "match": "title",
                             "evidence": [{"coordinate": "ch1:p1", "quote": "他看向远处"}]}]}
        _, _, codes, _ = self.check(doc)
        self.assertIn("mention_quote_mismatch", codes)

    def test_quote_from_other_chapter_rejected(self):
        doc = {"mentions": [{"entity": "e_jia", "match": "title",
                             "evidence": [{"coordinate": "ch1:p1", "quote": "完全不在原文的话"}]}]}
        _, _, codes, _ = self.check(doc)
        self.assertIn("mention_quote_mismatch", codes)

    def test_name_match_requires_name_or_alias_in_para(self):
        doc = {"mentions": [{"entity": "e_jia", "match": "name", "coords": ["ch1:p4"]}]}
        _, _, codes, _ = self.check(doc)
        self.assertIn("mention_text_missing", codes)

    def test_generic_alias_cannot_be_match_alias(self):
        # ch1:p3 是「大汉走了过来。」；「大汉」在实体 aliases 里但属于泛称
        doc = {"mentions": [{"entity": "e_jia", "match": "alias", "coords": ["ch1:p3"]}]}
        _, _, codes, _ = self.check(doc)
        self.assertIn("mention_generic_alias", codes)

    def test_alias_must_be_active_by_this_batch(self):
        # 「乙先生」只在 batch-03（第 21–30 章）的实体别名里登记：
        # 1) batch-01 里 ch1:p1 改为含「乙先生」，且 entities 只传截至 batch-01 的实体 → 不激活，拒绝；
        # 2) batch-03 里 ch21:p1 含「乙先生」，entities 传截至 batch-03 的实体 → 放行。
        p1 = self.book / "chapters" / "ch-0001.txt"
        p1.write_text("乙先生在此。\n阿甲点头不语。\n大汉走了过来。\n他看向远处。\n", encoding="utf-8")
        doc1 = {"mentions": [{"entity": "e_late", "match": "alias", "coords": ["ch1:p1"]}]}
        _, _, codes1, _ = self.check(doc1, batch_index=1, entities=make_entities())
        self.assertIn("mention_text_missing", codes1)

        doc3 = {"mentions": [{"entity": "e_late", "match": "alias", "coords": ["ch21:p1"]}]}
        ents_upto3 = make_entities() + [self.batches[1][1]["entities"][0]]
        _, _, codes3, _ = self.check(doc3, batch_index=3, entities=ents_upto3)
        self.assertNotIn("mention_text_missing", codes3)

    def test_disguise_requires_evidence(self):
        doc = {"mentions": [{"entity": "e_jia", "match": "disguise", "coords": ["ch1:p1"]}]}
        _, _, codes, _ = self.check(doc)
        self.assertIn("mention_evidence_required", codes)

    def test_unknown_entity_ref_rejected(self):
        doc = {"mentions": [{"entity": "e_missing", "match": "name", "coords": ["ch1:p1"]}]}
        _, _, codes, _ = self.check(doc)
        self.assertIn("mention_entity_unknown", codes)

    def test_non_character_mention_rejected(self):
        doc = {"mentions": [{"entity": "e_org", "match": "name", "coords": ["ch1:p1"]}]}
        _, _, codes, _ = self.check(doc)
        self.assertIn("mention_entity_not_character", codes)

    def test_invalid_enums_rejected(self):
        doc = {"mentions": [
            {"entity": "e_jia", "match": "nickname", "coords": ["ch1:p1"]},
            {"entity": "e_jia", "match": "name", "confidence": "sure", "coords": ["ch1:p1"]},
        ]}
        _, _, codes, _ = self.check(doc)
        self.assertIn("mention_match_invalid", codes)
        self.assertIn("mention_confidence_invalid", codes)

    def test_empty_mention_list_rejected(self):
        _, _, codes, _ = self.check({"mentions": [{"entity": "e_jia", "match": "name", "coords": []}]})
        self.assertIn("mention_evidence_required", codes)

    def test_idless_batch_entity_resolves_by_name_and_derived_id(self):
        ents = [{"id": None, "name": "甲修", "type": "character",
                 "aliases": [], "first_ch": 1}]
        batches = [("batch-01.json", {"entities": ents})]
        known = EntityIndex.from_batches(batches)
        doc = {"mentions": [
            {"entity": "甲修", "match": "name", "coords": ["ch1:p1"]},
            {"entity": entity_id("甲修", "character"), "match": "name",
             "coords": ["ch1:p1"]},
        ]}
        records = []
        errs, _ = check_mentions(doc, {"chapters_found": 30}, self.book / "chapters",
                                 records, known=known, entities=ents, batch_index=1)
        codes = {r["code"] for r in records if r["level"] == "error"}
        self.assertEqual(errs, [], f"unexpected errors: {errs}; codes={codes}")


class MentionCliAndMergeTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.book = Path(self.tmp.name) / "book"
        self.book.mkdir()
        write_chapters(self.book, 30)
        write_main_batches(self.book)
        (self.book / "out" / "mentions-01.json").write_text(
            json.dumps(make_mention_doc(), ensure_ascii=False), encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def test_lint_batch_supports_mentions_file_and_all(self):
        r = run_cli("lint_batch.py", "--book", str(self.book), "--batch", "mentions-01", "--json", "--no-log")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        doc = json.loads(r.stdout)
        self.assertTrue(doc["ok"])

        # --all 也检查提及文件：塞入一条坏提及应被 --all 抓出
        bad = make_mention_doc()
        bad["mentions"].append({"entity": "e_jia", "match": "name", "coords": ["ch1:p4"]})
        (self.book / "out" / "mentions-01.json").write_text(json.dumps(bad, ensure_ascii=False), encoding="utf-8")
        r2 = run_cli("lint_batch.py", "--book", str(self.book), "--all", "--json", "--no-log")
        self.assertEqual(r2.returncode, 1, r2.stdout + r2.stderr)
        self.assertFalse(json.loads(r2.stdout)["ok"])

    def test_optional_slices_registered_and_absent_by_default(self):
        for name in ("entity_mentions", "entity_briefs"):
            self.assertIn(name, SLICES)
            self.assertIn(name, OPTIONAL_SLICES)
        plain = {"meta": {"title": "虚构书"}, "entities": [], "chapters": []}
        write_atlas(self.book, plain)
        manifest = json.loads((self.book / "atlas" / "manifest.json").read_text(encoding="utf-8"))
        self.assertNotIn("entity_mentions", manifest["slices"])
        self.assertNotIn("entity_briefs", manifest["slices"])
        self.assertEqual(read_slice(self.book, "entity_briefs"), [])
        self.assertEqual(read_slice(self.book, "entity_mentions"), [])

    def test_merge_builds_entity_mentions_and_preserves_on_remerge_with_briefs(self):
        r = run_cli("merge.py", "--book", str(self.book), "--json")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(check_atlas(self.book), [])
        em = read_slice(self.book, "entity_mentions")
        rows = {row["entity"]: row for row in em}
        self.assertIn("e_jia", rows)
        coords = {c for it in rows["e_jia"]["items"] for c in it["coords"]}
        self.assertEqual(coords, {"ch1:p1", "ch1:p2", "ch1:p4"})
        for it in rows["e_jia"]["items"]:
            self.assertNotIn("quote", it)
            self.assertIn("match", it)
        meta = read_slice(self.book, "meta")
        self.assertEqual(meta.get("entity_mention_batches"), [1])

    def test_merge_blocks_on_bad_mention_and_keeps_old_atlas(self):
        r1 = run_cli("merge.py", "--book", str(self.book), "--json")
        self.assertEqual(r1.returncode, 0, r1.stdout + r1.stderr)
        old_manifest = (self.book / "atlas" / "manifest.json").read_bytes()
        bad = make_mention_doc()
        bad["mentions"][0]["coords"] = ["ch1:p999"]
        (self.book / "out" / "mentions-01.json").write_text(json.dumps(bad, ensure_ascii=False), encoding="utf-8")
        r2 = run_cli("merge.py", "--book", str(self.book), "--json")
        self.assertEqual(r2.returncode, 1, r2.stdout + r2.stderr)
        self.assertEqual((self.book / "atlas" / "manifest.json").read_bytes(), old_manifest)

    def test_idless_entity_mentions_lint_and_merge(self):
        book = Path(self.tmp.name) / "idless"
        book.mkdir()
        write_chapters(book, 30)
        out = book / "out"
        out.mkdir()
        b1 = {
            "entities": [{"id": None, "name": "甲修", "type": "character",
                          "aliases": [], "first_ch": 1}],
            "relations": [], "foreshadows": [], "realms": [], "places": [], "concepts": [],
            "chapters": [{"ch": i, "summary": "甲修走进山门"}
                         for i in range(1, 11)],
        }
        (out / "batch-01.json").write_text(json.dumps(b1, ensure_ascii=False), encoding="utf-8")
        derived = entity_id("甲修", "character")
        (out / "briefs-01.json").write_text(json.dumps({"briefs": [
            {"entity": derived, "ch": 1, "window": [1, 1], "summary": "甲修初登场"},
        ]}, ensure_ascii=False), encoding="utf-8")
        (out / "mentions-01.json").write_text(json.dumps({"mentions": [
            {"entity": "甲修", "match": "name", "coords": ["ch1:p1"]},
            {"entity": derived, "match": "name", "coords": ["ch1:p1"]},
        ]}, ensure_ascii=False), encoding="utf-8")
        r = run_cli("lint_batch.py", "--book", str(book), "--batch", "mentions-01",
                    "--json", "--no-log")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue(json.loads(r.stdout)["ok"])
        r2 = run_cli("merge.py", "--book", str(book), "--json")
        self.assertEqual(r2.returncode, 0, r2.stdout + r2.stderr)
        em = read_slice(book, "entity_mentions")
        self.assertEqual([row["entity"] for row in em], [derived])
        self.assertEqual({c for it in em[0]["items"] for c in it["coords"]}, {"ch1:p1"})


if __name__ == "__main__":
    unittest.main()
