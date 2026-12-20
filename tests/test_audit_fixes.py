"""本轮审查修复的回归：mentions 地名、lint level、terrain 审计、实体 parent 闭包、境界首现汇总。"""

import copy
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import _bootstrap  # noqa: E402,F401

import atlas_map  # noqa: E402
from mentions import entity_names  # noqa: E402
from novel_atlas.cutoff import filter_data  # noqa: E402
from novel_atlas.lint import check  # noqa: E402
from validate import Report, validate  # noqa: E402


ASSET_ROOT = ROOT  # atlas_map.audit_data 的 root 参数指向含 atlas-kit/ 的仓库根


def _place(pid, name, level, parent=None):
    p = {"id": pid, "name": name, "level": level, "branch": "continent"}
    if parent:
        p["parent"] = parent
    return p


class MentionsPlaceNamesTest(unittest.TestCase):
    def test_place_names_included_virtual_excluded(self):
        data = {
            "entities": [{"id": "e1", "name": "甲某", "aliases": []}],
            "places": [
                {"id": "p1", "name": "南溪镇", "aliases": ["南溪"], "virtual": False},
                {"id": "p2", "name": "虚拟大陆", "aliases": [], "virtual": True},
            ],
        }
        names = entity_names(data)
        self.assertIn("南溪镇", names)
        self.assertIn("南溪", names)
        self.assertIn("甲某", names)
        self.assertNotIn("虚拟大陆", names)


class LintPlaceLevelTest(unittest.TestCase):
    def _warnings(self, name, level):
        place = {"id": "p_x", "name": name, "level": level,
                 "branch": "continent", "parent": "p_root"}
        batch = {"entities": [], "relations": [], "chapters": [],
                 "places": [place]}
        _errors, warnings = check(batch, {}, None)
        return warnings

    def test_shanmen_not_misjudged_as_l3(self):
        # 「寒山门」是宗门 L4，旧的裸子串「山」会误报应为 L3
        warnings = self._warnings("寒山门", 4)
        self.assertFalse(any("寒山门" in w and "应为 L3" in w for w in warnings),
                         warnings)

    def test_place_name_type_still_narrows_l4(self):
        warnings = self._warnings("青云山", 4)
        self.assertTrue(any("青云山" in w and "应为 L3" in w for w in warnings),
                        warnings)


class TerrainAuditTest(unittest.TestCase):
    def _data(self):
        return {
            "places": [_place("p1", "大陆", 1)],
            "entities": [],
            "map_layout": {
                "mode": "schematic", "canvas": [100, 100],
                "note": "示意坐标，非经纬度",
                "regions": [{"id": "r_land", "name": "陆", "shape": "land",
                             "layer": "p1", "polygon": [[0, 0], [10, 0], [10, 10]]}],
                "nodes": [{"place": "p1", "x": 5, "y": 5, "layer": "p1", "rank": 1}],
                "terrain": {},
            },
        }

    def test_bad_ridge_region_is_reported(self):
        d = self._data()
        d["map_layout"]["terrain"] = {
            "ridges": [{"points": [[1, 2], [3, 4]], "width": 2, "region": "r_ghost"}]
        }
        errors = atlas_map.audit_data(d, ASSET_ROOT)["errors"]
        self.assertTrue(any("terrain.ridges[0] region 不存在" in e for e in errors),
                        errors)

    def test_bad_ridge_entry_is_reported(self):
        d = self._data()
        d["map_layout"]["terrain"] = {"ridges": [[1, 2], [3, 4]]}
        errors = atlas_map.audit_data(d, ASSET_ROOT)["errors"]
        self.assertTrue(any("terrain.ridges[0] 条目必须是对象" in e for e in errors),
                        errors)

    def test_lake_polygon_checked(self):
        d = self._data()
        d["map_layout"]["terrain"] = {
            "lakes": [{"polygon": [[1, 2]], "region": "r_land"}]
        }
        errors = atlas_map.audit_data(d, ASSET_ROOT)["errors"]
        self.assertTrue(any("terrain.lakes[0] polygon" in e for e in errors), errors)

    def test_valid_terrain_passes(self):
        d = self._data()
        d["map_layout"]["terrain"] = {
            "ridges": [{"points": [[1, 2], [3, 4]], "width": 2, "region": "r_land"}]
        }
        self.assertEqual(atlas_map.audit_data(d, ASSET_ROOT)["errors"], [])


class EntityParentClosureTest(unittest.TestCase):
    def test_parent_kept_when_ancestor_cut(self):
        data = {
            "meta": {"title": "测试", "chapters": 10, "chars": 1000,
                     "coverage": {"chapters_done": 10}},
            "realms": [], "relations": [], "chapters": [], "foreshadows": [],
            "places": [], "spatial_relations": [], "concepts": [], "anomalies": [],
            "entities": [
                {"id": "e_org", "name": "某宗", "type": "org", "first_ch": 20,
                 "desc": "未来才登场的宗门"},
                {"id": "e_child", "name": "弟子", "type": "character", "first_ch": 1,
                 "parent": "e_org", "desc": "弟子"},
            ],
        }
        out = filter_data(data, 10)
        ids = {e.get("id") for e in out["entities"]}
        self.assertIn("e_child", ids)
        self.assertIn("e_org", ids)  # 祖先闭包补进来
        stub = next(e for e in out["entities"] if e["id"] == "e_org")
        self.assertTrue(stub.get("_structure_only"))
        self.assertTrue(all(p["ch"] <= 10 for p in (stub.get("power_history") or [])))
        # validate 规则1 不再报 parent 不存在
        rep = Report()
        validate(out, rep)
        self.assertFalse([e for e in rep.errors
                          if "parent 不存在" in (e[1] if isinstance(e, tuple) else str(e))],
                         rep.errors)


class RealmFirstChapterTest(unittest.TestCase):
    def test_three_realms_same_ch_summarized(self):
        data = {
            "meta": {"title": "测试", "chapters": 10, "chars": 1000,
                     "coverage": {"chapters_done": 10}},
            "families": [
                {"id": "fam_01", "name": "默认", "power_kind": "realm", "first_ch": 1},
            ],
            "realms": [
                {"id": "r1", "name": "炼气", "family": "fam_01", "rank": 1, "first_ch": 1},
                {"id": "r2", "name": "筑基", "family": "fam_01", "rank": 2, "first_ch": 1},
                {"id": "r3", "name": "金丹", "family": "fam_01", "rank": 3, "first_ch": 1},
            ],
            "entities": [], "relations": [], "chapters": [], "foreshadows": [],
            "places": [], "spatial_relations": [], "concepts": [], "anomalies": [],
        }
        rep = Report()
        validate(data, rep)
        warns = [w[1] if isinstance(w, tuple) else w for w in rep.warnings]
        realm_warns = [w for w in warns if "first_ch" in str(w) and "境界" not in str(w) or
                       (isinstance(w, str) and "个境界同为" in w)]
        # 只应有一条汇总，不是三条逐条告警
        summary = [w for w in warns if "个境界同为 first_ch=1" in str(w)]
        self.assertEqual(len(summary), 1, rep.warnings)
        self.assertFalse(any("境界 筑基 与 炼气 同为" in w for w in warns), rep.warnings)


if __name__ == "__main__":
    unittest.main()
