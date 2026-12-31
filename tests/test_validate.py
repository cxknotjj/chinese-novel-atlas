#!/usr/bin/env python3
"""契约回归测试：不依赖网络，也不需要真实书稿。

运行：
    python -m unittest discover -s tests -v
"""

import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from validate import Report, validate  # noqa: E402
from novel_atlas.store import write_atlas  # noqa: E402

SAMPLE = ROOT / "output" / "fictional"


class ValidateSourceTest(unittest.TestCase):
    """validate 只认 atlas：目录里留着旧 data.json 时，校验的不能再是那份旧文件。"""

    @staticmethod
    def make_book(tmp) -> Path:
        from novel_atlas.store import ALL_DOMAINS, AtlasStore
        book = Path(tmp) / "book"
        book.mkdir()
        write_atlas(book, AtlasStore(SAMPLE, needs=ALL_DOMAINS).data)
        return book

    @staticmethod
    def run_validate(book):
        return subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "validate.py"), "--book", str(book)],
            capture_output=True, text=True, encoding="utf-8")

    def test_stale_data_json_is_ignored(self):
        with tempfile.TemporaryDirectory() as tmp:
            book = self.make_book(tmp)
            # 一份自相矛盾的旧文件：关系指向不存在的实体。校验它必然报错
            (book / "data.json").write_text(json.dumps(
                {"meta": {}, "relations": [{"s": "ghost_a", "t": "ghost_b"}]}),
                encoding="utf-8")
            out = self.run_validate(book)
            self.assertNotIn("ghost", out.stdout + out.stderr, "校验的是旧 data.json")
            self.assertIn("未参与校验", out.stderr)
            self.assertTrue(out.stdout.splitlines()[0].endswith("atlas"), out.stdout[:200])

    def test_data_json_only_book_is_asked_to_migrate(self):
        with tempfile.TemporaryDirectory() as tmp:
            book = Path(tmp) / "book"
            book.mkdir()
            (book / "data.json").write_text("{}", encoding="utf-8")
            out = self.run_validate(book)
            self.assertNotEqual(out.returncode, 0)
            self.assertIn("slices.py", out.stderr)
            self.assertIn("migrate", out.stderr)

    def test_atlas_only_book_reports_the_atlas_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = self.run_validate(self.make_book(tmp))
            self.assertTrue(out.stdout.splitlines()[0].endswith("atlas"), out.stdout[:200])
            self.assertNotIn("data.json", out.stdout + out.stderr)


class ContractTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from novel_atlas.store import ALL_DOMAINS, AtlasStore
        cls.sample_path = ROOT / "output" / "fictional"
        cls.sample = AtlasStore(cls.sample_path, needs=ALL_DOMAINS).data

    def check(self, data):
        report = Report()
        validate(data, report)
        return report

    def test_sample_passes(self):
        report = self.check(self.sample)
        self.assertEqual(report.errors, [], f"样例数据校验失败：{report.errors[:3]}")

    def test_entity_important_must_be_bool(self):
        data = copy.deepcopy(self.sample)
        data["entities"][0]["important"] = "yes"
        report = self.check(data)
        self.assertTrue(any("important" in msg for _, msg in report.errors),
                        f"没有拒绝非布尔 important：{report.errors[:5]}")
        data["entities"][0]["important"] = True
        self.assertEqual(self.check(data).errors, [])

    def test_battle_legacy_s_t_rejected(self):
        data = copy.deepcopy(self.sample)
        chapter = data["chapters"][0]
        chapter.setdefault("battles", []).append({
            "s": data["entities"][0]["id"],
            "t": data["entities"][1]["id"],
            "gap": 0,
            "note": "legacy fields",
        })
        report = self.check(data)
        self.assertTrue(any("旧字段 s/t" in msg for _, msg in report.errors),
                        f"没有拒绝旧战斗字段：{report.errors[:5]}")

    def test_battle_dangling_id_rejected(self):
        data = copy.deepcopy(self.sample)
        chapter = data["chapters"][0]
        chapter.setdefault("battles", []).append({
            "a": "e_does_not_exist",
            "b": data["entities"][0]["id"],
            "gap": 0,
            "note": "dangling",
        })
        report = self.check(data)
        self.assertTrue(any("不是已有实体" in msg for _, msg in report.errors),
                        f"没有拒绝悬空战斗引用：{report.errors[:5]}")

    def test_coverage_sum_must_match(self):
        data = copy.deepcopy(self.sample)
        data["meta"]["coverage"]["chapters_skipped"] += 1
        report = self.check(data)
        self.assertTrue(any("coverage 加和" in msg for _, msg in report.errors),
                        f"没有拒绝 coverage 加和不一致：{report.errors[:5]}")

    # ---------- spatial_relations（空间关系，可选字段） ----------

    def _spatial(self, **overrides):
        rel = {
            "id": "sr_demo",
            "s": "p_dongyu",
            "t": "p_qingyunshan",
            "kind": "direction",
            "value": "north_of",
            "confidence": "high",
            "first_ch": 1,
            "evidence": {"ch": 1, "quote": "青云山位于东岳以北"},
        }
        rel.update(overrides)
        return rel

    def _load_spatial(self, rels):
        data = copy.deepcopy(self.sample)
        data["spatial_relations"] = rels
        return data

    def test_spatial_missing_or_empty_passes(self):
        missing = copy.deepcopy(self.sample)
        self.assertEqual(self.check(missing).errors, [],
                         "缺失 spatial_relations 不应报错")
        empty = self._load_spatial([])
        self.assertEqual(self.check(empty).errors, [],
                         "空 spatial_relations 不应报错")

    def test_spatial_not_a_list_rejected(self):
        data = self._load_spatial({"id": "sr_x"})
        report = self.check(data)
        self.assertTrue(any("必须是 list" in msg for _, msg in report.errors),
                        f"没有拒绝非 list 的 spatial_relations：{report.errors[:5]}")

    def test_spatial_dangling_endpoint_rejected(self):
        data = self._load_spatial([self._spatial(s="p_no_such_place")])
        report = self.check(data)
        self.assertTrue(any("起点不存在" in msg for _, msg in report.errors),
                        f"没有拒绝悬空起点：{report.errors[:5]}")
        data = self._load_spatial([self._spatial(t="p_no_such_place")])
        report = self.check(data)
        self.assertTrue(any("终点不存在" in msg for _, msg in report.errors),
                        f"没有拒绝悬空终点：{report.errors[:5]}")

    def test_spatial_self_loop_rejected(self):
        data = self._load_spatial([self._spatial(t="p_dongyu")])
        report = self.check(data)
        self.assertTrue(any("自环" in msg for _, msg in report.errors),
                        f"没有拒绝 s == t：{report.errors[:5]}")

    def test_spatial_kind_invalid_rejected(self):
        data = self._load_spatial([self._spatial(kind="teleport")])
        report = self.check(data)
        self.assertTrue(any("kind 越界" in msg for _, msg in report.errors),
                        f"没有拒绝越界 kind：{report.errors[:5]}")

    def test_spatial_direction_value_invalid_rejected(self):
        data = self._load_spatial([self._spatial(value="above")])
        report = self.check(data)
        self.assertTrue(any("direction value 越界" in msg for _, msg in report.errors),
                        f"没有拒绝越界方向值：{report.errors[:5]}")

    def test_spatial_confidence_invalid_rejected(self):
        data = self._load_spatial([self._spatial(confidence="sure")])
        report = self.check(data)
        self.assertTrue(any("confidence 越界" in msg for _, msg in report.errors),
                        f"没有拒绝越界 confidence：{report.errors[:5]}")

    def test_spatial_quote_empty_or_too_long_rejected(self):
        data = self._load_spatial([self._spatial(evidence={"ch": 1, "quote": ""})])
        report = self.check(data)
        self.assertTrue(any("quote 为空" in msg for _, msg in report.errors),
                        f"没有拒绝空 quote：{report.errors[:5]}")
        data = self._load_spatial([self._spatial(evidence={"ch": 1, "quote": "长" * 121})])
        report = self.check(data)
        self.assertTrue(any("超过 120 字" in msg for _, msg in report.errors),
                        f"没有拒绝超长 quote：{report.errors[:5]}")

    def test_spatial_chapter_out_of_range_rejected(self):
        data = self._load_spatial([self._spatial(first_ch=9999)])
        report = self.check(data)
        self.assertTrue(any("first_ch 越界" in msg for _, msg in report.errors),
                        f"没有拒绝越界 first_ch：{report.errors[:5]}")
        data = self._load_spatial([self._spatial(evidence={"ch": 9999, "quote": "原文"})])
        report = self.check(data)
        self.assertTrue(any("evidence.ch 越界" in msg for _, msg in report.errors),
                        f"没有拒绝越界 evidence.ch：{report.errors[:5]}")

    def test_spatial_id_duplicate_or_bad_prefix_rejected(self):
        dup = [self._spatial(), self._spatial(t="p_jishiji")]
        report = self.check(self._load_spatial(dup))
        self.assertTrue(any("id 重复" in msg for _, msg in report.errors),
                        f"没有拒绝重复 id：{report.errors[:5]}")
        bad = self._load_spatial([self._spatial(id="x_demo")])
        report = self.check(bad)
        self.assertTrue(any("sr_ 前缀" in msg for _, msg in report.errors),
                        f"没有拒绝错误前缀 id：{report.errors[:5]}")

    def test_spatial_value_empty_or_too_long_rejected(self):
        data = self._load_spatial([self._spatial(value="")])
        report = self.check(data)
        self.assertTrue(any("value 为空" in msg for _, msg in report.errors),
                        f"没有拒绝空 value：{report.errors[:5]}")
        data = self._load_spatial([self._spatial(value="长" * 41)])
        report = self.check(data)
        self.assertTrue(any("value 超过 40 字" in msg for _, msg in report.errors),
                        f"没有拒绝超长 value：{report.errors[:5]}")

    def test_spatial_evidence_not_object_rejected(self):
        data = self._load_spatial([self._spatial(evidence="ch1 原文")])
        report = self.check(data)
        self.assertTrue(any("evidence 必须是对象" in msg for _, msg in report.errors),
                        f"没有拒绝非对象 evidence：{report.errors[:5]}")

    def test_spatial_evidence_ch_mismatch_warn(self):
        data = self._load_spatial([self._spatial(
            first_ch=1, evidence={"ch": 5, "quote": "第五章才点明方位"})])
        report = self.check(data)
        self.assertFalse(report.errors, f"不一致只应告警：{report.errors[:5]}")
        self.assertTrue(any("不一致" in msg for _, msg in report.warnings),
                        f"没有提示证据章与 first_ch 不一致：{report.warnings[:5]}")

    def test_spatial_errors_are_aggregated_per_record(self):
        """一条记录缺多个字段时合并成一条 error，不逐字段刷屏。"""
        bad = {"from": "p_dongyu", "to": "p_qingyunshan"}
        report = self.check(self._load_spatial([bad, dict(bad, id="sr_second")]))
        space_errors = [msg for rule, msg in report.errors if rule == "空间"]
        self.assertEqual(len(space_errors), 2, report.errors)
        self.assertIn("缺少 id", space_errors[0])
        for msg in space_errors:
            for frag in ("起点不存在", "终点不存在", "kind 越界", "confidence 越界",
                         "first_ch 越界", "evidence 必须是对象", "value 为空"):
                self.assertIn(frag, msg)

    def test_spatial_layer_fallback_warn(self):
        rels = [
            self._spatial(id="sr_one", s="p_qingyunshan", t="p_zayiyuan"),
            self._spatial(id="sr_two", s="p_houshan", t="p_yanwuchang"),
        ]
        report = self.check(self._load_spatial(rels))
        self.assertFalse(report.errors, f"层统计 fixture 不应报错：{report.errors[:5]}")
        self.assertTrue(any("M2 会回退" in msg for _, msg in report.warnings),
                        f"没有提示层内约束不足回退 M2：{report.warnings[:5]}")

    # ---------- map_layout（2D 示意布局，可选字段） ----------

    def _map_region(self, **overrides):
        reg = {
            "id": "r_one", "name": "东区", "shape": "land",
            "layer": "p_dongyu", "label_at": [20, 30],
            "polygon": [[5, 5], [60, 5], [60, 60], [5, 60]],
        }
        reg.update(overrides)
        return reg

    def _map_node(self, place, **overrides):
        node = {"place": place, "x": 50, "y": 50, "rank": 2, "label": True}
        node.update(overrides)
        return node

    def _map_terrain(self, **overrides):
        terrain = {
            "ridges": [{"points": [[10, 20], [30, 40]], "width": 2.4,
                        "region": "r_one", "name": "太岳山脉"}],
            "rivers": [{"points": [[10, 20], [30, 40]], "width": 1.1,
                        "region": "r_one"}],
            "lakes": [{"polygon": [[10, 10], [20, 10], [15, 20]],
                       "region": "r_one"}],
        }
        terrain.update(overrides)
        return terrain

    def _map_route(self, **overrides):
        route = {"s": "p_dongyu", "t": "p_qingyunshan", "kind": "portal",
                 "curve": [[40, 70], [50, 60]], "label": "古传送阵"}
        route.update(overrides)
        return route

    def _map_layout(self, **overrides):
        layout = {
            "mode": "schematic",
            "note": "人工示意坐标，非经纬度；近似摆放",
            "canvas": [100, 100],
            "regions": [self._map_region()],
            "nodes": [self._map_node(p) for p in
                      ("p_dongyu", "p_qingyunshan", "p_zayiyuan",
                       "p_yanwuchang", "p_houshan")],
            "terrain": self._map_terrain(),
            "routes": [self._map_route()],
        }
        layout.update(overrides)
        return layout

    def _load_layout(self, layout):
        data = copy.deepcopy(self.sample)
        data["map_layout"] = layout
        return data

    def test_map_layout_missing_passes(self):
        data = copy.deepcopy(self.sample)
        data.pop("map_layout", None)
        report = self.check(data)
        self.assertFalse(any(rule == "地图" for rule, _ in report.errors),
                         f"缺失 map_layout 不应报地图错误：{report.errors[:5]}")
        self.assertFalse(any(rule == "地图" for rule, _ in report.warnings),
                         f"缺失 map_layout 不应报地图警告：{report.warnings[:5]}")

    def test_map_mode_invalid_rejected(self):
        report = self.check(self._load_layout(self._map_layout(mode="topo")))
        self.assertTrue(any("mode 必须为 schematic" in msg for _, msg in report.errors),
                        f"没有拒绝非 schematic 模式：{report.errors[:5]}")

    def test_map_canvas_invalid_rejected(self):
        for bad in ([0, 100], [100], [-5, 100], [100, 5000], "100x100"):
            report = self.check(self._load_layout(self._map_layout(canvas=bad)))
            self.assertTrue(any("canvas 必须为 [W,H]" in msg for _, msg in report.errors),
                            f"没有拒绝非法画布 {bad!r}：{report.errors[:5]}")

    def test_map_wide_canvas_accepts_x_beyond_100(self):
        places = ("p_qingyunshan", "p_zayiyuan", "p_yanwuchang", "p_houshan")
        nodes = [self._map_node("p_dongyu", x=220, y=50)] + [self._map_node(p) for p in places]
        report = self.check(self._load_layout(self._map_layout(canvas=[240, 100], nodes=nodes)))
        self.assertFalse(any(rule == "地图" for rule, _ in report.errors),
                         f"宽画布 [240,100] 不应报地图错误：{report.errors[:5]}")
        nodes[0]["x"] = 241
        report = self.check(self._load_layout(self._map_layout(canvas=[240, 100], nodes=nodes)))
        self.assertTrue(any("越界" in msg for _, msg in report.errors),
                        f"x 超过 W 未被拒绝：{report.errors[:5]}")

    def test_map_region_coord_out_of_range_rejected(self):
        region = self._map_region(polygon=[[120, 10], [5, 5], [60, 60]])
        report = self.check(self._load_layout(self._map_layout(regions=[region])))
        self.assertTrue(any("坐标越界" in msg for _, msg in report.errors),
                        f"没有拒绝区域越界坐标：{report.errors[:5]}")

    def test_map_node_coord_out_of_range_rejected(self):
        nodes = [self._map_node("p_dongyu", y=-5)]
        report = self.check(self._load_layout(self._map_layout(nodes=nodes)))
        self.assertTrue(any("y 越界" in msg for _, msg in report.errors),
                        f"没有拒绝节点越界坐标：{report.errors[:5]}")

    def test_map_node_place_dangling_rejected(self):
        nodes = [self._map_node("p_no_such_place")]
        report = self.check(self._load_layout(self._map_layout(nodes=nodes)))
        self.assertTrue(any("place 不存在" in msg for _, msg in report.errors),
                        f"没有拒绝悬空 place：{report.errors[:5]}")

    def test_map_node_place_duplicate_rejected(self):
        nodes = [self._map_node("p_dongyu"), self._map_node("p_dongyu")]
        report = self.check(self._load_layout(self._map_layout(nodes=nodes)))
        self.assertTrue(any("place 重复" in msg for _, msg in report.errors),
                        f"没有拒绝重复 place：{report.errors[:5]}")

    def test_map_shape_invalid_rejected(self):
        region = self._map_region(shape="city")
        report = self.check(self._load_layout(self._map_layout(regions=[region])))
        self.assertTrue(any("shape 越界" in msg for _, msg in report.errors),
                        f"没有拒绝越界 shape：{report.errors[:5]}")

    def test_map_rank_invalid_rejected(self):
        nodes = [self._map_node("p_dongyu", rank=5)]
        report = self.check(self._load_layout(self._map_layout(nodes=nodes)))
        self.assertTrue(any("rank 越界" in msg for _, msg in report.errors),
                        f"没有拒绝越界 rank：{report.errors[:5]}")

    def test_map_node_marker_none_accepts(self):
        nodes = [self._map_node(p, marker="none") for p in
                 ("p_dongyu", "p_qingyunshan", "p_zayiyuan", "p_yanwuchang", "p_houshan")]
        report = self.check(self._load_layout(self._map_layout(nodes=nodes)))
        self.assertFalse(report.errors, f"marker none 不应报错：{report.errors[:5]}")

    def test_map_node_marker_invalid_rejected(self):
        nodes = [self._map_node("p_dongyu", marker="city")] + [
            self._map_node(p) for p in
            ("p_qingyunshan", "p_zayiyuan", "p_yanwuchang", "p_houshan")]
        report = self.check(self._load_layout(self._map_layout(nodes=nodes)))
        self.assertTrue(any("marker" in msg for _, msg in report.errors),
                        f"没有拒绝非法 marker：{report.errors[:5]}")

    def test_map_legacy_atlas_markers_ignored(self):
        layout = self._map_layout()
        layout["atlas"] = {"markers": {"p_ghost": "none", "p_dongyu": "city"}}
        report = self.check(self._load_layout(layout))
        self.assertFalse(any(rule == "地图" for rule, _ in report.errors),
                         f"旧 atlas.markers 应静默忽略：{report.errors[:5]}")

    def test_map_polygon_too_few_points_rejected(self):
        region = self._map_region(polygon=[[1, 1], [2, 2]])
        report = self.check(self._load_layout(self._map_layout(regions=[region])))
        self.assertTrue(any("至少需要 3 个点" in msg for _, msg in report.errors),
                        f"没有拒绝点数不足的 polygon：{report.errors[:5]}")

    def test_map_sparse_warn(self):
        nodes = [self._map_node("p_dongyu"), self._map_node("p_qingyunshan")]
        report = self.check(self._load_layout(self._map_layout(nodes=nodes)))
        self.assertFalse(report.errors, f"稀疏 fixture 不应报错：{report.errors[:5]}")
        self.assertTrue(any("过于稀疏" in msg for _, msg in report.warnings),
                        f"没有提示节点稀疏：{report.warnings[:5]}")

    def test_map_regions_empty_warn(self):
        layout = self._map_layout(regions=[], terrain=None)
        report = self.check(self._load_layout(layout))
        self.assertFalse(report.errors, f"空区域 fixture 不应报错：{report.errors[:5]}")
        self.assertTrue(any("只剩点" in msg for _, msg in report.warnings),
                        f"没有提示缺少区域块：{report.warnings[:5]}")

    def test_map_note_missing_keyword_warn(self):
        report = self.check(self._load_layout(
            self._map_layout(note="精确坐标，不可外推")))
        self.assertFalse(report.errors, f"note fixture 不应报错：{report.errors[:5]}")
        self.assertTrue(any("把示意坐标说成精确坐标" in msg for _, msg in report.warnings),
                        f"没有提示 note 缺少示意字样：{report.warnings[:5]}")

    def test_map_terrain_unknown_key_rejected(self):
        terrain = self._map_terrain(foo=[])
        report = self.check(self._load_layout(self._map_layout(terrain=terrain)))
        self.assertTrue(any("未知子键" in msg for _, msg in report.errors),
                        f"没有拒绝 terrain 未知子键：{report.errors[:5]}")

    def test_map_ridge_points_too_few_rejected(self):
        ridge = {"points": [[1, 1]]}
        terrain = self._map_terrain(ridges=[ridge])
        report = self.check(self._load_layout(self._map_layout(terrain=terrain)))
        self.assertTrue(any("点数应为" in msg for _, msg in report.errors),
                        f"没有拒绝点数不足的 ridge：{report.errors[:5]}")

    def test_map_ridge_coord_out_of_range_rejected(self):
        ridge = {"points": [[120, 10], [1, 1]]}
        terrain = self._map_terrain(ridges=[ridge])
        report = self.check(self._load_layout(self._map_layout(terrain=terrain)))
        self.assertTrue(any("坐标越界" in msg for _, msg in report.errors),
                        f"没有拒绝 ridge 越界坐标：{report.errors[:5]}")

    def test_map_lake_polygon_too_few_rejected(self):
        lake = {"polygon": [[1, 1], [2, 2]]}
        terrain = self._map_terrain(lakes=[lake])
        report = self.check(self._load_layout(self._map_layout(terrain=terrain)))
        self.assertTrue(any("点数应为" in msg for _, msg in report.errors),
                        f"没有拒绝点数不足的 lake：{report.errors[:5]}")

    def test_map_route_dangling_s_rejected(self):
        route = self._map_route(s="p_no_such_place")
        report = self.check(self._load_layout(self._map_layout(routes=[route])))
        self.assertTrue(any("s 不存在" in msg for _, msg in report.errors),
                        f"没有拒绝悬空 route 起点：{report.errors[:5]}")

    def test_map_route_kind_invalid_rejected(self):
        route = self._map_route(kind="adjacent")
        report = self.check(self._load_layout(self._map_layout(routes=[route])))
        self.assertTrue(any("kind 越界" in msg for _, msg in report.errors),
                        f"没有拒绝越界 route kind：{report.errors[:5]}")

    def test_map_route_curve_malformed_rejected(self):
        too_few = self._map_route(curve=[])
        report = self.check(self._load_layout(self._map_layout(routes=[too_few])))
        self.assertTrue(any("点数应为" in msg for _, msg in report.errors),
                        f"没有拒绝点数不足的 curve：{report.errors[:5]}")
        bad_pt = self._map_route(curve=[["a", "b"]])
        report = self.check(self._load_layout(self._map_layout(routes=[bad_pt])))
        self.assertTrue(any("坐标越界或格式错误" in msg for _, msg in report.errors),
                        f"没有拒绝格式错误的 curve：{report.errors[:5]}")

    def test_map_terrain_missing_warn(self):
        report = self.check(self._load_layout(self._map_layout(terrain=None)))
        self.assertFalse(report.errors, f"缺 terrain 不应报错：{report.errors[:5]}")
        self.assertTrue(any("地形骨架" in msg for _, msg in report.warnings),
                        f"没有提示缺少地形骨架：{report.warnings[:5]}")

    def test_map_routes_empty_warn(self):
        report = self.check(self._load_layout(self._map_layout(routes=[])))
        self.assertFalse(report.errors, f"空 routes 不应报错：{report.errors[:5]}")
        self.assertTrue(any("跨区航路未配置" in msg for _, msg in report.warnings),
                        f"没有提示未配置航路：{report.warnings[:5]}")

    def test_map_region_missing_polygon_warns_not_errors(self):
        region = self._map_region()
        region.pop("polygon")
        report = self.check(self._load_layout(self._map_layout(regions=[region])))
        self.assertFalse(report.errors, f"缺省几何不应报错：{report.errors[:5]}")
        self.assertTrue(any("regions[0] 未写 polygon" in msg
                            and "atlas_map.py regen" in msg
                            for _, msg in report.warnings),
                        f"没有提示区域几何将由脚本生成：{report.warnings[:5]}")

    def test_map_region_missing_polygon_without_layer_rejected(self):
        region = self._map_region()
        region.pop("polygon")
        region.pop("layer")
        report = self.check(self._load_layout(self._map_layout(regions=[region])))
        self.assertTrue(any("polygon 至少需要 3 个点" in msg for _, msg in report.errors),
                        f"解析不到层的缺省区域仍应报错：{report.errors[:5]}")

    def test_map_terrain_missing_geometry_warns(self):
        terrain = {
            "ridges": [{"name": "甲山", "region": "r_one"}],
            "rivers": [{"name": "甲河", "region": "r_one"}],
            "lakes": [{"name": "甲湖", "region": "r_one"}],
        }
        report = self.check(self._load_layout(self._map_layout(terrain=terrain)))
        self.assertFalse(report.errors, f"缺省地形几何不应报错：{report.errors[:5]}")
        geo = [msg for _, msg in report.warnings if "atlas_map.py regen" in msg]
        self.assertEqual(len(geo), 3, report.warnings[:8])
        self.assertTrue(any("terrain.ridges[0] 未写 points" in m for m in geo))
        self.assertTrue(any("terrain.rivers[0] 未写 points" in m for m in geo))
        self.assertTrue(any("terrain.lakes[0] 未写 polygon" in m for m in geo))

    def test_map_stamp_layer_only_warns_for_xy(self):
        atlas = {"stamps": [{"asset": "terrain_ridge_01", "layer": "p_dongyu"}]}
        report = self.check(self._load_layout(self._map_layout(atlas=atlas)))
        self.assertFalse(report.errors, f"只有 layer 的自由 stamp 不应报错：{report.errors[:5]}")
        self.assertTrue(any("atlas.stamps[0] 只有 layer、未写 x/y" in msg
                            and "atlas_map.py regen" in msg
                            for _, msg in report.warnings),
                        f"没有提示 stamp 坐标将由脚本生成：{report.warnings[:5]}")

    def test_map_stamp_without_attach_xy_layer_rejected(self):
        atlas = {"stamps": [{"asset": "terrain_ridge_01"}]}
        report = self.check(self._load_layout(self._map_layout(atlas=atlas)))
        self.assertTrue(any("缺少 attach 或合法 x/y" in msg for _, msg in report.errors),
                        f"三者皆无的自由 stamp 应报错：{report.errors[:5]}")


class EvidenceCheckTest(unittest.TestCase):
    """证据：{coordinate, quote} 形状、写法、段落存在性、原文命中。"""

    @classmethod
    def setUpClass(cls):
        from novel_atlas.store import ALL_DOMAINS, AtlasStore
        cls.sample = AtlasStore(ROOT / "output" / "fictional", needs=ALL_DOMAINS).data

    def check(self, data, book=None):
        report = Report()
        validate(data, report, book=book)
        return report

    @staticmethod
    def _book(tmp, chapters):
        book = Path(tmp)
        ch_dir = book / "chapters"
        ch_dir.mkdir(parents=True)
        for ch, text in chapters.items():
            (ch_dir / f"ch-{ch:04d}.txt").write_text(text, encoding="utf-8")
        return book

    def test_non_canonical_coordinate_rejected(self):
        data = copy.deepcopy(self.sample)
        data["relations"][0]["evidence"] = [{"coordinate": "ch05:12", "quote": "某段原文"}]
        report = self.check(data)
        self.assertTrue(any("不是 chN" in msg for _, msg in report.errors),
                        f"没有拒绝 ch05:12：{report.errors[:5]}")

    def test_plain_coordinate_string_rejected(self):
        # 旧结构（只有坐标的字符串）不再兼容，必须带原文
        data = copy.deepcopy(self.sample)
        data["relations"][0]["evidence"] = ["ch05:p3"]
        report = self.check(data)
        self.assertTrue(any("必须是 {coordinate, quote} 对象" in msg
                            for _, msg in report.errors),
                        f"没有拒绝纯坐标字符串：{report.errors[:5]}")

    def test_empty_evidence_rejected(self):
        data = copy.deepcopy(self.sample)
        data["relations"][0]["evidence"] = []
        report = self.check(data)
        self.assertTrue(any("evidence 为空" in msg for _, msg in report.errors),
                        f"没有拒绝空证据：{report.errors[:5]}")

    def test_empty_quote_rejected(self):
        data = copy.deepcopy(self.sample)
        data["relations"][0]["evidence"] = [{"coordinate": "ch01:p1", "quote": "  "}]
        report = self.check(data)
        self.assertTrue(any("quote 为空" in msg for _, msg in report.errors),
                        f"没有拒绝空 quote：{report.errors[:5]}")

    def test_quote_too_long_or_multiline_rejected(self):
        data = copy.deepcopy(self.sample)
        data["relations"][0]["evidence"] = [{"coordinate": "ch01:p1", "quote": "长" * 121}]
        report = self.check(data)
        self.assertTrue(any("超过 120 字" in msg for _, msg in report.errors),
                        f"没有拒绝超长 quote：{report.errors[:5]}")

        data = copy.deepcopy(self.sample)
        data["relations"][0]["evidence"] = [{"coordinate": "ch01:p1", "quote": "第一行\n第二行"}]
        report = self.check(data)
        self.assertTrue(any("含换行" in msg for _, msg in report.errors),
                        f"没有拒绝多行 quote：{report.errors[:5]}")

    def test_relation_quote_must_exist_in_text(self):
        data = copy.deepcopy(self.sample)
        data["relations"][0]["evidence"] = [
            {"coordinate": "ch01:p1", "quote": "这句话不在原文里"}]
        with tempfile.TemporaryDirectory() as tmp:
            report = self.check(data, self._book(tmp, {1: "真正的原文。\n"}))
        self.assertTrue(any("原文中找不到" in msg for _, msg in report.warnings),
                        f"没有提示关系 quote 与原文不符：{report.warnings[:5]}")

    def test_paragraph_out_of_range_is_error(self):
        """坐标指向不存在的段落 = 溯源点不存在，必须挡住，不是提醒。"""
        data = copy.deepcopy(self.sample)
        data["relations"][0]["evidence"] = [{"coordinate": "ch01:p9", "quote": "某段原文"}]
        with tempfile.TemporaryDirectory() as tmp:
            report = self.check(data, self._book(tmp, {1: "第一段。\n\n第二段。\n"}))
        self.assertTrue(any("越界" in msg for _, msg in report.errors),
                        f"没有把段落号越界判错：{report.errors[:5]}")

    def test_quote_must_sit_in_the_declared_paragraph(self):
        """quote 在章里能找到、但不在标的那一段：坐标指错，报 error。"""
        data = copy.deepcopy(self.sample)
        data["relations"][0]["evidence"] = [
            {"coordinate": "ch01:p1", "quote": "第三段才出现的话。"}]
        with tempfile.TemporaryDirectory() as tmp:
            report = self.check(data, self._book(
                tmp, {1: "第一段。\n第二段。\n第三段才出现的话。\n"}))
        self.assertTrue(any("指错段落" in msg and "第 3 段" in msg
                            for _, msg in report.errors),
                        f"没有发现坐标指错段落：{report.errors[:5]}")

    def test_quote_in_the_right_paragraph_passes(self):
        data = copy.deepcopy(self.sample)
        data["relations"][0]["evidence"] = [
            {"coordinate": "ch01:p2", "quote": "第二段的话。"}]
        with tempfile.TemporaryDirectory() as tmp:
            report = self.check(data, self._book(
                tmp, {1: "第一段。\n第二段的话。\n第三段。\n"}))
        self.assertFalse([msg for _, msg in report.errors if "证据" in msg],
                         f"段落号正确时不应报错：{report.errors[:5]}")

    def test_quote_spanning_adjacent_paragraphs_warns(self):
        """跨两段能拼出来的，多半是原文硬换行，提示人工确认而不是判错。"""
        data = copy.deepcopy(self.sample)
        data["relations"][0]["evidence"] = [
            {"coordinate": "ch01:p1", "quote": "上半句在半句在下"}]
        with tempfile.TemporaryDirectory() as tmp:
            report = self.check(data, self._book(
                tmp, {1: "上半句在\n半句在下\n"}))
        self.assertTrue(any("跨了" in msg for _, msg in report.warnings),
                        f"没有提示跨段：{report.warnings[:5]}")
        self.assertFalse([msg for _, msg in report.errors if "指错段落" in msg],
                         f"跨段不应判错：{report.errors[:5]}")

    def test_foreshadow_evidence_ch_mismatch_warns(self):
        data = copy.deepcopy(self.sample)
        foreshadow = data["foreshadows"][0]
        foreshadow["plant_ch"] = 1
        foreshadow["plant_evidence"] = {"coordinate": "ch02:p1", "quote": "某段原文"}
        report = self.check(data)
        self.assertTrue(any("plant_ch=1" in msg for _, msg in report.warnings),
                        f"没有提示伏笔坐标章号不一致：{report.warnings[:5]}")

    def test_foreshadow_evidence_null_allowed(self):
        data = copy.deepcopy(self.sample)
        for f in data["foreshadows"]:
            f["plant_evidence"] = None
            f["payoff_evidence"] = None
        report = self.check(data)
        self.assertFalse([msg for _, msg in report.errors if "证据" in msg],
                         f"null 证据不应报错：{report.errors[:5]}")

    def test_spatial_quote_must_exist_in_text(self):
        data = copy.deepcopy(self.sample)
        rel = data["spatial_relations"][0]
        rel["evidence"] = {"ch": 1, "quote": "这句话不在原文里"}
        rel["first_ch"] = 1
        with tempfile.TemporaryDirectory() as tmp:
            report = self.check(data, self._book(tmp, {1: "真正的原文。\n"}))
        self.assertTrue(any("原文中找不到" in msg for _, msg in report.warnings),
                        f"没有提示 quote 与原文不符：{report.warnings[:5]}")

    def test_first_ch_flag_reports_mismatch(self):
        import subprocess
        with tempfile.TemporaryDirectory() as tmp:
            book = self._book(tmp, {1: "青云山在东方。\n", 2: "又见青云山。\n"})
            data = copy.deepcopy(self.sample)
            place = data["places"][0]
            place["name"] = "青云山"
            place["aliases"] = []
            place["first_ch"] = 2
            (book / "data.json").write_text(
                json.dumps(data, ensure_ascii=False), encoding="utf-8")
            write_atlas(book, data)
            out = subprocess.run(
                [sys.executable, str(ROOT / "scripts" / "validate.py"),
                 "--book", str(book), "--first-ch"],
                capture_output=True, text=True, encoding="utf-8")
        self.assertIn("首现", out.stdout, out.stdout[-500:])

    def test_power_history_tail_mismatch_warns(self):
        data = copy.deepcopy(self.sample)
        realms = data["realms"]
        e = next(x for x in data["entities"] if x.get("type") == "character")
        e["power_history"] = [{"ch": 1, "realm": realms[0]["id"]}]
        e["attrs"] = {**(e.get("attrs") or {}), "修为": realms[-1]["name"]}
        report = self.check(data)
        self.assertTrue(any("power_history 末节点" in msg for _, msg in report.warnings),
                        f"没有提示境界轨迹截断：{report.warnings[:5]}")

    def test_group_attrs_mismatch_warns(self):
        data = copy.deepcopy(self.sample)
        e = next(x for x in data["entities"] if x.get("type") == "character")
        e["group"] = "青云宗"
        e["attrs"] = {**(e.get("attrs") or {}), "所属": "血刀门"}
        report = self.check(data)
        self.assertTrue(any("与 attrs.所属" in msg for _, msg in report.warnings),
                        f"没有提示阵营不一致：{report.warnings[:5]}")

    def test_old_sect_attr_is_not_mismatch(self):
        data = copy.deepcopy(self.sample)
        e = next(x for x in data["entities"] if x.get("type") == "character")
        e["group"] = "青云宗"
        e["attrs"] = {**(e.get("attrs") or {}), "门派": "血刀门"}
        report = self.check(data)
        self.assertFalse(any("与 attrs.所属" in msg for _, msg in report.warnings),
                         f"门派是历史师承，不该报：{report.warnings[:5]}")

    def test_parent_without_first_ch_is_warned(self):
        data = copy.deepcopy(self.sample)
        places = {p["id"]: p for p in data["places"]}
        child = next(p for p in data["places"] if p.get("parent"))
        places[child["parent"]]["first_ch"] = 0
        report = self.check(data)
        self.assertTrue(any("没有 first_ch" in msg for _, msg in report.warnings),
                        f"没有提示父级缺首现：{report.warnings[:5]}")

    def test_virtual_parent_without_first_ch_is_quiet(self):
        data = copy.deepcopy(self.sample)
        places = {p["id"]: p for p in data["places"]}
        child = next(p for p in data["places"] if p.get("parent"))
        parent = places[child["parent"]]
        parent["first_ch"] = 0
        parent["virtual"] = True
        report = self.check(data)
        self.assertFalse(any("没有 first_ch" in msg for _, msg in report.warnings),
                         f"virtual 容器不该告警：{report.warnings[:5]}")


if __name__ == "__main__":
    unittest.main()
