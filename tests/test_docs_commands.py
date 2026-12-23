"""文档里的命令必须真能跑：脚本存在、参数由该脚本注册。

为什么要有这条：1.4.0 起所有脚本只认 `--book`，位置参数 `--data` / `--dir`
都移除了，但 `references/map.md` 里那句 `validate.py <书目录>/data.json`
一直留到 1.8.1 才被发现——照抄会得到
`error: the following arguments are required: --book`。
文档是用户唯一的入口，抄不动的命令等于没有这个功能。

只查代码块里的行（行内代码常是语法片段，不是可执行命令），并且跳过带
`...` 的省略写法。
"""

import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILL = ROOT / "skills" / "novel-atlas"
sys.path.insert(0, str(ROOT / "scripts"))
import _bootstrap  # noqa: E402,F401
from novel_atlas import schema as na_schema  # noqa: E402

MD_FILES = sorted(SKILL.glob("*.md")) + sorted(SKILL.glob("references/*.md")) \
    + sorted(SKILL.glob("scripts/*.md"))

CMD_RE = re.compile(r'python\s+(?:"([^"]+)"|(\S+))\s*(.*)')


def commands_in(path):
    """代码块里所有以 python 开头的行 → (脚本名, 参数串)。"""
    out, in_block = [], False
    for raw in path.read_text(encoding="utf-8").splitlines():
        if raw.strip().startswith("```"):
            in_block = not in_block
            continue
        if not in_block:
            continue
        line = raw.strip()
        if not line.startswith("python "):
            continue
        line = re.split(r"\s+#", line)[0]           # 去掉行尾注释
        m = CMD_RE.match(line)
        if not m:
            continue
        target = m.group(1) or m.group(2)
        name = Path(target).stem
        out.append((name, m.group(3).strip(), line))
    return out


def flags_of(parser):
    """parser 实际注册的选项串（不能用 schema 的 dest，`--all` 的 dest 是 `full`）。"""
    flags = set()
    for action in parser._actions:  # noqa: SLF001
        flags.update(action.option_strings)
    return flags


def allowed_flags(script):
    """该脚本可接受的参数：主 parser + 每个子命令的并集。"""
    parser = na_schema.load_parser(script)
    allowed = flags_of(parser)
    for sub in na_schema.subparsers_of(parser).values():
        allowed |= flags_of(sub)
    return allowed


class DocumentedCommandsTest(unittest.TestCase):
    def all_commands(self):
        for f in MD_FILES:
            for script, rest, line in commands_in(f):
                yield f.name, script, rest, line

    def test_scripts_exist(self):
        for doc, script, _, line in self.all_commands():
            with self.subTest(doc=doc, line=line):
                self.assertTrue((ROOT / "scripts" / f"{script}.py").is_file(),
                                f"{doc}: 文档里的 {script}.py 不存在")

    def test_flags_are_registered(self):
        """`--xxx` 必须是脚本真注册过的，否则照抄就是 unrecognized arguments。"""
        for doc, script, rest, line in self.all_commands():
            if not (ROOT / "scripts" / f"{script}.py").is_file() or "..." in rest:
                continue
            used = set(re.findall(r"--[a-z][a-z0-9-]*", re.sub(r'"[^"]*"', '""', rest)))
            for flag in used - allowed_flags(script):
                with self.subTest(doc=doc, flag=flag):
                    self.fail(f"{doc}: {script}.py 没有 {flag}\n  {line}")

    def test_no_positional_book_path(self):
        """书只能靠 `--book` 指：`validate.py <书目录>/data.json` 这种写法跑不通。"""
        for doc, script, rest, line in self.all_commands():
            tokens = re.sub(r'"[^"]*"', '""', rest).split()
            for tok in tokens:
                if tok.endswith("data.json") and not tok.startswith("--"):
                    with self.subTest(doc=doc, token=tok):
                        self.fail(f"{doc}: 位置参数传书路径跑不通，要用 --book \"<书目录>\"\n  {line}")

    def test_shortest_path_covers_the_chain(self):
        """SKILL.md 的最短路径得把「分章 → 定境界 → 抽取自检 → 合并 → 校验 → 出页」串全。"""
        used = []
        block = (SKILL / "SKILL.md").read_text(encoding="utf-8")
        block = block.split("## 最短路径")[1].split("## 跑通了长什么样")[0]
        for line in block.splitlines():
            m = CMD_RE.match(line.strip())
            if m and line.strip().startswith("python "):
                used.append(Path(m.group(1) or m.group(2)).stem)
        for must in ("chunk", "realms", "lint_batch", "merge", "mentions",
                     "validate", "place_levels", "build"):
            self.assertIn(must, used, f"最短路径漏了 {must}.py")
        # 1.8.1 起 realm 体系在抽取前定好，只需要一次 merge
        self.assertEqual(used.count("merge"), 1, used)
        self.assertLess(used.index("realms"), used.index("merge"))


if __name__ == "__main__":
    unittest.main()
