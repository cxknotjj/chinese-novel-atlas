# 由 scripts/sync_skills.py 从 scripts/novel_atlas/merge/chapters.py 生成，请勿手改。
"""章节与卷：补全 chunk-meta 的字数/卷信息，只按已分析章节归卷。"""

from ..evidence import read_chapter_lines
from ..refs import EntityIndex, resolve_value


def merge_chapters(batches, cm, index=None, foreshadow_map=None, chapters_dir=None):
    """章节以 chunk-meta 为准补 words / volume；摘要等取模型结果。

    `index` 是 `refs.EntityIndex`（合并后的最终口径，带旧 id → 最终 id 的重映射）：
    battles 允许写 id 或正名。

    `new_entities` / `new_foreshadows` 的契约是**本批**（`refs.REFERENCES`），
    所以先按批次建局部索引解析：实体再经 `index` 落到最终 id，伏笔经
    `foreshadow_map`（归并后的旧 id → 最终 id）。跨批写进来的登记解析不出，
    原样保留，由 `cleanup` 剔除——这样 lint 与 merge 对同一字段的范围判断一致。
    """
    index = index or EntityIndex()
    foreshadow_map = foreshadow_map or {}
    meta_ch = {}
    for r in cm.get("chapters", []):
        if isinstance(r.get("ch"), int):
            meta_ch[r["ch"]] = r

    local, local_foreshadows = {}, {}
    by_ch = {}
    for source, b in batches:
        local[source] = EntityIndex.from_batches([(source, b)])
        local_foreshadows[source] = {
            str(f["id"]) for f in (b.get("foreshadows") or [])
            if isinstance(f, dict) and f.get("id")
        }
        for c in b.get("chapters", []):
            ch = c.get("ch")
            if isinstance(ch, int) and ch not in by_ch:
                by_ch[ch] = (source, c)

    out = []
    for ch in sorted(by_ch):
        source, c = by_ch[ch]
        c = dict(c)
        m = meta_ch.get(ch)
        if m:
            c["words"] = m.get("words") or c.get("words", 0)
            if m.get("title"):
                # 标题是原文事实，chunk-meta 从源文件逐字提取；模型的转写会
                # 偶尔改写（实测 200 章有 9 章被改），一律以 meta 为准。
                c["title"] = str(m["title"]).strip()
            if m.get("vol"):
                c["volume"] = f"v{m['vol']}"
        c.setdefault("words", 0)
        t = c.get("tension")
        c["tension"] = max(0.0, min(1.0, float(t))) if isinstance(t, (int, float)) else 0.0
        if c.get("hook_type") not in ("悬念", "反转", "冲突", "危机", "爽点", "无"):
            c["hook_type"] = "无"
        if c.get("emotion") not in ("爽", "压抑", "紧张", "温情", "悲", "平"):
            c["emotion"] = "平"
        c["summary"] = (c.get("summary") or "").strip()[:80]
        raw_p = c.pop("hook_p", None)
        if (raw_p is not None and chapters_dir is not None
                and isinstance(raw_p, int) and not isinstance(raw_p, bool)):
            lines = read_chapter_lines(chapters_dir, ch)
            if 1 <= raw_p <= len(lines):
                c["hook_evidence"] = {
                    "coordinate": f"ch{ch}:p{raw_p}",
                    "quote": lines[raw_p - 1][:120],
                }
        # 早期批次把战斗参战方写成 s/t，统一成合同里的 a/b
        for b in (c.get("battles") or []):
            if b.get("a") is None and b.get("s") is not None:
                b["a"] = b["s"]
            if b.get("b") is None and b.get("t") is not None:
                b["b"] = b["t"]
            b.pop("s", None); b.pop("t", None)
            b["a"] = resolve_value(index, "chapters.battles.a", b.get("a")) or b.get("a")
            b["b"] = resolve_value(index, "chapters.battles.b", b.get("b")) or b.get("b")
        # 首现登记只认本批：留空 id 的新实体在本批里能按正名查到；跨批的名字
        # 不该出现在这个字段里（前面批次已经登记过）。解析不出的原样保留，
        # 交给 cleanup 剔除，与 lint 报的 chapter_ref_unknown 同一口径。
        if c.get("new_entities"):
            batch_index = local[source]
            resolved = []
            for x in c["new_entities"]:
                hit = resolve_value(batch_index, "chapters.new_entities", x)
                resolved.append((index.resolve(hit) if hit else None) or x)
            c["new_entities"] = resolved
        # 伏笔同理只认本批；归并后 id 可能并到别处或加 `_2`，按映射改写。
        if c.get("new_foreshadows"):
            here = local_foreshadows[source]
            resolved = []
            for x in c["new_foreshadows"]:
                key = x if isinstance(x, str) else str(x)
                resolved.append(foreshadow_map.get(key, x) if key in here else x)
            c["new_foreshadows"] = resolved
        out.append(c)
    return out


def build_volumes(cm, chapters):
    """只从**已分析章节**归卷，避免只拆前 100 章时把第 3 卷写成 101..100。"""
    names = {}
    for r in cm.get("chapters", []):
        v = r.get("vol")
        if v:
            names.setdefault(v, r.get("vol_name") or f"第{v}卷")

    groups = {}
    for c in chapters:
        v = c.get("volume")
        if not v:
            continue
        num = v[1:] if str(v).startswith("v") else str(v)
        groups.setdefault(num, []).append(c["ch"])

    vols = []
    for num in sorted(groups, key=lambda x: int(x) if str(x).isdigit() else 999):
        chs = groups[num]
        label = names.get(int(num)) if str(num).isdigit() else None
        label = label or names.get(num) or f"第{num}卷"
        vols.append({"id": f"v{num}", "name": label,
                     "ch_start": min(chs), "ch_end": max(chs), "summary": ""})

    if not vols:                      # 章节没标卷时退回 chunk-meta，但仍以已分析章号为界
        live = max((c["ch"] for c in chapters), default=0)
        for r in cm.get("chapters", []):
            v = r.get("vol")
            if not v or r["ch"] > live:
                continue
            if vols and vols[-1]["id"] == f"v{v}":
                vols[-1]["ch_end"] = max(vols[-1]["ch_end"], r["ch"])
            elif not vols or vols[-1]["id"] != f"v{v}":
                if all(x["id"] != f"v{v}" for x in vols):
                    vols.append({"id": f"v{v}", "name": r.get("vol_name") or f"第{v}卷",
                                 "ch_start": r["ch"], "ch_end": r["ch"], "summary": ""})
    return vols
