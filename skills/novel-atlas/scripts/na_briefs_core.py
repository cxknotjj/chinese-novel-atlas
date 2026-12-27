# 由 scripts/sync_skills.py 从 scripts/novel_atlas/briefs/core.py 生成，请勿手改。
"""按 50 章窗口的叙事概要证据包、校验与落盘。

- `build_pack`：把 ≤ up_to 的实体相关段落原文与上一阶段概要临时装进证据包给生成侧读，
  不落盘、不调 LLM；预算超限时降级为全窗章摘要 + 关键段落。
- `validate_checkpoints`：全量校验检查点数组，任何一条失败由调用方保证整体不写；
  检查点只存 `{entity, ch, window, summary, coords?}`，**不含原文 quote 或结构化事件**。
- `apply_briefs`：原子写书根 `entity_briefs.json` 与 `atlas/`（只维护 `entity_briefs` 切片），
  书根是持久输入源，`merge` 每次按 `id_map` 重映射重建，重跑合并不会丢生平。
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
TARGETS_FILENAME = "bio_targets.json"
TARGETS_SCHEMA = "bio-targets/1"

CP_KEYS = {"entity", "ch", "window", "summary", "coords"}
CP_REQUIRED = {"entity", "ch", "window", "summary"}
PROFILE_KEYS = {"entity", "desc", "desc_by_ch", "briefs"}
PROFILE_REQUIRED = {"entity", "desc"}
PROFILE_MAX_CHARS = 150


def _is_int(v) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


def split_brief_store(items) -> tuple[list[dict], list[dict]]:
    """拆分书根 entity_briefs.json：返回 (检查点记录, 人物介绍 profile 记录)。"""
    if not isinstance(items, list):
        raise SystemExit("entity_briefs.json 必须是数组")
    checkpoints, profiles = [], []
    for item in items:
        if not isinstance(item, dict):
            raise SystemExit("entity_briefs.json 数组元素必须是对象")
        if "desc" in item:
            profiles.append(item)
        else:
            checkpoints.append(item)
    return checkpoints, profiles


def merge_profiles(existing: list, incoming: list) -> list[dict]:
    """按 entity 合并 profile 记录（新记录覆盖旧记录），按 entity 排序。

    `desc_by_ch` 随 profile 保存；新记录未提供时沿用已有记录的快照。
    """
    by_entity: dict[str, dict] = {}
    for item in (existing or []) + (incoming or []):
        if not isinstance(item, dict):
            continue
        eid = item.get("entity")
        desc = item.get("desc")
        if not isinstance(eid, str) or not eid or not isinstance(desc, str) or not desc.strip():
            continue
        rec = {"entity": eid, "desc": desc}
        dbc = item.get("desc_by_ch")
        if isinstance(dbc, dict) and dbc:
            rec["desc_by_ch"] = dict(dbc)
        elif eid in by_entity and "desc_by_ch" in by_entity[eid]:
            rec["desc_by_ch"] = by_entity[eid]["desc_by_ch"]
        by_entity[eid] = rec
    return [by_entity[eid] for eid in sorted(by_entity)]


def serialize_brief_store(checkpoints: list, profiles: list) -> str:
    """书根 entity_briefs.json 的统一序列化：检查点在前、profile 在后。"""
    records = list(checkpoints or []) + merge_profiles(profiles or [], [])
    return json.dumps(records, ensure_ascii=False, indent=1) + "\n"


def read_bio_targets(book) -> list[str] | None:
    """读书根 bio_targets.json；不存在返回 None。坏格式直接停。"""
    p = Path(book) / TARGETS_FILENAME
    if not p.is_file():
        return None
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise SystemExit(f"{p} 不是合法 JSON：{e}")
    if not isinstance(data, dict) or data.get("schema") != TARGETS_SCHEMA:
        raise SystemExit(f'{p} 顶层应为 {{"schema": "{TARGETS_SCHEMA}", "entities": [...]}}')
    ents = data.get("entities")
    if not isinstance(ents, list) or any(not isinstance(x, str) or not x.strip() for x in ents):
        raise SystemExit(f"{p} 的 entities 应为非空字符串数组")
    return [x.strip() for x in ents]


def write_bio_targets(book, refs) -> None:
    """把目标角色名单写入书根 bio_targets.json。"""
    p = Path(book) / TARGETS_FILENAME
    payload = {"schema": TARGETS_SCHEMA, "entities": list(refs or [])}
    atomic_write_text(p, json.dumps(payload, ensure_ascii=False, indent=1) + "\n",
                      encoding="utf-8", newline="\n")


def resolve_character_refs(data: dict, refs) -> tuple[list[str], list[str]]:
    """把目标角色引用解析为 character 实体 id；返回 (ids, errors)。"""
    ents = data.get("entities") or []
    index = EntityIndex.from_entities(ents)
    by_id = {e.get("id"): e for e in ents}
    ids, errors, seen = [], [], set()
    for ref in refs or []:
        eid = index.ref(ref, ENTITY_FORMS)
        if not eid:
            errors.append(f"实体引用无法解析：{ref!r}")
            continue
        ent = by_id.get(eid) or {}
        if ent.get("type") != "character":
            errors.append(f"{ent.get('name') or ref} 不是 character 实体（type={ent.get('type')}）")
            continue
        if eid not in seen:
            seen.add(eid)
            ids.append(eid)
    return ids, errors


def load_target_ids(book, data: dict) -> set[str] | None:
    """读 bio_targets.json 并解析为实体 id 集合；未配置返回 None。"""
    refs = read_bio_targets(book)
    if refs is None:
        return None
    ids, errors = resolve_character_refs(data, refs)
    if errors:
        raise SystemExit(f"{TARGETS_FILENAME} 目标角色有问题：" + "；".join(errors))
    return set(ids)


def remap_profiles_for_merge(profiles: list, id_map: dict, alive_ids: set) -> list[dict]:
    """重跑 merge 时按 id_map 重映射人物介绍与 desc_by_ch 并去重。"""
    merged: dict[str, dict] = {}
    for item in profiles or []:
        if not isinstance(item, dict):
            continue
        eid = id_map.get(item.get("entity"), item.get("entity"))
        if eid not in alive_ids:
            continue
        desc = item.get("desc")
        if not isinstance(desc, str) or not desc.strip():
            continue
        rec = {"entity": eid, "desc": desc}
        dbc = item.get("desc_by_ch")
        if isinstance(dbc, dict) and dbc:
            rec["desc_by_ch"] = copy.deepcopy(dbc)
        elif eid in merged and "desc_by_ch" in merged[eid]:
            rec["desc_by_ch"] = merged[eid]["desc_by_ch"]
        merged[eid] = rec
    return [merged[eid] for eid in sorted(merged)]


def apply_profiles_to_entities(entities: list, profiles: list) -> None:
    """把 profile 记录的 desc / desc_by_ch 覆盖写进对应实体（原地修改 entities）。"""
    by_entity: dict[str, dict] = {}
    for p in profiles or []:
        if not isinstance(p, dict) or not p.get("entity") or not isinstance(p.get("desc"), str):
            continue
        rec = {"desc": p["desc"]}
        dbc = p.get("desc_by_ch")
        if isinstance(dbc, dict) and dbc:
            rec["desc_by_ch"] = copy.deepcopy(dbc)
        by_entity[p["entity"]] = rec
    for e in entities or []:
        rec = by_entity.get(e.get("id"))
        if rec is None:
            continue
        e["desc"] = rec["desc"]
        if "desc_by_ch" in rec:
            e["desc_by_ch"] = copy.deepcopy(rec["desc_by_ch"])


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


def validate_checkpoints(data: dict, chapters_dir, items, chapters_total=None,
                         allowed_ids=None):
    """全量校验纯概要检查点数组；返回 (normalized_list, problems)。problems 非空即整体无效。"""
    problems: list[dict] = []

    def add(code, msg):
        problems.append({"code": code, "level": LEVEL_ERROR, "message": msg})

    if not isinstance(items, list):
        add("brief_input_invalid", "apply 输入必须是检查点 JSON 数组")
        return [], problems

    entities = data.get("entities") or []
    entity_index = EntityIndex.from_entities(entities)
    entity_by_id = {e.get("id"): e for e in entities}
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
        else:
            ent = entity_by_id.get(eid) or {}
            if ent.get("type") != "character":
                add("brief_entity_not_character",
                    f"{where} 只支持 character 实体：{item.get('entity')!r}")
            if allowed_ids is not None and eid not in allowed_ids:
                add("brief_entity_not_target",
                    f"{where} 的 {ent.get('name') or eid} 不在 {TARGETS_FILENAME} 目标名单内")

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
    """校验并原子写回纯概要检查点；保留已有 profile 记录。返回 (applied_count, problems)。"""
    book = Path(book)
    data = load_atlas(book, ALL_DOMAINS)
    meta = data.get("meta") or {}
    chapters_total = meta.get("chapters") if isinstance(meta.get("chapters"), int) else None
    target_ids = load_target_ids(book, data)
    norm, problems = validate_checkpoints(data, book / "chapters", items,
                                          chapters_total=chapters_total,
                                          allowed_ids=target_ids)
    if problems:
        return 0, problems

    root_path = book / STORE_FILENAME
    existing = (json.loads(root_path.read_text(encoding="utf-8"))
                if root_path.is_file() else list(data.get("entity_briefs") or []))
    if not isinstance(existing, list):
        raise SystemExit(f"{root_path} 必须是检查点数组；请先修复该文件再运行 apply")
    checkpoints, profiles = split_brief_store(existing)
    merged = merge_checkpoints(checkpoints, norm)
    profiles = merge_profiles(profiles, [])
    new_data = copy.deepcopy(data)
    new_data["entity_briefs"] = merged
    apply_profiles_to_entities(new_data.get("entities") or [], profiles)

    old_root = root_path.read_bytes() if root_path.is_file() else None
    atomic_write_text(root_path, serialize_brief_store(merged, profiles),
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


def validate_profiles(data: dict, items, allowed_ids=None, chapters_total=None,
                      chapters_dir=None):
    """校验人物档案数组；返回 (normalized_list, problems)。

    每项必填 `{entity, desc}`，可选 `desc_by_ch`（按章简介快照）与 `briefs`
    （生平检查点数组，实体必须与当前记录一致）。
    """
    problems: list[dict] = []

    def add(code, msg):
        problems.append({"code": code, "level": LEVEL_ERROR, "message": msg})

    if not isinstance(items, list):
        add("profile_input_invalid", "profile apply 输入必须是人物档案 JSON 数组")
        return [], problems

    entities = data.get("entities") or []
    index = EntityIndex.from_entities(entities)
    by_id = {e.get("id"): e for e in entities}
    norm_items, seen = [], set()
    for idx, item in enumerate(items):
        where = f"profiles[{idx}]"
        if not isinstance(item, dict):
            add("profile_invalid_field", f"{where} 必须是 JSON 对象")
            continue
        extra = set(item) - PROFILE_KEYS
        if extra:
            add("profile_extra_fields", f"{where} 含未声明字段：{sorted(extra)}")
        miss = PROFILE_REQUIRED - set(item)
        if miss:
            add("profile_missing_field", f"{where} 缺少必填字段：{sorted(miss)}")
        eid = index.ref(item.get("entity"), ENTITY_FORMS)
        ent = {}
        if not eid:
            add("profile_entity_unknown", f"{where} 的 entity={item.get('entity')!r} 不是已合并实体")
        else:
            ent = by_id.get(eid) or {}
            if ent.get("type") != "character":
                add("profile_entity_not_character",
                    f"{where} 只支持 character 实体：{item.get('entity')!r}")
            if allowed_ids is not None and eid not in allowed_ids:
                add("profile_entity_not_target",
                    f"{where} 的 {ent.get('name') or eid} 不在 {TARGETS_FILENAME} 目标名单内")
        desc = item.get("desc")
        if not isinstance(desc, str) or not desc.strip():
            add("profile_invalid_field", f"{where} 的 desc 必须是非空字符串")
        else:
            if len(desc.strip()) > PROFILE_MAX_CHARS:
                add("profile_desc_too_long",
                    f"{where} 的 desc 超过 {PROFILE_MAX_CHARS} 字（{len(desc.strip())} 字）")
            if first_spoiler_mark(desc):
                add("profile_spoiler_text", f"{where} 的 desc 含回收期措辞")

        norm_dbc = None
        if "desc_by_ch" in item:
            raw_dbc = item.get("desc_by_ch")
            if not isinstance(raw_dbc, dict) or not raw_dbc:
                add("profile_desc_by_ch_invalid",
                    f"{where} 的 desc_by_ch 必须是非空的章号→简介对象")
            else:
                parsed = {}
                first_ch = ent.get("first_ch")
                for key, val in raw_dbc.items():
                    if (not isinstance(key, str) or not key.isascii() or not key.isdigit()
                            or int(key) <= 0 or key != str(int(key))):
                        add("profile_desc_by_ch_key_invalid",
                            f"{where} 的 desc_by_ch 键 {key!r} 不是正章号")
                        continue
                    ch = int(key)
                    if _is_int(first_ch) and ch < first_ch:
                        add("profile_desc_by_ch_before_first",
                            f"{where} 的 desc_by_ch 键 {key} 早于实体首现章 {first_ch}")
                        continue
                    if _is_int(chapters_total) and ch > chapters_total:
                        add("profile_desc_by_ch_future",
                            f"{where} 的 desc_by_ch 键 {key} 超过总章数 {chapters_total}")
                        continue
                    if not isinstance(val, str) or not val.strip():
                        add("profile_desc_by_ch_empty",
                            f"{where} 的 desc_by_ch[{key}] 必须是非空字符串")
                        continue
                    if first_spoiler_mark(val):
                        add("profile_desc_by_ch_spoiler",
                            f"{where} 的 desc_by_ch[{key}] 含回收期措辞")
                        continue
                    parsed[str(ch)] = val.strip()
                if parsed:
                    norm_dbc = {k: parsed[k] for k in sorted(parsed, key=int)}

        norm_briefs = None
        if "briefs" in item:
            raw_briefs = item.get("briefs")
            briefs_norm, brief_problems = validate_checkpoints(
                data, chapters_dir, raw_briefs,
                chapters_total=chapters_total, allowed_ids=allowed_ids)
            if brief_problems:
                problems.extend(brief_problems)
            elif raw_briefs:
                if eid:
                    for nb in briefs_norm:
                        if nb["entity"] != eid:
                            add("profile_briefs_entity_mismatch",
                                f"{where} 的 briefs 含其他实体 {nb['entity']}，"
                                f"必须与档案实体 {eid} 一致")
                norm_briefs = briefs_norm

        if eid and isinstance(desc, str) and desc.strip():
            if eid in seen:
                add("profile_duplicate_entity", f"{where} 与输入中另一人物档案实体重复：{eid}")
            seen.add(eid)
            rec = {"entity": eid, "desc": desc.strip()}
            if norm_dbc is not None:
                rec["desc_by_ch"] = norm_dbc
            if norm_briefs:
                rec["briefs"] = norm_briefs
            norm_items.append(rec)

    if problems:
        return [], problems
    norm_items.sort(key=lambda x: x["entity"])
    return norm_items, []


def apply_profiles(book, items):
    """校验并原子写回人物档案（desc / desc_by_ch / 可选 briefs）。

    写回书根 `entity_briefs.json`（profile 记录 + 合并后的检查点）与 `atlas/`
    （实体 desc / desc_by_ch、entity_briefs 检查点切片）；任一校验失败不写任何文件。
    """
    book = Path(book)
    data = load_atlas(book, ALL_DOMAINS)
    meta = data.get("meta") or {}
    chapters_total = meta.get("chapters") if isinstance(meta.get("chapters"), int) else None
    target_ids = load_target_ids(book, data)
    norm, problems = validate_profiles(
        data, items, allowed_ids=target_ids, chapters_total=chapters_total,
        chapters_dir=book / "chapters")
    if problems:
        return 0, problems

    root_path = book / STORE_FILENAME
    existing = (json.loads(root_path.read_text(encoding="utf-8"))
                if root_path.is_file() else list(data.get("entity_briefs") or []))
    if not isinstance(existing, list):
        raise SystemExit(f"{root_path} 必须是检查点/人物档案数组；请先修复该文件再运行 apply")
    checkpoints, profiles = split_brief_store(existing)
    merged_profiles = merge_profiles(profiles, norm)
    incoming_briefs = [b for item in norm for b in (item.get("briefs") or [])]
    merged_checkpoints = merge_checkpoints(checkpoints, incoming_briefs)
    new_data = copy.deepcopy(data)
    apply_profiles_to_entities(new_data.get("entities") or [], merged_profiles)
    if merged_checkpoints:
        new_data["entity_briefs"] = merged_checkpoints

    old_root = root_path.read_bytes() if root_path.is_file() else None
    atomic_write_text(root_path, serialize_brief_store(merged_checkpoints, merged_profiles),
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


def build_profile_pack(data: dict, entity_ref: str) -> dict:
    """给 agent 写完整版人物介绍与按章简介的确定性证据包（不调用 LLM）。"""
    ents = data.get("entities") or []
    index = EntityIndex.from_entities(ents)
    eid = index.ref(entity_ref, ENTITY_FORMS)
    if not eid:
        raise ValueError(f"实体引用无法解析：{entity_ref!r}")
    by_id = {e.get("id"): e for e in ents}
    ent = by_id.get(eid) or {}
    if ent.get("type") != "character":
        raise ValueError(f"只支持 character 实体：{entity_ref!r}")
    briefs = []
    for cp in data.get("entity_briefs") or []:
        if isinstance(cp, dict) and cp.get("entity") == eid and _is_int(cp.get("ch")):
            briefs.append({"ch": cp["ch"], "window": cp.get("window"),
                           "summary": cp.get("summary") or "",
                           "coords": list(cp.get("coords") or [])})
    briefs.sort(key=lambda x: x["ch"])
    relations = []
    for r in data.get("relations") or []:
        if not isinstance(r, dict):
            continue
        if r.get("s") == eid:
            other = r.get("t")
        elif r.get("t") == eid:
            other = r.get("s")
        else:
            continue
        o = by_id.get(other) or {}
        relations.append({"other": o.get("name") or other, "type": r.get("type"),
                          "label": r.get("label"), "first_ch": r.get("first_ch")})
    relations.sort(key=lambda x: (x.get("first_ch") if _is_int(x.get("first_ch")) else 10 ** 9,
                                  str(x.get("other") or "")))
    power_history = sorted(
        (p for p in ent.get("power_history") or [] if isinstance(p, dict)),
        key=lambda p: p.get("ch") if _is_int(p.get("ch")) else 0)
    return {
        "entity": {
            "id": eid, "name": ent.get("name"), "type": ent.get("type"),
            "group": ent.get("group"), "first_ch": ent.get("first_ch"),
            "last_ch": ent.get("last_ch"), "aliases": ent.get("aliases") or [],
            "desc": ent.get("desc") or "",
            "desc_by_ch": dict(ent.get("desc_by_ch") or {}),
        },
        "briefs": briefs,
        "attrs": ent.get("attrs") or {},
        "lore": ent.get("lore") or {},
        "power_history": power_history,
        "relations": relations,
        "max_chapter": (data.get("meta") or {}).get("chapters") or 0,
    }
