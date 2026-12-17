"""地图交互回归护栏：拖拽平移用 Pointer Events，缩放百分比跟随 drawMap 更新。

这类行为主要发生在浏览器里，单测不做完整 DOM 仿真；这里锁定源码契约，
防止后续拆分模块时把 pointer 处理器或百分比同步改回静态控件。
"""

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
import sys as _sys
_sys.path.insert(0, str(ROOT / "scripts"))
from novel_atlas.export.assets import load_css_source as _load_css

def read_css(base):
    return _load_css(Path(base) / "viewer.html")
VIEWER = ROOT / "template"


def read_viewer():
    return "\n\n".join(p.read_text(encoding="utf-8")
                        for p in sorted(VIEWER.glob("*.js")))


class MapInteractionContractTest(unittest.TestCase):
    def test_pointer_drag_and_live_zoom_label(self):
        ui = read_viewer()
        model = read_viewer()
        css = read_css(ROOT / "template")

        for handler in ("onpointerdown", "onpointermove", "onpointerup", "onpointercancel"):
            self.assertIn(handler, ui, f"缺少 {handler}：触屏/鼠标拖拽会失效")
        self.assertNotIn("onmousedown", ui, "不应回退到只在空白处生效的 mouse 拖拽")
        self.assertIn("mapPanning = !mapDragNode", ui)
        self.assertIn("e.button === 2", ui, "桌面端缺少右键平移分支")
        self.assertIn("oncontextmenu", ui, "右键平移必须拦截浏览器右键菜单")
        self.assertIn("mapView.x += dx", ui)
        self.assertIn("mapView.y += dy", ui)

        self.assertIn("function syncMapZoomLabel", model)
        self.assertIn("syncMapZoomLabel();", model)
        self.assertIn("Math.round(mapZoomScale() * 100)", model)
        self.assertIn("mapZoomValue", ui)
        self.assertIn("touch-action: none", css, "画布需禁用浏览器默认触控手势")

    def test_block_drag_and_wysiwyg_contract(self):
        ui = read_viewer()
        model = read_viewer()
        html = (VIEWER / "viewer.html").read_text(encoding="utf-8")
        cli = (ROOT / "scripts" / "atlas_map.py").read_text(encoding="utf-8")
        for name in ("map2dRegionAtWorld", "map2dTranslateLayout",
                     "map2dTranslateModel", "map2dBlockBounds", "bakeResolvedLayout"):
            self.assertIn(name, model, f"缺少区块拖拽/最终坐标助手 {name}")
        for name in ("mapPickRegion", "mapBeginBlockDrag", "mapApplyBlockDrag",
                     "mapEditRegion", "mi-node-only", "mapEditPersist"):
            self.assertIn(name, ui + html, f"缺少编排器契约 {name}")
        self.assertIn("apply-layout", cli, "atlas_map.py 缺少 apply-layout 子命令")
        self.assertIn("mapSaveLocalLayout", model)
        self.assertIn("mapRestoreSavedLayout", model)


if __name__ == "__main__":
    unittest.main()
