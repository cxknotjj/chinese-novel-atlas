"""chunk.py 的 legado 式分章改造回归。

覆盖三类问题：
1. 卷间章号重新编号曾被「递增过滤」静默清章；
2. 标题变体（方括号 / 圆括号 / 长水印 / 廿 / 大写数字）曾整本 fallback；
3. 顺序号 / source_ch 契约：ch 连续、原文章号可追溯、重号不覆盖文件。
"""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CHUNK = ROOT / "scripts" / "chunk.py"
BODY = "这是本章的正文内容，字数足够长。" * 30
sys.path.insert(0, str(ROOT / "scripts"))
import _bootstrap  # noqa: E402,F401
import chunk as chunk_cli  # noqa: E402
from novel_atlas.chunking.write import CHUNK_PARAMS  # noqa: E402


def book(tmp, titles, min_chars="0", extra=()):
    """按给定标题序列造一本书，返回 (src, out)。"""
    src = Path(tmp) / "book.txt"
    lines = []
    for title in titles:
        lines.append(title)
        lines.append(BODY)
    src.write_text("\n".join(lines), encoding="utf-8")
    out = Path(tmp) / "out"
    proc = subprocess.run(
        [sys.executable, str(CHUNK), "--book", str(out), "--src", str(src),
         "--min-chars", min_chars, *extra],
        capture_output=True, text=True, encoding="utf-8",
    )
    return out, proc


def meta_of(out):
    return json.loads((out / "chunk-meta.json").read_text(encoding="utf-8"))


class LegadoChunkTest(unittest.TestCase):
    def test_volume_renumbering_keeps_all_chapters(self):
        """第九卷止于 4、第十卷从 3 重启：旧版递增过滤会丢掉后 2 章。"""
        with tempfile.TemporaryDirectory() as tmp:
            titles = [f"第{i}章 前卷{i}" for i in range(1, 5)] + \
                     [f"第十卷 新卷 第{i}章 后卷{i}" for i in range(3, 6)]
            out, proc = book(tmp, titles)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            meta = meta_of(out)
            self.assertEqual(meta["chapters_found"], 7)
            self.assertEqual(meta["chapters_written"], 7)
            titles_got = [c["title"] for c in meta["chapters"]]
            self.assertTrue(any("后卷3" in t for t in titles_got))
            self.assertTrue(any("后卷5" in t for t in titles_got))

    def test_sequential_ch_and_source_ch(self):
        """ch 是连续的 1..N；source_ch 保留原文章号供追溯。"""
        with tempfile.TemporaryDirectory() as tmp:
            titles = [f"第{i}章 章{i}" for i in range(1, 4)] + \
                     [f"第十卷 新卷 第{i}章 重启{i}" for i in range(2, 5)]
            out, _ = book(tmp, titles)
            meta = meta_of(out)
            self.assertEqual([c["ch"] for c in meta["chapters"]], [1, 2, 3, 4, 5, 6])
            self.assertEqual([c["source_ch"] for c in meta["chapters"]],
                             [1, 2, 3, 2, 3, 4])
            self.assertTrue(all((out / "chapters" / f"ch-{c['ch']:04d}.txt").exists()
                                for c in meta["chapters"]))
            self.assertTrue(meta["renumbered_chapters"])

    def test_bracket_and_watermark_titles(self):
        """【】/〈〉/（）包裹、长水印标题、廿式章号都要能识别。"""
        variants = [
            lambda i: f"【第{i}章】括号标题{i}",
            lambda i: f"〈第{i}章〉尖括号标题{i}",
            lambda i: f"（第{i}章）圆括号标题{i}",
            lambda i: f"第{i}章 水印标题{i}" + " 最新网址www.example.com免费阅读" * 5,
            lambda i: f"第廿{i}章 廿式标题{i}",
        ]
        for fmt in variants:
            with self.subTest(title=fmt(1)):
                with tempfile.TemporaryDirectory() as tmp:
                    out, proc = book(tmp, [fmt(i) for i in range(1, 6)])
                    self.assertEqual(proc.returncode, 0, proc.stderr)
                    meta = meta_of(out)
                    self.assertFalse(meta["used_fallback"],
                                     f"不应走兜底：{fmt(1)} / {meta['detected_mode']}")
                    self.assertEqual(meta["chapters_written"], 5)

    def test_missing_chapter_number_in_source(self):
        """原文缺号不应生成空洞：ch 连续，source_ch 跳过缺号。"""
        with tempfile.TemporaryDirectory() as tmp:
            titles = [f"第{i}章 章{i}" for i in (1, 2, 4, 5, 6)]
            out, _ = book(tmp, titles)
            meta = meta_of(out)
            self.assertEqual([c["ch"] for c in meta["chapters"]], [1, 2, 3, 4, 5])
            self.assertEqual([c["source_ch"] for c in meta["chapters"]],
                             [1, 2, 4, 5, 6])

    def test_body_sentences_are_not_chapter_titles(self):
        """正文里的「一场激斗。」「第二场便由…。」不能被当成节标题。"""
        with tempfile.TemporaryDirectory() as tmp:
            titles = [f"第{i}节 真标题{i}" for i in range(1, 6)]
            src = Path(tmp) / "book.txt"
            lines = []
            for i, t in enumerate(titles, 1):
                lines.extend([t, BODY])
                if i == 2:
                    lines.extend(["一场激斗展开，花酒行者迅速掌控场面，很快家老们全部瘫倒在地上。",
                                  BODY])
                    lines.extend(["第二场便由主角下场，鉴于主角是高阶战力，对手不敢托大。", BODY])
            src.write_text("\n".join(lines), encoding="utf-8")
            out = Path(tmp) / "out"
            subprocess.run(
                [sys.executable, str(CHUNK), "--book", str(out), "--src", str(src),
                 "--min-chars", "0", "--quiet"],
                capture_output=True, text=True, encoding="utf-8")
            meta = meta_of(out)
            self.assertEqual(meta["chapters_written"], 5)
            self.assertFalse(any("。" in c["title"] for c in meta["chapters"]))

    def test_candidates_still_present(self):
        """candidates 字段保留，便于诊断模式投票。"""
        with tempfile.TemporaryDirectory() as tmp:
            out, _ = book(tmp, [f"第{i}章 章{i}" for i in range(1, 5)])
            meta = meta_of(out)
            self.assertTrue(meta["candidates"])
            self.assertTrue(any(c["mode"].startswith("toc_") for c in meta["candidates"]))


class ChunkParamsTest(unittest.TestCase):
    """chunk-meta 记录分章输入参数，供扩章时复用同一口径。"""

    def test_defaults_are_recorded(self):
        """完全不传可选参数时，记录的应是脚本默认值（min_chars=300）。"""
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "book.txt"
            src.write_text("\n".join(f"第{i}章 章{i}\n{BODY}" for i in range(1, 4)),
                           encoding="utf-8")
            out = Path(tmp) / "out"
            proc = subprocess.run(
                [sys.executable, str(CHUNK), "--book", str(out), "--src", str(src)],
                capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertEqual(meta_of(out)["chunk_params"],
                             {"limit": 0, "range": "", "min_chars": 300, "forced_mode": "",
                              "batch_chapters": 10, "batch_chars": 0})

    def test_non_default_params_are_recorded(self):
        with tempfile.TemporaryDirectory() as tmp:
            titles = [f"第{i}章 章{i}" for i in range(1, 6)]
            # argparse 后值覆盖前值：helper 传的 --min-chars 0 被 extra 的 50 覆盖
            out, proc = book(tmp, titles,
                             extra=("--limit", "3", "--min-chars", "50",
                                    "--mode", "toc_cn_sep"))
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertEqual(meta_of(out)["chunk_params"],
                             {"limit": 3, "range": "", "min_chars": 50, "forced_mode": "toc_cn_sep",
                              "batch_chapters": 10, "batch_chars": 0})

    def test_range_is_recorded_for_reuse(self):
        with tempfile.TemporaryDirectory() as tmp:
            titles = [f"第{i}章 章{i}" for i in range(1, 6)]
            out, proc = book(tmp, titles, extra=("--range", "ch2-ch3"))
            self.assertEqual(proc.returncode, 0, proc.stderr)
            meta = meta_of(out)
            self.assertEqual(meta["chunk_params"]["range"], "ch2-ch3")
            self.assertEqual(meta["chunk_params"]["limit"], 0)
            self.assertEqual([c["ch"] for c in meta["chapters"]], [2, 3])

    def test_chunk_params_cover_result_affecting_args(self):
        """新增会改变切章结果的 CLI 参数却忘了记进 chunk_params，这里会红。"""
        parser = chunk_cli.build_parser()
        ignored = {"help", "book", "src", "quiet", "json"}
        args = {a.dest for a in parser._actions} - ignored
        spec = {attr for _, attr, _ in CHUNK_PARAMS}
        self.assertEqual(spec, args)

    def test_forced_mode_differs_from_detected_mode(self):
        """forced_mode 记输入，detected_mode 记结果，两者不能混。"""
        with tempfile.TemporaryDirectory() as tmp:
            out, proc = book(tmp, [f"第{i}章 章{i}" for i in range(1, 4)],
                             extra=("--mode", "toc_cn_sep"))
            self.assertEqual(proc.returncode, 0, proc.stderr)
            meta = meta_of(out)
            self.assertEqual(meta["chunk_params"]["forced_mode"], "toc_cn_sep")
            self.assertEqual(meta["detected_mode"], "toc_cn_sep")


if __name__ == "__main__":
    unittest.main()
