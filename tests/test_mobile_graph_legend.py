"""手机端图谱图例回归测试。

图例在手机上默认收起，只留一个「图例」按钮；展开后盖在画布上方，
且必须可滚动，避免 20 多个势力色块把整个图谱压没。
"""

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
import sys as _sys
_sys.path.insert(0, str(ROOT / "scripts"))
from novel_atlas.export.assets import load_css_source as _load_css

def read_css(base):
    return _load_css(Path(base) / "viewer.html")


class MobileGraphLegendTest(unittest.TestCase):
    def assert_mobile_legend(self, base: Path, label: str) -> None:
        html = (base / "viewer.html").read_text(encoding="utf-8")
        css = read_css(base)
        # 仓库里模块平铺在 template/；skill 只放合并后的 viewer.js
        module = base / "90-search-boot.js"
        js = module.read_text(encoding="utf-8") if module.exists() \
            else (base / "viewer.js").read_text(encoding="utf-8")

        self.assertIn('id="legendToggle"', html, f"{label} 缺少手机端图例按钮")
        self.assertIn('aria-controls="legend"', html, f"{label} 图例按钮缺少 aria-controls")
        self.assertIn("classList.toggle('mobile-open')", js, f"{label} 图例按钮没有绑定展开状态")
        self.assertIn("#legend.mobile-open", css, f"{label} 缺少展开态样式")
        self.assertIn("max-height: 42vh", css, f"{label} 展开态没有限高/滚动")
        self.assertIn("overflow-y: auto", css, f"{label} 展开态不可滚动")

    def test_shared_template_and_vendored_skill(self):
        for rel in ("template", "skills/novel-atlas/template"):
            with self.subTest(path=rel):
                self.assert_mobile_legend(ROOT / rel, rel)

    def test_built_demo_pages(self):
        for rel in ("demo/index.html",):
            path = ROOT / rel
            if not path.exists():
                continue
            with self.subTest(path=rel):
                text = path.read_text(encoding="utf-8")
                self.assertIn('id="legendToggle"', text, f"{rel} 未包含手机端图例按钮")
                self.assertIn("#legend.mobile-open", text, f"{rel} 未包含手机端图例样式")


class ViewLoadingStateTest(unittest.TestCase):
    """数据切片没加载完时的等待页：骨架屏 + 居中的加载指示。"""

    def assert_loading_state(self, base: Path, label: str) -> None:
        html = (base / "viewer.html").read_text(encoding="utf-8")
        css = read_css(base)
        module = base / "30-views.js"
        js = module.read_text(encoding="utf-8") if module.exists() \
            else (base / "viewer.js").read_text(encoding="utf-8")
        self.assertIn('id="viewLoading"', html, f"{label} 缺少等待页容器")
        # 首屏（总览）也要能先看到骨架：等待页默认可见
        self.assertIn('aria-busy="true"', html, f"{label} 等待页没有默认进入忙碌态")
        # 刷新非总览页时，首屏骨架要先对齐 URL 里的视图
        self.assertIn("首屏骨架先对齐 URL 里的视图", html, f"{label} 首屏骨架没有对齐当前视图")
        self.assertIn("t.dataset.view === tabView", html, f"{label} 首屏没有同步高亮 tab")
        self.assertIn('class="vl-spinner"', html, f"{label} 缺少加载转圈")
        self.assertIn(".view-loading", css, f"{label} 缺少等待页样式")
        self.assertIn(".vl-head", css, f"{label} 缺少加载指示布局")
        self.assertIn("justify-content: center", css, f"{label} 的加载指示没有居中")
        self.assertIn("function showViewLoading", js, f"{label} 没有显示等待页")
        self.assertIn("function hideViewLoading", js, f"{label} 没有隐藏等待页")
        self.assertIn("function viewLoadingSkeleton", js, f"{label} 缺少骨架屏")
        self.assertIn("正在拉取", js, f"{label} 缺少加载说明文案")

    def test_shared_template_and_vendored_skill(self):
        for rel in ("template", "skills/novel-atlas/template"):
            with self.subTest(path=rel):
                self.assert_loading_state(ROOT / rel, rel)

    def test_built_demo_page(self):
        path = ROOT / "demo/index.html"
        if not path.exists():
            return
        text = path.read_text(encoding="utf-8")
        self.assertIn('id="viewLoading"', text, "demo 未包含等待页")
        self.assertIn(".vl-spinner", text, "demo 未包含等待页样式")


class MobileGraphDragTest(unittest.TestCase):
    """手机端图谱：按在节点上可以拖动，轻点仍然能选中。"""

    def assert_mobile_drag(self, base: Path, label: str) -> None:
        module = base / "20-graph-interaction.js"
        js = module.read_text(encoding="utf-8") if module.exists() \
            else (base / "viewer.js").read_text(encoding="utf-8")
        self.assertIn("按在节点上就抓节点", js, f"{label} 触屏没有把节点设为拖拽目标")
        self.assertIn("let pressStart", js, f"{label} 缺少轻点位移阈值")
        self.assertIn("const slop = e.pointerType === 'mouse' ? 3 : 10", js,
                      f"{label} 触屏移动阈值不对")
        self.assertIn("const tapSlop = e.pointerType === 'mouse' ? 6 : 12", js,
                      f"{label} 触屏轻点判定过严")
        self.assertIn("if (!(keepSelection && mobile)) selectId = null", js,
                      f"{label} 手机端关闭面板后没有保留选中虚化")
        self.assertIn("closePanel(true)", js, f"{label} 面板关闭没有走保留选中分支")

    def test_shared_template_and_vendored_skill(self):
        for rel in ("template", "skills/novel-atlas/template"):
            with self.subTest(path=rel):
                self.assert_mobile_drag(ROOT / rel, rel)

    def test_built_demo_page(self):
        path = ROOT / "demo/index.html"
        if not path.exists():
            return
        text = path.read_text(encoding="utf-8")
        self.assertIn("按在节点上就抓节点", text, "demo 未包含触屏拖拽修复")
        self.assertIn("const tapSlop = e.pointerType === 'mouse' ? 6 : 12", text,
                      "demo 未包含触屏轻点阈值")


if __name__ == "__main__":
    unittest.main()
