#!/usr/bin/env python3
"""审计 gold set 与原文的一致性。

只做「能机械判定」的检查，判不了的不猜：

  1. first_ch    名字/别名在正文中最早出现在哪一章，与标注是否一致
  2. alias       别名是否出现在标注的 first_ch 之前（说明首现章标晚了）
  3. collide     同一别名被多个条目共用（必然导致首现章/归并出错）
  4. absent      名字与别名在 1..limit 章内一次都没出现
  5. relation    两端是否在某一章同章出现（没有同章共现的边，证据最弱）
  6. foreshadow  keys 是否真出现在 plant_ch
  7. realm       境界名与其别名的最早出现章

用法:
    python eval/audit_gold.py --gold eval/gold/凡人修仙传-1-200.json \
        --chapters output/凡人修仙传/chapters [--limit 200] [--json]
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

CHAPTER_FILE = re.compile(r"ch-(\d+)\.txt$")


def load_chapters(directory: Path, limit: int) -> dict[int, str]:
    out = {}
    for f in sorted(directory.iterdir()):
        m = CHAPTER_FILE.search(f.name)
        if not m:
            continue
        n = int(m.group(1))
        if n > limit:
            continue
        out[n] = f.read_text(encoding="utf-8", errors="replace")
    return out


def earliest(chapters: dict[int, str], needles) -> tuple[int | None, str | None]:
    """返回最早命中的章号与该章命中的词；needles 为空返回 (None, None)。"""
    best = (None, None)
    for n in sorted(chapters):
        text = chapters[n]
        for w in needles:
            if w and w in text:
                return n, w
    return best


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="审计 gold set 与原文的一致性")
    ap.add_argument("--gold", required=True)
    ap.add_argument("--chapters", required=True)
    ap.add_argument("--limit", type=int, default=200)
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)

    gold = json.loads(Path(args.gold).read_text(encoding="utf-8"))
    chapters = load_chapters(Path(args.chapters), args.limit)
    if not chapters:
        raise SystemExit(f"{args.chapters} 里没有章节文件")

    findings: list[dict] = []

    def add(kind, level, subject, message, **extra):
        findings.append({"kind": kind, "level": level, "subject": subject,
                         "message": message, **extra})

    # ---- 别名共用 ----
    owner: dict[str, list[str]] = defaultdict(list)
    for e in gold.get("entities") or []:
        owner[e["name"]].append(e["name"])
        for a in e.get("aliases") or []:
            owner[a].append(e["name"])
    for e in gold.get("places") or []:
        owner[e["name"]].append(e["name"])
        for a in e.get("aliases") or []:
            owner[a].append(e["name"])
    for name, users in owner.items():
        if len(set(users)) > 1:
            add("collide", "high", name,
                f"「{name}」同时属于 {' / '.join(sorted(set(users)))}",
                users=sorted(set(users)))

    # ---- 实体的首现章 ----
    for kind, items in (("entity", gold.get("entities") or []),
                        ("place", gold.get("places") or [])):
        for it in items:
            name = it["name"]
            first = it.get("first_ch")
            # 描述性命名的条目（原文只有「某掌门」「内殿」这类泛称、且同名可能
            # 指别人）没法按字符串找首现。标了 name_source=descriptive 就跳过
            # 首现/缺失检查，由 first_ch_note 说明依据，不制造假错误。
            if it.get("name_source") == "descriptive":
                continue
            # surface 是「正名不字面出现」时的原文写法（如「陈氏家族的大公子」），
            # 只用于核验，不参与别名词表，避免把描述性称呼当别名。
            surface = it.get("surface") or []
            name_ch, _ = earliest(chapters, [name, *surface])
            all_ch, hit_word = earliest(
                chapters, [name, *surface, *(it.get("aliases") or [])])
            if name_ch is None and all_ch is None:
                add("absent", "high", name,
                    f"名字与别名在 1..{args.limit} 章内都没出现", first_ch=first)
                continue
            if all_ch != first:
                level = "high" if all_ch < (first or 10 ** 6) else "medium"
                if it.get("first_ch_note"):
                    level = "low"   # 标注者已说明「物体先于命名出场」
                add("first_ch", level, name,
                    f"标注 first_ch={first}，原文最早出现在第 {all_ch} 章"
                    f"（命中「{hit_word}」）",
                    first_ch=first, actual=all_ch, hit=hit_word)
            elif name_ch != first:
                add("first_ch", "low", name,
                    f"first_ch={first} 靠别名「{hit_word}」命中，本名首现在第 {name_ch} 章",
                    first_ch=first, actual=name_ch, hit=hit_word)

    # ---- 境界 ----
    for r in gold.get("realms") or []:
        ch, word = earliest(chapters, [r["name"], *(r.get("aliases") or [])])
        if ch != r.get("first_ch"):
            add("realm", "low" if r.get("first_ch_note") else "high", r["name"],
                f"标注 first_ch={r.get('first_ch')}，原文「{word}」最早出现在第 {ch} 章",
                first_ch=r.get("first_ch"), actual=ch, hit=word)

    # ---- 关系 ----
    names = {e["name"] for e in gold.get("entities") or []}
    names |= {p["name"] for p in gold.get("places") or []}
    surface_of = {it["name"]: it.get("surface") or []
                  for it in (gold.get("entities") or []) + (gold.get("places") or [])}
    alias_of = {it["name"]: it.get("aliases") or []
                for it in (gold.get("entities") or []) + (gold.get("places") or [])}
    for r in gold.get("relations") or []:
        s, t = r["s"], r["t"]
        if s not in names or t not in names:
            add("relation", "high", f"{s} —{r.get('type')}→ {t}",
                "端点不在 entities/places 里")
            continue
        def hit(text, who):
            words = [who, *surface_of.get(who, []), *alias_of.get(who, [])]
            return any(w in text for w in words)

        both = [n for n in sorted(chapters)
                if hit(chapters[n], s) and hit(chapters[n], t)]
        if not both:
            add("relation", "medium", f"{s} —{r.get('type')}→ {t}",
                f"两端在 1..{args.limit} 章内没有任何同章共现")
        # 关系的 first_ch 是「关系成立」的章，不等于「两人首次同章」——
        # 墨大夫与韩立第 5 章就同章，师徒关系成立；夺舍冲突要到第 56 章。
        # 所以这里不校验 first_ch，只看有没有同章共现。

    # ---- 伏笔 ----
    for f in gold.get("foreshadows") or []:
        plant = f.get("plant_ch")
        keys = [k for k in (f.get("keys") or []) if k]
        text = chapters.get(plant or 0)
        if text is None:
            add("foreshadow", "high", f["id"], f"plant_ch={plant} 不在章节范围内")
            continue
        if not any(k in text for k in keys):
            near = [n for n in sorted(chapters)
                    if any(k in chapters[n] for k in keys)]
            add("foreshadow", "high", f["id"],
                f"第 {plant} 章找不到任何 key（{keys}）",
                near=[n for n in near if n <= (plant or 0)][-3:] +
                     [n for n in near if n > (plant or 0)][:3])

    # ---- 输出 ----
    order = {"high": 0, "medium": 1, "low": 2}
    findings.sort(key=lambda x: (order[x["level"]], x["kind"], str(x["subject"])))
    summary = {}
    for f in findings:
        summary[f["kind"]] = summary.get(f["kind"], 0) + 1

    if args.json:
        print(json.dumps({"limit": args.limit, "chapters": len(chapters),
                          "findings": findings, "summary": summary},
                         ensure_ascii=False, indent=2))
        return 0 if not by_high(findings) else 1

    print(f"原文 {len(chapters)} 章 · 实体 {len(gold.get('entities') or [])}"
          f" · 地点 {len(gold.get('places') or [])}"
          f" · 关系 {len(gold.get('relations') or [])}"
          f" · 伏笔 {len(gold.get('foreshadows') or [])}")
    print("问题 " + ("，".join(f"{k} {v}" for k, v in sorted(summary.items()))
                     or "0"))
    print()
    mark = {"high": "!!", "medium": "! ", "low": "  "}
    for f in findings:
        print(f"{mark[f['level']]} [{f['kind']}] {f['subject']}：{f['message']}")
    return 0 if not by_high(findings) else 1


def by_high(findings) -> list[dict]:
    return [f for f in findings if f["level"] == "high"]


if __name__ == "__main__":
    sys.exit(main())
