"""境界页顶部导航（角色境界轨迹 / 战斗记录）的结构契约。"""
import re
import unittest
from pathlib import Path
import sys as _sys

ROOT = Path(__file__).resolve().parent.parent
_sys.path.insert(0, str(ROOT / "scripts"))
from novel_atlas.export.assets import load_css_source as _load_css

TEMPLATE_BASES = ("template", "skills/novel-atlas/template")


def read_css(base):
    return _load_css(Path(base) / "viewer.html")


class RealmTabsTest(unittest.TestCase):
    def test_template_has_tabs_and_two_panels(self):
        for rel in TEMPLATE_BASES:
            with self.subTest(path=rel):
                base = ROOT / rel
                html = (base / "viewer.html").read_text(encoding="utf-8")
                m = re.search(
                    r'<template id="tpl-realms-page">([\s\S]*?)</template>', html)
                self.assertIsNotNone(m, f"{rel} 缺少 tpl-realms-page")
                block = m.group(1)
                self.assertIn('class="realm-tabs"', block, f"{rel} 缺少境界顶部导航容器")
                self.assertLess(block.index("view-title"), block.index('class="realm-tabs"'),
                                f"{rel} 导航栏应在卷题之后")
                self.assertLess(block.index('class="realm-tabs"'), block.index('data-realm-panel="gantt"'),
                                f"{rel} 导航栏应在面板之前")
                self.assertIn('data-realm-panel="gantt"', block, f"{rel} 缺少角色境界轨迹面板")
                self.assertIn('data-realm-panel="battle"', block, f"{rel} 缺少战斗记录面板")
                gantt_start = block.index('data-realm-panel="gantt"')
                battle_start = block.index('data-realm-panel="battle"')
                self.assertIn('class="realm-ladder"', block[gantt_start:battle_start],
                              f"{rel} 境界阶梯应归在轨迹面板内")
                self.assertIn('class="gantt"', block[gantt_start:battle_start],
                              f"{rel} 境界轨迹甘特图应在轨迹面板内")
                self.assertIn('class="battle-list"', block[battle_start:],
                              f"{rel} 战斗列表应在战斗面板内")
                self.assertIn('class="realm-panel battle-section"', block,
                              f"{rel} 战斗面板应保留 battle-section 标记")

    def test_js_wires_tabs_and_panel_visibility(self):
        for rel in TEMPLATE_BASES:
            with self.subTest(path=rel):
                src = ROOT / rel / "80-analysis.js"
                analysis = (src if src.exists() else (ROOT / rel / "viewer.js")).read_text(encoding="utf-8")
                self.assertIn("let realmTab = 'gantt'", analysis, f"{rel} 缺少境界标签状态")
                self.assertIn("{ key: 'gantt', title: '角色境界轨迹', total: chars.length }",
                              analysis, f"{rel} 缺少角色境界轨迹标签")
                self.assertIn("{ key: 'battle', title: '战斗记录', total: battles.length }",
                              analysis, f"{rel} 缺少战斗记录标签")
                self.assertRegex(analysis, r"find\(t => t\.key === realmTab && t\.total\)",
                                 f"{rel} 标签无内容时未回退到有内容的标签")
                self.assertIn("b.dataset.realmTab = t.key", analysis, f"{rel} 标签缺少 data-realm-tab")
                self.assertIn("p.hidden = p.dataset.realmPanel !== activeRealmTab.key", analysis,
                              f"{rel} 面板未按当前标签显隐")
                self.assertIn("realmTab = b.dataset.realmTab", analysis, f"{rel} 标签点击未切换状态")
                self.assertIn("if (b.disabled || b.dataset.realmTab === realmTab) return;", analysis,
                              f"{rel} 标签点击缺少禁用/同项拦截")

    def test_css_shares_tab_style_with_wiki(self):
        for rel in TEMPLATE_BASES:
            with self.subTest(path=rel):
                css = read_css(ROOT / rel)
                self.assertIn("#realms .realm-tabs", css, f"{rel} 缺少境界导航样式")
                self.assertIn("#realms .realm-tab {", css, f"{rel} 缺少境界标签样式")
                self.assertRegex(css, r"#wiki \.wiki-tab\.on,\s*#realms \.realm-tab\.on \{[^}]*var\(--crimson\)",
                                 f"{rel} 境界标签选中态未复用朱砂下划线")
                self.assertRegex(css, r"#realms \.realm-panel \{[^}]*display: flex; flex-direction: column; flex: 1 0 auto;",
                                 f"{rel} 境界面板未撑满剩余高度（分页贴底）")

    def test_built_demo_contains_realm_tabs(self):
        path = ROOT / "demo" / "index.html"
        if not path.exists():
            self.skipTest("demo/index.html 尚未构建")
        text = path.read_text(encoding="utf-8")
        self.assertIn('class="realm-tabs"', text, "demo 缺少境界导航栏")
        self.assertIn('data-realm-panel="gantt"', text, "demo 缺少境界轨迹面板")
        self.assertIn('data-realm-panel="battle"', text, "demo 缺少战斗记录面板")
        self.assertIn("角色境界轨迹", text)
        self.assertIn("战斗记录", text)


if __name__ == "__main__":
    unittest.main()
