"""brief.py 证据包、滚动检查点校验写回、按进度截断与 merge 持久化测试。"""

from __future__ import annotations

import copy
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))
import _bootstrap  # noqa: E402,F401

from novel_atlas.briefs import (apply_briefs, build_pack,  # noqa: E402
                                validate_checkpoints)
from novel_atlas.cutoff import filter_data  # noqa: E402
from novel_atlas.store import (check_atlas, load_atlas, read_slice,  # noqa: E402
                               write_atlas)


def run_cli(script, *args):
    return subprocess.run([sys.executable, str(SCRIPTS / script), *args],
                          capture_output=True, text=True, encoding="utf-8")


FORBIDDEN_PACK_KEYS = {"desc", "attrs", "aliases", "last_ch", "attrs_by_ch", "desc_safe"}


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
        return "普通叙述。" * 25  # 125 字段落，便于构造超预算场景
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
        "summary": "甲修在甲盟山门修行并与乙修相识",
        "state": [{"ch": ch, "label": "所在", "text": "在甲盟山门修行",
                   "evidence": [{"coordinate": "ch5:p1", "quote": "甲修在第5章练剑"}]}],
        "events": [{"ch": 6, "kind": "relation", "text": "与乙修相识",
                    "evidence": [{"coordinate": "ch6:p2", "quote": "乙修与甲修在村口交谈"}]}],
        "citations": [{"coordinate": "ch1:p1", "quote": "甲修在第1章练剑"}],
        "mode": "full",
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

    def test_pack_default_window_deterministic_and_spoiler_safe(self):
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
        self.assertTrue(all(ev["coordinate"].startswith("ch6:")
                            for r in a["relations"] for ev in r["evidence"]))
        self.assertTrue(all(r["first_ch"] <= 50 for r in a["relations"]))
        self.assertTrue(all(ph["ch"] <= 50 for ph in a["power_history"]))

    def test_pack_uses_previous_checkpoint_and_tail_window(self):
        data = copy.deepcopy(self.data)
        data["entity_briefs"] = [dict(valid_checkpoint(50, [1, 50]), summary="前五十字段摘要")]
        p100 = build_pack(data, self.chars, "e_jia", 100)
        self.assertEqual(p100["window"], [51, 100])
        self.assertEqual(p100["previous"]["ch"], 50)
        self.assertEqual(p100["previous"]["summary"], "前五十字段摘要")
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
        self.assertLessEqual(dig["passage_chars"], max(budget, para_line(1, 1).__len__()))
        self.assertEqual([c["ch"] for c in dig["chapters"]],
                         [c["ch"] for c in full["chapters"]])

    def test_pack_rejects_bad_ref_or_bounds(self):
        with self.assertRaises(ValueError):
            build_pack(self.data, self.chars, "不存在的人", 50)
        with self.assertRaises(ValueError):
            build_pack(self.data, self.chars, "e_jia", 0)
        with self.assertRaises(ValueError):
            build_pack(self.data, self.chars, "e_jia", 50, window=0)

    def test_valid_checkpoint_passes_and_normalizes_entity(self):
        norm, problems = validate_checkpoints(self.data, self.chars, [valid_checkpoint(10)],
                                              chapters_total=110)
        self.assertEqual(problems, [], problems)
        self.assertEqual(norm[0]["entity"], "e_jia")

    def test_apply_rejects_future_citation_even_if_in_mentions(self):
        bad = valid_checkpoint(10, citations=[{"coordinate": "ch20:p1", "quote": "甲修在第20章练剑"}])
        codes, _ = self.codes([bad])
        self.assertIn("brief_future_citation", codes)

    def test_apply_rejects_citation_not_in_entity_mentions(self):
        bad = valid_checkpoint(10, citations=[{"coordinate": "ch7:p1", "quote": "甲修在第7章练剑"}])
        codes, _ = self.codes([bad])
        self.assertIn("brief_citation_not_mentioned", codes)

    def test_apply_rejects_event_evidence_after_event_ch(self):
        bad = valid_checkpoint(10)
        bad["events"][0]["evidence"] = [{"coordinate": "ch20:p1", "quote": "甲修在第20章练剑"}]
        codes, _ = self.codes([bad])
        self.assertIn("brief_future_citation", codes)

    def test_apply_rejects_quote_not_in_pointed_paragraph(self):
        # quote 在整章别段，以及全章都找不到两种情形都必须拒绝
        for quote in ("阿甲望向远方山脊", "原文里根本没有这句话"):
            bad = valid_checkpoint(10, citations=[{"coordinate": "ch1:p1", "quote": quote}])
            codes, _ = self.codes([bad])
            self.assertIn("brief_quote_mismatch", codes, quote)

    def test_apply_rejects_non_aligned_boundary(self):
        bad = valid_checkpoint(25, [6, 25])
        codes, _ = self.codes([bad])
        self.assertIn("brief_ch_not_boundary", codes)
        tail = valid_checkpoint(18, [11, 18])
        codes2, _ = self.codes([tail])
        self.assertIn("brief_ch_not_boundary", codes2)

    def test_apply_rejects_forbidden_or_extra_fields(self):
        for key, val in (("desc", "全书简介"), ("attrs", {"身份": "长老"}), ("last_ch", 300)):
            bad = valid_checkpoint(10, **{key: val})
            codes, _ = self.codes([bad])
            self.assertIn("brief_extra_fields", codes)

    def test_apply_rejects_spoiler_wording(self):
        bad = valid_checkpoint(10, summary="甲修后来成为长老")
        codes, _ = self.codes([bad])
        self.assertIn("brief_spoiler_text", codes)
        bad2 = valid_checkpoint(10)
        bad2["events"][0]["text"] = "甲修最终获胜"
        codes2, _ = self.codes([bad2])
        self.assertIn("brief_spoiler_text", codes2)

    def test_apply_rejects_bad_kind_and_empty_event_evidence(self):
        bad = valid_checkpoint(10)
        bad["events"][0]["kind"] = "romance_fake"
        codes, _ = self.codes([bad])
        self.assertIn("brief_kind_invalid", codes)
        bad2 = valid_checkpoint(10)
        bad2["events"][0]["evidence"] = []
        codes2, _ = self.codes([bad2])
        self.assertTrue(set(codes2) & {"brief_evidence_invalid", "evidence_empty"}, codes2)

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
        # 收缩实体首现与提及范围到 30 章内
        self.data["entities"][0]["last_ch"] = None
        write_atlas(self.book, self.data)
        (self.book / "out").mkdir()
        b1 = {
            "entities": [{"id": "e_jia", "name": "甲修", "type": "character", "first_ch": 1}],
            "chapters": [{"ch": i, "summary": "摘要"} for i in range(1, 11)],
            "relations": [], "places": [], "concepts": [], "foreshadows": [], "realms": [],
        }
        (self.book / "out" / "batch-01.json").write_text(json.dumps(b1), encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def test_apply_show_and_failed_atomicity(self):
        cp10 = valid_checkpoint(10)
        n, problems = apply_briefs(self.book, [cp10])
        self.assertEqual(problems, [])
        self.assertEqual(n, 1)
        self.assertEqual(check_atlas(self.book), [])
        root_store = json.loads((self.book / "entity_briefs.json").read_text(encoding="utf-8"))
        self.assertEqual(len(root_store), 1)
        ents = read_slice(self.book, "entities")
        jia = next(e for e in ents if e["id"] == "e_jia")
        self.assertEqual(jia["desc_by_ch"]["10"], cp10["summary"])

        cp20 = valid_checkpoint(20, [11, 20], summary="二十章时的甲修",
                                citations=[{"coordinate": "ch20:p1", "quote": "甲修在第20章练剑"}])
        n2, problems2 = apply_briefs(self.book, [cp20])
        self.assertEqual((n2, problems2), (1, []))

        # show --cutoff 15 命中 ch10；--cutoff 25 命中 ch20
        r = run_cli("brief.py", "--book", str(self.book), "show", "--entity", "甲修",
                    "--cutoff", "15", "--json")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        doc = json.loads(r.stdout)
        self.assertEqual(doc["checkpoint"]["ch"], 10)
        self.assertEqual(doc["summary"], cp10["summary"])
        self.assertEqual(doc["status"], "ok")

        # 失败原子性：一条合法 + 一条未来引用 → 全部不写，文件逐字节不变
        watch = [self.book / "entity_briefs.json", self.book / "atlas" / "entity_briefs.json",
                 self.book / "atlas" / "entities.json", self.book / "atlas" / "manifest.json"]
        before = [p.read_bytes() for p in watch]
        bad = valid_checkpoint(30, [21, 30],
                               citations=[{"coordinate": "ch1:p1", "quote": "不在该段的引文"}])
        n3, problems3 = apply_briefs(self.book, [cp20, bad])
        self.assertEqual(n3, 0)
        self.assertTrue(problems3)
        self.assertEqual([p.read_bytes() for p in watch], before)

    def test_cli_pack_apply_and_book_position(self):
        in_file = self.book / "ckpt.json"
        in_file.write_text(json.dumps([valid_checkpoint(10)], ensure_ascii=False), encoding="utf-8")
        # --book 放子命令后
        r = run_cli("brief.py", "apply", "--book", str(self.book), "--in", str(in_file), "--json")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue(json.loads(r.stdout)["ok"])
        # pack 写 --out 文件，--book 放子命令前
        out_file = self.book / "pack20.json"
        r2 = run_cli("brief.py", "--book", str(self.book), "pack", "--entity", "甲修",
                     "--up-to", "20", "--window", "10", "--out", str(out_file), "--json")
        self.assertEqual(r2.returncode, 0, r2.stdout + r2.stderr)
        pack_doc = json.loads(out_file.read_text(encoding="utf-8"))
        self.assertEqual(pack_doc["window"], [11, 20])
        # 缺 --book 退出码 2
        r3 = run_cli("brief.py", "show", "--entity", "甲修")
        self.assertEqual(r3.returncode, 2, r3.stderr)
        # apply 输入不是数组退出码 1
        in_file.write_text('{"entity":"e_jia"}', encoding="utf-8")
        r4 = run_cli("brief.py", "--book", str(self.book), "apply", "--in", str(in_file), "--json")
        self.assertEqual(r4.returncode, 1)
        self.assertEqual(json.loads(r4.stdout)["status"], "needs_attention")

    def test_filter_data_cuts_briefs_and_desc_by_ch(self):
        apply_briefs(self.book, [valid_checkpoint(10), valid_checkpoint(20, [11, 20])])
        data = load_atlas(self.book, ("meta", "entities", "chapters", "relations", "places",
                                      "concepts", "realms", "foreshadows", "entity_briefs",
                                      "entity_mentions", "volumes", "families", "view_index"))
        data["relations"] = []  # 样本关系 evidence 含 ch95 在未来，避免无关项干扰
        projected = filter_data(data, 15)
        cps = projected["entity_briefs"]
        self.assertEqual([c["ch"] for c in cps], [10])
        self.assertTrue(all(e["ch"] <= 15 for c in cps for e in c["events"]))
        self.assertTrue(all(s["ch"] <= 15 for c in cps for s in c["state"]))
        jia = next(e for e in projected["entities"] if e["id"] == "e_jia")
        self.assertEqual(jia["desc"], valid_checkpoint(10)["summary"])
        self.assertEqual(jia["_text_safety"]["desc"], "safe")
        self.assertTrue(all(int(k) <= 15 for k in jia["desc_by_ch"]))

    def test_merge_preserves_and_remaps_briefs(self):
        # 先用 out/batch-01.json + mentions 合并出干净 atlas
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
        cp = valid_checkpoint(10, entity=beta["id"], citations=[
            {"coordinate": "ch5:p3", "quote": "阿甲望向远方山脊"}],
            state=[], events=[])
        n, problems = apply_briefs(self.book, [cp])
        self.assertEqual(problems, [])
        self.assertEqual(n, 1)

        # 写归并覆盖：把「阿甲」并进「甲修」，重跑 merge 后检查点应映射到甲修最终 id 且 desc_by_ch 保留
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
        self.assertEqual(jia.get("desc_by_ch", {}).get("10"), cp["summary"])


if __name__ == "__main__":
    unittest.main()
