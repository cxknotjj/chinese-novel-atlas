"""bug.md 台账门禁：表格格式、已修项移除、涉及文件存在。"""

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BUG = ROOT / "bug.md"
COLUMNS = ["序号", "问题标题", "问题严重程度", "关联问题",
           "需要人工决断", "决断结果", "详情", "涉及的文件"]


def _cells(line: str):
    line = line.strip()
    if not line.startswith("|"):
        return None
    parts = [c.strip() for c in re.split(r"(?<!\\)\|", line)[1:-1]]
    return parts


def _table():
    header = None
    rows = []
    for lineno, line in enumerate(BUG.read_text(encoding="utf-8").splitlines(), 1):
        cells = _cells(line)
        if cells is None:
            continue
        if all(set(c) <= set("-: ") for c in cells):
            continue
        if header is None:
            header = cells
            continue
        rows.append((lineno, cells))
    return header, rows


class BugLedgerTest(unittest.TestCase):
    def test_table_header(self):
        header, _ = _table()
        self.assertEqual(header, COLUMNS, "bug.md 表头列变了；同步更新台账门禁")

    def test_rows_have_unique_ids_and_required_cells(self):
        _, rows = _table()
        seen = set()
        for lineno, cells in rows:
            with self.subTest(line=lineno):
                self.assertEqual(len(cells), len(COLUMNS),
                                 f"bug.md 第 {lineno} 行列数不对：{cells}")
                self.assertTrue(cells[0].isdigit(), f"第 {lineno} 行序号不是数字：{cells[0]}")
                self.assertNotIn(cells[0], seen, f"bug.md 序号重复：{cells[0]}")
                seen.add(cells[0])
                for idx in (1, 6, 7):
                    self.assertTrue(cells[idx].strip(),
                                    f"bug.md 第 {lineno} 行的「{COLUMNS[idx]}」为空")

    def test_fixed_rows_are_removed(self):
        _, rows = _table()
        for lineno, cells in rows:
            decision = cells[5].strip()
            self.assertFalse(
                decision.startswith("已修"),
                f"bug.md 第 {lineno} 行（#{cells[0]}）已标记「已修」，按约定应移除或改状态",
            )

    def test_linked_files_exist(self):
        _, rows = _table()
        for lineno, cells in rows:
            for raw in re.findall(r"`([^`]+)`", cells[7]):
                path = raw.strip()
                if not path:
                    continue
                target = ROOT / path
                with self.subTest(line=lineno, path=path):
                    if "*" in path:
                        self.assertTrue(any(ROOT.glob(path)),
                                        f"bug.md 第 {lineno} 行引用的文件不存在：{path}")
                    else:
                        self.assertTrue(target.exists(),
                                        f"bug.md 第 {lineno} 行引用的文件不存在：{path}")


if __name__ == "__main__":
    unittest.main()
