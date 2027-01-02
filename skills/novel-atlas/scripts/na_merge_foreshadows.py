# 由 scripts/sync_skills.py 从 scripts/novel_atlas/merge/foreshadows.py 生成，请勿手改。
"""伏笔：内容归并、mentions 轨迹并入、人工回收注记、复核清单、派生状态重算。"""

import json
from pathlib import Path

from ..book import CONFIDENCE_OF, CONFIDENCE_RANK
from ..evidence import read_chapter_lines
from ..foreshadow_rules import (REVIEW_HIGH_IMPORTANCE, REVIEW_LONG_SPAN,
                                expected_status, threshold)
from ..names import foreshadow_id, norm, sim
from ..store import atomic_write_text

OVERRIDES_FILE = "foreshadow_overrides.json"
REVIEW_FILE = "foreshadow-review.json"
_OVERRIDE_KEYS = ("id", "payoff_ch", "payoff_p", "note")
_QUOTE_LIMIT = 120


class ForeshadowOverrideError(ValueError):
    """foreshadow_overrides.json 内容不合法（merge 应报错退出，不写 atlas）。"""


def merge_foreshadows(batches, taken_ids=None, with_map=False):
    """按内容相似度归并同一条伏笔；id 保证全局唯一。

    `with_map=True` 时多返回 `id_map`（批次里写的 id → 最终 id），供章节的
    `new_foreshadows` 重映射。同一 id 落到两条不同内容上时，映射取先出现的
    那条（基 id 归它），后一条已被 `_2` 区分——这种输入本身指不清，由跨批检查
    报出来，这里不猜。
    """
    pool = []
    landed = []          # 每个 pool 条目收到的原始 id，按批次顺序
    for _, b in batches:
        for f in b.get("foreshadows", []):
            content = f.get("content", "")
            dup = None
            for i, ex in enumerate(pool):
                score = sim(content, ex.get("content", ""))
                if score <= 0.62:
                    continue
                # 线索不同时先不合并，避免把两条并行的坑揉成一条；
                # 但文字几乎一模一样（>=0.92）时，线索标签不同也视为同一条
                if (score < 0.92 and f.get("thread") and ex.get("thread")
                        and norm(f["thread"]) != norm(ex["thread"])):
                    continue
                dup = i
                break
            if dup is not None:
                ex = pool[dup]
                landed[dup].append(f.get("id"))
                if len(f.get("note") or "") > len(ex.get("note") or ""):
                    ex["note"] = f["note"]
                if f.get("payoff_ch") and not ex.get("payoff_ch"):
                    ex["payoff_ch"] = f["payoff_ch"]
                    ex["payoff_evidence"] = f.get("payoff_evidence")
                ex["importance"] = max(ex.get("importance") or 0.5,
                                       f.get("importance") or 0.5)
                # confidence 与 importance 相反：取最差一档，别让高置信盖掉低置信
                conf = CONFIDENCE_RANK.get(f.get("confidence"))
                if conf is not None:
                    prev = CONFIDENCE_RANK.get(ex.get("confidence"), CONFIDENCE_RANK["high"])
                    ex["confidence"] = CONFIDENCE_OF[min(conf, prev)]
            else:
                pool.append(dict(f))
                landed.append([f.get("id")])

    taken = set(taken_ids or ())
    out, id_map = [], {}
    for i, f in enumerate(pool, 1):
        # 缺 id 的伏笔按 content 确定性派生（不同内容不会撞同一 slug）；显式 id
        # 与目录 id 一律保留，存量批次产物不变。
        base = f.get("id") or foreshadow_id(f.get("content")) or f"f_{i:03d}"
        final, n = base, 2
        while final in taken:
            final = f"{base}_{n}"
            n += 1
        taken.add(final)
        f["id"] = final
        out.append(f)
        # setdefault：先出现的占位，与实体 id_map 的顺序口径一致。
        id_map.setdefault(final, final)
        for old in landed[i - 1]:
            if isinstance(old, str) and old:
                id_map.setdefault(old, final)
    if with_map:
        return out, id_map
    return out


def attach_mentions(root, fores):
    """把 mentions.json 的提及轨迹并入伏笔（若已跑过 mentions.py）。

    有它之后，超期判定从「埋了多少章」升级为「多久没被提及」：
    第 7 章埋、第 196 章还在提的主线伏笔不会被误报，而埋下就再没管的才会。
    """
    p = Path(root) / "mentions.json"
    if not p.exists():
        return 0
    try:
        m = json.loads(p.read_text(encoding="utf-8"))
    except Exception as e:
        print(f"  ⚠ mentions.json 解析失败：{e}")
        return 0
    n = 0
    for f in fores:
        rec = m.get(f.get("id"))
        if not rec:
            continue
        f["last_mention_ch"] = rec.get("last_mention_ch")
        f["keywords"] = rec.get("keywords") or []
        n += 1
    return n


def _is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def read_foreshadow_overrides(root):
    """读书根 foreshadow_overrides.json；不存在返回 []，格式错误抛 ForeshadowOverrideError。"""
    p = Path(root) / OVERRIDES_FILE
    if not p.exists():
        return []
    try:
        raw = json.loads(p.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise ForeshadowOverrideError(f"{OVERRIDES_FILE} 不是合法 JSON：{e}") from e
    if not isinstance(raw, list):
        raise ForeshadowOverrideError(f"{OVERRIDES_FILE} 顶层必须是数组")
    return raw


def apply_foreshadow_overrides(root, fores, chapters_dir, max_ch):
    """应用人工回收注记（只支持「标为已回收」）；先全量校验再写入，返回条数。

    每条 `{id, payoff_ch, payoff_p, note?}`：按 `chapters/` 第 payoff_p 个非空段
    回填 `payoff_evidence`（quote 取前 120 字逐字前缀，与 hook_p 同口径）；随后
    `apply_status` 会按 payoff_ch 把它派生为 paid。任何一条不合法都抛
    ForeshadowOverrideError，调用方报错退出、不写半份档案。
    """
    items = read_foreshadow_overrides(root)
    if not items:
        return 0
    ch_dir = Path(chapters_dir) if chapters_dir else None
    if ch_dir is None or not ch_dir.is_dir():
        raise ForeshadowOverrideError(
            f"{OVERRIDES_FILE} 需要 chapters/ 原文回填 payoff_evidence，但找不到 {ch_dir}")
    by_id = {f.get("id"): f for f in fores}
    seen = set()
    planned = []
    for i, item in enumerate(items, 1):
        where = f"{OVERRIDES_FILE} 第 {i} 条"
        if not isinstance(item, dict):
            raise ForeshadowOverrideError(f"{where}：必须是对象")
        extra = sorted(set(item) - set(_OVERRIDE_KEYS))
        if extra:
            raise ForeshadowOverrideError(f"{where}：未知字段 {'、'.join(extra)}")
        fid = item.get("id")
        if not isinstance(fid, str) or not fid.strip():
            raise ForeshadowOverrideError(f"{where}：缺少 id")
        if fid in seen:
            raise ForeshadowOverrideError(f"{where}：id {fid} 重复")
        seen.add(fid)
        f = by_id.get(fid)
        if f is None:
            raise ForeshadowOverrideError(f"{where}：id {fid} 不在伏笔台账里")
        if f.get("evergreen"):
            raise ForeshadowOverrideError(
                f"{where}：{fid} 是 evergreen 常驻设定，不参与回收判定，不能标已回收")
        if f.get("status") == "dropped":
            raise ForeshadowOverrideError(f"{where}：{fid} 已标 dropped，本轮不覆盖已有状态")
        if f.get("payoff_ch") or f.get("status") == "paid":
            raise ForeshadowOverrideError(f"{where}：{fid} 已有回收章，本轮不覆盖已有状态")
        plant = f.get("plant_ch")
        if not _is_int(plant):
            raise ForeshadowOverrideError(f"{where}：{fid} 缺少 plant_ch，无法核对回收章")
        payoff_ch = item.get("payoff_ch")
        if not _is_int(payoff_ch):
            raise ForeshadowOverrideError(f"{where}：payoff_ch 必须是整数")
        if payoff_ch <= plant:
            raise ForeshadowOverrideError(
                f"{where}：payoff_ch={payoff_ch} 必须大于 plant_ch={plant}")
        if max_ch <= 0 or payoff_ch > max_ch:
            raise ForeshadowOverrideError(
                f"{where}：payoff_ch={payoff_ch} 超过已分析最大章 {max_ch}")
        payoff_p = item.get("payoff_p")
        if not _is_int(payoff_p) or payoff_p < 1:
            raise ForeshadowOverrideError(f"{where}：payoff_p 必须是 ≥1 的整数")
        if "note" in item and not isinstance(item["note"], str):
            raise ForeshadowOverrideError(f"{where}：note 必须是字符串")
        chap_file = ch_dir / f"ch-{payoff_ch:04d}.txt"
        lines = read_chapter_lines(ch_dir, payoff_ch)
        if not chap_file.exists() or not lines:
            raise ForeshadowOverrideError(
                f"{where}：缺少可用原文 chapters/ch-{payoff_ch:04d}.txt，无法回填 payoff_evidence")
        if payoff_p > len(lines):
            raise ForeshadowOverrideError(
                f"{where}：payoff_p={payoff_p} 越界（ch{payoff_ch} 共 {len(lines)} 段）")
        planned.append((f, payoff_ch, {
            "coordinate": f"ch{payoff_ch}:p{payoff_p}",
            "quote": lines[payoff_p - 1][:_QUOTE_LIMIT],
        }))
    for f, payoff_ch, evidence in planned:
        f["payoff_ch"] = payoff_ch
        f["payoff_evidence"] = evidence
    return len(planned)


def build_foreshadow_review(fores):
    """生成复核清单：只收 overdue，按信号给线索，不改变任何状态。"""
    paid_threads = {f.get("thread") for f in fores
                    if f.get("status") == "paid" and f.get("thread")}
    items = []
    for f in fores:
        if f.get("status") != "overdue":
            continue
        signals = []
        thread = f.get("thread")
        if thread and thread in paid_threads:
            signals.append("same_thread_paid")
        importance = f.get("importance")
        imp_ok = isinstance(importance, (int, float)) and not isinstance(importance, bool)
        if imp_ok and importance >= REVIEW_HIGH_IMPORTANCE:
            signals.append("high_importance")
        plant = f.get("plant_ch")
        last = f.get("last_mention_ch")
        if _is_int(plant) and _is_int(last) and last - plant >= REVIEW_LONG_SPAN:
            signals.append("long_span")
        items.append({
            "id": f.get("id"),
            "content": f.get("content"),
            "plant_ch": plant,
            "last_mention_ch": last,
            "thread": thread,
            "importance": importance,
            "keywords": f.get("keywords") or [],
            "signals": signals,
        })
    items.sort(key=lambda x: (
        -len(x["signals"]),
        -(x["importance"] if isinstance(x["importance"], (int, float))
          and not isinstance(x["importance"], bool) else 0),
        -(x["last_mention_ch"] if _is_int(x["last_mention_ch"]) else 0),
        x["id"] or "",
    ))
    return {"total": len(items), "items": items}


def write_foreshadow_review(root, fores):
    """写出 `<书目录>/foreshadow-review.json`（覆盖旧文件，稳定 LF）；返回内容。"""
    data = build_foreshadow_review(fores)
    atomic_write_text(
        Path(root) / REVIEW_FILE,
        json.dumps(data, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8", newline="\n")
    return data


def apply_status(data):
    """按 schema 的派生规则重算 foreshadow.status（存储值不可信）。

    阈值按**已分析到的章数**算，而不是全书总章数：只拆了前 200 章时，
    用 2443 章的 15%（366 章）做阈值会让所有坑永远不超期。

    判定优先看 silent（距最后一次提及过了多久），没有提及数据时退回 span：
    「埋了很久但一直在提」的伏笔不算超期，那是有意经营的长线。
    """
    meta = data["meta"]
    live = max((c["ch"] for c in data["chapters"]), default=0)
    total = meta.get("chapters") or live
    thr = threshold(live, total)
    changed = 0
    for f in data["foreshadows"]:
        if f.get("status") == "dropped":
            continue                      # 唯一允许人工标注的状态
        payoff = f.get("payoff_ch")
        if payoff is not None and payoff < (f.get("plant_ch") or 0):
            f["payoff_ch"] = None         # 回收早于埋设，按未回收处理
        expect = expected_status(f, live, thr)
        if f.get("status") != expect:
            f["status"] = expect
            changed += 1
    return thr, changed
