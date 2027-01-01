"""境界定义句的句式与族名（bug.md #23、#24）。

扫描器是召回层：这些用例只守住「常见写法能取出完整的链、族名不出现残字」，
不要求脚本判断出哪些列表真的不是等级体系——那一步交给复核。

句子都用通用境界名，不取自任何一本书。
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
import realms as R  # noqa: E402


def scan(*chapters):
    """把每段文字各写成一章，返回 build_scan 的结果。"""
    with tempfile.TemporaryDirectory() as tmp:
        book = Path(tmp) / "book"
        (book / "chapters").mkdir(parents=True)
        for i, text in enumerate(chapters, 1):
            (book / "chapters" / f"ch-{i:03d}.txt").write_text(text, encoding="utf-8")
        return R.build_scan(R.load_chapters(book))


def chains(result):
    """{族名: 按层次排好的境界名}。"""
    out = {}
    for fam in result["families"]:
        rows = sorted((r for r in result["realms"] if r["family_name"] == fam["name"]),
                      key=lambda r: r["rank"])
        out[fam["name"]] = [r["name"] for r in rows]
    return out


def thrice(sentence):
    """同一段写三章：定义句里的数量对不上时，条目靠反复出现才被采信。"""
    return [sentence] * 3


class DefinitionSentencesTest(unittest.TestCase):
    """同一条等级链的几种常见写法。"""

    FORMS = {
        "动词后带冒号": "修仙境界共分三层：炼气、筑基、结丹。",
        "共分 N 层加冒号": "修仙境界共分三层：炼气、筑基、结丹。",
        "共有 N 层加冒号": "修仙境界共有三层：炼气、筑基、结丹。",
        "量词在上一小句": "修仙境界共分三层，分别是炼气、筑基、结丹。",
        "分成": "修仙境界分成三层：炼气、筑基、结丹。",
        "分作": "修仙境界分作三层：炼气、筑基、结丹。",
        "以三个境界收尾": "修仙境界共分炼气、筑基、结丹三个境界。",
        "以三个层次收尾": "修仙境界共分炼气、筑基、结丹三个层次。",
        "合计在后一小句": "修仙境界分别是炼气、筑基、结丹，共三层。",
    }

    def test_every_form_yields_the_chain_in_order(self):
        for form, sentence in self.FORMS.items():
            with self.subTest(form=form):
                got = chains(scan(*thrice(sentence)))
                self.assertEqual(got, {"修仙": ["炼气", "筑基", "结丹"]})

    def test_subject_before_a_direction_phrase_is_still_found(self):
        got = chains(scan(*thrice("修仙境界共有三层，从低到高分别是炼气、筑基、结丹。")))
        self.assertEqual(got, {"修仙": ["炼气", "筑基", "结丹"]})

    def test_existing_multi_clause_style_still_works(self):
        got = chains(scan(*thrice("下境界包括了炼气、筑基等五层，中境界有结丹、元婴三层。")))
        self.assertEqual(got, {"默认": ["炼气", "筑基", "结丹", "元婴"]})


class FamilyNameTest(unittest.TestCase):
    def test_subject_ending_in_a_meta_word_keeps_whole_word(self):
        for subject in ("修士", "本门", "修仙界"):
            with self.subTest(subject=subject):
                got = chains(scan(*thrice(f"{subject}修为共分三层：炼气、筑基、结丹。")))
                self.assertEqual(list(got), [subject])

    def test_subject_next_to_a_count_is_found(self):
        for sentence, subject in (
                ("修士的修为分作九阶，依次是一阶、二阶、三阶，共九阶。", "修士"),
                ("武僧共有三层境界，由低到高，分别是铜身、铁骨、金身。", "武僧"),
                ("武僧一共有九大境界，由低到高，分别是铜身、铁骨、金身。", "武僧")):
            with self.subTest(sentence=sentence):
                got = chains(scan(*thrice(sentence)))
                self.assertEqual(list(got), [subject])

    def test_missing_subject_is_named_default(self):
        got = chains(scan(*thrice("术士一共有九大境界，从下到上，分别是一转、二转、三转。")))
        self.assertEqual(got, {"默认": ["一转", "二转", "三转"]})

    def test_a_list_in_subject_position_has_no_family_name(self):
        # 「A、B、C 这三大境界」：主语就是列表本身，没有可比域的名字。
        for sentence in ("引气、筑基、金丹三大境界，乃是修行的根基。",
                         "引气、筑基、金丹这三大境界，乃是修行的根基。"):
            with self.subTest(sentence=sentence):
                got = chains(scan(sentence))
                self.assertEqual(got, {"默认": ["引气", "筑基", "金丹"]})

    def test_direction_phrase_in_front_of_the_verb_is_not_the_subject(self):
        got = chains(scan(*thrice("术士的修为从下到上分别是一转、二转、三转。")))
        self.assertEqual(got, {"术士": ["一转", "二转", "三转"]})

    def test_counted_named_chain_next_to_a_cardinal_chain_does_not_crash(self):
        # 「共分三层：铜身、铁骨、金身」的条目没有数词形态（cardinal 为空值），
        # 同一本书里又有「三转」这类数词形态。以前这种组合会让扫描直接崩掉。
        got = chains(scan(
            *thrice("术士一共有九大境界，从下到上，分别是一转、二转、三转。"),
            *thrice("武僧共有三层境界，由低到高，分别是铜身、铁骨、金身。")))
        self.assertIn(["铜身", "铁骨", "金身"], list(got.values()))

    def test_two_subjectless_families_do_not_merge(self):
        got = chains(scan(
            *thrice("术士一共有九大境界，从下到上，分别是一转、二转、三转。"),
            *thrice("武僧的修为一共有三层，境界由低到高，分别是铜身、铁骨、金身。")))
        self.assertEqual(set(got), {"默认", "默认2"})
        self.assertEqual(sorted(got.values()), [["一转", "二转", "三转"], ["铜身", "铁骨", "金身"]])

    def test_two_named_families_keep_their_names(self):
        got = chains(scan(
            "武者的修为共分九品，依次是一品、二品、三品，共九品。\n",
            "术士的修为共分七阶，依次是一阶、二阶、三阶，共七阶。\n"))
        self.assertEqual(set(got), {"武者", "术士"})

    def test_default_name_goes_to_a_subjectless_definition_only(self):
        """取不到主语的定义句叫「默认」；没有定义句的族沿用「体系N」。"""
        stats = {n: {"first_ch": 1, "cardinal": None} for n in ("甲境", "乙境", "丙境")}
        edges = {("甲境", "乙境"): {}, ("乙境", "丙境"): {}}
        named = [f["name"] for f in R.build_families(stats, edges, [], {})[0]]
        self.assertEqual(named, ["体系1"])
        defined = [{"names": ["甲境", "乙境", "丙境"], "family_name": "", "technique": False,
                    "ch": 1, "coordinate": "", "quote": ""}]
        named = [f["name"] for f in R.build_families(stats, edges, defined, {})[0]]
        self.assertEqual(named, ["默认"])

    def test_default_name_helper_counts_up(self):
        fams = [{"name": n} for n in ("默认", "默认2", "术士")]
        self.assertEqual(R.next_default_name(fams), "默认3")
        self.assertEqual(R.next_default_name([]), "默认")


class NoSystemHintTest(unittest.TestCase):
    HINT_PARTS = ("句式没命中", "没有修为设定", "realms.overrides.json")

    def test_hint_names_both_causes_and_points_to_overrides(self):
        result = scan("他的境界很高，心境也沉稳。")
        self.assertEqual(result["families"], [])
        hint = " ".join(result["warnings"])
        for part in self.HINT_PARTS:
            self.assertIn(part, hint)

    def test_catalog_says_the_same_when_no_realm_system_exists(self):
        with tempfile.TemporaryDirectory() as tmp:
            book = Path(tmp) / "book"
            (book / "out").mkdir(parents=True)
            batch = {"entities": [], "relations": [], "chapters": [], "places": [],
                     "foreshadows": []}
            (book / "out" / "batch-01.json").write_text(
                json.dumps(batch, ensure_ascii=False), encoding="utf-8")
            done = subprocess.run(
                [sys.executable, str(ROOT / "scripts" / "catalog.py"), "--book", str(book)],
                capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(done.returncode, 0, done.stderr)
        for part in self.HINT_PARTS:
            self.assertIn(part, done.stdout)


class NoiseControlTest(unittest.TestCase):
    """非等级列表可以进 definitions，但只出现一次时不会直接成为境界。"""

    def test_list_mentioned_once_does_not_become_realms(self):
        result = scan("门下弟子分为外门、内门、真传，各修三层功法，境界各有高低。")
        self.assertEqual(result["realms"], [])


class NoQuantifierDefinitionTest(unittest.TestCase):
    """bug.md #41：境界/修为紧贴分为类动词时免量词；保守边界挡住人名串。"""

    def test_meta_next_to_enum_verb_is_recalled(self):
        for sentence in (
                "修行境界分为：引气、筑基、金丹",
                "修为分为引气、筑基、金丹",
                "境界划分为引气、筑基、金丹"):
            with self.subTest(sentence=sentence):
                got = chains(scan(*thrice(sentence)))
                self.assertEqual(list(got.values()), [["引气", "筑基", "金丹"]])

    def test_no_quantifier_still_needs_repeated_mentions(self):
        # 证据门槛不变：只写一次的无量词定义句仍不采信。
        self.assertEqual(scan("修行境界分为：引气、筑基、金丹。")["realms"], [])

    def test_include_person_names_do_not_form_a_chain(self):
        # 动词在前、元词在句尾的人名串不进免量词通道。
        got = chains(scan(*thrice("包括张三、李四等人都只有筑基修为。")))
        self.assertEqual(got, {})

    def test_non_meta_word_and_include_verb_stay_excluded(self):
        from novel_atlas.realms.frames import enum_items
        self.assertEqual(enum_items("实力分为引气、筑基、金丹"), [])
        self.assertEqual(enum_items("境界包括引气、筑基、金丹"), [])


class DirectionPhraseTest(unittest.TestCase):
    """bug.md #98：「境界从低到高依次是 A、B、C」——方位短语夹在元词和动词之间。"""

    FORMS = ("境界从低到高依次是引气、筑基、金丹",
             "修炼境界由低到高分别是引气、筑基、金丹",
             "境界从低到高分为引气、筑基、金丹")

    def test_direction_phrase_between_meta_word_and_verb_is_recalled(self):
        from novel_atlas.realms.frames import enum_items
        for sentence in self.FORMS:
            with self.subTest(sentence=sentence):
                self.assertEqual(enum_items(sentence), ["引气", "筑基", "金丹"])

    def test_direction_phrase_chain_still_needs_repeated_mentions(self):
        # 没有数量声明，证据门槛照旧：只写一次不采信。
        sentence = "境界从低到高依次是引气、筑基、金丹。"
        self.assertEqual(scan(sentence)["realms"], [])
        got = chains(scan(*thrice(sentence)))
        self.assertEqual(list(got.values()), [["引气", "筑基", "金丹"]])


class TailCountTest(unittest.TestCase):
    """bug.md #98：数量写在列表尾巴上（「…、元婴四层」），单次出现即采信。"""

    FORMS = {
        "裸单位": "境界分为炼气、筑基、金丹、元婴四层。",
        "带主语": "修行境界分为炼气、筑基、金丹、元婴四层。",
        "修为": "修士的修为分为炼气、筑基、金丹、元婴四层。",
        "数量在句中": "老人叮嘱他，修行境界分为炼气、筑基、金丹、元婴四层，不可躁进。",
        "四个境界": "修行境界分为炼气、筑基、金丹、元婴四个境界。",
        "四大境界": "修行境界分为炼气、筑基、金丹、元婴四大境界。",
        "四个层次": "修行境界分为炼气、筑基、金丹、元婴四个层次。",
        "四个等级": "修行境界分为炼气、筑基、金丹、元婴四个等级。",
        "带这": "修行境界分为炼气、筑基、金丹、元婴这四个境界。",
        "带等": "修行境界分为炼气、筑基、金丹、元婴等四层。",
    }
    CHAIN = ["炼气", "筑基", "金丹", "元婴"]

    def test_every_form_yields_the_chain_from_a_single_mention(self):
        for form, sentence in self.FORMS.items():
            with self.subTest(form=form):
                got = chains(scan(sentence))
                self.assertEqual(list(got.values()), [self.CHAIN])

    def test_counted_chain_is_not_attached_as_stages(self):
        # 「…四个境界」的尾巴以前会被当成某一级的小境界，整条链挂到第一级上。
        for sentence in ("修行境界分为炼气、筑基、金丹、元婴四个境界。",
                         "修行境界共分四个境界：炼气、筑基、金丹、元婴。",
                         "修行境界分为炼气、筑基、金丹、元婴五个等级。"):
            with self.subTest(sentence=sentence):
                realms = scan(sentence)["realms"]
                self.assertEqual([r["stages"] for r in realms], [[]] * len(realms))


class CountPhraseTest(unittest.TestCase):
    """bug.md #42：共分/分为 N 层的数量声明取到 count，单次出现即可免检。"""

    def test_count_value_reads_split_forms(self):
        from novel_atlas.realms.frames import count_value
        for sentence in (
                "修行境界共分三层：引气、筑基、金丹",
                "修行境界分为三层，分别是引气、筑基、金丹",
                "修行境界分作三层：引气、筑基、金丹",
                "修行境界划分为三层：引气、筑基、金丹",
                "修行境界共有三层",
                "一共九转"):
            with self.subTest(sentence=sentence):
                self.assertEqual(count_value(sentence),
                                 9 if "九转" in sentence else 3)

    def test_count_value_reads_a_trailing_count(self):
        from novel_atlas.realms.frames import count_value
        for sentence, expected in (
                ("境界分为炼气、筑基、金丹、元婴四层", 4),
                ("炼气、筑基、金丹、元婴这四大境界，乃是修行的根基", 4),
                ("境界分为炼气、筑基、金丹、元婴等四层", 4),
                ("境界分为炼气、筑基、金丹、元婴四个阶段", 4),
                # 小境界句的数量不是整条链的
                ("境界分为炼气、筑基、金丹，金丹又分初期、中期、后期三个阶段", None),
                # 「八重层次」是层级称呼，不是数量
                ("其中，甲术、乙术有着八重层次，只有七重而已", None),
                # 几个小句各带数量是分段列举，没有整条链的总数
                ("下境界包括了炼气、筑基等五层，中境界有结丹、元婴三层", None),
                ("门下弟子分为外门、内门、真传，各修三层功法，境界各有高低", None),
                ("包括张三、李四等四人都只有筑基修为", None)):
            with self.subTest(sentence=sentence):
                self.assertEqual(count_value(sentence), expected)

    def test_count_phrase_chain_from_a_single_mention(self):
        # 关键：不再依赖 thrice 三章兜底，count 与条目数相符即采信。
        got = chains(scan("修行境界共分三层：引气、筑基、金丹。"))
        self.assertEqual(got, {"修行": ["引气", "筑基", "金丹"]})


if __name__ == "__main__":
    unittest.main()
