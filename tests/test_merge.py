"""合并层单元测试：实体归并、伏笔状态、地点父节点。"""

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import _bootstrap  # noqa: E402,F401

from novel_atlas.merge.entities import merge_entities, normalize_groups  # noqa: E402
from novel_atlas.merge.chapters import merge_chapters  # noqa: E402
from novel_atlas.merge.foreshadows import apply_status, merge_foreshadows  # noqa: E402
from novel_atlas.merge.places import merge_places  # noqa: E402
from novel_atlas.merge.realms import apply_power_history  # noqa: E402
from novel_atlas.names import is_generic_alias  # noqa: E402


class PowerHistoryMergeTest(unittest.TestCase):
    def test_later_batch_nodes_survive(self):
        """realms.json 只覆盖早期章段时，批次里的后期节点不能丢。"""
        ents = [{"id": "e_a", "name": "甲",
                 "power_history": [{"ch": 100, "realm": "r_2"}]}]
        realms = [{"id": "r_1", "name": "炼气", "order": 1, "stages": []},
                  {"id": "r_2", "name": "筑基", "order": 2, "stages": []}]
        apply_power_history(ents, {}, realms, {"e_a": [{"ch": 10, "realm": "r_1"}]})
        self.assertEqual([p["ch"] for p in ents[0]["power_history"]], [10, 100])


class MergeEntitiesTest(unittest.TestCase):
    def test_name_and_alias_cluster_into_one_record(self):
        batches = [
            ("batch-01.json", {"entities": [
                {"id": "e_han", "name": "甲", "type": "character", "group": "某宗",
                 "aliases": ["甲老魔"], "first_ch": 2, "desc": "少年"},
                {"id": "e_old", "name": "甲老魔", "type": "character", "group": "某宗",
                 "first_ch": 8, "desc": "外人眼中的甲"},
            ]}),
            ("batch-02.json", {"entities": [
                {"id": "e_han2", "name": "甲", "type": "character", "group": "某宗",
                 "aliases": ["甲跑跑"], "first_ch": 1, "desc": "山村少年，后入某宗"},
            ]}),
        ]
        ents, id_map, log = merge_entities(batches)

        self.assertEqual(len(ents), 1)
        self.assertEqual(ents[0]["id"], "e_han")
        self.assertEqual(ents[0]["first_ch"], 1)
        self.assertEqual(ents[0]["desc"], "山村少年，后入某宗")
        self.assertIn("甲跑跑", ents[0]["aliases"])
        self.assertEqual(id_map["e_han2"], "e_han")
        self.assertEqual(id_map["e_old"], "e_han")
        self.assertEqual(log["summary"]["output_entities"], 1)

    def test_group_follows_latest_batch(self):
        """group 表示当前所属：取最后批次的值，不按早期高频值。"""
        batches = [
            ("batch-01.json", {"entities": [
                {"id": "e_a", "name": "甲", "type": "character", "group": "旧宗",
                 "first_ch": 1}]}),
            ("batch-02.json", {"entities": [
                {"id": "e_a2", "name": "甲", "type": "character", "group": "新宗",
                 "first_ch": 1}]}),
        ]
        ents, _, _ = merge_entities(batches)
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

    def test_proper_nickname_is_personal(self):
        for a in ("甲师兄", "甲长老", "甲道友", "甲老魔", "阿丙", "甲号"):
            self.assertFalse(is_generic_alias(a), a)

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
        batches = [("batch-01.json", {"entities": [
            {"id": "e_a", "name": "甲", "type": "character",
             "first_ch": 10, "attrs": {"修为": "筑基初期"}},
            {"id": "e_b", "name": "甲", "type": "character",
             "first_ch": 90, "attrs": {"修为": "结丹初期"}},
        ]})]
        ents, _, log = merge_entities(batches)
        self.assertEqual(len(ents), 1)
        self.assertEqual(log["summary"]["realm_conflicts"], 0)


class SplitOverrideTest(unittest.TestCase):
    """split 没生效时要报出来，不能让人以为改完 overrides 就拆开了。"""

    def test_same_name_split_is_reported(self):
        batches = [("batch-01.json", {"entities": [
            {"id": "e_a", "name": "甲", "type": "character", "group": "甲宗"},
            {"id": "e_b", "name": "甲", "type": "character", "group": "乙宗"},
        ]})]
        ents, _, log = merge_entities(batches, overrides={"split": {"e_a": ["e_b"]}})
        self.assertEqual(len(ents), 1)
        self.assertEqual(log["summary"]["split_ineffective"], 1)
        self.assertEqual(log["split_failures"][0]["reason"], "same_name")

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


if __name__ == "__main__":
    unittest.main()
