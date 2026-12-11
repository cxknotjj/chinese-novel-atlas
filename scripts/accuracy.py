#!/usr/bin/env python3
"""accuracy.py — 用人工 gold set 给一次拆书打分。

为什么要有这个脚本：2.3.0 之前只能数「校验报了几条错」，报错少不等于抽得准——
漏掉一整章的人物不会报错，名字归并错也不会。没有标注集，就不能把「加了校验」
说成「准确率提升」。这里把「准不准」拆成几件可复算的事：

1. **章节标题**：逐章比对原文标题行（gold 的标题不取自 data.json，避免自证）。
2. **实体 / 地点召回**：gold 里的骨干条目，能否在候选里按规范名或别名找到。
3. **实体 / 地点精确**：人工核对候选后标出的错误（重复、类型错、名字无原文依据）
   从总数里扣掉，得到可解释的精确率估计。
4. **首现章**：命中条目的 first_ch 与 gold 差几章；同时报「完全一致」与「±2 章」，
   因为「首次被提到」和「首次登场」本来就允许差几章。
5. **关系**：按 (s, t, type) 无序匹配；另报「只对上人、没对上类型」的比例。
6. **伏笔**：按 plant_ch + 关键词命中匹配，再看回收章是否对上。
7. **境界**：名字/别名召回，顺带检查 order 是否单调。
8. **证据幻觉率**：候选里每条 chN[:pM] 坐标能否落到真实段落，quote 是否逐字出现。
   这一项不依赖 gold，任何书都能跑。

gold 是「骨干集」而不是穷举集：漏项统计可信，精确率只能按人工标注的错误估算，
关系/伏笔的 precision 因此只报未匹配清单，不报百分比（未匹配不等于错）。

用法：
    python "<SKILL_DIR>/scripts/accuracy.py" --book output/{书名} --gold eval/gold/{书名}-1-200.json
    python "<SKILL_DIR>/scripts/accuracy.py" --book output/{书名} --gold ... --data output/{书名}/data-200.json --json
    python "<SKILL_DIR>/scripts/accuracy.py" --book output/{书名} --gold ... --limit 100 --verbose

只读：不写 data.json，不改任何批次。
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _bootstrap  # noqa: E402,F401  (支持扁平模块分发形态)
from novel_atlas.book import add_book, add_json, book_of, emit_json  # noqa: E402

COORD_RE = re.compile(r"ch(\d+)(?::p(\d+))?")
REL_TYPES = {"kinship", "marriage", "romance", "service", "mentorship",
             "alliance", "conflict", "social"}
#: 计入精确率分母扣减的错误类型；naming/descriptive 只算警告
ERROR_VERDICTS = {"duplicate", "wrong_type", "ungrounded", "junk"}


def pct(a, b):
    return 0.0 if not b else a * 100.0 / b


def fmt(a, b):
    return f"{a}/{b} ({pct(a, b):.1f}%)"


def norm(s):
    return re.sub(r"[\s\u3000]+", "", str(s or ""))


def load_chapters(book: Path, limit: int):
    """返回 {ch: [段落文本]}；段落按非空行计，与证据坐标的 pM 口径一致。"""
    out = {}
    d = book / "chapters"
    if not d.is_dir():
        return out
    for f in sorted(d.glob("ch-*.txt")):
        m = re.match(r"ch-(\d+)", f.name)
        if not m:
            continue
        n = int(m.group(1))
        if n > limit:
            continue
        lines = [ln.strip().lstrip("\u3000")
                 for ln in f.read_text(encoding="utf-8", errors="replace").splitlines()]
        out[n] = [ln for ln in lines if ln]
    return out


class Gold:
    def __init__(self, doc):
        self.doc = doc
        self.name = doc.get("book") or ""
        self.chapters = {c["ch"]: c.get("title", "") for c in doc.get("chapters", [])}
        self.entities = doc.get("entities", [])
        self.places = doc.get("places", [])
        self.foreshadows = doc.get("foreshadows", [])
        self.realms = doc.get("realms", [])
        self.errors = doc.get("candidate_errors", {}) or {}
        self.index = {}
        self.names = set()
        for item in self.entities + self.places:
            self.index.setdefault(item["name"], item)
            self.names.add(item["name"])
            for a in item.get("aliases") or []:
                self.index.setdefault(a, item)
            # surface 是正名不字面出现时的原文写法（如「陈氏家族的大公子」），
            # 候选可能照抄原文，所以也进匹配表；不算别名，不进 names 的语义。
            for w in item.get("surface") or []:
                self.index.setdefault(w, item)
        # gold 里的关系两端可能写的是别名，统一成实体规范名再比，
        # 否则候选按规范名归并后就对不上。
        self.relations = [{**r, "s": self.canon(r["s"]), "t": self.canon(r["t"])}
                          for r in doc.get("relations", [])]

    def canon(self, name):
        item = self.index.get(str(name))
        return item["name"] if item else str(name)

    def resolve(self, name, aliases=()):
        """把候选实体对到 gold 条目；返回 gold 规范名集合。

        只认三种对应：候选名就是 gold 规范名、候选名是 gold 别名、或在候选
        别名里出现了某个 gold 规范名。**不做别名对别名的匹配**——同一个称呼既
        可能是甲的别名也是乙的别名，互相匹配会把两个人并成一个。
        """
        hit = set()
        g = self.index.get(str(name))
        if g:
            hit.add(g["name"])
        for a in aliases:
            if str(a) in self.names:
                hit.add(str(a))
        return hit


def gold_audit(gold: Gold, chapters: dict, limit: int):
    """gold 自身的防腐检查：首现章是否晚于原文最早出现、是否落在无提及的章。"""
    warnings = []
    for item in gold.entities + gold.places:
        first = item.get("first_ch")
        variants = [item["name"], *(item.get("surface") or []),
                    *(item.get("aliases") or [])]
        earliest = None
        for n in range(1, limit + 1):
            text = "\n".join(chapters.get(n, []))
            if any(v and v in text for v in variants):
                earliest = n
                break
        if earliest is None:
            continue
        if first is None:
            warnings.append({"name": item["name"], "code": "gold_first_ch_missing",
                             "message": f"gold 没写 first_ch，原文首现为第 {earliest} 章"})
        elif first > earliest and earliest:
            warnings.append({"name": item["name"], "code": "gold_first_ch_late",
                             "message": f"gold first_ch={first}，但第 {earliest} 章已出现"})
        elif first < earliest and not item.get("note"):
            text = "\n".join(chapters.get(first, []))
            if not any(v in text for v in variants):
                warnings.append({"name": item["name"], "code": "gold_first_ch_ungrounded",
                                 "message": f"gold first_ch={first}，该章没有任何名字/别名，且未写 note"})
    return warnings


def compare_entities(gold_items, candidates, gold: Gold, limit, errors, kind,
                     concepts=None):
    """实体/地点共用：召回、首现差、命名问题、精确率。

    concepts 只对 items 生效：灵石 / 某丹药 这类词常被放进 concepts 而不是
    entities，严格召回会把它算漏项。这里单独记 `concept_hits`，严格召回不变，
    另给一个「含概念」的召回，避免把分类口径差异说成抽取缺失。
    """
    cand = [c for c in candidates if (c.get("first_ch") or 0) <= limit]
    cand_names = {str(c.get("name")) for c in cand}
    for c in cand:
        cand_names.update(str(a) for a in (c.get("aliases") or []))
    matched_cand = {}
    for c in cand:
        for g in gold.resolve(c.get("name"), c.get("aliases") or ()):
            matched_cand.setdefault(g, []).append(c)

    hits, misses, dups, alias_named, concept_hits = [], [], [], [], []
    over = []
    for c in cand:
        gs = gold.resolve(c.get("name"), c.get("aliases") or ())
        if len(gs) > 1:
            over.append({"candidate": c.get("name"), "gold": sorted(gs)})
    deltas = []
    for g in gold_items:
        cs = matched_cand.get(g["name"]) or []
        if not cs:
            hit = None
            for c in concepts or []:
                names = [c.get("name")] + list(c.get("aliases") or [])
                if g["name"] in names or set(names) & set(g.get("aliases") or []):
                    hit = c
                    break
            if hit:
                concept_hits.append({"gold": g["name"], "concept": hit.get("name")})
            else:
                misses.append({"gold": g["name"], "first_ch": g.get("first_ch")})
            continue
        if len(cs) > 1:
            dups.append({"gold": g["name"], "candidates": [c["name"] for c in cs]})
        c = cs[0]
        hits.append({"gold": g["name"], "candidate": c["name"]})
        if c["name"] != g["name"] and c["name"] in (g.get("aliases") or []):
            alias_named.append({"gold": g["name"], "candidate": c["name"]})
        if g.get("first_ch") and c.get("first_ch"):
            deltas.append(abs(c["first_ch"] - g["first_ch"]))

    err_list = [e for e in (errors.get(kind) or [])
                if e.get("verdict") in ERROR_VERDICTS
                and str(e.get("name")) in cand_names]
    warn_list = [e for e in (errors.get(kind) or []) if e.get("verdict") not in ERROR_VERDICTS]
    total = len(cand)
    under = sum(max(0, len(cs) - 1) for cs in matched_cand.values())
    correct = max(0, total - len(err_list) - len(over) - under)
    precision = correct / total if total else 1.0
    exact = sum(1 for d in deltas if d == 0)
    within2 = sum(1 for d in deltas if d <= 2)
    return {
        "gold": len(gold_items), "hits": len(hits), "misses": misses,
        "recall": pct(len(hits), len(gold_items)),
        "concept_hits": concept_hits,
        "recall_any": pct(len(hits) + len(concept_hits), len(gold_items)),
        "candidates": total, "errors": err_list, "warnings": warn_list,
        "correct": correct, "precision": precision * 100.0,
        "duplicates": dups, "under_merged": under,
        "over_merged": over, "alias_named": alias_named,
        "first_ch": {"compared": len(deltas), "exact": exact, "within2": within2,
                     "mae": (sum(deltas) / len(deltas)) if deltas else 0.0},
    }


def compare_place_hierarchy(gold_items, candidates, idx_by_id, limit):
    """地点的 level / branch / parent 三项匹配，以及「无依据处硬填」的臆造。

    gold 标 undetermined 的地点不进分母：那里没有可判的正确答案，但候选如果
    填了层级，要单独记为臆造——这是评估「agent 会不会在没有线索时编关系」。
    候选的 parent 是 id，按 data.json 的 places 还原成名字再比。
    """
    by_name = {}
    for c in candidates:
        if (c.get("first_ch") or 0) <= limit:
            by_name.setdefault(c.get("name"), c)
    ok = {"level": 0, "branch": 0, "parent": 0, "all": 0}
    compared = 0
    parent_compared = 0
    provisional = 0
    structure = 0
    invented, bad = [], []
    for g in gold_items:
        if (g.get("first_ch") or 0) > limit:
            continue
        if g.get("level_status") == "provisional":
            # 值来自产物结构推导、还没人工独立复核：不进分母，也不算臆造。
            # 拿它评分等于拿候选核候选，100% 是假的。
            provisional += 1
            continue
        if g.get("level_basis") == "structure":
            # 已复核但只有类型/上下文依据、没有同章包含直证：同样不进分母。
            # 结构定级和候选同源，评出来必然接近 100%，不能当独立证据。
            structure += 1
            continue
        c = None
        for key in [g["name"], *(g.get("aliases") or [])]:
            if key in by_name:
                c = by_name[key]
                break
        if not c:
            continue
        gl, gb, gp = g.get("level"), g.get("branch"), g.get("parent")
        if gl in (None, "undetermined") or gb in (None, "undetermined"):
            if c.get("level") or c.get("branch"):
                invented.append({"gold": g["name"], "candidate_level": c.get("level"),
                                 "candidate_branch": c.get("branch")})
            continue
        compared += 1
        cp = c.get("parent")
        if isinstance(cp, str) and cp.startswith("p_") and idx_by_id:
            pc = idx_by_id.get(cp) or {}
            # virtual 只是挂载容器（first_ch=0，不是剧情地点）：候选为了结构
            # 合法必须挂它，不该拿它当「推断出的父级」评分。
            cp = None if pc.get("virtual") else pc.get("name", cp)
        lo, bo = gl == c.get("level"), gb == c.get("branch")
        ok["level"] += int(lo)
        ok["branch"] += int(bo)
        # gold 没标 parent（原文无线索）时，parent 项不可判定：不进分母，
        # 也不影响「三项全对」——否则等于要求候选给出连 gold 都没有的答案。
        po = None
        if gp not in (None, "undetermined"):
            po = gp == cp or cp in (g.get("parent_aliases") or [])
            parent_compared += 1
            ok["parent"] += int(po)
            # 「三项全对」只统计 gold 能判定 parent 的条目：parent 没标注时
            # 只比了 level/branch，算成三项全对会虚高（甚至会超过分母）。
            ok["all"] += int(lo and bo and po)
        if not (lo and bo) or (po is not None and not po):
            bad.append({"gold": g["name"],
                        "gold_triple": [gl, gb, gp],
                        "candidate_triple": [c.get("level"), c.get("branch"), cp]})
    return {
        "compared": compared,
        "level": {"ok": ok["level"], "rate": pct(ok["level"], compared)},
        "branch": {"ok": ok["branch"], "rate": pct(ok["branch"], compared)},
        "parent": {"ok": ok["parent"], "rate": pct(ok["parent"], parent_compared)},
        "parent_compared": parent_compared,
        "all_ok": ok["all"], "all_rate": pct(ok["all"], parent_compared),
        "provisional": provisional, "structure": structure,
        "invented": invented, "bad": bad,
    }


def compare_relations(gold: Gold, data, limit):
    """只报召回与「未匹配清单」，不报精确率。

    为什么不算 precision：同一对人物可以同时是师徒、后来又生死相搏，gold 只
    收骨干关系、不穷举；候选多出来的边大多是真关系（只是没进 gold），按 gold
    当负例会把 precision 压到没有意义。要判真假只能人工逐条看，所以这里把
    「两端都在 gold 内、但边不在 gold」的候选列出来供抽查，不计为错。
    """
    id2name = {e.get("id"): e.get("name") for e in data.get("entities", [])}
    gold_keys = {(frozenset((r["s"], r["t"])), r["type"]) for r in gold.relations}
    gold_pairs = {}
    for r in gold.relations:
        gold_pairs.setdefault(frozenset((r["s"], r["t"])), []).append(r["type"])

    checked, unresolved = [], 0
    unresolved_names = Counter()
    for r in data.get("relations", []):
        if (r.get("first_ch") or 0) > limit:
            continue
        s = id2name.get(r.get("s"), "")
        t = id2name.get(r.get("t"), "")
        gs = gold.resolve(s)
        gt = gold.resolve(t)
        if not gs or not gt:
            unresolved += 1
            if not gs:
                unresolved_names[str(s)] += 1
            if not gt:
                unresolved_names[str(t)] += 1
            continue
        # 只取第一个可解释的对应，避免一个候选被展开成多条
        a, b = sorted(gs)[0], sorted(gt)[0]
        if a == b:
            continue
        checked.append({"s": a, "t": b, "type": r.get("type"), "raw": (s, t)})

    matched, extra, seen = [], [], set()
    for c in checked:
        pair = frozenset((c["s"], c["t"]))
        key = (pair, c["type"])
        if key in seen:
            continue
        seen.add(key)
        if key in gold_keys:
            matched.append(c)
        else:
            extra.append({"pair": sorted(pair), "candidate": c["type"],
                          "gold": gold_pairs.get(pair, []),
                          "labeled_pair": pair in gold_pairs})

    seen_pairs = {frozenset((c["s"], c["t"])) for c in checked}
    matched_pairs = {frozenset((r["s"], r["t"])) for r in matched}
    missed = [r for r in gold.relations
              if frozenset((r["s"], r["t"])) not in seen_pairs]
    missed_type = [r for r in gold.relations
                   if frozenset((r["s"], r["t"])) in seen_pairs
                   and frozenset((r["s"], r["t"])) not in matched_pairs]
    return {
        "gold": len(gold.relations), "hits": len(matched),
        "recall": pct(len(matched), len(gold.relations)),
        "pair_recall": pct(len(gold.relations) - len(missed), len(gold.relations)),
        "missed_type": missed_type,
        "candidate_edges": len(checked), "extra": extra,
        "type_diff": [e for e in extra if e["labeled_pair"]],
        "unlabeled": [e for e in extra if not e["labeled_pair"]],
        "misses": missed, "unresolved": unresolved,
        "unresolved_entities": [{"name": n, "edges": c}
                                for n, c in unresolved_names.most_common(20)],
    }


def compare_foreshadows(gold: Gold, data, limit):
    cand = [f for f in data.get("foreshadows", [])
            if 1 <= (f.get("plant_ch") or 0) <= limit]
    used = set()
    hits, misses, payoff_ok, payoff_total = [], [], 0, 0
    for g in gold.foreshadows:
        best = None
        options = []
        for i, c in enumerate(cand):
            # 埋设章允许 ±1：同一线索常在第 6 章标题点出、第 7 章正文落实。
            if i in used:
                continue
            gap = abs((c.get("plant_ch") or 0) - (g.get("plant_ch") or 0))
            if gap > 1:
                continue
            hay = norm(c.get("content", "")) + norm(c.get("note", "")) + \
                "".join(norm(k) for k in (c.get("keywords") or []))
            if any(norm(k) and norm(k) in hay for k in (g.get("keys") or [])):
                options.append((gap, i, c))
        if options:
            # 邻近章节常有另一条无关伏笔：先取埋设章最近的那条，
            # 否则「差 1 章」的旧条目会抢走本该匹配的新条目。
            options.sort(key=lambda x: (x[0], x[1]))
            best = (options[0][1], options[0][2])
        if not best:
            misses.append({"gold": g["id"], "plant_ch": g.get("plant_ch"),
                           "content": g.get("content"), "keys": g.get("keys")})
            continue
        used.add(best[0])
        c = best[1]
        hits.append({"gold": g["id"], "candidate": c.get("id"),
                     "plant_ch": c.get("plant_ch"),
                     "delta": (c.get("plant_ch") or 0) - (g.get("plant_ch") or 0)})
        if g.get("payoff_ch"):
            payoff_total += 1
            if c.get("payoff_ch") and abs(c["payoff_ch"] - g["payoff_ch"]) <= 2:
                payoff_ok += 1
    return {
        "gold": len(gold.foreshadows), "hits": len(hits),
        "recall": pct(len(hits), len(gold.foreshadows)),
        "candidates": len(cand), "matched_candidates": len(used),
        "misses": misses, "payoff": {"ok": payoff_ok, "total": payoff_total},
    }


def _realm_pos(r):
    """境界在体系里的位置：v3 用 (family, rank)，旧 gold 用 order。

    跨族不可比，比较前必须先确认同族 —— 否则只凭数字大小会得出「A 强于 B」
    这种在原文里不成立的结论。
    """
    if r.get("family") is not None and r.get("rank") is not None:
        return (r.get("family") or "", r.get("rank"))
    if r.get("order") is not None:
        return ("", r.get("order"))
    return None


def compare_realms(gold: Gold, data, limit):
    cand = data.get("realms", [])
    idx = {}
    for r in cand:
        idx.setdefault(r.get("name"), r)
        for a in r.get("aliases") or []:
            idx.setdefault(a, r)
    hits, misses, order_bad = [], [], []
    orders = []
    stage_rows, stage_invented = [], []
    for g in gold.realms:
        c = None
        for key in [g["name"], *(g.get("aliases") or [])]:
            if key in idx:
                c = idx[key]
                break
        if not c:
            misses.append({"gold": g["name"], "first_ch": g.get("first_ch")})
            continue
        hits.append({"gold": g["name"], "candidate": c.get("name")})
        orders.append((_realm_pos(g), _realm_pos(c)))
        gs, cs = set(g.get("stages") or []), set(c.get("stages") or [])
        if g.get("stages_undetermined") or not gs:
            # gold 在评测窗口内没有分层写法：这一项不评分，也不判候选「臆造」。
            # 候选按全书补全的层（如某境界初/中/后期）有原文依据，只是超出 gold 窗口。
            continue
        stage_rows.append({
            "gold": g["name"], "gold_stages": sorted(gs), "candidate_stages": sorted(cs),
            # stages 没有章号，gold 只覆盖评测窗口内的写法；候选按全书补全分层
            # 不算错，只要 gold 的每一层都能在候选里找到就算全对。
            "exact": gs <= cs, "overlap": len(gs & cs),
            "missed": sorted(gs - cs), "extra": sorted(cs - gs),
        })
    for (go, co), (go2, co2) in zip(orders, orders[1:]):
        if None in (go, co, go2, co2):
            continue
        if go[0] != go2[0] or co[0] != co2[0]:
            continue      # 跨族不比：不可比的条目不该算「序错」
        if (go2[1] > go[1]) != (co2[1] > co[1]):
            order_bad.append({"gold": (go[1], go2[1]), "candidate": (co[1], co2[1])})
    exact = sum(1 for r in stage_rows if r["exact"])
    partial = sum(1 for r in stage_rows if not r["exact"] and r["overlap"])
    return {"gold": len(gold.realms), "hits": len(hits),
            "recall": pct(len(hits), len(gold.realms)),
            "misses": misses, "order_bad": order_bad,
            "stages": {"compared": len(stage_rows), "exact": exact,
                       "exact_rate": pct(exact, len(stage_rows)),
                       "partial": partial, "invented": stage_invented,
                       "details": stage_rows}}


def evidence_items(data, limit):
    """产出 (where, coordinate, quote)；兼容 dict 证据与纯坐标字符串。"""
    for r in data.get("relations", []):
        if (r.get("first_ch") or 0) > limit:
            continue
        label = f"relation {r.get('s')}->{r.get('t')}"
        for ev in r.get("evidence") or []:
            if isinstance(ev, dict):
                yield label, ev.get("coordinate"), ev.get("quote")
            else:
                yield label, ev, None
    for f in data.get("foreshadows", []):
        if (f.get("plant_ch") or 0) > limit:
            continue
        label = f"foreshadow {f.get('id')}"
        for key in ("plant_evidence", "payoff_evidence"):
            ev = f.get(key)
            if isinstance(ev, dict):
                yield label, ev.get("coordinate"), ev.get("quote")
        for key in ("plant_quote", "payoff_quote"):
            ev = f.get(key)
            if isinstance(ev, str) and COORD_RE.fullmatch(ev):
                yield label, ev, None


def check_evidence(data, chapters, limit):
    """核对证据坐标与引文。

    分开统计两种「核不了」：`no_chapter`（章节文件缺失，评测环境问题）和
    `no_quote`（只有坐标没引文，无法判断是否幻觉）。后者常见于早期只存坐标
    的产物——此时 valid+invalid 可能为 0，`rate` 给 None 而不是 0%，避免把
    「没带引文」误读成「证据全错」。
    """
    valid = invalid = unverifiable = skipped = no_quote = 0
    bad = []
    for where, coord, quote in evidence_items(data, limit):
        m = COORD_RE.fullmatch(str(coord or ""))
        if m and int(m.group(1)) > limit:
            skipped += 1          # 回收章在评测窗口之外，不算幻觉
            continue
        if not m or int(m.group(1)) < 1:
            invalid += 1
            bad.append({"where": where, "coordinate": coord, "quote": quote,
                        "reason": "坐标格式或章节范围不合法"})
            continue
        ch = int(m.group(1))
        paras = chapters.get(ch)
        if not paras:
            unverifiable += 1
            continue
        if not norm(quote):
            unverifiable += 1
            no_quote += 1
            continue
        p = int(m.group(2)) if m.group(2) else None
        pool = paras[p - 1] if p and 0 < p <= len(paras) else "\n".join(paras)
        if norm(quote) in norm(pool):
            valid += 1
        else:
            invalid += 1
            bad.append({"where": where, "coordinate": coord, "quote": quote,
                        "reason": "quote 在该段原文中找不到"})
    total = valid + invalid + unverifiable
    return {"total": total, "valid": valid, "invalid": invalid,
            "unverifiable": unverifiable, "skipped": skipped,
            "no_quote": no_quote,
            "rate": pct(valid, valid + invalid) if (valid + invalid) else None,
            "examples": bad[:20]}


def evaluate(book, gold_path, data, limit=None):
    """算一次完整评分，返回 (gold, report)。

    `data` 可以是候选 JSON 的路径，也可以是已经组装好的字典（atlas 形态由调用方
    用 AtlasStore 读好传入）。只读、不打印；CLI 与仓库侧的 `eval/score.py`
    共用这一份口径，避免「终端看到的指标」和「落盘的记录」各算一套。
    """
    book = Path(book)
    gold_path = Path(gold_path)
    if isinstance(data, dict):
        data_label = str(book / "atlas")
    else:
        data_path = Path(data)
        data = json.loads(data_path.read_text(encoding="utf-8"))
        data_label = str(data_path)
    gold = Gold(json.loads(gold_path.read_text(encoding="utf-8")))
    limit = limit or (gold.doc.get("range") or [1, 200])[-1]

    chapters = load_chapters(book, limit)
    chapter_report = compare_chapters(gold, data, limit)
    ent = compare_entities(gold.entities, data.get("entities", []), gold, limit,
                           gold.errors, "entities", concepts=data.get("concepts", []))
    plc = compare_entities(gold.places, data.get("places", []), gold, limit,
                           gold.errors, "places")
    plc_hier = compare_place_hierarchy(
        gold.places, data.get("places", []),
        {p.get("id"): p for p in data.get("places", [])}, limit)
    rel = compare_relations(gold, data, limit)
    fore = compare_foreshadows(gold, data, limit)
    realm = compare_realms(gold, data, limit)
    ev = check_evidence(data, chapters, limit)
    gaudit = gold_audit(gold, chapters, limit) if chapters else []

    report = {
        "gold": str(gold_path), "data": data_label, "limit": limit,
        "chapters": chapter_report, "entities": ent, "places": plc,
        "place_hierarchy": plc_hier,
        "relations": rel, "foreshadows": fore, "realms": realm,
        "evidence": ev, "gold_warnings": gaudit,
    }
    return gold, report


def run(args):
    book = book_of(args.book)
    if args.data:
        data_path = Path(args.data)
        if not data_path.is_file():
            raise SystemExit(f"找不到候选数据 {data_path}")
        candidate, label = json.loads(data_path.read_text(encoding="utf-8")), data_path
    elif (book / "atlas" / "manifest.json").is_file():
        from novel_atlas.store import ALL_DOMAINS, AtlasStore
        label = book / "atlas" / "manifest.json"
        candidate = AtlasStore(book, needs=ALL_DOMAINS).data
    elif (book / "data.json").is_file():
        label = book / "data.json"
        candidate = json.loads(label.read_text(encoding="utf-8"))
    else:
        raise SystemExit("找不到候选数据：既没有 atlas/manifest.json，也没有 data.json\n"
                         "  先跑 merge.py，或用 --data 指到别的文件")
    gold_path = Path(args.gold)
    if not gold_path.is_file():
        raise SystemExit(
            f"找不到 gold set {gold_path}\n"
            "  用 --gold 指到标注文件；最小字段：chapters[] / entities[] / relations[] /\n"
            "  foreshadows[] / realms[]（口径见 SKILL.md「评测」一节）")

    gold, report = evaluate(book, gold_path, candidate, args.limit)
    code = 0
    if args.json:
        emit_json("accuracy", book, code, **report)
        return code
    print_text(gold, label, report, verbose=args.verbose)
    return code


def compare_chapters(gold: Gold, data, limit):
    cand = {c.get("ch"): c.get("title", "") for c in data.get("chapters", [])}
    bad = []
    for n in range(1, limit + 1):
        g = gold.chapters.get(n)
        c = cand.get(n)
        if g is None:
            continue
        if c is None:
            bad.append({"ch": n, "gold": g, "candidate": None, "reason": "候选缺章"})
        elif norm(c) != norm(g):
            bad.append({"ch": n, "gold": g, "candidate": c, "reason": "标题不一致"})
    total = len([n for n in range(1, limit + 1) if n in gold.chapters])
    extra = sorted(n for n in cand if n and n <= limit and n not in gold.chapters)
    return {"total": total, "ok": total - len(bad), "rate": pct(total - len(bad), total),
            "bad": bad, "extra": extra}


def print_text(gold: Gold, data_path: Path, rep: dict, verbose=False):
    print(f"《{gold.name}》1-{rep['limit']} 准确率")
    print(f"  gold  {rep['gold']}")
    print(f"  候选  {data_path}")
    print()
    ch = rep["chapters"]
    print(f"章节标题   {fmt(ch['ok'], ch['total'])}")
    ent = rep["entities"]
    print(f"实体召回   {fmt(ent['hits'], ent['gold'])}    含概念 {fmt(ent['hits'] + len(ent['concept_hits']), ent['gold'])}")
    print(f"实体精确   {fmt(ent['correct'], ent['candidates'])}"
          f"   标注错误 {len(ent['errors'])}，过并 {len(ent['over_merged'])}，"
          f"欠并 {ent['under_merged']}，警告 {len(ent['warnings'])}")
    fc = ent["first_ch"]
    print(f"首现一致   {fmt(fc['exact'], fc['compared'])}    ±2章 {fmt(fc['within2'], fc['compared'])}"
          f"    平均偏差 {fc['mae']:.1f} 章")
    plc = rep["places"]
    print(f"地点召回   {fmt(plc['hits'], plc['gold'])}")
    print(f"地点精确   {fmt(plc['correct'], plc['candidates'])}"
          f"   标注错误 {len(plc['errors'])}，警告 {len(plc['warnings'])}")
    ph = rep["place_hierarchy"]
    if ph["compared"]:
        n = ph["compared"]
        pn = ph["parent_compared"]
        parent_txt = fmt(ph["parent"]["ok"], pn) if pn else "无可判定"
        all_txt = fmt(ph["all_ok"], pn) if pn else "无可判定"
        print(f"地点层级   level {fmt(ph['level']['ok'], n)}"
              f"   branch {fmt(ph['branch']['ok'], n)}"
              f"   parent {parent_txt}"
              f"   三项全对 {all_txt}"
              f"   臆造 {len(ph['invented'])}   待复核 {ph['provisional']}   结构定级 {ph['structure']}")
    rel = rep["relations"]
    print(f"关系召回   {fmt(rel['hits'], rel['gold'])}    成对 {fmt(rel['gold'] - len(rel['misses']), rel['gold'])}")
    print(f"关系类型不符 {len(rel['type_diff'])} 条   未标注边 {len(rel['unlabeled'])} 条"
          f"   未解端点 {rel['unresolved']}")
    if rel.get("unresolved_entities"):
        top = "、".join(f"{r['name']}({r['edges']})"
                        for r in rel["unresolved_entities"][:6])
        print(f"  未解端点实体  {top}")
    fore = rep["foreshadows"]
    print(f"伏笔召回   {fmt(fore['hits'], fore['gold'])}    回收章一致 {fmt(fore['payoff']['ok'], fore['payoff']['total'])}")
    realm = rep["realms"]
    print(f"境界召回   {fmt(realm['hits'], realm['gold'])}")
    st = realm["stages"]
    if st["compared"]:
        print(f"境界分层   全对 {fmt(st['exact'], st['compared'])}"
              f"   部分命中 {st['partial']}   臆造 {len(st['invented'])}")
    ev = rep["evidence"]
    if ev["rate"] is None:
        print(f"证据有效   无可核验证据（{ev['no_quote']} 条只有坐标、没有 quote）")
    else:
        print(f"证据有效   {fmt(ev['valid'], ev['valid'] + ev['invalid'])}"
              f"    幻觉 {ev['invalid']}，无法核验 {ev['unverifiable']}")

    def show(title, rows, key):
        if rows:
            print(f"\n{title}")
            for row in rows[:12 if not verbose else len(rows)]:
                print(f"  - {key(row)}")

    show("章节不一致", ch["bad"],
         lambda r: f"ch{r['ch']:03d} gold「{r['gold']}」vs 候选「{r['candidate']}」")
    show("实体漏项", ent["misses"], lambda r: f"{r['gold']}（首现 ch{r['first_ch']}）")
    show("地点漏项", plc["misses"], lambda r: f"{r['gold']}（首现 ch{r['first_ch']}）")
    show("层级不符", ph["bad"],
         lambda r: f"{r['gold']} gold{r['gold_triple']} vs 候选{r['candidate_triple']}")
    show("层级臆造", ph["invented"],
         lambda r: f"{r['gold']}（gold 不可判定，候选填了 {r['candidate_level']}/{r['candidate_branch']}）")
    show("关系漏项", rel["misses"], lambda r: f"{r['s']} —{r['type']}→ {r['t']}")
    show("关系类型不符", rel["type_diff"],
         lambda r: f"{r['pair'][0]} —{r['candidate']}— {r['pair'][1]}（gold: {r['gold']}）")
    show("伏笔漏项", fore["misses"],
         lambda r: f"{r['content']}（plant ch{r['plant_ch']}，keys={r['keys']}）")
    show("境界漏项", realm["misses"], lambda r: r["gold"])
    show("分层不符", [r for r in st["details"] if not r["exact"]],
         lambda r: f"{r['gold']} gold{r['gold_stages']} vs 候选{r['candidate_stages']}")
    show("分层臆造", st["invented"],
         lambda r: f"{r['gold']}（gold 不可判定，候选填了 {r['candidate_stages']}）")
    show("证据问题", ev["examples"],
         lambda r: f"{r['where']} {r['coordinate']}：{r['reason']}")
    if rep["gold_warnings"]:
        show("gold 自检", rep["gold_warnings"], lambda r: f"{r['name']}：{r['message']}")


def build_parser():
    ap = argparse.ArgumentParser(
        description="用 gold set 给一次拆书打分：章节/实体/地点/关系/伏笔/境界/证据")
    add_book(ap)
    ap.add_argument("--gold", required=True, metavar="FILE",
                    help="gold set JSON（见 eval/gold/README.md）")
    ap.add_argument("--data", metavar="FILE",
                    help="候选 data.json，默认 <书>/data.json")
    ap.add_argument("--limit", type=int, metavar="N",
                    help="只评前 N 章，默认取 gold.range 的末章")
    ap.add_argument("--verbose", action="store_true", help="打印全部问题条目")
    add_json(ap)
    return ap


def main(argv=None):
    return run(build_parser().parse_args(argv))


if __name__ == "__main__":
    sys.exit(main())
