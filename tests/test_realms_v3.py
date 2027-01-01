"""v3 境界体系：扫描 / 合成 / 迁移 / 校验 / 投影。

这几条是 v3 的骨架，坏了就等于回到「一条全局 order 链」的老问题：
- 可比域分得开，族内顺序来自边而不是内置序列；
- 人工结论（overrides）重扫不会丢；
- 迁移保住 id 与 power_history；
- 裁剪只动展示序号，不动 rank。
"""

import contextlib
import io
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
import realms as R  # noqa: E402
from novel_atlas.merge.realms import PENDING_FILE, view_index  # noqa: E402


def run(script, *args):
    return subprocess.run([sys.executable, str(SCRIPTS / script), *args],
                          capture_output=True, text=True, encoding="utf-8")


def write_book(tmp, chapters, realms=None):
    """最小书目录：chapters/ch-NNN.txt + 可选 realms.json。"""
    book = Path(tmp) / "book"
    (book / "chapters").mkdir(parents=True, exist_ok=True)
    for i, text in enumerate(chapters, 1):
        (book / "chapters" / f"ch-{i:03d}.txt").write_text(text, encoding="utf-8")
    if realms is not None:
        (book / "realms.json").write_text(
            json.dumps(realms, ensure_ascii=False), encoding="utf-8")
    return book


# 命名枚举 + 数词族 + 多体系 + 无体系：四类形状各一段，改动任何常量都应通过
NAMED = (
    "甲修士说道，修为分作九阶，依次是一阶、二阶、三阶、四阶、五阶、"
    "六阶、七阶、八阶、九阶，共九阶。\n"
    "三阶又分初期、中期、后期三个小境界。\n"
    "他如今只到二阶，师兄已至五阶。\n"
)
NUMERIC = (
    "乙体系的修为共有九转，从一转至九转，分别是一转、二转、三转、四转、五转、"
    "六转、七转、八转、九转，共九转。\n"
    "他修炼到三转，长老已是七转。\n"
)
TWO_FAMILIES = (
    "武者的修为共分九品，依次是一品、二品、三品、四品、五品、六品、七品、八品、九品，共九品。\n"
    "术士的修为共分七阶，依次是一阶、二阶、三阶、四阶、五阶、六阶、七阶，共七阶。\n"
)
NO_SYSTEM = "他的境界很高，心境也沉稳。这里的境界只是说心性。\n"


class ScanTest(unittest.TestCase):
    def test_named_enum_builds_one_family_in_order(self):
        with tempfile.TemporaryDirectory() as tmp:
            book = write_book(tmp, [NAMED, NAMED])
            scan = R.build_scan(R.load_chapters(book))
        self.assertEqual(len(scan["families"]), 1)
        names = [r["name"] for r in sorted(scan["realms"], key=lambda x: x["rank"])]
        self.assertEqual(names, ["一阶", "二阶", "三阶", "四阶", "五阶",
                                 "六阶", "七阶", "八阶", "九阶"])
        self.assertEqual([r["rank"] for r in sorted(scan["realms"],
                                                    key=lambda x: x["rank"])],
                         list(range(1, 10)))

    def test_numeric_family_uses_value_as_rank(self):
        with tempfile.TemporaryDirectory() as tmp:
            book = write_book(tmp, [NUMERIC, NUMERIC])
            scan = R.build_scan(R.load_chapters(book))
        self.assertEqual(len(scan["families"]), 1)
        pairs = {r["name"]: r["rank"] for r in scan["realms"]}
        self.assertEqual(pairs.get("三转"), 3)
        self.assertEqual(pairs.get("九转"), 9)

    def test_two_families_stay_separate(self):
        with tempfile.TemporaryDirectory() as tmp:
            book = write_book(tmp, [TWO_FAMILIES])
            scan = R.build_scan(R.load_chapters(book))
        self.assertEqual(len(scan["families"]), 2, scan["families"])
        by_fam = {}
        for r in scan["realms"]:
            by_fam.setdefault(r["family_name"], []).append(r)
        self.assertEqual(sorted(len(v) for v in by_fam.values()), [7, 9])

    def test_no_system_produces_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            book = write_book(tmp, [NO_SYSTEM])
            res = run("realms.py", "--book", str(book), "write")
            self.assertEqual(res.returncode, 0, res.stderr)
            self.assertFalse((book / "realms.json").exists())
            # 扫描层仍然留档，方便事后回看「机器看到了什么」
            self.assertTrue((book / "realms.scan.json").exists())

    def test_stages_attach_to_concrete_realm(self):
        with tempfile.TemporaryDirectory() as tmp:
            book = write_book(tmp, [NAMED])
            scan = R.build_scan(R.load_chapters(book))
        row = next(r for r in scan["realms"] if r["name"] == "三阶")
        self.assertEqual(row["stages"], ["初期", "中期", "后期"])


UNIVERSAL_STAGES = (
    "修行境界共有九转，从一转至九转，分别是一转、二转、三转直至九转。\n"
    "每一转大境界中又分初阶、中阶、高阶、巅峰四个小境界。\n"
)
PREFIX_STAGES = (
    "修为分九转，分别是一转、二转、三转直至九转，共九转。\n"
    "三转期分为初期、中期、后期三个小阶段。\n"
)


class StageSourceTest(unittest.TestCase):
    """小境界的两种来源：全称句（整族）与点名句（某一级）。"""

    def test_universal_sentence_feeds_every_level(self):
        with tempfile.TemporaryDirectory() as tmp:
            book = write_book(tmp, [UNIVERSAL_STAGES])
            scan = R.build_scan(R.load_chapters(book))
        # 「每一转」里的「一转」不能被当成点名句，只挂给最低一级
        for r in scan["realms"]:
            self.assertEqual(r["stages"], ["初阶", "中阶", "高阶", "巅峰"], r["name"])

    def test_named_sentence_feeds_that_level_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            book = write_book(tmp, [PREFIX_STAGES])
            scan = R.build_scan(R.load_chapters(book))
        row = next(r for r in scan["realms"] if r["name"] == "三转")
        self.assertEqual(row["stages"], ["初期", "中期", "后期"])
        others = [r["stages"] for r in scan["realms"] if r["name"] != "三转"]
        self.assertTrue(all(not s for s in others), others)


class CardinalTrimTest(unittest.TestCase):
    """数词族要「从 1 起连续 + 有支撑」，否则一句成语就能把链条拉长。"""

    def test_gap_after_run_is_dropped(self):
        # 1..3 连续，后面出现「百转」（成语）与「十转」（孤例）
        text = ("修为分九转，分别是一转、二转、三转直至九转。\n"
                "他一转突破到二转，又晋三转。\n"
                "心思百转千回，另有人号称十转。\n")
        with tempfile.TemporaryDirectory() as tmp:
            book = write_book(tmp, [text])
            scan = R.build_scan(R.load_chapters(book))
        names = sorted((r["name"] for r in scan["realms"]))
        # 缺口之后的值不在同一序列里：百转必须掉，十转只有一次提及也必须掉
        self.assertNotIn("百转", names)
        self.assertNotIn("十转", names)
        self.assertIn("三转", names)

    def test_cardinal_name_is_the_text_form(self):
        # 名字取原文写法：不能出现正文里搜不到的「100转」
        text = ("修为分九转，分别是一转、二转直至九转。\n"
                "百转之后又是一转。\n")
        with tempfile.TemporaryDirectory() as tmp:
            book = write_book(tmp, [text])
            scan = R.build_scan(R.load_chapters(book))
        for r in scan["realms"]:
            self.assertNotRegex(r["name"], r"^\d")


class OverridesTest(unittest.TestCase):
    def test_rescan_keeps_manual_conclusion(self):
        """重扫改不动人工结论：accept 用名字匹配，不靠 id。"""
        with tempfile.TemporaryDirectory() as tmp:
            book = write_book(tmp, [NAMED])
            run("realms.py", "--book", str(book), "write")
            spec = json.loads((book / "realms.json").read_text(encoding="utf-8"))
            target = spec["realms"][0]
            ov = {
                "schema": R.OVERRIDES_SCHEMA,
                "families": [{"name": spec["families"][0]["name"], "action": "accept",
                              "verified": True}],
                "realms": [{"name": target["name"], "action": "accept",
                            "stages": ["上", "中", "下"], "rank": 42,
                            "verified": True}],
                "power_history": {},
            }
            (book / "realms.overrides.json").write_text(
                json.dumps(ov, ensure_ascii=False), encoding="utf-8")
            # 重扫：scan 层重建，但 rank/stages 仍按人工结论
            run("realms.py", "--book", str(book), "write")
            spec2 = json.loads((book / "realms.json").read_text(encoding="utf-8"))
        row = next(r for r in spec2["realms"] if r["name"] == target["name"])
        self.assertEqual(row["rank"], 42)
        self.assertEqual(row["stages"], ["上", "中", "下"])
        self.assertTrue(row["verified"])

    def test_hand_written_accept_is_manual_not_migrated(self):
        """bug #46：scan 里没有、手写 accept 新增的条目落 manual。"""
        scan = {"realms": [], "families": [], "excluded": []}
        ov = {"realms": [{"name": "补写境界", "action": "accept", "rank": 3}]}
        out = R.synthesize(scan, ov)
        row = next(r for r in out["realms"] if r["name"] == "补写境界")
        self.assertEqual(row["origin"], "manual")

    def test_explicit_migrated_origin_is_kept(self):
        """迁移产物显式写的 migrated 不被兜底覆盖。"""
        scan = {"realms": [], "families": [], "excluded": []}
        ov = {"realms": [{"name": "迁移境界", "action": "accept", "rank": 3,
                          "origin": "migrated"}]}
        out = R.synthesize(scan, ov)
        row = next(r for r in out["realms"] if r["name"] == "迁移境界")
        self.assertEqual(row["origin"], "migrated")

    def test_exclude_removes_candidate(self):
        with tempfile.TemporaryDirectory() as tmp:
            book = write_book(tmp, [NAMED])
            run("realms.py", "--book", str(book), "write")
            spec = json.loads((book / "realms.json").read_text(encoding="utf-8"))
            name = spec["realms"][0]["name"]
            (book / "realms.overrides.json").write_text(json.dumps({
                "schema": R.OVERRIDES_SCHEMA,
                "realms": [{"name": name, "action": "exclude"}],
            }, ensure_ascii=False), encoding="utf-8")
            run("realms.py", "--book", str(book), "synthesize")
            after = json.loads((book / "realms.json").read_text(encoding="utf-8"))
        self.assertNotIn(name, [r["name"] for r in after["realms"]])


class ReviewListTest(unittest.TestCase):
    """bug.md #101：review 的低置信候选只列还没有结论的名字。"""

    @staticmethod
    def low_confidence(book):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            R.review(book)
        return [line.split()[1] for line in buf.getvalue().splitlines() if line.startswith("  - ")]

    def test_candidates_with_a_conclusion_are_not_listed(self):
        names = ["炼气", "筑基", "金丹", "元婴", "元婴期", "结丹", "散人"]
        with tempfile.TemporaryDirectory() as tmp:
            book = Path(tmp) / "book"
            book.mkdir()
            (book / R.SCAN_FILE).write_text(json.dumps({
                "families": [], "realms": [], "excluded": [],
                "candidates": [{"name": n, "confidence": 0.5, "first_ch": 1} for n in names]},
                ensure_ascii=False), encoding="utf-8")
            (book / R.OVERRIDES_FILE).write_text(json.dumps({
                "schema": "realms-overrides/1",
                "realms": [{"name": "炼气", "action": "add", "family": "修行", "rank": 1},
                           {"name": "筑基", "action": "exclude"},
                           {"name": "元婴", "action": "add", "family": "修行", "rank": 4,
                            "aliases": ["元婴期"]}],
                "excluded": [{"name": "金丹"}]}, ensure_ascii=False), encoding="utf-8")
            (book / PENDING_FILE).write_text(json.dumps(
                {"items": [{"name": "结丹", "status": "realm", "rank": 9, "seen": []}]},
                ensure_ascii=False), encoding="utf-8")
            # 不写 realms.json：有没有结论按 scan + overrides + 清单现场算，不看上一次 synthesize
            self.assertEqual(self.low_confidence(book), ["散人"])


class MigrateTest(unittest.TestCase):
    OLD = {
        "_schema": "atlas-realms/1",
        "_chapters_analyzed": 20,
        "_note_lianqi": "前二十章以功法层数计修为",
        "_excluded": {"e_a": "所修为外功，不与正统阶梯同源"},
        "realms": [
            {"id": "r_one", "name": "一阶", "order": 1, "stages": ["初", "中"]},
            {"id": "r_two", "name": "二阶", "order": 2, "stages": []},
            {"id": "r_three", "name": "三阶", "order": 3, "stages": []},
        ],
        "power_history": {"e_a": [{"ch": 3, "realm": "r_two"}]},
    }

    def test_migrate_keeps_ids_and_power_history(self):
        with tempfile.TemporaryDirectory() as tmp:
            book = write_book(tmp, [NAMED], realms=self.OLD)
            res = run("migrate_realms.py", "--book", str(book))
            self.assertEqual(res.returncode, 0, res.stderr + res.stdout)
            spec = json.loads((book / "realms.json").read_text(encoding="utf-8"))
        self.assertEqual(spec["schema_version"], 3)
        self.assertEqual([r["id"] for r in spec["realms"]], ["r_one", "r_two", "r_three"])
        self.assertEqual([r["rank"] for r in spec["realms"]], [1, 2, 3])
        self.assertEqual(spec["power_history"]["e_a"][0]["realm"], "r_two")
        self.assertEqual(spec["families"][0]["power_kind"], "realm")
        # 旧 _excluded 是「哪些力量没进阶梯」的说明，进 notes 而不是 excluded[]
        self.assertEqual(spec["excluded"], [])
        self.assertTrue(any("外功" in n for n in spec["meta"]["notes"]))
        self.assertEqual(spec["meta"]["chapters_analyzed"], 20)

    def test_migrate_is_idempotent_and_dry_run_writes_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            book = write_book(tmp, [NAMED], realms=self.OLD)
            dry = run("migrate_realms.py", "--book", str(book), "--dry-run")
            self.assertEqual(dry.returncode, 0, dry.stderr)
            self.assertFalse((book / "realms.overrides.json").exists())
            run("migrate_realms.py", "--book", str(book))
            again = run("migrate_realms.py", "--book", str(book))
            self.assertEqual(again.returncode, 0)
            self.assertIn("已是 v3", again.stdout)


class CheckTest(unittest.TestCase):
    def _book_with(self, tmp, spec):
        book = write_book(tmp, [NAMED])
        (book / "realms.json").write_text(json.dumps(spec, ensure_ascii=False),
                                          encoding="utf-8")
        return book

    def _spec(self, **kw):
        spec = {
            "schema_version": 3,
            "meta": {"comment": "", "book": "", "chapters_analyzed": 1,
                     "notes": [], "evidence": []},
            "families": [{"id": "fam_01", "name": "甲", "power_kind": "realm",
                          "first_ch": 1, "verified": True, "evidence": None}],
            "realms": [{"id": "r_a", "family": "fam_01", "name": "三阶", "rank": 1,
                        "stages": [], "verified": True,
                        "evidence": {"coordinate": "ch1:p1", "quote": "三阶又分"},
                        "conflicts": []}],
            "excluded": [], "power_history": {},
        }
        spec.update(kw)
        return spec

    def test_old_schema_is_rejected_with_migration_hint(self):
        with tempfile.TemporaryDirectory() as tmp:
            book = self._book_with(tmp, {"realms": [], "power_history": {}})
            res = run("realms.py", "--book", str(book), "check", "realms.json")
            self.assertNotEqual(res.returncode, 0)
            self.assertIn("migrate_realms", res.stderr + res.stdout)

    def test_quote_must_exist_in_text(self):
        with tempfile.TemporaryDirectory() as tmp:
            spec = self._spec()
            spec["realms"][0]["evidence"]["quote"] = "这句话不在原文里"
            book = self._book_with(tmp, spec)
            res = run("realms.py", "--book", str(book), "check", "realms.json")
            self.assertEqual(res.returncode, 1)
            self.assertIn("evidence.not_found", res.stdout)

    def test_duplicate_rank_in_family_is_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            spec = self._spec()
            spec["realms"].append({"id": "r_b", "family": "fam_01", "name": "二阶",
                                   "rank": 1, "stages": [], "verified": True,
                                   "evidence": {"coordinate": "ch1:p1",
                                                "quote": "二阶"}})
            book = self._book_with(tmp, spec)
            res = run("realms.py", "--book", str(book), "check", "realms.json")
            self.assertEqual(res.returncode, 1)
            self.assertIn("realm.rank.dup", res.stdout)

    def test_rank_holes_are_allowed(self):
        """边定不出的先后就是并列；rank 允许空洞，不许为了「连续」编序号。"""
        with tempfile.TemporaryDirectory() as tmp:
            spec = self._spec()
            spec["realms"][0]["rank"] = 7
            book = self._book_with(tmp, spec)
            res = run("realms.py", "--book", str(book), "check", "realms.json")
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)


class ViewIndexTest(unittest.TestCase):
    def test_display_order_follows_family_then_rank(self):
        families = [{"id": "fam_02", "name": "乙", "first_ch": 1},
                    {"id": "fam_01", "name": "甲", "first_ch": 5}]
        realms = [{"id": "r2", "family": "fam_02", "name": "后", "rank": 2},
                  {"id": "r1", "family": "fam_02", "name": "前", "rank": 1},
                  {"id": "r3", "family": "fam_01", "name": "丙", "rank": 1}]
        idx = view_index(families, realms)
        self.assertEqual(idx["r1"]["order"], 1)
        self.assertEqual(idx["r2"]["order"], 2)
        self.assertEqual(idx["r3"]["order"], 3)

    def test_view_index_never_touches_rank(self):
        families = [{"id": "fam_01", "name": "甲", "first_ch": 1}]
        realms = [{"id": "r1", "family": "fam_01", "name": "一", "rank": 30},
                  {"id": "r2", "family": "fam_01", "name": "二", "rank": 7}]
        before = [r["rank"] for r in realms]
        view_index(families, realms)
        self.assertEqual([r["rank"] for r in realms], before)


if __name__ == "__main__":
    unittest.main()
