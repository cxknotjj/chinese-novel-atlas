"""书级重要角色复核表、merge important override 与 targets --approve 测试。

测试只用甲/乙/丙等虚构代号，不写小说专有名词。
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
sys.path.insert(0, str(Path(__file__).resolve().parent))
import _bootstrap  # noqa: E402,F401

from novel_atlas.briefs.importance import counting_names, review_important  # noqa: E402
from novel_atlas.merge.entities import merge_entities  # noqa: E402
from novel_atlas.merge.frequency import count_name_mentions  # noqa: E402
from novel_atlas.merge.overrides import important_ids  # noqa: E402
from novel_atlas.names import norm  # noqa: E402
from novel_atlas.store import read_slice, write_atlas  # noqa: E402
from test_analysis_first_brief import brief, write_book  # noqa: E402


def run_cli(script, *args):
    return subprocess.run([sys.executable, str(SCRIPTS / script), *args],
                          capture_output=True, text=True, encoding="utf-8")


def freq_for(texts_by_ch, entities):
    names = set()
    for e in entities:
        names.add(e.get("name") or "")
        names.update(e.get("aliases") or [])
    return count_name_mentions(texts_by_ch, names)


class CountingNamesTest(unittest.TestCase):
    def test_filters_generic_short_collision_and_dedupes(self):
        e = {"name": "甲本名", "aliases": [
            "甲尊号", "甲本名", "甲尊号", "长老", "丙", "乙正名",
        ]}
        # 乙正名 是另一个实体的正名（撞正名）；长老 是泛称；丙 过短；甲本名 与正名 norm 相同静默去重
        other_norms = {norm("甲本名"), norm("乙正名"), norm("丁无关")}
        kept, excluded = counting_names(e, other_norms)
        self.assertEqual(kept, ["甲本名", "甲尊号"])
        reasons = {x["alias"]: x["reason"] for x in excluded}
        self.assertNotIn("甲本名", reasons)
        self.assertEqual(reasons.get("长老"), "泛称")
        self.assertEqual(reasons.get("丙"), "过短")
        self.assertEqual(reasons.get("乙正名"), "撞正名")
        self.assertEqual(len(excluded), 3, f"不应重复计入或误伤合法别名：{excluded}")


class ReviewImportantPureTest(unittest.TestCase):
    def setUp(self):
        self.entities = [
            {"id": "e_main", "name": "甲主", "type": "character", "aliases": ["甲尊"], "first_ch": 1, "important": True},
            {"id": "e_spread", "name": "乙广", "type": "character", "aliases": ["乙号"], "first_ch": 2},
            {"id": "e_burst", "name": "丙爆", "type": "character", "aliases": [], "first_ch": 2},
            {"id": "e_aliasdom", "name": "丁藏", "type": "character", "aliases": ["灵地"], "first_ch": 3},
            {"id": "e_org", "name": "戊宗", "type": "org", "aliases": [], "first_ch": 1, "important": True},
            {"id": "e_cross", "name": "己凤", "type": "character", "aliases": [], "first_ch": 4},
            {"id": "e_cross", "name": "己凤", "type": "item", "aliases": [], "first_ch": 4},
        ]
        # 修正重复 id 的测试数据：同名跨类用两个不同 id 同名
        self.entities[6] = {"id": "e_cross2", "name": "己凤", "type": "item", "aliases": [], "first_ch": 4}
        self.texts = {
            1: "甲主 甲尊 甲主。戊宗初立。",
            2: "乙广在此。乙号随行。丙爆丙爆丙爆丙爆丙爆丙爆丙爆丙爆。",
            3: "乙广与甲尊同行。丁藏提及。灵地灵地灵地灵地灵地灵地灵地灵地灵地灵地灵。",
            4: "己凤现身。",
        }
        self.relations = [
            {"s": "e_spread", "t": "e_main", "type": "social"},
            {"s": "e_burst", "t": "e_spread", "type": "conflict"},
            {"s": "e_burst", "t": "e_main", "type": "conflict"},
        ]
        self.briefs = [{"entity": "e_spread", "ch": 2, "summary": "概要"}, {"entity": "e_spread", "ch": 3, "summary": "概要2"}]
        self.merge_log = {"clusters": [{"final_id": "e_spread", "merged_ids": ["e_spread", "e_old1", "e_old2"]}]}

    def test_marked_candidates_scope_order_and_union_chapters(self):
        freqs = freq_for(self.texts, self.entities)
        out = review_important(self.entities, self.relations, self.briefs, self.merge_log, freqs, 2)
        self.assertTrue(out["chapters_available"])
        self.assertEqual(out["mode"], "review")
        # marked 只含 character 且 important is True（org 的 important=true 不进 marked）
        self.assertEqual([r["id"] for r in out["marked"]], ["e_main"])
        self.assertEqual(out["top"], 2)
        # 乙广：出现章并集为 {1? 无, 2, 3} = 2 章（ch2 内乙广+乙号同章只算 1 章，ch3 有乙广）→ 实为 {2,3}=2 章
        # 用更清晰的核对：乙广在 ch2、ch3 出现 = 2 章；丙爆只在 ch2 刷 8 次 = 1 章 → 出现章数优先让乙广排第一
        by_id = {r["id"]: r for r in out["candidates"]}
        # top_n=2 先取全部比较顺序：另跑一次 top_n=10 验证完整排序
        full = review_important(self.entities, self.relations, self.briefs, self.merge_log, freqs, 10)
        cand_ids = [r["id"] for r in full["candidates"]]
        self.assertNotIn("e_main", cand_ids)
        self.assertNotIn("e_org", cand_ids)
        self.assertLess(cand_ids.index("e_spread"), cand_ids.index("e_burst"), "出现章数必须优先于单章刷屏提及次数")
        spread = next(r for r in full["candidates"] if r["id"] == "e_spread")
        self.assertEqual(spread["chapters"], 2)
        self.assertEqual(spread["mentions"], freqs[norm("乙广")].count + freqs[norm("乙号")].count)
        self.assertEqual(spread["degree"], 2)
        self.assertEqual(spread["checkpoints"], 2)
        self.assertIn("多别名/多合并 id", spread["flags"])
        # top_n 截断不影响 marked 完整
        self.assertEqual(len(out["candidates"]), 2)
        self.assertEqual(len(out["marked"]), 1)
        self.assertEqual(len(by_id) <= 2, True)

    def test_top_names_and_six_flags(self):
        freqs = freq_for(self.texts, self.entities)
        out = review_important(self.entities, self.relations, self.briefs, self.merge_log, freqs, 50)
        all_rows = {r["id"]: r for r in out["marked"] + out["candidates"]}
        dom = all_rows["e_aliasdom"]
        self.assertIn("别名主导", dom["flags"])
        self.assertLessEqual(len(dom["top_names"]), 3)
        self.assertEqual(dom["top_names"][0]["name"], "灵地")
        self.assertGreater(dom["top_names"][0]["count"], dom["mentions"] * 0.8)
        # 正名占绝对多数不得触发「别名主导」
        main_row = all_rows["e_main"]
        self.assertNotIn("别名主导", main_row["flags"])
        self.assertIn("同名跨类", all_rows["e_cross"]["flags"])
        self.assertIn("无关系", dom["flags"])

    def test_generic_and_collision_excluded_from_mentions_and_flagged(self):
        ents = [
            {"id": "e1", "name": "庚修", "type": "character", "aliases": ["长老", "辛正名"]},
            {"id": "e2", "name": "辛正名", "type": "character", "aliases": []},
        ]
        texts = {1: "庚修说过话。辛正名也在场。长老多如牛毛。长老又来了。辛正名再行礼。"}
        freqs = freq_for(texts, ents)
        out = review_important(ents, [], [], None, freqs, 10)
        row = next(r for r in out["candidates"] if r["id"] == "e1")
        self.assertEqual(row["mentions"], freqs[norm("庚修")].count)
        self.assertIn("泛称别名被剔除", row["flags"])
        self.assertIn("别名撞他人正名被剔除", row["flags"])
        ex = {x["alias"]: x["reason"] for x in row["excluded_aliases"]}
        self.assertEqual(ex.get("长老"), "泛称")
        self.assertEqual(ex.get("辛正名"), "撞正名")

    def test_no_chapter_texts_falls_back_to_degree_and_checkpoints(self):
        out = review_important(self.entities, self.relations, self.briefs, self.merge_log, None, 10)
        self.assertFalse(out["chapters_available"])
        self.assertTrue(all(r["mentions"] == 0 and r["chapters"] == 0 for r in out["candidates"]))
        self.assertEqual(out["candidates"][0]["id"], "e_spread", "无正文时按 degree/checkpoints 排第一（degree=2 最高且非 e_main）")


class ReviewSignalCalibrationTest(unittest.TestCase):
    """4.58.0 降噪：首现前倒挂、正名泛称沉底、共享别名剔除。"""

    def _review(self, entities, texts, top=50):
        freqs = freq_for(texts, entities)
        return review_important(entities, [], [], None, freqs, top)

    def test_pre_first_inversion_flag_thresholds(self):
        # 首现 20、总出现 30 章 → 首现前 19 章（≥10 且 ≥50%）触发
        ents = [{"id": "e_pre", "name": "甲名", "type": "character", "aliases": [], "first_ch": 20}]
        out = self._review(ents, {ch: "甲名" for ch in range(1, 31)})
        row = out["candidates"][0]
        self.assertEqual(row["chapters"], 30)
        self.assertEqual(row["pre_chapters"], 19)
        self.assertIn("首现前命中倒挂", row["flags"])

        # 首现 10（首现前固定 9 章 < PRE_FIRST_MIN=10）不触发
        ents9 = [{"id": "e_nine", "name": "甲名", "type": "character", "aliases": [], "first_ch": 10}]
        out9 = self._review(ents9, {ch: "甲名" for ch in range(1, 31)})
        self.assertEqual(out9["candidates"][0]["pre_chapters"], 9)
        self.assertNotIn("首现前命中倒挂", out9["candidates"][0]["flags"])

        # 比例不足 50% 不触发：首现 20、总出现 39 章 → 首现前 19/39 = 48.7%
        out_ratio = self._review(ents, {ch: "甲名" for ch in range(1, 40)})
        row_r = out_ratio["candidates"][0]
        self.assertEqual((row_r["chapters"], row_r["pre_chapters"]), (39, 19))
        self.assertNotIn("首现前命中倒挂", row_r["flags"])

        # 首现 1 或缺 first_ch 不触发
        for ent in (
            {"id": "e_one", "name": "甲名", "type": "character", "aliases": [], "first_ch": 1},
            {"id": "e_none", "name": "甲名", "type": "character", "aliases": []},
        ):
            got = self._review([ent], {ch: "甲名" for ch in range(1, 31)})["candidates"][0]
            self.assertEqual(got["pre_chapters"], 0)
            self.assertNotIn("首现前命中倒挂", got["flags"])

    def test_primary_generic_flagged_and_sunk_before_top_truncation(self):
        ents = [
            {"id": "e_long", "name": "长老", "type": "character", "aliases": [], "first_ch": 1},
            {"id": "e_green", "name": "绿", "type": "character", "aliases": [], "first_ch": 1},
            {"id": "e_good", "name": "丙明", "type": "character", "aliases": [], "first_ch": 1},
        ]
        texts = {ch: "长老 绿 丙明" for ch in range(1, 21)}
        out = self._review(ents, texts, top=10)
        rows = {r["id"]: r for r in out["candidates"]}
        self.assertIn("正名是泛称/单字", rows["e_long"]["flags"])
        self.assertIn("正名是泛称/单字", rows["e_green"]["flags"])
        self.assertNotIn("正名是泛称/单字", rows["e_good"]["flags"])
        # 章数/提及完全相同时，正常正名排前，泛称/单字沉底
        self.assertEqual(out["candidates"][0]["id"], "e_good")
        self.assertEqual({r["id"] for r in out["candidates"][1:]}, {"e_long", "e_green"})
        # 沉底在 top 截断前生效
        out1 = self._review(ents, texts, top=1)
        self.assertEqual([r["id"] for r in out1["candidates"]], ["e_good"])

    def test_shared_alias_excluded_from_all_owners_and_flagged(self):
        ents = [
            {"id": "e_x", "name": "甲大", "type": "character", "aliases": ["同号"]},
            {"id": "e_y", "name": "乙二", "type": "character", "aliases": ["同号"]},
            {"id": "e_z", "name": "丙三", "type": "character", "aliases": ["同号"]},
            {"id": "e_u", "name": "丁四", "type": "character", "aliases": ["丁专"]},
        ]
        texts = {1: "甲大 同号。乙二 同号。丙三 同号。丁四 丁专。同号。"}
        out = self._review(ents, texts, top=10)
        rows = {r["id"]: r for r in out["candidates"]}
        for eid in ("e_x", "e_y", "e_z"):
            row = rows[eid]
            ex = {x["alias"]: x["reason"] for x in row["excluded_aliases"]}
            self.assertEqual(ex.get("同号"), "撞别名")
            self.assertIn("别名撞他人别名被剔除", row["flags"])
            self.assertEqual(row["mentions"], 1, "共享别名不得再计入任何一方")
        self.assertEqual(rows["e_u"]["mentions"], 2)
        self.assertNotIn("别名撞他人别名被剔除", rows["e_u"]["flags"])
        # 兼容旧两参调用：不传 shared_norms 时同号仍保留
        kept, excluded = counting_names(
            {"name": "甲大", "aliases": ["同号"]}, {norm("甲大"), norm("乙二"), norm("丙三")})
        self.assertEqual(kept, ["甲大", "同号"])
        self.assertEqual(excluded, [])
        kept2, excluded2 = counting_names(
            {"name": "甲大", "aliases": ["同号"]}, {norm("甲大"), norm("乙二")}, {norm("同号")})
        self.assertEqual(kept2, ["甲大"])
        self.assertEqual(excluded2, [{"alias": "同号", "reason": "撞别名"}])

    def test_shared_primary_names_not_treated_as_shared_alias(self):
        ents = [
            {"id": "e_1", "name": "同正", "type": "character", "aliases": []},
            {"id": "e_2", "name": "同正", "type": "character", "aliases": []},
        ]
        out = self._review(ents, {1: "同正 同正"}, top=10)
        for row in out["candidates"]:
            self.assertEqual(row["mentions"], 2)
            self.assertNotIn("别名撞他人别名被剔除", row["flags"])

    def test_marked_keeps_atlas_order_even_with_generic_primary(self):
        ents = [
            {"id": "e_first", "name": "长老", "type": "character", "first_ch": 1, "important": True},
            {"id": "e_second", "name": "甲主", "type": "character", "first_ch": 1, "important": True},
        ]
        out = self._review(ents, {1: "长老 甲主"}, top=10)
        self.assertEqual([r["id"] for r in out["marked"]], ["e_first", "e_second"])
        self.assertIn("正名是泛称/单字", out["marked"][0]["flags"])


class MergeImportantOverrideTest(unittest.TestCase):
    def batches(self):
        return [("batch-01.json", {
            "entities": [
                {"id": "e_a", "name": "甲一", "type": "character", "aliases": [], "first_ch": 1, "important": True},
                {"id": "e_b", "name": "乙二", "type": "character", "aliases": [], "first_ch": 1, "important": False},
                {"id": "e_c", "name": "丙三", "type": "character", "aliases": [], "first_ch": 1},
            ],
            "relations": [], "chapters": [], "places": [], "concepts": [], "foreshadows": [],
        })]

    def test_important_ids_validation(self):
        self.assertEqual(important_ids({}), [])
        self.assertEqual(important_ids({"important": []}), [])
        self.assertEqual(important_ids({"important": ["e_a", " e_b ", "e_a"]}), ["e_a", "e_b"])
        for bad in ("e_a", ["e_a", 123], [""], ["   "], {"x": 1}):
            with self.assertRaises(SystemExit, msg=f"非法 important 值应报错：{bad}"):
                important_ids({"important": bad})

    def test_merge_union_only_true_and_missing_tracking(self):
        ents, id_map, log = merge_entities(
            self.batches(), overrides={"important": ["e_b", "e_ghost", "e_ghost"]},
            generated_at="fixed")
        by_id = {e["id"]: e for e in ents}
        # 允许 id 重映射时按 name 查
        by_name = {e["name"]: e for e in ents}
        self.assertIs(by_id.get("e_a", by_name["甲一"]).get("important"), True)
        self.assertIs(by_name["乙二"].get("important"), True, "override 必须把批次 false 补为 true（override 白名单并集）")
        self.assertNotIn("important", by_name["丙三"])
        self.assertEqual(log["summary"]["important_override_missing"], 1)
        self.assertEqual(log["important_override_missing"], ["e_ghost"])

    def test_invalid_override_fails_fast_and_absent_keeps_log_unchanged(self):
        base_ents, _m, base_log = merge_entities(self.batches(), overrides=None, generated_at="fixed")
        _e2, _m2, log2 = merge_entities(self.batches(), overrides={"merge": []}, generated_at="fixed")
        self.assertEqual(json.dumps(base_log, sort_keys=True), json.dumps(log2, sort_keys=True))
        self.assertNotIn("important_override_missing", base_log)
        self.assertNotIn("important_override_missing", base_log["summary"])
        self.assertTrue(all("important" in e and e["important"] is True for e in base_ents if e["name"] == "甲一"))
        for bad in ("e_a", ["e_a", 7]):
            with self.assertRaises(SystemExit):
                merge_entities(self.batches(), overrides={"important": bad}, generated_at="fixed")


class TargetsCliReviewAndApproveTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.book = Path(self.tmp.name) / "book"
        self.book.mkdir(parents=True)
        self.data = {
            "meta": {"title": "测试书", "chapters": 2},
            "entities": [
                {"id": "e_a", "name": "甲主", "type": "character", "group": "甲盟", "aliases": ["甲尊"], "first_ch": 1, "important": True, "desc": "简介"},
                {"id": "e_b", "name": "乙配", "type": "character", "group": "甲盟", "aliases": ["乙号"], "first_ch": 1},
                {"id": "e_c", "name": "丙从", "type": "character", "group": "甲盟", "aliases": [], "first_ch": 2},
                {"id": "e_org", "name": "甲宗", "type": "org", "group": "甲盟", "aliases": [], "first_ch": 1, "important": True},
            ],
            "places": [], "relations": [{"s": "e_b", "t": "e_a", "type": "social", "weight": 0.5, "first_ch": 1}],
            "chapters": [{"ch": 1, "title": "一", "summary": "s"}, {"ch": 2, "title": "二", "summary": "s"}],
            "foreshadows": [], "concepts": [], "realms": [], "volumes": [], "entity_mentions": [],
            "entity_briefs": [{"entity": "e_b", "ch": 1, "window": [1, 1], "summary": "首现简介"}],
        }
        write_atlas(self.book, self.data)
        (self.book / "bio_targets.json").write_text('{"schema":"bio-targets/1","entities":["甲主"]}', encoding="utf-8")
        (self.book / "merge_overrides.json").write_text(
            json.dumps({"canonical": {"e_old": "e_new"}, "important": ["e_a"]}, ensure_ascii=False), encoding="utf-8")
        (self.book / "chapters").mkdir()
        (self.book / "chapters" / "ch-0001.txt").write_text("甲主 甲尊 乙配 乙号。乙配又说话。", encoding="utf-8")
        (self.book / "chapters" / "ch-0002.txt").write_text("甲主再出场，丙从露面。", encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def snapshot_files(self):
        return {p.relative_to(self.book).as_posix(): p.read_bytes()
                for p in self.book.rglob("*") if p.is_file() and "manifest.json" not in p.name}

    def test_review_is_readonly_and_outputs_tables_and_json(self):
        before = self.snapshot_files()
        r = run_cli("brief.py", "--book", str(self.book), "targets", "--review", "--top", "5", "--json")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        doc = json.loads(r.stdout)
        self.assertTrue(doc["ok"])
        self.assertEqual(doc["mode"], "review")
        self.assertTrue(doc["chapters_available"])
        self.assertEqual([m["id"] for m in doc["marked"]], ["e_a"])
        cands = {c["id"]: c for c in doc["candidates"]}
        self.assertIn("e_b", cands)
        self.assertEqual(cands["e_b"]["mentions"], 3)  # 乙配 2 次 + 乙号 1 次
        self.assertNotIn("甲宗", [m["name"] for m in doc["marked"]])
        self.assertEqual(self.snapshot_files(), before, "--review 不得改动书目录任何文件")

        r2 = run_cli("brief.py", "--book", str(self.book), "targets", "--review", "--top", "2")
        self.assertEqual(r2.returncode, 0, r2.stdout + r2.stderr)
        self.assertIn("已标重要角色", r2.stdout)
        self.assertIn("未标候选", r2.stdout)
        self.assertEqual(self.snapshot_files(), before)

    def test_review_without_chapters_and_mutex_errors(self):
        import shutil
        shutil.rmtree(self.book / "chapters")
        r = run_cli("brief.py", "--book", str(self.book), "targets", "--review", "--json")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        doc = json.loads(r.stdout)
        self.assertFalse(doc["chapters_available"])

        for args in (
            ("targets",),
            ("targets", "--from-important", "--review"),
            ("targets", "--review", "--top", "0"),
            ("targets", "--from-important", "--top", "5"),
        ):
            proc = run_cli("brief.py", "--book", str(self.book), *args)
            self.assertEqual(proc.returncode, 2, f"{args} 应以参数错误退出 2：{proc.returncode}")

    def test_approve_parses_refs_preserves_keys_and_is_atomic_on_error(self):
        ov_path = self.book / "merge_overrides.json"
        before = ov_path.read_bytes()
        # 解析失败（不存在 + 非 character org）→ 退出 1，不写任何字节
        bad = run_cli("brief.py", "--book", str(self.book), "targets", "--approve", "乙配,不存在的人,甲宗", "--json")
        self.assertEqual(bad.returncode, 1, bad.stdout + bad.stderr)
        self.assertEqual(ov_path.read_bytes(), before)
        self.assertTrue(json.loads(bad.stdout)["errors"])

        ok = run_cli("brief.py", "--book", str(self.book), "targets", "--approve", "乙配，e_c", "--json")
        self.assertEqual(ok.returncode, 0, ok.stdout + ok.stderr)
        doc = json.loads(ok.stdout)
        ov = json.loads(ov_path.read_text(encoding="utf-8"))
        self.assertEqual(ov["canonical"], {"e_old": "e_new"})
        self.assertEqual(ov["important"], ["e_a", "e_b", "e_c"])
        self.assertEqual(len(doc["added"]), 2)

        after_first = ov_path.read_bytes()
        again = run_cli("brief.py", "--book", str(self.book), "targets", "--approve", "乙配")
        self.assertEqual(again.returncode, 0, again.stdout + again.stderr)
        self.assertEqual(ov_path.read_bytes(), after_first, "全部已存在时不得重写文件")

    def test_full_merge_absorb_and_from_important_loop(self):
        book2 = Path(self.tmp.name) / "merge-book"
        book2.mkdir()
        write_book(book2, with_briefs=True, residual_desc=False)
        bp = book2 / "out/batch-01.json"
        batch = json.loads(bp.read_text(encoding="utf-8"))
        batch["entities"].append({"id": "e_yi", "name": "乙修", "type": "character",
                                  "group": "甲盟", "aliases": [], "first_ch": 1})
        bp.write_text(json.dumps(batch, ensure_ascii=False), encoding="utf-8")
        brp = book2 / "out/briefs-01.json"
        br = json.loads(brp.read_text(encoding="utf-8"))
        br["briefs"].append(brief("e_yi", 1, summary="初登场：乙修在渡口练剑"))
        brp.write_text(json.dumps(br, ensure_ascii=False), encoding="utf-8")

        m1 = run_cli("merge.py", "--book", str(book2), "--json")
        self.assertEqual(m1.returncode, 0, m1.stdout + m1.stderr)
        ents1 = {e["name"]: e for e in read_slice(book2, "entities")}
        self.assertNotEqual(ents1["乙修"].get("important"), True)

        ap = run_cli("brief.py", "--book", str(book2), "targets", "--approve", "乙修", "--json")
        self.assertEqual(ap.returncode, 0, ap.stdout + ap.stderr)
        m2 = run_cli("merge.py", "--book", str(book2), "--json")
        self.assertEqual(m2.returncode, 0, m2.stdout + m2.stderr)
        ents2 = {e["name"]: e for e in read_slice(book2, "entities")}
        self.assertIs(ents2["乙修"].get("important"), True)
        yi_id = ents2["乙修"]["id"]

        ti = run_cli("brief.py", "--book", str(book2), "targets", "--from-important", "--json")
        self.assertEqual(ti.returncode, 0, ti.stdout + ti.stderr)
        self.assertIn(yi_id, json.loads(ti.stdout)["targets"])

        # override 含不存在 id：merge 仍成功并在 merge-log 记录 missing，不污染其它键
        ov_path = book2 / "merge_overrides.json"
        ov = json.loads(ov_path.read_text(encoding="utf-8"))
        ov["important"].append("e_not_exist_999")
        ov_path.write_text(json.dumps(ov, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        m3 = run_cli("merge.py", "--book", str(book2))
        self.assertEqual(m3.returncode, 0, m3.stdout + m3.stderr)
        self.assertIn("important override", m3.stdout)
        log = json.loads((book2 / "merge-log.json").read_text(encoding="utf-8"))
        self.assertEqual(log["summary"]["important_override_missing"], 1)
        self.assertEqual(log["important_override_missing"], ["e_not_exist_999"])


if __name__ == "__main__":
    unittest.main()
