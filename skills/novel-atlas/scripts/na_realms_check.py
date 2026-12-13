# 由 scripts/sync_skills.py 从 scripts/novel_atlas/realms/check.py 生成，请勿手改。
"""境界校验：读 atlas 档案，检查族/首现/时间线。"""

import json
import re
from pathlib import Path

from ..book import emit_json
from ..diagnostics import LEVEL_ERROR, LEVEL_WARNING, Report
from ..store import AtlasStore, manifest_path
from .frames import QUOTE_RE, SCHEMA_VERSION
from .scan import load_chapters


def chapters_text(book):
    root = Path(book)
    if not (root / "chapters").is_dir():
        return None
    return "\n".join(text for _, text in load_chapters(root))


def check(book, spec_path, as_json=False):
    """分级体检：error 只留「下游会崩」，语义问题一律 warning。"""
    spec_path = Path(spec_path)
    if not spec_path.is_file():
        msg = (f"找不到体系文件：{spec_path}\n"
               "  这本书可能没有境界体系（都市 / 悬疑 / 短篇常见）；"
               "先跑 realms.py --book <书目录> write。")
        if as_json:
            emit_json("realms check", book, 1, spec=str(spec_path), realms=0,
                      checked_data=False, errors=[msg], warnings=[])
            return 1
        raise SystemExit(msg)

    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    if spec.get("schema_version") != SCHEMA_VERSION:
        msg = (f"{spec_path} 是旧格式（schema_version={spec.get('schema_version')}）\n"
               "  v3 不再读旧结构，先跑迁移：\n"
               f"  python \"<SKILL_DIR>/scripts/migrate_realms.py\" --book \"{book}\"")
        if as_json:
            emit_json("realms check", book, 1, spec=str(spec_path), realms=0,
                      checked_data=False, errors=[msg], warnings=[])
            return 1
        raise SystemExit(msg)

    report = Report()
    families = spec.get("families") or []
    realms = spec.get("realms") or []
    fam_ids = [f.get("id") for f in families]
    if len(fam_ids) != len(set(fam_ids)) or not all(fam_ids):
        report.err("family.id", "families[].id 有重复或缺失")
    fam_set = set(fam_ids)

    ids, seen_name, seen_pos = set(), set(), {}
    for r in realms:
        rid = r.get("id")
        if not rid:
            report.err("realm.id.missing", data={"name": r.get("name")})
            continue
        if rid in ids:
            report.err("realm.id.dup", data={"realm": rid})
        ids.add(rid)
        if r.get("family") not in fam_set:
            report.err("realm.family.dangling",
                       data={"realm": rid, "family": r.get("family")})
        key = (r.get("family"), r.get("path") or "", r.get("rank"))
        if key in seen_pos:
            report.err("realm.rank.dup", f"{key} 已被 {seen_pos[key]} 占用",
                       data={"realm": rid})
        seen_pos.setdefault(key, rid)
        nm = (r.get("family"), r.get("name"))
        if nm in seen_name:
            report.err("realm.name.dup", f"同族同名：{r.get('name')}",
                       data={"realm": rid})
        seen_name.add(nm)
        if not isinstance(r.get("rank"), int):
            report.err("realm.rank.invalid", f"rank 必须是整数：{r.get('rank')!r}",
                       data={"realm": rid})
        ev = r.get("evidence") or {}
        c = (ev.get("coordinate") or "") if isinstance(ev, dict) else str(ev or "")
        if c and not QUOTE_RE.match(c):
            report.err("evidence.coordinate",
                       data={"realm": rid, "coordinate": c,
                             "expected": "chN 或 chN:pM"})
        for cf in r.get("conflicts") or []:
            report.warn("conflict.open", f"与 {cf.get('with')} 的证据冲突未解",
                        data={"realm": rid})

    # 引文必须真的能在原文搜到 —— 这是「错误可反驳」的地基
    text = chapters_text(book)
    if text is not None:
        compact = re.sub(r"\s+", "", text)
        for r in realms:
            ev = r.get("evidence") or {}
            q = (ev.get("quote") or "").strip() if isinstance(ev, dict) else ""
            if q and re.sub(r"\s+", "", q)[:40] not in compact:
                report.err("evidence.not_found",
                           data={"realm": r.get("id"), "name": r.get("name"),
                                 "quote": q[:40],
                                 "expected": "引文可在原文检索到", "actual": "未命中"})
            if r.get("name") and r["name"] not in text:
                report.warn("realm.name.absent", f"名字未在原文出现：{r['name']}",
                            data={"realm": r.get("id")})

    # power_history：引用存在、小阶段匹配、章号不回退、同族跌境。
    # 有 atlas 时以数据里的时间线为准（那才是下游真正会读到的）；否则退回
    # realms.json 里那份（迁移完、还没 merge 的中间态）。
    idx = {r["id"]: r for r in realms if r.get("id")}
    checked_data = manifest_path(book).is_file()
    if checked_data:
        entities = AtlasStore(book, needs=("entities",)).data.get("entities") or []
        timelines = {e["id"]: (e.get("power_history") or []) for e in entities}
    else:
        timelines = spec.get("power_history") or {}
    for eid, timeline in timelines.items():
        prev = None
        for p in timeline or []:
            rid = p.get("realm")
            r = idx.get(rid)
            if r is None:
                report.err("power_history.realm", f"境界 {rid} 不在体系中",
                           data={"entity": eid})
                continue
            st = r.get("stages") or []
            if p.get("stage") and st and p["stage"] not in st:
                report.err("power_history.stage", f"小阶段 {p['stage']} 不属于 {rid}",
                           data={"entity": eid})
            if not r.get("verified"):
                report.warn("power_history.provisional", f"引用了未核实的境界 {rid}",
                            data={"entity": eid})
            if prev is not None:
                a = idx.get(prev.get("realm"))
                if isinstance(p.get("ch"), int) and isinstance(prev.get("ch"), int) \
                        and p["ch"] < prev["ch"]:
                    report.err("power_history.order",
                               f"ch{p['ch']} 章号回退（上一条是 ch{prev['ch']}）",
                               data={"entity": eid})
                # 同章的多条（换了境界或小阶段）没有先后，不比高低
                if a and p["ch"] != prev.get("ch") and r.get("family") == a.get("family") \
                        and r.get("rank", 0) < a.get("rank", 0):
                    report.warn("power_history.regress",
                                f"由 {a['name']} 降到 {r['name']}（跌境？）",
                                data={"entity": eid})
            prev = p

    pending = sum(1 for r in realms if not r.get("verified"))
    info = {"realms": len(realms), "families": len(families),
            "excluded": len(spec.get("excluded") or []),
            "pending": pending,
            "conflicts": sum(len(r.get("conflicts") or []) for r in realms)}
    errs = report.dicts(LEVEL_ERROR)
    warns = report.dicts(LEVEL_WARNING)
    code = 0 if not errs else 1

    if as_json:
        emit_json("realms check", book, code, spec=str(spec_path),
                  checked_data=checked_data, errors=errs, warnings=warns, **info)
        return code
    print(f"校验体系 {spec_path}：{info['families']} 个可比域 · {info['realms']} 级"
          f" · {pending} 条待确认 · {info['conflicts']} 条冲突"
          + ("" if checked_data else "（书目录里还没有 atlas/，只校验体系文件）"))
    if errs:
        print(f"\n错误（{len(errs)} 条，会阻塞 build）：")
        for e in errs[:20]:
            print("  ✗ " + json.dumps(e, ensure_ascii=False))
    if warns:
        print(f"\n警告（{len(warns)} 条，不阻塞）：")
        for w in warns[:10]:
            print("  ! " + json.dumps(w, ensure_ascii=False))
    if not errs and not warns:
        print("无问题")
    return code
