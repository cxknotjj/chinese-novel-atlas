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
        "entities": [{"id": "e_han", "name": "甲", "type": "character",
                      "aliases": ["甲老魔"], "first_ch": 1}],
        "relations": [], "chapters": [],
        "places": [
            {"id": "p_valley", "name": "甲谷", "level": 2, "branch": "continent"},
        ],
        "foreshadows": [
            {"id": "f_pill", "content": "神秘小瓶尚未解开", "plant_ch": 1},
            {"id": "f_other", "content": "木牌上刻着一个砚字", "plant_ch": 2},
        ],
    }
    b2 = {
        "entities": [{"id": "e_han2", "name": "甲", "type": "character",
                      "aliases": ["甲跑跑"], "first_ch": 1}],
        "relations": [], "chapters": [],
        "places": [
            {"id": "p_valley2", "name": "甲谷", "level": 2, "branch": "continent"},
            {"id": "p_cave", "name": "甲洞", "parent": "p_valley2",
             "level": 4, "branch": "continent"},
        ],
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
            self.assertIn("甲｜character｜", text, text)
            self.assertIn("e_han", text, text)
            self.assertIn("甲老魔", text)
            self.assertNotIn("e_han2｜", text, "重复批次里的别名 id 不该进目录")
            self.assertIn("f_other", text)
            self.assertNotIn("f_pill", text, "已回收的伏笔不该列为未回收")
            self.assertIn("p_valley｜甲谷｜L2", text, "地点目录要给后续批次复用 id")
            self.assertNotIn("p_valley2", text, "同名地点的新 id 不该进目录")
            self.assertIn("p_cave｜甲洞｜L4", text)
            self.assertIn("catalog-hash:", text)
            self.assertEqual(counts["batches"], 2)
            self.assertEqual(counts["entities"], 1)
            self.assertEqual(counts["places"], 2)
            self.assertEqual(counts["open_foreshadows"], 1)
            self.assertFalse((root / "atlas").exists(), "dry-run 不能写 atlas")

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
            self.assertIn("甲｜character｜", doc["catalog"])
            self.assertIn("e_han", doc["catalog"])

            # --out 的相对路径按当前工作目录解析，与 build.py / export.py 一致；
            # 不能落到书目录（旧行为），否则同一套命令里两个 --out 语义不同。
            with tempfile.TemporaryDirectory() as cwd:
                proc = subprocess.run(
                    [sys.executable, str(SCRIPTS / "catalog.py"),
                     "--book", str(root), "--out", "catalog.md"],
                    capture_output=True, text=True, encoding="utf-8", cwd=cwd)
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertIn("目录已写入", proc.stdout)
                self.assertTrue((Path(cwd) / "catalog.md").is_file())
                self.assertIn("甲", (Path(cwd) / "catalog.md").read_text(encoding="utf-8"))
                self.assertFalse((root / "catalog.md").exists())

    def test_first_batch_before_any_batch_is_written(self):
        """写第 1 批之前取目录是一次真实调用：不能退出码 1、也不能不产文件。

        analyze 第 3 步和 SKILL.md 最短路径的第一条 catalog 命令就是
        `--before batch-01`；那时 `out/` 还是空的，旧实现在这里直接
        SystemExit("out 下没有 batch-*.json")，`&&` 串联的后续步骤全断。
        """
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "out").mkdir()
            with tempfile.TemporaryDirectory() as cwd:
                proc = subprocess.run(
                    [sys.executable, str(SCRIPTS / "catalog.py"),
                     "--book", str(root), "--before", "batch-01",
                     "--out", "catalog.md"],
                    capture_output=True, text=True, encoding="utf-8", cwd=cwd)
                self.assertEqual(proc.returncode, 0, proc.stderr)
                text = (Path(cwd) / "catalog.md").read_text(encoding="utf-8")
            self.assertIn("读入批次 0", text)
            self.assertIn("（暂无已登场实体）", text)
            self.assertIn("（暂无）", text)



if __name__ == "__main__":
    unittest.main()
