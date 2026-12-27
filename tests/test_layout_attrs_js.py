"""safeCopy 截断剧透文本时，必须保留布局开关（bug.md #13）。

mainStamp / extent 是作者的地图布局开关，不是剧透内容：地点带 attrs_by_ch 时
旧实现整块替换 attrs，运行期读不到这两个键，强制上主图与区域 sizing 全部失效。
这里用 node 执行 safeCopy，确认两件事：剧透字段仍被替换、布局键仍在。
"""

import json
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NODE = shutil.which("node")


def fn_source() -> str:
    """截出 textAt 与 safeCopy 之间的纯函数（含 LAYOUT_ATTR_KEYS 常量）。"""
    src = (ROOT / "template" / "00-foundation.js").read_text(encoding="utf-8")
    start = src.index("  /* 按章取安全文本")
    end = src.index("  /* 展示序号")
    return src[start:end]


def run_safe_copy(item: dict, cutoff: int) -> dict:
    script = (fn_source() + "\nconst item = " + json.dumps(item, ensure_ascii=False)
              + ";\nprocess.stdout.write(JSON.stringify(safeCopy(item, " + str(cutoff) + ")));")
    proc = subprocess.run([NODE, "-"], input=script, capture_output=True,
                          text=True, encoding="utf-8")
    if proc.returncode != 0:
        raise AssertionError(f"safeCopy 执行失败：\n{proc.stderr}")
    return json.loads(proc.stdout)


@unittest.skipUnless(NODE, "需要 node 执行模板 JS")
class LayoutAttrsTest(unittest.TestCase):
    def test_layout_keys_survive_attrs_by_ch(self):
        item = {"id": "p_a", "name": "某地",
                "attrs": {"mainStamp": True, "extent": 16, "所属势力": "某宗"},
                "attrs_by_ch": {"1": {"所属势力": "某宗"}}}
        got = run_safe_copy(item, 10)
        self.assertEqual(got["attrs"].get("mainStamp"), True)
        self.assertEqual(got["attrs"].get("extent"), 16)
        self.assertEqual(got["attrs"].get("所属势力"), "某宗")

    def test_by_ch_attrs_still_truncates_spoilers(self):
        item = {"id": "p_a", "name": "某地",
                "attrs": {"势力": "后期才加入的宗", "mainStamp": True},
                "attrs_by_ch": {"1": {}}}
        got = run_safe_copy(item, 10)
        self.assertNotIn("势力", got["attrs"])       # 剧透文本仍被替换掉
        self.assertEqual(got["attrs"].get("mainStamp"), True)

    def test_no_attrs_by_ch_keeps_everything(self):
        item = {"id": "p_a", "name": "某地", "attrs": {"mainStamp": True, "extent": 8}}
        got = run_safe_copy(item, 10)
        self.assertEqual(got["attrs"], {"mainStamp": True, "extent": 8})


if __name__ == "__main__":
    unittest.main()
