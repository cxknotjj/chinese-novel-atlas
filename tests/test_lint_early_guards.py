"""批次阶段前移的不依赖 atlas 的校验（bug 前移项）。

- 剧透词扫描：伏笔 content、实体 desc（无 desc_safe / desc_by_ch 时）在批次阶段
  就给 warning，不等 merge 后 validate。
- power_history 的 realm id 与同条 note 里写的境界名不一致：由 realms.json 提供
  名称索引，只做保守判断（含本境名、同名跨族、别族体系、单字别名都不判）。
"""

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import _bootstrap  # noqa: E402,F401

from novel_atlas.lint import check  # noqa: E402

REALMS = {
    "families": [{"id": "fam_01", "name": "默认", "power_kind": "realm"}],
    "realms": [
        {"id": "r_1", "name": "三转", "aliases": ["三转境"], "family": "fam_01"},
        {"id": "r_2", "name": "五转", "aliases": [], "family": "fam_01"},
        {"id": "r_3", "name": "六转", "aliases": [], "family": "fam_01"},
    ],
}


def run_check(batch, realms=None):
    records = []
    errors, warnings = check(batch, {}, None, records, realms=realms)
    codes = {r["code"]: r for r in records}
    return errors, warnings, codes


class SpoilerScanTest(unittest.TestCase):
    def test_foreshadow_content_spoiler_warns(self):
        batch = {"foreshadows": [
            {"id": "f_a", "content": "后来才知道玉佩是掌门信物"}]}
        errors, warnings, codes = run_check(batch)
        self.assertEqual(errors, [])
        self.assertIn("foreshadow_spoiler", codes)
        self.assertEqual(codes["foreshadow_spoiler"]["level"], "warning")
        self.assertTrue(any("后来" in w for w in warnings))

    def test_clean_foreshadow_content_does_not_warn(self):
        batch = {"foreshadows": [{"id": "f_a", "content": "令牌上刻着一个丙字"}]}
        errors, warnings, codes = run_check(batch)
        self.assertEqual(errors, [])
        self.assertNotIn("foreshadow_spoiler", codes)

    def test_entity_desc_spoiler_requires_no_safe_text(self):
        batch = {"entities": [{
            "id": "e_a", "name": "甲", "type": "character",
            "desc": "最终成为一代强者"}]}
        _, _, codes = run_check(batch)
        self.assertIn("entity_desc_spoiler", codes)
        self.assertEqual(codes["entity_desc_spoiler"]["level"], "warning")

    def test_entity_desc_spoiler_skipped_with_desc_safe_or_by_ch(self):
        for extra in ({"desc_safe": "一名少年"},
                      {"desc_by_ch": [{"ch": 1, "text": "一名少年"}]}):
            with self.subTest(extra=list(extra)):
                entity = {"id": "e_a", "name": "甲", "type": "character",
                          "desc": "最终成为一代强者", **extra}
                _, _, codes = run_check({"entities": [entity]})
                self.assertNotIn("entity_desc_spoiler", codes)

    def test_clean_entity_desc_does_not_warn(self):
        batch = {"entities": [{
            "id": "e_a", "name": "甲", "type": "character", "desc": "一名少年"}]}
        _, _, codes = run_check(batch)
        self.assertNotIn("entity_desc_spoiler", codes)


def entity_with_note(realm, note):
    return {"entities": [{
        "id": "e_a", "name": "甲", "type": "character",
        "power_history": [{"ch": 12, "realm": realm, "stage": "", "note": note}]}]}


class RealmNoteTest(unittest.TestCase):
    def test_note_naming_other_realm_warns(self):
        _, warnings, codes = run_check(entity_with_note("r_2", "三转时突破"), REALMS)
        self.assertIn("power_history_realm_note", codes)
        self.assertEqual(codes["power_history_realm_note"]["level"], "warning")
        self.assertTrue(any("三转" in w and "r_2" in w for w in warnings))

    def test_alias_of_own_realm_is_fine(self):
        _, _, codes = run_check(entity_with_note("r_1", "三转境初期突破"), REALMS)
        self.assertNotIn("power_history_realm_note", codes)

    def test_note_with_own_and_other_name_is_fine(self):
        """note 同时写本境名（如「由三转突破到五转」）时不判，避免误报。"""
        _, _, codes = run_check(entity_with_note("r_2", "由三转突破到五转"), REALMS)
        self.assertNotIn("power_history_realm_note", codes)

    def test_cross_family_same_name_is_skipped(self):
        realms = {
            "realms": [
                {"id": "r_a", "name": "一转", "family": "f1"},
                {"id": "r_b", "name": "二转", "family": "f1"},
                {"id": "r_c", "name": "三转", "family": "f1"},
                {"id": "r_d", "name": "三转", "family": "f2"},
            ]}
        _, _, codes = run_check(entity_with_note("r_b", "三转时突破"), realms)
        self.assertNotIn("power_history_realm_note", codes)

    def test_other_family_name_is_skipped(self):
        """note 提到另一套体系（功法品阶等）的境界名，不算 id 与备注不一致。"""
        realms = {
            "realms": [
                {"id": "r_a", "name": "一转", "family": "f1"},
                {"id": "r_b", "name": "二转", "family": "f1"},
                {"id": "r_t", "name": "黄阶", "family": "f2"},
            ]}
        _, _, codes = run_check(entity_with_note("r_a", "功法黄阶突破"), realms)
        self.assertNotIn("power_history_realm_note", codes)

    def test_unknown_realm_id_and_empty_note_are_skipped(self):
        for batch in (entity_with_note("外域境界", "三转"),
                      entity_with_note("r_2", ""),
                      entity_with_note("r_2", None)):
            with self.subTest(batch=batch):
                _, _, codes = run_check(batch, REALMS)
                self.assertNotIn("power_history_realm_note", codes)

    def test_without_realms_rule_is_skipped(self):
        _, _, codes = run_check(entity_with_note("r_2", "三转时突破"))
        self.assertNotIn("power_history_realm_note", codes)

    def test_accepts_plain_realm_list(self):
        _, _, codes = run_check(entity_with_note("r_2", "三转时突破"), REALMS["realms"])
        self.assertIn("power_history_realm_note", codes)


if __name__ == "__main__":
    unittest.main()
