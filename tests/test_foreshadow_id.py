"""伏笔 id 按 content 确定性派生（与实体 / 地点 id 同款）。

- names.foreshadow_id(content)：f_ + sha1(norm(content))[:8]；显式 slug / 目录 id 保留。
- merge_foreshadows 缺 id 时按 content 派生；内容相似度归并与 id_map 不变。
- lint 允许「有 content、缺 id」的伏笔；缺 content 仍报 id_missing。
- catalog 的未回收伏笔直接展示派生 id。
"""

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))
import _bootstrap  # noqa: E402,F401

import catalog  # noqa: E402
from novel_atlas.lint import check, check_cross_batch  # noqa: E402
from novel_atlas.merge.foreshadows import merge_foreshadows  # noqa: E402
from novel_atlas.names import foreshadow_id, place_id  # noqa: E402


def fore(content, fid=None, plant_ch=1, **extra):
    f = {"content": content, "plant_ch": plant_ch}
    if fid is not None:
        f["id"] = fid
    f.update(extra)
    return f


class ForeshadowIdTest(unittest.TestCase):
    def test_derived_from_normalized_content(self):
        self.assertRegex(foreshadow_id("玉佩上刻着云纹"), r"^f_[0-9a-f]{8}$")
        self.assertEqual(foreshadow_id("玉佩上刻着云纹"), foreshadow_id("玉佩上刻着云纹"))
        self.assertEqual(foreshadow_id("玉佩上刻着云纹"), foreshadow_id("玉佩上刻着，云纹"))
        self.assertNotEqual(foreshadow_id("玉佩上刻着云纹"), foreshadow_id("令牌上刻着丙字"))
        self.assertNotEqual(foreshadow_id("玉佩上刻着云纹"), place_id("玉佩上刻着云纹"))
        self.assertEqual(foreshadow_id(""), "")
        self.assertEqual(foreshadow_id("   "), "")


class MergeForeshadowIdTest(unittest.TestCase):
    def test_missing_id_gets_derived_id(self):
        out, id_map = merge_foreshadows(
            [("b1", {"foreshadows": [fore("玉佩上刻着云纹")]})], with_map=True)
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0]["id"], foreshadow_id("玉佩上刻着云纹"))
        self.assertEqual(id_map[out[0]["id"]], out[0]["id"])

    def test_explicit_id_is_preserved(self):
        out = merge_foreshadows(
            [("b1", {"foreshadows": [fore("玉佩上刻着云纹", fid="f_yupei")]})])
        self.assertEqual(out[0]["id"], "f_yupei")

    def test_same_content_across_batches_merges_to_one_derived_id(self):
        out = merge_foreshadows([
            ("b1", {"foreshadows": [fore("玉佩上刻着云纹")]}),
            ("b2", {"foreshadows": [fore("玉佩上刻着云纹", plant_ch=12)]}),
        ])
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0]["id"], foreshadow_id("玉佩上刻着云纹"))

    def test_different_contents_get_different_derived_ids(self):
        out = merge_foreshadows([
            ("b1", {"foreshadows": [fore("玉佩上刻着云纹")]}),
            ("b2", {"foreshadows": [fore("令牌上刻着一个丙字")]}),
        ])
        self.assertEqual(len(out), 2)
        self.assertEqual({f["id"] for f in out},
                         {foreshadow_id("玉佩上刻着云纹"), foreshadow_id("令牌上刻着一个丙字")})

    def test_same_content_different_explicit_ids_keeps_first_and_maps_second(self):
        out, id_map = merge_foreshadows([
            ("b1", {"foreshadows": [fore("玉佩上刻着云纹", fid="f_a")]}),
            ("b2", {"foreshadows": [fore("玉佩上刻着云纹", fid="f_b", plant_ch=12)]}),
        ], with_map=True)
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0]["id"], "f_a")
        self.assertEqual(id_map["f_b"], "f_a")

    def test_explicit_id_collision_still_gets_suffix(self):
        out = merge_foreshadows([
            ("b1", {"foreshadows": [fore("玉佩上刻着云纹", fid="f_same")]}),
            ("b2", {"foreshadows": [fore("令牌上刻着一个丙字", fid="f_same")]}),
        ])
        self.assertEqual([f["id"] for f in out], ["f_same", "f_same_2"])


class LintForeshadowIdTest(unittest.TestCase):
    def test_foreshadow_without_id_but_with_content_is_allowed(self):
        errors, _ = check({"foreshadows": [fore("玉佩上刻着云纹")]}, {}, None)
        self.assertEqual(errors, [])

    def test_foreshadow_without_id_and_content_is_error(self):
        errors, _ = check({"foreshadows": [{"plant_ch": 1}]}, {}, None)
        self.assertTrue(any("必须有 id" in e for e in errors), errors)

    def test_same_content_without_id_across_batches_is_not_conflict(self):
        pairs = [("b1", {"foreshadows": [fore("玉佩上刻着云纹")]}),
                 ("b2", {"foreshadows": [fore("玉佩上刻着云纹")]})]
        errors, _ = check_cross_batch(pairs)
        self.assertEqual(errors, [])

    def test_explicit_same_id_different_content_still_error(self):
        pairs = [("b1", {"foreshadows": [fore("玉佩上刻着云纹", fid="f_same")]}),
                 ("b2", {"foreshadows": [fore("令牌上刻着一个丙字", fid="f_same")]})]
        errors, _ = check_cross_batch(pairs)
        self.assertTrue(any("伏笔 id 冲突" in e for e in errors), errors)


class CatalogForeshadowIdTest(unittest.TestCase):
    def test_catalog_shows_derived_foreshadow_id(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            out = root / "out"
            out.mkdir(parents=True)
            (out / "batch-01.json").write_text(json.dumps({
                "entities": [], "relations": [], "chapters": [], "places": [], "concepts": [],
                "foreshadows": [fore("玉佩上刻着云纹", plant_ch=3)],
            }, ensure_ascii=False), encoding="utf-8")
            text, counts, _ = catalog.build(root, "batch-02")
            self.assertEqual(counts["open_foreshadows"], 1)
            self.assertIn(foreshadow_id("玉佩上刻着云纹"), text)


class ForeshadowIdDocTest(unittest.TestCase):
    def test_docs_allow_blank_foreshadow_id(self):
        template = (ROOT / "scripts" / "batch_template.md").read_text(encoding="utf-8")
        self.assertIn("`entities`、`places`、`foreshadows` 可留空由 merge 派生", template)
        self.assertIn('"id":null,"content":"≤50字"', template)
        self.assertNotIn("`concepts`、`foreshadows` 的 id 必须显式写", template)
        schema = (ROOT / "skills/novel-atlas/references/schema.md").read_text(encoding="utf-8")
        self.assertIn("可留空：merge 按 content 确定性派生", schema)
        analyze = (ROOT / "skills/novel-atlas/references/analyze.md").read_text(encoding="utf-8")
        self.assertIn("伏笔 id", analyze)
        self.assertIn("同样可留空", analyze)


if __name__ == "__main__":
    unittest.main()
