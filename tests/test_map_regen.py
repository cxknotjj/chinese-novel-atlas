import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import _bootstrap  # noqa: E402,F401
import _map_viewer_harness as harness  # noqa: E402
import atlas_map  # noqa: E402
from novel_atlas.map.regen import regenerate_map_layout  # noqa: E402
from novel_atlas.map.overlap import region_contains  # noqa: E402
from novel_atlas.store import _count, _sha  # noqa: E402


def place(pid, name, level, parent=None):
    p = {"id": pid, "name": name, "level": level, "branch": "continent"}
    if parent:
        p["parent"] = parent
    return p


def node(pid, x, y, layer, rank=2, label=True):
    return {"place": pid, "x": x, "y": y, "layer": layer, "rank": rank, "label": label}


def region(rid, name, layer, polygon, shape="land"):
    return {"id": rid, "name": name, "shape": shape, "layer": layer, "polygon": polygon}


def rect(x0, y0, x1, y1):
    return [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]


class MapRegenTest(unittest.TestCase):
    def _fixture(self):
        places = [
            place("p_land", "甲洲", 1), place("p_other", "乙洲", 1),
            place("p_a", "甲城", 3, "p_land"), place("p_a1", "甲街", 4, "p_a"),
            place("p_a2", "甲巷", 4, "p_a"),
            place("p_b", "乙城", 3, "p_land"), place("p_c", "丙城", 3, "p_other"),
            place("p_c1", "丙寨", 4, "p_c"), place("p_c2", "丙巷", 4, "p_c"),
        ]
        layout = {
            "mode": "schematic", "canvas": [100, 100], "note": "示意坐标，非经纬度",
            "regions": [
                region("r_land", "甲洲", "p_land", rect(5, 5, 45, 45)),
                region("r_sub", "甲城", "p_land", rect(8, 8, 25, 25)),
                region("r_other", "乙洲", "p_other", rect(55, 55, 95, 95)),
            ],
            "nodes": [
                node("p_a", 15, 15, "p_land", 1), node("p_a1", 18, 18, "p_land", 3, False),
                node("p_a2", 16, 20, "p_land", 3, False),
                node("p_b", 35, 35, "p_land", 2), node("p_c", 75, 75, "p_other", 1),
                node("p_c1", 78, 78, "p_other", 3, False),
                node("p_c2", 76, 80, "p_other", 3, False),
            ],
            "terrain": {
                "ridges": [{"name": "甲洲山脉", "points": [[10, 10], [20, 12]], "width": 1.8,
                            "region": "r_land"}],
                "rivers": [{"name": "甲河", "points": [[12, 30], [16, 35]], "width": 1.2}],
                "lakes": [{"name": "甲湖", "polygon": rect(25, 25, 30, 30), "region": "r_land"}],
            },
            "routes": [{"s": "p_a", "t": "p_b", "kind": "road", "label": "甲路",
                        "curve": [[20, 20], [30, 30]]}],
            "political_regions": [{
                "id": "pr_a", "org": "e_org", "name": "甲宗", "layer": "p_land",
                "places": ["p_a", "p_a1"], "polygon": rect(10, 10, 20, 20),
                "label_at": [15, 15],
            }],
            "atlas": {
                "title": {"text": "测试", "x": 5, "y": 10, "size": 3.0, "direction": "vertical",
                          "sealCh": "测"},
                "seal": {"ch": "测"},
                "stamps": [
                    {"asset": "arch_city_wall_01", "attach": "p_a", "w": 3},
                    {"asset": "terrain_far_02", "x": 20, "y": 20, "w": 12, "layer": "p_land"},
                ],
                "markers": {"p_a": "city"},
            },
        }
        data = {
            "meta": {"title": "测试书", "chapters": 10},
            "entities": [{"id": "e_org", "name": "甲宗", "type": "org"}],
            "places": places, "relations": [], "spatial_relations": [],
            "map_layout": layout,
        }
        return places, layout, data

    def test_regenerate_is_deterministic_and_seed_changes_geometry(self):
        places, layout, _ = self._fixture()
        a = regenerate_map_layout(layout, places, seed="alpha")
        b = regenerate_map_layout(layout, places, seed="alpha")
        c = regenerate_map_layout(layout, places, seed="beta")
        self.assertEqual(a, b)
        self.assertNotEqual([(n["x"], n["y"]) for n in a["nodes"]],
                            [(n["x"], n["y"]) for n in c["nodes"]])
        self.assertNotEqual([r["polygon"] for r in a["regions"]],
                            [r["polygon"] for r in c["regions"]])
        self.assertNotEqual(a["terrain"], c["terrain"])
        self.assertNotEqual(a["routes"], c["routes"])

    def test_preserves_semantics_and_produces_valid_geometry(self):
        places, layout, data = self._fixture()
        before = json.dumps(layout, ensure_ascii=False, sort_keys=True)
        out = regenerate_map_layout(layout, places, seed="alpha")
        self.assertEqual(json.dumps(layout, ensure_ascii=False, sort_keys=True), before,
                         "不应修改入参 layout")
        self.assertEqual([(n["place"], n["layer"], n["rank"], n["label"]) for n in out["nodes"]],
                         [(n["place"], n["layer"], n["rank"], n["label"]) for n in layout["nodes"]])
        self.assertEqual([(r["id"], r["name"], r["shape"], r["layer"]) for r in out["regions"]],
                         [(r["id"], r["name"], r["shape"], r["layer"]) for r in layout["regions"]])
        self.assertEqual([(r["s"], r["t"], r["kind"], r["label"]) for r in out["routes"]],
                         [(r["s"], r["t"], r["kind"], r["label"]) for r in layout["routes"]])
        self.assertEqual(out["atlas"]["stamps"][0]["attach"], "p_a")
        self.assertEqual(out["atlas"]["stamps"][0]["asset"], "arch_city_wall_01")

        for n in out["nodes"]:
            self.assertTrue(0 <= n["x"] <= 100 and 0 <= n["y"] <= 100, n)
        for r in out["regions"]:
            self.assertIn(len(r["polygon"]), (180, 360))
            self.assertTrue(r.get("parts"))
            la = r.get("label_at")
            if la is not None:
                self.assertTrue(0 <= la[0] <= 100 and 0 <= la[1] <= 100, la)
        reg_by_id = {r["id"]: r for r in out["regions"]}
        self.assertEqual(len(reg_by_id["r_land"]["polygon"]), 360, "L1 仍 360 点")
        self.assertEqual(len(reg_by_id["r_sub"]["polygon"]), 180, "非 L1 子区域 180 点")
        for n in out["nodes"]:
            target = "r_other" if n["layer"] == "p_other" else "r_land"
            self.assertTrue(region_contains(reg_by_id[target], n["x"], n["y"]),
                            f"{n['place']} 应落在 {target} 内")
        for item in out["terrain"]["ridges"] + out["terrain"]["rivers"]:
            self.assertGreaterEqual(len(item["points"]), 2)
            for x, y in item["points"]:
                self.assertTrue(0 <= x <= 100 and 0 <= y <= 100, item)
            self.assertIn(item["region"], reg_by_id)
        lake = out["terrain"]["lakes"][0]
        self.assertGreaterEqual(len(lake["polygon"]), 3)
        for x, y in lake["polygon"]:
            self.assertTrue(0 <= x <= 100 and 0 <= y <= 100, lake)
        self.assertLessEqual(len(out["routes"][0].get("curve") or []), 6)
        pr = out["political_regions"][0]
        self.assertEqual(len(pr["polygon"]), 180, "势力面用 L2 档 180 点有机底形")
        self.assertNotIn("parts", pr, "势力面固定单环、无岛链")
        for x, y in pr["polygon"]:
            self.assertTrue(0 <= x <= 100 and 0 <= y <= 100, pr)
        by_place = {n["place"]: n for n in out["nodes"]}
        for pid in ("p_a", "p_a1", "p_a2"):
            n = by_place[pid]
            self.assertTrue(region_contains(pr, n["x"], n["y"]),
                            f"势力面应包裹 places 及后代 {pid}")
        free = out["atlas"]["stamps"][1]
        self.assertTrue(region_contains(reg_by_id["r_land"], free["x"], free["y"]))

        data = dict(data, map_layout=out)
        report = atlas_map.audit_data(data, ROOT)
        self.assertEqual(report["errors"], [])
        self.assertFalse([w for w in report["warnings"]
                          if "区块" in w or "节点" in w], report["warnings"])

    def test_political_region_wraps_subtree_of_listed_places(self):
        places = [place("p_land", "甲洲", 1), place("p_guo", "甲国", 2, "p_land"),
                  place("p_city", "甲城", 3, "p_guo"), place("p_hall", "甲殿", 4, "p_city"),
                  place("p_other", "乙城", 3, "p_land")]
        nodes = [node("p_guo", 30, 30, "p_land"), node("p_city", 34, 32, "p_land"),
                 node("p_hall", 36, 35, "p_land"), node("p_other", 80, 80, "p_land")]
        layout = {"mode": "schematic", "canvas": [100, 100], "note": "示意坐标，非经纬度",
                  "regions": [region("r_land", "甲洲", "p_land", rect(5, 5, 95, 95))],
                  "nodes": nodes,
                  "political_regions": [{"id": "pr_guo", "org": "e_org", "name": "甲盟",
                                         "layer": "p_land", "places": ["p_guo"]}]}
        out = regenerate_map_layout(layout, places, seed="pol")
        pr = out["political_regions"][0]
        self.assertEqual(len(pr["polygon"]), 180)
        self.assertEqual(len(pr["polygon"]), len({tuple(p) for p in pr["polygon"]}),
                         "单环无岛链")
        by_place = {n["place"]: n for n in out["nodes"]}
        for pid in ("p_guo", "p_city", "p_hall"):
            n = by_place[pid]
            self.assertTrue(region_contains(pr, n["x"], n["y"]),
                            f"places 为 L2 无节点时也应包裹后代 {pid}")
        self.assertTrue(region_contains(pr, pr["label_at"][0], pr["label_at"][1]))
        self.assertEqual(regenerate_map_layout(layout, places, seed="pol")["political_regions"][0],
                         pr, "同种子结果可复现")

    @unittest.skipIf(harness.NODE is None, "没有 node：无法执行 viewer 的地图模型")
    def test_l2_region_stays_single_part_and_clear_of_sibling_branches(self):
        places = [
            place("p_land", "甲洲", 1),
            place("p_fudi", "甲福地", 2, "p_land"),
            place("p_sheng", "圣殿", 3, "p_fudi"),
            place("p_feng", "高峰", 3, "p_fudi"),
            place("p_qiu", "土丘", 3, "p_fudi"),
            place("p_sheng1", "圣殿偏殿", 4, "p_sheng"),
            place("p_dong", "乙洞天", 2, "p_land"),
            place("p_nuan", "暖谷", 3, "p_land"),
            place("p_huang", "荒山", 3, "p_land"),
            place("p_huang1", "荒山小径", 4, "p_huang"),
            place("p_bing", "冰原", 3, "p_land"),
            place("p_bing1", "冰原小屋", 4, "p_bing"),
        ]
        nodes = [
            node("p_fudi", 30, 30, "p_land", 1), node("p_sheng", 31, 30, "p_land", 1),
            node("p_feng", 32, 31, "p_land", 2), node("p_qiu", 29, 31, "p_land", 2),
            node("p_sheng1", 31, 29, "p_land", 3, False),
            node("p_dong", 30, 29, "p_land", 2), node("p_nuan", 29, 30, "p_land", 2),
            node("p_huang", 31, 32, "p_land", 2), node("p_huang1", 32, 32, "p_land", 3, False),
            node("p_bing", 28, 29, "p_land", 2), node("p_bing1", 28, 28, "p_land", 3, False),
        ]
        layout = {
            "mode": "schematic", "canvas": [100, 100], "note": "示意坐标，非经纬度",
            "regions": [region("r_land", "甲洲", "p_land", rect(5, 5, 95, 95))],
            "nodes": nodes, "terrain": {}, "routes": [], "atlas": {"markers": {}},
        }
        data = {"meta": {"title": "测试书", "chapters": 10}, "entities": [],
                "places": places, "relations": [], "spatial_relations": [],
                "map_layout": layout}
        out = regenerate_map_layout(layout, places, seed="l2-cluster")
        data["map_layout"] = out
        report = atlas_map.audit_data(data, ROOT)
        self.assertEqual(report["errors"], [])
        self.assertFalse([w for w in report["warnings"] if "区块" in w or "节点" in w],
                         report["warnings"])
        got = harness.run_viewer(data, r'''
          const m = api.build();
          const r = m.regions.find(x => x.layer === 'p_fudi');
          const bm = r ? api.blockMetrics(r.id) : null;
          process.stdout.write(JSON.stringify({
            found: !!r,
            parts: r ? (r.parts || []).length : 0,
            holes: r ? (r.holes || []).length : 0,
            overlaps: bm && bm.nodeOverlaps ? bm.nodeOverlaps.length : -1,
            nodes: m.nodes.map(n => ({ id: n.id, x: n.x, y: n.y }))
          }));
        ''')
        self.assertTrue(got["found"])
        self.assertEqual(got["parts"], 1, "L2 区块不应被兄弟分支节点切成多块")
        self.assertEqual(got["holes"], 0, "L2 区块不应被兄弟分支节点挖洞")
        self.assertEqual(got["overlaps"], 0, "L2 区块不应覆盖同父其他分支节点")
        pos = {n["id"]: (n["x"], n["y"]) for n in got["nodes"]}
        for child, parent in (("p_sheng1", "p_sheng"), ("p_huang1", "p_huang"),
                              ("p_bing1", "p_bing")):
            self.assertLessEqual(
                ((pos[child][0] - pos[parent][0]) ** 2
                 + (pos[child][1] - pos[parent][1]) ** 2) ** 0.5, 2.3,
                f"L4 节点 {child} 应贴近父级锚点 {parent}")

    def test_sibling_nodes_are_scattered_not_grid_aligned(self):
        places = [place("p_land", "甲洲", 1)]
        nodes = []
        for i in range(15):
            pid = f"p_n{i}"
            places.append(place(pid, f"地点{i}", 3, "p_land"))
            nodes.append(node(pid, 10 + i, 10 + i, "p_land", 2))
        layout = {
            "mode": "schematic", "canvas": [100, 100], "note": "示意坐标，非经纬度",
            "regions": [region("r_land", "甲洲", "p_land", rect(5, 5, 95, 95))],
            "nodes": nodes, "terrain": {}, "routes": [], "atlas": {"markers": {}},
        }
        out = regenerate_map_layout(layout, places, seed="scatter")
        pos = [(n["x"], n["y"]) for n in out["nodes"]]
        self.assertEqual(len(set(pos)), len(pos))
        self.assertLessEqual(max(Counter(x for x, _ in pos).values()), 2, "不应出现规则竖列")
        self.assertLessEqual(max(Counter(y for _, y in pos).values()), 2, "不应出现规则横排")
        nearest = []
        for i, (x, y) in enumerate(pos):
            nearest.append(min(((x - ox) ** 2 + (y - oy) ** 2) ** 0.5
                               for j, (ox, oy) in enumerate(pos) if i != j))
        self.assertGreater(len({round(d, 1) for d in nearest}), 5, "相邻间距应自然变化而非等距")

    def test_cli_all_writes_atlas_and_rebuilds_page(self):
        src = ROOT / "output" / "fictional"
        with tempfile.TemporaryDirectory() as tmp:
            book = Path(tmp) / "fictional"
            shutil.copytree(src, book)
            before = json.loads((book / "atlas" / "spatial.json").read_text(encoding="utf-8"))
            done = subprocess.run(
                [sys.executable, str(ROOT / "scripts" / "map_organic.py"),
                 "--book", str(book), "--seed", "cli-test", "--all", "--json"],
                cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(done.returncode, 0, done.stderr)
            result = json.loads(done.stdout)
            self.assertTrue(result["ok"] and result["full"] and result["built"])
            after = json.loads((book / "atlas" / "spatial.json").read_text(encoding="utf-8"))
            self.assertNotEqual([(n["x"], n["y"]) for n in before["map_layout"]["nodes"]],
                                [(n["x"], n["y"]) for n in after["map_layout"]["nodes"]])
            manifest = json.loads((book / "atlas" / "manifest.json").read_text(encoding="utf-8"))
            spatial = manifest["slices"]["spatial"]
            self.assertEqual(spatial["count"], _count(after))
            self.assertEqual(spatial["sha256"], _sha(after))
            self.assertTrue((book / "index.html").is_file())
            check = subprocess.run(
                [sys.executable, str(ROOT / "scripts" / "validate.py"), "--book", str(book)],
                cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(check.returncode, 0, check.stdout + check.stderr)


class MissingGeometryRegenTest(unittest.TestCase):
    def test_regen_fills_omitted_geometry_and_clears_warnings(self):
        places = [
            place("p_land", "大陆A", 1),
            place("p_a", "甲城", 3, "p_land"),
            place("p_b", "甲街", 4, "p_a"),
            place("p_c", "乙城", 3, "p_land"),
        ]
        layout = {
            "mode": "schematic", "canvas": [100, 100], "note": "示意坐标，非经纬度",
            "regions": [{"id": "r_land", "name": "大陆A", "shape": "land",
                         "layer": "p_land"}],
            "nodes": [node("p_a", 30, 30, "p_land"),
                      node("p_b", 31, 31, "p_land", 3),
                      node("p_c", 60, 40, "p_land")],
            "terrain": {
                "ridges": [{"name": "甲山", "width": 2.0, "region": "r_land"}],
                "rivers": [{"name": "甲河", "region": "r_land"}],
                "lakes": [{"name": "甲湖", "region": "r_land"}],
            },
            "political_regions": [{
                "id": "pr_x", "org": "e_org", "name": "甲宗", "layer": "p_land",
                "places": ["p_a", "p_b"], "color": "#888", "opacity": 0.2,
            }],
            "atlas": {
                "title": {"text": "测试", "direction": "vertical"},
                "seal": {"ch": "测"},
                "stamps": [{"asset": "terrain_peak_01", "layer": "p_land"}],
            },
        }
        data = {"places": places, "entities": [{"id": "e_org", "name": "甲宗", "type": "org"}],
                "map_layout": layout}
        before = atlas_map.audit_data(data, ROOT)
        self.assertEqual(before["errors"], [])
        self.assertTrue(any("map_organic.py --all" in w for w in before["warnings"]))

        out = regenerate_map_layout(layout, places, seed="geo-test", asset_types={})
        self.assertGreaterEqual(len(out["regions"][0]["polygon"]), 3)
        self.assertIn("parts", out["regions"][0])
        pr = out["political_regions"][0]
        self.assertGreaterEqual(len(pr["polygon"]), 3)
        self.assertIsNotNone(pr.get("label_at"))
        for coll, key, n in (("ridges", "points", 2), ("rivers", "points", 2),
                             ("lakes", "polygon", 3)):
            self.assertGreaterEqual(len(out["terrain"][coll][0][key]), n, coll)
        stamp = out["atlas"]["stamps"][0]
        self.assertIsNotNone(stamp.get("x"))
        self.assertIsNotNone(stamp.get("y"))
        self.assertTrue(0 <= stamp["x"] <= 100 and 0 <= stamp["y"] <= 100)

        data["map_layout"] = out
        after = atlas_map.audit_data(data, ROOT)
        self.assertEqual(after["errors"], [])
        self.assertFalse(any("map_organic.py --all" in w for w in after["warnings"]),
                         after["warnings"])

    def test_missing_polygon_allowed_when_descendant_has_node(self):
        places = [place("p_land", "大陆A", 1), place("p_guo", "甲国", 2, "p_land"),
                  place("p_city", "甲城", 3, "p_guo")]
        layout = {
            "mode": "schematic", "canvas": [100, 100], "note": "示意坐标，非经纬度",
            "regions": [], "nodes": [node("p_city", 30, 30, "p_land")],
            "political_regions": [{"id": "pr_x", "org": "e_org", "name": "甲宗",
                                   "places": ["p_guo"]}],
        }
        data = {"places": places,
                "entities": [{"id": "e_org", "name": "甲宗", "type": "org"}],
                "map_layout": layout}
        rep = atlas_map.audit_data(data, ROOT)
        self.assertEqual(rep["errors"], [])
        self.assertTrue(any("未写 polygon" in w for w in rep["warnings"]), rep["warnings"])


class AllL1L2RegionsRegenTest(unittest.TestCase):
    """L1/L2 有坐标节点即产生区块：--all 排点与局部冲突挪移同口径。"""

    def test_all_mode_generates_leaf_l2_region_containing_itself(self):
        places = [place("p_land", "甲洲", 1)]
        nodes = []
        for i in range(5):
            lid = f"p_leaf{i}"
            places.append(place(lid, f"孤城{i}", 2, "p_land"))
            nodes.append(node(lid, 15 + i * 8, 30, "p_land"))
        places.append(place("p_fudi", "甲福地", 2, "p_land"))
        places.append(place("p_city", "甲城", 3, "p_fudi"))
        nodes.append(node("p_fudi", 70, 70, "p_land"))
        nodes.append(node("p_city", 72, 72, "p_land"))
        layout = {"mode": "schematic", "canvas": [100, 100], "note": "示意坐标，非经纬度",
                  "regions": [], "nodes": nodes, "routes": [], "terrain": {}}
        out = regenerate_map_layout(layout, places, seed="leaf-l2", asset_types={})
        by_layer = {r.get("layer"): r for r in out["regions"]}
        pos = {n["place"]: n for n in out["nodes"]}
        for i in range(5):
            lid = f"p_leaf{i}"
            self.assertIn(lid, by_layer, f"叶子 L2 {lid} 在 --all 后必须有区块")
            self.assertEqual(by_layer[lid]["layer"], lid)
            self.assertTrue(region_contains(by_layer[lid], pos[lid]["x"], pos[lid]["y"]),
                            f"叶子 L2 区块须包住自身节点：{lid}")
        data = {"meta": {"title": "测试书", "chapters": 10}, "entities": [],
                "places": places, "relations": [], "spatial_relations": [], "map_layout": out}
        after = atlas_map.audit_data(data, ROOT)
        self.assertEqual(after["errors"], [], after["errors"])

    def test_relocate_with_only_region_ids_only_moves_conflicts_of_those_regions(self):
        from novel_atlas.map.regen import _relocate_foreign_overlaps
        # p_b1、p_b2：无父 L2（外部节点相对彼此均非子树），各自节点放在对方区块中心附近
        places = [place("p_b1", "区块一", 2), place("p_b2", "区块二", 2),
                  place("p_other1", "外点一", 3), place("p_other2", "外点二", 3)]
        nodes = [node("p_b1", 20, 20, "p_b1"), node("p_other1", 20.5, 20.5, "p_b1"),
                 node("p_b2", 70, 70, "p_b2"), node("p_other2", 70.5, 70.5, "p_b2")]
        # 为 p_b1 / p_b2 手写固定底形，避免局部鼓包依赖
        poly1 = rect(14, 14, 26, 26)
        poly2 = rect(64, 64, 76, 76)
        layout = {"mode": "schematic", "canvas": [100, 100], "note": "示意坐标，非经纬度",
                  "regions": [region("r_b1", "区块一", "p_b1", poly1),
                              region("r_b2", "区块二", "p_b2", poly2)],
                  "nodes": nodes}
        # 让 r_b1 归属 p_b1 而 p_other1 父级为另一个 L1，使其属于 r_b1 禁入节点：
        # 直接给 p_other1 / p_other2 设独立 L1 父级太绕；这里改用 _relocate_foreign_overlaps 的禁入口径：
        # 无父归属地点时所有非子树节点都是 forbidden。把 r_b1 / r_b2 分别 layer 到无父的 p_b1 / p_b2 即可。
        by_id = {p["id"]: p for p in places}
        _relocate_foreign_overlaps(layout, places, by_id, seed="x", only_region_ids={"r_b1"})
        n1 = next(n for n in layout["nodes"] if n["place"] == "p_other1")
        n2 = next(n for n in layout["nodes"] if n["place"] == "p_other2")
        self.assertFalse(region_contains(layout["regions"][0], n1["x"], n1["y"]),
                         "only_region_ids 指定的 r_b1 内冲突外部节点应被挪出")
        self.assertEqual((n2["x"], n2["y"]), (70.5, 70.5),
                         "非指定区块 r_b2 内的冲突节点不应被挪动")


    def test_relocate_validates_rounded_coordinates_not_raw_float(self):
        import math
        from types import SimpleNamespace
        from unittest.mock import patch
        from novel_atlas.map import regen
        # 左边界 X0=29.99；候选 cx=29.97 在界外通过检查，但 _r(29.97)=30.0 落回界内；
        # 固定 base_ang 使每轮 ax 都停回 30.0，旧代码 4 轮后仍卡在多边形内。
        ang = math.acos(-0.012)
        places = [place("p_a", "甲", 2), place("p_b", "乙", 3)]
        by_id = {p["id"]: p for p in places}
        poly = rect(29.99, 10.0, 70.0, 120.0)
        lay = {"mode": "schematic", "canvas": [100, 200], "note": "x",
               "regions": [region("r_a", "甲", "p_a", poly)],
               "nodes": [node("p_a", 90, 100, "p_a"), node("p_b", 30.0, 50.0, "p_a")]}
        fake_rng = SimpleNamespace(uniform=lambda a, b: ang)
        with patch("novel_atlas.map.regen.random.Random", return_value=fake_rng):
            regen._relocate_foreign_overlaps(lay, places, by_id, seed="round")
        nb = next(n for n in lay["nodes"] if n["place"] == "p_b")
        self.assertFalse(region_contains(lay["regions"][0], nb["x"], nb["y"]),
                         f"落盘坐标 ({nb['x']}, {nb['y']}) 不应仍在区块内")


    def test_relocate_does_not_ping_pong_between_two_foreign_regions(self):
        from novel_atlas.map import regen
        # 两个相邻同父其他分支区块 r_l（左）与 r_r（右），中间留一条宽 0.4 的窄缝；
        # 节点 p_b 起点落在 r_l 内。若候选只避开「当前盖住它的区块」，会跨过窄缝掉进 r_r 来回振荡；
        # 正确行为是避开所有禁入区块（窄缝外上方/下方空旷区也可去），最终不落在任一禁入区块内。
        places = [place("p_a", "区块甲", 2), place("p_c", "区块丙", 2), place("p_b", "外部点", 3)]
        by_id = {p["id"]: p for p in places}
        poly_l = rect(20, 20, 40, 60)
        poly_r = rect(40.4, 20, 60, 60)
        lay = {"mode": "schematic", "canvas": [100, 100], "note": "x",
               "regions": [region("r_l", "区块甲", "p_a", poly_l),
                           region("r_r", "区块丙", "p_c", poly_r)],
               "nodes": [node("p_a", 30, 40, "p_a"), node("p_c", 50, 40, "p_c"),
                         node("p_b", 39.9, 40, "p_b")]}
        # 把 r_l / r_r 的中心位置都放远避免互相干扰：p_a 在 30,40 属 r_l 子树；p_b 属独立外部点（父非 p_a/p_c）
        # _region_forbidden_nodes 对 parent_id 非 None（这里 p_a、p_c 无 parent → parent_id None）会把所有非子树节点列为 forbidden！
        # 因此给 p_a / p_c 设共同父级 p_l1，p_b 也挂到 p_l1 下，保证只有 r_l / r_r 是彼此的同父其他分支区块。
        places.append(place("p_l1", "父洲", 1))
        by_id = {p["id"]: p for p in places}
        by_id["p_a"]["parent"] = "p_l1"
        by_id["p_c"]["parent"] = "p_l1"
        by_id["p_b"]["parent"] = "p_l1"
        lay["nodes"].append(node("p_l1", 5, 5, "p_l1"))
        lay["regions"].append(region("r_l1", "父洲", "p_l1", rect(0, 0, 100, 100)))
        # 随机种子跑 20 次，每次都应落在 r_l 和 r_r 之外
        for sd in range(20):
            import copy
            cur = copy.deepcopy(lay)
            regen._relocate_foreign_overlaps(cur, places, by_id, seed=sd, only_region_ids={"r_l"})
            nb = next(n for n in cur["nodes"] if n["place"] == "p_b")
            self.assertFalse(region_contains(cur["regions"][0], nb["x"], nb["y"]),
                             f"seed={sd} 仍在 r_l 内：({nb['x']}, {nb['y']})")
            self.assertFalse(region_contains(cur["regions"][1], nb["x"], nb["y"]),
                             f"seed={sd} 被推进了另一个禁入区块 r_r：({nb['x']}, {nb['y']})")


if __name__ == "__main__":
    unittest.main()
