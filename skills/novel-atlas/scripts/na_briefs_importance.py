# 由 scripts/sync_skills.py 从 scripts/novel_atlas/briefs/importance.py 生成，请勿手改。
"""书级重要角色复核统计（纯函数，不读写文件，不调 LLM）。

复用 merge 的 Aho-Corasick 全文统计结果（`name_freqs`），按正名 + 清洗后别名
汇总提及次数与出现章并集；只输出候选与红旗证据，不自动判 true。
"""

from __future__ import annotations

from ..merge.frequency import freq_chapters, freq_count
from ..names import is_generic_alias, norm

FLAG_GENERIC = "泛称别名被剔除"
FLAG_COLLISION = "别名撞他人正名被剔除"
FLAG_SHARED_ALIAS = "别名撞他人别名被剔除"
FLAG_ALIAS_DOM = "别名主导"
FLAG_MANY = "多别名/多合并 id"
FLAG_CROSS = "同名跨类"
FLAG_NO_REL = "无关系"
FLAG_PRIMARY_GENERIC = "正名是泛称/单字"
FLAG_PRE_FIRST = "首现前命中倒挂"

GENERIC_RATIO = 0.8
TOP_NAMES = 3
PRE_FIRST_RATIO = 0.5
PRE_FIRST_MIN = 10


def counting_names(entity, primary_norms=None, shared_norms=None) -> tuple[list[str], list[dict]]:
    """返回 (计入名称列表, 被剔除别名列表)。

    计入名称为正名（若有）+ 清洗后别名（去重、非泛称、长度 ≥2 个归一字符、
    不撞其他实体正名、不撞其他角色共享别名）；被剔除项为
    `[{"alias", "reason"}]`，reason ∈ 泛称/过短/撞正名/撞别名。
    `shared_norms` 不传时不做撞别名剔除，保持旧调用语义。
    """
    primary_norms = primary_norms or set()
    shared_norms = shared_norms or set()
    raw_name = entity.get("name") if isinstance(entity, dict) else ""
    name = raw_name.strip() if isinstance(raw_name, str) else ""
    self_norm = norm(name)
    kept: list[str] = []
    kept_norms: set[str] = set()
    if name and self_norm:
        kept.append(name)
        kept_norms.add(self_norm)

    excluded: list[dict] = []
    excluded_norms: set[str] = set()
    raw_aliases = entity.get("aliases") or [] if isinstance(entity, dict) else []
    if not isinstance(raw_aliases, list):
        raw_aliases = []
    for item in raw_aliases:
        if not isinstance(item, str):
            continue
        alias = item.strip()
        na = norm(alias)
        reason = None
        if not na or len(na) < 2:
            reason = "过短"
        elif is_generic_alias(alias):
            reason = "泛称"
        elif na != self_norm and na in primary_norms:
            reason = "撞正名"
        elif na != self_norm and na in shared_norms:
            reason = "撞别名"
        if reason:
            if na not in excluded_norms:
                excluded_norms.add(na)
                excluded.append({"alias": alias, "reason": reason})
            continue
        # 与正名相同或重复别名静默去重
        if na == self_norm or na in kept_norms:
            continue
        kept.append(alias)
        kept_norms.add(na)
    return kept, excluded


def review_important(entities, relations, briefs, merge_log, name_freqs, top_n: int = 30) -> dict:
    """产出书级复核结果（marked 保持 atlas 顺序；candidates 按正名泛称沉底 + 出现章数/提及/关系度排序截断）。"""
    ents = [e for e in (entities or []) if isinstance(e, dict)]
    chars = [e for e in ents if e.get("type") == "character"]
    primary_norms = {norm(e["name"]) for e in ents if isinstance(e.get("name"), str) and e.get("name")}

    # 先按「撞正名」清洗出各 character 的初步 kept，再找被 ≥2 个 character 共享的非正名名称。
    kept_owners: dict[str, set[str]] = {}
    for i, e in enumerate(chars):
        kept, _ = counting_names(e, primary_norms)
        owner = e.get("id") or f"#{i}"
        for n in kept:
            nn = norm(n)
            if nn:
                kept_owners.setdefault(nn, set()).add(owner)
    shared_norms = {nn for nn, owners in kept_owners.items() if len(owners) >= 2}

    name_types: dict[str, set] = {}
    for e in ents:
        nm = norm(e.get("name") or "") if isinstance(e.get("name"), str) else ""
        if nm:
            name_types.setdefault(nm, set()).add(e.get("type"))

    degree: dict[str, int] = {}
    for r in relations or []:
        if not isinstance(r, dict):
            continue
        s, t = r.get("s"), r.get("t")
        if isinstance(s, str) and s:
            degree[s] = degree.get(s, 0) + 1
        if isinstance(t, str) and t:
            degree[t] = degree.get(t, 0) + 1

    checkpoints: dict[str, int] = {}
    for row in briefs or []:
        if isinstance(row, dict) and isinstance(row.get("entity"), str):
            k = row["entity"]
            checkpoints[k] = checkpoints.get(k, 0) + 1

    merged_count = {}
    for c in (merge_log or {}).get("clusters") or []:
        if isinstance(c, dict) and c.get("final_id"):
            merged_count[c["final_id"]] = len(c.get("merged_ids") or [])

    def build_row(e: dict) -> dict:
        eid = e.get("id") or ""
        name = (e.get("name") or "").strip() if isinstance(e.get("name"), str) else ""
        self_norm = norm(name)
        aliases = [a for a in (e.get("aliases") or []) if isinstance(a, str)] if isinstance(e.get("aliases") or [], list) else []
        kept, excluded = counting_names(e, primary_norms, shared_norms)

        per_name = []
        all_chs: set = set()
        mentions = 0
        for n in kept:
            c = freq_count(name_freqs, n)
            chs = freq_chapters(name_freqs, n)
            per_name.append((n, c))
            mentions += c
            all_chs.update(chs)
        chapters = len(all_chs)
        first_ch = e.get("first_ch")
        pre_chapters = 0
        if isinstance(first_ch, int) and not isinstance(first_ch, bool) and first_ch > 1:
            pre_chapters = sum(1 for c in all_chs if c < first_ch)
        top = sorted(per_name, key=lambda kv: (-kv[1], kv[0]))[:TOP_NAMES]
        top_names = [{"name": n, "count": c} for n, c in top]

        deg = degree.get(eid, 0)
        cp = checkpoints.get(eid, 0)
        flags = []
        if any(x["reason"] == "泛称" for x in excluded):
            flags.append(FLAG_GENERIC)
        if any(x["reason"] == "撞正名" for x in excluded):
            flags.append(FLAG_COLLISION)
        if any(x["reason"] == "撞别名" for x in excluded):
            flags.append(FLAG_SHARED_ALIAS)
        if self_norm and is_generic_alias(name):
            flags.append(FLAG_PRIMARY_GENERIC)
        alias_dom = mentions > 0 and any(
            norm(n) != self_norm and c >= GENERIC_RATIO * mentions for n, c in per_name)
        if alias_dom:
            flags.append(FLAG_ALIAS_DOM)
        if pre_chapters >= PRE_FIRST_MIN and pre_chapters >= PRE_FIRST_RATIO * chapters:
            flags.append(FLAG_PRE_FIRST)
        if len(aliases) >= 6 or merged_count.get(eid, 0) >= 3:
            flags.append(FLAG_MANY)
        if len(name_types.get(self_norm, ())) > 1:
            flags.append(FLAG_CROSS)
        if deg == 0:
            flags.append(FLAG_NO_REL)

        return {
            "id": eid,
            "name": name,
            "aliases": aliases,
            "first_ch": first_ch,
            "mentions": mentions,
            "chapters": chapters,
            "pre_chapters": pre_chapters,
            "degree": deg,
            "checkpoints": cp,
            "has_desc": bool(str(e.get("desc") or "").strip()),
            "top_names": top_names,
            "excluded_aliases": excluded,
            "flags": flags,
        }

    marked = [build_row(e) for e in chars if e.get("important") is True]
    rest = [build_row(e) for e in chars if e.get("important") is not True]
    rest.sort(key=lambda r: (1 if FLAG_PRIMARY_GENERIC in r["flags"] else 0,
                             -r["chapters"], -r["mentions"], -r["degree"], -r["checkpoints"], str(r["id"])))
    candidates = rest[:max(0, int(top_n))]
    return {
        "mode": "review",
        "marked": marked,
        "candidates": candidates,
        "top": int(top_n),
        "chapters_available": name_freqs is not None,
        "total_unmarked": len(rest),
    }


def _cell(val) -> str:
    if val is None:
        return ""
    return str(val).replace("|", "／").replace("\n", " ")


def _render_table(rows: list[dict]) -> list[str]:
    head = "| 角色（id） | 别名 | 首现 | 章数 | 提及 | 关系 | 检查点 | 主要称呼贡献 | 剔除别名 | 红旗 |"
    sep = "|---|---|---|---|---|---|---|---|---|---|"
    lines = [head, sep]
    for r in rows:
        top_s = " / ".join(f"{x['name']} {x['count']}" for x in r["top_names"])
        ex_s = "、".join(f"{x['alias']}（{x['reason']}）" for x in r["excluded_aliases"])
        cells = [
            f"{r['name']}（{r['id']}）",
            "、".join(r["aliases"]),
            r["first_ch"],
            r["chapters"],
            r["mentions"],
            r["degree"],
            r["checkpoints"],
            top_s,
            ex_s,
            "、".join(r["flags"]),
        ]
        lines.append("| " + " | ".join(_cell(c) for c in cells) + " |")
    if not rows:
        lines.append("| （无） | | | | | | | | | |")
    return lines


def format_review_markdown(result: dict) -> str:
    """渲染人读的两段 Markdown 复核表与口径说明。"""
    marked = result.get("marked") or []
    cands = result.get("candidates") or []
    top_n = result.get("top", len(cands))
    total_un = result.get("total_unmarked", len(cands))
    out = []
    if result.get("chapters_available"):
        out.append(f"已标重要角色 {len(marked)} 人；未标 character 候选 Top {len(cands)}（共 {total_un} 个未标）")
    else:
        out.append(f"已标重要角色 {len(marked)} 人；未标 character 候选 Top {len(cands)}（共 {total_un} 个未标）"
                   " · 未找到 chapters/ 正文，频次与章数记 0，按关系度/检查点排序")
    out.append("")
    out.append(f"## 已标重要角色（{len(marked)}）")
    out.extend(_render_table(marked))
    out.append("")
    out.append(f"## 未标候选 Top {top_n}（显示 {len(cands)} / {total_un}）")
    out.extend(_render_table(cands))
    out.append("")
    out.append("口径：按正名 + 清洗后别名合计（剔除词表泛称/过短/撞他人正名/被多角色共享的别名），出现章数为各计入名称出现章的并集；"
               "红旗仅作复核提示，不自动改标（`首现前命中倒挂` 提示 `pre_chapters` 占比过高，`正名是泛称/单字` 的候选已沉底）。"
               "确认补标名单后运行："
               "`brief.py --book <书目录> targets --approve \"角色A,角色B\"`，再重跑 `merge.py` 生效。")
    return "\n".join(out)
