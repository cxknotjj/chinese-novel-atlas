"""pack_skill 的上传契约：只能两级目录，且打包后仍能跑脚本。

平台（配置技能 → 上传压缩包）只接受「根目录 / 二级目录 / 文件」，
超过就会拒绝解析；而 zipimport 形态又必须真的能加载 novel_atlas 包。
两个约定都在这条测试里守住。
"""

import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FICTIONAL = ROOT / "output" / "fictional" / "data.json"


class PackSkillTest(unittest.TestCase):
    def test_upload_package_is_two_levels_and_runnable(self):
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "novel-atlas.zip"
            subprocess.run(
                [sys.executable, str(ROOT / "scripts" / "pack_skill.py"), "--out", str(out)],
                check=True, capture_output=True, text=True, encoding="utf-8",
            )
            with zipfile.ZipFile(out) as zf:
                names = zf.namelist()
                deepest = max(len(Path(n).parts) for n in names)
                self.assertLessEqual(deepest, 3, "压缩包超过两级目录")
                self.assertIn("novel-atlas/SKILL.md", names)
                self.assertIn("novel-atlas/scripts/novel_atlas.zip", names)
                self.assertFalse([n for n in names if "__pycache__" in n or n.endswith(".pyc")])

            # 解包后在脱离仓库的环境里跑一次校验，确认 zipimport 与平铺素材都能用
            skill = Path(td) / "novel-atlas"
            with zipfile.ZipFile(out) as zf:
                zf.extractall(td)
            work = Path(td) / "work"
            work.mkdir()
            shutil.copy2(FICTIONAL, work / "data.json")
            proc = subprocess.run(
                [sys.executable, str(skill / "scripts" / "validate.py"), "data.json"],
                cwd=work, capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)


if __name__ == "__main__":
    unittest.main()
