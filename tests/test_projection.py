"""投影核心层单元测试：cutoff / anomalies / versions / map levels。"""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import _bootstrap  # noqa: E402,F401

from novel_atlas.anomaly_rules import (  # noqa: E402
    build_anomalies, is_dead_status, rule_place_conflict, rule_timeline,
)
from novel_atlas.cutoff import filter_data, reader_meta  # noqa: E402
from novel_atlas.map_levels import compute_map_levels  # noqa: E402
from novel_atlas.store import write_atlas  # noqa: E402
from novel_atlas.versions import create_snapshot, diff_snapshots  # noqa: E402


def base_data():
    return {
        "meta": {
            "schema_version": "2.0", "title": "测试书", "author": "测试",
            "chapters": 30, "chars": 300000, "status": "完结",
            "coverage": {"chapters_done": 20},
        },
        "families": [
            {"id": "fam_01", "name": "默认", "power_kind": "realm", "first_ch": 1},
        ],
        "realms": [
            {"id": "r1", "name": "炼气", "family": "fam_01", "rank": 1, "first_ch": 1},
            {"id": "r2", "name": "筑基", "family": "fam_01", "rank": 2, "first_ch": 1},
            {"id": "r3", "name": "金丹", "family": "fam_01", "rank": 3, "first_ch": 1},
        ],
        "entities": [
            {"id": "e1", "name": "甲", "type": "character", "first_ch": 1,
             "last_ch": 25, "power_history": [{"ch": 5, "realm": "r1"}, {"ch": 21, "realm": "r2"}]},
            {"id": "e2", "name": "乙", "type": "character", "first_ch": 12, "last_ch": 20},
            {"id": "e3", "name": "丙", "type": "character", "first_ch": 2, "last_ch": 2,
             "attrs": {"状态": "死亡"}},
            {"id": "i1", "name": "剑", "type": "item", "first_ch": 1},
        ],
        "relations": [
            {"id": "rel1", "s": "e1", "t": "e3", "type": "alliance", "first_ch": 1},
            {"id": "rel2", "s": "e1", "t": "e2", "type": "conflict", "first_ch": 12},
        ],
        "chapters": [
            {"ch": 1, "title": "开始", "summary": "甲与丙出场", "new_entities": ["e1", "e3"]},
            {"ch": 5, "title": "之后", "summary": "丙再次出现", "new_entities": []},
            {"ch": 12, "title": "乙", "summary": "乙出场", "new_entities": ["e2"]},
            {"ch": 20, "title": "二十", "summary": "乙退场", "new_entities": []},
            {"ch": 25, "title": "二十五", "summary": "甲出场", "new_entities": []},
        ],
        "foreshadows": [
            {"id": "f1", "content": "旧信", "plant_ch": 1, "last_mention_ch": 1,
             "payoff_ch": None, "importance": 0.9},
            {"id": "f2", "content": "玉佩", "plant_ch": 2, "last_mention_ch": 2,
             "payoff_ch": 26, "importance": 0.5},
        ],
        "knowledge": [
            {"id": "k1", "fact": "丙没死", "truth_ch": 10,
             "known_by": [{"entity": "e1", "ch": 8}], "reader_known_ch": 10},
        ],
        "places": [
            {"id": "p1", "name": "某国", "first_ch": 1},
            {"id": "p2", "name": "某海域", "first_ch": 12},
        ],
        "spatial_relations": [
            {"id": "s1", "s": "p1", "t": "p2", "kind": "direction",
             "value": "north_of", "first_ch": 12, "evidence": {"ch": 12, "quote": "某国在北"}},
            {"id": "s2", "s": "p2", "t": "p1", "kind": "direction",
             "value": "north_of", "first_ch": 12, "evidence": {"ch": 12, "quote": "某海域在北"}},
            {"id": "s3", "s": "p1", "t": "p2", "kind": "distance",
             "value": "1000li", "first_ch": 12},
        ],
        "concepts": [
            {"id": "c1", "name": "灵气", "first_ch": 1},
            {"id": "c2", "name": "元婴", "first_ch": 20},
        ],
        "anomalies": [
            {"id": "a1", "kind": "entity_after_last", "title": "丙在后面出现",
             "chapter_range": [2, 5], "evidence": [{"coordinate": "ch5"}]},
            {"id": "a2", "kind": "later", "title": "未来疑点",
             "chapter_range": [21, 25], "evidence": [{"coordinate": "ch21"}]},
        ],
        "map_layout": {
            "nodes": [
                {"place": "p1", "x": 0.2, "y": 0.3},
                {"place": "p2", "x": 0.8, "y": 0.7},
            ],
            "regions": [{"id": "reg1", "layer": "p1", "shape": "land"}],
            "routes": [{"s": "p1", "t": "p2"}],
        },
    }


class CutoffTest(unittest.TestCase):
    def test_future_entities_and_fields_are_cut(self):
        data = base_data()
        out = filter_data(data, 10)
        self.assertEqual([e["id"] for e in out["entities"]], ["e1", "e3", "i1"])
        self.assertNotIn("e2", {e["id"] for e in out["entities"]})
        self.assertEqual(out["_reader"]["cutoff_ch"], 10)
        self.assertTrue(out["_reader"]["is_spoiler_safe"])
        # 未来 power_history / last_ch 不泄露
        e1 = next(e for e in out["entities"] if e["id"] == "e1")
        self.assertEqual([p["ch"] for p in e1["power_history"]], [5])
        self.assertIsNone(e1["last_ch"])

    def test_virtual_geo_container_survives_cutoff(self):
        """L1 分支容器没有首现章，截断时也必须保留，否则子树会掉回旧根。"""
        data = base_data()
        data["places"].append({
            "id": "p0", "name": "某洲", "level": 1, "branch": "continent",
            "virtual": True, "first_ch": 0,
        })
        data["places"][0]["parent"] = "p0"
        out = filter_data(data, 10)
        self.assertIn("p0", {p["id"] for p in out["places"]})

    def test_foreshadow_payoff_and_status_are_derived_at_cutoff(self):
        out = filter_data(base_data(), 10)
        f2 = next(f for f in out["foreshadows"] if f["id"] == "f2")
        self.assertIsNone(f2["payoff_ch"])
        self.assertFalse(any(f.get("payoff_ch") == 26 for f in out["foreshadows"]))

    def test_anomalies_with_future_evidence_are_hidden(self):
        out = filter_data(base_data(), 10)
        self.assertEqual([a["id"] for a in out["anomalies"]], ["a1"])
        self.assertNotIn("a2", {a["id"] for a in out["anomalies"]})

    def test_map_nodes_and_routes_are_cut(self):
        out = filter_data(base_data(), 10)
        self.assertEqual([n["place"] for n in out["map_layout"]["nodes"]], ["p1"])
        self.assertEqual(out["map_layout"]["routes"], [])

    def test_reader_meta(self):
        meta = reader_meta(base_data(), 10)
        self.assertEqual(meta["cutoff_ch"], 10)
        self.assertEqual(meta["total_chapters"], 30)
        self.assertFalse(meta["analysis_complete"])

    def test_relation_evidence_after_cutoff_is_trimmed(self):
        """关系证据只留已读章；证据全在未来的关系整条不进投影。

        冻结副本曾把 ch60 的证据原文原样留在只发前 50 章的文件里。"""
        data = base_data()
        data["relations"][0]["evidence"] = [
            {"coordinate": "ch01:p2", "quote": "甲与丙结盟"},
            {"coordinate": "ch18:p3", "quote": "后来二人反目"},
        ]
        out = filter_data(data, 10)
        rel1 = next(r for r in out["relations"] if r["id"] == "rel1")
        self.assertEqual([e["coordinate"] for e in rel1["evidence"]], ["ch01:p2"])
        # 源数据不被改动
        self.assertEqual(len(data["relations"][0]["evidence"]), 2)

        data["relations"][0]["evidence"] = [{"coordinate": "ch18:p3", "quote": "后来二人反目"}]
        self.assertEqual([r["id"] for r in filter_data(data, 10)["relations"]], [])

        # 没写 evidence 的老数据原样保留；证据全在未来的关系在进度跟上后恢复
        data["relations"][0].pop("evidence")
        data["relations"][1]["evidence"] = [{"coordinate": "ch12:p1", "quote": "甲与乙相遇"}]
        self.assertEqual([r["id"] for r in filter_data(data, 10)["relations"]], ["rel1"])
        self.assertEqual([r["id"] for r in filter_data(data, 20)["relations"]], ["rel1", "rel2"])

    def test_pending_foreshadow_note_is_hidden_behind_cutoff(self):
        """note 按契约放的是回收期的真相；页面不渲染它，冻结副本的文件里却带着。"""
        data = base_data()
        data["foreshadows"][0]["note"] = "第 28 章揭示是某人遗留"
        data["foreshadows"][1]["note"] = "第 26 章回收时的真相"

        def notes(out):
            return {f["id"]: f.get("note") for f in out["foreshadows"]}

        behind = notes(filter_data(data, 10))
        self.assertEqual(behind, {"f1": None, "f2": None})      # f2 回收章 26 > 10，仍算未回收
        # 读到最新分析章时不算未来：照常保留
        latest = notes(filter_data(data, 25))
        self.assertEqual(latest, {"f1": "第 28 章揭示是某人遗留", "f2": "第 26 章回收时的真相"})
        # strict：一律去掉；raw：不处理文字
        self.assertEqual(notes(filter_data(data, 25, redact_text="strict")), {"f1": None, "f2": None})
        self.assertIn("第 28 章", notes(filter_data(data, 10, redact_text=False))["f1"])

    def test_by_ch_text_maps_are_trimmed_to_cutoff(self):
        """attrs_by_ch / lore_by_ch 只留已读章；旧字段 desc_by_ch 不进投影。"""
        data = base_data()
        data["entities"][0]["desc_by_ch"] = {"1": "少年", "18": "宗主", "30": "飞升"}
        data["entities"][0]["attrs_by_ch"] = {"1": {"身份": "弟子"}, "22": {"身份": "长老"}}
        # lore_by_ch 原先用 _int 判断键，JSON 里的字符串键解不出来，从未真正裁过
        data["entities"][0]["lore_by_ch"] = {"1": "开山", "18": "后山禁地"}
        out = filter_data(data, 10)
        self.assertNotIn("desc_by_ch", out["entities"][0])
        self.assertEqual(out["entities"][0]["attrs_by_ch"], {"1": {"身份": "弟子"}})
        self.assertEqual(out["entities"][0]["lore_by_ch"], {"1": "开山"})
        self.assertEqual(out["entities"][0]["attrs"], {"身份": "弟子"})

    def test_brief_summary_replaces_desc_by_progress(self):
        """有生平检查点的实体，简介取 ≤cutoff 的最后一条概要；没有生平的退回 desc。"""
        data = base_data()
        data["entities"][0]["desc"] = "全书视角的甲修介绍"
        data["entity_briefs"] = [
            {"entity": "e1", "ch": 5, "window": [1, 5], "summary": "第 5 章概要"},
            {"entity": "e1", "ch": 10, "window": [6, 10], "summary": "第 10 章概要"},
            {"entity": "e1", "ch": 15, "window": [11, 15], "summary": "第 15 章概要"},
        ]
        for cutoff, want in ((4, ""), (5, "第 5 章概要"), (9, "第 5 章概要"),
                             (10, "第 10 章概要"), (14, "第 10 章概要"),
                             (15, "第 15 章概要"), (19, "第 15 章概要")):
            with self.subTest(cutoff=cutoff):
                out = filter_data(data, cutoff)
                got = next(e for e in out["entities"] if e["id"] == "e1")
                self.assertEqual(got["desc"], want)
                self.assertEqual(got["_text_safety"]["desc"], "safe")
        # 没有生平的实体：全书视角 desc + unbounded
        plain = base_data()
        plain["entities"][0]["desc"] = "全书视角的甲修介绍"
        got = next(e for e in filter_data(plain, 10)["entities"] if e["id"] == "e1")
        self.assertEqual(got["desc"], "全书视角的甲修介绍")
        self.assertEqual(got["_text_safety"]["desc"], "unbounded")

    def test_knowledge_without_truth_chapter_is_dropped(self):
        """没有真相章的认知记录无从判断读者何时可知，不进投影（与 viewer 同口径）。"""
        data = base_data()
        data["knowledge"].append({"id": "k0", "fact": "没有真相章", "known_by": []})
        self.assertEqual([k["id"] for k in filter_data(data, 10)["knowledge"]], ["k1"])

    def test_political_regions_follow_org_first_appearance(self):
        """势力面是叠加层：势力还没登场就不画，控制的地点也只留已读到的。"""
        data = base_data()
        data["map_layout"]["political_regions"] = [
            {"id": "pr_1", "org": "e1", "places": ["p1", "p2"]},
            {"id": "pr_2", "org": "e2", "places": ["p1"]},             # e2 第 12 章才登场
            {"id": "pr_3", "org": "e3", "places": ["p2"],
             "polygon": [[0, 0], [10, 0], [10, 10]]},
            {"id": "pr_4", "org": "e3", "places": ["p2"]},             # 没有可见地点也没有边界
        ]
        kept = {p["id"]: p for p in filter_data(data, 10)["map_layout"]["political_regions"]}
        self.assertEqual(sorted(kept), ["pr_1", "pr_3"])
        self.assertEqual(kept["pr_1"]["places"], ["p1"])
        self.assertEqual(kept["pr_3"]["places"], [])                    # 手写边界仍在
        later = filter_data(data, 20)["map_layout"]["political_regions"]
        self.assertEqual(sorted(p["id"] for p in later), ["pr_1", "pr_2", "pr_3", "pr_4"])


class AnomalyTest(unittest.TestCase):
    def test_entity_after_last_and_death_upgrade(self):
        report = build_anomalies(base_data(), live=10)
        by_kind = {a["kind"]: a for a in report["anomalies"]}
        self.assertIn("death_reappearance", by_kind)
        self.assertEqual(by_kind["death_reappearance"]["entities"], ["e3"])

    def test_foreshadow_unresolved_uses_live_threshold(self):
        report = build_anomalies(base_data(), live=100)
        self.assertIn("foreshadow_unresolved", report["counts"])
        # f2 有 payoff，不能算未回收
        ids = {a["title"] for a in report["anomalies"]}
        self.assertFalse(any("玉佩" in t for t in ids))

    def test_every_anomaly_has_evidence_and_id(self):
        report = build_anomalies(base_data(), live=10)
        for a in report["anomalies"]:
            self.assertTrue(a["id"])
            self.assertTrue(a["evidence"])

    def test_report_is_reproducible(self):
        """同一份 atlas 数据必须得到逐字节相同的报告。

        generated_at 取 meta.analyzed_at 而不是构建时刻，否则每次重跑
        都会在页面数据里写进一个新时间戳，产生几百 KB 的假 diff。
        """
        d = base_data()
        d["meta"]["analyzed_at"] = "2026-11-27T12:00:00Z"
        one = json.dumps(build_anomalies(d, live=10), ensure_ascii=False)
        two = json.dumps(build_anomalies(d, live=10), ensure_ascii=False)
        self.assertEqual(one, two)
        self.assertEqual(json.loads(one)["generated_at"], "2026-11-27T12:00:00Z")

    def test_generated_at_defaults_to_empty_and_can_be_overridden(self):
        # 没有 analyzed_at 就留空，不能退回 time.now()
        self.assertEqual(build_anomalies(base_data(), live=10)["generated_at"], "")
        report = build_anomalies(base_data(), live=10, generated_at="2020-01-01T00:00:00Z")
        self.assertEqual(report["generated_at"], "2020-01-01T00:00:00Z")

    def test_timeline_rule_fires_on_forward_reference(self):
        """正则捕获的是字符串，以前直接交给只认数字的 _ch，恒为 None，规则从未触发。"""
        data = base_data()
        data["chapters"] = [
            {"ch": 10, "title": "回望", "summary": "他想起后来的变故，也就是第50章之后的事。", "hook": ""},
            {"ch": 20, "title": "", "summary": "三十年前，也就是第5章以后，再没人来过。", "hook": ""},
            {"ch": 30, "title": "", "summary": "平静的一天。", "hook": "100章后会怎样？"},
        ]
        found = rule_timeline(data)
        self.assertEqual([(a["chapter_range"], a["title"]) for a in found], [
            ([10, 50], "第 10 章摘要提前引用第 50 章之后的事"),
            ([30, 100], "第 30 章摘要提前引用第 100 章之后的事")])

    def test_place_conflict_reports_each_pair_once(self):
        """以前 (a, b) 与 (b, a) 各报一次，首条证据不同，去重拦不住。"""
        def rel(id_, value, ch):
            return {"id": id_, "s": "p1", "t": "p2", "kind": "direction", "value": value,
                    "first_ch": ch, "evidence": {"ch": ch, "quote": f"{id_} 的原文"}}
        data = base_data()
        data["spatial_relations"] = [rel("sr_a", "south_of", 40), rel("sr_b", "north_of", 5)]
        found = rule_place_conflict(data)
        self.assertEqual(len(found), 1)
        self.assertEqual([e["coordinate"] for e in found[0]["evidence"]], ["ch40", "ch5"])
        self.assertEqual(sum(1 for a in build_anomalies(data)["anomalies"]
                             if a["kind"] == "place_conflict"), 1)
        # 三条里有两对相反组合，仍是同一对地点的一处冲突
        data["spatial_relations"].append(rel("sr_c", "south_of", 60))
        self.assertEqual(len(rule_place_conflict(data)), 1)
        # 同向记录不算冲突
        data["spatial_relations"] = [rel("sr_a", "north_of", 5), rel("sr_c", "north_of", 9)]
        self.assertEqual(rule_place_conflict(data), [])

    def test_death_status_phrases(self):
        """只认明确的死因措辞：「生死未卜」「逃亡」不再升级为「记录已死亡」，
        「被某人所杀」「斩杀」「已故」这些常见写法要认得出来。"""
        for text in ("死亡", "已死", "陨落", "被杀", "身死道消", "被吸干精血而亡",
                     "被仇家所杀", "遭人斩杀", "被围杀", "已故", "被斩首", "形神俱灭",
                     "重伤不治", "被毒杀", "坐化"):
            with self.subTest(dead=text):
                self.assertTrue(is_dead_status(text))
        for text in ("生死未卜", "下落不明，生死不知", "逃亡海外", "假死脱身", "不死之身",
                     "誓死效忠", "流亡", "亡命天涯", "被追杀", "重伤", "闭关", "走火入魔",
                     "被刺杀未遂", "重伤未死"):
            with self.subTest(alive=text):
                self.assertFalse(is_dead_status(text), text)
        # 死亡措辞与「没死」的说法同时出现：拿不准就不升级
        self.assertFalse(is_dead_status("假死脱身，后身亡"))
        # 规则层面：状态写「生死未卜」的仍是较轻的那一类
        data = base_data()
        data["entities"][2]["attrs"] = {"状态": "生死未卜"}
        kinds = {a["kind"] for a in build_anomalies(data, live=10)["anomalies"]}
        self.assertNotIn("death_reappearance", kinds)
        self.assertIn("entity_after_last", kinds)
        data["entities"][2]["attrs"] = {"状态": "被仇家所杀"}
        self.assertIn("death_reappearance",
                      {a["kind"] for a in build_anomalies(data, live=10)["anomalies"]})


class MapLevelTest(unittest.TestCase):
    def test_no_places_is_m0(self):
        d = base_data()
        d["places"] = []
        self.assertEqual(compute_map_levels(d)["global"], "M0")

    def test_layout_without_direction_is_m1(self):
        d = base_data()
        d["spatial_relations"] = []
        self.assertEqual(compute_map_levels(d)["global"], "M1")

    def test_three_direction_edges_is_m2(self):
        d = base_data()
        d["places"][1]["parent"] = "p1"
        levels = compute_map_levels(d)
        self.assertEqual(levels["global"], "M2")
        self.assertEqual(levels["layers"][0]["direction_constraints"], 3)

    def test_time_slices_is_m4(self):
        d = base_data()
        d["map_layout"]["time_slices"] = [{"ch": 1}, {"ch": 10}]
        self.assertEqual(compute_map_levels(d)["global"], "M4")


class VersionTest(unittest.TestCase):
    def test_id_drift_is_detected_by_name(self):
        a = base_data()
        b = base_data()
        b["entities"][0]["id"] = "e1_new"
        with tempfile.TemporaryDirectory() as tmp:
            sa = create_snapshot(a, tmp, label="a")
            sb = create_snapshot(b, tmp, label="b")
            diff = diff_snapshots(sa["path"], sb["path"])
        self.assertFalse(diff["id_stability"]["entities"]["stable"])
        self.assertEqual(diff["id_stability"]["entities"]["changed"]["甲"], ["e1", "e1_new"])

    def test_snapshot_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            snap = create_snapshot(base_data(), tmp, label="x")
            path = Path(snap["path"])
            self.assertTrue(path.exists())
            self.assertEqual(json.loads(path.read_text(encoding="utf-8"))["label"], "x")


class SnapshotCliTest(unittest.TestCase):
    """snapshot.py 的子命令契约：save 需要书目录（写在子命令前后都行），diff 只读两份快照文件。"""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.book = Path(self.tmp.name) / "book"
        self.book.mkdir()
        write_atlas(self.book, base_data())

    def tearDown(self):
        self.tmp.cleanup()

    def run_cli(self, *args):
        return subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "snapshot.py"), *args],
            capture_output=True, text=True, encoding="utf-8")

    def test_save_then_diff(self):
        # --book 写在子命令前后都行；标签写进快照，版本号递增
        first = self.run_cli("--book", str(self.book), "save", "--label", "before")
        self.assertEqual(first.returncode, 0, first.stderr)
        second = self.run_cli("save", "--label", "after", "--book", str(self.book))
        self.assertEqual(second.returncode, 0, second.stderr)
        versions = self.book / "versions"
        self.assertEqual([json.loads(p.read_text(encoding="utf-8"))["label"]
                          for p in (versions / "v1.json", versions / "v2.json")],
                         ["before", "after"])
        # diff 不读书目录、不接 --json，输出就是差分本身
        same = self.run_cli("diff", str(versions / "v1.json"), str(versions / "v2.json"))
        self.assertEqual(same.returncode, 0, same.stderr)
        doc = json.loads(same.stdout)
        self.assertEqual((doc["a"], doc["b"]),
                         (str(versions / "v1.json"), str(versions / "v2.json")))
        self.assertTrue(doc["id_stability"]["entities"]["stable"])
        write_atlas(self.book, {**base_data(), "entities": base_data()["entities"][:1]})
        third = self.run_cli("save", "--book", str(self.book))
        self.assertEqual(third.returncode, 0, third.stderr)
        changed = self.run_cli("diff", str(versions / "v2.json"), str(versions / "v3.json"))
        self.assertEqual(changed.returncode, 0, changed.stderr)
        self.assertEqual(json.loads(changed.stdout)["entities"]["removed"], ["e2", "e3", "i1"])

    def test_save_without_book_is_usage_error(self):
        proc = self.run_cli("save")
        self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
        self.assertIn("--book", proc.stderr)


if __name__ == "__main__":
    unittest.main()
