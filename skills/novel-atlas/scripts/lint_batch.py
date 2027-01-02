#!/usr/bin/env python3
# 由 scripts/sync_skills.py 从 scripts/lint_batch.py 生成，请勿手改。
"""lint_batch.py — 写完一批立刻校验，不等到 merge 才发现格式/引用/证据错误。

用法：
    python "<SKILL_DIR>/scripts/lint_batch.py" --book "output/我的书" --batch batch-08
    python "<SKILL_DIR>/scripts/lint_batch.py" --book "output/我的书" --all

`--batch` 给批次名（batch-08）或现成路径；`--all` 一次查 out/ 下所有批次。
章节目录与 chunk-meta.json 由书目录自动找到，不用再一个个传。
证据坐标与 quote 的规则和 validate.py 共用 novel_atlas.evidence。

`--all` 除了逐批校验，还跑**跨批一致性**（单批看不见的关系）：
一个地点 id 对应多个地名、id 跨表重名、同一个伏笔 id 指不同内容、`parent` 解析不到 → error；
一个地名用了多个 id → warning。merge 合并前会强制跑这一层，且不允许
`--allow-lint-errors` 跳过——id 撞车靠改名「绕过」会让 id 随批次顺序漂移。

`places[].parent` 只表达地理包含，写 `e_` 开头的实体 id 直接报 error
（势力归属属于 `attrs`，不是父级）；单批校验按前缀就能拦住，跨批再按
实体目录兜一层，merge 之前必然暴露。

失败会追加一条运行记录到 `<书>/out/failures.jsonl`（`--no-log` 关闭）：
每次失败一行，带批次名、内容 sha、同一份内容被拒的次数，以及每条错误的
稳定错误码。这份台账不是日志，是**样本**——错误分布决定下一步该加哪条规则，
而不是靠拍脑袋；`failures.py stats/export` 消费它。merge 的门禁不写台账，
只有显式跑 lint 才写，避免同一次失败被记两遍。

退出码：0 通过（可带 warning） / 1 有 error。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _bootstrap  # noqa: E402,F401  (支持扁平模块分发形态)
from novel_atlas.book import (add_book, add_json, batch_file, book_of,  # noqa: E402
                              chunk_meta, emit_json, read_json)
from novel_atlas.attrs_rules import load_rules  # noqa: E402
from novel_atlas.batches import batch_index, load_batches  # noqa: E402
from novel_atlas.brief_batches import (brief_batch_files, brief_batch_index,  # noqa: E402
                                       brief_targets, collect_brief_entries,
                                       is_legacy_brief_book)
from novel_atlas.collections import load_declaration  # noqa: E402
from novel_atlas.lint import (add_entity_keys, check, check_brief_batch,  # noqa: E402
                              check_brief_missing, check_cross_batch,
                              check_mentions)
from novel_atlas.mentions import mention_batch_files, mention_batch_index  # noqa: E402
from novel_atlas.refs import EntityIndex  # noqa: E402

FAILURE_LOG = "failures.jsonl"


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()[:8]


def _tail_entries(log_path: Path):
    if not log_path.exists():
        return []
    out = []
    for line in log_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            out.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return out


class FailureLog:
    """out/failures.jsonl 的追加写入器。

    台账只在一次运行开始时读一次，之后在内存里累加——`--all` 时几十个批次都
    失败，逐条重读整个文件会变成 O(n²)（80 批次 × 多轮重试就上千行）。
    """

    def __init__(self, book: Path, enabled: bool = True):
        self.enabled = enabled
        self.path = Path(book) / "out" / FAILURE_LOG
        self.entries = _tail_entries(self.path) if enabled else []

    def append(self, name: str, path, records):
        """记一次失败；返回写入的记录，未启用时返回 None。"""
        if not self.enabled:
            return None
        self.path.parent.mkdir(parents=True, exist_ok=True)
        sha = _sha(path) if path and Path(path).exists() else ""
        runs = sum(1 for e in self.entries if e.get("batch") == name) + 1
        # 同一份内容被拒了几次：内容一改 sha 就变，attempt 归 1。
        # 这个数比 runs 有用——它区分「改了还没修对」和「没改就重跑」。
        attempt = sum(1 for e in self.entries
                      if e.get("batch") == name and e.get("sha") == sha) + 1
        entry = {
            "schema": 1,
            "ts": datetime.now().astimezone().isoformat(timespec="seconds"),
            "batch": name,
            "sha": sha,
            "runs": runs,
            "attempt": attempt,
            "errors": [r for r in records if r["level"] == "error"],
            "warnings": [r for r in records if r["level"] == "warning"],
        }
        with self.path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
        self.entries.append(entry)
        return entry


def build_parser() -> argparse.ArgumentParser:
    """只建 parser，不解析参数；供 MCP / JSON Schema 反射使用。"""
    ap = argparse.ArgumentParser(description="抽取批次校验（单批或全部批次）")
    add_book(ap)
    group = ap.add_mutually_exclusive_group(required=True)
    group.add_argument("--batch", help="批次名（batch-08 / mentions-08 / briefs-08）或批次文件路径")
    group.add_argument("--all", action="store_true",
                       help="校验书目录 out/ 下所有 batch-*.json、mentions-*.json 与 briefs-*.json"
                            "（逐批 + 跨批一致性）")
    ap.add_argument("--no-log", action="store_true",
                    help="不往 out/failures.jsonl 追加失败记录（调试用）")
    add_json(ap)
    return ap


def main():
    ap = build_parser()
    args = ap.parse_args()

    book = book_of(args.book)
    cm = chunk_meta(book)
    meta = read_json(cm) if cm else {}
    chapters_dir = book / "chapters" if (book / "chapters").is_dir() else None
    declaration = load_declaration(book)
    # realms.json 是抽取前的权威境界体系；没有时（如还没跑 realms.py write）
    # 只跳过 note 与境界 id 的一致性提示，其它规则照常。
    realms = read_json(book / "realms.json", None)
    attrs_rules = load_rules(book)

    if args.all:
        pairs = load_batches(book / "out")
        # 关系端点可以引用前面批次建立的实体：先汇总全部可引用 id/正名，再逐批校验。
        known = EntityIndex.from_batches(pairs)
        log = FailureLog(book, enabled=not args.no_log)
        all_errors, all_warnings, rows = [], [], []
        prior_entities = {}   # 前面批次见过的 (正名, type) → 有效 id，泛称 id 规则用
        for name, batch in pairs:
            records = []
            errs, warns = check(batch, meta, chapters_dir, records, known=known,
                                declaration=declaration, realms=realms,
                                attrs_rules=attrs_rules,
                                prior_entities=prior_entities)
            add_entity_keys(prior_entities, batch)
            if errs:
                # 台账里用不带扩展名的批次名，和 --batch batch-02 口径一致
                batch_id = name[:-5] if name.endswith(".json") else name
                log.append(batch_id, book / "out" / name, records)
            all_errors.extend(f"{name}: {e}" for e in errs)
            all_warnings.extend(f"{name}: {w}" for w in warns)
            rows.append({"batch": name, "errors": len(errs), "warnings": len(warns)})

        # 实体段落提及文件（可选）：与主批次同目录，单独按提及契约校验。
        for mnum, mpath in mention_batch_files(book / "out"):
            doc = read_json(mpath)
            entities_upto = [e for bname, b in pairs if (batch_index(bname) or 0) <= mnum
                             for e in (b.get("entities") or []) if isinstance(e, dict)]
            records = []
            errs, warns = check_mentions(doc, meta, chapters_dir, records, known=known,
                                         entities=entities_upto, batch_index=mnum)
            if errs:
                log.append(mpath.stem, mpath, records)
            all_errors.extend(f"{mpath.name}: {e}" for e in errs)
            all_warnings.extend(f"{mpath.name}: {w}" for w in warns)
            rows.append({"batch": mpath.name, "errors": len(errs), "warnings": len(warns)})

        # 分析期首现简介批次 briefs-NN.json：与主批次同批号，引用三类域。
        known_all = EntityIndex.from_batches(pairs, include_domains=True)
        all_entries = collect_brief_entries(pairs)
        bfiles = brief_batch_files(book / "out")
        seen_bnums = set()
        for bnum, bpath in bfiles:
            seen_bnums.add(bnum)
            doc = read_json(bpath)
            records = []
            errs, warns = check_brief_batch(doc, meta, chapters_dir, records,
                                            known=known_all, entries=all_entries,
                                            batch_index=bnum)
            if errs:
                log.append(bpath.stem, bpath, records)
            all_errors.extend(f"{bpath.name}: {e}" for e in errs)
            all_warnings.extend(f"{bpath.name}: {w}" for w in warns)
            rows.append({"batch": bpath.name, "errors": len(errs), "warnings": len(warns)})
        # 本批有首现条目但整份 briefs-NN.json 缺失：非 legacy 书直接报 error。
        if not is_legacy_brief_book(pairs, bool(bfiles)):
            for bnum, targets in sorted(brief_targets(pairs, meta).items()):
                if bnum in seen_bnums or not targets:
                    continue
                records = []
                errs = check_brief_missing(all_entries, bnum, records, meta)
                if errs:
                    fname = f"briefs-{bnum:02d}.json"
                    log.append(fname[:-5], None, records)
                    all_errors.extend(f"{fname}: {e}" for e in errs)
                    rows.append({"batch": fname, "errors": len(errs), "warnings": 0})

        # 跨批一致性：单批都合法、合起来才暴露的问题（id 撞车、parent 悬空）。
        cross_errors, cross_warnings = check_cross_batch(pairs)
        # parent 写实体 id 单批 check 已经报过同一条文案，总表里不再重复。
        cross_errors = [e for e in cross_errors
                        if not any(x.endswith(e) for x in all_errors)]
        all_errors.extend(cross_errors)
        all_warnings.extend(cross_warnings)
        code = 1 if all_errors else 0

        if args.json:
            emit_json("lint_batch", book, code, mode="all", batches=rows,
                      summary={"batches": len(rows), "errors": len(all_errors),
                               "warnings": len(all_warnings),
                               "cross_errors": len(cross_errors),
                               "cross_warnings": len(cross_warnings)},
                      cross={"errors": cross_errors, "warnings": cross_warnings},
                      errors=all_errors, warnings=all_warnings)
            return code

        for row in rows:
            print(f"  {row['batch']}: 错误 {row['errors']} · 警告 {row['warnings']}")
        print(f"跨批检查：错误 {len(cross_errors)} · 警告 {len(cross_warnings)}")
        for msg in all_warnings:
            print(f"  ! [warning] {msg}")
        for msg in all_errors:
            print(f"  ✗ [error] {msg}")
        print(f"全部批次 {len(rows)}：错误 {len(all_errors)} · 警告 {len(all_warnings)}")
        return code

    path = batch_file(book, args.batch)
    batch = read_json(path)
    # 单批也要认目录里的实体：关系端点允许引用前面批次的 id 或正名
    # （batch_template 的口径）。只拿本批 ids 会把跨批引用全判成假错。
    pairs = load_batches(book / "out", allow_empty=True)
    known = EntityIndex.from_batches(pairs)
    records = []
    mnum = mention_batch_index(path)
    bnum = brief_batch_index(path)
    if mnum is not None:
        entities_upto = [e for bname, b in pairs if (batch_index(bname) or 0) <= mnum
                         for e in (b.get("entities") or []) if isinstance(e, dict)]
        errors, warnings = check_mentions(batch, meta, chapters_dir, records, known=known,
                                          entities=entities_upto, batch_index=mnum)
        mode = "mention"
    elif bnum is not None:
        known_all = EntityIndex.from_batches(pairs, include_domains=True)
        entries = collect_brief_entries(pairs)
        errors, warnings = check_brief_batch(batch, meta, chapters_dir, records,
                                             known=known_all, entries=entries,
                                             batch_index=bnum)
        mode = "brief"
    else:
        prior_entities = {}
        target_idx = batch_index(path.name) or 0
        for n, b in pairs:
            if (batch_index(n) or 0) < target_idx:
                add_entity_keys(prior_entities, b)
        errors, warnings = check(batch, meta, chapters_dir, records, known=known,
                                 declaration=declaration, realms=realms,
                                 attrs_rules=attrs_rules,
                                 prior_entities=prior_entities)
        mode = "batch"
    code = 1 if errors else 0

    if args.json:
        emit_json("lint_batch", book, code, mode=mode, batch=path.name,
                  summary={"errors": len(errors), "warnings": len(warnings)},
                  errors=list(errors), warnings=list(warnings))
    else:
        for msg in warnings:
            print(f"  ! [warning] {msg}")
        for msg in errors:
            print(f"  ✗ [error] {msg}")
        print(f"批次 {path.name}：错误 {len(errors)} · 警告 {len(warnings)}")

    if errors:
        entry = FailureLog(book, enabled=not args.no_log).append(path.stem, path, records)
        if entry and not args.json:
            print(f"  已记入 out/{FAILURE_LOG}（第 {entry['attempt']} 次拒绝同一份内容）")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
