#!/usr/bin/env python3
# 由 scripts/sync_skills.py 从 scripts/mentions.py 生成，请勿手改。
# -*- coding: utf-8 -*-
"""mentions.py — 追踪每条伏笔的关键词在全文中的提及轨迹。

为什么需要它：
    只按「埋设章到当前章跨了多少章」判超期，会产生大量假阳性。
    一个第 7 章埋下、第 196 章还在提的主线伏笔，跨度 190 章，
    但它根本没被遗忘——真正该报警的是「埋下后就不再提」的那种。

    加了「最后一次提及」这个维度后，超期判定才有意义：
        span      = 当前章 - 埋设章          （埋了多久）
        silent    = 当前章 - 最后提及章      （多久没管它）
    判超期看 silent，不看 span。

关键词怎么选：
    优先用伏笔 content 里出现的**实体名/别名**（85% 的伏笔能命中），
    再按稀有度过滤——出现在超过 10% 章节的名字没有区分度
    （"主角名"每章都有，不能当指纹；"某专有词"只在 7 章出现，才是好指纹）。

用法：
    python "<SKILL_DIR>/scripts/mentions.py" --book "output/我的书"            # 生成 mentions.json（scan）
    python "<SKILL_DIR>/scripts/mentions.py" --book "output/我的书" report     # 顺带打印统计
    python "<SKILL_DIR>/scripts/mentions.py" --book "output/我的书" apply      # 写回 last_mention_ch
    python "<SKILL_DIR>/scripts/mentions.py" --book "output/我的书" places
        # 反查地点名/别名的首现章，交叉校验 atlas/places.json 里的 first_ch
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _bootstrap  # noqa: E402,F401  (支持扁平模块分发形态)
from novel_atlas.book import add_book, add_json, book_of, emit_json, chapter_files  # noqa: E402
from novel_atlas.store import ALL_DOMAINS, AtlasStore  # noqa: E402

from bisect import bisect_right  # noqa: E402
from collections import Counter  # noqa: E402

# 出现在太多章里的名字不能当指纹
MAX_DF_RATIO = 0.10
# 至少这么长才算有效关键词（单字名误报太多）
MIN_KW_LEN = 2


def load_chapters(ch_dir, up_to=None):
    """把所有章节拼成一个大字符串，同时记录每章在其中的区间。

    up_to: 只收章号不超过它的章节。分析只覆盖前 N 章时，必须传 N ——
    否则会把还没分析的后文算进「最后提及」，沉默时长全部失真。
    """
    files = chapter_files(ch_dir)
    if not files:
        raise SystemExit(f"{ch_dir} 里没有 ch-*.txt，请先跑 chunk.py")

    parts, spans = [], []
    pos = 0
    for ch, p in files:
        if up_to is not None and ch > up_to:
            continue
        t = p.read_text(encoding="utf-8", errors="replace")
        spans.append((ch, pos, pos + len(t)))
        parts.append(t)
        pos += len(t) + 1          # +1 对应 join 的换行
    return "\n".join(parts), spans


def chapters_of(corpus, spans, needle):
    """返回 needle 出现过的章号列表（升序去重）。"""
    if not needle:
        return []
    starts = [s[1] for s in spans]
    found = set()
    i = corpus.find(needle)
    while i >= 0:
        idx = bisect_right(starts, i) - 1
        if idx >= 0:
            found.add(spans[idx][0])
        i = corpus.find(needle, i + 1)
    return sorted(found)


def entity_names(data):
    """收集所有实体名与别名，外加真实地点名/别名（不含虚拟容器）。

    地名也是专名：伏笔描述里写「南溪镇」应当能被追踪，不能因为只扫
    entities 就判「无稀有专名」。virtual 容器是挂载用的伪地名，排除。
    """
    names = set()
    for e in data.get("entities") or []:
        for n in [e.get("name")] + list(e.get("aliases") or []):
            if n and len(n) >= MIN_KW_LEN:
                names.add(n)
    for p in data.get("places") or []:
        if p.get("virtual"):
            continue
        for n in [p.get("name")] + list(p.get("aliases") or []):
            if n and len(n) >= MIN_KW_LEN:
                names.add(n)
    return names


def pick_keywords(content, names, df, total_ch):
    """从伏笔描述里挑出有区分度的关键词。

    df: {name: 出现在多少章}，由调用方预先算好。
    """
    hits = [n for n in names if n in content]
    # 先按稀有度排（出现章数少的优先），再按长度（长的更具体），最后按名字
    # 兜底：三层键保证同一份数据每次跑出同一组关键词。
    hits.sort(key=lambda n: (df.get(n, 0), -len(n), n))
    limit = max(2, int(total_ch * MAX_DF_RATIO))
    keep = [n for n in hits if df.get(n, 0) <= limit]
    return keep[:3] if keep else hits[:1]


def check_place_first(data, corpus, spans):
    """复用指纹词能力反查地点首现章，输出与 first_ch 不一致的候选。

    只做交叉校验，不自动改数据：别名/简称可能误命中，需人工确认后再回写。
    """
    rows = []
    for p in data.get("places") or []:
        if p.get("virtual"):
            continue
        needles = [p.get("name")] + list(p.get("aliases") or [])
        needles = [n for n in needles if n and len(n) >= MIN_KW_LEN]
        if not needles:
            continue
        hits = sorted(set().union(*(set(chapters_of(corpus, spans, n)) for n in needles)))
        if not hits:
            continue
        declared = p.get("first_ch")
        first = hits[0]
        if isinstance(declared, int) and declared != first:
            rows.append({
                "id": p.get("id"), "name": p.get("name"),
                "first_ch": declared, "text_first_ch": first,
                "delta": first - declared, "keywords": needles,
                "mentions": hits[:20],
            })
    return rows


def build_parser() -> argparse.ArgumentParser:
    """只建 parser，不解析参数；供 MCP / JSON Schema 反射使用。"""
    ap = argparse.ArgumentParser(
        description="伏笔提及追踪（沉默时长 / 状态重算）",
        epilog="不带子命令时等同 scan（只生成 mentions.json，不改 atlas/）。")
    add_book(ap, required=False, help_text="书目录（含 atlas/ 与 chapters/）")
    sub = ap.add_subparsers(dest="mode", metavar="{scan,report,apply,places}")

    sub.add_parser("scan", help="生成 mentions.json（默认，不改 atlas/）")
    p_report = sub.add_parser("report", help="扫描后打印沉默时长统计")
    p_report.add_argument("--min-silent", type=int, default=50,
                          help="只列沉默超过这么多章的（默认 50）")
    sub.add_parser("apply", help="把重算后的提及状态写回 atlas/")
    sub.add_parser("places", help="反查地点首现章，产出 place-first-check.json")
    add_json(ap)
    for _p in sub.choices.values():
        add_json(_p, hidden=True)
        add_book(_p, hidden=True)
        _p.set_defaults(needs_book=True)
    return ap


def main():
    ap = build_parser()
    args = ap.parse_args()
    if not getattr(args, "book", None):
        ap.error("--book 需要书目录，例如 --book output/某书")
    if not args.mode:
        args.mode = "scan"
    args.min_silent = getattr(args, "min_silent", 50)
    args.report = args.mode == "report"
    args.apply = args.mode == "apply"
    args.check_places = args.mode == "places"

    # --json 时人读输出改走 stderr，stdout 只留最后那一个 JSON。
    _saved_stdout = sys.stdout
    if args.json:
        sys.stdout = sys.stderr

    root = book_of(args.book)
    data = AtlasStore(root, needs=ALL_DOMAINS).data

    # 沉默时长只能在「已分析到的章」里算。原文有 2443 章、只拆了前 500 章时，
    # 用全 2443 章做分母会让每条伏笔都显示沉默上千章，并把错误的 status 写回去。
    analyzed = max((c.get("ch") or 0 for c in data.get("chapters") or []), default=0) or None
    corpus, spans = load_chapters(root / "chapters", up_to=analyzed)
    total_ch = len(spans)
    live = max(ch for ch, _, _ in spans)

    on_disk = len(list((root / "chapters").glob("ch-*.txt")))
    if analyzed and on_disk > total_ch:
        print(f"注意：原文 {on_disk} 章，只算已分析的 {total_ch} 章（第 {live} 章为止）")

    if args.check_places:
        rows = check_place_first(data, corpus, spans)
        dst = root / "place-first-check.json"
        dst.write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"地点首现交叉校验：{len(rows)} 条与 first_ch 不一致 → {dst}")
        for row in rows[:12]:
            print(f"  {row['id']:<28} 标注 {row['first_ch']:>4} · 原文 {row['text_first_ch']:>4}"
                  f"  {row['name']}")
        if args.apply:
            print("  注意：--apply 只写回伏笔提及；地点 first_ch 需人工确认后修改")

    names = entity_names(data)
    # 先算每个实体的文档频率，用于稀有度过滤
    df = {}
    for n in names:
        df[n] = len(chapters_of(corpus, spans, n))

    out, no_kw = {}, []
    for f in data.get("foreshadows") or []:
        fid = f.get("id")
        content = f.get("content") or ""
        kws = pick_keywords(content, names, df, total_ch)
        if not kws:
            # 没匹配到实体名时给可执行建议，别只报一个数字。
            # 候选按 (稀有度, 长度, 名字) 排：前三项常并列，名字兜底保证两次
            # 运行给出同一份提示（实体名来自 set，不兜底会随进程哈希变）。
            candidates = [n for n in names if n not in content and len(n) >= 2]
            candidates.sort(key=lambda n: (df.get(n, 0), -len(n), n))
            no_kw.append({"id": fid, "content": content[:48],
                          "suggest": candidates[:3]})
            continue
        chs = sorted(set().union(*(set(chapters_of(corpus, spans, k)) for k in kws)))
        # 只看埋设之后（含埋设章）
        chs = [c for c in chs if c >= (f.get("plant_ch") or 0)]
        last = chs[-1] if chs else None
        out[fid] = {
            "keywords": kws,
            "mentions": chs,
            "last_mention_ch": last,
            "silent": (live - last) if last else None,
        }

    dst = root / "mentions.json"
    dst.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")

    print(f"章节 {total_ch} · 已分析到第 {live} 章")
    print(f"伏笔 {len(data.get('foreshadows') or [])} 条，追踪成功 {len(out)} 条"
          f"（{'%d 条无可用关键词' % len(no_kw) if no_kw else '全部命中'}）")
    for row in no_kw:
        hint = (f"这条描述里没有实体名；本书稀有专名例如 {', '.join(row['suggest'])}，"
                f"确认对得上再写进 content" if row["suggest"]
                else "无稀有专名，改为从原文补关键词")
        print(f"  未匹配 {row['id']}：{row['content']} → {hint}")
    print(f"输出 {dst}")

    thr = changed = None
    if args.apply:
        # 直接写回 atlas/，省掉「merge 要跑两次」的别扭。
        # status 的重算复用 merge.py 的规则，保证只有一处真源。
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        from merge import apply_status

        for f in data.get("foreshadows") or []:
            rec = out.get(f.get("id"))
            if rec:
                f["last_mention_ch"] = rec.get("last_mention_ch")
                f["keywords"] = rec.get("keywords") or []
        thr, changed = apply_status(data)
        from novel_atlas.store import write_atlas
        target = write_atlas(root, data)
        print(f"已写回 {target}：阈值 {thr} 章，{changed} 条状态被修正")

    if args.report:
        content_of = {f.get("id"): (f.get("content") or "")
                      for f in data.get("foreshadows") or []}
        rows = [(fid, v) for fid, v in out.items() if v["silent"] is not None]
        rows.sort(key=lambda kv: -kv[1]["silent"])
        print(f"\n=== 沉默最久的 {min(12, len(rows))} 条 ===")
        print(f"  {'沉默':>5}  {'最后提及':>8}  伏笔  摘要")
        for fid, v in rows[:12]:
            # 只打关键词时，两条伏笔共用同一个关键词会输出两行一模一样的内容；
            # 带上 id 与摘要前 12 字，才分得清是哪一条。
            print(f"  {v['silent']:>5}  {v['last_mention_ch']:>8}  {fid}  "
                  f"{content_of.get(fid, '')[:12]}  {'/'.join(v['keywords'])}")
        active = [v for _, v in rows if v["silent"] <= args.min_silent]
        print(f"\n线索仍活跃（沉默 ≤{args.min_silent} 章）：{len(active)} 条")
        print(f"线索已断（沉默 >{args.min_silent} 章）：{len(rows) - len(active)} 条")

    if args.json:
        sys.stdout = _saved_stdout
        silent = sorted([(k, v) for k, v in out.items() if v["silent"] is not None],
                        key=lambda kv: -kv[1]["silent"])[:12]
        emit_json(f"mentions {args.mode}", root, 0,
                  chapters={"total": total_ch, "analyzed_to": live, "on_disk": on_disk},
                  foreshadows={"total": len(data.get("foreshadows") or []),
                               "tracked": len(out), "no_keyword": no_kw},
                  mentions_file=str(dst),
                  applied=bool(args.apply), threshold=thr, applied_changes=changed,
                  most_silent=[{"id": k, **v} for k, v in silent])
        return 0


if __name__ == "__main__":
    main()
