"""实体 id 的生成规则：确定性派生、缺 id 可补、占位 id 被拒。

这组规则的意义是「id 不再靠人想」：新实体留空 id，merge 按 正名 + type 派生，
同一实体每次合并都得到同一个 id；只有同名不同人时才需要人工区分。
"""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))
import _bootstrap  # noqa: E402,F401
from novel_atlas.lint import PLACEHOLDER_ID_RE, check  # noqa: E402
from novel_atlas.merge.entities import merge_entities  # noqa: E402
from novel_atlas.names import entity_id  # noqa: E402
import realms as R  # noqa: E402


def batch(entities):
    return {"entities": entities, "relations": [], "chapters": [],
            "foreshadows": [], "realms": [], "places": [], "concepts": []}


class EntityIdTest(unittest.TestCase):
    def test_same_name_and_type_is_stable(self):
        a = entity_id("张三", "character")
        b = entity_id("张三", "character")
        self.assertEqual(a, b)
        self.assertTrue(a.startswith("e_"))
        self.assertEqual(len(a), 2 + 8)

    def test_type_separates_homonyms(self):
        self.assertNotEqual(entity_id("铁门", "org"), entity_id("铁门", "item"))

    def test_name_variants_normalize(self):
        self.assertEqual(entity_id("张 三"), entity_id("张三"))

    def test_merge_fills_missing_id_consistently(self):
        """两个批次都没写 id：merge 后是同一条、同一个派生 id。"""
        pairs = [
            ("batch-01.json", batch([{"name": "李四", "type": "character",
                                      "first_ch": 1, "desc": "散修"}])),
            ("batch-02.json", batch([{"name": "李四", "type": "character",
                                      "first_ch": 9, "desc": "散修，已结丹"}])),
        ]
        ents, id_map, _ = merge_entities(pairs)
        self.assertEqual(len(ents), 1)
        self.assertEqual(ents[0]["id"], entity_id("李四", "character"))
        self.assertEqual(id_map[ents[0]["id"]], ents[0]["id"])

    def test_merge_keeps_handwritten_id(self):
        """存量批次手写的可读 id 不能被派生规则改掉。"""
        pairs = [("batch-01.json", batch([{"id": "e_lisi", "name": "李四",
                                          "type": "character", "first_ch": 1}]))]
        ents, _, _ = merge_entities(pairs)
        self.assertEqual(ents[0]["id"], "e_lisi")

    def test_two_different_entities_do_not_get_one_id(self):
        pairs = [("batch-01.json", batch([
            {"name": "白姓妇人", "type": "character", "first_ch": 627,
             "desc": "儒生道侣"},
            {"name": "白姓妇人", "type": "item", "first_ch": 759,
             "desc": "一枚玉牌"},
        ]))]
        ents, _, _ = merge_entities(pairs)
        self.assertEqual(len(ents), 2)
        self.assertEqual(len({e["id"] for e in ents}), 2)


class LintIdTest(unittest.TestCase):
    def test_missing_entity_id_is_allowed(self):
        errors, _ = check(batch([{"name": "王五", "type": "character",
                                  "desc": "路人", "first_ch": 1}]), {}, None)
        self.assertFalse([e for e in errors if "id" in e], errors)

    def test_placeholder_id_is_rejected(self):
        errors, _ = check(batch([{"id": "e_new_001", "name": "王五",
                                  "type": "character", "desc": "路人",
                                  "first_ch": 1}]), {}, None)
        self.assertTrue(any("占位" in e for e in errors), errors)

    def test_derived_id_that_is_all_digits_is_not_a_placeholder(self):
        """派生 id 有 2% 概率全是数字，不能一刀切成占位。"""
        for ident in ("e_91333370", "e_1337ac7d", "e_hanli", "e_bai_furen_s"):
            self.assertFalse(PLACEHOLDER_ID_RE.match(ident), ident)
        for ident in ("e_new_001", "e_new_2", "e_001", "e_1"):
            self.assertTrue(PLACEHOLDER_ID_RE.match(ident), ident)

    def test_non_entity_still_requires_id(self):
        # 实体 / 地点 / 伏笔可留空由 merge 派生；concepts 的 id 仍是必填引用键。
        b = batch([])
        b["concepts"] = [{"kind": "technique", "name": "某功法"}]
        errors, _ = check(b, {}, None)
        self.assertTrue(any("必须有 id" in e for e in errors), errors)


class RealmIdTest(unittest.TestCase):
    def test_realm_id_is_eight_hex_and_stable(self):
        a = R.realm_id("一阶")
        self.assertEqual(a, R.realm_id("一阶"))
        self.assertRegex(a, r"^r_[0-9a-f]{8}$")

    def test_collision_gets_suffix(self):
        """两个不同名字算出同一个 id 时，后一个加后缀，而不是覆盖。"""
        with tempfile.TemporaryDirectory() as tmp:
            book = Path(tmp) / "book"
            (book / "chapters").mkdir(parents=True)
            (book / "chapters" / "ch-0001.txt").write_text("修为共二阶。", encoding="utf-8")
            scan = {"schema": "realms-scan/1", "families": [], "realms": [], "excluded": []}
            (book / "realms.scan.json").write_text(json.dumps(scan), encoding="utf-8")
            # 两个境界被人工指定成同一个 id
            (book / "realms.overrides.json").write_text(json.dumps({
                "schema": "realms-overrides/1",
                "families": [{"name": "甲", "power_kind": "realm", "action": "add"}],
                "realms": [
                    {"name": "一阶", "action": "add", "family": "甲", "rank": 1,
                     "id": "r_dup0000"},
                    {"name": "二阶", "action": "add", "family": "甲", "rank": 2,
                     "id": "r_dup0000"},
                ],
            }, ensure_ascii=False), encoding="utf-8")
            proc = subprocess.run([sys.executable, str(SCRIPTS / "realms.py"),
                                   "--book", str(book), "synthesize"],
                                  capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(proc.returncode, 0, proc.stderr)
            spec = json.loads((book / "realms.json").read_text(encoding="utf-8"))
        ids = [r["id"] for r in spec["realms"]]
        self.assertEqual(ids[0], "r_dup0000")
        self.assertEqual(ids[1], "r_dup0000_2")


if __name__ == "__main__":
    unittest.main()
