"""系统派生标签机制（ENTITY_TAG_RULES + buildEntityTagNodes）契约测试。

用 node 直接执行 template/05-entity-tags.js 的真实源码（不碰真实 DOM：
只提供 createElement 的极简替身），锁住：
- 现有两项派生徽标（text_safety / geo_status）的标签名、class、文本、title
  与收编前 textSafetyBadge / ownerBadgeNodes 的散点实现等价；
- 重要牌匾（id: has_bio）由实体 important === true 驱动，文字按 TYPE_NAME 分型；
- 按槽位取标签、未命中返回空数组、规则为纯函数不改输入。
"""

import json
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NODE = shutil.which("node")
MODULE = ROOT / "template" / "05-entity-tags.js"
TEMPLATE = ROOT / "template"

_PRELUDE = r"""
  let CURRENT_CH = 50;
  const TYPE_NAME = { character: '人物', org: '势力', item: '器物', creature: '妖兽' };
  const document = {
    createElement(tag) {
      return {
        tagName: String(tag).toUpperCase(), className: '', textContent: '', title: '',
        children: [],
        append(...nodes) { this.children.push(...nodes); },
      };
    },
  };
"""

_RUNNER = r"""
const CASES = __CASES__;
const out = CASES.map(c => {
  const ctx = c.ctx ? Object.assign({}, c.ctx) : entityTagCtx();
  const nodes = buildEntityTagNodes(c.item, ctx, c.slot);
  return {
    itemAfter: c.item,
    nodes: nodes.map(n => {
      const row = { tag: n.tagName, cls: n.className, text: n.textContent, title: n.title || '' };
      if (n.children.length) {
        row.inner = n.children.map(k => ({ tag: k.tagName, cls: k.className, text: k.textContent }));
      }
      return row;
    }),
  };
});
process.stdout.write(JSON.stringify(out));
"""



def run_tags(cases):
    src = MODULE.read_text(encoding="utf-8")
    script = (_PRELUDE + src + "\n" + _RUNNER.replace(
        "__CASES__", json.dumps(cases, ensure_ascii=False)))
    proc = subprocess.run([NODE, "-"], input=script, text=True,
                          capture_output=True, encoding="utf-8")
    if proc.returncode != 0:
        raise AssertionError(f"05-entity-tags.js 执行失败：\n{proc.stderr}")
    return json.loads(proc.stdout)



@unittest.skipIf(NODE is None, "没有 node：无法执行标签规则纯函数")
class EntityTagRulesTest(unittest.TestCase):
    def test_text_safety_matches_old_badge_dom_and_text(self):
        cases = [
            {"item": {"id": "e1", "_text_safety": {"desc": "hidden"}}, "slot": "desc"},
            {"item": {"id": "e2", "_text_safety": {"desc": "unbounded"}}, "slot": "desc"},
            {"item": {"id": "e3", "_text_safety": {"desc": "safe"}}, "slot": "desc"},
            {"item": {"id": "e4"}, "slot": "desc"},
            {"item": None, "slot": "desc"},
        ]
        got = run_tags(cases)
        self.assertEqual(got[0]["nodes"], [
            {"tag": "SPAN", "cls": "spoiler-badge", "text": "简介按进度隐藏", "title": ""}])
        self.assertEqual(got[1]["nodes"], [
            {"tag": "SPAN", "cls": "spoiler-badge", "text": "简介含全书信息",
             "title": "该条目来自全书视角抽取，无法可靠按章裁剪"}])
        self.assertEqual(got[2]["nodes"], [])
        self.assertEqual(got[3]["nodes"], [])
        self.assertEqual(got[4]["nodes"], [])

    def test_geo_status_matches_old_warn_badge_dom_and_text(self):
        cases = [
            {"item": {"roots": [{"id": "o1"}], "disputed": True, "special": None},
             "slot": "geo-badges"},
            {"item": {"roots": [], "disputed": False, "special": "多方共管"},
             "slot": "geo-badges"},
            {"item": {"roots": [{"id": "o1"}], "disputed": False, "special": None},
             "slot": "geo-badges"},
            {"item": None, "slot": "geo-badges"},
        ]
        got = run_tags(cases)
        self.assertEqual(got[0]["nodes"], [
            {"tag": "SPAN", "cls": "geo-badge warn", "text": "交界 · 双方主张", "title": ""}])
        self.assertEqual(got[1]["nodes"], [
            {"tag": "SPAN", "cls": "geo-badge warn", "text": "多方共管", "title": ""}])
        self.assertEqual(got[2]["nodes"], [])
        self.assertEqual(got[3]["nodes"], [])

    def test_slots_are_isolated(self):
        cases = [
            {"item": {"_text_safety": {"desc": "unbounded"}}, "slot": "geo-badges"},
            {"item": {"disputed": True, "roots": []}, "slot": "desc"},
            {"item": {"_text_safety": {"desc": "unbounded"}}, "slot": "unknown"},
        ]
        for row in run_tags(cases):
            self.assertEqual(row["nodes"], [])

    def test_important_renders_typed_plaque_with_html_text_node(self):
        cases = [
            {"item": {"id": "e1", "type": "character", "important": True}, "slot": "name"},
            {"item": {"id": "e2", "type": "org", "important": True}, "slot": "name"},
            {"item": {"id": "e3", "type": "item", "important": True}, "slot": "name"},
            {"item": {"id": "e4", "type": "creature", "important": True}, "slot": "name"},
            {"item": {"id": "e5", "type": "character", "important": False}, "slot": "name"},
            {"item": {"id": "e6", "type": "character"}, "slot": "name"},
            {"item": {"id": "e7", "type": "character", "important": "true"}, "slot": "name"},
            {"item": {"id": "e8", "type": "character", "important": True}, "slot": "desc"},
            {"item": None, "slot": "name"},
            {"item": {"id": "e9", "type": "unknown", "important": True}, "slot": "name"},
        ]
        got = run_tags(cases)
        for i, text in enumerate(("重要人物", "重要势力", "重要器物", "重要妖兽")):
            self.assertEqual(got[i]["nodes"], [{
                "tag": "SPAN", "cls": "ent-tag-bio", "text": "", "title": "重要角色（important 标记）",
                "inner": [{"tag": "SPAN", "cls": "ent-tag-bio-text", "text": text}],
            }], text)
        for i in range(4, 9):
            self.assertEqual(got[i]["nodes"], [], f"case {i} 不应出牌匾")
        self.assertEqual(got[9]["nodes"][0]["inner"][0]["text"], "重要人物", "未知类型回退重要人物")

    def test_rules_do_not_mutate_input(self):
        cases = [
            {"item": {"id": "e1", "_text_safety": {"desc": "hidden"}}, "slot": "desc"},
            {"item": {"roots": [{"id": "o1"}], "disputed": True}, "slot": "geo-badges"},
            {"item": {"id": "e9", "type": "character", "important": True}, "slot": "name"},
        ]
        for case, row in zip(cases, run_tags(cases)):
            self.assertEqual(row["itemAfter"], case["item"])


class EntityTagMechanismSourceTest(unittest.TestCase):
    """收编后旧散点实现必须删干净，基础层模块拼装顺序正确。"""

    def test_module_sits_between_foundation_and_graph(self):
        names = sorted(p.name for p in TEMPLATE.glob("*.js")
                       if not p.name.endswith(".feature.js") and p.name != "viewer.js")
        self.assertIn("05-entity-tags.js", names)
        self.assertLess(names.index("00-foundation.js"), names.index("05-entity-tags.js"))
        self.assertLess(names.index("05-entity-tags.js"), names.index("10-graph.js"))

    def test_old_scattered_badge_code_removed(self):
        js = "\n".join(p.read_text(encoding="utf-8")
                       for p in sorted(TEMPLATE.glob("*.js")))
        self.assertFalse("function textSafetyBadge" in js, "旧散点函数 textSafetyBadge 未删除")
        self.assertFalse("textSafetyBadge(" in js, "仍有 textSafetyBadge 调用")
        self.assertFalse("tpl-spoiler-badge" in js, "JS 仍引用 tpl-spoiler-badge")
        self.assertFalse("tpl-geo-warn-badge" in js, "JS 仍引用 tpl-geo-warn-badge")
        html = (TEMPLATE / "viewer.html").read_text(encoding="utf-8")
        self.assertFalse('id="tpl-spoiler-badge"' in html, "viewer.html 仍留 tpl-spoiler-badge")
        self.assertFalse('id="tpl-geo-warn-badge"' in html, "viewer.html 仍留 tpl-geo-warn-badge")

    def test_call_sites_go_through_slot_renderer(self):
        for name, slot in (("40-wiki-geo.js", "geo-badges"),):
            src = (TEMPLATE / name).read_text(encoding="utf-8")
            self.assertIn(f"buildEntityTagNodes(info, entityTagCtx(), '{slot}')", src)
        for name in ("20-graph-interaction.js", "40-wiki-geo.js", "70-map-ui.js",
                     "85-collections.feature.js", "90-search-boot.js"):
            src = (TEMPLATE / name).read_text(encoding="utf-8")
            self.assertIn("buildEntityTagNodes(", src, name)
        wiki = (TEMPLATE / "40-wiki-geo.js").read_text(encoding="utf-8")
        self.assertIn("buildEntityTagNodes(it, entityTagCtx(), 'name')", wiki)
        panel = (TEMPLATE / "20-graph-interaction.js").read_text(encoding="utf-8")
        self.assertIn("buildEntityTagNodes(e, entityTagCtx(), 'name')", panel)

    def test_plaque_asset_and_base_css_wired(self):
        svg = TEMPLATE / "entity-tag-bio.svg"
        self.assertTrue(svg.is_file(), "缺少牌匾独立资产 template/entity-tag-bio.svg")
        text = svg.read_text(encoding="utf-8")
        self.assertIn('viewBox="0 0 134 46"', text)
        self.assertFalse("<text" in text, "牌匾资产不应含 <text>，印文走 HTML 文本节点")
        self.assertFalse("ir-emboss" in text, "牌匾资产不应保留 ir-emboss 文字滤镜")
        base_css = (TEMPLATE / "83-theme-chrome.css").read_text(encoding="utf-8")
        self.assertIn('__ASSET__:template/entity-tag-bio.svg', base_css)
        self.assertIn(".ent-tag-bio-text", base_css)
        feature_css = (TEMPLATE / "entitybriefs.feature.css").read_text(encoding="utf-8")
        self.assertNotIn(".ent-tag-bio", feature_css, "牌匾样式应只在基础 CSS，不留在可选功能样式")


if __name__ == "__main__":
    unittest.main()
