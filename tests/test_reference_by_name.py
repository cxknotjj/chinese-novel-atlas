"""引用按正名解析（#25）与 id_map 冲突顺序（#39）。"""

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import _bootstrap  # noqa: E402,F401

from novel_atlas.merge.chapters import merge_chapters  # noqa: E402
from novel_atlas.merge.entities import merge_entities  # noqa: E402
from novel_atlas.merge.relations import merge_relations  # noqa: E402
from novel_atlas.names import entity_id, resolve_ref  # noqa: E402
from novel_atlas.lint import check  # noqa: E402


class ResolveRefTest(unittest.TestCase):
    def test_id_first_then_name_then_raw(self):
        id_map = {"e_old": "e_new"}
        name_map = {"雪见草": "e_abc12345"}
        self.assertEqual(resolve_ref("e_old", id_map, name_map), "e_new")
        self.assertEqual(resolve_ref("雪见草", id_map, name_map), "e_abc12345")
        self.assertEqual(resolve_ref("查无此人", id_map, name_map), "查无此人")

    def test_ambiguous_name_is_not_guessed(self):
        """同一正名对应多个实体时值为 None，解析不出就原样返回，不挑一个。"""
        self.assertEqual(resolve_ref("李氏", {}, {"李氏": None}), "李氏")


class ReferByNameMergeTest(unittest.TestCase):
    def _batches(self):
        return [("batch-01", {
            "entities": [
                {"name": "雪见草", "type": "item", "first_ch": 5},
                {"id": "e_owner", "name": "主人", "type": "character", "first_ch": 1},
            ],
            "relations": [
                {"s": "雪见草", "t": "e_owner", "type": "service", "first_ch": 5,
                 "weight": 0.6},
            ],
            "chapters": [
                {"ch": 5, "new_entities": ["雪见草"], "battles": []},
                {"ch": 6, "new_entities": [],
                 "battles": [{"a": "主人", "b": "雪见草", "result": "胜"}]},
            ],
        })]

    def test_merge_resolves_names_to_derived_ids(self):
        batches = self._batches()
        ents, id_map, name_map, _log = merge_entities(batches, with_names=True)
        wanted = entity_id("雪见草", "item")
        self.assertEqual([e["id"] for e in ents if e["name"] == "雪见草"], [wanted])

        rels = merge_relations(batches, id_map, name_map)
        self.assertEqual([(r["s"], r["t"]) for r in rels], [(wanted, "e_owner")])

        chaps = merge_chapters(batches, {"chapters": []}, id_map, name_map)
        by_ch = {c["ch"]: c for c in chaps}
        self.assertEqual(by_ch[5]["new_entities"], [wanted])
        self.assertEqual(by_ch[6]["battles"][0]["b"], wanted)
        self.assertEqual(by_ch[6]["battles"][0]["a"], "e_owner")

    def test_unknown_name_stays_unresolved(self):
        """查不到的名字原样保留，交给 cleanup 报断链，而不是静默改成别的 id。"""
        batches = [("batch-01", {
            "entities": [{"id": "e_a", "name": "甲", "type": "character"}],
            "relations": [{"s": "查无此人", "t": "e_a", "type": "service"}],
        })]
        ents, id_map, name_map, _log = merge_entities(batches, with_names=True)
        rels = merge_relations(batches, id_map, name_map)
        self.assertEqual(rels[0]["s"], "查无此人")


class LintNameRefTest(unittest.TestCase):
    """lint 也要放行正名引用：批内实体写了 name + type，派生 id 它自己会算。"""

    def _batch(self, entities):
        return {
            "schema": "novel-atlas/batch-1",
            "entities": entities,
            "relations": [{"s": "雪见草", "t": "e_owner", "type": "service",
                           "first_ch": 1,
                           "evidence": [{"coordinate": "ch01:p1", "quote": "摘录"}]}],
            "chapters": [{"ch": 1, "words": 1000, "new_entities": ["雪见草"],
                          "battles": []}],
        }

    def test_blank_id_entity_can_be_referenced_by_name(self):
        batch = self._batch([
            {"name": "雪见草", "type": "item", "first_ch": 1},
            {"id": "e_owner", "name": "主人", "type": "character", "first_ch": 1},
        ])
        errs, _warns = check(batch, {"chapters": [{"ch": 1, "words": 1000}]}, None)
        joined = "\n".join(errs)
        self.assertNotIn("relation_endpoint_unknown", joined)
        self.assertNotIn("不在本批实体中", joined)
        self.assertNotIn("new_entities 引用了本批不存在的实体", joined)

    def test_unknown_name_still_reported(self):
        batch = self._batch([{"id": "e_owner", "name": "主人", "type": "character",
                              "first_ch": 1}])
        errs, _warns = check(batch, {"chapters": [{"ch": 1, "words": 1000}]}, None)
        self.assertTrue(any("不在本批实体中" in e for e in errs))

    def test_same_name_different_type_is_ambiguous(self):
        batch = self._batch([
            {"name": "青云门", "type": "org", "first_ch": 1},
            {"name": "青云门", "type": "item", "first_ch": 1},
        ])
        errs, _warns = check(batch, {"chapters": [{"ch": 1, "words": 1000}]}, None)
        self.assertTrue(any("正名" in e and "类型不同" in e for e in errs))


class IdMapOrderTest(unittest.TestCase):
    def test_base_id_keeps_its_owner(self):
        """同名不同 group 会派生同一个 id：基 id 必须指向真正持有它的记录。"""
        batches = [("batch-01", {"entities": [
            {"name": "李氏", "type": "character", "group": "甲府", "first_ch": 1},
            {"name": "李氏", "type": "character", "group": "乙府", "first_ch": 2},
        ]})]
        ents, id_map, _log = merge_entities(batches)
        base = entity_id("李氏", "character")
        ids = [e["id"] for e in ents]
        self.assertEqual(ids, [base, base + "_2"])
        self.assertEqual(id_map[base], base)
        self.assertEqual(id_map[base + "_2"], base + "_2")


if __name__ == "__main__":
    unittest.main()
