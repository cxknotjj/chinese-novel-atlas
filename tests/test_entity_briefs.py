"""brief.py 纯 50 章叙事概要：证据包、校验写回、按进度截断与 merge 持久化测试。

检查点只存 {entity, ch, window, summary, coords}，不含原文 quote / 事件 / 状态台账。
测试数据全部使用甲修 / 乙修 / 甲盟等虚构名。
"""

from __future__ import annotations

import copy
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

from novel_atlas.briefs import (apply_briefs, apply_profiles, build_pack,  # noqa: E402
                                build_profile_pack, important_target_ids,
                                validate_checkpoints, validate_profiles)
from novel_atlas.cutoff import filter_data  # noqa: E402
from novel_atlas.store import (ALL_DOMAINS, check_atlas, load_atlas,  # noqa: E402
                               read_slice, write_atlas)


def run_cli(script, *args):
    return subprocess.run([sys.executable, str(SCRIPTS / script), *args],
                          capture_output=True, text=True, encoding="utf-8")


FORBIDDEN_PACK_KEYS = {"desc", "attrs", "aliases", "last_ch", "attrs_by_ch",
                       "power_history", "relations", "battles"}
FORBIDDEN_SAVED_TOKENS = ("quote", "evidence", "events", "state", "citations")


def assert_no_forbidden_keys(testcase, obj, path="root"):
    if isinstance(obj, dict):
        for k, v in obj.items():
            testcase.assertNotIn(k, FORBIDDEN_PACK_KEYS, f"{path} 含禁喂字段 {k}")
            assert_no_forbidden_keys(testcase, v, f"{path}.{k}")
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            assert_no_forbidden_keys(testcase, v, f"{path}[{i}]")


def make_sample_data(max_ch=105):
    ents = [
        {"id": "e_jia", "name": "甲修", "type": "character", "group": "甲盟",
         "aliases": ["阿甲", "晚称"], "desc": "全书视角简介含后期身份", "last_ch": 300,
         "attrs": {"身份": "未来长老"}, "first_ch": 1,
         "power_history": [{"ch": 5, "realm": "r_jing", "stage": "初期"},
                           {"ch": 55, "realm": "r_jing", "stage": "中期"}]},
        {"id": "e_yi", "name": "乙修", "type": "character", "group": "甲盟",
         "aliases": [], "desc": "乙修简介", "first_ch": 3},
    ]
    rels = [{"s": "e_jia", "t": "e_yi", "type": "social", "label": "相识", "weight": 0.8,
             "first_ch": 6,
             "evidence": [{"coordinate": "ch6:p2", "quote": "乙修与甲修在村口交谈"},
                          {"coordinate": "ch95:p1", "quote": "未来关系证据"}]}]
    chs = []
    for i in range(1, max_ch + 1):
        b = [{"a": "e_jia", "b": "e_yi", "result": "胜", "note": "比试"}] if i in (12, 65) else []
        chs.append({"ch": i, "summary": f"第{i}章摘要", "battles": b})
    em = [
        {"entity": "e_jia", "items": [
            {"match": "name", "confidence": "high",
             "coords": ["ch1:p1", "ch3:p4", "ch5:p1", "ch6:p2", "ch8:p4", "ch12:p1",
                        "ch13:p4", "ch14:p4", "ch20:p1", "ch25:p4", "ch30:p4",
                        "ch33:p4", "ch36:p4", "ch49:p1",
                        "ch55:p1", "ch65:p1", "ch80:p1", "ch105:p1"]},
            {"match": "alias", "confidence": "high", "coords": ["ch55:p3", "ch58:p3"]},
        ]},
        {"entity": "e_yi", "items": [
            {"match": "name", "confidence": "high", "coords": ["ch6:p2"]},
        ]},
    ]
    return {
        "meta": {"schema_version": "2.0", "title": "虚构书", "author": "佚名", "genre": "仙侠",
                 "chars": 10000, "chapters": max_ch, "analyzed_at": "x", "model": "test",
                 "coverage": {"chapters_done": max_ch, "chapters_skipped": 0}},
        "volumes": [], "realms": [{"id": "r_jing", "name": "甲境", "first_ch": 1}],
        "families": [], "view_index": {}, "knowledge": [], "foreshadows": [],
        "places": [], "concepts": [], "spatial_relations": [],
        "entities": ents, "relations": rels, "chapters": chs,
        "entity_mentions": em, "entity_briefs": [],
    }


def para_line(i, p):
    if p == 1:
        return f"甲修在第{i}章练剑。"
    if p == 2:
        return "乙修与甲修在村口交谈。"
    if p == 3:
        return "阿甲望向远方山脊。"
    if p == 4:
        return "普通叙述。" * 25
    return f"第{i}章的普通段落，记录日常琐事。"


def write_chapter_files(chapters_dir: Path, max_ch: int):
    chapters_dir.mkdir(parents=True, exist_ok=True)
    for i in range(1, max_ch + 1):
        text = "\n".join(para_line(i, p) for p in range(1, 6)) + "\n"
        (chapters_dir / f"ch-{i:04d}.txt").write_text(text, encoding="utf-8")


def valid_checkpoint(ch=10, window=None, **overrides):
    w = list(window) if window is not None else [ch - 9, ch]
    item = {
        "entity": "e_jia",
        "ch": ch,
        "window": w,
        "summary": "这五十章甲修在甲盟山门修行并初识乙修",
        "coords": ["ch1:p1", "ch6:p2"],
    }
    item.update(overrides)
    return item


class PackAndValidateTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.book = Path(cls.tmp.name)
        cls.chars = cls.book / "chapters"
        write_chapter_files(cls.chars, 110)
        cls.data = make_sample_data(105)
        (cls.book / "chunk-meta.json").write_text(json.dumps({"chapters_found": 110}), encoding="utf-8")

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def codes(self, items, data=None):
        _, problems = validate_checkpoints(data or self.data, self.chars, items, chapters_total=110)
        return [p["code"] for p in problems], problems

    def test_pack_default_window_deterministic_and_no_structural_events(self):
        a = build_pack(self.data, self.chars, "甲修", 50)
        b = build_pack(self.data, self.chars, "甲修", 50)
        self.assertEqual(json.dumps(a, ensure_ascii=False), json.dumps(b, ensure_ascii=False))
        self.assertEqual(a["window"], [1, 50])
        self.assertTrue(a["is_checkpoint"])
        self.assertEqual(a["mode"], "full")
        self.assertIsNone(a["previous"])
        assert_no_forbidden_keys(self, a)
        coords = {p["coordinate"] for p in a["passages"]}
        self.assertIn("ch1:p1", coords)
        self.assertIn("ch49:p1", coords)
        self.assertNotIn("ch55:p1", coords)
        self.assertNotIn("ch105:p1", coords)
        for p in a["passages"]:
            self.assertLessEqual(p["ch"], 50)
            self.assertIn("p", p["coordinate"])
        self.assertEqual([c["ch"] for c in a["chapters"]], list(range(1, 51)))

    def test_pack_after_first_appearance_checkpoint_aligns_next_window(self):
        data = copy.deepcopy(self.data)
        data["entity_briefs"] = [{
            "entity": "e_jia", "ch": 1, "window": [1, 1],
            "summary": "初登场：甲修在甲洲山村练剑", "coords": ["ch1:p1"],
        }]
        p50 = build_pack(data, self.chars, "e_jia", 50)
        self.assertEqual(p50["window"], [1, 50])
        self.assertTrue(p50["is_checkpoint"])
        self.assertEqual(p50["previous"], {"ch": 1, "summary": "初登场：甲修在甲洲山村练剑"})

        data2 = copy.deepcopy(self.data)
        data2["entity_briefs"] = [{
            "entity": "e_yi", "ch": 3, "window": [3, 3],
            "summary": "初登场：乙修在村口", "coords": ["ch3:p1"],
        }]
        p50b = build_pack(data2, self.chars, "e_yi", 50)
        self.assertEqual(p50b["window"], [1, 50])
        self.assertTrue(p50b["is_checkpoint"])
        data2["entity_briefs"].append({
            "entity": "e_yi", "ch": 50, "window": [1, 50],
            "summary": "前五十章概要", "coords": ["ch6:p2"],
        })
        p100 = build_pack(data2, self.chars, "e_yi", 100)
        self.assertEqual(p100["window"], [51, 100])

    def test_pack_uses_previous_summary_and_tail_window(self):
        data = copy.deepcopy(self.data)
        data["entity_briefs"] = [dict(valid_checkpoint(50, [1, 50]), summary="前五十章概要")]
        p100 = build_pack(data, self.chars, "e_jia", 100)
        self.assertEqual(p100["window"], [51, 100])
        self.assertEqual(p100["previous"], {"ch": 50, "summary": "前五十章概要"})
        self.assertTrue(all(51 <= p["ch"] <= 100 for p in p100["passages"]))

        tail = build_pack(data, self.chars, "e_jia", 80)
        self.assertEqual(tail["window"], [51, 80])
        self.assertFalse(tail["is_checkpoint"])
        self.assertTrue(all(51 <= p["ch"] <= 80 for p in tail["passages"]))
        assert_no_forbidden_keys(self, p100)

    def test_pack_digest_budget_fallback(self):
        full = build_pack(self.data, self.chars, "e_jia", 50)
        budget = max(300, full["passage_chars"] // 3)
        dig = build_pack(self.data, self.chars, "e_jia", 50, budget_chars=budget)
        self.assertEqual(dig["mode"], "digest")
        self.assertGreater(dig["omitted_passages"], 0)
        self.assertLessEqual(dig["passage_chars"], max(budget, len(para_line(1, 1))))
        self.assertEqual([c["ch"] for c in dig["chapters"]],
                         [c["ch"] for c in full["chapters"]])

    def test_pack_rejects_bad_ref_or_bounds(self):
        with self.assertRaises(ValueError):
            build_pack(self.data, self.chars, "不存在的人", 50)
        with self.assertRaises(ValueError):
            build_pack(self.data, self.chars, "e_jia", 0)
        with self.assertRaises(ValueError):
            build_pack(self.data, self.chars, "e_jia", 50, window=0)

    def test_first_appearance_checkpoint_passes(self):
        norm, problems = validate_checkpoints(
            self.data, self.chars,
            [valid_checkpoint(1, [1, 1], summary="初登场：甲修在村里练剑", coords=["ch1:p1"])],
            chapters_total=110)
        self.assertEqual(problems, [], problems)
        self.assertEqual(norm[0]["window"], [1, 1])

    def test_valid_checkpoint_passes_and_normalizes_entity(self):
        norm, problems = validate_checkpoints(self.data, self.chars, [valid_checkpoint(10)],
                                              chapters_total=110)
        self.assertEqual(problems, [], problems)
        self.assertEqual(norm[0]["entity"], "e_jia")
        self.assertEqual(set(norm[0]), {"entity", "ch", "window", "summary", "coords"})

    def test_apply_rejects_quote_events_state_citations(self):
        for key, val in (
            ("events", [{"ch": 6, "kind": "other", "text": "事件", "evidence": []}]),
            ("state", [{"ch": 10, "label": "所在", "text": "甲盟"}]),
            ("citations", [{"coordinate": "ch1:p1", "quote": "甲修在第1章练剑"}]),
            ("mode", "full"),
            ("desc", "全书视角简介"),
        ):
            bad = valid_checkpoint(10, **{key: val})
            codes, _ = self.codes([bad])
            self.assertIn("brief_extra_fields", codes, key)

    def test_apply_rejects_future_and_invalid_coords(self):
        bad = valid_checkpoint(10, coords=["ch20:p1"])
        codes, _ = self.codes([bad])
        self.assertIn("brief_future_coord", codes)
        bad2 = valid_checkpoint(10, coords=["ch1"])
        codes2, _ = self.codes([bad2])
        self.assertIn("brief_coord_invalid", codes2)

    def test_apply_rejects_non_aligned_boundary(self):
        codes, _ = self.codes([valid_checkpoint(25, [6, 25])])
        self.assertIn("brief_ch_not_boundary", codes)
        codes2, _ = self.codes([valid_checkpoint(18, [11, 18])])
        self.assertIn("brief_ch_not_boundary", codes2)

    def test_apply_rejects_spoiler_wording(self):
        codes, _ = self.codes([valid_checkpoint(10, summary="甲修后来成为长老")])
        self.assertIn("brief_spoiler_text", codes)

    def test_checkpoint_ch_exceeds_total_chapters_rejected(self):
        _, problems = validate_checkpoints(
            self.data, self.chars, [valid_checkpoint(50, [1, 50])],
            chapters_total=12)
        self.assertIn("brief_ch_out_of_range", {p["code"] for p in problems})

    def test_pack_rejects_up_to_beyond_total_chapters(self):
        with self.assertRaises(ValueError) as ctx:
            build_pack(self.data, self.chars, "e_jia", 120)
        self.assertIn("总章数", str(ctx.exception))

    def test_apply_rejects_duplicate_checkpoint_in_batch_and_non_list(self):
        codes, _ = self.codes([valid_checkpoint(10), valid_checkpoint(10)])
        self.assertIn("brief_duplicate_checkpoint", codes)
        _, problems = validate_checkpoints(self.data, self.chars, {"not": "list"})
        self.assertTrue(problems)


class BriefApplyAndCliTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.book = Path(self.tmp.name) / "book"
        self.book.mkdir(parents=True)
        write_chapter_files(self.book / "chapters", 30)
        (self.book / "chunk-meta.json").write_text(json.dumps({
            "chapters_found": 30, "chapters": [{"ch": i} for i in range(1, 31)],
        }), encoding="utf-8")
        self.data = make_sample_data(30)
        self.data["entities"][0]["last_ch"] = None
        write_atlas(self.book, self.data)
        (self.book / "out").mkdir()
        b1 = {
            "entities": [{"id": "e_jia", "name": "甲修", "type": "character",
                          "first_ch": 1, "desc": "旧全书简介"}],
            "chapters": [{"ch": i, "summary": "摘要"} for i in range(1, 11)],
            "relations": [], "places": [], "concepts": [], "foreshadows": [], "realms": [],
        }
        (self.book / "out" / "batch-01.json").write_text(json.dumps(b1), encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def test_apply_show_and_failed_atomicity_and_no_quote_saved(self):
        cp10 = valid_checkpoint(10)
        n, problems = apply_briefs(self.book, [cp10])
        self.assertEqual(problems, [])
        self.assertEqual(n, 1)
        self.assertEqual(check_atlas(self.book), [])
        root_text = (self.book / "entity_briefs.json").read_text(encoding="utf-8")
        atlas_text = (self.book / "atlas" / "entity_briefs.json").read_text(encoding="utf-8")
        for tok in FORBIDDEN_SAVED_TOKENS:
            self.assertNotIn(tok, root_text, f"书根检查点含禁存字段 {tok}")
            self.assertNotIn(tok, atlas_text, f"atlas 检查点含禁存字段 {tok}")
        ents = read_slice(self.book, "entities")
        jia = next(e for e in ents if e["id"] == "e_jia")
        self.assertEqual(jia["desc"], "全书视角简介含后期身份")
        self.assertNotIn("desc_by_ch", jia)

        cp20 = valid_checkpoint(20, [11, 20], summary="二十章时的甲修")
        n2, problems2 = apply_briefs(self.book, [cp20])
        self.assertEqual((n2, problems2), (1, []))

        r = run_cli("brief.py", "--book", str(self.book), "show", "--entity", "甲修",
                    "--cutoff", "15", "--json")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        doc = json.loads(r.stdout)
        self.assertEqual(doc["checkpoint"]["ch"], 10)
        self.assertEqual(doc["summary"], cp10["summary"])
        self.assertEqual(doc["status"], "ok")

        watch = [self.book / "entity_briefs.json", self.book / "atlas" / "entity_briefs.json",
                 self.book / "atlas" / "entities.json", self.book / "atlas" / "manifest.json"]
        before = [p.read_bytes() for p in watch]
        bad = valid_checkpoint(30, [21, 30], summary="后来成为长老")
        n3, problems3 = apply_briefs(self.book, [cp20, bad])
        self.assertEqual(n3, 0)
        self.assertTrue(problems3)
        self.assertEqual([p.read_bytes() for p in watch], before)

    def test_cli_pack_apply_and_book_position(self):
        in_file = self.book / "ckpt.json"
        in_file.write_text(json.dumps([valid_checkpoint(10)], ensure_ascii=False), encoding="utf-8")
        r = run_cli("brief.py", "apply", "--book", str(self.book), "--in", str(in_file), "--json")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue(json.loads(r.stdout)["ok"])
        out_file = self.book / "pack20.json"
        r2 = run_cli("brief.py", "--book", str(self.book), "pack", "--entity", "甲修",
                     "--up-to", "20", "--window", "10", "--out", str(out_file), "--json")
        self.assertEqual(r2.returncode, 0, r2.stdout + r2.stderr)
        pack_doc = json.loads(out_file.read_text(encoding="utf-8"))
        self.assertEqual(pack_doc["window"], [11, 20])
        self.assertNotIn("relations", pack_doc)
        self.assertNotIn("power_history", pack_doc)
        r3 = run_cli("brief.py", "show", "--entity", "甲修")
        self.assertEqual(r3.returncode, 2, r3.stderr)
        in_file.write_text('{"entity":"e_jia"}', encoding="utf-8")
        r4 = run_cli("brief.py", "--book", str(self.book), "apply", "--in", str(in_file), "--json")
        self.assertEqual(r4.returncode, 1)
        self.assertEqual(json.loads(r4.stdout)["status"], "needs_attention")

    def test_apply_rejects_first_checkpoint_reserved_for_analysis(self):
        watch = self.book / "entity_briefs.json"
        self.assertFalse(watch.exists())
        n, problems = apply_briefs(self.book, [
            valid_checkpoint(1, [1, 1], summary="初登场：甲修在村里练剑", coords=["ch1:p1"]),
            valid_checkpoint(10, [1, 10], summary="前十章甲修在甲盟修行"),
        ])
        self.assertEqual(n, 0)
        self.assertIn("brief_first_checkpoint_reserved", {p["code"] for p in problems})
        self.assertFalse(watch.exists())
        # 50 章窗口检查点仍正常写回并由投影取代简介
        n2, problems2 = apply_briefs(self.book, [valid_checkpoint(10, [1, 10])])
        self.assertEqual((n2, problems2), (1, []))
        data = load_atlas(self.book, ALL_DOMAINS)
        data["relations"] = []
        jia5 = next(e for e in filter_data(data, 5)["entities"] if e["id"] == "e_jia")
        self.assertEqual(jia5["desc"], "")
        self.assertEqual(jia5["_text_safety"]["desc"], "safe")
        jia10 = next(e for e in filter_data(data, 10)["entities"] if e["id"] == "e_jia")
        self.assertEqual(jia10["desc"], valid_checkpoint(10, [1, 10])["summary"])
        self.assertEqual(jia10["_text_safety"]["desc"], "safe")

    def test_apply_rejects_checkpoint_beyond_total_chapters(self):
        # 样例书 meta.chapters = 30；ch=40 的合法对齐窗口也必须被拒
        n, problems = apply_briefs(self.book, [valid_checkpoint(40, [1, 40])])
        self.assertEqual(n, 0)
        self.assertIn("brief_ch_out_of_range", {p["code"] for p in problems})
        self.assertFalse((self.book / "entity_briefs.json").exists())

    def test_pack_cli_rejects_up_to_beyond_total_chapters(self):
        r = run_cli("brief.py", "--book", str(self.book), "pack", "--entity", "甲修",
                    "--up-to", "50", "--json")
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("总章数", r.stdout + r.stderr)

    def test_filter_data_cuts_briefs_and_uses_summary_as_desc(self):
        apply_briefs(self.book, [valid_checkpoint(10), valid_checkpoint(20, [11, 20])])
        data = load_atlas(self.book, ("meta", "entities", "chapters", "relations", "places",
                                      "concepts", "realms", "foreshadows", "entity_briefs",
                                      "entity_mentions", "volumes", "families", "view_index"))
        data["relations"] = []
        projected = filter_data(data, 15)
        self.assertEqual([c["ch"] for c in projected["entity_briefs"]], [10])
        jia = next(e for e in projected["entities"] if e["id"] == "e_jia")
        self.assertEqual(jia["desc"], valid_checkpoint(10)["summary"])
        self.assertEqual(jia["_text_safety"]["desc"], "safe")
        self.assertNotIn("desc_by_ch", jia)
        # 没有生平的实体仍用全书视角 desc + unbounded
        yi = next(e for e in projected["entities"] if e["id"] == "e_yi")
        self.assertEqual(yi["desc"], "乙修简介")
        self.assertEqual(yi["_text_safety"]["desc"], "unbounded")

    def test_apply_keeps_entity_desc(self):
        data = load_atlas(self.book, ALL_DOMAINS)
        jia = next(e for e in data["entities"] if e["id"] == "e_jia")
        jia["desc"] = "原生简介"
        write_atlas(self.book, data)
        n, problems = apply_briefs(self.book, [valid_checkpoint(10)])
        self.assertEqual((n, problems), (1, []))
        ents = read_slice(self.book, "entities")
        jia = next(e for e in ents if e["id"] == "e_jia")
        self.assertEqual(jia["desc"], "原生简介")

    def test_merge_preserves_and_remaps_briefs(self):
        b1 = json.loads((self.book / "out" / "batch-01.json").read_text(encoding="utf-8"))
        b1["entities"].append({"id": "e_beta", "name": "阿甲", "type": "character",
                               "aliases": [], "first_ch": 2})
        (self.book / "out" / "batch-01.json").write_text(json.dumps(b1), encoding="utf-8")
        (self.book / "out" / "mentions-01.json").write_text(json.dumps({
            "mentions": [{"entity": "e_beta", "match": "alias", "coords": ["ch5:p3"]}],
        }), encoding="utf-8")
        r1 = run_cli("merge.py", "--book", str(self.book), "--json")
        self.assertEqual(r1.returncode, 0, r1.stdout + r1.stderr)
        ents = read_slice(self.book, "entities")
        beta = next(e for e in ents if e["name"] == "阿甲")
        cp = valid_checkpoint(10, entity=beta["id"],
                              summary="阿甲在甲盟山门修行", coords=["ch5:p3"])
        n, problems = apply_briefs(self.book, [cp])
        self.assertEqual(problems, [])
        self.assertEqual(n, 1)

        (self.book / "merge_overrides.json").write_text(
            json.dumps({"merge": [[beta["id"], "e_jia"]]}), encoding="utf-8")
        r2 = run_cli("merge.py", "--book", str(self.book), "--json")
        self.assertEqual(r2.returncode, 0, r2.stdout + r2.stderr)
        briefs = read_slice(self.book, "entity_briefs")
        self.assertEqual(len(briefs), 1)
        ents_after = read_slice(self.book, "entities")
        jia = next(e for e in ents_after
                   if "甲修" in ({e["name"]} | set(e.get("aliases") or [])))
        self.assertEqual(briefs[0]["entity"], jia["id"])
        self.assertNotIn("desc_by_ch", jia)
        for tok in FORBIDDEN_SAVED_TOKENS:
            self.assertNotIn(tok, (self.book / "atlas" / "entity_briefs.json").read_text(encoding="utf-8"))

    def test_profile_apply_persists_and_merge_overrides_entity_desc(self):
        apply_briefs(self.book, [valid_checkpoint(10)])
        desc = "甲修是甲盟剑修，早年随师门修行，后在山道结识乙修，一生守诺重情，可敬可叹。"
        n, problems = apply_profiles(self.book, [{"entity": "甲修", "desc": desc}])
        self.assertEqual((n, problems), (1, []))
        self.assertEqual(check_atlas(self.book), [])
        root = json.loads((self.book / "entity_briefs.json").read_text(encoding="utf-8"))
        self.assertEqual(len([x for x in root if "summary" in x]), 1)
        self.assertEqual([x for x in root if "desc" in x],
                         [{"entity": "e_jia", "desc": desc}])
        ents = read_slice(self.book, "entities")
        jia = next(e for e in ents if e["id"] == "e_jia")
        self.assertEqual(jia["desc"], desc)
        atlas_briefs = read_slice(self.book, "entity_briefs")
        self.assertEqual([c["ch"] for c in atlas_briefs if "ch" in c], [10])
        self.assertEqual([x for x in atlas_briefs if "desc" in x],
                         [{"entity": "e_jia", "desc": desc}])

        # 再补检查点不应丢 profile
        n2, problems2 = apply_briefs(self.book, [valid_checkpoint(20, [11, 20])])
        self.assertEqual((n2, problems2), (1, []))
        root2 = json.loads((self.book / "entity_briefs.json").read_text(encoding="utf-8"))
        self.assertEqual([x for x in root2 if "desc" in x],
                         [{"entity": "e_jia", "desc": desc}])
        self.assertEqual(len([x for x in root2 if "summary" in x]), 2)

        # 重跑 merge：profile 覆盖 desc，检查点与 profile 一起进 entity_briefs 切片
        r = run_cli("merge.py", "--book", str(self.book), "--json")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        ents2 = read_slice(self.book, "entities")
        jia2 = next(e for e in ents2 if e["id"] == "e_jia")
        self.assertEqual(jia2["desc"], desc)
        slice2 = read_slice(self.book, "entity_briefs")
        self.assertEqual(len([x for x in slice2 if "ch" in x]), 2)
        self.assertIn({"entity": "e_jia", "desc": desc}, slice2)

    def test_profile_combined_apply_writes_desc_and_briefs(self):
        desc = "甲修是甲盟剑修，早年随师门修行，后在山道结识乙修，一生守诺重情，可敬可叹。"
        cp10 = valid_checkpoint(10)
        n, problems = apply_profiles(self.book, [
            {"entity": "甲修", "desc": desc, "briefs": [cp10]},
        ])
        self.assertEqual((n, problems), (1, []))
        self.assertEqual(check_atlas(self.book), [])
        root = json.loads((self.book / "entity_briefs.json").read_text(encoding="utf-8"))
        self.assertEqual([x for x in root if "summary" in x], [cp10])
        profiles = [x for x in root if "desc" in x]
        self.assertEqual(profiles, [{"entity": "e_jia", "desc": desc}])
        ents = read_slice(self.book, "entities")
        jia = next(e for e in ents if e["id"] == "e_jia")
        self.assertEqual(jia["desc"], desc)
        self.assertNotIn("desc_by_ch", jia)
        slice_items = read_slice(self.book, "entity_briefs")
        self.assertEqual([c["ch"] for c in slice_items if "ch" in c], [10])
        self.assertIn({"entity": "e_jia", "desc": desc}, slice_items)

        watch = [self.book / "entity_briefs.json", self.book / "atlas" / "entity_briefs.json",
                 self.book / "atlas" / "entities.json", self.book / "atlas" / "manifest.json"]
        before = [p.read_bytes() for p in watch]
        n2, problems2 = apply_profiles(self.book, [
            {"entity": "甲修", "desc": "甲修短介", "desc_by_ch": {"31": "超过总章数"},
             "briefs": [valid_checkpoint(20, [11, 20])]},
        ])
        self.assertEqual(n2, 0)
        self.assertIn("profile_extra_fields", {p["code"] for p in problems2})
        n3, problems3 = apply_profiles(self.book, [
            {"entity": "甲修", "desc": "甲修短介",
             "briefs": [valid_checkpoint(20, [11, 20], entity="e_yi")]},
        ])
        self.assertEqual(n3, 0)
        self.assertIn("profile_briefs_entity_mismatch", {p["code"] for p in problems3})
        self.assertEqual([p.read_bytes() for p in watch], before)

    def test_apply_briefs_and_merge_preserve_profile(self):
        desc = "甲修是甲盟剑修，一生守诺重情，可敬可叹。"
        n, problems = apply_profiles(self.book, [
            {"entity": "e_jia", "desc": desc},
        ])
        self.assertEqual((n, problems), (1, []))
        n2, problems2 = apply_briefs(self.book, [valid_checkpoint(10)])
        self.assertEqual((n2, problems2), (1, []))
        jia = next(e for e in read_slice(self.book, "entities") if e["id"] == "e_jia")
        self.assertEqual(jia["desc"], desc)
        root = json.loads((self.book / "entity_briefs.json").read_text(encoding="utf-8"))
        self.assertEqual([x for x in root if "desc" in x],
                         [{"entity": "e_jia", "desc": desc}])

        # 重跑 merge：profile 记录覆盖批次 desc，且不产出 desc_by_ch
        r = run_cli("merge.py", "--book", str(self.book), "--json")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        jia2 = next(e for e in read_slice(self.book, "entities") if e["id"] == "e_jia")
        self.assertEqual(jia2["desc"], desc)
        self.assertNotIn("desc_by_ch", jia2)

    def test_merge_remaps_profile_desc_by_id_map(self):
        b1 = json.loads((self.book / "out" / "batch-01.json").read_text(encoding="utf-8"))
        b1["entities"].append({"id": "e_beta", "name": "阿甲", "type": "character",
                               "aliases": [], "first_ch": 2})
        (self.book / "out" / "batch-01.json").write_text(json.dumps(b1), encoding="utf-8")
        r1 = run_cli("merge.py", "--book", str(self.book), "--json")
        self.assertEqual(r1.returncode, 0, r1.stdout + r1.stderr)
        beta = next(e for e in read_slice(self.book, "entities") if e["name"] == "阿甲")
        desc = "阿甲是甲修早年所用的别名身份，行事低调。"
        n, problems = apply_profiles(self.book, [
            {"entity": beta["id"], "desc": desc},
        ])
        self.assertEqual((n, problems), (1, []))
        (self.book / "merge_overrides.json").write_text(
            json.dumps({"merge": [[beta["id"], "e_jia"]]}), encoding="utf-8")
        r2 = run_cli("merge.py", "--book", str(self.book), "--json")
        self.assertEqual(r2.returncode, 0, r2.stdout + r2.stderr)
        jia = next(e for e in read_slice(self.book, "entities")
                   if "甲修" in ({e["name"]} | set(e.get("aliases") or [])))
        self.assertEqual(jia["desc"], desc)
        self.assertNotIn("desc_by_ch", jia)

    def test_profile_validation_rejects_bad_inputs(self):
        data = copy.deepcopy(self.data)
        data["entities"].append({"id": "e_org", "name": "甲盟", "type": "org", "first_ch": 1})
        cases = [
            ([{"entity": "e_org", "desc": "甲盟介绍"}], "profile_entity_not_character"),
            ([{"entity": "e_jia", "desc": "甲" * 151}], "profile_desc_too_long"),
            ([{"entity": "e_jia", "desc": "甲修最终成为长老"}], "profile_spoiler_text"),
            ([{"entity": "e_jia", "desc": "甲修", "extra": 1}], "profile_extra_fields"),
            ([{"entity": "e_jia", "desc": "甲修一"},
              {"entity": "e_jia", "desc": "甲修二"}], "profile_duplicate_entity"),
            ([{"entity": "e_missing", "desc": "不存在"}], "profile_entity_unknown"),
            ([{"entity": "e_jia", "desc": ""}], "profile_invalid_field"),
            ("not-a-list", "profile_input_invalid"),
            ([{"entity": "e_jia", "desc": "甲修", "desc_by_ch": {"3": "已取消的字段"}}],
             "profile_extra_fields"),
            ([{"entity": "e_jia", "desc": "甲修", "briefs": "not-a-list"}],
             "brief_input_invalid"),
            ([{"entity": "e_jia", "desc": "甲修",
               "briefs": [valid_checkpoint(10, entity="e_yi")]}],
             "profile_briefs_entity_mismatch"),
            ([{"entity": "e_jia", "desc": "甲修",
               "briefs": [valid_checkpoint(1, [1, 1])]}],
             "brief_first_checkpoint_reserved"),
            ([{"entity": "e_jia", "desc": "甲修",
               "briefs": [valid_checkpoint(150, [101, 150])]}],
             "brief_ch_out_of_range"),
        ]
        for items, code in cases:
            with self.subTest(code=code):
                _, problems = validate_profiles(data, items, chapters_total=105)
                self.assertIn(code, {p["code"] for p in problems})

    def test_targets_file_restricts_apply_and_pack_uses_targets(self):
        pack_file = self.book / "profile-pack.json"
        r = run_cli("brief.py", "--book", str(self.book), "profile-pack",
                    "--entity", "甲修", "--save-targets", "--out", str(pack_file), "--json")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        targets = json.loads((self.book / "bio_targets.json").read_text(encoding="utf-8"))
        self.assertEqual(targets, {"schema": "bio-targets/1", "entities": ["e_jia"]})
        packs = json.loads(pack_file.read_text(encoding="utf-8"))
        self.assertEqual(len(packs), 1)
        self.assertEqual(packs[0]["entity"]["id"], "e_jia")

        # 未给 --entity 时读取 bio_targets.json
        r2 = run_cli("brief.py", "--book", str(self.book), "profile-pack", "--out",
                     str(self.book / "pack2.json"))
        self.assertEqual(r2.returncode, 0, r2.stdout + r2.stderr)
        self.assertEqual(len(json.loads((self.book / "pack2.json").read_text(encoding="utf-8"))), 1)

        # 非目标角色不能 apply 检查点 / 完整版介绍
        n, problems = apply_briefs(self.book, [valid_checkpoint(10, entity="e_yi")])
        self.assertEqual(n, 0)
        self.assertIn("brief_entity_not_target", {p["code"] for p in problems})
        n2, problems2 = apply_profiles(self.book, [{"entity": "e_yi", "desc": "乙修介绍"}])
        self.assertEqual(n2, 0)
        self.assertIn("profile_entity_not_target", {p["code"] for p in problems2})

    def test_profile_pack_includes_briefs_and_relations(self):
        apply_briefs(self.book, [valid_checkpoint(10)])
        data = load_atlas(self.book, ALL_DOMAINS)
        pack = build_profile_pack(data, "甲修")
        self.assertEqual(pack["entity"]["id"], "e_jia")
        self.assertEqual([b["ch"] for b in pack["briefs"]], [10])
        self.assertEqual(pack["briefs"][0]["summary"], valid_checkpoint(10)["summary"])
        self.assertEqual(pack["briefs"][0]["coords"], valid_checkpoint(10)["coords"])
        self.assertNotIn("desc_by_ch", pack["entity"])
        self.assertTrue(any(r["other"] == "乙修" for r in pack["relations"]))
        self.assertIn("desc", pack["entity"])
        other = build_profile_pack(data, "乙修")
        self.assertEqual(other["briefs"], [])


class ImportantTargetsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.book = Path(self.tmp.name) / "book"
        self.book.mkdir(parents=True)
        data = make_sample_data(10)
        data["entities"] = [
            {"id": "e_jia", "name": "甲修", "type": "character", "group": "甲盟",
             "aliases": [], "first_ch": 1, "important": True},
            {"id": "e_yi", "name": "乙修", "type": "character", "group": "甲盟",
             "aliases": [], "first_ch": 2, "important": False},
            {"id": "e_bing", "name": "丙修", "type": "character", "group": "甲盟",
             "aliases": [], "first_ch": 3},
            {"id": "e_zong", "name": "甲宗", "type": "org", "group": "甲盟",
             "aliases": [], "first_ch": 1, "important": True},
        ]
        data["relations"] = []
        data["chapters"] = [{"ch": i, "summary": f"第{i}章摘要", "battles": []}
                            for i in range(1, 11)]
        data["entity_mentions"] = []
        data["realms"] = [{"id": "r_jing", "name": "甲境", "first_ch": 1}]
        write_atlas(self.book, data)

    def tearDown(self):
        self.tmp.cleanup()

    def test_important_target_ids_only_character_true(self):
        data = load_atlas(self.book, ALL_DOMAINS)
        self.assertEqual(important_target_ids(data), ["e_jia"])

    def test_targets_cli_writes_and_keeps_file_on_zero(self):
        r = run_cli("brief.py", "--book", str(self.book), "targets",
                    "--from-important", "--json")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        doc = json.loads(r.stdout)
        self.assertEqual(doc["targets"], ["e_jia"])
        self.assertEqual(doc["count"], 1)
        written = json.loads((self.book / "bio_targets.json").read_text(encoding="utf-8"))
        self.assertEqual(written, {"schema": "bio-targets/1", "entities": ["e_jia"]})

        # 0 个目标：退出 1，且不覆盖已有名单
        data = load_atlas(self.book, ALL_DOMAINS)
        for e in data["entities"]:
            e.pop("important", None)
        write_atlas(self.book, data)
        before = (self.book / "bio_targets.json").read_bytes()
        r2 = run_cli("brief.py", "--book", str(self.book), "targets", "--from-important")
        self.assertEqual(r2.returncode, 1, r2.stdout + r2.stderr)
        self.assertEqual((self.book / "bio_targets.json").read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
