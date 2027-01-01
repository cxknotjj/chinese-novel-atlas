"""地点语义类型：manifest place_type、places[].type 契约、推断脚本与前端选图。"""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import _bootstrap  # noqa: E402,F401
import _map_viewer_harness as harness  # noqa: E402
from novel_atlas.enums import PLACE_TYPES  # noqa: E402
from novel_atlas.lint import check as lint_check  # noqa: E402
from novel_atlas.merge.places import (PLACE_OVERRIDES, merge_places,  # noqa: E402
                                      read_place_overrides)
from novel_atlas.places.place_types import plan  # noqa: E402
from novel_atlas.places_taxonomy import type_place  # noqa: E402
from novel_atlas.store import write_atlas  # noqa: E402
from novel_atlas.validate import build_index  # noqa: E402
from novel_atlas.validate import places as validate_places  # noqa: E402
from novel_atlas.diagnostics import Report  # noqa: E402


def manifest_assets(path: Path):
    data = json.loads(path.read_text(encoding="utf-8"))
    return (data.get("assets") or []) + (data.get("support_assets") or [])


def placeable(asset) -> bool:
    return bool(asset.get("web") and asset.get("type") not in ("base", "support")
                and not asset.get("role"))


class ManifestPlaceTypeTest(unittest.TestCase):
    def test_every_placeable_asset_has_place_type_and_every_type_has_asset(self):
        for base in (ROOT / "atlas-kit", ROOT / "skills" / "novel-atlas" / "atlas-kit"):
            assets = manifest_assets(base / "manifest.json")
            movable = [a for a in assets if placeable(a)]
            self.assertTrue(movable, base)
            missing = [a["id"] for a in movable if a.get("place_type") not in PLACE_TYPES]
            self.assertEqual(missing, [], f"{base} 可摆放素材缺合法 place_type：{missing}")
            used = {a["place_type"] for a in movable}
            self.assertEqual(used, set(PLACE_TYPES), f"{base} 有类型没有素材：{set(PLACE_TYPES) - used}")
            non_movable = [a for a in assets if not placeable(a)]
            stray = [a["id"] for a in non_movable if "place_type" in a]
            self.assertEqual(stray, [], f"{base} 非可摆放素材不应带 place_type：{stray}")

    def test_old_type_is_kept(self):
        assets = {a["id"]: a for a in manifest_assets(ROOT / "atlas-kit" / "manifest.json")}
        self.assertEqual(assets["arch_city_wall_01"]["type"], "architecture")
        self.assertEqual(assets["terrain_peak_01"]["type"], "terrain")
        self.assertEqual(assets["geo_l3_market_01"]["type"], "stamp")
        self.assertEqual(assets["geo_l3_town_01"]["type"], "architecture")


class PlaceTypeRuleTest(unittest.TestCase):
    def test_name_rules(self):
        cases = {
            "青牛镇": "town", "嘉元城": "city", "越京城": "city",
            "古月山寨": "village", "黄枫谷坊市": "market", "天都街": "market",
            "落云宗": "sect", "青石殿": "sect", "寒骊台": "sect",
            "绿波洞": "cave", "大雪山福地": "cave", "后山禁地": "cave",
            "函谷关": "pass", "魁星岛": "island", "妖兽墓穴荒岛": "island",
            "南黎岛坊市": "market", "太岳山脉": "mountain", "黑沙漠": "mountain",
            "乌龙潭": "water", "乱流海域": "water", "双极海峡": "water",
            "山寨北大门": "village",
        }
        for name, want in cases.items():
            with self.subTest(name=name):
                self.assertEqual(type_place(name), want)

    def test_unclear_names_stay_empty(self):
        for name in ("某地", "演武场", "界壁", "一线天"):
            with self.subTest(name=name):
                self.assertIsNone(type_place(name))


class PlaceTypeContractTest(unittest.TestCase):
    def test_merge_keeps_and_fills_type(self):
        batches = [("batch-01", {"places": [
            {"id": "p_a", "name": "甲城", "level": 3, "branch": "continent", "type": "city"},
        ]}), ("batch-02", {"places": [
            {"name": "甲城", "level": 3, "branch": "continent"},
        ]})]
        places = merge_places(batches)
        self.assertEqual(places[0].get("type"), "city")

        batches = [("batch-01", {"places": [
            {"id": "p_b", "name": "乙村", "level": 3, "branch": "continent"},
        ]}), ("batch-02", {"places": [
            {"name": "乙村", "level": 3, "branch": "continent", "type": "village"},
        ]})]
        places = merge_places(batches)
        self.assertEqual(places[0].get("type"), "village", "重复行后出现 type 时也要补上")

    def test_validate_rejects_invalid_type(self):
        data = {"places": [{"id": "p_a", "name": "甲", "level": 1, "branch": "continent",
                            "type": "planet"}]}
        rep = Report()
        validate_places.check_levels(data, rep, build_index(data, {}))
        self.assertTrue(any("type 越界" in msg for _rule, msg in rep.errors), rep.errors)

    def test_lint_rejects_invalid_type_with_code(self):
        batch = {"places": [{"id": "p_a", "name": "甲", "level": 1, "branch": "continent",
                             "type": "planet"}]}
        records = []
        errors, _warnings = lint_check(batch, {}, None, records=records)
        self.assertTrue(any("type 越界" in e for e in errors), errors)
        self.assertIn("place_type_invalid", [r.get("code") for r in records], records)
        from novel_atlas.diagnostics import CODES
        self.assertIn("place_type_invalid", CODES)

    def test_empty_string_type_is_rejected_where_the_batch_is_written(self):
        # 「拿不准留空」被按字面写成 ""：不是「没写」。第一道闸门就要拦住并说明改法。
        place = {"id": "p_a", "name": "甲", "level": 3, "branch": "continent", "type": ""}
        records = []
        errors, _warnings = lint_check({"places": [place]}, {}, None, records=records)
        self.assertIn("place_type_invalid", [r.get("code") for r in records], records)
        self.assertTrue(any("空串" in e and "不写这个键" in e for e in errors), errors)

    def test_empty_string_type_is_shown_by_every_reader_that_rejects_it(self):
        place = {"id": "p_a", "name": "甲", "level": 3, "branch": "continent", "type": ""}
        rep = Report()
        validate_places.check_levels({"places": [place]}, rep, build_index({"places": [place]}, {}))
        self.assertTrue(any("空串" in msg for _rule, msg in rep.errors), rep.errors)
        rows = plan([place], {}, {})
        self.assertEqual([row[3] for row in rows], ["invalid"])
        self.assertIn("空串", rows[0][2])
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / PLACE_OVERRIDES).write_text(
                json.dumps({"items": [{"id": "p_a", "type": ""}]}), encoding="utf-8")
            with self.assertRaises(SystemExit) as raised:
                read_place_overrides(tmp)
            self.assertIn("空串", str(raised.exception))

    def test_absent_or_null_type_means_not_written(self):
        for extra in ({}, {"type": None}):
            with self.subTest(extra=extra):
                place = {"id": "p_b", "name": "乙", "level": 3, "branch": "continent", **extra}
                errors, _warnings = lint_check({"places": [place]}, {}, None)
                self.assertEqual([e for e in errors if "type" in e], [])
                rep = Report()
                validate_places.check_levels({"places": [place]}, rep,
                                             build_index({"places": [place]}, {}))
                self.assertEqual([msg for _rule, msg in rep.errors if "type" in msg], [])


class PlaceTypesScriptTest(unittest.TestCase):
    def _write(self, tmp, places, map_layout=None):
        book = Path(tmp)
        data = {"meta": {"title": "t"}, "places": places,
                "map_layout": map_layout or {"mode": "schematic", "canvas": [100, 100],
                                              "note": "示意坐标，非经纬度", "nodes": [], "regions": []}}
        write_atlas(book, data)
        return book

    def _run(self, *args):
        return subprocess.run([sys.executable, str(ROOT / "scripts" / "places.py"), *args],
                              capture_output=True, text=True, encoding="utf-8")

    def test_write_fills_explicit_and_name_types_and_updates_manifest(self):
        with tempfile.TemporaryDirectory() as tmp:
            atlas_stamps = [{"asset": "arch_village_01", "attach": "p_a", "x": 50, "y": 50}]
            book = self._write(tmp, [
                {"id": "p_root", "name": "东域", "level": 1, "branch": "continent"},
                {"id": "p_a", "name": "青云山", "level": 3, "branch": "continent",
                 "parent": "p_root"},
                {"id": "p_b", "name": "乌龙潭", "level": 3, "branch": "continent",
                 "parent": "p_root"},
                {"id": "p_c", "name": "演武场", "level": 4, "branch": "continent",
                 "parent": "p_b"},
                {"id": "p_d", "name": "某城", "level": 3, "branch": "continent",
                 "parent": "p_root", "type": "city"},
            ], {"mode": "schematic", "canvas": [100, 100], "note": "示意坐标，非经纬度",
                "nodes": [], "regions": [], "atlas": {"stamps": atlas_stamps}})
            r = self._run("--book", str(book), "write")
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            saved = {x["id"]: x for x in json.loads(
                (book / "atlas" / "places.json").read_text(encoding="utf-8"))}
            self.assertNotIn("type", saved["p_root"], "L1 不写 type")
            self.assertEqual(saved["p_a"]["type"], "village", "显式配图素材优先于名称")
            self.assertEqual(saved["p_b"]["type"], "water")
            self.assertNotIn("type", saved["p_c"], "名称看不出类型保持为空")
            self.assertEqual(saved["p_d"]["type"], "city", "已有 type 保留")
            # manifest 校验和同步更新
            from novel_atlas.store import check_atlas
            self.assertEqual(check_atlas(book), [])

            before = (book / "atlas" / "places.json").read_text(encoding="utf-8")
            r2 = self._run("--book", str(book), "write")
            self.assertEqual(r2.returncode, 0)
            self.assertEqual(before, (book / "atlas" / "places.json").read_text(encoding="utf-8"))

    def test_check_reports_invalid_without_writing(self):
        with tempfile.TemporaryDirectory() as tmp:
            book = self._write(tmp, [
                {"id": "p_a", "name": "甲", "level": 3, "branch": "continent", "type": "planet"},
            ])
            before = (book / "atlas" / "places.json").read_text(encoding="utf-8")
            r = self._run("--book", str(book), "check")
            self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
            self.assertIn("越界 1", r.stdout)
            self.assertEqual(before, (book / "atlas" / "places.json").read_text(encoding="utf-8"))

    def test_json_envelope(self):
        with tempfile.TemporaryDirectory() as tmp:
            book = self._write(tmp, [
                {"id": "p_a", "name": "甲城", "level": 3, "branch": "continent"},
            ])
            r = self._run("--book", str(book), "check", "--json")
            self.assertIn(r.returncode, (0, 1), r.stderr)
            doc = json.loads(r.stdout)
            for key in ("ok", "status", "command", "book"):
                self.assertIn(key, doc)
            self.assertEqual(doc["command"], "places check")
            self.assertEqual(doc["types"]["derivable"], 1)


@unittest.skipIf(harness.NODE is None, "没有 node：无法执行 viewer 的地图模型")
class AutoStampByPlaceTypeTest(unittest.TestCase):
    def test_pick_is_deterministic_by_place_id_and_falls_back(self):
        manifest = json.loads((ROOT / "atlas-kit" / "manifest.json").read_text(encoding="utf-8"))
        for asset in (manifest.get("assets") or []) + (manifest.get("support_assets") or []):
            asset["src"] = "data:image/gif;base64,R0lGODlhAQABAAAAACw="
        data = {
            "meta": {"title": "测试书", "chapters": 10},
            "entities": [], "places": [], "relations": [], "spatial_relations": [],
            "map_layout": {"mode": "schematic", "canvas": [100, 100],
                           "note": "示意坐标，非经纬度", "regions": [], "nodes": [], "atlas": {}},
            "_assets": manifest,
        }
        body = r'''
          const a = { id: 'p_m', name: '无名', rank: 2,
                      ref: { id: 'p_m', name: '无名', branch: 'continent', type: 'mountain' } };
          const b = { id: 'p_m2', name: '无名', rank: 2,
                      ref: { id: 'p_m2', name: '无名', branch: 'continent', type: 'mountain' } };
          const fallback = { id: 'p_f', name: '甲城', rank: 1,
                             ref: { id: 'p_f', name: '甲城', branch: 'continent' } };
          const noneTyped = { id: 'p_n', name: '甲城', rank: 1, marker: 'none',
                              ref: { id: 'p_n', name: '甲城', branch: 'continent', type: 'city' } };
          const noneFallback = { id: 'p_n2', name: '甲城', rank: 1, marker: 'none',
                                 ref: { id: 'p_n2', name: '甲城', branch: 'continent' } };
          const out = {
            first: api.autoStamp(a), second: api.autoStamp(a), other: api.autoStamp(b),
            fallback: api.autoStamp(fallback),
            noneTyped: api.autoStamp(noneTyped), noneFallback: api.autoStamp(noneFallback),
            widths: api.placeTypeWidths(),
            pools: api.placeTypePools()
          };
          process.stdout.write(JSON.stringify(out));
        '''
        out = harness.run_viewer(data, body)
        self.assertEqual(out["first"], out["second"], "同一地点每次挑同一张")
        self.assertIn(out["first"]["asset"], out["pools"]["mountain"])
        self.assertEqual(out["first"]["w"], 4.2)
        self.assertEqual(out["fallback"]["asset"], "arch_city_wall_01")
        self.assertIn(out["noneTyped"]["asset"], out["pools"]["city"],
                      "marker none 不阻断 place_type 配图")
        self.assertIsNone(out["noneFallback"], "marker none 阻断地名兜底配图")
        self.assertEqual(set(out["widths"]), set(PLACE_TYPES))
        self.assertEqual(set(out["pools"]), set(PLACE_TYPES))


if __name__ == "__main__":
    unittest.main()
