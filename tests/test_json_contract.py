"""--json 契约：8 个高频脚本在 --json 下 stdout 必须是**一个合法 JSON**。

为什么要有这条测试：

这些脚本原本只打印给人看的对齐文本。上层（MCP / 其它程序）如果靠正则解析
文本，文案一改就静默失效。加 --json 之后有两条容易回退的地方：

1. 某个脚本忘了 add_json，`--json` 直接 unrecognized；
2. 某个脚本内部有 `print` 没被赶到 stderr，stdout 混进人读文字，
   上游拿到的就不是 JSON（merge 就是这样——进度打印在 merge_book 里）。
"""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"
SAMPLE = ROOT / "output" / "fictional"     # 仓库自带的样例书，随包分发


def run(script, *args):
    return subprocess.run([sys.executable, str(SCRIPTS / script), *args],
                          capture_output=True, text=True, encoding="utf-8")


def make_book(tmp: Path, chapters: int = 2) -> Path:
    """造一本最小可跑的书：data.json + chapters/，够 realms / mentions 用。"""
    book = tmp / "book"
    (book / "chapters").mkdir(parents=True)
    for i in range(1, chapters + 1):
        (book / "chapters" / f"ch-{i:04d}.txt").write_text(
            "韩立站在山边小村口，望着远处的七玄门。\n" * 20, encoding="utf-8")
    data = {
        "meta": {"schema_version": "2.0", "title": "测试书", "author": "某人",
                 "genre": "仙侠", "chars": 1000,
                 "chapters": chapters, "analyzed_at": "2026-01-01T00:00:00Z",
                 "model": "test",
                 "coverage": {"chapters_done": chapters, "chapters_skipped": 0}},
        "volumes": [], "realms": [], "entities": [], "relations": [],
        "chapters": [{"ch": i, "summary": "测试"} for i in range(1, chapters + 1)],
        "foreshadows": [], "knowledge": [], "places": [], "concepts": [],
    }
    (book / "data.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return book


class JsonContract(unittest.TestCase):
    def assert_envelope(self, proc, command_prefix):
        self.assertIn(proc.returncode, (0, 1),
                      f"{command_prefix} 退出码异常 {proc.returncode}：{proc.stderr[-400:]}")
        try:
            doc = json.loads(proc.stdout)
        except json.JSONDecodeError:
            self.fail(f"{command_prefix} 的 stdout 不是纯 JSON（混进了人读输出）：\n{proc.stdout[:500]}")
        for key in ("ok", "status", "command", "book"):
            self.assertIn(key, doc, f"{command_prefix} 缺外壳键 {key}")
        self.assertTrue(doc["command"].startswith(command_prefix))
        self.assertEqual(doc["ok"], proc.returncode == 0)
        self.assertEqual(doc["status"], "ok" if doc["ok"] else "needs_attention")
        return doc

    def test_validate(self):
        self.assert_envelope(run("validate.py", "--book", str(SAMPLE), "--json"), "validate")

    def test_place_levels(self):
        self.assert_envelope(run("place_levels.py", "--book", str(SAMPLE), "check", "--json"),
                             "place_levels")

    def test_realms_scan(self):
        with tempfile.TemporaryDirectory() as tmp:
            book = make_book(Path(tmp))
            self.assert_envelope(run("realms.py", "--book", str(book), "scan", "--json"), "realms")

    def test_mentions_scan(self):
        with tempfile.TemporaryDirectory() as tmp:
            book = make_book(Path(tmp))
            self.assert_envelope(run("mentions.py", "--book", str(book), "scan", "--json"),
                                 "mentions")

    def test_build(self):
        with tempfile.TemporaryDirectory() as tmp:
            doc = self.assert_envelope(
                run("build.py", "--book", str(SAMPLE), "--out", tmp, "--json"), "build")
            self.assertTrue(Path(doc["output"]).is_file())

    def test_chunk(self):
        """契约测试只看外壳与合法 JSON；章数识别由 chunk 自己的测试负责。"""
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            src = tmp / "novel.txt"
            src.write_text(
                "第一章 山边小村\n" + "正文内容。" * 80 +
                "\n第二章 少年心事\n" + "正文内容。" * 80 + "\n", encoding="utf-8")
            doc = self.assert_envelope(
                run("chunk.py", "--book", str(tmp / "book"), "--src", str(src),
                    "--min-chars", "0", "--json"), "chunk")
            self.assertIn("chapters", doc)
            self.assertEqual(doc["chapters_written"], len(doc["chapters"]))

    def test_every_highfreq_script_registers_json(self):
        """8 个高频脚本都必须认 --json，且写在 help 里。"""
        for script in ("chunk.py", "lint_batch.py", "merge.py", "realms.py",
                       "mentions.py", "place_levels.py", "validate.py", "build.py"):
            proc = run(script, "--help")
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertIn("--json", proc.stdout, f"{script} 的 help 里没有 --json")


if __name__ == "__main__":
    unittest.main()
