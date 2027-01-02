# 由 scripts/sync_skills.py 从 scripts/novel_atlas/merge/pipeline.py 生成，请勿手改。
"""合并管线：把书目录的输入组装成 atlas/ 切片（经 merge.py 调用）。

输入不只有批次：out/batch-*.json（实体/关系/章节/伏笔/地点/设定/境界）、
chunk-meta.json（章号/字数/卷目）、realms.json（境界体系）、spatial.json
（地点与地图）、mentions.json（最后提及章）、front-matter.txt / meta.json
（书身份）、chapters/（合并前 lint）与源文件（chars_full）。任一变化都会
改变输出。`atlas/` 是这些输入的派生物，每次整体重写，不读旧内容。

这里只负责编排；各域规则放在同目录的独立模块，CLI 由 merge.py 负责。
"""

import copy
import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path

from ..attrs_rules import attach_attrs_by_ch, clean_batches, load_rules
from ..batches import batch_index, batch_sort_key, load_batches, plan_of
from ..book import read_meta
from ..brief_batches import (brief_targets, collect_brief_entries,  # noqa: E402
                             is_legacy_brief_book, read_brief_docs)
from ..briefs import (STORE_FILENAME, apply_profiles_to_entities,
                      remap_profiles_for_merge, serialize_brief_store,
                      split_brief_store)
from ..collections import apply_declaration, load_declaration, snapshot as collections_snapshot
from ..lint import (add_entity_keys, check as _lint_check,
                    check_brief_batch as _briefs_lint,
                    check_brief_missing as _briefs_missing_lint,
                    check_cross_batch as _cross_check,
                    check_mentions as _mentions_lint)
from ..mentions import read_mention_docs
from ..refs import EntityIndex
from ..sources import (count_chars, find_source_file, parse_blurb,
                       parse_front_matter, parse_source_name)
from .briefs import combine_brief_records, merge_analysis_briefs, strip_residual_desc
from .chapters import build_volumes, merge_chapters
from .cleanup import (drop_dangling_relations, drop_self_battles,
                      drop_unknown_chapter_refs, repair_entity_parents)
from .concepts import merge_concepts, prune_concept_duplicates
from .entities import merge_entities, normalize_groups
from .foreshadows import (OVERRIDES_FILE, ForeshadowOverrideError,
                          apply_foreshadow_overrides, apply_status,
                          attach_mentions, merge_foreshadows)
from .frequency import collect_candidate_names, count_name_mentions, read_chapter_texts
from .places import apply_place_overrides, merge_places, read_place_overrides
from .realms import (PENDING_FILE, apply_pending, apply_power_history, collect_pending,
                     load_realms, merge_pending, order_power_history, pending_status,
                     read_pending, view_index, write_pending)
from .mentions import merge_mentions
from .relations import merge_relations
from .spatial import load_spatial


def content_stamp(data):
    """按最终数据算稳定指纹（sha256 前 16 位），替代每次合并都变的时间戳。"""
    raw = json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def _ch_range(batch):
    chs = [c.get("ch") for c in (batch.get("chapters") or [])
           if isinstance(c.get("ch"), int)]
    return [min(chs), max(chs)] if chs else None


def _write_progress(root, batch_dir, batches, cm, stamp=""):
    """记录每批状态，供 agent 判断续跑点，不再靠 ls out/。"""
    now = stamp or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    done = {name: _ch_range(b) for name, b in batches}
    rows = []
    for f in sorted(batch_dir.glob("batch-*.json"), key=batch_sort_key):
        status = "failed" if f.name.endswith(".failed.json") else (
            "done" if f.name in done else "pending")
        rng = done.get(f.name)
        if rng is None and status == "pending":
            try:
                rng = _ch_range(json.loads(f.read_text(encoding="utf-8")))
            except (OSError, json.JSONDecodeError):
                rng = None
        rows.append({"batch": f.stem, "ch_range": rng, "status": status,
                     "at": now if status == "done" else None})
    # chunk-meta 里有全部章号时，按同一分批划分把尚未写出的批次也列为 pending。
    covered = set()
    for row in rows:
        if row["ch_range"]:
            covered.update(range(row["ch_range"][0], row["ch_range"][1] + 1))
    plan = plan_of(cm)
    for idx, (start, end, _chars) in enumerate(plan.batches, 1):
        if any(ch in covered for ch in range(start, end + 1)):
            continue
        rows.append({"batch": f"batch-{idx:02d}",
                     "ch_range": [start, end], "status": "pending", "at": None})
    rows.sort(key=lambda r: batch_sort_key(r["batch"]))
    (root / "progress.json").write_text(
        json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")


def merge_book(root, *, out="", batches="", title="", author="", genre="未标注",
               platform="", status="完结", elapsed=0, allow_lint_errors=False):
    """读输入、写 atlas/ 与 merge-log.json，返回 (data, log, out, stats, brief_update)。

    `out` 只决定 merge-log.json 的父目录；atlas/ 与 progress.json 固定写在 root。
    `brief_update` 为 None 或 `(书根 entity_briefs.json 路径, 待写文本)`：有新式
    `out/briefs-NN.json` 时由调用方原子写回书根并负责失败回滚。
    """
    root = Path(root)
    if batches:
        bd = Path(batches)
        batch_dir = bd if bd.is_absolute() else root / bd
    else:
        batch_dir = root / "out"
    batches = load_batches(batch_dir)
    print(f"读入 {len(batches)} 个批次（{batch_dir}）")
    chapters_dir = root / "chapters"
    has_hook_p = any(
        isinstance(c, dict) and c.get("hook_p") is not None
        for _name, b in batches for c in (b.get("chapters") or []))
    if has_hook_p and not chapters_dir.is_dir():
        print("含 hook_p 的批次需要 chapters/ 原文回填 hook_evidence，"
              f"但找不到 {chapters_dir}；请保留 chapters/ 或删掉 hook_p 后重跑")
        raise SystemExit(1)
    brief_docs = read_brief_docs(batch_dir)
    if brief_docs:
        print(f"读入 {len(brief_docs)} 个首现简介批次（{batch_dir}）")

    cm_path = root / "chunk-meta.json"
    cm = json.loads(cm_path.read_text(encoding="utf-8")) if cm_path.exists() else {}
    declaration = load_declaration(root)
    if declaration and declaration.get("collections"):
        print(f"读入图鉴声明 {len(declaration['collections'])} 个（collections.json）")
    rules = load_rules(root)
    if rules:
        print(f"读入属性键词表（{rules.get('schema')}）：规范键 {len(rules.get('canon') or [])} 个 / "
              f"临时键 {len(rules.get('transient') or [])} 个")

    # 合并前复查每批：lint_batch 的 error 直接拒绝合并（--allow-lint-errors 才放行）。
    # 只报 error，warning 不拦。跨批检查不随 --allow-lint-errors 放行。
    #
    # 这里不做 try/except：以前包不在 sys.path 上时 import 失败，except 把两个
    # 检查函数一起置空，整本书的批次复查与跨批检查就被静默跳过——用户看到的
    # 只是「合并成功」，看不出门禁根本没跑。装坏了就该在启动时看到堆栈。
    cross_errs, cross_warns = _cross_check(batches)
    if cross_warns:
        print(f"跨批检查：{len(cross_warns)} 条提示")
        for w in cross_warns[:5]:
            print(f"  ! {w}")
    if cross_errs:
        print(f"跨批检查未通过：{len(cross_errs)} 条错误")
        for e in cross_errs[:10]:
            print(f"  ✗ {e}")
        print("  按提示改批次后重跑；这些错误不能用 --allow-lint-errors 跳过。")
        raise SystemExit(1)
    # 关系端点允许引用前面批次建立的实体（batch_template 的口径）：先汇总
    # 全部可引用 id/正名。留空 id 的派生 id 与唯一正名都要算进来，不能只收
    # 字面 id，否则自检会比后面的端点解析更严。
    known = EntityIndex.from_batches(batches)
    problems = []
    prior_entities = {}   # 前面批次见过的 (正名, type) → 有效 id，泛称 id 规则用
    for name, batch in batches:
        errs, _ = _lint_check(
            batch, cm, chapters_dir if chapters_dir.is_dir() else None,
            None, known=known, declaration=declaration, attrs_rules=rules,
            prior_entities=prior_entities)
        if errs:
            problems.append((name, errs))
        add_entity_keys(prior_entities, batch)

    # 提及批次 mentions-NN.json：缺失不阻塞合并；存在的走与 lint_batch 同一套复查。
    mention_docs = read_mention_docs(batch_dir)
    for mnum, mdoc in mention_docs:
        entities_upto = [e for name, b in batches if (batch_index(name) or 0) <= mnum
                         for e in (b.get("entities") or []) if isinstance(e, dict)]
        errs, _ = _mentions_lint(
            mdoc, cm, chapters_dir if chapters_dir.is_dir() else None, None,
            known=known, entities=entities_upto, batch_index=mnum)
        if errs:
            problems.append((f"mentions-{mnum}.json", errs))

    # 首现简介批次 briefs-NN.json：与主批次同套 lint 规则，有 error 拒绝合并。
    # 本批有首现条目但整份 briefs-NN.json 缺失时同样报 error（legacy 书除外）。
    brief_nums = {num for num, _name, _doc in brief_docs}
    known_all = EntityIndex.from_batches(batches, include_domains=True)
    all_entries = collect_brief_entries(batches)
    for bnum, bname, bdoc in brief_docs:
        errs, _ = _briefs_lint(
            bdoc, cm, chapters_dir if chapters_dir.is_dir() else None, None,
            known=known_all, entries=all_entries, batch_index=bnum)
        if errs:
            problems.append((bname, errs))
    if not is_legacy_brief_book(batches, bool(brief_docs)):
        for bnum, targets in sorted(brief_targets(batches, cm).items()):
            if bnum in brief_nums or not targets:
                continue
            errs = _briefs_missing_lint(all_entries, bnum, meta=cm)
            if errs:
                problems.append((f"briefs-{bnum:02d}.json", errs))
    if problems:
        if allow_lint_errors:
            print(f"批次复查：{len(problems)} 个批次有 lint error，"
                  "按 --allow-lint-errors 继续合并")
        else:
            print(f"合并前复查：{len(problems)} 个批次有 lint error，已拒绝合并")
            for name, errs in problems:
                print(f"  {name}")
                for e in errs[:5]:
                    print(f"    - {e}")
            print("  修好批次后重跑；确需强行合并加 --allow-lint-errors")
            raise SystemExit(1)
    # 新式批次（同批号有 briefs-NN.json）残留的 desc 不再进产物；存量老批次没有
    # briefs 文件时保留既有 desc 合并，避免把已分析书的全书简介一次清空。
    brief_nums = {num for num, _name, _doc in brief_docs}
    if brief_nums:
        stripped = strip_residual_desc(batches, brief_nums)
        if stripped:
            print(f"  清理残留 desc {stripped} 条（已有 briefs-NN.json 的批次）")
    ov_path = root / "merge_overrides.json"
    overrides = json.loads(ov_path.read_text(encoding="utf-8")) if ov_path.exists() else {}
    if overrides:
        print(f"读入归并覆盖 {ov_path.name}")

    # 属性键词表：在批次进入 absorb() 前剔除临时键与未声明键，
    # 之后的「同键新值覆盖旧值」按批次顺序自然得到最新值。
    if rules:
        batches = clean_batches(batches, rules)
        # merge_entities 的 absorb 会就地改实体 attrs；派生按章快照要用合并前的批次，
        # 先留一份干净的副本（否则早期快照会被后批的新值覆盖）。
        snap_batches = copy.deepcopy(batches)

    name_freqs = None
    if chapters_dir.is_dir():
        candidate_names = collect_candidate_names(batches)
        chapter_texts = read_chapter_texts(chapters_dir)
        if candidate_names and chapter_texts:
            name_freqs = count_name_mentions(chapter_texts, candidate_names)
            print(f"  全文提及频次统计 {len(name_freqs)} 个称呼（chapters/）")

    ents, id_map, name_map, merge_log = merge_entities(
        batches, overrides, generated_at="pending", with_names=True,
        name_freqs=name_freqs)
    ents = normalize_groups(ents)
    # 合并阶段的引用索引：旧 id → 最终 id，正名 → 最终 id（歧义不猜）。
    index = EntityIndex.from_name_map(id_map, name_map)
    if rules:
        n_snap = attach_attrs_by_ch(ents, snap_batches, rules, id_map, name_map, meta=cm)
        if n_snap:
            print(f"  按章属性快照 {n_snap} 个实体（attrs.rules.txt）")
    rels = merge_relations(batches, index)
    # 伏笔先合并：章节的 new_foreshadows 要用它的「旧 id → 最终 id」映射。
    fores, foreshadow_map = merge_foreshadows(
        batches, taken_ids={e["id"] for e in ents}, with_map=True)
    chaps = merge_chapters(batches, cm, index, foreshadow_map, chapters_dir)
    places = merge_places(
        batches,
        taken_ids={e["id"] for e in ents} | {f["id"] for f in fores},
        entity_names={e["id"]: e["name"] for e in ents},
    )
    # 地点 level 审计的人工结论优先级最高（阶段 7 写，merge 每次读回）。
    place_overrides = read_place_overrides(root)
    overridden = apply_place_overrides(places, place_overrides)
    if overridden:
        print(f"  地点 level 人工结论 {overridden} 条（来自 place_levels.overrides.json）")

    # 人工证据化空间数据：补充地点（id 已存在则跳过，不覆盖批次抽取结果），
    # 空间关系原样挂到顶层；无 spatial.json 时关系为空 list，字段保持存在。
    extra_places, spatial_relations, map_layout = load_spatial(root)
    place_ids = {p["id"] for p in places}
    spatial_places_added = 0
    for p in extra_places:
        pid = p.get("id")
        if not pid:
            print(f"  空间地点缺少 id，已跳过：{str(p)[:60]}")
            continue
        if pid in place_ids:
            print(f"  空间地点冲突跳过：{pid} 已存在，不覆盖已有地点")
            continue
        places.append(dict(p))
        place_ids.add(pid)
        spatial_places_added += 1

    concepts = merge_concepts(
        batches,
        taken_ids={e["id"] for e in ents} | {f["id"] for f in fores}
        | {p["id"] for p in places},
    )
    ents, pruned = prune_concept_duplicates(ents, rels, concepts)
    if pruned:
        print(f"  清理与设定重复的器物 {pruned} 个")
    # 旧字段清理：desc_safe / attrs_safe / desc_by_ch 已从契约移除，存量批次里的残留不进产物。
    for item in ents + places + concepts:
        item.pop("desc_safe", None)
        item.pop("attrs_safe", None)
        item.pop("desc_by_ch", None)
    if declaration and declaration.get("collections"):
        col_stats = apply_declaration(ents, concepts, declaration)
        if col_stats["assigned"]:
            print(f"  图鉴 assign 补入 {col_stats['assigned']} 条")
        if col_stats["aliases_normalized"]:
            print(f"  图鉴字段旧键归一 {col_stats['aliases_normalized']} 处")
        for miss in col_stats["assign_missing"][:5]:
            print(f"  ⚠ assign 找不到条目：{miss}")
    merge_log["summary"]["entity_merge_output"] = merge_log["summary"]["output_entities"]
    merge_log["summary"]["pruned_item_concepts"] = pruned
    merge_log["summary"]["output_entities"] = len(ents)
    realms, families, excluded_realms, realm_ph = load_realms(root, batches)
    # 体系里没有的境界名先收进清单，再按清单里的结论处理时间线。没有结论的不进
    # atlas/：否则要等 validate 到最后才报「境界不在体系中」，而那时已经没法补救。
    found = collect_pending(batches, realms, excluded_realms)
    pending = merge_pending(read_pending(root), found)
    write_pending(root, pending)
    dropped_ph, waiting = apply_pending(ents, pending["items"], realms)
    apply_power_history(ents, id_map, realms, realm_ph)
    order_power_history(ents, realms)
    status_of = {it["name"]: pending_status(it) for it in pending["items"]}
    if not (root / "realms.json").exists():
        print("  没有 realms.json：境界体系为空（先跑 realms.py --book <书目录> write）")
    todo = [n for n in found if status_of.get(n) == "pending"]
    # 写了结论却没生效的两种情况：确认的境界还没进 realms.json；别名的目标认不出
    marked = [n for n in sorted(waiting) if status_of.get(n) == "realm"]
    broken = [(it["name"], it.get("alias_of")) for it in pending["items"]
              if pending_status(it) == "alias" and it["name"] in waiting]
    if todo:
        print(f"  待处理境界名 {len(todo)} 个（体系里没有，结论写在 {PENDING_FILE}）")
    if marked:
        print(f"  ⚠ {len(marked)} 个名字已标为境界、还没进 realms.json："
              f"先跑 realms.py --book <书目录> synthesize（{'、'.join(marked[:5])}）")
    if broken:
        print(f"  ⚠ {len(broken)} 个名字标为别名、但 alias_of 认不出："
              + "、".join(f"{n} → {t}" for n, t in broken[:5]))
    if dropped_ph:
        merge_log["summary"]["power_history_held"] = dropped_ph
    merge_log["summary"]["realm_names_pending"] = len(todo)

    alive = {e["id"] for e in ents}
    rels = drop_dangling_relations(rels, alive)
    drop_unknown_chapter_refs(chaps, alive, {f["id"] for f in fores})
    drop_self_battles(chaps)
    repair_entity_parents(ents, alive)

    fm_title, fm_author = parse_front_matter(root)
    source_title, source_author = parse_source_name(cm.get("source", ""))
    # 书名页优先于源文件名：文件名常是处理后的代号（gzr_normalized），
    # 那是给脚本看的，不是给读者看的。
    title = title or fm_title or source_title
    author = author or fm_author or source_author or "未知"
    source_file = cm.get("source", "")
    src_path = find_source_file(root, source_file)
    book_chars = count_chars(src_path) if src_path else None
    blurb = str(read_meta(root).get("blurb") or parse_blurb(root) or "").strip()
    blurb = re.sub(r"\s+", " ", blurb)
    if len(blurb) > 160:
        blurb = blurb[:160].rstrip() + "…"

    total_chapters = cm.get("chapters_found") or len(chaps)
    data = {
        "meta": {
            "schema_version": "2.0",
            "title": title,
            "author": author,
            "genre": genre,
            "platform": platform,
            "status": status,
            "source_file": source_file,
            # chars = 已分析部分；chars_full = 源文件全文（找不到源文件时与 chars 相同）
            "chars": cm.get("total_chars", 0),
            "chars_full": book_chars if book_chars else cm.get("total_chars", 0),
            "chapters": total_chapters,
            "analyzed_at": "",  # 数据组装完成后填内容哈希，见下方 stamp
            "model": "manual",
            "cost_cny": 0,
            "elapsed_sec": elapsed,
            "coverage": {"chapters_done": len(chaps),
                         "chapters_skipped": max(total_chapters - len(chaps), 0)},
            "blurb": blurb,
            "note": (f"分批抽取后合并；{len(ents)} 个实体经名称/别名归并"
                     + "；原生抽取"
                     + ("；chars 为已分析部分，chars_full 为全书" if book_chars
                        else "；未找到源文件，chars/chars_full 均为已切分章节字数")),
        },
        "volumes": build_volumes(cm, chaps),
        "realms": realms,
        "families": families,
        "excluded": excluded_realms,
        # 展示序号由合并期一次生成：下游谁都不许再自己算扁平化
        "view_index": view_index(families, realms) if realms else {},
        "entities": ents,
        "relations": rels,
        "chapters": chaps,
        "foreshadows": fores,
        "knowledge": [],
        "places": places,
        "concepts": concepts,
        "spatial_relations": spatial_relations,
    }
    # map_layout 缺省时不写该键，视图回退拓扑；提供时原样挂到顶层。
    if map_layout is not None:
        data["map_layout"] = map_layout
    if declaration and declaration.get("collections"):
        # 只写页面需要的元数据；rule / examples / origin 不进快照。
        data["collections"] = collections_snapshot(declaration)
        merge_log["summary"]["collections"] = len(data["collections"])

    # 实体段落提及索引（可选域）：只存 character 实体的坐标与匹配类型，按归并后的最终实体 id 聚合。
    char_ids = {e["id"] for e in ents if e.get("type") == "character"}
    em_out = merge_mentions(mention_docs, index, char_ids)
    if em_out:
        data["entity_mentions"] = em_out
    if mention_docs:
        data["meta"]["entity_mention_batches"] = sorted({num for num, _ in mention_docs})

    # 人物档案：书根 entity_briefs.json 混存检查点与完整版介绍 profile。
    # 检查点来自分析期 briefs-NN.json（三类域）与已有书根记录，按 (entity, ch)
    # 合并；profile 重映射后覆盖 entities[].desc，并随检查点一起写进
    # entity_briefs 切片，供投影按「最后检查点章」门槛放行完整版简介。
    # 有 briefs 批次时同时把合并结果写回书根。
    brief_path = root / STORE_FILENAME
    saved_items = []
    if brief_path.is_file():
        saved_items = json.loads(brief_path.read_text(encoding="utf-8"))
    checkpoints, profiles = split_brief_store(saved_items)
    alive_all = (alive
                 | {p["id"] for p in places if isinstance(p, dict) and p.get("id")}
                 | {c["id"] for c in concepts if isinstance(c, dict) and c.get("id")})
    incoming = merge_analysis_briefs(
        brief_docs, batches, ents, places, concepts, id_map)
    merged_briefs = combine_brief_records(checkpoints, incoming, id_map, alive_all)
    remapped_profiles = remap_profiles_for_merge(profiles, id_map, alive)
    if merged_briefs or remapped_profiles:
        data["entity_briefs"] = merged_briefs + remapped_profiles
    if remapped_profiles:
        apply_profiles_to_entities(data["entities"], remapped_profiles)
    brief_update = None
    if brief_docs:
        brief_update = (brief_path, serialize_brief_store(merged_briefs, profiles))

    n_m = attach_mentions(root, fores)
    if n_m:
        print(f"  提及轨迹 {n_m} 条（来自 mentions.json）")

    max_ch = max((c.get("ch") for c in chaps if isinstance(c.get("ch"), int)), default=0)
    try:
        n_overrides = apply_foreshadow_overrides(root, fores, chapters_dir, max_ch)
    except ForeshadowOverrideError as e:
        print(f"伏笔注记不合法：{e}；修正 {OVERRIDES_FILE} 后重跑（未写 atlas）")
        raise SystemExit(1)
    if n_overrides:
        print(f"  人工回收注记 {n_overrides} 条（来自 {OVERRIDES_FILE}）")

    thr, changed = apply_status(data)

    # 指纹在所有数据组装完成后算一次，三处输出共用：同输入重复合并字节一致。
    stamp = content_stamp(data)
    data["meta"]["analyzed_at"] = stamp
    merge_log["generated_at"] = stamp

    out_path = Path(out) if out else root / "data.json"
    merge_log["summary"]["chapters_done"] = len(chaps)
    merge_log["summary"]["relations_out"] = len(rels)
    merge_log["summary"]["foreshadows_out"] = len(fores)
    (out_path.parent / "merge-log.json").write_text(
        json.dumps(merge_log, ensure_ascii=False, indent=2), encoding="utf-8")
    _write_progress(root, batch_dir, batches, cm, stamp)

    stats = {
        "entities_in": sum(len(b.get("entities", [])) for _, b in batches),
        "relations_in": sum(len(b.get("relations", [])) for _, b in batches),
        "foreshadows_in": sum(len(b.get("foreshadows", [])) for _, b in batches),
        "entities_out": len(ents),
        "relations_out": len(rels),
        "chapters_out": len(chaps),
        "chapters_total": total_chapters,
        "foreshadows_out": len(fores),
        "threshold": thr,
        "realms": len(realms),
        "families": len(families),
        "excluded_realms": len(excluded_realms),
        "pending_realms": sum(1 for r in realms if not r.get("verified")),
        "realm_pending": len(todo),
        "places": len(places),
        "concepts": len(concepts),
        "spatial": len(spatial_relations),
        "spatial_places": spatial_places_added,
        "spatial_nodes": len(map_layout.get("nodes", [])) if map_layout else 0,
        "spatial_regions": len(map_layout.get("regions", [])) if map_layout else 0,
        "chars": data["meta"]["chars"],
        "status_changed": changed,
        "foreshadow_overrides": n_overrides,
    }
    if declaration and declaration.get("collections"):
        stats["collections"] = len(declaration["collections"])
    return data, merge_log, out_path, stats, brief_update
