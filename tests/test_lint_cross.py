"""跨批次校验：批内合法、合起来冲突的规则（lint_batch --all / merge 门禁）。"""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import _bootstrap  # noqa: E402,F401
from novel_atlas.lint import KnownRefs, check, check_cross_batch  # noqa: E402
from novel_atlas.names import entity_id, norm  # noqa: E402


def place(pid, name, parent=None):
    return {"id": pid, "name": name, "parent": parent, "level": 3, "branch": "continent"}


class CrossBatchTest(unittest.TestCase):
    def test_same_id_on_two_names_is_error(self):
        pairs = [("b1", {"places": [place("p_same", "甲山")]}),
                 ("b2", {"places": [place("p_same", "乙山")]})]
        errors, _ = check_cross_batch(pairs)
        self.assertTrue(any("地点 id 冲突" in e and "p_same" in e for e in errors))

    def test_same_id_same_name_is_fine(self):
        """同一地点在多批各写一次是正常抽取结果，不能误报。"""
        pairs = [("b1", {"places": [place("p_a", "甲山")]}),
                 ("b2", {"places": [place("p_a", "甲山")]})]
        errors, warnings = check_cross_batch(pairs)
        self.assertEqual(errors, [])
        self.assertEqual(warnings, [])

    def test_name_with_two_ids_warns(self):
        pairs = [("b1", {"places": [place("p_a", "甲山")]}),
                 ("b2", {"places": [place("p_b", "甲山")]})]
        errors, warnings = check_cross_batch(pairs)
        self.assertEqual(errors, [])
        self.assertTrue(any("甲山" in w and "p_a" in w and "p_b" in w for w in warnings))

    def test_unresolvable_parent_is_error(self):
        """merge 对解析不到的 parent 会静默置空，必须在合并前拦下。"""
        pairs = [("b1", {"places": [place("p_a", "甲山", parent="p_missing")]})]
        errors, _ = check_cross_batch(pairs)
        self.assertTrue(any("parent=p_missing" in e for e in errors))

    def test_parent_by_id_or_name_is_fine(self):
        pairs = [("b1", {"places": [place("p_a", "甲山")]}),
                 ("b2", {"places": [place("p_b", "乙山", parent="p_a"),
                                    place("p_c", "丙山", parent="甲山")]})]
        errors, _ = check_cross_batch(pairs)
        self.assertEqual(errors, [])

    def test_parent_by_entity_id_is_error(self):
        """parent 只表达地理包含；势力归属写 attrs.所属势力，不能写实体 id。"""
        pairs = [("b1", {"entities": [{"id": "e_sect", "name": "某宗"}],
                         "places": [place("p_a", "甲山", parent="e_sect")]})]
        errors, _ = check_cross_batch(pairs)
        self.assertTrue(any("parent=e_sect" in e and "实体 id" in e for e in errors))

    def test_id_reused_across_collections_is_error(self):
        pairs = [("b1", {"entities": [{"id": "x_shared", "name": "某人"}],
                         "places": [place("x_shared", "甲山")]})]
        errors, _ = check_cross_batch(pairs)
        self.assertTrue(any("跨表重名" in e and "x_shared" in e for e in errors))


class SingleBatchKnownIdsTest(unittest.TestCase):
    """单批校验也要认前面批次建立的实体，否则第二批起跨批引用全报假错。"""

    def _book(self, root: Path):
        out = root / "out"
        out.mkdir(parents=True)
        (root / "chunk-meta.json").write_text(
            json.dumps({"chapters": []}, ensure_ascii=False), encoding="utf-8")
        (out / "batch-01.json").write_text(json.dumps({
            "entities": [{"id": "e_shenyan", "name": "沈炎", "type": "character"}],
        }, ensure_ascii=False), encoding="utf-8")
        (out / "batch-02.json").write_text(json.dumps({
            "entities": [{"id": "e_su", "name": "苏某", "type": "character"}],
            "relations": [{"s": "e_su", "t": "e_shenyan", "type": "social",
                           "evidence": [{"coordinate": "ch1", "quote": "苏某拜入沈炎门下。"}]}],
        }, ensure_ascii=False), encoding="utf-8")
        return root

    def test_batch_accepts_entity_from_other_batch(self):
        with tempfile.TemporaryDirectory() as td:
            book = self._book(Path(td))
            r = subprocess.run(
                [sys.executable, str(ROOT / "scripts" / "lint_batch.py"),
                 "--book", str(book), "--batch", "batch-02", "--no-log"],
                capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertNotIn("不在本批实体中", r.stdout)

    def _blank_id_book(self, root: Path, target: str):
        out = root / "out"
        out.mkdir(parents=True)
        (root / "chunk-meta.json").write_text(
            json.dumps({"chapters": []}, ensure_ascii=False), encoding="utf-8")
        (out / "batch-01.json").write_text(json.dumps({
            "entities": [{"name": "沈炎", "type": "character"}],
        }, ensure_ascii=False), encoding="utf-8")
        (out / "batch-02.json").write_text(json.dumps({
            "entities": [{"id": "e_su", "name": "苏某", "type": "character"}],
            "relations": [{"s": "e_su", "t": target, "type": "social",
                           "evidence": [{"coordinate": "ch1", "quote": "苏某拜入沈炎门下。"}]}],
        }, ensure_ascii=False), encoding="utf-8")
        return root

    def _run_batch(self, book: Path, batch: str):
        return subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "lint_batch.py"),
             "--book", str(book), "--batch", batch, "--no-log"],
            capture_output=True, text=True, encoding="utf-8")

    def test_batch_accepts_blank_id_entity_by_name(self):
        """第 1 批留空 id，第 2 批按模板直接写正名，不能判成引用不存在。"""
        with tempfile.TemporaryDirectory() as td:
            book = self._blank_id_book(Path(td), "沈炎")
            r = self._run_batch(book, "batch-02")
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertNotIn("relation_endpoint_unknown", r.stdout)

    def test_batch_accepts_blank_id_entity_by_derived_id(self):
        """catalog 打印的派生 id 也要能当跨批引用。"""
        with tempfile.TemporaryDirectory() as td:
            book = self._blank_id_book(Path(td), entity_id("沈炎", "character"))
            r = self._run_batch(book, "batch-02")
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertNotIn("relation_endpoint_unknown", r.stdout)

    def test_ambiguous_cross_batch_name_still_errors(self):
        """同名不同类型在 merge 里也是歧义，自检不能放行。"""
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            out = root / "out"
            out.mkdir(parents=True)
            (root / "chunk-meta.json").write_text('{"chapters": []}', encoding="utf-8")
            (out / "batch-01.json").write_text(json.dumps({
                "entities": [{"name": "沈炎", "type": "character"}],
            }, ensure_ascii=False), encoding="utf-8")
            (out / "batch-02.json").write_text(json.dumps({
                "entities": [{"name": "沈炎", "type": "org"}],
            }, ensure_ascii=False), encoding="utf-8")
            (out / "batch-03.json").write_text(json.dumps({
                "entities": [{"id": "e_su", "name": "苏某", "type": "character"}],
                "relations": [{"s": "e_su", "t": "沈炎", "type": "social",
                               "evidence": [{"coordinate": "ch1", "quote": "苏某拜入沈炎门下。"}]}],
            }, ensure_ascii=False), encoding="utf-8")
            r = self._run_batch(root, "batch-03")
            self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
            self.assertIn("t=沈炎 不在本批实体中", r.stdout)
            self.assertIn("对应多个实体", r.stdout)

    def test_battle_cross_batch_name_resolves_type(self):
        """battles 写跨批正名时要能换算成实体 id 查类型，不能误报非人物。"""
        batch = {"entities": [], "relations": [],
                 "chapters": [{"ch": 1, "battles": [{"a": "e_su", "b": "沈炎"}]}]}
        known_ids = {"e_shenyan", "e_su"}
        errors, _ = check(batch, {"chapters": [{"ch": 1}]}, None, None,
                          known=KnownRefs(
                              ids=known_ids,
                              types={"e_shenyan": "character", "e_su": "character"},
                              name_ids={norm("沈炎"): "e_shenyan"}))
        self.assertEqual([e for e in errors if "battles" in e], [])

    def test_all_accepts_blank_id_entity_by_name(self):
        """--all 与 --batch 同口径。"""
        with tempfile.TemporaryDirectory() as td:
            book = self._blank_id_book(Path(td), "沈炎")
            r = subprocess.run(
                [sys.executable, str(ROOT / "scripts" / "lint_batch.py"),
                 "--book", str(book), "--all", "--no-log"],
                capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_new_entities_must_be_batch_local(self):
        """new_entities 是「本批新登场」，不能借跨批放宽写前面批次的实体。"""
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            out = root / "out"
            out.mkdir(parents=True)
            (root / "chapters").mkdir()
            (root / "chapters" / "ch-0001.txt").write_text("沈炎出场。", encoding="utf-8")
            (root / "chunk-meta.json").write_text(json.dumps(
                {"chapters": [{"ch": 1, "words": 4}]}, ensure_ascii=False), encoding="utf-8")
            (out / "batch-01.json").write_text(json.dumps({
                "entities": [{"name": "沈炎", "type": "character"}],
            }, ensure_ascii=False), encoding="utf-8")
            (out / "batch-02.json").write_text(json.dumps({
                "entities": [{"id": "e_su", "name": "苏某", "type": "character"}],
                "chapters": [{"ch": 1, "words": 4, "new_entities": ["沈炎"]}],
            }, ensure_ascii=False), encoding="utf-8")
            r = self._run_batch(root, "batch-02")
            self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
            self.assertIn("new_entities 引用了本批不存在的实体", r.stdout)

    def test_merge_gate_accepts_cross_batch_blank_id_name(self):
        """merge 前的批次复查看得懂留空实体的正名，不能把可合并的数据拒掉。"""
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "book"
            out, chapters = root / "out", root / "chapters"
            out.mkdir(parents=True)
            chapters.mkdir()
            for i in (1, 2):
                (chapters / f"ch-{i:04d}.txt").write_text("正文。" * 20, encoding="utf-8")
            (root / "chunk-meta.json").write_text(json.dumps({
                "chapters": [{"ch": 1, "words": 60}, {"ch": 2, "words": 60}],
            }, ensure_ascii=False), encoding="utf-8")
            (out / "batch-01.json").write_text(json.dumps({
                "entities": [{"name": "沈炎", "type": "character"}],
                "chapters": [{"ch": 1, "title": "一", "summary": "沈炎出场。", "hook": ""},
                             {"ch": 2, "title": "二", "summary": "苏某出场。", "hook": ""}],
            }, ensure_ascii=False), encoding="utf-8")
            (out / "batch-02.json").write_text(json.dumps({
                "entities": [{"id": "e_su", "name": "苏某", "type": "character"}],
                "relations": [{"s": "e_su", "t": "沈炎", "type": "social",
                               "evidence": [{"coordinate": "ch1", "quote": "苏某拜入沈炎门下。"}]}],
            }, ensure_ascii=False), encoding="utf-8")
            r = subprocess.run(
                [sys.executable, str(ROOT / "scripts" / "merge.py"), "--book", str(root)],
                capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


class MergeGateTest(unittest.TestCase):
    """合并前门禁：跨批错误必须拦住，且不能用 --allow-lint-errors 绕过。"""

    def _book(self, root: Path):
        out = root / "out"
        out.mkdir(parents=True)
        (root / "chunk-meta.json").write_text(
            json.dumps({"chapters": [{"ch": 1, "title": "第一章", "chars": 10}]},
                       ensure_ascii=False), encoding="utf-8")
        for name, data in (
            ("batch-01.json", {"places": [place("p_same", "甲大陆")]}),
            ("batch-02.json", {"places": [place("p_same", "乙大陆")]}),
        ):
            (out / name).write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        return root

    def test_merge_refuses_and_cannot_bypass(self):
        with tempfile.TemporaryDirectory() as td:
            book = self._book(Path(td))
            r = subprocess.run(
                [sys.executable, str(ROOT / "scripts" / "merge.py"),
                 "--book", str(book), "--allow-lint-errors"],
                capture_output=True, text=True, encoding="utf-8")
            self.assertNotEqual(r.returncode, 0)
            self.assertIn("跨批检查未通过", r.stdout)
            self.assertIn("p_same", r.stdout)

    def test_lint_all_reports_cross_and_json(self):
        with tempfile.TemporaryDirectory() as td:
            book = self._book(Path(td))
            r = subprocess.run(
                [sys.executable, str(ROOT / "scripts" / "lint_batch.py"),
                 "--book", str(book), "--all", "--json", "--no-log"],
                capture_output=True, text=True, encoding="utf-8")
            self.assertNotEqual(r.returncode, 0)
            doc = json.loads(r.stdout)
            self.assertEqual(doc["summary"]["cross_errors"], 1)
            self.assertTrue(any("p_same" in e for e in doc["cross"]["errors"]))


class EntityCrossBatchTest(unittest.TestCase):
    def test_entity_id_with_two_names_warns(self):
        """跨批同 id 多正名：同 id 视为同一实体链接，merge 并簇选主正名，只提示不拦。"""
        pairs = [("b1", {"entities": [{"id": "e_shared", "name": "甲", "type": "character"}]}),
                 ("b2", {"entities": [{"id": "e_shared", "name": "乙", "type": "character"}]})]
        errors, warnings = check_cross_batch(pairs)
        self.assertEqual(errors, [])
        self.assertTrue(any("实体 id" in w and "e_shared" in w for w in warnings))

    def test_entity_name_with_two_ids_warns(self):
        pairs = [("b1", {"entities": [{"id": "e_a", "name": "甲", "type": "character"}]}),
                 ("b2", {"entities": [{"id": "e_b", "name": "甲", "type": "character"}]})]
        errors, warnings = check_cross_batch(pairs)
        self.assertEqual(errors, [])
        self.assertTrue(any("甲" in w and "e_a" in w and "e_b" in w for w in warnings))

    def test_branch_mismatch_with_parent_is_error(self):
        parent = place("p_a", "甲大陆")
        child = dict(place("p_b", "乙海", parent="p_a"), branch="ocean")
        pairs = [("b1", {"places": [parent]}), ("b2", {"places": [child]})]
        errors, _ = check_cross_batch(pairs)
        self.assertTrue(any("branch=ocean" in e and "甲大陆" in e for e in errors))


class BatchRuleParityTest(unittest.TestCase):
    """lint_batch 与 validate.py 的枚举/长度规则保持一致。"""

    def test_relation_type_invalid(self):
        errors, _ = check({"relations": [{"s": "e_a", "t": "e_b", "type": "bogus"}]},
                          {}, None)
        self.assertTrue(any("type 越界" in e for e in errors), errors)

    def test_concept_kind_invalid(self):
        errors, _ = check({"concepts": [{"id": "c_a", "name": "甲", "kind": "bogus"}]},
                          {}, None)
        self.assertTrue(any("kind 越界" in e for e in errors), errors)

    def test_battle_participant_must_be_character(self):
        b = {"entities": [{"id": "e_org", "name": "某宗", "type": "org"}],
             "chapters": [{"ch": 1, "battles": [{"a": "e_org", "b": "e_org"}]}]}
        errors, _ = check(b, {}, None)
        self.assertTrue(any("不是人物" in e for e in errors), errors)

    def test_power_history_may_repeat_a_chapter_but_not_go_back_or_repeat_an_entry(self):
        """去重键是 (章号, 境界, 小阶段)：同章换了境界或小阶段是两条事实，不算重复。"""
        def errors_for(history):
            b = {"entities": [{"id": "e_a", "name": "甲", "type": "character",
                               "power_history": history}]}
            return [e for e in check(b, {}, None)[0] if "power_history" in e]

        same_chapter = [{"ch": 5, "realm": "r_a", "stage": "初期"},
                        {"ch": 5, "realm": "r_a", "stage": "中期"},
                        {"ch": 5, "realm": "r_b"}]
        self.assertEqual(errors_for(same_chapter), [])
        self.assertTrue(any("章号回退" in e for e in errors_for(
            [{"ch": 6, "realm": "r_a"}, {"ch": 5, "realm": "r_b"}])))
        self.assertTrue(any("重复了同一条" in e for e in errors_for(
            [{"ch": 5, "realm": "r_a"}, {"ch": 5, "realm": "r_a"}])))
        self.assertTrue(any("缺少境界" in e for e in errors_for([{"ch": 5}, {"ch": 5}])))

    def test_foreshadow_content_too_long_is_warning(self):
        b = {"foreshadows": [{"id": "f_a", "content": "很" * 51}]}
        _, warnings = check(b, {}, None)
        self.assertTrue(any("超过 50 字" in w for w in warnings), warnings)

    def test_place_branch_invalid(self):
        b = {"places": [{"id": "p_a", "name": "甲", "level": 1, "branch": "planet"}]}
        errors, _ = check(b, {}, None)
        self.assertTrue(any("branch 越界" in e for e in errors), errors)


if __name__ == "__main__":
    unittest.main()
