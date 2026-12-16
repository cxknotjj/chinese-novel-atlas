"""原子写助手：成功替换旧文件、失败清理临时文件并保留旧产物/回滚目录。"""

import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import _bootstrap  # noqa: E402,F401
from novel_atlas.store import atomic_write_text, replace_dir  # noqa: E402


class AtomicWriteTextTest(unittest.TestCase):
    def test_replaces_existing_file(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "meta.json"
            p.write_text("old", encoding="utf-8")
            atomic_write_text(p, "new\n", newline="\n")
            self.assertEqual(p.read_text(encoding="utf-8"), "new\n")
            self.assertEqual([x.name for x in Path(td).iterdir()], ["meta.json"])

    def test_failure_keeps_old_file_and_cleans_temp(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "meta.json"
            p.write_text("old", encoding="utf-8")
            with mock.patch("novel_atlas.store.os.replace",
                            side_effect=OSError("disk full")):
                with self.assertRaises(OSError):
                    atomic_write_text(p, "new")
            self.assertEqual(p.read_text(encoding="utf-8"), "old")
            self.assertEqual([x.name for x in Path(td).iterdir()], ["meta.json"])


class ReplaceDirTest(unittest.TestCase):
    def test_replaces_target_and_removes_backup(self):
        with tempfile.TemporaryDirectory() as td:
            target = Path(td) / "chapters"
            target.mkdir()
            (target / "a.txt").write_text("old", encoding="utf-8")
            tmp = Path(td) / ".chapters.tmp"
            tmp.mkdir()
            (tmp / "a.txt").write_text("new", encoding="utf-8")
            replace_dir(tmp, target)
            self.assertEqual((target / "a.txt").read_text(encoding="utf-8"), "new")
            self.assertEqual([x.name for x in Path(td).iterdir()], ["chapters"])

    def test_failure_rolls_back_old_directory(self):
        with tempfile.TemporaryDirectory() as td:
            target = Path(td) / "chapters"
            target.mkdir()
            (target / "a.txt").write_text("old", encoding="utf-8")
            tmp = Path(td) / ".chapters.tmp"
            tmp.mkdir()
            (tmp / "a.txt").write_text("new", encoding="utf-8")
            original = Path.rename
            calls = []

            def fake_rename(self, dst):
                calls.append((self, dst))
                if len(calls) == 2:
                    raise OSError("rename failed")
                return original(self, dst)

            with mock.patch.object(Path, "rename", fake_rename):
                with self.assertRaises(OSError):
                    replace_dir(tmp, target)
            self.assertEqual((target / "a.txt").read_text(encoding="utf-8"), "old")
            self.assertFalse(list(Path(td).glob(".chapters.old.*")))


if __name__ == "__main__":
    unittest.main()
