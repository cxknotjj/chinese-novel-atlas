# 由 scripts/sync_skills.py 从 scripts/novel_atlas/realms/scan.py 生成，请勿手改。
"""境界扫描：枚举句/上下位句/数词族给边，再聚成可比域。

1. 词从语料来：只认元词汇与单位量词，不认具体境界名（见 frames.py）；
2. 顺序从关系来：枚举、上下位、数词族给边；给不出先后就并列，不编；
3. 产物分层：机器只写 scan 层，人工结论在 overrides，权威文件是两者合成。
"""

from collections import defaultdict
import json
import re
from pathlib import Path

from ..book import read_chapters
from ..textnum import (META, clean_candidate, cn2int, coord, int2cn, iter_sentences,
                       split_items)
from .frames import (
    COUNT_PHRASE_RE, DIRECTION_PHRASE_RE, FRAMES, ITEM_NOISE_RE, LEVEL_QTY_RE,
    NUM, NUM_UNIT_RE, ONLY_RE, QUOTE_RE, REALM_CONTEXT_RE, STAGE_ANY_RE, STAGE_TAIL_RE,
    UNIT,
    STRONG_ENUM_VERB_RE, STRONG_FRAMES, TECH_ADJ_RE, TECH_MORPHEME, TECH_RE,
    UNIT_CHARS, count_value, enum_items, family_subject, looks_like_technique,
)


def load_chapters(root):
    """按章号升序的 (章号, 原文)。薄壳保留：测试与既有调用都按这个名字取。"""
    ch_dir = Path(root) / "chapters"
    if not ch_dir.is_dir():
        raise SystemExit(f"找不到 {ch_dir}，请先运行 chunk.py")
    return read_chapters(ch_dir)


def new_stat(name):
    return {"name": name, "count": 0, "r": 0, "o": 0,
            "chapters": set(), "frames": set(), "first_ch": None,
            "first_coord": None, "samples": [], "cardinal": None, "path": None,
            "unit_hits": 0, "mentions": 0, "mention_chs": set()}


def bump(stats, name, ch, frame, sent, coordinate):
    """记一次候选命中。"""
    if not name:
        return
    s = stats.get(name)
    if s is None:
        s = stats[name] = new_stat(name)
    s["count"] += 1
    s["chapters"].add(ch)
    if frame:
        s["frames"].add(frame)
    if REALM_CONTEXT_RE.search(sent):
        s["r"] += 1
    else:
        s["o"] += 1
    if s["first_ch"] is None:
        s["first_ch"] = ch
        s["first_coord"] = coordinate
    if len(s["samples"]) < 3 and sent not in s["samples"]:
        s["samples"].append(sent.strip()[:120])


def add_edge(edges, a, b, weight, sent, coordinate, kind):
    """加一条 a→b（a 低 b 高）。同一条边多次命中取最高权重。"""
    if not a or not b or a == b:
        return
    old = edges.get((a, b))
    hit = {"weight": weight, "quote": (sent or "").strip()[:120],
           "coordinate": coordinate or "", "kind": kind}
    if old is None or old["weight"] < weight:
        edges[(a, b)] = hit


# 定义句里的数量声明（「共分三层」「共有三层境界」「分作九阶」「九大境界」）和方位
# 短语（「从下到上」）：它们跟在主语后面，或占着主语的位置，但不是可比域的名字。


def harvest_a(chapters):
    """阶段 A：只扫含境界语境的句子，产出候选、边、定义句、小境界句。

    定义句必须与元词汇同句。「灵根分为金木水火土」这类不含「境界/修为」的句子
    不进：它是属性分类，不是等级链。
    """
    stats, edges, defs, stages = {}, {}, [], []
    for ch, text in chapters:
        for pos, sent in iter_sentences(text):
            if not REALM_CONTEXT_RE.search(sent):
                # 小境界句常常不带元词汇（「三转期分为初期、中期、后期」）。
                # 只放行「等级单位 + 分为」这类分句；它们解析出来后还要撞上已知
                # 境界名才被采用，所以放宽这一步不会带回属性分类那类噪声。
                if not (FRAMES["stage_named"].search(sent) or FRAMES["stage"].search(sent)):
                    continue
            coordinate = coord(text, pos, ch)
            # 小境界句先认出来：它列的是「某一级内部的层级」，不是整条链。
            # 让同一句再走定义句分支，就会把「初阶、中阶」当成两个大境界。
            stage_m = FRAMES["stage"].search(sent) or FRAMES["stage_named"].search(sent)
            items, n = [], None
            if re.search(META, sent) and stage_m is None:
                items = enum_items(sent)
                if len(items) >= 2:
                    m_count = FRAMES["count"].search(sent)
                    n = cn2int(m_count.group(1)) if m_count else None
                    if n is None:
                        # 「共分三层」「分为三层」「一共九转」—— 数量声明的常见写法，
                        # 统一走 count_value（frames.py），与剥主语的 COUNT_PHRASE_RE 分职责。
                        n = count_value(sent)
                    m_enum = FRAMES["enum"].search(sent)
                    head = m_enum.start() if m_enum else re.search(META, sent).start()
                    subject = family_subject(sent, head)
                    defs.append({"names": items, "count": n,
                                 "family_name": subject,
                                 "ch": ch, "coordinate": coordinate,
                                 "quote": sent.strip()[:160],
                                 "technique": looks_like_technique(items, subject)})
                    for x in items:
                        bump(stats, x, ch, "enum", sent, coordinate)
                    for a, b in zip(items, items[1:]):
                        add_edge(edges, a, b, 3, sent, coordinate, "enum")
            # 数量对得上条目数的是整条链（「分为 A、B、C、D 四个境界」），不是某一级的小境界。
            sm = FRAMES["stage"].search(sent)
            if sm is None and n != len(items) and STAGE_TAIL_RE.search(sent) and re.search(META, sent):
                sm = STAGE_ANY_RE.search(sent)
            raw_list, target = None, None
            if sm is not None:
                raw_list = sm.group(1)
            else:
                nm = FRAMES["stage_named"].search(sent)
                if nm:
                    target, raw_list = nm.group(1), nm.group(2)
            if raw_list:
                # 先去掉「三个小境界」这类尾巴，否则最后一项会变成「后期三个小境界」
                raw = re.sub(rf"[一二三四五六七八九十百零〇\d]+(?:个|种)?(?:小)?"
                             r"(?:境界|阶段|层次|等级)$", "", raw_list)
                st = [c for c in map(clean_candidate, split_items(raw)) if c]
                st = [x for x in st if not re.match(rf"^{NUM}", x)]
                if 2 <= len(st) <= 8:
                    # 「每一转大境界中又分初阶…」是全称断言：这一族的每一级都长这样。
                    # 记下来，才能挂给整族，而不是只挂给句子里碰巧提到的那一级。
                    um = re.search(rf"每一?\s*({UNIT})", sent) or \
                        re.search(r"每一(?:个|种|重)|每(?:个|种)(?:境界|层次)", sent)
                    stages.append({"items": st, "ch": ch, "coordinate": coordinate,
                                   "quote": sent.strip()[:160], "sentence": sent,
                                   "target": target,
                                   "universal": bool(um),
                                   "unit": um.group(1) if um and um.groups() else None})
            for key in ("above", "below", "fromto"):
                for m in FRAMES[key].finditer(sent):
                    a, b = clean_candidate(m.group(1)), clean_candidate(m.group(2))
                    if key == "below":
                        a, b = b, a
                    if a and b:
                        bump(stats, a, ch, key, sent, coordinate)
                        bump(stats, b, ch, key, sent, coordinate)
                        add_edge(edges, a, b, 1, sent, coordinate, key)
            for key in ("break", "reach"):
                for m in FRAMES[key].finditer(sent):
                    x = clean_candidate(m.group(1))
                    if x and not NUM_UNIT_RE.match(x):
                        bump(stats, x, ch, key, sent, coordinate)
    return stats, edges, defs, stages


def harvest_b(chapters, stats):
    """阶段 B：全句跑形态框架。数词族是这一阶段唯一的新名字来源。

    ``suffix``（任意汉字 + 单位）只用于核对已知名字，不召回新名字：中文没有词边界，
    6 字窗口会把「修为已至甲阶」切成「修为已至甲」。数词族以数字开头、边界清楚，
    所以放开；其余名字靠定义句与关系边。
    """
    cardinals = defaultdict(dict)      # unit -> {value: name}
    for ch, text in chapters:
        for pos, sent in iter_sentences(text):
            coordinate = coord(text, pos, ch)
            for m in FRAMES["cardinal"].finditer(sent):
                v = cn2int(m.group(1))
                unit = m.group(2)
                if not v:
                    continue
                # 名字取原文写法，不按数值重建：int2cn(100) 给不出「百」，
                # 重建出的「100转」在正文里永远搜不到，后续统计全是 0。
                name = re.sub(r"^\s*第\s*", "", m.group(0)).replace(" ", "")
                s = stats.get(name) or stats.setdefault(name, new_stat(name))
                s["cardinal"] = (unit, v)
                cardinals[unit].setdefault(v, name)
                if s["first_ch"] is None:
                    s["first_ch"] = ch
                    s["first_coord"] = coordinate
                if len(s["samples"]) < 3 and sent not in s["samples"]:
                    s["samples"].append(sent.strip()[:120])
                left = sent[max(0, m.start() - 8):m.start()]
                if TECH_ADJ_RE.search(left):
                    s["frames"].add("technique")
            for m in FRAMES["prefix_seq"].finditer(sent):
                v = cn2int(m.group(2))
                if v is None:
                    continue
                name = f"{m.group(1)}{v}"
                s = stats.get(name) or stats.setdefault(name, new_stat(name))
                s["cardinal"] = ("序列", v)
                if s["first_ch"] is None:
                    s["first_ch"] = ch
                    s["first_coord"] = coordinate
                if len(s["samples"]) < 3 and sent not in s["samples"]:
                    s["samples"].append(sent.strip()[:120])
    # 全书提及统计：定义句只给「谁在链里」，反复出现与「名字 + 单位」才是
    # 「它确实是这本书的境界」的证据。专名几乎从不接等级单位。
    names = sorted(stats, key=len, reverse=True)
    if names:
        pat = re.compile("|".join(map(re.escape, names)))
        for ch, text in chapters:
            for m in pat.finditer(text):
                s = stats.get(m.group(0))
                if s is None:
                    continue
                s["mentions"] += 1
                s["mention_chs"].add(ch)
                nxt = text[m.end():m.end() + 1]
                if nxt and nxt in UNIT_CHARS:
                    s["unit_hits"] += 1
    return cardinals


def cardinal_edges(cardinals, edges, quote_of):
    """数词族按数值加边：相邻数值成边，避免 N 条全连成网格。

    序列族是反序（数字越大越弱），所以边要反过来。
    """
    for unit, by_value in cardinals.items():
        values = sorted(by_value)
        seq = list(reversed(values)) if unit == "序列" else values
        for lo, hi in zip(seq, seq[1:]):
            a, b = by_value[lo], by_value[hi]
            add_edge(edges, a, b, 3, quote_of.get(a, ""), "", "cardinal")


def expand_cardinal_range(cardinals, stats, defs):
    """定义句声明了总数时，按数词族补齐 1..N。

    「分别是一转、二转、三转直至九转，共九转」只逐字写了头几项，中间几级靠
    这句话本身就能推出来（原文断言它们存在）。不补的话，连续性裁剪会把九转
    当缺口后的一员丢掉，最后只剩三级。

    只对**声明了总数、且有 ≥2 个成员出现在同一单位的数词族里**的定义句生效，
    上限 20：再大就不是等级序列了（「共百层阶梯」）。
    """
    added = []
    for unit, by_value in cardinals.items():
        # 候选的 cardinal 可能是 None（它只在数词框架里被赋值），不能用取默认值的写法
        marks = [d for d in defs
                 if isinstance(d.get("count"), int) and 2 <= d["count"] <= 20
                 and sum(1 for x in d["names"]
                         if ((stats.get(x) or {}).get("cardinal") or ("",))[0] == unit) >= 2]
        if not marks:
            continue
        n = max(d["count"] for d in marks)
        for v in range(1, n + 1):
            if v in by_value:
                continue
            name = f"{int2cn(v)}{unit}"
            s = stats.get(name) or stats.setdefault(name, new_stat(name))
            s["cardinal"] = (unit, v)
            s["frames"].add("cardinal")
            if s["first_ch"] is None:
                s["first_ch"] = marks[0].get("ch")
                s["first_coord"] = marks[0].get("coordinate")
                s["samples"].append((marks[0].get("quote") or "")[:120])
            by_value[v] = name
            added.append(name)
    return added


def trim_cardinals(cardinals, stats, defs_by_name):
    """把数词族裁成「一条真实的等级序列」。

    两条都不满足就不算等级体系：

    - **从 1 起连续**。原文写「一转…九转」时，中间的数值缺一个就说明它不是
      同一序列（「心思百转千回」的百转、功法里「第一百层」）。缺口之后的值全丢。
    - **有支撑**。只出现一次、后面也不接等级单位的同形词，是修辞不是境界。

    不做「保留最大值」：宁可少一级交人补，也不让一句成语把九级的链条拉成一百级。
    """
    dropped = []
    for unit, by_value in list(cardinals.items()):
        values = sorted(by_value)
        run, expect = [], 1
        for v in values:
            if v == expect:
                run.append(v)
                expect += 1
            elif v > expect:
                break
        keep = set(run)
        for v in list(by_value):
            name = by_value[v]
            if v not in keep:
                by_value.pop(v)
                stats.pop(name, None)
                dropped.append(name)
                continue
            s = stats.get(name) or {}
            if (name not in defs_by_name and s.get("unit_hits", 0) == 0
                    and s.get("mentions", 0) < 2):
                by_value.pop(v)
                stats.pop(name, None)
                dropped.append(name)
        if len(by_value) < 2:
            for name in by_value.values():
                stats.pop(name, None)
                dropped.append(name)
            cardinals.pop(unit, None)
    return dropped


def components(nodes, edges):
    """无向连通分量。"""
    adj = defaultdict(set)
    for (a, b) in edges:
        if a in nodes and b in nodes:
            adj[a].add(b)
            adj[b].add(a)
    seen, out = set(), []
    for n in sorted(nodes):
        if n in seen:
            continue
        stack, group = [n], []
        seen.add(n)
        while stack:
            cur = stack.pop()
            group.append(cur)
            for nb in adj[cur]:
                if nb not in seen:
                    seen.add(nb)
                    stack.append(nb)
        out.append(group)
    return out


def rank_levels(nodes, edges):
    """DAG 分层：最长路径定层，同层并列。返回 (level, cyclic)。

    与拓扑排序的区别：不强行排出 1..M 的全序。证据只够说明「A 低于 B」时，其余
    节点并列；check 只要求边方向与 rank 单调一致。
    """
    nodes = set(nodes)
    preds = defaultdict(set)
    for (a, b) in edges:
        if a in nodes and b in nodes and a != b:
            preds[b].add(a)
    level = {n: 1 for n in nodes}
    for _ in range(len(nodes) + 1):
        changed = False
        for n in nodes:
            lvl = 1 if not preds[n] else max(level[p] for p in preds[n]) + 1
            if lvl != level[n]:
                level[n] = lvl
                changed = True
        if not changed:
            return level, set()
    # 没收敛 = 有环。环内节点标出来交人，不删边、不丢条目。
    cyclic = set()
    for n in nodes:
        lvl = 1 if not preds[n] else max(level[p] for p in preds[n]) + 1
        if lvl != level[n]:
            cyclic.add(n)
    return level, cyclic


def confidence_for(stat, deg, defs_by_name):
    """来源等级映射，不是加权分数。只用于排序注意力，不作准入。"""
    if "migrated" in stat["frames"]:
        return 1.0
    name = stat["name"]
    if name in defs_by_name:
        return 0.9
    if stat["cardinal"]:
        return 0.9
    if deg.get(name, 0) >= 2:
        return 0.7
    total = stat["r"] + stat["o"]
    ratio = stat["r"] / total if total else 0
    return 0.5 if ratio >= 0.5 else 0.3


def origin_for(stat, defs_by_name):
    if stat["name"] in defs_by_name or "enum" in stat["frames"]:
        return "enum"
    if stat["cardinal"]:
        return "cardinal"
    return "suffix"


DEFAULT_FAMILY = "默认"


def next_default_name(families):
    """取不到主语的可比域叫「默认」；已有同名族时依次叫「默认2」「默认3」。"""
    taken = {f["name"] for f in families}
    if DEFAULT_FAMILY not in taken:
        return DEFAULT_FAMILY
    n = 2
    while f"{DEFAULT_FAMILY}{n}" in taken:
        n += 1
    return f"{DEFAULT_FAMILY}{n}"


def build_families(stats, edges, defs, cardinals):
    """把候选聚类成可比域，并给出每族的 power_kind。"""
    comps = components(set(stats), edges)
    defs_by_name = {}
    for d in defs:
        for x in d["names"]:
            defs_by_name.setdefault(x, d)
    deg = defaultdict(int)
    for (a, b) in edges:
        deg[a] += 1
        deg[b] += 1

    families, fam_of = [], {}
    for group in comps:
        best, best_hit = None, 0
        for d in defs:
            hit = len(set(d["names"]) & set(group))
            if hit > best_hit:
                best, best_hit = d, hit
        first_ch = min((stats[x]["first_ch"] for x in group
                        if stats[x]["first_ch"]), default=None)
        if best and best_hit >= 2:
            name = best.get("family_name") or ""
            kind = "technique_tier" if best.get("technique") else "realm"
            evidence = {"coordinate": best["coordinate"], "quote": best["quote"]}
            first_ch = first_ch or best["ch"]
        else:
            units = {stats[x]["cardinal"][0] for x in group if stats[x].get("cardinal")}
            if len(units) == 1 and len(group) >= 2:
                name, kind = f"{next(iter(units))}体系", "realm"
            else:
                name, kind = "", "realm"
            evidence = None
        if not name:
            # 定义句里取不到主语：叫「默认」，和 merge 兜底、overrides 不写族时的名字一致
            name = (next_default_name(families) if best and best_hit >= 2
                    else f"体系{len(families) + 1}")
        merged = next((f for f in families if f["name"] == name), None)
        if merged:
            merged["_nodes"].update(group)
            merged["first_ch"] = min([c for c in (merged["first_ch"], first_ch) if c],
                                     default=None)
            if not merged["evidence"] and evidence:
                merged["evidence"] = evidence
            for x in group:
                fam_of[x] = merged["id"]
        else:
            fam_id = f"fam_{len(families) + 1:02d}"
            families.append({"id": fam_id, "name": name, "power_kind": kind,
                             "first_ch": first_ch, "desc": "",
                             "verified": False, "evidence": evidence,
                             "_nodes": set(group)})
            for x in group:
                fam_of[x] = fam_id
    for f in families:
        f.pop("_nodes", None)
    return families, fam_of, defs_by_name, deg


def attach_stages(stages, realms, fam_of=None):
    """把小境界句挂到具体境界。

    两种挂法，都落到 ``realm.stages`` 上（族不存 stages）：

    - 句中点了名（「元婴期又分初期、中期、后期」）→ 只挂给那一级；
    - 全称句（「每一转大境界中又分初阶、中阶、高阶、巅峰」）→ 挂给该族每一级。
      这是原文对整族的断言，不是我们替作者补默认值。
    """
    by_name = {r["name"]: r for r in realms}
    by_fam = defaultdict(list)
    for r in realms:
        by_fam[(fam_of or {}).get(r["name"]) or r["family_name"]].append(r)
    for st in stages:
        sent = st.get("sentence") or ""
        universal = st.get("universal")
        # 点名句：「筑基期分为初期、中期、后期」——「筑基期」以「筑基」开头
        target = st.get("target")
        if target:
            cands = sorted([n for n in by_name if target.startswith(n)], key=len, reverse=True)
            if cands and not by_name[cands[0]]["stages"]:
                by_name[cands[0]]["stages"] = list(st["items"])
            continue
        # 「每一转」这个短语里含有「一转」，直接当点名句会把它挂给最低一级。
        masked = re.sub(rf"每(?:一|个|种)?\s*(?:{UNIT})?", "每□", sent) if universal else sent
        targets = sorted([n for n in by_name if n in masked], key=len, reverse=True)
        if targets:
            r = by_name[targets[0]]
            if not r["stages"]:
                r["stages"] = list(st["items"])
            continue
        if not universal:
            continue
        unit = st.get("unit")
        pool = [r for r in realms if unit and r["name"].endswith(unit)] or realms
        # 全称句至少要覆盖两级才算「整族」；只剩一级说明句子说的是别的东西。
        fams = {k for k, members in by_fam.items()
                if len([r for r in members if r in pool]) >= 2}
        for k in fams:
            for r in by_fam[k]:
                if r in pool and not r["stages"]:
                    r["stages"] = list(st["items"])


def filter_defs(defs, stats):
    """只留可信的定义句。

    判据：列表里至少 3 个条目在全书「反复出现」或「后面接等级单位」。一本书里
    带顿号、带量词、又恰好提到「境界」的句子很多（「包括 A、B 等人都只有筑基修为」
    「一到达第四层…不可思议的境界」），它们的列表是人物或随机短语，不是等级链。
    整条不可信就整条丢，不做逐项修补。
    """
    out = []
    for d in defs:
        names = d["names"]
        if len(names) >= 3 and all(re.match(r"^序列\d+$", x) for x in names):
            out.append(d)
            continue
        if d.get("count") and d["count"] == len(names):
            out.append(d)
            continue
        # 「分别是一转、二转、三转直至九转，共九转」：列表只写了头几项，其余由
        # 数词族按总数补齐。总数对得上、条目本身又像等级名，就算可信定义句。
        if (isinstance(d.get("count"), int) and len(names) >= 2
                and d["count"] > len(names)
                and sum(1 for x in names if x[-1:] in UNIT_CHARS) >= len(names) - 1):
            out.append(d)
            continue
        # 条目本身是「数词 + 等级单位」（一转、二阶…）：形态已经说明它是等级名，
        # 不必再等它反复出现。「分别是一转、二转、三转直至九转」这类句子常常
        # 全书只出现一次，却是最可信的定义句。
        if len(names) >= 2 and all(x[-1:] in UNIT_CHARS for x in names):
            out.append(d)
            continue
        ok = 0
        for n in names:
            s = stats.get(n) or {}
            if s.get("unit_hits", 0) > 0 or s.get("mentions", 0) >= 3:
                ok += 1
        if ok >= 3:
            out.append(d)
    return out


def build_scan(chapters):
    """两阶段召回 → 分族 → 定序 → 组装 scan 层。"""
    stats, edges, defs, stages = harvest_a(chapters)
    cardinals = harvest_b(chapters, stats)
    defs = filter_defs(defs, stats)

    defs_by_name = {}
    for d in defs:
        for x in d["names"]:
            defs_by_name.setdefault(x, d)

    # 数词族只在「定义句已覆盖 ≥2 个条目」时才采纳。
    # 否则「第X层」这类功法层、器物序号会凭空造出几十个体系（实测一本书能刷出上百个）。
    # 「序列」是专名结构，不会满地跑，单独放行。
    adopted = {u for u, by_v in cardinals.items()
               if u == "序列" or sum(1 for n in by_v.values() if n in defs_by_name) >= 2}
    for unit in list(cardinals):
        if unit in adopted:
            continue
        for name in cardinals[unit].values():
            stats.pop(name, None)
        cardinals.pop(unit)

    expand_cardinal_range(cardinals, stats, defs)
    trim_cardinals(cardinals, stats, defs_by_name)

    quote_of = {n: (s["samples"][0] if s["samples"] else "") for n, s in stats.items()}
    cardinal_edges(cardinals, edges, quote_of)

    families, fam_of, defs_by_name, deg = build_families(stats, edges, defs, cardinals)

    # 单点候选（无边、无定义句、非数词族、族内仅它自己）不构成体系 → excluded
    kept, dropped = {}, {}
    for n, s in stats.items():
        # 留下需要硬证据：接等级单位 / 是数词族 / 出自可信定义句。
        # 专名（帮派、地名、物品）通常一条都不满足。
        strong = (s["unit_hits"] > 0 or bool(s["cardinal"]) or n in defs_by_name)
        if strong:
            kept[n] = s
        else:
            dropped[n] = s

    # 单级族不成立：境界体系至少两级。只剩一个节点的族多半是误召，
    # 真需要保留时由人在 overrides 里 add。
    stage_vocab = {x for st in stages for x in st["items"]}
    for n in list(kept):
        # 小境界不是另一套境界：「初阶、中阶、高阶、巅峰」是同一条链内部的层级。
        # 已由定义句或数词族确认过的名字不动（有些书里小境界名也被当大境界用）。
        if n in stage_vocab and not kept[n].get("cardinal") and n not in defs_by_name:
            dropped[n] = kept.pop(n)
    fam_sizes = defaultdict(int)
    for n in kept:
        fam_sizes[fam_of[n]] += 1
    for n in list(kept):
        if fam_sizes[fam_of[n]] < 2:
            dropped[n] = kept.pop(n)

    # 功法层级：同句出现功法名 + 数字单位的，不当修为
    for n in list(kept):
        if "technique" in kept[n]["frames"]:
            dropped[n] = kept.pop(n)

    # 空族不写：某个分量全被筛掉时，它的 family 也不该留在结果里
    used = {fam_of[n] for n in kept}
    remap = {f["id"]: f"fam_{i:02d}" for i, f in enumerate(
        [f for f in families if f["id"] in used], 1)}
    families = [f for f in families if f["id"] in used]
    for f in families:
        f["id"] = remap[f["id"]]
    for n in kept:
        fam_of[n] = remap[fam_of[n]]

    # 定序：族内分层；数词族用数值当 rank（序列反序）
    by_family = defaultdict(list)
    for n in kept:
        by_family[fam_of[n]].append(n)
    rank_of, cyclic_all = {}, set()
    for nodes in by_family.values():
        level, cyclic = rank_levels(nodes, edges)
        cyclic_all |= cyclic
        card_units = {stats[x]["cardinal"][0] for x in nodes if stats[x].get("cardinal")}
        uniform = len(card_units) == 1 and all(stats[x].get("cardinal") for x in nodes)
        for n in nodes:
            card = stats[n]["cardinal"]
            if card and uniform and card[0] == "序列":
                values = [stats[x]["cardinal"][1] for x in nodes]
                rank_of[n] = max(values) + 1 - card[1]
            elif card and uniform:
                rank_of[n] = card[1]
            else:
                rank_of[n] = level[n]

    # 冲突：边方向与 rank 矛盾（只记录，不决议）
    conflicts = defaultdict(list)
    for (a, b), e in edges.items():
        if a in rank_of and b in rank_of and rank_of[a] >= rank_of[b]:
            conflicts[b].append({"with": a, "quote_a": e["quote"], "quote_b": "",
                                 "note": "边方向与层次矛盾"})

    realms = []
    for n, s in kept.items():
        fam = next(f for f in families if f["id"] == fam_of[n])
        realms.append({
            "family_name": fam["name"],
            "power_kind": fam["power_kind"],
            "name": n,
            "rank": rank_of[n],
            "path": s.get("path"),
            "stages": [],
            "first_ch": s["first_ch"],
            "desc": "",
            "aliases": [],
            "origin": origin_for(s, defs_by_name),
            "confidence": confidence_for(s, deg, defs_by_name),
            "verified": False,
            "conflicts": conflicts.get(n, []),
            "evidence": {"coordinate": s["first_coord"] or "",
                         "quote": quote_of.get(n, "")},
        })
    realms.sort(key=lambda r: (r["family_name"], r["rank"], r["name"]))
    attach_stages(stages, realms, fam_of)

    # excluded 只收「形态上像等级、判完不是」的候选：它以审核清单的身份出现，
    # 混进「空气」「可能性就越大」「中阶的晋升」这种短语会把清单报废。
    stage_items = stage_vocab
    realm_names = sorted(kept, key=len, reverse=True)

    def audit_worthy(name, s):
        if name in stage_items or not name:
            return False
        for rn in realm_names:
            if rn != name and name.startswith(rn) and name[len(rn):] in stage_items:
                return False            # 「三转初阶」= 境界 + 小境
        if any(name.endswith(rn) and name != rn for rn in realm_names):
            return False                # 「蛊师三转」= 主语 + 境界
        # 只收「长得像境界」的：以等级单位收尾，或本来就被可信定义句点过名。
        # 靠枚举句进来的短语（「岩蜥李强」「得坐」）不进来 —— 它们不是待判定的
        # 候选，是坏句子里的碎片；放进审核清单只会让人失去看清单的意愿。
        return name[-1] in UNIT_CHARS or name in defs_by_name

    excluded = [{"name": n, "kind": "noise",
                 "reason": "形态像等级，但无定义句、无关系边、非数词族",
                 "origin": origin_for(s, defs_by_name),
                 "evidence": {"coordinate": s["first_coord"] or "",
                              "quote": quote_of.get(n, "")}}
                for n, s in dropped.items() if audit_worthy(n, s)]

    warnings = []
    if cyclic_all:
        warnings.append(f"{len(cyclic_all)} 个候选处在关系环上，层次待人工确认"
                        f"（{'、'.join(sorted(cyclic_all)[:6])} 等）")
    if excluded:
        warnings.append(f"{len(excluded)} 个形态可疑的候选已列入 excluded")
    if not realms:
        warnings.append("未识别出任何境界体系：可能是定义句的句式没命中，也可能这本书没有修为设定；"
                        "确认有的话写 realms.overrides.json，再跑 synthesize")

    return {
        "schema": "realms-scan/1",
        "note": "机器扫描结果，可整份重写；人工结论请写 realms.overrides.json",
        "chapters": len(chapters),
        "families": families,
        "realms": realms,
        "excluded": excluded,
        "definitions": defs,
        "stages": [{"items": st["items"], "coordinate": st["coordinate"],
                    "quote": st["quote"]} for st in stages],
        "edges": [{"from": a, "to": b, "weight": e["weight"], "kind": e["kind"],
                   "coordinate": e["coordinate"], "quote": e["quote"]}
                  for (a, b), e in sorted(edges.items(),
                                          key=lambda x: (-x[1]["weight"], x[0]))][:400],
        "candidates": sorted(
            [{"name": s["name"], "count": s["count"], "r": s["r"], "o": s["o"],
              "chapters": len(s["chapters"]), "frames": sorted(s["frames"]),
              "first_ch": s["first_ch"], "origin": origin_for(s, defs_by_name),
              "confidence": confidence_for(s, deg, defs_by_name),
              "samples": s["samples"][:1]}
             for s in list(kept.values()) + list(dropped.values())],
            key=lambda x: (x["confidence"], x["name"])),
        "warnings": warnings,
    }
