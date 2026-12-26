# 由 scripts/sync_skills.py 从 scripts/novel_atlas/briefs/core.py 生成，请勿手改。
"""证据包生成、检查点引用/防剧透校验、落盘与 merge 持久化的纯规则。

- `build_pack`：只把 ≤ up_to 的证据与上一检查点摘要/状态装进证据包，不调 LLM；
- `validate_checkpoints`：全量校验输入数组，任何一条失败由调用方保证整体不写；
- `apply_briefs`：原子写书根 `entity_briefs.json` 与 `atlas/`（含 `entities[].desc_by_ch`），
  书根是持久输入源，`merge` 每次按 `id_map` 重映射重建，重跑合并不会丢简介。
"""

from __future__ import annotations

import copy
import json
import re
from pathlib import Path

from ..diagnostics import LEVEL_ERROR, Report
from ..enums import BRIEF_MODES, EVENT_KINDS
from ..evidence import EvidenceChecker
from ..mentions import entity_mention_coords, parse_para_coord
from ..refs import ENTITY_FORMS, EntityIndex
from ..spoilers import first_spoiler_mark
from ..store import ALL_DOMAINS, atomic_write_text, load_atlas, write_atlas

STORE_FILENAME = "entity_briefs.json"

CP_KEYS = {"entity", "ch", "window", "summary", "state", "events", "citations", "mode"}
CP_REQUIRED = CP_KEYS - {"mode"}
STATE_KEYS = {"ch", "label", "text", "evidence"}
EVENT_KEYS = {"ch", "kind", "text", "evidence"}


def _is_int(v) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


def _ev_coord_ch(ev) -> int | None:
    raw = ev.get("coordinate") if isinstance(ev, dict) else ev
    m = re.match(r"ch(\d+)", str(raw or ""))
    return int(m.group(1)) if m else None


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
    """生成确定性的滚动证据包（不调用 LLM）。参数或实体非法抛 ValueError。"""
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
    name_map = {e.get("id"): e.get("name") or "" for e in ents}
    realm_map = {r.get("id"): r.get("name") for r in (data.get("realms") or [])
                 if isinstance(r, dict)}

    prev = find_previous_checkpoint(data.get("entity_briefs"), eid, up_to)
    w_from = (prev["ch"] + 1) if prev else max(1, up_to - window + 1)
    w_to = up_to
    size = w_to - w_from + 1
    is_checkpoint = size > 0 and w_to % size == 0

    em_rows = [r for r in (data.get("entity_mentions") or [])
               if isinstance(r, dict) and r.get("entity") == eid]
    all_coords = set()
    alias_disguise = {"alias": set(), "disguise": set()}
    for row in em_rows:
        all_coords |= entity_mention_coords(row)
        for it in row.get("items") or []:
            m = it.get("match")
            if m in alias_disguise:
                for c in it.get("coords") or []:
                    parsed = parse_para_coord(c)
                    if parsed:
                        alias_disguise[m].add(parsed[2])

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
        rels_all = [r for r in (data.get("relations") or [])
                    if isinstance(r, dict) and (r.get("s") == eid or r.get("t") == eid)
                    and _is_int(r.get("first_ch")) and r["first_ch"] <= up_to]
        rels_all.sort(key=lambda r: (-(r.get("weight") or 0), r["first_ch"]))
        partners = []
        for r in rels_all[:5]:
            oid = r.get("t") if r.get("s") == eid else r.get("s")
            nm = name_map.get(oid)
            if nm:
                partners.append(nm)
        power_chs = {ph.get("ch") for ph in (ent_obj.get("power_history") or [])
                     if isinstance(ph, dict) and _is_int(ph.get("ch")) and w_from <= ph["ch"] <= w_to}
        pin_coords = set()
        if all_passages:
            pin_coords.add(all_passages[0]["coordinate"])
        for cset in alias_disguise.values():
            in_win = [c for c in cset if w_from <= parse_para_coord(c)[0] <= w_to]
            if in_win:
                pin_coords.add(min(in_win))

        def bucket(p):
            if all_passages and p["coordinate"] == all_passages[0]["coordinate"]:
                return 0
            if p["coordinate"] in pin_coords:
                return 1
            if p["ch"] in power_chs:
                return 2
            if any(nm in p["text"] for nm in partners):
                return 3
            return 4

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

    power_rows = []
    for ph in (ent_obj.get("power_history") or []):
        if isinstance(ph, dict) and _is_int(ph.get("ch")) and w_from <= ph["ch"] <= w_to:
            row = copy.deepcopy(ph)
            row["realm_name"] = realm_map.get(ph.get("realm"))
            power_rows.append(row)
    power_rows.sort(key=lambda r: r["ch"])

    rel_rows = []
    for r in (data.get("relations") or []):
        if not (isinstance(r, dict) and (r.get("s") == eid or r.get("t") == eid)
                and _is_int(r.get("first_ch")) and w_from <= r["first_ch"] <= w_to):
            continue
        evs = [copy.deepcopy(ev) for ev in (r.get("evidence") or [])
               if _ev_coord_ch(ev) is not None and _ev_coord_ch(ev) <= up_to]
        rel_rows.append({
            "s": r.get("s"), "t": r.get("t"),
            "s_name": name_map.get(r.get("s"), ""), "t_name": name_map.get(r.get("t"), ""),
            "type": r.get("type"), "label": r.get("label"), "first_ch": r.get("first_ch"),
            "weight": r.get("weight"), "evidence": evs,
        })
    rel_rows.sort(key=lambda r: (r["first_ch"], str(r["s"]), str(r["t"])))

    battle_rows = []
    ch_raw_by_num = {c.get("ch"): c for c in (data.get("chapters") or []) if isinstance(c, dict)}
    for c in chapters:
        raw = ch_raw_by_num.get(c["ch"]) or {}
        for b in (raw.get("battles") or []):
            if isinstance(b, dict) and (b.get("a") == eid or b.get("b") == eid):
                battle_rows.append({
                    "ch": c["ch"], "a": b.get("a"), "b": b.get("b"),
                    "a_name": name_map.get(b.get("a"), ""), "b_name": name_map.get(b.get("b"), ""),
                    "result": b.get("result"), "note": b.get("note"),
                })

    previous = None
    if prev is not None:
        previous = {"ch": prev["ch"], "summary": prev.get("summary") or "",
                    "state": copy.deepcopy(prev.get("state") or [])}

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
        "power_history": power_rows,
        "relations": rel_rows,
        "battles": battle_rows,
    }


def validate_checkpoints(data: dict, chapters_dir, items, chapters_total=None):
    """全量校验输入检查点数组；返回 (normalized_list, problems)。problems 非空即整体无效。"""
    problems: list[dict] = []

    def add(code, msg):
        problems.append({"code": code, "level": LEVEL_ERROR, "message": msg})

    if not isinstance(items, list):
        add("brief_input_invalid", "apply 输入必须是检查点 JSON 数组")
        return [], problems

    meta = data.get("meta") or {}
    if chapters_total is None and isinstance(meta.get("chapters"), int):
        chapters_total = meta["chapters"]
    checker = EvidenceChecker(Report(), chapters_total=chapters_total,
                              chapters_dir=Path(chapters_dir))

    entity_index = EntityIndex.from_entities(data.get("entities") or [])
    mention_set_by_entity: dict[str, set] = {}
    for row in data.get("entity_mentions") or []:
        if isinstance(row, dict) and row.get("entity"):
            mention_set_by_entity.setdefault(row["entity"], set()).update(entity_mention_coords(row))

    def check_evidences(where, evs, bounds, mset):
        if not isinstance(evs, list) or not evs:
            add("brief_evidence_invalid", f"{where} 的 evidence / citations 必须是非空数组")
            return []
        norm_out = []
        for i, ev in enumerate(evs):
            ew = f"{where}[{i}]"
            if not isinstance(ev, dict):
                add("brief_evidence_invalid", f"{ew} 必须是 {{coordinate, quote}} 对象")
                continue
            sub = Report()
            checker_sub = EvidenceChecker(sub, chapters_total=chapters_total,
                                          chapters_dir=Path(chapters_dir))
            got = checker_sub.check_evidence(ew, ev)
            for d in sub.items:
                code = d.detail_code or d.code
                if d.level == LEVEL_ERROR and code not in ("evidence_para_mismatch",):
                    problems.append({"code": code, "level": LEVEL_ERROR, "message": d.message})
            parsed = parse_para_coord(ev.get("coordinate"))
            if parsed is None:
                if got is not None:
                    add("brief_evidence_invalid", f"{ew} 坐标必须带段号 chN:pM")
                continue
            c_ch, c_p, canon = parsed
            if bounds and any(c_ch > b for b in bounds):
                add("brief_future_citation", f"{ew} 的 {canon} 晚于允许上界 {bounds}")
                continue
            if mset is not None and canon not in mset:
                add("brief_citation_not_mentioned", f"{ew} 的 {canon} 不在该实体的提及索引内")
                continue
            quote = ev.get("quote")
            q = re.sub(r"\s+", "", quote) if isinstance(quote, str) else ""
            paras = checker.chapter_lines(c_ch)
            para = paras[c_p - 1] if 1 <= c_p <= len(paras) else None
            if para is None or (q and q not in re.sub(r"\s+", "", para)):
                add("brief_quote_mismatch", f"{ew} 的 quote 不在 {canon} 所指段落内")
                continue
            if isinstance(quote, str):
                norm_out.append({"coordinate": canon, "quote": quote})
        return norm_out

    norm_items = []
    seen_cp: set[tuple[str, int]] = set()
    for idx, item in enumerate(items):
        where = f"checkpoints[{idx}]"
        if not isinstance(item, dict):
            add("brief_invalid_field", f"{where} 必须是 JSON 对象")
            continue
        if set(item) - CP_KEYS:
            add("brief_extra_fields", f"{where} 含未声明或全书视角字段：{sorted(set(item) - CP_KEYS)}")
        miss = CP_REQUIRED - set(item)
        if miss:
            add("brief_missing_field", f"{where} 缺少必填字段：{sorted(miss)}")

        eid = entity_index.ref(item.get("entity"), ENTITY_FORMS)
        if not eid:
            add("brief_entity_unknown", f"{where} 的 entity={item.get('entity')!r} 不是已合并实体")
        mset = mention_set_by_entity.get(eid, set()) if eid else None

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

        mode = item.get("mode", "full")
        if mode not in BRIEF_MODES:
            add("brief_invalid_field", f"{where} 的 mode 必须是 full 或 digest")

        cits_norm = check_evidences(f"{where}.citations", item.get("citations"),
                                    [ch] if ch_ok else [], mset)

        state_in = item.get("state")
        state_norm = []
        if not isinstance(state_in, list):
            add("brief_invalid_field", f"{where} 的 state 必须是数组")
        else:
            for si, st in enumerate(state_in):
                sw = f"{where}.state[{si}]"
                if not isinstance(st, dict):
                    add("brief_invalid_field", f"{sw} 必须是对象")
                    continue
                if set(st) - STATE_KEYS:
                    add("brief_extra_fields", f"{sw} 含未声明字段：{sorted(set(st) - STATE_KEYS)}")
                if STATE_KEYS - set(st):
                    add("brief_missing_field", f"{sw} 缺字段：{sorted(STATE_KEYS - set(st))}")
                s_ch = st.get("ch")
                s_ok = _is_int(s_ch) and 1 <= s_ch and (not ch_ok or s_ch <= ch)
                if not s_ok:
                    add("brief_invalid_field", f"{sw} 的 ch 必须在 1..检查点章内")
                label, text = st.get("label"), st.get("text")
                if not isinstance(label, str) or not label.strip() \
                        or not isinstance(text, str) or not text.strip():
                    add("brief_invalid_field", f"{sw} 的 label / text 必须是非空字符串")
                elif first_spoiler_mark(text):
                    add("brief_spoiler_text", f"{sw} 的 text 含回收期措辞")
                bounds = ([x for x in (s_ch if _is_int(s_ch) else None,
                                       ch if ch_ok else None) if x is not None])
                ev_norm = check_evidences(f"{sw}.evidence", st.get("evidence"), bounds, mset)
                if isinstance(s_ch, int) and isinstance(label, str) and isinstance(text, str):
                    state_norm.append({"ch": s_ch, "label": label, "text": text,
                                       "evidence": ev_norm})

        ev_in = item.get("events")
        events_norm = []
        seen_ev = set()
        if not isinstance(ev_in, list):
            add("brief_invalid_field", f"{where} 的 events 必须是数组")
        else:
            for ei, ev in enumerate(ev_in):
                ew = f"{where}.events[{ei}]"
                if not isinstance(ev, dict):
                    add("brief_invalid_field", f"{ew} 必须是对象")
                    continue
                if set(ev) - EVENT_KEYS:
                    add("brief_extra_fields", f"{ew} 含未声明字段：{sorted(set(ev) - EVENT_KEYS)}")
                if EVENT_KEYS - set(ev):
                    add("brief_missing_field", f"{ew} 缺字段：{sorted(EVENT_KEYS - set(ev))}")
                e_ch = ev.get("ch")
                e_ok = _is_int(e_ch) and e_ch >= 1 and (not ch_ok or e_ch <= ch)
                if not e_ok:
                    add("brief_invalid_field", f"{ew} 的 ch 必须在 1..检查点章内")
                kind, text = ev.get("kind"), ev.get("text")
                if kind not in EVENT_KINDS:
                    add("brief_kind_invalid", f"{ew} 的 kind 越界：{kind!r}")
                if not isinstance(text, str) or not text.strip():
                    add("brief_invalid_field", f"{ew} 的 text 必须是非空字符串")
                elif first_spoiler_mark(text):
                    add("brief_spoiler_text", f"{ew} 的 text 含回收期措辞")
                if isinstance(e_ch, int) and isinstance(text, str):
                    if (e_ch, text) in seen_ev:
                        add("brief_duplicate_event", f"{ew} 与前面的关键事件重复 (ch, text)")
                    seen_ev.add((e_ch, text))
                bounds = [x for x in (e_ch if _is_int(e_ch) else None,
                                      ch if ch_ok else None) if x is not None]
                ev_norm = check_evidences(f"{ew}.evidence", ev.get("evidence"), bounds, mset)
                if _is_int(e_ch) and kind in EVENT_KINDS and isinstance(text, str):
                    events_norm.append({"ch": e_ch, "kind": kind, "text": text,
                                        "evidence": ev_norm})

        if eid and ch_ok:
            key = (eid, ch)
            if key in seen_cp:
                add("brief_duplicate_checkpoint", f"{where} 与输入中另一检查点 (entity, ch) 重复")
            seen_cp.add(key)
            norm_items.append({
                "entity": eid, "ch": ch, "window": list(window) if w_ok else [],
                "summary": summary if isinstance(summary, str) else "",
                "state": state_norm, "events": events_norm,
                "citations": cits_norm, "mode": mode if mode in BRIEF_MODES else "full",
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
    """校验并原子写回检查点；返回 (applied_count, problems)。失败不写任何产物。"""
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
