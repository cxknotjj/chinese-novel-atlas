"""分析期首现简介：out/briefs-NN.json 校验、merge 汇总与三类域投影。"""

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

from novel_atlas.brief_batches import collect_brief_entries  # noqa: E402
from novel_atlas.briefs import build_pack, validate_checkpoints  # noqa: E402
from novel_atlas.cutoff import filter_data  # noqa: E402
from novel_atlas.lint import check, check_brief_batch  # noqa: E402
from novel_atlas.names import entity_id, place_id  # noqa: E402
from novel_atlas.refs import EntityIndex  # noqa: E402
from novel_atlas.store import ALL_DOMAINS, load_atlas, write_atlas  # noqa: E402


def run_cli(script, *args):
    return subprocess.run([sys.executable, str(SCRIPTS / script), *args],
                          capture_output=True, text=True, encoding="utf-8")


def fixture_batch():
    return {
        "entities": [{"id": "e_jia", "name": "甲修", "type": "character",
                      "group": "甲盟", "aliases": [], "first_ch": 1}],
        "places": [{"id": "p_shan", "name": "甲山", "parent": None, "level": 1,
                    "branch": "continent", "first_ch": 2}],
        "concepts": [{"id": "c_gong", "kind": "technique", "name": "甲功",
                      "first_ch": 3}],
        "relations": [], "chapters": [], "foreshadows": [], "realms": [],
    }


def fixture_index():
    pairs = [("batch-01.json", fixture_batch())]
    return (EntityIndex.from_batches(pairs, include_domains=True),
            collect_brief_entries(pairs, upto=1))


def brief(entity, ch, **kw):
    item = {"entity": entity, "ch": ch, "window": [ch, ch],
            "summary": "初登场时的客观短介", "coords": [f"ch{ch}:p1"]}
    item.update(kw)
    return item


class BriefBatchLintTest(unittest.TestCase):
    def check_doc(self, doc, batch_index=1):
        known, entries = fixture_index()
        records = []
        errs, warns = check_brief_batch(doc, {}, None, records,
                                        known=known, entries=entries,
                                        batch_index=batch_index)
        codes = {r["code"] for r in records}
        return errs, warns, codes

    def test_three_domains_accepted_by_id_or_name(self):
        errs, warns, codes = self.check_doc({"briefs": [
            brief("e_jia", 1),
            brief("甲山", 2),
            brief("c_gong", 3),
        ]})
        self.assertEqual((errs, warns), ([], []))
        self.assertEqual(codes, set())

    def test_domain_qualified_refs_disambiguate_same_name_org_and_place(self):
        batch = {
            "entities": [{"name": "青岚宗", "type": "org", "group": "甲盟", "first_ch": 1}],
            "places": [{"name": "青岚宗", "parent": None, "level": 1,
                        "branch": "continent", "first_ch": 1}],
            "concepts": [],
        }
        pairs = [("batch-01.json", batch)]
        known = EntityIndex.from_batches(pairs, include_domains=True)
        entries = collect_brief_entries(pairs, upto=1)
        records = []
        errs, warns = check_brief_batch(
            {"briefs": [brief("entity:青岚宗", 1), brief("place:青岚宗", 1)]},
            {}, None, records, known=known, entries=entries, batch_index=1)
        self.assertEqual(errs, [], errs)
        self.assertEqual(warns, [])
        records2 = []
        errs2, _ = check_brief_batch(
            {"briefs": [brief("青岚宗", 1)]}, {}, None, records2,
            known=known, entries=entries, batch_index=1)
        self.assertTrue(errs2)
        self.assertIn("brief_entity_unknown", {r["code"] for r in records2})
        self.assertIn("entity:", " ".join(errs2))

    def test_validation_error_codes(self):
        cases = [
            ({"briefs": [brief("e_jia", 1, window=[1, 2])]}, "brief_window_invalid"),
            ({"briefs": [brief("e_jia", 4)]}, "brief_not_first_ch"),
            ({"briefs": [dict(brief("e_jia", 1), entity="不存在")]}, "brief_entity_unknown"),
            ({"briefs": [brief("e_jia", 1, summary="后" * 101)]}, "brief_summary_too_long"),
            ({"briefs": [brief("e_jia", 1, summary="甲修最终成为长老")]}, "brief_spoiler_text"),
            ({"briefs": [brief("e_jia", 1, coords=["ch2:p1"])]}, "brief_future_coord"),
            ({"briefs": [brief("e_jia", 1, coords=["bad"])]}, "brief_coord_invalid"),
            ({"briefs": [brief("e_jia", 1), brief("e_jia", 1)]}, "brief_duplicate_checkpoint"),
            ({"briefs": [brief("e_jia", 1, desc="不应写")]}, "brief_extra_fields"),
            ({"briefs": [{"entity": "e_jia", "ch": 1, "window": [1, 1]}]},
             "brief_missing_field"),
            ({"briefs": "not-a-list"}, "brief_batch_invalid"),
            ({"briefs": [brief("e_jia", 1, coords="ch1:p1")]}, "brief_invalid_field"),
        ]
        for doc, code in cases:
            with self.subTest(code=code):
                _, _, codes = self.check_doc(doc)
                self.assertIn(code, codes)

    def test_batch_range_and_future_entry_checks(self):
        _, _, codes = self.check_doc({"briefs": [brief("e_jia", 1)]}, batch_index=2)
        self.assertIn("brief_out_of_batch", codes)
        # 条目来自本批之后：brief-01 不能替 first_ch 不在本批章段的条目写首现简介
        batches = [("batch-01.json", fixture_batch()),
                   ("batch-02.json", {"entities": [
                       {"id": "e_late", "name": "乙修", "type": "character",
                        "first_ch": 12}]})]
        known = EntityIndex.from_batches(batches, include_domains=True)
        records = []
        errs, _ = check_brief_batch(
            {"briefs": [brief("e_late", 12, window=[12, 12])]}, {}, None, records,
            known=known, entries=collect_brief_entries(batches), batch_index=1)
        self.assertTrue(errs)
        codes = {r["code"] for r in records}
        self.assertIn("brief_out_of_batch", codes)
        self.assertIn("brief_missing_checkpoint", codes)

    def test_late_recorded_entry_can_get_brief_in_first_ch_batch(self):
        # 老书常见：条目在后面的批次才写进批次文件，但 first_ch 在更早章段
        batches = [("batch-01.json", {"entities": [], "places": [], "concepts": []}),
                   ("batch-02.json", {"entities": [
                       {"id": "e_late", "name": "乙修", "type": "character",
                        "first_ch": 5}]})]
        known = EntityIndex.from_batches(batches, include_domains=True)
        entries = collect_brief_entries(batches)
        records = []
        errs, _ = check_brief_batch(
            {"briefs": [brief("e_late", 5, window=[5, 5])]}, {}, None, records,
            known=known, entries=entries, batch_index=1)
        self.assertEqual(errs, [], errs)
        self.assertEqual(records, [])

    def test_missing_checkpoints_reported(self):
        _, _, codes = self.check_doc({"briefs": [brief("e_jia", 1)]})
        self.assertIn("brief_missing_checkpoint", codes)
        errs, warns, _ = self.check_doc({"briefs": [brief("e_jia", 1)]})
        self.assertTrue(any("甲山" in e and "c_gong" in e for e in errs), errs)

    def test_no_targets_no_missing_error(self):
        # batch_index=2（11–20 章）没有 first_ch 落在该段的条目
        _, _, codes = self.check_doc({"briefs": []}, batch_index=2)
        self.assertEqual(codes, set())

    def test_missing_brief_file_reports_error(self):
        from novel_atlas.lint import check_brief_missing
        _, entries = fixture_index()
        records = []
        errs = check_brief_missing(entries, 1, records)
        self.assertTrue(any("briefs-01.json 不存在" in e for e in errs), errs)
        self.assertIn("brief_missing_checkpoint", {r["code"] for r in records})
        self.assertEqual(check_brief_missing(entries, 2), [])

    def test_batch_desc_residual_warns(self):
        batch = fixture_batch()
        batch["entities"][0]["desc"] = "旧全书简介"
        batch["places"][0]["desc"] = "旧地点简介"
        batch["concepts"][0]["desc"] = "旧概念简介"
        records = []
        errs, warns = check(batch, {}, None, records)
        codes = {r["code"] for r in records}
        self.assertEqual(errs, [])
        self.assertEqual(codes, {"batch_desc_residual"})
        self.assertEqual(len(warns), 3)


class ThreeDomainCheckpointTest(unittest.TestCase):
    def make_data(self):
        return {
            "entities": [{"id": "e_jia", "name": "甲修", "type": "character", "first_ch": 1}],
            "places": [{"id": "p_shan", "name": "甲山", "first_ch": 2}],
            "concepts": [{"id": "c_gong", "name": "甲功", "first_ch": 3},
                         {"id": "c_dup", "name": "甲修", "first_ch": 3}],
        }

    def test_checkpoint_resolves_three_domains_and_rejects_ambiguity(self):
        data = self.make_data()
        data["concepts"] = [c for c in data["concepts"] if c["id"] != "c_dup"]
        items = [
            {"entity": "甲修", "ch": 10, "window": [1, 10], "summary": "甲修概要"},
            {"entity": "甲山", "ch": 20, "window": [11, 20], "summary": "甲山概要"},
            {"entity": "c_gong", "ch": 30, "window": [21, 30], "summary": "甲功概要"},
        ]
        norm, problems = validate_checkpoints(data, None, items)
        self.assertEqual(problems, [])
        self.assertEqual([c["entity"] for c in norm], ["c_gong", "e_jia", "p_shan"])

        # 同名同时落在实体与概念：不猜，报无法解析
        data["concepts"].append({"id": "c_dup", "name": "甲修", "first_ch": 3})
        _, problems2 = validate_checkpoints(
            data, None, [{"entity": "甲修", "ch": 10, "window": [1, 10], "summary": "歧义"}])
        self.assertIn("brief_entity_unknown", {p["code"] for p in problems2})

    def test_apply_mode_rejects_first_checkpoint(self):
        data = self.make_data()
        # 校验器默认允许（分析期入口）：单章窗口对齐且合法
        norm, problems = validate_checkpoints(
            data, None, [{"entity": "e_jia", "ch": 1, "window": [1, 1], "summary": "首现"}])
        self.assertEqual(problems, [])
        self.assertEqual(norm[0]["window"], [1, 1])
        # 后置可选入口禁止单章首现检查点
        _, problems2 = validate_checkpoints(
            data, None,
            [{"entity": "e_jia", "ch": 1, "window": [1, 1], "summary": "首现"}],
            allow_first_checkpoint=False)
        self.assertIn("brief_first_checkpoint_reserved", {p["code"] for p in problems2})

    def test_build_pack_refuses_single_chapter_first_checkpoint(self):
        data = self.make_data()
        data["chapters"] = [{"ch": i, "summary": f"第{i}章"} for i in range(1, 31)]
        data["entity_briefs"] = []
        with self.assertRaises(ValueError) as ctx:
            build_pack(data, None, "e_jia", 1, window=1)
        self.assertIn("首现检查点", str(ctx.exception))


def write_book(root: Path, *, with_briefs: bool, residual_desc: bool = True):
    out = root / "out"
    out.mkdir(parents=True)
    (root / "chunk-meta.json").write_text(json.dumps({
        "source": "测试.txt", "chapters_found": 20, "total_chars": 2000,
        "chapters": [{"ch": i, "words": 100} for i in range(1, 21)],
    }, ensure_ascii=False), encoding="utf-8")
    batch = {
        "entities": [{"id": "e_jia", "name": "甲修", "type": "character",
                      "group": "甲盟", "aliases": [], "first_ch": 1}],
        "places": [{"id": "p_shan", "name": "甲山", "parent": None, "level": 1,
                    "branch": "continent", "first_ch": 2}],
        "concepts": [{"id": "c_gong", "kind": "technique", "name": "甲功",
                      "first_ch": 3}],
        "relations": [], "foreshadows": [], "realms": [],
        "chapters": [{"ch": i, "title": f"第{i}章", "words": 100,
                      "summary": f"第{i}章摘要", "hook": "", "hook_type": "悬念",
                      "emotion": "平", "tension": 0.4,
                      "new_entities": [], "new_foreshadows": [], "battles": []}
                     for i in range(1, 11)],
    }
    if residual_desc:
        batch["entities"][0]["desc"] = "旧全书简介"
        batch["places"][0]["desc"] = "旧地点简介"
        batch["concepts"][0]["desc"] = "旧概念简介"
    (out / "batch-01.json").write_text(json.dumps(batch, ensure_ascii=False),
                                       encoding="utf-8")
    if with_briefs:
        (out / "briefs-01.json").write_text(json.dumps({"briefs": [
            brief("e_jia", 1, summary="初登场：甲修在山村练剑"),
            brief("甲山", 2, summary="初登场：甲山是村庄后的山脉"),
            brief("c_gong", 3, summary="初登场：甲功是修炼功法"),
        ]}, ensure_ascii=False), encoding="utf-8")


def write_same_name_book(root: Path):
    out = root / "out"
    out.mkdir(parents=True)
    (root / "chunk-meta.json").write_text(json.dumps({
        "source": "测试.txt", "chapters_found": 20, "total_chars": 2000,
        "chapters": [{"ch": i, "words": 100} for i in range(1, 21)],
    }, ensure_ascii=False), encoding="utf-8")
    batch = {
        "entities": [{"id": None, "name": "青岚宗", "type": "org",
                      "group": "甲盟", "aliases": [], "first_ch": 1}],
        "places": [{"name": "青岚宗", "parent": None, "level": 1,
                    "branch": "continent", "first_ch": 1}],
        "concepts": [], "relations": [], "foreshadows": [], "realms": [],
        "chapters": [{"ch": i, "title": f"第{i}章", "words": 100,
                      "summary": f"第{i}章摘要", "hook": "", "hook_type": "悬念",
                      "emotion": "平", "tension": 0.4,
                      "new_entities": [], "new_foreshadows": [], "battles": []}
                     for i in range(1, 11)],
    }
    (out / "batch-01.json").write_text(json.dumps(batch, ensure_ascii=False),
                                       encoding="utf-8")
    (out / "briefs-01.json").write_text(json.dumps({"briefs": [
        brief("entity:青岚宗", 1, summary="初登场：青岚宗是本地宗门"),
        brief("place:青岚宗", 1, summary="初登场：青岚宗坐落于山下"),
    ]}, ensure_ascii=False), encoding="utf-8")


class AnalysisBriefMergeTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_merge_collects_briefs_writes_root_and_projects_three_domains(self):
        book = self.root / "book"
        book.mkdir()
        write_book(book, with_briefs=True)
        # 书根已有 profile 与地点检查点：merge 应保留 profile 和旧检查点
        (book / "entity_briefs.json").write_text(json.dumps([
            {"entity": "e_jia", "desc": "完整版甲修介绍"},
            {"entity": "p_shan", "ch": 10, "window": [1, 10],
             "summary": "旧地点概要", "coords": []},
        ], ensure_ascii=False), encoding="utf-8")

        r = run_cli("merge.py", "--book", str(book), "--json")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        root = json.loads((book / "entity_briefs.json").read_text(encoding="utf-8"))
        checkpoints = [x for x in root if "summary" in x]
        profiles = [x for x in root if "desc" in x]
        self.assertEqual(profiles, [{"entity": "e_jia", "desc": "完整版甲修介绍"}])
        self.assertEqual(
            [(c["entity"], c["ch"]) for c in checkpoints],
            [("c_gong", 3), ("e_jia", 1), ("p_shan", 2), ("p_shan", 10)])

        data = load_atlas(book, ALL_DOMAINS)
        self.assertEqual(len([x for x in data["entity_briefs"] if "ch" in x]), 4)
        self.assertIn({"entity": "e_jia", "desc": "完整版甲修介绍"}, data["entity_briefs"])
        # 分析期残留 desc 被清理；profile 覆盖实体完整版 desc
        ent = next(e for e in data["entities"] if e["id"] == "e_jia")
        place = next(p for p in data["places"] if p["id"] == "p_shan")
        concept = next(c for c in data["concepts"] if c["id"] == "c_gong")
        self.assertEqual(ent.get("desc"), "完整版甲修介绍")
        self.assertFalse(place.get("desc"))
        self.assertFalse(concept.get("desc"))

        p1 = filter_data(data, 1)
        jia1 = next(e for e in p1["entities"] if e["id"] == "e_jia")
        self.assertEqual(jia1["desc"], "初登场：甲修在山村练剑")
        self.assertEqual(jia1["_text_safety"]["desc"], "safe")
        p2 = filter_data(data, 2)
        shan2 = next(p for p in p2["places"] if p["id"] == "p_shan")
        self.assertEqual(shan2["desc"], "初登场：甲山是村庄后的山脉")
        self.assertEqual(shan2["_text_safety"]["desc"], "safe")
        p3 = filter_data(data, 3)
        gong3 = next(c for c in p3["concepts"] if c["id"] == "c_gong")
        self.assertEqual(gong3["desc"], "初登场：甲功是修炼功法")
        self.assertEqual(gong3["_text_safety"]["desc"], "safe")
        p15 = filter_data(data, 15)
        shan15 = next(p for p in p15["places"] if p["id"] == "p_shan")
        self.assertEqual(shan15["desc"], "旧地点概要")

        # brief.py show 支持三类域名称解析与按进度取检查点
        r_show = run_cli("brief.py", "--book", str(book), "show", "--entity", "甲山",
                         "--cutoff", "20", "--json")
        self.assertEqual(r_show.returncode, 0, r_show.stdout + r_show.stderr)
        shown = json.loads(r_show.stdout)
        self.assertEqual(shown["entity"], "p_shan")
        self.assertEqual(shown["summary"], "旧地点概要")

    def test_legacy_book_without_briefs_keeps_desc_unchanged(self):
        book = self.root / "legacy"
        book.mkdir()
        write_book(book, with_briefs=False)
        r = run_cli("merge.py", "--book", str(book), "--json")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        data = load_atlas(book, ALL_DOMAINS)
        self.assertNotIn("entity_briefs", data)
        self.assertFalse((book / "entity_briefs.json").exists())
        self.assertEqual(next(e for e in data["entities"] if e["id"] == "e_jia")["desc"],
                         "旧全书简介")
        self.assertEqual(next(p for p in data["places"] if p["id"] == "p_shan")["desc"],
                         "旧地点简介")
        self.assertEqual(next(c for c in data["concepts"] if c["id"] == "c_gong")["desc"],
                         "旧概念简介")
        projected = filter_data(data, 20)
        self.assertEqual(next(e for e in projected["entities"] if e["id"] == "e_jia")["desc"],
                         "旧全书简介")
        self.assertEqual(next(e for e in projected["entities"]
                              if e["id"] == "e_jia")["_text_safety"]["desc"], "unbounded")

    def test_merge_rejects_invalid_briefs_batch(self):
        book = self.root / "bad"
        book.mkdir()
        write_book(book, with_briefs=True)
        path = book / "out" / "briefs-01.json"
        doc = json.loads(path.read_text(encoding="utf-8"))
        doc["briefs"][0]["ch"] = 4
        doc["briefs"][0]["window"] = [4, 4]
        path.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
        r = run_cli("merge.py", "--book", str(book), "--json")
        self.assertEqual(r.returncode, 1)
        self.assertFalse((book / "atlas").exists())
        self.assertFalse((book / "entity_briefs.json").exists())

    def test_merge_accepts_domain_qualified_same_name_refs(self):
        book = self.root / "same"
        book.mkdir()
        write_same_name_book(book)
        r = run_cli("merge.py", "--book", str(book), "--json")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        data = load_atlas(book, ALL_DOMAINS)
        ids = {cp["entity"] for cp in data.get("entity_briefs") or []}
        self.assertEqual(ids, {entity_id("青岚宗", "org"), place_id("青岚宗")})

    def test_merge_error_message_uses_actual_brief_filename(self):
        book = self.root / "fname"
        book.mkdir()
        write_book(book, with_briefs=True)
        path = book / "out" / "briefs-01.json"
        doc = json.loads(path.read_text(encoding="utf-8"))
        doc["briefs"][0]["entity"] = "不存在"
        path.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
        r = run_cli("merge.py", "--book", str(book))
        out = r.stdout + r.stderr
        self.assertEqual(r.returncode, 1, out)
        self.assertIn("briefs-01.json", out)
        self.assertNotIn("briefs-1.json", out)

    def test_lint_batch_briefs_reports_missing_entry(self):
        book = self.root / "partial"
        book.mkdir()
        write_book(book, with_briefs=True)
        path = book / "out" / "briefs-01.json"
        doc = json.loads(path.read_text(encoding="utf-8"))
        doc["briefs"] = [x for x in doc["briefs"] if x["entity"] != "c_gong"]
        path.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
        r = run_cli("lint_batch.py", "--book", str(book), "--batch", "briefs-01", "--no-log")
        out = r.stdout + r.stderr
        self.assertEqual(r.returncode, 1, out)
        self.assertIn("缺少首现简介", out)
        self.assertIn("甲功", out)

    def test_lint_all_reports_missing_briefs_file(self):
        book = self.root / "nobriefs"
        book.mkdir()
        write_book(book, with_briefs=False, residual_desc=False)
        r = run_cli("lint_batch.py", "--book", str(book), "--all", "--no-log")
        out = r.stdout + r.stderr
        self.assertEqual(r.returncode, 1, out)
        self.assertIn("briefs-01.json 不存在", out)
        self.assertIn("3 条首现简介", out)

    def test_lint_all_legacy_book_without_briefs_passes(self):
        book = self.root / "legacy_lint"
        book.mkdir()
        write_book(book, with_briefs=False, residual_desc=True)
        r = run_cli("lint_batch.py", "--book", str(book), "--all", "--no-log")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_merge_rejects_missing_briefs_file(self):
        book = self.root / "missing"
        book.mkdir()
        write_book(book, with_briefs=False, residual_desc=False)
        r = run_cli("merge.py", "--book", str(book), "--json")
        out = r.stdout + r.stderr
        self.assertEqual(r.returncode, 1, out)
        self.assertIn("briefs-01.json", out)
        self.assertFalse((book / "atlas").exists())

    def test_validate_rejects_checkpoint_beyond_chapter_total(self):
        book = self.root / "range"
        book.mkdir()
        write_book(book, with_briefs=True)
        r = run_cli("merge.py", "--book", str(book), "--json")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        data = load_atlas(book, ALL_DOMAINS)
        data["entity_briefs"] = [{
            "entity": "e_jia", "ch": 30, "window": [1, 30],
            "summary": "超出全书章数的检查点", "coords": [],
        }]
        write_atlas(book, data)
        r2 = run_cli("validate.py", "--book", str(book), "--json")
        self.assertEqual(r2.returncode, 1, r2.stdout + r2.stderr)
        out = json.loads(r2.stdout)
        self.assertTrue(out["errors"])
        self.assertTrue(any("总章数" in e["message"] or "超过" in e["message"]
                            for e in out["errors"]), out["errors"])


if __name__ == "__main__":
    unittest.main()
