"""底件精简契约：移除的五张图及其 id 不得在真相源或副本里复活。

2026-12-17 移除五张 webp 以给 skill 包瘦身；三张换成同类素材，
两张（plinth 台基垫图、dead_tree 唯一植被）直接删引用。这里守住
删干净这件事，防止以后有人从历史产物把旧 id 抄回真相源。
"""

import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REMOVED = (
    "geo_l3_island_rock_01",
    "geo_l3_town_02",
    "geo_l4_plinth_01",
    "terrain_peak_02",
    "veg_dead_tree_01",
)
REMOVED_FILES = tuple(f"resource_{name}.webp" for name in REMOVED)


class KitAssetPruneTest(unittest.TestCase):
    def test_removed_images_absent_from_source_and_vendor(self):
        for base in (ROOT / "atlas-kit", ROOT / "skills" / "novel-atlas" / "atlas-kit"):
            for name in REMOVED_FILES:
                self.assertFalse((base / name).exists(), f"{base.name} 里仍残留 {name}")

    def test_removed_ids_absent_from_ref_sources(self):
        for rel in (
            "atlas-kit/manifest.json",
            "template/60-map-surface.js",
            "atlas-kit/worlds/fanren/world.json",
            "atlas-kit/worlds/test-novel/world.json",
            "output/fictional/atlas/spatial.json",
            "skills/novel-atlas/atlas-kit/manifest.json",
            "skills/novel-atlas/template/viewer.js",
        ):
            text = (ROOT / rel).read_text(encoding="utf-8")
            for name in REMOVED:
                self.assertNotIn(name, text, f"{rel} 仍引用已删素材 {name}")

    def test_manifest_counts_match_entries(self):
        for rel in ("atlas-kit/manifest.json",
                    "skills/novel-atlas/atlas-kit/manifest.json"):
            data = json.loads((ROOT / rel).read_text(encoding="utf-8"))
            files = [a.get("file") for a in
                     (data.get("assets") or []) + (data.get("support_assets") or [])]
            self.assertEqual(data["raster_count"], len(files), rel)
            self.assertEqual(data["web_asset_count"], len(files), rel)

    def test_surviving_assets_all_present_in_vendor(self):
        src = json.loads((ROOT / "atlas-kit" / "manifest.json").read_text(encoding="utf-8"))
        for a in (src.get("assets") or []) + (src.get("support_assets") or []):
            rel = a.get("file") or ""
            self.assertTrue((ROOT / "atlas-kit" / rel).is_file(), f"源 kit 缺 {rel}")
            self.assertTrue((ROOT / "skills" / "novel-atlas" / "atlas-kit" / rel).is_file(),
                            f"skill 副本缺 {rel}")

    def test_auto_stamp_assets_exist(self):
        """ATLAS_AUTO_STAMP 引用的每个素材 id 都必须是 manifest 里可用的 web 资产。

        arch_dock_01 不在 manifest 里，dock 自动配图会静默失败（渡口类 L3 根拿到自动名额也画不出楼）。
        """
        for base in (ROOT, ROOT / "skills" / "novel-atlas"):
            manifest = json.loads(
                (base / "atlas-kit" / "manifest.json").read_text(encoding="utf-8"))
            usable = {
                a["id"] for a in (manifest.get("assets") or []) + (manifest.get("support_assets") or [])
                if a.get("web") and a.get("type") not in ("support", "base")
            }
            js_path = base / "template" / "60-map-surface.js"
            js = (js_path if js_path.exists() else base / "template" / "viewer.js").read_text(encoding="utf-8")
            start = js.index("const ATLAS_AUTO_STAMP = {")
            block = js[start:js.index("};", start)]
            ids = re.findall(r"asset:\s*'([^']+)'", block)
            self.assertTrue(ids, f"{base} 未解析到 ATLAS_AUTO_STAMP 资产")
            missing = [i for i in ids if i not in usable]
            self.assertEqual(missing, [], f"{base} ATLAS_AUTO_STAMP 引用了不可用素材：{missing}")


if __name__ == "__main__":
    unittest.main()
