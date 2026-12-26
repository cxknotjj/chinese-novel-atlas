"""skill 自包含与提及追踪口径的回归护栏。

两个约定，破一个用户就装不上或算错：

1. `skills/<name>/` 必须与 `scripts/` 同步，否则 `npx skills add` 装到的是旧代码。
2. `mentions.py` 只能在「已分析章」范围内判沉默时长，否则未分析的后文会被算进来。
"""

import ast
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import _bootstrap  # noqa: E402,F401
from novel_atlas.store import write_atlas  # noqa: E402
sys.path.insert(0, str(ROOT / "scripts"))

import mentions  # noqa: E402
import sync_skills  # noqa: E402

PACKAGE_NAME = "novel_atlas"


def _imports(path: Path) -> list[tuple[str, int, tuple[str, ...]]]:
    """文件里每条 import → (模块名, 相对层级, 导入的名)，函数内的 import 也算。"""
    out = []
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            out += [(alias.name, 0, ()) for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            out.append((node.module or "", node.level, tuple(a.name for a in node.names)))
    return out


def _package_of(package: Path, path: Path) -> list[str]:
    """包内文件的 __package__：`a/b.py` 与 `a/__init__.py` 都属于 `novel_atlas.a`。"""
    return [PACKAGE_NAME, *path.relative_to(package).parent.parts]


def _resolve(scripts: Path, package: Path, src: Path, module: str, level: int, names):
    """一条 import 落到的 (包内文件, 入口脚本)。包外的名字只认同目录的入口脚本
    （`from seek import load_chapters` 这种）；标准库不跟。"""
    if level:
        base = _package_of(package, src)
        base = base[:len(base) - (level - 1)] + (module.split(".") if module else [])
    else:
        base = module.split(".") if module else []
    if base and base[0] == PACKAGE_NAME:
        files = []
        for dotted in [".".join(base), *(".".join([*base, n]) for n in names)]:
            target = package.joinpath(*dotted.split(".")[1:])
            for candidate in (target.with_suffix(".py"), target / "__init__.py"):
                if candidate.is_file():
                    files.append(candidate)
        return files, []
    entry = f"{base[0]}.py" if base else ""
    return [], [entry] if entry and (scripts / entry).is_file() else []


def reachable_modules(scripts: Path, entries) -> set[str]:
    """从入口出发沿 import 能走到的包内模块，返回它们的扁平文件名。"""
    package = scripts / PACKAGE_NAME
    queue = [scripts / name for name in entries]
    seen, found = set(), set()
    while queue:
        path = queue.pop()
        if path in seen:
            continue
        seen.add(path)
        for module, level, names in _imports(path):
            files, sibling = _resolve(scripts, package, path, module, level, names)
            queue += [scripts / name for name in sibling] + files
            for f in files:
                found.add(f)
                # import 子模块会先加载沿途每个包的 __init__，它们的 import 也算数
                for parent in f.parents:
                    found.add(parent / "__init__.py")
                    if parent == package:
                        break
    return {sync_skills.flat_name(f.relative_to(package))
            for f in found if f.is_file()}


class SkillVendorTest(unittest.TestCase):
    def test_vendored_skills_match_source(self):
        """副本必须与生成结果一致；改了 scripts/ 忘了同步，这里会失败。"""
        proc = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "sync_skills.py"), "--check"],
            capture_output=True, text=True, encoding="utf-8",
        )
        self.assertEqual(proc.returncode, 0,
                         "skill 副本与源码不一致，跑 python scripts/sync_skills.py\n"
                         + proc.stdout + proc.stderr)

    def test_packaged_manifest_only_references_bundled_web_assets(self):
        """skill 包 manifest 不能把源 kit 的 worlds/renderer 带进来。"""
        root = ROOT / "skills" / "novel-atlas"
        manifest = json.loads((root / "atlas-kit" / "manifest.json").read_text(encoding="utf-8"))
        self.assertNotIn("worlds", manifest)
        self.assertNotIn("renderer", manifest)
        self.assertNotIn("asset_count", manifest)
        files = [a.get("file") for a in
                 (manifest.get("assets") or []) + (manifest.get("support_assets") or [])]
        self.assertEqual(manifest["web_asset_count"], len(files))
        self.assertEqual(manifest["raster_count"], len(files))
        self.assertNotIn("SVG", manifest["style"])
        for rel in files:
            self.assertTrue((root / "atlas-kit" / rel).is_file(), f"包内缺 {rel}")

    def test_generated_scripts_are_marked(self):
        """skill 下每个 .py 都是生成副本，必须带来源头；shebang 可占第一行。"""
        for p in sorted((ROOT / "skills" / "novel-atlas" / "scripts").glob("*.py")):
            lines = p.read_text(encoding="utf-8").splitlines()
            head = lines[1] if lines and lines[0].startswith("#!") else lines[0]
            self.assertIn("由 scripts/sync_skills.py 从", head,
                          f"{p.name} 缺少生成头，可能被手改过")

    def test_version_sync_is_repo_only(self):
        """版本同步是仓库维护工具，不应进入 skill 包。"""
        self.assertFalse((ROOT / "skills" / "novel-atlas" / "scripts"
                          / "sync_version.py").exists())

    def _docs(self):
        """入口 + 六份按需流程文档。

        schema.md / web-contract.md 等是数据契约，里面谈仓库根的 `scripts/`
        是正常的；只有流程文档里的命令必须在安装后的 skill 里跑得通。
        """
        root = ROOT / "skills"
        flows = ("analyze", "ask", "audit", "compare", "export", "map")
        return sorted(root.glob("*/SKILL.md")) + [
            root / "novel-atlas" / "references" / f"{name}.md" for name in flows]

    def test_skill_docs_do_not_point_at_repo_root(self):
        """文档里不能出现 `python scripts/x.py`——skill 装完没有仓库根。"""
        for p in self._docs():
            text = p.read_text(encoding="utf-8")
            self.assertNotIn("python scripts/", text, f"{p.name} 仍指向仓库根")

    def test_script_entries_exist_in_skill(self):
        """文档提到的每个脚本都必须真的在 skill 目录里。"""
        missing = []
        for p in self._docs():
            skill_root = p.parent if p.name == "SKILL.md" else p.parent.parent
            text = p.read_text(encoding="utf-8")
            for rel in set(__import__("re").findall(r"<SKILL_DIR>/scripts/([A-Za-z0-9_]+\.py)", text)):
                if not (skill_root / "scripts" / rel).exists():
                    missing.append(f"{skill_root.name}/{rel}")
        self.assertEqual(missing, [], f"skill 里缺这些脚本：{missing}")

    def test_one_skill_routes_to_six_workflows(self):
        """上传界面一次只能选一个 SKILL.md，六个流程必须在一个 skill 内。"""
        root = ROOT / "skills"
        entries = sorted(root.glob("*/SKILL.md"))
        self.assertEqual([p.parent.name for p in entries], ["novel-atlas"])
        d = root / "novel-atlas"
        skill = entries[0].read_text(encoding="utf-8")
        for name in ("analyze", "ask", "audit", "compare", "export", "map"):
            self.assertTrue((d / "references" / f"{name}.md").exists(), f"缺流程 {name}")
            self.assertIn(f"references/{name}.md", skill, f"入口没路由到 {name}")
        self.assertTrue((d / "scripts" / "audit.py").exists())
        self.assertTrue((d / "scripts" / "atlas_map.py").exists())

    def test_frontmatter_name_is_platform_asset_name(self):
        """平台资产名首次上传即固定；目录名 novel-atlas 不能反过来覆盖它。

        1.2.9 曾因为把 frontmatter 改成 novel-atlas 导致整包上传被拒，
        而安装目录名、命令路径、插件名都仍是 novel-atlas——这两个名字
        刻意不同，README 必须说清，测试负责防止再次「顺手统一」。
        """
        skill = (ROOT / "skills" / "novel-atlas" / "SKILL.md").read_text(encoding="utf-8")
        name = next(line.split(":", 1)[1].strip()
                    for line in skill.splitlines() if line.startswith("name:"))
        self.assertEqual(name, "webnovel-world-atlas")
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn("skill 列表里出现 `webnovel-world-atlas` 即成功", readme)

    def test_version_markers_align(self):
        """VERSION / SKILL.md / plugin / marketplace / CHANGELOG 的版本号必须一致。"""
        def from_frontmatter(path):
            for line in path.read_text(encoding="utf-8").splitlines():
                if line.startswith("version:"):
                    return line.split(":", 1)[1].strip().strip('"')
            self.fail(f"{path} 没有 version 字段")

        version = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
        changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
        # 「未发布 / 追加」段不升版本号，取第一个形如 `## x.y.z` 的标题
        heading = next(line for line in changelog.splitlines() if line.startswith("## "))
        plugin = json.loads((ROOT / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
        market = json.loads((ROOT / ".claude-plugin" / "marketplace.json").read_text(encoding="utf-8"))
        versions = {
            version,
            from_frontmatter(ROOT / "skills" / "novel-atlas" / "SKILL.md"),
            plugin["version"],
            market["metadata"]["version"],
            market["plugins"][0]["version"],
            heading.replace("## ", "", 1).split()[0],
        }
        self.assertEqual(len(versions), 1, f"版本号不一致：{sorted(versions)}")

    def test_prune_protects_skill_owned_scripts(self):
        """prune 曾把 skill 自有的 audit.py 当成「多余文件」删掉。"""
        import importlib.util

        spec = importlib.util.spec_from_file_location(
            "sync_skills", ROOT / "scripts" / "sync_skills.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)

        root = ROOT / "skills" / "novel-atlas"
        self.assertTrue(mod.is_own(root, root / "SKILL.md"))
        self.assertTrue(mod.is_own(root, root / "references" / "analyze.md"))
        # 同步进来的文件不享受保护，否则漂移永远清不掉
        self.assertFalse(mod.is_own(root, root / "scripts" / "anomalies.py"))
        self.assertFalse(mod.is_own(root, root / "scripts" / "audit.py"))
        self.assertTrue((root / "scripts" / "audit.py").exists())


class VendorReachabilityTest(unittest.TestCase):
    """随包分发的每个模块都必须有入口 import 得到，否则它只是装进用户磁盘的死代码。"""

    def test_closure_follows_absolute_relative_nested_and_lazy_imports(self):
        with tempfile.TemporaryDirectory() as tmp:
            scripts = Path(tmp) / "scripts"
            files = {
                "alpha.py": "import novel_atlas.a\nfrom novel_atlas.b import thing\n",
                "beta.py": "from gamma import run\n",                # 入口 → 同目录入口
                "gamma.py": "import novel_atlas.d\n",
                "novel_atlas/__init__.py": "",
                "novel_atlas/a/__init__.py": "from .x import go\n",
                "novel_atlas/a/x.py": "def go(): pass\n",
                "novel_atlas/b.py": "def thing():\n    from .c import helper\n",   # 函数内 import
                "novel_atlas/c.py": "def helper(): pass\n",
                "novel_atlas/d.py": "run = 1\n",
                "novel_atlas/dead.py": "never = True\n",
            }
            for rel, text in files.items():
                (scripts / rel).parent.mkdir(parents=True, exist_ok=True)
                (scripts / rel).write_text(text, encoding="utf-8")
            self.assertEqual(reachable_modules(scripts, ["alpha.py", "beta.py"]),
                             {"na_pkg_root.py", "na_pkg_a.py", "na_a_x.py",
                              "na_b.py", "na_c.py", "na_d.py"})

    def test_every_vendored_module_is_reachable(self):
        entries = [Path(rel).name for rel in sync_skills.entry_scripts_generated()]
        reachable = reachable_modules(ROOT / "scripts", entries)
        vendored = {Path(rel).name for rel in sync_skills.flatten_package()}
        self.assertEqual(
            sorted(vendored - reachable), [],
            "这些模块随包分发，却没有任何入口 import 得到：接进运行时，或加进 REPO_ONLY_MODULES")


class SkillCliContractTest(unittest.TestCase):
    """安装后的 CLI 帮助与报错不能把新用户指回仓库根。"""

    def test_public_help_uses_installed_paths(self):
        skill = ROOT / "skills" / "novel-atlas"
        entries = sorted(
            p for p in (skill / "scripts").glob("*.py")
            if not p.name.startswith(("na_", "_"))
            and p.name not in {"sync_skills.py", "pack_skill.py", "accuracy.py"}
        )
        self.assertTrue(entries)
        for entry in entries:
            proc = subprocess.run(
                [sys.executable, str(entry), "--help"],
                capture_output=True, text=True, encoding="utf-8",
            )
            text = proc.stdout + proc.stderr
            self.assertEqual(proc.returncode, 0, f"{entry.name} --help 失败：{text}")
            self.assertNotIn("python scripts/", text,
                             f"{entry.name} 的 --help 仍指向仓库根：{text}")
            self.assertNotIn("书目录（含 data.json", text,
                             f"{entry.name} 的 --help 仍把 data.json 当档案主体：{text}")

    def test_missing_atlas_hint_uses_skill_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            book = Path(tmp) / "book"
            book.mkdir()
            (book / "data.json").write_text("{}", encoding="utf-8")
            proc = subprocess.run(
                [sys.executable, str(ROOT / "scripts" / "validate.py"),
                 "--book", str(book)],
                capture_output=True, text=True, encoding="utf-8",
            )
            self.assertNotEqual(proc.returncode, 0)
            text = proc.stdout + proc.stderr
            self.assertIn("<SKILL_DIR>/scripts/slices.py", text)
            self.assertNotIn("python scripts/slices.py", text)


class MentionsScopeTest(unittest.TestCase):
    """只分析了前 5 章时，第 8 章的提及不能算数。"""

    def test_missing_data_gets_friendly_error(self):
        """缺 atlas 时给下一步提示，不把 traceback 甩给新用户。

        这个目录里只有 chapters/、没有 data.json：不是旧格式书，提示必须指向
        merge.py。以前这里断言的是 migrate，等于把「新书被叫去迁移」的 bug
        锁成了预期行为。
        """
        with tempfile.TemporaryDirectory() as tmp:
            book = Path(tmp) / "book"
            book.mkdir()
            proc = subprocess.run(
                [sys.executable, str(ROOT / "scripts" / "mentions.py"),
                 "--book", str(book), "apply"],
                capture_output=True, text=True, encoding="utf-8",
            )
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn("merge.py", proc.stderr)
            self.assertNotIn("migrate", proc.stderr)
            self.assertNotIn("Traceback", proc.stderr)

    def _make_book(self, tmp: str) -> Path:
        book = Path(tmp)
        (book / "chapters").mkdir()
        for ch in range(1, 11):
            body = "第%d章\n" % ch + ("某专有词出现了。" if ch in (1, 8) else "无关内容。")
            (book / "chapters" / f"ch-{ch:04d}.txt").write_text(body, encoding="utf-8")
        data = {
            "meta": {"title": "测试书", "chapters": 10,
                     "coverage": {"chapters_done": 5}},
            "chapters": [{"ch": c, "summary": ""} for c in range(1, 6)],
            "entities": [{"id": "e1", "name": "某专有词", "type": "concept"}],
            "foreshadows": [{"id": "f1", "content": "某专有词的下落", "plant_ch": 1}],
        }
        write_atlas(book, data)
        return book

    def test_chapters_are_truncated_to_analyzed_range(self):
        with tempfile.TemporaryDirectory() as tmp:
            book = self._make_book(tmp)
            corpus, spans = mentions.load_chapters(book / "chapters", up_to=5)
            self.assertEqual([s[0] for s in spans], [1, 2, 3, 4, 5])
            self.assertEqual(mentions.chapters_of(corpus, spans, "某专有词"), [1],
                             "第 8 章还没分析，不应计入最后提及")

    def test_apply_keeps_last_mention_inside_range(self):
        with tempfile.TemporaryDirectory() as tmp:
            book = self._make_book(tmp)
            proc = subprocess.run(
                [sys.executable, str(ROOT / "scripts" / "mentions.py"), "--book", str(book), "apply"],
                capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            saved = json.loads((book / "atlas" / "foreshadows.json").read_text(encoding="utf-8"))
            fs = saved[0]
            self.assertEqual(fs["last_mention_ch"], 1)
            # 已分析 5 章、阈值 50（下限），所以不该判超期
            self.assertNotEqual(fs["status"], "overdue")


if __name__ == "__main__":
    unittest.main()
