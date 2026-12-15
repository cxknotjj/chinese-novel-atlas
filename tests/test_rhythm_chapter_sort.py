"""节奏页「章节明细」排序回归。

默认按章号正序，可切到张力高→低；切换排序必须把分页重置到第一页。
排序器是不碰 DOM 的纯函数，有 node 时直接执行从源码截取的真实实现，
而不是在 Python 里另抄一份算法。
"""

import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

SORTER_RE = re.compile(
    r"function sortChapters\(list, mode\) \{.*?\n  \}", re.S
)

NODE_CASE = r"""
const data = [
  {ch: 10, tension: 0.2},
  {ch: 2, tension: 0.9},
  {ch: 1, tension: 0.2},
  {ch: 3, tension: 0.5}
];
console.log(JSON.stringify({
  ch: sortChapters(data, 'ch').map(x => x.ch),
  tension: sortChapters(data, 'tension').map(x => x.ch),
  tie: sortChapters(
    [{ch: 2, tension: 0.5}, {ch: 1, tension: 0.5}], 'tension'
  ).map(x => x.ch),
  untouched: data.map(x => x.ch)
}));
"""


def module_js(base: Path) -> str:
    """仓库源是分模块的 80-analysis.js；skill 副本是合并后的 viewer.js。"""
    src = base / "80-analysis.js"
    if src.exists():
        return src.read_text(encoding="utf-8")
    return (base / "viewer.js").read_text(encoding="utf-8")


class RhythmChapterSortTest(unittest.TestCase):
    def _assert_structure(self, base: Path, label: str) -> str:
        html = (base / "viewer.html").read_text(encoding="utf-8")
        self.assertIn('class="ch-sort"', html, f"{label} 缺少排序下拉")
        self.assertIn('value="ch"', html, f"{label} 缺少章号排序选项")
        self.assertIn('value="tension"', html, f"{label} 缺少张力排序选项")

        js = module_js(base)
        self.assertIn("let chSort = 'ch'", js, f"{label} 默认排序不是章号")
        self.assertIn("sortChapters(CHAPTERS, chSort)", js,
                      f"{label} 明细没有走排序函数")
        # 切换排序后旧页码无意义，必须回第一页。
        self.assertRegex(
            js, r"querySelector\('\.ch-sort'\)[\s\S]{0,500}?chPage = 0",
            f"{label} 切换排序没有重置分页")
        # 旧的写死文案不应残留（排序方式由下拉自身表达）。
        self.assertNotIn("按张力排序 ·", js, f"{label} 仍写死张力排序文案")
        return js

    def test_shared_template_and_vendored_skill(self):
        for rel in ("template", "skills/novel-atlas/template"):
            with self.subTest(path=rel):
                self._assert_structure(ROOT / rel, rel)

    @unittest.skipUnless(shutil.which("node"), "本机无 node，跳过排序器执行")
    def test_sorter_behavior_in_node(self):
        for rel in ("template", "skills/novel-atlas/template"):
            with self.subTest(path=rel):
                js = module_js(ROOT / rel)
                m = SORTER_RE.search(js)
                self.assertIsNotNone(m, f"{rel} 找不到 sortChapters 实现")
                proc = subprocess.run(
                    ["node", "-"], input=m.group(0) + NODE_CASE,
                    text=True, capture_output=True, timeout=30,
                )
                self.assertEqual(proc.returncode, 0, proc.stderr)
                out = json.loads(proc.stdout.strip().splitlines()[-1])
                self.assertEqual(out["ch"], [1, 2, 3, 10])
                # 张力降序；0.2 并列时按章号升序兜底。
                self.assertEqual(out["tension"], [2, 3, 1, 10])
                self.assertEqual(out["tie"], [1, 2])
                # 排序不得改原数组（内部先 slice）。
                self.assertEqual(out["untouched"], [10, 2, 1, 3])


if __name__ == "__main__":
    unittest.main()
