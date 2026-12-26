# 由 scripts/sync_skills.py 从 scripts/novel_atlas/briefs/core.py 生成，请勿手改。
"""按 50 章窗口的叙事概要证据包、校验与落盘。

- `build_pack`：把 ≤ up_to 的实体相关段落原文与上一阶段概要临时装进证据包给生成侧读，
  不落盘、不调 LLM；预算超限时降级为全窗章摘要 + 关键段落。
- `validate_checkpoints`：全量校验检查点数组，任何一条失败由调用方保证整体不写；
  检查点只存 `{entity, ch, window, summary, coords?}`，**不含原文 quote 或结构化事件**。
- `apply_briefs`：原子写书根 `entity_briefs.json` 与 `atlas/`（含 `entities[].desc_by_ch`），
  书根是持久输入源，`merge` 每次按 `id_map` 重映射重建，重跑合并不会丢简介。
"""

from __future__ import annotations

import copy
import json
from pathlib import Path

from ..diagnostics import LEVEL_ERROR, Report
from ..evidence import EvidenceChecker
from ..mentions import entity_mention_coords, parse_para_coord
from ..refs import ENTITY_FORMS, EntityIndex
from ..spoilers import first_spoiler_mark
from ..store import ALL_DOMAINS, atomic_write_text, load_atlas, write_atlas

STORE_FILENAME = "entity_briefs.json"

CP_KEYS = {"entity", "ch", "window", "summary", "coords"}
CP_REQUIRED = {"entity", "ch", "window", "summary"}


def _is_int(v) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


def apply_desc_by_ch(entities: list, checkpoints: list) -> None:
    """把检查点 summary 写进对应实体的 `desc_by_ch[str(ch)]`（原地更新 entities）。"""
    by_entity: dict[str, list[dict]] = {}
    for cp in checkpoints:
        by_entity.setdefault(cp["entity"], []).append(cp)
    for e in entities or []:
        cps = by_entity.get(e.get("id"))
        if not cps:
            continue
        db = dict(e.get("desc_by_ch") or {})
        for cp in cps:
            db[str(cp["ch"])] = cp["summary"]
        e["desc_by_ch"] = {k: db[k] for k in sorted(
            db, key=lambda x: (0, int(x)) if str(x).isdigit() else (1, 0))}


def remap_briefs_for_merge(saved_briefs: list, id_map: dict, alive_ids: set) -> list[dict]:
    """重跑 merge 时按当次实体归并 id_map 重映射检查点并去重排序。"""
    merged: dict[tuple[str, int], tuple[str, dict]] = {}
    for cp in saved_briefs or []:
        if not isinstance(cp, dict):
            continue
        eid = id_map.get(cp.get("entity"), cp.get("entity"))
        if eid not in alive_ids or not _is_int(cp.get("ch")):
            continue
        item = copy.deepcopy(cp)
        item["entity"] = eid
        key = (eid, cp["ch"])
        src = str(cp.get("entity"))
        if key not in merged or src < merged[key][0]:
            merged[key] = (src, item)
    return [merged[k][1] for k in sorted(merged)]


def find_previous_checkpoint(briefs: list, eid: str, up_to: int) -> dict | None:
    cands = [cp for cp in (briefs or [])
             if isinstance(cp, dict) and cp.get("entity") == eid
             and _is_int(cp.get("ch")) and cp["ch"] < up_to]
    return max(cands, key=lambda cp: cp["ch"]) if cands else None


def find_brief_at(data: dict, entity_ref: str, cutoff: int | None = None):
    """返回 (entity_id, 该进度生效的检查点或 None)。实体引用不可解析时抛 ValueError。"""
    ents = data.get("entities") or []
    eid = EntityIndex.from_entities(ents).ref(entity_ref, ENTITY_FORMS)
    if not eid:
        raise ValueError(f"实体引用无法解析：{entity_ref!r}")
    rows = [cp for cp in (data.get("entity_briefs") or [])
            if isinstance(cp, dict) and cp.get("entity") == eid and _is_int(cp.get("ch"))]
    if cutoff is not None:
        rows = [cp for cp in rows if cp["ch"] <= cutoff]
    cp = max(rows, key=lambda c: c["ch"]) if rows else None
    return eid, cp


def build_pack(data: dict, chapters_dir, entity_ref: str, up_to: int, *,
               window: int = 50, budget_chars: int = 60000) -> dict:
    """生成确定性的滚动证据包（不调用 LLM）。参数或实体非法抛 ValueError。

    证据包只是生成侧的临时输入：包含窗口内相关段落原文与上一阶段概要，
    **不落盘到 atlas / 页面**，且不含关系/境界等结构化事件流水。
    """
    if not _is_int(up_to) or up_to < 1:
        raise ValueError("--up-to 必须是正整数")
    if not _is_int(window) or window < 1:
        raise ValueError("--window 必须是正整数")
    if not _is_int(budget_chars) or budget_chars < 1:
        raise ValueError("--budget-chars 必须是正整数")

    ents = data.get("entities") or []
    eid = EntityIndex.from_entities(ents).ref(entity_ref, ENTITY_FORMS)
    if not eid:
        raise ValueError(f"实体引用无法解析：{entity_ref!r}")
    ent_obj = next(e for e in ents if e.get("id") == eid)

    prev = find_previous_checkpoint(data.get("entity_briefs"), eid, up_to)
    w_from = (prev["ch"] + 1) if prev else max(1, up_to - window + 1)
    w_to = up_to
    size = w_to - w_from + 1
    is_checkpoint = size > 0 and w_to % size == 0

    em_rows = [r for r in (data.get("entity_mentions") or [])
               if isinstance(r, dict) and r.get("entity") == eid]
    all_coords = set()
    special_coords = {"alias": set(), "disguise": set()}
    for row in em_rows:
        all_coords |= entity_mention_coords(row)
        for it in row.get("items") or []:
            m = it.get("match")
            if m in special_coords:
                for c in it.get("coords") or []:
                    parsed = parse_para_coord(c)
                    if parsed:
                        special_coords[m].add(parsed[2])

    checker = EvidenceChecker(Report(), chapters_dir=Path(chapters_dir))
    all_passages = []
    for canon in sorted(all_coords, key=lambda s: parse_para_coord(s)[:2]):
        ch, p, _ = parse_para_coord(canon)
        if not (w_from <= ch <= w_to):
            continue
        paras = checker.chapter_lines(ch)
        if 1 <= p <= len(paras) and paras[p - 1]:
            all_passages.append({"coordinate": canon, "ch": ch, "p": p, "text": paras[p - 1]})

    total_chars = sum(len(p["text"]) for p in all_passages)
    selected = all_passages
    mode = "full"
    if total_chars > budget_chars:
        mode = "digest"
        pin_coords = set()
        if all_passages:
            pin_coords.add(all_passages[0]["coordinate"])
        for cset in special_coords.values():
            in_win = [c for c in cset if w_from <= parse_para_coord(c)[0] <= w_to]
            if in_win:
                pin_coords.add(min(in_win))

        def bucket(p):
            if all_passages and p["coordinate"] == all_passages[0]["coordinate"]:
                return 0
            if p["coordinate"] in pin_coords:
                return 1
            return 2

        chosen = []
        running = 0
        for p in sorted(all_passages, key=lambda p: (bucket(p), p["ch"], p["p"])):
            tlen = len(p["text"])
            if running + tlen <= budget_chars:
                chosen.append(p)
                running += tlen
        if not chosen and all_passages:
            chosen = [all_passages[0]]
        selected = sorted(chosen, key=lambda p: (p["ch"], p["p"]))

    chapters = [{"ch": c["ch"], "summary": c.get("summary") or ""}
                for c in (data.get("chapters") or [])
                if isinstance(c, dict) and _is_int(c.get("ch")) and w_from <= c["ch"] <= w_to]
    chapters.sort(key=lambda c: c["ch"])
    previous = None
    if prev is not None:
        previous = {"ch": prev["ch"], "summary": prev.get("summary") or ""}

    return {
        "entity": {"id": eid, "name": ent_obj.get("name") or "", "type": ent_obj.get("type"),
                   "first_ch": ent_obj.get("first_ch")},
        "up_to": up_to,
        "window": [w_from, w_to],
        "window_size": window,
        "is_checkpoint": is_checkpoint,
        "mode": mode,
        "budget_chars": budget_chars,
        "passage_chars": sum(len(p["text"]) for p in selected),
        "total_passage_chars": total_chars,
        "omitted_passages": len(all_passages) - len(selected),
        "previous": previous,
        "passages": selected,
        "chapters": chapters,
    }


def validate_checkpoints(data: dict, chapters_dir, items, chapters_total=None):
    """全量校验纯概要检查点数组；返回 (normalized_list, problems)。problems 非空即整体无效。"""
    problems: list[dict] = []

    def add(code, msg):
        problems.append({"code": code, "level": LEVEL_ERROR, "message": msg})

    if not isinstance(items, list):
        add("brief_input_invalid", "apply 输入必须是检查点 JSON 数组")
        return [], problems

    entity_index = EntityIndex.from_entities(data.get("entities") or [])
    norm_items = []
    seen_cp: set[tuple[str, int]] = set()
    for idx, item in enumerate(items):
        where = f"checkpoints[{idx}]"
        if not isinstance(item, dict):
            add("brief_invalid_field", f"{where} 必须是 JSON 对象")
            continue
        extra = set(item) - CP_KEYS
        if extra:
            add("brief_extra_fields",
                f"{where} 含未声明字段（不接受原文 quote / 事件 / 状态台账）：{sorted(extra)}")
        miss = CP_REQUIRED - set(item)
        if miss:
            add("brief_missing_field", f"{where} 缺少必填字段：{sorted(miss)}")

        eid = entity_index.ref(item.get("entity"), ENTITY_FORMS)
        if not eid:
            add("brief_entity_unknown", f"{where} 的 entity={item.get('entity')!r} 不是已合并实体")

        ch = item.get("ch")
        ch_ok = _is_int(ch) and ch > 0
        window = item.get("window")
        w_ok = (isinstance(window, list) and len(window) == 2
                and _is_int(window[0]) and _is_int(window[1]))
        boundary_ok = ch_ok and w_ok and window[0] >= 1 and window[1] == ch
        if boundary_ok:
            size = window[1] - window[0] + 1
            boundary_ok = size > 0 and ch % size == 0
        if not boundary_ok:
            add("brief_ch_not_boundary", f"{where} 的 ch/window 不是对齐的检查点边界")

        summary = item.get("summary")
        if not isinstance(summary, str) or not summary.strip():
            add("brief_invalid_field", f"{where} 的 summary 必须是非空字符串")
        elif first_spoiler_mark(summary):
            add("brief_spoiler_text", f"{where} 的 summary 含回收期措辞")

        coords_raw = item.get("coords", [])
        coords_norm = []
        if coords_raw is not None:
            if not isinstance(coords_raw, list):
                add("brief_invalid_field", f"{where} 的 coords 必须是段落号数组")
            else:
                for ci, raw_c in enumerate(coords_raw):
                    parsed = parse_para_coord(raw_c)
                    if parsed is None:
                        add("brief_coord_invalid", f"{where}.coords[{ci}] 不是合法的 chN:pM 段落号")
                        continue
                    if ch_ok and parsed[0] > ch:
                        add("brief_future_coord", f"{where}.coords[{ci}] 超过检查点章 {ch}")
                        continue
                    if parsed[2] not in coords_norm:
                        coords_norm.append(parsed[2])
                coords_norm.sort(key=lambda s: parse_para_coord(s)[:2])

        if eid and ch_ok:
            key = (eid, ch)
            if key in seen_cp:
                add("brief_duplicate_checkpoint", f"{where} 与输入中另一检查点 (entity, ch) 重复")
            seen_cp.add(key)
            norm_items.append({
                "entity": eid, "ch": ch, "window": list(window) if w_ok else [],
                "summary": summary if isinstance(summary, str) else "",
                "coords": coords_norm,
            })

    if problems:
        return [], problems
    norm_items.sort(key=lambda x: (x["entity"], x["ch"]))
    return norm_items, []


def merge_checkpoints(existing: list, incoming: list) -> list[dict]:
    by_key: dict[tuple[str, int], dict] = {}
    for cp in existing or []:
        by_key[(cp["entity"], cp["ch"])] = cp
    for cp in incoming or []:
        by_key[(cp["entity"], cp["ch"])] = cp
    return [by_key[k] for k in sorted(by_key)]


def apply_briefs(book, items):
    """校验并原子写回纯概要检查点；返回 (applied_count, problems)。失败不写任何产物。"""
    book = Path(book)
    data = load_atlas(book, ALL_DOMAINS)
    meta = data.get("meta") or {}
    chapters_total = meta.get("chapters") if isinstance(meta.get("chapters"), int) else None
    norm, problems = validate_checkpoints(data, book / "chapters", items,
                                          chapters_total=chapters_total)
    if problems:
        return 0, problems

    root_path = book / STORE_FILENAME
    existing = (json.loads(root_path.read_text(encoding="utf-8"))
                if root_path.is_file() else list(data.get("entity_briefs") or []))
    if not isinstance(existing, list):
        raise SystemExit(f"{root_path} 必须是检查点数组；请先修复该文件再运行 apply")

    merged = merge_checkpoints(existing, norm)
    new_data = copy.deepcopy(data)
    new_data["entity_briefs"] = merged
    apply_desc_by_ch(new_data.get("entities") or [], merged)

    old_root = root_path.read_bytes() if root_path.is_file() else None
    atomic_write_text(root_path, json.dumps(merged, ensure_ascii=False, indent=1) + "\n",
                      encoding="utf-8", newline="\n")
    try:
        write_atlas(book, new_data)
    except BaseException:
        if old_root is None:
            if root_path.exists():
                root_path.unlink()
        else:
            atomic_write_text(root_path, old_root.decode("utf-8"), encoding="utf-8", newline="\n")
        raise
    return len(norm), []
