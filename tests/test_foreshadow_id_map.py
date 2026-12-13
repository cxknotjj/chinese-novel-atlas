"""伏笔归并后的 id 映射（bug #77）：映射、章节重映射、同 id 不同内容的提示。"""

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import _bootstrap  # noqa: E402,F401

from novel_atlas.lint import check_cross_batch  # noqa: E402
from novel_atlas.merge.chapters import merge_chapters  # noqa: E402
from novel_atlas.merge.foreshadows import merge_foreshadows  # noqa: E402


def _f(ident, content, thread=""):
    return {"id": ident, "content": content, "plant_ch": 1, "thread": thread}


class ForeshadowIdMapTest(unittest.TestCase):
    def test_same_content_with_two_ids_maps_to_first(self):
        batches = [
            ("batch-01", {"foreshadows": [_f("f_a", "山门石碑刻着半个名字", "身世")]}),
            ("batch-02", {"foreshadows": [_f("f_b", "山门石碑刻着半个名字", "传承")]}),
        ]
        out, id_map = merge_foreshadows(batches, with_map=True)
        self.assertEqual([f["id"] for f in out], ["f_a"])
        self.assertEqual(id_map["f_a"], "f_a")
        self.assertEqual(id_map["f_b"], "f_a")

    def test_same_id_with_two_contents_keeps_base_for_the_first(self):
        batches = [
            ("batch-01", {"foreshadows": [_f("f_x", "狼巢将满，来年必有狼潮")]}),
            ("batch-02", {"foreshadows": [_f("f_x", "落魄谷被封，入谷须五转开门")]}),
        ]
        out, id_map = merge_foreshadows(batches, with_map=True)
        self.assertEqual([f["id"] for f in out], ["f_x", "f_x_2"])
        # 同一 id 落到两条内容上，引用只能指先出现的那条；不猜。
        self.assertEqual(id_map["f_x"], "f_x")
        self.assertEqual(id_map["f_x_2"], "f_x_2")

    def test_default_return_stays_a_list(self):
        batches = [("batch-01", {"foreshadows": [_f("f_a", "某条线索")]})]
        self.assertIsInstance(merge_foreshadows(batches), list)


class ChapterRefRemapTest(unittest.TestCase):
    def _chapters(self, batches, id_map):
        return merge_chapters(batches, {"chapters": []}, None, id_map)

    def test_local_foreshadow_ref_is_remapped(self):
        batches = [
            ("batch-01", {"foreshadows": [_f("f_a", "山门石碑刻着半个名字", "身世")]}),
            ("batch-02", {"foreshadows": [_f("f_b", "山门石碑刻着半个名字", "传承")],
                          "chapters": [{"ch": 2, "new_foreshadows": ["f_b"]}]}),
        ]
        out, id_map = merge_foreshadows(batches, with_map=True)
        chaps = self._chapters(batches, id_map)
        self.assertEqual([f["id"] for f in out], ["f_a"])
        self.assertEqual(chaps[0]["new_foreshadows"], ["f_a"])

    def test_cross_batch_ref_is_left_alone(self):
        """引用契约仍限本批：批次里没写的 id 不做重映射，交给 cleanup。"""
        batches = [
            ("batch-01", {"foreshadows": [_f("f_a", "某条线索")]}),
            ("batch-02", {"chapters": [{"ch": 2, "new_foreshadows": ["f_a"]}]}),
        ]
        _out, id_map = merge_foreshadows(batches, with_map=True)
        chaps = self._chapters(batches, id_map)
        self.assertEqual(chaps[0]["new_foreshadows"], ["f_a"])

    def test_unknown_ref_survives_to_cleanup(self):
        batches = [("batch-01", {"chapters": [{"ch": 1, "new_foreshadows": ["f_ghost"]}]})]
        chaps = self._chapters(batches, {})
        self.assertEqual(chaps[0]["new_foreshadows"], ["f_ghost"])


class CrossBatchConflictTest(unittest.TestCase):
    def test_same_id_different_content_is_an_error(self):
        pairs = [
            ("batch-01", {"foreshadows": [_f("f_x", "狼巢将满，来年必有狼潮")]}),
            ("batch-02", {"foreshadows": [_f("f_x", "落魄谷被封，入谷须五转开门")]}),
        ]
        errs, _warns = check_cross_batch(pairs)
        hit = [e for e in errs if "伏笔 id 冲突" in e and "f_x" in e]
        self.assertEqual(len(hit), 1, errs)
        self.assertIn("换一个 id", hit[0])

    def test_same_id_same_content_is_quiet(self):
        pairs = [
            ("batch-01", {"foreshadows": [_f("f_x", "同一条线索")]}),
            ("batch-02", {"foreshadows": [_f("f_x", "同一条线索")]}),
        ]
        errs, warns = check_cross_batch(pairs)
        self.assertFalse([w for w in warns if "伏笔 id 冲突" in w])
        self.assertFalse([e for e in errs if "伏笔 id 冲突" in e])


if __name__ == "__main__":
    unittest.main()
