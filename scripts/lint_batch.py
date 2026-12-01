#!/usr/bin/env python3
"""lint_batch.py — 写完一批立刻校验，不等到 merge 才发现格式/引用错误。

用法：
    python scripts/lint_batch.py --batch out/batch-08.json \
        --chapters chapters/ --meta chunk-meta.json

退出码：0 通过（可带 warning） / 1 有 error。
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

ENTITY_TYPES = {"character", "org", "item", "creature"}
ID_RE = re.compile(r"^[a-z0-9_]+$")


def load_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def check(batch, meta, chapters_dir):
    errors, warnings = [], []

    def err(msg):
        errors.append(msg)

    def warn(msg):
        warnings.append(msg)

    if not isinstance(batch, dict):
        return ["批次不是 JSON 对象"], []

    ids = set()
    for key in ("entities", "foreshadows", "places", "concepts", "volumes"):
        for item in batch.get(key) or []:
            if not isinstance(item, dict):
                err(f"{key} 有非对象条目")
                continue
            ident = item.get("id")
            if not ident or not ID_RE.fullmatch(str(ident)):
                err(f"{key} 的 id 不符合 ^[a-z0-9_]+$：{ident}")
            elif ident in ids:
                err(f"id 重复：{ident}")
            else:
                ids.add(ident)
            if key == "entities":
                if item.get("type") not in ENTITY_TYPES:
                    err(f"实体 {ident} 的 type 越界：{item.get('type')}")
                if len(item.get("desc") or "") > 100:
                    warn(f"实体 {ident} 简介超过 100 字")

    for r in batch.get("relations") or []:
        for side in ("s", "t"):
            if not r.get(side):
                err(f"关系缺少 {side}")
            elif str(r[side]) not in ids:
                err(f"关系 {side}={r[side]} 不在本批实体中")
        if r.get("weight") is not None and not 0 <= r["weight"] <= 1:
            err(f"关系 {r.get('s')}→{r.get('t')} 的 weight 越界：{r['weight']}")

    expected = {int(c["ch"]): c for c in (meta.get("chapters") or [])
                if str(c.get("ch", "")).isdigit()}
    for ch in batch.get("chapters") or []:
        num = ch.get("ch")
        if not isinstance(num, int):
            err(f"chapters[].ch 不是整数：{num}")
            continue
        if expected and num not in expected:
            err(f"chapters[].ch={num} 不在 chunk-meta 的章段内")
        if chapters_dir and not (chapters_dir / f"ch-{num:04d}.txt").exists():
            err(f"找不到章节文件 chapters/ch-{num:04d}.txt")
        ref = expected.get(num)
        if ref and isinstance(ch.get("words"), int):
            want = ref.get("words") or 0
            if want and abs(ch["words"] - want) / want > 0.05:
                err(f"ch{num} words={ch['words']} 与 chunk-meta {want} 差异 >5%")
        elif not isinstance(ch.get("words"), int):
            warn(f"ch{num} 缺少 words，无法与 chunk-meta 核对")
        if len(ch.get("summary") or "") > 80:
            err(f"ch{num} summary 超过 80 字")
        if len(ch.get("hook") or "") > 30:
            err(f"ch{num} hook 超过 30 字")
        if ch.get("tension") is not None and not 0 <= ch["tension"] <= 1:
            err(f"ch{num} tension 越界：{ch['tension']}")
        for ref_id in (ch.get("new_entities") or []) + (ch.get("new_foreshadows") or []):
            if str(ref_id) not in ids:
                err(f"ch{num} 引用了本批不存在的 id：{ref_id}")
        for b in ch.get("battles") or []:
            for side in ("a", "b"):
                if b.get(side) and str(b[side]) not in ids:
                    err(f"ch{num} battles 引用了本批不存在的实体：{b[side]}")

    # level / branch 不是剧情，但也不是随便能补的：缺了会让地点志退化成平铺、
    # 地图分层掉到骨架（1.2.9 的 800 章重跑就这么丢过一次）。批次里就提醒。
    no_tax = [p for p in batch.get("places") or []
              if isinstance(p, dict) and (p.get("level") is None or not p.get("branch"))]
    if no_tax:
        names = "、".join(str(p.get("name") or p.get("id") or "?") for p in no_tax[:6])
        warn(f"{len(no_tax)} 个地点缺 level / branch（{names}"
             + ("…" if len(no_tax) > 6 else "")
             + "）：地点志 L1–L4 与地图分层会退化，按 references/place-taxonomy.md 补")

    for f in batch.get("foreshadows") or []:
        if f.get("importance") is not None and not 0 <= f["importance"] <= 1:
            err(f"伏笔 {f.get('id')} importance 越界：{f['importance']}")
    return errors, warnings


def main():
    ap = argparse.ArgumentParser(description="单批抽取结果校验")
    ap.add_argument("--batch", required=True)
    ap.add_argument("--chapters", default="", help="章节目录，用于核对 ch-0001.txt 是否存在")
    ap.add_argument("--meta", default="", help="chunk-meta.json，用于核对章段与字数")
    args = ap.parse_args()

    batch = load_json(args.batch)
    meta = load_json(args.meta) if args.meta else {}
    chapters_dir = Path(args.chapters) if args.chapters else None
    errors, warnings = check(batch, meta, chapters_dir)
    for msg in warnings:
        print(f"  ! [warning] {msg}")
    for msg in errors:
        print(f"  ✗ [error] {msg}")
    print(f"批次 {Path(args.batch).name}：错误 {len(errors)} · 警告 {len(warnings)}")
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
