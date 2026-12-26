# 由 scripts/sync_skills.py 从 scripts/novel_atlas/mentions.py 生成，请勿手改。
"""实体段落提及索引（out/mentions-*.json / entity_mentions）的共享小工具。

与书根 `mentions.json`（伏笔关键词章级扫描，入口 mentions.py）无关：这里只处理
段落级 `chN:pM` 提及坐标。坐标、文件匹配与聚合口径只在这一处定义，lint、merge、
brief 三处共用。
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from .enums import MENTION_CONFIDENCES, MENTION_MATCHES

MENTION_FILE_RE = re.compile(r"^mentions-(\d+)\.json$")
MENTION_COORD_RE = re.compile(r"ch(\d+):p(\d+)")


def mention_batch_index(name) -> int | None:
    m = MENTION_FILE_RE.match(Path(str(name)).name)
    return int(m.group(1)) if m else None


def mention_batch_files(out_dir) -> list[tuple[int, Path]]:
    """out/ 下全部 mentions-NN.json → [(批号, 路径)]，按批号数值排序。"""
    d = Path(out_dir)
    if not d.is_dir():
        return []
    out = []
    for p in d.glob("mentions-*.json"):
        idx = mention_batch_index(p.name)
        if idx is not None:
            out.append((idx, p))
    return sorted(out, key=lambda x: (x[0], x[1].name))


def parse_para_coord(raw) -> tuple[int, int, str] | None:
    """严格的段落级坐标 `chN:pM`（ch、p ≥ 1）→ (ch, p, 规范化字符串)。"""
    if not isinstance(raw, str):
        return None
    m = MENTION_COORD_RE.fullmatch(raw.strip())
    if not m:
        return None
    ch, p = int(m.group(1)), int(m.group(2))
    if ch < 1 or p < 1:
        return None
    return ch, p, f"ch{ch}:p{p}"


def coord_sort_key(coord: str) -> tuple[int, int]:
    m = MENTION_COORD_RE.fullmatch(coord)
    return (int(m.group(1)), int(m.group(2))) if m else (0, 0)


def coord_chapter(coord) -> int | None:
    parsed = parse_para_coord(coord)
    return parsed[0] if parsed else None


def mention_item_coords(item: dict) -> list[str]:
    """一条提及输入的坐标并集（coords ∪ evidence.coordinate），规范化去重排序。"""
    coords = set()
    for c in item.get("coords") or []:
        parsed = parse_para_coord(c)
        if parsed:
            coords.add(parsed[2])
    for ev in item.get("evidence") or []:
        if isinstance(ev, dict):
            parsed = parse_para_coord(ev.get("coordinate"))
            if parsed:
                coords.add(parsed[2])
    return sorted(coords, key=coord_sort_key)


def aggregate_entity_mentions(pairs) -> list[dict]:
    """把 [(entity_id, mention_item)] 聚合成 entity_mentions 切片结构（只存坐标）。

    输出按实体 id、match、confidence 固定顺序排序；每项只含 match / confidence / coords。
    """
    buckets: dict[tuple[str, str, str], set[str]] = {}
    for eid, item in pairs:
        match = item.get("match")
        confidence = item.get("confidence") or "medium"
        key = (str(eid), str(match), str(confidence))
        buckets.setdefault(key, set()).update(mention_item_coords(item))
    rows: dict[str, list[dict]] = {}
    for (eid, match, confidence), coords in sorted(
            buckets.items(),
            key=lambda kv: (kv[0][0],
                            MENTION_MATCHES.index(kv[0][1]) if kv[0][1] in MENTION_MATCHES else 99,
                            MENTION_CONFIDENCES.index(kv[0][2]) if kv[0][2] in MENTION_CONFIDENCES else 99)):
        if coords:
            rows.setdefault(eid, []).append({
                "match": match, "confidence": confidence,
                "coords": sorted(coords, key=coord_sort_key),
            })
    return [{"entity": eid, "items": rows[eid]} for eid in sorted(rows)]


def entity_mention_coords(row: dict) -> set[str]:
    """一行 entity_mentions（或若干合并行）里出现的全部规范化坐标。"""
    out = set()
    for item in (row or {}).get("items") or []:
        if isinstance(item, dict):
            for c in item.get("coords") or []:
                parsed = parse_para_coord(c)
                if parsed:
                    out.add(parsed[2])
    return out


def read_mention_docs(out_dir) -> list[tuple[int, dict]]:
    """读取并按批号排序返回 [(批号, JSON 对象)]；非对象抛 SystemExit。"""
    docs = []
    for num, path in mention_batch_files(out_dir):
        try:
            doc = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as e:
            raise SystemExit(f"{path} 不是合法 JSON：{e}")
        if not isinstance(doc, dict):
            raise SystemExit(f"{path} 顶层必须是 JSON 对象")
        docs.append((num, doc))
    return docs
