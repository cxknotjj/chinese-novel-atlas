# 由 scripts/sync_skills.py 从 scripts/novel_atlas/chunking/write.py 生成，请勿手改。
"""切分结果的落盘与输出：chapters/、front-matter、chunk-meta、终端与 JSON。"""

import json
import os
import re
import shutil
import sys
from pathlib import Path

from ..book import emit_json, write_meta
from ..store import atomic_write_text, replace_dir
from .rules import fallback_split

# 影响切章结果与章号的 CLI 输入（字段名, ctx 键, 默认值）。新增这类参数时
# 必须同步这里；tests/test_chunk_legado.py 会对比 parser 上与这里不一致的参数。
CHUNK_PARAMS = (
    ("limit", "limit", 0),
    ("range", "chapter_range", ""),
    ("min_chars", "min_chars", 300),
    ("forced_mode", "mode", ""),
)


def build_chunk_params(ctx):
    return {key: ctx.get(attr, default) for key, attr, default in CHUNK_PARAMS}


def build_chunks(hits, lines):
    """命中行 → 章节块：顺序号 + 原文号 + 首尾行 + 正文。返回 (chunks, renumbered)。

    输出编号用**顺序号**（legado 的 index）：按行位置从 1 连续编号。
    原文章号保存到 source_ch，供追溯「这章原文写的是第几章」。
    """
    renumbered = []
    if not hits:
        return fallback_split(lines), renumbered
    chunks = []
    for idx, h in enumerate(hits):
        source_ch = h["num"]
        ch = idx + 1
        if source_ch != ch:
            renumbered.append({"ch": ch, "source_ch": source_ch,
                               "title": h["title"]})
        h["source_ch"] = source_ch
        h["num"] = ch
        chunks.append(h)
    for idx, h in enumerate(chunks):
        h["start"] = h["line"] + 1
        h["end"] = chunks[idx + 1]["line"] if idx + 1 < len(chunks) else len(lines)
        h["_body"] = "\n".join(lines[h["start"]:h["end"]]).strip()
    return chunks, renumbered


def write_chapters(work_dir, chunks, front, min_chars):
    """写出 chapters/ 与 front-matter，返回 (records, total, skipped, dropped, ch_dir)。

    零章节不落盘：旧章节、front-matter 与元数据都保持原样，由调用方以失败结束。
    """
    records, total, skipped = [], 0, 0
    dropped = []          # 被 --min-chars 丢掉的章：只计数不够，要能指出是哪几章
    staged = []
    for c in chunks:
        body = re.sub(r"\n{3,}", "\n\n", c.get("_body", "")).strip()
        chars = len(re.sub(r"\s", "", body))
        if chars < min_chars:
            skipped += 1
            dropped.append({"ch": c["num"], "title": c["title"], "words": chars})
            continue
        name_f = f"ch-{c['num']:04d}.txt"
        staged.append((name_f, body))
        records.append({
            "ch": c["num"], "vol": c.get("vol"), "vol_name": c.get("volname"),
            "title": c["title"], "file": name_f, "words": chars,
            "source_ch": c.get("source_ch"),
        })
        total += chars

    ch_dir = work_dir / "chapters"
    if not records:
        return records, total, skipped, dropped, ch_dir

    tmp_dir = work_dir / f".chapters.tmp.{os.getpid()}"
    if tmp_dir.exists():
        shutil.rmtree(tmp_dir)
    tmp_dir.mkdir(parents=True)
    try:
        for name_f, body in staged:
            (tmp_dir / name_f).write_text(body, encoding="utf-8")
        replace_dir(tmp_dir, ch_dir)
    except BaseException:
        if tmp_dir.exists():
            shutil.rmtree(tmp_dir, ignore_errors=True)
        raise

    if front:
        atomic_write_text(work_dir / "front-matter.txt", front)
    return records, total, skipped, dropped, ch_dir


def build_meta(ctx):
    return {
        "source": Path(ctx["src"]).name,
        "encoding": ctx["enc"],
        "detected_mode": ctx["name"],
        "detected_desc": ctx["desc"],
        "used_fallback": ctx["used_fallback"],
        "candidates": ctx["diag"],
        "chapters_found": ctx["total_found"],
        "chapters_written": len(ctx["records"]),
        "chapters_skipped": ctx["skipped"],
        "skipped_chapters": ctx["dropped"],
        "absorbed_specials": ctx["absorbed"],
        "renumbered_chapters": ctx["renumbered"],
        "total_chars": ctx["total"],
        "volume_count": len({r["vol"] for r in ctx["records"] if r["vol"]}),
        "has_front_matter": bool(ctx["front"]),
        "chapters": ctx["records"],
        # 分章输入参数：扩章时用同一口径重切，章号才稳定、旧批次才能断点续跑。
        "chunk_params": build_chunk_params(ctx),
    }


def emit_result(work_dir, meta):
    """--json：把同一份事实按稳定字段名输出，含需要用户处理的提醒。

    返回进程退出码：零章节是整体失败（1），部分短章被跳过仍是成功（0）。
    """
    recs = meta["chapters"]
    warns = []
    if not recs:
        warns = [f"没有写出任何章节：切出 {meta['_chunks']} 块，全部短于 --min-chars {meta['_min']}",
                 "短篇/样书加 --min-chars 0 重跑；否则先确认章节标题被识别（可用 --mode 强制模式）"]
    elif meta["chapters_skipped"]:
        warns = [f"{meta['chapters_skipped']} 章短于 --min-chars {meta['_min']}，未写入 chapters/、"
                 f"也不会进入抽取（章号见 skipped_chapters）；原文确有短章就加 --min-chars 0 重跑"]
    code = 0 if recs else 1
    emit_json("chunk", work_dir, code,
              status="needs_attention" if not recs else None,
              source=meta["source"], encoding=meta["encoding"],
              mode=meta["detected_mode"], mode_desc=meta["detected_desc"],
              used_fallback=meta["used_fallback"],
              chapters_found=meta["chapters_found"], chapters_written=len(recs),
              chapters_skipped=meta["chapters_skipped"],
              skipped_chapters=meta["skipped_chapters"],
              absorbed_specials=meta["absorbed_specials"] or None,
              total_chars=meta["total_chars"], volume_count=meta["volume_count"],
              has_front_matter=meta["has_front_matter"],
              renumbered_chapters=meta["renumbered_chapters"] or None,
              chapters=recs, warnings=warns or None)
    return code


def print_report(ctx, meta, ch_dir):
    records = ctx["records"]
    total = ctx["total"]
    dropped = ctx["dropped"]
    skipped = ctx["skipped"]
    min_chars = ctx["min_chars"]
    front = ctx["front"]
    name, desc = ctx["name"], ctx["desc"]

    if ctx["quiet"]:
        print(f"{name}\t{len(records)}\t{total}")
        if not records:
            print(f"⚠ 没有写出任何章节：{len(ctx['chunks'])} 块全部短于 --min-chars {min_chars}，"
                  "短篇/样书加 --min-chars 0 重跑", file=sys.stderr)
        elif dropped:
            print(f"⚠ {skipped} 章短于 --min-chars {min_chars} 未写入，"
                  f"章号见 chunk-meta.json 的 skipped_chapters", file=sys.stderr)
        return

    print(f"编码        {ctx['enc']}")
    print(f"采用模式    {name}（{desc}）" + ("  ⚠ 兜底切分" if ctx["used_fallback"] else ""))
    if not ctx["forced"]:
        print("候选诊断")
        for d in sorted(ctx["diag"], key=lambda x: str(x.get("score")), reverse=True)[:4]:
            mark = " ←" if d["mode"] == name else ""
            print(f"  {d['mode']:<14} 命中 {d['hits']:>5}  "
                  f"递增率 {d.get('inc_rate', '-'):<6}  得分 {d.get('score', '-')}{mark}")
    print(f"写出章节    {len(records)}（跳过 {skipped} 个过短章）")
    if ctx["absorbed"]:
        shown = "、".join(ctx["absorbed"][:6]) + ("…" if len(ctx["absorbed"]) > 6 else "")
        print(f"特殊标题    {shown}（{len(ctx['absorbed'])} 个没占到空章号，"
              "正文已并入相邻章节/前言，未挤掉任何真章）")
    print(f"总字数      {total:,}")
    if records:
        ws = [r["words"] for r in records]
        print(f"章字数      {min(ws)} ~ {max(ws)}，平均 {total // len(records)}")
        print(f"首章        {records[0]['vol_name'] or ''} {records[0]['title']}".strip())
        print(f"末章        {records[-1]['vol_name'] or ''} {records[-1]['title']}".strip())
    if front:
        print(f"前言        front-matter.txt（{len(re.sub(chr(92) + 's', '', front))} 字）")
    print(f"输出        {ch_dir}")
    if dropped and records:
        print()
        print(f"⚠ {skipped} 章不足 --min-chars {min_chars} 字，未写入 chapters/：")
        for d in dropped[:8]:
            print(f"    ch{d['ch']:<4} {d['words']:>4} 字  {d['title'][:32]}")
        if len(dropped) > 8:
            print(f"    …另有 {len(dropped) - 8} 章，完整清单见 chunk-meta.json")
        print(f"  这些章不会进入抽取，后续章节覆盖率按 {len(records)}/{ctx['total_found']} 算。")
        print("  原文确有短章（一段话成章、卷末短章）就加 --min-chars 0 重跑。")
    if not records and ctx["chunks"]:
        print()
        print(f"⚠ 没有写出任何章节：切出 {len(ctx['chunks'])} 块，全部短于 --min-chars {min_chars}")
        print("  短篇/样书加 --min-chars 0 重跑；否则先确认章节标题被识别（可用 --mode 强制模式）")


def save_meta(work_dir, meta):
    atomic_write_text(work_dir / "chunk-meta.json",
                      json.dumps(meta, ensure_ascii=False, indent=2))
    # 顺带把书身份落个初值：merge 会在此基础上补齐并写回，之后重跑不必再传标注参数。
    write_meta(work_dir, {"source_file": meta["source"]})
