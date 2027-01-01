# 由 scripts/sync_skills.py 从 scripts/novel_atlas/realms/frames.py 生成，请勿手改。
"""境界扫描的元词汇、句式与定义句拆解。

代码只认「等级」这个概念的元词汇与单位量词，不认任何具体境界名；具体名字全部
来自语料，见 scan.py。
"""

import re

from ..textnum import LIST_VERB_RE, META, PUNCT, clean_candidate, cn2int


SCHEMA_VERSION = 3
OVERRIDES_SCHEMA = "realms-overrides/1"
SCAN_FILE = "realms.scan.json"
OVERRIDES_FILE = "realms.overrides.json"
REALMS_FILE = "realms.json"
BACKUP_FILE = "realms.v1.json"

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

NUM_UNIT_RE = re.compile(rf"^({NUM})({UNIT})$")
QUOTE_RE = re.compile(r"^ch(\d+)(?::p(\d+))?$")


COUNT_PHRASE_RE = re.compile(
    rf"(?:一共|共有|总共|合计|共)?有?(?:划分|分)?(?:为|成|作)?\s*{NUM}\s*(?:大|个|种)?"
    rf"(?:{UNIT}(?:小)?(?:境界|层次|等级|阶段)?|境界|层次|等级|阶段)$")
# 数量声明的取值入口：COUNT_PHRASE_RE 带 $ 锚点，只认句尾短语，供 family_subject
# 剥主语用；这里另设不带锚点的同一套口径，认「共分三层：A、B、C」这类句中声明。
# 必须带「共/一共/…」或「分为/划分为/…」这类声明标记，裸「三层功法」不取数。
_COUNT_TAIL = rf"(?:{UNIT}(?:小)?(?:境界|层次|等级|阶段)?|境界|层次|等级|阶段)"
COUNT_VALUE_RE = re.compile(
    rf"(?:一共|共有|总共|合计|共)\s*有?\s*(?:划分|分)?\s*(?:为|成|作)?\s*({NUM})"
    rf"\s*(?:大|个|种)?{_COUNT_TAIL}"
    rf"|(?:划分|分)(?:为|成|作)\s*({NUM})\s*(?:大|个|种)?{_COUNT_TAIL}")
# 数量写在顿号列表的尾巴上，而且是小句的结尾：「…、元婴四层」「…、彼岸这四大境界」。
# 单位后面不再跟名词：「八转层次」是层级称呼，不是数量。
TAIL_COUNT_RE = re.compile(
    rf".*、.*(?:这|等)?\s*({NUM})\s*(?:大|个|种)?(?:{UNIT}|(?:小)?(?:境界|层次|等级|阶段))$")
DIRECTION_PHRASE_RE = re.compile(
    r"^(?:依次|分别)$|(?:从|由)(?:低|高|下|上)到(?:高|低|上|下)$")


def count_value(sent):
    """取定义句声明的等级总数，取不到返回 None（与 cn2int 的 None 口径一致）。"""
    for m in COUNT_VALUE_RE.finditer(sent):
        v = cn2int(m.group(1) or m.group(2))
        if v is not None:
            return v
    # 数量写在列表尾巴上。只认 enum_items 会处理的定义小句（含元词或枚举动词），
    # 否则「金丹又分初期、中期、后期三个阶段」的小境界数量会被算到整条链上。
    tails = []
    for clause in re.split(r"[，。；]", sent):
        m = TAIL_COUNT_RE.match(clause)
        if m and (re.search(META, clause) or STRONG_ENUM_VERB_RE.search(clause)):
            tails.append(cn2int(m.group(1)))
    # 几个小句各带数量是分段列举（「下境界包括了 A、B 等五层，中境界有 D、E、F 三层」），
    # 没有整条链的总数。
    return tails[0] if len(tails) == 1 else None


def family_subject(sent, end):
    """从定义句里取主语作可比域名。取不到返回空串，由分族逻辑命名为「默认」。"""
    # 「A、B、C、D 这四大境界」：主语就是列表本身，没有可比域的名字
    if "、" in sent[:end]:
        return ""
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
# 免量词的保守通道：元词在前、枚举动词在后，中间可以夹一个方位短语
# （「境界分为 A、B、C」「境界从低到高依次是 A、B、C」）。
# 「包括张三、李四等人都只有筑基修为」动词在前、元词在句尾，不命中。
META_ENUM_RE = re.compile(
    r"(?:境界|修为)\s*(?:(?:从|由)(?:低到高|高到低)\s*)?(?:分为|划分为|分成|分作|依次是|分别是)")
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
        # 无量词时再放行保守通道：元词紧贴分为类动词（境界分为 A、B、C），
        # 仍要过后面的 filter_defs 证据门槛，不会让单次出现的人名串成链。
        if not LEVEL_QTY_RE.search(clause) and not (
                STRONG_ENUM_VERB_RE.search(clause) and LEVEL_QTY_RE.search(sent)) \
                and not META_ENUM_RE.search(clause):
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
                # 「等人」「等四层」从「等」起都是尾巴；「等级」是词，不算
                piece = re.sub(r"等(?!级).*$", "", piece)
                # 去掉「大乘三层」「结丹三个境界」「彼岸这四大境界」这种尾巴，但保「一阶」：
                # 只有前面还有 ≥2 个汉字时才剥，否则会把数词族本身剥成空串。
                m_tail = re.match(
                    rf"^([\u4e00-\u9fa5]{{2,}}?)(?:这)?[一二三四五六七八九十百零〇\d]+"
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
