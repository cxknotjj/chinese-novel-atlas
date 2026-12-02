#!/usr/bin/env python3
"""build_gold_atlas.py — 把 gold set 当成一本正常的书，走 merge 之后的流程出 index.html。

gold set 本身只是「标注」，字段比 `data.json` 少：没有 id、没有简介、关系没有
证据、章节没有摘要。要让它进 atlas 视图，必须补齐这些**结构字段**——但补的只能
是结构，不能编内容：

- `desc` 缺失时写「首现第 N 章」这种元信息，不写剧情；gold 有 note 就用 note。
- 关系证据、伏笔证据从章节原文里**逐字摘**一段（含两端名字/关键词），
  找不到就留空让校验报出来，而不是编一句原文。
- `tension` 统一 0.5、`hook_type` 统一「无」：gold 没有节奏标注，这些是占位，
  在 `meta.note` 里写明，避免把占位值当成真实指标去读。
- gold 关系里出现、实体表却没有的名字，补一个 org 存根并在备注里标「待补」——
  这是 gold 自身的缺口，摊开比悄悄丢掉好。

补完先跑 `validate.py`，再 `build.py --skip-validate`（结构占位必然带警告，
但错误必须先清零）。

用法：
    python eval/build_gold_atlas.py \\
        --gold eval/gold/凡人修仙传-1-200.json \\
        --chapters output/凡人修仙传/chapters \\
        --work .tmp/gold-book/凡人修仙传 \\
        --out eval/gold/atlas/index.html
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import _bootstrap  # noqa: E402,F401
from novel_atlas.foreshadow_rules import expected_status, threshold  # noqa: E402

REL_LABELS = {
    "kinship": "血亲", "marriage": "婚姻", "romance": "情感", "service": "从属",
    "mentorship": "师承", "alliance": "同盟", "conflict": "敌对", "social": "交游",
}
GROUPS = {"character": "人物", "org": "势力", "item": "器物", "creature": "异兽"}


def read_chapters(path: Path, limit: int):
    """{ch: [段落]}；段落按非空行计，与证据坐标 pM 口径一致。"""
    out = {}
    for f in sorted(path.glob("ch-*.txt")):
        m = re.match(r"ch-(\d+)", f.name)
        if not m:
            continue
        n = int(m.group(1))
        if n > limit:
            continue
        lines = [ln.strip().lstrip("\u3000") for ln in
                 f.read_text(encoding="utf-8", errors="replace").splitlines()]
        out[n] = [ln for ln in lines if ln]
    return out


def surface(item):
    """一个条目在正文里可能出现的写法：正名 + 别名，长的优先。"""
    names = ([item.get("name")] + list(item.get("surface") or [])
             + list(item.get("aliases") or []))
    return sorted({n for n in names if n}, key=len, reverse=True)


def quote_for_pair(chapters, start, left, right, limit=200):
    """从 start 章往后找「两端同段」的原文；找不到再退到「含任一端」。

    关系的 first_ch 常取两端首现章的较大者，但两人真正同章往往更晚
    （黄枫谷与七大仙派第 147 章才同句），所以不能只在 first_ch 附近找。
    """
    left, right = list(left), list(right)
    for ch in sorted(c for c in chapters if start <= c <= limit):
        for i, para in enumerate(chapters[ch]):
            if any(w in para for w in left) and any(w in para for w in right):
                return {"coordinate": f"ch{ch}:p{i + 1}", "quote": para.strip()[:120]}
    for ch in sorted(c for c in chapters if start <= c <= limit):
        for i, para in enumerate(chapters[ch]):
            if any(w in para for w in left + right):
                return {"coordinate": f"ch{ch}:p{i + 1}", "quote": para.strip()[:120]}
    return None


def find_quote(chapters, ch, needles, limit=200, span=6):
    """在第 ch 章找一段同时含 needles（尽量都含）的原文，返回证据或 None。"""
    order = [ch] if span <= 0 else [ch] + [c for c in range(max(1, ch - 2), min(limit, ch + span) + 1) if c != ch]
    for c in order:
        paras = chapters.get(c) or []
        best = None
        for i, p in enumerate(paras):
            hit = sum(1 for group in needles if any(n in p for n in group))
            if hit == len(needles):
                best = (i, p)
                break
            if hit and best is None:
                best = (i, p)
        if best:
            quote = best[1].strip()[:120]
            return {"coordinate": f"ch{c}:p{best[0] + 1}", "quote": quote}, c
    return None, None


def build(gold_doc, chapters, source_note):
    limit = (gold_doc.get("range") or [1, 200])[-1]
    entities = sorted(gold_doc.get("entities") or [],
                      key=lambda e: (e.get("first_ch") or 0, e.get("name") or ""))
    places = sorted(gold_doc.get("places") or [],
                    key=lambda p: (p.get("first_ch") or 0, p.get("name") or ""))

    id_of = {}
    out_entities, out_places = [], []
    for i, e in enumerate(entities, 1):
        eid = f"e_{i:03d}"
        id_of[e["name"]] = eid
        first = e.get("first_ch")
        out_entities.append({
            "id": eid,
            "name": e["name"],
            "type": e.get("type") if e.get("type") in GROUPS else "character",
            "group": GROUPS.get(e.get("type"), "人物"),
            "parent": None,
            "aliases": list(e.get("aliases") or []),
            "desc": (e.get("note") or f"gold 标注条目，首现第 {first} 章。")[:100],
            "desc_safe": (e.get("note") or f"gold 标注条目，首现第 {first} 章。")[:100],
            "first_ch": first or 1,
            "last_ch": None,
            "attrs": {},
            "attrs_safe": {},
            "power_history": [],
        })
    for i, p in enumerate(places, 1):
        pid = f"p_{i:03d}"
        id_of[p["name"]] = pid
        first = p.get("first_ch")
        out_places.append({
            "id": pid,
            "name": p["name"],
            "parent": None,
            "desc": (p.get("note") or f"gold 标注地点，首现第 {first} 章。")[:100],
            "desc_safe": (p.get("note") or f"gold 标注地点，首现第 {first} 章。")[:100],
            "first_ch": first or 1,
            "attrs": {},
            "attrs_safe": {},
            "level": None,
            "branch": None,
            "virtual": False,
        })

    # gold 关系里出现、实体/地点表却没有的名字：补存根，别静默丢边
    stubs = {}
    for r in gold_doc.get("relations") or []:
        for name in (r["s"], r["t"]):
            if name not in id_of:
                stubs[name] = True
    for i, name in enumerate(sorted(stubs), 1):
        eid = f"e_9{i:02d}"
        id_of[name] = eid
        first = min([r.get("first_ch") for r in gold_doc.get("relations") or []
                     if name in (r["s"], r["t"]) and r.get("first_ch")] or [limit])
        out_entities.append({
            "id": eid, "name": name, "type": "org", "group": "势力", "parent": None,
            "aliases": [], "desc": "gold 关系里出现、实体表未收录（待补标注）。",
            "first_ch": first or 1, "last_ch": None, "attrs": {}, "power_history": [],
        })

    rels, dropped = [], []
    for r in gold_doc.get("relations") or []:
        s, t = id_of[r["s"]], id_of[r["t"]]
        first = r.get("first_ch")
        if not first:
            first = max(next((e["first_ch"] for e in out_entities if e["id"] == s), 1),
                        next((e["first_ch"] for e in out_entities if e["id"] == t), 1))
        ev = quote_for_pair(chapters, int(first), surface({"name": r["s"]}),
                            surface({"name": r["t"]}), limit)
        if not ev:
            dropped.append(f'{r["s"]} —{r["type"]}→ {r["t"]}（原文找不到端点）')
            continue
        rel = {"s": s, "t": t, "type": r.get("type"),
               "label": REL_LABELS.get(r.get("type"), ""), "weight": 0.8,
               "first_ch": int(first)}
        if ev:
            rel["evidence"] = [ev]
        if r.get("note"):
            rel["note"] = r["note"]
        rels.append(rel)

    live = max(chapters) if chapters else limit
    thr = threshold(live, limit)
    fores = []
    for i, f in enumerate(gold_doc.get("foreshadows") or [], 1):
        plant = f.get("plant_ch") or 1
        payoff = f.get("payoff_ch")
        item = {
            "id": f"f_{i:03d}",
            "content": (f.get("content") or "")[:50],
            "plant_ch": plant,
            "payoff_ch": payoff,
            "last_mention_ch": payoff or plant,
            "status": None,
            "thread": "gold 标注",
            "importance": 0.6,
            "note": "gold " + f.get("id", "") + ("｜关键词 " + "、".join(f.get("keys") or [])
                                                 if f.get("keys") else ""),
            "keywords": list(f.get("keys") or []),
        }
        item["status"] = expected_status(item, live, thr)
        ev, _ = find_quote(chapters, plant, [set(f.get("keys") or [])] or
                           [surface({"name": "x"})], limit, span=0)
        if ev:
            item["plant_evidence"] = ev
        if payoff:
            ev2, _ = find_quote(chapters, payoff, [set(f.get("keys") or [])], limit, span=0)
            if ev2:
                item["payoff_evidence"] = ev2
        fores.append(item)

    realms = []
    for i, r in enumerate(sorted(gold_doc.get("realms") or [],
                                key=lambda x: x.get("order") or 0), 1):
        realms.append({"id": f"r_{i:02d}", "name": r["name"], "order": i,
                       "stages": [], "first_ch": r.get("first_ch") or 1,
                       "desc": (r.get("note") or
                                f"gold 标注境界，首现第 {r.get('first_ch') or '?'} 章。")[:100]})

    chapters_out = []
    for ch in sorted(chapters):
        paras = chapters[ch]
        text = "".join(paras)
        chapters_out.append({
            "ch": ch,
            "title": next((g["title"] for g in gold_doc.get("chapters") or []
                           if g.get("ch") == ch), f"第{ch}章"),
            "words": len(re.sub(r"\s", "", text)),
            "volume": "v1",
            "summary": (paras[0][:60] if paras else ""),
            "hook": "",
            "hook_type": "无",
            "emotion": "平",
            "tension": 0.5,
            "new_entities": [],
            "new_foreshadows": [],
        })

    chars = sum(len(re.sub(r"\s", "", "".join(chapters[c]))) for c in chapters)
    data = {
        "meta": {
            "schema_version": "2.0",
            "title": gold_doc.get("book") or "gold set",
            "author": gold_doc.get("author") or "",
            "genre": "仙侠",
            "status": "完结",
            "source_file": Path(gold_doc.get("source") or "").name,
            "chars": chars,
            "chapters": len(chapters),
            "analyzed_at": (gold_doc.get("created") or
                            datetime.now(timezone.utc).strftime("%Y-%m-%d")) + "T00:00:00Z",
            "model": "gold",
            "cost_cny": 0,
            "elapsed_sec": 0,
            "coverage": {"chapters_done": len(chapters), "chapters_skipped": 0},
            "note": source_note,
        },
        "volumes": [{"id": "v1", "name": f"第 1–{len(chapters)} 章",
                     "ch_start": 1, "ch_end": len(chapters),
                     "summary": "gold 标注范围（未分卷）"}],
        "realms": realms,
        "entities": out_entities,
        "places": out_places,
        "relations": rels,
        "chapters": chapters_out,
        "foreshadows": fores,
        "knowledge": [],
        "concepts": [],
        "spatial_relations": [],
    }
    data["_dropped_relations"] = dropped
    return data


def main(argv=None):
    ap = argparse.ArgumentParser(description="把 gold set 转成 data.json 并出 index.html")
    ap.add_argument("--gold", required=True, metavar="FILE")
    ap.add_argument("--chapters", required=True, metavar="DIR", help="原书 chapters/")
    ap.add_argument("--work", required=True, metavar="DIR", help="临时书目录（放 data.json + chapters/）")
    ap.add_argument("--out", required=True, metavar="FILE", help="index.html 输出路径")
    ap.add_argument("--skip-build", action="store_true", help="只生成 data.json，不跑 build")
    args = ap.parse_args(argv)

    gold_doc = json.loads(Path(args.gold).read_text(encoding="utf-8"))
    limit = (gold_doc.get("range") or [1, 200])[-1]
    chapters = read_chapters(Path(args.chapters), limit)

    note = (f"由 {Path(args.gold).name} 转换：只含 gold 标注字段。"
            "章节摘要取原文首句；tension/hook 为占位 0.5/无（gold 未标注节奏），"
            "所以节奏页是一条直线，不代表原书节奏。关系与伏笔证据为原文摘句。")
    data = build(gold_doc, chapters, note)

    work = Path(args.work)
    (work / "chapters").mkdir(parents=True, exist_ok=True)
    for ch in chapters:
        src = Path(args.chapters) / f"ch-{ch:04d}.txt"
        shutil.copyfile(src, work / "chapters" / f"ch-{ch:04d}.txt")
    (work / "data.json").write_text(json.dumps(data, ensure_ascii=False, indent=2),
                                    encoding="utf-8")
    print(f"data.json {work / 'data.json'}")
    print(f"  章节 {len(data['chapters'])} · 实体 {len(data['entities'])}"
          f" · 地点 {len(data['places'])} · 关系 {len(data['relations'])}"
          f" · 伏笔 {len(data['foreshadows'])} · 境界 {len(data['realms'])}")
    for line in data.get("_dropped_relations") or []:
        print("  丢掉关系 " + line)

    proc = subprocess.run([sys.executable, str(ROOT / "scripts" / "validate.py"),
                           "--book", str(work)], capture_output=True, text=True,
                          encoding="utf-8")
    tail = [ln for ln in proc.stdout.strip().splitlines() if ln.strip()][-3:]
    print("validate 退出码", proc.returncode)
    for ln in tail:
        print("  " + ln)
    if proc.returncode != 0:
        errs = [ln for ln in proc.stdout.splitlines() if "✗" in ln or "error" in ln.lower()]
        for ln in errs[:12]:
            print("  " + ln.strip())

    if args.skip_build:
        return proc.returncode
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    b = subprocess.run([sys.executable, str(ROOT / "scripts" / "build.py"),
                        "--book", str(work), "--out", str(out.parent),
                        "--name", out.name, "--skip-validate"],
                       capture_output=True, text=True, encoding="utf-8")
    print("build 退出码", b.returncode)
    print("  " + (b.stdout.strip().splitlines() or [""])[-1])
    if b.returncode != 0:
        print(b.stderr[-800:])
    elif out.is_file():
        print(f"  {out}（{out.stat().st_size / 1024:.0f} KB）")
    return b.returncode


if __name__ == "__main__":
    sys.exit(main())
