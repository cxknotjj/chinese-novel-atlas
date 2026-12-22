"""可变画布（宽画布）：契约、校验、seed / regen 与 viewer 模型按 canvas 宽高工作。"""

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
            outside: api.outside(), layoutOutside: api.layoutOutside(),
            rb: api.regionWorld()
          }));
        """)
        self.assertEqual(out["canvas"], [240, 100])
        self.assertEqual(out["a"]["x"], 180)
        self.assertEqual(out["b"]["x"], 238)
        self.assertFalse(out["outside"])
        self.assertFalse(out["layoutOutside"])
        self.assertEqual(out["rb"]["x1"], 240)
        self.assertEqual(out["rb"]["y1"], 100)
        self.assertGreater(out["rb"]["gx"], 150)


class WideCanvasGenTest(unittest.TestCase):
    def test_seed_places_inside_wide_canvas(self):
        data = wide_book()
        data["map_layout"]["nodes"] = [node("p_land", 120, 50, rank=1)]
        added, skipped = seed_nodes(data, levels=(2, 3))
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
