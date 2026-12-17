"""概念可见性与同名提示：别名并簇、catalog 概念目录与 L1 根置顶、同名跨类聚合告警。"""

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))
import _bootstrap  # noqa: E402,F401

import catalog  # noqa: E402
from novel_atlas.lint import check_cross_batch  # noqa: E402
from novel_atlas.merge.concepts import merge_concepts  # noqa: E402


def concept(cid, name, kind="technique", aliases=None, first_ch=None, desc="", **extra):
    c = {"id": cid, "kind": kind, "name": name}
    if aliases is not None:
        c["aliases"] = aliases
    if first_ch is not None:
        c["first_ch"] = first_ch
    if desc:
        c["desc"] = desc
    c.update(extra)
    return c


class ConceptAliasMergeTest(unittest.TestCase):
    def test_alias_links_two_concepts_in_same_kind(self):
        out = merge_concepts([
            ("b1", {"concepts": [concept("c_zizhi_sideng", "资质四等", "item_grade",
                                         aliases=["资质"], first_ch=3, desc="短")]}),
            ("b2", {"concepts": [concept("c_zizhi", "资质", "item_grade",
                                         first_ch=5, desc="更长的简介")]}),
        ])
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0]["id"], "c_zizhi_sideng")
        self.assertEqual(out[0]["name"], "资质四等")
        self.assertIn("资质", out[0]["aliases"])
        self.assertEqual(out[0]["desc"], "更长的简介")
        self.assertEqual(out[0]["first_ch"], 3)

    def test_alias_alias_shared_merges(self):
        out = merge_concepts([
            ("b1", {"concepts": [concept("c_a", "甲功", aliases=["绝招"])]}),
            ("b2", {"concepts": [concept("c_b", "乙功", aliases=["绝招"])]}),
        ])
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0]["id"], "c_a")
        self.assertIn("乙功", out[0]["aliases"])

    def test_alias_chain_merges_all(self):
        out = merge_concepts([
            ("b1", {"concepts": [concept("c_a", "甲功", aliases=["乙功"])]}),
            ("b2", {"concepts": [concept("c_b", "乙功", aliases=["丙功"])]}),
            ("b3", {"concepts": [concept("c_c", "丙功")]}),
        ])
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0]["id"], "c_a")
        self.assertIn("乙功", out[0]["aliases"])
        self.assertIn("丙功", out[0]["aliases"])

    def test_different_kinds_do_not_merge(self):
        out = merge_concepts([
            ("b1", {"concepts": [concept("c_a", "杀招", "technique", aliases=["绝招"])]}),
            ("b2", {"concepts": [concept("c_b", "绝招", "worldview")]}),
        ])
        self.assertEqual(len(out), 2)

    def test_generic_and_single_char_aliases_do_not_merge(self):
        out = merge_concepts([
            ("b1", {"concepts": [concept("c_a", "九转玄功", aliases=["功法"])]}),
            ("b2", {"concepts": [concept("c_b", "天雷诀", aliases=["功法"])]}),
            ("b3", {"concepts": [concept("c_c", "雷法", aliases=["诀"])]}),
            ("b4", {"concepts": [concept("c_d", "诀")]}),
        ])
        self.assertEqual(len(out), 4)

    def test_exact_name_still_merges_and_unions_aliases(self):
        out = merge_concepts([
            ("b1", {"concepts": [concept("c_a", "灵气复苏", "worldview", aliases=["复苏"],
                                         rules=["规则甲"])]}),
            ("b2", {"concepts": [concept("c_a", "灵气复苏", "worldview", aliases=["灵气"],
                                         rules=["规则乙"])]}),
        ])
        self.assertEqual(len(out), 1)
        self.assertEqual(set(out[0]["aliases"]), {"复苏", "灵气"})
        self.assertEqual(out[0]["rules"], ["规则甲", "规则乙"])


def book_with_concepts(tmp):
    root = Path(tmp)
    out = root / "out"
    out.mkdir(parents=True)
    b1 = {
        "entities": [{"id": "e_a", "name": "甲", "type": "character", "aliases": []}],
        "places": [{"id": "p_zhongtu", "name": "中土", "level": 1, "branch": "continent",
                    "parent": None, "first_ch": 1},
                   {"id": "p_qingmao", "name": "青茅山", "level": 3, "branch": "continent",
                    "parent": "p_zhongtu", "first_ch": 2}],
        "concepts": [concept("c_jiuzhuan", "九转玄功", "technique",
                             aliases=["玄功"], first_ch=2, desc="功法")],
        "relations": [], "chapters": [], "foreshadows": [],
    }
    b2 = {
        "entities": [], "places": [],
        "concepts": [concept("c_xuangong", "玄功", "technique", first_ch=3, desc="别名并入")],
        "relations": [], "chapters": [], "foreshadows": [],
    }
    (out / "batch-01.json").write_text(json.dumps(b1, ensure_ascii=False), encoding="utf-8")
    (out / "batch-02.json").write_text(json.dumps(b2, ensure_ascii=False), encoding="utf-8")
    return root


class CatalogConceptSectionTest(unittest.TestCase):
    def test_concepts_section_and_l1_roots(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = book_with_concepts(tmp)
            text, counts, _ = catalog.build(root, "batch-03")
            self.assertEqual(counts["concepts"], 1, "别名并簇后概念应只剩 1 条")
            self.assertIn("## 已登场概念目录（id｜kind｜正名｜别名）", text)
            self.assertIn("c_jiuzhuan｜technique｜九转玄功｜玄功", text)
            self.assertIn("L1 根节点：中土（parent 只能指向这些或本目录已列出的地点）", text)
            self.assertIn("概念 1", text.splitlines()[0])

    def test_budgeted_catalog_keeps_concepts_and_roots(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = book_with_concepts(tmp)
            text, full, counts, _ = catalog.build_with_index(root, "batch-03", max_chars=1200)
            self.assertIn("## 已登场概念目录（id｜kind｜正名｜别名）", text)
            self.assertIn("c_jiuzhuan", full)
            self.assertIn("L1 根节点：中土", text)
            self.assertLessEqual(len(text.split("\n\n", 1)[0]) + len(text), 1200 + 80)
            self.assertEqual(counts["concepts"], 1)

    def test_full_index_has_concepts(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = book_with_concepts(tmp)
            text, full, counts, _ = catalog.build_with_index(root, "batch-03", max_chars=100)
            self.assertIn("c_jiuzhuan", full)
            self.assertIn("完整见 catalog-full.md", text)
            self.assertEqual(counts["concepts"], 1)


def cross(*batches):
    return [(f"batch-{i:02d}.json", b) for i, b in enumerate(batches, 1)]


class SameNameCrossKindTest(unittest.TestCase):
    def test_entity_different_types_warn_aggregated(self):
        errors, warnings = check_cross_batch(cross(
            {"entities": [{"id": "e_a", "name": "天元宝莲", "type": "creature"}]},
            {"entities": [{"id": "e_b", "name": "天元宝莲", "type": "item"}]},
        ))
        self.assertEqual(errors, [])
        hits = [w for w in warnings if "同名跨类" in w]
        self.assertEqual(len(hits), 1, warnings)
        self.assertIn("entity:creature / entity:item", hits[0])
        self.assertIn("1 处", hits[0])
        self.assertIn("天元宝莲", hits[0])

    def test_multiple_names_same_pair_are_one_warning(self):
        b1 = {"entities": [
            {"id": "e_1", "name": "铜皮蛊", "type": "creature"},
            {"id": "e_2", "name": "九叶生机草", "type": "creature"},
            {"id": "e_3", "name": "三更蛊", "type": "creature"},
        ]}
        b2 = {"entities": [
            {"id": "e_4", "name": "铜皮蛊", "type": "item"},
            {"id": "e_5", "name": "九叶生机草", "type": "item"},
            {"id": "e_6", "name": "三更蛊", "type": "item"},
        ]}
        _, warnings = check_cross_batch(cross(b1, b2))
        hits = [w for w in warnings if "同名跨类" in w]
        self.assertEqual(len(hits), 1, warnings)
        self.assertIn("3 处", hits[0])

    def test_org_and_place_same_name_is_legit(self):
        _, warnings = check_cross_batch(cross(
            {"entities": [{"id": "e_sect", "name": "青云宗", "type": "org"}],
             "places": [{"id": "p_sect", "name": "青云宗", "level": 4,
                         "branch": "continent", "parent": "p_root"}]},
        ))
        self.assertFalse([w for w in warnings if "同名跨类" in w], warnings)

    def test_entity_and_concept_same_name_warn(self):
        _, warnings = check_cross_batch(cross(
            {"entities": [{"id": "e_item", "name": "抽髓丸", "type": "item"}]},
            {"concepts": [concept("c_grade", "抽髓丸", "item_grade")]},
        ))
        hits = [w for w in warnings if "同名跨类" in w]
        self.assertEqual(len(hits), 1, warnings)
        self.assertIn("concept:item_grade / entity:item", hits[0])


class ConceptCatalogDocTest(unittest.TestCase):
    def test_template_and_analyze_document_concepts(self):
        template = (ROOT / "scripts" / "batch_template.md").read_text(encoding="utf-8")
        self.assertIn("{{CONCEPTS}}", template)
        self.assertIn("## 已登场概念目录（id｜kind｜正名｜别名）", template)
        self.assertIn('"aliases":["别名"]', template)
        for needle in ("九转玄功", "黄玄地天", "宗门贡献点制度", "灵气复苏"):
            self.assertIn(needle, template, f"模板缺少概念 kind 例子：{needle}")
        self.assertIn("同义别称写进 `aliases`", template)
        analyze = (ROOT / "skills" / "novel-atlas" / "references" / "analyze.md").read_text(
            encoding="utf-8")
        self.assertIn("{{CONCEPTS}}", analyze)
        self.assertIn("六节", analyze)
        self.assertIn("L1 根节点", analyze)


if __name__ == "__main__":
    unittest.main()
