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
        # 区域入口节点不能只跳过标签、却继续画 marker（gone = 只进局部图的嵌套 L3，同样不上主图）
        self.assertIn("if (n.unknown || hideMarker(n) || regionLayerIds.has(n.id) || gone(n))", scene)
        self.assertIn("!regionLayerIds.has(n.id)", scene)
        self.assertIn("区域层节点已由区域面承载", scene)

    def test_region_label_uses_single_fixed_anchor(self):
        """区域名只保留一个固定锚点，不因避让或缩放换位置。

        L1 有 label_at 就用 label_at，其余取面的视觉中心；不再有「上沿/下沿/左右」
        备用位。固定位和其他文字冲突时隐藏，而不是让名字在地图上跳来跳去。
        """
        scene = read_viewer()
        self.assertIn("const poly = (r.polygon || []).map(atlasWorldScreen)", scene)
        self.assertIn("atlas2dRegionLabelPoint(r.polygon)", scene)
        self.assertIn("const center = (lv === 1 && r.label_at) ? null : atlas2dRegionLabelPoint(r.polygon)", scene)
        self.assertIn("atlasWorldScreen(center)", scene)
        self.assertIn("group: r.id, fixed: true", scene)
        # 旧的多候选位必须彻底移除，避免回归成「跑来跑去」
        self.assertNotIn("const outsideY = maxY + h / 2 + gap", scene)
        self.assertNotIn("variants.push", scene)
        # 地点名同样只有一个固定位：建筑/标记底边下方，冲突则隐藏
        self.assertIn("const ly = bottom - 1 + font * 0.55", scene)
        self.assertNotIn("up: true", scene)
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

    def test_political_label_centered_with_vertical_fallback(self):
        """势力名默认取多边形中心；中心被地点名占住时只沿中轴线上下让位。"""
        model = read_viewer()
        self.assertIn("function politicalLabelAnchor", model)
        self.assertIn("politicalLabelAnchor(polygon, name, regions, visibleNodes)", model)
        self.assertIn("for (const dy of [0, -4.5, 4.5, -9, 9, -13.5, 13.5])", model)
        self.assertIn("if (!clash(base[0], y)) return [base[0], y]", model)

    def test_region_label_uses_exact_place_name(self):
        scene = read_viewer()
        # 一级地区名取 layer 指向地点的原名，不能派生「某国大陆」或截掉括号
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
