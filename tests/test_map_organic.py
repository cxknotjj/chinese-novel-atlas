import math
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
from novel_atlas.map.derived import apply_local_bulges, find_nodes_outside_regions  # noqa: E402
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
                  "regions": [dict(region("r_land", "甲洲", "p_land",
                                          [[18, 18], [38, 18], [38, 40], [18, 40]]),
                                   islands=True, bays=True)],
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

    def test_seed_changes_shape_deterministically(self):
        places, layout = self._fixture()
        by_id = {p["id"]: p for p in places}
        r = layout["regions"][0]
        a = generate_region_organic(r, layout["nodes"], places, by_id, seed="alpha")
        b = generate_region_organic(r, layout["nodes"], places, by_id, seed="alpha")
        c = generate_region_organic(r, layout["nodes"], places, by_id, seed="beta")
        d = generate_region_organic(r, layout["nodes"], places, by_id)
        self.assertEqual(a, b)
        self.assertNotEqual(a["polygon"], c["polygon"])
        self.assertNotEqual(a["polygon"], d["polygon"])
        for out in (a, c):
            for x, y in [(25, 25), (30, 28), (28, 35)]:
                self.assertTrue(region_contains(out, x, y), (x, y))

    def test_apply_reports_only_actual_changes(self):
        places, layout = self._fixture()
        self.assertEqual(apply_organic_layout(layout, places), ["r_land"])
        self.assertEqual(apply_organic_layout(layout, places), [])
        first = layout["regions"][0]["polygon"]
        self.assertEqual(apply_organic_layout(layout, places, seed="alt"), ["r_land"])
        self.assertNotEqual(layout["regions"][0]["polygon"], first)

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

    def test_organic_l1_expands_tiny_cluster_to_min_size(self):
        places = [place("p_land", "甲洲", 1), place("p_a", "甲点", 3, "p_land"),
                  place("p_b", "乙点", 3, "p_land"), place("p_c", "丙点", 3, "p_land")]
        nodes = [node("p_a", 50, 50, "p_land"), node("p_b", 51, 50, "p_land"),
                 node("p_c", 50, 51, "p_land")]
        layout = {"mode": "schematic", "canvas": [100, 100],
                  "note": "示意坐标，非经纬度", "regions": [], "nodes": nodes}
        apply_organic_layout(layout, places)
        self.assertEqual(len(layout["regions"]), 1)
        r = layout["regions"][0]
        bb = region_bbox(r)
        self.assertGreaterEqual(bb[2] - bb[0], 8.0 - 0.01)
        self.assertGreaterEqual(bb[3] - bb[1], 8.0 - 0.01)
        for x, y in ((50, 50), (51, 50), (50, 51)):
            self.assertTrue(region_contains(r, x, y))

    def test_audit_rejects_invalid_parts(self):
        places, layout = self._fixture()
        layout["regions"][0]["parts"] = [{"polygon": [[1, 1], [2, 2]]}]
        data = {"meta": {"chapters": 5}, "places": places, "entities": [], "map_layout": layout}
        result = atlas_map.audit_data(data, ROOT)
        self.assertTrue(any(".parts[0].polygon" in e for e in result["errors"]), result["errors"])

    def test_audit_rejects_non_bool_islands_flag(self):
        places, layout = self._fixture()
        layout["regions"][0]["islands"] = "yes"
        data = {"meta": {"chapters": 5}, "places": places, "entities": [], "map_layout": layout}
        result = atlas_map.audit_data(data, ROOT)
        self.assertTrue(any(".islands 必须是布尔" in e for e in result["errors"]), result["errors"])

    def test_audit_rejects_non_bool_bays_flag(self):
        places, layout = self._fixture()
        layout["regions"][0]["bays"] = "yes"
        data = {"meta": {"chapters": 5}, "places": places, "entities": [], "map_layout": layout}
        result = atlas_map.audit_data(data, ROOT)
        self.assertTrue(any(".bays 必须是布尔" in e for e in result["errors"]), result["errors"])

    def test_island_chain_defaults_off_and_region_flag_opts_in(self):
        places = [place("p_land", "甲洲", 1), place("p_guo", "甲国", 2, "p_land"),
                  place("p_a", "甲城", 3, "p_guo"), place("p_b", "乙城", 3, "p_guo"),
                  place("p_c", "丙城", 3, "p_guo")]
        nodes = [node("p_a", 25, 25, "p_land"), node("p_b", 30, 28, "p_land"),
                 node("p_c", 28, 35, "p_land")]
        by_id = {p["id"]: p for p in places}
        l1 = region("r_land", "甲洲", "p_land", [[18, 18], [38, 18], [38, 40], [18, 40]])
        sub = region("r_guo", "甲国", "p_guo", [[18, 18], [38, 18], [38, 40], [18, 40]])
        self.assertEqual(len(generate_region_organic(l1, nodes, places, by_id)["parts"]), 1,
                         "L1 缺省不应有岛链")
        self.assertEqual(len(generate_region_organic(sub, nodes, places, by_id)["parts"]), 1,
                         "非 L1 缺省不应有岛链")
        self.assertGreaterEqual(len(generate_region_organic(dict(l1, islands=True), nodes, places,
                                                             by_id)["parts"]), 2,
                                "regions[].islands=true 应生成岛链")
        self.assertGreaterEqual(len(generate_region_organic(dict(sub, islands=True), nodes, places,
                                                             by_id)["parts"]), 2,
                                "非 L1 写 islands=true 也应生成岛链")
        self.assertEqual(len(generate_region_organic(dict(l1, islands=False), nodes, places,
                                                     by_id)["parts"]), 1)
        self.assertGreaterEqual(len(generate_region_organic(l1, nodes, places, by_id,
                                                            islands=True)["parts"]), 2)
        self.assertEqual(len(generate_region_organic(dict(l1, islands=True), nodes, places, by_id,
                                                     islands=False)["parts"]), 1)

    def test_apply_islands_option_overrides_all_targets(self):
        places, layout = self._fixture()
        apply_organic_layout(layout, places, islands=False)
        self.assertEqual(len(layout["regions"][0]["parts"]), 1)
        self.assertNotIn("source_polygon", layout["regions"][0])

    def test_apply_reads_region_islands_and_bays_flags(self):
        places, layout = self._fixture()
        r = layout["regions"][0]
        r.pop("islands")
        r.pop("bays")
        apply_organic_layout(layout, places, seed=7)
        plain_poly = list(r["polygon"])
        self.assertEqual(len(r["parts"]), 1, "缺省不生成岛链")
        r["islands"] = True
        r["bays"] = True
        apply_organic_layout(layout, places, seed=7)
        self.assertGreaterEqual(len(r["parts"]), 2, "regions[].islands=true 生成岛链")
        self.assertNotEqual(r["polygon"], plain_poly, "regions[].bays=true 挖海湾")

    def test_cli_bays_choices(self):
        import map_organic
        parser = map_organic.build_parser()
        self.assertEqual(parser.parse_args(["--book", "b"]).bays, "auto")
        self.assertEqual(parser.parse_args(["--book", "b", "--bays", "on"]).bays, "on")


class LocalBulgeTest(unittest.TestCase):
    def _base(self):
        main = [[20, 20], [40, 20], [40, 40], [20, 40]]
        island = [[50, 20], [56, 20], [56, 26], [50, 26]]
        return {"id": "r_a", "name": "甲洲", "shape": "land", "layer": "p_a",
                "polygon": main, "parts": [{"polygon": main}, {"polygon": island}]}

    def test_no_bulge_when_nodes_inside_and_island_nodes_do_not_bulge_main(self):
        r = self._base()
        out = apply_local_bulges(r, [(25, 25), (35, 35), (53, 23)])
        self.assertEqual(out["polygon"], r["polygon"])
        self.assertEqual(out["parts"], r["parts"])

    def test_outside_node_bulges_locally_and_keeps_other_vertices_and_islands(self):
        r = self._base()
        node = (48, 30)
        out = apply_local_bulges(r, [(30, 30), node])
        self.assertNotEqual(out["polygon"], r["polygon"])
        self.assertTrue(region_contains(out, node[0], node[1]))
        self.assertEqual(out["parts"][1], r["parts"][1])
        # 节点在正右方；矩形四角都在 lobe 角度之外，原顶点应原样保留
        out_pts = [tuple(p) for p in out["polygon"]]
        for p in r["polygon"]:
            self.assertIn(tuple(p), out_pts)
        self.assertGreater(max(p[0] for p in out["polygon"]), node[0])

    def test_far_drag_has_no_limit_and_returns_to_base_when_back_inside(self):
        r = self._base()
        far = (160, 30)
        out = apply_local_bulges(r, [far])
        self.assertTrue(region_contains(out, far[0], far[1]))
        self.assertGreater(max(p[0] for p in out["polygon"]), far[0])
        back = apply_local_bulges(r, [(30, 30)])
        self.assertEqual(back["polygon"], r["polygon"])

    def test_bulge_on_organic_base_only_changes_local_arc(self):
        places, layout = OrganicBoundaryTest()._fixture()
        by_id = {p["id"]: p for p in places}
        base = generate_region_organic(layout["regions"][0], layout["nodes"], places, by_id)
        r = {"id": "r_land", "name": "甲洲", "shape": "land", "layer": "p_land", **base}
        far = (60, 30)
        out = apply_local_bulges(r, [(25, 25), (30, 28), (28, 35), far])
        self.assertTrue(region_contains(out, far[0], far[1]))
        self.assertEqual(out["parts"][1:], r["parts"][1:])
        # 与节点方向夹角超过 lobe 半宽的底形顶点保持不变
        cx = sum(p[0] for p in base["polygon"]) / len(base["polygon"])
        cy = sum(p[1] for p in base["polygon"]) / len(base["polygon"])
        th0 = math.atan2(far[1] - cy, far[0] - cx)
        out_set = {tuple(p) for p in out["polygon"]}
        kept = 0
        for x, y in base["polygon"]:
            d = abs((math.atan2(y - cy, x - cx) - th0 + math.pi) % (2 * math.pi) - math.pi)
            if d > 0.5:
                self.assertIn((x, y), out_set)
                kept += 1
        self.assertGreater(kept, 100)


@unittest.skipIf(harness.NODE is None, "没有 node：无法执行 viewer 的地图模型")
class LocalBulgeViewerTest(unittest.TestCase):
    def test_viewer_bulge_matches_python_and_restores_on_drag(self):
        main = [[20, 20], [40, 20], [40, 40], [20, 40]]
        island = [[50, 20], [56, 20], [56, 26], [50, 26]]
        region_a = {"id": "r_a", "name": "甲洲", "shape": "land", "layer": "p_land",
                    "polygon": main, "parts": [{"polygon": main}, {"polygon": island}]}
        region_b = {"id": "r_b", "name": "乙洲", "shape": "land", "layer": "p_other",
                    "polygon": [[70, 70], [85, 70], [85, 85], [70, 85]]}
        data = {
            "meta": {"title": "测试书", "chapters": 10},
            "entities": [],
            "places": [place("p_land", "甲洲", 1), place("p_city", "甲城", 3, "p_land"),
                       place("p_other", "乙洲", 1), place("p_other_city", "乙城", 3, "p_other")],
            "relations": [], "spatial_relations": [],
            "map_layout": {"mode": "schematic", "canvas": [100, 100],
                           "note": "示意坐标，非经纬度",
                           "regions": [region_a, region_b],
                           "nodes": [node("p_city", 30, 30, "p_land"),
                                     node("p_other_city", 78, 78, "p_other")]},
        }
        body = r'''
          const m = api.build();
          const regA = m.regions.find(r => r.id === 'r_a');
          const regB = m.regions.find(r => r.id === 'r_b');
          const basePoly = JSON.parse(JSON.stringify(regA.polygon));
          const otherPoly = JSON.parse(JSON.stringify(regB.polygon));
          const baseIsland = JSON.parse(JSON.stringify(regA.parts[1]));
          api.blockMove('p_city', null, 12, 0);
          const moved = JSON.parse(JSON.stringify(regA.polygon));
          const statusMoved = api.nodeRegionStatus('p_city');
          const otherAfter = JSON.parse(JSON.stringify(regB.polygon));
          const islandAfter = JSON.parse(JSON.stringify(regA.parts[1]));
          api.blockMove('p_city', null, -12, 0);
          const restored = JSON.parse(JSON.stringify(regA.polygon));
          process.stdout.write(JSON.stringify({
            basePoly, moved, restored, otherPoly, otherAfter,
            baseIsland, islandAfter, statusMoved
          }));
        '''
        out = harness.run_viewer(data, body)
        self.assertEqual(out["basePoly"], main)
        self.assertEqual(out["restored"], main)
        self.assertEqual(out["otherAfter"], out["otherPoly"])
        self.assertEqual(out["islandAfter"], out["baseIsland"])
        self.assertTrue(out["statusMoved"]["inside"])
        self.assertEqual(out["statusMoved"]["regionId"], "r_a")
        self.assertGreater(max(p[0] for p in out["moved"]), 42)
        py = apply_local_bulges(region_a, [(42, 30)])["polygon"]
        self.assertEqual(len(out["moved"]), len(py))
        for a, b in zip(out["moved"], py):
            self.assertAlmostEqual(a[0], b[0], delta=0.01)
            self.assertAlmostEqual(a[1], b[1], delta=0.01)

    def test_viewer_far_drag_has_no_distance_limit(self):
        main = [[20, 20], [40, 20], [40, 40], [20, 40]]
        region_a = {"id": "r_a", "name": "甲洲", "shape": "land", "layer": "p_land",
                    "polygon": main}
        data = {
            "meta": {"title": "测试书", "chapters": 10},
            "entities": [],
            "places": [place("p_land", "甲洲", 1), place("p_city", "甲城", 3, "p_land")],
            "relations": [], "spatial_relations": [],
            "map_layout": {"mode": "schematic", "canvas": [100, 100],
                           "note": "示意坐标，非经纬度",
                           "regions": [region_a],
                           "nodes": [node("p_city", 30, 30, "p_land")]},
        }
        out = harness.run_viewer(data, r'''
          api.setCanvasMode('free');
          const m = api.build();
          const reg = m.regions.find(r => r.id === 'r_a');
          api.blockMove('p_city', null, 140, 0);
          const status = api.nodeRegionStatus('p_city');
          const xs = reg.polygon.map(p => p[0]);
          process.stdout.write(JSON.stringify({
            status, maxX: Math.max(...xs), nodeX: api.nodes()[0].x
          }));
        ''')
        self.assertAlmostEqual(out["nodeX"], 170, delta=0.01)
        self.assertTrue(out["status"]["inside"])
        self.assertGreater(out["maxX"], 170)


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


class L2OrganicRegionTest(unittest.TestCase):
    """L2 区块与 L1 同源：子树内有坐标节点（含叶子 L2 自身节点）即建面；无坐标空壳不补壳。"""

    def _fixture(self):
        places = [
            place("p_land", "甲洲", 1),
            place("p_fudi", "甲福地", 2, "p_land"),
            place("p_a", "甲城", 3, "p_fudi"), place("p_b", "乙城", 3, "p_fudi"),
            place("p_x", "甲院", 4, "p_a"),
            place("p_other", "乙洞天", 2, "p_land"),
            place("p_y", "乙殿", 4, "p_other"),
            place("p_leaf", "孤城", 2, "p_land"),
            place("p_empty", "空福地", 2, "p_land"),
        ]
        nodes = [node("p_fudi", 30, 30, "p_land"), node("p_a", 27, 28, "p_land"),
                 node("p_b", 33, 31, "p_land"), node("p_x", 27, 27, "p_land"),
                 node("p_other", 70, 60, "p_land"), node("p_y", 71, 61, "p_land"),
                 node("p_leaf", 52, 42, "p_land")]
        layout = {"mode": "schematic", "canvas": [100, 100], "note": "示意坐标，非经纬度",
                  "regions": [region("r_land", "甲洲", "p_land",
                                     [[10, 10], [90, 10], [90, 90], [10, 90]])],
                  "nodes": nodes}
        return places, layout

    def test_l2_with_children_gets_region_without_islands(self):
        places, layout = self._fixture()
        apply_organic_layout(layout, places, seed=7)
        by_layer = {r["layer"]: r for r in layout["regions"]}
        self.assertIn("p_fudi", by_layer, "有子地点的 L2 要有区块")
        self.assertIn("p_other", by_layer, "只有 L4 子地点的 L2 也要有区块")
        self.assertNotIn("p_empty", by_layer, "子树内无坐标节点的 L2 不补壳")
        self.assertEqual(by_layer["p_fudi"]["id"], "r_fudi")
        self.assertEqual(by_layer["p_other"]["id"], "r_other")
        for lid in ("p_fudi", "p_other"):
            r = by_layer[lid]
            self.assertEqual(len(r["polygon"]), 180, "L2 区块 180 点")
            self.assertEqual(len(r.get("parts") or []), 1, "L2 不带岛链")
            self.assertTrue(region_contains(r, *((30, 30) if lid == "p_fudi" else (70, 60))))

    def test_leaf_l2_with_own_node_gets_region_and_keeps_node(self):
        places, layout = self._fixture()
        apply_organic_layout(layout, places, seed=7)
        by_layer = {r["layer"]: r for r in layout["regions"]}
        self.assertIn("p_leaf", by_layer, "没有子地点但自身有节点的叶子 L2 也要产生区块")
        r = by_layer["p_leaf"]
        self.assertEqual(r["id"], "r_leaf")
        self.assertEqual(r["layer"], "p_leaf")
        self.assertEqual(r["name"], "孤城")
        self.assertEqual(len(r["polygon"]), 180, "叶子 L2 区块同为 180 点")
        self.assertEqual(len(r.get("parts") or []), 1, "叶子 L2 缺省不带岛链")
        self.assertTrue(region_contains(r, 52, 42), "叶子 L2 区块包住自身节点坐标")
        leaf_node = next(n for n in layout["nodes"] if n["place"] == "p_leaf")
        self.assertEqual((leaf_node["x"], leaf_node["y"]), (52, 42),
                         "叶子 L2 自身节点坐标保留在 nodes（作为区块锚点）")

    def test_leaf_l1_with_own_node_already_has_region_and_node_kept(self):
        places = [place("p_l1", "孤洲", 1), place("p_l2", "孤州", 2, "p_l1")]
        nodes = [node("p_l1", 20, 20, "p_l1"), node("p_l2", 60, 60, "p_l1")]
        layout = {"mode": "schematic", "canvas": [100, 100], "note": "示意坐标，非经纬度",
                  "regions": [], "nodes": nodes}
        apply_organic_layout(layout, places, seed=7)
        by_layer = {r["layer"]: r for r in layout["regions"]}
        for pid in ("p_l1", "p_l2"):
            self.assertIn(pid, by_layer)
            self.assertTrue(region_contains(by_layer[pid], *( (20, 20) if pid == "p_l1" else (60, 60) )))

    def test_new_region_pushes_conflicting_external_node_locally(self):
        # p_a：无父 L2（不触发同父 main_avoid 方块），自身节点在 (40,50)；
        # p_out：无父 L3（不补 L1/L2 壳），位于 (41.5,50)，距 p_a 中心 1.5 < 半径下限 2.5，必落新补区块内。
        places = [place("p_a", "甲城", 2), place("p_out", "外岛", 3)]
        nodes = [node("p_a", 40, 50, "p_a"), node("p_out", 41.5, 50, "p_a")]
        layout = {"mode": "schematic", "canvas": [100, 100], "note": "示意坐标，非经纬度",
                  "regions": [], "nodes": nodes}
        apply_organic_layout(layout, places, seed=7)
        r_a = next(r for r in layout["regions"] if r["layer"] == "p_a")
        pos_a = next(n for n in layout["nodes"] if n["place"] == "p_a")
        pos_out = next(n for n in layout["nodes"] if n["place"] == "p_out")
        self.assertEqual((pos_a["x"], pos_a["y"]), (40, 50), "新区块归属子树内节点不动")
        self.assertFalse(region_contains(r_a, pos_out["x"], pos_out["y"]),
                         "被新补区块盖到的外部冲突节点应被就近推出区块外")
        self.assertLess(math.hypot(pos_out["x"] - 41.5, pos_out["y"] - 50), 25.0,
                        "外部冲突节点只做就近局部挪移，不整图重排")
        # 已有区块再次生成（非新补壳）不再触发局部推开
        pos_out["x"], pos_out["y"] = 41.5, 50
        apply_organic_layout(layout, places, seed=7)
        self.assertEqual((pos_out["x"], pos_out["y"]), (41.5, 50),
                         "非本次新补壳的区块不触发外部节点局部推开")

    def test_bays_default_off_and_region_flag_or_option_opts_in(self):
        places, layout = self._fixture()
        by_id = {p["id"]: p for p in places}
        r = {"id": "r_fudi", "name": "甲福地", "shape": "land", "layer": "p_fudi"}
        plain = generate_region_organic(r, layout["nodes"], places, by_id,
                                        islands=False, n_ang=180)
        bayed = generate_region_organic(dict(r, bays=True), layout["nodes"], places, by_id,
                                        islands=False, n_ang=180)
        self.assertEqual(len(plain["polygon"]), 180)
        self.assertEqual(len(plain["parts"]), 1)
        self.assertNotEqual(plain["polygon"], bayed["polygon"], "regions[].bays=true 应挖海湾")
        forced_off = generate_region_organic(dict(r, bays=True), layout["nodes"], places, by_id,
                                             bays=False, islands=False, n_ang=180)
        self.assertEqual(forced_off["polygon"], plain["polygon"])
        forced_on = generate_region_organic(r, layout["nodes"], places, by_id,
                                            bays=True, islands=False, n_ang=180)
        self.assertEqual(forced_on["polygon"], bayed["polygon"])
        zero = generate_region_organic(r, layout["nodes"], places, by_id,
                                       bays=0, islands=False, n_ang=180)
        self.assertEqual(zero["polygon"], plain["polygon"])

    def test_nested_l2_parent_first_and_child_inside_parent(self):
        places = [place("p_land", "甲洲", 1), place("p_guo", "甲国", 2, "p_land"),
                  place("p_zhou", "乙州", 2, "p_guo"), place("p_a", "甲城", 3, "p_zhou")]
        nodes = [node("p_guo", 40, 40, "p_land"), node("p_zhou", 44, 42, "p_land"),
                 node("p_a", 46, 43, "p_land")]
        layout = {"mode": "schematic", "canvas": [100, 100], "note": "示意坐标，非经纬度",
                  "regions": [region("r_land", "甲洲", "p_land",
                                     [[10, 10], [90, 10], [90, 90], [10, 90]])],
                  "nodes": nodes}
        apply_organic_layout(layout, places, seed=7)
        by_layer = {r["layer"]: r for r in layout["regions"]}
        guo, zhou = by_layer["p_guo"], by_layer["p_zhou"]
        self.assertTrue(zhou["polygon"] and guo["polygon"])
        self.assertTrue(all(region_contains(guo, x, y) for x, y in zhou["polygon"]),
                        "嵌套 L2 子区块应被父区块包住")

    def test_apply_is_idempotent(self):
        places, layout = self._fixture()
        apply_organic_layout(layout, places, seed=7)
        ids1 = sorted(r["id"] for r in layout["regions"])
        apply_organic_layout(layout, places, seed=7)
        ids2 = sorted(r["id"] for r in layout["regions"])
        self.assertEqual(ids1, ids2, "重复生成不重复补壳")
        self.assertIn("r_fudi", ids1)


class L2SizeFloorTest(unittest.TestCase):
    """L2 半径下限 2.5（L1 仍 4.0）；只有 1 个节点的 L2 不会变成大块。"""

    def test_l2_radius_floor_is_2_5(self):
        places = [place("p_land", "甲洲", 1), place("p_fudi", "甲福地", 2, "p_land"),
                  place("p_a", "甲院", 4, "p_fudi")]
        nodes = [node("p_fudi", 50, 50, "p_land")]
        by_id = {p["id"]: p for p in places}
        r = {"id": "r_fudi", "name": "甲福地", "shape": "land", "layer": "p_fudi"}
        out = generate_region_organic(r, nodes, places, by_id, bays=0, islands=False,
                                      n_ang=180, pad=0.1, amp_min=0.1, amp_max=0.1, amp_ratio=0)
        xs = [p[0] for p in out["polygon"]]
        ys = [p[1] for p in out["polygon"]]
        self.assertAlmostEqual(max(xs) - min(xs), 5.0, delta=0.3, msg="单节点 L2 直径约 5（半径下限 2.5）")
        self.assertAlmostEqual(max(ys) - min(ys), 5.0, delta=0.3)
        l1 = {"id": "r_land", "name": "甲洲", "shape": "land", "layer": "p_land"}
        out1 = generate_region_organic(l1, nodes + [node("p_land", 50, 50, "p_land")], places, by_id,
                                        bays=0, islands=False, n_ang=180, pad=0.1, amp_min=0.1, amp_max=0.1, amp_ratio=0)
        xs1 = [p[0] for p in out1["polygon"]]
        self.assertGreaterEqual(max(xs1) - min(xs1), 7.9, "L1 仍有最小 8×8 保底")
