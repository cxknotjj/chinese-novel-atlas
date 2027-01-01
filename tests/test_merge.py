"""合并层单元测试：实体归并、伏笔状态、地点父节点。"""

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import _bootstrap  # noqa: E402,F401

from novel_atlas.merge.entities import merge_entities, normalize_groups  # noqa: E402
from novel_atlas.merge.chapters import merge_chapters  # noqa: E402
from novel_atlas.merge.cleanup import drop_self_battles  # noqa: E402
from novel_atlas.merge.foreshadows import apply_status, merge_foreshadows  # noqa: E402
from novel_atlas.merge.frequency import NameFreq, count_name_mentions  # noqa: E402
from novel_atlas.merge.places import merge_places  # noqa: E402
from novel_atlas.merge.realms import apply_power_history  # noqa: E402
from novel_atlas.merge.relations import merge_relations  # noqa: E402
from novel_atlas.names import is_generic_alias  # noqa: E402
from novel_atlas.refs import EntityIndex  # noqa: E402


def make_freqs(**counts):
    return {k: NameFreq(count=v, chapters=frozenset({1})) for k, v in counts.items()}


class PowerHistoryMergeTest(unittest.TestCase):
    def test_later_batch_nodes_survive(self):
        """realms.json 只覆盖早期章段时，批次里的后期节点不能丢。"""
        ents = [{"id": "e_a", "name": "甲",
                 "power_history": [{"ch": 100, "realm": "r_2"}]}]
        realms = [{"id": "r_1", "name": "炼气", "family": "fam_01", "rank": 1, "stages": []},
                  {"id": "r_2", "name": "筑基", "family": "fam_01", "rank": 2, "stages": []}]
        apply_power_history(ents, {}, realms, {"e_a": [{"ch": 10, "realm": "r_1"}]})
        self.assertEqual([p["ch"] for p in ents[0]["power_history"]], [10, 100])


class MergeEntitiesTest(unittest.TestCase):
    def test_name_and_alias_cluster_into_one_record(self):
        """同一实体跨批沿用同一个显式 id，别名桶再按别名证据并进来。"""
        batches = [
            ("batch-01.json", {"entities": [
                {"id": "e_han", "name": "甲", "type": "character", "group": "某宗",
                 "aliases": ["甲老魔"], "first_ch": 2, "desc": "少年"},
            ]}),
            ("batch-02.json", {"entities": [
                {"id": "e_han", "name": "甲", "type": "character", "group": "某宗",
                 "aliases": ["甲跑跑"], "first_ch": 1, "desc": "山村少年，后入某宗"},
            ]}),
            ("batch-03.json", {"entities": [
                {"id": "e_old", "name": "甲老魔", "type": "character", "group": "某宗",
                 "first_ch": 8, "desc": "甲的外号"},
            ]}),
        ]
        ents, id_map, log = merge_entities(
            batches, name_freqs=make_freqs(**{"甲": 1000, "甲老魔": 2, "甲跑跑": 1}))

        self.assertEqual(len(ents), 1)
        self.assertEqual(ents[0]["id"], "e_han")
        self.assertEqual(ents[0]["first_ch"], 1)
        self.assertEqual(ents[0]["desc"], "山村少年，后入某宗")
        self.assertIn("甲跑跑", ents[0]["aliases"])
        self.assertEqual(id_map["e_han"], "e_han")
        self.assertEqual(id_map["e_old"], "e_han")
        self.assertEqual(log["summary"]["output_entities"], 1)
        self.assertEqual(log["summary"]["same_id_merges"], 1)
        self.assertEqual(log["alias_merges"][0]["reason"], "alias_bucket_evidence")
        # 复核用：条目带两侧的类型与首现章，不用回批次里翻（bug.md #97）
        row = log["alias_merges"][0]
        self.assertEqual((row["merged_type"], row["merged_first_ch"]), ("character", 2))
        self.assertEqual((row["target_type"], row["target_first_ch"]), ("character", 8))

    def test_group_follows_latest_batch(self):
        """group 表示当前所属：取最后批次的值，不按早期高频值。"""
        batches = [
            ("batch-01.json", {"entities": [
                {"id": "e_a", "name": "甲", "type": "character", "group": "旧宗",
                 "first_ch": 1}]}),
            ("batch-02.json", {"entities": [
                {"id": "e_a", "name": "甲", "type": "character", "group": "新宗",
                 "first_ch": 1}]}),
        ]
        ents, _, _ = merge_entities(batches)
        self.assertEqual(len(ents), 1)
        self.assertEqual(ents[0]["group"], "新宗")

    def test_generic_group_name_is_not_used_as_faction(self):
        ents = [
            {"id": "e_han", "name": "甲", "type": "character", "group": "某宗"},
            {"id": "e_zhang", "name": "乙", "type": "character", "group": "甲"},
        ]
        normalize_groups(ents)
        self.assertEqual(ents[1]["group"], "某宗")


class AliasNameConflictTest(unittest.TestCase):
    """别名恰好是别人的正名时，默认不并簇，只记冲突。"""

    def _batches(self):
        return [
            ("batch-01.json", {"entities": [
                {"id": "e_han", "name": "甲", "type": "character",
                 "aliases": ["阿丙"], "first_ch": 1, "desc": "主角"},
                {"id": "e_bing", "name": "阿丙", "type": "character",
                 "first_ch": 120, "desc": "某谷同门"},
            ]}),
        ]

    def test_proper_name_alias_does_not_merge_by_default(self):
        ents, id_map, log = merge_entities(self._batches())
        self.assertEqual(len(ents), 2)
        names = {e["name"] for e in ents}
        self.assertIn("阿丙", names)
        self.assertEqual(log["summary"]["alias_name_conflicts"], 1)
        conflict = log["alias_conflicts"][0]
        self.assertEqual(conflict["alias"], "阿丙")
        self.assertEqual(conflict["owner_id"], "e_han")
        self.assertEqual(conflict["target_id"], "e_bing")

    def test_whitelisted_pair_still_merges(self):
        ents, id_map, log = merge_entities(
            self._batches(), overrides={"merge": [["e_han", "e_bing"]]})
        self.assertEqual(len(ents), 1)
        self.assertEqual(log["summary"]["alias_name_conflicts"], 0)

    def test_generic_alias_is_not_a_conflict(self):
        batches = [
            ("batch-01.json", {"entities": [
                {"id": "e_ding", "name": "丁", "type": "character",
                 "aliases": ["蓝衣人"], "first_ch": 79, "desc": "某宗弟子"},
                {"id": "e_lanyi", "name": "蓝衣人", "type": "character",
                 "first_ch": 190, "desc": "另一处出现的蓝衣人"},
            ]}),
        ]
        ents, _, log = merge_entities(batches)
        self.assertEqual(len(ents), 2)
        self.assertEqual(log["summary"]["alias_name_conflicts"], 0)


class FrequencyTest(unittest.TestCase):
    """全文提及频次：次数、出现章集合，重叠称呼都要数到。"""

    def test_count_mentions_overlapping_names_and_chapters(self):
        got = count_name_mentions({1: "甲乙甲", 2: "乙"}, ["甲", "乙", "甲乙", "丙"])
        self.assertEqual(got["甲"].count, 2)
        self.assertEqual(got["乙"].count, 2)
        self.assertEqual(got["甲乙"].count, 1)
        self.assertEqual(got["丙"].count, 0)
        self.assertEqual(got["甲"].chapters, frozenset({1}))
        self.assertEqual(got["乙"].chapters, frozenset({1, 2}))
        self.assertEqual(got["乙"].first_ch, 1)
        self.assertEqual(count_name_mentions({1: "x"}, []), {})


class AliasEvidenceTest(unittest.TestCase):
    """别名恰好是别人正名时，按独立记载 / 共现 / 全文频次证据判定。"""

    def test_desc_mentioning_owner_is_still_independent(self):
        # desc 里点名 owner 不再等价于别名桶（厉飞雨「韩立知交」误并回归）。
        batches = [
            ("batch-01.json", {"entities": [
                {"id": "e_han", "name": "甲", "type": "character",
                 "aliases": ["阿丙"], "first_ch": 1, "desc": "主角"},
            ]}),
            ("batch-02.json", {"entities": [
                {"id": "e_bing", "name": "阿丙", "type": "character",
                 "first_ch": 20, "desc": "甲的知交，某谷同门",
                 "attrs": {"性格": "爽直"}},
            ]}),
        ]
        ents, _, log = merge_entities(batches, name_freqs=make_freqs(**{"甲": 1000, "阿丙": 5}))
        self.assertEqual(len(ents), 2)
        self.assertEqual(log["summary"]["alias_name_conflicts"], 1)
        conflict = log["alias_conflicts"][0]
        self.assertEqual(conflict["reason"], "independent")
        self.assertEqual(conflict["owner_mentions"], 1000)
        self.assertEqual(conflict["target_mentions"], 5)

    def test_same_batch_desc_mentioning_owner_does_not_merge(self):
        batches = [("batch-01.json", {"entities": [
            {"id": "e_han", "name": "甲", "type": "character",
             "aliases": ["阿丙"], "first_ch": 1, "desc": "主角"},
            {"id": "e_bing", "name": "阿丙", "type": "character",
             "first_ch": 2, "desc": "甲的知交", "attrs": {"性格": "爽直"}},
        ]})]
        ents, _, log = merge_entities(batches, name_freqs=make_freqs(**{"甲": 1000, "阿丙": 5}))
        self.assertEqual(len(ents), 2)
        self.assertEqual(log["alias_conflicts"][0]["reason"], "cooccur")

    def test_placeholder_bucket_merges_with_frequency_evidence(self):
        batches = [
            ("batch-01.json", {"entities": [
                {"id": "e_han", "name": "甲", "type": "character",
                 "aliases": ["阿丙"], "first_ch": 1, "desc": "少年"},
            ]}),
            ("batch-02.json", {"entities": [
                {"id": "e_bing", "name": "阿丙", "type": "character",
                 "first_ch": 20, "desc": "甲的化名"},
            ]}),
        ]
        ents, id_map, log = merge_entities(batches, name_freqs=make_freqs(**{"甲": 1000, "阿丙": 2}))
        self.assertEqual(len(ents), 1)
        self.assertEqual(ents[0]["id"], "e_han")
        self.assertEqual(id_map["e_bing"], "e_han")
        self.assertEqual(log["summary"]["alias_name_conflicts"], 0)
        self.assertEqual([m["reason"] for m in log["alias_merges"]],
                         ["alias_bucket_evidence"])

    def test_placeholder_bucket_without_freqs_is_conservative(self):
        batches = [
            ("batch-01.json", {"entities": [
                {"id": "e_han", "name": "甲", "type": "character",
                 "aliases": ["阿丙"], "first_ch": 1, "desc": "少年"},
            ]}),
            ("batch-02.json", {"entities": [
                {"id": "e_bing", "name": "阿丙", "type": "character",
                 "first_ch": 20, "desc": "甲的化名"},
            ]}),
        ]
        ents, _, log = merge_entities(batches)
        self.assertEqual(len(ents), 2)
        conflict = log["alias_conflicts"][0]
        self.assertEqual(conflict["reason"], "not_bucket")
        self.assertNotIn("owner_mentions", conflict)

    def test_placeholder_bucket_with_similar_frequency_does_not_merge(self):
        batches = [
            ("batch-01.json", {"entities": [
                {"id": "e_han", "name": "甲", "type": "character",
                 "aliases": ["阿丙"], "first_ch": 1, "desc": "少年"},
            ]}),
            ("batch-02.json", {"entities": [
                {"id": "e_bing", "name": "阿丙", "type": "character",
                 "first_ch": 20, "desc": "甲的化名"},
            ]}),
        ]
        ents, _, log = merge_entities(batches, name_freqs=make_freqs(**{"甲": 1000, "阿丙": 100}))
        self.assertEqual(len(ents), 2)
        self.assertEqual(log["alias_conflicts"][0]["reason"], "frequency_ratio")

    def test_relation_endpoint_target_is_independent(self):
        batches = [
            ("batch-01.json", {
                "entities": [
                    {"id": "e_han", "name": "甲", "type": "character",
                     "aliases": ["阿丙"], "first_ch": 1, "desc": "主角"},
                ],
                "relations": [{"s": "e_bing", "t": "e_han", "type": "social"}],
            }),
            ("batch-02.json", {"entities": [
                {"id": "e_bing", "name": "阿丙", "type": "character",
                 "first_ch": 20, "desc": "甲的化名"},
            ]}),
        ]
        ents, _, log = merge_entities(batches, name_freqs=make_freqs(**{"甲": 1000, "阿丙": 2}))
        self.assertEqual(len(ents), 2)
        self.assertEqual(log["alias_conflicts"][0]["reason"], "independent")

    def test_all_alias_owners_checked_against_canonical_target(self):
        batches = [
            ("batch-01.json", {"entities": [
                {"id": "e_han", "name": "甲", "type": "character",
                 "aliases": ["阿丙"], "first_ch": 1, "desc": "主角"},
            ]}),
            ("batch-03.json", {"entities": [
                {"id": "e_yi", "name": "乙", "type": "character",
                 "aliases": ["阿丙"], "first_ch": 3, "desc": "另一位"},
            ]}),
            ("batch-02.json", {"entities": [
                {"id": "e_bing", "name": "阿丙", "type": "character",
                 "first_ch": 20, "desc": "甲的知交", "attrs": {"性格": "爽直"}},
            ]}),
        ]
        ents, _, log = merge_entities(
            batches, name_freqs=make_freqs(**{"甲": 1000, "乙": 10, "阿丙": 5}))
        self.assertEqual(len(ents), 3)
        self.assertEqual(log["summary"]["alias_name_conflicts"], 2)
        self.assertEqual({c["owner_id"] for c in log["alias_conflicts"]},
                         {"e_han", "e_yi"})
        self.assertTrue(all(c["reason"] == "independent"
                            for c in log["alias_conflicts"]))

    def test_cooccur_chapters_are_recorded_as_diagnostic(self):
        freqs = {
            "甲": NameFreq(count=10, chapters=frozenset({1, 2, 3})),
            "阿丙": NameFreq(count=5, chapters=frozenset({2, 3, 4})),
        }
        batches = [
            ("batch-01.json", {"entities": [
                {"id": "e_han", "name": "甲", "type": "character",
                 "aliases": ["阿丙"], "first_ch": 1, "desc": "主角"},
            ]}),
            ("batch-02.json", {"entities": [
                {"id": "e_bing", "name": "阿丙", "type": "character",
                 "first_ch": 20, "desc": "甲的知交", "attrs": {"性格": "爽直"}},
            ]}),
        ]
        _, _, log = merge_entities(batches, name_freqs=freqs)
        self.assertEqual(log["alias_conflicts"][0]["cooccur_chapters"], [2, 3])


class HeadFrequencyTest(unittest.TestCase):
    def test_full_text_frequency_outranks_first_ch_for_head(self):
        batches = [
            ("batch-01.json", {"entities": [
                {"id": "e_a", "name": "甲", "type": "character",
                 "aliases": ["阿号"], "first_ch": 10, "desc": "甲"},
            ]}),
            ("batch-02.json", {"entities": [
                {"id": "e_b", "name": "乙", "type": "character",
                 "aliases": ["阿号"], "first_ch": 2, "desc": "乙"},
            ]}),
        ]
        ents, _, _ = merge_entities(
            batches, name_freqs=make_freqs(**{"甲": 100, "乙": 5, "阿号": 1}))
        self.assertEqual(len(ents), 1)
        self.assertEqual(ents[0]["name"], "甲")
        # 无频次数据时退回原有 _freq + 首现章兜底。
        ents2, _, _ = merge_entities(batches)
        self.assertEqual(ents2[0]["name"], "乙")


class GenericAliasTest(unittest.TestCase):
    """职务/称谓别名不参与归并：两个角色共用「大长老」不能并成一个人。"""

    def test_role_and_appellation_aliases_are_generic(self):
        for a in ("大长老", "太上长老", "掌门", "师兄", "道友", "白须老者",
                  "老怪物", "老家伙", "小家伙"):
            self.assertTrue(is_generic_alias(a), a)

    def test_descriptor_alias_is_generic(self):
        for a in ("冷艳女子", "蒙面女子", "文姓青年", "云姓老者", "陈氏女修",
                  "本侯", "侍妾"):
            self.assertTrue(is_generic_alias(a), a)

    def test_title_address_aliases_are_generic(self):
        # 单字前缀（姓或名首字）+ 称谓 / 「某」、复姓 + 称谓：不指向具体人
        for a in ("甲师兄", "甲长老", "甲道友", "甲师妹", "甲某", "欧阳道友"):
            self.assertTrue(is_generic_alias(a), a)

    def test_descriptor_rank_identity_and_object_aliases_are_generic(self):
        for a in ("宫装女子", "紫袍大汉", "灰袍老者", "吊眉汉子", "中年儒生",
                  "二哥", "七叔", "四师母", "大小姐",
                  "宫主", "童子", "老妪", "侏儒", "本妃",
                  "雷珠", "巨蟒", "古灯", "银色傀儡", "黑色山峰", "金猿", "迷你麒麟", "白蜘蛛"):
            self.assertTrue(is_generic_alias(a), a)

    def test_proper_nickname_is_personal(self):
        # 两字以上名字/尊号 + 称谓（如 甲光大人）、以及普通昵称仍是专称，不进泛称
        for a in ("甲老魔", "甲光大人", "甲澜道友", "阿丙", "甲号"):
            self.assertFalse(is_generic_alias(a), a)

    def test_shared_title_alias_does_not_merge_two_people(self):
        batches = [("batch-01.json", {"entities": [
            {"id": "e_a", "name": "甲儿", "type": "character", "group": "甲宗",
             "aliases": ["甲师妹"], "first_ch": 10, "desc": "甲宗弟子"},
        ]}), ("batch-02.json", {"entities": [
            {"id": "e_b", "name": "乙馨", "type": "character", "group": "乙宫",
             "aliases": ["甲师妹"], "first_ch": 300, "desc": "乙宫长老"},
        ]})]
        ents, _, log = merge_entities(batches)
        self.assertEqual(len(ents), 2)
        self.assertEqual(log["summary"]["alias_merges"], 0)

    def test_shared_named_address_still_merges(self):
        batches = [("batch-01.json", {"entities": [
            {"id": "e_a", "name": "甲光", "type": "character",
             "aliases": ["甲光大人"], "first_ch": 10, "desc": "甲"},
        ]}), ("batch-02.json", {"entities": [
            {"id": "e_b", "name": "甲光老祖", "type": "character",
             "aliases": ["甲光大人"], "first_ch": 20, "desc": "乙"},
        ]})]
        ents, _, log = merge_entities(batches)
        self.assertEqual(len(ents), 1)
        self.assertEqual(log["summary"]["alias_merges"], 1)

    def test_shared_role_alias_does_not_merge_two_people(self):
        batches = [("batch-01.json", {"entities": [
            {"id": "e_a", "name": "甲长老", "type": "character", "group": "甲宗",
             "aliases": ["大长老"], "first_ch": 10, "desc": "甲宗长老"},
            {"id": "e_b", "name": "乙", "type": "character", "group": "乙盟",
             "aliases": ["大长老"], "first_ch": 300, "desc": "散修"},
        ]})]
        ents, _, log = merge_entities(batches)
        self.assertEqual(len(ents), 2)
        self.assertEqual(log["summary"]["alias_merges"], 0)

    def test_shared_appellation_does_not_merge_two_people(self):
        batches = [("batch-01.json", {"entities": [
            {"id": "e_a", "name": "甲", "type": "character",
             "aliases": ["老怪物"], "first_ch": 10, "desc": "某宗长老"},
            {"id": "e_b", "name": "乙", "type": "character",
             "aliases": ["老怪物"], "first_ch": 300, "desc": "附身傀儡的残魂"},
        ]})]
        ents, _, log = merge_entities(batches)
        self.assertEqual(len(ents), 2)
        self.assertEqual(log["summary"]["alias_merges"], 0)


class CooccurrenceTest(unittest.TestCase):
    """同一批次里同时出现的两个 id 是两个人，别名不能把他们连起来。"""

    def test_cooccurring_records_do_not_merge(self):
        batches = [("batch-01.json", {"entities": [
            {"id": "e_a", "name": "甲", "type": "character", "aliases": ["甲号"]},
            {"id": "e_b", "name": "乙", "type": "character", "aliases": ["甲号"]},
        ]})]
        ents, _, log = merge_entities(batches)
        self.assertEqual(len(ents), 2)
        self.assertEqual(log["summary"]["cooccurrence_blocks"], 1)

    def test_same_alias_across_batches_still_merges(self):
        batches = [
            ("batch-01.json", {"entities": [
                {"id": "e_a", "name": "甲", "type": "character", "aliases": ["甲号"]},
            ]}),
            ("batch-02.json", {"entities": [
                {"id": "e_b", "name": "乙", "type": "character", "aliases": ["甲号"]},
            ]}),
        ]
        ents, _, log = merge_entities(batches)
        self.assertEqual(len(ents), 1)
        self.assertEqual(log["summary"]["cooccurrence_blocks"], 0)


class RealmConflictTest(unittest.TestCase):
    """一个实体只该有一套当前修为；并簇后并存两套就要报出来。"""

    def test_alias_cluster_with_two_realms_is_reported(self):
        batches = [
            ("batch-01.json", {"entities": [
                {"id": "e_a", "name": "甲", "type": "character", "aliases": ["甲号"],
                 "first_ch": 10, "attrs": {"修为": "元婴中期顶峰"}},
            ]}),
            ("batch-02.json", {"entities": [
                {"id": "e_b", "name": "乙", "type": "character", "aliases": ["甲号"],
                 "first_ch": 90, "attrs": {"修为": "元婴后期"}},
            ]}),
        ]
        ents, _, log = merge_entities(batches)
        self.assertEqual(len(ents), 1)
        self.assertEqual(log["summary"]["realm_conflicts"], 1)
        values = {x["realm"] for x in log["realm_conflicts"][0]["values"]}
        self.assertEqual(values, {"元婴中期顶峰", "元婴后期"})

    def test_same_name_progression_is_not_a_conflict(self):
        batches = [
            ("batch-01.json", {"entities": [
                {"id": "e_a", "name": "甲", "type": "character",
                 "first_ch": 10, "attrs": {"修为": "筑基初期"}}]}),
            ("batch-02.json", {"entities": [
                {"id": "e_a", "name": "甲", "type": "character",
                 "first_ch": 90, "attrs": {"修为": "结丹初期"}}]}),
        ]
        ents, _, log = merge_entities(batches)
        self.assertEqual(len(ents), 1)
        self.assertEqual(log["summary"]["realm_conflicts"], 0)


class SplitOverrideTest(unittest.TestCase):
    """split 没生效时要报出来，不能让人以为改完 overrides 就拆开了。"""

    def test_same_name_records_are_not_merged_by_name(self):
        """同名同类型不再自动合并：两个显式 id 保持两条，split 自然生效。"""
        batches = [("batch-01.json", {"entities": [
            {"id": "e_a", "name": "甲", "type": "character", "group": "甲宗"},
            {"id": "e_b", "name": "甲", "type": "character", "group": "乙宗"},
        ]})]
        ents, _, log = merge_entities(batches, overrides={"split": {"e_a": ["e_b"]}})
        self.assertEqual(len(ents), 2)
        self.assertEqual(log["summary"]["split_ineffective"], 0)

    def test_effective_split_is_quiet(self):
        batches = [("batch-01.json", {"entities": [
            {"id": "e_a", "name": "甲", "type": "character", "aliases": ["甲号"]},
            {"id": "e_b", "name": "乙", "type": "character", "aliases": ["甲号"]},
        ]})]
        ents, _, log = merge_entities(batches, overrides={"split": {"e_a": ["e_b"]}})
        self.assertEqual(len(ents), 2)
        self.assertEqual(log["summary"]["split_ineffective"], 0)


class ForeshadowTest(unittest.TestCase):
    def test_near_identical_content_merges_even_with_different_thread(self):
        batches = [
            ("batch-01.json", {"foreshadows": [
                {"id": "f_a", "content": "甲身上的神秘小瓶尚未解开", "thread": "小瓶", "plant_ch": 2},
                {"id": "f_b", "content": "甲身上的神秘小瓶尚未解开", "thread": "身世", "plant_ch": 2},
            ]}),
            ("batch-02.json", {"foreshadows": [
                {"id": "f_c", "content": "甲身上的神秘小瓶尚未解开", "thread": "小瓶", "plant_ch": 3},
            ]}),
        ]
        out = merge_foreshadows(batches)
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0]["id"], "f_a")

    def test_status_uses_last_mention_and_keeps_manual_drop(self):
        data = {
            "meta": {"chapters": 200},
            "chapters": [{"ch": i} for i in range(1, 201)],
            "foreshadows": [
                {"plant_ch": 10, "payoff_ch": 30, "status": "planted"},
                {"plant_ch": 5, "last_mention_ch": 190, "status": "overdue"},
                {"plant_ch": 5, "status": "planted"},
                {"plant_ch": 5, "status": "dropped"},
            ],
        }
        thr, changed = apply_status(data)
        self.assertEqual(thr, 50)
        self.assertEqual(data["foreshadows"][0]["status"], "paid")
        self.assertEqual(data["foreshadows"][1]["status"], "planted")
        self.assertEqual(data["foreshadows"][2]["status"], "overdue")
        self.assertEqual(data["foreshadows"][3]["status"], "dropped")
        self.assertEqual(changed, 3)


class PlacesTest(unittest.TestCase):
    def test_parent_name_and_entity_name_are_resolved(self):
        batches = [
            ("batch-01.json", {"places": [
                {"id": "p_cave", "name": "山洞", "parent": None},
                {"id": "p_valley", "name": "山谷", "parent": "山洞"},
                {"id": "p_sect", "name": "宗门", "parent": "e_huang"},
            ]}),
        ]
        out = merge_places(
            batches,
            taken_ids={"e_huang"},
            entity_names={"e_huang": "某谷"},
        )
        by_name = {p["name"]: p for p in out}
        self.assertEqual(by_name["山谷"]["parent"], "p_cave")
        self.assertIsNone(by_name["宗门"]["parent"])
        self.assertEqual(by_name["宗门"]["attrs"]["所属势力"], "某谷")

    def test_duplicate_row_fills_missing_taxonomy(self):
        """同名重复行：先出现的那条没标 level 时，后一条能补上。

        批次是按章抽的，同一个地点在前后批次里各写一次很常见。level 只在其中
        一条上标注时，若按「第一条说了算」就会整片丢失（真书踩过：一次重建
        掉了 172 个 branch）。
        """
        batches = [
            ("batch-01.json", {"places": [
                {"id": "p_peak", "name": "某峰", "parent": "p_sect"},
            ]}),
            ("batch-02.json", {"places": [
                {"id": "p_peak2", "name": "某峰", "parent": "p_sect",
                 "level": 3, "branch": "continent"},
            ]}),
        ]
        out = merge_places(batches)
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0]["level"], 3)
        self.assertEqual(out[0]["branch"], "continent")

    def test_duplicate_row_does_not_override_existing_taxonomy(self):
        """先出现的那条已经标好 level 时，后一条不覆盖。"""
        batches = [
            ("batch-01.json", {"places": [
                {"id": "p_peak", "name": "某峰", "parent": "p_sect",
                 "level": 3, "branch": "continent"},
            ]}),
            ("batch-02.json", {"places": [
                {"id": "p_peak2", "name": "某峰", "parent": "p_sect",
                 "level": 4, "branch": "realm"},
            ]}),
        ]
        out = merge_places(batches)
        self.assertEqual(out[0]["level"], 3)
        self.assertEqual(out[0]["branch"], "continent")

    def test_duplicate_name_new_id_remaps_child_parent(self):
        """下一批用新 id 重抽同名地点时，子地点的 parent 要重映射到保留的 id。

        以前只按名字归并、丢掉新 id，子地点 parent 指向被丢的 id，merge 后
        变成 None，直到 build 才报悬空 parent。
        """
        batches = [
            ("batch-01.json", {"places": [
                {"id": "p_sect", "name": "青岩宗", "level": 4, "branch": "continent"},
            ]}),
            ("batch-02.json", {"places": [
                {"id": "p_sect2", "name": "青岩宗", "level": 4, "branch": "continent"},
                {"id": "p_hall", "name": "青岩大殿", "parent": "p_sect2",
                 "level": 4, "branch": "continent"},
            ]}),
        ]
        out = merge_places(batches)
        by_name = {p["name"]: p for p in out}
        self.assertEqual(by_name["青岩宗"]["id"], "p_sect")
        self.assertEqual(by_name["青岩大殿"]["parent"], "p_sect")


class MergeRelationsTest(unittest.TestCase):
    """关系是无向边：批次各自抽取，同一件事换个语序就会写反。"""

    @staticmethod
    def one(s, t, **kw):
        rec = {"s": s, "t": t, "type": kw.pop("type", "social"),
               "evidence": [{"coordinate": kw.pop("coord"), "quote": kw.pop("quote")}]}
        rec.update(kw)
        return rec

    def test_reverse_declaration_merges_into_one(self):
        """A→B 与 B→A 是同一个关系，不能留两条（否则度数虚高、面板重复）。"""
        got = merge_relations([
            ("b1", {"relations": [self.one("e_a", "e_b", label="同门", weight=0.9,
                                          first_ch=8, coord="ch8:p2", quote="甲")]}),
            ("b2", {"relations": [self.one("e_b", "e_a", label="同门", weight=0.6,
                                          first_ch=12, coord="ch12:p1", quote="乙")]}),
        ], EntityIndex())
        self.assertEqual(len(got), 1)
        # 保留 weight 大的那份，s/t 原样留着（书写顺序不表示方向）
        self.assertEqual((got[0]["s"], got[0]["t"]), ("e_a", "e_b"))
        self.assertEqual(got[0]["weight"], 0.9)
        self.assertEqual(got[0]["label"], "同门")

    def test_reverse_declaration_unions_evidence(self):
        """合并不能丢证据：两条记录各自的坐标都要留下。"""
        got = merge_relations([
            ("b1", {"relations": [self.one("e_a", "e_b", weight=0.9, first_ch=8,
                                          coord="ch8:p2", quote="甲")]}),
            ("b2", {"relations": [self.one("e_b", "e_a", weight=0.6, first_ch=12,
                                          coord="ch12:p1", quote="乙")]}),
        ], EntityIndex())
        self.assertEqual([e["coordinate"] for e in got[0]["evidence"]],
                         ["ch8:p2", "ch12:p1"])

    def test_same_direction_evidence_is_unioned(self):
        """同向重复是「后续批次补证据」，不是重复行：证据并集，不是二选一。"""
        got = merge_relations([
            ("b1", {"relations": [self.one("e_a", "e_b", type="conflict", weight=0.7,
                                          first_ch=1, coord="ch1:p1", quote="甲")]}),
            ("b2", {"relations": [self.one("e_a", "e_b", type="conflict", weight=0.7,
                                          first_ch=3, coord="ch3:p1", quote="乙")]}),
        ], EntityIndex())
        self.assertEqual(len(got), 1)
        self.assertEqual([e["coordinate"] for e in got[0]["evidence"]],
                         ["ch1:p1", "ch3:p1"])

    def test_duplicate_evidence_is_deduped(self):
        got = merge_relations([
            ("b1", {"relations": [self.one("e_a", "e_b", weight=0.5, first_ch=2,
                                          coord="ch2:p1", quote="同一句")]}),
            ("b2", {"relations": [self.one("e_b", "e_a", weight=0.5, first_ch=2,
                                          coord="ch2:p1", quote="同一句")]}),
        ], EntityIndex())
        self.assertEqual(len(got), 1)
        self.assertEqual(len(got[0]["evidence"]), 1)

    def test_first_ch_takes_earliest(self):
        got = merge_relations([
            ("b1", {"relations": [self.one("e_a", "e_b", weight=0.4, first_ch=9,
                                          coord="ch9:p1", quote="甲")]}),
            ("b2", {"relations": [self.one("e_b", "e_a", weight=0.9, first_ch=4,
                                          coord="ch4:p1", quote="乙")]}),
        ], EntityIndex())
        # 首现章与 weight 胜出者无关：取文本首次出现的那一章
        self.assertEqual(got[0]["first_ch"], 4)

    def test_different_type_stays_separate(self):
        """同一对实体可以同时是「同门」和「敌对」，只合并同 type 的。"""
        got = merge_relations([
            ("b1", {"relations": [self.one("e_a", "e_b", type="social", weight=0.6,
                                          first_ch=2, coord="ch2:p1", quote="甲")]}),
            ("b2", {"relations": [self.one("e_b", "e_a", type="conflict", weight=0.8,
                                          first_ch=5, coord="ch5:p1", quote="乙")]}),
        ], EntityIndex())
        self.assertEqual(len(got), 2)
        self.assertEqual({r["type"] for r in got}, {"social", "conflict"})

    def test_id_map_applies_before_keying(self):
        """别名归并后同一实体换了 id，仍要按新 id 去重。"""
        got = merge_relations([
            ("b1", {"relations": [self.one("e_a", "e_b", weight=0.9, first_ch=1,
                                          coord="ch1:p1", quote="甲")]}),
            ("b2", {"relations": [self.one("e_b", "e_a2", weight=0.9, first_ch=6,
                                          coord="ch6:p1", quote="乙")]}),
        ], EntityIndex(renames={"e_a2": "e_a"}))
        self.assertEqual(len(got), 1)


class ChaptersTest(unittest.TestCase):
    def test_title_comes_from_chunk_meta_not_model(self):
        """标题是原文事实：模型转写改了字，也要以 chunk-meta 为准。

        实测《某书》前 200 章有 9 章被模型改写（第 91 章原文「抢宝」
        被写成「剑芒对飞剑」）。chunk-meta 是逐字从源文件切出来的，唯一可信。
        """
        batches = [("batch-01.json", {"chapters": [
            {"ch": 91, "title": "剑芒对飞剑", "summary": "斗法", "words": 1},
        ]})]
        cm = {"chapters": [{"ch": 91, "vol": 1, "title": "抢宝", "words": 2076}]}
        out = merge_chapters(batches, cm)
        self.assertEqual(out[0]["title"], "抢宝")
        self.assertEqual(out[0]["words"], 2076)
        self.assertEqual(out[0]["volume"], "v1")
        self.assertEqual(out[0]["summary"], "斗法")   # 摘要仍然取模型输出

    def test_missing_meta_title_keeps_model_title(self):
        """meta 没标题时不能清空——老产物或手写 meta 可能只有字数和卷。"""
        batches = [("batch-01.json", {"chapters": [{"ch": 1, "title": "自拟标题"}]})]
        out = merge_chapters(batches, {"chapters": [{"ch": 1, "vol": 1, "words": 100}]})
        self.assertEqual(out[0]["title"], "自拟标题")


class BatchOrderTest(unittest.TestCase):
    def test_batch_files_sort_by_number_not_lexicographically(self):
        """batch-100 不能排到 batch-11 前面：批次顺序决定后批覆盖前批的字段。"""
        import json
        import tempfile
        from novel_atlas.batches import batch_index, batch_sort_key, load_batches

        self.assertEqual(batch_index("batch-07.json"), 7)
        self.assertEqual(batch_index("batch-100.json"), 100)
        self.assertIsNone(batch_index("other.json"))
        names = ["batch-01.json", "batch-02.json", "batch-11.json",
                 "batch-99.json", "batch-100.json", "batch-101.json"]
        with tempfile.TemporaryDirectory() as d:
            for n in names:
                (Path(d) / n).write_text(json.dumps({"entities": []}), encoding="utf-8")
            got = [name for name, _ in load_batches(d)]
        self.assertEqual(got, names)
        self.assertTrue(batch_sort_key("batch-11.json") < batch_sort_key("batch-100.json"))


class EntityFieldTakeoverTest(unittest.TestCase):
    def test_desc_uses_latest_non_empty_batch_not_longest(self):
        """简介描述当前状态：后批非空覆盖前批，哪怕更短；后批留空不擦除。"""
        batches = [
            ("batch-01.json", {"entities": [
                {"id": "e_a", "name": "甲", "type": "character",
                 "desc": "很早以前的冗长旧简介，字数更多但已经过时"}]}),
            ("batch-02.json", {"entities": [
                {"id": "e_a", "name": "甲", "type": "character", "desc": "最新状态"}]}),
            ("batch-03.json", {"entities": [
                {"id": "e_a", "name": "甲", "type": "character", "desc": ""}]}),
        ]
        ents, _, _ = merge_entities(batches)
        self.assertEqual(ents[0]["desc"], "最新状态")

    def test_alias_cluster_does_not_override_head_current_fields(self):
        """别名/马甲的退场章与属性不能盖掉主记录的身份、修为和最后一章。"""
        batches = [
            ("batch-01.json", {"entities": [
                {"id": "e_main", "name": "甲", "type": "character", "group": "新盟",
                 "aliases": ["甲老魔"], "first_ch": 1, "desc": "主线状态",
                 "attrs": {"身份": "盟主", "修为": "九转"}}]}),
            ("batch-02.json", {"entities": [
                {"id": "e_mask", "name": "甲老魔", "type": "character", "group": "旧宗",
                 "first_ch": 2, "last_ch": 4, "desc": "甲的马甲，早已退场，简介更长",
                 "attrs": {"身份": "马甲", "修为": "四转"}}]}),
        ]
        # 目标有独立记载，按新策略不自动当别名桶；这里用白名单强制并簇来测主记录吸收规则。
        ents, _, log = merge_entities(
            batches, overrides={"merge": [["e_main", "e_mask"]]})
        self.assertEqual(len(ents), 1)
        e = ents[0]
        self.assertEqual(e["name"], "甲")
        self.assertEqual(e["desc"], "主线状态")
        self.assertEqual(e["attrs"]["身份"], "盟主")
        self.assertEqual(e["attrs"]["修为"], "九转")
        self.assertIsNone(e.get("last_ch"))
        self.assertEqual(e["group"], "新盟")
        self.assertEqual(log["summary"]["output_entities"], 1)


if __name__ == "__main__":
    unittest.main()


class SelfBattleCleanupTest(unittest.TestCase):
    def test_alias_collapsed_battle_is_dropped(self):
        """别名并簇后双方落到同一实体的对战要在合并层清掉。"""
        chaps = [
            {"ch": 1, "battles": [{"a": "e_a", "b": "e_a"}, {"a": "e_a", "b": "e_b"}]},
            {"ch": 2, "battles": None},
        ]
        dropped = drop_self_battles(chaps)
        self.assertEqual(dropped, 1)
        self.assertEqual(chaps[0]["battles"], [{"a": "e_a", "b": "e_b"}])
        self.assertEqual(chaps[1]["battles"], [])


class ImportantMergeTest(unittest.TestCase):
    def test_any_true_wins_and_false_is_omitted(self):
        batches = [
            ("batch-01.json", {"entities": [
                {"id": "e_a", "name": "甲", "type": "character", "group": "某宗",
                 "aliases": [], "first_ch": 1, "important": False},
            ]}),
            ("batch-02.json", {"entities": [
                {"id": "e_a2", "name": "甲", "type": "character", "group": "某宗",
                 "aliases": [], "first_ch": 5, "important": True},
            ]}),
            ("batch-03.json", {"entities": [
                {"id": "e_b", "name": "乙", "type": "character", "group": "某宗",
                 "aliases": [], "first_ch": 2, "important": False},
            ]}),
        ]
        ents, _, _ = merge_entities(batches)
        by_name = {e["name"]: e for e in ents}
        self.assertIs(by_name["甲"].get("important"), True)
        self.assertNotIn("important", by_name["乙"])

    def test_important_survives_alias_cluster(self):
        batches = [
            ("batch-01.json", {"entities": [
                {"id": "e_a", "name": "甲", "type": "character", "group": "某宗",
                 "aliases": ["甲老魔"], "first_ch": 1},
            ]}),
            ("batch-02.json", {"entities": [
                {"id": "e_b", "name": "甲老魔", "type": "character", "group": "某宗",
                 "first_ch": 8, "important": True},
            ]}),
        ]
        ents, _, _ = merge_entities(
            batches, name_freqs=make_freqs(**{"甲": 1000, "甲老魔": 2}))
        self.assertEqual(len(ents), 1)
        self.assertIs(ents[0].get("important"), True)
