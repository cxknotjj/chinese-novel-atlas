"""批次原文合并：chunk 派生 chapters-batch/batch-NN.txt，供子 agent 一次 Read。

- 每批 10 章（batches.BATCH_CHAPTERS），按全书章号分组；与 catalog 窗口同一口径。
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
from novel_atlas.batches import (BATCH_CHAPTERS, batch_of_chapter,  # noqa: E402
                                 batch_range)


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


if __name__ == "__main__":
    unittest.main()
