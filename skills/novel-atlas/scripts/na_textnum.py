# 由 scripts/sync_skills.py 从 scripts/novel_atlas/textnum.py 生成，请勿手改。
"""中文数字、句子切分与候选清洗。

为什么会有这一层：`cn2int` 曾在 `realms.py` 与 `chunk.py` 各有一份——一份要认
「廿卅」、一份要认「十2章」这种中阿混写，两份能力不同，谁也不知道该以哪份为准；
句子切分、偏移定位与候选清洗也一直只长在 `realms.py` 里。这些都不属于任何
一本书的业务，属于文本本身，所以收到包内一处。

口径（容易踩的两点）：

- `cn2int` 的 `None` 表示「不是一个数量」——解析失败与数值 0 都归到这里；
  调用方用 `is None` 判断、不要拿 0 当合法值。
- `coord` 的段号按空行计，没有空行时退回按换行计；证据坐标 chN:pM 与
  `seek.py` 的段落口径就是这一套。
"""

from __future__ import annotations

import re

# 表示「等级」这个概念的元词汇，不是具体境界名。clean_candidate 用它把
# 「境界」「修为」这类词本身剔出候选。
META = r"(?:境界|修为|实力|等级|阶位|品级|层次|道行)"

# 中文数字。大写数字与「廿卅」也收：章标题里两种写法都很常见。
# 廿/卅 放在「数位」里按加法累加（廿三 = 23），不是按单位相乘。
CN_DIGITS = {"零": 0, "〇": 0, "一": 1, "二": 2, "两": 2, "三": 3, "四": 4,
             "五": 5, "六": 6, "七": 7, "八": 8, "九": 9,
             "壹": 1, "贰": 2, "叁": 3, "肆": 4, "伍": 5,
             "陆": 6, "柒": 7, "捌": 8, "玖": 9, "廿": 20, "卅": 30}
CN_UNITS = {"十": 10, "百": 100, "千": 1000, "万": 10000,
            "拾": 10, "佰": 100, "仟": 1000, "萬": 10000}
_DIGIT_TO_CN = dict(zip("0123456789", "零一二三四五六七八九"))

SENT_FIND = re.compile(r"[^。！？\n]+")

PUNCT = "，。；：、！？“”‘’《》〈〉【】（）()「」『』…—·,.;:!?\"' \t\u3000"

# 候选清洗用的通用汉语虚词，不是境界词表。
LEAD_NOISE = ("到", "至", "入", "了", "的", "是", "为", "在", "从", "向", "于",
              "把", "将", "被", "便", "就", "已", "又", "再", "才", "都", "也",
              "和", "与", "及", "或", "这", "那", "其", "之", "所", "以", "而",
              "但", "却", "则", "若", "如", "此", "某", "个", "位", "名", "种",
              "股", "道", "丝", "缕")
TAIL_NOISE = ("的", "了", "着", "过", "之", "者", "们", "等", "罢", "吧", "呢",
              "啊", "呀", "么", "后", "前", "时", "处", "上", "下", "中", "里",
              "内", "外", "间", "地", "得")
# 枚举段落的前缀动词：截掉动词之前的主语，避免把「下境界包括了炼气」整段当一个条目。
# 长词放前面：「划分为」要整词命中，不能被单字的「为」先截断。
LIST_VERB_RE = re.compile(
    r"(?:包括|包含|划分为|分为|分成|分作|共分|依次为|依次是|分别是|有|是|为)")


def cn2int(s):
    """中文数字转整数：'一千二百三十四' → 1234；'12' → 12；'廿1' → 21。

    中文单位与阿拉伯数字混写（「十2章」「廿3回」）在网文里很常见，先把阿拉伯
    数字段映射成单个汉字再走统一解析，避免整串返回 None。

    两个容易踩的口径：

    - 没有单位的一串数位按**累加**算（「七八层」= 15），不是「最后一位生效」。
      网文里这种连写基本都是范围（七八层、三四级），数值怎么算都不对；但境界
      扫描的取舍（哪些算连续序列、哪些进 excluded）建立在这个值上，换口径会
      让同一本书扫出另一套结果。
    - 结果 0 与解析失败都返回 None：「零级」「零转」不是数量，调用方不该拿到
      一个看起来合法的 0。
    """
    s = (s or "").strip()
    if not s:
        return None
    if s.isdigit():
        return int(s)
    s = re.sub(r"\d", lambda m: _DIGIT_TO_CN[m.group()], s)
    total = section = 0
    for ch in s:
        if ch in CN_DIGITS:
            section += CN_DIGITS[ch]
        elif ch in CN_UNITS:
            unit = CN_UNITS[ch]
            section = (section or 1) * unit
            if unit >= 100:
                total += section
                section = 0
        else:
            return None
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
        p = LIST_VERB_RE.split(p)[-1].strip(" 　\t：")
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
