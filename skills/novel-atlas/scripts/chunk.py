#!/usr/bin/env python3
# 由 scripts/sync_skills.py 从 scripts/chunk.py 生成，请勿手改。
"""chunk.py — 把整本小说切成章节文件。支持 .txt / .md / .epub。

设计原则：**不假设任何一本书的格式**。

网文 txt 的章节标题千奇百怪，硬编码一种正则必然失效。这里用「模式库 + 自动探测 + 兜底」：

1. 内置 7 种常见模式，逐一对全文扫描
2. 按「命中数 / 章号递增率 / 章长合理性」给每种模式打分
3. 选分最高的模式切分
4. 全都不合格时，按固定字数切（并明确告知）

编码自动探测（utf-8 / gb18030 / gbk / big5 / utf-16），epub 按 OPF spine 顺序读正文。

用法：
    python "<SKILL_DIR>/scripts/chunk.py" --book "output/我的书" --src "<文件路径>"
    python "<SKILL_DIR>/scripts/chunk.py" --book "output/我的书" --src "<文件路径>" --limit 100
    python "<SKILL_DIR>/scripts/chunk.py" --book "output/我的书" --src "<文件路径>" --range ch1-ch50
    python "<SKILL_DIR>/scripts/chunk.py" --book "output/我的书" --src "我的书.epub"
"""

import argparse
import json
import re
import sys
import zipfile
from html import unescape
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _bootstrap  # noqa: E402,F401  (支持扁平模块分发形态)
from novel_atlas.book import add_book, add_json, emit_json, write_meta  # noqa: E402

ENCODINGS = ["utf-8-sig", "utf-8", "gb18030", "gbk", "big5", "utf-16"]
# 高频汉字：用来给「同一串字节按不同编码解出来」的候选打分。
# Big5 文本按 GB18030 解也能过，但会解成生僻字，高频字命中率明显低于正确编码。
COMMON_CHARS = set(
    "的一是不了人我在有他这为之大来以个中上们到说国和地也子时道出而要于就下得可你年生"
    "自会那后能对着事其里所去行过家十用发天如然作方成者多日都三小军二无同么经法当起与"
    "好看学进种将还分此心前面又定见只主没公从而第章回卷他说走想知见叫坐起身手头眼睛"
)
# 章号字符集：中文小写 / 大写 / 廿卅 / 阿拉伯数字。正则与 cn2int 共用一份。
NUM_CHARS = r"[\d〇零一二两三四五六七八九十百千万壹贰叁肆伍陆柒捌玖拾佰仟廿卅]"
NUM = rf"{NUM_CHARS}+"
NUM_LOOSE = rf"{NUM_CHARS}+?"
BRACKET_L = r"[【〔〖「『〈［\[（(]"
BRACKET_R = r"[】〕〗」〉］\]）)]"
TITLE_MAX = 160            # 超过此长度的行视为正文/水印，不当标题
MAX_GAP_CHARS = 102400     # 两标题间隔超过此值即判规则失效（legado TextFile.kt 同款阈值）

# markdown 标题的 # 会挡住「第X章」的锚点匹配，切行时先剥掉前缀。
# 只动行首的 # 号，正文里的井号不动。
MD_HEAD = re.compile(r"^\s{0,3}#{1,6}[ \t]*")

# epub 里按块级标签断行，其余标签直接删；不引入 HTML 解析依赖
BLOCK_TAG = re.compile(r"</?(?:p|div|br|h[1-6]|li|tr|section|article|blockquote)\b[^>]*>",
                       re.I)
DROP_BLOCK = re.compile(r"<(script|style)\b[^>]*>.*?</\1>", re.I | re.S)
ANY_TAG = re.compile(r"<[^>]+>")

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

CN_DIGITS = {"零": 0, "〇": 0, "一": 1, "二": 2, "两": 2, "三": 3, "四": 4,
             "五": 5, "六": 6, "七": 7, "八": 8, "九": 9,
             "壹": 1, "贰": 2, "叁": 3, "肆": 4, "伍": 5,
             "陆": 6, "柒": 7, "捌": 8, "玖": 9}
CN_UNITS = {"十": 10, "百": 100, "千": 1000, "万": 10000,
            "拾": 10, "佰": 100, "仟": 1000, "萬": 10000, "廿": 20, "卅": 30}


def cn2int(s):
    """'一千二百三十四' → 1234；'12' → 12；'廿1' → 21。

    中文单位与阿拉伯数字混写（「十2章」「廿3回」）在网文里很常见，
    先把阿拉伯数字段映射成单个汉字再走统一解析，避免整串返回 None。
    """
    s = s.strip()
    if not s:
        return None
    if s.isdigit():
        return int(s)
    DIGIT_TO_CN = dict(zip("0123456789", "零一二三四五六七八九"))
    s = re.sub(r"\d", lambda m: DIGIT_TO_CN[m.group()], s)
    total = section = digit = 0
    for ch in s:
        if ch in CN_DIGITS:
            digit = CN_DIGITS[ch]
        elif ch in CN_UNITS:
            unit = CN_UNITS[ch]
            if unit == 10000:
                total += (section + digit) * unit
                section = digit = 0
            else:
                section += (digit if digit else 1) * unit
                digit = 0
        else:
            return None
    return total + section + digit


def epub_order(zf):
    """按 OPF 的 spine 顺序返回正文文件；解析不出来就返回 None 由调用方兜底。

    必须用 spine 而不是文件名排序：epub 内部文件常叫 c01.xhtml / c02.xhtml，
    但也有 split_000.html 这种，按名字排会把章节顺序打乱。
    """
    opfs = [n for n in zf.namelist() if n.lower().endswith(".opf")]
    if not opfs:
        return None
    base = Path(opfs[0]).parent.as_posix()
    try:
        opf = zf.read(opfs[0]).decode("utf-8", "replace")
    except Exception:                       # noqa: BLE001
        return None
    items = dict(re.findall(
        r'<item\b[^>]*\bid=["\']([^"\']+)["\'][^>]*\bhref=["\']([^"\']+)["\']', opf))
    if not items:
        items = {m.group(2): m.group(2) for m in
                 re.finditer(r'<item\b[^>]*\bhref=["\']([^"\']+)["\']', opf)}
    refs = re.findall(r'<itemref\b[^>]*\bidref=["\']([^"\']+)["\']', opf)
    names = set(zf.namelist())
    out = []
    for rid in refs:
        href = items.get(rid)
        if not href:
            continue
        full = href if base in ("", ".") else f"{base}/{href}"
        if full in names:
            out.append(full)
    return out or None


def read_epub(path):
    """把 epub 的正文按 spine 顺序拼成纯文本。"""
    p = Path(path)
    try:
        zf = zipfile.ZipFile(p)
    except zipfile.BadZipFile:
        raise SystemExit(
            f"{p.name} 不是有效的 epub（zip 解压失败）。"
            "若是加密 epub，请先解密，或用 Calibre 转成 txt。")

    if any(n.lower() == "meta-inf/encryption.xml" for n in zf.namelist()):
        raise SystemExit(f"{p.name} 带 DRM 加密，读不了。请先解密，或用 Calibre 转 txt。")

    order = epub_order(zf) or sorted(
        n for n in zf.namelist() if n.lower().endswith((".xhtml", ".html", ".htm")))
    parts = []
    for name in order:
        raw = zf.read(name).decode("utf-8", "replace")
        # <head><title>第1章 …</title></head> 会被当成正文的一行，抢走 <h1> 的真标题，
        # 导致 chunk-meta 的 title 全为空；整块丢掉 head 再抽正文。
        raw = re.sub(r"<head\b[^>]*>.*?</head>", " ", raw, flags=re.I | re.S)
        body = DROP_BLOCK.sub(" ", raw)
        body = BLOCK_TAG.sub("\n", body)      # 块级标签换成换行，保住段落边界
        body = ANY_TAG.sub("", body)          # 其余标签直接删
        body = unescape(body)
        body = "\n".join(ln.strip() for ln in body.splitlines())
        if body.strip():
            parts.append(body)
    if not parts:
        raise SystemExit(f"{p.name} 里没找到正文（xhtml/html 全为空）")
    return "\n\n".join(parts), "epub"


def read_text(path):
    if Path(path).suffix.lower() == ".epub":
        return read_epub(path)
    raw = Path(path).read_bytes()
    # 先走 UTF-8 快路径：合法 UTF-8（含纯英文/纯 ASCII）直接采用，
    # 避免纯英文被 utf-16 解成一串“看起来像汉字”的字节。
    for enc in ("utf-8-sig", "utf-8"):
        try:
            text = raw.decode(enc)
        except (UnicodeDecodeError, LookupError):
            continue
        sample = text[:8000]
        if not sample or "\x00" in sample:
            continue
        printable = sum(1 for c in sample if c.isprintable() or c in "\n\r\t") / len(sample)
        if printable >= 0.95:
            return text, enc
    best = None
    for enc in ENCODINGS:
        try:
            text = raw.decode(enc)
        except (UnicodeDecodeError, LookupError):
            continue
        sample = text[:8000]
        if not sample:
            continue
        # 用高频汉字命中率给候选打分：GB18030 能把 Big5 字节解成生僻字，
        # 但「的一是不了」这类常用字的命中率会明显低于正确编码。
        score = sum(1 for c in sample if c in COMMON_CHARS) / len(sample)
        if best is None or score > best[0]:
            best = (score, text, enc)
    if best:
        return best[1], best[2]
    raise SystemExit("无法识别文件编码")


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


def build_parser() -> argparse.ArgumentParser:
    """只建 parser，不解析参数；供 MCP / JSON Schema 反射使用。"""
    ap = argparse.ArgumentParser(description="把整本小说切成章节文件（写入书目录）")
    add_book(ap, "书目录（不存在会自动创建）")
    ap.add_argument("--src", required=True, help="原文文件（.txt / .md / .epub）")
    ap.add_argument("--limit", type=int, default=0,
                    help="只保留前 N 章（--range ch1-chN 的简写，两者不能同时用）")
    ap.add_argument("--range", dest="chapter_range", default="",
                    help="只保留指定章段，如 ch1-ch50 / ch50- / -ch50")
    ap.add_argument("--min-chars", type=int, default=300,
                    help="少于这么多字的章直接丢弃（默认 300；短篇/样章用 0）")
    ap.add_argument("--mode", default="", help="强制指定模式名，跳过自动探测")
    ap.add_argument("--quiet", action="store_true", help="不打印逐章明细，只留最终统计")
    add_json(ap)
    return ap


def main():
    ap = build_parser()
    args = ap.parse_args()

    text, enc = read_text(args.src)
    lines = [MD_HEAD.sub("", ln)
             for ln in text.replace("\r\n", "\n").replace("\r", "\n").split("\n")]

    if args.mode:
        hit = [m for m in MODES if m[0] == args.mode]
        if not hit:
            raise SystemExit(f"未知模式 {args.mode}，可选：{[m[0] for m in MODES]}")
        name, desc, hits, diag = choose_rule(lines, forced=args.mode)
        hits = mark_volumes(hits, lines)
    else:
        best, diag = detect(lines)
        if best:
            _, name, desc, hits, _ = best
        else:
            name, desc, hits = "fallback", "固定字数兜底", []

    # 合并楔子/番外。不再做「章号递增过滤」——那会把卷间重新编号的真章
    # 静默清掉（legado 从不校验章号递增）。误匹配交给 detect 的章长校验。
    absorbed_specials = []
    if hits:
        hits, absorbed_specials = merge_special(hits, lines)

    # 输出编号用**顺序号**（legado 的 index）：按行位置从 1 连续编号。
    # 原文章号保存到 source_ch，供追溯「这章原文写的是第几章」。
    # 顺序号与原文号在大多数书里一致；只在重号/缺号的书里才分叉。
    used_fallback = False
    if not hits:
        used_fallback = True
        chunks = fallback_split(lines)
        renumbered = []
    else:
        chunks = []
        renumbered = []
        for idx, h in enumerate(hits):
            source_ch = h["num"]
            ch = idx + 1
            if source_ch != ch:
                renumbered.append({"ch": ch, "source_ch": source_ch,
                                   "title": h["title"]})
            h["source_ch"] = source_ch
            h["num"] = ch
            chunks.append(h)
        for idx, h in enumerate(chunks):
            h["start"] = h["line"] + 1
            h["end"] = chunks[idx + 1]["line"] if idx + 1 < len(chunks) else len(lines)
            h["_body"] = "\n".join(lines[h["start"]:h["end"]]).strip()

    # 前言：第一个章节标题之前的内容（简介、序、盗版声明）
    front = ""
    if hits and hits[0]["line"] > 0:
        front = "\n".join(lines[:hits[0]["line"]]).strip()

    total_found = len(chunks)   # 全书识别到的章数（limit 之前）

    if args.chapter_range and args.limit:
        raise SystemExit("--range 与 --limit 不能同时使用")
    if args.chapter_range:
        start, end = parse_range(args.chapter_range)
        chunks = [c for c in chunks if start <= c["num"] <= end]
    elif args.limit:
        chunks = [c for c in chunks if c["num"] <= args.limit]

    # 书目录不存在就建（chunk 是整条链路的起点）：--book output/某书
    work_dir = Path(args.book).expanduser()
    if work_dir.exists() and not work_dir.is_dir():
        raise SystemExit(f"--book 要传书目录，不是文件：{work_dir}\n"
                         f"  正确写法：--book {work_dir.parent}")
    work_dir.mkdir(parents=True, exist_ok=True)
    work_dir = work_dir.resolve()
    ch_dir = work_dir / "chapters"
    ch_dir.mkdir(parents=True, exist_ok=True)
    for old in ch_dir.glob("ch-*.txt"):
        old.unlink()

    records, total, skipped = [], 0, 0
    dropped = []          # 被 --min-chars 丢掉的章：只计数不够，要能指出是哪几章
    for c in chunks:
        body = re.sub(r"\n{3,}", "\n\n", c.get("_body", "")).strip()
        chars = len(re.sub(r"\s", "", body))
        if chars < args.min_chars:
            skipped += 1
            dropped.append({"ch": c["num"], "title": c["title"], "words": chars})
            continue
        name_f = f"ch-{c['num']:04d}.txt"
        (ch_dir / name_f).write_text(body, encoding="utf-8")
        records.append({
            "ch": c["num"], "vol": c.get("vol"), "vol_name": c.get("volname"),
            "title": c["title"], "file": name_f, "words": chars,
            "source_ch": c.get("source_ch"),
        })
        total += chars

    if front:
        (work_dir / "front-matter.txt").write_text(front, encoding="utf-8")

    meta = {
        "source": Path(args.src).name,
        "encoding": enc,
        "detected_mode": name,
        "detected_desc": desc,
        "used_fallback": used_fallback,
        "candidates": diag,
        "chapters_found": total_found,
        "chapters_written": len(records),
        "chapters_skipped": skipped,
        "skipped_chapters": dropped,
        "absorbed_specials": absorbed_specials,
        "renumbered_chapters": renumbered,
        "total_chars": total,
        "volume_count": len({r["vol"] for r in records if r["vol"]}),
        "has_front_matter": bool(front),
        "chapters": records,
    }
    (work_dir / "chunk-meta.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    # 顺带把书身份落个初值：merge 会在此基础上补齐并写回，之后重跑不必再传标注参数。
    write_meta(work_dir, {"source_file": meta["source"]})

    if args.json:
        warns = []
        if not records:
            warns = [f"没有写出任何章节：切出 {len(chunks)} 块，全部短于 --min-chars {args.min_chars}",
                     "短篇/样书加 --min-chars 0 重跑；否则先确认章节标题被识别（可用 --mode 强制模式）"]
        elif dropped:
            warns = [f"{skipped} 章短于 --min-chars {args.min_chars}，未写入 chapters/、"
                     f"也不会进入抽取（章号见 skipped_chapters）；原文确有短章就加 --min-chars 0 重跑"]
        emit_json("chunk", work_dir, 0,
                  status="needs_attention" if not records else None,
                  source=meta["source"], encoding=enc,
                  mode=name, mode_desc=desc, used_fallback=used_fallback,
                  chapters_found=total_found, chapters_written=len(records),
                  chapters_skipped=skipped, skipped_chapters=dropped,
                  absorbed_specials=absorbed_specials or None, total_chars=total,
                  volume_count=meta["volume_count"], has_front_matter=bool(front),
                  renumbered_chapters=renumbered or None,
                  chapters=records,
                  warnings=warns or None)
        return 0

    if args.quiet:
        print(f"{name}\t{len(records)}\t{total}")
        if not records:
            print(f"⚠ 没有写出任何章节：{len(chunks)} 块全部短于 --min-chars {args.min_chars}，"
                  "短篇/样书加 --min-chars 0 重跑", file=sys.stderr)
        elif dropped:
            print(f"⚠ {skipped} 章短于 --min-chars {args.min_chars} 未写入，"
                  f"章号见 chunk-meta.json 的 skipped_chapters", file=sys.stderr)
        return

    print(f"编码        {enc}")
    print(f"采用模式    {name}（{desc}）" + ("  ⚠ 兜底切分" if used_fallback else ""))
    if not args.mode:
        print("候选诊断")
        for d in sorted(diag, key=lambda x: str(x.get("score")), reverse=True)[:4]:
            mark = " ←" if d["mode"] == name else ""
            print(f"  {d['mode']:<14} 命中 {d['hits']:>5}  "
                  f"递增率 {d.get('inc_rate', '-'):<6}  得分 {d.get('score', '-')}{mark}")
    print(f"写出章节    {len(records)}（跳过 {skipped} 个过短章）")
    if absorbed_specials:
        shown = "、".join(absorbed_specials[:6]) + ("…" if len(absorbed_specials) > 6 else "")
        print(f"特殊标题    {shown}（{len(absorbed_specials)} 个没占到空章号，"
              "正文已并入相邻章节/前言，未挤掉任何真章）")
    print(f"总字数      {total:,}")
    if records:
        ws = [r["words"] for r in records]
        print(f"章字数      {min(ws)} ~ {max(ws)}，平均 {total // len(records)}")
        print(f"首章        {records[0]['vol_name'] or ''} {records[0]['title']}".strip())
        print(f"末章        {records[-1]['vol_name'] or ''} {records[-1]['title']}".strip())
    if front:
        print(f"前言        front-matter.txt（{len(re.sub(chr(92) + 's', '', front))} 字）")
    print(f"输出        {ch_dir}")
    if dropped and records:
        print()
        print(f"⚠ {skipped} 章不足 --min-chars {args.min_chars} 字，未写入 chapters/：")
        for d in dropped[:8]:
            print(f"    ch{d['ch']:<4} {d['words']:>4} 字  {d['title'][:32]}")
        if len(dropped) > 8:
            print(f"    …另有 {len(dropped) - 8} 章，完整清单见 chunk-meta.json")
        print(f"  这些章不会进入抽取，后续章节覆盖率按 {len(records)}/{total_found} 算。")
        print("  原文确有短章（一段话成章、卷末短章）就加 --min-chars 0 重跑。")
    if not records and chunks:
        print()
        print(f"⚠ 没有写出任何章节：切出 {len(chunks)} 块，全部短于 --min-chars {args.min_chars}")
        print("  短篇/样书加 --min-chars 0 重跑；否则先确认章节标题被识别（可用 --mode 强制模式）")


if __name__ == "__main__":
    main()
