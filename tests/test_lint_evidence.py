"""证据校验前移到 lint_batch 的回归测试。

1.9.0 起 validate.py 会检查 {coordinate, quote}，但错误要到合并后才暴露；
这里锁住批次阶段就能拦住，以及 --all 一次查完所有批次。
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
from novel_atlas.lint import KnownRefs, check  # noqa: E402


def run(*args):
    return subprocess.run([sys.executable, str(SCRIPTS / "lint_batch.py"), *args],
                          capture_output=True, text=True, encoding="utf-8")


def batch(evidence):
    return {"entities": [{"id": "e_a", "name": "甲", "type": "character"},
                         {"id": "e_b", "name": "乙", "type": "character"}],
            "relations": [{"s": "e_a", "t": "e_b", "type": "social",
                           "evidence": evidence}],
            "chapters": [], "foreshadows": []}


class LintEvidenceTest(unittest.TestCase):
    def test_bad_coordinate_is_error(self):
        errors, _ = check(batch([{"coordinate": "ch1:23", "quote": "甲和乙"}]), {}, None)
        self.assertTrue(any("不是 chN / chN:pM" in e for e in errors), errors)

    def test_empty_quote_is_error(self):
        errors, _ = check(batch([{"coordinate": "ch1:p1", "quote": "  "}]), {}, None)
        self.assertTrue(any("quote 为空" in e for e in errors), errors)

    def test_quote_not_found_is_warning(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "ch-0001.txt").write_text("第1章\n甲和乙见面。", encoding="utf-8")
            errors, warnings = check(
                batch([{"coordinate": "ch1:p1", "quote": "不存在的句子"}]), {}, root)
            self.assertEqual(errors, [], errors)
            self.assertTrue(any("原文中找不到" in w for w in warnings), warnings)

    def test_all_checks_every_batch(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "chapters").mkdir()
            (root / "chapters" / "ch-0001.txt").write_text("第1章\n甲和乙见面。", encoding="utf-8")
            out = root / "out"
            out.mkdir()
            good = [{"coordinate": "ch1:p2", "quote": "甲和乙见面。"}]
            (out / "batch-01.json").write_text(
                json.dumps(batch(good), ensure_ascii=False), encoding="utf-8")
            (out / "batch-02.json").write_text(
                json.dumps(batch([{"coordinate": "ch1:23", "quote": "甲和乙"}]),
                           ensure_ascii=False), encoding="utf-8")
            (root / "chunk-meta.json").write_text(
                json.dumps({"chapters_found": 1, "chapters": [{"ch": 1, "words": 8}]},
                           ensure_ascii=False), encoding="utf-8")

            proc = run("--book", str(root), "--all")
            self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
            self.assertIn("batch-02.json", proc.stdout)
            self.assertIn("不是 chN / chN:pM", proc.stdout)
            self.assertIn("全部批次 2", proc.stdout)

            proc_json = run("--book", str(root), "--all", "--json")
            self.assertEqual(proc_json.returncode, 1)
            doc = json.loads(proc_json.stdout)
            self.assertEqual(doc["mode"], "all")
            self.assertEqual(doc["summary"]["batches"], 2)
            self.assertEqual(doc["summary"]["errors"], 1)
            self.assertTrue(any("batch-02.json" in e for e in doc["errors"]))


class LintEndpointTest(unittest.TestCase):
    def test_endpoint_from_earlier_batch_is_known(self):
        b = {"entities": [{"id": "e_a", "name": "甲", "type": "character"}],
             "relations": [{"s": "e_a", "t": "e_old", "type": "social",
                            "evidence": [{"coordinate": "ch1:p1", "quote": "甲和乙"}]}],
             "chapters": [], "foreshadows": []}
        errors, _ = check(b, {}, None, None, known=KnownRefs(ids={"e_old"}))
        self.assertEqual(errors, [], errors)


class LintPlaceLevelTest(unittest.TestCase):
    def batch(self, level):
        return {"entities": [], "relations": [], "chapters": [], "foreshadows": [],
                "places": [
                    {"id": "p_region", "name": "某国", "level": 1, "branch": "continent"},
                    {"id": "p_mount", "name": "某山", "level": level,
                     "branch": "continent", "parent": "p_region"},
                ]}

    def test_mountain_at_l4_is_warned(self):
        errors, warnings = check(self.batch(4), {}, None)
        self.assertEqual(errors, [], errors)
        self.assertTrue(any("应为 L3" in w for w in warnings), warnings)

    def test_mountain_at_l3_is_quiet(self):
        errors, warnings = check(self.batch(3), {}, None)
        self.assertEqual(errors, [], errors)
        self.assertFalse(any("应为 L3" in w for w in warnings), warnings)


class LintGenericAliasTest(unittest.TestCase):
    """职务/称谓别名在批次阶段就提醒，别等 merge 把两个角色并成一个。"""

    def batch(self, aliases):
        return {"entities": [{"id": "e_a", "name": "甲长老", "type": "character",
                              "aliases": aliases}],
                "chapters": [], "foreshadows": []}

    def test_role_alias_is_warned(self):
        errors, warnings = check(self.batch(["大长老"]), {}, None)
        self.assertEqual(errors, [], errors)
        self.assertTrue(any("泛称不要写进 aliases" in w for w in warnings), warnings)

    def test_proper_alias_is_quiet(self):
        errors, warnings = check(self.batch(["甲老魔"]), {}, None)
        self.assertEqual(errors, [], errors)
        self.assertFalse(any("泛称不要写进 aliases" in w for w in warnings), warnings)


if __name__ == "__main__":
    unittest.main()
