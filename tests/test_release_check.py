"""发布前检查（#43）：版本标记、skill 副本与临时打包产物一致。"""

import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import _bootstrap  # noqa: E402,F401
import release_check  # noqa: E402


class ReleaseCheckTest(unittest.TestCase):
    def test_repo_passes_preflight(self):
        version, errors = release_check.check()
        self.assertEqual(errors, [])
        self.assertEqual(version, (ROOT / "VERSION").read_text(encoding="utf-8").strip())

    def test_inspect_zip_detects_version_and_structure_problems(self):
        with tempfile.TemporaryDirectory() as td:
            z = Path(td) / "x.zip"
            with zipfile.ZipFile(z, "w") as zf:
                zf.writestr("novel-atlas/SKILL.md", "---\nversion: 0.0.0\n---\n")
                zf.writestr("novel-atlas/a/b/c/d.txt", "too deep")
                zf.writestr("novel-atlas/__pycache__/x.pyc", "bytecode")
            errors = release_check.inspect_zip(z, "9.9.9")
        joined = "\n".join(errors)
        self.assertIn("SKILL.md 的 version", joined)
        self.assertIn("超过两级目录", joined)
        self.assertIn("缺少关键文件", joined)
        self.assertIn("__pycache__", joined)

    def test_inspect_zip_detects_unpacked_size_over_limit(self):
        with tempfile.TemporaryDirectory() as td:
            z = Path(td) / "big.zip"
            with zipfile.ZipFile(z, "w") as zf:
                zf.writestr("novel-atlas/big.txt", b"x" * (release_check.SIZE_LIMIT + 1))
            errors = release_check.inspect_zip(z, "1.0.0")
            ok_zip = Path(td) / "ok.zip"
            with zipfile.ZipFile(ok_zip, "w") as zf:
                zf.writestr("novel-atlas/big.txt", b"x" * release_check.SIZE_LIMIT)
            ok_errors = release_check.inspect_zip(ok_zip, "1.0.0")
        self.assertIn("解压后", "\n".join(errors))
        self.assertFalse(any("解压后" in e for e in ok_errors))


if __name__ == "__main__":
    unittest.main()
