"""pack_skill 的上传契约：只能两级目录，且打包后仍能跑脚本。

平台（配置技能 → 上传压缩包）只接受「根目录 / 二级目录 / 文件」，
超过就会拒绝解析；而 novel_atlas 包在安装包里是 scripts/na_*.py 扁平模块，
必须真的能被 _bootstrap 的 MetaPathFinder 加载，且包内不能再套任何归档。
两个约定都在这条测试里守住；另守住压缩前的内容体积不超过 3 MiB。
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FICTIONAL = ROOT / "output" / "fictional"
SKILL = ROOT / "skills" / "novel-atlas"
SIZE_LIMIT = 3 * 1024 * 1024
# 3 MiB 体积检查只在本地跑：CI 里不因体积变化拦合并
IN_CI = os.environ.get("CI", "").lower() == "true" or os.environ.get("GITHUB_ACTIONS") == "true"
TEXT_SUFFIXES = {
    ".py", ".md", ".js", ".css", ".html", ".json", ".jsonl",
    ".txt", ".yml", ".yaml", ".toml", ".svg", ".webmanifest",
}


def _logical_size(path: Path) -> int:
    """按 LF 归一化后的内容体积；Windows 检出的 CRLF 不应算成内容增长。"""
    data = path.read_bytes()
    if path.suffix.lower() in TEXT_SUFFIXES:
        return len(data.replace(b"\r\n", b"\n"))
    return len(data)


class PackSkillTest(unittest.TestCase):
    @unittest.skipIf(IN_CI, "3 MiB 体积检查只在本地跑，CI 不检查")
    def test_unpacked_skill_under_3_mib(self):
        """压缩前的 skill 内容必须小于 3 MiB，超了就在打包前拦下。"""
        files = [p for p in SKILL.rglob("*")
                 if p.is_file() and "__pycache__" not in p.parts and p.suffix != ".pyc"]
        total = sum(_logical_size(p) for p in files)
        self.assertLess(
            total, SIZE_LIMIT,
            f"skill 压缩前 {total / 1024 / 1024:.2f} MiB（{total} B），超过 3 MiB；"
            "先压缩素材或删掉不再引用的文件",
        )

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
                self.assertIn("novel-atlas/scripts/na_pkg_root.py", names)
                self.assertFalse(
                    [n for n in names if n.endswith(".zip") or "__pycache__" in n or n.endswith(".pyc")],
                    "包内不允许出现归档或编译产物",
                )
                if not IN_CI:
                    unpacked = sum(info.file_size for info in zf.infolist())
                    self.assertLessEqual(
                        unpacked, SIZE_LIMIT,
                        f"压缩包解压后 {unpacked} 字节，超过 3 MiB（{SIZE_LIMIT} 字节）；"
                        "平台按解压后的实际字节数拦截",
                    )

            # 解包后在脱离仓库的环境里跑一次校验，确认扁平模块与平铺素材都能用
            skill = Path(td) / "novel-atlas"
            with zipfile.ZipFile(out) as zf:
                zf.extractall(td)
            work = Path(td) / "work"
            work.mkdir()
            shutil.copytree(FICTIONAL / "atlas", work / "atlas")
            proc = subprocess.run(
                [sys.executable, str(skill / "scripts" / "validate.py"), "--book", "."],
                cwd=work, capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)


if __name__ == "__main__":
    unittest.main()
