"""可读性与设计一致性回归（2026-12-16 第二轮）。

覆盖：文字色令牌达到 WCAG AA、旧版浅色内联样式清理、各卷题名改为真实 h2、
图例在真实书分组过多时可滚动、疑点/版图/地点志卡片压平、节奏排序下拉与分页
下拉同款、地点志证据章号不折行、世界入口数量由数据决定。

结构断言同时检查仓库源（template/）与 vendored 副本（skills/novel-atlas/template/）；
对比度直接对令牌色值做 WCAG 计算。
"""

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
import sys as _sys
_sys.path.insert(0, str(ROOT / "scripts"))
from novel_atlas.export.assets import load_css_source as _load_css

def read_css(base):
    return _load_css(Path(base) / "viewer.html")
TEMPLATE_BASES = ("template", "skills/novel-atlas/template")


def module_js(base: Path, name: str) -> str:
    """仓库源按模块拆分；skill 副本只有合并后的 viewer.js。"""
    path = base / name
    if path.exists():
        return path.read_text(encoding="utf-8")
    return (base / "viewer.js").read_text(encoding="utf-8")


def rule_bodies(css: str, selector_pattern: str) -> list:
    """取出某选择器所有规则的花括号内容（后出现的层会覆盖前者）。"""
    return re.findall(selector_pattern + r"\s*\{([^}]*)\}", css)


def any_rule(css: str, selector_pattern: str, *needles: str) -> bool:
    return any(all(n in body for n in needles) for body in rule_bodies(css, selector_pattern))


def _lum(hex_color: str) -> float:
    h = hex_color.lstrip("#")
    channels = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]

    def linear(v: float) -> float:
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4

    r, g, b = (linear(v) for v in channels)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(fg: str, bg: str) -> float:
    a, b = _lum(fg), _lum(bg)
    hi, lo = max(a, b), min(a, b)
    return (hi + 0.05) / (lo + 0.05)


def last_token(css: str, name: str) -> str:
    """同名变量在基础层与主题层各定义一次，取最后一次（主题层生效值）。"""
    hits = re.findall(re.escape(name) + r":\s*(#[0-9A-Fa-f]{6})", css)
    return hits[-1].upper() if hits else ""


class TokenContrastTest(unittest.TestCase):
    """色值令牌：正文小字在纸色底上不低于 4.5:1。"""

    def test_theme_tokens_meet_wcag_aa(self):
        css = read_css(ROOT / "template")
        paper, paper2, paper3 = (last_token(css, n) for n in ("--paper", "--paper-2", "--paper-3"))
        self.assertEqual((paper, paper2, paper3), ("#F3EEE2", "#FAF6EC", "#E9E1D0"),
                         "纸色令牌与预期不一致")
        ink3 = last_token(css, "--ink-3")
        self.assertEqual(ink3, "#6C6351", f"--ink-3 应为 #6C6351，实际 {ink3}")
        # 基础层也定义 --gold-ink：基础层规则会引用它
        self.assertIn("--gold-ink: #7A5A2E", css, "缺少 --gold-ink 令牌")
        self.assertEqual(last_token(css, "--gold-ink"), "#7A5A2E", "--gold-ink 生效值不是 #7A5A2E")
        for bg in (paper, paper2, paper3):
            self.assertGreaterEqual(contrast(ink3, bg), 4.5, f"--ink-3 在 {bg} 上对比度不足")
            self.assertGreaterEqual(contrast("#7A5A2E", bg), 4.5, f"--gold-ink 在 {bg} 上对比度不足")
        for bg in ("#FBF2E2", "#FDF8EC"):
            self.assertGreaterEqual(contrast("#7A5A2E", bg), 4.5, f"--gold-ink 在提示底色 {bg} 上对比度不足")

    def test_status_and_emotion_text_tokens(self):
        foundation = (ROOT / "template" / "00-foundation.js").read_text(encoding="utf-8")
        status_block = re.search(r"const STATUS_META = \{([\s\S]*?)\};", foundation)
        self.assertIsNotNone(status_block, "缺少 STATUS_META")
        statuses = re.findall(r"(\w+):\s*\{[^}]*color:\s*'(#[0-9A-Fa-f]{6})',\s*bg:\s*'(#[0-9A-Fa-f]{6})'",
                              status_block.group(1))
        self.assertEqual({s[0] for s in statuses},
                         {"overdue", "planted", "evergreen", "paid", "dropped"},
                         "STATUS_META 状态不全")
        for name, color, bg in statuses:
            self.assertGreaterEqual(contrast(color, bg), 4.5, f"STATUS_META.{name} 在自身底色上对比度不足")
            self.assertGreaterEqual(contrast(color, "#F3EEE2"), 4.5, f"STATUS_META.{name} 在纸色上对比度不足")

        ink_block = re.search(r"const EMOTION_INK = \{([\s\S]*?)\};", foundation)
        self.assertIsNotNone(ink_block, "缺少 EMOTION_INK")
        inks = re.findall(r"'([^']+)':\s*'(#[0-9A-Fa-f]{6})'", ink_block.group(1))
        self.assertEqual({k for k, _ in inks}, {"爽", "压抑", "紧张", "温情", "悲", "平"},
                         "EMOTION_INK 情绪不全")
        for emo, ink in inks:
            for bg in ("#EDE6D7", "#F3EEE2", "#FAF6EC"):
                self.assertGreaterEqual(contrast(ink, bg), 4.5,
                                        f"EMOTION_INK['{emo}'] 在 {bg} 上对比度不足")

        analysis = (ROOT / "template" / "80-analysis.js").read_text(encoding="utf-8")
        self.assertGreaterEqual(analysis.count("EMOTION_INK[c.emotion]"), 2,
                                "节奏徽标与章节情绪徽标应使用 EMOTION_INK")


class ReadabilityConsistencyStructureTest(unittest.TestCase):
    def _assert_base(self, base: Path, label: str) -> None:
        html = (base / "viewer.html").read_text(encoding="utf-8")
        css = read_css(base)
        foundation = module_js(base, "00-foundation.js")
        graph = module_js(base, "10-graph.js")
        interaction = module_js(base, "20-graph-interaction.js")
        views = module_js(base, "30-views.js")
        wiki_geo = module_js(base, "40-wiki-geo.js")
        map_ui = module_js(base, "70-map-ui.js")
        analysis = module_js(base, "80-analysis.js")

        # ---------- 各卷题名：真实 h2，不再用 ::before 画字 ----------
        for title in ("地点志", "版图", "节奏", "境界", "伏笔"):
            self.assertIn(f'<h2 class="view-title">{title}</h2>', html,
                          f"{label} 缺少真实题名 h2：{title}")
        self.assertIn('<h2 class="view-title">疑点<span class="n"></span></h2>', html,
                      f"{label} 疑点题名不是真实 h2")
        self.assertIn("pageTitle.className = 'view-title'", wiki_geo,
                      f"{label} 百科题名不是真实 h2")
        self.assertIn("pageTitle.textContent = '百科'", wiki_geo, f"{label} 百科题名文案缺失")
        self.assertTrue(any_rule(css, r"\.view h2\.view-title", "font-family: var(--serif)",
                                 "padding: 0 0 13px 16px"), f"{label} 缺少 .view h2.view-title 样式")
        self.assertTrue(any_rule(css, r"\.view h2\.view-title:before", "content: none"),
                        f"{label} .view h2.view-title 未取消伪元素圆点")
        for fake in ("#wiki::before", "#foreshadow::before", "#geo::before"):
            self.assertNotIn(fake, css, f"{label} 仍残留伪元素题名 {fake}")

        # ---------- 图例：分组多时整块可滚动 ----------
        self.assertTrue(any_rule(css, r"#legend", "overflow-y: auto", "pointer-events: auto",
                                 "max-height: 44vh", "overscroll-behavior: contain"),
                        f"{label} #legend 未设置可滚动")
        self.assertTrue(any_rule(css, r"#legend \.legend-isolated", "color: var(--ink-3)"),
                        f"{label} #legend .legend-isolated 未使用令牌色")
        self.assertIn('<span class="legend-isolated"></span>', html,
                      f"{label} 图例「无连线角色」仍带内联颜色")
        mobile_legend = rule_bodies(css, r"#legend\.mobile-open")
        self.assertTrue(any("max-height: 42vh" in b for b in mobile_legend),
                        f"{label} 手机图例最大高度未统一为 42vh")
        self.assertFalse(any("46vh" in b for b in mobile_legend),
                         f"{label} 手机图例仍残留 46vh")

        # ---------- 旧版浅色内联样式清理 ----------
        for legacy in ('style="background:#9A9488"', "#9A9488", "#B4B2A9", "#A9A397"):
            self.assertNotIn(legacy, html, f"{label} viewer.html 仍残留旧色 {legacy}")
        # skill 副本是合并后的 viewer.js，调色板常量仍保留旧色值，只查内联赋值
        for legacy in ("style.color = '#9A9488'", "style.color = '#B4B2A9'",
                       "style.color = '#A9A397'", "style.color = '#A6314A'"):
            for name, js in (("40-wiki-geo.js", wiki_geo), ("80-analysis.js", analysis),
                             ("20-graph-interaction.js", interaction)):
                self.assertNotIn(legacy, js, f"{label} {name} 仍残留旧色内联赋值 {legacy}")
        self.assertIn("var(--crimson)", interaction, f"{label} 图谱上限提示未使用主题令牌")
        self.assertIn('class="dot out"', html, f"{label} 地图图例层外地点圆点未改类名")
        self.assertTrue(any_rule(css, r"\.map-legend i\.dot\.out", "background: var(--ink-3)"),
                        f"{label} 缺少 .map-legend i.dot.out 样式")

        # ---------- 画布与 SVG 从 CSS 变量取色 ----------
        self.assertIn("const CSS_VARS", foundation, f"{label} 缺少 CSS_VARS")
        self.assertIn("function withAlpha", foundation, f"{label} 缺少 withAlpha")
        self.assertIn("CSS_VARS", graph, f"{label} 图谱画布未使用 CSS_VARS")
        self.assertIn("withAlpha(", graph, f"{label} 图谱画布未使用 withAlpha")
        self.assertIn('fill="var(--ink-3)"', analysis, f"{label} 张力曲线坐标标签未使用令牌")
        self.assertIn('stop-color="var(--crimson)"', analysis, f"{label} 张力曲线渐变未使用令牌")
        self.assertIn("withAlpha(CSS_VARS.paper2", map_ui, f"{label} 地图提示未使用纸色令牌")

        # ---------- 提示类文字改用 --gold-ink ----------
        self.assertTrue(any_rule(css, r"\.evidence-card\.warn \.evidence-pct", "color: var(--gold-ink)"),
                        f"{label} 证据警示百分比未使用 --gold-ink")
        self.assertTrue(any_rule(css, r"\.anomaly-sev\.warning", "color: var(--gold-ink)"),
                        f"{label} 疑点待复核徽标未使用 --gold-ink")
        self.assertTrue(any_rule(css, r"\.geo-badge\.warn", "color: var(--gold-ink)"),
                        f"{label} 地点志警示徽标未使用 --gold-ink")
        self.assertTrue(any_rule(css, r"\.sample-note", "color: var(--gold-ink)"),
                        f"{label} 抽样提示条未使用 --gold-ink")
        self.assertTrue(any_rule(css, r"\.geo-lv\.l4", "color: #6C6351"),
                        f"{label} L4 等级徽标未使用达标灰色")

        # ---------- 卡片压平 ----------
        self.assertTrue(any_rule(css, r"\.anomaly-card", "border: 0",
                                 "border-bottom: 1px solid var(--line-2)", "background: transparent"),
                        f"{label} 疑点卡片未压平为发丝线行")
        self.assertTrue(any_rule(css, r"\.anomaly-card \.ac-ev", "background: none", "border-left: 1px solid var(--line)"),
                        f"{label} 疑点证据块未压平")
        self.assertTrue(any_rule(css, r"\.anomaly-card \.ac-actions button", "background: none", "border: 0"),
                        f"{label} 疑点操作按钮未压平")
        self.assertTrue(any_rule(css, r"#power \.power-extra-card", "border: 0", "background: none",
                                 "border-top: 1px solid var(--line)"),
                        f"{label} 版图附加卡未压平")
        self.assertTrue(any_rule(css, r"#geo \.geo-org-card", "border: 0", "background: none",
                                 "border-bottom: 1px solid var(--line-2)"),
                        f"{label} 地点志组织卡未压平")
        self.assertTrue(any_rule(css, r"#rhythm \.ch-badge, #foreshadow \.fs-badge, \.anomaly-sev",
                                 "border: 1px solid currentColor"),
                        f"{label} 情绪/状态徽标未改为描边样式")

        # ---------- 地点志证据行：章号不折行 ----------
        self.assertTrue(any_rule(css, r"#geo \.geo-ev-row", "max-content minmax(0, 1fr)"),
                        f"{label} 地点志证据行首列未按内容定宽")
        self.assertTrue(any_rule(css, r"#geo \.geo-ev-ch", "white-space: nowrap"),
                        f"{label} 地点志证据章号未禁止折行")
        self.assertTrue(any_rule(css, r"#geo \.geo-chip-ch", "color: var(--ink-3)"),
                        f"{label} 地点志地点树章号未使用令牌色")
        self.assertTrue(any_rule(css, r"#geo \.geo-ev-tag", "color: var(--ink-3)"),
                        f"{label} 地点志证据标签未使用令牌色")

        # ---------- 节奏排序下拉与分页下拉同款 ----------
        self.assertTrue(any_rule(css, r"#rhythm \.ch-sort", "border-bottom: 1px solid var(--line-2)",
                                 "border-radius: 0", "background: none", "font-size: 14px"),
                        f"{label} 节奏排序下拉未改为下划线样式")
        self.assertTrue(any_rule(css, r"select\.pager-size", "color: var(--ink-3)"),
                        f"{label} 分页下拉令牌色被改动")

        # ---------- 世界入口数量由数据决定 ----------
        self.assertIn("home-entries-note", html, f"{label} 缺少世界入口副标题标记")
        self.assertNotIn("八个视图", html, f"{label} 世界入口副标题仍写死数量")
        self.assertIn("entries.length", views, f"{label} 世界入口数量未由数据决定")

    def test_shared_template_and_vendored_skill(self):
        for rel in TEMPLATE_BASES:
            with self.subTest(path=rel):
                self._assert_base(ROOT / rel, rel)

    def test_built_demo_page(self):
        path = ROOT / "demo" / "index.html"
        if not path.exists():
            self.skipTest("demo/index.html 尚未构建")
        text = path.read_text(encoding="utf-8")
        self.assertIn("view-title", text, "demo 未包含真实题名 h2")
        self.assertIn("--gold-ink", text, "demo 未包含 --gold-ink 令牌")
        self.assertIn("EMOTION_INK", text, "demo 未包含 EMOTION_INK")
        self.assertIn("home-entries-note", text, "demo 未包含世界入口副标题")
        self.assertIn('class="dot out"', text, "demo 未包含地图图例层外圆点样式")
        self.assertNotIn('style="background:#9A9488"', text, "demo 仍残留旧版浅灰内联色")


if __name__ == "__main__":
    unittest.main()
