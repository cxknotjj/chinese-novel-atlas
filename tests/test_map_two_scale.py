"""2D 地图双尺度：主图只留 L3 根地标 stamp，区域面积按可见 L3 根数量走。

模型行为用 node 跑真实的 viewer 代码（tests/_map_viewer_harness.py），没有 node 时跳过；
审计规则直接测 atlas_map.audit_data。样本全部是虚构地名，不绑定任何一本书。
"""

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import atlas_map  # noqa: E402
import _map_viewer_harness as harness  # noqa: E402

NODE = harness.NODE
LAND = {"id": "r_land", "name": "甲大陆", "shape": "land", "layer": "p_land",
        "polygon": [[2, 2], [98, 2], [98, 98], [2, 98]]}
HALL = "geo_l4_grand_hall_01"


def place(pid, name, level, parent=None, first_ch=1, **extra):
    p = {"id": pid, "name": name, "level": level, "branch": "continent",
         "first_ch": first_ch, "desc": "", "attrs": {}}
    if parent:
        p["parent"] = parent
    p.update(extra)
    return p


def node(pid, x, y, rank=2, **extra):
    n = {"place": pid, "x": x, "y": y, "rank": rank, "layer": "p_land"}
    n.update(extra)
    return n


def book(places, nodes, atlas=None, regions=None):
    return {
        "meta": {"title": "测试书", "chapters": 100},
        "entities": [], "places": places, "spatial_relations": [], "relations": [],
        "map_layout": {"mode": "schematic", "canvas": [100, 100], "note": "示意坐标，非经纬度",
                       "regions": [LAND] if regions is None else regions, "nodes": nodes,
                       "routes": [], "atlas": atlas or {}},
    }


# 甲国下四个 L3 根；丙城另有嵌套 L3（丙街）和 L4（丙村）
FLAT = [
    place("p_land", "甲大陆", 1),
    place("p_guo", "甲国", 2, "p_land"),
    place("p_a", "甲城", 3, "p_guo", first_ch=5),
    place("p_b", "乙城", 3, "p_guo", first_ch=9),
    place("p_c", "丙城", 3, "p_guo", first_ch=3),
    place("p_d", "丁城", 3, "p_guo", first_ch=7),
    place("p_c_jie", "丙街", 3, "p_c", first_ch=20),
    place("p_c_cun", "丙村", 4, "p_c", first_ch=21),
]
FLAT_NODES = [
    node("p_guo", 50, 50, rank=1),
    node("p_a", 35, 40), node("p_b", 65, 40), node("p_c", 35, 60), node("p_d", 65, 60, rank=1),
    node("p_c_jie", 36, 61, rank=3), node("p_c_cun", 34, 62, rank=3),
]


def run(data, body=None):
    return harness.run_viewer(data, body or harness.summary(None))


def stamped(out, pid):
    return out["nodes"][pid]["mainStamp"]


@unittest.skipIf(NODE is None, "没有 node：无法执行 viewer 的地图模型")
class StampPolicyTest(unittest.TestCase):
    def test_default_policy_keeps_only_l3_roots(self):
        """不写 stampPolicy 时按 landmarks 走：L4 与嵌套 L3 不贴 stamp，嵌套 L3 不上主图。"""
        out = run(book(FLAT, FLAT_NODES))
        self.assertEqual(out["policy"], "landmarks")
        self.assertEqual(out["sizing"], "stamp-count")
        self.assertFalse(out["nodes"]["p_c_cun"]["landmark"])
        self.assertIsNone(stamped(out, "p_c_cun"), "L4 不该在主图贴 stamp")
        self.assertTrue(out["nodes"]["p_c_jie"]["mainHidden"], "嵌套 L3 只进父级的局部图")
        self.assertIsNone(stamped(out, "p_c_jie"))
        self.assertIsNone(stamped(out, "p_guo"), "L2 是区域面，不贴 stamp")

    def test_max_per_region_and_priority(self):
        """同一 L2 下最多 maxPerRegion 张：rank 1 → 有下辖 → first_ch 更早。"""
        out = run(book(FLAT, FLAT_NODES, {"maxPerRegion": 2}))
        auto = sorted(pid for pid, n in out["nodes"].items() if n["mainStamp"] == "auto")
        self.assertEqual(auto, ["p_c", "p_d"], "丁城 rank1、丙城有下辖，各占一个名额")
        self.assertTrue(out["nodes"]["p_c"]["isContainer"])
        self.assertFalse(out["nodes"]["p_d"]["isContainer"])
        self.assertEqual(out["nodes"]["p_d"]["parentL2"], "p_guo")

        # 名额放宽后按同一优先级依次补上：甲城(5 章) 早于乙城(9 章)
        out = run(book(FLAT, FLAT_NODES, {"maxPerRegion": 4}))
        self.assertEqual(sorted(pid for pid, n in out["nodes"].items() if n["mainStamp"] == "auto"),
                         ["p_a", "p_b", "p_c", "p_d"])
        out = run(book(FLAT, FLAT_NODES, {"maxPerRegion": 0}))
        self.assertEqual([pid for pid, n in out["nodes"].items() if n["mainStamp"]], [])

    def test_ties_fall_back_to_first_ch_then_id(self):
        places = FLAT[:-2] + [place("p_e", "戊城", 3, "p_guo", first_ch=5)]
        nodes = [node("p_guo", 50, 50), node("p_a", 35, 40), node("p_e", 65, 40)]
        # 甲城与戊城同 rank、同首现章：按 place.id 稳定排序
        out = run(book(places, nodes, {"maxPerRegion": 1}))
        self.assertEqual(stamped(out, "p_a"), "auto")
        self.assertIsNone(stamped(out, "p_e"))
        places[-1]["first_ch"] = 4
        out = run(book(places, nodes, {"maxPerRegion": 1}))
        self.assertEqual(stamped(out, "p_e"), "auto", "首现章更早的优先")

    def test_explicit_attach_always_wins_and_takes_a_slot(self):
        """显式 attach 任何层级都画，并且占掉所在 L2 的名额。"""
        stamps = [{"asset": HALL, "attach": "p_c_cun", "w": 4}]
        out = run(book(FLAT, FLAT_NODES, {"stamps": stamps}))
        self.assertEqual(stamped(out, "p_c_cun"), "explicit")
        self.assertEqual(sorted(pid for pid, n in out["nodes"].items() if n["mainStamp"] == "auto"),
                         ["p_c", "p_d"], "L4 的显式条目不占 L3 根的名额")

        stamps.append({"asset": HALL, "attach": "p_a", "w": 4})
        out = run(book(FLAT, FLAT_NODES, {"stamps": stamps}))
        self.assertEqual(stamped(out, "p_a"), "explicit")
        self.assertEqual([pid for pid, n in out["nodes"].items() if n["mainStamp"] == "auto"],
                         ["p_d"], "显式的先占位，自动只补剩下的名额")

        stamps.append({"asset": HALL, "attach": "p_b", "w": 4})
        out = run(book(FLAT, FLAT_NODES, {"stamps": stamps}))
        self.assertEqual([pid for pid, n in out["nodes"].items() if n["mainStamp"] == "auto"], [])

    def test_explicit_stamp_lifts_nested_l3_onto_main_map(self):
        stamps = [{"asset": HALL, "attach": "p_c_jie", "w": 3}]
        out = run(book(FLAT, FLAT_NODES, {"stamps": stamps}))
        self.assertEqual(stamped(out, "p_c_jie"), "explicit")
        self.assertFalse(out["nodes"]["p_c_jie"]["mainHidden"], "显式配置优先，不能静默忽略")

    def test_stamp_false_never_gets_auto_stamp(self):
        nodes = [dict(n, stamp=False) if n["place"] == "p_d" else n for n in FLAT_NODES]
        out = run(book(FLAT, nodes, {"maxPerRegion": 4}))
        self.assertIsNone(stamped(out, "p_d"))
        self.assertEqual(stamped(out, "p_a"), "auto", "关掉的名额让给下一个")

    def test_attrs_main_stamp_forces_nested_place(self):
        places = [dict(p) for p in FLAT]
        next(p for p in places if p["id"] == "p_c_jie")["attrs"] = {"mainStamp": True}
        out = run(book(places, FLAT_NODES, {"maxPerRegion": 5}))
        self.assertTrue(out["nodes"]["p_c_jie"]["landmark"])
        self.assertFalse(out["nodes"]["p_c_jie"]["mainHidden"])
        self.assertEqual(stamped(out, "p_c_jie"), "auto")

    def test_containers_and_none_policies(self):
        out = run(book(FLAT, FLAT_NODES, {"stampPolicy": "containers", "maxPerRegion": 4}))
        self.assertEqual([pid for pid, n in out["nodes"].items() if n["mainStamp"] == "auto"],
                         ["p_c"], "只给有下辖的 L3 根")
        out = run(book(FLAT, FLAT_NODES, {"stampPolicy": "none"}))
        self.assertEqual([pid for pid, n in out["nodes"].items() if n["mainStamp"]], [])

    def test_all_policy_is_the_full_rollback(self):
        """all 保持双尺度之前的行为：L4、嵌套 L3 照样自动配图且可见，区域按素材内容铺满。"""
        out = run(book(FLAT, FLAT_NODES, {"stampPolicy": "all"}))
        self.assertEqual(out["policy"], "all")
        self.assertEqual(out["sizing"], "content")
        self.assertEqual(stamped(out, "p_c_cun"), "auto")
        self.assertEqual(stamped(out, "p_c_jie"), "auto")
        self.assertFalse(out["nodes"]["p_c_jie"]["mainHidden"])
        self.assertEqual(stamped(out, "p_a"), "auto")
        self.assertIsNone(stamped(out, "p_guo"), "区域入口节点本来就不自动配图")

    def test_unknown_policy_value_falls_back_to_landmarks(self):
        out = run(book(FLAT, FLAT_NODES, {"stampPolicy": "Landmarks"}))
        self.assertEqual(out["policy"], "landmarks")


@unittest.skipIf(NODE is None, "没有 node：无法执行 viewer 的地图模型")
class RegionByLandmarksTest(unittest.TestCase):
    def _region(self, out, layer):
        return next((r for r in out["regions"] if r["layer"] == layer), None)

    def test_area_grows_with_landmark_count(self):
        def layout(count):
            xs = [(50, 50), (30, 35), (70, 35), (30, 65), (70, 65), (50, 20), (50, 80), (15, 50), (85, 50)]
            places = [place("p_land", "甲大陆", 1), place("p_guo", "甲国", 2, "p_land")]
            places += [place(f"p_c{i}", f"{"甲乙丙丁戊己庚辛壬"[i]}城", 3, "p_guo", first_ch=i + 1)
                       for i in range(count)]
            nodes = [node("p_guo", 50, 50)] + [node(f"p_c{i}", x, y) for i, (x, y) in enumerate(xs[:count])]
            return self._region(run(book(places, nodes)), "p_guo")["area"]

        one, four, nine = layout(1), layout(4), layout(9)
        self.assertLess(one * 1.5, four, f"1 个地标的区域应明显小于 4 个：{one} vs {four}")
        self.assertLess(four * 1.3, nine, f"4 个地标的区域应小于 9 个：{four} vs {nine}")

    def test_area_ignores_stamp_width(self):
        """素材宽度只是视觉大小：显式 stamp 放大 2 倍多，区域面积不变。"""
        def area(w):
            stamps = [{"asset": HALL, "attach": "p_a", "w": w}]
            places = [place("p_land", "甲大陆", 1), place("p_guo", "甲国", 2, "p_land"),
                      place("p_a", "甲城", 3, "p_guo")]
            nodes = [node("p_guo", 50, 50), node("p_a", 40, 45)]
            return self._region(run(book(places, nodes, {"stamps": stamps})), "p_guo")["area"]

        small, big = area(2.4), area(5.6)
        self.assertAlmostEqual(small, big, delta=max(6.0, small * 0.03),
                               msg=f"区域面积不该随 stamp 宽度变化：{small} vs {big}")

    def test_region_without_l3_root_has_no_face(self):
        """没有可见 L3 根的 L2 不生成区域面：只有入口节点、或只有 L4 都不算。"""
        places = [place("p_land", "甲大陆", 1), place("p_guo", "甲国", 2, "p_land"),
                  place("p_shan", "甲山", 3, "p_guo"),
                  place("p_gu", "甲谷", 4, "p_shan", first_ch=9)]
        nodes = [node("p_guo", 50, 50), node("p_gu", 51, 51)]
        out = run(book(places, nodes))
        self.assertIsNone(self._region(out, "p_guo"))

    def test_only_l3_roots_count_toward_radius(self):
        """嵌套 L3 和 L4 不参与区域面积统计。"""
        def area(with_details):
            places = [place("p_land", "甲大陆", 1), place("p_guo", "甲国", 2, "p_land"),
                      place("p_a", "甲城", 3, "p_guo")]
            nodes = [node("p_guo", 50, 50), node("p_a", 40, 45)]
            if with_details:
                places += [place("p_a_jie", "甲街", 3, "p_a"), place("p_a_cun", "甲村", 4, "p_a"),
                           place("p_a_si", "甲寺", 4, "p_a")]
                nodes += [node("p_a_jie", 41, 46, rank=3), node("p_a_cun", 39, 44, rank=3),
                          node("p_a_si", 40, 47, rank=3)]
            return self._region(run(book(places, nodes)), "p_guo")["area"]

        bare = area(False)
        self.assertAlmostEqual(bare, area(True), delta=max(6.0, bare * 0.03))
        self.assertAlmostEqual(bare, 3.14159 * 4.8 * 14.4, delta=22.0,
                               msg="1 个地标的半径应为 4.8（世界 x 单位）")

    def test_nested_l2_parent_wraps_child(self):
        """国下挂州：州有自己的面，国的面 = 自身 ∪ 子级并集外扩，包住州的地标。"""
        places = [place("p_land", "甲大陆", 1), place("p_guo", "甲国", 2, "p_land"),
                  place("p_zhou", "乙州", 2, "p_guo"), place("p_a", "甲城", 3, "p_zhou"),
                  place("p_b", "乙城", 3, "p_guo")]
        nodes = [node("p_guo", 50, 50), node("p_zhou", 30, 40), node("p_a", 30, 40), node("p_b", 70, 60)]
        out = run(book(places, nodes))
        zhou, guo = self._region(out, "p_zhou"), self._region(out, "p_guo")
        self.assertIsNotNone(zhou, "州有地标就该有面")
        self.assertEqual(zhou["parent"], guo["id"])
        self.assertGreater(guo["area"], zhou["area"])
        land = next(r for r in out["regions"] if r["level"] == 1)
        self.assertEqual(land["derived"], False, "手写的 L1 轮廓保留")

    def test_region_stays_inside_authored_l1(self):
        points = [[pt[0], pt[1]] for pt in
                  run(book(FLAT, FLAT_NODES), """
                    const m = api.build();
                    const r = m.regions.find(x => x.layer === 'p_guo');
                    process.stdout.write(JSON.stringify(r.polygon));
                  """)]
        self.assertTrue(all(2 <= x <= 98 and 2 <= y <= 98 for x, y in points))

    def test_extent_sizing_uses_attrs_extent(self):
        places = [place("p_land", "甲大陆", 1),
                  place("p_guo", "甲国", 2, "p_land", attrs={"extent": 16}),
                  place("p_a", "甲城", 3, "p_guo")]
        nodes = [node("p_guo", 50, 50), node("p_a", 40, 45)]
        small = self._region(run(book(places, nodes)), "p_guo")["area"]
        big = self._region(run(book(places, nodes, {"regionSizing": "extent"})), "p_guo")["area"]
        self.assertLess(small * 2, big, "extent=16 顶替地标数：半径从 4.8 变成 9.6")
        # stamp-count 口径忽略 extent
        self.assertAlmostEqual(small, self._region(
            run(book(places, nodes, {"regionSizing": "stamp-count"})), "p_guo")["area"], delta=2)

    def test_authored_sizing_keeps_authored_polygons(self):
        square = {"id": "r_guo", "name": "甲国", "shape": "land", "layer": "p_guo",
                  "polygon": [[10, 10], [90, 10], [90, 90], [10, 90]]}
        out = run(book(FLAT, FLAT_NODES, {"regionSizing": "authored"}, regions=[LAND, square]))
        guo = self._region(out, "p_guo")
        self.assertFalse(guo["derived"], "authored 口径不做像素场推导")
        self.assertAlmostEqual(guo["area"], 6400.0, delta=1.0)

    def test_authored_l2_polygon_caps_the_face(self):
        """作者手写的 L2 轮廓当上限：面由地标半径决定，但不超出作者画的范围。"""
        square = {"id": "r_guo", "name": "甲国", "shape": "land", "layer": "p_guo",
                  "polygon": [[20, 30], [80, 30], [80, 70], [20, 70]]}
        places = [place("p_land", "甲大陆", 1), place("p_guo", "甲国", 2, "p_land"),
                  place("p_a", "甲城", 3, "p_guo")]
        nodes = [node("p_guo", 50, 50), node("p_a", 50, 50)]
        guo = self._region(run(book(places, nodes, regions=[LAND, square])), "p_guo")
        self.assertTrue(guo["derived"])
        self.assertLess(guo["area"], 60 * 40, "上限之内仍按半径成形，不照搬手写的长方形")
        self.assertGreater(guo["area"], 200)

    def test_authored_l2_outside_parent_is_kept(self):
        """手写的 L2 整体落在父级手写轮廓之外：以作者画的为准，不再被父级裁没。"""
        places = [place("p_sea", "甲海", 1, branch="ocean"), place("p_dian", "甲秘境", 2, "p_sea", branch="realm"),
                  place("p_nei", "甲内殿", 3, "p_dian", branch="realm")]
        sea = {"id": "r_sea", "name": "甲海", "shape": "sea", "layer": "p_sea",
               "polygon": [[10, 10], [90, 10], [90, 60], [10, 60]]}
        mine = {"id": "r_dian", "name": "甲秘境", "shape": "void", "layer": "p_dian",
                "polygon": [[40, 80], [60, 80], [60, 95], [40, 95]]}
        nodes = [node("p_dian", 50, 88, layer="p_sea"), node("p_nei", 50, 88, layer="p_sea")]
        out = run(book(places, nodes, regions=[sea, mine]))
        dian = self._region(out, "p_dian")
        self.assertEqual(dian["cap"], "authored")
        self.assertGreater(dian["area"], 60, "面没有被父级海域裁空：半径 4.8 的椭圆与手写轮廓的交集还在")
        self.assertLess(dian["area"], 20 * 15, "仍受手写轮廓约束，没有超出作者画的那块")

    def test_radius_follows_region_radius_config(self):
        body = """
          process.stdout.write(JSON.stringify({
            one: api.radiusOf({ attrs: {} }, 1), four: api.radiusOf({ attrs: {} }, 4),
            big: api.radiusOf({ attrs: {} }, 100), ext: api.radiusOf({ attrs: { extent: 9 } }, 1)
          }));
        """
        out = run(book(FLAT, FLAT_NODES, {"regionRadius": {"base": 2, "step": 1, "min": 1, "max": 5},
                                          "regionSizing": "extent"}), body)
        self.assertEqual(out, {"one": 3, "four": 4, "big": 5, "ext": 5})


@unittest.skipIf(NODE is None, "没有 node：无法执行 viewer 的地图模型")
class SurfaceMaskTest(unittest.TestCase):
    def test_max_distance_leaves_far_cells_empty(self):
        body = """
          const k = [{ x: 50, y: 50, r: 4 }];
          const clip = [[0, 0], [100, 0], [100, 100], [0, 100]];
          const count = items => { const m = api.masks(items, { grid: 100 }); const a = m.get('a'); return a ? api.maskCount(a) : 0; };
          const near = api.masks([{ id: 'a', kernels: k, maxDistance: 5, clip }], { grid: 100 }).get('a');
          const pair = api.masks([
            { id: 'a', kernels: [{ x: 40, y: 50, r: 4 }], maxDistance: 8 },
            { id: 'b', kernels: [{ x: 52, y: 50, r: 4 }], maxDistance: 8 }], { grid: 100 });
          let both = 0;
          if (pair.get('a') && pair.get('b')) for (let g = 0; g < pair.get('a').length; g++) if (pair.get('a')[g] && pair.get('b')[g]) both++;
          process.stdout.write(JSON.stringify({
            legacyFill: count([{ id: 'a', kernels: k, clip }]),
            legacySpread: count([{ id: 'a', kernels: k }]),
            reach: api.maskCount(near), farCell: near[95 * 100 + 95], centre: near[50 * 100 + 50], overlap: both
          }));
        """
        out = run(book(FLAT, FLAT_NODES), body)
        self.assertEqual(out["legacyFill"], 10000, "旧口径铺满父级")
        self.assertLess(out["reach"], out["legacyFill"], "给了 maxDistance 就不再铺满")
        self.assertGreater(out["reach"], 180, "半径内的格子还在")
        self.assertEqual(out["farCell"], 0, "超出半径的格子留空")
        self.assertEqual(out["centre"], 1)
        self.assertEqual(out["overlap"], 0, "同级区域仍然严格互斥")


class GlyphTest(unittest.TestCase):
    @unittest.skipIf(NODE is None, "没有 node：无法执行 viewer 的地图模型")
    def test_glyph_encodes_place_type(self):
        places = [place("p_land", "甲大陆", 1),
                  place("p_cheng", "甲城", 3, "p_land"), place("p_zong", "甲宗", 3, "p_land"),
                  place("p_jing", "甲秘境", 3, "p_land"), place("p_dao", "甲岛", 3, "p_land"),
                  place("p_shan", "甲山", 3, "p_land"), place("p_yi", "乙岛", 3, "p_land")]
        nodes = [node("p_cheng", 20, 40), node("p_zong", 40, 40), node("p_jing", 60, 40),
                 node("p_dao", 80, 40), node("p_shan", 20, 70), node("p_yi", 40, 70)]
        out = run(book(places, nodes, {"markers": {"p_yi": "secret"}}), """
          api.build();
          process.stdout.write(JSON.stringify(Object.fromEntries(
            api.nodes().filter(n => n.id !== 'p_land').map(n => [n.id, api.glyph(n)]))));
        """)
        self.assertEqual(out, {"p_cheng": "square", "p_zong": "triangle", "p_jing": "diamond",
                               "p_dao": "circle", "p_shan": "dot", "p_yi": "diamond"},
                         "方=城 三角=宗门 菱=秘境 圆=岛 点=普通地点；显式 markers 优先")


class TwoScaleAuditTest(unittest.TestCase):
    def _audit(self, atlas=None, places=None, nodes=None):
        data = book(places or FLAT, nodes or FLAT_NODES, atlas or {})
        return atlas_map.audit_data(data, ROOT)

    def test_defaults_pass_silently(self):
        result = self._audit()
        self.assertEqual(result["errors"], [])
        self.assertEqual(result["warnings"], [])
        self.assertEqual(result["stats"]["stampPolicy"], "landmarks")
        self.assertEqual(result["stats"]["regionSizing"], "stamp-count")
        self.assertEqual(result["stats"]["detailView"], "pixel-field")

    def test_all_policy_defaults_to_content_sizing(self):
        result = self._audit({"stampPolicy": "all"})
        self.assertEqual(result["warnings"], [])
        self.assertEqual(result["stats"]["regionSizing"], "content")

    def test_config_values_are_validated(self):
        result = self._audit({
            "stampPolicy": "everything", "maxPerRegion": -1, "regionSizing": "guess",
            "regionRadius": {"base": 20, "step": 0, "min": 5, "max": 10}, "regionPadding": -1,
            "detailView": {"mode": "3d", "grid": 12, "maxDepth": 9, "enabled": "yes"},
        })
        joined = "\n".join(result["errors"])
        for fragment in ("stampPolicy 必须是", "maxPerRegion 必须是非负整数", "regionSizing 必须是",
                         "min <= base <= max", "step 必须 > 0", "regionPadding 必须", "detailView.mode 必须是",
                         "detailView.grid 必须是 48–240", "detailView.maxDepth 必须是 1–4", "enabled 必须是布尔"):
            self.assertIn(fragment, joined)

    def test_detail_view_bounds(self):
        self.assertEqual(self._audit({"detailView": {"grid": 48, "maxDepth": 1}})["errors"], [])
        self.assertEqual(self._audit({"detailView": {"grid": 240, "mode": "list", "stamps": False}})["errors"], [])
        self.assertIn("detailView.grid", "\n".join(self._audit({"detailView": {"grid": 47}})["errors"]))
        self.assertIn("detailView.grid", "\n".join(self._audit({"detailView": {"grid": 241}})["errors"]))
        result = self._audit({"detailView": {"stamps": True}})
        self.assertTrue(any("局部图不加载任何 stamp" in w for w in result["warnings"]))

    def test_explicit_stamp_on_l4_or_nested_l3_warns(self):
        stamps = [{"asset": HALL, "attach": "p_c_cun", "w": 4},
                  {"asset": HALL, "attach": "p_c_jie", "w": 4}]
        joined = "\n".join(self._audit({"stamps": stamps})["warnings"])
        self.assertIn("嵌套 L3", joined)
        self.assertIn("L4 院落细节", joined)
        self.assertIn("attrs.mainStamp: true", joined)
        # all 下不提示；标了 attrs.mainStamp 也不再提示
        self.assertEqual(self._audit({"stamps": stamps, "stampPolicy": "all"})["warnings"], [])
        places = [dict(p) for p in FLAT]
        next(p for p in places if p["id"] == "p_c_cun")["attrs"] = {"mainStamp": True}
        joined = "\n".join(self._audit({"stamps": [stamps[0]]}, places=places)["warnings"])
        self.assertIn("被强制提上主图", joined, "例外本身要留痕")
        self.assertNotIn("L4 院落细节", joined)
        self.assertNotIn("嵌套 L3", joined)

    def test_explicit_l3_roots_over_cap_warn(self):
        stamps = [{"asset": HALL, "attach": "p_a", "w": 4}, {"asset": HALL, "attach": "p_b", "w": 4},
                  {"asset": HALL, "attach": "p_d", "w": 4}]
        joined = "\n".join(self._audit({"stamps": stamps})["warnings"])
        self.assertIn("3 张显式 L3 根 stamp，超过 maxPerRegion=2", joined)
        self.assertEqual(self._audit({"stamps": stamps, "maxPerRegion": 3})["warnings"], [])
        self.assertEqual(self._audit({"stamps": stamps, "stampPolicy": "none"})["warnings"], [],
                         "none 不自动配图，不按名额提示")

    def test_radius_anomalies_warn(self):
        joined = "\n".join(self._audit({"regionRadius": {"max": 5}})["warnings"])
        self.assertIn("被 regionRadius.max=5 截断", joined)
        joined = "\n".join(self._audit({"regionRadius": {"base": 24, "min": 24, "max": 30}})["warnings"])
        self.assertIn("超过画布宽度的 25%", joined)
        self.assertEqual(self._audit({"regionRadius": {"base": 24, "min": 24, "max": 30},
                                      "regionSizing": "content"})["warnings"], [],
                         "content 口径不用这个半径")

    def test_bad_attrs_are_reported_not_fatal(self):
        places = [dict(p) for p in FLAT]
        next(p for p in places if p["id"] == "p_guo")["attrs"] = {"extent": "很大", "mainStamp": "yes"}
        joined = "\n".join(self._audit(places=places)["warnings"])
        self.assertIn("attrs.extent 应为正数", joined)
        self.assertIn("attrs.mainStamp 只认 true", joined)


if __name__ == "__main__":
    unittest.main()
