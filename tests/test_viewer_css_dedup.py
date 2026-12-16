"""viewer.css 去重重构的防回归校验。

bug.md #78 / feature(plan).md #2：改版覆盖层曾让同一选择器重复定义 208 组，
本测试锁定重构后的两条不变量：
1. 每个「选择器 × media 上下文」组合只有一条规则（唯一定义）；
2. 相对 git HEAD 里的旧 CSS，每个选择器的最终层叠属性逐项一致（视觉零变化）。

基线取 git HEAD 而非留存文件，随提交自动更新；重置基线要改 HEAD 里的 CSS，刻意做成显式动作。
"""

import re
import subprocess
import unittest
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CSS = ROOT / "template" / "viewer.css"
VENDOR_CSS = ROOT / "skills" / "novel-atlas" / "template" / "viewer.css"


def _mask_comments(src):
    """把注释替换为等长空格（保留换行），使 offset 与原文一致。"""
    chars = list(src)
    for m in re.finditer(r"/\*.*?\*/", src, re.S):
        for i in range(m.start(), m.end()):
            if chars[i] != "\n":
                chars[i] = " "
    return "".join(chars)


def _iter_rules(src):
    """产出 (selector列表, media, 属性列表)。独立实现，不依赖生成脚本。"""
    masked = _mask_comments(src)
    stack = []
    i = 0
    n = len(masked)
    while i < n:
        c = masked[i]
        if c.isspace():
            i += 1
            continue
        if c == "}":
            if stack:
                stack.pop()
            i += 1
            continue
        head_start = i
        while i < n and masked[i] not in "{;":
            i += 1
        if i >= n:
            break
        head = masked[head_start:i].strip()
        if masked[i] == ";":
            i += 1
            continue
        i += 1
        if head.startswith("@"):
            stack.append(head)
            continue
        body_start = i
        depth = 1
        while i < n and depth > 0:
            if masked[i] == "{":
                depth += 1
            elif masked[i] == "}":
                depth -= 1
            i += 1
        body = masked[body_start : i - 1]
        media = " | ".join(stack)
        decls = [d.strip() for d in body.split(";") if ":" in d]
        yield [s.strip() for s in head.split(",") if s.strip()], media, decls


def _cascade(src):
    """计算 (selector, media) -> {属性: (值, important)} 的最终层叠结果。"""
    out = defaultdict(dict)
    for sels, media, decls in _iter_rules(src):
        for sel in sels:
            acc = out[(sel, media)]
            for decl in decls:
                prop, value = decl.split(":", 1)
                prop, value = prop.strip(), value.strip()
                important = "!important" in value
                if prop not in acc or (not acc[prop][1]) or important:
                    acc[prop] = (value, important)
    return dict(out)


def _rule_counts(src):
    counts = defaultdict(int)
    for sels, media, _ in _iter_rules(src):
        for sel in sels:
            counts[(sel, media)] += 1
    return counts


def _head_css():
    """从 git HEAD 读取基线 CSS（当前提交版本）。"""
    return subprocess.check_output(
        ["git", "show", "HEAD:template/viewer.css"], cwd=ROOT, text=True, encoding="utf-8"
    )


class ViewerCssDedupTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.current = CSS.read_text(encoding="utf-8")
        cls.baseline = _head_css()

    def test_unique_definition(self):
        """合并后每个 (选择器, media) 只有一条规则。"""
        counts = _rule_counts(self.current)
        dups = {k: v for k, v in counts.items() if v > 1}
        self.assertFalse(dups, f"仍有重复定义：{list(dups.items())[:10]}")

    def test_cascade_equivalent_to_head(self):
        """相对 HEAD 旧 CSS，每个选择器每个属性的最终值不变。"""
        before = _cascade(self.baseline)
        after = _cascade(self.current)
        self.assertEqual(set(before), set(after), "选择器 × media 分组发生变化")
        diffs = {}
        for key in before:
            if before[key] != after[key]:
                diffs[key] = {
                    p: (before[key].get(p), after[key].get(p))
                    for p in set(before[key]) | set(after[key])
                    if before[key].get(p) != after[key].get(p)
                }
        self.assertFalse(diffs, f"层叠结果不一致：{list(diffs.items())[:5]}")

    def test_vendor_copy_identical(self):
        """template 与 skill 包副本一致。"""
        self.assertEqual(self.current, VENDOR_CSS.read_text(encoding="utf-8"))

    def test_braces_balanced(self):
        """花括号配平，无截断规则。"""
        self.assertEqual(self.current.count("{"), self.current.count("}"))

    def test_important_semantics_preserved(self):
        """!important 规则在合并后依然胜出（抽查旧 CSS 里的混用属性）。"""
        before = _cascade(self.baseline)
        after = _cascade(self.current)
        important_keys = [
            k for k, props in before.items()
            for val in props.values() if val[1]
        ]
        self.assertTrue(important_keys, "基线里应存在 !important 属性")
        for key in important_keys:
            self.assertEqual(
                before[key], after[key], f"{key} 的 !important 语义被改变"
            )


if __name__ == "__main__":
    unittest.main()
