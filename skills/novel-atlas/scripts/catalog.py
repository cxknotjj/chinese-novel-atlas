#!/usr/bin/env python3
# 由 scripts/sync_skills.py 从 scripts/catalog.py 生成，请勿手改。
"""catalog.py — 从已写批次生成权威目录，填进 batch_template.md 的占位符。

为什么需要它：batch_template.md 留了 {{REALMS}} / {{CATALOG}} / {{PLACES}} /
{{OPEN_FORESHADOWS}}，但只有 realms 被 realms.py 自动化。长书每批 10 章、
子 agent 并行时彼此不共享上下文，同名实体各起 id、地点换名另起 id、伏笔漏填
payoff 是主要误差源。这里从**已经写出的批次**做一次 dry-run merge，拿到 merge
将会采用的规范 id（实体与地点）与未回收伏笔，输出可直接粘贴的紧凑块。

不写 atlas/，不改任何批次；只读 out/batch-*.json、realms.json、realms.pending.json
与 merge_overrides.json。
"""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import io
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _bootstrap  # noqa: E402,F401  (支持扁平模块分发形态)
from novel_atlas.batches import load_batches  # noqa: E402
from novel_atlas.book import (add_book, add_json, book_of, emit_json,  # noqa: E402
                              read_json)
from novel_atlas.collections import load_declaration  # noqa: E402
from novel_atlas.merge.entities import merge_entities  # noqa: E402
from novel_atlas.merge.foreshadows import merge_foreshadows  # noqa: E402
from novel_atlas.merge.places import merge_places  # noqa: E402
from novel_atlas.merge.realms import PENDING_FILE, collect_pending  # noqa: E402

MAX_ENTITIES = 200
MAX_ALIASES = 3
MAX_FORESHADOWS = 120
MAX_PLACES = 200
MAX_CONTENT = 50
# 清单里的结论在这里怎么称呼；没写结论的一律算待处理
PENDING_LABEL = {"pending": "待处理", "realm": "已确认是境界（跑 synthesize 后生效）",
                 "alias": "已归入已有境界", "ignore": "已标为不是境界"}


def batch_index(name: str) -> int:
    m = re.search(r"(\d+)", Path(name).stem)
    return int(m.group(1)) if m else 0


def load_pairs(book: Path, before: str):
    # 写第 1 批之前 `out/` 还是空的：此时目录该给出「暂无」的空表，而不是
    # 让 analyze 第 3 步的第一条命令直接退出码 1。merge.py 仍要求非空。
    pairs = load_batches(book / "out", allow_empty=True)
    if before:
        limit = batch_index(before)
        pairs = [(n, b) for n, b in pairs if batch_index(n) < limit]
    return pairs


def build(book: Path, before: str = ""):
    pairs = load_pairs(book, before)
    overrides = read_json(book / "merge_overrides.json", {})
    realms_spec = read_json(book / "realms.json", {})
    realms = realms_spec.get("realms") or []
    declaration = load_declaration(book) or {"collections": [], "assign": {}}

    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        ents, _id_map, _log = merge_entities(pairs, overrides)
        fores = merge_foreshadows(pairs, taken_ids={e["id"] for e in ents})
        places = merge_places(pairs, taken_ids={e["id"] for e in ents},
                              entity_names={e.get("id"): e.get("name") for e in ents})
    notes = [ln.strip() for ln in buf.getvalue().splitlines() if ln.strip()]

    open_fores = [f for f in fores
                  if f.get("payoff_ch") is None and f.get("status") != "dropped"]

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

    # 抽取时发现的、体系里还没有的境界名。只列出来：清单文件由 merge 写，这里不写。
    found = collect_pending(pairs, realms, realms_spec.get("excluded") or [])
    if found:
        saved = read_json(book / PENDING_FILE, {}) or {}
        status = {it.get("name"): it.get("status") or "pending" for it in saved.get("items") or []}
        lines.append(f"## 抽取阶段发现、体系里还没有的境界名（{len(found)} 个；"
                     f"对照原文确认后把结论写进 {PENDING_FILE}）")
        for name in sorted(found):
            first = min(found[name], key=lambda s: (s.get("ch") is None, s.get("ch") or 0))
            where = f"ch{first['ch']}" if isinstance(first.get("ch"), int) else "章号未写"
            who = f" {first['entity']}" if first.get("entity") else ""
            lines.append(f"{name}｜{where}{who}｜{PENDING_LABEL.get(status.get(name), status.get(name))}")
        lines.append("")

    # 正名在前、id 在后：名字才是抽取时认人的依据，id 只是要抄对的键。
    lines.append("## 已登场实体目录（正名｜类型｜别名｜id）")
    for e in ents[:MAX_ENTITIES]:
        aliases = "、".join(list(e.get("aliases") or [])[:MAX_ALIASES]) or "-"
        lines.append(f"{e.get('name')}｜{e.get('type')}｜{aliases}｜{e.get('id')}")
    if len(ents) > MAX_ENTITIES:
        lines.append(f"…其余 {len(ents) - MAX_ENTITIES} 条略；沿用已有 id，新实体可不写 id")
    if not ents:
        lines.append("（暂无已登场实体）")
    lines.append("")

    lines.append("## 已登场地点目录（id｜名称｜层级）")
    for p in places[:MAX_PLACES]:
        lv = f"L{p['level']}" if isinstance(p.get("level"), int) else "L?"
        lines.append(f"{p.get('id')}｜{p.get('name')}｜{lv}")
    if len(places) > MAX_PLACES:
        lines.append(f"…其余 {len(places) - MAX_PLACES} 条略；地点 id 必须沿用，不要另起新 id")
    if not places:
        lines.append("（暂无已登场地点）")
    lines.append("")

    lines.append("## 尚未回收的伏笔（id｜内容｜埋设章）")
    for f in open_fores[:MAX_FORESHADOWS]:
        content = str(f.get("content") or "")[:MAX_CONTENT]
        lines.append(f"{f.get('id')}｜{content}｜ch{f.get('plant_ch')}")
    if len(open_fores) > MAX_FORESHADOWS:
        lines.append(f"…其余 {len(open_fores) - MAX_FORESHADOWS} 条略")
    if not open_fores:
        lines.append("（暂无）")
    lines.append("")

    # 图鉴声明块：无声明书时整节不出现，既有目录输出逐字节不变。
    cols = declaration.get("collections") or []
    if cols:
        lines.append("## 本书图鉴（按声明收条目与字段；collection 写图鉴 id，字段写进 attrs）")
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
            for _, b in pairs:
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

    body = "\n".join(lines)
    digest = hashlib.sha256(body.encode("utf-8")).hexdigest()[:12]
    header = (f"catalog-hash: {digest} · 读入批次 {len(pairs)} · "
              f"实体 {len(ents)} · 地点 {len(places)} · 未回收伏笔 {len(open_fores)}\n\n")
    counts = {
        "batches": len(pairs),
        "entities": len(ents),
        "places": len(places),
        "open_foreshadows": len(open_fores),
        "realms": len(realms),
        "realm_pending": len(found),
        "hash": digest,
    }
    if cols:
        counts["collections"] = len(cols)
    return header + body, counts, notes


def build_parser() -> argparse.ArgumentParser:
    """只建 parser，不解析参数；供 MCP / JSON Schema 反射使用。"""
    ap = argparse.ArgumentParser(
        description="从已写批次生成权威实体/伏笔目录，供后续批次复用 id")
    add_book(ap)
    ap.add_argument("--before", default="",
                    help="只读入该批次之前的批次（如 batch-07）；默认读全部")
    ap.add_argument("--out", default="",
                    help="写入文件（默认打印到 stdout）")
    add_json(ap)
    return ap


def main():
    ap = build_parser()
    args = ap.parse_args()
    book = book_of(args.book)
    text, counts, notes = build(book, args.before)

    if args.out:
        # 相对路径按当前工作目录解析，与 build.py / export.py 的 --out 一致；
        # 不按书目录，避免同一套命令里两个 --out 语义不同。
        out = Path(args.out)
        out.write_text(text + "\n", encoding="utf-8", newline="\n")
        print(f"目录已写入 {out}")

    if args.json:
        emit_json("catalog", book, 0, before=args.before or None,
                  out=str(args.out) if args.out else None,
                  counts=counts, notes=notes, catalog=text)
        return 0

    if not args.out:
        print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
