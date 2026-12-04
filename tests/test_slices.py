"""atlas 切片写入与按域读取的阶段 1 测试。

迁移期 data.json 仍是权威：这里验证 merge 的写入侧能生成一致的 atlas/，
以及 agent 侧只读需要的域，不把整份档案拖进上下文。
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
from novel_atlas.store import (  # noqa: E402
    SCHEMA_VERSION, AtlasStore, check_atlas, load_atlas, load_manifest, read_slice, write_atlas,
)


def run(script, *args):
    return subprocess.run([sys.executable, str(SCRIPTS / script), *args],
                          capture_output=True, text=True, encoding="utf-8")


def sample_data():
    return {
        "meta": {"title": "示例书", "author": "作者", "genre": "仙侠",
                 "platform": "", "status": "完结", "chapters": 3, "chars": 3000,
                 "schema_version": "2.0", "coverage": {"chapters_done": 3},
                 "source": "示例", "created": "2026-12-04"},
        "volumes": [],
        "chapters": [{"ch": 1, "title": "第一章", "words": 1000, "summary": "起点"}],
        "entities": [{"id": "e_a", "name": "甲", "type": "character",
                      "first_ch": 1, "attrs": {}, "desc": "主角"}],
        "relations": [{"s": "e_a", "t": "e_b", "type": "social", "first_ch": 1,
                       "evidence": [{"coordinate": "ch01:p1", "quote": "原文"}]}],
        "places": [{"id": "p_a", "name": "甲地", "level": 3, "branch": "continent",
                    "parent": None, "first_ch": 1}],
        "concepts": [],
        "foreshadows": [{"id": "f_a", "content": "线索", "plant_ch": 1}],
        "realms": [{"id": "r_01", "name": "练气", "order": 1, "stages": []}],
        "knowledge": [],
        "spatial_relations": [],
        "map_layout": None,
    }


class AtlasStoreTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.book = Path(self.tmp.name) / "book"
        self.book.mkdir()
        self.data = sample_data()
        (self.book / "data.json").write_text(
            json.dumps(self.data, ensure_ascii=False), encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def test_write_creates_all_slices_and_manifest(self):
        target = write_atlas(self.book, self.data)
        self.assertTrue((target / "manifest.json").is_file())
        manifest = load_manifest(self.book)
        self.assertEqual(manifest["schema_version"], SCHEMA_VERSION)
        for name in ("entities", "relations", "chapters", "foreshadows", "spatial"):
            self.assertTrue((target / f"{name}.json").is_file(), name)
        self.assertEqual(check_atlas(self.book, self.data), [])

    def test_read_slice_returns_original_value(self):
        write_atlas(self.book, self.data)
        self.assertEqual(read_slice(self.book, "entities"), self.data["entities"])
        self.assertEqual(read_slice(self.book, "spatial"), {
            "spatial_relations": [], "map_layout": None})

    def test_load_atlas_only_loads_declared_domains(self):
        write_atlas(self.book, self.data)
        data = load_atlas(self.book, needs=("entities", "relations"))
        self.assertEqual(set(data), {"entities", "relations"})

    def test_store_declares_needs(self):
        write_atlas(self.book, self.data)
        store = AtlasStore(self.book, needs=("entities",))
        self.assertEqual(set(store.data), {"entities"})
        self.assertEqual(len(store.data["entities"]), 1)

    def test_store_falls_back_to_legacy_data_file(self):
        legacy = Path(self.tmp.name) / "legacy"
        legacy.mkdir()
        (legacy / "data.json").write_text(
            json.dumps(self.data, ensure_ascii=False), encoding="utf-8")
        store = AtlasStore(legacy, needs=("entities", "chapters"))
        self.assertEqual(set(store.data), {"entities", "chapters"})
        self.assertEqual(store.data["entities"][0]["id"], "e_a")

    def test_tampered_slice_is_detected(self):
        write_atlas(self.book, self.data)
        p = self.book / "atlas" / "entities.json"
        p.write_text("[]", encoding="utf-8")
        errors = check_atlas(self.book, self.data)
        self.assertTrue(any("entities" in e for e in errors), errors)

    def test_atomic_rewrite_leaves_no_temp_dirs(self):
        write_atlas(self.book, self.data)
        write_atlas(self.book, self.data)
        leftovers = [p.name for p in self.book.iterdir()
                     if p.is_dir() and ("atlas.tmp" in p.name or "atlas.old" in p.name)]
        self.assertEqual(leftovers, [])


class SlicesCliTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.book = Path(self.tmp.name) / "book"
        self.book.mkdir()
        (self.book / "data.json").write_text(
            json.dumps(sample_data(), ensure_ascii=False), encoding="utf-8")
        write_atlas(self.book, sample_data())

    def tearDown(self):
        self.tmp.cleanup()

    def test_list_and_check_succeed(self):
        for args in (("list", "--json"), ("check", "--json")):
            proc = run("slices.py", "--book", str(self.book), *args)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            doc = json.loads(proc.stdout)
            self.assertTrue(doc["ok"], doc)

    def test_migrate_converts_and_removes_legacy(self):
        legacy = Path(self.tmp.name) / "legacy"
        legacy.mkdir()
        (legacy / "data.json").write_text(
            json.dumps(sample_data(), ensure_ascii=False), encoding="utf-8")
        proc = run("slices.py", "--book", str(legacy), "migrate")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertFalse((legacy / "data.json").exists())
        self.assertTrue((legacy / "atlas" / "manifest.json").is_file())
        self.assertIn("已删除", proc.stdout)

    def test_migrate_keep_legacy(self):
        legacy = Path(self.tmp.name) / "legacy2"
        legacy.mkdir()
        (legacy / "data.json").write_text(
            json.dumps(sample_data(), ensure_ascii=False), encoding="utf-8")
        proc = run("slices.py", "--book", str(legacy), "migrate", "--keep-legacy")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertTrue((legacy / "data.json").exists())
        self.assertIn("保留", proc.stdout)

    def test_read_filters_fields_and_limit(self):
        proc = run("slices.py", "--book", str(self.book), "read", "entities",
                   "--fields", "id,name", "--limit", "1", "--json")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        doc = json.loads(proc.stdout)
        self.assertEqual(doc["shown"], 1)
        self.assertEqual(set(doc["items"][0]), {"id", "name"})


if __name__ == "__main__":
    unittest.main()
