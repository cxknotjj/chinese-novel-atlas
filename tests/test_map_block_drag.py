"""地图编辑：区块命中与整棵子树刚性平移（真实 viewer 模型）。"""

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import _map_viewer_harness as harness  # noqa: E402

NODE = harness.NODE


def place(pid, name, level, parent=None, **extra):
    p = {"id": pid, "name": name, "level": level, "branch": "continent",
         "first_ch": 1, "desc": "", "attrs": {}}
    if parent:
        p["parent"] = parent
    p.update(extra)
    return p


def node(pid, x, y, layer, **extra):
    n = {"place": pid, "x": x, "y": y, "rank": 2, "layer": layer, "label": True}
    n.update(extra)
    return n


def book(places, nodes, regions=None, routes=None, terrain=None, atlas=None):
    layout = {"mode": "schematic", "canvas": [100, 100],
              "note": "示意坐标，非经纬度",
              "regions": regions or [], "nodes": nodes,
              "routes": routes or [], "atlas": atlas or {}}
    if terrain is not None:
        layout["terrain"] = terrain
    return {
        "meta": {"title": "测试书", "chapters": 100},
        "entities": [], "places": places, "spatial_relations": [], "relations": [],
        "map_layout": layout,
    }


@unittest.skipIf(NODE is None, "没有 node：无法执行 viewer 的地图模型")
class BlockDragModelTest(unittest.TestCase):
    def _run(self, data, body):
        return harness.run_viewer(data, body)

    def test_pick_region_prefers_deepest_level(self):
        land = {"id": "r_land", "name": "甲大陆", "shape": "land", "layer": "p_land",
                "polygon": [[0, 0], [100, 0], [100, 100], [0, 100]]}
        guo = {"id": "r_guo", "name": "甲国", "shape": "land", "layer": "p_guo",
               "polygon": [[20, 20], [60, 20], [60, 60], [20, 60]]}
        places = [place("p_land", "甲大陆", 1), place("p_guo", "甲国", 2, "p_land"),
                  place("p_city", "甲城", 3, "p_guo")]
        nodes = [node("p_guo", 40, 40, "p_land"), node("p_city", 45, 45, "p_land")]
        out = self._run(book(places, nodes, regions=[land, guo]), """
          api.build();
          process.stdout.write(JSON.stringify({
            insideL2: api.regionAt(45, 45),
            outsideL2: api.regionAt(90, 90),
            outsideL1: api.regionAt(120, 120)
          }));
        """)
        self.assertEqual(out, {"insideL2": "r_guo", "outsideL2": "r_land", "outsideL1": None})

    def test_drag_region_moves_whole_subtree_and_authored_children(self):
        land = {"id": "r_land", "name": "甲大陆", "shape": "land", "layer": "p_land",
                "label_at": [15, 15],
                "polygon": [[2, 2], [98, 2], [98, 98], [2, 98]]}
        guo = {"id": "r_guo", "name": "甲国", "shape": "land", "layer": "p_guo",
               "label_at": [40, 40],
               "polygon": [[20, 20], [60, 20], [60, 60], [20, 60]]}
        other = {"id": "r_other", "name": "乙国", "shape": "land", "layer": "p_other",
                 "polygon": [[70, 70], [90, 70], [90, 90], [70, 90]]}
        places = [
            place("p_land", "甲大陆", 1), place("p_guo", "甲国", 2, "p_land"),
            place("p_city", "甲城", 3, "p_guo"), place("p_v", "甲村", 4, "p_city"),
            place("p_other", "乙国", 2, "p_land"),
        ]
        nodes = [
            node("p_guo", 40, 40, "p_land"), node("p_city", 35, 35, "p_land"),
            node("p_v", 36, 36, "p_land"), node("p_other", 80, 80, "p_land"),
        ]
        routes = [
            {"s": "p_city", "t": "p_v", "kind": "road", "curve": [[35, 35], [36, 36]]},
            {"s": "p_city", "t": "p_other", "kind": "road", "curve": [[40, 40], [80, 80]]},
        ]
        out = self._run(book(places, nodes, regions=[land, guo, other], routes=routes), """
          api.build();
          const before = api.layout();
          const snap = JSON.parse(JSON.stringify(before));
          api.translateLayout('p_guo', null, 5, -3);
          const nodes = Object.fromEntries(before.nodes.map(n => [n.place, [n.x, n.y]]));
          const regs = Object.fromEntries(before.regions.map(r => [r.id, r]));
          process.stdout.write(JSON.stringify({
            nodes,
            guoLabel: regs.r_guo.label_at,
            guoPoly0: regs.r_guo.polygon[0],
            landPoly0: regs.r_land.polygon[0],
            landLabel: regs.r_land.label_at,
            otherPoly0: regs.r_other.polygon[0],
            routeInside: before.routes[0].curve[0],
            routeCross: before.routes[1].curve[0],
            oldNodes: snap.nodes.map(n => [n.place, n.x, n.y])
          }));
        """)
        self.assertEqual(out["nodes"]["p_guo"], [45, 37])
        self.assertEqual(out["nodes"]["p_city"], [40, 32])
        self.assertEqual(out["nodes"]["p_v"], [41, 33])
        self.assertEqual(out["nodes"]["p_other"], [80, 80])
        self.assertEqual(out["guoLabel"], [45, 37])
        self.assertEqual(out["guoPoly0"], [25, 17])
        self.assertEqual(out["landPoly0"], [2, 2])
        self.assertEqual(out["landLabel"], [15, 15])
        self.assertEqual(out["otherPoly0"], [70, 70])
        self.assertEqual(out["routeInside"], [40, 32])
        self.assertEqual(out["routeCross"], [40, 40])

    def test_derived_region_drag_moves_member_nodes_without_writing_polygons(self):
        places = [place("p_land", "甲大陆", 1), place("p_guo", "甲国", 2, "p_land"),
                  place("p_a", "甲城", 3, "p_guo"), place("p_b", "乙城", 3, "p_guo")]
        nodes = [node("p_guo", 50, 50, "p_land"), node("p_a", 35, 45, "p_land"),
                 node("p_b", 65, 45, "p_land")]
        out = self._run(book(places, nodes, regions=[]), """
          const m = api.build();
          const guo = m.regions.find(r => r.layer === 'p_guo');
          const cx = guo.polygon.reduce((s, p) => s + p[0], 0) / guo.polygon.length;
          const cy = guo.polygon.reduce((s, p) => s + p[1], 0) / guo.polygon.length;
          const picked = api.regionAt(50, 50) || api.regionAt(cx, cy);
          const beforeRaw = JSON.parse(JSON.stringify(api.layout()));
          api.translateLayout('p_guo', null, 4, 6);
          const afterRaw = api.layout();
          const moved = Object.fromEntries(afterRaw.nodes.map(n => [n.place, [n.x, n.y]]));
          process.stdout.write(JSON.stringify({
            picked, derived: !!(guo && guo.derived), rawRegions: afterRaw.regions.length,
            moved, before: Object.fromEntries(beforeRaw.nodes.map(n => [n.place, [n.x, n.y]]))
          }));
        """)
        self.assertTrue(out["derived"])
        self.assertIsNotNone(out["picked"])
        self.assertEqual(out["rawRegions"], 0, "派生区块不写回 map_layout.regions")
        for pid in ("p_guo", "p_a", "p_b"):
            self.assertEqual(out["moved"][pid][0], out["before"][pid][0] + 4)
            self.assertEqual(out["moved"][pid][1], out["before"][pid][1] + 6)

    def test_saved_snapshot_restores_node_and_region_edits(self):
        land = {"id": "r_land", "name": "甲大陆", "shape": "land", "layer": "p_land",
                "polygon": [[0, 0], [100, 0], [100, 100], [0, 100]]}
        places = [place("p_land", "甲大陆", 1), place("p_a", "甲城", 3, "p_land")]
        nodes = [node("p_a", 20, 30, "p_land"), node("p_new", 10, 10, "p_land")]
        out = self._run(book(places, nodes, regions=[land]), """
          const m = api.build();
          const snap = api.snapshot();
          snap.nodes = snap.nodes.map(n => n.place === 'p_a' ? Object.assign({}, n, {x: 70, y: 80}) : n);
          snap.regions[0].polygon = [[5, 5], [95, 5], [95, 95], [5, 95]];
          const applied = api.applySaved(snap);
          const raw = api.layout();
          process.stdout.write(JSON.stringify({
            applied,
            a: raw.nodes.find(n => n.place === 'p_a'),
            newX: raw.nodes.find(n => n.place === 'p_new').x,
            poly0: raw.regions[0].polygon[0]
          }));
        """)
        self.assertTrue(out["applied"])
        self.assertEqual((out["a"]["x"], out["a"]["y"]), (70, 80))
        self.assertEqual(out["newX"], 10, "当前数据里新增、保存里没有的节点保持原样")
        self.assertEqual(out["poly0"], [5, 5])

    def test_drag_moves_block_terrain_and_free_stamps(self):
        land = {"id": "r_land", "name": "甲大陆", "shape": "land", "layer": "p_land",
                "polygon": [[0, 0], [100, 0], [100, 100], [0, 100]]}
        guo = {"id": "r_guo", "name": "甲国", "shape": "land", "layer": "p_guo",
               "polygon": [[20, 20], [60, 20], [60, 60], [20, 60]]}
        other = {"id": "r_other", "name": "乙国", "shape": "land", "layer": "p_other",
                 "polygon": [[70, 70], [90, 70], [90, 90], [70, 90]]}
        places = [place("p_land", "甲大陆", 1), place("p_guo", "甲国", 2, "p_land"),
                  place("p_city", "甲城", 3, "p_guo"), place("p_other", "乙国", 2, "p_land")]
        nodes = [node("p_guo", 40, 40, "p_land"), node("p_city", 45, 45, "p_land"),
                 node("p_other", 80, 80, "p_land")]
        terrain = {
            "ridges": [
                # region 故意写反：归属只看 name 匹配地点（甲国山脉 → 甲国），不看 region
                {"points": [[18, 16], [25, 13]], "width": 1.8, "region": "r_other", "name": "甲国山脉"},
                {"points": [[70, 15], [86, 16]], "width": 1.5, "region": "r_guo", "name": "乙国山脉"},
                {"points": [[60, 12], [72, 12]], "width": 1.5, "name": "全局山"},
            ],
            "rivers": [{"points": [[17, 40], [23, 53]], "width": 1.2, "region": "r_other", "name": "甲国河"}],
            "lakes": [{"polygon": [[30, 28], [36, 27], [37, 31]], "region": "r_other", "name": "甲国湖"}],
        }
        atlas = {"stamps": [
            {"asset": "terrain_peak_02", "x": 28, "y": 32, "w": 13, "layer": "p_guo"},
            {"asset": "terrain_peak_02", "x": 75, "y": 72, "w": 13, "layer": "p_other"},
            {"asset": "terrain_peak_02", "x": 50, "y": 10, "w": 13},
            {"asset": "arch_city_wall_01", "attach": "p_city", "w": 5},
        ]}
        data = book(places, nodes, regions=[land, guo, other], terrain=terrain, atlas=atlas)
        out = self._run(data, """
          api.build();
          const raw = api.layout();
          const snap = JSON.parse(JSON.stringify(raw));
          api.translateLayout('p_guo', null, 5, -3);
          const s = raw.atlas.stamps;
          process.stdout.write(JSON.stringify({
            ridgeIn: raw.terrain.ridges[0].points[0],
            ridgeOther: raw.terrain.ridges[1].points[0],
            ridgeGlobal: raw.terrain.ridges[2].points[0],
            riverIn: raw.terrain.rivers[0].points[0],
            lakeIn: raw.terrain.lakes[0].polygon[0],
            stampIn: [s[0].x, s[0].y],
            stampOther: [s[1].x, s[1].y],
            stampGlobal: [s[2].x, s[2].y],
            stampAttach: s[3],
            oldStamp: [snap.atlas.stamps[0].x, snap.atlas.stamps[0].y]
          }));
        """)
        self.assertEqual(out["ridgeIn"], [23, 13])
        self.assertEqual(out["ridgeOther"], [70, 15])
        self.assertEqual(out["ridgeGlobal"], [60, 12])
        self.assertEqual(out["riverIn"], [22, 37])
        self.assertEqual(out["lakeIn"], [35, 25])
        self.assertEqual(out["stampIn"], [33, 29])
        self.assertEqual(out["stampOther"], [75, 72])
        self.assertEqual(out["stampGlobal"], [50, 10])
        self.assertEqual(out["stampAttach"], {"asset": "arch_city_wall_01", "attach": "p_city", "w": 5})
        self.assertEqual(out["oldStamp"], [28, 32], "拖拽前快照不被原地修改")

    def test_unbound_terrain_follows_place_hierarchy(self):
        places = [
            place("p_land", "甲大陆", 1),
            place("p_guo", "甲国", 2, "p_land"),
            place("p_lake", "甲湖", 3, "p_guo"),
            place("p_other", "乙国", 2, "p_land"),
            place("p_other_lake", "乙湖", 3, "p_other"),
        ]
        nodes = [node("p_guo", 40, 40, "p_land"), node("p_lake", 45, 45, "p_land"),
                 node("p_other", 80, 80, "p_land"), node("p_other_lake", 85, 85, "p_land")]
        terrain = {
            "ridges": [{"points": [[38, 38], [42, 39]], "name": "甲国北岭"}],
            "lakes": [
                {"polygon": [[43, 45], [47, 44], [48, 48]], "name": "甲湖"},
                {"polygon": [[83, 85], [87, 84], [88, 88]], "name": "乙湖"},
                {"polygon": [[10, 10], [12, 10], [12, 12]], "name": "无名湖"},
            ],
        }
        data = book(places, nodes, terrain=terrain)
        out = self._run(data, """
          api.build();
          const raw = api.layout();
          const bounds = api.blockBounds('p_guo', null);
          api.translateLayout('p_guo', null, 5, -3);
          const ridgeByCountry = raw.terrain.ridges[0].points[0];
          const lakeByCountry = raw.terrain.lakes[0].polygon[0];
          const otherLake = raw.terrain.lakes[1].polygon[0];
          const globalLake = raw.terrain.lakes[2].polygon[0];
          api.translateLayout('p_lake', null, 2, 1);
          process.stdout.write(JSON.stringify({
            bounds, ridgeByCountry, lakeByCountry, otherLake, globalLake,
            lakeByNode: raw.terrain.lakes[0].polygon[0],
            ridgeByNode: raw.terrain.ridges[0].points[0]
          }));
        """)
        self.assertEqual(out["bounds"], {"minX": 38, "minY": 38, "maxX": 48, "maxY": 48})
        self.assertEqual(out["ridgeByCountry"], [43, 35])
        self.assertEqual(out["lakeByCountry"], [48, 42])
        self.assertEqual(out["otherLake"], [83, 85])
        self.assertEqual(out["globalLake"], [10, 10])
        self.assertEqual(out["lakeByNode"], [50, 43])
        self.assertEqual(out["ridgeByNode"], [43, 35], "拖单个湖节点不带动整个国家的山岭")

    def test_bounds_include_block_terrain_and_free_stamps(self):
        places = [place("p_land", "甲大陆", 1), place("p_guo", "甲国", 2, "p_land"),
                  place("p_city", "甲城", 3, "p_guo")]
        nodes = [node("p_guo", 40, 40, "p_land"), node("p_city", 45, 45, "p_land")]
        guo = {"id": "r_guo", "name": "甲国", "shape": "land", "layer": "p_guo",
               "polygon": [[30, 30], [50, 30], [50, 50], [30, 50]]}
        terrain = {"ridges": [{"points": [[18, 12], [25, 13]], "name": "甲国山岭"}]}
        atlas = {"stamps": [{"asset": "terrain_peak_02", "x": 56, "y": 62, "w": 13, "layer": "p_guo"}]}
        data = book(places, nodes, regions=[guo], terrain=terrain, atlas=atlas)
        out = self._run(data, """
          api.build();
          process.stdout.write(JSON.stringify(api.blockBounds('p_guo', null)));
        """)
        self.assertEqual(out, {"minX": 18, "minY": 12, "maxX": 56, "maxY": 62})

    def test_bounds_cover_block_and_bake_writes_resolved_coords(self):
        places = [place("p_land", "甲大陆", 1), place("p_a", "甲城", 3, "p_land")]
        nodes = [node("p_a", 20, 30, "p_land")]
        out = self._run(book(places, nodes, regions=[]), """
          const m = api.build();
          const b = api.blockBounds('p_a', null);
          const before = api.layout().nodes.find(n => n.place === 'p_a');
          const beforeX = before.x, beforeY = before.y;
          const changed = api.bake();
          const after = api.layout().nodes.find(n => n.place === 'p_a');
          process.stdout.write(JSON.stringify({
            bounds: b, changed, beforeX, beforeY, after: [after.x, after.y],
            model: [m.nodes[0].x, m.nodes[0].y]
          }));
        """)
        self.assertEqual(out["bounds"], {"minX": 20, "minY": 30, "maxX": 20, "maxY": 30})
        self.assertEqual(out["after"], out["model"])


if __name__ == "__main__":
    unittest.main()
