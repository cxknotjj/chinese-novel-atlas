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

import _bootstrap  # noqa: E402,F401
import atlas_map  # noqa: E402
import _map_viewer_harness as harness  # noqa: E402
from novel_atlas.map.contracts import STAMP_W_DEFAULTS, STAMP_W_WARN  # noqa: E402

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
        self.assertFalse(out["nodes"]["p_c_cun"]["landmark"])
        self.assertIsNone(stamped(out, "p_c_cun"), "L4 不该在主图贴 stamp")
        self.assertTrue(out["nodes"]["p_c_jie"]["mainHidden"], "嵌套 L3 只进父级的局部图")
        self.assertTrue(out["nodes"]["p_c_cun"]["mainHidden"], "L4 收进局部图抽屉，主图不画")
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

    def test_default_stamp_width_is_small_and_matches_contract(self):
        """显式 stamp 不写 w 时建筑默认 2.25、建筑类景物默认 2.25、其他景物默认 4.5；attach 后实际宽度与契约一致。"""
        stamps = [{"asset": "arch_city_wall_01", "attach": "p_a"},
                  {"asset": "geo_l4_grand_hall_01", "attach": "p_b"},
                  {"asset": "geo_l3_island_reef_01", "attach": "p_c"}]
        data = book(FLAT, FLAT_NODES, {"stamps": stamps})
        full = dict(data, _assets={"assets": [
            {"id": "arch_city_wall_01", "type": "architecture", "web": True,
             "src": "data:image/gif;base64,R0lGODlhAQABAAAAACw="},
            {"id": "geo_l4_grand_hall_01", "type": "stamp", "web": True,
             "src": "data:image/gif;base64,R0lGODlhAQABAAAAACw="},
            {"id": "geo_l3_island_reef_01", "type": "stamp", "web": True,
             "src": "data:image/gif;base64,R0lGODlhAQABAAAAACw="}], "support_assets": []})
        out = harness.run_viewer(data, """
          const m = api.build();
          const fp = id => m.nodes.find(x => x.id === id)._fp;
          process.stdout.write(JSON.stringify({ fp: {
            arch: fp('p_a'), hall: fp('p_b'), island: fp('p_c')
          }, defaults: api.defaults() }));
        """, full=full)
        self.assertEqual(out["defaults"], STAMP_W_DEFAULTS)
        self.assertAlmostEqual(out["fp"]["arch"]["w"], 2.25 * 1.4 + 0.3, places=2)
        self.assertAlmostEqual(out["fp"]["hall"]["w"], 2.25 * 1.4 + 0.3, places=2)
        self.assertAlmostEqual(out["fp"]["island"]["w"], 4.5 * 1.4 + 0.3, places=2)

    def test_explicit_attach_always_wins_and_takes_a_slot(self):
        """显式 attach 任何 level 都画，并且占掉所在 L2 的名额。"""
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

    def test_all_policy_auto_stamps_all_levels(self):
        """all 保留旧配图策略：L4、嵌套 L3 照样自动配图且可见。"""
        guo_r = {"id": "r_guo", "name": "甲国", "shape": "land", "layer": "p_guo",
                 "polygon": [[20, 30], [80, 30], [80, 70], [20, 70]]}
        out = run(book(FLAT, FLAT_NODES, {"stampPolicy": "all"}, regions=[LAND, guo_r]))
        self.assertEqual(out["policy"], "all")
        self.assertEqual(stamped(out, "p_c_cun"), "auto")
        self.assertEqual(stamped(out, "p_c_jie"), "auto")
        self.assertFalse(out["nodes"]["p_c_jie"]["mainHidden"])
        self.assertEqual(stamped(out, "p_a"), "auto")
        self.assertIsNone(stamped(out, "p_guo"), "区域入口节点本来就不自动配图")

    def test_unknown_policy_value_falls_back_to_landmarks(self):
        out = run(book(FLAT, FLAT_NODES, {"stampPolicy": "Landmarks"}))
        self.assertEqual(out["policy"], "landmarks")


@unittest.skipIf(NODE is None, "没有 node：无法执行 viewer 的地图模型")
class AuthoredL2RegionTest(unittest.TestCase):
    """L2 区块只认落盘 regions[]（有机底形），不再由前端像素场派生。"""
    R_GUO = {"id": "r_guo", "name": "甲国", "shape": "land", "layer": "p_guo",
             "polygon": [[20, 30], [80, 30], [80, 70], [20, 70]]}

    def _region(self, out, layer):
        return next((r for r in out["regions"] if r["layer"] == layer), None)

    def test_l2_without_authored_region_has_no_face(self):
        out = run(book(FLAT, FLAT_NODES))
        self.assertIsNone(self._region(out, "p_guo"), "没有落盘 L2 区域就不生成面")
        self.assertFalse([r for r in out["regions"] if r["id"].startswith("r_auto_")],
                         "不再派生 r_auto_* 区域")

    def test_authored_l2_region_is_kept(self):
        out = run(book(FLAT, FLAT_NODES, regions=[LAND, self.R_GUO]))
        guo = self._region(out, "p_guo")
        self.assertIsNotNone(guo)
        self.assertEqual(guo["level"], 2)
        self.assertFalse(guo["derived"])
        self.assertAlmostEqual(guo["area"], 60 * 40, delta=260, msg="沿用落盘多边形，不按地标半径重画")

    def test_nested_l2_regions_keep_parent_link(self):
        places = [place("p_land", "甲大陆", 1), place("p_guo", "甲国", 2, "p_land"),
                  place("p_zhou", "乙州", 2, "p_guo"), place("p_a", "甲城", 3, "p_zhou")]
        nodes = [node("p_guo", 50, 50), node("p_zhou", 30, 40), node("p_a", 30, 40)]
        zhou_r = {"id": "r_zhou", "name": "乙州", "shape": "land", "layer": "p_zhou",
                  "polygon": [[20, 30], [40, 30], [40, 50], [20, 50]]}
        out = run(book(places, nodes, regions=[LAND, self.R_GUO, zhou_r]))
        zhou, guo = self._region(out, "p_zhou"), self._region(out, "p_guo")
        self.assertIsNotNone(zhou)
        self.assertIsNotNone(guo)
        self.assertEqual(zhou["parent"], guo["id"])

    def test_l1_parent_bulges_to_include_child_node(self):
        """子节点在父级底形外：父级局部鼓包把子节点包进来；子区域保持落盘形状。"""
        places = [place("p_sea", "甲海", 1, branch="ocean"),
                  place("p_dian", "甲秘境", 2, "p_sea", branch="realm"),
                  place("p_nei", "甲内殿", 3, "p_dian", branch="realm")]
        sea = {"id": "r_sea", "name": "甲海", "shape": "sea", "layer": "p_sea",
               "polygon": [[10, 10], [90, 10], [90, 60], [10, 60]]}
        mine = {"id": "r_dian", "name": "甲秘境", "shape": "void", "layer": "p_dian",
                "polygon": [[40, 80], [60, 80], [60, 95], [40, 95]]}
        nodes = [node("p_dian", 50, 88, layer="p_sea"), node("p_nei", 50, 88, layer="p_sea")]
        body = r'''
          const m = api.build();
          const seaR = m.regions.find(r => r.layer === 'p_sea');
          const dianR = m.regions.find(r => r.layer === 'p_dian');
          process.stdout.write(JSON.stringify({
            seaMaxY: Math.max(...seaR.polygon.map(p => p[1])),
            dianArea: Math.abs(api.area(dianR.polygon))
          }));
        '''
        out = harness.run_viewer(book(places, nodes, regions=[sea, mine]), body)
        self.assertGreater(out["seaMaxY"], 88, "父级底形在子节点方向局部鼓包")
        self.assertAlmostEqual(out["dianArea"], 20 * 15, delta=80, msg="子区域保持落盘轮廓")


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
        self.assertEqual(out["overlap"], 0, "同父区域仍然严格互斥")


class GlyphTest(unittest.TestCase):
    @unittest.skipIf(NODE is None, "没有 node：无法执行 viewer 的地图模型")
    def test_glyph_derives_from_place_type_and_none_marker(self):
        places = [
            place("p_land", "甲大陆", 1),
            place("p_cheng", "甲城", 3, "p_land", type="city"),
            place("p_zhen", "甲镇", 3, "p_land", type="town"),
            place("p_zong", "甲宗", 3, "p_land", type="sect"),
            place("p_dong", "甲洞", 3, "p_land", type="cave"),
            place("p_dao", "甲岛", 3, "p_land", type="island"),
            place("p_shan", "甲山", 3, "p_land", type="mountain"),
            place("p_yi", "乙岛", 3, "p_land"),
            place("p_xue", "血魔宗", 3, "p_land"),
            place("p_none", "丙城", 3, "p_land", type="city"),
        ]
        nodes = [node("p_cheng", 20, 40), node("p_zhen", 30, 40), node("p_zong", 40, 40),
                 node("p_dong", 50, 40), node("p_dao", 60, 40), node("p_shan", 70, 40),
                 node("p_yi", 80, 40), node("p_xue", 20, 70),
                 node("p_none", 30, 70, marker="none")]
        out = run(book(places, nodes), """
          api.build();
          process.stdout.write(JSON.stringify(Object.fromEntries(
            api.nodes().filter(n => n.id !== 'p_land').map(n => [n.id, api.glyph(n)]))));
        """)
        self.assertEqual(out, {
            "p_cheng": "square", "p_zhen": "square", "p_zong": "triangle",
            "p_dong": "diamond", "p_dao": "circle", "p_shan": "dot",
            "p_yi": "circle", "p_xue": "triangle", "p_none": "none",
        }, "place_type 决定符号；无 type 时地名兜底（danger 已移除）；marker none 不画符号")

    @unittest.skipIf(NODE is None, "没有 node：无法执行 viewer 的地图模型")
    def test_detail_glyph_uses_place_type_and_none(self):
        places = [place("p_land", "甲大陆", 1),
                  place("p_guo", "甲国", 2, "p_land"),
                  place("p_zong", "甲宗", 3, "p_guo", type="sect"),
                  place("p_dong", "甲洞", 4, "p_zong", type="cave"),
                  place("p_shi", "甲石室", 4, "p_zong")]
        nodes = [node("p_guo", 30, 30), node("p_zong", 30, 30), node("p_dong", 31, 30),
                 node("p_shi", 29, 30, marker="none")]
        out = detail(book(places, nodes), "p_zong")
        self.assertEqual({k["id"]: k["glyph"] for k in out["kids"]},
                         {"p_dong": "diamond", "p_shi": "none"})


DETAIL_BODY = r'''
  const id = __ID__;
  const m = typeof id === 'function' ? null : api.detail(id);
  if (!m) { __RAW__; return; }
  process.stdout.write(JSON.stringify({
    id: m.id, layout: m.layout, note: m.note, future: m.future, unlocated: m.unlocated,
    path: m.path.map(p => p.name),
    kids: m.kids.map(k => ({ id: k.id, level: k.level, glyph: k.glyph, isContainer: k.isContainer,
      lx: k.lx == null ? null : +k.lx.toFixed(1), ly: k.ly == null ? null : +k.ly.toFixed(1) })),
    parts: m.parts ? m.parts.map(p => p.id) : null,
    areas: Object.fromEntries((m.parts || []).map(p => [p.id, +Math.abs(api.area(p.polygon)).toFixed(1)])),
    partArea: (m.parts || []).reduce((s, p) => s + Math.abs(api.area(p.polygon)), 0),
    frameArea: m.frame ? Math.abs(api.area(m.frame)) : 0
  }));
'''


def detail(data, place_id, cutoff=9999, full=None, pre=""):
    """buildDetailModel(place_id) 的摘要；pre 里可以先调 api.setSlice / api.setAtlas。"""
    body = ("const __ID__ = " + repr(place_id) + ";\n" + pre + "\n" +
            DETAIL_BODY.replace("__ID__", "__ID__").replace("__RAW__;", "process.stdout.write('null');"))
    return harness.run_viewer(data, body, cutoff=cutoff, full=full)


# 甲城是个容器：两个子地点有示意坐标（一东一西），一个没有；另有嵌套 L3、兄弟和祖先
CITY = [
    place("p_land", "甲大陆", 1),
    place("p_guo", "甲国", 2, "p_land"),
    place("p_city", "甲城", 3, "p_guo"),
    place("p_fu", "甲府", 4, "p_city", first_ch=9),
    place("p_jie", "甲街", 3, "p_city", first_ch=12),
    place("p_jie_si", "甲寺", 4, "p_jie"),
    place("p_yuan", "甲园", 4, "p_city", first_ch=15),
    place("p_xiang", "甲村", 4, "p_city", first_ch=18),
    place("p_other", "乙城", 3, "p_guo"),
]
CITY_NODES = [node("p_city", 50, 50, rank=1), node("p_fu", 53, 54), node("p_jie", 47, 53),
              node("p_xiang", 51, 46)]


@unittest.skipIf(NODE is None, "没有 node：无法执行 viewer 的地图模型")
class DetailModelTest(unittest.TestCase):
    def test_only_direct_children_appear(self):
        """局部图只画当前容器的直接子地点：兄弟、祖先、孙辈都不进来。"""
        out = detail(book(CITY, CITY_NODES), "p_city")
        self.assertEqual([k["id"] for k in out["kids"]], ["p_fu", "p_jie", "p_yuan", "p_xiang"])
        self.assertEqual(out["path"], ["甲大陆", "甲国", "甲城"])
        self.assertEqual(out["future"], 0)

    def test_coordinates_layout_keeps_relative_direction(self):
        out = detail(book(CITY, CITY_NODES), "p_city")
        self.assertEqual(out["layout"], "coordinates")
        pos = {k["id"]: k for k in out["kids"]}
        self.assertGreater(pos["p_fu"]["lx"], 50, "甲府在主图上偏东，局部图里也在中线右边")
        self.assertLess(pos["p_jie"]["lx"], 50, "甲街偏西")
        self.assertGreater(pos["p_fu"]["ly"], 50, "甲府偏南")
        # 没有示意坐标的进「未定位」列表，不编位置
        self.assertEqual(out["unlocated"], ["p_yuan"])
        self.assertEqual(sorted(out["parts"]), ["p_fu", "p_jie", "p_xiang"])
        self.assertIn("示意坐标", out["note"])
        self.assertNotIn("甲园", out["note"])

    def test_nested_l3_can_drill_but_l4_cannot(self):
        flags = harness.run_viewer(book(CITY, CITY_NODES), """
          process.stdout.write(JSON.stringify([api.drillable('p_jie'), api.drillable('p_fu'),
            api.drillable('p_land'), api.drillable('p_nope')]));
        """)
        self.assertEqual(flags, [True, False, True, False], "嵌套 L3 与区域能展开，L4 和不存在的地点不能")
        out = detail(book(CITY, CITY_NODES), "p_city")
        self.assertEqual({k["id"]: k["isContainer"] for k in out["kids"]},
                         {"p_fu": False, "p_jie": True, "p_yuan": False, "p_xiang": False})

    def test_glyps_match_place_type(self):
        out = detail(book(CITY, CITY_NODES), "p_city")
        self.assertEqual({k["id"]: k["glyph"] for k in out["kids"]},
                         {"p_fu": "dot", "p_jie": "square", "p_yuan": "dot", "p_xiang": "square"})

    def test_parts_tile_the_frame_without_overlapping(self):
        out = detail(book(CITY, CITY_NODES), "p_city")
        self.assertLessEqual(out["partArea"], out["frameArea"] * 1.02, "同父地盘严格互斥")
        self.assertGreater(out["partArea"], out["frameArea"] * 0.8, "父级轮廓内的地盘被瓜分干净")

    def test_uniform_layout_when_nothing_has_coordinates(self):
        nodes = [node("p_city", 50, 50, rank=1)]
        out = detail(book(CITY, nodes), "p_city")
        self.assertEqual(out["layout"], "uniform")
        self.assertEqual(out["unlocated"], [])
        self.assertEqual(sorted(out["parts"]), ["p_fu", "p_jie", "p_xiang", "p_yuan"])
        self.assertIn("均匀分区", out["note"])
        spots = {(k["lx"], k["ly"]) for k in out["kids"]}
        self.assertEqual(len(spots), 4, "均匀铺开后各占一个位置")
        self.assertTrue(all(4 <= k["lx"] <= 96 and 4 <= k["ly"] <= 96 for k in out["kids"]))

    def test_single_child_falls_back_to_list(self):
        places = [p for p in CITY if p["id"] in ("p_land", "p_guo", "p_city", "p_fu")]
        out = detail(book(places, CITY_NODES), "p_city")
        self.assertEqual(out["layout"], "list")
        self.assertIsNone(out["parts"])
        self.assertIn("不画分区", out["note"])
        self.assertEqual([k["id"] for k in out["kids"]], ["p_fu"])

    def test_no_visible_children_is_stated_not_drawn(self):
        """cutoff 之后的子地点不出现，并明说「当前进度没有可见的子地点」。"""
        cut_places = [p for p in CITY if p["id"] in ("p_land", "p_guo", "p_city")]
        cut = book(cut_places, [node("p_city", 50, 50, rank=1)])
        cut["places"][2]["first_ch"] = 3
        out = detail(cut, "p_city", cutoff=20, full=book(CITY, CITY_NODES))
        self.assertEqual(out["kids"], [])
        self.assertIsNone(out["parts"])
        self.assertEqual(out["frameArea"], 0, "不画空图")
        self.assertIn("当前进度没有可见的子地点", out["note"])
        self.assertEqual(out["future"], 4)

    def test_time_slice_hides_future_children(self):
        data = book(CITY, CITY_NODES)
        data["map_layout"]["time_slices"] = [{"ch": 100, "label": "前期", "nodes": ["p_city", "p_fu"]}]
        out = detail(data, "p_city", cutoff=200, pre="api.setSlice('100');")
        self.assertEqual([k["id"] for k in out["kids"]], ["p_fu"], "切片只点名了甲府")
        out = detail(data, "p_city", cutoff=200, pre="api.setSlice('all');")
        self.assertEqual(len(out["kids"]), 4)
        # 切片章号在 cutoff 之后：这个切片本身不可选，子地点照常全显示
        out = detail(data, "p_city", cutoff=50, pre="api.setSlice('100');")
        self.assertEqual(len(out["kids"]), 4)

    def test_list_mode_and_disabled_switch(self):
        out = detail(book(CITY, CITY_NODES), "p_city", pre="api.setAtlas({ detailView: { mode: 'list' } });")
        self.assertEqual(out["layout"], "list")
        self.assertIsNone(out["parts"])

    def test_extent_and_rank_change_the_parcel_weight(self):
        """核的权重决定地盘大小：rank 1 大、rank 3 小，attrs.extent 可以顶替，有上下限。"""
        weights = harness.run_viewer(book(CITY, CITY_NODES), """
          const w = (rank, extent) => api.weight({ rank, ref: { attrs: extent == null ? {} : { extent } } });
          process.stdout.write(JSON.stringify([w(1), w(2), w(3), w(2, 1), w(2, 9), w(2, 0.01), w(2, 999)]));
        """)
        self.assertEqual(weights, [1.3, 1, 0.85, 1, 2, 0.8, 2.5])
        places = [dict(p) for p in CITY]
        next(p for p in places if p["id"] == "p_xiang")["attrs"] = {"extent": 36}
        plain, boosted = detail(book(CITY, CITY_NODES), "p_city"), detail(book(places, CITY_NODES), "p_city")
        self.assertGreater(boosted["areas"]["p_xiang"], plain["areas"]["p_xiang"] * 1.3,
                           f"extent=36 的权重 2.5：{plain['areas']['p_xiang']} → {boosted['areas']['p_xiang']}")

    def test_unknown_place_is_safe(self):
        out = detail(book(CITY, CITY_NODES), "p_nope")
        self.assertEqual(out["layout"], "list")
        self.assertEqual(out["kids"], [])


class DetailShellContractTest(unittest.TestCase):
    """抽屉壳的源码契约：这些行为发生在浏览器里，单测不做完整 DOM 仿真。"""

    def _read(self, name):
        if name == "viewer.css":
            # CSS 源已按职责拆成多个 *.css，按文件名顺序拼接后再断言
            import sys as _sys
            _sys.path.insert(0, str(ROOT / "scripts"))
            from novel_atlas.export.assets import load_css_source
            return load_css_source(ROOT / "template" / "viewer.html")
        return (ROOT / "template" / name).read_text(encoding="utf-8")

    def test_drawer_lives_in_the_map_stage(self):
        html = self._read("viewer.html")
        stage, drawer, tray = (html.index('class="map-stage"'), html.index('id="mapDrawer"'),
                               html.index('class="map-tray"'))
        self.assertTrue(stage < drawer < tray, "抽屉放在地图舞台里，只盖画布、不挡工具栏")
        self.assertIn('id="mapDrawer" hidden', html, "默认关闭")
        for part in ("mapDetailBack", "mapDetailLocate", "mapDetailClose", "mapDetailPng"):
            self.assertIn(f'id="{part}"', html)
        self.assertIn('class="md-crumbs"', html)
        self.assertIn('id="tpl-map-detail-legend"', html)

    def test_click_routes_through_one_shell(self):
        ui = self._read("70-map-ui.js")
        detail_src = self._read("72-map-detail.js")
        self.assertEqual(ui.count("activateMapNode("), 2, "定义与轻点各一处；编辑落定已收口到 mapSettleEditDrag，不再混入详情打开")
        self.assertIn("activateMapNode(mapPressNode.id)", ui, "轻点仍走统一详情入口")
        settle = ui[ui.index("function mapSettleEditDrag()"):]
        settle = settle[:settle.index("\n  }\n") + 5]
        self.assertIn("computeMapModel()", settle)
        self.assertNotIn("activateMapNode(", settle, "编辑落定（松手与双指接管）不得打开详情")
        self.assertIn("function activateMapNode(id) {\n    if (!openMapNode(id)) openMapPlace(id);", ui)
        self.assertIn("if (node && node.isContainer) mapDetailJump(id);", detail_src, "L3 根有下辖开局部图")
        self.assertIn("else mapDetailShowInfo(id, true);", detail_src, "叶子开地点详情，仍在抽屉里")
        self.assertIn("function renderMapPlace(host, id, opener)", ui, "点位详情可以画进抽屉")

    def test_detail_map_loads_no_stamp_assets(self):
        detail_src = self._read("72-map-detail.js")
        for banned in ("drawAtlasStamp", "mapAsset(", "featheredImage", "drawAtlasTerrain", "drawAtlasPaper"):
            self.assertNotIn(banned, detail_src, f"局部图不加载 stamp 素材：不该出现 {banned}")
        self.assertIn("atlas2dSurfaceMasks(items, { grid: cfg.grid, aspect: 1 })", detail_src)
        self.assertIn("atlas2dSurfaceFromMask(mask, { grid: cfg.grid })", detail_src)

    def test_keyboard_and_back(self):
        detail_src = self._read("72-map-detail.js")
        self.assertIn("if (e.key === 'Escape') { closeMapDetail(); e.preventDefault(); }", detail_src)
        self.assertIn("e.key === 'Backspace'", detail_src)
        self.assertIn("b.className = 'md-kid';", detail_src, "子地点是原生按钮：Tab 能走到、Enter 能触发")

    def test_drawer_is_a_side_panel_on_desktop_and_a_sheet_on_mobile(self):
        css = self._read("viewer.css")
        self.assertIn("width: min(600px, 92%);", css)
        mobile = css[css.index("/* 手机：底部抽屉"):]
        self.assertIn("height: 70vh; height: 70dvh;", mobile, "底部抽屉贴着视口，约 70vh")
        self.assertIn("position: fixed;", mobile)
        # 画布跟着抽屉剩余高度走，不用固定宽高比：矮抽屉里不会被截掉半截
        self.assertNotIn("aspect-ratio: 5 / 4", css)
        self.assertIn(".md-stage { position: relative; flex: 1 1 230px; min-height: 230px; }", css)

    def test_mobile_swipe_down_closes_the_drawer(self):
        detail_src = self._read("72-map-detail.js")
        self.assertIn("function bindMapDetailGesture(drawer)", detail_src)
        self.assertIn("if (e.pointerType === 'mouse') return;", detail_src, "鼠标拖拽不触发下滑关闭")
        self.assertIn("if (dy > 72) closeMapDetail();", detail_src)
        self.assertIn("bindMapDetailGesture(drawer);", detail_src)


class StampDefaultContractTest(unittest.TestCase):
    """默认宽度在绘制、碰撞框、地图编辑器三处必须共用同一个常量。"""

    def _read(self, name):
        return (ROOT / "template" / name).read_text(encoding="utf-8")

    def test_defaults_are_shared_across_draw_collision_and_editor(self):
        model, surface, ui = (self._read("50-map-model.js"),
                              self._read("60-map-surface.js"),
                              self._read("70-map-ui.js"))
        self.assertIn("const ATLAS_STAMP_DEFAULT_W = { terrain: 14, water: 10, architecture: 2.25, vegetation: 6, stamp: 4.5 };", model)
        self.assertIn("atlasStampDefaultW(asset)", model)
        self.assertIn("atlasStampDefaultW(asset)", surface)
        self.assertIn("w: atlasStampDefaultW(asset)", ui)
        for name, src in (("50", model), ("60", surface), ("70", ui)):
            self.assertNotIn("architecture: 8", src, f"{name} 仍保留旧的建筑默认宽度 8")


class TwoScaleAuditTest(unittest.TestCase):
    def _audit(self, atlas=None, places=None, nodes=None):
        data = book(places or FLAT, nodes or FLAT_NODES, atlas or {})
        return atlas_map.audit_data(data, ROOT)

    def test_defaults_pass_silently(self):
        result = self._audit()
        self.assertEqual(result["errors"], [])
        self.assertEqual(result["warnings"], [])
        self.assertEqual(result["stats"]["stampPolicy"], "landmarks")
        self.assertEqual(result["stats"]["detailView"], "pixel-field")

    def test_config_values_are_validated(self):
        result = self._audit({
            "stampPolicy": "everything", "maxPerRegion": -1,
            "regionPadding": -1,
            "detailView": {"mode": "3d", "grid": 12, "maxDepth": 9, "enabled": "yes"},
        })
        joined = "\n".join(result["errors"])
        for fragment in ("stampPolicy 必须是", "maxPerRegion 必须是非负整数",
                         "regionPadding 必须", "detailView.mode 必须是",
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

    def test_legacy_region_radius_field_is_ignored(self):
        """atlas.regionRadius 已下线：旧数据残留该字段不再校验也不报 warning。"""
        result = self._audit({"regionRadius": {"base": 20, "step": 0, "min": 5, "max": 10}})
        self.assertEqual(result["errors"], [])
        self.assertEqual(result["warnings"], [])
        self.assertNotIn("regionRadius", result["stats"])

    def test_bad_attrs_are_reported_not_fatal(self):
        places = [dict(p) for p in FLAT]
        next(p for p in places if p["id"] == "p_guo")["attrs"] = {"extent": "很大", "mainStamp": "yes"}
        joined = "\n".join(self._audit(places=places)["warnings"])
        self.assertIn("attrs.extent 应为正数", joined)
        self.assertIn("attrs.mainStamp 只认 true", joined)

    def test_oversized_building_stamp_warns(self):
        big = [{"asset": "arch_city_wall_01", "attach": "p_a", "w": 8}]
        joined = "\n".join(self._audit({"stamps": big})["warnings"])
        self.assertIn("偏大", joined)
        self.assertIn("11.2%", joined)
        self.assertIn("建议 3–5.5", joined)
        self.assertEqual(self._audit({"stamps": [{"asset": "arch_city_wall_01", "attach": "p_a", "w": STAMP_W_WARN}]})["warnings"], [],
                         "阈值边界 w=6 不提示")
        terrain = [{"asset": "terrain_peak_01", "x": 30, "y": 36, "w": 13}]
        self.assertEqual(self._audit({"stamps": terrain})["warnings"], [],
                         "地形背景件允许较大宽度")


@unittest.skipIf(NODE is None, "没有 node：无法执行 viewer 的地图模型")
class FreeCanvasTest(unittest.TestCase):
    """0–100 只限制生成；free 标记下显示、派生区域与校验都放开。"""

    def _outside_data(self, mode="free"):
        nodes = [dict(n) for n in FLAT_NODES]
        for n in nodes:
            if n["place"] == "p_a":
                n["x"], n["y"] = 128, -12
        # 不写手写 L1 轮廓：L2 像素场仍会随内容扩展到 0–100 之外
        data = book(FLAT, nodes, regions=[])
        if mode:
            data["map_layout"]["canvasMode"] = mode
        return data

    def _model(self, data):
        body = r'''
          const m = api.build();
          const a = m.nodes.find(n => n.id === 'p_a');
          process.stdout.write(JSON.stringify({
            free: api.free(), a: { x: a.x, y: a.y },
            extent: api.extent(), outside: api.outside(), layoutOutside: api.layoutOutside()
          }));
        '''
        return run(data, body)

    def test_bounded_clamps_outside_and_free_keeps_it(self):
        bounded = self._model(self._outside_data("bounded"))
        self.assertFalse(bounded["free"])
        self.assertEqual(bounded["a"]["x"], 98)
        self.assertEqual(bounded["a"]["y"], 3)
        free = self._model(self._outside_data("free"))
        self.assertTrue(free["free"])
        self.assertEqual(free["a"]["x"], 128)
        self.assertEqual(free["a"]["y"], -12)
        self.assertTrue(free["outside"])
        self.assertTrue(free["layoutOutside"])

    def test_snapshot_keeps_canvas_mode_and_export_fields(self):
        out = run(self._outside_data("free"), r'''
          api.build();
          const snap = api.snapshot();
          process.stdout.write(JSON.stringify({
            canvasMode: snap.canvasMode, mode: snap.mode, canvas: snap.canvas,
            note: snap.note, layoutOutside: api.layoutOutside()
          }));
        ''')
        self.assertEqual(out["canvasMode"], "free")
        self.assertEqual(out["mode"], "schematic")
        self.assertEqual(out["canvas"], [100, 100])
        self.assertTrue(out["note"])
        self.assertTrue(out["layoutOutside"])

    def test_surface_masks_accept_expanded_bounds(self):
        body = r'''
          const bounds = { x0: 0, y0: 0, x1: 150, y1: 100 };
          const got = api.masks([{ id: 'a', kernels: [{ x: 128, y: 50, r: 4 }], maxDistance: 4 }],
                                { grid: 150, gx: 225, gy: 150, bounds: bounds });
          const mask = got.get('a');
          process.stdout.write(JSON.stringify({ has: !!mask, cells: mask ? mask.length : 0 }));
        '''
        out = run(book(FLAT, FLAT_NODES), body)
        self.assertTrue(out["has"])
        self.assertEqual(out["cells"], 225 * 150)


class FreeCanvasAuditTest(unittest.TestCase):
    def test_outside_coords_require_free_flag(self):
        nodes = [dict(n) for n in FLAT_NODES]
        nodes[0]["x"] = 128
        data = book(FLAT, nodes)
        self.assertTrue(any("x / y 必须是 0–W / 0–H" in e
                            for e in atlas_map.audit_data(data, ROOT)["errors"]))
        data["map_layout"]["canvasMode"] = "free"
        self.assertEqual(atlas_map.audit_data(data, ROOT)["errors"], [])

    def test_bad_canvas_mode_is_rejected(self):
        data = book(FLAT, FLAT_NODES)
        data["map_layout"]["canvasMode"] = "nope"
        self.assertTrue(any("canvasMode" in e
                            for e in atlas_map.audit_data(data, ROOT)["errors"]))


if __name__ == "__main__":
    unittest.main()
