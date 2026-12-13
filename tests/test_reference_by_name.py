"""引用解析（#67 契约：四种写法）与 id_map 冲突顺序（#39）。"""

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import _bootstrap  # noqa: E402,F401

from novel_atlas.merge.chapters import merge_chapters  # noqa: E402
from novel_atlas.merge.entities import merge_entities  # noqa: E402
from novel_atlas.merge.relations import merge_relations  # noqa: E402
from novel_atlas.names import entity_id  # noqa: E402
from novel_atlas.lint import check  # noqa: E402
from novel_atlas.refs import EntityIndex  # noqa: E402


class EntityIndexContractTest(unittest.TestCase):
    """四种引用写法：字面 id、派生 id、唯一正名、歧义正名。"""

    def test_literal_id(self):
        self.assertEqual(EntityIndex(ids={"e_su"}).resolve("e_su"), "e_su")

    def test_derived_id_from_blank_id_entity(self):
        index = EntityIndex.from_batches(
            [("batch-01", {"entities": [{"name": "雪见草", "type": "item"}]})])
        wanted = entity_id("雪见草", "item")
        self.assertEqual(index.resolve(wanted), wanted)

    def test_unique_name(self):
        index = EntityIndex.from_batches(
            [("batch-01", {"entities": [{"name": "雪见草", "type": "item"}]})])
        self.assertEqual(index.resolve("雪见草"), entity_id("雪见草", "item"))

    def test_split_generic_surname_is_ambiguous(self):
        """「李氏」分属两府时 merge 会拆条，正名不能再当可解析引用。"""
        index = EntityIndex.from_batches([("batch-01", {"entities": [
            {"name": "李氏", "type": "character", "group": "甲府"},
            {"name": "李氏", "type": "character", "group": "乙府"},
        ]})])
        self.assertIsNone(index.resolve("李氏"))
        self.assertIn("李氏", index.ambiguous)
        self.assertIn("实体 id", index.hint("李氏"))

    def test_generic_surname_in_same_group_stays_resolvable(self):
        index = EntityIndex.from_batches([("batch-01", {"entities": [
            {"name": "李氏", "type": "character", "group": "甲府"},
            {"name": "李氏", "type": "character", "group": "甲府"},
        ]})])
        self.assertIsNotNone(index.resolve("李氏"))

    def test_ambiguous_name_is_not_guessed(self):
        index = EntityIndex.from_batches([("batch-01", {"entities": [
            {"name": "青云门", "type": "org"},
            {"name": "青云门", "type": "item"},
        ]})])
        self.assertIsNone(index.resolve("青云门"))
        self.assertIn("实体 id", index.hint("青云门"))

    def test_unknown_and_empty_stay_unresolved(self):
        index = EntityIndex.from_batches([("batch-01", {"entities": []})])
        self.assertIsNone(index.resolve("查无此人"))
        self.assertIsNone(index.resolve(""))
        self.assertEqual(index.hint("查无此人"), "")

    def test_merge_stage_renames_and_ambiguity(self):
        index = EntityIndex.from_name_map(
            {"e_old": "e_new"}, {"雪见草": "e_abc12345", "李氏": None})
        self.assertEqual(index.resolve("e_old"), "e_new")
        self.assertEqual(index.resolve("雪见草"), "e_abc12345")
        self.assertIsNone(index.resolve("李氏"))

    def test_local_batch_overrides_catalog_name(self):
        catalog = EntityIndex.from_batches(
            [("b1", {"entities": [{"id": "e_cat", "name": "甲", "type": "character"}]})])
        local = EntityIndex.from_batches(
            [("b2", {"entities": [{"id": "e_local", "name": "甲", "type": "character"}]})])
        self.assertEqual(local.merged(catalog).resolve("甲"), "e_local")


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
        index = EntityIndex.from_name_map(id_map, name_map)
        wanted = entity_id("雪见草", "item")
        self.assertEqual([e["id"] for e in ents if e["name"] == "雪见草"], [wanted])

        rels = merge_relations(batches, index)
        self.assertEqual([(r["s"], r["t"]) for r in rels], [(wanted, "e_owner")])

        chaps = merge_chapters(batches, {"chapters": []}, index)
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
        rels = merge_relations(batches, EntityIndex.from_name_map(id_map, name_map))
        self.assertEqual(rels[0]["s"], "查无此人")

    def test_split_generic_surname_is_not_resolvable_in_merge(self):
        """两个「李氏」分属两府时，name_map 必须是 None，不能指向其中一条。"""
        batches = [("batch-01", {"entities": [
            {"name": "李氏", "type": "character", "group": "甲府", "first_ch": 1},
            {"name": "李氏", "type": "character", "group": "乙府", "first_ch": 2},
        ]})]
        ents, id_map, name_map, _log = merge_entities(batches, with_names=True)
        self.assertEqual(len(ents), 2)
        self.assertIsNone(name_map["李氏"])
        self.assertIsNone(EntityIndex.from_name_map(id_map, name_map).resolve("李氏"))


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

    def test_split_generic_surname_is_rejected(self):
        """分府「李氏」不能在 lint 放行；merge 的 name_map 已经解析不出。"""
        batch = {
            "entities": [
                {"name": "李氏", "type": "character", "group": "甲府", "first_ch": 1},
                {"name": "李氏", "type": "character", "group": "乙府", "first_ch": 2},
                {"id": "e_owner", "name": "主人", "type": "character",
                 "group": "甲府", "first_ch": 1},
            ],
            "relations": [{"s": "李氏", "t": "e_owner", "type": "service",
                           "first_ch": 1,
                           "evidence": [{"coordinate": "ch01:p1", "quote": "摘录"}]}],
            "chapters": [{"ch": 1, "words": 1000, "new_entities": [], "battles": []}],
        }
        errs, _warns = check(batch, {"chapters": [{"ch": 1, "words": 1000}]}, None)
        self.assertTrue(any("李氏" in e and "不在本批实体中" in e for e in errs), errs)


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
