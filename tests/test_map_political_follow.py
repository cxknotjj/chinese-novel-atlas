"""势力面在全局建模与编排拖动中随下属位置联动（底形 + 局部鼓包，真实 viewer 模型）。"""

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import _map_viewer_harness as harness  # noqa: E402
from novel_atlas.map.derived import local_bulge_geometry  # noqa: E402

PT_IN_JS = r"""
function ptIn(x, y, poly) {
  let inside = false;
  for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) {
    const xi = poly[i][0], yi = poly[i][1], xj = poly[j][0], yj = poly[j][1];
    if (((yi > y) !== (yj > y)) && (x < (xj - xi) * (y - yi) / (yj - yi) + xi)) inside = !inside;
  }
  return inside;
}
"""


def place(pid, name, level, parent=None):
    p = {"id": pid, "name": name, "level": level, "branch": "continent",
         "first_ch": 1, "desc": "", "attrs": {}}
    if parent:
        p["parent"] = parent
    return p


def node(pid, x, y, layer):
    return {"place": pid, "x": x, "y": y, "rank": 2, "layer": layer, "label": True}


def region(rid, name, layer, poly):
    return {"id": rid, "name": name, "shape": "land", "layer": layer,
            "polygon": poly, "parts": [{"polygon": [p[:] for p in poly]}]}


def fixture():
    land_poly = [[2, 2], [98, 2], [98, 96], [2, 96]]
    guo_poly = [[20, 20], [48, 20], [48, 46], [20, 46]]
    guo2_poly = [[68, 16], [92, 16], [92, 44], [68, 44]]
    places = [
        place("p_land", "甲洲", 1),
        place("p_guo", "甲国", 2, "p_land"), place("p_city", "甲城", 3, "p_guo"),
        place("p_east", "东国", 2, "p_land"),
        place("p_guo2", "乙国", 2, "p_land"), place("p_city2", "乙城", 3, "p_guo2"),
    ]
    nodes = [
        node("p_guo", 28, 28, "p_land"), node("p_city", 40, 40, "p_land"),
        node("p_east", 60, 52, "p_land"),
        node("p_guo2", 78, 25, "p_land"), node("p_city2", 80, 38, "p_land"),
    ]
    regions = [
        region("r_land", "甲洲", "p_land", land_poly),
        region("r_guo", "甲国", "p_guo", guo_poly),
        region("r_guo2", "乙国", "p_guo2", guo2_poly),
    ]
    pr_a_poly = [[14, 14], [72, 14], [72, 66], [14, 66]]
    pr_b_poly = [[64, 12], [95, 12], [95, 48], [64, 48]]
    political = [
        {"id": "pr_a", "org": "e_a", "name": "甲盟", "layer": "p_land",
         "places": ["p_guo", "p_east"], "polygon": pr_a_poly, "label_at": [20, 20],
         "color": "#8A6A4A", "opacity": 0.16},
        {"id": "pr_b", "org": "e_b", "name": "乙盟", "layer": "p_land",
         "places": ["p_guo2"], "polygon": pr_b_poly, "label_at": [70, 18],
         "color": "#5A6A8A", "opacity": 0.14},
    ]
    return {
        "meta": {"title": "测试书", "chapters": 100},
        "entities": [{"id": "e_a", "name": "甲盟", "type": "org"},
                     {"id": "e_b", "name": "乙盟", "type": "org"}],
        "places": places, "relations": [], "spatial_relations": [],
        "map_layout": {"mode": "schematic", "canvas": [100, 100],
                       "note": "示意坐标，非经纬度",
                       "regions": regions, "nodes": nodes, "routes": [],
                       "atlas": {}, "political_regions": political},
    }


@unittest.skipIf(harness.NODE is None, "没有 node：无法执行 viewer 的地图模型")
class PoliticalFollowViewerTest(unittest.TestCase):
    def test_initial_members_inside_base_unchanged_and_single_ring(self):
        data = fixture()
        base_a = [p[:] for p in data["map_layout"]["political_regions"][0]["polygon"]]
        base_b = [p[:] for p in data["map_layout"]["political_regions"][1]["polygon"]]
        out = harness.run_viewer(data, r"""
          const m = api.build();
          const a = m.political.find(p => p.id === 'pr_a');
          const b = m.political.find(p => p.id === 'pr_b');
          process.stdout.write(JSON.stringify({
            aPoly: a.polygon, bPoly: b.polygon, hasParts: !!a.parts, aLabel: a.label_at
          }));
        """)
        self.assertEqual(out["aPoly"], base_a)
        self.assertEqual(out["bPoly"], base_b)
        self.assertFalse(out["hasParts"])
        self.assertEqual(out["aLabel"], [20, 20])

    def test_member_region_vertex_outside_base_triggers_initial_bulge(self):
        """节点都在底形内、但下属区块面顶点在底形外时，也要鼓包包住下属区块。"""
        data = fixture()
        tight_base = [[22, 22], [44, 22], [44, 46], [22, 46]]
        data["map_layout"]["political_regions"][0]["polygon"] = tight_base
        out = harness.run_viewer(data, PT_IN_JS + r"""
          const m = api.build();
          const a = m.political.find(p => p.id === 'pr_a');
          process.stdout.write(JSON.stringify({
            changed: JSON.stringify(a.polygon) !== JSON.stringify(tight_base_ph),
            inBox: ptIn(47, 44, a.polygon),
            labelInside: ptIn(a.label_at[0], a.label_at[1], a.polygon),
            hasParts: !!a.parts
          }));
        """.replace("tight_base_ph", json.dumps(tight_base)))
        self.assertTrue(out["changed"])
        self.assertTrue(out["inBox"])
        self.assertFalse(out["hasParts"])
        self.assertTrue(out["labelInside"])

    def test_single_member_node_drag_bulges_live_and_restores(self):
        data = fixture()
        base_a = [p[:] for p in data["map_layout"]["political_regions"][0]["polygon"]]
        base_b = [p[:] for p in data["map_layout"]["political_regions"][1]["polygon"]]
        out = harness.run_viewer(data, PT_IN_JS + r"""
          const m0 = api.build();
          const aRef = m0.political.find(p => p.id === 'pr_a');
          const bRef = m0.political.find(p => p.id === 'pr_b');
          api.blockMove('p_city', null, 48, 8);
          const moved = JSON.parse(JSON.stringify(aRef.polygon));
          const nodeNow = api.nodes().find(n => n.id === 'p_city');
          const nodeInside = ptIn(nodeNow.x, nodeNow.y, moved);
          const bUnchanged = JSON.stringify(bRef.polygon) === JSON.stringify(base_b_placeholder);
          const rawBaseUnchanged = JSON.stringify(api.layout().political_regions[0].polygon) === JSON.stringify(base_a_placeholder);
          api.blockMove('p_city', null, -48, -8);
          const restored = JSON.parse(JSON.stringify(aRef.polygon));
          process.stdout.write(JSON.stringify({
            moved, nodeInside, bUnchanged, rawBaseUnchanged, restored
          }));
        """.replace("base_b_placeholder", json.dumps(base_b)).replace("base_a_placeholder", json.dumps(base_a)))
        self.assertTrue(out["nodeInside"])
        self.assertTrue(out["bUnchanged"], "非成员势力的面不能受影响")
        self.assertTrue(out["rawBaseUnchanged"], "部分拖动不应改写落盘底形")
        self.assertEqual(out["restored"], base_a)
        self.assertGreater(max(p[0] for p in out["moved"]), 88)

    def test_drag_subordinate_geographic_block_moves_political(self):
        """拖动下属 L2 地理区块（非全部 pr.places 都在其下）时，势力面必须跟随其移动后的区块面。"""
        data = fixture()
        base_a = [p[:] for p in data["map_layout"]["political_regions"][0]["polygon"]]
        out = harness.run_viewer(data, PT_IN_JS + r"""
          const m = api.build();
          const a = m.political.find(p => p.id === 'pr_a');
          const beforeR = JSON.parse(JSON.stringify(m.regions.find(r => r.id === 'r_guo').polygon));
          api.blockMove('p_guo', 'r_guo', 30, 0);
          const afterR = JSON.parse(JSON.stringify(m.regions.find(r => r.id === 'r_guo').polygon));
          // 移动后甲国区块右下内部代表点（原来远离势力右界，现在区块在 x 50–78 一带）
          const samples = [[52, 23], [74, 42], [72, 24]];
          const insideFlags = samples.map(p => ptIn(p[0], p[1], a.polygon));
          process.stdout.write(JSON.stringify({
            beforeR0: beforeR[0], afterR0: afterR[0], insideFlags,
            rawBase0: api.layout().political_regions[0].polygon[0]
          }));
        """)
        self.assertEqual(out["beforeR0"], [20, 20])
        self.assertEqual(out["afterR0"], [50, 20])
        self.assertTrue(all(out["insideFlags"]), f"移动后下属区块内部代表点未全部被势力面覆盖：{out}")
        # 部分成员移动不改写持久底形 polygon[0]
        self.assertEqual(out["rawBase0"], base_a[0])

    def test_whole_layer_move_rigidly_translates_base_and_effective(self):
        data = fixture()
        base_a = [p[:] for p in data["map_layout"]["political_regions"][0]["polygon"]]
        out = harness.run_viewer(data, r"""
          const m = api.build();
          const a = m.political.find(p => p.id === 'pr_a');
          api.blockMove('p_land', 'r_land', 6, -4);
          process.stdout.write(JSON.stringify({
            poly: a.polygon, label: a.label_at, rawPoly0: api.layout().political_regions[0].polygon[0]
          }));
        """)
        self.assertEqual(out["poly"], [[p[0] + 6, p[1] - 4] for p in base_a])
        self.assertEqual(out["label"], [26, 16])
        self.assertEqual(out["rawPoly0"], [base_a[0][0] + 6, base_a[0][1] - 4])

    def test_release_rebuild_and_saved_snapshot_match_model(self):
        data = fixture()
        out = harness.run_viewer(data, r"""
          api.setCanvasMode('free');
          api.build();
          api.blockMove('p_city', null, 50, 6);
          api.blockMove('p_east', null, 8, 22);
          api.bake();
          const m1 = api.build();
          const rebuiltA = m1.political.find(p => p.id === 'pr_a').polygon;
          const rebuiltLabel = m1.political.find(p => p.id === 'pr_a').label_at;
          const snap = api.snapshot();
          // 模拟保存到 localStorage 再刷新：applySaved 后重新建模
          api.applySaved(JSON.parse(JSON.stringify(snap)));
          const m2 = api.build();
          const reloadA = m2.political.find(p => p.id === 'pr_a').polygon;
          process.stdout.write(JSON.stringify({
            rebuiltA, reloadA, rebuiltLabel, snapPoly0: snap.political_regions[0].polygon[0]
          }));
        """)
        self.assertEqual(out["rebuiltA"], out["reloadA"])
        self.assertEqual(out["snapPoly0"], [14, 14], "快照里应保存未叠鼓包的固定底形")

    def test_hidden_member_node_does_not_bulge_political_polygon(self):
        """主图隐藏的嵌套 L4 成员（mainHidden）不参与势力面鼓包取点。"""
        data = fixture()
        data["places"].append(place("p_hall", "甲殿", 4, "p_city"))
        data["map_layout"]["nodes"].append(node("p_hall", 45, 45, "p_land"))
        data["map_layout"]["political_regions"][0]["places"] = ["p_city"]
        tight_base = [[34, 34], [44, 34], [44, 44], [34, 44]]
        data["map_layout"]["political_regions"][0]["polygon"] = tight_base
        out = harness.run_viewer(data, PT_IN_JS + r"""
          const m = api.build();
          const a = m.political.find(p => p.id === 'pr_a');
          const hall = m.nodes.find(n => n.id === 'p_hall');
          const before = JSON.stringify(a.polygon);
          api.blockMove('p_hall', null, -3, 3);
          const afterMove = JSON.stringify(a.polygon);
          const hallNow = api.nodes().find(n => n.id === 'p_hall');
          process.stdout.write(JSON.stringify({
            mainHidden: !!hall.mainHidden, hallOutside: !ptIn(hall.x, hall.y, tight_base_ph),
            before, afterMove, hallNow: [hallNow.x, hallNow.y], base: tight_base_ph
          }));
        """.replace("tight_base_ph", json.dumps(tight_base)))
        self.assertTrue(out["mainHidden"], "嵌套 L4 成员在主图隐藏")
        self.assertTrue(out["hallOutside"], "隐藏成员节点应在底形之外（用于验证不鼓包）")
        self.assertEqual(json.loads(out["before"]), out["base"], "隐藏成员不得触发初始鼓包")
        self.assertEqual(json.loads(out["afterMove"]), out["base"], "拖动隐藏成员不得触发鼓包")

    def test_political_bulge_matches_python_local_bulge_geometry(self):
        data = fixture()
        tight_base = [[22, 22], [44, 22], [44, 44], [22, 44]]
        data["map_layout"]["political_regions"][0]["polygon"] = tight_base
        out = harness.run_viewer(data, r"""
          const m = api.build();
          const a = m.political.find(p => p.id === 'pr_a');
          const nodes = m.nodes.filter(n => ['p_guo', 'p_city', 'p_east'].includes(n.id))
            .map(n => [n.x, n.y]);
          const regVerts = [];
          const r = m.regions.find(r => r.id === 'r_guo');
          (r.parts && r.parts.length ? r.parts : [{polygon: r.polygon}]).forEach(part => {
            (part.polygon || []).forEach(p => regVerts.push(p));
          });
          process.stdout.write(JSON.stringify({poly: a.polygon, nodes, regVerts}));
        """)
        # Python 侧输入：下属节点中心 + 下属区块顶点（与 JS politicalTargetPoints 同点集）
        pts = out["nodes"] + out["regVerts"]
        py = local_bulge_geometry({"polygon": tight_base}, pts)
        self.assertIsNotNone(py)
        self.assertEqual(len(out["poly"]), len(py["polygon"]))
        for a, b in zip(out["poly"], py["polygon"]):
            self.assertAlmostEqual(a[0], b[0], delta=0.011)
            self.assertAlmostEqual(a[1], b[1], delta=0.011)


    def test_auto_label_without_label_at_stays_inside_after_bulge(self):
        data = fixture()
        data["map_layout"]["political_regions"][0].pop("label_at")
        data["map_layout"]["political_regions"][0]["polygon"] = [[22, 22], [44, 22], [44, 44], [22, 44]]
        out = harness.run_viewer(data, PT_IN_JS + r"""
          const m = api.build();
          const a = m.political.find(p => p.id === 'pr_a');
          const initLabelInside = ptIn(a.label_at[0], a.label_at[1], a.polygon);
          api.blockMove('p_city', null, 50, 10);
          const afterLabel = a.label_at.slice();
          const afterLabelInside = ptIn(a.label_at[0], a.label_at[1], a.polygon);
          process.stdout.write(JSON.stringify({initLabelInside, afterLabelInside, afterLabel}));
        """)
        self.assertTrue(out["initLabelInside"])
        self.assertTrue(out["afterLabelInside"])

    def test_multi_step_drag_after_bake_covers_all_member_points(self):
        data = fixture()
        out = harness.run_viewer(data, PT_IN_JS + r"""
          api.setCanvasMode('free');
          api.build();
          api.blockMove('p_city', null, 20, 5);
          api.blockMove('p_city', null, 28, 15);
          api.blockMove('p_guo', 'r_guo', 12, -6);
          api.bake();
          const m = api.build();
          const a = m.political.find(p => p.id === 'pr_a');
          const memberIds = ['p_guo', 'p_city', 'p_east'];
          const nodeOutside = m.nodes.filter(n => memberIds.includes(n.id))
            .filter(n => !ptIn(n.x, n.y, a.polygon)).map(n => n.id);
          const b = m.political.find(p => p.id === 'pr_b');
          process.stdout.write(JSON.stringify({
            nodeOutside, bPoly: b.polygon, labelInside: ptIn(a.label_at[0], a.label_at[1], a.polygon)
          }));
        """)
        self.assertEqual(out["nodeOutside"], [])
        self.assertTrue(out["labelInside"])
        self.assertEqual(out["bPoly"], [[64, 12], [95, 12], [95, 48], [64, 48]])


if __name__ == "__main__":
    unittest.main()
