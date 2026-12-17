"""伏笔状态筛选回归护栏：点击统计卡只显示对应状态，且保留「全部」。"""

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
import sys as _sys
_sys.path.insert(0, str(ROOT / "scripts"))
from novel_atlas.export.assets import load_css_source as _load_css

def read_css(base):
    return _load_css(Path(base) / "viewer.html")
VIEWER = ROOT / "template"


def read_viewer():
    return "\n\n".join(p.read_text(encoding="utf-8")
                        for p in sorted(VIEWER.glob("*.js")))


class ForeshadowFilterTest(unittest.TestCase):
    def test_status_cards_filter_the_ledger(self):
        analysis = read_viewer()
        css = read_css(ROOT / "template")

        for status in ("all", "overdue", "planted", "paid", "dropped"):
            self.assertIn(f"['{status}'", analysis,
                          f"缺少 {status} 统计卡")
        self.assertIn("card.dataset.fsFilter = key", analysis)
        self.assertIn('data-fs-filter', analysis)
        self.assertIn("fsFilter === 'all'", analysis)
        self.assertIn("FORESHADOWS.filter(f => fsStatus(f) === fsFilter)", analysis)
        self.assertIn("fsFilter = next", analysis)
        self.assertIn("fsPage = 0", analysis)
        self.assertIn(".fs-stat.on", css, "筛选态需要可见的选中样式")


if __name__ == "__main__":
    unittest.main()
