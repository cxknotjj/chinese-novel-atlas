# 由 scripts/sync_skills.py 从 scripts/novel_atlas/chunking/readers.py 生成，请勿手改。
"""读取原文：编码探测、txt/md/epub 解析、行规范化。"""

import json
import re
import zipfile
from html import unescape
from pathlib import Path


ENCODINGS = ["utf-8-sig", "utf-8", "gb18030", "gbk", "big5", "utf-16"]
# 高频汉字：用来给「同一串字节按不同编码解出来」的候选打分。
# Big5 文本按 GB18030 解也能过，但会解成生僻字，高频字命中率明显低于正确编码。
COMMON_CHARS = set(
    "的一是不了人我在有他这为之大来以个中上们到说国和地也子时道出而要于就下得可你年生"
    "自会那后能对着事其里所去行过家十用发天如然作方成者多日都三小军二无同么经法当起与"
    "好看学进种将还分此心前面又定见只主没公从而第章回卷他说走想知见叫坐起身手头眼睛"
)
# 章号字符集：中文小写 / 大写 / 廿卅 / 阿拉伯数字。正则与 cn2int 共用一份。


MD_HEAD = re.compile(r"^\s{0,3}#{1,6}[ \t]*")

# epub 里按块级标签断行，其余标签直接删；不引入 HTML 解析依赖
BLOCK_TAG = re.compile(r"</?(?:p|div|br|h[1-6]|li|tr|section|article|blockquote)\b[^>]*>",
                       re.I)
DROP_BLOCK = re.compile(r"<(script|style)\b[^>]*>.*?</\1>", re.I | re.S)
ANY_TAG = re.compile(r"<[^>]+>")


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


def load_lines(src):
    """读原文并规范化成行：统一换行，剥掉行首的 markdown `#`。"""
    text, enc = read_text(src)
    lines = [MD_HEAD.sub("", ln)
             for ln in text.replace("\r\n", "\n").replace("\r", "\n").split("\n")]
    return lines, enc
