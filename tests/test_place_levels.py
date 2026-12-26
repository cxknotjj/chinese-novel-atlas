"""地点 level：novel_atlas.places 的推导口径与 places.py 的 CLI 契约。

背景：`level`/`branch` 不是抽取字段，merge 也不会生成，1.2.9 重跑 800 章时
整片丢失过一次（205 个地点全裸）。这里锁住三件事：
1. 推导只看结构（父级 +1，同 level 嵌套不跨级），不猜剧情；
2. 已有 level 不被覆盖，拿不准的留空并让 `--check` 失败；
3. `novel_atlas.lint` 对缺字段只 warning，不阻断旧批次。
"""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import _bootstrap  # noqa: E402,F401
from novel_atlas.lint import check as lint_check  # noqa: E402
from novel_atlas.places import audit_places, derive  # noqa: E402
from novel_atlas.store import write_atlas  # noqa: E402


def P(pid, name, parent=None, level=None, branch=None):
    p = {"id": pid, "name": name}
    if parent:
        p["parent"] = parent
    if level is not None:
        p["level"] = level
    if branch:
        p["branch"] = branch
    return p


class DeriveTest(unittest.TestCase):
    def _by_id(self, places):
        return {p["id"]: p for p in places}

    def test_root_becomes_l1(self):
        places = [P("p_a", "东域")]
        got, why = derive(places[0], self._by_id(places))
        self.assertEqual(got["level"], 1)
        self.assertEqual(got["branch"], "continent")
        self.assertIn("无父级", why)

    def test_name_type_is_respected(self):
        # 山是 L3：挂在 L1 大陆下属于合法跨级，不虚构中间 L2。
        places = [P("p_a", "东域", level=1, branch="continent"),
                  P("p_b", "青云山", parent="p_a")]
        got, why = derive(places[1], self._by_id(places))
        self.assertEqual(got["level"], 3)
        self.assertEqual(got["branch"], "continent")
        self.assertIn("跨级", why)

    def test_same_level_nesting_kept(self):
        # 国下挂州：两者都是 L2，靠名称类型判定同 level 嵌套
        places = [P("p_a", "某洲", level=1, branch="continent"),
                  P("p_n", "某国", parent="p_a", level=2, branch="continent"),
                  P("p_s", "岚州", parent="p_n")]
        got, _ = derive(places[2], self._by_id(places))
        self.assertEqual(got["level"], 2, "州挂在国下应保持 L2，不跨到 L3")

    def test_cross_level_is_allowed(self):
        places = [P("p_a", "某洲", level=1, branch="continent"),
                  P("p_c", "某镇", parent="p_a")]
        got, why = derive(places[1], self._by_id(places))
        self.assertEqual(got["level"], 3, "镇是 L3，可以从 L1 跨级挂")
        self.assertIn("跨级", why)

    def test_unknown_name_falls_back_to_parent_plus_one(self):
        places = [P("p_a", "某洲", level=1, branch="continent"),
                  P("p_c", "某地", parent="p_a")]
        got, why = derive(places[1], self._by_id(places))
        self.assertEqual(got["level"], 2)
        self.assertIn("按结构取", why)

    def test_existing_level_not_overwritten(self):
        places = [P("p_a", "某洲", level=1, branch="continent"),
                  P("p_x", "某地", parent="p_a", level=4)]
        got, why = derive(places[1], self._by_id(places))
        self.assertEqual(got["level"], 4)
        self.assertIn("保留已有", why)

    def test_broken_parent_unresolved(self):
        places = [P("p_x", "某地", parent="p_ghost")]
        got, why = derive(places[0], self._by_id(places))
        self.assertEqual(got, {}, "父级断链不能当成根节点包装成 L1")
        self.assertIn("不存在", why)

    def test_owner_seat_becomes_parent(self):
        """只有「所属」没有 parent 时，势力驻地就是地理锚点。"""
        places = [P("p_caixiashan", "甲山", level=3, branch="continent"),
                  {"id": "p_shiwu", "name": "石屋", "attrs": {"所属": "甲宗"}}]
        entities = [{"id": "e_qixuanmen", "name": "甲宗", "type": "org",
                     "attrs": {"驻地": "甲山"}}]
        got, why = derive(places[1], self._by_id(places), entities)
        self.assertEqual(got["parent"], "p_caixiashan")
        self.assertEqual(got["level"], 4, "石屋应挂在 L3 驻地之下，而不是 L1")
        self.assertIn("驻地", why)

    def test_owner_without_seat_leaves_structure_unresolved(self):
        places = [{"id": "p_shiwu", "name": "石屋", "attrs": {"所属": "甲宗"}}]
        entities = [{"id": "e_qixuanmen", "name": "甲宗", "type": "org", "attrs": {}}]
        got, why = derive(places[0], self._by_id(places), entities)
        self.assertNotIn("parent", got)
        self.assertNotIn("level", got, "找不到驻地时不能把石屋兜底成 L1")
        self.assertIn("需人工补", why)

    def test_l4_root_is_not_coerced_to_l1(self):
        """一间没有父级的石屋不能兜底成 L1，宁可留空等人工补。"""
        places = [{"id": "p_shiwu", "name": "石屋"}]
        got, why = derive(places[0], self._by_id(places))
        self.assertNotIn("level", got)
        self.assertIn("L4", why)

    def test_existing_parent_wins_over_owner_seat(self):
        places = [P("p_caixiashan", "甲山", level=3, branch="continent"),
                  P("p_shenshougu", "神手谷", parent="p_caixiashan", level=4),
                  {"id": "p_shiwu", "name": "石屋", "parent": "p_shenshougu",
                   "attrs": {"所属": "甲宗"}}]
        entities = [{"id": "e_qixuanmen", "name": "甲宗", "type": "org",
                     "attrs": {"驻地": "甲山"}}]
        got, _ = derive(places[2], self._by_id(places), entities)
        self.assertNotIn("parent", got, "已有 parent 不应被势力驻地覆盖")


class AuditTest(unittest.TestCase):
    def test_audit_allows_cross_level(self):
        """L4 直接挂 L1 是合法跨级，audit 不能判结构问题。"""
        data = {"places": [
            {"id": "p_continent", "name": "北渊大陆", "level": 1, "branch": "continent"},
            {"id": "p_temple", "name": "玄都观", "parent": "p_continent", "level": 4,
             "branch": "continent"},
        ]}
        result = audit_places(data)
        self.assertEqual([x for x in result["issues"] if x["code"] == "跳级"], [])
        self.assertEqual(result["issues"], [])

    def test_neighbor_mention_is_not_a_parent_hint(self):
        data = {"places": [
            {"id": "p_a", "name": "大陆A", "level": 1, "branch": "continent"},
            {"id": "p_b", "name": "某山", "parent": "p_a", "level": 3,
             "branch": "continent"},
            {"id": "p_d", "name": "另一山", "parent": "p_a", "level": 3,
             "branch": "continent"},
            {"id": "p_c", "name": "某洞", "parent": "p_b", "level": 4,
             "branch": "continent", "desc": "位于另一山西边的洞府。"},
        ]}
        result = audit_places(data)
        self.assertFalse([x for x in result["hints"] if x["code"] == "简介线索"])
        self.assertTrue([x for x in result["neighbors"] if "另一山" in x["detail"]])


class CliTest(unittest.TestCase):
    def _write(self, tmp, places, entities=None):
        book = Path(tmp)
        data = {"meta": {"title": "t"}, "places": places, "entities": entities or []}
        write_atlas(book, data)
        return book

    def _places(self, book):
        return json.loads((book / "atlas" / "places.json").read_text(encoding="utf-8"))

    def _places_text(self, book):
        return (book / "atlas" / "places.json").read_text(encoding="utf-8")

    def _run(self, *args):
        return subprocess.run([sys.executable, str(ROOT / "scripts" / "places.py"), *args],
                              capture_output=True, text=True, encoding="utf-8")

    def test_check_passes_when_complete(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = self._write(tmp, [P("p_a", "某洲", level=1, branch="continent")])
            r = self._run("--book", str(p), "check")
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertIn("待补 0", r.stdout)

    def test_check_fails_on_broken_parent(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = self._write(tmp, [P("p_x", "某地", parent="p_ghost")])
            r = self._run("--book", str(p), "check")
            self.assertEqual(r.returncode, 1)
            self.assertIn("需人工判定 1", r.stdout)

    def test_check_fails_on_l2_without_parent(self):
        """字段齐全但 L2 没有 parent：check 不能再报「待补 0」退出 0。"""
        with tempfile.TemporaryDirectory() as tmp:
            p = self._write(tmp, [P("p_x", "山门", level=2, branch="continent")])
            r = self._run("--book", str(p), "check")
            self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
            self.assertIn("待补 1", r.stdout)
            self.assertIn("level 结构错误", r.stdout)
            self.assertIn("没有 parent", r.stdout)

    def test_write_fills_missing_and_is_idempotent(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = self._write(tmp, [
                P("p_a", "东域"),
                P("p_b", "青云山", parent="p_a"),
                P("p_c", "杂役院", parent="p_b", level=3, branch="continent"),
            ])
            r = self._run("--book", str(p), "write")
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            places = {x["id"]: x for x in self._places(p)}
            self.assertEqual(places["p_a"]["level"], 1)
            self.assertEqual(places["p_b"]["level"], 3, "山是 L3，允许跨级挂在 L1 下")
            self.assertEqual(places["p_c"]["level"], 3, "已有 level 不该被改写")

            before = self._places_text(p)
            r2 = self._run("--book", str(p), "write")
            self.assertEqual(r2.returncode, 0)
            self.assertEqual(before, self._places_text(p), "再跑一次不应产生变化")

    def test_write_fills_parent_for_classified_place(self):
        """L4、branch 齐全、只缺 parent：仍要按所属势力驻地回挂。"""
        with tempfile.TemporaryDirectory() as tmp:
            entities = [{"id": "e_qixuanmen", "name": "甲宗", "type": "org",
                         "attrs": {"驻地": "甲山"}}]
            p = self._write(tmp, [
                P("p_tiannan", "大陆A", level=1, branch="continent"),
                P("p_caixiashan", "甲山", parent="p_tiannan", level=3, branch="continent"),
                {"id": "p_tingxueya", "name": "听雪崖", "level": 4,
                 "branch": "continent", "attrs": {"所属": "甲宗"}},
            ], entities)
            r = self._run("--book", str(p), "write")
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            places = {x["id"]: x for x in self._places(p)}
            self.assertEqual(places["p_tingxueya"]["parent"], "p_caixiashan")
            r2 = self._run("--book", str(p), "check")
            self.assertEqual(r2.returncode, 0, r2.stdout + r2.stderr)

    def test_write_persists_owner_seat_parent(self):
        with tempfile.TemporaryDirectory() as tmp:
            entities = [{"id": "e_qixuanmen", "name": "甲宗", "type": "org",
                         "attrs": {"驻地": "甲山"}}]
            p = self._write(tmp, [
                P("p_tiannan", "大陆A", level=1, branch="continent"),
                P("p_caixiashan", "甲山", parent="p_tiannan", level=3, branch="continent"),
                {"id": "p_shiwu", "name": "石屋", "attrs": {"所属": "甲宗"}},
            ], entities)
            r = self._run("--book", str(p), "write")
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            places = {x["id"]: x for x in self._places(p)}
            self.assertEqual(places["p_shiwu"]["parent"], "p_caixiashan")
            self.assertEqual(places["p_shiwu"]["level"], 4)

    def test_check_flags_l4_root_with_level(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = self._write(tmp, [P("p_shiwu", "石屋", level=1, branch="continent")])
            r = self._run("--book", str(p), "check")
            self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
            self.assertIn("疑似缺父级的 L1 结构", r.stdout)
            self.assertIn("石屋", r.stdout)

    def test_audit_uses_desc_as_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = self._write(tmp, [
                P("p_tiannan", "大陆A", level=1, branch="continent"),
                P("p_yueguo", "甲国", parent="p_tiannan", level=2, branch="continent"),
                P("p_yuejing", "越京城", parent="p_yueguo", level=3, branch="continent"),
                P("p_huangcheng", "皇城", parent="p_yuejing", level=3, branch="continent"),
                {"id": "p_huanggong", "name": "皇宫大内", "parent": "p_yuejing",
                 "level": 4, "branch": "continent",
                 "desc": "越京城皇城内的大内皇宫，占皇城三分之一。"},
            ])
            r = self._run("--book", str(p), "audit")
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertIn("简介线索", r.stdout)
            self.assertIn("皇城", r.stdout)
            # 脚本只给线索，不替 agent 判父级；线索本身不算失败。
            self.assertIn("较可能线索 1", r.stdout)

    def test_report_lists_each_place(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = self._write(tmp, [P("p_a", "东域"), P("p_b", "青云山", parent="p_a")])
            rep = Path(tmp) / "levels.md"
            r = self._run("--book", str(p), "check", "--report", str(rep))
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            text = rep.read_text(encoding="utf-8")
            self.assertIn("p_b", text)
            self.assertIn("已推导", text)

    def test_check_covers_level_and_type_in_one_run(self):
        """合并后一次体检同时看 level / branch 与语义类型：两类问题任一成立就退出码 1。"""
        with tempfile.TemporaryDirectory() as tmp:
            p = self._write(tmp, [
                P("p_r", "东域", level=1, branch="continent"),
                {"id": "p_x", "name": "某地", "parent": "p_ghost"},          # 父级断链
                {"id": "p_y", "name": "甲城", "level": 3, "branch": "continent",
                 "parent": "p_r", "type": "planet"},                        # 类型越界
            ])
            r = self._run("--book", str(p), "check")
            self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
            self.assertIn("需人工判定 1", r.stdout)
            self.assertIn("越界 1", r.stdout)

    def test_write_fills_both_and_flags_what_remains(self):
        """write 一次回填 level / branch 与 type；写完后仍有定不了级的地点时退出码 1，但能写的都已写。"""
        with tempfile.TemporaryDirectory() as tmp:
            p = self._write(tmp, [
                P("p_a", "东域"),
                P("p_b", "青云山", parent="p_a"),
                {"id": "p_c", "name": "某地", "parent": "p_ghost"},
            ])
            r = self._run("--book", str(p), "write")
            self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
            saved = {x["id"]: x for x in self._places(p)}
            self.assertEqual((saved["p_a"]["level"], saved["p_a"]["branch"]), (1, "continent"))
            self.assertEqual(saved["p_b"]["type"], "mountain")
            self.assertNotIn("type", saved["p_a"], "L1 不写 type")
            self.assertNotIn("level", saved["p_c"], "定不了级的不写")
            self.assertTrue((Path(p) / "place_levels.overrides.json").is_file())

    def test_report_has_level_and_type_sections(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = self._write(tmp, [P("p_a", "东域"), P("p_b", "青云山", parent="p_a")])
            rep = Path(tmp) / "places.md"
            r = self._run("--book", str(p), "write", "--report", str(rep))
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            text = rep.read_text(encoding="utf-8")
            self.assertIn("## level / branch", text)
            self.assertIn("## 语义类型", text)
            self.assertIn("| 动作 |", text)

    def test_json_command_and_type_counts(self):
        """--json 外壳：command 写 places <子命令>，type 的计数收在 types 里。"""
        with tempfile.TemporaryDirectory() as tmp:
            p = self._write(tmp, [
                P("p_a", "东域", level=1, branch="continent"),            # L1：跳过
                P("p_b", "青云山", parent="p_a", level=3, branch="continent"),  # 可推导
                {"id": "p_c", "name": "演武场", "level": 4, "branch": "continent",
                 "parent": "p_b", "type": "city"},                        # 已有
                P("p_d", "某地", parent="p_c", level=4, branch="continent"),  # 未命中
            ])
            r = self._run("--book", str(p), "check", "--json")
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            doc = json.loads(r.stdout)
            self.assertEqual(doc["command"], "places check")
            self.assertEqual(doc["types"], {"existing": 1, "derivable": 1, "unknown": 1,
                                            "skipped": 1, "invalid": 0, "written": 0})
            self.assertEqual((doc["total"], doc["pending"], doc["manual"]), (4, 0, 0))

    def test_audit_prints_type_counts_and_only_structure_issues_fail(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = self._write(tmp, [
                P("p_tiannan", "大陆A", level=1, branch="continent"),
                {"id": "p_x", "name": "甲城", "level": 3, "branch": "continent",
                 "parent": "p_tiannan", "type": "planet"},
            ])
            r = self._run("--book", str(p), "audit")
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertIn("语义类型：", r.stdout)
            self.assertIn("越界 1", r.stdout)
            r = self._run("--book", str(p), "audit", "--json")
            self.assertEqual(json.loads(r.stdout)["command"], "places audit")
            self.assertEqual(json.loads(r.stdout)["types"]["invalid"], 1)


class LintPlaceTaxonomyTest(unittest.TestCase):
    def test_missing_level_is_warning_not_error(self):
        batch = {
            "entities": [], "relations": [], "chapters": [],
            "places": [{"id": "p_a", "name": "青云山"}, {"id": "p_b", "name": "东域", "level": 1,
                                                          "branch": "continent"}],
        }
        errors, warnings = lint_check(batch, {}, None)
        self.assertEqual(errors, [])
        self.assertTrue(any("level / branch" in w for w in warnings), warnings)
        self.assertTrue(any("青云山" in w for w in warnings))

    def test_l2_without_parent_is_error(self):
        batch = {"entities": [], "relations": [], "chapters": [],
                 "places": [{"id": "p_x", "name": "山门", "level": 2,
                             "branch": "continent"}]}
        errors, _ = lint_check(batch, {}, None)
        self.assertTrue(any("没有 parent" in e for e in errors), errors)

    def test_parent_entity_id_is_error(self):
        """单批就能按 e_ 前缀拦住：实体 id 不能当父级，势力归属进 attrs。"""
        batch = {"entities": [{"id": "e_sect", "name": "某宗", "type": "org"}],
                 "relations": [], "chapters": [],
                 "places": [{"id": "p_x", "name": "山门", "level": 3,
                             "branch": "continent", "parent": "e_sect"},
                            {"id": "p_y", "name": "别院", "level": 4,
                             "branch": "continent", "parent": "e_sect"}]}
        errors, _ = lint_check(batch, {}, None)
        self.assertEqual(sum("实体 id" in e for e in errors), 2, errors)


if __name__ == "__main__":
    unittest.main()
