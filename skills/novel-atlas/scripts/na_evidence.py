# 由 scripts/sync_skills.py 从 scripts/novel_atlas/evidence.py 生成，请勿手改。
"""证据坐标与 quote 的共享校验。

为什么单独放一层：validate.py 与 lint_batch.py 都要判断「这条证据能不能落到
原文」。以前只有 validate 做，错误要等全部批次合并后才暴露；现在两边共用
同一实现，批次阶段就能拦住，且规则不会漂移。

判定口径（2.0 起）：

- 语法/结构类问题（坐标写法、章号越界、quote 空/超长/含换行、evidence 缺失）是 error；
- 「坐标指到不存在的段落」也是 error：这等于溯源点不存在，不是风格问题；
- 「quote 指到了别的段」同样是 error：章节里能找到这句话，但坐标不是它的位置，
  比越界更隐蔽——读者点溯源会跳到无关段落；
- 只有「quote 在本章里完全找不到」保留 warning：重新分章、文本版本差异都会造成
  这种情况，需要人判断是改坐标还是改文本。

全部依赖 `chapters/` 原文；没有原文时这些检查自动跳过（投影副本、只分发 atlas
的书目录都拿不到原文）。
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Optional

COORD_RE = re.compile(r"ch(\d+)(?::p(\d+))?")
RULE = "证据"


def read_chapter_lines(chapters_dir, ch):
    """按非空行切段（与 seek.py 同一口径）：`chapters/ch-XXXX.txt` 的非空 strip 行。"""
    if chapters_dir is None:
        return []
    f = Path(chapters_dir) / f"ch-{ch:04d}.txt"
    if not f.exists():
        return []
    return [ln.strip() for ln in f.read_text(
        encoding="utf-8", errors="replace").splitlines() if ln.strip()]


class EvidenceChecker:
    def __init__(self, report, *, chapters_total=None, chapters_dir=None):
        self.report = report
        self.chapters_total = chapters_total
        self.chapters_dir = Path(chapters_dir) if chapters_dir else None
        self._paras: dict[int, Optional[int]] = {}
        self._texts: dict[int, Optional[str]] = {}
        self._line_cache: dict[int, list[str]] = {}

    def chapter_file(self, ch):
        if self.chapters_dir is None:
            return None
        return self.chapters_dir / f"ch-{ch:04d}.txt"

    def chapter_paragraphs(self, ch):
        if self.chapters_dir is None:
            return None
        if ch not in self._paras:
            f = self.chapter_file(ch)
            self._paras[ch] = (len(self.chapter_lines(ch)) if f.exists() else None)
        return self._paras[ch]

    def chapter_lines(self, ch):
        """按非空行切段（与 seek.py 同一口径），供段落定位复用。"""
        if self.chapters_dir is None:
            return []
        if ch not in self._line_cache:
            self._line_cache[ch] = read_chapter_lines(self.chapters_dir, ch)
        return self._line_cache[ch]

    def chapter_text(self, ch):
        if self.chapters_dir is None:
            return None
        if ch not in self._texts:
            f = self.chapter_file(ch)
            self._texts[ch] = (f.read_text(encoding="utf-8", errors="replace")
                               if f.exists() else None)
        return self._texts[ch]

    def check_coord(self, where, raw):
        m = COORD_RE.fullmatch(str(raw))
        if not m:
            self.report.err(RULE, f"{where} 的坐标 {raw!r} 不是 chN / chN:pM",
                            "evidence_coord_format")
            return None
        ch = int(m.group(1))
        if self.chapters_total is not None and not 1 <= ch <= self.chapters_total:
            self.report.err(RULE, f"{where} 的章号 ch{ch} 超出 1..{self.chapters_total}",
                            "evidence_ch_out_of_range")
            return None
        p = int(m.group(2)) if m.group(2) else None
        if p is not None:
            n = self.chapter_paragraphs(ch)
            if n is not None and p > n:
                self.report.err(RULE, f"{where} 的坐标 ch{ch}:p{p} 越界（该章只有 {n} 段）",
                                "evidence_para_out_of_range")
        return ch, p

    def check_quote_para(self, where, ch, p, quote):
        """quote 必须落在坐标指向的那一段。

        只比「整章包含」不够：坐标写到别的段时，全章搜索照样命中，读者点溯源
        会跳到无关段落。这里额外定位实际段号，指错就报 error（越界已在
        check_coord 报过，不重复）。
        """
        if p is None:
            return
        paras = self.chapter_lines(ch)
        if not paras or p > len(paras):
            return
        q = re.sub(r"\s+", "", quote)
        if not q:
            return
        if q in re.sub(r"\s+", "", paras[p - 1]):
            return
        # 相邻两段能拼出 quote 的，多半是原文硬换行被切成两段：提示而非判错
        for left, right in ((p - 1, p), (p, p + 1)):
            if left < 1 or right > len(paras):
                continue
            joined = re.sub(r"\s+", "", paras[left - 1] + paras[right - 1])
            if q in joined:
                self.report.warn(
                    RULE,
                    f"{where} 的 quote 跨了 ch{ch}:p{left} 与 p{right} 两段；"
                    "确认段落切分后再改坐标", "evidence_quote_spans_para")
                return
        where_found = next((i + 1 for i, text in enumerate(paras)
                            if q in re.sub(r"\s+", "", text)), None)
        if where_found is None:
            return  # 全章找不到：由 evidence_quote_not_found 统一报，不叠加
        if where_found == p:
            return
        self.report.err(
            RULE,
            f"{where} 的坐标 ch{ch}:p{p} 指错段落：quote 实际在第 {where_found} 段",
            "evidence_para_mismatch")

    def check_evidence(self, where, raw):
        """校验一条 {coordinate, quote} 证据；返回 (ch, p) 或 None。"""
        if not isinstance(raw, dict):
            self.report.err(RULE, f"{where} 必须是 {{coordinate, quote}} 对象",
                            "evidence_not_object")
            return None
        extra = sorted(set(raw) - {"coordinate", "quote"})
        if extra:
            self.report.err(RULE, f"{where} 含多余字段 {extra}；只允许 coordinate / quote",
                            "evidence_extra_keys")
        got = self.check_coord(where, raw.get("coordinate"))
        if got is None:
            return None
        quote = raw.get("quote")
        if not isinstance(quote, str) or not quote.strip():
            self.report.err(RULE, f"{where} 的 quote 为空", "evidence_quote_empty")
            return got
        if len(quote) > 120:
            self.report.err(RULE, f"{where} 的 quote 超过 120 字",
                            "evidence_quote_too_long")
        if "\n" in quote or "\r" in quote:
            self.report.err(RULE, f"{where} 的 quote 含换行", "evidence_quote_newline")
        text = self.chapter_text(got[0])
        if text is not None and re.sub(r"\s+", "", quote) not in re.sub(r"\s+", "", text):
            self.report.warn(RULE, f"{where} 的 quote 在第 {got[0]} 章原文中找不到",
                             "evidence_quote_not_found")
        else:
            self.check_quote_para(where, got[0], got[1], quote)
        return got

    def check(self, data):
        """校验关系与伏笔的证据；data 可以是 data.json，也可以是单个批次。"""
        for r in data.get("relations") or []:
            tag = f"{r.get('s')}→{r.get('t')}"
            ev = r.get("evidence")
            if not isinstance(ev, list):
                self.report.err(RULE, f"关系 {tag} 的 evidence 必须是「坐标+原文」数组",
                                "evidence_not_array")
                continue
            if not ev:
                self.report.err(RULE, f"关系 {tag} 的 evidence 为空；每条关系都要给原文证据",
                                "evidence_empty")
                continue
            for i, item in enumerate(ev):
                self.check_evidence(f"关系 {tag} 的 evidence[{i}]", item)

        for f in data.get("foreshadows") or []:
            for key, ch_key in (("plant_evidence", "plant_ch"), ("payoff_evidence", "payoff_ch")):
                raw = f.get(key)
                if raw is None:
                    continue
                got = self.check_evidence(f"伏笔 {f.get('id')} 的 {key}", raw)
                if got is None:
                    continue
                declared = f.get(ch_key)
                if isinstance(declared, int) and declared != got[0]:
                    self.report.warn(RULE, f"伏笔 {f.get('id')} 的 {key} 指向 ch{got[0]}，"
                                           f"但 {ch_key}={declared}",
                                     "evidence_ch_mismatch")

        for c in data.get("chapters") or []:
            raw = c.get("hook_evidence")
            if raw is None:
                continue
            self.check_evidence(f"章 {c.get('ch')} 的 hook_evidence", raw)
