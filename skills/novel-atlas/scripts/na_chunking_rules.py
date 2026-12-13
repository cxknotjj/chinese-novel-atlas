# 由 scripts/sync_skills.py 从 scripts/novel_atlas/chunking/rules.py 生成，请勿手改。
"""章节标题的规则表、探测打分与切分。

模式库照抄 legado txtTocRule.json（18 条），加自动探测与固定字数兜底。
"""

import re

from ..textnum import cn2int


NUM_CHARS = r"[\d〇零一二两三四五六七八九十百千万壹贰叁肆伍陆柒捌玖拾佰仟廿卅]"
NUM = rf"{NUM_CHARS}+"
NUM_LOOSE = rf"{NUM_CHARS}+?"
BRACKET_L = r"[【〔〖「『〈［\[（(]"
BRACKET_R = r"[】〕〗」〉］\]）)]"
TITLE_MAX = 160            # 超过此长度的行视为正文/水印，不当标题
MAX_GAP_CHARS = 102400     # 两标题间隔超过此值即判规则失效（legado TextFile.kt 同款阈值）


# 目录规则表：照抄 legado txtTocRule.json（18 条）的正则。
# legado 用 Java Pattern，支持 (?<=[　\s]{0,4}) 变长后行断言；Python re 不支持，
# 等价改写成 ^[ 　\t]{0,4} 行首锚定（MULTILINE 下效果相同）。
# 元组：(规则名, 编译后正则, 是否默认启用)。title 取整行命中，卷判定交给正文。
NUM_L = r"[\d〇零一二两三四五六七八九十百千万壹贰叁肆伍陆柒捌玖拾佰仟廿卅]"
# legado 的「序章|楔子|第X章/节/卷...」锚点，含负向断言排除正文词
ANCHOR = (r"(?:序章|序言|卷首语|扉页|楔子|正文(?!完|结)|终章|后记|尾声|番外|"
          rf"第?\s{{0,4}}{NUM_L}+?\s{{0,4}}"
          r"(?:章|节(?!课)|卷|集(?![合和])|部(?![分赛游])|篇(?!张)))")

MODES = [
    # 1 目录(去空白)：后行断言 + 行尾
    ("toc_nospace", re.compile(rf"(?<=[　\s]){ANCHOR}.{{0,30}}$"), True),
    # 2 目录：行首
    ("toc_head", re.compile(rf"^[ 　\t]{{0,4}}{ANCHOR}.{{0,30}}$"), True),
    # 3 目录(匹配简介)
    ("toc_intro",
     re.compile(rf"(?<=[　\s])(?:(?:内容|文章)?简介|文案|前言|序章|楔子|终章|后记|尾声|番外|"
                rf"第?\s{{0,4}}{NUM_L}+?\s{{0,4}}(?:章|节(?!课)|卷|集(?![合和])|"
                rf"部(?![分赛游])|回(?![合来事去])|场(?![和合比电是])|篇(?!张))).{{0,30}}$"), False),
    # 4 目录(古典/轻小说备用)
    ("toc_classic",
     re.compile(rf"^[ 　\t]{{0,4}}(?:序章|楔子|正文(?!完|结)|终章|后记|尾声|番外|"
                rf"第?\s{{0,4}}{NUM_L}+?\s{{0,4}}(?:章|节(?!课)|卷|集(?![合和])|"
                rf"部(?![分赛游])|回(?![合来事去])|场(?![和合比电是])|话|篇(?!张))).{{0,30}}$"), False),
    # 5 数字标题
    ("toc_digits", re.compile(r"(?<=[　\s])\d+\.?[ 　\t]{0,4}$"), False),
    # 6 数字 分隔符 标题名称
    ("toc_num_sep", re.compile(r"^[ 　\t]{0,4}\d{1,5}[：:,.， 、_—\-].{1,30}$"), True),
    # 7 大写数字 分隔符 标题名称
    ("toc_cn_sep",
     re.compile(rf"^[ 　\t]{{0,4}}(?:序章|序言|卷首语|扉页|楔子|正文(?!完|结)|终章|后记|尾声|番外|"
                rf"[〇零一二两三四五六七八九十百千万壹贰叁肆伍陆柒捌玖拾佰仟]{{1,8}})"
                r"[ 、_—\-].{1,30}$"), True),
    # 8 正文 标题/序号
    ("toc_body", re.compile(r"^[ 　\t]{0,4}正文[ 　]{1,4}.{0,20}$"), True),
    # 9 Chapter/Section/Part/Episode 序号 标题
    ("toc_english",
     re.compile(r"^[ 　\t]{0,4}(?:[Cc]hapter|[Ss]ection|[Pp]art|ＰＡＲＴ|[Nn][oO]\.|"
                r"[Ee]pisode|(?:内容|文章)?简介|文案|前言|序章|楔子|正文(?!完|结)|终章|后记|尾声|番外)"
                r"\s{0,4}\d{1,4}.{0,30}$"), True),
    # 10 Chapter(去简介)
    ("toc_english_pure",
     re.compile(r"^[ 　\t]{0,4}(?:[Cc]hapter|[Ss]ection|[Pp]art|ＰＡＲＴ|[Nn][Oo]\.|"
                r"[Ee]pisode)\s{0,4}\d{1,4}.{0,30}$"), False),
    # 11 特殊符号 序号 标题（【第X章】）—— 固定宽度后行断言，Python 支持
    # legado 原版字符集不含圆括号，这里补上（（第X章）在中文网文很常见）
    ("toc_bracket",
     re.compile(rf"(?<=[\s　])[【〔〖「『〈［\[（(](?:第|[Cc]hapter){NUM_L}{{1,10}}"
                r"[章节][】〕〗」〉］\]）)]?.{0,20}$"), True),
    # 12 特殊符号 标题(成对) —— 变长后行断言改写为行首锚定
    ("toc_pair",
     re.compile(r"^[ \t　]{0,4}(?:[\[〈「『〖〔《（【\(].{1,30}[\\)】）》〕〗』」〉\]]?|"
                r"(?:内容|文章)?简介|文案|前言|序章|楔子|正文(?!完|结)|终章|后记|尾声|番外)"
                r"[ 　]{0,4}$"), False),
    # 13 特殊符号 标题(单个) —— 同上改写
    ("toc_star",
     re.compile(r"^[ \t　]{0,4}(?:[☆★✦✧].{1,30}|(?:内容|文章)?简介|文案|前言|序章|楔子|"
                r"正文(?!完|结)|终章|后记|尾声|番外)[ 　]{0,4}$"), True),
    # 14 章/卷 序号 标题
    ("toc_suffix",
     re.compile(rf"^[ \t　]{{0,4}}(?:(?:内容|文章)?简介|文案|前言|序章|序言|卷首语|扉页|楔子|"
                rf"正文(?!完|结)|终章|后记|尾声|番外|[卷章]{NUM_L}{{1,8}})[ 　]{{0,4}}.{{0,30}}$"), True),
    # 15 顶格标题
    ("toc_flat", re.compile(r"^\S.{1,20}$"), False),
    # 16 双标题(前向) —— 变长后行断言改写为行首锚定
    ("toc_double_fwd",
     re.compile(rf"^[ \t　]{{0,4}}第{NUM_L}{{1,8}}章.{{0,30}}$(?=[\s　]{{0,8}}第{NUM_L}{{1,8}}章)"), False),
    # 17 双标题(后向)
    ("toc_double_back", re.compile(rf"^[ \t　]{{0,4}}第{NUM_L}{{1,8}}章.{{0,30}}$"), False),
    # 18 标题 特殊符号 序号
    ("toc_title_num",
     re.compile(rf"^.{{1,20}}[(（][\d〇零一二两三四五六七八九十百千万壹贰叁肆伍陆柒捌玖拾佰仟]{{1,8}}"
                r"[)）][ 　\t]{0,4}$"), True),
]

# 命令行 --mode 与诊断展示用的中文名
MODE_DESC = {
    "toc_nospace": "目录(去空白)", "toc_head": "目录", "toc_intro": "目录(匹配简介)",
    "toc_classic": "目录(古典备用)", "toc_digits": "数字标题",
    "toc_num_sep": "数字 分隔符 标题", "toc_cn_sep": "大写数字 分隔符 标题",
    "toc_body": "正文 标题", "toc_english": "Chapter 序号 标题",
    "toc_english_pure": "Chapter(去简介)", "toc_bracket": "【第X章】标题",
    "toc_pair": "特殊符号 标题(成对)", "toc_star": "特殊符号 标题(单个)",
    "toc_suffix": "章/卷 序号 标题", "toc_flat": "顶格标题",
    "toc_double_fwd": "双标题(前向)", "toc_double_back": "双标题(后向)",
    "toc_title_num": "标题(序号)",
}

# 无章号的结构性标题（楔子、番外、完本感言等），单独处理
SPECIAL = re.compile(
    r"^\s*(?P<title>楔子|引子|序[言章曲]?|卷首语|扉页|番外[^，。]{0,12}|"
    r"后记|尾声|完本感言|大结局|终章)\s*$")

# 出现在标题位置时视为噪音。删掉了原「公告/举报/防盗」等过宽词——
# 它们会误杀真实章标题；legado 只用锚点+负向断言，不靠黑名单。
NOISE = re.compile(
    r"(声明|版权所有|仅供试读|请删除|文学社区|小说网|最新网址|"
    r"本章未完|点击下一页|手机用户请|求月票|求推荐票|求订阅|"
    r"章节错误|字数统计)")


def trim_title(s):
    """剥掉标题尾部水印；legado 假设标题短（.{0,30}），中文网文常带站点水印。"""
    s = s.strip()
    s = re.sub(r"[\s　]*(?:最新网址|请记住|手机阅读|小说网|首发|"
               r"第[一二三四五六七八九十\d]+章未完|字数[:：]?\d+|"
               r"www\.\S+|https?://\S+).*$", "", s)
    return s.strip()


def title_num(line):
    """从标题行里抽原文章号（legado 自己不解析章号，这里只为 source_ch 追溯）。

    legado 把整行当 title、靠位置切正文，章号重编号对它无所谓。
    我们下游要用 source_ch，所以额外抽一次；抽不到返回 None。
    """
    # 优先抽「章/节/回」（真章节号），卷号只是兜底——
    # 「第十卷 新卷 第3章」要先拿到 3 而不是 10。
    for unit in ("章节回", "集篇", "卷部"):
        m = re.search(rf"第?\s*({NUM_L}+?)\s*[{unit}]", line)
        if m:
            return cn2int(m.group(1))
    return None


def hits_for_rule(lines, pat):
    """照抄 legado TextFile.analyze(pattern) 的匹配部分：整行命中即一章。

    legado 用 matcher.group() 当 title（整行），不用捕获组抽标题。
    这里 title 取整行原文，num 用 title_num() 额外抽（供 source_ch）。
    """
    hits = []
    for i, line in enumerate(lines):
        t = trim_title(line)   # 剥尾部站点水印，等价于 legado 的短标题假设
        if not t or len(t) > TITLE_MAX:
            continue
        if NOISE.search(t):
            continue
        # legado 在全文上 finditer，标题前的换行符提供 (?<=[\s　]) 的前导空白；
        # 这里按行处理时人为补一个前导空格，等价于 legado 的全文语义。
        m = pat.search(" " + t)    # legado 用 matcher.find()，非 match
        if not m:
            continue
        # legado 规则 1/2 的「正文(?!完|结)」锚点会误命中「正文内容0。」这类
        # 正文行：以句末标点收尾且不含真章节锚点的，不是标题。
        if t.endswith(("。", "！", "？", "；", "…")) and not re.search(
                rf"第?\s*{NUM_L}+?\s*[章节回卷部集篇]", t):
            continue
        title = m.group().strip()  # legado: matcher.group() 整行
        hits.append({
            "line": i,
            "num": title_num(title),
            "title": title,
            "vol": None,
            "volname": None,
        })
    return hits


def gap_ok(hits, lines):
    """照抄 legado 的章长校验：两标题间隔 > MAX_GAP_CHARS 即规则不合格，
    触发 nextTocRule() 换下一条规则重试。

    另加 legado 隐含假设的显式下限：真章之间必须有正文。legado 规则 1/2
    的「正文(?!完|结)」锚点会把正文行自身当标题（如「正文内容0。」），
    此时相邻命中只隔 1 行、没有正文——必须判该规则不合格。
    """
    gaps = []
    for a, b in zip(hits, hits[1:]):
        gap = sum(len(ln) for ln in lines[a["line"] + 1:b["line"]])
        if gap > MAX_GAP_CHARS:
            return False
        gaps.append(gap)
    if gaps and sum(gaps) / len(gaps) < 50:   # 平均每章不足 50 字 → 误匹配
        return False
    return True


def choose_rule(lines, forced=None):
    """照抄 legado getTocRules + getTocRule + nextTocRule：
    统计每条规则命中数，取命中最多的一条；章长校验不过就换下一条。

    返回 (name, desc, hits, diag)。全部不合格返回 (None, ..., [], diag)。
    """
    diag = []
    candidates = []
    for name, pat, enabled in MODES:
        if forced and name != forced:
            continue
        if not forced and not enabled:
            continue
        hits = hits_for_rule(lines, pat)
        n = len(hits)
        d = {"mode": name, "desc": MODE_DESC.get(name, name),
             "hits": n, "score": n}
        diag.append(d)
        if n >= 3:                 # legado: cs > 1 才纳入候选
            candidates.append((n, name, pat, hits, d))
    # legado getTocRules：命中数降序（多的排前）
    candidates.sort(key=lambda x: -x[0])
    if forced:
        # 强制模式不做章长校验（用户明确指定，信任其判断）
        for n, name, pat, hits, d in candidates:
            return name, d["desc"], hits, diag
        return forced, MODE_DESC.get(forced, forced), [], diag
    # legado analyze()：逐条试，章长不合格换下一条
    for n, name, pat, hits, d in candidates:
        if gap_ok(hits, lines):
            return name, d["desc"], hits, diag
    return None, "", [], diag


def mark_volumes(hits, lines):
    """照抄 legado isVolume：两个标题之间没有正文 → 前一个是卷标题。

    legado: isVolume = chapterContent.substringAfter(lastChapter.title).isBlank()
    legado 把卷标题保留为 isVolume=true 的目录节点（start==end，无正文）。
    这里把卷标题的 volname 传给紧随其后的真章，再从 hits 移除——避免它
    变成 0 字段的章被 --min-chars 丢掉、又占掉一个 ch 号。
    """
    out, pending_vol = [], None
    for idx, h in enumerate(hits):
        nxt_line = hits[idx + 1]["line"] if idx + 1 < len(hits) else len(lines)
        between = [ln.strip() for ln in lines[h["line"] + 1:nxt_line] if ln.strip()]
        if not between:
            # 这是卷标题（legado isVolume=true）：记下卷名，不立为章
            pending_vol = h["title"]
            continue
        if pending_vol:
            h["volname"] = pending_vol
            pending_vol = None
        out.append(h)
    return out


def detect(lines):
    """兼容旧调用方：返回 (best, diag)，best=(score, name, desc, hits, d)。"""
    name, desc, hits, diag = choose_rule(lines)
    if not hits:
        return None, diag
    hits = mark_volumes(hits, lines)
    if not hits:
        return None, diag
    d = {"hits": len(hits), "inc_rate": "-", "avg_lines": "-",
         "max_num": max((h["num"] or 0) for h in hits) or 0,
         "mode": name, "desc": desc, "score": len(hits)}
    return (len(hits), name, desc, hits, d), diag


def merge_special(hits, lines):
    """照 legado 思路：楔子/番外等无编号标题由 18 条规则里的
    toc_head / toc_star 直接命中（整行作标题），不需要单独补号逻辑。
    这里只做兼容：把命中行去重、按行序排好返回；absorbed 恒为空。
    """
    seen, out = set(), []
    for h in sorted(hits, key=lambda x: x["line"]):
        if h["line"] in seen:
            continue
        seen.add(h["line"])
        out.append(h)
    return out, []


def parse_range(value):
    """解析 --range ch1-ch50 / 1-50 / ch50- / -ch50。"""
    s = value.strip().lower().replace(" ", "")
    m = re.fullmatch(r"(?:ch)?(\d+)?-(?:ch)?(\d+)?", s)
    if not m or (not m.group(1) and not m.group(2)):
        raise SystemExit(f"--range 格式错误：{value}（示例：ch1-ch50、ch50-、-ch50）")
    start = int(m.group(1)) if m.group(1) else 1
    end = int(m.group(2)) if m.group(2) else 10 ** 9
    if end < start:
        raise SystemExit(f"--range 起止章号颠倒：{value}")
    return start, end


def fallback_split(lines, target_chars=3000):
    """识别不到章节时的兜底：按累计字数切。"""
    chunks, buf, count = [], [], 0
    for line in lines:
        buf.append(line)
        count += len(line)
        if count >= target_chars:
            chunks.append(buf)
            buf, count = [], 0
    if buf:
        chunks.append(buf)
    out = []
    for idx, c in enumerate(chunks, 1):
        out.append({"line": -1, "num": idx, "title": f"第 {idx} 段",
                    "vol": None, "volname": None, "_body": "\n".join(c)})
    return out


def identify(lines, forced=""):
    """选规则并合并楔子/番外。返回 (name, desc, hits, diag, used_fallback, absorbed)。"""
    if forced:
        hit = [m for m in MODES if m[0] == forced]
        if not hit:
            raise SystemExit(f"未知模式 {forced}，可选：{[m[0] for m in MODES]}")
        name, desc, hits, diag = choose_rule(lines, forced=forced)
        hits = mark_volumes(hits, lines)
    else:
        best, diag = detect(lines)
        if best:
            _, name, desc, hits, _ = best
        else:
            name, desc, hits = "fallback", "固定字数兜底", []

    # 合并楔子/番外。不再做「章号递增过滤」——那会把卷间重新编号的真章
    # 静默清掉（legado 从不校验章号递增）。误匹配交给 detect 的章长校验。
    absorbed = []
    if hits:
        hits, absorbed = merge_special(hits, lines)
    return name, desc, hits, diag, not hits, absorbed
