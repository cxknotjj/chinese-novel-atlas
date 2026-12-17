"""分页条「每页展示条数」选择回归。

分页组件 pagerEl 由百科 / 战力 / 节奏 / 境界 / 伏笔共用：选择器在分页条内，
选项 5/10/20/30/50，默认 5；每个列表按 attr 各自记（仅本次浏览）。
纯函数 pageSizeOf 有 node 时直接执行源码截取的真实实现，不另抄一份。
"""

import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
import sys as _sys
_sys.path.insert(0, str(ROOT / "scripts"))
from novel_atlas.export.assets import load_css_source as _load_css

def read_css(base):
    return _load_css(Path(base) / "viewer.html")

STATE_RE = re.compile(
    r"const PAGER_SIZES = \[[\s\S]*?function pageSizeOf\(attr\) \{.*?\n  \}", re.S
)

NODE_CASE = r"""
console.log(JSON.stringify({
  options: PAGER_SIZES,
  def: pageSizeOf('chpage'),
  set: (pagerSizes.chpage = 20, pageSizeOf('chpage')),
  other: pageSizeOf('fspage'),
  zero: (pagerSizes.fspage = 0, pageSizeOf('fspage'))
}));
"""


def source_js(base: Path) -> str:
    """仓库源是分模块的 40-wiki-geo.js + 80-analysis.js；skill 副本是合并后的 viewer.js。"""
    a = base / "40-wiki-geo.js"
    if a.exists():
        return a.read_text(encoding="utf-8") + "\n" + (base / "80-analysis.js").read_text(encoding="utf-8")
    return (base / "viewer.js").read_text(encoding="utf-8")


class PagerPageSizeTest(unittest.TestCase):
    def _assert_structure(self, base: Path, label: str) -> str:
        js = source_js(base)
        self.assertIn("const PAGER_SIZES = [5, 10, 20, 30, 50];", js, f"{label} 选项集合不符")
        self.assertIn("const DEFAULT_PAGE_SIZE = 5;", js, f"{label} 默认值不是 5")
        self.assertIn("function pageSizeOf(attr)", js, f"{label} 缺少按列表取条数的函数")
        self.assertIn("pager-size", js, f"{label} 缺少分页条选择器")
        self.assertIn("pagerSizes[attr] = +sizeSel.value", js,
                      f"{label} 切换条数没有写入该列表状态")
        for attr in ("powerpage", "chpage", "realmpage", "battlepage", "fspage"):
            self.assertIn(f"pageSizeOf('{attr}')", js, f"{label} 列表 {attr} 未使用动态条数")
        self.assertIn("pageSizeOf(s.attr)", js, f"{label} 百科分类未按 attr 取条数")
        self.assertIn("pageSizeOf(active.attr)", js, f"{label} 百科当前分类未按 attr 取条数")
        # 旧的写死条数常量不应残留
        for old in ("WIKI_PAGE_SIZE", "POWER_PAGE_SIZE", "CH_PAGE_SIZE",
                    "REALM_PAGE_SIZE", "BATTLE_PAGE_SIZE", "FS_PAGE_SIZE"):
            self.assertNotIn(old, js, f"{label} 仍残留写死常量 {old}")
        return js

    def test_pager_size_styling_matches_pager_buttons(self):
        """分页条下拉沿用分页按钮的下划线文字风格；样式唯一定义，不再靠覆盖层。"""
        css = read_css(ROOT / "template")
        blocks = re.findall(r"\.pager select\.pager-size\s*\{[^}]*\}", css)
        self.assertEqual(len(blocks), 1, f"pager-size 样式应唯一定义，实际 {len(blocks)} 处")
        themed = blocks[0]
        self.assertIn("background: none", themed, "下拉不应是白底实框")
        self.assertIn("border-bottom: 1px solid", themed, "下拉应沿用分页按钮的下划线")
        self.assertIn("color: var(--ink-3)", themed, "下拉字色应与分页按钮一致")

    def test_shared_template_and_vendored_skill(self):
        for rel in ("template", "skills/novel-atlas/template"):
            with self.subTest(path=rel):
                self._assert_structure(ROOT / rel, rel)

    @unittest.skipUnless(shutil.which("node"), "本机无 node，跳过纯函数执行")
    def test_state_helper_in_node(self):
        for rel in ("template", "skills/novel-atlas/template"):
            with self.subTest(path=rel):
                js = source_js(ROOT / rel)
                m = STATE_RE.search(js)
                self.assertIsNotNone(m, f"{rel} 找不到分页条数状态定义")
                proc = subprocess.run(
                    ["node", "-"], input=m.group(0) + NODE_CASE,
                    text=True, capture_output=True, timeout=30,
                )
                self.assertEqual(proc.returncode, 0, proc.stderr)
                out = json.loads(proc.stdout.strip().splitlines()[-1])
                self.assertEqual(out["options"], [5, 10, 20, 30, 50])
                self.assertEqual(out["def"], 5)
                self.assertEqual(out["set"], 20)
                # 每个列表各自记：改 chpage 不影响 fspage
                self.assertEqual(out["other"], 5)
                # 非法/空值回落到默认
                self.assertEqual(out["zero"], 5)


if __name__ == "__main__":
    unittest.main()
