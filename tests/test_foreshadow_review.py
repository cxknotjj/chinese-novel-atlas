"""伏笔入账口径配套：merge 复核清单、人工回收注记（foreshadow_overrides.json）。

覆盖：
- build_foreshadow_review：只收 overdue、三个信号（含阈值边界）、排序稳定；
- apply_foreshadow_overrides：合法注记回填 payoff_evidence（≤120 字逐字前缀）并派生 paid；
  非法注记（id/字段/类型/越界/缺原文/未知键/重复）全量校验后抛错、不半写入；
- merge 端到端：写出 foreshadow-review.json（终端只打候选数）；无注记时其它产物字节不变；
  注记生效后条目从清单消失；注记写错时报错退出且 atlas 不变；
- compare.md / schema.md / analyze.md / WORKFLOW.md 口径同步与模板入口句收窄。
"""

import hashlib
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
import _bootstrap  # noqa: E402,F401
from novel_atlas.foreshadow_rules import (REVIEW_HIGH_IMPORTANCE,  # noqa: E402
                                          REVIEW_LONG_SPAN)
from novel_atlas.merge.foreshadows import (OVERRIDES_FILE,  # noqa: E402
                                            REVIEW_FILE,
                                            ForeshadowOverrideError,
                                            apply_foreshadow_overrides,
                                            build_foreshadow_review)

FORE = Path("skills/novel-atlas/references")


def run_merge(book, *args):
    return subprocess.run(
        [sys.executable, str(SCRIPTS / "merge.py"), "--book", str(book), *args],
        capture_output=True, text=True, encoding="utf-8")


def snapshot(book):
    files = [p for p in (book / "atlas").rglob("*") if p.is_file()]
    for name in ("progress.json", "merge-log.json", REVIEW_FILE):
        if (book / name).exists():
            files.append(book / name)
    return {str(p.relative_to(book)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in files}


def make_book(base, chapters_total=60):
    """60 章最小书：f_over / f_imp 超期（last_mention=2），f_paid 已回收，f_new / f_ever 未超期。"""
    book = Path(base) / "book"
    (book / "chapters").mkdir(parents=True)
    (book / "out").mkdir()
    for ch in range(1, chapters_total + 1):
        (book / "chapters" / f"ch-{ch:04d}.txt").write_text(
            f"第{ch}章第一段。\n第{ch}章第二段。\n", encoding="utf-8")
    fo = [
        {"id": "f_over", "content": "第一枚玉佩", "plant_ch": 1,
         "plant_evidence": {"coordinate": "ch1:p1", "quote": "第1章第一段。"},
         "thread": "线A", "importance": 0.6, "status": "planted"},
        {"id": "f_imp", "content": "第二枚玉佩", "plant_ch": 1,
         "plant_evidence": {"coordinate": "ch1:p1", "quote": "第1章第一段。"},
         "thread": "线C", "importance": 0.9, "status": "planted"},
        {"id": "f_paid", "content": "已收回的线", "plant_ch": 2,
         "plant_evidence": {"coordinate": "ch2:p1", "quote": "第2章第一段。"},
         "payoff_ch": 5,
         "payoff_evidence": {"coordinate": "ch5:p1", "quote": "第5章第一段。"},
         "thread": "线A", "importance": 0.5, "status": "paid"},
        {"id": "f_new", "content": "新埋未超期", "plant_ch": 56,
         "plant_evidence": {"coordinate": "ch56:p1", "quote": "第56章第一段。"},
         "thread": "线B", "importance": 0.5, "status": "planted"},
        {"id": "f_ever", "content": "常驻设定", "plant_ch": 1,
         "plant_evidence": {"coordinate": "ch1:p1", "quote": "第1章第一段。"},
         "evergreen": True, "importance": 0.5, "status": "planted"},
    ]
    batch = {
        "entities": [], "relations": [], "foreshadows": fo, "realms": [],
        "places": [], "concepts": [],
        "chapters": [{"ch": ch, "title": f"第{ch}章", "summary": "甲行走。",
                      "hook": "", "emotion": "平", "tension": 0.3}
                     for ch in range(1, chapters_total + 1)],
    }
    (book / "out" / "batch-01.json").write_text(
        json.dumps(batch, ensure_ascii=False), encoding="utf-8")
    mentions = {
        "f_over": {"last_mention_ch": 2, "keywords": []},
        "f_imp": {"last_mention_ch": 2, "keywords": ["玉佩"]},
        "f_paid": {"last_mention_ch": 5, "keywords": []},
        "f_new": {"last_mention_ch": 56, "keywords": []},
        "f_ever": {"last_mention_ch": 1, "keywords": []},
    }
    (book / "mentions.json").write_text(
        json.dumps(mentions, ensure_ascii=False), encoding="utf-8")
    return book


def fs_by_id(book):
    items = json.loads((book / "atlas" / "foreshadows.json").read_text(encoding="utf-8"))
    return {f["id"]: f for f in items}


def review_of(book):
    return json.loads((book / REVIEW_FILE).read_text(encoding="utf-8"))


class ReviewBuilderTest(unittest.TestCase):
    BASE = [
        {"id": "f_paid", "content": "已收", "plant_ch": 1, "status": "paid",
         "thread": "线A"},
        {"id": "f_planted", "content": "而已", "plant_ch": 50, "status": "planted",
         "thread": "线A"},
        {"id": "f_ever", "content": "常驻", "plant_ch": 1, "status": "planted",
         "evergreen": True},
    ]

    def _build(self, extra):
        return build_foreshadow_review(self.BASE + extra)

    def test_only_overdue_are_listed(self):
        out = self._build([
            {"id": "f_o", "content": "到期", "plant_ch": 1,
             "last_mention_ch": 2, "status": "overdue", "importance": 0.5},
        ])
        self.assertEqual(out["total"], 1)
        self.assertEqual([i["id"] for i in out["items"]], ["f_o"])
        self.assertEqual(out["items"][0]["keywords"], [])

    def test_signals_and_threshold_boundaries(self):
        out = self._build([
            {"id": "f_th", "content": "边界", "plant_ch": 10, "last_mention_ch": 59,
             "status": "overdue", "importance": REVIEW_HIGH_IMPORTANCE,
             "thread": "线A", "keywords": ["玉佩"]},
            {"id": "f_span49", "content": "差一", "plant_ch": 10, "last_mention_ch": 59,
             "status": "overdue", "importance": 0.5, "thread": "线X"},
        ])
        got = {i["id"]: i["signals"] for i in out["items"]}
        # 线A 里有 paid 条目；跨度 59-10=49 < 50 不触发 long_span
        self.assertEqual(got["f_th"], ["same_thread_paid", "high_importance"])
        self.assertEqual(got["f_span49"], [])
        out2 = self._build([
            {"id": "f_span50", "content": "够长", "plant_ch": 10, "last_mention_ch": 60,
             "status": "overdue", "importance": 0.79, "thread": "线X"},
            {"id": "f_span49", "content": "差一", "plant_ch": 10, "last_mention_ch": 59,
             "status": "overdue", "importance": 0.79, "thread": "线X"},
        ])
        got = {i["id"]: i["signals"] for i in out2["items"]}
        self.assertEqual(got["f_span50"], ["long_span"])
        self.assertEqual(got["f_span49"], [])
        self.assertEqual(REVIEW_LONG_SPAN, 50)
        self.assertEqual(REVIEW_HIGH_IMPORTANCE, 0.8)
        self.assertEqual(out2["items"][0]["keywords"], [])

    def test_sort_order_stable(self):
        out = self._build([
            {"id": "f_b", "content": "", "plant_ch": 1, "last_mention_ch": 5,
             "status": "overdue", "importance": 0.9, "thread": "线X"},
            {"id": "f_a", "content": "", "plant_ch": 1, "last_mention_ch": 5,
             "status": "overdue", "importance": 0.9, "thread": "线X"},
            {"id": "f_two", "content": "", "plant_ch": 1, "last_mention_ch": 2,
             "status": "overdue", "importance": 0.9, "thread": "线A"},
            {"id": "f_mid", "content": "", "plant_ch": 1, "last_mention_ch": 9,
             "status": "overdue", "importance": 0.5, "thread": "线X"},
        ])
        # 信号数降序（f_two 有 same_thread_paid + high_importance 两个）→
        # 同信号数按 importance 降序 → last_mention_ch 降序 → id 升序
        self.assertEqual([i["id"] for i in out["items"]],
                         ["f_two", "f_a", "f_b", "f_mid"])
        # 同输入重复调用结果一致
        self.assertEqual(out, self._build([
            {"id": "f_b", "content": "", "plant_ch": 1, "last_mention_ch": 5,
             "status": "overdue", "importance": 0.9, "thread": "线X"},
            {"id": "f_a", "content": "", "plant_ch": 1, "last_mention_ch": 5,
             "status": "overdue", "importance": 0.9, "thread": "线X"},
            {"id": "f_two", "content": "", "plant_ch": 1, "last_mention_ch": 2,
             "status": "overdue", "importance": 0.9, "thread": "线A"},
            {"id": "f_mid", "content": "", "plant_ch": 1, "last_mention_ch": 9,
             "status": "overdue", "importance": 0.5, "thread": "线X"},
        ]))


class OverridesUnitTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.ch_dir = self.root / "chapters"
        self.ch_dir.mkdir()
        (self.ch_dir / "ch-0001.txt").write_text("一\n二\n", encoding="utf-8")
        (self.ch_dir / "ch-0030.txt").write_text(
            "第一段。\n" + "长" * 150 + "\n", encoding="utf-8")
        (self.ch_dir / "ch-0060.txt").write_text("末段。\n", encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def _fores(self):
        return [
            {"id": "f_a", "plant_ch": 1, "status": "overdue"},
            {"id": "f_b", "plant_ch": 1, "status": "overdue"},
            {"id": "f_paid", "plant_ch": 1, "payoff_ch": 10, "status": "paid"},
            {"id": "f_drop", "plant_ch": 1, "status": "dropped"},
            {"id": "f_ever", "plant_ch": 1, "evergreen": True, "status": "planted"},
        ]

    def _write(self, raw):
        (self.root / OVERRIDES_FILE).write_text(
            raw if isinstance(raw, str) else json.dumps(raw, ensure_ascii=False),
            encoding="utf-8")

    def _apply(self, max_ch=60):
        fores = self._fores()
        n = apply_foreshadow_overrides(self.root, fores, self.ch_dir, max_ch)
        return n, {f["id"]: f for f in fores}

    def test_valid_override_backfills_truncated_quote(self):
        self._write([{"id": "f_a", "payoff_ch": 30, "payoff_p": 2, "note": "人工确认"}])
        n, got = self._apply()
        self.assertEqual(n, 1)
        self.assertEqual(got["f_a"]["payoff_ch"], 30)
        self.assertEqual(got["f_a"]["payoff_evidence"],
                         {"coordinate": "ch30:p2", "quote": "长" * 120})
        self.assertEqual(got["f_a"]["status"], "overdue")  # 状态由 apply_status 派生

    def test_no_file_or_empty_list_is_noop(self):
        self.assertEqual(self._apply(), (0, {f["id"]: f for f in self._fores()}))
        self._write([])
        self.assertEqual(self._apply()[0], 0)

    def test_validation_error_does_not_partially_apply(self):
        self._write([
            {"id": "f_a", "payoff_ch": 30, "payoff_p": 1},
            {"id": "f_b", "payoff_ch": 30, "payoff_p": 99},
        ])
        fores = self._fores()
        with self.assertRaises(ForeshadowOverrideError):
            apply_foreshadow_overrides(self.root, fores, self.ch_dir, 60)
        self.assertNotIn("payoff_ch", fores[0])
        self.assertNotIn("payoff_evidence", fores[0])

    def test_invalid_forms(self):
        cases = [
            ("not json", "{oops"),
            ("top not list", {"id": "f_a"}),
            ("item not dict", ["f_a"]),
            ("unknown key", [{"id": "f_a", "payoff_ch": 30, "payoff_p": 1, "x": 1}]),
            ("missing id", [{"payoff_ch": 30, "payoff_p": 1}]),
            ("duplicate id", [{"id": "f_a", "payoff_ch": 30, "payoff_p": 1},
                              {"id": "f_a", "payoff_ch": 31, "payoff_p": 1}]),
            ("unknown id", [{"id": "f_none", "payoff_ch": 30, "payoff_p": 1}]),
            ("evergreen", [{"id": "f_ever", "payoff_ch": 30, "payoff_p": 1}]),
            ("dropped", [{"id": "f_drop", "payoff_ch": 30, "payoff_p": 1}]),
            ("already paid", [{"id": "f_paid", "payoff_ch": 30, "payoff_p": 1}]),
            ("payoff_ch str", [{"id": "f_a", "payoff_ch": "30", "payoff_p": 1}]),
            ("payoff_ch bool", [{"id": "f_a", "payoff_ch": True, "payoff_p": 1}]),
            ("payoff_ch <= plant", [{"id": "f_a", "payoff_ch": 1, "payoff_p": 1}]),
            ("payoff_ch beyond max", [{"id": "f_a", "payoff_ch": 61, "payoff_p": 1}]),
            ("payoff_ch missing chapter", [{"id": "f_a", "payoff_ch": 40, "payoff_p": 1}]),
            ("payoff_p zero", [{"id": "f_a", "payoff_ch": 30, "payoff_p": 0}]),
            ("payoff_p str", [{"id": "f_a", "payoff_ch": 30, "payoff_p": "2"}]),
            ("payoff_p beyond lines", [{"id": "f_a", "payoff_ch": 30, "payoff_p": 3}]),
            ("note not str", [{"id": "f_a", "payoff_ch": 30, "payoff_p": 1, "note": 1}]),
        ]
        for label, raw in cases:
            with self.subTest(case=label):
                self._write(raw)
                with self.assertRaises(ForeshadowOverrideError):
                    self._apply()

    def test_missing_chapters_dir_raises(self):
        self._write([{"id": "f_a", "payoff_ch": 30, "payoff_p": 1}])
        fores = self._fores()
        with self.assertRaises(ForeshadowOverrideError):
            apply_foreshadow_overrides(self.root, fores, self.root / "nope", 60)


class MergeForeshadowReviewTest(unittest.TestCase):
    def test_review_written_and_byte_stable(self):
        with tempfile.TemporaryDirectory() as tmp:
            book = make_book(tmp)
            proc = run_merge(book)
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            self.assertIn("伏笔复核候选 2 条 → foreshadow-review.json", proc.stdout)
            data = review_of(book)
            self.assertEqual([i["id"] for i in data["items"]], ["f_imp", "f_over"])
            first = {i["id"]: i["signals"] for i in data["items"]}
            self.assertEqual(first["f_imp"], ["high_importance"])
            self.assertEqual(first["f_over"], ["same_thread_paid"])
            snap = snapshot(book)
            proc = run_merge(book)
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            self.assertEqual(snapshot(book), snap)
            # 复核清单只读：没有制造/修改任何注记文件
            self.assertFalse((book / OVERRIDES_FILE).exists())

    def test_override_marks_paid_and_leaves_review(self):
        with tempfile.TemporaryDirectory() as tmp:
            book = make_book(tmp)
            self.assertEqual(run_merge(book).returncode, 0)
            (book / OVERRIDES_FILE).write_text(json.dumps([
                {"id": "f_over", "payoff_ch": 30, "payoff_p": 2, "note": "回原文核对"},
            ], ensure_ascii=False), encoding="utf-8")
            proc = run_merge(book)
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            self.assertIn("人工回收注记 1 条", proc.stdout)
            self.assertIn("伏笔复核候选 1 条 → foreshadow-review.json", proc.stdout)
            got = fs_by_id(book)
            self.assertEqual(got["f_over"]["status"], "paid")
            self.assertEqual(got["f_over"]["payoff_ch"], 30)
            self.assertEqual(got["f_over"]["payoff_evidence"],
                             {"coordinate": "ch30:p2", "quote": "第30章第二段。"})
            self.assertEqual([i["id"] for i in review_of(book)["items"]], ["f_imp"])
            # 其余条目状态未被动过
            self.assertEqual(got["f_imp"]["status"], "overdue")
            self.assertEqual(got["f_new"]["status"], "planted")
            self.assertEqual(got["f_paid"]["status"], "paid")

    def test_invalid_override_fails_without_touching_atlas(self):
        with tempfile.TemporaryDirectory() as tmp:
            book = make_book(tmp)
            self.assertEqual(run_merge(book).returncode, 0)
            before = snapshot(book)
            for bad in (
                {"id": "f_over", "payoff_ch": 30, "payoff_p": 9},   # 段号越界
                {"id": "f_over", "payoff_ch": 1, "payoff_p": 2},    # <= plant_ch
                {"id": "f_over", "payoff_ch": 30, "payoff_p": 2, "extra": 1},
                {"id": "f_missing", "payoff_ch": 30, "payoff_p": 2},
            ):
                with self.subTest(bad=bad):
                    (book / OVERRIDES_FILE).write_text(
                        json.dumps([bad], ensure_ascii=False), encoding="utf-8")
                    proc = run_merge(book)
                    self.assertNotEqual(proc.returncode, 0)
                    self.assertIn("伏笔注记不合法", proc.stdout + proc.stderr)
                    self.assertEqual(snapshot(book), before)

    def test_override_rejected_when_chapters_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            book = make_book(tmp)
            self.assertEqual(run_merge(book).returncode, 0)
            before = snapshot(book)
            (book / OVERRIDES_FILE).write_text(json.dumps([
                {"id": "f_over", "payoff_ch": 30, "payoff_p": 1},
            ], ensure_ascii=False), encoding="utf-8")
            shutil.rmtree(book / "chapters")
            proc = run_merge(book)
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn("伏笔注记不合法", proc.stdout + proc.stderr)
            self.assertEqual(snapshot(book), before)


class DocAlignmentTest(unittest.TestCase):
    def test_compare_formula_matches_implementation(self):
        text = (ROOT / FORE / "compare.md").read_text(encoding="utf-8")
        self.assertNotIn("`payoff_ch` 非空的条数 / 总数", text)
        self.assertIn("`status == paid` 的条数 / 全部伏笔条数", text)
        self.assertIn("`planted`", text)
        self.assertIn("`overdue`", text)

    def test_template_entry_scope_narrowed(self):
        text = (ROOT / "scripts" / "batch_template.md").read_text(encoding="utf-8")
        self.assertIn("伏笔只收显式伏笔", text)
        self.assertNotIn("承诺、约定、赌约、交易条件、异象、威胁", text)

    def test_docs_document_review_and_overrides(self):
        for rel in (Path("skills/novel-atlas/references/schema.md"),
                    Path("skills/novel-atlas/references/analyze.md"),
                    Path("WORKFLOW.md")):
            with self.subTest(doc=str(rel)):
                text = (ROOT / rel).read_text(encoding="utf-8")
                self.assertIn("foreshadow-review.json", text)
                self.assertIn("foreshadow_overrides.json", text)


if __name__ == "__main__":
    unittest.main()
