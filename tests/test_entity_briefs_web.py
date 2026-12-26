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
         "summary": "前十章的甲修", "mode": "full",
         "state": [{"ch": 8, "label": "所在", "text": "在甲洲",
                    "evidence": [{"coordinate": "ch8:p1", "quote": "甲修在山门"}]}],
         "events": [{"ch": 5, "kind": "identity", "text": "拜入甲门",
                     "evidence": [{"coordinate": "ch5:p1", "quote": "甲修拜入甲门"}]}],
         "citations": [{"coordinate": "ch5:p1", "quote": "甲修拜入甲门"}]},
        {"entity": entity_id, "ch": 50, "window": [11, 50],
         "summary": "五十章时的甲修", "mode": "digest",
         "state": [{"ch": 48, "label": "修为", "text": "初境二层",
                    "evidence": [{"coordinate": "ch48:p2", "quote": "初境二层"}]}],
         "events": [
             {"ch": 20, "kind": "battle", "text": "参加山门守卫战",
              "evidence": [{"coordinate": "ch20:p1", "quote": "山门守卫战"}]},
             {"ch": 49, "kind": "relation", "text": "结识乙修",
              "evidence": [{"coordinate": "ch49:p3", "quote": "结识乙修"}]},
         ],
         "citations": [{"coordinate": "ch20:p1", "quote": "山门守卫战"}]},
    ]


def add_briefs_to_book(book: Path) -> str:
    data = load_atlas(book, ALL_DOMAINS)
    ent = next(e for e in data["entities"] if (e.get("first_ch") or 1) <= 5)
    eid = ent["id"]
    data["entity_briefs"] = sample_briefs(eid)
    ent["desc_by_ch"] = {"10": "前十章的甲修", "50": "五十章时的甲修"}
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
        book = copy_plain_book(self.root)
        for mode in ("single", "link"):
            out = self.root / f"out-{mode}"
            r = run_build(SCRIPTS / "build.py", book, out, mode)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            html = (out / "index.html").read_text(encoding="utf-8")
            self.assertNotIn("entity_briefs", html)
            self.assertNotIn("entity_mentions", html)
            self.assertNotIn("cutBriefsForReader", html)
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
            self.assertTrue("entity_briefs" in html, f"{mode} 未内嵌 entity_briefs")
            self.assertFalse("entity_mentions" in html, f"{mode} 页面泄漏了 entity_mentions")
            self.assertFalse((out / "atlas-web" / "entity_mentions.js").exists())
            if mode == "link":
                eb_js = out / "atlas-web" / "entity_briefs.js"
                self.assertTrue(eb_js.is_file(), "link 形态缺 entity_briefs.js")
                self.assertIn(eid, eb_js.read_text(encoding="utf-8"))
                manifest_js = (out / "atlas-web" / "manifest.js").read_text(encoding="utf-8")
                self.assertIn("entity_briefs", manifest_js)
                self.assertNotIn("entity_mentions", manifest_js)
                ents_js = (out / "atlas-web" / "entities.js").read_text(encoding="utf-8")
                self.assertIn("desc_by_ch", ents_js)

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
        pure = self.pure_js()
        for cutoff in (5, 10, 30, 55):
            js = self.run_node(
                cut_fn_source() + "\n" + pure
                + "\nconst full = " + json.dumps(data, ensure_ascii=False) + ";"
                + f"\nconst out = cutForReader(full, {cutoff});"
                + f"\nout.entity_briefs = cutBriefsForReader(full.entity_briefs, {cutoff});"
                + "\nprocess.stdout.write(JSON.stringify(out.entity_briefs));")
            py = filter_data(data, cutoff)["entity_briefs"]
            self.assertEqual(js, py, f"cutoff={cutoff} 两端 entity_briefs 不一致")

    def test_timeline_pure_merge_orders_and_scopes_events(self):
        pure = self.pure_js()
        ent = {"id": "e1", "name": "甲修",
               "power_history": [{"ch": 5, "realm": "r1", "stage": "初期", "note": "入门"},
                                 {"ch": 15, "realm": "r1", "stage": "中期"}]}
        cps = sample_briefs("e1")
        # 第 50 章检查点的窗口是 [11, 50]，应包含 power_history ch15 与 relation first_ch 20
        relations = [
            {"s": "e1", "t": "e2", "first_ch": 20, "type": "social", "label": "好友",
             "evidence": [{"coordinate": "ch20:p2", "quote": "与乙修结交"}]},
            {"s": "e1", "t": "e3", "first_ch": 3, "type": "social", "label": "同乡",
             "evidence": [{"coordinate": "ch3:p1", "quote": "同乡旧识"}]},
        ]
        names = {"e1": "甲修", "e2": "乙修", "e3": "丙修"}
        out = self.run_node(
            pure + "\nconst groups = mergeBriefTimeline("
            + json.dumps(ent, ensure_ascii=False) + ", "
            + json.dumps(cps, ensure_ascii=False) + ", "
            + json.dumps(relations, ensure_ascii=False) + ", "
            + json.dumps(names, ensure_ascii=False) + ", { r1: '初境' }"
            + ");\nprocess.stdout.write(JSON.stringify(groups));")
        self.assertEqual([g["ch"] for g in out], [10, 50])
        # 第一组 [1,10]：ch3 关系 + ch5 模型事件 + ch5 power_history
        g0_chs = [ev["ch"] for ev in out[0]["events"]]
        self.assertEqual(g0_chs, sorted(g0_chs))
        self.assertTrue(all(1 <= ch <= 10 for ch in g0_chs))
        self.assertIn(3, g0_chs)
        # 第二组 [11,50]：含 ch15 power_history、ch20 relation、ch20 模型 battle、ch49 模型事件；不含 ch55
        g1 = out[1]
        self.assertTrue(all(11 <= ev["ch"] <= 50 for ev in g1["events"]))
        self.assertTrue(any(ev["kind"] == "realm" and ev["ch"] == 15 for ev in g1["events"]))
        self.assertTrue(any(ev["kind"] == "relation" and ev["ch"] == 20 for ev in g1["events"]))
        self.assertTrue(any(ev["ch"] == 49 for ev in g1["events"]))


if __name__ == "__main__":
    unittest.main()
