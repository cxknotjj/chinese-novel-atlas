"""chunk 丢短章时必须能指出是哪几章。

1.8.1 之前只有一行「写出章节 N（跳过 M 个过短章）」，M 不为 0 也容易被忽略：
`chapters_found` 与 `chapters_written` 对不上时，没人知道丢的是哪一章、丢的
是不是关键章。现在章号同时出现在终端、`chunk-meta.json` 和 `--json` 里。

零章节是整体失败：一章都没写出时退出码必须是 1，不能把「什么都没生成」
当成成功交给下游。
"""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"

LONG = "这是一段正文。" * 120       # 840 字，远高于默认 300


def run(*args):
    return subprocess.run([sys.executable, str(SCRIPTS / "chunk.py"), *args],
                          capture_output=True, text=True, encoding="utf-8")


def make_book(path, short=(2, 4), count=5):
    """造一本 count 章的书，`short` 里的章只有一句话。"""
    lines = []
    for i in range(1, count + 1):
        lines.append(f"第{i}章 测试章{i}")
        lines.append("很短的一章。" if i in short else LONG)
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


class DroppedChaptersTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.src = make_book(self.dir / "book.txt")
        self.book = self.dir / "output" / "测试"

    def tearDown(self):
        self.tmp.cleanup()

    def test_terminal_lists_dropped_chapter_numbers(self):
        proc = run("--book", str(self.book), "--src", str(self.src))
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("2 章不足", proc.stdout)
        self.assertIn("ch2", proc.stdout)
        self.assertIn("ch4", proc.stdout)
        self.assertIn("--min-chars 0", proc.stdout)

    def test_meta_records_dropped_chapters(self):
        run("--book", str(self.book), "--src", str(self.src))
        meta = json.loads((self.book / "chunk-meta.json").read_text(encoding="utf-8"))
        self.assertEqual(meta["chapters_found"], 5)
        self.assertEqual(meta["chapters_written"], 3)
        self.assertEqual(meta["chapters_skipped"], 2)
        self.assertEqual([d["ch"] for d in meta["skipped_chapters"]], [2, 4])
        self.assertTrue(all(d["words"] < 300 for d in meta["skipped_chapters"]))

    def test_json_output_carries_list_and_warning(self):
        proc = run("--book", str(self.book), "--src", str(self.src), "--json")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        data = json.loads(proc.stdout)
        self.assertTrue(data["ok"])
        self.assertEqual([d["ch"] for d in data["skipped_chapters"]], [2, 4])
        self.assertEqual(len(data["warnings"]), 1)
        self.assertIn("min-chars", data["warnings"][0])
        # 部分丢章不是故障：退出码 0，status 仍是 ok
        self.assertEqual(data["status"], "ok")

    def test_quiet_mode_still_warns_on_stderr(self):
        proc = run("--book", str(self.book), "--src", str(self.src), "--quiet")
        self.assertEqual(proc.returncode, 0)
        self.assertIn("2 章", proc.stderr)
        self.assertIn("skipped_chapters", proc.stderr)

    def test_no_warning_when_nothing_dropped(self):
        src = make_book(self.dir / "full.txt", short=())
        proc = run("--book", str(self.dir / "output" / "full"), "--src", str(src))
        self.assertEqual(proc.returncode, 0)
        self.assertNotIn("不足 --min-chars", proc.stdout)
        self.assertNotIn("⚠", proc.stdout)

    def test_min_chars_zero_keeps_everything(self):
        proc = run("--book", str(self.book), "--src", str(self.src), "--min-chars", "0")
        self.assertEqual(proc.returncode, 0)
        meta = json.loads((self.book / "chunk-meta.json").read_text(encoding="utf-8"))
        self.assertEqual(meta["chapters_written"], 5)
        self.assertEqual(meta["skipped_chapters"], [])

    def test_zero_written_exits_nonzero(self):
        src = make_book(self.dir / "all-short.txt", short=(1, 2, 3, 4, 5))
        proc = run("--book", str(self.dir / "output" / "零章"),
                   "--src", str(src))
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        self.assertIn("没有写出任何章节", proc.stdout)

    def test_zero_written_json_exits_nonzero(self):
        src = make_book(self.dir / "all-short-json.txt", short=(1, 2, 3, 4, 5))
        proc = run("--book", str(self.dir / "output" / "零章-json"),
                   "--src", str(src), "--json")
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        data = json.loads(proc.stdout)
        self.assertFalse(data["ok"])
        self.assertEqual(data["status"], "needs_attention")
        self.assertEqual(data["chapters_written"], 0)


if __name__ == "__main__":
    unittest.main()
