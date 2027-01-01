"""catalog.py：从已写批次生成规范 id 目录，供后续批次复用。"""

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


def run(*args):
    return subprocess.run([sys.executable, str(SCRIPTS / "catalog.py"), *args],
                          capture_output=True, text=True, encoding="utf-8")


def make_book(tmp):
    root = Path(tmp)
    out = root / "out"
    out.mkdir()
    b1 = {
        "entities": [{"id": "e_han", "name": "甲", "type": "character",
                      "aliases": ["甲老魔"], "first_ch": 1}],
        "relations": [], "chapters": [],
        "places": [
            {"id": "p_valley", "name": "甲谷", "level": 2, "branch": "continent"},
        ],
        "foreshadows": [
            {"id": "f_pill", "content": "神秘小瓶尚未解开", "plant_ch": 1},
            {"id": "f_other", "content": "木牌上刻着一个砚字", "plant_ch": 2},
        ],
    }
    b2 = {
        "entities": [{"id": "e_han", "name": "甲", "type": "character",
                      "aliases": ["甲跑跑"], "first_ch": 1}],
        "relations": [], "chapters": [],
        "places": [
            {"id": "p_valley2", "name": "甲谷", "level": 2, "branch": "continent"},
            {"id": "p_cave", "name": "甲洞", "parent": "p_valley2",
             "level": 4, "branch": "continent"},
        ],
        "foreshadows": [
            {"id": "f_pill", "content": "神秘小瓶尚未解开", "plant_ch": 1,
             "payoff_ch": 10},
        ],
    }
    (out / "batch-01.json").write_text(json.dumps(b1, ensure_ascii=False), encoding="utf-8")
    (out / "batch-02.json").write_text(json.dumps(b2, ensure_ascii=False), encoding="utf-8")
    return root


class CatalogTest(unittest.TestCase):
    def test_dry_run_uses_canonical_ids_and_open_foreshadows(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_book(tmp)
            text, counts, _ = catalog.build(root, "batch-03")
            self.assertIn("甲｜character｜", text, text)
            self.assertIn("e_han", text, text)
            self.assertIn("甲老魔", text)
            self.assertNotIn("e_han2", text, "同名同类型沿用同一 id，不该出现第二个实体")
            self.assertIn("f_other", text)
            self.assertNotIn("f_pill", text, "已回收的伏笔不该列为未回收")
            self.assertIn("p_valley｜甲谷｜L2", text, "地点目录要给后续批次复用 id")
            self.assertNotIn("p_valley2", text, "同名地点的新 id 不该进目录")
            self.assertIn("p_cave｜甲洞｜L4", text)
            self.assertIn("catalog-hash:", text)
            self.assertEqual(counts["batches"], 2)
            self.assertEqual(counts["entities"], 1)
            self.assertEqual(counts["places"], 2)
            self.assertEqual(counts["open_foreshadows"], 1)
            self.assertFalse((root / "atlas").exists(), "dry-run 不能写 atlas")

    def test_before_filters_batches(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_book(tmp)
            text, counts, _ = catalog.build(root, "batch-02")
            self.assertIn("f_pill", text)
            self.assertEqual(counts["batches"], 1)

    def test_cli_json_and_out(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_book(tmp)
            proc = run("--book", str(root), "--json")
            self.assertEqual(proc.returncode, 0, proc.stderr)
            doc = json.loads(proc.stdout)
            self.assertEqual(doc["command"], "catalog")
            self.assertEqual(doc["counts"]["entities"], 1)
            self.assertIn("甲｜character｜", doc["catalog"])
            self.assertIn("e_han", doc["catalog"])

            # --out 的相对路径按当前工作目录解析，与 build.py / export.py 一致；
            # 不能落到书目录（旧行为），否则同一套命令里两个 --out 语义不同。
            with tempfile.TemporaryDirectory() as cwd:
                proc = subprocess.run(
                    [sys.executable, str(SCRIPTS / "catalog.py"),
                     "--book", str(root), "--out", "catalog.md"],
                    capture_output=True, text=True, encoding="utf-8", cwd=cwd)
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertIn("目录已写入", proc.stdout)
                self.assertTrue((Path(cwd) / "catalog.md").is_file())
                self.assertIn("甲", (Path(cwd) / "catalog.md").read_text(encoding="utf-8"))
                self.assertFalse((root / "catalog.md").exists())

    def test_first_batch_before_any_batch_is_written(self):
        """写第 1 批之前取目录是一次真实调用：不能退出码 1、也不能不产文件。

        analyze 第 3 步和 SKILL.md 最短路径的第一条 catalog 命令就是
        `--before batch-01`；那时 `out/` 还是空的，旧实现在这里直接
        SystemExit("out 下没有 batch-*.json")，`&&` 串联的后续步骤全断。
        """
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "out").mkdir()
            with tempfile.TemporaryDirectory() as cwd:
                proc = subprocess.run(
                    [sys.executable, str(SCRIPTS / "catalog.py"),
                     "--book", str(root), "--before", "batch-01",
                     "--out", "catalog.md"],
                    capture_output=True, text=True, encoding="utf-8", cwd=cwd)
                self.assertEqual(proc.returncode, 0, proc.stderr)
                text = (Path(cwd) / "catalog.md").read_text(encoding="utf-8")
            self.assertIn("读入批次 0", text)
            self.assertIn("（暂无已登场实体）", text)
            self.assertIn("（暂无）", text)



def make_window_book(tmp):
    root = Path(tmp)
    out = root / "out"
    out.mkdir()
    batch = {
        "entities": [
            {"id": "e_early", "name": "早角", "type": "character", "first_ch": 1},
            {"id": "e_mid", "name": "中角", "type": "character", "first_ch": 45},
            {"id": "e_late", "name": "晚角", "type": "character", "first_ch": 95},
        ],
        "relations": [],
        "chapters": [{"ch": n, "summary": "摘要"} for n in range(41, 51)],
        "places": [
            {"id": "p_a", "name": "甲地", "level": 2, "branch": "continent"},
            {"id": "p_b", "name": "乙地", "level": 2, "branch": "continent"},
            {"id": "p_c", "name": "丙地", "level": 2, "branch": "continent"},
        ],
        "foreshadows": [
            {"id": "f_early", "content": "早期伏笔", "plant_ch": 1},
            {"id": "f_mid", "content": "中期伏笔", "plant_ch": 45},
            {"id": "f_late", "content": "后期伏笔", "plant_ch": 95},
        ],
    }
    (out / "batch-01.json").write_text(json.dumps(batch, ensure_ascii=False), encoding="utf-8")
    return root


class CatalogBudgetTest(unittest.TestCase):
    def setUp(self):
        self._limits = (catalog.MAX_ENTITIES, catalog.MAX_ALIASES,
                        catalog.MAX_PLACES, catalog.MAX_FORESHADOWS)
        self.addCleanup(self._restore)

    def _restore(self):
        (catalog.MAX_ENTITIES, catalog.MAX_ALIASES,
         catalog.MAX_PLACES, catalog.MAX_FORESHADOWS) = self._limits

    def _force_budgeted(self):
        catalog.MAX_ENTITIES = catalog.MAX_ALIASES = 1
        catalog.MAX_PLACES = catalog.MAX_FORESHADOWS = 1

    def test_full_index_sits_next_to_compact_catalog(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_book(tmp)
            with tempfile.TemporaryDirectory() as cwd:
                proc = subprocess.run(
                    [sys.executable, str(SCRIPTS / "catalog.py"),
                     "--book", str(root), "--before", "batch-03", "--out", "catalog.md"],
                    capture_output=True, text=True, encoding="utf-8", cwd=cwd)
                self.assertEqual(proc.returncode, 0, proc.stderr)
                compact = (Path(cwd) / "catalog.md").read_text(encoding="utf-8")
                full = (Path(cwd) / "catalog-full.md").read_text(encoding="utf-8")
            self.assertIn("甲老魔", full)
            self.assertIn("甲跑跑", full)
            self.assertEqual(compact.splitlines()[0], full.splitlines()[0],
                             "紧凑目录与全量索引必须共享同一个 catalog-hash")
            self.assertEqual(compact.rstrip("\n"),
                             catalog.build(root, "batch-03")[0].rstrip("\n"),
                             "没有截断的书，紧凑输出必须逐字节不变")

    def test_budgeted_catalog_never_hides_place_or_foreshadow_ids(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_window_book(tmp)
            self._force_budgeted()
            text, full, counts, _ = catalog.build_with_index(root, "batch-02", max_chars=430)
            for pid in ("p_a", "p_b", "p_c"):
                self.assertIn(pid, text, "地点 id 不能被预算静默省略")
                self.assertIn(pid, full)
            for fid in ("f_early", "f_mid", "f_late"):
                self.assertIn(fid, full)
            self.assertIn("完整见 catalog-full.md", text)
            self.assertLessEqual(len(text), 430)
            self.assertEqual(counts["places"], 3)
            self.assertEqual(counts["open_foreshadows"], 3)

    def test_budgeted_catalog_sorts_by_target_chapter_window(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_window_book(tmp)
            self._force_budgeted()
            text, _, _, _ = catalog.build_with_index(
                root, "batch-02", max_chars=5000, chapters="41-50")
            self.assertLess(text.index("中角"), text.index("早角"))
            self.assertLess(text.index("早角"), text.index("晚角"))
            self.assertLess(text.index("早期伏笔"), text.index("中期伏笔"))
            self.assertLess(text.index("中期伏笔"), text.index("后期伏笔"))

    def test_default_budget_is_32k(self):
        self.assertEqual(catalog.DEFAULT_MAX_CHARS, 32000)

    @staticmethod
    def _delegation_section(rel):
        """SKILL.md 的「拆书走委派」一节正文，到下一个二级标题为止。"""
        lines = (ROOT / rel).read_text(encoding="utf-8").splitlines()
        start = next(i for i, ln in enumerate(lines) if ln.startswith("## 拆书走委派"))
        end = next((i for i in range(start + 1, len(lines))
                    if lines[i].startswith("## ")), len(lines))
        return "\n".join(lines[start:end])

    def test_delegation_prompt_documents_catalog_paths(self):
        """分派 prompt 的路径清单只在 analyze.md 第 3 步有一份，SKILL.md 不复述。"""
        text = (ROOT / "skills/novel-atlas/references/analyze.md").read_text(encoding="utf-8")
        line = next(ln for ln in text.splitlines() if "prompt 必须自包含" in ln)
        self.assertIn("catalog-batch-NN.md", line)
        self.assertIn("catalog-batch-NN-full.md", line)
        section = self._delegation_section("skills/novel-atlas/SKILL.md")
        for dup in ("分派指令必须自包含", "catalog.md", "catalog-full.md"):
            self.assertNotIn(dup, section, "委派规则只能写在 analyze.md 第 3 步")

    def test_delegation_dispatch_is_rolling(self):
        """批次发放是滚动补位：完成即验收并接下一批，不设波次栅栏。"""
        text = (ROOT / "skills/novel-atlas/references/analyze.md").read_text(encoding="utf-8")
        line = next((ln for ln in text.splitlines() if "滚动补位" in ln), "")
        for needle in ("不设波次栅栏", "验收", "下一", "每批只发一次"):
            self.assertIn(needle, line)

    def test_delegation_rules_live_only_in_analyze(self):
        """委派规则单一真相：全文只在 analyze.md 第 3 步，SKILL.md 委派节只指路。"""
        analyze = (ROOT / "skills/novel-atlas/references/analyze.md").read_text(encoding="utf-8")
        for rule in ("先串行第 1 批再分发", "一批只有一个写者", "prompt 必须自包含",
                     "并行度 4–8", "滚动补位，不设波次栅栏", "逐批验收"):
            self.assertIn(rule, analyze)
        section = self._delegation_section("skills/novel-atlas/SKILL.md")
        self.assertIn("references/analyze.md", section)
        self.assertIn("并行抽批", section)
        for dup in ("先串行", "一批一个写者", "并行度", "自包含", "滚动补位", "逐批验收"):
            self.assertNotIn(dup, section, f"SKILL.md 委派节重复了 analyze.md 的规则：{dup}")

    def test_cli_exposes_budget_and_window_flags(self):
        parser = catalog.build_parser()
        dests = {action.dest for action in parser._actions}
        self.assertTrue({"max_chars", "for_batch", "chapters"} <= dests)

        with tempfile.TemporaryDirectory() as tmp:
            root = make_window_book(tmp)
            with tempfile.TemporaryDirectory() as cwd:
                proc = subprocess.run(
                    [sys.executable, str(SCRIPTS / "catalog.py"),
                     "--book", str(root), "--before", "batch-02",
                     "--chapters", "41-50", "--max-chars", "600",
                     "--out", "catalog.md", "--json"],
                    capture_output=True, text=True, encoding="utf-8", cwd=cwd)
                self.assertEqual(proc.returncode, 0, proc.stderr)
                doc = json.loads(proc.stdout[proc.stdout.index("{"):])
                self.assertEqual(doc["full_index"], "catalog-full.md")
                self.assertTrue((Path(cwd) / "catalog-full.md").is_file())


class CatalogSameNameTest(unittest.TestCase):
    """同名同类型多条实体：行末补 所属·首现章 区分，唯一正名的行不受影响。"""

    def _book(self, tmp):
        root = Path(tmp)
        out = root / "out"
        out.mkdir()
        b1 = {"entities": [
            {"id": "e_lz_a", "name": "甲长老", "type": "character", "group": "甲宗",
             "aliases": [], "first_ch": 10},
            {"id": "e_xy", "name": "甲秀英", "type": "character", "group": "甲宗",
             "aliases": [], "first_ch": 12},
        ], "relations": [], "chapters": [], "places": [], "foreshadows": []}
        b2 = {"entities": [
            {"id": "e_lz_b", "name": "甲长老", "type": "character", "group": "乙宫",
             "aliases": [], "first_ch": 60},
        ], "relations": [], "chapters": [], "places": [], "foreshadows": []}
        (out / "batch-01.json").write_text(json.dumps(b1, ensure_ascii=False), encoding="utf-8")
        (out / "batch-02.json").write_text(json.dumps(b2, ensure_ascii=False), encoding="utf-8")
        return root

    def test_same_name_rows_get_group_and_first_ch(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self._book(tmp)
            text, counts, _ = catalog.build(root, "batch-03")
            self.assertEqual(counts["entities"], 3)
            lines = text.splitlines()
            self.assertIn("同名行末为 所属·首现章", text)
            self.assertIn("甲长老｜character｜-｜e_lz_a｜甲宗·ch10", lines)
            self.assertIn("甲长老｜character｜-｜e_lz_b｜乙宫·ch60", lines)
            self.assertIn("甲秀英｜character｜-｜e_xy", lines)

    def test_unique_names_keep_old_format_and_title(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            out = root / "out"
            out.mkdir()
            b1 = {"entities": [
                {"id": "e_xy", "name": "甲秀英", "type": "character", "group": "甲宗",
                 "aliases": ["阿秀"], "first_ch": 12},
            ], "relations": [], "chapters": [], "places": [], "foreshadows": []}
            (out / "batch-01.json").write_text(json.dumps(b1, ensure_ascii=False), encoding="utf-8")
            text, _, _ = catalog.build(root, "batch-02")
            self.assertIn("## 已登场实体目录（正名｜类型｜别名｜id）", text)
            self.assertIn("甲秀英｜character｜阿秀｜e_xy", text)
            self.assertNotIn("同名行末为", text)


class CatalogGenericAliasFilterTest(unittest.TestCase):
    def test_generic_aliases_hidden_and_proper_kept(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            out = root / "out"
            out.mkdir()
            b1 = {
                "entities": [{"id": "e_a", "name": "甲修", "type": "character",
                              "aliases": ["甲老魔", "公子", "白衣少女", "清虚公子"],
                              "first_ch": 1}],
                "relations": [], "chapters": [], "places": [], "foreshadows": [],
            }
            (out / "batch-01.json").write_text(
                json.dumps(b1, ensure_ascii=False), encoding="utf-8")
            text, _, _ = catalog.build(root, "batch-02")
            line = next(ln for ln in text.splitlines() if ln.startswith("甲修｜"))
            self.assertEqual(line, "甲修｜character｜甲老魔、清虚公子｜e_a")
            self.assertNotIn("白衣少女", text)

    def test_truncation_check_uses_filtered_aliases(self):
        data = {"ents": [{"id": "e_a", "name": "甲", "type": "character",
                          "aliases": ["甲老魔", "甲跑跑", "公子", "白衣少女"]}],
                "places": [], "concepts": [], "open_fores": []}
        self.assertFalse(catalog._legacy_truncated(data))


class ParallelDispatchDocTest(unittest.TestCase):
    def test_dispatch_rules_are_documented(self):
        """委派规则只在 analyze.md 一份；SKILL.md 只指路。"""
        analyze = (ROOT / "skills/novel-atlas/references/analyze.md").read_text(encoding="utf-8")
        for needle in ("每次派发前", "catalog-batch-NN.md", "lint_batch.py --all",
                       "阻断后续派发"):
            self.assertIn(needle, analyze)
        template = (ROOT / "scripts/batch_template.md").read_text(encoding="utf-8")
        self.assertIn("待归并记录", template)
        self.assertIn("f_pending", template)
        lines = (ROOT / "skills/novel-atlas/SKILL.md").read_text(encoding="utf-8").splitlines()
        start = next(i for i, ln in enumerate(lines) if ln.startswith("## 拆书走委派"))
        end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith("## ")),
                   len(lines))
        section = "\n".join(lines[start:end])
        self.assertIn("references/analyze.md", section)
        for dup in ("catalog-batch-NN.md", "每次派发前", "阻断后续派发"):
            self.assertNotIn(dup, section, "委派规则只能写在 analyze.md")


if __name__ == "__main__":
    unittest.main()
