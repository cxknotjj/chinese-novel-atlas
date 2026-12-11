"""eval/score.py：评分记录能不能正确配对、落盘与报错。"""

import contextlib
import importlib.util
import io
import json
import shutil
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def load_score():
    spec = importlib.util.spec_from_file_location("score_tool", ROOT / "eval" / "score.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class ScoreRecordTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.book = self.dir / "书"
        (self.book / "chapters").mkdir(parents=True)
        (self.book / "chapters" / "ch-0001.txt").write_text(
            "甲走出某谷。\n", encoding="utf-8")
        gold = {
            "schema": "atlas-gold/1", "book": "测试书", "range": [1, 1],
            "chapters": [{"ch": 1, "title": "山边小村"}],
            "entities": [{"name": "甲", "type": "character", "first_ch": 1}],
            "places": [], "relations": [], "foreshadows": [], "realms": [],
        }
        self.gold = self.dir / "gold.json"
        self.gold.write_text(json.dumps(gold, ensure_ascii=False), encoding="utf-8")
        data = {
            "meta": {"title": "测试书"},
            "chapters": [{"ch": 1, "title": "山边小村"}],
            "entities": [{"id": "e_1", "name": "甲", "type": "character", "first_ch": 1}],
            "places": [], "relations": [], "foreshadows": [], "realms": [],
            "concepts": [], "families": [], "excluded": [], "view_index": [],
            "knowledge": {}, "volumes": [], "spatial": {},
        }
        atlas = self.book / "atlas"
        atlas.mkdir(parents=True)
        (atlas / "manifest.json").write_text("{}", encoding="utf-8")
        for name, value in data.items():
            (atlas / f"{name}.json").write_text(
                json.dumps(value, ensure_ascii=False), encoding="utf-8")
        self.out = self.dir / "runs"
        self.score = load_score()

    def tearDown(self):
        self.tmp.cleanup()

    def cli(self, *argv):
        with contextlib.redirect_stdout(io.StringIO()), \
                contextlib.redirect_stderr(io.StringIO()):
            return self.score.main(["--book", str(self.book), "--gold", str(self.gold),
                                    "--out", str(self.out), *argv])

    def test_writes_record_and_latest(self):
        self.assertEqual(self.cli(), 0)
        record = json.loads((self.out / "测试书-1.json").read_text(encoding="utf-8"))
        self.assertEqual(record["schema"], "score/1")
        self.assertEqual(record["book"], "测试书")
        self.assertEqual(record["report"]["limit"], 1)
        self.assertTrue(Path(record["candidate"]["path"]).is_absolute())
        self.assertTrue(record["candidate"]["sha256"])
        latest = json.loads((self.out / "latest.json").read_text(encoding="utf-8"))
        self.assertEqual(latest["runs"]["测试书"]["chapters"], 100.0)
        self.assertEqual(latest["runs"]["测试书"]["entities"]["recall"], 100.0)

    def test_missing_candidate_fails(self):
        shutil.rmtree(self.book / "atlas")
        self.assertEqual(self.cli(), 1)
        self.assertFalse((self.out / "测试书-1.json").exists())

    def test_unknown_book_without_gold_exits(self):
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            self.score.main(["--book", str(self.book), "--out", str(self.out)])

    def test_limit_override_lands_in_filename(self):
        self.assertEqual(self.cli("--limit", "1"), 0)
        self.assertTrue((self.out / "测试书-1.json").is_file())


if __name__ == "__main__":
    unittest.main()
