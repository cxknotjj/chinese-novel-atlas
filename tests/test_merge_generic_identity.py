"""泛称正名不再作为跨批身份依据：同名不自动合并、派生 id 撞车不算身份证据。

`build_pool` 不再按 (正名, type) 把跨批记录并成一条；同名泛称必须靠显式同 id、
`same_as`、别名证据或 merge_overrides 认亲。两边都留空 id 时按 `name+type`
派生出同一个 hex id，泛称正名组不拿它当身份（`derived_collision`）。

代号全部虚构：甲长老 / 乙长老 / 甲仙子 / 甲秀英。
"""

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import _bootstrap  # noqa: E402,F401

from novel_atlas.lint import add_entity_keys, check  # noqa: E402
from novel_atlas.merge.entities import merge_entities  # noqa: E402
from novel_atlas.names import entity_id  # noqa: E402
from novel_atlas.refs import EntityIndex  # noqa: E402


def ent(**kw):
    kw.setdefault("type", "character")
    return kw


def batch(entities):
    return {"entities": entities}


class GenericSameNameTest(unittest.TestCase):
    """同名泛称跨批：名字不再是身份，派生 id 撞车也不并。"""

    def test_two_generic_placeholder_records_same_name_stay_separate(self):
        batches = [
            ("batch-01.json", batch([ent(name="甲长老", first_ch=10, desc="甲宗长老")])),
            ("batch-02.json", batch([ent(name="甲长老", first_ch=60, desc="乙宫长老")])),
        ]
        ents, id_map, log = merge_entities(batches)

        self.assertEqual(len(ents), 2)
        self.assertEqual({e["id"] for e in ents},
                         {entity_id("甲长老"), entity_id("甲长老") + "_2"})
        self.assertEqual(log["summary"]["same_id_merges"], 0)
        self.assertEqual(log["summary"]["same_id_conflicts"], 1)
        conflict = log["same_id_conflicts"][0]
        self.assertEqual(conflict["reason"], "derived_collision")
        self.assertEqual(conflict["id"], entity_id("甲长老"))
        # 路径①（同名归并）已移除：merge-log 不再有 name_merges
        self.assertNotIn("name_merges", log)
        self.assertNotIn("name_merges", log["summary"])
        of_old = id_map[entity_id("甲长老")]
        self.assertIn(of_old, {e["id"] for e in ents})

    def test_generic_true_name_reusing_old_id_still_merges(self):
        """占位称呼留空派生 id，后批真名沿用该 id：仍并成一条并重派到真名。"""
        old = entity_id("甲仙子", "character")
        batches = [
            ("batch-01.json", batch([ent(name="甲仙子", first_ch=10)])),
            ("batch-02.json", batch([ent(id=old, name="甲秀英",
                                          aliases=["甲仙子"], first_ch=10)])),
        ]
        ents, id_map, log = merge_entities(batches)
        new = entity_id("甲秀英", "character")

        self.assertEqual(len(ents), 1)
        self.assertEqual(ents[0]["name"], "甲秀英")
        self.assertEqual(ents[0]["id"], new)
        self.assertEqual(id_map[old], new)
        self.assertEqual(log["summary"]["same_id_merges"], 1)
        self.assertEqual(log["summary"]["same_id_conflicts"], 0)

    def test_generic_true_name_same_as_still_merges(self):
        old = entity_id("甲长老", "character")
        batches = [
            ("batch-01.json", batch([ent(name="甲长老", first_ch=10)])),
            ("batch-02.json", batch([ent(name="甲秀英", same_as=old, first_ch=10)])),
        ]
        ents, _, log = merge_entities(batches)
        self.assertEqual(len(ents), 1)
        self.assertEqual(ents[0]["name"], "甲秀英")
        self.assertEqual(log["summary"]["same_as_merges"], 1)

    def test_one_side_explicit_id_keeps_generic_records_together(self):
        """同名泛称但后批显式写了 id（目录沿用）：算身份声明，仍并。"""
        gid = entity_id("甲长老", "character")
        batches = [
            ("batch-01.json", batch([ent(name="甲长老", first_ch=10)])),
            ("batch-02.json", batch([ent(id=gid, name="甲长老", first_ch=10,
                                          attrs={"修为": "结丹"})])),
        ]
        ents, _, log = merge_entities(batches)
        self.assertEqual(len(ents), 1)
        self.assertEqual(ents[0]["attrs"]["修为"], "结丹")
        self.assertEqual(log["summary"]["same_id_merges"], 1)
        self.assertEqual(log["summary"]["same_id_conflicts"], 0)

    def test_non_generic_same_name_null_ids_still_merge(self):
        """非泛称正名保留兜底：同名同类型都留空 id 仍按派生同 id 并簇。"""
        batches = [
            ("batch-01.json", batch([ent(name="甲秀英", first_ch=10)])),
            ("batch-02.json", batch([ent(name="甲秀英", first_ch=10)])),
        ]
        ents, _, log = merge_entities(batches)
        self.assertEqual(len(ents), 1)
        self.assertEqual(ents[0]["name"], "甲秀英")
        self.assertEqual(log["summary"]["same_id_merges"], 1)
        self.assertEqual(log["summary"]["same_id_conflicts"], 0)

    def test_same_name_different_explicit_ids_are_not_merged(self):
        """同名（哪怕非泛称）给了不同显式 id：不再自动并成一条。"""
        batches = [
            ("batch-01.json", batch([ent(id="e_jia_1", name="甲秀英", first_ch=10)])),
            ("batch-02.json", batch([ent(id="e_jia_2", name="甲秀英", first_ch=70)])),
        ]
        ents, _, log = merge_entities(batches)
        self.assertEqual(len(ents), 2)
        self.assertEqual({e["id"] for e in ents}, {"e_jia_1", "e_jia_2"})
        self.assertEqual(log["summary"]["merged_clusters"], 0)

    def test_shared_alias_still_merges_generic_names(self):
        batches = [
            ("batch-01.json", batch([ent(name="甲长老", aliases=["甲老号"], first_ch=10)])),
            ("batch-02.json", batch([ent(name="乙长老", aliases=["甲老号"], first_ch=20)])),
        ]
        ents, _, log = merge_entities(batches)
        self.assertEqual(len(ents), 1)
        self.assertEqual(log["summary"]["alias_merges"], 1)

    def test_same_id_same_name_later_batch_updates_fields(self):
        """同名同 id 的后续批次覆盖 desc/attrs，并更新当前所属。"""
        batches = [
            ("batch-01.json", batch([ent(id="e_a", name="甲秀英", group="甲宗",
                                          first_ch=10, desc="旧状态",
                                          attrs={"身份": "弟子", "门派": "甲宗"})])),
            ("batch-02.json", batch([ent(id="e_a", name="甲秀英", group="乙宫",
                                          first_ch=60, desc="新状态",
                                          attrs={"身份": "长老"})])),
        ]
        ents, _, log = merge_entities(batches)
        self.assertEqual(len(ents), 1)
        e = ents[0]
        self.assertEqual(e["attrs"], {"身份": "长老", "门派": "甲宗"})
        self.assertEqual(e["desc"], "新状态")
        self.assertEqual(e["first_ch"], 10)
        self.assertEqual(e["group"], "乙宫")
        self.assertEqual(log["summary"]["realm_conflicts"], 0)


class GenericNameLintTest(unittest.TestCase):
    """lint_batch：泛称正名跨批再现时，id 留空且无 same_as 报 generic_name_id_required。"""

    def _prior(self):
        prior = {}
        add_entity_keys(prior, batch([ent(id="e_lz", name="甲长老", first_ch=10)]))
        return prior

    def test_generic_null_id_when_name_seen_before_is_error(self):
        b = batch([ent(name="甲长老", first_ch=20)])
        errors, _ = check(b, {}, None, prior_entities=self._prior())
        hits = [e for e in errors if "甲长老" in e and "e_lz" in e]
        self.assertTrue(hits, errors)
        self.assertTrue(any("id 留空" in e for e in hits), hits)

    def test_first_occurrence_is_allowed(self):
        b = batch([ent(name="甲长老", first_ch=10)])
        errors, _ = check(b, {}, None, prior_entities={})
        self.assertEqual(errors, [])
        errors2, _ = check(b, {}, None)
        self.assertEqual(errors2, [], "缺省 prior_entities 的旧调用不受新规则影响")

    def test_generic_with_explicit_id_is_allowed(self):
        b = batch([ent(id="e_lz", name="甲长老", first_ch=20)])
        errors, _ = check(b, {}, None, prior_entities=self._prior())
        self.assertEqual(errors, [])

    def test_generic_with_same_as_is_allowed(self):
        prior_batch = batch([ent(id="e_lz", name="甲长老", first_ch=10)])
        known = EntityIndex.from_batches([("batch-01.json", prior_batch)])
        b = batch([ent(name="甲长老", same_as="e_lz", first_ch=20)])
        errors, _ = check(b, {}, None, known=known, prior_entities=self._prior())
        self.assertEqual(errors, [])

    def test_non_generic_name_seen_before_is_allowed(self):
        prior = {}
        add_entity_keys(prior, batch([ent(id="e_xy", name="甲秀英", first_ch=10)]))
        b = batch([ent(name="甲秀英", first_ch=20)])
        errors, _ = check(b, {}, None, prior_entities=prior)
        self.assertEqual(errors, [])

    def test_same_name_other_type_is_allowed(self):
        b = batch([ent(name="甲长老", type="org", first_ch=20)])
        errors, _ = check(b, {}, None, prior_entities=self._prior())
        self.assertEqual(errors, [])

    def test_generic_names_are_keyed_by_normalized_name_and_type(self):
        seen = {}
        add_entity_keys(seen, batch([ent(name="甲长老", first_ch=1)]))
        add_entity_keys(seen, batch([ent(id="e_b", name="甲长老", type="org", first_ch=2)]))
        gid = entity_id("甲长老", "character")
        self.assertEqual(seen[("甲长老", "character")], {gid})
        self.assertEqual(seen[("甲长老", "org")], {"e_b"})


if __name__ == "__main__":
    unittest.main()
