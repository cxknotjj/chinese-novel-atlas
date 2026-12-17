"""声明式图鉴（feature #3）回归测试。

覆盖：声明与请求文件校验、assign 优先与 collection 并集、旧键归一、
lint / validate 按声明校验、merge 条件写出 atlas/collections.json、
catalog 图鉴契约块、build 只在有声明时注入图鉴视图、无声明书产物不变。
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
from novel_atlas.collections import (apply_declaration, declaration_problems,  # noqa: E402
                                     normalize, snapshot)
from novel_atlas.lint import check  # noqa: E402
from novel_atlas.store import (AtlasStore, check_atlas, load_atlas,  # noqa: E402
                               load_manifest, write_atlas)


def run(script, *args):
    return subprocess.run([sys.executable, str(SCRIPTS / script), *args],
                          capture_output=True, text=True, encoding="utf-8")


def decl_fixture():
    return {
        "schema": "collections/1",
        "collections": [
            {"id": "gu", "name": "蛊虫", "origin": "user",
             "rule": "只收原文写到的蛊虫", "examples": ["甲虫"],
             "entity_types": ["creature", "item"],
             "fields": [
                 {"key": "品阶", "type": "enum", "values": ["一阶", "二阶"], "aliases": ["等级"], "required": True},
                 {"key": "宿主", "type": "text"},
                 {"key": "数量", "type": "number"},
             ]},
            {"id": "skill", "name": "杀招", "origin": "suggested",
             "entity_types": [], "concept_kinds": ["technique"],
             "fields": [{"key": "品阶", "type": "enum", "values": ["凡品", "仙品"], "required": True}]},
        ],
        "assign": {"gu": ["丙虫"]},
    }


def make_book(root: Path, *, declaration=True, request=True, tags=True):
    out = root / "out"
    out.mkdir(parents=True)
    (root / "chunk-meta.json").write_text(json.dumps({
        "source": "示例.txt", "chapters_found": 3, "total_chars": 3000,
        "chapters": [{"ch": 1, "words": 1000}, {"ch": 2, "words": 1000}, {"ch": 3, "words": 1000}],
    }, ensure_ascii=False), encoding="utf-8")
    b1 = {
        "entities": [
            {"id": "e_gu_a", "name": "甲虫", "type": "creature", "group": "南疆",
             "aliases": [], "desc": "一阶蛊虫", "first_ch": 1, "collection": ["gu"],
             "attrs": {"品阶": "一阶", "宿主": "路人"}, "attrs_safe": {"品阶": "一阶", "宿主": "路人"}},
            {"id": "e_gu_b", "name": "乙虫", "type": "creature", "group": "南疆",
             "aliases": [], "desc": "二阶蛊虫", "first_ch": 2, "collection": ["gu"],
             "attrs": {"等级": "二阶"}, "attrs_safe": {"等级": "二阶"}},
            {"id": "e_assign_c", "name": "丙虫", "type": "creature", "group": "南疆",
             "aliases": [], "desc": "靠 assign 进图鉴", "first_ch": 2,
             "attrs": {"品阶": "二阶"}, "attrs_safe": {"品阶": "二阶"}},
            {"id": "e_hero", "name": "主角", "type": "character", "group": "南疆",
             "aliases": [], "desc": "主角", "first_ch": 1},
        ],
        "concepts": [
            {"id": "c_kill", "name": "仙道杀招", "kind": "technique", "desc": "一式杀招", "first_ch": 2,
             "collection": ["skill"], "attrs": {"品阶": "仙品"}, "attrs_safe": {"品阶": "仙品"}},
        ],
        "relations": [], "foreshadows": [], "realms": [], "places": [],
        "chapters": [
            {"ch": 1, "title": "初", "words": 1000, "summary": "始", "hook_type": "悬念", "emotion": "平",
             "tension": 0.4, "new_entities": ["e_gu_a", "e_hero"], "new_foreshadows": [], "battles": []},
            {"ch": 2, "title": "遇", "words": 1000, "summary": "遇", "hook_type": "冲突", "emotion": "紧张",
             "tension": 0.6, "new_entities": ["e_gu_b", "e_assign_c"], "new_foreshadows": [], "battles": []},
            {"ch": 3, "title": "终", "words": 1000, "summary": "终", "hook_type": "危机", "emotion": "爽",
             "tension": 0.8, "new_entities": [], "new_foreshadows": [], "battles": []},
        ],
    }
    b2 = {
        "entities": [
            {"id": "e_gu_a", "name": "甲虫", "type": "creature", "group": "南疆",
             "aliases": [], "desc": "一阶蛊虫", "first_ch": 1, "collection": ["gu"],
             "attrs": {"数量": 3}},
        ],
        "concepts": [
            {"id": "c_kill", "name": "仙道杀招", "kind": "technique", "desc": "一式杀招", "first_ch": 2,
             "collection": ["skill"], "attrs": {"来历": "古仙"}},
        ],
        "relations": [], "foreshadows": [], "realms": [], "places": [], "chapters": [],
    }
    if not tags:
        for batch in (b1, b2):
            for item in (batch.get("entities") or []) + (batch.get("concepts") or []):
                item.pop("collection", None)
    (out / "batch-01.json").write_text(json.dumps(b1, ensure_ascii=False), encoding="utf-8")
    (out / "batch-02.json").write_text(json.dumps(b2, ensure_ascii=False), encoding="utf-8")
    if declaration:
        (root / "collections.json").write_text(
            json.dumps(decl_fixture(), ensure_ascii=False, indent=2), encoding="utf-8")
    if request:
        (root / "collections.request.json").write_text(
            json.dumps({"schema": "collections-request/1", "collections": ["蛊虫"]},
                       ensure_ascii=False), encoding="utf-8")


class DeclarationTest(unittest.TestCase):
    def test_valid_declaration_and_request(self):
        self.assertEqual(declaration_problems(decl_fixture(),
                                              {"schema": "collections-request/1",
                                               "collections": ["蛊虫"]}), [])

    def test_request_accepts_object_items(self):
        req = {"schema": "collections-request/1",
               "collections": [{"name": "蛊虫", "fields": [{"key": "宿主", "type": "text"}]}]}
        self.assertEqual(declaration_problems(decl_fixture(), req), [])

    def test_request_category_must_exist_and_be_user_origin(self):
        req = {"schema": "collections-request/1", "collections": ["蛊虫", "法宝"]}
        problems = declaration_problems(decl_fixture(), req)
        self.assertTrue(any("法宝" in p and "未出现" in p for p in problems), problems)
        req2 = {"schema": "collections-request/1", "collections": ["杀招"]}
        problems2 = declaration_problems(decl_fixture(), req2)
        self.assertTrue(any("杀招" in p and "origin" in p for p in problems2), problems2)

    def test_declaration_rejects_bad_fields_and_sources(self):
        decl = decl_fixture()
        decl["collections"][0]["entity_types"] = ["unknown"]
        decl["collections"][0]["fields"].append({"key": "品阶", "type": "enum", "values": []})
        decl["collections"][1]["fields"][0]["type"] = "ref"
        decl["assign"]["nope"] = ["甲虫"]
        problems = declaration_problems(decl)
        text = "\n".join(problems)
        self.assertIn("未知类型", text)
        self.assertIn("key 重复", text)
        self.assertIn("type 必须是", text)
        self.assertIn("assign 引用了未声明的图鉴", text)

    def test_snapshot_drops_rule_examples_origin_and_aliases(self):
        norm = normalize(decl_fixture())
        snap = snapshot(norm)
        self.assertEqual([c["id"] for c in snap], ["gu", "skill"])
        for c in snap:
            self.assertEqual(set(c), {"id", "name", "entity_types", "concept_kinds", "fields"})
        self.assertEqual(snap[0]["fields"][0], {"key": "品阶", "type": "enum", "values": ["一阶", "二阶"]})
        self.assertNotIn("aliases", snap[0]["fields"][0])

    def test_apply_declaration_assign_union_and_alias(self):
        ents = [
            {"id": "e1", "name": "甲虫", "type": "creature", "collection": ["gu", "gu"],
             "attrs": {"品阶": "一阶", "等级": "旧值"}, "attrs_safe": {"等级": "二阶"}},
            {"id": "e2", "name": "丙虫", "type": "creature", "attrs": {"品阶": "二阶"}},
        ]
        concepts = []
        stats = apply_declaration(ents, concepts, normalize(decl_fixture()))
        self.assertEqual(ents[0]["collection"], ["gu"])
        self.assertEqual(ents[0]["attrs"], {"品阶": "一阶"})       # 规范键优先，旧键删除
        self.assertEqual(ents[0]["attrs_safe"], {"品阶": "二阶"})  # 旧键归一
        self.assertEqual(ents[1]["collection"], ["gu"])            # assign 按正名命中
        self.assertEqual(stats["assigned"], 1)
        self.assertEqual(stats["aliases_normalized"], 2)


class LintCollectionsTest(unittest.TestCase):
    def _check(self, batch, declaration=None):
        return check(batch, {"chapters": []}, None, declaration=declaration)

    def test_valid_batch_passes(self):
        batch = {"entities": [
            {"id": "e1", "name": "甲虫", "type": "creature", "collection": ["gu"],
             "attrs": {"品阶": "一阶", "等级": "二阶", "宿主": "路人", "身份": "蛊师"}},
        ]}
        errs, warns = self._check(batch, normalize(decl_fixture()))
        self.assertEqual(errs, [])
        self.assertEqual(warns, [])

    def test_errors_and_warnings(self):
        batch = {"entities": [
            {"id": "e1", "name": "甲虫", "type": "creature", "collection": ["nope"]},
            {"id": "e2", "name": "乙虫", "type": "character", "collection": ["gu"], "attrs": {}},
            {"id": "e3", "name": "丙虫", "type": "creature", "collection": ["gu"],
             "attrs": {"品阶": "九阶", "数量": "三", "宿主": "路人", "多写": "x"}},
            {"id": "e4", "name": "丁虫", "type": "creature", "collection": "gu"},
        ]}
        errs, warns = self._check(batch, normalize(decl_fixture()))
        text = "\n".join(errs)
        self.assertIn("未声明的图鉴", text)
        self.assertIn("不在图鉴「蛊虫」允许的来源内", text)
        self.assertIn("枚举里", text)
        self.assertIn("应为数值", text)
        self.assertIn("collection 应为字符串数组", text)
        self.assertTrue(any("缺少图鉴「蛊虫」的必填字段" in w for w in warns), warns)
        self.assertTrue(any("多写" in w for w in warns), warns)
        self.assertFalse(any("身份" in w for w in warns), "通用键不应报未声明")

    def test_tag_without_declaration_is_error(self):
        batch = {"entities": [{"id": "e1", "name": "甲虫", "type": "creature", "collection": ["gu"]}]}
        errs, _ = self._check(batch, None)
        self.assertTrue(any("没有 collections.json 声明" in e for e in errs), errs)


class EndToEndTest(unittest.TestCase):
    def test_merge_validate_build_with_collections(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "book"
            make_book(root)
            proc = run("merge.py", "--book", str(root))
            self.assertEqual(proc.returncode, 0, proc.stderr or proc.stdout)
            atlas = root / "atlas"
            snap = json.loads((atlas / "collections.json").read_text(encoding="utf-8"))
            self.assertEqual([c["id"] for c in snap], ["gu", "skill"])
            self.assertNotIn("rule", snap[0])
            manifest = load_manifest(root)
            self.assertIn("collections", manifest["slices"])
            ents = {e["id"]: e for e in json.loads((atlas / "entities.json").read_text(encoding="utf-8"))}
            self.assertEqual(ents["e_gu_a"]["collection"], ["gu"])
            self.assertEqual(ents["e_gu_a"]["attrs"], {"品阶": "一阶", "宿主": "路人", "数量": 3})
            self.assertEqual(ents["e_gu_b"]["attrs"], {"品阶": "二阶"})
            self.assertEqual(ents["e_gu_b"]["attrs_safe"], {"品阶": "二阶"})
            self.assertEqual(ents["e_assign_c"]["collection"], ["gu"])
            concepts = json.loads((atlas / "concepts.json").read_text(encoding="utf-8"))
            self.assertEqual(concepts[0]["attrs"], {"品阶": "仙品", "来历": "古仙"})
            self.assertEqual(concepts[0]["collection"], ["skill"])

            proc = run("validate.py", "--book", str(root))
            self.assertEqual(proc.returncode, 0, proc.stdout)

            proc = run("catalog.py", "--book", str(root), "--before", "batch-99")
            self.assertIn("本书图鉴", proc.stdout)
            self.assertIn("gu｜蛊虫", proc.stdout)
            self.assertIn("旧键 等级 归一到此键", proc.stdout)

            out = Path(tmp) / "site"
            proc = run("build.py", "--book", str(root), "--out", str(out))
            self.assertEqual(proc.returncode, 0, proc.stderr or proc.stdout)
            html = (out / "index.html").read_text(encoding="utf-8")
            self.assertIn('data-view="collections"', html)
            self.assertIn('id="collections"', html)
            self.assertIn("tpl-collections-page", html)
            self.assertIn("#collections .collection-tabs", html)
            self.assertIn("collections: '图鉴'", html)
            self.assertNotIn("__ATLAS_FEATURE_", html)

            # skill 包是合并后的单文件 viewer.js：功能脚本必须按注入位真正进入产物，
            # 且排在启动代码之前，否则图鉴卷目点了没反应（bug #81）。
            skill_tpl = ROOT / "skills" / "novel-atlas" / "template" / "viewer.html"
            skill_out = Path(tmp) / "site-skill"
            proc = run("build.py", "--book", str(root), "--out", str(skill_out),
                       "--template", str(skill_tpl))
            self.assertEqual(proc.returncode, 0, proc.stderr or proc.stdout)
            skill_html = (skill_out / "index.html").read_text(encoding="utf-8")
            self.assertIn("COLLECTION_KIND_LABEL", skill_html)
            self.assertIn("renderCollections", skill_html)
            self.assertNotIn("__ATLAS_FEATURE__", skill_html)
            self.assertLess(skill_html.index("COLLECTION_KIND_LABEL"),
                            skill_html.index("/* ================= 启动 ================= */"))

            link = Path(tmp) / "link"
            proc = run("build.py", "--book", str(root), "--out", str(link), "--delivery", "link")
            self.assertEqual(proc.returncode, 0, proc.stderr or proc.stdout)
            self.assertTrue((link / "atlas-web" / "collections.js").is_file())
            core = (link / "atlas-web" / "core.js").read_text(encoding="utf-8")
            self.assertIn('"collections"', core)

    def test_validate_reports_missing_request_category(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "book"
            make_book(root)
            proc = run("merge.py", "--book", str(root))
            self.assertEqual(proc.returncode, 0, proc.stderr or proc.stdout)
            # 合并后才补请求文件：validate 仍要拦住缺失的用户类别
            (root / "collections.request.json").write_text(
                json.dumps({"schema": "collections-request/1", "collections": ["蛊虫", "法宝"]},
                           ensure_ascii=False), encoding="utf-8")
            proc = run("validate.py", "--book", str(root))
            self.assertEqual(proc.returncode, 1)
            self.assertIn("图鉴", proc.stdout)
            self.assertIn("法宝", proc.stdout)

    def test_no_declaration_book_is_unchanged(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "book"
            make_book(root, declaration=False, request=False, tags=False)
            proc = run("merge.py", "--book", str(root))
            self.assertEqual(proc.returncode, 0, proc.stderr or proc.stdout)
            self.assertFalse((root / "atlas" / "collections.json").exists())
            self.assertNotIn("collections", load_manifest(root)["slices"])
            data = AtlasStore(root, needs=("entities", "collections")).data
            self.assertNotIn("collections", data)
            self.assertEqual(check_atlas(root), [])

            proc = run("catalog.py", "--book", str(root), "--before", "batch-99")
            self.assertNotIn("本书图鉴", proc.stdout)

            out = Path(tmp) / "link"
            proc = run("build.py", "--book", str(root), "--out", str(out), "--delivery", "link")
            self.assertEqual(proc.returncode, 0, proc.stderr or proc.stdout)
            html = (out / "index.html").read_text(encoding="utf-8")
            self.assertNotIn('data-view="collections"', html)
            self.assertNotIn("__ATLAS_FEATURE_", html)
            self.assertFalse((out / "atlas-web" / "collections.js").exists())
            core = (out / "atlas-web" / "core.js").read_text(encoding="utf-8")
            self.assertNotIn('"collections"', core)

            # 无声明书走 skill 包合并模板时也不能残留注入位或功能脚本
            skill_tpl = ROOT / "skills" / "novel-atlas" / "template" / "viewer.html"
            skill_out = Path(tmp) / "skill-site"
            proc = run("build.py", "--book", str(root), "--out", str(skill_out),
                       "--template", str(skill_tpl))
            self.assertEqual(proc.returncode, 0, proc.stderr or proc.stdout)
            skill_html = (skill_out / "index.html").read_text(encoding="utf-8")
            self.assertNotIn("__ATLAS_FEATURE__", skill_html)
            self.assertNotIn("COLLECTION_KIND_LABEL", skill_html)
            self.assertNotIn('data-view="collections"', skill_html)


if __name__ == "__main__":
    unittest.main()
