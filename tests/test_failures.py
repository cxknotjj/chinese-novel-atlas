"""失败样本台账与 confidence 的回归测试。

失败台账的价值在于「可统计」：一次失败落一条，同一份内容重跑能区分出来，
统计按错误码给出「记录数 / 不同问题数」。这些数字一旦算错，后面拿它做取舍
就是错的，所以这里逐条钉死。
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

from novel_atlas.book import CONFIDENCE_OF, CONFIDENCE_RANK  # noqa: E402
from novel_atlas.merge.foreshadows import merge_foreshadows  # noqa: E402
from novel_atlas.merge.relations import merge_relations  # noqa: E402
from novel_atlas.refs import EntityIndex  # noqa: E402
from novel_atlas.store import write_atlas  # noqa: E402


def run(script, *args):
    return subprocess.run([sys.executable, str(SCRIPTS / script), *args],
                          capture_output=True, text=True, encoding="utf-8")


def batch(coord="ch1:p2", quote="甲和乙见面。"):
    return {
        "entities": [{"id": "e_a", "name": "甲", "type": "character"},
                     {"id": "e_b", "name": "乙", "type": "character"}],
        "relations": [{"s": "e_a", "t": "e_b", "type": "social",
                       "evidence": [{"coordinate": coord, "quote": quote}]}],
        "chapters": [], "foreshadows": [],
    }


class FailureLogTest(unittest.TestCase):
    def make_book(self, tmp, content=None):
        root = Path(tmp)
        (root / "chapters").mkdir()
        (root / "chapters" / "ch-0001.txt").write_text(
            "第1章 起\n甲和乙见面。", encoding="utf-8")
        (root / "out").mkdir()
        (root / "out" / "batch-01.json").write_text(
            json.dumps(content or batch(), ensure_ascii=False), encoding="utf-8")
        (root / "chunk-meta.json").write_text(
            json.dumps({"chapters_found": 1, "chapters": [{"ch": 1, "words": 8}]},
                       ensure_ascii=False), encoding="utf-8")
        return root

    def read_log(self, root):
        p = root / "out" / "failures.jsonl"
        if not p.exists():
            return []
        return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]

    def test_pass_writes_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self.make_book(tmp)
            proc = run("lint_batch.py", "--book", str(root), "--batch", "batch-01")
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            self.assertEqual(self.read_log(root), [])

    def test_failure_records_code_and_attempt(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self.make_book(tmp, batch(coord="ch420:23"))
            proc = run("lint_batch.py", "--book", str(root), "--batch", "batch-01")
            self.assertEqual(proc.returncode, 1)
            self.assertIn("failures.jsonl", proc.stdout)

            rows = self.read_log(root)
            self.assertEqual(len(rows), 1)
            row = rows[0]
            self.assertEqual(row["batch"], "batch-01")
            self.assertEqual(row["attempt"], 1)
            self.assertEqual(len(row["sha"]), 8)
            self.assertEqual([e["code"] for e in row["errors"]], ["evidence_coord_format"])
            # 坐标写错时 ch420 是 agent 声称的章号，不该当成真章号记下来
            self.assertIsNone(row["errors"][0]["chapter"])

    def test_same_content_twice_raises_attempt(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self.make_book(tmp, batch(coord="ch420:23"))
            run("lint_batch.py", "--book", str(root), "--batch", "batch-01")
            run("lint_batch.py", "--book", str(root), "--batch", "batch-01")
            rows = self.read_log(root)
            self.assertEqual([r["attempt"] for r in rows], [1, 2])
            self.assertEqual([r["runs"] for r in rows], [1, 2])

    def test_changed_content_resets_attempt(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self.make_book(tmp, batch(coord="ch420:23"))
            run("lint_batch.py", "--book", str(root), "--batch", "batch-01")
            # 改错了地方，仍然失败：内容变了，attempt 归 1，runs 继续累加
            (root / "out" / "batch-01.json").write_text(
                json.dumps(batch(quote="  "), ensure_ascii=False), encoding="utf-8")
            proc = run("lint_batch.py", "--book", str(root), "--batch", "batch-01")
            self.assertEqual(proc.returncode, 1)
            rows = self.read_log(root)
            self.assertEqual([r["attempt"] for r in rows], [1, 1])
            self.assertEqual([r["runs"] for r in rows], [1, 2])
            self.assertEqual(rows[-1]["errors"][0]["code"], "evidence_quote_empty")

    def test_no_log_skips_writing(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self.make_book(tmp, batch(coord="ch420:23"))
            proc = run("lint_batch.py", "--book", str(root), "--batch", "batch-01", "--no-log")
            self.assertEqual(proc.returncode, 1)
            self.assertEqual(self.read_log(root), [])

    def test_all_logs_only_failing_batches(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self.make_book(tmp)
            (root / "out" / "batch-02.json").write_text(
                json.dumps(batch(coord="ch420:23"), ensure_ascii=False), encoding="utf-8")
            run("lint_batch.py", "--book", str(root), "--all")
            rows = self.read_log(root)
            self.assertEqual([r["batch"] for r in rows], ["batch-02"])

    def test_warnings_are_not_counted_as_errors(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self.make_book(tmp, batch(quote="原文里没有的话"))
            proc = run("lint_batch.py", "--book", str(root), "--batch", "batch-01")
            # quote 找不到只是 warning，不产生失败记录
            self.assertEqual(proc.returncode, 0, proc.stdout)
            self.assertEqual(self.read_log(root), [])


class FailuresReportTest(unittest.TestCase):
    def make_log(self, tmp):
        root = Path(tmp)
        (root / "out").mkdir()
        rows = [
            {"schema": 1, "ts": "2026-12-02T10:00:00+08:00", "batch": "batch-01",
             "sha": "aaaaaaaa", "runs": 1, "attempt": 1,
             "errors": [{"code": "evidence_coord_format", "level": "error",
                         "message": "坐标 'ch420:23' 不是 chN / chN:pM", "chapter": None}],
             "warnings": []},
            {"schema": 1, "ts": "2026-12-02T10:05:00+08:00", "batch": "batch-01",
             "sha": "aaaaaaaa", "runs": 2, "attempt": 2,
             "errors": [{"code": "evidence_coord_format", "level": "error",
                         "message": "坐标 'ch420:23' 不是 chN / chN:pM", "chapter": None}],
             "warnings": []},
        ]
        (root / "out" / "failures.jsonl").write_text(
            "\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n",
            encoding="utf-8")
        # 低置信标注在 atlas 里（纯 atlas 形态，没有 data.json）
        write_atlas(root, {
            "relations": [{"s": "e_a", "t": "e_b", "confidence": "low"},
                          {"s": "e_a", "t": "e_c"}],
            "foreshadows": [{"id": "f_1", "content": "旧信", "confidence": "low"},
                            {"id": "f_2", "content": "玉佩"}],
        })
        return root

    def test_stats_separates_records_from_problems(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self.make_log(tmp)
            proc = run("failures.py", "--book", str(root), "stats")
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertIn("失败运行 2 次", proc.stdout)
            self.assertIn("错误记录 2 条", proc.stdout)
            self.assertIn("不同问题 1 个", proc.stdout)
            self.assertIn("同一份内容被重复拒绝 1 次", proc.stdout)
            self.assertIn("关系 low 1 条 · 未标注 1 条", proc.stdout)

    def test_hints_lists_recurring_codes_with_notes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self.make_log(tmp)
            proc = run("failures.py", "--book", str(root), "hints")
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertIn("前面批次 lint 犯过的错", proc.stdout)
            self.assertIn("evidence_coord_format ×2（1 个批次）", proc.stdout)
            self.assertIn("坐标不是 chN / chN:pM", proc.stdout)

    def test_hints_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self.make_log(tmp)
            proc = run("failures.py", "--book", str(root), "hints", "--json")
            self.assertEqual(proc.returncode, 0, proc.stderr)
            doc = json.loads(proc.stdout[proc.stdout.index("{"):])
            self.assertEqual(doc["count"], 1)
            self.assertEqual(doc["hints"][0]["code"], "evidence_coord_format")
            self.assertEqual(doc["hints"][0]["count"], 2)
            self.assertEqual(doc["hints"][0]["batches"], 1)
            self.assertTrue(doc["hints"][0]["note"])

    def test_hints_without_log(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "out").mkdir()
            proc = run("failures.py", "--book", str(root), "hints")
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertIn("还没有失败记录", proc.stdout)

    def test_stats_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self.make_log(tmp)
            doc = json.loads(run("failures.py", "--book", str(root), "stats", "--json").stdout)
            self.assertEqual(doc["runs"], 2)
            self.assertEqual(doc["errors"], 2)
            self.assertEqual(doc["distinct_errors"], 1)
            self.assertEqual(doc["by_code"][0]["count"], 2)
            self.assertEqual(doc["by_code"][0]["distinct"], 1)
            self.assertEqual(doc["low_confidence"]["relations"]["low"], ["e_a→e_b"])
            self.assertEqual(doc["low_confidence"]["relations"]["unmarked"], 1)
            self.assertEqual(doc["low_confidence"]["foreshadows"]["low"], ["f_1：旧信"])
            self.assertEqual(doc["low_confidence"]["foreshadows"]["unmarked"], 1)
            self.assertFalse((root / "data.json").exists(), "低置信统计不该依赖 data.json")

    def test_export_groups_by_code(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self.make_log(tmp)
            out = root / "out" / "failures.md"
            proc = run("failures.py", "--book", str(root), "export")
            self.assertEqual(proc.returncode, 0, proc.stderr)
            text = out.read_text(encoding="utf-8")
            self.assertIn("## `evidence_coord_format`", text)
            self.assertIn("去重后 1 个不同问题", text)

    def test_empty_log_is_not_an_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "out").mkdir()
            proc = run("failures.py", "--book", str(root), "stats")
            self.assertEqual(proc.returncode, 0)
            self.assertIn("还没有失败记录", proc.stdout)


class ConfidenceMergeTest(unittest.TestCase):
    def test_invalid_enum_is_lint_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "out").mkdir()
            bad = batch()
            bad["relations"][0]["confidence"] = "HIGH"
            (root / "out" / "batch-01.json").write_text(
                json.dumps(bad, ensure_ascii=False), encoding="utf-8")
            proc = run("lint_batch.py", "--book", str(root), "--batch", "batch-01")
            self.assertEqual(proc.returncode, 1)
            self.assertIn("confidence 越界", proc.stdout)

    def test_relation_takes_worst_confidence(self):
        batches = [("b1", {"relations": [
            {"s": "e_a", "t": "e_b", "type": "social", "weight": 0.9,
             "confidence": "high"}]}),
            ("b2", {"relations": [
                {"s": "e_a", "t": "e_b", "type": "social", "weight": 0.5,
                 "confidence": "low"}]})]
        got = merge_relations(batches, EntityIndex())
        self.assertEqual(len(got), 1)
        self.assertEqual(got[0]["confidence"], "low")
        # weight 仍按原规则取最大，confidence 不参与
        self.assertEqual(got[0]["weight"], 0.9)

    def test_relation_without_confidence_stays_unmarked(self):
        got = merge_relations([("b1", {"relations": [
            {"s": "e_a", "t": "e_b", "type": "social"}]})], EntityIndex())
        self.assertNotIn("confidence", got[0])

    def test_foreshadow_takes_worst_confidence(self):
        a = {"id": "f_a", "content": "木牌被陌生人打听", "confidence": "high"}
        b = {"id": "f_a", "content": "木牌被陌生人打听", "confidence": "low"}
        got = merge_foreshadows([("b1", {"foreshadows": [a]}),
                                 ("b2", {"foreshadows": [b]})])
        self.assertEqual(len(got), 1)
        self.assertEqual(got[0]["confidence"], "low")

    def test_rank_table_is_consistent(self):
        self.assertEqual(set(CONFIDENCE_RANK), {"high", "medium", "low"})
        for name, rank in CONFIDENCE_RANK.items():
            self.assertEqual(CONFIDENCE_OF[rank], name)


if __name__ == "__main__":
    unittest.main()
