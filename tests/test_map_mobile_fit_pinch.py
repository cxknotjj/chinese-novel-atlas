"""移动端示意 2D 紧凑舞台等比取景与双指缩放（真实 viewer 纯函数 + 样式契约）。"""

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import _map_viewer_harness as harness  # noqa: E402
from novel_atlas.export.assets import load_css_source  # noqa: E402


def place(pid, name, level, parent=None):
    p = {"id": pid, "name": name, "level": level, "branch": "continent",
         "first_ch": 1, "desc": "", "attrs": {}}
    if parent:
        p["parent"] = parent
    return p


def node(pid, x, y, layer):
    return {"place": pid, "x": x, "y": y, "rank": 2, "layer": layer, "label": True}


def region(rid, name, layer, poly):
    return {"id": rid, "name": name, "shape": "land", "layer": layer,
            "polygon": poly, "parts": [{"polygon": [p[:] for p in poly]}]}


def fixture(canvas=(160, 100)):
    cw, ch = canvas
    poly = [[2, 2], [cw - 2, 2], [cw - 2, ch - 2], [2, ch - 2]]
    places = [
        place("p_land", "甲洲", 1),
        place("p_guo", "甲国", 2, "p_land"), place("p_city", "甲城", 3, "p_guo"),
        place("p_east", "东国", 2, "p_land"),
    ]
    nodes = [
        node("p_guo", 30, 35, "p_land"), node("p_city", 45, 50, "p_land"),
        node("p_east", cw - 35, 62, "p_land"),
    ]
    regions = [region("r_land", "甲洲", "p_land", poly)]
    return {
        "meta": {"title": "测试书", "chapters": 100},
        "entities": [],
        "places": places, "relations": [], "spatial_relations": [],
        "map_layout": {"mode": "schematic", "canvas": [cw, ch],
                       "note": "示意坐标，非经纬度",
                       "regions": regions, "nodes": nodes, "routes": [],
                       "atlas": {}, "political_regions": []},
    }


class MapMobileFitPureTest(unittest.TestCase):
    def run_js(self, data, js_body):
        wrapped = ("const __r = (() => {\n" + js_body + "\n})();\n"
                   "process.stdout.write(JSON.stringify(__r === undefined ? null : __r));")
        return harness.run_viewer(data, wrapped)

    def dom_prelude(self, inner_w, inner_h, stage_w, stage_h):
        return (
            f"global.window = {{ innerWidth: {inner_w}, innerHeight: {inner_h} }};\n"
            "const fakeStage = { style: {}, id: 'mapStage',\n"
            f"  getBoundingClientRect: () => ({{ width: {stage_w}, height: {stage_h}, left: 0, top: 0 }}) }};\n"
            "global.document = { getElementById: id => (id === 'mapStage' ? fakeStage : null) };\n"
        )

    def test_compact_boundary_matches_css_media(self):
        r = self.run_js(fixture(), r"""
          return {
            portraitPhone: api.compactStageSize(390, 844),
            landscapePhone: api.compactStageSize(844, 390),
            tablet: api.compactStageSize(768, 1024),
            edge800: api.compactStageSize(800, 900),
            desktop: api.compactStageSize(1424, 749),
            shortDesk: api.compactStageSize(1200, 540),
            justWide: api.compactStageSize(801, 561)
          };
        """)
        self.assertTrue(r["portraitPhone"])
        self.assertTrue(r["landscapePhone"], "手机横屏 844×390 高度小于 560，必须命中紧凑舞台")
        self.assertTrue(r["tablet"])
        self.assertTrue(r["edge800"])
        self.assertFalse(r["desktop"], "正常桌面 1424×749 不得进入紧凑取景")
        self.assertTrue(r["shortDesk"])
        self.assertFalse(r["justWide"])

        css = load_css_source(ROOT / "template/viewer.html")
        self.assertIn("(max-width: 800px)", css)
        self.assertIn("(max-height: 560px)", css)

    def test_compact_map_fit_is_uniform_and_centered(self):
        data = fixture((160, 100))
        # pad=14, rectW=374 → k=(374-28)/160=2.1625, targetH=100*k+28=244.25
        stage_h = 100 * ((374 - 28) / 160) + 28
        r = self.run_js(data, self.dom_prelude(390, 844, 374, stage_h) + """
          api.build();
          return api.fit();
        """)
        self.assertAlmostEqual(r["kx"], r["ky"], places=9, msg="紧凑舞台必须 kx=ky 严格等比")
        self.assertAlmostEqual(r["fitKx"], r["fitKy"], places=9)
        self.assertAlmostEqual(r["fitKx"], r["kx"], places=9)
        self.assertAlmostEqual(r["k"], r["kx"], places=9)
        self.assertAlmostEqual(r["x"], 14, places=6)
        self.assertAlmostEqual(r["y"], 14, places=6)
        self.assertAlmostEqual(160 * r["kx"], 374 - 28, places=6)
        self.assertAlmostEqual(100 * r["ky"], stage_h - 28, places=6)

    def test_desktop_non_compact_fit_unchanged(self):
        data = fixture((160, 100))
        r = self.run_js(data, self.dom_prelude(1424, 749, 1280, 485.2) + """
          api.build();
          return api.fit();
        """)
        # 桌面保留既有 baseKx=rect.width/CW, baseKy=rect.height/CH 拉满舞台
        self.assertAlmostEqual(r["kx"], 8.0, places=9)
        self.assertAlmostEqual(r["ky"], 4.852, places=9)
        self.assertAlmostEqual(r["x"], 0, places=9)
        self.assertAlmostEqual(r["y"], 0, places=9)

    def test_compact_single_layer_and_free_are_uniform(self):
        data = fixture((160, 100))
        # single layer p_guo subtree
        r1 = self.run_js(data, self.dom_prelude(390, 844, 374, 405) + """
          api.build();
          api.setLayer('p_guo');
          return api.fit();
        """)
        self.assertAlmostEqual(r1["kx"], r1["ky"], places=9)

        # free content outside canvas
        data2 = fixture((160, 100))
        data2["map_layout"]["nodes"][0]["x"] = -25
        data2["map_layout"]["canvasMode"] = "free"
        r2 = self.run_js(data2, self.dom_prelude(390, 844, 374, 405) + """
          api.build();
          api.setLayer('all');
          const out = api.outside();
          const v = api.fit();
          return { out, v };
        """)
        self.assertTrue(r2["out"], "前置条件：free 画布存在越界节点")
        self.assertAlmostEqual(r2["v"]["kx"], r2["v"]["ky"], places=9)

    def test_compact_stage_height_formula_and_dom_sync(self):
        r = self.run_js(fixture(), self.dom_prelude(390, 844, 374, 465.2) + """
          const fullH = api.compactStageHeight(374, 844, true, 160, 100);
          const freePortrait = api.compactStageHeight(374, 844, false, 160, 100);
          const freeLand = api.compactStageHeight(819, 390, false, 160, 100);
          const fullLandCap = api.compactStageHeight(819, 390, true, 160, 100);
          fakeStage.style.height = '';
          const c1 = api.syncCompactStageHeight(fakeStage);
          const firstH = fakeStage.style.height;
          const c2 = api.syncCompactStageHeight(fakeStage);
          global.window.innerWidth = 1440; global.window.innerHeight = 900;
          const c3 = api.syncCompactStageHeight(fakeStage);
          return { fullH, freePortrait, freeLand, fullLandCap, c1, firstH, c2, c3, cleared: fakeStage.style.height };
        """)
        self.assertAlmostEqual(r["fullH"], 100 * (346 / 160) + 28, places=6)
        self.assertEqual(r["freePortrait"], 405)
        self.assertEqual(r["freeLand"], 187)
        self.assertEqual(r["fullLandCap"], 218, "横屏全画布舞台高须受视口高度上限约束（390*0.56≈218），mapFit 内部仍 kx=ky 等比居中")
        self.assertTrue(r["c1"])
        self.assertTrue(r["firstH"].endswith("px"))
        self.assertFalse(r["c2"], "相同高度重复调用必须幂等不写 DOM")
        self.assertTrue(r["c3"], "从窄视口回到桌面必须清掉内联高度")
        self.assertEqual(r["cleared"], "")

    def test_pinch_step_scales_about_midpoint_and_pans(self):
        # 初始 kx=ky=2，锚点 (100, 80)
        r = self.run_js(fixture(), """
          api.setView({ x: 0, y: 0, k: 2, kx: 2, ky: 2, fitKx: 2, fitKy: 2 });
          const before = api.pinchStep({ mx: 100, my: 80, d: 50 }, 50, 80, 150, 80);
          const v1 = before.view;
          const after = api.pinchStep(before.next, 80, 60, 180, 60);
          const v2 = after.view;
          const wx = (100 - 0) / 2, wy = (80 - 0) / 2;
          return {
            kx1: v1.kx, ky1: v1.ky,
            wScreenX1: wx * v1.kx + v1.x, wScreenY1: wy * v1.ky + v1.y,
            kx2: v2.kx, ky2: v2.ky,
            pX2: wx * v2.kx + v2.x, pY2: wy * v2.ky + v2.y,
            next2: after.next
          };
        """)
        self.assertAlmostEqual(r["kx1"], 4.0, places=9)
        self.assertAlmostEqual(r["ky1"], 4.0, places=9)
        self.assertAlmostEqual(r["wScreenX1"], 100, places=6, msg="捏合锚点处世界点必须不动")
        self.assertAlmostEqual(r["wScreenY1"], 80, places=6)
        self.assertAlmostEqual(r["kx2"], 4.0, places=9, msg="指距不变平移不得改变缩放")
        self.assertAlmostEqual(r["ky2"], 4.0, places=9)
        self.assertAlmostEqual(r["pX2"], 130, places=6, msg="双指中点平移时锚点世界坐标跟随移动 (+30)")
        self.assertAlmostEqual(r["pY2"], 60, places=6, msg="双指中点平移时锚点世界坐标跟随移动 (-20)")
        self.assertAlmostEqual(r["next2"]["d"], 100, places=6)

    def test_pinch_step_clamps_035_to_6_and_recovers_immediately(self):
        r = self.run_js(fixture(), """
          api.setView({ x: 0, y: 0, k: 2, kx: 2, ky: 2, fitKx: 2, fitKy: 2 });
          let half = 5;
          let st = { mx: 100, my: 100, d: half * 2 };
          for (let i = 0; i < 40; i++) {
            half *= 1.15;
            st = api.pinchStep(st, 100 - half, 100, 100 + half, 100).next;
          }
          const maxKx = api.pinchStep(st, 100 - half, 100, 100 + half, 100).view.kx;
          // 触及上限后立刻小幅内收，必须马上缩小（无空行程迟滞）
          half *= 0.9;
          const afterOneShrink = api.pinchStep(st, 100 - half, 100, 100 + half, 100).view.kx;
          for (let i = 0; i < 60; i++) {
            half *= 0.85;
            st = api.pinchStep(st, 100 - half, 100, 100 + half, 100).next;
          }
          half *= 0.5;
          const minKx = api.pinchStep(st, 100 - half, 100, 100 + half, 100).view.kx;
          return { maxKx, afterOneShrink, minKx };
        """)
        self.assertAlmostEqual(r["maxKx"], 12.0, places=6, msg="最大缩放为 fitKx 的 6 倍（z=6）")
        self.assertLess(r["afterOneShrink"], 12.0 - 0.01, msg="到顶后立即内收须马上缩小，不得有空行程迟滞")
        self.assertAlmostEqual(r["minKx"], 0.7, places=6, msg="最小缩放为 fitKx 的 0.35 倍（z=0.35）")

    def test_pinch_step_preserves_desktop_fit_ratio(self):
        r = self.run_js(fixture(), """
          api.setView({ x: 0, y: 0, k: 5, kx: 8, ky: 5, fitKx: 8, fitKy: 5 });
          const r1 = api.pinchStep({ mx: 200, my: 100, d: 40 }, 180, 100, 260, 100);
          return r1.view;
        """)
        self.assertAlmostEqual(r["kx"], 8 * 2, places=9)
        self.assertAlmostEqual(r["ky"], 5 * 2, places=9)
        self.assertAlmostEqual(r["kx"] / r["ky"], 8 / 5, places=9, msg="非紧凑桌面下双指缩放也不改变既有 kx/ky 比")


class MapMobileFitContractTest(unittest.TestCase):
    def test_footer_template_and_css_touch_hint(self):
        html = (ROOT / "template/viewer.html").read_text(encoding="utf-8")
        self.assertIn("map-help-desk", html)
        self.assertIn("map-help-touch", html)
        css = load_css_source(ROOT / "template/viewer.html")
        self.assertIn(".map-help-touch", css)
        self.assertIn("@media (pointer: coarse)", css)
        ui = (ROOT / "template/70-map-ui.js").read_text(encoding="utf-8")
        self.assertIn("双指缩放 · 单指平移", ui)

    def test_pinch_uses_single_zoom_entry_and_local_pointer_state(self):
        ui = (ROOT / "template/70-map-ui.js").read_text(encoding="utf-8")
        model = (ROOT / "template/50-map-model.js").read_text(encoding="utf-8")
        self.assertIn("activePointers", ui)
        self.assertIn("mapPinchStep", model)
        self.assertIn("mapPinchStep", ui)
        self.assertIn("function mapFit", model)
        # 双指数学复用 zoomMapBy 限幅，不在 70 里另写第二套 0.35/6 限幅
        pinch_fn = model[model.index("function mapPinchStep"):]
        pinch_fn = pinch_fn[:pinch_fn.index("\n  }\n") + 5]
        self.assertIn("zoomMapBy(", pinch_fn)


if __name__ == "__main__":
    unittest.main()
