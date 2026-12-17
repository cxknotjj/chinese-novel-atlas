"""地点 id 由规范地名确定性派生（feature(plan).md #4）。

- names.place_id(name)：p_ + sha1(norm(name))[:8]，与 entity_id 同款、不掺 type。
- merge_places 缺 id 时按派生值补齐，显式 id 保留；碰撞仍由 _2 兜底。
- lint 允许地点缺 id（有地名即可），单批 / 跨批都按有效 id 判冲突与重复；
  冲突报错附派生建议。
- catalog 的 dry-run merge 复用 merge_places，缺 id 的地点在目录里直接显示派生 id。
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

from novel_atlas.lint import check, check_cross_batch  # noqa: E402
from novel_atlas.merge.places import merge_places  # noqa: E402
from novel_atlas.names import entity_id, place_id  # noqa: E402


def place(name, pid=None, level=1, branch="continent", parent=None):
    p = {"name": name, "level": level, "branch": branch, "parent": parent}
    if pid:
        p["id"] = pid
    return p


class PlaceIdTest(unittest.TestCase):
    def test_derived_from_normalized_name(self):
        self.assertRegex(place_id("青云宗"), r"^p_[0-9a-f]{8}$")
        self.assertEqual(place_id("青云宗"), place_id("青云宗"))
        self.assertEqual(place_id("青云 宗"), place_id("青云宗"))
        self.assertEqual(place_id("青云·宗"), place_id("青云宗"))
        self.assertNotEqual(place_id("青云宗"), place_id("青云门"))
        self.assertNotEqual(place_id("青云宗"), entity_id("青云宗"))
        self.assertEqual(place_id(""), "")
        self.assertEqual(place_id("   "), "")


class MergePlacesIdTest(unittest.TestCase):
    def test_missing_id_gets_derived_id(self):
        places = merge_places([("b1", {"places": [place("甲山")]})])
        self.assertEqual(len(places), 1)
        self.assertEqual(places[0]["id"], place_id("甲山"))

    def test_explicit_id_is_preserved(self):
        places = merge_places([("b1", {"places": [place("甲山", pid="p_jia")]})])
        self.assertEqual(places[0]["id"], "p_jia")

    def test_same_name_across_batches_gets_one_derived_id(self):
        places = merge_places([
            ("b1", {"places": [place("甲山")]}),
            ("b2", {"places": [place("甲山")]}),
        ])
        self.assertEqual(len(places), 1)
        self.assertEqual(places[0]["id"], place_id("甲山"))

    def test_derived_id_wins_over_later_slug_and_parent_is_remapped(self):
        """首批留空（派生）→ 后批自造 slug：保留派生 id，子地点 parent 重映射过去。"""
        places = merge_places([
            ("b1", {"places": [place("甲山")]}),
            ("b2", {"places": [place("甲山", pid="p_jiashan"),
                               place("甲洞", pid="p_jiadong", level=4, parent="p_jiashan")]}),
        ])
        by_name = {p["name"]: p for p in places}
        derived = place_id("甲山")
        self.assertEqual(by_name["甲山"]["id"], derived)
        self.assertEqual(by_name["甲洞"]["parent"], derived)

    def test_derived_id_collision_gets_suffix(self):
        taken = {place_id("乙山")}
        places = merge_places([("b1", {"places": [place("乙山")]})], taken_ids=taken)
        self.assertEqual(places[0]["id"], place_id("乙山") + "_2")


class LintPlaceIdTest(unittest.TestCase):
    def test_place_without_id_but_with_name_is_allowed(self):
        batch = {"places": [place("甲界")]}
        errors, _ = check(batch, {}, None)
        self.assertEqual(errors, [])

    def test_place_without_id_and_name_is_error(self):
        batch = {"places": [{"level": 1, "branch": "continent"}]}
        errors, _ = check(batch, {}, None)
        self.assertTrue(any("必须有 id" in e for e in errors), errors)

    def test_same_name_without_id_across_batches_is_not_conflict(self):
        pairs = [("b1", {"places": [place("甲界")]}),
                 ("b2", {"places": [place("甲界")]})]
        errors, warnings = check_cross_batch(pairs)
        self.assertEqual(errors, [])
        self.assertEqual(warnings, [])

    def test_same_name_one_slug_one_derived_warns_two_ids(self):
        pairs = [("b1", {"places": [place("甲界", pid="p_jiajie")]}),
                 ("b2", {"places": [place("甲界")]})]
        errors, warnings = check_cross_batch(pairs)
        self.assertEqual(errors, [])
        self.assertTrue(any("甲界" in w and "2 个 id" in w for w in warnings), warnings)

    def test_conflict_message_suggests_derived_id(self):
        pairs = [("b1", {"places": [place("甲山", pid="p_same")]}),
                 ("b2", {"places": [place("乙山", pid="p_same")]})]
        errors, _ = check_cross_batch(pairs)
        msg = next(e for e in errors if "地点 id 冲突" in e)
        self.assertIn(place_id("甲山"), msg)
        self.assertIn(place_id("乙山"), msg)

    def test_branch_check_uses_effective_id_for_parent(self):
        """父级缺 id 时按派生 id 仍能对上，不误报 branch 不一致。"""
        batch = {"places": [
            place("甲界", branch="continent"),
            place("甲洞", pid="p_dong", level=4, branch="continent", parent=place_id("甲界")),
        ]}
        errors, _ = check(batch, {}, None)
        self.assertEqual(errors, [])


class CatalogPlaceIdTest(unittest.TestCase):
    def test_catalog_shows_derived_place_id(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "book"
            out = root / "out"
            out.mkdir(parents=True)
            (out / "batch-01.json").write_text(json.dumps({
                "entities": [], "relations": [], "chapters": [],
                "foreshadows": [],
                "places": [place("甲山", level=2, parent="甲界")],
            }, ensure_ascii=False), encoding="utf-8")
            proc = subprocess.run(
                [sys.executable, str(SCRIPTS / "catalog.py"), "--book", str(root)],
                capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            self.assertIn(place_id("甲山"), proc.stdout)


class PlaceIdDocTest(unittest.TestCase):
    def test_docs_allow_blank_place_id(self):
        template = (ROOT / "scripts/batch_template.md").read_text(encoding="utf-8")
        self.assertIn("`places[].id` 可留空", template)
        self.assertNotIn("`places[].id` 必须跨批次唯一", template)
        analyze = (ROOT / "skills/novel-atlas/references/analyze.md").read_text(encoding="utf-8")
        self.assertIn("地点 id", analyze)
        self.assertIn("可留空", analyze)
        schema = (ROOT / "skills/novel-atlas/references/schema.md").read_text(encoding="utf-8")
        self.assertIn("可留空：merge 按规范地名确定性派生", schema)
        # 示例里的地点不再示范手写 id
        example = json.loads(template.split("```json")[1].split("```")[0])
        self.assertNotIn("id", example["places"][0])


if __name__ == "__main__":
    unittest.main()
