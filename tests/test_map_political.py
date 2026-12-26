"""势力面几何（仅包成员子树、非成员排斥单环凹轮廓、label_at）与势力超簇重排测试。"""

import math
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import _bootstrap  # noqa: E402,F401
import atlas_map  # noqa: E402
from novel_atlas.map.common import point_in_poly  # noqa: E402
from novel_atlas.map.political import (  # noqa: E402
    generate_political_shape, member_subtree_ids, political_region_polys, political_targets)
from novel_atlas.map.regen import regenerate_map_layout  # noqa: E402


def place(pid, name, level, parent=None):
    p = {"id": pid, "name": name, "level": level, "branch": "continent"}
    if parent:
        p["parent"] = parent
    return p


def node(pid, x, y, layer, rank=2, label=True):
    return {"place": pid, "x": x, "y": y, "layer": layer, "rank": rank, "label": label}


def rect(x0, y0, x1, y1):
    return [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]


def _orient(a, b, c):
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def _seg_cross(a, b, c, d):
    o1, o2 = _orient(a, b, c), _orient(a, b, d)
    o3, o4 = _orient(c, d, a), _orient(c, d, b)
    return (o1 * o2 < -1e-9) and (o3 * o4 < -1e-9)


def assert_simple_polygon(test, poly):
    n = len(poly)
    for i in range(n):
        a, b = poly[i], poly[(i + 1) % n]
        test.assertGreater(math.hypot(b[0] - a[0], b[1] - a[1]), 1e-4, "存在重合相邻顶点")
        for j in range(i + 2, n):
            if i == 0 and j == n - 1:
                continue
            test.assertFalse(_seg_cross(a, b, poly[j], poly[(j + 1) % n]),
                             f"多边形自交：边 {i} 与边 {j}")


class PoliticalTargetsTest(unittest.TestCase):
    def test_subtree_ids_and_target_levels_exclude_ancestor_l2_from_hard(self):
        places = [
            place("p_land", "甲洲", 1),
            place("p_prov", "丙州", 2, "p_land"),          # 成员的行政祖先 L2，未列入 places
            place("p_sect", "甲宗山", 3, "p_prov"),        # places 列出
            place("p_hall", "甲殿", 4, "p_sect"),          # 行政子树后代
            place("p_sibling", "丙城", 3, "p_prov"),       # 非子树 L3：软避
            place("p_far_l2", "乙国", 2, "p_land"),        # 外部非下属 L2：硬排斥
            place("p_far_l3", "乙国城", 3, "p_far_l2"),
        ]
        by_id = {p["id"]: p for p in places}
        nodes = [
            node("p_prov", 50, 50, "p_land"),
            node("p_sect", 47, 51, "p_land"),
            node("p_hall", 53, 49, "p_land"),
            node("p_sibling", 55, 56, "p_land"),
            node("p_far_l2", 40, 50, "p_land"),
            node("p_far_l3", 39, 48, "p_land"),
        ]
        sub = member_subtree_ids(["p_sect"], by_id)
        self.assertEqual(sub, {"p_sect", "p_hall"})
        self.assertNotIn("p_prov", sub)

        pr = {"places": ["p_sect"]}
        member_pts, hard_pts, soft_pts = political_targets(pr, nodes, by_id)
        self.assertEqual(set(member_pts), {(47, 51), (53, 49)})
        self.assertIn((40, 50), hard_pts, "外部非下属 L2 节点必须硬排斥")
        self.assertNotIn((40, 50), soft_pts)
        self.assertNotIn((50, 50), hard_pts, "行政祖先 L2 节点不做硬排斥")
        self.assertNotIn((50, 50), member_pts)
        self.assertIn((55, 56), soft_pts, "非下属 L3 节点只做软避")
        self.assertNotIn((39, 48), hard_pts + soft_pts, "外部 L2 的子树 L3 只随外部 L2 处理或软避，不重复进硬目标")


class PoliticalShapeTest(unittest.TestCase):
    def test_ring_of_members_wraps_hard_point_via_bay_without_hole(self):
        # 成员围成一圈，硬排斥 L2 节点在圆心：单环不支持 hole，必须开湾道且全包成员
        cx, cy = 60.0, 50.0
        member_pts = [(cx + 10 * math.cos(math.tau * i / 8),
                       cy + 10 * math.sin(math.tau * i / 8)) for i in range(8)]
        hard_pts = [(cx, cy)]
        out = generate_political_shape(member_pts, hard_pts=hard_pts,
                                       contain_poly=rect(20, 10, 100, 90),
                                       seed_key="ring", canvas_w=160, canvas_h=100)
        self.assertIsNotNone(out)
        poly = out["polygon"]
        self.assertEqual(len(poly), 180)
        self.assertEqual(len({tuple(p) for p in poly}), 180, "180 个互不相同的顶点")
        for x, y in poly:
            self.assertTrue(0 <= x <= 160 and 0 <= y <= 100)
            self.assertTrue(point_in_poly(x, y, rect(20, 10, 100, 90)) or (20 <= x <= 100 and 10 <= y <= 90))
        assert_simple_polygon(self, poly)
        for m in member_pts:
            self.assertTrue(point_in_poly(m[0], m[1], poly), f"成员点 {m} 必须在势力面内")
        self.assertFalse(point_in_poly(cx, cy, poly), "圆心硬排斥 L2 节点不能被单环填孔包进来")
        self.assertTrue(point_in_poly(out["label_at"][0], out["label_at"][1], poly))
        self.assertEqual(out, generate_political_shape(
            member_pts, hard_pts=hard_pts, contain_poly=rect(20, 10, 100, 90),
            seed_key="ring", canvas_w=160, canvas_h=100), "同种子可复现")

    def test_bay_bends_around_hard_point_between_separated_clusters(self):
        # 左右两簇成员中间夹一个非下属 L2 国家：硬排斥在缝隙处，不许为了连成凸包把它圈进来
        left = [(30, 40), (33, 44), (29, 47), (34, 38)]
        right = [(70, 42), (74, 45), (71, 48), (75, 39)]
        hard_mid = (51.0, 43.0)
        out = generate_political_shape(left + right, hard_pts=[hard_mid],
                                       seed_key="two-clusters", canvas_w=120, canvas_h=100)
        poly = out["polygon"]
        self.assertEqual(len(poly), 180)
        assert_simple_polygon(self, poly)
        for m in left + right:
            self.assertTrue(point_in_poly(m[0], m[1], poly), f"成员 {m} 应在内")
        self.assertFalse(point_in_poly(*hard_mid, poly), "中间非下属 L2 不能被包进")
        self.assertTrue(point_in_poly(*out["label_at"], poly))


class PoliticalRegenIntegrationTest(unittest.TestCase):
    def _layout_with_pr(self):
        places = [
            place("p_land", "甲洲", 1),
            place("p_anc", "宿主州", 2, "p_land"),
            place("p_m1", "甲城", 3, "p_anc"),
            place("p_m2", "甲寨", 4, "p_m1"),
            place("p_m3", "乙城", 2, "p_land"),   # 无子 L2 叶子成员
            place("p_foreign", "外国", 2, "p_land"),  # 外部非下属 L2 国家
            place("p_fcity", "外城", 3, "p_foreign"),
        ]
        layout = {
            "mode": "schematic", "canvas": [160, 100], "note": "示意坐标，非经纬度",
            "regions": [
                {"id": "r_land", "name": "甲洲", "shape": "land", "layer": "p_land",
                 "polygon": rect(4, 4, 156, 96)},
                {"id": "r_anc", "name": "宿主州", "shape": "land", "layer": "p_anc",
                 "polygon": rect(20, 20, 80, 80)},
            ],
            "nodes": [
                node("p_anc", 45, 45, "p_land"),
                node("p_m1", 42, 42, "p_land"),
                node("p_m2", 48, 48, "p_land"),
                node("p_m3", 120, 60, "p_land"),
                node("p_foreign", 86, 46, "p_land"),
                node("p_fcity", 88, 48, "p_land"),
            ],
            "political_regions": [{
                "id": "pr_a", "org": "e_org", "name": "甲盟", "layer": "p_land",
                "places": ["p_m1", "p_m3"], "color": "#888888", "opacity": 0.2,
            }],
        }
        return places, layout

    def test_regen_uses_node_centers_only_and_excludes_external_l2(self):
        places, layout = self._layout_with_pr()
        out = regenerate_map_layout(layout, places, seed="pol-case", asset_types={})
        pr = out["political_regions"][0]
        poly = pr["polygon"]
        self.assertEqual(len(poly), 180)
        self.assertNotIn("parts", pr)
        assert_simple_polygon(self, poly)
        by_place = {n["place"]: n for n in out["nodes"]}
        # 取点为 places + 行政子树中主图可见的成员节点：p_m1（L3 根）、p_m3（L2）必须在；
        # p_m2 是嵌套 L4，主图隐藏，不再撑势力面轮廓
        for pid in ("p_m1", "p_m3"):
            n = by_place[pid]
            self.assertTrue(point_in_poly(n["x"], n["y"], poly), f"{pid} 应在势力面内")
        # 外部非下属 L2 国家节点 p_foreign 不得在势力面内
        nf = by_place["p_foreign"]
        self.assertFalse(point_in_poly(nf["x"], nf["y"], poly), "外部 L2 国家不能被包进势力面")
        self.assertTrue(point_in_poly(*pr["label_at"], poly))

        # 同种子可复现
        out2 = regenerate_map_layout(layout, places, seed="pol-case", asset_types={})
        self.assertEqual(out["political_regions"], out2["political_regions"])

    def test_faction_leaves_cluster_together_apart_from_nonmember_leaves(self):
        places = [place("p_land", "甲洲", 1), place("p_m1", "成员甲", 2, "p_land"),
                  place("p_m2", "成员乙", 2, "p_land")]
        nodes = [node("p_m1", 30, 30, "p_land"), node("p_m2", 60, 30, "p_land")]
        # 放 8 个无子外部 L2 叶子，公共 leaves 池里会把它们和成员叶子混撒
        for i in range(8):
            pid = f"p_n{i}"
            places.append(place(pid, f"外国{i}", 2, "p_land"))
            nodes.append(node(pid, 20 + i * 10, 70, "p_land"))
        layout = {
            "mode": "schematic", "canvas": [160, 100], "note": "示意坐标，非经纬度",
            "regions": [{"id": "r_land", "name": "甲洲", "shape": "land", "layer": "p_land"}],
            "nodes": nodes,
            "political_regions": [{"id": "pr_m", "org": "e_org", "name": "甲盟",
                                   "layer": "p_land", "places": ["p_m1", "p_m2"]}],
        }
        out = regenerate_map_layout(layout, places, seed="cluster-seed", asset_types={})
        pos = {n["place"]: (n["x"], n["y"]) for n in out["nodes"]}
        d_mm = math.hypot(pos["p_m1"][0] - pos["p_m2"][0], pos["p_m1"][1] - pos["p_m2"][1])
        d_mn = min(math.hypot(pos[m][0] - pos[f"p_n{i}"][0], pos[m][1] - pos[f"p_n{i}"][1])
                   for m in ("p_m1", "p_m2") for i in range(8))
        self.assertLess(d_mm, d_mn, f"同势力两个叶子应彼此比离外部叶子更近：d_mm={d_mm:.2f}, d_mn={d_mn:.2f}")

        data = {"meta": {"title": "测试", "chapters": 1},
                "entities": [{"id": "e_org", "name": "甲盟", "type": "org"}],
                "places": places, "relations": [], "spatial_relations": [], "map_layout": out}
        report = atlas_map.audit_data(data, ROOT)
        self.assertEqual(report["errors"], [], report["errors"])

    def test_no_political_regions_keeps_layout_identical_to_baseline(self):
        places = [place("p_land", "甲洲", 1), place("p_a", "甲城", 2, "p_land"),
                  place("p_b", "乙城", 2, "p_land")]
        base_layout = {
            "mode": "schematic", "canvas": [160, 100], "note": "示意坐标，非经纬度",
            "regions": [{"id": "r_land", "name": "甲洲", "shape": "land", "layer": "p_land"}],
            "nodes": [node("p_a", 30, 30, "p_land"), node("p_b", 80, 60, "p_land")],
        }
        a = regenerate_map_layout(base_layout, places, seed="same", asset_types={})
        b = regenerate_map_layout(dict(base_layout, political_regions=[]), places,
                                  seed="same", asset_types={})
        self.assertEqual(a["nodes"], b["nodes"], "无政治成员时节点重排结果必须与旧路径一致")
        self.assertEqual(a["regions"], b["regions"])


class PoliticalRegionBlockMergeTest(unittest.TestCase):
    def test_political_region_polys_includes_member_blocks_not_ancestor_or_external_in_member(self):
        places = [
            place("p_land", "甲洲", 1),
            place("p_prov", "宿主州", 2, "p_land"),
            place("p_leaf", "叶国", 2, "p_prov"),       # 无自己区块的列出成员叶子
            place("p_g1", "甲国", 2, "p_land"),
            place("p_g1c", "甲城", 3, "p_g1"),
            place("p_g2", "乙国", 2, "p_land"),         # 外部非下属 L2 国家
        ]
        by_id = {p["id"]: p for p in places}
        regions = [
            {"id": "r_land", "name": "甲洲", "layer": "p_land", "polygon": rect(0, 0, 160, 100)},
            {"id": "r_prov", "name": "宿主州", "layer": "p_prov", "polygon": rect(10, 10, 40, 40)},
            {"id": "r_g1", "name": "甲国", "layer": "p_g1", "polygon": rect(60, 20, 85, 45)},
            {"id": "r_g2", "name": "乙国", "layer": "p_g2", "polygon": rect(110, 20, 140, 45)},
        ]
        pr = {"places": ["p_g1", "p_leaf"]}
        m_polys, h_polys = political_region_polys(pr, regions, places, by_id)
        self.assertEqual(m_polys, [rect(60, 20, 85, 45)], "成员国家区块整体并入成员区块列表")
        self.assertIn(rect(110, 20, 140, 45), h_polys, "外部非下属国家区块进入走廊避让列表")
        self.assertNotIn(rect(10, 10, 40, 40), h_polys, "成员的祖先宿主区块不进入外部硬避让")
        self.assertNotIn(rect(10, 10, 40, 40), m_polys, "祖先宿主区块不整块并入势力面")

    def test_generate_unions_member_blocks_and_routes_around_external_block(self):
        left_block = rect(20, 40, 40, 60)
        right_block = rect(70, 40, 90, 60)
        between_block = rect(48, 36, 62, 64)  # 外部区块横在两块成员区块正中间
        member_pts = [(30.0, 50.0), (80.0, 50.0), (92.0, 62.0)]  # 最后一个是没有自己区块的成员点
        out = generate_political_shape(
            member_pts, hard_pts=[(55.0, 50.0)], member_regions=[left_block, right_block],
            hard_regions=[between_block], contain_poly=rect(10, 20, 110, 90),
            seed_key="merge-blocks", n_out=180, canvas_w=120, canvas_h=100)
        self.assertIsNotNone(out)
        poly = out["polygon"]
        self.assertEqual(len(poly), 180)
        assert_simple_polygon(self, poly)
        for m in member_pts:
            self.assertTrue(point_in_poly(m[0], m[1], poly), f"成员点 {m} 应在内")
        # 两块成员区块的内部采样点必须全部在势力面内（证明整块并入，不是只碰边）
        for bx0 in (20, 70):
            for i in range(1, 8):
                for j in range(1, 8):
                    px = bx0 + 20.0 * i / 8
                    py = 40.0 + 20.0 * j / 8
                    self.assertTrue(point_in_poly(px, py, poly), f"成员区块内点 ({px:.1f},{py:.1f}) 应在内")
        # 外部区块中心（夹在两块成员区块之间）不得被走廊包进来
        self.assertFalse(point_in_poly(55.0, 50.0, poly), "夹在成员区块之间的外部区块中心不能被包进")
        self.assertTrue(point_in_poly(*out["label_at"], poly))

    def test_generate_respects_contain_poly_boundary(self):
        member_block = rect(30, 35, 50, 55)
        out = generate_political_shape(
            [(40.0, 45.0)], member_regions=[member_block], hard_pts=[(65.0, 45.0)],
            contain_poly=rect(20, 25, 70, 65), seed_key="contain-check", n_out=180,
            canvas_w=120, canvas_h=100)
        self.assertIsNotNone(out)
        assert_simple_polygon(self, out["polygon"])
        for x, y in out["polygon"]:
            self.assertTrue(20.0 - 1e-6 <= x <= 70.0 + 1e-6, f"顶点 x={x} 越出承载区块")
            self.assertTrue(25.0 - 1e-6 <= y <= 65.0 + 1e-6, f"顶点 y={y} 越出承载区块")

    def test_regen_merges_actual_regenerated_member_region_polygons(self):
        places = [
            place("p_land", "甲洲", 1),
            place("p_g1", "甲国", 2, "p_land"),
            place("p_g1c", "甲城", 3, "p_g1"),
            place("p_g2", "乙国", 2, "p_land"),
            place("p_g2c", "乙城", 3, "p_g2"),
        ]
        layout = {
            "mode": "schematic", "canvas": [160, 100], "note": "示意坐标，非经纬度",
            "regions": [
                {"id": "r_land", "name": "甲洲", "shape": "land", "layer": "p_land",
                 "polygon": rect(4, 4, 156, 96)},
                {"id": "r_g1", "name": "甲国", "shape": "land", "layer": "p_g1",
                 "polygon": rect(15, 20, 45, 50)},
                {"id": "r_g2", "name": "乙国", "shape": "land", "layer": "p_g2",
                 "polygon": rect(105, 20, 135, 50)},
            ],
            "nodes": [
                node("p_g1", 30, 35, "p_land"), node("p_g1c", 33, 38, "p_land"),
                node("p_g2", 120, 35, "p_land"), node("p_g2c", 123, 38, "p_land"),
            ],
            "political_regions": [{"id": "pr_1", "org": "e_org", "name": "甲盟",
                                   "layer": "p_land", "places": ["p_g1"]}],
        }
        out = regenerate_map_layout(layout, places, seed="merge-e2e", asset_types={})
        pr = out["political_regions"][0]
        poly = pr["polygon"]
        assert_simple_polygon(self, poly)
        reg_g1 = next(r for r in out["regions"] if r.get("layer") == "p_g1")
        # 重生成后甲国区块多边形内部代表点（质心朝各方向内缩一半的位置）必须都在势力面内
        from novel_atlas.map.common import poly_centroid
        cx, cy = poly_centroid(reg_g1["polygon"])
        self.assertTrue(point_in_poly(cx, cy, poly))
        for i in range(0, len(reg_g1["polygon"]), 12):
            vx, vy = reg_g1["polygon"][i]
            ix, iy = cx + (vx - cx) * 0.55, cy + (vy - cy) * 0.55
            self.assertTrue(point_in_poly(ix, iy, poly), f"甲国区块内部点 ({ix:.1f},{iy:.1f}) 应被势力面包裹")
        ng2 = next(n for n in out["nodes"] if n["place"] == "p_g2")
        self.assertFalse(point_in_poly(ng2["x"], ng2["y"], poly), "外部乙国节点不能被包进")


if __name__ == "__main__":
    unittest.main()


class PoliticalVisibleMembersTest(unittest.TestCase):
    def test_political_targets_visible_ids_filters_only_member_points(self):
        places = [
            place("p_land", "甲洲", 1),
            place("p_prov", "丙州", 2, "p_land"),
            place("p_sect", "甲宗山", 3, "p_prov"),
            place("p_hall", "甲殿", 4, "p_sect"),
            place("p_sibling", "丙城", 3, "p_prov"),
            place("p_far", "乙国", 2, "p_land"),
        ]
        by_id = {p["id"]: p for p in places}
        nodes = [
            node("p_sect", 47, 51, "p_land"),
            node("p_hall", 53, 49, "p_land"),
            node("p_sibling", 55, 56, "p_land"),
            node("p_far", 40, 50, "p_land"),
        ]
        pr = {"places": ["p_sect"]}
        member_pts, hard_pts, soft_pts = political_targets(
            pr, nodes, by_id, visible_ids={"p_sect"})
        self.assertEqual(set(member_pts), {(47, 51)}, "主图隐藏的 L4 成员点不得进入 member_pts")
        self.assertIn((40, 50), hard_pts, "外部非下属 L2 仍硬排斥")
        self.assertIn((55, 56), soft_pts, "非下属 L3 仍软避让")
        self.assertNotIn((53, 49), soft_pts, "隐藏成员点是成员子树成员，不转成软避点")
        old_member, _, _ = political_targets(pr, nodes, by_id)
        self.assertEqual(set(old_member), {(47, 51), (53, 49)}, "不传 visible_ids 保持全子树取点")

    def test_derived_main_hidden_aligns_with_frontend_for_l4(self):
        from novel_atlas.map.derived import resolve_nodes
        places = [
            place("p_land", "甲洲", 1),
            place("p_prov", "丙州", 2, "p_land"),
            place("p_sect", "甲宗山", 3, "p_prov"),        # L3 根：主图可见
            place("p_hall", "甲殿", 4, "p_sect"),          # 嵌套 L4：主图隐藏
            place("p_forced", "甲楼", 4, "p_sect"),        # attrs.mainStamp 强制上主图
            place("p_sibling", "丙城", 3, "p_sect"),       # 嵌套 L3：主图隐藏
        ]
        places[4]["attrs"] = {"mainStamp": True}
        layout = {
            "mode": "schematic", "canvas": [160, 100], "note": "示意坐标，非经纬度",
            "nodes": [
                node("p_prov", 50, 50, "p_land"), node("p_sect", 45, 45, "p_land"),
                node("p_hall", 47, 47, "p_land"), node("p_forced", 43, 47, "p_land"),
                node("p_sibling", 55, 55, "p_land"),
            ],
        }
        nodes, _, _, _ = resolve_nodes({"places": places, "map_layout": layout}, asset_types={})
        hidden = {n["id"]: n["main_hidden"] for n in nodes}
        self.assertFalse(hidden["p_sect"], "L3 根可见")
        self.assertTrue(hidden["p_hall"], "嵌套 L4 在主图隐藏（与前端 level >= 3 对齐）")
        self.assertFalse(hidden["p_forced"], "attrs.mainStamp 强制上主图")
        self.assertTrue(hidden["p_sibling"], "嵌套 L3 隐藏")
        all_layout = dict(layout, atlas={"stampPolicy": "all"})
        nodes_all, _, _, _ = resolve_nodes({"places": places, "map_layout": all_layout}, asset_types={})
        self.assertFalse(any(n["main_hidden"] for n in nodes_all), "stampPolicy=all 下全部可见")

    def _hidden_only_layout(self):
        places = [
            place("p_land", "甲洲", 1),
            place("p_prov", "丙州", 2, "p_land"),
            place("p_sect", "甲宗山", 3, "p_prov"),
            place("p_hall", "甲殿", 4, "p_sect"),   # 唯一列出的成员是嵌套 L4，默认主图隐藏
        ]
        layout = {
            "mode": "schematic", "canvas": [160, 100], "note": "示意坐标，非经纬度",
            "regions": [
                {"id": "r_land", "name": "甲洲", "shape": "land", "layer": "p_land",
                 "polygon": rect(4, 4, 156, 96)},
                {"id": "r_prov", "name": "丙州", "shape": "land", "layer": "p_prov",
                 "polygon": rect(20, 20, 80, 80)},
            ],
            "nodes": [
                node("p_prov", 50, 50, "p_land"), node("p_sect", 45, 45, "p_land"),
                node("p_hall", 47, 47, "p_land"),
            ],
            "political_regions": [{"id": "pr_h", "org": "e_org", "name": "甲盟",
                                   "layer": "p_land", "places": ["p_hall"]}],
        }
        return places, layout

    def test_regen_skips_political_shape_when_members_hidden_but_respects_policy(self):
        places, layout = self._hidden_only_layout()
        out = regenerate_map_layout(layout, places, seed="vis-seed", asset_types={})
        pr = out["political_regions"][0]
        self.assertNotIn("polygon", pr, "唯一成员是主图隐藏的嵌套 L4 时不生成势力面")
        all_layout = dict(layout, atlas={"stampPolicy": "all"})
        out_all = regenerate_map_layout(all_layout, places, seed="vis-seed", asset_types={})
        pr_all = out_all["political_regions"][0]
        self.assertIn("polygon", pr_all, "stampPolicy=all 下成员可见，应生成势力面")
        n_hall = next(n for n in out_all["nodes"] if n["place"] == "p_hall")
        self.assertTrue(point_in_poly(n_hall["x"], n_hall["y"], pr_all["polygon"]))
        assert_simple_polygon(self, pr_all["polygon"])

    def test_regen_counts_forced_main_stamp_member_as_visible(self):
        places, layout = self._hidden_only_layout()
        places[3]["attrs"] = {"mainStamp": True}
        out = regenerate_map_layout(layout, places, seed="vis-seed", asset_types={})
        pr = out["political_regions"][0]
        self.assertIn("polygon", pr, "attrs.mainStamp 强制的 L4 成员在主图可见，应生成势力面")
        n_hall = next(n for n in out["nodes"] if n["place"] == "p_hall")
        self.assertTrue(point_in_poly(n_hall["x"], n_hall["y"], pr["polygon"]))
