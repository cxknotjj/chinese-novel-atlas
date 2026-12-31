#!/usr/bin/env python3
# 由 scripts/sync_skills.py 从 scripts/brief.py 生成，请勿手改。
"""brief.py — 按阅读进度生成人物生平检查点与人物档案（离线证据包 + 校验写回）。

六个子命令（`--book` / `--json` 在子命令前后都可写）：
- `pack`：确定性产出滚动证据包（上一检查点摘要/状态 + 窗口内提及段落原文 + 结构化事件），
  不调 LLM；超 `--budget-chars` 自动降级为全窗章摘要 + 关键段落。
- `apply`：校验 50 章窗口检查点 JSON 数组（拒绝单章首现检查点——首现检查点只由分析期
  `out/briefs-NN.json` 产出；坐标不超进度、无剧透措辞），通过后原子写回书根
  `entity_briefs.json` 与 `atlas/`（只维护检查点切片，保留已有 profile）。
- `show`：查看某阅读进度下生效的生平检查点。
- `profile-pack`：按目标角色（`--entity` 可重复 / `--entities` / 书根 `bio_targets.json`）输出
  人物档案证据包（实体资料 + 全部检查点含 coords + 关系 + 境界轨迹等，不调 LLM）；
  `--save-targets` 持久化名单。
- `profile-apply`：校验人物档案 JSON 数组（`{entity, desc, briefs?}`，character、
  desc ≤150 字、可选生平检查点、无剧透词），原子写回书根
  `entity_briefs.json`（profile 记录 + 合并后的检查点）与 `atlas/`（实体 desc 与检查点切片）。
- `targets`：目标角色名单三模式（互斥必选）：
  `--review` 只读输出书级重要度复核表（已标角色 + 未标候选 Top N 及红旗，不改文件）；
  `--approve` 把确认的重要角色（id/正名，逗号分隔）并入 `merge_overrides.json` 的
  `important` 白名单（保留其它键，重跑 `merge.py` 生效）；`--from-important` 按 atlas
  的 `important: true` 筛选 character 写入书根 `bio_targets.json`（0 目标报错不覆盖）。

用法：
    python "<SKILL_DIR>/scripts/brief.py" --book "output/某书" pack --entity "<实体>" --up-to 50
    python "<SKILL_DIR>/scripts/brief.py" --book "output/某书" apply --in ckpt.json
    python "<SKILL_DIR>/scripts/brief.py" --book "output/某书" show --entity "<实体>" --cutoff 120
    python "<SKILL_DIR>/scripts/brief.py" --book "output/某书" profile-pack --entity "<角色>" --out profile.json
    python "<SKILL_DIR>/scripts/brief.py" --book "output/某书" profile-apply --in profiles.json
    python "<SKILL_DIR>/scripts/brief.py" --book "output/某书" targets --from-important
    python "<SKILL_DIR>/scripts/brief.py" --book "output/某书" targets --review --top 30
    python "<SKILL_DIR>/scripts/brief.py" --book "output/某书" targets --approve "<角色A,角色B>"
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _bootstrap  # noqa: E402,F401  (支持扁平模块分发形态)
from novel_atlas.book import add_book, add_json, book_of, emit_json, read_json  # noqa: E402
from novel_atlas.briefs import (TARGETS_FILENAME, apply_briefs,  # noqa: E402
                               apply_profiles, build_pack, build_profile_pack,
                               find_brief_at, format_review_markdown,
                               important_target_ids, load_target_ids,
                               read_bio_targets, resolve_character_refs, review_important,
                               write_bio_targets)
from novel_atlas.merge.frequency import count_name_mentions, read_chapter_texts  # noqa: E402
from novel_atlas.merge.overrides import important_ids  # noqa: E402
from novel_atlas.store import ALL_DOMAINS, atomic_write_text, load_atlas  # noqa: E402


def _collect_refs(args) -> list[str]:
    refs = list(getattr(args, "entity", None) or [])
    for chunk in str(getattr(args, "entities", "") or "").split(","):
        text = chunk.strip()
        if text:
            refs.append(text)
    return refs


def build_parser() -> argparse.ArgumentParser:
    """只建 parser，不解析参数；供 MCP / JSON Schema 反射使用。"""
    ap = argparse.ArgumentParser(description="按阅读进度生成人物生平检查点与人物档案")
    add_book(ap, required=False)
    add_json(ap)
    sub = ap.add_subparsers(
        dest="mode", metavar="{pack,apply,show,profile-pack,profile-apply,targets}",
        required=True)

    p_pack = sub.add_parser("pack", help="输出受字符预算约束的滚动证据包（不调 LLM）")
    p_pack.add_argument("--entity", required=True, help="实体 id、派生 id 或唯一正名")
    p_pack.add_argument("--up-to", type=int, required=True, dest="up_to",
                        help="目标章号：取最近已落盘检查点之后的窗口到该章")
    p_pack.add_argument("--window", type=int, default=50, help="窗口大小（默认 50 章）")
    p_pack.add_argument("--budget-chars", type=int, default=60000, dest="budget_chars",
                        help="窗口提及段落正文字符预算（默认 60000，超出走 digest 降级）")
    p_pack.add_argument("--out", default="", help="证据包 JSON 写出路径（默认打印 stdout）")
    add_book(p_pack, hidden=True)
    add_json(p_pack, hidden=True)
    p_pack.set_defaults(needs_book=True)

    p_apply = sub.add_parser(
        "apply", help="校验并写回 50 章检查点 JSON 数组（拒绝单章首现检查点）")
    p_apply.add_argument("--in", required=True, dest="in_path",
                         help="检查点 JSON 数组文件路径")
    add_book(p_apply, hidden=True)
    add_json(p_apply, hidden=True)
    p_apply.set_defaults(needs_book=True)

    p_show = sub.add_parser("show", help="查看某阅读进度下生效的生平检查点")
    p_show.add_argument("--entity", required=True, help="实体 id、派生 id 或唯一正名")
    p_show.add_argument("--cutoff", type=int, default=None,
                        help="阅读进度章号（默认取该实体最新检查点）")
    add_book(p_show, hidden=True)
    add_json(p_show, hidden=True)
    p_show.set_defaults(needs_book=True)

    p_profile = sub.add_parser(
        "profile-pack", help="输出目标角色的完整版介绍与按章简介证据包（不调 LLM）")
    p_profile.add_argument("--entity", action="append", default=[],
                           help="目标角色 id、派生 id 或唯一正名；可重复")
    p_profile.add_argument("--entities", default="",
                           help="逗号分隔的目标角色（与 --entity 合并）")
    p_profile.add_argument("--save-targets", action="store_true", dest="save_targets",
                           help=f"把本次目标角色写入书根 {TARGETS_FILENAME}")
    p_profile.add_argument("--out", default="", help="证据包 JSON 写出路径（默认打印 stdout）")
    add_book(p_profile, hidden=True)
    add_json(p_profile, hidden=True)
    p_profile.set_defaults(needs_book=True)

    p_profile_apply = sub.add_parser(
        "profile-apply", help="校验并写回人物档案（desc / 可选生平检查点）")
    p_profile_apply.add_argument("--in", required=True, dest="in_path",
                                 help="人物档案 JSON 数组文件路径")
    add_book(p_profile_apply, hidden=True)
    add_json(p_profile_apply, hidden=True)
    p_profile_apply.set_defaults(needs_book=True)

    p_targets = sub.add_parser(
        "targets", help="目标角色名单管理：--review 书级复核表（只读）、--approve 写 important 覆盖、--from-important 写 bio_targets.json")
    t_modes = p_targets.add_mutually_exclusive_group(required=True)
    t_modes.add_argument("--from-important", action="store_true", dest="from_important",
                         help="取 atlas/entities.json 里 important=true 的 character 实体写入 bio_targets.json")
    t_modes.add_argument("--review", action="store_true",
                         help="只读输出书级 important 复核表（已标角色与未标候选 Top N 及红旗），不写书目录文件")
    t_modes.add_argument("--approve", default=None, metavar="REFS",
                         help="把确认的重要角色（id/派生id/唯一正名，逗号分隔）并入 merge_overrides.json 的 important（重跑 merge 生效）")
    p_targets.add_argument("--top", type=int, default=30,
                           help="--review 未标候选角色数量上限（默认 30，仅与 --review 同用）")
    add_book(p_targets, hidden=True)
    add_json(p_targets, hidden=True)
    p_targets.set_defaults(needs_book=True)
    return ap


def main() -> int:
    ap = build_parser()
    args = ap.parse_args()
    if not getattr(args, "book", None):
        ap.error("--book 需要书目录，例如 --book output/某书")
    if args.mode == "pack" and (args.up_to < 1 or args.window < 1 or args.budget_chars < 1):
        ap.error("--up-to、--window、--budget-chars 都必须是正整数")
    if args.mode == "show" and args.cutoff is not None and args.cutoff < 1:
        ap.error("--cutoff 必须是正整数")
    if args.mode == "targets" and args.top != 30 and not args.review:
        ap.error("--top 只能与 --review 一起使用")
    if args.mode == "targets" and args.review and args.top < 1:
        ap.error("--top 必须是正整数")

    book = book_of(args.book)
    command = f"brief {args.mode}"

    if args.mode == "pack":
        data = load_atlas(book, ALL_DOMAINS)
        target_ids = load_target_ids(book, data)
        if target_ids is not None:
            ids, errors = resolve_character_refs(data, [args.entity])
            if errors or not ids or ids[0] not in target_ids:
                msg = errors[0] if errors else f"{args.entity} 不在 {TARGETS_FILENAME} 目标名单内"
                if args.json:
                    emit_json(command, book, 1, errors=[msg])
                    return 1
                raise SystemExit(f"brief pack 失败：{msg}")
        try:
            pack = build_pack(data, book / "chapters", args.entity, args.up_to,
                              window=args.window, budget_chars=args.budget_chars)
        except ValueError as e:
            if args.json:
                emit_json(command, book, 1, errors=[str(e)])
                return 1
            raise SystemExit(f"brief pack 失败：{e}")
        payload = json.dumps(pack, ensure_ascii=False, indent=1) + "\n"
        if args.out:
            out_path = Path(args.out)
            atomic_write_text(out_path, payload, encoding="utf-8", newline="\n")
            if args.json:
                emit_json(command, book, 0, output=str(out_path), window=pack["window"],
                          mode=pack["mode"], omitted_passages=pack["omitted_passages"],
                          passage_chars=pack["passage_chars"])
            else:
                print(f"证据包  {pack['entity']['name']} 第 {pack['window'][0]}–{pack['window'][1]} 章 "
                      f"{pack['mode']} · 段落 {len(pack['passages'])} 段 / "
                      f"{pack['passage_chars']:,} 字 → {out_path}")
            return 0
        if args.json:
            emit_json(command, book, 0, pack=pack)
        else:
            print(payload, end="")
        return 0

    if args.mode == "apply":
        items = read_json(args.in_path)
        n, problems = apply_briefs(book, items)
        code = 1 if problems else 0
        if args.json:
            emit_json(command, book, code,
                      summary={"applied": n, "errors": len(problems)},
                      applied=n, errors=problems)
        else:
            for p in problems:
                print(f"  ✗ [{p['code']}] {p['message']}")
            if problems:
                print(f"生平检查点写回失败：{len(problems)} 个错误，未写任何文件")
            else:
                print(f"生平检查点写回 {n} 个 → {book / 'entity_briefs.json'} 与 atlas/entity_briefs.json")
        return code

    if args.mode == "profile-pack":
        data = load_atlas(book, ALL_DOMAINS)
        refs = _collect_refs(args)
        if args.save_targets and not refs:
            ap.error("--save-targets 需要同时给 --entity / --entities")
        if not refs:
            saved = read_bio_targets(book)
            if saved is None:
                msg = f"需要 --entity/--entities，或先在书根写 {TARGETS_FILENAME}"
                if args.json:
                    emit_json(command, book, 1, errors=[msg])
                    return 1
                raise SystemExit(f"brief profile-pack 失败：{msg}")
            refs = saved
        ids, errors = resolve_character_refs(data, refs)
        if errors:
            if args.json:
                emit_json(command, book, 1, errors=errors)
                return 1
            raise SystemExit("brief profile-pack 失败：" + "；".join(errors))
        if args.save_targets:
            write_bio_targets(book, ids)
        packs = [build_profile_pack(data, eid) for eid in ids]
        payload = json.dumps(packs, ensure_ascii=False, indent=1) + "\n"
        if args.out:
            out_path = Path(args.out)
            atomic_write_text(out_path, payload, encoding="utf-8", newline="\n")
            if args.json:
                emit_json(command, book, 0, output=str(out_path), targets=ids,
                          profiles=len(packs))
            else:
                print(f"人物档案证据包 {len(packs)} 个角色 → {out_path}")
            return 0
        if args.json:
            emit_json(command, book, 0, targets=ids, profiles=len(packs), packs=packs)
        else:
            print(payload, end="")
        return 0

    if args.mode == "profile-apply":
        items = read_json(args.in_path)
        n, problems = apply_profiles(book, items)
        code = 1 if problems else 0
        if args.json:
            emit_json(command, book, code,
                      summary={"applied": n, "errors": len(problems)},
                      applied=n, errors=problems)
        else:
            for p in problems:
                print(f"  ✗ [{p['code']}] {p['message']}")
            if problems:
                print(f"人物档案写回失败：{len(problems)} 个错误，未写任何文件")
            else:
                print(f"人物档案写回 {n} 个 → {book / 'entity_briefs.json'}"
                      "（profile + 检查点）与 atlas/（desc / entity_briefs）")
        return code

    if args.mode == "targets":
        data = load_atlas(book, ALL_DOMAINS)
        if args.review:
            merge_log = read_json(book / "merge-log.json", default={})
            if not isinstance(merge_log, dict):
                merge_log = {}
            chapters_dir = book / "chapters"
            chapter_texts = read_chapter_texts(chapters_dir) if chapters_dir.is_dir() else {}
            name_freqs = None
            if chapter_texts:
                names = set()
                for e in data.get("entities") or []:
                    if isinstance(e, dict) and e.get("type") == "character":
                        if isinstance(e.get("name"), str):
                            names.add(e["name"])
                        names.update(a for a in (e.get("aliases") or []) if isinstance(a, str))
                name_freqs = count_name_mentions(chapter_texts, names)
            result = review_important(
                data.get("entities") or [], data.get("relations") or [],
                data.get("entity_briefs") or [], merge_log, name_freqs, args.top)
            if args.json:
                emit_json(command, book, 0, **result)
                return 0
            print(format_review_markdown(result))
            return 0
        if args.approve is not None:
            refs = [x.strip() for x in re.split(r"[,，]", args.approve) if x and x.strip()]
            if not refs:
                msg = "--approve 名单为空（逗号分隔的角色正名或 id）"
                if args.json:
                    emit_json(command, book, 1, errors=[msg])
                else:
                    print(f"  ✗ {msg}")
                return 1
            ids, errors = resolve_character_refs(data, refs)
            if errors:
                if args.json:
                    emit_json(command, book, 1, errors=errors)
                else:
                    print("  ✗ 重要角色名单解析失败，未写 merge_overrides.json：")
                    for err in errors:
                        print(f"    - {err}")
                return 1
            ov_path = book / "merge_overrides.json"
            try:
                ov = read_json(ov_path, default={})
                if not isinstance(ov, dict):
                    raise SystemExit(f"{ov_path} 必须是 JSON 对象")
                cur = important_ids(ov)
            except SystemExit as e:
                msg = str(e)
                if args.json:
                    emit_json(command, book, 1, errors=[msg])
                else:
                    print(f"  ✗ {msg}（未写 merge_overrides.json）")
                return 1
            added = [i for i in ids if i not in cur]
            new_list = cur + added
            if ov.get("important") != new_list:
                ov["important"] = new_list
                atomic_write_text(
                    ov_path, json.dumps(ov, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8", newline="\n")
            if args.json:
                emit_json(command, book, 0, added=added, existing_count=len(ids) - len(added),
                          total=len(new_list), ids=new_list, output=str(ov_path),
                          note="需重跑 merge.py 后 important 标记生效")
                return 0
            print(f"important override：新增 {len(added)} 个、已存在 {len(ids) - len(added)} 个"
                  f"（名单共 {len(new_list)} 个）→ {ov_path}")
            print(f"  需重跑 merge.py --book \"{book}\" 使 important 生效；"
                  f"之后可用 brief.py targets --from-important 生成 bio_targets.json")
            return 0
        ids = important_target_ids(data)
        if not ids:
            msg = "atlas 中没有 important=true 的 character 实体；未写 bio_targets.json"
            if args.json:
                emit_json(command, book, 1, errors=[msg])
                return 1
            print(f"  ✗ {msg}")
            return 1
        write_bio_targets(book, ids)
        if args.json:
            emit_json(command, book, 0, targets=ids, count=len(ids))
            return 0
        names = {e.get("id"): e.get("name") for e in data.get("entities") or []
                 if isinstance(e, dict)}
        print(f"目标角色 {len(ids)} 个 → {book / TARGETS_FILENAME}")
        for eid in ids:
            print(f"  {names.get(eid) or eid}（{eid}）")
        return 0

    data = load_atlas(book, ALL_DOMAINS)
    try:
        eid, cp = find_brief_at(data, args.entity, args.cutoff)
    except ValueError as e:
        if args.json:
            emit_json(command, book, 1, errors=[str(e)])
            return 1
        raise SystemExit(f"brief show 失败：{e}")
    cutoff_eff = args.cutoff if args.cutoff is not None else (cp["ch"] if cp else None)
    summary = cp.get("summary") if cp else None
    if args.json:
        emit_json(command, book, 0, entity=eid, cutoff=cutoff_eff, checkpoint=cp,
                  summary=summary)
        return 0
    name = next((x.get("name") for domain in ("entities", "places", "concepts")
                 for x in data.get(domain) or [] if x.get("id") == eid), eid)
    if not cp:
        where = f"≤ 第 {cutoff_eff} 章" if cutoff_eff else ""
        print(f"{name}（{eid}）在 {where} 没有已落盘的生平检查点")
        return 0
    print(f"{name}（{eid}）· 生效检查点第 {cp['ch']} 章 · 覆盖第 {cp['window'][0]}–{cp['window'][1]} 章")
    print(summary)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
