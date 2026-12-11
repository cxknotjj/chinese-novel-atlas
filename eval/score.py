#!/usr/bin/env python3
"""score.py — 给最近一次产出打分，并把结果落成可 diff 的记录。

为什么要有这个脚本：`scripts/accuracy.py` 只把分数打到终端，重跑一次数据，
上一次的分数就没了。这里补上「记录」这一环：

1. 自动配对：`eval/gold/*.json` 的 `book` 字段 → `output/{书名}/atlas/`（旧书回退 `data.json`）；
2. 复用 `accuracy.evaluate()` 算分，口径与 CLI 完全一致；
3. 落盘到 `eval/runs/{书名}-{章数}.json`（按书覆盖，git diff 就是历史），
   另写一份 `eval/runs/latest.json`，一眼看到全部书的最新状态。

本脚本是仓库侧开发工具，**不进 skill 包**：`eval/` 不参与
`scripts/sync_skills.py`（它只同步 `scripts/`、`template/`、`atlas-kit/`），
打分器 `accuracy.py` 也在 `NEVER_VENDOR` 名单里。

用法（在仓库根跑）：
    python eval/score.py                     # 扫 eval/gold，能配对的都评
    python eval/score.py --limit 200         # 只评前 200 章
    python eval/score.py --book output/某书 --gold eval/gold/某书-1-800.json
    python eval/score.py --out .tmp/runs     # 记录写到别处

只读候选数据，不改 atlas / data.json、不改批次。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GOLD_DIR = ROOT / "eval" / "gold"
RUNS_DIR = ROOT / "eval" / "runs"

sys.path.insert(0, str(ROOT / "scripts"))
import accuracy  # noqa: E402


def rel(p: Path) -> str:
    try:
        return p.resolve().relative_to(ROOT).as_posix()
    except ValueError:
        return str(p)


def digest(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()[:16]


def candidate_source(book: Path, data_arg: str = "") -> Path:
    """候选数据位置：显式 --data > atlas/manifest.json > 旧 data.json。"""
    if data_arg:
        return Path(data_arg).expanduser()
    manifest = book / "atlas" / "manifest.json"
    if manifest.is_file():
        return manifest
    return book / "data.json"


def now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def r1(v) -> float:
    return round(float(v), 1)


def gold_book(path: Path) -> str:
    return json.loads(path.read_text(encoding="utf-8")).get("book") or path.stem


def find_gold(book_name: str):
    for p in sorted(GOLD_DIR.glob("*.json")):
        if gold_book(p) == book_name:
            return p
    return None


def pairs(args):
    """返回 (待评清单, 跳过清单)，元素均为 (gold, book_dir, data)。"""
    if args.book:
        book = Path(args.book).expanduser()
        data = candidate_source(book, args.data)
        gold = Path(args.gold).expanduser() if args.gold else find_gold(book.resolve().name)
        if gold is None:
            raise SystemExit(
                f"eval/gold/ 下没有 book 为「{book.resolve().name}」的标注，用 --gold 指定")
        return [(gold, book, data)], []

    todo, skipped = [], []
    for gold in sorted(GOLD_DIR.glob("*.json")):
        name = gold_book(gold)
        book = ROOT / "output" / name
        data = candidate_source(book)
        (todo if data.is_file() else skipped).append((gold, book, data))
    return todo, skipped


def write_json(path: Path, doc: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(doc, f, ensure_ascii=False, indent=2)
        f.write("\n")


def summary(gold: Path, data: Path, rep: dict, record: Path) -> dict:
    ent, plc = rep["entities"], rep["places"]
    ph, rels = rep["place_hierarchy"], rep["relations"]
    fore, realm, ev = rep["foreshadows"], rep["realms"], rep["evidence"]
    return {
        "book": rep.get("book"),
        "limit": rep["limit"],
        "gold": rel(gold),
        "candidate": rel(data),
        "candidate_sha256": digest(data),
        "record": rel(record),
        "chapters": r1(rep["chapters"]["rate"]),
        "entities": {"recall": r1(ent["recall"]), "precision": r1(ent["precision"]),
                     "candidates": ent["candidates"]},
        "places": {"recall": r1(plc["recall"]), "precision": r1(plc["precision"]),
                   "candidates": plc["candidates"]},
        "place_hierarchy": {"all": r1(ph["all_rate"]), "compared": ph["compared"],
                            "parent_compared": ph["parent_compared"]},
        "relations": {"recall": r1(rels["recall"]), "pair_recall": r1(rels["pair_recall"]),
                      "unresolved": rels["unresolved"]},
        "foreshadows": {"recall": r1(fore["recall"]),
                        "payoff_ok": fore["payoff"]["ok"],
                        "payoff_total": fore["payoff"]["total"]},
        "realms": {"recall": r1(realm["recall"])},
        "evidence": None if ev["rate"] is None else r1(ev["rate"]),
    }


def merge_latest(path: Path, name: str, entry: dict) -> None:
    doc = {}
    if path.is_file():
        try:
            doc = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            doc = {}
    doc.setdefault("schema", "score/1")
    doc["generated_at"] = now()
    doc.setdefault("runs", {})[name] = entry
    write_json(path, doc)


def score(args) -> int:
    todo, skipped = pairs(args)
    out_dir = Path(args.out).expanduser() if args.out else RUNS_DIR
    latest_path = out_dir / "latest.json"

    for gold, name, data in skipped:
        print(f"跳过 {name}：没有 {rel(data)}（先跑 merge.py 出候选）")

    if not todo:
        print("\n没有可评的候选数据。先跑 merge.py，再回来打分。" if skipped
              else "\neval/gold/ 下没有 gold set，无法评分。")
        return 0

    results, failed = [], 0
    for gold, book, data in todo:
        name = book.resolve().name
        if not data.is_file():
            print(f"跳过 {name}：没有 {rel(data)}", file=sys.stderr)
            failed += 1
            continue
        try:
            if data.name == "manifest.json" and data.parent.name == "atlas":
                from novel_atlas.store import ALL_DOMAINS, AtlasStore
                candidate = AtlasStore(book, needs=ALL_DOMAINS).data
            else:
                candidate = json.loads(data.read_text(encoding="utf-8"))
            g, report = accuracy.evaluate(book, gold, candidate, args.limit)
        except (OSError, ValueError) as exc:
            print(f"失败 {rel(gold)}：{exc}", file=sys.stderr)
            failed += 1
            continue

        name = g.doc.get("book") or name
        record_path = out_dir / f"{name}-{report['limit']}.json"
        shown = dict(report, gold=rel(gold), data=rel(data), book=name)
        record = {
            "schema": "score/1",
            "generated_at": now(),
            "book": name,
            "gold": {"path": rel(gold), "sha256": digest(gold)},
            "candidate": {"path": rel(data), "sha256": digest(data),
                          "bytes": data.stat().st_size},
            "report": shown,
        }
        write_json(record_path, record)
        entry = summary(gold, data, shown, record_path)
        merge_latest(latest_path, name, entry)
        results.append(entry)

        if not args.json:
            print()
            accuracy.print_text(g, Path(rel(data)), shown, verbose=args.verbose)
            print(f"  记录  {rel(record_path)}")

    if args.json:
        print(json.dumps({"ok": failed == 0, "runs": results},
                         ensure_ascii=False, indent=2))
    return 1 if failed else 0


def build_parser():
    ap = argparse.ArgumentParser(
        description="给产出打分并落盘（仓库侧工具，不进 skill 包）")
    ap.add_argument("--book", metavar="DIR",
                    help="只评这本书；默认扫 eval/gold 与 output/ 自动配对")
    ap.add_argument("--gold", metavar="FILE",
                    help="gold set，配合 --book；默认按书名在 eval/gold 里找")
    ap.add_argument("--data", metavar="FILE",
                    help="候选 JSON；默认读 <book>/atlas/，旧书回退 <book>/data.json")
    ap.add_argument("--limit", type=int, metavar="N",
                    help="只评前 N 章，默认取 gold.range 的末章")
    ap.add_argument("--out", metavar="DIR", help="记录目录，默认 eval/runs")
    ap.add_argument("--verbose", action="store_true", help="打印全部问题条目")
    ap.add_argument("--json", action="store_true", help="把摘要以 JSON 打到 stdout")
    return ap


def main(argv=None) -> int:
    return score(build_parser().parse_args(argv))


if __name__ == "__main__":
    sys.exit(main())
