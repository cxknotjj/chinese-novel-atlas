"""lint_batch CLI 的范围边界：--batch 只报本批，--all 才跑跨批并给父 agent 归口。

另外锁住两处接线：--batch 也会读书根 realms.json 做 power_history note 一致性提示；
analyze.md 写明 --batch / --all 的分工与父 agent 收口清单（SKILL.md 不复述）。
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


def run(script, *args):
    return subprocess.run([sys.executable, str(SCRIPTS / script), *args],
                          capture_output=True, text=True, encoding="utf-8")


def good_batch():
    return {
        "entities": [{"id": "e_a", "name": "甲", "type": "character",
                      "aliases": [], "desc": "一名少年"}],
        "places": [{"id": "p_same", "name": "甲界", "parent": None,
                    "level": 1, "branch": "continent"}],
        "chapters": [], "foreshadows": [], "relations": [], "concepts": [],
    }


def bad_batch():
    """单批错误（type 越界）+ 跨批 id 冲突（p_same 指向另一个地名）。"""
    return {
        "entities": [{"id": "e_b", "name": "乙", "type": "badtype",
                      "aliases": [], "desc": "一名少女"}],
        "places": [{"id": "p_same", "name": "乙界", "parent": None,
                    "level": 1, "branch": "continent"}],
        "chapters": [], "foreshadows": [], "relations": [], "concepts": [],
    }


class LintBatchScopeTest(unittest.TestCase):
    def make_book(self, tmp):
        root = Path(tmp)
        (root / "chapters").mkdir()
        (root / "out").mkdir()
        (root / "chunk-meta.json").write_text(
            json.dumps({"chapters_found": 2, "chapters": [{"ch": 1, "words": 8}]},
                       ensure_ascii=False), encoding="utf-8")
        (root / "out" / "batch-01.json").write_text(
            json.dumps(good_batch(), ensure_ascii=False), encoding="utf-8")
        (root / "out" / "batch-02.json").write_text(
            json.dumps(bad_batch(), ensure_ascii=False), encoding="utf-8")
        return root

    def test_batch_mode_reports_only_this_batch(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self.make_book(tmp)
            proc = run("lint_batch.py", "--book", str(root), "--batch", "batch-01")
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            self.assertNotIn("batch-02", proc.stdout)
            self.assertNotIn("跨批检查", proc.stdout)
            self.assertNotIn("地点 id 冲突", proc.stdout)
            self.assertNotIn("badtype", proc.stdout)

    def test_batch_mode_json_has_no_cross_section(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self.make_book(tmp)
            proc = run("lint_batch.py", "--book", str(root), "--batch", "batch-01", "--json")
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            doc = json.loads(proc.stdout[proc.stdout.index("{"):])
            self.assertEqual(doc["mode"], "batch")
            self.assertNotIn("cross", doc)

    def test_important_must_be_bool(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self.make_book(tmp)
            batch = good_batch()
            batch["entities"][0]["important"] = "yes"
            (root / "out" / "batch-01.json").write_text(
                json.dumps(batch, ensure_ascii=False), encoding="utf-8")
            proc = run("lint_batch.py", "--book", str(root), "--batch", "batch-01", "--json")
            self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
            doc = json.loads(proc.stdout[proc.stdout.index("{"):])
            self.assertTrue(any("important 应为布尔值" in e for e in doc["errors"]),
                            doc["errors"])
            batch["entities"][0]["important"] = True
            (root / "out" / "batch-01.json").write_text(
                json.dumps(batch, ensure_ascii=False), encoding="utf-8")
            proc2 = run("lint_batch.py", "--book", str(root), "--batch", "batch-01")
            self.assertEqual(proc2.returncode, 0, proc2.stdout + proc2.stderr)

    def test_generic_alias_is_warning_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self.make_book(tmp)
            batch = good_batch()
            batch["entities"][0]["aliases"] = ["甲老魔", "公子"]
            (root / "out" / "batch-01.json").write_text(
                json.dumps(batch, ensure_ascii=False), encoding="utf-8")
            proc = run("lint_batch.py", "--book", str(root), "--batch", "batch-01", "--json")
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            doc = json.loads(proc.stdout[proc.stdout.index("{"):])
            self.assertEqual(doc["errors"], [])
            warns = [w for w in doc["warnings"] if "确为原文专称可保留" in w]
            self.assertEqual(len(warns), 1, doc["warnings"])
            self.assertIn("别名「公子」", warns[0])
            self.assertNotIn("甲老魔", "".join(doc["warnings"]))

    def test_all_mode_reports_single_and_cross_batch_errors(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self.make_book(tmp)
            proc = run("lint_batch.py", "--book", str(root), "--all")
            self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
            self.assertIn("跨批检查", proc.stdout)
            self.assertIn("地点 id 冲突", proc.stdout)
            self.assertIn("batch-02", proc.stdout)
            self.assertIn("badtype", proc.stdout)
            self.assertIn("batch-01.json: 错误 0", proc.stdout)

    def test_all_mode_json_reports_cross(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self.make_book(tmp)
            proc = run("lint_batch.py", "--book", str(root), "--all", "--json")
            self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
            doc = json.loads(proc.stdout[proc.stdout.index("{"):])
            self.assertEqual(doc["mode"], "all")
            self.assertTrue(doc["cross"]["errors"])
            self.assertTrue(any("地点 id 冲突" in e for e in doc["cross"]["errors"]))

    def test_batch_mode_reads_realms_json_for_note_rule(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "chapters").mkdir()
            (root / "out").mkdir()
            (root / "chunk-meta.json").write_text(
                json.dumps({"chapters_found": 1, "chapters": [{"ch": 1, "words": 8}]},
                           ensure_ascii=False), encoding="utf-8")
            (root / "realms.json").write_text(json.dumps({
                "realms": [
                    {"id": "r_1", "name": "三转", "family": "fam_01"},
                    {"id": "r_2", "name": "五转", "family": "fam_01"},
                ]}, ensure_ascii=False), encoding="utf-8")
            batch = good_batch()
            batch["entities"][0]["power_history"] = [
                {"ch": 1, "realm": "r_2", "stage": "", "note": "三转时突破"}]
            (root / "out" / "batch-01.json").write_text(
                json.dumps(batch, ensure_ascii=False), encoding="utf-8")
            proc = run("lint_batch.py", "--book", str(root), "--batch", "batch-01")
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            self.assertIn("三转", proc.stdout)
            self.assertIn("r_2", proc.stdout)


class LintBatchDocTest(unittest.TestCase):
    def test_scope_and_closing_checklist_documented(self):
        analyze = (ROOT / "skills/novel-atlas/references/analyze.md").read_text(encoding="utf-8")
        self.assertIn("`--batch` 只查本批", analyze)
        self.assertIn("`--all` 只给父 agent 用", analyze)
        for needle in ("alias_name_conflicts", "merge_overrides.json", "validate.py"):
            self.assertIn(needle, analyze)
        line = next(ln for ln in analyze.splitlines() if "父 agent 只做四件事" in ln)
        for needle in ("alias_name_conflicts", "merge_overrides.json", "validate.py"):
            self.assertIn(needle, line, "收口清单应写进「父 agent 只做四件事」那一条")
        lines = (ROOT / "skills/novel-atlas/SKILL.md").read_text(encoding="utf-8").splitlines()
        start = next(i for i, ln in enumerate(lines) if ln.startswith("## 拆书走委派"))
        end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith("## ")),
                   len(lines))
        section = "\n".join(lines[start:end])
        for dup in ("alias_name_conflicts", "merge_overrides.json", "只查本批"):
            self.assertNotIn(dup, section, "委派规则只能写在 analyze.md 第 3 步")


if __name__ == "__main__":
    unittest.main()
