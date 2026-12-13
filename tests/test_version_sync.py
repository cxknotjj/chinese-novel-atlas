"""VERSION 单一源：写入、校验和 CHANGELOG 只读约束。"""

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import sync_version  # noqa: E402


def _fixture(root: Path, version: str = "4.11.0",
             changelog_version: str = "4.11.0") -> str:
    (root / "skills" / "novel-atlas").mkdir(parents=True)
    (root / ".claude-plugin").mkdir()
    (root / "VERSION").write_text(f"{version}\n", encoding="utf-8")
    (root / "skills" / "novel-atlas" / "SKILL.md").write_text(
        "---\nname: test\nversion: 0.0.1\n---\n", encoding="utf-8")
    for name in ("README.md", "README_EN.md"):
        (root / name).write_text(
            "[![version](https://img.shields.io/badge/version-0.0.1-A6314A)]\n",
            encoding="utf-8")
    (root / ".claude-plugin" / "plugin.json").write_text(
        '{\n  "name": "test",\n  "version": "0.0.1"\n}\n', encoding="utf-8")
    (root / ".claude-plugin" / "marketplace.json").write_text(
        '{\n  "metadata": {\n    "version": "0.0.1"\n  },\n'
        '  "plugins": [\n    {\n      "version": "0.0.1"\n    }\n  ]\n}\n',
        encoding="utf-8")
    changelog = f"# 变更记录\n\n## {changelog_version} — 2026-01-01\n\n- old\n"
    (root / "CHANGELOG.md").write_text(changelog, encoding="utf-8")
    return changelog


class VersionSyncTest(unittest.TestCase):
    def test_write_then_check(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            changelog = _fixture(root)
            changed = sync_version.write(root)
            self.assertEqual(len(changed), 5)
            self.assertTrue(sync_version.check(root))
            self.assertEqual(
                (root / "CHANGELOG.md").read_text(encoding="utf-8"), changelog)

    def test_check_detects_marker_drift(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _fixture(root)
            sync_version.write(root)
            readme = root / "README.md"
            readme.write_text(
                readme.read_text(encoding="utf-8").replace("4.11.0", "4.10.0"),
                encoding="utf-8")
            self.assertFalse(sync_version.check(root))

    def test_check_detects_changelog_drift(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _fixture(root)
            sync_version.write(root)
            changelog = root / "CHANGELOG.md"
            changelog.write_text(
                changelog.read_text(encoding="utf-8").replace("4.11.0", "4.10.0"),
                encoding="utf-8")
            self.assertFalse(sync_version.check(root))

    def test_read_version_rejects_bad_format(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _fixture(root, version="4.11")
            with self.assertRaises(ValueError):
                sync_version.read_version(root)


if __name__ == "__main__":
    unittest.main()
