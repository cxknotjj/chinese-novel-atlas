"""模板界面缺陷修复回归（2026-12-16 的 P0 清单）。

覆盖：疑点视图压平（统计卡 + 筛选按钮）、境界轨迹三列、战斗章号不折行、
证据覆盖率向下取整、未定义变量 --ink-4、手机搜索占位、张力曲线情绪色例与
手机端点、手机百科分类条右缘淡出、死代码清理。

结构断言同时检查仓库源（template/）与 vendored 副本（skills/novel-atlas/template/）；
取整口径直接调用 link 形态的 _lazy_stats 验证。
"""

import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
import sys as _sys
_sys.path.insert(0, str(ROOT / "scripts"))
from novel_atlas.export.assets import load_css_source as _load_css

def read_css(base):
    return _load_css(Path(base) / "viewer.html")
SCRIPTS = ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))
import _bootstrap  # noqa: E402,F401

from novel_atlas.export.web import _lazy_stats  # noqa: E402

TEMPLATE_BASES = ("template", "skills/novel-atlas/template")


def module_js(base: Path, name: str) -> str:
    """仓库源按模块拆分；skill 副本只有合并后的 viewer.js。"""
    path = base / name
    if path.exists():
        return path.read_text(encoding="utf-8")
    return (base / "viewer.js").read_text(encoding="utf-8")


def rule_body(css: str, selector_pattern: str) -> str:
    """取出某条规则的花括号内容；找不到返回空串。"""
    m = re.search(selector_pattern + r"\s*\{([^}]*)\}", css)
    return m.group(1) if m else ""


class UiPolishStructureTest(unittest.TestCase):
    def _assert_base(self, base: Path, label: str) -> None:
        html = (base / "viewer.html").read_text(encoding="utf-8")
        css = read_css(base)
        foundation = module_js(base, "00-foundation.js")
        views = module_js(base, "30-views.js")
        analysis = module_js(base, "80-analysis.js")
        search = module_js(base, "90-search-boot.js")

        # 疑点统计卡：三张卡都是不可点的 static 卡，列宽交给 CSS
        m = re.search(r'<template id="tpl-anomalies">([\s\S]*?)</template>', html)
        self.assertIsNotNone(m, f"{label} 缺少 tpl-anomalies")
        block = m.group(1)
        self.assertEqual(block.count('class="home-card static"'), 3,
                         f"{label} 疑点统计卡应全部是 static 卡")
        self.assertNotIn('style="grid-template-columns', block,
                         f"{label} 疑点统计卡仍带内联 grid 样式")
        self.assertIn("#anomalies .anomaly-summary", css, f"{label} 缺少疑点指标带压平规则")
        self.assertRegex(css, r"#anomalies \.anomaly-summary \.home-card \{[^}]*border: 0",
                         f"{label} 疑点统计卡仍有边框")
        self.assertRegex(css, r"#anomalies \.anomaly-summary \.home-card \{[^}]*background: none",
                         f"{label} 疑点统计卡仍有卡片底色")
        self.assertRegex(css, r"#anomalies \.power-filter\.on \{[^}]*border-bottom: 2px solid var\(--crimson\)",
                         f"{label} 疑点筛选选中态不是朱砂下划线")
        self.assertRegex(css, r"#anomalies \.power-filter \{[^}]*background: none",
                         f"{label} 疑点筛选按钮仍有填充底色")

        # 实体面板境界轨迹：三列共用一套列宽（subgrid），章号列最少 56px 且按全列表最宽章号定宽
        # （4 位数章号不压到境界列，各行境界列仍对齐），章号不折行
        list_rule = rule_body(css, r"\.power-list")
        self.assertIn("display: grid", list_rule, f"{label} .power-list 不是列宽共享容器")
        self.assertIn("minmax(56px, max-content) auto minmax(0, 1fr)", list_rule,
                      f"{label} .power-list 章号列未按内容定宽，长章号会与境界列重叠")
        row = rule_body(css, r"\.power-row")
        self.assertIn("grid-template-columns: subgrid", row,
                      f"{label} .power-row 未继承共享列宽，各行境界列会错位")
        self.assertIn("grid-column: 1 / -1", row,
                      f"{label} .power-row 未横跨全部列，无法参与共享列宽")
        self.assertIn("white-space: nowrap", rule_body(css, r"\.power-ch"),
                      f"{label} .power-ch 未禁止折行")

        # 战斗记录章节号不折行
        self.assertIn("white-space: nowrap", rule_body(css, r"\.ch-no"),
                      f"{label} .ch-no 未禁止折行")
        self.assertIn("max-content minmax(0, 1fr) auto", rule_body(css, r"\.battle-row"),
                      f"{label} .battle-row 首列未按内容定宽")
        self.assertRegex(css, r"#realms \.battle-row \{[^}]*max-content minmax\(0,1fr\) auto",
                         f"{label} 手机端 .battle-row 首列仍写死宽度")

        # 证据覆盖率向下取整：有缺口时不显示 100%
        self.assertIn("Math.floor(coord * 100 / total)", views,
                      f"{label} 前端证据覆盖率不是向下取整")

        # 未定义变量
        self.assertNotIn("--ink-4", css, f"{label} 仍引用未定义变量 --ink-4")

        # 手机搜索占位
        self.assertIn("const shortPlaceholder = '人物 / 地点';", search,
                      f"{label} 手机搜索占位不是「人物 / 地点」")
        self.assertNotIn("搜索人物 / 地点 / 伏笔", search,
                         f"{label} 手机搜索仍使用过长的占位文案")

        # 张力曲线：手机端也画情绪点，并追加由 EMOTION_COLOR 生成的色例
        self.assertNotIn("compact ? '' : CHAPTERS.map", analysis,
                         f"{label} 手机端仍跳过情绪散点")
        self.assertIn("Object.keys(EMOTION_COLOR)", analysis,
                      f"{label} 缺少情绪色例生成")
        self.assertIn("rhythm-legend", analysis, f"{label} 未追加情绪色例")
        self.assertIn("#rhythm .rhythm-legend", css, f"{label} 缺少情绪色例样式")

        # 手机百科分类条右缘淡出
        self.assertRegex(css, r"#wiki \.wiki-tabs[^{]*\{[^}]*mask-image: linear-gradient",
                         f"{label} 手机百科分类条缺少右缘淡出")

        # 死代码清理
        for dead_css in (".gh-star-strip", ".ac-detail", ".anomaly-title", ".map-tools"):
            self.assertNotIn(dead_css, css, f"{label} 仍残留死样式 {dead_css}")
        for dead_js in ("function prependText", "const escHtml"):
            self.assertNotIn(dead_js, foundation, f"{label} 仍残留死函数 {dead_js}")

    def test_shared_template_and_vendored_skill(self):
        for rel in TEMPLATE_BASES:
            with self.subTest(path=rel):
                self._assert_base(ROOT / rel, rel)

    def test_built_demo_page(self):
        path = ROOT / "demo" / "index.html"
        if not path.exists():
            self.skipTest("demo/index.html 尚未构建")
        text = path.read_text(encoding="utf-8")
        self.assertIn("rhythm-legend", text, "demo 未包含节奏情绪色例")
        self.assertNotIn("--ink-4", text, "demo 仍引用未定义变量 --ink-4")
        self.assertNotIn("gh-star-strip", text, "demo 仍残留死样式 .gh-star-strip")


class EvidencePctTest(unittest.TestCase):
    """link 形态首屏统计与前端 evidenceCoverage 同一口径：向下取整。"""

    def _stats(self, coord: int, total: int) -> dict:
        entities = [{"first_ch": 1} for _ in range(coord)] + [{} for _ in range(total - coord)]
        data = {"entities": entities, "relations": [], "places": [], "foreshadows": []}
        return _lazy_stats(data)["evidence"]

    def test_gap_never_rounds_up_to_100(self):
        ev = self._stats(199, 200)
        self.assertEqual((ev["coord"], ev["total"], ev["pct"]), (199, 200, 99))

    def test_full_coverage_is_100(self):
        ev = self._stats(200, 200)
        self.assertEqual(ev["pct"], 100)

    def test_empty_is_zero(self):
        self.assertEqual(self._stats(0, 0)["pct"], 0)


if __name__ == "__main__":
    unittest.main()
