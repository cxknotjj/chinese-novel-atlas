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
import tempfile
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

# 仓库侧文档与 skill 自有文档：行内点名的脚本也必须存在。CHANGELOG 是历史、
# design/ 按决策保留旧落点，都不扫。
NAMED_DOCS = ("WORKFLOW.md", "README.md", "README_EN.md", "docs/功能文档.md",
              "skills/novel-atlas/SKILL.md")
NAMED_REF_GLOB = "skills/novel-atlas/references/*.md"
SKILL_ROOT = "skills/novel-atlas"
# 裸记号 `xxx.py`：前后都不能紧贴字母、数字、下划线，前面也不能是点或斜杠
BARE_SCRIPT = re.compile(r"(?<![A-Za-z0-9_./\\])([a-z_][a-z0-9_]*\.py)(?![A-Za-z0-9_])")
# 带目录的写法只认 scripts/ 与 tests/；其余路径（novel_atlas/map/regen.py 等）不是入口
PATH_SCRIPT = re.compile(r"(?<![A-Za-z0-9_])((?:scripts|tests)/[a-z_][a-z0-9_]*\.py)(?![A-Za-z0-9_])")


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


def missing_script_mentions(root: Path = ROOT) -> list[tuple[str, int, str]]:
    """文档里点名、仓库里却不存在的脚本 → [(文档, 行号, 记号)]。

    裸记号查 scripts/ 与 tests/ 下有没有同名文件；`scripts/xxx.py` / `tests/xxx.py`
    按精确路径查，相对仓库根或 skill 目录（安装后的 `scripts/na_*.py` 扁平模块
    只在后者）。只报不修：改名或删入口时，靠它把漏改的文档一行行找出来。
    """
    docs = [root / rel for rel in NAMED_DOCS] + sorted(root.glob(NAMED_REF_GLOB))
    names = {p.name for folder in ("scripts", "tests")
             for p in (root / folder).rglob("*.py") if "__pycache__" not in p.parts}
    bases = (root, root / SKILL_ROOT)
    missing = []
    for doc in docs:
        rel_doc = doc.relative_to(root).as_posix()
        for lineno, line in enumerate(doc.read_text(encoding="utf-8").splitlines(), 1):
            missing += [(rel_doc, lineno, token) for token in BARE_SCRIPT.findall(line)
                        if token not in names]
            missing += [(rel_doc, lineno, rel) for rel in PATH_SCRIPT.findall(line)
                        if not any((base / rel).is_file() for base in bases)]
    return missing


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
        # 最短路径只留一条主线：出现的脚本恰好是 FLOW_SCRIPTS（places 的 write / check 各一次），
        # 可选步骤（切片检查、地点审计、旧书迁移）留在 analyze.md
        self.assertEqual(used, ["chunk", "realms", "catalog", "lint_batch", "merge",
                                "mentions", "places", "validate", "places", "build"], used)
        self.assertEqual(set(used), set(na_schema.FLOW_SCRIPTS))


class SkillMdScopeTest(unittest.TestCase):
    """SKILL.md 常驻上下文，只留一条主线与防错规则；查找性内容按需读 references。"""

    def test_low_frequency_tools_say_when_to_use_them(self):
        analyze = (SKILL / "references" / "analyze.md").read_text(encoding="utf-8")
        for tool in ("seek.py show", "failures.py", "anomalies.py", "project.py",
                     "snapshot.py", "migrate_realms.py"):
            self.assertIn(tool, analyze, f"analyze.md 没写 {tool} 的用法")
        self.assertIn("seek.py", (SKILL / "references" / "ask.md").read_text(encoding="utf-8"))
        self.assertIn("compare.py", (SKILL / "references" / "compare.md").read_text(encoding="utf-8"))

    def test_lookup_material_lives_in_references(self):
        skill = (SKILL / "SKILL.md").read_text(encoding="utf-8")
        cli = (SKILL / "references" / "cli-contract.md").read_text(encoding="utf-8")
        analyze = (SKILL / "references" / "analyze.md").read_text(encoding="utf-8")
        # 旧书迁移 → analyze.md；逐脚本的 --json 字段明细与子命令清单 → cli-contract.md
        self.assertIn("旧书迁移", analyze)
        self.assertNotIn("旧书迁移", skill)
        self.assertNotIn("`leads[]`+`blocked[]`", skill, "逐脚本的 --json 字段明细应只在 cli-contract.md")
        self.assertIn("`leads[]`+`blocked[]`", cli)
        self.assertNotIn("check|write|audit", skill, "逐脚本的子命令清单应只在 cli-contract.md")
        self.assertIn("##### `places.py audit`", cli)


class ScriptMentionTest(unittest.TestCase):
    def test_named_scripts_exist(self):
        self.assertEqual(missing_script_mentions(), [])

    def test_missing_script_is_reported_with_file_and_line(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for rel in NAMED_DOCS + ("skills/novel-atlas/references/analyze.md",
                                     "scripts/chunk.py", "scripts/novel_atlas/map/regen.py",
                                     "skills/novel-atlas/scripts/na_rules.py",
                                     "eval/score.py", "tests/test_chunk.py", "tests/test_seek.py"):
                (root / rel).parent.mkdir(parents=True, exist_ok=True)
                (root / rel).write_text("", encoding="utf-8")
            (root / "WORKFLOW.md").write_text(
                "python scripts/chunk.py --book b\n"
                "跑 gone_entry.py check\n"
                'python "<SKILL_DIR>/scripts/gone_entry.py" --all\n'
                "见 novel_atlas/map/regen.py、eval/score.py\n"
                "缓存 chunk.pyc 不算\n"
                "见 regen.py、scripts/na_rules.py 与 tests/test_chunk.py\n", encoding="utf-8")
            analyze = root / "skills" / "novel-atlas" / "references" / "analyze.md"
            analyze.write_text("see tests/test_seek.py and tests/test_gone.py\n", encoding="utf-8")
            self.assertEqual(missing_script_mentions(root), [
                ("WORKFLOW.md", 2, "gone_entry.py"),
                ("WORKFLOW.md", 3, "scripts/gone_entry.py"),
                ("skills/novel-atlas/references/analyze.md", 1, "tests/test_gone.py"),
            ])


if __name__ == "__main__":
    unittest.main()
