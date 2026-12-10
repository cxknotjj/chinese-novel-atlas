#!/usr/bin/env python3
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

# 每种模式都必须有 num（章号）和 title（标题）两个命名组；vol/volname 可选。
# 规则库参照 legado txtTocRule：宽字符集、括号包裹、负向断言防误匹配。
# 与 legado 的差别：保留 num 组——下游的章文件命名、--range、证据坐标都依赖章号。
# 元组第 4 项是「该规则命中行是否可能是卷标题」的提示，供判定卷归属。
MODES = [
    # 第X卷 卷名 第Y章 章名 —— 卷章同行（部分书）
    ("vol_chapter",
     re.compile(rf"^\s*第(?P<vol>{NUM_LOOSE})[卷部]\s*(?P<volname>.+?)[\s\u3000]+"
                rf"第(?P<num>{NUM_LOOSE})[章回]\s*[：:·]?\s*(?P<title>.*)$"),
     "第X卷 卷名 第Y章 章名"),

    # 【第X章】标题 / 〈第X章〉 / [第X章] / （第X章）—— legado「特殊符号 序号 标题」
    ("bracket_chapter",
     re.compile(rf"^\s*{BRACKET_L}\s*第?(?P<num>{NUM_LOOSE})\s*[章回节集卷部篇]"
                rf"{BRACKET_R}\s*[：:]?\s*(?P<title>.*)$"),
     "【第X章】标题"),

    # 第X章 章名 —— 最通用；「第」可选，兼容「第一章」「一章 标题」
    ("chapter_zh",
     re.compile(rf"^\s*第?(?P<num>{NUM_LOOSE})[章回]\s*[：:·]?\s*(?P<title>.*)$"),
     "第X章 章名"),

    # 第X节 / 第X集 / 第X篇 —— 必须带「第」，负向断言排除「节课」「集合」等正文
    # 原版允许省略「第」且含「场/幕」，会把「一场激斗」「第二场便由…」当标题
    ("section_zh",
     re.compile(rf"^\s*第(?P<num>{NUM_LOOSE})(?:节(?!课)|集(?![合和])|篇(?!张))"
                rf"\s*[：:]?\s*(?P<title>.*)$"),
     "第X节 标题"),

    # 卷一 / 卷1 / （第一卷）
    ("volume_only",
     re.compile(rf"^\s*[（(]?第?(?P<num>{NUM_LOOSE})[卷部][）)]?\s*[：:]?\s*(?P<title>.*)$"),
     "第X卷 卷名"),

    # 一、标题
    ("cn_numbered",
     re.compile(rf"^\s*(?P<num>{NUM_CHARS}+)[、．.]\s*(?P<title>\S.*)$"),
     "一、标题"),

    # 1. 标题 / 001 标题 / 1、标题 —— legado「数字 分隔符 标题名称」，分隔符更全
    ("numbered",
     re.compile(r"^\s*(?P<num>\d{1,5})\s*[\.．、：:]\s*(?P<title>\S.*)$"),
     "1. 标题"),

    # CHAPTER 1 / Chapter 1: Title
    ("english",
     re.compile(r"^\s*(?:CHAPTER|Chapter|chapter)\s+(?P<num>\d{1,4})\s*[：:.、]?\s*(?P<title>.*)$"),
     "CHAPTER 1"),

    # 章X / 卷X（倒装序）—— legado「章/卷 序号 标题」
    ("cn_suffix",
     re.compile(rf"^\s*[章卷](?P<num>{NUM_LOOSE})\s*[：:]?\s*(?P<title>.*)$"),
     "章X 标题"),
]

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
    """剥掉标题尾部的站点水印/字数标注，避免整行被误判为正文而丢弃。

    legado 用 `.{0,30}$` 限制标题长度；这里改成先清理再判长，兼容更长的真标题。
    """
    s = s.strip()
    s = re.sub(r"[\s　]*(?:最新网址|请记住|手机阅读|小说网|首发|"
               r"第[一二三四五六七八九十\d]+章未完|字数[:：]?\d+).*$", "", s)
    return s.strip()


def scan_mode(lines, pat):
    """返回该模式的命中列表。title 是标题文字，num 是原文章号（可为 None）。"""
    hits = []
    for i, line in enumerate(lines):
        t = trim_title(line)
        if not t or len(t) > TITLE_MAX:
            continue
        if NOISE.search(t):
            continue
        m = pat.match(t)
        if not m:
            continue
        gd = m.groupdict()
        num = cn2int(gd.get("num") or "")
        if num is None:
            continue
        title = (gd.get("title") or "").strip()
        # 正文里的「第二场便由方源下场。」这种完整句子不是标题：
        # 长标题以句末标点收尾就当作正文噪音丢掉。短标题（「古月方源！」）
        # 保留——网文里这种情绪化短章名很常见。
        if len(title) > 15 and title.endswith(("。", "！", "？", "；", "…")):
            continue
        hits.append({
            "line": i,
            "num": num,
            "title": title,
            "vol": cn2int(gd["vol"]) if gd.get("vol") else None,
            "volname": (gd.get("volname") or "").strip() or None,
        })
    return hits


def score(hits):
    """给一个模式的命中打分。返回 (score, 诊断字典)。

    与旧版的关键差别：章号递增率只作为**加分项**，不再是否决项。
    legado 从不校验章号递增——卷间重编号在长篇里太常见，拿它当硬门槛
    会误杀真章。真正的模式合理性由下面的「章长校验」兜底。
    """
    n = len(hits)
    if n < 3:
        return 0, {"hits": n, "reason": "命中太少"}

    nums = [h["num"] for h in hits]
    inc = sum(1 for a, b in zip(nums, nums[1:]) if b == a + 1)
    inc_rate = inc / max(len(nums) - 1, 1)

    spans = [b["line"] - a["line"] for a, b in zip(hits, hits[1:])]
    avg_lines = sum(spans) / len(spans) if spans else 0

    s = n
    if inc_rate > 0.85:
        s *= 1.6
    elif inc_rate > 0.6:
        s *= 1.1
    # 不再对低递增率乘 0.4 —— 那会误杀卷间重编号的书
    if spans and avg_lines < 2:
        s *= 0.5            # 标题挤在一起仍是误匹配的强信号

    return s, {
        "hits": n,
        "inc_rate": round(inc_rate, 3),
        "avg_lines": round(avg_lines, 1),
        "max_num": max(nums),
    }


def rank_modes(lines):
    """仿 legado getTocRules：按命中打分排序，返回全部候选供逐个试切。"""
    ranked = []
    for name, pat, desc in MODES:
        hits = scan_mode(lines, pat)
        s, d = score(hits)
        d.update({"mode": name, "desc": desc, "score": round(s, 1)})
        ranked.append((s, name, desc, hits, d))
    ranked.sort(key=lambda x: -x[0])
    return ranked


def gap_ok(hits, lines):
    """章长校验：任意两标题间隔不超过 MAX_GAP_CHARS。

    对应 legado analyze() 里 `curOffset + chapterLength - lastStart > 102400`
    就换下一条规则重试的判断。没有它，误匹配（比如把正文里的「第一节」
    当标题）会切出超长章。
    """
    for a, b in zip(hits, hits[1:]):
        gap = sum(len(ln) for ln in lines[a["line"] + 1:b["line"]])
        if gap > MAX_GAP_CHARS:
            return False
    return True


def detect(lines):
    """遍历所有模式，返回最优结果与全部候选诊断。

    命中数投票排序 + 章长校验选出主规则（legado 原式）；对混合格式书，
    再用次规则补主规则没覆盖的标题行，三道闸防正文误匹配。

    兼容旧调用方：仍返回 (best, diag)。
    """
    ranked = rank_modes(lines)
    diag = [r[4] for r in ranked]
    if not ranked or ranked[0][0] <= 0:
        return None, diag

    # 主规则：命中数投票 + 章长校验，取第一个合格的（legado 原式）
    primary = None
    for s, name, desc, hits, d in ranked:
        if s > 0 and gap_ok(hits, lines):
            primary = (s, name, desc, hits, d)
            break
    if primary is None:
        return None, diag

    top_score, name, desc, main_hits, main_d = primary
    main_lines = {h["line"] for h in main_hits}
    main_nums = {h["num"] for h in main_hits}

    # 补充：混合格式书（前段「第X章」、后段「第X卷 第X章」单规则只cover一半）
    # 用次规则补主规则没覆盖的行。防误匹配三道闸：
    #   1) 行必须是标题形态（短、不以句号结尾）——正文残句全被挡掉；
    #   2) 章号是主序列里没出现过的号（补空档，不重复）；
    #   3) 合并后整体通过章长校验。
    merged = list(main_hits)
    used_modes = [name]
    # 只有「章级」规则能做补充；卷级规则解析出的 num 是卷号不是章号，
    # 补进来会产生「新卷 第3章 后卷3」这种把卷名当标题的垃圾章。
    CHAPTER_MODES = {"vol_chapter", "bracket_chapter", "chapter_zh",
                     "section_zh", "cn_numbered", "numbered", "english", "cn_suffix"}
    for s, sub_name, sub_desc, sub_hits, sub_d in ranked:
        if sub_name == name or sub_name not in CHAPTER_MODES:
            continue
        if s <= 0 or s < top_score * 0.3:
            continue
        extras = []
        for h in sub_hits:
            line = lines[h["line"]].strip()
            # 章号可以重复（卷间重新编号），只按行号去重
            if h["line"] in main_lines:
                continue
            if len(line) > 70 or line.endswith(("。", "！", "？", "；")):
                continue
            if not re.match(r"^\s*[【〔〖「『〈［\[（(]?\s*(?:第)?[\d〇零一二两三四五六七八九十百千万壹贰叁肆伍陆柒捌玖拾佰仟廿卅]", line):
                continue
            extras.append(h)
        if not extras:
            continue
        trial = sorted(merged + extras, key=lambda x: x["line"])
        if not gap_ok(trial, lines):
            continue
        merged = trial
        main_lines.update(h["line"] for h in extras)
        main_nums.update(h["num"] for h in extras)
        used_modes.append(sub_name)

    merged.sort(key=lambda x: x["line"])
    if len(used_modes) == 1:
        return primary, diag
    label = "+".join(used_modes[:3]) + ("…" if len(used_modes) > 3 else "")
    best_diag = {"hits": len(merged), "inc_rate": "-", "avg_lines": "-",
                 "max_num": max(h["num"] for h in merged),
                 "mode": label, "desc": "多规则合并", "score": top_score}
    return (top_score, label, "多规则合并", merged, best_diag), diag


def merge_special(hits, lines):
    """把楔子/番外这类无编号标题并进章节序列。

    这里的 num 是**原文章号**（存进 meta 的 source_ch），不是输出的顺序号。
    无编号标题只有落在真章之间的**原文空号**上才立为独立章节（首章之前
    的占 1..首章-1，末章之后的从 max+1 顺延）；占不到空号就不立条——正文
    随行号自然并入前一章（首章之前的进前言），绝不挤掉真章。

    旧实现按「前一个编号+1」硬补号：楔子会顶掉第 1 章、第 X 章之间的番外
    会顶掉第 X 章，真章在随后的递增过滤里被静默丢弃。

    返回 (hits, absorbed)：absorbed 是没占到空号、并入相邻正文的标题。
    """
    specials = []
    for i, line in enumerate(lines):
        t = line.strip()
        if not t or len(t) > 20:
            continue
        m = SPECIAL.match(t)
        if m and not any(h["line"] == i for h in hits):
            specials.append({"line": i, "num": None,
                             "title": m.group("title"), "vol": None, "volname": None})
    if not specials:
        return hits, []

    merged = sorted(hits + specials, key=lambda x: x["line"])
    out, absorbed = [], []
    prev_real = 0                       # 上一个真章号；0 表示还没遇到真章
    for idx, h in enumerate(merged):
        if h["num"] is not None:
            prev_real = h["num"]
            out.append(h)
            continue
        nxt = next((x["num"] for x in merged[idx + 1:] if x["num"] is not None), None)
        cand = prev_real + 1            # 顺位候选：前一章号 + 1
        if nxt is None or cand < nxt:   # 候选号落在空档里才立条
            h["num"] = cand
            out.append(h)
            prev_real = cand            # 连续的特殊标题依次向后占号
        else:
            absorbed.append(h["title"])
    return out, absorbed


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
        name, pat, desc = hit[0]
        hits = scan_mode(lines, pat)
        diag = [{"mode": name, "desc": desc, "hits": len(hits), "score": "-"}]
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
