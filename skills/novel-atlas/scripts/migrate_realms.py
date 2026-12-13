#!/usr/bin/env python3
# 由 scripts/sync_skills.py 从 scripts/migrate_realms.py 生成，请勿手改。
# -*- coding: utf-8 -*-
"""migrate_realms.py —— 把旧版 realms.json 一次性搬成 v3，不再做兼容读。

    python scripts/migrate_realms.py --book "output/某书" --dry-run
    python scripts/migrate_realms.py --book "output/某书" --family-name "某体系"

迁移只做结构搬运，不做抽取：

- 旧 ``realms[].order`` → 新 ``rank``；``id`` 原样保留（``power_history`` 零断链）
- 旧 ``_excluded`` 等人工键 → ``excluded[]`` 与 ``meta``（整段原文留在 ``meta.notes``）
- 产出三个文件：``realms.overrides.json``（全部 accept，重扫也改不掉迁移结论）
  + ``realms.scan.json``（等价基线，供 diff）+ ``realms.json``（v3 权威）

幂等：已是 v3 就直接退出；重复跑只备份，不叠加。
"""

import argparse
import json
import re
import shutil
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _bootstrap  # noqa: E402,F401
from novel_atlas.book import add_book  # noqa: E402
import realms as R  # noqa: E402

META_KEYS = {
    "_comment": "comment",
    "_book": "book",
    "_chapters_analyzed": "chapters_analyzed",
    "_evidence": "evidence",
}


def excluded_notes(value):
    """旧 ``_excluded`` 记的是「哪些角色/力量没进阶梯」的说明（键是实体 id），
    不是「哪些境界名是噪声」。它整体属于人工说明，进 ``meta.notes``；
    新的 ``excluded[]`` 由扫描器产出，两者语义不同，不能混。
    """
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [f"{k}: {v}" for k, v in value.items()]
    return []


def load_old(path):
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict) or "realms" not in raw:
        raise SystemExit(f"{path} 不是旧版体系文件（缺少 realms 数组）")
    return raw


def classify_excluded(value):
    """兼容旧调用：返回 (排除条目, 说明)。

    旧数据里没有「境界级排除」的概念，所以条目恒为空；说明全部保留。
    """
    return [], excluded_notes(value)


def build_scan(old, family_name):
    realms = old.get("realms") or []
    if not realms:
        raise SystemExit("旧文件里没有 realms 条目，没什么可迁的")

    names = [r.get("name") for r in realms if r.get("name")]
    first_ch = min((r.get("first_ch") for r in realms
                    if isinstance(r.get("first_ch"), int)), default=None)
    kind = "realm"
    kinds = [r.get("kind") for r in realms if r.get("kind")]
    if kinds and all(k == "technique_tier" for k in kinds):
        kind = "technique_tier"

    scan_realms = []
    for r in sorted(realms, key=lambda x: (x.get("order") if isinstance(x.get("order"), int)
                                          else 999, str(x.get("name")))):
        scan_realms.append({
            "family_name": family_name,
            "power_kind": kind,
            "name": r.get("name"),
            "rank": r.get("order") if isinstance(r.get("order"), int) else 1,
            "path": r.get("path"),
            "stages": list(r.get("stages") or []),
            "first_ch": r.get("first_ch"),
            "desc": r.get("desc", ""),
            "aliases": list(r.get("aliases") or []),
            "origin": "migrated",
            "confidence": 1.0,
            "verified": True,
            "conflicts": [],
            "evidence": r.get("evidence") or {},
        })

    excluded, notes = classify_excluded(old.get("_excluded"))
    meta = {"comment": "", "book": "", "chapters_analyzed": 0,
            "notes": list(notes), "evidence": []}
    for k, v in old.items():
        if k in META_KEYS:
            meta[META_KEYS[k]] = v
        elif k.startswith("_note"):
            meta["notes"].append(f"{k[1:]}: {v}")

    return {
        "schema": "realms-scan/1",
        "note": "迁移基线：由旧 realms.json 等价转换，不是重新扫描的结果",
        "chapters": meta.get("chapters_analyzed") or 0,
        "families": [{"name": family_name, "power_kind": kind, "first_ch": first_ch,
                      "desc": "", "verified": True,
                      "evidence": (scan_realms[0]["evidence"] if scan_realms else None)}],
        "realms": scan_realms,
        "excluded": excluded,
        "definitions": [], "stages": [], "edges": [], "candidates": [],
        "warnings": ["迁移结果：rank 沿用旧 order，未做语义订正"],
        "meta": meta,
    }, names


def build_overrides(old, scan, family_name):
    """全部写成 accept：这样重扫时 scan 变了也改不动迁移结论。"""
    rows = []
    for r in scan["realms"]:
        rows.append({"name": r["name"], "action": "accept",
                     "id": None, "family": family_name, "rank": r["rank"],
                     "stages": r["stages"], "verified": True,
                     "origin": "migrated"})
    # 旧 id 从原文件取回（scan 里没放 id，合成时才分配）
    old_id = {r.get("name"): r.get("id") for r in (old.get("realms") or [])}
    for row in rows:
        row["id"] = old_id.get(row["name"])
    return {
        "schema": R.OVERRIDES_SCHEMA,
        "families": [{"name": family_name, "power_kind": scan["families"][0]["power_kind"],
                      "action": "accept", "verified": True}],
        "realms": rows,
        "excluded": [],
        "power_history": old.get("power_history") or {},
    }


def backup(path, stamp):
    target = path.parent / R.BACKUP_FILE
    if not target.exists():
        shutil.copy2(path, target)
        return target
    target = path.parent / f"realms.v1.{stamp}.json"
    shutil.copy2(path, target)
    return target


def build_parser():
    """只建 parser，不解析参数；供 MCP / JSON Schema 反射使用。"""
    ap = argparse.ArgumentParser(description="旧版 realms.json → v3（只搬结构，不重扫）")
    add_book(ap, "书目录（含旧版 realms.json）")
    ap.add_argument("--family-name", default="默认",
                    help="旧文件没有体系信息，先并成一个可比域；名字可在这里指定")
    ap.add_argument("--dry-run", action="store_true", help="只打印映射，不写文件")
    ap.add_argument("--json", action="store_true", help="输出机器可读结果")
    return ap


def main():
    ap = build_parser()
    args = ap.parse_args()

    book = Path(args.book)
    if not book.is_absolute():
        book = Path.cwd() / book
    if not book.is_dir():
        raise SystemExit(f"书目录不存在：{book}")
    spec = book / R.REALMS_FILE
    if not spec.is_file():
        raise SystemExit(f"找不到 {spec}\n  这本书可能没有境界体系，不需要迁移")

    old = load_old(spec)
    version = old.get("schema_version")
    if version == R.SCHEMA_VERSION:
        if args.json:
            print(json.dumps({"book": str(book), "state": "already_v3"}, ensure_ascii=False))
        else:
            print(f"已是 v3，无需迁移：{spec}")
        return 0
    if version not in (None,) and version != R.SCHEMA_VERSION:
        raise SystemExit(f"不认识的 schema_version={version}，请确认文件来源")

    stamp = datetime.now().strftime("%Y%m%d%H%M%S")
    scan, names = build_scan(old, args.family_name)
    ov = build_overrides(old, scan, args.family_name)
    out = R.synthesize(scan, ov)

    rows = [(r["rank"], r.get("id"), r["family"], r["name"]) for r in out["realms"]]
    if args.dry_run:
        print(f"将要迁移 {len(out['realms'])} 级 → v3（dry-run，未写文件）")
        print(f"{'rank':>4}  {'id':<10} {'family':<8} name")
        for rank, rid, fam, name in rows:
            print(f"{rank:>4}  {str(rid):<10} {fam:<8} {name}")
        print(f"\npower_history 实体数：{len(out['power_history'])}")
        if out["excluded"]:
            print(f"excluded：{len(out['excluded'])} 条（"
                  + "、".join(e["name"] for e in out["excluded"][:8]) + "）")
        return 0

    bk = backup(spec, stamp)
    (book / R.SCAN_FILE).write_text(
        json.dumps(scan, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (book / R.OVERRIDES_FILE).write_text(
        json.dumps(ov, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    spec.write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    if args.json:
        print(json.dumps({"book": str(book), "state": "migrated",
                          "realms": len(out["realms"]), "families": len(out["families"]),
                          "backup": str(bk),
                          "power_history": len(out["power_history"])},
                         ensure_ascii=False))
        return 0
    print(f"迁移完成  {spec}（{len(out['families'])} 个可比域 · {len(out['realms'])} 级）")
    print(f"备份      {bk}")
    print(f"扫描基线  {book / R.SCAN_FILE}")
    print(f"人工层    {book / R.OVERRIDES_FILE}（全部 accept，重扫不会改掉迁移结论）")
    if out["power_history"]:
        print(f"战力时间线 {len(out['power_history'])} 个实体，原样保留")
    if out["excluded"]:
        print(f"旧 _excluded → excluded {len(out['excluded'])} 条："
              + "、".join(e["name"] for e in out["excluded"]))
    print("\n下一步：")
    print(f'  python "<SKILL_DIR>/scripts/realms.py" --book "{book}" check realms.json')
    print(f'  python "<SKILL_DIR>/scripts/merge.py" --book "{book}"')
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
