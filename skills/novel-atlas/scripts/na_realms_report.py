# 由 scripts/sync_skills.py 从 scripts/novel_atlas/realms/report.py 生成，请勿手改。
"""境界的终端报告：扫描结果与待确认清单。"""

import json

from ..merge.realms import PENDING_FILE, pending_status, read_pending
from .frames import REALMS_FILE
from .io import read_overrides, read_scan
from .synth import index_overrides, synthesize


def report(scan):
    fams = scan.get("families") or []
    realms = scan.get("realms") or []
    print(f"扫描 {scan.get('chapters', 0)} 章 → {len(fams)} 个可比域 · "
          f"{len(realms)} 级 · {len(scan.get('excluded') or [])} 条排除 · "
          f"{len(scan.get('definitions') or [])} 句定义")
    for f in fams:
        rows = [r for r in realms if r["family_name"] == f["name"]]
        print(f"\n[{f['name']}] {f['power_kind']} · {len(rows)} 级"
              + (f" · 首现 ch{f['first_ch']}" if f.get("first_ch") else ""))
        for r in sorted(rows, key=lambda x: (x["rank"], x["name"])):
            st = "、".join(r["stages"]) if r["stages"] else "-"
            print(f"  {r['rank']:>3}  {r['name']:<6} {r['origin']:<8} "
                  f"conf={r['confidence']:<4} 小境：{st}")
    if scan.get("excluded"):
        names = "、".join(e["name"] for e in scan["excluded"][:12])
        print(f"\n排除 {len(scan['excluded'])} 条：{names}")
    for w in scan.get("warnings") or []:
        print(f"\n! {w}")


def review(book):
    scan = read_scan(book)
    ov = read_overrides(book)
    pending = read_pending(book)
    realms = scan.get("realms") or []
    print(f"待确认 {len(realms)} 条（按可疑度排序，先看最上面的）\n")
    for i, r in enumerate(sorted(realms, key=lambda x: (x["confidence"], x["name"]))[:40], 1):
        c = (r.get("evidence") or {}).get("coordinate", "")
        print(f"{i:>2}. {r['name']:<8} origin={r['origin']:<8} conf={r['confidence']:<4} "
              f"{c:<10} {r['family_name']} rank={r['rank']}")
        for cf in r.get("conflicts") or []:
            print(f"    → 与 {cf['with']} 冲突：{cf.get('note', '')}")
        if not r.get("verified"):
            print(f"    → 确认：{{\"name\": \"{r['name']}\", \"action\": \"accept\"}}")
    todo = [it for it in pending
            if pending_status(it) == "pending" and it.get("seen")]
    if todo:
        names = "、".join(it["name"] for it in todo[:8])
        print(f"\n抽取阶段发现 {len(todo)} 个体系里没有的境界名，还没处理：对照原文确认后，"
              f"把结论写进 {PENDING_FILE}（{names}）")
    # 低置信候选只列还没有结论的：手补的、已排除的、清单里确认过的，再提示「可批量
    # exclude」就是让人删自己的结论。按合成结果现场算，不看磁盘上的 realms.json
    # （review 常在 synthesize 之前跑）。
    done = synthesize(scan, ov, pending)
    decided = ({r["name"] for r in done["realms"]} | {e["name"] for e in done["excluded"]}
               | set(index_overrides(ov)[0]))
    low = [c for c in (scan.get("candidates") or [])
           if c["confidence"] <= 0.5 and c["name"] not in decided]
    if low:
        print(f"\n低置信候选 {len(low)} 条（多为形态误召，可批量 exclude）：")
        for c in low[:15]:
            print(f"  - {c['name']:<8} conf={c['confidence']} first=ch{c.get('first_ch')}")
    print("\n改完 overrides（realms.overrides.json）后跑：realms.py --book <书目录> synthesize")
