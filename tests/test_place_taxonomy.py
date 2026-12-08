"""地点 L1–L4 地理层级回归测试。

数据契约见 `references/place-taxonomy.md`。输出目录不进 git，所以在只 clone
代码的环境里跳过真实书数据，只校验仓库里的 sample。
"""

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BRANCHES = {"continent", "ocean", "realm"}


def check_places(testcase: unittest.TestCase, data: dict, label: str) -> None:
    places = {p.get("id"): p for p in data.get("places") or []}
    testcase.assertTrue(places, f"{label} 没有地点")

    for pid, p in places.items():
        lv = p.get("level")
        testcase.assertIn(lv, (1, 2, 3, 4), f"{label}: {pid} level 缺失或越界")
        testcase.assertIn(p.get("branch"), BRANCHES, f"{label}: {pid} branch 越界")
        if lv == 1:
            testcase.assertFalse(p.get("parent"), f"{label}: L1 {pid} 不应有 parent")
        else:
            testcase.assertIn(p.get("parent"), places, f"{label}: {pid} 缺少 parent")
            parent = places[p["parent"]]
            # level 是地理类型不是 parent 深度，允许跨级（L3 直挂 L1 合法）
            testcase.assertEqual(
                p["branch"], parent["branch"],
                f"{label}: {pid} branch 与父级不一致",
            )

    # 每条路径都必须落到 L1，且不能成环
    for pid, p in places.items():
        seen = set()
        cur = p
        while cur.get("parent") in places and cur["id"] not in seen:
            seen.add(cur["id"])
            cur = places[cur["parent"]]
        testcase.assertNotIn(cur["id"], seen, f"{label}: {pid} parent 成环")
        testcase.assertEqual(cur.get("level"), 1, f"{label}: {pid} 未落到 L1")


class PlaceTaxonomyTest(unittest.TestCase):
    def test_sample(self):
        path = ROOT / "output" / "fictional" / "atlas" / "places.json"
        check_places(self, {"places": json.loads(path.read_text(encoding="utf-8"))}, "sample")

    def test_fictional_sample(self):
        """仓库自带 sample 必须满足地点契约；不依赖未入库的 output。"""
        path = ROOT / "output" / "fictional" / "atlas" / "places.json"
        check_places(self, {"places": json.loads(path.read_text(encoding="utf-8"))}, "fictional")

    def test_taxonomy_doc_exists(self):
        doc = (ROOT / "skills" / "novel-atlas" / "references" / "place-taxonomy.md").read_text(encoding="utf-8")
        for token in ("L1 不能空", "level 是类型，不是深度", "virtual", "map_layer"):
            self.assertIn(token, doc)
        self.assertNotIn("不跨级", doc)

    def test_l1_to_l3_allowed(self):
        """level 是类型：L3 城池直接挂 L1 大陆是合法关系，validate 不该报错。"""
        sys.path.insert(0, str(ROOT / "scripts"))
        import _bootstrap  # noqa: E402,F401
        from validate import Report, validate  # noqa: E402
        data = {
            "meta": {"schema_version": "2.0", "title": "跨级测试", "author": "测试",
                     "genre": "测试", "analyzed_at": "2026-01-01", "model": "test",
                     "chapters": 1, "chars": 100,
                     "coverage": {"chapters_done": 1, "chapters_skipped": 0}},
            "volumes": [], "realms": [], "entities": [], "relations": [],
            "chapters": [], "foreshadows": [], "knowledge": [], "concepts": [],
            "places": [
                {"id": "p_dalu", "name": "大陆", "level": 1, "branch": "continent",
                 "desc": "大陆", "first_ch": 1},
                {"id": "p_cheng", "name": "青牛镇", "level": 3, "branch": "continent",
                 "parent": "p_dalu", "desc": "城池", "first_ch": 1},
            ],
        }
        rep = Report()
        validate(data, rep)
        self.assertFalse(rep.errors, rep.errors)
        self.assertFalse(any("跳到" in str(e) for e in rep.warnings), rep.warnings)


if __name__ == "__main__":
    unittest.main()
