"""简介按进度三档递进：首现 → 生平概要 → 越过最后检查点显示完整版。

覆盖切片承载 profile 记录、Python / JS 双端同口径、冻结副本门槛前不含完整版文本。
测试数据全部使用甲修 / 乙修 / 甲盟等虚构名。
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))
sys.path.insert(0, str(ROOT / "tests"))
import _bootstrap  # noqa: E402,F401

from novel_atlas.briefs.core import apply_briefs, apply_profiles  # noqa: E402
from novel_atlas.cutoff import filter_data  # noqa: E402
from novel_atlas.diagnostics import Report  # noqa: E402
from novel_atlas.store import ALL_DOMAINS, check_atlas, load_atlas, write_atlas  # noqa: E402
from novel_atlas.validate.schema import check_entity_briefs  # noqa: E402
from test_reader_cut_js import NODE, cut_fn_source  # noqa: E402

FEATURE_JS = ROOT / "template" / "86-entitybriefs.feature.js"
PROFILE_DESC = "甲修完整版人物介绍，出身甲盟、后自立门户，一生守诺重情。"


def sample_data(max_ch: int = 100) -> dict:
    return {
        "meta": {"title": "虚构书", "chapters": max_ch,
                 "coverage": {"chapters_done": max_ch}},
        "chapters": [{"ch": i, "summary": f"第{i}章摘要"} for i in range(1, max_ch + 1)],
        "entities": [
            {"id": "e_jia", "name": "甲修", "type": "character", "first_ch": 3,
             "desc": PROFILE_DESC},
            {"id": "e_yi", "name": "乙修", "type": "character", "first_ch": 3,
             "desc": "乙修全书简介"},
            {"id": "e_old", "name": "丙修", "type": "character", "first_ch": 3,
             "desc": "丙修老书全书简介"},
        ],
        "places": [{"id": "p_jia", "name": "甲山", "first_ch": 3,
                    "desc": "甲山全书简介"}],
        "concepts": [{"id": "c_jia", "name": "甲功", "first_ch": 3, "kind": "technique",
                      "desc": "甲功全书简介"}],
        "relations": [], "foreshadows": [], "knowledge": [], "realms": [], "volumes": [],
        "entity_briefs": [
            {"entity": "e_jia", "ch": 3, "window": [3, 3], "summary": "首现：甲修入门"},
            {"entity": "e_jia", "ch": 40, "window": [4, 40],
             "summary": "前四十章：甲修随师门历练"},
            {"entity": "e_jia", "ch": 80, "window": [41, 80],
             "summary": "第四十一到八十章：甲修小有所成"},
            {"entity": "e_yi", "ch": 3, "window": [3, 3], "summary": "首现：乙修登场"},
            {"entity": "e_yi", "ch": 40, "window": [4, 40], "summary": "前四十章：乙修行走"},
            {"entity": "p_jia", "ch": 3, "window": [3, 3], "summary": "首现：甲山"},
            {"entity": "c_jia", "ch": 3, "window": [3, 3], "summary": "首现：甲功"},
            {"entity": "e_jia", "desc": PROFILE_DESC},
        ],
    }


def pick_desc(data: dict, key: str, eid: str):
    row = next(x for x in data[key] if x["id"] == eid)
    return row.get("desc"), (row.get("_text_safety") or {}).get("desc")


def validate_errors(book: Path):
    rep = Report()
    check_entity_briefs(load_atlas(book, ALL_DOMAINS), rep)
    return rep.errors


class ProfileDescProgressionTest(unittest.TestCase):
    def test_three_stages_and_profile_gate(self):
        data = sample_data()
        want = {
            3: "首现：甲修入门",
            39: "首现：甲修入门",
            40: "前四十章：甲修随师门历练",
            79: "前四十章：甲修随师门历练",
            80: PROFILE_DESC,
            95: PROFILE_DESC,
        }
        for cutoff, expected in want.items():
            out = filter_data(data, cutoff)
            self.assertEqual(pick_desc(out, "entities", "e_jia"), (expected, "safe"),
                             f"cutoff={cutoff} 简介三档不一致")
            if cutoff < 80:
                self.assertNotIn(PROFILE_DESC, json.dumps(out, ensure_ascii=False),
                                 f"cutoff={cutoff} 冻结副本提前携带完整版简介")
                self.assertFalse(any("desc" in cp for cp in out["entity_briefs"]),
                                 f"cutoff={cutoff} 提前放行 profile 记录")
            else:
                self.assertIn({"entity": "e_jia", "desc": PROFILE_DESC}, out["entity_briefs"])

    def test_first_checkpoint_only_does_not_unlock_profile(self):
        data = sample_data()
        data["entity_briefs"] = [
            {"entity": "e_jia", "ch": 3, "window": [3, 3], "summary": "首现：甲修入门"},
            {"entity": "e_jia", "desc": PROFILE_DESC},
        ]
        for cutoff in (3, 40, 80, 95):
            out = filter_data(data, cutoff)
            self.assertEqual(pick_desc(out, "entities", "e_jia"),
                             ("首现：甲修入门", "safe"),
                             f"cutoff={cutoff} 仅有首现检查点时不应放行完整版")
            self.assertEqual([x for x in out["entity_briefs"] if "ch" in x],
                             [{"entity": "e_jia", "ch": 3, "window": [3, 3],
                               "summary": "首现：甲修入门"}])
            self.assertNotIn(PROFILE_DESC, json.dumps(out, ensure_ascii=False))

    def test_no_profile_and_no_checkpoint_fallback(self):
        data = sample_data()
        for cutoff in (40, 80, 95):
            out = filter_data(data, cutoff)
            self.assertEqual(pick_desc(out, "entities", "e_yi"),
                             ("前四十章：乙修行走", "safe"),
                             f"cutoff={cutoff} 无 profile 应保持最后一条概要")
            self.assertEqual(pick_desc(out, "entities", "e_old"),
                             ("丙修老书全书简介", "unbounded"),
                             f"cutoff={cutoff} 无检查点老书应维持原状")

    def test_three_domains_and_strict_mode(self):
        data = sample_data()
        for cutoff in (3, 80):
            for mode in (True, "strict"):
                out = filter_data(data, cutoff, redact_text=mode)
                self.assertEqual(pick_desc(out, "places", "p_jia"),
                                 ("首现：甲山", "safe"))
                self.assertEqual(pick_desc(out, "concepts", "c_jia"),
                                 ("首现：甲功", "safe"))
                want_jia = "首现：甲修入门" if cutoff < 80 else PROFILE_DESC
                self.assertEqual(pick_desc(out, "entities", "e_jia"),
                                 (want_jia, "safe"))
                self.assertEqual(pick_desc(out, "entities", "e_old"),
                                 ("丙修老书全书简介" if mode is True else "",
                                  "unbounded" if mode is True else "hidden"))

    def test_profile_record_in_atlas_slice_survives_apply_and_validate(self):
        with tempfile.TemporaryDirectory() as tmp:
            book = Path(tmp) / "book"
            book.mkdir()
            write_atlas(book, sample_data(60))
            (book / "entity_briefs.json").write_text(json.dumps([
                {"entity": "e_jia", "ch": 3, "window": [3, 3], "summary": "首现：甲修入门"},
                {"entity": "e_jia", "ch": 50, "window": [1, 50], "summary": "前五十章概要"},
            ], ensure_ascii=False), encoding="utf-8")
            n, problems = apply_profiles(book, [{"entity": "e_jia", "desc": PROFILE_DESC}])
            self.assertEqual((n, problems), (1, []))
            slice_items = json.loads((book / "atlas" / "entity_briefs.json").read_text(encoding="utf-8"))
            self.assertIn({"entity": "e_jia", "desc": PROFILE_DESC}, slice_items,
                          "atlas/entity_briefs.json 切片未带 profile 记录")
            self.assertEqual(check_atlas(book), [])
            self.assertEqual(validate_errors(book), [])
            n2, problems2 = apply_briefs(book, [
                {"entity": "e_jia", "ch": 50, "window": [1, 50],
                 "summary": "前五十章概要（复核）"}])
            self.assertEqual((n2, problems2), (1, []))
            slice_items2 = json.loads((book / "atlas" / "entity_briefs.json").read_text(encoding="utf-8"))
            self.assertIn({"entity": "e_jia", "desc": PROFILE_DESC}, slice_items2,
                          "补检查点不应丢失切片中的 profile 记录")
            self.assertEqual(validate_errors(book), [])
            out = filter_data(load_atlas(book, ALL_DOMAINS), 45)
            self.assertEqual(pick_desc(out, "entities", "e_jia"),
                             ("首现：甲修入门", "safe"))
            out2 = filter_data(load_atlas(book, ALL_DOMAINS), 55)
            self.assertEqual(pick_desc(out2, "entities", "e_jia"),
                             (PROFILE_DESC, "safe"))


@unittest.skipIf(NODE is None, "没有 node：无法执行浏览器侧纯函数")
class ProfileDescParityTest(unittest.TestCase):
    def pure_js(self) -> str:
        src = FEATURE_JS.read_text(encoding="utf-8")
        return src[src.index("/* BRIEF_PURE_BEGIN */"):src.index("/* BRIEF_PURE_END */")]

    def test_js_cut_and_apply_match_python_filter_data(self):
        data = sample_data()
        pure = self.pure_js()
        for cutoff in (2, 3, 39, 40, 79, 80, 95):
            js = subprocess.run(
                [NODE, "-"],
                input=cut_fn_source() + "\n" + pure
                + "\nconst full = " + json.dumps(data, ensure_ascii=False) + ";"
                + f"\nconst out = cutForReader(full, {cutoff});"
                + f"\nout.entity_briefs = cutBriefsForReader(full.entity_briefs, {cutoff});"
                + f"\napplyBriefDesc(out, full.entity_briefs, {cutoff});"
                + "\nconst pick = arr => Object.fromEntries((arr || []).map("
                + "x => [x.id, [x.desc, (x._text_safety || {}).desc]]));"
                + "\nprocess.stdout.write(JSON.stringify({briefs: out.entity_briefs,"
                + " entities: pick(out.entities), places: pick(out.places),"
                + " concepts: pick(out.concepts)}));",
                text=True, capture_output=True, encoding="utf-8", check=True)
            got = json.loads(js.stdout)
            py = filter_data(data, cutoff)
            want = {"briefs": py["entity_briefs"]}
            for key in ("entities", "places", "concepts"):
                want[key] = {x["id"]: [x.get("desc"), (x.get("_text_safety") or {}).get("desc")]
                             for x in py[key]}
            self.assertEqual(got, want, f"cutoff={cutoff} 两端三档简介/切片不一致")


if __name__ == "__main__":
    unittest.main()
