"""前端按域加载的域表回归。

这组断言不跑浏览器，只守住两件事：
1. 每个视图的依赖域是显式表，不能靠“碰巧加载过”；
2. 表里的域必须是 atlas 切片，核心域不能混进懒加载集合。
"""

import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FOUNDATION = ROOT / "template" / "00-foundation.js"
sys.path.insert(0, str(ROOT / "scripts"))
import _bootstrap  # noqa: E402,F401
from novel_atlas.store import SLICES  # noqa: E402

EXPECTED = {
    "home": set(),
    "graph": {"entities", "relations"},
    "wiki": {"entities", "places", "concepts"},
    "geo": {"entities", "places"},
    "map": {"entities", "places", "spatial"},
    "power": {"entities", "relations", "places", "spatial"},
    "rhythm": {"chapters"},
    "realms": {"entities", "relations", "chapters"},
    "foreshadow": {"foreshadows", "entities", "chapters"},
    "anomalies": {"entities", "relations", "places", "foreshadows"},
}


def view_domains():
    src = FOUNDATION.read_text(encoding="utf-8")
    block = re.search(r"const VIEW_DOMAINS = \{(.*?)\n  \};", src, re.S)
    if not block:
        raise AssertionError("找不到 VIEW_DOMAINS")
    out = {}
    for key, body in re.findall(r"(\w+): \[(.*?)\]", block.group(1), re.S):
        out[key] = {x.strip().strip("'\"") for x in body.split(",") if x.strip()}
    return out


class LazyDomainTableTest(unittest.TestCase):
    def test_every_view_is_declared(self):
        self.assertEqual(set(view_domains()), set(EXPECTED))

    def test_each_view_needs_the_expected_domains(self):
        actual = view_domains()
        for view, need in EXPECTED.items():
            with self.subTest(view=view):
                self.assertEqual(actual[view], need)

    def test_domains_are_real_slices(self):
        for view, need in view_domains().items():
            for name in need:
                with self.subTest(view=view, domain=name):
                    self.assertIn(name, SLICES)

    def test_core_domains_are_not_lazy_loaded(self):
        src = FOUNDATION.read_text(encoding="utf-8")
        line = re.search(r"const loadedDomains = new Set\(\[(.*?)\]\);", src)
        self.assertIsNotNone(line)
        core = {x.strip().strip("'\"") for x in line.group(1).split(",") if x.strip()}
        self.assertEqual(core, {"meta", "realms", "volumes", "knowledge"})


if __name__ == "__main__":
    unittest.main()
