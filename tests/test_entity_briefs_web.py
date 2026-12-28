"""entity_briefs 页面注入契约与 Python / 浏览器截断一致性测试。"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))
sys.path.insert(0, str(ROOT / "tests"))
import _bootstrap  # noqa: E402,F401

from novel_atlas.cutoff import filter_data  # noqa: E402
from novel_atlas.store import ALL_DOMAINS, load_atlas, write_atlas  # noqa: E402
from test_reader_cut_js import NODE, cut_fn_source  # noqa: E402

SAMPLE = ROOT / "output" / "fictional"
FEATURE_JS = ROOT / "template" / "86-entitybriefs.feature.js"


def run_build(build_script, book: Path, out: Path, delivery: str):
    return subprocess.run(
        [sys.executable, str(build_script), "--book", str(book),
         "--delivery", delivery, "--out", str(out), "--skip-validate"],
        capture_output=True, text=True, encoding="utf-8")


def copy_plain_book(tmp: Path) -> Path:
    book = tmp / "book"
    book.mkdir(parents=True)
    shutil.copytree(SAMPLE / "atlas", book / "atlas")
    for extra in ("anomalies.json", "meta.json"):
        if (SAMPLE / extra).is_file():
            shutil.copy2(SAMPLE / extra, book / extra)
    return book


def sample_briefs(entity_id: str):
    return [
        {"entity": entity_id, "ch": 10, "window": [1, 10],
         "summary": "前十章甲修在甲洲山村拜入甲门、初识修行", "coords": ["ch5:p1", "ch8:p2"]},
        {"entity": entity_id, "ch": 50, "window": [11, 50],
         "summary": "第 11 到 50 章甲修随师门历练、小有所成", "coords": ["ch20:p1", "ch48:p2"]},
    ]


def add_briefs_to_book(book: Path) -> str:
    data = load_atlas(book, ALL_DOMAINS)
    ent = next(e for e in data["entities"] if (e.get("first_ch") or 1) <= 5)
    eid = ent["id"]
    data["entity_briefs"] = sample_briefs(eid)
    data["entity_mentions"] = [
        {"entity": eid, "items": [{"match": "name", "confidence": "high",
                                   "coords": ["ch5:p1", "ch48:p2"]}]}
    ]
    write_atlas(book, data)
    return eid


class BriefWebBuildTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_no_briefs_book_page_has_no_feature_or_new_domains(self):
        """无 entity_briefs 的书：不注入生平功能模块、数据里没有该切片；基础层标签机制对所有书生效。"""
        book = copy_plain_book(self.root)
        for mode in ("single", "link"):
            out = self.root / f"out-{mode}"
            r = run_build(SCRIPTS / "build.py", book, out, mode)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            html = (out / "index.html").read_text(encoding="utf-8")
            self.assertNotIn('"entity_briefs":', html)
            self.assertNotIn("entity_mentions", html)
            self.assertNotIn("cutBriefsForReader", html)
            self.assertNotIn("renderEntityBriefSection", html)
            self.assertNotIn("ent-brief-section", html)
            self.assertNotIn("__ATLAS_FEATURE__", html)
            self.assertFalse((out / "atlas-web" / "entity_briefs.js").exists())
            self.assertFalse((out / "atlas-web" / "entity_mentions.js").exists())
            if mode == "link":
                manifest_js = (out / "atlas-web" / "manifest.js").read_text(encoding="utf-8")
                self.assertNotIn("entity_briefs", manifest_js)
                self.assertNotIn("entity_mentions", manifest_js)

    def test_briefs_book_injects_feature_and_hides_mentions_in_single_and_link(self):
        book = copy_plain_book(self.root)
        eid = add_briefs_to_book(book)
        for mode in ("single", "link"):
            out = self.root / f"out-b-{mode}"
            r = run_build(SCRIPTS / "build.py", book, out, mode)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            html = (out / "index.html").read_text(encoding="utf-8")
            self.assertTrue("cutBriefsForReader" in html, f"{mode} 未注入生平功能 JS")
            self.assertTrue("entity_briefs" in html)
            self.assertFalse("entity_mentions" in html, f"{mode} 页面泄漏了 entity_mentions")
            self.assertFalse("ent-brief-ev" in html, f"{mode} 仍渲染事件条目")
            self.assertFalse("ent-brief-quote" in html, f"{mode} 仍带原文 quote 样式")
            self.assertFalse((out / "atlas-web" / "entity_mentions.js").exists())
            if mode == "link":
                eb_js = out / "atlas-web" / "entity_briefs.js"
                self.assertTrue(eb_js.is_file(), "link 形态缺 entity_briefs.js")
                body = eb_js.read_text(encoding="utf-8")
                self.assertIn(eid, body)
                for tok in ("quote", "evidence", "events", "state", "citations"):
                    self.assertNotIn(tok, body, f"entity_briefs.js 含禁存字段 {tok}")
                manifest_js = (out / "atlas-web" / "manifest.js").read_text(encoding="utf-8")
                self.assertIn("entity_briefs", manifest_js)
                self.assertNotIn("entity_mentions", manifest_js)
                ents_js = (out / "atlas-web" / "entities.js").read_text(encoding="utf-8")
                self.assertNotIn("desc_by_ch", ents_js)

    def test_synced_skill_build_supports_brief_feature(self):
        skill_build = ROOT / "skills" / "novel-atlas" / "scripts" / "build.py"
        self.assertTrue(skill_build.is_file())
        book = copy_plain_book(self.root)
        add_briefs_to_book(book)
        out = self.root / "skill-out"
        r = run_build(skill_build, book, out, "single")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        html = (out / "index.html").read_text(encoding="utf-8")
        self.assertTrue("cutBriefsForReader" in html, "skill single 未注入生平功能 JS")
        self.assertFalse("__ATLAS_FEATURE__" in html, "skill 产物残留功能注入位标记")

        plain_out = self.root / "skill-plain"
        book2 = copy_plain_book(self.root / "plain")
        r2 = run_build(skill_build, book2, plain_out, "single")
        self.assertEqual(r2.returncode, 0, r2.stdout + r2.stderr)
        html2 = (plain_out / "index.html").read_text(encoding="utf-8")
        self.assertFalse("cutBriefsForReader" in html2)
        self.assertFalse("__ATLAS_FEATURE__" in html2)


@unittest.skipIf(NODE is None, "没有 node：无法执行浏览器侧纯函数")
class BriefProjectionParityTest(unittest.TestCase):
    def pure_js(self) -> str:
        src = FEATURE_JS.read_text(encoding="utf-8")
        start = src.index("/* BRIEF_PURE_BEGIN */")
        end = src.index("/* BRIEF_PURE_END */")
        return src[start:end]

    def run_node(self, body: str):
        p = subprocess.run([NODE, "-"], input=body, text=True,
                           capture_output=True, encoding="utf-8")
        self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads(p.stdout)

    def test_entity_briefs_cut_matches_python_filter_data(self):
        data = {
            "meta": {"title": "虚构书", "chapters": 60, "coverage": {"chapters_done": 60}},
            "chapters": [{"ch": i} for i in range(1, 61)],
            "entities": [{"id": "e1", "name": "甲修", "first_ch": 1, "type": "character"}],
            "relations": [], "foreshadows": [], "knowledge": [], "places": [],
            "concepts": [], "realms": [], "volumes": [],
            "entity_briefs": sample_briefs("e1"),
        }
        data["entities"][0]["desc"] = "全书视角的甲修介绍"
        pure = self.pure_js()
        for cutoff in (5, 10, 30, 55):
            js = self.run_node(
                cut_fn_source() + "\n" + pure
                + "\nconst full = " + json.dumps(data, ensure_ascii=False) + ";"
                + f"\nconst out = cutForReader(full, {cutoff});"
                + f"\nout.entity_briefs = cutBriefsForReader(full.entity_briefs, {cutoff});"
                + f"\napplyBriefDesc(out, full.entity_briefs, {cutoff});"
                + "\nprocess.stdout.write(JSON.stringify({briefs: out.entity_briefs,"
                + " desc: out.entities[0].desc, state: out.entities[0]._text_safety.desc}));")
            py = filter_data(data, cutoff)
            want = {"briefs": py["entity_briefs"], "desc": py["entities"][0]["desc"],
                    "state": py["entities"][0]["_text_safety"]["desc"]}
            self.assertEqual(js, want, f"cutoff={cutoff} 两端简介/检查点不一致")


    def test_first_checkpoint_desc_matches_python_at_first_appearance(self):
        data = {
            "meta": {"title": "虚构书", "chapters": 60, "coverage": {"chapters_done": 60}},
            "chapters": [{"ch": i} for i in range(1, 61)],
            "entities": [{"id": "e1", "name": "甲修", "first_ch": 3, "type": "character"}],
            "relations": [], "foreshadows": [], "knowledge": [], "places": [],
            "concepts": [], "realms": [], "volumes": [],
            "entity_briefs": [
                {"entity": "e1", "ch": 3, "window": [3, 3],
                 "summary": "初登场：甲修在甲洲山村练剑", "coords": ["ch3:p1"]},
                {"entity": "e1", "ch": 50, "window": [1, 50],
                 "summary": "前五十章甲修随师门历练", "coords": ["ch20:p1"]},
            ],
        }
        data["entities"][0]["desc"] = "全书视角的甲修介绍"
        pure = self.pure_js()
        for cutoff in (2, 3, 5, 50):
            js = self.run_node(
                cut_fn_source() + "\n" + pure
                + "\nconst full = " + json.dumps(data, ensure_ascii=False) + ";"
                + f"\nconst out = cutForReader(full, {cutoff});"
                + f"\nout.entity_briefs = cutBriefsForReader(full.entity_briefs, {cutoff});"
                + f"\napplyBriefDesc(out, full.entity_briefs, {cutoff});"
                + "\nprocess.stdout.write(JSON.stringify({ids: out.entities.map(e => e.id),"
                + " desc: out.entities[0] ? out.entities[0].desc : null,"
                + " state: out.entities[0] ? out.entities[0]._text_safety.desc : null}));")
            py = filter_data(data, cutoff)
            want = {"ids": [e["id"] for e in py["entities"]],
                    "desc": py["entities"][0]["desc"] if py["entities"] else None,
                    "state": py["entities"][0]["_text_safety"]["desc"] if py["entities"] else None}
            self.assertEqual(js, want, f"cutoff={cutoff} 首现检查点简介不一致")
            if cutoff == 2:
                self.assertEqual(js["ids"], [], "首现前实体不可见")
            elif cutoff in (3, 5):
                self.assertEqual(js["desc"], "初登场：甲修在甲洲山村练剑")

    def test_three_domain_brief_desc_matches_python(self):
        data = {
            "meta": {"title": "虚构书", "chapters": 30, "coverage": {"chapters_done": 30}},
            "chapters": [{"ch": i} for i in range(1, 31)],
            "entities": [{"id": "e1", "name": "甲修", "first_ch": 1, "type": "character",
                          "desc": "甲修全书简介"}],
            "places": [{"id": "p1", "name": "甲山", "first_ch": 2,
                        "desc": "甲山全书简介"}],
            "concepts": [{"id": "c1", "name": "甲功", "first_ch": 3, "kind": "technique",
                          "desc": "甲功全书简介"}],
            "relations": [], "foreshadows": [], "knowledge": [],
            "realms": [], "volumes": [],
            "entity_briefs": [
                {"entity": "e1", "ch": 1, "window": [1, 1],
                 "summary": "初登场：甲修在山村练剑", "coords": ["ch1:p1"]},
                {"entity": "p1", "ch": 2, "window": [2, 2],
                 "summary": "初登场：甲山是村庄后的山脉", "coords": ["ch2:p1"]},
                {"entity": "c1", "ch": 3, "window": [3, 3],
                 "summary": "初登场：甲功是修炼功法", "coords": ["ch3:p1"]},
            ],
        }
        pure = self.pure_js()
        for cutoff in (1, 2, 3, 10):
            js = self.run_node(
                cut_fn_source() + "\n" + pure
                + "\nconst full = " + json.dumps(data, ensure_ascii=False) + ";"
                + f"\nconst out = cutForReader(full, {cutoff});"
                + f"\nout.entity_briefs = cutBriefsForReader(full.entity_briefs, {cutoff});"
                + f"\napplyBriefDesc(out, full.entity_briefs, {cutoff});"
                + "\nconst pick = arr => Object.fromEntries((arr || []).map("
                + "x => [x.id, [x.desc, (x._text_safety || {}).desc]]));"
                + "\nprocess.stdout.write(JSON.stringify({entities: pick(out.entities),"
                + " places: pick(out.places), concepts: pick(out.concepts)}));")
            py = filter_data(data, cutoff)
            want = {}
            for key in ("entities", "places", "concepts"):
                want[key] = {x["id"]: [x.get("desc"), (x.get("_text_safety") or {}).get("desc")]
                             for x in py[key]}
            self.assertEqual(js, want, f"cutoff={cutoff} 三类域简介不一致")


if __name__ == "__main__":
    unittest.main()
