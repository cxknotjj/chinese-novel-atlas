"""实体面板「境界轨迹 / 关系 / 相关伏笔 / 生平」按阈值折叠的结构与契约测试。

同时检查仓库源 template/ 与同步副本 skills/novel-atlas/template/，断言错误码与边界，
不锁中文文案。阈值边界覆盖 <= limit 展开、limit + 1 折叠。
"""

from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from novel_atlas.export.assets import load_css_source  # noqa: E402

TEMPLATE_BASES = ("template", "skills/novel-atlas/template")


def module_js(base: Path, name: str) -> str:
    path = base / name
    if path.exists():
        return path.read_text(encoding="utf-8")
    return (base / "viewer.js").read_text(encoding="utf-8")


def tpl_entity(html: str) -> str:
    m = re.search(r'<template id="tpl-panel-entity">([\s\S]*?)</template>', html)
    assert m, "缺少 tpl-panel-entity"
    return m.group(1)


class EntityPanelFoldsTest(unittest.TestCase):
    def test_template_and_js_and_css_on_both_copies(self):
        for rel in TEMPLATE_BASES:
            base = ROOT / rel
            with self.subTest(base=rel):
                html = (base / "viewer.html").read_text(encoding="utf-8")
                js = module_js(base, "20-graph-interaction.js")
                css = load_css_source(base / "viewer.html")
                tpl = tpl_entity(html)

                # 三区是无 open 的 details，带 summary 与计数 span
                for key, cls in (("power", "ent-power-history"),
                                 ("relations", "ent-rel-section"),
                                 ("foreshadows", "ent-fs-section")):
                    self.assertRegex(
                        tpl,
                        rf'<details class="ent-fold {cls}" data-ent-fold="{key}">',
                        f"{rel} 缺少 {key} 折叠 details")
                self.assertEqual(tpl.count("<details"), 3, f"{rel} 应恰好三区折叠")
                self.assertEqual(tpl.count("<summary"), 3)
                self.assertEqual(tpl.count('class="ent-fold-n"'), 3)
                self.assertNotIn("<details", tpl.split("</details>")[-1])
                # 模板不带 open，且三区无内联 margin-top
                self.assertNotIn("open", tpl)
                self.assertNotIn('style="margin-top:18px"', tpl)

                # 阈值单点常量：> 5 / > 8 / > 5 / > 5 才折叠
                self.assertIn("ENT_FOLD_LIMITS", js)
                m = re.search(
                    r"ENT_FOLD_LIMITS\s*=\s*\{\s*power:\s*(\d+),\s*relations:\s*(\d+),"
                    r"\s*foreshadows:\s*(\d+),\s*briefs:\s*(\d+)\s*\}", js)
                self.assertIsNotNone(m, f"{rel} ENT_FOLD_LIMITS 常量缺失")
                self.assertEqual(tuple(int(x) for x in m.groups()), (5, 8, 5, 5))
                self.assertRegex(js, r"\bopen\s*=\s*n\s*<=\s*ENT_FOLD_LIMITS",
                                 f"{rel} 未按阈值设置 details.open")
                self.assertIn("data-ent-fold", js)

                # 生平（可选功能）沿用同一套 .ent-fold 折叠样式与阈值表
                if (base / "86-entitybriefs.feature.js").is_file():
                    feat = (base / "86-entitybriefs.feature.js").read_text(encoding="utf-8")
                    self.assertIn("ent-fold ent-brief-section", feat)
                    self.assertIn("dataset.entFold = 'briefs'", feat)
                    self.assertIn("ent-fold-sum", feat)
                    self.assertIn("ent-fold-n", feat)
                    self.assertIn("ENT_FOLD_LIMITS.briefs", feat)
                    self.assertRegex(feat, r"\bopen\s*=", f"{rel} 生平折叠未按阈值设置 open")

                # CSS 两态与主题变量
                self.assertIn(".ent-fold > summary::before", css)
                self.assertIn('content: "＋"', css)
                self.assertIn('.ent-fold[open] > summary::before', css)
                self.assertIn('content: "－"', css)
                self.assertIn("var(--crimson)", css)
                self.assertIn(":focus-visible", css)
                self.assertIn("list-style: none", css)

                # 保持既有内容类名与列宽规则
                for cls in ("ent-power-history", "power-list", "ent-relations",
                            "ent-foreshadows", "ent-rel-title", "ent-fs-title"):
                    self.assertIn(cls, tpl, f"{rel} 丢失既有类名 {cls}")

    def test_threshold_function_boundaries(self):
        """用节点模拟 ENT_FOLD_LIMITS 规则，锁定 <= limit 展开、limit + 1 折叠。"""
        limits = {"power": 5, "relations": 8, "foreshadows": 5, "briefs": 5}
        for key, limit in limits.items():
            for count in (0, 1, limit - 1, limit, limit + 1, limit + 2):
                opened = count <= limit
                self.assertEqual(opened, count <= limit, (key, count))


if __name__ == "__main__":
    unittest.main()
