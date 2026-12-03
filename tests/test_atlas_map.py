"""地图层级审计：区域名、层根 map_layer、单点层。"""

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import atlas_map  # noqa: E402


def P(pid, name, level, parent=None, map_layer=False):
    p = {"id": pid, "name": name, "level": level, "branch": "continent"}
    if parent:
        p["parent"] = parent
    if map_layer:
        p["map_layer"] = True
    return p


def R(rid, name, layer, shape="land"):
    return {"id": rid, "name": name, "shape": shape, "layer": layer,
            "polygon": [[0, 0], [10, 0], [10, 10]]}


def N(place, layer):
    return {"place": place, "x": 5, "y": 5, "layer": layer, "rank": 1}


def layout(regions, nodes):
    return {"mode": "schematic", "canvas": [100, 100],
            "note": "示意坐标，非经纬度", "regions": regions, "nodes": nodes}


class MapLayerAuditTest(unittest.TestCase):
    def test_clean_layers_have_no_warnings(self):
        data = {
            "places": [
                P("p_tiannan", "天南", 1),
                P("p_yueguo", "越国", 2, "p_tiannan", map_layer=True),
                P("p_yuanwuguo", "元武国", 2, "p_tiannan"),
                P("p_luanxinghai", "乱星海", 1),
                P("p_xutian", "虚天殿", 2, "p_luanxinghai", map_layer=True),
            ],
            "map_layout": layout(
                [R("r_yueguo", "越国", "p_yueguo"),
                 R("r_luanxing", "乱星海", "p_luanxinghai", "sea"),
                 R("r_xutian", "虚天殿", "p_xutian", "void")],
                [N("p_yueguo", "p_yueguo"), N("p_yuanwuguo", "p_yueguo"),
                 N("p_luanxinghai", "p_luanxinghai"), N("p_xutian", "p_xutian")]),
        }
        result = atlas_map.audit_data(data, ROOT)
        self.assertEqual(result["errors"], [])
        self.assertEqual(result["warnings"], [])

    def test_layer_hierarchy_warnings(self):
        data = {
            "places": [
                P("p_tiannan", "天南", 1),
                P("p_yueguo", "越国", 2, "p_tiannan"),
                P("p_yuanwuguo", "元武国", 2, "p_tiannan"),
            ],
            "map_layout": layout(
                [R("r_yueguo", "越国大陆", "p_yueguo")],
                [N("p_yueguo", "p_yueguo"), N("p_yuanwuguo", "p_yuanwuguo")]),
        }
        result = atlas_map.audit_data(data, ROOT)
        joined = "\n".join(result["warnings"])
        self.assertIn("区域名应与层根同名", joined)
        self.assertIn("未标 map_layer", joined)
        self.assertIn("只有 1 个节点且没有区域", joined)


if __name__ == "__main__":
    unittest.main()
