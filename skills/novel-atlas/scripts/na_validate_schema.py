# 由 scripts/sync_skills.py 从 scripts/novel_atlas/validate/schema.py 生成，请勿手改。
"""结构与字段契约：顶层字段、meta、id 唯一、枚举、区间、章节覆盖、伏笔、卷。

这些规则只看条目自身的形状与取值，不解析跨集合引用；引用在 refs.py，
地理类型与地图在 places.py，境界体系在 realms.py。
"""

from __future__ import annotations

from collections import Counter

from novel_atlas.enums import (CONCEPT_KINDS, EMOTIONS, ENTITY_TYPES,
                               HOOK_TYPES, RELATION_TYPES)
from novel_atlas.foreshadow_rules import expected_status, threshold
from novel_atlas.spoilers import first_spoiler_mark

from .common import num

FORESHADOW_STATUS = {"planted", "paid", "overdue", "dropped"}

TOP_LEVEL = ("meta", "volumes", "realms", "entities", "relations",
             "chapters", "foreshadows", "knowledge", "places", "concepts")

ID_PREFIX = {"entities": "e_", "places": "p_", "concepts": "c_",
             "realms": "r_", "foreshadows": "f_", "knowledge": "k_",
             "volumes": "v"}


def check_top(data, report):
    """顶层字段与 meta。"""
    for key in TOP_LEVEL:
        if key not in data:
            report.err("结构", f"缺少顶层字段 {key}")
    for key in TOP_LEVEL:
        if key in data and not isinstance(data[key], (dict, list)):
            report.err("结构", f"{key} 类型错误")

    meta = data.get("meta") or {}
    for key in ("schema_version", "title", "author", "genre", "chars",
                "chapters", "analyzed_at", "model", "coverage"):
        if key not in meta:
            report.err("meta", f"缺少必填字段 meta.{key}")
    if meta.get("schema_version") != "2.0":
        report.err("meta", f"schema_version 应为 2.0，当前 {meta.get('schema_version')}")
    if not num(meta.get("chars")) or meta.get("chars", 0) <= 0:
        report.err("meta", f"chars 应为正数，当前 {meta.get('chars')}")
    if not isinstance(meta.get("chapters"), int) or meta.get("chapters", 0) <= 0:
        report.err("meta", f"chapters 应为正整数，当前 {meta.get('chapters')}")
    cov = meta.get("coverage")
    if not isinstance(cov, dict) or "chapters_done" not in cov or "chapters_skipped" not in cov:
        report.err("规则10", "coverage 必须包含 chapters_done / chapters_skipped")
    elif isinstance(meta.get("chapters"), int):
        if cov["chapters_done"] + cov["chapters_skipped"] != meta["chapters"]:
            report.err("规则10",
                       f"coverage 加和 {cov['chapters_done']}+{cov['chapters_skipped']}"
                       f" != chapters {meta['chapters']}")


def check_ids(data, report):
    """id 全局唯一；返回 id → 所属集合 的表，供引用与空间关系判重。"""
    ids = {}
    for coll, prefix in ID_PREFIX.items():
        for item in data.get(coll) or []:
            i = item.get("id")
            if not i:
                report.err("规则2", f"{coll} 里有条目缺少 id：{str(item)[:60]}")
                continue
            if i in ids:
                report.err("规则2", f"id 重复：{i}（{ids[i]} 与 {coll}）")
            else:
                ids[i] = coll
            if not str(i).startswith(prefix):
                report.warn("命名", f"{coll} 的 id {i} 未使用 {prefix} 前缀")
    return ids


def check_group_attrs(data, report):
    """阵营字段自洽：group 与 attrs 里的组织归属。

    group 由 merge 按后期批次更新，attrs 是抽取时写的全书视角；两者指向
    不同组织时多半是漏改（本轮「某角色 group 仍是旧宗门、attrs 已是新宗门」）。
    """
    org_names = {e.get("name") for e in data.get("entities") or []
                 if e.get("type") == "org"}
    for e in data.get("entities") or []:
        g = (e.get("group") or "").strip()
        v = ((e.get("attrs") or {}).get("所属") or "").strip()
        # 只查「当前所属」：「门派 / 宗门」常写师承或旧势力，与 group 不同是正常
        # 历史；散修 / 其他也不是组织归属，跳过。
        if g and v and v != g and v in org_names and g not in ("散修", "其他"):
            report.warn("字段", f"实体 {e.get('id')} 的 group={g} 与 "
                                f"attrs.所属={v} 不一致，确认阵营字段")


def check_relation_enums(data, report):
    """规则3 关系枚举。"""
    for r in data.get("relations") or []:
        if r.get("type") not in RELATION_TYPES:
            report.err("规则3", f"关系类型越界：{r.get('type')}（{r.get('s')}→{r.get('t')}）")


def check_ranges(data, report):
    """规则4 0-1 区间。"""
    for r in data.get("relations") or []:
        if not num(r.get("weight")) or not 0 <= r["weight"] <= 1:
            report.err("规则4", f"weight 应在 0-1：{r.get('weight')}（{r.get('s')}→{r.get('t')}）")
    for c in data.get("chapters") or []:
        if not num(c.get("tension")) or not 0 <= c["tension"] <= 1:
            report.err("规则4", f"ch{c.get('ch')} tension 应在 0-1：{c.get('tension')}")
    for f in data.get("foreshadows") or []:
        if not num(f.get("importance")) or not 0 <= f["importance"] <= 1:
            report.err("规则4", f"伏笔 {f.get('id')} importance 应在 0-1：{f.get('importance')}")


def check_chapter_coverage(data, report, chunk_meta=None):
    """规则8 / 10 章节覆盖。"""
    meta = data.get("meta") or {}
    chs = [c.get("ch") for c in data.get("chapters") or []]
    if len(set(chs)) != len(chs):
        dup = [k for k, v in Counter(chs).items() if v > 1]
        report.err("规则8", f"章节号重复：{dup[:10]}")
    done = (meta.get("coverage") or {}).get("chapters_done")
    if isinstance(done, int) and isinstance(meta.get("chapters"), int):
        if len(chs) > done:
            report.err("规则8", f"chapters 里有 {len(chs)} 条，但 chapters_done={done}")
        elif len(chs) < done:
            # 样例允许"只存关键章"，但节奏指标就不能当全量用
            report.warn("规则8", f"章节摘要非全量：{len(chs)}/{done}，"
                                 "节奏指标需标注「不完整」")
        if chs and max(chs) > meta["chapters"]:
            report.err("规则8", f"章号 {max(chs)} 超出总章数 {meta['chapters']}")
        if [c for c in chs if c < 1]:
            report.err("规则8", "存在小于 1 的章号")
        if len(chs) == done and chs:
            gaps = sorted(set(range(1, max(chs) + 1)) - set(chs))
            if gaps:
                report.warn("规则8", f"章节序列有 {len(gaps)} 处断档"
                                     f"（如 {gaps[:5]}）")
        if chunk_meta:
            ref = {c.get("ch"): c.get("words") for c in (chunk_meta.get("chapters") or [])
                   if isinstance(c.get("ch"), int) and isinstance(c.get("words"), int)}
            for c in data.get("chapters") or []:
                want = ref.get(c.get("ch"))
                got = c.get("words")
                if want and isinstance(got, int) and abs(got - want) / want > 0.05:
                    report.warn("规则8", f"ch{c['ch']} words={got} 与 chunk-meta {want} 差异 >5%")


def check_foreshadow_payoff(data, report):
    """规则9 伏笔回收章。"""
    for f in data.get("foreshadows") or []:
        if f.get("payoff_ch") is not None and f.get("plant_ch") is not None:
            if f["payoff_ch"] < f["plant_ch"]:
                report.err("规则9", f"伏笔 {f.get('id')} 回收章 {f['payoff_ch']} "
                                    f"早于埋设章 {f['plant_ch']}")


def check_foreshadow_status(data, report):
    """status 派生一致性。"""
    meta = data.get("meta") or {}
    chs = [c.get("ch") for c in data.get("chapters") or []]
    live = max(chs) if chs else 0
    total = meta.get("chapters") or live
    thr = threshold(live, total)
    for f in data.get("foreshadows") or []:
        if f.get("status") == "dropped":
            continue
        # 超期看「沉默时长」（距最后一次提及），没有提及数据时退回埋设章。
        # 阈值与派生规则统一来自 novel_atlas.foreshadow_rules，viewer.js 同步。
        expect = expected_status(f, live, thr)
        if f.get("status") is not None and f.get("status") != expect:
            report.err("status", f"伏笔 {f.get('id')} status={f.get('status')}，"
                                 f"按派生规则应为 {expect}（阈值 {thr} 章）")


def check_enums_and_lengths(data, report):
    """枚举 / 长度 / 字段形态。"""
    for e in data.get("entities") or []:
        # _structure_only：投影时为悬空 parent 补的祖先桩，只撑结构，
        # 不要求完整字段（与地点的同款豁免一致）。
        if e.get("_structure_only"):
            continue
        if e.get("type") not in ENTITY_TYPES:
            report.err("枚举", f"实体 {e.get('id')} type 越界：{e.get('type')}")
        if "important" in e and not isinstance(e.get("important"), bool):
            report.err("字段", f"实体 {e.get('name')} 的 important 应为布尔值："
                              f"{e.get('important')!r}")
        if not e.get("group"):
            report.err("字段", f"实体 {e.get('name')} 缺少 group")
        if "aliases" not in e:
            report.err("字段", f"实体 {e.get('name')} 缺少 aliases（可为空数组）")
        if len(e.get("desc") or "") > 150:
            report.warn("长度", f"实体 {e.get('name')} 简介超过 150 字")
    for c in data.get("chapters") or []:
        if c.get("hook_type") not in (None, "") and c.get("hook_type") not in HOOK_TYPES:
            report.err("枚举", f"ch{c.get('ch')} hook_type 越界：{c.get('hook_type')}")
        if c.get("emotion") not in (None, "") and c.get("emotion") not in EMOTIONS:
            report.err("枚举", f"ch{c.get('ch')} emotion 越界：{c.get('emotion')}")
        if len(c.get("summary") or "") > 80:
            report.warn("长度", f"ch{c.get('ch')} 摘要超过 80 字")
        if len(c.get("hook") or "") > 30:
            report.warn("长度", f"ch{c.get('ch')} 章末钩子超过 30 字")
    for f in data.get("foreshadows") or []:
        if f.get("status") not in FORESHADOW_STATUS:
            report.err("枚举", f"伏笔 {f.get('id')} status 越界：{f.get('status')}")
        if len(f.get("content") or "") > 50:
            report.warn("长度", f"伏笔 {f.get('id')} content 超过 50 字")
        hit = first_spoiler_mark(f.get("content"))
        if hit:
            report.warn("剧透", f"伏笔 {f.get('id')} content 含「{hit}」，像回收期视角；"
                                f"reader 在 plant_ch 之后原样显示，改成埋设时可见的信息")
    brief_ids = {b.get("entity") for b in data.get("entity_briefs") or []
                 if isinstance(b, dict)}
    for e in data.get("entities") or []:
        desc = e.get("desc") or ""
        hit = first_spoiler_mark(desc)
        if hit and e.get("id") not in brief_ids:
            report.warn("剧透", f"实体 {e.get('id')} desc 含「{hit}」，且没有生平检查点；"
                                f"页面会原样展示全书视角说明")
    for c in data.get("concepts") or []:
        if c.get("kind") not in CONCEPT_KINDS:
            report.err("枚举", f"设定 {c.get('id')} kind 越界：{c.get('kind')}")


def check_entity_briefs(data, report, chapters_dir=None):
    """可选 entity_briefs 切片：混存检查点与 profile 记录，分别复用对应校验。"""
    items = data.get("entity_briefs")
    if not items:
        return
    from novel_atlas.briefs.core import (split_brief_store, validate_checkpoints,
                                         validate_profiles)
    checkpoints, profiles = split_brief_store(items)
    meta = data.get("meta") or {}
    total = meta.get("chapters")
    total = total if isinstance(total, int) and not isinstance(total, bool) else None
    _, problems = validate_checkpoints(
        data, chapters_dir, checkpoints, chapters_total=total)
    _, profile_problems = validate_profiles(data, profiles, chapters_dir=chapters_dir)
    for p in problems + profile_problems:
        report.err("字段", p["message"], detail_code=p["code"])


def check_volumes(data, report):
    """卷。"""
    vols = data.get("volumes") or []
    for v in vols:
        a, b = v.get("ch_start"), v.get("ch_end")
        if isinstance(a, int) and isinstance(b, int) and b < a:
            report.err("卷", f"卷 {v.get('id')} 的 ch_end < ch_start")
    for i in range(len(vols) - 1):
        if isinstance(vols[i].get("ch_end"), int) and isinstance(vols[i + 1].get("ch_start"), int):
            if vols[i]["ch_end"] >= vols[i + 1]["ch_start"]:
                report.err("卷", f"卷 {vols[i].get('id')} 与下一卷章号重叠")
    for c in data.get("chapters") or []:
        if c.get("volume") and c["volume"] not in {v.get("id") for v in vols}:
            report.warn("卷", f"ch{c.get('ch')} 的 volume {c['volume']} 不在 volumes 中")
            break
