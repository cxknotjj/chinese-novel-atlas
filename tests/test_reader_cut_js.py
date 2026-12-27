"""viewer 端 cutForReader 与 scripts 侧 filter_data 必须是同一口径。

viewer.js 跑在浏览器里，import 不了 Python；两份按进度投影的实现只能靠测试
锁住「同一批输入、同样的输出」，否则冻结副本和页面会各自漏掉不同的东西。
这里用 node 真正执行 cutForReader（纯函数，不碰 DOM），没有 node 时自动跳过。
"""

import json
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import _bootstrap  # noqa: E402,F401

from novel_atlas.cutoff import filter_data  # noqa: E402

NODE = shutil.which("node")


def cut_fn_source() -> str:
    """从源码模块里截出 maxChapter..cutForReader 这一段纯函数。"""
    src = (ROOT / "template" / "00-foundation.js").read_text(encoding="utf-8")
    start = src.index("function maxChapter(data) {")
    return src[start:src.index("  // let 而非 const")]


def js_cut(data: dict, cutoff: int) -> dict:
    script = (cut_fn_source() + "\nconst input = " + json.dumps(data, ensure_ascii=False)
              + ";\nprocess.stdout.write(JSON.stringify(cutForReader(input, " + str(cutoff) + ")));")
    proc = subprocess.run([NODE, "-"], input=script, capture_output=True,
                          text=True, encoding="utf-8")
    if proc.returncode != 0:
        raise AssertionError(f"cutForReader 执行失败：\n{proc.stderr}")
    return json.loads(proc.stdout)


def sample() -> dict:
    """两种投影共用的小样本：章节最大 25、已分析 25，第 20 章有一批新条目登场。"""
    def item(id_, name, first=None):
        return {"id": id_, "name": name, "first_ch": first, "desc": "", "aliases": []}

    return {
        "meta": {"title": "测试书", "chapters": 30, "coverage": {"chapters_done": 25}},
        "chapters": [{"ch": 1, "title": "一"}, {"ch": 20, "title": "二十"}, {"ch": 25, "title": "二十五"}],
        "entities": [dict(item("e1", "甲", 1), type="character", group="g"),
                     dict(item("e2", "乙", 20), type="org", group="g")],
        "relations": [],
        "foreshadows": [
            {"id": "f1", "content": "旧信", "plant_ch": 1, "payoff_ch": None, "note": "回收期的真相"},
            {"id": "f2", "content": "玉佩", "plant_ch": 2, "payoff_ch": 22, "note": "第 22 章的真相"},
        ],
        "knowledge": [
            {"id": "k1", "fact": "甲事", "truth_ch": 5, "reader_known_ch": 5, "known_by": []},
            {"id": "k0", "fact": "没有真相章", "known_by": []},
        ],
        "places": [item("p1", "甲地", 1), item("p2", "乙地", 20)],
        "spatial_relations": [],
        "concepts": [dict(item("c1", "设定一", 1), kind="technique"),
                     dict(item("c2", "设定二", 20), kind="technique"),
                     dict(item("c0", "无首现章"), kind="technique")],
        "realms": [],
        "volumes": [],
        "map_layout": {
            "mode": "schematic", "canvas": [100, 100], "note": "示意",
            "nodes": [{"place": "p1", "x": 10, "y": 10}, {"place": "p2", "x": 50, "y": 50}],
            "regions": [],
            "political_regions": [
                {"id": "pr_1", "org": "e1", "places": ["p1", "p2"]},
                {"id": "pr_2", "org": "e2", "places": ["p1"]},
            ],
        },
    }


def shape(out: dict) -> dict:
    """取两边都该一致的部分（Python 侧多派生的 status 等不比）。"""
    return {
        "entities": [e["id"] for e in out["entities"]],
        "chapters": [c["ch"] for c in out["chapters"]],
        "foreshadows": [(f["id"], f.get("payoff_ch"), f.get("note")) for f in out["foreshadows"]],
        "knowledge": [k["id"] for k in out["knowledge"]],
        "places": sorted(p["id"] for p in out["places"]),
        "concepts": [c["id"] for c in out["concepts"]],
        "political": [(p["id"], p["places"]) for p in out["map_layout"]["political_regions"]],
    }


@unittest.skipIf(NODE is None, "没有 node：无法执行 viewer 的投影函数")
class ReaderCutParityTest(unittest.TestCase):
    def test_same_output_as_filter_data(self):
        for cutoff in (10, 25):
            with self.subTest(cutoff=cutoff):
                self.assertEqual(shape(js_cut(sample(), cutoff)),
                                 shape(filter_data(sample(), cutoff)))

    def test_pending_notes_and_unintroduced_factions_are_hidden(self):
        cut = js_cut(sample(), 10)
        self.assertTrue(all("note" not in f for f in cut["foreshadows"]))
        self.assertEqual([p["id"] for p in cut["map_layout"]["political_regions"]], ["pr_1"])
        self.assertNotIn("c0", {c["id"] for c in cut["concepts"]})

    def test_latest_chapter_keeps_notes(self):
        """读到最新分析章时没有「未来」可言：note 照常参与关键词匹配。"""
        cut = js_cut(sample(), 25)
        self.assertEqual([f.get("note") for f in cut["foreshadows"]],
                         ["回收期的真相", "第 22 章的真相"])

    def test_js_text_at_picks_latest_attrs_snapshot(self):
        script = (cut_fn_source() + "\nconst item = {attrs: {'身份': '长老'}, "
                  "attrs_by_ch: {'10': {'身份': '弟子'}, '50': {'身份': '长老'}}};"
                  "\nprocess.stdout.write(JSON.stringify([5, 10, 30, 50, 99]"
                  ".map(c => textAt(item, 'attrs', c))));")
        proc = subprocess.run([NODE, "-"], input=script, text=True,
                              capture_output=True, encoding="utf-8")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        got = json.loads(proc.stdout)
        self.assertEqual([x["value"] for x in got],
                         [{"身份": "长老"}, {"身份": "弟子"}, {"身份": "弟子"},
                          {"身份": "长老"}, {"身份": "长老"}])
        self.assertEqual([x["state"] for x in got],
                         ["unbounded", "safe", "safe", "safe", "safe"])

    def test_skill_bundle_carries_the_same_function(self):
        """skill 只带合并后的 viewer.js：源码改了没同步，装出去的就是旧口径。"""
        bundle = (ROOT / "skills" / "novel-atlas" / "template" / "viewer.js").read_text(encoding="utf-8")
        self.assertIn(cut_fn_source(), bundle)


if __name__ == "__main__":
    unittest.main()