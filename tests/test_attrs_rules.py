"""attrs.rules.txt 声明式属性治理：文本解析、键归一、临时键剔除、attrs_by_ch 快照与 merge/lint 回归。

覆盖：文本格式解析与报错、声明校验、clean_attrs 归一/剔除/严格模式、按章快照同键覆盖、
lint 未声明键提示、merge 端到端（有声明归一与快照、无声明行为不变、重跑字节一致）、cutoff 按进度投影。
"""

from __future__ import annotations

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

from novel_atlas.attrs_rules import (attach_attrs_by_ch, clean_attrs,  # noqa: E402
                                     derive_attrs_by_ch, load_rules, parse_rules_text,
                                     suggest_candidates, validate_rules)
from novel_atlas.cutoff import filter_data  # noqa: E402
from novel_atlas.lint import check  # noqa: E402


def run(script, *args):
    return subprocess.run([sys.executable, str(SCRIPTS / script), *args],
                          capture_output=True, text=True, encoding="utf-8")


def rules_fixture():
    return {
        "schema": "attrs-rules/1",
        "canon": [
            {"key": "门派", "aliases": ["宗门"], "kind": "stable"},
            {"key": "修为", "aliases": ["境界"], "kind": "stable"},
            {"key": "身份", "kind": "stable"},
        ],
        "transient": ["状态", "处境"],
        "drop": [],
        "strict": False,
    }


def rules_text():
    return (
        "# attrs-rules/1\n"
        "[canon]\n"
        "门派 = 宗门\n"
        "修为 = 境界\n"
        "身份\n"
        "[transient]\n"
        "状态\n"
        "处境\n"
    )


class ParseRulesTextTest(unittest.TestCase):
    def test_full_text_parses_to_rule_dict(self):
        text = (
            "# attrs-rules/1\n"
            "# 注释行\n"
            "\n"
            "[canon]\n"
            "门派 = 宗门, 宗派\n"
            "修为 = 境界、道行\n"
            "身份\n"
            "[transient]\n"
            "状态\n"
            "伤势 = 受伤\n"
            "[drop]\n"
            "旧键\n"
            "[strict]\n"
            "true\n"
        )
        got, problems = parse_rules_text(text)
        self.assertEqual(problems, [])
        self.assertEqual(got, {
            "schema": "attrs-rules/1",
            "canon": [
                {"key": "门派", "aliases": ["宗门", "宗派"], "kind": "stable"},
                {"key": "修为", "aliases": ["境界", "道行"], "kind": "stable"},
                {"key": "身份", "kind": "stable"},
                {"key": "伤势", "aliases": ["受伤"], "kind": "transient"},
            ],
            "transient": ["状态"],
            "drop": ["旧键"],
            "strict": True,
        })

    def test_minimal_text_matches_fixture(self):
        got, problems = parse_rules_text(rules_text())
        self.assertEqual(problems, [])
        self.assertEqual(got, rules_fixture())

    def test_problem_lines_are_reported(self):
        cases = [
            ("[canon]\n身份\n", "首行"),
            ("# attrs-rules/2\n[canon]\n身份\n", "首行"),
            ("# attrs-rules/1\n身份\n", "不在任何节"),
            ("# attrs-rules/1\n[foo]\n身份\n", "未知节"),
            ("# attrs-rules/1\n[canon]\n身份\n[canon]\n门派\n", "重复"),
            ("# attrs-rules/1\n[canon]\n身份\n身份\n", "重复"),
            ("# attrs-rules/1\n[canon]\n= 宗门\n", "缺少键名"),
            ("# attrs-rules/1\n[canon]\n门派 = \n", "别名不能为空"),
            ("# attrs-rules/1\n[canon]\n门派 = 宗门,\n", "别名不能为空"),
            ("# attrs-rules/1\n[drop]\n旧键 = 别\n", "不支持别名"),
            ("# attrs-rules/1\n[strict]\nyes\n", "true / false"),
            ("# attrs-rules/1\n[strict]\ntrue\nfalse\n", "只能写一行"),
        ]
        for text, keyword in cases:
            with self.subTest(text=text):
                _, problems = parse_rules_text(text)
                self.assertTrue(any(keyword in p for p in problems), problems)
                self.assertTrue(any("第 " in p for p in problems), problems)


class ValidateRulesTest(unittest.TestCase):
    def test_valid_rules_pass(self):
        self.assertEqual(validate_rules(rules_fixture()), [])

    def test_bad_schema(self):
        r = rules_fixture()
        r["schema"] = "attrs-rules/2"
        self.assertTrue(any("schema" in p for p in validate_rules(r)))

    def test_duplicate_canon_key(self):
        r = rules_fixture()
        r["canon"].append({"key": "身份", "kind": "stable"})
        self.assertTrue(any("重复" in p for p in validate_rules(r)))

    def test_bad_kind(self):
        r = rules_fixture()
        r["canon"][0]["kind"] = "weird"
        self.assertTrue(any("kind" in p for p in validate_rules(r)))

    def test_bad_aliases(self):
        r = rules_fixture()
        r["canon"][0]["aliases"] = "宗门"
        self.assertTrue(any("aliases" in p for p in validate_rules(r)))

    def test_load_rules_absent_returns_none(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertIsNone(load_rules(Path(tmp)))

    def test_load_rules_reads_text_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "attrs.rules.txt").write_text(rules_text(), encoding="utf-8")
            self.assertEqual(load_rules(Path(tmp)), rules_fixture())

    def test_load_rules_rejects_bad_text_with_line(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "attrs.rules.txt").write_text(
                "# attrs-rules/1\n[canon]\n身份\n身份\n", encoding="utf-8")
            with self.assertRaises(SystemExit) as ctx:
                load_rules(Path(tmp))
            self.assertIn("第 4 行", str(ctx.exception))

    def test_load_rules_rejects_legacy_json_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "attrs.rules.json").write_text(
                json.dumps(rules_fixture(), ensure_ascii=False), encoding="utf-8")
            with self.assertRaises(SystemExit) as ctx:
                load_rules(Path(tmp))
            msg = str(ctx.exception)
            self.assertIn("attrs.rules.json", msg)
            self.assertIn("attrs.rules.txt", msg)


class CleanAttrsTest(unittest.TestCase):
    def test_no_rules_returns_copy(self):
        attrs = {"身份": "甲", "状态": "伤"}
        got = clean_attrs(attrs, None)
        self.assertEqual(got, attrs)
        self.assertIsNot(got, attrs)

    def test_alias_normalized_and_transient_removed(self):
        got = clean_attrs({"宗门": "某宗", "身份": "弟子", "状态": "伤", "处境": "危"}, rules_fixture())
        self.assertEqual(got, {"门派": "某宗", "身份": "弟子"})

    def test_canonical_key_wins_over_alias(self):
        got = clean_attrs({"门派": "旧宗", "宗门": "新宗"}, rules_fixture())
        self.assertEqual(got, {"门派": "旧宗"})

    def test_undeclared_kept_unless_strict(self):
        attrs = {"身份": "甲", "外观": "白衣"}
        self.assertIn("外观", clean_attrs(attrs, rules_fixture()))
        strict = rules_fixture()
        strict["strict"] = True
        self.assertEqual(clean_attrs(attrs, strict), {"身份": "甲"})

    def test_generic_keys_allowed_in_strict(self):
        strict = rules_fixture()
        strict["strict"] = True
        self.assertEqual(clean_attrs({"所属": "某地"}, strict), {"所属": "某地"})


class DeriveSnapshotTest(unittest.TestCase):
    def _batches(self):
        b1 = {"chapters": [{"ch": i} for i in range(1, 11)],
              "entities": [
                  {"id": "e_a", "name": "甲", "first_ch": 3,
                   "attrs": {"身份": "弟子", "宗门": "某宗", "状态": "伤"}},
              ]}
        b2 = {"chapters": [{"ch": i} for i in range(11, 21)],
              "entities": [
                  {"id": "e_a", "name": "甲", "first_ch": 12,
                   "attrs": {"身份": "长老", "门派": "新宗"}},
              ]}
        b3 = {"chapters": [{"ch": i} for i in range(21, 31)],
              "entities": [
                  {"id": "e_a", "name": "甲", "first_ch": 25,
                   "attrs": {"身份": "长老"}},
              ]}
        return [("batch-01.json", b1), ("batch-02.json", b2), ("batch-03.json", b3)]

    def test_snapshot_only_on_change_and_latest_value(self):
        snaps = derive_attrs_by_ch(self._batches(), rules_fixture(), lambda r: r.get("id"))
        self.assertEqual(snaps["e_a"], {
            "3": {"身份": "弟子", "门派": "某宗"},
            "12": {"身份": "长老", "门派": "新宗"},
        })
        # 第三批无变化不记节点；transient / alias 不出现在快照里
        self.assertNotIn("状态", json.dumps(snaps, ensure_ascii=False))
        self.assertNotIn("宗门", json.dumps(snaps, ensure_ascii=False))

    def test_first_ch_outside_batch_falls_back_to_batch_start(self):
        batches = [("batch-02.json", {
            "chapters": [{"ch": i} for i in range(11, 21)],
            "entities": [{"id": "e_a", "name": "甲", "first_ch": 99,
                          "attrs": {"身份": "弟子"}}],
        })]
        snaps = derive_attrs_by_ch(batches, rules_fixture(), lambda r: r.get("id"))
        self.assertEqual(list(snaps["e_a"]), ["11"])

    def test_unresolved_entity_skipped(self):
        batches = [("batch-01.json", {
            "chapters": [{"ch": i} for i in range(1, 11)],
            "entities": [{"id": None, "name": "无名", "first_ch": 1,
                          "attrs": {"身份": "路人"}}],
        })]
        self.assertEqual(derive_attrs_by_ch(batches, rules_fixture(), lambda r: None), {})


class AttachTest(unittest.TestCase):
    def test_attach_sets_sorted_attrs_by_ch_and_latest_attrs(self):
        batches = [
            ("batch-01.json", {"chapters": [{"ch": 1}],
                               "entities": [{"id": "e_old", "name": "甲", "first_ch": 1,
                                             "attrs": {"身份": "弟子"}}]}),
            ("batch-02.json", {"chapters": [{"ch": 11}],
                               "entities": [{"id": "e_old", "name": "甲", "first_ch": 11,
                                             "attrs": {"身份": "长老"}}]}),
        ]
        ents = [{"id": "e_a", "name": "甲", "attrs": {"身份": "长老"}}]
        n = attach_attrs_by_ch(ents, batches, rules_fixture(),
                               {"e_old": "e_a"}, {"甲": "e_a"})
        self.assertEqual(n, 1)
        self.assertEqual(list(ents[0]["attrs_by_ch"]), ["1", "11"])
        self.assertEqual(ents[0]["attrs_by_ch"]["11"], {"身份": "长老"})


class SuggestTest(unittest.TestCase):
    def test_transient_and_synonym_candidates(self):
        b = {"chapters": [{"ch": 1}], "entities": [
            {"name": "甲", "attrs": {"状态": "伤", "修为": "一层", "境界": "一层"}},
            {"name": "乙", "attrs": {"修为": "二层", "境界": "二层"}},
            {"name": "丙", "attrs": {"修为": "三层", "境界": "三层"}},
        ]}
        got = suggest_candidates([("batch-01.json", b)])
        self.assertIn("状态", got["transient"])
        self.assertIn(["修为", "境界"], got["synonyms"])


class LintTest(unittest.TestCase):
    def _batch(self, attrs):
        return {"entities": [{"id": "e_a", "name": "甲", "type": "character",
                              "group": "某宗", "aliases": [],
                              "first_ch": 1, "attrs": attrs}]}

    def test_undeclared_key_warns_with_rules(self):
        errs, warns = check(self._batch({"身份": "甲", "外观": "白衣"}), {},
                            None, attrs_rules=rules_fixture())
        self.assertEqual(errs, [])
        self.assertTrue(any("外观" in w and "attrs.rules.txt" in w for w in warns), warns)

    def test_declared_alias_transient_and_generic_do_not_warn(self):
        errs, warns = check(self._batch({"身份": "甲", "宗门": "某宗", "状态": "伤",
                                        "所属": "某地"}), {},
                            None, attrs_rules=rules_fixture())
        self.assertEqual(errs, [])
        self.assertEqual(warns, [])

    def test_no_rules_no_warning(self):
        errs, warns = check(self._batch({"外观": "白衣"}), {}, None)
        self.assertEqual(errs, [])
        self.assertEqual(warns, [])


class MergeE2ETest(unittest.TestCase):
    def make_book(self, root: Path, *, rules=True):
        out = root / "out"
        out.mkdir(parents=True)
        (root / "chunk-meta.json").write_text(json.dumps({
            "source": "示例.txt", "chapters_found": 20, "total_chars": 2000,
            "chapters": [{"ch": i, "words": 100} for i in range(1, 21)],
        }, ensure_ascii=False), encoding="utf-8")
        b1 = {
            "entities": [
                {"id": "e_han", "name": "韩立", "type": "character", "group": "七玄门",
                 "aliases": [], "desc": "少年", "first_ch": 1,
                 "attrs": {"身份": "记名弟子", "宗门": "七玄门", "状态": "受伤"}},
            ],
            "relations": [], "foreshadows": [], "realms": [], "places": [], "concepts": [],
            "chapters": [{"ch": i, "title": f"第{i}章", "words": 100, "summary": "事",
                          "hook": "", "hook_type": "悬念", "emotion": "平", "tension": 0.4,
                          "new_entities": ["e_han"] if i == 1 else [],
                          "new_foreshadows": [], "battles": []} for i in range(1, 11)],
        }
        b2 = {
            "entities": [
                {"id": "e_han", "name": "韩立", "type": "character", "group": "七玄门",
                 "aliases": [], "desc": "少年", "first_ch": 12,
                 "attrs": {"身份": "长老", "门派": "黄枫谷"}},
            ],
            "relations": [], "foreshadows": [], "realms": [], "places": [], "concepts": [],
            "chapters": [{"ch": i, "title": f"第{i}章", "words": 100, "summary": "事",
                          "hook": "", "hook_type": "悬念", "emotion": "平", "tension": 0.4,
                          "new_entities": [], "new_foreshadows": [], "battles": []}
                         for i in range(11, 21)],
        }
        (out / "batch-01.json").write_text(json.dumps(b1, ensure_ascii=False), encoding="utf-8")
        (out / "batch-02.json").write_text(json.dumps(b2, ensure_ascii=False), encoding="utf-8")
        if rules:
            (root / "attrs.rules.txt").write_text(rules_text(), encoding="utf-8")

    def test_merge_applies_rules_and_snapshots(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "book"
            self.make_book(root)
            proc = run("merge.py", "--book", str(root))
            self.assertEqual(proc.returncode, 0, proc.stderr or proc.stdout)
            ents = json.loads((root / "atlas" / "entities.json").read_text(encoding="utf-8"))
            han = next(e for e in ents if e["id"] == "e_han")
            self.assertEqual(han["attrs"], {"身份": "长老", "门派": "黄枫谷"})
            self.assertNotIn("状态", han["attrs"])
            self.assertEqual(han["attrs_by_ch"], {
                "1": {"身份": "记名弟子", "门派": "七玄门"},
                "12": {"身份": "长老", "门派": "黄枫谷"},
            })
            proc = run("validate.py", "--book", str(root))
            self.assertEqual(proc.returncode, 0, proc.stdout)

            # 按阅读进度投影：ch5 只看到第一段属性，ch15 看到最新值
            from novel_atlas.store import load_atlas
            data = load_atlas(root, ("meta", "entities", "chapters", "relations", "places",
                                     "concepts", "realms", "foreshadows", "volumes",
                                     "families", "view_index"))
            early = next(e for e in filter_data(data, 5)["entities"] if e["id"] == "e_han")
            self.assertEqual(early["attrs"], {"身份": "记名弟子", "门派": "七玄门"})
            self.assertEqual(early["_text_safety"]["attrs"], "safe")
            late = next(e for e in filter_data(data, 15)["entities"] if e["id"] == "e_han")
            self.assertEqual(late["attrs"], {"身份": "长老", "门派": "黄枫谷"})

            # 重跑 merge 字节一致
            before = (root / "atlas" / "entities.json").read_bytes()
            proc = run("merge.py", "--book", str(root))
            self.assertEqual(proc.returncode, 0, proc.stderr or proc.stdout)
            self.assertEqual(before, (root / "atlas" / "entities.json").read_bytes())

    def test_without_rules_behavior_unchanged(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "book"
            self.make_book(root, rules=False)
            proc = run("merge.py", "--book", str(root))
            self.assertEqual(proc.returncode, 0, proc.stderr or proc.stdout)
            ents = json.loads((root / "atlas" / "entities.json").read_text(encoding="utf-8"))
            han = next(e for e in ents if e["id"] == "e_han")
            self.assertEqual(han["attrs"], {"身份": "长老", "宗门": "七玄门",
                                            "状态": "受伤", "门派": "黄枫谷"})
            self.assertNotIn("attrs_by_ch", han)



NODE = shutil.which("node")


def _js_cut(data, cutoff):
    src = (ROOT / "template" / "00-foundation.js").read_text(encoding="utf-8")
    start = src.index("function maxChapter(data) {")
    fn = src[start:src.index("  // let 而非 const")]
    script = (fn + "\nconst input = " + json.dumps(data, ensure_ascii=False)
              + ";\nprocess.stdout.write(JSON.stringify(cutForReader(input, "
              + str(cutoff) + ")));")
    proc = subprocess.run([NODE, "-"], input=script, capture_output=True,
                          text=True, encoding="utf-8")
    if proc.returncode != 0:
        raise AssertionError(f"cutForReader 执行失败：\n{proc.stderr}")
    return json.loads(proc.stdout)


def _progress_sample():
    return {
        "meta": {"title": "测试书", "chapters": 30, "coverage": {"chapters_done": 25}},
        "chapters": [{"ch": 1, "title": "一"}, {"ch": 25, "title": "二十五"}],
        "entities": [{
            "id": "e_a", "name": "甲", "type": "character", "group": "g",
            "first_ch": 1, "aliases": [], "desc": "简介",
            "attrs": {"身份": "长老", "门派": "新宗"},
            "attrs_by_ch": {
                "1": {"身份": "弟子", "门派": "旧宗"},
                "12": {"身份": "长老", "门派": "新宗"},
            },
        }],
        "relations": [], "foreshadows": [], "knowledge": [], "places": [],
        "spatial_relations": [], "concepts": [], "realms": [], "volumes": [],
    }


@unittest.skipIf(NODE is None, "没有 node：无法执行 viewer 的投影函数")
class AttrsProgressParityTest(unittest.TestCase):
    def test_python_and_js_pick_same_snapshot(self):
        for cutoff in (5, 15):
            with self.subTest(cutoff=cutoff):
                py = next(e for e in filter_data(_progress_sample(), cutoff)["entities"]
                          if e["id"] == "e_a")
                js = next(e for e in _js_cut(_progress_sample(), cutoff)["entities"]
                          if e["id"] == "e_a")
                self.assertEqual(py["attrs"], js["attrs"])
                self.assertEqual(py["_text_safety"]["attrs"], "safe")
                self.assertEqual(js["_text_safety"]["attrs"], "safe")


if __name__ == "__main__":
    unittest.main()
