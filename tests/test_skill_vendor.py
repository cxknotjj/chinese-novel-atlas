"""skill 自包含与提及追踪口径的回归护栏。

两个约定，破一个用户就装不上或算错：

1. `skills/<name>/` 必须与 `scripts/` 同步，否则 `npx skills add` 装到的是旧代码。
2. `mentions.py` 只能在「已分析章」范围内判沉默时长，否则未分析的后文会被算进来。
"""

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
