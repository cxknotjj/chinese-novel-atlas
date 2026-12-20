"""accuracy.py：拿 gold set 给产物打分。

这份测试守的不是「分数高低」，而是**口径**——指标一旦悄悄变了，
历史对比就失去意义。所以每条断言都对应一个明确规则：

1. 标题以原文为准，候选改写要报出来；
2. 实体精确率只扣标注错误、过并、欠并三种，漏采由召回管；
3. 证据要区分「引文对不上」（幻觉）和「只给了坐标没给引文」（核不了）；
4. 关系召回按有向类型边算，端点对不上的不计入分母。
"""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"

PARAS = [
    "甲蹲在山边小村的土坡上，手里攥着那只绿色小瓶。",
    "二哥乙从屋里出来，喊他回去吃饭。",
    "远处某宗的山门在雾里若隐若现。",
]


SLICES = ("meta", "chapters", "entities", "relations", "places", "concepts",
          "foreshadows", "realms", "families", "excluded", "view_index",
          "knowledge", "volumes", "spatial")


def load_data(book: Path) -> dict:
    data = {}
    for name in SLICES:
        value = json.loads((book / "atlas" / f"{name}.json").read_text(encoding="utf-8"))
        if name == "spatial":
            if isinstance(value, dict):
                data.update(value)
        else:
            data[name] = value
    return data


def save_data(book: Path, data: dict) -> None:
    atlas = book / "atlas"
    for name in SLICES:
        if name == "spatial":
            value = {"spatial_relations": data.get("spatial_relations", []),
                     "map_layout": data.get("map_layout")}
        elif name == "meta":
            value = data.get("meta", {})
        else:
            value = data.get(name, [])
        (atlas / f"{name}.json").write_text(
            json.dumps(value, ensure_ascii=False), encoding="utf-8")


def make_book(tmp: Path) -> Path:
    book = tmp / "book"
    (book / "chapters").mkdir(parents=True)
    for n in (1, 2, 3):
        (book / "chapters" / f"ch-{n:04d}.txt").write_text(
            "\n".join(PARAS) + f"\n第{n}章正文。\n", encoding="utf-8")
    data = {
        "meta": {"schema_version": "2.0", "title": "测试书", "chapters": 3},
        "chapters": [
            {"ch": 1, "title": "山边小村", "summary": "开篇"},
            {"ch": 2, "title": "改写过的标题", "summary": "少年"},
        ],
        "entities": [
            {"id": "e_hanli", "name": "甲", "type": "character", "first_ch": 1},
            {"id": "e_hanzhu", "name": "乙", "type": "character",
             "aliases": ["二哥"], "first_ch": 1},
            {"id": "e_zhangsan", "name": "张三", "type": "character", "first_ch": 2},
        ],
        "places": [{"id": "p_qixuan", "name": "某宗", "first_ch": 1}],
        "relations": [
            {"s": "e_hanli", "t": "e_hanzhu", "type": "kinship", "first_ch": 1,
             "evidence": [{"coordinate": "ch1:p1", "quote": PARAS[0]}]},
            {"s": "e_hanli", "t": "e_hanzhu", "type": "social", "first_ch": 2,
             "evidence": [{"coordinate": "ch2:p2", "quote": "原文里根本没有这句"}]},
            {"s": "e_hanli", "t": "p_qixuan", "type": "service", "first_ch": 1,
             "evidence": ["ch1:p3"]},          # 只有坐标，没有引文
        ],
        "foreshadows": [
            {"id": "f_ping", "content": "甲捡到绿色小瓶", "plant_ch": 1,
             "payoff_ch": 2, "keywords": ["小瓶"],
             "plant_evidence": {"coordinate": "ch1:p1", "quote": PARAS[0]}},
        ],
        "realms": [], "concepts": [], "volumes": [], "knowledge": [],
        "meta_extra": {},
    }
    atlas = book / "atlas"
    atlas.mkdir()
    (atlas / "manifest.json").write_text("{}", encoding="utf-8")
    save_data(book, data)

    gold = {
        "book": "测试书", "range": [1, 3],
        "chapters": [{"ch": 1, "title": "山边小村"},
                     {"ch": 2, "title": "少年心事"},
                     {"ch": 3, "title": "回家"}],
        "entities": [
            {"name": "甲", "aliases": ["二愣子"], "first_ch": 1},
            {"name": "乙", "aliases": ["二哥"], "first_ch": 1},
        ],
        "places": [{"name": "某宗", "first_ch": 1}],
        "relations": [
            {"s": "甲", "t": "乙", "type": "kinship", "first_ch": 1},
            {"s": "甲", "t": "丙", "type": "mentorship", "first_ch": 2},
        ],
        "foreshadows": [{"id": "g_f1", "plant_ch": 1, "payoff_ch": 2,
                         "content": "绿色小瓶", "keys": ["小瓶"]}],
        "realms": [],
        "candidate_errors": {},
    }
    path = tmp / "gold.json"
    path.write_text(json.dumps(gold, ensure_ascii=False), encoding="utf-8")
    return book, path


def run(book: Path, gold: Path, *args):
    proc = subprocess.run([sys.executable, str(SCRIPTS / "accuracy.py"),
                           "--book", str(book), "--gold", str(gold), *args],
                          capture_output=True, text=True, encoding="utf-8")
    return proc


class Accuracy(unittest.TestCase):
    def test_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            book, gold = make_book(Path(tmp))
            proc = run(book, gold, "--json")
            self.assertEqual(proc.returncode, 0, proc.stderr[-500:])
            doc = json.loads(proc.stdout)
            self.assertEqual(doc["command"], "accuracy")

            # 标题：ch1 对、ch2 被改写、ch3 候选根本没写
            ch = doc["chapters"]
            self.assertEqual((ch["ok"], ch["total"]), (1, 3))
            self.assertEqual({b["ch"] for b in ch["bad"]}, {2, 3})

            # 实体：2 个 gold 全召回；候选 3 个。精确率只扣「已裁定」的错误，
            # 张三虽然可疑但 gold 没裁定，就不算错——精确率不能凭空猜。
            ent = doc["entities"]
            self.assertEqual(ent["hits"], 2)
            self.assertEqual(ent["candidates"], 3)
            self.assertEqual(ent["correct"], 3)
            self.assertAlmostEqual(ent["precision"], 100.0, places=4)

            # 证据：2 条引文对得上（关系 1 条 + 伏笔 1 条）、1 条引文找不到、
            # 1 条只有坐标。有效率的分母只算「有引文」的那些。
            ev = doc["evidence"]
            self.assertEqual((ev["valid"], ev["invalid"], ev["no_quote"]), (2, 1, 1))
            self.assertAlmostEqual(ev["rate"], 200 / 3, places=4)

            # 关系：gold 2 条，只命中 1 条；丙那个端点候选里不存在
            rel = doc["relations"]
            self.assertEqual(rel["hits"], 1)
            self.assertEqual(len(rel["misses"]), 1)

            # 伏笔：plant + payoff 都对上
            self.assertEqual(doc["foreshadows"]["hits"], 1)

    def test_audited_error_costs_precision(self):
        """candidate_errors 里裁定为 ungrounded 的实体要从精确率分子里扣掉。"""
        with tempfile.TemporaryDirectory() as tmp:
            book, gold = make_book(Path(tmp))
            doc = json.loads(gold.read_text(encoding="utf-8"))
            doc["candidate_errors"] = {"entities": [
                {"name": "张三", "verdict": "ungrounded", "why": "原文无此人"}]}
            gold.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
            rep = json.loads(run(book, gold, "--json").stdout)
            ent = rep["entities"]
            self.assertEqual(ent["correct"], 2)
            self.assertAlmostEqual(ent["precision"], 200 / 3, places=4)
            self.assertEqual(len(ent["errors"]), 1)

    def test_no_quote_rate_is_none(self):
        """产物只存坐标时，证据有效率必须是 None，不能显示成 0%。"""
        with tempfile.TemporaryDirectory() as tmp:
            book, gold = make_book(Path(tmp))
            data = load_data(book)
            for r in data["relations"]:
                r["evidence"] = [e["coordinate"] if isinstance(e, dict) else e
                                 for e in r["evidence"]]
            data["foreshadows"][0]["plant_evidence"] = {"coordinate": "ch1:p1"}
            save_data(book, data)
            doc = json.loads(run(book, gold, "--json").stdout)
            self.assertIsNone(doc["evidence"]["rate"])
            self.assertEqual(doc["evidence"]["no_quote"], 4)

    def test_surface_matches_literal_form(self):
        """正名在原文里不字面出现时，候选照抄原文写法也要算命中。

        「陈氏大公子」原文只写「陈氏家族的大公子」，如果只拿正名比，候选抄了
        原文反而判漏采——这是名字问题，不是抽取问题。
        """
        with tempfile.TemporaryDirectory() as tmp:
            book, gold = make_book(Path(tmp))
            doc = json.loads(gold.read_text(encoding="utf-8"))
            doc["entities"].append({"name": "陈氏大公子", "first_ch": 1,
                                    "surface": ["陈氏家族的大公子"]})
            gold.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
            data = load_data(book)
            data["entities"].append({"id": "e_chen", "name": "陈氏家族的大公子",
                                     "type": "character", "first_ch": 1})
            save_data(book, data)
            rep = json.loads(run(book, gold, "--json").stdout)
            self.assertEqual(rep["entities"]["hits"], 3)
            self.assertEqual(rep["entities"]["over_merged"], [])

    def test_place_hierarchy_matches_names_and_flags_invention(self):
        """地点 level 按名字比；gold 标不可判定的地方，候选硬填要记臆造。"""
        with tempfile.TemporaryDirectory() as tmp:
            book, gold = make_book(Path(tmp))
            gd = json.loads(gold.read_text(encoding="utf-8"))
            gd["places"] = [
                {"name": "某宗", "first_ch": 1, "level": 3,
                 "branch": "continent", "parent": "某州"},
                {"name": "无名谷", "first_ch": 1, "level": "undetermined",
                 "branch": "undetermined", "level_note": "无线索"},
            ]
            gold.write_text(json.dumps(gd, ensure_ascii=False), encoding="utf-8")
            dd = load_data(book)
            dd["places"] = [
                {"id": "p_jingzhou", "name": "某州", "first_ch": 1},
                {"id": "p_qixuan", "name": "某宗", "first_ch": 1, "level": 3,
                 "branch": "continent", "parent": "p_jingzhou"},
                {"id": "p_wu", "name": "无名谷", "first_ch": 1, "level": 2,
                 "branch": "continent"},
            ]
            save_data(book, dd)
            ph = json.loads(run(book, gold, "--json").stdout)["place_hierarchy"]
            self.assertEqual(ph["compared"], 1)
            self.assertEqual((ph["level"]["ok"], ph["branch"]["ok"], ph["parent"]["ok"]),
                             (1, 1, 1))
            self.assertEqual(ph["all_ok"], 1)
            self.assertEqual(ph["provisional"], 0)
            self.assertEqual([r["gold"] for r in ph["invented"]], ["无名谷"])

            # 标 provisional 的是从候选推导、尚未人工复核的值：不进分母，
            # 否则等于拿候选核候选，分数必然 100%。
            gd["places"][0]["level_status"] = "provisional"
            gold.write_text(json.dumps(gd, ensure_ascii=False), encoding="utf-8")
            ph0 = json.loads(run(book, gold, "--json").stdout)["place_hierarchy"]
            self.assertEqual(ph0["compared"], 0)
            self.assertEqual(ph0["provisional"], 1)
            gd["places"][0]["level_status"] = "verified"
            gold.write_text(json.dumps(gd, ensure_ascii=False), encoding="utf-8")

            dd["places"][1]["parent"] = "p_jingzhou2"
            save_data(book, dd)
            ph2 = json.loads(run(book, gold, "--json").stdout)["place_hierarchy"]
            self.assertEqual(ph2["parent"]["ok"], 0)
            self.assertEqual(ph2["all_ok"], 0)

            # 父级的规范名不同（某谷 / 某谷山门）不该算推断错；
            # gold 声明别名后要能匹配上。
            gd["places"][0]["parent_aliases"] = ["某州城"]
            gold.write_text(json.dumps(gd, ensure_ascii=False), encoding="utf-8")
            dd["places"][1]["parent"] = "p_jingzhou"
            dd["places"][0]["name"] = "某州城"
            save_data(book, dd)
            ph3 = json.loads(run(book, gold, "--json").stdout)["place_hierarchy"]
            self.assertEqual(ph3["parent"]["ok"], 1)
            self.assertEqual(ph3["all_ok"], 1)

    def test_place_parent_unknown_is_not_scored(self):
        """gold 没标 parent（原文无线索）时 parent 不判定；virtual 容器不算推断。"""
        with tempfile.TemporaryDirectory() as tmp:
            book, gold = make_book(Path(tmp))
            gd = json.loads(gold.read_text(encoding="utf-8"))
            gd["places"] = [{"name": "某宗", "first_ch": 1, "level": 3,
                             "branch": "continent"}]
            gold.write_text(json.dumps(gd, ensure_ascii=False), encoding="utf-8")
            dd = load_data(book)
            dd["places"] = [
                {"id": "p_root", "name": "某界", "level": 1, "branch": "continent",
                 "first_ch": 0, "virtual": True},
                {"id": "p_sect", "name": "某宗", "first_ch": 1, "level": 3,
                 "branch": "continent", "parent": "p_root"},
            ]
            save_data(book, dd)
            ph = json.loads(run(book, gold, "--json").stdout)["place_hierarchy"]
            self.assertEqual(ph["compared"], 1)
            self.assertEqual(ph["parent_compared"], 0)
            self.assertEqual((ph["level"]["ok"], ph["branch"]["ok"]), (1, 1))
            self.assertEqual(ph["all_ok"], 0)
            self.assertEqual(ph["bad"], [])

    def test_realm_roster_and_stages(self):
        """境界按总述点名即收；stages 只对有写法的层评分，其余记臆造。"""
        with tempfile.TemporaryDirectory() as tmp:
            book, gold = make_book(Path(tmp))
            gd = json.loads(gold.read_text(encoding="utf-8"))
            gd["realms"] = [
                {"name": "炼气", "family": "fam_01", "rank": 1, "first_ch": 1,
                 "stages": ["一层", "二层"]},
                {"name": "筑基", "family": "fam_01", "rank": 2, "first_ch": 1,
                 "stages": [], "stages_undetermined": "前200章无分层写法"},
                {"name": "化神", "family": "fam_01", "rank": 3, "first_ch": 1},
            ]
            gold.write_text(json.dumps(gd, ensure_ascii=False), encoding="utf-8")
            dd = load_data(book)
            dd["realms"] = [
                {"name": "炼气", "family": "fam_01", "rank": 1, "stages": ["一层", "二层"]},
                {"name": "筑基", "family": "fam_01", "rank": 2, "stages": ["初期"]},
            ]
            save_data(book, dd)
            realm = json.loads(run(book, gold, "--json").stdout)["realms"]
            self.assertEqual((realm["gold"], realm["hits"]), (3, 2))
            self.assertEqual([m["gold"] for m in realm["misses"]], ["化神"])
            self.assertEqual((realm["stages"]["compared"], realm["stages"]["exact"]),
                             (1, 1))
            # gold 标 undetermined 的境界不评分，也不因候选按全书补全而记臆造
            self.assertEqual([r["gold"] for r in realm["stages"]["invented"]], [])

    def test_candidate_error_only_counts_while_still_present(self):
        """gold 标注的错误只对仍存在的候选条目扣分：修掉/删掉后不再重复惩罚。"""
        with tempfile.TemporaryDirectory() as tmp:
            book, gold = make_book(Path(tmp))
            gd = json.loads(gold.read_text(encoding="utf-8"))
            gd["candidate_errors"] = {"entities": [
                {"name": "已删掉的实体", "verdict": "duplicate", "why": "重复"}]}
            gold.write_text(json.dumps(gd, ensure_ascii=False), encoding="utf-8")
            ent = json.loads(run(book, gold, "--json").stdout)["entities"]
            self.assertEqual(ent["errors"], [])
            self.assertEqual(ent["precision"], 100.0)

    def test_unresolved_entities_are_listed(self):
        """未解端点要给出实体明细，才能区分 gold 未覆盖与名字写法对不上。"""
        with tempfile.TemporaryDirectory() as tmp:
            book, gold = make_book(Path(tmp))
            dd = load_data(book)
            dd["entities"].append({"id": "e_extra", "name": "某配角",
                                   "type": "character", "first_ch": 1})
            dd["relations"].append({"s": "e_hanli", "t": "e_extra", "type": "social",
                                    "first_ch": 1,
                                    "evidence": [{"coordinate": "ch1:p1",
                                                  "quote": PARAS[0]}]})
            save_data(book, dd)
            rel = json.loads(run(book, gold, "--json").stdout)["relations"]
            self.assertGreaterEqual(rel["unresolved"], 1)
            self.assertIn("某配角", [r["name"] for r in rel["unresolved_entities"]])

    def test_missing_gold_is_friendly(self):
        with tempfile.TemporaryDirectory() as tmp:
            book, _ = make_book(Path(tmp))
            proc = run(book, Path(tmp) / "nope.json")
            self.assertEqual(proc.returncode, 1)
            self.assertIn("gold", proc.stderr)
            # 提示要给出「最小字段」而不是只报路径：skill 安装包里没有 eval/
            self.assertIn("chapters[]", proc.stderr)
            self.assertIn("--gold", proc.stderr)


if __name__ == "__main__":
    unittest.main()
