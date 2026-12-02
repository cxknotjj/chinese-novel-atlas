"""catalog.py：从已写批次生成规范 id 目录，供后续批次复用。"""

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


def run(*args):
    return subprocess.run([sys.executable, str(SCRIPTS / "catalog.py"), *args],
                          capture_output=True, text=True, encoding="utf-8")


def make_book(tmp):
    root = Path(tmp)
    out = root / "out"
    out.mkdir()
    b1 = {
        "entities": [{"id": "e_han", "name": "韩立", "type": "character",
                      "aliases": ["韩老魔"], "first_ch": 1}],
        "relations": [], "chapters": [],
        "foreshadows": [
            {"id": "f_pill", "content": "神秘小瓶尚未解开", "plant_ch": 1},
            {"id": "f_other", "content": "木牌上刻着一个砚字", "plant_ch": 2},
        ],
    }
    b2 = {
        "entities": [{"id": "e_han2", "name": "韩立", "type": "character",
                      "aliases": ["韩跑跑"], "first_ch": 1}],
        "relations": [], "chapters": [],
        "foreshadows": [
            {"id": "f_pill", "content": "神秘小瓶尚未解开", "plant_ch": 1,
             "payoff_ch": 10},
        ],
    }
    (out / "batch-01.json").write_text(json.dumps(b1, ensure_ascii=False), encoding="utf-8")
    (out / "batch-02.json").write_text(json.dumps(b2, ensure_ascii=False), encoding="utf-8")
    return root


class CatalogTest(unittest.TestCase):
    def test_dry_run_uses_canonical_ids_and_open_foreshadows(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_book(tmp)
            text, counts, _ = catalog.build(root, "batch-03")
            self.assertIn("e_han｜韩立｜character", text, text)
            self.assertIn("韩老魔", text)
            self.assertNotIn("e_han2｜", text, "重复批次里的别名 id 不该进目录")
            self.assertIn("f_other", text)
            self.assertNotIn("f_pill", text, "已回收的伏笔不该列为未回收")
            self.assertIn("catalog-hash:", text)
            self.assertEqual(counts["batches"], 2)
            self.assertEqual(counts["entities"], 1)
            self.assertEqual(counts["open_foreshadows"], 1)
            self.assertFalse((root / "data.json").exists(), "dry-run 不能写 data.json")

    def test_before_filters_batches(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_book(tmp)
            text, counts, _ = catalog.build(root, "batch-02")
            self.assertIn("f_pill", text)
            self.assertEqual(counts["batches"], 1)

    def test_cli_json_and_out(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_book(tmp)
            proc = run("--book", str(root), "--json")
            self.assertEqual(proc.returncode, 0, proc.stderr)
            doc = json.loads(proc.stdout)
            self.assertEqual(doc["command"], "catalog")
            self.assertEqual(doc["counts"]["entities"], 1)
            self.assertIn("e_han｜韩立", doc["catalog"])

            proc = run("--book", str(root), "--out", "catalog.md")
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertIn("目录已写入", proc.stdout)
            self.assertIn("韩立", (root / "catalog.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
