"""章末钩子口径：tension/钩子率公式、hook_p 校验、merge 回填 hook_evidence 与查看器同口径。"""

import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))
import _bootstrap  # noqa: E402,F401
import compare  # noqa: E402
from novel_atlas.diagnostics import Report  # noqa: E402
from novel_atlas.evidence import EvidenceChecker  # noqa: E402
from novel_atlas.export.common import hook_rate as export_hook_rate  # noqa: E402
from novel_atlas.hook_rules import HOOK_ACTIVE_TYPES, hook_rate, is_hook  # noqa: E402
from novel_atlas.lint import check as lint_check  # noqa: E402


def run_merge(book):
    return subprocess.run(
        [sys.executable, str(SCRIPTS / "merge.py"), "--book", str(book)],
        capture_output=True, text=True, encoding="utf-8")


def chapter_lines():
    return [f"第{i}段正文。" for i in range(1, 11)]


class HookFormulaTest(unittest.TestCase):
    CHAPTERS = [
        {"ch": 1, "hook": "门外传来敲门声", "hook_type": "悬念"},
        {"ch": 2, "hook": "他转身离开。", "hook_type": "无"},
        {"ch": 3, "hook": "门外传来敲门声", "hook_type": None},
        {"ch": 4, "hook": "门外传来敲门声", "hook_type": ""},
        {"ch": 5, "hook": "门外传来敲门声", "hook_type": "非法"},
        {"ch": 6, "hook": "   ", "hook_type": "悬念"},
        {"ch": 7, "hook": "", "hook_type": "危机"},
        {"ch": 8, "hook": "突然的反转", "hook_type": "反转"},
    ]

    def test_python_formula_and_shared_consumers(self):
        self.assertEqual(HOOK_ACTIVE_TYPES, frozenset({"悬念", "反转", "冲突", "危机", "爽点"}))
        self.assertTrue(is_hook(self.CHAPTERS[0]))
        for c in self.CHAPTERS[1:7]:
            self.assertFalse(is_hook(c), c)
        self.assertTrue(is_hook(self.CHAPTERS[7]))
        self.assertAlmostEqual(hook_rate(self.CHAPTERS), 2 / 8)
        self.assertEqual(hook_rate([]), 0.0)

        data = {"meta": {"title": "测试书", "chapters": 8},
                "chapters": self.CHAPTERS, "entities": [], "relations": [],
                "foreshadows": [], "realms": [], "places": [], "concepts": []}
        self.assertAlmostEqual(compare.metrics(data)["hook_rate"], 2 / 8)
        self.assertAlmostEqual(export_hook_rate(data), 2 / 8)

    def test_empty_chapter_list(self):
        data = {"meta": {"title": "空书"}, "chapters": []}
        self.assertIsNone(compare.metrics(data)["hook_rate"])
        self.assertEqual(export_hook_rate(data), 0.0)


class ViewerIsHookTest(unittest.TestCase):
    @staticmethod
    def _js(base: Path) -> str:
        src = base / "80-analysis.js"
        if src.exists():
            return src.read_text(encoding="utf-8")
        return (base / "viewer.js").read_text(encoding="utf-8")

    def test_consumers_use_is_hook(self):
        for rel in ("template", "skills/novel-atlas/template"):
            with self.subTest(path=rel):
                js = self._js(ROOT / rel)
                self.assertIn("function isHook(c)", js)
                self.assertIn("HOOK_ACTIVE_TYPES.includes(c.hook_type)", js)
                for old in ("pts.filter(c => c.hook)",
                            "CHAPTERS.filter(c => c.hook)",
                            "c.hook ? ' · 有钩子'",
                            "c.hook || '无钩子'"):
                    self.assertNotIn(old, js)
                for used in ("pts.filter(isHook)",
                             "CHAPTERS.filter(isHook).length / CHAPTERS.length",
                             "isHook(c) ? ' · 有钩子' : ' · 无钩子'",
                             "isHook(c) ? c.hook : '无钩子'",
                             "if (isHook(c)) {",
                             "hook-evidence",
                             "hook_evidence"):
                    self.assertIn(used, js)
                self.assertGreaterEqual(js.count("isHook"), 6)

    @unittest.skipUnless(shutil.which("node"), "本机无 node，跳过 isHook 执行")
    def test_is_hook_behavior_in_node(self):
        js = self._js(ROOT / "template")
        m = re.search(r"const HOOK_ACTIVE_TYPES = \[[^\]]+\];.*?function isHook\(c\) \{.*?\n  \}",
                      js, re.S)
        self.assertIsNotNone(m, "找不到 isHook 实现")
        cases = [
            ({"hook": "门外传来敲门声", "hook_type": "悬念"}, True),
            ({"hook": "他转身离开。", "hook_type": "无"}, False),
            ({"hook": "门外传来敲门声"}, False),
            ({"hook": "门外传来敲门声", "hook_type": None}, False),
            ({"hook": "门外传来敲门声", "hook_type": ""}, False),
            ({"hook": "门外传来敲门声", "hook_type": "非法"}, False),
            ({"hook": "   ", "hook_type": "悬念"}, False),
            ({"hook": "", "hook_type": "危机"}, False),
            ({"hook": "突然的反转", "hook_type": "反转"}, True),
        ]
        script = m.group(0) + "\nconsole.log(JSON.stringify(" + json.dumps(
            [c for c, _ in cases], ensure_ascii=False) + ".map(isHook)));"
        proc = subprocess.run(["node", "-"], input=script, text=True,
                              capture_output=True, timeout=30)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        got = json.loads(proc.stdout.strip().splitlines()[-1])
        self.assertEqual(got, [want for _, want in cases])


class HookPLintTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.ch_dir = Path(self.tmp.name)
        (self.ch_dir / "ch-0001.txt").write_text("\n".join(chapter_lines()), encoding="utf-8")
        self.meta = {"chapters": [{"ch": 1, "words": 10000}], "chapters_found": 1}

    def tearDown(self):
        self.tmp.cleanup()

    def _check(self, chapter):
        base = {"ch": 1, "words": 10000, "summary": "甲离开。", "tension": 0.5,
                "emotion": "平"}
        base.update(chapter)
        records = []
        lint_check({"entities": [], "relations": [], "foreshadows": [],
                    "chapters": [base]}, self.meta, self.ch_dir, records)
        return [r for r in records if r["code"].startswith("chapter_hook_p")]

    def test_valid_hook_p_no_new_finding(self):
        self.assertEqual(self._check({"hook": "门外传来敲门声", "hook_type": "悬念",
                                      "hook_p": 9}), [])
        self.assertEqual(self._check({"hook": "门外传来敲门声", "hook_type": "悬念",
                                      "hook_p": 8}), [])
        # 有 hook 但没写 hook_p 不报
        self.assertEqual(self._check({"hook": "门外传来敲门声", "hook_type": "悬念"}), [])

    def test_not_at_end_warns(self):
        rec = self._check({"hook": "门外传来敲门声", "hook_type": "悬念", "hook_p": 7})
        self.assertEqual([(r["code"], r["level"]) for r in rec],
                         [("chapter_hook_p_not_at_end", "warning")])

    def test_invalid_hook_p_is_error(self):
        for bad in (0, -1, 11, "3", 2.5, True):
            with self.subTest(hook_p=bad):
                base = {"hook": "门外传来敲门声", "hook_type": "悬念"}
                if bad is True:
                    base["hook_p"] = bad
                else:
                    base["hook_p"] = bad
                rec = self._check(base)
                self.assertIn(("chapter_hook_p_invalid", "error"),
                              [(r["code"], r["level"]) for r in rec])

    def test_orphan_hook_p_warns(self):
        rec = self._check({"hook": "门外传来敲门声", "hook_type": "无", "hook_p": 9})
        self.assertEqual([(r["code"], r["level"]) for r in rec],
                         [("chapter_hook_p_orphan", "warning")])
        rec = self._check({"hook": "", "hook_type": "悬念", "hook_p": 9})
        self.assertIn(("chapter_hook_p_orphan", "warning"),
                      [(r["code"], r["level"]) for r in rec])

    def test_old_batch_without_hook_p_has_no_new_findings(self):
        # 旧数据 hook 有文本但 hook_type=无，不写 hook_p：不触发任何 hook_p 规则
        self.assertEqual(self._check({"hook": "他转身离开。", "hook_type": "无"}), [])


class HookEvidenceTest(unittest.TestCase):
    def _book(self, tmp, hook_p=2, make_chapters=True):
        book = Path(tmp) / "book"
        book.mkdir()
        if make_chapters:
            (book / "chapters").mkdir()
            long_line = "甲" * 150
            (book / "chapters" / "ch-0001.txt").write_text(
                "第一段正文。\n" + long_line + "\n", encoding="utf-8")
        (book / "out").mkdir()
        chapter = {"ch": 1, "title": "初", "words": 154, "summary": "甲来到山中。",
                   "hook": "门外传来敲门声", "hook_type": "悬念"}
        if hook_p is not None:
            chapter["hook_p"] = hook_p
        (book / "out" / "batch-01.json").write_text(json.dumps({
            "entities": [], "relations": [], "foreshadows": [], "realms": [],
            "places": [], "concepts": [], "chapters": [chapter],
        }, ensure_ascii=False), encoding="utf-8")
        return book

    def test_merge_backfills_hook_evidence_and_drops_hook_p(self):
        with tempfile.TemporaryDirectory() as tmp:
            book = self._book(tmp)
            proc = run_merge(book)
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            chapters = json.loads((book / "atlas" / "chapters.json").read_text(encoding="utf-8"))
            c = chapters[0]
            self.assertNotIn("hook_p", c)
            self.assertEqual(c["hook_evidence"],
                             {"coordinate": "ch1:p2", "quote": "甲" * 120})

    def test_old_batch_without_hook_p_unchanged(self):
        with tempfile.TemporaryDirectory() as tmp:
            book = self._book(tmp, hook_p=None)
            proc = run_merge(book)
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            c = json.loads((book / "atlas" / "chapters.json").read_text(encoding="utf-8"))[0]
            self.assertNotIn("hook_p", c)
            self.assertNotIn("hook_evidence", c)

    def test_missing_chapters_dir_with_hook_p_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            book = self._book(tmp, make_chapters=False)
            proc = run_merge(book)
            self.assertNotEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            out = proc.stdout + proc.stderr
            self.assertIn("hook_p", out)
            self.assertIn("chapters", out)
            self.assertFalse((book / "atlas" / "chapters.json").exists())

    def test_validate_reuses_evidence_checker_for_hook_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "ch-0001.txt").write_text(
                "第一段正文。\n第二段正文。\n第三段正文。\n", encoding="utf-8")
            report = Report()
            checker = EvidenceChecker(report, chapters_total=1, chapters_dir=root)
            checker.check({"chapters": [
                {"ch": 1, "hook_evidence": {"coordinate": "ch1:p2", "quote": "第二段正文。"}},
                {"ch": 1, "hook_evidence": {"coordinate": "ch1:p3", "quote": "第一段正文。",
                                            "extra": 1}},
            ]})
            codes = [r["code"] for r in report.records()]
            self.assertIn("evidence_extra_keys", codes)
            self.assertIn("evidence_para_mismatch", codes)


if __name__ == "__main__":
    unittest.main()
