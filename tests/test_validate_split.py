"""#69 拆包后的契约：五个校验域能单独调用，编排顺序与拆分前的小节顺序一致。

不重复断言规则文案（那是 test_validate.py 的事），只锁两件拆包才会破坏的事：
1. 每个域的函数只靠 data / 报告 / 索引就能跑，不再依赖另一个域留在函数里的局部变量；
2. `validate()` 的调用顺序就是原来 21 个小节的顺序——`Report` 按追加顺序渲染，
   顺序变了输出就变了。
"""

import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import validate as entry  # noqa: E402
from novel_atlas.diagnostics import Report  # noqa: E402
from novel_atlas.validate import build_index, validate  # noqa: E402
from novel_atlas.validate import evidence, places, realms, refs, schema  # noqa: E402

# 拆分前 validate() 里 21 个小节的顺序；调换任意两行都会改变终端输出与 --json 键序。
ORDER = [
    "schema.check_top", "schema.check_ids",
    "refs.check_relation_refs", "refs.check_place_refs",
    "places.check_levels", "places.check_first_ch",
    "realms.check_first_ch_groups", "refs.check_entity_parents",
    "realms.check_attrs_realm", "schema.check_group_attrs",
    "schema.check_relation_enums", "schema.check_ranges",
    "realms.check_families", "realms.check_power_timeline",
    "refs.check_cycles", "schema.check_chapter_coverage",
    "schema.check_foreshadow_payoff", "schema.check_foreshadow_status",
    "schema.check_enums_and_lengths", "evidence.check",
    "places.check_spatial", "places.check_map_layout",
    "schema.check_volumes",
]

MODULES = {"schema": schema, "refs": refs, "places": places,
           "realms": realms, "evidence": evidence}


class _Checker:
    """evidence.check 返回值的替身：编排只用到 chapter_text。"""

    def chapter_text(self, ch):
        return None


class EntryTest(unittest.TestCase):
    def test_entry_reexports_the_package(self):
        self.assertIs(entry.validate, validate)
        self.assertIs(entry.Report, Report)


class OrchestrationTest(unittest.TestCase):
    def test_calls_follow_the_original_section_order(self):
        calls = []

        def recorder(name, result):
            def _call(*args, **kwargs):
                calls.append(name)
                return result
            return _call

        patches = []
        for dotted in ORDER:
            mod_name, func_name = dotted.split(".")
            result = (_Checker() if dotted == "evidence.check"
                      else {} if dotted == "schema.check_ids" else None)
            patcher = mock.patch.object(MODULES[mod_name], func_name,
                                        recorder(dotted, result))
            patcher.start()
            patches.append(patcher)
        try:
            validate({}, Report())
        finally:
            for patcher in reversed(patches):
                patcher.stop()
        self.assertEqual(calls, ORDER)


class IndexTest(unittest.TestCase):
    def test_build_index_collects_the_four_tables(self):
        data = {"entities": [{"id": "e_a"}], "places": [{"id": "p_a"}],
                "realms": [{"id": "r_a"}], "foreshadows": [{"id": "f_a"}]}
        index = build_index(data, {"e_a": "entities"})
        self.assertEqual(index.ids, {"e_a": "entities"})
        self.assertEqual(index.ent["e_a"]["id"], "e_a")
        self.assertEqual(index.place["p_a"]["id"], "p_a")
        self.assertEqual(index.realm["r_a"]["id"], "r_a")
        self.assertEqual(index.fs["f_a"]["id"], "f_a")


class DomainTest(unittest.TestCase):
    """每域单独喂一份最小的坏数据，证明拆出来的函数能独立用。"""

    def test_schema_ranges(self):
        rep = Report()
        schema.check_ranges({"relations": [{"weight": 2, "s": "e_a", "t": "e_b"}]}, rep)
        self.assertEqual(rep.errors, [("规则4", "weight 应在 0-1：2（e_a→e_b）")])

    def test_refs_cycles(self):
        data = {"places": [{"id": "p_a", "parent": "p_b"},
                           {"id": "p_b", "parent": "p_a"}]}
        rep = Report()
        refs.check_cycles(data, rep, build_index(data, {}))
        self.assertEqual(rep.errors, [("规则7", "地点 parent 链成环：p_a"),
                                      ("规则7", "地点 parent 链成环：p_b")])

    def test_places_levels(self):
        data = {"places": [{"id": "p_a", "level": 2}]}
        rep = Report()
        places.check_levels(data, rep, build_index(data, {}))
        self.assertEqual(rep.errors, [("规则9", "L2 地点 p_a 没有 parent，L1 不能空")])
        self.assertEqual(rep.warnings, [])

    def test_realms_families(self):
        data = {"families": [], "realms": [{"id": "r_a", "name": "炼气", "rank": "一"}]}
        rep = Report()
        realms.check_families(data, rep)
        self.assertEqual(rep.errors, [("规则5", "境界 炼气 的 rank 必须是整数：'一'")])

    def test_evidence_without_book(self):
        rep = Report()
        checker = evidence.check({}, rep, {}, None)
        self.assertEqual(rep.items, [])
        self.assertTrue(callable(checker.chapter_text))


if __name__ == "__main__":
    unittest.main()
