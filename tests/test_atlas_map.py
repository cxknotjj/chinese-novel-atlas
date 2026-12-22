"""地图级别审计与 apply-layout 写回。"""

import hashlib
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

FICTIONAL = ROOT / "output" / "fictional"


def P(pid, name, level, parent=None, map_layer=False):
    p = {"id": pid, "name": name, "level": level, "branch": "continent"}
    if parent:
        p["parent"] = parent
    if map_layer:
        p["map_layer"] = True
    return p


def R(rid, name, layer, shape="land", polygon=None):
    return {"id": rid, "name": name, "shape": shape, "layer": layer,
            "polygon": polygon or [[0, 0], [10, 0], [10, 10]]}


def N(place, layer, x=5, y=5):
    return {"place": place, "x": x, "y": y, "layer": layer, "rank": 1}


def layout(regions, nodes):
    return {"mode": "schematic", "canvas": [100, 100],
            "note": "示意坐标，非经纬度", "regions": regions, "nodes": nodes}


class ApplyLayoutCliTest(unittest.TestCase):
    def _book(self, td: Path) -> tuple[Path, dict]:
        book = td / "book"
        book.mkdir()
        shutil.copytree(FICTIONAL / "atlas", book / "atlas")
        spatial = json.loads((book / "atlas" / "spatial.json").read_text(encoding="utf-8"))
        layout = spatial["map_layout"]
        (book / "spatial.json").write_text(json.dumps({
            "meta": {"note": "人工证据化整理"},
            "places": [],
            "spatial_relations": spatial.get("spatial_relations") or [],
            "map_layout": layout,
        }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return book, layout

    def _run(self, book: Path, payload: Path):
        return subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "atlas_map.py"),
             "--project-root", str(ROOT), "apply-layout", "--book", str(book),
             "--in", str(payload)],
            capture_output=True, text=True, encoding="utf-8",
        )

    def _snapshot(self, book: Path):
        return {str(p.relative_to(book)): hashlib.sha256(p.read_bytes()).hexdigest()
                for p in book.rglob("*") if p.is_file()}

    def test_apply_layout_writes_atlas_and_source_spatial(self):
        with tempfile.TemporaryDirectory() as td:
            book, layout = self._book(Path(td))
            layout["nodes"][0]["x"] = 61.5
            layout["nodes"][0]["y"] = 42.5
            payload = Path(td) / "book-map-layout.json"
            payload.write_text(json.dumps({
                "schema": "novel-atlas/map-layout", "title": "测试",
                "map_layout": layout,
            }, ensure_ascii=False), encoding="utf-8")
            proc = self._run(book, payload)
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            atlas = json.loads((book / "atlas" / "spatial.json").read_text(encoding="utf-8"))
            source = json.loads((book / "spatial.json").read_text(encoding="utf-8"))
            self.assertEqual(atlas["map_layout"]["nodes"][0]["x"], 61.5)
            self.assertEqual(source["map_layout"]["nodes"][0]["x"], 61.5)
            self.assertEqual(source["meta"]["note"], "人工证据化整理")
            self.assertTrue(source["spatial_relations"] == (atlas.get("spatial_relations") or []))

    def test_invalid_layout_keeps_files_unchanged(self):
        with tempfile.TemporaryDirectory() as td:
            book, layout = self._book(Path(td))
            layout["nodes"][0]["x"] = 999
            payload = Path(td) / "bad.json"
            payload.write_text(json.dumps({"map_layout": layout}, ensure_ascii=False),
                               encoding="utf-8")
            before = self._snapshot(book)
            proc = self._run(book, payload)
            self.assertNotEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            self.assertIn("布局校验失败", proc.stdout + proc.stderr)
            self.assertEqual(self._snapshot(book), before)


class SeedNodesTest(unittest.TestCase):
    def _data(self):
        return {
            "places": [
                P("p_dalu", "大陆A", 1),
                P("p_yueguo", "甲国", 2, "p_dalu", map_layer=True),
                P("p_lanzhou", "岚州", 2, "p_yueguo"),
                P("p_jianzhou", "建州", 2, "p_yueguo"),
                P("p_xiguo", "溪国", 2, "p_dalu"),
            ],
            "map_layout": {
                "mode": "schematic", "canvas": [100, 100],
                "note": "示意坐标，非经纬度",
                "regions": [{"id": "r_yueguo", "name": "甲国", "shape": "land",
                             "layer": "p_yueguo",
                             "polygon": [[0, 0], [100, 0], [100, 100], [0, 100]]}],
                "nodes": [N("p_yueguo", "p_yueguo")],
            },
        }

    def test_seed_adds_missing_nodes_and_keeps_existing(self):
        added, skipped = atlas_map.seed_nodes(self._data(), levels=(2,), layer="p_yueguo")
        ids = {n["place"] for n in added}
        self.assertEqual(ids, {"p_lanzhou", "p_jianzhou"})
        self.assertEqual(skipped, [])
        for n in added:
            self.assertEqual(n["layer"], "p_yueguo")
            self.assertTrue(0 <= n["x"] <= 100 and 0 <= n["y"] <= 100)

    def test_seed_does_not_touch_other_layers(self):
        data = self._data()
        data["map_layout"]["regions"].append(R("r_dalu", "大陆A", "p_dalu"))
        data["map_layout"]["nodes"].append(N("p_dalu", "p_dalu"))
        added, _ = atlas_map.seed_nodes(data, levels=(2,), layer="p_yueguo")
        self.assertNotIn("p_xiguo", {n["place"] for n in added})


class SpatialAuditTest(unittest.TestCase):
    def test_audit_reports_and_aggregates_spatial_relation_errors(self):
        """地图审计也查 spatial_relations，且一条记录只报一条聚合 error。"""
        data = {
            "meta": {"chapters": 5},
            "places": [P("p_a", "甲地", 1)],
            "entities": [],
            "spatial_relations": [
                {"from": "p_a", "to": "p_ghost"},
                {"id": "sr_ok", "s": "p_ghost", "t": "p_a", "kind": "direction",
                 "value": "north_of", "confidence": "high", "first_ch": 1,
                 "evidence": {"ch": 1, "quote": "甲在乙北"}},
            ],
            "map_layout": layout([R("r_a", "甲地", "p_a")], [N("p_a", "p_a")]),
        }
        result = atlas_map.audit_data(data, ROOT)
        bad = [e for e in result["errors"] if "空间关系" in e]
        self.assertEqual(len(bad), 2, result["errors"])
        self.assertIn("缺少 id", bad[0])
        self.assertIn("起点不存在", bad[0])
        self.assertIn("kind 越界", bad[0])
        self.assertIn("sr_ok", bad[1])
        self.assertIn("起点不存在", bad[1])


class MapLayerAuditTest(unittest.TestCase):
    def test_clean_layers_have_no_warnings(self):
        data = {
            "places": [
                P("p_dalu", "大陆A", 1),
                P("p_yueguo", "甲国", 2, "p_dalu", map_layer=True),
                P("p_lingguo", "邻国A", 2, "p_dalu"),
                P("p_sea", "某海域", 1),
                P("p_mijing", "某秘境", 2, "p_sea", map_layer=True),
            ],
            "map_layout": layout(
                [R("r_yueguo", "甲国", "p_yueguo", polygon=[[0, 0], [40, 0], [40, 40], [0, 40]]),
                 R("r_sea", "某海域", "p_sea", "sea", [[0, 50], [100, 50], [100, 100], [0, 100]]),
                 R("r_mijing", "某秘境", "p_mijing", "void",
                   [[50, 0], [90, 0], [90, 40], [50, 40]])],
                [N("p_yueguo", "p_yueguo"), N("p_lingguo", "p_yueguo", 45, 5),
                 N("p_sea", "p_sea", 5, 60), N("p_mijing", "p_mijing", 60, 5)]),
        }
        data["entities"] = [{"id": "e_qixuanmen", "name": "甲宗", "type": "org"}]
        data["map_layout"]["political_regions"] = [{
            "id": "pr_qixuanmen", "org": "e_qixuanmen", "name": "甲宗",
            "layer": "p_yueguo", "places": ["p_yueguo", "p_lingguo"],
            "polygon": [[10, 10], [30, 10], [30, 30], [10, 30]],
            "color": "#8A6A4A", "opacity": 0.16, "label_at": [20, 40],
        }]
        result = atlas_map.audit_data(data, ROOT)
        self.assertEqual(result["errors"], [])
        self.assertEqual(result["warnings"], [])
        self.assertEqual(result["stats"].get("political_regions"), 1)

    def test_political_region_references_are_checked(self):
        data = {
            "places": [P("p_dalu", "大陆A", 1)],
            "entities": [{"id": "e_qixuanmen", "name": "甲宗", "type": "org"}],
            "map_layout": layout([], [N("p_dalu", "p_dalu")]),
        }
        data["map_layout"]["political_regions"] = [{
            "id": "pr_bad", "org": "e_ghost", "layer": "p_ghost",
            "places": ["p_ghost"], "polygon": [[0, 0], [1, 1]],
        }]
        result = atlas_map.audit_data(data, ROOT)
        joined = "\n".join(result["errors"])
        self.assertIn("org 指向不存在的实体", joined)
        self.assertIn("places 指向不存在的 place", joined)
        self.assertIn("layer 指向不存在的 place", joined)
        self.assertIn("polygon 至少 3 个", joined)

    def test_org_claim_without_political_region_warns(self):
        """L1/L2 地点点名了 org，却没有势力面覆盖时，审计要提示漏图。"""
        data = {
            "places": [
                P("p_dalu", "大陆A", 1),
                P("p_yueguo", "甲国", 2, "p_dalu"),
            ],
            "entities": [{"id": "e_guilingmen", "name": "鬼灵门", "type": "org"}],
            "map_layout": layout(
                [R("r_dalu", "大陆A", "p_dalu")],
                [N("p_dalu", "p_dalu"), N("p_yueguo", "p_dalu")]),
        }
        data["places"][1]["attrs"] = {"阵营": "鬼灵门"}
        # 没有 political_regions 字段：可选能力未启用，不提示
        self.assertFalse(any("归属线索" in w
                             for w in atlas_map.audit_data(data, ROOT)["warnings"]))

        # 已启用势力面，但没有覆盖甲国：应提示漏图
        data["map_layout"]["political_regions"] = [{
            "id": "pr_x", "org": "e_guilingmen", "name": "鬼灵门",
            "layer": "p_dalu", "places": ["p_dalu"],
            "polygon": [[10, 10], [30, 10], [30, 30], [10, 30]],
        }]
        joined = "\n".join(atlas_map.audit_data(data, ROOT)["warnings"])
        self.assertIn("归属线索", joined)
        self.assertIn("甲国", joined)

        # 覆盖后不再提示
        data["map_layout"]["political_regions"][0]["places"] = ["p_yueguo"]
        joined = "\n".join(atlas_map.audit_data(data, ROOT)["warnings"])
        self.assertNotIn("归属线索", joined)

    def test_layer_hierarchy_warnings(self):
        data = {
            "places": [
                P("p_dalu", "大陆A", 1),
                P("p_yueguo", "甲国", 2, "p_dalu"),
                P("p_lingguo", "邻国A", 2, "p_dalu"),
            ],
            "map_layout": layout(
                [R("r_yueguo", "甲国大陆", "p_yueguo")],
                [N("p_yueguo", "p_yueguo"), N("p_lingguo", "p_lingguo")]),
        }
        result = atlas_map.audit_data(data, ROOT)
        joined = "\n".join(result["warnings"])
        self.assertIn("区域名应与层根同名", joined)
        self.assertIn("未标 map_layer", joined)
        self.assertIn("只有 1 个节点且没有区域", joined)


    def test_region_layer_must_be_l1_or_l2(self):
        """区域面只支持 L1/L2：layer 指到 L3 一定画不出来，审计应报 error 而不是静默丢弃。"""
        data = {
            "places": [
                P("p_dalu", "大陆A", 1),
                P("p_yueguo", "甲国", 2, "p_dalu"),
                P("p_cheng", "某城", 3, "p_yueguo"),
            ],
            "map_layout": layout(
                [R("r_cheng", "某城", "p_cheng"),
                 R("r_yueguo", "甲国", "p_yueguo")],
                [N("p_yueguo", "p_yueguo")]),
        }
        result = atlas_map.audit_data(data, ROOT)
        joined = "\n".join(result["errors"])
        self.assertIn("只支持 L1/L2", joined)
        self.assertIn("r_cheng", joined)
        self.assertIn("p_cheng", joined)
        # L1/L2 的区域不应被牵连
        self.assertEqual(len(result["errors"]), 1)


class SpatialSyncCliTest(unittest.TestCase):
    def _book(self, td: Path) -> Path:
        book = td / "book"
        book.mkdir()
        shutil.copytree(FICTIONAL / "atlas", book / "atlas")
        sp = json.loads((book / "atlas" / "spatial.json").read_text(encoding="utf-8"))
        (book / "spatial.json").write_text(json.dumps({
            "meta": {"note": "人工证据化整理"},
            "places": [{"id": "p_manual", "name": "手工地点"}],
            "spatial_relations": sp.get("spatial_relations") or [],
            "map_layout": sp["map_layout"],
        }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return book

    def _run(self, book: Path, *args):
        return subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "atlas_map.py"),
             "--project-root", str(ROOT), "spatial-sync", "--book", str(book), *args],
            capture_output=True, text=True, encoding="utf-8")

    @staticmethod
    def _snapshot(book: Path):
        return {str(p.relative_to(book)): hashlib.sha256(p.read_bytes()).hexdigest()
                for p in book.rglob("*") if p.is_file()}

    def test_sync_writes_atlas_and_manifest_preserving_root(self):
        from novel_atlas.store import _count, _sha
        with tempfile.TemporaryDirectory() as td:
            book = self._book(Path(td))
            root_path = book / "spatial.json"
            root = json.loads(root_path.read_text(encoding="utf-8"))
            root["map_layout"]["nodes"][0]["x"] = 61.5
            root_path.write_text(json.dumps(root, ensure_ascii=False, indent=2) + "\n",
                                 encoding="utf-8")
            proc = self._run(book)
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            root_after = json.loads(root_path.read_text(encoding="utf-8"))
            atlas = json.loads((book / "atlas" / "spatial.json").read_text(encoding="utf-8"))
            manifest = json.loads(
                (book / "atlas" / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(root_after["meta"], root["meta"])
            self.assertEqual(root_after["places"], root["places"])
            self.assertEqual(root_after["map_layout"]["nodes"][0]["x"], 61.5)
            self.assertEqual(atlas["map_layout"]["nodes"][0]["x"], 61.5)
            self.assertEqual(atlas["spatial_relations"], root["spatial_relations"])
            self.assertEqual(manifest["slices"]["spatial"],
                             {"file": "spatial.json", "count": _count(atlas),
                              "sha256": _sha(atlas)})
            # 幂等：再跑一次产物逐字节一致
            atlas_bytes = (book / "atlas" / "spatial.json").read_bytes()
            manifest_bytes = (book / "atlas" / "manifest.json").read_bytes()
            proc = self._run(book)
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            self.assertEqual((book / "atlas" / "spatial.json").read_bytes(), atlas_bytes)
            self.assertEqual((book / "atlas" / "manifest.json").read_bytes(), manifest_bytes)

    def test_validation_failure_keeps_files_unchanged(self):
        with tempfile.TemporaryDirectory() as td:
            book = self._book(Path(td))
            root_path = book / "spatial.json"
            root = json.loads(root_path.read_text(encoding="utf-8"))
            root["map_layout"]["nodes"][0]["x"] = 999
            root_path.write_text(json.dumps(root, ensure_ascii=False, indent=2) + "\n",
                                 encoding="utf-8")
            before = self._snapshot(book)
            proc = self._run(book)
            self.assertNotEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            self.assertIn("校验失败，未写回任何文件", proc.stdout + proc.stderr)
            self.assertEqual(self._snapshot(book), before)

    def test_missing_root_spatial_errors(self):
        with tempfile.TemporaryDirectory() as td:
            book = Path(td) / "book"
            book.mkdir()
            shutil.copytree(FICTIONAL / "atlas", book / "atlas")
            before = self._snapshot(book)
            proc = self._run(book)
            self.assertNotEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            self.assertIn("找不到书根 spatial.json", proc.stdout + proc.stderr)
            self.assertEqual(self._snapshot(book), before)

    def test_build_flag_rebuilds_page(self):
        with tempfile.TemporaryDirectory() as td:
            book = self._book(Path(td))
            proc = self._run(book, "--build")
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            self.assertTrue((book / "index.html").is_file())


class GeometryOptionalAuditTest(unittest.TestCase):
    def _data(self):
        return {
            "places": [
                P("p_land", "大陆A", 1),
                P("p_a", "甲城", 3, "p_land"),
                P("p_b", "甲街", 4, "p_a"),
                P("p_c", "乙城", 3, "p_land"),
            ],
            "entities": [{"id": "e_org", "name": "甲宗", "type": "org"}],
            "map_layout": {
                "mode": "schematic", "canvas": [100, 100],
                "note": "示意坐标，非经纬度",
                "regions": [{"id": "r_land", "name": "大陆A", "shape": "land",
                             "layer": "p_land"}],
                "nodes": [N("p_a", "p_land", 30, 30), N("p_b", "p_land", 31, 31),
                          N("p_c", "p_land", 60, 40)],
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
            },
        }

    def test_missing_geometry_warns_not_errors(self):
        result = atlas_map.audit_data(self._data(), ROOT)
        self.assertEqual(result["errors"], [])
        joined = "\n".join(result["warnings"])
        self.assertIn("regions[0]（r_land）未写 polygon", joined)
        self.assertIn("political_regions[0] 未写 polygon", joined)
        self.assertIn("terrain.ridges[0] 未写 points", joined)
        self.assertIn("terrain.rivers[0] 未写 points", joined)
        self.assertIn("terrain.lakes[0] 未写 polygon", joined)
        self.assertIn("atlas.stamps[0] 只有 layer、未写 x/y", joined)
        self.assertEqual(joined.count("map_organic.py --all 生成"), 6)

    def test_unresolvable_or_written_bad_geometry_still_errors(self):
        data = self._data()
        lay = data["map_layout"]
        lay["regions"][0].pop("layer")
        lay["political_regions"][0]["places"] = ["p_ghost"]
        lay["atlas"]["stamps"].append({"asset": "terrain_peak_01"})
        lay["terrain"]["ridges"][0]["points"] = [[1, 1]]
        joined = "\n".join(atlas_map.audit_data(data, ROOT)["errors"])
        self.assertIn("regions[0].polygon 至少 3 个", joined)
        self.assertIn("political_regions[0].polygon 至少 3 个", joined)
        self.assertIn("atlas.stamps[1] 无 attach 时 x/y", joined)
        self.assertIn("terrain.ridges[0] points 至少需要 2 个点", joined)

    def test_empty_political_places_still_requires_polygon(self):
        data = self._data()
        data["map_layout"]["political_regions"][0]["places"] = []
        joined = "\n".join(atlas_map.audit_data(data, ROOT)["errors"])
        self.assertIn("political_regions[0].polygon 至少 3 个", joined)


if __name__ == "__main__":
    unittest.main()
