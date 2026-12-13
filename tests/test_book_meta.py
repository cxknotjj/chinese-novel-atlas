"""书身份 meta.json：标注参数只传一次，重跑不被重置。

背景：1.4.0 之前 `--genre` / `--platform` / `--status` 是「一次性的」——
第二次 merge（补完 realms.json 后重跑）忘了带，`meta.genre` 就被静默改成
「未标注」、`platform` 变空，而且不报错。这比报错危险，所以挪进 meta.json。

锁四件事：
1. 第一次 merge 传的标注写进 meta.json 和 atlas/meta.json；
2. 第二次 merge 不传任何标注，值保持不变（不再被默认值冲掉）；
3. 命令行显式传值可以覆盖，并同步写回 meta.json；
4. 旧的模式开关已删除，传了必须报错（不让「写了没生效」悄悄发生）。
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

from novel_atlas.book import resolve_profile, write_meta  # noqa: E402
from novel_atlas.sources import parse_blurb, parse_front_matter  # noqa: E402
from novel_atlas.store import write_atlas  # noqa: E402


def _book(tmp) -> Path:
    root = Path(tmp) / "book"
    (root / "out").mkdir(parents=True)
    (root / "chapters").mkdir()
    chapters = [{"ch": i, "words": 500} for i in range(1, 6)]
    for c in chapters:                     # lint 会核对章节文件是否存在
        (root / "chapters" / f"ch-{c['ch']:04d}.txt").write_text(
            "青云山的雾很重。" * 50, encoding="utf-8")
    (root / "chunk-meta.json").write_text(json.dumps({
        "source": "青云签到三十年.txt",
        "chapters": chapters,
        "chapters_found": 5,
        "total_chars": 2500,
    }, ensure_ascii=False), encoding="utf-8")
    (root / "out" / "batch-01.json").write_text(json.dumps({
        "entities": [],
        "chapters": [{"ch": i, "summary": "测试摘要", "words": 500} for i in range(1, 6)],
    }, ensure_ascii=False), encoding="utf-8")
    return root


def _merge(book: Path, *extra: str):
    return subprocess.run(
        [sys.executable, str(SCRIPTS / "merge.py"), "--book", str(book), *extra],
        capture_output=True, text=True, encoding="utf-8")


def _data_meta(book: Path) -> dict:
    return json.loads((book / "atlas" / "meta.json").read_text(encoding="utf-8"))


def _saved(book: Path) -> dict:
    return json.loads((book / "meta.json").read_text(encoding="utf-8"))


class MergeProfileTest(unittest.TestCase):
    def test_first_merge_persists_profile(self):
        with tempfile.TemporaryDirectory() as tmp:
            book = _book(tmp)
            r = _merge(book, "--genre", "仙侠", "--platform", "起点", "--status", "连载中")
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

            meta = _data_meta(book)
            self.assertEqual(meta["genre"], "仙侠")
            self.assertEqual(meta["platform"], "起点")
            self.assertEqual(meta["status"], "连载中")

            saved = _saved(book)
            self.assertEqual(saved["genre"], "仙侠")
            self.assertEqual(saved["platform"], "起点")
            self.assertEqual(saved["status"], "连载中")
            self.assertEqual(saved["title"], "青云签到三十年", "书名应从源文件名补齐")

    def test_second_merge_keeps_profile_without_flags(self):
        with tempfile.TemporaryDirectory() as tmp:
            book = _book(tmp)
            self.assertEqual(_merge(book, "--genre", "仙侠", "--platform", "起点",
                                    "--status", "连载中").returncode, 0)
            r = _merge(book)          # 重跑：一个标注都不带
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

            meta = _data_meta(book)
            self.assertEqual(meta["genre"], "仙侠", "重跑不该把题材重置成未标注")
            self.assertEqual(meta["platform"], "起点")
            self.assertEqual(meta["status"], "连载中")
            self.assertIn("来自 meta.json", r.stdout)

    def test_cli_overrides_and_writes_back(self):
        with tempfile.TemporaryDirectory() as tmp:
            book = _book(tmp)
            _merge(book, "--genre", "仙侠")
            r = _merge(book, "--genre", "玄幻")
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertEqual(_data_meta(book)["genre"], "玄幻")
            self.assertEqual(_saved(book)["genre"], "玄幻", "命令行覆盖也要落盘")

    def test_missing_meta_json_still_works(self):
        """老书目录没有 meta.json，行为退回 1.4.0 的默认值。"""
        with tempfile.TemporaryDirectory() as tmp:
            book = _book(tmp)
            r = _merge(book)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            meta = _data_meta(book)
            self.assertEqual(meta["genre"], "未标注")
            self.assertEqual(meta["status"], "完结")
            self.assertTrue((book / "meta.json").is_file(), "首次 merge 应顺手建 meta.json")


class BlurbTest(unittest.TestCase):
    def test_parse_blurb_stops_at_next_section(self):
        with tempfile.TemporaryDirectory() as tmp:
            book = Path(tmp)
            (book / "front-matter.txt").write_text(
                "书名：测试书\n作者：某人\n\n内容简介：\n"
                "　　第一句简介。\n　　第二句简介。\n\n"
                "整理说明：\n　　这不是简介。\n",
                encoding="utf-8")
            self.assertEqual(parse_blurb(book), "第一句简介。第二句简介。")

    def test_merge_prefers_meta_blurb_over_front_matter(self):
        with tempfile.TemporaryDirectory() as tmp:
            book = _book(tmp)
            (book / "front-matter.txt").write_text(
                "书名：青云签到三十年\n作者：某人\n\n内容简介：\n　　书名页简介。\n",
                encoding="utf-8")
            write_meta(book, {"blurb": "人工指定的简介"})
            r = _merge(book)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertEqual(_data_meta(book)["blurb"], "人工指定的简介")


class ResolveProfileTest(unittest.TestCase):
    def test_precedence_cli_then_meta_then_default(self):
        with tempfile.TemporaryDirectory() as tmp:
            book = Path(tmp)
            write_meta(book, {"genre": "仙侠", "platform": "起点"})
            values, origins = resolve_profile(
                book, {"genre": "玄幻", "platform": "", "status": ""})
            self.assertEqual(values["genre"], "玄幻")
            self.assertEqual(origins["genre"], "cli")
            self.assertEqual(values["platform"], "起点")
            self.assertEqual(origins["platform"], "meta")
            self.assertEqual(values["status"], "完结")
            self.assertEqual(origins["status"], "default")

    def test_title_equal_to_source_stem_falls_back_to_front_matter(self):
        """书名等于源文件名时视为没填：那是从文件名抄的代号，不是书名。

        真实事故：源文件叫 gzr_normalized.txt，页面上就出现了「gzr_normalized」，
        而正文前的书名页写着「书名：蛊真人」。
        """
        with tempfile.TemporaryDirectory() as tmp:
            book = Path(tmp)
            (book / "front-matter.txt").write_text(
                "书名：蛊真人\n作者：某人\n\n内容简介：\n　　正文\n", encoding="utf-8")
            write_meta(book, {"source_file": "gzr_normalized.txt",
                              "title": "gzr_normalized"})
            values, _ = resolve_profile(book, {})
            self.assertEqual(values["title"], "", "应回落到书名页，而不是用文件名")
            self.assertEqual(parse_front_matter(book), ("蛊真人", "某人"))

    def test_title_kept_when_not_derived_from_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            book = Path(tmp)
            write_meta(book, {"source_file": "x.txt", "title": "某某传"})
            values, origins = resolve_profile(book, {})
            self.assertEqual(values["title"], "某某传")
            self.assertEqual(origins["title"], "meta")

    def test_write_meta_does_not_blank_existing(self):
        with tempfile.TemporaryDirectory() as tmp:
            book = Path(tmp)
            write_meta(book, {"genre": "仙侠", "platform": "起点"})
            write_meta(book, {"genre": "", "platform": "番茄"})
            saved = _saved(book)
            self.assertEqual(saved["genre"], "仙侠", "空值不该覆盖已有值")
            self.assertEqual(saved["platform"], "番茄")

    def test_book_must_be_dir(self):
        r = subprocess.run(
            [sys.executable, str(SCRIPTS / "place_levels.py"), "--book", __file__, "check"],
            capture_output=True, text=True, encoding="utf-8")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("要传书目录", r.stdout + r.stderr)


class ModeSubcommandTest(unittest.TestCase):
    """1.5.0 起模式是子命令；旧 flag 必须报错，而不是被静默忽略。"""

    CASES = [
        ("place_levels.py", "--check"),
        ("place_levels.py", "--write"),
        ("realms.py", "--write"),
        ("mentions.py", "--apply"),
        ("mentions.py", "--check-places"),
        ("mentions.py", "--report"),
    ]

    def test_old_flags_are_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            for script, flag in self.CASES:
                with self.subTest(script=script, flag=flag):
                    r = subprocess.run(
                        [sys.executable, str(SCRIPTS / script), "--book", tmp, flag],
                        capture_output=True, text=True, encoding="utf-8")
                    self.assertEqual(r.returncode, 2, f"{script} {flag} 应报错")

    def test_default_mode_is_read_only(self):
        """不带子命令时 place_levels 默认 check，有定不了级的地点就退出码 1。"""
        with tempfile.TemporaryDirectory() as tmp:
            book = Path(tmp)
            write_atlas(book, {
                "meta": {"title": "t"},
                "places": [{"id": "p_x", "name": "某地", "parent": "p_ghost"}],
            })
            r = subprocess.run(
                [sys.executable, str(SCRIPTS / "place_levels.py"), "--book", str(book)],
                capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
            saved = json.loads((book / "atlas" / "places.json").read_text(encoding="utf-8"))
            self.assertNotIn("level", saved[0], "默认模式不能写盘")


if __name__ == "__main__":
    unittest.main()
