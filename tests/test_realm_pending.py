"""体系外的境界名进待处理清单；战力时间线的去重键（bug.md #33、#37、#38）。

三件事：
- 批次里写了体系里没有的境界名时，merge 收进 realms.pending.json、不进 atlas/；
  agent 在清单里写结论后按结论生效，merge 重跑不丢结论。
- realms.json 不存在时不再从批次凑体系。
- 同章允许有多条时间线，去重键统一为 (章号, 境界, 小阶段)。

扫描脚本只负责召回，这里同样不判断一个名字是不是境界，只看收集与应用是否正确。
"""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))
import _bootstrap  # noqa: E402,F401
from novel_atlas.merge.realms import (  # noqa: E402
    apply_pending, apply_power_history, collect_pending, load_realms, merge_pending,
    order_power_history, read_pending)

PENDING = "realms.pending.json"


def run(script, *args):
    return subprocess.run([sys.executable, str(SCRIPTS / script), *args],
                          capture_output=True, text=True, encoding="utf-8")


def dump(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


FAMILY = {"id": "fam_01", "name": "默认", "power_kind": "realm", "first_ch": 1,
          "desc": "", "verified": True, "evidence": None}


def scan_realm(name, rank):
    return {"name": name, "family_name": "默认", "rank": rank, "path": None, "stages": [],
            "first_ch": 1, "desc": "", "aliases": [], "origin": "enum", "confidence": 0.9,
            "verified": True, "conflicts": [], "evidence": {}}


# 扫描层里已经有「炼气」「筑基」两级；「心境」是扫描时判过不是境界的候选
SCAN = {"schema": "realms-scan/1", "note": "", "chapters": 3,
        "families": [{"name": "默认", "power_kind": "realm", "first_ch": 1}],
        "realms": [scan_realm("炼气", 1), scan_realm("筑基", 2)],
        "excluded": [{"name": "心境", "kind": "noise", "reason": "", "origin": "suffix",
                      "evidence": {}}],
        "candidates": [], "definitions": [], "stages": [], "edges": [], "warnings": [],
        "meta": {}}

HISTORY = [
    {"ch": 1, "realm": "炼气", "stage": "", "note": ""},
    {"ch": 1, "realm": "筑基", "stage": "", "note": "这一条写的是名字，不是 id"},
    {"ch": 2, "realm": "化神", "stage": "", "note": "原文说他已到化神"},
    {"ch": 2, "realm": "筑基期", "stage": "", "note": ""},
    {"ch": 2, "realm": "心魔", "stage": "", "note": ""},
    {"ch": 2, "realm": "心境", "stage": "", "note": "扫描已判过不是境界"},
    {"ch": 3, "realm": "神游", "stage": "", "note": ""},
]
BATCH_REALMS = [{"name": "元婴", "first_ch": 3, "desc": "批次 realms 里的条目"}]
# agent 复核后的结论：化神是境界；筑基期是筑基的别名；心魔不是境界；神游还没看
CONCLUSIONS = {
    "化神": {"status": "realm", "family": "默认", "rank": 4},
    "筑基期": {"status": "alias", "alias_of": "筑基"},
    "心魔": {"status": "ignore"},
}


def write_book(root, history=HISTORY, with_realms=True, batch_realms=BATCH_REALMS):
    book = Path(root) / "book"
    (book / "chapters").mkdir(parents=True)
    (book / "out").mkdir()
    for i in (1, 2, 3):
        (book / "chapters" / f"ch-{i:04d}.txt").write_text("他在山中修行。\n", encoding="utf-8")
    if with_realms:
        dump(book / "realms.scan.json", SCAN)
        assert run("realms.py", "--book", str(book), "synthesize").returncode == 0
    # 体系里有同名的，就按 id 写（抽取时的常规写法）；其余写名字
    ids = {r["name"]: r["id"] for r in json.loads(
        (book / "realms.json").read_text(encoding="utf-8"))["realms"]} if with_realms else {}
    batch = {"entities": [{"id": "e_a", "name": "甲", "type": "character", "aliases": [],
                           "first_ch": 1, "desc": "修士", "attrs": {},
                           "power_history": [dict(p, realm=ids.get(p["realm"], p["realm"]))
                                             for p in history]}],
             "relations": [], "places": [], "foreshadows": [],
             "chapters": [{"ch": i, "title": f"第{i}章", "summary": "他修行。", "hook": ""}
                          for i in (1, 2, 3)],
             "realms": batch_realms}
    dump(book / "out" / "batch-01.json", batch)
    return book


def realm_ids(book):
    return {r["name"]: r["id"] for r in json.loads(
        (book / "realms.json").read_text(encoding="utf-8"))["realms"]}


def timeline(book):
    ents = json.loads((book / "atlas" / "entities.json").read_text(encoding="utf-8"))
    return [(p["ch"], p["realm"]) for p in ents[0]["power_history"]]


def pending(book):
    return json.loads((book / PENDING).read_text(encoding="utf-8"))


def conclude(book, conclusions):
    """模拟 agent：在清单里给指定名字写上结论，其余不动。"""
    data = pending(book)
    for it in data["items"]:
        for key, value in conclusions.get(it["name"], {}).items():
            it[key] = value
    dump(book / PENDING, data)


class PendingListTest(unittest.TestCase):
    """merge 收集清单；agent 写结论；再跑 merge 按结论生效。"""

    def test_unknown_names_are_collected_and_held_back(self):
        with tempfile.TemporaryDirectory() as tmp:
            book = write_book(tmp)
            done = run("merge.py", "--book", str(book))
            self.assertEqual(done.returncode, 0, done.stderr)
            items = {it["name"]: it for it in pending(book)["items"]}
            self.assertEqual(set(items), {"化神", "筑基期", "心魔", "神游", "元婴"})
            self.assertEqual(items["化神"]["seen"][0]["entity"], "甲")
            self.assertEqual(items["化神"]["seen"][0]["ch"], 2)
            self.assertEqual(items["化神"]["seen"][0]["note"], "原文说他已到化神")
            self.assertEqual(items["元婴"]["seen"][0]["entity"], "")
            self.assertTrue(all(it["status"] == "pending" for it in items.values()))
            # 只有体系里的两条进 atlas/；写了名字的那条被换成 id
            ids = realm_ids(book)
            self.assertEqual(timeline(book), [(1, ids["炼气"]), (1, ids["筑基"])])
            self.assertIn("待处理境界名 5 个", done.stdout)
            # 校验不再因为体系外的境界报错
            self.assertNotIn("规则6", run("validate.py", "--book", str(book)).stdout)
            # 抽取过程中的目录也能看到这份清单
            catalog = run("catalog.py", "--book", str(book)).stdout
            self.assertIn("体系里还没有的境界名（5 个", catalog)
            self.assertIn("化神｜ch2 甲｜待处理", catalog)

    def test_conclusions_take_effect_and_survive_reruns(self):
        with tempfile.TemporaryDirectory() as tmp:
            book = write_book(tmp)
            run("merge.py", "--book", str(book))
            conclude(book, CONCLUSIONS)
            first = run("merge.py", "--book", str(book))
            self.assertEqual(first.returncode, 0, first.stderr)
            ids = realm_ids(book)
            # 别名改写到筑基；心魔被丢弃；化神还没 synthesize、神游还没看，都不进 atlas/
            self.assertEqual(timeline(book), [(1, ids["炼气"]), (1, ids["筑基"]),
                                              (2, ids["筑基"])])
            self.assertIn("待处理境界名 2 个", first.stdout)
            self.assertIn("已标为境界、还没进 realms.json", first.stdout)
            self.assertIn("化神", first.stdout)
            self.assertEqual({it["name"]: it["status"] for it in pending(book)["items"]}["心魔"],
                             "ignore")

            # synthesize 把清单里确认的境界并入 realms.json
            done = run("realms.py", "--book", str(book), "synthesize")
            self.assertEqual(done.returncode, 0, done.stderr)
            spec = json.loads((book / "realms.json").read_text(encoding="utf-8"))
            new = [r for r in spec["realms"] if r["name"] == "化神"]
            self.assertEqual(len(new), 1)
            self.assertEqual((new[0]["rank"], new[0]["family"], new[0]["origin"],
                              new[0]["first_ch"]), (4, "fam_01", "manual", 2))
            self.assertEqual(len(spec["realms"]), 3)

            second = run("merge.py", "--book", str(book))
            ids = realm_ids(book)
            self.assertEqual(timeline(book), [(1, ids["炼气"]), (1, ids["筑基"]),
                                              (2, ids["筑基"]), (2, new[0]["id"])])
            self.assertNotIn("规则6", run("validate.py", "--book", str(book)).stdout)
            self.assertIn("待处理境界名 2 个", second.stdout)
            # review 也提示还有没处理的
            self.assertIn("体系里没有的境界名", run("realms.py", "--book", str(book), "review").stdout)

    def test_alias_with_unknown_target_is_reported_and_held_back(self):
        with tempfile.TemporaryDirectory() as tmp:
            book = write_book(tmp)
            run("merge.py", "--book", str(book))
            conclude(book, {"筑基期": {"status": "alias", "alias_of": "筑其"}})
            done = run("merge.py", "--book", str(book))
            self.assertEqual(done.returncode, 0, done.stderr)
            self.assertIn("标为别名、但 alias_of 认不出", done.stdout)
            self.assertIn("筑基期 → 筑其", done.stdout)
            self.assertEqual(timeline(book), [(1, realm_ids(book)["炼气"]),
                                              (1, realm_ids(book)["筑基"])])

    def test_rerun_keeps_conclusions_and_does_not_rewrite_the_same_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            book = write_book(tmp)
            run("merge.py", "--book", str(book))
            conclude(book, CONCLUSIONS)
            run("merge.py", "--book", str(book))
            once = (book / PENDING).read_bytes()
            run("merge.py", "--book", str(book))
            self.assertEqual((book / PENDING).read_bytes(), once)
            by_name = {it["name"]: it for it in pending(book)["items"]}
            self.assertEqual(by_name["化神"]["rank"], 4)
            self.assertEqual(by_name["筑基期"]["alias_of"], "筑基")

    def test_broken_list_stops_the_merge_instead_of_being_overwritten(self):
        with tempfile.TemporaryDirectory() as tmp:
            book = write_book(tmp)
            (book / PENDING).write_text("{not json", encoding="utf-8")
            done = run("merge.py", "--book", str(book))
            self.assertNotEqual(done.returncode, 0)
            self.assertIn(PENDING, done.stderr)
            self.assertEqual((book / PENDING).read_text(encoding="utf-8"), "{not json")

    def test_realm_without_rank_is_reported_by_synthesize(self):
        with tempfile.TemporaryDirectory() as tmp:
            book = write_book(tmp)
            run("merge.py", "--book", str(book))
            conclude(book, {"化神": {"status": "realm", "family": "默认"}})
            done = run("realms.py", "--book", str(book), "synthesize")
            self.assertNotEqual(done.returncode, 0)
            self.assertIn("化神", done.stderr)
            self.assertIn("rank", done.stderr)

    def test_book_without_problems_gets_no_list_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            book = write_book(tmp, history=HISTORY[:2], batch_realms=[])
            done = run("merge.py", "--book", str(book))
            self.assertEqual(done.returncode, 0, done.stderr)
            self.assertFalse((book / PENDING).exists())
            self.assertNotIn("待处理境界名", done.stdout)

    def test_no_realms_json_no_longer_builds_a_system_from_batches(self):
        """没有 realms.json：批次写的境界不成体系，名字全部进清单等人处理。"""
        with tempfile.TemporaryDirectory() as tmp:
            book = write_book(tmp, with_realms=False, batch_realms=[
                {"id": "r_x", "name": "炼气", "order": 1},
                {"id": "r_y", "name": "筑基", "order": 2}])
            done = run("merge.py", "--book", str(book))
            self.assertEqual(done.returncode, 0, done.stderr)
            self.assertEqual(json.loads((book / "atlas" / "realms.json").read_text(
                encoding="utf-8")), [])
            self.assertEqual({it["name"] for it in pending(book)["items"]},
                             {"炼气", "筑基", "化神", "筑基期", "心魔", "心境", "神游"})
            self.assertIn("没有 realms.json", done.stdout)


class DedupKeyTest(unittest.TestCase):
    """去重键统一为 (章号, 境界, 小阶段)。"""

    def test_same_chapter_entries_are_kept_when_realm_or_stage_differs(self):
        with tempfile.TemporaryDirectory() as tmp:
            book = write_book(tmp, history=[], batch_realms=[])
            ids = realm_ids(book)
            out = book / "out"
            base = json.loads((out / "batch-01.json").read_text(encoding="utf-8"))
            first = dict(base)
            first["entities"] = [{"id": "e_b", "name": "乙", "type": "character", "aliases": [],
                                  "first_ch": 10, "desc": "修士", "attrs": {},
                                  "power_history": [{"ch": 10, "realm": ids["炼气"], "stage": "初期"}]}]
            second = json.loads(json.dumps(base))
            second["entities"] = [{"id": "e_b", "name": "乙", "type": "character", "aliases": [],
                                   "first_ch": 10, "desc": "修士", "attrs": {},
                                   "power_history": [{"ch": 10, "realm": ids["炼气"], "stage": "中期"},
                                                     {"ch": 10, "realm": ids["筑基"], "stage": ""}]}]
            dump(out / "batch-01.json", first)
            dump(out / "batch-02.json", second)
            spec = json.loads((book / "realms.json").read_text(encoding="utf-8"))
            spec["power_history"] = {"e_b": [{"ch": 10, "realm": ids["炼气"], "stage": "后期"}]}
            dump(book / "realms.json", spec)
            done = run("merge.py", "--book", str(book))
            self.assertEqual(done.returncode, 0, done.stderr)
            ents = json.loads((book / "atlas" / "entities.json").read_text(encoding="utf-8"))
            # 同章的多条按层次、小阶段排；人工补的「后期」排在它所属境界的最后一档
            got = [(p["ch"], p["realm"], p.get("stage") or "") for p in ents[0]["power_history"]]
            self.assertEqual(got, [(10, ids["炼气"], "初期"), (10, ids["炼气"], "中期"),
                                   (10, ids["炼气"], "后期"), (10, ids["筑基"], "")])
            self.assertNotIn("规则6", run("validate.py", "--book", str(book)).stdout)

    def test_timeline_is_ordered_by_chapter_then_level_then_stage(self):
        realms = [{"id": "r_qi", "name": "练气", "family": "fam_01", "rank": 1,
                   "stages": ["初期", "中期", "后期"]},
                  {"id": "r_body", "name": "炼体", "family": "fam_00", "rank": 9,
                   "stages": []},
                  {"id": "r_base", "name": "筑基", "family": "fam_01", "rank": 2,
                   "stages": ["初期", "中期"]}]

        def stages(hist):
            ents = [{"id": "e_a", "power_history": hist}]
            order_power_history(ents, realms)
            return [(p["ch"], p["realm"], p.get("stage") or "") for p in ents[0]["power_history"]]

        scrambled = [{"ch": 10, "realm": "r_base", "stage": "中期"},
                     {"ch": 9, "realm": "r_base"},
                     {"ch": 10, "realm": "r_qi", "stage": "中期"},
                     {"ch": 10, "realm": "r_qi"},
                     {"ch": 10, "realm": "r_qi", "stage": "初期"},
                     {"ch": 10, "realm": "r_body"}]
        self.assertEqual(stages(scrambled), [
            (9, "r_base", ""),
            (10, "r_body", ""),          # 别的族排在前，族内层次不参与比较
            (10, "r_qi", ""),            # 没写小阶段的排在具名小阶段之前
            (10, "r_qi", "初期"), (10, "r_qi", "中期"), (10, "r_base", "中期")])

    def test_manual_timeline_wins_only_on_the_same_key(self):
        ents = [{"id": "e_a", "name": "甲",
                 "power_history": [{"ch": 10, "realm": "r_1", "stage": "初期", "note": "批次"},
                                   {"ch": 10, "realm": "r_1", "stage": "初期", "note": "批次，重复"},
                                   {"ch": 10, "realm": "r_2", "note": "批次"}]}]
        realms = [{"id": "r_1", "name": "炼气", "family": "fam_01", "rank": 1, "stages": []},
                  {"id": "r_2", "name": "筑基", "family": "fam_01", "rank": 2, "stages": []}]
        manual = {"e_a": [{"ch": 10, "realm": "r_1", "stage": "初期", "note": "人工核过"},
                          {"ch": 10, "realm": "r_1", "stage": "后期", "note": "人工核过"}]}
        apply_power_history(ents, {}, realms, manual)
        kept = sorted((p["ch"], p["realm"], p.get("stage") or "", p["note"])
                      for p in ents[0]["power_history"])
        self.assertEqual(kept, [(10, "r_1", "初期", "人工核过"), (10, "r_1", "后期", "人工核过"),
                                (10, "r_2", "", "批次")])


class PendingFunctionsTest(unittest.TestCase):
    def test_load_realms_without_spec_is_empty(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(load_realms(Path(tmp), [("b", {"realms": [{"name": "炼气"}]})]),
                             ([], [], [], {}))

    def test_collect_skips_known_ids_names_and_excluded(self):
        realms = [{"id": "r_a", "name": "炼气", "aliases": ["练气"]},
                  {"id": "r_b", "name": "筑基"}]
        batches = [("batch-01.json", {
            "entities": [{"name": "甲", "power_history": [
                {"ch": 1, "realm": "r_a"}, {"ch": 1, "realm": "练气"},
                {"ch": 2, "realm": "化神", "note": "n"}, {"ch": 2, "realm": "心境"}]}],
            "realms": [{"name": "元婴", "first_ch": 2}, {"name": "筑基", "first_ch": 1}]}),
            ("batch-02.json", {"entities": [{"name": "乙", "power_history": [
                {"ch": 9, "realm": "化神"}]}]})]
        found = collect_pending(batches, realms, [{"name": "心境"}])
        self.assertEqual(set(found), {"化神", "元婴"})
        self.assertEqual([s["entity"] for s in found["化神"]], ["甲", "乙"])
        self.assertEqual(found["元婴"][0]["batch"], "batch-01.json")

    def test_merge_pending_refreshes_seen_and_keeps_everything_else(self):
        existing = [{"name": "化神", "status": "realm", "family": "默认", "rank": 4,
                     "stages": ["初"], "alias_of": None, "seen": [{"ch": 1}]}]
        merged = merge_pending(existing, {"神游": [{"ch": 3}]})["items"]
        by_name = {it["name"]: it for it in merged}
        self.assertEqual(by_name["化神"],
                         {"name": "化神", "status": "realm", "family": "默认", "rank": 4,
                          "stages": ["初"], "alias_of": None, "seen": []})
        self.assertEqual(by_name["神游"]["status"], "pending")
        self.assertEqual(by_name["神游"]["seen"], [{"ch": 3}])

    def test_apply_pending_resolves_names_aliases_and_holds_the_rest(self):
        realms = [{"id": "r_a", "name": "炼气"}, {"id": "r_b", "name": "筑基"}]
        items = [{"name": "练气", "status": "alias", "alias_of": "炼气"},
                 {"name": "心魔", "status": "ignore"},
                 {"name": "化神", "status": "realm", "family": "默认", "rank": 4}]
        ents = [{"power_history": [
            {"ch": 1, "realm": "r_a"}, {"ch": 1, "realm": "筑基"}, {"ch": 2, "realm": "练气"},
            {"ch": 2, "realm": "心魔"}, {"ch": 2, "realm": "化神"}, {"ch": 3, "realm": "神游"}]}]
        dropped, waiting = apply_pending(ents, items, realms)
        self.assertEqual([p["realm"] for p in ents[0]["power_history"]], ["r_a", "r_b", "r_a"])
        self.assertEqual(dropped, 3)
        self.assertEqual(waiting, {"化神", "神游"})


if __name__ == "__main__":
    unittest.main()
