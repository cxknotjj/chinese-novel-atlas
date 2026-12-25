"""地图全屏模式契约与取景协同测试。

不依赖小说专有名词：模型用甲国/甲洲虚构代号，DOM 契约断言只检查通用类名与函数结构。
"""
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import _map_viewer_harness as harness  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = ROOT / "template"


def fixture():
    return {
        "meta": {"title": "测试书"},
        "entities": [],
        "places": [
            {"id": "p_land", "name": "甲洲", "type": "geography", "level": "L1"},
            {"id": "p_guo", "name": "甲国", "type": "geography", "level": "L2", "parent": "p_land"},
            {"id": "p_city", "name": "甲城", "type": "location", "level": "L3", "parent": "p_guo"},
        ],
        "map_layout": {
            "mode": "schematic",
            "canvas": [160, 100],
            "nodes": [
                {"place": "p_guo", "x": 40, "y": 45},
                {"place": "p_city", "x": 80, "y": 55},
            ],
            "regions": [
                {"id": "r_guo", "layer": "p_guo", "level": "L2",
                 "polygon": [[20, 25], [70, 25], [70, 75], [20, 75]]},
            ],
        },
    }


class MapFullscreenTemplateTest(unittest.TestCase):
    def setUp(self):
        html = (TEMPLATE / "viewer.html").read_text(encoding="utf-8")
        m = re.search(r'<template id="tpl-map-page">([\s\S]*?)</template>', html)
        self.assertIsNotNone(m, "缺少 tpl-map-page 模板")
        self.tpl = m.group(1)

    def test_entry_and_fs_overlay_controls_exist(self):
        self.assertIn("data-map-fs-enter", self.tpl)
        self.assertRegex(self.tpl, r'id="mapFsUi"[^>]*\bhidden\b')
        self.assertIn("data-map-fs-exit", self.tpl)
        self.assertIn('data-map-fs-panel', self.tpl)
        self.assertRegex(self.tpl, r'id="mapFsPanel"[^>]*\bhidden\b')
        self.assertIn("map-fs-layer-sel", self.tpl)
        for mode in ("map2d", "m2", "topo"):
            self.assertIn(f'data-map-mode="{mode}"', self.tpl)

    def test_fs_overlay_reuses_zoom_and_mode_attrs_without_duplicate_ids(self):
        ids = re.findall(r'\bid="([^"]+)"', self.tpl)
        self.assertEqual(len(ids), len(set(ids)), f"tpl-map-page 内出现重复 id：{ids}")
        for z in ("in", "out", "reset", "one"):
            self.assertIn(f'data-zoom="{z}"', self.tpl)
        self.assertIn('class="map-zoom-value"', self.tpl)
        self.assertNotIn('class="map-zoom-value" id="mapZoomValue"', self.tpl)


class MapFullscreenModelTest(unittest.TestCase):
    def run_js(self, js_body):
        return harness.run_viewer(
            fixture(),
            "const fsModelOut = (() => {" + js_body + "})(); process.stdout.write(JSON.stringify(fsModelOut));",
        )

    def test_compact_stage_height_cleared_in_fullscreen(self):
        r = self.run_js("""
          global.window = { innerWidth: 390, innerHeight: 844 };
          const st = { style: { height: '244.25px' }, getBoundingClientRect: () => ({ width: 374, height: 244.25 }) };
          api.setFs(false);
          const normalChanged = api.syncCompactStageHeight(st);
          const normalH = st.style.height;
          st.style.height = '244.25px';
          api.setFs(true);
          const fsChanged = api.syncCompactStageHeight(st);
          const fsH = st.style.height;
          return { normalChanged, normalH, fsChanged, fsH };
        """)
        self.assertTrue(r["normalChanged"])
        self.assertGreater(float(r["normalH"].replace("px", "")), 100)
        self.assertTrue(r["fsChanged"])
        self.assertEqual(r["fsH"], "", "全屏时不得保留紧凑舞台固定内联高度")

    def test_fullscreen_2d_fit_is_uniform_even_in_tall_portrait_stage(self):
        r = self.run_js("""
          global.window = { innerWidth: 390, innerHeight: 844 };
          api.build();
          api.setFs(false);
          const before = api.fitInStage(390, 800);
          api.setFs(true);
          const after = api.fitInStage(390, 800);
          return { beforeKx: before.kx, beforeKy: before.ky, afterKx: after.kx, afterKy: after.ky,
                   afterFitKx: after.fitKx, afterFitKy: after.fitKy };
        """)
        self.assertAlmostEqual(r["beforeKx"], 2.2625, places=6, msg="紧凑视口非全屏本身已是 kx=ky 等比")
        self.assertAlmostEqual(r["afterKx"], r["afterKy"], places=9)
        self.assertAlmostEqual(r["afterFitKx"], r["afterFitKy"], places=9)
        # 390×800 全屏全画布等比 k = min((390-28)/160, (800-28)/100) = 2.2625
        self.assertAlmostEqual(r["afterKx"], 2.2625, places=6)

    def test_desktop_fullscreen_uses_uniform_fit_but_desktop_normal_keeps_stage_ratio(self):
        r = self.run_js("""
          global.window = { innerWidth: 1440, innerHeight: 900 };
          api.build();
          api.setFs(false);
          const normal = api.fitInStage(1280, 485);
          api.setFs(true);
          const fs = api.fitInStage(1440, 900);
          return { nx: normal.kx, ny: normal.ky, fx: fs.kx, fy: fs.ky, ffitx: fs.fitKx, ffity: fs.fitKy };
        """)
        self.assertAlmostEqual(r["nx"], 1280 / 160, places=6)
        self.assertAlmostEqual(r["ny"], 485 / 100, places=6)
        self.assertAlmostEqual(r["fx"], r["fy"], places=9, msg="桌面全屏也必须 kx=ky 等比不拉伸")
        # 全屏 100% 全览地图顶边必须落在顶部浮条安全区（>=48px）之下，不被浮条压字
        r2 = self.run_js('''
          global.window = { innerWidth: 1440, innerHeight: 900 };
          api.build();
          api.setFs(true);
          const f = api.fitInStage(1440, 900);
          return { topEdge: f.y, bottomEdge: f.y + 100 * f.ky, kh: 900 };
        ''')
        self.assertGreaterEqual(r2["topEdge"], 48)
        self.assertLessEqual(r2["bottomEdge"], 900)
        self.assertAlmostEqual(r["ffitx"], r["ffity"], places=9)


class MapFullscreenSourceCssTest(unittest.TestCase):
    def test_fullscreen_controller_and_listeners(self):
        ui = (TEMPLATE / "70-map-ui.js").read_text(encoding="utf-8")
        for fn in ("enterMapFullscreen", "exitMapFullscreen", "syncMapFsUI", "bindMapFsGlobalListeners"):
            self.assertIn(f"function {fn}(", ui)
        for token in ("requestFullscreen", "fullscreenchange", "popstate", "pushState"):
            self.assertIn(token, ui)
        self.assertIn("mapDetailOpen()", ui)
        # Esc 使用 window 捕获阶段监听（第 3 参 true），先于 document 冒泡抽屉监听判断
        self.assertRegex(ui, r"window\.addEventListener\('keydown',[\s\S]*?,\s*true\s*\)")
        # renderMap 内 syncMapFsUI 调用必须早于 mapModel.fallback 提前 return
        render_part = ui[ui.index("function renderMap()"):ui.index("function mapSyncCanvasBacking(")]
        self.assertIn("syncMapFsUI()", render_part)
        self.assertLess(render_part.index("syncMapFsUI()"), render_part.index("if (mapModel.fallback)"))
        # mapResize 保持视野分支在全屏下也维持 kx=ky
        resize_part = ui[ui.index("function mapResize(preserveView)"):]
        self.assertIn("mapCompactStage() || mapFsOn", resize_part[:resize_part.index("window.addEventListener('resize'")])

    def test_set_view_exits_fullscreen_when_leaving_map(self):
        views = (TEMPLATE / "30-views.js").read_text(encoding="utf-8")
        s = views.index("async function setView(")
        e = views.index("document.querySelectorAll('.tab').forEach", s)
        body = views[s:e]
        self.assertIn("mapFsOn", body)
        self.assertIn("exitMapFullscreen(", body)

    def test_sync_zoom_label_updates_all_zoom_values(self):
        model = (TEMPLATE / "50-map-model.js").read_text(encoding="utf-8")
        s = model.index("function syncMapZoomLabel()")
        e = model.index("function ", s + 10)
        self.assertIn("querySelectorAll('.map-zoom-value')", model[s:e])
        # mapFit 全屏走紧凑等比分支
        s2 = model.index("function mapFit()")
        e2 = model.index("function mapZoomScale()", s2)
        self.assertIn("mapCompactStage() || mapFsOn", model[s2:e2])

    def test_css_fullscreen_rules_and_theme_tokens(self):
        css = (TEMPLATE / "60-map.css").read_text(encoding="utf-8")
        self.assertIn("body.map-fs-on #map", css)
        self.assertIn("body.map-fs-on #map .map-stage", css)
        self.assertIn("body.map-fs-on #map .map-subbar", css)
        self.assertIn(".map-fs-ui", css)
        self.assertIn(".map-fs-bar", css)
        s = css.index("body.map-fs-on #map {")
        block = css[s:s + 350]
        self.assertIn("position: fixed", block)
        self.assertIn("z-index: 40", block)
        self.assertIn("var(--paper)", block)


if __name__ == "__main__":
    unittest.main()
