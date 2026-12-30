"""地图入口 atlas_map.py：审计、骨架、同步、底形、重排的 CLI 契约与节点落位。"""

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
from novel_atlas import schema as na_schema  # noqa: E402
from novel_atlas.map.seed import seed_nodes  # noqa: E402
from novel_atlas.map.skeleton import enumerate_nodes  # noqa: E402
from novel_atlas.store import ALL_DOMAINS, AtlasStore, _count, _sha, write_atlas  # noqa: E402

FICTIONAL = ROOT / "output" / "fictional"
ATLAS_MAP = str(ROOT / "scripts" / "atlas_map.py")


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


def run_map(*args, cwd=None):
    return subprocess.run([sys.executable, ATLAS_MAP, *args], cwd=cwd,
                          capture_output=True, text=True, encoding="utf-8")


def copy_book(td: Path, with_root_spatial: bool = True) -> Path:
    """把样例书复制进临时目录；with_root_spatial 时按流程补一份书根 spatial.json。"""
    book = Path(td) / "fictional"
    shutil.copytree(FICTIONAL, book)
    if with_root_spatial:
        sp = json.loads((book / "atlas" / "spatial.json").read_text(encoding="utf-8"))
        (book / "spatial.json").write_text(json.dumps({
            "meta": {"note": "人工证据化整理"},
            "places": [],
            "spatial_relations": sp.get("spatial_relations") or [],
            "map_layout": sp["map_layout"],
        }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return book


def snapshot(book: Path) -> dict:
    return {str(p.relative_to(book)): p.read_bytes() for p in book.rglob("*") if p.is_file()}


class ApplyLayoutCliTest(unittest.TestCase):
    def _run(self, book: Path, payload: Path):
        return run_map("apply-layout", "--book", str(book), "--in", str(payload))

    def _snapshot(self, book: Path):
        return {str(p.relative_to(book)): hashlib.sha256(p.read_bytes()).hexdigest()
                for p in book.rglob("*") if p.is_file()}

    def test_apply_layout_writes_atlas_and_source_spatial(self):
        with tempfile.TemporaryDirectory() as td:
            book = copy_book(Path(td))
            layout = json.loads((book / "spatial.json").read_text(encoding="utf-8"))["map_layout"]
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
            book = copy_book(Path(td))
            layout = json.loads((book / "spatial.json").read_text(encoding="utf-8"))["map_layout"]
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
    """seed_nodes 是 skeleton 增量对齐的落位实现：只补不覆盖，层内没有锚点就跳过。"""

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

    def _wanted(self, data):
        ml = data["map_layout"]
        return enumerate_nodes(data["places"], ml["canvas"])

    def test_seed_adds_missing_nodes_around_parent_and_skips_anchorless(self):
        data = self._data()
        before = json.dumps(data["map_layout"]["nodes"], ensure_ascii=False)
        added, skipped = seed_nodes(data["map_layout"], data["places"], self._wanted(data))
        self.assertEqual({n["place"] for n in added}, {"p_lanzhou", "p_jianzhou"})
        # 溪国的父级没有节点、所在层既没有多边形也没有同层节点：没有锚点，跳过并说明
        self.assertEqual([pid for pid, _why in skipped], ["p_xiguo"])
        self.assertIn("锚点", skipped[0][1])
        for n in added:
            self.assertEqual((n["layer"], n["rank"], n["label"]), ("p_dalu", 2, True))
            self.assertTrue(0 <= n["x"] <= 100 and 0 <= n["y"] <= 100, n)
            self.assertGreaterEqual(((n["x"] - 5) ** 2 + (n["y"] - 5) ** 2) ** 0.5, 4.5)
        self.assertNotEqual({(n["x"], n["y"]) for n in added}, {(5, 5)})
        # 只补不覆盖：现有节点原样不动
        self.assertEqual(json.dumps(data["map_layout"]["nodes"], ensure_ascii=False), before)

    def test_seed_falls_back_to_layer_polygon_then_sibling_nodes(self):
        data = self._data()
        ml = data["map_layout"]
        # 层里有多边形：父级没有节点的地点落在多边形内
        ml["regions"].append(R("r_dalu", "大陆A", "p_dalu",
                               polygon=[[0, 60], [40, 60], [40, 100], [0, 100]]))
        added, skipped = seed_nodes(ml, data["places"], self._wanted(data))
        self.assertEqual(skipped, [])
        xiguo = next(n for n in added if n["place"] == "p_xiguo")
        self.assertTrue(0 <= xiguo["x"] <= 40 and 60 <= xiguo["y"] <= 100, xiguo)

        # 没有多边形：以同层已有节点为锚点
        ml["regions"].pop()
        data["places"].append(P("p_linjuo", "邻国", 2, "p_dalu"))
        ml["nodes"].append(N("p_linjuo", "p_dalu", 70, 80))
        added, skipped = seed_nodes(ml, data["places"], self._wanted(data))
        self.assertEqual(skipped, [])
        xiguo = next(n for n in added if n["place"] == "p_xiguo")
        self.assertGreaterEqual(((xiguo["x"] - 70) ** 2 + (xiguo["y"] - 80) ** 2) ** 0.5, 4.5)
        self.assertLessEqual(((xiguo["x"] - 70) ** 2 + (xiguo["y"] - 80) ** 2) ** 0.5, 45)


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


class NodeMarkerAuditTest(unittest.TestCase):
    def test_node_marker_only_allows_none(self):
        data = {"places": [P("p_a", "甲地", 1), P("p_b", "乙地", 1)],
                "map_layout": layout([R("r_a", "甲地", "p_a")],
                                     [dict(N("p_a", "p_a"), marker="none"),
                                      dict(N("p_b", "p_b"), marker="city")])}
        errors = atlas_map.audit_data(data, ROOT)["errors"]
        self.assertTrue(any("nodes[1].marker" in e for e in errors), errors)
        self.assertFalse(any("nodes[0].marker" in e for e in errors), errors)

    def test_legacy_atlas_markers_ignored(self):
        data = {"places": [P("p_a", "甲地", 1)],
                "map_layout": dict(layout([R("r_a", "甲地", "p_a")], [N("p_a", "p_a")]),
                                   atlas={"markers": {"p_ghost": "none"}})}
        errors = atlas_map.audit_data(data, ROOT)["errors"]
        self.assertFalse(any("markers" in e for e in errors), errors)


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
        return run_map("spatial-sync", "--book", str(book), *args)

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

    def test_build_flag_with_json_keeps_stdout_one_json(self):
        """--build 会拉起 build.py 子进程：它的输出不能混进 --json 的 stdout。"""
        with tempfile.TemporaryDirectory() as td:
            book = self._book(Path(td))
            proc = self._run(book, "--build", "--json")
            self.assertEqual(proc.returncode, 0, proc.stderr[-400:])
            doc = json.loads(proc.stdout)
            self.assertEqual(doc["command"], "atlas_map spatial-sync")
            self.assertEqual(doc["root"], str(book / "spatial.json"))
            self.assertTrue((book / "index.html").is_file())


class OrganicRegenCliTest(unittest.TestCase):
    """底形与整图重生成：organic 只动 regions[]，regen 写回两份 spatial 并重建页面。"""

    def test_organic_only_rewrites_the_named_regions_in_place(self):
        with tempfile.TemporaryDirectory() as td:
            book = copy_book(Path(td))
            atlas_bytes = (book / "atlas" / "spatial.json").read_bytes()
            before = json.loads((book / "spatial.json").read_text(encoding="utf-8"))
            proc = run_map("organic", "--book", str(book), "--regions", "r_dongyu", "--json")
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            doc = json.loads(proc.stdout)
            after = json.loads((book / "spatial.json").read_text(encoding="utf-8"))
            self.assertEqual(doc["changed"], ["r_dongyu"])
            self.assertEqual(doc["path"], str(book / "spatial.json"))
            self.assertEqual(doc["regions"], len(after["map_layout"]["regions"]))
            self.assertEqual(after["map_layout"]["nodes"], before["map_layout"]["nodes"])
            old, new = (next(r for r in ml["map_layout"]["regions"] if r["id"] == "r_dongyu")
                        for ml in (before, after))
            self.assertNotEqual(new, old)
            # organic 只写它读到的那一份：atlas/spatial.json 原样不动
            self.assertEqual((book / "atlas" / "spatial.json").read_bytes(), atlas_bytes)

    def test_regen_writes_atlas_and_rebuilds_page(self):
        with tempfile.TemporaryDirectory() as td:
            book = copy_book(Path(td))
            before = json.loads((book / "atlas" / "spatial.json").read_text(encoding="utf-8"))
            proc = run_map("regen", "--book", str(book), "--seed", "cli-test", "--json")
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            result = json.loads(proc.stdout)
            self.assertTrue(result["ok"] and result["built"])
            after = json.loads((book / "atlas" / "spatial.json").read_text(encoding="utf-8"))
            self.assertEqual((result["nodes"], result["regions"]),
                             (len(after["map_layout"]["nodes"]),
                              len(after["map_layout"]["regions"])))
            self.assertNotEqual([(n["x"], n["y"]) for n in before["map_layout"]["nodes"]],
                                [(n["x"], n["y"]) for n in after["map_layout"]["nodes"]])
            manifest = json.loads(
                (book / "atlas" / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest["slices"]["spatial"],
                             {"file": "spatial.json", "count": _count(after),
                              "sha256": _sha(after)})
            self.assertTrue((book / "spatial.json").is_file())
            self.assertTrue((book / "index.html").is_file())
            check = subprocess.run(
                [sys.executable, str(ROOT / "scripts" / "validate.py"), "--book", str(book)],
                cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(check.returncode, 0, check.stdout + check.stderr)

    def test_rebuilt_page_skips_the_audit_the_caller_just_ran(self):
        """regen 与 spatial-sync --build 写回前已跑过同一份审计与校验：重建页面时不重复
        （地图审计在大书上要几十秒，build.py 的门槛是给直接调用它的人准备的）。"""
        with tempfile.TemporaryDirectory() as td:
            book = copy_book(Path(td))
            for args in (("regen", "--book", str(book)),
                         ("spatial-sync", "--book", str(book), "--build")):
                with self.subTest(command=args[0]):
                    proc = run_map(*args)
                    self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
                    self.assertIn("build.py --book", proc.stdout)
                    self.assertIn("--skip-validate", proc.stdout)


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
        self.assertEqual(joined.count("atlas_map.py regen 生成"), 6)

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


class MapEntryContractTest(unittest.TestCase):
    """地图只有一个入口：流程的每一步对应它的一个子命令，公共参数口径一致。"""
    BOOK_SUBS = ("skeleton", "spatial-sync", "apply-layout", "organic", "regen",
                 "audit", "levels")
    #: 子命令之外必须补的必填参数
    EXTRA = {"apply-layout": ("--in", "x.json")}

    def test_subcommands_are_the_map_flow(self):
        subs = sorted(na_schema.subparsers_of(atlas_map.build_parser()))
        self.assertEqual(subs, sorted(("info", *self.BOOK_SUBS)))

    def test_project_root_is_derived_from_the_script(self):
        """不带 --project-root、cwd 也不在仓库里，仍能定位到脚本所在的项目根。"""
        with tempfile.TemporaryDirectory() as td:
            info = run_map("info", cwd=td)
            self.assertEqual(info.returncode, 0, info.stdout + info.stderr)
            self.assertIn("project", info.stdout)
            levels = run_map("--book", str(FICTIONAL), "levels", cwd=td)
            self.assertEqual(levels.returncode, 0, levels.stdout + levels.stderr)
            self.assertIn("全局", levels.stdout)
            self.assertIn("M1", levels.stdout)
            with self.assertRaises(json.JSONDecodeError):
                json.loads(levels.stdout)
            levels_json = run_map("--book", str(FICTIONAL), "levels", "--json", cwd=td)
            self.assertEqual(levels_json.returncode, 0, levels_json.stderr)
            self.assertEqual(json.loads(levels_json.stdout)["levels"]["global"], "M1")

    def test_every_book_subcommand_requires_book(self):
        for sub in self.BOOK_SUBS:
            with self.subTest(sub=sub):
                proc = run_map(sub, *self.EXTRA.get(sub, ()))
                out = proc.stdout + proc.stderr
                self.assertEqual(proc.returncode, 2, out[-300:])
                self.assertIn("--book", out)
                self.assertIn("usage", out)

    def test_canvas_malformed_is_a_usage_error(self):
        with tempfile.TemporaryDirectory() as td:
            book = copy_book(Path(td))
            before = snapshot(book)
            proc = run_map("skeleton", "--book", str(book), "--canvas", "abc", "--apply")
            self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
            self.assertIn("--canvas", proc.stdout + proc.stderr)
            self.assertEqual(snapshot(book), before)

    def test_precondition_failure_exits_one_without_writing(self):
        with tempfile.TemporaryDirectory() as td:
            book = copy_book(Path(td), with_root_spatial=False)
            data = AtlasStore(book, needs=ALL_DOMAINS).data
            data.pop("map_layout", None)
            write_atlas(book, data)
            before = snapshot(book)
            for sub in ("organic", "regen"):
                with self.subTest(sub=sub):
                    proc = run_map(sub, "--book", str(book))
                    self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
                    self.assertIn("map_layout", proc.stdout + proc.stderr)
            self.assertEqual(snapshot(book), before)


class LevelsOutputTest(unittest.TestCase):
    """levels 默认输出人读摘要；--json 才输出统一外壳。"""

    def test_default_output_is_human_readable(self):
        proc = run_map("--book", str(FICTIONAL), "levels")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("全局", proc.stdout)
        self.assertIn("M1", proc.stdout)
        self.assertIn("层", proc.stdout)
        with self.assertRaises(json.JSONDecodeError):
            json.loads(proc.stdout)

    def test_json_output_carries_envelope_and_levels(self):
        proc = run_map("--book", str(FICTIONAL), "levels", "--json")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        doc = json.loads(proc.stdout)
        self.assertEqual(doc["command"], "atlas_map levels")
        self.assertEqual(doc["levels"]["global"], "M1")
        self.assertIn("layers", doc["levels"])


class MapJsonEnvelopeTest(unittest.TestCase):
    """--json 下 stdout 只有一个 JSON，外壳四键与其余入口一致。"""
    CASES = (("skeleton", ()), ("spatial-sync", ()), ("apply-layout", ("--in", "{payload}")),
             ("organic", ()), ("regen", ()), ("audit", ()), ("levels", ()))

    def test_every_book_subcommand_emits_the_envelope(self):
        for sub, extra in self.CASES:
            with self.subTest(sub=sub), tempfile.TemporaryDirectory() as td:
                book = copy_book(Path(td))
                payload = Path(td) / "layout.json"
                payload.write_text(json.dumps({"map_layout": json.loads(
                    (book / "spatial.json").read_text(encoding="utf-8"))["map_layout"]}),
                    encoding="utf-8")
                args = [a.format(payload=payload, out=Path(td) / "site") for a in extra]
                proc = run_map(sub, "--book", str(book), *args, "--json")
                self.assertIn(proc.returncode, (0, 1), proc.stderr[-400:])
                doc = json.loads(proc.stdout)
                self.assertEqual({k: doc[k] for k in ("ok", "status", "command", "book")}, {
                    "ok": proc.returncode == 0,
                    "status": "ok" if proc.returncode == 0 else "needs_attention",
                    "command": f"atlas_map {sub}", "book": str(book)})

    def test_audit_envelope_carries_findings_and_exit_code(self):
        with tempfile.TemporaryDirectory() as td:
            book = copy_book(Path(td))
            data = AtlasStore(book, needs=ALL_DOMAINS).data
            data["map_layout"]["nodes"][0]["x"] = 999
            write_atlas(book, data)
            proc = run_map("audit", "--book", str(book), "--json")
            self.assertEqual(proc.returncode, 1, proc.stderr[-400:])
            doc = json.loads(proc.stdout)
            self.assertEqual((doc["ok"], doc["status"]), (False, "needs_attention"))
            self.assertTrue(any("0–W / 0–H" in e for e in doc["errors"]), doc["errors"])
            self.assertEqual(doc["stats"]["nodes"], 6)

    def test_clean_audit_exits_zero_with_findings_lists(self):
        with tempfile.TemporaryDirectory() as td:
            book = copy_book(Path(td))
            proc = run_map("audit", "--book", str(book), "--json")
            self.assertEqual(proc.returncode, 0, proc.stderr[-400:])
            doc = json.loads(proc.stdout)
            self.assertEqual(doc["errors"], [])
            self.assertIsInstance(doc["warnings"], list)


if __name__ == "__main__":
    unittest.main()
