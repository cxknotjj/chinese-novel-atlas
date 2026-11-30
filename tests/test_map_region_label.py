"""地图区域表达回归护栏：一级地区由区域面承载、区域名取面心；二级贴底并避让建筑。"""

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VIEWER = ROOT / "template"


def read_viewer():
    return "\n\n".join(p.read_text(encoding="utf-8")
                        for p in sorted(VIEWER.glob("*.js")))


class MapRegionExpressionContractTest(unittest.TestCase):
    def test_region_layer_nodes_are_not_drawn_as_points(self):
        scene = read_viewer()
        # 区域入口节点不能只跳过标签、却继续画 marker
        self.assertIn("if (n.unknown || hideMarker(n) || regionLayerIds.has(n.id))", scene)
        self.assertIn("!regionLayerIds.has(n.id)", scene)
        self.assertIn("区域层节点已由区域面承载", scene)

    def test_l1_label_is_centered_and_l2_falls_back_to_bottom(self):
        """一级地区名必须落在面的视觉中心，二级才贴底边。

        之前派生出来的 L1（人界 / 天南）没有手写 label_at，回退成底边中点，
        同一层里乱星海居中、另外两个贴底，看起来就不整齐。
        """
        scene = read_viewer()
        self.assertIn("const poly = (r.polygon || []).map(atlasWorldScreen)", scene)
        # L1：有 label_at 用 fixed 锚点；没有则取面心，同样 fixed
        self.assertIn("atlas2dRegionLabelPoint(r.polygon)", scene)
        self.assertIn("const pt = c ? atlasWorldScreen(c) : null", scene)
        # L2：保留贴底 + 避让
        self.assertIn("maxY - h / 2 - gap", scene)
        self.assertIn("const outsideY = maxY + h / 2 + gap", scene)
        self.assertIn("keptGroups", scene)
        # 面心算法：包围盒中心优先，凹形退回质心
        model = read_viewer()
        self.assertIn("function atlas2dRegionLabelPoint", model)
        self.assertIn("atlas2dPolyContains(bb, poly)", model)
        # 区域名必须按实测宽度居中绘制
        overlays = read_viewer()
        self.assertIn("function drawAtlasRegionLabel", overlays)
        self.assertIn("box.x + box.w / 2 - textW / 2", overlays)
        self.assertIn("ctx.textAlign = 'left'", overlays)

    def test_region_label_uses_exact_place_name(self):
        scene = read_viewer()
        # 一级地区名取 layer 指向地点的原名，不能派生「越国大陆」或截掉括号
        self.assertIn("nodesById.get(r.layer)", scene)
        self.assertIn("regionPlace && regionPlace.name", scene)
        self.assertNotIn("replace(/[（(].*$/, '')", scene)

    def test_node_label_is_centered_under_marker(self):
        overlays = read_viewer()
        self.assertIn("ctx.translate(cx - size / 2, cy - size / 2)", overlays)
        self.assertIn("textW = ctx.measureText(cand.text).width", overlays)
        self.assertIn("const textX = cand.x - textW / 2", overlays)
        self.assertIn("ctx.textAlign = 'left'", overlays)

    def test_architecture_stamps_are_label_obstacles(self):
        surface = read_viewer()
        scene = read_viewer()
        self.assertIn("architecture: asset.type === 'architecture'", surface)
        self.assertIn("const stampBoxes = stampResult.boxes || []", scene)
        self.assertIn("obstacles = reserved.concat", scene)


if __name__ == "__main__":
    unittest.main()
