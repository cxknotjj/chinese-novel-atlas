import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import _bootstrap  # noqa: E402,F401
import _map_viewer_harness as harness  # noqa: E402
import atlas_map  # noqa: E402
from novel_atlas.map.audit import _place_levels  # noqa: E402
from novel_atlas.map.context import atlas_asset_types  # noqa: E402
from novel_atlas.map.derived import derive_l1_regions, find_nodes_outside_regions  # noqa: E402
from novel_atlas.map.organic import (apply_organic_layout, generate_region_organic)  # noqa: E402
from novel_atlas.map.overlap import find_region_overlaps, region_bbox, region_contains  # noqa: E402


def place(pid, name, level, parent=None, ptype=None):
    p = {"id": pid, "name": name, "level": level, "branch": "continent"}
    if parent:
        p["parent"] = parent
    if ptype:
        p["type"] = ptype
    return p


def node(pid, x, y, layer):
    return {"place": pid, "x": x, "y": y, "layer": layer, "rank": 1}


def region(rid, name, layer, polygon):
    return {"id": rid, "name": name, "shape": "land", "layer": layer, "polygon": polygon}


class OrganicBoundaryTest(unittest.TestCase):
    def _fixture(self):
        places = [place("p_land", "甲洲", 1),
                  place("p_a", "甲城", 3, "p_land", "city"),
                  place("p_b", "乙城", 3, "p_land", "city"),
                  place("p_c", "丙城", 3, "p_land", "city")]
        nodes = [node("p_a", 25, 25, "p_land"), node("p_b", 30, 28, "p_land"),
                 node("p_c", 28, 35, "p_land")]
        layout = {"mode": "schematic", "canvas": [100, 100], "note": "示意坐标，非经纬度",
                  "regions": [region("r_land", "甲洲", "p_land",
                                     [[18, 18], [38, 18], [38, 40], [18, 40]])],
                  "nodes": nodes}
        return places, layout

    def test_generation_is_deterministic_and_contains_nodes(self):
        places, layout = self._fixture()
        by_id = {p["id"]: p for p in places}
        r = layout["regions"][0]
        a = generate_region_organic(r, layout["nodes"], places, by_id)
        b = generate_region_organic(r, layout["nodes"], places, by_id)
        self.assertEqual(a, b)
        self.assertGreaterEqual(len(a["parts"]), 2, "应生成主岛之外的离岸小岛")
        self.assertNotIn("source_polygon", a)
        for x, y in [(25, 25), (30, 28), (28, 35)]:
            self.assertTrue(region_contains(a, x, y), (x, y))

    def test_apply_overwrites_polygon_and_writes_parts_without_source(self):
        places, layout = self._fixture()
        changed = apply_organic_layout(layout, places)
        self.assertEqual(changed, ["r_land"])
        r = layout["regions"][0]
        self.assertNotEqual(r["polygon"], [[18, 18], [38, 18], [38, 40], [18, 40]])
        self.assertGreaterEqual(len(r["parts"]), 2)
        self.assertNotIn("source_polygon", r)

    def test_overlap_and_containment_use_parts(self):
        places = [place("p_land", "甲洲", 1),
                  place("p_a", "甲城", 2, "p_land"),
                  place("p_b", "乙城", 2, "p_land")]
        main = [[0, 0], [20, 0], [20, 20], [0, 20]]
        island = [[30, 30], [40, 30], [40, 40], [30, 40]]
        other = [[35, 35], [50, 35], [50, 50], [35, 50]]
        regions = [
            {"id": "r_a", "name": "甲城", "shape": "land", "layer": "p_a",
             "polygon": main, "parts": [{"polygon": main}, {"polygon": island}]},
            {"id": "r_b", "name": "乙城", "shape": "land", "layer": "p_b", "polygon": other},
        ]
        hits = find_region_overlaps(regions, {"p_a": 2, "p_b": 2}, places=places)
        self.assertEqual(len(hits), 1)
        self.assertAlmostEqual(hits[0]["ratio"], 0.11, delta=0.03)
        data = {"meta": {"chapters": 5}, "places": places, "entities": [],
                "map_layout": {"mode": "schematic", "canvas": [100, 100],
                               "note": "示意坐标，非经纬度", "regions": regions,
                               "nodes": [node("p_a", 35, 35, "p_a")]}}
        self.assertEqual(find_nodes_outside_regions(data, None, _place_levels(data),
                                                    atlas_asset_types(ROOT)), [])

    def test_derived_l1_expands_to_min_size_and_keeps_node_inside(self):
        places = [place("p_land", "甲洲", 1), place("p_a", "甲点", 3, "p_land")]
        data = {"meta": {"chapters": 5}, "places": places, "entities": [],
                "map_layout": {"mode": "schematic", "canvas": [100, 100],
                               "note": "示意坐标，非经纬度", "regions": [],
                               "nodes": [node("p_a", 50, 50, "p_land")]}}
        derived = derive_l1_regions(data, _place_levels(data), atlas_asset_types(ROOT))
        self.assertEqual(len(derived), 1)
        poly = derived[0]["polygon"]
        bb = region_bbox(derived[0])
        self.assertGreaterEqual(bb[2] - bb[0], 8.0 - 0.01)
        self.assertGreaterEqual(bb[3] - bb[1], 8.0 - 0.01)
        self.assertGreater(len(poly), 8, "最小尺寸补齐应是圆润有机轮廓，不是 4 角矩形")
        self.assertTrue(region_contains({"polygon": poly}, 50, 50))

    def test_audit_rejects_invalid_parts(self):
        places, layout = self._fixture()
        layout["regions"][0]["parts"] = [{"polygon": [[1, 1], [2, 2]]}]
        data = {"meta": {"chapters": 5}, "places": places, "entities": [], "map_layout": layout}
        result = atlas_map.audit_data(data, ROOT)
        self.assertTrue(any(".parts[0].polygon" in e for e in result["errors"]), result["errors"])


@unittest.skipIf(harness.NODE is None, "没有 node：无法执行 viewer 的地图模型")
class OrganicPartsViewerTest(unittest.TestCase):
    def test_viewer_metrics_and_containment_include_parts(self):
        main = [[10, 10], [30, 10], [30, 30], [10, 30]]
        island = [[40, 40], [50, 40], [50, 50], [40, 50]]
        other = [[45, 45], [60, 45], [60, 60], [45, 60]]
        data = {
            "meta": {"title": "测试书", "chapters": 10},
            "entities": [],
            "places": [place("p_land", "甲洲", 1), place("p_a", "甲城", 2, "p_land"),
                       place("p_b", "乙城", 2, "p_land")],
            "relations": [], "spatial_relations": [],
            "map_layout": {"mode": "schematic", "canvas": [100, 100],
                           "note": "示意坐标，非经纬度",
                           "regions": [
                               {"id": "r_a", "name": "甲城", "shape": "land", "layer": "p_a",
                                "polygon": main, "parts": [{"polygon": main}, {"polygon": island}]},
                               {"id": "r_b", "name": "乙城", "shape": "land", "layer": "p_b",
                                "polygon": other},
                           ],
                           "nodes": [node("p_a", 45, 45, "p_a")]},
        }
        body = r'''
          api.build();
          process.stdout.write(JSON.stringify({
            metrics: api.blockMetrics('r_a'),
            status: api.nodeRegionStatus('p_a')
          }));
        '''
        out = harness.run_viewer(data, body)
        # 主岛 400 + 小岛 100 = 500
        self.assertAlmostEqual(out["metrics"]["area"], 500, delta=5)
        self.assertTrue(out["status"]["inside"])
        self.assertEqual(out["status"]["regionId"], "r_a")
        self.assertEqual(out["metrics"]["overlaps"][0]["id"], "r_b")
        self.assertAlmostEqual(out["metrics"]["overlaps"][0]["ratio"], 0.11, delta=0.03)


if __name__ == "__main__":
    unittest.main()
