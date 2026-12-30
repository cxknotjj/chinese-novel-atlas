#!/usr/bin/env python3
"""回归测试：P0/P1 投影、文本安全、校验与入口修复。

不依赖 pytest：python tests/test_p0_p1_fixes.py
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
import _bootstrap  # noqa: E402,F401

from mentions import check_place_first  # noqa: E402
from chunk import parse_range  # noqa: E402
from novel_atlas.anomaly_rules import build_anomalies  # noqa: E402
from novel_atlas.cutoff import filter_data  # noqa: E402
from validate import Report, validate  # noqa: E402


FIXTURE = ROOT / "output" / "fictional"


def load():
    from novel_atlas.store import ALL_DOMAINS, AtlasStore
    return AtlasStore(FIXTURE, needs=ALL_DOMAINS).data


def test_text_policy():
    data = load()
    e = next(x for x in data["entities"] if x["id"] == "e_linyun")
    e["desc"] = "全书视角：后来飞升成仙，又当了掌门"
    e["attrs"] = {"境界": "飞升"}
    e["attrs_by_ch"] = {"1": {"境界": "练气"}}
    data["entity_briefs"] = [
        {"entity": "e_linyun", "ch": 1, "window": [1, 1], "summary": "此刻：青云门杂役弟子"},
        {"entity": "e_linyun", "ch": 50, "window": [2, 50], "summary": "第 50 章时的简介"},
    ]
    other = next(x for x in data["entities"] if x["id"] != "e_linyun")
    other["desc"] = "全书视角：后来叛出师门"

    out = filter_data(data, 20)
    got = next(x for x in out["entities"] if x["id"] == "e_linyun")
    assert got["desc"] == "此刻：青云门杂役弟子"
    assert got["attrs"] == {"境界": "练气"}
    assert got["_text_safety"]["desc"] == "safe"
    leaked = next(x for x in out["entities"] if x["id"] == other["id"])
    assert leaked["_text_safety"]["desc"] == "unbounded"

    strict = filter_data(data, 20, redact_text="strict")
    leaked = next(x for x in strict["entities"] if x["id"] == other["id"])
    assert leaked["desc"] == "" and leaked["_text_safety"]["desc"] == "hidden"


def test_brief_summary_switches_by_progress():
    data = load()
    e = next(x for x in data["entities"] if x["id"] == "e_linyun")
    e["desc"] = "完整版人物介绍"
    data["entity_briefs"] = [
        {"entity": "e_linyun", "ch": 5, "window": [1, 5], "summary": "第 5 章概要"},
        {"entity": "e_linyun", "ch": 10, "window": [6, 10], "summary": "第 10 章概要"},
        {"entity": "e_linyun", "ch": 15, "window": [11, 15], "summary": "第 15 章概要"},
    ]
    for cutoff, want in ((4, ""), (5, "第 5 章概要"),
                         (9, "第 5 章概要"), (10, "第 10 章概要"),
                         (14, "第 10 章概要"), (15, "第 15 章概要"),
                         (20, "第 15 章概要")):
        got = next(x for x in filter_data(data, cutoff)["entities"] if x["id"] == "e_linyun")
        assert got["desc"] == want, (cutoff, got["desc"])
        assert got["_text_safety"]["desc"] == "safe"


def test_realms_and_ancestors():
    data = load()
    out = filter_data(data, 20)
    visible = {p["id"] for p in out["places"]}
    for p in out["places"]:
        assert not p.get("parent") or p["parent"] in visible, p["id"]
        if p.get("_structure_only"):
            assert not p.get("desc") and not p.get("attrs")
    assert all(r["first_ch"] <= 20 or r.get("_structure_only") for r in out["realms"]), out["realms"]
    for r in out["realms"]:
        if r.get("_structure_only"):
            assert not r.get("desc")
    # 裁剪只重排展示序号；rank 是原文事实，不许被裁剪改写
    vi = out.get("view_index") or {}
    assert sorted(v["order"] for v in vi.values()) == list(range(1, len(out["realms"]) + 1))
    ranks = {r["id"]: r["rank"] for r in data["realms"]}
    assert all(ranks[r["id"]] == r["rank"] for r in out["realms"]), "rank 被裁剪改写了"

    rep = Report()
    validate(out, rep)
    assert not rep.errors, rep.errors


def test_validate_warns_first_ch():
    data = load()
    p = next(x for x in data["places"] if x.get("parent"))
    parent = next(x for x in data["places"] if x["id"] == p["parent"])
    parent["first_ch"] = 999
    data["realms"][1]["first_ch"] = data["realms"][0]["first_ch"]
    rep = Report()
    validate(data, rep)
    msgs = " ".join(m for _, m in rep.warnings)
    assert p["id"] in msgs and "first_ch" in msgs
    assert "同为 first_ch" not in msgs


def test_anomaly_disabled_reason():
    data = load()
    data["meta"]["coverage"]["chapters_done"] = 50
    report = build_anomalies(data)
    assert "样本不足" in report["disabled_reason"], report
    assert "阈值" in report["disabled_reason"] and "沉默" in report["disabled_reason"]
    full = load()
    assert not build_anomalies(full)["disabled_reason"]


def test_chunk_range():
    assert parse_range("ch1-ch50") == (1, 50)
    assert parse_range("ch50-") == (50, 10 ** 9)
    assert parse_range("-ch50") == (1, 50)
    try:
        parse_range("ch50-ch1")
    except SystemExit:
        pass
    else:
        raise AssertionError("倒置章段应被拒绝")


def test_place_fingerprint():
    texts = {1: "某镇是故里", 5: "曾一度雄霸某州数十载"}
    corpus, spans, pos = "", [], 0
    for ch, text in sorted(texts.items()):
        spans.append((ch, pos, pos + len(text)))
        corpus += ("\n" if corpus else "") + text
        pos += len(text) + 1
    data = {"places": [{"id": "p_jingzhou", "name": "某州", "first_ch": 660}]}
    rows = check_place_first(data, corpus, spans)
    assert len(rows) == 1 and rows[0]["text_first_ch"] == 5, rows


def test_project_entry():
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "p50"
        cmd = [sys.executable, str(SCRIPTS / "project.py"),
               "--book", str(FIXTURE), "--cutoff", "20", "--out", str(out)]
        proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")
        assert proc.returncode == 0, proc.stdout + proc.stderr
        # 产物是 atlas 形态的书目录：下游的 build / validate 只认它
        assert (out / "atlas" / "manifest.json").is_file(), proc.stdout
        assert not (out / "data.json").exists(), "默认不该再生成 data.json"
        from novel_atlas.store import ALL_DOMAINS, AtlasStore
        payload = AtlasStore(out, needs=ALL_DOMAINS).data
        assert payload["meta"]["coverage"]["chapters_done"] == 20
        rep = Report()
        validate(payload, rep)
        assert not rep.errors, rep.errors


def main():
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for fn in tests:
        fn()
        print(f"✓ {fn.__name__}")
    print(f"全部 {len(tests)} 项通过")


if __name__ == "__main__":
    main()


class RegressionCases(unittest.TestCase):
    """把本文件的 pytest 风格用例纳入 unittest discover。

    这些函数原来只能在 `python tests/<file>.py` 下跑，CI 的
    `unittest discover` 不会收集模块级函数，等于长期没被执行。
    """

    def test_all_regressions(self):
        cases = [(n, f) for n, f in sorted(globals().items())
                 if n.startswith("test_") and callable(f)]
        self.assertTrue(cases)
        for name, fn in cases:
            with self.subTest(case=name):
                fn()
