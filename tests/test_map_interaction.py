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

    def test_export_layout_json_available_without_edit_mode(self):
        """导出 map_layout JSON 随时可点，不要求先进编排；Blob 下载延迟释放 URL。"""
        ui = (VIEWER / "70-map-ui.js").read_text(encoding="utf-8")
        self.assertIn("if (save) save.disabled = !can2d;", ui,
                      "普通查看 2D 地图时导出按钮不应被禁用")
        self.assertNotIn("save.disabled = !(can2d && mapEditMode)", ui)
        self.assertIn("function downloadBlobFile(name, blob)", ui)
        self.assertIn("document.body.appendChild(a);", ui)
        self.assertIn("setTimeout(() => URL.revokeObjectURL(url), 1000);", ui)
        self.assertNotIn("URL.revokeObjectURL(a.href);", ui,
                         "点击后同步 revoke 会让下载在部分浏览器被取消")


    def test_region_and_political_click_contract(self):
        """非编辑模式：节点 > 势力面 > 区块面；区块看地点详情，势力档案带覆盖地点入口。"""
        ui = (VIEWER / "70-map-ui.js").read_text(encoding="utf-8")
        detail = (VIEWER / "72-map-detail.js").read_text(encoding="utf-8")
        graph = (VIEWER / "20-graph-interaction.js").read_text(encoding="utf-8")
        scene = (VIEWER / "68-map-scene.js").read_text(encoding="utf-8")
        model = (VIEWER / "50-map-model.js").read_text(encoding="utf-8")
        # 命中顺序：先势力面、再区块；节点分支在前
        click = ui[ui.index("const pol = mapPressNode ? null : mapPoliticalAt(mx, my);"):]
        self.assertIn("renderLite(org, { places:", click)
        self.assertIn("activateMapNode(mapPressNode.id)", click)
        self.assertIn("const region = mapPickRegion(mx, my);", click)
        self.assertIn("map2dRegionPlace(region)", click)
        self.assertIn("openMapDetail(place.id)", click)
        self.assertLess(click.index("renderLite(org, { places:"), click.index("mapPickRegion(mx, my)"))
        self.assertLess(click.index("activateMapNode(mapPressNode.id)"), click.index("mapPickRegion(mx, my)"))
        # openMapDetail：统一走抽屉地点详情（不调 mapDetailJump），抽屉不可用回落右侧面板
        fn = detail[detail.index("function openMapDetail(placeId)"):]
        fn = fn[:fn.index("\n  }\n") + 5]
        self.assertIn("mapDetailShowInfo(placeId, true)", fn)
        self.assertIn("openMapPlace(placeId)", fn)
        self.assertNotIn("mapDetailJump", fn, "L3 容器区块也展示地点详情，不直接开局部图")
        # 势力档案：覆盖地点 chip → openMapDetail
        self.assertIn("function renderLite(r, opts)", graph)
        self.assertIn("opts.places", graph)
        self.assertIn("tpl-map-child-chip", graph)
        self.assertIn("openMapDetail(pid)", graph)
        # 悬停：普通模式 pointer + 区块描边 / 势力面提亮
        self.assertIn("mapHoverPolitical = (!mapHoverNode && !mapHoverEdge && !mapEditMode) ? mapPoliticalAt(mx, my) : null;", ui)
        self.assertIn("mapHoverPolitical = null", model)
        self.assertIn("if (mapHoverPolitical && !mapEditMode)", scene)
        self.assertIn("} else if (mapHoverRegion) {\n        drawRegionOutline(mapHoverRegion, false);", scene)
        self.assertIn("点击查看地点详情", scene)


if __name__ == "__main__":
    unittest.main()
