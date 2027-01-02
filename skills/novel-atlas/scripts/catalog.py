#!/usr/bin/env python3
# 由 scripts/sync_skills.py 从 scripts/catalog.py 生成，请勿手改。
"""catalog.py — 从已写批次生成权威目录，填进 batch_template.md 的占位符。

为什么需要它：batch_template.md 留了 {{REALMS}} / {{CATALOG}} / {{PLACES}} /
{{CONCEPTS}} / {{OPEN_FORESHADOWS}}，但只有 realms 被 realms.py 自动化。长书按批抽取、
子 agent 并行时彼此不共享上下文，同名实体各起 id、地点换名另起 id、概念同义异名、
伏笔漏填 payoff 是主要误差源。这里从**已经写出的批次**做一次 dry-run merge，拿到
merge 将会采用的规范 id（实体、地点与概念）与未回收伏笔，输出可直接粘贴的紧凑块。

不写 atlas/，不改任何批次；只读 out/batch-*.json、realms.json、realms.pending.json
与 merge_overrides.json。未触发旧上限截断的书走 legacy 输出（不省略条目）；一旦旧上限
发生截断（或正文超过字符预算），改用「相关性压缩视图 + 全量索引」：地点 id 与未回收
伏笔优先，实体与概念按目标批次窗口排序，被省略的条目写进同次 dry-run 生成的
catalog-full.md。
"""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import io
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _bootstrap  # noqa: E402,F401  (支持扁平模块分发形态)
from novel_atlas.batches import batch_range, load_batches  # noqa: E402
from novel_atlas.book import (add_book, add_json, book_of, emit_json,  # noqa: E402
                              read_json)
from novel_atlas.attrs_rules import load_rules  # noqa: E402
from novel_atlas.collections import load_declaration  # noqa: E402
from novel_atlas.merge.concepts import merge_concepts  # noqa: E402
from novel_atlas.merge.entities import merge_entities  # noqa: E402
from novel_atlas.merge.foreshadows import merge_foreshadows  # noqa: E402
from novel_atlas.merge.places import merge_places  # noqa: E402
from novel_atlas.merge.realms import PENDING_FILE, collect_pending  # noqa: E402
from novel_atlas.names import is_generic_alias, norm  # noqa: E402

# 旧上限只用于未截断书的 legacy 输出；任何一次实际截断都会切换到预算模式。
MAX_ENTITIES = 200
MAX_ALIASES = 3
MAX_FORESHADOWS = 120
MAX_PLACES = 200
MAX_CONCEPTS = 200
MAX_CONTENT = 50
DEFAULT_MAX_CHARS = 32000
COMPACT_CONTENT = 24
FULL_INDEX_SUFFIX = "-full"
# 清单里的结论在这里怎么称呼；没写结论的一律算待处理
PENDING_LABEL = {"pending": "待处理", "realm": "已确认是境界（跑 synthesize 后生效）",
                 "alias": "已归入已有境界", "ignore": "已标为不是境界"}


def batch_index(name: str) -> int:
    m = re.search(r"(\d+)", Path(name).stem)
    return int(m.group(1)) if m else 0


def _parse_chapters(text: str):
    if not text:
        return None
    m = re.fullmatch(r"\s*(\d+)\s*[-–—]\s*(\d+)\s*", text)
    if not m:
        raise SystemExit("--chapters 需要形如 41-50（全书章号）")
    start, end = int(m.group(1)), int(m.group(2))
    if start > end:
        raise SystemExit("--chapters 的起始章不能晚于结束章")
    return start, end


def _window(before: str, for_batch: str = "", chapters: str = "", book=None):
    """目标批次章号窗口；`--before batch-NN` 本身就在指明即将写哪一批。

    传了 book 时按它 `chunk-meta.json` 的分批划分算（预算模式下批号不存在返回 None）。
    """
    parsed = _parse_chapters(chapters)
    if parsed:
        return parsed
    index = batch_index(for_batch or before or "")
    if index <= 0:
        return None
    meta = read_json(Path(book) / "chunk-meta.json", {}) if book is not None else None
    return batch_range(index, meta)


def _relevance(items, window, key_name="first_ch"):
    """按与窗口的距离排序；同分按 id/名字稳定兜底。窗口缺省时保持原顺序。"""
    if not window:
        return list(items)
    start, end = window

    def key(item):
        ch = item.get(key_name)
        if not isinstance(ch, int):
            return (10 ** 9, str(item.get("id") or item.get("name") or ""))
        distance = 0 if start <= ch <= end else min(abs(ch - start), abs(ch - end))
        return (distance, str(item.get("id") or item.get("name") or ""))

    return sorted(items, key=key)


def _fore_relevance(items, window):
    """未回收伏笔按埋设章从早到后，超期条目自然排在最前。"""
    if not window:
        return list(items)
    return sorted(items, key=lambda f: (
        f.get("plant_ch") if isinstance(f.get("plant_ch"), int) else 10 ** 9,
        str(f.get("id") or "")))


def load_pairs(book: Path, before: str):
    # 写第 1 批之前 `out/` 还是空的：此时目录该给出「暂无」的空表，而不是
    # 让 analyze 第 3 步的第一条命令直接退出码 1。merge.py 仍要求非空。
    pairs = load_batches(book / "out", allow_empty=True)
    if before:
        limit = batch_index(before)
        pairs = [(n, b) for n, b in pairs if batch_index(n) < limit]
    return pairs


def _collect(book: Path, before: str):
    pairs = load_pairs(book, before)
    overrides = read_json(book / "merge_overrides.json", {})
    realms_spec = read_json(book / "realms.json", {})
    realms = realms_spec.get("realms") or []
    declaration = load_declaration(book) or {"collections": [], "assign": {}}
    rules = load_rules(book)

    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        ents, _id_map, _log = merge_entities(pairs, overrides)
        fores = merge_foreshadows(pairs, taken_ids={e["id"] for e in ents})
        places = merge_places(pairs, taken_ids={e["id"] for e in ents},
                              entity_names={e.get("id"): e.get("name") for e in ents})
        concepts = merge_concepts(
            pairs, taken_ids={e["id"] for e in ents} | {f["id"] for f in fores}
            | {p["id"] for p in places})
    notes = [ln.strip() for ln in buf.getvalue().splitlines() if ln.strip()]
    open_fores = [f for f in fores
                  if f.get("payoff_ch") is None and f.get("status") != "dropped"]
    found = collect_pending(pairs, realms, realms_spec.get("excluded") or [])
    counts = {
        "batches": len(pairs),
        "entities": len(ents),
        "places": len(places),
        "concepts": len(concepts),
        "open_foreshadows": len(open_fores),
        "realms": len(realms),
        "realm_pending": len(found),
    }
    if declaration.get("collections"):
        counts["collections"] = len(declaration["collections"])
    return {
        "book": book, "pairs": pairs, "ents": ents, "places": places,
        "concepts": concepts, "open_fores": open_fores, "realms": realms,
        "realms_spec": realms_spec, "found": found, "declaration": declaration,
        "rules": rules,
        "notes": notes, "counts": counts,
    }


def _fixed_lines(data):
    realms = data["realms"]
    found = data["found"]
    realms_spec = data["realms_spec"]
    lines = []
    lines.append("## 本书已确认的境界体系（权威；power_history 的 realm 用这里的 id，"
                 "体系里还没有的境界直接写原文里的境界名）")
    if realms:
        fam_name = {f.get("id"): f.get("name") for f in realms_spec.get("families") or []}
        for r in sorted(realms, key=lambda x: (x.get("family") or "", x.get("rank") or 0,
                                               str(x.get("name")))):
            mark = "" if r.get("verified") else "?"
            lines.append(f"{r.get('name')}{mark}｜{fam_name.get(r.get('family'), '—')}"
                         f" rank {r.get('rank')}｜id {r.get('id')}")
    else:
        lines.append("（未生成：没有识别出境界体系——可能是定义句的句式没命中，也可能这本书没有"
                     "修为设定；确认有的话先写 realms.overrides.json。抽取时 realms 留空，不要自创等级）")
    lines.append("")

    if found:
        saved = read_json(data["book"] / PENDING_FILE, {}) or {}
        status = {it.get("name"): it.get("status") or "pending"
                  for it in saved.get("items") or []}
        lines.append(f"## 抽取阶段发现、体系里还没有的境界名（{len(found)} 个；"
                     f"对照原文确认后把结论写进 {PENDING_FILE}）")
        for name in sorted(found):
            first = min(found[name], key=lambda s: (s.get("ch") is None, s.get("ch") or 0))
            where = f"ch{first['ch']}" if isinstance(first.get("ch"), int) else "章号未写"
            who = f" {first['entity']}" if first.get("entity") else ""
            lines.append(f"{name}｜{where}{who}｜{PENDING_LABEL.get(status.get(name), status.get(name))}")
        lines.append("")
    return lines


def _attrs_rules_lines(data):
    """书根有 attrs.rules.txt 时列出封闭词表（规范键 + 临时键），供抽取时选用。"""
    rules = data.get("rules")
    if not rules:
        return []
    canon = list(rules.get("canon") or [])
    transient = list(rules.get("transient") or [])
    lines = ["属性键约定（attrs.rules.txt）：attrs 只能写下列规范键，未声明的键 lint 报错"]
    if canon:
        lines.append("  规范键：" + "、".join(canon))
    if transient:
        lines.append("  临时键（可写，merge 会移除）：" + "、".join(transient))
    return lines


def _collections_lines(data):
    cols = data["declaration"].get("collections") or []
    if not cols:
        return []
    lines = ["## 本书图鉴（按声明收条目与字段；collection 写图鉴 id，字段写进 attrs）"]
    for c in cols:
        sources = []
        if c.get("entity_types"):
            sources.append("entity_types: " + " / ".join(c["entity_types"]))
        if c.get("concept_kinds"):
            sources.append("concept_kinds: " + " / ".join(c["concept_kinds"]))
        origin = "用户指定" if c.get("origin") == "user" else "agent 推荐"
        lines.append(f"{c['id']}｜{c['name']}｜{'；'.join(sources)}｜{origin}")
        if c.get("rule"):
            lines.append(f"  纳入口径：{c['rule']}")
        if c.get("examples"):
            lines.append("  例子：" + "；".join(str(x) for x in c["examples"]))
        if c.get("fields"):
            parts = []
            for f in c["fields"]:
                desc = f"{f['key']}（{f['type']}"
                if f["type"] == "enum":
                    desc += "：" + " / ".join(f.get("values") or [])
                if f.get("required"):
                    desc += "，必填"
                desc += "）"
                if f.get("aliases"):
                    desc += "，旧键 " + " / ".join(f["aliases"]) + " 归一到此键"
                parts.append(desc)
            lines.append("  字段：" + "｜".join(parts))
        members, seen = [], set()
        for _, b in data["pairs"]:
            for item in (b.get("entities") or []) + (b.get("concepts") or []):
                if not isinstance(item, dict):
                    continue
                tags = item.get("collection") or []
                if c["id"] not in tags:
                    continue
                label = item.get("name") or "?"
                if item.get("id"):
                    label += f"（{item['id']}）"
                if label not in seen:
                    seen.add(label)
                    members.append(label)
        if members:
            shown = "、".join(members[:20])
            if len(members) > 20:
                shown += f"…等 {len(members)} 条"
            lines.append(f"  已有成员：{shown}")
    lines.append("")
    return lines


def _entity_aliases(e):
    """目录展示的别名：过滤泛称，避免旧批次写进去的泛称别名被后续批次照抄。"""
    return [str(a) for a in (e.get("aliases") or []) if not is_generic_alias(a)]


def _dupe_keys(ents):
    """同一 (正名, type) 出现多条实体的键：这些行要在末尾补 所属·首现章 区分。"""
    counts = Counter((norm(e.get("name") or ""), e.get("type") or "character")
                     for e in ents)
    return {k for k, n in counts.items() if n > 1}


def _entity_section_title(dupes):
    title = "## 已登场实体目录（正名｜类型｜别名｜id"
    if dupes:
        title += "｜同名行末为 所属·首现章"
    return title + "）"


def _is_dupe(e, dupes):
    return (norm(e.get("name") or ""), e.get("type") or "character") in dupes


def _entity_line(e, alias_limit=None, dupe=False):
    aliases = _entity_aliases(e)
    if alias_limit is not None:
        aliases = aliases[:alias_limit]
    line = f"{e.get('name')}｜{e.get('type')}｜{'、'.join(aliases) or '-'}｜{e.get('id')}"
    if dupe:
        # 同名同类型多条实体：只靠名字指不清是谁，补上当前所属与首现章供后续批次认人
        group = e.get("group") or "其他"
        ch = e.get("first_ch")
        line += f"｜{group}·ch{ch}" if isinstance(ch, int) else f"｜{group}"
    return line


def _place_line(p):
    lv = f"L{p['level']}" if isinstance(p.get("level"), int) else "L?"
    return f"{p.get('id')}｜{p.get('name')}｜{lv}"


def _place_root_line(places):
    """地点节头显式列出 L1 根节点，减少 parent 写成不存在的 root 名（如把中土写成中洲）。"""
    roots = [str(p.get("name")) for p in places
             if p.get("level") == 1 and p.get("name")]
    if not roots:
        return None
    return ("L1 根节点：" + "、".join(roots)
            + "（parent 只能指向这些或本目录已列出的地点）")


def _concept_line(c):
    aliases = "、".join(str(a) for a in (c.get("aliases") or [])) or "-"
    return f"{c.get('id')}｜{c.get('kind')}｜{c.get('name')}｜{aliases}"


def _fore_line(f, content_limit=None):
    content = str(f.get("content") or "")
    if content_limit is not None:
        content = content[:content_limit]
    return f"{f.get('id')}｜{content}｜ch{f.get('plant_ch')}"


def _legacy_body(data):
    """legacy 路径：未触发上限截断的书不省略任何条目（概念目录与 L1 根节点行是后续新增）。"""
    lines = _fixed_lines(data)
    dupes = _dupe_keys(data["ents"])
    lines.append(_entity_section_title(dupes))
    for e in data["ents"][:MAX_ENTITIES]:
        lines.append(_entity_line(e, MAX_ALIASES, _is_dupe(e, dupes)))
    if len(data["ents"]) > MAX_ENTITIES:
        lines.append(f"…其余 {len(data['ents']) - MAX_ENTITIES} 条略；沿用已有 id，新实体可不写 id")
    if not data["ents"]:
        lines.append("（暂无已登场实体）")
    lines.extend(_attrs_rules_lines(data))
    lines.append("")

    lines.append("## 已登场地点目录（id｜名称｜level）")
    root_line = _place_root_line(data["places"])
    if root_line:
        lines.append(root_line)
    for p in data["places"][:MAX_PLACES]:
        lines.append(_place_line(p))
    if len(data["places"]) > MAX_PLACES:
        lines.append(f"…其余 {len(data['places']) - MAX_PLACES} 条略；地点 id 必须沿用，不要另起新 id")
    if not data["places"]:
        lines.append("（暂无已登场地点）")
    lines.append("")

    lines.append("## 已登场概念目录（id｜kind｜正名｜别名）")
    for c in data["concepts"][:MAX_CONCEPTS]:
        lines.append(_concept_line(c))
    if len(data["concepts"]) > MAX_CONCEPTS:
        lines.append(f"…其余 {len(data['concepts']) - MAX_CONCEPTS} 条略；沿用已有 id，同义别称写 aliases")
    if not data["concepts"]:
        lines.append("（暂无已登场概念）")
    lines.append("")

    lines.append("## 尚未回收的伏笔（id｜内容｜埋设章）")
    for f in data["open_fores"][:MAX_FORESHADOWS]:
        lines.append(_fore_line(f, MAX_CONTENT))
    if len(data["open_fores"]) > MAX_FORESHADOWS:
        lines.append(f"…其余 {len(data['open_fores']) - MAX_FORESHADOWS} 条略")
    if not data["open_fores"]:
        lines.append("（暂无）")
    lines.append("")
    lines.extend(_collections_lines(data))
    return "\n".join(lines)


def _header(body, counts):
    digest = hashlib.sha256(body.encode("utf-8")).hexdigest()[:12]
    header = (f"catalog-hash: {digest} · 读入批次 {counts['batches']} · "
              f"实体 {counts['entities']} · 地点 {counts['places']} · "
              f"概念 {counts.get('concepts', 0)} · 未回收伏笔 {counts['open_foreshadows']}\n\n")
    return header, dict(counts, hash=digest)


def _budget_body(data, window, max_chars):
    fixed = _fixed_lines(data)
    collections = _collections_lines(data)
    ents = _relevance(data["ents"], window)
    places = _relevance(data["places"], window)
    fores = _fore_relevance(data["open_fores"], window)
    concepts = _relevance(data["concepts"], window)
    alias_n, ent_n, concept_n = 3, len(ents), len(concepts)
    place_n, fore_n = len(places), len(fores)
    dupes = _dupe_keys(data["ents"])

    def compose():
        lines = list(fixed)
        lines.append(_entity_section_title(dupes))
        shown_ents = ents[:ent_n]
        for e in shown_ents:
            lines.append(_entity_line(e, alias_n, _is_dupe(e, dupes)))
        missing_alias = sum(max(0, len(_entity_aliases(e)) - alias_n)
                            for e in shown_ents)
        if missing_alias:
            lines.append(f"…别名省略 {missing_alias} 个；完整见 catalog-full.md")
        if ent_n < len(ents):
            lines.append(f"…其余 {len(ents) - ent_n} 条略；完整见 catalog-full.md")
        if not ents:
            lines.append("（暂无已登场实体）")
        lines.extend(_attrs_rules_lines(data))
        lines.append("")

        lines.append("## 已登场地点目录（id｜名称｜level）")
        root_line = _place_root_line(places)
        if root_line:
            lines.append(root_line)
        for p in places[:place_n]:
            lines.append(_place_line(p))
        if place_n < len(places):
            lines.append(f"…其余 {len(places) - place_n} 条略；完整见 catalog-full.md")
        if not places:
            lines.append("（暂无已登场地点）")
        lines.append("")

        lines.append("## 已登场概念目录（id｜kind｜正名｜别名）")
        for c in concepts[:concept_n]:
            lines.append(_concept_line(c))
        if concept_n < len(concepts):
            lines.append(f"…其余 {len(concepts) - concept_n} 条略；完整见 catalog-full.md")
        if not concepts:
            lines.append("（暂无已登场概念）")
        lines.append("")

        lines.append("## 尚未回收的伏笔（id｜内容｜埋设章）")
        for f in fores[:fore_n]:
            lines.append(_fore_line(f, COMPACT_CONTENT))
        if fore_n < len(fores):
            lines.append(f"…其余 {len(fores) - fore_n} 条略；完整见 catalog-full.md")
        if not fores:
            lines.append("（暂无）")
        lines.append("")
        lines.extend(collections)
        return "\n".join(lines)

    while True:
        body = compose()
        header, _ = _header(body, data["counts"])
        if len(header) + len(body) <= max_chars:
            break
        if alias_n > 0:
            alias_n -= 1
        elif ent_n > 0:
            ent_n -= 1
        elif concept_n > 0:
            concept_n -= 1
        elif fore_n > 0:
            fore_n -= 1
        elif place_n > 0:
            place_n -= 1
        else:
            break
    return compose()


def _full_body(data):
    lines = _fixed_lines(data)
    dupes = _dupe_keys(data["ents"])
    lines.append(_entity_section_title(dupes))
    for e in data["ents"]:
        lines.append(_entity_line(e, None, _is_dupe(e, dupes)))
    lines.extend(_attrs_rules_lines(data))
    lines.append("")
    lines.append("## 已登场地点目录（id｜名称｜level）")
    root_line = _place_root_line(data["places"])
    if root_line:
        lines.append(root_line)
    for p in data["places"]:
        lines.append(_place_line(p))
    lines.append("")
    lines.append("## 已登场概念目录（id｜kind｜正名｜别名）")
    for c in data["concepts"]:
        lines.append(_concept_line(c))
    lines.append("")
    lines.append("## 尚未回收的伏笔（id｜内容｜埋设章）")
    for f in data["open_fores"]:
        lines.append(_fore_line(f, None))
    lines.append("")
    lines.extend(_collections_lines(data))
    return "\n".join(lines)


def _legacy_truncated(data):
    return (len(data["ents"]) > MAX_ENTITIES
            or any(len(_entity_aliases(e)) > MAX_ALIASES for e in data["ents"])
            or len(data["places"]) > MAX_PLACES
            or len(data["concepts"]) > MAX_CONCEPTS
            or len(data["open_fores"]) > MAX_FORESHADOWS
            or any(len(str(f.get("content") or "")) > MAX_CONTENT
                   for f in data["open_fores"]))


def _render(book: Path, before: str = "", *, max_chars=None, window=None, full=False):
    data = _collect(book, before)
    limit = DEFAULT_MAX_CHARS if max_chars is None else max_chars
    if limit <= 0:
        raise SystemExit("--max-chars 必须为正整数")

    legacy = _legacy_body(data)
    header, _ = _header(legacy, data["counts"])
    budgeted = _legacy_truncated(data) or len(header) + len(legacy) > limit
    body = _budget_body(data, window, limit) if budgeted else legacy
    header, counts = _header(body, data["counts"])
    text = header + body
    full_text = header + (_full_body(data) if full else "")
    return text, full_text, counts, data["notes"], budgeted


def build(book: Path, before: str = "", *, max_chars=None, for_batch="", chapters=""):
    text, _, counts, notes, _ = _render(
        book, before, max_chars=max_chars,
        window=_window(before, for_batch, chapters, book=book))
    return text, counts, notes


def build_with_index(book: Path, before: str = "", *, max_chars=None,
                     for_batch="", chapters=""):
    text, full, counts, notes, _ = _render(
        book, before, max_chars=max_chars, full=True,
        window=_window(before, for_batch, chapters, book=book))
    return text, full, counts, notes


def build_parser() -> argparse.ArgumentParser:
    """只建 parser，不解析参数；供 MCP / JSON Schema 反射使用。"""
    ap = argparse.ArgumentParser(
        description="从已写批次生成权威实体/伏笔目录，供后续批次复用 id")
    add_book(ap)
    ap.add_argument("--before", default="",
                    help="只读入该批次之前的批次（如 batch-07）；默认读全部")
    ap.add_argument("--out", default="",
                    help="写入文件（默认打印到 stdout）；同时写同名 -full 全量索引")
    ap.add_argument("--max-chars", type=int, default=DEFAULT_MAX_CHARS,
                    help="紧凑目录字符预算；旧上限截断或超出预算时启用全量索引")
    ap.add_argument("--for-batch", default="",
                    help="目标批次（如 batch-07），用于按章号窗口排序；默认取 --before")
    ap.add_argument("--chapters", default="",
                    help="显式章号窗口（如 41-50），覆盖 --for-batch 的推导值")
    add_json(ap)
    return ap


def main():
    ap = build_parser()
    args = ap.parse_args()
    book = book_of(args.book)
    window = _window(args.before, args.for_batch, args.chapters, book=book)
    text, full, counts, notes, budgeted = _render(
        book, args.before, max_chars=args.max_chars, window=window, full=True)

    full_path = None
    if args.out:
        # 相对路径按当前工作目录解析，与 build.py / export.py 的 --out 一致；
        # 不按书目录，避免同一套命令里两个 --out 语义不同。
        out = Path(args.out)
        out.write_text(text + "\n", encoding="utf-8", newline="\n")
        full_path = out.with_name(out.stem + FULL_INDEX_SUFFIX + out.suffix)
        full_path.write_text(full + "\n", encoding="utf-8", newline="\n")
        print(f"目录已写入 {out}")
        print(f"全量索引已写入 {full_path}")

    if args.json:
        emit_json("catalog", book, 0, before=args.before or None,
                  out=str(args.out) if args.out else None,
                  counts=counts, notes=notes, catalog=text,
                  full_index=str(full_path) if full_path else None,
                  budgeted=budgeted)
        return 0

    if not args.out:
        print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
