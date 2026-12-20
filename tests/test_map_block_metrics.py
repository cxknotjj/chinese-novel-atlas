"""区块大小 / 位置 / 同级重叠：前端模型指标与 audit 静态检查。"""

import json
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
from novel_atlas.map.derived import (derive_l1_regions, find_nodes_outside_regions,  # noqa: E402
                                     resolve_nodes, round_region_polygon)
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


def typed_place(pid, name, level, parent=None, ptype=None):
    p = P(pid, name, level, parent)
    if ptype:
        p["type"] = ptype
    return p


def derived_fixture(regions=None):
    """两个 L1 都没有手写区域，L3 节点带类型会触发自动配图与同级避让。"""
    return {
        "meta": {"title": "测试书", "chapters": 10},
        "entities": [],
        "places": [
            typed_place("p_a", "甲洲", 1),
            typed_place("p_a1", "甲城", 3, "p_a", "city"),
            typed_place("p_a2", "甲山", 3, "p_a", "mountain"),
            typed_place("p_b", "乙洲", 1),
            typed_place("p_b1", "乙城", 3, "p_b", "city"),
            typed_place("p_b2", "乙镇", 3, "p_b", "town"),
        ],
        "relations": [],
        "spatial_relations": [],
        "map_layout": layout(regions or [], [
            node("p_a1", "p_a", 40, 40), node("p_a2", "p_a", 42, 41),
            node("p_b1", "p_b", 41, 40), node("p_b2", "p_b", 39, 41),
        ]),
    }


def manifest_for_viewer():
    manifest = json.loads((ROOT_DIR / "atlas-kit" / "manifest.json").read_text(encoding="utf-8"))
    for asset in (manifest.get("assets") or []) + (manifest.get("support_assets") or []):
        asset["src"] = "data:image/gif;base64,R0lGODlhAQABAAAAACw="
    return manifest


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
        self.assertIn("25.7%", msg)

    def test_nested_subregion_inside_parent_layer_is_not_sibling_overlap(self):
        """青茅山这类 `layer` 指向父层、区域名指向层内子地点的区域，不算与父块同级重叠。"""
        places = [
            P("p_nanjiang", "南疆", 1),
            P("p_qingmaoshan", "青茅山", 3, "p_nanjiang"),
        ]
        regions = [
            region("r_nanjiang", "南疆", "p_nanjiang", 10, 10, 60, 60),
            region("r_qingmaoshan", "青茅山", "p_nanjiang", 16, 13, 34, 34),
        ]
        self.assertEqual(find_region_overlaps(regions, {"p_nanjiang": 1}, places=places), [])
        data = {
            "meta": {"chapters": 5},
            "places": places,
            "entities": [],
            "map_layout": layout(
                regions,
                [node("p_nanjiang", "p_nanjiang", 30, 30),
                 node("p_qingmaoshan", "p_nanjiang", 20, 20)],
            ),
        }
        result = atlas_map.audit_data(data, ROOT_DIR)
        self.assertFalse([w for w in result["warnings"] if "同级区块重叠" in w], result["warnings"])
        self.assertFalse([w for w in result["warnings"] if "不一致" in w and "青茅山" in w],
                         result["warnings"])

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

    def test_audit_reports_derived_l1_overlap(self):
        data = derived_fixture()
        result = atlas_map.audit_data(data, ROOT_DIR)
        warnings = [w for w in result["warnings"] if "同级区块重叠" in w]
        self.assertTrue(any("甲洲" in w and "乙洲" in w for w in warnings), result["warnings"])
        msg = next(w for w in warnings if "甲洲" in w and "乙洲" in w)
        self.assertIn("r_auto_p_a", msg)
        self.assertIn("r_auto_p_b", msg)
        self.assertIn("派生", msg)
        self.assertIn("47.5%", msg)

    def test_outside_node_is_covered_by_local_bulge(self):
        places = [P("p_a", "甲洲", 1), P("p_a1", "甲点", 3, "p_a")]
        regions = [region("r_a", "甲洲", "p_a", 10, 10, 40, 40)]
        data = {
            "meta": {"chapters": 5},
            "places": places,
            "entities": [],
            "map_layout": layout(regions, [node("p_a1", "p_a", 50, 50)]),
        }
        levels = _place_levels(data)
        types = atlas_asset_types(ROOT_DIR)
        # 显式传入未鼓包的底形区域时，越界检测本身仍能报出节点在边界外
        outside = find_nodes_outside_regions(data, regions, levels, types)
        self.assertEqual(len(outside), 1)
        self.assertIn("甲点", outside[0]["node"]["name"])
        # 默认与审计使用有效边界：局部鼓包把节点包进来，不再告警
        self.assertEqual(find_nodes_outside_regions(data, None, levels, types), [])
        result = atlas_map.audit_data(data, ROOT_DIR)
        warnings = [w for w in result["warnings"] if "不在所属区块边界内" in w]
        self.assertEqual(warnings, [])

    def test_audit_reports_derived_vs_authored_l1_overlap(self):
        data = {
            "meta": {"chapters": 5},
            "places": [P("p_a", "甲洲", 1), P("p_b", "乙洲", 1),
                       P("p_b1", "乙点", 3, "p_b")],
            "entities": [],
            "map_layout": layout(
                [region("r_a", "甲洲", "p_a", 10, 10, 40, 40)],
                [node("p_b1", "p_b", 30, 30)],
            ),
        }
        derived = derive_l1_regions(data, _place_levels(data), atlas_asset_types(ROOT_DIR))
        self.assertEqual([r["id"] for r in derived], ["r_auto_p_b"])
        result = atlas_map.audit_data(data, ROOT_DIR)
        warnings = [w for w in result["warnings"] if "同级区块重叠" in w]
        self.assertEqual(len(warnings), 1, result["warnings"])
        self.assertIn("甲洲", warnings[0])
        self.assertIn("r_auto_p_b", warnings[0])
        self.assertIn("派生", warnings[0])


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
        self.assertAlmostEqual(m["bounds"]["minX"], 20, delta=0.3)
        self.assertAlmostEqual(m["bounds"]["maxX"], 60, delta=0.3)
        self.assertAlmostEqual(m["bounds"]["width"], 40, delta=0.5)
        self.assertAlmostEqual(m["bounds"]["cx"], 40, delta=0.01)
        self.assertAlmostEqual(m["area"], 1600, delta=5)
        self.assertEqual(len(m["overlaps"]), 1)
        self.assertEqual(m["overlaps"][0]["id"], "r_b")
        self.assertAlmostEqual(m["overlaps"][0]["ratio"], 0.25, delta=0.02)
        # L1 只有自己一个同级块
        self.assertEqual(out["l1"]["overlaps"], [])
        # 节点取所在最深区块（L2 优先于 L1）
        self.assertEqual(out["nodeBlock"], "r_a")
        # 带洞区域与洞内区域不算重叠
        self.assertAlmostEqual(out["holeOverlap"]["ratio"], 0.0, delta=0.001)
        self.assertIsNone(out["missing"])

    def test_nested_subregion_not_counted_as_overlap(self):
        data = {
            "meta": {"title": "测试书", "chapters": 10},
            "entities": [],
            "places": [
                P("p_nanjiang", "南疆", 1),
                P("p_qingmaoshan", "青茅山", 3, "p_nanjiang"),
            ],
            "relations": [],
            "spatial_relations": [],
            "map_layout": layout(
                [region("r_nanjiang", "南疆", "p_nanjiang", 10, 10, 60, 60),
                 region("r_qingmaoshan", "青茅山", "p_nanjiang", 16, 13, 34, 34)],
                [node("p_nanjiang", "p_nanjiang", 30, 30),
                 node("p_qingmaoshan", "p_nanjiang", 20, 20)],
            ),
        }
        body = r'''
          api.build();
          process.stdout.write(JSON.stringify({
            parent: api.blockMetrics('r_nanjiang'),
            child: api.blockMetrics('r_qingmaoshan'),
            childLevel: api.regionLevel('r_qingmaoshan'),
            nodeBlock: api.blockRegionOf('p_qingmaoshan')
          }));
        '''
        out = harness.run_viewer(data, body)
        self.assertEqual(out["parent"]["overlaps"], [])
        self.assertEqual(out["child"]["overlaps"], [])
        self.assertEqual(out["childLevel"], 3)
        self.assertEqual(out["nodeBlock"], "r_qingmaoshan")

    def test_node_region_status_bulges_outside_node_and_missing(self):
        data = {
            "meta": {"title": "测试书", "chapters": 10},
            "entities": [],
            "places": [
                P("p_land", "大陆", 1),
                P("p_in", "内点", 3, "p_land"),
                P("p_out", "外点", 3, "p_land"),
                P("p_free", "无区块", 3),
            ],
            "relations": [],
            "spatial_relations": [],
            "map_layout": layout(
                [region("r_land", "大陆", "p_land", 10, 10, 40, 40)],
                [node("p_in", "p_land", 20, 20), node("p_out", "p_land", 50, 50),
                 node("p_free", "p_free", 80, 80)],
            ),
        }
        body = r'''
          api.build();
          process.stdout.write(JSON.stringify({
            inside: api.nodeRegionStatus('p_in'),
            outside: api.nodeRegionStatus('p_out'),
            free: api.nodeRegionStatus('p_free'),
            missing: api.nodeRegionStatus('p_ghost')
          }));
        '''
        out = harness.run_viewer(data, body)
        self.assertTrue(out["inside"]["inside"])
        self.assertEqual(out["inside"]["regionId"], "r_land")
        # 节点在底形外时，运行时局部鼓包把它包进有效边界
        self.assertTrue(out["outside"]["inside"])
        self.assertEqual(out["outside"]["regionId"], "r_land")
        self.assertAlmostEqual(out["outside"]["x"], 50, delta=0.01)
        self.assertIsNone(out["free"])
        self.assertIsNone(out["missing"])

    def test_avoidance_clamps_nodes_inside_authored_region(self):
        data = {
            "meta": {"title": "测试书", "chapters": 10},
            "entities": [],
            "places": [
                typed_place("p_land", "甲洲", 1),
                typed_place("p_a", "甲山", 3, "p_land", "mountain"),
                typed_place("p_b", "乙城", 3, "p_land", "city"),
                typed_place("p_c", "丙城", 3, "p_land", "city"),
            ],
            "relations": [],
            "spatial_relations": [],
            "map_layout": layout(
                [region("r_land", "甲洲", "p_land", 20, 20, 30, 30)],
                [node("p_a", "p_land", 24, 24), node("p_b", "p_land", 25, 25),
                 node("p_c", "p_land", 26, 24)],
            ),
        }
        levels = _place_levels(data)
        nodes, _, _, _ = resolve_nodes(data, levels, atlas_asset_types(ROOT_DIR))
        self.assertEqual(
            find_nodes_outside_regions(data, None, levels, atlas_asset_types(ROOT_DIR)), [])
        self.assertEqual(len(nodes), 3)
        js_data = dict(data)
        js_data["_assets"] = manifest_for_viewer()
        body = r'''
          api.build();
          process.stdout.write(JSON.stringify({
            nodes: api.nodes().map(n => ({ id: n.id, x: n.x, y: n.y })),
            status: api.nodes().map(n => api.nodeRegionStatus(n.id)),
            region: api.regions().find(r => r.id === 'r_land').polygon
          }));
        '''
        out = harness.run_viewer(js_data, body)
        self.assertTrue(all(s and s["inside"] for s in out["status"]), out["status"])
        js_nodes = {n["id"]: n for n in out["nodes"]}
        for n in nodes:
            self.assertAlmostEqual(n["x"], js_nodes[n["id"]]["x"], delta=0.05)
            self.assertAlmostEqual(n["y"], js_nodes[n["id"]]["y"], delta=0.05)
        py_poly = round_region_polygon([[20, 20], [30, 20], [30, 30], [20, 30]])
        self.assertEqual(len(py_poly), len(out["region"]))
        for a, b in zip(py_poly, out["region"]):
            self.assertAlmostEqual(a[0], b[0], delta=0.01)
            self.assertAlmostEqual(a[1], b[1], delta=0.01)

    def test_derived_l1_matches_viewer_model(self):
        """Python 审计复刻的派生 L1 凸包必须与 viewer 实际渲染结果一致。"""
        data = derived_fixture()
        js_data = dict(data)
        js_data["_assets"] = manifest_for_viewer()
        py_regions = derive_l1_regions(data, _place_levels(data), atlas_asset_types(ROOT_DIR))
        body = r'''
          api.build();
          process.stdout.write(JSON.stringify(api.regions()
            .filter(r => r.derived && r.level === 1)
            .map(r => {
              const xs = r.polygon.map(q => q[0]), ys = r.polygon.map(q => q[1]);
              return { id: r.id, name: r.name,
                       bbox: [Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys)] };
            })));
        '''
        js_regions = harness.run_viewer(js_data, body)
        self.assertEqual([r["id"] for r in py_regions], [r["id"] for r in js_regions])
        self.assertEqual([r["name"] for r in py_regions], [r["name"] for r in js_regions])
        for py, js in zip(py_regions, js_regions):
            xs = [p[0] for p in py["polygon"]]
            ys = [p[1] for p in py["polygon"]]
            bbox = [min(xs), min(ys), max(xs), max(ys)]
            for got, want in zip(bbox, js["bbox"]):
                self.assertAlmostEqual(got, want, delta=0.01, msg=f"{py['id']} bbox 不一致")


if __name__ == "__main__":
    unittest.main()
