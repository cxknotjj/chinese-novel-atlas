"""--json 契约：9 个脚本在 --json 下 stdout 必须是**一个合法 JSON**。

为什么要有这条测试：

这些脚本原本只打印给人看的对齐文本。上层（MCP / 其它程序）如果靠正则解析
文本，文案一改就静默失效。加 --json 之后有两条容易回退的地方：

1. 某个脚本忘了 add_json，`--json` 直接 unrecognized；
2. 某个脚本内部有 `print` 没被赶到 stderr，stdout 混进人读文字，
   上游拿到的就不是 JSON（merge 就是这样——进度打印在 merge_book 里）。
"""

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
from novel_atlas.store import write_atlas  # noqa: E402
SAMPLE = ROOT / "output" / "fictional"     # 仓库自带的样例书，随包分发


def run(script, *args):
    return subprocess.run([sys.executable, str(SCRIPTS / script), *args],
                          capture_output=True, text=True, encoding="utf-8")


def make_book(tmp: Path, chapters: int = 2) -> Path:
    """造一本最小可跑的书：atlas/ + chapters/，够 realms / mentions 用。"""
    book = tmp / "book"
    (book / "chapters").mkdir(parents=True)
    for i in range(1, chapters + 1):
        (book / "chapters" / f"ch-{i:04d}.txt").write_text(
            "甲站在山边小村口，望着远处的某宗。\n" * 20, encoding="utf-8")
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
    write_atlas(book, data)
    return book


def make_audit_book(tmp: Path) -> Path:
    """复制样例书的 atlas/ 与 anomalies.json。

    audit 的 mark / web-plan / web-report 会往书目录里写东西，直接在 SAMPLE 上跑
    会把复核记录和 review/ 留在仓库里，所以先复制一份到临时目录。
    """
    book = tmp / "audit-book"
    book.mkdir(parents=True)
    shutil.copytree(SAMPLE / "atlas", book / "atlas")
    (book / "anomalies.json").write_bytes((SAMPLE / "anomalies.json").read_bytes())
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

    def test_place_types(self):
        self.assert_envelope(run("place_types.py", "--book", str(SAMPLE), "check", "--json"),
                             "place_types")

    def test_realms_scan(self):
        with tempfile.TemporaryDirectory() as tmp:
            book = make_book(Path(tmp))
            self.assert_envelope(run("realms.py", "--book", str(book), "scan", "--json"), "realms")

    def test_mentions_scan(self):
        with tempfile.TemporaryDirectory() as tmp:
            book = make_book(Path(tmp))
            self.assert_envelope(run("mentions.py", "--book", str(book), "scan", "--json"),
                                 "mentions")

    def test_slices_json_works_on_either_side_of_the_subcommand(self):
        """`--json` 写在子命令前也要生效。

        subparser 各自注册的 `--json` 默认值会把主 parser 已设的 True 覆盖成
        False（argparse 的经典坑）。slices 曾因此静默丢掉 --json，输出变回
        JSONL；SKILL.md 又教用户「--book 写在子命令前」，两条叠起来就是
        「文档说给程序读，程序拿到一堆逐行对象」。
        """
        with tempfile.TemporaryDirectory() as tmp:
            book = make_book(Path(tmp))
            before = self.assert_envelope(
                run("slices.py", "--book", str(book), "--json", "list"), "slices list")
            after = self.assert_envelope(
                run("slices.py", "--book", str(book), "list", "--json"), "slices list")
            self.assertEqual(before["slices"], after["slices"])

            doc = self.assert_envelope(
                run("slices.py", "--book", str(book), "--json", "read", "entities",
                    "--limit", "1"), "slices read")
            self.assertIsInstance(doc["items"], list)
            self.assertEqual(doc["slice"], "entities")

    def test_seek_json_is_the_documented_exception(self):
        """seek --json 输出裸数组（SKILL.md 已写明这是唯一例外）。"""
        with tempfile.TemporaryDirectory() as tmp:
            book = make_book(Path(tmp))
            proc = run("seek.py", "--book", str(book), "--keyword", "根本不存在的词",
                       "--json")
            self.assertEqual(proc.returncode, 1)
            self.assertEqual(json.loads(proc.stdout), [])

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

    def test_audit_stats_default(self):
        """不带子命令时默认 stats，--json 也认。"""
        with tempfile.TemporaryDirectory() as tmp:
            doc = self.assert_envelope(
                run("audit.py", "--book", str(make_audit_book(Path(tmp))), "--json"),
                "audit stats")
            self.assertEqual(doc["total"], doc["unmarked"] + sum(doc["verdicts"].values()))

    def test_audit_list(self):
        with tempfile.TemporaryDirectory() as tmp:
            doc = self.assert_envelope(
                run("audit.py", "--book", str(make_audit_book(Path(tmp))),
                    "list", "--limit", "2", "--json"), "audit list")
            self.assertEqual(doc["total"], len(doc["items"]))
            self.assertLessEqual(doc["total"], 2)

    def test_audit_show(self):
        with tempfile.TemporaryDirectory() as tmp:
            book = make_audit_book(Path(tmp))
            rid = json.loads(run("audit.py", "--book", str(book),
                                 "list", "--limit", "1", "--json").stdout)["items"][0]["id"]
            doc = self.assert_envelope(
                run("audit.py", "--book", str(book), "show", "--id", rid, "--json"), "audit show")
            self.assertEqual(doc["anomaly"]["id"], rid)

    def test_audit_mark(self):
        """复核结果里的字段不能也叫 status —— 会盖掉外壳的 status。"""
        with tempfile.TemporaryDirectory() as tmp:
            book = make_audit_book(Path(tmp))
            rid = json.loads(run("audit.py", "--book", str(book),
                                 "list", "--limit", "1", "--json").stdout)["items"][0]["id"]
            doc = self.assert_envelope(
                run("audit.py", "--book", str(book), "mark", "--id", rid,
                    "--note", "测试", "--json"), "audit mark")
            self.assertEqual(doc["verdict"], "verified")
            self.assertEqual(doc["note"], "测试")

    def test_audit_web_plan(self):
        with tempfile.TemporaryDirectory() as tmp:
            doc = self.assert_envelope(
                run("audit.py", "--book", str(make_audit_book(Path(tmp))),
                    "web-plan", "--limit", "3", "--json"), "audit web-plan")
            self.assertLessEqual(doc["questions_total"], 3)
            self.assertEqual(doc["questions_total"], len(doc["questions"]))

    def test_audit_web_report(self):
        """可参考与被隔离的线索都要带出来，别只给一个计数。"""
        with tempfile.TemporaryDirectory() as tmp:
            book = make_audit_book(Path(tmp))
            (book / "review").mkdir()
            target = json.loads((book / "atlas" / "entities.json").read_text(encoding="utf-8"))[0]["id"]
            leads = {"version": "1.0", "leads": [
                {"id": "wl_001", "field": "aliases", "target_id": target,
                 "claim": "外部说法", "confidence": "low", "spoiler_risk": "none",
                 "sources": [{"url": "https://example.com/a", "retrieved_at": "2026-12-01"}]},
                {"id": "wl_002", "field": "aliases", "target_id": target,
                 "claim": "剧透", "spoiler_risk": "high",
                 "sources": [{"url": "https://example.com/b", "retrieved_at": "2026-12-01"}]}]}
            (book / "review" / "web-leads.json").write_text(
                json.dumps(leads, ensure_ascii=False), encoding="utf-8")
            doc = self.assert_envelope(
                run("audit.py", "--book", str(book), "web-report", "--json"), "audit web-report")
            self.assertEqual((doc["accepted"], doc["rejected"]), (1, 1))
            self.assertEqual(doc["blocked"][0]["id"], "wl_002")

    def test_every_highfreq_script_registers_json(self):
        """高频脚本都必须认 --json，且写在 help 里。"""
        for script in ("chunk.py", "catalog.py", "lint_batch.py", "merge.py", "realms.py",
                       "mentions.py", "place_levels.py", "validate.py", "build.py",
                       "audit.py", "failures.py", "seek.py", "slices.py"):
            proc = run(script, "--help")
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertIn("--json", proc.stdout, f"{script} 的 help 里没有 --json")


if __name__ == "__main__":
    unittest.main()
