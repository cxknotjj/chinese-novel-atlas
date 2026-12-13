# 由 scripts/sync_skills.py 从 scripts/novel_atlas/review/verdicts.py 生成，请勿手改。
"""疑点复核：结论文件、终端清单与 mark 写入。

不重新分析小说；只读 anomalies.json，结论写到 anomalies-verdicts.json。
"""

from __future__ import annotations

import json
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from ..book import read_json

VERDICT_FILE = "anomalies-verdicts.json"


def load_report(book: Path, anomalies_path: Path | None) -> tuple[dict, Path]:
    ap = anomalies_path or (book / "anomalies.json")
    if not ap.exists():
        raise SystemExit(f"找不到疑点文件：{ap}\n先运行 scripts/anomalies.py --book {book}\n"
                         f"（anomalies.py 与本脚本同目录）")
    return read_json(ap), ap


def load_verdicts(path: Path) -> dict:
    return read_json(path, {"version": "1.0", "updated_at": None, "verdicts": {}})


def save_verdicts(path: Path, state: dict) -> None:
    state["updated_at"] = datetime.now(timezone.utc).isoformat()
    path.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")


def evidence_text(a: dict) -> str:
    ev = a.get("evidence") or []
    return "；".join(f"{e.get('coordinate', '?')} {e.get('quote', '')[:50]}" for e in ev) or "无证据"


# ================= 联网核对（可选） =================
# 只允许核验「非剧情」字段：别名、类型、上级、术语、写法。
# 死亡/退场/结局/伏笔回收/战力终值一律不看，避免把外部资料的剧透带进档案。


def cmd_stats(report: dict, verdicts: dict) -> tuple[int, dict]:
    items = report.get("anomalies") or []
    sev = Counter(a.get("severity") for a in items)
    conf = Counter(a.get("confidence") for a in items)
    verdict_counts = Counter(v.get("status") for v in verdicts.get("verdicts", {}).values())
    by_kind = {k: n for k, n in
               sorted((report.get("counts") or {}).items(), key=lambda x: (-x[1], x[0]))}
    print(f"标题      {report.get('source_title')}")
    print(f"覆盖      {report.get('coverage')}")
    print(f"当前章    {report.get('live_ch')}  阈值 {report.get('threshold')}")
    print(f"疑点      {len(items)} 条")
    print(f"严重度    high={sev.get('high', 0)} warning={sev.get('warning', 0)} info={sev.get('info', 0)}")
    print(f"置信度    high={conf.get('high', 0)} medium={conf.get('medium', 0)} low={conf.get('low', 0)}")
    print(f"复核      verified={verdict_counts.get('verified', 0)} rejected={verdict_counts.get('rejected', 0)}")
    print("规则")
    for kind, n in by_kind.items():
        print(f"  {kind:24s} {n}")
    payload = {
        "title": report.get("source_title"),
        "coverage": report.get("coverage"),
        "live_ch": report.get("live_ch"),
        "threshold": report.get("threshold"),
        "total": len(items),
        "by_severity": {k: sev.get(k, 0) for k in ("high", "warning", "info")},
        "by_confidence": {k: conf.get(k, 0) for k in ("high", "medium", "low")},
        "by_kind": by_kind,
        "verdicts": {k: verdict_counts.get(k, 0) for k in ("verified", "rejected", "pending")},
        "unmarked": len(items) - sum(verdict_counts.values()),
    }
    return 0, payload


def cmd_list(report: dict, verdicts: dict, args) -> tuple[int, dict]:
    items = report.get("anomalies") or []
    if args.kind:
        items = [a for a in items if a.get("kind") == args.kind]
    if args.severity:
        items = [a for a in items if a.get("severity") == args.severity]
    if args.confidence:
        items = [a for a in items if a.get("confidence") == args.confidence]
    if args.limit:
        items = items[: args.limit]
    rows = []
    for a in items:
        verdict = (verdicts.get("verdicts") or {}).get(a.get("id"), {})
        state = verdict.get("status") or "-"
        print(f"[{a.get('severity'):7s}/{a.get('confidence'):6s}/{state:9s}] {a.get('kind'):24s} {a.get('title')}")
        print(f"  id={a.get('id')} range={a.get('chapter_range')} {evidence_text(a)}")
        rows.append({
            "id": a.get("id"),
            "kind": a.get("kind"),
            "severity": a.get("severity"),
            "confidence": a.get("confidence"),
            "title": a.get("title"),
            "chapter_range": a.get("chapter_range"),
            "verdict": state,
            "evidence": a.get("evidence") or [],
        })
    print(f"\n{len(items)} 条")
    payload = {
        "total": len(rows),
        "filters": {"kind": args.kind, "severity": args.severity,
                    "confidence": args.confidence, "limit": args.limit},
        "items": rows,
    }
    return 0, payload


def cmd_show(report: dict, verdicts: dict, args) -> tuple[int, dict]:
    for a in report.get("anomalies") or []:
        if a.get("id") == args.id:
            print(json.dumps(a, ensure_ascii=False, indent=2))
            v = (verdicts.get("verdicts") or {}).get(args.id)
            if v:
                print("\n人工复核：")
                print(json.dumps(v, ensure_ascii=False, indent=2))
            return 0, {"anomaly": a, "verdict": v or {}}
    raise SystemExit(f"找不到疑点：{args.id}")


def cmd_mark(report: dict, verdicts: dict, args, verdict_path: Path) -> tuple[int, dict]:
    if not any(a.get("id") == args.id for a in report.get("anomalies") or []):
        raise SystemExit(f"找不到疑点：{args.id}")
    verdicts.setdefault("verdicts", {})[args.id] = {
        "status": args.status,
        "note": args.note or "",
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }
    save_verdicts(verdict_path, verdicts)
    print(f"已标记 {args.id} → {args.status}（{verdict_path}）")
    payload = {
        "id": args.id,
        # 不能叫 status：会和外壳的 status（ok/needs_attention）撞名
        "verdict": args.status,
        "note": args.note or "",
        "verdicts_file": str(verdict_path),
        "marked_total": len(verdicts.get("verdicts") or {}),
    }
    return 0, payload
