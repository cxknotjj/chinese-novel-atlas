#!/usr/bin/env python3
"""回归测试：merge/lint/battles/realms/evergreen/构建等第二轮修复。

python tests/test_round2_fixes.py
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))
import _bootstrap  # noqa: E402,F401

from validate import Report, validate  # noqa: E402
from novel_atlas.merge.entities import merge_entities  # noqa: E402
from novel_atlas.foreshadow_rules import expected_status  # noqa: E402
from novel_atlas.reader.anomalies import build_anomalies  # noqa: E402
from lint_batch import check as lint_check  # noqa: E402


def test_alias_alias_and_names_in_aliases():
    batches = [("b1", {"entities": [
        {"id": "e_lv", "name": "绿袍神秘人", "type": "character", "group": "正派",
         "aliases": ["神秘人"], "first_ch": 8, "desc": "较短"},
        {"id": "e_tie", "name": "铁奴", "type": "character", "group": "正派",
         "aliases": ["神秘人"], "first_ch": 5, "desc": "更详细的描述"},
    ], "relations": [], "chapters": []})]
    ents, id_map, log = merge_entities(batches)
    assert len(ents) == 1, ents
    assert {e["id"] for e in ents} == {"e_tie"}, ents  # first_ch 更早者胜出
    assert "绿袍神秘人" in ents[0]["aliases"]
    assert "神秘人" in ents[0]["aliases"]
    assert id_map["e_lv"] == "e_tie"
    assert log["summary"]["alias_merges"] >= 1


def test_canonical_frequency_and_overrides():
    batches = [("b1", {"entities": [
        {"id": "e_a", "name": "甲", "type": "character", "aliases": ["神秘人"],
         "first_ch": 8, "group": "A"},
        {"id": "e_b", "name": "乙", "type": "character", "aliases": ["神秘人"],
         "first_ch": 5, "group": "A"},
    ], "relations": [{"s": "e_a", "t": "e_x", "type": "alliance", "weight": 0.5}],
        "chapters": []})]
    ents, _, _ = merge_entities(batches)
    assert ents[0]["id"] == "e_a"  # 关系命中数更高
    ents, _, _ = merge_entities(batches, {"canonical": {"e_b": "e_b"}})
    assert ents[0]["id"] == "e_b"
    ents, _, _ = merge_entities(batches, {"split": {"e_a": ["e_b"]}})
    assert len(ents) == 2


def test_progress_written():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "out").mkdir()
        (root / "chapters").mkdir()
        (root / "chunk-meta.json").write_text(json.dumps({
            "source": "book.txt",
            "chapters": [{"ch": i, "words": 500} for i in range(1, 21)],
            "chapters_found": 20, "total_chars": 10000,
        }), encoding="utf-8")
        (root / "out" / "batch-01.json").write_text(json.dumps({
            "entities": [], "chapters": [{"ch": 1, "summary": "x", "words": 500}]}
        ), encoding="utf-8")
        subprocess.run([sys.executable, str(SCRIPTS / "merge.py"), "--book", str(root)],
                       capture_output=True, text=True, encoding="utf-8", check=True)
        rows = json.loads((root / "progress.json").read_text(encoding="utf-8"))
        assert any(r["batch"] == "batch-01" and r["status"] == "done" for r in rows)
        assert any(r["status"] == "pending" for r in rows)


def test_lint_batch():
    errors, warnings = lint_check({
        "entities": [{"id": "e_chufangguan shi", "name": "厨房管事", "type": "faction"}],
        "chapters": [
            {"ch": 2, "words": 1, "summary": "x" * 81, "hook": "y" * 31,
             "tension": 2, "new_entities": ["e_missing"]},
            {"ch": 99, "words": 500, "summary": "", "hook": ""},
        ],
        "relations": [],
    }, {"chapters": [{"ch": 2, "words": 1000}]}, None)
    text = " ".join(errors)
    assert "^[a-z0-9_]+$" in text and "type 越界" in text
    assert "不在 chunk-meta" in text and "差异 >5%" in text
    assert "新" in text or "e_missing" in text


def test_battles_character_only_and_gap_null():
    data = {"meta": {"chapters": 100, "coverage": {"chapters_done": 100}},
            "entities": [
                {"id": "e_a", "type": "character", "name": "甲", "aliases": [],
                 "power_history": [{"ch": 1, "realm": "r1"}]},
                {"id": "e_b", "type": "org", "name": "乙", "aliases": []},
                {"id": "e_c", "type": "character", "name": "丙", "aliases": []},
            ],
            "chapters": [{"ch": 5, "summary": "", "battles": [
                {"a": "e_a", "b": "e_b", "gap": 5},
                {"a": "e_a", "b": "e_c", "gap": 5},
            ]}], "foreshadows": [], "realms": [{"id": "r1", "name": "一", "order": 1}],
            "places": [], "concepts": [], "relations": [], "volumes": []}
    rep = Report()
    validate(data, rep)
    assert any("character" in m for _, m in rep.errors)
    report = build_anomalies(data)
    assert not [a for a in report["anomalies"] if a.get("kind") == "battle_gap"]


def test_realms_check_without_data():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        spec = root / "realms.json"
        spec.write_text(json.dumps({"realms": [
            {"id": "r1", "name": "一", "order": 1, "stages": ["初"]},
            {"id": "r2", "name": "二", "order": 2, "stages": []},
        ]}), encoding="utf-8")
        proc = subprocess.run([sys.executable, str(SCRIPTS / "realms.py"),
                               "--book", str(root), "check", str(spec)],
                              capture_output=True, text=True, encoding="utf-8")
        assert proc.returncode == 0, proc.stdout + proc.stderr
        assert "只校验体系文件" in proc.stdout


def test_evergreen_and_words_check():
    assert expected_status({"status": "planted", "plant_ch": 1,
                            "evergreen": True}, 200, 50) == "planted"
    data = {"meta": {"chapters": 100, "coverage": {"chapters_done": 2}},
            "chapters": [{"ch": 1, "words": 100}, {"ch": 2, "words": 100}],
            "entities": [], "relations": [], "foreshadows": [], "places": [],
            "concepts": [], "realms": [], "volumes": []}
    rep = Report()
    validate(data, rep, chunk_meta={"chapters": [{"ch": 1, "words": 300}]})
    assert any("words" in m for _, m in rep.warnings)


def main():
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for fn in tests:
        fn()
        print(f"✓ {fn.__name__}")
    print(f"全部 {len(tests)} 项通过")


if __name__ == "__main__":
    main()
