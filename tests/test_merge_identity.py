"""实体同身份链接（same_as 显式键 + 同有效 id）与派生 id 对齐最终正名。

早期批次用占位称呼当正名、id 留空由派生公式算 id；后续批次知道真名后按模板
「沿用目录里已有的 id」写显式 id，或写新键 same_as 指向旧实体 id。merge 把
这两种链接都当同一实体并簇，主正名用非泛称优先，输出时 8 位 hex 派生 id 若
与最终正名不符就重派，旧 id 保留在 id_map。
"""

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import _bootstrap  # noqa: E402,F401

from novel_atlas.lint import check  # noqa: E402
from novel_atlas.merge.entities import merge_entities  # noqa: E402
from novel_atlas.merge.frequency import NameFreq  # noqa: E402
from novel_atlas.names import entity_id  # noqa: E402
from novel_atlas.refs import EntityIndex  # noqa: E402


def make_freqs(**counts):
    return {k: NameFreq(count=v, chapters=frozenset({1})) for k, v in counts.items()}


def ent(**kw):
    kw.setdefault("type", "character")
    return kw


def batch(entities):
    return {"entities": entities}


class SameIdLinkTest(unittest.TestCase):
    """同有效 id（早批占位名空 id 派生、后批真名显式沿用）要并成一条。"""

    def test_placeholder_derived_id_taken_over_by_true_name_merges(self):
        old = entity_id("甲仙子", "character")
        batches = [
            ("batch-01.json", batch([ent(name="甲仙子", first_ch=10)])),
            ("batch-02.json", batch([ent(id=old, name="甲秀英", aliases=["甲仙子"],
                                          first_ch=10)])),
        ]
        ents, id_map, log = merge_entities(batches)

        new = entity_id("甲秀英", "character")
        self.assertEqual(len(ents), 1)
        self.assertEqual(ents[0]["name"], "甲秀英")
        self.assertEqual(ents[0]["id"], new)
        self.assertEqual(ents[0]["id"], ents[0]["id"])
        self.assertEqual(id_map[old], new)
        self.assertEqual(id_map[new], new)
        self.assertIn("甲仙子", ents[0]["aliases"])
        self.assertEqual(log["summary"]["same_id_merges"], 1)
        self.assertNotIn("same_as", ents[0])

    def test_same_id_different_type_is_blocked(self):
        """同 id 跨类型（同名既是 creature 又是 item）：不是同一实体，保守不并。"""
        batches = [
            ("batch-01.json", batch([ent(id="e_gu", name="甲蛊", type="item", first_ch=5)])),
            ("batch-02.json", batch([ent(id="e_gu", name="甲蛊", type="creature",
                                          first_ch=9)])),
        ]
        ents, _, log = merge_entities(batches)
        self.assertEqual(len(ents), 2)
        self.assertEqual({e["id"] for e in ents}, {"e_gu", "e_gu_2"})
        self.assertEqual(log["summary"]["same_id_merges"], 0)
        self.assertEqual(log["summary"]["same_id_conflicts"], 1)
        self.assertEqual(log["same_id_conflicts"][0]["reason"], "type_mismatch")

    def test_same_id_group_with_multiple_same_type_records_still_merge(self):
        """同 id 跨类型组里，同类型的多条记录仍并成一条（不能只逐条跟首条比）。"""
        batches = [
            ("batch-01.json", batch([ent(id="e_gu", name="甲蛊", type="creature", first_ch=5)])),
            ("batch-02.json", batch([ent(id="e_gu", name="甲蛊", type="item", first_ch=9)])),
            ("batch-03.json", batch([ent(id="e_gu", name="甲蛊", type="item", first_ch=9,
                                          attrs={"品阶": "一转"})])),
        ]
        ents, _, log = merge_entities(batches)
        self.assertEqual(len(ents), 2)
        self.assertEqual({e["type"] for e in ents}, {"creature", "item"})
        self.assertEqual(log["summary"]["same_id_merges"], 1)
        self.assertEqual(log["summary"]["same_id_conflicts"], 1)
        self.assertEqual(log["same_id_conflicts"][0]["reason"], "type_mismatch")

    def test_placeholder_and_true_name_stay_one_without_generic_rule(self):
        """同名沿用 id 与泛称无关：非泛称的两个正名共享 id 也要并。"""
        old = "e_aaaa1111"
        batches = [
            ("batch-01.json", batch([ent(id=old, name="甲儿", first_ch=3)])),
            ("batch-02.json", batch([ent(id=old, name="甲秀英", first_ch=3)])),
        ]
        ents, id_map, log = merge_entities(
            batches, name_freqs=make_freqs(**{"甲秀英": 80, "甲儿": 5}))
        self.assertEqual(len(ents), 1)
        self.assertEqual(ents[0]["name"], "甲秀英")
        self.assertEqual(ents[0]["id"], entity_id("甲秀英", "character"))
        self.assertEqual(id_map[old], ents[0]["id"])
        self.assertEqual(log["summary"]["same_id_merges"], 1)


class SameAsLinkTest(unittest.TestCase):
    """same_as 指向早期实体 id：id 留空写真名，合簇并重派 id。"""

    def test_same_as_links_true_name_to_placeholder(self):
        old = entity_id("甲仙子", "character")
        batches = [
            ("batch-01.json", batch([ent(name="甲仙子", first_ch=10)])),
            ("batch-02.json", batch([ent(name="甲秀英", aliases=["甲仙子"],
                                          same_as=old, first_ch=10)])),
        ]
        ents, id_map, log = merge_entities(batches)

        new = entity_id("甲秀英", "character")
        self.assertEqual(len(ents), 1)
        self.assertEqual(ents[0]["name"], "甲秀英")
        self.assertEqual(ents[0]["id"], new)
        self.assertEqual(id_map[old], new)
        self.assertEqual(log["summary"]["same_as_merges"], 1)
        self.assertEqual(log["same_as_merges"][0]["target_id"], old)
        self.assertNotIn("same_as", ents[0])
        self.assertNotIn("same_as", ents[0].get("attrs", {}))

    def test_same_as_chain_is_transitive(self):
        first = entity_id("甲儿", "character")
        second = entity_id("甲仙子", "character")
        batches = [
            ("batch-01.json", batch([ent(name="甲儿", first_ch=10)])),
            ("batch-02.json", batch([ent(name="甲仙子", same_as=first, first_ch=10)])),
            ("batch-03.json", batch([ent(name="甲秀英", same_as=second, first_ch=10)])),
        ]
        ents, id_map, log = merge_entities(
            batches, name_freqs=make_freqs(**{"甲秀英": 90, "甲仙子": 5, "甲儿": 3}))

        new = entity_id("甲秀英", "character")
        self.assertEqual(len(ents), 1)
        self.assertEqual(ents[0]["name"], "甲秀英")
        self.assertEqual(ents[0]["id"], new)
        self.assertEqual({id_map[first], id_map[second], id_map[new]}, {new})
        self.assertEqual(log["summary"]["same_as_merges"], 2)

    def test_same_as_unknown_target_is_recorded_not_merged(self):
        batches = [
            ("batch-01.json", batch([ent(name="甲仙子", first_ch=10)])),
            ("batch-02.json", batch([ent(name="甲秀英", same_as="e_00000000",
                                          first_ch=10)])),
        ]
        ents, _, log = merge_entities(batches)
        self.assertEqual(len(ents), 2)
        self.assertEqual(log["summary"]["same_as_merges"], 0)
        self.assertEqual(log["same_as_conflicts"][0]["reason"], "unknown")

    def test_same_as_type_conflict_is_not_merged(self):
        old = entity_id("甲仙子", "character")
        batches = [
            ("batch-01.json", batch([ent(name="甲仙子", first_ch=10)])),
            ("batch-02.json", batch([ent(name="甲家", type="org", same_as=old,
                                          first_ch=10)])),
        ]
        ents, _, log = merge_entities(batches)
        self.assertEqual(len(ents), 2)
        self.assertEqual(log["summary"]["same_as_merges"], 0)
        self.assertEqual(log["same_as_conflicts"][0]["reason"], "type_mismatch")

    def test_split_blocks_same_as_link(self):
        old = entity_id("甲仙子", "character")
        batches = [
            ("batch-01.json", batch([ent(name="甲仙子", first_ch=10)])),
            ("batch-02.json", batch([ent(name="甲秀英", same_as=old, first_ch=10)])),
        ]
        ents, _, log = merge_entities(
            batches, overrides={"split": {old: [entity_id("甲秀英", "character")]}})
        self.assertEqual(len(ents), 2)
        self.assertEqual(log["summary"]["same_as_merges"], 0)
        self.assertEqual(log["same_as_conflicts"][0]["reason"], "split")

    def test_same_batch_two_claimants_of_same_target_second_is_blocked(self):
        old = entity_id("甲仙子", "character")
        batches = [
            ("batch-01.json", batch([ent(name="甲仙子", first_ch=10)])),
            ("batch-02.json", batch([
                ent(name="甲秀英", same_as=old, first_ch=10),
                ent(name="甲秀兰", same_as=old, first_ch=10),
            ])),
        ]
        ents, _, log = merge_entities(batches)
        names = {e["name"] for e in ents}
        self.assertEqual(names, {"甲秀英", "甲秀兰"})
        self.assertEqual(log["summary"]["same_as_merges"], 1)
        self.assertEqual(log["summary"]["same_as_conflicts"], 1)
        conflict = log["same_as_conflicts"][0]
        self.assertEqual((conflict["source_name"], conflict["reason"]),
                         ("甲秀兰", "cooccur"))

    def test_same_batch_same_id_conflict_is_blocked(self):
        """同批两条不同正名写同一个显式 id：同批共现，不能并，记冲突。"""
        batches = [("batch-01.json", batch([
            ent(id="e_dup", name="甲秀英", first_ch=10),
            ent(id="e_dup", name="甲秀兰", first_ch=10),
        ]))]
        ents, _, log = merge_entities(batches)
        self.assertEqual(len(ents), 2)
        self.assertEqual(log["summary"]["same_id_merges"], 0)
        self.assertEqual(log["summary"]["same_id_conflicts"], 1)
        self.assertEqual(log["same_id_conflicts"][0]["reason"], "cooccur")

    def test_explicit_id_disagreeing_with_same_as_skips_link(self):
        old = entity_id("甲仙子", "character")
        batches = [
            ("batch-01.json", batch([ent(name="甲仙子", first_ch=10)])),
            ("batch-02.json", batch([ent(id="e_other", name="甲秀英",
                                          same_as=old, first_ch=10)])),
        ]
        ents, _, log = merge_entities(batches)
        self.assertEqual(len(ents), 2)
        self.assertEqual(log["summary"]["same_as_merges"], 0)
        self.assertEqual(log["same_as_conflicts"][0]["reason"], "id_mismatch")


class PickHeadTest(unittest.TestCase):
    """主记录：非泛称正名优先（两字以上且判泛称的占位称呼降级）。"""

    def test_placeholder_primary_loses_to_true_name_even_with_high_frequency(self):
        batches = [
            ("batch-01.json", batch([ent(name="甲仙子", aliases=["甲号"], first_ch=10)])),
            ("batch-02.json", batch([ent(name="甲秀英", aliases=["甲号"], first_ch=20)])),
        ]
        ents, _, _ = merge_entities(
            batches, name_freqs=make_freqs(**{"甲仙子": 100, "甲秀英": 5, "甲号": 1}))
        self.assertEqual(len(ents), 1)
        self.assertEqual(ents[0]["name"], "甲秀英")

    def test_single_char_primary_is_not_downgraded(self):
        """单字正名不是占位称呼：不能被外号压过。"""
        batches = [
            ("batch-01.json", batch([ent(name="甲", aliases=["甲号"], first_ch=10)])),
            ("batch-02.json", batch([ent(name="甲老魔", aliases=["甲号"], first_ch=20)])),
        ]
        ents, _, _ = merge_entities(
            batches, name_freqs=make_freqs(**{"甲": 100, "甲老魔": 5, "甲号": 1}))
        self.assertEqual(len(ents), 1)
        self.assertEqual(ents[0]["name"], "甲")

    def test_all_generic_cluster_falls_back_to_frequency(self):
        batches = [
            ("batch-01.json", batch([ent(name="甲仙子", aliases=["甲号"], first_ch=20)])),
            ("batch-02.json", batch([ent(name="甲长老", aliases=["甲号"], first_ch=10)])),
        ]
        ents, _, _ = merge_entities(
            batches, name_freqs=make_freqs(**{"甲仙子": 50, "甲长老": 10, "甲号": 1}))
        self.assertEqual(len(ents), 1)
        self.assertEqual(ents[0]["name"], "甲仙子")


class IdRealignTest(unittest.TestCase):
    """输出 id：8 位 hex 派生值不对应最终正名时按最终正名重派。"""

    def test_hex_id_not_matching_final_name_is_realigned(self):
        batches = [("batch-01.json", batch([ent(id="e_1111aaaa", name="甲光",
                                                first_ch=3)]))]
        ents, id_map, log = merge_entities(batches)
        new = entity_id("甲光", "character")
        self.assertEqual(ents[0]["id"], new)
        self.assertEqual(id_map["e_1111aaaa"], new)
        self.assertEqual(log["id_realign"], [{"old": "e_1111aaaa", "new": new,
                                              "name": "甲光"}])
        self.assertEqual(log["summary"]["id_realign"], 1)

    def test_hex_id_matching_final_name_is_untouched(self):
        good = entity_id("甲光", "character")
        batches = [("batch-01.json", batch([ent(id=good, name="甲光", first_ch=3)]))]
        ents, _, log = merge_entities(batches)
        self.assertEqual(ents[0]["id"], good)
        self.assertNotIn("id_realign", log)

    def test_handwritten_readable_id_is_kept(self):
        batches = [("batch-01.json", batch([ent(id="e_jiaguang", name="甲光",
                                                first_ch=3)]))]
        ents, _, log = merge_entities(batches)
        self.assertEqual(ents[0]["id"], "e_jiaguang")
        self.assertNotIn("id_realign", log)

    def test_old_realigned_id_is_not_reused_by_other_entity(self):
        """重派腾出的旧 hex id 不能再被后来者拿走：旧 id 查询必须落到新 id。"""
        old = "e_1111aaaa"
        other = "e_2222bbbb"
        batches = [("batch-01.json", batch([
            ent(id=old, name="甲光", first_ch=3),
            ent(id=other, name="甲秀", first_ch=4),
        ]))]
        ents, id_map, log = merge_entities(batches)
        by_name = {e["name"]: e for e in ents}
        self.assertEqual(by_name["甲光"]["id"], entity_id("甲光", "character"))
        self.assertEqual(by_name["甲秀"]["id"], entity_id("甲秀", "character"))
        self.assertEqual(id_map[old], entity_id("甲光", "character"))
        self.assertEqual(id_map[other], entity_id("甲秀", "character"))
        self.assertEqual(log["summary"]["id_realign"], 2)


class SameAsLintTest(unittest.TestCase):
    """lint_batch：same_as 的四类 error。"""

    def _known(self):
        return EntityIndex.from_batches([("batch-01.json", batch([
            ent(id="e_old", name="甲仙子", first_ch=10),
            ent(id="e_other", name="甲光", first_ch=10),
        ]))])

    def test_same_as_to_known_entity_passes(self):
        b = batch([ent(name="甲秀英", same_as="e_old", first_ch=10)])
        errors, _ = check(b, {}, None, known=self._known())
        self.assertFalse([e for e in errors if "same_as" in e], errors)

    def test_same_as_unknown_is_error(self):
        b = batch([ent(name="甲秀英", same_as="e_missing", first_ch=10)])
        errors, _ = check(b, {}, None, known=self._known())
        self.assertTrue(any("same_as" in e and "e_missing" in e for e in errors), errors)

    def test_same_as_non_string_is_error(self):
        b = batch([ent(name="甲秀英", same_as=123, first_ch=10)])
        errors, _ = check(b, {}, None, known=self._known())
        self.assertTrue(any("same_as" in e for e in errors), errors)

    def test_same_as_to_self_is_error(self):
        b = batch([ent(id="e_old", name="甲秀英", same_as="e_old", first_ch=10)])
        errors, _ = check(b, {}, None, known=self._known())
        self.assertTrue(any("same_as" in e and "自身" in e for e in errors), errors)

    def test_same_as_to_own_derived_id_is_error(self):
        b = batch([ent(name="甲秀英", same_as=entity_id("甲秀英", "character"),
                       first_ch=10)])
        errors, _ = check(b, {}, None, known=self._known())
        self.assertTrue(any("same_as" in e and "自身" in e for e in errors), errors)

    def test_same_as_to_same_batch_is_error(self):
        b = batch([
            ent(id="e_new", name="甲光", first_ch=10),
            ent(name="甲秀英", same_as="e_new", first_ch=10),
        ])
        errors, _ = check(b, {}, None, known=self._known())
        self.assertTrue(any("same_as" in e and "本批" in e for e in errors), errors)

    def test_same_as_type_conflict_is_error(self):
        b = batch([ent(name="甲家", type="org", same_as="e_old", first_ch=10)])
        errors, _ = check(b, {}, None, known=self._known())
        self.assertTrue(any("same_as" in e and "类型" in e for e in errors), errors)

    def test_same_as_conflict_with_explicit_id(self):
        b = batch([ent(id="e_other", name="甲秀英", same_as="e_old", first_ch=10)])
        errors, _ = check(b, {}, None, known=self._known())
        self.assertTrue(any("same_as" in e and "冲突" in e for e in errors), errors)

    def test_same_as_conflict_when_two_entities_claim_same_target(self):
        b = batch([
            ent(name="甲秀英", same_as="e_old", first_ch=10),
            ent(name="甲秀兰", same_as="e_old", first_ch=10),
        ])
        errors, _ = check(b, {}, None, known=self._known())
        conflicts = [e for e in errors if "same_as" in e and "冲突" in e]
        self.assertTrue(conflicts, errors)


if __name__ == "__main__":
    unittest.main()
