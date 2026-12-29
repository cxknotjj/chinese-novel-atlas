"""map_layout 骨架：节点枚举 / 画布 / 全量新建与增量对齐 / CLI 与覆盖审计。"""

import copy
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import atlas_map  # noqa: E402
from novel_atlas.map.skeleton import (_estimate_canvas,  # noqa: E402
                                     build_skeleton, enumerate_nodes)
from novel_atlas.map.spatial_io import write_spatial  # noqa: E402
from novel_atlas.store import (ALL_DOMAINS, AtlasStore, _count, _sha,  # noqa: E402
                               write_atlas)

FICTIONAL = ROOT / "output" / "fictional"


def P(pid, name, level, parent=None, **kw):
    p = {"id": pid, "name": name, "level": level, "branch": "continent"}
    if parent:
        p["parent"] = parent
    p.update(kw)
    return p


class SkeletonUnitTest(unittest.TestCase):
    def _places(self):
        return [
            P("p_land", "甲洲", 1),
            P("p_lone", "孤海", 1),
            P("p_a", "甲城", 2, "p_land"),
            P("p_a1", "甲山", 3, "p_a"),
            P("p_a2", "甲巷", 4, "p_a1"),
            P("p_v", "虚节点", 3, "p_a", virtual=True),
            P("p_orphan", "无根地", 3),
        ]

    def test_enumeration_skips_virtual_and_l1_with_children(self):
        layout = build_skeleton(self._places(), {"title": "测试书"})
        nodes = {n["place"]: n for n in layout["nodes"]}
        self.assertEqual(set(nodes), {"p_lone", "p_a", "p_a1", "p_a2", "p_orphan"})
        self.assertEqual(nodes["p_lone"]["layer"], "p_lone")
        self.assertEqual(nodes["p_a"]["layer"], "p_land")
        self.assertEqual(nodes["p_a1"]["layer"], "p_land")
        self.assertEqual(nodes["p_a2"]["layer"], "p_land")
        self.assertEqual(nodes["p_orphan"]["layer"], "p_orphan")
        self.assertEqual(nodes["p_a2"]["rank"], 3, "L4 的 rank 应为 3")
        for pid in ("p_lone", "p_a", "p_a1", "p_orphan"):
            self.assertEqual(nodes[pid]["rank"], 2)
        for n in nodes.values():
            self.assertIs(n["label"], True)
            self.assertNotIn("marker", n)
            self.assertNotIn("stamp", n)

    def test_canvas_formula_and_override(self):
        self.assertEqual(_estimate_canvas(80), [100, 100])
        self.assertEqual(_estimate_canvas(217), [160, 100])
        self.assertEqual(_estimate_canvas(513), [250, 100])
        self.assertEqual(_estimate_canvas(100000), [1000, 100])
        places = self._places()
        layout = build_skeleton(places, {"title": "测试书"}, canvas=[160, 100])
        self.assertEqual(layout["canvas"], [160, 100])
        for n in layout["nodes"]:
            self.assertEqual((n["x"], n["y"]), (80, 50), "占位坐标应在画布中心")

    def test_fresh_defaults_include_atlas_visuals(self):
        places = self._places() + [P("p_county", "乙县", 2, "p_land", map_layer=True)]
        layout = build_skeleton(places, {"title": "测试书"})
        self.assertEqual(layout["mode"], "schematic")
        self.assertEqual(layout["canvasMode"], "bounded")
        self.assertIn("示意", layout["note"])
        self.assertIn("非经纬度", layout["note"])
        self.assertEqual(layout["regions"], [])
        self.assertEqual(layout["routes"], [])
        self.assertEqual(layout["terrain"], {})
        atlas = layout["atlas"]
        self.assertEqual(atlas["title"], {"text": "测试书", "direction": "vertical"})
        self.assertEqual(atlas["seal"], {"ch": "测"})
        self.assertNotIn("x", atlas["seal"])
        self.assertNotIn("y", atlas["seal"])
        self.assertIn("compass", atlas)
        self.assertIn("disclaimer", atlas)
        self.assertEqual(atlas["titleByLayer"]["p_land"],
                         {"text": "甲洲舆图", "sealCh": "洲"})
        self.assertIn("p_county", atlas["titleByLayer"])
        self.assertNotIn("stamps", atlas)

    def test_fresh_discards_existing(self):
        existing = {
            "mode": "schematic", "canvas": [240, 100], "note": "旧说明",
            "regions": [{"id": "r_old", "name": "甲", "shape": "land", "layer": "p_land",
                         "polygon": [[0, 0], [1, 0], [1, 1]]}],
            "nodes": [{"place": "p_old", "x": 1, "y": 1, "layer": "p_land"}],
            "terrain": {"ridges": [{"name": "旧山", "points": [[1, 1], [2, 2]]}]},
            "routes": [{"s": "p_a", "t": "p_a1", "kind": "road"}],
            "atlas": {"stamps": [{"asset": "terrain_peak_01", "attach": "p_a"}],
                      "title": {"text": "旧标题"}},
        }
        layout = build_skeleton(self._places(), {"title": "新书"}, existing=existing, fresh=True)
        self.assertEqual(layout["canvas"], [100, 100])
        self.assertEqual(layout["terrain"], {})
        self.assertEqual(layout["routes"], [])
        self.assertEqual(layout["atlas"]["title"]["text"], "新书")
        self.assertNotIn("stamps", layout["atlas"])
        self.assertTrue(all(n["place"] != "p_old" for n in layout["nodes"]))

    def _existing(self):
        return {
            "mode": "schematic", "canvas": [240, 100], "canvasMode": "free",
            "note": "自定义说明（示意）",
            "regions": [{"id": "r_old", "name": "甲", "shape": "land", "layer": "p_land",
                         "polygon": [[0, 0], [240, 0], [240, 100], [0, 100]]}],
            "nodes": [{"place": "p_a", "x": 20, "y": 30, "layer": "p_land", "rank": 1,
                       "label": False, "marker": "none"},
                      {"place": "p_old", "x": 1, "y": 1, "layer": "p_land", "rank": 2}],
            "terrain": {"ridges": [{"name": "旧山", "region": "r_land"},
                                   {"name": "旧山2", "points": [[1, 1], [2, 2]]}]},
            "routes": [{"s": "p_a", "t": "p_a1", "kind": "road", "label": "旧路"}],
            "political_regions": [{"id": "pr_a", "org": "e_a", "places": ["p_a"]}],
            "time_slices": [{"ch": 3, "label": "早期"}],
            "detailView": {"mode": "list"},
            "custom_top": {"keep": True},
            "atlas": {"title": {"text": "旧标题", "direction": "vertical"},
                      "stamps": [{"asset": "terrain_peak_01", "layer": "p_land"}],
                      "stampPolicy": "all"},
        }

    def test_incremental_keeps_existing_nodes_and_every_other_field(self):
        """已有 map_layout 时默认增量对齐：这是「编排过又补了地点」的书不丢手工坐标的依据。"""
        existing = self._existing()
        before = copy.deepcopy(existing)
        layout = build_skeleton(self._places(), {"title": "测试书"}, existing=existing)
        self.assertEqual(existing, before, "build_skeleton 不应修改入参")
        self.assertEqual(layout["canvas"], [240, 100], "未传 canvas 时保留旧画布")
        self.assertEqual(layout["canvasMode"], "free")
        self.assertEqual(layout["regions"], existing["regions"], "regions 一律不动")
        nodes = {n["place"]: n for n in layout["nodes"]}
        # p_old 的地点已不存在：删掉；p_lone / p_orphan 所在层没有多边形也没有同层节点：不补
        self.assertEqual(set(nodes), {"p_a", "p_a1", "p_a2"})
        self.assertEqual(nodes["p_a"], existing["nodes"][0],
                         "已有节点条目（坐标、rank、label、自定义键）原样保留")
        for pid, rank in (("p_a1", 2), ("p_a2", 3)):
            self.assertEqual((nodes[pid]["layer"], nodes[pid]["rank"], nodes[pid]["label"]),
                             ("p_land", rank, True))
        self.assertNotEqual((nodes["p_a1"]["x"], nodes["p_a1"]["y"]), (20, 30))
        for key in ("terrain", "routes", "political_regions", "time_slices",
                    "note", "detailView", "custom_top"):
            self.assertEqual(layout[key], existing[key], key)
        self.assertEqual(layout["atlas"]["title"], existing["atlas"]["title"])
        self.assertEqual(layout["atlas"]["stamps"], existing["atlas"]["stamps"])
        self.assertEqual(layout["atlas"]["stampPolicy"], "all")
        self.assertIn("compass", layout["atlas"], "缺的默认视觉键要补齐")
        self.assertIn("seal", layout["atlas"])

        overridden = build_skeleton(self._places(), {"title": "测试书"},
                                    existing=existing, canvas=[160, 100])
        self.assertEqual(overridden["canvas"], [160, 100])

    def test_incremental_is_idempotent_and_keeps_coordinates(self):
        places = self._places()
        first = build_skeleton(places, {"title": "测试书"})
        second = build_skeleton(places, {"title": "测试书"}, existing=first)
        self.assertEqual(second, first)
        for i, n in enumerate(first["nodes"]):
            n["x"], n["y"] = 10 + i, 20 + i
        again = build_skeleton(places, {"title": "测试书"}, existing=first)
        self.assertEqual(again["nodes"], first["nodes"], "已编排的坐标不能被重置")

    def test_empty_places_and_meta_fallback(self):
        layout = build_skeleton([], {})
        self.assertEqual(layout["nodes"], [])
        self.assertEqual(layout["canvas"], [100, 100])
        self.assertEqual(layout["atlas"]["title"]["text"], "地图")
        self.assertEqual(layout["atlas"]["seal"], {"ch": "地"})
        self.assertNotIn("titleByLayer", layout["atlas"])

    def test_invalid_canvas_rejected(self):
        with self.assertRaises(ValueError):
            build_skeleton(self._places(), {"title": "书"}, canvas=[10, 100])

    def test_enumerate_keeps_input_order(self):
        places = self._places()
        nodes = enumerate_nodes(places, [100, 100])
        self.assertEqual([n["place"] for n in nodes],
                         ["p_lone", "p_a", "p_a1", "p_a2", "p_orphan"])


class CoverageAuditTest(unittest.TestCase):
    def _data(self):
        places = [
            P("p_land", "甲洲", 1),
            P("p_lone", "孤海", 1),
            P("p_a", "甲城", 2, "p_land"),
            P("p_r", "乙州", 2, "p_land"),
            P("p_b", "甲山", 3, "p_a"),
            P("p_c", "甲巷", 3, "p_a"),
            P("p_d", "甲院", 4, "p_c"),
            P("p_v", "虚节点", 3, "p_a", virtual=True),
        ]
        layout = {
            "mode": "schematic", "canvas": [100, 100], "note": "示意坐标，非经纬度",
            "regions": [{"id": "r_r", "name": "乙州", "shape": "land", "layer": "p_r",
                         "polygon": [[0, 0], [10, 0], [10, 10]]}],
            "nodes": [
                {"place": "p_a", "x": 20, "y": 20, "layer": "p_land", "rank": 2},
                {"place": "p_b", "x": 30, "y": 30, "layer": "p_land", "rank": 2},
            ],
        }
        return {"places": places, "entities": [], "map_layout": layout}

    def test_uncovered_places_reported_as_one_summary_warning(self):
        result = atlas_map.audit_data(self._data(), ROOT)
        self.assertEqual(result["errors"], [])
        hits = [w for w in result["warnings"] if "地图未覆盖" in w]
        self.assertEqual(len(hits), 1, result["warnings"])
        msg = hits[0]
        self.assertIn("地图未覆盖 3 个地点（L1 1 / L2 0 / L3 1 / L4 1）", msg)
        self.assertIn("p_lone", msg)
        self.assertIn("p_c", msg)
        self.assertIn("p_d", msg)
        self.assertNotIn("p_v", msg, "virtual 地点不计入")
        self.assertNotIn("p_a", msg)
        self.assertIn("atlas_map.py skeleton", msg)

    def test_region_layer_and_nodes_cover_everything(self):
        data = self._data()
        data["map_layout"]["nodes"] += [
            {"place": "p_lone", "x": 60, "y": 20, "layer": "p_lone", "rank": 2},
            {"place": "p_c", "x": 40, "y": 40, "layer": "p_land", "rank": 2},
            {"place": "p_d", "x": 41, "y": 41, "layer": "p_land", "rank": 3},
        ]
        result = atlas_map.audit_data(data, ROOT)
        self.assertFalse(any("地图未覆盖" in w for w in result["warnings"]))
        # 把 p_c 从节点里拿掉、改由区域 layer 覆盖，也不算未覆盖
        data["map_layout"]["nodes"] = [n for n in data["map_layout"]["nodes"]
                                       if n["place"] != "p_c"]
        data["map_layout"]["regions"].append(
            {"id": "r_c", "name": "甲巷", "shape": "land", "layer": "p_c",
             "polygon": [[30, 30], [45, 30], [45, 45], [30, 45]]})
        result = atlas_map.audit_data(data, ROOT)
        self.assertFalse(any("地图未覆盖" in w for w in result["warnings"]))

    def test_many_uncovered_truncates_examples(self):
        places = [P("p_land", "甲洲", 1)] + [
            P(f"p_x{i:02d}", f"地点{i}", 3, "p_land") for i in range(10)]
        layout = {"mode": "schematic", "canvas": [100, 100], "note": "示意坐标，非经纬度",
                  "regions": [], "nodes": []}
        msg = next(w for w in atlas_map.audit_data(
            {"places": places, "entities": [], "map_layout": layout}, ROOT)["warnings"]
            if "地图未覆盖" in w)
        self.assertIn("地图未覆盖 10 个地点", msg)
        self.assertIn("…", msg)
        self.assertIn("p_x00", msg)
        self.assertNotIn("p_x08", msg)
        self.assertNotIn("p_x09", msg)

    def test_fresh_skeleton_has_no_coverage_warning(self):
        places = self._data()["places"]
        layout = build_skeleton(places, {"title": "测试"})
        data = {"places": places, "entities": [], "map_layout": layout}
        result = atlas_map.audit_data(data, ROOT)
        self.assertFalse(any("地图未覆盖" in w for w in result["warnings"]))


class SkeletonCliTest(unittest.TestCase):
    def _book(self, td: Path) -> Path:
        book = td / "book"
        book.mkdir()
        shutil.copytree(FICTIONAL / "atlas", book / "atlas")
        sp = json.loads((book / "atlas" / "spatial.json").read_text(encoding="utf-8"))
        (book / "spatial.json").write_text(json.dumps({
            "meta": {"note": "人工证据化整理"},
            "places": [],
            "spatial_relations": sp.get("spatial_relations") or [],
            "map_layout": sp["map_layout"],
        }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return book

    def _run(self, book: Path, *args):
        return subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "atlas_map.py"), *args, "--book", str(book)],
            capture_output=True, text=True, encoding="utf-8")

    @staticmethod
    def _snapshot(book: Path):
        return {str(p.relative_to(book)): p.read_bytes() for p in book.rglob("*") if p.is_file()}

    def test_preview_writes_nothing(self):
        with tempfile.TemporaryDirectory() as td:
            book = self._book(Path(td))
            before = self._snapshot(book)
            proc = self._run(book, "skeleton", "--json")
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            result = json.loads(proc.stdout)
            self.assertFalse(result["applied"])
            self.assertFalse(result["fresh"])
            self.assertEqual(result["nodes"], 5)
            self.assertEqual(result["by_level"],
                             {"L1": 0, "L2": 1, "L3": 4, "L4": 0})
            self.assertEqual(result["canvas"], [100, 100])
            self.assertIn("terrain", result["preserved"])
            self.assertIn("regions", result["preserved"])
            # 有下辖的 L1 由区块承载：样例里它的节点按枚举规则移除
            self.assertEqual((result["added"], result["removed"], result["skipped"]),
                             ([], ["p_dongyu"], []))
            self.assertEqual(self._snapshot(book), before)

    def test_apply_keeps_existing_nodes_and_every_other_field(self):
        with tempfile.TemporaryDirectory() as td:
            book = self._book(Path(td))
            before_root = json.loads((book / "spatial.json").read_text(encoding="utf-8"))
            before_atlas = json.loads(
                (book / "atlas" / "spatial.json").read_text(encoding="utf-8"))
            proc = self._run(book, "skeleton", "--apply", "--json")
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            result = json.loads(proc.stdout)
            self.assertTrue(result["applied"])
            self.assertEqual((result["root"], result["atlas"]),
                             (str(book / "spatial.json"), str(book / "atlas" / "spatial.json")))
            root = json.loads((book / "spatial.json").read_text(encoding="utf-8"))
            atlas = json.loads(
                (book / "atlas" / "spatial.json").read_text(encoding="utf-8"))
            manifest = json.loads(
                (book / "atlas" / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(root["meta"], before_root["meta"])
            self.assertEqual(root["places"], before_root["places"])
            self.assertEqual(root["spatial_relations"], before_root["spatial_relations"])
            kept = {n["place"]: n for n in before_atlas["map_layout"]["nodes"]
                    if n["place"] != "p_dongyu"}
            self.assertEqual({n["place"]: n for n in root["map_layout"]["nodes"]}, kept,
                             "已有节点条目逐字段保留")
            self.assertEqual(root["map_layout"]["regions"],
                             before_atlas["map_layout"]["regions"], "regions 不动")
            self.assertEqual(root["map_layout"]["nodes"], atlas["map_layout"]["nodes"])
            self.assertEqual(atlas["spatial_relations"],
                             before_atlas.get("spatial_relations") or [])
            self.assertEqual(manifest["slices"]["spatial"],
                             {"file": "spatial.json", "count": _count(atlas),
                              "sha256": _sha(atlas)})
            # 语义/美术字段保留，缺的默认视觉键补齐
            old_ml = before_atlas["map_layout"]
            self.assertEqual(atlas["map_layout"]["terrain"], old_ml["terrain"])
            self.assertEqual(atlas["map_layout"]["atlas"]["stamps"],
                             old_ml["atlas"]["stamps"])
            self.assertIn("compass", atlas["map_layout"]["atlas"])

    def test_apply_adds_new_place_next_to_its_parent(self):
        """编排过又补了地点：只补缺失节点，已有坐标一个不动。"""
        with tempfile.TemporaryDirectory() as td:
            book = self._book(Path(td))
            before = json.loads((book / "spatial.json").read_text(encoding="utf-8"))
            data = AtlasStore(book, needs=ALL_DOMAINS).data
            data["places"].append({"id": "p_new", "name": "新地点", "level": 3,
                                   "branch": "continent", "parent": "p_qingyunshan",
                                   "first_ch": 3, "desc": "", "attrs": {}})
            write_atlas(book, data)
            proc = self._run(book, "skeleton", "--apply", "--json")
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            result = json.loads(proc.stdout)
            self.assertEqual((result["added"], result["skipped"]), (["p_new"], []))
            after = json.loads((book / "spatial.json").read_text(encoding="utf-8"))
            old_nodes = {n["place"]: n for n in before["map_layout"]["nodes"] if n["place"] != "p_dongyu"}
            new_nodes = {n["place"]: n for n in after["map_layout"]["nodes"]}
            self.assertEqual({pid: new_nodes[pid] for pid in old_nodes}, old_nodes)
            added = new_nodes["p_new"]
            self.assertEqual((added["layer"], added["rank"], added["label"]), ("p_dongyu", 2, True))
            self.assertNotIn((added["x"], added["y"]), {(n["x"], n["y"]) for n in old_nodes.values()})

    def test_fresh_resets_layout_and_uses_canvas(self):
        with tempfile.TemporaryDirectory() as td:
            book = self._book(Path(td))
            proc = self._run(book, "skeleton", "--fresh", "--canvas", "160x100",
                             "--apply", "--json")
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            result = json.loads(proc.stdout)
            self.assertTrue(result["fresh"])
            self.assertEqual((result["added"], result["removed"], result["skipped"]), ([], [], []))
            root = json.loads((book / "spatial.json").read_text(encoding="utf-8"))
            ml = root["map_layout"]
            self.assertEqual(ml["canvas"], [160, 100])
            self.assertEqual(ml["regions"], [])
            self.assertEqual(ml["routes"], [])
            self.assertEqual(ml["terrain"], {})
            self.assertNotIn("stamps", ml["atlas"])
            self.assertEqual(ml["atlas"]["title"]["text"], "青云签到三十年")
            self.assertEqual(ml["atlas"]["seal"]["ch"], "青")
            self.assertIn("p_dongyu", ml["atlas"]["titleByLayer"])

    def test_rebuild_keeps_existing_canvas(self):
        with tempfile.TemporaryDirectory() as td:
            book = self._book(Path(td))
            root = json.loads((book / "spatial.json").read_text(encoding="utf-8"))
            root["map_layout"]["canvas"] = [240, 100]
            (book / "spatial.json").write_text(
                json.dumps(root, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            proc = self._run(book, "skeleton", "--apply", "--json")
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            result = json.loads(proc.stdout)
            self.assertEqual(result["canvas"], [240, 100])
            with_root = json.loads((book / "spatial.json").read_text(encoding="utf-8"))
            self.assertEqual(with_root["map_layout"]["canvas"], [240, 100])

    def test_bad_canvas_is_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            book = self._book(Path(td))
            before = self._snapshot(book)
            proc = self._run(book, "skeleton", "--canvas", "abc", "--apply")
            self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
            self.assertIn("--canvas", proc.stdout + proc.stderr)
            self.assertEqual(self._snapshot(book), before)


if __name__ == "__main__":
    unittest.main()
