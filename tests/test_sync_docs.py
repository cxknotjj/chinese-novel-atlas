"""sync_docs.py：四份 references 文档里的生成块由一条命令对齐。

生成块以前靠手工「跑渲染函数 → 粘贴」，四份文档四个标记对，漏一份或贴错位置
只能靠 test_contract_docs.py 事后发现。这里锁住三件事：过期块 --check 以 1 退出、
--write 只换标记之间的内容、任何一份标记有问题就一份都不写。
"""

import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import sync_docs  # noqa: E402

SPATIAL = f"{sync_docs.REFS}/schema-spatial.md"
SCHEMA = f"{sync_docs.REFS}/schema.md"


def _copy_docs(root: Path) -> None:
    for rel, _render in sync_docs.BLOCKS:
        dst = root / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / rel, dst)


def _age_block(path: Path) -> None:
    """把标记之间的内容换掉，标记本身留着。"""
    lines = path.read_text(encoding="utf-8").split("\n")
    begin = next(i for i, ln in enumerate(lines) if ln.startswith("<!-- BEGIN"))
    end = next(i for i, ln in enumerate(lines) if ln.startswith("<!-- END"))
    lines[begin + 1:end] = ["过期"]
    path.write_text("\n".join(lines), encoding="utf-8")


class SyncDocsTest(unittest.TestCase):
    def test_repo_docs_are_current(self):
        self.assertEqual(sync_docs.stale(), [])
        self.assertEqual(sync_docs.main(["--check"]), 0)

    def test_blocks_are_the_four_generated_docs(self):
        self.assertEqual([Path(rel).name for rel, _render in sync_docs.BLOCKS],
                         ["schema.md", "schema-spatial.md", "cli-contract.md", "error-codes.md"])

    def test_check_reports_stale_block_and_write_restores(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _copy_docs(root)
            target = root / SPATIAL
            original = target.read_text(encoding="utf-8")
            _age_block(target)
            # 标记外的手写内容：--write 不能动它
            target.write_text(target.read_text(encoding="utf-8") + "\n手写尾注\n", encoding="utf-8")

            self.assertEqual(sync_docs.main(["--check"], root), 1)
            self.assertEqual(sync_docs.stale(root), [SPATIAL])

            self.assertEqual(sync_docs.main(["--write"], root), 0)
            self.assertEqual(target.read_text(encoding="utf-8"), original + "\n手写尾注\n")
            self.assertEqual(sync_docs.main(["--check"], root), 0)

    def test_broken_markers_abort_without_writing_anything(self):
        begin, end = "<!-- BEGIN spatial-contract -->", "<!-- END spatial-contract -->"
        for broken in ("missing_file", "no_end", "duplicated_begin", "end_before_begin"):
            with self.subTest(broken=broken), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                _copy_docs(root)
                # 另一份确实过期：标记有问题时它也不能被写
                _age_block(root / SCHEMA)
                target = root / SPATIAL
                text = target.read_text(encoding="utf-8")
                if broken == "missing_file":
                    target.unlink()
                else:
                    if broken == "no_end":
                        text = text.replace(end, "")
                    elif broken == "duplicated_begin":
                        text = text.replace(begin, begin + "\n" + begin)
                    else:
                        i, j = text.index(begin), text.index(end)
                        text = text[:i] + end + text[i + len(begin):j] + begin + text[j + len(end):]
                    target.write_text(text, encoding="utf-8")
                before = {rel: (root / rel).read_bytes() if (root / rel).is_file() else None
                          for rel, _render in sync_docs.BLOCKS}

                self.assertEqual(sync_docs.main(["--write"], root), 1)
                self.assertEqual(sync_docs.main(["--check"], root), 1)
                after = {rel: (root / rel).read_bytes() if (root / rel).is_file() else None
                         for rel, _render in sync_docs.BLOCKS}
                self.assertEqual(after, before)


if __name__ == "__main__":
    unittest.main()
