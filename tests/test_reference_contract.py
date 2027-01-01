"""引用契约矩阵（bug #55）：字段 × 范围 × 写法。

`refs.REFERENCES` 是唯一声明；这组用例锁住四条边界，改端点范围时不能静默
放宽或收紧别的字段。
"""

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import _bootstrap  # noqa: E402,F401

from novel_atlas.lint import check  # noqa: E402
from novel_atlas.merge.chapters import merge_chapters  # noqa: E402
from novel_atlas.merge.entities import merge_entities  # noqa: E402
from novel_atlas.merge.relations import merge_relations  # noqa: E402
from novel_atlas.names import entity_id  # noqa: E402
from novel_atlas.refs import EntityIndex, REFERENCES, spec_for  # noqa: E402

META = {"chapters": [{"ch": 1, "words": 1000}, {"ch": 2, "words": 1000}],
        "chapters_found": 2}


def _chapter(ch=1, **kw):
    return {"ch": ch, "words": 1000, "summary": "摘要", **kw}


class SpecTableTest(unittest.TestCase):
    def test_every_field_declares_scope_and_forms(self):
        self.assertEqual(set(REFERENCES), {
            "relations.s", "relations.t",
            "chapters.battles.a", "chapters.battles.b",
            "chapters.new_entities", "chapters.new_foreshadows",
            "mentions.entity", "briefs.entity",
        })
        for path, spec in REFERENCES.items():
            self.assertIn(spec.scope, ("local", "catalog"), path)
            self.assertTrue(spec.forms <= {"id", "derived", "name"}, path)
            self.assertNotIn("alias", spec.forms, path)
            self.assertTrue(spec.field, path)

    def test_unknown_field_has_no_default_contract(self):
        self.assertIsNone(spec_for("chapters.unknown"))


class AliasNeverAcceptedTest(unittest.TestCase):
    """别名能并簇，但不能当引用：六个字段一律不认。"""

    def test_alias_is_rejected_everywhere(self):
        batch = {
            "entities": [
                {"id": "e_a", "name": "甲", "type": "character", "first_ch": 1,
                 "aliases": ["小甲"]},
                {"id": "e_b", "name": "乙", "type": "character", "first_ch": 1},
            ],
            "foreshadows": [{"id": "f_a", "content": "线索", "plant_ch": 1}],
            "relations": [{"s": "小甲", "t": "e_b", "type": "service",
                           "evidence": [{"coordinate": "ch01:p1", "quote": "摘录"}]}],
            "chapters": [_chapter(new_entities=["小甲"], new_foreshadows=[],
                                  battles=[{"a": "小甲", "b": "e_b"}])],
        }
        errs, _ = check(batch, META, None)
        joined = "\n".join(errs)
        self.assertIn("关系 s=小甲 不在本批实体中", joined)
        self.assertIn("battles 引用了本批不存在的实体：小甲", joined)
        self.assertIn("new_entities 引用了本批不存在的实体", joined)
        self.assertNotIn("entity_name_ambiguous", joined)


class ScopeTest(unittest.TestCase):
    """relations / battles 认跨批，new_entities / new_foreshadows 只认本批。"""

    def _catalog(self):
        return {"entities": [{"name": "甲", "type": "character", "first_ch": 1}],
                "foreshadows": [{"id": "f_cat", "content": "旧线索", "plant_ch": 1}]}

    def _batch(self, **kw):
        batch = {"entities": [{"id": "e_b", "name": "乙", "type": "character",
                               "first_ch": 1}],
                 "chapters": [_chapter()]}
        batch.update(kw)
        return batch

    def test_relations_accept_catalog_id_and_name(self):
        known = EntityIndex.from_batches([("batch-01", self._catalog())])
        derived = entity_id("甲", "character")
        batch = self._batch(relations=[
            {"s": derived, "t": "乙", "type": "service",
             "evidence": [{"coordinate": "ch01:p1", "quote": "摘录"}]},
            {"s": "甲", "t": "乙", "type": "alliance",
             "evidence": [{"coordinate": "ch01:p2", "quote": "摘录"}]},
        ])
        errs, _ = check(batch, META, None, known=known)
        self.assertNotIn("relation_endpoint_unknown", "\n".join(errs))

    def test_battles_accept_catalog_name(self):
        known = EntityIndex.from_batches([("batch-01", self._catalog())])
        batch = self._batch(chapters=[_chapter(battles=[{"a": "甲", "b": "乙"}])])
        errs, _ = check(batch, META, None, known=known)
        self.assertNotIn("chapter_battle_unknown", "\n".join(errs))

    def test_new_entities_reject_catalog_entity(self):
        known = EntityIndex.from_batches([("batch-01", self._catalog())])
        for ref in ("甲", entity_id("甲", "character")):
            batch = self._batch(chapters=[_chapter(new_entities=[ref])])
            errs, _ = check(batch, META, None, known=known)
            self.assertIn("new_entities 引用了本批不存在的实体", "\n".join(errs), ref)

    def test_new_foreshadows_reject_catalog_and_name(self):
        known = EntityIndex.from_batches([("batch-01", self._catalog())])
        batch = self._batch(foreshadows=[{"id": "f_here", "content": "本批线索",
                                          "plant_ch": 1}],
                            chapters=[_chapter(new_foreshadows=["f_cat"])])
        errs, _ = check(batch, META, None, known=known)
        self.assertIn("引用了本批不存在的 id", "\n".join(errs))

    def test_new_foreshadows_accept_local_literal_id(self):
        batch = self._batch(foreshadows=[{"id": "f_here", "content": "本批线索",
                                          "plant_ch": 1}],
                            chapters=[_chapter(new_foreshadows=["f_here"])])
        errs, _ = check(batch, META, None)
        self.assertNotIn("引用了本批不存在的 id", "\n".join(errs))


class NewEntitiesMergeScopeTest(unittest.TestCase):
    """merge 侧与 lint 同口径：本批解析，再经 id_map 落到最终 id。"""

    def _merge(self, batches):
        ents, id_map, name_map, _log = merge_entities(batches, with_names=True)
        index = EntityIndex.from_name_map(id_map, name_map)
        return ents, index, merge_chapters(batches, {"chapters": []}, index)

    def test_cross_batch_name_is_not_resolved(self):
        batches = [
            ("batch-01", {"entities": [{"id": "e_a", "name": "甲",
                                        "type": "character", "first_ch": 1}]}),
            ("batch-02", {"chapters": [_chapter(ch=2, new_entities=["甲"])]}),
        ]
        _ents, _index, chaps = self._merge(batches)
        self.assertEqual(chaps[0]["new_entities"], ["甲"])

    def test_local_id_is_remapped_to_final(self):
        # 同一个人在两批用不同正名、共享非泛称别名并簇：本批 id 随 id_map 落到主记录 id。
        batches = [
            ("batch-01", {"entities": [{"id": "e_a1", "name": "甲仙",
                                        "type": "character", "aliases": ["甲老号"],
                                        "first_ch": 1}]}),
            ("batch-02", {"entities": [{"id": "e_a2", "name": "甲",
                                        "type": "character", "aliases": ["甲老号"],
                                        "first_ch": 1}],
                          "chapters": [_chapter(ch=2, new_entities=["e_a2"])]}),
        ]
        ents, _index, chaps = self._merge(batches)
        final = ents[0]["id"]
        self.assertEqual(final, "e_a1")
        self.assertEqual(chaps[0]["new_entities"], [final])

    def test_cross_batch_battles_still_resolve(self):
        batches = [
            ("batch-01", {"entities": [{"id": "e_a", "name": "甲",
                                        "type": "character", "first_ch": 1}]}),
            ("batch-02", {"entities": [{"id": "e_b", "name": "乙",
                                        "type": "character", "first_ch": 1}],
                          "chapters": [_chapter(ch=2, battles=[{"a": "甲", "b": "乙"}])]}),
        ]
        _ents, _index, chaps = self._merge(batches)
        self.assertEqual(chaps[0]["battles"][0]["a"], "e_a")

    def test_relations_use_the_same_table(self):
        batches = [
            ("batch-01", {"entities": [{"id": "e_a", "name": "甲",
                                        "type": "character", "first_ch": 1},
                                       {"id": "e_b", "name": "乙",
                                        "type": "character", "first_ch": 1}],
                          "relations": [{"s": "甲", "t": "乙", "type": "service"}]}),
        ]
        ents, id_map, name_map, _log = merge_entities(batches, with_names=True)
        rels = merge_relations(batches, EntityIndex.from_name_map(id_map, name_map))
        self.assertEqual([(r["s"], r["t"]) for r in rels], [("e_a", "e_b")])


if __name__ == "__main__":
    unittest.main()
