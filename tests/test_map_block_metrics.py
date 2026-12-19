"""区块大小 / 位置 / 同级重叠：前端模型指标与 audit 静态检查。"""

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import _bootstrap  # noqa: E402,F401
import _map_viewer_harness as harness  # noqa: E402
import atlas_map  # noqa: E402
from novel_atlas.map.overlap import (find_region_overlaps, overlap_ratio,  # noqa: E402
                                     polygon_area)

ROOT_DIR = ROOT


def P(pid, name, level, parent=None):
    p = {"id": pid, "name": name, "level": level, "branch": "continent"}
    if parent:
        p["parent"] = parent
    return p


def region(rid, name, layer, x0, y0, x1, y1):
    return {"id": rid, "name": name, "shape": "land", "layer": layer,
            "polygon": [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]}


def node(place, layer, x, y, rank=1):
    return {"place": place, "x": x, "y": y, "layer": layer, "rank": rank}


def layout(regions, nodes):
    return {"mode": "schematic", "canvas": [100, 100],
            "note": "示意坐标，非经纬度", "regions": regions, "nodes": nodes}


class OverlapGeometryTest(unittest.TestCase):
    def test_area_and_overlap_ratio(self):
        a = [[20, 20], [60, 20], [60, 60], [20, 60]]
        b = [[50, 20], [90, 20], [90, 60], [50, 60]]
        self.assertEqual(polygon_area(a), 1600)
        area, ratio = overlap_ratio(a, b)
        self.assertAlmostEqual(area, 400, delta=1)
        self.assertAlmostEqual(ratio, 0.25, delta=0.01)

    def test_bbox_disjoint_returns_zero(self):
        a = [[0, 0], [10, 0], [10, 10], [0, 10]]
        b = [[20, 20], [30, 20], [30, 30], [20, 30]]
        self.assertEqual(overlap_ratio(a, b), (0.0, 0.0))

    def test_only_same_level_pairs_are_reported(self):
        regions = [
            region("r_l1", "大陆", "p_land", 0, 0, 100, 100),
            region("r_a", "甲国", "p_a", 20, 20, 60, 60),
            region("r_b", "乙国", "p_b", 50, 20, 90, 60),
            region("r_c", "丙国", "p_c", 70, 70, 95, 95),
        ]
        levels = {"p_land": 1, "p_a": 2, "p_b": 2, "p_c": 2}
        hits = find_region_overlaps(regions, levels)
        self.assertEqual([(h["a"]["id"], h["b"]["id"]) for h in hits], [("r_a", "r_b")])
        self.assertEqual(hits[0]["level"], 2)
        self.assertAlmostEqual(hits[0]["ratio"], 0.25, delta=0.01)

    def test_audit_warns_on_same_level_overlap(self):
        data = {
            "meta": {"chapters": 5},
            "places": [
                P("p_land", "大陆", 1),
                P("p_a", "甲国", 2, "p_land"),
                P("p_b", "乙国", 2, "p_land"),
            ],
            "entities": [],
            "map_layout": layout(
                [region("r_land", "大陆", "p_land", 0, 0, 100, 100),
                 region("r_a", "甲国", "p_a", 20, 20, 60, 60),
                 region("r_b", "乙国", "p_b", 50, 20, 90, 60)],
                [node("p_land", "p_land", 50, 50),
                 node("p_a", "p_land", 40, 40), node("p_b", "p_land", 70, 40)],
            ),
        }
        result = atlas_map.audit_data(data, ROOT_DIR)
        overlap_warnings = [w for w in result["warnings"] if "同级区块重叠" in w]
        self.assertEqual(len(overlap_warnings), 1, result["warnings"])
        msg = overlap_warnings[0]
        self.assertIn("甲国", msg)
        self.assertIn("乙国", msg)
        self.assertIn("25.0%", msg)

    def test_audit_clean_when_siblings_disjoint(self):
        data = {
            "meta": {"chapters": 5},
            "places": [
                P("p_land", "大陆", 1),
                P("p_a", "甲国", 2, "p_land"),
                P("p_b", "乙国", 2, "p_land"),
            ],
            "entities": [],
            "map_layout": layout(
                [region("r_land", "大陆", "p_land", 0, 0, 100, 100),
                 region("r_a", "甲国", "p_a", 20, 20, 48, 60),
                 region("r_b", "乙国", "p_b", 52, 20, 90, 60)],
                [node("p_land", "p_land", 50, 50),
                 node("p_a", "p_land", 35, 40), node("p_b", "p_land", 70, 40)],
            ),
        }
        result = atlas_map.audit_data(data, ROOT_DIR)
        self.assertFalse([w for w in result["warnings"] if "同级区块重叠" in w], result["warnings"])


@unittest.skipIf(harness.NODE is None, "没有 node：无法执行 viewer 的地图模型")
class BlockMetricsModelTest(unittest.TestCase):
    def _data(self):
        return {
            "meta": {"title": "测试书", "chapters": 10},
            "entities": [],
            "places": [
                P("p_land", "大陆", 1),
                P("p_a", "甲国", 2, "p_land"),
                P("p_b", "乙国", 2, "p_land"),
                P("p_c", "丙国", 2, "p_land"),
                P("p_city", "甲城", 4, "p_a"),
            ],
            "relations": [],
            "spatial_relations": [],
            "map_layout": layout(
                [region("r_land", "大陆", "p_land", 0, 0, 100, 100),
                 region("r_a", "甲国", "p_a", 20, 20, 60, 60),
                 region("r_b", "乙国", "p_b", 50, 20, 90, 60),
                 region("r_c", "丙国", "p_c", 70, 70, 95, 95)],
                [node("p_land", "p_land", 50, 50),
                 node("p_a", "p_land", 40, 40), node("p_b", "p_land", 70, 40),
                 node("p_c", "p_land", 80, 80), node("p_city", "p_a", 45, 45)],
            ),
        }

    def test_metrics_bounds_area_and_overlap(self):
        body = r'''
          api.build();
          const m = api.blockMetrics('r_a');
          const l1 = api.blockMetrics('r_land');
          const hole = { parts: [{ polygon: [[0,0],[100,0],[100,100],[0,100]],
                                    holes: [[[20,20],[60,20],[60,60],[20,60]]] }] };
          const inner = { polygon: [[20,20],[60,20],[60,60],[20,60]] };
          const res = api.regionOverlap(hole, inner);
          process.stdout.write(JSON.stringify({
            m, l1,
            nodeBlock: api.blockRegionOf('p_city'),
            holeOverlap: res,
            missing: api.blockMetrics('r_ghost')
          }));
        '''
        out = harness.run_viewer(self._data(), body)
        m = out["m"]
        self.assertIsNotNone(m)
        self.assertEqual(m["level"], 2)
        self.assertAlmostEqual(m["bounds"]["minX"], 20, delta=0.01)
        self.assertAlmostEqual(m["bounds"]["maxX"], 60, delta=0.01)
        self.assertAlmostEqual(m["bounds"]["width"], 40, delta=0.01)
        self.assertAlmostEqual(m["bounds"]["cx"], 40, delta=0.01)
        self.assertAlmostEqual(m["area"], 1600, delta=1)
        self.assertEqual(len(m["overlaps"]), 1)
        self.assertEqual(m["overlaps"][0]["id"], "r_b")
        self.assertAlmostEqual(m["overlaps"][0]["ratio"], 0.25, delta=0.01)
        # L1 只有自己一个同级块
        self.assertEqual(out["l1"]["overlaps"], [])
        # 节点取所在最深区块（L2 优先于 L1）
        self.assertEqual(out["nodeBlock"], "r_a")
        # 带洞区域与洞内区域不算重叠
        self.assertAlmostEqual(out["holeOverlap"]["ratio"], 0.0, delta=0.001)
        self.assertIsNone(out["missing"])


if __name__ == "__main__":
    unittest.main()
