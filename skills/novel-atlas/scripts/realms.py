#!/usr/bin/env python3
# 由 scripts/sync_skills.py 从 scripts/realms.py 生成，请勿手改。
# -*- coding: utf-8 -*-
"""境界体系扫描器（v3）—— 从分章文本反推可比域与族内层次，产出可被逐条反驳的初稿。

为什么长这样：

    v2 的写法是一张通用境界词表 + 一条全局 order 链。词表注定只覆盖见过的书；
    order 链无法表达「两套体系不可比」。v3 换成三条：

    1. 词从语料来：代码只认「等级」这个概念的元词汇与等级单位量词，不认任何具体境界名。
    2. 顺序从关系来：枚举句、上下位句、数词族给边；边给不出的先后就并列，不编。
    3. 产物分层：机器只写 ``realms.scan.json``，人工结论在 ``realms.overrides.json``，
       权威 ``realms.json`` 是两者合成 —— 重扫永远不会冲掉人工结论。

数据形状见 references/schema.md 的 realms 章。用法：

    realms.py --book <书>                  # scan：只打印报告
    realms.py --book <书> write            # 扫描 → scan.json → 合成 realms.json
    realms.py --book <书> synthesize       # 只按 scan + overrides + 待处理清单重新合成
    realms.py --book <书> review           # 待确认清单（按可疑度排序）
    realms.py --book <书> check realms.json
"""

import argparse
import hashlib
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _bootstrap  # noqa: E402,F401  (支持扁平模块分发形态)
from novel_atlas.book import add_book, add_json, book_of, emit_json  # noqa: E402
from novel_atlas.merge.realms import PENDING_FILE, pending_status, read_pending  # noqa: E402
from novel_atlas.store import AtlasStore, manifest_path  # noqa: E402

SCHEMA_VERSION = 3
OVERRIDES_SCHEMA = "realms-overrides/1"
SCAN_FILE = "realms.scan.json"
OVERRIDES_FILE = "realms.overrides.json"
REALMS_FILE = "realms.json"
BACKUP_FILE = "realms.v1.json"

# 表示「等级」这个概念的元词汇，不是具体境界名。
META = r"(?:境界|修为|实力|等级|阶位|品级|层次|道行)"
# 汉语里表示等级单位的量词，不是具体境界名。
UNIT = r"(?:转|品|阶|重|层|星|段|级|劫|境|期)"

# 数字（含中文数字、阿拉伯数字、廿卅这类合写）
NUM = r"[一二三四五六七八九十百千零〇两\d廿卅]{1,4}"

FRAMES = {
    # 定义框架：一句话把整条链列出来
    "count": re.compile(rf"({NUM})\s*(?:大|个|种|重)?\s*{META}"),
    # 定义框架：一句话把整条链列出来。只用来定位主语的起点，不参与取条目
    # （取条目在 enum_items）；要有 分成 / 分作，「修为分成三层」才能定位到动词。
    "enum": re.compile(
        r"(?:分为|划分为|分成|分作|依次是|分别是|从低到高|由低到高|从高到低|由高到低)"
        r"[：:]?\s*([^。；]{4,200})"),
    "stage": re.compile(r"每一?\s*[^，。]{0,12}?\s*(?:又|还)?\s*分(?:为)?\s*([^。；]{2,100})"),
    # 不带「每」的小境界句：「筑基期分为初期、中期、后期」。要求「分」前面的
    # 那截本身是等级词（以单位收尾），否则「功法分为上中下三品」也会进来。
    "stage_named": re.compile(
        rf"([\u4e00-\u9fa5]{{2,6}}(?:{UNIT}))\s*(?:之?中)?\s*(?:又|还)?\s*分(?:为|作|成)"
        r"\s*([^。；]{2,100})"),
    "direction": re.compile(r"(由低到高|从低到高|由高到低|从高到低)"),
    # 关系框架：给出两两先后
    "above": re.compile(
        r"([\u4e00-\u9fa5A-Za-z0-9]{1,8})\s*(?:之上|以上)\s*(?:是|便是|为|就是)\s*"
        r"([\u4e00-\u9fa5A-Za-z0-9]{1,8})"),
    "below": re.compile(
        r"([\u4e00-\u9fa5A-Za-z0-9]{1,8})\s*(?:之下|以下)\s*(?:是|便是|为|就是)\s*"
        r"([\u4e00-\u9fa5A-Za-z0-9]{1,8})"),
    "fromto": re.compile(
        r"从\s*([\u4e00-\u9fa5A-Za-z0-9]{1,8})\s*(?:一路|修炼|突破|晋升)?\s*"
        r"(?:到|至)\s*([\u4e00-\u9fa5A-Za-z0-9]{1,8})"),
    "break": re.compile(
        r"(?:突破|晋升|进阶|踏入|迈入|升至|升入|达到)\s*(?:到|至|入|了)?\s*"
        r"([\u4e00-\u9fa5A-Za-z0-9]{1,8})"),
    "reach": re.compile(
        rf"{META}\s*(?:已|已经)?\s*(?:达到|达|是|为)\s*([\u4e00-\u9fa5A-Za-z0-9]{{1,8}})"),
    # 形态框架
    "cardinal": re.compile(rf"(?:第\s*)?({NUM})\s*({UNIT})"),      # 三转 / 第九阶
    "prefix_seq": re.compile(r"(序列)\s*([0-9一二三四五六七八九十百零〇]{1,3})"),  # 序列9
    "suffix": re.compile(rf"([\u4e00-\u9fa5]{{1,6}})(?:{UNIT})"),  # 仅用于校验已知名字
}

STRONG_FRAMES = {"count", "enum", "stage", "above", "below", "fromto",
                 "prefix_seq"}
# R 语境只收强语义词。「修炼」「战力」在书里几乎每页都有，算进来等于没有筛选。
REALM_CONTEXT_RE = re.compile(rf"{META}|突破|晋升|进阶|踏入|迈入|跌落|瓶颈")

# 「只剩 X 这一层」——枚举链的尾巴常这么写，补一条单点召回。
ONLY_RE = re.compile(
    r"(?:只剩|只剩下|只有|仅有|仅|只)\s*(?:下|剩下)?\s*"
    r"([\u4e00-\u9fa5]{2,6}?)(?:这一|一)?(?:层|级|阶|境|重|道)?")
# 枚举段落的前缀动词：截掉动词之前的主语，避免把「下境界包括了炼气」整段当一个条目。
# 长词放前面：「划分为」要整词命中，不能被单字的「为」先截断。
LIST_VERB_RE = re.compile(
    r"(?:包括|包含|划分为|分为|分成|分作|共分|依次为|依次是|分别是|有|是|为)")

# 功法名：以 功/诀/经/法/术/典/篇 结尾的 2-4 字词。只用于把「第X层」判成功法层级，
# 不用于境界召回。
TECH_RE = re.compile(r"[\u4e00-\u9fa5]{2,4}(?:功|诀|经|法|术|典|篇)")
# 功法名紧贴在层级数字前，才算「这是功法层」。放宽到整句会把「宗门典籍记载」
# 这种普通用词也算成功法，进而把整条修为链判成功法层级。
TECH_ADJ_RE = re.compile(
    r"[\u4e00-\u9fa5]{2,4}(?<![已曾都就刚便也还正才])(?:功|诀|经|篇|术|典|法)\s*的?\s*第?\s*$")
# 副词 + 功法语素 的假功法： 「我已经二转」「刚晋升三转」里的 经/升 都不是书名的一部分。
# 只排除紧邻的少数高频副词，不做词表 —— 书名（《大衍经》三转）仍能命中。
TECH_MORPHEME = ("功", "诀", "经", "法", "术", "篇", "典")

# 候选清洗用的通用汉语虚词，不是境界词表。
LEAD_NOISE = ("到", "至", "入", "了", "的", "是", "为", "在", "从", "向", "于",
              "把", "将", "被", "便", "就", "已", "又", "再", "才", "都", "也",
              "和", "与", "及", "或", "这", "那", "其", "之", "所", "以", "而",
              "但", "却", "则", "若", "如", "此", "某", "个", "位", "名", "种",
              "股", "道", "丝", "缕")
TAIL_NOISE = ("的", "了", "着", "过", "之", "者", "们", "等", "罢", "吧", "呢",
              "啊", "呀", "么", "后", "前", "时", "处", "上", "下", "中", "里",
              "内", "外", "间", "地", "得")
PUNCT = "，。；：、！？“”‘’《》〈〉【】（）()「」『』…—·,.;:!?\"' \t\u3000"

CN_NUM = {"零": 0, "〇": 0, "一": 1, "二": 2, "两": 2, "三": 3, "四": 4, "五": 5,
          "六": 6, "七": 7, "八": 8, "九": 9, "十": 10, "廿": 20, "卅": 30,
          "百": 100, "千": 1000}

SENT_FIND = re.compile(r"[^。！？\n]+")
NUM_UNIT_RE = re.compile(rf"^({NUM})({UNIT})$")
QUOTE_RE = re.compile(r"^ch(\d+)(?::p(\d+))?$")


def cn2int(s):
    """中文数字转整数，支持 1-9999 与廿/卅。失败返回 None。"""
    s = (s or "").strip()
    if not s:
        return None
    if s.isdigit():
        return int(s)
    if s in ("廿", "卅"):
        return CN_NUM[s]
    if s == "十":
        return 10
    total, section = 0, 0
    for ch in s:
        if ch not in CN_NUM:
            return None
        v = CN_NUM[ch]
        if v in (100, 1000):
            section = (section or 1) * v
            total += section
            section = 0
        elif v == 10:
            section = (section or 1) * 10
        else:
            section += v
    return (total + section) or None


def int2cn(n):
    """整数转中文数字，覆盖 0-99（境界数够用）。"""
    digits = "零一二三四五六七八九"
    if n < 10:
        return digits[n]
    if n < 20:
        return "十" + (digits[n % 10] if n % 10 else "")
    if n < 100:
        return digits[n // 10] + "十" + (digits[n % 10] if n % 10 else "")
    return str(n)


def iter_sentences(text):
    """按句切分并给出句首偏移；换行也算断句。"""
    for m in SENT_FIND.finditer(text):
        s = m.group(0).strip()
        if s:
            yield m.start() + m.group(0).find(s), s


def coord(text, pos, ch):
    """句首偏移 → chN:pM。优先按空行计段，无空行退回按换行计段。"""
    head = text[:max(pos, 0)]
    blank = head.count("\n\n")
    p = blank + 1 if blank else head.count("\n") + 1
    return f"ch{ch}:p{p}"


def split_items(s):
    """枚举/小境界列表切分。"""
    s = re.sub(r"[（(][^）)]*[）)]", "", s or "")
    parts = re.split(r"[、，,；;/]|(?:和|与|及)(?=[\u4e00-\u9fa5]{1,4}$)", s)
    out = []
    for p in parts:
        p = (p or "").strip(" 　\t：:")
        # 「分别是初阶」「依次为甲」：条目自带的列举动词先剥掉
        p = LIST_VERB_RE.split(p)[-1].strip(" 　\t：:")
        if p:
            out.append(p)
    return out


def clean_candidate(s):
    """候选清洗：去虚词、去标点、限长。

    不做语义黑名单：「某宗」是境界还是宗门，靠框架、边和人的判断区分，不靠词表。
    """
    if not s:
        return ""
    s = s.strip(PUNCT)
    changed = True
    while changed and s:
        changed = False
        for w in LEAD_NOISE:
            if s.startswith(w) and len(s) > len(w):
                s = s[len(w):]
                changed = True
                break
        for w in TAIL_NOISE:
            if s.endswith(w) and len(s) > len(w):
                s = s[:-len(w)]
                changed = True
                break
    s = s.strip(PUNCT)
    if not (2 <= len(s) <= 6):
        return ""
    if re.search(META, s):
        return ""
    if s.isdigit():
        return ""
    if all(ch in PUNCT for ch in s):
        return ""
    return s


def load_chapters(root):
    ch_dir = Path(root) / "chapters"
    if not ch_dir.exists():
        raise SystemExit(f"找不到 {ch_dir}，请先运行 chunk.py")
    out = []
    for p in sorted(ch_dir.glob("ch-*.txt")):
        m = re.search(r"ch-(\d+)", p.name)
        if not m:
            continue
        out.append((int(m.group(1)), p.read_text(encoding="utf-8", errors="replace")))
    return out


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
COUNT_PHRASE_RE = re.compile(
    rf"(?:一共|共有|总共|合计|共)?有?(?:划分|分)?(?:为|成|作)?\s*{NUM}\s*(?:大|个|种)?"
    rf"(?:{UNIT}(?:小)?(?:境界|层次|等级|阶段)?|境界|层次|等级|阶段)$")
DIRECTION_PHRASE_RE = re.compile(
    r"^(?:依次|分别)$|(?:从|由)(?:低|高|下|上)到(?:高|低|上|下)$")


def family_subject(sent, end):
    """从定义句里取主语作可比域名。取不到返回空串，由分族逻辑命名为「默认」。"""
    # 「…共分三层，分别是…」：动词前只剩一个逗号，主语就在逗号前的那个小句里
    head = re.split(r"[，,：:；;、]", sent[:end].rstrip("，,：:；;、"))[-1]
    head = COUNT_PHRASE_RE.sub("", head)
    head = DIRECTION_PHRASE_RE.sub("", head)
    # 先剥后缀再删虚词：「修为」里的「为」是词的一部分，先删虚词会留下「修」
    head = re.sub(r"(境界|修为|体系|等级|实力|阶位|品级|层次|道行)$", "", head)
    head = re.sub(r"(一共|共有|总共|合计|分为|划分|依次|分别|从低到高|由低到高|"
                  r"从高到低|由高到低|有|是|为|了|的|其|在|中|内|共|下|上)", "", head)
    head = head.strip(PUNCT)
    return head[-8:] if 2 <= len(head) <= 8 else ""


def looks_like_technique(items, subject=""):
    """一个可比域是不是功法层级：看条目/族名本身带功法语素，不看句子里有没有
    「典籍」这类普通词。"""
    if subject and subject.endswith(TECH_MORPHEME):
        return True
    return any(x.endswith(TECH_MORPHEME) for x in items)


STRONG_ENUM_VERB_RE = re.compile(
    r"分为|划分为|分成|分作|分别是|依次是|依次为|从低到高|由低到高|从高到低|由高到低|包括|包含|共分")
# 「数字 + 等级单位」：三层 / 五品 / 九转 / 三大阶段。等级列表后面几乎总跟着它；
# 门派、帮会、宝物列表后面跟的是「七大派」「三件宝物」这类。
LEVEL_QTY_RE = re.compile(
    rf"[一二三四五六七八九十百零〇\d]+\s*(?:大|个|种|名)?\s*(?:{UNIT})")
# 「三阶又分初期、中期、后期三个小境界」——不是「每一…」句式，靠尾巴认。
STAGE_TAIL_RE = re.compile(r"(?:个|种)\s*(?:小)?(?:境界|阶段|层次|等级)")
STAGE_ANY_RE = re.compile(r"分(?:为)?\s*([^。；]{2,60})")
UNIT_CHARS = "转品阶重层星段级劫境期"
# 枚举条目里出现这些虚词说明它不是名词，而是半句话（「三阶又分初期」）。
# 这是通用汉语功能词，不是境界词表。
ITEM_NOISE_RE = re.compile(r"(分|是|为|有|包括|包含|依次|分别|共|又|还|等|则|并|但|而且)")


def enum_items(sent):
    """从一句里取有序枚举。

    真实文本几乎不写「境界分为 A、B、C」这种教科书句式，更多是
    「下境界包括了 A、B、C 等五层，中境界有 D、E、F 三层」。所以按小句切，
    只处理「本小句含元词汇」或「整句含元词汇且本小句带枚举动词」的小句——
    否则一句话里的帮派名、物品名只要同句出现「境界」二字就会被当成等级链。

    这里只管召回，不追求精确：拿不准的先收进来，等级链对不对交给后面的复核。
    """
    items = []
    has_meta = bool(re.search(META, sent))
    if not has_meta:
        return items
    # 冒号不分小句：「分为：A、B、C」「共分三层：A、B、C」的列表在冒号后面
    for clause in re.split(r"[，。；]", sent):
        if not clause:
            continue
        if not (re.search(META, clause) or STRONG_ENUM_VERB_RE.search(clause)):
            continue
        # 只有量词才算定义句：否则「包括 A、B 等人都只有 X 修为」这类句子
        # 会把一串人名当成等级链。量词也常写在上一小句（「共分三层，分别是…」），
        # 所以带强枚举动词的小句自己没有量词时，看整句有没有。
        if not LEVEL_QTY_RE.search(clause) and not (
                STRONG_ENUM_VERB_RE.search(clause) and LEVEL_QTY_RE.search(sent)):
            continue
        parts = clause.split("、")
        if len(parts) < 2:
            continue
        for i, seg in enumerate(parts):
            if i == 0:
                # 第一段带着主语和动词（「中境界有炼虚」），先剥掉再当条目；
                # 动词后面可能还有一个冒号（「分为：A」）
                seg = re.split(r"[：:]", LIST_VERB_RE.split(seg)[-1])[-1]
            for piece in re.split(r"直至|直到|以至|一直到", seg):
                piece = re.sub(r"等.*$", "", piece)
                # 去掉「大乘三层」「结丹三个境界」这种尾巴，但保「一阶」：只有前面
                # 还有 ≥2 个汉字时才剥，否则会把数词族本身剥成空串。
                m_tail = re.match(
                    rf"^([\u4e00-\u9fa5]{{2,}}?)[一二三四五六七八九十百零〇\d]+"
                    rf"(?:大|个|种)?(?:层|级|阶|重|品|境|道|境界|阶段|层次|等级)$", piece)
                if m_tail:
                    piece = m_tail.group(1)
                cand = clean_candidate(piece)
                if cand and cand not in items and not ITEM_NOISE_RE.search(cand):
                    items.append(cand)
    for m in ONLY_RE.finditer(sent):
        cand = clean_candidate(m.group(1))
        if cand and cand not in items:
            items.append(cand)
    # 「序列 9 … 序列 0」这类前缀族不含等级量词，单独认：同一句里 ≥3 个才算链。
    if len(items) < 2:
        seqs = [(cn2int(m.group(2)), f"序列{cn2int(m.group(2))}")
                for m in FRAMES["prefix_seq"].finditer(sent)]
        seqs = [(v, n) for v, n in seqs if v is not None]
        if len(seqs) >= 3:
            seqs.sort(key=lambda x: -x[0])          # 数字越大越弱
            items = [n for _, n in seqs]
    return [x for x in items if not x.startswith("第")]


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
            if re.search(META, sent) and stage_m is None:
                items = enum_items(sent)
                if len(items) >= 2:
                    m_count = FRAMES["count"].search(sent)
                    n = cn2int(m_count.group(1)) if m_count else None
                    if n is None:
                        # 「共九阶」「一共九转」—— 数量声明常这么写，不带「境界」二字
                        m_qty = re.search(
                            rf"(?:共|共有|一共|合计|总共)\s*({NUM})\s*(?:{UNIT})", sent)
                        if m_qty:
                            n = cn2int(m_qty.group(1))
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
            sm = FRAMES["stage"].search(sent)
            if sm is None and STAGE_TAIL_RE.search(sent) and re.search(META, sent):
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


# ---------------------------------------------------------------- 合成


def realm_id(name):
    """id 不透明、与 rank 解耦；改名即新条目（改名请改用 aliases）。

    8 位 = 32 bit：单本两千级境界的碰撞概率约 0.05%。真撞了由
    ``synthesize`` 里的后缀兜底处理，不指望概率本身够小。
    """
    return "r_" + hashlib.sha1(name.encode("utf-8")).hexdigest()[:8]


def load_json(p, default=None):
    p = Path(p)
    if not p.is_file():
        return default
    return json.loads(p.read_text(encoding="utf-8"))


def index_overrides(ov):
    """overrides 以 name 为键；aliases 也建索引。"""
    idx, fam_idx = {}, {}
    for item in (ov or {}).get("realms") or []:
        for key in [item.get("name"), *(item.get("aliases") or [])]:
            if key:
                idx.setdefault(key, item)
    for item in (ov or {}).get("families") or []:
        if item.get("name"):
            fam_idx[item["name"]] = item
    return idx, fam_idx


def pending_adds(items):
    """清单里标为「是境界」的条目，转成与 overrides 的 add 相同的形状。

    分批抽取时才发现、扫描里没有的境界：agent 复核后在清单里写下族与层次，
    这里把它们当成人已确认的条目并入。没写层次的没法定位，直接指出是哪一条。
    """
    out = []
    for it in items or []:
        if it.get("status") != "realm" or not it.get("name"):
            continue
        rank = it.get("rank")
        if not isinstance(rank, int) or isinstance(rank, bool):
            raise SystemExit(f"{PENDING_FILE}：「{it['name']}」标为 realm，但没写 rank"
                             "（族内层次的整数）。补上后重跑 synthesize")
        chs = [s.get("ch") for s in it.get("seen") or [] if isinstance(s.get("ch"), int)]
        out.append({"name": it["name"], "action": "add",
                    "family": it.get("family") or "默认", "rank": rank,
                    "stages": list(it.get("stages") or []),
                    "first_ch": min(chs) if chs else None,
                    "evidence": {"coordinate": f"ch{min(chs)}"} if chs else {},
                    "origin": "manual", "verified": False})
    return out


def synthesize(scan, ov, pending=None):
    """权威 = scan 全量 − exclude + overrides 新增 + 清单里确认的境界 + overrides 覆盖
    + overrides 的记忆线。"""
    ov = ov or {}
    idx, fam_idx = index_overrides(ov)
    # 同名条目以 overrides 为准：它是更明确的结论（例如把它排除了）
    for patch in pending_adds(pending):
        idx.setdefault(patch["name"], patch)
    out_fams, fam_by_name = [], {}
    id_owner = {}

    def alloc_id(name, preferred=None):
        """同一个名字永远得到同一个 id；两个不同名字算出同一 id 时加后缀。"""
        base = preferred or realm_id(name)
        rid, n = base, 2
        while rid in id_owner and id_owner[rid] != name:
            rid = f"{base}_{n}"
            n += 1
        id_owner[rid] = name
        return rid

    def ensure_family(name, patch=None, first_ch=None, evidence=None, kind=None):
        fam = fam_by_name.get(name)
        if fam is None:
            fam = {"id": f"fam_{len(out_fams) + 1:02d}", "name": name,
                   "power_kind": (patch or {}).get("power_kind") or kind or "realm",
                   "first_ch": first_ch,
                   "desc": (patch or {}).get("desc", ""),
                   "verified": bool((patch or {}).get("verified", False)),
                   "evidence": evidence}
            out_fams.append(fam)
            fam_by_name[name] = fam
        return fam

    for f in scan.get("families") or []:
        patch = fam_idx.get(f["name"])
        fam = ensure_family(f["name"], patch, f.get("first_ch"), f.get("evidence"),
                            f.get("power_kind"))
        if patch:
            if patch.get("power_kind"):
                fam["power_kind"] = patch["power_kind"]
            if patch.get("desc"):
                fam["desc"] = patch["desc"]
            if "verified" in patch:
                fam["verified"] = bool(patch["verified"])
    for name, patch in fam_idx.items():
        if patch.get("action") == "add" and name not in fam_by_name:
            ensure_family(name, patch)

    out_realms, seen = [], set()
    for r in scan.get("realms") or []:
        patch = idx.get(r["name"])
        if patch and patch.get("action") == "exclude":
            continue
        fam_name = (patch or {}).get("family") or r["family_name"]
        fam = ensure_family(fam_name, fam_idx.get(fam_name))
        item = {
            "id": alloc_id(r["name"], (patch or {}).get("id")),
            "family": fam["id"],
            "path": (patch or {}).get("path", r.get("path")),
            "name": r["name"],
            "rank": int((patch or {}).get("rank", r["rank"])),
            "stages": list((patch or {}).get("stages", r.get("stages") or [])),
            "first_ch": r.get("first_ch"),
            "desc": (patch or {}).get("desc", r.get("desc", "")),
            "aliases": list((patch or {}).get("aliases", r.get("aliases") or [])),
            "origin": r["origin"],
            "confidence": r["confidence"],
            "verified": bool((patch or {}).get("verified", r.get("verified", False))),
            "conflicts": r.get("conflicts") or [],
            "evidence": r.get("evidence") or {},
        }
        out_realms.append(item)
        seen.add(item["name"])

    # overrides 新增：scan 没提到、但人已确认存在的境界（迁移的 accept 也走这条路，
    # 否则重扫一次就会把迁移结论抹掉）
    for name, patch in idx.items():
        if patch.get("action") not in ("add", "accept") or name in seen:
            continue
        fam_name = patch.get("family") or "默认"
        fam = ensure_family(fam_name, fam_idx.get(fam_name))
        out_realms.append({
            "id": alloc_id(name, patch.get("id")), "family": fam["id"],
            "path": patch.get("path"), "name": patch.get("name") or name,
            "rank": int(patch.get("rank", 1)),
            "stages": list(patch.get("stages") or []),
            "first_ch": patch.get("first_ch"), "desc": patch.get("desc", ""),
            "aliases": list(patch.get("aliases") or []),
            "origin": patch.get("origin") or ("migrated" if patch["action"] == "accept"
                                              else "manual"),
            "confidence": 1.0,
            "verified": bool(patch.get("verified", True)),
            "conflicts": [], "evidence": patch.get("evidence") or {},
        })
        seen.add(name)

    excluded, seen_ex = [], set()
    for e in (scan.get("excluded") or []) + (ov.get("excluded") or []):
        patch = idx.get(e["name"])
        if patch and patch.get("action") == "accept":
            continue
        if e["name"] in seen_ex:
            continue
        seen_ex.add(e["name"])
        excluded.append({"name": e["name"], "kind": e.get("kind", "noise"),
                         "reason": e.get("reason", ""),
                         "origin": e.get("origin", "suffix"),
                         "evidence": e.get("evidence") or {}})

    # 空族不写；族 id 重排保持 fam_01 起连续
    used = {r["family"] for r in out_realms}
    out_fams = [f for f in out_fams if f["id"] in used]
    remap = {f["id"]: f"fam_{i:02d}" for i, f in enumerate(out_fams, 1)}
    for f in out_fams:
        f["id"] = remap[f["id"]]
    for r in out_realms:
        r["family"] = remap[r["family"]]
    out_realms.sort(key=lambda r: (r["family"], r["rank"], r["name"]))

    return {
        "schema_version": SCHEMA_VERSION,
        "meta": scan.get("meta") or {},
        "families": out_fams,
        "realms": out_realms,
        "excluded": excluded,
        "power_history": ov.get("power_history") or {},
    }


# ---------------------------------------------------------------- 校验


def chapters_text(book):
    root = Path(book)
    if not (root / "chapters").is_dir():
        return None
    return "\n".join(text for _, text in load_chapters(root))


def check(book, spec_path, as_json=False):
    """分级体检：error 只留「下游会崩」，语义问题一律 warning。"""
    spec_path = Path(spec_path)
    if not spec_path.is_file():
        msg = (f"找不到体系文件：{spec_path}\n"
               "  这本书可能没有境界体系（都市 / 悬疑 / 短篇常见）；"
               "先跑 realms.py --book <书目录> write。")
        if as_json:
            emit_json("realms check", book, 1, spec=str(spec_path), realms=0,
                      checked_data=False, errors=[msg], warnings=[])
            return 1
        raise SystemExit(msg)

    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    if spec.get("schema_version") != SCHEMA_VERSION:
        msg = (f"{spec_path} 是旧格式（schema_version={spec.get('schema_version')}）\n"
               "  v3 不再读旧结构，先跑迁移：\n"
               f"  python \"<SKILL_DIR>/scripts/migrate_realms.py\" --book \"{book}\"")
        if as_json:
            emit_json("realms check", book, 1, spec=str(spec_path), realms=0,
                      checked_data=False, errors=[msg], warnings=[])
            return 1
        raise SystemExit(msg)

    errs, warns = [], []
    families = spec.get("families") or []
    realms = spec.get("realms") or []
    fam_ids = [f.get("id") for f in families]
    if len(fam_ids) != len(set(fam_ids)) or not all(fam_ids):
        errs.append({"rule": "family.id", "msg": "families[].id 有重复或缺失"})
    fam_set = set(fam_ids)

    ids, seen_name, seen_pos = set(), set(), {}
    for r in realms:
        rid = r.get("id")
        if not rid:
            errs.append({"rule": "realm.id.missing", "name": r.get("name")})
            continue
        if rid in ids:
            errs.append({"rule": "realm.id.dup", "realm": rid})
        ids.add(rid)
        if r.get("family") not in fam_set:
            errs.append({"rule": "realm.family.dangling", "realm": rid,
                         "family": r.get("family")})
        key = (r.get("family"), r.get("path") or "", r.get("rank"))
        if key in seen_pos:
            errs.append({"rule": "realm.rank.dup", "realm": rid,
                         "msg": f"{key} 已被 {seen_pos[key]} 占用"})
        seen_pos.setdefault(key, rid)
        nm = (r.get("family"), r.get("name"))
        if nm in seen_name:
            errs.append({"rule": "realm.name.dup", "realm": rid,
                         "msg": f"同族同名：{r.get('name')}"})
        seen_name.add(nm)
        if not isinstance(r.get("rank"), int):
            errs.append({"rule": "realm.rank.invalid", "realm": rid,
                         "msg": f"rank 必须是整数：{r.get('rank')!r}"})
        ev = r.get("evidence") or {}
        c = (ev.get("coordinate") or "") if isinstance(ev, dict) else str(ev or "")
        if c and not QUOTE_RE.match(c):
            errs.append({"rule": "evidence.coordinate", "realm": rid,
                         "coordinate": c, "expected": "chN 或 chN:pM"})
        for cf in r.get("conflicts") or []:
            warns.append({"rule": "conflict.open", "realm": rid,
                          "msg": f"与 {cf.get('with')} 的证据冲突未解"})

    # 引文必须真的能在原文搜到 —— 这是「错误可反驳」的地基
    text = chapters_text(book)
    if text is not None:
        compact = re.sub(r"\s+", "", text)
        for r in realms:
            ev = r.get("evidence") or {}
            q = (ev.get("quote") or "").strip() if isinstance(ev, dict) else ""
            if q and re.sub(r"\s+", "", q)[:40] not in compact:
                errs.append({"rule": "evidence.not_found", "realm": r.get("id"),
                             "name": r.get("name"), "quote": q[:40],
                             "expected": "引文可在原文检索到", "actual": "未命中"})
            if r.get("name") and r["name"] not in text:
                warns.append({"rule": "realm.name.absent", "realm": r.get("id"),
                              "msg": f"名字未在原文出现：{r['name']}"})

    # power_history：引用存在、小阶段匹配、章号不回退、同族跌境。
    # 有 atlas 时以数据里的时间线为准（那才是下游真正会读到的）；否则退回
    # realms.json 里那份（迁移完、还没 merge 的中间态）。
    idx = {r["id"]: r for r in realms if r.get("id")}
    checked_data = manifest_path(book).is_file()
    if checked_data:
        entities = AtlasStore(book, needs=("entities",)).data.get("entities") or []
        timelines = {e["id"]: (e.get("power_history") or []) for e in entities}
    else:
        timelines = spec.get("power_history") or {}
    for eid, timeline in timelines.items():
        prev = None
        for p in timeline or []:
            rid = p.get("realm")
            r = idx.get(rid)
            if r is None:
                errs.append({"rule": "power_history.realm", "entity": eid,
                             "msg": f"境界 {rid} 不在体系中"})
                continue
            st = r.get("stages") or []
            if p.get("stage") and st and p["stage"] not in st:
                errs.append({"rule": "power_history.stage", "entity": eid,
                             "msg": f"小阶段 {p['stage']} 不属于 {rid}"})
            if not r.get("verified"):
                warns.append({"rule": "power_history.provisional", "entity": eid,
                              "msg": f"引用了未核实的境界 {rid}"})
            if prev is not None:
                a = idx.get(prev.get("realm"))
                if isinstance(p.get("ch"), int) and isinstance(prev.get("ch"), int) \
                        and p["ch"] < prev["ch"]:
                    errs.append({"rule": "power_history.order", "entity": eid,
                                 "msg": f"ch{p['ch']} 章号回退（上一条是 ch{prev['ch']}）"})
                # 同章的多条（换了境界或小阶段）没有先后，不比高低
                if a and p["ch"] != prev.get("ch") and r.get("family") == a.get("family") \
                        and r.get("rank", 0) < a.get("rank", 0):
                    warns.append({"rule": "power_history.regress", "entity": eid,
                                  "msg": f"由 {a['name']} 降到 {r['name']}（跌境？）"})
            prev = p

    pending = sum(1 for r in realms if not r.get("verified"))
    info = {"realms": len(realms), "families": len(families),
            "excluded": len(spec.get("excluded") or []),
            "pending": pending,
            "conflicts": sum(len(r.get("conflicts") or []) for r in realms)}
    code = 0 if not errs else 1

    if as_json:
        emit_json("realms check", book, code, spec=str(spec_path),
                  checked_data=checked_data, errors=errs, warnings=warns, **info)
        return code
    print(f"校验体系 {spec_path}：{info['families']} 个可比域 · {info['realms']} 级"
          f" · {pending} 条待确认 · {info['conflicts']} 条冲突"
          + ("" if checked_data else "（书目录里还没有 atlas/，只校验体系文件）"))
    if errs:
        print(f"\n错误（{len(errs)} 条，会阻塞 build）：")
        for e in errs[:20]:
            print("  ✗ " + json.dumps(e, ensure_ascii=False))
    if warns:
        print(f"\n警告（{len(warns)} 条，不阻塞）：")
        for w in warns[:10]:
            print("  ! " + json.dumps(w, ensure_ascii=False))
    if not errs and not warns:
        print("无问题")
    return code


# ---------------------------------------------------------------- CLI


def read_scan(book):
    p = Path(book) / SCAN_FILE
    if not p.is_file():
        raise SystemExit(f"缺少 {p}\n  先跑 realms.py --book <书目录> write")
    return json.loads(p.read_text(encoding="utf-8"))


def read_overrides(book):
    return load_json(Path(book) / OVERRIDES_FILE, {}) or {}


def write_synthesized(book, scan, ov, pending=None):
    out = synthesize(scan, ov, pending)
    if not out["realms"]:
        return out, None
    path = Path(book) / REALMS_FILE
    path.write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8")
    return out, path


def report(scan):
    fams = scan.get("families") or []
    realms = scan.get("realms") or []
    print(f"扫描 {scan.get('chapters', 0)} 章 → {len(fams)} 个可比域 · "
          f"{len(realms)} 级 · {len(scan.get('excluded') or [])} 条排除 · "
          f"{len(scan.get('definitions') or [])} 句定义")
    for f in fams:
        rows = [r for r in realms if r["family_name"] == f["name"]]
        print(f"\n[{f['name']}] {f['power_kind']} · {len(rows)} 级"
              + (f" · 首现 ch{f['first_ch']}" if f.get("first_ch") else ""))
        for r in sorted(rows, key=lambda x: (x["rank"], x["name"])):
            st = "、".join(r["stages"]) if r["stages"] else "-"
            print(f"  {r['rank']:>3}  {r['name']:<6} {r['origin']:<8} "
                  f"conf={r['confidence']:<4} 小境：{st}")
    if scan.get("excluded"):
        names = "、".join(e["name"] for e in scan["excluded"][:12])
        print(f"\n排除 {len(scan['excluded'])} 条：{names}")
    for w in scan.get("warnings") or []:
        print(f"\n! {w}")


def review(book):
    scan = read_scan(book)
    realms = scan.get("realms") or []
    print(f"待确认 {len(realms)} 条（按可疑度排序，先看最上面的）\n")
    for i, r in enumerate(sorted(realms, key=lambda x: (x["confidence"], x["name"]))[:40], 1):
        c = (r.get("evidence") or {}).get("coordinate", "")
        print(f"{i:>2}. {r['name']:<8} origin={r['origin']:<8} conf={r['confidence']:<4} "
              f"{c:<10} {r['family_name']} rank={r['rank']}")
        for cf in r.get("conflicts") or []:
            print(f"    → 与 {cf['with']} 冲突：{cf.get('note', '')}")
        if not r.get("verified"):
            print(f"    → 确认：{{\"name\": \"{r['name']}\", \"action\": \"accept\"}}")
    todo = [it for it in read_pending(book)
            if pending_status(it) == "pending" and it.get("seen")]
    if todo:
        names = "、".join(it["name"] for it in todo[:8])
        print(f"\n抽取阶段发现 {len(todo)} 个体系里没有的境界名，还没处理：对照原文确认后，"
              f"把结论写进 {PENDING_FILE}（{names}）")
    low = [c for c in (scan.get("candidates") or [])
           if c["confidence"] <= 0.5 and c["name"] not in {r["name"] for r in realms}]
    if low:
        print(f"\n低置信候选 {len(low)} 条（多为形态误召，可批量 exclude）：")
        for c in low[:15]:
            print(f"  - {c['name']:<8} conf={c['confidence']} first=ch{c.get('first_ch')}")
    print("\n改完 overrides（realms.overrides.json）后跑：realms.py --book <书目录> synthesize")


def build_parser():
    """只建 parser，不解析参数；供 MCP / JSON Schema 反射使用。"""
    ap = argparse.ArgumentParser(
        description="扫描境界体系：产出 scan 层 / 合成权威 / 校验",
        epilog="不带子命令时等同 scan（只打印，不写文件）。")
    add_book(ap)
    sub = ap.add_subparsers(dest="mode", metavar="{scan,write,synthesize,review,check}")
    sub.add_parser("scan", help="只扫描并打印报告（默认，不写文件）")
    sub.add_parser("write", help="扫描 → realms.scan.json → 合成 realms.json")
    sub.add_parser("synthesize", help="只按 scan + overrides 重新合成 realms.json")
    sub.add_parser("review", help="按可疑度列出待确认项与低置信候选")
    p_check = sub.add_parser("check", help="分级校验 realms.json")
    p_check.add_argument("spec", nargs="?", default="",
                         help="体系文件路径（相对书目录或绝对路径）")
    add_json(ap)
    for _p in sub.choices.values():
        add_json(_p, hidden=True)
    return ap


def main():
    ap = build_parser()
    args = ap.parse_args()
    if not args.mode:
        args.mode = "scan"
    book = book_of(args.book)

    if args.mode == "check":
        spec = Path(args.spec or REALMS_FILE)
        if not spec.is_absolute() and not spec.is_file():
            spec = book / spec
        return check(book, spec, as_json=args.json)

    if args.mode == "review":
        review(book)
        return 0

    if args.mode == "synthesize":
        out, path = write_synthesized(book, read_scan(book), read_overrides(book),
                                      read_pending(book))
        if args.json:
            emit_json("realms synthesize", book, 0, realms=len(out["realms"]),
                      families=len(out["families"]), file=str(path) if path else None)
            return 0
        if path:
            print(f"权威文件  {path}（{len(out['families'])} 个可比域 · "
                  f"{len(out['realms'])} 级）")
        else:
            print("权威文件  未生成（没有任何境界条目）")
        return 0

    chapters = load_chapters(book)
    scan = build_scan(chapters)
    scan["meta"] = {"comment": "", "book": str(book),
                    "chapters_analyzed": len(chapters), "notes": [], "evidence": []}

    if args.mode == "write":
        scan_path = Path(book) / SCAN_FILE
        scan_path.write_text(json.dumps(scan, ensure_ascii=False, indent=2) + "\n",
                             encoding="utf-8")
        out, spec_path = write_synthesized(book, scan, read_overrides(book), read_pending(book))
        if args.json:
            emit_json("realms write", book, 0, chapters=len(chapters),
                      families=len(scan["families"]), realms=len(scan["realms"]),
                      excluded=len(scan["excluded"]), scan_file=str(scan_path),
                      realms_file=str(spec_path) if spec_path else None,
                      realms_state="written" if spec_path else "empty",
                      warnings=scan.get("warnings") or [])
            return 0
        report(scan)
        print(f"\n扫描层  {scan_path}")
        if spec_path:
            print(f"权威文件  {spec_path}（{len(out['families'])} 个可比域 · "
                  f"{len(out['realms'])} 级）")
            pend = sum(1 for r in out["realms"] if not r.get("verified"))
            if pend:
                print(f"  其中 {pend} 条未核实：realms.py --book \"{book}\" review")
        else:
            print("权威文件  未生成（本次没有识别出境界）")
        return 0

    if args.json:
        emit_json("realms scan", book, 0, chapters=len(chapters),
                  families=scan["families"], realms=scan["realms"],
                  excluded=scan["excluded"], warnings=scan["warnings"])
        return 0
    report(scan)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
