"""docs/ARCHITECTURE.md 的门禁：入口清单不能落后于代码。

只锁得住机械化能判断的部分——「每个入口都在表里」「表里没有已删除的入口」
「写出的包路径真实存在」。模块职责这类描述无法自动校验，靠评审。
"""

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOC = ROOT / "docs" / "ARCHITECTURE.md"
SCRIPTS = ROOT / "scripts"
PACKAGE = SCRIPTS / "novel_atlas"

# _bootstrap.py 是导入垫片，不是入口（文档里已注明）。
NOT_ENTRY = {"_bootstrap.py"}

# 文档 §2 表的首列形如 `chunk.py`。
TABLE_ROW = re.compile(r"^\| `([a-z0-9_]+\.py)` \|", re.M)
# 正文里以 novel_atlas/… 给出的模块路径。
MODULE_PATH = re.compile(r"`novel_atlas/([a-z0-9_/]+\.py)`")
# 正文里以 novel_atlas/…/ 给出的子包目录。
SUBPKG_DIR = re.compile(r"`novel_atlas/([a-z0-9_]+)/`")


class ArchitectureDocTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = DOC.read_text(encoding="utf-8")
        cls.entries = {p.name for p in SCRIPTS.glob("*.py")} - NOT_ENTRY

    def test_every_entry_is_listed(self):
        missing = sorted(self.entries - set(TABLE_ROW.findall(self.text)))
        self.assertEqual(missing, [], f"这些入口没写进架构导航：{missing}")

    def test_no_stale_entry_listed(self):
        listed = set(TABLE_ROW.findall(self.text))
        stale = sorted(listed - self.entries)
        self.assertEqual(stale, [], f"文档列了不存在的入口：{stale}")

    def test_module_paths_exist(self):
        bad = [p for p in MODULE_PATH.findall(self.text) if not (PACKAGE / p).is_file()]
        self.assertEqual(bad, [], f"文档引用了不存在的模块：{bad}")

    def test_subpackage_dirs_exist(self):
        bad = [d for d in SUBPKG_DIR.findall(self.text) if not (PACKAGE / d).is_dir()]
        self.assertEqual(bad, [], f"文档引用了不存在的子包：{bad}")

    def test_pipeline_mentions_entry_commands(self):
        """流水线一节要给出真实命令名，避免只画方框不落文件。"""
        for name in ("chunk.py", "lint_batch.py", "merge.py", "validate.py", "build.py"):
            self.assertIn(name, self.text)


if __name__ == "__main__":
    unittest.main()
