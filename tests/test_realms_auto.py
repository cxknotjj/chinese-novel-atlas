"""realms.py write 必须产出 merge 能直接读的体系，而不是需要人再转一手的候选。

1.8.1 之前 write 只写 `realms.candidate.json`（扫描统计，没有 `realms` 键），
流程要求人读候选、手写 `realms.json`、再重跑一次 merge——两次 merge 夹一次
手写。现在 write 直接按常见境界序列排出 order，一次 merge 就能用上。

排序不能按首现章：多数书的境界词第 1 章就全出现了（「传说中化神期的老怪」），
按首现排会把化神排成 order=1，正是 schema 里记的那个坑。
"""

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
import realms as realms_mod  # noqa: E402


def run(script, *args):
    return subprocess.run([sys.executable, str(SCRIPTS / script), *args],
                          capture_output=True, text=True, encoding="utf-8")


class CheckCommandTest(unittest.TestCase):
    """check 的 power_history 校验读的是 atlas。

    以前它只认 data.json：纯 atlas 的书永远落在「只校验体系文件」那条分支，
    战力时间线指向不存在的境界也报「无错误」。
    """

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.book = Path(self.tmp.name) / "book"
        (self.book / "chapters").mkdir(parents=True)

    def tearDown(self):
        self.tmp.cleanup()

    def _write(self, power_history):
        from novel_atlas.store import write_atlas
        realms = [{"id": "r_01", "name": "炼气", "order": 1},
                  {"id": "r_02", "name": "筑基", "order": 2}]
        (self.book / "realms.json").write_text(
            json.dumps({"realms": realms, "power_history": {}}, ensure_ascii=False),
            encoding="utf-8")
        write_atlas(self.book, {"entities": [
            {"id": "e_jia", "name": "甲", "power_history": power_history}]})

    def test_unknown_realm_in_atlas_is_reported(self):
        self._write([{"ch": 1, "realm": "r_01"}, {"ch": 9, "realm": "r_none"}])
        proc = run("realms.py", "--book", str(self.book), "check", "realms.json")
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        self.assertIn("r_none 不在体系中", proc.stdout)
        self.assertIn("战力时间线", proc.stdout)

    def test_json_reports_entities_were_checked(self):
        self._write([{"ch": 1, "realm": "r_01"}, {"ch": 9, "realm": "r_02"}])
        proc = run("realms.py", "--book", str(self.book), "check", "realms.json", "--json")
        doc = json.loads(proc.stdout)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertTrue(doc["checked_data"])
        self.assertEqual(doc["entities"], 1)


def w(count, first):
    """一个扫描结果里的境界词记录。"""
    return {"count": count, "weight": float(count), "first_ch": first,
            "chapters": {first}, "sample": "…"}


class ComposeRealmsTest(unittest.TestCase):
    def test_order_follows_known_sequence_not_first_appearance(self):
        """筑基第 1 章就提到、炼气第 9 章才出现时，炼气仍是 order 1。"""
        realms = realms_mod.compose_realms({"筑基": w(20, 1), "炼气": w(3, 9)})
        self.assertEqual([r["name"] for r in realms], ["炼气", "筑基"])
        self.assertEqual([r["order"] for r in realms], [1, 2])

    def test_order_is_contiguous_from_one(self):
        words = {"元婴": w(5, 3), "炼气": w(9, 1), "结丹": w(7, 2)}
        realms = realms_mod.compose_realms(words)
        self.assertEqual([r["order"] for r in realms], [1, 2, 3])
        self.assertEqual([r["name"] for r in realms], ["炼气", "结丹", "元婴"])

    def test_synonyms_collapse_into_one_realm(self):
        """「炼气」与「练气」同现时只留一条，否则凭空多出一级。"""
        realms = realms_mod.compose_realms({"炼气": w(30, 2), "练气": w(4, 1)})
        self.assertEqual(len(realms), 1)
        self.assertEqual(realms[0]["name"], "炼气")     # 权重高的留下
        self.assertEqual(realms[0]["first_ch"], 1)      # 首现取更早的那个

    def test_dan_synonyms_prefer_higher_weight(self):
        realms = realms_mod.compose_realms({"结丹": w(7, 40), "金丹": w(2, 50)})
        self.assertEqual([r["name"] for r in realms], ["结丹"])

    def test_ids_are_prefixed_and_unique(self):
        realms = realms_mod.compose_realms(
            {"炼气": w(9, 1), "筑基": w(8, 2), "结丹": w(7, 3)})
        ids = [r["id"] for r in realms]
        self.assertTrue(all(i.startswith("r_") for i in ids), ids)
        self.assertEqual(len(ids), len(set(ids)))

    def test_stages_and_desc_left_empty(self):
        """分层方式因书而异，自动填等于给出看似权威的错误。"""
        realms = realms_mod.compose_realms({"炼气": w(9, 1)})
        self.assertEqual(realms[0]["stages"], [])
        self.assertNotIn("desc", realms[0])

    def test_no_words_yields_empty(self):
        self.assertEqual(realms_mod.compose_realms({}), [])


class ScanPhraseNoiseTest(unittest.TestCase):
    """「引气入体」是动作，不该单独占一境；「引气三层」才是境界写法。"""

    def test_verb_phrase_is_not_counted(self):
        words, _, _ = realms_mod.scan([(1, "他引气入体，踏入修行。")])
        self.assertNotIn("引气", words)

    def test_realm_usage_is_still_counted(self):
        words, _, _ = realms_mod.scan([(1, "他已至引气三层。")])
        self.assertIn("引气", words)
        self.assertEqual(words["引气"]["count"], 1)

    def test_pill_suffix_is_not_a_realm(self):
        """「凝气丹」是丹药名，不能把「凝气」扫成一境。"""
        words, _, _ = realms_mod.scan(
            [(1, "青萝草是炼制凝气丹的主药。他盘膝运转，进入凝气期。")])
        self.assertEqual(words["凝气"]["count"], 1)

    def test_object_suffix_only_has_no_realm(self):
        words, _, _ = realms_mod.scan([(1, "筑基丹与凝气丸各一枚，炼气散三包。")])
        for name in ("筑基", "凝气", "炼气"):
            self.assertNotIn(name, words)


class WriteCommandTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.book = self.dir / "book"
        (self.book / "chapters").mkdir(parents=True)
        self._chapter(1, "他自幼修炼，如今已是炼气三层。炼气之法讲究吐纳。" * 3)
        self._chapter(2, "筑基之后，寿元大涨，他踏入了筑基初期。" * 3)
        self._chapter(3, "结丹期修士一击之下，山岳崩塌。金丹大道，非同小可。" * 3)

    def tearDown(self):
        self.tmp.cleanup()

    def _chapter(self, num, text):
        (self.book / "chapters" / f"ch-{num:04d}.txt").write_text(text, encoding="utf-8")

    def test_write_creates_loadable_realms_json(self):
        proc = run("realms.py", "--book", str(self.book), "write")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        spec = json.loads((self.book / "realms.json").read_text(encoding="utf-8"))
        self.assertIn("realms", spec)                      # 不再是只有统计的候选
        self.assertEqual([r["order"] for r in spec["realms"]], [1, 2, 3])
        self.assertEqual([r["name"] for r in spec["realms"]], ["炼气", "筑基", "结丹"])
        self.assertEqual(spec["power_history"], {})
        # 候选统计仍然保留，用于核对自动排序
        cand = json.loads((self.book / "realms.candidate.json").read_text(encoding="utf-8"))
        self.assertIn("realm_words", cand)

    def test_written_file_passes_own_check(self):
        run("realms.py", "--book", str(self.book), "write")
        proc = run("realms.py", "--book", str(self.book), "check", "realms.json")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("3 个境界", proc.stdout)

    def test_existing_realms_json_is_not_overwritten(self):
        run("realms.py", "--book", str(self.book), "write")
        spec = self.book / "realms.json"
        hand = {"realms": [{"id": "r_qi", "name": "炼气", "order": 1,
                            "stages": ["一层", "二层"]}], "power_history": {}}
        spec.write_text(json.dumps(hand, ensure_ascii=False), encoding="utf-8")

        proc = run("realms.py", "--book", str(self.book), "write")
        self.assertEqual(proc.returncode, 0)
        self.assertIn("已存在，未覆盖", proc.stdout)
        self.assertEqual(json.loads(spec.read_text(encoding="utf-8")), hand)

    def test_force_rebuilds_from_scan(self):
        run("realms.py", "--book", str(self.book), "write")
        (self.book / "realms.json").write_text('{"realms": []}', encoding="utf-8")
        proc = run("realms.py", "--book", str(self.book), "write", "--force")
        self.assertEqual(proc.returncode, 0)
        spec = json.loads((self.book / "realms.json").read_text(encoding="utf-8"))
        self.assertEqual(len(spec["realms"]), 3)

    def test_json_reports_state(self):
        proc = run("realms.py", "--book", str(self.book), "write", "--json")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["command"], "realms write")
        self.assertEqual(data["realms_state"], "written")
        self.assertEqual(len(data["realms"]), 3)
        self.assertEqual([r["order"] for r in data["realms"]], [1, 2, 3])


class NoRealmSystemTest(unittest.TestCase):
    """都市 / 悬疑 / 短篇没有境界词：不写文件，不为凑结构硬造。"""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.book = Path(self.tmp.name) / "book"
        (self.book / "chapters").mkdir(parents=True)
        (self.book / "chapters" / "ch-0001.txt").write_text(
            "他推开门，雨还在下。街角的面馆亮着灯。" * 5, encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def test_no_file_and_explicit_hint(self):
        proc = run("realms.py", "--book", str(self.book), "write")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertFalse((self.book / "realms.json").exists())
        self.assertIn("未生成", proc.stdout)
        self.assertIn("不要为凑结构硬造境界", proc.stdout)

    def test_json_state_is_empty(self):
        proc = run("realms.py", "--book", str(self.book), "write", "--json")
        data = json.loads(proc.stdout)
        self.assertEqual(data["realms_state"], "empty")
        self.assertEqual(data["realms"], [])
        self.assertNotIn("realms_file", data)       # None 字段不落进 JSON


class SingleMergeTest(unittest.TestCase):
    """write 产出的体系要能被 merge 一次读进去，不再需要第二次 merge。"""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.book = Path(self.tmp.name) / "book"
        (self.book / "chapters").mkdir(parents=True)
        texts = ["他已是炼气三层。" * 4, "筑基之后，寿元大涨。" * 4,
                 "结丹期修士，一击山崩。" * 4]
        for i, t in enumerate(texts, 1):
            (self.book / "chapters" / f"ch-{i:04d}.txt").write_text(t, encoding="utf-8")
        self._chunk_meta(len(texts))
        self._batch(len(texts))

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
            "has_front_matter": False, "chapters": chs}, ensure_ascii=False), encoding="utf-8")

    def _batch(self, n):
        (self.book / "out").mkdir(exist_ok=True)
        batch = {
            "entities": [{
                "id": "e_li", "name": "李四", "type": "character", "group": "",
                "parent": None, "aliases": [], "desc": "散修", "first_ch": 1,
                "last_ch": None, "desc_safe": "散修", "attrs": {}, "attrs_safe": {},
                "lore": {}, "lore_by_ch": {}, "ranks": [],
                "power_history": [{"ch": 1, "realm": "r_01", "note": "炼气"},
                                  {"ch": 2, "realm": "r_02", "note": "筑基"}]}],
            "relations": [],
            "chapters": [{"ch": i, "title": f"章{i}", "words": 40, "volume": None,
                          "summary": f"第{i}章的事", "hook": "有异", "hook_type": "悬念",
                          "emotion": "平", "tension": 0.3, "new_entities": [],
                          "new_foreshadows": [], "battles": []} for i in range(1, n + 1)],
            "foreshadows": [], "realms": [], "places": [], "concepts": [],
        }
        (self.book / "out" / "batch-01.json").write_text(
            json.dumps(batch, ensure_ascii=False), encoding="utf-8")

    def test_one_merge_picks_up_generated_system(self):
        self.assertEqual(run("realms.py", "--book", str(self.book), "write").returncode, 0)

        proc = run("merge.py", "--book", str(self.book), "--genre", "仙侠")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("境界体系 3 级（来自 realms.json）", proc.stdout)

        realms = json.loads((self.book / "atlas" / "realms.json").read_text(encoding="utf-8"))
        entities = json.loads((self.book / "atlas" / "entities.json").read_text(encoding="utf-8"))
        self.assertEqual([r["name"] for r in realms], ["炼气", "筑基", "结丹"])
        li = next(e for e in entities if e["name"] == "李四")
        self.assertEqual([p["realm"] for p in li["power_history"]], ["r_01", "r_02"])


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
        self.assertEqual(doc["status"], "needs_attention")
        self.assertEqual(doc["command"], "realms check")
        self.assertTrue(any("找不到体系文件" in e for e in doc["errors"]), doc)


if __name__ == "__main__":
    unittest.main()
