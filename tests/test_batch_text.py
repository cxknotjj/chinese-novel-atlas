"""批次原文合并：chunk 派生 chapters-batch/batch-NN.txt，供子 agent 一次 Read。

- 默认每批最多 10 章（batches.BATCH_CHAPTERS），按全书章号分组；与 catalog 窗口同一口径。
- 也支持 `--batch-chars` 字数预算与 `--batch-chapters` 章数上限，批界只落在章节边界。
- 每章前 `===== ch-XXXX · 标题 =====` 分隔行；正文与 chapters/ch-XXXX.txt 一致。
- 重切时整个 chapters-batch/ 原子替换，旧批次文件不残留；没有章节时不落盘。
"""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))
import _bootstrap  # noqa: E402,F401

import catalog  # noqa: E402
from novel_atlas.batches import (BATCH_CHARS_WARN, BATCH_CHAPTERS,  # noqa: E402
                                 batch_of_chapter, batch_range, build_plan, plan_of)


def run_chunk(*args):
    return subprocess.run([sys.executable, str(SCRIPTS / "chunk.py"), *args],
                          capture_output=True, text=True, encoding="utf-8")


def make_novel(path: Path, count: int):
    lines = []
    for i in range(1, count + 1):
        lines.append(f"第{i}章 测试章{i}")
        lines.append(f"第{i}章的正文第一段。" + "甲" * 60)
        lines.append(f"第{i}章的正文第二段。" + "乙" * 60)
    path.write_text("\n".join(lines), encoding="utf-8")


def make_novel_words(path: Path, words):
    """每章一行正文，非空白字数正好等于 words[i]。"""
    lines = []
    for i, n in enumerate(words, 1):
        lines.append(f"第{i}章 测试章{i}")
        lines.append("甲" * n)
    path.write_text("\n".join(lines), encoding="utf-8")


class BatchRangeTest(unittest.TestCase):
    def test_batch_range_and_chapter_mapping(self):
        self.assertEqual(BATCH_CHAPTERS, 10)
        self.assertEqual(batch_range(1), (1, 10))
        self.assertEqual(batch_range(3), (21, 30))
        self.assertEqual(batch_of_chapter(1), 1)
        self.assertEqual(batch_of_chapter(10), 1)
        self.assertEqual(batch_of_chapter(11), 2)
        self.assertEqual(batch_of_chapter(21), 3)

    def test_catalog_window_uses_same_rule(self):
        self.assertEqual(catalog._window("batch-03"), batch_range(3))
        self.assertEqual(catalog._window("", for_batch="batch-07"), batch_range(7))
        self.assertEqual(catalog._window("batch-03", chapters="41-50"), (41, 50))


class BatchTextTest(unittest.TestCase):
    def make_book(self, tmp, count=12):
        tmp = Path(tmp)
        src = tmp / "novel.txt"
        make_novel(src, count)
        book = tmp / "book"
        proc = run_chunk("--book", str(book), "--src", str(src), "--min-chars", "0")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        return book, proc

    def test_merged_file_matches_chapter_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            book, proc = self.make_book(tmp, 12)
            self.assertIn("批次原文    2 个", proc.stdout)
            b1 = (book / "chapters-batch" / "batch-01.txt").read_text(encoding="utf-8")
            b2 = (book / "chapters-batch" / "batch-02.txt").read_text(encoding="utf-8")
            self.assertTrue(b1.startswith("===== ch-0001 · 第1章 测试章1 =====\n"))
            self.assertIn("===== ch-0010 · 第10章 测试章10 =====\n", b1)
            self.assertNotIn("ch-0011", b1)
            self.assertIn("===== ch-0011 · 第11章 测试章11 =====\n", b2)
            self.assertIn("===== ch-0012 · 第12章 测试章12 =====\n", b2)
            # 每章正文与 chapters/ch-XXXX.txt 完全一致（逐章拆开比对）
            for index, merged in ((1, b1), (2, b2)):
                chunks = merged.split("===== ch-")
                self.assertEqual(chunks[0], "")
                for block in chunks[1:]:
                    head, _, body = block.partition(" =====\n")
                    ch = int(head.split(" ")[0])
                    expect = (book / "chapters" / f"ch-{ch:04d}.txt").read_text(encoding="utf-8")
                    self.assertEqual(body.strip(), expect.strip(), f"ch{ch} 正文不一致")
            # 合并文件不是章节文件：chapters/ 下没有多出文件
            self.assertEqual(len(list((book / "chapters").glob("*"))), 12)

    def test_rechunk_replaces_stale_batches(self):
        with tempfile.TemporaryDirectory() as tmp:
            book, _ = self.make_book(tmp, 12)
            self.assertTrue((book / "chapters-batch" / "batch-02.txt").is_file())
            src = Path(tmp) / "novel.txt"
            proc = run_chunk("--book", str(book), "--src", str(src),
                             "--min-chars", "0", "--limit", "5")
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            files = sorted(p.name for p in (book / "chapters-batch").glob("*"))
            self.assertEqual(files, ["batch-01.txt"])
            text = (book / "chapters-batch" / "batch-01.txt").read_text(encoding="utf-8")
            self.assertIn("ch-0005", text)
            self.assertNotIn("ch-0006", text)

    def test_no_chapters_leaves_batch_dir_untouched(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            src = tmp / "novel.txt"
            make_novel(src, 3)
            book = tmp / "book"
            proc = run_chunk("--book", str(book), "--src", str(src), "--min-chars", "0")
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            before = (book / "chapters-batch" / "batch-01.txt").read_text(encoding="utf-8")
            # 全部短于 min-chars → 一章都不写，旧 chapters-batch 保持不变
            proc = run_chunk("--book", str(book), "--src", str(src), "--min-chars", "99999")
            self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
            after = (book / "chapters-batch" / "batch-01.txt").read_text(encoding="utf-8")
            self.assertEqual(before, after)

    def test_chunk_meta_unchanged_by_batch_texts(self):
        with tempfile.TemporaryDirectory() as tmp:
            book, _ = self.make_book(tmp, 3)
            meta = json.loads((book / "chunk-meta.json").read_text(encoding="utf-8"))
            self.assertNotIn("batch_texts", meta)
            self.assertEqual(meta["chapters_written"], 3)


class BatchPlanTest(unittest.TestCase):
    def test_default_plan_matches_legacy_formula(self):
        recs = [{"ch": i, "words": 100} for i in range(1, 26)]
        plan = plan_of({"chapters": recs})
        for i in range(1, 8):
            self.assertEqual(plan.range(i), batch_range(i))
            self.assertEqual(batch_range(i, {"chapters": recs}), batch_range(i))
        for ch in range(1, 30):
            self.assertEqual(plan.of_chapter(ch), batch_of_chapter(ch))
            self.assertEqual(batch_of_chapter(ch, {"chapters": recs}),
                             batch_of_chapter(ch))
        self.assertEqual(plan.batches[0], (1, 10, 1000))
        self.assertEqual(plan.batches[-1], (21, 25, 500))

    def test_missing_params_or_keys_use_defaults(self):
        recs = [{"ch": i, "words": 100} for i in range(1, 13)]
        for meta in ({"chapters": recs},
                     {"chapters": recs, "chunk_params": {}},
                     {"chapters": recs, "chunk_params": {"forced_mode": ""}},
                     {"chapters": recs,
                      "chunk_params": {"batch_chapters": 10, "batch_chars": 0}}):
            with self.subTest(meta=meta.get("chunk_params")):
                plan = plan_of(meta)
                self.assertEqual(plan.range(2), (11, 20))
                self.assertEqual(plan.of_chapter(11), 2)
                self.assertEqual(plan.batches, [(1, 10, 1000), (11, 12, 200)])
        empty = plan_of({})
        self.assertEqual(empty.batches, [])
        self.assertEqual(empty.range(1), (1, 10))
        self.assertEqual(empty.of_chapter(5), 1)
        # 只缺 batch_chars：章数上限仍生效
        plan = plan_of({"chapters": recs,
                        "chunk_params": {"batch_chapters": 5}})
        self.assertEqual(plan.of_chapter(6), 2)
        self.assertEqual(plan.batches, [(1, 5, 500), (6, 10, 500), (11, 12, 200)])

    def test_budget_20000_matches_issue_reporter_47_batches(self):
        recs = [{"ch": i, "words": 9280} for i in range(1, 95)]
        plan = build_plan(recs, 20000)
        self.assertEqual(len(plan.batches), 47)
        self.assertTrue(all(end - start + 1 == 2
                            for start, end, _ in plan.batches))
        self.assertEqual(plan.batches[0], (1, 2, 18560))
        self.assertEqual(plan.batches[-1], (93, 94, 18560))
        self.assertEqual(plan.range(1), (1, 2))
        self.assertEqual(plan.of_chapter(2), 1)
        self.assertEqual(plan.of_chapter(3), 2)

    def test_budget_30000_and_80000(self):
        recs = [{"ch": i, "words": 9280} for i in range(1, 95)]
        p30 = build_plan(recs, 30000)
        self.assertEqual(len(p30.batches), 32)
        self.assertEqual(p30.batches[0], (1, 3, 27840))
        self.assertEqual(p30.batches[-1], (94, 94, 9280))
        p80 = build_plan(recs, 80000)
        self.assertEqual(len(p80.batches), 12)
        self.assertEqual(max(end - start + 1 for start, end, _ in p80.batches), 8)
        self.assertEqual(p80.batches[-1], (89, 94, 55680))
        self.assertLessEqual(max(chars for _, _, chars in p80.batches),
                             BATCH_CHARS_WARN)

    def test_budget_with_chapter_cap(self):
        recs = [{"ch": i, "words": 1000} for i in range(1, 13)]
        plan = build_plan(recs, 20000, 5)
        self.assertEqual(plan.batches, [(1, 5, 5000), (6, 10, 5000), (11, 12, 2000)])

    def test_chapter_longer_than_budget_sits_alone(self):
        recs = [{"ch": 1, "words": 1000}, {"ch": 2, "words": 5000},
                {"ch": 3, "words": 1000}]
        plan = build_plan(recs, 2000)
        self.assertEqual(plan.batches, [(1, 1, 1000), (2, 2, 5000), (3, 3, 1000)])
        self.assertEqual(plan.of_chapter(2), 2)
        self.assertIsNone(plan.range(4))
        self.assertIsNone(plan.of_chapter(99))

    def test_budget_numbering_with_range_slice_and_default_formula(self):
        recs = [{"ch": i, "words": 1000} for i in range(4, 9)]
        budget = plan_of({"chapters": recs,
                          "chunk_params": {"batch_chars": 2000, "batch_chapters": 10}})
        self.assertEqual(budget.batches, [(4, 5, 2000), (6, 7, 2000), (8, 8, 1000)])
        self.assertEqual(budget.of_chapter(4), 1)
        self.assertEqual(budget.range(1), (4, 5))
        self.assertIsNone(budget.range(4))
        self.assertIsNone(budget.of_chapter(3))

        default = plan_of({"chapters": recs})
        self.assertEqual(default.of_chapter(4), 1)
        tail = plan_of({"chapters": [{"ch": i, "words": 1000}
                                     for i in range(50, 95)]})
        self.assertEqual(tail.of_chapter(50), 5)
        self.assertEqual(tail.range(5), (41, 50))
        self.assertEqual(tail.batches[0], (50, 50, 1000))


class ChunkBudgetCliTest(unittest.TestCase):
    def test_batch_chars_groups_whole_chapters_and_records_params(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            src = tmp / "novel.txt"
            make_novel_words(src, [1000] * 12)
            book = tmp / "book"
            proc = run_chunk("--book", str(book), "--src", str(src),
                             "--min-chars", "0", "--batch-chars", "2500")
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            files = sorted(p.name for p in (book / "chapters-batch").glob("*"))
            self.assertEqual(files, [f"batch-{i:02d}.txt" for i in range(1, 7)])
            b1 = (book / "chapters-batch" / "batch-01.txt").read_text(encoding="utf-8")
            self.assertIn("ch-0001", b1)
            self.assertIn("ch-0002", b1)
            self.assertNotIn("ch-0003", b1)
            meta = json.loads((book / "chunk-meta.json").read_text(encoding="utf-8"))
            self.assertEqual(meta["chunk_params"]["batch_chars"], 2500)
            self.assertEqual(meta["chunk_params"]["batch_chapters"], 10)
            self.assertIn("每批 ≤10 章且 ≤2,500 字合并，最大 2,000 字", proc.stdout)
            proc = run_chunk("--book", str(book), "--src", str(src),
                             "--min-chars", "0", "--batch-chars", "30000")
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            meta = json.loads((book / "chunk-meta.json").read_text(encoding="utf-8"))
            self.assertEqual(meta["chunk_params"]["batch_chars"], 30000)
            # 12 章 × 1,000 字：字数预算够一批，但默认每批 10 章上限仍然生效
            self.assertEqual(len(list((book / "chapters-batch").glob("*"))), 2)

    def test_batch_chapters_only_uses_chapter_formula(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            src = tmp / "novel.txt"
            make_novel_words(src, [1000] * 12)
            book = tmp / "book"
            proc = run_chunk("--book", str(book), "--src", str(src),
                             "--min-chars", "0", "--batch-chapters", "5")
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            files = sorted(p.name for p in (book / "chapters-batch").glob("*"))
            self.assertEqual(files, ["batch-01.txt", "batch-02.txt", "batch-03.txt"])
            b1 = (book / "chapters-batch" / "batch-01.txt").read_text(encoding="utf-8")
            b3 = (book / "chapters-batch" / "batch-03.txt").read_text(encoding="utf-8")
            self.assertIn("ch-0005", b1)
            self.assertNotIn("ch-0006", b1)
            self.assertIn("ch-0012", b3)
            meta = json.loads((book / "chunk-meta.json").read_text(encoding="utf-8"))
            self.assertEqual(meta["chunk_params"]["batch_chapters"], 5)
            self.assertEqual(meta["chunk_params"]["batch_chars"], 0)
            self.assertIn("每批 ≤5 章合并，最大 5,000 字", proc.stdout)

    def test_invalid_batch_args_exit_2(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            src = tmp / "novel.txt"
            make_novel_words(src, [1000] * 3)
            for extra in (("--batch-chapters", "0"), ("--batch-chapters", "-1"),
                          ("--batch-chars", "-1")):
                with self.subTest(extra=extra):
                    proc = run_chunk("--book", str(tmp / "book"), "--src", str(src),
                                     "--min-chars", "0", *extra)
                    self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)

    def test_rechunk_with_same_budget_keeps_prefix_stable(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            src = tmp / "novel.txt"
            make_novel_words(src, [1000] * 7)
            book = tmp / "book"
            args = ("--book", str(book), "--src", str(src), "--min-chars", "0",
                    "--batch-chars", "2500")
            self.assertEqual(run_chunk(*args).returncode, 0)
            before = {p.name: p.read_bytes()
                      for p in (book / "chapters-batch").glob("batch-0[1-3].txt")}
            self.assertEqual(len(before), 3)
            make_novel_words(src, [1000] * 10)
            self.assertEqual(run_chunk(*args).returncode, 0)
            for name, data in before.items():
                self.assertEqual((book / "chapters-batch" / name).read_bytes(), data)
            b4 = (book / "chapters-batch" / "batch-04.txt").read_text(encoding="utf-8")
            b5 = (book / "chapters-batch" / "batch-05.txt").read_text(encoding="utf-8")
            self.assertIn("ch-0007", b4)
            self.assertIn("ch-0008", b4)
            self.assertIn("ch-0009", b5)
            self.assertIn("ch-0010", b5)


class ChunkBatchWarningTest(unittest.TestCase):
    def test_long_chapter_book_default_warns_and_budget_mode_does_not(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            src = tmp / "novel.txt"
            lines = []
            for i in range(1, 95):
                lines.append(f"第{i}章 长章{i}")
                lines.append("甲" * 9280)
            src.write_text("\n".join(lines), encoding="utf-8")
            book = tmp / "book"
            proc = run_chunk("--book", str(book), "--src", str(src), "--min-chars", "0")
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            self.assertIn("⚠ 9 个批次超过 80,000 字", proc.stdout)
            self.assertIn("最大 92,800 字", proc.stdout)
            self.assertIn("--batch-chars", proc.stdout)
            self.assertEqual(len(list((book / "chapters-batch").glob("batch-*.txt"))), 10)

            proc_json = run_chunk("--book", str(book), "--src", str(src),
                                  "--min-chars", "0", "--json")
            data = json.loads(proc_json.stdout)
            self.assertEqual(data["batch_chars"], 0)
            self.assertEqual(data["max_batch_chars"], 92800)
            self.assertTrue(any("9 个批次超过 80,000 字" in w
                                for w in data["warnings"] or []))

            proc_budget = run_chunk("--book", str(book), "--src", str(src),
                                    "--min-chars", "0", "--batch-chars", "20000",
                                    "--json")
            data = json.loads(proc_budget.stdout)
            self.assertEqual(proc_budget.returncode, 0, proc_budget.stderr)
            self.assertEqual(data["batch_chars"], 20000)
            self.assertEqual(data["max_batch_chars"], 18560)
            self.assertIsNone(data.get("warnings"))
            self.assertEqual(
                len(list((book / "chapters-batch").glob("batch-*.txt"))), 47)

    def test_normal_book_has_no_warning(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            src = tmp / "novel.txt"
            make_novel_words(src, [1000] * 10)
            book = tmp / "book"
            proc = run_chunk("--book", str(book), "--src", str(src), "--min-chars", "0")
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            self.assertNotIn("超过 80,000", proc.stdout)
            self.assertNotIn("超过每批预算", proc.stdout)
            self.assertIn("每批 10 章合并", proc.stdout)
            data = json.loads(run_chunk("--book", str(book), "--src", str(src),
                                        "--min-chars", "0", "--json").stdout)
            self.assertEqual(data["batch_chars"], 0)
            self.assertEqual(data["max_batch_chars"], 10000)
            self.assertIsNone(data.get("warnings"))

    def test_single_chapter_longer_than_budget_warns(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            src = tmp / "novel.txt"
            make_novel_words(src, [500, 5000, 500])
            book = tmp / "book"
            data = json.loads(run_chunk("--book", str(book), "--src", str(src),
                                        "--min-chars", "0", "--batch-chars", "2000",
                                        "--json").stdout)
            self.assertEqual(data["batch_chars"], 2000)
            self.assertEqual(data["max_batch_chars"], 5000)
            self.assertEqual(len(data["warnings"]), 1)
            self.assertIn("ch 2 单章 5,000 字", data["warnings"][0])
            self.assertIn("超过每批预算 2,000", data["warnings"][0])
            self.assertIn("独占一批", data["warnings"][0])
            proc = run_chunk("--book", str(book), "--src", str(src),
                             "--min-chars", "0", "--batch-chars", "2000")
            self.assertIn("⚠ ch 2 单章 5,000 字", proc.stdout)


if __name__ == "__main__":
    unittest.main()
