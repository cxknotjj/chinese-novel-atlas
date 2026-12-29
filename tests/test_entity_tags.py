"""系统派生标签机制（ENTITY_TAG_RULES + buildEntityTagNodes）契约测试。

用 node 直接执行 template/05-entity-tags.js 的真实源码（不碰真实 DOM：
只提供 createElement 的极简替身），锁住：
- 现有两项派生徽标（text_safety / geo_status）的标签名、class、文本、title
  与收编前 textSafetyBadge / ownerBadgeNodes 的散点实现等价；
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
  const FULL_D = { entity_briefs: null };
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
  if (c.bio) ctx.bioLastCh = new Set(c.bio);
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

_BIO_RUNNER = r"""
const BRIEFS = __BRIEFS__;
process.stdout.write(JSON.stringify(BRIEFS.map(b => [...bioLastChSet(b)])));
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


def run_bio_sets(lists):
    src = MODULE.read_text(encoding="utf-8")
    script = (_PRELUDE + src + "\n" + _BIO_RUNNER.replace(
        "__BRIEFS__", json.dumps(lists, ensure_ascii=False)))
    proc = subprocess.run([NODE, "-"], input=script, text=True,
                          capture_output=True, encoding="utf-8")
    if proc.returncode != 0:
        raise AssertionError(f"bioLastChSet 执行失败：\n{proc.stderr}")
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

    def test_has_bio_renders_plaque_with_html_text_node(self):
        cases = [
            {"item": {"id": "e1"}, "bio": ["e1"], "slot": "name"},
            {"item": {"id": "e2"}, "bio": ["e1"], "slot": "name"},
            {"item": {"id": "e1"}, "ctx": {"cutoff": 10}, "slot": "name"},
            {"item": {"id": "e1"}, "bio": ["e1"], "slot": "desc"},
            {"item": None, "bio": ["e1"], "slot": "name"},
        ]
        got = run_tags(cases)
        self.assertEqual(got[0]["nodes"], [{
            "tag": "SPAN", "cls": "ent-tag-bio", "text": "", "title": "有生平时间轴与完整介绍",
            "inner": [{"tag": "SPAN", "cls": "ent-tag-bio-text", "text": "重要人物"}],
        }])
        self.assertEqual(got[1]["nodes"], [])
        self.assertEqual(got[2]["nodes"], [])
        self.assertEqual(got[3]["nodes"], [])
        self.assertEqual(got[4]["nodes"], [])

    def test_bio_last_ch_set_matches_brief_projection_rule(self):
        sets = run_bio_sets([
            [],
            [{"entity": "e1", "ch": 50, "window": [11, 50], "summary": "x"}],
            [{"entity": "e2", "ch": 5, "window": [5, 5], "summary": "首现"}],
            [{"entity": "e3", "desc": "完整版 profile 记录"}],
            [None, {"entity": "e4"}, {"entity": "e5", "ch": 20, "window": [1, 20]},
             {"entity": "e5", "ch": 70, "window": [21, 70]},
             {"entity": "e6", "ch": 30, "window": [30, 30]},
             {"entity": "e7", "ch": 80, "window": [31, 80]},
             {"entity": "e8", "ch": 10}],
        ])
        self.assertEqual(sets, [[], ["e1"], [], [], ["e5", "e7", "e8"]])

    def test_rules_do_not_mutate_input(self):
        cases = [
            {"item": {"id": "e1", "_text_safety": {"desc": "hidden"}}, "slot": "desc"},
            {"item": {"roots": [{"id": "o1"}], "disputed": True}, "slot": "geo-badges"},
            {"item": {"id": "e9"}, "bio": ["e9"], "slot": "name"},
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

    def test_bio_plaque_asset_and_feature_css_wired(self):
        svg = TEMPLATE / "entity-tag-bio.svg"
        self.assertTrue(svg.is_file(), "缺少生平牌匾独立资产 template/entity-tag-bio.svg")
        text = svg.read_text(encoding="utf-8")
        self.assertIn('viewBox="0 0 134 46"', text)
        self.assertFalse("<text" in text, "牌匾资产不应含 <text>，印文走 HTML 文本节点")
        self.assertFalse("ir-emboss" in text, "牌匾资产不应保留 ir-emboss 文字滤镜")
        css = (TEMPLATE / "entitybriefs.feature.css").read_text(encoding="utf-8")
        self.assertIn('__ASSET__:template/entity-tag-bio.svg', css)
        self.assertIn(".ent-tag-bio-text", css)


if __name__ == "__main__":
    unittest.main()
