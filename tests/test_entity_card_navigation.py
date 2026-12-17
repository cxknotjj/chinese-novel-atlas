"""百科 / 图鉴点实体卡片：留在当前视图打开详情抽屉，不跳图谱（bug #82）。

三处契约：
1. 百科卡片点击实体只 select(id)，不再 setView('graph')；
2. 图鉴卡片点击实体同样只 select(row.item.id)；
3. select() 里图谱专属的副作用（筛选调整 / 节点脉冲 / 镜头居中）只在 curView === 'graph' 时执行。

仓库源按模块平铺在 template/；skill 副本只有合并后的 viewer.js（功能脚本单独存放）。
"""

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

MERGED_MARKS = {
    "graph": ("/* Novel Atlas viewer · 图谱交互与详情面板",
              "/* Novel Atlas viewer · 视图切换"),
    "wiki": ("/* Novel Atlas viewer · 百科与地点志",
             "/* Novel Atlas viewer · 地图数据模型"),
}


def _slice_merged(text, key):
    start_mark, end_mark = MERGED_MARKS[key]
    start = text.index(start_mark)
    end = text.index(end_mark, start)
    return text[start:end]


def module_source(base: Path, key: str) -> str:
    """取某个模块的源码；仓库源是独立文件，skill 副本从合并后的 viewer.js 里截。"""
    files = {
        "graph": "20-graph-interaction.js",
        "wiki": "40-wiki-geo.js",
        "collections": "85-collections.feature.js",
    }
    direct = base / files[key]
    if direct.exists():
        return direct.read_text(encoding="utf-8")
    return _slice_merged((base / "viewer.js").read_text(encoding="utf-8"), key)


class EntityCardNavigationTest(unittest.TestCase):
    def _assert_wiki_click(self, base: Path, label: str):
        js = module_source(base, "wiki")
        start = js.index("views.wiki.querySelectorAll('[data-id]')")
        end = js.index("views.wiki.scrollTop", start)
        block = js[start:end]
        self.assertIn("select(id)", block, f"{label}：百科实体卡片应调用 select(id)")
        self.assertNotIn("setView('graph')", block,
                         f"{label}：百科实体卡片不应再切到图谱")

    def _assert_collections_click(self, base: Path, label: str):
        js = module_source(base, "collections")
        start = js.index("card.addEventListener('click'")
        block = js[start:start + 200]
        self.assertIn("select(row.item.id)", block,
                      f"{label}：图鉴卡片应调用 select(row.item.id)")
        self.assertNotIn("setView('graph')", block,
                         f"{label}：图鉴实体卡片不应再切到图谱")

    def _assert_graph_only_side_effects(self, base: Path, label: str):
        js = module_source(base, "graph")
        start = js.index("function select(id, opts = {})")
        end = js.index("function renderLite(r)", start)
        block = js[start:end]
        self.assertIn("const inGraph = curView === 'graph'", block,
                      f"{label}：select 应判断当前是否在图谱视图")
        self.assertIn("if (inGraph) ensureNodeVisible(id);", block,
                      f"{label}：ensureNodeVisible 只在图谱视图内执行")
        compact = " ".join(block.split())
        self.assertIn("if (inGraph) { pulseNode(picked); "
                      "if (opts.center && picked) centerOn(picked, true); }",
                      compact,
                      f"{label}：脉冲与居中只在图谱视图内执行")
        self.assertNotIn("\n    pulseNode(picked);", block,
                         f"{label}：pulseNode 不应无条件执行")

    def test_template_and_vendored_skill(self):
        for rel in ("template", "skills/novel-atlas/template"):
            base = ROOT / rel
            with self.subTest(path=rel):
                self._assert_wiki_click(base, rel)
                self._assert_collections_click(base, rel)
                self._assert_graph_only_side_effects(base, rel)


if __name__ == "__main__":
    unittest.main()
