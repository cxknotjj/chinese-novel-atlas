"""可变画布（宽画布）：契约、校验、落位 / regen 与 viewer 模型按 canvas 宽高工作。"""

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import _bootstrap  # noqa: E402,F401
import _map_viewer_harness as harness  # noqa: E402
import atlas_map  # noqa: E402
from novel_atlas.map.contracts import canvas_size, canvas_valid, render_markdown  # noqa: E402
from novel_atlas.map.regen import regenerate_map_layout  # noqa: E402
from novel_atlas.map.seed import seed_nodes  # noqa: E402
from novel_atlas.map.skeleton import enumerate_nodes  # noqa: E402

NODE = harness.NODE


def place(pid, name, level, parent=None):
    p = {"id": pid, "name": name, "level": level, "branch": "continent"}
    if parent:
        p["parent"] = parent
    return p


def node(pid, x, y, layer="p_land", rank=2):
    return {"place": pid, "x": x, "y": y, "layer": layer, "rank": rank, "label": True}


def region(rid, name, layer, polygon):
    return {"id": rid, "name": name, "shape": "land", "layer": layer, "polygon": polygon}


def rect(x0, y0, x1, y1):
    return [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]


def wide_book(canvas=(240, 100)):
    places = [
        place("p_land", "甲洲", 1), place("p_guo", "甲国", 2, "p_land"),
        place("p_a", "甲城", 3, "p_guo"), place("p_b", "乙城", 3, "p_guo"),
    ]
    layout = {
        "mode": "schematic", "canvas": list(canvas), "note": "示意坐标，非经纬度",
        "regions": [region("r_land", "甲洲", "p_land", rect(2, 2, canvas[0] - 2, canvas[1] - 2))],
        "nodes": [
            node("p_land", 120, 50, rank=1),
            node("p_guo", 100, 50),
            node("p_a", 180, 40),
            node("p_b", 220, 70),
        ],
        "routes": [], "terrain": {}, "atlas": {},
    }
    return {
        "meta": {"title": "宽画布", "chapters": 100},
        "entities": [], "places": places, "spatial_relations": [], "relations": [],
        "map_layout": layout,
    }


class CanvasContractTest(unittest.TestCase):
    def test_canvas_helpers(self):
        self.assertTrue(canvas_valid([240, 100]))
        self.assertTrue(canvas_valid([100, 100]))
        for bad in ([0, 100], [100], [-5, 100], [100, 5000], "100x100", [True, 100]):
            self.assertFalse(canvas_valid(bad), bad)
        self.assertEqual(canvas_size({"canvas": [240, 100]}), (240.0, 100.0))
        self.assertEqual(canvas_size({}), (100.0, 100.0))
        self.assertIn("`[W,H]` 两个数字", render_markdown())

    def test_audit_wide_canvas_range(self):
        data = wide_book()
        self.assertEqual(atlas_map.audit_data(data, ROOT)["errors"], [])
        data["map_layout"]["nodes"][-1]["x"] = 241
        errs = atlas_map.audit_data(data, ROOT)["errors"]
        self.assertTrue(any("0–W / 0–H" in e for e in errs), errs)
        data["map_layout"]["nodes"][-1]["x"] = 220
        data["map_layout"]["nodes"][-1]["y"] = 101
        errs = atlas_map.audit_data(data, ROOT)["errors"]
        self.assertTrue(any("0–W / 0–H" in e for e in errs), errs)

    def test_audit_rejects_bad_canvas(self):
        data = wide_book(canvas=(0, 100))
        errs = atlas_map.audit_data(data, ROOT)["errors"]
        self.assertTrue(any("map_layout.canvas" in e for e in errs), errs)


@unittest.skipIf(NODE is None, "没有 node：无法执行 viewer 的地图模型")
class WideCanvasModelTest(unittest.TestCase):
    def test_nodes_keep_coords_beyond_100_and_clamp_to_canvas(self):
        data = wide_book()
        data["map_layout"]["nodes"][-1]["x"] = 239  # 靠近 W=240 右边界，应夹到 W-2
        out = harness.run_viewer(data, """
          const m = api.build();
          const by = Object.fromEntries(m.nodes.map(n => [n.id, n]));
          process.stdout.write(JSON.stringify({
            canvas: api.layout().canvas,
            a: by.p_a, b: by.p_b,
            outside: api.outside(), layoutOutside: api.layoutOutside()
          }));
        """)
        self.assertEqual(out["canvas"], [240, 100])
        self.assertEqual(out["a"]["x"], 180)
        self.assertEqual(out["b"]["x"], 238)
        self.assertFalse(out["outside"])
        self.assertFalse(out["layoutOutside"])


class WideCanvasGenTest(unittest.TestCase):
    def test_seed_places_inside_wide_canvas(self):
        data = wide_book()
        layout = data["map_layout"]
        layout["nodes"] = [node("p_land", 120, 50, rank=1)]
        wanted = enumerate_nodes(data["places"], layout["canvas"])
        added, skipped = seed_nodes(layout, data["places"], wanted)
        self.assertFalse(skipped, skipped)
        self.assertEqual({a["place"] for a in added}, {"p_guo", "p_a", "p_b"})
        for a in added:
            self.assertTrue(0 <= a["x"] <= 240 and 0 <= a["y"] <= 100, a)

    def test_regen_keeps_layout_inside_wide_canvas(self):
        data = wide_book()
        layout = data["map_layout"]
        out = regenerate_map_layout(layout, data["places"], seed=7)
        self.assertEqual(out["canvas"], [240, 100])
        xs = [n["x"] for n in out["nodes"]]
        ys = [n["y"] for n in out["nodes"]]
        self.assertTrue(all(0 <= x <= 240 for x in xs), xs)
        self.assertTrue(all(0 <= y <= 100 for y in ys), ys)
        self.assertGreater(max(xs), 100, "宽画布重排应把节点铺到 100 以外")
        for r in out["regions"]:
            for poly in [r.get("polygon")] + [p.get("polygon") for p in r.get("parts") or []]:
                for pt in poly or []:
                    self.assertTrue(0 <= pt[0] <= 240 and 0 <= pt[1] <= 100, (r["id"], pt))


if __name__ == "__main__":
    unittest.main()


class StampWorldSizeTest(unittest.TestCase):
    def test_draw_uses_world_width_times_scale(self):
        """绘制宽度 = 世界宽 × 当前横向缩放，不再按画布宽百分比。"""
        src = (ROOT / "template" / "60-map-surface.js").read_text(encoding="utf-8")
        self.assertIn("const w = wWorld * (mapView.kx || mapView.k || 1);", src)
        self.assertNotIn("wWorld / 100 * rect.width", src)

    @unittest.skipIf(NODE is None, "没有 node：无法执行 viewer 的地图模型")
    def test_footprint_height_scales_with_canvas_aspect(self):
        def fp_h(canvas, w=3):
            data = wide_book(canvas=canvas)
            data["map_layout"]["atlas"] = {"stamps": [{"asset": "arch_city_wall_01", "attach": "p_a", "w": w}]}
            out = harness.run_viewer(data, """
              const m = api.build();
              const n = m.nodes.find(x => x.id === 'p_a');
              process.stdout.write(JSON.stringify(n._fp));
            """)
            return out

        fp100 = fp_h((100, 100))
        self.assertAlmostEqual(fp100["w"], 3 * 1.4 + 0.3, places=2)
        self.assertAlmostEqual(fp100["h"], 3 * 1.4 * 3.03 + 0.9, places=2)
        fp240 = fp_h((240, 100))
        self.assertAlmostEqual(fp240["w"], fp100["w"], places=2, msg="宽画布下世界宽不变")
        self.assertAlmostEqual(fp240["h"], 3 * 1.4 * 3.03 * 100 / 240 + 0.9, places=2)


def _stamp_book(names_a, names_b, canvas=(240, 100)):
    places = [place("p_land", "甲洲", 1), place("p_guo", "甲国", 2, "p_land"),
              place("p_other", "乙洲", 1), place("p_guo2", "乙国", 2, "p_other")]
    nodes = [node("p_guo", 60, 50), node("p_guo2", 180, 50)]
    for i, nm in enumerate(names_a):
        pid = f"p_a{i}"
        places.append(place(pid, nm, 3, "p_guo"))
        nodes.append(node(pid, 40 + i * 4, 30 + (i % 3) * 10))
    for i, nm in enumerate(names_b):
        pid = f"p_b{i}"
        places.append(place(pid, nm, 3, "p_guo2"))
        nodes.append(node(pid, 160 + i * 4, 30 + (i % 3) * 10))
    layout = {
        "mode": "schematic", "canvas": list(canvas), "note": "示意坐标，非经纬度",
        "regions": [region("r_land", "甲洲", "p_land", rect(4, 4, 118, 96))],
        "nodes": nodes, "routes": [], "terrain": {}, "atlas": {"maxPerRegion": 8},
    }
    return {
        "meta": {"title": "素材", "chapters": 100},
        "entities": [], "places": places, "spatial_relations": [], "relations": [],
        "map_layout": layout,
    }


def _poly_area(poly):
    a = 0.0
    for i in range(len(poly)):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % len(poly)]
        a += x1 * y2 - x2 * y1
    return abs(a / 2)


class StampRegenTest(unittest.TestCase):
    def test_regen_counts_auto_stamps_in_l1_weight(self):
        """带自动岛图的 L1 应比同节点数、无配图的 L1 分到更大的区块。"""
        data = _stamp_book(["甲岛", "乙岛", "丙岛", "丁岛", "戊岛"], ["甲山", "乙山", "丙山", "丁山", "戊山"])
        out = regenerate_map_layout(data["map_layout"], data["places"], seed=7)
        regs = {r["id"]: r for r in out["regions"]}
        a_land = _poly_area(regs["r_land"]["polygon"])
        a_other = _poly_area(regs["r_other"]["polygon"])
        self.assertGreater(a_land, a_other * 1.2, f"带自动配图的 L1 应更大：{a_land:.0f} vs {a_other:.0f}")

    def test_regen_places_stamps_without_box_overlap(self):
        """自动岛图按外框盒排点：重排后素材外框互不重叠。"""
        from novel_atlas.map.derived import resolve_nodes
        data = _stamp_book(["甲岛", "乙岛", "丙岛", "丁岛", "戊岛", "己岛", "庚岛", "辛岛"],
                           ["甲山", "乙山", "丙山", "丁山", "戊山"])
        out = regenerate_map_layout(data["map_layout"], data["places"], seed=7)
        nodes = [n for n in resolve_nodes({"places": data["places"], "map_layout": out})[0]
                 if n.get("fp")]
        boxes = []
        for n in nodes:
            w, h = n["fp"]["w"], n["fp"]["h"]
            cx, cy = n["x"], n["y"] - h * 0.28
            boxes.append((n["name"], cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2))
        hits = []
        for i in range(len(boxes)):
            for j in range(i + 1, len(boxes)):
                a, b = boxes[i], boxes[j]
                if not (a[3] < b[1] or a[1] > b[3] or a[4] < b[2] or a[2] > b[4]):
                    hits.append((a[0], b[0]))
        self.assertGreaterEqual(len(boxes), 8)
        self.assertEqual(hits, [], f"素材外框仍重叠：{hits}")


class L2ReserveTest(unittest.TestCase):
    """B：regen 给 L2 预留的半径按子树节点数 + stamp 外框面积估算，纵横比按画布折算。"""

    def test_region_places_radius_formula(self):
        from novel_atlas.map.regen import _region_places
        places = [place("p_land", "甲洲", 1), place("p_fudi", "甲福地", 2, "p_land"),
                  place("p_a", "甲城", 3, "p_fudi"), place("p_b", "乙城", 3, "p_fudi"),
                  place("p_c", "丙城", 3, "p_fudi")]
        by_id = {p["id"]: p for p in places}
        nodes = [node("p_fudi", 50, 50), node("p_a", 45, 50), node("p_b", 55, 50), node("p_c", 50, 55)]
        base = _region_places(nodes, by_id, {})["p_fudi"]["radius"]
        self.assertAlmostEqual(base, 1.8 + 0.8 * 2, places=3, msg="4 个节点、无 stamp：1.8+0.8×2")
        fps = {n["place"]: (10.0, 10.0) for n in nodes}  # 4 × 100 = 400 → √400 = 20
        big = _region_places(nodes, by_id, fps)["p_fudi"]["radius"]
        self.assertAlmostEqual(big, min(8.0, 1.8 + 1.6 + 0.35 * 20), places=3)
        self.assertEqual(big, 8.0, "上限 8.0")

    def test_leaf_l2_reserved_in_region_places_and_exclusions(self):
        from novel_atlas.map.regen import _emit_region_exclusions, _region_places
        places = [place("p_land", "甲洲", 1),
                  place("p_leaf", "孤城", 2, "p_land"),
                  place("p_fudi", "甲福地", 2, "p_land"), place("p_a", "甲镇", 3, "p_fudi")]
        by_id = {p["id"]: p for p in places}
        nodes = [node("p_leaf", 20, 20), node("p_fudi", 60, 60), node("p_a", 62, 60)]
        rp = _region_places(nodes, by_id, {})
        self.assertIn("p_leaf", rp, "regen 排点预留也要覆盖无子地点的叶子 L2")
        self.assertAlmostEqual(rp["p_leaf"]["radius"], 1.8 + 0.8, places=3)
        placed = {"p_leaf": (20.0, 20.0), "p_fudi": (60.0, 60.0), "p_a": (62.0, 60.0)}
        ctx = {"region_places": rp, "excluded": set(), "placed": placed, "padding": 0.8, "W": 100.0}
        avoid = []
        _emit_region_exclusions(ctx, avoid)
        self.assertTrue(any(abs(kx - 20.0) < 1e-6 and abs(ky - 20.0) < 1e-6 and rx > 0 and ry > 0
                            for kx, ky, rx, ry in avoid),
                       f"叶子 L2 周围应生成排点避让椭圆安全区，实际 avoid={avoid}")

    def test_region_area_aspect_scales_with_canvas_width(self):
        from novel_atlas.map.regen import _subtree_region_area
        by_id = {"p_land": {"id": "p_land", "parent": None}, "p_fudi": {"id": "p_fudi", "parent": "p_land"}}
        info = {"landmarks": [], "radius": 4.0}
        ctx100 = {"region_places": {"p_fudi": info}, "W": 100.0}
        ctx240 = {"region_places": {"p_fudi": info}, "W": 240.0}
        a100 = _subtree_region_area("p_land", ctx100, by_id)
        a240 = _subtree_region_area("p_land", ctx240, by_id)
        self.assertGreater(a100, a240, "宽画布纵向倍率 max(1, 3×100/W) 变小，预留面积随之变小")
        import math
        self.assertAlmostEqual(a100, math.pi * 6.6 * (4.8 * 3 + 1.8), places=2)
        self.assertAlmostEqual(a240, math.pi * 6.6 * (4.8 * 1.25 + 1.8), places=2)

    def test_contract_no_longer_has_region_radius(self):
        from novel_atlas.map.contracts import render_markdown
        self.assertNotIn("regionRadius", render_markdown())
