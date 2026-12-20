"""viewer.css 去重重构的防回归契约。

bug.md #78 / feature(plan).md #2：改版覆盖层曾让同一选择器在多处重复定义，
同一控件的样式散落基础区与主题区，改一处漏一处（pager-size 曾因此二次修补）。
本次重构删除被后续完全覆盖的声明与整块，保留差异化定义。

验收口径（用户 2026-12-17 确认）：
- 常驻契约锁结构不变量：无冗余覆盖声明、单一 :root、变量引用有效、
  关键控件不写死色值、双副本一致、括号配平。
- 视觉零变化由一次性浏览器双门禁证明（4 视图逐像素 + 全元素 getComputedStyle
  零差异，见方案 design/template/20261217-viewer-css-dedup.active.md），
  不作为常驻测试，避免给仓库引入 playwright/Chrome 的不稳定依赖。
"""

import re
import unittest
from pathlib import Path

import sys

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from novel_atlas.export.assets import load_css_source  # noqa: E402

# 仓库源是按职责拆的多个 *.css；测试统一在拼接后的 CSS 上断言。
# skill 副本仍是单文件 viewer.css。
CSS_TEXT = load_css_source(ROOT / "template" / "viewer.html")
VENDOR_CSS = ROOT / "skills" / "novel-atlas" / "template" / "viewer.css"


def css_text():
    return CSS_TEXT

# 这些控件只允许用主题变量或 none/transparent 等关键字，不写死 #rgb/rgba
NO_LITERAL_COLOR_SELECTORS = (
    ".pager select.pager-size", ".pager button", ".ch-sort",
)
# 说明：.chip / 徽章 / 卷题装饰渐变 / 地图插画本轮不改写（方案决策：契约先锁主题
# 令牌与可交互文字控件，装饰色批量改写会扩大 diff 且可能引入视觉偏差），故不列入。


def mask_comments(src: str) -> str:
    chars = list(src)
    for m in re.finditer(r"/\*.*?\*/", src, re.S):
        for i in range(m.start(), m.end()):
            if chars[i] != "\n":
                chars[i] = " "
    return "".join(chars)


def parse_rules(src: str):
    """返回 [(selectors:list[str], ctx:str, decls:list[(prop, value, important)])]。"""
    masked = mask_comments(src)
    rules = []
    stack, i, n = [], 0, len(masked)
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
        if c == "@":
            j = i
            while j < n and masked[j] not in "{;":
                j += 1
            head = masked[i:j].strip()
            if masked[j] == "{":
                stack.append(head)
                i = j + 1
                continue
            i = j + 1
            continue
        start = i
        j = i
        while j < n and masked[j] not in "{}":
            j += 1
        if j >= n or masked[j] == "}":
            i = j + 1
            continue
        sel_text = masked[start:j].strip()
        depth, k = 1, j + 1
        while k < n and depth > 0:
            if masked[k] == "{":
                depth += 1
            elif masked[k] == "}":
                depth -= 1
            k += 1
        body = masked[j + 1:k - 1]
        decls = []
        for part in body.split(";"):
            idx = part.find(":")
            if idx < 0:
                continue
            prop = part[:idx].strip()
            value = part[idx + 1:].strip()
            if not prop or not value:
                continue
            decls.append((prop, value, bool(re.search(r"!important\b", value, re.I))))
        ctx = "|||".join(stack)
        sels = [s.strip() for s in re.split(r",", sel_text) if s.strip()]
        rules.append((sels, ctx, decls))
        i = k
    return rules


class ViewerCssDedupTest(unittest.TestCase):
    def test_no_redundant_override_declarations(self):
        """不存在这样的规则：它的每个声明都被同选择器同 media 的后续规则覆盖。

        这是合并算法的输出不变量——若某规则的所有声明都被后面覆盖，它就是可被安全
        删除的冗余，重构应已删掉。残留说明覆盖层技术债没清干净。
        """
        rules = parse_rules(css_text())
        groups = {}
        for bi, (sels, ctx, decls) in enumerate(rules):
            # @keyframes 等非 media 上下文不参与
            if any(not x.startswith("@media") for x in ctx.split("|||") if x):
                continue
            for sel in sels:
                groups.setdefault((sel, ctx), []).append((bi, decls))

        # 每条声明被覆盖的情况按 (block_index, selector) 记录
        # 逗号块只有在「块内所有选择器」的对应声明都可删时，才算可安全删除的冗余块
        covered = {}  # (sel,ctx) -> {prop: important}  从后往前累积
        droppable = {}  # block_index -> set(sel_key) 该选择器的全部声明可删
        block_decls = {}  # block_index -> [(sel,ctx,decls)]
        for bi, (sels, ctx, decls) in enumerate(rules):
            block_decls[bi] = [(sel, ctx, decls) for sel in sels]

        # 逐组从后往前标记
        by_group = {}
        for (sel, ctx), seq in groups.items():
            cov = {}
            key = (sel, ctx)
            for bi, decls in reversed(seq):
                can_drop_all = True
                for prop, value, imp in decls:
                    c = cov.get(prop)
                    if c is None:
                        cov[prop] = imp
                        can_drop_all = False
                    elif c and not imp:
                        pass  # 被后续 !important 覆盖
                    elif c == imp:
                        pass  # 同优先级后者胜
                    else:
                        cov[prop] = True
                        can_drop_all = False
                if can_drop_all:
                    droppable.setdefault(bi, set()).add(key)

        for bi, (sels, ctx, decls) in enumerate(rules):
            if not decls or not sels:
                continue
            eligible = droppable.get(bi, set())
            if all((sel, ctx) in eligible for sel in sels):
                self.fail(f"冗余规则未清除：第 {bi} 条 {sels} (ctx={ctx}) 的所有选择器声明全被后续覆盖")

    def test_single_root(self):
        css = css_text()
        self.assertEqual(len(re.findall(r":root\s*\{", css)), 1,
                         ":root 应唯一定义（主题令牌单点真相）")

    def test_var_references_defined(self):
        css = css_text()
        defined = set(re.findall(r"( --[\w-]+)\s*:", " " + css))
        used = set(re.findall(r"var\(( --[\w-]+)", " " + css))
        undefined = {v.strip() for v in used} - {v.strip() for v in defined}
        self.assertEqual(undefined, set(), f"引用了未定义的 CSS 变量: {sorted(undefined)}")

    def test_key_controls_no_hardcoded_color(self):
        css = mask_comments(css_text())
        for sel in NO_LITERAL_COLOR_SELECTORS:
            for m in re.finditer(re.escape(sel) + r"\s*\{([^}]*)\}", css):
                body = m.group(1)
                literals = re.findall(r"(?<![\w-])(#[0-9a-fA-F]{3,8}|rgba?\([^)]*\))", body)
                self.assertEqual(literals, [],
                                 f"{sel} 不应写死色值，应使用主题变量：{literals}")

    def test_brackets_balanced(self):
        css = css_text()
        self.assertEqual(css.count("{"), css.count("}"), "CSS 大括号不配平")

    def test_vendor_matches_source(self):
        self.assertEqual(CSS_TEXT.encode("utf-8"), VENDOR_CSS.read_bytes(),
                         "skill 副本 viewer.css 与仓库多 CSS 拼接结果不一致，请跑 sync_skills.py")

    def test_split_is_byte_reproducible(self):
        """按文件名顺序拼接仓库 template/*.css 必须逐字节还原 skill 包 viewer.css。"""
        files = sorted(p for p in (ROOT / "template").glob("*.css")
                       if not p.name.endswith(".feature.css"))
        self.assertGreater(len(files), 1, "CSS 应已拆分为多个职责文件")
        joined = "".join(p.read_text(encoding="utf-8") for p in files)
        self.assertEqual(joined, CSS_TEXT, "拼接结果与 load_css_source 不一致")
        self.assertEqual(joined.encode("utf-8"), VENDOR_CSS.read_bytes(),
                         "拼接结果与 skill 副本 viewer.css 不一致")


if __name__ == "__main__":
    unittest.main()
