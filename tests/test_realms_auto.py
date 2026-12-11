"""realms.py 的 CLI 契约：write / synthesize / check 的产物要能被下游直接吃。

v3 起一次 write 同时产出三层：scan（机器）、overrides（人工，缺失即空）、
权威 realms.json（合成）。这里锁住「一次 merge 就能用上体系」这条主干，
以及「重跑不冲掉人工结论」这条分层存在的理由。
"""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"

SCAN_CHAPTERS = [
    "宗门典籍记载，修为分作九阶，依次是一阶、二阶、三阶、四阶、五阶、"
    "六阶、七阶、八阶、九阶，共九阶。他如今只到二阶。\n" * 2,
    "二阶又分初期、中期、后期三个小境界。\n" * 2,
    "师兄已至五阶，长老更是七阶。\n" * 2,
]
CHECK_CHAPTERS = ["他已是炼气三层，气息沉稳，弟子多止步于此。",
                  "筑基初期，寿元渐长，可御器而行。",
                  "结丹之后，方为一方真人。"]


def run(script, *args):
    return subprocess.run([sys.executable, str(SCRIPTS / script), *args],
                          capture_output=True, text=True, encoding="utf-8")


def v3_spec(realms):
    return {
        "schema_version": 3,
        "meta": {"comment": "", "book": "", "chapters_analyzed": 3,
                 "notes": [], "evidence": []},
        "families": [{"id": "fam_01", "name": "默认", "power_kind": "realm",
                      "first_ch": 1, "desc": "", "verified": True, "evidence": None}],
        "realms": realms,
        "excluded": [],
        "power_history": {},
    }


class CheckCommandTest(unittest.TestCase):
    """check 的 power_history 校验读的是 atlas，不是 data.json。"""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.book = Path(self.tmp.name) / "book"
        (self.book / "chapters").mkdir(parents=True)
        for i, text in enumerate(CHECK_CHAPTERS, 1):
            (self.book / "chapters" / f"ch-{i:04d}.txt").write_text(text, encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def _write(self, power_history):
        from novel_atlas.store import write_atlas
        realms = [
            {"id": "r_a", "family": "fam_01", "name": "炼气", "rank": 1,
             "stages": [], "first_ch": 1, "verified": True, "conflicts": [],
             "evidence": {"coordinate": "ch1:p1", "quote": "炼气三层"}},
            {"id": "r_b", "family": "fam_01", "name": "筑基", "rank": 2,
             "stages": [], "first_ch": 2, "verified": True, "conflicts": [],
             "evidence": {"coordinate": "ch2:p1", "quote": "筑基初期"}},
        ]
        (self.book / "realms.json").write_text(
            json.dumps(v3_spec(realms), ensure_ascii=False), encoding="utf-8")
        write_atlas(self.book, {"entities": [
            {"id": "e_jia", "name": "甲", "power_history": power_history}]})

    def test_unknown_realm_in_atlas_is_reported(self):
        self._write([{"ch": 1, "realm": "r_a"}, {"ch": 9, "realm": "r_none"}])
        proc = run("realms.py", "--book", str(self.book), "check", "realms.json")
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        self.assertIn("power_history.realm", proc.stdout)
        self.assertIn("1 个可比域", proc.stdout)

    def test_json_reports_entities_were_checked(self):
        self._write([{"ch": 1, "realm": "r_a"}, {"ch": 2, "realm": "r_b"}])
        proc = run("realms.py", "--book", str(self.book), "check", "realms.json", "--json")
        doc = json.loads(proc.stdout)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertTrue(doc["checked_data"])
        self.assertEqual(doc["realms"], 2)
        self.assertEqual(doc["families"], 1)


class SynthesizeTest(unittest.TestCase):
    def test_add_patch_becomes_authoritative(self):
        with tempfile.TemporaryDirectory() as tmp:
            book = Path(tmp) / "book"
            (book / "chapters").mkdir(parents=True)
            for i, text in enumerate(SCAN_CHAPTERS, 1):
                (book / "chapters" / f"ch-{i:04d}.txt").write_text(text, encoding="utf-8")
            scan = {"schema": "realms-scan/1", "families": [], "realms": [], "excluded": []}
            (book / "realms.scan.json").write_text(
                json.dumps(scan, ensure_ascii=False), encoding="utf-8")
            (book / "realms.overrides.json").write_text(json.dumps({
                "schema": "realms-overrides/1",
                "families": [{"name": "甲体系", "power_kind": "realm", "action": "add"}],
                "realms": [{"name": "一阶", "action": "add", "family": "甲体系",
                            "rank": 1, "stages": ["初", "中"], "verified": True}],
            }, ensure_ascii=False), encoding="utf-8")
            proc = run("realms.py", "--book", str(book), "synthesize")
            self.assertEqual(proc.returncode, 0, proc.stderr)
            spec = json.loads((book / "realms.json").read_text(encoding="utf-8"))
        self.assertEqual(spec["realms"][0]["name"], "一阶")
        self.assertEqual(spec["realms"][0]["stages"], ["初", "中"])
        self.assertEqual(spec["families"][0]["name"], "甲体系")


class WriteCommandTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.book = Path(self.tmp.name) / "book"
        (self.book / "chapters").mkdir(parents=True)
        for i, text in enumerate(SCAN_CHAPTERS, 1):
            (self.book / "chapters" / f"ch-{i:04d}.txt").write_text(text, encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def test_write_creates_v3_spec_with_three_layers(self):
        proc = run("realms.py", "--book", str(self.book), "write")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        spec = json.loads((self.book / "realms.json").read_text(encoding="utf-8"))
        self.assertEqual(spec["schema_version"], 3)
        self.assertTrue(spec["families"])
        self.assertTrue(all(isinstance(r["rank"], int) for r in spec["realms"]))
        self.assertNotIn("order", spec["realms"][0])
        self.assertTrue((self.book / "realms.scan.json").exists())

    def test_rewrite_is_idempotent(self):
        """重跑 write 不该改变结论 —— 否则分层就是摆设。"""
        run("realms.py", "--book", str(self.book), "write")
        first = json.loads((self.book / "realms.json").read_text(encoding="utf-8"))
        run("realms.py", "--book", str(self.book), "write")
        second = json.loads((self.book / "realms.json").read_text(encoding="utf-8"))
        self.assertEqual(first, second)

    def test_hand_edited_spec_survives_rescan(self):
        """人工改过的 rank 不能被重扫改回去。"""
        run("realms.py", "--book", str(self.book), "write")
        spec = json.loads((self.book / "realms.json").read_text(encoding="utf-8"))
        target = spec["realms"][0]
        (self.book / "realms.overrides.json").write_text(json.dumps({
            "schema": "realms-overrides/1",
            "realms": [{"name": target["name"], "action": "accept", "rank": 99}],
        }, ensure_ascii=False), encoding="utf-8")
        run("realms.py", "--book", str(self.book), "write")
        after = json.loads((self.book / "realms.json").read_text(encoding="utf-8"))
        row = next(r for r in after["realms"] if r["name"] == target["name"])
        self.assertEqual(row["rank"], 99)

    def test_json_reports_state(self):
        proc = run("realms.py", "--book", str(self.book), "write", "--json")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["command"], "realms write")
        self.assertEqual(data["realms_state"], "written")
        self.assertGreater(data["realms"], 0)


class NoRealmSystemTest(unittest.TestCase):
    """都市 / 悬疑 / 短篇没有境界体系：不写权威文件，也不硬造。"""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.book = Path(self.tmp.name) / "book"
        (self.book / "chapters").mkdir(parents=True)
        (self.book / "chapters" / "ch-0001.txt").write_text(
            "他推开门，雨还在下。街角的面馆亮着灯。" * 5, encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def test_no_spec_but_scan_kept(self):
        proc = run("realms.py", "--book", str(self.book), "write")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertFalse((self.book / "realms.json").exists())
        self.assertTrue((self.book / "realms.scan.json").exists())
        self.assertIn("未生成", proc.stdout)

    def test_json_state_is_empty(self):
        proc = run("realms.py", "--book", str(self.book), "write", "--json")
        data = json.loads(proc.stdout)
        self.assertEqual(data["realms_state"], "empty")
        self.assertEqual(data["realms"], 0)


class SingleMergeTest(unittest.TestCase):
    """write 产出的体系要能被 merge 一次读进去。"""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.book = Path(self.tmp.name) / "book"
        (self.book / "chapters").mkdir(parents=True)
        for i, text in enumerate(SCAN_CHAPTERS, 1):
            (self.book / "chapters" / f"ch-{i:04d}.txt").write_text(text, encoding="utf-8")
        self._chunk_meta(len(SCAN_CHAPTERS))

    def tearDown(self):
        self.tmp.cleanup()

    def _chunk_meta(self, n):
        chs = [{"ch": i, "title": f"章{i}", "file": f"ch-{i:04d}.txt",
                "words": 40, "vol": None, "vol_name": None} for i in range(1, n + 1)]
        (self.book / "chunk-meta.json").write_text(json.dumps({
            "source": "b.txt", "encoding": "utf-8", "detected_mode": "chapter_zh",
            "detected_desc": "", "used_fallback": False, "candidates": [],
            "chapters_found": n, "chapters_written": n, "chapters_skipped": 0,
            "skipped_chapters": [], "total_chars": 40 * n, "volume_count": 0,
            "has_front_matter": False, "chapters": chs}, ensure_ascii=False),
            encoding="utf-8")

    def _batch(self, realm_ids):
        (self.book / "out").mkdir(exist_ok=True)
        hist = [{"ch": i, "realm": rid, "note": "进阶"}
                for i, rid in enumerate(realm_ids, 1)]
        batch = {
            "entities": [{
                "id": "e_li", "name": "李四", "type": "character", "group": "",
                "parent": None, "aliases": [], "desc": "散修", "first_ch": 1,
                "last_ch": None, "desc_safe": "散修", "attrs": {}, "attrs_safe": {},
                "lore": {}, "lore_by_ch": {}, "ranks": [], "power_history": hist}],
            "relations": [],
            "chapters": [{"ch": i, "title": f"章{i}", "words": 40, "volume": None,
                          "summary": f"第{i}章的事", "hook": "有异", "hook_type": "悬念",
                          "emotion": "平", "tension": 0.3, "new_entities": [],
                          "new_foreshadows": [], "battles": []}
                         for i in range(1, len(SCAN_CHAPTERS) + 1)],
            "foreshadows": [], "realms": [], "places": [], "concepts": [],
        }
        (self.book / "out" / "batch-01.json").write_text(
            json.dumps(batch, ensure_ascii=False), encoding="utf-8")

    def test_one_merge_picks_up_generated_system(self):
        self.assertEqual(run("realms.py", "--book", str(self.book), "write").returncode, 0)
        spec = json.loads((self.book / "realms.json").read_text(encoding="utf-8"))
        ids = [r["id"] for r in spec["realms"]][:2]
        self._batch(ids)

        proc = run("merge.py", "--book", str(self.book), "--genre", "仙侠")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("个可比域（来自 realms.json）", proc.stdout)

        realms = json.loads((self.book / "atlas" / "realms.json").read_text(encoding="utf-8"))
        entities = json.loads((self.book / "atlas" / "entities.json").read_text(encoding="utf-8"))
        self.assertEqual(len(realms), len(spec["realms"]))
        self.assertTrue(all("family" in r and "rank" in r for r in realms))
        li = next(e for e in entities if e["name"] == "李四")
        self.assertEqual([p["realm"] for p in li["power_history"]], ids)
        # 展示序号由合并期生成，下游不再各自算
        vindex = json.loads((self.book / "atlas" / "view_index.json").read_text(encoding="utf-8"))
        self.assertEqual(len(vindex), len(realms))


class CheckMissingSpecTest(unittest.TestCase):
    """没有境界体系的书不该在 check 阶段收到 FileNotFoundError。"""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.book = Path(self.tmp.name) / "书"
        self.book.mkdir()

    def tearDown(self):
        self.tmp.cleanup()

    def test_missing_spec_gets_friendly_error(self):
        proc = run("realms.py", "--book", str(self.book), "check", "realms.json")
        self.assertEqual(proc.returncode, 1)
        self.assertIn("找不到体系文件", proc.stderr)
        self.assertIn("先跑 realms.py", proc.stderr)
        self.assertIn(str(self.book / "realms.json"), proc.stderr,
                      "相对路径应指向书目录，用户才知道去哪找")
        self.assertNotIn("Traceback", proc.stderr)

    def test_missing_spec_json_has_envelope(self):
        proc = run("realms.py", "--book", str(self.book),
                   "check", "realms.json", "--json")
        self.assertEqual(proc.returncode, 1)
        doc = json.loads(proc.stdout)
        self.assertFalse(doc["ok"])
        self.assertEqual(doc["command"], "realms check")
        self.assertTrue(any("找不到体系文件" in e for e in doc["errors"]), doc)


if __name__ == "__main__":
    unittest.main()
