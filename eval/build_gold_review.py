#!/usr/bin/env python3
"""build_gold_review.py — 把 gold set 与一次候选产物合成**单文件**复核页。

为什么要有它：

`accuracy.py` 给的是分数，但复核要看的是**每一条**：这个实体 gold 标的首现
是第 12 章，候选写成第 14 章，是抽取错还是标注错？这条关系 gold 说是师徒、
候选说是敌对，谁对？终端里只能看到计数和前 12 条。

所以这里把两边并排拼成行，一个 gold 条目一行，附候选对应条目、首现偏差、
候选证据引文，浏览器里点开就能对着原文判断，打标结果可导出成 JSON 再回流
到 `candidate_errors`。

产物是单文件（数据内嵌），不联网、不依赖字体或 CDN，直接双击能开。

用法：
    python eval/build_gold_review.py \
        --book output/凡人修仙传 \
        --gold eval/gold/凡人修仙传-1-200.json \
        --out  eval/gold/凡人修仙传-1-200.review.html
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import _bootstrap  # noqa: E402,F401
import accuracy as A  # noqa: E402

TEMPLATE = Path(__file__).resolve().parent / "review_template.html"


def clip(text, n):
    text = str(text or "").strip()
    return text if len(text) <= n else text[:n] + "…"


def quotes(items, keys):
    """把证据统一成 [{coordinate, quote}]，兼容纯坐标字符串。"""
    out = []
    for key in keys:
        ev = items.get(key)
        if isinstance(ev, dict):
            out.append({"coordinate": ev.get("coordinate") or "",
                        "quote": ev.get("quote") or ""})
        elif isinstance(ev, list):
            for e in ev:
                if isinstance(e, dict):
                    out.append({"coordinate": e.get("coordinate") or "",
                                "quote": e.get("quote") or ""})
                elif isinstance(e, str):
                    out.append({"coordinate": e, "quote": ""})
        elif isinstance(ev, str):
            out.append({"coordinate": ev, "quote": ""})
    return out


def subject_rows(gold_items, cands, gold, limit, kind):
    """实体与地点共用：一行一个 gold 条目，带候选对应项。"""
    cand = [c for c in cands if (c.get("first_ch") or 0) <= limit]
    matched = {}
    for c in cand:
        for g in gold.resolve(c.get("name"), c.get("aliases") or ()):
            matched.setdefault(g, []).append(c)

    rows = []
    for g in gold_items:
        cs = matched.get(g["name"]) or []
        row = {
            "name": g["name"],
            "type": g.get("type") or ("place" if kind == "places" else ""),
            "aliases": list(g.get("aliases") or []),
            "first_ch": g.get("first_ch"),
            "note": g.get("note") or "",
            "required": bool(g.get("required", True)),
            "candidate": None,
            "status": "miss",
        }
        if cs:
            c = cs[0]
            row["candidate"] = {
                "name": c.get("name"),
                "first_ch": c.get("first_ch"),
                "type": c.get("type"),
                "desc": clip(c.get("desc"), 220),
                "aliases": list(c.get("aliases") or [])[:12],
            }
            if g.get("first_ch") and c.get("first_ch"):
                row["delta"] = c["first_ch"] - g["first_ch"]
            if len(gold.resolve(c.get("name"), c.get("aliases") or ())) > 1:
                row["status"] = "over_merge"
            elif c.get("name") != g["name"] and c.get("name") in (g.get("aliases") or []):
                row["status"] = "alias_named"
            else:
                row["status"] = "hit"
            if len(cs) > 1:
                row["duplicates"] = [x.get("name") for x in cs]
        rows.append(row)
    return rows


def relation_rows(gold, data, limit):
    """一条 gold 关系一行；同一对人物在候选里的所有边都列出来（可能多类型）。"""
    id2name = {}
    for bucket in ("entities", "places", "concepts"):
        for item in data.get(bucket, []) or []:
            if item.get("id"):
                id2name[item["id"]] = item.get("name")

    pairs = {}
    for r in data.get("relations", []):
        if (r.get("first_ch") or 0) > limit:
            continue
        s = id2name.get(r.get("s"), "")
        t = id2name.get(r.get("t"), "")
        gs = gold.resolve(s)
        gt = gold.resolve(t)
        if not gs or not gt:
            continue
        for a in gs:
            for b in gt:
                if a == b:
                    continue
                key = frozenset((a, b))
                pairs.setdefault(key, []).append({
                    "type": r.get("type"),
                    "raw": [s, t],
                    "first_ch": r.get("first_ch"),
                    "label": r.get("label") or "",
                    "confidence": r.get("confidence") or "",
                    "evidence": quotes(r, ("evidence",)),
                })
                break
            break

    rows = []
    for g in gold.relations:
        key = frozenset((g["s"], g["t"]))
        edges = pairs.get(key, [])
        types = [e["type"] for e in edges]
        row = {"s": g["s"], "t": g["t"], "type": g["type"],
               "first_ch": g.get("first_ch"), "note": g.get("note") or "",
               "edges": edges, "status": "miss"}
        if edges:
            row["status"] = "hit" if g["type"] in types else "type_diff"
        rows.append(row)
    return rows


def foreshadow_rows(gold, data, limit):
    cand = [f for f in data.get("foreshadows", [])
            if 1 <= (f.get("plant_ch") or 0) <= limit]
    used = set()
    rows = []
    for g in gold.foreshadows:
        best = None
        for i, c in enumerate(cand):
            if i in used or abs((c.get("plant_ch") or 0) - (g.get("plant_ch") or 0)) > 1:
                continue
            hay = A.norm(c.get("content")) + A.norm(c.get("note")) + \
                "".join(A.norm(k) for k in (c.get("keywords") or []))
            if any(A.norm(k) and A.norm(k) in hay for k in (g.get("keys") or [])):
                best = (i, c)
                break
        row = {
            "id": g["id"], "content": g.get("content") or "",
            "keys": list(g.get("keys") or []),
            "plant_ch": g.get("plant_ch"), "payoff_ch": g.get("payoff_ch"),
            "note": g.get("note") or "", "candidate": None, "status": "miss",
        }
        if best:
            used.add(best[0])
            c = best[1]
            row["status"] = "hit"
            row["candidate"] = {
                "id": c.get("id"), "content": c.get("content") or "",
                "plant_ch": c.get("plant_ch"), "payoff_ch": c.get("payoff_ch"),
                "status": c.get("status") or "", "note": c.get("note") or "",
                "keywords": list(c.get("keywords") or []),
                "evidence": quotes(c, ("plant_evidence", "payoff_evidence",
                                       "plant_quote", "payoff_quote")),
            }
            if g.get("plant_ch") and c.get("plant_ch"):
                row["plant_delta"] = c["plant_ch"] - g["plant_ch"]
            if g.get("payoff_ch") and c.get("payoff_ch"):
                row["payoff_delta"] = c["payoff_ch"] - g["payoff_ch"]
        rows.append(row)
    return rows


def realm_rows(gold, data, limit):
    cand = data.get("realms", []) or []
    index = {}
    for r in cand:
        index.setdefault(r.get("name"), r)
        for a in r.get("aliases") or []:
            index.setdefault(a, r)
    rows = []
    for g in gold.realms:
        hit = None
        for name in [g["name"]] + list(g.get("aliases") or []):
            if name in index:
                hit = index[name]
                break
        row = {"name": g["name"], "aliases": list(g.get("aliases") or []),
               "order": g.get("order"), "first_ch": g.get("first_ch"),
               "note": g.get("note") or "", "candidate": None,
               "status": "hit" if hit else "miss"}
        if hit:
            row["candidate"] = {"name": hit.get("name"), "order": hit.get("order"),
                                "first_ch": hit.get("first_ch"),
                                "note": clip(hit.get("note"), 160)}
        rows.append(row)
    return rows


def chapter_rows(gold, data, limit):
    cand = {c.get("ch"): c.get("title", "") for c in data.get("chapters", [])}
    rows = []
    for n in range(1, limit + 1):
        g = gold.chapters.get(n)
        if g is None:
            continue
        c = cand.get(n)
        status = "miss" if c is None else ("hit" if A.norm(c) == A.norm(g) else "diff")
        rows.append({"ch": n, "gold": g, "candidate": c, "status": status})
    return rows


def build_payload(args):
    book = A.book_of(args.book)
    gold_doc = json.loads(Path(args.gold).read_text(encoding="utf-8"))
    gold = A.Gold(gold_doc)
    data = json.loads(Path(args.data).read_text(encoding="utf-8"))
    limit = args.limit or (gold_doc.get("range") or [1, 200])[-1]

    chapters = A.load_chapters(book, limit)
    summary = {
        "chapters": A.compare_chapters(gold, data, limit),
        "entities": A.compare_entities(gold.entities, data.get("entities", []), gold,
                                       limit, gold.errors, "entities",
                                       concepts=data.get("concepts", [])),
        "places": A.compare_entities(gold.places, data.get("places", []), gold,
                                     limit, gold.errors, "places"),
        "relations": A.compare_relations(gold, data, limit),
        "foreshadows": A.compare_foreshadows(gold, data, limit),
        "realms": A.compare_realms(gold, data, limit),
        "evidence": A.check_evidence(data, chapters, limit),
        "gold_warnings": A.gold_audit(gold, chapters, limit) if chapters else [],
    }

    errors = gold.errors or {}
    return {
        "meta": {
            "book": gold_doc.get("book") or "",
            "author": gold_doc.get("author") or "",
            "source": gold_doc.get("source") or "",
            "range": gold_doc.get("range") or [1, limit],
            "created": gold_doc.get("created") or "",
            "rules": gold_doc.get("rules") or [],
            "gold_file": str(Path(args.gold)),
            "data_file": str(Path(args.data)),
            "generated_at": args.stamp,
        },
        "summary": summary,
        "candidate_errors": errors,
        "chapters": chapter_rows(gold, data, limit),
        "entities": subject_rows(gold.entities, data.get("entities", []), gold, limit, "entities"),
        "places": subject_rows(gold.places, data.get("places", []), gold, limit, "places"),
        "relations": relation_rows(gold, data, limit),
        "foreshadows": foreshadow_rows(gold, data, limit),
        "realms": realm_rows(gold, data, limit),
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description="生成 gold set 单文件复核页")
    ap.add_argument("--book", required=True, metavar="DIR", help="书目录（读 chapters/）")
    ap.add_argument("--gold", required=True, metavar="FILE", help="gold set JSON")
    ap.add_argument("--data", metavar="FILE", help="候选 data.json，默认 <书>/data.json")
    ap.add_argument("--limit", type=int, metavar="N", help="只收录前 N 章")
    ap.add_argument("--out", metavar="FILE", required=True, help="输出 html")
    ap.add_argument("--template", metavar="FILE", default=str(TEMPLATE))
    ap.add_argument("--stamp", default="", help="页脚时间戳（默认留空，保持产物可复现）")
    args = ap.parse_args(argv)
    args.book = str(A.book_of(args.book))
    args.data = args.data or str(Path(args.book) / "data.json")

    payload = build_payload(args)
    blob = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    # 内嵌 JSON 里出现 </script> 会提前结束脚本块，转义掉斜杠。
    blob = blob.replace("</", "<\\/")

    template = Path(args.template).read_text(encoding="utf-8")
    if "__GOLD_REVIEW_DATA__" not in template:
        raise SystemExit(f"模板缺少 __GOLD_REVIEW_DATA__ 占位：{args.template}")
    html = template.replace("__GOLD_REVIEW_DATA__", blob)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html, encoding="utf-8")

    size = out.stat().st_size / 1024
    print(f"输出 {out}（{size:.0f} KB）")
    print(f"  条目 章节 {len(payload['chapters'])} · 实体 {len(payload['entities'])}"
          f" · 地点 {len(payload['places'])} · 关系 {len(payload['relations'])}"
          f" · 伏笔 {len(payload['foreshadows'])} · 境界 {len(payload['realms'])}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
